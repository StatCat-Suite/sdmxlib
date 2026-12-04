"""`plan` a migration, then `Plan.apply` the answers to it (GH-399)."""

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import (
    _agencies,
    _fmr,
    _fmr_constraints,
    _fmr_metadata,
    _fmr_refusals,
    _fmr_stability,
    _fmr_time,
    _hierarchies,
    _structure,
    _versions,
)
from sdmxlib.migration._types import (
    Add,
    Applied,
    Blocked,
    Change,
    Edit,
    Fate,
    FateKind,
    Move,
    Omit,
    Question,
    Rule,
    SetField,
    Target,
    Transform,
)
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ArtefactList
from sdmxlib.model.diff import diff
from sdmxlib.model.istring import InternationalString, to_istring
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.rewrite import rewrite
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.validation import check_serialisable

type _Finding = Change | Question | Blocked


@frozen
class _Source:
    """One finding behind `Plan.apply`'s edits: a `Change`, or a `Question` with the option chosen."""

    key: str
    rule: str
    urn: str
    reason: str
    edits: tuple[Edit, ...]
    #: The option chosen, for a question; None for a change.
    option: str | None = None


@frozen
class _Inputs:
    """What a plan's rules read beside the message."""

    target: Target
    annotation_refs: frozenset[str]
    agency_names: Mapping[str, InternationalString]
    #: The URNs the caller's rules leave out, as text.
    omitted: frozenset[str] = frozenset()


#: The rules a plan runs, in order. Each yields findings for one message.
_RULES: tuple[Callable[[StructureMessage, _Inputs], Iterator[_Finding]], ...] = (
    lambda msg, given: _versions.findings(msg, annotation_refs=given.annotation_refs),
    lambda msg, given: _structure.findings(msg, given.target),
    lambda msg, _given: _hierarchies.findings(msg),
    lambda msg, given: _fmr.findings(msg, given.target),
    lambda msg, given: _fmr_refusals.findings(msg, given.target),
    lambda msg, given: _agencies.findings(msg, given.agency_names, given.omitted, given.target.registry),
)

#: The transform each `Transform` edit names, from every rule module that has one.
TRANSFORMS: Mapping[str, Callable[[SupportsUrn], SupportsUrn]] = {**_fmr_refusals.TRANSFORMS, **_fmr_time.TRANSFORMS}

#: `attrs.evolve` for an artefact whose class the checker cannot see here.
_evolve: Callable[..., object] = attrs.evolve


