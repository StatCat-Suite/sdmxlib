"""The agency rule of a migration: every sub-agency declared by its parent's scheme.

A maintainer ``CA1.QOL`` is agency ``QOL`` declared in the agency scheme
``CA1`` maintains, ``CA1:AGENCIES(1.0)``. A registry resolves every
maintainer that way, and FMR refuses an artefact whose maintainer it cannot
resolve. .Stat NSI serves sub-agencies whose scheme it does not serve. The
scheme declaring ``CA1.QOL.X`` is itself maintained by ``CA1.QOL``, so every
agency above a maintainer needs declaring too.

- **agency.scheme** (change): the message's artefacts are maintained by
  sub-agencies their parent's scheme does not declare, and each has a name in
  ``agency_names``. The scheme is added with them, or the message's scheme is
  extended. A new scheme's own name is ``agency_names["CA1:AGENCIES"]``.
- **agency.unnamed** (blocked): such a sub-agency, or a scheme the message
  lacks, has no name in ``agency_names``. The IM requires both names, and the
  plan invents none. One `Blocked` per agency, at its URN in the scheme that
  must declare it, holding back what it maintains and what its sub-agencies
  do; the scheme still declares the agencies that have names. A new scheme
  with no name is one `Blocked` at the scheme, holding back what every
  agency it must declare maintains.
- **agency.unnamed** (change), with ``plan(..., unnamed="omit")``, for a plan
  made to test or preview: what each such block would hold back is left
  out instead, with what references it, as `omit_agencies` leaves it out.

A top-level agency such as ``CA1`` or ``UNICEF`` is declared in
``SDMX:AGENCIES``. When the message holds that scheme, as every .Stat NSI
space serves its own, the top-level agency of each maintainer is checked
against it the same way, named by ``agency_names["UNICEF"]``. When the
target is FMR, the agencies the registry's own ``SDMX:AGENCIES`` declares
count as declared too, since FMR adds the agencies sent to its own
(`declared_by_registry`): those of the ``SDMX:AGENCIES`` in
``plan(..., held=)``, each agency *held* names by its own URN, and ``SDMX``,
the one agency an FMR declares before anything is loaded. When the message
holds no ``SDMX:AGENCIES``, the ones FMR lacks go in a new one under FMR's
own name. For any other target and a message without the scheme, the
registry's own scheme declares the agency, so nothing is checked. An artefact
a caller's rule leaves out needs no agency.

- **fmr.root-agencies-kept** (read-back, for an FMR target): FMR 12.5.0
  adds the agencies a ``SDMX:AGENCIES`` sent under ``replace`` declares to
  its own and removes none, so the scheme reads back with each agency the
  registry declared and the message does not (`root_agencies_kept`).
  `Applied.expected` counts the agencies `declared_by_registry` gives for
  the plan's *held*, and `Applied.expected_for` those of the scheme it is
  given as held. FMR replaces any other agency scheme whole.

`omit_agencies` is a rule a caller adds (`Target(rules=...)`):

- **agency.omitted** (change): an artefact a named agency maintains, or one
  that references an artefact left out, is left out.
"""

from collections.abc import Iterable, Iterator, Mapping

from attrs import frozen

from sdmxlib.migration import _omit
from sdmxlib.migration._types import Add, Blocked, Change, Rule, RuleEntry, registry_change
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.istring import InternationalString, to_istring
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import Agency, AgencyScheme
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Blocked

#: The id and version every agency scheme has.
_SCHEME_ID = "AGENCIES"
_SCHEME_VERSION = "1.0"


#: The agency that maintains the scheme declaring the top-level agencies.
_ROOT = "SDMX"

#: The name an empty FMR gives its ``SDMX:AGENCIES``.
_FMR_ROOT_NAME = "SDMX Agency Scheme"


