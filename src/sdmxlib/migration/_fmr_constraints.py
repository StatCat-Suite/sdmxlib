"""The FMR rules for a constraint's content: what FMR 12.5.0 serves back changed (GH-452).

Recorded by `bench/fmr/registry_rules.py` (``read-back-constraints`` and
``read-back-constraint-details``), one feature per constraint. FMR keeps an
excluding cube region, a region key value's cascade and validity, an
attribute's values, a data key's validity and an excluding key set. It
changes these:

- **fmr.constraint-content** (question, one per constraint): three things
  FMR changes in what a constraint selects, each of which a rewrite keeps:

  - it drops ``include="false"`` on a cube region's key value and component
    and on a data key's component, so values the constraint excluded come
    back as the only ones it allows; the rewrite lists every other code of
    the codelist instead;
  - it drops a key set component value's cascade, so ``X`` with its
    descendants comes back as ``X`` alone; the rewrite lists the codes the
    cascade selects, ``X`` and its descendants or, for ``excluderoot``, the
    descendants alone;
  - it keeps one value of a key set component that holds several; the
    rewrite gives the data key one key per value, which selects the same.

  ``rewrite`` makes every one of them in one `Add`; ``omit`` leaves the
  constraint out; ``keep`` sends it for FMR to change. ``rewrite`` is left
  out, and the question says why, when a codelist it needs is not held, an
  excluded value carries a cascade, a language or validity, or nothing would
  be left. ``rewrite`` is recommended where offered, else ``omit`` when an
  exclusion would come back inverted, else nothing.
- **fmr.time-range** (change, no edit): FMR drops a time range on a cube
  region's key value, leaving a region that held only it empty, and drops a
  region component that carries one.
- **fmr.key-validity** (change, no edit): FMR drops a cube region's key
  value validity.
- **fmr.value-language** (change, no edit): FMR drops a component value's
  language, in a region and in a key set.
"""

from collections.abc import Iterator

import attrs

from sdmxlib.migration._types import Add, Blocked, Change, Omit, Option, Question, RuleEntry, asked, registry_change
from sdmxlib.model.codelist import CascadeSelection, Codelist
from sdmxlib.model.constraint import ComponentValueSet, DataConstraint, DataKey, KeyValue, RegionValue
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref, artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Question | Blocked

#: Where the constraint rules' behaviour was recorded.
_EVIDENCE = "bench/fmr/registry_rules.py (read-back-constraints, read-back-constraint-details)"

#: The constraint rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="fmr.constraint-content",
        title="Constraint selection FMR changes",
        explanation=(
            "FMR changes what some constraints select: it reads an excluded value as included, a value with its "
            "descendants as the value alone, and a data key's several values as one."
        ),
        produces=("question",),
        source="registry",
        options={
            "rewrite": "rewritten to select the same in a form FMR keeps",
            "omit": "left out of the result",
            "keep": "sent; FMR changes what it selects",
        },
        evidence=_EVIDENCE,
    ),
    registry_change(
        "fmr.time-range",
        "Time range in a cube region dropped",
        (
            "FMR drops a time range in a constraint's cube region, and a "
            "region that held only a time range comes back empty."
        ),
        _EVIDENCE,
    ),
    registry_change(
        "fmr.key-validity",
        "Key value validity dropped",
        "FMR drops the validity period of a value in a constraint's cube region.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.value-language",
        "Constraint value language dropped",
        "FMR drops the language of a value in a constraint.",
        _EVIDENCE,
    ),
)

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)


def findings(msg: StructureMessage) -> Iterator[Finding]:
    """Every constraint finding for *msg*."""
    for constraint in msg.constraints:
        urn = SdmxUrn.parse(str(artefact_urn(constraint)))
        yield from _read_back(constraint, urn)
        question = _content(msg, constraint, urn)
        if question is not None:
            yield question


def _read_back(constraint: DataConstraint, urn: SdmxUrn[object]) -> Iterator[Finding]:
    """`fmr.time-range`, `fmr.key-validity` and `fmr.value-language` for what *constraint* carries."""
    for index, region in enumerate(constraint.regions):
        yield from _region_keys(urn, index, region.keys)
        yield from _region_components(urn, index, region.components)
    for set_index, key_set in enumerate(constraint.data_key_sets):
        for key_index, key in enumerate(key_set.keys):
            for component_index, component in enumerate(key.components):
                if any(value.lang for value in component.values):
                    where = f"data_key_sets[{set_index}].keys[{key_index}].components[{component_index}].values"
                    yield _change(urn, "fmr.value-language", where, _LANGUAGE)


