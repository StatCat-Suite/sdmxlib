"""An artefact as a target's format carries it, and the predictions that start from it."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Target, plan
from sdmxlib.migration._written import serialized, written
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure, MetadataTarget, TargetObject
from sdmxlib.model.representation import Facet

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")
_URN = "urn:sdmx:org.sdmx.infomodel.metadatastructure.MetadataStructure=ESTAT:MSD(1.0.0)"
_HELD = ("urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ESTAT",)


def _concepts() -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="ESTAT",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id=id_, name={"en": id_}) for id_ in ("TOP", "MONO", "BARE", "NONE")],
    )


def _msd() -> MetadataStructure:
    """A parent with three children: a monolingual String with a length, a bare String, and no representation."""
    concepts = _concepts()
    children = [
        MetadataAttribute(
            id="MONO",
            concept=concepts.ref_to("MONO"),
            local_representation=Facet(type="String", max_length=10, is_multilingual=False),
            max_occurs=1,
        ),
        MetadataAttribute(
            id="BARE", concept=concepts.ref_to("BARE"), local_representation=Facet(type="String"), max_occurs=1
        ),
        MetadataAttribute(id="NONE", concept=concepts.ref_to("NONE"), min_occurs=0, max_occurs=None),
    ]
    top = MetadataAttribute(
        id="TOP",
        concept=concepts.ref_to("TOP"),
        local_representation=Facet(type="String", max_length=10, is_multilingual=True),
        max_occurs=1,
        children=children,
    )
    target = MetadataTarget(
        id="T", target_objects=[TargetObject(id="F", kind="IdentifiableObjectTarget", object_type="Dataflow")]
    )
    return MetadataStructure(
        id="MSD", maintainer="ESTAT", version="1.0.0", name={"en": "msd"}, attributes=[top], targets=(target,)
    )


def _as_fmr_serves(msd: MetadataStructure) -> MetadataStructure:
    """*msd* as FMR 12.5.0 serves the three children: multilingual, with no text format, and required."""
    top = msd.attributes["TOP"]
    mono, bare, none = top.children
    served = [
        attrs.evolve(mono, local_representation=Facet(type="String", max_length=10, is_multilingual=True)),
        attrs.evolve(bare, local_representation=None),
        attrs.evolve(none, min_occurs=1),
    ]
    return attrs.evolve(msd, attributes=[attrs.evolve(top, children=served)])


def test_an_artefact_is_written_without_what_the_format_has_no_place_for():
    msd = _msd()
    found = written(msd, _FMR)
    assert isinstance(found, MetadataStructure)
    assert (len(msd.targets), len(found.targets)) == (1, 0)
    assert sl.diff(msd, found, ids=True) == {"MetadataStructure.targets (length)": "1 → 0"}


def test_an_artefact_of_a_class_the_format_lacks_is_written_as_none():
    structure_set = sl.StructureSet(id="SS", maintainer="ESTAT", version="1.0.0", name={"en": "ss"})
    assert written(structure_set, Target(version="3.0")) is None


def test_a_message_is_serialized_with_the_stated_defaults_of_its_target():
    message = sl.StructureMessage.containing(_concepts(), _msd())
    assert serialized(message, _FMR).count(b'maxOccurs="1"') == 3
    plain = serialized(message, Target(version="3.0"))
    assert (plain.count(b'maxOccurs="1"'), plain.count(b'MetadataAttribute id="MONO"')) == (0, 1)


def test_the_result_carries_its_target_and_gives_each_artefact_as_written():
    applied = plan(sl.StructureMessage.containing(_concepts(), _msd()), target=_FMR).apply()
    assert applied.target is _FMR
    in_message = applied.message.metadata_structures["ESTAT:MSD"]
    found = applied.written(_URN)
    assert isinstance(found, MetadataStructure)
    assert (len(in_message.targets), len(found.targets)) == (1, 0)
    assert applied.written(sl.SdmxUrn.parse(_URN)) == found


def test_written_refuses_a_urn_the_message_does_not_hold():
    applied = plan(sl.StructureMessage.containing(_concepts(), _msd()), target=_FMR).apply()
    with pytest.raises(ValueError, match=r"MSD_OTHER\(1\.0\.0\): the message holds no such artefact"):
        applied.written(_URN.replace("MSD(", "MSD_OTHER("))


def test_a_read_back_change_on_a_child_metadata_attribute_names_it_through_its_parent():
    applied = plan(sl.StructureMessage.containing(_concepts(), _msd()), target=_FMR).apply()
    changes = {change.path: change.rule for change in applied.expected[_URN].read_back}
    assert changes == {
        "attributes[TOP].children[MONO].local_representation.is_multilingual": "fmr.monolingual",
        "attributes[TOP].children[BARE].local_representation": "fmr.bare-text-format",
        "attributes[TOP].children[NONE].min_occurs": "fmr.min-occurs",
    }


def test_the_read_back_changes_cover_every_difference_from_what_fmr_serves():
    applied = plan(sl.StructureMessage.containing(_concepts(), _msd()), target=_FMR).apply()
    sent = applied.written(_URN)
    assert isinstance(sent, MetadataStructure)
    differences = sl.diff(sent, _as_fmr_serves(sent), ids=True)
    assert len(differences) == 3
    assert [path for path in differences if not applied.expected[_URN].covers(path)] == []


def test_append_takes_a_held_metadata_structure_as_unchanged_whatever_the_format_leaves_out():
    """The comparison starts from the artefact written, which has no 2.1 targets, as the held one has none."""
    concepts = _concepts()
    applied = plan(sl.StructureMessage.containing(concepts, _msd()), target=_FMR).apply()
    sent = applied.written(_URN)
    assert isinstance(sent, MetadataStructure)
    held = _as_fmr_serves(sent)
    found = applied.expected_for(action="append", held=[concepts, held, *_HELD])[_URN]
    assert (found.verdict, found.rule, found.reason) == ("unchanged", None, "FMR holds it as it is sent")
    assert found.read_back == applied.expected[_URN].read_back
    # The message's own artefact differs from the held one by its targets.
    assert "MetadataStructure.targets (length)" in sl.diff(
        applied.message.metadata_structures["ESTAT:MSD"], held, ids=True
    )


def test_append_refuses_a_held_metadata_structure_that_differs_beyond_the_read_back():
    concepts = _concepts()
    applied = plan(sl.StructureMessage.containing(concepts, _msd()), target=_FMR).apply()
    sent = applied.written(_URN)
    assert isinstance(sent, MetadataStructure)
    held = attrs.evolve(_as_fmr_serves(sent), name={"en": "another name"})
    found = applied.expected_for(action="append", held=[concepts, held, *_HELD])[_URN]
    assert (found.verdict, found.rule) == ("refused", "fmr.append-held")
    assert found.reason == (
        "FMR holds it with other content, at MetadataStructure.name (text), and under append refuses that"
    )
