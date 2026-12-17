# sdmxlib test-suite audit

Date: 2026-12-17. Tree: `main` at 40ded75e (v0.98.0). Read-only audit; no repo file was changed.

Sources: `pytest --collect-only` over `tests/unit` (saved at
`/private/tmp/claude-501/s/428936040064/scratchpad/collect.txt`), the full unit
run with `--durations=60` (`/private/tmp/claude-501/s/428936040064/unit-durations.log`),
serial timings of seven large files, a cProfile of one case family, and AST
scans of every `tests/unit/test_*.py`. `tests/EGM.md` does not exist; the rules
applied are CLAUDE.md's "A guard has to stay able to fail", "Differential
properties and the oracles" and "Test style".

## Headline numbers (measured today)

| Metric | Value |
| --- | --- |
| Unit tests collected | 15,532 |
| Distinct unit test functions | 6,035 |
| Parametrized cases among them | 10,353 (67 %) |
| Unit run, xdist on 10 CPUs | 176.66 s wall; 15,428 passed, 94 skipped, 10 xfailed |
| Longest single unit test | 52.82 s (`test_edition_engine.py::test_two_hundred_bundles_...`) |
| Files in `tests/unit` | 477 `test_*.py`, flat, no subdirectories |
| Lines in `tests/unit/test_*.py` | 113,752 |
| of which docstring lines / comment lines | 17,167 (15 %) / 4,214 |
| Unit files under 100 lines / with 3 tests or fewer | 79 / 23 |
| `tests/support` | 36 modules, 11,829 lines; 0 dead modules, 9 dead functions |
| Other tiers (lines) | integration 4,243 (469 tests), bench 4,139, docs 2,701, typing 622, stores 365, fuzz 162 |
| Near-duplicate test bodies (literal-normalised AST) | 105 groups, 230 functions, 34 groups span files |

The count of 15,532 overstates the suite's size. One function supplies 2,579
cases, and the ten most-parametrized files supply about 5,900 cases (38 %).
Most of those cases are cheap exhaustive tables (`test_regular.py`: 714 cases
in 0.5 s; `test_query_edges.py`: 633 in 0.6 s; `test_validation_xml_charset.py`:
267 in 0.6 s). Track distinct functions and CPU time, not collected count.

The suite is in better shape than "accumulated cruft" suggests. Weak `len()`
bounds are rare in `tests/unit`, and most carry a stated floor reason. No
support module is dead. Copy-paste is modest. The removable mass sits in a few
older clusters that later, stronger guards have superseded, plus one
expensive table.

---

## 1. Redundancy

### 1.1 Per-field round-trip tests in the four writer files (superseded) — HIGH value

Evidence. 305 `test_roundtrip_*` cases across
`test_sdmx_ml21_writer.py` (64 cases), `test_sdmx_ml30_writer.py` (157),
`test_sdmx_ml31_writer.py` (27) and `test_sdmx_json_writer.py` (57). Each
case parses a fixture, writes it, parses it again and compares one field
(`test_sdmx_ml21_writer.py:72` `test_roundtrip_codelist_ids`, repeated at
`test_sdmx_ml30_writer.py:140`, `test_sdmx_ml31_writer.py:112`,
`test_sdmx_json_writer.py:84`). The ML21 and ML30 files share 29 test names;
JSON and ML30 share 20.

Three later guards cover the same ground more strongly:
- `test_document_fidelity.py` runs D→model→D over every SDMX-ML fixture under
  `tests/fixtures/sdmx_ml{21,30,31}/` (26 documents). That set includes every
  fixture the ML writer files list (`test_sdmx_ml21_writer.py:27`,
  `test_sdmx_ml30_writer.py:33`).
- `test_roundtrip_property_guard.py` (99 cases) checks every wire-representable
  field per serializer, with `xfail(strict=True)` for known gaps.
- `test_properties_roundtrip.py` (198 cases) states the property over
  generated artefacts.

