# sdmxlib internal-consistency audit (src/, main @ 40ded75e, 2026-12-17)

Scope: `src/sdmxlib/` (214 .py files, 101,694 lines), checked against the
conventions in `CLAUDE.md` and `docs/design/caching.md`. Read-only. Counts
come from ripgrep and AST scripts in
`audit/scratch/` (`ast_audit.py`,
`refs.py`, `sql.py`, `urn.py`, `msgs.py`), run with the repo's `.venv` Python
under `-I`. Paths below are relative to `src/sdmxlib/`.

---

## 1. Caching

### Inventory of runtime caches

| Cache | Where | Mechanism | In caching.md table? |
| --- | --- | --- | --- |
| `RestRegistry._fetched` | api/registry.py:323 | `SingleFlight` | yes |
| `storage._parsed` statement cache | storage/_parsed.py:60 | `SingleFlight` | yes |
| `_FIFOCache` resolver cache | local/registry.py:351, 657 | hand-rolled dict FIFO, locked inserts | yes |
| `_CallScopedMemo` | local/registry.py:463 | per-call dict | yes |
| `LazyCodelist._code_map_cache` | storage/lazy.py:151 | double-checked lock | yes |
| `SchemaInspector` column / key-count / partition caches | local/sql.py:123-130 | dicts under one lock | yes |
| `SdmxClient._freshness` | api/client.py:~383 | hand-rolled dict FIFO | yes |
| `RestRegistry._settled` | api/registry.py:305-309, 638-646 | hand-rolled dict FIFO **with** `_settled_lock` | yes, but **stale**: the table says "no lock; concurrent eviction may race, untested" while the code takes `_settled_lock` on both write paths |
| `RestRegistry._refused` | api/registry.py:312 | unbounded dict | yes |
| `istring._SEEN_TAGS` | model/istring.py:62 | bounded set | yes |
| `SdmxUrn._str_cache` | model/urn.py:85 | per-instance memo field | no (an artefact-derived field; allowed by the `_name` rule 1, but it is a memo) |
| `functools.cache` / `lru_cache` | 24 decorated functions in 12 files (list below) | stdlib | lumped as one row: "`api/federated.py` (unbounded), `model/urn.py`, others" |
| Per-thread cursor table | storage/_projections.py:20-35 (`_thread_local.table`, a `WeakKeyDictionary` conn → cursor) | thread-local + weakref | **no** |
| Session handle tables | session.py:73-258 (`_thread_local`, `_hooks`, `_handles`, `_bases`, all `WeakKeyDictionary`) | thread-local + weakref | **no** (registries rather than caches in part, but `_thread_local` memoises a cursor per connection) |
| Per-thread read cursor | local/registry.py:693, 1029 (`self._thread_local.cur`); local/data_store.py:176, 431 | `threading.local` | **no** |

`functools` sites (24): query/schema.py:24; query/query.py:299, 312;
query/accessors.py:461, 474; api/federated.py:50; model/rewrite.py:402;
model/_items.py:105 (`lru_cache(maxsize=1)`), 119; model/_refshape.py:183,
229, 241, 280, 300, 350, 455, 482 (8 sites); model/urn.py:313
(`lru_cache(512)`); local/registry.py:226 (`lru_cache(512)`);
storage/schema.py:1892; storage/_trim.py:45; formats/sdmx_ml/_losses.py:384,
400; formats/sdmx_json/_losses.py:128. `cached_property`: 0. `SingleFlight`
users: 2 (plus its own docstring example).

### Findings

1. **Uncatalogued caches: 3 kinds, 5 sites.** The per-thread cursor memo in
   storage/_projections.py:20, the `_thread_local.cur` cursor in
   `EditionRegistry` (local/registry.py:693/1029) and `DataStore`
   (local/data_store.py:176/431), and session.py's `_thread_local` handle
   table. caching.md's intro names "a per-thread cursor somewhere else" as an
   example of accretion but its "runtime caches today" table omits all of them.
2. **One stale row.** `RestRegistry._settled` now has a lock; the table still
   says it has none.
3. **`functools` row is under-specified.** "others" hides 22 of 24 sites.
   Two of them are not "pure functions of immutable input" as the row claims:
   `model/_items._subclasses` (lru_cache(1) keyed on a subclass-definition
   counter, i.e. an invalidation scheme) and `_owner_map` (functools.cache keyed
   on the tuple `_subclasses` returns, so each new subclass definition adds a
   key that is never evicted; growth is bounded only by class definitions).
