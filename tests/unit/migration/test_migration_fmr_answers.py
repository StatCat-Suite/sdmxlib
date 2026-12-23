"""The FMR stability questions are judged on the answers `Plan.apply` is given.

`fmr.legacy-reference` and `fmr.unstable-reference` are asked as the plan
stands. A row answer to another question can move the reference each asks
about; that question's answer then makes no edit and expects no refusal.
"""

from collections.abc import Callable

import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Target, plan

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")

_CONCEPTS = sl.ConceptScheme(
    id="CS", maintainer="AG", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
)


def _dsd(codelist: sl.Ref[sl.Codelist]) -> sl.DataStructure:
    return sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=_CONCEPTS.ref_to("D"), local_representation=codelist)],
    )


def _external() -> tuple[Plan, sl.DataStructure]:
    """A final DSD over a codelist held elsewhere at 1.0, planned with no policy."""
    codelist = sl.Ref[sl.Codelist].unresolved(sl.Codelist.urn_for(agency="EXT", id="CL", version="1.0"))
    dsd = _dsd(codelist)
    msg = sl.StructureMessage(concept_schemes=[_CONCEPTS], data_structures=[dsd])
    return plan(msg, target=_FMR), dsd


def _draft() -> tuple[Plan, sl.DataStructure]:
    """A final DSD over a non-final codelist at 1.0, which the plan recommends drafting."""
    codelist = sl.Codelist(
        id="CL", maintainer="AG", version="1.0", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )
    dsd = _dsd(sl.Ref[sl.Codelist].unresolved(codelist.urn))
    msg = sl.StructureMessage(concept_schemes=[_CONCEPTS], codelists=[codelist], data_structures=[dsd])
    return plan(msg, target=_FMR), dsd


def _key(planned: Plan, rule: str) -> str:
    (question,) = [q for q in planned.questions if q.rule == rule]
    return question.key


def _moved(planned: Plan, rule: str, answer: str | None) -> dict[str, str]:
    """Every question at its answer, or else its recommended option; *rule*'s one at *answer*, if given."""
    answers = {q.key: q.answer or q.recommended or q.options[0].id for q in planned.questions}
    answers[_key(planned, "version.external" if rule == "fmr.legacy-reference" else "version.non-final")] = "final"
    if answer is None:
        del answers[_key(planned, rule)]
    else:
        answers[_key(planned, rule)] = answer
    return answers


_CASES = [
    pytest.param(_external, "fmr.legacy-reference", "omit", id="legacy-omit"),
    pytest.param(_external, "fmr.legacy-reference", "keep", id="legacy-keep"),
    pytest.param(_external, "fmr.legacy-reference", None, id="legacy-open"),
    pytest.param(_draft, "fmr.unstable-reference", "draft-referrer", id="unstable-draft-referrer"),
    pytest.param(_draft, "fmr.unstable-reference", "omit-referrer", id="unstable-omit-referrer"),
    pytest.param(_draft, "fmr.unstable-reference", "keep", id="unstable-keep"),
    pytest.param(_draft, "fmr.unstable-reference", None, id="unstable-open"),
]


@pytest.mark.parametrize(("planned_with", "rule", "answer"), _CASES)
def test_a_row_answer_that_moves_the_reference_settles_the_stability_question(
    planned_with: Callable[[], tuple[Plan, sl.DataStructure]], rule: str, answer: str | None
):
    planned, dsd = planned_with()
    applied = planned.apply(_moved(planned, rule, answer))
    fate = applied.fates[str(dsd.urn)]
    assert (fate.kind, fate.new_urn) == ("migrated", str(dsd.urn))
    assert _key(planned, rule) not in fate.answers
    assert applied.expected[str(dsd.urn)].verdict == "accepted"


@pytest.mark.parametrize(("planned_with", "rule", "answer"), [_CASES[0], _CASES[1], _CASES[4], _CASES[5]])
def test_the_stability_answer_still_acts_while_the_reference_stays(
    planned_with: Callable[[], tuple[Plan, sl.DataStructure]], rule: str, answer: str | None
):
    planned, dsd = planned_with()
    assert answer is not None
    answers = {q.key: q.answer or q.recommended or q.options[0].id for q in planned.questions}
    answers[_key(planned, "version.external" if rule == "fmr.legacy-reference" else "version.non-final")] = (
        "leave" if rule == "fmr.legacy-reference" else "draft"
    )
    answers[_key(planned, rule)] = answer
    applied = planned.apply(answers)
    if answer.startswith("omit"):
        assert applied.fates[str(dsd.urn)].kind == "omitted"
    else:
        assert (applied.expected[str(dsd.urn)].verdict, applied.expected[str(dsd.urn)].rule) == ("refused", rule)


def test_an_answer_to_a_settled_question_still_names_one_of_its_options():
    planned, _ = _external()
    answers = _moved(planned, "fmr.legacy-reference", "omit")
    answers[_key(planned, "fmr.legacy-reference")] = "nonsense"
    with pytest.raises(ValueError, match="nonsense"):
        planned.apply(answers)


