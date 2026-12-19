"""A plan's changes that keep every artefact's identity, translated into SDMX 2.1 (`Plan.remediate`).

A source registry stays live on SDMX 2.1 for months before it moves, and
each change made there early is one less decision at cutover. Each finding
behind `Plan.apply`'s edits, a change or an answered question, is translated
edit by edit:

- a `Move` of a non-final ``X.Y`` to ``X.Y.0``, the version 3.x reads as
  final, makes the artefact final at ``X.Y``: `legacy_is_final` is True;
- an `Add` of an agency scheme the source holds puts the extended scheme in
  the change set, as does one of a sub-agency scheme the source lacks;
- every other edit waits for the 3.x migration: any other `Move` changes a
  URN, `Omit` deletes, a new ``SDMX:AGENCIES`` would replace the scheme a
  registry serves itself, and `SetField`, `Transform` and any other `Add`
  carry what only 3.x expresses or remodel an artefact.

An edit counts as `Plan.apply` makes it: one to an artefact another
finding leaves out makes nothing, and a `Move` counts only when it is the
move `apply` composes for its artefact. A finding is made when it has an
edit and every edit translates, and deferred otherwise, so the change set
never makes part of one, nor one the migration overrides.
"""

import re
from collections.abc import Callable, Iterable, Mapping
from typing import Protocol

import attrs
from attrs import frozen

from sdmxlib.migration._types import Add, Change, Edit, Move, SetField
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

#: A legacy 2.1 version, ``X`` or ``X.Y``, as `migration._versions` reads one.
_LEGACY = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?\Z")

#: The agency that maintains the scheme declaring the top-level agencies.
_ROOT = "SDMX"

#: `attrs.evolve` for an artefact whose class the checker cannot see here.
_evolve: Callable[..., object] = attrs.evolve


class Sourced(Protocol):
    """A finding behind `Plan.apply`'s edits: a change, or a question with the option chosen."""

    @property
    def key(self) -> str:
        """The finding's key: ``rule@urn`` for a change, the question's own key."""
        ...

    @property
    def rule(self) -> str:
        """The rule that found it."""
        ...

    @property
    def reason(self) -> str:
        """Why it is made: a change's reason, or the chosen option's consequence."""
        ...

    @property
    def edits(self) -> tuple[Edit, ...]:
        """What `Plan.apply` does to make it."""
        ...


@frozen
class Applying:
    """What `Plan.apply` does with the findings' edits, which a translated edit must agree with.

    Attributes:
        held: The source message's artefacts, by URN as text.
        omitted: The URNs, as text, the findings leave out.
        moves: Each artefact's move, as `apply` composes the findings' moves.
    """

    held: Mapping[str, object]
    omitted: frozenset[str]
    moves: Mapping[SdmxUrn[object], SdmxUrn[object]]


def translate(
    applying: Applying, findings: Iterable[Sourced]
) -> tuple[list[MaintainableArtefact], tuple[Change, ...], tuple[str, ...]]:
    """The 2.1 artefacts *findings* change, what each changes, and the keys of the findings deferred.

    Args:
        applying: What `apply` does with the edits of all *findings*.
        findings: The plan's changes and chosen options, in the plan's order.

    Returns:
        Each changed artefact once, its changes in the order first made,
        and the deferred keys in the plan's order.
    """
    changed: dict[str, MaintainableArtefact] = {}
    changes: dict[tuple[str, str], Change] = {}
    deferred: list[str] = []
    for finding in findings:
        made = [_made(applying, edit, finding) for edit in finding.edits]
        translated = [each for each in made if each is not None]
        if not made or len(translated) < len(made):
            deferred.append(finding.key)
            continue
        for artefact, change in translated:
            changed.setdefault(str(artefact_urn(artefact)), artefact)
            changes.setdefault((change.urn, change.path), change)
    return list(changed.values()), tuple(changes.values()), tuple(deferred)


def _made(applying: Applying, edit: Edit, finding: Sourced) -> tuple[MaintainableArtefact, Change] | None:
    """The 2.1 artefact *edit* makes, and its change; None when it waits for the 3.x migration."""
    if isinstance(edit, Move):
        if str(edit.old) in applying.omitted or applying.moves.get(edit.old) != edit.new:
            return None
        return _finalised(applying.held, edit, finding)
    if isinstance(edit, Add) and isinstance(edit.artefact, AgencyScheme):
        if str(edit.urn) in applying.omitted:
            return None
        return _declared(applying.held, edit.artefact, finding)
    return None


def _finalised(held: Mapping[str, object], move: Move, finding: Sourced) -> tuple[MaintainableArtefact, Change] | None:
    """The source artefact final at its 2.1 version, when *move* takes a non-final ``X.Y`` to ``X.Y.0``."""
    old, new = move.old, move.new
    source = held.get(str(old))
    if not isinstance(source, MaintainableArtefact) or not _LEGACY.match(old.version):
        return None
    if (new.artefact_class, new.agency, new.id, new.version) != (
        old.artefact_class,
        old.agency,
        old.id,
        _semantic(old.version),
    ):
        return None
    # 14 of the 30 artefact classes carry the 2.1 flag; on X.Y, None is not final.
    if not hasattr(source, "legacy_is_final"):
        return None
    flag: bool | None = getattr(source, "legacy_is_final", None)
    if flag:
        return None
    final = _evolve(source, legacy_is_final=True)
    if not isinstance(final, MaintainableArtefact):
        return None
    return final, Change(
        rule=finding.rule,
        urn=str(old),
        path="legacy_is_final",
        before=None if flag is None else str(flag),
        after="True",
        reason=f"3.x moves it to {new.version}, which is final, and 2.1 states finality with isFinal",
        edits=(SetField(urn=old, name="legacy_is_final", value=True),),
    )


def _declared(
    held: Mapping[str, object], scheme: AgencyScheme, finding: Sourced
) -> tuple[MaintainableArtefact, Change] | None:
    """*scheme*, declaring the agencies the source's scheme lacks; None for a new root scheme."""
    urn = artefact_urn(scheme)
    source = held.get(str(urn))
    if not isinstance(source, AgencyScheme) and urn.agency == _ROOT:
        return None
    before = source.agencies.ids() if isinstance(source, AgencyScheme) else None
    return scheme, Change(
        rule=finding.rule,
        urn=str(urn),
        path="agencies",
        before=None if before is None else ", ".join(before),
        after=", ".join(scheme.agencies.ids()),
        reason=finding.reason,
        edits=(Add(artefact=scheme),),
    )


def _semantic(version: str) -> str:
    """``X`` or ``X.Y`` as the three-part ``X.Y.0``."""
    parts = version.split(".")
    return ".".join([*parts, *["0"] * (3 - len(parts))])
