"""What a migration plan holds: its target, its findings and the edits they imply.

A finding is one of three kinds. A `Change` is made with no input, a
`Question` needs a person to pick one of its `Option`s, and a `Blocked` item
cannot be migrated. A `Change` and each `Option` carry the `Edit`s that
`Plan.apply` makes: move an artefact to a new URN, set one of its fields,
rebuild it with a rule's transform, add one, or leave it out.
"""

from collections.abc import Callable, Iterable, Mapping
from typing import Literal, Self

import attrs
from attrs import field, frozen

from sdmxlib.formats.sdmx_ml._common import StatedDefault
from sdmxlib.model._items import resolve_item
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.diff import parse_path
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.validation import Deviation

#: The SDMX versions a migration can target: the 3.x ones, read as
#: `formats.gaps.TARGETS` spells them.
_VERSIONS = frozenset({"3.0", "3.1", "json"})

#: The FMR releases `Target.fmr` can name: the ones whose registry rules
#: `bench/fmr/registry_rules.py` recorded.
FMR_RELEASES: tuple[str, ...] = ("12.5.0",)


@frozen
class Move:
    """Give the artefact at `old` the URN `new`; every reference follows (`sl.rewrite`)."""

    old: SdmxUrn[object]
    new: SdmxUrn[object]


@frozen
class SetField:
    """Set the field `name` of the artefact at `urn` to `value`."""

    urn: SdmxUrn[object]
    name: str
    value: str | bool | tuple[str, ...] | None


@frozen
class Omit:
    """Leave the artefact at `urn` out of the result.

    Attributes:
        urn: The artefact left out.
        by: The same artefact at another version, which references to `urn`
            name instead, following any move of its own; None leaves them
            naming `urn`.
    """

    urn: SdmxUrn[object]
    by: SdmxUrn[object] | None = None

    def __attrs_post_init__(self) -> None:
        by = self.by
        if by is not None and (by.artefact_class, by.agency, by.id) != (
            self.urn.artefact_class,
            self.urn.agency,
            self.urn.id,
        ):
            msg = f"Omit(by={by}): it must be {self.urn} at another version"
            raise ValueError(msg)


@frozen
class Transform:
    """Rebuild the artefact at `urn` with the transform a rule registers under `name`.

    For an edit no field-level change expresses, such as taking a construct
    out of an artefact's SDMX-ML 3.0 form (`migration._fmr_refusals`).
    """

    urn: SdmxUrn[object]
    name: str


@frozen
class Add:
    """Put `artefact` in the result, replacing one with its URN if the message holds it.

    Attributes:
        artefact: The artefact to add.
        versioned_as: The artefact this one is derived from, whose version it
            has, such as the DSD a `HierarchyAssociation` binds. When a move
            changes that one's version, this one's changes with it, so a
            draft DSD's association is a draft too. None to keep its version.
    """

    artefact: MaintainableArtefact = field(eq=False)
    versioned_as: SdmxUrn[object] | None = None

    @property
    def urn(self) -> SdmxUrn[object]:
        """The added artefact's URN."""
        return SdmxUrn.parse(str(self.artefact.urn))


type Edit = Move | SetField | Omit | Transform | Add


@frozen
class Change:
    """One change the plan makes with no input.

    Attributes:
        rule: The rule that found it, such as ``"version.semantic"``.
        urn: The artefact it changes, as text.
        path: The field it changes, such as ``"version"``, relative to the
            artefact; an item named as `sl.diff(..., ids=True)` names it,
            such as ``"attributes[A1].local_representation"``.
        before: The field's value now, as text.
        after: The field's value after the change, as text.
        reason: Why the change is needed, naming the rule of the target format.
        edits: What `Plan.apply` does to make it.
    """

    rule: str
    urn: str
    path: str
    before: str | None
    after: str | None
    reason: str
    edits: tuple[Edit, ...] = field(converter=tuple)


