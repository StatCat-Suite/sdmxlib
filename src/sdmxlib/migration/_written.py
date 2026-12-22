"""A message, and an artefact, as a target's format carries it.

`FmrRegistry.submit` sends what `serialized` writes, and `written` reads one
artefact of it back. A target's format leaves out what it has no place for,
such as a metadata structure's targets in SDMX 3.0 (``msd.target-layer``),
so the artefact a registry is sent is the written one, and a comparison
with what the registry holds starts from it.
"""

from sdmxlib.formats import parse, serialize
from sdmxlib.migration._types import Target
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import artefact_urn


def serialized(message: StructureMessage, target: Target) -> bytes:
    """*message* in *target*'s format, as a registry is sent it.

    Unvalidated, so the registry judges it, and with the target's stated
    defaults.
    """
    return serialize(message, version=target.version, validate=False, stated_defaults=target.stated_defaults)


def written(artefact: MaintainableArtefact, target: Target) -> MaintainableArtefact | None:
    """*artefact* as *target*'s format carries it: written alone for the target, and read again.

    Returns:
        The artefact read, or None when the format has no place for one of
        its class, so nothing is sent for it.
    """
    urn = str(artefact_urn(artefact))
    read = parse(serialized(StructureMessage.containing(artefact), target))
    if not isinstance(read, StructureMessage):
        return None
    return next(
        (found for found in read.all_artefacts() if isinstance(found, MaintainableArtefact) and str(found.urn) == urn),
        None,
    )
