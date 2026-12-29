"""`plan(held=...)` against a registry that holds an earlier migration of the same message."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Plan, Question, Target

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")
_HELD_RULES = ("fmr.lower-version", "fmr.version-increment", "fmr.held-version")


def _codes(version: str, codes: str, *, final: bool | None = None, id: str = "CL") -> sl.Codelist:
    return sl.Codelist(
        id=id,
        maintainer="AG",
        name={"en": "c"},
        version=version,
        legacy_is_final=final,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _plan(*sent: sl.Codelist, held: list[sl.Codelist | str]) -> Plan:
    return sl.migration.plan(sl.StructureMessage(codelists=list(sent)), target=_FMR, held=held)


def _asked(plan: Plan) -> list[tuple[str, str]]:
    """Each question the rules that read the registry ask: its rule, and the version it is about."""
    return [(q.rule, sl.SdmxUrn.parse(q.urn).version) for q in plan.questions if q.rule in _HELD_RULES]


def _question(plan: Plan, rule: str) -> Question:
    (question,) = [q for q in plan.questions if q.rule == rule]
    return question


def _moves(question: Question, option: str) -> dict[str, str]:
    edits = question.option(option).edits
    return {edit.old.version: edit.new.version for edit in edits if isinstance(edit, Move)}


def test_a_version_the_registry_holds_with_the_same_shape_is_not_asked_about_as_lower():
    sent = (_codes("1.0", "A", final=True), _codes("1.1", "AB", final=True))
    plan = _plan(*sent, held=[_codes("1.0.0", "A"), _codes("1.1.0", "AB")])
    assert _asked(plan) == []


def test_a_lower_version_the_registry_holds_with_another_shape_or_by_urn_alone_is_asked_about():
    """Discrimination: only content the registry is known to hold as sent passes."""
    sent = (_codes("1.0", "A", final=True), _codes("1.1", "AB", final=True))
    other = _plan(*sent, held=[_codes("1.0.0", "AX"), _codes("1.1.0", "AB")])
    assert _asked(other) == [("fmr.lower-version", "1.0")]
    named = str(sl.Codelist.urn_for(agency="AG", id="CL", version="1.0.0"))
    by_urn = _plan(*sent, held=[named, _codes("1.1.0", "AB")])
    assert _asked(by_urn) == [("fmr.lower-version", "1.0")]


def test_renumber_lands_on_the_version_an_earlier_load_gave_the_same_content():
    sent = (_codes("1.0", "AB", final=True), _codes("1.1", "A", final=True))
    first = _plan(*sent, held=[])
    assert _moves(_question(first, "fmr.version-increment"), "renumber") == {"1.1": "2.0.0"}
    held = first.apply({_question(first, "fmr.version-increment").key: "renumber"}).message.codelists
    assert [codelist.version for codelist in held] == ["1.0.0", "2.0.0"]
    again = _plan(*sent, held=list(held))
    assert _asked(again) == [("fmr.version-increment", "1.1")]
    question = _question(again, "fmr.version-increment")
    assert _moves(question, "renumber") == {"1.1": "2.0.0"}
    # The registry holds a version of the run, so leaving out the earlier ones settles nothing.
    assert [option.id for option in question.options] == ["renumber", "keep"]
    applied = again.apply({question.key: "renumber"})
    assert [codelist.version for codelist in applied.message.codelists] == ["1.0.0", "2.0.0"]
    assert applied.replaces == ()


def test_renumber_lands_above_a_held_version_of_another_shape():
    """Discrimination: a held version that is not the content sent is another party's, and is not landed on."""
    sent = (_codes("1.0", "AB", final=True), _codes("1.1", "A", final=True))
    plan = _plan(*sent, held=[_codes("1.0.0", "AB"), _codes("2.0.0", "AX")])
    assert _moves(_question(plan, "fmr.version-increment"), "renumber") == {"1.1": "3.0.0"}
    assert ("fmr.held-version", "1.1") in _asked(plan)


def test_renumber_lands_each_version_of_a_run_on_the_one_an_earlier_load_gave_it():
    # 1.1 moved to 2.0.0 and 2.0 to 3.0.0: the registry's 2.0.0 is the message's 1.1, and not its 2.0.
    sent = (_codes("1.0", "AB", final=True), _codes("1.1", "A", final=True), _codes("2.0", "AC", final=True))
    first = _plan(*sent, held=[])
    assert _moves(_question(first, "fmr.version-increment"), "renumber") == {"1.1": "2.0.0", "2.0": "3.0.0"}
    held = first.apply({_question(first, "fmr.version-increment").key: "renumber"}).message.codelists
    again = _plan(*sent, held=list(held))
    assert _asked(again) == [("fmr.version-increment", "1.1")]
    assert _moves(_question(again, "fmr.version-increment"), "renumber") == {"1.1": "2.0.0", "2.0": "3.0.0"}


