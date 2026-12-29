"""The FMR rules of a migration: what Fusion Metadata Registry 12.5.0 does beyond the XSD.

Each rule states a behaviour recorded against FMR 12.5.0 by
`bench/fmr/registry_rules.py` and replayed by
`tests/integration/test_fmr_registry_rules.py`, so the plan predicts what FMR
will do before anything is sent:

- **fmr.actual-constraint** (question): FMR refuses every `Actual`
  DataConstraint ("Submission of DataConstraints with Role specified as
  'Actual' is not supported"). Left out (recommended), or kept and refused.
- **fmr.version-increment** (question): FMR judges each final version of a
  versioned artefact against the accepted final version numbered just before
  it, and refuses one numbered below the step its change needs ("Version is
  lower then the expected version of 2.0.0"). A version that removes
  something or changes it incompatibly needs the next major; one that adds
  something, or moves a reference to a new minor version, needs the next
  minor, so a patch version may change only names, descriptions, annotations
  and the order of items. A version at the step or past it asks nothing.
  One question per artefact, keyed on its first such version. Its final
  versions renumbered (recommended): each such version moves to the step it
  needs and every other version keeps its step from the one before, so
  ``1.5``, ``1.6`` (removes), ``1.7`` become ``1.5.0``, ``2.0.0``, ``2.1.0``,
  and ``1.0.0``, ``1.0.3`` (adds) become ``1.0.0``, ``1.1.0``, overriding the
  version rule's moves; or every final version before the last such change
  left out; or kept, naming each version FMR refuses. Blocked when a
  renumbered version is one the message holds as a non-final version.

  What counts, by class:

  - a codelist, a category scheme and a value list: an item removed needs
    the next major, and one added the next minor (`findings`);
  - a concept scheme (`scheme_findings`): a concept removed, or one whose
    parent or core representation changes, needs the next major, and a
    concept added the next minor. A representation is compared as FMR holds
    it: a bare String is none, and ``isMultiLingual`` does not count. Its
    occurrences count as a data attribute's do, below;
  - a DSD and an MSD (`structure_findings`): a DSD may add an optional
    attribute or measure, and an MSD any attribute, at the next minor;
    neither may remove a component or change one's concept or
    representation short of the next major, and a DSD may not change its
    dimensions, add a mandatory attribute or measure, or change an
    attribute's usage or attachment. A data attribute's occurrences count
    by whether its minimum is 0 and whether its bounded maximum is above 1,
    FMR reading an unbounded one as 1: either changing needs the next
    major, a measure's do not count. A metadata attribute's maximum needs
    the next minor when a bounded one rises, and the next major when it
    falls or moves to or from unbounded, as making the attribute
    presentational or reported does; its minimum does not count;
  - a dataflow and a metadataflow by the structure each references, a
    provision agreement by its dataflow, and a metadata provision agreement
    by its metadataflow (`flow_findings`, `agreement_findings`).

  A reference counts by the version it names: one moved to a new major needs
  the referrer's next major, and one moved to a new minor its next minor. So
  `plan` judges the concept schemes once the other item schemes are
  answered, the DSDs and MSDs after them, then the flows, then the
  agreements, each on the versions the answers before it make, and lists in
  `Question.depends_on` of a flow or an agreement the questions that can
  move what it references. `Plan.apply` judges those two again on the
  answers it is given (`Plan.settled`), so a row answer that keeps the
  structure at its version settles the flow's question.

  `fmr_bumps` gives ``version.semantic-clash``'s ``bump`` the same check: the
  next minor version nothing holds puts the legacy content after every
  version below it, and when FMR would refuse it there, or the version
  after it, the bump moves to the next major version nothing holds.

  Given what the registry holds (`plan`'s ``held``, as `Held`), a run takes
  in the held stable versions whose content is known, between the
  message's: a version sent is judged against a held one below it, a held
  version is never moved, and a major step lands above every major held.
  ``omit-earlier`` is then not offered. A version below the latest held in
  its major is asked about as **fmr.lower-version** (question: left out
  with what references it, or kept and refused) and leaves the run. The
  bump moves off a version the registry holds, or one that is not above
  the latest held of its major.

  A held version with the shape of a version sent is the message's own,
  from an earlier load of it (`_placed`). At the number sent it is asked
  about by neither rule. Above it, it is where an earlier ``renumber``
  put the version sent: ``renumber`` lands on it again, and ``bump`` stays
  on one. A held version of another shape is landed above. The registry is
  read by the id FMR holds, which is upper-cased.
- **fmr.related-dimensions** (change, no edit): FMR serves an attribute's
  related dimensions in the DSD's order.
- **fmr.related-measures** (change, no edit): FMR serves an observation
  attribute with no measure relationship, as 2.1's PrimaryMeasure
  relationship reads, as related to every measure of the DSD.
- **fmr.monolingual** (change, no edit): FMR drops ``isMultiLingual="false"``
  from the TextFormat of an attribute, a measure, a metadata attribute and a
  concept's core representation, and 3.0 reads one with none as
  multilingual. A dimension's TextFormat has no such flag.
- **fmr.bare-text-format** (change, no edit): FMR drops a TextFormat that
  says nothing but its multilinguality, a bare String, whether multilingual
  or not, from each of those four places and from a dimension, so the
  representation is served as none. A String with a facet, such as a
  length, is served as sent.
- **fmr.min-occurs** (change, no edit): FMR serves a metadata attribute it
  holds with no representation, sent so or by ``fmr.bare-text-format``, at
  ``0..unbounded`` as ``1..unbounded``. Every other recorded bound, ``0..1``
  to ``2..5``, is served as sent when written as `Target.fmr` writes it,
  with ``maxOccurs`` stated: FMR reads an absent one as unbounded.

FMR serves a metadata attribute nested in another as it serves a top-level
one, and a change's path runs through the parents as `sl.diff` writes it:
``attributes[VAR].children[VAR_NOTES].min_occurs``.
- **fmr.unbounded-occurs** (change, no edit): FMR serves a DSD attribute's,
  a measure's and a concept's ``maxOccurs="unbounded"`` as absent, which
  reads as 1, and spells a bound of 1 the same way in SDMX-JSON 2.0: a
  repeatable component stops being repeatable. A finite bound, ``0..3`` or
  ``2..5``, is served as sent; a metadata attribute's unbounded one is too.
- **fmr.id-case** (question): FMR upper-cases a maintainable id with
  lower-case letters (``CL_low`` is stored as ``CL_LOW``), and SDMX ids are
  case-sensitive, so a reference to the original stops resolving. Renamed to
  the upper-cased id with every reference following (recommended), or sent
  as it is for FMR to rename.
- **fmr.id-case-clash** (blocked): two artefacts of one class, agency and
  version whose ids differ only by case become one URN in FMR. At a legacy
  version the second submission replaces the first, losing it silently; at a
  final semantic version FMR refuses the second ("Semantically versioned
  structure can not be modified").

The constraint rules, ``fmr.constraint-content``, ``fmr.time-range``,
``fmr.key-validity`` and ``fmr.value-language``, are in `migration._fmr_constraints`, and the metadata
rules, ``fmr.metadata-link``, ``fmr.annotation-urls``, ``fmr.uri``,
``fmr.external-reference`` and ``fmr.external-without-url``, in
`migration._fmr_metadata`, and the time-facet rules, ``fmr.start-time`` and
``fmr.end-time``, in `migration._fmr_time`, and the structural details,
``fmr.optional-dimensions``, ``fmr.hierarchy-level``,
``fmr.frequency-format-mapping``, ``fmr.fixed-value-map-values``,
``fmr.fixed-value-map-annotation`` and ``fmr.attribute-list-annotations``,
in `migration._fmr_details`; all run here. ``fmr.unstable-reference`` is in
`migration._fmr_stability`, which `plan` runs after the other rules, since it
judges the versions their answers make.

`Target.fmr` also allows the deviation FMR shares with .Stat NSI: a code whose
parent is not an NCName (``non-ncname-parent``), which FMR accepts and serves
in SDMX-ML 3.0.0 though the XSD forbids it.
"""

