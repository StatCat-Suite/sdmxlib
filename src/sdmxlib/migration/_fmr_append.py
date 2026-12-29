"""What FMR 12.5.0 does with a migrated message loaded under ``append``.

`Applied.expected` says what FMR does with the whole message under
``replace``. Under ``append`` FMR refuses more, by what it holds when each
artefact arrives, so `expected` here takes what the registry holds and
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
  it cannot resolve. An agency scheme of the message declares it and is
  sent, or the registry declares the agency already: a held agency scheme
  or the agency's own URN says so, and without either the registry declares
  ``SDMX`` alone.
- **fmr.append-reference** (refusal): FMR refuses an artefact that
  references one it does not hold ("Could not resolve reference from
  structure ..."), so every reference names an artefact sent or held.
- **fmr.append-agencies-kept** (read-back): `FmrRegistry.submit` adds the
  agencies a held agency scheme lacks and keeps the rest, so the scheme
  reads back with its own fields and each agency the registry declared as
  the registry held them.

An artefact FMR holds as it is sent is ``unchanged``: FMR answers 200 with
no result for it. FMR counts every difference as other content, in a name,
a description, an annotation or an item, and the order of items; it takes a
resend whose annotations are only reordered, which the comparison here
counts as a difference. The artefact compared is the one written for the
target and read again (`_written.written`): the format leaves out what it
has no place for, such as a metadata structure's 2.1 targets, and FMR never
holds that. The held artefact is compared as the registry serves it, so a
difference `Expected.read_back` predicts is not one. A held artefact named
by its URN alone cannot be compared, and is expected refused.

An agency scheme sent is expected accepted, or unchanged when the registry
declares every agency it sends. An artefact that references a refused one,
or whose agency a refused scheme declares, follows it.

An artefact the load sends under ``replace`` (`Applied.expected_for`'s
``replace``, the ``fmr.held-version`` answers) is not refused as
``fmr.append-held``: FMR adds a version it does not hold beside the ones it
holds. It is judged as `_fmr_replace` judges a version, against the stable
versions held when it arrives (``fmr.lower-version``,
``fmr.version-increment``), and for its maintainer and its references as
every artefact here is.

Sent as one message (``granularity="message"``), the agency schemes still go
first, one POST each, and FMR judges the rest together against what it held
before: versions sent together do not refuse each other, and one refusal
refuses every artefact of the message (`as_one_message`).
"""

# GH-673 holds the probes behind fmr.append-held, and GH-674 those behind
# fmr.append-agency; `bench/fmr/registry_rules.py` records both.

from collections.abc import Collection, Mapping
from typing import TypeIs

import attrs

from sdmxlib.migration import _fmr, _fmr_replace
from sdmxlib.migration._agencies import ROOT_KEPT
from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._types import Change, Expected, RuleEntry, Target, registry_change
from sdmxlib.migration._walk import fields
from sdmxlib.migration._written import written
from sdmxlib.model._order import agency_declarations, submission_order
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ItemList, SupportsId
from sdmxlib.model.diff import diff, parse_path
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.outbound import binds, outbound_refs
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import version_key

HELD = "fmr.append-held"
AGENCY = "fmr.append-agency"
REFERENCE = "fmr.append-reference"
AGENCIES_KEPT = "fmr.append-agencies-kept"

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
            "FMR refuses an artefact whose agency it does not declare, which an append meets when no agency "
            "scheme sent declares it."
        ),
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
    RuleEntry(
        id=REFERENCE,
        title="Append of a reference the registry cannot resolve",
        explanation="FMR refuses an artefact that references one it does not hold and the load does not send.",
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
    registry_change(
        AGENCIES_KEPT,
        "Held agencies kept",
        (
            "An append adds the agencies a held agency scheme lacks, so the scheme and every agency the "
            "registry declared read back as the registry held them."
        ),
        _EVIDENCE,
    ),
)

#: An artefact across its versions, as FMR holds it: class, agency, upper-cased id.
type _Family = tuple[str, str, str]

#: The fields of an agency scheme that read back as the registry held them,
#: beside the agencies it declared.
_SCHEME_FIELDS = (
    "name",
    "description",
    "annotations",
    "valid_from",
    "valid_to",
    "uri",
    "links",
    "is_external_reference",
    "service_url",
    "structure_url",
    "is_partial_language",
    "is_partial",
)


