"""`plan(held=...)`: the version rules judged against the stable versions the registry holds."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Plan, Question, Target

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codes(version: str, codes: str, *, final: bool | None = None) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        name={"en": "c"},
        version=version,
        legacy_is_final=final,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _urn(version: str) -> str:
    return str(sl.Codelist.urn_for(agency="AG", id="CL", version=version))


def _plan(*sent: sl.Codelist, held: list[sl.Codelist | str], target: Target = _FMR) -> Plan:
    """The plan of *sent*, each new version of a held artefact answered as sent under replace."""
    msg = sl.StructureMessage(codelists=list(sent))
    return sl.migration.plan(msg, target=target, held=held, policy={"fmr.held-version": "replace"})


def _version_rules(plan: Plan) -> list[str]:
    """The rule of each question the version rules ask, which leaves out ``fmr.held-version``'s."""
    return [question.rule for question in plan.questions if question.rule != "fmr.held-version"]


def _question(plan: Plan, rule: str) -> Question:
    (question,) = [q for q in plan.questions if q.rule == rule]
    return question


def _moves(question: Question, option: str) -> dict[str, str]:
    edits = question.option(option).edits
    return {edit.old.version: edit.new.version for edit in edits if isinstance(edit, Move)}


def test_a_version_that_adds_to_a_held_one_is_asked_about_and_moves_to_the_next_minor():
    plan = _plan(_codes("1.0.1", "ABC"), held=[_codes("1.0.0", "AB")])
    question = _question(plan, "fmr.version-increment")
    assert question.question == (
        "AG:CL 1.0.1 adds C to the final 1.0.0 before it, and FMR refuses a version that adds items short of the "
        "next minor. What should its versions be?"
    )
    assert [option.id for option in question.options] == ["renumber", "keep"]
    assert _moves(question, "renumber") == {"1.0.1": "1.1.0"}
    assert question.option("keep").refuses == (_urn("1.0.1"),)


def test_a_held_version_named_by_its_urn_alone_is_not_judged_against():
    """Discrimination: the step is read off the held content, which a URN does not carry."""
    assert _version_rules(_plan(_codes("1.0.1", "ABC"), held=[_urn("1.0.0")])) == []
    assert _version_rules(_plan(_codes("1.0.1", "ABC"), held=[])) == []


def test_a_held_version_the_message_sends_again_is_the_messages():
    plan = _plan(_codes("1.0.0", "AB"), _codes("1.1.0", "ABC"), held=[_codes("1.0.0", "ABCD")])
    assert _version_rules(plan) == []


def test_renumber_moves_a_major_step_above_every_major_the_registry_holds():
    plan = _plan(_codes("1.1.0", "A"), _codes("1.2.0", "A"), held=[_codes("1.0.0", "AB"), _urn("2.0.0")])
    question = _question(plan, "fmr.version-increment")
    assert _moves(question, "renumber") == {"1.1.0": "3.0.0", "1.2.0": "3.1.0"}
    applied = plan.apply({question.key: "renumber"})
    assert [codelist.version for codelist in applied.message.codelists] == ["3.0.0", "3.1.0"]


def test_renumber_takes_the_next_major_when_the_registry_holds_none_above():
    """Discrimination: the held majors alone push the move past the next major."""
    plan = _plan(_codes("1.1.0", "A"), held=[_codes("1.0.0", "AB")])
    assert _moves(_question(plan, "fmr.version-increment"), "renumber") == {"1.1.0": "2.0.0"}


def test_a_version_below_the_latest_held_in_its_major_is_asked_about():
    plan = _plan(_codes("1.0.1", "AB"), held=[_urn("1.1.0")])
    question = _question(plan, "fmr.lower-version")
    assert question.question == (
        "AG:CL 1.0.1 is lower than 1.1.0, the latest version FMR holds in the same major, and FMR refuses a stable "
        "version below it. What should happen to it?"
    )
    assert ([option.id for option in question.options], question.recommended) == (["omit", "keep"], None)
    assert list(plan.apply({question.key: "omit"}).message.codelists) == []
    kept = plan.apply({question.key: "keep"})
    assert kept.expected[_urn("1.0.1")].verdict == "refused"


