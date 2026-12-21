"""The order a message's artefacts can be loaded into a registry one at a time."""

from collections.abc import Iterable, Iterator, Mapping
from typing import Literal

from sdmxlib.model._references import collect_refs
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.version import version_key


def submission_order(msg: StructureMessage) -> list[SupportsUrn]:
    """*msg*'s artefacts in an order each can be loaded alone in.

    An artefact comes after what it references in the message, and after the
    agency scheme that declares its maintainer (a sub-agency ``CA1.QOL`` needs
    ``CA1:AGENCIES``). Versions of one artefact go in ascending order, since a
    registry judges each against the one before it. A cycle is broken where
    it is met.
    """
    artefacts = sorted(msg.all_artefacts(), key=_sort_key)
    by_urn = {str(artefact_urn(a)): a for a in artefacts}
    declares = agency_declarations(msg)
    ordered: list[SupportsUrn] = []
    state: dict[str, Literal["visiting", "done"]] = {}

    def visit(urn: str) -> None:
        if state.get(urn) is not None:
            return
        state[urn] = "visiting"
        for needed in _needs(by_urn[urn], by_urn, declares):
            visit(needed)
        state[urn] = "done"
        ordered.append(by_urn[urn])

    for artefact in artefacts:
        visit(str(artefact_urn(artefact)))
    return ordered


def _sort_key(artefact: SupportsUrn) -> tuple[str, str, str, str]:
    return (artefact.sdmx_class, artefact.agency_id, artefact.id, version_key(artefact.version))


def agency_declarations(msg: StructureMessage) -> dict[str, str]:
    """Agency id, as a maintainer spells it, to the URN of the scheme declaring it."""
    declared: dict[str, str] = {}
    for scheme in msg.agency_schemes:
        prefix = "" if scheme.agency_id == "SDMX" else f"{scheme.agency_id}."
        for agency in _agencies(scheme):
            declared.setdefault(f"{prefix}{agency}", str(artefact_urn(scheme)))
    return declared


def _agencies(scheme: AgencyScheme) -> Iterator[str]:
    yield from (agency.id for agency in scheme.agencies)


def _needs(artefact: SupportsUrn, by_urn: Mapping[str, SupportsUrn], declares: Mapping[str, str]) -> Iterable[str]:
    """The URNs in the message *artefact* must follow."""
    own = str(artefact_urn(artefact))
    scheme = declares.get(artefact.agency_id)
    if scheme is not None and scheme != own:
        yield scheme
    for _, ref in collect_refs(artefact, own):
        try:
            owner = str(ref.urn.owner())
        except ValueError:
            continue
        if owner in by_urn and owner != own:
            yield owner
    same = (artefact.sdmx_class, artefact.agency_id, artefact.id)
    for earlier in by_urn.values():
        if (earlier.sdmx_class, earlier.agency_id, earlier.id) == same and _older(earlier, artefact):
            yield str(artefact_urn(earlier))


def _older(one: SupportsUrn, other: SupportsUrn) -> bool:
    return version_key(one.version) < version_key(other.version)
