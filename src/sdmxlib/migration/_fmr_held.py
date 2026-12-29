"""The FMR held-version rule of a migration: a new version of an artefact the registry holds.

Under ``append``, FMR 12.5.0 refuses every version of an artefact it holds
at a stable version, one that is semantic, of major 1 or more and with no
suffix: "Can not process submission with action APPEND as it is attempting
to REPLACE the structure ...". Under ``replace`` it adds a version it does
not hold beside the versions it holds, and each held version keeps its own
content, as does every artefact that references one of them.
`bench/fmr/registry_rules.py` records both (the ``held-version-*`` steps).

- **fmr.held-version** (question): one per artefact of the message whose
  URN the registry does not hold while it holds another version of the
  artefact at a stable version, judged as the plan stands: a change's move,
  else the policy's answer, else the recommended option. Sent under
  ``replace``, or left out with what references it. The plan recommends
  neither, since adding a version to a registry is its owner's decision.

A stable version below the latest the registry holds in its major is
``fmr.lower-version``'s to ask about, since FMR refuses it under either
action. A version the registry holds is not asked about: FMR takes it under
``append`` when it is the one held.

`Plan.apply` judges the question again on the other answers it is given
(`findings`, through `Plan.settled`): an answer that moves the artefact onto
a version the registry holds, or leaves it out, settles it. `Applied.replaces`
lists the artefacts answered ``replace``, for `FmrRegistry.submit` and
`Applied.expected_for`.
"""

from collections.abc import Collection, Iterator, Mapping

from sdmxlib.migration import _fmr
from sdmxlib.migration._fmr_stability import stable
from sdmxlib.migration._omit import LEFT_OUT
from sdmxlib.migration._types import Omit, Option, Question, RuleEntry
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.version import version_key

RULE = "fmr.held-version"

#: What sending an artefact under ``replace`` in an append load does, in the option's consequence.
REPLACED = "sent under replace: FMR adds it beside the versions it holds, and changes none of them"

CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id=RULE,
        title="New version of an artefact the registry holds",
        explanation=(
            "Under append, FMR refuses every version of an artefact it holds at a stable version; under replace "
            "it adds a version it does not hold and keeps each version it holds as it is."
        ),
        produces=("question",),
        source="registry",
        options={"replace": REPLACED, "omit": LEFT_OUT},
        evidence="bench/fmr/registry_rules.py (held-version-*)",
    ),
)


def findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    registry: _fmr.Held,
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Question]:
    """One `fmr.held-version` question per new version of an artefact *registry* holds stable, as the plan stands.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        registry: What the target registry holds before the load.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out, which the question
            lists in `Question.depends_on`.
    """
    for artefact in msg.all_artefacts():
        urn = artefact_urn(artefact)
        if not isinstance(artefact, MaintainableArtefact) or str(urn) in omitted:
            continue
        version = versions.get(str(urn), urn.version)
        held = registry.every.get((urn.artefact_class, urn.agency, urn.id.upper()), frozenset())
        stable_held = sorted((found for found in held if stable(found)), key=version_key)
        if not stable_held or version in held or _lower(version, stable_held):
            continue
        yield Question(
            key=f"{RULE}@{urn}",
            rule=RULE,
            urn=str(urn),
            question=(
                f"FMR holds {urn.agency}:{urn.id} at {_shown(stable_held)}, and under append refuses every other "
                f"version of it. Under replace it adds {version} and changes no version it holds. "
                f"What should happen to {version}?"
            ),
            options=(
                Option(id="replace", consequence=REPLACED, edits=()),
                Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
            ),
            recommended=None,
            depends_on=tuple((movers or {}).get(str(urn), ())),
        )


def _lower(version: str, stable_held: Collection[str]) -> bool:
    """Whether *version* is stable and below a held stable version of its major, which FMR refuses."""
    major = version.split(".", 1)[0]
    return stable(version) and any(
        found.split(".", 1)[0] == major and version_key(version) < version_key(found) for found in stable_held
    )


def _shown(versions: list[str]) -> str:
    return versions[0] if len(versions) == 1 else f"{', '.join(versions[:-1])} and {versions[-1]}"
