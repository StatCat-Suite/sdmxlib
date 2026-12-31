"""Record the registry rules FMR enforces beyond the XSD, for the migration's FMR target.

Loading a .Stat space into FMR 12.5.0 showed four behaviours the
oracle's documents do not exercise. Each is recorded here against a small
message of its own, so the replay test (`test_fmr_registry_rules.py`) and the
migration's FMR rules rest on what FMR did rather than on a note:

- an `Actual` DataConstraint is refused;
- a later final version that removes codes from the one before is refused
  short of the next major and accepted at it or past it, and one that only
  adds codes is accepted; a version below the latest is judged against the
  final version numbered before it; and a concept scheme, a category
  scheme and a value list are versioned the same way; and a DSD and
  an MSD, each at 1.0.0, then at 1.1.0 with one kind of change, then at
  2.0.0, to find which changes FMR needs the next major for; and a
  dataflow, a metadataflow, a provision agreement and a metadata provision
  agreement the same way, the change a move of the structure, dataflow or
  metadataflow it references, its name or an annotation; and each of
  those at 1.0.1, a patch version, as are an item scheme that adds an item
  at 1.0.3 and a concept that changes its representation, its parent or its
  name;
- a concept scheme at a final, a draft, a major-0 and a legacy version
  referencing a draft, a major-0 and a legacy codelist;
- an attribute's related dimensions come back in the DSD's order;
- a metadata attribute's ``isMultiLingual="false"`` comes back true;
- a code whose parent is not an NCName (``1``, ``_T``) is accepted in
  SDMX-ML 3.0.0, which the XSD forbids, and served back with its parent;
- a facet-only representation on an attribute or a concept, and an
  observation attribute, served back, and each text format sent
  multilingual as well, a metadata attribute's occurrence bounds, and a
  component's and a concept's;
- a metadata attribute nested in another, each represented each way at
  ``0..1`` and ``0..unbounded``, served back, and the same metadata
  structure sent again under ``APPEND``;
- each feature of a cube region and a key set, one per constraint, and a
  region component's and each value's cascade and language;
- links, annotation URLs, a uri and isExternalReference, one variant per
  codelist;
- a text format's start and end time in each spelling;
- a maintainable id with lower-case letters, and a second one differing from
  it only by case;
- under ``APPEND``, each kind of version sent to a registry holding a stable,
  a draft, a major-0 or a legacy version of the artefact, the held version
  sent again, identical and with each kind of difference, and two stable
  versions in one message;
- under ``APPEND``, one message of an artefact the registry lacks and one it
  holds, identical and changed; a reference to an artefact neither sent nor
  held; and a sub-agency scheme whose maintainer no scheme declares;
- a metadata structure whose metadata attributes share a concept id, at the
  top level, from two concept schemes, and nested;
- a data structure with an attribute, a measure or a dimension whose id is
  ``TIME_PERIOD``;
- a constraint whose cube region or key set names a code the component's
  codelist lacks, one place per constraint;
- under ``REPLACE``, a version sent to a registry holding a higher or a
  lower version of the artefact, of each kind of version and artefact, and a
  message of two versions;
- under ``REPLACE``, a version that adds or removes a code sent to a
  registry holding a draft, a major-0, a legacy or several stable versions
  of the codelist, and two such versions in one message;
- a version the registry does not hold of a codelist it holds at a stable
  version, higher, lower and a draft, sent under ``APPEND`` and under
  ``REPLACE``, a new referrer of one appended after it, and the held
  version and a held draft sent again with other content under each;
- an agency scheme the registry holds, sent under ``APPEND`` and under
  ``REPLACE``, with a codelist for an agency each leaves declared or not, and
  ``SDMX:AGENCIES`` as FMR serves it once the setup has replaced it;
- two sources that each hold a version below one of the other's, loaded one
  after the other, and as one load in submission order under ``REPLACE``
  and under ``APPEND``.

Writes ``<version>/registry-rules/`` beside the oracle's recordings: each
document sent, FMR's outcome for it, and what FMR then serves.
"""

# The migration target is GH-407 and the .Stat load GH-399. The outcomes are
# recorded in the issue beside each probe: the version rules in `steps()`, the
# read-back probes in GH-442, GH-447, GH-443 and GH-452, the append probes in
# GH-673 and the agency scheme probes in GH-674.

import json
from collections.abc import Callable, Collection, Iterable
from pathlib import Path

import attrs
from attrs import frozen

from bench.fmr import documents
from bench.fmr.record import FORMATS, RECORDINGS, Fmr, outcome
from sdmxlib.formats import to_xml
from sdmxlib.migration import Target, plan
from sdmxlib.migration._fmr_stability import stable
from sdmxlib.model._order import submission_order
from sdmxlib.model.annotations import Annotation, Annotations, AnnotationURL
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.category import Category, CategoryScheme
from sdmxlib.model.codelist import CascadeSelection, Code, Codelist
from sdmxlib.model.concept import Concept, ConceptScheme
from sdmxlib.model.constraint import (
    ComponentValueSet,
    ConstraintAttachment,
    CubeRegion,
    DataConstraint,
    DataKey,
    DataKeySet,
    KeyValue,
    RegionValue,
    TimeBound,
    TimeRange,
)
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import AttachmentLevel, Attribute, DataStructure, Dimension, Measure, TimeDimension
from sdmxlib.model.link import Link
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.organisation import (
    Agency,
    AgencyScheme,
    DataProvider,
    DataProviderScheme,
    MetadataProvider,
    MetadataProviderScheme,
)
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref, artefact_urn
from sdmxlib.model.representation import Facet
from sdmxlib.model.validation import Deviation
from sdmxlib.model.valuelist import ValueItem, ValueList

_AGENCY = "AG"
#: The target the documents are written for, as a migration loads them.
_TARGET = Target.fmr("12.5.0")


def base() -> StructureMessage:
    """A DSD whose attribute relates to its dimensions out of order, its flow, and an MSD with a monolingual facet."""
    concepts = ConceptScheme(
        id="CS",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "concepts"},
        concepts=[Concept(id=c, name={"en": c}) for c in ("D1", "D2", "A1", "OBS", "MA")],
    )
    codes = Codelist(
        id="CL",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "codes"},
        codes=[Code(id=c, name={"en": c}) for c in "XY"],
    )
    dsd = DataStructure(
        id="DSD",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "dsd"},
        dimensions=[
            Dimension(id=d, concept=concepts.ref_to(d), local_representation=Ref.to(codes)) for d in ("D1", "D2")
        ],
        attributes=[
            Attribute(
                id="A1",
                concept=concepts.ref_to("A1"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D2", "D1"],
            )
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    flow = Dataflow(id="DF", maintainer=_AGENCY, version="1.0.0", name={"en": "flow"}, structure=Ref.to(dsd))
    msd = MetadataStructure(
        id="MSD",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "msd"},
        attributes=[
            MetadataAttribute(
                id="MA", concept=concepts.ref_to("MA"), local_representation=Facet(type="String", is_multilingual=False)
            )
        ],
    )
    return StructureMessage(
        concept_schemes=[concepts],
        codelists=[codes],
        data_structures=[dsd],
        dataflows=[flow],
        metadata_structures=[msd],
    )


def actual(base: StructureMessage) -> StructureMessage:
    """An Actual constraint on the base's flow."""
    (flow,) = base.dataflows
    constraint = DataConstraint(
        id="CC_ACTUAL",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "actual"},
        constraint_type="Actual",
        attachment=ConstraintAttachment(dataflows=[Ref.to(flow)]),
        regions=[CubeRegion(keys=[KeyValue(dimension_id="D1", values=["X"])])],
    )
    return StructureMessage(constraints=[constraint])


def _codelist(version: str, codes: str, id_: str = "CL_V") -> StructureMessage:
    return StructureMessage(
        codelists=[
            Codelist(
                id=id_,
                maintainer=_AGENCY,
                version=version,
                name={"en": "versioned"},
                codes=[Code(id=c, name={"en": c}) for c in codes],
            )
        ]
    )


def _versioned(version: str, codes: str, id_: str, langs: tuple[str, ...]) -> Codelist:
    """A codelist with a code per letter of *codes*, each named in every one of *langs*."""
    return Codelist(
        id=id_,
        maintainer=_AGENCY,
        version=version,
        name={"en": "versioned"},
        codes=[Code(id=c, name={lang: f"{c} {lang}" for lang in langs}) for c in codes],
    )


#: The legacy and semantic versions of one codelist a 2.1 message can hold
#: together: the legacy one named in English, the semantic one in two
#: languages, so what FMR serves shows which of the two it kept.
_PAIR = {"1.0": ("en",), "1.0.0": ("en", "fr")}


def _pair_member(id_: str, version: str) -> StructureMessage:
    return StructureMessage(codelists=[_versioned(version, "AB", id_, _PAIR[version])])


def _pair_referrer(version: str) -> StructureMessage:
    """A concept scheme at *version* referencing CL_PAIR at the same version."""
    codelist = _versioned(version, "AB", "CL_PAIR", _PAIR[version])
    return StructureMessage(
        concept_schemes=[
            ConceptScheme(
                id=f"CS_PAIR_{version.replace('.', '_')}",
                maintainer=_AGENCY,
                version=version,
                name={"en": "referrer"},
                concepts=[Concept(id="C", name={"en": "C"}, core_representation=Ref.to(codelist))],
            )
        ]
    )


#: The versioned item schemes other than a codelist, each recorded removing
#: items short of the next major. 3.x fixes the organisation schemes
#: at version 1.0, so none of them has a later version.
SCHEMES = ("conceptscheme", "categoryscheme", "valuelist")


def _scheme(kind: str, version: str, items: str, suffix: str = "V") -> StructureMessage:
    """One *kind* of item scheme at *version*, holding an item per letter of *items*."""
    name = {"en": "versioned"}
    match kind:
        case "conceptscheme":
            concepts = [Concept(id=i, name={"en": i}) for i in items]
            return StructureMessage(
                concept_schemes=[
                    ConceptScheme(id=f"CS_{suffix}", maintainer=_AGENCY, version=version, name=name, concepts=concepts)
                ]
            )
        case "categoryscheme":
            categories = [Category(id=i, name={"en": i}) for i in items]
            return StructureMessage(
                category_schemes=[
                    CategoryScheme(
                        id=f"CAT_{suffix}", maintainer=_AGENCY, version=version, name=name, categories=categories
                    )
                ]
            )
        case "valuelist":
            values = [ValueItem(id=i, name={"en": i}) for i in items]
            return StructureMessage(
                value_lists=[ValueList(id=f"VL_{suffix}", maintainer=_AGENCY, version=version, name=name, items=values)]
            )
        case _:
            msg = f"no item scheme {kind!r}; the ones recorded are {SCHEMES}"
            raise ValueError(msg)


def _probe_items() -> StructureMessage:
    """The concepts and codelists the structure probes use.

    ``CL_PROBE`` at 1.0.0, at 1.1.0, which adds a code, and at 2.0.0, and a
    second codelist ``CL_PROBE_Q``.
    """
    name = {"en": "probe"}
    return StructureMessage(
        concept_schemes=[
            ConceptScheme(
                id="CS_P",
                maintainer=_AGENCY,
                version="1.0.0",
                name=name,
                concepts=[Concept(id=c, name={"en": c}) for c in ("P1", "P2", "P3", "PA", "PB", "PO", "PM", "PN")],
            )
        ],
        codelists=[
            Codelist(id=i, maintainer=_AGENCY, version=v, name=name, codes=[Code(id=c, name={"en": c}) for c in codes])
            for i, v, codes in (
                ("CL_PROBE", "1.0.0", "XY"),
                ("CL_PROBE", "1.1.0", "XYZ"),
                ("CL_PROBE", "2.0.0", "XYZ"),
                ("CL_PROBE_Q", "1.0.0", "XY"),
            )
        ],
    )


def _probe_concept(concept_id: str) -> Ref[Concept]:
    return _probe_items().concept_schemes[0].ref_to(concept_id)


def _probe_codelist(id_: str = "CL_PROBE", version: str = "1.0.0") -> Ref[Codelist]:
    (codelist,) = [c for c in _probe_items().codelists if (c.id, c.version) == (id_, version)]
    return Ref.to(codelist)


