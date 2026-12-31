"""The result of `Plan.apply`."""

from collections.abc import Collection, Mapping
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import _fmr_append, _fmr_replace, _omit
from sdmxlib.migration._agencies import ROOT_KEPT, root_agencies_kept
from sdmxlib.migration._types import Expected, Fate, Target
from sdmxlib.migration._written import written
from sdmxlib.model._items import resolve_item
from sdmxlib.model._order import submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn


def check_replace(replace: Collection[str], *, action: str, granularity: str) -> None:
    """Refuse *replace* for a load that cannot send some artefacts under another action.

    Raises:
        ValueError: If *replace* names an artefact and *action* is not
            ``"append"``, or *granularity* is ``"message"``.
    """
    if not replace:
        return
    if action != "append":
        msg = f"replace= names the artefacts an append load sends under replace; action={action!r} takes none"
        raise ValueError(msg)
    if granularity == "message":
        msg = 'replace= sends each artefact under its own action, so it takes granularity="artefact"'
        raise ValueError(msg)


@frozen
class Applied:
    """The result of `Plan.apply`: the migrated message, and the fate of every artefact.

    Attributes:
        message: The migrated message.
        fates: A `Fate` for each artefact of the source message, in its
            order, then for each one sdmxlib added, then for each one it
            would have added had what it references not been left out, by
            `Fate.urn`.
        expected: What the target registry is expected to do with each
            artefact of `message`, by its URN there, when the whole message
            is loaded under ``replace``, one artefact at a time.
            `expected_for` answers for ``append``, and for a load sent as
            one message.
        target: The target the message was migrated for. Its format is the
            one `written` writes, and its `Target.registry` is the registry
            the expectations are for.
        replaces: The URN in `message` of each artefact whose
            ``fmr.held-version`` question was answered ``replace``: a new
            version of an artefact the registry holds, which an append load
            sends under ``replace``. `FmrRegistry.submit` and `expected_for`
            take it as ``replace=``.
    """

    message: StructureMessage
    fates: Mapping[str, Fate] = field(converter=dict)
    expected: Mapping[str, Expected] = field(converter=dict)
    target: Target
    replaces: tuple[str, ...] = field(default=(), converter=tuple)
    #: `expected` before the refusals for a reference to an artefact the plan left out.
    _resolved: Mapping[str, Expected] | None = field(default=None, alias="resolved", repr=False, eq=False)
    #: `_resolved` before the refusals of a version for its step from another version of `message`.
    _unjudged: Mapping[str, Expected] | None = field(default=None, alias="unjudged", repr=False, eq=False)
    #: The URN, as text, of each artefact sdmxlib would have added and left out, which the source did not hold.
    _unmade: frozenset[str] = field(default=frozenset(), alias="unmade", converter=frozenset, repr=False, eq=False)
    #: For each agency scheme of `message` sdmxlib added or extended, by URN, the ids of the agencies it
    #: declared from ``agency_names``, which the source did not hold.
    _declared: Mapping[str, frozenset[str]] = field(
        factory=dict, alias="declared", converter=dict, repr=False, eq=False
    )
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
        if fate is None or fate.kind == "added" or fate.urn in self._unmade:
            msg = f"{urn}: the source message did not hold {owner}"
            raise ValueError(msg)
        if fate.new_urn is None:
            return None
        new = SdmxUrn.parse(fate.new_urn)
        moved = attrs.evolve(parsed, agency=new.agency, id=new.id, version=new.version)
        if moved.item_id is not None and resolve_item(self._held, moved) is None:
            return None
        return str(moved)

    def written(self, urn: SdmxUrn[object] | str) -> MaintainableArtefact | None:
        """The artefact of `message` under *urn* as the target's format carries it.

        The artefact is written alone for `target`, as `FmrRegistry.submit`
        sends it, and read again. A format leaves out what it has no place
        for, such as a metadata structure's targets in SDMX 3.0
        (``msd.target-layer``), so this is the artefact a registry is sent:
        the one to compare with what the registry holds.

        Example:
            sent = applied.written(urn)
            served = fmr.get(urn)
            unexpected = [p for p in sl.diff(sent, served, ids=True) if not applied.expected[urn].covers(p)]

        Args:
            urn: The URN of an artefact of `message`.

        Returns:
            The artefact as written, or None when the format has no place
            for one of its class, so nothing is sent for it.

        Raises:
            ValueError: If `message` holds no artefact under *urn*.
        """
        artefact = self._held.get(str(urn))
        if artefact is None:
            msg = f"{urn}: the message holds no such artefact"
            raise ValueError(msg)
        return written(artefact, self.target) if isinstance(artefact, MaintainableArtefact) else None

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

        ``replace`` answers as `expected` does for a registry that holds
        nothing of the message. ``append`` adds what FMR 12.5.0 does under
        that action with what it holds:

        - an artefact the registry holds is unchanged when it is the one
          sent, as `written` gives it, and refused when it has other content
          or *held* names it by URN alone, so there is nothing to compare
          (``fmr.append-held``);
        - any version of an artefact *held* has at a stable version is
          refused (``fmr.append-held``);
        - of the versions of an artefact the load itself adds, sent one at
          a time, each stable one after the first stable one is accepted:
          `FmrRegistry.submit` sends it under ``replace``, and it is judged
          as *replace* below says. One that is not stable is refused
          (``fmr.append-held``);
        - an artefact whose maintainer no agency scheme sent declares is
          refused when the registry does not declare the agency
          (``fmr.append-agency``);
        - an artefact that references one neither sent nor held is refused
          (``fmr.append-reference``);
        - an artefact that references one of those, or is maintained by an
          agency a refused scheme declares, names it in `Expected.follows`.

        An agency scheme sent is expected accepted, or unchanged when the
        registry declares every agency it sends: `FmrRegistry.submit` adds
        its agencies to the scheme the registry holds. `Expected.read_back`
        covers what the held scheme keeps (``fmr.append-agencies-kept``).

        An artefact *replace* names goes under ``replace`` in the same load,
        in its place in the order sent, so ``fmr.append-held`` does not
        refuse it: FMR adds a version it does not hold beside the versions
        it holds. It is judged as ``replace`` judges a version against what
        the registry holds when it arrives, below, and for its maintainer
        and its references as every artefact of the load is.

        Under ``replace`` FMR refuses a stable version lower than the
        highest stable version it holds of the artefact in the same major,
        from *held* or accepted earlier in the same load
        (``fmr.lower-version``), and one numbered below the step its
        change needs from the highest stable version held below it
        (``fmr.version-increment``), which takes that artefact in *held*
        with its content. What references a refused version follows it.

        An artefact *held* gives with its content at the URN sent is
        compared with the one sent, as `written` gives it. Held as sent, it
        is unchanged. A stable version held with other content is refused
        (``fmr.held-modified``). A draft, a ``0.x`` or a two-part version
        held with other content is expected accepted, with the rule
        ``fmr.held-overwrite`` and a reason naming the first field that
        differs: FMR writes the one sent over the one it holds. An agency
        scheme is not compared.

        `expected` refuses an artefact that references one the plan left
        out. Under either action it is not refused for that when *held*
        names the artefact left out.

        Under ``replace`` FMR also keeps the agencies its own ``SDMX:AGENCIES``
        declares, so the scheme sent reads back with them
        (``fmr.root-agencies-kept``): those of the ``SDMX:AGENCIES`` in
        *held*, or with none there those `expected` counts, from the plan's
        own *held*.

        With ``granularity="message"`` FMR takes the message whole or
        refuses it whole, under either action: one refusal refuses every
        artefact, each naming the first refused in `Expected.follows`. Under
        ``replace`` it judges each version's step against the versions it
        held before the message, so the versions of one message do not
        refuse each other for their steps as they do sent one at a time. Under
        ``append`` the agency schemes still go first, one at a time, and the
        versions of one artefact sent together do not refuse each other.

        For a target that names no FMR registry, the answer is `expected`'s
        whatever the action and granularity.

        Example:
            held = [found for a in applied.message.all_artefacts() if (found := fmr.get(a.urn)) is not None]
            expected = applied.expected_for(action="append", held=held)
            report = fmr.submit(applied.message, target=target, action="append")

        Args:
            action: The action the load submits with.
            held: What the registry holds before the load: each artefact as
                the registry serves it, or its URN. An agency the registry
                declares is named by a held agency scheme, or by its own
                URN, such as
                ``urn:sdmx:org.sdmx.infomodel.base.Agency=OECD:AGENCIES(1.0).SDD``.
                With neither, the registry declares ``SDMX`` alone.
            only: The artefacts sent, by URN, as `FmrRegistry.submit` takes
                them; None for every one.
            granularity: ``"artefact"``, one POST each in submission order,
                or ``"message"``, as `FmrRegistry.submit` takes it.
            replace: The artefacts an append load sends under ``replace``,
                by URN, as `FmrRegistry.submit` takes them: `replaces`, the
                ones the plan's ``fmr.held-version`` answers chose.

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
            gone={fate.urn for fate in self.fates.values() if fate.kind == "omitted"},
            target=self.target,
            action=action,
            held=held,
            only=only,
            granularity=granularity,
            replace=replace,
        )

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


