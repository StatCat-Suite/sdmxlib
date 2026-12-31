"""`plan` a migration, then `Plan.apply` the answers to it."""

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import (
    _agencies,
    _fmr,
    _fmr_append,
    _fmr_constraints,
    _fmr_details,
    _fmr_held,
    _fmr_metadata,
    _fmr_refusals,
    _fmr_replace,
    _fmr_resend,
    _fmr_stability,
    _fmr_time,
    _hierarchies,
    _omit,
    _remediate,
    _structure,
    _versions,
)
from sdmxlib.migration._applied import Applied
from sdmxlib.migration._types import (
    Add,
    Blocked,
    Change,
    Edit,
    Expected,
    Fate,
    FateKind,
    FindingKind,
    Move,
    Omit,
    Option,
    Question,
    Remediation,
    Rule,
    RuleEntry,
    SetField,
    Target,
    Transform,
    asked,
)
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ArtefactList
from sdmxlib.model.constraint import DataConstraint
from sdmxlib.model.diff import diff
from sdmxlib.model.istring import InternationalString, to_istring
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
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
    #: The stable versions the target registry holds.
    registry: _fmr.Held = field(factory=_fmr.Held)
    #: The top-level agencies an FMR target declares; None for another target.
    declared: frozenset[str] | None = None


#: The rules a plan runs, in order. Each yields findings for one message.
_RULES: tuple[Callable[[StructureMessage, _Inputs], Iterator[_Finding]], ...] = (
    lambda msg, given: _versions.findings(msg, annotation_refs=given.annotation_refs),
    lambda msg, given: _structure.findings(msg, given.target),
    lambda msg, _given: _hierarchies.findings(msg),
    lambda msg, given: _fmr.findings(msg, given.target, given.registry),
    lambda msg, given: _fmr_refusals.findings(msg, given.target),
    lambda msg, given: _agencies.findings(msg, given.agency_names, given.omitted, given.declared),
)

#: The transform each `Transform` edit names, from every rule module that has one.
TRANSFORMS: Mapping[str, Callable[[SupportsUrn], SupportsUrn]] = {**_fmr_refusals.TRANSFORMS, **_fmr_time.TRANSFORMS}

