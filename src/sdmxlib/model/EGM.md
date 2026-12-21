# sdmxlib.model

## Overview

`sdmxlib.model` is the SDMX information model: about 60 modules of attrs
`@frozen` artefacts (codelists, concepts, data structures, dataflows,
constraints, mappings, hierarchies, categories, metadata structures and sets,
and the messages that carry them). It also holds typed `SdmxUrn` identity,
`Ref[T]` references that find their targets through a bound resolver, the
in-memory registry, construction-time rule checks and dict conversion. It
depends on the standard library, attrs, `typing_extensions`, `msgspec`
(`istring.py`), `lxml` (`_facets.py`) and `sdmxlib._time.as_utc` (17 modules),
and imports
nothing from `sdmxlib.formats`. One module is behavioural rather than data:
`rollup.py`'s `AncestorMap` imports `duckdb`, `polars`, `sdmxlib.session` and
`sdmxlib.sql`, holds a DuckDB connection and returns polars frames, for
hierarchical roll-ups.

## Interface

- `SdmxUrn[T]` (`urn.py`): generic typed SDMX URN. `ParsesUrn` gives a class a
  `parse_urn` classmethod that returns its own URN type. `SdmxUrn.owner()`
  gives the URN of the maintainable holding an item or component, and a
  maintainable URN unchanged (GH-404), through `_items.owner_urn`.
- `Ref[T]` (`ref.py`): frozen reference that always carries a URN. Build it
  with `Ref.to`, `Ref.of`, `Ref.unresolved` or `Ref(urn)`, and call it to
  unwrap the target. On access it asks its bound resolver first, then the
  object it was built with. `Ref.resolved` says whether the target can be
  found now, and `Ref.bound` whether the Ref has a resolver. `UnresolvedRef`
  is raised when you call a Ref or read an attribute through it and no target
  is found, including when its registry is closed.
- `SdmxRef` (`ref.py`): partial identity (agency, id, version, each optional)
  for `ArtefactList` lookup and filtering.
- `to_ref`, `to_optional_ref`, `to_refs` and `refuse_urn_text` (`ref.py`):
  attrs converters and validators that turn URNs into Refs and refuse raw URN
  text. `urn_of`, `artefact_urn`, `short_urn` and `target_urn` are URN helpers.
- `AnnotableArtefact`, `IdentifiableArtefact`, `NameableArtefact` and
  `MaintainableArtefact` (`base.py`): the IM's abstract classes, each a
  `__slots__ = ()` base declaring its fields as read-only properties the attrs
  subclasses override (GH-403). Annotable: `annotations`. Identifiable: + `id`,
  `uri`; the 13 components. Nameable: + `name`, `description`; the 12 items.
  Maintainable: + `maintainer`, `version` and the external-reference fields;
  the 33 artefacts, with the `sdmx_package`, `sdmx_class` and `msg_field`
  ClassVars and `urn_for(...)`. `OrganisationScheme` (`organisation.py`) is
  the base of the five organisation schemes.
- `ItemList[T: SupportsId]` and `ArtefactList[T: Maintainable]`
  (`collections.py`): sequences. `ItemList` is indexed by item id.
  `ArtefactList` is indexed by int, slice, bare id, `"AG:ID"`, `"AG:ID(ver)"`,
  `SdmxUrn` or `SdmxRef`. The module also defines the `SupportsId`,
  `SdmxItem`, `Maintainable` and `SupportsUri` protocols.
- `item()`, `ItemExpr` and `ItemPredicate` (`expr.py`): filter expressions
  for `ItemList.filter`.
- `Operators[P]` (`_operators.py`): the mixin whose `==` and `!=` return the
  `P` a class's `_compare` builds, for `ItemExpr` and the query language's
  `Col`, `Agg` and caseless string columns. It goes first among the bases.
- `SupportsGet`, `SupportsGetAll`, `SupportsAddAll` and `RegistryReader`
  (`registry.py`): the protocols every registry implements.
