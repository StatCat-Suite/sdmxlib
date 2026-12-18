"""Reading into a registry: `parse`, the per-format readers, `sl.read` and `RestRegistry.load`."""

from pathlib import Path

import pytest

import sdmxlib as sl
from sdmxlib.formats import parse
from sdmxlib.formats.sdmx_json.reader import read as read_json
from sdmxlib.formats.sdmx_ml21.reader import read as read_21
from sdmxlib.formats.sdmx_ml30.reader import read as read_30
from sdmxlib.local import LocalRegistry
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.hierarchy import HierarchicalCodelist
from sdmxlib.model.in_memory_registry import InMemoryRegistry
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref
from tests.support.repo import ROOT
from tests.support.roundtrip import as_structure

pytestmark = pytest.mark.unit

_ML21 = Path(__file__).parent.parent / "fixtures" / "sdmx_ml21"
_ML30 = Path(__file__).parent.parent / "fixtures" / "sdmx_ml30"
_JSON = Path(__file__).parent.parent / "fixtures" / "sdmx_json"


# ── Without registry — existing behaviour unchanged ───────────────────────────


def test_parse_without_registry_unchanged():
    data = (_ML21 / "minimal.xml").read_bytes()
    msg = as_structure(parse(data))
    assert msg.codelists


# ── as_structure(parse()) with registry — SDMX-ML 2.1 ──────────────────────────────────────


def test_parse_21_interns_codelists():
    data = (_ML21 / "minimal.xml").read_bytes()
    reg = InMemoryRegistry()
    msg = as_structure(parse(data, registry=reg))
    assert len(reg.get_all(Codelist)) == len(msg.codelists)


def test_parse_21_artefacts_queryable_by_urn():
    data = (_ML21 / "minimal.xml").read_bytes()
    reg = InMemoryRegistry()
    msg = as_structure(parse(data, registry=reg))
    for cl in msg.codelists:
        urn = Codelist.urn_for(agency=cl.agency_id, id=cl.id, version=cl.version)
        assert reg.get(urn) is cl


def test_parse_21_ref_on_the_stored_artefact_is_bound_to_the_registry():
    """After parse with registry, the registry's copy references through the registry (#492).

    Its references were interned into canonical `Ref`s; a `Ref` is frozen now,
    and `add` stores a copy whose references look their targets up in it.
    """
    data = (_ML21 / "complete.xml").read_bytes()
    reg = InMemoryRegistry()
    msg = as_structure(parse(data, registry=reg))
    dsds = msg.data_structures
    assert dsds, "the fixture lost its DataStructure"
    stored = reg.get(dsds[0].urn)
    assert stored is not None
    representations = [dim.representation for dim in stored.dimensions if isinstance(dim.representation, Ref)]
    assert representations, "the fixture's DSD enumerates no dimension, so this checks nothing"
    for representation in representations:
        assert representation == reg.ref(representation.urn)
        assert representation.resolved == reg.ref(representation.urn).resolved
        if representation.resolved:
            assert representation() is reg.ref(representation.urn)()


def test_parse_21_cross_message_resolution():
    """Codelist parsed first → DSD parsed second → refs resolve automatically."""
    cl_data = (_ML21 / "minimal.xml").read_bytes()
    dsd_data = (_ML21 / "complete.xml").read_bytes()
    reg = InMemoryRegistry()

    cl_msg = as_structure(parse(cl_data, registry=reg))
    assert cl_msg.codelists, "minimal.xml lost its Codelist"

    dsd_msg = as_structure(parse(dsd_data, registry=reg))
    assert dsd_msg.data_structures, "complete.xml lost its DataStructure"

    # Any dimension whose codelist was in the first message should now be resolved
    dsd = dsd_msg.data_structures[0]
    cl_ids = {cl.id for cl in cl_msg.codelists}
    for dim in dsd.dimensions:
        if isinstance(dim.representation, Ref) and dim.representation.id in cl_ids:
            assert isinstance(dim.representation, Ref)
            assert dim.representation.resolved


