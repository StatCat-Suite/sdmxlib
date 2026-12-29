"""`sl.migration`'s version rules: plan, decide, apply a 2.1 → 3.x move."""

import collections

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Omit, Plan, Question, Target, _fmr_refusals
from sdmxlib.model._references import collect_refs
from tests.support import repo
from tests.support.roundtrip import structure_schema
from tests.support.xsd import assert_valid_sdmx_ml

pytestmark = pytest.mark.unit

_FIXTURES = repo.ROOT / "tests" / "fixtures" / "sdmx_ml21"
_TARGET = Target(version="3.0")

#: Drafts for what is not final, and every loss accepted: the recommended answers.
_POLICY = {"version.non-final": "draft", "format.loss": "accept"}


def _read(name: str) -> sl.StructureMessage:
    msg = sl.read(_FIXTURES / name)
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _rules(plan: Plan) -> collections.Counter[str]:
    return collections.Counter(f.rule for f in (*plan.changes, *plan.questions, *plan.blocked))


def _refs(msg: sl.StructureMessage) -> list[sl.Ref[object]]:
    return [ref for artefact in msg.all_artefacts() for _, ref in collect_refs(artefact, artefact.id)]


def _codelist(version: str, *, legacy_is_final: bool | None = None, agency: str = "A") -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer=agency,
        name={"en": "cl"},
        version=version,
        legacy_is_final=legacy_is_final,
        codes=[sl.Code(id="X", name={"en": "x"})],
    )


# ── The plan ───────────────────────────────────────────────────────────────


def test_the_plan_of_a_2_1_message():
    """`complete.xml`: 2 final artefacts, 8 that are not, a StructureSet 3.x lacks, and a constraint's reference period.

    The StructureSet is non-final too, and asks no version question: it is left out.
    """
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    assert _rules(plan) == {
        "version.semantic": 2,
        "version.is-final-dropped": 2,
        "version.non-final": 8,
        "format.dropped": 1,
        "format.loss": 1,
    }
    assert {q.recommended for q in plan.questions} == {"draft", "accept"}
    assert plan.open == plan.questions


def test_planning_changes_nothing():
    msg = _read("complete.xml")
    before = [str(sl.artefact_urn(a)) for a in msg.all_artefacts()]
    sl.migration.plan(msg, target=_TARGET).apply({}, partial=True)
    assert [str(sl.artefact_urn(a)) for a in msg.all_artefacts()] == before


def test_question_keys_are_stable_across_plans():
    msg = _read("complete.xml")
    keys = [q.key for q in sl.migration.plan(msg, target=_TARGET).questions]
    assert keys == [q.key for q in sl.migration.plan(_read("complete.xml"), target=_TARGET).questions]
    assert keys[0].startswith("version.non-final@urn:sdmx:")


# ── Applying it ────────────────────────────────────────────────────────────


def test_applied_with_drafts_the_result_is_3_0_and_its_references_follow():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET, policy=_POLICY)
    assert plan.open == ()
    migrated = plan.apply().message

    versions = collections.Counter(a.version for a in migrated.all_artefacts())
    assert versions == {"1.0.0": 2, "1.0.0-draft": 8, "1.0": 2}
    assert {getattr(a, "legacy_is_final", None) for a in migrated.all_artefacts()} == {None}
    held = {str(sl.artefact_urn(a)) for a in migrated.all_artefacts()}
    assert [str(r.urn) for r in _refs(migrated) if r.urn.version == "1.0" and str(r.urn.owner()) not in held] == []
    sl.validate_references(migrated)
    assert_valid_sdmx_ml(sl.to_xml(migrated, version="3.0"), structure_schema("3.0"))


def test_an_answer_overrides_the_policy_for_its_question():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET, policy=_POLICY)
    first = plan.questions[0]
    migrated = plan.apply({first.key: "final"}).message
    by_urn = {str(sl.artefact_urn(a)).rsplit("(", 1)[0]: a.version for a in migrated.all_artefacts()}
    assert by_urn[first.urn.rsplit("(", 1)[0]] == "1.0.0"
    assert collections.Counter(by_urn.values())["1.0.0-draft"] == 7


