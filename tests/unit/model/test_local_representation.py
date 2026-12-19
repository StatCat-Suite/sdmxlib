"""A component's own representation, and the one in effect that falls back to its concept's."""

import attrs
import duckdb
import pytest

import sdmxlib as sl
from tests.support.roundtrip import as_structure

pytestmark = pytest.mark.unit

_CORE = sl.Facet(type="String", max_length=8)
_OWN = sl.Facet(type="Integer")


def _concepts(core: sl.Facet | None = _CORE) -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        name={"en": "concepts"},
        concepts=[
            sl.Concept(id="D", name={"en": "d"}, core_representation=core),
            sl.Concept(id="OBS_VALUE", name={"en": "value"}),
        ],
    )


def _dsd(concepts: sl.ConceptScheme, own: sl.Facet | None = None) -> sl.DataStructure:
    return sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        name={"en": "dsd"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=own)],
        measures=[sl.Measure(id="OBS_VALUE", concept=concepts.ref_to("OBS_VALUE"))],
    )


def _held(artefact: object) -> sl.DataStructure:
    assert isinstance(artefact, sl.DataStructure)
    return artefact


def test_a_component_with_none_of_its_own_takes_its_concepts():
    dimension = _dsd(_concepts()).dimensions["D"]
    assert dimension.local_representation is None
    assert dimension.representation == _CORE


def test_a_components_own_representation_is_the_one_in_effect():
    dimension = _dsd(_concepts(), own=_OWN).dimensions["D"]
    assert (dimension.local_representation, dimension.representation) == (_OWN, _OWN)


def test_a_concept_that_cannot_be_found_gives_none():
    concept = sl.Ref[sl.Concept].unresolved(sl.Concept.parse_urn(str(_concepts().ref_to("D").urn)))
    dimension = sl.Dimension(id="D", concept=concept)
    assert (dimension.local_representation, dimension.representation) == (None, None)


def test_the_concepts_representation_is_read_when_asked():
    """A component reads its concept's representation on each access, so a later change shows."""
    concepts = _concepts()
    reg = sl.InMemoryRegistry()
    reg.add_all([concepts, _dsd(concepts)])
    dimension = _held(reg.get(_dsd(concepts).urn)).dimensions["D"]
    assert dimension.representation == _CORE
    reg.add(_concepts(core=_OWN))
    assert dimension.representation == _OWN


def test_equality_does_not_depend_on_the_concept():
    """Two components that state the same are equal, whether or not their concepts resolve."""
    found = _dsd(_concepts()).dimensions["D"]
    unfound = sl.Dimension(
        id="D", concept=sl.Ref[sl.Concept].unresolved(sl.Concept.parse_urn(str(_concepts().ref_to("D").urn)))
    )
    assert found.representation != unfound.representation
    assert found == unfound


@pytest.mark.parametrize("version", ["2.1", "3.0", "3.1"])
def test_a_component_that_takes_its_concepts_is_written_without_one(version: str):
    concepts = _concepts()
    message = sl.StructureMessage(concept_schemes=[concepts], data_structures=[_dsd(concepts)])
    (back,) = as_structure(sl.parse(sl.to_xml(message, version=version))).data_structures
    assert back.dimensions["D"].local_representation is None
    assert b"LocalRepresentation" not in sl.to_xml(attrs.evolve(message, concept_schemes=[]), version=version)


def test_the_store_holds_the_representation_in_effect_and_rebuilds_the_components_own(tmp_path):
    """The columns hold the concept's representation, so a query sees it; the component reads back with none."""
    concepts = _concepts()
    dsd = _dsd(concepts)
    with sl.LocalRegistry(tmp_path / "store.duckdb") as reg:
        reg.add_all([concepts, dsd])
        back = _held(reg.get(dsd.urn)).dimensions["D"]
        assert (back.local_representation, back.representation) == (None, _CORE)
    with duckdb.connect(str(tmp_path / "store.duckdb"), read_only=True) as conn:
        row = conn.execute(
            "SELECT text_type, max_length, representation_is_local FROM sdmx.dsd_component WHERE component_id = 'D'"
        ).fetchone()
    assert row == ("String", 8, False)


def test_the_store_keeps_a_components_own_representation_as_its_own(tmp_path):
    concepts = _concepts()
    dsd = _dsd(concepts, own=_OWN)
    with sl.LocalRegistry(tmp_path / "store.duckdb") as reg:
        reg.add_all([concepts, dsd])
        assert _held(reg.get(dsd.urn)).dimensions["D"].local_representation == _OWN
