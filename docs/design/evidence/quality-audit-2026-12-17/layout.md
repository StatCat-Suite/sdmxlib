# sdmxlib source layout and modularity audit

Date: 2026-12-17. Tree: `main` at 40ded75e (v0.98.0). Scope: `src/sdmxlib`,
214 modules, 101,694 lines. This audit is read-only. The scripts are in
`audit/scratch/`:

| Script | What it does |
| --- | --- |
| `imports.py`, `imports2.py` | Build the intra-package import graph from the AST. Each edge is tagged `module`, `function` or `typecheck`. `imports2.py` drops the edge to a package `__init__` when a `from pkg import submodule` names only submodules. |
| `analyse.py` | Builds the subpackage matrix, finds strongly connected components (SCCs) at module and subpackage level, and checks the layering rules. |
| `outline.py`, `regions.py` | Outline a module's top-level definitions, and count references between line-range regions of one module (a cohesion probe). |
| `clones.py`, `clones2.py` | Clone detector: normalised-AST 6-token shingles, Jaccard similarity, union-find clusters. Covers functions of 15 lines or more. `clones2.py` excludes a nested function paired with its own parent. |
| `private_names.py` | Counts `_name` symbols imported across subpackage boundaries. |

Raw outputs are `graph2.json`, `c0.8.txt`, `c0.7.txt`, `c0.6.txt`, `vulture.txt`
and `radon.txt` in the same folder.

---

## 1. Dependency direction

### 1.1 Subpackage graph (module-level imports / all imports)

```
formats   -> model 339
migration -> formats 4, model 101
storage   -> model 108(+1 fn), query 6, _duckdb, _singleflight, _time, session
query     -> model 34, formats 4, storage 0(+4 deferred), rest, sql, session, polars(fn), _time, _read_errors, _duckdb
local     -> model 37, storage 15, query 11, formats 3, builders 0(+1 fn), data_store, session, _duckdb, _read_errors
builders  -> local 2, model 13, rest, _duckdb
api       -> model 33, formats 10(+1 fn), query 9, local 3(+1 fn), migration 1, _singleflight, _read_errors
edition   -> model 37, storage 22, local 7, api 4, builders 2, query 1, data_store, _duckdb
inventory -> storage 5
model     -> _time 17, _facets 1, session 1, sql 1   (rollup.py and validation.py)
_facets   -> model.representation
```

### 1.2 Stated rules: verified

- **`model` imports nothing from `formats/`, `storage/`, `local/` or `api/`.**
  This holds. No edge of any kind runs from `model` to a subpackage.
- **`query/` imports nothing from `local/`.** This holds.
- **`formats/` imports only `model`.** This holds, with 339 edges.
- **`model`'s third-party imports.** `model` imports `msgspec` (in
  `istring.py`, for `LocalisedString`, a documented exception) and
  `duckdb`/`session`/`sql` through `rollup.py` (`AncestorMap`, the documented
  exception). Through `validation.py -> sdmxlib._facets` it also depends on
  lxml, so `model` is not free of XML machinery in practice. The dependency is
  for XSD datatype checks, not serialisation.

### 1.3 The `Any` boundary: partly violated

The `count_any` survey finds 34 occurrences:

| Location | Count |
| --- | --- |
| `model` | 14 |
| `formats` | 9 |
| `storage` | 9 |
| `api` | 1 |
| top level | 1 |

CLAUDE.md says "`Any` must not leak into `sdmxlib.model`". The `model` sites:

- `model/convert.py`: 5 (`from_dict(cls, data: dict[str, Any])`, a public
  signature, and `_representation_to_dict`).
- `model/collections.py`: 4 (`dict[Any, T]` return of `to_dict`, and
  `key: Callable[[T], Any]`).
- `expr.py`, `message.py`, `ref.py` (the sanctioned `__getattr__`),
  `validation.py` (`_DISPATCH: tuple[tuple[type, Any], ...]`) and
  `_refshape.py`: 1 each.

**Proposal.** `model/convert.py` (`to_dict`/`from_dict`, 351 lines) is a
dict/JSON serialisation concern, the same kind of work as `formats/`. Move it
to `formats/_dict.py` (or `formats/dict_form.py`) and keep the `sl.to_dict` /
`sl.from_dict` re-exports. `collections.to_dict` can return `dict[K, T]` with a
`str | Callable[[T], K]` overload instead of `Any`.

- Gain: model's `Any` count falls from 14 to about 5, and the stated rule
  becomes nearly true.
- Risk: low. The public names do not change. Statcatlib and sdmxlib-rest do
  not import `model.convert`; I grepped both checkouts read-only.

