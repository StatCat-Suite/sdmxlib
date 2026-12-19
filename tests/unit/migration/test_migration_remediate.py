"""`Plan.remediate`: the plan's changes SDMX 2.1 can make now, each keeping every artefact's identity."""

import functools

import attrs
import pytest
from hypothesis import assume, given
from hypothesis import strategies as st
from lxml import etree

import sdmxlib as sl
from sdmxlib.migration import Plan, Remediation, Target
from tests.support.narrow import present
from tests.support.roundtrip import structure_schema
from tests.support.xsd import assert_valid_sdmx_ml

pytestmark = pytest.mark.unit

_TARGET = Target(version="3.0")
_FMR = Target.fmr("12.5.0")


def _codelist(id_: str, version: str, flag: bool | None, *, maintainer: str = "A") -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer=maintainer,
        name={"en": id_},
        version=version,
        legacy_is_final=flag,
        codes=[sl.Code(id="X", name={"en": "x"})],
    )


def _scheme_over(*codelists: sl.Codelist, flag: bool | None = True) -> sl.ConceptScheme:
    """A concept scheme at ``1.0`` whose concepts take *codelists* as their representations."""
    return sl.ConceptScheme(
        id="CS",
        maintainer="A",
        name={"en": "cs"},
        version="1.0",
        legacy_is_final=flag,
        concepts=[
            sl.Concept(id=f"C{n}", name={"en": "c"}, core_representation=sl.Ref[sl.Codelist].unresolved(c.urn))
            for n, c in enumerate(codelists)
        ],
    )


def _key(plan: Plan, rule: str) -> str:
    (key,) = [q.key for q in plan.questions if q.rule == rule]
    return key


def _urns(msg: sl.StructureMessage) -> list[str]:
    return [str(sl.artefact_urn(a)) for a in msg.all_artefacts()]


def _keys(plan: Plan) -> set[str]:
    return {
        *(f"{c.rule}@{c.urn}" for c in plan.changes),
        *(q.key for q in plan.questions),
        *(f"{b.rule}@{b.urn}" for b in plan.blocked),
    }


def _loaded(source: sl.StructureMessage, remediation: Remediation) -> sl.StructureMessage:
    """*source* with the change set loaded: each artefact in it replacing the one with its URN, or added."""
    replaced = {str(sl.artefact_urn(a)): a for a in remediation.message.all_artefacts()}
    kept = [a for a in source.all_artefacts() if str(sl.artefact_urn(a)) not in replaced]
    return sl.StructureMessage.containing(*kept, *replaced.values())


@functools.cache
def _schema() -> etree.XMLSchema:
    return structure_schema("2.1")


# ── What is made ──────────────────────────────────────────────────────────


def test_a_non_final_artefact_answered_final_is_final_at_its_2_1_version():
    cl = _codelist("CL", "1.0", None)
    plan = sl.migration.plan(sl.StructureMessage(codelists=[cl]), target=_TARGET)
    key = _key(plan, "version.non-final")
    remediation = plan.remediate({key: "final"})
    (made,) = remediation.message.codelists
    assert (str(made.urn), made.legacy_is_final) == (str(cl.urn), True)
    assert attrs.evolve(made, legacy_is_final=None) == cl
    (change,) = remediation.changes
    assert (change.rule, change.urn, change.path, change.before, change.after) == (
        "version.non-final",
        str(cl.urn),
        "legacy_is_final",
        None,
        "True",
    )
    assert (remediation.deferred, remediation.settled) == ((), (key,))
    written = sl.to_xml(remediation.message, version="2.1")
    assert_valid_sdmx_ml(written, _schema())
    assert b'isFinal="true"' in written


def test_a_draft_answer_and_a_final_artefacts_semantic_move_wait_for_the_3_x_migration():
    final = _codelist("FINAL", "1.0", True)
    draft = _codelist("DRAFT", "1.0", None)
    plan = sl.migration.plan(sl.StructureMessage(codelists=[final, draft]), target=_TARGET)
    remediation = plan.remediate({_key(plan, "version.non-final"): "draft"})
    assert _urns(remediation.message) == []
    assert remediation.changes == ()
    assert set(remediation.deferred) == {
        f"version.semantic@{final.urn}",
        f"version.is-final-dropped@{final.urn}",
        f"version.non-final@{draft.urn}",
    }
    assert remediation.settled == ()


