"""`ReportingTaxonomy`: read and written in SDMX-ML 2.1, 3.0 and 3.1 and SDMX-JSON (GH-24).

The maximal fixture carries one through the censuses; these tests pin what
is particular to it: a category names structures or flows, never both, each
spelled in 2.1 as a `<Ref>`, in 3.x as URN text and in SDMX-JSON as a URN
string, and categories nest.
"""

import functools
import json
from typing import Literal

import pytest
from lxml import etree

import sdmxlib as sl
from sdmxlib.model.message import StructureMessage
from tests.support import maximal
from tests.support.json_schema import SchemaVersion as JsonSchemaVersion
from tests.support.json_schema import assert_valid_sdmx_json, compile_json_schema
from tests.support.xsd import assert_valid_sdmx_ml, compile_structure_schema

pytestmark = pytest.mark.unit

_DSD = sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.datastructure.DataStructure=AG:DSD(1.0)")
_MSD = sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.metadatastructure.MetadataStructure=AG:MSD(1.0)")
_FLOW = sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=AG:DF(1.0)")
_MDF = sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.metadatastructure.Metadataflow=AG:MDF(1.0)")


def _ref(urn: sl.SdmxUrn[object]) -> sl.Ref[object]:
    return sl.Ref[object].unresolved(urn)


def _taxonomy() -> sl.ReportingTaxonomy:
    return sl.ReportingTaxonomy(
        id="RT",
        maintainer="AG",
        name={"en": "Quarterly report"},
        categories=[
            sl.ReportingCategory(
                id="FLOWS",
                name={"en": "flows"},
                flows=[_ref(_FLOW), _ref(_MDF)],
                categories=[
                    sl.ReportingCategory(
                        id="STRUCTURES", name={"en": "structures"}, structures=[_ref(_DSD), _ref(_MSD)]
                    )
                ],
            ),
            sl.ReportingCategory(id="EMPTY", name={"en": "empty"}),
        ],
    )


@functools.cache
def _schema(version: Literal["2.1", "3.0", "3.1"]) -> etree.XMLSchema:
    return compile_structure_schema(version)


@pytest.mark.parametrize("version", ["2.1", "3.0", "3.1"])
def test_a_taxonomy_round_trips_valid_in_every_sdmx_ml_version(version: Literal["2.1", "3.0", "3.1"]):
    taxonomy = _taxonomy()
    written = sl.to_xml(StructureMessage(reporting_taxonomies=[taxonomy]), version=version)
    assert_valid_sdmx_ml(written, _schema(version))
    back = sl.parse(written)
    assert isinstance(back, StructureMessage)
    assert (back.reporting_taxonomies[0], back.refused, back.lost) == (taxonomy, (), ())


@pytest.mark.parametrize(("version", "spelled"), [("2.1", "Ref"), ("3.0", "text"), ("3.1", "text")])
def test_a_category_s_references_are_spelled_as_each_version_spells_one(version: str, spelled: str):
    """2.1's `StructureReferenceType` wraps a `<Ref>`; 3.x's is URN text."""
    doc = etree.fromstring(sl.to_xml(StructureMessage(reporting_taxonomies=[_taxonomy()]), version=version))
    (flow, _) = doc.iterfind(".//{*}ProvisioningMetadata")
    if spelled == "Ref":
        assert [(etree.QName(c).localname, c.get("class")) for c in flow] == [("Ref", "Dataflow")]
    else:
        assert (len(flow), flow.text) == (0, str(_FLOW))


def test_a_category_naming_structures_and_flows_is_refused():
    """`ReportingCategoryType` is a choice: a document cannot carry both, so the model cannot either."""
    with pytest.raises(ValueError, match="names both structures and flows"):
        sl.ReportingCategory(id="BOTH", name={"en": "both"}, structures=[_ref(_DSD)], flows=[_ref(_FLOW)])


def test_a_nested_category_is_reached_by_its_path():
    taxonomy = _taxonomy()
    ref = taxonomy.ref_to("FLOWS.STRUCTURES")
    assert str(ref.urn) == "urn:sdmx:org.sdmx.infomodel.categoryscheme.ReportingCategory=AG:RT(1.0).FLOWS.STRUCTURES"
    assert ref().structures == (_ref(_DSD), _ref(_MSD))


def test_two_siblings_sharing_an_id_are_refused():
    twin = sl.ReportingCategory(id="X", name={"en": "x"})
    with pytest.raises(sl.ValidationError, match="duplicate category path"):
        sl.ReportingTaxonomy(id="RT", maintainer="AG", name={"en": "rt"}, categories=[twin, twin])


@pytest.mark.parametrize("schema", ["2.0", "2.1"])
def test_a_taxonomy_round_trips_valid_in_sdmx_json(schema: JsonSchemaVersion):
    """The writer's one output validates against SDMX-JSON 2.0 and 2.1, which both define the type."""
    taxonomy = _taxonomy()
    written = sl.to_json(StructureMessage(reporting_taxonomies=[taxonomy]))
    assert_valid_sdmx_json(written, compile_json_schema("structure", schema))
    back = sl.parse(written)
    assert isinstance(back, StructureMessage)
    assert (back.reporting_taxonomies[0], back.refused, back.lost) == (taxonomy, (), ())


