"""`combine` held to FMR 12.5.0's recorded answers for two sources loaded apart and as one load."""

import json

import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Target, combine, plan
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"
#: The agency of the probes' codelists, which the recorder's setup declares.
_DECLARED = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).AG"
#: The versions the first source holds of the two codelists; the second holds the others.
_FIRST = {"1.0.0", "1.7.0"}


def _outcomes(probe: str) -> dict[str, dict[str, object]]:
    """FMR's answer to each step of *probe*, in the order sent."""
    found: dict[str, dict[str, object]] = json.loads((_CASE / "outcomes.json").read_text())
    return {name: found[name] for name in (f"combined-{probe}-{number}" for number in range(1, 5))}


def _sent(step: str) -> sl.Codelist:
    msg = sl.parse((_CASE / f"{step}.xml").read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    (codelist,) = msg.codelists
    return codelist


def _sources(probe: str) -> tuple[Applied, Applied]:
    """The two sources of *probe*, each migrated on its own."""
    sent = [_sent(step) for step in _outcomes(probe)]
    first = [codelist for codelist in sent if codelist.version in _FIRST]
    second = [codelist for codelist in sent if codelist.version not in _FIRST]
    assert (len(first), len(second)) == (2, 2)
    target = Target.fmr("12.5.0")
    return (
        plan(sl.StructureMessage(codelists=first), target=target).apply(),
        plan(sl.StructureMessage(codelists=second), target=target).apply(),
    )


def _recorded(probe: str) -> dict[str, bool]:
    """Whether FMR accepted each artefact of *probe*'s steps, by URN, in the order sent."""
    found: dict[str, bool] = {}
    for step, outcome in _outcomes(probe).items():
        urn = str(_sent(step).urn)
        accepted = outcome["accepted"] == [urn]
        assert accepted == (outcome["refusal"] is None)
        found[urn] = accepted
    return found


@pytest.mark.parametrize("action", ["replace", "append"])
def test_the_combined_load_is_expected_as_fmr_took_it(action: str):
    assert action in ("replace", "append")
    together = combine(*_sources(action))
    expected = together.expected_for(action="append" if action == "append" else "replace", held=[_DECLARED])
    recorded = _recorded(action)
    assert list(expected) == list(recorded)
    assert {urn: found.verdict == "accepted" for urn, found in expected.items()} == recorded
    assert list(recorded.values()) == [True, True, True, True]


def test_each_step_was_sent_under_the_action_submit_sends_it_under():
    """Under append, a stable version after the first one of its codelist goes under ``REPLACE``."""
    actions = {probe: [outcome["action"] for outcome in _outcomes(probe).values()] for probe in ("replace", "append")}
    assert actions == {
        "replace": ["REPLACE", "REPLACE", "REPLACE", "REPLACE"],
        "append": ["APPEND", "REPLACE", "APPEND", "REPLACE"],
    }


def test_loaded_apart_the_second_source_is_expected_refused_where_fmr_refused_it():
    """Discrimination: the same two sources, one after the other, lose a version the combined load keeps."""
    first, second = _sources("apart")
    recorded = _recorded("apart")
    assert list(recorded.values()) == [True, True, True, False]
    expected = second.expected_for(action="replace", held=first.message.all_artefacts())
    assert {urn: found.verdict == "accepted" for urn, found in expected.items()} == {
        urn: recorded[urn] for urn in expected
    }
    (refused,) = (found for found in expected.values() if found.verdict == "refused")
    assert refused.rule == "fmr.lower-version"
    assert sl.SdmxUrn.parse(refused.urn).version == "1.6.0"
    refusal = _outcomes("apart")["combined-apart-4"]["refusal"]
    assert str(refusal).startswith(f"{refused.urn}: Version '1.6.0' is lower then the latest version '1.7.0'")
