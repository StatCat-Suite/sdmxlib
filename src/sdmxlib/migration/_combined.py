"""Several sources' migrated messages as one load.

FMR refuses a stable version lower than the highest it holds of the artefact
in the same major, under append and under replace. Two sources that hold one
artefact at different versions can then load in neither order when each
holds a version below one of the other's. Within one load the order is
right: `submission_order` sends the versions of an artefact in ascending
order, and `expected_for` judges each against the ones before it. `combine`
makes that one load from the `Applied` of each source, and each source keeps
its own plan, answers and fates.

A version's step is judged again where the sources meet. A source's plan
judged each version against the versions of its own message, and in the
combined load the version before it may be another source's. So an artefact
whose versions no one source holds all of is judged version by version
against the versions of every source, as `_fmr_replace` judges a version
against the ones a registry holds (``fmr.version-increment``). An artefact
one source holds every version of keeps that source's verdicts.

An agency scheme several sources hold is joined into one that declares the
agencies of each. A source that holds no declaration of an agency it needs
gets one from the agency rule, named from ``agency_names`` and nothing more
(`Applied._declared`). That declaration states nothing the source holds, so
it gives way to the declaration of a source that holds the agency, and a
scheme the rule added whole gives way to a scheme a source holds. Two
declarations of one kind that differ are a conflict: two sources' own, or
two names given in ``agency_names``.
"""

from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import _fmr, _fmr_replace, _omit
from sdmxlib.migration._agencies import ROOT_KEPT
from sdmxlib.migration._applied import Applied, expected_for
from sdmxlib.migration._fmr_resend import reordered
from sdmxlib.migration._types import Change, Expected, Target
from sdmxlib.migration._written import written
from sdmxlib.model._order import submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.diff import diff
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import Agency, AgencyScheme
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

#: An artefact across its versions, as FMR holds it: class, agency, upper-cased id.
type _Family = tuple[str, str, str]


