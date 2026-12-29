"""`fmr.lower-version` held to FMR 12.5.0's recorded answer for each version sent to a registry holding others."""

import json
import re

import pytest

import sdmxlib as sl
from sdmxlib.migration import Expected, Target, _fmr_replace, plan
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"


def _outcomes() -> dict[str, dict[str, object]]:
    found: dict[str, dict[str, object]] = json.loads((_CASE / "outcomes.json").read_text())
    return found


def _loads(step: str, outcomes: dict[str, dict[str, object]]) -> bool:
    """Whether *step* loads what a probe's registry holds: the probe's own name, then ``-held``."""
    return step == "lower-version-kind-items" or (step.endswith("-held") and step.removesuffix("-held") in outcomes)


def _probes() -> list[str]:
    """Each step that sends a version judged against what the registry holds."""
    outcomes = _outcomes()
    return sorted(step for step in outcomes if step.startswith("lower-version-") and not _loads(step, outcomes))


_PROBES = _probes()


def _read(step: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / f"{step}.xml").read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _held(step: str) -> list[str]:
    """The URNs the registry held of the probe's artefact when *step* was sent."""
    loaded = _CASE / f"{step}-held.xml"
    return [str(sl.artefact_urn(a)) for a in _read(f"{step}-held").all_artefacts()] if loaded.exists() else []


def _expected(step: str) -> dict[str, Expected]:
    sent = _read(step)
    accepted = {
        urn: Expected(urn=urn, verdict="accepted") for urn in (str(sl.artefact_urn(a)) for a in sent.all_artefacts())
    }
    # Each step is one POST, so several versions in it go as one message.
    return _fmr_replace.expected(sent, accepted, held=_held(step), only=None, target=Target.fmr("12.5.0"), whole=True)


@pytest.mark.parametrize("step", _PROBES)
def test_a_version_is_expected_refused_exactly_when_fmr_refused_it(step: str):
    refusal = _outcomes()[step]["refusal"]
    refused = [found for found in _expected(step).values() if found.verdict == "refused"]
    assert bool(refused) == (refusal is not None)
    if refused:
        (found,) = refused
        assert found.rule == "fmr.lower-version"
        assert isinstance(refusal, str)
        assert refusal.startswith(
            f"{found.urn}: Version '{sl.SdmxUrn.parse(found.urn).version}' is lower then the latest"
        )
        highest = re.search(r"latest version '([^']+)'", refusal)
        assert highest is not None
        assert str(found.reason).startswith(f"FMR holds it at {highest[1]}, ")


def test_the_probes_hold_refusals_and_acceptances():
    """Discrimination: FMR refused nine of the 19 probes and took ten, and each held step loaded."""
    outcomes = _outcomes()
    assert len(_PROBES) == 19
    assert sum(outcomes[step]["refusal"] is not None for step in _PROBES) == 9
    loads = [step for step in outcomes if step.startswith("lower-version-") and _loads(step, outcomes)]
    assert len(loads) == 19
    assert [step for step in loads if outcomes[step]["refusal"] is not None] == []


def test_expected_for_replace_refuses_the_recorded_patch_below_a_held_minor():
    """The same answer through `Applied.expected_for`, which `expected` alone gives as accepted."""
    step = "lower-version-patch"
    applied = plan(_read(step), target=Target.fmr("12.5.0")).apply()
    (urn,) = applied.expected
    assert applied.expected[urn].verdict == "accepted"
    found = applied.expected_for(action="replace", held=_held(step))[urn]
    assert (found.verdict, found.rule) == ("refused", "fmr.lower-version")
    assert str(_outcomes()[step]["refusal"]).startswith(f"{urn}: ")
