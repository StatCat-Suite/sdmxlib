"""What each SDMX wire format and version refuses to carry: `check_serialisable` and its checks.

`formats/gaps.py` holds the twin table, what each format writes with loss.
`model.validation` re-exports the public names.
"""

from collections.abc import Collection, Iterable, Iterator
from typing import Final, Literal

import attrs

from sdmxlib.model._container import inner_id
from sdmxlib.model._referenceable import CLASSES_21, ENUMERATION_PAIR_JSON, PACKAGES_21, PAIRS_30, PAIRS_31, PAIRS_JSON
from sdmxlib.model._references import collect_refs, element_path
from sdmxlib.model._refshape import link_fields
from sdmxlib.model._rules import (
    NCNAME_RE,
)
from sdmxlib.model._shared_checks import (
    FIXED_SCHEME_VERSION,
    TIME_DATA_TYPES,
    check_cascade_in_2_1,
    check_duplicate_maintainables,
    check_empty_keys_in_ml,
)
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.codelist import Codelist, unresolved_extensions, wildcard_misfits
from sdmxlib.model.collections import ArtefactList, ItemList
from sdmxlib.model.constraint import (
    ConstraintAttachment,
    ConstraintType,
    DataConstraint,
    MetadataConstraintAttachment,
)
from sdmxlib.model.datastructure import (
    REPORTING_YEAR_START_DAY,
    DataStructure,
    MeasureDimension,
)
from sdmxlib.model.errors import ValidationError, ValidationIssue
from sdmxlib.model.hierarchy import HierarchicalCodelist, Hierarchy
from sdmxlib.model.link import Link
from sdmxlib.model.mapping import (
    CategorySchemeMap,
    ConceptSchemeMap,
    MapDataType,
    OrganisationSchemeMap,
    ReportingTaxonomyMap,
    RepresentationMap,
    RepresentationMapping,
    StructureMap,
    StructureSet,
    component_location,
    is_built_value_map,
    mapped_structure,
)
from sdmxlib.model.message import MetadataMessage, StructureMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadataset import MetadataSet
from sdmxlib.model.metadatastructure import MetadataStructure
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref, artefact_urn
from sdmxlib.model.representation import DataType, Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import _SEMANTIC_RE, unreferenceable, unwritable

#: Values `DataType` permits that SDMX-ML 2.1 does not accept on a *component*
#: TextFormat. 2.1 restricts components to `SimpleDataType` (39 of 44 values);
#: `XHTML` is legal in 3.0/3.1 and at other 2.1 positions, so this is a
#: downgrade hazard rather than a bad value (#224).
_COMPONENT_DATATYPE_NOT_IN_21 = {"XHTML", "GeospatialInformation"}

#: SDMX-ML 2.1 pins PrimaryMeasure/@id to this exact value; 3.0 permits any id.
PRIMARY_MEASURE_ID_21 = "OBS_VALUE"

#: The only text types a 2.1 target object's representation may declare.
#: ``TargetObjectTextFormatType`` restricts ``textType`` to four values, where
#: `DataType` has forty-four — a target names *what kind of thing* is being
#: described, not a value domain (#245). A ``ReportPeriodTarget`` is the
#: exception: its format is ``TimeTextFormatType``, so a `TIME_DATA_TYPES`
#: one (#422).
_TARGET_REPRESENTATION_TYPES = frozenset(
    {"KeyValues", "IdentifiableReference", "DataSetReference", "AttachmentConstraintReference"}
)


def _check_msd_in_21(msd: MetadataStructure, version: str, issues: list[ValidationIssue]) -> None:
    """A 2.1 MSD needs the reporting layer SDMX 3.0 deleted.

    ``MetadataStructureComponents`` is required and must carry a
    ``<MetadataTarget>`` and a ``<ReportStructure>``. sdmxlib carries both on
    `MetadataStructure` so a 2.1 document round-trips, but an MSD built for
    3.0 — or read from it — has neither, and there is nothing to write.

    An MSD with neither is written with an invented layer, marked so the
    reader drops it and 3.0 -> 2.1 -> 3.0 returns its input (#421) — refused
    until then (#245). One with half a layer is still refused: the writer
    would have to invent the other half to match what it was given.
    """
    if version != "2.1":
        return
    for target in msd.targets:
        path = f"MetadataStructure:{msd.id}.targets[{target.id}]"
        if not target.target_objects:
            issues.append(
                ValidationIssue(
                    path=f"{path}.target_objects",
                    message=(
                        "SDMX-ML 2.1 requires a MetadataTarget to hold at least one target object; this one has none"
                    ),
                )
            )
        for obj in target.target_objects:
            fmt = obj.representation
            # A report period's format is `TimeTextFormatType`: a time type,
            # not one of the four references the other kinds take.
            allowed = TIME_DATA_TYPES if obj.kind == "ReportPeriodTarget" else _TARGET_REPRESENTATION_TYPES
            if fmt is None or fmt.type is None or str(fmt.type) in allowed:
                continue
            issues.append(
                ValidationIssue(
                    path=f"{path}.target_objects[{obj.id}].representation.type",
                    message=f"a {obj.kind} representation may only declare {sorted(allowed)}, got {fmt.type!s}",
                )
            )
    # Neither is a 3.x MSD, written with a marked layer of its own (#421);
    # both is a 2.1 one. Only half a layer has no 2.1 form.
    if not msd.targets and not msd.report_structures and not msd.attributes:
        issues.append(
            ValidationIssue(
                path=f"MetadataStructure:{msd.id}.attributes",
                message=(
                    "SDMX-ML 2.1 writes an MSD's attributes in a ReportStructure, which requires at "
                    "least one MetadataAttribute; this MSD has none"
                ),
            )
        )
        return
    if bool(msd.targets) == bool(msd.report_structures):
        return
    missing = "ReportStructure" if msd.targets else "MetadataTarget"
    issues.append(
        ValidationIssue(
            path=f"MetadataStructure:{msd.id}",
            message=(
                f"SDMX-ML 2.1 requires a MetadataTarget and a ReportStructure on every MetadataStructure; "
                f"this MSD has the one and no {missing}. Populate both `targets` and `report_structures`, "
                "or neither, which writes one target of any object and one report of every attribute"
            ),
        )
    )


def _check_representation_map_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """A 2.1 CodelistMap maps codes to codes, and nothing else.

    ``CodelistMapType`` requires a Source and a Target codelist and a body of
    ``<CodeMap>`` pairs, each side a local *code* reference. SDMX 3.0 widened
    all three: an endpoint may be a datatype rather than a codelist, and a
    mapping may be a regex or an index slice rather than a literal pair.

    None of that had a 2.1 form, and the writer emitted it anyway — a regex
    map went out as a ``<CodeMap>`` whose source id was the pattern text, so
    ``^M-[0-9]+$`` came back as a literal code with that name. The value
    survived and its meaning did not, which is worse than losing it: the
    document asserts a mapping the source never stated, and the id is not even
    a valid ``IDType``. A datatype endpoint simply vanished, leaving a
    ``<CodelistMap>`` with no Source at all, which the schema rejects.

    So both are refused here (#242). A literal codelist-to-codelist map — the
    2.1 shape, and the common one — still converts, and so does a value map a
    2.1 reader built, which goes back inline (#422).
    """
    if version != "2.1":
        return
    for rm in msg.representation_maps:
        if is_built_value_map(rm):
            continue
        path = f"RepresentationMap:{rm.id}"
        for end, endpoints in (("sources", rm.sources), ("targets", rm.targets)):
            if len(endpoints) != 1:
                issues.append(
                    ValidationIssue(
                        path=f"{path}.{end}",
                        message=(
                            f"SDMX-ML 2.1 maps one codelist to one other — CodelistMapType requires "
                            f"exactly one {end[:-1]} — but this map has {len(endpoints)}; serialise to 3.0"
                        ),
                    )
                )
            issues.extend(
                ValidationIssue(
                    path=f"{path}.{end}",
                    message=(
                        f"SDMX-ML 2.1 maps codelists to codelists — CodelistMapType requires a "
                        f"{end[:-1]} codelist — but this map's {end[:-1]} is the datatype "
                        f"{endpoint.data_type!r}, which has no 2.1 form; serialise to 3.0"
                    ),
                )
                for endpoint in endpoints
                if isinstance(endpoint, MapDataType)
            )
        issues.extend(
            ValidationIssue(path=f"{path}.mappings[{i}]", message=reason)
            for i, m in enumerate(rm.mappings)
            if (reason := _mapping_unwritable_in_21(m)) is not None
        )