@frozen
class Plan:
    """What a migration of one message would do, before anything is done.

    Attributes:
        target: What the message moves to.
        changes: What `apply` makes with no input.
        questions: What needs a person, policy answers included.
        blocked: What cannot be migrated, and why.
        annotation_refs: The annotation types whose titles the plan treats as
            references.
    """

    target: Target
    changes: tuple[Change, ...]
    questions: tuple[Question, ...]
    blocked: tuple[Blocked, ...]
    annotation_refs: frozenset[str] = field(converter=frozenset)
    _msg: StructureMessage = field(alias="msg", repr=False)

    @property
    def open(self) -> tuple[Question, ...]:
        """The questions no policy answered."""
        return tuple(question for question in self.questions if question.answer is None)

    def apply(self, answers: Mapping[str, str] | None = None, *, partial: bool = False) -> Applied:
        """The migrated message, the changes plus each question's chosen option, and each artefact's fate.

        An answer overrides the policy's for its question. Edits are made in
        one order: leave out, add, set fields, run transforms, then move identities with
        `sl.rewrite`, so every reference follows. Equal adds of one artefact
        make one. Two moves of one artefact
        compose: a rename and a version move make one move. The result is checked as
        writable in the target format.

        Args:
            answers: Question key to option id.
            partial: Apply with questions left open. An open question makes
                no edit, so its artefact keeps its 2.1 version.

        Returns:
            The migrated message (a new one; the planned one is left as it
            was) and a `Fate` for each artefact: migrated, with its URN
            after every move; omitted, with the rule and reason; or added.
            `Applied.moves` is the old to new URN map.

        Raises:
            ValueError: If an answer names a question the plan has not got,
                or an option its question does not take, or a question is left
                open and *partial* is False, or two findings add one
                artefact with different content.
            ValidationError: If the result cannot be written in the target
                format, or the moves collide (`sl.rewrite`).

        For an FMR target it also raises `ValueError` when the answers leave a
        final artefact referencing a draft or a major-0 version that no
        ``fmr.unstable-reference`` question was left open or kept for.
        """
        sources = [
            _Source(
                key=f"{change.rule}@{change.urn}",
                rule=change.rule,
                urn=change.urn,
                reason=change.reason,
                edits=change.edits,
            )
            for change in self.changes
        ]
        sources.extend(self._chosen(answers or {}, partial=partial))
        sourced = [(source.key, edit) for source in sources for edit in source.edits]
        edits = [edit for _, edit in sourced]
        omitted = {str(edit.urn) for edit in edits if isinstance(edit, Omit)}
        adds = _distinct_adds(sourced, omitted)
        kept = _with_added(_without(self._msg, omitted), [add.artefact for add in adds])
        fields: dict[str, dict[str, object]] = {}
        for edit in edits:
            if isinstance(edit, SetField) and str(edit.urn) not in omitted:
                fields.setdefault(str(edit.urn), {})[edit.name] = edit.value
        transforms: dict[str, list[str]] = {}
        for edit in edits:
            if isinstance(edit, Transform) and str(edit.urn) not in omitted:
                transforms.setdefault(str(edit.urn), []).append(edit.name)
        updated = _with_transforms(_with_fields(kept, fields), transforms)
        moves = _composed([edit for edit in edits if isinstance(edit, Move) and str(edit.old) not in omitted])
        for add in (edit for edit in edits if isinstance(edit, Add)):
            source = add.versioned_as
            if source is not None and source in moves and add.urn not in moves:
                moves[add.urn] = attrs.evolve(add.urn, version=moves[source].version)
        migrated = rewrite(updated, moves, annotation_refs=self.annotation_refs)
        if _is_fmr(self.target):
            given = answers or {}
            _check_stability(
                migrated,
                moves,
                (
                    q.urn
                    for q in self.questions
                    if q.rule == "fmr.unstable-reference" and given.get(q.key, q.answer) in {None, "keep"}
                ),
            )
        check_serialisable(migrated, version=self.target.version, allow=self.target.allow)
        return Applied(message=migrated, fates=_fates(self._msg, sources, omitted, adds, moves))

    def _chosen(self, answers: Mapping[str, str], *, partial: bool) -> Iterator[_Source]:
        """Each answered question, with the option chosen and its edits."""
        by_key = {question.key: question for question in self.questions}
        unknown = sorted(set(answers) - set(by_key))
        if unknown:
            msg = f"answers to questions the plan has not got: {unknown}"
            raise ValueError(msg)
        unanswered: list[str] = []
        for question in self.questions:
            choice = answers.get(question.key, question.answer)
            if choice is None:
                unanswered.append(question.key)
                continue
            option = question.option(choice)
            yield _Source(
                key=question.key,
                rule=question.rule,
                urn=question.urn,
                reason=option.consequence,
                edits=option.edits,
                option=choice,
            )
        if unanswered and not partial:
            shown = ", ".join(unanswered[:3]) + (f" and {len(unanswered) - 3} more" if len(unanswered) > 3 else "")
            msg = f"{len(unanswered)} question(s) open: {shown}; answer them, or apply with partial=True"
            raise ValueError(msg)


