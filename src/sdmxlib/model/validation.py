"""Validate domain objects against SDMX structural rules.

Three places, by what a rule's answer depends on (#492):

- **The artefact alone** — unique item ids, parents that exist, a concept on
  every component, and the rest of `_DISPATCH` — runs as the artefact is
  built: each class registers its rules with `_invariants`, and its
  constructor and `attrs.evolve` raise ``ValidationError``. A value alone
  (an id, a version, a name) is `_rules`', a field validator.
- **The message** — ``validate(msg)``: its references resolve
  (``validate_references``) and no artefact is in it twice.
- **The target format** — ``check_serialisable``, which `serialize` runs.

This module holds the artefact rules and `validate`. It re-exports the public
names of `_references` (reference resolution), `_advisories` (what the IM
states and no wire schema enforces), and `_serialisable` (what each wire
format refuses); `_shared_checks` holds the checks `validate` and
`check_serialisable` both run.

Example:
    import sdmxlib as sl

    try:
        sl.validate(msg)
    except sl.ReferenceValidationError as e:
        for issue in e.issues:
            print(issue)
"""

from collections.abc import Sequence
from typing import Any

from sdmxlib.model._advisories import (
    check_constraint_values,
    check_evolving_structure_constraints,
    check_metadata_usages,
    check_sentinel_values,
    metadata_set_advisories,
    metadata_sets_advisories,
    partial_scheme_advisories,
)
from sdmxlib.model._facets import FacetChecker
from sdmxlib.model._invariants import advise, register, register_advisory
from sdmxlib.model._references import ReferenceIssue, ReferenceValidationError, reference_issues, validate_references
from sdmxlib.model._rules import (
    AGENCY_PATTERN,
    ID_PATTERN,
    ID_RE,
    NCNAME_PATTERN,
    name_problem,
)
from sdmxlib.model._serialisable import (
    DEVIATIONS,
    Deviation,
    check_metadata_serialisable,
    check_serialisable,
    check_writable,
)
from sdmxlib.model._shared_checks import (
    FIXED_SCHEME_VERSION,
    TIME_DATA_TYPES,
    check_duplicate_maintainables,
    no_sentinels,
)
from sdmxlib.model._tree import sibling_duplicates
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.category import CategoryScheme
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.concept import ConceptScheme
from sdmxlib.model.constraint import (
    AttachmentConstraint,
    ComponentValueSet,
    ConstraintAttachment,
    DataConstraint,
    DataKeySet,
    KeyValue,
    MetadataConstraint,
)
from sdmxlib.model.datastructure import (
    AttachmentLevel,
    Attribute,
    DataStructure,
    MetadataAttributeUsage,
)
from sdmxlib.model.errors import ReadAssumption, ReadGap, Refusal, SdmxParseError, ValidationError, ValidationIssue
from sdmxlib.model.hierarchy import Hierarchy
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.mapping import (
    DatePatternMap,
    EpochMap,
    RepresentationMap,
    StructureMap,
)
from sdmxlib.model.message import MetadataMessage, StructureMessage
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.organisation import (
    AgencyScheme,
    DataConsumerScheme,
    DataProviderScheme,
    MetadataProviderScheme,
    OrganisationUnitScheme,
)
from sdmxlib.model.ref import Ref
from sdmxlib.model.reporting import ReportingTaxonomy
from sdmxlib.model.representation import Facet

__all__ = [
    "DEVIATIONS",
    "Deviation",
    "LossyReadError",
    "ReferenceIssue",
    "ReferenceValidationError",
    "SdmxConformanceError",
    "SdmxErrorMessage",
    "SdmxParseError",
    "ValidationError",
    "ValidationIssue",
    "check_metadata_serialisable",
    "check_serialisable",
    "check_writable",
    "metadata_set_advisories",
    "metadata_sets_advisories",
    "partial_scheme_advisories",
    "reference_issues",
    "validate",
    "validate_references",
]

# Formal type patterns from SDMXCommonReferences.xsd. There are *three* id
# types and the distinction is load-bearing — applying IDType everywhere let
# `validate` accept ids the schema rejects, so `serialize(validate=True)` could
# emit non-schema-valid SDMX-ML (#221).
#
#   IDType              [A-Za-z0-9_@$-]+                  most maintainables;
#                                                          items: Code, Category
#   NCNameIDType        [A-Za-z][A-Za-z0-9_-]*            components, Concept,
#                                                          Agency, and exactly
#                                                          three maintainables
#   NestedNCNameIDType  NCName(\.NCName)*                 agencyID
#   VersionType         [0-9]+(\.[0-9]+)*
#
# NCNameIDType exists because those ids become XML element and attribute names
# in structure-specific schemas, so they must be valid XML NCNames: they start
# with a letter and cannot contain @ or $.
#
# The "three maintainables" is the correction that matters. This comment used
# to say NCNameIDType covered *maintainables* generally, and `validate`
# implemented that. It covers Codelist, ConceptScheme and CategoryScheme; every
# other maintainable inherits MaintainableBaseType/@id, which is IDType. The
# over-application made sdmxlib refuse the ECB's own dataflow document, whose
# categorisation ids are UUIDs. See the `id` fields' validators (`_rules`), which are
# checked against the schemas rather than trusted.
#
# The patterns live in `_rules`, which the model's own fields use to refuse a
# bad id as it is set (#492); these names are what `test_xsd_conformance` reads.
_ID_PATTERN = ID_PATTERN
_NCNAME_PATTERN = NCNAME_PATTERN
_AGENCY_PATTERN = AGENCY_PATTERN
_ID_RE = ID_RE


class SdmxConformanceError(SdmxParseError):
    """Raised by the format readers when a message contradicts the SDMX schema.

    Distinct from `ReferenceValidationError`, which reports a reference that
    simply could not be resolved — that is a normal state for a partial
    message, and stays a non-fatal `Ref.unresolved`. This one means the input
    is *wrong*: a URN whose artefact class contradicts the element carrying
    it, or an element the schema restricts to a URN holding something that is
    not one. Neither can be produced by a schema-valid message, so the reader
    fails rather than reifying semantics the input does not support.

    A `SdmxParseError`, because it is still "this payload is not usable SDMX" —
    the narrower case where the document parsed but says something impossible,
    rather than not parsing at all. Catching the base handles both.

    Raised two ways. A reader raises it about one element, and the reader one
    level up catches it and refuses that artefact. `parse` then raises
    it about the whole document via `refusing` when anything was refused,
    carrying the refusals and the message of everything that *was* read — so
    a caller can recover the rest instead of re-parsing with
    ``strict=False``.

    Attributes:
        element: The XML element name that carried the bad value.
        detail: What was expected versus what was found.
        refused: Every artefact refused, when raised by `parse`; else empty.
        message: What was read despite the refusals, when raised by `parse`;
            else None.
    """

    element: str
    detail: str
    refused: tuple[Refusal, ...]
    message: StructureMessage | None

    def __init__(
        self,
        element: str,
        detail: str,
        *,
        refused: tuple[Refusal, ...] = (),
        message: StructureMessage | None = None,
    ) -> None:
        self.element = element
        self.detail = detail
        self.refused = refused
        self.message = message
        super().__init__(f"<{element}>: {detail}")

    @classmethod
    def refusing(cls, message: StructureMessage) -> SdmxConformanceError:
        """The whole-document error for a message that refused artefacts.

        Names the count and the first few, like `ValidationError` — a
        registry document can refuse dozens, and the message is for reading.

        Args:
            message: A read message whose `StructureMessage.refused` is set.

        Returns:
            The error, carrying ``message`` and its refusals.
        """
        refused = message.refused
        n = len(refused)
        head_count = 5
        head = "\n".join(f"  {r.artefact_class} {r}" for r in refused[:head_count])
        suffix = f"\n  ... and {n - head_count} more" if n > head_count else ""
        plural = "" if n == 1 else "s"
        detail = (
            f"{n} artefact{plural} refused; the rest were read (parse with strict=False to keep them):\n{head}{suffix}"
        )
        return cls("Structure", detail, refused=refused, message=message)


