"""The version rules of a 2.1 → 3.x migration (GH-399).

SDMX 2.1 versions are ``X.Y`` with a separate ``isFinal`` flag. SDMX 3.0
reads finality from the version itself: ``X.Y.Z`` is final, ``X.Y.Z-draft``
is not, and the flag is gone. So for each artefact a migration holds:

- **version.semantic** (change): a final ``X.Y`` becomes ``X.Y.0``.
- **version.non-final** (question): a non-final ``X.Y`` (``isFinal="false"``,
  or absent, its default) becomes ``X.Y.0-draft``, or ``X.Y.0`` if a person
  decides it is final, or is left out.
- **version.semantic-non-final** (question): an ``X.Y.Z`` that 2.1 declares
  ``isFinal="false"``, which 3.x would read as final, becomes
  ``X.Y.Z-draft``, or stays ``X.Y.Z`` and final, or is left out.
- **version.is-final-dropped** (change): the 2.1 flag is cleared, since no 3.x
  format carries it.

The model keeps the 2.1 flag (`legacy_is_final`) only where it disagrees
with the finality the version implies, so None on ``X.Y`` means non-final and
None on ``X.Y.Z`` means final.
- **version.2.1-only** (blocked): ``1.03`` or ``1.2.3.4`` have no 3.x form.
- **version.unit-scheme** (blocked): an organisation unit scheme at a version
  other than ``1.0``, which 3.x prohibits.

And for each artefact the message references without holding it:

- **version.external** (question): ``X.Y`` becomes ``X.Y.0``, ``X.Y.0-draft``,
  or is left as it is. The plan cannot see the flag, so it recommends none.

Organisation schemes are left alone: every format fixes the agency, data
provider, data consumer and metadata provider schemes at ``1.0``, and 3.x
writes none of them with a version.
"""

import re
from collections.abc import Iterator

from sdmxlib.migration._types import Blocked, Change, Move, Omit, Option, Question, RuleEntry, SetField, asked
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.rewrite import annotation_urns
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.validation import _collect_refs
from sdmxlib.model.version import compliance

#: The organisation schemes, which SDMX 3.x writes with no version.
_UNVERSIONED = frozenset(
    {"AgencyScheme", "DataProviderScheme", "DataConsumerScheme", "MetadataProviderScheme", "OrganisationUnitScheme"}
)

#: SDMX-ML 3.0's `LegacyVersionNumberType`: one or two numeric parts.
_LEGACY = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?\Z")

type Finding = Change | Question | Blocked

_OMIT = "left out of the result; references to it keep naming its 2.1 version"

#: The version rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="version.semantic",
        title="Final version numbered for 3.0",
        explanation="A final 2.1 version X.Y becomes X.Y.0, since SDMX 3.0 numbers versions in three parts.",
        produces=("change",),
        source="im",
    ),
    RuleEntry(
        id="version.non-final",
        title="Non-final version",
        explanation=(
            "A 2.1 version X.Y that is not final becomes a 3.0 draft, or a final version, or is left out, "
            "as a person decides."
        ),
        produces=("question",),
        source="im",
        options={
            "draft": "moves to X.Y.0-draft, a draft as in 2.1; references follow",
            "final": "moves to X.Y.0, final from now on; references follow",
            "omit": _OMIT,
        },
    ),
    RuleEntry(
        id="version.semantic-non-final",
        title="Non-final three-part version",
        explanation=(
            "A 2.1 version X.Y.Z marked not final would read as final in SDMX 3.0, so it becomes a draft, "
            "or stays final, or is left out, as a person decides."
        ),
        produces=("question",),
        source="im",
        options={
            "draft": "moves to X.Y.Z-draft, a draft as in 2.1; references follow",
            "final": "stays X.Y.Z, final from now on",
            "omit": _OMIT,
        },
    ),
    RuleEntry(
        id="version.is-final-dropped",
        title="isFinal flag removed",
        explanation="SDMX 3.0 reads whether a version is final from its number, so the 2.1 isFinal flag is removed.",
        produces=("change",),
        source="im",
    ),
    RuleEntry(
        id="version.2.1-only",
        title="Version with no 3.0 form",
        explanation=(
            "A version such as 1.03 or 1.2.3.4 has no SDMX 3.0 form, so the artefact cannot move until it is given one."
        ),
        produces=("blocked",),
        source="im",
    ),
    RuleEntry(
        id="version.unit-scheme",
        title="Organisation unit scheme at another version",
        explanation=(
            "SDMX 3.0 holds an organisation unit scheme only at version 1.0, so one at another version cannot "
            "move until its units are in a scheme at 1.0."
        ),
        produces=("blocked",),
        source="im",
    ),
    RuleEntry(
        id="version.external",
        title="Version of an artefact held elsewhere",
        explanation=(
            "The message references an artefact it does not hold, at a 2.1 version whose finality the plan "
            "cannot see, so a person decides which 3.0 version its references name."
        ),
        produces=("question",),
        source="im",
        options={
            "final": "references name X.Y.0",
            "draft": "references name X.Y.0-draft",
            "leave": "references keep X.Y, which resolves only where that version is loaded",
        },
    ),
)

