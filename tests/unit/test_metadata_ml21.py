"""SDMX-ML 2.1 GenericMetadata, read and written (GH-25).

2.1 reports reference metadata in a `Report` layer SDMX 3.0 removed. Each
report reads as one `MetadataSet`, and each set writes as one report, with
the report layer of its MSD. The 2.1 documents here are written against the
vendored `SDMXMetadataGeneric.xsd`; no 2.1 metadata sample is vendored.
"""

import functools

import attrs
import pytest
from lxml import etree

from sdmxlib.formats import parse, serialize
from sdmxlib.formats.sdmx_ml21._synthetic import SYNTHETIC_REPORT_ID, SYNTHETIC_TARGET_ID
from sdmxlib.model.errors import ValidationError
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.message import MetadataMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadataset import MetadataSet, ReportedAttribute
from sdmxlib.model.metadatastructure import (
    MetadataAttribute,
    MetadataStructure,
    MetadataTarget,
    ReportStructure,
    TargetObject,
)
from sdmxlib.model.ref import Ref
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.validation import LossyReadError
from tests.support.factories import code_urn, concept_ref
from tests.support.narrow import present
from tests.support.xsd import assert_valid_sdmx_ml, compile_structure_schema

pytestmark = pytest.mark.unit


@functools.cache
def _schema() -> etree.XMLSchema:
    return compile_structure_schema("2.1")


def _msd(*, layered: bool) -> MetadataStructure:
    """An MSD with CONTACT and FREQ, with a 2.1 report layer or, as a 3.x one, none."""
    msd = MetadataStructure(
        id="MSD",
        maintainer="AG",
        name={"en": "msd"},
        attributes=[
            MetadataAttribute(id="CONTACT", concept=concept_ref("CONTACT", agency="AG")),
            MetadataAttribute(id="FREQ", concept=concept_ref("FREQ", agency="AG")),
        ],
    )
    if not layered:
        return msd
    target = MetadataTarget(
        id="TARGET_CODE",
        target_objects=[TargetObject(id="CODE_REF", kind="IdentifiableObjectTarget", object_type="Code")],
    )
    return attrs.evolve(
        msd,
        targets=(target,),
        report_structures=(
            ReportStructure(id="REPORT_OTHER", attribute_ids=("FREQ",), target_ids=("TARGET_CODE",)),
            ReportStructure(id="REPORT_ALL", attribute_ids=("CONTACT", "FREQ"), target_ids=("TARGET_CODE",)),
        ),
    )


def _flow(msd: MetadataStructure) -> Metadataflow:
    return Metadataflow(id="MDF", maintainer="AG", name={"en": "mdf"}, structure=Ref.to(msd))


def _set(structure: Metadataflow | Ref[Metadataflow], set_id: str = "SET") -> MetadataSet:
    return MetadataSet(
        id=set_id,
        maintainer="AG",
        structure=structure,
        name={"en": "set", "fr": "ensemble"},
        targets=[code_urn("CL_X", "A", agency="AG"), code_urn("CL_X", "B", agency="AG")],
        attributes=[
            ReportedAttribute(
                id="CONTACT",
                value={"en": "unit", "fr": "unité"},
                children=[ReportedAttribute(id="CONTACT_NAME", value="Ada")],
            ),
            ReportedAttribute(id="FREQ", value="M"),
        ],
    )


def _metadata(data: bytes) -> MetadataMessage:
    msg = parse(data)
    assert isinstance(msg, MetadataMessage)
    return msg


@pytest.mark.parametrize("layered", [False, True], ids=["3.x-msd", "2.1-msd"])
def test_a_set_written_as_2_1_is_valid_and_reads_back_as_it_was(layered: bool):
    original = MetadataMessage(metadata_sets=[_set(_flow(_msd(layered=layered)))])
    written = serialize(original, version="2.1")
    assert_valid_sdmx_ml(written, _schema())
    back = _metadata(written)
    assert back.lost == ()
    assert back.assumed == ()
    (read,) = back.metadata_sets
    (sent,) = original.metadata_sets
    assert read == sent


def test_the_report_layer_comes_from_the_msd():
    synthetic = serialize(MetadataMessage(metadata_sets=[_set(_flow(_msd(layered=False)))]), version="2.1")
    assert f'id="{SYNTHETIC_REPORT_ID}"'.encode() in synthetic
    assert f'id="{SYNTHETIC_TARGET_ID}"'.encode() in synthetic
    layered = serialize(MetadataMessage(metadata_sets=[_set(_flow(_msd(layered=True)))]), version="2.1")
    assert b'<md:Report id="REPORT_ALL">' in layered
    assert b'<md:Target id="TARGET_CODE">' in layered
    assert b'<md:ReferenceValue id="CODE_REF">' in layered