4. **Four hand-rolled FIFO evictions** of the same
   `del d[next(iter(d))]` shape: `SingleFlight` (_singleflight.py:125),
   `_FIFOCache` (local/registry.py:435), `SdmxClient._freshness`
   (api/client.py:383), `RestRegistry._settled` (api/registry.py:641).
   Pre-SingleFlight candidates to migrate, in order of payoff:
   `RestRegistry._settled` (already locked FIFO, same lifecycle as `_fetched`),
   `SdmxClient._freshness` (locked writes, not single-flight),
   `RestRegistry._refused` (unbounded; at minimum needs a bound),
   `SchemaInspector` caches (lock, not single-flight). `_FIFOCache` is the
   largest and caching.md already says new work must not copy it.
5. Call-local memo dicts duplicated across the eager and lazy codelists:
   depth/ancestor walks in model/codelist.py:444, 598, 615 and
   storage/lazy.py:482, 1140 re-implement the same recursion (not runtime
   caches; a duplication note).

---

## 2. Typing escapes and dynamic access

### `typing.cast`: 25 calls (13 files)

- **10 of 25 are one pattern**: build `Ref[Metadataflow]` or
  `Ref[MetadataProvisionAgreement]` from a parsed URN by casting
  `SdmxUrn[object]` to the target type. Same five-line branch in 6 places:
  model/metadataset.py:130-131, storage/readers.py:2649-2651,
  formats/sdmx_json/metadata.py:218-219, formats/sdmx_ml30/metadata.py:313-315,
  formats/sdmx_ml21/metadata.py:301-302. CLAUDE.md prescribes the witness
  form (`Metadataflow.parse_urn(text) -> SdmxUrn[Metadataflow]`,
  `ParsesUrn` at model/urn.py:282/308). One shared helper on the model side
  would delete 10 casts and 5 copies.
- 3 casts to `SdmxUrn[object]` around `data_provider_urn(...)` /
  `MetadataProvider.urn_for(...)` (formats/sdmx_ml21/writer.py:589,
  formats/sdmx_ml21/metadata.py:489, formats/sdmx_ml/_common.py:1769):
  widening casts, suggesting those helpers return a type narrower than callers
  want; `SdmxUrn[object]` should be assignable without a cast if the phantom
  is covariant.
- 2 post-call narrows in formats/sdmx_ml30/metadata.py:194/198
  (`cast("Metadataflow", structure())`) and local/registry.py:1947: narrowable
  with `isinstance`.
- Remaining 10 are generic plumbing (query/_rebase.py:162, query/_plan.py:49,
  query/_pushdown.py:831, query/query.py:500, query/_expr.py:2923 double cast
  through `object`, api/session.py:225, api/registry.py:629, model/ref.py:254,
  model/collections.py:354).

### `TYPE_CHECKING`: 4 blocks; `from __future__ import annotations`: 1

| Site | Documented beside it | Listed in CLAUDE.md |
| --- | --- | --- |
| model/base.py:10 (`Agency`) | yes | yes |
| local/data_store.py:45 (`EditionRegistry`) + `from __future__` at :21 | yes | yes |
| model/datastructure.py:36 (`MetadataStructure`) | yes ("a cycle") | **no** |
| query/accessors.py:100 (`storage.lazy` classes) | yes | **no** |

CLAUDE.md says "neither appears, but for a genuine import cycle" and names two
examples; there are four. The data_store.py:15-20 comment says the import is
for `LocalRegistry` while the guarded import is `EditionRegistry` (drift).

### `getattr(obj, name, None)`: 131 occurrences

Densest: storage/writers.py (17), formats/gaps.py (15), model/validation.py
(13), local/registry.py (6), formats/sdmx_json/_structure_dto.py (6). 43 are
plain `x = getattr(..., None)` assignments without an annotation (CLAUDE.md:
"annotate the receiving local"); a few of those reassign a local annotated
earlier (model/validation.py:718), so the true unannotated count is
somewhat lower. Examples: _read_errors.py:110-111, 142-143;
api/federated.py:60; api/providers.py:77; api/session.py:129, 140;
edition/_overlay.py:453, 548; formats/sdmx_ml/_v3_writer.py:277, 280;
local/registry.py:323, 2015, 2021, 2192, 3187; model/message.py:344, 347;
polars.py:269; query/_execute.py:100; query/_expr.py:2407-2408, 2870.