### 1.4 Cycles

**Module-level graph (the import-time truth).** No module-level cycles remain
once the package-`__init__` edges are excluded. One subpackage-level SCC
remains: `model <-> sdmxlib._facets`. `model/validation.py:31` imports
`_facets.FacetChecker`, and `_facets.py:25` imports `model.representation.Facet`.
This is not a module cycle, but it makes `_facets` a model concern stored
outside `model/`.

**All-imports graph (counting deferred and `TYPE_CHECKING` imports).** This
graph shows the cycles that the function-level imports exist to avoid:

| SCC | Members | Mechanism |
| --- | --- | --- |
| storage <-> query | `storage.lazy`, `query.query`, `query.accessors`, `query._pushdown`, `query._closure` | `storage/lazy.py:38-41` imports `query` at module level; `storage/_references.py:43` imports `query._edges.EDGES`; `query/accessors.py:469,477` and `query/schema.py:29` import `storage` lazily |
| local <-> builders | `local.registry`, `local.data_store`, `local._scan`, `builders.contentconstraint` | `builders/*` import `local.registry` for `EditionRegistry`/`LocalRegistry` types; `local/registry.py:1754` imports `builders` lazily |
| model internal (8 modules) | `urn`, `_items`, `base`, `ref`, `organisation`, `collections`, `_binding`, `_refshape` | `urn.py:245` (lazy), `base.py:13` (`TYPE_CHECKING`). Inherent; leave it. |
| model internal (2) | `datastructure`, `metadatastructure` | `TYPE_CHECKING` only. Leave it. |

### 1.5 Function-level imports (`noqa: PLC0415`)

There are 16 sites: 13 sdmxlib-internal and 3 third-party (`attrs`, `duckdb`,
`polars`). Four `TYPE_CHECKING` blocks also import sdmxlib modules.

| Site | Reason given | Finding |
| --- | --- | --- |
| `api/registry.py:729` `LocalRegistry` | "(cycle)" | **Redundant.** The same name is imported at module level at `api/registry.py:40`. Delete the line. |
| `local/registry.py:1680` `DuckDBDataStore` | "(cycle)" | `local/data_store.py` imports `local.registry` only under `TYPE_CHECKING` (line 47), so a module-level import in `registry.py` should not cycle. **Likely removable; verify.** |
| `local/registry.py:1754` `build_component_availability` | "(cycle)" | Real: `builders` imports `local.registry`. See F1.3. |
| `query/accessors.py:469,477` `storage._kinds` | "storage imports accessors" | Real only because `storage/__init__.py:25` eagerly imports `lazy`, and `lazy` imports `query.accessors`. `storage/_kinds.py` itself imports only `model`. |
| `query/query.py:319`, `query/_pushdown.py:525,545` `query.accessors` | "accessors is below us" | `accessors` imports only `query._expr` inside `query`. The deferral is again forced by the `storage` chain. **Verify after F1.2.** |
| `query/schema.py:29` `storage.schema` | cost (cached) | It could be a top-level import. Only the schema build needs deferring. |
| `storage/lazy.py:312` `model._items.item_ref` | "model imports storage nowhere" | `model` never imports `storage`, so this is not a cycle. **Likely unnecessary.** |
| `model/urn.py:245` `model._items.owner_urn` | real cycle | Keep. |
| `api/registry.py:1361` `sdmx_csv.reader` | defer CSV import | It imports **private** `_peek_structure` across packages. See 1.6. |
| `query/query.py:151` `sdmxlib.polars` | "imported where used" | `polars.py` imports only `model`. Movable to the top of the module. |

Also: `storage/lazy.py:1337` holds a stale comment, "Late import needed by
LazyHierarchy.broader (placed at module bottom…)", with no import after it.

#### F1.1: Move `_facets.py` (and `_facet_types.xsd`) into `model/`

**Proposal.** Create `model/_facets.py` and keep `sdmxlib._facets` out of the
public surface (it was never in `__all__`). The only consumer is
`model/validation.py`; `tests/unit/test_facets.py` and `model/EGM.md` need the
new path. `resources.files("sdmxlib")` becomes `files("sdmxlib.model")`.

- Gain: removes the only module-level subpackage SCC, and records lxml as a
  `model` dependency where a reader can see it.
- Risk: low. Writing lxml into `model/` makes visible a dependency that
  already exists. If the maintainer prefers `model/` to stay free of lxml,
  invert the edge instead: give `validation` a `FacetChecker` protocol and
  inject the checker.

#### F1.2: Declare the direction `query -> storage`, and fix the three edges that point the other way