@frozen
class Option:
    """One answer to a `Question`.

    The last three attributes state what the target registry is expected to
    do when the option is chosen, which `Applied.expected` reports.

    Attributes:
        id: The answer's id, such as ``"draft"``: what a caller passes.
        consequence: What choosing it does.
        edits: What `Plan.apply` does when it is chosen.
        refuses: The source artefacts the target refuses, as URN text.
        held_id: The id the target holds the question's artefact under,
            when it is not the id sent; None otherwise.
        read_back: What the target changes in the question's artefact, seen
            on reading it back, each as a `Change` with no edits.
    """

    id: str
    consequence: str
    edits: tuple[Edit, ...] = field(converter=tuple)
    refuses: tuple[str, ...] = field(default=(), converter=tuple)
    held_id: str | None = None
    read_back: tuple[Change, ...] = field(default=(), converter=tuple)


@frozen
class Question:
    """One decision the plan needs from a person.

    Attributes:
        key: ``"<rule>@<urn>"``, stable across runs, so an answer recorded
            once applies to the next plan of the same message.
        rule: The rule that asks it, such as ``"version.non-final"``; a
            policy answers every question of one rule.
        urn: The artefact it is about, as text.
        question: The question, in a sentence.
        options: The answers it takes.
        recommended: The id of the option to pick when in doubt, or None
            when the plan has no basis to recommend one.
        answer: The option id the plan's policy gave, or None while open.
        differences: Where the two artefacts a question weighs disagree, as
            `sl.diff` paths with ``ids=True``, so whoever answers sees what
            each option keeps; empty for a question about one artefact, and
            for two that agree.
        depends_on: The keys of the questions the plan judged this one on:
            each has an option that moves or leaves out an artefact this one
            asks about. Empty for a question judged on the message alone.
            An answer to one of them can settle this one; `Plan.settled`
            says which are settled by a set of answers.
    """

    key: str
    rule: str
    urn: str
    question: str
    options: tuple[Option, ...] = field(converter=tuple)
    recommended: str | None = None
    answer: str | None = None
    depends_on: tuple[str, ...] = field(default=(), converter=tuple)
    differences: Mapping[str, str] = field(factory=dict, converter=dict)

    def option(self, option_id: str) -> Option:
        """The option with this id.

        Raises:
            ValueError: If the question has no such option, naming the ones it has.
        """
        for option in self.options:
            if option.id == option_id:
                return option
        msg = f"{self.key}: no option {option_id!r}; it takes {[o.id for o in self.options]}"
        raise ValueError(msg)


@frozen
class Blocked:
    """One artefact the plan cannot migrate.

    Attributes:
        rule: The rule that found it.
        urn: The artefact, as text.
        reason: Why it cannot move, and what would let it.
        holds: The source artefacts it holds back beside *urn*, as URN
            text, such as each artefact an agency with no name maintains.
    """

    rule: str
    urn: str
    reason: str
    holds: tuple[str, ...] = field(default=(), converter=tuple)


type Finding = Change | Question | Blocked

type FateKind = Literal["migrated", "omitted", "added"]


@frozen
class Fate:
    """What `Plan.apply` did with one artefact.

    Attributes:
        urn: The artefact as the source message held it, or, for one
            sdmxlib added, as added, as text.
        kind: ``"migrated"`` (in the result, perhaps under a new URN),
            ``"omitted"`` (left out) or ``"added"`` (in the result, and not in
            the source).
        new_urn: Its URN in the result, every move composed; the same as
            *urn* when it did not move. None when omitted.
        rule: For one omitted or added, the rule that left it out or added
            it; None for one migrated.
        reason: For one omitted, why: the `Change`'s reason, or the chosen
            `Option`'s consequence; for one added, the same from the finding
            that added it. None for one migrated.
        changes: The key of each `Change` behind it, as ``rule@urn``.
        answers: Each `Question` behind it that was answered, by key, with
            the option chosen.
    """

    urn: str
    kind: FateKind
    new_urn: str | None
    rule: str | None = None
    reason: str | None = None
    changes: tuple[str, ...] = field(default=(), converter=tuple)
    answers: Mapping[str, str] = field(factory=dict, converter=dict)