The clearest protocol candidate is storage/writers.py:1115-1169, which reads
`concept`, `representation`, `enumeration_format`, `usage`, `attachment`,
`related_dimensions`, `related_group`, `related_measures` off a component by
name, and :237-256, which probes `legacy_is_final`, `valid_from`, `valid_to`,
`uri`, `service_url`, `structure_url` on any artefact. A `match` on the
component class, or small protocols, would let pyrefly check these.

### `isinstance` chains

817 `isinstance(` calls against 46 `match` statements. Chains of 4+ tests on
one name (AST scan): model/convert.py:187 (6 sequential `if isinstance(val,
...)`), formats/sdmx_ml21/writer.py:841 (6-arm `elif` on `m`),
model/metadataset.py:120 (4). These three are direct `match` candidates; the
rest of the code mostly already uses `match` for type dispatch.

### Broad `except`

- `except Exception`: 3. query/raw.py:187 wraps DuckDB's
  `extract_statements` errors into `RawSqlError` (narrowable to
  `duckdb.Error`); local/registry.py:1616 is close-and-reraise (fine);
  query/_expr.py:2409 is suppressed with `noqa: BLE001` and a reason.
- `except BaseException`: 5, all cleanup-and-reraise (testing.py:231,
  _singleflight.py:108, storage/schema.py:1976, local/registry.py:2763,
  local/data_store.py:872). Consistent.

---

## 3. Error types

**31 exception classes + 2 warning classes, no common base.**

| Base | Classes |
| --- | --- |
| `ValueError` (13 direct, 4 indirect) | `SdmxParseError` → `SdmxConformanceError`, `SdmxErrorMessage`, `LossyReadError`; `InventoryError` → `TransitionError`; `OverlayError`, `SidecarNotUniqueError`, `AmbiguousHierarchyError`, `InvalidTagError`, `PathError`, `PushdownError`, `RebaseError`, `CrossSourceError`, `SliceError`, `RawSqlError`, `ManifestError` |
| `Exception` (12) | `ValidationError`, `ReferenceValidationError`, `UnresolvedRef`, `DriftError`, `RegistryUnavailable`, `ResponseTooLargeError`, `DuckLakeVersionError`, `StoreFormatError`, `StoreSchemaError` → `ReadOnlySchemaError`, `ScanIntegrityError`, `ConflictError` |
| `KeyError` | `MissingTagError` |
| `RuntimeError` | `SubmissionNotHeldError` |
| `UserWarning` | `SdmxWarning` → `ImRuleWarning` |

Locations: model/errors.py (4 incl. warnings), model/validation.py (4),
storage/schema.py (3), storage/_manifest.py (2), query/query.py (2), one each
in 14 other modules. 27 are exported from `sl.*`.

Inconsistencies:

1. **No `SdmxlibError` root.** A caller cannot catch "anything sdmxlib
   raised"; `except ValueError` catches 17 of them plus every builtin
   `ValueError`.
2. **One failure family, three bases.** "This store / edition cannot be
   opened": `ManifestError(ValueError)` (storage/_manifest.py:110),
   `StoreFormatError(Exception)` (:114, same file),
   `StoreSchemaError(Exception)` (storage/schema.py:1790),
   `ScanIntegrityError(Exception)` (:1744),
   `DuckLakeVersionError(Exception)` (local/data_store.py:50).
   Validation: `ValidationError(Exception)` (model/errors.py:168),
   `ReferenceValidationError(Exception)` (model/validation.py:302),
   `SdmxConformanceError(SdmxParseError(ValueError))` (validation.py:160).
3. **Query errors share no base.** `PathError`, `PushdownError`,
   `RebaseError`, `CrossSourceError`, `SliceError`, `RawSqlError` are each a
   bare `ValueError`, while `query/` also raises 68 builtin `TypeError`s and
   14 builtin `ValueError`s for misuse (the `test_query_misuse` style).
4. **Builtin vs custom raise counts** (AST): `ValueError` 166, `TypeError`
   131, `KeyError` 48, `NotImplementedError` 26, `RuntimeError` 13; custom
   classes ~300 (`InventoryError` 56, `SdmxParseError` 38, `ManifestError` 32,
   `SdmxConformanceError` 24, `ValidationError` 19, `PathError` 19,
   `TransitionError` 18). Builtin-only packages: `migration/` (19
   `ValueError`, 2 `RuntimeError`, 0 custom), `builders/`, `polars.py`,
   `rest.py`, `testing.py`. `local/` raises 37 bare `ValueError`s next to 20
   custom ones.