1. Move `query/_edges.py` (855 lines) to `storage/_edges.py`. Its docstring
   says "One `Edge` per storage foreign key": it describes the storage schema.
   `query` re-exports it, so `sl.q` users see no change.
2. Stop `storage/__init__.py:25` eagerly importing `lazy` and `readers`. Keep
   `schema`, `writers` and the helpers; callers import the facades by module
   path.
3. Move `storage/lazy.py` (1,340 lines; `LazyCodelist`, `LazyHierarchy`, which
   build `Query` objects) into `local/` (`local/lazy.py`), the layer above both
   `storage` and `query`. `readers.get_artefact`'s two lazy branches
   (`readers.py:2832-2834`) then take a facade factory passed in by
   `local.registry`, or move into the registry. That registry is the only
   production caller of `make_lazy_codelist`.

- Gain: the storage <-> query SCC disappears. About 6 of the 13 internal
  function-level imports become ordinary imports (`accessors` x2, `query.py`,
  `_pushdown` x2, `query/schema.py`), and the layer order becomes linear:
  `model < formats < storage < query < local < api/edition`.
- Risk: medium. `sdmxlib.storage.lazy` appears in 32 test files and
  `query._edges` in 10. sdmxlib-rest names `LazyCodelist` only through
  `sl.*`/`local`, which is already re-exported (`local/__init__.py:6`). Keep
  `sdmxlib.storage.lazy` as a one-line re-export for one release, or break it
  cleanly per the "no back-compat cruft" preference and record it in
  `docs/upgrading.md`.

#### F1.3: Break the `local <-> builders` cycle with a protocol

`builders/contentconstraint.py:36` and `builders/metadata_annotation.py:68`
import `EditionRegistry`/`LocalRegistry` from `local.registry`, and
`local/registry.py:1754` calls `build_component_availability`.

**Proposal.** Type the builders' registry parameter with a narrow protocol in
`builders/` or `model/registry.py` (what they call: `binding_for`, `dsd`,
`get`, `sql`/`session`). Alternatively, move `availability()`'s live branch
into `builders` and let `local` only read stored availability.

- Gain: removes one SCC and one function-level import, and `builders` becomes
  a leaf above `local`.
- Risk: low to medium. The builders' public signatures change type, not
  behaviour.

### 1.6 Private names crossing subpackages

17 imports cross a subpackage boundary to take a `_name`. CLAUDE.md's rule 4
says such a name should be "a plain name in a private module":

| Name | Imports | Importing package |
| --- | --- | --- |
| `model.validation._collect_refs` | 4 | formats, api, migration |
| `model.binding._validate_binding` | 3 | |
| `model.validation._PRIMARY_MEASURE_ID_21` | 2 | |
| `builders.contentconstraint._distinct_values` | 2 | edition |
| `model.validation._first_xml_incompatible` | 1 | |
| `model.istring._normalized` | 1 | |
| `model._items._maintainable_classes` | 1 | |
| `formats.sdmx_csv.reader._peek_structure` | 1 | api |
| `formats.sdmx_csv.reader._resolve_structure` | 1 | local |
| `polars._TEXT_TYPE_MAP` | 1 | query |

**Proposal.** Rename each to a plain name, in a private module where it is
package-internal. Most of the `validation` ones disappear with F2.1.

- Gain: makes the cross-package API explicit.
- Risk: none.

---

## 2. Oversized modules (over 1,500 lines: 17)