def _dimension(id_: str, concept: str | None = None, codelist: Ref[Codelist] | None = None) -> Dimension:
    return Dimension(id=id_, concept=_probe_concept(concept or id_), local_representation=codelist or _probe_codelist())


def _attribute(id_: str, usage: str = "optional", type_: str = "String", related: str = "P1") -> Attribute:
    return Attribute(
        id=id_,
        concept=_probe_concept(id_),
        attachment=AttachmentLevel.SERIES,
        related_dimensions=[related],
        usage=usage,
        local_representation=Facet(type=type_),
    )


def _measure(id_: str, type_: str = "Double", usage: str = "optional") -> Measure:
    return Measure(id=id_, concept=_probe_concept(id_), local_representation=Facet(type=type_), usage=usage)


def _probe_dsd(probe: str, version: str) -> DataStructure:
    return DataStructure(
        id=f"DSD_{probe.upper().replace('-', '_')}",
        maintainer=_AGENCY,
        version=version,
        name={"en": "probe"},
        dimensions=[_dimension("P1"), _dimension("P2")],
        attributes=[_attribute("PA")],
        measures=[_measure("PO"), _measure("PN")],
    )


#: Each change a later DSD version makes to the one before, one per probe.
DSD_CHANGES: dict[str, Callable[[DataStructure], DataStructure]] = {
    "adds-dimension": lambda d: attrs.evolve(d, dimensions=[*d.dimensions, _dimension("P3")]),
    "removes-dimension": lambda d: attrs.evolve(d, dimensions=[d.dimensions["P1"]]),
    "reorders-dimensions": lambda d: attrs.evolve(d, dimensions=[d.dimensions["P2"], d.dimensions["P1"]]),
    "dimension-concept": lambda d: attrs.evolve(d, dimensions=[d.dimensions["P1"], _dimension("P2", concept="P3")]),
    "dimension-codelist": lambda d: attrs.evolve(
        d, dimensions=[d.dimensions["P1"], _dimension("P2", codelist=_probe_codelist("CL_PROBE_Q"))]
    ),
    "dimension-codelist-minor": lambda d: attrs.evolve(
        d, dimensions=[d.dimensions["P1"], _dimension("P2", codelist=_probe_codelist("CL_PROBE", "1.1.0"))]
    ),
    "dimension-codelist-major": lambda d: attrs.evolve(
        d, dimensions=[d.dimensions["P1"], _dimension("P2", codelist=_probe_codelist("CL_PROBE", "2.0.0"))]
    ),
    "adds-attribute": lambda d: attrs.evolve(d, attributes=[*d.attributes, _attribute("PB")]),
    "adds-mandatory-attribute": lambda d: attrs.evolve(
        d, attributes=[*d.attributes, _attribute("PB", usage="mandatory")]
    ),
    "adds-measure": lambda d: attrs.evolve(d, measures=[*d.measures, _measure("PB")]),
    "adds-mandatory-measure": lambda d: attrs.evolve(d, measures=[*d.measures, _measure("PB", usage="mandatory")]),
    "removes-attribute": lambda d: attrs.evolve(d, attributes=[]),
    "attribute-usage": lambda d: attrs.evolve(d, attributes=[_attribute("PA", usage="mandatory")]),
    "attribute-type": lambda d: attrs.evolve(d, attributes=[_attribute("PA", type_="Integer")]),
    "attribute-attachment": lambda d: attrs.evolve(d, attributes=[_attribute("PA", related="P2")]),
    "measure-type": lambda d: attrs.evolve(d, measures=[_measure("PO", "String"), d.measures["PN"]]),
    "removes-measure": lambda d: attrs.evolve(d, measures=[d.measures["PO"]]),
    "attribute-repeatable": lambda d: attrs.evolve(d, attributes=[attrs.evolve(_attribute("PA"), max_occurs=3)]),
    "attribute-max-unbounded": lambda d: attrs.evolve(d, attributes=[attrs.evolve(_attribute("PA"), max_occurs=None)]),
    "attribute-min-occurs": lambda d: attrs.evolve(d, attributes=[attrs.evolve(_attribute("PA"), min_occurs=0)]),
    "measure-repeatable": lambda d: attrs.evolve(
        d, measures=[attrs.evolve(d.measures["PO"], max_occurs=3), d.measures["PN"]]
    ),
    "name": lambda d: attrs.evolve(d, name={"en": "probe renamed"}),
    "annotation": lambda d: attrs.evolve(d, annotations=Annotations([Annotation(id="NOTE", text={"en": "a note"})])),
}


#: The maximum occurrences of ``PN`` a probe's MSD starts from, where it is other than 1.
MSD_MAXIMA: dict[str, int | None] = {"attribute-max-lowered": 3, "attribute-max-bounded": None}


def _probe_msd(probe: str, version: str) -> MetadataStructure:
    return MetadataStructure(
        id=f"MSD_{probe.upper().replace('-', '_')}",
        maintainer=_AGENCY,
        version=version,
        name={"en": "probe"},
        attributes=[
            MetadataAttribute(
                id=a,
                concept=_probe_concept(a),
                local_representation=Facet(type="String"),
                max_occurs=MSD_MAXIMA.get(probe, 1) if a == "PN" else 1,
            )
            for a in ("PM", "PN")
        ],
    )


def _with_pn(msd: MetadataStructure, change: Callable[[MetadataAttribute], MetadataAttribute]) -> MetadataStructure:
    """*msd* with *change* made to its attribute ``PN``."""
    return attrs.evolve(msd, attributes=[msd.attributes["PM"], change(msd.attributes["PN"])])


#: Each change a later MSD version makes to the one before, one per probe.
MSD_CHANGES: dict[str, Callable[[MetadataStructure], MetadataStructure]] = {
    "adds-attribute": lambda m: attrs.evolve(
        m,
        attributes=[
            *m.attributes,
            MetadataAttribute(
                id="PA", concept=_probe_concept("PA"), local_representation=Facet(type="String"), max_occurs=1
            ),
        ],
    ),
    "adds-required-attribute": lambda m: attrs.evolve(
        m,
        attributes=[
            *m.attributes,
            MetadataAttribute(
                id="PA",
                concept=_probe_concept("PA"),
                local_representation=Facet(type="String"),
                min_occurs=1,
                max_occurs=1,
            ),
        ],
    ),
    "removes-attribute": lambda m: attrs.evolve(m, attributes=[m.attributes["PM"]]),
    "attribute-type": lambda m: attrs.evolve(
        m,
        attributes=[
            m.attributes["PM"],
            MetadataAttribute(
                id="PN", concept=_probe_concept("PN"), local_representation=Facet(type="Integer"), max_occurs=1
            ),
        ],
    ),
    "attribute-max-raised": lambda m: _with_pn(m, lambda a: attrs.evolve(a, max_occurs=3)),
    "attribute-max-unbounded": lambda m: _with_pn(m, lambda a: attrs.evolve(a, max_occurs=None)),
    "attribute-max-lowered": lambda m: _with_pn(m, lambda a: attrs.evolve(a, max_occurs=1)),
    "attribute-max-bounded": lambda m: _with_pn(m, lambda a: attrs.evolve(a, max_occurs=1)),
    "attribute-min-occurs": lambda m: _with_pn(m, lambda a: attrs.evolve(a, min_occurs=1)),
    "attribute-text-dropped": lambda m: _with_pn(m, lambda a: attrs.evolve(a, local_representation=None)),
    # Without its text format, which the probe above shows FMR does not compare: the refusals
    # ledger records FMR refusing a presentational attribute for a representation.
    "attribute-presentational": lambda m: _with_pn(
        m, lambda a: attrs.evolve(a, is_presentational=True, local_representation=None)
    ),
    "name": lambda m: attrs.evolve(m, name={"en": "probe renamed"}),
}


#: The patch version each structure, flow and concept probe is also sent at.
_PATCH = "1.0.1"


def _structure_steps() -> list[tuple[str, bytes]]:
    """Each probe's DSD or MSD at 1.0.0, then with one change at 1.1.0 and at 2.0.0; and a second one at 1.0.1.

    The patch steps use an artefact of their own, ``<id>_P`` at 1.0.0 and
    then at 1.0.1: FMR refuses any version below the latest it holds in a
    major, so 1.0.1 cannot follow 1.1.0.
    """
    found: list[tuple[str, bytes]] = [("probe-items", _sent(_probe_items()))]
    for probe, change in DSD_CHANGES.items():
        found.append((f"dsd-{probe}-1.0.0", _sent(StructureMessage(data_structures=[_probe_dsd(probe, "1.0.0")]))))
        changed = change(_probe_dsd(probe, "1.1.0"))
        found.extend(
            (
                f"dsd-{probe}-{version}",
                _sent(StructureMessage(data_structures=[attrs.evolve(changed, version=version)])),
            )
            for version in ("1.1.0", "2.0.0")
        )
        patch = f"{changed.id}_P"
        for version, dsd in (("1.0.0", _probe_dsd(probe, "1.0.0")), (_PATCH, attrs.evolve(changed, version=_PATCH))):
            sent = _sent(StructureMessage(data_structures=[attrs.evolve(dsd, id=patch)]))
            found.append((f"dsd-{probe}-patch-{version}", sent))
    for probe, msd_change in MSD_CHANGES.items():
        found.append((f"msd-{probe}-1.0.0", _sent(StructureMessage(metadata_structures=[_probe_msd(probe, "1.0.0")]))))
        altered = msd_change(_probe_msd(probe, "1.1.0"))
        found.extend(
            (
                f"msd-{probe}-{version}",
                _sent(StructureMessage(metadata_structures=[attrs.evolve(altered, version=version)])),
            )
            for version in ("1.1.0", "2.0.0")
        )
        patch = f"{altered.id}_P"
        for version, msd in (("1.0.0", _probe_msd(probe, "1.0.0")), (_PATCH, attrs.evolve(altered, version=_PATCH))):
            sent = _sent(StructureMessage(metadata_structures=[attrs.evolve(msd, id=patch)]))
            found.append((f"msd-{probe}-patch-{version}", sent))
    return found


def _flow_items() -> StructureMessage:
    """The structures the flow probes reference.

    ``DSD_FLOW`` and ``MSD_FLOW`` each at 1.0.0, 1.1.0 and 2.0.0 with the same
    components, so FMR takes each version; ``DF_FLOW`` at the same three
    versions over ``DSD_FLOW`` 1.0.0; ``MDF_FLOW`` at the same three versions
    over ``MSD_FLOW`` 1.0.0; and a provider for the provision agreements and
    one for the metadata provision agreements.
    """
    dsds = [attrs.evolve(_probe_dsd("flow", v), id="DSD_FLOW") for v in _FLOW_VERSIONS]
    msds = [attrs.evolve(_probe_msd("flow", v), id="MSD_FLOW") for v in _FLOW_VERSIONS]
    flows = [
        Dataflow(id="DF_FLOW", maintainer=_AGENCY, version=v, name={"en": "flow"}, structure=Ref.to(dsds[0]))
        for v in _FLOW_VERSIONS
    ]
    metadataflows = [
        Metadataflow(
            id="MDF_FLOW",
            maintainer=_AGENCY,
            version=v,
            name={"en": "flow"},
            structure=Ref.to(msds[0]),
            targets=(_FLOW_TARGET,),
        )
        for v in _FLOW_VERSIONS
    ]
    return StructureMessage(
        data_structures=dsds,
        metadata_structures=msds,
        dataflows=flows,
        metadataflows=metadataflows,
        data_provider_schemes=[_providers()],
        metadata_provider_schemes=[_metadata_providers()],
    )


_FLOW_VERSIONS = ("1.0.0", "1.1.0", "2.0.0")


def _providers() -> DataProviderScheme:
    return DataProviderScheme(
        id="DATA_PROVIDERS",
        maintainer=_AGENCY,
        version="1.0",
        name={"en": "providers"},
        providers=[DataProvider(id="P1", name={"en": "P1"})],
    )


def _metadata_providers() -> MetadataProviderScheme:
    return MetadataProviderScheme(
        id="METADATA_PROVIDERS",
        maintainer=_AGENCY,
        version="1.0",
        name={"en": "metadata providers"},
        providers=[MetadataProvider(id="P1", name={"en": "P1"})],
    )