def test_an_omitted_artefact_waits_for_the_3_x_migration():
    cl = _codelist("CL", "1.0", None)
    plan = sl.migration.plan(sl.StructureMessage(codelists=[cl]), target=_TARGET)
    key = _key(plan, "version.non-final")
    assert plan.remediate({key: "omit"}).deferred == (key,)


def test_open_questions_make_nothing_and_are_refused_unless_partial():
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CL", "1.0", None)]), target=_TARGET)
    with pytest.raises(ValueError, match="open"):
        plan.remediate()
    remediation = plan.remediate(partial=True)
    assert (_urns(remediation.message), remediation.deferred, remediation.settled) == ([], (), ())


def test_a_stabilise_answer_that_moves_only_a_non_final_x_y_to_x_y_0_is_made():
    cl = _codelist("CL", "1.0", None)
    msg = sl.StructureMessage(codelists=[cl], concept_schemes=[_scheme_over(cl)])
    plan = sl.migration.plan(msg, target=_FMR)
    stability = _key(plan, "fmr.unstable-reference")
    remediation = plan.remediate({stability: "stabilise", _key(plan, "version.non-final"): "final"})
    assert _urns(remediation.message) == [str(cl.urn)]
    assert {c.rule for c in remediation.changes} == {"version.non-final"}
    assert stability in remediation.settled


def test_a_stabilise_answer_that_also_renames_waits_whole():
    """It finalises CL1 at ``1.0`` and moves CL2 from ``0.2`` to ``1.0.0``, a new URN, so neither is made."""
    non_final, major_zero = _codelist("CL1", "1.0", None), _codelist("CL2", "0.2", True)
    msg = sl.StructureMessage(codelists=[non_final, major_zero], concept_schemes=[_scheme_over(non_final, major_zero)])
    plan = sl.migration.plan(msg, target=_FMR)
    stability = _key(plan, "fmr.unstable-reference")
    moves = {
        (str(e.old), e.new.version)
        for e in plan.questions[-1].option("stabilise").edits
        if isinstance(e, sl.migration.Move)
    }
    assert moves == {(str(non_final.urn), "1.0.0"), (str(major_zero.urn), "1.0.0")}
    remediation = plan.remediate({stability: "stabilise", _key(plan, "version.non-final"): "draft"})
    assert _urns(remediation.message) == []
    assert stability in remediation.deferred


def test_an_artefact_another_answer_omits_is_not_made_final():
    """``stabilise`` moves CL1 and CL2, and another answer leaves CL1 out, so the answer waits whole."""
    omitted, kept = _codelist("CL1", "1.0", None), _codelist("CL2", "1.0", None)
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[omitted, kept], concept_schemes=[_scheme_over(omitted, kept)]), target=_FMR
    )
    by_urn = {q.urn: q.key for q in plan.questions if q.rule == "version.non-final"}
    answers = {
        _key(plan, "fmr.unstable-reference"): "stabilise",
        by_urn[str(omitted.urn)]: "omit",
        by_urn[str(kept.urn)]: "draft",
    }
    assert str(sl.Codelist.urn_for(agency="A", id="CL1", version="1.0.0")) not in _urns(plan.apply(answers).message)
    remediation = plan.remediate(answers)
    assert _urns(remediation.message) == []
    assert _key(plan, "fmr.unstable-reference") in remediation.deferred


# ── Agencies ──────────────────────────────────────────────────────────────


def _agencies(maintainer: str, *ids: str) -> sl.AgencyScheme:
    return sl.AgencyScheme(
        id="AGENCIES",
        maintainer=maintainer,
        name={"en": "agencies"},
        agencies=[sl.Agency(id=i, name={"en": i}) for i in ids],
    )