| Module | Lines | Verdict |
| --- | ---: | --- |
| `formats/sdmx_ml/_allowed_children.py` | 4,191 | **Generated** by `tools/generate_allowed_children.py`; `test_closed_world.py` runs the generator check. Leave it. Exclude it from the size metric. |
| `model/validation.py` | 4,162 | **Low cohesion: split it** (F2.1). |
| `local/registry.py` | 3,254 | One class, `EditionRegistry`, has 79 methods across 1,960 lines. Split it into mixins or helpers (F2.2). |
| `query/_expr.py` | 3,151 | Cohesive. One mutually recursive expression algebra: the columns region references predicates 75 times, and predicates reference columns 10 times. A split would only create module cycles. Leave it. |
| `storage/writers.py` | 3,134 | Cohesive by kind (one `put_*` per artefact type), but it carries per-type duplication (F3.2). Split by artefact family only together with F3.2. |
| `storage/readers.py` | 3,077 | Same as writers. |
| `formats/sdmx_ml/_common.py` | 2,723 | **Two concerns: split it** (F2.3). |
| `query/query.py` | 2,605 | `Query` (1,466 lines, 76 methods) is a cohesive fluent builder. `Select`/`Grouped`/`Page`/`Resolver` (lines 1,973-2,605) can move out (F2.4). |
| `formats/sdmx_json/_structure_dto.py` | 2,366 | Declarative msgspec DTOs, close to tabular. Leave it. |
| `query/accessors.py` | 2,297 | 153 declarative accessor classes, the path-language schema. Leave it. |
| `storage/schema.py` | 1,997 | `_DDL` is one 1,249-line string. Optional: move it to `storage/schema.sql` package data, which gains SQL tooling and editor support. Low priority. |
| `query/_compile.py` | 1,904 | Cohesive compiler (`_Scope` is 815 lines). Leave it. `compile_projection` is a complexity hotspot (§5). |
| `formats/sdmx_json/_structure_ingest.py` | 1,728 | Cohesive, but has heavy clone families (F3.1). Shrinks with F3.1. |
| `api/registry.py` | 1,692 | `RestRegistry` is 1,332 lines. Acceptable. |
| `formats/gaps.py` | 1,676 | Mostly the `_ENTRIES` table (about 850 lines). Leave it. |
| `formats/sdmx_ml21/reader.py` | 1,670 | Cohesive. |
| `formats/sdmx_ml/_v3_writer.py` | 1,641 | One `V3Writer` class. Cohesive. |

Another 8 modules fall between 1,000 and 1,500 lines.

### F2.1: Split `model/validation.py` (4,162 lines) into four modules

Region-coupling probe (`regions.py`, counted in symbol references):

| Region | Lines | Content | Calls into other regions |
| --- | --- | --- | --- |
| A | 1-1,597 | IM artefact rules, `validate`, advisories | to C 4, D 1, E 4 |
| B | 1,598-1,820 | metadata-set and partial-scheme advisories | none |
| C | 1,821-2,014 | constraint-value checks | none |
| D | 2,015-2,389 | `validate_references`, `reference_issues`, ref collection | to A 4 |
| E | 2,390-4,162 | **per-wire-version serialisability**: `check_serialisable`, `check_writable`, `check_metadata_serialisable`, every `_check_*_in_21` / `_in_31` | to A 6, D 4 |

E is about 1,770 lines of wire-format knowledge: what SDMX-ML 2.1, 3.0 and 3.1
and SDMX-JSON refuse. Its consumers are `formats/sdmx_json/writer.py`,
`formats/sdmx_ml/_common.py`, `_v3_writer.py`, `api/registry.py` and
`migration/_plan.py`; all of them may import `formats`. `formats/gaps.py`
already holds the twin table (what each format writes with loss), and
`migration` reads both.

**Proposal.**

- `formats/serialisable.py` gets region E. `formats/gaps.py` then holds
  losses and `serialisable.py` holds refusals: one home for per-target
  knowledge. `_check_duplicate_maintainables` and `_no_sentinels`, which A
  also uses, stay in `model`.
- `model/_references.py` gets region D, about 375 lines.
- `model/_advisories.py` gets regions B and C, about 420 lines.
- `model/validation.py` keeps region A, about 1,600 lines.

Gains:

- No module in `model` exceeds 1,600 lines.
- Three of the private cross-package imports (§1.6) disappear.
- `model` holds IM rules only, and the "format awareness" in
  `model/validation.py` that CLAUDE.md's architecture rule forbids moves out.

Risks:

- Medium. `tests/support/im_rules.py` maps rule names to `_check_*` functions
  by string; check how it locates them before moving anything.
- `sl.check_serialisable` and other public names need re-exports. Statcatlib
  and sdmxlib-rest do not import `model.validation`.

Also in this module:

- `_UNWRITABLE` (line 2,424) is an empty table (`{"2.1": {}}`) made of
  history comments.
- `_check_writer_coverage` (line 2,445), called at line 3,622, therefore does
  nothing.
- `tests/unit/test_field_coverage.py:57` imports `_UNWRITABLE`.

Delete both, or keep the hook with a one-line current-behaviour docstring per
the "living text" rule.

### F2.2: Split `local/registry.py`

The section markers inside `EditionRegistry` give the split. Coupling between
them runs through `self`:

| Extract | Lines | New module |
| --- | --- | --- |
| `_FIFOCache`, `_CallScopedMemo`, `_MemoResolver` | 351-582 (230) | `local/_caches.py` |
| "Ref resolution" (`_pending_urns` … `_load_parent_scheme`, 12 methods) | 2,062-2,412 (350) | `local/_resolution.py`, as a mixin or as functions taking the registry |
| "The data plane" (`edition`, `binding_for`, `availability`, `locate`, `obs`, `browse`, `validate_binding` …) | 1,471-1,901 (430) | `local/_data_plane.py` mixin |

