"""SDMX-ML 2.1 GenericMetadata reader and writer (GH-25).

SDMX 2.1 reports reference metadata in a layer SDMX 3.0 removed: a
``MetadataSet`` holds one or more ``Report``s, each with one ``Target`` and one
``AttributeSet``. sdmxlib's `MetadataSet` follows 3.0, one target list and one
attribute tree per set, so a 2.1 report and a 3.0 set are the same thing:

- **Read.** A 2.1 report describes one object, so metadata about several is
  several reports saying the same thing: the reports of a set with the same
  report structure and content become one `MetadataSet`, with each report's
  target. One such group keeps the set's ``setID``; several become
  ``<setID>-1``, ``<setID>-2``, … in order of first appearance.
  With no ``setID``, the structure's id stands in. The set's agency is its
  ``DataProvider``'s, else its structure's; its version is the model's
  ``1.0.0``, since 2.1 sets have none. A set with no name is named after its
  id under the tag ``und`` (undetermined), recorded in
  `MetadataMessage.assumed`. A set whose header structure names only an MSD
  is not read, since a `MetadataSet` references a metadataflow or a provision
  agreement. Each target value other than an ``ObjectReference`` (a data key,
  a data set, a constraint, a report period) has no 3.0 form and is dropped,
  a target combining several values is read as each artefact it names, and a
  set left with no target is not read. The set's ``action``,
  reporting dates and publication year or period are dropped. Each drop is
  recorded in `MetadataMessage.lost`.
- **Write.** Each `MetadataSet` is one 2.1 set, with one report per target,
  each carrying the set's attributes. The report,
  target and reference-value ids come from the set's MSD: from its 2.1
  report layer when it has one, else from the layer the 2.1 structure writer
  invents for a 3.x MSD (`SYNTHETIC_REPORT_ID`), so the document agrees with
  the MSD as sdmxlib writes it. The set's agency and version are not
  written; 2.1 has no place for them.

A metadata provider is a 2.1 data provider in its agency's ``DATA_PROVIDERS``
scheme, and a metadata provision agreement a 2.1 ``ProvisionAgreement``, as
the 2.1 structure writer writes them (#421).
"""

from collections.abc import Iterator
from datetime import datetime
from typing import cast

import attrs
from lxml import etree

from sdmxlib.formats._coerce import to_datetime
from sdmxlib.formats._tags import texts, xml_tag, xml_texts
from sdmxlib.formats.sdmx_ml._header import MESSAGE, read_metadata_header, write_header
from sdmxlib.formats.sdmx_ml._read_helpers import ReaderHelpers
from sdmxlib.formats.sdmx_ml._write_helpers import WriterHelpers
from sdmxlib.formats.sdmx_ml21._providers import data_provider_urn, metadata_provider_urn
from sdmxlib.formats.sdmx_ml21._synthetic import SYNTHETIC_REPORT_ID, SYNTHETIC_TARGET_ID, SYNTHETIC_TARGET_OBJECT
from sdmxlib.formats.sdmx_ml21.namespaces import COM, MD, MES, STR, XML_LANG
from sdmxlib.model.annotations import Annotations
from sdmxlib.model.collections import ArtefactList, ItemList
from sdmxlib.model.constraint import MetadataConstraint
from sdmxlib.model.errors import ReadAssumption, ReadGap, SdmxParseError, ValidationError, ValidationIssue
from sdmxlib.model.header import MetadataHeader
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.message import MetadataMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadataset import MetadataSet, ReportedAttribute, ReportedAttributeValue
from sdmxlib.model.metadatastructure import MetadataStructure
from sdmxlib.model.organisation import Agency, MetadataProvider
from sdmxlib.model.ref import Ref
from sdmxlib.model.urn import SdmxUrn

_NSMAP: dict[str, str] = {"mes": MES, "md": MD, "com": COM}
_reader = ReaderHelpers(com=COM, str_=STR, has_is_final=True, has_links=False)
_writer = WriterHelpers(com=COM, str_=STR, mes=MES, grammar="2.1")

#: The set attributes the model has no field for (``SetAttributeGroup``).
_UNMODELLED = ("action", "reportingBeginDate", "reportingEndDate", "publicationYear", "publicationPeriod")

#: The target values with no URN, which a 3.0 set cannot name.
_NON_URN_TARGETS = ("DataKey", "DataSetReference", "ConstraintContentReference", "ReportPeriod")


def _m(tag: str) -> str:
    return f"{{{MES}}}{tag}"


def _md(tag: str) -> str:
    return f"{{{MD}}}{tag}"


def _c(tag: str) -> str:
    return f"{{{COM}}}{tag}"


