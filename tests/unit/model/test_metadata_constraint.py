"""`MetadataConstraint`: SDMX 3.x's constraint on reference metadata, and 2.1's content constraint on it (GH-23).

The maximal fixture carries one of each attachment the SDMX-ML versions share,
so the censuses and round trips cover the fields. These tests cover the rules
and the 2.1 translation.
"""

import pytest
from lxml import etree

import sdmxlib as sl
from sdmxlib.formats import parse, serialize
from sdmxlib.formats.sdmx_ml21._synthetic import METADATA_CONSTRAINT_TYPE
from sdmxlib.model.constraint import ComponentValueSet, MetadataTargetRegion
from sdmxlib.model.errors import ValidationError
from sdmxlib.model.message import StructureMessage
from tests.unit.model.test_metadata_ml21 import _flow, _msd

pytestmark = pytest.mark.unit


def _region(attribute: str, value: str, *, include: bool = True) -> MetadataTargetRegion:
    return MetadataTargetRegion(
        include=include, components=(ComponentValueSet(component_id=attribute, values=[value]),)
    )


def _constraint(attachment: sl.MetadataConstraintAttachment, *regions: MetadataTargetRegion) -> sl.MetadataConstraint:
    return sl.MetadataConstraint(id="MC", maintainer="AG", name={"en": "mc"}, attachment=attachment, regions=regions)


def _on_flow(flow: sl.Metadataflow) -> sl.MetadataConstraintAttachment:
    return sl.MetadataConstraintAttachment(metadataflows=(sl.Ref.to(flow),))


def test_an_attachment_names_one_alternative():
    flow = _flow(_msd(layered=False))
    with pytest.raises(ValidationError, match="attaches to one of"):
        _constraint(
            sl.MetadataConstraintAttachment(
                metadataflows=(sl.Ref.to(flow),), simple_data_sources=("https://example.org/m.xml",)
            )
        )


def test_a_constraint_has_at_most_two_regions():
    with pytest.raises(ValidationError, match="at most two regions"):
        _constraint(
            sl.MetadataConstraintAttachment(),
            _region("FREQ", "A"),
            _region("FREQ", "M", include=False),
            _region("CONTACT", "x"),
        )


@pytest.mark.parametrize("layered", [False, True], ids=["3.x-msd", "2.1-msd"])
def test_a_2_1_region_names_the_report_its_msd_reports_the_attribute_in(layered: bool):
    flow = _flow(_msd(layered=layered))
    constraint = _constraint(_on_flow(flow), _region("CONTACT", "x"))
    written = serialize(StructureMessage(metadata_constraints=[constraint]), version="2.1")
    region = etree.fromstring(written).find(".//{*}MetadataTargetRegion")
    assert region is not None
    expected = ("REPORT_ALL", "TARGET_CODE") if layered else ("SYNTHETIC_REPORT", "SYNTHETIC_TARGET")
    assert (region.get("report"), region.get("metadataTarget")) == expected
    back = parse(written)
    assert isinstance(back, StructureMessage)
    assert back.metadata_constraints[0].regions == constraint.regions


def test_a_2_1_region_needs_a_resolved_msd():
    unresolved = sl.Ref[object].unresolved(sl.Metadataflow.urn_for(agency="AG", id="MDF", version="1.0"))
    constraint = _constraint(sl.MetadataConstraintAttachment(metadataflows=(unresolved,)), _region("FREQ", "A"))
    with pytest.raises(ValidationError, match="report layer"):
        serialize(StructureMessage(metadata_constraints=[constraint]), version="2.1")


def test_a_constraint_2_1_cannot_tell_from_a_data_one_is_marked_and_read_back():
    provider = sl.Ref[object].unresolved(
        sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.base.MetadataProvider=AG:METADATA_PROVIDERS(1.0).MP")
    )
    constraint = _constraint(sl.MetadataConstraintAttachment(metadata_provider=provider))
    written = serialize(StructureMessage(metadata_constraints=[constraint]), version="2.1")
    assert METADATA_CONSTRAINT_TYPE.encode() in written
    back = parse(written)
    assert isinstance(back, StructureMessage)
    assert list(back.constraints) == []
    assert back.metadata_constraints[0] == constraint


def test_a_constraint_its_msd_identifies_is_not_marked():
    flow = _flow(_msd(layered=False))
    written = serialize(StructureMessage(metadata_constraints=[_constraint(_on_flow(flow))]), version="2.1")
    assert METADATA_CONSTRAINT_TYPE.encode() not in written


def test_an_actual_2_1_metadata_constraint_is_refused():
    flow = _flow(_msd(layered=False))
    written = serialize(StructureMessage(metadata_constraints=[_constraint(_on_flow(flow))]), version="2.1")
    actual = written.replace(b'type="Allowed"', b'type="Actual"')
    back = parse(actual, strict=False)
    assert isinstance(back, StructureMessage)
    (refusal,) = back.refused
    assert refusal.urn.endswith("MetadataConstraint=AG:MC(1.0)")
    assert "Allowed only" in refusal.reason
    assert list(back.metadata_constraints) == []