def _at[T: MaintainableArtefact](artefacts: Iterable[T], version: str) -> T:
    (found,) = [artefact for artefact in artefacts if artefact.version == version]
    return found


#: What each probe metadataflow describes: SDMX-ML 3.0 requires a target.
_FLOW_TARGET = "urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=AG:DF_FLOW(*)"

type _Flow = Dataflow | Metadataflow | ProvisionAgreement | MetadataProvisionAgreement


@frozen
class _FlowChange:
    """What a later flow version changes: the version of what it references, its name, or an annotation."""

    referenced: str = "1.0.0"
    name: str = "probe"
    annotations: tuple[Annotation, ...] = ()


def _probe_flow(kind: str, probe: str, version: str, change: _FlowChange) -> _Flow:
    """A *kind* of flow at *version* with *change*, over the `_flow_items` structure, dataflow or metadataflow."""
    items = _flow_items()
    prefix = {"dataflow": "DF", "metadataflow": "MDF", "provision": "PA", "metadata-provision": "MPA"}[kind]
    id_ = f"{prefix}_{probe.upper().replace('-', '_')}"
    name = {"en": change.name}
    notes = Annotations(list(change.annotations))
    if kind == "dataflow":
        structure = Ref.to(_at(items.data_structures, change.referenced))
        return Dataflow(id=id_, maintainer=_AGENCY, version=version, name=name, annotations=notes, structure=structure)
    if kind == "metadataflow":
        return Metadataflow(
            id=id_,
            maintainer=_AGENCY,
            version=version,
            name=name,
            annotations=notes,
            structure=Ref.to(_at(items.metadata_structures, change.referenced)),
            targets=(_FLOW_TARGET,),
        )
    if kind == "metadata-provision":
        return MetadataProvisionAgreement(
            id=id_,
            maintainer=_AGENCY,
            version=version,
            name=name,
            annotations=notes,
            metadataflow=Ref.to(_at(items.metadataflows, change.referenced)),
            metadata_provider=_metadata_providers().ref_to("P1"),
        )
    return ProvisionAgreement(
        id=id_,
        maintainer=_AGENCY,
        version=version,
        name=name,
        annotations=notes,
        dataflow=Ref.to(_at(items.dataflows, change.referenced)),
        data_provider=_providers().ref_to("P1"),
    )


#: Each change a later flow version makes to the one before, one per probe: the
#: structure it references (a provision agreement's dataflow, a metadata provision
#: agreement's metadataflow) moved a minor or a major, its
#: name, or an annotation added.
FLOW_CHANGES: dict[str, _FlowChange] = {
    "structure-minor": _FlowChange(referenced="1.1.0"),
    "structure-major": _FlowChange(referenced="2.0.0"),
    "name": _FlowChange(name="probe renamed"),
    "annotation": _FlowChange(annotations=(Annotation(id="NOTE", text={"en": "a note"}),)),
}

#: The flow kinds probed.
FLOW_KINDS = ("dataflow", "metadataflow", "provision", "metadata-provision")


def _alone(flow: _Flow) -> StructureMessage:
    """A message holding *flow* alone."""
    match flow:
        case Dataflow():
            return StructureMessage(dataflows=[flow])
        case Metadataflow():
            return StructureMessage(metadataflows=[flow])
        case ProvisionAgreement():
            return StructureMessage(provision_agreements=[flow])
        case MetadataProvisionAgreement():
            return StructureMessage(metadata_provision_agreements=[flow])


def _flow_steps() -> list[tuple[str, bytes]]:
    """Each flow probe at 1.0.0, then with one change at 1.1.0 and at 2.0.0; and a second one at 1.0.1.

    The patch steps use a flow of their own, as `_structure_steps` does.
    """
    found: list[tuple[str, bytes]] = [("flow-items", _sent(_flow_items()))]
    for kind in FLOW_KINDS:
        for probe, change in FLOW_CHANGES.items():
            found.append((f"{kind}-{probe}-1.0.0", _sent(_alone(_probe_flow(kind, probe, "1.0.0", _FlowChange())))))
            found.extend(
                (f"{kind}-{probe}-{version}", _sent(_alone(_probe_flow(kind, probe, version, change))))
                for version in ("1.1.0", "2.0.0")
            )
            for version, flow in (
                ("1.0.0", _probe_flow(kind, probe, "1.0.0", _FlowChange())),
                (_PATCH, _probe_flow(kind, probe, _PATCH, change)),
            ):
                sent = _sent(_alone(attrs.evolve(flow, id=f"{flow.id}_P")))
                found.append((f"{kind}-{probe}-patch-{version}", sent))
    return found


def _probe_concepts(probe: str, version: str, concept: Concept) -> StructureMessage:
    """A concept scheme at *version* holding *concept* and a second concept, ``B``."""
    scheme = ConceptScheme(
        id=f"CS_{probe.upper().replace('-', '_')}",
        maintainer=_AGENCY,
        version=version,
        name={"en": "probe"},
        concepts=[concept, Concept(id="B", name={"en": "B"})],
    )
    return StructureMessage(concept_schemes=[scheme])


#: The concept each concept probe changes.
_A = Concept(id="A", name={"en": "A"})

#: Each change a later concept scheme version makes to its concept ``A``, one
#: per probe: the concept before and after. The codelists are `_probe_items`'s.
CONCEPT_CHANGES: dict[str, tuple[Concept, Concept]] = {
    "string": (_A, attrs.evolve(_A, core_representation=Facet(type="String"))),
    "multilingual": (
        attrs.evolve(_A, core_representation=Facet(type="String", is_multilingual=False)),
        attrs.evolve(_A, core_representation=Facet(type="String", is_multilingual=True)),
    ),
    "type": (
        attrs.evolve(_A, core_representation=Facet(type="String", max_length=5)),
        attrs.evolve(_A, core_representation=Facet(type="Integer")),
    ),
    "length": (
        attrs.evolve(_A, core_representation=Facet(type="String", max_length=5)),
        attrs.evolve(_A, core_representation=Facet(type="String", max_length=9)),
    ),
    "codelist": (_A, attrs.evolve(_A, core_representation=_probe_codelist())),
    "codelist-other": (
        attrs.evolve(_A, core_representation=_probe_codelist()),
        attrs.evolve(_A, core_representation=_probe_codelist("CL_PROBE_Q")),
    ),
    "codelist-minor": (
        attrs.evolve(_A, core_representation=_probe_codelist()),
        attrs.evolve(_A, core_representation=_probe_codelist("CL_PROBE", "1.1.0")),
    ),
    "codelist-major": (
        attrs.evolve(_A, core_representation=_probe_codelist()),
        attrs.evolve(_A, core_representation=_probe_codelist("CL_PROBE", "2.0.0")),
    ),
    "repeatable": (
        attrs.evolve(_A, core_representation=Facet(type="String")),
        attrs.evolve(_A, core_representation=Facet(type="String"), max_occurs=3),
    ),
    "max-unbounded": (
        attrs.evolve(_A, core_representation=Facet(type="String")),
        attrs.evolve(_A, core_representation=Facet(type="String"), max_occurs=None),
    ),
    "min-occurs": (
        attrs.evolve(_A, core_representation=Facet(type="String")),
        attrs.evolve(_A, core_representation=Facet(type="String"), min_occurs=0),
    ),
    "parent": (_A, attrs.evolve(_A, parent_id="B")),
    "name": (_A, attrs.evolve(_A, name={"en": "renamed"})),
    "description": (_A, attrs.evolve(_A, description={"en": "described"})),
}


def _increment_steps() -> list[tuple[str, bytes]]:
    """An item scheme adding an item at a patch version, then at the next minor; and each concept probe.

    A concept probe's scheme is sent at 1.0.0, then with its change at 1.0.1
    and at 1.1.0.
    """
    found: list[tuple[str, bytes]] = []
    for kind in ("codelist", *SCHEMES):
        for step, items in (("1.0.0", "AB"), ("1.0.3-adds", "ABC"), ("1.1.0-adds", "ABC")):
            version = step.split("-")[0]
            sent = (
                _codelist(version, items, "CL_PATCH") if kind == "codelist" else _scheme(kind, version, items, "PATCH")
            )
            found.append((f"{kind}-patch-{step}", _sent(sent)))
    for probe, (before, after) in CONCEPT_CHANGES.items():
        found.append((f"concept-{probe}-1.0.0", _sent(_probe_concepts(probe, "1.0.0", before))))
        found.extend(
            (f"concept-{probe}-{version}", _sent(_probe_concepts(probe, version, after)))
            for version in (_PATCH, "1.1.0")
        )
    return found


def _time_period(probe: str) -> DataStructure:
    """A DSD over the probe concepts with one component named for the time dimension, as *probe* says."""
    dsd = attrs.evolve(_probe_dsd(f"time-{probe}", "1.0.0"), attributes=[], measures=[_measure("PO")])
    text = Facet(type="String")
    match probe:
        case "attribute":
            named = attrs.evolve(_attribute("PA"), id="TIME_PERIOD")
            return attrs.evolve(dsd, attributes=[named])
        case "measure":
            return attrs.evolve(dsd, measures=[*dsd.measures, attrs.evolve(_measure("PN", "String"), id="TIME_PERIOD")])
        case "coded-dimension":
            return attrs.evolve(dsd, dimensions=[*dsd.dimensions, attrs.evolve(_dimension("P3"), id="TIME_PERIOD")])
        case "text-dimension":
            named = Dimension(id="TIME_PERIOD", concept=_probe_concept("P3"), local_representation=text)
            return attrs.evolve(dsd, dimensions=[*dsd.dimensions, named])
        case _:
            msg = f"no TIME_PERIOD probe {probe!r}; the ones recorded are {TIME_PERIOD_PROBES}"
            raise ValueError(msg)


#: Where each probe DSD puts the id ``TIME_PERIOD``.
TIME_PERIOD_PROBES = ("attribute", "measure", "coded-dimension", "text-dimension")


