"""What FMR 12.5.0 does with an artefact sent under ``replace`` that it holds already.

FMR compares the artefact sent with the one it holds at the same URN:

- held as it is sent, it answers 200 with no result for it: ``unchanged``;
- **fmr.held-modified** (refusal): held at a stable version with other
  content, it refuses the one sent, with "Semantically versioned structure
  can not be modified". A stable version is semantic, of major 1 or more
  and with no suffix;
- **fmr.held-overwrite** (accepted): held at a draft, a major-0 or a legacy
  ``X.Y`` version with other content, it writes the one sent over the held
  one and reports it accepted.

`bench/fmr/registry_rules.py` records each (the ``held-version-changed-*``,
``held-version-held-*`` and ``held-version-*resent-*`` steps).

The artefact compared is the one written for the target and read again
(`_written.written`), against the held one as the registry serves it, so a
difference `Expected.read_back` predicts is not one. FMR counts the order of
items as content. An agency scheme is not compared: `_agencies` says what
FMR keeps of one.
"""

from typing import TypeIs

import attrs

from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._types import Expected, RuleEntry, Target
from sdmxlib.migration._walk import fields
from sdmxlib.migration._written import written
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ItemList, SupportsId
from sdmxlib.model.diff import diff, parse_path
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import artefact_urn

MODIFIED = "fmr.held-modified"
OVERWRITE = "fmr.held-overwrite"

_EVIDENCE = "bench/fmr/registry_rules.py (held-version-*)"

CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id=MODIFIED,
        title="Stable version the registry holds with other content",
        explanation="FMR refuses a stable version it holds when it is sent with other content.",
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
    RuleEntry(
        id=OVERWRITE,
        title="Draft the registry holds with other content",
        explanation=(
            "Under replace, FMR writes a draft, a 0.x or a two-part version sent over the one it holds with "
            "other content."
        ),
        produces=(),
        source="registry",
        evidence=_EVIDENCE,
    ),
)


def resent(
    artefact: MaintainableArtefact, first: Expected, held: MaintainableArtefact | None, target: Target
) -> Expected | None:
    """What ``replace`` makes of *artefact* when the registry holds it as *held*, or None when it is not compared.

    Args:
        artefact: The artefact of the migrated message.
        first: What FMR does with it in a registry that does not hold it.
        held: The artefact the registry holds at its URN, as it serves it;
            None when it holds none, or its content was not given.
        target: The target *artefact* is written for.

    Returns:
        *first* as ``unchanged`` when *held* is the artefact sent; a refusal
        when *held* is a stable version with other content; *first* with the
        rule ``fmr.held-overwrite`` when *held* is any other version with
        other content. None for an agency scheme, and for an artefact the
        format has no place for.
    """
    if held is None or isinstance(artefact, AgencyScheme):
        return None
    sent = written(artefact, target)
    if sent is None:
        return None
    where = differs(sent, held, first)
    if where is None:
        # One FMR holds under another id keeps the rule and reason that say so.
        return attrs.evolve(first, verdict="unchanged", reason=first.reason or "FMR holds it as it is sent")
    if stable(artefact_urn(held).version):
        reason = f"FMR holds it at a stable version with other content, at {where}, and refuses to modify one"
        return Expected(urn=first.urn, verdict="refused", rule=MODIFIED, reason=reason)
    reason = f"FMR holds it with other content, at {where}, and under replace writes the one sent over it"
    return attrs.evolve(first, rule=OVERWRITE, reason=reason)


def differs(sent: MaintainableArtefact, held: MaintainableArtefact, first: Expected) -> str | None:
    """The first place *held* differs from *sent* that *first* does not predict, as a path; None when it is *sent*.

    Args:
        sent: The artefact as written for the target.
        held: The artefact the registry holds, as it serves it.
        first: What FMR is expected to do with *sent*; its read-back
            changes are the registry's spelling, not a difference.
    """
    unpredicted = (path for path in diff(sent, held, ids=True) if not _predicted(path, first))
    return next(unpredicted, None) or _reordered(sent, held)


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
