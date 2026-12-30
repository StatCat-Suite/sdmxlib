"""Leaving artefacts out of a migration, with what references them.

A registry refuses an artefact that references one it does not hold ("Could
not resolve reference ..."), so an artefact left out takes its referrers with
it. `referrers` finds them, repeatedly until nothing changes; `omit` and
`omit_agencies` are the rules a caller adds (`Target(rules=...)`) to leave
artefacts out that way:

- **artefact.omitted** (change): an artefact `omit` names, or one that
  references an artefact left out, is left out.
"""

from collections.abc import Collection, Iterable, Iterator, Mapping

import attrs

from sdmxlib.migration._types import Change, Expected, Omit, Rule, RuleEntry
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.outbound import binds, outbound_refs
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

#: What an option that leaves an artefact out with its referrers does, in its consequence.
LEFT_OUT = "left out of the result, with what references it"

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
            hit = next((text for ref in named for text, target in gone.items() if binds(ref, target)), None)
            if hit is not None:
                found[urn] = hit
                gone[urn] = SdmxUrn.parse(urn)
                changed = True
    return found


def unresolved(msg: StructureMessage, expected: Mapping[str, Expected], gone: Collection[str]) -> dict[str, Expected]:
    """*expected*, with each artefact of *msg* that references one of *gone* refused.

    A registry that does not hold an artefact the plan left out refuses what
    still references it, and what references that. Each names the artefact
    it references in `Expected.follows`. An artefact *expected* refuses
    already keeps that refusal.

    Args:
        msg: The migrated message.
        expected: What the registry is expected to do with each artefact of
            *msg*, by URN.
        gone: The URNs, as text, of the artefacts the plan left out and the
            registry does not hold.

    Returns:
        *expected*, in its order, with those refusals.
    """
    follows = referrers(msg, gone) if gone else {}
    found = dict(expected)
    for urn, referenced in follows.items():
        verdict = found.get(urn)
        if verdict is None or verdict.verdict == "refused":
            continue
        left_out = referenced in gone
        found[urn] = attrs.evolve(
            verdict,
            verdict="refused",
            rule=None,
            reason=f"it references {referenced}, which {'the plan leaves out' if left_out else 'the target refuses'}",
            held=None,
            follows=referenced,
            read_back=(),
        )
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
            rule=rule,
            urn=urn,
            path="",
            before=None,
            after=None,
            reason=because,
            # Each referrer in *msg* has its own change. `referrers` takes the ones `Plan.apply` adds.
            edits=(Omit(urn=SdmxUrn.parse(urn), referrers=True),),
        )