def expected_for(
    message: StructureMessage,
    expected: Mapping[str, Expected],
    *,
    resolved: Mapping[str, Expected] | None,
    unjudged: Mapping[str, Expected] | None,
    gone: Collection[str],
    target: Target,
    action: Literal["replace", "append"],
    held: Collection[SdmxUrn[object] | str | MaintainableArtefact] = (),
    only: Collection[SdmxUrn[object] | str] | None = None,
    granularity: Literal["artefact", "message"] = "artefact",
    replace: Collection[SdmxUrn[object] | str] = (),
) -> dict[str, Expected]:
    """What *target*'s registry is expected to do with each artefact of *message* sent under *action*.

    `Applied.expected_for` and `Combined.expected_for` both answer through
    this, and `Applied.expected_for` states the rules.

    Args:
        message: The message sent.
        expected: What the registry does with each artefact of *message* in
            a registry that holds none of them, by URN.
        resolved: *expected* before the refusals for a reference to an
            artefact of *gone*; None for a target with no such refusals.
        unjudged: *resolved* before the refusals of a version for its step
            from another version of *message*; None as *resolved* is.
        gone: The URNs, as text, of the artefacts left out of *message*.
        target: The target *message* was migrated for.
        action: As `Applied.expected_for` takes it.
        held: As `Applied.expected_for` takes it.
        only: As `Applied.expected_for` takes it.
        granularity: As `Applied.expected_for` takes it.
        replace: As `Applied.expected_for` takes it.

    Raises:
        ValueError: As `Applied.expected_for` raises it.
    """
    wanted = None if only is None else {str(urn) for urn in only}
    replaced = {str(urn) for urn in replace}
    for name, named in (("only", wanted or set()), ("replace", replaced)):
        missing = sorted(named - set(expected))
        if missing:
            msg = f"{name}= names {len(missing)} artefact(s) the message does not hold: {', '.join(missing[:3])}"
            raise ValueError(msg)
    check_replace(replaced, action=action, granularity=granularity)
    fmr = target.registry is not None and target.registry.startswith("fmr-")
    whole = granularity == "message" and fmr
    names = {str(artefact_urn(h) if isinstance(h, MaintainableArtefact) else h) for h in held}
    # Sent as one message under replace, FMR judges a step against the versions it held before the message.
    one_message = whole and action == "replace"
    base = unjudged if one_message else resolved
    start = expected
    if base is not None and (one_message or set(gone) & names):
        start = _omit.unresolved(message, base, set(gone) - names)
    if action == "append" and fmr:
        content = {str(artefact_urn(found)): found for found in held if isinstance(found, MaintainableArtefact)}
        return _fmr_append.expected(
            message,
            start,
            held={str(found) for found in held if not isinstance(found, MaintainableArtefact)},
            content=content,
            only=wanted,
            target=target,
            whole=whole,
            replace=replaced,
        )
    found = {
        str(artefact_urn(artefact)): start[str(artefact_urn(artefact))]
        for artefact in submission_order(message)
        if wanted is None or str(artefact_urn(artefact)) in wanted
    }
    if fmr:
        found = _fmr_replace.expected(
            message,
            start,
            held=names,
            content=[h for h in held if isinstance(h, MaintainableArtefact)],
            only=wanted,
            target=target,
            whole=whole,
        )
        found.update(_root_kept(message, found, [h for h in held if isinstance(h, AgencyScheme)]))
    return _fmr_append.as_one_message(found) if whole else found


def _root_kept(
    message: StructureMessage, found: Mapping[str, Expected], held: Collection[AgencyScheme]
) -> dict[str, Expected]:
    """Each ``SDMX:AGENCIES`` of *found*, expecting the agencies the *held* one declares to be kept."""
    by_urn = {str(artefact_urn(scheme)): scheme for scheme in held}
    changed: dict[str, Expected] = {}
    for sent in message.agency_schemes:
        urn = str(artefact_urn(sent))
        expected, registry = found.get(urn), by_urn.get(urn)
        if expected is not None and registry is not None and expected.verdict != "refused":
            others = [change for change in expected.read_back if change.rule != ROOT_KEPT]
            kept = root_agencies_kept(sent, registry.agencies.ids())
            changed[urn] = attrs.evolve(expected, read_back=(*others, *kept))
    return changed
