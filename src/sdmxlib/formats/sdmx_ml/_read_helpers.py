"""`ReaderHelpers`: the SDMX-ML reader shared by 2.1, 3.0 and 3.1.

Constructed once per version module with that version's namespace triple. The
3.0 superset behaviour is used everywhere: it is strictly broader than 2.1, so
2.1 messages parse correctly and the extra branches do not trigger.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any, cast

import attrs
from lxml import etree

from sdmxlib.formats._coerce import to_datetime, to_enum, to_float, to_int
from sdmxlib.formats._refuse import build_each_xml, refuse_xml
from sdmxlib.formats._tags import optional_xml_tag, xml_texts
from sdmxlib.formats.sdmx_ml._closed_world import BY_STRUCTURE_NS, check_artefact, required
from sdmxlib.formats.sdmx_ml._common import (
    METADATA_CONSTRAINT_TYPE,
    MULTILINGUAL_DEFAULT,
    ReferenceAttrs,
    constrains_metadata,
    flag,
    optional_flag,
    required_flag,
    text_kind,
    text_type_default,
)
from sdmxlib.model._container import member_id
from sdmxlib.model.annotations import Annotation, Annotations, AnnotationURL
from sdmxlib.model.category import Categorisation, Category, CategoryScheme
from sdmxlib.model.codelist import (
    CascadeSelection,
    Code,
    Codelist,
    CodelistExtension,
    CodeSelection,
    GeographicCodelist,
    GeoGridCodelist,
    InclusionMode,
    MemberValue,
    code_of_kind,
    codelist_of_kind,
)
from sdmxlib.model.collections import ItemList, SupportsId
from sdmxlib.model.concept import Concept, ConceptScheme, ISOConceptReference
from sdmxlib.model.constraint import (
    AvailabilityConstraint,
    ComponentValueSet,
    ConstraintAttachment,
    ConstraintType,
    CubeRegion,
    DataConstraint,
    DataKey,
    DataKeySet,
    DataSetReference,
    KeyValue,
    MetadataConstraint,
    MetadataConstraintAttachment,
    MetadataTargetRegion,
    QueryableDataSource,
    ReferencePeriod,
    RegionValue,
    ReleaseCalendar,
    TimeBound,
    TimeRange,
)
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.errors import Refusal
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.link import Link
from sdmxlib.model.organisation import Agency, MetadataProvider
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref, SupportsUrn
from sdmxlib.model.reporting import ReportingCategory, ReportingTaxonomy
from sdmxlib.model.representation import Facet, Representation, SentinelValue
from sdmxlib.model.urn import ParsesUrn, SdmxUrn
from sdmxlib.model.validation import SdmxConformanceError
from sdmxlib.model.valuelist import ValueItem, ValueList
from sdmxlib.model.version import is_final

#: Why an Actual 2.1 content constraint on metadata is refused (GH-23).
ACTUAL_METADATA_CONSTRAINT = (
    "an Actual 2.1 content constraint on metadata, which states what metadata is held; SDMX 3.x's "
    "MetadataConstraint is Allowed only, so it has no form there"
)


# A shared empty value-type singleton used by reader hot paths to avoid
# constructing a fresh attrs instance for the (very common) no-data case.
# Safe because the class is immutable from the user's perspective.
_EMPTY_ANNOTATIONS = Annotations()


def sdmx_ml_version(el: etree._Element) -> str:
    """The SDMX-ML version an element's namespace belongs to: ``2.1``, ``3.0`` or ``3.1``."""
    namespace = etree.QName(el).namespace or ""
    return next((version for version, mark in (("2.1", "v2_1"), ("3.1", "v3_1")) if mark in namespace), "3.0")


def _require_urn_class(urn: SdmxUrn[object], cls: type, tag: str) -> None:
    """Fail when a URN's artefact class contradicts the slot it appears in.

    ``cls is object`` is the documented spelling for a slot that genuinely
    accepts any artefact (a categorisation source, a metadata target), so the
    check is skipped there rather than being defeated by a coincidence.

    Compares against ``cls.__name__`` because `SdmxUrn.artefact_class` carries
    the SDMX class name, which the model's class names mirror exactly.
    """
    if cls is object or urn.artefact_class == cls.__name__:
        return
    raise SdmxConformanceError(
        tag,
        f"schema requires a {cls.__name__} reference here, but the URN names "
        f"a {urn.artefact_class} ({urn}). The message is not schema-valid.",
    )