@pytest.mark.parametrize("held", ["2.0.0", "1.0.0-draft", "0.9.0", "1.0"], ids=["major", "draft", "zero", "legacy"])
def test_a_version_of_another_major_or_one_fmr_does_not_judge_refuses_nothing_as_lower(held: str):
    assert _version_rules(_plan(_codes("1.0.1", "AB"), held=[_urn(held)])) == []


def test_a_lower_version_is_not_judged_for_its_step_too():
    plan = _plan(_codes("1.0.1", "ABC"), held=[_codes("1.0.0", "AB"), _codes("1.1.0", "ABC")])
    assert [q.rule for q in plan.questions] == ["fmr.lower-version"]


def test_a_target_that_names_no_registry_does_not_read_what_is_held():
    plan = _plan(_codes("1.0.1", "ABC"), held=[_codes("1.0.0", "AB"), _urn("1.1.0")], target=Target(version="3.0"))
    assert plan.questions == ()


def _clashing() -> tuple[sl.Codelist, ...]:
    """CL at a final 2.0 beside its 2.0.0 and a 2.1.0, each holding every code, so FMR takes a bump at 2.2.0."""
    return (_codes("2.0", "ABCD", final=True), _codes("2.0.0", "AB"), _codes("2.1.0", "ABCD"))


@pytest.mark.parametrize(
    ("held", "bumped"),
    [([], "2.2.0"), (["2.2.0"], "3.0.0"), (["2.4.0"], "3.0.0"), (["2.2.0", "3.1.0"], "4.0.0")],
    ids=["nothing", "the-bump", "above-the-bump", "the-next-major-too"],
)
def test_bump_lands_on_a_version_above_what_the_registry_holds(held: list[str], bumped: str):
    plan = _plan(*_clashing(), held=[_urn(version) for version in held])
    clash = _question(plan, "version.semantic-clash")
    assert _moves(clash, "bump") == {"2.0": bumped}


def test_bump_says_what_the_registry_holds():
    clash = _question(_plan(*_clashing(), held=[_urn("2.4.0")]), "version.semantic-clash")
    assert clash.option("bump").consequence == (
        "moves to 3.0.0, the next major version nothing holds, since FMR holds 2.4.0, and refuses a stable version "
        "of that major that is not above it; references follow"
    )


def test_remediate_plans_again_with_what_the_registry_holds():
    plan = _plan(_codes("1.0.1", "ABC"), held=[_codes("1.0.0", "AB")])
    question = _question(plan, "fmr.version-increment")
    assert question.key not in plan.remediate({question.key: "renumber"}).settled


def test_settled_judges_a_flow_against_what_the_registry_holds():
    concepts = sl.ConceptScheme(
        id="CS", maintainer="AG", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )

    def structure(version: str) -> sl.DataStructure:
        text = sl.Facet(type="String")
        dimension = sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=text)
        return sl.DataStructure(id="DSD", maintainer="AG", version=version, name={"en": "d"}, dimensions=[dimension])

    def flow(version: str, of: sl.DataStructure) -> sl.Dataflow:
        return sl.Dataflow(id="DF", maintainer="AG", version=version, name={"en": "f"}, structure=sl.Ref.to(of))

    first, second = structure("1.0.0"), structure("2.0.0")
    msg = sl.StructureMessage(
        concept_schemes=[concepts], data_structures=[first, second], dataflows=[flow("1.1.0", second)]
    )
    plan = sl.migration.plan(msg, target=_FMR, held=[flow("1.0.0", first)])
    question = _question(plan, "fmr.version-increment")
    assert question.urn == str(flow("1.1.0", second).urn)
    assert question.key not in plan.settled({})
