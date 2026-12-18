"""What the SDMX-ML 2.1, 3.0 and 3.1 readers and writers share.

The `xs:boolean` flag readers, the text-type defaults each version states, the
metadata-constraint mark, reference field shapes and the section table. The
reader is `ReaderHelpers` (`_read_helpers.py`) and the writer `WriterHelpers`
(`_write_helpers.py`); the version modules construct each once with their
namespace triple.
"""

from collections.abc import Callable, Generator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from decimal import Decimal
from typing import Any, Literal, NamedTuple

from lxml import etree
from typing_extensions import TypedDict

from sdmxlib.formats.sdmx_ml._closed_world import required
from sdmxlib.model.concept import Concept
from sdmxlib.model.hierarchy import Level
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref
from sdmxlib.model.representation import Facet
from sdmxlib.model.validation import SdmxConformanceError

#: ``<com:AnnotationType>`` the 2.1 writer puts on a ``ContentConstraint`` that
#: constrains metadata when nothing else in it says so (GH-23): one attached to a
#: provider or an agreement, with no region, reads the same as a data constraint.
#: The reader reads a marked one as a `MetadataConstraint` and drops the mark.
METADATA_CONSTRAINT_TYPE = "sdmxlib:metadata-constraint"


#: Why a 2.1 attachment constraint on metadata is refused (`ReaderHelpers.constrains_metadata`). A
#: 2.1 content constraint on metadata reads as a `MetadataConstraint` (GH-23).
METADATA_CONSTRAINT = (
    "a 2.1 attachment constraint on metadata, which sdmxlib does not read; a content constraint on "
    "metadata reads as a MetadataConstraint"
)


def constrains_metadata(cc_el: etree._Element) -> bool:
    """Whether a 2.1 ``ContentConstraint`` or ``AttachmentConstraint`` constrains metadata.

    2.1 uses each class for data and metadata alike; which one an instance is
    shows only in what it attaches to and what it holds.
    """
    attached = cc_el.xpath(
        "*[local-name()='ConstraintAttachment']/*[local-name()='MetadataStructure' or "
        "local-name()='Metadataflow' or local-name()='MetadataSet']"
    )
    held = cc_el.xpath("*[local-name()='MetadataKeySet' or local-name()='MetadataTargetRegion']")
    marked = cc_el.xpath(
        "*[local-name()='Annotations']/*[local-name()='Annotation']/*[local-name()='AnnotationType']"
        f"[normalize-space(.)='{METADATA_CONSTRAINT_TYPE}']"
    )
    return bool(attached) or bool(held) or bool(marked)


class SectionEntry(NamedTuple):
    """One (message attribute, per-item writer) pair for a writer's section table.

    Storage erases the artefact type to `Any`, but entries are built through
    `section_entry`, which binds the two sides to one type variable — so the
    erasure happens *after* the pairing has been checked, at the one place the
    mistake is actually made. See #210.
    """

    # Erased per-entry type parameter — see the sibling in sdmx_json/writer.py.
    # One section also passes the *message* itself (SDMX-ML 2.1 wraps
    # hierarchies in a single container), so no artefact bound would fit.
    get: Callable[[StructureMessage], Sequence[Any]]
    write: Callable[[etree._Element, Any], None]


def section_entry[T](
    get: Callable[[StructureMessage], Sequence[T]],
    write: Callable[[etree._Element, T], None],
) -> SectionEntry:
    """Pair a message accessor with the writer for the artefacts it yields.

    ``T`` is inferred from *both* arguments, so a getter and writer that
    disagree are a type error rather than an ``AttributeError`` deep inside
    ``write()``. The getter also replaces a ``getattr(msg, "name")`` lookup,
    which no annotation was ever checking.

    Args:
        get: Reads one artefact collection off the message.
        write: Appends one of those artefacts to a parent element.

    Returns:
        The type-erased entry for a section table.
    """
    return SectionEntry(get, write)


def xsd_num(value: float | None) -> str | None:
    """Render a numeric facet bound as an XSD attribute value, passing None through.

    Formats via `Decimal` rather than ``str`` because the XSD types these
    bounds ``xs:decimal``, which forbids exponent notation — and Python's
    ``str`` switches to it below about 1e-4 and above 1e16. ``str(3.36e-33)``
    produced ``"3.359122329597789e-33"``, which every SDMX-ML version rejects
    (#224). ``Decimal(str(v))`` round-trips the float's repr exactly, so
    ordinary values are unchanged.

    Args:
        value: The bound, or None.

    An integral value is rendered without a fractional part. That is not
    cosmetic: ``EnumerationFormat`` restricts ``startValue`` / ``endValue`` to
    ``xs:integer`` where ``TextFormat`` allows ``xs:decimal``, so ``0.0``
    is rejected there and ``0`` is accepted by both (#243).

    Returns:
        A decimal literal without an exponent, or None.
    """
    if value is None:
        return None
    number = Decimal(str(value))
    return format(number.to_integral_value(), "f") if number == number.to_integral_value() else format(number, "f")


