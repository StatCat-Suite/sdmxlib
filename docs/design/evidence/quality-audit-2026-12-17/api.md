# sdmxlib public API audit: minimality and consistency

Audited at `main` 40ded75e (v0.98.0), 2026-12-17. Read-only: no repo file changed.

Artifacts in this folder:

- `signatures.json`: `inspect` dump of every name in `sdmxlib.__all__`. For each class it holds `__init__` and every public member (kind, signature, defining class). Made by `../scratchpad/dump.py`.
- `usage.txt` / `usage.json`: each `__all__` name counted as a whole word in sdmxlib `src/` (minus `__init__.py`), `tests/`, user docs, `sl.NAME` spellings, `../statcatlib` and `../sdmxlib-rest`. Generic words (`read`, `len`, `schema`, `item`, `parse`, `union`, `validate`) over-count, so read those rows as upper bounds.
- `method_usage.txt`: call-site counts for the methods and properties named below, per repo.

Counting caveat: on this machine `git grep -E` drops matches when `\b` follows an identifier (`\.agency_id\b` finds 0 where `\.agency_id` finds 116). Every count below was made without a trailing `\b`.

## 0. Surface at a glance

| Measure | Today |
|---|---|
| Names in `sl.__all__` | 262: 181 classes, 26 exceptions, 13 enums, 28 functions, 10 type aliases, 2 modules (`migration`, `versions`), 2 objects (`q`, `schema`) |
| Names in subpackage `__all__`s documented in `docs/api.md` | `edition` 59, `inventory` 84, `migration` 28, `storage` 8, `builders` 6, `testing` 5. With `sl.*`, about 450 documented names |
| `:::` entries in `docs/api.md` | 376. 371 use a deep path such as `sdmxlib.api.registry.RestRegistry`, 5 use `sdmxlib.X` |
| Modules | 213. 117 have no `_` in their path (the brief said 100; `walk_packages` finds 117) |
| Public members on exported classes | 2,466: 745 methods, 1,721 properties and fields |
| Callables with a signature (functions, `__init__`s, methods) | 993 |
| Method names shared by two or more exported classes | 122. 41 of them have more than one signature |
| Bool parameters callable by position | 116, nearly all attrs `__init__`s |
| Members common to all six registry classes | 3 (`get`, `check_binding_drift`, `validate_binding`) out of a union of 63 |

Sibling dependence: statcatlib and sdmxlib-rest use 104 of the 262 `sl.*` names (whole-word count). They also import deep paths that `sl.*` does not cover. statcatlib imports `sdmxlib.storage._manifest.BindingCount` (a private module), `sdmxlib.storage.schema.SCHEMA_VERSION` (23 sites), `sdmxlib.model.in_memory_registry` (17) and `sdmxlib.model.codelist` (15). sdmxlib-rest imports `sdmxlib.model.message` and `sdmxlib.model.constraint`. Any move of a model module breaks both repos even when the `sl.*` name stays.

---

## 1. Several ways to do one thing

### 1.1 Reaching a component's enumeration (9 spellings)

`Dimension`, `Attribute`, `Measure` and `MetadataAttribute` offer:

| Member | Returns | When unresolved or not a codelist |
|---|---|---|
| `representation` | `Ref[Codelist \| ValueList] \| Facet \| None` | n/a |
| `representation()` | the target | raises `UnresolvedRef` |
| `codelist` (property) | `Codelist` | raises `TypeError` or `UnresolvedRef` |
| `value_list` (property) | `ValueList` | raises |
| `resolved_codelist` | `CodelistLike \| None` | `None` |
| `resolved_enumeration` | `EnumerationLike \| None` | `None` |
| `enumeration_urn` (Dimension only) | `SdmxUrn \| None` | `None` |
| `codes` | `ItemList[Code] \| None` | `None` |
| `code_ids()` | `list[str] \| None` | `None` |

The raising pair and the `None` pair answer the same question with opposite failure contracts. `enumeration_urn` duplicates `representation.urn`. Use counts: `resolved_codelist` src 4 / tests 7, `resolved_enumeration` 11/1, `enumeration_urn` 0/2, `value_list` 0/5. Neither sibling uses any of these.

**Keep** `representation` (spec term: `LocalRepresentation`), `codelist` and `value_list` (the raising, typed unwraps CLAUDE.md shows), and `code_ids()` (the cheap path). **Drop** `resolved_codelist`, `resolved_enumeration` and `enumeration_urn`. `match comp.representation:` or `isinstance` narrows as well, and an internal `_enumeration()` helper can serve the 11 `src` call sites. Consider dropping `codes` too: since #398 it builds a full `ItemList`, which `codelist.codes` already says outright.

Breakage: none in the siblings. Upgrading entry: one section listing the three removals and their replacements.

The `codes` docstring opens with "**Materialised, which it was not before.**", and `sl.serialize`'s docstring has a paragraph starting "This used to default to `False`". Both narrate history, which breaks the "Living text states current behaviour" rule. Fix them in the same change.

### 1.2 Listing artefacts from a registry (3 ways) and reading one codelist (2 ways)

