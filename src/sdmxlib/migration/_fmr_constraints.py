"""The FMR rules for a constraint's content: what FMR 12.5.0 serves back changed.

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

And it refuses one (the ``constraint-code-*`` steps):

- **fmr.constraint-code** (question, one per constraint): FMR resolves each
  value of a cube region's key and component, and each value of a key set's
  key, against the codelist that enumerates the component in the structure
  the constraint applies to, the component's own or its concept's, and
  refuses the constraint when the codelist lacks the code ("Could not
  resolve reference from structure Data Constraint ... to structure Code").
  It resolves an excluded value, a value with a cascade and a draft
  constraint's the same way. It takes any value of a component enumerated by
  a value list or holding text, of a component the structure lacks, and of a
  key set key's component. ``strip`` (recommended) takes each such value out,
  which selects the same data, since no data holds a code its codelist
  lacks: an excluded value set left empty goes, as does a data key naming
  such a value, and an excluded key set left with no key. It is left out,
  and the question says why, when an included value set, an included key
  set or the constraint would be left empty. ``omit`` leaves the constraint
  out; ``keep`` sends it to be refused. A constraint whose structure or
  codelist the message does not hold is not judged.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from typing import Self

import attrs
from attrs import frozen

from sdmxlib.migration._omit import LEFT_OUT
from sdmxlib.migration._types import (
    Add,
    Blocked,
    Change,
    Omit,
    Option,
    Question,
    RuleEntry,
    Transform,
    asked,
    registry_change,
)
from sdmxlib.model.codelist import CascadeSelection, Codelist
from sdmxlib.model.constraint import ComponentValueSet, DataConstraint, DataKey, KeyValue, RegionValue
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref, artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Question | Blocked

#: Where the constraint rules' behaviour was recorded.
_EVIDENCE = "bench/fmr/registry_rules.py (read-back-constraints, read-back-constraint-details)"

#: The rule for a constraint value FMR cannot resolve.
CODE = "fmr.constraint-code"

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
            "omit": LEFT_OUT,
            "keep": "sent; FMR changes what it selects",
        },
        evidence=_EVIDENCE,
    ),
    RuleEntry(
        id=CODE,
        title="Constraint value its codelist lacks",
        explanation=(
            "FMR refuses a constraint that names a code the codelist of the constrained dimension or attribute "
            "does not hold."
        ),
        produces=("question",),
        source="registry",
        options={
            "strip": "written without the values the codelist lacks",
            "omit": LEFT_OUT,
            "keep": "sent as it is, and refused by FMR",
        },
        evidence="bench/fmr/registry_rules.py (constraint-code-*)",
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
        unresolved = _unresolved_question(msg, constraint, urn)
        if unresolved is not None:
            yield unresolved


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
        Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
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


def _unresolved_question(msg: StructureMessage, constraint: DataConstraint, urn: SdmxUrn[object]) -> Question | None:
    """`fmr.constraint-code` for *constraint*, or None when FMR resolves every value it names."""
    lacking = _Lacking.of(msg, constraint)
    found = lacking.found(constraint)
    if not found:
        return None
    listed = "; ".join(f"{component}: {', '.join(sorted(values))}" for component, values in sorted(found.items()))
    stripped = _stripped(constraint, lacking)
    options = [
        Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
        Option(id="keep", consequence="sent as it is, and refused by FMR", edits=(), refuses=(str(urn),)),
    ]
    question = (
        f"{urn.agency}:{urn.id}({urn.version}) names codes the codelist of the component lacks ({listed}), "
        "and FMR refuses a constraint it cannot resolve a code of."
    )
    if isinstance(stripped, DataConstraint):
        strip = Option(
            id="strip",
            consequence="written without those values, which selects the same data",
            edits=(Transform(urn=urn, name=CODE),),
        )
        options.insert(0, strip)
        question += " Take those values out?"
    else:
        question += f" They cannot be taken out, since {stripped}."
    return Question(
        key=f"{CODE}@{urn}",
        rule=CODE,
        urn=str(urn),
        question=question,
        options=tuple(options),
        recommended="strip" if isinstance(stripped, DataConstraint) else None,
    )


@frozen
class _Lacking:
    """The codes each component of a constraint's structures is enumerated by, to find the values they lack.

    Attributes:
        codes: Each component id to the code ids of each codelist that
            enumerates it in a structure the constraint applies to. A
            component enumerated by a value list, holding text, or whose
            codelist the message does not hold has none, and no value of it
            is lacking.
    """

    codes: Mapping[str, tuple[frozenset[str], ...]]

    @classmethod
    def of(cls, msg: StructureMessage, constraint: DataConstraint) -> Self:
        """What the structures *constraint* applies to in *msg* enumerate each component by."""
        held = {str(artefact_urn(codelist)): frozenset(codelist.code_ids()) for codelist in msg.codelists}
        concepts = {
            str(scheme.ref_to(concept.id).urn): concept.core_representation
            for scheme in msg.concept_schemes
            for concept in scheme.concepts
        }
        codes: dict[str, list[frozenset[str]]] = {}
        for dsd in _structures(msg, constraint):
            for component in (*dsd.dimensions, *dsd.attributes, *dsd.measures):
                own = component.local_representation
                if own is None and isinstance(component.concept, Ref):
                    own = concepts.get(str(component.concept.urn))
                known = held.get(str(own.urn)) if isinstance(own, Ref) else None
                if known is not None:
                    codes.setdefault(component.id, []).append(known)
        return cls({component: tuple(known) for component, known in codes.items()})

    def lacks(self, component_id: str, value: str) -> bool:
        """Whether a codelist enumerating *component_id* lacks *value*."""
        return any(value not in known for known in self.codes.get(component_id, ()))

    def found(self, constraint: DataConstraint) -> dict[str, set[str]]:
        """Each component of *constraint* to the values FMR cannot resolve for it."""
        named: list[tuple[str, str]] = []
        for region in constraint.regions:
            named += [(key.dimension_id, value.value) for key in region.keys for value in key.values]
            named += [(c.component_id, value.value) for c in region.components for value in c.values]
        for key_set in constraint.data_key_sets:
            named += [pair for key in key_set.keys for pair in key.values]
        found: dict[str, set[str]] = {}
        for component_id, value in named:
            if self.lacks(component_id, value):
                found.setdefault(component_id, set()).add(value)
        return found


def _stripped(constraint: DataConstraint, lacking: _Lacking) -> DataConstraint | str:
    """*constraint* without the values `_Lacking.found` finds, or why they cannot be taken out."""
    reasons: list[str] = []
    regions = []
    for region in constraint.regions:
        stripped = attrs.evolve(
            region,
            keys=_resolved(region.keys, lacking, reasons),
            components=_resolved(region.components, lacking, reasons),
        )
        if stripped.keys or stripped.components:
            regions.append(stripped)
    key_sets = []
    for key_set in constraint.data_key_sets:
        keys = [key for key in key_set.keys if not any(lacking.lacks(*pair) for pair in key.values)]
        if keys:
            key_sets.append(attrs.evolve(key_set, keys=keys))
        elif key_set.is_included:
            reasons.append("every key of a key set names one")
    if not reasons and not regions and not key_sets:
        reasons.append("nothing would be left of it")
    if reasons:
        return reasons[0]
    return attrs.evolve(constraint, regions=regions, data_key_sets=key_sets)


def _resolved[S: (KeyValue, ComponentValueSet)](
    selections: Iterable[S], lacking: _Lacking, reasons: list[str]
) -> list[S]:
    """*selections* without the values *lacking* finds; an included one left empty adds why to *reasons*.

    An excluded value set left empty is dropped: it excluded nothing the
    data can hold.
    """
    left: list[S] = []
    for selection in selections:
        component_id = selection.dimension_id if isinstance(selection, KeyValue) else selection.component_id
        values = [value for value in selection.values if not lacking.lacks(component_id, value.value)]
        if len(values) == len(selection.values):
            left.append(selection)
        elif values:
            left.append(attrs.evolve(selection, values=values))
        elif selection.include:
            reasons.append(f"every value it allows on {component_id} is one")
    return left


def _strip_unresolved(constraint: DataConstraint, msg: StructureMessage) -> DataConstraint:
    """*constraint* without the values the codelists of *msg* lack, when they can be taken out."""
    stripped = _stripped(constraint, _Lacking.of(msg, constraint))
    return stripped if isinstance(stripped, DataConstraint) else constraint


#: The transform ``fmr.constraint-code``'s ``strip`` names. It reads the
#: codelists of the message the constraint is in.
MESSAGE_TRANSFORMS: dict[str, Callable[[DataConstraint, StructureMessage], DataConstraint]] = {CODE: _strip_unresolved}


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