5. **Naming.** Three classes drop the `Error` suffix with `noqa: N818`
   (`RegistryUnavailable`, `UnresolvedRef`, `SdmxErrorMessage`); local/
   data_store.py:50 notes it "mirrors RegistryUnavailable" yet takes the
   suffix.
6. **Message style.** Every raise goes through a `msg` variable (0 inline
   string raises; ruff EM enforced). Of 571 `msg = ...` literals: 263 start
   lower-case, 97 upper-case, 210 with an interpolation; 147 end with `.`,
   213 end without punctuation. No house rule is written for either; e.g.
   api/registry.py:1259 "Dataflow {} has no structure reference, so ..." vs
   api/registry.py:1398 "Dataflow {} has no structure reference" (same
   failure, different punctuation and length).

---

## 4. History narration and issue references (GH-85)

### Counts in src/

| Kind | Count |
| --- | --- |
| GitLab `#N` occurrences | 1,744 (1,707 lines, 183 files, 246 distinct issues) |
| GitLab `!N` | 2 |
| GitLab `%N` | 0 |
| `GH-N` | 224 |
| `#N` inside docstrings | 820 |
| Public docstrings (public name in a public module) with a bare `#N` | 102 |
| Runtime messages (`raise` / `msg =`) carrying a bare `#N` | 8 |

Top files: model/validation.py 131, storage/schema.py 108,
formats/sdmx_json/_structure_dto.py 108, formats/sdmx_ml/_common.py 103,
storage/writers.py 75, formats/gaps.py 65, storage/readers.py 60.

The dominant form is a provenance tag at the end of a sentence, e.g.
`"""One data consumer within a data-consumer scheme (#469)."""`
(query/accessors.py:253), `#: SDMX 3.x's <com:Link> elements, in order
(#422)` (model/organisation.py:108, model/datastructure.py:757), `(#492)`
on frozen-model comments (model/category.py:106, model/in_memory_registry.py:72).
GH-85 keeps a reference only for an open limitation, a recorded measurement
or decision, or a regression test; these tags are none of those.

**Public docstrings must link or omit** (CLAUDE.md). 102 public functions /
classes carry a bare `#N`, e.g. api/client.py:304 `SdmxClient`, :498
`get_artefact`, :529 `get_artefact_if_changed`; api/session.py:70 `Session`
(3); builders/contentconstraint.py:155 `build_component_availability` (3);
formats/sdmx_json/reader.py:517 `read` (2); formats/sdmx_ml21/reader.py:1540
`read` (2); the `write` / `write_kept` functions of every format writer.

**Runtime messages with bare GitLab refs** (unresolvable for a user):
storage/writers.py:3041 ("If it should have one, that is #395."),
query/_expr.py:1107 and query/query.py:1947, 2005 (`#511`),
storage/readers.py:3051 (`#508`), model/_tree.py:431 (`#439`),
local/sql.py:293, storage/schema.py:1781, model/validation.py:1581 (`#492`).

### Narration phrases

| Pattern | Hits |
| --- | --- |
| "used to <verb>" (narrative senses only) | 46 |
| "until / since / before / after #N" | 67 |
| "previously / formerly / originally / historically" | 11 |
| "no longer" | 23 (some state current behaviour) |
| all narration patterns, loose | 202 |

Clear narration samples (history belongs in git / CHANGELOG):

- formats/__init__.py:305, in public `serialize`: "This used to default to
  ``False``, reasoning that ... That proved untrue often enough to matter".
- api/session.py:151, public `Session.get`: "This used to answer ...".
- api/client.py:555, public `get_artefact_if_changed`: "It used to surface as
  `HTTPStatusError`".
