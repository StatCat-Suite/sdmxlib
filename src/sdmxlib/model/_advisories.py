"""Advisories: what the IM states and no wire schema enforces, for messages, metadata sets and partial schemes.

`validate` runs the constraint checks here; `metadata_sets_advisories` and
`partial_scheme_advisories` are called on their own. `model.validation`
re-exports the public names.
"""

import re
from collections.abc import Callable, Iterable, Sequence

import attrs

from sdmxlib.model._facets import FacetChecker
from sdmxlib.model._rebind import _is_attrs_instance
from sdmxlib.model._refshape import item_fields
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.constraint import (
    ComponentValueSet,
    DataConstraint,
    KeyValue,
)
from sdmxlib.model.datastructure import (
    DataStructure,
)
from sdmxlib.model.errors import ValidationIssue
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadataset import MetadataSet, ReportedAttribute
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.ref import Ref
from sdmxlib.model.representation import DataType, Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.valuelist import ValueList
from sdmxlib.model.version import late_binds, version_key


def metadata_sets_advisories(
    artefacts: Iterable[object], lookup: Callable[[SdmxUrn[object]], object]
) -> list[ValidationIssue]:
    """`metadata_set_advisories` over the metadata sets among `artefacts`, each structure looked up once.

    Args:
        artefacts: What a registry just added.
        lookup: The registry's `get`.

    Returns:
        Every rule the sets break, for one `_invariants.advise`.
    """
    found: dict[str, object] = {}

    def cached(urn: SdmxUrn[object]) -> object:
        key = str(urn)
        if key not in found:
            found[key] = lookup(urn)
        return found[key]

    checker = FacetChecker()
    return [
        issue
        for artefact in artefacts
        if isinstance(artefact, MetadataSet)
        for issue in metadata_set_advisories(artefact, cached, checker)
    ]


def metadata_set_advisories(
    ms: MetadataSet, lookup: Callable[[SdmxUrn[object]], object], checker: FacetChecker
) -> list[ValidationIssue]:
    """What a metadata set breaks of IM §7.4.2.1, against the structures `lookup` finds.

    For the registries, which hold a set beside its metadataflow and MSD: a
    message carries one or the other. Nothing is checked of a structure
    `lookup` does not find, so a set added before its metadataflow is not
    checked.

    Args:
        ms: The metadata set.
        lookup: A registry's `get`: an artefact by URN, or None.
        checker: Checks reported values against their text formats.

    Returns:
        The rules the set breaks, for `_invariants.advise`.
    """
    structure = lookup(ms.structure.urn)
    if isinstance(structure, MetadataProvisionAgreement):
        structure = None if structure.metadataflow is None else lookup(structure.metadataflow.urn)
    if not isinstance(structure, Metadataflow):
        return []
    issues: list[ValidationIssue] = []
    _check_metadata_set_targets(ms, structure, issues)
    msd = None if structure.structure is None else lookup(structure.structure.urn)
    if isinstance(msd, MetadataStructure):
        _check_metadata_set_attributes(ms, msd, issues)
        _check_metadata_set_values(ms, msd, issues, checker)
    return issues


def _wildcard_urn(pattern: str) -> re.Pattern[str]:
    """A `WildcardUrnType` as a regular expression: `*` stands for any run of characters."""
    return re.compile(".*".join(re.escape(part) for part in pattern.split("*")))


def _check_metadata_set_targets(ms: MetadataSet, flow: Metadataflow, issues: list[ValidationIssue]) -> None:
    """A metadata set's targets are among its metadataflow's (IM §7.4.2.1).

    "The identifiable objects to which the metadata is to be attached must be
    part of those specified in the relevant Metadataflow or
    MetadataProvisionAgreement." A metadataflow names its targets as
    wildcard URNs; one that names none restricts nothing here.
    """
    if not flow.targets:
        return
    patterns = [_wildcard_urn(target) for target in flow.targets]
    for i, target in enumerate(ms.targets):
        urn = str(target.urn)
        if not any(pattern.fullmatch(urn) for pattern in patterns):
            message = f"targets {urn}, which none of {flow.urn}'s targets ({', '.join(flow.targets)}) covers"
            issues.append(ValidationIssue(path=f"MetadataSet:{ms.id}.targets[{i}]", message=message))


