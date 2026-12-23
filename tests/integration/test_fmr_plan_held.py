"""A plan given what the registry holds, held to FMR 12.5.0's recorded answers for a version sent alone."""

import json
import re
from collections import Counter

import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Plan, Target
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"
_TARGET = Target.fmr("12.5.0")

#: The order the recorder sends the versions of one probe in.
_ORDER = ("1.0.0", "1.0.1", "1.0.3-adds", "1.1.0", "1.1.0-adds", "2.0.0")


def _outcomes() -> dict[str, dict[str, object]]:
    found: dict[str, dict[str, object]] = json.loads((_CASE / "outcomes.json").read_text())
    return found


_OUTCOMES = _outcomes()


def _read(name: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / f"{name}.xml").read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _maintainables(msg: sl.StructureMessage) -> list[sl.MaintainableArtefact]:
    return [a for a in msg.all_artefacts() if isinstance(a, sl.MaintainableArtefact)]


def _chains() -> dict[str, tuple[str, ...]]:
    """Each step that sent a later version of a probe alone, with the steps sent before it for that probe."""
    found: dict[str, tuple[str, ...]] = {}
    for first in _OUTCOMES:
        base = first.removesuffix("-1.0.0")
        # The append steps go under another action, with rules of its own.
        if base == first or first.startswith("append-"):
            continue
        sent = [f"{base}-{suffix}" for suffix in _ORDER if f"{base}-{suffix}" in _OUTCOMES]
        for position, step in enumerate(sent[1:], start=1):
            found[step] = tuple(sent[:position])
    return found


_CHAINS = _chains()


def _served() -> dict[str, sl.MaintainableArtefact]:
    """Each artefact FMR served once the replace steps were sent, by URN."""
    return {str(sl.artefact_urn(a)): a for a in _maintainables(_read("back/AG-ml30"))}


def _held(step: str) -> list[sl.MaintainableArtefact]:
    """What FMR served of the versions it took before *step*."""
    served = _served()
    taken = [before for before in _CHAINS[step] if _OUTCOMES[before]["refusal"] is None]
    return [served[str(sl.artefact_urn(a))] for before in taken for a in _read(before).all_artefacts()]


def _asked(plan: Plan, rule: str) -> list[sl.migration.Question]:
    return [question for question in plan.questions if question.rule == rule]


@pytest.mark.parametrize("step", sorted(_CHAINS))
def test_a_plan_asks_about_a_version_short_of_its_step_from_a_held_one(step: str):
    """A question exactly when FMR refused the version, and ``renumber`` moves it to the version FMR named."""
    sent = _read(step)
    (artefact,) = sent.all_artefacts()
    held = _held(step)
    assert held, step
    plan = sl.migration.plan(sent, target=_TARGET, held=held)
    asked = _asked(plan, "fmr.version-increment")
    refusal = _OUTCOMES[step]["refusal"]
    assert bool(asked) == (refusal is not None), refusal
    assert _asked(sl.migration.plan(sent, target=_TARGET), "fmr.version-increment") == []
    if asked:
        (question,) = asked
        assert question.urn == str(sl.artefact_urn(artefact))
        assert [option.id for option in question.options] == ["renumber", "keep"]
        (move,) = question.option("renumber").edits
        assert isinstance(move, Move)
        assert str(refusal).endswith(f"expected version of {move.new.version}")
        applied = plan.apply({question.key: "renumber"}, partial=True)
        after = applied.expected_for(action="replace", held=held)[str(move.new)]
        # A provision agreement's own open question, of a provider held elsewhere, still refuses it.
        assert after.verdict == "accepted" or after.rule == "fmr.legacy-reference"
        kept = plan.apply({question.key: "keep"}, partial=True)
        assert kept.expected_for(action="replace", held=held)[question.urn].verdict == "refused"


def test_the_chains_hold_versions_fmr_took_and_refused_at_each_step():
    """Discrimination: FMR named a minor for some versions and a major for others, and took the rest."""
    named = Counter(
        "taken" if refusal is None else "major" if str(refusal).endswith(".0.0") else "minor"
        for refusal in (_OUTCOMES[step]["refusal"] for step in _CHAINS)
    )
    assert named == {"taken": 107, "minor": 15, "major": 68}


def _lower_probes() -> list[str]:
    """Each ``lower-version`` step that sent one version to a registry loaded by its ``-held`` step."""
    steps = [step for step in _OUTCOMES if step.startswith("lower-version-") and f"{step}-held" in _OUTCOMES]
    return sorted(step for step in steps if len(_read(step).all_artefacts()) == 1)


_LOWER = _lower_probes()


@pytest.mark.parametrize("step", _LOWER)
def test_a_plan_asks_about_a_version_below_the_latest_held_in_its_major(step: str):
    sent = _read(step)
    (artefact,) = sent.all_artefacts()
    urn = str(sl.artefact_urn(artefact))
    held = [str(sl.artefact_urn(a)) for a in _read(f"{step}-held").all_artefacts()]
    plan = sl.migration.plan(sent, target=_TARGET, held=held)
    asked = _asked(plan, "fmr.lower-version")
    refusal = _OUTCOMES[step]["refusal"]
    assert bool(asked) == (refusal is not None), refusal
    if asked:
        (question,) = asked
        assert question.urn == urn
        named = re.search(r"is lower then the latest version '(\S+)'", str(refusal))
        assert named is not None, refusal
        assert f"is lower than {named[1]}, the latest version FMR holds" in question.question
        assert plan.apply({question.key: "keep"}, partial=True).expected[urn].verdict == "refused"
        assert plan.apply({question.key: "omit"}, partial=True).message.all_artefacts() == []


def test_the_lower_probes_hold_versions_fmr_took_and_refused():
    refused = [step for step in _LOWER if _OUTCOMES[step]["refusal"] is not None]
    assert (len(_LOWER), len(refused)) == (17, 8)