#: The transforms of a data constraint that read the message it is in beside it.
MESSAGE_TRANSFORMS: Mapping[str, Callable[[DataConstraint, StructureMessage], DataConstraint]] = {
    **_fmr_constraints.MESSAGE_TRANSFORMS
}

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
    # The rest of what `plan` was given. `remediate` plans again with them, so
    # one that differs from what made the plan answers for a different plan.
    _policy: Mapping[str, str] = field(alias="policy", factory=dict, repr=False, eq=False)
    _agency_names: Mapping[str, InternationalString] = field(alias="agency_names", factory=dict, repr=False, eq=False)
    _unnamed: Literal["block", "omit"] = field(alias="unnamed", default="block", repr=False, eq=False)
    _held: tuple[MaintainableArtefact | SdmxUrn[object] | str, ...] = field(
        alias="held", default=(), converter=tuple, repr=False, eq=False
    )

    @property
    def open(self) -> tuple[Question, ...]:
        """The questions no policy answered."""
        return tuple(question for question in self.questions if question.answer is None)

    def apply(self, answers: Mapping[str, str] | None = None, *, partial: bool = False) -> Applied:
        """The migrated message, the changes plus each question's chosen option, and each artefact's fate.

        An answer overrides the policy's for its question. Edits are made in
        one order: leave out, add, set fields, run transforms, then move identities with
        `sl.rewrite`, so every reference follows. References to an artefact
        left out by an `Omit` with `Omit.by` name that version, after its own
        move. Equal adds of one artefact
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

        For an FMR target, the questions the plan asked as its other answers
        stand are judged again on the answers given (`settled`): the
        ``fmr.version-increment`` questions of dataflows, metadataflows, provision
        agreements and metadata provision agreements, then ``fmr.unstable-reference`` and
        ``fmr.legacy-reference``, then ``fmr.held-version``. One whose reference those answers move,
        such as a row answer of ``final`` to the ``version.external`` question
        of what it references, or of ``keep`` to the ``fmr.version-increment``
        question of a dataflow's structure, is settled: it needs no answer,
        its answer makes no edit, and `Applied.expected` follows the
        reference as written. `apply` also
        raises `ValueError` when the answers leave a final artefact
        referencing a draft or a major-0 version that no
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
        given = answers or {}
        settled = self.settled(given)
        sources.extend(self._chosen(given, partial=partial, settled=settled))
        sourced = [(source.key, edit) for source in sources for edit in source.edits]
        edits = [edit for _, edit in sourced]
        omitted, follows = _left_out(self._msg, edits)
        distinct = _distinct_adds(sourced, omitted)
        unmade = _unmade(self._msg, distinct, edits, follows)
        adds = [add for add in distinct if str(add.urn) not in unmade]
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
        for add in (edit for edit in edits if isinstance(edit, Add) and str(edit.urn) not in unmade):
            source = add.versioned_as
            if source is not None and source in moves and add.urn not in moves:
                moves[add.urn] = attrs.evolve(add.urn, version=moves[source].version)
        _redirect(moves, edits)
        migrated = rewrite(updated, moves, annotation_refs=self.annotation_refs)
        if _is_fmr(self.target):
            source = {str(artefact_urn(artefact)) for artefact in self._msg.all_artefacts()}
            for rule, refused, wording in (
                ("fmr.unstable-reference", _fmr_stability.refusals(migrated), _UNSTABLE),
                ("fmr.legacy-reference", _fmr_stability.legacy_refusals(migrated, source), _LEGACY),
            ):
                _check_references(
                    refused,
                    moves,
                    (q.urn for q in self.questions if q.rule == rule and given.get(q.key, q.answer) in {None, "keep"}),
                    wording,
                )
        check_serialisable(migrated, version=self.target.version, allow=self.target.allow)
        fates = _fates(self._msg, sources, omitted, adds, moves, follows, unmade)
        resolved = self._expected(migrated, fates, given, settled)
        return Applied(
            message=migrated,
            fates=fates,
            replaces=self._replaces(fates, given, settled),
            expected=_omit.unresolved(migrated, resolved, omitted) if _is_fmr(self.target) else resolved,
            target=self.target,
            resolved=resolved if _is_fmr(self.target) else None,
            unmade=unmade,
            declared=self._declared(adds, fates),
            # FMR judges a version's step against the versions it held before the message.
            unjudged=self._expected(migrated, fates, given, settled, unjudged={"fmr.version-increment"})
            if _is_fmr(self.target)
            else None,
        )

    def remediate(self, answers: Mapping[str, str] | None = None, *, partial: bool = False) -> Remediation:
        """The changes and chosen answers SDMX 2.1 can make now, each keeping every artefact's identity.

        A source registry that stays live on 2.1 before it moves can load
        `Remediation.message` now, and each change made there is one less
        decision at cutover. A move of a non-final ``X.Y`` to ``X.Y.0``, the
        version 3.x reads as final, makes the artefact final at ``X.Y``; an
        agency scheme the plan extends or adds, other than a new
        ``SDMX:AGENCIES``, declares its agencies. Every other edit waits: a
        move to another version, a deletion, and what only 3.x expresses. A
        change or an answer is made whole or deferred whole
        (`migration._remediate`).

        Example:
            remediation = plan.remediate(answers)
            fixes = sl.to_xml(remediation.message, version="2.1")
            # Once loaded, plan the source again; it takes these answers:
            after = {k: v for k, v in answers.items() if k not in remediation.settled}

        Args:
            answers: Question key to option id, as `apply` takes them.
            partial: Remediate with questions left open, which make nothing.

        Returns:
            The 2.1 change set, what it changes, the keys of what waits for
            the 3.x migration, and the keys of the findings a plan of the
            source with the change set loaded no longer has.

        Raises:
            ValueError: In the cases `apply` raises it for an answer.
            ValidationError: If the change set cannot be written in SDMX 2.1.
        """
        given = answers or {}
        sources = [
            _Source(key=f"{c.rule}@{c.urn}", rule=c.rule, urn=c.urn, reason=c.reason, edits=c.edits)
            for c in self.changes
        ]
        sources.extend(self._chosen(given, partial=partial, settled=self.settled(given)))
        held = {str(artefact_urn(artefact)): artefact for artefact in self._msg.all_artefacts()}
        edits = [edit for source in sources for edit in source.edits]
        omitted, _ = _left_out(self._msg, edits)
        moves = _composed([edit for edit in edits if isinstance(edit, Move) and str(edit.old) not in omitted])
        applying = _remediate.Applying(held=held, omitted=omitted, moves=moves)
        changed, changes, deferred = _remediate.translate(applying, sources)
        message = _with_added(_without(self._msg, set(held)), changed)
        check_serialisable(message, version="2.1")
        again = plan(
            _with_added(self._msg, changed),
            target=self.target,
            policy=self._policy,
            annotation_refs=self.annotation_refs,
            agency_names=self._agency_names,
            unnamed=self._unnamed,
            held=self._held,
        )
        remaining = again._keys()
        return Remediation(
            message=message,
            changes=changes,
            deferred=deferred,
            settled=tuple(key for key in self._keys() if key not in remaining),
        )

    def _keys(self) -> tuple[str, ...]:
        """Each finding's key once, in the plan's order: ``rule@urn`` for a change or a block, a question's own."""
        found = [
            *(f"{change.rule}@{change.urn}" for change in self.changes),
            *(question.key for question in self.questions),
            *(f"{block.rule}@{block.urn}" for block in self.blocked),
        ]
        return tuple(dict.fromkeys(found))

    def _expected(
        self,
        migrated: StructureMessage,
        fates: Mapping[str, Fate],
        answers: Mapping[str, str],
        settled: Collection[str],
        *,
        unjudged: Collection[str] = (),
    ) -> dict[str, Expected]:
        """What the target is expected to do with each artefact of *migrated*, by its URN there.

        An open question counts as its option with no edits, the artefact sent
        as it is, when it has exactly one. A *settled* question counts as none.
        A question of a rule in *unjudged* refuses nothing.
        """
        result = {fate.urn: fate.new_urn for fate in fates.values() if fate.new_urn is not None}
        registry = {entry.id for entry in rules(self.target) if entry.source == "registry"}
        read_back = self._root_agencies_kept(migrated)
        for change in self.changes:
            if change.rule in registry and not change.edits and change.urn in result:
                read_back.setdefault(result[change.urn], []).append(change)
        verdicts: dict[str, Expected] = {}
        for question in self.questions:
            if question.key in settled:
                continue
            option = _option(question, answers.get(question.key, question.answer))
            if option is not None:
                for verdict in _verdicts(question, option, result, refusing=question.rule not in unjudged):
                    verdicts.setdefault(verdict.urn, verdict)
                if question.urn in result:
                    read_back.setdefault(result[question.urn], []).extend(option.read_back)
        refused = [urn for urn, expected in verdicts.items() if expected.verdict == "refused"]
        for referrer, referenced in _omit.referrers(migrated, refused).items():
            verdicts.setdefault(
                referrer,
                Expected(
                    urn=referrer,
                    verdict="refused",
                    reason=f"it references {referenced}, which the target refuses",
                    follows=referenced,
                ),
            )
        expected: dict[str, Expected] = {}
        for artefact in migrated.all_artefacts():
            urn = str(artefact_urn(artefact))
            verdict = verdicts.get(urn, Expected(urn=urn, verdict="accepted"))
            changes = () if verdict.verdict == "refused" else read_back.get(urn, ())
            expected[urn] = attrs.evolve(verdict, read_back=changes)
        return expected

    def _replaces(
        self, fates: Mapping[str, Fate], answers: Mapping[str, str], settled: Collection[str]
    ) -> tuple[str, ...]:
        """The URN in the result of each artefact whose ``fmr.held-version`` question is answered ``replace``."""
        chosen = (
            fates[question.urn].new_urn
            for question in self.questions
            if question.rule == _fmr_held.RULE
            and question.key not in settled
            and answers.get(question.key, question.answer) == "replace"
        )
        return tuple(urn for urn in chosen if urn is not None)

    def _declared(self, adds: Sequence[Add], fates: Mapping[str, Fate]) -> dict[str, frozenset[str]]:
        """For each agency scheme of *adds*, by its URN in the result, the agencies the source did not declare.

        The agency rule adds a scheme, or the source's own with more
        agencies, each new agency named from ``agency_names``.
        """
        source = {str(artefact_urn(scheme)): scheme for scheme in self._msg.agency_schemes}
        found: dict[str, frozenset[str]] = {}
        for add in adds:
            scheme, urn = add.artefact, str(add.urn)
            fate = fates.get(urn)
            if not isinstance(scheme, AgencyScheme) or fate is None or fate.new_urn is None:
                continue
            existing = source.get(urn)
            held: list[str] = [] if existing is None else existing.agencies.ids()
            found[fate.new_urn] = frozenset(scheme.agencies.ids()) - frozenset(held)
        return found

    def _root_agencies_kept(self, migrated: StructureMessage) -> dict[str, list[Change]]:
        """For an FMR target, what each agency scheme of *migrated* reads back with that the registry declares."""
        if not _is_fmr(self.target):
            return {}
        root = _agencies.declared_by_registry(self._held)
        return {
            str(artefact_urn(scheme)): list(_agencies.root_agencies_kept(scheme, root))
            for scheme in migrated.agency_schemes
        }

    def settled(self, answers: Mapping[str, str]) -> frozenset[str]:
        """The keys of the questions judged on other answers that *answers* settle.

        For an FMR target, the plan asks some questions as its other answers
        stand: ``fmr.version-increment`` of a dataflow or metadataflow on its
        structure's major, of a provision agreement on its dataflow's, of a
        metadata provision agreement on its metadataflow's, and
        ``fmr.unstable-reference`` and ``fmr.legacy-reference`` on every
        version, and ``fmr.held-version`` on its artefact's. Each is judged
        again here, in that order, on the versions and
        omissions the changes and the other answers make. One that would no
        longer be asked is settled: `apply` takes no answer for it, and it
        makes no edit, so the questions judged after it are judged without
        its edits. An open question counts at its answer from the policy,
        else its recommended option, as the plan counted it, so only an
        answer that differs from the plan's settles anything. A workbook calls
        this again when an answer to a question in such a question's
        `Question.depends_on` changes. Empty for a target other than FMR.

        Args:
            answers: Question key to option id, as `apply` takes them.

        Raises:
            ValueError: If an answer names an option its question does not take.
        """
        if not _is_fmr(self.target):
            return frozenset()

        def edits_of(question: Question) -> tuple[Edit, ...]:
            choice = answers.get(question.key, question.answer) or question.recommended
            return () if choice is None else question.option(choice).edits

        edits: list[Edit] = [edit for change in self.changes for edit in change.edits]
        for question in self.questions:
            if _stage(question) is None:
                edits.extend(edits_of(question))
        settled: set[str] = set()
        registry = _fmr.held_versions(self._held)
        for stage, standing in _STAGES:
            versions, omitted = _versions_and_omitted(self._msg, edits)
            asked_now = standing(self._msg, versions, omitted, registry)
            for question in self.questions:
                if _stage(question) != stage:
                    continue
                if question.key in asked_now:
                    edits.extend(edits_of(question))
                else:
                    settled.add(question.key)
        return frozenset(settled)

    def _chosen(self, answers: Mapping[str, str], *, partial: bool, settled: Collection[str]) -> Iterator[_Source]:
        """Each answered question, with the option chosen and its edits; a *settled* one makes none."""
        by_key = {question.key: question for question in self.questions}
        unknown = sorted(set(answers) - set(by_key))
        if unknown:
            msg = f"answers to questions the plan has not got: {unknown}"
            raise ValueError(msg)
        unanswered: list[str] = []
        for question in self.questions:
            choice = answers.get(question.key, question.answer)
            if question.key in settled:
                if choice is not None:
                    question.option(choice)
                continue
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
    held: Collection[MaintainableArtefact | SdmxUrn[object] | str] = (),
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
        held: What the target registry holds before the load, as
            `Applied.expected_for` takes it: each artefact as the registry
            serves it, or its URN. For an FMR target the version rules judge
            against the stable versions among them. ``fmr.version-increment``
            asks about a version short of its step from a held one, which
            needs the held artefact's content, and ``renumber`` and
            ``version.semantic-clash``'s ``bump`` land on versions the
            registry does not hold. ``fmr.lower-version`` asks about a
            version below the latest held in its major. A held version
            with the content FMR judges a step by is the message's own
            from an earlier load: neither rule asks about it, and a move
            lands on it. A URN alone carries no content, so a version
            named by one is never read that way.
            ``fmr.held-version`` asks about every other version the registry does
            not hold of an artefact it holds at a stable version, which an
            append load sends under ``replace``. The agency rule
            counts as declared each agency of a held ``SDMX:AGENCIES``, and
            each agency named by its own URN there; with neither, FMR
            declares ``SDMX`` alone, and every other top-level agency that
            maintains an artefact is declared in the ``SDMX:AGENCIES`` sent.
            Other targets do not read it.

    Returns:
        The plan: its changes, questions and blocked items.

    Raises:
        ValueError: If the policy names a rule no rule asks, or an option that
            rule's questions do not take. A rule that asks nothing of this
            message is fine, so one policy serves every message of a registry.
            Also if a caller's `Rule` claims a built-in rule id, asks a
            question its `Rule.catalogue` does not declare with those options,
            or makes a finding of a kind its entry does not list, or if
            *unnamed* is neither ``"block"`` nor ``"omit"``.
    """
    types = frozenset(annotation_refs)
    names = {key: to_istring(value) for key, value in (agency_names or {}).items()}
    asks = _asks(target)
    entries = {entry.id: entry for entry in rules(target)}
    callers = [finding for rule in target.rules for finding in _checked(rule, msg)]
    declared = _agencies.declared_by_registry(held) if _is_fmr(target) else None
    if unnamed == "omit":
        callers.extend(_described(_agencies.unnamed_omissions(msg, names, _omits(callers), declared), entries))
    elif unnamed != "block":
        error = f"unnamed={unnamed!r}: it takes 'block' or 'omit'"
        raise ValueError(error)
    registry = _fmr.held_versions(held) if _is_fmr(target) else _fmr.Held()
    given = _Inputs(
        target=target,
        annotation_refs=types,
        agency_names=names,
        omitted=_omits(callers),
        registry=registry,
        declared=declared,
    )
    found = _without_omitted(
        [*(finding for rule in _RULES for finding in _described(rule(msg, given), entries)), *callers]
    )
    changes = tuple(_of(found, Change))
    questions = list(_answered(_of(found, Question), policy or {}, asks))
    blocked = list(_of(found, Blocked))
    if _is_fmr(target):
        versions, _ = _projection(changes, questions)
        questions = _fmr.fmr_bumps(msg, questions, versions, registry)
        # A concept scheme is judged on the versions of the codelists its
        # concepts reference, and a DSD or MSD on those of its concepts and
        # codelists, which the answers before each can move.
        for judged in (_fmr.scheme_findings, _fmr.structure_findings):
            versions, omitted = _projection(changes, questions)
            structures = list(_described(judged(msg, versions, omitted, registry), entries))
            questions.extend(_answered(_of(structures, Question), policy or {}, asks))
            blocked.extend(_of(structures, Blocked))
        # A flow is judged on the major of the structure it references, and a
        # provision agreement on its dataflow's or metadataflow's, which the
        # answers before each can move.
        for judge in (_fmr.flow_findings, _fmr.agreement_findings):
            versions, omitted = _projection(changes, questions)
            flows = list(_described(judge(msg, versions, omitted, registry, _movers(questions)), entries))
            questions.extend(_answered(_of(flows, Question), policy or {}, asks))
            blocked.extend(_of(flows, Blocked))
        movers = _movers(questions)
        stable: dict[str, Question] = {}
        # A question with no recommendation makes no edit as the plan stands, and an option of it can
        # move an artefact to a draft. Its referrers are asked about as that option leaves them, and
        # `Plan.settled` settles the question under an answer that keeps the artefact stable.
        for versions, omitted in (_projection(changes, questions), *_destabilised(changes, questions)):
            for judge in (_fmr_stability.findings, _fmr_stability.legacy_findings):
                for found in _described(judge(msg, versions, omitted, movers), entries):
                    stable.setdefault(found.key, found)
        questions.extend(_answered(stable.values(), policy or {}, asks))
        # Judged last, on the version every answer before it leaves each artefact at.
        versions, omitted = _projection(changes, questions)
        new = _described(_fmr_held.findings(msg, versions, omitted, registry, _movers(questions)), entries)
        questions.extend(_answered(new, policy or {}, asks))
    return Plan(
        target=target,
        changes=changes,
        questions=tuple(questions),
        blocked=tuple(blocked),
        annotation_refs=types,
        msg=msg,
        policy=dict(policy or {}),
        agency_names=names,
        unnamed=unnamed,
        held=held,
    )


def _fates(
    msg: StructureMessage,
    sources: Sequence[_Source],
    omitted: Collection[str],
    adds: Sequence[Add],
    moves: Mapping[SdmxUrn[object], SdmxUrn[object]],
    follows: Mapping[str, str],
    unmade: Mapping[str, str],
) -> dict[str, Fate]:
    """A `Fate` for each artefact of *msg*, then for each of *adds* it did not hold, then for each of *unmade*.

    The findings behind an artefact are those about it (`Change.urn`,
    `Question.urn`) and those with an edit of it. An artefact of *follows*,
    left out for the artefact it references there, has the finding that left
    that one out behind it too, and gives the reference as its reason. So
    does an added artefact of *unmade*, which is omitted.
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
        if text in follows:
            root = _root(behind, follows, text)
            reason = f"it references {follows[text]}, which is left out"
            by = attrs.evolve(root, reason=reason) if root is not None else None
            fates[text] = _fate(text, "omitted", None, [*found, *([root] if root is not None else [])], by)
        elif text in omitted:
            fates[text] = _fate(text, "omitted", None, found, _by(found, Omit, text))
        else:
            fates[text] = _fate(text, "migrated", str(moves.get(held, held)), found, None)
    for add in adds:
        text = str(add.urn)
        if text not in fates:
            found = behind.get(text, [])
            fates[text] = _fate(text, "added", str(moves.get(add.urn, add.urn)), found, _by(found, Add, text))
    through = {**follows, **unmade}
    for text, referenced in unmade.items():
        found = behind.get(text, [])
        root = _root(behind, through, text)
        by = attrs.evolve(root, reason=f"it references {referenced}, which is left out") if root is not None else None
        fates[text] = _fate(text, "omitted", None, [*found, *([root] if root is not None else [])], by)
    return fates


