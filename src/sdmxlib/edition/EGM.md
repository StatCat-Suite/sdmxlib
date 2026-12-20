# sdmxlib.edition

## Overview

`sdmxlib.edition` seals, checks, copies, builds and fetches editions. A
product is a directory holding one subdirectory per edition, named by its
edition id, and a `data/` directory that every edition shares.
`seal` completes an edition that `LocalRegistry.build` started by
writing `manifest.json`. The manifest holds a file inventory (sha256,
md5 and crc32c for each file), per-binding counts, artefact fingerprints and a
content fingerprint. `check_edition` and `check_on_open` verify an edition
against its manifest. `docs/edition.md` specifies the format. statcatlib
seals through `seal(extensions=...)`.

## Interface

- `list_editions`, `discard`, `read_journal`, `clear_journal`, `EditionInfo`
  and `JournalEntry`, from `storage/_layout.py`: a product's editions and
  its seal journal.
- `seal` (`_write.py`): seals a started edition, writing its journal entry
  under `<product>/journal/` before the manifest. Writes the
  manifest last and refuses an edition that already has one.
- `digests_of` (`_write.py`): sha256, md5 and crc32c
  (`google_crc32c`) of a file, from one chunked read.
- `list_files`, `lake_files` and `tier_of` (`_write.py`): the edition's file
  inventory, the data files DuckLake references, and each file's placement
  tier (by longest prefix match).
- `settle_lake` (`_write.py`): flushes inlined data and rewrites delete files.
  For a final edition it also merges adjacent files smaller than the lake's
  `target_file_size`, and on request it expires snapshots.
- `check_edition` (`_check.py`): checks an edition against its manifest under the
  profile `at="publish"`, `"receive"` or `"open"` and returns a `Report`.
  `Report.ok` says whether it passed. `Check` is the type an extension check
  implements, and `Profile` is the profile literal. Findings are `Finding`s
  (`_finding.py`). An argument the profile does not use (`structures=` at
  `open`, `remote=` at `publish`, `lookup=` outside `receive`,
  `fingerprints=True` at `open`) raises `ValueError`. `tiers=` names the
  placement tiers held on local disk, at every profile: the `files` check
  reports a missing file only when its tier is in `tiers`, and checks a
  present file whatever its tier (GH-384). The `remote`, `lake` and
  `bindings` checks ignore `tiers`, and an extension check is not told it. `fingerprints=None`
  (the default) recomputes the fingerprints at `publish` only;
  `fingerprints=True` adds them at `receive`, and `fingerprints=False` skips
  them at `publish`, for the process that sealed the edition, right after
  `seal` (GH-357). `structures=` takes one edition or a
  sequence of them, and a partial is checked against the one holding its
  full artefact with its `partial_of` fingerprint; an empty sequence raises
  `ValueError`. For an edition with no bindings (a structure product), the
  `references` check also accepts a reference one of the `structures=`
  editions holds as a full artefact or an item of one
  (`storage._references.held_targets`; spec §6.5 item 9, GH-351). A data
  product's references resolve in its own edition alone. `references=False`
  skips the `references` check at `receive` and leaves it out of
  `Report.checked`, and raises `ValueError` at `publish` and `open` (GH-371).
  `structures=` then still runs the `partials` check.
- `check_on_open` (`_check.py`): runs one profile per call. Without a stamp
  for this `(product_id, edition id, manifest sha256)` it runs `receive` and writes
  the stamp when the report is clean; with one it runs `open`. An unreadable
  manifest, or a `product_id` that cannot name a stamp path, gets a `receive`
  check and no stamp. `references=False` goes to its `receive` calls only,
  and `tiers=` to both profiles.
- `copy_edition` and `edition_files` (`_copy.py`): copy the files of the chosen
  tiers and verify each one, and list the paths such a copy needs.
- `verify_remote`, `RemoteFile`, `content_md5` and `content_crc32c`
  (`_remote.py`): check files in an object store by size and digest. The
  digests are the base64 values used in headers.