def plan(
    msg: StructureMessage,
    *,
    target: Target,
    policy: Mapping[str, str] | None = None,
    annotation_refs: Collection[str] = (),
    agency_names: Mapping[str, Mapping[str, str] | InternationalString] | None = None,
    unnamed: Literal["block", "omit"] = "block",
) -> Plan:
    """Find what moving *msg* to *target* takes. Changes nothing.

    Args:
        msg: The message to migrate, as read from the source registry.
        target: What it moves to.
        policy: Rule to option id, answering every question of that rule,
            such as ``{"version.non-final": "draft"}``. A question that
            leaves that option out, as ``structure.measure-dimension`` does
            with one it cannot build, stays open. An answer passed to
            `Plan.apply` overrides it for one question.
        annotation_refs: Annotation types whose `title` is a reference, such
            as ``{"METADATA"}``, .Stat's link from a DSD to its MSD. Such a
            title follows a move like any reference, and an artefact only it
            names is asked about by ``version.external``. Annotation text is
            opaque in the IM, so none is a reference unless named here.
        agency_names: A name for each sub-agency the message's maintainers
            need declared, such as ``{"CA1.QOL": {"en": "Quality of Life"}}``,
            and for each agency scheme the message lacks, under
            ``"CA1:AGENCIES"``. The IM requires both names, so a sub-agency
            with none is blocked (`migration._agencies`).
        unnamed: ``"block"`` blocks each agency, and each new agency scheme,
            with no name in *agency_names*. ``"omit"`` is for a plan made to
            test or preview: it leaves out what each such block would hold
            back, and what references that, as ``agency.unnamed`` changes.

    Returns:
        The plan: its changes, questions and blocked items.

    Raises:
        ValueError: If the policy names a rule no rule asks, or an option that
            rule's questions do not take. A rule that asks nothing of this
            message is fine, so one policy serves every message of a registry.
            Also if a caller's `Rule` claims a built-in rule id, or asks a
            question its `questions` does not declare as asked, or if
            *unnamed* is neither ``"block"`` nor ``"omit"``.
    """
    types = frozenset(annotation_refs)
    names = {key: to_istring(value) for key, value in (agency_names or {}).items()}
    asks = _asks(target)
    callers = [finding for rule in target.rules for finding in _checked(rule, msg)]
    if unnamed == "omit":
        callers.extend(_agencies.unnamed_omissions(msg, names, _omits(callers), target.registry))
    elif unnamed != "block":
        error = f"unnamed={unnamed!r}: it takes 'block' or 'omit'"
        raise ValueError(error)
    given = _Inputs(target=target, annotation_refs=types, agency_names=names, omitted=_omits(callers))
    found = _without_omitted([*(finding for rule in _RULES for finding in rule(msg, given)), *callers])
    changes = tuple(_of(found, Change))
    questions = list(_answered(_of(found, Question), policy or {}, asks))
    blocked = list(_of(found, Blocked))
    if _is_fmr(target):
        # A DSD or MSD is judged on the versions of what it references, which
        # the item-scheme answers can move, and stability on every version
        # the other findings make, so each runs once those are answered.
        versions, omitted = _projection(changes, questions)
        structures = list(_fmr.structure_findings(msg, versions, omitted))
        questions.extend(_answered(_of(structures, Question), policy or {}, asks))
        blocked.extend(_of(structures, Blocked))
        versions, omitted = _projection(changes, questions)
        stability = _fmr_stability.findings(msg, versions, omitted)
        questions.extend(_answered(stability, policy or {}, asks))
    return Plan(
        target=target,
        changes=changes,
        questions=tuple(questions),
        blocked=tuple(blocked),
        annotation_refs=types,
        msg=msg,
    )