def test_omit_leaves_the_artefact_out():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET, policy=_POLICY)
    dropped = next(q for q in plan.questions if "Codelist=" in q.urn)
    migrated = plan.apply({dropped.key: "omit"}).message
    assert len(list(migrated.all_artefacts())) == 11
    assert dropped.urn.rsplit("(", 1)[0] not in {
        str(sl.artefact_urn(a)).rsplit("(", 1)[0] for a in migrated.all_artefacts()
    }


def test_partial_leaves_open_questions_at_their_2_1_version():
    migrated = sl.migration.plan(_read("complete.xml"), target=_TARGET).apply(partial=True).message
    assert collections.Counter(a.version for a in migrated.all_artefacts()) == {"1.0.0": 2, "1.0": 10}


# ── Refusals ───────────────────────────────────────────────────────────────


def test_an_open_question_is_refused_unless_partial():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    with pytest.raises(
        ValueError, match=r"^9 question\(s\) open: .* and 6 more; answer them, or apply with partial=True$"
    ):
        plan.apply()


def test_an_answer_to_no_question_is_refused():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    with pytest.raises(ValueError, match="answers to questions the plan has not got"):
        plan.apply({"version.non-final@urn:nothing": "draft"}, partial=True)


def test_an_option_the_question_lacks_is_refused():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    with pytest.raises(ValueError, match=r"no option 'maybe'; it takes \['draft', 'final', 'omit'\]"):
        plan.apply({plan.questions[0].key: "maybe"}, partial=True)


@pytest.mark.parametrize(
    ("match", "rule", "option"),
    [
        pytest.param(
            "policy for 'version.nonfinal', which no rule asks; the rules that ask are",
            "version.nonfinal",
            "draft",
            id="rule_no_rule_asks",
        ),
        pytest.param(
            "policy for 'version.non-final': no option 'leave'",
            "version.non-final",
            "leave",
            id="option_the_rule_lacks",
        ),
    ],
)
def test_a_policy_no_rule_can_use_is_refused(match: str, rule: str, option: str):
    with pytest.raises(ValueError, match=match):
        sl.migration.plan(_read("complete.xml"), target=_TARGET, policy={rule: option})


def test_one_policy_serves_a_message_that_asks_only_some_of_its_rules():
    """`complete.xml` asks no `version.external` question; a registry-wide policy still applies."""
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET, policy={**_POLICY, "version.external": "final"})
    assert plan.open == ()


def test_every_question_a_rule_asks_is_declared_with_its_options():
    """The declared options are the ones the questions carry, so the policy check reads the truth."""
    from sdmxlib.migration._plan import QUESTIONS

    plan = sl.migration.plan(_every_rule(), target=_TARGET)
    asked = {q.rule: tuple(o.id for o in q.options) for q in plan.questions}
    assert asked == {rule: QUESTIONS[rule] for rule in asked}
    unasked = {
        "format.loss",
        "fmr.actual-constraint",
        "fmr.version-increment",
        "fmr.lower-version",
        "fmr.held-version",
        "fmr.id-case",
        "fmr.constraint-content",
        "fmr.constraint-code",
        "fmr.external-without-url",
        "fmr.end-time",
        "fmr.unstable-reference",
        "fmr.legacy-reference",
        "hierarchy.association",
        "structure.measure-dimension",
        *_fmr_refusals.QUESTIONS,
    }
    assert set(QUESTIONS) - set(asked) == unasked


def test_a_2_1_target_is_refused():
    with pytest.raises(ValueError, match=r"a migration targets one of \['3.0', '3.1', 'json'\], not '2.1'"):
        Target(version="2.1")


# ── External references ────────────────────────────────────────────────────


def test_an_artefact_referenced_and_not_held_is_asked_about_with_no_recommendation():
    plan = sl.migration.plan(_read("with_metadata_structure.xml"), target=_TARGET)
    (external,) = [q for q in plan.questions if q.rule == "version.external"]
    assert external.recommended is None
    assert [o.id for o in external.options] == ["final", "draft", "leave"]