type Verdict = Literal["accepted", "refused", "held"]


@frozen
class Expected:
    """What the target registry is expected to do with one artefact of the migrated message.

    Attributes:
        urn: The artefact's URN in the migrated message, as text.
        verdict: ``"accepted"``; ``"refused"``; or ``"held"``, accepted under
            another URN.
        rule: For one refused or held, the rule that predicts it; None for
            one refused because it follows another.
        reason: For one refused or held, why.
        held: For one held, the URN the target holds it under.
        follows: For one refused because it references an artefact the
            target refuses, that artefact's URN, as `SubmissionResult.follows`
            names it.
        read_back: For one accepted or held, what the target changes in it,
            seen on reading it back: each `Change` with its rule and `path`.
            `covers` says whether a difference `sl.diff` reports is one of them.
    """

    urn: str
    verdict: Verdict
    rule: str | None = None
    reason: str | None = None
    held: str | None = None
    follows: str | None = None
    read_back: tuple[Change, ...] = field(default=(), converter=tuple)

    def covers(self, path: str) -> bool:
        """Whether a `read_back` change predicts the difference at *path*.

        A change covers the field its path names and everything inside it:
        ``attributes[A1].local_representation`` covers
        ``DataStructure.attributes[A1].local_representation (type)`` and
        ``DataStructure.attributes[A1].local_representation.is_multilingual``, and
        not ``DataStructure.attributes[A2].local_representation``.

        Args:
            path: One path of `sl.diff(sent, read_back, ids=True)`, for this
                artefact as sent and as the target serves it.

        Raises:
            ValueError: If *path* is `sl.diff`'s normalised form, which names
                no item, so no change can be matched to it.

        Example:
            held = sl.diff(sent, served, ids=True)
            unexpected = [path for path in held if not expected.covers(path)]
        """
        _, where, _ = parse_path(path)
        if "[]" in where:
            msg = f"{path!r} names no item; pass a path of sl.diff(..., ids=True)"
            raise ValueError(msg)
        return any(_within(where, change.path) for change in self.read_back)


def _within(where: str, field_path: str) -> bool:
    """Whether *where* is the field *field_path* names, or inside it."""
    return not field_path or where == field_path or where.startswith((f"{field_path}.", f"{field_path}["))


@frozen
class Applied:
    """The result of `Plan.apply`: the migrated message, and the fate of every artefact.

    Attributes:
        message: The migrated message.
        fates: A `Fate` for each artefact of the source message, in its
            order, then for each one sdmxlib added, by `Fate.urn`.
        expected: What the target registry is expected to do with each
            artefact of `message`, by its URN there.
    """

    message: StructureMessage
    fates: Mapping[str, Fate] = field(converter=dict)
    expected: Mapping[str, Expected] = field(converter=dict)
    #: Each artefact of `message`, by its URN as text, for `moved`.
    _held: dict[str, object] = field(init=False, repr=False, eq=False)

    def __attrs_post_init__(self) -> None:
        """Index the result's artefacts by URN."""
        held = {str(artefact_urn(artefact)): artefact for artefact in self.message.all_artefacts()}
        object.__setattr__(self, "_held", held)

    def moved(self, urn: str) -> str | None:
        """The URN in the result of what *urn* named in the source message, an artefact or an item.

        An item, such as a code, a concept or a dimension, moves with the
        artefact that holds it: the same item id under its owner's new URN.
        A data platform's column mapping or a consumer's stored query that
        names an item is re-pointed through this, while `moves` lists only
        the artefacts.

        Example:
            applied.moved("urn:sdmx:org.sdmx.infomodel.conceptscheme.Concept=AG:CS(1.0).FREQ")
            # 'urn:sdmx:org.sdmx.infomodel.conceptscheme.Concept=AG:CS(1.0.0).FREQ'

        Args:
            urn: A URN, as text, of an artefact the source message held or of
                an item of one.

        Returns:
            The URN in the result, the same as *urn* where nothing moved; None
            when nothing in the result carries it: its owner was left out, or
            a remodel such as ``structure.measure-dimension`` replaced the item.

        Raises:
            ValueError: If *urn* is not an SDMX URN, or the source message did
                not hold the artefact it names or holds it.
        """
        parsed = SdmxUrn.parse(urn)
        owner = parsed.owner()
        fate = self.fates.get(str(owner))
        if fate is None or fate.kind == "added":
            msg = f"{urn}: the source message did not hold {owner}"
            raise ValueError(msg)
        if fate.new_urn is None:
            return None
        new = SdmxUrn.parse(fate.new_urn)
        moved = attrs.evolve(parsed, agency=new.agency, id=new.id, version=new.version)
        if moved.item_id is not None and resolve_item(self._held, moved) is None:
            return None
        return str(moved)

    @property
    def moves(self) -> dict[str, str]:
        """Old URN to new URN, for each source artefact the migration moved.

        A data platform re-links a dataflow or DSD that changed id or
        version through this map; an artefact that kept its URN is not in
        it.
        """
        return {
            fate.urn: fate.new_urn
            for fate in self.fates.values()
            if fate.kind == "migrated" and fate.new_urn is not None and fate.new_urn != fate.urn
        }