def _check_metadata_set_attributes(ms: MetadataSet, msd: MetadataStructure, issues: list[ValidationIssue]) -> None:
    """A metadata set reports the attributes its MSD defines, as often as it allows (IM §7.4.2.1).

    "The MetadataSet must conform to the MetadataStructureDefinition": each
    reported attribute is one the MSD defines at that place in its tree,
    reported between its `min_occurs` and `max_occurs` times, and a
    presentational one carries no value.
    """

    def walk(reported: Sequence[ReportedAttribute], slots: Sequence[MetadataAttribute], path: str) -> None:
        by_id = {slot.id: slot for slot in slots}
        for attribute in reported:
            if attribute.id not in by_id:
                message = f"reports {attribute.id}, which {msd.urn} does not define here"
                issues.append(ValidationIssue(path=f"{path}[{attribute.id}]", message=message))
        for slot in slots:
            found = [attribute for attribute in reported if attribute.id == slot.id]
            if len(found) < slot.min_occurs or (slot.max_occurs is not None and len(found) > slot.max_occurs):
                bound = "unbounded" if slot.max_occurs is None else slot.max_occurs
                message = f"reports {slot.id} {len(found)} times, and {msd.urn} allows {slot.min_occurs}..{bound}"
                issues.append(ValidationIssue(path=f"{path}[{slot.id}]", message=message))
            for attribute in found:
                if slot.is_presentational and attribute.value is not None:
                    message = f"gives {slot.id} a value, and {msd.urn} makes it presentational, holding none"
                    issues.append(ValidationIssue(path=f"{path}[{slot.id}].value", message=message))
                walk(list(attribute.children), list(slot.children), f"{path}[{slot.id}].children")

    walk(list(ms.attributes), list(msd.attributes), f"MetadataSet:{ms.id}.attributes")


def _reported_texts(value: object) -> list[str]:
    """A reported value as the texts its attribute's text format applies to: each language's, for a multilingual one."""
    if isinstance(value, InternationalString):
        return [localised.text for localised in value.values()]
    if isinstance(value, bool):
        return ["true" if value else "false"]
    return [] if value is None else [str(value)]


def _check_metadata_set_values(
    ms: MetadataSet, msd: MetadataStructure, issues: list[ValidationIssue], checker: FacetChecker
) -> None:
    """Each reported value meets the text format its MSD gives the attribute (IM §7.4.2.1).

    "The content is a string value that must conform to the Representation
    specified for the MetadataAttribute." An XHTML value is markup and is not
    read; a coded one is the codelist's to check.
    """

    def walk(reported: Sequence[ReportedAttribute], slots: Sequence[MetadataAttribute], path: str) -> None:
        by_id = {slot.id: slot for slot in slots}
        for attribute in reported:
            slot = by_id.get(attribute.id)
            if slot is None:
                continue
            facet = slot.representation
            if isinstance(facet, Facet) and facet.type != DataType.XHTML:
                for text in _reported_texts(attribute.value):
                    broken = checker.breaks(facet, text)
                    if broken is not None:
                        message = f"reports {text!r}, which {broken} in the text format {msd.urn} gives {slot.id}"
                        issues.append(ValidationIssue(path=f"{path}[{slot.id}].value", message=message))
            walk(list(attribute.children), list(slot.children), f"{path}[{slot.id}].children")

    walk(list(ms.attributes), list(msd.attributes), f"MetadataSet:{ms.id}.attributes")