import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from itertools import pairwise
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import _fmr_constraints, _fmr_details, _fmr_metadata, _fmr_time
from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._omit import LEFT_OUT
from sdmxlib.migration._types import (
    Blocked,
    Change,
    Move,
    Omit,
    Option,
    Question,
    RuleEntry,
    Target,
    asked,
    registry_change,
)
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.category import Category, CategoryScheme
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.concept import ConceptScheme
from sdmxlib.model.constraint import ConstraintType
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import AttachmentLevel, AttributeUsage, DataStructure, Dimension
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref, SupportsUrn, artefact_urn
from sdmxlib.model.representation import DataType, Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.valuelist import ValueList
from sdmxlib.model.version import version_key

type Finding = Change | Question | Blocked

#: Where the FMR rules' behaviour was recorded.
EVIDENCE = "bench/fmr/registry_rules.py"


#: The rules here, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="fmr.actual-constraint",
        title="Actual data constraint",
        explanation="FMR refuses every data constraint whose role is Actual.",
        produces=("question",),
        source="registry",
        options={"omit": LEFT_OUT, "keep": "sent, and refused by FMR"},
        evidence=EVIDENCE,
    ),
    RuleEntry(
        id="fmr.version-increment",
        title="Version numbered below the step its change needs",
        explanation=(
            "FMR refuses a final version numbered below the step its change needs: the next major version when "
            "it removes something, changes a structure in a way users of the previous version cannot follow, or "
            "references a new major version; the next minor version when it adds something or references a new "
            "minor version."
        ),
        produces=("question", "blocked"),
        source="registry",
        options={
            "renumber": "final versions renumbered so each such change takes the step it needs; references follow",
            "omit-earlier": "every final version before the last such change left out, with what references it",
            "keep": "sent as numbered, and FMR refuses each version short of its step",
        },
        evidence=EVIDENCE,
    ),
    registry_change(
        "fmr.related-dimensions",
        "Related dimensions reordered",
        "FMR serves an attribute's related dimensions in the order of the data structure's dimensions.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.related-measures",
        "Attribute related to every measure",
        "FMR serves an observation attribute with no measure relationship as related to every measure.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.monolingual",
        "Single-language text served as multilingual",
        "FMR drops the flag that marks a text format as one language, so the text is served as multilingual.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.bare-text-format",
        "Plain string format dropped",
        "FMR drops a text format that says only that the value is a string, so it is served with no representation.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.min-occurs",
        "Optional metadata attribute served as required",
        "FMR serves a metadata attribute with no representation that may occur zero times as occurring at least once.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.unbounded-occurs",
        "Repeatable component served as single",
        "FMR serves an attribute, a measure or a concept that may repeat without limit as occurring at most once.",
        EVIDENCE,
    ),
    RuleEntry(
        id="fmr.id-case",
        title="Lower-case letters in an id",
        explanation=(
            "FMR upper-cases an artefact id that has lower-case letters, so references to the original id stop "
            "resolving unless the artefact is renamed first."
        ),
        produces=("question",),
        source="registry",
        options={
            "rename": "renamed to the upper-cased id; references follow",
            "accept": (
                "sent as it is; FMR holds it under the upper-cased id, and references to the original stop resolving"
            ),
        },
        evidence=EVIDENCE,
    ),
    RuleEntry(
        id="fmr.id-case-clash",
        title="Ids that differ only by case",
        explanation=(
            "FMR holds two artefacts whose ids differ only by case under one id, so the second replaces the first "
            "or is refused."
        ),
        produces=("blocked",),
        source="registry",
        evidence=EVIDENCE,
    ),
)

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)

_LEGACY = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?\Z")


def findings(msg: StructureMessage, plan_target: Target, registry: Held) -> Iterator[Finding]:
    """Every FMR finding for *msg*, when the target is an FMR release holding *registry*."""
    if plan_target.registry is None or not plan_target.registry.startswith("fmr-"):
        return
    yield from _actual_constraints(msg)
    yield from _judged(_item_shaped(msg), registry)
    yield from _related_dimensions(msg)
    yield from _related_measures(msg)
    yield from _text_formats(msg)
    yield from _min_occurs(msg)
    yield from _unbounded_occurs(msg)
    yield from _fmr_constraints.findings(msg)
    yield from _fmr_metadata.findings(msg)
    yield from _fmr_time.findings(msg)
    yield from _fmr_details.findings(msg)
    yield from _id_case(msg)


def _urn(artefact: SupportsUrn) -> SdmxUrn[object]:
    return SdmxUrn.parse(str(artefact_urn(artefact)))


def _actual_constraints(msg: StructureMessage) -> Iterator[Finding]:
    for constraint in msg.constraints:
        if constraint.constraint_type is not ConstraintType.ACTUAL:
            continue
        urn = _urn(constraint)
        yield Question(
            key=f"fmr.actual-constraint@{urn}",
            rule="fmr.actual-constraint",
            urn=str(urn),
            question=f"FMR refuses every Actual DataConstraint, and {urn.agency}:{urn.id} is one. Leave it out?",
            options=(
                Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
                Option(id="keep", consequence="sent, and refused by FMR", edits=(), refuses=(str(urn),)),
            ),
            recommended="omit",
        )


def _final_semantic(artefact: MaintainableArtefact) -> str | None:
    """The 3.x version *artefact* moves to as a final one, or None when it is not final."""
    version = artefact.version
    flag: bool | None = getattr(artefact, "legacy_is_final", None)
    if _LEGACY.match(version):
        if not flag:
            return None
        parts = version.split(".")
        return ".".join([*parts, *["0"] * (3 - len(parts))])
    if "-" in version or flag is False:
        return None
    return version


def _item_shaped(msg: StructureMessage) -> Iterator[tuple[MaintainableArtefact, _Shape]]:
    """Each artefact whose versions FMR judges by their items alone, with its shape."""
    for codelist in msg.codelists:
        yield codelist, _Shape(dict.fromkeys(codelist.codes.ids(), ""))
    for scheme in msg.category_schemes:
        yield scheme, _Shape(dict.fromkeys(_category_paths(scheme.categories, ""), ""))
    for value_list in msg.value_lists:
        yield value_list, _Shape(dict.fromkeys((value.id for value in value_list.items), ""))


def _category_paths(categories: Iterable[Category], prefix: str) -> Iterator[str]:
    """Each category's path from the scheme, depth first: a category's id is unique only among its siblings."""
    for category in categories:
        path = f"{prefix}{category.id}"
        yield path
        yield from _category_paths(category.categories, f"{path}.")


