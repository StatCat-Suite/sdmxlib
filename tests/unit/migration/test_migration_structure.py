"""`sl.migration`'s structure rules: what the 3.x format cannot carry."""

import collections

import attrs
import pytest
from lxml import etree

import sdmxlib as sl
from sdmxlib.migration import Plan, Target
from sdmxlib.migration._plan import QUESTIONS
from tests.support import repo
from tests.support.roundtrip import structure_schema
from tests.support.xsd import assert_valid_sdmx_ml

pytestmark = pytest.mark.unit

_FIXTURES = repo.ROOT / "tests" / "fixtures" / "sdmx_ml21"
_TARGET = Target(version="3.0")
_POLICY = {"version.non-final": "draft", "format.loss": "accept", "version.external": "final"}


def _read(name: str) -> sl.StructureMessage:
    msg = sl.read(_FIXTURES / name)
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _structure(plan: Plan) -> collections.Counter[str]:
    """The plan's findings from the structure rules, by rule."""
    found = (*plan.changes, *plan.questions, *plan.blocked)
    return collections.Counter(f.rule for f in found if not f.rule.startswith(("version.", "agency.")))


def _classes(msg: sl.StructureMessage) -> collections.Counter[str]:
    return collections.Counter(type(a).__name__ for a in msg.all_artefacts())


# ── Classes the target lacks or converts ───────────────────────────────────


def test_a_class_the_target_lacks_is_left_out_and_asks_nothing_else():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    (dropped,) = [c for c in plan.changes if c.rule == "format.dropped"]
    assert "StructureSet=TEST:SS_TEST(1.0)" in dropped.urn
    assert [f for f in (*plan.changes, *plan.questions) if f.urn == dropped.urn] == [dropped]
    migrated = plan.apply(_answers(plan)).message
    assert "StructureSet" not in _classes(migrated)


def _answers(plan: Plan) -> dict[str, str]:
    """The policy's answer to each open question."""
    return {q.key: _POLICY[q.rule] for q in plan.open}


def test_a_converted_class_is_reported_and_kept():
    plan = sl.migration.plan(_read("minimal.xml"), target=_TARGET, policy=_POLICY)
    (converted,) = [c for c in plan.changes if c.rule == "format.converted"]
    assert "AttachmentConstraint" in converted.urn
    assert converted.edits == ()
    assert _classes(plan.apply().message)["AttachmentConstraint"] == 1


# ── Field losses ───────────────────────────────────────────────────────────


def test_a_field_the_target_cannot_carry_is_a_question_recommending_accept():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    (loss,) = [q for q in plan.questions if q.rule == "format.loss"]
    assert "reference_period (SDMX 3.0 removed ReferencePeriod" in loss.question
    assert loss.recommended == "accept"


@pytest.mark.parametrize(("choice", "held"), [("accept", 1), ("omit", 0)])
def test_the_loss_answer_keeps_or_omits_the_artefact(choice: str, held: int):
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET, policy={"version.non-final": "draft"})
    (loss,) = [q for q in plan.questions if q.rule == "format.loss"]
    migrated = plan.apply({loss.key: choice}).message
    assert len([c for c in migrated.constraints if loss.urn.endswith(f"{c.id}(1.0)")]) == held


# ── The MSD remodel ────────────────────────────────────────────────────────


def _with_flow(msg: sl.StructureMessage, msd: sl.SdmxUrn[object]) -> sl.StructureMessage:
    flow = sl.Metadataflow(
        id="MDF",
        maintainer="TEST",
        name={"en": "mdf"},
        structure=sl.Ref.unresolved(sl.MetadataStructure.parse_urn(str(msd))),
    )
    return attrs.evolve(msg, metadataflows=[flow])