@frozen
class Combined:
    """The result of `combine`: the migrated messages of several sources, as one load.

    Attributes:
        message: Every artefact of the sources' messages, each URN once, in
            the order of the sources. An agency scheme several sources hold
            declares the agencies of each.
        target: The target every source was migrated for.
        sources: The `Applied` combined, in the order given. Each keeps its
            own `Applied.fates`, `Applied.moves` and `Applied.moved`.
        origins: For each URN of `message`, as text, the indexes in
            `sources` of the ones whose message holds it.
        expected: What the target registry is expected to do with each
            artefact of `message`, by its URN, when the whole message is
            loaded under ``replace``, one artefact at a time, as
            `Applied.expected` says it for one source.
        replaces: The `Applied.replaces` of every source, each URN once.
            `FmrRegistry.submit` and `expected_for` take it as ``replace=``.
    """

    message: StructureMessage
    target: Target
    sources: tuple[Applied, ...] = field(converter=tuple)
    origins: Mapping[str, tuple[int, ...]] = field(converter=dict)
    expected: Mapping[str, Expected] = field(converter=dict)
    replaces: tuple[str, ...] = field(default=(), converter=tuple)
    #: `expected` before the refusals for a reference to an artefact every source that held it left out.
    _resolved: Mapping[str, Expected] | None = field(default=None, alias="resolved", repr=False, eq=False)
    #: `_resolved` before the refusals of a version for its step from another version of `message`.
    _unjudged: Mapping[str, Expected] | None = field(default=None, alias="unjudged", repr=False, eq=False)
    #: The URN, as text, of each artefact a source left out that `message` does not hold.
    _gone: frozenset[str] = field(default=frozenset(), alias="gone", converter=frozenset, repr=False, eq=False)
    #: Each artefact of `message`, by its URN as text.
    _held: dict[str, MaintainableArtefact] = field(init=False, repr=False, eq=False)

    def __attrs_post_init__(self) -> None:
        """Index the message's artefacts by URN."""
        held = {str(artefact_urn(artefact)): artefact for artefact in self.message.all_artefacts()}
        object.__setattr__(self, "_held", held)

    def written(self, urn: SdmxUrn[object] | str) -> MaintainableArtefact | None:
        """The artefact of `message` under *urn* as the target's format carries it, as `Applied.written` gives it.

        Args:
            urn: The URN of an artefact of `message`.

        Returns:
            The artefact as written, or None when the format has no place
            for one of its class.

        Raises:
            ValueError: If `message` holds no artefact under *urn*.
        """
        artefact = self._held.get(str(urn))
        if artefact is None:
            msg = f"{urn}: the message holds no such artefact"
            raise ValueError(msg)
        return written(artefact, self.target)

    def expected_for(
        self,
        *,
        action: Literal["replace", "append"],
        held: Collection[SdmxUrn[object] | str | MaintainableArtefact] = (),
        only: Collection[SdmxUrn[object] | str] | None = None,
        granularity: Literal["artefact", "message"] = "artefact",
        replace: Collection[SdmxUrn[object] | str] = (),
    ) -> dict[str, Expected]:
        """What the target registry is expected to do with each artefact sent under *action*.

        The answer is `Applied.expected_for`'s, over `message`: a reference
        resolves to an artefact of any source, and a version is judged
        against the versions of every source that are accepted before it in
        the load.

        Example:
            together = sl.migration.combine(applied_a, applied_b)
            expected = together.expected_for(action="append", held=held, replace=together.replaces)
            report = fmr.submit(together.message, target=together.target, action="append", replace=together.replaces)

        Args:
            action: The action the load submits with.
            held: What the registry holds before the load: each artefact as
                the registry serves it, or its URN.
            only: The artefacts sent, by URN; None for every one.
            granularity: ``"artefact"``, one POST each in submission order,
                or ``"message"``.
            replace: The artefacts an append load sends under ``replace``,
                by URN: `replaces`.

        Returns:
            An `Expected` for each artefact sent, by its URN in `message`, in
            the order sent.

        Raises:
            ValueError: If *only* or *replace* names an artefact `message`
                does not hold, or *replace* is given with an *action* other
                than ``"append"`` or with ``granularity="message"``.
        """
        return expected_for(
            self.message,
            self.expected,
            resolved=self._resolved,
            unjudged=self._unjudged,
            gone=self._gone,
            target=self.target,
            action=action,
            held=held,
            only=only,
            granularity=granularity,
            replace=replace,
        )


