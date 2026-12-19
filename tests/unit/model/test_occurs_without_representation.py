"""Occurrence bounds on a component or concept with no representation.

SDMX-ML 3.x and SDMX-JSON 2.0 write ``minOccurs`` and ``maxOccurs`` on the
representation, which must hold a text format or an enumeration. A component
or concept with no representation has nowhere to carry them, so the writers
drop them and `unrepresentable` declares the loss.
"""

import pytest
from attrs import evolve

import sdmxlib as sl
from sdmxlib.formats.gaps import unrepresentable
from sdmxlib.model.concept import ConceptScheme
from sdmxlib.model.datastructure import DataStructure

pytestmark = pytest.mark.unit

_TARGETS = ("3.0", "3.1", "json")
_TEXT = sl.Facet(type=sl.DataType.String)


def _message(*, represented: bool) -> sl.StructureMessage:
    representation = _TEXT if represented else None
    cs = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        name={"en": "c"},
        concepts=[
            sl.Concept(id="D", name={"en": "D"}),
            sl.Concept(id="A", name={"en": "A"}),
            sl.Concept(id="O", name={"en": "O"}, min_occurs=0, max_occurs=None, core_representation=representation),
        ],
    )
    cl = sl.Codelist(
        id="CL", maintainer="AG", version="1.0", name={"en": "c"}, codes=[sl.Code(id="X", name={"en": "x"})]
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=cs.ref_to("D"), local_representation=sl.Ref.to(cl))],
        attributes=[
            sl.Attribute(
                id="A",
                concept=cs.ref_to("A"),
                attachment=sl.AttachmentLevel.SERIES,
                related_dimensions=["D"],
                min_occurs=0,
                max_occurs=None,
                local_representation=representation,
            )
        ],
        measures=[sl.Measure(id="O", concept=cs.ref_to("O"), max_occurs=3, local_representation=representation)],
    )
    return sl.StructureMessage(concept_schemes=[cs], codelists=[cl], data_structures=[dsd])


def _gaps(msg: sl.StructureMessage, target: str) -> set[str]:
    return {gap.field for artefact in msg.all_artefacts() for gap in unrepresentable(artefact, target)}


_DECLARED = {
    "concepts[].min_occurs",
    "concepts[].max_occurs",
    "attributes[].min_occurs",
    "attributes[].max_occurs",
    "measures[].max_occurs",
}


@pytest.mark.parametrize("target", _TARGETS)
def test_bounds_without_a_representation_are_declared(target: str) -> None:
    assert _gaps(_message(represented=False), target) == _DECLARED


@pytest.mark.parametrize("target", _TARGETS)
def test_bounds_with_a_representation_are_not(target: str) -> None:
    assert _gaps(_message(represented=True), target) == set()


@pytest.mark.parametrize("target", _TARGETS)
def test_the_default_bounds_without_a_representation_are_not(target: str) -> None:
    msg = _message(represented=False)
    dsd = msg.data_structures["AG:DSD"]
    cs = msg.concept_schemes["AG:CS"]
    plain = sl.StructureMessage(
        concept_schemes=[evolve(cs, concepts=[evolve(c, min_occurs=1, max_occurs=1) for c in cs.concepts])],
        codelists=list(msg.codelists),
        data_structures=[
            evolve(
                dsd,
                attributes=[evolve(a, min_occurs=1, max_occurs=1) for a in dsd.attributes],
                measures=[evolve(m, min_occurs=1, max_occurs=1) for m in dsd.measures],
            )
        ],
    )
    assert _gaps(plain, target) == set()


def _written(msg: sl.StructureMessage, target: str) -> tuple[ConceptScheme, DataStructure]:
    body = sl.to_json(msg) if target == "json" else sl.to_xml(msg, version=target)
    back = sl.read(body)
    assert isinstance(back, sl.StructureMessage)
    return back.concept_schemes["AG:CS"], back.data_structures["AG:DSD"]


def _bounds(cs: ConceptScheme, dsd: DataStructure) -> list[tuple[int, int | None]]:
    concept = cs.concepts["O"]
    attribute = dsd.attributes["A"]
    measure = dsd.measures["O"]
    return [
        (concept.min_occurs, concept.max_occurs),
        (attribute.min_occurs, attribute.max_occurs),
        (measure.min_occurs, measure.max_occurs),
    ]


@pytest.mark.parametrize("target", _TARGETS)
def test_the_declared_bounds_are_the_ones_the_writer_drops(target: str) -> None:
    """The declaration states a real loss; a writer that learns to keep the bounds fails here."""
    assert _bounds(*_written(_message(represented=False), target)) == [(1, 1), (1, 1), (1, 1)]


@pytest.mark.parametrize("target", _TARGETS)
def test_a_representation_carries_the_bounds(target: str) -> None:
    assert _bounds(*_written(_message(represented=True), target)) == [(0, None), (0, None), (1, 3)]