The module falls to about 2,240 lines. Also remove the empty section headers
`# ── Add`, `# ── Mutations` and `# ── Bulk` (lines 1,032, 2,453, 2,523): they
describe nothing.

- Gain: navigation, and the resolution logic becomes testable in isolation.
- Risk: low to medium. Mixins add MRO surface, and every public method stays
  on the class.

### F2.3: Split `formats/sdmx_ml/_common.py` (2,723 lines)

The module holds two classes: `ReaderHelpers` (lines 428-1,860, 66 methods)
and `WriterHelpers` (lines 1,961-2,675, 36 methods). The writer region uses
nothing from the reader. The reader uses 16 references to the
`flag`/`optional_flag`/`required_flag` helpers, which are defined in the writer
region.

**Proposal.**

- `_common.py` keeps the shared constants and the flag helpers, about 500
  lines.
- `_read_helpers.py` gets `ReaderHelpers`, about 1,440 lines.
- `_write_helpers.py` gets `WriterHelpers`, about 720 lines.

- Gain: each file has one direction.
- Risk: low. The module is private, and its imports stay inside `formats/`.

### F2.4: Move `Select`, `Grouped`, `Page` and `Resolver` out of `query/query.py`

Move lines 1,973-2,605 (about 630 lines) to `query/_select.py`. `Query.select`
and `group_by` construct `Select`/`Grouped`, which imports `Query` only for
typing.

- Gain: `query.py` drops to about 1,970 lines.
- Risk: low.

---

## 3. Duplication

Detector results over 1,157 functions of 15 lines or more:

| Threshold | Pairs | Clusters | Lines duplicated beyond each cluster's largest member |
| --- | ---: | ---: | ---: |
| Jaccard ≥ 0.8 | 51 | 19 | about 726 |
| Jaccard ≥ 0.7 | 83 | 22 | about 1,086 |

Most duplication is **within** a file, as one function per artefact type that
repeats the same spine. Cross-file duplication is small. The 3.0/3.1 SDMX-ML
split is already deduplicated: `sdmx_ml30/` and `sdmx_ml31/` are 41-59-line
bindings onto `sdmx_ml/`.

### Top clusters (file:line)

| # | Cluster | Jaccard | About how many lines |
| --- | --- | --- | --- |
| 1 | `storage/writers.py:2174 put_agency_scheme`, `:2215 put_data_provider_scheme`, `:2254 put_metadata_provider_scheme`, `:2297 put_data_consumer_scheme`, `:2336 put_organisation_unit_scheme` | 1.00 | 151 |
| 2 | `formats/sdmx_json/_structure_ingest.py` `from_dataflow:827`, `from_categorisation:1034`, `from_provision_agreement:1053`, `from_metadataflow:1438`, `from_metadata_provision_agreement:1457`, `from_representation_map:1539`, `from_*_scheme_map:1559/1580/1601/1622` (10 functions) | ≥ 0.7 | 160 |
| 3 | `formats/sdmx_json/data_v1.py:68` and `data_v2.py:87`, both `write_sdmx_json_data` (118 and 123 lines) | 0.80 | 118 |
| 4 | `_structure_ingest.py` `from_concept_scheme:462`, `from_category_scheme:506`, `from_reporting_taxonomy:542`, `from_agency_scheme:898`, `from_data_provider_scheme:919`, `from_metadata_provider_scheme:938`, `from_data_consumer_scheme:982` | 0.92 | 102 |
| 5 | `storage/readers.py:1864 _read_agency_scheme`, `:1906 _read_data_provider_scheme`, `:1946 _read_metadata_provider_scheme`, and `:1993/:2029` data-consumer / organisation-unit | 1.00 / 0.86 | 112 |
| 6 | `storage/writers.py:2519/2537/2555/2573/2591` `put_*_scheme_map` and `put_structure_map` | 1.00 | 64 |
| 7 | `formats/sdmx_ml21/reader.py:262 _read_dimension`, `:286 _read_measure_dimension`, `:413 _read_measure` | 0.78 | 43 |
| 8 | `_structure_ingest.py:285/307/329` `from_codelist`, `from_geographic_codelist`, `from_geo_grid_codelist` | 0.93 | 40 |
| 9 | `model/codelist.py:612`, `storage/lazy.py:479` and `storage/lazy.py:1137`, all `descendants_map` (the same DFS with a memo, three times) | 1.00 | 32 |
| 10 | `formats/sdmx_ml/_v3_writer.py:816/848/878` `_write_{agency,data_provider,metadata_provider}_scheme` | 0.90 | 32 |
| 11 | `_v3_writer.py:770` and `sdmx_ml21/writer.py:153` `_write_contact`; `_v3_reader.py:196` and `sdmx_ml21/reader.py:136` `_read_contact` | 0.81 / 0.70 | 44 |
| 12 | `formats/sdmx_ml/_v3_reader.py:822 _read_item_scheme_maps` and `:857 _read_structure_maps` | 0.80 | 32 |

