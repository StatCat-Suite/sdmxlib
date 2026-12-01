"""The FMR rules for a constraint's content: what FMR 12.5.0 serves back changed (GH-452).

Recorded by `bench/fmr/registry_rules.py` (``read-back-constraints``), one
feature per constraint. FMR keeps an excluding cube region, a value's cascade
and validity, an attribute's values, a data key's validity and an excluding
key set. It changes three things:

- **fmr.excluded-values** (question): FMR drops ``include="false"`` on a cube
  region's key value and on a data key's component values, so values the
  constraint excluded come back as the only ones it allows. ``complement``
  (recommended) lists every other code of the codelist instead, which means
  the same and which FMR keeps; ``omit`` leaves the constraint out; ``keep``
  sends it for FMR to invert. ``complement`` is left out, and the question
  says why, when a codelist is not in the message, the constraint's
  structures enumerate the component differently, a value carries a cascade,
  a language or validity, or nothing would be left.
- **fmr.time-range** (change, no edit): FMR drops a time range on a cube
  region's key value, leaving a region that held only it empty.
- **fmr.key-validity** (change, no edit): FMR drops a cube region's key
  value validity.
"""

from collections.abc import Iterator

import attrs

from sdmxlib.migration._types import Add, Blocked, Change, Omit, Option, Question
from sdmxlib.model.codelist import CascadeSelection, Codelist
from sdmxlib.model.constraint import ComponentValueSet, DataConstraint, KeyValue, RegionValue
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref, artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Question | Blocked

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = {"fmr.excluded-values": ("complement", "omit", "keep")}


def findings(msg: StructureMessage) -> Iterator[Finding]:
    """Every constraint finding for *msg*."""
    for constraint in msg.constraints:
        urn = SdmxUrn.parse(str(artefact_urn(constraint)))
        yield from _read_back(constraint, urn)
        question = _excluded(msg, constraint, urn)
        if question is not None:
            yield question


def _read_back(constraint: DataConstraint, urn: SdmxUrn[object]) -> Iterator[Finding]:
    """`fmr.time-range` and `fmr.key-validity` for each key value of *constraint* that carries them."""
    for index, region in enumerate(constraint.regions):
        for key in region.keys:
            path = f"regions[{index}].keys[{key.dimension_id}]"
            if key.time_range is not None:
                yield Change(
                    rule="fmr.time-range",
                    urn=str(urn),
                    path=f"regions[{index}].keys",
                    before=key.dimension_id,
                    after=None,
                    reason="FMR drops a time range on a cube region's key value",
                    edits=(),
                )
            for name in ("valid_from", "valid_to"):
                value = getattr(key, name)
                if value is not None:
                    yield Change(
                        rule="fmr.key-validity",
                        urn=str(urn),
                        path=f"{path}.{name}",
                        before=str(value),
                        after=None,
                        reason="FMR drops a cube region's key value validity",
                        edits=(),
                    )


def _excluded(msg: StructureMessage, constraint: DataConstraint, urn: SdmxUrn[object]) -> Question | None:
    """`fmr.excluded-values` for *constraint*, or None when it excludes no values FMR would include."""
    excluded = [key.dimension_id for region in constraint.regions for key in region.keys if _excludes(key)]
    excluded += [
        component.component_id
        for key_set in constraint.data_key_sets
        for key in key_set.keys
        for component in key.components
        if _excludes(component)
    ]
    if not excluded:
        return None
    named = ", ".join(sorted(set(excluded)))
    complement = _complemented(msg, constraint)
    options = [
        Option(id="omit", consequence="left out of the result", edits=(Omit(urn=urn),)),
        Option(
            id="keep",
            consequence=f"sent; FMR serves the values it excluded on {named} as the only ones allowed",
            edits=(),
        ),
    ]
    question = (
        f"FMR drops include='false', so {urn.agency}:{urn.id}'s excluded values on {named} come back as the only "
        "values it allows."
    )
    if isinstance(complement, DataConstraint):
        options.insert(
            0,
            Option(
                id="complement",
                consequence=f"each exclusion on {named} listed as the codes it leaves, which FMR keeps",
                edits=(Add(artefact=complement),),
            ),
        )
        question += " List the codes each exclusion leaves instead?"
    else:
        question += f" They cannot be listed as the codes left, since {complement}. Leave it out?"
    return Question(
        key=f"fmr.excluded-values@{urn}",
        rule="fmr.excluded-values",
        urn=str(urn),
        question=question,
        options=tuple(options),
        recommended="complement" if isinstance(complement, DataConstraint) else "omit",
    )


