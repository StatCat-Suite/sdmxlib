"""A version's step judged against what the registry holds, held to FMR 12.5.0's recorded answers."""

import json
import re
from collections import Counter
from typing import Literal

import pytest

import sdmxlib as sl
from sdmxlib.migration import Expected, Target, _fmr_replace
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

_TARGET = Target.fmr("12.5.0")

_CASE = recordings("12.5.0") / "registry-rules"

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


def _urns(msg: sl.StructureMessage) -> list[str]:
    return [str(sl.artefact_urn(artefact)) for artefact in msg.all_artefacts()]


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


def _probes() -> list[str]:
    """Each ``held-step`` step that sends the versions judged, beside the step that loads what is held."""
    steps = [step for step in _OUTCOMES if step.startswith("held-step-")]
    return sorted(step for step in steps if not (step.endswith("-held") and step.removesuffix("-held") in _OUTCOMES))


_PROBES = _probes()


def _judged(step: str, held: list[sl.MaintainableArtefact]) -> list[Expected]:
    """The refusals expected of *step* sent as one POST to a registry holding *held*."""
    sent = _read(step)
    accepted = {urn: Expected(urn=urn, verdict="accepted") for urn in _urns(sent)}
    names = [str(sl.artefact_urn(artefact)) for artefact in held]
    found = _fmr_replace.expected(sent, accepted, held=names, content=held, only=None, target=_TARGET, whole=True)
    return [expected for expected in found.values() if expected.verdict == "refused"]


def _agrees(step: str, refused: list[Expected]) -> None:
    """Assert *refused* is FMR's recorded answer for *step*: none, or the one version at the step FMR named."""
    refusal = _OUTCOMES[step]["refusal"]
    assert bool(refused) == (refusal is not None), refusal
    if refused:
        (found,) = refused
        assert found.rule == "fmr.version-increment"
        assert isinstance(refusal, str)
        named = re.fullmatch(r"(\S+): Version is lower then the expected version of (\S+)", refusal)
        assert named is not None, refusal
        assert named[1] == found.urn
        assert str(found.reason).endswith(f" short of {named[2]}")


def _served() -> dict[str, sl.MaintainableArtefact]:
    """Each artefact FMR served once the replace steps were sent, by URN."""
    artefacts = _read("back/AG-ml30").all_artefacts()
    return {str(sl.artefact_urn(a)): a for a in artefacts if isinstance(a, sl.MaintainableArtefact)}


@pytest.mark.parametrize("step", sorted(_CHAINS))
def test_a_later_version_sent_alone_is_judged_against_the_versions_fmr_served(step: str):
    """Held: what FMR serves of the versions it took before, since it judges a version by the ones it holds."""
    served = _served()
    taken = [urn for before in _CHAINS[step] if _OUTCOMES[before]["refusal"] is None for urn in _urns(_read(before))]
    held = [served[urn] for urn in taken]
    assert held, step
    _agrees(step, _judged(step, held))


@pytest.mark.parametrize("step", _PROBES)
def test_a_version_is_judged_against_the_stable_versions_held_before_its_message(step: str):
    loaded = (_CASE / f"{step}-held.xml").exists()
    before = _read(f"{step}-held").all_artefacts() if loaded else []
    _agrees(step, _judged(step, [a for a in before if isinstance(a, sl.MaintainableArtefact)]))


def test_the_steps_hold_refusals_at_each_step_and_acceptances():
    """Discrimination: FMR named a minor for some versions and a major for others, and took the rest."""
    named = Counter(
        "taken" if refusal is None else "major" if str(refusal).endswith(".0.0") else "minor"
        for refusal in (_OUTCOMES[step]["refusal"] for step in (*_CHAINS, *_PROBES))
    )
    assert len(_CHAINS) == 190
    assert len(_PROBES) == 13
    assert named == {"taken": 115, "minor": 17, "major": 71}


def test_held_content_named_by_urn_alone_is_not_judged_against():
    """Discrimination: the refusal comes from the held content, and the URN alone gives none."""
    step = "held-step-highest-held-removes"
    sent = _read(step)
    accepted = {urn: Expected(urn=urn, verdict="accepted") for urn in _urns(sent)}
    names = _urns(_read(f"{step}-held"))
    found = _fmr_replace.expected(sent, accepted, held=names, only=None, target=_TARGET)
    assert [expected.verdict for expected in found.values()] == ["accepted"]
    assert _OUTCOMES[step]["refusal"] is not None


_MESSAGES = [step for step in _PROBES if step.startswith("held-step-message-")]


def _planned(step: str, granularity: Literal["artefact", "message"]) -> dict[str, Expected]:
    """What a plan that keeps every version expects of *step* sent to a registry holding its ``-held`` step."""
    loaded = (_CASE / f"{step}-held.xml").exists()
    before = _read(f"{step}-held").all_artefacts() if loaded else []
    plan = sl.migration.plan(_read(step), target=sl.migration.Target.fmr("12.5.0"))
    keep = {q.key: "keep" for q in plan.questions if q.rule == "fmr.version-increment"}
    applied = plan.apply(keep, partial=True)
    held = [a for a in before if isinstance(a, sl.MaintainableArtefact)]
    return applied.expected_for(action="replace", held=held, granularity=granularity)


@pytest.mark.parametrize("step", _MESSAGES)
def test_a_plan_expects_what_fmr_did_with_the_versions_of_one_message(step: str):
    """FMR judges each version against what it held before the message, and takes or refuses the message whole."""
    found = _planned(step, "message")
    refusal = _OUTCOMES[step]["refusal"]
    refused = [expected for expected in found.values() if expected.verdict == "refused"]
    if refusal is None:
        assert refused == []
        accepted = _OUTCOMES[step]["accepted"]
        assert isinstance(accepted, list)
        assert sorted(found) == sorted(str(urn) for urn in accepted)
    else:
        assert len(refused) == len(found)
        (cause,) = [expected for expected in refused if expected.follows is None]
        assert str(refusal).startswith(f"{cause.urn}: ")


def test_the_message_steps_hold_messages_fmr_took_and_refused():
    refused = [step for step in _MESSAGES if _OUTCOMES[step]["refusal"] is not None]
    assert (len(_MESSAGES), len(refused)) == (5, 2)


@pytest.mark.parametrize(
    ("step", "refused"),
    [
        ("held-step-message-none-held", 1),
        ("held-step-message-second-adds", 1),
        ("held-step-message-referrer", 2),
    ],
)
def test_sent_one_at_a_time_the_versions_fmr_took_in_one_message_refuse_each_other(step: str, refused: int):
    """Discrimination: the plan judges the versions of the message against each other for a POST each."""
    assert _OUTCOMES[step]["refusal"] is None
    found = _planned(step, "artefact")
    assert [expected.verdict for expected in found.values()].count("refused") == refused