def test_an_open_question_counts_at_its_recommended_option_as_the_plan_counted_it():
    planned, dsd = _draft()
    applied = planned.apply(partial=True)
    expected = applied.expected[str(dsd.urn)]
    assert (expected.verdict, expected.rule) == ("refused", "fmr.unstable-reference")


def test_a_legacy_reference_question_depends_on_the_version_external_question_of_its_target():
    planned, _ = _external()
    (question,) = [q for q in planned.questions if q.rule == "fmr.legacy-reference"]
    owner = sl.Codelist.urn_for(agency="EXT", id="CL", version="1.0")
    assert question.depends_on == (f"version.external@{owner}",)


def test_an_unstable_reference_question_depends_on_the_version_question_of_its_target():
    planned, _ = _draft()
    (question,) = [q for q in planned.questions if q.rule == "fmr.unstable-reference"]
    codelist = sl.Codelist.urn_for(agency="AG", id="CL", version="1.0")
    assert question.depends_on == (f"version.non-final@{codelist}",)


def test_an_unstable_reference_to_a_draft_no_question_moves_depends_on_nothing():
    """Discrimination: a 3.x draft codelist has no version question, so nothing can settle the question."""
    codelist = sl.Codelist(
        id="CL", maintainer="AG", version="1.0.0-draft", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS], codelists=[codelist], data_structures=[_dsd(sl.Ref.to(codelist))]
    )
    (question,) = [q for q in plan(msg, target=_FMR).questions if q.rule == "fmr.unstable-reference"]
    assert question.depends_on == ()


@pytest.mark.parametrize(
    ("planned_with", "rule", "moving", "staying"),
    [
        pytest.param(_external, "fmr.legacy-reference", "final", "leave", id="legacy"),
        pytest.param(_draft, "fmr.unstable-reference", "final", "draft", id="unstable"),
    ],
)
def test_settled_names_the_stability_question_once_a_question_it_depends_on_moves_its_reference(
    planned_with: Callable[[], tuple[Plan, sl.DataStructure]], rule: str, moving: str, staying: str
):
    planned, _ = planned_with()
    (question,) = [q for q in planned.questions if q.rule == rule]
    (depended,) = question.depends_on
    assert depended in {q.key for q in planned.questions}
    assert question.key in planned.settled({depended: moving})
    assert question.key not in planned.settled({depended: staying})
    assert question.key not in planned.settled({})


def test_settled_refuses_an_option_its_question_does_not_take():
    planned, _ = _external()
    (question,) = [q for q in planned.questions if q.rule == "fmr.legacy-reference"]
    with pytest.raises(ValueError, match="nonsense"):
        planned.settled({question.depends_on[0]: "nonsense"})


def _clash() -> tuple[Plan, sl.ConceptScheme]:
    """A final concept scheme over a non-final ``1.0`` codelist whose ``1.0.0`` the message holds too."""

    def codelist(version: str, *, final: bool) -> sl.Codelist:
        return sl.Codelist(
            id="CL",
            maintainer="AG",
            version=version,
            name={"en": "c"},
            legacy_is_final=final,
            codes=[sl.Code(id="A", name={"en": "a"})],
        )

    legacy = codelist("1.0", final=False)
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        name={"en": "cs"},
        legacy_is_final=True,
        concepts=[sl.Concept(id="D", name={"en": "d"}, core_representation=sl.Ref.to(legacy))],
    )
    msg = sl.StructureMessage(codelists=[legacy, codelist("1.0.0", final=True)], concept_schemes=[scheme])
    return plan(msg, target=_FMR), scheme


def test_a_referrer_is_asked_about_when_an_open_option_would_move_its_reference_to_a_draft():
    """``version.semantic-clash`` recommends nothing, and its ``bump`` moves the non-final codelist to a draft."""
    planned, scheme = _clash()
    (clash,) = [q for q in planned.questions if q.rule == "version.semantic-clash"]
    assert clash.recommended is None
    (question,) = [q for q in planned.questions if q.rule == "fmr.unstable-reference"]
    assert question.urn == str(scheme.urn)
    assert question.depends_on == (clash.key,)
    applied = planned.apply({clash.key: "bump", question.key: "draft-referrer"})
    assert [(a.id, a.version) for a in applied.message.concept_schemes] == [("CS", "1.0.0-draft")]


def test_the_referrer_question_is_settled_by_an_answer_that_keeps_its_reference_stable():
    planned, _ = _clash()
    (clash,) = [q for q in planned.questions if q.rule == "version.semantic-clash"]
    (question,) = [q for q in planned.questions if q.rule == "fmr.unstable-reference"]
    assert planned.settled({clash.key: "keep-semantic"}) == {question.key}
    assert planned.settled({clash.key: "bump"}) == frozenset()
    applied = planned.apply({clash.key: "keep-semantic"})
    assert [(a.id, a.version) for a in applied.message.concept_schemes] == [("CS", "1.0.0")]