def _mapping_unwritable_in_21(mapping: RepresentationMapping) -> str | None:
    """Why a 2.1 ``CodeMap`` cannot say what `mapping` says, or None if it can.

    ``CodeMapType`` is one code to one code. A regex or substring source
    written as one would restate its pattern as a literal code — asserting a
    mapping the source never made (#242) — and an N:M mapping cut to its
    first pair would do the same (#422).
    """
    match mapping.sources, mapping.targets:
        case (source,), (_,) if source.is_literal:
            return None
        case (source,), (_,):
            kind = "regex" if source.is_regex else "source-index"
            return (
                f"SDMX-ML 2.1 maps one code to another; a {kind} mapping has no 2.1 form. Writing it "
                f"as a plain pair would restate {source.value!r} as a literal code, asserting a "
                f"mapping the source never made; serialise to 3.0"
            )
        case sources, targets:
            return (
                f"SDMX-ML 2.1 maps one code to one code; this mapping has {len(sources)} source and "
                f"{len(targets)} target values, and cutting it to one pair would assert a mapping "
                f"the source never made; serialise to 3.0"
            )


def _check_text_format_mappings_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """A 2.1 ``<ToTextFormat>`` goes with a ``<ToValueType>``, and instead of a map (#422).

    ``RepresentationMapType`` is a choice of a codelist map, a value map, or
    the sequence ToTextFormat-then-ToValueType: one without the other is not
    a document, and either beside a `representation_map` is two answers to a
    question 2.1 lets a component map answer once.
    """
    if version != "2.1":
        return
    for sm in msg.structure_maps:
        for i, cm in enumerate(sm.maps):
            path = f"StructureMap:{sm.id}.maps[{i}]"
            if (cm.to_text_format is None) != (cm.to_value_type is None):
                issues.append(
                    ValidationIssue(
                        path=f"{path}.to_value_type",
                        message=(
                            "SDMX-ML 2.1 writes a ToTextFormat and a ToValueType together; "
                            "this component map has one of them"
                        ),
                    )
                )
            elif cm.to_text_format is not None and cm.representation_map is not None:
                issues.append(
                    ValidationIssue(
                        path=f"{path}.to_text_format",
                        message=(
                            "SDMX-ML 2.1 maps a component's values one way — a codelist map, a value map or a "
                            "text format — and this component map has both a representation map and a text format"
                        ),
                    )
                )


def _check_structure_map_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """A 2.1 StructureMap must name its components the way 2.1 references them.

    SDMX 2.1 references a mapped component *locally*: id, object class and the
    id of the ComponentList holding it, all three required. SDMX 3.0 carries
    only the id. The missing two are not information 3.0 dropped — they follow
    from the structure the map already names — so this resolves that structure
    and reads them off it, and refuses only when it cannot.

    Two cases genuinely cannot be written, and both are the format's rule
    rather than ours:

    - a map with no ComponentMaps, since ``StructureMapType`` requires at
      least one;
    - a component id the source or target structure does not define, which no
      amount of resolution can turn into a class.

    A third is ours only in the sense that the caller controls it: the map's
    structure is not in the message. sdmxlib does not fetch during
    serialisation, so there is nothing to read the class off — the message has
    to carry the structures the map refers to.
    """
    if version != "2.1":
        return
    for sm in msg.structure_maps:
        path = f"StructureMap:{sm.id}"
        if not sm.maps:
            issues.append(
                ValidationIssue(
                    path=f"{path}.maps",
                    message=(
                        "SDMX-ML 2.1 requires at least one ComponentMap on every StructureMap; "
                        "this one maps no components, so there is nothing to write"
                    ),
                )
            )
        issues.extend(
            ValidationIssue(
                path=f"{path}.maps[{i}]",
                message=(
                    f"SDMX-ML 2.1 maps one component to one component; this map has "
                    f"{len(cm.sources)} sources and {len(cm.targets)} targets, and cutting it to one "
                    f"pair would assert a mapping the source never made; serialise to 3.0"
                ),
            )
            for i, cm in enumerate(sm.maps)
            if len(cm.sources) != 1 or len(cm.targets) != 1
        )
        for end, ref, ids in (
            ("source", sm.source, [cid for cm in sm.maps for cid in cm.sources]),
            ("target", sm.target, [cid for cm in sm.maps for cid in cm.targets]),
        ):
            dsd = mapped_structure(ref, msg.data_structures, msg.dataflows)
            if dsd is None:
                if not sm.maps:
                    continue
                named = "nothing" if ref is None else str(ref.urn)
                issues.append(
                    ValidationIssue(
                        path=f"{path}.{end}",
                        message=(
                            f"SDMX-ML 2.1 references a mapped component by class and component-list "
                            f"id as well as by id, both read off the {end} structure — but this map's "
                            f"{end} is {named}, which the message does not carry. Include the "
                            f"structure (or its dataflow) in the message, or serialise to 3.0, which "
                            f"references components by id alone"
                        ),
                    )
                )
                continue
            unknown = [cid for cid in ids if component_location(dsd, cid) is None]
            issues.extend(
                ValidationIssue(
                    path=f"{path}.maps[{cid}]",
                    message=(
                        f"the {end} structure {dsd.id} defines no component {cid!r}, so SDMX-ML 2.1 "
                        f"has no class to reference it by; the components are "
                        f"{sorted(c.id for c in dsd.components)}"
                    ),
                )
                for cid in unknown
            )


def _check_metadataflow_targets(
    mdf: Metadataflow, version: str, msds: Iterable[MetadataStructure], issues: list[ValidationIssue]
) -> None:
    """A 3.0/3.1 metadataflow must name at least one target.

    ``MetadataflowType`` declares ``<Target>`` with ``minOccurs=1`` in both
    versions — the targets are what the reported metadata is *about*, so a
    metadataflow without them says nothing. The model defaults ``targets`` to
    ``()``, which serialises to a document the schema rejects (#225).

    A flow read from SDMX-ML 2.1 has none, because 2.1 declares them in the
    metadata structure. Since #421 the writer derives them from it
    (`Metadataflow.with_derived_targets`), so only a flow whose structure
    cannot give them is refused. SDMX-ML 2.1 has no Target element at all,
    so none of this applies there.
    """
    if version == "2.1" or mdf.targets:
        return
    misfits = mdf.target_misfits(msds)
    if not misfits:
        return
    issues.append(
        ValidationIssue(
            path=f"Metadataflow:{mdf.id}.targets",
            message=(
                f"SDMX-ML {version} requires at least one <str:Target> on a Metadataflow, but targets is empty "
                f"and cannot be derived from its metadata structure: {'; '.join(misfits)}"
            ),
        )
    )


def _check_metadata_provision_refs(
    mpa: MetadataProvisionAgreement, version: str, issues: list[ValidationIssue]
) -> None:
    """A metadata provision agreement must name its flow and its provider.

    `MetadataProvisionAgreementType` declares `<Metadataflow>` and
    `<MetadataProvider>` with the default `minOccurs=1`, so an agreement
    missing either serialises to a document the schema rejects — the same
    shape as `_check_metadataflow_targets` and found the same way, by the
    bare-artefact gate (#362).

    SDMX-ML 2.1 writes one as a ``ProvisionAgreement``, whose
    ``StructureUsage`` and ``DataProvider`` are required the same way (#421).
    """
    for field, value in (("metadataflow", mpa.metadataflow), ("metadata_provider", mpa.metadata_provider)):
        if value is None:
            element = "metadataflow" if field == "metadataflow" else "metadata provider"
            issues.append(
                ValidationIssue(
                    path=f"MetadataProvisionAgreement:{mpa.id}.{field}",
                    message=(
                        f"SDMX-ML {version} requires a {element} on a MetadataProvisionAgreement, but {field} is None"
                    ),
                )
            )


#: What SDMX-ML 2.1 writes of a provider scheme besides its name and
#: providers: a metadata provider scheme merged into its agency's data provider
#: scheme (#421) reads back with the data scheme's.
_PROVIDER_SCHEME_FIELDS_21 = (
    "description",
    "annotations",
    "valid_from",
    "valid_to",
    "uri",
    "is_external_reference",
    "service_url",
    "structure_url",
    "is_partial",
)


