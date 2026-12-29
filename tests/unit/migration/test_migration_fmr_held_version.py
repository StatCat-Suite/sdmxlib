"""`fmr.held-version`: a new version of an artefact the registry holds, sent under ``replace`` in an append load."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Expected, Plan, Question, Target, rules

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")
_RULE = "fmr.held-version"


def _codes(version: str, codes: str = "A", id_: str = "CL", *, final: bool | None = None) -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer="SDMX",
        name={"en": "c"},
        version=version,
        legacy_is_final=final,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _urn(version: str, id_: str = "CL") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist=SDMX:{id_}({version})"


def _referrer(codelist: sl.Codelist) -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="SDMX",
        name={"en": "cs"},
        version="1.0.0",
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )


_CS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=SDMX:CS(1.0.0)"


def _plan(
    *sent: sl.MaintainableArtefact,
    held: list[sl.Codelist | str],
    target: Target = _FMR,
    policy: dict[str, str] | None = None,
) -> Plan:
    return sl.migration.plan(sl.StructureMessage.containing(*sent), target=target, held=held, policy=policy)


def _asked(plan: Plan) -> list[Question]:
    return [question for question in plan.questions if question.rule == _RULE]


def _verdicts(expected: dict[str, Expected]) -> dict[str, tuple[str, str | None]]:
    return {urn.rpartition("=")[2]: (found.verdict, found.rule) for urn, found in expected.items()}


def test_a_version_the_registry_lacks_of_an_artefact_it_holds_stable_is_asked_about():
    plan = _plan(_codes("1.1.0"), held=[_urn("1.0.0"), _urn("2.0.0")])
    (question,) = plan.questions
    assert question.key == f"{_RULE}@{_urn('1.1.0')}"
    assert question.question == (
        "FMR holds SDMX:CL at 1.0.0 and 2.0.0, and under append refuses every other version of it. Under replace "
        "it adds 1.1.0 and changes no version it holds. What should happen to 1.1.0?"
    )
    assert ([option.id for option in question.options], question.recommended) == (["replace", "omit"], None)
    assert plan.open == (question,)


@pytest.mark.parametrize("sent", ["1.1.0-draft", "0.9.0", "3.0.0"])
def test_every_kind_of_version_the_registry_lacks_is_asked_about(sent: str):
    (question,) = _asked(_plan(_codes(sent), held=[_urn("1.0.0")]))
    assert question.urn == _urn(sent)


@pytest.mark.parametrize("held", ["1.0.0-draft", "0.5.0", "1.0"])
def test_a_held_version_that_is_not_stable_asks_nothing(held: str):
    """Discrimination: FMR refuses under append only beside a stable version."""
    assert _asked(_plan(_codes("1.1.0"), held=[_urn(held)])) == []


def test_a_version_the_registry_holds_and_one_of_another_artefact_ask_nothing():
    plan = _plan(_codes("1.0.0"), _codes("1.1.0", id_="CL_OTHER"), held=[_urn("1.0.0")])
    assert plan.questions == ()


def test_nothing_is_asked_without_held_or_of_another_target():
    assert _plan(_codes("1.1.0"), held=[]).questions == ()
    assert _plan(_codes("1.1.0"), held=[_urn("1.0.0")], target=Target(version="3.0")).questions == ()


def test_a_version_below_the_latest_held_in_its_major_is_the_lower_version_rules():
    """FMR refuses it under replace too, so replace is not offered for it."""
    plan = _plan(_codes("1.0.1"), held=[_urn("1.1.0")])
    assert [question.rule for question in plan.questions] == ["fmr.lower-version"]


def test_a_held_id_is_matched_as_fmr_holds_it_upper_cased():
    plan = _plan(_codes("1.1.0", id_="cl"), held=[_urn("1.0.0")], policy={"fmr.id-case": "rename"})
    assert [question.urn for question in _asked(plan)] == [_urn("1.1.0", "cl")]


def test_replace_keeps_the_artefact_and_lists_it_in_replaces():
    plan = _plan(_codes("1.1.0"), _codes("1.0.0", id_="CL_NEW"), held=[_urn("1.0.0")])
    (question,) = plan.questions
    applied = plan.apply({question.key: "replace"})
    assert applied.replaces == (_urn("1.1.0"),)
    assert [codelist.version for codelist in applied.message.codelists] == ["1.1.0", "1.0.0"]
    assert applied.fates[_urn("1.1.0")].answers == {question.key: "replace"}


def test_replaces_names_the_artefact_where_the_migration_moved_it():
    plan = _plan(_codes("1.1", final=True), held=[_urn("1.0.0")], policy={_RULE: "replace"})
    (question,) = _asked(plan)
    assert question.urn == _urn("1.1")
    assert plan.apply().replaces == (_urn("1.1.0"),)


def test_omit_leaves_the_artefact_out_with_what_references_it():
    added = _codes("1.1.0")
    plan = _plan(added, _referrer(added), held=[_urn("1.0.0")])
    (question,) = plan.questions
    applied = plan.apply({question.key: "omit"})
    assert applied.replaces == ()
    assert list(applied.message.all_artefacts()) == []
    assert (applied.fates[_urn("1.1.0")].rule, applied.fates[_CS].rule) == (_RULE, _RULE)


def test_an_open_question_stops_apply_and_lists_nothing_when_partial():
    plan = _plan(_codes("1.1.0"), held=[_urn("1.0.0")])
    with pytest.raises(ValueError, match=r"1 question\(s\) open: fmr.held-version@"):
        plan.apply()
    assert plan.apply(partial=True).replaces == ()


def test_an_answer_that_moves_the_artefact_onto_a_held_version_settles_the_question():
    plan = _plan(_codes("1.0", final=False), held=[_urn("1.0.0")])
    version, held = plan.questions
    assert (version.rule, held.rule, held.depends_on) == ("version.non-final", _RULE, (version.key,))
    assert plan.settled({version.key: "final"}) == {held.key}
    assert plan.apply({version.key: "final"}).replaces == ()
    # Discrimination: at a draft the registry lacks, the question stands and its answer is listed.
    assert plan.settled({version.key: "draft"}) == frozenset()
    drafted = plan.apply({version.key: "draft", held.key: "replace"})
    assert drafted.replaces == (_urn("1.0.0-draft"),)


def test_the_rule_is_catalogued_for_an_fmr_target_alone():
    (entry,) = [entry for entry in rules(_FMR) if entry.id == _RULE]
    assert (entry.produces, list(entry.options), entry.source) == (("question",), ["replace", "omit"], "registry")
    assert [entry for entry in rules(Target(version="3.0")) if entry.id == _RULE] == []


def _loading(*sent: sl.MaintainableArtefact) -> Applied:
    """*sent* migrated by a plan that was not given what the registry holds, so the load alone judges it."""
    return _plan(*sent, held=[]).apply()


def test_an_artefact_sent_under_replace_is_expected_accepted_and_its_referrer_with_it():
    added = _codes("1.1.0", "AB")
    applied = _loading(added, _referrer(added))
    held = [_codes("1.0.0", "A")]
    assert _verdicts(applied.expected_for(action="append", held=held)) == {
        "SDMX:CL(1.1.0)": ("refused", "fmr.append-held"),
        "SDMX:CS(1.0.0)": ("refused", None),
    }
    assert _verdicts(applied.expected_for(action="append", held=held, replace=[_urn("1.1.0")])) == {
        "SDMX:CL(1.1.0)": ("accepted", None),
        "SDMX:CS(1.0.0)": ("accepted", None),
    }


def test_only_the_artefacts_named_go_under_replace():
    applied = _loading(_codes("1.1.0"), _codes("1.1.0", id_="CL_OTHER"))
    held = [_urn("1.0.0"), _urn("1.0.0", "CL_OTHER")]
    found = applied.expected_for(action="append", held=held, replace=[_urn("1.1.0")])
    assert _verdicts(found) == {
        "SDMX:CL(1.1.0)": ("accepted", None),
        "SDMX:CL_OTHER(1.1.0)": ("refused", "fmr.append-held"),
    }


def test_a_version_sent_under_replace_is_refused_below_the_latest_held_in_its_major():
    applied = _loading(_codes("1.0.1"))
    found = applied.expected_for(action="append", held=[_urn("1.1.0")], replace=[_urn("1.0.1")])
    assert _verdicts(found) == {"SDMX:CL(1.0.1)": ("refused", "fmr.lower-version")}


def test_a_version_sent_under_replace_is_refused_short_of_its_step_from_a_held_one():
    applied = _loading(_codes("1.0.1", "AB"))
    replace = [_urn("1.0.1")]
    found = applied.expected_for(action="append", held=[_codes("1.0.0", "A")], replace=replace)
    assert _verdicts(found) == {"SDMX:CL(1.0.1)": ("refused", "fmr.version-increment")}
    # Discrimination: the step is read off the held content, and the same codes need none.
    same = applied.expected_for(action="append", held=[_codes("1.0.0", "AB")], replace=replace)
    assert _verdicts(same) == {"SDMX:CL(1.0.1)": ("accepted", None)}


@pytest.mark.parametrize(
    ("action", "granularity", "message"),
    [
        ("replace", "artefact", "action='replace' takes none"),
        ("append", "message", 'it takes granularity="artefact"'),
    ],
)
def test_replace_is_refused_for_a_load_that_sends_under_one_action(action: str, granularity: str, message: str):
    applied = _loading(_codes("1.1.0"))
    with pytest.raises(ValueError, match=message):
        applied.expected_for(
            action="replace" if action == "replace" else "append",
            granularity="message" if granularity == "message" else "artefact",
            replace=[_urn("1.1.0")],
        )


def test_replace_refuses_an_artefact_the_message_does_not_hold():
    applied = _loading(_codes("1.1.0"))
    with pytest.raises(ValueError, match=r"replace= names 1 artefact\(s\) the message does not hold"):
        applied.expected_for(action="append", replace=[_urn("9.9.9")])
