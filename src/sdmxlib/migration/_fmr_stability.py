"""The FMR stability rule of a migration: a stable artefact references only stable ones.

FMR 12.5.0 refuses a stable artefact, one at a semantic version of major 1
or more with no suffix, that references an unstable one: a draft (``-draft``)
or a major-0 version ("Illegal reference from semantic structure ... to
unstable structure"). A draft or a major-0 referrer may reference either, and
so may a legacy ``X.Y`` one. `bench/fmr/registry_rules.py` records each pair.

- **fmr.unstable-reference** (question): one per stable referrer. Its
  version and each referenced one are judged as the plan stands: a change's
  move, else the policy's answer, else the recommended option. The referrer
  made a draft, with every stable artefact that references it in turn
  (recommended); or each unstable artefact it references made stable, a
  draft losing its suffix and a major-0 version moving to ``1.0.0``, with
  references following, offered when the message holds each of them and
  the version is free; or the referrer left out; or kept, and refused.

FMR 12.5.0 also refuses an artefact at a semantic version, final, draft or
major-0, that references a legacy two-part version ("Semantically versioned
structure can not reference 2 part versioned structure"). A migration moves
every ``X.Y`` the message holds, so such a reference remains where
``version.external`` leaves an artefact held elsewhere at its 2.1 version.

- **fmr.legacy-reference** (question): one per semantic referrer of a
  two-part version held elsewhere, judged as the plan stands. The referrer left out
  (recommended), or kept, and refused. Answering ``version.external`` with
  ``final`` or ``draft`` instead removes the question, by policy, or settles
  it in `Plan.apply`, by row.

Each question's `Question.depends_on` lists the questions with an option
that moves or leaves out its referrer or a target it names. `Plan.apply`
judges both questions again on the other answers it is given (`standing`,
through `Plan.settled`). A row answer, such as ``final`` to
``version.external`` or to ``version.non-final``, can move the reference a question asks about; that
question is then settled, its answer makes no edit and expects no refusal,
and it needs no answer. `Plan.apply` checks the migrated message with
`refusals` and `legacy_refusals`, so answers that make a reference the plan
did not foresee raise rather than reach FMR.
"""

import re
from collections.abc import Collection, Iterator, Mapping

import attrs

from sdmxlib.migration._types import Move, Omit, Option, Question, RuleEntry, asked
from sdmxlib.model._references import collect_refs
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.urn import SdmxUrn

#: The stability rule, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="fmr.unstable-reference",
        title="Final artefact referencing a draft",
        explanation="FMR refuses a final artefact that references a draft or a 0.x version.",
        produces=("question",),
        source="registry",
        options={
            "draft-referrer": (
                "the referrer made a draft, with every final artefact that references it; references follow"
            ),
            "stabilise": "each draft or 0.x version it references made final; references follow",
            "omit-referrer": "the referrer left out of the result",
            "keep": "sent, and refused by FMR",
        },
        evidence="bench/fmr/registry_rules.py",
    ),
    RuleEntry(
        id="fmr.legacy-reference",
        title="Reference to a two-part version",
        explanation=(
            "FMR refuses an artefact with a three-part version that references a two-part version such as 1.0, "
            "which an artefact held elsewhere keeps when its references are left at their 2.1 version."
        ),
        produces=("question",),
        source="registry",
        options={"omit": "left out of the result", "keep": "sent, and refused by FMR"},
        evidence="bench/fmr/registry_rules.py",
    ),
)

#: The rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)

_SEMANTIC = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(-.+)?\Z")


def stable(version: str) -> bool:
    """Whether FMR holds *version* stable: semantic, major 1 or more, no suffix."""
    match = _SEMANTIC.match(version)
    return match is not None and match[4] is None and match[1] != "0"


def unstable(version: str) -> bool:
    """Whether FMR holds *version* unstable: semantic, with a suffix or major 0."""
    match = _SEMANTIC.match(version)
    return match is not None and (match[4] is not None or match[1] == "0")


def semantic(version: str) -> bool:
    """Whether *version* is semantic, ``X.Y.Z`` with or without a suffix."""
    return _SEMANTIC.match(version) is not None


def legacy(version: str) -> bool:
    """Whether *version* is a legacy two-part one, ``X.Y``."""
    return _LEGACY.match(version) is not None


_LEGACY = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\Z")


def _urn(artefact: SupportsUrn) -> SdmxUrn[object]:
    return SdmxUrn.parse(str(artefact_urn(artefact)))


def _owner(urn: SdmxUrn[object]) -> SdmxUrn[object]:
    try:
        return urn.owner()
    except ValueError:
        return urn