`test_roundtrip_complete.py` (62 cases, 34 functions, 188 lines of test
bodies) is the same pattern over the `complete` fixtures, ids only.

Estimate. ML files: about 275 lines and 248 cases. `test_roundtrip_complete.py`:
340 lines and 62 cases. JSON: replace 26 functions (180 lines) with one
`test_fixture_round_trips_equal[fixture]` that compares whole messages.
`test_document_fidelity` covers SDMX-ML only.

Risk: low to medium. Before deleting, confirm that `_KNOWN_LOSSY` in
`test_document_fidelity.py` exempts no field that a deleted test asserts.

Recommendation. Delete the ML `test_roundtrip_*` functions and
`test_roundtrip_complete.py`, and collapse the JSON ones into a single
whole-message comparison. Keep the `test_input_fixture_is_xsd_valid`
cases (22), which CLAUDE.md requires.

### 1.2 Storage round trips superseded by `test_roundtrip_derived.py` — HIGH

Evidence. `test_storage_readers_round_trip.py` (11 tests, 436 lines, "Closes
#125") hand-builds 10 artefact types and checks that they survive a
put/get. `test_roundtrip_derived.py:90` `test_every_field_survives_a_store_and_load`
covers every persistable class. It derives the field list from
`attrs.fields()`, uses sentinels that differ from each field's default, and has
an empty known-loss table. Its own docstring says it exists because the
hand-written round trips missed three bugs.

Estimate: −11 tests, −436 lines. Risk: low. The 5 classes that
`test_roundtrip_derived` skips (`AgencyScheme`, `DataProviderScheme`,
`DataConsumerScheme`, `MetadataProviderScheme`, `MetadataSet`) need a check
first. `test_storage_readers_round_trip` covers `AgencyScheme` and
`DataProviderScheme`. Keep those two cases, or give the sentinel builder a
fixed-id override and delete the whole file.

### 1.3 `test_serializer_field_roundtrips.py` — MEDIUM

8 tests, 241 lines. Each test pins one #159 Table-A asymmetry.
`test_roundtrip_property_guard.py` was written for #159 as the generic form.
Check each pin against the guard's field list. Where the guard asserts the
field for that serializer, delete the pin. Keep
`test_ml21_measure_dimension_round_trips_and_is_xsd_valid`, which adds an XSD
check. Estimate: −5 to −7 tests, about −180 lines. Risk: low.

### 1.4 `test_ml3_writer_parity.py` — MEDIUM

55 tests, 542 lines. It compares the 3.0 and 3.1 writers' emitted vocabulary.
`formats/sdmx_ml31/writer.py` is now a 3-flag binding of the shared
`V3Writer` (the whole `sdmx_ml31` package is 115 lines).
`test_ml3_fork_drift.py` already asserts that both bindings share the class.
A difference can now come only from the three `V3_1` generation flags. Every
other comparison holds by construction, which is the failure CLAUDE.md
"A comparison needs a discrimination check" describes.

Recommendation. Keep `test_the_fixture_is_rich_enough_to_discriminate`,
`test_an_availability_constraint_is_annotated_in_3_1_alone` and one test per
generation flag. Move the 30-marker annotation sweep
(`test_each_annotation_reaches_both_documents`) to run against one version,
because the code is shared. Estimate: about −40 tests, about −300 lines.
Risk: low. The same reasoning applies to the 3.0/3.1 tests in
`test_sdmx_ml31_writer.py` (43 cases), which mostly repeat ML30 checks.

### 1.5 `test_local_registry.py` repeats `test_parse_with_registry.py` — MEDIUM

`test_local_registry.py` (17 tests) is about `sl.read` and
`RestRegistry.load`, and contains no `LocalRegistry` test. Its
`test_read_with_registry_populates_artefacts` (:49) and
`test_read_multiple_files_cross_resolves_refs` (:66) repeat
`test_parse_with_registry.py:110` and `:78`. Its `test_read_is_exported_from_sl`
(:107) and `test_read_in_all` (:112) repeat `test_public_surface.py`.

Recommendation. Merge both files into one `test_read_with_registry.py` and
drop the two export checks. Estimate: about −8 tests, about −120 lines.
Risk: low.

### 1.6 Coercion tests in `test_domain_model.py` repeat the reflective walks — LOW to MEDIUM

`test_domain_model.py` has 20 `*_coerced*` tests and 15 `*_construction`
tests. 7 `*_urn_coerced_to_ref` tests (for example
`test_dimension_representation_urn_coerced_to_ref`) repeat
`test_ref_fields.py:79` `test_every_ref_field_refuses_urn_text_and_converts_an_urn`,
which walks every `Ref` field. The `add`/`drop` tests run for 5 scheme types
(concept, category, agency, data provider, DSD), and each scheme has its own
copy-pasted body.

Recommendation. Delete the 7 urn-coercion tests and parametrize add/drop over
the scheme types. Estimate: −7 tests, and about 20 functions become 4
parametrized ones (about −150 lines). Risk: low.

### 1.7 Copy-paste bodies (literal-normalised AST)

105 groups, 230 test functions whose bodies differ only by literals. Within a
group, 125 functions could become parametrize cases. 34 groups span files. The
largest groups have 3 or 4 members, for example `test_query_raw.py:242–277`
(4 refusal tests), `test_rest_registry.py:225–260` (6 URL tests),
`test_urn.py:165–176` and `test_sdmx_csv_reader.py:24–34`.
`test_attribute_census.py:159` and `test_element_census.py:241` have identical
bodies. Converting them saves lines without dropping assertions. This is
cleanup, not a priority: about −400 lines, zero risk.

### 1.8 Local factories

Test files define 44 `_codelist`, 37 `_dsd`, 23 `_message` and 15 `_constraint`
helpers. All 44 `_codelist` bodies are distinct, and so are 35 of the 37 `_dsd`
bodies. Each is tailored to its file, so there is little to deduplicate.
`tests/support/factories.py` has 11 helpers. A keyword-driven
`factories.codelist(codes=..., parents=...)` would absorb most of the
`_codelist` copies. Value: medium. Do it file by file while moving files
(§5), not as a project of its own.

### 1.9 Clusters by subject (for merging and layout)

| Cluster | Files | Tests | Lines |
| --- | ---: | ---: | ---: |
| `test_query_*` | 64 | 2,460 | 20,024 |
| `test_sdmx_json_*` + `test_json_*` | 29 | 3,128 | 7,042 |
| `test_edition_*` | 23 | 317 | 4,739 |
| `test_migration_*` | 15 | 212 | 2,743 |
| `test_metadata*` | 14 | 179 | 2,781 |
| `test_rest*` | 13 | 212 | 2,857 |
| `test_storage_*` + `test_store_*` | 18 | 308 | 5,330 |
| `test_properties_*` | 9 | 287 | 3,584 |
| `*_mutant_gaps*` | 9 | 220 | 2,714 |
| `*roundtrip*` / `*round_trip*` | 7 | 417 | 3,235 |
| `*conformance*` | 6 | 614 | 2,367 |
| `test_sdmx_ml*` | 8 | 426 | 2,327 |
| `*census*` | 5 | 112 | 1,509 |

Merge candidates beyond §1.1–1.5:
- The 9 `*_mutant_gaps.py` files are named after how a defect was found.
  Their tests belong in each subject's file (ML21 reader, V3 writer, JSON
  ingest and so on). `test_ml21_reader_mutant_gaps.py`'s docstring names the
  root cause: `tests/support/maximal.py` holds default values, so a reader that
  ignored the document passed. Moving `maximal` to non-default sentinels, as
  `tests/support/sentinels.py` does for storage, would let the generic reader
  tests kill these mutants and retire many of the 220 tests. That is a
  project, so record it as a follow-up.
