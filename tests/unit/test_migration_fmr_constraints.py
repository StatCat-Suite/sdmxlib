"""`fmr.excluded-values`: when the exclusion can be listed as the codes it leaves (GH-452)."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Question, Target

pytestmark = pytest.mark.unit

_TARGET = Target.fmr("12.5.0")


def _codes() -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        version="1.0.0",
        name={"en": "codes"},
        codes=[sl.Code(id=c, name={"en": c}) for c in ("X", "Y", "Z")],
    )


def _message(*values: sl.RegionValue | str, with_codelist: bool = True) -> sl.StructureMessage:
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
        dimensions=[sl.Dimension(id="D1", concept=concepts.ref_to("D1"), representation=sl.Ref.to(_codes()))],
        measures=[sl.Measure(id="OBS", concept=concepts.ref_to("OBS"), representation=sl.Facet(type="Double"))],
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
        codelists=[_codes()] if with_codelist else [],
        data_structures=[dsd],
        dataflows=[flow],
        constraints=[constraint],
    )


def _question(plan: Plan) -> Question:
    (question,) = [q for q in plan.questions if q.rule == "fmr.excluded-values"]
    return question


def test_an_exclusion_is_listed_as_the_codes_it_leaves():
    plan = sl.migration.plan(_message("X"), target=_TARGET)
    question = _question(plan)
    assert [o.id for o in question.options] == ["complement", "omit", "keep"]
    assert question.recommended == "complement"
    (constraint,) = plan.apply({question.key: "complement"}, partial=True).constraints
    (key,) = constraint.regions[0].keys
    assert (key.include, sorted(v.value for v in key.values)) == (True, ["Y", "Z"])


@pytest.mark.parametrize(
    ("message", "reason"),
    [
        (_message("X", with_codelist=False), "is not in the message"),
        (_message(sl.RegionValue("X", cascade=sl.CascadeSelection.INCLUDE_DESCENDANTS)), "carries a cascade"),
        (_message(sl.RegionValue("X", valid_from="2020-01-01")), "carries a cascade, a language or validity"),
        (_message("X", "Y", "Z"), "excludes every code"),
    ],
)
def test_an_exclusion_that_cannot_be_listed_recommends_leaving_it_out(message: sl.StructureMessage, reason: str):
    question = _question(sl.migration.plan(message, target=_TARGET))
    assert [o.id for o in question.options] == ["omit", "keep"]
    assert question.recommended == "omit"
    assert reason in question.question


def test_an_including_key_value_asks_nothing():
    msg = _message("X")
    (constraint,) = msg.constraints
    including = attrs.evolve(constraint, regions=[sl.CubeRegion(keys=[sl.KeyValue(dimension_id="D1", values=["X"])])])
    plan = sl.migration.plan(attrs.evolve(msg, header=msg.header, constraints=[including]), target=_TARGET)
    assert [q for q in plan.questions if q.rule == "fmr.excluded-values"] == []
    # The discrimination: the same constraint excluding X asks.
    assert _question(sl.migration.plan(msg, target=_TARGET)).key.endswith("DataConstraint=AG:CC(1.0.0)")