def _code_items() -> StructureMessage:
    """What the constraint code probes constrain: a DSD, its dataflow and a provision agreement.

    The DSD enumerates ``D1`` and the attribute ``A1`` by ``CL_CODES``,
    ``DC`` through its concept's core representation, and ``DV`` by a value
    list; ``DT`` and ``AT`` are text.
    """
    name = {"en": "codes"}
    codes = Codelist(
        id="CL_CODES", maintainer=_AGENCY, version="1.0.0", name=name, codes=[Code(id=c, name={"en": c}) for c in "XY"]
    )
    values = ValueList(
        id="VL_CODES", maintainer=_AGENCY, version="1.0.0", name=name, items=[ValueItem(id="X", name={"en": "X"})]
    )
    concepts = ConceptScheme(
        id="CS_CODES",
        maintainer=_AGENCY,
        version="1.0.0",
        name=name,
        concepts=[
            *(Concept(id=c, name={"en": c}) for c in ("D1", "DT", "DV", "A1", "AT", "OBS")),
            Concept(id="DC", name={"en": "DC"}, core_representation=Ref.to(codes)),
        ],
    )
    text = Facet(type="String")
    dsd = DataStructure(
        id="DSD_CODES",
        maintainer=_AGENCY,
        version="1.0.0",
        name=name,
        dimensions=[
            Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes)),
            Dimension(id="DT", concept=concepts.ref_to("DT"), local_representation=text),
            Dimension(id="DV", concept=concepts.ref_to("DV"), local_representation=Ref.to(values)),
            Dimension(id="DC", concept=concepts.ref_to("DC")),
        ],
        attributes=[
            Attribute(
                id=id_,
                concept=concepts.ref_to(id_),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=representation,
            )
            for id_, representation in (("A1", Ref.to(codes)), ("AT", text))
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    flow = Dataflow(id="DF_CODES", maintainer=_AGENCY, version="1.0.0", name=name, structure=Ref.to(dsd))
    agreement = ProvisionAgreement(
        id="PA_CODES",
        maintainer=_AGENCY,
        version="1.0.0",
        name=name,
        dataflow=Ref.to(flow),
        data_provider=_providers().ref_to("P1"),
    )
    return StructureMessage(
        codelists=[codes],
        value_lists=[values],
        concept_schemes=[concepts],
        data_structures=[dsd],
        dataflows=[flow],
        data_provider_schemes=[_providers()],
        provision_agreements=[agreement],
    )


def _region(*keys: KeyValue, components: Iterable[ComponentValueSet] = ()) -> list[CubeRegion]:
    return [CubeRegion(keys=list(keys), components=list(components))]


def _keys(*keys: DataKey, is_included: bool = True) -> list[DataKeySet]:
    return [DataKeySet(is_included=is_included, keys=list(keys))]


_D1_X = KeyValue(dimension_id="D1", values=["X"])

#: Each place a constraint names a value, one per probe: its cube regions and
#: its key sets. ``Z`` is a code no codelist or value list of `_code_items` holds.
CODE_PROBES: dict[str, tuple[list[CubeRegion], list[DataKeySet]]] = {
    "known": (_region(_D1_X), []),
    "key": (_region(KeyValue(dimension_id="D1", values=["X", "Z"])), []),
    "key-excluded": (_region(KeyValue(dimension_id="D1", values=["Z"], include=False)), []),
    "key-cascade": (
        _region(KeyValue(dimension_id="D1", values=[RegionValue("Z", cascade=CascadeSelection.INCLUDE_DESCENDANTS)])),
        [],
    ),
    "key-concept-codelist": (_region(KeyValue(dimension_id="DC", values=["Z"])), []),
    "key-value-list": (_region(KeyValue(dimension_id="DV", values=["Z"])), []),
    "key-text": (_region(KeyValue(dimension_id="DT", values=["Z"])), []),
    "key-no-dimension": (_region(KeyValue(dimension_id="D9", values=["Z"])), []),
    "component": (_region(_D1_X, components=[ComponentValueSet(component_id="A1", values=["Z"])]), []),
    "component-text": (_region(_D1_X, components=[ComponentValueSet(component_id="AT", values=["Z"])]), []),
    "key-set": ([], _keys(DataKey(values=[("D1", "Z")]))),
    "key-set-excluded": ([], _keys(DataKey(values=[("D1", "Z")]), is_included=False)),
    "key-set-component": (
        [],
        _keys(DataKey(values=[("D1", "X")], components=[ComponentValueSet(component_id="A1", values=["Z"])])),
    ),
}

#: What each attachment probe attaches a constraint naming ``D1=Z`` to, and its version.
CODE_ATTACHMENTS = {"on-structure": "1.0.0", "on-agreement": "1.0.0", "draft": "1.0.0-draft"}


def _code_constraint(probe: str) -> StructureMessage:
    """The constraint of one code probe, attached to the dataflow unless *probe* names another attachment."""
    items = _code_items()
    regions, key_sets = CODE_PROBES.get(probe, CODE_PROBES["key"])
    match probe:
        case "on-structure":
            attachment = ConstraintAttachment(data_structures=[Ref.to(items.data_structures[0])])
        case "on-agreement":
            attachment = ConstraintAttachment(provision_agreements=[Ref.to(items.provision_agreements[0])])
        case _:
            attachment = ConstraintAttachment(dataflows=[Ref.to(items.dataflows[0])])
    constraint = DataConstraint(
        id=f"CC_CODE_{probe.upper().replace('-', '_')}",
        maintainer=_AGENCY,
        version=CODE_ATTACHMENTS.get(probe, "1.0.0"),
        name={"en": probe},
        attachment=attachment,
        regions=regions,
        data_key_sets=key_sets,
    )
    return StructureMessage(constraints=[constraint])


#: The referrers recorded against a codelist at each kind of version: a concept
#: scheme at each kind of version, whose concept's core representation is
#: the codelist.
REFERRERS = {"final": "1.0.0", "draft": "1.0.0-draft", "zero": "0.1.0", "legacy": "1.0"}

#: The codelists they reference: a draft, a major-0 version and a legacy one.
REFERENCED = {"draft": "1.0.0-draft", "zero": "0.2.0", "legacy": "1.0"}


def _referenced(kind: str) -> StructureMessage:
    """The codelist *kind* names in `REFERENCED`."""
    return _codelist(REFERENCED[kind], "AB", f"CL_REFERENCED_{kind.upper()}")


def _referrer(referrer: str, referenced: str) -> StructureMessage:
    """A concept scheme at the *referrer* version, referencing the *referenced* codelist."""
    codelist = _referenced(referenced).codelists[0]
    return StructureMessage(
        concept_schemes=[
            ConceptScheme(
                id=f"CS_{referrer.upper()}_TO_{referenced.upper()}",
                maintainer=_AGENCY,
                version=REFERRERS[referrer],
                name={"en": "referrer"},
                concepts=[Concept(id="C", name={"en": "C"}, core_representation=Ref.to(codelist))],
            )
        ]
    )


def _read_back() -> StructureMessage:
    """What fdi-design's DSDs hold that FMR serves back changed.

    An observation attribute (2.1's PrimaryMeasure relationship) and a series
    one, each with a facet-only representation, one the bare String type
    and one with a length; concepts with the same two core representations;
    and a dimension with a facet and a time dimension, so every text format
    a DSD carries is served back once.
    """
    concepts = ConceptScheme(
        id="CS_RB",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "read back"},
        concepts=[
            Concept(id="D1", name={"en": "D1"}),
            Concept(id="D2", name={"en": "D2"}),
            Concept(id="TIME_PERIOD", name={"en": "TIME_PERIOD"}),
            Concept(id="OBS", name={"en": "OBS"}),
            Concept(id="A_STR", name={"en": "A_STR"}, core_representation=Facet(type="String")),
            Concept(id="A_LEN", name={"en": "A_LEN"}, core_representation=Facet(type="String", max_length=10)),
        ],
    )
    codes = Codelist(
        id="CL_RB", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_RB",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "read back"},
        dimensions=[
            Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes)),
            Dimension(id="D2", concept=concepts.ref_to("D2"), local_representation=Facet(type="String", max_length=4)),
        ],
        time_dimension=TimeDimension(concept=concepts.ref_to("TIME_PERIOD")),
        attributes=[
            Attribute(
                id="A_STR",
                concept=concepts.ref_to("A_STR"),
                attachment=AttachmentLevel.OBSERVATION,
                local_representation=Facet(type="String"),
            ),
            Attribute(
                id="A_LEN",
                concept=concepts.ref_to("A_LEN"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=Facet(type="String", max_length=10),
            ),
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    return StructureMessage(concept_schemes=[concepts], codelists=[codes], data_structures=[dsd])


def _bare_dimension() -> StructureMessage:
    """A DSD with a dimension whose TextFormat is a bare String, and one with a length beside it."""
    concepts = ConceptScheme(
        id="CS_BARE",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "bare"},
        concepts=[Concept(id=c, name={"en": c}) for c in ("D_STR", "D_LEN", "TIME_PERIOD", "OBS")],
    )
    dsd = DataStructure(
        id="DSD_BARE",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "bare"},
        dimensions=[
            Dimension(id="D_STR", concept=concepts.ref_to("D_STR"), local_representation=Facet(type="String")),
            Dimension(
                id="D_LEN", concept=concepts.ref_to("D_LEN"), local_representation=Facet(type="String", max_length=4)
            ),
        ],
        time_dimension=TimeDimension(concept=concepts.ref_to("TIME_PERIOD")),
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    return StructureMessage(concept_schemes=[concepts], data_structures=[dsd])


def _multilingual() -> StructureMessage:
    """Each text format `_read_back` sends monolingual, sent multilingual.

    A multilingual `Facet` writes no ``isMultiLingual``, the 3.0 default, so
    each place that can carry the flag (an attribute, a measure, a metadata
    attribute and a concept's core representation) gets a bare String and a
    String with a length.
    """
    multilingual = Facet(type="String", is_multilingual=True)
    with_length = Facet(type="String", max_length=10, is_multilingual=True)
    ids = ("D1", "OBS", "M_STR", "M_LEN", "N_STR", "N_LEN")
    concepts = ConceptScheme(
        id="CS_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        concepts=[
            Concept(
                id=c,
                name={"en": c},
                core_representation={"M_STR": multilingual, "M_LEN": with_length}.get(c),
            )
            for c in ids
        ],
    )
    codes = Codelist(
        id="CL_ML", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes))],
        attributes=[
            Attribute(
                id=a,
                concept=concepts.ref_to(a),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=representation,
            )
            for a, representation in (("M_STR", multilingual), ("M_LEN", with_length))
        ],
        measures=[
            Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double")),
            Measure(id="N_STR", concept=concepts.ref_to("N_STR"), local_representation=multilingual),
            Measure(id="N_LEN", concept=concepts.ref_to("N_LEN"), local_representation=with_length),
        ],
    )
    msd = MetadataStructure(
        id="MSD_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        attributes=[
            MetadataAttribute(id=a, concept=concepts.ref_to(a), local_representation=representation)
            for a, representation in (("M_STR", multilingual), ("M_LEN", with_length))
        ],
    )
    return StructureMessage(
        concept_schemes=[concepts], codelists=[codes], data_structures=[dsd], metadata_structures=[msd]
    )


#: The occurrence bounds `_occurrences` sends, as (min, max); None is unbounded.
OCCURRENCES: tuple[tuple[int, int | None], ...] = ((0, 1), (1, 1), (0, 3), (2, 5), (0, None), (1, None))


def _occurrences(suffix: str = "OCC") -> StructureMessage:
    """Metadata attributes at each of `OCCURRENCES`, with a representation and without one.

    The representation, a String with a length, is one FMR serves as sent.
    Each attribute is named for its bounds and whether it has one:
    ``R0_1`` is ``0..1`` with a representation, ``N0_U`` ``0..unbounded``
    without. The artefacts are ``CS_<suffix>`` and ``MSD_<suffix>``.
    """
    cases = [
        (f"{kind}{low}_{'U' if high is None else high}", kind == "R", low, high)
        for kind in ("R", "N")
        for low, high in OCCURRENCES
    ]
    concepts = ConceptScheme(
        id=f"CS_{suffix}",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "occurrences"},
        concepts=[Concept(id=id_, name={"en": id_}) for id_, *_ in cases],
    )
    with_length = Facet(type="String", max_length=10)
    attributes = [
        MetadataAttribute(
            id=id_,
            concept=concepts.ref_to(id_),
            local_representation=with_length if represented else None,
            min_occurs=low,
            max_occurs=high,
        )
        for id_, represented, low, high in cases
    ]
    msd = MetadataStructure(
        id=f"MSD_{suffix}", maintainer=_AGENCY, version="1.0.0", name={"en": "occurrences"}, attributes=attributes
    )
    return StructureMessage(concept_schemes=[concepts], metadata_structures=[msd])


#: How `_nested` represents a metadata attribute: a String with a length,
#: multilingual (``R``, served as sent) and monolingual (``M``), a bare String
#: (``B``), and none (``N``).
NESTED: dict[str, Facet | None] = {
    "R": Facet(type="String", max_length=10, is_multilingual=True),
    "M": Facet(type="String", max_length=10, is_multilingual=False),
    "B": Facet(type="String"),
    "N": None,
}


def _nested() -> StructureMessage:
    """Metadata attributes with one child each, parent and child represented alike at the same bounds.

    One parent for each representation of `NESTED` at ``0..1`` and at
    ``0..unbounded``: ``PB0_U`` is a parent with a bare String at
    ``0..unbounded``, and ``CB0_U`` its child. The artefacts are ``CS_NEST``
    and ``MSD_NEST``.
    """
    cases = [
        (f"{kind}{low}_{'U' if high is None else high}", representation, low, high)
        for kind, representation in NESTED.items()
        for low, high in ((0, 1), (0, None))
    ]
    concepts = ConceptScheme(
        id="CS_NEST",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "nested"},
        concepts=[Concept(id=f"{level}{name}", name={"en": name}) for name, *_ in cases for level in "PC"],
    )

    def attribute(level: str, case: tuple[str, Facet | None, int, int | None]) -> MetadataAttribute:
        name, representation, low, high = case
        return MetadataAttribute(
            id=f"{level}{name}",
            concept=concepts.ref_to(f"{level}{name}"),
            local_representation=representation,
            min_occurs=low,
            max_occurs=high,
            children=[attribute("C", case)] if level == "P" else [],
        )

    msd = MetadataStructure(
        id="MSD_NEST",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "nested"},
        attributes=[attribute("P", case) for case in cases],
    )
    return StructureMessage(concept_schemes=[concepts], metadata_structures=[msd])


