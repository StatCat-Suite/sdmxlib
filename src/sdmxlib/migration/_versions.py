"""The version rules of a 2.1 → 3.x migration.

SDMX 2.1 versions are ``X.Y`` with a separate ``isFinal`` flag. SDMX 3.0
reads finality from the version itself: ``X.Y.Z`` is final, ``X.Y.Z-draft``
is not, and the flag is gone. So for each artefact a migration holds:

- **version.semantic** (change): a final ``X.Y`` becomes ``X.Y.0``.
- **version.semantic-clash** (question): an ``X.Y`` whose ``X.Y.0`` the
  message holds too, as 2.1 allows: two versions of one artefact. It is
  kept at ``X.Y``, moved to the next minor version at which the message
  holds none of the artefact's versions (a draft there when ``X.Y`` is not
  final), left out with references naming ``X.Y.0``, or left out. The question
  carries the two versions' differences and recommends none, so a person
  or a policy decides.
- **version.semantic-clash** (blocked): two legacy versions, such as ``1``
  and ``1.0``, that would both become one semantic version.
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
from collections.abc import Callable, Iterable, Iterator, Mapping

import attrs

from sdmxlib.migration._types import Blocked, Change, Move, Omit, Option, Question, RuleEntry, SetField, asked
from sdmxlib.model._references import collect_refs
from sdmxlib.model.diff import diff
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.rewrite import annotation_urns
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import compliance

#: The organisation schemes, which SDMX 3.x writes with no version.
_UNVERSIONED = frozenset(
    {"AgencyScheme", "DataProviderScheme", "DataConsumerScheme", "MetadataProviderScheme", "OrganisationUnitScheme"}
)

#: SDMX-ML 3.0's `LegacyVersionNumberType`: one or two numeric parts.
_LEGACY = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?\Z")

type Finding = Change | Question | Blocked

#: `attrs.evolve` for an artefact whose class the checker cannot see here.
_evolve: Callable[..., object] = attrs.evolve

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
        id="version.semantic-clash",
        title="Legacy and semantic version of one artefact",
        explanation=(
            "2.1 can hold an artefact at X.Y and at X.Y.0, and SDMX 3.0 numbers X.Y as X.Y.0, so a person "
            "decides what X.Y becomes, and two legacy versions that would become one, such as 1 and 1.0, "
            "block until one has another version."
        ),
        produces=("question", "blocked"),
        source="im",
        options={
            "keep-legacy": "stays X.Y, a two-part version 3.x reads as not final",
            "bump": "moves to the next minor version nothing holds; references follow",
            "keep-semantic": "left out; references to it name X.Y.0 instead",
            "omit": _OMIT,
        },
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
    held = {str(_urn_of(artefact)): artefact for artefact in msg.all_artefacts()}
    shared = _shared(held)
    blocked = {urn for urns in shared.values() for urn in urns}
    bumps: set[str] = set()
    for text, artefact in held.items():
        if text in blocked:
            continue
        yield from _held(artefact, _urn_of(artefact), held, bumps)
    for target, urns in shared.items():
        shown = " and ".join(f"{urn.version}" for urn in map(SdmxUrn.parse, urns))
        for text in urns:
            yield Blocked(
                rule="version.semantic-clash",
                urn=text,
                reason=(
                    f"versions {shown} would all become {SdmxUrn.parse(target).version}; give all but one of "
                    "them another version with sl.rewrite first"
                ),
            )
    yield from _external(msg, set(held), annotation_refs)


def _shared(held: Mapping[str, SupportsUrn]) -> dict[str, list[str]]:
    """Each semantic URN two or more held legacy versions would move to, with theirs."""
    by_target: dict[str, list[str]] = {}
    for text in held:
        urn = SdmxUrn.parse(text)
        if urn.artefact_class in _UNVERSIONED or not _LEGACY.match(urn.version):
            continue
        by_target.setdefault(str(_at(urn, _semantic(urn.version))), []).append(text)
    return {target: urns for target, urns in by_target.items() if len(urns) > 1}


def _held(
    artefact: SupportsUrn, urn: SdmxUrn[object], held: Mapping[str, SupportsUrn], bumps: set[str]
) -> Iterator[Finding]:
    """The findings for one held artefact; a clash's bump is added to *bumps*, so the next one skips it."""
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
    if str(_at(urn, semantic)) in held:
        yield _clash(artefact, urn, held, bumps, final=bool(flag))
        return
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
    # An option is offered only where its version is free: the message can
    # hold the artefact at X.Y.0 as well.
    options = [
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
    ]
    free = [
        option
        for option, version_ in zip(options, (draft, semantic), strict=True)
        if str(_at(urn, version_)) not in held
    ]
    yield Question(
        key=f"version.non-final@{urn}",
        rule="version.non-final",
        urn=str(urn),
        question=f"{urn.agency}:{urn.id}({version}) is not final in 2.1. Which 3.x version does it move to?",
        options=(*free, _omit(urn)),
        recommended="draft" if any(option.id == "draft" for option in free) else None,
    )