class SdmxErrorMessage(SdmxParseError):  # noqa: N818 - SDMX's own element name, `ErrorMessage`
    """Raised by `parse` when the document is an SDMX error message.

    A registry answers a query it cannot serve with an error message —
    ``<mes:Error>`` in SDMX-ML, ``{"errors": [...]}`` in SDMX-JSON — rather
    than a structure or metadata message. `parse` used to read one as an empty
    `StructureMessage`, so a saved "100 No Results Found" was indistinguishable
    from a query that matched nothing. The REST client never gets this far: it
    raises on the HTTP status first. This is for bytes read from a file.

    A `SdmxParseError`, because the payload is still not the message asked
    for; catching the base handles it with every other unusable document.

    Attributes:
        errors: One ``(code, text)`` pair per error the message reports, in
            document order. The code is text, as SDMX-ML types it; the text
            is the first one given, or empty when there is none.
    """

    errors: tuple[tuple[str, str], ...]

    def __init__(self, errors: tuple[tuple[str, str], ...]) -> None:
        self.errors = errors
        reported = "; ".join(f"{code} {text}".strip() for code, text in errors) or "no error given"
        super().__init__(f"the document is an SDMX error message, not a structure or metadata message: {reported}")


class LossyReadError(SdmxParseError):
    """Raised by ``parse(..., lossless=True)`` when the message is not exactly the document.

    The document is valid, but the model either has nowhere to put some of it
    (`StructureMessage.lost`, `MetadataMessage.lost`) or had to supply a value
    the document omitted (`StructureMessage.assumed`, `MetadataMessage.assumed`). By default both are
    recorded and the read
    succeeds. A caller that would rather stop than continue on something other
    than what the document said, a pipeline that round-trips documents, asks
    for this instead.

    Attributes:
        lost: Every loss, per artefact and construct.
        assumed: Every value the reader supplied, per artefact and construct.
        message: Everything that was read, losses and assumptions recorded.
    """

    lost: tuple[ReadGap, ...]
    assumed: tuple[ReadAssumption, ...]
    message: StructureMessage | MetadataMessage

    def __init__(self, message: StructureMessage | MetadataMessage) -> None:
        self.lost = message.lost
        self.assumed = message.assumed
        self.message = message
        found: list[object] = [*self.lost, *self.assumed]
        n = len(found)
        head_count = 5
        head = "\n".join(f"  {entry}" for entry in found[:head_count])
        suffix = f"\n  ... and {n - head_count} more" if n > head_count else ""
        parts = []
        if self.lost:
            parts.append(f"{len(self.lost)} loss{'' if len(self.lost) == 1 else 'es'}")
        if self.assumed:
            parts.append(f"{len(self.assumed)} assumption{'' if len(self.assumed) == 1 else 's'}")
        super().__init__(
            f"{' and '.join(parts)} reading a document the model cannot hold exactly "
            f"(parse without lossless=True to keep what was read):\n{head}{suffix}"
        )


# ── Per-field checks ──────────────────────────────────────────────────────────


_NO_URN = "Ref has an invalid or missing URN"


def _has_urn(ref: Ref[object]) -> bool:
    try:
        _ = str(ref.urn)
    except ValueError, TypeError, AttributeError:
        return False
    return True


def _check_ref_urn(ref: Ref[object], path: str, issues: list[ValidationIssue]) -> None:
    if not _has_urn(ref):
        issues.append(ValidationIssue(path=path, message=_NO_URN))


# ── Vectorised item-id checks ────────────────────────────────────────────────


def _check_item_ids(
    ids: list[str],
    path_prefix: str,
    issues: list[ValidationIssue],
    *,
    label: str = "id",
) -> None:
    """Validate an agency scheme's agency ids against the IDType pattern.

    Every other item's id is refused as it is set (`_rules`, #492). An
    `Agency`'s cannot be: the same class is the maintainer an artefact names,
    whose id is a dotted ``NestedNCNameIDType``, so it is checked here, where
    it is known to be an item.

    Args:
        ids: Item ids in the order they appear in the parent collection.
        path_prefix: e.g. ``"AgencyScheme.agencies"``; bad ids are reported as
            ``f"{path_prefix}[{id}].id"``.
        issues: Accumulator for any problems found.
        label: Friendly noun for the message.
    """
    for bad in (v for v in ids if not v or not _ID_RE.match(v)):
        if not bad:
            issues.append(ValidationIssue(path=f"{path_prefix}[].{label}", message=f"{label} must not be empty"))
        else:
            issues.append(
                ValidationIssue(
                    path=f"{path_prefix}[{bad}].{label}",
                    message=f"{label} {bad!r} contains invalid characters (allowed: A-Za-z0-9_@$-)",
                )
            )


def _check_sibling_duplicates(
    paths: tuple[str, ...], path_prefix: str, issues: list[ValidationIssue], *, label: str
) -> None:
    """A nested scheme's repeated *sibling* ids (#439).

    A repeat in another branch is valid — the item is identified by its path —
    and only a repeat among siblings makes two items share one. Every SDMX
    version's identity constraints on nested items are sibling-scoped; the
    3.0/3.1 hierarchy-wide rule on node ids is a format's, checked at write
    (`_check_hierarchy_node_ids_in_3x`).
    """
    issues.extend(
        ValidationIssue(
            path=f"{path_prefix}[{path}]",
            message=f"duplicate {label} {path!r} — two siblings share the id {path.rsplit('.', 1)[-1]!r}",
        )
        for path in paths
    )


def _check_duplicate_ids(ids: list[str], path_prefix: str, issues: list[ValidationIssue], *, label: str = "id") -> None:
    seen: set[str] = set()
    for item_id in ids:
        if item_id in seen:
            issues.append(
                ValidationIssue(
                    path=f"{path_prefix}[{item_id}]",
                    message=f"duplicate {label} {item_id!r}",
                )
            )
        seen.add(item_id)


# ── Per-artefact validators ──────────────────────────────────────────────────


def _check_name(name: InternationalString, path: str, issues: list[ValidationIssue]) -> None:
    """An agency's name, by the rule every other name meets as it is set (`_rules.name_problem`).

    An `Agency` is the one nameable item without the field validator: the same
    class is the maintainer an artefact names, which carries no name at all.
    """
    problem = name_problem(name)
    if problem is not None:
        where, message = problem
        issues.append(ValidationIssue(path=f"{path}{where.removeprefix('name')}", message=message))


def _check_item_names(
    items: Sequence[tuple[str, InternationalString]],
    path_prefix: str,
    issues: list[ValidationIssue],
) -> None:
    """Require a name on each (id, name) item pair: an agency scheme's, since #492."""
    for item_id, name in items:
        _check_name(name, f"{path_prefix}[{item_id}].name", issues)


#: Organisation scheme ids the XSD pins with a `fixed` attribute, in every
#: SDMX-ML version. An AgencyScheme called anything but AGENCIES serialises to
#: XML that fails validation — and nothing stopped you building one (#223).
_FIXED_SCHEME_IDS = {
    "AgencyScheme": "AGENCIES",
    "DataProviderScheme": "DATA_PROVIDERS",
    # 3.0-only, and pinned the same way its data twin is (#315).
    "MetadataProviderScheme": "METADATA_PROVIDERS",
    # Pinned in 2.1, 3.0 and 3.1 alike (#469). An OrganisationUnitScheme's id
    # is free.
    "DataConsumerScheme": "DATA_CONSUMERS",
}