def test_a_set_whose_structure_is_not_resolved_is_refused_for_2_1():
    unresolved = Ref[Metadataflow].unresolved(Metadataflow.urn_for(agency="AG", id="MDF", version="1.0"))
    with pytest.raises(ValidationError, match="not resolved"):
        serialize(MetadataMessage(metadata_sets=[_set(unresolved)]), version="2.1")


_HEAD = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<mes:GenericMetadata xmlns:mes="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message"'
    ' xmlns:md="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/metadata/generic"'
    ' xmlns:com="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common">'
    "<mes:Header><mes:ID>M</mes:ID><mes:Test>false</mes:Test><mes:Prepared>2026-01-01T00:00:00</mes:Prepared>"
    '<mes:Sender id="S"/>'
    '<mes:Structure structureID="FLOW"><com:StructureUsage>'
    '<Ref agencyID="AG" id="MDF" version="1.0" class="Metadataflow" package="metadatastructure"/>'
    "</com:StructureUsage></mes:Structure>"
    '<mes:Structure structureID="AGREEMENT"><com:ProvisionAgrement>'
    '<Ref agencyID="AG" id="PA" version="1.0" class="ProvisionAgreement" package="registry"/>'
    "</com:ProvisionAgrement></mes:Structure>"
    '<mes:Structure structureID="MSD_ONLY"><com:Structure>'
    '<Ref agencyID="AG" id="MSD" version="1.0" class="MetadataStructure" package="metadatastructure"/>'
    "</com:Structure></mes:Structure>"
    '<mes:DataProvider><Ref agencyID="AG" maintainableParentID="DATA_PROVIDERS" maintainableParentVersion="1.0"'
    ' id="P1" class="DataProvider" package="base"/></mes:DataProvider>'
    "</mes:Header>"
)
_CODE = (
    '<Ref agencyID="AG" maintainableParentID="CL_X" maintainableParentVersion="1.0" id="{}"'
    ' class="Code" package="codelist"/>'
)


def _report(*values: str, attributes: str = '<md:ReportedAttribute id="FREQ" value="M"/>') -> str:
    return (
        '<md:Report id="REPORT"><md:Target id="TARGET">'
        + "".join(values)
        + f"</md:Target><md:AttributeSet>{attributes}</md:AttributeSet></md:Report>"
    )


def _code(code: str) -> str:
    reference = _CODE.format(code)
    return f'<md:ReferenceValue id="CODE"><md:ObjectReference>{reference}</md:ObjectReference></md:ReferenceValue>'


_DATA_KEY = (
    '<md:ReferenceValue id="KEY"><md:DataKey><com:KeyValue id="FREQ"><com:Value>M</com:Value></com:KeyValue>'
    "</md:DataKey></md:ReferenceValue>"
)


def _document(*sets: str) -> bytes:
    return (_HEAD + "".join(sets) + "</mes:GenericMetadata>").encode()


def test_the_hand_written_document_is_valid_2_1():
    """Discrimination for the reads below: the input itself is what the 2.1 XSD accepts."""
    assert_valid_sdmx_ml(_multi_report(), _schema())


def _multi_report() -> bytes:
    structured = (
        '<md:ReportedAttribute id="CONTACT"><com:StructuredText xml:lang="en">Unit D2</com:StructuredText>'
        "<md:AttributeSet>"
        '<md:ReportedAttribute id="CONTACT_NAME"><com:Text xml:lang="en">Ada</com:Text></md:ReportedAttribute>'
        "</md:AttributeSet></md:ReportedAttribute>"
    )
    return _document(
        '<mes:MetadataSet structureRef="FLOW" setID="SET" action="Replace" reportingBeginDate="2020">'
        '<com:Name xml:lang="en">set</com:Name>'
        + _report(_code("A"), _DATA_KEY)
        + _report(_code("B"), attributes=structured)
        + _report(_DATA_KEY, attributes='<md:ReportedAttribute id="FREQ" value="A"/>')
        + "</mes:MetadataSet>",
        '<mes:MetadataSet structureRef="AGREEMENT">' + _report(_code("C")) + "</mes:MetadataSet>",
        '<mes:MetadataSet structureRef="MSD_ONLY" setID="LOST">' + _report(_code("D")) + "</mes:MetadataSet>",
    )