@pytest.mark.parametrize(("choice", "version"), [("final", "1.0.0"), ("draft", "1.0.0-draft"), ("leave", "1.0")])
def test_the_external_answer_decides_what_references_name(choice: str, version: str):
    plan = sl.migration.plan(_read("with_metadata_structure.xml"), target=_TARGET, policy=_POLICY)
    (external,) = [q for q in plan.questions if q.rule == "version.external"]
    migrated = plan.apply({external.key: choice}).message
    named = {
        r.urn.owner().version
        for r in _refs(migrated)
        if str(r.urn.owner()).rsplit("(", 1)[0] == external.urn.rsplit("(", 1)[0]
    }
    assert named == {version}


# ── Each rule ──────────────────────────────────────────────────────────────


def _every_rule() -> sl.StructureMessage:
    """One artefact or reference for each version rule."""
    flow = sl.Dataflow(
        id="DF",
        maintainer="A",
        name={"en": "df"},
        version="1.0",
        legacy_is_final=True,
        structure=sl.Ref[sl.DataStructure].unresolved(sl.DataStructure.urn_for(agency="EXT", id="DSD", version="2.1")),
    )
    return sl.StructureMessage(
        codelists=[
            _codelist("1.0", legacy_is_final=True, agency="FINAL"),
            _codelist("1.0", agency="DRAFT"),
            _codelist("1.0.0", legacy_is_final=False, agency="SEMVER"),
            _codelist("1.03", agency="OLD"),
            _codelist("1.0", legacy_is_final=True, agency="CLASH"),
            _codelist("1.0.0", agency="CLASH"),
            _codelist("1", legacy_is_final=True, agency="TWICE"),
            _codelist("1.0", legacy_is_final=True, agency="TWICE"),
        ],
        dataflows=[flow],
        organisation_unit_schemes=[
            sl.OrganisationUnitScheme(id="OU", maintainer="A", name={"en": "ou"}, version="2.0")
        ],
    )


def test_every_version_rule_fires():
    """Exact, so a rule added without a case here, or one that stops firing, fails."""
    assert _rules(sl.migration.plan(_every_rule(), target=_TARGET)) == {
        "version.semantic": 2,
        "version.semantic-clash": 3,
        "version.is-final-dropped": 4,
        "version.non-final": 1,
        "version.semantic-non-final": 1,
        "version.2.1-only": 1,
        "version.unit-scheme": 1,
        "version.external": 1,
    }


def test_a_semantic_version_2_1_calls_non_final_becomes_a_draft():
    plan = sl.migration.plan(_every_rule(), target=_TARGET)
    (question,) = [q for q in plan.questions if q.rule == "version.semantic-non-final"]
    assert question.recommended == "draft"
    assert "3.x reads 1.0.0 as final" in question.question


def test_blocked_items_say_what_would_let_them_move():
    blocked = {b.rule: b.reason for b in sl.migration.plan(_every_rule(), target=_TARGET).blocked}
    assert "strip_leading_zeros" in blocked["version.2.1-only"]
    assert "move its units to a scheme at 1.0" in blocked["version.unit-scheme"]


def test_question_is_a_value():
    """Frozen and comparable, so a caller can diff two plans' questions."""
    one = sl.migration.plan(_read("complete.xml"), target=_TARGET).questions
    two = sl.migration.plan(_read("complete.xml"), target=_TARGET).questions
    assert one == two
    assert attrs.evolve(one[0], answer="draft") != one[0]
    assert isinstance(one[0], Question)


# ── Annotation references ──────────────────────────────────────────────────


def _linked_to(msg: sl.StructureMessage, title: str) -> sl.StructureMessage:
    """Each DSD carries .Stat's link to an MSD: a `METADATA` annotation titled with its URN."""
    note = sl.Annotation(type="METADATA", title=title)
    return attrs.evolve(msg, data_structures=[attrs.evolve(d, annotations=[note]) for d in msg.data_structures])


_MSD = sl.MetadataStructure.urn_for(agency="TEST", id="MSD_GONE", version="1.2")