def _region_keys(urn: SdmxUrn[object], index: int, keys: tuple[KeyValue, ...]) -> Iterator[Change]:
    for key_index, key in enumerate(keys):
        if key.time_range is not None:
            yield _change(urn, "fmr.time-range", f"regions[{index}].keys", _KEY_TIME)
        for name in ("valid_from", "valid_to"):
            if getattr(key, name) is not None:
                where = f"regions[{index}].keys[{key_index}].{name}"
                yield _change(urn, "fmr.key-validity", where, "FMR drops a cube region's key value validity")


def _region_components(urn: SdmxUrn[object], index: int, components: tuple[ComponentValueSet, ...]) -> Iterator[Change]:
    for component_index, component in enumerate(components):
        if component.time_range is not None:
            yield _change(urn, "fmr.time-range", f"regions[{index}].components", _COMPONENT_TIME)
        elif any(value.lang for value in component.values):
            where = f"regions[{index}].components[{component_index}].values"
            yield _change(urn, "fmr.value-language", where, _LANGUAGE)


_KEY_TIME = "FMR drops a time range on a cube region's key value"
_COMPONENT_TIME = "FMR drops a cube region component that carries a time range"
_LANGUAGE = "FMR drops a component value's language"


def _change(urn: SdmxUrn[object], rule: str, path: str, reason: str) -> Change:
    return Change(rule=rule, urn=str(urn), path=path, before=None, after=None, reason=reason, edits=())


def _content(msg: StructureMessage, constraint: DataConstraint, urn: SdmxUrn[object]) -> Question | None:
    """`fmr.constraint-content` for *constraint*, or None when FMR would change nothing it selects."""
    found = _changed(constraint)
    if not found:
        return None
    listed = "; ".join(found)
    rewritten = _rewritten(msg, constraint)
    inverted = any(text.startswith("excluded values") for text in found)
    options = [
        Option(id="omit", consequence="left out of the result", edits=(Omit(urn=urn),)),
        Option(
            id="keep",
            consequence=f"sent; FMR changes what it selects ({listed})",
            edits=(),
            read_back=_read_back_of(constraint, urn),
        ),
    ]
    question = f"FMR changes what {urn.agency}:{urn.id} selects: {listed}."
    if isinstance(rewritten, DataConstraint):
        rewrite = Option(
            id="rewrite",
            consequence="rewritten to select the same in a form FMR keeps",
            edits=(Add(artefact=rewritten),),
        )
        options.insert(0, rewrite)
        question += " Rewrite it to select the same in a form FMR keeps?"
        recommended: str | None = "rewrite"
    else:
        question += f" It cannot be rewritten, since {rewritten}."
        recommended = "omit" if inverted else None
    return Question(
        key=f"fmr.constraint-content@{urn}",
        rule="fmr.constraint-content",
        urn=str(urn),
        question=question,
        options=tuple(options),
        recommended=recommended,
    )


def _changed(constraint: DataConstraint) -> list[str]:
    """What FMR changes in what *constraint* selects, one phrase per kind, each naming its components."""
    by_phrase: dict[str, set[str]] = {}
    for _path, phrase, ids in _changes(constraint):
        by_phrase.setdefault(phrase, set()).update(ids)
    return [phrase.format(", ".join(sorted(ids))) for phrase, ids in by_phrase.items()]


def _read_back_of(constraint: DataConstraint, urn: SdmxUrn[object]) -> list[Change]:
    """What FMR changes in *constraint*, as `Change`s on the field each kind sits in."""
    return [
        Change(
            rule="fmr.constraint-content",
            urn=str(urn),
            path=path,
            before=None,
            after=None,
            reason=phrase.format(", ".join(sorted(ids))),
            edits=(),
        )
        for path, phrase, ids in _changes(constraint)
    ]


_EXCLUDED = "excluded values on {} come back as the only ones allowed"


def _changes(constraint: DataConstraint) -> Iterator[tuple[str, str, set[str]]]:
    """Each field of *constraint* FMR changes, with the phrase for the kind of change and the components."""
    in_regions = {key.dimension_id for region in constraint.regions for key in region.keys if _excludes(key)}
    in_regions |= {c.component_id for region in constraint.regions for c in region.components if _excludes(c)}
    components = [c for key_set in constraint.data_key_sets for key in key_set.keys for c in key.components]
    in_keys = {c.component_id for c in components if _excludes(c)}
    cascading = {
        c.component_id for c in components if any(v.cascade is not CascadeSelection.SELF_ONLY for v in c.values)
    }
    several = {c.component_id for c in components if c.include and len(c.values) > 1}
    found = [
        ("regions", _EXCLUDED, in_regions),
        ("data_key_sets", _EXCLUDED, in_keys),
        ("data_key_sets", "key set values on {} come back without their descendants", cascading),
        ("data_key_sets", "a key set component on {} keeps one of its values", several),
    ]
    yield from ((path, phrase, ids) for path, phrase, ids in found if ids)