def test_each_report_reads_as_a_set_and_what_has_no_3_0_form_is_recorded():
    msg = _metadata(_multi_report())
    by_id = {ms.id: ms for ms in msg.metadata_sets}
    assert list(by_id) == ["SET-1", "SET-2", "PA"]
    first, second, agreement = by_id["SET-1"], by_id["SET-2"], by_id["PA"]
    assert [str(t.urn) for t in first.targets] == [str(code_urn("CL_X", "A", agency="AG"))]
    assert first.attributes["FREQ"].value == "M"
    contact = second.attributes["CONTACT"]
    assert isinstance(contact.value, InternationalString)
    assert present(contact.value.get("en")).text == "Unit D2"
    name = contact.children["CONTACT_NAME"].value
    assert isinstance(name, InternationalString)
    assert present(name.get("en")).text == "Ada"
    assert agreement.structure.urn == SdmxUrn.parse(
        "urn:sdmx:org.sdmx.infomodel.registry.MetadataProvisionAgreement=AG:PA(1.0)"
    )
    assert first.maintainer.id == "AG"
    assert msg.header is not None
    assert msg.header.metadata_provider is not None
    assert str(msg.header.metadata_provider.urn).endswith("MetadataProvider=AG:METADATA_PROVIDERS(1.0).P1")
    lost = {(gap.construct, gap.urn.rsplit("=", 1)[-1]) for gap in msg.lost}
    assert lost == {
        ("md:ReferenceValue/md:DataKey", "AG:SET-1(1.0.0)"),
        ("md:Target", "AG:SET-1(1.0.0)"),
        ("mes:MetadataSet/@action", "AG:SET-1(1.0.0)"),
        ("mes:MetadataSet/@reportingBeginDate", "AG:SET-1(1.0.0)"),
        ("mes:MetadataSet/@action", "AG:SET-2(1.0.0)"),
        ("mes:MetadataSet/@reportingBeginDate", "AG:SET-2(1.0.0)"),
        ("md:ReferenceValue/md:DataKey", "AG:SET-3(1.0.0)"),
        ("md:Report", "AG:SET-3(1.0.0)"),
        ("mes:MetadataSet", "(message)"),
    }


def test_a_set_with_no_name_is_named_after_its_id_and_the_assumption_recorded():
    msg = _metadata(_multi_report())
    agreement = next(ms for ms in msg.metadata_sets if ms.id == "PA")
    assert present(agreement.name.get("und")).text == "PA"
    (assumed,) = msg.assumed
    assert assumed.construct == "com:Name"
    assert assumed.urn == str(MetadataSet.urn_for(agency="AG", id="PA", version="1.0.0"))
    with pytest.raises(LossyReadError):
        parse(_multi_report(), lossless=True)


def test_a_document_that_drops_nothing_reads_losslessly():
    data = _document(
        '<mes:MetadataSet structureRef="FLOW" setID="SET"><com:Name xml:lang="en">s</com:Name>'
        + _report(_code("A"))
        + "</mes:MetadataSet>"
    )
    assert_valid_sdmx_ml(data, _schema())
    msg = parse(data, lossless=True)
    assert isinstance(msg, MetadataMessage)
    assert [ms.id for ms in msg.metadata_sets] == ["SET"]


def test_a_metadata_provision_agreement_is_written_as_the_2_1_agreement_and_read_back():
    msd = _msd(layered=False)
    flow = _flow(msd)
    agreement = MetadataProvisionAgreement(id="PA", maintainer="AG", name={"en": "pa"}, metadataflow=Ref.to(flow))
    original = MetadataMessage(metadata_sets=[_set(Ref.to(flow), "ON_FLOW")])
    by_agreement = MetadataSet(
        id="ON_PA",
        maintainer="AG",
        structure=Ref.to(agreement),
        name={"en": "pa set"},
        targets=[code_urn("CL_X", "A", agency="AG")],
        attributes=[ReportedAttribute(id="FREQ", value="A")],
    )
    written = serialize(MetadataMessage(metadata_sets=[*original.metadata_sets, by_agreement]), version="2.1")
    assert_valid_sdmx_ml(written, _schema())
    assert b"<com:ProvisionAgrement>" in written
    back = {ms.id: ms for ms in _metadata(written).metadata_sets}
    assert back["ON_PA"].structure.urn == by_agreement.structure.urn


def test_reports_saying_the_same_thing_read_as_one_set_with_each_target():
    same = _report(_code("A")) + _report(_code("B"))
    data = _document(
        '<mes:MetadataSet structureRef="FLOW" setID="SET"><com:Name xml:lang="en">s</com:Name>'
        + same
        + "</mes:MetadataSet>"
    )
    assert_valid_sdmx_ml(data, _schema())
    (read,) = _metadata(data).metadata_sets
    assert read.id == "SET"
    assert [t.urn.item_id for t in read.targets] == ["A", "B"]


def test_the_3_0_reader_records_the_set_attributes_the_model_drops():
    """GH-25: SDMX-ML 3.0 has the same set attributes, which the 3.0 reader dropped unrecorded."""
    written = serialize(MetadataMessage(metadata_sets=[_set(_flow(_msd(layered=False)))]), version="3.0")
    marked = written.replace(b"<mes:MetadataSet ", b'<mes:MetadataSet action="Replace" publicationYear="2020" ', 1)
    assert_valid_sdmx_ml(marked, compile_structure_schema("3.0"))
    msg = _metadata(marked)
    assert sorted(gap.construct for gap in msg.lost) == [
        "mes:MetadataSet/@action",
        "mes:MetadataSet/@publicationYear",
    ]
    assert _metadata(written).lost == ()