def combine(*applied: Applied) -> Combined:
    """The migrated messages of several sources as one load, for the target they share.

    Sources that hold one artefact at different versions load together
    where they cannot load one after the other: FMR refuses a stable version
    lower than the highest it holds in the same major, and one load sends
    the versions of an artefact in ascending order.

    An artefact several sources hold under one URN is sent once when each
    holds the same content, as `Applied.written` gives it. An agency scheme
    several sources hold declares the agencies of each. An agency `plan`
    declared for a source from ``agency_names``, since the source held no
    declaration of it, is taken from a source that holds one; so are the
    fields of a scheme `plan` added whole. An artefact one source left out
    and another holds is sent from the other.

    Example:
        together = sl.migration.combine(plan_a.apply(answers_a), plan_b.apply(answers_b))
        expected = together.expected_for(action="append", held=held, replace=together.replaces)
        report = fmr.submit(together.message, target=together.target, action="append", replace=together.replaces)

    Args:
        *applied: The result of each source's `Plan.apply`.

    Returns:
        The combined load. `Combined.sources` holds *applied*, and
        `Combined.origins` the sources each artefact came from.

    Raises:
        ValueError: If no `Applied` is given; if two have different targets;
            if two sources hold one URN with different content; if two
            hold one agency of an agency scheme, or the scheme's own
            fields, differently, or ``agency_names`` gave two of them
            different names for one agency; or if,
            for an FMR target, two sources hold URNs that differ only in
            case, which FMR holds as one. The message names every such URN
            and where the sources differ.
    """
    if not applied:
        msg = "combine takes at least one Applied"
        raise ValueError(msg)
    target = applied[0].target
    other = next((index for index, source in enumerate(applied) if source.target != target), None)
    if other is not None:
        msg = f"the Applied combined share one target, and source {other} has another than source 0"
        raise ValueError(msg)
    fmr = target.registry is not None and target.registry.startswith("fmr-")
    kept, origins = _union(applied, target, same_case=fmr)
    message = StructureMessage.containing(*kept.values())
    left_out = {fate.urn for source in applied for fate in source.fates.values() if fate.kind == "omitted"}
    gone = left_out - set(kept)
    replaces = tuple(dict.fromkeys(urn for source in applied for urn in source.replaces))
    if not fmr:
        expected = _following(message, _layer(message, applied, lambda source: source.expected))
        return Combined(
            message=message, target=target, sources=applied, origins=origins, expected=expected, replaces=replaces
        )
    unjudged = _following(message, _layer(message, applied, _unjudged))
    resolved = _following(message, _stepped(message, unjudged, applied, origins))
    return Combined(
        message=message,
        target=target,
        sources=applied,
        origins=origins,
        expected=_omit.unresolved(message, resolved, gone),
        replaces=replaces,
        resolved=resolved,
        unjudged=unjudged,
        gone=gone,
    )


def _union(
    applied: Sequence[Applied], target: Target, *, same_case: bool
) -> tuple[dict[str, MaintainableArtefact], dict[str, tuple[int, ...]]]:
    """Each artefact of the sources' messages once, by URN, and the sources that hold each.

    Raises:
        ValueError: If the sources differ on an artefact, naming each.
    """
    kept: dict[str, MaintainableArtefact] = {}
    schemes: dict[str, _Declaring] = {}
    holders: dict[str, list[int]] = {}
    clashes: dict[str, str] = {}
    for index, source in enumerate(applied):
        for artefact in source.message.all_artefacts():
            urn = str(artefact_urn(artefact))
            holders.setdefault(urn, []).append(index)
            first = kept.get(urn)
            if isinstance(artefact, AgencyScheme):
                declaring = _Declaring.of(artefact, source)
                joined, where = (declaring, None) if urn not in schemes else schemes[urn].joined(declaring)
                schemes[urn], kept[urn] = joined, joined.scheme
                if first is None:
                    continue
            elif first is None:
                kept[urn] = artefact
                continue
            else:
                where = _differs(first, artefact, target)
            if where is not None:
                clashes.setdefault(urn, f"sources {holders[urn][0]} and {index} differ at {where}")
    if same_case:
        clashes.update(_case_clashes(holders))
    if clashes:
        listed = "; ".join(f"{urn}: {why}" for urn, why in clashes.items())
        msg = f"the sources differ on {len(clashes)} artefact(s), and combine chooses none: {listed}"
        raise ValueError(msg)
    return kept, {urn: tuple(indexes) for urn, indexes in holders.items()}


def _differs(first: MaintainableArtefact, other: MaintainableArtefact, target: Target) -> str | None:
    """Where *other* differs from *first* as *target*'s format carries them, as paths; None when they are one.

    A difference is what FMR counts as other content in a version it holds:
    a path of `sl.diff`, or an item list in another order.
    """
    one, two = written(first, target), written(other, target)
    if one is None or two is None:
        # The format has no place for the class, so nothing is sent for either.
        return None
    paths = list(diff(one, two, ids=True))
    if paths:
        more = f" and {len(paths) - 3} more" if len(paths) > 3 else ""
        return ", ".join(paths[:3]) + more
    return reordered(one, two)