def _fates(
    msg: StructureMessage,
    sources: Sequence[_Source],
    omitted: Collection[str],
    adds: Sequence[Add],
    moves: Mapping[SdmxUrn[object], SdmxUrn[object]],
) -> dict[str, Fate]:
    """A `Fate` for each artefact of *msg*, then for each of *adds* it did not hold.

    The findings behind an artefact are those about it (`Change.urn`,
    `Question.urn`) and those with an edit of it.
    """
    behind: dict[str, list[_Source]] = {}
    for source in sources:
        for urn in dict.fromkeys([source.urn, *(_edited(edit) for edit in source.edits)]):
            behind.setdefault(urn, []).append(source)
    fates: dict[str, Fate] = {}
    for artefact in msg.all_artefacts():
        held = artefact_urn(artefact)
        text = str(held)
        found = behind.get(text, [])
        if text in omitted:
            fates[text] = _fate(text, "omitted", None, found, _by(found, Omit, text))
        else:
            fates[text] = _fate(text, "migrated", str(moves.get(held, held)), found, None)
    for add in adds:
        text = str(add.urn)
        if text not in fates:
            found = behind.get(text, [])
            fates[text] = _fate(text, "added", str(moves.get(add.urn, add.urn)), found, _by(found, Add, text))
    return fates


def _by(found: Sequence[_Source], kind: type[Omit | Add], urn: str) -> _Source | None:
    """The first of *found* with a *kind* edit of *urn*: the finding that left it out or added it."""
    return next((s for s in found if any(isinstance(e, kind) and str(e.urn) == urn for e in s.edits)), None)


def _fate(urn: str, kind: FateKind, new_urn: str | None, found: Sequence[_Source], by: _Source | None) -> Fate:
    return Fate(
        urn=urn,
        kind=kind,
        new_urn=new_urn,
        rule=by.rule if by is not None else None,
        reason=by.reason if by is not None else None,
        changes=tuple(dict.fromkeys(s.key for s in found if s.option is None)),
        answers={s.key: s.option for s in found if s.option is not None},
    )


def _edited(edit: Edit) -> str:
    """The URN of the artefact *edit* changes, as text."""
    match edit:
        case Move():
            return str(edit.old)
        case SetField() | Omit() | Transform() | Add():
            return str(edit.urn)


def _is_fmr(target: Target) -> bool:
    return target.registry is not None and target.registry.startswith("fmr-")


def _projection(changes: Iterable[Change], questions: Iterable[Question]) -> tuple[dict[str, str], frozenset[str]]:
    """Each moved artefact's version, and the artefacts left out, as the plan stands.

    A question counts at its answer, else at its recommended option; one with
    neither makes no edit, as `apply` with ``partial=True`` makes none.
    """
    edits: list[Edit] = [edit for change in changes for edit in change.edits]
    for question in questions:
        choice = question.answer or question.recommended
        if choice is not None:
            edits.extend(question.option(choice).edits)
    omitted = frozenset(str(edit.urn) for edit in edits if isinstance(edit, Omit))
    moves = _composed([edit for edit in edits if isinstance(edit, Move)])
    return {str(old): new.version for old, new in moves.items()}, omitted


def _check_stability(
    migrated: StructureMessage, moves: Mapping[SdmxUrn[object], SdmxUrn[object]], open_or_kept: Iterable[str]
) -> None:
    """Refuse a stable artefact referencing an unstable one that no question left as it is.

    Raises:
        ValueError: Naming each such reference, when answers given to `apply`
            make one the plan did not ask about.
    """
    allowed = set()
    for urn in open_or_kept:
        parsed = SdmxUrn.parse(urn)
        allowed.add(str(moves.get(parsed, parsed)))
    refused = [(r, t) for r, t in _fmr_stability.refusals(migrated) if str(r) not in allowed]
    if refused:
        shown = "; ".join(
            f"{r.agency}:{r.id}({r.version}) references {t.agency}:{t.id}({t.version})" for r, t in refused[:3]
        )
        more = f" and {len(refused) - 3} more" if len(refused) > 3 else ""
        msg = (
            f"FMR refuses a final artefact that references a draft or a major-0 version: {shown}{more}. "
            "The answers make references the plan did not ask about; plan again with them as the policy"
        )
        raise ValueError(msg)