def _root(behind: Mapping[str, Sequence[_Source]], follows: Mapping[str, str], urn: str) -> _Source | None:
    """The finding whose `Omit` *urn* follows out, through the artefacts of *follows* between them."""
    while urn in follows:
        urn = follows[urn]
    return _by(behind.get(urn, []), Omit, urn)


def _verdicts(
    question: Question, option: Option, result: Mapping[str, str], *, refusing: bool = True
) -> Iterator[Expected]:
    """What *option* expects the target to refuse or hold, by URN in the result *result* maps to.

    With *refusing* false it gives no refusal.
    """
    for urn in option.refuses if refusing else ():
        if urn in result:
            yield Expected(urn=result[urn], verdict="refused", rule=question.rule, reason=option.consequence)
    if option.held_id is not None and question.urn in result:
        new = result[question.urn]
        held = str(attrs.evolve(SdmxUrn.parse(new), id=option.held_id))
        yield Expected(urn=new, verdict="held", rule=question.rule, reason=option.consequence, held=held)


def _option(question: Question, choice: str | None) -> Option | None:
    """The option *choice* names, or for an open question the one option with no edits, if it has one."""
    if choice is not None:
        return question.option(choice)
    as_sent = [option for option in question.options if not option.edits]
    return as_sent[0] if len(as_sent) == 1 else None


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
    neither makes no edit, as `apply` with ``partial=True`` makes none. An
    artefact that follows another out (`Omit.referrers`) counts as kept, so
    the plan asks about it and another answer can keep it; `Plan.settled`
    settles its questions when the answers leave it out.
    """
    edits: list[Edit] = [edit for change in changes for edit in change.edits]
    for question in questions:
        choice = question.answer or question.recommended
        if choice is not None:
            edits.extend(question.option(choice).edits)
    return _versions_and_omitted(None, edits)


def _destabilised(
    changes: Iterable[Change], questions: Iterable[Question]
) -> Iterator[tuple[dict[str, str], frozenset[str]]]:
    """The plan as it stands with each open question that recommends nothing at an option that moves to a draft.

    Each projection takes one such option from every one of those questions:
    the first of each, then the second of each that has one, and so on.
    """
    listed = list(questions)
    moving = [
        [
            option
            for option in question.options
            if any(isinstance(edit, Move) and _fmr_stability.unstable(edit.new.version) for edit in option.edits)
        ]
        for question in listed
        if question.answer is None and question.recommended is None
    ]
    base: list[Edit] = [edit for change in changes for edit in change.edits]
    for question in listed:
        choice = question.answer or question.recommended
        if choice is not None:
            base.extend(question.option(choice).edits)
    for index in range(max((len(options) for options in moving), default=0)):
        taken = [edit for options in moving if index < len(options) for edit in options[index].edits]
        yield _versions_and_omitted(None, [*base, *taken])


type _Stage = Literal["flow", "agreement", "stability", "held"]


def _stage(question: Question) -> _Stage | None:
    """Where `Plan.settled` judges *question* again, or None for a question judged on the message alone."""
    if question.rule in _fmr_stability.RULES:
        return "stability"
    if question.rule == _fmr_held.RULE:
        return "held"
    if question.rule == "fmr.version-increment":
        match SdmxUrn.parse(question.urn).artefact_class:
            case "Dataflow" | "Metadataflow":
                return "flow"
            case "ProvisionAgreement" | "MetadataProvisionAgreement":
                return "agreement"
            case _:
                return None
    return None


type _Standing = Callable[[StructureMessage, Mapping[str, str], Collection[str], _fmr.Held], frozenset[str]]


def _asked(
    judge: Callable[[StructureMessage, Mapping[str, str], Collection[str], _fmr.Held], Iterable[object]],
) -> _Standing:
    """The keys of the questions *judge* asks of a message at the versions, omissions and held versions given."""

    def asked(
        msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str], registry: _fmr.Held
    ) -> frozenset[str]:
        return frozenset(found.key for found in judge(msg, versions, omitted, registry) if isinstance(found, Question))

    return asked


def _stability(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str], _registry: _fmr.Held
) -> frozenset[str]:
    return _fmr_stability.standing(msg, versions, omitted)


#: Each stage `Plan.settled` judges, in the order `plan` asks them, with the keys it would ask.
_STAGES: tuple[tuple[_Stage, _Standing], ...] = (
    ("flow", _asked(_fmr.flow_findings)),
    ("agreement", _asked(_fmr.agreement_findings)),
    ("stability", _stability),
    ("held", _asked(_fmr_held.findings)),
)


def _movers(questions: Iterable[Question]) -> dict[str, list[str]]:
    """Each artefact's URN, as text, to the keys of the *questions* with an option that moves or leaves it out."""
    found: dict[str, list[str]] = {}
    for question in questions:
        for option in question.options:
            for edit in option.edits:
                match edit:
                    case Move(old=urn) | Omit(urn=urn):
                        keys = found.setdefault(str(urn), [])
                        if question.key not in keys:
                            keys.append(question.key)
                    case _:
                        pass
    return found