def test_an_artefact_only_an_annotation_names_is_asked_about():
    msg = _linked_to(_read("complete.xml"), str(_MSD))
    plain = sl.migration.plan(msg, target=_TARGET)
    named = sl.migration.plan(msg, target=_TARGET, annotation_refs={"METADATA"})
    assert "version.external" not in _rules(plain)
    (question,) = [q for q in named.questions if q.rule == "version.external"]
    assert question.urn == str(_MSD)


def test_the_annotation_follows_the_answer():
    msg = _linked_to(_read("complete.xml"), str(_MSD))
    plan = sl.migration.plan(msg, target=_TARGET, policy=_POLICY, annotation_refs={"METADATA"})
    migrated = plan.apply({f"version.external@{_MSD}": "final"}).message
    titles = {a.title for d in migrated.data_structures for a in d.annotations}
    assert titles == {str(attrs.evolve(_MSD, version="1.2.0"))}


# ── A legacy and a semantic version of one artefact ───────────────────────


def _named(version: str, langs: tuple[str, ...], *, legacy_is_final: bool | None = True) -> sl.Codelist:
    """CL at *version*, its code named in each of *langs*."""
    return sl.Codelist(
        id="CL",
        maintainer="A",
        name={"en": "cl"},
        version=version,
        legacy_is_final=legacy_is_final,
        codes=[sl.Code(id="X", name={lang: f"x {lang}" for lang in langs})],
    )


def _pair(
    *extra: sl.Codelist, legacy: tuple[str, ...] = ("en",), semantic: tuple[str, ...] = ("en",)
) -> sl.StructureMessage:
    """CL at 1.0 and at 1.0.0, and a final concept scheme whose concept takes CL(1.0)."""
    held = _named("1.0", legacy)
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="A",
        name={"en": "cs"},
        version="1.0",
        legacy_is_final=True,
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(held))],
    )
    return sl.StructureMessage(codelists=[held, _named("1.0.0", semantic), *extra], concept_schemes=[scheme])


def _clash(plan: Plan) -> Question:
    (question,) = [q for q in plan.questions if q.rule == "version.semantic-clash"]
    return question


def _taken(msg: sl.StructureMessage) -> tuple[list[str], str]:
    """The codelist versions *msg* holds, and the URN its concept's representation names."""
    (scheme,) = msg.concept_schemes
    representation = scheme.concepts[0].core_representation
    assert isinstance(representation, sl.Ref)
    return sorted(c.version for c in msg.codelists), str(representation.urn)


def _cl(version: str) -> str:
    return str(sl.Codelist.urn_for(agency="A", id="CL", version=version))


def test_a_held_semantic_version_turns_the_move_into_a_question_with_no_recommendation():
    plan = sl.migration.plan(_pair(), target=_TARGET)
    question = _clash(plan)
    assert question.urn == _cl("1.0")
    assert question.recommended is None
    assert question.answer is None
    assert question.differences == {}
    assert "the two are equal" in question.question
    assert [o.id for o in question.options] == ["keep-legacy", "bump", "keep-semantic", "omit"]
    assert [c.urn for c in plan.changes if c.rule == "version.semantic"] == [
        str(sl.ConceptScheme.urn_for(agency="A", id="CS", version="1.0"))
    ]
    with pytest.raises(ValueError, match=r"1 question\(s\) open: version.semantic-clash@"):
        plan.apply()


def test_the_question_carries_what_the_two_versions_disagree_on():
    question = _clash(sl.migration.plan(_pair(semantic=("en", "fr")), target=_TARGET))
    assert question.differences == {"Codelist.codes[X].name (languages)": "['en'] → ['en', 'fr']"}
    assert "they differ in 1 place(s)" in question.question