@frozen
class Remediation:
    """The result of `Plan.remediate`: the plan's changes that SDMX 2.1 can make now, keeping every identity.

    Attributes:
        message: Each artefact the change set changes, at its source URN,
            and each sub-agency scheme it adds, for
            ``sl.to_xml(message, version="2.1")``. Its references are
            the source's.
        changes: What each artefact of `message` changes: the rule and urn,
            the path, and the value before and after.
        deferred: The keys of the plan's changes and answered questions that
            wait for the 3.x migration, in the plan's order: ``rule@urn`` for
            a change, the question's key for an answer.
        settled: The keys of the plan's findings that a plan of the source
            with `message` loaded no longer has, in the plan's order. That
            plan takes the same answers less those to these questions.
    """

    message: StructureMessage
    changes: tuple[Change, ...] = field(converter=tuple)
    deferred: tuple[str, ...] = field(converter=tuple)
    settled: tuple[str, ...] = field(converter=tuple)


type FindingKind = Literal["change", "question", "blocked"]

#: What drives a rule: the SDMX 3.0 information model, what the target format
#: can carry, the target registry's recorded behaviour, or the caller's choice.
type RuleSource = Literal["im", "format", "registry", "caller"]


@frozen
class RuleEntry:
    """One rule in the catalogue `rules` lists, written for a data owner.

    Attributes:
        id: The rule id its findings carry, such as ``"version.non-final"``.
        title: A short title.
        explanation: One sentence on what the rule finds and what the
            migration does about it.
        produces: The kinds of finding the rule makes.
        options: For a rule that asks, each option id it can offer and what
            choosing it does; empty for one that asks nothing.
        source: ``"im"`` for the SDMX 3.0 information model, ``"format"`` for
            what the target format can carry, ``"registry"`` for what the
            target registry (`Target.registry`) was recorded doing, and
            ``"caller"`` for a choice the caller makes, such as `omit`.
        evidence: Where a registry rule's behaviour was recorded; None for
            the others.

    Raises:
        ValueError: If the rule asks and offers no options, or offers options
            and does not ask.
    """

    id: str
    title: str
    explanation: str
    produces: tuple[FindingKind, ...] = field(converter=tuple)
    source: RuleSource
    options: Mapping[str, str] = field(factory=dict, converter=dict)
    evidence: str | None = None

    def __attrs_post_init__(self) -> None:
        """Check that the options agree with whether the rule asks."""
        if ("question" in self.produces) != bool(self.options):
            msg = f"{self.id}: a rule offers options exactly when it produces a question"
            raise ValueError(msg)


def registry_change(rule: str, title: str, explanation: str, evidence: str) -> RuleEntry:
    """The entry of a registry rule that reports a change the registry makes, with no edit."""
    return RuleEntry(
        id=rule, title=title, explanation=explanation, produces=("change",), source="registry", evidence=evidence
    )