Two pairs are justified and not findings:

- `storage/readers.py:427 _spine_kwargs` and `:454 _spine_kwargs_21`: the
  comment records a pyrefly reason.
- `query/observations.py:271 text` and `:288 num`: both are 16 lines.

#### F3.1: One maintainable-spine helper per reader, as storage already has

`storage/readers._spine_kwargs` exists because "nineteen readers each wrote
these seven kwargs by hand, and seven of them forgot the same two" (#320). The
same pattern is still open-coded in the JSON reader: `valid_to=` appears 37
times and `is_partial_language=` 29 times in `_structure_ingest.py`.

**Proposal.** Add `_structure_ingest.spine_kwargs(dto, maintainer) ->
MaintainableKwargs` (a closed TypedDict) and use it in every `from_*`. Collapse
clusters 2, 4 and 8 into generic builders keyed by target class: for example
`_from_item_scheme_map(cls, dto, maintainer)` and
`_from_org_scheme(cls, items_attr, item_fn, dto, maintainer)`.

- Gain: about 300 lines, and the #320 bug class closed in the JSON reader.
- Risk: low. The round-trip and property tests cover it.

#### F3.2: Table-driven organisation-scheme and scheme-map writers and readers in `storage`

Clusters 1, 5 and 6 differ only in the class name, the items attribute, the
table name and the column names (I diffed `put_agency_scheme` against
`put_data_provider_scheme`).

**Proposal.** Write one `_put_org_scheme(conn, scheme, spec)` and one
`_read_org_scheme(conn, urn, spec)`, with a `_OrgSchemeSpec(cls,
items_attr, item_cls, table, id_col, urn_col)` table. The `_WRITER_DISPATCH` /
`_READER_DISPATCH` entries point at partials.

- Gain: about 330 lines.
- Risk: low. The storage round-trip tests and the store fixtures cover it.
  Measure the per-row cost if `put_*` is hot.

#### F3.3: One streaming core for the SDMX-JSON data writers

`data_v1.write_sdmx_json_data` and `data_v2.write_sdmx_json_data` share their
streaming body. They differ in four places:

- the envelope key (`header` / `meta`, and `schema`, `test`,
  `contentLanguages`);
- the dataset opener (`"dataSets":[` against `"data":{"dataSets":[`);
- `"structure":0`;
- the tail (`"structure":` against `"structures":[ … ]}`).

Their docstrings have already drifted: the v1 docstring describes the
id-stands-in fallback, and the v2 docstring does not.

**Proposal.** Move the shared body to `_data_common.stream_observations(...,
envelope: _Envelope)`. `_Envelope` carries `head()` and `tail(structure)` per
version.

- Gain: about 110 lines, and one place for a streaming fix.
- Risk: low. The golden files (`RENDER_VERSION`) pin the bytes.

#### F3.4: One `descendants_map` implementation

Put one function in `model/_tree.py` (`descendants(narrower: Mapping[str,
Sequence[str]]) -> dict[str, tuple[str, ...]]`) and use it from
`model/codelist.py:612` and both `storage/lazy.py` copies.

- Gain: small. The function is about 16 lines, but it appears three times.
- Risk: none.

#### Storage readers against writers; `_expr` against `_compile`

These were checked and are not duplication. Readers and writers mirror each
other by design (one `put_*`/`_read_*` per type, dispatched from one table).
`query/_expr.py` builds the AST and `_compile.py` lowers it; no clone pair
crosses them.

---

## 4. Dead code

I ran `uvx vulture` at 60% confidence over `src cli tests bench tools fuzz`,
then grep-checked each candidate across `src`, `cli`, `tests`, `bench`,
`tools`, `fuzz`, `docs`, `examples`, `README.md` and the two sibling
checkouts. Each candidate below has no caller:

