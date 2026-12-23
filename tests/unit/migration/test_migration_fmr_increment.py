"""`fmr.version-increment`'s two steps, the concept scheme judge, and `version.semantic-clash`'s bump on FMR."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Plan, Question, Target

pytestmark = pytest.mark.unit

_TARGET = Target.fmr("12.5.0")


def _codes(version: str, codes: str, *, final: bool | None = None) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        name={"en": "c"},
        version=version,
        legacy_is_final=final,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _plan(*codelists: sl.Codelist, target: Target = _TARGET, policy: dict[str, str] | None = None) -> Plan:
    return sl.migration.plan(sl.StructureMessage(codelists=list(codelists)), target=target, policy=policy)


def _question(plan: Plan, rule: str = "fmr.version-increment") -> Question:
    (question,) = [q for q in plan.questions if q.rule == rule]
    return question


def _moves(question: Question, option: str) -> dict[str, str]:
    edits = question.option(option).edits
    return {edit.old.version: edit.new.version for edit in edits if isinstance(edit, Move)}


def _versions(plan: Plan, answers: dict[str, str]) -> list[str]:
    return [codelist.version for codelist in plan.apply(answers).message.codelists]


def test_a_patch_that_adds_moves_to_the_next_minor_and_the_patch_after_it_follows():
    plan = _plan(_codes("1.0.0", "AB"), _codes("1.0.1", "ABC"), _codes("1.0.2", "ABC"))
    question = _question(plan)
    assert question.question == (
        "AG:CL 1.0.1 adds C to the final 1.0.0 before it, and FMR refuses a version that adds items short of the "
        "next minor. What should its versions be?"
    )
    assert _moves(question, "renumber") == {"1.0.1": "1.1.0", "1.0.2": "1.1.1"}
    # Sent as numbered, 1.0.2 is judged against 1.0.0, the last version FMR took, and adds C to it too.
    assert question.option("keep").refuses == tuple(
        str(sl.Codelist.urn_for(agency="AG", id="CL", version=version)) for version in ("1.0.1", "1.0.2")
    )


def test_a_patch_that_changes_no_item_asks_nothing():
    renamed = attrs.evolve(_codes("1.0.1", "BA"), name={"en": "renamed"})
    assert _plan(_codes("1.0.0", "AB"), renamed).questions == ()


def test_an_addition_and_a_removal_in_one_run_each_take_their_step():
    """1.0.1 adds C and needs 1.1.0; 1.0.2 removes A from it and needs the major after that."""
    plan = _plan(_codes("1.0.0", "AB"), _codes("1.0.1", "ABC"), _codes("1.0.2", "BC"))
    question = _question(plan)
    assert "and 1 later version falls short of its step too" in question.question
    assert _moves(question, "renumber") == {"1.0.1": "1.1.0", "1.0.2": "2.0.0"}
    assert _versions(plan, {question.key: "renumber"}) == ["1.0.0", "1.1.0", "2.0.0"]


def test_a_removal_at_a_patch_needs_the_major_and_wins_over_what_it_adds():
    plan = _plan(_codes("1.0.0", "AB"), _codes("1.0.1", "AC"))
    question = _question(plan)
    assert "removes B from the final 1.0.0 before it" in question.question
    assert _moves(question, "renumber") == {"1.0.1": "2.0.0"}


def _concepts(version: str, codelist: sl.Codelist | None, *, parent: str | None = None) -> sl.ConceptScheme:
    representation = None if codelist is None else sl.Ref.to(codelist)
    return sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        name={"en": "cs"},
        version=version,
        concepts=[
            sl.Concept(id="A", name={"en": "A"}, core_representation=representation, parent_id=parent),
            sl.Concept(id="B", name={"en": "B"}),
        ],
    )


def test_a_concept_scheme_is_judged_on_the_version_the_codelist_answer_makes():
    """CL 1.1.0 removes a code, so `renumber` makes it 2.0.0, and the concept scheme naming it needs its major too."""
    first, second = _codes("1.0.0", "AB"), _codes("1.1.0", "A")
    msg = sl.StructureMessage(
        codelists=[first, second], concept_schemes=[_concepts("1.0.0", first), _concepts("1.1.0", second)]
    )
    renumbered = sl.migration.plan(msg, target=_TARGET)
    scheme = next(q for q in renumbered.questions if "ConceptScheme" in q.urn)
    assert "removes or changes A of the final 1.0.0 before it" in scheme.question
    assert _moves(scheme, "renumber") == {"1.1.0": "2.0.0"}
    # Kept at 1.1.0, the codelist is a minor move of the reference, which the scheme's 1.1.0 covers.
    kept = sl.migration.plan(msg, target=_TARGET, policy={"fmr.version-increment": "keep"})
    assert [q.urn for q in kept.questions if "ConceptScheme" in q.urn] == []


def test_a_concept_reference_moved_a_minor_needs_the_schemes_next_minor():
    first, second = _codes("1.0.0", "AB"), _codes("1.1.0", "ABC")
    msg = sl.StructureMessage(
        codelists=[first, second], concept_schemes=[_concepts("1.0.0", first), _concepts("1.0.1", second)]
    )
    question = _question(sl.migration.plan(msg, target=_TARGET))
    assert question.question == (
        "AG:CS 1.0.1 moves the reference of A to a new minor version since the final 1.0.0 before it, and FMR "
        "refuses a version that moves a reference to a new minor version short of the next minor. "
        "What should its versions be?"
    )
    assert _moves(question, "renumber") == {"1.0.1": "1.1.0"}


def test_a_concepts_parent_counts_and_a_bare_string_does_not():
    plain = _concepts("1.0.0", None)
    texted = attrs.evolve(
        _concepts("1.0.1", None),
        concepts=[
            sl.Concept(id="A", name={"en": "A"}, core_representation=sl.Facet(type="String", is_multilingual=False)),
            sl.Concept(id="B", name={"en": "B"}),
        ],
    )
    target = _TARGET
    assert sl.migration.plan(sl.StructureMessage(concept_schemes=[plain, texted]), target=target).questions == ()
    parented = sl.StructureMessage(concept_schemes=[plain, _concepts("1.1.0", None, parent="B")])
    assert _moves(_question(sl.migration.plan(parented, target=target)), "renumber") == {"1.1.0": "2.0.0"}


def _clashing(legacy: str) -> tuple[sl.Codelist, ...]:
    """CL at a final 2.0 holding *legacy*, at 2.0.0 and at 2.1.0, as .Stat's CH1:CL_FREQ is held."""
    return (_codes("2.0", legacy, final=True), _codes("2.0.0", "AB"), _codes("2.1.0", "ABCD"))