def _composed(moves: Sequence[Move]) -> dict[SdmxUrn[object], SdmxUrn[object]]:
    """Each artefact's new URN, from every move of it in order.

    A move changes the parts of the URN it changes, its id or its version, so
    `fmr.id-case`'s rename and the version rule's move make one move. Where
    two moves change the same part, the later one wins, so a chosen option's
    version overrides a change's.
    """
    composed: dict[SdmxUrn[object], SdmxUrn[object]] = {}
    for move in moves:
        current = composed.get(move.old, move.old)
        composed[move.old] = attrs.evolve(
            current,
            id=move.new.id if move.new.id != move.old.id else current.id,
            version=move.new.version if move.new.version != move.old.version else current.version,
        )
    return composed


def _omits(found: Iterable[_Finding]) -> frozenset[str]:
    """The URN of each artefact a `Change` in *found* leaves out, as text."""
    return frozenset(
        str(edit.urn) for f in found if isinstance(f, Change) for edit in f.edits if isinstance(edit, Omit)
    )


def _without_omitted(found: list[_Finding]) -> list[_Finding]:
    """*found* less the findings about an artefact a `Change` leaves out, which nothing else then needs."""
    omitted = _omits(found)
    return [
        f
        for f in found
        if f.urn not in omitted or (isinstance(f, Change) and any(isinstance(e, Omit) for e in f.edits))
    ]


def _of[F: (Change, Question, Blocked)](found: Iterable[_Finding], kind: type[F]) -> Iterator[F]:
    return (finding for finding in found if isinstance(finding, kind))


#: Every rule that asks, and the options its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = {
    **_versions.QUESTIONS,
    **_structure.QUESTIONS,
    **_hierarchies.QUESTIONS,
    **_fmr.QUESTIONS,
    **_fmr_refusals.QUESTIONS,
    **_fmr_stability.QUESTIONS,
    **_fmr_constraints.QUESTIONS,
    **_fmr_metadata.QUESTIONS,
    **_fmr_time.QUESTIONS,
}


def _asks(target: Target) -> dict[str, tuple[str, ...]]:
    """Every rule the plan for *target* can ask: the built-in ones and the caller's."""
    asks = dict(QUESTIONS)
    for rule in target.rules:
        for rule_id, options in rule.questions.items():
            if rule_id in QUESTIONS:
                msg = f"a caller's rule cannot ask {rule_id!r}, which is a built-in rule"
                raise ValueError(msg)
            asks[rule_id] = options
    return asks


def _checked(rule: Rule, message: StructureMessage) -> Iterator[_Finding]:
    """A caller's rule's findings, refusing a question it did not declare."""
    for finding in rule.find(message):
        if isinstance(finding, Question):
            asked = [option.id for option in finding.options]
            declared = rule.questions.get(finding.rule)
            if declared is None or set(declared) != set(asked):
                msg = (
                    f"{finding.key}: a caller's rule asked {finding.rule!r} with options {asked}, "
                    f"and its questions= declares {list(declared) if declared is not None else 'no such rule'}"
                )
                raise ValueError(msg)
        yield finding


def _answered(
    questions: Iterable[Question], policy: Mapping[str, str], asks: Mapping[str, tuple[str, ...]]
) -> Iterator[Question]:
    for rule, choice in policy.items():
        options = asks.get(rule)
        if options is None:
            msg = f"policy for {rule!r}, which no rule asks; the rules that ask are {sorted(asks)}"
            raise ValueError(msg)
        if choice not in options:
            msg = f"policy for {rule!r}: no option {choice!r}; it takes {list(options)}"
            raise ValueError(msg)
    for question in questions:
        # A question that leaves the policy's option out stays open.
        choice = policy.get(question.rule)
        offered = choice is not None and any(option.id == choice for option in question.options)
        yield attrs.evolve(question, answer=choice) if offered else question