- `reg.get_all(sl.Codelist)` returns `list[T]` (Local, Edition, InMemory).
- `reg.artefacts(sl.Codelist)` returns a lazy `Query[ArtefactRow, Maintainable]` (Local, Edition).
- `reg.query(sl.q.codelist)` returns a `Query` (Rest, Fmr, Local, Edition). upgrading.md calls this "the entry".
- `reg.codelist(urn)` returns `LazyCodelist | None`. It duplicates `reg.get(urn)`, which already returns `LazyCodelist | None` on a local registry. It also accepts a `str`, which `get` refuses.

**Keep** `get` (identity) and `query(sl.q.*)` (listing), as upgrading.md's "One `get`" and "Queries" sections intend. **Drop** `artefacts()` (src 2, tests 15, statcatlib 1) and `codelist()` (src 3, tests 14, statcatlib 1 real site in `store.py:7432`). Keep `get_all` only on `InMemoryRegistry`, which has no `query`; on Local/Edition it is `query(...).collect()` (statcatlib 2, sdmxlib-rest 8 sites).

### 1.3 Putting artefacts into a registry (4 ways)

`reg.add(a)`, `reg.add_all(iterable)`, `reg.ingest(in_memory_registry)` (src 3, tests 24, statcatlib 7), `sl.read(path, registry=reg)`, and `RestRegistry.load(path)` ("Load artefacts from a local SDMX file into this registry"). `load` and `read(registry=)` do the same thing.

**Keep** `add` / `add_all` and `read(..., registry=)`. **Drop** `RestRegistry.load` (src 2, tests 11, siblings 0). Fold `ingest(reg)` into `add_all(reg.get_all(...))`, or keep it only if a measurement shows the bulk path is faster (statcatlib has 7 sites).

### 1.4 Reading and writing SDMX files (parse/read/load/scan/download)

| Name | Input | Notes |
|---|---|---|
| `sl.read(source)` | `str \| Path \| bytes` | wraps `parse` |
| `sl.parse(data)` | `bytes` | a strict subset of `read` |
| `RestRegistry.load(source)` | `str \| Path \| bytes` | see 1.3 |
| `sl.read_all_structures(directory)` | directory | pairs with `download_all_structures` |
| `reg.scan_csv(source)` / `scan_json` | data | observations; Polars' `scan_*` sense |
| `reg.download(...)`, `download_structures(...)`, `download_all_structures(...)` | REST | write bytes or a file |

`read` accepts everything `parse` accepts. sdmx1 (`read_sdmx`) and pysdmx (`read_sdmx`) each have a single reader. **Keep** `sl.read`. **Drop** `sl.parse` from `sl.*` (src 31, tests 22 by whole word, which includes `parse_urn` prose; siblings 0 real calls). The exceptions' docstrings name `parse` (`LossyReadError`, `SdmxErrorMessage`) and need the same edit.

Writers: `serialize(version="2.1")`, `to_xml(version=None)` and `to_json()` are three entries with different defaults for the same parameter. Format selection is also spelled two ways. `read`, `parse`, `serialize` and `check_serialisable` take a stringly `version="json" | "2.1" | "3.0" | "3.1"`, while `download*` takes `fmt: StructureFormat | DataFormat` enums. `RestRegistry(api: str = "2.1")` ignores the existing `sl.ApiVersion = Literal["2.1", "3.0"]`.

**Keep** `to_xml` / `to_json`: sdmx1 also uses `to_xml`, and the names say the wire format. **Drop** `serialize` (siblings 0; statcatlib 12 and sdmxlib-rest 9 sites already use `to_xml` / `to_json`). Type `version` as a `Literal` and annotate `api` as `ApiVersion`.

### 1.5 Validation (5 verbs over two checks)

`sl.validate(msg)` raises. `sl.check_serialisable(msg, *, version, allow)` raises. `sl.validate_references(msg)`. `reg.validate_binding(b)` returns `None`, while `reg.check_binding_drift(b)` returns `list[DriftIssue]`. `ObsQuery.validate(chunk_rows=)` returns a `DataFrame` report, so a single verb has two contracts. `sdmxlib.edition.check_edition` returns a `Report`.

Proposal: `validate*` raises and `check*` returns findings, applied everywhere. Fold `check_serialisable` into `validate(msg, *, version=None, allow=())`. Rename `ObsQuery.validate` to `check` because it returns a report. Siblings 0 for all of these.

Spelling: `serialize` / `normalize_tag` / `materialize` use -ize, while `check_serialisable` uses -ise. Spec class names are British (`Categorisation`, `OrganisationScheme`). Pick -ize for verbs the library invents (Python and Polars convention) and keep spec spellings for spec terms. Today `check_serialisable` is the one outlier.

### 1.6 SQL escape hatches on `LocalRegistry` (4) and `DuckDBDataStore` (3)

`reg.execute(sql, params: list)` returns `list[tuple]`. `reg.sql(text, **params)` returns `RawSql`. `reg.session()` returns a `Session` with its own `execute`. `reg.connection` is the raw DuckDB connection. `DuckDBDataStore` adds `execute`, `session` and `inspect()`, which returns a `SchemaInspector`. `execute` takes positional `list` params while `sql` takes `$name` keyword params, so one store has two placeholder conventions. CLAUDE.md prefers `$name`.