def _versions_and_omitted(msg: StructureMessage | None, edits: Iterable[Edit]) -> tuple[dict[str, str], frozenset[str]]:
    """Each artefact *edits* move, by URN as text, to its version, and the URNs, as text, they leave out.

    With *msg*, the artefacts of it that follow one out (`Omit.referrers`) are left out too.
    """
    listed = list(edits)
    omitted = frozenset(str(edit.urn) for edit in listed if isinstance(edit, Omit) and edit.by is None)
    if msg is not None:
        omitted |= frozenset(_following(msg, listed))
    moves = _composed([edit for edit in listed if isinstance(edit, Move)])
    _redirect(moves, listed)
    return {str(old): new.version for old, new in moves.items()}, omitted


def _following(msg: StructureMessage, edits: Iterable[Edit]) -> dict[str, str]:
    """Each artefact of *msg* an `Omit` with `Omit.referrers` takes out with its own, to the URN it references.

    The artefact referenced is one such an `Omit` names or another artefact
    that follows one out.
    """
    named = [str(edit.urn) for edit in edits if isinstance(edit, Omit) and edit.referrers]
    return _omit.referrers(msg, dict.fromkeys(named)) if named else {}


def _left_out(msg: StructureMessage, edits: Iterable[Edit]) -> tuple[frozenset[str], dict[str, str]]:
    """The URNs, as text, *edits* leave out of *msg*, and of those each that follows another out, to that one."""
    listed = list(edits)
    follows = _following(msg, listed)
    return frozenset(str(edit.urn) for edit in listed if isinstance(edit, Omit)) | frozenset(follows), follows