def expected(
    message: StructureMessage,
    replacing: Mapping[str, Expected],
    *,
    held: Collection[str],
    content: Mapping[str, MaintainableArtefact],
    only: Collection[str] | None,
    target: Target,
    whole: bool = False,
    replace: Collection[str] = (),
) -> dict[str, Expected]:
    """What FMR is expected to do with each artefact of *message* sent under ``append``, in the order sent.

    Args:
        message: The migrated message.
        replacing: What FMR does with each artefact under ``replace``
            (`Applied.expected`); a refusal there stands.
        held: The URNs the registry holds before the load, an agency it
            declares by its own URN.
        content: The held artefacts whose content is known, as the registry
            serves them, by URN; each is held whether or not *held* names it.
        only: The URNs sent; None for every artefact.
        target: The target the message is written for; each artefact is
            compared with the held one as `written` gives it.
        whole: Whether the artefacts that are not agency schemes go as one
            message, as ``granularity="message"`` sends them.
        replace: The URNs sent under ``replace``, one POST each.
    """
    state = _State(
        content={urn.upper(): artefact for urn, artefact in content.items()},
        declares=agency_declarations(message),
        sent={str(artefact_urn(a)) for a in message.all_artefacts()} if only is None else set(only),
        target=target,
        replace=frozenset(replace),
    )
    state.read_steps(message)
    for urn in (*held, *content):
        state.hold(SdmxUrn.parse(urn))
    for scheme in content.values():
        if isinstance(scheme, AgencyScheme):
            for agency in scheme.agencies:
                state.known.add(_agency_urn(scheme.agency_id, agency.id).upper())
    found: dict[str, Expected] = {}
    together: dict[str, Expected] = {}
    for artefact in submission_order(message):
        urn = str(artefact_urn(artefact))
        if urn not in state.sent or not isinstance(artefact, MaintainableArtefact):
            continue
        first = replacing.get(urn, Expected(urn=urn, verdict="accepted"))
        verdict = first if first.verdict == "refused" else state.judge(artefact, first)
        if whole and not isinstance(artefact, AgencyScheme):
            # Judged against what FMR held before the message, so it is not held for the next one.
            together[urn] = verdict
        elif verdict.verdict == "refused":
            state.refused[urn] = SdmxUrn.parse(urn)
        else:
            state.accept(urn, SdmxUrn.parse(verdict.held or urn))
        found[urn] = verdict
    return {**found, **as_one_message(together)}


def as_one_message(found: Mapping[str, Expected]) -> dict[str, Expected]:
    """*found*, with every artefact refused when one is: FMR takes a message whole or refuses it whole.

    An artefact refused for its own reason keeps it. Every other one
    follows the first refused in the order sent, the one FMR's answer names.
    """
    cause = next((urn for urn, verdict in found.items() if verdict.verdict == "refused"), None)
    if cause is None:
        return dict(found)
    reason = f"it is sent in one message with {cause}, which the target refuses"
    return {
        urn: verdict
        if verdict.verdict == "refused"
        else Expected(urn=urn, verdict="refused", reason=reason, follows=cause)
        for urn, verdict in found.items()
    }