**Keep** `sql()` (documented as "the escape hatch", `$name` style) and `session()` (lifecycle). Make `execute` and `connection` package-internal (rule 4 of the public/private barrier). Breakage is hard to size: `.execute(` matches 358 statcatlib and 26 sdmxlib-rest lines, but most are DuckDB-connection calls. A `git grep` for `reg.execute`, `registry.execute` and `_s().execute` would settle it before the change.

### 1.7 Making a `Ref` (5 ways) and a URN (6 ways)

`Ref.of(urn, obj)`, `Ref.to(obj)`, `Ref.unresolved(urn)`, `scheme.ref_to(item_id)` (11 classes) and `reg.ref(urn)` (Local, Edition, InMemory). `Ref.of` and `Ref.to` both build a resolved Ref; `to` derives the URN. Keep `Ref.to`, `Ref.unresolved` and `ref_to`. Make `Ref.of` internal: its own docstring says "Useful in tests and format readers". It has src 5 / tests 25 uses and none in the siblings.

URN spellings: `X.urn_for(agency=, id=, version=)` (39 classes), `X.parse_urn(text)` (58), `SdmxUrn.parse(text)`, `SdmxUrn.parse_item(text)`, `SdmxUrn.make(type, package=, artefact_class=, ...)` (documented as "Low-level factory"), `sl.artefact_urn(a)` and the `a.urn` property. `artefact_urn`'s docstring says "Prefer `artefact.urn` where the type is known". Drop `artefact_urn` from `sl.*` but keep it importable for statcatlib (11 sites, mostly via `sdmxlib.model.registry`). Make `SdmxUrn.make` internal (src 39, tests 83, statcatlib 6). Also make `parse_rest_ref` internal: it is on 34 public classes and parses REST paths for `api/`.

### 1.8 Three filter languages over collections

`ItemList.filter(lambda)`, `ItemList.filter(sl.item("is_enumerated"))` (`ItemExpr` and `ItemPredicate`) and `LazyCodelist.codes.filter(sl.q.code.id.str.starts_with(...))`. upgrading.md's "The four DSLs are gone" says one replacement now stands for all four, yet `sl.item` remains a fifth, smaller DSL. It has src 13, tests 4, about 11 doc lines, 0 sibling uses, and appears in CLAUDE.md's Common patterns. **Drop** `sl.item`, `ItemExpr` and `ItemPredicate`, and keep the lambda (plain Python) plus `sl.q` (the path language). CLAUDE.md's Common patterns needs the same edit.

### 1.9 Observations (2 ways) and the `DataStore` protocol

`reg.obs(flow)` returns `ObsQuery`. `DuckDBDataStore.obs(binding, *, dsd=None)` also returns `ObsQuery`. `LocalRegistry.write_observations` and `DuckDBDataStore.write_observations` both write. The `DataStore` protocol (`sdmxlib/data_store.py`) has drifted from both implementations:

```text
DataStore        (*, schema, table, source, partition_by=(), mode: 'overwrite'|'append', lake_alias='lake')
DuckDBDataStore  (*, schema, table, source, partition_by=(), sorted_by=(), mode: ...|'merge', keys=(), lake_alias='lake')
LocalRegistry    (*, schema, table, source, partition_by=(), sorted_by=(), mode: ...|'merge', keys=())   # no lake_alias
```

`LocalRegistry` does not satisfy `DataStore`. The root `EGM.md` also documents the old protocol signature. The protocol has one real implementation and no sibling use (statcatlib 0, sdmxlib-rest 0). **Drop** `DataStore` and `WriteSource` from `sl.*`, or bring the protocol back in line with its implementations and add an `assert_type`/protocol-conformance test so it cannot drift again. Of the two, drop it.

### 1.10 `diff` and the other comparison helpers

`sl.diff(left, right, *, ids=False) -> dict[str, str]`, `reg.check_binding_drift(b) -> list[DriftIssue]`, `sl.outbound_refs(a) -> list[SdmxUrn]` (named "refs", returns URNs) and the migration package's `Expected.covers`. `diff` is a single function with a single job; nothing duplicates it. Rename `outbound_refs` to `outbound_urns`, or have it return `Ref`s (siblings 0).

### 1.11 Dict conversion

`sl.to_dict(artefact)` gives a nested plain dict. `sl.from_dict(cls, data: dict[str, Any])` is the only `sl.*` signature with `Any` in it. `ItemList.to_dict(key)` builds a dict keyed by an attribute: same name, different operation. `InternationalString.as_dict()` uses a second verb for the same thing. Nothing in `src/` uses `to_dict` / `from_dict` outside the module (2 sites each), and the siblings never use them. The wire formats already serialise through msgspec. **Drop** `sl.to_dict` / `sl.from_dict`, or move them to a `sdmxlib.model.convert` import if a user needs them. Rename `InternationalString.as_dict` to `to_dict` to match Polars (statcatlib 95 `.as_dict(` lines, many of them its own; check before the rename). Rename `ItemList.to_dict(key)` to `by(key)` or drop it, since `{x.id: x for x in items}` covers it.

