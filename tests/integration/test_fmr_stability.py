"""`fmr.unstable-reference`: a stable artefact references only stable ones.

The registry-rules recording sent FMR 12.5.0 a concept scheme at each kind of
version referencing a draft, a major-0 and a legacy codelist. The rule's
predicates are held against every pair recorded, and the plan against the
refusals FMR made.
"""

import json

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Target, _fmr_stability
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

registry_rules = pytest.importorskip("bench.fmr.registry_rules")

_CASE = recordings("12.5.0") / "registry-rules"
_TARGET = Target.fmr("12.5.0")


def _refusal(step: str) -> str | None:
    refusal = json.loads((_CASE / "outcomes.json").read_text())[step]["refusal"]
    assert refusal is None or isinstance(refusal, str)
    return refusal


def _read(name: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / name).read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


# ── The rule against the recording ──────────────────────────────────────────


@pytest.mark.parametrize("referrer", list(registry_rules.REFERRERS))
@pytest.mark.parametrize("referenced", ["draft", "zero"])
def test_the_rule_refuses_exactly_the_pairs_fmr_refused(referrer: str, referenced: str):
    refusal = _refusal(f"reference-{referrer}-to-{referenced}")
    predicted = _fmr_stability.stable(registry_rules.REFERRERS[referrer]) and _fmr_stability.unstable(
        registry_rules.REFERENCED[referenced]
    )
    assert predicted == (refusal is not None)
    if refusal is not None:
        assert "to unstable structure" in refusal


def test_the_recording_discriminates():
    """Discrimination: of the eight pairs, FMR refused two and took six."""
    refused = [
        (referrer, referenced)
        for referrer in registry_rules.REFERRERS
        for referenced in ("draft", "zero")
        if _refusal(f"reference-{referrer}-to-{referenced}") is not None
    ]
    assert refused == [("final", "draft"), ("final", "zero")]


@pytest.mark.parametrize("referenced", ["draft", "zero"])
def test_the_plan_asks_about_the_referrer_fmr_refused(referenced: str):
    step = f"reference-final-to-{referenced}"
    plan = sl.migration.plan(
        sl.StructureMessage(
            codelists=_read(f"referenced-{referenced}.xml").codelists,
            concept_schemes=_read(f"{step}.xml").concept_schemes,
        ),
        target=_TARGET,
    )
    (question,) = [q for q in plan.questions if q.rule == "fmr.unstable-reference"]
    assert str(_refusal(step)).startswith(f"{question.urn}: ")


@pytest.mark.parametrize("referrer", ["draft", "zero", "legacy"])
def test_an_unstable_or_legacy_referrer_is_not_asked_about(referrer: str):
    plan = sl.migration.plan(
        sl.StructureMessage(
            codelists=_read("referenced-draft.xml").codelists,
            concept_schemes=_read(f"reference-{referrer}-to-draft.xml").concept_schemes,
        ),
        target=_TARGET,
        policy={"version.non-final": "draft"},
    )
    assert [q for q in plan.questions if q.rule == "fmr.unstable-reference"] == []


# ── The plan, as it stands after its own answers ────────────────────────────


def _codelist(version: str, *, final: bool | None = True, id_: str = "CL") -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer="AG",
        name={"en": "c"},
        version=version,
        legacy_is_final=final,
        codes=[sl.Code(id="A", name={"en": "A"})],
    )


def _scheme(version: str, codelist: sl.Codelist, *, id_: str = "CS") -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id=id_,
        maintainer="AG",
        name={"en": "s"},
        version=version,
        legacy_is_final=True,
        concepts=[sl.Concept(id="C", name={"en": "C"}, core_representation=sl.Ref.to(codelist))],
    )


def _flow(scheme: sl.ConceptScheme, codelist: sl.Codelist) -> tuple[sl.DataStructure, sl.Dataflow]:
    """A final DSD over *scheme* and a final dataflow over it."""
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        legacy_is_final=True,
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=scheme.ref_to("C"), local_representation=sl.Ref.to(codelist))],
    )
    flow = sl.Dataflow(
        id="DF", maintainer="AG", version="1.0", legacy_is_final=True, name={"en": "f"}, structure=sl.Ref.to(dsd)
    )
    return dsd, flow


#: The recommended answer to `version.non-final`, as a policy.
_DRAFT = {"version.non-final": "draft"}


def _question(plan: Plan) -> sl.migration.Question:
    (question,) = [q for q in plan.questions if q.rule == "fmr.unstable-reference"]
    return question


def _non_final() -> sl.StructureMessage:
    """CAT_DEMOGRAPHY: a scheme non-final in 2.1, referenced by a final one."""
    # CAT_DEMOGRAPHY is the case recorded in GH-466.
    codelist = _codelist("1.0", final=None)
    return sl.StructureMessage(codelists=[codelist], concept_schemes=[_scheme("1.0", codelist)])


def test_a_final_artefact_referencing_one_the_plan_drafts_is_asked_about():
    plan = sl.migration.plan(_non_final(), target=_TARGET)
    question = _question(plan)
    assert question.urn == "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS(1.0)"
    assert "references AG:CL(1.0.0-draft)" in question.question
    assert question.recommended == "draft-referrer"


