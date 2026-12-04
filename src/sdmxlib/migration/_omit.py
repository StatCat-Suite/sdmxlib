"""Leaving artefacts out of a migration, with what references them (GH-441).

A registry refuses an artefact that references one it does not hold ("Could
not resolve reference ..."), so an artefact left out takes its referrers with
it. `referrers` finds them, repeatedly until nothing changes; `omit` and
`omit_agencies` are the rules a caller adds (`Target(rules=...)`) to leave
artefacts out that way:

- **artefact.omitted** (change): an artefact `omit` names, or one that
  references an artefact left out, is left out.
"""

from collections.abc import Iterable, Iterator, Mapping

from sdmxlib.migration._types import Change, Omit, Rule, RuleEntry
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.outbound import outbound_refs
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import late_binds

#: The rule id of `omit`'s changes.
RULE = "artefact.omitted"

#: `omit`'s rule, for `rules`.
ENTRY = RuleEntry(
    id=RULE,
    title="Artefact left out",
    explanation="An artefact the caller names is left out, with every artefact that references it.",
    produces=("change",),
    source="caller",
)


def referrers(msg: StructureMessage, urns: Iterable[str]) -> dict[str, str]:
    """Each artefact in *msg* that references one of *urns*, directly or through another.

    An artefact referencing one that references *urns* is a referrer too, and
    so on until nothing changes: what a registry refuses when *urns* are
    missing. A late-bound reference (``1.0+.0``, ``~``) refers to every
    version it may resolve to.

    Args:
        msg: The message to search.
        urns: The artefacts taken away, as URN text. One the message does not
            hold is still followed, since a reference may name it.

    Returns:
        Each referrer's URN, with the URN of the artefact it references that is
        taken away or a referrer. *urns* themselves are not in it.
    """
    gone = {urn: SdmxUrn.parse(urn) for urn in urns}
    names = {str(artefact_urn(artefact)): outbound_refs(artefact) for artefact in msg.all_artefacts()}
    found: dict[str, str] = {}
    changed = True
    while changed:
        changed = False
        for urn, named in names.items():
            if urn in gone:
                continue
            hit = next((text for ref in named for text, target in gone.items() if _binds(ref, target)), None)
            if hit is not None:
                found[urn] = hit
                gone[urn] = SdmxUrn.parse(urn)
                changed = True
    return found


def omit(*urns: str, reason: str) -> Rule:
    """A rule that leaves out the artefacts at *urns*, and what references them.

    Each artefact named is left out and so, by `referrers`, is each artefact
    that references one left out, so the result never names an artefact it
    does not hold. Each is a `Change` of rule ``artefact.omitted`` with an
    `Omit` edit. A URN the message does not hold leaves nothing out itself,
    and its referrers still follow.

    Args:
        urns: The artefacts to leave out, as URN text.
        reason: Why, such as ``"held back in the workbook"``, which each
            artefact named reports.

    Returns:
        The rule, for `Target(rules=...)`.
    """
    named = tuple(urns)

    def find(msg: StructureMessage) -> Iterator[Change]:
        return omitted(msg, dict.fromkeys(named, reason), RULE)

    return Rule(find=find, catalogue=[ENTRY])


def omitted(msg: StructureMessage, why: Mapping[str, str], rule: str) -> Iterator[Change]:
    """A `Change` of *rule* leaving out each artefact of *msg* in *why* or referring to one, in message order."""
    follows = referrers(msg, why)
    for artefact in msg.all_artefacts():
        urn = str(artefact_urn(artefact))
        if urn in why:
            because = why[urn]
        elif urn in follows:
            because = f"it references {follows[urn]}, which is left out"
        else:
            continue
        yield Change(
            rule=rule, urn=urn, path="", before=None, after=None, reason=because, edits=(Omit(urn=SdmxUrn.parse(urn)),)
        )


def _binds(reference: SdmxUrn[object], urn: SdmxUrn[object]) -> bool:
    """Whether a reference to the maintainable *reference* names the artefact at *urn*.

    A late-bound version (``1.0+.0``, ``latest``) names every version it
    may resolve to.
    """
    if (reference.artefact_class, reference.agency, reference.id) != (urn.artefact_class, urn.agency, urn.id):
        return False
    return reference.version == urn.version or reference.is_latest or late_binds(reference.version, urn.version)