---

## 2. One operation, several spellings

### 2.1 Registry method sets

Presence matrix (m method, c classmethod, p property, - absent):

```text
member                  Rest Fmr  Fed  Local Edit InMem
get                     m    m    m    m     m    m      ← 4 signatures (below)
check_binding_drift     m    m    m    m     m    m
validate_binding        m    m    m    m     m    m
allowed_codes           m    m    -    m     m    m
availability            m    m    -    m     m    -
obs                     m    m    -    m     m    -
query                   m    m    -    m     m    -
close / context mgr     m    m    -    m     m    -      ← Federated and InMemory are not context managers
scan_csv / scan_json    m    m    -    m     -    -
refused                 p    p    -    p     p    -
get_all                 -    -    -    m     m    m
ref                     -    -    -    m     m    m
applicable_hierarchies  -    -    -    m     m    m
unique_hierarchy        -    -    -    m     m    m
add / add_all           -    -    -    m     -    m
code_map / dsd_code_map -    -    -    m     m    -
codelist / dsd          -    -    -    m     m    -
artefacts / browse      -    -    -    m     m    -
binding_for / locate    -    -    -    m     m    -
metadata_report         -    -    -    m     m    -
metadata_for_target     -    -    -    m     m    -
reported_attributes     -    -    -    m     m    -
to_registry             -    -    -    m     m    -
execute/session/connection -  -    -    m     m    -
open / from_connection  -    -    -    m/c   m/c  -
edition                 -    -    -    c     c    -      ← LocalRegistry.edition() returns an EditionRegistry
build/ingest/drop/replace/sql/transaction/write_observations/unstorable  Local only
download, download_structures, download_all_structures, load  Rest/Fmr only
submit                  -    m    -    -     -    -
routing / default / source_for                Fed only
```

Drift found:

1. **`get` has four signatures.** Rest and Fed take `resolve=` and `partial=`, Local takes `eager=`, InMemory takes neither, and the `RegistryReader` protocol takes only the target. upgrading.md records that Local refuses `resolve=` with a reason. `eager=` is the one keyword only Local has. Since #492 every local `Ref` binds lazily, so `eager=True` means `.materialize()` and could be spelled that way: `reg.get(urn).materialize()`.
2. **Flow parameters are spelled two ways.** `obs`, `availability`, `dsd`, `binding_for` and `download` take `flow: Dataflow | Ref | SdmxUrn`. `allowed_codes`, `applicable_hierarchies` and `unique_hierarchy` take `dataflow: Dataflow`, which is narrower and named differently. Use `flow` with the full union everywhere.
3. **Local lookups accept `str`; `get` refuses it.** `code_map(codelist_urn: str | SdmxUrn)`, `dsd_code_map(dsd_urn: str | SdmxUrn)`, `codelist(urn: str | SdmxUrn)`, `metadata_report(set_urn: str | SdmxUrn)` and `metadata_for_target(target_urn: str | SdmxUrn, ...)` all take a plain string. `ArtefactList.get(key: str | SdmxUrn | SdmxRef)` does too. upgrading.md's "A `str` is not identity" section made `get` refuse a string for exactly this reason. Make these positional-only `SdmxUrn | Ref` as well.
4. **`reg.code_map(urn, *, lang)` / `reg.dsd_code_map(urn, *, lang)` duplicate `codelist.code_map(lang=)` / `dsd.code_map(lang=)`** under different names: `dsd_code_map` and `code_map`. The registry versions are a SQL fast path. Push that path into `LazyCodelist.code_map`, which already exists, and drop the two registry methods (statcatlib 12 `.code_map(` lines, mostly the model method; sdmxlib-rest 2).
5. **`metadata_report(set_urn) -> list[MetadataSection]`.** "Report" is the SDMX 2.1 `MetadataReport` layer, which SDMX 3.0 dropped, and CLAUDE.md says the library follows 3.0. `MetadataSection` is not an IM term either. It is a flattened view of `ReportedAttribute`, and `reported_attributes()` already returns `Query[ReportedAttributeRow, MetadataSection]`. Drop `metadata_report` in favour of `reported_attributes().filter(...)` (statcatlib 3 sites). Consider renaming `MetadataSection` to a row type.
6. **`LocalRegistry.edition(path)` returns an `EditionRegistry`.** The classmethod is defined on `EditionRegistry` and inherited. Call sites: `LocalRegistry.edition(` 16 src, 102 tests, 7 statcatlib, 9 sdmxlib-rest. `EditionRegistry.edition(` has 1. A reader expects `LocalRegistry.X()` to build a `LocalRegistry`. The constructors overlap as well: `__init__(uri)`, `open()` (an instance method that returns `Self`), `from_connection(conn)`, `build(path)` and `edition(path)`. Keep `EditionRegistry.edition(path)` as the only way to open a sealed edition, and make the inherited `LocalRegistry.edition` raise, or move it to a module function `sdmxlib.edition.open_edition(path)`. Breakage: 16 statcatlib/sdmxlib-rest sites, mechanical.
7. **Identity of the source: `RestRegistry(id=)` vs `LocalRegistry(source_registry=)`.** The latter repeats on `add`, `add_all`, `ingest`, `from_connection` and `build`. These look like two names for the provenance label. Confirm and unify on `source_registry`.
8. **`FederatedRegistry` is not a context manager and has no `close`.** It also has no `obs`, `query` or `availability`, although upgrading.md says "A registry answers for observations as well as artefacts". Document it as a `get`-only router, or route `obs` / `query` through it. `InMemoryRegistry` has no `close`, which is fine because it holds nothing.