def declared_by_registry(held: Iterable[MaintainableArtefact | SdmxUrn[object] | str]) -> frozenset[str]:
    """The top-level agencies an FMR that holds *held* declares in its ``SDMX:AGENCIES``.

    Args:
        held: What the registry holds, as `plan` takes it: each artefact as
            the registry serves it, or its URN.

    Returns:
        ``SDMX``, each agency a ``SDMX:AGENCIES`` of *held* declares, and each
        agency *held* names by its own URN in that scheme. A ``SDMX:AGENCIES``
        named by URN alone declares nothing known.
    """
    # An FMR declares SDMX alone before a load. The sdmxio image loads 18 more
    # agencies as demo data unless FMR_LOAD_DEMO_DATA=false.
    declared = {_ROOT}
    for found in held:
        if isinstance(found, AgencyScheme):
            if (found.agency_id, found.id) == (_ROOT, _SCHEME_ID):
                declared.update(found.agencies.ids())
        elif not isinstance(found, MaintainableArtefact):
            urn = SdmxUrn.parse(str(found))
            if (urn.artefact_class, urn.agency, urn.id) == ("Agency", _ROOT, _SCHEME_ID) and urn.item_id is not None:
                declared.add(urn.item_id)
    return frozenset(declared)


#: The read-back rule for the agencies FMR keeps in its ``SDMX:AGENCIES``.
ROOT_KEPT = "fmr.root-agencies-kept"

#: The agency rules of an FMR target, for `rules`.
FMR_CATALOGUE: tuple[RuleEntry, ...] = (
    registry_change(
        ROOT_KEPT,
        "Registry's own agencies kept",
        (
            "FMR adds the agencies sent in SDMX:AGENCIES to the ones it declares and removes none, so the "
            "scheme reads back with the registry's other agencies too."
        ),
        "bench/fmr/registry_rules.py (back/SDMX-AGENCIES-ml30.xml)",
    ),
)


def root_agencies_kept(scheme: AgencyScheme, declared: Iterable[str]) -> tuple[Change, ...]:
    """A read-back change for each of *declared* that *scheme*, a ``SDMX:AGENCIES`` sent to FMR, lacks.

    Args:
        scheme: The scheme as sent.
        declared: The ids of the agencies the registry declares before the
            load.

    Returns:
        One change per agency the registry keeps, at ``agencies[<id>]``, as
        `sl.diff(sent, served, ids=True)` names it; none for another
        agency's scheme, which FMR replaces whole.
    """
    if (scheme.agency_id, scheme.id) != (_ROOT, _SCHEME_ID):
        return ()
    sent = set(scheme.agencies.ids())
    return tuple(
        Change(
            rule=ROOT_KEPT,
            urn=str(artefact_urn(scheme)),
            path=f"agencies[{agency}]",
            before=None,
            after=agency,
            reason="FMR keeps each agency its SDMX:AGENCIES declares that a replace does not send",
            edits=(),
        )
        for agency in sorted(set(declared) - sent)
    )


def findings(
    msg: StructureMessage,
    agency_names: Mapping[str, InternationalString],
    omitted: frozenset[str] = frozenset(),
    declared: frozenset[str] | None = None,
) -> Iterator[Finding]:
    """A finding per agency scheme the message's maintainers need and it does not hold whole.

    Args:
        msg: The message planned.
        agency_names: A name for each agency, and each new scheme, to declare.
        omitted: The URNs of the artefacts a caller's rule leaves out, whose
            maintainers need nothing declared.
        declared: The top-level agencies the target registry's own
            ``SDMX:AGENCIES`` declares beside the message's, for an FMR
            target (`declared_by_registry`); None for a target whose scheme
            is not known.
    """
    held = {scheme.agency_id: scheme for scheme in msg.agency_schemes if scheme.id == _SCHEME_ID}
    if declared is not None and _ROOT not in held:
        # The registry holds the scheme, so a new one keeps its name.
        agency_names = {f"{_ROOT}:{_SCHEME_ID}": to_istring({"en": _FMR_ROOT_NAME}), **agency_names}
    note = (
        ""
        if declared is None
        else f"; FMR's own SDMX:AGENCIES declares {len(declared)}, and FMR adds the agencies sent to them"
    )
    for parent, maintainers in _needed(msg, held, omitted, declared).items():
        context = _Scheme(msg, parent, held.get(parent), agency_names, omitted)
        yield from context.findings(maintainers, note if parent == _ROOT else "")


