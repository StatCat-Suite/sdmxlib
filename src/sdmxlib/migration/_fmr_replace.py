"""What FMR 12.5.0 does with a migrated message loaded under ``replace`` into a registry that holds versions.

`Applied.expected` says what FMR does with the message in a registry that
holds none of its artefacts. `expected` here takes what the registry holds
and walks the artefacts sent in submission order, one POST each:

- **fmr.lower-version** (refusal): FMR refuses a stable version lower than
  the highest stable version it holds of the artefact in the same major,
  with "Version '1.0.1' is lower then the latest version '1.1.0' for this
  the major release". A stable version is semantic, final and of major 1
  or more. A draft, a major-0 or a legacy ``X.Y`` version is taken below
  any version, and one held refuses nothing. A version of an earlier major
  than every one held is taken. FMR judges every maintainable this way,
  whatever the lower version holds.

An artefact accepted earlier in the load is held when the next one arrives.
`submission_order` sends the versions of one artefact in ascending order, so
the versions of one load do not refuse each other. An artefact that
references a refused one follows it.

Sent as one message (``granularity="message"``), FMR judges every artefact
against what it held before, and one refusal refuses every artefact of the
message (`_fmr_append.as_one_message`).
"""

from collections.abc import Collection, Mapping

from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._types import Expected, RuleEntry
from sdmxlib.model._order import submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.outbound import binds, outbound_refs
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import version_key

LOWER = "fmr.lower-version"

CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id=LOWER,
        title="Version below the latest the registry holds",
        explanation=(
            "FMR refuses a stable version lower than the highest stable version it holds of the artefact in "
            "the same major."
        ),
        produces=(),
        source="registry",
        evidence="bench/fmr/registry_rules.py (lower-version-*)",
    ),
)

#: An artefact across the versions of one major, as FMR holds it: class,
#: agency, upper-cased id, major.
type _Line = tuple[str, str, str, str]


def expected(
    message: StructureMessage,
    replacing: Mapping[str, Expected],
    *,
    held: Collection[str],
    only: Collection[str] | None,
    whole: bool = False,
) -> dict[str, Expected]:
    """What FMR is expected to do with each artefact of *message* sent under ``replace``, in the order sent.

    Args:
        message: The migrated message.
        replacing: What FMR does with each artefact in a registry that holds
            none of them (`Applied.expected`); a refusal there stands.
        held: The URNs the registry holds before the load.
        only: The URNs sent; None for every artefact.
        whole: Whether the artefacts go as one message, as
            ``granularity="message"`` sends them.
    """
    latest: dict[_Line, str] = {}
    for urn in held:
        _hold(latest, SdmxUrn.parse(urn))
    refused: dict[str, SdmxUrn[object]] = {}
    found: dict[str, Expected] = {}
    for artefact in submission_order(message):
        urn = str(artefact_urn(artefact))
        first = replacing.get(urn)
        if first is None or not isinstance(artefact, MaintainableArtefact) or (only is not None and urn not in only):
            continue
        verdict = first
        if first.verdict != "refused":
            name = SdmxUrn.parse(first.held or urn)
            verdict = _following(urn, outbound_refs(artefact), refused) or _lower(first, name, latest) or first
            if verdict.verdict == "refused":
                refused[urn] = SdmxUrn.parse(urn)
            elif not whole:
                _hold(latest, name)
        found[urn] = verdict
    return found


def _line(urn: SdmxUrn[object]) -> _Line | None:
    """The line of versions FMR judges *urn* in, or None for a version it does not judge."""
    if urn.item_id is not None or not stable(urn.version):
        return None
    return (urn.artefact_class, urn.agency, urn.id.upper(), urn.version.split(".", 1)[0])


def _hold(latest: dict[_Line, str], urn: SdmxUrn[object]) -> None:
    """Count *urn* as held, and as the highest stable version of its major when it is."""
    line = _line(urn)
    if line is None:
        return
    highest = latest.get(line)
    if highest is None or version_key(highest) < version_key(urn.version):
        latest[line] = urn.version


def _lower(first: Expected, name: SdmxUrn[object], latest: Mapping[_Line, str]) -> Expected | None:
    """The refusal of the artefact FMR holds as *name*, if FMR holds a higher stable version in its major."""
    line = _line(name)
    highest = None if line is None else latest.get(line)
    if highest is None or version_key(name.version) >= version_key(highest):
        return None
    reason = (
        f"FMR holds it at {highest}, and refuses a stable version lower than the highest it holds in the same major"
    )
    return Expected(urn=first.urn, verdict="refused", rule=LOWER, reason=reason)


def _following(
    urn: str, references: Collection[SdmxUrn[object]], refused: Mapping[str, SdmxUrn[object]]
) -> Expected | None:
    """The refusal of the artefact at *urn* for a reference to one refused in this load, if it has one."""
    for reference in references:
        follows = next((text for text, gone in refused.items() if binds(reference, gone)), None)
        if follows is not None and follows != urn:
            reason = f"it references {follows}, which the target refuses"
            return Expected(urn=urn, verdict="refused", reason=reason, follows=follows)
    return None