def _component_occurrences() -> StructureMessage:
    """DSD attributes, measures and concepts at each of `OCCURRENCES`.

    A component's bounds sit on its representation, so each has one: an
    attribute a String with a length (``F``) or a codelist (``E``), a measure
    a Double, a concept a String with a length. Each is named for its kind
    and bounds: ``AF0_1`` is a text-format attribute at ``0..1``, ``M1_U`` a
    measure at ``1..unbounded``.
    """
    bounds = [(f"{low}_{'U' if high is None else high}", low, high) for low, high in OCCURRENCES]
    ids = [f"{kind}{name}" for kind in ("AF", "AE", "M", "C") for name, _, _ in bounds]
    with_length = Facet(type="String", max_length=10)
    concepts = ConceptScheme(
        id="CS_COMP",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "component occurrences"},
        concepts=[
            Concept(id="D1", name={"en": "D1"}),
            *(
                Concept(
                    id=id_,
                    name={"en": id_},
                    core_representation=with_length if id_.startswith("C") else None,
                    min_occurs=low if id_.startswith("C") else 1,
                    max_occurs=high if id_.startswith("C") else 1,
                )
                for id_, (_, low, high) in zip(ids, bounds * 4, strict=True)
            ),
        ],
    )
    codes = Codelist(
        id="CL_COMP", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_COMP",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "component occurrences"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes))],
        attributes=[
            Attribute(
                id=f"{kind}{name}",
                concept=concepts.ref_to(f"{kind}{name}"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=with_length if kind == "AF" else Ref.to(codes),
                min_occurs=low,
                max_occurs=high,
            )
            for kind in ("AF", "AE")
            for name, low, high in bounds
        ],
        measures=[
            Measure(
                id=f"M{name}",
                concept=concepts.ref_to(f"M{name}"),
                local_representation=Facet(type="Double"),
                min_occurs=low,
                max_occurs=high,
            )
            for name, low, high in bounds
        ],
    )
    return StructureMessage(concept_schemes=[concepts], codelists=[codes], data_structures=[dsd])


def _constraints() -> StructureMessage:
    """Allowed constraints that each carry one feature of a cube region or a key set.

    One feature per constraint, beside a plain ``D1=X`` selection that keeps
    the region from being empty, so a dropped feature shows as itself:

    - ``CC_TIME``: a time range on TIME_PERIOD, alone in its region;
    - ``CC_TIME_KEY``: a time range on TIME_PERIOD beside ``D1=X``;
    - ``CC_TIME_VALID``: a time range with validity;
    - ``CC_REGION_EXCL``: an excluding cube region;
    - ``CC_KEY_EXCL``: an excluding key value;
    - ``CC_KEY_VALID``: a key value with validity;
    - ``CC_VALUE_CASCADE``: a value with descendants;
    - ``CC_VALUE_VALID``: a value with validity;
    - ``CC_COMPONENT``: an attribute's values;
    - ``CC_KEYSET_VALID``: a data key with validity;
    - ``CC_KEYSET_EXCL``: an excluding key set;
    - ``CC_KEYSET_COMPONENT_EXCL``: a data key's excluding attribute values.

    The constructs FMR refuses (`migration._fmr_refusals`), annotations on a
    region or a key and a time range on a key's component, are left out.
    """
    concepts = ConceptScheme(
        id="CS_CC",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "constraints"},
        concepts=[Concept(id=c, name={"en": c}) for c in ("D1", "TIME_PERIOD", "A1", "OBS")],
    )
    codes = Codelist(
        id="CL_CC",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "codes"},
        codes=[Code(id="X", name={"en": "X"}), Code(id="Y", name={"en": "Y"}, parent_id="X")],
    )
    dsd = DataStructure(
        id="DSD_CC",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "constraints"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes))],
        time_dimension=TimeDimension(concept=concepts.ref_to("TIME_PERIOD")),
        attributes=[
            Attribute(
                id="A1",
                concept=concepts.ref_to("A1"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=Ref.to(codes),
            )
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    flow = Dataflow(id="DF_CC", maintainer=_AGENCY, version="1.0.0", name={"en": "constraints"}, structure=Ref.to(dsd))
    x = KeyValue(dimension_id="D1", values=["X"])
    span = TimeRange(start=TimeBound("2000"), end=TimeBound("2010"))
    valid = {"valid_from": "2020-01-01", "valid_to": "2030-12-31"}
    regions: dict[str, CubeRegion] = {
        "CC_TIME": CubeRegion(keys=[KeyValue(dimension_id="TIME_PERIOD", time_range=span)]),
        "CC_TIME_KEY": CubeRegion(keys=[x, KeyValue(dimension_id="TIME_PERIOD", time_range=span)]),
        "CC_TIME_VALID": CubeRegion(
            keys=[x, KeyValue(dimension_id="TIME_PERIOD", time_range=attrs.evolve(span, **valid))]
        ),
        "CC_REGION_EXCL": CubeRegion(include=False, keys=[x]),
        "CC_KEY_EXCL": CubeRegion(keys=[KeyValue(dimension_id="D1", values=["X"], include=False)]),
        "CC_KEY_VALID": CubeRegion(keys=[KeyValue(dimension_id="D1", values=["X"], **valid)]),
        "CC_VALUE_CASCADE": CubeRegion(
            keys=[KeyValue(dimension_id="D1", values=[RegionValue("X", cascade=CascadeSelection.INCLUDE_DESCENDANTS)])]
        ),
        "CC_VALUE_VALID": CubeRegion(keys=[KeyValue(dimension_id="D1", values=[RegionValue("X", **valid)])]),
        "CC_COMPONENT": CubeRegion(keys=[x], components=[ComponentValueSet(component_id="A1", values=["Y"])]),
    }
    key = DataKey(values=[("D1", "X")])
    key_sets: dict[str, DataKeySet] = {
        "CC_KEYSET_VALID": DataKeySet(keys=[attrs.evolve(key, **valid)]),
        "CC_KEYSET_EXCL": DataKeySet(is_included=False, keys=[key]),
        "CC_KEYSET_COMPONENT_EXCL": DataKeySet(
            keys=[attrs.evolve(key, components=[ComponentValueSet(component_id="A1", values=["Y"], include=False)])]
        ),
    }

    def constraint(id_: str, regions: list[CubeRegion], key_sets: list[DataKeySet]) -> DataConstraint:
        return DataConstraint(
            id=id_,
            maintainer=_AGENCY,
            version="1.0.0",
            name={"en": id_},
            attachment=ConstraintAttachment(dataflows=[Ref.to(flow)]),
            regions=regions,
            data_key_sets=key_sets,
        )

    constraints = [
        *(constraint(id_, [region], []) for id_, region in regions.items()),
        *(constraint(id_, [], [key_set]) for id_, key_set in key_sets.items()),
    ]
    return StructureMessage(
        concept_schemes=[concepts], codelists=[codes], data_structures=[dsd], dataflows=[flow], constraints=constraints
    )


def _constraint_details() -> StructureMessage:
    """`_constraints`' structures, with a region's component and each value's cascade and language.

    The oracle's maximal load showed FMR inverting a region component's
    exclusion, dropping one with a time range, and dropping a key set value's
    ``excluderoot`` cascade and language. One feature per constraint, beside
    ``D1=X``, separates the cascades and the places a value sits:

    - ``CC_RCOMP_EXCL``: an excluding region component;
    - ``CC_RCOMP_TIME``: a region component with a time range;
    - ``CC_RVALUE_ROOT``: a region key value with ``excluderoot``;
    - ``CC_RVALUE_LANG``: a region component value with a language;
    - ``CC_KVALUE_TRUE``: a key set component value with ``true``;
    - ``CC_KVALUE_ROOT``: a key set component value with ``excluderoot``;
    - ``CC_KVALUE_LANG``: a key set component value with a language;
    - ``CC_KVALUE_MULTI``: a key set component with two values;
    - ``CC_KVALUE_SPLIT``: the same selection as two keys of one value each.
    """
    base = _constraints()
    (flow,) = base.dataflows
    x = KeyValue(dimension_id="D1", values=["X"])
    span = TimeRange(start=TimeBound("2000"), end=TimeBound("2010"))

    def a1(*values: RegionValue | str, include: bool = True, time_range: TimeRange | None = None) -> ComponentValueSet:
        return ComponentValueSet(component_id="A1", values=list(values), include=include, time_range=time_range)

    def value(cascade: CascadeSelection = CascadeSelection.SELF_ONLY, lang: str | None = None) -> RegionValue:
        return RegionValue("X", cascade=cascade, lang=lang)

    regions: dict[str, CubeRegion] = {
        "CC_RCOMP_EXCL": CubeRegion(keys=[x], components=[a1("Y", include=False)]),
        "CC_RCOMP_TIME": CubeRegion(keys=[x], components=[a1(time_range=span)]),
        "CC_RVALUE_ROOT": CubeRegion(keys=[KeyValue(dimension_id="D1", values=[value(CascadeSelection.EXCLUDE_ROOT)])]),
        "CC_RVALUE_LANG": CubeRegion(keys=[x], components=[a1(value(lang="en"))]),
    }
    key = DataKey(values=[("D1", "X")])
    key_sets: dict[str, DataKeySet] = {
        "CC_KVALUE_TRUE": DataKeySet(
            keys=[attrs.evolve(key, components=[a1(value(CascadeSelection.INCLUDE_DESCENDANTS))])]
        ),
        "CC_KVALUE_ROOT": DataKeySet(keys=[attrs.evolve(key, components=[a1(value(CascadeSelection.EXCLUDE_ROOT))])]),
        "CC_KVALUE_LANG": DataKeySet(keys=[attrs.evolve(key, components=[a1(value(lang="en"))])]),
        "CC_KVALUE_MULTI": DataKeySet(keys=[attrs.evolve(key, components=[a1("X", "Y")])]),
        "CC_KVALUE_SPLIT": DataKeySet(
            keys=[attrs.evolve(key, components=[a1("X")]), attrs.evolve(key, components=[a1("Y")])]
        ),
    }

    def constraint(id_: str, regions: list[CubeRegion], key_sets: list[DataKeySet]) -> DataConstraint:
        return DataConstraint(
            id=id_,
            maintainer=_AGENCY,
            version="1.0.0",
            name={"en": id_},
            attachment=ConstraintAttachment(dataflows=[Ref.to(flow)]),
            regions=regions,
            data_key_sets=key_sets,
        )

    return StructureMessage(
        constraints=[
            *(constraint(id_, [region], []) for id_, region in regions.items()),
            *(constraint(id_, [], [key_set]) for id_, key_set in key_sets.items()),
        ]
    )


#: The constraint rules' rewriting options, each a question's rule and the option recorded.
_REWRITES = {"fmr.constraint-content": "rewrite"}


def _rewritten() -> StructureMessage:
    """The constraints `Plan.apply` rewrites for `_REWRITES`' options, from both constraint steps.

    Under ids of their own (``CC_KEY_EXCL_LISTED``), so the recording keeps
    what FMR made of each original beside what it makes of the rewrite: an
    exclusion listed as the codes it leaves, a key set cascade as its codes,
    and a key set component of several values as one key per value.
    """
    sent = _constraints()
    msg = attrs.evolve(sent, header=sent.header, constraints=[*sent.constraints, *_constraint_details().constraints])
    planned = plan(msg, target=_TARGET)
    asked = [q for q in planned.questions if q.rule in _REWRITES]
    migrated = planned.apply({q.key: _REWRITES[q.rule] for q in asked}, partial=True).message
    chosen = {q.urn for q in asked}
    return StructureMessage(
        constraints=[
            attrs.evolve(c, id=f"{c.id}_LISTED") for c in migrated.constraints if str(artefact_urn(c)) in chosen
        ]
    )


def _metadata() -> StructureMessage:
    """Codelists that each carry one variant of a link, an annotation URL, a uri or isExternalReference.

    The variants separate the rules one case cannot: whether FMR keeps the
    last link or drops one by its ``rel``, the last annotation URL or the
    one with no language, and whether it keeps a URL's language at all. A
    code carries two annotation URLs too, for an item's annotations.
    """
    meta = Link(rel="metadata", url="https://example.org/metadata")
    alternate = Link(rel="alternate", url="https://example.org/alternate")
    other = Link(rel="alternate", url="https://example.org/other")
    plain = AnnotationURL(url="https://example.org/plain")
    french = AnnotationURL(url="https://example.org/fr", lang="fr")
    english = AnnotationURL(url="https://example.org/en", lang="en")

    def urls(*listed: AnnotationURL) -> Annotations:
        return Annotations([Annotation(id="A", title="t", urls=listed)])

    def codelist(
        id_: str,
        *,
        links: tuple[Link, ...] = (),
        annotations: Annotations | None = None,
        code_annotations: Annotations | None = None,
        uri: str | None = None,
        is_external_reference: bool = False,
        structure_url: str | None = None,
        service_url: str | None = None,
    ) -> Codelist:
        return Codelist(
            id=id_,
            maintainer=_AGENCY,
            version="1.0.0",
            name={"en": id_},
            codes=[Code(id="X", name={"en": "X"}, annotations=code_annotations or Annotations())],
            links=links,
            annotations=annotations or Annotations(),
            uri=uri,
            is_external_reference=is_external_reference,
            structure_url=structure_url,
            service_url=service_url,
        )

    return StructureMessage(
        codelists=[
            codelist("CL_LINK_MA", links=(meta, alternate)),
            codelist("CL_LINK_AM", links=(alternate, meta)),
            codelist("CL_LINK_M", links=(meta,)),
            codelist("CL_LINK_A", links=(alternate,)),
            codelist("CL_LINK_AA", links=(alternate, other)),
            codelist("CL_URL_P", annotations=urls(plain)),
            codelist("CL_URL_F", annotations=urls(french)),
            codelist("CL_URL_PF", annotations=urls(plain, french)),
            codelist("CL_URL_FP", annotations=urls(french, plain)),
            codelist("CL_URL_FE", annotations=urls(french, english)),
            codelist("CL_URL_ITEM", code_annotations=urls(plain, french)),
            codelist("CL_URI", uri="https://example.org/uri"),
            codelist("CL_STRUCTURE_URL", structure_url="https://example.org/structure.xml"),
            codelist("CL_SERVICE_URL", service_url="https://example.org/registry"),
            codelist("CL_EXTERNAL", is_external_reference=True, structure_url="https://example.org/structure.xml"),
        ]
    )


def _external_without_uri() -> StructureMessage:
    """A codelist that says it is external and gives no structure or service URL, which FMR refuses."""
    return StructureMessage(
        codelists=[
            Codelist(
                id="CL_EXTERNAL_BARE",
                maintainer=_AGENCY,
                version="1.0.0",
                name={"en": "external"},
                codes=[Code(id="X", name={"en": "X"})],
                is_external_reference=True,
            )
        ]
    )


#: The time facets `_time_facets` sends: each spelling ``startTime`` and
#: ``endTime`` take, with the ``timeInterval`` a sequence of them steps by.
TIME_FACETS: dict[str, tuple[str, str, str]] = {
    "T_YEAR": ("2020", "2030", "P1Y"),
    "T_QUARTER": ("2020-Q1", "2030-Q4", "P3M"),
    "T_MONTH": ("2020-01", "2030-12", "P1M"),
    "T_DATE": ("2020-01-01", "2030-12-31", "P1D"),
    "T_DATETIME": ("2020-01-01T00:00:00", "2030-12-31T23:59:59", "PT1H"),
}


def _time_facets() -> StructureMessage:
    """Attributes whose text format has a start and an end time in each of `TIME_FACETS`' spellings.

    The time dimension carries the month spelling too, where the oracle saw
    FMR serve an end month as its first day.
    """
    ids = ["D1", "TIME_PERIOD", "OBS", *TIME_FACETS]
    concepts = ConceptScheme(
        id="CS_TF",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "time facets"},
        concepts=[Concept(id=c, name={"en": c}) for c in ids],
    )
    codes = Codelist(
        id="CL_TF", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    start, end, _ = TIME_FACETS["T_MONTH"]
    dsd = DataStructure(
        id="DSD_TF",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "time facets"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=Ref.to(codes))],
        time_dimension=TimeDimension(
            concept=concepts.ref_to("TIME_PERIOD"),
            representation=Facet(type="ObservationalTimePeriod", start_time=start, end_time=end),
        ),
        attributes=[
            Attribute(
                id=id_,
                concept=concepts.ref_to(id_),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                local_representation=Facet(start_time=first, end_time=last, is_sequence=True, time_interval=step),
            )
            for id_, (first, last, step) in TIME_FACETS.items()
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=Facet(type="Double"))],
    )
    return StructureMessage(concept_schemes=[concepts], codelists=[codes], data_structures=[dsd])


