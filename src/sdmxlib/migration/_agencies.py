"""The agency rule of a migration: every sub-agency declared by its parent's scheme (GH-399).

A maintainer ``CA1.QOL`` is agency ``QOL`` declared in the agency scheme
``CA1`` maintains, ``CA1:AGENCIES(1.0)``. A registry resolves every
maintainer that way, and FMR refuses an artefact whose maintainer it cannot
resolve. .Stat NSI serves sub-agencies whose scheme it does not serve.

- **agency.scheme** (change): the message's artefacts are maintained by
  sub-agencies their parent's scheme does not declare, and each has a name in
  ``agency_names``. The scheme is added with them, or the message's scheme is
  extended. A new scheme's own name is ``agency_names["CA1:AGENCIES"]``.
- **agency.unnamed** (blocked): such a sub-agency, or a scheme the message
  lacks, has no name in ``agency_names``. The IM requires both names, and the
  plan invents none.

A top-level agency such as ``CA1`` or ``UNICEF`` is declared in
``SDMX:AGENCIES``. When the message holds that scheme, as every .Stat NSI
space serves its own, the top-level agency of each maintainer is checked
against it the same way, named by ``agency_names["UNICEF"]``. When the
target is FMR 12.5.0, the 19 agencies an empty FMR declares there
(`FMR_ROOT_AGENCIES`) count as declared too, since FMR adds the agencies sent
to its own; when the message holds no ``SDMX:AGENCIES``, the ones FMR lacks go
in a new one under FMR's own name (GH-464). For any other target and a
message without the scheme, the registry's own scheme declares the agency, so
nothing is checked. An artefact a caller's rule leaves out needs no agency (GH-440).

`omit_agencies` is a rule a caller adds (`Target(rules=...)`):

- **agency.omitted** (change): an artefact a named agency maintains, or one
  that references an artefact left out, is left out.
"""

from collections.abc import Iterator, Mapping

from sdmxlib.migration._omit import omitted
from sdmxlib.migration._types import Add, Blocked, Change, Rule
from sdmxlib.model.istring import InternationalString, to_istring
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.organisation import Agency, AgencyScheme
from sdmxlib.model.ref import artefact_urn

type Finding = Change | Blocked

#: The id and version every agency scheme has.
_SCHEME_ID = "AGENCIES"
_SCHEME_VERSION = "1.0"


#: The agency that maintains the scheme declaring the top-level agencies.
_ROOT = "SDMX"

#: The name an empty FMR gives its ``SDMX:AGENCIES``.
_FMR_ROOT_NAME = "SDMX Agency Scheme"

#: The agencies an empty FMR declares in ``SDMX:AGENCIES``, per `Target.registry`,
#: as `tests/integration/cassettes/test_fmr_submit` recorded them before adding any.
FMR_ROOT_AGENCIES: Mapping[str, frozenset[str]] = {
    "fmr-12.5.0": frozenset(
        {
            "SDMX",
            "IMF",
            "ESTAT",
            "UIS",
            "OECD",
            "METATECH",
            "ILO",
            "IBGE",
            "NG_NSB",
            "GW_INE",
            "BT_NSB",
            "WB",
            "IAEG",
            "BIS",
            "ONS",
            "ECB",
            "EUROSTAT",
            "MT",
            "GCCSTAT",
        }
    ),
}


def findings(
    msg: StructureMessage,
    agency_names: Mapping[str, InternationalString],
    omitted: frozenset[str] = frozenset(),
    registry: str | None = None,
) -> Iterator[Finding]:
    """A finding per agency scheme the message's maintainers need and it does not hold whole.

    Args:
        msg: The message planned.
        agency_names: A name for each agency, and each new scheme, to declare.
        omitted: The URNs of the artefacts a caller's rule leaves out, whose
            maintainers need nothing declared.
        registry: The target registry (`Target.registry`), whose own
            ``SDMX:AGENCIES`` declares top-level agencies beside the
            message's.
    """
    held = {scheme.agency_id: scheme for scheme in msg.agency_schemes if scheme.id == _SCHEME_ID}
    root_key = f"{_ROOT}:{_SCHEME_ID}"
    declared_by_registry = FMR_ROOT_AGENCIES.get(registry or "", frozenset())
    if declared_by_registry and _ROOT not in held:
        # The registry holds the scheme, so a new one keeps its name.
        agency_names = {root_key: to_istring({"en": _FMR_ROOT_NAME}), **agency_names}
    root_known = _ROOT in held or bool(declared_by_registry)
    maintainers = {artefact.agency_id for artefact in msg.all_artefacts() if str(artefact_urn(artefact)) not in omitted}
    needed: dict[str, list[str]] = {}
    for maintainer in sorted(maintainers | {m.partition(".")[0] for m in maintainers if root_known}):
        parent, dot, child = maintainer.rpartition(".")
        if not dot:
            if maintainer == _ROOT or not root_known or maintainer in declared_by_registry:
                continue
            parent = _ROOT
        scheme = held.get(parent)
        if scheme is not None and child in scheme.agencies.ids():
            continue
        needed.setdefault(parent, []).append(maintainer)
    for parent, maintainers in needed.items():
        scheme_key = f"{parent}:{_SCHEME_ID}"
        unnamed = [maintainer for maintainer in maintainers if maintainer not in agency_names]
        if parent not in held and scheme_key not in agency_names:
            unnamed.append(scheme_key)
        urn = str(AgencyScheme.urn_for(agency=parent, id=_SCHEME_ID, version=_SCHEME_VERSION))
        if unnamed:
            yield Blocked(
                rule="agency.unnamed",
                urn=urn,
                reason=(
                    f"{scheme_key} must declare {', '.join(maintainers)}, and the IM requires a name for each "
                    f"agency and for a new scheme; agency_names= has none for {', '.join(unnamed)}"
                ),
            )
            continue
        agencies = [
            Agency(id=maintainer.rpartition(".")[2], name=agency_names[maintainer]) for maintainer in maintainers
        ]
        existing = held.get(parent)
        scheme = (
            existing.add(agencies)
            if existing is not None
            else AgencyScheme(
                id=_SCHEME_ID,
                maintainer=parent,
                version=_SCHEME_VERSION,
                name=agency_names[scheme_key],
                agencies=agencies,
            )
        )
        reason = f"{', '.join(maintainers)} maintain artefacts, which needs {parent}:{_SCHEME_ID} to declare them"
        if parent == _ROOT and declared_by_registry:
            reason += f"; {registry} declares {len(declared_by_registry)} of its own and adds the agencies sent to them"
        yield Change(
            rule="agency.scheme",
            urn=str(artefact_urn(scheme)),
            path="agencies",
            before=", ".join(existing.agencies.ids()) if existing is not None else None,
            after=", ".join(scheme.agencies.ids()),
            reason=reason,
            edits=(Add(artefact=scheme),),
        )


#: The rule id of `omit_agencies`'s changes.
OMIT_RULE = "agency.omitted"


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
        return omitted(msg, why, OMIT_RULE)

    return Rule(find=find)
