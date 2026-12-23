"""`Applied.expected` held against what FMR 12.5.0 did with the same messages.

The registry-rules recording (`bench/fmr/registry_rules.py`) sent FMR small
messages, each after the ones it builds on, and kept FMR's answers. Here each
step is planned against `Target.fmr("12.5.0")` together with those earlier
messages and applied with every question left open, which sends each
artefact as the recording sent it. Each of the step's artefacts is expected
refused exactly when FMR's refusal names it, and held under the URN FMR
accepted it as.
"""

import json
import re

import pytest

import sdmxlib as sl
from sdmxlib.migration import Target
from tests.support.fmr_oracle import recordings

registry_rules = pytest.importorskip("bench.fmr.registry_rules")

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"


def _read(name: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / f"{name}.xml").read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _outcome(step: str) -> dict[str, object]:
    found = json.loads((_CASE / "outcomes.json").read_text())[step]
    assert isinstance(found, dict)
    return found


def _recorded(pattern: str) -> list[str]:
    """The recorded steps whose whole name matches *pattern*."""
    outcomes: dict[str, object] = json.loads((_CASE / "outcomes.json").read_text())
    return [step for step in outcomes if re.fullmatch(pattern, step)]


def _increment_steps() -> dict[str, tuple[str, ...]]:
    """The item, concept, time dimension id and constraint code steps, with the steps each builds on."""
    steps: dict[str, tuple[str, ...]] = {}
    for step in _recorded(r".+-patch-1\.(0\.3|1\.0)-adds"):
        steps[step] = (f"{step[:-11]}-1.0.0",)
    for step in _recorded(r"concept-.+-1\.(0\.1|1\.0)"):
        steps[step] = ("probe-items", f"{step[:-6]}-1.0.0")
    for step in _recorded(r"time-period-.+"):
        steps[step] = ("probe-items",)
    for step in _recorded(r"constraint-code-(?!items).+"):
        steps[step] = ("constraint-code-items",)
    return steps


def _steps() -> dict[str, tuple[str, ...]]:
    """Each step checked here, with the steps it builds on."""
    steps: dict[str, tuple[str, ...]] = {
        "actual": ("base",),
        "external-without-uri": (),
        "codelist-lower-case-1.0": (),
        "codelist-lower-case-1.0.0": (),
    }
    for kind in ("codelist", *registry_rules.SCHEMES):
        steps[f"{kind}-1.1.0-removes"] = (f"{kind}-1.0.0",)
        steps[f"{kind}-2.0.0-removes"] = (f"{kind}-1.0.0",)
    for probe in [f"dsd-{p}" for p in registry_rules.DSD_CHANGES] + [f"msd-{p}" for p in registry_rules.MSD_CHANGES]:
        steps[f"{probe}-1.1.0"] = ("probe-items", f"{probe}-1.0.0")
        steps[f"{probe}-2.0.0"] = ("probe-items", f"{probe}-1.0.0")
        steps[f"{probe}-patch-1.0.1"] = ("probe-items", f"{probe}-patch-1.0.0")
    for probe in [f"{kind}-{p}" for kind in registry_rules.FLOW_KINDS for p in registry_rules.FLOW_CHANGES]:
        steps[f"{probe}-1.1.0"] = ("flow-items", f"{probe}-1.0.0")
        steps[f"{probe}-2.0.0"] = ("flow-items", f"{probe}-1.0.0")
        steps[f"{probe}-patch-1.0.1"] = ("flow-items", f"{probe}-patch-1.0.0")
    steps.update(_increment_steps())
    for referrer in registry_rules.REFERRERS:
        for referenced in registry_rules.REFERENCED:
            steps[f"reference-{referrer}-to-{referenced}"] = (f"referenced-{referenced}",)
    # Planned with the codelist they reference, a plan's answers move it to
    # three parts; it keeps 1.0 here only because its version question is
    # open. `test_a_reference_left_at_a_two_part_version_...` plans these
    # steps with the codelist held elsewhere, as FMR held it.
    del steps["reference-draft-to-legacy"], steps["reference-zero-to-legacy"]
    return steps


_STEPS = _steps()