### 2.2 Agency: three spellings for one id

- Constructors: `Codelist(id, maintainer: Agency | str, ...)`, used by 35 classes.
- Property: `.agency_id`, on 39 classes (src 116, tests 87, statcatlib 1, sdmxlib-rest 10).
- URN, Ref, and the path language: `urn_for(agency=)` (47 signatures), `SdmxUrn.agency`, `Ref.agency`, `sl.q.codelist.agency`. upgrading.md renamed `agency_id` to `agency` in projected columns ("Projected columns are named the way you wrote them").
- `AgencyScheme.ref_to(agency_id)`.

The IM attribute is `maintainer` (an `Agency`); the URN and REST part is `agencyID`. sdmx1 uses `maintainer`; pysdmx uses `agency`. **Keep** `maintainer` for the object and `agency` for the id string. Rename the `.agency_id` property to `.agency`, which matches `SdmxUrn.agency`, `Ref.agency`, `urn_for(agency=)` and the query columns. Breakage: 11 sibling sites. `DataflowBinding.agency_id` is a stored field and moves with it, which touches the storage column `agency_id`; keep the column name and change the attribute only. Upgrading: one section with a find-and-replace for `.agency_id` → `.agency`.

### 2.3 `lang`

Required keyword everywhere it should be: `code_map`, `column_labels`, `polars.label`, `structure_frame` and `ObsQuery.sink_json`. Two exceptions:

- **`Query.frame(labels=..., label_suffix=...)` and `Select.collect(labels=..., label_suffix=...)`.** `labels` holds BCP-47 tags and is passed on as `label(..., lang=labels, suffix=label_suffix)`. That is the same operation as `sdmxlib.polars.label(lf, dsd, *, lang, suffix)` with different keyword names. Rename to `lang=` and `suffix=`. The default `()` means no labels, so this is opt-in and needs no required `lang`. Breakage: statcatlib 3 `labels=` lines (check that they are these calls), sdmxlib-rest 0.
- `InternationalString.pick(*langs)` and `MissingTagError(langs, ...)` use the plural for a sequence, which is consistent. `AnnotationURL(lang=None)`, `RegionValue(lang=None)` and `LocalisedString(text, lang)` are data fields (`xml:lang`), not lookups. Fine.

No `language` / `languages` spelling exists anywhere.

### 2.4 Item-id parameter names

The same parameter has many names across classes:

- `drop()`: `agency_ids`, `category_ids`, `code_ids`, `concept_ids`, `ids` (DataConsumerScheme, OrganisationUnitScheme), `provider_ids`, `component_ids`, `attribute_ids`.
- `ref_to()`: `agency_id`, `path`, `code_id`, `concept_id`, `consumer_id`, `provider_id`, `component_id`, `unit_id`.
- `get()`: `id` (ItemList), `item_id` (Query), `path` (hierarchical schemes), `key` (ArtefactList).
- Tree navigation (`narrower`, `depth_of`, ...): `code_id` on codelists, `path` on hierarchical schemes.
- `by_id()`: `item_id` (eager), `node_id` (LazyHierarchy).

Every one of these is a keyword-callable public name. Make them positional-only (`/`) so the name stops being API, or settle on `ids` / `id` / `path`. Positional-only is the smaller change and breaks no positional caller.

### 2.5 Same name, different shape

| Name | Shapes |
|---|---|
| `codes` | field `ItemList[Code]` (Codelist); property `ItemList \| None` (Dimension); method `codes() -> frozenset[str]` (KeyValue, ComponentValueSet) |
| `collect()` | `list[A]` of artefacts (Query, ObsQuery, Page); `pl.DataFrame` (Select, RawSql, AncestorMap) |
| `to_sql()` | `tuple[str, list]` (SqlRelation, ValueSet, AncestorMap); `CompiledQuery` (Query, Select) |
| `by_id()` | `ItemList` (Hierarchy); `Query` (LazyHierarchy) |
| `schema` | `sl.schema` is the store's SQL table catalog; `sdmxlib.polars.schema(dsd)` is a Polars dtype map; `write_observations(schema=)` is a DuckDB schema name |
| `validate` | see 1.5 |
| `codelist` | property on components; `reg.codelist(urn)` method |
| `drop` | scheme item removal returns a copy; `LocalRegistry.drop(urn) -> bool` mutates the store |
| `get` | 10 signatures (2.4) |

Proposals: rename `KeyValue.codes()` / `ComponentValueSet.codes()` to `values()`, since the IM calls these `MemberValue` / `values`. Rename `Query.to_sql()` to `compile()`, which matches the `CompiledQuery` return and SQLAlchemy's `compile()`, and leave `to_sql` as the `SqlRelation` contract. Move `sl.schema` off the top level: it is only used in docs, and only `reg.sql()` users need it (`sdmxlib.query.schema`). Polars itself uses `collect()` → `DataFrame`, so the `list[A]` form is the outlier. It is also the core API, so leave it and document the split.