- model/validation.py:3158, **a user-facing validation message**: "Placed here
  it used to raise AttributeError from inside validation (#305)".
- polars.py:273: "One branch since #398. This used to try `SupportsCodeMap`
  and then fall back ...".
- storage/writers.py:807: "**Dispatched on the type since #144.** It used to
  run every statement ...".
- formats/sdmx_ml31/reader.py:7 (module docstring): "It used to be a copy of
  the 3.0 reader".
- session.py:138: "Until #300 there were two of these".
- model/validation.py:2435: "`structure_maps` was here until #242"; :4010
  "comment said 'no pattern at all' until #417"; :2400 "Until #225 these were
  dropped silently".
- model/ref.py:443: "until #418 none refused it either: 33 ...".
- query/query.py:1427: "This used to compile a whole throwaway query".
- local/sql.py:23, api/policy.py:17 ("now writes the loop"), storage/lazy.py:657,
  model/in_memory_registry.py:215, local/registry.py:1106, 1206.

Allowed under GH-85 and correctly kept, e.g. storage/resolve.py:49-60
(`istring_sql`, the #380 measurement: 750 ms of 916 ms, 2.3x),
model/_items.py:95-100 (#405 defect, #464 measurement), formats/gaps.py
limits citing open issues.

---

## 5. SQL

- **Placeholder style.** CLAUDE.md prefers `$name`; the tree uses `?`
  249 times in 18 files and `$name` 22 times in 6 files (storage/writers.py
  102 `?`, storage/readers.py 65 `?` + 10 `$`, storage/lazy.py 22 `?`). Mixed
  inside single files: storage/readers.py, local/registry.py (11 `?`, 4 `$`),
  edition/_check.py (4 / 3), testing.py (7 / 2).
- **Quote style** (single-line `"..."`, multi-line `"""..."""`): no confirmed
  violation. The AST scan's 26 hits were all fragments of correctly
  triple-quoted f-strings; no one-line SQL in triple quotes was found.
- **Values interpolated into SQL.** 171 f-string interpolations in SQL text;
  nearly all are identifiers or clause structure. Value interpolations, all
  paths or settings:
  - storage/_trim.py:115, 122, 129: `f"ATTACH '{meta}' ..."`, raw path inside
    single quotes with no escaping (a path with `'` breaks it); :121 also
    interpolates the stored `storage_version` tag the same way.
  - local/registry.py:811-812: hand-escapes `'` then `f"SET temp_directory =
    '{spill}'"`, duplicating `local/object_store.sql_literal`, which
    local/engine.py:91 uses for the identical statement.
  - local/data_store.py:330: `f"ATTACH {url} AS ..."`, `url` from a
    caller-supplied attach spec (check whether `_split_attach_spec` quotes it).
  - `LIMIT {limit}` / `OFFSET {n}` / `SET threads = {threads}` take ints
    (query/_compile.py:1856, query/query.py:1416-1418, local/engine.py:95).

  Three mechanisms for the same job (a path in `ATTACH`/`SET`): DuckDB `$path`
  parameter (edition/_write.py:379-380), `sql_literal()` (local/engine.py:91,
  140; local/registry.py:1662), raw `'{x}'` (storage/_trim.py, local/registry.py:812).
- **Duplicated identifier quoting.** Four copies of
  `'"' + name.replace('"', '""') + '"'`: `_duckdb.quote_identifier`
  (_duckdb.py:45, the shared one, 13 callers),
  builders/contentconstraint.py:476 `_quote_identifier`, storage/_trim.py:41
  `_identifier`, local/engine.py:45 `_identifier`; a fifth, validating variant
  at local/data_store.py:909 `_sql_identifier`. storage/_columns.py:20 and
  storage/_references.py:176 inline `"{column}"` with no escaping.
- **SQL duplicated across storage/ and query/.** Little found: label SQL
  goes through `storage/resolve.istring_sql` (one definition, used in
  storage/lazy.py, storage/readers.py, query/_compile.py), and ancestry uses
  the baked `ancestor_ids` in both (query/_compile.py:438,
  storage/resolve.py:388). The `SELECT ... FROM artefact WHERE urn = ?`
  probe appears 7 times (storage/writers.py 5, local/registry.py 2).

---

## 6. Warnings and logging

- `warnings.warn` call sites: 2.
  - model/_invariants.py:118: `ImRuleWarning`, with
    `skip_file_prefixes=_INTERNAL`.
  - storage/writers.py:207: **`RuntimeWarning`**, `stacklevel=3`, for a spine
    row overwritten by a second source.
- `SdmxWarning`'s docstring (model/errors.py:190-195) says it is "the base of
  every warning sdmxlib gives" and that `simplefilter("error",
  sl.SdmxWarning)` turns them all into errors. The writers.py warning escapes
  that filter. Two attribution mechanisms (`stacklevel=3` vs
  `skip_file_prefixes`) for two call sites.
- `logging`: one logger in the package, local/registry.py:331
  (`_logger = logging.getLogger(__name__)`), DEBUG timing lines only. Its
  attribute docstring uses RST `Enable with::` literal blocks. The two other
  `log.warning` hits are inside docstring examples (api/policy.py:24,
  model/errors.py:50). No `print` outside docstring examples.
- Related docstring-markup finding: 26 prose `::` RST literal-block markers
  remain in src (api/providers.py:3, 50; session.py:6, 357, 491;
  query/query.py:906; polars.py:5; formats/sdmx_csv/reader.py:7, writer.py:8;
  builders/contentconstraint.py:171; ...). `tools/check_docstrings.py:82`
  only matches `Example::`/`Usage::`/`Note::`/`Warning::` lines, so these pass
  the gate despite CLAUDE.md's "no `Example::` literal blocks".

---

## 7. One concept, several spellings

- **Agency.** Model artefacts carry `maintainer: Agency` (68 annotated
  params/fields) and a derived `agency_id` property (model/base.py:178,
  model/binding.py:116, storage/lazy.py:177, 851). `SdmxUrn` exposes
  `.agency`. Query, REST and edition APIs take `agency: str` (api/client.py
  462-748, query/_rest.py:78, 310, query/_execute.py:36, edition/_build.py:194).
  So an agency id is `agency` at the API edge, `agency_id` on artefacts and
  DTOs (formats/sdmx_json/_structure_dto.py:115, 161; storage/readers.py:304),
  and `.agency` on a URN. The split is defensible (URN parts vs model field)
  but undocumented.
- **URN parameters.** Of 259 annotated `*urn*` parameters: `str` 143,
  `SdmxUrn[...]` 92, `str | SdmxUrn` 6, other 18. `storage/` is uniformly
  `str` (95), the format/storage boundary; `model/`, `api/`, `migration/` are
  mostly `SdmxUrn`. Inside one class, `EditionRegistry.get` takes
  `SdmxUrn | Ref` only (local/registry.py:1060-1073) while `codelist`
  (:1036), `metadata_for_target` (:1904), `metadata_report` (:1950),
  `code_map` (:2515) and `dsd_code_map` (:2519) also accept `str`. `local/`
  mixes all three (str 7, SdmxUrn 11, union 6).
- **Language.** Consistent: every multilingual API spells it `lang: str` as a
  keyword with no default (0 `lang="en"` or `lang=None` defaults outside
  SDMX-JSON DTO fields, which mirror the wire). `testing.py` uses
  `languages: tuple[str, ...]` for a set of languages, which is a different
  concept.
- **TypedDicts.** 26 classes, 12 `closed=True`; all 7 `Unpack[...]` targets
  are closed (the open ones are partial bases or wire shapes). Compliant.

---

## Metrics a milestone could track (today's values)

| Metric | Today | Target direction |
| --- | --- | --- |
| `typing.cast(` calls in src | 25 (10 are one Ref-from-URN pattern) | down; 15 after one helper |
| `TYPE_CHECKING` blocks | 4 (2 not listed in CLAUDE.md) | ≤ documented cycles |
| `from __future__ import annotations` | 1 | 1 |
| `getattr(..., None)` | 131 | down |
| unannotated `x = getattr(..., None)` | ≤ 43 | 0 |
| `except Exception` | 3 (1 narrowable) | 2 |
| isinstance chains ≥ 4 on one name | 3 | 0 |
| Runtime caches absent from caching.md table | 5 sites (3 kinds) | 0 |
| Stale caching.md rows | 1 (`_settled` lock) | 0 |
| Pre-SingleFlight caches | 7 (`_FIFOCache`, `_CallScopedMemo`, `LazyCodelist`, `SchemaInspector`, `_freshness`, `_settled`, `_refused`) | down |
| Hand-rolled FIFO evictions | 4 | 1 (SingleFlight) |
| Unbounded runtime caches | 2 (`_refused`, `api/federated._get_parameters`) + `_owner_map` growth | 0 |
| Exception classes | 31 (+2 warnings), 0 common base | one root |
| Exception base classes in use | 4 (`ValueError`, `Exception`, `KeyError`, `RuntimeError`) | documented rule |
| Warnings outside `SdmxWarning` | 1 (storage/writers.py:207) | 0 |
| GitLab `#N` refs in src | 1,744 (246 distinct issues, 183 files) | down |
| `GH-N` refs in src | 224 | — |
| Public docstrings with bare `#N` | 102 | 0 |
| Runtime messages with bare `#N` | 8 | 0 |
| Narrative "used to" | 46 | 0 |
| "until/since/before/after #N" | 67 | down |
| `?` vs `$name` placeholders | 249 vs 22 | per stated preference |
| Raw-quoted values in SQL f-strings | 4 statements (storage/_trim.py x3, local/registry.py:812) | 0 |
| Identifier-quoting helper copies | 4 (+1 validating) | 1 |
| RST `::` literal blocks in src | 26 | 0 |
