"""`WriterHelpers`: the SDMX-ML writer shared by 2.1, 3.0 and 3.1.

Constructed once per version module with that version's namespace triple.
"""

from collections.abc import Callable, Sequence
from datetime import datetime
from typing import Literal

import attrs
from lxml import etree

from sdmxlib.formats._tags import XML_LANG
from sdmxlib.formats.sdmx_ml._common import (
    HCL_OF,
    MULTILINGUAL_DEFAULT,
    core_enumeration_format,
    text_kind,
    text_type_default,
    xsd_bool,
    xsd_num,
)
from sdmxlib.model._container import inner_id
from sdmxlib.model.annotations import Annotations
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.category import Categorisation, Category, CategoryScheme
from sdmxlib.model.codelist import (
    CascadeSelection,
    Code,
    Codelist,
)
from sdmxlib.model.collections import SupportsUri
from sdmxlib.model.concept import Concept, ConceptScheme, ISOConceptReference
from sdmxlib.model.constraint import (
    ComponentValueSet,
    ConstraintAttachment,
    DataKeySet,
    KeyValue,
    QueryableDataSource,
    RegionValue,
    TimeBound,
    TimeRange,
)
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.link import Link
from sdmxlib.model.mapping import ItemMap, SchemeMap
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref
from sdmxlib.model.reporting import ReportingCategory, ReportingTaxonomy
from sdmxlib.model.representation import Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.validation import check_writable

#: Attributes an element's own XSD type forbids, though `Facet` can carry them.
#:
#: `EnumerationFormat` is typed `CodedTextFormatType`, a *restriction* of
#: `SimpleComponentTextFormatType` that marks `decimals` prohibited and drops
#: `isMultiLingual` from the attribute list entirely — both because it
#: constrains *codes*, which are strings. `TextFormat` on the same table keeps
#: them, which is why this is per-tag rather than per-field.
#:
#: Emitting them produced a document every conformant parser rejects, in all
#: three SDMX-ML versions and in SDMX-JSON, and no fixture had ever put a
#: `decimals` on an enumerated component (#364). `gaps.py` declares the loss so
#: a caller can ask before writing.
_PROHIBITED_ON: dict[str, tuple[str, ...]] = {
    "EnumerationFormat": ("decimals", "isMultiLingual"),
}


def _write_time_range(
    range_el: etree._Element, time_range: TimeRange, qualify: Callable[[str], str], *, v3: bool
) -> None:
    """A `TimeRange`'s bounds — a start and an end, or one of after / before — and its 3.x validity."""
    if v3:
        _set_validity(range_el, time_range.valid_from, time_range.valid_to)
    start, end = time_range.start, time_range.end
    bounds: list[tuple[str, TimeBound]] = []
    if start is not None and end is not None:
        bounds = [("StartPeriod", start), ("EndPeriod", end)]
    elif start is not None:
        bounds = [("AfterPeriod", start)]
    elif end is not None:
        bounds = [("BeforePeriod", end)]
    for name, bound in bounds:
        bound_el = etree.SubElement(range_el, qualify(name))
        if not bound.inclusive:
            bound_el.set("isInclusive", "false")
        bound_el.text = bound.period


