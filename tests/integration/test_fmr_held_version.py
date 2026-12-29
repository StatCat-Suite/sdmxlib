"""`fmr.held-version` held to FMR 12.5.0's recorded answers to versions sent to a registry holding ``1.0.0``."""

import json

import pytest

import sdmxlib as sl
from sdmxlib.migration import Expected, Target, plan
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"
_TARGET = Target.fmr("12.5.0")
_RULE = "fmr.held-version"
#: The setup declares the recorder's agency, which no step here sends.
_AGENCY = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).AG"
#: Each version sent to the registry holding ``1.0.0``, under ``APPEND`` and then under ``REPLACE``.
_PROBES = ("higher", "lower", "draft")


def _outcomes() -> dict[str, dict[str, object]]:
    found: dict[str, dict[str, object]] = json.loads((_CASE / "outcomes.json").read_text())
    return found


def _read(name: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / f"{name}.xml").read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _held() -> list[sl.MaintainableArtefact | str]:
    """What the registry held when each probe was sent: ``1.0.0`` as loaded, and the recorder's agency."""
    return [*_read("held-version-stable-held").codelists, _AGENCY]


def _codes(path: str) -> dict[str, str]:
    """Each version of the codelist FMR served in *path*, with its code ids joined."""
    return {codelist.version: "".join(codelist.codes.ids()) for codelist in _read(path).codelists}


@pytest.mark.parametrize("probe", _PROBES)
def test_the_plan_asks_where_fmr_refused_the_append_and_took_the_replace(probe: str):
    outcomes = _outcomes()
    sent = _read(f"held-version-{probe}-replace")
    (urn,) = (str(sl.artefact_urn(artefact)) for artefact in sent.all_artefacts())
    refusal = outcomes[f"held-version-{probe}-append"]["refusal"]
    assert isinstance(refusal, str)
    assert refusal.startswith("Can not process submission with action APPEND as it is attempting to REPLACE")
    assert outcomes[f"held-version-{probe}-replace"]["accepted"] == [urn]

    planned = plan(sent, target=_TARGET, held=_held())
    (question,) = planned.questions
    assert (question.key, question.recommended) == (f"{_RULE}@{urn}", None)
    applied = planned.apply({question.key: "replace"})
    assert applied.replaces == (urn,)
    appended = applied.expected_for(action="append", held=_held())[urn]
    assert (appended.verdict, appended.rule) == ("refused", "fmr.append-held")
    replaced = applied.expected_for(action="append", held=_held(), replace=applied.replaces)[urn]
    assert replaced == Expected(urn=urn, verdict="accepted")


def test_a_new_referrer_appended_after_the_replace_is_expected_accepted_as_fmr_took_it():
    """The load as recorded: three versions under replace, then a concept scheme that references one, appended."""
    outcomes = _outcomes()
    versions = [codelist for probe in _PROBES for codelist in _read(f"held-version-{probe}-replace").codelists]
    referrer = _read("held-version-referrer-append").concept_schemes[0]
    planned = plan(
        sl.StructureMessage(codelists=versions, concept_schemes=[referrer]),
        target=_TARGET,
        held=_held(),
        policy={_RULE: "replace"},
    )
    assert [question.rule for question in planned.questions] == [_RULE] * 3
    applied = planned.apply()
    found = applied.expected_for(action="append", held=_held(), replace=applied.replaces)
    assert {expected.verdict for expected in found.values()} == {"accepted"}
    assert outcomes["held-version-referrer-append"]["accepted"] == [str(referrer.urn)]
    # Discrimination: appended whole, the versions are refused and the referrer follows the one it references.
    appended = applied.expected_for(action="append", held=_held())
    assert [expected.verdict for expected in appended.values()] == ["refused"] * 4
    assert appended[str(referrer.urn)].follows == str(versions[0].urn)


def test_fmr_kept_each_held_version_with_its_own_content():
    assert _codes("back/CL_HELD_STABLE-ml30") == {
        "0.9.0": "A",
        "1.0.0": "AB",
        "1.1.0": "ABC",
        "1.2.0-draft": "ABCD",
    }


def test_a_held_version_sent_with_other_content_is_refused_under_both_actions_and_not_asked_about():
    outcomes = _outcomes()
    changed = _read("held-version-changed-replace")
    assert str(outcomes["held-version-changed-append"]["refusal"]).startswith("Can not process submission")
    assert str(outcomes["held-version-changed-replace"]["refusal"]).endswith(
        "Semantically versioned structure can not be modified"
    )
    assert plan(changed, target=_TARGET, held=_held()).questions == ()


def test_a_held_draft_sent_with_other_content_is_overwritten_under_replace_and_not_asked_about():
    outcomes = _outcomes()
    held = [*_read("held-version-held-draft-held").codelists, _AGENCY]
    changed = _read("held-version-held-draft-changed-replace")
    assert str(outcomes["held-version-held-draft-changed-append"]["refusal"]).startswith("Can not process submission")
    assert outcomes["held-version-held-draft-changed-replace"]["refusal"] is None
    # The append left AB, and the replace wrote ABCD over it.
    assert _codes("back/CL_HELD_DRAFT-ml30") == {"1.0.0-draft": "ABCD"}
    assert plan(changed, target=_TARGET, held=held).questions == ()


def test_the_steps_hold_refusals_and_acceptances():
    """Discrimination: FMR refused six of the 13 steps, every append of a codelist and the changed 1.0.0."""
    outcomes = {name: found for name, found in _outcomes().items() if name.startswith("held-version-")}
    assert len(outcomes) == 13
    refused = sorted(name for name, found in outcomes.items() if found["refusal"] is not None)
    assert refused == [
        "held-version-changed-append",
        "held-version-changed-replace",
        "held-version-draft-append",
        "held-version-held-draft-changed-append",
        "held-version-higher-append",
        "held-version-lower-append",
    ]