def test_a_run_the_registry_holds_part_of_lands_on_what_it_holds_and_above_the_rest():
    # An earlier load sent 2.0.0, the message's 1.1; since then another party's 3.0.0, and the message's new 1.2.
    sent = (
        _codes("1.0", "AB", final=True),
        _codes("1.1", "A", final=True),
        _codes("1.2", "AD", final=True),
    )
    held = [_codes("1.0.0", "AB"), _codes("2.0.0", "A"), _codes("3.0.0", "XYZ")]
    plan = _plan(*sent, held=list(held))
    # 1.2 adds D to 1.1, so it takes the minor after the 2.0.0 that 1.1 lands on.
    assert _moves(_question(plan, "fmr.version-increment"), "renumber") == {"1.1": "2.0.0", "1.2": "2.1.0"}
    # The registry does not hold 2.1.0, so it alone is asked about as a new version of a held artefact.
    assert _asked(plan) == [("fmr.version-increment", "1.1"), ("fmr.held-version", "1.2")]


def test_the_registry_is_read_by_the_id_fmr_holds_which_is_upper_cased():
    # FMR holds Cl_x as CL_X. Read by the id as sent, the held 1.1.0 would not be found and nothing asked.
    plan = _plan(_codes("1.0", "A", final=True, id="Cl_x"), held=[_codes("1.1.0", "AB", id="CL_X")])
    assert _asked(plan) == [("fmr.lower-version", "1.0")]
    same = _plan(
        _codes("1.0", "A", final=True, id="Cl_x"),
        _codes("1.1", "AB", final=True, id="Cl_x"),
        held=[_codes("1.0.0", "A", id="CL_X"), _codes("1.1.0", "AB", id="CL_X")],
    )
    assert _asked(same) == []


def test_bump_stays_on_a_version_the_registry_holds_with_the_legacy_content():
    # 1.0 and 1.0.0 clash, and bump moved 1.0 to 1.1.0 in an earlier load.
    sent = (_codes("1.0", "AB", final=True), _codes("1.0.0", "A"))
    first = _plan(*sent, held=[])
    clash = _question(first, "version.semantic-clash")
    assert _moves(clash, "bump") == {"1.0": "1.1.0"}
    again = _plan(*sent, held=[_codes("1.0.0", "A"), _codes("1.1.0", "AB")])
    assert _moves(_question(again, "version.semantic-clash"), "bump") == {"1.0": "1.1.0"}
    # Discrimination: held with other content, the bump moves off it.
    other = _plan(*sent, held=[_codes("1.0.0", "A"), _codes("1.1.0", "AX")])
    assert _moves(_question(other, "version.semantic-clash"), "bump") == {"1.0": "2.0.0"}


def _flow(version: str, structure: str, *, final: bool | None = None) -> sl.Dataflow:
    urn = sl.DataStructure.urn_for(agency="AG", id=structure, version="1.0.0")
    return sl.Dataflow(
        id="DF",
        maintainer="AG",
        name={"en": "f"},
        version=version,
        legacy_is_final=final,
        structure=sl.Ref.unresolved(urn),
    )


def test_a_reference_is_compared_by_the_id_fmr_holds_which_is_upper_cased():
    # The flow names Dsd_x, and FMR serves the reference as DSD_X.
    sent = sl.StructureMessage(dataflows=[_flow("1.0", "Dsd_x", final=True), _flow("1.1", "Dsd_x", final=True)])
    held: list[sl.Dataflow | str] = [_flow("1.0.0", "DSD_X"), _flow("1.1.0", "DSD_X")]
    plan = sl.migration.plan(sent, target=_FMR, held=held)
    assert _asked(plan) == []
    # Discrimination: a held flow on another structure is not the message's own.
    other: list[sl.Dataflow | str] = [_flow("1.0.0", "DSD_Y"), _flow("1.1.0", "DSD_X")]
    assert _asked(sl.migration.plan(sent, target=_FMR, held=other)) == [("fmr.lower-version", "1.0")]