@frozen
class _Shape:
    """What FMR judges a later final version of an artefact by.

    Attributes:
        facts: Each fact to its value: an item, a component, a list of
            components, or a reference at its major version. A later version
            short of the next major keeps every fact with its value, and one
            short of the next minor adds none.
        minor: Each fact that can hold a reference, to its value with the
            reference at its minor version. A later version short of the
            next minor keeps each value.
        ceilings: Each fact with a bounded maximum number of occurrences,
            to that maximum. A later version short of the next major lowers
            none, and one short of the next minor raises none.
    """

    facts: Mapping[str, str]
    minor: Mapping[str, str] = field(factory=dict)
    ceilings: Mapping[str, int] = field(factory=dict)


@frozen
class _Final:
    """One final version in a run: the artefact, its 3.x version and its shape."""

    artefact: MaintainableArtefact
    version: str
    shape: _Shape


@frozen
class _Step:
    """The step a final version falls short of, for what it does to the final version before it.

    Attributes:
        tier: The part of the version the change needs moved.
        expected: The lowest version FMR takes it at.
        cause: What it does: ``removes`` a fact, ``changes`` one, ``adds``
            one, ``moves`` a reference to a new minor version, or ``raises``
            a maximum number of occurrences.
        facts: The facts it does that to, sorted.
    """

    tier: Literal["major", "minor"]
    expected: str
    cause: Literal["removes", "changes", "adds", "moves", "raises"]
    facts: tuple[str, ...]


@frozen
class _Run:
    """One artefact's versions, as FMR judges them.

    Attributes:
        finals: Its final versions, in version order.
        held: Its non-final versions, as the message numbers them.
        clashing: Each final legacy ``X.Y`` whose ``X.Y.0`` the message
            holds too, by URN as text. ``version.semantic-clash`` decides its
            version, so it is not one of `finals`.
        registry: The stable versions the registry holds with their content,
            less those the message sends.
        occupied: Every stable version the registry holds.
    """

    finals: tuple[_Final, ...]
    held: frozenset[str]
    clashing: Mapping[str, _Final]
    registry: tuple[_Final, ...] = ()
    occupied: frozenset[str] = frozenset()


@frozen
class Held:
    """The stable versions a registry holds, as FMR judges a version sent against them.

    Attributes:
        finals: Each artefact's held stable versions whose content is known,
            by class, agency and id.
        versions: Each artefact's held stable versions, those named by URN
            alone too.
        every: Every version held of each artefact, stable or not, by
            class, agency and upper-cased id, as FMR holds an id.
    """

    finals: Mapping[_Identity, tuple[_Final, ...]] = field(factory=dict)
    versions: Mapping[_Identity, frozenset[str]] = field(factory=dict)
    every: Mapping[_Identity, frozenset[str]] = field(factory=dict)


def held_versions(held: Iterable[MaintainableArtefact | SdmxUrn[object] | str]) -> Held:
    """What *held* gives the version rules: each artefact as the registry serves it, or its URN."""
    listed = list(held)
    content = [found for found in listed if isinstance(found, MaintainableArtefact)]
    finals: dict[_Identity, list[_Final]] = {}
    for final in stable_shapes(StructureMessage.containing(*content)).values():
        urn = _urn(final.artefact)
        finals.setdefault((urn.artefact_class, urn.agency, urn.id.upper()), []).append(final)
    versions: dict[_Identity, set[str]] = {}
    every: dict[_Identity, set[str]] = {}
    for found in listed:
        urn = _urn(found) if isinstance(found, MaintainableArtefact) else SdmxUrn.parse(str(found))
        if urn.item_id is not None:
            continue
        every.setdefault((urn.artefact_class, urn.agency, urn.id.upper()), set()).add(urn.version)
        if stable(urn.version):
            versions.setdefault((urn.artefact_class, urn.agency, urn.id.upper()), set()).add(urn.version)
    return Held(
        {identity: tuple(found) for identity, found in finals.items()},
        {identity: frozenset(found) for identity, found in versions.items()},
        {identity: frozenset(found) for identity, found in every.items()},
    )


type _Identity = tuple[str, str, str]


def _as_held(identity: _Identity) -> _Identity:
    """*identity* as FMR holds it: the id upper-cased."""
    kind, agency, id_ = identity
    return kind, agency, id_.upper()


def _runs(shaped: Iterable[tuple[MaintainableArtefact, _Shape]], registry: Held) -> dict[_Identity, _Run]:
    """Each artefact of *shaped* across its versions, by class, agency and id, with what *registry* holds of it."""
    finals: dict[_Identity, list[_Final]] = {}
    held: dict[_Identity, set[str]] = {}
    numbered: dict[_Identity, set[str]] = {}
    for artefact, shape in shaped:
        identity = (artefact.sdmx_class, artefact.agency_id, artefact.id)
        numbered.setdefault(identity, set()).add(artefact.version)
        semantic = _final_semantic(artefact)
        # FMR judges no major-0 version and judges none against one.
        if semantic is None or semantic.startswith("0."):
            held.setdefault(identity, set()).add(artefact.version)
        else:
            finals.setdefault(identity, []).append(_Final(artefact, semantic, shape))
    runs: dict[_Identity, _Run] = {}
    for identity, found in finals.items():
        clashing = {
            str(_urn(final.artefact)): final
            for final in found
            if final.artefact.version != final.version and final.version in numbered[identity]
        }
        run = sorted(
            (final for final in found if str(_urn(final.artefact)) not in clashing),
            key=lambda final: version_key(final.version),
        )
        sent = {final.version for final in run}
        runs[identity] = _Run(
            tuple(run),
            frozenset(held.get(identity, ())),
            clashing,
            tuple(final for final in registry.finals.get(_as_held(identity), ()) if final.version not in sent),
            registry.versions.get(_as_held(identity), frozenset()),
        )
    return runs


def _judged(shaped: Iterable[tuple[MaintainableArtefact, _Shape]], registry: Held) -> Iterator[Finding]:
    """The findings for each artefact whose final versions FMR refuses as they are.

    A version lower than the latest *registry* holds in its major is asked
    about as `fmr.lower-version`. The others are judged in one run with the
    held versions, as `fmr.version-increment`.
    """
    for identity, run in _runs(shaped, registry).items():
        known = {held.version: held for held in registry.finals.get(_as_held(identity), ())}
        above: list[_Final] = []
        resent: set[str] = set()
        for final in run.finals:
            latest = _latest_held(final.version, run.occupied)
            if _same(final, known.get(final.version)):
                resent.add(final.version)
                above.append(final)
            elif latest is not None and version_key(final.version) < version_key(latest):
                yield _lower_question(final, latest)
            else:
                above.append(final)
        if not above:
            continue
        placed = _placed(run, above, known, frozenset(resent))
        finding = _increment_run(placed, run.held)
        if finding is not None:
            yield finding


def _same(final: _Final, held: _Final | None) -> bool:
    """Whether the registry holds *final*'s version with its shape: *held* is what it holds at that version."""
    return held is not None and held.shape == final.shape


@frozen
class _Placed:
    """One artefact's run for `_increment_run`, among what the registry holds.

    Attributes:
        run: The versions the message sends and the registry's other
            versions, in version order.
        fixed: The versions of `run` that stay as they are: the registry's,
            and each one sent that the registry holds with the same shape.
        occupied: The stable versions the registry holds that a renumbered
            version lands above.
        pins: Each version sent, to the held version of its shape that a
            renumbering moves it to.
    """

    run: list[_Final]
    fixed: frozenset[str]
    occupied: frozenset[str]
    pins: Mapping[str, str] = field(factory=dict)

    def landed(self) -> dict[str, _Final]:
        """Each version a renumbering moves a version of `run` to, with the version moved."""
        moved = zip(self.run, _renumbered(self.run, self.fixed, self.occupied, self.pins), strict=True)
        return {new: final for final, new in moved if new != final.version}