def asked(catalogue: Iterable[RuleEntry]) -> dict[str, tuple[str, ...]]:
    """Each rule in *catalogue* that asks, and the option ids its questions take."""
    return {entry.id: tuple(entry.options) for entry in catalogue if entry.options}


@frozen
class Rule:
    """A rule of the caller's own, which a `Target` hands to `plan`.

    `plan` runs it after its own rules and treats its findings as theirs: a
    `Change`'s edits are made, a `Question` is answered by `policy=` or
    `Plan.apply`, and a `Blocked` is reported. `rules` lists its catalogue
    after the built-in rules'.

    Example:
        def no_tests(msg):
            for codelist in msg.codelists:
                if codelist.id.startswith("TEST_"):
                    urn = sl.SdmxUrn.parse(str(codelist.urn))
                    yield Change(rule="local.test", urn=str(urn), path="", before=None,
                                 after=None, reason="a test codelist", edits=(Omit(urn=urn),))

        entry = RuleEntry(id="local.test", title="Test codelist",
                          explanation="A codelist whose id starts TEST_ is left out.",
                          produces=("change",), source="caller")
        target = Target.fmr("12.5.0", rules=[Rule(find=no_tests, catalogue=[entry])])

    Attributes:
        find: Yields the rule's findings for a message.
        catalogue: An entry for each rule id its findings carry. A question
            whose rule id has no entry, or whose options differ from the
            entry's, is refused; a change or a block runs without one.
    """

    find: Callable[[StructureMessage], Iterable[Finding]] = field(eq=False)
    catalogue: tuple[RuleEntry, ...] = field(default=(), converter=tuple)

    @property
    def questions(self) -> dict[str, tuple[str, ...]]:
        """Each rule id its questions carry, and the option ids they take."""
        return asked(self.catalogue)


@frozen
class Target:
    """What a migration moves a message to.

    Attributes:
        version: The format the result must be writable as: ``"3.0"``,
            ``"3.1"`` or ``"json"`` (SDMX-JSON 2.0).
        allow: The `Deviation`s the result may carry, passed to
            `check_serialisable` when the plan is applied.
        registry: The registry the result is loaded into, such as
            ``"fmr-12.5.0"``, whose own rules the plan adds; None for none.
        rules: The caller's own rules, which the plan runs after its own.
        stated_defaults: The attributes written at their schema default for
            this target (`sl.StatedDefault`), for a registry that misreads
            their absence; `FmrRegistry.submit` writes with them.
    """

    version: str
    allow: frozenset[Deviation] = field(default=frozenset(), converter=frozenset)
    registry: str | None = None
    rules: tuple[Rule, ...] = field(default=(), converter=tuple)
    stated_defaults: frozenset[StatedDefault] = field(default=frozenset(), converter=frozenset)

    def __attrs_post_init__(self) -> None:
        """Refuse a version no migration targets."""
        if self.version not in _VERSIONS:
            msg = f"a migration targets one of {sorted(_VERSIONS)}, not {self.version!r}"
            raise ValueError(msg)

    @classmethod
    def fmr(cls, release: str, *, rules: Iterable[Rule] = ()) -> Self:
        """The target for loading into Fusion Metadata Registry `release`.

        SDMX-ML 3.0, with the non-NCName code parents FMR accepts, written
        with ``maxOccurs="1"`` on a metadata attribute, which FMR reads as
        unbounded when absent, and the rules FMR enforces beyond the XSD
        (`migration._fmr`), followed by the caller's own `rules`.

        Raises:
            ValueError: If `release` is not one whose rules were recorded.
        """
        if release not in FMR_RELEASES:
            msg = f"no recorded FMR rules for {release!r}; the releases recorded are {list(FMR_RELEASES)}"
            raise ValueError(msg)
        return cls(
            version="3.0",
            allow=frozenset({"non-ncname-parent"}),
            registry=f"fmr-{release}",
            rules=tuple(rules),
            stated_defaults=frozenset({"MetadataAttribute/@maxOccurs"}),
        )