def references(msg: StructureMessage) -> dict[SdmxUrn[object], list[SdmxUrn[object]]]:
    """Each artefact of *msg* and the maintainables it references, each once, in order."""
    found: dict[SdmxUrn[object], list[SdmxUrn[object]]] = {}
    for artefact in msg.all_artefacts():
        urn = _urn(artefact)
        label = f"{artefact.sdmx_class}:{artefact.agency_id}:{artefact.id}"
        targets = found.setdefault(urn, [])
        for _, ref in collect_refs(artefact, label):
            target = _owner(ref.urn)
            if not ref.urn.is_latest and target != urn and target not in targets:
                targets.append(target)
    return found


def refusals(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], SdmxUrn[object]]]:
    """Each stable artefact of *msg* with an unstable one it references, which FMR refuses."""
    for referrer, targets in references(msg).items():
        if stable(referrer.version):
            for target in targets:
                if unstable(target.version):
                    yield referrer, target


def legacy_refusals(
    msg: StructureMessage, source: Collection[str] = frozenset()
) -> Iterator[tuple[SdmxUrn[object], SdmxUrn[object]]]:
    """Each semantic artefact of *msg* with a two-part version held elsewhere it references, which FMR refuses.

    Args:
        msg: The migrated message.
        source: The URNs, as text, of the message migrated. A two-part
            version it held is one whose question was left open, which
            `Plan.apply` with ``partial=True`` allows, or one left out, whose
            referrers FMR refuses as unresolved; neither counts here.
    """
    found = references(msg)
    for referrer, targets in found.items():
        if semantic(referrer.version):
            for target in targets:
                if legacy(target.version) and target not in found and str(target) not in source:
                    yield referrer, target


@attrs.frozen
class _Projected:
    """*msg*'s references, with each artefact's version as the plan stands."""

    refs: dict[SdmxUrn[object], list[SdmxUrn[object]]]
    versions: Mapping[str, str]
    omitted: Collection[str]

    def version(self, urn: SdmxUrn[object]) -> str:
        return self.versions.get(str(urn), urn.version)

    def at(self, urn: SdmxUrn[object]) -> str:
        """*urn* as ``agency:id(version)``, at its projected version."""
        return f"{urn.agency}:{urn.id}({self.version(urn)})"

    def kept(self, urn: SdmxUrn[object]) -> bool:
        return str(urn) not in self.omitted

    def unstable_targets(self, referrer: SdmxUrn[object]) -> list[SdmxUrn[object]]:
        return [t for t in self.refs.get(referrer, []) if self.kept(t) and unstable(self.version(t))]

    def legacy_targets(self, referrer: SdmxUrn[object]) -> list[SdmxUrn[object]]:
        """The two-part versions held elsewhere *referrer* references: every version the message holds moves."""
        return [t for t in self.refs.get(referrer, []) if t not in self.refs and legacy(self.version(t))]

    def referrers(self, target: SdmxUrn[object]) -> list[SdmxUrn[object]]:
        return [r for r, targets in self.refs.items() if target in targets and self.kept(r)]


def findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Question]:
    """One `fmr.unstable-reference` question per stable referrer, as the plan stands.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out. A question's
            `Question.depends_on` lists those of its referrer and of each
            unstable artefact it references.
    """
    projected = _Projected(refs=references(msg), versions=versions, omitted=omitted)
    for referrer in projected.refs:
        if not projected.kept(referrer) or not stable(projected.version(referrer)):
            continue
        targets = projected.unstable_targets(referrer)
        if targets:
            yield attrs.evolve(
                _question(referrer, targets, projected), depends_on=_depends_on([referrer, *targets], movers or {})
            )


def _question(referrer: SdmxUrn[object], targets: list[SdmxUrn[object]], projected: _Projected) -> Question:
    shown = ", ".join(projected.at(target) for target in targets)
    drafted = _drafted(referrer, projected)
    options = [
        Option(
            id="draft-referrer",
            consequence=(
                "moves "
                + ", ".join(f"{projected.at(urn)} to {projected.version(urn)}-draft" for urn in drafted)
                + "; references follow"
            ),
            edits=tuple(
                Move(old=urn, new=attrs.evolve(urn, version=f"{projected.version(urn)}-draft")) for urn in drafted
            ),
        ),
    ]
    stabilised = _stabilised(referrer, projected)
    if stabilised is not None:
        options.append(
            Option(
                id="stabilise",
                consequence=(
                    "moves "
                    + ", ".join(f"{projected.at(urn)} to {new}" for urn, new in stabilised.items())
                    + "; references follow"
                ),
                edits=tuple(Move(old=urn, new=attrs.evolve(urn, version=new)) for urn, new in stabilised.items()),
            )
        )
    dependants = projected.referrers(referrer)
    unresolved = f", and FMR refuses the {len(dependants)} artefacts that reference it" if dependants else ""
    options.extend(
        [
            Option(id="omit-referrer", consequence=f"left out{unresolved}", edits=(Omit(urn=referrer),)),
            Option(
                id="keep",
                consequence=f"sent as {projected.version(referrer)}, and FMR refuses it",
                edits=(),
                refuses=(str(referrer),),
            ),
        ]
    )
    return Question(
        key=f"fmr.unstable-reference@{referrer}",
        rule="fmr.unstable-reference",
        urn=str(referrer),
        question=(
            f"{projected.at(referrer)} is final and references {shown}, which 3.x reads as unstable, a draft "
            "or a major-0 version; FMR refuses a final artefact that references one. What should change?"
        ),
        options=tuple(options),
        recommended="draft-referrer",
    )