- `test_sdmx_json_data_v1_writer.py` and `test_sdmx_json_data_v2_writer.py`
  (7 + 7 tests), and `test_sdmx_csv_reader.py`/`_writer.py`, are small pairs
  that can each become one file.

## 2. Low-value tests

| Kind | Count | Evidence | Recommendation |
| --- | ---: | --- | --- |
| Protocol `isinstance` checks (pyrefly checks these statically) | ~8 | `test_registry_protocol.py:28,33`, `test_codelist_like.py:99`, `test_registry_lifecycle.py:94`, `test_registry_expect.py:130`, `test_rest_registry.py:22` | Delete. A `runtime_checkable` check sees only attribute names, and `just typecheck` proves conformance. |
| `test_write_returns_bytes` / `test_serialize_entrypoint` single-`isinstance` | 41 single-`isinstance` tests in total | `test_sdmx_ml30_writer.py:59,82`, `test_sdmx_ml31_writer.py:41` | Delete the type-only ones: every round-trip test already consumes the bytes. |
| "is exported" tests outside `test_public_surface` | 6 | `test_local_registry.py:107,112`, `test_refuse_per_artefact.py:184`, `test_check_serialisable_public.py:15`, `test_version_ordering.py:366` | Delete. `test_public_surface` and `test_runtime_annotations` cover exports. |
| Constructor echo (build with literal, assert same literal) | 5 | `test_domain_model.py:153,878`, `test_hierarchy.py:213`, `test_metadata_structure.py:71`, `test_phase_f_drift_browse.py:69` | Delete. |
| `hasattr` asserts | 62 | heaviest in `test_query_str.py` (7) | Review. Many are absence checks ("this verb does not exist"), which are legitimate API pins. |
| `*_repr` tests | 75 | | Keep. In a REPL/Jupyter library, repr is user-facing. |
| Tool tests that repeat `just check` steps | 2 (≈8 s CPU) | `test_count_any.py:137` repeats `just check-any`; `test_check_indexes.py:119` repeats `just check-indexes` | Keep. Their docstrings say the duplication is deliberate, and they cost little. |