def test_a_held_agency_scheme_is_extended_at_its_urn():
    held = _agencies("CA1", "OTHER")
    msg = sl.StructureMessage(codelists=[_codelist("CL", "1.0", True, maintainer="CA1.QOL")], agency_schemes=[held])
    plan = sl.migration.plan(msg, target=_TARGET, agency_names={"CA1.QOL": {"en": "Quality of Life"}})
    remediation = plan.remediate()
    (scheme,) = remediation.message.agency_schemes
    assert (str(scheme.urn), scheme.agencies.ids()) == (str(held.urn), ["OTHER", "QOL"])
    (change,) = remediation.changes
    assert (change.rule, change.path, change.before, change.after) == (
        "agency.scheme",
        "agencies",
        "OTHER",
        "OTHER, QOL",
    )
    assert f"agency.scheme@{held.urn}" in remediation.settled
    assert_valid_sdmx_ml(sl.to_xml(remediation.message, version="2.1"), _schema())


def test_a_sub_agency_scheme_the_source_lacks_is_added():
    names = {"CA1.QOL": {"en": "Quality of Life"}, "CA1:AGENCIES": {"en": "CA1 agencies"}}
    msg = sl.StructureMessage(codelists=[_codelist("CL", "1.0", True, maintainer="CA1.QOL")])
    remediation = sl.migration.plan(msg, target=_TARGET, agency_names=names).remediate()
    (scheme,) = remediation.message.agency_schemes
    assert (scheme.agency_id, scheme.agencies.ids()) == ("CA1", ["QOL"])
    assert str(scheme.urn) not in _urns(msg)


def test_a_new_root_agency_scheme_waits_for_the_3_x_migration():
    """A registry serves its own ``SDMX:AGENCIES``; one loaded from the change set would replace it."""
    msg = sl.StructureMessage(codelists=[_codelist("CL", "1.0", True, maintainer="XYZ")])
    names = {"XYZ": {"en": "X"}, "SDMX:AGENCIES": {"en": "agencies"}}
    plan = sl.migration.plan(msg, target=_FMR, agency_names=names)
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    remediation = plan.remediate()
    assert _urns(remediation.message) == []
    assert f"agency.scheme@{change.urn}" in remediation.deferred


# ── The invariants, over generated messages and answers ───────────────────

#: Versions a legacy source holds, and their X.Y.0 so the plan meets clashes.
_VERSIONS = ("0.2", "1.0", "1.0.0", "1.1", "2.0")


@st.composite
def _planned(draw: st.DrawFn) -> tuple[sl.StructureMessage, Plan, dict[str, str]]:
    """Codelists at some of `_VERSIONS`, a concept scheme over them, a target, and an answer to every question."""
    versions = draw(st.lists(st.sampled_from(_VERSIONS), min_size=1, max_size=4, unique=True))
    flags = draw(st.lists(st.sampled_from([True, False, None]), min_size=len(versions), max_size=len(versions)))
    codelists = [_codelist("CL", v, f) for v, f in zip(versions, flags, strict=True)]
    named = draw(st.lists(st.sampled_from(codelists), min_size=1, max_size=3, unique_by=lambda c: c.version))
    msg = sl.StructureMessage(
        codelists=codelists, concept_schemes=[_scheme_over(*named, flag=draw(st.sampled_from([True, None])))]
    )
    target = draw(st.sampled_from([_TARGET, _FMR]))
    plan = sl.migration.plan(msg, target=target)
    answers = {q.key: draw(st.sampled_from([o.id for o in q.options])) for q in plan.questions}
    return msg, plan, answers


def _applied(plan: Plan, answers: dict[str, str]) -> sl.StructureMessage | None:
    try:
        return plan.apply(answers).message
    except ValueError, sl.ValidationError:
        return None


def _differences(left: sl.StructureMessage, right: sl.StructureMessage) -> dict[str, object]:
    """Each URN one message holds and the other lacks, and `sl.diff` of each artefact both hold."""
    lefts = {str(sl.artefact_urn(a)): a for a in left.all_artefacts()}
    rights = {str(sl.artefact_urn(a)): a for a in right.all_artefacts()}
    found: dict[str, object] = dict.fromkeys(lefts.keys() ^ rights.keys(), "one side only")
    for urn in lefts.keys() & rights.keys():
        if paths := sl.diff(lefts[urn], rights[urn]):
            found[urn] = paths
    return found