def _parented() -> StructureMessage:
    """Codes whose parents are not NCNames, `1` and SDMX's `_T`, which the 3.0.0 XSD cannot name."""
    codes = [
        Code(id="_T", name={"en": "total"}),
        Code(id="1", name={"en": "one"}, parent_id="_T"),
        Code(id="2", name={"en": "two"}, parent_id="1"),
    ]
    return StructureMessage(
        codelists=[Codelist(id="CL_P", maintainer=_AGENCY, version="1.0.0", name={"en": "parents"}, codes=codes)]
    )


def _sent(msg: StructureMessage, *, validate: bool = True, allow: Collection[Deviation] = frozenset()) -> bytes:
    """*msg* in SDMX-ML 3.0 as `FmrRegistry.submit` writes it for `Target.fmr`, the defaults FMR misreads stated."""
    return to_xml(msg, version="3.0", validate=validate, allow=allow, stated_defaults=_TARGET.stated_defaults)


def steps() -> list[tuple[str, bytes]]:
    """Each step's name and the document it submits, in order."""
    built = base()
    return [
        ("base", _sent(built)),
        ("actual", _sent(actual(built), validate=False)),
        ("codelist-1.0.0", _sent(_codelist("1.0.0", "AB"))),
        ("codelist-1.1.0-removes", _sent(_codelist("1.1.0", "A"))),
        ("codelist-1.1.0-adds", _sent(_codelist("1.1.0", "ABC"))),
        # Removing codes at the next major, and at a major past it (GH-434).
        ("codelist-2.0.0-removes", _sent(_codelist("2.0.0", "A"))),
        ("codelist-4.0.0-removes", _sent(_codelist("4.0.0", "Z"))),
        # A version below the latest that adds codes to the final version
        # numbered just before it, 1.1.0: whether FMR judges a version
        # against that one or against the latest (GH-468).
        ("codelist-1.2.0-adds", _sent(_codelist("1.2.0", "ABCD"))),
        # Each other versionable item scheme removing items short of the
        # next major, then at it (GH-467).
        *(
            (f"{kind}-{step}", _sent(_scheme(kind, step.split("-")[0], items)))
            for kind in SCHEMES
            for step, items in (("1.0.0", "AB"), ("1.1.0-removes", "A"), ("2.0.0-removes", "B"))
        ),
        # A DSD and an MSD per change kind, each at a minor and then at the
        # next major (GH-474).
        *_structure_steps(),
        # A dataflow, a metadataflow, a provision agreement and a metadata
        # provision agreement per change kind, each at a minor and then at
        # the next major (GH-521, GH-532).
        *_flow_steps(),
        # An item scheme that adds an item at a patch version, and a concept
        # that changes, at a patch and at a minor.
        *_increment_steps(),
        # The id FMR reserves for the time dimension, on each kind of
        # component.
        *(
            (f"time-period-{probe}", _sent(StructureMessage(data_structures=[_time_period(probe)]), validate=False))
            for probe in TIME_PERIOD_PROBES
        ),
        # A constraint value FMR resolves against the component's codelist,
        # in each place a constraint names one.
        ("constraint-code-items", _sent(_code_items())),
        *(
            (f"constraint-code-{probe}", _sent(_code_constraint(probe), validate=False))
            for probe in (*CODE_PROBES, *CODE_ATTACHMENTS)
        ),
        ("codelist-non-ncname-parents", _sent(_parented(), allow={"non-ncname-parent"})),
        # A draft, a major-0 and a legacy codelist, then a concept scheme at
        # each kind of version referencing each of them (GH-466).
        *((f"referenced-{kind}", _sent(_referenced(kind))) for kind in REFERENCED),
        *(
            (f"reference-{referrer}-to-{referenced}", _sent(_referrer(referrer, referenced)))
            for referrer in REFERRERS
            for referenced in REFERENCED
        ),
        ("read-back", _sent(_read_back())),
        ("read-back-multilingual", _sent(_multilingual())),
        # A dimension's bare String TextFormat (GH-623).
        ("read-back-dimension-bare", _sent(_bare_dimension())),
        ("read-back-occurrences", _sent(_occurrences())),
        # The same bounds as `to_xml` writes them by default, minimal: FMR
        # reads an absent maxOccurs as unbounded.
        ("read-back-occurrences-minimal", to_xml(_occurrences("OCC_MIN"), version="3.0")),
        # A metadata attribute nested in another, represented each way.
        ("read-back-nested", _sent(_nested())),
        ("read-back-component-occurrences", _sent(_component_occurrences())),
        ("read-back-constraints", _sent(_constraints())),
        ("read-back-constraint-details", _sent(_constraint_details())),
        ("read-back-constraints-rewritten", _sent(_rewritten())),
        ("read-back-metadata", _sent(_metadata())),
        ("external-without-uri", _sent(_external_without_uri())),
        ("read-back-time-facets", _sent(_time_facets())),
        # A lower-case id, then one differing from it only by case, at a
        # legacy version FMR lets a submission replace and at a final
        # semantic one it does not (GH-426).
        ("codelist-lower-case-1.0", _sent(_codelist("1.0", "AB", "CL_low"))),
        ("codelist-case-clash-1.0", _sent(_codelist("1.0", "XY", "CL_LOW"))),
        ("codelist-lower-case-1.0.0", _sent(_codelist("1.0.0", "AB", "CL_sem"))),
        ("codelist-case-clash-1.0.0", _sent(_codelist("1.0.0", "XY", "CL_SEM"))),
        # One codelist at 1.0 and at 1.0.0, sent legacy first, semantic
        # first, and both in one message, then referenced at each version
        # (GH-649).
        ("codelist-pair-1.0", _sent(_pair_member("CL_PAIR", "1.0"))),
        ("codelist-pair-1.0.0", _sent(_pair_member("CL_PAIR", "1.0.0"))),
        ("codelist-pair-reversed-1.0.0", _sent(_pair_member("CL_PAIR_REVERSED", "1.0.0"))),
        ("codelist-pair-reversed-1.0", _sent(_pair_member("CL_PAIR_REVERSED", "1.0"))),
        (
            "codelist-pair-one-message",
            _sent(
                StructureMessage(
                    codelists=[_versioned(version, "AB", "CL_PAIR_TOGETHER", langs) for version, langs in _PAIR.items()]
                )
            ),
        ),
        *((f"reference-pair-{version}", _sent(_pair_referrer(version))) for version in _PAIR),
    ]


#: The sub-agency the agency scheme steps declare and drop.
_SUB_AGENCY = f"{_AGENCY}.S1"


def _agencies(*ids: str) -> StructureMessage:
    """``AG:AGENCIES`` declaring the sub-agencies *ids*."""
    scheme = AgencyScheme(
        id="AGENCIES",
        maintainer=_AGENCY,
        name={"en": "sub-agencies"},
        agencies=[Agency(id=id_, name={"en": id_}) for id_ in ids],
    )
    return StructureMessage(agency_schemes=[scheme])


def _maintained(agency: str) -> StructureMessage:
    """A codelist *agency* maintains."""
    codelist = Codelist(
        id="CL_MAINTAINED",
        maintainer=agency,
        version="1.0.0",
        name={"en": "maintained"},
        codes=[Code(id="A", name={"en": "A"})],
    )
    return StructureMessage(codelists=[codelist])


def _root_agencies(*ids: str) -> StructureMessage:
    """``SDMX:AGENCIES`` declaring the agencies *ids*.

    The scheme recorded back (``back/SDMX-AGENCIES-ml30.xml``) also declares
    the 18 agencies of the image's demo data
    (``/opt/fmr/demo-data/Agencies.xml``): the FMR recorded ran with the
    image's defaults. One started with ``FMR_LOAD_DEMO_DATA=false`` declares
    ``SDMX`` alone before a load.
    """
    scheme = AgencyScheme(
        id="AGENCIES",
        maintainer="SDMX",
        name={"en": "SDMX Agency Scheme"},
        agencies=[Agency(id=id_, name={"en": id_}) for id_ in ids],
    )
    return StructureMessage(agency_schemes=[scheme])