Total removable here: about 60 tests and about 400 lines, all low risk.

## 3. Weak guards (CLAUDE.md "A guard has to stay able to fail")

### 3.1 Bounds where the exact value is knowable (rule 1)

`tests/unit` has 33 `len(...) >/>= N` asserts. 9 carry a written floor
reason ("discovery floor", "a floor: … come and go"), which rule 1 allows. The
following read **vendored, fixed inputs**, so the exact count is knowable and
the bound is a defect under rule 1:

- `test_xsd_conformance.py:193–195, 353–354, 682–683` (7 bounds over vendored
  XSD facts: `> 20`, `> 15`, `> 10`, `> 100`, `> 15`, `> 40`, `> 15`)
- `test_xsd_unique_constraints.py:136, 138` (`> 50`, `>= 5`)
- `test_item_urn_classes.py:109, 113` (`> 50` over vendored schemas)
- `test_refshape_agrees_with_reflection.py:421` (`> 40` classes)
- `test_ref_fields.py:148` (`>= 30` over `maximal`)
- `test_ml3_writer_parity.py:455` (`> 25`)
- `test_document_fidelity.py:128` (`> 15`; the corpus is 26 today)
- `test_sdmx_ml30_reader.py:230` (`len(list(dsd.dimensions)) > 0`)
- `test_query_select.py:576, 780`, `test_sdmx_json_data_readers.py:192, 204`
  (`height > 0` over fixed fixtures)

The integration tier has 28 `assert len(x) >= 1` over cassette-replayed
responses (`test_sdmx_live.py` 9, `test_local_registry_live.py` 7,
`test_sdmx_json_live.py` 6, `test_sdmx_ml30_live.py` 6). Replays are
deterministic, so these should assert the recorded counts.