def _excludes(selection: KeyValue | ComponentValueSet) -> bool:
    return not selection.include and bool(selection.values)


def _complemented(msg: StructureMessage, constraint: DataConstraint) -> DataConstraint | str:
    """*constraint* with each exclusion listed as the codes it leaves, or why it cannot be."""
    structures = _structures(msg, constraint)
    if not structures:
        return "the message holds none of the structures it constrains"
    reasons: list[str] = []

    def listed[S: (KeyValue, ComponentValueSet)](selection: S) -> S:
        if not _excludes(selection):
            return selection
        component_id = selection.dimension_id if isinstance(selection, KeyValue) else selection.component_id
        left = _left(msg, structures, component_id, selection.values)
        if isinstance(left, str):
            reasons.append(left)
            return selection
        return attrs.evolve(selection, include=True, values=left)

    regions = [attrs.evolve(region, keys=[listed(key) for key in region.keys]) for region in constraint.regions]
    key_sets = [
        attrs.evolve(
            key_set,
            keys=[attrs.evolve(key, components=[listed(c) for c in key.components]) for key in key_set.keys],
        )
        for key_set in constraint.data_key_sets
    ]
    if reasons:
        return reasons[0]
    return attrs.evolve(constraint, regions=regions, data_key_sets=key_sets)


def _left(
    msg: StructureMessage, structures: list[DataStructure], component_id: str, values: frozenset[RegionValue]
) -> list[str] | str:
    """The codes of *component_id*'s codelist that *values* leave, or why they cannot be listed."""
    if any(v.cascade is not CascadeSelection.SELF_ONLY or v.lang or v.valid_from or v.valid_to for v in values):
        return f"a value excluded on {component_id} carries a cascade, a language or validity"
    codelists = {_codelist_urn(dsd, component_id) for dsd in structures}
    if len(codelists) != 1 or None in codelists:
        return f"its structures do not enumerate {component_id} by one codelist"
    (wanted,) = codelists
    held = {str(artefact_urn(codelist)): codelist for codelist in msg.codelists}
    codelist = held.get(str(wanted))
    if not isinstance(codelist, Codelist):
        return f"the codelist enumerating {component_id} is not in the message"
    dropped = {v.value for v in values}
    left = [code for code in codelist.code_ids() if code not in dropped]
    if not left:
        return f"it excludes every code on {component_id}"
    return left


def _codelist_urn(dsd: DataStructure, component_id: str) -> str | None:
    components = [*dsd.dimensions, *dsd.attributes]
    for component in components:
        if component.id == component_id and isinstance(component.representation, Ref):
            return str(component.representation.urn)
    return None


def _structures(msg: StructureMessage, constraint: DataConstraint) -> list[DataStructure]:
    """The DSDs *constraint* applies to that *msg* holds, through its structures, flows and agreements."""
    attachment = constraint.attachment
    flows = {str(ref.urn) for ref in attachment.dataflows}
    agreements = {str(ref.urn) for ref in attachment.provision_agreements}
    flows |= {
        str(agreement.dataflow.urn)
        for agreement in msg.provision_agreements
        if str(artefact_urn(agreement)) in agreements and agreement.dataflow is not None
    }
    wanted = {str(ref.urn) for ref in attachment.data_structures}
    wanted |= {
        str(flow.structure.urn)
        for flow in msg.dataflows
        if str(artefact_urn(flow)) in flows and flow.structure is not None
    }
    return [dsd for dsd in msg.data_structures if str(artefact_urn(dsd)) in wanted]