# ── read_21() directly ────────────────────────────────────────────────────────


def test_read_21_without_registry():
    data = (_ML21 / "minimal.xml").read_bytes()
    msg = read_21(data)
    assert msg.codelists


def test_read_21_with_registry():
    data = (_ML21 / "minimal.xml").read_bytes()
    reg = InMemoryRegistry()
    msg = read_21(data, registry=reg)
    assert len(reg) == len(msg.all_artefacts())


# ── SDMX-ML 3.0 ───────────────────────────────────────────────────────────────


def test_read_30_with_registry():
    fixtures = list((_ML30).glob("*.xml"))
    assert fixtures, "the SDMX-ML 3.0 fixture directory is empty"
    reg = InMemoryRegistry()
    msg = read_30(fixtures[0].read_bytes(), registry=reg)
    assert len(reg) == len(msg.all_artefacts())


# ── SDMX-JSON ─────────────────────────────────────────────────────────────────


def test_read_json_with_registry():
    data = (_JSON / "minimal.json").read_bytes()
    reg = InMemoryRegistry()
    msg = read_json(data, registry=reg)
    assert len(reg) == len(msg.all_artefacts())


def test_parse_auto_detect_json_with_registry():
    data = (_JSON / "minimal.json").read_bytes()
    reg = InMemoryRegistry()
    msg = as_structure(parse(data, registry=reg))
    assert len(reg) == len(msg.all_artefacts())


def test_a_2_1_message_with_a_hierarchy_ingests() -> None:
    """The shape that had no test, and broke without one (#395).

    SDMX-ML 2.1 has no way to write a `<str:Hierarchy>` except inside a
    `<str:HierarchicalCodelist>`, so *every* 2.1 document carrying a hierarchy
    carries the container too. Nothing here parsed one into a registry, so:

    - before #394 the container was **dropped silently** — its name, which
      #239 added it to preserve, vanished on ingest;
    - #394 turned that into a refusal, which broke ingest for the whole
      document;
    - #395 stores it, and both problems go.

    A fixture rather than a hand-built message, because the point is the
    document shape a real 2.1 producer emits.
    """
    xml = (ROOT / "tests/fixtures/sdmx_ml21/with_hierarchy.xml").read_bytes()
    with LocalRegistry(":memory:") as reg:
        msg = as_structure(parse(xml, registry=reg))
        stored = dict(reg.connection.execute("SELECT artefact_type, count(*) FROM sdmx.artefact GROUP BY 1").fetchall())

    assert stored.get("HierarchicalCodelist") == 1, f"the container was not stored: {stored}"
    assert stored.get("Hierarchy") == 1, "and neither was its member lost"
    assert any(type(a).__name__ == "HierarchicalCodelist" for a in msg.all_artefacts())


def test_the_container_round_trips_with_its_own_name() -> None:
    """#239's case, now surviving storage as well as parsing.

    A codelist named "Geographic hierarchy" containing a hierarchy named
    "Canada → provinces → cities" used to come back with only the second.
    """
    xml = (ROOT / "tests/fixtures/sdmx_ml21/with_hierarchy.xml").read_bytes()
    with LocalRegistry(":memory:") as reg:
        msg = as_structure(parse(xml, registry=reg))
        original = next(a for a in msg.all_artefacts() if isinstance(a, HierarchicalCodelist))
        back = reg.get(original.urn)

    assert isinstance(back, HierarchicalCodelist)
    assert back.name == original.name, "the container's own name"
    assert [str(r.urn) for r in back.hierarchies] == [str(r.urn) for r in original.hierarchies]


# ── as_structure(sl.read()) — basic usage ───────────────────────────────────────────────────


def test_read_from_path_object():
    msg = as_structure(sl.read(_ML21 / "minimal.xml"))
    assert isinstance(msg, StructureMessage)
    assert msg.codelists


def test_read_from_str_path():
    msg = as_structure(sl.read(str(_ML21 / "minimal.xml")))
    assert isinstance(msg, StructureMessage)
    assert msg.codelists