@frozen
class _Declaring:
    """An agency scheme as one source, or several joined, declare it.

    Attributes:
        scheme: The scheme.
        made_up: The ids of its agencies the agency rule declared from
            ``agency_names``, which no source so far holds.
        added: Whether the agency rule added the scheme whole, for every
            source so far.
    """

    scheme: AgencyScheme
    made_up: frozenset[str]
    added: bool

    @classmethod
    def of(cls, scheme: AgencyScheme, source: Applied) -> _Declaring:
        """*scheme* as *source*'s message holds it."""
        urn = str(artefact_urn(scheme))
        fate = source.fates.get(urn)
        return cls(scheme, source._declared.get(urn, frozenset()), fate is not None and fate.kind == "added")

    def joined(self, other: _Declaring) -> tuple[_Declaring, str | None]:
        """This scheme with each agency of *other* it lacks, and where the two differ on what both state.

        `FmrRegistry.submit` adds a scheme's agencies to the one the
        registry holds, so two sources' schemes are one scheme declaring
        both sets. An agency one holds and the other made up is the one
        held, and so are the scheme's own fields. An agency both hold, or
        both made up, has to be the same in each, and so do the fields of
        two schemes both held, or both added.
        """
        # A scheme a source holds states its own fields, and one the rule added does not.
        base, rest = (other, self) if self.added and not other.added else (self, other)
        ids = list(dict.fromkeys([*base.scheme.agencies.ids(), *rest.scheme.agencies.ids()]))
        chosen = [base._preferred(rest, agency) for agency in ids]
        # The same scheme as the other source would state it, wherever both state a thing.
        counter = [rest._preferred(base, agency) for agency in ids]
        fields = base.scheme if base.added != rest.added else rest.scheme
        union = attrs.evolve(base.scheme, agencies=chosen)
        paths = list(diff(union, attrs.evolve(fields, agencies=counter), ids=True))
        mine, theirs = set(self.scheme.agencies.ids()), set(other.scheme.agencies.ids())
        made_up = frozenset(
            agency
            for agency in ids
            if (agency not in mine or agency in self.made_up) and (agency not in theirs or agency in other.made_up)
        )
        return _Declaring(union, made_up, self.added and other.added), ", ".join(paths[:3]) or None

    def _preferred(self, other: _Declaring, agency: str) -> Agency:
        """The declaration of *agency* this scheme stands by: its own, unless it made it up and *other* holds one."""
        own, theirs = self.scheme.agencies.get(agency), other.scheme.agencies.get(agency)
        gives_way = agency in self.made_up and agency not in other.made_up
        if theirs is not None and (own is None or gives_way):
            return theirs
        if own is None:
            msg = f"neither scheme declares {agency}"
            raise KeyError(msg)
        return own


def _case_clashes(holders: Mapping[str, Sequence[int]]) -> dict[str, str]:
    """Each URN that differs only in case from one no source holds it beside.

    One source's plan asks about its own (``fmr.id-case``), so only URNs of
    different sources are named.
    """
    spelled: dict[str, list[str]] = {}
    for urn in holders:
        spelled.setdefault(urn.upper(), []).append(urn)
    clashes: dict[str, str] = {}
    for urns in spelled.values():
        together = set.intersection(*(set(holders[urn]) for urn in urns))
        if len(urns) > 1 and not together:
            for urn in urns[1:]:
                clashes[urn] = f"FMR holds an id upper-cased, so it is the artefact {urns[0]} of another source"
    return clashes


def _unjudged(source: Applied) -> Mapping[str, Expected]:
    """What the registry does with each artefact of *source*, less the refusals of a version for its step."""
    return source._unjudged if source._unjudged is not None else source.expected