def _needed(
    msg: StructureMessage,
    held: Mapping[str, AgencyScheme],
    omitted: frozenset[str],
    declared: frozenset[str] | None,
) -> dict[str, list[str]]:
    """Each agency's parent, to the agencies the message's maintainers need it to declare and it does not."""
    root_known = _ROOT in held or declared is not None
    by_registry: frozenset[str] = frozenset() if declared is None else declared
    maintainers = {artefact.agency_id for artefact in msg.all_artefacts() if str(artefact_urn(artefact)) not in omitted}
    needed: dict[str, list[str]] = {}
    for maintainer in sorted(_with_ancestors(maintainers, top_level=root_known)):
        parent, dot, child = maintainer.rpartition(".")
        if not dot:
            if maintainer == _ROOT or not root_known or maintainer in by_registry:
                continue
            parent = _ROOT
        scheme = held.get(parent)
        if scheme is not None and child in scheme.agencies.ids():
            continue
        needed.setdefault(parent, []).append(maintainer)
    return needed


def _with_ancestors(maintainers: Iterable[str], *, top_level: bool) -> set[str]:
    """*maintainers* and every agency above one: ``CA1.QOL`` for ``CA1.QOL.X``, and ``CA1`` with *top_level*.

    The scheme declaring ``CA1.QOL.X`` is one ``CA1.QOL`` maintains, so
    ``CA1:AGENCIES`` must declare ``QOL`` though ``CA1.QOL`` maintains
    nothing else in the message.
    """
    found = set(maintainers)
    for maintainer in maintainers:
        parts = maintainer.split(".")
        found |= {".".join(parts[:depth]) for depth in range(1 if top_level else 2, len(parts))}
    return found


@frozen
class _Scheme:
    """One parent's agency scheme, which must declare agencies it does not."""

    msg: StructureMessage
    parent: str
    existing: AgencyScheme | None
    agency_names: Mapping[str, InternationalString]
    omitted: frozenset[str]

    @property
    def key(self) -> str:
        return f"{self.parent}:{_SCHEME_ID}"

    def findings(self, maintainers: list[str], note: str) -> Iterator[Finding]:
        """A block per agency with no name, a block for a new scheme with none, and the scheme with the rest."""
        for maintainer in maintainers:
            if maintainer not in self.agency_names:
                yield Blocked(
                    rule=UNNAMED_RULE,
                    urn=str(_agency_urn(self.parent, maintainer)),
                    reason=(
                        f"{self.key} must declare {maintainer}, and the IM requires a name for each agency; "
                        f"agency_names= has none for {maintainer}"
                    ),
                    holds=_maintained(self.msg, [maintainer], self.omitted),
                )
        if self.existing is None and self.key not in self.agency_names:
            yield Blocked(
                rule=UNNAMED_RULE,
                urn=str(AgencyScheme.urn_for(agency=self.parent, id=_SCHEME_ID, version=_SCHEME_VERSION)),
                reason=(
                    f"{self.key} must declare {', '.join(maintainers)}, and the IM requires a name for a new "
                    f"scheme; agency_names= has none for {self.key}"
                ),
                holds=_maintained(self.msg, maintainers, self.omitted),
            )
            return
        named = [maintainer for maintainer in maintainers if maintainer in self.agency_names]
        if named:
            yield self._declaring(named, note)

    def _declaring(self, named: list[str], note: str) -> Change:
        agencies = [Agency(id=m.rpartition(".")[2], name=self.agency_names[m]) for m in named]
        existing = self.existing
        scheme = (
            existing.add(agencies)
            if existing is not None
            else AgencyScheme(
                id=_SCHEME_ID,
                maintainer=self.parent,
                version=_SCHEME_VERSION,
                name=self.agency_names[self.key],
                agencies=agencies,
            )
        )
        return Change(
            rule="agency.scheme",
            urn=str(artefact_urn(scheme)),
            path="agencies",
            before=", ".join(existing.agencies.ids()) if existing is not None else None,
            after=", ".join(scheme.agencies.ids()),
            reason=f"{', '.join(named)} maintain artefacts, which needs {self.key} to declare them{note}",
            edits=(Add(artefact=scheme),),
        )


#: The rule id of an agency or scheme with no name.
UNNAMED_RULE = "agency.unnamed"

