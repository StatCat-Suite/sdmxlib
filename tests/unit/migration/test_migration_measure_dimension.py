"""The MeasureDimension remodels: a dimension enumerated by a codelist, or one measure per concept."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Question, Target
from tests.support.roundtrip import structure_schema
from tests.support.xsd import assert_valid_sdmx_ml

pytestmark = pytest.mark.unit

_TARGET = Target(version="3.0")
_POLICY = {"version.non-final": "final"}


def _concepts() -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        name={"en": "concepts"},
        concepts=[sl.Concept(id=c, name={"en": c}) for c in ("GEO", "MEASURE", "UNIT", "OBS_VALUE")],
    )


def _measures() -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS_MEASURES",
        maintainer="AG",
        version="1.0",
        name={"en": "measures"},
        concepts=[sl.Concept(id=c, name={"en": c.lower()}) for c in ("CO2", "CH4")],
    )


def _codes() -> sl.Codelist:
    return sl.Codelist(
        id="CL_GEO", maintainer="AG", version="1.0", name={"en": "geo"}, codes=[sl.Code(id="CA", name={"en": "ca"})]
    )


def _message(*, with_scheme: bool = True) -> sl.StructureMessage:
    concepts = _concepts()
    dsd = sl.DataStructure(
        id="GHG",
        maintainer="AG",
        version="1.0",
        name={"en": "ghg"},
        dimensions=[sl.Dimension(id="GEO", concept=concepts.ref_to("GEO"), local_representation=sl.Ref.to(_codes()))],
        measure_dimension=sl.MeasureDimension(
            id="MEASURE", concept=concepts.ref_to("MEASURE"), representation=sl.Ref.to(_measures())
        ),
        attributes=[
            sl.Attribute(
                id="UNIT",
                concept=concepts.ref_to("UNIT"),
                attachment=sl.AttachmentLevel.SERIES,
                related_dimensions=["GEO", "MEASURE"],
            )
        ],
        measures=[
            sl.Measure(
                id="OBS_VALUE", concept=concepts.ref_to("OBS_VALUE"), local_representation=sl.Facet(type="Double")
            )
        ],
    )
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0", name={"en": "df"}, structure=sl.Ref.to(dsd))
    constraint = sl.DataConstraint(
        id="CC",
        maintainer="AG",
        version="1.0",
        name={"en": "cc"},
        attachment=sl.ConstraintAttachment(dataflows=[sl.Ref.to(flow)]),
        regions=[
            sl.CubeRegion(
                keys=[
                    sl.KeyValue(dimension_id="GEO", values=["CA"]),
                    sl.KeyValue(dimension_id="MEASURE", values=["CO2"]),
                ]
            )
        ],
    )
    return sl.StructureMessage(
        concept_schemes=[concepts, *([_measures()] if with_scheme else [])],
        codelists=[_codes()],
        data_structures=[dsd],
        dataflows=[flow],
        constraints=[constraint],
    )


def _question(plan: Plan) -> Question:
    (question,) = [q for q in plan.questions if q.rule == "structure.measure-dimension"]
    return question


def test_the_measure_dimension_is_a_question_recommending_a_dimension():
    plan = sl.migration.plan(_message(), target=_TARGET, policy=_POLICY)
    question = _question(plan)
    assert question.recommended == "dimension"
    assert [o.id for o in question.options] == ["dimension", "measures"]
    assert [b for b in plan.blocked if b.rule == "structure.measure-dimension"] == []


def test_as_a_dimension_it_is_enumerated_by_a_codelist_of_its_concepts():
    plan = sl.migration.plan(_message(), target=_TARGET, policy=_POLICY)
    migrated = plan.apply({_question(plan).key: "dimension"}).message
    (dsd,) = migrated.data_structures
    assert dsd.measure_dimension is None
    assert dsd.dimensions.ids() == ["GEO", "MEASURE"]
    codelist = dsd.dimensions["MEASURE"].codelist
    assert (codelist.id, codelist.version, codelist.codes.ids()) == ("CL_CS_MEASURES", "1.0.0", ["CO2", "CH4"])
    assert codelist.codes["CO2"].name["en"].text == "co2"
    assert dsd.version == "1.0.0"
    (constraint,) = migrated.constraints
    assert [key.dimension_id for key in constraint.regions[0].keys] == ["GEO", "MEASURE"]
    assert_valid_sdmx_ml(sl.to_xml(migrated, version="3.0"), structure_schema("3.0"))


def test_as_measures_each_concept_is_a_measure_and_the_constraint_loses_its_key():
    plan = sl.migration.plan(_message(), target=_TARGET, policy=_POLICY)
    migrated = plan.apply({_question(plan).key: "measures"}).message
    (dsd,) = migrated.data_structures
    assert dsd.measure_dimension is None
    assert dsd.dimensions.ids() == ["GEO"]
    assert dsd.measures.ids() == ["CO2", "CH4"]
    assert dsd.measures["CO2"].representation == sl.Facet(type="Double")
    assert str(dsd.measures["CO2"].concept.urn if dsd.measures["CO2"].concept else None).endswith(
        "Concept=AG:CS_MEASURES(1.0.0).CO2"
    )
    assert dsd.attributes["UNIT"].related_dimensions == ["GEO"]
    (constraint,) = migrated.constraints
    assert [key.dimension_id for key in constraint.regions[0].keys] == ["GEO"]
    assert [c.id for c in migrated.codelists] == ["CL_GEO"]
    assert_valid_sdmx_ml(sl.to_xml(migrated, version="3.0"), structure_schema("3.0"))


def test_without_its_concept_scheme_it_is_blocked():
    plan = sl.migration.plan(_message(with_scheme=False), target=_TARGET, policy=_POLICY)
    (blocked,) = [b for b in plan.blocked if b.rule == "structure.measure-dimension"]
    assert "whose concept scheme is not in the message" in blocked.reason
    assert [q for q in plan.questions if q.rule == "structure.measure-dimension"] == []


def _with_taken_codelist(msg: sl.StructureMessage) -> sl.StructureMessage:
    taken = sl.Codelist(
        id="CL_CS_MEASURES",
        maintainer="AG",
        version="1.0.0",
        name={"en": "t"},
        codes=[sl.Code(id="X", name={"en": "x"})],
    )
    return attrs.evolve(msg, header=msg.header, codelists=[*msg.codelists, taken])


def _with_reused_ids(msg: sl.StructureMessage, *ids: str) -> sl.StructureMessage:
    """*msg* whose measure-dimension scheme also holds *ids*, as .Stat's CCEI:GHG_IPCC_TABLE does."""
    # The CCEI case is GH-433.
    scheme = msg.concept_schemes["AG:CS_MEASURES"]
    widened = attrs.evolve(scheme, concepts=[*scheme.concepts, *(sl.Concept(id=c, name={"en": c}) for c in ids)])
    return attrs.evolve(msg, header=msg.header, concept_schemes=[msg.concept_schemes["AG:CS"], widened])