@pytest.mark.parametrize("version", ["3.0", "3.1"])
def test_3_x_refuses_what_its_attachment_cannot_name(version: str):
    constraint = _constraint(sl.MetadataConstraintAttachment(simple_data_sources=("https://example.org/m.xml",)))
    if version == "3.0":
        assert parse(serialize(StructureMessage(metadata_constraints=[constraint]), version="3.0")) is not None
        return
    with pytest.raises(ValidationError, match="simple_data_sources"):
        serialize(StructureMessage(metadata_constraints=[constraint]), version="3.1")


def test_sdmx_json_reads_back_what_it_writes():
    flow = _flow(_msd(layered=False))
    constraint = _constraint(_on_flow(flow), _region("FREQ", "A"), _region("FREQ", "M", include=False))
    back = parse(serialize(StructureMessage(metadata_constraints=[constraint]), version="json"))
    assert isinstance(back, StructureMessage)
    (read,) = back.metadata_constraints
    assert (read.attachment.metadataflows[0].urn, read.regions) == (flow.urn, constraint.regions)


def test_sdmx_json_refuses_what_its_2_1_cannot_attach_to():
    constraint = _constraint(sl.MetadataConstraintAttachment(simple_data_sources=("https://example.org/m.xml",)))
    with pytest.raises(ValidationError, match="simple_data_sources"):
        serialize(StructureMessage(metadata_constraints=[constraint]), version="json")


def test_a_read_into_a_store_keeps_a_metadata_constraint():
    flow = _flow(_msd(layered=False))
    constraint = _constraint(_on_flow(flow), _region("FREQ", "A"), _region("FREQ", "M", include=False))
    msg = StructureMessage(
        metadata_structures=[_msd(layered=False)], metadataflows=[flow], metadata_constraints=[constraint]
    )
    data = serialize(msg, version="3.0", validate=False)
    with sl.LocalRegistry(":memory:") as reg:
        back = parse(data, registry=reg, strict=False)
        assert isinstance(back, StructureMessage)
        assert back.refused == ()
        assert reg.get(constraint.urn) == constraint


def test_the_query_language_reaches_a_stored_metadata_constraint():
    flow = _flow(_msd(layered=False))
    constraint = _constraint(_on_flow(flow), _region("FREQ", "A"), _region("FREQ", "M", include=False))
    q = sl.q
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all([_msd(layered=False), flow, constraint])
        assert reg.query(q.metadataflow.metadata_constraints).ids() == ["MC"]
        assert reg.query(q.metadata_constraint.metadataflows).ids() == [flow.id]
        excluded = q.metadata_target_region.values
        assert reg.query(q.metadata_constraint).filter(
            q.metadata_constraint.target_regions.values.value == "M"
        ).ids() == ["MC"]
        regions = (
            reg.query(q.metadata_target_region)
            .filter(excluded.value == "M")
            .select(q.metadata_target_region.is_included)
        )
        assert regions.collect()["is_included"].to_list() == [False]


def test_sdmx_json_2_0_reads_what_2_1_removed():
    """SDMX-JSON 2.0 attaches to metadata sets and data sources, which 2.1 removed; each is read, as is an exclusion."""
    metadata_set = sl.Ref[object].unresolved(
        sl.SdmxUrn.parse("urn:sdmx:org.sdmx.infomodel.metadatastructure.MetadataSet=AG:MDS(1.0.0)")
    )
    region = MetadataTargetRegion(
        components=(ComponentValueSet(component_id="FREQ", values=["A"], include=False),),
    )
    for attachment in (
        sl.MetadataConstraintAttachment(metadata_sets=(metadata_set,)),
        sl.MetadataConstraintAttachment(simple_data_sources=("https://example.org/m.xml",)),
        sl.MetadataConstraintAttachment(
            metadata_structures=(sl.Ref.to(_msd(layered=False)),),
            queryable_data_sources=(
                sl.model.QueryableDataSource(
                    data_url="https://example.org/rest", is_rest_datasource=True, is_web_service_datasource=False
                ),
            ),
        ),
    ):
        constraint = _constraint(attachment, region)
        written = serialize(StructureMessage(metadata_constraints=[constraint]), version="json", validate=False)
        back = parse(written)
        assert isinstance(back, StructureMessage)
        (read,) = back.metadata_constraints
        assert read.attachment.alternatives == attachment.alternatives
        assert read.attachment.queryable_data_sources == attachment.queryable_data_sources
        assert read.regions == constraint.regions


def test_key_value_holds_both_region_kinds_and_a_filter_keeps_the_cube_regions():
    """A target region's values share `region_key_value` with a cube region's; the upgrade note's filter splits them."""
    flow = _flow(_msd(layered=False))
    metadata = _constraint(_on_flow(flow), _region("FREQ", "A"))
    data = sl.DataConstraint(
        id="DC",
        maintainer="AG",
        name={"en": "dc"},
        regions=[sl.CubeRegion(keys=[sl.KeyValue(dimension_id="FREQ", values=["Q"])])],
    )
    q = sl.q
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all([_msd(layered=False), flow, metadata, data])
        everything = reg.query(q.key_value).select(q.key_value.value).collect()["value"].to_list()
        cube = reg.query(q.key_value).filter(q.key_value.region.is_included.is_not_null())
        assert sorted(everything) == ["A", "Q"]
        assert cube.select(q.key_value.value).collect()["value"].to_list() == ["Q"]