def _layer(
    message: StructureMessage, applied: Sequence[Applied], pick: Callable[[Applied], Mapping[str, Expected]]
) -> dict[str, Expected]:
    """One `Expected` per artefact of *message*, from what *pick* gives of each source that holds it.

    A refusal by any source stands. Otherwise the verdict is the first
    source's, with the read-back changes of every source, each once. An
    agency scheme expects no ``fmr.root-agencies-kept`` change for an agency
    another source's scheme sends.
    """
    found: dict[str, list[Expected]] = {}
    for source in applied:
        for urn, expected in pick(source).items():
            found.setdefault(urn, []).append(expected)
    sent: dict[str, set[object]] = {
        str(artefact_urn(scheme)): set(scheme.agencies.ids()) for scheme in message.agency_schemes
    }
    layer: dict[str, Expected] = {}
    for artefact in message.all_artefacts():
        urn = str(artefact_urn(artefact))
        given = found.get(urn, [Expected(urn=urn, verdict="accepted")])
        refused = next((expected for expected in given if expected.verdict == "refused"), None)
        if refused is not None:
            layer[urn] = refused
            continue
        read_back: list[Change] = []
        for change in (change for expected in given for change in expected.read_back):
            kept_and_sent = change.rule == ROOT_KEPT and change.after in sent.get(urn, set())
            if change not in read_back and not kept_and_sent:
                read_back.append(change)
        layer[urn] = attrs.evolve(given[0], read_back=read_back)
    return layer


def _following(message: StructureMessage, found: Mapping[str, Expected]) -> dict[str, Expected]:
    """*found*, with each accepted artefact that references a refused one refused, naming it.

    A source's `Applied.expected` has these for its own message, and here a
    referrer may be one source's and the refused artefact another's.
    """
    refused = [urn for urn, expected in found.items() if expected.verdict == "refused"]
    result = dict(found)
    for referrer, referenced in _omit.referrers(message, refused).items():
        if result[referrer].verdict == "accepted":
            reason = f"it references {referenced}, which the target refuses"
            result[referrer] = Expected(urn=referrer, verdict="refused", reason=reason, follows=referenced)
    return result


def _stepped(
    message: StructureMessage,
    unjudged: Mapping[str, Expected],
    applied: Sequence[Applied],
    origins: Mapping[str, Sequence[int]],
) -> dict[str, Expected]:
    """*unjudged*, with each version short of its step from the version before it in *message* refused.

    An artefact one source holds every version of keeps that source's
    refusals. The versions of any other are judged in the order sent, each
    against the highest accepted before it, from whichever source.
    """
    whole: dict[_Family, set[int]] = {}
    for urn, indexes in origins.items():
        family = _family(urn)
        whole[family] = whole[family] & set(indexes) if family in whole else set(indexes)
    shapes = _fmr.stable_shapes(message)
    below: dict[_Family, list[_fmr._Final]] = {}
    found: dict[str, Expected] = {}
    for artefact in submission_order(message):
        urn = str(artefact_urn(artefact))
        first = unjudged[urn]
        found[urn] = first
        if first.verdict == "refused":
            continue
        family = _family(urn)
        if whole[family]:
            own = next(_own_refusals(urn, (applied[index] for index in sorted(whole[family]))), None)
            found[urn] = own or first
            continue
        sent = shapes.get(urn)
        short = _fmr_replace.short(first, sent, below.get(family, ()))
        if short is not None:
            found[urn] = next(_own_refusals(urn, applied), short)
        elif sent is not None:
            below.setdefault(family, []).append(sent)
    return {urn: found[urn] for urn in unjudged}


def _own_refusals(urn: str, sources: Iterable[Applied]) -> Iterator[Expected]:
    """Each refusal of *urn* for its step that one of *sources* expects of its own message."""
    for source in sources:
        resolved = source._resolved
        own = None if resolved is None else resolved.get(urn)
        if own is not None and own.verdict == "refused" and own.rule == _fmr_replace.INCREMENT:
            yield own


def _family(urn: str) -> _Family:
    name = SdmxUrn.parse(urn)
    return (name.artefact_class, name.agency, name.id.upper())