- `build_edition` (`_build.py`): builds a new product's first edition from
  dataflow closures and producer observations. With `partials=True` (the
  default) it cuts codelists down to partials. It opens the builder, calls
  `fill_edition` and seals.
- `fill_edition` (`_build.py`): adds dataflow closures and observations to a
  builder the caller opened, cuts its codelists, and returns the `partial_of`
  mapping for the caller's `seal`. It keeps what the builder held; the cut
  covers every binding in the builder (GH-347).
- `fill_structures` (`_build.py`): copies full artefacts into a builder for a
  structure product, selected by family, agency, id pattern and URN. It
  refuses dataflows, bindings, partials and an empty selection, and adds
  nothing the selected artefacts reference (GH-347).
- `fetch_edition` (`_fetch.py`): fetches one dataflow over SDMX REST into a new
  sealed edition that records its `Provenance`. It calls `build_edition`
  with `partials=False`.
- `apply_overlays`, `fold_overlays`, `effective_token` and `read_overlay`
  (`_overlay.py`): display-annotation overlays. They are applied at read time
  or folded into a new edition, which keeps each partial's `partial_of`
  and takes the `lifecycle` to publish with (GH-272), and `effective_token`
  gives the edition id
  caches key on. `Overlay`, `OverlayEntry`, `OverlayAnnotation`,
  `OverlayText`, `OverlayError`, `Merge` and `MergeHook` are the overlay
  types; `applied`, `overlay_digest` and `OVERLAY_FORMAT` are exported with
  them.
- `canonical_json` and `CANONICAL_FORM` (`_canonical.py`): the canonical
  artefact text that fingerprints hash. The form is `"2"` from 0.100.1, which
  names a component's own representation `local_representation`; form `"1"`
  named it `representation`. A manifest at either form decodes. Fingerprints
  at different forms are never compared: `check_edition`'s `expect`,
  `partials` and `fingerprints` checks give one finding naming both forms,
  and `seal` and `fold_overlays` carry a previous edition's table
  fingerprints and `partial_of` only from a manifest at the current form. An
  Inventory `LeafEntry` copies the manifest's form into its
  `canonical_form`. `table_fingerprint`,
  `artefact_fingerprint`, `bundle_fingerprint` and `References`
  (`_fingerprint.py`) compute the fingerprints and the reference closure.
  `structure_fingerprint` (internal) hashes a dataflow's closure for each
  `BindingCount`.
- `survey` and `NonCode` (`_availability.py`, internal): scan one binding for
  its availability and for coded-column values outside their enumeration.
  `seal` and `check_edition(at="publish")` both call it.
- Manifest types, re-exported from `storage._manifest`: `read_manifest`,
  `decode_manifest` (the same read from bytes, naming `source` in its errors;
  both refuse a path that could name a file outside the product, GH-380),
  `Manifest`, `Producer`, `Provenance`, `EditionFile`, `ArtefactEntry`,
  `BindingCount`, `Tier`, `ManifestError`, `StoreFormatError`, and the
  constants `DATA_PATH`, `MANIFEST_NAME`, `SIGNATURE_NAME`, `FORMAT_VERSION`
  and `DUCKLAKE_SPEC_VERSION`. `Lifecycle` (`_write.py`) is the edition
  lifecycle literal.
- `manifest_schema` and `overlay_schema` (`__init__.py`): the shipped JSON
  Schemas (`manifest.schema.json`, `overlay.schema.json`) as bytes.

## Invariants

- An edition is never rewritten. `seal` raises `ManifestError`
  when `manifest.json` already exists.
- `seal` records `partial_of` for a partial its `partial_of=` names, and
  otherwise the value the previous edition's manifest records for it.
- `fill_edition` and `fill_structures` never open, close or seal the
  builder. `fill_structures` checks its whole selection before it writes.
