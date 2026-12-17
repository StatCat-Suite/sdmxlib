# Quality pass: tests, suppressions, layout and API surface

**Status:** draft for EGM review. No code has changed.
**Date:** 2026-12-17, against `main` at 40ded75e (v0.98.0).
**Evidence:** five audit reports in
[`evidence/quality-audit-2026-12-17/`](evidence/quality-audit-2026-12-17/README.md),
each with file:line evidence for the claims below.

## Problem

sdmxlib has grown to 101,700 lines in `src/` and 138,200 in `tests/` over
months of agent-written changes, each green under `just ci`. The gate
checks each change against the rules in CLAUDE.md. It does not check the
tree as a whole for duplication, for surfaces that answer the same
question twice, or for exceptions whose reason has expired. A five-part
audit of the whole tree measured the following.

- **Tests.** 15,532 unit cases from 6,035 test functions, in 477 files in
  one flat directory. The unit tier takes 177 s on 10 workers, and one test
  takes 52.8 s of that. About 440 tests and 6,000 to 8,000 lines repeat
  what stronger, later guards already check. The hierarchy oracle has lost
  the predicate-kind count CLAUDE.md says it has, and 7 oracle functions and
  the `codelist_with_hierarchy` strategy have no caller.
- **Suppressions.** 49 suppression comments in `src/`, none dead. 30 of them
  go away with a code change, and 19 carry no written reason. The six
  TEMPORARY pyrefly subtractions hide 9,288 findings, and every one of their
  counts has risen since it was recorded. `tools/` sits outside both linters
  and holds 81 ruff findings and 5 pyrefly errors.
- **Layout.** No module-level import cycle, and the stated layering holds.
  Deferred imports hide three subpackage cycles (`model`/`_facets`,
  `storage`/`query`, `local`/`builders`). 16 hand-written modules exceed
  1,500 lines; four of them hold several concerns. 19 clone clusters
  duplicate about 726 lines. 9 symbols, 1 module and 6 constants are dead.
- **Consistency.** 31 exception classes with no common base, on four builtin
  bases. Docstrings carry 2,601 issue references (969 in `src/`, 1,502
  in `tests/`) and comments 1,588 (918 in `src/`). Two SQL placeholder
  styles (249 `?`, 22 `$name`).
  Four statements quote a path into SQL by hand. Five runtime caches are
  missing from `caching.md`. 26 RST `::` literal blocks pass
  `check_docstrings`.
- **Public API.** 262 names in `sl.*` and 117 public module paths, which the
  siblings import from directly. A component's enumeration is reachable 9
  ways. An agency id has 3 spellings. `get` has 4 signatures across the six
  registries. The `DataStore` protocol has drifted from both of its
  implementations, and `LocalRegistry` does not satisfy it.

## Goals

- Every finding below is fixed, recorded as justified with its reason, or
  turned down by the maintainer with the reason recorded.