def test_a_codelist_id_already_taken_leaves_out_the_dimension_option():
    question = _question(sl.migration.plan(_with_taken_codelist(_message()), target=_TARGET))
    assert [o.id for o in question.options] == ["measures"]
    assert question.recommended == "measures"
    assert "It cannot become a dimension, which needs a codelist AG:CL_CS_MEASURES" in question.question


@pytest.mark.parametrize("reused", ["GEO", "UNIT"], ids=["a dimension", "an attribute"])
def test_a_concept_id_already_a_component_id_leaves_out_the_measures_option(reused: str):
    plan = sl.migration.plan(_with_reused_ids(_message(), reused), target=_TARGET, policy=_POLICY)
    question = _question(plan)
    assert [o.id for o in question.options] == ["dimension"]
    assert question.recommended == "dimension"
    assert f"It cannot become measures, since the concepts {reused} are already component ids of GHG" in (
        question.question
    )
    (dsd,) = plan.apply({question.key: "dimension"}).message.data_structures
    assert dsd.dimensions["MEASURE"].code_ids() == ["CO2", "CH4", reused]


def test_neither_option_built_is_blocked_with_both_reasons():
    msg = _with_taken_codelist(_with_reused_ids(_message(), "GEO"))
    plan = sl.migration.plan(msg, target=_TARGET)
    (blocked,) = [b for b in plan.blocked if b.rule == "structure.measure-dimension"]
    assert "which the message already holds at a version" in blocked.reason
    assert "the concepts GEO are already component ids of GHG" in blocked.reason
    assert [q for q in plan.questions if q.rule == "structure.measure-dimension"] == []