def _check_fixed_scheme_version(artefact: MaintainableArtefact, prefix: str, issues: list[ValidationIssue]) -> None:
    """Check the version every format pins for an organisation scheme."""
    if type(artefact).__name__ in _FIXED_SCHEME_IDS and artefact.version != FIXED_SCHEME_VERSION:
        issues.append(
            ValidationIssue(
                path=f"{prefix}.version",
                message=(
                    f"{type(artefact).__name__} version is fixed to {FIXED_SCHEME_VERSION!r} in every SDMX "
                    f"format (2.1 fixes it, 3.x prohibits it, SDMX-JSON makes it a const), got {artefact.version!r}"
                ),
            )
        )


def _check_fixed_scheme_id(artefact: MaintainableArtefact, prefix: str, issues: list[ValidationIssue]) -> None:
    """Check ids the schema pins to one literal value."""
    expected = _FIXED_SCHEME_IDS.get(type(artefact).__name__)
    if expected is not None and artefact.id != expected:
        issues.append(
            ValidationIssue(
                path=f"{prefix}.id",
                message=(
                    f"{type(artefact).__name__} id is fixed to {expected!r} by the SDMX schema, got {artefact.id!r}"
                ),
            )
        )


def _validate_maintainable(artefact: MaintainableArtefact, prefix: str, issues: list[ValidationIssue]) -> None:
    # The id, agency id, version and name are refused as they are set (`_rules`, #492).
    _check_fixed_scheme_id(artefact, prefix, issues)
    _check_fixed_scheme_version(artefact, prefix, issues)