def test_sdmx_json_spells_each_arm_of_the_choice_as_its_own_key():
    """`structuralMetadata` and `provisioningMetadata`, URN strings, on the category that names them."""
    written = sl.to_json(StructureMessage(reporting_taxonomies=[_taxonomy()]))
    (taxonomy,) = json.loads(written)["data"]["reportingTaxonomies"]
    (flows, empty) = taxonomy["reportingCategories"]
    (structures,) = flows["reportingCategories"]
    assert flows["provisioningMetadata"] == [str(_FLOW), str(_MDF)]
    assert structures["structuralMetadata"] == [str(_DSD), str(_MSD)]
    assert {"structuralMetadata", "provisioningMetadata", "reportingCategories"}.isdisjoint(empty)
    assert sl.dropped(StructureMessage(reporting_taxonomies=[_taxonomy()]), "json") == ()


@pytest.mark.parametrize(
    ("arm", "urn"),
    [("structures", _FLOW), ("flows", _DSD), ("structures", sl.Codelist.urn_for(agency="AG", id="CL"))],
)
def test_a_category_naming_another_class_under_an_arm_is_refused(arm: str, urn: sl.SdmxUrn[object]):
    """Structures are data or metadata structures, flows data or metadata flows, as the IM's associations say."""
    with pytest.raises(ValueError, match=f"names a {urn.artefact_class} under {arm}"):
        sl.ReportingCategory(
            id="X",
            name={"en": "x"},
            structures=[_ref(urn)] if arm == "structures" else [],
            flows=[_ref(urn)] if arm == "flows" else [],
        )


def test_a_taxonomy_is_stored_and_read_back_whole():
    """Written as XML, read into a store, and got back equal, with nothing refused."""
    taxonomy = _taxonomy()
    data = sl.to_xml(StructureMessage(reporting_taxonomies=[taxonomy]), version="3.0")
    with sl.LocalRegistry(":memory:") as reg:
        back = sl.parse(data, registry=reg)
        assert isinstance(back, StructureMessage)
        assert back.refused == ()
        assert reg.get(taxonomy.urn) == taxonomy


def _named(reg: sl.LocalRegistry, fan_out: str) -> dict[str, list[str]]:
    """Each category's nested id → the ids `fan_out` reaches from it, sorted."""
    category = sl.q.reporting_category
    targets = getattr(category, fan_out)
    frame = reg.query(category).select(category.nested_id, ids=targets.id.list()).collect()
    return {row["nested_id"]: sorted(row["ids"]) for row in frame.iter_rows(named=True)}


def test_each_fan_out_reaches_only_its_own_kind():
    """RC_TOP names a dataflow and a metadataflow; each fan-out returns its one."""
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all(maximal.message().all_artefacts())
        assert _named(reg, "dataflows") == {"RC_TOP": ["DF"], "RC_TOP.RC_SUB": []}
        assert _named(reg, "metadataflows") == {"RC_TOP": ["MDF"], "RC_TOP.RC_SUB": []}
        assert _named(reg, "dsds") == {"RC_TOP": [], "RC_TOP.RC_SUB": ["DSD"]}
        assert _named(reg, "msds") == {"RC_TOP": [], "RC_TOP.RC_SUB": ["MSD"]}


@pytest.mark.parametrize(
    ("root", "named"),
    [("dataflow", {"DF": ["RC_TOP"]}), ("metadataflow", {"MDF": ["RC_TOP"]}), ("dsd", {"DSD": ["RC_TOP.RC_SUB"]})],
)
def test_a_structure_or_flow_reaches_the_categories_naming_it(root: str, named: dict[str, list[str]]):
    accessor = getattr(sl.q, root)
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all(maximal.message().all_artefacts())
        frame = reg.query(accessor).select(accessor.id, paths=accessor.reporting_categories.nested_id.list()).collect()
        assert {row["id"]: sorted(row["paths"]) for row in frame.iter_rows(named=True)} == named


def test_an_msd_not_named_reaches_no_category():
    """The fixture's second MSD is named by no category: the reverse edge keeps the two apart."""
    msd = sl.q.msd
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all(maximal.message().all_artefacts())
        frame = reg.query(msd).select(msd.id, paths=msd.reporting_categories.nested_id.list()).collect()
        assert {row["id"]: sorted(row["paths"]) for row in frame.iter_rows(named=True)} == {
            "MSD": ["RC_TOP.RC_SUB"],
            "MSD_DSD": [],
        }


def test_a_taxonomy_s_categories_are_a_tree_in_the_query_language():
    category = sl.q.reporting_category
    with sl.LocalRegistry(":memory:") as reg:
        reg.add(_taxonomy())
        frame = (
            reg.query(category)
            .filter(category.taxonomy.id == "RT")
            .select(category.nested_id, category.depth, parent=category.parent.id)
            .collect()
        )
        assert frame.sort("nested_id").rows() == [
            ("EMPTY", 0, None),
            ("FLOWS", 0, None),
            ("FLOWS.STRUCTURES", 1, "FLOWS"),
        ]
