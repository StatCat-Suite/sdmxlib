"""The result of `Plan.apply`."""

from collections.abc import Collection, Mapping
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import _fmr_append, _fmr_replace, _omit
from sdmxlib.migration._agencies import FMR_ROOT_AGENCIES, ROOT_KEPT, root_agencies_kept
from sdmxlib.migration._types import Expected, Fate, Target
from sdmxlib.migration._written import written
from sdmxlib.model._items import resolve_item
from sdmxlib.model._order import submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn


@frozen
class Applied:
    """The result of `Plan.apply`: the migrated message, and the fate of every artefact.

    Attributes:
        message: The migrated message.
        fates: A `Fate` for each artefact of the source message, in its
            order, then for each one sdmxlib added, by `Fate.urn`.
        expected: What the target registry is expected to do with each
            artefact of `message`, by its URN there, when the whole message
            is loaded under ``replace``, one artefact at a time.
            `expected_for` answers for ``append``, and for a load sent as
            one message.
        target: The target the message was migrated for. Its format is the
            one `written` writes, and its `Target.registry` is the registry
            the expectations are for.
    """

    message: StructureMessage
    fates: Mapping[str, Fate] = field(converter=dict)
    expected: Mapping[str, Expected] = field(converter=dict)
    target: Target
    #: `expected` before the refusals for a reference to an artefact the plan left out.
    _resolved: Mapping[str, Expected] | None = field(default=None, alias="resolved", repr=False, eq=False)
    #: `_resolved` before the refusals of a version for its step from another version of `message`.
    _unjudged: Mapping[str, Expected] | None = field(default=None, alias="unjudged", repr=False, eq=False)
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
    ) -> dict[str, Expected]:
        """What the target registry is expected to do with each artefact sent under *action*.

        ``replace`` answers as `expected` does for a registry that holds
        nothing of the message. ``append`` adds what FMR 12.5.0 does under
        that action with what it holds:

        - an artefact the registry holds is unchanged when it is the one
          sent, as `written` gives it, and refused when it has other content
          or *held* names it by URN alone, so there is nothing to compare
          (``fmr.append-held``);
        - any version of an artefact the registry holds at a stable version,
          from *held* or accepted earlier in the same load, is refused, so
          of two stable versions sent one at a time the second is refused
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

        Under ``replace`` FMR refuses a stable version lower than the
        highest stable version it holds of the artefact in the same major,
        from *held* or accepted earlier in the same load
        (``fmr.lower-version``), and one numbered below the step its
        change needs from the highest stable version held below it
        (``fmr.version-increment``), which takes that artefact in *held*
        with its content. What references a refused version follows it.

        `expected` refuses an artefact that references one the plan left
        out. Under either action it is not refused for that when *held*
        names the artefact left out.

        Under ``replace`` FMR also keeps the agencies its own ``SDMX:AGENCIES``
        declares, so the scheme sent reads back with them
        (``fmr.root-agencies-kept``): those of the ``SDMX:AGENCIES`` in
        *held*, or with none there the 19 an empty FMR declares.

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
                ``urn:sdmx:org.sdmx.infomodel.base.Agency=OECD:AGENCIES(1.0).SDD``;
                the agencies an empty FMR declares need no naming.
            only: The artefacts sent, by URN, as `FmrRegistry.submit` takes
                them; None for every one.
            granularity: ``"artefact"``, one POST each in submission order,
                or ``"message"``, as `FmrRegistry.submit` takes it.

        Returns:
            An `Expected` for each artefact sent, by its URN in `message`, in
            the order sent.

        Raises:
            ValueError: If *only* names an artefact `message` does not hold.
        """
        wanted = None if only is None else {str(urn) for urn in only}
        missing = sorted((wanted or set()) - set(self.expected))
        if missing:
            msg = f"only= names {len(missing)} artefact(s) the message does not hold: {', '.join(missing[:3])}"
            raise ValueError(msg)
        root = None if self.target.registry is None else FMR_ROOT_AGENCIES.get(self.target.registry)
        whole = granularity == "message" and root is not None
        names = {str(artefact_urn(h) if isinstance(h, MaintainableArtefact) else h) for h in held}
        start = self._unresolved(names, one_message=whole and action == "replace")
        if action == "append" and root is not None:
            content = {str(artefact_urn(found)): found for found in held if isinstance(found, MaintainableArtefact)}
            return _fmr_append.expected(
                self.message,
                start,
                held={str(found) for found in held if not isinstance(found, MaintainableArtefact)},
                content=content,
                only=wanted,
                target=self.target,
                root=root,
                whole=whole,
            )
        found = {
            str(artefact_urn(artefact)): start[str(artefact_urn(artefact))]
            for artefact in submission_order(self.message)
            if wanted is None or str(artefact_urn(artefact)) in wanted
        }
        if root is not None:
            content = [h for h in held if isinstance(h, MaintainableArtefact)]
            found = _fmr_replace.expected(self.message, start, held=names, content=content, only=wanted, whole=whole)
            found.update(self._root_kept(found, [h for h in held if isinstance(h, AgencyScheme)]))
        return _fmr_append.as_one_message(found) if whole else found

    def _unresolved(self, held: Collection[str], *, one_message: bool) -> Mapping[str, Expected]:
        """`expected`, less the refusals for a reference to an artefact the plan left out that *held* names.

        Sent as *one_message* under ``replace``, it is also less the refusals
        of a version for its step from another version of `message`, and of
        what references such a version: FMR judges a step against the
        versions it held before the message.
        """
        base = self._unjudged if one_message else self._resolved
        gone = {fate.urn for fate in self.fates.values() if fate.kind == "omitted"}
        if base is None or not (one_message or gone & set(held)):
            return self.expected
        return _omit.unresolved(self.message, base, gone - set(held))

    def _root_kept(self, found: Mapping[str, Expected], held: Collection[AgencyScheme]) -> dict[str, Expected]:
        """Each ``SDMX:AGENCIES`` of *found*, expecting the agencies the *held* one declares to be kept."""
        by_urn = {str(artefact_urn(scheme)): scheme for scheme in held}
        changed: dict[str, Expected] = {}
        for urn, expected in found.items():
            sent, registry = self._held.get(urn), by_urn.get(urn)
            if isinstance(sent, AgencyScheme) and registry is not None and expected.verdict != "refused":
                others = [change for change in expected.read_back if change.rule != ROOT_KEPT]
                kept = root_agencies_kept(sent, registry.agencies.ids())
                changed[urn] = attrs.evolve(expected, read_back=(*others, *kept))
        return changed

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