### 2.6 Sorting and selection terminals

`ItemList.sort_by(key, descending=)`, `Query.order_by(...)` and `Col.sort()` / `Col.sort_by()` (Polars Expr names). `ItemList.first_where(pred)` versus `Query.first()` versus `Annotations.first(type)`. `Annotations.by_type(type)` versus `filter`. These follow their models: Python lists, SQL and Polars. Leave them, apart from `first_where`, which is the same as `filter(p).first()` and has 3 test uses and none in `src` or the siblings.

### 2.7 Bool parameters callable by position (116)

Almost all come from attrs `__init__`s that are not `kw_only`, for example `Codelist(id, maintainer, version, description, legacy_is_final, annotations, valid_from, valid_to, codes, extensions, uri, links, is_external_reference, service_url, structure_url, is_partial_language, is_partial, *, name)`. That is 17 positional slots. pysdmx's msgspec Structs are `kw_only`. Proposal: `@frozen(kw_only=True)` on every artefact and item, perhaps keeping `id` positional. Outside the model the cases are `AncestorMap(include_self)`, `Select(distinct, aggregated)`, `WinFn(descending)` and `TimeBound(inclusive)`. Breakage: any positional constructor call. A test-suite grep for `Codelist("` with more than two positionals would size it; the siblings construct model objects with keywords in the samples read.

### 2.8 Return-type mix for collection accessors

Annotated returns across public callables: `dict` 88, `list` 53, `ItemList` 42, `tuple` 20, `Query` 20, `DataFrame` 9, `frozenset` 2. The tuples are justified (`partition` pairs, `add_all` results, `to_sql` pairs) except `SchemaInspector.columns` / `key_counts` / `partition_columns` / `shared_columns`, which sit next to `list` returns on the registries. No change proposed beyond 3.1, which removes `SchemaInspector` from `sl.*`.

---

## 3. Surface that should not be public

### 3.1 `sl.*` names with no sibling use and no user documentation beyond the `docs/api.md` entry (43)

`AggPred AmbiguousHierarchyError AncestorMap AnnotableArtefact AnyPred ArtefactRow CodeSelection ColumnKind CompiledQuery ComponentRole CrossSourceError DatePatternMap Deviation DuckLakeVersionError HCodeRow IdentifiableArtefact InclusionMode ItemExpr ItemMap ItemPredicate MemberValue MetadataTargetRegion ObsRow Page RawSqlError ReportedAttributeRow ReportedAttributeValue ResponseTooLargeError RewrittenVersion SdmxRef SessionHook SidecarNotUniqueError StatedDefault StructureDownload SubmissionNotHeldError SubmissionReport SubmissionResult SupportsGet TimeBound ValueSet VersionRewrite Win WinFn`

These split into three groups:

- **Spec classes and exceptions a user catches or receives.** Keep `CodeSelection`, `DatePatternMap`, `ItemMap`, `MemberValue`, `MetadataTargetRegion`, `InclusionMode`, `TimeBound` and the `*Error` classes. A user reaches them through returned objects, and `except sl.XError` needs the name.
- **Query-compiler machinery.** Demote `AnyPred` (its docstring says "Non-generic base for predicates, so the compiler can name one"), `AggPred`, `WinPred`, `WinFn`, `Win`, `Cols`, `CompiledQuery`, `ColumnKind`, `Descending`, `Untyped` (sdmxlib-rest 1), `RowKind` ("Never instantiated"), `QueryPlan`, `SchemaInspector` and `Page` / `Cursor` if pagination stays on `Query`. These are types a user meets in hover text but never names. Keep them importable from `sdmxlib.query`. About 14 names.
- **Duplicated paths.** `sl.versions` (a 15-line module re-exporting `model.rewrite`) together with `sl.RewrittenVersion` / `sl.VersionRewrite` makes two routes to the same three names. Keep `sl.versions.strip_leading_zeros`, delete the top-level duplicates, or the reverse.

Also demote: `artefact_urn` (1.7), `from_dict` / `to_dict` (1.11), `item` / `ItemExpr` / `ItemPredicate` (1.8), `DataStore` / `WriteSource` (1.9), `Session` / `SessionHook` / `ValueSet` (infrastructure; `session()` is reached through a registry and siblings 0), `SupportsGet` (the `RegistryReader` protocol covers it), `EditionEngine` (but statcatlib uses it 12 times: keep), `parse` (1.4) and `serialize` (1.4).

Estimated `sl.*` after the proposals: 262 → roughly 220.

### 3.2 Public members on model classes that are implementation detail