def test_a_policy_for_an_option_left_out_leaves_the_question_open():
    plan = sl.migration.plan(
        _with_reused_ids(_message(), "GEO"),
        target=_TARGET,
        policy={**_POLICY, "structure.measure-dimension": "measures"},
    )
    assert _question(plan).answer is None
    assert _question(sl.migration.plan(_message(), target=_TARGET, policy=_POLICY)).answer is None
    answered = sl.migration.plan(_message(), target=_TARGET, policy={"structure.measure-dimension": "measures"})
    assert _question(answered).answer == "measures"


def test_an_omitted_dsd_is_not_put_back_by_the_remodel():
    plan = sl.migration.plan(_message(), target=_TARGET)
    answers = {q.key: q.recommended or "omit" for q in plan.questions}
    dsd_key = next(q.key for q in plan.questions if q.rule == "version.non-final" and "DataStructure=" in q.urn)
    answers[dsd_key] = "omit"
    assert list(plan.apply(answers, partial=True).message.data_structures) == []


def _with_second_version(msg: sl.StructureMessage) -> sl.StructureMessage:
    (dsd,) = msg.data_structures
    return attrs.evolve(msg, header=msg.header, data_structures=[dsd, attrs.evolve(dsd, version="1.1")])


def _answers(plan: Plan, *choices: str) -> dict[str, str]:
    """The policy answers, else the recommendations; the remodel questions answered in DSD-version order."""
    answers = {q.key: choice for q in plan.questions if (choice := q.answer or q.recommended) is not None}
    remodels = sorted((q for q in plan.questions if q.rule == "structure.measure-dimension"), key=lambda q: q.urn)
    assert len(remodels) == len(choices)
    answers.update({q.key: choice for q, choice in zip(remodels, choices, strict=True)})
    return answers


def test_two_dsds_remodelled_as_dimensions_share_one_codelist():
    # Each DSD's option adds the scheme's codelist; apply makes it once.
    plan = sl.migration.plan(_with_second_version(_message()), target=_TARGET, policy=_POLICY)
    migrated = plan.apply(_answers(plan, "dimension", "dimension"), partial=True).message
    assert [str(c.urn) for c in migrated.codelists if c.id == "CL_CS_MEASURES"] == [
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_CS_MEASURES(1.0.0)"
    ]
    assert [str(d.dimensions["MEASURE"].codelist.urn) for d in migrated.data_structures] == [
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_CS_MEASURES(1.0.0)"
    ] * 2
    assert_valid_sdmx_ml(sl.to_xml(migrated, version="3.0"), structure_schema("3.0"))


def test_the_codelist_is_added_for_the_one_dsd_that_chooses_a_dimension():
    plan = sl.migration.plan(_with_second_version(_message()), target=_TARGET, policy=_POLICY)
    migrated = plan.apply(_answers(plan, "measures", "dimension"), partial=True).message
    assert [c.id for c in migrated.codelists] == ["CL_GEO", "CL_CS_MEASURES"]
    assert [d.measure_dimension is None for d in migrated.data_structures] == [True, True]
    assert [d.dimensions.ids() for d in migrated.data_structures] == [["GEO"], ["GEO", "MEASURE"]]
    neither = plan.apply(_answers(plan, "measures", "measures"), partial=True).message
    assert [c.id for c in neither.codelists] == ["CL_GEO"]