class _State:
    """What FMR holds and has refused as an append load goes."""

    def __init__(
        self,
        *,
        content: dict[str, MaintainableArtefact],
        declares: Mapping[str, str],
        sent: set[str],
        target: Target,
        replace: frozenset[str] = frozenset(),
    ) -> None:
        #: Every URN held, upper-cased as FMR holds an id. FMR declares SDMX before any load.
        self.known: set[str] = {_agency_urn("SDMX", "SDMX").upper()}
        #: The held artefacts whose content is known, by upper-cased URN.
        self.content = content
        #: The versions held of each artefact.
        self.versions: dict[_Family, set[str]] = {}
        #: The highest stable version held of each artefact.
        self.stable: dict[_Family, str] = {}
        #: Each artefact refused so far in this load.
        self.refused: dict[str, SdmxUrn[object]] = {}
        #: An agency, as a maintainer spells it, to the message's scheme declaring it.
        self.declares = declares
        self.sent = sent
        self.target = target
        #: What each artefact sent names in a reference to it.
        self.sending = [SdmxUrn.parse(urn) for urn in sent]
        #: The URNs sent under ``replace``.
        self.replace = replace
        #: The highest stable version held in each major of each artefact, as ``replace`` judges a version.
        self.latest: dict[tuple[str, str, str, str], str] = {}
        #: The stable versions held of each artefact whose content is known, and each sent one's, by URN.
        self.below: dict[_Family, list[_fmr._Final]] = {}
        self.shapes: dict[str, _fmr._Final] = {}
        self.hold(AgencyScheme.urn_for(agency="SDMX", id="AGENCIES", version="1.0"))

    def hold(self, urn: SdmxUrn[object]) -> None:
        """Count *urn* as held, and as its artefact's stable version when it is the highest one."""
        self.known.add(str(urn).upper())
        if urn.item_id is not None:
            return
        _fmr_replace.hold(self.latest, urn)
        family = _family(urn)
        self.versions.setdefault(family, set()).add(urn.version)
        if not stable(urn.version):
            return
        highest = self.stable.get(family)
        if highest is None or version_key(highest) < version_key(urn.version):
            self.stable[family] = urn.version

    def read_steps(self, message: StructureMessage) -> None:
        """Read what judges a version sent under ``replace`` for its step: its content, and that of each one held."""
        if not self.replace:
            return
        self.shapes = _fmr.stable_shapes(message)
        for urn, final in _fmr.stable_shapes(StructureMessage.containing(*self.content.values())).items():
            self.below.setdefault(_family(SdmxUrn.parse(urn)), []).append(final)

    def accept(self, urn: str, name: SdmxUrn[object]) -> None:
        """Count the artefact sent as *urn* as held under *name*, with its content when it is a stable version."""
        self.hold(name)
        shape = self.shapes.get(urn)
        if shape is not None:
            self.below.setdefault(_family(name), []).append(shape)

    def judge(self, artefact: MaintainableArtefact, first: Expected) -> Expected:
        """*first*, or what ``append`` makes of it: a refusal, or unchanged."""
        urn = first.urn
        agency = self._agency(artefact, urn)
        if agency is not None:
            return agency
        references = outbound_refs(artefact)
        for reference in references:
            follows = next((text for text, gone in self.refused.items() if binds(reference, gone)), None)
            if follows is not None and follows != urn:
                reason = f"it references {follows}, which the target refuses"
                return Expected(urn=urn, verdict="refused", reason=reason, follows=follows)
        if isinstance(artefact, AgencyScheme):
            return self._scheme(artefact, first)
        name = SdmxUrn.parse(first.held or urn)
        if urn in self.replace:
            refusal = _fmr_replace.lower(first, name, self.latest) or _fmr_replace.short(
                first, self.shapes.get(urn), self.below.get(_family(name), ())
            )
            if refusal is not None:
                return refusal
        elif str(name).upper() in self.known:
            return self._resent(artefact, first, self.content.get(str(name).upper()))
        elif (highest := self.stable.get(_family(name))) is not None:
            reason = f"FMR holds it at the stable version {highest}, and under append refuses every other version"
            return Expected(urn=urn, verdict="refused", rule=HELD, reason=reason)
        dangling = next((ref for ref in references if not self._resolves(ref, name)), None)
        if dangling is not None:
            reason = f"it references {dangling}, which the load does not send and the registry does not hold"
            return Expected(urn=urn, verdict="refused", rule=REFERENCE, reason=reason)
        return first

    def _resent(self, artefact: MaintainableArtefact, first: Expected, held: MaintainableArtefact | None) -> Expected:
        """The verdict on an artefact the registry holds: unchanged when *held* is the artefact sent."""
        if held is None:
            reason = (
                "FMR holds it, and under append refuses an artefact it holds with other content; "
                "the held content was not given to compare"
            )
            return Expected(urn=first.urn, verdict="refused", rule=HELD, reason=reason)
        # The format leaves out what it has no place for, and FMR never holds that.
        sent = written(artefact, self.target)
        if sent is None:
            return first
        unpredicted = (path for path in diff(sent, held, ids=True) if not _predicted(path, first))
        differs = next(unpredicted, None) or _reordered(sent, held)
        if differs is not None:
            reason = f"FMR holds it with other content, at {differs}, and under append refuses that"
            return Expected(urn=first.urn, verdict="refused", rule=HELD, reason=reason)
        # One FMR holds under another id keeps the rule and reason that say so.
        return attrs.evolve(first, verdict="unchanged", reason=first.reason or "FMR holds it as it is sent")

    def _scheme(self, scheme: AgencyScheme, first: Expected) -> Expected:
        """The verdict on an agency scheme sent: its agencies are added to the one held, which keeps the rest."""
        urn = str(scheme.urn).upper()
        if urn not in self.known:
            return first
        held = self.content.get(urn)
        sent = written(scheme, self.target)
        if isinstance(sent, AgencyScheme):
            scheme = sent
        if isinstance(held, AgencyScheme):
            declared = set(held.agencies.ids())
            adding = [agency for agency in scheme.agencies if agency.id not in declared]
            paths = [parse_path(path)[1] for path in diff(scheme, held.add(adding), ids=True)]
        else:
            prefix = _agency_urn(scheme.agency_id, "").upper()
            declared = {known.removeprefix(prefix) for known in self.known if known.startswith(prefix)}
            adding = [agency for agency in scheme.agencies if agency.id.upper() not in declared]
            # FMR holds an agency id as sent, and `known` upper-cases it.
            kept = sorted({agency.id for agency in scheme.agencies if agency.id.upper() in declared} | declared)
            paths = [*_SCHEME_FIELDS, *(f"agencies[{agency}]" for agency in kept)]
        reason = "an append adds the agencies the held scheme lacks, and FMR keeps the rest of it as held"
        kept_changes = tuple(
            Change(rule=AGENCIES_KEPT, urn=first.urn, path=path, before=None, after=None, reason=reason, edits=())
            for path in dict.fromkeys(paths)
        )
        return Expected(
            urn=first.urn,
            verdict="accepted" if adding else "unchanged",
            reason=None if adding else "FMR declares every agency it sends",
            # `kept_changes` says what an append keeps; the replace prediction is not for this action.
            read_back=(*(change for change in first.read_back if change.rule != ROOT_KEPT), *kept_changes),
        )

    def _resolves(self, reference: SdmxUrn[object], own: SdmxUrn[object]) -> bool:
        """Whether *reference* names an artefact sent or held, or the artefact itself."""
        if reference.artefact_class == "AgencyScheme" or reference.item_id is not None:
            # A maintainer is `_agency`'s to judge, and an item no scheme class holds names no maintainable.
            return True
        if binds(reference, own) or any(binds(reference, sent) for sent in self.sending):
            return True
        held = self.versions.get(_family(reference), ())
        return any(binds(attrs.evolve(reference, id=reference.id.upper()), _as_held(reference, v)) for v in held)

    def _agency(self, artefact: MaintainableArtefact, urn: str) -> Expected | None:
        """The refusal of *artefact* for its maintainer, if FMR cannot resolve it."""
        scheme = self.declares.get(artefact.agency_id)
        if scheme == urn:
            return None
        if scheme is not None and scheme in self.refused:
            reason = f"{scheme} declares its agency, and the target refuses it"
            return Expected(urn=urn, verdict="refused", reason=reason, follows=scheme)
        if scheme is not None and scheme in self.sent:
            return None
        parent, _, agency = artefact.agency_id.rpartition(".")
        if _agency_urn(parent or "SDMX", agency).upper() in self.known:
            return None
        reason = (
            f"no agency scheme sent declares the agency {artefact.agency_id}, and the registry does not declare it"
            if scheme is None
            else f"{scheme} declares the agency {artefact.agency_id} and is not sent, "
            "and the registry does not declare it"
        )
        return Expected(urn=urn, verdict="refused", rule=AGENCY, reason=reason)