def _unmade(
    msg: StructureMessage, adds: Sequence[Add], edits: Iterable[Edit], follows: Mapping[str, str]
) -> dict[str, str]:
    """Each of *adds* that references an artefact left out with its referrers, to the URN it references.

    An added artefact *msg* does not hold, such as a `HierarchyAssociation`,
    is a referrer no rule could ask about, so it goes with what it
    references: an artefact an `Omit` with `Omit.referrers` names, one of
    *follows*, or another added artefact that goes. An `Add` that replaces an
    artefact of *msg* is made or left out as that artefact is.
    """
    held = {str(artefact_urn(artefact)) for artefact in msg.all_artefacts()}
    new = [add.artefact for add in adds if str(add.urn) not in held]
    gone = [str(edit.urn) for edit in edits if isinstance(edit, Omit) and edit.referrers]
    if not new or not gone:
        return {}
    return _omit.referrers(_with_added(StructureMessage(), new), dict.fromkeys([*gone, *follows]))


def _redirect(moves: dict[SdmxUrn[object], SdmxUrn[object]], edits: Iterable[Edit]) -> None:
    """Map each artefact an `Omit` leaves out in favour of `Omit.by` to that version, after its own move."""
    for edit in edits:
        if isinstance(edit, Omit) and (by := edit.by) is not None:
            moves[edit.urn] = moves.get(by, by)