def legacy_findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Question]:
    """One `fmr.legacy-reference` question per semantic referrer of a two-part version, as the plan stands.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out. A question's
            `Question.depends_on` lists those of its referrer and of each
            two-part version it references, such as ``version.external``'s.
    """
    projected = _Projected(refs=references(msg), versions=versions, omitted=omitted)
    for referrer in projected.refs:
        if not projected.kept(referrer) or not semantic(projected.version(referrer)):
            continue
        targets = projected.legacy_targets(referrer)
        if targets:
            shown = ", ".join(projected.at(target) for target in targets)
            dependants = projected.referrers(referrer)
            unresolved = f", and FMR refuses the {len(dependants)} artefacts that reference it" if dependants else ""
            yield Question(
                key=f"fmr.legacy-reference@{referrer}",
                rule="fmr.legacy-reference",
                urn=str(referrer),
                question=(
                    f"{projected.at(referrer)} references {shown}, a two-part version, which FMR refuses from a "
                    "semantic version. Answering version.external with final or draft for it moves the reference; "
                    "otherwise, what should happen to the referrer?"
                ),
                options=(
                    Option(id="omit", consequence=f"left out{unresolved}", edits=(Omit(urn=referrer),)),
                    Option(
                        id="keep",
                        consequence=f"sent as {projected.version(referrer)}, and FMR refuses it",
                        edits=(),
                        refuses=(str(referrer),),
                    ),
                ),
                recommended="omit",
                depends_on=_depends_on([referrer, *targets], movers or {}),
            )


def _depends_on(urns: list[SdmxUrn[object]], movers: Mapping[str, Collection[str]]) -> tuple[str, ...]:
    """The keys *movers* holds for *urns*, each once, in order."""
    return tuple(dict.fromkeys(key for urn in urns for key in movers.get(str(urn), ())))


#: The rules here that ask, each judged as the plan stands.
RULES = frozenset({"fmr.unstable-reference", "fmr.legacy-reference"})


def standing(msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]) -> frozenset[str]:
    """The keys of the questions `findings` and `legacy_findings` ask of *msg* at *versions* and *omitted*.

    `Plan.apply` judges its stability questions with this against the other
    answers it is given: a question whose key is missing has had its
    reference moved, or its referrer left out, by one of those.
    """
    asked_now = (*findings(msg, versions, omitted), *legacy_findings(msg, versions, omitted))
    return frozenset(question.key for question in asked_now)


def _drafted(referrer: SdmxUrn[object], projected: _Projected) -> list[SdmxUrn[object]]:
    """*referrer*, and every stable artefact that references one drafted, which a draft would make refused."""
    drafted = [referrer]
    for urn in drafted:
        for dependant in projected.referrers(urn):
            if dependant not in drafted and stable(projected.version(dependant)):
                drafted.append(dependant)
    return drafted


def _stabilised(referrer: SdmxUrn[object], projected: _Projected) -> dict[SdmxUrn[object], str] | None:
    """Each unstable artefact *referrer* reaches, at its stable version; None when one is not held or not free.

    A version is free when no version of the artefact the message holds or
    another of these moves takes is at it, so two versions of one artefact,
    ``1.0.0-draft`` and ``0.2``, never both move to ``1.0.0``.

    A made-stable artefact that references an unstable one would be refused
    in turn, so that one is made stable too.
    """
    taken: dict[tuple[str, str, str], set[str]] = {}
    for urn in projected.refs:
        taken.setdefault((urn.artefact_class, urn.agency, urn.id), set()).add(projected.version(urn))
    moved: dict[SdmxUrn[object], str] = {}
    pending = projected.unstable_targets(referrer)
    while pending:
        target = pending.pop(0)
        if target in moved:
            continue
        if target not in projected.refs:
            return None
        versions = taken.setdefault((target.artefact_class, target.agency, target.id), set())
        new = _stable_version(projected.version(target))
        if new in versions:
            return None
        versions.add(new)
        moved[target] = new
        pending.extend(projected.unstable_targets(target))
    return moved


def _stable_version(version: str) -> str:
    """The stable version an unstable *version* moves to: ``1.2.0-draft`` to ``1.2.0``, ``0.2.0`` to ``1.0.0``."""
    release = version.split("-", 1)[0]
    return release if stable(release) else "1.0.0"