def _flat_items(scheme: object) -> dict[str, tuple[str | None, object]]:
    """Each item of an item scheme by id, with the id of the item it is nested under."""
    found: dict[str, tuple[str | None, object]] = {}

    def walk(owner: object, under: str | None) -> None:
        for name, _cls in item_fields(type(owner)):
            for item in getattr(owner, name, ()):
                found[item.id] = (under, item)
                walk(item, item.id)

    walk(scheme, None)
    return found


def _check_partial_items(partial: object, full: object, issues: list[ValidationIssue]) -> None:
    """A partial item scheme holds only its full scheme's items, each as the full scheme has it (IM §3.5.3.1).

    "It cannot contain Items that are not present in the full ItemScheme and
    the content of any one Item (e.g., names and descriptions) cannot deviate
    from the content in the full ItemScheme." Every field of an item is
    compared but the items nested under it, which a partial leaves out by
    design; a nested item is also compared by the item it is nested under.
    """
    theirs = _flat_items(full)
    prefix = f"{type(partial).__name__}:{getattr(partial, 'id', '')}"
    for item_id, (under, item) in _flat_items(partial).items():
        if item_id not in theirs:
            issues.append(ValidationIssue(path=f"{prefix}[{item_id}]", message="is not an item of the full scheme"))
            continue
        full_under, full_item = theirs[item_id]
        nested = {name for name, _cls in item_fields(type(item))}
        compared = attrs.fields(type(item)) if _is_attrs_instance(item) else ()
        differing = [
            f.name
            for f in compared
            if f.eq and f.name not in nested and getattr(item, f.name) != getattr(full_item, f.name)
        ]
        if under != full_under:
            differing.append("parent")
        if differing:
            message = f"differs from the full scheme's item in {', '.join(differing)}"
            issues.append(ValidationIssue(path=f"{prefix}[{item_id}]", message=message))


def partial_scheme_advisories(added: object, held: object) -> tuple[bool, list[ValidationIssue]]:
    """Whether a registry stores `added` over `held`, at one URN, and what a partial among them breaks.

    A partial item scheme added over its full scheme is checked against it and
    not stored: the full scheme holds every item the partial does. A full
    scheme added over a partial is stored, and the partial checked against
    it. Anything else is stored, as `add` always has.

    Args:
        added: What is being added.
        held: What the registry holds at its URN.

    Returns:
        Whether to store `added`, and the rules the partial breaks, for
        `_invariants.advise`.
    """
    if type(added) is not type(held) or not hasattr(added, "is_partial"):
        return True, []
    added_partial, held_partial = bool(getattr(added, "is_partial", False)), bool(getattr(held, "is_partial", False))
    issues: list[ValidationIssue] = []
    if added_partial and not held_partial:
        _check_partial_items(added, held, issues)
        return False, issues
    if held_partial and not added_partial:
        _check_partial_items(held, added, issues)
    return True, issues


def _held_as[T](urn: SdmxUrn[object], held: Sequence[T]) -> list[T]:
    """The artefacts of `held` that `urn` names.

    Its version; the newest for *latest*; or each version a late-bound one takes.
    """
    same = [a for a in held if isinstance(a, MaintainableArtefact) and (a.agency_id, a.id) == (urn.agency, urn.id)]
    if urn.is_latest:
        newest = max(same, key=lambda a: version_key(a.version), default=None)
        return [] if newest is None else [newest]
    return [a for a in same if a.version == urn.version or late_binds(urn.version, a.version)]