#: Each rule here that asks, and the option ids its questions take, so a
#: policy can be checked before any message is planned.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)


def findings(msg: StructureMessage, *, annotation_refs: frozenset[str] = frozenset()) -> Iterator[Finding]:
    """Every version finding for *msg*, held artefacts first, then the ones it only references.

    An annotation of a type in *annotation_refs* whose title is a URN counts as
    a reference, so an artefact only an annotation names is asked about too.
    """
    held: set[str] = set()
    for artefact in msg.all_artefacts():
        urn = _urn_of(artefact)
        held.add(str(urn))
        yield from _held(artefact, urn)
    yield from _external(msg, held, annotation_refs)


def _held(artefact: SupportsUrn, urn: SdmxUrn[object]) -> Iterator[Finding]:
    version = urn.version
    if urn.artefact_class in _UNVERSIONED:
        if urn.artefact_class == "OrganisationUnitScheme" and version != "1.0":
            yield Blocked(
                rule="version.unit-scheme",
                urn=str(urn),
                reason=(
                    f"SDMX 3.x prohibits a version on an organisation unit scheme, so {version!r} has no 3.x form; "
                    "move its units to a scheme at 1.0"
                ),
            )
        return
    if compliance(version) == {"2.1"}:
        yield Blocked(
            rule="version.2.1-only",
            urn=str(urn),
            reason=(
                f"version {version!r} is valid only in SDMX 2.1; name its 3.x version with "
                "`add_all(..., rewrite_version=...)` or `sl.versions.strip_leading_zeros` first"
            ),
        )
        return
    # 14 of the 30 artefact classes carry the 2.1 flag; the rest read as None.
    flag: bool | None = getattr(artefact, "legacy_is_final", None)
    if flag is not None:
        yield Change(
            rule="version.is-final-dropped",
            urn=str(urn),
            path="legacy_is_final",
            before=str(flag),
            after=None,
            reason="SDMX 3.x has no isFinal; finality is read from the version",
            edits=(SetField(urn=urn, name="legacy_is_final", value=None),),
        )
    if not _LEGACY.match(version):
        if flag is False:
            yield _semantic_non_final(urn)
        return
    semantic = _semantic(version)
    if flag:
        yield Change(
            rule="version.semantic",
            urn=str(urn),
            path="version",
            before=version,
            after=semantic,
            reason=f"a final 2.1 artefact is final in 3.x at a semantic version, {semantic}",
            edits=(Move(old=urn, new=_at(urn, semantic)),),
        )
        return
    draft = f"{semantic}-draft"
    yield Question(
        key=f"version.non-final@{urn}",
        rule="version.non-final",
        urn=str(urn),
        question=f"{urn.agency}:{urn.id}({version}) is not final in 2.1. Which 3.x version does it move to?",
        options=(
            Option(
                id="draft",
                consequence=f"moves to {draft}, a draft as in 2.1; references follow",
                edits=(Move(old=urn, new=_at(urn, draft)),),
            ),
            Option(
                id="final",
                consequence=f"moves to {semantic}, final from now on; references follow",
                edits=(Move(old=urn, new=_at(urn, semantic)),),
            ),
            _omit(urn),
        ),
        recommended="draft",
    )