| Candidate | Evidence |
| --- | --- |
| **`formats/_index.py`** (module, 45 lines, `lookup`) | Nothing imports it. `model/_resolvers.py` and `model/in_memory_registry.py` call `model._items.resolve_item` directly. `formats/EGM.md:74` still documents it. Delete the module and the EGM line. |
| `api/registry.py:649 RestRegistry._fetch_all_with` | Only its definition matches. |
| `api/client.py:353 SdmxClient._api` | Assigned and never read. |
| `edition/_write.py:112 sha256_of` | Only its definition and `edition/EGM.md:23` mention it. |
| `formats/sdmx_json/_data_common.py:395 tracks_freq` | Never called; the comment at line 407 says the inline code is "equivalent to `tracks_freq()`". |
| `model/validation.py:328 _check_id` | Never called. `tests/support/im_rules.py:943` lists it by name, so the rule inventory still claims it. |
| `query/accessors.py:1119 _ManyReportedAttribute` | Its docstring says "not exposed on `_MetadataSet`". |
| `storage/readers.py:272 _read_annotations_for_owners` | Only its definition and two docstring mentions (lines 229, 265). |
| `model/validation.py:2424 _UNWRITABLE` and `_check_writer_coverage` | The table is empty, so the check does nothing (§2, F2.1). |
| `formats/sdmx_ml{21,30,31}/namespaces.py` `NS`, `STRUCTURE_ROOT_NS` | 6 constants, never read. The namespace URIs are also restated in the generated `_allowed_children.NAMESPACES`. |
| `api/registry.py:729` function-level `LocalRegistry` import | Redundant with line 40. |

That is 9 dead symbols, 1 dead module and 6 dead constants, plus one
redundant import.

These vulture hits were rejected as false positives: `Provider.__class_getitem__`
(it serves `Provider["X"]`), `formats/render.py` (public API for sdmxlib-rest
cache keys), the enum members and TypedDict fields, and public registry
methods that are reached only through `sl.*`.

- Gain: about 250 lines, and docs that no longer describe missing code.
- Risk: none. For `_check_id`, update `tests/support/im_rules.py` in the same
  change.

---

## 5. Complexity hotspots

`uvx radon cc -n D` finds 7 functions at grade D and none at E or F. 168
functions are at grade C (complexity 11-20). `ruff --select
C901,PLR0912,PLR0915` reports 0. Ruff's mccabe does not count boolean operators
and comprehension branches, so the two tools disagree. If complexity is to be
tracked, radon is the stricter measure.

| Complexity | Function |
| ---: | --- |
| 30 | `query/_compile.py:1654 compile_projection` |
| 30 | `migration/_plan.py:123 Plan.apply` |
| 25 | `edition/_build.py:189 fill_structures` |
| 23 | `formats/sdmx_ml/_losses.py:295 account` |
| 22 | `query/_pushdown.py:894 plan_program` |
| 21 | `storage/writers.py:1240 put_data_structure` |
| 21 | `inventory/_rules.py:753 next_root` |

**Proposals.**

- `Plan.apply`: the EGM already states the fixed order (omit, add, set
  fields, transforms, `sl.rewrite`, `check_serialisable`). Make each step a
  named function, so `apply` reads as the ordered list.
- `compile_projection`: extract the per-projection-kind branches.
- `fill_structures`: extract the selection check from the write.

- Gain: readability. The step order becomes visible in code.
- Risk: low.

Radon's maintainability index puts 10 modules at C, all of them the large
modules in §2.

---

## 6. Top-level modules

| Module | Lines | Imported by | Verdict |
| --- | ---: | --- | --- |
| `session.py` | 505 | model (rollup), storage, query, local, `__init__` | **Keep.** Foundation shared by every DuckDB layer. |
| `_duckdb.py` | 64 | storage, query, local, builders, edition, testing | **Keep.** Foundation. |
| `_time.py` | 112 | model (17), query, storage | **Keep.** Foundation; `model` needs it. |
| `_singleflight.py` | 145 | api, storage | **Keep.** The cache primitive CLAUDE.md mandates. |
| `_read_errors.py` | 170 | api, local, query | **Keep.** Shared across three subpackages. |
| `sql.py` | 95 | model, query, rest, `__init__` | **Keep.** The `SqlRelation` protocol statcatlib implements. |
| `data_store.py` | 83 | local, edition, `__init__` | Keep it as the protocol, but **rename or merge it**. `sdmxlib/data_store.py` (protocol) and `sdmxlib/local/data_store.py` (`DuckDBDataStore`) share a name. Merge `DataStore`/`WriteSource` into `sql.py` as `protocols.py`, or rename the top-level module to `_store_protocol.py` and re-export. Low gain, low risk. |
| **`_facets.py`** + `_facet_types.xsd` | 198 | model only | **Move to `model/`** (F1.1). It is a model concern and forms the only subpackage SCC. |
| **`rest.py`** | 332 | query (`observations`), builders, `__init__` | **Move to `query/`**, for example `query/_rest_key.py`. It turns REST keys into SQL `WHERE` clauses for `ObsQuery`. The name reads as "the REST client", which is `api/`, and `query/_rest.py` already exists for something else. Keep the `sl.ComponentFilter` / `parse_components` / `widen_key` re-exports. Medium gain in clarity, low risk; the siblings do not import `sdmxlib.rest`. |
| `polars.py` | 520 | query (function-level), users | **Keep.** CLAUDE.md names it the user-facing bridge. Move `query/query.py:151`'s deferred import to module level, since `polars.py` imports only `model`. |
| `testing.py` | 612 | users, siblings (`synthetic_edition`, `Shape`, `Dim`) | **Keep.** It is a public leaf, like `numpy.testing`. |
| `versions.py` | 15 | `__init__`, `docs/api.md` | **Keep.** It is the public `sl.versions` namespace. |
| `__init__.py` | 524 | | It defines `sl.len` (line 241), the one piece of logic outside re-exports. Move it to `query/_expr.py` next to `Agg` and re-export it. Low priority. |