@given(_planned())
def test_every_artefact_of_the_change_set_has_a_urn_the_source_holds(
    planned: tuple[sl.StructureMessage, Plan, dict[str, str]],
):
    msg, plan, answers = planned
    assume(_applied(plan, answers) is not None)
    remediation = plan.remediate(answers)
    assert set(_urns(remediation.message)) <= set(_urns(msg))


@given(_planned())
def test_planning_again_gives_the_same_plan_less_what_the_change_set_settled(
    planned: tuple[sl.StructureMessage, Plan, dict[str, str]],
):
    """It adds only the no-input changes of each artefact made final, and questions the same answers settle.

    A plan for FMR judges stability as its policy stands, so a non-final
    referrer counts as a draft there. Made final in the source, it is asked
    about again, and the answers that kept what it references stable settle
    that question.
    """
    msg, plan, answers = planned
    assume(_applied(plan, answers) is not None)
    remediation = plan.remediate(answers)
    again = sl.migration.plan(_loaded(msg, remediation), target=plan.target)
    remaining = {key: option for key, option in answers.items() if key not in remediation.settled}
    finalised = {c.urn for c in remediation.changes if c.path == "legacy_is_final"}
    no_input = {f"{rule}@{urn}" for urn in finalised for rule in ("version.semantic", "version.is-final-dropped")}
    assert _keys(again) - _keys(plan) <= no_input | again.settled(remaining)
    assert set(remediation.settled) == _keys(plan) - _keys(again)
    skipped = plan.settled(answers)
    made = {
        q.key
        for q in plan.questions
        if q.option(answers[q.key]).edits and q.key not in remediation.deferred and q.key not in skipped
    }
    assert made <= set(remediation.settled)


def _carried(plan: Plan, again: Plan, answers: dict[str, str], settled: tuple[str, ...]) -> dict[str, str]:
    """*answers* for *again*: less the *settled*, and less an option *again* lacks, whose edits must all be moot.

    A plan judges an option's versions as its policy stands. Made final in
    the source, ``1.0`` takes ``1.0.0`` in *again*, so ``stabilise`` can no
    longer move ``0.2`` there. With both kept the original answers collide
    and do not apply; they apply only when another answer omits ``0.2``,
    which makes that move moot.
    """
    omitted = {
        str(edit.urn)
        for question in plan.questions
        for edit in question.option(answers[question.key]).edits
        if isinstance(edit, sl.migration.Omit)
    }
    offered = {question.key: {option.id for option in question.options} for question in again.questions}
    carried: dict[str, str] = {}
    for key, option in answers.items():
        if key in settled:
            continue
        if option in offered[key]:
            carried[key] = option
            continue
        (question,) = [q for q in plan.questions if q.key == key]
        edits = question.option(option).edits
        assert all(isinstance(edit, sl.migration.Move) and str(edit.old) in omitted for edit in edits), key
    return carried


@given(_planned())
def test_migrating_the_remediated_source_gives_the_same_3_x_message(
    planned: tuple[sl.StructureMessage, Plan, dict[str, str]],
):
    msg, plan, answers = planned
    original = _applied(plan, answers)
    assume(original is not None)
    remediation = plan.remediate(answers)
    again = sl.migration.plan(_loaded(msg, remediation), target=plan.target)
    remaining = _carried(plan, again, answers, remediation.settled)
    assert _differences(present(original), again.apply(remaining).message) == {}


def test_the_comparison_sees_a_change_set_that_finalises_what_was_answered_draft():
    """The sabotage the property above must catch: ``1.0`` made final when the answer kept it a draft."""
    cl = _codelist("CL", "1.0", None)
    msg = sl.StructureMessage(codelists=[cl])
    plan = sl.migration.plan(msg, target=_TARGET)
    original = plan.apply({_key(plan, "version.non-final"): "draft"}).message
    wrong = sl.StructureMessage(codelists=[attrs.evolve(cl, legacy_is_final=True)])
    again = sl.migration.plan(wrong, target=_TARGET)
    assert _differences(original, again.apply().message) == {
        str(sl.Codelist.urn_for(agency="A", id="CL", version="1.0.0-draft")): "one side only",
        str(sl.Codelist.urn_for(agency="A", id="CL", version="1.0.0")): "one side only",
    }