# ── Reader ────────────────────────────────────────────────────────────────


@attrs.frozen
class _Account:
    """What a read dropped and what it supplied."""

    lost: list[ReadGap] = attrs.field(factory=list)
    assumed: list[ReadAssumption] = attrs.field(factory=list)

    def drop(self, urn: str, construct: str, reason: str, count: int = 1) -> None:
        self.lost.append(ReadGap(urn=urn, construct=construct, count=count, reason=reason))


def read(data: bytes) -> MetadataMessage:
    """Parse SDMX-ML 2.1 ``<mes:GenericMetadata>`` bytes into a MetadataMessage.

    Raises:
        SdmxParseError: If a set's ``structureRef`` names no header structure.
    """
    root = etree.fromstring(data)
    header, header_gap = read_metadata_header(root, com=COM)
    account = _Account()
    if header_gap is not None:
        account.lost.append(header_gap)
    header = _with_provider(root, header)
    structures = dict(_header_structures(root))
    sets: list[MetadataSet] = []
    for set_el in root.findall(_m("MetadataSet")):
        sets.extend(_read_set(set_el, structures, account))
    return MetadataMessage(
        metadata_sets=ArtefactList(sets), header=header, lost=tuple(account.lost), assumed=tuple(account.assumed)
    )


def _with_provider(root: etree._Element, header: MetadataHeader | None) -> MetadataHeader | None:
    """*header* with the 2.1 ``DataProvider`` read as the metadata provider it stands for (#421)."""
    el = root.find(f"{_m('Header')}/{_m('DataProvider')}")
    urn = _reference(el, MetadataProvider) if el is not None else None
    if header is None or urn is None:
        return header
    provider = Ref[MetadataProvider].unresolved(metadata_provider_urn(urn))
    return attrs.evolve(header, metadata_provider=provider)


def _header_structures(root: etree._Element) -> Iterator[tuple[str, SdmxUrn[object] | None]]:
    """Each header structure's ``structureID``, with the flow or agreement it names; None for an MSD."""
    for el in root.findall(f"{_m('Header')}/{_m('Structure')}"):
        structure_id = el.get("structureID", "")
        usage = el.find(_c("StructureUsage"))
        agreement = el.find(_c("ProvisionAgrement"))
        if usage is not None:
            yield structure_id, _reference(usage, Metadataflow)
        elif agreement is not None:
            urn = _reference(agreement, MetadataProvisionAgreement)
            yield structure_id, None if urn is None else attrs.evolve(urn, artefact_class="MetadataProvisionAgreement")
        else:
            yield structure_id, None


def _reference(el: etree._Element, expected: type) -> SdmxUrn[object] | None:
    """The URN a 2.1 reference element holds, as a ``<Ref>`` or a ``<URN>``."""
    ref_el = el.find("Ref")
    if ref_el is not None:
        return _reader.ref_el_to_urn(ref_el, expected)
    urn_el = el.find("URN")
    if urn_el is not None and urn_el.text:
        return SdmxUrn.parse(urn_el.text.strip())
    return None


@attrs.frozen
class _Report:
    """One 2.1 report: its report structure, what it says and what it is about."""

    report_id: str
    attributes: list[ReportedAttribute]
    annotations: Annotations
    #: Each reference value: the URN it names, or the element it is when it names none.
    values: list[SdmxUrn[object] | str]


def _report(el: etree._Element) -> _Report:
    target = el.find(_md("Target"))
    return _Report(
        report_id=el.get("id", ""),
        attributes=list(_attributes(el.find(_md("AttributeSet")))),
        annotations=_reader.read_annotations(el),
        values=[_value_of(value) for value in (target.findall(_md("ReferenceValue")) if target is not None else ())],
    )


def _value_of(value: etree._Element) -> SdmxUrn[object] | str:
    reference = value.find(_md("ObjectReference"))
    found = _reference(reference, object) if reference is not None else None
    if found is not None:
        return found
    return next((name for name in _NON_URN_TARGETS if value.find(_md(name)) is not None), "ReferenceValue")


def _grouped(reports: list[_Report]) -> list[list[_Report]]:
    """*reports* grouped by report structure and content, in order of first appearance.

    2.1 targets each report at one object, so metadata that describes several
    is several reports saying the same thing; together they are one
    `MetadataSet` with several targets, which is how the writer writes it.
    """
    groups: list[list[_Report]] = []
    for report in reports:
        same = next(
            (
                group
                for group in groups
                if (group[0].report_id, group[0].attributes, group[0].annotations)
                == (report.report_id, report.attributes, report.annotations)
            ),
            None,
        )
        if same is None:
            groups.append([report])
        else:
            same.append(report)
    return groups