- The metrics in [Metrics](#metrics) are measured by one script and reach
  their targets.
- Each kind of finding gets a guard that fails when it comes back, so the
  milestone's numbers hold after it closes.
- The public API offers one spelling for each operation, and the siblings
  move to it in one release.

## Non-goals

- **New behaviour.** The pass changes no SDMX semantics. A defect found on
  the way that changes behaviour gets its own issue.
- **Performance work.** Test-suite cost is in scope, because it slows every
  change. Library performance is not.
- **Rewriting cohesive large modules.** `query/_expr.py`, `query/accessors.py`,
  `query/_compile.py`, the generated `_allowed_children.py`,
  `_structure_dto.py` and `gaps.py` are large and cohesive. They stay as
  they are.
- **Coverage gaps the audit did not look for.** The audit measured cruft.
  Missing tests are %4's subject.
- **Changing the siblings.** statcatlib and sdmxlib-rest have their own
  maintainers. Each break this pass makes is filed on their tracker with the
  move written out.

## Method

Five read-only agents each audited one dimension and wrote a report with
file:line evidence. Five claims were re-checked by hand before this
document was written:

- `formats/_index.py` is imported by nothing.
- 32 lines in `src/` end in an RST `::` marker that `tools/check_docstrings.py`
  does not match.
- `storage/_trim.py:115` interpolates a path into `ATTACH` with no quote
  escaping.
- `test_properties_query_hcode.py` has no `test_every_predicate_kind_is_covered`,
  and `codelist_with_hierarchy` is defined and never called.
- `DataStore.write_observations` takes `lake_alias`, and
  `LocalRegistry.write_observations` takes `sorted_by`, `keys` and a
  `merge` mode instead.

One recommendation was corrected. The tests report proposed cutting
`test_ml3_writer_parity.py` because the 3.0 and 3.1 writers are one shared
class. That file also carries the discrimination check CLAUDE.md's guard
rule 2 requires, which asserts each shared class carries the
implementation. Workstream 5 keeps that check and the per-flag tests, and
cuts the per-function comparisons.

The remaining figures are the agents' measurements. The review should treat
any figure it relies on as a claim to re-measure; the metrics script in
Workstream 0 re-measures each one before its issue starts.

## Design

The pass runs as eight workstreams. Workstreams 0 and 1 come first. Of the
rest, only Workstream 7 changes the public API, so it ships in one release
of its own.

### Workstream 0: the metrics script

`tools/quality_metrics.py` computes every metric in [Metrics](#metrics) and
prints a table. `just quality` runs it. The milestone's description holds
the baseline the script printed at the start, and each issue's PR quotes
the rows it moved.

Metrics that can only fall become ratchets in `just check`, the way
`tools/any_baseline.txt` works today: a baseline file per metric, which
fails when the count rises and fails when it falls without `--write`. The
ratchets cover:

- `src/` suppression comments, by kind;
- findings under each TEMPORARY pyrefly rule;
- `cast(` calls;
- `getattr(..., None)` with an unannotated receiver;
- bare `#N` references in public docstrings;
- names in `sl.__all__`.

Wall time and test counts vary by machine, so the script reports them and
no ratchet reads them.

### Workstream 1: defects the audit found

Each is a bug or a false statement in living text, and each is small.

| # | Defect | Fix |
|---|---|---|
| 1.1 | `DataStore` protocol has drifted from `DuckDBDataStore` and `LocalRegistry`; the root `EGM.md` documents the stale signature | Decision D6 settles drop or realign; a realigned protocol gets a conformance test |
| 1.2 | `storage/_trim.py:115, 122, 129` and `local/registry.py:812` quote paths into SQL by hand; `_trim.py` escapes nothing | Bind the path as a parameter where DuckDB accepts one; elsewhere use `local/object_store.sql_literal` |
| 1.3 | `storage/writers.py:207` warns with `RuntimeWarning`, which escapes `simplefilter("error", sl.SdmxWarning)` | Warn with an `SdmxWarning` subclass and `skip_file_prefixes`, as `_invariants.py` does |
| 1.4 | `check_docstrings` misses prose `::` literal blocks (26 sites) | Extend the first arm to any line ending in `::`; add the sabotage case to `test_check_docstrings.py`; fix the 26 sites |
| 1.5 | The hierarchy oracle has no predicate-kind count; 7 oracle functions and `codelist_with_hierarchy` are uncalled; CLAUDE.md describes both as present | Check `q.hcode`'s predicates. Add the missing properties and the count, or delete the dead helpers and correct CLAUDE.md |
| 1.6 | 10 `pytest.skip` calls guard static fixtures, so a fixture that lost its content would pass silently | Replace each with an assertion |
| 1.7 | Two pysdmx tests `importorskip` a group `just ci` never installs | Install the group in the gate, or move the tests to the tier that has it |
| 1.8 | `caching.md` omits 5 caches and calls `_settled` lock-free, which it no longer is | Correct the table |
| 1.9 | `tools/` is outside `just lint` and `just typecheck` | Add it, fix the 81 + 5 findings |

### Workstream 2: dead code and stale structure

Delete `formats/_index.py` and its `formats/EGM.md` line, the 9 dead
symbols, the 6 namespace constants, the empty `_UNWRITABLE` table with its
no-op check, the redundant import at `api/registry.py:729`, and four stale
section comments (`local/registry.py`'s "Add", "Mutations", "Bulk";
`storage/lazy.py:1337`). `tests/support/im_rules.py` loses its `_check_id`
entry in the same change. The full list with evidence is
[layout.md §4](evidence/quality-audit-2026-12-17/layout.md).

Guard: `vulture` at 80 % confidence over `src` in `just check`, with an
allow-list for names reached through `sl.*`, `__class_getitem__` and the
render API. The allow-list starts with the false positives the audit
rejected.

### Workstream 3: suppressions and checker configuration

The code changes come first, because each one removes a suppression with no
configuration change.

- **Function-level imports (16 to 2).** 14 of the 16 `PLC0415` imports
  hoist to module level once Workstream 4 breaks the `storage`/`query`
  cycle. The audit hoisted all 14 in a copy, and every module still
  imported. Two real cycles stay: `model/urn.py:245` and the
  `local`/`builders` edge, which Workstream 4 removes.
- **DSL `__eq__`/`__ne__` (10 to 2).** All ten `bad-override` suppressions
  are expression classes whose `==` builds a predicate, as polars and
  SQLAlchemy do. A generic `Operators[P]` mixin in `model/` holds the
  two overrides and the reason once, and each class implements `_compare`.
  The audit checked this under `preset = "all"`: no errors, and
  `assert_type(c == 1, Pred[int])` holds.
- **Expired reasons.** `Ref`'s UP046 cites basedpyright, retired in #425;
  `class Ref[T_co]` checks clean. `SdmxUrn`'s UP046 is still needed (148
  errors without it), and its comment drops the basedpyright wording.
- **Five one-line fixes.** `attrs.fields(cls)` for `missing-attribute`,
  `__hash__: ClassVar[None]` for `implicit-any-attribute`, `registry.dsd()`
  for the two TRY004 sites that duplicate it, a keyword-only flag for
  FBT001, a one-line summary for D205.
- **Written reasons for the 19 that lack one.**

The configuration changes need the maintainer's approval under CLAUDE.md's
protected-files rule. This design is that request; decision D1 asks for it.

- Remove the ruff ignores that measure 0 (`FA`, `TD`, `FIX`, `ISC001`, the
  `__init__.py` per-file entry) and the one-site `builders/**` S608 entry
  in favour of a line suppression.
- Re-measure and date every count in both files' comments: 7 are stale.
- Put the six TEMPORARY pyrefly rules behind the Workstream 0 ratchet, so
  their counts can only fall.
- Convert the 23 `# type: ignore[...]` in `tests/` to
  `# pyrefly: ignore[kind]`, or remove them by fixing the code.

Target: `src/` from 49 to 19 suppressions, every one with a reason.

### Workstream 4: layout

**Cycles.**

- Move `_facets.py` and `_facet_types.xsd` into `model/`.
- Declare `query -> storage` as the direction. Move `query/_edges.py` into
  `storage/`, stop `storage/__init__.py` importing `lazy` eagerly, and move
  `storage/lazy.py` into `local/`, where its one consumer lives.
- Give `builders` a registry protocol (`SupportsDsd` or the existing
  `RegistryReader`) so it stops importing `local.registry`.
- Give the 17 private names that cross subpackage boundaries plain names in
  private modules, per rule 4 of the public/private barrier.

Guard: a test that builds the subpackage import graph, deferred imports
included, and asserts it is acyclic in the declared order.

**Splits.** Only the four low-cohesion modules split:

| Module | Lines | Split |
|---|---:|---|
| `model/validation.py` | 4,162 | Per-wire-format serialisability (about 1,770 lines) to `formats/serialisable.py` beside `gaps.py`; reference checks to `model/_references.py`; advisories to `model/_advisories.py`. `model/` then holds IM rules only. |
| `local/registry.py` | 3,254 | `EditionRegistry` (1,960 lines, 79 methods): caches to `local/_caches.py`, ref resolution to `local/_resolution.py`, the data plane to `local/_data_plane.py` |
| `formats/sdmx_ml/_common.py` | 2,723 | `ReaderHelpers` and `WriterHelpers` into one module each; shared constants and flag helpers stay |
| `query/query.py` | 2,605 | `Select`, `Grouped`, `Page`, `Resolver` to `query/_select.py` |

Moving `model/convert.py` to `formats/` takes `model/`'s `Any` count from
14 to about 5, which brings CLAUDE.md's "no `Any` in `sdmxlib.model`" close
to true. Decision D7 asks whether `to_dict`/`from_dict` stay public at all.

**Duplication.** Four table-driven helpers remove about 850 lines:

- `_structure_ingest.spine_kwargs`, the JSON reader's counterpart of
  `storage/readers._spine_kwargs`, which exists because hand-written spine
  arguments caused #320. `valid_to=` is written by hand 37 times today.
- One `_put_org_scheme` / `_read_org_scheme` / scheme-map writer in
  `storage/`, keyed by a spec table, in place of 15 per-type copies.
- One streaming core for the SDMX-JSON 1.0 and 2.0 data writers, whose
  docstrings have already drifted apart.
- One `descendants_map` in `model/_tree.py` in place of three.

### Workstream 5: tests

**Remove what stronger guards cover** (about 440 tests). Each deletion PR
names the guard that covers what it deletes:

- 305 per-field `test_roundtrip_*` cases in the four writer files, and
  `test_roundtrip_complete.py`. `test_document_fidelity`,
  `test_roundtrip_property_guard` and `test_properties_roundtrip` cover
  them. The XSD-validity cases stay.
- `test_storage_readers_round_trip.py`, covered by
  `test_every_field_survives_a_store_and_load`, after that test covers the
  five schemes it skips today.
- The per-function comparisons in `test_ml3_writer_parity.py`. The
  discrimination check and one test per 3.1 generation flag stay.
- `test_local_registry.py` merged into `test_parse_with_registry.py`.
- 105 groups of bodies that differ by a literal, folded into parametrize.
- Protocol, `isinstance` and export trivia that `test_public_surface.py`
  and the type checker cover.

**Cut cost without losing a test:**

- `test_json_read_assumptions.py` revalidates the whole document for each
  of its 2,579 cases, which is 92 % of its 65 CPU-seconds. Validating the
  enclosing artefact against its sub-schema brings it under 10 s.
- The 200-bundle edition test takes 52.8 s. Its subject is independence
  between bundles in one engine; decision D8 asks how many bundles that
  needs.
- About 35 read-only `test_query_*` files rebuild a registry per test at
  54 ms each. Module scope, with a test that counts connection opens.
- `test_refshape_agrees_with_reflection.py` skips 74 cases at run time;
  filtering at collection removes the noise.

Target: unit wall time from 177 s to 130 s or less on the reference
machine.

**Layout.** `tests/unit/` gains one subdirectory per `src/sdmxlib`
subpackage, plus `repo/` for the 16 files that test tooling. Files under
100 lines (79 of them) fold into their subject's file. History in test
docstrings (89 files, about 3,000 to 5,000 lines) gives way to one line
naming the issue where the test pins a regression.

### Workstream 6: internal consistency

- **Exceptions.** One `SdmxlibError` root. Each existing class keeps its
  builtin base as a second base, so `except ValueError` keeps working. Each
  failure family (store cannot open, validation, query misuse) shares one
  intermediate class. Decision D5 asks for the family list.
- **SQL.** `$name` placeholders in new and touched code, which CLAUDE.md
  already prefers; the 249 `?` sites convert file by file. One
  identifier-quoting helper in place of four copies. One path-literal helper
  (Workstream 1.2).
- **Typing.** One `ref_from_urn` witness helper for the copy-pasted
  `Ref[Metadataflow] | Ref[MetadataProvisionAgreement]` branch removes 10 of
  the 25 `cast` calls. Annotate the up to 43 unannotated
  `getattr(..., None)` receivers. Record the two undocumented
  `TYPE_CHECKING` blocks in CLAUDE.md, or remove them with the cycles.
- **Caches.** Move `RestRegistry._settled`, `SdmxClient._freshness` and
  `RestRegistry._refused` (unbounded today) onto `SingleFlight`.
  `SchemaInspector`'s caches follow if a profile shows they matter, per
  `caching.md`'s hierarchy.
- **Living text.** Remove history narration from `src/`: the 46 "used to"
  phrases, the issue references in runtime error messages, and the
  "until/since #N" phrases that describe the past.
- **Issue references.** No docstring carries an issue reference, in
  `src/`, `tests/`, `tools/` or `bench/`: 2,601 references today (969,
  1,502, 41 and 49). A docstring says what the code or test does; the
  commit that introduced it carries the `(GH-N)`, and `git log -L` or
  `git blame` finds it. A comment keeps a reference only where the issue
  records the reasoning behind a decision the code cannot explain, such as
  a measurement or a rejected alternative; a reference that only records
  where the code came from goes. The 1,588 comment references (918 in
  `src/`) are judged one by one, a subpackage per PR.
  - A regression test names what it pins in its function name and
    docstring. Its issue moves to a comment only when the issue holds the
    reproduction or the argument a reader needs.
  - `tools/check_docstrings.py` gains a fourth arm that fails on `#N`,
    `!N`, `%N` or `GH-N` in a module, class, function or attribute
    docstring, with its sabotage case in `test_check_docstrings.py`. It
    lands with the last cleanup PR, at zero.
  - Comment references get a falling ratchet in `just quality`: no tool
    can tell a reference that explains a decision from one that does not.
  - CLAUDE.md's "Issue references" section states the new rule, replacing
    the clause that allowed linked references in public docstrings and the
    regression-test exception. `history/gitlab/` and the `GH-N`
    convention for commits, issues and PRs stay.

### Workstream 7: public API

This workstream breaks the API, so it needs the maintainer's decisions
first (D2 to D4 and D6 to D7), one `!` commit per change, and a
`docs/upgrading.md` section for each. All of it ships in one release, so
the siblings upgrade once. The full list with call-site counts in the
siblings is [api.md §6](evidence/quality-audit-2026-12-17/api.md).

**One way to do each thing:**

| Operation | Today | Proposed |
|---|---|---|
| Reach a component's enumeration | 9 members | `representation`, `codelist`, `value_list`, `code_ids()`; drop `resolved_codelist`, `resolved_enumeration`, `enumeration_urn` |
| Read a file | `read`, `parse`, `RestRegistry.load`, `read_all_structures` | `read` (and `read_all_structures` for a directory) |
| Write a message | `serialize`, `to_xml`, `to_json`, with different `version` defaults | `to_xml`, `to_json` |
| List artefacts | `get_all`, `artefacts`, `query` | `query(sl.q.*)`; `get_all` on `InMemoryRegistry` only |
| Look up one codelist | `get`, `codelist`, `code_map`, `dsd_code_map` | `get`, and the model's `code_map(lang=)` with the SQL fast path inside `LazyCodelist` |
| Filter a collection | lambda, `sl.item`, `sl.q` | lambda and `sl.q` |
| Validate | `validate`, `check_serialisable`, `validate_references`, `validate_binding`, `check_binding_drift`, `ObsQuery.validate` | `validate*` raises; `check*` returns findings; `check_serialisable` folds into `validate(version=)` |
| Open a sealed edition | `LocalRegistry.edition` (returns an `EditionRegistry`), `EditionRegistry.edition` | `EditionRegistry.edition` |
| Run raw SQL | `execute`, `sql`, `session`, `connection` | `sql` and `session` |

**One spelling for each concept:**

- Agency: `maintainer` for the `Agency` object, `agency` for the id string.
  The `.agency_id` property becomes `.agency`, matching `SdmxUrn.agency`,
  `urn_for(agency=)` and the query columns (D2).
- Language: `Query.frame(labels=, label_suffix=)` and
  `Select.collect(labels=, label_suffix=)` become `lang=` and `suffix=`,
  matching `sdmxlib.polars.label`.
- Identity: the five local lookups that take a `str` take `SdmxUrn | Ref`,
  as `get` does since "A `str` is not identity".
- Flows: `allowed_codes`, `applicable_hierarchies` and `unique_hierarchy`
  take `flow:` with the same union as `obs`.
- Item ids: the item-id parameter of `drop`, `ref_to`, `get` and the tree
  navigators becomes positional-only, so its 9 spellings stop being API.
- Model constructors become `kw_only` (D3). 116 bool parameters can be
  passed by position today, and `Codelist` has 17 positional slots.

**A smaller surface (262 to about 220 names):**

- About 25 query-compiler and infrastructure names leave `sl.*` and stay
  importable from their subpackage: `AnyPred`, `AggPred`, `CompiledQuery`,
  `RowKind`, `Session`, `SupportsGet` and the rest of
  [api.md §3.1](evidence/quality-audit-2026-12-17/api.md).
- `versions.py`, a re-export of names already in `sl.*`, goes.
- `session.py` and `sql.py` move under their users. `rest.py`, the
  server-side REST key parser, moves to `query/` under a name that does
  not suggest the REST client (D4).
- The public module set is declared: `sdmxlib`, `edition`, `inventory`,
  `migration`, `storage`, `testing`, `polars`, `builders`, each with an
  `__all__`, pinned in `test_public_surface.py`. statcatlib imports
  `storage._manifest` today, and `BindingCount` moves into
  `storage.__all__` so it can stop.

## Decisions for the maintainer

Each has a recommendation; the pass waits on the answer only for its own
workstream.

| # | Decision | Recommendation |
|---|---|---|
| D1 | Approve the `ruff.toml` / `pyrefly.toml` changes in Workstream 3 | Approve: each removes a subtraction that measures 0 or adds a ratchet |
| D2 | `.agency_id` → `.agency` | Yes. 11 sibling sites; matches four existing spellings |
| D3 | `kw_only=True` on model classes, keeping `id` positional | Yes; size the test-suite call sites first |
| D4 | Where `rest.py` goes, and whether its names stay in `sl.*` | `query/rest_key.py`, names leave `sl.*`; 35 sdmxlib-rest lines |
| D5 | Exception families under `SdmxlibError` | Store-open, validation, parse, query misuse, registry transport |
| D6 | `DataStore` protocol: drop or realign | Drop; it has one implementation and no sibling use |
| D7 | `to_dict` / `from_dict`: public or internal | Internal, moved to `formats/`; nothing outside the module calls them |
| D8 | How many bundles the edition-engine independence test needs | The smallest count that exercises engine eviction; measure the threshold |
| D9 | Declare the public module set and ask the siblings to import from it | Yes, with an issue on each sibling tracker |

## Order and releases

1. **Workstream 0**, then **Workstream 1**: each defect is one PR.
2. **Workstreams 2, 3 and 6** in any order, as small PRs. None changes the
   public API.
3. **Workstream 4**: cycles first, because Workstream 3's function-level
   imports depend on them; then the splits; then the duplication.
4. **Workstream 5** in parallel with 2 to 4. Test files move to the new
   layout before their contents change, so each content PR has a small
   diff.
5. **Workstream 7** last, on one collecting branch, released as one minor
   version with its `docs/upgrading.md` sections and an issue on each
   sibling's tracker naming the moves.

## Metrics

Measured on 2026-12-17. Workstream 0's script re-measures each before the
milestone opens. "Ratchet" marks a metric guarded in `just check`.

| Metric | Today | Target | Guard |
|---|---:|---:|---|
| **Tests** | | | |
| Unit wall time, `-n auto`, reference machine | 177 s | ≤ 130 s | reported |
| Longest single unit test | 52.8 s | ≤ 10 s | reported |
| Distinct unit test functions | 6,035 | about 5,700 | reported |
| Lines in `tests/unit` | 113,752 | ≤ 106,000 | reported |
| Files directly in `tests/unit` | 477 | 0 | test |
| Runtime skips in the unit tier | 94 | ≤ 20 | reported |
| Silent skips on static fixtures | 10 | 0 | ratchet |
| Uncalled `tests/support` functions | 9 | 0 | vulture |
| Literal-only duplicate test groups | 105 | ≤ 30 | reported |
| **Suppressions and configuration** | | | |
| Suppressions in `src/` | 49 | 19 | ratchet |
| — function-level imports | 16 | 2 | ratchet |
| — without a written reason | 19 | 0 | test |
| `# type: ignore` in `tests/` | 23 | 0 | ratchet |
| Findings under TEMPORARY pyrefly rules | 9,288 | falling | ratchet |
| ruff ignores that measure 0 | 5 | 0 | reported |
| Stale counts in checker config comments | 7 | 0 | reported |
| `tools/` findings outside the gate | 86 | 0 | `just lint` |
| **Layout** | | | |
| Hand-written modules over 1,500 lines | 16 | ≤ 11 | reported |
| Largest hand-written module | 4,162 | ≤ 2,500 | reported |
| Subpackage cycles, deferred imports included | 3 | 0 | test |
| Private names imported across subpackages | 17 | 0 | test |
| Clone clusters, Jaccard ≥ 0.8 | 19 | ≤ 8 | reported |
| Dead symbols and modules | 16 | 0 | vulture |
| Functions at radon grade D or worse | 7 | ≤ 3 | reported |
| `Any` uses in `model/` | 14 | ≤ 5 | ratchet (`check-any`) |
| **Consistency** | | | |
| Exception classes outside one root | 31 | 0 | test |
| Warnings outside `SdmxWarning` | 1 | 0 | test |
| `cast(` calls | 25 | ≤ 15 | ratchet |
| Issue references in docstrings | 2,601 | 0 | `check_docstrings` |
| Issue references in comments | 1,588 | falling | ratchet |
| "used to" narration in `src/` | 46 | 0 | `check_prose` |
| RST `::` literal blocks | 26 | 0 | `check_docstrings` |
| Hand-quoted values in SQL | 4 | 0 | reported |
| Identifier-quoting helpers | 4 | 1 | reported |
| Caches missing from `caching.md` | 5 | 0 | reported |
| **Public API** | | | |
| Names in `sl.__all__` | 262 | about 220 | ratchet |
| Ways to reach a component's enumeration | 9 | 4 | reported |
| Spellings of the agency id | 3 | 2 | reported |
| Signatures of `get` across registries | 4 | 2 (remote, local) | reported |
| Registry lookups accepting a bare `str` | 5 | 0 | test |
| Bool parameters callable by position | 116 | ≤ 10 | reported |
| Protocols their implementations do not satisfy | 1 | 0 | test |
| Sibling imports of private modules | 1 | 0 | sibling issue |

## Risks

- **Deleting a test that was the only guard of something.** Each deletion
  PR names the covering guard and quotes its assertion. For the round-trip
  removals, the PR first checks that `_KNOWN_LOSSY` in
  `test_document_fidelity.py` exempts no field a deleted test asserted. A
  mutation run (`just mutate-module`) over the writer modules, before and
  after, shows whether the surviving mutants changed.
- **Breaking the siblings.** Workstream 7 lands in one release with one
  upgrading section per change and an issue on each sibling tracker before
  the release. `git grep` in both checkouts sizes each change beforehand.
- **Module moves breaking deep imports.** Until the public module set is
  declared (D9), a moved module breaks anyone importing it by path. The
  moves in Workstream 4 touch only private modules, apart from
  `model/validation.py`, whose public names keep a re-export at their
  current path until Workstream 7's release.
- **Module-scoped fixtures leaking state.** Only read-only files convert, one
  at a time, each run with `-p randomly`; a test counts connection opens.
- **Losing the trail to an issue.** A docstring reference removed by this
  pass stays reachable through the commit that added the code (`git log
  -S`, `git blame`); the removal PRs are mechanical and touch no code, so
  `git blame --ignore-rev` can skip them. List them in
  a new `.git-blame-ignore-revs`.
- **A ratchet that cannot fail.** Each ratchet ships with a sabotage test
  that feeds it a violation, per CLAUDE.md's guard rule 3.

## Verification

- `just ci` green on every PR.
- `just quality` before and after each PR, with the rows that moved quoted
  in the PR description.
- `just test-properties` on every PR that touches `query/` or the oracles.
- `just mutate-module` on the writer modules before and after Workstream 5's
  round-trip deletions.
- The milestone closes when every target in [Metrics](#metrics) is met, or
  a missed target has the maintainer's recorded reason.