def test_a_metadataflow_takes_the_targets_its_2_1_msd_implies():
    msg = _read("with_metadata_structure.xml")
    msg = _with_flow(msg, sl.SdmxUrn.parse(str(sl.artefact_urn(msg.metadata_structures[0]))))
    plan = sl.migration.plan(msg, target=_TARGET, policy=_POLICY)
    assert _structure(plan) == {"metadataflow.targets": 1, "msd.target-layer": 1}
    (targets,) = [c for c in plan.changes if c.rule == "metadataflow.targets"]
    assert targets.after == "urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=*:*(*)"

    migrated = plan.apply().message
    assert migrated.metadataflows[0].targets == ("urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=*:*(*)",)
    assert_valid_sdmx_ml(sl.to_xml(migrated, version="3.0"), structure_schema("3.0"))


def test_a_metadataflow_whose_targets_cannot_be_derived_is_blocked():
    gone = sl.MetadataStructure.urn_for(agency="TEST", id="MSD_GONE", version="1.0")
    plan = sl.migration.plan(_with_flow(_read("with_metadata_structure.xml"), gone), target=_TARGET)
    (blocked,) = [b for b in plan.blocked if b.rule == "metadataflow.targets"]
    assert "is neither resolved nor in the message" in blocked.reason


# ── MeasureDimension ───────────────────────────────────────────────────────


def _with_measure_dimension(msg: sl.StructureMessage) -> sl.StructureMessage:
    (dsd,) = msg.data_structures
    concepts = sl.ConceptScheme.urn_for(agency="TEST", id="CS_MEASURES", version="1.0")
    concept = sl.Concept.parse_urn("urn:sdmx:org.sdmx.infomodel.conceptscheme.Concept=TEST:CS_MEASURES(1.0).MEASURE")
    measure = sl.MeasureDimension(
        id="MEASURE",
        concept=sl.Ref[sl.Concept].unresolved(concept),
        representation=sl.Ref[sl.ConceptScheme].unresolved(concepts),
    )
    return attrs.evolve(msg, data_structures=[attrs.evolve(dsd, measure_dimension=measure)])


def test_a_measure_dimension_whose_concept_scheme_is_missing_is_blocked():
    plan = sl.migration.plan(_with_measure_dimension(_read("complete.xml")), target=_TARGET)
    (blocked,) = [b for b in plan.blocked if b.rule == "structure.measure-dimension"]
    assert "SDMX 3.x has no MeasureDimension, and DSD_TEST has MEASURE" in blocked.reason


# ── Every rule ─────────────────────────────────────────────────────────────


def test_every_structure_rule_fires():
    """Exact, so a rule added without a case here, or one that stops firing, fails."""
    msd_msg = _read("with_metadata_structure.xml")
    msd = sl.SdmxUrn.parse(str(sl.artefact_urn(msd_msg.metadata_structures[0])))
    minimal = _with_measure_dimension(_read("minimal.xml"))
    msg = attrs.evolve(
        minimal,
        metadata_structures=msd_msg.metadata_structures,
        metadataflows=_with_flow(msd_msg, msd).metadataflows,
        header=minimal.header,
    )
    assert _structure(sl.migration.plan(msg, target=_TARGET)) == {
        "format.dropped": 1,
        "format.converted": 1,
        "format.loss": 1,
        "metadataflow.targets": 1,
        "msd.target-layer": 1,
        "structure.measure-dimension": 1,
    }


def test_the_loss_question_takes_the_declared_options():
    plan = sl.migration.plan(_read("complete.xml"), target=_TARGET)
    (loss,) = [q for q in plan.questions if q.rule == "format.loss"]
    assert tuple(o.id for o in loss.options) == QUESTIONS["format.loss"]


# ── A code parent SDMX-ML 3.0 cannot name ──────────────────────────────────


def _numeric_parents() -> sl.StructureMessage:
    """A final codelist whose code 2 has the parent 1, which is not an NCName."""
    return sl.StructureMessage(
        codelists=[
            sl.Codelist(
                id="CL_A",
                maintainer="SDMX",
                name={"en": "numeric parents"},
                version="1.0",
                legacy_is_final=True,
                codes=[sl.Code(id="1", name={"en": "one"}), sl.Code(id="2", name={"en": "two"}, parent_id="1")],
            )
        ]
    )