- `InMemoryRegistry` (`in_memory_registry.py`): URN-keyed store with `add`,
  `add_all`, `get`, `get_all`, `ref` and `__contains__`. `get` and `in` also
  answer an item URN (a `Code` inside a held codelist) through
  `resolve_item`, and `get` takes `expect=` to narrow the result by
  `isinstance`. `ref` returns a Ref bound to the registry's own resolver.
  `applicable_hierarchies`, `unique_hierarchy`, `allowed_codes`,
  `check_binding_drift` and `validate_binding` answer graph and drift
  questions. `add_all` can rewrite
  SDMX 2.1 versions (`rewrite.py`). `rewrite(msg, mapping)` (`rewrite.py`,
  `sl.rewrite`) returns a copy of a `StructureMessage` with chosen
  artefacts' URNs changed (`UrnMap`, old → new) and every `Ref`, item
  reference and `Link.urn` following, bound to the copy. With
  `annotation_refs`, the `title` of an annotation of those types follows too
  when it is a URN (`annotation_urns` finds them); it refuses, in one
  `ValidationError`, an item URN, a class change, two keys to one URN, a
  collision with a held artefact, and an inexact reference to a renamed
  artefact (GH-406). A `MetadataSet` added beside its metadataflow and MSD is checked against them (IM §7.4.2.1,
  GH-29): one `ImRuleWarning` per call names targets outside the flow's, attributes
  the MSD does not define or allow that often, and values their text format does not
  allow (`validation.metadata_sets_advisories`).
  A partial item scheme added over its full scheme is checked against it and
  the full scheme kept; a full scheme added over a partial replaces it and
  checks the partial (IM §3.5.3.1, GH-298, `validation.partial_scheme_advisories`).
- `Resolver`, `binding()` and `current()` (`_binding.py`), plus `MapResolver`
  and `document_binding` (`_resolvers.py`): the ContextVar binding that
  attaches every Ref built inside a block to a resolver.
- `register`, `register_advisory`, `enforce`, `issues_of` and `advisories_of`
  (`_invariants.py`): per-class rules checked when an artefact is built.
  `id_type`, `version_type`, `named`, `maintained_by`, `positive_integer` and
  the other validators in `_rules.py` check single field values.
- `DataStructure`, `Dimension`, `TimeDimension`, `MeasureDimension`,
  `Attribute`, `Measure`, `Group`, `AttachmentLevel` and `AttributeUsage`
  (`datastructure.py`): the DSD and its components. A `Dimension`,
  `Attribute`, `Measure` or `MetadataAttribute` holds its own representation
  in `local_representation`, the IM's ``localRepresentation``, and None when
  it states none. `representation` is the one in effect: the component's
  own, else its concept's core representation, read through the concept
  reference on each access. Writers write `local_representation`, and
  `sl.diff` and equality compare it (GH-622).