def _semantic_non_final(urn: SdmxUrn[object]) -> Question:
    draft = f"{urn.version}-draft"
    return Question(
        key=f"version.semantic-non-final@{urn}",
        rule="version.semantic-non-final",
        urn=str(urn),
        question=(
            f"{urn.agency}:{urn.id}({urn.version}) is isFinal=false in 2.1, and 3.x reads {urn.version} as final. "
            "Which 3.x version does it move to?"
        ),
        options=(
            Option(
                id="draft",
                consequence=f"moves to {draft}, a draft as in 2.1; references follow",
                edits=(Move(old=urn, new=_at(urn, draft)),),
            ),
            Option(id="final", consequence=f"stays {urn.version}, final from now on", edits=()),
            _omit(urn),
        ),
        recommended="draft",
    )


def _omit(urn: SdmxUrn[object]) -> Option:
    return Option(
        id="omit",
        consequence="left out of the result; references to it keep naming it at its 2.1 version",
        edits=(Omit(urn=urn),),
    )


def _external(msg: StructureMessage, held: set[str], annotation_refs: frozenset[str]) -> Iterator[Finding]:
    """One question per artefact *msg* references at a 2.1 version and does not hold."""
    asked: set[str] = set()
    for urn in _referenced(msg, annotation_refs):
        owner = _owner(urn)
        key = str(owner)
        if key in held or key in asked or owner.artefact_class in _UNVERSIONED:
            continue
        if urn.is_latest or not _LEGACY.match(owner.version):
            continue
        asked.add(key)
        semantic = _semantic(owner.version)
        yield Question(
            key=f"version.external@{owner}",
            rule="version.external",
            urn=key,
            question=(
                f"{owner.agency}:{owner.id}({owner.version}) is referenced and not in the message, so its "
                "isFinal is unknown. Which 3.x version do references to it name?"
            ),
            options=(
                Option(
                    id="final",
                    consequence=f"references name {semantic}",
                    edits=(Move(old=owner, new=_at(owner, semantic)),),
                ),
                Option(
                    id="draft",
                    consequence=f"references name {semantic}-draft",
                    edits=(Move(old=owner, new=_at(owner, f"{semantic}-draft")),),
                ),
                Option(
                    id="leave",
                    consequence=(f"references keep {owner.version}, which resolves only where that version is loaded"),
                    edits=(),
                ),
            ),
        )


def _referenced(msg: StructureMessage, annotation_refs: frozenset[str]) -> Iterator[SdmxUrn[object]]:
    """Every URN *msg*'s artefacts reference: their `Ref`s, then the annotation URNs *annotation_refs* names."""
    for artefact in msg.all_artefacts():
        label = f"{artefact.sdmx_class}:{artefact.agency_id}:{artefact.id}"
        for _, ref in _collect_refs(artefact, label):
            yield ref.urn
        yield from annotation_urns(artefact, annotation_refs)


def _semantic(version: str) -> str:
    """``X`` or ``X.Y`` as the three-part ``X.Y.0``."""
    parts = version.split(".")
    return ".".join([*parts, *["0"] * (3 - len(parts))])


def _at(urn: SdmxUrn[object], version: str) -> SdmxUrn[object]:
    return SdmxUrn[object](
        package=urn.package, artefact_class=urn.artefact_class, agency=urn.agency, id=urn.id, version=version
    )


def _urn_of(artefact: SupportsUrn) -> SdmxUrn[object]:
    return SdmxUrn.parse(str(artefact_urn(artefact)))


def _owner(urn: SdmxUrn[object]) -> SdmxUrn[object]:
    try:
        return urn.owner()
    except ValueError:
        return urn
