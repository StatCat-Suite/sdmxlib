"""``fmr.repeated-concept``: a metadata structure FMR refuses for two top-level attributes with one concept id."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Target, plan
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _concepts() -> list[sl.ConceptScheme]:
    return [
        sl.ConceptScheme(
            id=id_,
            maintainer="ESTAT",
            version="1.0.0",
            name={"en": "cs"},
            concepts=[sl.Concept(id="C", name={"en": "c"})],
        )
        for id_ in ("CS_ONE", "CS_TWO")
    ]


def _attribute(
    id_: str, scheme: sl.ConceptScheme, children: list[MetadataAttribute] | None = None
) -> MetadataAttribute:
    return MetadataAttribute(id=id_, concept=scheme.ref_to("C"), max_occurs=1, children=children or [])


def _repeating_msd() -> MetadataStructure:
    one, two = _concepts()
    return MetadataStructure(
        id="MSD",
        maintainer="ESTAT",
        version="1.0.0",
        name={"en": "msd"},
        attributes=[_attribute("A1", one), _attribute("A2", two)],
    )


def test_two_top_level_metadata_attributes_with_one_concept_id_ask_what_to_do():
    msd = _repeating_msd()
    found = plan(sl.StructureMessage.containing(*_concepts(), msd), target=_FMR)
    (question,) = [q for q in found.questions if q.rule == "fmr.repeated-concept"]
    assert question.urn == str(msd.urn)
    assert "(C: A1 and A2)" in question.question
    assert [option.id for option in question.options] == ["omit", "keep"]
    assert question.recommended is None
    kept = found.apply({question.key: "keep"}).expected[str(msd.urn)]
    assert (kept.verdict, kept.rule) == ("refused", "fmr.repeated-concept")
    assert str(msd.urn) not in found.apply({question.key: "omit"}).expected


def test_nested_metadata_attributes_may_repeat_a_concept():
    one, _ = _concepts()
    msd = attrs.evolve(
        _repeating_msd(), attributes=[_attribute("A1", one, [_attribute("A2", one), _attribute("A3", one)])]
    )
    found = plan(sl.StructureMessage.containing(*_concepts(), msd), target=_FMR)
    assert [q for q in found.questions if q.rule == "fmr.repeated-concept"] == []


def test_a_target_with_no_fmr_registry_asks_nothing_of_a_repeated_concept():
    found = plan(sl.StructureMessage.containing(*_concepts(), _repeating_msd()), target=Target(version="3.0"))
    assert [q for q in found.questions if q.rule == "fmr.repeated-concept"] == []