#: How a text format's ``isMultiLingual`` applies, by the type its context
#: gives it (#503): a basic component's (`BasicComponentTextFormatType`) may
#: be multilingual, defaulting as `MULTILINGUAL_DEFAULT` says; every other
#: text format prohibits it.
type TextKind = Literal["basic", "other"]


#: The element that owns a ``TextFormat`` → whether its type is the basic
#: one. SDMX-ML 2.1 gives a data structure's components the simple type and
#: 3.x an attribute and a measure the basic one.
_BASIC: dict[str, frozenset[str]] = {
    "2.1": frozenset({"Concept", "MetadataAttribute"}),
    "3.x": frozenset({"Concept", "MetadataAttribute", "Attribute", "Measure"}),
}


#: An SDMX-ML 3.x attribute a writer states at its schema default when asked,
#: for a consumer that reads its absence wrongly. Output is otherwise minimal
#: (#503), so each name here is a consumer's misreading, recorded:
#:
#: - ``"MetadataAttribute/@maxOccurs"``: FMR 12.5.0 reads a metadata
#:   attribute with no ``maxOccurs`` as unbounded, where the XSD defaults it
#:   to 1, and serves ``0..1`` back as ``0..unbounded`` (GH-443).
type StatedDefault = Literal["MetadataAttribute/@maxOccurs"]


#: Every `StatedDefault`, to refuse a name the type does not have at run time.
STATED_DEFAULTS: frozenset[StatedDefault] = frozenset({"MetadataAttribute/@maxOccurs"})


#: What ``TextFormatType`` defaults ``isMultiLingual`` to: SDMX 3.1 flipped it (#503).
MULTILINGUAL_DEFAULT: dict[str, bool] = {"2.1": True, "3.0": True, "3.1": False}


#: The element that owns a ``TextFormat`` → the ``textType`` its type defaults
#: or fixes (#503). A reader fills it in when absent, and a writer leaves it out.
_TEXT_TYPE: dict[str, dict[str, str]] = {
    "2.1": {
        "Concept": "String",
        "MetadataAttribute": "String",
        "Dimension": "String",
        "Attribute": "String",
        "PrimaryMeasure": "String",
        "TimeDimension": "ObservationalTimePeriod",
        "ReportPeriodTarget": "ObservationalTimePeriod",
        "ReportingYearStartDay": "MonthDay",
        "KeyDescriptorValuesTarget": "KeyValues",
        "DataSetTarget": "DataSetReference",
        "ConstraintContentTarget": "AttachmentConstraintReference",
        "IdentifiableObjectTarget": "IdentifiableReference",
    },
    "3.x": {
        "Concept": "String",
        "MetadataAttribute": "String",
        "Attribute": "String",
        "Measure": "String",
        "Dimension": "String",
        "TimeDimension": "ObservationalTimePeriod",
    },
}


def _owner(tag: str, holder: etree._Element) -> str:
    """The name of the element a ``TextFormat`` under `holder` describes; a map target's is ``ToTextFormat``."""
    if tag == "ToTextFormat":
        return "ToTextFormat"
    if tag != "TextFormat":
        return ""
    owner = holder.getparent()
    return etree.QName(owner).localname if owner is not None else ""


def text_kind(version: str, tag: str, holder: etree._Element) -> TextKind:
    """Whether the text format `tag` under `holder` is a basic component's, which may be multilingual (#503).

    Read off the tree, so the reader and the writer, which is building the
    same tree, agree without being told. A 2.1 ``ToTextFormat`` is typed
    `TextFormatType`, whose defaults are the basic ones.
    """
    owner = _owner(tag, holder)
    basic = owner == "ToTextFormat" or owner in _BASIC["2.1" if version == "2.1" else "3.x"]
    return "basic" if basic else "other"


def text_type_default(version: str, tag: str, holder: etree._Element) -> str | None:
    """The ``textType`` the text format `tag` under `holder` defaults or fixes; None if it has none (#503)."""
    owner = _owner(tag, holder)
    if owner == "ToTextFormat":
        return "String"
    return _TEXT_TYPE["2.1" if version == "2.1" else "3.x"].get(owner)


def core_enumeration_format(concept: Concept) -> Facet | None:
    """A concept's `enumeration_format`, where its core representation can carry one.

    ``ConceptRepresentation`` puts ``EnumerationFormat`` beside an
    ``Enumeration`` only; a text format leaves nowhere to write it (#422).
    """
    return concept.enumeration_format if isinstance(concept.core_representation, Ref) else None


