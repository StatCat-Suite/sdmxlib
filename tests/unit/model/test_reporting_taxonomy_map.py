"""`ReportingTaxonomyMap`: read and written in every format, stored and queried (GH-24).

SDMX-ML 2.1 holds one inside a StructureSet, SDMX-ML 3.0 and 3.1 in a
`ReportingTaxonomyMaps` container, and SDMX-JSON in `reportingTaxonomyMaps`;
its pairs are `ReportingCategoryMap` in 2.1 and an `ItemMap` elsewhere. Its
ends are reporting taxonomies, and the query reaches their categories.
"""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.formats import parse, serialize
from sdmxlib.model.mapping import CategorySchemeMap, ItemMap, ReportingTaxonomyMap
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref
from sdmxlib.query.accessors import q
from tests.support.json_schema import assert_valid_sdmx_json, compile_json_schema
from tests.support.narrow import present
from tests.support.roundtrip import as_structure, structure_schema
from tests.support.xsd import assert_valid_sdmx_ml

pytestmark = pytest.mark.unit


def _taxonomy(taxonomy_id: str, category_id: str) -> sl.ReportingTaxonomy:
    return sl.ReportingTaxonomy(
        id=taxonomy_id,
        maintainer="AG",
        name={"en": taxonomy_id},
        categories=[sl.ReportingCategory(id=category_id, name={"en": category_id})],
    )


_OLD = _taxonomy("RT_OLD", "BOP")
_NEW = _taxonomy("RT_NEW", "BALANCE")
_MAP = ReportingTaxonomyMap(
    id="RTM",
    maintainer="AG",
    name={"en": "old report to new"},
    source=Ref.to(_OLD),
    target=Ref.to(_NEW),
    maps=(ItemMap(source_id="BOP", target_id="BALANCE"),),
)


def _message() -> StructureMessage:
    return StructureMessage(reporting_taxonomies=[_OLD, _NEW], reporting_taxonomy_maps=[_MAP])


@pytest.mark.parametrize("version", ["2.1", "3.0", "3.1", "json"])
def test_every_format_reads_back_the_map_it_wrote(version: str) -> None:
    written = serialize(_message(), version=version)
    if version == "json":
        for schema in ("2.0", "2.1"):
            assert_valid_sdmx_json(written, compile_json_schema("structure", schema))
    else:
        assert_valid_sdmx_ml(written, structure_schema(version))
    back = as_structure(parse(written))
    assert (back.refused, back.lost) == ((), ())
    (rtm,) = back.reporting_taxonomy_maps
    assert attrs.evolve(rtm, source=None, target=None) == attrs.evolve(_MAP, source=None, target=None)
    assert (present(rtm.source).urn, present(rtm.target).urn) == (_OLD.urn, _NEW.urn)


def test_2_1_names_it_for_its_structure_set() -> None:
    """2.1 names it `<map>@<set>` inside a declared set, as every 2.1 map, and its pairs `ReportingCategoryMap`."""
    in_set = attrs.evolve(_MAP, id="RTM@SS")
    structure_set = sl.StructureSet(id="SS", maintainer="AG", name={"en": "set"}, maps=(Ref.to(in_set),))
    msg = StructureMessage(
        reporting_taxonomies=[_OLD, _NEW], reporting_taxonomy_maps=[in_set], structure_sets=[structure_set]
    )
    written = serialize(msg, version="2.1")
    assert b'<str:ReportingTaxonomyMap id="RTM"' in written
    assert b"<str:ReportingCategoryMap>" in written
    (back,) = as_structure(parse(written)).reporting_taxonomy_maps
    assert back.id == "RTM@SS"


def test_the_store_holds_it_and_the_query_reaches_its_ends_categories() -> None:
    """Stored beside a category scheme map, which shares `item_map`: each keeps its own pairs."""
    category_map = CategorySchemeMap(
        id="CSM",
        maintainer="AG",
        name={"en": "categories"},
        source=Ref[object].unresolved(sl.CategoryScheme.urn_for(agency="AG", id="CS", version="1.0")),
        target=Ref[object].unresolved(sl.CategoryScheme.urn_for(agency="AG", id="CS", version="1.0")),
        maps=(ItemMap(source_id="X", target_id="Y"), ItemMap(source_id="Z", target_id="W")),
    )
    rtm = q.reporting_taxonomy_map
    with sl.LocalRegistry(":memory:") as reg:
        reg.add_all([_OLD, _NEW, _MAP, category_map])
        assert reg.get(_MAP.urn) == _MAP
        frame = (
            reg.query(rtm)
            .select(
                rtm.id,
                source=rtm.source.id,
                target=rtm.target.id,
                pairs=rtm.item_maps.count(),
                targets=rtm.target.categories.id.list(),
            )
            .collect()
        )
        assert frame.to_dicts() == [
            {"id": "RTM", "source": "RT_OLD", "target": "RT_NEW", "pairs": 1, "targets": ["BALANCE"]}
        ]