def _placed(run: _Run, above: list[_Final], held: Mapping[str, _Final], resent: frozenset[str]) -> _Placed:
    """The run of *above*, the versions sent, among the versions the registry holds of the artefact.

    A held version above a version sent, with its shape, is that version as
    an earlier load of the message renumbered it. A renumbering that moves
    the version sent lands on it (`_Placed.pins`), and it is left out of the
    run. Every other held version stays in the run and is landed above.

    Args:
        run: The artefact's versions.
        above: The versions sent that FMR judges by their step.
        held: The versions the registry holds with their content, by version.
        resent: The versions of *above* the registry holds with the same
            shape, which stay as they are.
    """

    def with_pins(pins: Mapping[str, str]) -> _Placed:
        own = frozenset(pins.values())
        others = [final for final in run.registry if final.version not in own]
        merged = sorted([*others, *above], key=lambda final: version_key(final.version))
        fixed = frozenset(final.version for final in others) | resent
        return _Placed(merged, fixed, frozenset(run.occupied) - own, pins)

    pins: dict[str, str] = {}
    for final in above:
        floor = max([final.version, *pins.values()], key=version_key)
        later = [
            version
            for version, other in held.items()
            if version not in resent and other.shape == final.shape and version_key(version) > version_key(floor)
        ]
        if final.version not in resent and later:
            pins[final.version] = min(later, key=version_key)
    # A pin holds only where the renumbering moves its version. Without the others the run changes, so
    # it is placed once more with the pins that held, and with none when those do not all hold either.
    for _ in range(2):
        landed = with_pins(pins).landed()
        kept = {sent: to for sent, to in pins.items() if to in landed and landed[to].version == sent}
        if kept == pins:
            return with_pins(pins)
        pins = kept
    return with_pins({})


def _latest_held(version: str, occupied: Collection[str]) -> str | None:
    """The highest of the *occupied* versions in the major of *version*, or None when it holds none there."""
    major = _major(version)
    return max((held for held in occupied if _major(held) == major), key=version_key, default=None)


def _lower_question(final: _Final, latest: str) -> Question:
    """`fmr.lower-version` for *final*, lower than *latest*, the highest version the registry holds in its major."""
    urn = _urn(final.artefact)
    return Question(
        key=f"fmr.lower-version@{urn}",
        rule="fmr.lower-version",
        urn=str(urn),
        question=(
            f"{urn.agency}:{urn.id} {final.version} is lower than {latest}, the latest version FMR holds in the "
            "same major, and FMR refuses a stable version below it. What should happen to it?"
        ),
        options=(
            Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
            Option(id="keep", consequence="sent, and refused by FMR", edits=(), refuses=(str(urn),)),
        ),
        recommended=None,
    )


def stable_shapes(msg: StructureMessage) -> dict[str, _Final]:
    """Each artefact of *msg* FMR judges by its version's step, at a stable version, by its URN as text.

    The versions are the message's own, so a legacy ``X.Y`` and a major-0
    version, which FMR neither judges nor judges against, are left out.
    """
    shaped = (
        *_item_shaped(msg),
        *_concept_shaped(msg, {}, ()),
        *_structure_shaped(msg, {}, ()),
        *_flow_shaped(msg, {}, ()),
        *_agreement_shaped(msg, {}, ()),
    )
    return {
        str(_urn(artefact)): _Final(artefact, artefact.version, shape)
        for artefact, shape in shaped
        if stable(artefact.version)
    }


def short_after(before: _Final, after: _Final) -> str | None:
    """Why FMR refuses *after* sent to a registry that holds *before*, or None when it takes it.

    Args:
        before: The highest stable version the registry holds below *after*.
        after: The stable version sent.
    """
    step = _step(before, after)
    if step is None:
        return None
    did = _did(after.artefact, step, before.version)
    refused = _refused_for(after.artefact, step)
    return f"it {did}, which FMR holds, and FMR refuses a version that {refused} short of {step.expected}"


def _step(before: _Final, after: _Final) -> _Step | None:
    """The step *after* falls short of for what it does to *before*, or None when FMR takes it."""
    old, new = before.shape, after.shape
    removed = [fact for fact in old.facts if fact not in new.facts]
    changed = [fact for fact, value in old.facts.items() if fact in new.facts and new.facts[fact] != value]
    changed.extend(fact for fact, top in old.ceilings.items() if new.ceilings.get(fact, top) < top)
    if removed or changed:
        cause: Literal["removes", "changes"] = "changes" if changed else "removes"
        step = _Step("major", _major_after(before.version), cause, tuple(sorted([*removed, *changed])))
    else:
        added = sorted(fact for fact in new.facts if fact not in old.facts)
        moved = sorted(fact for fact, value in old.minor.items() if new.minor.get(fact, value) != value)
        if added:
            step = _Step("minor", _minor_after(before.version), "adds", tuple(added))
        elif moved:
            step = _Step("minor", _minor_after(before.version), "moves", tuple(moved))
        elif raised := sorted(fact for fact, top in old.ceilings.items() if new.ceilings.get(fact, top) > top):
            step = _Step("minor", _minor_after(before.version), "raises", tuple(raised))
        else:
            return None
    return None if version_key(after.version) >= version_key(step.expected) else step


def _did(artefact: MaintainableArtefact, step: _Step, before: str) -> str:
    """What a version does to the final version *before* it, as a question says it."""
    facts = _shown(list(step.facts))
    match step.cause:
        case "adds":
            return f"adds {facts} to the final {before} before it"
        case "moves":
            return f"moves the reference of {facts} to a new minor version since the final {before} before it"
        case "raises":
            return f"raises the maximum occurrences of {facts} of the final {before} before it"
        case "changes" if isinstance(artefact, ConceptScheme):
            return f"removes or changes {facts} of the final {before} before it"
        case _:
            verb = "removes" if _by_items(artefact) else "changes"
            return f"{verb} {facts} from the final {before} before it"


def _refused_for(artefact: MaintainableArtefact, step: _Step) -> str:
    """The kind of change FMR refuses short of *step*, as a question says it."""
    match step.cause:
        case "adds":
            return "adds items" if _by_items(artefact) else "adds components"
        case "moves":
            return "moves a reference to a new minor version"
        case "raises":
            return "raises a maximum number of occurrences"
        case "changes" if isinstance(artefact, ConceptScheme):
            return "removes a concept or changes its parent or representation"
        case _:
            if isinstance(artefact, DataStructure | MetadataStructure):
                return "changes its components incompatibly"
            if isinstance(artefact, Dataflow | Metadataflow | ProvisionAgreement | MetadataProvisionAgreement):
                return "moves a reference to a new major"
            return "removes items"


def _by_items(artefact: MaintainableArtefact) -> bool:
    return isinstance(artefact, Codelist | ConceptScheme | CategoryScheme | ValueList)