def _constrained_structures(dc: DataConstraint, msg: StructureMessage) -> list[DataStructure]:
    """The DSDs of the message `dc` applies to: named, or reached through a dataflow or provision agreement."""
    attachment = dc.attachment
    if attachment is None:
        return []
    flows = [f for ref in attachment.dataflows for f in _held_as(ref.urn, msg.dataflows)]
    for ref in attachment.provision_agreements:
        for agreement in _held_as(ref.urn, msg.provision_agreements):
            if agreement.dataflow is not None:
                flows.extend(_held_as(agreement.dataflow.urn, msg.dataflows))
    structure_urns = [ref.urn for ref in attachment.data_structures]
    structure_urns += [flow.structure.urn for flow in flows if flow.structure is not None]
    found: dict[str, DataStructure] = {}
    for urn in structure_urns:
        for dsd in _held_as(urn, msg.data_structures):
            found[str(dsd.urn)] = dsd
    return list(found.values())


def _enumerations(dsd: DataStructure, msg: StructureMessage) -> dict[str, tuple[str, frozenset[str]]]:
    """Component id → (enumeration URN, its item ids), for each component the message holds the enumeration of.

    A codelist with extensions is left out: the codes it inherits are its
    extensions' to say.
    """
    held: Sequence[Codelist | ValueList] = [*msg.codelists, *msg.value_lists]
    out: dict[str, tuple[str, frozenset[str]]] = {}
    components = [*dsd.dimensions, *dsd.attributes, *dsd.measures]
    for component in components:
        representation = component.representation
        if not isinstance(representation, Ref):
            continue
        for enumeration in _held_as(representation.urn, held):
            if isinstance(enumeration, Codelist) and enumeration.extensions:
                continue
            out[component.id] = (str(enumeration.urn), frozenset(enumeration.code_ids()))
    return out


def _text_formats(dsd: DataStructure) -> dict[str, Facet]:
    """Component id → its text format, for each component of `dsd` that has one, the time dimension's included."""
    components = [*dsd.components, *([dsd.time_dimension] if dsd.time_dimension is not None else [])]
    return {c.id: c.representation for c in components if isinstance(c.representation, Facet)}


def check_constraint_values(msg: StructureMessage, issues: list[ValidationIssue], checker: FacetChecker) -> None:
    """A cube region's values fit the representation the DSD gives the component (IM §12.3.3.1).

    "The value in ComponentValue.value and MemberValue.value must be
    consistent with the Representation declared for the Component." A value
    no schema can check: the representation is another artefact's. An
    enumerated component's value is an item of its codelist or value list,
    checked where the message holds it; a value set with `remove_prefix`
    holds values with the codes' prefix removed and is not compared. Any
    other component's value meets its text format (`FacetChecker`).
    """
    for dc in msg.constraints:
        for dsd in _constrained_structures(dc, msg):
            enumerations, formats = _enumerations(dsd, msg), _text_formats(dsd)
            for r, region in enumerate(dc.regions):
                selections: list[tuple[str, str, KeyValue | ComponentValueSet]] = [
                    (f"keys[{kv.dimension_id}]", kv.dimension_id, kv) for kv in region.keys
                ]
                selections += [(f"components[{c.component_id}]", c.component_id, c) for c in region.components]
                for where, component_id, selection in selections:
                    path = f"DataConstraint:{dc.id}.regions[{r}].{where}"
                    if component_id in formats:
                        for value in sorted(v.value for v in selection.values):
                            broken = checker.breaks(formats[component_id], value)
                            if broken is not None:
                                message = (
                                    f"selects {value!r}, which {broken} in the text format {dsd.urn} "
                                    f"gives {component_id}"
                                )
                                issues.append(ValidationIssue(path=path, message=message))
                        continue
                    if selection.remove_prefix or component_id not in enumerations:
                        continue
                    urn, items = enumerations[component_id]
                    unknown = sorted(v.value for v in selection.values if v.value not in items)
                    if unknown:
                        message = (
                            f"selects {', '.join(map(repr, unknown))}, which {urn} does not hold; {dsd.urn} "
                            f"enumerates {component_id} with it"
                        )
                        issues.append(ValidationIssue(path=path, message=message))