#: Each difference a resend makes to the codelist the registry holds, one per probe.
RESENT: dict[str, Callable[[Codelist], Codelist]] = {
    "name-text": lambda c: attrs.evolve(c, name={"en": "renamed"}),
    "name-language": lambda c: attrs.evolve(c, name={"en": "versioned", "fr": "versionné"}),
    "description": lambda c: attrs.evolve(c, description={"en": "described"}),
    "annotation-added": lambda c: attrs.evolve(c, annotations=[*c.annotations, Annotation(id="N3", type="NOTE")]),
    "annotation-removed": lambda c: attrs.evolve(c, annotations=[c.annotations[0]]),
    "annotation-order": lambda c: attrs.evolve(c, annotations=list(reversed(c.annotations))),
    "code-order": lambda c: attrs.evolve(c, codes=list(reversed(c.codes))),
    "code-name": lambda c: attrs.evolve(c, codes=[attrs.evolve(c.codes[0], name={"en": "renamed"}), c.codes[1]]),
}


def _resent(probe: str) -> Codelist:
    """The codelist the ``append-RESEND-<probe>`` steps hold, with two annotations."""
    (held,) = _codelist("1.0.0", "AB", f"CL_APP_RESEND_{probe.upper().replace('-', '_')}").codelists
    return attrs.evolve(
        held, annotations=[Annotation(id="N1", type="NOTE", title="one"), Annotation(id="N2", type="NOTE", title="two")]
    )


def _concept_msd(probe: str, attributes: list[MetadataAttribute]) -> StructureMessage:
    """A metadata structure whose attributes use the probe concepts as *attributes* say."""
    structure = MetadataStructure(
        id=f"MSD_CONCEPT_{probe.upper().replace('-', '_')}",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "probe"},
        attributes=attributes,
    )
    return StructureMessage(metadata_structures=[structure])


def _concept_steps() -> list[tuple[str, str, bytes]]:
    """Metadata attributes that share a concept id: at the top level, from two schemes, and nested."""
    second = ConceptScheme(
        id="CS_P2",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "probe"},
        concepts=[Concept(id="PM", name={"en": "PM"})],
    )

    def attribute(id_: str, concept: Ref[Concept], children: Iterable[MetadataAttribute] = ()) -> MetadataAttribute:
        return MetadataAttribute(
            id=id_, concept=concept, local_representation=Facet(type="String"), max_occurs=1, children=list(children)
        )

    first, other = _probe_concept("PM"), second.ref_to("PM")
    probes = {
        "top-level": [attribute("PM", first), attribute("PX", first)],
        "two-schemes": [attribute("PM", first), attribute("PX", other)],
        "nested": [attribute("PN", _probe_concept("PN"), [attribute("PM", first), attribute("PX", first)])],
        "parent-and-child": [attribute("PM", first, [attribute("PX", first)])],
    }
    return [
        (
            "msd-concept-items",
            "REPLACE",
            _sent(StructureMessage(concept_schemes=[*_probe_items().concept_schemes, second])),
        ),
        *(
            (f"msd-concept-{probe}", "REPLACE", _sent(_concept_msd(probe, attributes)))
            for probe, attributes in probes.items()
        ),
    ]


#: The representation each presentational probe gives its presentational attribute.
PRESENTATIONAL: dict[str, Callable[[], Facet | Ref[Codelist] | None]] = {
    "none": lambda: None,
    "text": lambda: Facet(type="String"),
    "multilingual": lambda: Facet(type="String", is_multilingual=True),
    "length": lambda: Facet(type="String", max_length=10),
    "integer": lambda: Facet(type="Integer"),
    "codelist": _probe_codelist,
}


def _presentational_steps() -> list[tuple[str, str, bytes]]:
    """A metadata structure with a presentational attribute, one per representation of `PRESENTATIONAL`."""
    found: list[tuple[str, str, bytes]] = []
    for probe, representation in PRESENTATIONAL.items():
        structure = MetadataStructure(
            id=f"MSD_PRESENTATIONAL_{probe.upper()}",
            maintainer=_AGENCY,
            version="1.0.0",
            name={"en": "probe"},
            attributes=[
                MetadataAttribute(
                    id="PM",
                    concept=_probe_concept("PM"),
                    local_representation=representation(),
                    max_occurs=1,
                    is_presentational=True,
                )
            ],
        )
        sent = _sent(StructureMessage(metadata_structures=[structure]), validate=False)
        found.append((f"msd-presentational-{probe}", "REPLACE", sent))
    return found


def append_steps() -> list[tuple[str, str, bytes]]:
    """Each step of the append, agency scheme and held-version probes: its name, its ``ACTION`` and its document.

    Sent after `steps`, and left out of the setup, which would declare every
    agency these documents name.
    """
    append, replace = "APPEND", "REPLACE"

    def versions(id_: str, *sent: tuple[str, str, str]) -> list[tuple[str, str, bytes]]:
        return [
            (f"append-{id_}-{name}", append, _sent(_codelist(version, codes, f"CL_APP_{id_}")))
            for name, version, codes in sent
        ]

    together = StructureMessage(
        codelists=[
            *_codelist("1.0.0", "AB", "CL_APP_TOGETHER").codelists,
            *_codelist("1.1.0", "CD", "CL_APP_TOGETHER").codelists,
        ]
    )

    def beside(id_: str, held: StructureMessage) -> StructureMessage:
        """A codelist the registry lacks, in one message with *held*."""
        return StructureMessage(codelists=[*_codelist("1.0.0", "AB", f"CL_APP_{id_}").codelists, *held.codelists])

    unresolved = ConceptScheme(
        id="CS_APP_REFERENCE",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "referrer"},
        concepts=[
            Concept(
                id="C",
                name={"en": "C"},
                core_representation=Ref[Codelist].unresolved(
                    Codelist.urn_for(agency=_AGENCY, id="CL_APP_NOWHERE", version="1.0.0")
                ),
            )
        ],
    )
    sub_scheme = AgencyScheme(
        id="AGENCIES",
        maintainer=f"{_AGENCY}.SX",
        name={"en": "sub-agencies"},
        agencies=[Agency(id="S9", name={"en": "S9"})],
    )
    return [
        # A stable version held, then each kind of version, and itself again.
        *versions(
            "STABLE",
            ("1.0.0", "1.0.0", "AB"),
            ("then-minor-adds", "1.1.0", "ABC"),
            ("then-major", "2.0.0", "CD"),
            ("then-draft", "1.1.0-draft", "AB"),
            ("then-major-0", "0.5.0", "AB"),
            ("then-legacy", "1.1", "AB"),
            ("again-identical", "1.0.0", "AB"),
            ("again-changed", "1.0.0", "ABC"),
        ),
        # A draft held, then a draft, itself changed, and two stable versions.
        *versions(
            "DRAFT",
            ("1.0.0-draft", "1.0.0-draft", "AB"),
            ("then-draft", "1.1.0-draft", "CD"),
            ("again-changed", "1.0.0-draft", "ABC"),
            ("then-stable", "1.2.0", "CD"),
            ("then-second-stable", "1.3.0", "CD"),
        ),
        *versions("ZERO", ("0.5.0", "0.5.0", "AB"), ("then-major-0", "0.6.0", "CD"), ("then-stable", "1.0.0", "CD")),
        *versions("LEGACY", ("1.0", "1.0", "AB"), ("then-legacy", "1.1", "CD"), ("then-stable", "1.1.0", "CD")),
        # Two stable versions held, loaded under REPLACE, then one between them.
        ("append-HIGHEST-1.0.0", replace, _sent(_codelist("1.0.0", "AB", "CL_APP_HIGHEST"))),
        ("append-HIGHEST-2.0.0", replace, _sent(_codelist("2.0.0", "AB", "CL_APP_HIGHEST"))),
        ("append-HIGHEST-then-between", append, _sent(_codelist("1.5.0", "AB", "CL_APP_HIGHEST"))),
        ("append-HIGHEST-again-lower-identical", append, _sent(_codelist("1.0.0", "AB", "CL_APP_HIGHEST"))),
        ("append-TOGETHER-one-message", append, _sent(together)),
        # One message of a codelist the registry lacks and one it holds: as it
        # holds it, then changed, which refuses the new one too.
        (
            "append-TOGETHER-new-and-identical",
            append,
            _sent(beside("NEW_1", _codelist("1.0.0", "AB", "CL_APP_STABLE"))),
        ),
        ("append-TOGETHER-new-and-changed", append, _sent(beside("NEW_2", _codelist("1.0.0", "ABC", "CL_APP_STABLE")))),
        ("append-TOGETHER-new-alone", append, _sent(_codelist("1.0.0", "AB", "CL_APP_NEW_2"))),
        # A codelist held, then sent again with one difference.
        *(
            step
            for probe, change in RESENT.items()
            for step in (
                (f"append-RESEND-{probe}", append, _sent(StructureMessage(codelists=[_resent(probe)]))),
                (f"append-RESEND-{probe}-again", append, _sent(StructureMessage(codelists=[change(_resent(probe))]))),
            )
        ),
        # A reference to a codelist neither sent nor held, and a sub-agency
        # scheme whose maintainer no agency scheme declares.
        ("append-REFERENCE-unresolved", append, _sent(StructureMessage(concept_schemes=[unresolved]))),
        ("append-AGENCY-scheme-undeclared", append, _sent(StructureMessage(agency_schemes=[sub_scheme]))),
        *_concept_steps(),
        *_presentational_steps(),
        # The nested metadata structure `steps` loaded, sent again as it was.
        ("nested-resend", append, _sent(_nested())),
        # SDMX:AGENCIES, which the setup has replaced, sent under APPEND; and
        # a codelist for an agency it does not declare.
        ("agencies-root-append", append, _sent(_root_agencies(_AGENCY, "AG_UNDECLARED"))),
        ("agencies-undeclared-codelist", append, _sent(_maintained("AG_UNDECLARED"))),
        # A sub-agency scheme: appended when new, refused under APPEND once
        # held, replaced whole under REPLACE, and kept from dropping an
        # agency that maintains something.
        ("agencies-sub-append-new", append, _sent(_agencies("S1"))),
        ("agencies-sub-append-held", append, _sent(_agencies("S1", "S2"))),
        ("agencies-sub-replace-drops", replace, _sent(_agencies("S2"))),
        ("agencies-sub-dropped-codelist", append, _sent(_maintained(_SUB_AGENCY))),
        ("agencies-sub-replace-both", replace, _sent(_agencies("S1", "S2"))),
        ("agencies-sub-declared-codelist", append, _sent(_maintained(_SUB_AGENCY))),
        ("agencies-sub-replace-drops-maintainer", replace, _sent(_agencies("S2"))),
        *held_version_steps(),
    ]


def _write(path: Path, content: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content)
    else:
        path.write_bytes(content)


#: Each probe of a version sent under ``REPLACE`` to a registry holding
#: others of the artefact: the versions held, then the versions sent in one
#: message.
LOWER_PROBES: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "patch": (("1.1.0",), ("1.0.1",)),
    "patch-below-patch": (("1.0.5",), ("1.0.3",)),
    "between": (("1.0.0", "1.2.0"), ("1.1.0",)),
    "earlier-major": (("2.0.0",), ("1.5.0",)),
    "later-major-held": (("1.0.0", "2.0.0"), ("1.1.0",)),
    "draft-held": (("1.1.0-draft",), ("1.0.0",)),
    "draft-sent": (("1.1.0",), ("1.0.1-draft",)),
    "major-0": (("0.2.0",), ("0.1.0",)),
    "legacy-held": (("1.1",), ("1.0.1",)),
    "legacy-sent": (("1.1.0",), ("1.0",)),
    "resent": (("1.1.0",), ("1.1.0",)),
    "higher": (("1.1.0",), ("1.1.1",)),
    "message": (("1.1.0",), ("1.0.1", "1.2.0")),
    "together": ((), ("1.1.0", "1.0.1")),
}

#: The artefact kinds beside a codelist sent at ``1.0.1`` to a registry holding ``1.1.0``.
LOWER_KINDS = (*SCHEMES, "dsd", "dataflow")