class WriterHelpers:
    """Namespace-bound SDMX-ML writer helpers.

    A class rather than a closure factory: each method is scored, navigated and
    tested on its own, where 22 nested ``def``s in one function were not. The
    two forms measured identically (12.4 ns vs 12.5 ns per call), so this costs
    nothing at runtime — see #209.
    """

    def __init__(self, *, com: str, str_: str, mes: str, grammar: str) -> None:
        """Bind the three SDMX-ML namespace URIs and pre-build the hot tags.

        `grammar` is the SDMX-ML version whose `VersionType` this writer must
        satisfy — `"2.1"` or `"3.0"`, the latter shared by 3.1. Needed because
        the two grammars are not nested: 2.1 permits `1.03` and `1.2.3.4`
        which 3.0 forbids, and 3.0 permits `1.0.0-draft` which 2.1 forbids
        (#319). A writer that emits a version its own schema rejects produces
        a document that fails XSD validation, which the round-trip tests catch
        and a user never sees.
        """
        self.com = com
        self.str_ = str_
        self.mes = mes
        self.grammar = grammar
        #: The version written, `formats.gaps`' name for it: what the schema
        #: defaults are (#503). `grammar` serves 3.0 and 3.1 both, so the 3.x
        #: writer sets this from its generation.
        self.target = grammar
        #: Whether this version writes `@isPartialLanguage` — 3.1's alone
        #: (#422). The 3.x writer sets it from its generation; one `grammar`
        #: serves 3.0 and 3.1 both, so it cannot say.
        self.partial_language = False
        self._c_name = f"{{{com}}}Name"
        self._c_description = f"{{{com}}}Description"
        self._c_annotations = f"{{{com}}}Annotations"
        self._c_annotation = f"{{{com}}}Annotation"
        self._c_annotation_title = f"{{{com}}}AnnotationTitle"
        self._c_annotation_type = f"{{{com}}}AnnotationType"
        self._c_annotation_url = f"{{{com}}}AnnotationURL"
        self._c_annotation_text = f"{{{com}}}AnnotationText"
        self._c_annotation_value = f"{{{com}}}AnnotationValue"
        self._s_code = f"{{{str_}}}Code"
        self._s_parent = f"{{{str_}}}Parent"

    def c(self, tag: str) -> str:
        """Qualify *tag* with the **common** namespace (``com:``).

        Returns lxml's Clark notation, ``{uri}tag`` — the form `etree.SubElement`
        and `etree.Element` require, since they resolve no prefixes.

        Example:
            self.c("Name")  # "{http://…/common}Name"
        """
        return f"{{{self.com}}}{tag}"

    def s(self, tag: str) -> str:
        """Qualify *tag* with the **structure** namespace (``str:``).

        The bulk of SDMX-ML lives here — Codelist, Dataflow, DataStructure and
        every component. See `c` for the notation.
        """
        return f"{{{self.str_}}}{tag}"

    def m(self, tag: str) -> str:
        """Qualify *tag* with the **message** namespace (``mes:``).

        The envelope only: Structure, Header, Structures. See `c` for the
        notation.
        """
        return f"{{{self.mes}}}{tag}"

    def write_istring(
        self,
        parent: etree._Element,
        istring: InternationalString | dict[str, str],
        child_tag: Literal["Name", "Description"] = "Name",
    ) -> None:
        """Append com:Name (or com:Description) children for each language."""
        tag = self._c_name if child_tag == "Name" else self._c_description
        texts = istring._backing() if isinstance(istring, InternationalString) else istring
        for lang, text in texts.items():
            el = etree.SubElement(parent, tag)
            el.set(XML_LANG, lang)
            el.text = text

    def write_links(self, parent: etree._Element, links: tuple[Link, ...]) -> None:
        """Emit SDMX 3.x's ``<com:Link>`` elements, which follow ``<com:Annotations>`` (#422).

        SDMX-ML 2.1 has no such element, so a 2.1 write writes none — declared
        in `formats/gaps.py`, so the drop is answerable before writing.
        """
        if self.grammar == "2.1":
            return
        for link in links:
            link_el = etree.SubElement(parent, self.c("Link"))
            link_el.set("rel", link.rel)
            link_el.set("url", link.url)
            if link.urn is not None:
                link_el.set("urn", link.urn)
            if link.type is not None:
                link_el.set("type", link.type)

    def write_annotations(self, parent: etree._Element, annotations: Annotations) -> None:
        """Emit a ``<com:Annotations>`` block as the first child of *parent*.

        Per every SDMX-ML XSD where annotations appear, the
        ``<com:Annotations>`` element must come BEFORE Name / Description.
        Callers are responsible for invoking this in the right
        position; empty/None inputs no-op.
        """
        if not annotations:
            return
        anns_el = etree.SubElement(parent, self._c_annotations)
        for ann in annotations:
            ann_el = etree.SubElement(anns_el, self._c_annotation)
            if ann.id is not None:
                ann_el.set("id", ann.id)
            if ann.title is not None:
                etree.SubElement(ann_el, self._c_annotation_title).text = ann.title
            if ann.type is not None:
                etree.SubElement(ann_el, self._c_annotation_type).text = ann.type
            # 2.1 has one unlocalised URL; the rest are a declared gap.
            for url in ann.urls[:1] if self.grammar == "2.1" else ann.urls:
                url_el = etree.SubElement(ann_el, self._c_annotation_url)
                url_el.text = url.url
                if url.lang is not None and self.grammar != "2.1":
                    url_el.set(XML_LANG, url.lang)
            for lang, text in ann.text._backing().items():
                text_el = etree.SubElement(ann_el, self._c_annotation_text)
                text_el.set(XML_LANG, lang)
                text_el.text = text
            # Last in the sequence, after AnnotationText — the XSD orders it so,
            # and an element out of order is rejected outright. 2.1's
            # `AnnotationType` has no such child, so emitting it there would
            # produce a non-conformant document; the loss is declared in
            # `formats/gaps.py` rather than silently papered over (#368).
            if ann.value is not None and self.grammar != "2.1":
                etree.SubElement(ann_el, self._c_annotation_value).text = ann.value

    @staticmethod
    def write_uri(el: etree._Element, obj: SupportsUri) -> None:
        """Set ``@uri`` when the artefact carries one.

        Declared on ``IdentifiableType``, so it applies to every maintainable,
        item and component alike — which is why this is a free-standing helper
        rather than part of `write_maintainable_attrs`. Optional in all three
        SDMX-ML versions, so an absent uri emits no attribute at all (#238).
        """
        if obj.uri:
            el.set("uri", obj.uri)

    #: 2.1 pins `isFinal` to `false` on the organisation schemes —
    #: `AgencyScheme`, `DataProviderScheme` and `DataConsumerScheme` all carry
    #: `use="optional" fixed="false"`. So the attribute exists there and only
    #: one value is legal, which for writing purposes is the same as not having
    #: it. Named by class rather than probed, because "the XSD fixes this
    #: attribute" is not something the model knows or should.
    _IS_FINAL_FIXED_FALSE_IN_21 = frozenset({"AgencyScheme", "DataProviderScheme", "DataConsumerScheme"})

    def carries_is_final(self, obj: MaintainableArtefact) -> bool:
        """Whether this grammar can express a final artefact as `isFinal="true"`.

        Two separate reasons it cannot, both found by #354's field census and
        both previously emitted anyway (#357):

        * **3.0 and 3.1 have no `isFinal`.** It was removed from every
          maintainable and is not in the XSD, so emitting it is a document no
          conformant parser accepts. `gaps.py` had declared this a limit since
          #159 while the writer kept setting the attribute.
        * **2.1 fixes it to `false` on the organisation schemes.** Emitting
          `true` there fails validation just as surely.

        Neither was caught because no test combined a final artefact with XSD
        validation — the flag was set in fixtures that were not validated, and
        validated fixtures did not set the flag.
        """
        if self.grammar != "2.1":
            return False
        return type(obj).__name__ not in self._IS_FINAL_FIXED_FALSE_IN_21

    def write_maintainable_attrs(self, el: etree._Element, obj: MaintainableArtefact) -> None:
        """Set id, agencyID, version, isFinal, uri on a maintainable element.

        Raises:
            ValidationError: If the version cannot be expressed in this
                writer's SDMX-ML version. `serialize` refuses it first, in
                `check_serialisable`; this holds for a caller writing directly
                (#319).
        """
        check_writable(obj.version, self.grammar, artefact=f"{type(obj).__name__}:{obj.id}")
        el.set("id", obj.id)
        el.set("agencyID", obj.agency_id)
        el.set("version", obj.version)
        self.write_uri(el, obj)
        # `legacy_is_final` / `valid_from` / `valid_to` are subclass-specific —
        # they are not on `MaintainableArtefact`, and a `getattr` guard does
        # not narrow the later direct read. Bind annotated locals so the `Any`
        # that getattr returns dies here.
        #
        # 2.1's `isFinal` is the document's own where one was read and
        # disagreed with the version, and the version's otherwise (#424).
        legacy: bool | None = getattr(obj, "legacy_is_final", None)
        if self.carries_is_final(obj) and (obj.is_final if legacy is None else legacy):
            el.set("isFinal", "true")
        valid_from: datetime | None = getattr(obj, "valid_from", None)
        if valid_from is not None:
            el.set("validFrom", valid_from.isoformat())
        valid_to: datetime | None = getattr(obj, "valid_to", None)
        if valid_to is not None:
            el.set("validTo", valid_to.isoformat())
        self.write_reference_attrs(el, obj)

    def write_reference_attrs(self, el: etree._Element, obj: MaintainableArtefact) -> None:
        """Set a maintainable's external-reference and partiality attributes (#422).

        Each only where it says something its default does not. Every SDMX-ML
        version allows the first three on any maintainable, and ``isPartial``
        on an item scheme — the only classes with an `is_partial` field.
        ``isPartialLanguage`` is 3.1's alone: `partial_language` says whether
        this writer's version has it.
        """
        if self.partial_language and obj.is_partial_language:
            el.set("isPartialLanguage", "true")
        if obj.is_external_reference:
            el.set("isExternalReference", "true")
        if obj.service_url is not None:
            el.set("serviceURL", obj.service_url)
        if obj.structure_url is not None:
            el.set("structureURL", obj.structure_url)
        is_partial: bool = getattr(obj, "is_partial", False)
        if is_partial:
            el.set("isPartial", "true")

    def urn_to_ref_el(self, urn: SdmxUrn[object]) -> etree._Element:
        """Build a Ref element carrying *urn* as agencyID/id/version attrs.

        SDMX-ML Ref attributes differ for maintainable vs. item refs (per
        SDMXCommonReferences.xsd):

          - Maintainable Ref: ``agencyID``, ``id``, ``version``, ``class``,
            ``package``.
          - Item Ref: ``agencyID``, ``id`` (the item's id),
            ``maintainableParentID`` (the scheme's id),
            ``maintainableParentVersion``, ``class``, ``package``.
            Item Refs must not carry a ``version`` attribute.
        """
        ref = etree.Element("Ref")
        ref.set("agencyID", urn.agency)
        if urn.item_id is not None and self.grammar == "2.1" and urn.artefact_class == "HierarchicalCode":
            # 2.1's node reference names the hierarchy *and* the HCL around it
            # (`HCL_OF`). A hierarchy no declared HCL claims is written inside
            # a synthesised one carrying its own id, so that is the fallback.
            ref.set("id", urn.item_id)
            hierarchy = str(attrs.evolve(urn, artefact_class="Hierarchy", item_id=None))
            hcl_id = (HCL_OF.get() or {}).get(hierarchy, urn.id)
            ref.set("maintainableParentID", hcl_id)
            # The id the hierarchy is written with inside that HCL (#421).
            ref.set("containerID", inner_id(urn.id, hcl_id) or urn.id)
            if urn.version != "latest":
                ref.set("maintainableParentVersion", urn.version)
        elif urn.item_id is not None:
            ref.set("id", urn.item_id)
            ref.set("maintainableParentID", urn.id)
            # Omitted for "latest", as `version` is below — never a literal
            # the caller did not give (it wrote "1.0" until #429). The schema
            # reads the omission as 1.0, as the reader does (#476), so
            # `serialize` refuses such a reference before it gets here.
            if urn.version != "latest":
                ref.set("maintainableParentVersion", urn.version)
        else:
            ref.set("id", urn.id)
            if urn.version != "latest":
                ref.set("version", urn.version)
        ref.set("class", urn.artefact_class)
        ref.set("package", urn.package)
        return ref

    def write_selection(
        self,
        parent: etree._Element,
        qualify: Callable[[str], str],
        tag: str,
        selection: KeyValue | ComponentValueSet,
    ) -> None:
        """Append one cube-region selection: its values, or its time range.

        `qualify` picks the namespace — 2.1 writes constraint content in
        `com:`, 3.0 and 3.1 in `str:` — and `tag` the element: `KeyValue`, or
        a component's `Attribute` (2.1) / `Component` (3.x). `TimeRangeValueType`
        is a choice of `BeforePeriod`, `AfterPeriod` or `StartPeriod` +
        `EndPeriod`, so which a range writes follows from which ends it has.
        """
        el = etree.SubElement(parent, qualify(tag))
        el.set("id", selection.dimension_id if isinstance(selection, KeyValue) else selection.component_id)
        if not selection.include:
            el.set("include", "false")
        # 3.x's additions (#422): 2.1 has none of them, and `gaps.py` says so.
        v3 = self.grammar != "2.1"
        if v3 and selection.remove_prefix:
            el.set("removePrefix", "true")
        if v3 and isinstance(selection, KeyValue):
            _set_validity(el, selection.valid_from, selection.valid_to)
        time_range = selection.time_range
        if time_range is None:
            for value in sorted(selection.values, key=_value_order):
                value_el = etree.SubElement(el, qualify("Value"))
                value_el.text = value.value
                self._write_value_qualifiers(value_el, value, v3=v3)
            return
        _write_time_range(etree.SubElement(el, qualify("TimeRange")), time_range, qualify, v3=v3)

    @staticmethod
    def _write_value_qualifiers(value_el: etree._Element, value: RegionValue, *, v3: bool) -> None:
        """A region value's qualifiers, as far as the version has them.

        2.1's `cascadeValues` is a boolean, so `EXCLUDE_ROOT` has no 2.1
        spelling; `check_serialisable` refuses it before a write gets here.
        """
        cascade = value.cascade
        # The code alone is every format's default (#503).
        if cascade is not CascadeSelection.SELF_ONLY and (v3 or cascade is not CascadeSelection.EXCLUDE_ROOT):
            value_el.set("cascadeValues", cascade.value)
        if v3:
            if value.lang is not None:
                value_el.set(XML_LANG, value.lang)
            _set_validity(value_el, value.valid_from, value.valid_to)

    def write_ref(self, parent: etree._Element, ref: Ref[object]) -> None:
        """Append a Ref child carrying the reference URN."""
        parent.append(self.urn_to_ref_el(ref.urn))

    def write_constraint_attachment(self, parent: etree._Element, attachment: ConstraintAttachment) -> None:
        """Append a ``<str:ConstraintAttachment>``, every alternative it holds, in schema order (#422).

        ``DataProvider``, ``DataSet``, ``SimpleDataSource``, the structures,
        flows or agreements, then ``QueryableDataSource`` — the order of
        `ConstraintAttachmentType` in 2.1 and 3.0. Which alternatives a version
        accepts is `check_serialisable`'s question, asked before any bytes.

        ConstraintAttachment is minOccurs="0" in every version, and the type
        requires one of its target elements when present — so an attachment
        with no target is *omitted*, not emitted empty. Emitting the empty
        wrapper produced a document the schema rejects (#229).
        """
        if attachment.is_empty:
            return
        v21 = "v2_1" in self.com
        att_el = etree.SubElement(parent, self.s("ConstraintAttachment"))

        def ref_el(container: etree._Element, tag: str, ref: Ref[object]) -> None:
            el = etree.SubElement(container, tag)
            if v21:
                self.write_ref(el, ref)
            else:
                el.text = str(ref.urn)

        if attachment.data_provider is not None:
            ref_el(att_el, self.s("DataProvider"), attachment.data_provider)
        for data_set in attachment.data_sets:
            set_el = etree.SubElement(att_el, self.s("DataSet"))
            ref_el(set_el, self.c("DataProvider"), data_set.data_provider)
            etree.SubElement(set_el, self.c("ID")).text = data_set.id
        for url in attachment.simple_data_sources:
            etree.SubElement(att_el, self.s("SimpleDataSource")).text = url
        for tag, refs in (
            ("DataStructure", attachment.data_structures),
            ("Dataflow", attachment.dataflows),
            ("ProvisionAgreement", attachment.provision_agreements),
        ):
            for ref in refs:
                ref_el(att_el, self.s(tag), ref)
        for source in attachment.queryable_data_sources:
            self.write_queryable_data_source(att_el, source)

    def write_queryable_data_source(self, parent: etree._Element, source: QueryableDataSource) -> None:
        el = etree.SubElement(parent, self.s("QueryableDataSource"))
        el.set("isRESTDatasource", "true" if source.is_rest_datasource else "false")
        el.set("isWebServiceDatasource", "true" if source.is_web_service_datasource else "false")
        etree.SubElement(el, self.c("DataURL")).text = source.data_url
        if source.wsdl_url is not None:
            etree.SubElement(el, self.c("WSDLURL")).text = source.wsdl_url
        if source.wadl_url is not None:
            etree.SubElement(el, self.c("WADLURL")).text = source.wadl_url

    def write_data_key_sets(self, parent: etree._Element, key_sets: Sequence[DataKeySet]) -> None:
        """Append one ``<str:DataKeySet>`` per set, each with its ``isIncluded`` (#241, #479).

        A constraint may select by explicit key as well as by cube region;
        `DataConstraintType` is ``DataKeySet | CubeRegion`` in 3.0 and 2.1's
        ContentConstraint carries both.
        """
        for key_set in key_sets:
            self._write_data_key_set(parent, key_set)

    def _write_data_key_set(self, parent: etree._Element, key_set: DataKeySet) -> None:
        ks_el = etree.SubElement(parent, self.s("DataKeySet"))
        ks_el.set("isIncluded", "true" if key_set.is_included else "false")
        # 2.1 puts KeyValue/Value in the *common* namespace; 3.0 and 3.1 moved
        # them to *structure*. Emitting the wrong one produces a document the
        # schema rejects — and the reader tolerates both, so only XSD
        # validation catches it.
        v21 = "v2_1" in self.com
        qualify = self.c if v21 else self.s
        for key in key_set.keys:
            key_el = etree.SubElement(ks_el, self.s("Key"))
            if not v21:
                # 2.1's `DataKeyType` has no annotations or validity; 3.x's
                # does (#422).
                if key.valid_from is not None:
                    key_el.set("validFrom", key.valid_from)
                if key.valid_to is not None:
                    key_el.set("validTo", key.valid_to)
                self.write_annotations(key_el, key.annotations)
            for dimension_id, value in key.values:
                kv_el = etree.SubElement(key_el, qualify("KeyValue"))
                kv_el.set("id", dimension_id)
                etree.SubElement(kv_el, qualify("Value")).text = value
            if not v21:
                # After the key values, as `DataKeyType` sequences them (#422).
                for component in key.components:
                    self.write_selection(key_el, self.s, "Component", component)

    def write_text_format(self, parent: etree._Element, tf: Facet, tag: str = "TextFormat") -> None:
        """Append a str:TextFormat element.

        Every `Facet` field maps to exactly one XSD attribute, so the mapping
        is written as a table rather than as a chain of ``if`` statements.
        A field added to `Facet` and forgotten here is silent data loss on
        write that XSD validation cannot catch — the table keeps both halves
        of each pair on one line. Insertion order is the emission order.
        """
        el = etree.SubElement(parent, self.s(tag))
        # Its context's defaults are left out (#503): the reader fills them in.
        kind = text_kind(self.target, tag, parent)
        stated_type = None if tf.type == text_type_default(self.target, tag, parent) else tf.type
        multilingual = kind == "basic" and tf.is_multilingual != MULTILINGUAL_DEFAULT[self.target]
        attrs_out: dict[str, str | None] = {
            "textType": stated_type,
            "maxLength": xsd_num(tf.max_length),
            "minLength": xsd_num(tf.min_length),
            "maxValue": xsd_num(tf.max_value),
            "minValue": xsd_num(tf.min_value),
            "decimals": xsd_num(tf.decimals),
            "pattern": tf.pattern,
            "startValue": xsd_num(tf.start_value),
            "endValue": xsd_num(tf.end_value),
            "isSequence": xsd_bool(value=tf.is_sequence),
            "isMultiLingual": xsd_bool(value=tf.is_multilingual) if multilingual else None,
            "interval": xsd_num(tf.interval),
            "timeInterval": tf.time_interval,
            "startTime": tf.start_time,
            "endTime": tf.end_time,
        }
        for name in _PROHIBITED_ON.get(tag, ()):
            attrs_out.pop(name, None)
        for name, value in attrs_out.items():
            if value is not None:
                el.set(name, value)
        # A text format's alone, and SDMX 3.x's: 2.1 has no such element, and
        # `validation` refuses one on an enumeration or coding format (#422).
        if self.grammar != "2.1":
            for sentinel in tf.sentinel_values:
                sentinel_el = etree.SubElement(el, self.s("SentinelValue"))
                sentinel_el.set("value", sentinel.value)
                self.write_istring(sentinel_el, sentinel.name)
                if sentinel.description:
                    self.write_istring(sentinel_el, sentinel.description, "Description")

    def write_representation(
        self,
        parent: etree._Element,
        representation: Ref[object] | Facet | None,
        tag: str = "LocalRepresentation",
        enumeration_format: Facet | None = None,
    ) -> None:
        """Append a str:LocalRepresentation (or str:CoreRepresentation) element.

        ``RepresentationType`` is ``TextFormat | (Enumeration,
        EnumerationFormat?)`` — an enumerated component may carry a *format*
        alongside its codelist, constraining the codes themselves ("a code
        from CL_FREQ, and that code is one character"). sdmxlib modelled only
        one or the other and dropped the format, which the ECB's own data
        structure carries on fourteen components (#237).
        """
        if representation is None and enumeration_format is None:
            return
        rep_el = etree.SubElement(parent, self.s(tag))
        match representation:
            case Facet():
                self.write_text_format(rep_el, representation)
            case Ref():
                enum_el = etree.SubElement(rep_el, self.s("Enumeration"))
                enum_el.append(self.urn_to_ref_el(representation.urn))
            case None:
                pass  # an enumeration format alone, written below
        if enumeration_format is not None:
            self.write_text_format(rep_el, enumeration_format, tag="EnumerationFormat")

    def write_concept_identity(self, parent: etree._Element, ref: Ref[object]) -> None:
        """Append a str:ConceptIdentity with a Ref child."""
        ci = etree.SubElement(parent, self.s("ConceptIdentity"))
        self.write_ref(ci, ref)

    def write_code(self, parent: etree._Element, code: Code) -> None:
        el = etree.SubElement(parent, self._s_code)
        el.set("id", code.id)
        self.write_uri(el, code)
        self.write_annotations(el, code.annotations)
        self.write_istring(el, code.name)
        if code.description:
            self.write_istring(el, code.description, "Description")
        if code.parent_id is not None:
            parent_el = etree.SubElement(el, self._s_parent)
            ref = etree.SubElement(parent_el, "Ref")
            ref.set("id", code.parent_id)

    def write_codelist(self, parent: etree._Element, cl: Codelist) -> None:
        el = etree.SubElement(parent, self.s("Codelist"))
        self.write_maintainable_attrs(el, cl)
        self.write_annotations(el, cl.annotations)
        self.write_istring(el, cl.name)
        if cl.description:
            self.write_istring(el, cl.description, "Description")
        for code in cl.codes:
            self.write_code(el, code)

    def write_concept(self, parent: etree._Element, concept: Concept) -> None:
        el = etree.SubElement(parent, self.s("Concept"))
        el.set("id", concept.id)
        self.write_uri(el, concept)
        self.write_annotations(el, concept.annotations)
        self.write_istring(el, concept.name)
        if concept.description:
            self.write_istring(el, concept.description, "Description")
        # `Parent` belongs to `ConceptBaseType` and `CoreRepresentation` to the
        # extension, so the XSD sequences Parent *first*. Emitting them the
        # other way round produces a document our own reader accepts and every
        # validator rejects — the class of writer bug the XSD round-trip tests
        # exist to catch.
        if concept.parent_id is not None:
            parent_el = etree.SubElement(el, self._s_parent)
            ref = etree.SubElement(parent_el, "Ref")
            ref.set("id", concept.parent_id)
        self.write_representation(
            el,
            concept.core_representation,
            tag="CoreRepresentation",
            enumeration_format=core_enumeration_format(concept),
        )
        self.write_iso_concept_reference(el, concept.iso_concept_reference)

    def write_iso_concept_reference(self, el: etree._Element, iso: ISOConceptReference | None) -> None:
        """Append a concept's ``<str:ISOConceptReference>`` — last in `ConceptType` (#422)."""
        if iso is None:
            return
        iso_el = etree.SubElement(el, self.s("ISOConceptReference"))
        etree.SubElement(iso_el, self.s("ConceptAgency")).text = iso.agency
        etree.SubElement(iso_el, self.s("ConceptSchemeID")).text = iso.concept_scheme_id
        etree.SubElement(iso_el, self.s("ConceptID")).text = iso.concept_id

    def write_concept_scheme(self, parent: etree._Element, cs: ConceptScheme) -> None:
        el = etree.SubElement(parent, self.s("ConceptScheme"))
        self.write_maintainable_attrs(el, cs)
        self.write_annotations(el, cs.annotations)
        self.write_istring(el, cs.name)
        if cs.description:
            self.write_istring(el, cs.description, "Description")
        for concept in cs.concepts:
            self.write_concept(el, concept)

    def write_dataflow(self, parent: etree._Element, df: Dataflow) -> None:
        el = etree.SubElement(parent, self.s("Dataflow"))
        self.write_maintainable_attrs(el, df)
        self.write_annotations(el, df.annotations)
        self.write_istring(el, df.name)
        if df.description:
            self.write_istring(el, df.description, "Description")
        if isinstance(df.structure, Ref):
            struct_el = etree.SubElement(el, self.s("Structure"))
            self.write_ref(struct_el, df.structure)

    def write_category(self, parent: etree._Element, cat: Category) -> None:
        el = etree.SubElement(parent, self.s("Category"))
        el.set("id", cat.id)
        self.write_uri(el, cat)
        self.write_annotations(el, cat.annotations)
        self.write_links(el, cat.links)
        self.write_istring(el, cat.name)
        if cat.description:
            self.write_istring(el, cat.description, "Description")
        for child in cat.categories:
            self.write_category(el, child)

    def write_category_scheme(self, parent: etree._Element, cs: CategoryScheme) -> None:
        el = etree.SubElement(parent, self.s("CategoryScheme"))
        self.write_maintainable_attrs(el, cs)
        self.write_annotations(el, cs.annotations)
        self.write_links(el, cs.links)
        self.write_istring(el, cs.name)
        if cs.description:
            self.write_istring(el, cs.description, "Description")
        for cat in cs.categories:
            self.write_category(el, cat)

    def write_reporting_category(self, parent: etree._Element, cat: ReportingCategory) -> None:
        el = etree.SubElement(parent, self.s("ReportingCategory"))
        el.set("id", cat.id)
        self.write_uri(el, cat)
        self.write_annotations(el, cat.annotations)
        self.write_links(el, cat.links)
        self.write_istring(el, cat.name)
        if cat.description:
            self.write_istring(el, cat.description, "Description")
        for child in cat.categories:
            self.write_reporting_category(el, child)
        # The type's choice: one of the two lists holds anything (`_one_kind`).
        # A `<Ref>` child in 2.1, URN text in 3.x.
        v21 = "v2_1" in self.com
        for tag, refs in (("StructuralMetadata", cat.structures), ("ProvisioningMetadata", cat.flows)):
            for ref in refs:
                ref_el = etree.SubElement(el, self.s(tag))
                if v21:
                    self.write_ref(ref_el, ref)
                else:
                    ref_el.text = str(ref.urn)

    def write_reporting_taxonomy(self, parent: etree._Element, rt: ReportingTaxonomy) -> None:
        el = etree.SubElement(parent, self.s("ReportingTaxonomy"))
        self.write_maintainable_attrs(el, rt)
        self.write_annotations(el, rt.annotations)
        self.write_links(el, rt.links)
        self.write_istring(el, rt.name)
        if rt.description:
            self.write_istring(el, rt.description, "Description")
        for cat in rt.categories:
            self.write_reporting_category(el, cat)

    def write_categorisation(self, parent: etree._Element, cat: Categorisation) -> None:
        el = etree.SubElement(parent, self.s("Categorisation"))
        self.write_maintainable_attrs(el, cat)
        self.write_annotations(el, cat.annotations)
        self.write_istring(el, cat.name)
        if cat.description:
            self.write_istring(el, cat.description, "Description")
        if cat.source is not None:
            source_el = etree.SubElement(el, self.s("Source"))
            self.write_ref(source_el, cat.source)
        if cat.target is not None:
            target_el = etree.SubElement(el, self.s("Target"))
            self.write_ref(target_el, cat.target)

    def write_provision_agreement(self, parent: etree._Element, pa: ProvisionAgreement) -> None:
        el = etree.SubElement(parent, self.s("ProvisionAgreement"))
        self.write_maintainable_attrs(el, pa)
        self.write_annotations(el, pa.annotations)
        self.write_istring(el, pa.name)
        if pa.description:
            self.write_istring(el, pa.description, "Description")
        if pa.dataflow is not None:
            su_el = etree.SubElement(el, self.s("StructureUsage"))
            self.write_ref(su_el, pa.dataflow)
        if pa.data_provider is not None:
            dp_el = etree.SubElement(el, self.s("DataProvider"))
            self.write_ref(dp_el, pa.data_provider)

    def _write_id_pair_maps(
        self,
        parent: etree._Element,
        pair_tag: str,
        pairs: Sequence[ItemMap],
    ) -> None:
        """Append <Source><Ref id=.../></Source><Target><Ref id=.../></Target> pairs."""
        for pair in pairs:
            m_el = etree.SubElement(parent, self.s(pair_tag))
            self.write_annotations(m_el, pair.annotations)
            src_el = etree.SubElement(m_el, self.s("Source"))
            etree.SubElement(src_el, "Ref").set("id", pair.source_id)
            tgt_el = etree.SubElement(m_el, self.s("Target"))
            etree.SubElement(tgt_el, "Ref").set("id", pair.target_id)

    def write_scheme_map(
        self,
        parent: etree._Element,
        tag: str,
        sm: SchemeMap,
        pair_tag: str,
        *,
        ends: tuple[Ref[object] | None, Ref[object] | None],
        pairs: Sequence[ItemMap],
    ) -> None:
        """Write a 2.1 scheme map: its `ends` (source, target) and id-to-id `pairs`.

        The caller supplies both because a `RepresentationMap` keeps them in
        its own shape — endpoints and N:M mappings — which only its 1:1 case
        reduces to this one.
        """
        el = etree.SubElement(parent, self.s(tag))
        el.set("id", sm.id)
        self.write_uri(el, sm)
        # Before Name: every one of these derives from `AnnotableType`, which
        # sequences `Annotations` first. Omitted entirely until #355 — a 2.1
        # map's annotations were dropped on write with nothing to notice, since
        # the reader did not look for them either.
        self.write_annotations(el, sm.annotations)
        self.write_istring(el, sm.name)
        if sm.description:
            self.write_istring(el, sm.description, "Description")
        source, target = ends
        if source is not None:
            src_el = etree.SubElement(el, self.s("Source"))
            self.write_ref(src_el, source)
        if target is not None:
            tgt_el = etree.SubElement(el, self.s("Target"))
            self.write_ref(tgt_el, target)
        self._write_id_pair_maps(el, pair_tag, pairs)


def _set_validity(el: etree._Element, valid_from: str | None, valid_to: str | None) -> None:
    if valid_from is not None:
        el.set("validFrom", valid_from)
    if valid_to is not None:
        el.set("validTo", valid_to)


def _value_order(value: RegionValue) -> tuple[str, str]:
    """Document order for a value set: by value, then language."""
    return value.value, value.lang or ""
