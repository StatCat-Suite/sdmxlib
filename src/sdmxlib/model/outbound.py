"""The maintainables an artefact references, one hop.

`outbound_refs` walks every `Ref` an artefact holds, however deeply nested (a
DSD's component concepts and representations, a metadata attribute's
children, a constraint's attachment), and names the maintainable each one
points into. A server answering SDMX-REST ``references=children`` asks it of
the artefact requested; a migration asks it of every artefact to find what
leaving one out takes with it (`sdmxlib.migration.referrers`).
"""

from sdmxlib.model._references import collect_refs
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import late_binds


def outbound_refs(artefact: MaintainableArtefact) -> list[SdmxUrn[object]]:
    """The URN of each maintainable *artefact* references, sorted, each once.

    A reference to an item names the maintainable holding it: a dimension's
    concept ``Concept=AG:CS(1.0).FREQ`` gives ``ConceptScheme=AG:CS(1.0)``.
    A version stays as the reference spells it, so a late-bound ``1.0+.0``
    or ``~`` names every version it may resolve to. `Link` URNs and
    annotation text are not references and are left out. An item URN of a
    class no scheme holds is listed as it is.

    Args:
        artefact: The artefact whose references to list.

    Returns:
        The maintainables referenced, sorted by URN.
    """
    named: dict[str, SdmxUrn[object]] = {}
    for _path, ref in collect_refs(artefact, ""):
        try:
            urn = ref.urn.owner()
        except ValueError:
            # An item class no scheme class holds: the URN is the nearest name.
            urn = ref.urn
        named[str(urn)] = urn
    return [named[key] for key in sorted(named)]


def binds(reference: SdmxUrn[object], urn: SdmxUrn[object]) -> bool:
    """Whether a reference to the maintainable *reference* names the artefact at *urn*.

    A late-bound version (``1.0+.0``, ``latest``) names every version it
    may resolve to.
    """
    if (reference.artefact_class, reference.agency, reference.id) != (urn.artefact_class, urn.agency, urn.id):
        return False
    return reference.version == urn.version or reference.is_latest or late_binds(reference.version, urn.version)