def _merged(names: tuple[str, ...]) -> sl.StructureMessage:
    msgs = [_read(name) for name in names]
    merged = sl.StructureMessage(
        concept_schemes=[a for m in msgs for a in m.concept_schemes],
        category_schemes=[a for m in msgs for a in m.category_schemes],
        value_lists=[a for m in msgs for a in m.value_lists],
        codelists=[a for m in msgs for a in m.codelists],
        data_structures=[a for m in msgs for a in m.data_structures],
        dataflows=[a for m in msgs for a in m.dataflows],
        metadata_structures=[a for m in msgs for a in m.metadata_structures],
        metadataflows=[a for m in msgs for a in m.metadataflows],
        data_provider_schemes=[a for m in msgs for a in m.data_provider_schemes],
        provision_agreements=[a for m in msgs for a in m.provision_agreements],
        metadata_provider_schemes=[a for m in msgs for a in m.metadata_provider_schemes],
        metadata_provision_agreements=[a for m in msgs for a in m.metadata_provision_agreements],
        constraints=[a for m in msgs for a in m.constraints],
    )
    # The kinds the recordings hold; anything else would be lost here.
    assert len(merged.all_artefacts()) == sum(len(m.all_artefacts()) for m in msgs)
    return merged


def _verdicts(step: str) -> dict[str, sl.migration.Expected]:
    """The expectation for each artefact the step sent, by the URN it was sent at."""
    applied = sl.migration.plan(_merged((*_STEPS[step], step)), target=Target.fmr("12.5.0")).apply(partial=True)
    sent = [str(sl.artefact_urn(artefact)) for artefact in _read(step).all_artefacts()]
    assert sent
    assert all(applied.fates[urn].new_urn == urn for urn in sent), "the step is sent as recorded"
    return {urn: applied.expected[urn] for urn in sent}


def _names(refusal: str, urn: str) -> bool:
    """Whether FMR's *refusal* is of the artefact at *urn*: by its URN, or as the structure a reference is from."""
    parsed = sl.SdmxUrn.parse(urn)
    return urn in refusal or f"'{parsed.agency}:{parsed.id}({parsed.version})' to structure" in refusal


@pytest.mark.parametrize("step", sorted(_STEPS))
def test_the_expected_verdict_is_the_one_fmr_gave(step: str):
    outcome = _outcome(step)
    refusal = outcome["refusal"]
    accepted = outcome["accepted"]
    assert refusal is None or isinstance(refusal, str)
    assert isinstance(accepted, list)
    for urn, expected in _verdicts(step).items():
        if expected.verdict == "refused":
            assert refusal is not None, urn
            assert _names(refusal, urn)
        else:
            assert refusal is None or not _names(refusal, urn), urn
            assert (expected.held or urn) in accepted


@pytest.mark.parametrize(
    ("prefix", "steps", "refused"),
    [
        (r".*-patch-1\.0\.1", 40, 29),
        (r"concept-", 22, 13),
        (r"time-period-", 4, 2),
        (r"constraint-code-", 16, 10),
    ],
    ids=["patch", "concept", "time-period", "constraint-code"],
)
def test_each_family_of_steps_holds_refusals_and_acceptances(prefix: str, steps: int, refused: int):
    """Discrimination: FMR refused some steps of each family and took the rest."""
    family = [step for step in _STEPS if re.match(prefix, step)]
    assert len(family) == steps
    assert sum(_outcome(step)["refusal"] is not None for step in family) == refused


def test_the_steps_discriminate():
    """Discrimination: FMR refused some of the steps and took others, and held one under another id."""
    verdicts = {step: {e.verdict for e in _verdicts(step).values()} for step in _STEPS}
    assert {step for step, found in verdicts.items() if "refused" in found}
    assert {step for step, found in verdicts.items() if found == {"accepted"}}
    assert {step for step, found in verdicts.items() if "held" in found} == {
        "codelist-lower-case-1.0",
        "codelist-lower-case-1.0.0",
    }


#: The referrers at a semantic version. A legacy referrer the message holds
#: moves to three parts, so the recorded legacy-to-legacy step, which FMR
#: took, is not one a plan sends.
_SEMANTIC_REFERRERS = sorted(set(registry_rules.REFERRERS) - {"legacy"})


@pytest.mark.parametrize("referrer", _SEMANTIC_REFERRERS)
def test_a_reference_left_at_a_two_part_version_is_expected_refused_as_fmr_refused_it(referrer: str):
    """FMR refused each semantic referrer of the codelist it held at 1.0."""
    # The FMR finding is in GH-488.
    step = f"reference-{referrer}-to-legacy"
    plan = sl.migration.plan(_read(step), target=Target.fmr("12.5.0"), policy={"version.external": "leave"})
    (urn,) = [str(sl.artefact_urn(artefact)) for artefact in _read(step).all_artefacts()]
    expected = plan.apply(partial=True).expected[urn]
    refusal = _outcome(step)["refusal"]
    assert isinstance(refusal, str)
    assert refusal.startswith(f"{urn}: Semantically versioned structure can not reference 2 part")
    assert (expected.verdict, expected.rule) == ("refused", "fmr.legacy-reference")
    assert len(_SEMANTIC_REFERRERS) == 3
