"""`fmr.constraint-content`: when a constraint can be rewritten in a form FMR keeps, and to what."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Question, Target

pytestmark = pytest.mark.unit

_TARGET = Target.fmr("12.5.0")


def _codes(*, parented: bool = False) -> sl.Codelist:
    """X, Y and Z; with *parented*, Y and Z are X's children."""
    parent = "X" if parented else None
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        version="1.0.0",
        name={"en": "codes"},
        codes=[
            sl.Code(id="X", name={"en": "X"}),
            *(sl.Code(id=c, name={"en": c}, parent_id=parent) for c in ("Y", "Z")),
        ],
    )


def _message(*values: sl.RegionValue | str, with_codelist: bool = True, parented: bool = False) -> sl.StructureMessage:
    concepts = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0.0",
        name={"en": "concepts"},
        concepts=[sl.Concept(id=c, name={"en": c}) for c in ("D1", "OBS")],
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name={"en": "dsd"},
        dimensions=[sl.Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=sl.Ref.to(_codes()))],
        measures=[sl.Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=sl.Facet(type="Double"))],
    )
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name={"en": "df"}, structure=sl.Ref.to(dsd))
    constraint = sl.DataConstraint(
        id="CC",
        maintainer="AG",
        version="1.0.0",
        name={"en": "cc"},
        attachment=sl.ConstraintAttachment(dataflows=[sl.Ref.to(flow)]),
        regions=[sl.CubeRegion(keys=[sl.KeyValue(dimension_id="D1", values=list(values), include=False)])],
    )
    return sl.StructureMessage(
        concept_schemes=[concepts],
        codelists=[_codes(parented=parented)] if with_codelist else [],
        data_structures=[dsd],
        dataflows=[flow],
        constraints=[constraint],
    )


def _question(plan: Plan) -> Question:
    (question,) = [q for q in plan.questions if q.rule == "fmr.constraint-content"]
    return question


def _with_key_set(msg: sl.StructureMessage, *values: sl.RegionValue | str) -> sl.StructureMessage:
    """*msg* with its constraint holding one data key, D1 with *values*, and no region."""
    (constraint,) = msg.constraints
    key = sl.DataKey(components=[sl.ComponentValueSet(component_id="D1", values=list(values))])
    keyed = attrs.evolve(constraint, regions=[], data_key_sets=[sl.DataKeySet(keys=[key])])
    return attrs.evolve(msg, header=msg.header, constraints=[keyed])


def _key_values(msg: sl.StructureMessage) -> list[list[str]]:
    (constraint,) = msg.constraints
    return [
        sorted(v.value for c in key.components for v in c.values)
        for key_set in constraint.data_key_sets
        for key in key_set.keys
    ]


def test_an_exclusion_is_rewritten_as_the_codes_it_leaves():
    plan = sl.migration.plan(_message("X"), target=_TARGET)
    question = _question(plan)
    assert [o.id for o in question.options] == ["rewrite", "omit", "keep"]
    assert question.recommended == "rewrite"
    (constraint,) = plan.apply({question.key: "rewrite"}, partial=True).message.constraints
    (key,) = constraint.regions[0].keys
    assert (key.include, sorted(v.value for v in key.values)) == (True, ["Y", "Z"])


@pytest.mark.parametrize(
    ("values", "keys"),
    [
        (("X", "Y"), [["X"], ["Y"]]),
        ((sl.RegionValue("X", cascade=sl.CascadeSelection.INCLUDE_DESCENDANTS),), [["X"], ["Y"], ["Z"]]),
        ((sl.RegionValue("X", cascade=sl.CascadeSelection.EXCLUDE_ROOT),), [["Y"], ["Z"]]),
    ],
)
def test_a_key_set_component_is_rewritten_one_value_per_key(
    values: tuple[sl.RegionValue | str, ...], keys: list[list[str]]
):
    """Several values, or a cascade, become one key per code: X's descendants here are Y and Z."""
    msg = _with_key_set(_message("X", parented=True), *values)
    plan = sl.migration.plan(msg, target=_TARGET)
    question = _question(plan)
    assert question.recommended == "rewrite"
    assert _key_values(plan.apply({question.key: "rewrite"}, partial=True).message) == keys


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        (_message("X", with_codelist=False), "is not in the message"),
        (_message(sl.RegionValue("X", cascade=sl.CascadeSelection.INCLUDE_DESCENDANTS)), "carries a cascade"),
        (_message(sl.RegionValue("X", valid_from="2020-01-01")), "carries a cascade, a language or validity"),
        (_message("X", "Y", "Z"), "excludes every code"),
    ],
)
def test_an_exclusion_that_cannot_be_rewritten_recommends_leaving_it_out(message: sl.StructureMessage, reason: str):
    question = _question(sl.migration.plan(message, target=_TARGET))
    assert [o.id for o in question.options] == ["omit", "keep"]
    assert question.recommended == "omit"
    assert reason in question.question


def test_a_cascade_that_cannot_be_listed_recommends_nothing():
    """Without its codelist a cascade cannot be listed; nothing comes back inverted, so nothing is recommended."""
    cascade = sl.RegionValue("X", cascade=sl.CascadeSelection.INCLUDE_DESCENDANTS)
    question = _question(sl.migration.plan(_with_key_set(_message("X", with_codelist=False), cascade), target=_TARGET))
    assert ([o.id for o in question.options], question.recommended) == (["omit", "keep"], None)


def test_a_constraint_fmr_keeps_asks_nothing():
    msg = _message("X")
    (constraint,) = msg.constraints
    including = attrs.evolve(constraint, regions=[sl.CubeRegion(keys=[sl.KeyValue(dimension_id="D1", values=["X"])])])
    plan = sl.migration.plan(attrs.evolve(msg, header=msg.header, constraints=[including]), target=_TARGET)
    assert [q for q in plan.questions if q.rule == "fmr.constraint-content"] == []
    single = sl.migration.plan(_with_key_set(msg, "X"), target=_TARGET)
    assert [q for q in single.questions if q.rule == "fmr.constraint-content"] == []
    # The discrimination: the same constraint excluding X asks.
    assert _question(sl.migration.plan(msg, target=_TARGET)).key.endswith("DataConstraint=AG:CC(1.0.0)")