- `seal` requires a `edition_id` in the meta store, which
  `LocalRegistry.build` sets. It then works in this order: `settle_lake` (when
  `tables.ducklake` exists), `clear_availability`, the binding survey (when
  `tables.ducklake` exists), the `*.wal` refusal, `compact_for_publication`,
  and the manifest. A `*.wal` file means a builder still has a database open
  for writing. An edition refused at the survey or at the `*.wal` check is
  left settled with its availability cleared; a rerun after fixing the cause
  redoes both.
- `seal` and `copy_edition` both create the manifest with
  `storage.create_exclusive`: staged, fsynced, hard-linked into place, the
  directory fsynced. A manifest another process created first is never
  replaced; both raise `ManifestError`. `seal` writes the journal entry
  with `replace_durably` and fsyncs the compacted store before its rename
  (GH-335).
- `list_files` and the `files` check skip `storage._manifest.unlisted`
  names: the manifest, its signature, and a staged manifest a crash left.
- Data files are always `remote`. `metadata.duckdb` and `tables.ducklake` default
  to `required`, and other files to `lazy`.
- `copy_edition` and `check_edition` read and write no listed file for a
  manifest `decode_manifest` refuses: an unsafe `files` path or a
  `data_path` outside the product raises `ManifestError` first.
- `copy_edition` skips a `data/` file already present with the same size and
  digest, raises when a copied file does not match, and refuses a destination
  that is already sealed. Every file it copied is fsynced before the manifest
  exists.
- `check_on_open` writes a stamp only after a clean `receive` check, and only
  to a path made of exactly two plain components under the stamps directory.
- A stamp satisfies a full `check_on_open` only when its `checked` lists
  `references`. A `references=False` call accepts either stamp. A full call
  that meets a deferred stamp runs `receive`, and replaces the stamp when that
  finds nothing.
- A stamp records the tiers its check covered, as `tiers`, and satisfies a
  call only when it records every tier in the call's `tiers` (GH-384). A
  stamp without `tiers`, as releases through 0.88 wrote, records every tier. A
  clean `receive` writes the call's tiers and the tiers of the same-manifest
  stamp it replaces; its `checked` is the new report's alone, so a
  `references=False` call that needs more tiers than a full stamp records
  leaves a deferred stamp.
- `settle_lake` never deletes files from `data/`.
- `check_edition`'s `tags` check, at `publish` and `receive`, reports every
  stored language tag `normalize_tag` would change or refuse: a store built
  before GH-280 from a source that sent one.
- `seal` takes a binding's table fingerprint from the previous edition's
  manifest only when the table's uuid, current data file ids and current
  columns in this edition's lake catalog equal those in the previous
  edition's catalog, and neither has a delete file. Every other table is
  fingerprinted by reading its rows. `check_edition(at="publish")` reads
  every row unless given `fingerprints=False`.
- An edition with a lake is refused when a coded column holds a value
  outside its codelist. The survey scans every binding before refusing, and
  stores availability only when nothing is refused.

## Side Effects

- `seal` writes `manifest.json` and calls
  `storage._trim.compact_for_publication`, which rewrites `metadata.duckdb` into a
  fresh file.
- `seal` and `settle_lake` run DuckLake procedures
  (`flush_inlined_data`, `rewrite_data_files`, `merge_adjacent_files`,
  `expire_snapshots`), which write new data files to `data/`.
- `seal` clears per-binding availability in `metadata.duckdb` and, when
  availability is enabled, stores it again.
- `copy_edition` creates directories and copies files with `shutil.copyfile`,
  then copies the detached signature. It fsyncs each copied file, the
  signature included, and each directory it created or wrote into (with the
  directory naming a created one), then creates the manifest last (GH-344).
- `check_on_open` writes the JSON stamp `<stamps>/<product_id>/<edition_id>`
  with `storage._files.replace_durably`, which replaces any stamp there.
- `fetch_edition` makes SDMX REST requests and creates a product directory.
  `verify_remote` and `check_edition(remote=...)` read from object storage.

## Verification

- Run: `just test` (unit tests) and `just check` (lint and typecheck).
- `just ci` includes `bench-bundle-assertions`, which checks the published
  census edition named by `$SDMXLIB_BENCH_BUNDLE`.