def _distinct_adds(sourced: Iterable[tuple[str, Edit]], omitted: Collection[str]) -> list[Add]:
    """Each `Add` of *sourced* once per URN, less those of an artefact *omitted* leaves out.

    Two findings may add the same artefact: each DSD remodelled over one
    concept scheme adds that scheme's codelist. Equal adds make one
    artefact, which every DSD that chose it references.

    Raises:
        ValueError: If two adds of one URN carry different content or follow
            different versions, naming the findings that made them and
            `sl.diff`'s paths.
    """
    first: dict[str, tuple[str, Add]] = {}
    for source, edit in sourced:
        if not isinstance(edit, Add) or str(edit.urn) in omitted:
            continue
        urn = str(edit.urn)
        held_source, held_add = first.setdefault(urn, (source, edit))
        if held_add is edit or (held_add.artefact == edit.artefact and held_add.versioned_as == edit.versioned_as):
            continue
        paths = sorted(diff(held_add.artefact, edit.artefact)) or [
            f"versioned_as: {held_add.versioned_as} / {edit.versioned_as}"
        ]
        msg = (
            f"{held_source} and {source} add {urn} with different content ({', '.join(paths)}); "
            "at most one of them may add it"
        )
        raise ValueError(msg)
    return [add for _, add in first.values()]


def _without(msg: StructureMessage, omitted: set[str]) -> StructureMessage:
    if not omitted:
        return msg
    kept = {
        attribute.name: [artefact for artefact in value if str(artefact_urn(artefact)) not in omitted]
        for attribute in attrs.fields(StructureMessage)
        if isinstance(value := getattr(msg, attribute.name), ArtefactList)
    }
    return attrs.evolve(msg, header=msg.header, **kept)


def _with_added(msg: StructureMessage, added: Sequence[MaintainableArtefact]) -> StructureMessage:
    """*msg* with each added artefact in its slot, replacing one with its URN."""
    if not added:
        return msg
    replacing = {str(artefact.urn) for artefact in added}
    # Each added artefact in a message of its own, which puts it in its slot
    # by its class (`StructureMessage.containing`); merged slot by slot.
    singles = [StructureMessage.containing(artefact) for artefact in added]
    lists = {
        attribute.name: [
            *(a for a in value if str(artefact_urn(a)) not in replacing),
            *(
                a
                for single in singles
                if isinstance(extra := getattr(single, attribute.name), ArtefactList)
                for a in extra
            ),
        ]
        for attribute in attrs.fields(StructureMessage)
        if isinstance(value := getattr(msg, attribute.name), ArtefactList)
    }
    return attrs.evolve(msg, header=msg.header, **lists)


def _with_transforms(msg: StructureMessage, transforms: Mapping[str, Sequence[str]]) -> StructureMessage:
    """*msg* with each listed artefact rebuilt by its transforms, in the order listed."""
    if not transforms:
        return msg

    def rebuilt[A](artefact: A, urn: str) -> A:
        new: object = artefact
        for name in transforms.get(urn, ()):
            if isinstance(new, SupportsUrn):
                new = TRANSFORMS[name](new)
        return new if isinstance(new, type(artefact)) else artefact

    lists = {
        attribute.name: [rebuilt(artefact, str(artefact_urn(artefact))) for artefact in value]
        for attribute in attrs.fields(StructureMessage)
        if isinstance(value := getattr(msg, attribute.name), ArtefactList)
    }
    return attrs.evolve(msg, header=msg.header, **lists)


def _with_fields(msg: StructureMessage, fields: Mapping[str, Mapping[str, object]]) -> StructureMessage:
    if not fields:
        return msg

    def updated[A](artefact: A, urn: str) -> A:
        changes = fields.get(urn)
        if not changes:
            return artefact
        new = _evolve(artefact, **changes)
        return new if isinstance(new, type(artefact)) else artefact

    lists = {
        attribute.name: [updated(artefact, str(artefact_urn(artefact))) for artefact in value]
        for attribute in attrs.fields(StructureMessage)
        if isinstance(value := getattr(msg, attribute.name), ArtefactList)
    }
    return attrs.evolve(msg, header=msg.header, **lists)