#: The agency rules `plan` runs, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="agency.scheme",
        title="Sub-agencies declared",
        explanation=(
            "A registry finds an artefact's maintainer in its parent's agency scheme, so each agency that "
            "maintains artefacts and has a name in agency_names= is declared there, adding the scheme if needed."
        ),
        produces=("change",),
        source="im",
    ),
    RuleEntry(
        id=UNNAMED_RULE,
        title="Agency with no name",
        explanation=(
            "An agency the load must declare has no name in agency_names=, and SDMX requires one, so what it "
            'maintains is blocked, or left out of a plan made with unnamed="omit".'
        ),
        produces=("blocked", "change"),
        source="im",
    ),
)


def unnamed_omissions(
    msg: StructureMessage,
    agency_names: Mapping[str, InternationalString],
    omitted: frozenset[str] = frozenset(),
    declared: frozenset[str] | None = None,
) -> Iterator[Change]:
    """An ``agency.unnamed`` `Change` leaving out each artefact an ``agency.unnamed`` block would hold back.

    Each artefact that references one left out is left out too, as
    `omit_agencies` does, so the result never names an artefact it does not
    hold. The arguments are `findings`'s.
    """
    why: dict[str, str] = {}
    for finding in findings(msg, agency_names, omitted, declared):
        if isinstance(finding, Blocked) and finding.rule == UNNAMED_RULE:
            missing = SdmxUrn.parse(finding.urn)
            named = f"{missing.agency}:{missing.id}" if missing.item_id is None else missing.item_id
            for urn in finding.holds:
                why.setdefault(urn, f"{named} has no name in agency_names=, and the plan leaves out what it holds back")
    return _omit.omitted(msg, why, UNNAMED_RULE)


def _agency_urn(parent: str, maintainer: str) -> SdmxUrn[Agency]:
    """The URN of *maintainer* as *parent*'s agency scheme declares it."""
    return SdmxUrn[Agency]("base", "Agency", parent, _SCHEME_ID, _SCHEME_VERSION, item_id=maintainer.rpartition(".")[2])


def _maintained(msg: StructureMessage, maintainers: Iterable[str], omitted: frozenset[str]) -> tuple[str, ...]:
    """The URN of each artefact of *msg* that *maintainers* or their sub-agencies maintain, in message order."""
    prefixes = tuple(f"{maintainer}." for maintainer in maintainers)
    exact = frozenset(maintainers)
    return tuple(
        urn
        for artefact in msg.all_artefacts()
        if (urn := str(artefact_urn(artefact))) not in omitted
        and (artefact.agency_id in exact or artefact.agency_id.startswith(prefixes))
    )


#: The rule id of `omit_agencies`'s changes.
OMIT_RULE = "agency.omitted"

#: `omit_agencies`'s rule, for `rules`.
OMIT_ENTRY = RuleEntry(
    id=OMIT_RULE,
    title="Agency left out",
    explanation=(
        "An artefact an agency the caller names maintains, such as a test agency's, is left out, with every "
        "artefact that references it."
    ),
    produces=("change",),
    source="caller",
)


def omit_agencies(*agencies: str) -> Rule:
    """A rule that leaves out what *agencies* maintain, and what references it.

    For test and training agencies a registry should not receive. Each
    artefact one of *agencies* maintains is left out and, repeatedly until
    nothing changes, so is each artefact that references one left out, so the
    result never names an artefact it does not hold. Each is a `Change` of
    rule ``agency.omitted`` with an `Omit` edit.

    Args:
        agencies: The maintainers to leave out, such as ``"TEST"``. A
            sub-agency is named in full (``"CA1.TEST"``); naming a parent does
            not leave out its sub-agencies.

    Returns:
        The rule, for `Target(rules=...)`.
    """
    left_out = frozenset(agencies)

    def find(msg: StructureMessage) -> Iterator[Change]:
        why = {
            str(artefact_urn(artefact)): f"maintained by {artefact.agency_id}, which the caller leaves out"
            for artefact in msg.all_artefacts()
            if artefact.agency_id in left_out
        }
        return _omit.omitted(msg, why, OMIT_RULE)

    return Rule(find=find, catalogue=[OMIT_ENTRY])