#: Each probe of a codelist version judged by its step from what the
#: registry holds: the versions held, then the versions sent in one message,
#: each with a code per letter.
STEP_PROBES: dict[str, tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str], ...]]] = {
    "draft-held-adds": ((("1.0.0-draft", "AB"),), (("1.0.1", "ABC"),)),
    "legacy-held-adds": ((("1.0", "AB"),), (("1.0.1", "ABC"),)),
    "major-0-removes": ((("0.1.0", "AB"),), (("0.1.1", "A"),)),
    "draft-sent-removes": ((("1.0.0", "AB"),), (("1.0.1-draft", "A"),)),
    "highest-held-removes": ((("1.0.0", "AB"), ("1.1.0", "ABC")), (("1.2.0", "AB"),)),
    "highest-held-adds": ((("1.0.0", "AB"), ("1.1.0", "ABC")), (("1.1.1", "ABCD"),)),
    "later-major-held-removes": ((("1.0.0", "AB"), ("2.0.0", "ABC")), (("1.1.0", "A"),)),
    "earlier-major-held-adds": ((("1.0.0", "AB"),), (("2.0.0", "ABC"),)),
    "message-patch-adds": ((("1.0.0", "AB"),), (("1.0.1", "ABC"), ("1.1.0", "ABC"))),
    "message-second-adds": ((("1.0.0", "AB"),), (("1.1.0", "ABC"), ("1.1.1", "ABCD"))),
    "message-second-removes": ((("1.0.0", "AB"),), (("1.1.0", "ABC"), ("1.2.0", "A"))),
    "message-none-held": ((), (("1.0.0", "AB"), ("1.0.1", "A"))),
}


def _step_codelists(probe: str, versions: tuple[tuple[str, str], ...]) -> StructureMessage:
    id_ = f"CL_STEP_{probe.upper().replace('-', '_')}"
    return StructureMessage(codelists=[*(_codelist(v, codes, id_).codelists[0] for v, codes in versions)])


def _lower_kind(kind: str, version: str) -> StructureMessage:
    """One *kind* of artefact at *version*, the same but for the version."""
    structure = attrs.evolve(_probe_dsd("lower", "1.1.0"), id="DSD_LOW_REF")
    match kind:
        case "dsd":
            return StructureMessage(data_structures=[attrs.evolve(structure, id="DSD_LOW", version=version)])
        case "dataflow":
            flow = Dataflow(
                id="DF_LOW", maintainer=_AGENCY, version=version, name={"en": "lower"}, structure=Ref.to(structure)
            )
            return StructureMessage(dataflows=[flow])
        case _:
            return _scheme(kind, version, "AB", suffix="LOW")


def _lower_codelists(probe: str, versions: tuple[str, ...]) -> StructureMessage:
    id_ = f"CL_LOW_{probe.upper().replace('-', '_')}"
    return StructureMessage(codelists=[*(_codelist(v, "AB", id_).codelists[0] for v in versions)])


def lower_steps() -> list[tuple[str, bytes]]:
    """Each step sent under ``REPLACE`` to a registry that holds other versions of the artefact, in order.

    A probe's ``-held`` step loads what the registry holds, and the step
    named for the probe sends the versions judged.
    """
    found: list[tuple[str, bytes]] = []
    for probe, (held, sent) in LOWER_PROBES.items():
        if held:
            found.append((f"lower-version-{probe}-held", _sent(_lower_codelists(probe, held), validate=False)))
        found.append((f"lower-version-{probe}", _sent(_lower_codelists(probe, sent), validate=False)))
    reference = attrs.evolve(_probe_dsd("lower", "1.1.0"), id="DSD_LOW_REF")
    found.append(("lower-version-kind-items", _sent(StructureMessage(data_structures=[reference]))))
    for kind in LOWER_KINDS:
        found.append((f"lower-version-kind-{kind}-held", _sent(_lower_kind(kind, "1.1.0"))))
        found.append((f"lower-version-kind-{kind}", _sent(_lower_kind(kind, "1.0.1"))))
    for probe, (held, sent) in STEP_PROBES.items():
        if held:
            found.append((f"held-step-{probe}-held", _sent(_step_codelists(probe, held), validate=False)))
        found.append((f"held-step-{probe}", _sent(_step_codelists(probe, sent), validate=False)))
    found.extend(_referrer_steps())
    return found


def _referrer_steps() -> list[tuple[str, bytes]]:
    """A message whose second version falls short of its step from the first, with a referrer of the second."""
    probe = "message-referrer"
    sent = _step_codelists(probe, (("1.1.0", "ABC"), ("1.1.1", "ABCD")))
    referrer = ConceptScheme(
        id="CS_STEP_MESSAGE_REFERRER",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "probe"},
        concepts=[Concept(id="A", name={"en": "A"}, core_representation=Ref.to(sent.codelists[1]))],
    )
    return [
        (f"held-step-{probe}-held", _sent(_step_codelists(probe, (("1.0.0", "AB"),)), validate=False)),
        (f"held-step-{probe}", _sent(attrs.evolve(sent, concept_schemes=[referrer]), validate=False)),
    ]


#: The codelists the held-version steps load, whose every version is read back after them.
HELD_VERSION_CODELISTS = ("CL_HELD_STABLE", "CL_HELD_DRAFT", "CL_HELD_ZERO", "CL_HELD_LEGACY")


def held_version_steps() -> list[tuple[str, str, bytes]]:
    """Each step of the held-version probes: its name, its ``ACTION`` and its document, in order.

    A registry holding ``1.0.0`` of a codelist is sent versions it does not
    hold under each action, then a new concept scheme that references the
    one added, then ``1.0.0`` with other content, and as held. A registry
    holding a draft is sent it with other content under each action, and
    then as held. One holding a major-0 and one holding a legacy version are
    sent each with other content under ``REPLACE``.
    """
    append, replace = "APPEND", "REPLACE"

    def stable(version: str, codes: str) -> StructureMessage:
        return _codelist(version, codes, "CL_HELD_STABLE")

    def draft(codes: str) -> bytes:
        return _sent(_codelist("1.0.0-draft", codes, "CL_HELD_DRAFT"))

    added = stable("1.1.0", "ABC")
    referrer = ConceptScheme(
        id="CS_HELD_REFERRER",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "referrer"},
        concepts=[Concept(id="C", name={"en": "C"}, core_representation=Ref.to(added.codelists[0]))],
    )
    return [
        ("held-version-stable-held", replace, _sent(stable("1.0.0", "AB"))),
        ("held-version-higher-append", append, _sent(added)),
        ("held-version-higher-replace", replace, _sent(added)),
        ("held-version-lower-append", append, _sent(stable("0.9.0", "A"))),
        ("held-version-lower-replace", replace, _sent(stable("0.9.0", "A"))),
        ("held-version-draft-append", append, _sent(stable("1.2.0-draft", "ABCD"))),
        ("held-version-draft-replace", replace, _sent(stable("1.2.0-draft", "ABCD"))),
        ("held-version-referrer-append", append, _sent(StructureMessage(concept_schemes=[referrer]))),
        ("held-version-changed-append", append, _sent(stable("1.0.0", "ABC"))),
        ("held-version-changed-replace", replace, _sent(stable("1.0.0", "ABC"))),
        ("held-version-held-draft-held", replace, draft("AB")),
        ("held-version-held-draft-changed-append", append, draft("ABC")),
        ("held-version-held-draft-changed-replace", replace, draft("ABCD")),
        ("held-version-resent-replace", replace, _sent(stable("1.0.0", "AB"))),
        ("held-version-held-draft-resent-replace", replace, draft("ABCD")),
        ("held-version-held-zero-held", replace, _sent(_codelist("0.5.0", "AB", "CL_HELD_ZERO"))),
        ("held-version-held-zero-changed-replace", replace, _sent(_codelist("0.5.0", "ABC", "CL_HELD_ZERO"))),
        ("held-version-held-legacy-held", replace, _sent(_codelist("1.0", "AB", "CL_HELD_LEGACY"))),
        ("held-version-held-legacy-changed-replace", replace, _sent(_codelist("1.0", "ABC", "CL_HELD_LEGACY"))),
    ]


#: The loads of the two sources of `combined_sources`: one after the other, and as one load under each action.
COMBINED_PROBES = ("apart", "replace", "append")


def combined_sources(probe: str) -> tuple[StructureMessage, StructureMessage]:
    """Two sources that share two codelists, each holding a version below one of the other's.

    The first holds ``X`` at 1.0.0 and ``Y`` at 1.7.0, and the second ``X``
    at 1.1.0 and ``Y`` at 1.6.0. Each later version adds a code, the step a
    minor version takes.
    """
    x, y = f"CL_COMB_{probe.upper()}_X", f"CL_COMB_{probe.upper()}_Y"
    first = [*_codelist("1.0.0", "AB", x).codelists, *_codelist("1.7.0", "ABC", y).codelists]
    second = [*_codelist("1.1.0", "ABC", x).codelists, *_codelist("1.6.0", "AB", y).codelists]
    return StructureMessage(codelists=first), StructureMessage(codelists=second)


def combined_steps() -> list[tuple[str, str, bytes]]:
    """Each step of the combined-load probes: its name, its ``ACTION`` and its document, in order.

    Every step is one artefact, as `FmrRegistry.submit` sends a load.
    ``apart`` sends the first source and then the second, each in its own
    submission order, under ``REPLACE``. ``replace`` and ``append`` send the
    two sources' artefacts as one load in its submission order; under
    ``append`` a stable version after the first one of its codelist goes
    under ``REPLACE``, as `FmrRegistry.submit` sends it.
    """
    append, replace = "APPEND", "REPLACE"
    found: list[tuple[str, str, bytes]] = []
    for probe in COMBINED_PROBES:
        first, second = combined_sources(probe)
        if probe == "apart":
            ordered = [*submission_order(first), *submission_order(second)]
        else:
            ordered = submission_order(StructureMessage(codelists=[*first.codelists, *second.codelists]))
        added: set[str] = set()
        for number, artefact in enumerate(ordered, start=1):
            later = probe == "append" and stable(artefact.version) and artefact.id in added
            added.add(artefact.id)
            body = _sent(StructureMessage.containing(artefact))
            found.append((f"combined-{probe}-{number}", replace if later or probe != "append" else append, body))
    return found


def record(url: str, auth: tuple[str, str]) -> Path:
    """Record each step against the FMR at `url`; the directory written."""
    fmr = Fmr(url, auth)
    out = RECORDINGS / fmr.version() / "registry-rules"
    planned = steps()
    setup = documents.setup([body for _, body in planned])
    agencies = [_SUB_AGENCY, _AGENCY]
    fmr.wipe(agencies)
    fmr.submit(setup).raise_for_status()
    _write(out / "setup.xml", setup)
    outcomes: dict[str, dict[str, object]] = {}
    for name, body in planned:
        _write(out / f"{name}.xml", body)
        outcomes[name] = outcome(fmr.submit(body))
    served = fmr.fetch(_AGENCY, FORMATS["ml30"][0])
    _write(out / "back" / f"{_AGENCY}-ml30.xml", served.content)
    # After the read-back, which holds what `steps` loaded and nothing of these.
    for name, action, body in append_steps():
        _write(out / f"{name}.xml", body)
        outcomes[name] = outcome(fmr.submit(body, action))
    for name, body in lower_steps():
        _write(out / f"{name}.xml", body)
        outcomes[name] = outcome(fmr.submit(body))
    for name, action, body in combined_steps():
        _write(out / f"{name}.xml", body)
        # The action is recorded: a combined append load sends some versions under REPLACE.
        outcomes[name] = {**outcome(fmr.submit(body, action)), "action": action}
    for codelist in HELD_VERSION_CODELISTS:
        held = fmr.versions("codelist", _AGENCY, codelist, FORMATS["ml30"][0])
        _write(out / "back" / f"{codelist}-ml30.xml", held.content)
    _write(out / "outcomes.json", json.dumps(outcomes, indent=2, sort_keys=True) + "\n")
    root = fmr.agencies("SDMX", FORMATS["ml30"][0])
    _write(out / "back" / "SDMX-AGENCIES-ml30.xml", root.content)
    fmr.wipe(agencies)
    return out
