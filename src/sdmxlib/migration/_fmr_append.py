"""What FMR 12.5.0 does with a migrated message loaded under ``append``.

`Applied.expected` says what FMR does with the whole message under
``replace``. Under ``append`` FMR refuses more, by what it holds when each
artefact arrives, so `expected` here takes the URNs the registry holds and
walks the artefacts sent in submission order, one POST each:

- **fmr.append-held** (refusal): FMR answers ``APPEND`` with "Can not process
  submission with action APPEND as it is attempting to REPLACE the structure
  ..." for an artefact it holds with other content, and for any version of
  an artefact it holds at a stable version: higher or lower, a draft or a
  legacy ``X.Y``, whatever its content. A draft, a major-0 or a legacy
  version held refuses nothing. An artefact accepted earlier in the load is
  held when the next one arrives, so of two stable versions sent the second
  is refused.
- **fmr.append-agency** (refusal): FMR refuses an artefact whose maintainer
  it cannot resolve. The message's agency scheme declares it; when that
  scheme is not sent, the registry must declare the agency already.

An agency scheme sent is expected accepted, since `FmrRegistry.submit` adds
its agencies to the scheme the registry holds. An artefact that references a
refused one, or whose agency a refused scheme declares, follows it.
"""

# GH-673 holds the probes behind fmr.append-held, and GH-674 those behind
# fmr.append-agency; `bench/fmr/registry_rules.py` records both.

from collections.abc import Collection, Mapping

from sdmxlib.migration._agencies import FMR_ROOT_AGENCIES
from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._types import Expected, RuleEntry
from sdmxlib.model._order import agency_declarations, submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.outbound import binds, outbound_refs
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import version_key

HELD = "fmr.append-held"
AGENCY = "fmr.append-agency"

_EVIDENCE = "bench/fmr/registry_rules.py"

CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id=HELD,
        title="Append of what the registry holds",
        explanation=(
            "Under append, FMR refuses an artefact it holds with other content, and every version of an "
            "artefact it holds at a stable version."
        ),
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
    RuleEntry(
        id=AGENCY,
        title="Append without the agency declared",
        explanation=(
            "FMR refuses an artefact whose agency it does not declare, which an append meets when the agency "
            "scheme declaring it is not sent."
        ),
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
)

#: An artefact across its versions, as FMR holds it: class, agency, upper-cased id.
type _Family = tuple[str, str, str]


def expected(
    message: StructureMessage,
    replacing: Mapping[str, Expected],
    *,
    held: Collection[str],
    only: Collection[str] | None,
    registry: str,
) -> dict[str, Expected]:
    """What FMR is expected to do with each artefact of *message* sent under ``append``, in the order sent.

    Args:
        message: The migrated message.
        replacing: What FMR does with each artefact under ``replace``
            (`Applied.expected`); a refusal there stands.
        held: The URNs the registry holds before the load, an agency it
            declares by its own URN.
        only: The URNs sent; None for every artefact.
        registry: The FMR release (`Target.registry`), whose own
            ``SDMX:AGENCIES`` declares its agencies.
    """
    state = _State(
        known={urn.upper() for urn in held},
        stable={},
        refused={},
        declares=agency_declarations(message),
        sent={str(artefact_urn(a)) for a in message.all_artefacts()} if only is None else set(only),
        root=FMR_ROOT_AGENCIES[registry],
    )
    for urn in held:
        state.hold(SdmxUrn.parse(urn))
    found: dict[str, Expected] = {}
    for artefact in submission_order(message):
        urn = str(artefact_urn(artefact))
        if urn not in state.sent or not isinstance(artefact, MaintainableArtefact):
            continue
        first = replacing.get(urn, Expected(urn=urn, verdict="accepted"))
        verdict = first if first.verdict == "refused" else state.judge(artefact, first)
        if verdict.verdict == "refused":
            state.refused[urn] = SdmxUrn.parse(urn)
        else:
            state.hold(SdmxUrn.parse(verdict.held or urn))
        found[urn] = verdict
    return found


class _State:
    """What FMR holds and has refused as an append load goes."""

    def __init__(
        self,
        *,
        known: set[str],
        stable: dict[_Family, str],
        refused: dict[str, SdmxUrn[object]],
        declares: Mapping[str, str],
        sent: set[str],
        root: frozenset[str],
    ) -> None:
        #: Every URN held, upper-cased as FMR holds an id.
        self.known = known
        #: The highest stable version held of each artefact.
        self.stable = stable
        #: Each artefact refused so far in this load.
        self.refused = refused
        #: An agency, as a maintainer spells it, to the message's scheme declaring it.
        self.declares = declares
        self.sent = sent
        #: The agencies the registry's own ``SDMX:AGENCIES`` declares.
        self.root = root

    def hold(self, urn: SdmxUrn[object]) -> None:
        """Count *urn* as held, and as its artefact's stable version when it is the highest one."""
        self.known.add(str(urn).upper())
        if not stable(urn.version):
            return
        family = _family(urn)
        highest = self.stable.get(family)
        if highest is None or version_key(highest) < version_key(urn.version):
            self.stable[family] = urn.version

    def judge(self, artefact: MaintainableArtefact, first: Expected) -> Expected:
        """*first*, or the refusal ``append`` adds to it."""
        urn = first.urn
        agency = self._agency(artefact, urn)
        if agency is not None:
            return agency
        for reference in outbound_refs(artefact):
            follows = next((text for text, gone in self.refused.items() if binds(reference, gone)), None)
            if follows is not None and follows != urn:
                reason = f"it references {follows}, which the target refuses"
                return Expected(urn=urn, verdict="refused", reason=reason, follows=follows)
        if isinstance(artefact, AgencyScheme):
            return first
        name = SdmxUrn.parse(first.held or urn)
        if str(name).upper() in self.known:
            reason = "FMR holds it, and under append refuses an artefact it holds with other content"
            return Expected(urn=urn, verdict="refused", rule=HELD, reason=reason)
        highest = self.stable.get(_family(name))
        if highest is not None:
            reason = f"FMR holds it at the stable version {highest}, and under append refuses every other version"
            return Expected(urn=urn, verdict="refused", rule=HELD, reason=reason)
        return first

    def _agency(self, artefact: MaintainableArtefact, urn: str) -> Expected | None:
        """The refusal of *artefact* for its maintainer, if FMR cannot resolve it."""
        scheme = self.declares.get(artefact.agency_id)
        if scheme is None or scheme == urn:
            return None
        if scheme in self.refused:
            reason = f"{scheme} declares its agency, and the target refuses it"
            return Expected(urn=urn, verdict="refused", reason=reason, follows=scheme)
        if scheme in self.sent:
            return None
        parent, _, agency = artefact.agency_id.rpartition(".")
        if not parent and agency in self.root:
            return None
        declared = f"urn:sdmx:org.sdmx.infomodel.base.Agency={parent or 'SDMX'}:AGENCIES(1.0).{agency}"
        if declared.upper() in self.known:
            return None
        reason = (
            f"{scheme} declares the agency {artefact.agency_id} and is not sent, and the registry does not declare it"
        )
        return Expected(urn=urn, verdict="refused", rule=AGENCY, reason=reason)


def _family(urn: SdmxUrn[object]) -> _Family:
    return (urn.artefact_class, urn.agency, urn.id.upper())