def scheme_findings(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str], registry: Held
) -> Iterator[Finding]:
    """`fmr.version-increment` for each concept scheme, judged on the versions the plan's other findings make.

    FMR 12.5.0 refuses a later final version of a concept scheme that, short
    of the next major, removes a concept or changes one's parent or core
    representation, and one that adds a concept short of the next minor. A
    reference to a codelist counts by its version: moved to a new major it
    changes the representation, and moved to a new minor it needs the next
    minor. FMR holds a bare String as no representation and does not compare
    ``isMultiLingual``. `plan` runs this once the codelist and value list
    questions are answered, as those answers move what a concept references.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        registry: The stable versions the registry holds.
    """
    yield from _judged(_concept_shaped(msg, versions, omitted), registry)


def _concept_shaped(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]
) -> Iterator[tuple[MaintainableArtefact, _Shape]]:
    for scheme in msg.concept_schemes:
        if str(_urn(scheme)) in omitted:
            continue
        facts = {
            concept.id: " ".join(
                (
                    str(concept.parent_id),
                    _represented(concept.core_representation, versions, 1),
                    _occurs(concept.core_representation, concept.min_occurs, concept.max_occurs),
                )
            )
            for concept in scheme.concepts
        }
        minor = {concept.id: _represented(concept.core_representation, versions, 2) for concept in scheme.concepts}
        yield scheme, _Shape(facts, minor)


def _represented(value: object, versions: Mapping[str, str], parts: int) -> str:
    """A representation as FMR holds and compares it: a bare String is none, whatever its multilinguality."""
    if isinstance(value, Facet):
        return "None" if _bare(value) else repr(attrs.evolve(value, is_multilingual=True))
    return _referenced(value, versions, parts)


def _occurs(representation: object, min_occurs: int, max_occurs: int | None) -> str:
    """The occurrences of a data attribute or a concept as FMR compares them.

    FMR compares whether the minimum is 0 and whether a bounded maximum is
    above 1. It reads an unbounded maximum as 1. The bounds are written on
    the representation, so a component or concept with none has the default
    bounds, 1 and 1.
    """
    if representation is None:
        return "required single"
    optional = "optional" if min_occurs == 0 else "required"
    return f"{optional} {'repeatable' if max_occurs is not None and max_occurs > 1 else 'single'}"


def structure_findings(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str], registry: Held
) -> Iterator[Finding]:
    """`fmr.version-increment` for each DSD and MSD, judged on the versions the plan's other findings make.

    FMR 12.5.0 refuses a later final version of a DSD that, short of the next
    major, adds, removes or reorders dimensions; adds a mandatory attribute or
    measure; removes an attribute or a measure; or changes a component's
    concept, its representation, or an attribute's usage or attachment. It
    takes one that adds an optional attribute or measure, or changes only
    names and annotations. A reference counts by its major: a codelist moved
    from 1.0.0 to 1.1.0 changes nothing, and one moved to 2.0.0, as the
    item-scheme answers can move it, changes the representation. An MSD
    needs the next major to remove an attribute or change its representation;
    any attribute it adds is taken. `bench/fmr/registry_rules.py` records each
    case.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        registry: The stable versions the registry holds.
    """
    yield from _judged(_structure_shaped(msg, versions, omitted), registry)


def _structure_shaped(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]
) -> Iterator[tuple[MaintainableArtefact, _Shape]]:
    for dsd in msg.data_structures:
        if str(_urn(dsd)) not in omitted:
            yield dsd, _Shape(_dsd_shape(dsd, versions, 1), _dsd_shape(dsd, versions, 2))
    for msd in msg.metadata_structures:
        if str(_urn(msd)) not in omitted:
            ceilings = {
                f"attribute {path}": attribute.max_occurs
                for path, attribute in _nested(msd.attributes, "")
                if attribute.max_occurs is not None
            }
            yield (
                msd,
                _Shape(
                    dict(_msd_facts(msd.attributes, versions, 1)),
                    dict(_msd_facts(msd.attributes, versions, 2)),
                    ceilings,
                ),
            )


def flow_findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    registry: Held,
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Finding]:
    """`fmr.version-increment` for each dataflow and metadataflow, judged on the planned major of its structure.

    FMR 12.5.0 refuses a later final dataflow or metadataflow whose structure
    reference moves to a new major short of the flow's own next major, and
    takes one whose reference moves a minor, or that changes only its name or
    annotations. `bench/fmr/registry_rules.py` records each case.
    `plan` runs this once the DSD and MSD questions are answered, as those
    answers can move a structure to its next major.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        registry: The stable versions the registry holds.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out. A question's
            `Question.depends_on` lists those of each structure a version of
            the flow references.
    """
    kept = list(_flow_shaped(msg, versions, omitted))
    targets = [
        *((flow, flow.structure) for flow in msg.dataflows),
        *((flow, flow.structure) for flow in msg.metadataflows),
    ]
    yield from _depending(_judged(kept, registry), targets, movers or {})


def agreement_findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    registry: Held,
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Finding]:
    """`fmr.version-increment` for each provision agreement, judged on the planned version of what it references.

    FMR 12.5.0 holds a provision agreement to the dataflow rule of
    `flow_findings` on its dataflow, and a metadata provision
    agreement on its metadataflow. `plan` runs this once the flow
    questions are answered, as those answers can move a flow to its next
    major.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        registry: The stable versions the registry holds.
        movers: As `flow_findings` takes them; a question depends on those
            of each flow a version of the agreement references.
    """
    kept = list(_agreement_shaped(msg, versions, omitted))
    targets = [
        *((agreement, agreement.dataflow) for agreement in msg.provision_agreements),
        *((agreement, agreement.metadataflow) for agreement in msg.metadata_provision_agreements),
    ]
    yield from _depending(_judged(kept, registry), targets, movers or {})


def _reference_shape(what: str, reference: object, versions: Mapping[str, str]) -> _Shape:
    """The shape of an artefact FMR judges by the one reference *what* names."""
    return _Shape({f"{what}'s major": _referenced(reference, versions, 1)}, {what: _referenced(reference, versions, 2)})


def _flow_shaped(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]
) -> Iterator[tuple[MaintainableArtefact, _Shape]]:
    for flow in msg.dataflows:
        if str(_urn(flow)) not in omitted:
            yield flow, _reference_shape("its data structure", flow.structure, versions)
    for metadataflow in msg.metadataflows:
        if str(_urn(metadataflow)) not in omitted:
            yield metadataflow, _reference_shape("its metadata structure", metadataflow.structure, versions)


def _agreement_shaped(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]
) -> Iterator[tuple[MaintainableArtefact, _Shape]]:
    for agreement in msg.provision_agreements:
        if str(_urn(agreement)) not in omitted:
            yield agreement, _reference_shape("its dataflow", agreement.dataflow, versions)
    for metadata_agreement in msg.metadata_provision_agreements:
        if str(_urn(metadata_agreement)) not in omitted:
            yield metadata_agreement, _reference_shape("its metadataflow", metadata_agreement.metadataflow, versions)