Recommendation: replace about 50 bounds with exact values. This adds no
tests and changes no lines. Risk: none, except that re-recording a cassette
will need the counts updated.

### 3.2 Bare non-empty truthiness

18 `assert msg.codelists`-style asserts, most of them fixture preconditions
(`test_local_registry.py` ×6, `test_parse_with_registry.py:33,107`,
`test_formats_sdmx_ml21.py:34,39`). Make them exact (`== [...]`) when they
touch §1.5.

### 3.3 The hierarchy oracle lost its predicate-kind count (rule 3 of the oracles)

CLAUDE.md says both `test_properties_query_code.py` and
`test_properties_query_hcode.py` carry `test_every_predicate_kind_is_covered`.
Only the code file does (`test_properties_query_code.py:312`). The hcode file
has none. Consistent with that, these oracle functions have **no caller
anywhere**:

- `tests/support/hierarchy_oracle.py:418` `level_match`, `:423` `level_is_null`,
  `:428` `code_eq`, `:435` `code_match`, `:440` `code_is_null`
- `tests/support/oracle.py:531` `in_hierarchy`, `:556` `is_descendant_of_in_hierarchy`
- `tests/support/strategies.py:446` `codelist_with_hierarchy` (about 76 lines).
  CLAUDE.md cites it as the strategy that makes node ids differ from code ids,
  but nothing uses it.

Either the hierarchy DSL still exposes `level.contains`, `level.is_null()` and
`code ==`/`contains`/`is_null()` with no differential property, or those
predicates went away in 3f1037ff ("retire CodeQuery and HierarchyNodeQuery")
and the oracle and CLAUDE.md are stale. Check `q.hcode`'s surface. Then add
the missing properties and the coverage count, or delete the dead oracle
functions and the strategy and fix CLAUDE.md. Either way it is a small,
high-value fix.

Other dead support helpers: `tests/support/inventory.py:108` `leaf_of`.
`sql_corpus.py`'s five `*_cases` functions are called only through one
in-module aggregator, so they are not dead.

### 3.4 Silent skips on static fixtures

`test_local_registry.py:71,75,90,94,122,130` and
`test_parse_with_registry.py:66,86,90,123` call `pytest.skip("no Codelist in
minimal.xml fixture")`. The fixtures are static and none of these skips fires
today. If a fixture lost its content, each would skip and the suite would stay
green. Replace each with an assert. 10 sites.

## 4. Cost

### 4.1 Slowest tests (from the durations log)

| Test | Time | Note |
| --- | ---: | --- |
| `test_edition_engine.py:39` two hundred bundles | 52.82 s | Publishes 200 bundles. It is the long pole of a 177 s run. |
| `test_mutmut_forksafe.py` (module fixture setup) | 10.30 s | subprocess probe |
| `test_references_sql.py:209` `test_the_corpus_has_findings_to_disagree_on` | 10.08 s | Recomputes `_compare` results that the 259-case differential also computes. |
| `test_query_canonical_form.py:340` hash randomisation | 7.85 s | subprocess; deliberate |
| `test_concurrent_reads.py` (2 tests) | 7.33 + 4.27 s | `serial` marker |
| `test_fuzz_readers.py` (2 tests) | 6.49 + 2.66 s | |
| `test_cross_version_fidelity.py` ECB cases (4) | ≈4.0–4.5 s each | large ECB fixtures |
| `test_document_fidelity.py` ECB cases (2) | ≈4.0–4.2 s each | |

Recommendations:
- **Edition engine test.** Find out what 200 is for. If it is the number at
  which an ATTACH limit or catalog leak would show, record that in the test
  and mark it `slow`. If it is arbitrary, 20 bundles show per-engine isolation
  equally well (−45 s CPU). The `_published` publishes are probably the cost:
  build one bundle and copy it 199 times with differing observation counts, or
  publish once and vary only the data file.