| Member | On | Use outside its module | Verdict |
|---|---|---|---|
| `msg_field` | 33 maintainables | tests 7, src 0 (dynamic access), siblings 0 | private: it names the `StructureMessage` slot, a format concern |
| `sdmx_class`, `sdmx_package` | 59 classes | src 46, statcatlib 1 | URN machinery; keep public (sdmx1 exposes `_urn_name`-style data privately), or move to a `SdmxUrn.make`-only path |
| `parse_rest_ref` | 34 | src 1, tests 5 | private (REST-client parsing) |
| `attribute_descriptor_{annotations,links,uri}`, `dimension_descriptor_*`, `measure_descriptor_*` | DataStructure | 9 flat fields | spec content, but flattened. A descriptor object would cut `DataStructure`'s 55 members by 6 |
| `key_dimensions`, `enumerated_dimensions`, `free_text_dimensions`, `all_codelists` | DataStructure | 3/1/0/1 src uses | `dimensions.filter(lambda d: d.is_enumerated)` covers the middle two; CLAUDE.md shows that form |
| `materialize()` on an eager `Codelist` | Codelist | returns self | keep: the `CodelistLike` protocol needs it |
| `Codelist.add` / `drop` | 12 classes | builder API on frozen classes | keep; fix the parameter names (2.4) |

`DataStructure` has 55 public members, `LocalRegistry` 54, `Codelist` 51 and `ObsQuery` 51.

### 3.3 The two-tier public surface

`sl.*` has 262 names, while `docs/api.md` documents about 450 through deep paths such as `sdmxlib.edition.seal` and `sdmxlib.inventory.*` (84 names). The siblings import deeper still: `sdmxlib.storage._manifest` (private), `sdmxlib.storage.schema`, `sdmxlib.model.in_memory_registry` and `sdmxlib.model.codelist`. Today every non-underscore module path is de facto API: 117 modules.

Proposal: declare the public module set explicitly. A plausible set is `sdmxlib`, `sdmxlib.edition`, `sdmxlib.inventory`, `sdmxlib.migration`, `sdmxlib.storage`, `sdmxlib.testing`, `sdmxlib.polars` and `sdmxlib.builders`, each with an `__all__`. Pin that set in `test_public_surface.py`, and have the siblings import model classes from `sdmxlib` instead of `sdmxlib.model.codelist`. statcatlib has roughly 90 deep model imports to rewrite, sdmxlib-rest about 20. File it as an issue on each tracker, since this repo treats the siblings as read-only. Move `BindingCount` out of `storage._manifest` into `sdmxlib.storage`'s `__all__`, because statcatlib needs it.

`sl.migration` and `sl.versions` are attributes of `sl`, while `edition`, `inventory` and `storage` need `import sdmxlib.edition`. Pick one rule. Not re-exporting subpackages is the smaller surface.

---

## 4. Top-level modules

| Module | Lines | Holds | src importers | Sibling use | Verdict |
|---|---|---|---|---|---|
| `polars.py` | 520 | `label`, `schema`, `structure_frame`, `validation_report` | 4 | 0 | **Keep** at top level. CLAUDE.md names it the user-facing Polars bridge. Fix the `schema` clash with `sl.schema` (2.5) |
| `testing.py` | 612 | `synthetic_edition`, `Shape`, `Dim`, `profile_edition` | 0 | statcatlib 11, sdmxlib-rest 4 | **Keep**: consumer test support, as with `polars.testing` and `numpy.testing` |
| `versions.py` | 15 | re-export of `model.rewrite` | 1 | 0 | **Remove**. Export `strip_leading_zeros` from `sl` or keep `sl.versions` only (3.1) |
| `data_store.py` | 83 | `DataStore` protocol, `WriteSource` | 4 | 0 | **Remove** with the protocol (1.9), or move it to `local/data_store.py`. Two `data_store.py` files at two levels is confusing |
| `session.py` | 505 | `SessionFactory` mixin, `Session`, `ValueSet`, handle bookkeeping | 10 (local, storage, query, model/rollup) | 0 | **Move** to `sdmxlib/_session.py`, or under `local/`. It is DuckDB infrastructure the root `EGM.md` already lists among "infrastructure the subpackages share" |
| `sql.py` | 95 | `SqlRelation`, `HasSource` protocols | 9 | statcatlib implements `SqlRelation` (3 lines), sdmxlib-rest 1 | **Move** to `query/` (the protocol is the `is_in` splice contract) and keep `sl.SqlRelation` |
| `rest.py` | 332 | `ComponentFilter`, `parse_components`, `widen_key` (REST key → SQL `WHERE`) | 3 (builders, query/_pushdown, query/observations) | sdmxlib-rest 35 | **Rename or move.** `sdmxlib.rest` reads as the REST client, which lives in `api/`. The module is the server-side key parser, so `query/rest_key.py` fits. Drop the three names from `sl.*` (sdmxlib-rest is the only consumer), or keep them and write the move in upgrading.md |

Breakage: sdmxlib-rest 35 lines for the `rest.py` names if they leave `sl.*`; 0 lines for `sql.py` if `sl.SqlRelation` stays; 0 for the rest.

---

## 5. sdmx1 and pysdmx comparison (from knowledge, not re-checked)