def _depending(
    found: Iterable[Finding],
    targets: Iterable[tuple[MaintainableArtefact, object]],
    movers: Mapping[str, Collection[str]],
) -> Iterator[Finding]:
    """*found*, each question listing the *movers* of what a version of its artefact references.

    Args:
        found: The findings of one judge.
        targets: Each artefact of the judged kind, with the reference it is
            judged on.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out.
    """
    referenced: dict[tuple[str, str, str], list[str]] = {}
    for artefact, target in targets:
        if isinstance(target, Ref):
            urn = _urn(artefact)
            owner = str(SdmxUrn.parse(str(target.urn)).owner())
            referenced.setdefault((urn.artefact_class, urn.agency, urn.id), []).append(owner)
    for finding in found:
        if isinstance(finding, Question):
            urn = SdmxUrn.parse(finding.urn)
            owners = referenced.get((urn.artefact_class, urn.agency, urn.id), [])
            keys = dict.fromkeys(key for owner in owners for key in movers.get(owner, ()))
            yield attrs.evolve(finding, depends_on=tuple(keys))
        else:
            yield finding


def _major(version: str) -> str:
    return version.split("-", 1)[0].split(".", 1)[0]


def _referenced(value: object, versions: Mapping[str, str], parts: int) -> str:
    """A concept or representation as FMR compares it: a reference at its planned version, else the value.

    Args:
        value: A reference, or anything else, compared as it is.
        versions: Each moved artefact's URN, as text, to its planned version.
        parts: How much of the version counts: 1 for its major, 2 for its
            major and minor.
    """
    if not isinstance(value, Ref):
        return repr(value)
    urn = SdmxUrn.parse(str(value.urn))
    owner = str(urn.owner())
    item = f".{urn.item_id}" if urn.item_id else ""
    version = ".".join(versions.get(owner, urn.version).split("-", 1)[0].split(".")[:parts])
    # FMR holds a maintainable id upper-cased, so a reference sent matches the one it serves.
    return f"{urn.artefact_class}={urn.agency}:{urn.id.upper()}({version}){item}"


def _dsd_shape(dsd: DataStructure, versions: Mapping[str, str], parts: int) -> dict[str, str]:
    dimensions = [*dsd.dimensions, *([dsd.time_dimension] if dsd.time_dimension is not None else [])]
    shape = {"dimensions": ", ".join(dimension.id for dimension in dimensions)}
    for dimension in dimensions:
        own = dimension.local_representation if isinstance(dimension, Dimension) else dimension.representation
        shape[f"dimension {dimension.id}"] = (
            f"{_referenced(dimension.concept, versions, parts)} {_represented(own, versions, parts)}"
        )
    for attribute in dsd.attributes:
        shape[f"attribute {attribute.id}"] = " ".join(
            (
                _referenced(attribute.concept, versions, parts),
                _represented(attribute.local_representation, versions, parts),
                _occurs(attribute.local_representation, attribute.min_occurs, attribute.max_occurs),
                attribute.usage.value,
                str(attribute.attachment),
                ",".join(sorted(attribute.related_dimensions or ())),
                str(attribute.related_group),
            )
        )
    for measure in dsd.measures:
        concept = _referenced(measure.concept, versions, parts)
        shape[f"measure {measure.id}"] = f"{concept} {_represented(measure.local_representation, versions, parts)}"
    for kind, components in (("attributes", dsd.attributes), ("measures", dsd.measures)):
        mandatory = sorted(c.id for c in components if c.usage is AttributeUsage.MANDATORY)
        shape[f"mandatory {kind}"] = ", ".join(mandatory)
    return shape


def _msd_facts(
    attributes: Iterable[MetadataAttribute], versions: Mapping[str, str], parts: int
) -> Iterator[tuple[str, str]]:
    """Each metadata attribute's path, depth first, and what FMR compares of it but a bounded maximum.

    FMR compares its concept, its representation, whether it is
    presentational, and whether its maximum is unbounded. It does not compare
    the minimum.
    """
    for path, attribute in _nested(attributes, ""):
        yield (
            f"attribute {path}",
            " ".join(
                (
                    _referenced(attribute.concept, versions, parts),
                    _represented(attribute.local_representation, versions, parts),
                    "presentational" if attribute.is_presentational else "reported",
                    "unbounded" if attribute.max_occurs is None else "bounded",
                )
            ),
        )


def _nested(attributes: Iterable[MetadataAttribute], prefix: str) -> Iterator[tuple[str, MetadataAttribute]]:
    """Each metadata attribute with its dotted path, depth first."""
    for attribute in attributes:
        path = f"{prefix}{attribute.id}"
        yield path, attribute
        yield from _nested(attribute.children, f"{path}.")


def _major_after(version: str) -> str:
    """The next major after the semantic *version*, such as ``2.0.0`` after ``1.4.2``."""
    return f"{int(version.split('.', 1)[0]) + 1}.0.0"


def _minor_after(version: str) -> str:
    """The next minor after the semantic *version*, such as ``1.5.0`` after ``1.4.2``."""
    major, minor, _ = _parts(version)
    return f"{major}.{minor + 1}.0"


def _parts(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in version.split("."))
    return major, minor, patch


def _renumbered(
    run: list[_Final],
    fixed: Collection[str] = (),
    occupied: Collection[str] = (),
    pins: Mapping[str, str] | None = None,
) -> list[str]:
    """Each version of *run* once every version short of its step moves to it.

    A moved version takes the next major, or the next minor, after the one
    before it, as renumbered; every other version keeps its step from the one
    before it, so ``1.5``, ``1.6`` (removes), ``1.7`` become ``1.5.0``,
    ``2.0.0``, ``2.1.0``. Versions before the first such change keep their
    numbers, and so does each of the *fixed* versions, which the registry
    holds. A version moved to a major lands above every major of the
    *occupied* versions, and one moved to a minor above the latest of them
    in its major. A moved version with a pin in *pins* takes the pin: the
    held version an earlier load gave its content.
    """
    versions = [run[0].version]
    for before, after in pairwise(run):
        moved = after.version if after.version in fixed else _renumbered_after(versions[-1], before, after, occupied)
        versions.append(moved if moved == after.version else (pins or {}).get(after.version, moved))
    return versions


def _renumbered_after(last: str, before: _Final, after: _Final, occupied: Collection[str]) -> str:
    """The version *after* takes once *before* is numbered *last*."""
    previous = _parts(last)
    step = _step(before, after)
    if step is not None and step.tier == "major":
        ceiling = max((int(_major(version)) for version in occupied), default=0)
        return f"{max(previous[0], ceiling) + 1}.0.0"
    if step is not None:
        latest = _latest_held(last, occupied)
        return _minor_after(last if latest is None else max(last, latest, key=version_key))
    old, new = _parts(before.version), _parts(after.version)
    if new[0] != old[0]:
        return f"{previous[0] + new[0] - old[0]}.{new[1]}.{new[2]}"
    if new[1] != old[1]:
        return f"{previous[0]}.{previous[1] + new[1] - old[1]}.{new[2]}"
    return f"{previous[0]}.{previous[1]}.{previous[2] + new[2] - old[2]}"


def _refused_as_sent(run: list[_Final], fixed: Collection[str] = ()) -> list[_Final]:
    """The versions of *run* FMR refuses when sent as they are.

    FMR judges each version against the accepted final version numbered just
    before it, so one sent after a refused version is judged against the
    version before that.
    """
    accepted: list[_Final] = [run[0]]
    refused: list[_Final] = []
    for final in run[1:]:
        if final.version not in fixed and _step(accepted[-1], final) is not None:
            refused.append(final)
        else:
            accepted.append(final)
    return refused


def _shown(values: list[str]) -> str:
    return ", ".join(values[:3]) + (f" and {len(values) - 3} more" if len(values) > 3 else "")