def _check_metadata_provision_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Metadata providers and their agreements must come back from SDMX-ML 2.1 as themselves (#421).

    2.1 has neither, and writes them as it provisioned metadata itself: an
    agency's metadata providers in its one ``DATA_PROVIDERS`` scheme, and each
    agreement as a ``ProvisionAgreement`` over its metadataflow. Beside data
    providers that shares an element, so a provider id both use, or a scheme
    property the two schemes disagree on, would come back wrong; and an
    agreement with a data agreement's URN would be written twice over.
    """
    if version != "2.1":
        return
    data = {scheme.maintainer.id: scheme for scheme in msg.data_provider_schemes}
    for meta in msg.metadata_provider_schemes:
        scheme = data.get(meta.maintainer.id)
        if scheme is None:
            continue
        path = f"MetadataProviderScheme:{meta.maintainer.id}"
        if shared := sorted(set(meta.providers.ids()) & set(scheme.providers.ids())):
            issues.append(
                ValidationIssue(
                    path=f"{path}.providers",
                    message=(
                        f"SDMX-ML 2.1 writes metadata providers into the agency's data provider scheme, which "
                        f"already has {', '.join(shared)}; give the metadata providers other ids, or write SDMX-ML 3.x"
                    ),
                )
            )
        issues.extend(
            ValidationIssue(
                path=f"{path}.{field}",
                message=(
                    f"SDMX-ML 2.1 writes metadata providers into the agency's data provider scheme, and its "
                    f"{field} differs from that scheme's, so it would read back as the data scheme's; make them "
                    "agree, or write SDMX-ML 3.x"
                ),
            )
            for field in _PROVIDER_SCHEME_FIELDS_21
            if getattr(meta, field) != getattr(scheme, field)
        )
    agreements = {(pa.maintainer.id, pa.id, pa.version) for pa in msg.provision_agreements}
    issues.extend(
        ValidationIssue(
            path=f"MetadataProvisionAgreement:{mpa.id}",
            message=(
                "SDMX-ML 2.1 writes a metadata provision agreement as a ProvisionAgreement, and the message "
                f"already has one with agency {mpa.maintainer.id}, id {mpa.id} and version {mpa.version}"
            ),
        )
        for mpa in msg.metadata_provision_agreements
        if (mpa.maintainer.id, mpa.id, mpa.version) in agreements
    )


def _check_constraint_in_31(dc: DataConstraint, version: str, issues: list[ValidationIssue]) -> None:
    """Refuse a constraint whose meaning SDMX-ML 3.1 cannot carry.

    3.1 removed **``@role``** from `DataConstraint`, which 3.0 declares
    *required* and which says whether the constraint describes Allowed or
    Actual content. The writer dropped it and the reader supplied the default —
    an `Actual` constraint came back asserting `Allowed`. That is not a lost
    field but a *false statement*, which is worse: the document is conformant
    and says something the input did not. So it is refused rather than dropped
    (#246); a caller who wants the downgrade anyway can pass ``validate=False``.

    Since #421 an Actual constraint that fits 3.1's `AvailabilityConstraint`
    is written as one, so only one that does not fit is refused.

    3.1 removed ``<ReleaseCalendar>`` too, and that was refused here as well
    until #421. A calendar says when data is released; leaving it out loses
    that and asserts nothing false, so it is a declared gap (`formats.gaps`),
    as it always was for SDMX-JSON.
    """
    if version != "3.1":
        return
    if dc.constraint_type is not ConstraintType.ALLOWED and (misfits := dc.availability_misfits()):
        issues.append(
            ValidationIssue(
                path=f"DataConstraint:{dc.id}.constraint_type",
                message=(
                    f"SDMX-ML 3.1 removed DataConstraint/@role, so a constraint cannot say "
                    f"{dc.constraint_type.value!r} and states Actual content as an AvailabilityConstraint, "
                    f"which this one does not fit: {'; '.join(misfits)}. Use 3.0, which requires the attribute"
                ),
            )
        )


def _check_availability_in_31(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """An `AvailabilityConstraint` must be what SDMX-ML 3.1 can write (#421).

    One data structure, dataflow or provision agreement, and one included cube
    region: ``AvailabilityConstraintAttachmentType`` is a choice of exactly
    one, and its region states what *is* available. Only 3.1 writes one; the
    other targets leave it out (`formats.gaps.dropped`).
    """
    if version != "3.1":
        return
    for n, ac in enumerate(msg.availability_constraints, start=1):
        extra = set(ac.attachment.alternatives) - {"data_structures", "dataflows", "provision_agreements"}
        if ac.target is None or extra or ac.attachment.queryable_data_sources:
            issues.append(
                ValidationIssue(
                    path=f"AvailabilityConstraint[{n}].attachment",
                    message=(
                        "SDMX-ML 3.1 attaches an AvailabilityConstraint to exactly one data structure, "
                        "dataflow or provision agreement, and to nothing else"
                    ),
                )
            )
        if not ac.region.include:
            issues.append(
                ValidationIssue(
                    path=f"AvailabilityConstraint[{n}].region",
                    message="an AvailabilityConstraint's cube region states what is available, so it must include",
                )
            )


#: Where each attachment alternative can be written, when not everywhere —
#: `ConstraintAttachmentType` per version. 3.x dropped 2.1's data sets, and
#: SDMX-ML 3.1 and SDMX-JSON 2.1 the data sources. "json" output must validate
#: against SDMX-JSON 2.1 as well as 2.0, so it has none either.
_ATTACHMENT_VERSIONS = {
    "data_sets": frozenset({"2.1"}),
    "simple_data_sources": frozenset({"2.1", "3.0"}),
    "queryable_data_sources": frozenset({"2.1", "3.0"}),
}


def _check_attachment_in(
    attachment: ConstraintAttachment, path: str, version: str, issues: list[ValidationIssue], *, content: bool
) -> None:
    """Refuse what of an attachment *version* has no element for (#422).

    *content* is False for a 2.1 `AttachmentConstraint` written as 2.1:
    `AttachmentConstraintAttachmentType` has no provider and no queryable
    data sources, but any number of data sets and simple data sources, where
    the ContentConstraint takes one of each. Written as 3.x or SDMX-JSON an
    attachment constraint becomes a `DataConstraint`, and its rules are those.
    """
    for name, versions in _ATTACHMENT_VERSIONS.items():
        if getattr(attachment, name) and version not in versions:
            issues.append(
                ValidationIssue(
                    path=f"{path}.{name}",
                    message=f"{_wire_name(version)} attaches a constraint to no {name.replace('_', ' ')}",
                )
            )
    if version != "2.1":
        return
    if content:
        issues.extend(
            ValidationIssue(
                path=f"{path}.{name}",
                message=(f"SDMX-ML 2.1 attaches a ContentConstraint to at most one {one}, not {len(values)}"),
            )
            for name, one, values in (
                ("data_sets", "data set", attachment.data_sets),
                ("simple_data_sources", "simple data source", attachment.simple_data_sources),
            )
            if len(values) > 1
        )
        return
    issues.extend(
        ValidationIssue(
            path=f"{path}.{name}",
            message=(
                f"SDMX-ML 2.1 attaches an AttachmentConstraint to no {name.replace('_', ' ')}; write a DataConstraint"
            ),
        )
        for name in ("data_provider", "queryable_data_sources")
        if getattr(attachment, name)
    )


def _check_cube_region_inclusion(dc: DataConstraint, version: str, issues: list[ValidationIssue]) -> None:
    """At most one CubeRegion per ``include`` value, in 3.0 and 3.1.

    ``DataConstraint_CubeRegionInclusion`` is an ``xs:unique`` identity
    constraint over ``CubeRegion/@include``, so a constraint may carry one
    included region and one excluded region and no more — the regions of a
    kind are meant to be merged, not listed. SDMX-ML 2.1 states no such
    constraint, so this is version-specific (#226).

    An identity constraint is easy to miss reading a schema by eye: it sits
    beside the element declaration rather than in the type, and nothing in the
    model hints the field is limited.
    """
    if version not in {"3.0", "3.1"}:
        return
    seen: set[bool] = set()
    for region in dc.regions:
        if region.include in seen:
            issues.append(
                ValidationIssue(
                    path=f"DataConstraint:{dc.id}.regions",
                    message=(
                        f"SDMX-ML {version} allows at most one CubeRegion with include="
                        f"{str(region.include).lower()}; merge the regions of a kind into one"
                    ),
                )
            )
            return
        seen.add(region.include)


def _check_provision_agreement(pa: ProvisionAgreement, issues: list[ValidationIssue]) -> None:
    """Both edges of a ProvisionAgreement are required by every SDMX-ML schema.

    The model makes them optional so a partially-assembled agreement stays
    storable, but ``ProvisionAgreementType`` requires a ``StructureUsage`` and
    a ``DataProvider`` child in 2.1, 3.0 and 3.1 alike — so an agreement
    missing either serialises to a document every consumer rejects. Same shape
    as the ``ConceptIdentity`` rule above, found the same way (#225).
    """
    prefix = f"ProvisionAgreement:{pa.id}"
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.{field_name}",
            message=f"SDMX-ML requires a {element} child on a ProvisionAgreement, but {field_name} is None",
        )
        for field_name, element in (("dataflow", "<str:StructureUsage>"), ("data_provider", "<str:DataProvider>"))
        if getattr(pa, field_name) is None
    )


def _wire_name(version: str) -> str:
    """How to name a wire target in prose — "SDMX-JSON" reads badly as "SDMX json"."""
    return "SDMX-JSON" if version == "json" else f"SDMX-ML {version}"


#: SDMX-ML 2.1's ``ReportingYearStartDay`` representation: a text format fixed
#: to ``MonthDay``, with no facets (`NonFacetedTextFormatType`).
_REPORTING_YEAR_FORMAT = Facet(type=DataType.MonthDay)


def _check_dsd_21_only(dsd: DataStructure, prefix: str, version: str, issues: list[ValidationIssue]) -> None:
    """What of a DSD only SDMX-ML 2.1 has, and how 2.1 restricts it (#422).

    Constraint-defined groups have no 3.x or SDMX-JSON form, so they are
    refused there. Attachment groups were refused too until #421; leaving
    them out narrows where a value may be reported and asserts nothing false,
    so it is a declared gap (`formats.gaps`). In 2.1 an attribute by the reserved id
    `REPORTING_YEAR_START_DAY` is written as ``ReportingYearStartDay``, whose
    representation is fixed and which has no concept roles.
    """
    if version != "2.1":
        issues.extend(
            ValidationIssue(
                path=f"{prefix}.groups[{group.id}].attachment_constraint",
                message=f"{_wire_name(version)} defines a group by its dimensions only; SDMX-ML 2.1 alone "
                "by an attachment constraint",
            )
            for group in dsd.groups or ()
            if group.attachment_constraint is not None
        )
        return
    for attr in dsd.attributes:
        if attr.id != REPORTING_YEAR_START_DAY:
            continue
        path = f"{prefix}.attributes[{attr.id}]"
        if attr.representation != _REPORTING_YEAR_FORMAT or attr.enumeration_format is not None:
            issues.append(
                ValidationIssue(
                    path=f"{path}.representation",
                    message="SDMX-ML 2.1 writes this attribute as ReportingYearStartDay, whose representation "
                    "is a MonthDay text format and nothing else",
                )
            )
        if attr.concept_role:
            issues.append(
                ValidationIssue(
                    path=f"{path}.concept_role",
                    message="SDMX-ML 2.1 writes this attribute as ReportingYearStartDay, which has no concept roles",
                )
            )


def _check_measure_dimension_version(
    dsd: DataStructure,
    prefix: str,
    version: str,
    issues: list[ValidationIssue],
) -> None:
    """A MeasureDimension exists in SDMX-ML 2.1 and nowhere later (#305).

    2.1's cross-sectional measure dimension was removed in SDMX 3.0, which
    replaced it with the measure list — the 3.0 and 3.1 schemas contain no
    `MeasureDimension` element at all. So a DSD holding one has no 3.x or
    SDMX-JSON representation, and the 3.x writers would reach for an
    `enumeration_format` it does not carry.

    Before #305 the 3.x and JSON writers dropped it **silently**: the component
    vanished from the document and the round trip returned a DSD without it,
    with no error anywhere. Silent loss on downgrade is the failure this
    refusal replaces.

    The mirror image of `_check_version_specific`, which refuses 3.0 measure
    lists that 2.1 cannot express. Downgrade hazards run in both directions.

    Also refuses a MeasureDimension placed in `dimensions`, which is typed
    `ItemList[Dimension]` and has a dedicated `measure_dimension` slot. That
    misuse used to surface as `AttributeError: no attribute
    'enumeration_format'` from deep inside validation — the report that opened
    #305, written against the wrong field.
    """
    # Before the 2.1 early return: misplacement is wrong in *every* version.
    # Left below it, a 2.1 write skipped the check and crashed in the writer
    # instead, which is the AttributeError #305 reported.
    # Only MeasureDimension. `TimeDimension` is not a `Dimension` subclass
    # either and *does* sit in `dimensions` throughout the codebase — an
    # isinstance check against `Dimension` flags 74 tests' worth of legitimate
    # DSDs. What makes MeasureDimension different is that it has a dedicated
    # slot and no `enumeration_format`, so it is the one that crashes.
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.dimensions[{dim.id}]",
            message=(
                "a MeasureDimension cannot live in `dimensions`; pass it as `measure_dimension=`. "
                "Placed here it used to raise AttributeError from inside validation (#305)"
            ),
        )
        for dim in dsd.dimensions
        if isinstance(dim, MeasureDimension)
    )
    if version == "2.1":
        return
    if dsd.measure_dimension is not None:
        issues.append(
            ValidationIssue(
                path=f"{prefix}.measure_dimension",
                message=(
                    f"a MeasureDimension has no {_wire_name(version)} representation — it is a 2.1 "
                    "cross-sectional construct that 3.0 replaced with the measure list, and the "
                    f"{_wire_name(version)} writer drops it silently. Write this data structure as "
                    "SDMX-ML 2.1, or model the component as a measure"
                ),
            )
        )


def _check_usage_links(dsd: DataStructure, prefix: str, version: str, issues: list[ValidationIssue]) -> None:
    """A metadata attribute usage has at most one link in SDMX-ML 3.x (#422).

    `MetadataAttributeUsageBaseType` restricts `ComponentType` and, alone among
    the identifiables, leaves `<com:Link>` at its default `maxOccurs` of one.
    """
    if version not in {"3.0", "3.1"}:
        return
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.metadata_attributes[{usage.id}].links",
            message=f"SDMX-ML {version} allows a metadata attribute usage one link; this one has {len(usage.links)}",
        )
        for usage in dsd.metadata_attributes
        if len(usage.links) > 1
    )


def _check_version_specific(
    dsd: DataStructure,
    prefix: str,
    version: str,
    issues: list[ValidationIssue],
) -> None:
    """Flag artefacts that are valid SDMX but not valid in *this* version.

    These are downgrade hazards: perfectly good SDMX 3.0 with no 2.1
    representation. Without the check the writer emits a document that fails
    schema validation, and the first sign is a consumer rejecting the file.
    """
    if version != "2.1":
        return
    # SDMX-ML 2.1 has exactly one PrimaryMeasure, with its id pinned to
    # OBS_VALUE. SDMX 3.0 introduced a measure *list* with free ids, so a 3.0
    # DSD with several measures has no 2.1 form, and this refuses it rather
    # than emit one <PrimaryMeasure> per measure, which is schema-invalid. A
    # *single* measure named anything else converts: the 2.1 writer names it
    # OBS_VALUE, which `formats.gaps` declares (#421).
    # MeasureListType requires a <PrimaryMeasure> ("Only a primary may be
    # defined"), and <MeasureList> itself is mandatory in
    # DataStructureComponentsType — so a measure-less DSD has no valid 2.1
    # encoding at all. The 2.1 writer already refused this, but with a
    # ValueError raised mid-write; stating it here makes it a refusal like
    # every other, ahead of any bytes being produced (#227).
    if not dsd.measures:
        issues.append(
            ValidationIssue(
                path=f"{prefix}.measures",
                message=(
                    "SDMX-ML 2.1 requires a <MeasureList> containing a <PrimaryMeasure>, "
                    "so a DataStructure with no measures has no 2.1 representation; "
                    "add a measure, or serialise to 3.0"
                ),
            )
        )
    if len(dsd.measures) > 1:
        ids = ", ".join(m.id for m in dsd.measures)
        issues.append(
            ValidationIssue(
                path=f"{prefix}.measures",
                message=(
                    f"SDMX-ML 2.1 allows exactly one PrimaryMeasure, but this DSD has "
                    f"{len(dsd.measures)} measures ({ids}); valid SDMX 3.0 with no 2.1 representation"
                ),
            )
        )
    components = [
        *((d, "dimensions") for d in dsd.dimensions),
        *((a, "attributes") for a in dsd.attributes),
        *((m, "measures") for m in dsd.measures),
    ]
    for component, kind in components:
        rep = component.representation
        if not isinstance(rep, Facet):
            continue
        path = f"{prefix}.{kind}[{component.id}].representation"
        if rep.type is not None and str(rep.type) in _COMPONENT_DATATYPE_NOT_IN_21:
            issues.append(
                ValidationIssue(
                    path=f"{path}.type",
                    message=(
                        f"SDMX-ML 2.1 does not allow {rep.type!s} on a component TextFormat "
                        "(it restricts components to SimpleDataType); valid in 3.0 and 3.1"
                    ),
                )
            )


#: Content a wire format requires an artefact to carry, beyond its identity.
#:
#: Each entry says: on this `StructureMessage` field, this model attribute must
#: be non-empty when writing these versions, because the schema declares the
#: element it becomes with ``minOccurs="1"`` (or offers it only through a
#: required ``xs:choice``).
#:
#: Stated here rather than read from the XSDs because the vendored schemas are
#: test-only — they are not shipped in the wheel, and `sdmxlib.model` may not
#: depend on them. The direction of trust runs the other way:
#: `tests/unit/test_xsd_conformance` checks this table *against*
#: `xsd_facts.required_children` and `required_choices`, so a rule that does
#: not match the schema fails there, and a schema refresh that changes a
#: cardinality reports the difference.
#:
#: Version-specific because the requirements genuinely differ — SDMX-JSON
#: accepts a hierarchy with no codes where all three SDMX-ML versions do not,
#: and 2.1 requires a map to carry its item maps where 3.0 does not.
_ALL_ML = frozenset({"2.1", "3.0", "3.1"})

_REQUIRED_CONTENT: tuple[tuple[str, str, str, frozenset[str]], ...] = (
    # (message field, model attribute, XSD element it becomes, versions)
    ("hierarchies", "tree", "HierarchicalCode", _ALL_ML),
    ("hierarchy_associations", "linked_hierarchy", "LinkedHierarchy", frozenset({"3.0", "3.1"})),
    ("hierarchy_associations", "linked_object", "LinkedObject", frozenset({"3.0", "3.1"})),
    ("data_structures", "dimensions", "Dimension", _ALL_ML),
    ("structure_maps", "source", "Source", _ALL_ML),
    ("structure_maps", "target", "Target", _ALL_ML),
    ("concept_scheme_maps", "source", "Source", _ALL_ML),
    ("concept_scheme_maps", "target", "Target", _ALL_ML),
    ("organisation_scheme_maps", "source", "Source", _ALL_ML),
    ("organisation_scheme_maps", "target", "Target", _ALL_ML),
    ("category_scheme_maps", "source", "Source", _ALL_ML),
    ("category_scheme_maps", "target", "Target", _ALL_ML),
    ("reporting_taxonomy_maps", "source", "Source", _ALL_ML),
    ("reporting_taxonomy_maps", "target", "Target", _ALL_ML),
    # A RepresentationMap is written as a 2.1 <CodelistMap>, whose ends are
    # <Source>/<Target>, and as a 3.x <RepresentationMap>, whose ends are a
    # choice of <SourceCodelist>|<SourceDataType> and the target equivalent.
    # Same model field, different element per version — so two entries rather
    # than one, because the element name is what the rule cites.
    ("representation_maps", "sources", "Source", frozenset({"2.1"})),
    ("representation_maps", "targets", "Target", frozenset({"2.1"})),
    ("representation_maps", "sources", "SourceCodelist", frozenset({"3.0", "3.1"})),
    ("representation_maps", "targets", "TargetCodelist", frozenset({"3.0", "3.1"})),
)


def _check_required_content(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Refuse artefacts missing content the target format requires.

    The write-boundary half of the model's deliberate split: a field is
    optional so a partially-assembled artefact stays *storable*, and this
    re-asks the question when the artefact is about to become a document.
    Before #229 the answer was simply not asked, and eighteen (artefact,
    format) pairs serialised to documents the official schemas reject.
    """
    for message_field, attribute, element, versions in _REQUIRED_CONTENT:
        if version not in versions:
            continue
        for artefact in getattr(msg, message_field, ()):
            if getattr(artefact, attribute, None):
                continue
            issues.append(
                ValidationIssue(
                    path=f"{type(artefact).__name__}:{artefact.id}.{attribute}",
                    message=(
                        f"SDMX-ML {version} requires a <{element}> here, so {attribute} must not be empty; "
                        f"the artefact has no {element} to write"
                    ),
                )
            )


#: A check a caller may skip by name, to write on purpose what the target
#: schema forbids and the registries that exchange the format accept (GH-398).
#:
#: - ``"non-ncname-parent"``: a code whose parent id is not an NCName, written
#:   as SDMX-ML 3.0.0's ``<str:Parent>``. The 3.0.0 XSD types the element
#:   ``SingleNCNameIDType``, an erratum 3.1 fixes; .Stat NSI serves such
#:   parents in 3.0.0 and FMR accepts and serves them.
type Deviation = Literal["non-ncname-parent"]

#: Every `Deviation`, to refuse a name the type does not have at run time.
DEVIATIONS: Final[frozenset[Deviation]] = frozenset({"non-ncname-parent"})


def check_serialisable(
    msg: StructureMessage, *, version: str | None = None, allow: Collection[Deviation] = frozenset()
) -> None:
    """Raise unless every artefact in *msg* can be written to an SDMX format.

    Distinct from what *every* format requires of an artefact alone, which is
    refused as the artefact is built. This asks what the message and the
    target format require, a question that only matters at serialise time, so
    `serialize` calls it and `Registry.add` does not: a DSD with no dimensions
    is valid SDMX-JSON, and storable, and refused here when the target is
    SDMX-ML.

    A builder calls it before publishing, once per version its edition will be
    served in, so a structure that cannot be written fails the build and not a
    server's first ``/structure`` request:

        for version in ("2.1", "3.0"):
            sl.check_serialisable(sl.StructureMessage(...), version=version)

    Args:
        msg: The message about to be serialised.
        version: Target wire version. When given, also checks constraints that
            hold in one SDMX-ML version and not another — 2.1 is markedly
            narrower than 3.0, so a downgrade can fail where the artefact
            itself is perfectly valid.
        allow: Deviations to permit (`Deviation`), each skipping exactly one
            check. Every other check still runs.

    Raises:
        ValidationError: If any artefact cannot be represented on the wire.
        ValueError: If *allow* names a deviation `DEVIATIONS` does not hold.
    """
    unknown = sorted(set(allow) - DEVIATIONS)
    if unknown:
        err = f"unknown deviation(s) {unknown}; the known ones are {sorted(DEVIATIONS)}"
        raise ValueError(err)
    issues: list[ValidationIssue] = []
    check_duplicate_maintainables(msg, issues)
    for pa in msg.provision_agreements:
        _check_provision_agreement(pa, issues)
    if version is not None:
        _check_message_version(msg, version, issues, allow=frozenset(allow))
    if issues:
        raise ValidationError(issues)


def _check_latest_refs(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Outgoing references must carry a concrete version, in every format (#233).

    `SdmxUrn.version` defaults to the sentinel ``"latest"``, which stringifies
    with no ``(version)`` part at all. 3.0 references are URN strings whose
    pattern facets *require* the parenthesised version, so there the document
    is schema-invalid. 2.1's ``<Ref>`` makes the version optional — but its
    XSD documents an omitted ``version`` and ``maintainableParentVersion`` as
    *defaulting to 1.0*, so the same reference is valid and names ``1.0`` to
    any reader that follows the schema. 2.1 was exempt until that was read.

    Refusing here rather than substituting the referenced artefact's real
    version: a write that quietly changes which artefact a reference names is
    worse than one that stops. "latest" is a question ("whatever is newest at
    read time"), and a serialised reference has to be an answer.
    """
    why = {
        "2.1": "SDMX-ML 2.1 reads a reference with no version as version 1.0",
        "json": "SDMX-JSON requires one on every URN reference",
    }.get(version, f"SDMX-ML {version} requires one on every URN reference")
    for artefact in msg.all_artefacts():
        prefix = f"{type(artefact).__name__}:{getattr(artefact, 'id', '?')}"
        for path, ref in collect_refs(artefact, prefix):
            if ref.urn.is_latest:
                issues.append(
                    ValidationIssue(
                        path=path,
                        message=(
                            f"reference to {ref.urn.artefact_class}={ref.urn.agency}:{ref.urn.id} has no "
                            f"version, and {why}. "
                            'Build the reference with an explicit version instead of the "latest" default.'
                        ),
                    )
                )


def check_writable(version: str, target: str, *, artefact: str) -> None:
    """Refuse one maintainable's version that `target` cannot express.

    For the writers, which ask again for a caller that bypasses `serialize`;
    `check_serialisable` asks it of the whole message first, accumulated with
    everything else.

    Args:
        version: The artefact's version.
        target: `"2.1"`, `"3.0"`, `"3.1"` or `"json"`.
        artefact: The issue path naming the artefact, as `Codelist:CL_FREQ`.

    Raises:
        ValidationError: If `target` does not accept `version`.
    """
    reason = unwritable(version, target)
    if reason is not None:
        raise ValidationError([ValidationIssue(path=f"{artefact}.version", message=reason)])


def _check_artefact_versions(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Every maintainable's version must be one the target's grammar accepts (#319).

    The 2.1 and 3.0 grammars are not nested (`model/version.py`), so a version
    the store holds can be unwritable in the format chosen here. A refusal like
    any other: a `ValidationIssue`, accumulated, before a byte is written.
    """
    for artefact in msg.all_artefacts():
        if isinstance(artefact, MaintainableArtefact):
            reason = unwritable(artefact.version, version)
            if reason is not None:
                issues.append(ValidationIssue(path=f"{type(artefact).__name__}:{artefact.id}.version", message=reason))


def _check_ref_versions(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Every outgoing reference's version must be one the target can name (#429).

    `_check_artefact_versions` asks it of an artefact's own version; nothing
    asked it of the versions artefacts *reference*, and every writer copied
    them through. A reference can also late-bind (`1.0+.0`), which no artefact
    version can, so the grammar is `version.unreferenceable`'s rather than
    `unwritable`'s. Refused rather than rewritten: resolving a wildcard to a
    concrete version changes which artefact the reference names, the same
    objection `_check_latest_refs` makes.
    """
    for artefact in msg.all_artefacts():
        prefix = f"{type(artefact).__name__}:{getattr(artefact, 'id', '?')}"
        for path, ref in collect_refs(artefact, prefix):
            if ref.urn.is_latest:
                continue
            reason = unreferenceable(ref.urn.version, version)
            if reason is not None:
                issues.append(ValidationIssue(path=path, message=f"{ref.urn}: {reason}"))


def _referenceable(package: str, artefact_class: str, version: str) -> bool:
    if version == "2.1":
        return artefact_class in CLASSES_21 and package in PACKAGES_21
    pairs = {"3.0": PAIRS_30, "3.1": PAIRS_31, "json": PAIRS_JSON}[version]
    return (package, artefact_class) in pairs


#: A 2.1 container's members are references in the model and *nested* on the
#: wire — a StructureSet writes its maps inside itself, a HierarchicalCodelist
#: its hierarchies — so no `Ref` is written for them, and their classes are not
#: a reference's to check. (3.x refuses both containers outright.)
_NESTED_ON_WRITE = {"StructureSet": "maps", "HierarchicalCodelist": "hierarchies"}


def _local_in_21(path: str, version: str) -> bool:
    """A 2.1 component map's value map: named by a local id or written inline, never as a `Ref` (#422)."""
    return version == "2.1" and path.startswith("StructureMap:") and path.endswith(".representation_map")


def _converted_in_21(path: str, version: str) -> bool:
    """A reference 2.1 writes as the class it stands for there (#421).

    A metadata provision agreement's provider and a metadata constraint's are
    named as the data provider each is written as, and a metadata constraint's
    agreements as the provision agreements they are written as (GH-23).
    """
    if version != "2.1":
        return False
    if path.startswith("MetadataProvisionAgreement:"):
        return path.endswith(".metadata_provider")
    return path.startswith("MetadataConstraint:") and (
        path.endswith(".attachment.metadata_provider") or ".attachment.metadata_provision_agreements[" in path
    )


def _enumerates(path: str) -> bool:
    """True when a reference's path is an enumeration: a representation, or a representation map's end."""
    field = path.rsplit(".", 1)[-1].split("[", 1)[0]
    return field in {"representation", "core_representation"} or (
        path.startswith("RepresentationMap:") and field in {"sources", "targets"}
    )


def _check_ref_classes(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Every outgoing reference must name a class the target defines (#430).

    A reference is written as its URN's package and class, unchecked. BIS
    categorises Fusion Metadata Registry artefacts SDMX does not define —
    `publicationtable.PublicationTable`, `pdq.PreDefinedQuery` — and the
    reader keeps them faithfully, as it should; writing them produced 209
    categorisations every format rejects. Refused rather than dropped: there
    is no valid form to write, and dropping the reference would change what
    the artefact says.
    """
    for artefact in msg.all_artefacts():
        prefix = f"{type(artefact).__name__}:{getattr(artefact, 'id', '?')}"
        nested = _NESTED_ON_WRITE.get(type(artefact).__name__)
        for path, ref in collect_refs(artefact, prefix):
            urn = ref.urn
            if (
                (nested is not None and path.startswith(f"{prefix}.{nested}["))
                or _local_in_21(path, version)
                or _converted_in_21(path, version)
            ):
                continue
            if version == "json" and _enumerates(path) and (urn.package, urn.artefact_class) == ENUMERATION_PAIR_JSON:
                continue
            if not _referenceable(urn.package, urn.artefact_class, version):
                label = "SDMX-JSON" if version == "json" else f"SDMX-ML {version}"
                issues.append(
                    ValidationIssue(
                        path=path,
                        message=(
                            f"{urn}: {urn.package}.{urn.artefact_class} is not a class {label} can reference "
                            "— a registry's own artefact type has no SDMX form; remove the reference"
                        ),
                    )
                )


def _check_message_version(
    msg: StructureMessage, version: str, issues: list[ValidationIssue], *, allow: frozenset[Deviation]
) -> None:
    """Constraints that hold in one SDMX-ML version and not another, less the deviations *allow* names."""
    _check_artefact_versions(msg, version, issues)
    _check_ref_classes(msg, version, issues)
    _check_ref_versions(msg, version, issues)
    _check_latest_refs(msg, version, issues)
    _check_required_content(msg, version, issues)
    for mdf in msg.metadataflows:
        _check_metadataflow_targets(mdf, version, msg.metadata_structures, issues)
    for mpa in msg.metadata_provision_agreements:
        _check_metadata_provision_refs(mpa, version, issues)
    _check_metadata_provision_in_21(msg, version, issues)
    for msd in msg.metadata_structures:
        _check_msd_in_21(msd, version, issues)
    _check_representation_map_in_21(msg, version, issues)
    _check_structure_map_in_21(msg, version, issues)
    _check_text_format_mappings_in_21(msg, version, issues)
    for dsd in msg.data_structures:
        _check_measure_dimension_version(dsd, f"DataStructure:{dsd.id}", version, issues)
        _check_dsd_21_only(dsd, f"DataStructure:{dsd.id}", version, issues)
        _check_version_specific(dsd, f"DataStructure:{dsd.id}", version, issues)
        _check_usage_links(dsd, f"DataStructure:{dsd.id}", version, issues)
    _check_constraints_in(msg, version, issues)
    if version == "json":
        _check_links_in_json(msg.all_artefacts(), issues)
    if version == "3.0" and "non-ncname-parent" not in allow:
        for codelist in msg.codelists:
            _check_code_parents_in_30(codelist, issues)
    _check_extensions_in_21(msg, version, issues)
    _check_wildcards_in_json(msg, version, issues)
    _check_containers_in_21(msg, version, issues)
    _check_availability_in_31(msg, version, issues)
    if version in {"3.0", "3.1"}:
        for hierarchy in msg.hierarchies:
            _check_hierarchy_node_ids_in_3x(hierarchy, version, issues)
    _check_unit_scheme_version(msg, version, issues)


def _check_unit_scheme_version(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """An organisation unit scheme at a version other than 1.0 has no 3.x or SDMX-JSON form (#469).

    SDMX-ML 2.1 lets an organisation unit scheme carry any version, unlike the
    three fixed-id schemes, which it pins to 1.0 (#416). 3.0 and 3.1 prohibit
    ``version`` on every organisation scheme (`OrganisationSchemeBaseType`), and
    SDMX-JSON makes it the const ``1.0``. So a valid 2.1 scheme at 2.0 reads
    whole, and is refused here rather than written without its version and read
    back as 1.0.
    """
    if version not in {"3.0", "3.1", "json"}:
        return
    issues.extend(
        ValidationIssue(
            path=f"OrganisationUnitScheme:{scheme.id}.version",
            message=(
                f"SDMX-ML 3.x prohibits a version on an organisation scheme and SDMX-JSON fixes it to "
                f"{FIXED_SCHEME_VERSION!r}, so this scheme at {scheme.version!r} has no {version} form; "
                "write SDMX-ML 2.1, which carries it"
            ),
        )
        for scheme in msg.organisation_unit_schemes
        if scheme.version != FIXED_SCHEME_VERSION
    )


#: What SDMX-JSON's ``links`` already spells, so a `Link` with the relation
#: would come back as something else (#422): ``self`` is the artefact's own
#: URN, and the first ``describedby`` its ``@uri``.
_JSON_SELF_REL = "self"
_JSON_URI_REL = "describedby"


def _check_links_in_json(artefacts: Iterable[object], issues: list[ValidationIssue]) -> None:
    """Links SDMX-JSON cannot carry as links (#422).

    Its ``links`` array holds the artefact's identity and ``@uri`` too, so a
    `Link` spelt as either would be read back as that instead: a ``self`` link
    always, a ``describedby`` one when there is no uri ahead of it. And its
    schema types a link's ``urn`` as an SDMX URN, where SDMX-ML takes any URI.
    """
    for artefact in artefacts:
        label: object = getattr(artefact, "id", "")
        for path, holder, field_name in _link_fields(artefact, f"{type(artefact).__name__}:{label}", set()):
            links: tuple[Link, ...] = getattr(holder, field_name)
            uri: object = getattr(holder, field_name.removesuffix("links") + "uri", None)
            for i, link in enumerate(links):
                at = f"{path}[{i}]"
                if link.rel == _JSON_SELF_REL or (link.rel == _JSON_URI_REL and uri is None):
                    issues.append(
                        ValidationIssue(
                            path=f"{at}.rel",
                            message=(
                                f"SDMX-JSON reads a {link.rel!r} link as the artefact's "
                                f"{'URN' if link.rel == _JSON_SELF_REL else 'uri'}, not as a link"
                            ),
                        )
                    )
                if link.urn is not None and not _is_sdmx_urn(link.urn):
                    issues.append(
                        ValidationIssue(
                            path=f"{at}.urn",
                            message=f"SDMX-JSON types a link's urn as an SDMX URN, and {link.urn!r} is not one",
                        )
                    )


def _is_sdmx_urn(text: str) -> bool:
    try:
        SdmxUrn.parse(text)
    except ValueError:
        return False
    return True


def _link_fields(obj: object, prefix: str, seen: set[int]) -> Iterator[tuple[str, object, str]]:
    """Every non-empty `links` field `obj` reaches: its path, its holder and its name (#422).

    Descends by `link_fields`, so a field that cannot hold a link — every
    field of a `Code` but its links — is never read.
    """
    oid = id(obj)
    if oid in seen:
        return
    seen.add(oid)
    for name in link_fields(type(obj)):
        value: object = getattr(obj, name, None)
        if value is None or isinstance(value, Ref):
            continue
        path = f"{prefix}.{name}"
        if name == "links" or name.endswith("_links"):
            if value:
                yield path, obj, name
        elif isinstance(value, (ItemList, ArtefactList, list, tuple)):
            for index, item in enumerate(value):
                if _may_hold_links(item):
                    yield from _link_fields(item, element_path(path, item, index), seen)
        elif attrs.has(type(value)):
            yield from _link_fields(value, path, seen)


def _may_hold_links(item: object) -> bool:
    """Whether walking `item` could find a link.

    It could when it is an artefact rather than a `Ref`, and one of its
    link-bearing fields holds something. Checked before descending, so an item with nothing to find, nearly every
    code of a codelist, costs no path string or generator (#462).
    """
    if not attrs.has(type(item)) or isinstance(item, Ref):
        return False
    return any(getattr(item, field, None) for field in link_fields(type(item)))


def _check_constraints_in(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """Both constraint artefacts, as *version* can write them."""
    for dc in msg.constraints:
        _check_attachment_in(dc.attachment, f"DataConstraint:{dc.id}.attachment", version, issues, content=True)
        _check_cube_region_inclusion(dc, version, issues)
        _check_constraint_in_31(dc, version, issues)
        check_empty_keys_in_ml(dc, version, issues)
        check_cascade_in_2_1(dc, version, issues)
    for ac in msg.attachment_constraints:
        path = f"AttachmentConstraint:{ac.id}.attachment"
        _check_attachment_in(ac.attachment, path, version, issues, content=version != "2.1")
    for mc in msg.metadata_constraints:
        _check_metadata_attachment_in(mc.attachment, f"MetadataConstraint:{mc.id}.attachment", version, issues)


#: Each metadata-constraint attachment alternative, and the SDMX-ML versions with an element for it (GH-23).
#: No version can name a metadata set: 2.1 names one by provider and id, with no
#: URN to write one from; 3.1 has no element; and 3.0's `MetadataSetReferenceType`
#: restricts `StructureReferenceType`, whose patterns allow only a structure URN,
#: so no metadata set URN satisfies both and none validates.
_METADATA_ATTACHMENT_VERSIONS = {
    "metadata_sets": (),
    "simple_data_sources": ("2.1", "3.0"),
    "queryable_data_sources": ("2.1", "3.0"),
}


def _check_metadata_attachment_in(
    attachment: MetadataConstraintAttachment, path: str, version: str, issues: list[ValidationIssue]
) -> None:
    """Refuse what of a metadata constraint's attachment *version* has no element for (GH-23).

    SDMX-JSON is checked as 3.1 is: its output validates against SDMX-JSON 2.1
    too, which removed the same alternatives.
    """
    if version not in {"2.1", "3.0", "3.1", "json"}:
        return
    for name, versions in _METADATA_ATTACHMENT_VERSIONS.items():
        if getattr(attachment, name) and version not in versions:
            message = f"{_wire_name(version)} attaches a metadata constraint to no {name.replace('_', ' ')}"
            if name == "metadata_sets" and version == "3.0":
                message = (
                    "SDMX-ML 3.0's MetadataSetReferenceType accepts no metadata set URN: it restricts "
                    "StructureReferenceType, which allows only a structure URN"
                )
            issues.append(ValidationIssue(path=f"{path}.{name}", message=message))
    if version == "2.1" and len(attachment.simple_data_sources) > 1:
        count = len(attachment.simple_data_sources)
        message = f"SDMX-ML 2.1 attaches a ContentConstraint to at most one simple data source, not {count}"
        issues.append(ValidationIssue(path=f"{path}.simple_data_sources", message=message))


def _check_extensions_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """An extending codelist reaches SDMX-ML 2.1 only with what it inherits (#421).

    2.1 has no codelist extension, so the writer inlines the inherited codes
    (`Codelist.apply_extensions`). That needs each extended codelist: a
    resolved reference, or one in the same message. Without it the 2.1
    codelist would silently hold only its own codes, which is what it did
    before #421 — so it is refused instead.
    """
    if version != "2.1":
        return
    for codelist in msg.codelists:
        missing = unresolved_extensions(codelist, msg.codelists)
        if not missing:
            continue
        issues.append(
            ValidationIssue(
                path=f"Codelist:{codelist.id}.extensions",
                message=(
                    f"SDMX-ML 2.1 has no codelist extension, so the inherited codes are written inline, but "
                    f"{len(missing)} extended codelist(s) are neither resolved nor in the message: "
                    f"{', '.join(missing)}. Resolve them, add them to the message, or write SDMX-ML 3.x"
                ),
            )
        )


def _check_wildcards_in_json(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """A wildcarded member value reaches SDMX-JSON only spelled out (#451).

    SDMX-JSON's member value is a plain id, so the writer writes a `%`
    pattern as the codes it matches (`Codelist.expand_wildcards`). That needs
    the extended codelist, resolved or in the message, and a match: written
    as it stood, the pattern made the document schema-invalid.
    """
    if version != "json":
        return
    issues.extend(
        ValidationIssue(
            path=f"Codelist:{codelist.id}.extensions",
            message=(
                "SDMX-JSON has no wildcarded member value, so each is written as the codes it matches, "
                f"but {'; '.join(misfits)}. Resolve the extended codelist, add it to the message, "
                "or write SDMX-ML 3.x"
            ),
        )
        for codelist in msg.codelists
        if (misfits := wildcard_misfits(codelist, msg.codelists))
    )


#: What SDMX-ML 2.1 nests in a container: a hierarchy, or one of the maps.
type _Nested = (
    Hierarchy
    | RepresentationMap
    | StructureMap
    | ConceptSchemeMap
    | CategorySchemeMap
    | OrganisationSchemeMap
    | ReportingTaxonomyMap
)


def _check_containers_in_21(msg: StructureMessage, version: str, issues: list[ValidationIssue]) -> None:
    """A hierarchy or map in its 2.1 container must come back from SDMX-ML 2.1 as itself (#421).

    2.1 nests a hierarchy in a HierarchicalCodelist and a map in a
    StructureSet, so what 3.0 made maintainable about each is its container's:
    a reader gives it the container's agency, version, validity and
    external-reference attributes, and the id `member_id` composes. One read
    from 2.1 always agrees; one built by hand may not, and would silently come
    back as a different artefact.
    """
    if version != "2.1":
        return
    nested: list[_Nested] = [
        *msg.hierarchies,
        *msg.representation_maps,
        *msg.structure_maps,
        *msg.concept_scheme_maps,
        *msg.organisation_scheme_maps,
        *msg.category_scheme_maps,
        *msg.reporting_taxonomy_maps,
    ]
    by_urn = {str(artefact_urn(member)): member for member in nested}
    containers: list[tuple[HierarchicalCodelist | StructureSet, str, tuple[Ref[object], ...]]] = [
        *((hcl, "hierarchies", hcl.hierarchies) for hcl in msg.hierarchical_codelists),
        *((structure_set, "maps", structure_set.maps) for structure_set in msg.structure_sets),
    ]
    for container, field_name, refs in containers:
        for ref in refs:
            member = by_urn.get(str(ref.urn))
            if member is None:
                continue
            differ = [name for name, agrees in _agrees_with_container(member, container) if not agrees]
            if differ:
                issues.append(
                    ValidationIssue(
                        path=f"{type(container).__name__}:{container.id}.{field_name}",
                        message=(
                            f"SDMX-ML 2.1 reads {type(member).__name__} {member.id} back with its container's "
                            f"{', '.join(differ)}, not its own. Make them agree — the id as "
                            f"'<id>@{container.id}' — or write it without the container"
                        ),
                    )
                )


def _agrees_with_container(member: _Nested, container: HierarchicalCodelist | StructureSet) -> list[tuple[str, bool]]:
    """Each field a 2.1 reader takes from the container, and whether `member` already has it."""
    return [
        ("id", inner_id(member.id, container.id) is not None),
        ("agency", member.agency_id == container.agency_id),
        ("version", member.version == container.version),
        ("valid_from", member.valid_from == container.valid_from),
        ("valid_to", member.valid_to == container.valid_to),
        ("is_external_reference", member.is_external_reference == container.is_external_reference),
        ("service_url", member.service_url == container.service_url),
        ("structure_url", member.structure_url == container.structure_url),
    ]


def _check_code_parents_in_30(codelist: Codelist, issues: list[ValidationIssue]) -> None:
    """A code's parent must be an NCName id to be written as SDMX-ML 3.0.0 (#432).

    A schema erratum, not a rule: 3.0.0 types `<Parent>` as
    `SingleNCNameIDType` (`NCNAME_RE`) (`[A-Za-z][A-Za-z0-9_-]*`) while a code's own `@id`
    is any `IDType` (`[A-Za-z0-9_@$-]+`), so `<Code id="_T">` is valid 3.0.0
    and a child of it cannot be written. 3.1.0 types `<Parent>` as `IDType`;
    2.1 never narrowed it. `_T` — SDMX's "total" — is the usual case, at every
    registry with code hierarchies (OECD alone has 18,562).

    Refused rather than dropped: losing `<Parent>` flattens the hierarchy, and
    3.1 carries it. One issue per codelist, since a registry's codelist can
    hold thousands. `check_serialisable(..., allow={"non-ncname-parent"})`
    skips this check, to write what .Stat NSI and FMR exchange (GH-398).
    """
    bad = [code for code in codelist.codes if code.parent_id is not None and not NCNAME_RE.match(code.parent_id)]
    if not bad:
        return
    shown = ", ".join(f"{code.id} (parent {code.parent_id!r})" for code in bad[:3])
    more = f" and {len(bad) - 3} more" if len(bad) > 3 else ""
    issues.append(
        ValidationIssue(
            path=f"Codelist:{codelist.id}.codes[].parent_id",
            message=(
                f"{len(bad)} code(s) have a parent SDMX-ML 3.0 cannot name: {shown}{more}. 3.0.0 types "
                "<Parent> as an NCName id ([A-Za-z][A-Za-z0-9_-]*) though a code's own id may start with any "
                "id character — a schema erratum fixed in 3.1. Write SDMX-ML 3.1 or 2.1 instead, or pass "
                "allow={'non-ncname-parent'} to write the parents as .Stat NSI and FMR exchange them"
            ),
        )
    )


def _check_hierarchy_node_ids_in_3x(hierarchy: Hierarchy, version: str, issues: list[ValidationIssue]) -> None:
    """A node id may appear once in a whole hierarchy to be written as SDMX-ML 3.x (#439).

    `Hierarchiy_UniqueHierarchicalCode` selects ``.//structure:HierarchicalCode``
    — every descendant, not the siblings — in both 3.0 and 3.1, while 2.1 and
    the model identify a node by its path, so a repeat in another branch is
    valid to hold. BIS numbers its nodes per level (``1``, ``1/1``), OECD puts
    ``MR`` at a root and under ``TYPO_METRO``; neither has a 3.x form.

    Refused rather than renamed: the node id is what a reader matches on, and
    there is no id the writer could invent that would still mean the same
    node. One issue per hierarchy.
    """
    paths_of: dict[str, list[str]] = {}
    for node in hierarchy.codes:
        paths_of.setdefault(node.id, []).append(hierarchy.path_of(node))
    repeated = {node_id: paths for node_id, paths in paths_of.items() if len(paths) > 1}
    if not repeated:
        return
    shown = "; ".join(f"{node_id} at {', '.join(paths[:2])}" for node_id, paths in list(repeated.items())[:3])
    more = f" and {len(repeated) - 3} more" if len(repeated) > 3 else ""
    issues.append(
        ValidationIssue(
            path=f"Hierarchy:{hierarchy.id}.codes[].id",
            message=(
                f"{len(repeated)} node id(s) repeat in another branch: {shown}{more}. SDMX-ML {version} requires a "
                "node id to be unique across the whole hierarchy, where 2.1 asks it only of siblings — write "
                "SDMX-ML 2.1 instead"
            ),
        )
    )


#: SDMX-JSON's *metadata* schema pins ``VersionType`` to strict semantic
#: versioning; its *structure* schema uses SDMX-ML 3.0's two patterns (this
#: comment said "no pattern at all" until #417, which is how the structure
#: writer came to check nothing). So ``"1.0"`` —
#: the model default, and perfectly valid in SDMX-ML — cannot be written to
#: SDMX-JSON on a MetadataSet, and a default-constructed set had no valid JSON
#: form (#234). `version._SEMANTIC_RE` is that type's pattern.
_SEMVER_RE = _SEMANTIC_RE

#: Artefact classes the 3.0 message header can carry, from the choice in
#: ``GenericMetadataStructureType``. A MetadataProvisionAgreement URN matches
#: none of the three pattern facets — ``ProvisionAgreementReferenceType`` is
#: the *data* agreement — so an unresolved MPA-structured set cannot state its
#: structure in the header.
#: What a `MetadataSet.structure` may reference. `MetadataSetType` sequences a
#: choice of ``MetadataProvisionAgreement`` or ``Metadataflow`` and offers no
#: third option, and SDMX-JSON's metadata schema agrees — both reject a
#: MetadataStructure reference in this position (#232).
#:
#: Not to be confused with the message *header*, whose ``<mes:Structure>`` does
#: carry the MSD. The writer derives that from this reference; conflating the
#: two is what let an MSD reference through to be written as a
#: ``<md:Metadataflow>`` holding an MSD URN, which every schema rejects.
_SET_STRUCTURE_CLASSES = {"Metadataflow", "MetadataProvisionAgreement"}


def _unresolvable_mpa(ms: MetadataSet) -> bool:
    """True if *ms* names a MetadataProvisionAgreement with no reachable MSD.

    The 3.0 writer puts the *MSD* URN in the header, walking
    MPA -> Metadataflow -> MetadataStructure when the in-memory graph allows,
    and otherwise falling back to the reference's own URN. That fallback has no
    valid slot for a MetadataProvisionAgreement: ``GenericMetadataStructureType``
    offers ProvisionAgreement (``.registry.ProvisionAgreement=``), StructureUsage
    (Metadataflow) or Structure (MetadataStructure), and an MPA URN matches none
    of those pattern facets.

    Mirrors the writer's own walk rather than importing it — validation must not
    depend on a format module. Found by #232 extending the MetadataSet strategy
    to draw both arms of the schema's choice; it had only ever drawn
    Metadataflow, so this branch was never generated.
    """
    if ms.structure.urn.artefact_class != "MetadataProvisionAgreement":
        return False
    if not ms.structure.resolved:
        return True
    mpa = ms.structure()
    flow: Ref[object] | None = getattr(mpa, "metadataflow", None)
    if flow is None or not flow.resolved:
        return True
    return getattr(flow(), "structure", None) is None


def _check_metadata_set_in_json(ms: MetadataSet, prefix: str, issues: list[ValidationIssue]) -> None:
    """What SDMX-JSON's metadata schema asks of a set beyond SDMX-ML's: a semantic version, and links (#422)."""
    if not _SEMVER_RE.match(ms.version):
        issues.append(
            ValidationIssue(
                path=f"{prefix}.version",
                message=(
                    f"SDMX-JSON metadata requires a semantic version (x.y.z), got {ms.version!r}; "
                    "valid in SDMX-ML, which states no such pattern"
                ),
            )
        )
    _check_links_in_json([ms], issues)


def check_metadata_serialisable(msg: MetadataMessage, *, version: str | None = None) -> None:
    """Raise unless every metadata set in *msg* can be written to *version*.

    The `check_serialisable` of the reference-metadata side. `serialize`
    previously returned early for a `MetadataMessage`, so metadata payloads
    reached the wire with no check of any kind — neither well-formedness nor
    writability (#234).

    Args:
        msg: The message about to be serialised.
        version: Target wire form — ``"2.1"``, ``"3.0"`` or ``"json"``. When
            given, also checks constraints that hold in one and not the others.

    Raises:
        ValidationError: If any set cannot be represented on the wire.
    """
    issues: list[ValidationIssue] = []
    for ms in msg.metadata_sets:
        prefix = f"MetadataSet:{ms.id}"
        # MetadataSetType sequences choice(flow|provision), Target (1..n),
        # Attribute (1..n) — so a set that names a structure must also name
        # what the metadata is *about*. SDMX-JSON agrees.
        if not ms.targets:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.targets",
                    message=(
                        "a MetadataSet must reference at least one target; SDMX-ML 3.0 and SDMX-JSON both require it"
                    ),
                )
            )
        # Same rule as `_check_latest_refs` on the structure side (#233), and
        # for the same reason: a target is a URN string on the wire, and
        # `MetadataTargetUrnType`'s facet requires the parenthesised version.
        # There is no 2.1 escape hatch here — SDMX 3.0 dropped the v2.1
        # MetadataReport layer, so every form this message has is a 3.x one.
        for index, target in enumerate(ms.targets):
            if target.urn.is_latest:
                issues.append(
                    ValidationIssue(
                        path=f"{prefix}.targets[{index}]",
                        message=(
                            f"target {target.urn.artefact_class}={target.urn.agency}:{target.urn.id} has no "
                            "version, and both SDMX-ML 3.0 and SDMX-JSON require one on a target URN. "
                            'Build the reference with an explicit version instead of the "latest" default.'
                        ),
                    )
                )
        if ms.structure.urn.is_latest:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.structure",
                    message=(
                        f"the structure reference {ms.structure.urn.artefact_class}="
                        f"{ms.structure.urn.agency}:{ms.structure.urn.id} has no version, "
                        "which SDMX-ML 3.0 and SDMX-JSON both reject."
                    ),
                )
            )
        if version == "json":
            _check_metadata_set_in_json(ms, prefix, issues)
        if version == "3.0" and _unresolvable_mpa(ms):
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.structure",
                    message=(
                        "a MetadataSet bound to a MetadataProvisionAgreement can only be written to "
                        "SDMX-ML 3.0 when the agreement resolves through to its MetadataStructure: the "
                        "message header's choice is ProvisionAgreement, StructureUsage or Structure, and "
                        "a MetadataProvisionAgreement URN matches none of their patterns. Resolve the "
                        "reference, or bind the set to its Metadataflow instead."
                    ),
                )
            )
        if ms.structure.urn.artefact_class not in _SET_STRUCTURE_CLASSES:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.structure",
                    message=(
                        f"a MetadataSet may reference a Metadataflow or a MetadataProvisionAgreement, "
                        f"not a {ms.structure.urn.artefact_class}; SDMX-ML 3.0 and SDMX-JSON both "
                        "state that choice and neither has an element for anything else"
                    ),
                )
            )
    if issues:
        raise ValidationError(issues)