def _predicted(path: str, first: Expected) -> bool:
    """Whether *first* predicts the difference at *path* between an artefact sent and the registry's copy."""
    _, where, _ = parse_path(path)
    # FMR holds a maintainable id upper-cased, which `Expected.held` names.
    return (where == "id" and first.held is not None) or first.covers(path)


def _reordered(sent: MaintainableArtefact, held: MaintainableArtefact) -> str | None:
    """The first item list *held* has in another order than *sent*, as a path; None when every order agrees.

    `sl.diff` compares an item list by id, and FMR counts the order of a
    codelist's codes as content.
    """
    theirs = _item_order(held)
    for where, ids in _item_order(sent).items():
        other = theirs.get(where)
        if other is not None and ids != other and sorted(ids) == sorted(other):
            return f"{type(sent).__name__}.{where} (order)"
    return None


def _item_order(artefact: MaintainableArtefact) -> dict[str, list[str]]:
    """The ids of each item list of *artefact*, at any depth, in order, by its path."""
    return {
        f"{path}.{name}".removeprefix("."): value.ids()
        for path, name, value in fields(artefact, "")
        if _is_item_list(value)
    }


def _is_item_list(value: object) -> TypeIs[ItemList[SupportsId]]:
    """`isinstance(value, ItemList)`, with the item type a class check cannot state."""
    return isinstance(value, ItemList)


def _agency_urn(parent: str, agency: str) -> str:
    """The URN of *agency* as the agency scheme *parent* maintains declares it."""
    return f"urn:sdmx:org.sdmx.infomodel.base.Agency={parent}:AGENCIES(1.0).{agency}"


def _as_held(reference: SdmxUrn[object], version: str) -> SdmxUrn[object]:
    """The artefact *reference* names, at a *version* held, under the upper-cased id FMR holds."""
    return attrs.evolve(reference, id=reference.id.upper(), version=version)


def _family(urn: SdmxUrn[object]) -> _Family:
    return (urn.artefact_class, urn.agency, urn.id.upper())