def test_a_parent_3_0_cannot_name_blocks_the_codelist_for_3_0():
    plan = sl.migration.plan(_numeric_parents(), target=_TARGET)
    (blocked,) = plan.blocked
    assert (blocked.rule, blocked.urn) == (
        "format.non-ncname-parent",
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=SDMX:CL_A(1.0)",
    )
    assert "1 code(s) have a parent SDMX-ML 3.0 cannot name: 2 (parent '1')" in blocked.reason
    assert "Write SDMX-ML 3.1 or 2.1 instead, or pass allow={'non-ncname-parent'}" in blocked.reason
    # The block names what apply would refuse, in the same words.
    with pytest.raises(sl.ValidationError, match=r"1 code\(s\) have a parent SDMX-ML 3.0 cannot name"):
        plan.apply()


@pytest.mark.parametrize(
    "target",
    [Target(version="3.1"), Target(version="3.0", allow={"non-ncname-parent"}), Target.fmr("12.5.0")],
    ids=["3.1", "3.0-allowed", "fmr"],
)
def test_a_target_that_can_write_the_parent_blocks_nothing_and_applies(target: Target):
    plan = sl.migration.plan(_numeric_parents(), target=target)
    assert plan.blocked == ()
    (codelist,) = plan.apply().message.codelists
    assert codelist.codes["2"].parent_id == "1"


def test_each_deviation_check_serialisable_skips_has_a_rule_that_raises_it():
    """A deviation added without a plan rule fails here, not at `Plan.apply`."""
    from sdmxlib.migration._structure import CATALOGUE, DEVIATION_RULES
    from sdmxlib.model._serialisable import DEVIATIONS

    assert set(DEVIATION_RULES) == DEVIATIONS
    assert set(DEVIATION_RULES.values()) <= {entry.id for entry in CATALOGUE}


# ── A component that takes its concept's representation ────────────────────


def _takes_the_concepts() -> sl.StructureMessage:
    """A 2.1 DSD whose attribute DGUID states no representation; its concept's core one is a String."""
    concepts = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        name={"en": "concepts"},
        concepts=[
            sl.Concept(id="D", name={"en": "d"}),
            sl.Concept(id="OBS_VALUE", name={"en": "value"}),
            sl.Concept(id="DGUID", name={"en": "dguid"}, core_representation=sl.Facet(type="String")),
        ],
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        name={"en": "dsd"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=sl.Facet(type="String"))],
        measures=[sl.Measure(id="OBS_VALUE", concept=concepts.ref_to("OBS_VALUE"))],
        attributes=[
            sl.Attribute(
                id="DGUID",
                concept=concepts.ref_to("DGUID"),
                usage=sl.AttributeUsage.OPTIONAL,
                attachment=sl.AttachmentLevel.OBSERVATION,
            )
        ],
    )
    msg = sl.parse(sl.to_xml(sl.StructureMessage(concept_schemes=[concepts], data_structures=[dsd]), version="2.1"))
    assert isinstance(msg, sl.StructureMessage)
    return msg


def test_an_attribute_that_takes_its_concepts_representation_is_written_without_one():
    """`Plan.apply` keeps an attribute with no representation of its own without one, as its source had it."""
    # The two .Stat spaces in GH-622 had 214 such attributes each, and FMR
    # dropped the representation the migration had copied onto them.
    plan = sl.migration.plan(_takes_the_concepts(), target=_TARGET, policy=_POLICY)
    migrated = plan.apply(_answers(plan)).message
    (attribute,) = migrated.data_structures[0].attributes
    assert attribute.local_representation is None
    assert attribute.representation == sl.Facet(type="String")
    assert [c for c in plan.changes if "attributes[DGUID]" in c.path] == []
    written = sl.to_xml(migrated, version="3.0")
    dguid = etree.fromstring(written).find(".//{*}Attribute[@id='DGUID']")
    assert dguid is not None
    assert dguid.find("{*}LocalRepresentation") is None