def _read_set(
    el: etree._Element, structures: dict[str, SdmxUrn[object] | None], account: _Account
) -> Iterator[MetadataSet]:
    structure_ref = el.get("structureRef", "")
    if structure_ref not in structures:
        msg = f"MetadataSet structureRef {structure_ref!r} names no header Structure"
        raise SdmxParseError(msg)
    structure = structures[structure_ref]
    set_id = el.get("setID")
    reports = el.findall(_md("Report"))
    if structure is None:
        account.drop(
            MESSAGE,
            "mes:MetadataSet",
            f"MetadataSet {set_id or structure_ref} names only a metadata structure, and a MetadataSet "
            "references a metadataflow or a provision agreement",
            count=len(reports) or 1,
        )
        return
    base = set_id or structure.id
    provider_el = el.find(_md("DataProvider"))
    provider = _reference(provider_el, MetadataProvider) if provider_el is not None else None
    agency = provider.agency if provider is not None else structure.agency
    groups = _grouped([_report(report) for report in reports])
    for index, group in enumerate(groups, start=1):
        set_id_here = base if len(groups) == 1 else f"{base}-{index}"
        urn = str(MetadataSet.urn_for(agency=agency, id=set_id_here, version="1.0.0"))
        targets = _group_targets(group, urn, account)
        if not targets:
            account.drop(urn, "md:Report", "the report names no artefact by URN, so no MetadataSet can describe it")
            continue
        for attribute in _UNMODELLED:
            if el.get(attribute) is not None:
                account.drop(urn, f"mes:MetadataSet/@{attribute}", "MetadataSet has no field for it")
        if provider is not None:
            account.drop(urn, "md:DataProvider", "MetadataSet names its provider through a provision agreement")
        yield MetadataSet(
            id=set_id_here,
            maintainer=Agency(id=agency),
            structure=_structure_ref(structure),
            name=_name(el, set_id_here, urn, account),
            annotations=[*_reader.read_annotations(el), *group[0].annotations],
            valid_from=_datetime(el, "validFromDate"),
            valid_to=_datetime(el, "validToDate"),
            targets=targets,
            attributes=ItemList(group[0].attributes),
        )


def _group_targets(group: list[_Report], urn: str, account: _Account) -> list[Ref[object]]:
    """The artefacts *group*'s reports describe; each value with no URN, and each combination, recorded."""
    targets: list[Ref[object]] = []
    for report in group:
        if len(report.values) > 1:
            account.drop(
                urn,
                "md:Target",
                f"a 2.1 target combining {len(report.values)} reference values is read as each artefact it names",
            )
        for value in report.values:
            if isinstance(value, str):
                account.drop(urn, f"md:ReferenceValue/md:{value}", "a MetadataSet's targets are artefacts named by URN")
            else:
                targets.append(Ref[object].unresolved(value))
    return targets


def _name(el: etree._Element, set_id: str, urn: str, account: _Account) -> InternationalString:
    """The set's name; for none, its id under the tag ``und``, recorded as assumed."""
    name = _reader.read_istring(el)
    if name:
        return name
    account.assumed.append(
        ReadAssumption(
            urn=urn,
            construct="com:Name",
            assumed=f"{set_id!r}, language und",
            count=1,
            reason="2.1 makes a metadata set's name optional and a MetadataSet requires one",
        )
    )
    return texts([("und", set_id)], "Name")


def _structure_ref(urn: SdmxUrn[object]) -> Ref[Metadataflow] | Ref[MetadataProvisionAgreement]:
    if urn.artefact_class == "MetadataProvisionAgreement":
        return Ref[MetadataProvisionAgreement].unresolved(cast("SdmxUrn[MetadataProvisionAgreement]", urn))
    return Ref[Metadataflow].unresolved(cast("SdmxUrn[Metadataflow]", urn))


def _datetime(el: etree._Element, attribute: str) -> datetime | None:
    raw = el.get(attribute)
    return to_datetime(raw, what=f"@{attribute}") if raw else None


def _attributes(attribute_set: etree._Element | None) -> Iterator[ReportedAttribute]:
    for el in attribute_set.findall(_md("ReportedAttribute")) if attribute_set is not None else ():
        yield ReportedAttribute(
            id=el.get("id", ""),
            value=_value(el),
            children=ItemList(list(_attributes(el.find(_md("AttributeSet"))))),
            annotations=_reader.read_annotations(el),
        )