type _Pairs = Iterable[tuple[SdmxUrn[object], SdmxUrn[object]]]

_UNSTABLE = "a final artefact that references a draft or a major-0 version"
_LEGACY = "a semantic version that references a two-part version"


def _check_references(
    refused: _Pairs, moves: Mapping[SdmxUrn[object], SdmxUrn[object]], open_or_kept: Iterable[str], wording: str
) -> None:
    """Refuse each of *refused*, a referrer and what it references, that no question left as it is.

    Raises:
        ValueError: Naming each such reference, when answers given to `apply`
            make one the plan did not ask about.
    """
    allowed = set()
    for urn in open_or_kept:
        parsed = SdmxUrn.parse(urn)
        allowed.add(str(moves.get(parsed, parsed)))
    unasked = [(r, t) for r, t in refused if str(r) not in allowed]
    if unasked:
        shown = "; ".join(
            f"{r.agency}:{r.id}({r.version}) references {t.agency}:{t.id}({t.version})" for r, t in unasked[:3]
        )
        more = f" and {len(unasked) - 3} more" if len(unasked) > 3 else ""
        msg = (
            f"FMR refuses {wording}: {shown}{more}. "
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
#: The built-in rules every plan can produce, in the order it runs them.
_CATALOGUE: tuple[RuleEntry, ...] = (
    *_versions.CATALOGUE,
    *_structure.CATALOGUE,
    *_hierarchies.CATALOGUE,
    *_agencies.CATALOGUE,
)

#: The built-in rules a plan for an FMR target adds, in the order it runs them.
_FMR_CATALOGUE: tuple[RuleEntry, ...] = (
    *_fmr.CATALOGUE,
    *_fmr_constraints.CATALOGUE,
    *_fmr_metadata.CATALOGUE,
    *_fmr_time.CATALOGUE,
    *_fmr_details.CATALOGUE,
    *_fmr_refusals.CATALOGUE,
    *_fmr_stability.CATALOGUE,
    *_fmr_held.CATALOGUE,
    *_fmr_append.CATALOGUE,
    *_fmr_replace.CATALOGUE,
    *_fmr_resend.CATALOGUE,
    *_agencies.FMR_CATALOGUE,
)

#: Each built-in rule that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked((*_CATALOGUE, *_FMR_CATALOGUE))

#: Every built-in rule id.
_BUILT_IN = frozenset(entry.id for entry in (*_CATALOGUE, *_FMR_CATALOGUE))


def rules(target: Target) -> tuple[RuleEntry, ...]:
    """The rules a plan against *target* can produce: the built-in ones, then each caller's rule's entries.

    A rule of an FMR target's registry is listed only for an FMR target. A
    caller's rule lists the entries its `Rule.catalogue` holds, each id once:
    two `omit` rules declare ``artefact.omitted`` alike.

    Example:
        for entry in sl.migration.rules(sl.migration.Target.fmr("12.5.0")):
            print(entry.id, entry.title, list(entry.options))

    Args:
        target: What the plan moves a message to.

    Returns:
        One entry per rule id, in the order the plan runs the rules.

    Raises:
        ValueError: If a caller's rule declares a built-in rule id, or two of
            them declare one id differently.
    """
    callers: dict[str, RuleEntry] = {}
    for rule in target.rules:
        for entry in rule.catalogue:
            if entry.id in _BUILT_IN:
                msg = f"a caller's rule cannot declare {entry.id!r}, which is a built-in rule"
                raise ValueError(msg)
            if callers.setdefault(entry.id, entry) != entry:
                msg = f"two of the target's rules declare {entry.id!r} differently"
                raise ValueError(msg)
    return (*_CATALOGUE, *(_FMR_CATALOGUE if _is_fmr(target) else ()), *callers.values())


def _asks(target: Target) -> dict[str, tuple[str, ...]]:
    """Every rule the plan for *target* can ask: the built-in ones and the caller's."""
    return {**QUESTIONS, **asked(rules(target))}


def _kind(finding: _Finding) -> FindingKind:
    match finding:
        case Change():
            return "change"
        case Question():
            return "question"
        case Blocked():
            return "blocked"


def _described[F: _Finding](findings: Iterable[F], entries: Mapping[str, RuleEntry]) -> Iterator[F]:
    """A built-in rule's *findings*, each checked against its catalogue entry.

    A question may offer fewer options than the entry lists, as one leaves
    out an option it cannot build.

    Raises:
        RuntimeError: If a finding's rule has no entry, the entry does not
            list its kind, or a question offers an option the entry does not
            list: the catalogue `rules` lists has fallen behind the rule.
    """
    for finding in findings:
        entry = entries.get(finding.rule)
        kind = _kind(finding)
        if entry is None or kind not in entry.produces:
            msg = f"{finding.rule!r} made a {kind}, which its catalogue entry does not list"
            raise RuntimeError(msg)
        if isinstance(finding, Question):
            unlisted = [option.id for option in finding.options if option.id not in entry.options]
            if unlisted:
                msg = f"{finding.rule!r} offered {unlisted}, which its catalogue entry does not list"
                raise RuntimeError(msg)
        yield finding


def _checked(rule: Rule, message: StructureMessage) -> Iterator[_Finding]:
    """A caller's rule's findings, refusing a question it did not declare, and a finding its entry does not list."""
    entries = {entry.id: entry for entry in rule.catalogue}
    for finding in rule.find(message):
        entry = entries.get(finding.rule)
        if entry is not None and _kind(finding) not in entry.produces:
            msg = f"{finding.rule!r}: a caller's rule made a {_kind(finding)}, which its catalogue= entry does not list"
            raise ValueError(msg)
        if isinstance(finding, Question):
            offered = [option.id for option in finding.options]
            declared = rule.questions.get(finding.rule)
            if declared is None or set(declared) != set(offered):
                msg = (
                    f"{finding.key}: a caller's rule asked {finding.rule!r} with options {offered}, "
                    f"and its catalogue= declares {list(declared) if declared is not None else 'no such rule'}"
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


def _without(msg: StructureMessage, omitted: Collection[str]) -> StructureMessage:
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
            reads = MESSAGE_TRANSFORMS.get(name)
            if reads is not None:
                new = reads(new, msg) if isinstance(new, DataConstraint) else new
            elif isinstance(new, SupportsUrn):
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