def test_bump_moves_to_the_next_major_when_fmr_would_refuse_the_next_minor():
    plan = _plan(*_clashing("AB"))
    clash = _question(plan, "version.semantic-clash")
    assert _moves(clash, "bump") == {"2.0": "3.0.0"}
    assert clash.option("bump").consequence == (
        "moves to 3.0.0, the next major version nothing holds, since FMR refuses it at 2.2.0, where it removes "
        "C, D from the final 2.1.0 before it; references follow"
    )
    # The legacy version is the clash question's: the run 2.0.0, 2.1.0 only adds, and asks nothing.
    assert [q.rule for q in plan.questions] == ["version.semantic-clash"]
    applied = plan.apply({clash.key: "bump"})
    assert [codelist.version for codelist in applied.message.codelists] == ["3.0.0", "2.0.0", "2.1.0"]
    assert {expected.verdict for expected in applied.expected.values()} == {"accepted"}


def test_bump_stays_at_the_next_minor_when_fmr_takes_it_there():
    """Discrimination: the legacy version holds every code of 2.1.0, so 2.2.0 removes nothing."""
    assert _moves(_question(_plan(*_clashing("ABCD")), "version.semantic-clash"), "bump") == {"2.0": "2.2.0"}


def test_bump_is_the_next_minor_for_a_target_that_is_not_fmr():
    plan = _plan(*_clashing("AB"), target=Target(version="3.0"))
    assert _moves(_question(plan, "version.semantic-clash"), "bump") == {"2.0": "2.2.0"}


def test_a_bump_fmr_would_refuse_the_version_after_moves_to_the_next_major():
    """At 2.2.0 the legacy content is taken, and 2.3.0 after it would then remove a code from it."""
    codelists = (*_clashing("ABCDE"), _codes("2.3.0", "ABCD"))
    clash = _question(_plan(*codelists), "version.semantic-clash")
    assert _moves(clash, "bump") == {"2.0": "3.0.0"}
    assert (
        "at 2.2.0 FMR refuses 2.3.0, which removes E from the final 2.2.0 before it" in clash.option("bump").consequence
    )


def test_a_bump_to_a_draft_is_left_at_the_next_minor():
    """FMR judges final versions only, and a legacy version that is not final bumps to a draft."""
    codelists = (_codes("2.0", "AB"), *_clashing("AB")[1:])
    assert _moves(_question(_plan(*codelists), "version.semantic-clash"), "bump") == {"2.0": "2.2.0-draft"}
