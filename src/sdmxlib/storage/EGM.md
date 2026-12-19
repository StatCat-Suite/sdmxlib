# sdmxlib.storage

## Overview

`sdmxlib.storage` persists SDMX structural metadata in DuckDB. `schema.py`
defines the relational schema in the `sdmx` namespace. `writers.py` writes
domain artefacts with `put_*` functions, which first delete the artefact's
existing rows by type. `readers.py` rebuilds artefacts eagerly, and `lazy.py`
rebuilds them on demand; both use the shared queries in `resolve.py`. The
package also handles the edition manifest (`_manifest.py`) and the trimmed copy
of the store that edition ships (`_trim.py`).

## Interface

- `create_schema` (`schema.py`): creates the `sdmx` schema and runs the DDL.
  Calling it twice is safe. It upserts `schema_version` into `_meta` and
  returns a cursor with `search_path='sdmx'`. `SCHEMA_VERSION` is the current
  version, which statcatlib also reads.
- `migrate` (`schema.py`): drops the `sdmx` schema with `CASCADE` and calls
  `create_schema` again.
- `upgrade_schema(conn)` (`schema.py`, exported from `sdmxlib.storage`):
  brings a store at a version in `UPGRADABLE_FROM` (2.52, 2.53, 2.54) to
  `SCHEMA_VERSION` in place (GH-510). In one transaction it adds
  ``representation_is_local`` to a store from before 2.55, TRUE on every row
  (such a store held each component's representation as its own), runs the DDL,
  compares the store's columns, indexes and views with a fresh store's, and
  stamps `schema_version`; it returns the version it found. A store at
  `SCHEMA_VERSION` is left alone. Another version raises `StoreSchemaError`,
  a read-only connection `ReadOnlySchemaError`.
- `schema_exists`, `get_schema_version` and `meta_value` (`schema.py`): read
  `_meta`.
- `check_scan_integrity`, `ScanIntegrityError`, `StoreSchemaError` and
  `ReadOnlySchemaError` (`schema.py`): store integrity checks and their errors.
- `sdmx_cursor`, `use_sdmx`, `sdmx_catalog`, `connection_is_read_only` and
  `holds_rows` (`schema.py`): helpers for connections and catalogs.
- `put_codelist`, `put_value_list`, `put_data_structure`, `put_dataflow`,
  `put_concept_scheme`, `put_hierarchy`, `put_data_constraint`, `put_metadata_constraint`, `put_reporting_taxonomy`, `put_reporting_taxonomy_map`,
  `put_category_scheme`, `put_categorisation`, `put_provision_agreement`,
  `put_agency_scheme` and the other `put_*` functions (`writers.py`): write one
  artefact. Each takes an optional `source_registry=`. `put_version_rewrite`
  records an artefact's original version in `version_rewrite`. The five
  organisation-scheme writers and readers share one body each, keyed by the
  `OrganisationTable` that names the scheme's item table and columns
  (`_organisations.py`); the four item-scheme-map writers share one too.
- `put_artefact` (`writers.py`): the dispatching writer `LocalRegistry` calls.
  It picks the writer up the class's MRO, stores a registered class without a
  dedicated writer as spine and text only, and raises `TypeError` for a class
  the store does not persist (`AttachmentConstraint`). `unstorable(artefact)`
  says so beforehand. `drop_artefact` deletes an artefact and its child
  rows and returns whether it existed.
- `put_availability(conn, dataflow_urn, availability)` (`writers.py`): stores
  a dataflow's `AvailabilityConstraint`, keyed by the dataflow URN, in place of
  any earlier one. `clear_availability` deletes every stored availability.
- `get_artefact(conn, urn, *, eager=, lazy_conn=, refused=)` (`readers.py`):
  rebuilds a stored artefact from its URN. A codelist or hierarchy comes back
  as a `LazyCodelist` or `LazyHierarchy` unless `eager=True`. An item URN
  (a `Code`, `Category`, `Dimension`) is answered through the scheme that
  holds it. `refused=` collects refusals in place of raising.
  `urns_of_type` lists the stored URNs of one class. `make_lazy_codelist` and
  `make_lazy_hierarchy` build lazy wrappers. `code_map_for_dsd` returns code
  maps for a DSD's components, and `get_availability` a dataflow's
  availability constraint.
- `LazyCodelist` and `LazyHierarchy` (`lazy.py`): store-backed facades whose
  walks return a `Query`.
- `codes_by_urn`, `codes_by_ids`, `resolve_code_keys`, `hcodes_by_urn`,
  `read_levels`, `build_representation`, `istring_sql`, `json_to_istring`,
  `annotations_for_urns` and `links_for_urns` (`resolve.py`): batch resolvers
  that turn key rows into domain objects for readers and the path language.
- `checked` (`_checked.py`): wraps an artefact build and turns a
  `ValidationError` into an `SdmxConformanceError` carrying one `Refusal`.
- `compact_for_publication` and `restore` (`_trim.py`): drop primary keys and
  indexes from `TRIMMED_TABLES` for edition, and add them back where
  missing.
- `Manifest`, `read_manifest`, `encode_manifest`, `refuse_engine_mismatch` and
  `storage_version_of` (`_manifest.py`): the msgspec edition manifest and the
  DuckDB storage-version checks. `read_manifest` is `read_manifest_bytes`
  then `decode_manifest(raw, source)`, split so `LocalRegistry.edition` hashes
  the bytes it parses; `source` is a `str` or `Path` the errors name, and
  `sdmxlib.edition` exports the function for bytes read from object storage.
  `decode_manifest` ends with `refuse_unsafe_paths`, which raises
  `ManifestError` for a `files` path that is empty or absolute or holds an
  empty, `.`, `..`, backslash or NUL segment, for an `edition` entry named
  `manifest.json`, and for a `data_path` that leaves the product directory
  (GH-380). The module also defines `ManifestError`,
  `StoreFormatError`, `MANIFEST_NAME`, `FORMAT_VERSION`, `DATA_PATH`,
  `DUCKLAKE_SPEC_VERSION`, `edition_storage_version`,
  `engine_storage_version` and `generate_schema` (the manifest's JSON Schema).
- `ARTEFACT_KINDS`, with `CLASS_TO_NAME`, `NAME_TO_CLASS`, `ARTEFACT_TYPES` and
  `COMPONENT_TYPES` derived from it (`_kinds.py`): the single
  class-to-`artefact_type` registry. `writers.py`,
  `readers.py`, `local/registry.py` and `query/accessors.py` read it.
- `parsed` (`_parsed.py`): a process-wide `ParsedStatements` cache of parsed
  DuckDB statements for fixed store-read texts, bounded at `MAX_TEXTS = 256`
  and single-flight through `SingleFlight`.
- `table_columns` and `value_counts` (`_columns.py`): column-level reads of a
  bound table. `observations_sql` and `distinct_periods` (`_synthetic.py`):
  the SQL behind `sdmxlib.testing`'s synthetic editions.
- `Edge`, `Facet`, `EDGES`, `FACETS`, `edges_from`, `edges_into` and
  `facets_of` (`_edges.py`): the declared edge graph, one `Edge` per storage
  foreign key, which the path language (`query/`) joins along and
  `_references.py` reads. `tests/unit/query/test_query_edges.py` checks the
  declarations against the schema's key constraints.
- `unresolved_references` and `Unresolved` (`_references.py`): find dangling
  references between artefacts. `held_targets(conn, targets)` returns which
  targets another store holds as a full artefact or an item of one (no
  partial, no external reference), under the same spellings, for
  `check_edition(structures=)` (GH-351). `code_map` (`_projections.py`):
  code-to-label projection.
- `create_exclusive(path, data)` (`_files.py`, exported): creates a file
  complete before it is visible: staged beside `path`, fsynced, hard-linked
  to `path` (`FileExistsError` when another writer created it first), the
  staged file unlinked, the directory fsynced (spec §6.6, GH-335). Any
  other `os.link` failure, as on exFAT, FAT or a FUSE or SMB mount without
  hard links, is re-raised as an `OSError` with the same `errno` whose
  message says the directory needs hard links (GH-343).
  `replace_durably` does the same with a replacing rename, for a file meant
  to be overwritten. `fsync_file`, `fsync_directory` and `is_staged` are the
  steps; `fsync_directory` does nothing on Windows, which cannot open a
  directory for fsync, ignores `EINVAL`, `ENOTSUP` and `EOPNOTSUPP` from a
  filesystem without directory fsync, and raises any other `OSError`.
- `JsonValue` (`_manifest.py`, exported, GH-339): the type of a free-form
  JSON value in a manifest's `producer_fields` and `extensions` and an
  Inventory root's `extensions`. `unlisted(path)` (`_manifest.py`): whether
  the manifest never lists a file of the edition directory.
- `_layout.py`: a product directory's editions. `list_editions`,
  `discard` and `refuse_second_unsealed` (which `LocalRegistry.build` calls);
  the seal journal, `write_journal`, `read_journal` and `clear_journal`
  under `<product>/journal/`.

## Invariants

- The store holds language tags in the form `normalize_tag` returns, and the
  readers trust them (`model/_istring_build.from_normalized`). `_tags.py`'s
  `stale_tags` finds any that is not, for `check_edition` (GH-280).
- `dsd_component` and `metadata_attribute` hold a component's
  representation in effect, its concept's core one where it has none, so a
  query sees it; ``representation_is_local`` says which, and the readers
  build `local_representation` from it (GH-622).
- `SCHEMA_VERSION` (`schema.py`, currently `"2.55"`) is written to
  `sdmx._meta` with `INSERT OR REPLACE`. statcatlib reads it, so changing it
  affects that repo.
- `create_schema` drops lines that start with `--`, splits the DDL on `;`, and
  runs each statement. A semicolon inside a statement would break that split.
- Every TIMESTAMP is stored as naive UTC, and readers tag it UTC again
  (`sdmxlib/_time.py`).
- Values are bound as parameters (`?` or `$name`), a language included:
  `code_map` and `code_map_for_dsd` read `name[?]` (GH-262). Interpolated
  text comes from sdmxlib itself: `_trim.compact_for_publication` puts file
  paths and the storage version into `ATTACH`, and `use_sdmx`, `holds_rows`,
  `_trim._rebuild`, `_delete_artefact_cascade`, `_columns` and `_synthetic`
  interpolate identifiers and computed integers.
- Before a rewrite, a writer deletes the artefact's rows with deletes chosen by
  artefact type. When the artefact is not stored, the deletes are skipped.
- Every eager build passes through `checked()`. `get` raises on a bad
  artefact; a bulk read records it in `LocalRegistry.refused` and carries on.
  `get_artefact` returns a lazy facade unchecked; the facade runs `checked()`
  when it materialises or when `partial()` builds a subset.
- Compaction keeps the source store's DuckDB `storage_version` (the
  `STORAGE_VERSION` option of `ATTACH`).
- `migrate` deletes all stored data. Call it only on an empty store or with
  `rebuild=True`.
- `upgrade_schema` keeps every row. A version joins `UPGRADABLE_FROM` only
  when its tables are a subset of the current ones, each shaped as now, or
  when the upgrade gains the statements that reshape them; the shape check
  rolls back an upgrade that leaves the store unlike a fresh one. Its tests
  read stores written by the release at each version
  (`tests/fixtures/stores/`, written by `tools/make_store_fixture.py`).

## Side Effects

- `create_schema` runs `CREATE SCHEMA` and `CREATE TABLE` DDL, sets
  `search_path='sdmx'` and upserts `_meta`.
- `migrate` runs `DROP SCHEMA sdmx CASCADE`, which deletes all stored data.
- `upgrade_schema` runs `CREATE TABLE`, `CREATE INDEX` and `CREATE OR REPLACE
  VIEW` DDL and updates `_meta` in one transaction, and opens an in-memory
  DuckDB once per process for the fresh store it compares against.
- `put_*` writers `DELETE` the artefact's rows, then `INSERT` the new ones.
  The spine write (`_put_spine`) stamps `fetched_at` when `source_registry` is
  given, and warns with `SdmxWarning`, at the caller's line, when it
  overwrites a row that carries a different `source_registry`; the last
  write wins.
- `refuse_engine_mismatch` creates and opens a throwaway DuckDB file in a
  temporary directory on every call (`engine_storage_version`).
- `readers.py`, `lazy.py` and `resolve.py` run only `SELECT`s.
- `compact_for_publication` attaches the store read-only, copies it through
  `.trim` and `.new` files, fsyncs the `.new` file, replaces the original
  `metadata.duckdb` with it, fsyncs the directory, and deletes the temporary
  file.
- `create_exclusive` and `replace_durably` write a staged
  `.<name>.<pid>.<random>.tmp` file and unlink it, and fsync the file and its
  directory. `write_journal` writes through `replace_durably`.
- `restore` rebuilds tables and runs `CREATE INDEX` on an open store when the
  trimmed keys or indexes are missing.

## Verification

- Run: `just test` (unit tests) and `just check` (lint and typecheck).
- The real-bundle tier in `just ci` reads the published census edition through
  these readers.