def check_sentinel_values(msg: StructureMessage, issues: list[ValidationIssue], checker: FacetChecker) -> None:
    """Each sentinel value is a value of its text format's type (IM §5.3.2.2).

    A sentinel has "special meaning within their data type": `-1` for "not
    applicable" is an Integer. It needs to meet none of the format's other
    facets, since a value equal to it is exempt from them.
    """
    for dsd in msg.data_structures:
        for component_id, facet in _text_formats(dsd).items():
            for sentinel in facet.sentinel_values:
                broken = checker.type_breaks(facet, sentinel.value)
                if broken is not None:
                    issues.append(
                        ValidationIssue(
                            path=f"DataStructure:{dsd.id}.{component_id}.sentinel_values",
                            message=f"names the sentinel value {sentinel.value!r}, which {broken}",
                        )
                    )


def check_metadata_usages(msg: StructureMessage, issues: list[ValidationIssue]) -> None:
    """A data structure's metadata structure is flat and defines each attribute it uses.

    SDMX-ML 3.0 and 3.1 document on ``DataStructure/Metadata`` that "the
    referenced metadata set cannot contain nested metadata attributes, as
    these are not supported in the data"; a `MetadataAttributeUsage` names
    one of that structure's attributes by id. Checked where the message holds
    the metadata structure.
    """
    for dsd in msg.data_structures:
        if dsd.metadata is None:
            continue
        for msd in _held_as(dsd.metadata.urn, msg.metadata_structures):
            nesting = [attribute for attribute in msd.attributes if attribute.children]
            for attribute in nesting:
                nested = ", ".join(child.id for child in attribute.children)
                message = (
                    f"references {msd.urn}, whose attribute {attribute.id} nests {nested}; the metadata "
                    "structure of a data structure has no nested attributes"
                )
                issues.append(ValidationIssue(path=f"DataStructure:{dsd.id}.metadata", message=message))
            defined = {attribute.id for attribute in msd.attributes}
            for usage in dsd.metadata_attributes:
                if usage.id not in defined:
                    message = f"uses {usage.id}, which {msd.urn} does not define at its top level"
                    issues.append(
                        ValidationIssue(path=f"DataStructure:{dsd.id}.metadata_attributes[{usage.id}]", message=message)
                    )


def _late_binds_minor(version: str) -> bool:
    """Whether a reference version takes later minor versions: a `+` on its major or minor part.

    `2.0+.0` and `2+.0.0` do; `2.0.0+`, which takes later patches of one
    minor, and a plain version do not.
    """
    return any(part.endswith("+") for part in version.split(".")[:2])


def check_evolving_structure_constraints(msg: StructureMessage, issues: list[ValidationIssue]) -> None:
    """A dataflow late-bound to an evolving DSD's minor versions names its dimensions (IM §5.3.2.1).

    "A Dataflow may optionally define which Dimensions it uses, by defining a
    DimensionConstraint (this is a mandatory requirement if the
    DataStructureDefinition sets its' evolvingStructure property to 'true' and
    is sematically referenced by the Dataflow)" — referenced "on the latest
    minor version", by a `+` on the minor part (§5.3.2.2 and its footnote; the
    3.1 XSD's `DataflowType` says the same). A wildcard names no one DSD, so
    every DSD of the message it can bind to is asked whether it evolves.
    """
    for flow in msg.dataflows:
        if flow.structure is None or flow.dimension_constraint:
            continue
        ref = flow.structure.urn
        if not _late_binds_minor(ref.version):
            continue
        evolving = [
            dsd
            for dsd in msg.data_structures
            if dsd.evolving_structure
            and (dsd.maintainer.id, dsd.id) == (ref.agency, ref.id)
            and late_binds(ref.version, dsd.version)
        ]
        if evolving:
            message = (
                f"is bound to {ref} and {evolving[0].urn} is an evolving structure, so the IM requires a "
                "dimension constraint naming the dimensions it uses"
            )
            issues.append(ValidationIssue(path=f"Dataflow:{flow.id}.dimension_constraint", message=message))