- Reading: both have one reader, `read_sdmx`. sdmxlib has `read`, `parse`, `RestRegistry.load` and `read_all_structures`. Supports 1.4.
- Writing: sdmx1 has `to_xml`, `to_csv` and `to_pandas`; pysdmx has `write_sdmx`. Supports dropping `serialize`.
- Agency: sdmx1 has `maintainer: Agency`; pysdmx has `agency: str`. Supports `maintainer` (object) plus `agency` (id) and dropping `agency_id`.
- Component enumeration: sdmx1 has `local_representation.enumerated`; pysdmx has `Component.enumeration` (or `codes`) directly. Both offer one accessor, against sdmxlib's nine.
- Construction: pysdmx uses `msgspec.Struct(kw_only=True)`, and sdmx1's dataclass-like classes are built with keywords in practice. Supports `kw_only` (2.7).

---

## 6. Prioritised change list

| # | Change | Sibling sites | upgrading.md |
|---|---|---|---|
| 1 | `.agency_id` → `.agency` | statcatlib 1, sdmxlib-rest 10 | new section |
| 2 | Drop `resolved_codelist`, `resolved_enumeration`, `enumeration_urn` | 0 | new section |
| 3 | Drop `sl.parse`, `sl.serialize`, `RestRegistry.load` | 0 | extend "Formats" |
| 4 | `frame` / `collect(labels=, label_suffix=)` → `(lang=, suffix=)` | statcatlib ≤3 | new section |
| 5 | Drop `reg.codelist`, `reg.artefacts`, `reg.code_map`, `reg.dsd_code_map`, `reg.metadata_report`; `get_all` on InMemory only | statcatlib ~6, sdmxlib-rest ~10 | extend "One `get`" |
| 6 | Local lookups refuse `str` (positional-only `SdmxUrn \| Ref`) | statcatlib: check `code_map(` calls | extend "A `str` is not identity" |
| 7 | `flow` with the full union on `allowed_codes`, `applicable_hierarchies`, `unique_hierarchy` | 0 | small note |
| 8 | Drop `sl.item` / `ItemExpr` / `ItemPredicate` | 0 | extend "The four DSLs are gone" |
| 9 | Fold `check_serialisable` into `validate`; `ObsQuery.validate` → `check` | 0 | new section |
| 10 | Demote about 25 machinery names from `sl.*` (3.1) | sdmxlib-rest 2 (`Untyped`, `Pred` stays) | list under "Names that left the public API" |
| 11 | `EditionRegistry.edition` as the only spelling | statcatlib 7, sdmxlib-rest 9 | new section |
| 12 | Drop or realign `DataStore`; move `session.py`, `sql.py`, `rest.py`; delete `versions.py` | sdmxlib-rest 35 if `rest.py` names leave `sl.*` | new section |
| 13 | `kw_only=True` on model classes | unknown; size by grep | new section |
| 14 | Positional-only item-id parameters (2.4) | 0 | none (breaks only keyword callers) |
| 15 | Declare the public module set; siblings import from `sdmxlib` | statcatlib ~90, sdmxlib-rest ~20 (issues on their trackers) | new section |

Items 1, 3, 4, 5, 8 and 11 are breaking renames that the "no shims" rule makes a single find-and-replace each. Each one needs a `!` commit, and `release-3-pr` will require the upgrading.md change.

---

## 7. Metrics a milestone could track (today's values)

| Metric | How to measure | Today |
|---|---|---|
| Names in `sl.__all__` | `len(sdmxlib.__all__)` | 262 |
| Documented public names (all `__all__`s in docs/api.md modules) | sum over `sdmxlib`, `edition`, `inventory`, `migration`, `storage`, `builders`, `testing` | ~452 |
| Public-path modules | `walk_packages`, no `_` segment | 117 |
| Public members on `sl.*` classes | `signatures.json` | 2,466 (745 methods) |
| Members on `LocalRegistry` | same | 54 (44 methods) |
| Registry members common to all six registries / union | same | 3 / 63 |
| Signatures of `get` across registries | same | 4 |
| Shared method names with more than one signature | same | 41 of 122 |
| Distinct names for loading artefacts or data into the caller | get, get_all, artefacts, codelist, dsd, query, obs, browse, binding_for, metadata_report, metadata_for_target, reported_attributes, to_registry, load, read, parse, read_all_structures, scan_csv, scan_json, download, download_structures, download_all_structures | 22 names, 7 leading verbs (get, read, parse, load, scan, download, browse) |
| Ways to reach a component's enumeration | 1.1 | 9 |
| Ways to build a `Ref` / an `SdmxUrn` | 1.7 | 5 / 6 |
| Filter languages over collections | 1.8 | 3 |
| Spellings of the agency id | 2.2 | 3 (`maintainer`, `agency_id`, `agency`) |
| Multilingual parameters not named `lang` | 2.3 | 1 (`labels=` on `frame` / `Select.collect`) |
| Registry lookups accepting a bare `str` | 2.1.3 | 5 (+ `ArtefactList.get`) |
| Bool parameters callable by position | regex over signatures | 116 |
| Distinct names for the `drop()` item-id parameter | 2.4 | 9 |
| `Any` in an `sl.*` signature | `from_dict` | 1 |
| Protocols that their implementations do not satisfy | `DataStore` | 1 |
| Sibling imports from private modules | `git grep "sdmxlib\.[a-z.]*\._"` in the siblings | 1 (`storage._manifest`) |