- `Facet`, `DataType`, `SentinelValue`, `to_representation` and
  `enumeration_ref` (`representation.py`): representations. A representation
  is a `Ref[Codelist | ValueList]`, a `Facet`, or `None`. A
  `MetadataAttribute`'s is narrower, `Ref[Codelist] | Facet | None` (IM
  §7.3.4.1): `to_codelist_representation` and `codelist_representation`
  (`metadatastructure.py`, the readers' entry) refuse a `ValueList`, and a
  metadata attribute's occurrences are checked as a DSD component's are
  (GH-28).
- `SdmxlibError`, `SdmxParseError`, `Refusal`, `ReadGap`, `ReadAssumption`,
  `ValidationIssue`, `ValidationError`, `SdmxWarning` and `ImRuleWarning`
  (`errors.py`), plus the `SdmxParseError` subclasses `SdmxConformanceError`
  and `LossyReadError` (`validation.py`): errors, diagnostics and warnings.
  Every exception class sdmxlib defines subclasses `SdmxlibError` and keeps
  its builtin base (`tests/unit/model/test_sdmxlib_error.py`); `errors.py`
  imports nothing from sdmxlib, so every layer can import the root.
- `StructureMessage` and `MetadataMessage` (`message.py`): message containers
  holding `ArtefactList`s. Each records the read's losses in `lost` and the
  values it supplied in `assumed`; `StructureMessage` also records
  `refused`.
- `period_bounds` and `period_range` (`period.py`): the first and last
  second of an SDMX time period (`2021`, `2021-Q2`, `2021-M06`, `2021-W01`
  and the other Gregorian and reporting shapes) as zoneless ISO date-times,
  and the inclusive `TimeRange` a set of periods covers. Either gives None
  for a period it cannot read. Exported as `sl.period_bounds` and
  `sl.period_range`.
- Other artefact classes: `Codelist`/`Code` (`codelist.py`),
  `ConceptScheme`/`Concept` (`concept.py`), `Dataflow` (`dataflow.py`),
  `CategoryScheme`/`Categorisation` (`category.py`),
  `ReportingTaxonomy`/`ReportingCategory` (`reporting.py`; a category names
  data or metadata structures, or dataflows or metadataflows, never both,
  GH-24), `DataConstraint`,
  `AttachmentConstraint` and `MetadataConstraint` with its
  `MetadataConstraintAttachment` and `MetadataTargetRegion` (`constraint.py`;
  Allowed only, one attachment alternative, at most two regions, GH-23),
  `StructureMap`,
  `StructureSet`, `RepresentationMap`, `ConceptSchemeMap`,
  `CategorySchemeMap`, `OrganisationSchemeMap` and `ReportingTaxonomyMap`
  (`mapping.py`),
  `Hierarchy`, `HierarchyAssociation` and `HierarchicalCodelist`
  (`hierarchy.py`), `ValueList` (`valuelist.py`), the agency, provider,
  consumer and unit schemes (`organisation.py`), `ProvisionAgreement`
  (`provision.py`), `MetadataProvisionAgreement` (`metadata_provision.py`),
  `MetadataStructure` (`metadatastructure.py`), `Metadataflow`
  (`metadataflow.py`), `MetadataSet` and `ReportedAttribute`
  (`metadataset.py`), and `Header` (`header.py`).
- Shared value types: `InternationalString`, a `Mapping` from tag to
  `LocalisedString`, with `InvalidTagError`, `MissingTagError`,
  `normalize_tag` and `tag_alias` (`istring.py`); `Annotation` and
  `Annotations` (`annotations.py`); and `Link` (`link.py`).
- `PathIndex` and `PathNavigation` (`_tree.py`): nested items keyed by path,
  shared by `CategoryScheme`, `ReportingTaxonomy`, `Hierarchy` and
  `MetadataStructure`.
- `ApiVersion` (`rest_api.py`): the SDMX-REST generation (`"2.1"` or `"3.0"`), which changes
  `DataStructure.key_slot_ids`.
- `check_serialisable(msg, *, version=None, allow=frozenset())`
  (`_serialisable.py`, exported by `validation`): what a message and a target format require before
  writing. `allow` takes `Deviation` names (`DEVIATIONS`), each skipping one
  check; an unknown name raises `ValueError` (GH-398).
- `allowed_codes(structure, constraints, *, at=None)` (`allowed.py`,
  `sl.allowed_codes`): the codes the Allowed data constraints given leave
  each enumerated component of a DSD or dataflow, by component id; a
  component no constraint narrows is absent (GH-491). Constraints intersect,
  included cube regions union, an excluded region or data key narrows only
  when it names one component, and a cascade selects a code's descendants
  through the codelist's `narrower_map`. `attached_constraints(registry,
  flow)` gathers the Allowed constraints attached to a flow, its DSD and its
  provision agreements, for the registries' `allowed_codes(flow)`.
- `outbound_refs(artefact)` (`outbound.py`, `sl.outbound_refs`): the URN of
  each maintainable an artefact references, one hop, sorted; an item
  reference names its scheme, and a late-bound version stays as spelled
  (GH-13). `binds(reference, urn)` says whether such a reference names the
  artefact at `urn`, a late-bound version naming every version it may
  resolve to.
- `submission_order(msg)` and `agency_declarations(msg)` (`_order.py`): a
  message's artefacts in an order each can load alone in, after what it
  references, after the agency scheme declaring its maintainer, and versions
  of one artefact ascending; and each agency, as a maintainer spells it, with
  the URN of the message's scheme declaring it. `FmrRegistry.submit` sends
  in this order and `migration` predicts an append along it.
- `diff(left, right, *, ids=False)` (`diff.py`, `sl.diff`): normalised field
  path → first example where two model objects disagree. A `Ref` is equal by
  URN, private fields are skipped, an `ItemList` is compared by id, and a
  field marked `unordered()` (`_refshape.py`: an attribute's and a metadata
  attribute usage's `related_dimensions`) as a set (GH-401). `ids=True` names
  each member, as `member_key` spells it (its id, or its index for one with
  none), in place of `[]`; `parse_path` splits a path into class, fields and
  kind (GH-538).
- `model.validation` holds the artefact rules and `validate`, and re-exports
  the public names of the four private modules it is split into:
  `_references.py` (`validate_references`, `reference_issues`,
  `collect_refs`), `_advisories.py` (the metadata-set, partial-scheme and
  constraint-value advisories), `_serialisable.py` (`check_serialisable`,
  `check_writable`, `check_metadata_serialisable`: what each wire format
  refuses) and `_shared_checks.py` (the checks both `validation` and
  `_serialisable` run). None of the four imports `validation`;
  `tests/unit/model/test_validation_names.py` holds the public names.
- `validate` and `validate_references`, `to_dict` and
  `from_dict` (`convert.py`), and `DataflowBinding`, `DriftIssue` and
  `DriftError` (`binding.py`); `validate_binding` (`_drift.py`), the drift
  check behind every registry's method of that name. `validate_references` accepts a late-bound
  reference (`1.0+.0`) to a version the message holds that it binds to;
  `validate` then warns with one `ImRuleWarning` on a dataflow late-bound to
  an evolving DSD's minor versions with no dimension constraint (IM
  §5.3.2.1, GH-27), on a data constraint value that is no item of the
  codelist or value list its DSD enumerates the component with, or that its
  text format does not allow (§12.3.3.1; a `remove_prefix` value set and a
  codelist with extensions are not compared), on a sentinel value that
  is not of its text format's type (§5.3.2.2), and on a data structure whose
  metadata structure nests an attribute or lacks one its usages name
  (SDMX-ML 3.x's documentation, GH-299).
- `FacetChecker` (`_facets.py`): whether a value meets a text format, for
  `validation.py`. libxml2 checks the type and the pattern as XML Schema
  defines them; SDMX's own text types come from `_facet_types.xsd`, a copy of
  SDMXCommon.xsd's definitions that `tests/unit/model/test_facets.py` holds to the
  vendored schemas. Lengths, bounds and `decimals` are checked in Python; the
  sequence facets are not checked. One checker serves one validation run.
- `version_key`, `compliance`, `unwritable`, `is_final`, `unreferenceable` and
  `late_binds` (`version.py`): version ordering, which SDMX grammar (2.1 or
  3.x) accepts a version, and which versions a late-bound reference takes.

## Invariants

- No model class's instances carry a `__dict__`: every base declares empty
  slots, so a 579,951-code codelist holds slotted codes only
  (`tests/unit/model/test_im_bases.py`).

- Every language tag the model holds is in the form `normalize_tag` returns:
  lowercase and RFC 5646 well-formed (GH-280). `InternationalString`,
  `LocalisedString`, `AnnotationURL.lang`, `RegionValue.lang` and
  `Link.hreflang` normalise as they are built and raise `InvalidTagError` (a
  `ValueError`) for a malformed tag, and an `InternationalString` refuses two
  texts of one tag. Every public `lang` / `langs` parameter normalises the
  same way (`tests/unit/repo/test_language_tags.py` lists them).
  `_istring_build.from_normalized` skips the check, for the store
  readers and the format readers, which check tags themselves.
- An `InternationalString` holds `str` texts and builds a `LocalisedString`
  only when a lookup returns one. A malformed tag raises from every lookup,
  `in` included, and a tag not held raises `MissingTagError` from `[]` only.
  Serialisers read the texts through `_backing()` and `_emit_pair()`, which
  return the stored map uncopied; `as_dict()` returns a copy. A generated name
  that joins a base name and a tag writes the tag through `tag_alias`.
- Every domain class is attrs `@frozen`. An artefact or item is
  `@frozen(unsafe_hash=False)`, so it compares by value and cannot be hashed;
  key collections by `urn`. To change one, make a copy with `attrs.evolve`.
  Derived state set in `__attrs_post_init__` goes through
  `object.__setattr__`. `LocalisedString` is the one exception: a frozen
  `msgspec.Struct`, built on every `InternationalString` lookup, where attrs
  cost twice as much per lookup (the suite design's
  `bench_lookup_fair.py`).
- A `Ref` is built only from an `SdmxUrn`. `__attrs_post_init__` rejects
  anything else and suggests `Ref.to` (for an artefact) or `SdmxUrn.make` (for
  a child item).
- A Ref compares and hashes by URN alone, because `_target` and `_resolver` are
  `eq=False`. The factories (`Ref.unresolved`, `Ref.of`, `Ref.to`, and the
  `to_ref` converters through them) bind the resolver `current()` returns. A
  bare `Ref(urn)` has no resolver, and `InMemoryRegistry.ref` binds the
  registry's own. A Ref is never rebound in place. `InMemoryRegistry.add`
  stores a rebound copy (`_rebind.py`) and leaves the caller's object
  untouched.
- `InMemoryRegistry._intern` replaces an entry by URN in `_store` and in the
  new object's type bucket of `_by_type`, and removes it from the replaced
  object's bucket when the class changed (a `GeographicCodelist` over a
  `Codelist` shares its URN), so `get` and `get_all` agree (GH-263).
- The model holds SDMX 3.x versions. `add` refuses a version that only SDMX 2.1
  accepts. `add_all` can rewrite such versions instead.
- A `MaintainableArtefact` subclass is expected to set `sdmx_package`,
  `sdmx_class` and `msg_field`. Nothing enforces it.
- `enforce()` runs as each artefact is built. It raises `ValidationError` with
  every broken rule, before any advisory is checked. When every rule passes,
  it emits one `ImRuleWarning` per artefact carrying every broken advisory.
  It is skipped when attrs validators are disabled. When several classes in the MRO register
  checks, only the first one's checks run.
- A `StructureMap` refuses a date map naming both a frequency dimension and
  a target frequency, or neither (IM §9.1.4.2, the XSDs' required choice). It
  warns on a structure-to-usage map and on a many-valued component map with
  no representation map (§9.1.2.1); a `RepresentationMap` warns on a mapping
  whose value counts do not match its sources and targets (§10.1.2.1) (GH-26).
- The model imports nothing from `sdmxlib.formats` and holds no XML, JSON
  or HTTP code. Its artefacts do no I/O; `rollup.AncestorMap` is the one
  class that queries DuckDB. Public signatures carry `Any` in five places:
  `from_dict`'s `data: dict[str, Any]`, `Ref.__getattr__`'s return, the
  `ItemList.to_dict` and `ArtefactList.to_dict` return `dict[Any, T]`, and
  `ItemExpr.is_in`'s `Collection[Any]`.
- Modules whose names start with `_` are internal to sdmxlib.
  `formats/`, `storage/`, `local/`, `edition/`, `api/` and `query/` import
  them. `_label_match.py` holds string-matching SQL fragments used only by
  `query/`.

## Side Effects

- The ContextVar `sdmxlib_ref_binding` (`_binding.py`) holds the current
  resolver.
- `register()` fills the `_CHECKS` and `_ADVISORIES` dicts in `_invariants.py`
  at import time.
- `functools.cache` and `lru_cache` keep class-shape analysis (`_refshape.py`,
  `_items.py`). `MaintainableArtefact.__init_subclass__` increments a counter
  that invalidates the `_items` cache.
- `enforce()` warns through `warnings.warn(..., skip_file_prefixes=...)`, so
  the warning points at the caller's line.
- `istring.py` keeps `_SEEN_TAGS`, the tags `normalize_tag` has accepted,
  which it returns unchecked, cleared at 1,024. At import it reads `SDMXLIB_ISTRING_AUDIT`; when set, the
  `InternationalString` lookups append each new calling `file:line` to the
  file `SDMXLIB_ISTRING_AUDIT_OUT` names (GH-309's migration audit).
- `InMemoryRegistry` keeps its state in memory: `_store`, `_by_type`,
  `_rewritten`, and `_resolver`, a `MapResolver` over `_store` whose
  item-lookup cache every `_intern` clears through `forget_items()`.
- No file, network or thread I/O, apart from `rollup.AncestorMap`'s DuckDB
  queries.

## Verification

- `tests/unit/model/test_allowed_codes.py`: each way constraints combine, cascade
  and validity, and `InMemoryRegistry` and `LocalRegistry` giving the same
  answer over the same constraints.
- Run: `just test` (unit tests) and `just check` (lint and typecheck).