---

## 7. Metrics for a milestone

| Metric | Today | How it was measured | Suggested target |
| --- | ---: | --- | ---: |
| Modules over 1,500 lines (hand-written) | 16 (17 with the generated `_allowed_children.py`) | `wc -l` | ≤ 11 after F2.1-F2.4 |
| Modules over 1,000 lines | 25 | `wc -l` | track |
| Largest hand-written module | 4,162 (`model/validation.py`) | `wc -l` | ≤ 2,500 |
| Largest class | 1,960 lines (`EditionRegistry`, 79 methods) | `outline.py` | ≤ 1,300 |
| Subpackage SCCs, module-level imports | 1 (`model` <-> `_facets`) | `analyse.py` on `graph2.json` | 0 |
| Subpackage SCCs, including deferred and `TYPE_CHECKING` imports | 3 (`model`/`_facets`, `storage`/`query`, `local`/`builders`) | same | 0 (F1.1-F1.3) |
| Module-level module cycles | 0 | same | 0 |
| Module SCCs, including deferred imports | 4 (sizes 8, 5, 4, 2) | same | ≤ 2 (the inherent `model` ones) |
| Function-level imports (`noqa: PLC0415`) | 16 (13 sdmxlib-internal, 3 third-party) | `grep -rn PLC0415 src` | ≤ 5 |
| `TYPE_CHECKING` sdmxlib imports | 4 | `imports2.py` | track |
| Cross-subpackage `_private` name imports | 17 | `private_names.py` | 0 |
| Clone clusters, functions of 15+ lines, Jaccard ≥ 0.8 | 19 (51 pairs, about 726 duplicated lines) | `clones2.py … 15 0.8` | ≤ 8 |
| Clone clusters, Jaccard ≥ 0.7 | 22 (83 pairs, about 1,086 lines) | `clones2.py … 15 0.7` | track |
| Dead-code candidates, verified | 9 symbols, 1 module, 6 constants, 1 redundant import | vulture at 60% over all trees, then grep | 0 |
| radon complexity D or worse | 7 (max 30); E/F: 0 | `uvx radon cc -s -n D src` | ≤ 3 |
| radon complexity C | 168 | `uvx radon cc -s -n C src` | track |
| ruff C901/PLR0912/PLR0915 findings | 0 | `ruff check --select …` | 0 (ruff's mccabe is laxer than radon's) |
| `Any` occurrences in `model/` | 14 of 34 | `tools/count_any.survey()` | ≤ 5 (§1.3, `convert.py` move) |
| Stale or empty structure comments | 4 (`storage/lazy.py:1337`; `local/registry.py` "Add", "Mutations", "Bulk") | read | 0 |

## Suggested order

1. **Zero-risk cleanups:** delete the dead code in §4, the redundant import,
   the stale comments and the empty `_UNWRITABLE` table, and give the
   cross-package private names plain names.
2. **F1.1:** move `_facets` into `model/`.
3. **F1.2:** move `_edges` into `storage/`, stop the eager imports in
   `storage/__init__`, and move `lazy` into `local/`. Then remove the
   function-level imports it frees.
4. **F2.1:** split `validation.py`, with serialisability going to `formats/`.
5. **F3.1-F3.3:** the spine helper and table-driven scheme read/write.
6. **F2.2-F2.4:** the mechanical splits.
