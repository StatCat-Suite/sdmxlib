"""`fmr.constraint-code`: a constraint value its codelist lacks, and what `strip` takes out."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Question, Target

pytestmark = pytest.mark.unit

_TARGET = Target.fmr("12.5.0")
_RULE = "fmr.constraint-code"


def _message(
    regions: list[sl.CubeRegion] | None = None,
    key_sets: list[sl.DataKeySet] | None = None,
    *,
    with_codelist: bool = True,
) -> sl.StructureMessage:
    """A constraint on a flow whose DSD enumerates D1 and D2 by a codelist holding X and Y."""
    codes = sl.Codelist(
        id="CL", maintainer="AG", version="1.0.0", name={"en": "c"}, codes=[sl.Code(id=c, name={"en": c}) for c in "XY"]
    )
    concepts = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id=c, name={"en": c}) for c in ("D1", "D2", "OBS")],
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name={"en": "dsd"},
        dimensions=[
            sl.Dimension(id=d, concept=concepts.ref_to(d), local_representation=sl.Ref.to(codes)) for d in ("D1", "D2")
        ],
        measures=[sl.Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=sl.Facet(type="Double"))],
    )
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name={"en": "df"}, structure=sl.Ref.to(dsd))
    constraint = sl.DataConstraint(
        id="CC",
        maintainer="AG",
        version="1.0.0",
        name={"en": "cc"},
        attachment=sl.ConstraintAttachment(dataflows=[sl.Ref.to(flow)]),
        regions=regions or [],
        data_key_sets=key_sets or [],
    )
    return sl.StructureMessage(
        concept_schemes=[concepts],
        codelists=[codes] if with_codelist else [],
        data_structures=[dsd],
        dataflows=[flow],
        constraints=[constraint],
    )


def _key(dimension: str, *values: str, include: bool = True) -> sl.KeyValue:
    return sl.KeyValue(dimension_id=dimension, values=list(values), include=include)


def _plan(msg: sl.StructureMessage) -> Plan:
    return sl.migration.plan(msg, target=_TARGET, policy={"fmr.constraint-content": "keep"})


def _asked(plan: Plan) -> list[Question]:
    return [q for q in plan.questions if q.rule == _RULE]


def _applied(plan: Plan) -> sl.migration.Applied:
    """*plan* applied with each question at its recommended option."""
    return plan.apply({q.key: q.recommended for q in plan.questions if q.answer is None and q.recommended is not None})


def _selected(msg: sl.StructureMessage) -> list[dict[str, list[str]]]:
    """Each region of the one constraint, as its dimensions' values."""
    (constraint,) = msg.constraints
    return [{key.dimension_id: sorted(key.codes()) for key in region.keys} for region in constraint.regions]


def test_strip_takes_out_the_values_the_codelist_lacks():
    plan = _plan(_message([sl.CubeRegion(keys=[_key("D1", "X", "Q", "Z"), _key("D2", "Y")])]))
    (question,) = _asked(plan)
    assert question.question == (
        "AG:CC(1.0.0) names codes the codelist of the component lacks (D1: Q, Z), and FMR refuses a constraint it "
        "cannot resolve a code of. Take those values out?"
    )
    assert ([o.id for o in question.options], question.recommended) == (["strip", "omit", "keep"], "strip")
    applied = _applied(plan)
    assert _selected(applied.message) == [{"D1": ["X"], "D2": ["Y"]}]
    assert {expected.verdict for expected in applied.expected.values()} == {"accepted"}
    assert _asked(_plan(applied.message)) == []


def test_keep_expects_the_refusal():
    plan = _plan(_message([sl.CubeRegion(keys=[_key("D1", "X", "Z")])]))
    (question,) = _asked(plan)
    applied = plan.apply({question.key: "keep"})
    assert _selected(applied.message) == [{"D1": ["X", "Z"]}]
    assert applied.expected[question.urn].verdict == "refused"
    assert applied.expected[question.urn].rule == _RULE


def test_an_excluded_set_left_empty_goes_and_the_rest_of_the_region_stays():
    plan = _plan(_message([sl.CubeRegion(keys=[_key("D1", "Z", include=False), _key("D2", "Y")])]))
    assert _asked(plan)[0].recommended == "strip"
    assert _selected(_applied(plan).message) == [{"D2": ["Y"]}]


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        (_message([sl.CubeRegion(keys=[_key("D1", "Z"), _key("D2", "Y")])]), "every value it allows on D1 is one"),
        (_message([sl.CubeRegion(keys=[_key("D1", "Z", include=False)])]), "nothing would be left of it"),
        (
            _message(key_sets=[sl.DataKeySet(keys=[sl.DataKey(values=[("D1", "Z")])])]),
            "every key of a key set names one",
        ),
    ],
    ids=["included-set-emptied", "constraint-emptied", "key-set-emptied"],
)
def test_strip_is_left_out_when_it_would_empty_a_selection(message: sl.StructureMessage, reason: str):
    (question,) = _asked(_plan(message))
    assert [o.id for o in question.options] == ["omit", "keep"]
    assert question.recommended is None
    assert question.question.endswith(f"They cannot be taken out, since {reason}.")


def test_strip_drops_a_data_key_that_names_such_a_value():
    keys = [sl.DataKey(values=[("D1", "X"), ("D2", "Y")]), sl.DataKey(values=[("D1", "X"), ("D2", "Z")])]
    plan = _plan(_message(key_sets=[sl.DataKeySet(keys=keys)]))
    (constraint,) = _applied(plan).message.constraints
    assert [key.values for key_set in constraint.data_key_sets for key in key_set.keys] == [(("D1", "X"), ("D2", "Y"))]


def test_strip_follows_the_rewrite_of_what_fmr_changes():
    """An exclusion of Y and of an unknown Z: the rewrite lists the codes left, and nothing is left to strip."""
    msg = _message([sl.CubeRegion(keys=[_key("D1", "Y", "Z", include=False)])])
    plan = sl.migration.plan(msg, target=_TARGET)
    assert {q.rule: q.recommended for q in plan.questions} == {"fmr.constraint-content": "rewrite", _RULE: "strip"}
    assert _selected(_applied(plan).message) == [{"D1": ["X"]}]


def test_a_constraint_whose_codelist_the_message_lacks_is_not_judged():
    assert _asked(_plan(_message([sl.CubeRegion(keys=[_key("D1", "Z")])], with_codelist=False))) == []


def test_a_constraint_naming_only_held_codes_asks_nothing():
    assert _asked(_plan(_message([sl.CubeRegion(keys=[_key("D1", "X"), _key("D2", "Y")])]))) == []