def _increment_run(placed: _Placed, held: Collection[str]) -> Finding | None:
    """The `fmr.version-increment` finding for *placed*, one artefact's final versions in order, or None.

    Args:
        placed: The final versions, the message's and those the registry holds.
        held: The versions the message holds as non-final.
    """
    run, fixed = placed.run, placed.fixed
    short = [
        (before, after, step)
        for before, after in pairwise(run)
        if after.version not in fixed and (step := _step(before, after)) is not None
    ]
    if not short:
        return None
    first_before, first, step = short[0]
    urn = _urn(first.artefact)
    name = f"{urn.agency}:{urn.id}"
    did = _did(first.artefact, step, first_before.artefact.version)
    renumbered = _renumbered(run, fixed, placed.occupied, placed.pins)
    moved = [(final, new) for final, new in zip(run, renumbered, strict=True) if new != final.version]
    clashes = sorted(new for _, new in moved if new in held)
    if clashes:
        return Blocked(
            rule="fmr.version-increment",
            urn=str(urn),
            reason=(
                f"{name} {first.artefact.version} {did}, and renumbering its final versions for FMR makes "
                f"{', '.join(clashes)}, which the message holds as a non-final version; "
                "renumber the versions with sl.rewrite"
            ),
        )
    others = len(short) - 1
    # "does too" only when every later version makes the first one's kind of change.
    same = {_refused_for(after.artefact, later) for _, after, later in short} == {_refused_for(first.artefact, step)}
    also = ""
    if others == 1:
        also = ", and 1 later version does too" if same else ", and 1 later version falls short of its step too"
    elif others > 1:
        does = "do too" if same else "fall short of their steps too"
        also = f", and {others} later versions {does}"
    last_before, _, _ = short[-1]
    earlier = run[: run.index(last_before) + 1]
    refused = _refused_as_sent(run, fixed)
    return Question(
        key=f"fmr.version-increment@{urn}",
        rule="fmr.version-increment",
        urn=str(urn),
        question=(
            f"{name} {first.artefact.version} {did}{also}, and FMR refuses a version that "
            f"{_refused_for(first.artefact, step)} short of the next {step.tier}. What should its versions be?"
        ),
        options=(
            Option(
                id="renumber",
                consequence=(
                    "moves "
                    + ", ".join(f"{final.artefact.version} to {new}" for final, new in moved)
                    + "; references follow"
                ),
                edits=tuple(
                    Move(old=old, new=attrs.evolve(old, version=new))
                    for old, new in ((_urn(final.artefact), new) for final, new in moved)
                ),
            ),
            # Leaving out the earlier versions settles nothing when the registry holds one of them.
            *(
                ()
                if fixed
                else (
                    Option(
                        id="omit-earlier",
                        consequence=(
                            f"{_shown([final.artefact.version for final in earlier])} left out, "
                            "with what references them"
                        ),
                        edits=tuple(Omit(urn=_urn(final.artefact), referrers=True) for final in earlier),
                    ),
                )
            ),
            Option(
                id="keep",
                consequence=(
                    f"sent as they are, and FMR refuses {_shown([final.artefact.version for final in refused])}"
                ),
                edits=(),
                refuses=tuple(str(_urn(final.artefact)) for final in refused),
            ),
        ),
        recommended="renumber",
    )


def fmr_bumps(
    msg: StructureMessage, questions: Iterable[Question], versions: Mapping[str, str], registry: Held
) -> list[Question]:
    """*questions*, each ``version.semantic-clash`` ``bump`` moved to a version FMR takes.

    ``bump`` moves a legacy ``X.Y`` to the next minor version nothing holds,
    which numbers its content after every version below that. FMR judges it
    there against the final version before it, and the final version after
    it against it. When FMR would refuse either, the bump moves to the next
    major version the artefact has none at, where FMR takes any content, and
    its consequence says so. It moves there too from a version the registry
    holds, or one below the latest the registry holds in its major. A bump
    to a draft is left: FMR judges final versions only.

    Args:
        msg: The message the plan reads.
        questions: The plan's questions so far.
        versions: Each moved artefact's URN, as text, to its planned version.
        registry: The stable versions the registry holds.
    """
    shaped = [
        *_item_shaped(msg),
        *_concept_shaped(msg, versions, ()),
        *_structure_shaped(msg, versions, ()),
        *_flow_shaped(msg, versions, ()),
        *_agreement_shaped(msg, versions, ()),
    ]
    runs = _runs(shaped, registry)
    taken: dict[_Identity, int] = {}
    return [_fmr_bump(question, runs, taken) for question in questions]


def _fmr_bump(question: Question, runs: Mapping[_Identity, _Run], taken: dict[_Identity, int]) -> Question:
    """*question* with its ``bump`` at a version FMR takes; *taken* holds the last major given per artefact."""
    if question.rule != "version.semantic-clash":
        return question
    bump = next((option for option in question.options if option.id == "bump"), None)
    move = next((edit for edit in bump.edits if isinstance(edit, Move)), None) if bump is not None else None
    urn = SdmxUrn.parse(question.urn)
    identity = (urn.artefact_class, urn.agency, urn.id)
    run = runs.get(identity)
    legacy = run.clashing.get(question.urn) if run is not None else None
    if bump is None or move is None or run is None or legacy is None or "-" in move.new.version:
        return question
    placed = attrs.evolve(legacy, version=move.new.version)
    ordered = sorted([*run.finals, *run.registry, placed], key=lambda final: version_key(final.version))
    at = ordered.index(placed)
    own = _step(ordered[at - 1], placed) if at > 0 else None
    following = ordered[at + 1] if at + 1 < len(ordered) else None
    sent = {final.version for final in run.finals}
    after = _step(placed, following) if following is not None and following.version in sent else None
    latest = _latest_held(placed.version, run.occupied)
    if _same(placed, next((held for held in run.registry if held.version == placed.version), None)):
        # The registry holds the bumped version with this shape: an earlier load of the message put it there.
        return question
    if latest is not None and version_key(placed.version) <= version_key(latest):
        why = f"FMR holds {latest}, and refuses a stable version of that major that is not above it"
    elif own is not None:
        why = f"FMR refuses it at {placed.version}, where it {_did(placed.artefact, own, ordered[at - 1].version)}"
    elif after is not None:
        why = (
            f"at {placed.version} FMR refuses {ordered[at + 1].version}, which "
            f"{_did(ordered[at + 1].artefact, after, placed.version)}"
        )
    else:
        return question
    numbered = [
        *(final.version for final in run.finals),
        *run.held,
        *run.occupied,
        *_renumbered(list(run.finals)),
    ]
    major = max([*(int(_major(version)) for version in numbered), taken.get(identity, 0)]) + 1
    taken[identity] = major
    moved = Option(
        id="bump",
        consequence=(f"moves to {major}.0.0, the next major version nothing holds, since {why}; references follow"),
        edits=tuple(
            Move(old=move.old, new=attrs.evolve(move.new, version=f"{major}.0.0")) if edit is move else edit
            for edit in bump.edits
        ),
    )
    options = tuple(moved if option is bump else option for option in question.options)
    return attrs.evolve(question, options=options)