def _value(el: etree._Element) -> ReportedAttributeValue | None:
    text = el.findall(_c("Text"))
    if text:
        return xml_texts((child for child in text if child.text), "Text")
    structured = el.findall(_c("StructuredText"))
    if structured:
        return texts(((xml_tag(child, "StructuredText"), _inner(child)) for child in structured), "StructuredText")
    return el.get("value")


def _inner(el: etree._Element) -> str:
    """The XHTML inside a ``<com:StructuredText>``, its own tag left off."""
    markup = etree.tostring(el, encoding="unicode", with_tail=False)
    start, end = markup.find(">"), markup.rfind("<")
    return markup[start + 1 : end] if start != -1 and end > start else ""


# ── Writer ────────────────────────────────────────────────────────────────


@attrs.frozen
class _Layer:
    """The 2.1 ids a set's report is written with, from its MSD."""

    report: str
    target: str
    reference_value: str


#: The layer the 2.1 structure writer invents for a 3.x MSD (#421).
_SYNTHETIC = _Layer(SYNTHETIC_REPORT_ID, SYNTHETIC_TARGET_ID, SYNTHETIC_TARGET_OBJECT[0])


def layer(ms: MetadataSet) -> _Layer | str:
    """The report, target and reference-value ids *ms* is written with in 2.1, or why there are none.

    They come from the set's MSD, reached through its flow or agreement, as
    `msd_layer` reads them.
    """
    msd = msd_of(ms.structure)
    if msd is None:
        return "its metadataflow, and the metadata structure the 2.1 report layer comes from, are not resolved"
    return msd_layer(msd, set(ms.attributes.ids()))


def msd_layer(msd: MetadataStructure, attribute_ids: set[str]) -> _Layer | str:
    """The 2.1 report layer of *msd* that reports *attribute_ids*, or why there is none.

    From the MSD's 2.1 report layer: the first report structure that reports
    each attribute, with that report's first target and that target's first
    identifiable-object target. For a 3.x MSD, which has none, the layer the
    2.1 structure writer invents for it.
    """
    if not msd.report_structures:
        return _SYNTHETIC
    # A report lists top-level attributes; a nested one is reported with its ancestor.
    tops = _top_level(msd)
    wanted = {tops.get(attribute_id, attribute_id) for attribute_id in attribute_ids}
    for report in msd.report_structures:
        if wanted <= set(report.attribute_ids) and report.target_ids:
            target = next((t for t in msd.targets if t.id == report.target_ids[0]), None)
            objects = [o for o in target.target_objects if o.kind == "IdentifiableObjectTarget"] if target else []
            if target is not None and objects:
                return _Layer(report.id, target.id, objects[0].id)
    return f"no report structure of {msd.agency_id}:{msd.id}({msd.version}) reports all of {sorted(attribute_ids)}"


def _top_level(msd: MetadataStructure) -> dict[str, str]:
    """Each attribute id of *msd*, nested ones included, to its top-level attribute's id."""
    tops: dict[str, str] = {}
    for top in msd.attributes:
        pending = [top]
        while pending:
            attribute = pending.pop()
            tops.setdefault(attribute.id, top.id)
            pending.extend(attribute.children)
    return tops


def metadata_constraint_layer(mc: MetadataConstraint) -> list[_Layer] | str:
    """The report and metadata target each of *mc*'s regions names in 2.1, or why there are none (GH-23).

    From the MSD it attaches to, directly or through a metadataflow or metadata
    provision agreement, as `msd_layer` reads it for the attributes each region
    restricts. A constraint with no regions needs none.
    """
    if not mc.regions:
        return []
    attachment = mc.attachment
    structures = (*attachment.metadata_structures, *attachment.metadataflows, *attachment.metadata_provision_agreements)
    msd = next((found for ref in structures if (found := msd_of(ref)) is not None), None)
    if msd is None:
        return (
            "its regions need the report structure and metadata target of the metadata structure it attaches to, "
            "and none is resolved"
        )
    layers = [msd_layer(msd, {c.component_id for c in region.components}) for region in mc.regions]
    refused = [found for found in layers if isinstance(found, str)]
    if refused:
        return refused[0]
    return [found for found in layers if isinstance(found, _Layer)]


def msd_of(structure: Ref[object]) -> MetadataStructure | None:
    """The MSD behind a metadataflow, metadata provision agreement or MSD reference, when each step is resolved."""
    if not structure.resolved:
        return None
    found = structure()
    if isinstance(found, MetadataStructure):
        return found
    flow = found.metadataflow if isinstance(found, MetadataProvisionAgreement) else structure
    if isinstance(flow, Ref) and flow.resolved:
        mdf = flow()
        if isinstance(mdf, Metadataflow) and mdf.structure is not None and mdf.structure.resolved:
            return mdf.structure()
    return None