- **`test_the_corpus_has_findings_to_disagree_on`.** Cache `_compare` per
  (store, action), for example with `functools.cache` on a module helper, so
  the discrimination check reads the results the differential already
  computed (about −10 s CPU). Its rule-2 role stays.

### 4.2 The 2,579-case JSON table: 65 s CPU, 93 % spent in jsonschema

Measured serially: `test_json_read_assumptions.py` takes 64.8 s for 2,593
cases. The other large tables take 0.5–8 s. A cProfile of 50 cases puts
3.34 s of 3.62 s (92 %) in `_required(shape)` → `is_valid_sdmx_json`, which
validates the **whole** maximal document once per removed key. The parse
itself is about 5 %.

Recommendation. Keep the exhaustive walk: it is deliberate, and
`test_the_walk_reaches_every_shape` pins it at 2,579. Answer "is this key
required" from the schema rather than by revalidating the document. Either
validate only the enclosing artefact against its sub-schema (`$ref` to the
artefact definition), or memoise `_required` per (parent shape, key), since
many shapes share a schema node. Expected: about 65 s → under 10 s CPU, about
5–6 s less wall time at 10 workers, and no tests lost. Risk: low. Keep
whole-document validation once in `test_the_maximal_message_reads_back_whole`.

### 4.3 Function-scoped registries

50 files define a fixture named `reg` and 12 one named `registry`. About 60
files build the registry per test with no `scope=`. Those files hold about
1,087 tests. An empty `sl.LocalRegistry(":memory:")` costs 54 ms to open and
close (measured over 20 opens), before any `put`. That is at least 59 CPU-s,
about 6 s wall. Most `test_query_*` files only read their registry.

Recommendation. Make `reg` module-scoped in the read-only query files
(`test_query_*`, about 35 files). A test that writes keeps a function-scoped
fixture. Guard with a count, as CLAUDE.md requires: add one test that asserts
a module's fixture opens a single connection. Risk: medium, because a test
that mutates a shared registry leaks state. Convert one file at a time and
run it with `-p randomly`.

### 4.4 Hypothesis settings

`tests/conftest.py:96–108` sets `dev`/`ci` to 100 examples and `deep` to
2,000. Eleven property files then divide it again
(`max(5, max_examples // 5)` gives 20 examples; `test_properties_roundtrip.py:108`
uses `// 10`, which gives 10). The unit tier therefore runs most properties at
10–20 examples. CLAUDE.md says "Hypothesis explores at full width", which is
not what the code does. This is not cruft, and the reduction is probably
deliberate given the DuckDB cost per example. CLAUDE.md should state the
divisor, or the divisor should go. 117 `@given` tests in 22 files.

### 4.5 Parametrize sets that skip most of their cases

`test_refshape_agrees_with_reflection.py:183` generates 116 cases and skips 74
at run time ("cannot be default-constructed; covered by the populated graph").
That is 74 of the suite's 94 skips. Filter the class list at parametrize time.
Then `-rs` shows only real skips, and rule 1 can count the remaining 42.

## 5. Structure

### 5.1 `tests/unit` is flat

All 477 files sit in one directory. Prefixes already encode the packages. The
proposed layout mirrors `src/sdmxlib/`:

```
tests/unit/
  model/          domain_model, codelist_*, hierarchy, ref_*, urn*, istring*, version_*, validation*, collections* …
  formats/
    sdmx_ml/      sdmx_ml21*, sdmx_ml30*, ml3_*, ml21_*, v3_*, formats_sdmx_ml21, xsd_*, read_assumptions, read_losses
    sdmx_json/    sdmx_json_* (21), json_* (8)
    sdmx_csv/     sdmx_csv_*
    (shared)      wire_conformance_*, roundtrip_*, properties_roundtrip, document_fidelity, cross_version_fidelity, gaps
  storage/        storage_*, store_*, references_sql
  local/          local_registry*, registry_*, edition_engine, concurrent_reads
  edition/        edition_*
  query/          query_* (64), properties_query_*, sql_ast_*, oracle_*
  api/            rest*, query_rest_*, federated*
  migration/      migration_*
  inventory/      inventory_*
  repo/           check_docstrings, check_indexes, check_prose, count_any, mkdocs_issue_links,
                  rendered_docstrings, public_surface, runtime_annotations, script_arguments,
                  suite_is_relocatable, mutmut_*, sweep, compete_report, return_widening, closed_world
```