def _related_dimensions(msg: StructureMessage) -> Iterator[Finding]:
    for dsd in msg.data_structures:
        order = {dimension.id: position for position, dimension in enumerate(dsd.dimensions)}
        for attribute in dsd.attributes:
            related = attribute.related_dimensions
            if not related:
                continue
            served = sorted(related, key=lambda d: order.get(d, len(order)))
            if served != list(related):
                yield Change(
                    rule="fmr.related-dimensions",
                    urn=str(_urn(dsd)),
                    path=f"attributes[{attribute.id}].related_dimensions",
                    before=", ".join(related),
                    after=", ".join(served),
                    reason="FMR serves an attribute's related dimensions in the DSD's order",
                    edits=(),
                )


def _related_measures(msg: StructureMessage) -> Iterator[Finding]:
    for dsd in msg.data_structures:
        measures = dsd.measures.ids()
        for attribute in dsd.attributes:
            if attribute.attachment is AttachmentLevel.OBSERVATION and attribute.related_measures is None and measures:
                yield Change(
                    rule="fmr.related-measures",
                    urn=str(_urn(dsd)),
                    path=f"attributes[{attribute.id}].related_measures",
                    before=None,
                    after=", ".join(measures),
                    reason=(
                        "FMR serves an observation attribute with no measure relationship as related to every measure"
                    ),
                    edits=(),
                )


def _text_formats(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.monolingual` and `fmr.bare-text-format`, for each text format FMR serves changed."""
    for dsd in msg.data_structures:
        for dimension in dsd.dimensions:
            if isinstance(dimension.local_representation, Facet) and _bare(dimension.local_representation):
                yield _bare_change(_urn(dsd), f"dimensions[{dimension.id}].local_representation")
    for urn, path, representation in _representations(msg):
        if not isinstance(representation, Facet):
            continue
        if _bare(representation):
            yield _bare_change(urn, path)
        elif not representation.is_multilingual:
            yield Change(
                rule="fmr.monolingual",
                urn=str(urn),
                path=f"{path}.is_multilingual",
                before="False",
                after="True",
                reason="FMR drops a TextFormat's isMultiLingual='false', and 3.0 reads one with none as multilingual",
                edits=(),
            )


def _bare_change(urn: SdmxUrn[object], path: str) -> Change:
    return Change(
        rule="fmr.bare-text-format",
        urn=str(urn),
        path=path,
        before="Facet",
        after=None,
        reason="FMR drops a bare String TextFormat, multilingual or not, and serves no representation",
        edits=(),
    )


def _representations(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], str, object]]:
    """Each representation whose TextFormat can say isMultiLingual, with its artefact and path.

    A dimension's and a time dimension's cannot, and FMR serves those as sent.
    """
    for dsd in msg.data_structures:
        urn = _urn(dsd)
        for attribute in dsd.attributes:
            yield urn, f"attributes[{attribute.id}].local_representation", attribute.local_representation
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}].local_representation", measure.local_representation
    for msd in msg.metadata_structures:
        urn = _urn(msd)
        for path, attribute in _metadata_attributes(msd.attributes):
            yield urn, f"{path}.local_representation", attribute.local_representation
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}].core_representation", concept.core_representation


def _min_occurs(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.min-occurs`, for each metadata attribute FMR serves with a minimum of 1 for 0."""
    for msd in msg.metadata_structures:
        for path, attribute in _metadata_attributes(msd.attributes):
            representation = attribute.local_representation
            served_bare = representation is None or (isinstance(representation, Facet) and _bare(representation))
            if served_bare and attribute.min_occurs == 0 and attribute.max_occurs is None:
                yield Change(
                    rule="fmr.min-occurs",
                    urn=str(_urn(msd)),
                    path=f"{path}.min_occurs",
                    before="0",
                    after="1",
                    reason="FMR serves a metadata attribute with no representation at 0..unbounded as 1..unbounded",
                    edits=(),
                )


def _unbounded_occurs(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.unbounded-occurs`, for each component and concept whose unbounded maximum FMR serves as 1.

    The bounds are written on the representation, so one with none carries no
    bounds to lose.
    """
    for urn, path, representation, max_occurs in _bounded(msg):
        if max_occurs is None and representation is not None:
            yield Change(
                rule="fmr.unbounded-occurs",
                urn=str(urn),
                path=f"{path}.max_occurs",
                before=None,
                after="1",
                reason=(
                    "FMR serves a component's or a concept's maxOccurs='unbounded' as absent, which reads as 1: "
                    "the component stops being repeatable"
                ),
                edits=(),
            )


def _bounded(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], str, object, int | None]]:
    """Each DSD attribute, measure and concept, with its artefact, path, representation and maximum."""
    for dsd in msg.data_structures:
        urn = _urn(dsd)
        for attribute in dsd.attributes:
            yield urn, f"attributes[{attribute.id}]", attribute.local_representation, attribute.max_occurs
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}]", measure.local_representation, measure.max_occurs
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}]", concept.core_representation, concept.max_occurs


def _bare(facet: Facet) -> bool:
    """Whether *facet* writes as a TextFormat with nothing but isMultiLingual: a String with no facets."""
    return facet.type in {None, DataType.String} and attrs.evolve(facet, type=None) == Facet(
        is_multilingual=facet.is_multilingual
    )


def _metadata_attributes(
    attributes: Iterable[MetadataAttribute], path: str = "attributes"
) -> Iterator[tuple[str, MetadataAttribute]]:
    """Each metadata attribute and, depth first, its children, with its path as `sl.diff` writes it.

    A child's path runs through its parents: ``attributes[VAR].children[VAR_NOTES]``.
    """
    for attribute in attributes:
        where = f"{path}[{attribute.id}]"
        yield where, attribute
        yield from _metadata_attributes(attribute.children, f"{where}.children")


def _id_case(msg: StructureMessage) -> Iterator[Finding]:
    by_folded: dict[tuple[str, str, str, str], list[SdmxUrn[object]]] = {}
    for artefact in msg.all_artefacts():
        urn = _urn(artefact)
        by_folded.setdefault((urn.artefact_class, urn.agency, urn.id.upper(), urn.version), []).append(urn)
    for (_cls, _agency, upper, _version), urns in by_folded.items():
        if len(urns) > 1:
            shown = " and ".join(f"{urn.agency}:{urn.id}({urn.version})" for urn in urns)
            yield Blocked(
                rule="fmr.id-case-clash",
                urn=str(urns[0]),
                reason=(
                    f"FMR upper-cases ids, so {shown} are one artefact there, {upper}: at a legacy version the "
                    "second submission replaces the first, and at a final semantic one FMR refuses it; give one "
                    "of them another id with sl.rewrite"
                ),
            )
            continue
        (urn,) = urns
        if urn.id == upper:
            continue
        renamed = SdmxUrn[object](urn.package, urn.artefact_class, urn.agency, upper, urn.version)
        yield Question(
            key=f"fmr.id-case@{urn}",
            rule="fmr.id-case",
            urn=str(urn),
            question=(
                f"FMR stores {urn.agency}:{urn.id} as {upper}, and SDMX ids are case-sensitive, so a reference to "
                f"{urn.id} stops resolving. Rename it to {upper}?"
            ),
            options=(
                Option(
                    id="rename",
                    consequence=f"renamed to {upper}; references follow",
                    edits=(Move(old=urn, new=renamed),),
                ),
                Option(
                    id="accept",
                    consequence=(
                        f"sent as {urn.id}; FMR stores it as {upper}, and references to {urn.id} stop resolving"
                    ),
                    edits=(),
                    held_id=upper,
                ),
            ),
            recommended="rename",
        )
