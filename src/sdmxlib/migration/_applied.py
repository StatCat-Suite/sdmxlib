"""The result of `Plan.apply`."""

from collections.abc import Collection, Mapping
from typing import Literal

import attrs
from attrs import field, frozen

from sdmxlib.migration import _fmr_append
from sdmxlib.migration._agencies import FMR_ROOT_AGENCIES
from sdmxlib.migration._types import Expected, Fate
from sdmxlib.model._items import resolve_item
from sdmxlib.model._order import submission_order
from sdmxlib.model.message import StructureMessage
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
            is loaded under ``replace``. `expected_for` answers for
            ``append``.
        registry: The target registry the expectations are for
            (`Target.registry`); None for a target that names none.
    """

    message: StructureMessage
    fates: Mapping[str, Fate] = field(converter=dict)
    expected: Mapping[str, Expected] = field(converter=dict)
    registry: str | None = None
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

    def expected_for(
        self,
        *,
        action: Literal["replace", "append"],
        held: Collection[SdmxUrn[object] | str] = (),
        only: Collection[SdmxUrn[object] | str] | None = None,
    ) -> dict[str, Expected]:
        """What the target registry is expected to do with each artefact sent under *action*.

        ``replace`` answers as `expected` does. ``append`` adds what FMR
        12.5.0 refuses under that action, for a load that sends one artefact
        at a time in submission order, as `FmrRegistry.submit` does by
        default:

        - an artefact the registry holds, which FMR takes only when it is
          identical, and a caller sends what differs (``fmr.append-held``);
        - any version of an artefact the registry holds at a stable version,
          from *held* or accepted earlier in the same load, so of two stable
          versions sent the second is refused (``fmr.append-held``);
        - an artefact whose maintainer the message's agency scheme declares
          when that scheme is not sent and the registry does not declare
          the agency (``fmr.append-agency``);
        - an artefact that references one of those, or is maintained by an
          agency a refused scheme declares, which names it in `Expected.follows`.

        An agency scheme sent is expected accepted: `FmrRegistry.submit` adds
        its agencies to the scheme the registry holds. For a target that
        names no FMR registry, ``append`` answers as ``replace`` does.

        Example:
            new = [urn for urn in applied.expected if urn not in held]
            expected = applied.expected_for(action="append", held=held, only=new)
            report = fmr.submit(applied.message, target=target, action="append", only=new)

        Args:
            action: The action the load submits with.
            held: The URNs the registry holds before the load. An agency the
                registry declares is named by its own URN, such as
                ``urn:sdmx:org.sdmx.infomodel.base.Agency=OECD:AGENCIES(1.0).SDD``;
                the agencies an empty FMR declares need no naming.
            only: The artefacts sent, by URN, as `FmrRegistry.submit` takes
                them; None for every one.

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
        if action == "append" and self.registry in FMR_ROOT_AGENCIES:
            return _fmr_append.expected(
                self.message, self.expected, held={str(urn) for urn in held}, only=wanted, registry=self.registry
            )
        return {
            str(artefact_urn(artefact)): self.expected[str(artefact_urn(artefact))]
            for artefact in submission_order(self.message)
            if wanted is None or str(artefact_urn(artefact)) in wanted
        }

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