def _clash(
    artefact: SupportsUrn, urn: SdmxUrn[object], held: Mapping[str, SupportsUrn], bumps: set[str], *, final: bool
) -> Question:
    """The question for *urn* at ``X.Y`` whose ``X.Y.0`` *held* holds too; a bump of one not *final* is a draft."""
    semantic = _at(urn, _semantic(urn.version))
    other = held[str(semantic)]
    differences = diff(_comparable(artefact), _comparable(other), ids=True)
    bumped = _bumped(urn, [*held, *bumps], final=final)
    bumps.add(str(bumped))
    kind = "the next minor version" if final else "a draft of the next minor version"
    # The held X.Y.0 may be asked about itself, when 2.1 marks it not final.
    flag: bool | None = getattr(other, "legacy_is_final", None)
    who = f"{urn.agency}:{urn.id}"
    same = "the two are equal" if not differences else f"they differ in {len(differences)} place(s)"
    return Question(
        key=f"version.semantic-clash@{urn}",
        rule="version.semantic-clash",
        urn=str(urn),
        question=(
            f"{who} is held at {urn.version} and at {semantic.version}, and 3.x numbers {urn.version} as "
            f"{semantic.version}; {same}. Which version does {who}({urn.version}) become?"
        ),
        options=(
            Option(
                id="keep-legacy",
                consequence=(
                    f"stays {urn.version}, a two-part version 3.x reads as not final; what references it keeps "
                    "a two-part reference, which FMR refuses from a semantic version"
                ),
                edits=(),
            ),
            Option(
                id="bump",
                consequence=f"moves to {bumped.version}, {kind} nothing holds; references follow",
                edits=(Move(old=urn, new=bumped),),
            ),
            Option(
                id="keep-semantic",
                consequence=(
                    f"left out; references to it name {semantic.version} instead, losing what only {urn.version} holds"
                ),
                edits=(Omit(urn=urn, by=semantic),),
            ),
            _omit(urn),
        ),
        depends_on=(f"version.semantic-non-final@{semantic}",) if flag is False else (),
        differences=differences,
    )


def _comparable(artefact: SupportsUrn) -> object:
    """*artefact* without its version and its 2.1 isFinal flag, so two versions compare on content."""
    if hasattr(artefact, "legacy_is_final"):
        return _evolve(artefact, version="0", legacy_is_final=None)
    return _evolve(artefact, version="0")


def _bumped(urn: SdmxUrn[object], held: Iterable[str], *, final: bool) -> SdmxUrn[object]:
    """*urn* at the first minor version above its own at which *held* names none of its versions, in any form."""
    major, minor, _ = _semantic(urn.version).split(".")
    taken: set[int] = set()
    for text in held:
        other = SdmxUrn.parse(text)
        if (other.artefact_class, other.agency, other.id) != (urn.artefact_class, urn.agency, urn.id):
            continue
        parts = _semantic(other.version.split("-")[0]).split(".")
        if parts[0] == major:
            taken.add(int(parts[1]))
    step = int(minor) + 1
    while step in taken:
        step += 1
    return _at(urn, f"{major}.{step}.0" + ("" if final else "-draft"))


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
        for _, ref in collect_refs(artefact, label):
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