@pytest.mark.parametrize(
    ("answer", "versions", "named"),
    [
        ("keep-legacy", ["1.0", "1.0.0"], "1.0"),
        ("bump", ["1.0.0", "1.1.0"], "1.1.0"),
        ("keep-semantic", ["1.0.0"], "1.0.0"),
        ("omit", ["1.0.0"], "1.0"),
    ],
)
def test_each_answer_applies_and_the_reference_follows(answer: str, versions: list[str], named: str):
    plan = sl.migration.plan(_pair(), target=_TARGET)
    applied = plan.apply({_clash(plan).key: answer})
    assert _taken(applied.message) == (versions, _cl(named))


def test_keep_semantic_leaves_the_legacy_version_out_and_its_references_resolve():
    plan = sl.migration.plan(_pair(), target=_TARGET)
    applied = plan.apply({_clash(plan).key: "keep-semantic"})
    fate = applied.fates[_cl("1.0")]
    assert (fate.kind, fate.new_urn, fate.rule) == ("omitted", None, "version.semantic-clash")
    (scheme,) = applied.message.concept_schemes
    representation = scheme.concepts[0].core_representation
    assert isinstance(representation, sl.Ref)
    assert representation() is applied.message.codelists[0]


def test_bump_skips_a_minor_version_held_or_moved_to():
    """1.1 is held and moves to 1.1.0, so the bump takes 1.2.0."""
    plan = sl.migration.plan(_pair(_named("1.1", ("en",))), target=_TARGET)
    (bump,) = [o for o in _clash(plan).options if o.id == "bump"]
    assert bump.edits == (Move(old=sl.SdmxUrn.parse(_cl("1.0")), new=sl.SdmxUrn.parse(_cl("1.2.0"))),)
    applied = plan.apply({_clash(plan).key: "bump"})
    assert _taken(applied.message) == (["1.0.0", "1.1.0", "1.2.0"], _cl("1.2.0"))


def test_a_policy_answers_every_clash():
    plan = sl.migration.plan(_pair(), target=_TARGET, policy={"version.semantic-clash": "keep-semantic"})
    assert plan.open == ()
    assert _taken(plan.apply().message) == (["1.0.0"], _cl("1.0.0"))


def test_a_non_final_version_with_a_held_semantic_one_is_a_clash_and_bumps_to_a_draft():
    msg = _pair()
    msg = attrs.evolve(msg, codelists=[_named("1.0", ("en",), legacy_is_final=None), *msg.codelists[1:]])
    plan = sl.migration.plan(msg, target=_TARGET)
    assert not [q for q in plan.questions if q.rule == "version.non-final"]
    applied = plan.apply({_clash(plan).key: "bump"})
    assert _taken(applied.message) == (["1.0.0", "1.1.0-draft"], _cl("1.1.0-draft"))


def test_keep_semantic_follows_the_semantic_version_to_its_draft():
    """A held 1.0.0 2.1 marks not final is asked about too; references follow it to 1.0.0-draft."""
    msg = _pair()
    msg = attrs.evolve(msg, codelists=[msg.codelists[0], _named("1.0.0", ("en",), legacy_is_final=False)])
    plan = sl.migration.plan(msg, target=_TARGET)
    clash = _clash(plan)
    assert clash.depends_on == (f"version.semantic-non-final@{_cl('1.0.0')}",)
    applied = plan.apply({clash.key: "keep-semantic", clash.depends_on[0]: "draft"})
    assert _taken(applied.message) == (["1.0.0-draft"], _cl("1.0.0-draft"))


def test_two_legacy_versions_that_become_one_are_blocked():
    msg = sl.StructureMessage(codelists=[_named("1", ("en",)), _named("1.0", ("en",))])
    plan = sl.migration.plan(msg, target=_TARGET)
    assert sorted(b.urn for b in plan.blocked) == [_cl("1"), _cl("1.0")]
    assert {b.reason for b in plan.blocked} == {
        "versions 1 and 1.0 would all become 1.0.0; give all but one of them another version with sl.rewrite first"
    }


def test_an_omit_in_favour_of_another_artefact_is_refused():
    with pytest.raises(ValueError, match=r"it must be .*CL\(1.0\) at another version"):
        Omit(urn=sl.SdmxUrn.parse(_cl("1.0")), by=sl.SdmxUrn.parse(_cl("1.0.0").replace("A:CL", "A:OTHER")))