def _validate_codelist(cl: Codelist, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(cl, prefix, issues)
    ids = [c.id for c in cl.codes]
    _check_duplicate_ids(ids, f"{prefix}.codes", issues, label="code id")
    # An extending codelist inherits the codes it extends, so a parent outside
    # its own may be one of those; only what its own codes say is checked then.
    _check_item_parents(
        [(c.id, c.parent_id) for c in cl.codes], f"{prefix}.codes", issues, kind="code", closed=not cl.extensions
    )


def _validate_concept_scheme(cs: ConceptScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(cs, prefix, issues)
    ids = [c.id for c in cs.concepts]
    _check_duplicate_ids(ids, f"{prefix}.concepts", issues, label="concept id")
    _check_item_parents([(c.id, c.parent_id) for c in cs.concepts], f"{prefix}.concepts", issues, kind="concept")
    for concept in cs.concepts:
        _check_enumeration_format(concept, f"{prefix}.concepts[{concept.id}]", issues)


def _check_item_parents(
    items: list[tuple[str, str | None]], path: str, issues: list[ValidationIssue], *, kind: str, closed: bool = True
) -> None:
    """Each item's ``parent_id`` names another item of its scheme, and no chain of them loops (#453).

    A dangling parent, one naming the item itself, or a cycle validated
    cleanly and serialised; the navigation over it (`roots`, `children_of`)
    then gave a forest with orphans or none at all, and a strict registry
    refused it. One issue per offending item, as every other per-item rule
    here reports, and one per cycle, naming its members.

    Args:
        items: Each item's id and parent id, in scheme order.
        path: The items' path, e.g. ``Codelist:CL.codes``.
        issues: Where the findings go.
        kind: What the items are, for the messages.
        closed: Whether every parent must be among `items`. False for an
            extending codelist, whose parents may be codes it inherits.
    """
    ids = {item_id for item_id, _ in items}
    parent_of: dict[str, str] = {}
    for item_id, parent in items:
        if parent is None:
            continue
        if parent == item_id:
            message = f"parent_id {parent!r} is the {kind} itself"
            issues.append(ValidationIssue(path=f"{path}[{item_id}].parent_id", message=message))
        elif parent in ids:
            parent_of[item_id] = parent
        elif closed:
            article = "an" if kind[0] in "aeiou" else "a"
            message = f"parent_id {parent!r} is not {article} {kind} in this scheme"
            issues.append(ValidationIssue(path=f"{path}[{item_id}].parent_id", message=message))
    # Each chain walked once: an item seen on an earlier walk is settled.
    settled: set[str] = set()
    for start in parent_of:
        chain: list[str] = []
        on_chain: set[str] = set()
        node: str | None = start
        while node is not None and node not in settled and node not in on_chain:
            chain.append(node)
            on_chain.add(node)
            node = parent_of.get(node)
        if node is not None and node in on_chain:
            loop = chain[chain.index(node) :]
            message = f"parent_id forms a cycle: {' -> '.join([*loop, node])}"
            issues.append(ValidationIssue(path=f"{path}[{node}].parent_id", message=message))
        settled.update(chain)


def _validate_category_scheme(cs: CategoryScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(cs, prefix, issues)
    # Each category's id and name are refused as they are set (#492); what is
    # left needs the whole tree.
    _check_sibling_duplicates(sibling_duplicates(cs), f"{prefix}.categories", issues, label="category path")


def _validate_reporting_taxonomy(rt: ReportingTaxonomy, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(rt, prefix, issues)
    _check_sibling_duplicates(sibling_duplicates(rt), f"{prefix}.categories", issues, label="category path")


def _validate_agency_scheme(s: AgencyScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(s, prefix, issues)
    ids = [a.id for a in s.agencies]
    _check_item_ids(ids, f"{prefix}.agencies", issues, label="agency id")
    _check_item_names([(a.id, a.name) for a in s.agencies], f"{prefix}.agencies", issues)
    _check_duplicate_ids(ids, f"{prefix}.agencies", issues, label="agency id")


def _validate_data_provider_scheme(s: DataProviderScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(s, prefix, issues)
    ids = [p.id for p in s.providers]
    _check_duplicate_ids(ids, f"{prefix}.providers", issues, label="provider id")


def _validate_data_consumer_scheme(s: DataConsumerScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(s, prefix, issues)
    ids = [c.id for c in s.consumers]
    _check_duplicate_ids(ids, f"{prefix}.consumers", issues, label="consumer id")


def _validate_organisation_unit_scheme(s: OrganisationUnitScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(s, prefix, issues)
    ids = [u.id for u in s.organisation_units]
    _check_duplicate_ids(ids, f"{prefix}.organisation_units", issues, label="organisation unit id")
    _check_item_parents(
        [(u.id, u.parent_id) for u in s.organisation_units],
        f"{prefix}.organisation_units",
        issues,
        kind="organisation unit",
    )


def _check_component_concept(concept: object, path: str, issues: list[ValidationIssue]) -> None:
    """Require a ConceptIdentity on a component, as every format does.

    Applies to DSD components and to MSD metadata attributes alike; the path
    argument says which. The XSD component sequence is ``Annotations?,
    ConceptIdentity, LocalRepresentation?`` in every SDMX-ML version, and
    SDMX-JSON lists ``conceptIdentity`` in the required properties of a
    dimension, attribute, measure and metadata attribute.

    A writer-only rule until #419, so a DSD built without concepts stayed
    storable and failed on its first write (#224). `Registry.add` refuses it
    now: no format can write it, so the store should not hold it.
    """
    if concept is None:
        issues.append(
            ValidationIssue(
                path=path,
                message=(
                    "ConceptIdentity is required here — every SDMX format rejects a "
                    "component without one, so this artefact cannot be serialised"
                ),
            )
        )


#: The data types a coding format may declare: ``SimpleCodeDataType``, in
#: SDMX-ML 2.1, 3.0 and 3.1 and SDMX-JSON alike — three values, where
#: `DataType` has forty-four, because a coding format describes the *shape of
#: a code*, not a value domain. Emitting anything else produced a document
#: every schema rejects (#230).
_CODING_FORMAT_TYPES = frozenset({"Alpha", "AlphaNumeric", "Numeric"})

#: The facets an enumeration format cannot carry. It constrains the codes of
#: an enumerated representation, and codes are strings, so every target types
#: it without them: SDMX-ML's ``CodedTextFormatType`` prohibits ``decimals``
#: and leaves ``isMultiLingual`` out, and SDMX-JSON closes the object (#364).
_NOT_CODED = ("decimals", "is_multilingual")

#: The facets a Level's coding format cannot carry: those two, and the time
#: facets ``CodingTextFormatType`` does not declare in any format (#422).
_NOT_CODING = ("decimals", "is_multilingual", "time_interval", "start_time", "end_time")


def _check_absent(fmt: Facet, fields: tuple[str, ...], path: str, what: str, issues: list[ValidationIssue]) -> None:
    issues.extend(
        ValidationIssue(
            path=f"{path}.{field_name}",
            message=f"{what} constrains codes, which are strings; no SDMX format can carry {field_name} there",
        )
        for field_name in fields
        # `is_multilingual` is False when unstated (#503).
        if getattr(fmt, field_name) not in {None, False}
    )


def _check_enumeration_format(owner: object, path: str, issues: list[ValidationIssue]) -> None:
    """An enumeration format, as every format types it (#243, #419).

    `RepresentationType` is a choice in every SDMX-ML version and a ``oneOf``
    in SDMX-JSON: a text format on one side, an enumeration plus an optional
    enumeration format on the other. So the format needs an enumeration beside
    it, and says only what can be said of codes — no `decimals`, and value
    bounds that are integers.

    Args:
        owner: A component, metadata attribute or concept; its representation
            is ``representation``, or a concept's ``core_representation``.
        path: Where `owner` sits, for the issue.
        issues: Accumulates what is found.
    """
    # `getattr`: `MeasureDimension` is not a `Component` and carries no
    # `enumeration_format`. 2.1's `MeasureDimensionRepresentationType`
    # restricts it to `<Enumeration>` alone, so the field would be
    # meaningless on it (#305).
    fmt: Facet | None = getattr(owner, "enumeration_format", None)
    if fmt is None:
        return
    path = f"{path}.enumeration_format"
    representation: object = getattr(owner, "core_representation", None)
    if representation is None:
        representation = getattr(owner, "representation", None)
    if not isinstance(representation, Ref):
        issues.append(
            ValidationIssue(
                path=path,
                message=(
                    "an enumeration_format constrains the codes of an enumerated representation, "
                    "so it needs one; RepresentationType is a choice of TextFormat or "
                    "Enumeration+EnumerationFormat, never both"
                ),
            )
        )
    _check_absent(fmt, _NOT_CODED, path, "an enumeration format", issues)
    for field_name in ("min_value", "max_value", "start_value", "end_value"):
        bound: float | None = getattr(fmt, field_name)
        if bound is not None and bound != int(bound):
            issues.append(
                ValidationIssue(
                    path=f"{path}.{field_name}",
                    message=(
                        f"an enumeration format types {field_name} as an integer, got {bound!r}; "
                        "the decimal form is only valid on a text format"
                    ),
                )
            )


def _check_coding_format(fmt: Facet | None, path: str, issues: list[ValidationIssue]) -> None:
    """A Level's coding format, as every format types it (#230, #419)."""
    if fmt is None:
        return
    if fmt.type is not None and str(fmt.type) not in _CODING_FORMAT_TYPES:
        issues.append(
            ValidationIssue(
                path=f"{path}.type",
                message=(
                    f"a Level CodingFormat may only declare {sorted(_CODING_FORMAT_TYPES)}, "
                    f"got {fmt.type!s}; every SDMX format types it SimpleCodeDataType"
                ),
            )
        )
    _check_absent(fmt, _NOT_CODING, path, "a coding format", issues)


def _validate_dsd(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(dsd, prefix, issues)

    for dim in dsd.dimensions:
        base = f"{prefix}.dimensions[{dim.id}]"
        if isinstance(dim.representation, Ref):
            _check_ref_urn(dim.representation, f"{base}.representation", issues)
        if isinstance(dim.concept, Ref):
            _check_ref_urn(dim.concept, f"{base}.concept", issues)

    for attr in dsd.attributes:
        base = f"{prefix}.attributes[{attr.id}]"
        if isinstance(attr.representation, Ref):
            _check_ref_urn(attr.representation, f"{base}.representation", issues)

    for kind, components in (
        ("dimensions", dsd.dimensions),
        ("attributes", dsd.attributes),
        ("measures", dsd.measures),
    ):
        for component in components:
            base = f"{prefix}.{kind}[{component.id}]"
            _check_component_concept(component.concept, f"{base}.concept", issues)
            _check_enumeration_format(component, base, issues)
    # The two single-valued components need one too. Checking only the lists
    # let a time or measure dimension without a concept be built, stored and
    # written as XML its XSD rejects (#506).
    for kind, single in (("time_dimension", dsd.time_dimension), ("measure_dimension", dsd.measure_dimension)):
        if single is not None:
            _check_component_concept(single.concept, f"{prefix}.{kind}.concept", issues)

    _check_time_text_type(dsd, prefix, issues)
    _check_dsd_sentinels(dsd, prefix, issues)
    _check_dimension_multilingual(dsd, prefix, issues)
    _check_component_ids_unique(dsd, prefix, issues)
    _check_3x_components(dsd, prefix, issues)
    _check_21_groupings(dsd, prefix, issues)
    _check_attachments(dsd, prefix, issues)


def _check_dsd_sentinels(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """No component's enumeration format carries a sentinel.

    What every format refuses, refused as the DSD is built rather than at write
    time, so a store never holds a DSD it cannot write (#508, #419).
    """
    for kind in ("dimensions", "attributes", "measures"):
        for component in getattr(dsd, kind):
            no_sentinels(
                getattr(component, "enumeration_format", None),
                f"{prefix}.{kind}[{component.id}].enumeration_format",
                issues,
            )


def _check_dimension_multilingual(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """A dimension's value is never multilingual (#503).

    Every format gives a dimension the simple text format and a time
    dimension the time one, and both prohibit ``isMultiLingual``, so no
    document can say it.
    """
    dimensions = [(f"dimensions[{dim.id}]", dim.representation) for dim in dsd.dimensions]
    if dsd.time_dimension is not None:
        dimensions.append(("time_dimension", dsd.time_dimension.representation))
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.{where}.representation.is_multilingual",
            message="a dimension's text format prohibits isMultiLingual in every SDMX format",
        )
        for where, representation in dimensions
        if isinstance(representation, Facet) and representation.is_multilingual
    )


def _check_attachments(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """A series attachment names the DSD's dimensions, and a group attachment one of its groups (#454).

    `AttributeRelationshipType` is a required choice, so a series attribute
    with no dimensions, or a group one with no group, was written as an empty
    ``<str:AttributeRelationship/>`` that no schema accepts; and one naming a
    dimension or group the DSD lacks says nothing a reader can use. For a data
    attribute and a metadata attribute usage alike. The time dimension, and
    2.1's measure dimension, are dimensions here.
    """
    dimension_ids = {d.id for d in dsd.dimensions}
    for extra in (dsd.time_dimension, dsd.measure_dimension):
        if extra is not None:
            dimension_ids.add(extra.id)
    group_ids = {group.id for group in dsd.groups or ()}
    for kind, holders in (("attributes", dsd.attributes), ("metadata_attributes", dsd.metadata_attributes)):
        for holder in holders:
            path = f"{prefix}.{kind}[{holder.id}]"
            if holder.attachment is AttachmentLevel.SERIES:
                _check_series(holder, dimension_ids, f"{path}.related_dimensions", issues)
            elif holder.attachment is AttachmentLevel.GROUP:
                _check_group(holder, group_ids, f"{path}.related_group", issues)


def _check_series(
    holder: Attribute | MetadataAttributeUsage, dimension_ids: set[str], path: str, issues: list[ValidationIssue]
) -> None:
    if not holder.related_dimensions:
        message = "attached to a series, it names no dimension; a series attachment names at least one"
        issues.append(ValidationIssue(path=path, message=message))
    unknown = [d for d in holder.related_dimensions or () if d not in dimension_ids]
    if unknown:
        message = f"names {', '.join(unknown)}, which this DataStructure has no dimension for"
        issues.append(ValidationIssue(path=path, message=message))


def _check_group(
    holder: Attribute | MetadataAttributeUsage, group_ids: set[str], path: str, issues: list[ValidationIssue]
) -> None:
    if holder.related_group is None:
        issues.append(ValidationIssue(path=path, message="attached to a group, it names none"))
    elif holder.related_group not in group_ids:
        message = f"names group {holder.related_group!r}, which this DataStructure does not declare"
        issues.append(ValidationIssue(path=path, message=message))


def _check_21_groupings(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """SDMX-ML 2.1's attachment groups and constraint-defined groups, as it allows them (#422).

    A group is its dimensions *or* an attachment constraint — `GroupType` is
    an ``xs:choice`` — and an attachment group sits beside an attribute's
    related dimensions, naming a group the DSD declares.
    """
    groups = dsd.groups or ()
    group_ids = {group.id for group in groups}
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.groups[{group.id}]",
            message="a group is its dimensions or an attachment constraint, not both",
        )
        for group in groups
        if group.dimension_ids and group.attachment_constraint is not None
    )
    for attr in dsd.attributes:
        if not attr.attachment_groups:
            continue
        path = f"{prefix}.attributes[{attr.id}].attachment_groups"
        if not attr.related_dimensions:
            issues.append(
                ValidationIssue(path=path, message="attachment groups sit beside related dimensions; none is set")
            )
        issues.extend(
            ValidationIssue(path=path, message=f"names group {group_id!r}, which the DSD does not declare")
            for group_id in attr.attachment_groups
            if group_id not in group_ids
        )


def _check_3x_components(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """SDMX 3.0's additions to a DSD's components say only what the DSD can mean (#422).

    Occurrence bounds as the schema types them (`minOccurs` non-negative,
    `maxOccurs` at least 1), and no lower than the minimum; a measure
    relationship naming this DSD's measures; an optional dimension among the
    related ones — for a data attribute and a metadata attribute usage alike.
    """
    measure_ids = {m.id for m in dsd.measures}
    for kind, components in (("attributes", dsd.attributes), ("measures", dsd.measures)):
        for component in components:
            low, high = component.min_occurs, component.max_occurs
            if low < 0 or (high is not None and (high < 1 or high < low)):
                issues.append(
                    ValidationIssue(
                        path=f"{prefix}.{kind}[{component.id}].max_occurs",
                        message=f"occurs {low}..{'unbounded' if high is None else high} is not a range: "
                        "minOccurs is at least 0, maxOccurs at least 1 and at least minOccurs",
                    )
                )
    for attr in dsd.attributes:
        unknown = sorted(set(attr.related_measures or ()) - measure_ids)
        if unknown:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.attributes[{attr.id}].related_measures",
                    message=f"names {', '.join(unknown)}, which this DataStructure has no measure for",
                )
            )
    for kind, holders in (("attributes", dsd.attributes), ("metadata_attributes", dsd.metadata_attributes)):
        for holder in holders:
            stray = sorted(holder.optional_dimensions - set(holder.related_dimensions or ()))
            if stray:
                issues.append(
                    ValidationIssue(
                        path=f"{prefix}.{kind}[{holder.id}].optional_dimensions",
                        message=f"{', '.join(stray)} optional but not related: an optional dimension is one "
                        "of related_dimensions",
                    )
                )


def _check_time_text_type(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """A time dimension's `textType` must be a time type (#431).

    `TimeDimension.representation` is an ordinary `Facet`, so any `DataType`
    was accepted and written — schema-invalid in every format, since all of
    them restrict it to `TimeDataType`. IMF publishes 54 DSDs declaring
    `String` there. Format-independent, so refused here rather than per
    writer; coercing it to `ObservationalTimePeriod` would invent data.
    """
    td = dsd.time_dimension
    if td is None or not isinstance(td.representation, Facet) or td.representation.type is None:
        return
    text_type = str(td.representation.type)
    if text_type not in TIME_DATA_TYPES:
        issues.append(
            ValidationIssue(
                path=f"{prefix}.time_dimension.representation.type",
                message=(
                    f"a time dimension's textType must be a time type (TimeDataType: "
                    f"ObservationalTimePeriod, GregorianYear, ReportingQuarter, DateTime, ...), not {text_type!r}"
                ),
            )
        )


def _check_component_ids_unique(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    """A component id is unique across the whole DSD, not per list.

    Storage has always assumed it — `dsd_component` declares
    ``PRIMARY KEY (dsd_urn, component_id)``, so a DSD with a dimension and a
    measure sharing an id cannot round-trip through DuckDB — but nothing
    checked the model, so the collision surfaced as a constraint violation on
    write rather than as a validation issue on the artefact.

    #407 gave it a second consumer: `DataStructure.ref_to` dispatches on which
    list holds the id, which is only unambiguous because this holds.
    """
    seen: dict[str, str] = {}
    single = [("time_dimension", dsd.time_dimension), ("measure_dimension", dsd.measure_dimension)]
    listed = [("dimensions", dsd.dimensions), ("attributes", dsd.attributes), ("measures", dsd.measures)]
    components: list[tuple[str, str]] = [(field, c.id) for field, c in single if c is not None]
    components += [(field, c.id) for field, items in listed for c in items]
    components += [("groups", g.id) for g in (dsd.groups or ())]
    for field, component_id in components:
        if component_id in seen:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.{field}[{component_id}].id",
                    message=(
                        f"component id {component_id!r} is already used by {seen[component_id]} — "
                        "SDMX component ids are unique across the whole structure, and storage keys on "
                        "(dsd_urn, component_id)"
                    ),
                )
            )
        else:
            seen[component_id] = field


def _validate_hierarchy(h: Hierarchy, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(h, prefix, issues)
    for level in h.levels:
        no_sentinels(level.coding_format, f"{prefix}.levels[{level.id}].coding_format", issues)
    nodes = h.codes
    _check_sibling_duplicates(sibling_duplicates(h), f"{prefix}.codes", issues, label="node path")
    for node in nodes:
        # `HierarchicalCodeType` requires the code a node places in every
        # SDMX-ML version, and SDMX-JSON requires `code` (#434). OECD's
        # alias-form HCLs became such nodes when the reader lost their codes.
        if node.code is None:
            issues.append(
                ValidationIssue(
                    path=f"{prefix}.codes[{h.path_of(node)}].code",
                    message="a hierarchical code must reference the code it places; every SDMX format requires it",
                )
            )
        elif isinstance(node.code, Ref) and not _has_urn(node.code):
            # The path only when there is an issue to name: a store read runs
            # this over every node it builds, 499,138 for `H_CP_GEO_FED` (#492).
            issues.append(ValidationIssue(path=f"{prefix}.codes[{h.path_of(node)}].code", message=_NO_URN))
    for level in h.levels:
        _check_coding_format(level.coding_format, f"{prefix}.levels[{level.id}].coding_format", issues)
    _check_node_levels(h, prefix, issues)


def _check_node_levels(h: Hierarchy, prefix: str, issues: list[ValidationIssue]) -> None:
    """A node's level is one of the hierarchy's, at its depth or below it, never above (#455).

    Every SDMX-ML version writes a hierarchy's levels as a chain, the first the
    broadest, and reads a node at the level whose depth matches its own. A
    node naming its level "is only necessary if the nesting depth of the
    hierarchical code does not correspond to the nesting depth of the level"
    — to skip *down* a level, says the schema. A node naming one above its own
    depth says the chain cannot hold, and one naming no level of the
    hierarchy names nothing.
    """
    depth_of = {level.id: depth for depth, level in enumerate(h.levels)}
    stack = [(node, 0) for node in h.tree]
    while stack:
        node, depth = stack.pop()
        stack.extend((child, depth + 1) for child in node.children)
        if node.level is None:
            continue
        level_depth = depth_of.get(node.level.id)
        if level_depth is None:
            message = f"names level {node.level.id!r}, which this hierarchy does not define"
        elif level_depth < depth:
            message = (
                f"at depth {depth}, it names level {node.level.id!r} at depth {level_depth}: a code may sit at its "
                "level's depth or skip down to a deeper one, never above it"
            )
        else:
            continue
        # The path only for a node with an issue, as in `_validate_hierarchy`.
        issues.append(ValidationIssue(path=f"{prefix}.codes[{h.path_of(node)}].level", message=message))


def _check_metadata_attribute_occurs(attr: MetadataAttribute, path: str, issues: list[ValidationIssue]) -> None:
    """A metadata attribute occurs a range of times: `minOccurs` at least 0, `maxOccurs` at least 1 and `minOccurs`.

    IM §7.3.4.1: "mandatory (minOccurs=1 or more) or optional (minOccurs=0)";
    the bounds a DSD component's occurrences meet (`_check_3x_components`).
    """
    low, high = attr.min_occurs, attr.max_occurs
    if low < 0 or (high is not None and (high < 1 or high < low)):
        issues.append(
            ValidationIssue(
                path=f"{path}.max_occurs",
                message=f"occurs {low}..{'unbounded' if high is None else high} is not a range: "
                "minOccurs is at least 0, maxOccurs at least 1 and at least minOccurs (IM §7.3.4.1)",
            )
        )


def _validate_metadata_structure(msd: MetadataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(msd, prefix, issues)

    def _walk(attr: MetadataAttribute, path: str) -> None:
        _check_component_concept(attr.concept, f"{path}.concept", issues)
        _check_metadata_attribute_occurs(attr, path, issues)
        _check_enumeration_format(attr, path, issues)
        no_sentinels(attr.enumeration_format, f"{path}.enumeration_format", issues)
        for child in attr.children:
            _walk(child, f"{path}.children[{child.id}]")

    for attr in msd.attributes:
        _walk(attr, f"{prefix}.attributes[{attr.id}]")
    _check_sibling_duplicates(sibling_duplicates(msd), f"{prefix}.attributes", issues, label="attribute path")


def _validate_data_constraint(dc: DataConstraint, prefix: str, issues: list[ValidationIssue]) -> None:
    """A cube region's selections, in the shapes every format requires (#433).

    A key or component holds values or a time range: holding both is refused
    by `CubeRegionKeyType` in 2.1, 3.0, 3.1 and SDMX-JSON alike, and so is a
    time range with no bound. A key with *neither* is SDMX-JSON-legal — the
    availability builders use it for "no data" — so that one is the SDMX-ML
    writers' question (`check_empty_keys_in_ml`).
    """
    _validate_maintainable(dc, prefix, issues)
    _check_attachment_choice(dc.attachment, f"{prefix}.attachment", issues)
    _check_key_sets(dc.data_key_sets, prefix, issues)
    for r, region in enumerate(dc.regions):
        path = f"{prefix}.regions[{r}]"
        selections: list[tuple[str, KeyValue | ComponentValueSet]] = [
            *((f"{path}.keys[{kv.dimension_id}]", kv) for kv in region.keys),
            *((f"{path}.components[{c.component_id}]", c) for c in region.components),
        ]
        for here, selection in selections:
            if selection.values and selection.time_range is not None:
                issues.append(ValidationIssue(path=here, message="a selection holds values or a time range, not both"))
            _check_region_values(selection, here, issues)


def _validate_attachment_constraint(ac: AttachmentConstraint, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(ac, prefix, issues)
    _check_attachment_choice(ac.attachment, f"{prefix}.attachment", issues)
    _check_key_sets(ac.data_key_sets, prefix, issues)


def _check_key_sets(key_sets: tuple[DataKeySet, ...], prefix: str, issues: list[ValidationIssue]) -> None:
    """A key set holds at least one key: `DataKeySetType` requires one in every SDMX format (#479)."""
    issues.extend(
        ValidationIssue(
            path=f"{prefix}.data_key_sets[{s}].keys",
            message="a data key set holds at least one key; every SDMX format requires one",
        )
        for s, key_set in enumerate(key_sets)
        if not key_set.keys
    )


#: The attachment alternatives a queryable data source may sit beside.
_QUERYABLE = frozenset({"data_structures", "dataflows", "provision_agreements"})


def _check_attachment_choice(attachment: ConstraintAttachment, path: str, issues: list[ValidationIssue]) -> None:
    """A constraint attaches to one alternative, in every format (#422).

    `ConstraintAttachmentType` is an ``xs:choice`` in 2.1, 3.0 and 3.1, and
    SDMX-JSON's a ``oneOf``: a provider, data sets, simple data sources, or
    artefacts of one kind — so a constraint on dataflows and DSDs at once has
    no form anywhere. Queryable data sources come only beside a kind.
    """
    chosen = attachment.alternatives
    if len(chosen) > 1:
        issues.append(
            ValidationIssue(
                path=path,
                message=(
                    "a constraint attaches to one of a data provider, data sets, simple data sources, "
                    f"or artefacts of one kind; this attachment sets {', '.join(chosen)}"
                ),
            )
        )
    if attachment.queryable_data_sources and not _QUERYABLE & set(chosen):
        issues.append(
            ValidationIssue(
                path=f"{path}.queryable_data_sources",
                message=(
                    "queryable data sources sit beside data structures, dataflows or provision agreements; none is set"
                ),
            )
        )


def _validate_metadata_constraint(mc: MetadataConstraint, prefix: str, issues: list[ValidationIssue]) -> None:
    """A metadata constraint's attachment and regions, in the shapes every format requires (GH-23).

    ``MetadataConstraintAttachmentType`` is a choice, as a data constraint's
    is, and SDMX 3.x allows at most two regions: one included, one excluded.
    Each value set holds values or a time range, never both.
    """
    _validate_maintainable(mc, prefix, issues)
    attachment = mc.attachment
    chosen = attachment.alternatives
    if len(chosen) > 1:
        message = (
            "a metadata constraint attaches to one of a metadata provider, metadata sets, simple data sources, "
            f"or artefacts of one kind; this attachment sets {', '.join(chosen)}"
        )
        issues.append(ValidationIssue(path=f"{prefix}.attachment", message=message))
    if attachment.queryable_data_sources and not _METADATA_QUERYABLE & set(chosen):
        message = (
            "queryable data sources sit beside metadata structures, metadataflows or metadata provision "
            "agreements; none is set"
        )
        issues.append(ValidationIssue(path=f"{prefix}.attachment.queryable_data_sources", message=message))
    if len(mc.regions) > 2:
        message = f"SDMX allows a metadata constraint at most two regions; this one has {len(mc.regions)}"
        issues.append(ValidationIssue(path=f"{prefix}.regions", message=message))
    for r, region in enumerate(mc.regions):
        for component in region.components:
            here = f"{prefix}.regions[{r}].components[{component.component_id}]"
            if component.values and component.time_range is not None:
                message = "a selection holds values or a time range, not both"
                issues.append(ValidationIssue(path=here, message=message))
            _check_region_values(component, here, issues)


_METADATA_QUERYABLE = frozenset({"metadata_structures", "metadataflows", "metadata_provision_agreements"})


def _check_region_values(selection: KeyValue | ComponentValueSet, path: str, issues: list[ValidationIssue]) -> None:
    """A value set's qualified values, as SDMX 3.x permits them (#422).

    A dimension's value has no language — `CubeKeyValueType` prohibits
    `xml:lang` in 3.0 and 3.1 — and a component's value no validity
    (`DataComponentValueType`). A value is listed once: two entries for one
    code, qualified differently, would say two things about it.
    """
    seen: set[str] = set()
    for value in sorted(selection.values, key=lambda v: (v.value, v.lang or "")):
        if value.value in seen:
            issues.append(ValidationIssue(path=f"{path}.values", message=f"{value.value!r} is listed more than once"))
        seen.add(value.value)
        if isinstance(selection, KeyValue) and value.lang is not None:
            issues.append(
                ValidationIssue(
                    path=f"{path}.values[{value.value}].lang",
                    message="a dimension's value has no language; SDMX 3.x prohibits xml:lang on one",
                )
            )
        if isinstance(selection, ComponentValueSet) and (value.valid_from or value.valid_to):
            issues.append(
                ValidationIssue(
                    path=f"{path}.values[{value.value}].valid_from",
                    message="a component's value has no validity; SDMX 3.x prohibits validFrom/validTo on one",
                )
            )


def _validate_structure_map(sm: StructureMap, prefix: str, issues: list[ValidationIssue]) -> None:
    _validate_maintainable(sm, prefix, issues)
    _check_date_map_frequency(sm, prefix, issues)


def _check_date_map_frequency(sm: StructureMap, prefix: str, issues: list[ValidationIssue]) -> None:
    """A date map names a frequency dimension or a target frequency, one of them (IM §9.1.4.2).

    The IM calls `targetFrequencyId` "Mutually exclusive with freqDimension".
    The 3.0 and 3.1 XSDs make the two a required choice (`DateMapType`), with
    `MappedFrequencies` inside the frequency-dimension branch, and SDMX-JSON a
    `oneOf`: a map with both, or neither, has no valid document.
    """
    date_maps: list[tuple[str, EpochMap | DatePatternMap]] = [
        *((f"{prefix}.epoch_maps[{m.id}]", m) for m in sm.epoch_maps),
        *((f"{prefix}.date_pattern_maps[{m.id}]", m) for m in sm.date_pattern_maps),
    ]
    for path, date_map in date_maps:
        dimension, target = date_map.frequency_dimension, date_map.target_frequency_id
        if dimension is not None and target is not None:
            message = "names a frequency dimension and a target frequency, which the IM makes mutually exclusive"
            issues.append(ValidationIssue(path=path, message=message))
        elif dimension is None and target is None:
            message = "names neither a frequency dimension nor a target frequency, and every SDMX format requires one"
            issues.append(ValidationIssue(path=path, message=message))
        elif dimension is None and date_map.mapped_frequencies:
            message = "maps frequencies without a frequency dimension; mapped frequencies go with one"
            issues.append(ValidationIssue(path=f"{path}.mapped_frequencies", message=message))


# Order matters: subclass checks come before MaintainableArtefact fallback.
_DISPATCH: tuple[tuple[type, Any], ...] = (
    (Codelist, _validate_codelist),
    (ConceptScheme, _validate_concept_scheme),
    (CategoryScheme, _validate_category_scheme),
    (ReportingTaxonomy, _validate_reporting_taxonomy),
    (AgencyScheme, _validate_agency_scheme),
    (DataProviderScheme, _validate_data_provider_scheme),
    (DataStructure, _validate_dsd),
    (Hierarchy, _validate_hierarchy),
    (DataConstraint, _validate_data_constraint),
    (AttachmentConstraint, _validate_attachment_constraint),
    (MetadataConstraint, _validate_metadata_constraint),
    (MetadataStructure, _validate_metadata_structure),
    (MetadataProviderScheme, _validate_maintainable),
    (DataConsumerScheme, _validate_data_consumer_scheme),
    (OrganisationUnitScheme, _validate_organisation_unit_scheme),
    (StructureMap, _validate_structure_map),
)


for _cls, _check in _DISPATCH:
    register(_cls, _check)


# ── Advisories: rules the IM states and no wire schema enforces (#481) ──
#
# Breaking one builds the artefact anyway, with an `ImRuleWarning`: every SDMX
# format can carry it, and refusing would break documents and builders that
# work today. Each `_check_` below is cited in the IM rule census as warned.


def _check_facet_sequence(fmt: Facet, path: str, issues: list[ValidationIssue], *, time_format: bool = False) -> None:
    """The sequence facets go together, as IM §3.6.3.3 states (#482).

    A sequence needs a start and an interval: `start_value` with a numeric
    `interval`, `start_time` with a `time_interval`. An interval, a start or an
    end means nothing outside a sequence. The XSDs type each facet on its own,
    so every format carries any combination.

    A time dimension's format (`time_format`) is the exception the schemas
    make: `TimeTextFormatType` allows `startTime` and `endTime` and prohibits
    `isSequence` and `timeInterval`, so there the two are a range's bounds.
    """
    sequence = fmt.is_sequence is True
    numeric = ("interval", "start_value", "end_value")
    timed = ("time_interval", "start_time", "end_time")
    stated = [
        name
        for name in (*numeric, *timed)
        if getattr(fmt, name) is not None and not (time_format and name in {"start_time", "end_time"})
    ]
    if not sequence:
        if stated:
            issues.append(ValidationIssue(path=path, message=f"{', '.join(stated)} without is_sequence=True"))
        return
    if fmt.interval is None and fmt.time_interval is None:
        issues.append(ValidationIssue(path=path, message="is_sequence=True with no interval or time_interval"))
    for interval, start, bounds in (("interval", "start_value", numeric), ("time_interval", "start_time", timed)):
        has_interval = getattr(fmt, interval) is not None
        if has_interval and getattr(fmt, start) is None:
            issues.append(ValidationIssue(path=path, message=f"a sequence with {interval} needs {start}"))
        bounded = [name for name in bounds[1:] if getattr(fmt, name) is not None]
        if bounded and not has_interval:
            issues.append(ValidationIssue(path=path, message=f"{', '.join(bounded)} without {interval}"))


def _facet_sequences(owner: object, path: str, issues: list[ValidationIssue]) -> None:
    """`_check_facet_sequence` over a component's or concept's representation and enumeration format."""
    for field_name in ("representation", "core_representation", "enumeration_format"):
        fmt: object = getattr(owner, field_name, None)
        if isinstance(fmt, Facet):
            _check_facet_sequence(fmt, f"{path}.{field_name}", issues)


def _advise_dsd(dsd: DataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    for kind in ("dimensions", "attributes", "measures"):
        for component in getattr(dsd, kind):
            _facet_sequences(component, f"{prefix}.{kind}[{component.id}]", issues)
    if dsd.measure_dimension is not None:
        _facet_sequences(dsd.measure_dimension, f"{prefix}.measure_dimension", issues)
    if dsd.time_dimension is not None and dsd.time_dimension.representation is not None:
        path = f"{prefix}.time_dimension.representation"
        _check_facet_sequence(dsd.time_dimension.representation, path, issues, time_format=True)


def _advise_concept_scheme(cs: ConceptScheme, prefix: str, issues: list[ValidationIssue]) -> None:
    for concept in cs.concepts:
        _facet_sequences(concept, f"{prefix}.concepts[{concept.id}]", issues)


def _advise_metadata_structure(msd: MetadataStructure, prefix: str, issues: list[ValidationIssue]) -> None:
    def _walk(attr: MetadataAttribute, path: str) -> None:
        _facet_sequences(attr, path, issues)
        for child in attr.children:
            _walk(child, f"{path}.children[{child.id}]")

    for attr in msd.attributes:
        _walk(attr, f"{prefix}.attributes[{attr.id}]")
    for target in msd.targets:
        for obj in target.target_objects:
            _facet_sequences(obj, f"{prefix}.targets[{target.id}].target_objects[{obj.id}]", issues)


def _advise_hierarchy(h: Hierarchy, prefix: str, issues: list[ValidationIssue]) -> None:
    for level in h.levels:
        if level.coding_format is not None:
            _check_facet_sequence(level.coding_format, f"{prefix}.levels[{level.id}].coding_format", issues)


def _check_constraint_choice(dc: DataConstraint, prefix: str, issues: list[ValidationIssue]) -> None:
    """Cube regions or key sets, not both, as IM §12.3.3.1 states (#491).

    The XSDs put both in one sequence, so every format carries both. FMR 12.4.2
    refuses such a constraint "for maintenance purposes".
    """
    if dc.regions and dc.data_key_sets:
        message = "holds both cube regions and data key sets; the IM gives a data constraint one or the other"
        issues.append(ValidationIssue(path=prefix, message=message))


#: A structure map's source and target kinds: a structure, or a structure usage.
_STRUCTURE_KIND = {
    "DataStructure": "structure",
    "MetadataStructure": "structure",
    "Dataflow": "structure usage",
    "Metadataflow": "structure usage",
}


def _check_structure_map_kinds(sm: StructureMap, prefix: str, issues: list[ValidationIssue]) -> None:
    """A structure map maps two structures or two structure usages, not one of each (IM §9.1.2.1).

    The XSDs type both ends `StructureOrUsageReferenceType`, so every format
    carries a mixed pair.
    """
    if sm.source is None or sm.target is None:
        return
    source = _STRUCTURE_KIND.get(sm.source.urn.artefact_class)
    target = _STRUCTURE_KIND.get(sm.target.urn.artefact_class)
    if source is not None and target is not None and source != target:
        message = f"maps a {source} to a {target}; the IM maps two structures or two structure usages"
        issues.append(ValidationIssue(path=prefix, message=message))


def _check_component_map_representation(sm: StructureMap, prefix: str, issues: list[ValidationIssue]) -> None:
    """A component map with more than one source or target names a representation map (IM §9.1.2.1).

    `ComponentMapType` makes `RepresentationMap` optional in every case.
    """
    for i, component_map in enumerate(sm.maps):
        many = len(component_map.sources) > 1 or len(component_map.targets) > 1
        if many and component_map.representation_map is None:
            message = (
                f"maps {len(component_map.sources)} sources to {len(component_map.targets)} targets with no "
                "representation map; the IM requires one to say how the values map"
            )
            issues.append(ValidationIssue(path=f"{prefix}.maps[{i}]", message=message))


def _advise_structure_map(sm: StructureMap, prefix: str, issues: list[ValidationIssue]) -> None:
    _check_structure_map_kinds(sm, prefix, issues)
    _check_component_map_representation(sm, prefix, issues)


def _check_mapping_arity(rm: RepresentationMap, prefix: str, issues: list[ValidationIssue]) -> None:
    """A mapping gives one source value per source, and one target value per target when it gives any (IM §10.1.2.1).

    "The RepresentationMapping sourceValues and targetValues must match the
    order" of the map's sources and targets. `ValueMappingType` bounds neither
    count, and its `TargetValue` is optional.
    """
    for i, mapping in enumerate(rm.mappings):
        wrong_sources = rm.sources and len(mapping.sources) != len(rm.sources)
        wrong_targets = rm.targets and mapping.targets and len(mapping.targets) != len(rm.targets)
        if wrong_sources or wrong_targets:
            message = (
                f"maps {len(mapping.sources)} source and {len(mapping.targets)} target values, and the map has "
                f"{len(rm.sources)} sources and {len(rm.targets)} targets; the values match them in order"
            )
            issues.append(ValidationIssue(path=f"{prefix}.mappings[{i}]", message=message))


register_advisory(StructureMap, _advise_structure_map)
register_advisory(RepresentationMap, _check_mapping_arity)
register_advisory(DataStructure, _advise_dsd)
register_advisory(ConceptScheme, _advise_concept_scheme)
register_advisory(MetadataStructure, _advise_metadata_structure)
register_advisory(Hierarchy, _advise_hierarchy)
register_advisory(DataConstraint, _check_constraint_choice)


def validate(msg: StructureMessage | MetadataMessage) -> None:
    """Check what only a message can know: its references resolve, and no artefact is in it twice.

    An artefact is checked as it is built: every rule that depends on
    it alone runs in its constructor and in `attrs.evolve`, so none can fail
    here, and passing one says so rather than appear to check it. What the
    target format can carry is `serialize`'s question (`check_serialisable`).

    Closed-world, as `validate_references` is: a reference must name an
    artefact in the message, so a partial edition — a dataflow without its DSD —
    fails, and is resolved against a richer registry instead.

    It warns with one `ImRuleWarning` on an IM rule between artefacts that no
    wire schema can enforce: a dataflow bound to the latest minor version of
    an evolving DSD with no dimension constraint (IM §5.3.2.1), a data
    constraint value its component's codelist does not hold or its text
    format does not allow (§12.3.3.1), a sentinel value that is not of
    its text format's type (§5.3.2.2), and a data structure whose metadata
    structure nests attributes or lacks one a usage names.

    Args:
        msg: A `StructureMessage`; a `MetadataMessage` holds no references to check.

    Raises:
        ValidationError: If a maintainable is in the message twice.
        ReferenceValidationError: If any reference fails to resolve.
        TypeError: If *msg* is an artefact or anything else.

    Example:
        validate(msg)   # no return; raises on any issue
    """
    if isinstance(msg, MetadataMessage):
        return
    if not isinstance(msg, StructureMessage):
        msg_text = (
            f"validate() takes a message, not {type(msg).__name__}; an artefact is checked as it is "
            "built (#492), so there is nothing left to validate on its own"
        )
        raise TypeError(msg_text)
    issues: list[ValidationIssue] = []
    check_duplicate_maintainables(msg, issues)
    if issues:
        raise ValidationError(issues)
    validate_references(msg)
    advisories: list[ValidationIssue] = []
    check_evolving_structure_constraints(msg, advisories)
    checker = FacetChecker()
    check_constraint_values(msg, advisories, checker)
    check_sentinel_values(msg, advisories, checker)
    check_metadata_usages(msg, advisories)
    advise(advisories)