def coding_format_attrs(facet: Facet) -> dict[str, str]:
    """A level's coding format as the attributes `CodingTextFormatType` permits.

    A restriction of the ordinary text format: `decimals`, `isMultiLingual` and
    the three time facets are prohibited, and `gaps.py` reports them. The
    numeric bounds go through `xsd_num`, because the type makes them
    ``xs:positiveInteger`` and ``str(1.0)`` is ``"1.0"``, which it rejects
    (#243, #364). Shared by the 2.1 and 3.x writers, which each had a copy.
    """
    attrs_out: dict[str, str | None] = {
        "textType": str(facet.type) if facet.type is not None else None,
        "isSequence": xsd_bool(value=facet.is_sequence),
        "minLength": xsd_num(facet.min_length),
        "maxLength": xsd_num(facet.max_length),
        "startValue": xsd_num(facet.start_value),
        "endValue": xsd_num(facet.end_value),
        "minValue": xsd_num(facet.min_value),
        "maxValue": xsd_num(facet.max_value),
        "pattern": facet.pattern,
        "interval": xsd_num(facet.interval),
    }
    return {name: value for name, value in attrs_out.items() if value is not None}


def xsd_bool(*, value: bool | None) -> str | None:
    """Render a boolean facet flag as XSD ``true``/``false``, passing None through.

    Keyword-only because FBT001 rejects a boolean positional parameter, and the
    rule is worth keeping on rather than suppressing for one formatter.
    """
    return None if value is None else ("true" if value else "false")


class ReferenceFields(TypedDict):
    """`ReferenceAttrs`' keys, open, for a shape that adds to them (PEP 728).

    A closed TypedDict cannot gain keys, so what extends these extends this.
    """

    is_external_reference: bool
    service_url: str | None
    structure_url: str | None
    is_partial_language: bool


class ReferenceAttrs(ReferenceFields, closed=True):
    """The external-reference keywords every maintainable's constructor takes (#422).

    Closed (PEP 728): unpacked into constructors, and only a closed TypedDict
    is known to hold no other key.
    """


def component_id(el: etree._Element, concept: Ref[Concept] | None) -> str:
    """A component's ``@id``, or its concept's: the schema's default when it is omitted (#477).

    ``ComponentBaseType`` makes the id optional in 2.1, 3.0 and 3.1: "if this
    identifier is not supplied, then it is assumed to be the same as the
    identifier of the concept referenced from the concept identity". Read as
    ``""``, a conformant component was refused for an empty id, or kept with one.

    Raises:
        SdmxConformanceError: If the component states neither an id nor a concept to take one from.
    """
    stated = el.get("id")
    if stated is not None:
        return stated
    if concept is not None and concept.urn.item_id:
        return concept.urn.item_id
    element = etree.QName(el).localname
    detail = "a component without @id takes its concept's id, and this one has no ConceptIdentity"
    raise SdmxConformanceError(element, detail)


#: Hierarchy URN → the id of the 2.1 `HierarchicalCodelist` written around it,
#: for the duration of one 2.1 `write`. A reference to a hierarchy node must name
#: that container (`HierarchicalCodeRefType@maintainableParentID`) as well as
#: the hierarchy (`@containerID`), and only the message knows which declared
#: container claims a hierarchy. A context variable rather than writer state:
#: `WriterHelpers` is one shared instance per format, and writes may overlap.
HCL_OF: ContextVar[Mapping[str, str] | None] = ContextVar("sdmxlib_hcl_of", default=None)


@contextmanager
def hierarchy_containers(hcl_of: Mapping[str, str]) -> Generator[None]:
    """Make *hcl_of* the hierarchy → HCL id map for references written inside."""
    token = HCL_OF.set(hcl_of)
    try:
        yield
    finally:
        HCL_OF.reset(token)


#: `xs:boolean`'s lexical space: ``1`` and ``0`` are as valid as the words.
#: Read inline at a dozen sites, four rules had grown up, and ``leveled="1"``
#: read false while ``isInclusive="0"`` read true (#458).
_XS_BOOLEAN = {"true": True, "1": True, "false": False, "0": False}


def optional_flag(el: etree._Element, attribute: str) -> bool | None:
    """An `xs:boolean` attribute with no default: None when absent, or not a boolean."""
    value = el.get(attribute)
    return None if value is None else _XS_BOOLEAN.get(value.strip().lower())


def required_flag(el: etree._Element, attribute: str) -> bool:
    """A required `xs:boolean` attribute: absent is refused, as `required` refuses it."""
    return _XS_BOOLEAN.get(required(el, attribute).strip().lower(), False)


def node_level(levels_by_id: Mapping[str, Level], level_id: str) -> Level | None:
    """The level a hierarchical code names, or None when its hierarchy defines no such level (#501).

    A reference to nothing cannot be held, so the node is read with no level.
    It is not dropped silently, which is what both readers did before #458:
    `_losses.LOSSES` counts each such reference, so the read records it on
    `StructureMessage.lost` and `lossless=True` refuses it. Refusing the
    hierarchy instead (#458) cost the whole tree for one reference per node.
    IMF's 99 hierarchies name levels `0` to `5` and define none.
    """
    return levels_by_id.get(level_id)


def flag(el: etree._Element, attribute: str, *, default: bool = False) -> bool:
    """An `xs:boolean` attribute, `default` when absent — the schema's default, false unless it says otherwise."""
    value = optional_flag(el, attribute)
    return default if value is None else value