def test_answering_the_referenced_one_final_asks_nothing():
    """Discrimination: the same message, its codelist made final by policy."""
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy={"version.non-final": "final"})
    assert [q for q in plan.questions if q.rule == "fmr.unstable-reference"] == []


def test_a_target_that_is_not_fmr_asks_nothing():
    plan = sl.migration.plan(_non_final(), target=Target(version="3.0"))
    assert [q for q in plan.questions if q.rule == "fmr.unstable-reference"] == []


def test_draft_referrer_drafts_what_references_it_too():
    """CCEI:DS_NRCAN_EE: drafting the scheme leaves the DSD and its dataflow referencing a draft."""
    # CCEI:DS_NRCAN_EE is the case recorded in GH-466.
    codelist = _codelist("0.2")
    scheme = _scheme("1.0", codelist)
    dsd, flow = _flow(scheme, _codelist("1.0", id_="CL_D"))
    msg = sl.StructureMessage(
        codelists=[codelist, _codelist("1.0", id_="CL_D")],
        concept_schemes=[scheme],
        data_structures=[dsd],
        dataflows=[flow],
    )
    plan = sl.migration.plan(msg, target=_TARGET)
    question = _question(plan)
    migrated = plan.apply({question.key: "draft-referrer"}).message
    assert migrated.concept_schemes[0].version == "1.0.0-draft"
    assert migrated.data_structures[0].version == "1.0.0-draft"
    assert migrated.dataflows[0].version == "1.0.0-draft"
    assert [c.version for c in migrated.codelists] == ["0.2.0", "1.0.0"]
    assert list(_fmr_stability.refusals(migrated)) == []


def test_stabilise_moves_a_major_0_version_to_1_0_0():
    codelist = _codelist("0.2")
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[codelist], concept_schemes=[_scheme("1.0", codelist)]), target=_TARGET
    )
    migrated = plan.apply({_question(plan).key: "stabilise"}).message
    assert migrated.codelists[0].version == "1.0.0"
    representation = migrated.concept_schemes[0].concepts["C"].core_representation
    assert isinstance(representation, sl.Ref)
    assert representation.urn.version == "1.0.0"


def test_stabilise_drops_a_draft_suffix():
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy=_DRAFT)
    migrated = plan.apply({_question(plan).key: "stabilise"}).message
    assert migrated.codelists[0].version == "1.0.0"


def test_stabilise_is_not_offered_when_the_stable_version_is_taken():
    codelist = _codelist("0.2")
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[codelist, _codelist("1.0")], concept_schemes=[_scheme("1.0", codelist)]),
        target=_TARGET,
    )
    assert [o.id for o in _question(plan).options] == ["draft-referrer", "omit-referrer", "keep"]


def test_stabilise_is_not_offered_for_an_artefact_the_message_does_not_hold():
    external = _codelist("0.2.0", final=None)
    plan = sl.migration.plan(sl.StructureMessage(concept_schemes=[_scheme("1.0", external)]), target=_TARGET)
    assert [o.id for o in _question(plan).options] == ["draft-referrer", "omit-referrer", "keep"]


def test_omit_referrer_leaves_it_out():
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy=_DRAFT)
    migrated = plan.apply({_question(plan).key: "omit-referrer"}).message
    assert len(migrated.concept_schemes) == 0


def test_keep_sends_the_reference_fmr_refuses():
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy=_DRAFT)
    migrated = plan.apply({_question(plan).key: "keep"}).message
    assert [(r.id, t.version) for r, t in _fmr_stability.refusals(migrated)] == [("CS", "1.0.0-draft")]


def test_an_answer_that_makes_an_unforeseen_reference_is_refused():
    """Planned with the codelist final, applied with it a draft: apply refuses."""
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy={"version.non-final": "final"})
    (non_final,) = [q for q in plan.questions if q.rule == "version.non-final"]
    with pytest.raises(ValueError, match=r"AG:CS\(1.0.0\) references AG:CL\(1.0.0-draft\).*plan again"):
        plan.apply({non_final.key: "draft"})


def test_an_open_question_is_not_refused_on_a_partial_apply():
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy={"version.non-final": "draft"})
    migrated = plan.apply(partial=True).message
    assert len(list(_fmr_stability.refusals(migrated))) == 1


def test_a_policy_answers_the_rule():
    plan = sl.migration.plan(_non_final(), target=_TARGET, policy={**_DRAFT, "fmr.unstable-reference": "stabilise"})
    assert _question(plan).answer == "stabilise"
    assert plan.apply().message.codelists[0].version == "1.0.0"


def test_a_reference_to_an_item_is_judged_by_its_scheme():
    """Categorisations reference a category; a dimension's concept is the same shape."""
    # The categorisations are the case recorded in GH-466.
    concepts = attrs.evolve(_scheme("1.0", _codelist("1.0")), legacy_is_final=None)
    dsd, _ = _flow(concepts, _codelist("1.0"))
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[_codelist("1.0")], concept_schemes=[concepts], data_structures=[dsd]),
        target=_TARGET,
    )
    assert _question(plan).urn.endswith("DataStructure=AG:DSD(1.0)")