def _excludes(selection: KeyValue | ComponentValueSet) -> bool:
    return not selection.include and bool(selection.values)


def _rewritten(msg: StructureMessage, constraint: DataConstraint) -> DataConstraint | str:
    """*constraint* selecting the same in a form FMR keeps, or why it cannot be.

    Each exclusion is listed as the codes it leaves, each key set cascade as
    the codes it selects, and each data key with a component of several
    values becomes one key per value.
    """
    structures = _structures(msg, constraint)
    if not structures:
        return "the message holds none of the structures it constrains"
    reasons: list[str] = []

    def kept[S: (KeyValue, ComponentValueSet)](selection: S) -> S:
        component_id = selection.dimension_id if isinstance(selection, KeyValue) else selection.component_id
        if _excludes(selection):
            left = _left(msg, structures, component_id, selection.values)
            if isinstance(left, str):
                reasons.append(left)
                return selection
            return attrs.evolve(selection, include=True, values=left)
        if isinstance(selection, ComponentValueSet) and any(
            v.cascade is not CascadeSelection.SELF_ONLY for v in selection.values
        ):
            listed = _listed(msg, structures, component_id, selection.values)
            if isinstance(listed, str):
                reasons.append(listed)
                return selection
            return attrs.evolve(selection, values=listed)
        return selection

    regions = [
        attrs.evolve(region, keys=[kept(key) for key in region.keys], components=[kept(c) for c in region.components])
        for region in constraint.regions
    ]
    key_sets = [
        attrs.evolve(
            key_set,
            keys=[
                split
                for key in key_set.keys
                for split in _one_value_each(attrs.evolve(key, components=[kept(c) for c in key.components]))
            ],
        )
        for key_set in constraint.data_key_sets
    ]
    if reasons:
        return reasons[0]
    return attrs.evolve(constraint, regions=regions, data_key_sets=key_sets)


def _listed(
    msg: StructureMessage, structures: list[DataStructure], component_id: str, values: frozenset[RegionValue]
) -> list[RegionValue] | str:
    """*values* with each cascade replaced by the codes it selects, or why they cannot be listed."""
    codelist = _codelist(msg, structures, component_id)
    if isinstance(codelist, str):
        return codelist
    below = codelist.descendants_map()
    listed: list[RegionValue] = []
    for value in values:
        codes = {
            CascadeSelection.SELF_ONLY: [value.value],
            CascadeSelection.INCLUDE_DESCENDANTS: [value.value, *below.get(value.value, ())],
            CascadeSelection.EXCLUDE_ROOT: list(below.get(value.value, ())),
        }[value.cascade]
        listed += [attrs.evolve(value, value=code, cascade=CascadeSelection.SELF_ONLY) for code in codes]
    if not listed:
        return f"a cascade on {component_id} selects no code"
    return listed


def _one_value_each(key: DataKey) -> list[DataKey]:
    """*key* as one key per combination of its components' values: the same selection, one value each."""
    keys = [key]
    for index, component in enumerate(key.components):
        if not component.include or len(component.values) < 2:
            continue
        ordered = sorted(component.values, key=lambda v: v.value)
        keys = [
            attrs.evolve(
                each,
                components=[
                    *each.components[:index],
                    attrs.evolve(component, values=[value]),
                    *each.components[index + 1 :],
                ],
            )
            for each in keys
            for value in ordered
        ]
    return keys


def _codelist(msg: StructureMessage, structures: list[DataStructure], component_id: str) -> Codelist | str:
    """The one codelist *structures* enumerate *component_id* by, or why there is none to read."""
    codelists = {_codelist_urn(dsd, component_id) for dsd in structures}
    if len(codelists) != 1 or None in codelists:
        return f"its structures do not enumerate {component_id} by one codelist"
    (wanted,) = codelists
    held = {str(artefact_urn(codelist)): codelist for codelist in msg.codelists}
    codelist = held.get(str(wanted))
    if not isinstance(codelist, Codelist):
        return f"the codelist enumerating {component_id} is not in the message"
    return codelist


def _left(
    msg: StructureMessage, structures: list[DataStructure], component_id: str, values: frozenset[RegionValue]
) -> list[str] | str:
    """The codes of *component_id*'s codelist that *values* leave, or why they cannot be listed."""
    if any(v.cascade is not CascadeSelection.SELF_ONLY or v.lang or v.valid_from or v.valid_to for v in values):
        return f"a value excluded on {component_id} carries a cascade, a language or validity"
    codelist = _codelist(msg, structures, component_id)
    if isinstance(codelist, str):
        return codelist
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