def write(msg: MetadataMessage, *, pretty_print: bool = False) -> bytes:
    """Serialise a MetadataMessage to SDMX-ML 2.1 GenericMetadata bytes.

    Raises:
        ValidationError: If a set has no 2.1 report layer to be written
            with (`layer`).
    """
    layers = [(ms, layer(ms)) for ms in msg.metadata_sets]
    refused = [
        ValidationIssue(path=f"MetadataSet:{ms.id}.structure", message=f"no SDMX-ML 2.1 report layer: {found}")
        for ms, found in layers
        if isinstance(found, str)
    ]
    if refused:
        raise ValidationError(refused)
    root = etree.Element(_m("GenericMetadata"), nsmap=_NSMAP)
    structures = {str(ms.structure.urn): f"MDF{index}" for index, ms in enumerate(_distinct(msg), start=1)}
    header = attrs.evolve(msg.header, metadata_provider=None) if msg.header is not None else None
    provider = msg.header.metadata_provider if msg.header is not None else None
    write_header(root, header, com=COM, mes=MES, structures=lambda el: _write_structures(el, msg, structures, provider))
    for ms, found in layers:
        if isinstance(found, _Layer):
            _write_set(root, ms, structures[str(ms.structure.urn)], found)
    return etree.tostring(root, xml_declaration=True, encoding="UTF-8", pretty_print=pretty_print)


def _distinct(msg: MetadataMessage) -> list[MetadataSet]:
    seen: dict[str, MetadataSet] = {}
    for ms in msg.metadata_sets:
        seen.setdefault(str(ms.structure.urn), ms)
    return list(seen.values())


def _write_structures(
    header: etree._Element,
    msg: MetadataMessage,
    structures: dict[str, str],
    provider: Ref[MetadataProvider] | None,
) -> None:
    """The header's ``Structure`` elements, then its ``DataProvider``, which comes next in 2.1."""
    for ms in _distinct(msg):
        struct_el = etree.SubElement(header, _m("Structure"))
        struct_el.set("structureID", structures[str(ms.structure.urn)])
        urn = ms.structure.urn
        if urn.artefact_class == "MetadataProvisionAgreement":
            child = etree.SubElement(struct_el, _c("ProvisionAgrement"))
            child.append(_writer.urn_to_ref_el(attrs.evolve(urn, artefact_class="ProvisionAgreement")))
        else:
            etree.SubElement(struct_el, _c("StructureUsage")).append(_writer.urn_to_ref_el(urn))
    if provider is not None:
        provider_el = etree.SubElement(header, _m("DataProvider"))
        provider_el.append(_writer.urn_to_ref_el(cast("SdmxUrn[object]", data_provider_urn(provider.urn))))


def _write_set(parent: etree._Element, ms: MetadataSet, structure_id: str, found: _Layer) -> None:
    el = etree.SubElement(parent, _m("MetadataSet"))
    el.set("structureRef", structure_id)
    el.set("setID", ms.id)
    if ms.valid_from is not None:
        el.set("validFromDate", ms.valid_from.isoformat())
    if ms.valid_to is not None:
        el.set("validToDate", ms.valid_to.isoformat())
    _writer.write_annotations(el, ms.annotations)
    _writer.write_istring(el, ms.name)
    # A 2.1 report describes one object: its target's reference values are
    # one per target object, unique by id. A set describing several objects
    # is one report per object, each saying the same thing.
    for ref in ms.targets:
        report = etree.SubElement(el, _md("Report"))
        report.set("id", found.report)
        target = etree.SubElement(report, _md("Target"))
        target.set("id", found.target)
        value = etree.SubElement(target, _md("ReferenceValue"))
        value.set("id", found.reference_value)
        etree.SubElement(etree.SubElement(value, _md("ObjectReference")), "URN").text = str(ref.urn)
        _write_attributes(report, ms.attributes)


def _write_attributes(parent: etree._Element, attributes: ItemList[ReportedAttribute]) -> None:
    attribute_set = etree.SubElement(parent, _md("AttributeSet"))
    for attribute in attributes:
        el = etree.SubElement(attribute_set, _md("ReportedAttribute"))
        el.set("id", attribute.id)
        _writer.write_annotations(el, attribute.annotations)
        value = attribute.value
        if isinstance(value, InternationalString):
            for lang, text in value._backing().items():
                text_el = etree.SubElement(el, _c("Text"))
                text_el.set(XML_LANG, lang)
                text_el.text = text
        elif value is not None:
            el.set("value", str(value))
        if attribute.children:
            _write_attributes(el, attribute.children)