def test_read_from_bytes():
    data = (_ML21 / "minimal.xml").read_bytes()
    msg = as_structure(sl.read(data))
    assert isinstance(msg, StructureMessage)
    assert msg.codelists


def test_read_returns_structure_message():
    msg = as_structure(sl.read(_ML21 / "complete.xml"))
    assert isinstance(msg, StructureMessage)


# ── sl.read() with registry — order of reading ──────────────────────────────


def test_read_order_independent_resolution():
    """DSD loaded first, codelists second — Refs still resolve."""
    reg = sl.InMemoryRegistry()
    dsd_msg = as_structure(sl.read(_ML21 / "complete.xml", registry=reg))
    assert dsd_msg.data_structures, "complete.xml lost its DataStructure"

    cl_msg = as_structure(sl.read(_ML21 / "minimal.xml", registry=reg))
    assert cl_msg.codelists, "minimal.xml lost its Codelist"

    cl_ids = {cl.id for cl in cl_msg.codelists}
    dsd = dsd_msg.data_structures[0]
    for dim in dsd.dimensions:
        if isinstance(dim.representation, sl.Ref) and dim.representation.id in cl_ids:
            assert isinstance(dim.representation, Ref)
            assert dim.representation.resolved


# ── as_structure(sl.read()) — SDMX-ML 3.0 ───────────────────────────────────────────────────


def test_read_ml30_from_path():
    fixtures = list(_ML30.glob("*.xml"))
    assert fixtures, "the SDMX-ML 3.0 fixture directory is empty"
    msg = as_structure(sl.read(fixtures[0]))
    assert isinstance(msg, StructureMessage)


def test_read_ml30_with_registry():
    fixtures = list(_ML30.glob("*.xml"))
    assert fixtures, "the SDMX-ML 3.0 fixture directory is empty"
    reg = sl.InMemoryRegistry()
    msg = as_structure(sl.read(fixtures[0], registry=reg))
    assert len(reg) == len(msg.all_artefacts())


# ── RestRegistry.load() ───────────────────────────────────────────────────────
# Use a dummy URL — httpx2.Client is lazy and doesn't connect until a request is made.

_DUMMY = "http://localhost:9999/sdmx/v2"


def test_rest_registry_load_returns_message():
    """RestRegistry.load() returns a StructureMessage."""
    with sl.RestRegistry(_DUMMY) as reg:
        msg = reg.load(_ML21 / "minimal.xml")
    assert isinstance(msg, StructureMessage)
    assert msg.codelists


def test_rest_registry_load_populates_registry():
    """Loaded artefacts are accessible via the public .registry property."""
    with sl.RestRegistry(_DUMMY) as reg:
        msg = reg.load(_ML21 / "minimal.xml")
        assert len(reg.registry) == len(msg.all_artefacts())


def test_rest_registry_load_artefacts_resolvable():
    """Artefacts loaded from file are reachable by URN in the domain registry."""
    with sl.RestRegistry(_DUMMY) as reg:
        msg = reg.load(_ML21 / "minimal.xml")
        for cl in msg.codelists:
            urn = Codelist.urn_for(agency=cl.agency_id, id=cl.id, version=cl.version)
            assert reg.registry.get(urn) is cl


def test_rest_registry_load_from_bytes():
    """RestRegistry.load() also accepts raw bytes."""
    data = (_ML21 / "minimal.xml").read_bytes()
    with sl.RestRegistry(_DUMMY) as reg:
        msg = reg.load(data)
    assert msg.codelists


def test_rest_registry_load_str_path(tmp_path: Path) -> None:
    """RestRegistry.load() accepts a str path."""
    xml = (_ML21 / "minimal.xml").read_bytes()
    file = tmp_path / "artefacts.xml"
    file.write_bytes(xml)
    with sl.RestRegistry(_DUMMY) as reg:
        msg = reg.load(str(file))
    assert msg.codelists