Move by `git mv` in one PR per package so that blame follows the files. Check
three things first. `tests/unit/conftest.py` fixtures must stay reachable
(conftest applies to subdirectories). `just mutate` scope and
`pyproject.toml`'s `only_mutate`/`mutate_only_covered_lines` must not use
`tests/unit/test_*.py` globs. `test_suite_is_relocatable.py` exists to keep
moves safe, so run it after each move. Add `__init__.py` per directory, or set
`--import-mode=importlib`, because the basenames must stay unique.

The 16 repo-tooling test files (358 tests, 3,487 lines) test `tools/` and the
repository rather than `sdmxlib`. They belong in `tests/unit/repo/` or a
sibling `tests/tools/`.

### 5.2 Fragmentation

79 files are under 100 lines and 23 hold 3 tests or fewer. Many are
single-issue files (for example `test_sdmx_ml30_level_coding_format.py`, 1
test; `test_sdmx_ml21_concept_role_contacts.py`, 2). When moving files under
§5.1, fold each into its subject's file. Target: under 300 files.

### 5.3 Docstrings carry history

17,167 docstring lines (15 % of the unit tree) and 4,214 comment lines. 89
files tell how a defect was found ("milestone", "used to", "resolved itself",
"was found"). See `test_public_surface.py:1–40`, `test_ml3_writer_parity.py:1–25`
and `test_field_converters.py:1–25`. CLAUDE.md's "Living text states current
behaviour" (GH-85) applies to comments and docstrings. Test docstrings may
cite the issue that a test pins. Trim module docstrings to: what the file
guards, why the mechanism is shaped as it is, and the issue. Ten module
docstrings run over 40 lines. Estimated −3,000 to −5,000 lines, zero
behavioural risk. This is the cheapest large reduction available.

### 5.4 `tests/support`

36 modules, every one imported at least once, so none is dead. Heaviest:
`strategies.py` 1,552 lines, `maximal.py` 1,540, `im_rules.py` 1,073 (one
user). Dead functions are listed in §3.3 (8 oracle/strategy functions, plus
`inventory.leaf_of`), about 200 lines. `factories.py` is imported 144 times but
has only 11 helpers, while test files define 44 `_codelist` and 37 `_dsd`
factories of their own (§1.8).

## 6. Skips and xfails

Unit run: **94 skipped, 10 xfailed.** All of them come from these files:

| Source | Count | Justified? |
| --- | ---: | --- |
| `test_refshape_agrees_with_reflection.py:183` (class cannot be default-constructed) | 74 | The reason holds, but the mechanism is wrong. Filter at collection (§4.5). |
| `test_properties_roundtrip.py:1038,1040,1059` (wire cannot carry the field; nothing drawn; 2 empty parameter sets) | 11 | Partly. The two "got empty parameter set" skips are parametrize lists that have gone empty. Delete them or assert that they are empty on purpose. |
| `test_roundtrip_derived.py:99` (`CANNOT_BUILD`: 4 fixed-id schemes and `MetadataSet`) | 5 | Yes, with reasons. The fixed-id schemes could get a sentinel override (§1.2). |
| `test_id_charset.py:198` (dedicated test elsewhere) | 2 | Yes. Better to filter at collection. |
| `test_json_meta_schema.py:52`, `test_data_format.py:28` (`importorskip` pysdmx, `bench-compete` group) | 2 | Not as wired. `just ci` never installs `bench-compete`, so both tests **never run in the gate**. Move them to `tests/bench` (compete), or accept them as documentation. |
| xfail(strict) in `test_roundtrip_property_guard.py` (3, "by design") | 3 | Yes. These are declared format gaps. A permanent by-design gap reads better as an exclusion than as an xfail. |
| xfail(strict) in `test_read_losses.py:145` (7 declared losses, #448) | 7 | Yes, while #448 is open. |

Static sites that fire 0 times today and would silently skip if a fixture
changed: 10 (§3.4). `test_sweep.py` and `test_compete_report.py`
`importorskip` the `bench` package, which is always present in the repo, so
those calls are no-ops. `test_xdist_worker_titles.py` skips off Darwin
(correct).

Integration and bench tiers: 37 further `skip`/`importorskip` sites, mostly
bundle-absent and FMR-absent skips that `-rs` reports on their own line, as
CLAUDE.md requires.

---

## Summary of removable work

| # | Change | Tests | Lines | Risk |
| --- | --- | ---: | ---: | --- |
| 1.1 | Drop per-field writer round trips and `test_roundtrip_complete` | −310 cases | −800 | low–med |
| 1.2 | Drop `test_storage_readers_round_trip.py` (keep 2 fixed-id cases) | −9 | −380 | low |
| 1.3 | Prune `test_serializer_field_roundtrips.py` | −6 | −180 | low |
| 1.4 | Shrink `test_ml3_writer_parity.py` to flag-specific checks | −40 | −300 | low |
| 1.5 | Merge `test_local_registry.py` into `test_parse_with_registry.py` | −8 | −120 | low |
| 1.6 | Domain-model coercion and add/drop parametrize | −7 | −150 | low |
| 1.7 | Parametrize copy-paste groups | 0 (merged) | −400 | none |
| 2 | Delete protocol, `isinstance`, export and echo trivia | −60 | −400 | low |
| 3.3 | Dead oracle and strategy helpers (or add the missing properties) | 0 | −200 | none |
| 4.5 | Filter refshape skips at collection | −74 skips | 0 | none |
| 5.3 | Trim history from docstrings | 0 | −3,000 to −5,000 | none |
| | **Total** | **about −440 tests** (plus 74 skip cases) | **about −6,000 to −8,000** | |

Speed changes, none of which loses a test: JSON table −55 CPU-s, edition
engine up to −45 s, references discrimination −10 s, module-scoped registries
about −59 CPU-s. Together that is about −170 CPU-s of an estimated 1,000–1,500,
and it removes the 53 s long pole, which should cut unit wall time from
177 s to roughly 120–135 s.

## Metrics for a milestone (values measured today)

| Metric | Today | Suggested target |
| --- | ---: | ---: |
| Unit test cases collected | 15,532 | not a target (tables inflate it) |
| Distinct unit test functions | 6,035 | ≈5,700 |
| Unit wall time, `-n auto`, 10 CPUs | 176.66 s | ≤130 s |
| Longest single unit test | 52.82 s | ≤10 s |
| CPU time of `test_json_read_assumptions.py` (serial) | 64.8 s | ≤10 s |
| Lines in `tests/unit/test_*.py` | 113,752 | ≤106,000 |
| Docstring lines in `tests/unit` | 17,167 | ≤13,000 |
| Files directly in `tests/unit` | 477 | 0 (all in package subdirectories), under 300 total |
| Unit files with ≤3 tests | 23 | ≤5 |
| Unit skips at run time | 94 | ≤20 |
| Runtime-skip sites guarding static fixtures | 10 | 0 |
| `len()` bounds over fixed inputs (unit + integration) | ~50 | 0 |
| Literal-only near-duplicate groups | 105 (230 funcs) | ≤30 |
| Uncalled `tests/support` functions | 9 | 0 |
| Function-scoped `reg`/`registry` fixtures in read-only query files | ~35 files | 0 |
| Gate-invisible tests (`importorskip` of an optional group) | 2 | 0 |