class ReaderHelpers:
    """Namespace-bound SDMX-ML reader helpers.

    A class rather than a closure factory. The factory form scored 88 on C901
    with 210 statements, and that score was earned rather than an artifact: it
    erased signatures behind ``Callable[...]`` fields and needed three Protocol
    classes — `_ResolveRef`, `_ResolveRefText`, `_ReadRepresentation` — to
    express generic members a method gets for free. Those are now gone. See #209.
    """

    def __init__(self, *, com: str, str_: str, has_is_final: bool, has_links: bool) -> None:
        """Bind the common and structure namespace URIs and pre-build the hot tags.

        `has_is_final` says whether this SDMX-ML version puts `isFinal` on a
        maintainable: 2.1 does, 3.0 and 3.1 do not. `has_links` says whether it
        has `<com:Link>`: 3.0 and 3.1 do, 2.1 does not.
        """
        self.has_is_final = has_is_final
        self.has_links = has_links
        # Clark tags compared once per item, built once per reader.
        self._link = f"{{{com}}}Link"
        self._code = f"{{{str_}}}Code"
        self._geo_feature_set_code = f"{{{str_}}}GeoFeatureSetCode"
        self._geo_grid_code = f"{{{str_}}}GeoGridCode"
        #: Prefix map for every ``find``/``findall``. lxml resolves prefixes per
        #: call — there is no way to bind one to a tree — so each lookup passes it.
        self._ns = {"com": com, "str": str_}

    def read_reference_attrs(self, el: etree._Element) -> ReferenceAttrs:
        """A maintainable's ``isExternalReference``, ``serviceURL`` and ``structureURL`` (#422)."""
        return {
            "is_external_reference": flag(el, "isExternalReference"),
            "service_url": el.get("serviceURL"),
            "structure_url": el.get("structureURL"),
            # 3.1's alone; absent, and so false, everywhere else.
            "is_partial_language": flag(el, "isPartialLanguage"),
        }

    def read_is_partial(self, el: etree._Element) -> bool:
        """An item scheme's ``isPartial`` (#422)."""
        return flag(el, "isPartial")

    def read_legacy_is_final(self, el: etree._Element) -> bool | None:
        """2.1's `@isFinal` where it disagrees with the version, else None (#424).

        Finality is derived from the version (`MaintainableArtefact.is_final`),
        so the attribute is only information when it says something else — a
        `1.0` declared final, or a `1.0.0` declared not. Kept as None when the
        two agree so that the same artefact read from 2.1 and from 3.0 is equal.

        An absent attribute is `false`, the 2.1 XSD's default. A 3.x document
        has no `isFinal` at all, so it is not read there.

        Every maintainable that 2.1 gives an `isFinal` needs this. Six read it
        and eleven did not, so a `isFinal="true"` codelist round-tripped and an
        otherwise identical concept scheme silently came back false (#357).
        """
        if not self.has_is_final:
            return None
        stated = flag(el, "isFinal")
        return None if stated == is_final(el.get("version", "1.0")) else stated

    def read_istring(self, el: etree._Element, child_tag: str = "Name", *, prefix: str = "com") -> InternationalString:
        """Read com:Name (or com:Description) children as InternationalString.

        A contact's ``str:Department`` and ``str:Role`` are the same `TextType`
        in the structure namespace, hence `prefix`.

        An empty element is read as the empty text it is, never skipped: a
        blank name is the validator's to refuse, as it is when SDMX-JSON
        spells it ``""``, rather than vanishing in one format and not the
        other (#452).
        """
        return xml_texts(el.findall(f"{prefix}:{child_tag}", namespaces=self._ns), child_tag)

    @staticmethod
    def _multilingual(tf_el: etree._Element) -> bool:
        stated = optional_flag(tf_el, "isMultiLingual")
        if stated is not None:
            return stated
        holder = tf_el.getparent()
        version = sdmx_ml_version(tf_el)
        kind = "other" if holder is None else text_kind(version, etree.QName(tf_el).localname, holder)
        return MULTILINGUAL_DEFAULT[version] if kind == "basic" else False

    @staticmethod
    def _text_type_default(tf_el: etree._Element) -> str | None:
        holder = tf_el.getparent()
        if holder is None:
            return None
        return text_type_default(sdmx_ml_version(tf_el), etree.QName(tf_el).localname, holder)

    def read_occurs(self, rep_el: etree._Element | None) -> tuple[int, int | None]:
        """A representation's `minOccurs` / `maxOccurs` (#422), 1 when absent; None is unbounded."""
        if rep_el is None:
            return 1, 1
        max_text = rep_el.get("maxOccurs")
        max_occurs = None if max_text == "unbounded" else self.read_int(rep_el, "maxOccurs", default=1)
        return self.read_int(rep_el, "minOccurs", default=1), max_occurs

    def read_child_uri(self, el: etree._Element | None, child_tag: str) -> str | None:
        """The ``@uri`` of `el`'s ``str:`` child `child_tag` — a component list's (#422)."""
        child = None if el is None else el.find(f"str:{child_tag}", namespaces=self._ns)
        return None if child is None else child.get("uri")

    def read_links(self, el: etree._Element) -> tuple[Link, ...]:
        """`el`'s ``<com:Link>`` children, in order — SDMX 3.x's; a 2.1 element has none (#422)."""
        if not self.has_links:
            return ()
        return tuple(
            Link(
                rel=required(link_el, "rel"),
                url=required(link_el, "url"),
                urn=link_el.get("urn"),
                type=link_el.get("type"),
            )
            for link_el in el.iterchildren(self._link)
        )

    def read_child_links(self, el: etree._Element | None, child_tag: str) -> tuple[Link, ...]:
        """The links of `el`'s ``str:`` child `child_tag` — a component list's (#422)."""
        child = None if el is None else el.find(f"str:{child_tag}", namespaces=self._ns)
        return () if child is None else self.read_links(child)

    def read_child_annotations(self, el: etree._Element | None, child_tag: str) -> Annotations:
        """The annotations of `el`'s ``str:`` child `child_tag` — a component list, say — if it has one."""
        child = None if el is None else el.find(f"str:{child_tag}", namespaces=self._ns)
        return _EMPTY_ANNOTATIONS if child is None else self.read_annotations(child)

    def read_annotations(self, el: etree._Element) -> Annotations:
        """Read com:Annotations block."""
        anns_el = el.find("com:Annotations", namespaces=self._ns)
        if anns_el is None:
            return _EMPTY_ANNOTATIONS
        items: list[Annotation] = []
        for ann_el in anns_el.findall("com:Annotation", namespaces=self._ns):
            title_el = ann_el.find("com:AnnotationTitle", namespaces=self._ns)
            type_el = ann_el.find("com:AnnotationType", namespaces=self._ns)
            # Every non-empty one, with its language (#422). Empty elements carry
            # nothing — Eurostat ships ~830,000 of them — and are not a URL.
            urls = [
                AnnotationURL(url_el.text, optional_xml_tag(url_el, "AnnotationURL"))
                for url_el in ann_el.findall("com:AnnotationURL", namespaces=self._ns)
                if url_el.text and url_el.text.strip()
            ]
            # 3.0 added AnnotationValue; a 2.1 document has no such element, so
            # `find` returns None and this needs no version branch (#368).
            value_el = ann_el.find("com:AnnotationValue", namespaces=self._ns)
            text_els = [t for t in ann_el.findall("com:AnnotationText", namespaces=self._ns) if t.text]
            items.append(
                Annotation(
                    id=ann_el.get("id"),
                    title=title_el.text if title_el is not None else None,
                    type=type_el.text if type_el is not None else None,
                    urls=urls,
                    text=xml_texts(text_els, "AnnotationText"),
                    value=value_el.text if value_el is not None else None,
                )
            )
        return Annotations(items)

    @staticmethod
    def read_int(el: etree._Element, attr: str, *, default: int) -> int:
        """Read an integer attribute, or fail with the declared reader error.

        ``int(el.get(...))`` on document text raises a bare ``ValueError`` for
        anything that is not a numeral, which escaped `parse` as itself — an
        empty ``minOccurs=""`` was enough. The value comes from the payload, so
        a bad one means the payload cannot be read (#247).
        """
        raw = el.get(attr)
        if raw is None:
            return default
        return to_int(raw, what=f"<{etree.QName(el).localname}> @{attr}")

    def read_datetime_attr(self, el: etree._Element, attr: str) -> datetime | None:
        """Parse an optional xs:dateTime attribute (e.g. validFrom, validTo)."""
        val = el.get(attr)
        if not val:
            return None
        return to_datetime(val, what=f"@{attr}")

    def resolve_agency(self, agency_id: str, agencies: dict[str, Agency]) -> Agency:
        """Return the rich Agency if parsed from an AgencyScheme, else a minimal one."""
        return agencies.get(agency_id, Agency(id=agency_id))

    def ref_el_to_urn(self, ref_el: etree._Element, expected: type | None = None) -> SdmxUrn[Any] | None:
        # `Any`, not `object`: the result feeds `Ref[T].unresolved` in
        # `read_representation`, which recovers the parameter. See #286.
        """Convert a Ref element to a SdmxUrn.

        Handles maintainable refs and item refs that carry
        ``maintainableParentID``. A ``<Ref>`` has no ``@urn`` in any version,
        and the closed-world check refuses one that does before this runs.

        Args:
            ref_el: The ``<Ref>`` element.
            expected: The artefact class the containing field expects, used to
                supply ``@package`` / ``@class`` when the wire omits them —
                see below. `None`, or a class carrying neither, disables the
                fallback.

        **``@package`` and ``@class`` are optional, and omitting them is not a
        malformed document** (#240). Across the 2.1 schemas `package` is
        optional on 97 ref types and required on 10, and 83 of them declare a
        ``fixed=`` value — XSD's way of saying "you may leave this out, the
        schema supplies it". This required both and returned `None` without
        them, so the caller stored `None` and the reference vanished: no
        exception, no warning, and a document that validates.

        `expected` is that ``fixed=``, in Python. It is the same witness
        `resolve_ref` already uses as a conformance guard, so supplying the
        value it would have checked against costs nothing and cannot
        contradict it.

        A genuinely heterogeneous ref — a categorisation source, a metadata
        target — passes `object`, which carries no pair and so keeps the old
        behaviour. That is right: those must self-describe, because nothing
        else knows what they point at.
        """
        # Required on every 2.1 maintainable and item ref type; read as "",
        # the reference was silently dropped (#474).
        agency = required(ref_el, "agencyID")
        id_ = required(ref_el, "id")
        # Every concrete 2.1 ref type defaults both versions to 1.0, so an
        # omitted one names 1.0, never whatever is latest (#476).
        version = ref_el.get("version", "1.0")
        package = ref_el.get("package") or getattr(expected, "sdmx_package", "") or ""
        cls = ref_el.get("class") or getattr(expected, "sdmx_class", "") or ""
        if not (agency and id_ and package and cls):
            return None
        parent_id = ref_el.get("maintainableParentID")
        parent_version = ref_el.get("maintainableParentVersion", "1.0")
        if parent_id and cls == "HierarchicalCode" and (container := ref_el.get("containerID")):
            # 2.1 nests a Hierarchy inside a HierarchicalCodelist, and its
            # `HierarchicalCodeRefType` names both: the HCL as the parent, the
            # Hierarchy as `containerID` (required there). The model follows
            # 3.0, where the Hierarchy is the maintainable and owns the node —
            # so the parent is the hierarchy, with the HCL's agency and version
            # and the id `member_id` gives it, exactly as `_read_hierarchies`
            # builds it (#439, #421).
            parent_id = member_id(container, parent_id)
        if parent_id:
            # Item URN: id_ is the item, parent_id is the maintainable container
            return SdmxUrn.make(
                object,
                package=package,
                artefact_class=cls,
                agency=agency,
                id=parent_id,
                version=parent_version,
                item_id=id_,
            )
        return SdmxUrn.make(
            object,
            package=package,
            artefact_class=cls,
            agency=agency,
            id=id_,
            version=version,
        )

    def resolve_ref[T](self, container_el: etree._Element, cls: type[T]) -> Ref[T] | None:
        """Find a reference and resolve it against the index.

        *cls* is a type witness *and* a conformance guard: the caller supplies
        the artefact class the containing field expects (``Concept``,
        ``Codelist``, ``DataStructure``, …), so the returned ``Ref[T]`` carries
        a real type rather than ``Ref[object]``. The parsed URN is
        ``SdmxUrn[object]``, as ``SdmxUrn.parse`` returns it (#399); callers
        only see ``Ref[T]``. Genuinely heterogeneous refs (a categorisation
        source, a metadata target) pass ``object``, which disables the guard.
        See ``docs/design/phantom-generics.md``.

        A URN whose artefact class contradicts *cls* raises
        `SdmxConformanceError`: no schema-valid message can produce it, and
        reifying it would put an artefact of one class into a slot typed for
        another. That is separate from a reference the index simply does not
        contain — a *dangling* ref is normal for a partial message and returns
        an unresolved `Ref`, not an error.

        Two ref styles are supported: a child ``<Ref>``, and a URN — the
        element's own text in 3.x, a child ``<URN>`` in 2.1 (`urn_text`).
        """

        def _checked(urn: SdmxUrn[Any], tag: str) -> Ref[T]:
            _require_urn_class(urn, cls, tag)
            # Bound to the document's index, which the reader names (#492): it
            # finds what the URN names on access, wherever the document defines it.
            return Ref.unresolved(urn)

        tag = etree.QName(container_el).localname
        # Style 1: child Ref element
        ref_el = container_el.find("Ref")
        if ref_el is not None:
            urn = self.ref_el_to_urn(ref_el, cls)
            if urn is not None:
                return _checked(urn, tag)
        # Style 2: a URN
        text = self.urn_text(container_el)
        if text.startswith("urn:"):
            return _checked(SdmxUrn.parse(text), tag)
        return None

    def urn_text(self, container_el: etree._Element) -> str:
        """The URN a reference element carries as text, or ``""``.

        3.x writes it as the element's own text. 2.1's `ReferenceType` is a
        choice of ``<Ref>``, ``<Ref>`` then ``<URN>``, or ``<URN>`` alone —
        and the reader looked only for ``<Ref>``, so a schema-valid document
        using the last lost every reference in it with nothing reported (#422).
        """
        urn_el = container_el.find("URN")
        holder = container_el if urn_el is None else urn_el
        return (holder.text or "").strip()

    def resolve_ref_text[T](self, el: etree._Element | None, cls: type[T]) -> Ref[T] | None:
        """Resolve an element whose body is a URN-text reference.

        None-tolerant sibling of `resolve_ref`, for the SDMX 3.0 fields whose
        container element is optional — callers pass ``el.find(...)`` straight
        in. Delegates rather than reimplementing, so the ``isinstance`` guard
        and the ``Ref[T]`` typing are shared: ``resolve_ref``'s Style 2 branch
        is exactly this lookup.

        The ml30 and ml31 readers each carried a private copy of this that
        returned ``Any``, took no type witness, and skipped the isinstance
        guard — so a URN pointing at a wrong-typed artefact produced a
        mistyped *resolved* Ref instead of an unresolved one.
        """
        if el is None:
            return None
        return self.resolve_ref(el, cls)

    def index_artefact(self, index: dict[str, object], obj: SupportsUrn, artefact_type: type[SupportsUrn]) -> None:
        """Add a maintainable artefact to the resolution index under its URN.

        Under its versioned URN alone. A version-less "latest" key too would
        bind a 2.1 ``<URN>`` that omits the version to whichever version the
        message holds, where #476 says an omitted version never means latest;
        such a reference stays unresolved.
        """
        package = artefact_type.sdmx_package
        cls = artefact_type.sdmx_class
        urn = SdmxUrn.make(
            artefact_type,
            package=package,
            artefact_class=cls,
            agency=obj.agency_id,
            id=obj.id,
            version=obj.version,
        )
        index[str(urn)] = obj

    def index_item(
        self,
        index: dict[str, object],
        item: SupportsId,
        parent: SupportsUrn,
        package: str,
        cls: str,
    ) -> None:
        """Add an item (e.g. Concept) to the index under its item URN."""
        urn = SdmxUrn.make(
            object,
            package=package,
            artefact_class=cls,
            agency=parent.agency_id,
            id=parent.id,
            version=parent.version,
            item_id=item.id,
        )
        index[str(urn)] = item

    def index_all(
        self,
        index: dict[str, object],
        objs: Iterable[SupportsUrn],
        artefact_type: type[SupportsUrn],
    ) -> None:
        """Add every artefact in *objs* to the resolution index.

        Args:
            index: The resolution index, mutated in place.
            objs: Artefacts to index. All must be of *artefact_type*.
            artefact_type: The class supplying the URN package and class.
        """
        for obj in objs:
            self.index_artefact(index, obj, artefact_type)

    def read_text_format(self, tf_el: etree._Element) -> Facet:
        """`tf_el` as a `Facet`; an absent ``isMultiLingual`` is its type's default, where it has one (#503).

        An absent ``textType`` is its context's default or fixed value, as
        an absent ``isMultiLingual`` is.
        """

        # Every bound here comes from a document attribute, so a non-numeric
        # one is a malformed document rather than a programming error — and
        # `int()` / `float()` raise a bare `ValueError` that escaped `parse`
        # as itself before #247.
        def _int(v: str | None) -> int | None:
            return to_int(v, what="a TextFormat bound") if v is not None else None

        def _float(v: str | None) -> float | None:
            return to_float(v, what="a TextFormat bound") if v is not None else None

        return Facet(
            type=tf_el.get("textType") or self._text_type_default(tf_el),
            max_length=_int(tf_el.get("maxLength")),
            min_length=_int(tf_el.get("minLength")),
            max_value=_float(tf_el.get("maxValue")),
            min_value=_float(tf_el.get("minValue")),
            decimals=_int(tf_el.get("decimals")),
            pattern=tf_el.get("pattern"),
            start_value=_float(tf_el.get("startValue")),
            end_value=_float(tf_el.get("endValue")),
            is_sequence=optional_flag(tf_el, "isSequence"),
            is_multilingual=self._multilingual(tf_el),
            interval=_float(tf_el.get("interval")),
            time_interval=tf_el.get("timeInterval"),
            start_time=tf_el.get("startTime"),
            end_time=tf_el.get("endTime"),
            # SDMX 3.x only (#422); a 2.1 format has none, and finds none.
            sentinel_values=tuple(
                SentinelValue(
                    value=required(sentinel_el, "value"),
                    name=self.read_istring(sentinel_el),
                    description=self.read_istring(sentinel_el, "Description"),
                )
                for sentinel_el in tf_el.findall("str:SentinelValue", namespaces=self._ns)
            ),
        )

    def read_enumeration_format(self, local_rep_el: etree._Element) -> Facet | None:
        """Parse ``<str:EnumerationFormat>``, the facet constraining the codes.

        Separate from `read_representation` because it is a *second* piece of
        the same element rather than an alternative to it — a component may
        carry both an Enumeration and an EnumerationFormat.
        """
        el = local_rep_el.find("str:EnumerationFormat", namespaces=self._ns)
        return self.read_text_format(el) if el is not None else None

    def read_representation[T: ParsesUrn](
        self,
        local_rep_el: etree._Element,
        index: dict[str, object] | None = None,
        *,
        enum_cls: type[T],
    ) -> Ref[T] | Facet | None:
        """Parse a LocalRepresentation or CoreRepresentation element.

        *enum_cls* is the artefact class the ``<Enumeration>`` may name, and it
        is **not** always ``Codelist``: an SDMX 2.1 ``MeasureDimension`` is
        enumerated by a `ConceptScheme` (``ConceptSchemeReferenceType`` in the
        XSD). The default covers every other component; the cross-sectional
        measure-dimension reader passes ``ConceptScheme``.

        The value is passed through to `resolve_ref`, so a URN naming some
        other class raises `SdmxConformanceError` rather than being reified
        into a slot that cannot hold it.

        When *index* is provided the ref is resolved against it. Without
        *index* (concept CoreRepresentation parsing) an unresolved Ref is
        returned — but the class check still applies.
        """
        enum_el = local_rep_el.find("str:Enumeration", namespaces=self._ns)
        if enum_el is not None:
            if index is not None:
                return self.resolve_ref(enum_el, enum_cls)
            tag = etree.QName(enum_el).localname
            ref_el = enum_el.find("Ref")
            if ref_el is not None:
                urn = self.ref_el_to_urn(ref_el, enum_cls)
                if urn is not None:
                    _require_urn_class(urn, enum_cls, tag)
                    return Ref[T].unresolved(urn)
            text = self.urn_text(enum_el)
            if text.startswith("urn:"):
                urn = enum_cls.parse_urn(text)
                _require_urn_class(urn, enum_cls, tag)
                return Ref[T].unresolved(urn)
        tf_el = local_rep_el.find("str:TextFormat", namespaces=self._ns)
        if tf_el is not None:
            return self.read_text_format(tf_el)
        return None

    def read_enumerated_representation(
        self, local_rep_el: etree._Element, index: dict[str, object] | None = None
    ) -> Representation:
        """`read_representation` for a component a codelist *or* a `ValueList` may enumerate.

        SDMX 3.x types the ``<Enumeration>`` as ``AnyCodelistReferenceType``,
        which admits a ``codelist.ValueList=`` URN beside a ``Codelist`` one
        (#422); the URN's class says which this is. SDMX-ML 2.1 has no value
        list, so there a ValueList URN is refused as `read_representation`
        refuses any wrong class.
        """
        enum_el = local_rep_el.find("str:Enumeration", namespaces=self._ns)
        if enum_el is not None and self.names_value_list(enum_el):
            return self.read_representation(local_rep_el, index, enum_cls=ValueList)
        return self.read_representation(local_rep_el, index, enum_cls=Codelist)

    def names_value_list(self, enum_el: etree._Element) -> bool:
        """True when an SDMX 3.x ``<Enumeration>`` names a `ValueList`.

        3.x types it ``AnyCodelistReferenceType``, a URN as the element's text,
        and its closed-world check refuses a ``<Ref>`` child before this runs.
        A 2.1 ``<Enumeration>`` has only children, so its text names nothing
        and it never names a value list — which 2.1 does not have.
        """
        text = (enum_el.text or "").strip()
        return text.startswith("urn:") and text.split("=", 1)[0].endswith(".ValueList")

    def read_iso_concept_reference(self, concept_el: etree._Element) -> ISOConceptReference | None:
        """A concept's ``<str:ISOConceptReference>``, its three children required (#422)."""
        iso_el = concept_el.find("str:ISOConceptReference", namespaces=self._ns)
        if iso_el is None:
            return None
        return ISOConceptReference(
            agency=iso_el.findtext("str:ConceptAgency", default="", namespaces=self._ns),
            concept_scheme_id=iso_el.findtext("str:ConceptSchemeID", default="", namespaces=self._ns),
            concept_id=iso_el.findtext("str:ConceptID", default="", namespaces=self._ns),
        )

    def read_parent_id(self, el: etree._Element) -> str | None:
        """The `<str:Parent>` id on an item, in either wire form.

        SDMX 3.0 ships `<Parent>` as a simple text element holding the parent's
        id; SDMX 2.1 wraps it in a child `<Ref>`. Both mean the same thing, so
        both are accepted here rather than in each caller.

        Shared by codes and concepts. It was inline in `read_codelists` and
        concepts simply had no equivalent — the element was parsed by nobody
        and the parent silently lost (#307). One reader means the next item
        type that gains a parent cannot quietly get a different one.
        """
        parent_el = el.find("str:Parent", namespaces=self._ns)
        if parent_el is None:
            return None
        ref_el = parent_el.find("Ref")
        if ref_el is not None:
            return required(ref_el, "id")
        if parent_el.text and parent_el.text.strip():
            return parent_el.text.strip()
        return None

    def read_codelists(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[Codelist]:
        """Every codelist, the two SDMX 3.x geographic kinds included.

        Those have containers of their own but are codelists — their URN class
        is `Codelist` — so they are read into the same list. 2.1 has neither
        container, and finds nothing.
        """
        return [
            *self._read_codelist_kind(structures, None, Codelist, agencies, refused),
            *self._read_codelist_kind(structures, "GeographicCodelist", GeographicCodelist, agencies, refused),
            *self._read_codelist_kind(structures, "GeoGridCodelist", GeoGridCodelist, agencies, refused),
        ]

    def _read_codelist_kind(
        self,
        structures: etree._Element,
        geo_type: str | None,
        cls: type[Codelist],
        agencies: dict[str, Agency],
        refused: list[Refusal],
    ) -> list[Codelist]:
        tag = geo_type or "Codelist"
        container = structures.find(f"str:{tag}s", namespaces=self._ns)
        if container is None:
            return []

        def one(cl_el: etree._Element) -> Codelist:
            return codelist_of_kind(
                geo_type,
                cl_el.findtext("str:GridDefinition", namespaces=self._ns),
                id=required(cl_el, "id"),
                uri=cl_el.get("uri"),
                links=self.read_links(cl_el),
                maintainer=self.resolve_agency(required(cl_el, "agencyID"), agencies),
                version=cl_el.get("version", "1.0"),
                name=self.read_istring(cl_el),
                description=self.read_istring(cl_el, "Description"),
                legacy_is_final=self.read_legacy_is_final(cl_el),
                # Any codelist may hold geographic codes: they are in `Code`'s
                # substitution group, so even a plain `<str:Codelist>` admits one.
                codes=ItemList([self._read_code(code_el) for code_el in cl_el.iterchildren(*self._code_tags())]),
                annotations=self.read_annotations(cl_el),
                valid_from=self.read_datetime_attr(cl_el, "validFrom"),
                valid_to=self.read_datetime_attr(cl_el, "validTo"),
                **self.read_reference_attrs(cl_el),
                is_partial=self.read_is_partial(cl_el),
                extensions=_read_codelist_extensions(cl_el, self._ns),
            )

        return build_each_xml(container.findall(f"str:{tag}", namespaces=self._ns), one, cls, refused)

    def _code_tags(self) -> tuple[str, str, str]:
        """The three elements a codelist's code may be, in Clark notation."""
        return (self._code, self._geo_feature_set_code, self._geo_grid_code)

    def _read_code(self, code_el: etree._Element) -> Code:
        """One `<str:Code>`, or one of its two SDMX 3.x geographic substitutes."""
        tag = code_el.tag
        return code_of_kind(
            value=required(code_el, "value") if tag == self._geo_feature_set_code else None,
            geo_cell=(
                code_el.findtext("str:GeoCell", default="", namespaces=self._ns) if tag == self._geo_grid_code else None
            ),
            id=required(code_el, "id"),
            uri=code_el.get("uri"),
            links=self.read_links(code_el),
            name=self.read_istring(code_el),
            description=self.read_istring(code_el, "Description"),
            parent_id=self.read_parent_id(code_el),
            annotations=self.read_annotations(code_el),
        )

    def read_value_lists(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[ValueList]:
        """Every SDMX 3.x ``<str:ValueList>`` (#422). 2.1 has none, and finds nothing."""
        container = structures.find("str:ValueLists", namespaces=self._ns)
        if container is None:
            return []

        def one(vl_el: etree._Element) -> ValueList:
            return ValueList(
                id=required(vl_el, "id"),
                uri=vl_el.get("uri"),
                links=self.read_links(vl_el),
                maintainer=self.resolve_agency(required(vl_el, "agencyID"), agencies),
                version=vl_el.get("version", "1.0"),
                name=self.read_istring(vl_el),
                description=self.read_istring(vl_el, "Description"),
                annotations=self.read_annotations(vl_el),
                valid_from=self.read_datetime_attr(vl_el, "validFrom"),
                valid_to=self.read_datetime_attr(vl_el, "validTo"),
                **self.read_reference_attrs(vl_el),
                items=ItemList(
                    [
                        ValueItem(
                            id=required(item_el, "id"),
                            name=self.read_istring(item_el),
                            description=self.read_istring(item_el, "Description"),
                            annotations=self.read_annotations(item_el),
                        )
                        for item_el in vl_el.findall("str:ValueItem", namespaces=self._ns)
                    ]
                ),
            )

        return build_each_xml(container.findall("str:ValueList", namespaces=self._ns), one, ValueList, refused)

    def read_dataflows(
        self,
        structures: etree._Element,
        agencies: dict[str, Agency],
        refused: list[Refusal],
    ) -> list[Dataflow]:
        container = structures.find("str:Dataflows", namespaces=self._ns)
        if container is None:
            return []

        def one(df_el: etree._Element) -> Dataflow:
            structure_ref: Ref[DataStructure] | None = None
            struct_el = df_el.find("str:Structure", namespaces=self._ns)
            if struct_el is not None:
                structure_ref = self.resolve_ref(struct_el, DataStructure)
            # `DimensionConstraint` is 3.1's alone; 2.1 and 3.0 documents have
            # no such element, so this finds nothing there and needs no version
            # branch. Read here rather than in the 3.1 reader because all three
            # share this method (#355).
            dc_el = df_el.find("str:DimensionConstraint", namespaces=self._ns)
            dimension_constraint = (
                ()
                if dc_el is None
                else tuple(
                    d.text.strip()
                    for d in dc_el.findall("str:Dimension", namespaces=self._ns)
                    if d.text and d.text.strip()
                )
            )
            return Dataflow(
                id=required(df_el, "id"),
                uri=df_el.get("uri"),
                links=self.read_links(df_el),
                maintainer=self.resolve_agency(required(df_el, "agencyID"), agencies),
                version=df_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(df_el),
                name=self.read_istring(df_el),
                description=self.read_istring(df_el, "Description"),
                annotations=self.read_annotations(df_el),
                structure=structure_ref,
                dimension_constraint=dimension_constraint,
                valid_from=self.read_datetime_attr(df_el, "validFrom"),
                valid_to=self.read_datetime_attr(df_el, "validTo"),
                **self.read_reference_attrs(df_el),
            )

        return build_each_xml(container.findall("str:Dataflow", namespaces=self._ns), one, Dataflow, refused)

    def read_categories(self, parent_el: etree._Element) -> list[Category]:
        """Recursively read Category elements."""
        return [
            Category(
                id=required(cat_el, "id"),
                uri=cat_el.get("uri"),
                links=self.read_links(cat_el),
                name=self.read_istring(cat_el),
                description=self.read_istring(cat_el, "Description"),
                categories=ItemList(self.read_categories(cat_el)),
                annotations=self.read_annotations(cat_el),
            )
            for cat_el in parent_el.findall("str:Category", namespaces=self._ns)
        ]

    def read_category_schemes(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[CategoryScheme]:
        container = structures.find("str:CategorySchemes", namespaces=self._ns)
        if container is None:
            return []

        def one(cs_el: etree._Element) -> CategoryScheme:
            return CategoryScheme(
                id=required(cs_el, "id"),
                uri=cs_el.get("uri"),
                links=self.read_links(cs_el),
                maintainer=self.resolve_agency(required(cs_el, "agencyID"), agencies),
                version=cs_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(cs_el),
                name=self.read_istring(cs_el),
                description=self.read_istring(cs_el, "Description"),
                categories=ItemList(self.read_categories(cs_el)),
                annotations=self.read_annotations(cs_el),
                valid_from=self.read_datetime_attr(cs_el, "validFrom"),
                valid_to=self.read_datetime_attr(cs_el, "validTo"),
                **self.read_reference_attrs(cs_el),
                is_partial=self.read_is_partial(cs_el),
            )

        return build_each_xml(
            container.findall("str:CategoryScheme", namespaces=self._ns), one, CategoryScheme, refused
        )

    def read_reporting_categories(self, parent_el: etree._Element) -> list[ReportingCategory]:
        """Nested ``ReportingCategory`` elements, each with the structures or flows it names (GH-24)."""

        def refs(cat_el: etree._Element, tag: str) -> tuple[Ref[object], ...]:
            found = (self.resolve_ref(el, object) for el in cat_el.findall(tag, namespaces=self._ns))
            return tuple(ref for ref in found if ref is not None)

        return [
            ReportingCategory(
                id=required(cat_el, "id"),
                uri=cat_el.get("uri"),
                links=self.read_links(cat_el),
                name=self.read_istring(cat_el),
                description=self.read_istring(cat_el, "Description"),
                categories=ItemList(self.read_reporting_categories(cat_el)),
                structures=refs(cat_el, "str:StructuralMetadata"),
                flows=refs(cat_el, "str:ProvisioningMetadata"),
                annotations=self.read_annotations(cat_el),
            )
            for cat_el in parent_el.findall("str:ReportingCategory", namespaces=self._ns)
        ]

    def read_reporting_taxonomies(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[ReportingTaxonomy]:
        """``str:ReportingTaxonomies``, in every SDMX-ML version (GH-24)."""
        container = structures.find("str:ReportingTaxonomies", namespaces=self._ns)
        if container is None:
            return []

        def one(rt_el: etree._Element) -> ReportingTaxonomy:
            return ReportingTaxonomy(
                id=required(rt_el, "id"),
                uri=rt_el.get("uri"),
                links=self.read_links(rt_el),
                maintainer=self.resolve_agency(required(rt_el, "agencyID"), agencies),
                version=rt_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(rt_el),
                name=self.read_istring(rt_el),
                description=self.read_istring(rt_el, "Description"),
                categories=ItemList(self.read_reporting_categories(rt_el)),
                annotations=self.read_annotations(rt_el),
                valid_from=self.read_datetime_attr(rt_el, "validFrom"),
                valid_to=self.read_datetime_attr(rt_el, "validTo"),
                **self.read_reference_attrs(rt_el),
                is_partial=self.read_is_partial(rt_el),
            )

        return build_each_xml(
            container.findall("str:ReportingTaxonomy", namespaces=self._ns), one, ReportingTaxonomy, refused
        )

    def read_categorisations(
        self,
        structures: etree._Element,
        agencies: dict[str, Agency],
        refused: list[Refusal],
    ) -> list[Categorisation]:
        container = structures.find("str:Categorisations", namespaces=self._ns)
        if container is None:
            return []

        def one(cat_el: etree._Element) -> Categorisation:
            # Categorisation source/target are genuinely heterogeneous (source is
            # any categorisable artefact, target a Category) → Ref[object].
            source_ref: Ref[object] | None = None
            source_el = cat_el.find("str:Source", namespaces=self._ns)
            if source_el is not None:
                source_ref = self.resolve_ref(source_el, object)
            target_ref: Ref[object] | None = None
            target_el = cat_el.find("str:Target", namespaces=self._ns)
            if target_el is not None:
                target_ref = self.resolve_ref(target_el, object)
            return Categorisation(
                id=required(cat_el, "id"),
                uri=cat_el.get("uri"),
                links=self.read_links(cat_el),
                maintainer=self.resolve_agency(required(cat_el, "agencyID"), agencies),
                version=cat_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(cat_el),
                name=self.read_istring(cat_el),
                description=self.read_istring(cat_el, "Description"),
                annotations=self.read_annotations(cat_el),
                source=source_ref,
                target=target_ref,
                valid_from=self.read_datetime_attr(cat_el, "validFrom"),
                valid_to=self.read_datetime_attr(cat_el, "validTo"),
                **self.read_reference_attrs(cat_el),
            )

        return build_each_xml(
            container.findall("str:Categorisation", namespaces=self._ns), one, Categorisation, refused
        )

    def read_provision_agreements(
        self,
        structures: etree._Element,
        agencies: dict[str, Agency],
        refused: list[Refusal],
    ) -> list[ProvisionAgreement]:
        container = structures.find("str:ProvisionAgreements", namespaces=self._ns)
        if container is None:
            return []

        def one(pa_el: etree._Element) -> ProvisionAgreement:
            dataflow_ref: Ref[Dataflow] | None = None
            # SDMX 2.1 uses <StructureUsage>; SDMX 3.0 uses <Dataflow>.
            # Accept either to keep this helper shared across versions.
            ref_el = pa_el.find("str:Dataflow", namespaces=self._ns)
            if ref_el is None:
                ref_el = pa_el.find("str:StructureUsage", namespaces=self._ns)
            if ref_el is not None:
                dataflow_ref = self.resolve_ref(ref_el, Dataflow)
            provider_ref: Ref[object] | None = None
            dp_el = pa_el.find("str:DataProvider", namespaces=self._ns)
            if dp_el is not None:
                provider_ref = self.resolve_ref(dp_el, object)
            return ProvisionAgreement(
                id=required(pa_el, "id"),
                uri=pa_el.get("uri"),
                links=self.read_links(pa_el),
                maintainer=self.resolve_agency(required(pa_el, "agencyID"), agencies),
                version=pa_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(pa_el),
                name=self.read_istring(pa_el),
                description=self.read_istring(pa_el, "Description"),
                annotations=self.read_annotations(pa_el),
                dataflow=dataflow_ref,
                data_provider=provider_ref,
                valid_from=self.read_datetime_attr(pa_el, "validFrom"),
                valid_to=self.read_datetime_attr(pa_el, "validTo"),
                **self.read_reference_attrs(pa_el),
            )

        # One over a metadataflow is 2.1's metadata provision agreement, which
        # the 2.1 reader builds as one (#421).
        elements = [
            el
            for el in container.findall("str:ProvisionAgreement", namespaces=self._ns)
            if not self.provisions_metadata(el)
        ]
        return build_each_xml(elements, one, ProvisionAgreement, refused)

    def provisions_metadata(self, pa_el: etree._Element) -> bool:
        """Whether a ``<str:ProvisionAgreement>`` is over a metadataflow: 2.1's form of metadata provisioning.

        Only 2.1 can say so, its ``StructureUsage`` naming a dataflow or a
        metadataflow; 3.x has an element of its own for each (#421).
        """
        usage = pa_el.find("str:StructureUsage", namespaces=self._ns)
        if usage is None:
            return False
        ref_el = usage.find("Ref")
        if ref_el is not None:
            # Its class is all this needs. The rest of the ref is the build's
            # to check: this runs before any build, outside the catch that
            # refuses one artefact rather than failing the document (#474).
            return ref_el.get("class") == "Metadataflow"
        text = self.urn_text(usage)
        return text.startswith("urn:") and SdmxUrn.parse(text).artefact_class == "Metadataflow"

    def read_reference_period(self, cc_el: etree._Element) -> ReferencePeriod | None:
        rp_el = cc_el.find("str:ReferencePeriod", namespaces=self._ns)
        if rp_el is None:
            return None
        return ReferencePeriod(
            start_period=to_datetime(required(rp_el, "startTime"), what="<ReferencePeriod> @startTime"),
            end_period=to_datetime(required(rp_el, "endTime"), what="<ReferencePeriod> @endTime"),
        )

    def read_release_calendar(self, cc_el: etree._Element) -> ReleaseCalendar | None:
        rc_el = cc_el.find("str:ReleaseCalendar", namespaces=self._ns)
        if rc_el is None:
            return None
        periodicity_el = rc_el.find("str:Periodicity", namespaces=self._ns)
        offset_el = rc_el.find("str:Offset", namespaces=self._ns)
        tolerance_el = rc_el.find("str:Tolerance", namespaces=self._ns)
        return ReleaseCalendar(
            periodicity=periodicity_el.text if periodicity_el is not None and periodicity_el.text else "",
            offset=offset_el.text if offset_el is not None and offset_el.text else "",
            tolerance=tolerance_el.text if tolerance_el is not None and tolerance_el.text else "",
        )

    def read_concept_schemes(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[ConceptScheme]:
        # SDMX 3.0 renamed the container element Concepts → ConceptSchemes.
        container = structures.find("str:ConceptSchemes", namespaces=self._ns)
        if container is None:
            container = structures.find("str:Concepts", namespaces=self._ns)
        if container is None:
            return []

        def one(cs_el: etree._Element) -> ConceptScheme:
            concepts: list[Concept] = []
            for concept_el in cs_el.findall("str:Concept", namespaces=self._ns):
                core_rep = None
                enumeration_format = None
                core_rep_el = concept_el.find("str:CoreRepresentation", namespaces=self._ns)
                # SDMX 3.x's; a 2.1 core representation has none, so 1, 1 (#422).
                min_occurs, max_occurs = self.read_occurs(core_rep_el)
                if core_rep_el is not None:
                    core_rep = self.read_enumerated_representation(core_rep_el)
                    ef_el = core_rep_el.find("str:EnumerationFormat", namespaces=self._ns)
                    enumeration_format = self.read_text_format(ef_el) if ef_el is not None else None
                concepts.append(
                    Concept(
                        id=required(concept_el, "id"),
                        uri=concept_el.get("uri"),
                        links=self.read_links(concept_el),
                        name=self.read_istring(concept_el),
                        description=self.read_istring(concept_el, "Description"),
                        core_representation=core_rep,
                        enumeration_format=enumeration_format,
                        min_occurs=min_occurs,
                        max_occurs=max_occurs,
                        iso_concept_reference=self.read_iso_concept_reference(concept_el),
                        parent_id=self.read_parent_id(concept_el),
                        annotations=self.read_annotations(concept_el),
                    )
                )
            return ConceptScheme(
                id=required(cs_el, "id"),
                uri=cs_el.get("uri"),
                links=self.read_links(cs_el),
                maintainer=self.resolve_agency(required(cs_el, "agencyID"), agencies),
                version=cs_el.get("version", "1.0"),
                legacy_is_final=self.read_legacy_is_final(cs_el),
                name=self.read_istring(cs_el),
                description=self.read_istring(cs_el, "Description"),
                concepts=ItemList(concepts),
                annotations=self.read_annotations(cs_el),
                valid_from=self.read_datetime_attr(cs_el, "validFrom"),
                valid_to=self.read_datetime_attr(cs_el, "validTo"),
                **self.read_reference_attrs(cs_el),
                is_partial=self.read_is_partial(cs_el),
            )

        return build_each_xml(container.findall("str:ConceptScheme", namespaces=self._ns), one, ConceptScheme, refused)

    def read_data_key_sets(self, el: etree._Element) -> tuple[DataKeySet, ...]:
        """Every ``<str:DataKeySet>`` child, each with its required ``isIncluded`` (#479).

        Read flat, the keys of an excluded set came back as allowed, the
        opposite of the document, and nothing reported it.
        """
        return tuple(
            DataKeySet(
                is_included=required_flag(ks_el, "isIncluded"),
                keys=tuple(self._read_data_key(key_el) for key_el in ks_el.findall("str:Key", namespaces=self._ns)),
            )
            for ks_el in el.findall("str:DataKeySet", namespaces=self._ns)
        )

    def _read_data_key(self, key_el: etree._Element) -> DataKey:
        return DataKey(
            values=self._read_key_values(key_el),
            annotations=self.read_annotations(key_el),
            valid_from=key_el.get("validFrom"),
            valid_to=key_el.get("validTo"),
            components=tuple(
                self._read_component_value_set(el) for el in key_el.findall("str:Component", namespaces=self._ns)
            ),
        )

    def _read_key_values(self, key_el: etree._Element) -> tuple[tuple[str, str], ...]:
        """The (dimension, value) pairs of one ``<str:Key>``.

        The child lives in the *common* namespace in 2.1 and the *structure*
        namespace in 3.0/3.1, so both are tried. Reading only one silently
        produced keys with no values — a `DataKey(values=())` that looks
        populated at the set level and is empty underneath.
        """
        for prefix in ("com", "str"):
            pairs = [
                (required(kv_el, "id"), (v_el.text or "").strip())
                for kv_el in key_el.findall(f"{prefix}:KeyValue", namespaces=self._ns)
                if (v_el := kv_el.find(f"{prefix}:Value", namespaces=self._ns)) is not None
            ]
            if pairs:
                return tuple(pairs)
        return ()

    def _either(self, el: etree._Element, name: str) -> list[etree._Element]:
        """`name` children in either namespace.

        3.0 moved constraint content from `com:` to `str:`, so a reader for
        both accepts both.
        """
        return el.findall(f"str:{name}", namespaces=self._ns) + el.findall(f"com:{name}", namespaces=self._ns)

    def _read_time_range(self, selection_el: etree._Element) -> TimeRange | None:
        """`TimeRange`: `BeforePeriod` | `AfterPeriod` | `StartPeriod` + `EndPeriod` (#433)."""
        found = self._either(selection_el, "TimeRange")
        if not found:
            return None

        def bound(*names: str) -> TimeBound | None:
            for name in names:
                for el in self._either(found[0], name):
                    return TimeBound(period=(el.text or "").strip(), inclusive=flag(el, "isInclusive", default=True))
            return None

        return TimeRange(
            start=bound("StartPeriod", "AfterPeriod"),
            end=bound("EndPeriod", "BeforePeriod"),
            valid_from=found[0].get("validFrom"),
            valid_to=found[0].get("validTo"),
        )

    def _values(self, selection_el: etree._Element) -> frozenset[RegionValue]:
        """A value set's values with their qualifiers (#422): cascade, language, validity."""
        return frozenset(
            RegionValue(
                value=v.text,
                cascade=(
                    to_enum(CascadeSelection, cascade, what="<Value> @cascadeValues")
                    if (cascade := v.get("cascadeValues")) is not None
                    else None
                ),
                lang=optional_xml_tag(v, "Value"),
                valid_from=v.get("validFrom"),
                valid_to=v.get("validTo"),
            )
            for v in self._either(selection_el, "Value")
            if v.text
        )

    def _read_cube_region(self, region_el: etree._Element) -> CubeRegion:
        """One `CubeRegion`, with its time ranges and component value sets.

        Both were dropped until #433: a key's `TimeRange`, and 2.1's
        `com:Attribute` / 3.0's `str:Component`.

        A value set's own ``include`` is read too: ``"false"`` excludes its
        values, and was read as an inclusion until #422.
        """
        keys = tuple(
            KeyValue(
                dimension_id=required(el, "id"),
                values=self._values(el),
                time_range=self._read_time_range(el),
                include=flag(el, "include", default=True),
                remove_prefix=flag(el, "removePrefix"),
                valid_from=el.get("validFrom"),
                valid_to=el.get("validTo"),
            )
            for el in self._either(region_el, "KeyValue")
        )
        components = tuple(
            self._read_component_value_set(el)
            for el in self._either(region_el, "Component") + self._either(region_el, "Attribute")
        )
        return CubeRegion(
            include=flag(region_el, "include", default=True),
            keys=keys,
            components=components,
            annotations=self.read_annotations(region_el),
        )

    def _read_component_value_set(self, el: etree._Element) -> ComponentValueSet:
        """One ``<Component>`` — a cube region's or, in 3.x, a data key's (#422)."""
        return ComponentValueSet(
            component_id=required(el, "id"),
            values=self._values(el),
            time_range=self._read_time_range(el),
            include=flag(el, "include", default=True),
            remove_prefix=flag(el, "removePrefix"),
        )

    def constrains_metadata(self, cc_el: etree._Element) -> bool:
        """`constrains_metadata`, kept as the method the 2.1 reader calls.

        A 2.1 one was once read as a *data* constraint, its attachment and
        metadata regions dropped, and nothing reported (#422).
        """
        return constrains_metadata(cc_el)

    def read_constraint_attachment(self, att_el: etree._Element | None) -> ConstraintAttachment:
        """A ``<str:ConstraintAttachment>``, every alternative and every artefact in it (#422).

        Until #422 the first structure, flow, agreement or provider was kept and
        the rest — further artefacts, data sources, 2.1's data sets — dropped.
        What is read is not checked for the schema's choice; `validate` does that.
        """
        if att_el is None:
            return ConstraintAttachment()
        ns = self._ns
        attached = att_el

        def refs(tag: str) -> tuple[Ref[object], ...]:
            found = (self.resolve_ref(el, object) for el in attached.findall(f"str:{tag}", namespaces=ns))
            return tuple(ref for ref in found if ref is not None)

        provider_el = att_el.find("str:DataProvider", namespaces=ns)
        return ConstraintAttachment(
            data_provider=self.resolve_ref(provider_el, object) if provider_el is not None else None,
            data_sets=tuple(self._read_data_set_reference(el) for el in att_el.findall("str:DataSet", namespaces=ns)),
            simple_data_sources=tuple(
                (el.text or "").strip() for el in att_el.findall("str:SimpleDataSource", namespaces=ns)
            ),
            data_structures=refs("DataStructure"),
            dataflows=refs("Dataflow"),
            provision_agreements=refs("ProvisionAgreement"),
            queryable_data_sources=tuple(
                self._read_queryable_data_source(el) for el in att_el.findall("str:QueryableDataSource", namespaces=ns)
            ),
        )

    def _read_data_set_reference(self, el: etree._Element) -> DataSetReference:
        """2.1's ``<str:DataSet>``: a ``com:DataProvider`` and a ``com:ID``."""
        provider_el = el.find("com:DataProvider", namespaces=self._ns)
        provider = self.resolve_ref(provider_el, object) if provider_el is not None else None
        if provider is None:
            detail = "SetReferenceType requires a <com:DataProvider>; this names none"
            raise SdmxConformanceError(etree.QName(el).localname, detail)
        return DataSetReference(
            data_provider=provider, id=(el.findtext("com:ID", default="", namespaces=self._ns)).strip()
        )

    def _read_queryable_data_source(self, el: etree._Element) -> QueryableDataSource:
        """A ``<str:QueryableDataSource>`` — ``QueryableDataSourceType`` in every version."""
        ns = self._ns
        return QueryableDataSource(
            data_url=el.findtext("com:DataURL", default="", namespaces=ns).strip(),
            is_rest_datasource=required_flag(el, "isRESTDatasource"),
            is_web_service_datasource=required_flag(el, "isWebServiceDatasource"),
            wsdl_url=el.findtext("com:WSDLURL", namespaces=ns),
            wadl_url=el.findtext("com:WADLURL", namespaces=ns),
        )

    def read_constraints(
        self,
        structures: etree._Element,
        agencies: dict[str, Agency],
        refused: list[Refusal],
    ) -> list[DataConstraint]:
        """Parse Constraints — DataConstraint (3.0+) and ContentConstraint (2.1).

        SDMX 3.0 split the unified Constraints container into DataConstraints
        and MetadataConstraints. Accept either container name for robustness.
        """
        containers = [
            c
            for c in (
                structures.find("str:DataConstraints", namespaces=self._ns),
                structures.find("str:Constraints", namespaces=self._ns),
            )
            if c is not None
        ]
        if not containers:
            return []
        # SDMX 3.0 renamed ContentConstraint → DataConstraint; handle both element names
        cc_els: list[etree._Element] = []
        for container in containers:
            cc_els.extend(container.findall("str:DataConstraint", namespaces=self._ns))
            # A content constraint on metadata is `read_content_metadata_constraints`'s.
            cc_els.extend(
                cc_el
                for cc_el in container.findall("str:ContentConstraint", namespaces=self._ns)
                if not self.constrains_metadata(cc_el)
            )

        def one(cc_el: etree._Element) -> DataConstraint:
            attach = self.read_constraint_attachment(cc_el.find("str:ConstraintAttachment", namespaces=self._ns))

            regions = [
                self._read_cube_region(region_el) for region_el in cc_el.findall("str:CubeRegion", namespaces=self._ns)
            ]

            return DataConstraint(
                id=required(cc_el, "id"),
                uri=cc_el.get("uri"),
                links=self.read_links(cc_el),
                maintainer=self.resolve_agency(required(cc_el, "agencyID"), agencies),
                version=cc_el.get("version", "1.0"),
                name=self.read_istring(cc_el),
                description=self.read_istring(cc_el, "Description"),
                legacy_is_final=self.read_legacy_is_final(cc_el),
                constraint_type=_read_constraint_type(cc_el),
                attachment=attach,
                regions=tuple(regions),
                data_key_sets=self.read_data_key_sets(cc_el),
                reference_period=self.read_reference_period(cc_el),
                release_calendar=self.read_release_calendar(cc_el),
                annotations=self.read_annotations(cc_el),
                valid_from=self.read_datetime_attr(cc_el, "validFrom"),
                valid_to=self.read_datetime_attr(cc_el, "validTo"),
                **self.read_reference_attrs(cc_el),
            )

        return build_each_xml(cc_els, one, DataConstraint, refused)

    def read_metadata_constraints(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[MetadataConstraint]:
        """SDMX-ML 3.x's ``<str:MetadataConstraints>`` (GH-23), each refused alone as an artefact is."""
        container = structures.find("str:MetadataConstraints", namespaces=self._ns)
        elements = container.findall("str:MetadataConstraint", namespaces=self._ns) if container is not None else []

        def one(el: etree._Element) -> MetadataConstraint:
            return MetadataConstraint(
                id=required(el, "id"),
                uri=el.get("uri"),
                maintainer=self.resolve_agency(required(el, "agencyID"), agencies),
                version=el.get("version", "1.0"),
                name=self.read_istring(el),
                description=self.read_istring(el, "Description"),
                legacy_is_final=self.read_legacy_is_final(el),
                attachment=self.read_metadata_constraint_attachment(
                    el.find("str:ConstraintAttachment", namespaces=self._ns)
                ),
                regions=tuple(
                    self.read_metadata_target_region(region_el)
                    for region_el in el.findall("str:MetadataTargetRegion", namespaces=self._ns)
                ),
                release_calendar=self.read_release_calendar(el),
                annotations=self.read_annotations(el),
                valid_from=self.read_datetime_attr(el, "validFrom"),
                valid_to=self.read_datetime_attr(el, "validTo"),
                links=self.read_links(el),
                **self.read_reference_attrs(el),
            )

        return build_each_xml(elements, one, MetadataConstraint, refused)

    def read_content_metadata_constraints(
        self, structures: etree._Element, agencies: dict[str, Agency], refused: list[Refusal]
    ) -> list[MetadataConstraint]:
        """SDMX-ML 2.1's content constraints on metadata, read as `MetadataConstraint`s (GH-23).

        Its attachment reads as 3.x's, a data provider as the metadata provider
        it stands for and a provision agreement as a metadata provision
        agreement (#421). A region's report and metadata target are 2.1's
        report layer, which the writer takes back from the MSD; its key values
        on target objects, a metadata key set and a metadata-set attachment
        have no 3.x form, and `formats.sdmx_ml._losses` records them. An Actual
        one is refused.
        """
        container = structures.find("str:Constraints", namespaces=self._ns)
        elements: list[etree._Element] = []
        for el in container.findall("str:ContentConstraint", namespaces=self._ns) if container is not None else ():
            if not self.constrains_metadata(el):
                continue
            if _read_constraint_type(el) is ConstraintType.ACTUAL:
                refuse_xml(el, MetadataConstraint, ACTUAL_METADATA_CONSTRAINT, refused)
            else:
                elements.append(el)

        def one(el: etree._Element) -> MetadataConstraint:
            return MetadataConstraint(
                id=required(el, "id"),
                uri=el.get("uri"),
                maintainer=self.resolve_agency(required(el, "agencyID"), agencies),
                version=el.get("version", "1.0"),
                name=self.read_istring(el),
                description=self.read_istring(el, "Description"),
                legacy_is_final=self.read_legacy_is_final(el),
                attachment=self._read_21_metadata_attachment(el.find("str:ConstraintAttachment", namespaces=self._ns)),
                regions=tuple(
                    self.read_metadata_target_region(region_el)
                    for region_el in el.findall("str:MetadataTargetRegion", namespaces=self._ns)
                ),
                release_calendar=self.read_release_calendar(el),
                annotations=Annotations([a for a in self.read_annotations(el) if a.type != METADATA_CONSTRAINT_TYPE]),
                valid_from=self.read_datetime_attr(el, "validFrom"),
                valid_to=self.read_datetime_attr(el, "validTo"),
                **self.read_reference_attrs(el),
            )

        return build_each_xml(elements, one, MetadataConstraint, refused)

    def _read_21_metadata_attachment(self, att_el: etree._Element | None) -> MetadataConstraintAttachment:
        """A 2.1 metadata constraint's attachment, read into 3.x's alternatives."""
        if att_el is None:
            return MetadataConstraintAttachment()
        ns = self._ns
        attached = att_el

        def refs(tag: str) -> tuple[Ref[object], ...]:
            found = (self.resolve_ref(el, object) for el in attached.findall(f"str:{tag}", namespaces=ns))
            return tuple(ref for ref in found if ref is not None)

        provider_el = att_el.find("str:DataProvider", namespaces=ns)
        provider = self.resolve_ref(provider_el, object) if provider_el is not None else None
        return MetadataConstraintAttachment(
            # The metadata provider of the same id, as `sdmx_ml21._providers` maps it (#421); not
            # imported from there, whose package imports this module.
            metadata_provider=None
            if provider is None
            else Ref[object].unresolved(
                cast(
                    "SdmxUrn[object]",
                    MetadataProvider.urn_for(
                        agency=provider.urn.agency, id=provider.urn.item_id or "", version=provider.urn.version
                    ),
                )
            ),
            simple_data_sources=tuple(
                (el.text or "").strip() for el in att_el.findall("str:SimpleDataSource", namespaces=ns)
            ),
            metadata_structures=refs("MetadataStructure"),
            metadataflows=refs("Metadataflow"),
            metadata_provision_agreements=tuple(
                Ref[object].unresolved(attrs.evolve(ref.urn, artefact_class="MetadataProvisionAgreement"))
                for ref in refs("ProvisionAgreement")
            ),
            queryable_data_sources=tuple(
                self._read_queryable_data_source(el) for el in att_el.findall("str:QueryableDataSource", namespaces=ns)
            ),
        )

    def read_metadata_target_region(self, el: etree._Element) -> MetadataTargetRegion:
        """One ``MetadataTargetRegion``: a value set per metadata attribute, ``Component`` or 2.1's ``Attribute``."""
        return MetadataTargetRegion(
            include=flag(el, "include", default=True),
            components=tuple(
                self._read_component_value_set(child)
                for child in self._either(el, "Component") + self._either(el, "Attribute")
            ),
            valid_from=el.get("validFrom"),
            valid_to=el.get("validTo"),
        )

    def read_metadata_constraint_attachment(self, att_el: etree._Element | None) -> MetadataConstraintAttachment:
        """A metadata constraint's ``<str:ConstraintAttachment>``, every alternative in it."""
        if att_el is None:
            return MetadataConstraintAttachment()
        ns = self._ns
        attached = att_el

        def refs(tag: str) -> tuple[Ref[object], ...]:
            found = (self.resolve_ref(el, object) for el in attached.findall(f"str:{tag}", namespaces=ns))
            return tuple(ref for ref in found if ref is not None)

        provider_el = att_el.find("str:MetadataProvider", namespaces=ns)
        return MetadataConstraintAttachment(
            metadata_provider=self.resolve_ref(provider_el, object) if provider_el is not None else None,
            metadata_sets=refs("MetadataSet"),
            simple_data_sources=tuple(
                (el.text or "").strip() for el in att_el.findall("str:SimpleDataSource", namespaces=ns)
            ),
            metadata_structures=refs("MetadataStructure"),
            metadataflows=refs("Metadataflow"),
            metadata_provision_agreements=refs("MetadataProvisionAgreement"),
            queryable_data_sources=tuple(
                self._read_queryable_data_source(el) for el in att_el.findall("str:QueryableDataSource", namespaces=ns)
            ),
        )

    def read_availability_constraints(
        self, structures: etree._Element, refused: list[Refusal]
    ) -> list[AvailabilityConstraint]:
        """SDMX-ML 3.1's ``<str:AvailabilityConstraints>`` (#421).

        Each is refused alone, as an artefact is (#435), and named by its
        position: it has no id, agency or version to name it by.
        """
        container = structures.find("str:AvailabilityConstraints", namespaces=self._ns)
        if container is None:
            return []
        built: list[AvailabilityConstraint] = []
        for n, el in enumerate(container.findall("str:AvailabilityConstraint", namespaces=self._ns), start=1):
            try:
                check_artefact(el)
                built.append(self._read_availability_constraint(el))
            except SdmxConformanceError as exc:
                name = AvailabilityConstraint.__name__
                refused.append(Refusal(artefact_class=name, urn=f"{name}[{n}]", reason=str(exc)))
        return built

    def _read_availability_constraint(self, el: etree._Element) -> AvailabilityConstraint:
        region_el = el.find("str:CubeRegion", namespaces=self._ns)
        if region_el is None:
            detail = "AvailabilityConstraintType requires a <CubeRegion>"
            raise SdmxConformanceError(etree.QName(el).localname, detail)
        return AvailabilityConstraint(
            attachment=self.read_constraint_attachment(el.find("str:ConstraintAttachment", namespaces=self._ns)),
            region=self._read_cube_region(region_el),
            series_count=_count(el, "seriesCount"),
            obs_count=_count(el, "obsCount"),
            annotations=self.read_annotations(el),
        )


def _count(el: etree._Element, attr: str) -> int | None:
    """An ``xs:int`` count attribute, or None when absent."""
    raw = el.get(attr)
    return None if raw is None else to_int(raw, what=f"@{attr}")


def _read_constraint_type(cc_el: etree._Element) -> ConstraintType:
    """The constraint's role, as the enum, or a conformance error.

    SDMX 3.0 spells it `role` and 2.1 spells it `type`; either may hold a
    value the enumeration does not permit. `ConstraintType.parse` then raises a
    bare `ValueError`, which is right for a caller constructing the model
    directly and wrong at a format boundary — a reader's contract is that a
    document contradicting the schema surfaces as `SdmxConformanceError`, and
    `parse()` promises to raise nothing else.

    The fuzzer reached it with `type=""`, which slips past the `or` below
    because an empty string is falsy and then fails the enum lookup.

    Absent, the value is each version's own: 2.1's ``@type`` is optional with
    ``default="Actual"`` (`SDMXStructureConstraint.xsd`), and was read as
    Allowed until #475. 3.1 has no ``@role`` at all, its Actual content moving
    to `AvailabilityConstraint`, so a `DataConstraint` there is Allowed. 3.0
    requires ``@role``, so a missing one is an assumption, #474's to record.
    """
    absent = "Actual" if BY_STRUCTURE_NS.get(etree.QName(cc_el).namespace or "") == "2.1" else "Allowed"
    role = cc_el.get("role") or cc_el.get("type", absent)
    try:
        return ConstraintType.parse(role)
    except ValueError as exc:
        attribute = "role" if cc_el.get("role") is not None else "type"
        raise SdmxConformanceError(
            etree.QName(cc_el).localname,
            f"{attribute}={role!r} on constraint {cc_el.get('id', '')!r} is not a "
            f"value the SDMX schema permits; expected Allowed or Actual.",
        ) from exc


def _read_codelist_extensions(cl_el: etree._Element, ns: dict[str, str]) -> tuple[CodelistExtension, ...]:
    """Parse zero-or-more ``<str:CodelistExtension>`` children of a Codelist.

    SDMX 3.0 / 3.1 only — the element doesn't exist in 2.1, so the helper
    returns an empty tuple when called on a 2.1 codelist. Order is
    preserved per the XSD's precedence guidance.
    """
    out: list[CodelistExtension] = []
    for ext_el in cl_el.findall("str:CodelistExtension", namespaces=ns):
        cl_ref_el = ext_el.find("str:Codelist", namespaces=ns)
        if cl_ref_el is None or cl_ref_el.text is None:
            continue
        urn_text = cl_ref_el.text.strip()
        if not urn_text.startswith("urn:"):
            continue
        codelist_ref = Ref[Codelist].unresolved(Codelist.parse_urn(urn_text))

        selection: CodeSelection | None = None
        sel_el = ext_el.find("str:InclusiveCodeSelection", namespaces=ns)
        mode = InclusionMode.INCLUDE
        if sel_el is None:
            sel_el = ext_el.find("str:ExclusiveCodeSelection", namespaces=ns)
            mode = InclusionMode.EXCLUDE
        if sel_el is not None:
            members: list[MemberValue] = []
            for mv_el in sel_el.findall("str:MemberValue", namespaces=ns):
                if mv_el.text is None:
                    continue
                cascade_attr = mv_el.get("cascadeValues")
                cascade = (
                    to_enum(CascadeSelection, cascade_attr, what="<MemberValue> @cascadeValues")
                    if cascade_attr is not None
                    else None
                )
                members.append(MemberValue(value=mv_el.text.strip(), cascade=cascade))
            selection = CodeSelection(mode=mode, members=tuple(members))

        out.append(CodelistExtension(codelist=codelist_ref, selection=selection, prefix=ext_el.get("prefix")))
    return tuple(out)
