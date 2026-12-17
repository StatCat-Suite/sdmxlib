# Quality pass: tests, suppressions, layout and consistency

**Status:** revision 2, after the
[EGM review](egm/quality-pass/README.md) of revision 1 (efe22a6d). No code
has changed.
**Date:** 2026-12-17, against `main` at 40ded75e (v0.98.0).
**Evidence:** six audit reports in
[`evidence/quality-audit-2026-12-17/`](evidence/quality-audit-2026-12-17/README.md),
each with file:line evidence for the claims below.
**Companion:** the breaking public-API changes the audit proposed are in
[`public-api-pass.md`](public-api-pass.md), a separate design with its own
review.

## Problem

sdmxlib has grown to 101,700 lines in `src/` and 138,200 in `tests/` over
months of agent-written changes, each green under `just ci`. `just ci`
checks each change against the rules in CLAUDE.md, one change at a time.
Duplication, two surfaces for one question, and exceptions whose reason
has expired build up across changes, and a five-part audit of the whole
tree measured them.

- **Tests.** 6,035 unit test functions, collected as 15,532 parametrized
  cases, in 477 files in one flat directory. The unit tier takes 177 s with
  `-n 10`, and one test takes 52.8 s of that. About 440 tests and 6,000 to
  8,000 lines repeat assertions other tests make
  ([tests.md §1](evidence/quality-audit-2026-12-17/tests.md)).
  `test_properties_query_hcode.py` has no
  `test_every_predicate_kind_is_covered`, which CLAUDE.md says it has, and
  8 oracle helpers and the `codelist_with_hierarchy` strategy have no
  caller.
- **Suppressions.** 49 suppression comments in `src/`, none dead. 31 of
  them go away with code changes, 25 of those in this pass, and 19 carry no written reason. The six
  TEMPORARY pyrefly rules hide 9,288 findings, and every one of their
  counts has risen since it was recorded. `tools/` sits outside both
  linters and holds 81 ruff findings and 5 pyrefly errors.
- **Layout.** No two modules import each other at module level, and the
  layering CLAUDE.md states holds. Three cycles exist between
  subpackages. `model/validation.py` and `_facets.py` import each other's
  packages at module level; `storage`/`query` and `local`/`builders` close
  their cycles through imports inside functions. 16 hand-written modules
  exceed 1,500 lines, and four of them hold several unrelated jobs. 19
  clone clusters duplicate about 726 lines. 9 symbols, 1 module and 6
  constants are dead.
- **Consistency.** 31 exception classes with no common base, on four
  builtin bases. Docstrings and `#:` doc comments carry 3,186 issue
  references, and plain comments 964
  ([issue-references.md](evidence/quality-audit-2026-12-17/issue-references.md)).
  Two SQL placeholder styles (249 `?`, 22 `$name`). Four statements quote a
  path into SQL by hand. Five runtime caches are missing from `caching.md`.
  32 docstring lines in 10 files end in an RST `::` literal-block marker
  that `check_docstrings` accepts.
- **Public API.** 262 names in `sl.*`, several ways to do one thing, and a
  `DataStore` protocol that its two implementations no longer match.
  [`public-api-pass.md`](public-api-pass.md) covers all of it except the
  protocol, which item 1.1 realigns.

## Goals

- Each finding in the Design section is fixed, recorded as justified with
  its reason, or turned down by the maintainer with the reason recorded.
- No public name in `sl.*` and no public module path is removed or
  renamed. A snapshot test of the names in `sl.__all__` and each public
  module's `__all__` guards this; an added name updates the snapshot in the
  same PR.
- Each row of [Metrics](#metrics) has an owning workstream and a guard in
  `just check`, or is marked as reported with the reason no guard can read
  it.
- The milestone closes when its issues are closed and its guards run in
  `just check`.

## Non-goals

- **New behaviour.** The pass changes no SDMX semantics and no observable
  behaviour. A defect found on the way that changes behaviour gets its own
  issue.
- **The public API.** Every change that removes, renames or moves a public
  name or module path is in [`public-api-pass.md`](public-api-pass.md).
- **Library performance.** Test-suite cost is in scope, because it slows
  every change. Library performance stays with its own issues.
- **Splitting the large single-purpose modules.** `query/_expr.py`,
  `query/accessors.py`, `query/_compile.py`,
  `formats/sdmx_ml/_allowed_children.py` (generated),
  `formats/sdmx_json/_structure_dto.py`, `formats/gaps.py`,
  `storage/writers.py` and `storage/readers.py` each serve one job and stay
  whole.
- **New coverage.** The audit measured redundancy and cost. A gap it found
  in passing is filed as its own issue.

## Method

Five read-only agents each audited one dimension and wrote a report with
file:line evidence. These claims were re-checked by hand:

- `formats/_index.py` is imported by nothing.
- 32 docstring lines in `src/` end in an RST `::` marker that
  `tools/check_docstrings.py` does not match.
- `storage/_trim.py:115` interpolates a path into `ATTACH` with no quote
  escaping.
- `test_properties_query_hcode.py` has no `test_every_predicate_kind_is_covered`,
  and `codelist_with_hierarchy` is defined and never called.
- `DataStore.write_observations` takes `lake_alias`, and
  `LocalRegistry.write_observations` takes `sorted_by`, `keys` and a
  `merge` mode in its place.
- The issue-reference counts, measured by the script in
  [issue-references.md](evidence/quality-audit-2026-12-17/issue-references.md).

The tests report proposed cutting the per-function comparisons in
`test_ml3_writer_parity.py`. That file holds 8 vocabulary and marker tests
and compares no functions. The discrimination check CLAUDE.md's guard rule
2 requires is `test_ml3_fork_drift.py:146-158`, and the per-flag test is
at `:164`. Workstream 5 keeps all three files.

The EGM review corrected the figures for the `::` sites, the `_facets`
cycle, the consumers of `storage/lazy.py`, the cache bounds, the
suppression arithmetic and the issue-reference sums. This revision uses
the corrected figures. The rest are the agents' measurements: Workstream
0's script re-measures each, and a figure that differs on that run sets
the owning issue's target.

## Design

Seven workstreams. Each item is one PR unless it says otherwise, and each
issue body carries its share of the evidence. Each workstream states its
work, its guard and what it waits on.

### Workstream 0: add the metrics script and ratchets

**Work.** `tools/quality_metrics.py` generalises `tools/count_any.py`: one
counter per metric, tokenize and AST based, a baseline file per ratchet
under `tools/baselines/`, and `--write` to record a new baseline. A ratchet
fails when its count rises, and fails when it falls without `--write`, as
`check-any` does today. A PR that must raise a baseline says why in its
description, as `count_any.py:234-236` asks. Every ratchet runs in
`just check`. `just quality` prints the full table, including the reported
rows, and the milestone description holds its first run.

The ratchets, each with a counting rule stated in the Workstream 0 issue:

- suppression comments in `src/`, by rule code;
- `typing.cast` calls in `src/`;
- `# type: ignore` in `tests/`;
- issue references in docstrings and `#:` comments, over `src/`, `tests/`,
  `tools/`, `bench/` and `cli/src/`, until `check_docstrings`' fourth arm
  replaces it (Workstream 6);
- issue references in plain comments, with a fixed end value of the count
  left after Workstream 6.

The TEMPORARY pyrefly rules use pyrefly's own `--baseline` file in place of
a count (D1d), so a pyrefly release inside the version bound cannot move a
count with no change of ours. The `getattr(..., None)` receivers need a
scope-aware analysis, so that figure is reported.

**Guard.** Each counter's test feeds it text that must count and text that
must not, as `test_count_any.py:25-36, 137-151` does, and a sabotage case
per ratchet shows the ratchet fail.

**Waits on.** Nothing.

### Workstream 1: fix the defects the audit found

Each fits in one PR.

| # | Defect | Fix |
|---|---|---|
| 1.1 | The `DataStore` protocol has drifted from `DuckDBDataStore` and `LocalRegistry`; the root `EGM.md` documents the stale signature | Realign the protocol's signatures with the two implementations and add a conformance test that asserts both satisfy it. Dropping the protocol is in the API design |
| 1.2 | `storage/_trim.py:115, 121, 122, 129` and `local/registry.py:812` quote values into SQL by hand; `_trim.py` escapes nothing | A literal helper in `_duckdb.py`, which both `storage` and `local` import. The issue states, per statement, whether DuckDB binds the value (`ATTACH`, `SET temp_directory`) or the helper quotes it. `local/data_store.py:326-332` takes a caller's `ATTACH` URL and options; its docstring states that it is raw SQL |
| 1.3 | `storage/writers.py:213` warns with `RuntimeWarning`, which escapes `simplefilter("error", sl.SdmxWarning)` | Warn with an `SdmxWarning` subclass, named in the issue, and `skip_file_prefixes`, as `_invariants.py` does |
| 1.4 | `check_docstrings` accepts 32 docstring lines ending in `::` | Extend the first arm to a docstring line ending in `::`, add its sabotage case to `test_check_docstrings.py`, and fix the 32 lines |
| 1.5 | `test_properties_query_hcode.py` has no predicate-kind count; 8 oracle helpers and `codelist_with_hierarchy` have no caller | Add the `q.hcode` properties for the uncovered predicate kinds, using the uncalled helpers and strategy, and the `test_every_predicate_kind_is_covered` count. Delete any helper still uncalled after that |
| 1.6 | 10 `pytest.skip` calls guard static fixtures, so a fixture that lost its content would pass | Replace each with an assertion |
| 1.7 | Two pysdmx tests `importorskip` a dependency group `just ci` never installs | Record pysdmx's answers as `test_pysdmx_oracle.py` does, so the tests run without the group |
| 1.8 | `caching.md` omits 5 caches and calls `_settled` lock-free | Correct the table |
| 1.9 | `tools/` is outside `just lint` and `just typecheck` | Add it (D1a) and fix the 81 + 5 findings |

**Guard.** 1.1's conformance test, 1.4's sabotage case and 1.5's count.
1.2 adds a test that writes a path containing `'` through each statement.

**Waits on.** D1a for 1.9.

### Workstream 2: delete dead code

**Work.** Delete:

- `formats/_index.py` and its `formats/EGM.md` line;
- the 9 dead symbols and 6 namespace constants in
  [layout.md §4](evidence/quality-audit-2026-12-17/layout.md);
- the empty `_UNWRITABLE` table and its no-op check, with the edits that
  needs in `test_closed_world.py`, `test_field_coverage.py`,
  `test_properties_roundtrip.py` and `tests/support/im_rules.py:993`;
- the redundant imports at `api/registry.py:729`, `local/registry.py:1680`
  and `query/query.py:359`;
- four stale section comments (`local/registry.py`'s "Add", "Mutations",
  "Bulk"; `storage/lazy.py:1337`).

**Guard.** `vulture` at 60 % confidence over `src`, `tests/support`,
`tools` and `bench` in `just check`, with a whitelist file that starts
with the false positives the audit rejected and a sabotage test that adds
an unused function. Vulture never reports an unimported module, so a test
asserts that every module under `src/sdmxlib` is reachable by import from
`sdmxlib` or a declared entry point. `vulture` joins the dev group with an
upper bound.

**Waits on.** D1b, for the dev dependency.

### Workstream 3: remove suppressions

**Work.** Each item removes suppressions with a code change and no
configuration change. The counts are from
[suppressions.md](evidence/quality-audit-2026-12-17/suppressions.md).

| Item | Suppressions |
|---|---|
| Hoist the 16 `PLC0415` imports that pass `just test` hoisted. `model/urn.py:245` stays, and the imports tied to the `storage`/`query` cycle (about 6, layout.md F1.2) wait for the API design | 16 → 7 |
| A generic `Operators[P]` mixin in `model/` holds the DSL's `__eq__`/`__ne__` overrides and their reason once; each expression class implements `_compare` | 10 → 2 |
| One `get[T]` accessor carries the `bad-return` step that four sites repeat | 4 → 3 |
| `Ref`'s UP046 cites basedpyright, retired in #425, and `class Ref[T_co]` checks clean. `SdmxUrn`'s UP046 stays, with its comment rewritten | 2 → 1 |
| `attrs.fields(cls)` for `missing-attribute`; `__hash__: ClassVar[None]` for `implicit-any-attribute`; a keyword-only flag for FBT001; a one-line summary for D205 | 4 → 0 |
| `_resolve_key_slot_ids` calls `EditionRegistry.dsd()` in place of its own flow-to-DSD hop, which removes both TRY004 sites | 2 → 0 |
| The one-site `builders/**` S608 per-file entry becomes a line suppression (D1c) | 0 → 1 |

Total: 49 → 25, and 19 after the API design breaks the `storage`/`query`
cycle. Each that remains carries a written reason on its line.

**Guard.** The suppression ratchet. A test asserts each suppression in
`src/` has text after its rule code; its sabotage case is a bare
`# noqa: E501`.

**Waits on.** D1c for S608. The `Operators[P]` check under
`preset = "all"` is the audit's, and the PR reruns it.

### Workstream 4: break the cycles, split four modules, remove duplication

**Cycles.**

- Move `_facets.py` and `_facet_types.xsd` into `model/`. lxml becomes a
  visible `model` dependency; `model` already loads it at import time.
- Move `query/_edges.py` into `storage/`. It describes the storage schema,
  and `query` re-exports it, so `sl.q` users see no change.
- Move `build_component_availability` from `builders/` into `local/`, which
  removes the `local`/`builders` edge
  ([suppressions.md](evidence/quality-audit-2026-12-17/suppressions.md),
  lines 81-86).
- Give the 17 private names that cross subpackage boundaries plain names
  in private modules, per rule 4 of the public/private barrier.

The `storage`/`query` cycle runs through `storage/lazy.py`, a public
module path, so the API design breaks it.

**Guard.** A test builds the subpackage import graph, deferred imports
included, and asserts it has exactly one cycle, `storage`/`query`, named in
the test. Its sabotage case adds an edge from `model` to `storage`.

**Splits.** Four modules each hold several unrelated jobs, and split within
their own subpackage:

| Module | Lines | Split |
|---|---:|---|
| `model/validation.py` | 4,162 | Per-wire-format serialisability (about 1,770 lines) to `model/_serialisable.py`; reference checks to `model/_references.py`; advisories to `model/_advisories.py`. Each name `validation` exports today stays importable from it |
| `local/registry.py` | 3,254 | `EditionRegistry`'s caches to `local/_caches.py`, ref resolution to `local/_resolution.py`, the data plane to `local/_data_plane.py` |
| `formats/sdmx_ml/_common.py` | 2,723 | `ReaderHelpers` and `WriterHelpers` into one module each; shared constants and flag helpers stay |
| `query/query.py` | 2,605 | `Select`, `Grouped`, `Page` and `Resolver` to `query/_select.py` |

**Duplication.** Four table-driven helpers remove about 726 lines
([layout.md §3](evidence/quality-audit-2026-12-17/layout.md)):

- `_structure_ingest.spine_kwargs`, the JSON reader's counterpart of
  `storage/readers._spine_kwargs`. Hand-written spine arguments caused #320,
  and the JSON reader writes `valid_to=` by hand 37 times.
- One organisation-scheme writer and reader in `storage/`, keyed by a spec
  table, in place of 14 per-type copies.
- One streaming core for the SDMX-JSON 1.0 and 2.0 data writers.
- One `descendants_map`, the one in `model/_tree.py:343`, in place of the
  four variants.

**Guard.** The snapshot test of public names (Goals) shows the splits move
no public name. The clone figure is reported.

**Waits on.** Nothing.

### Workstream 5: remove redundant tests and cut the suite's cost

**Rule for every deletion.** The PR maps each deleted assertion to a
covering assertion by file:line. An assertion with no cover stays, or its
cover is written first in the same PR.

**Deletions** (about 440 tests,
[tests.md §1](evidence/quality-audit-2026-12-17/tests.md)):

- The per-field `test_roundtrip_*` cases in the SDMX-ML writer files and
  `test_roundtrip_complete.py`. Covers: `test_document_fidelity`,
  `test_roundtrip_property_guard`, `test_properties_roundtrip`,
  `test_store_round_trip.py` and `test_field_coverage.py`. Before deleting,
  each ML writer file gains a `test_written_fixture_is_xsd_valid[fixture]`,
  because these cases are the only check that written output validates
  (`tests/support/roundtrip.py:124`). The `.resolved` cases
  (`test_roundtrip_complete.py:251`) stay.
- The SDMX-JSON writer's per-field cases collapse into one whole-message
  round trip per fixture. `test_document_fidelity` reads SDMX-ML only, so
  the JSON cases need their own cover. The `.resolved` cases
  (`test_sdmx_json_writer.py:213-219, 262-268`) stay.
- `test_storage_readers_round_trip.py`, after
  `test_every_field_survives_a_store_and_load` covers item lists, default
  values (`context_object is None`, `max_occurs is None`), nested
  categories, constraint regions, item-id targets and facet bounds.
- `test_local_registry.py`, merged into `test_parse_with_registry.py`.
- 105 groups of test bodies that differ only by a literal (tests.md
  §1.7), folded into `parametrize`.
- Tests of protocol membership and exports that `test_public_surface.py`
  makes, listed in tests.md §2.

**Cost cuts, no test deleted:**

- `test_json_read_assumptions.py` revalidates the whole document for each
  of its 2,579 cases, which is 92 % of its 65 CPU-seconds. Validating the
  enclosing artefact against its sub-schema brings the file under 10
  CPU-seconds.
- The 200-bundle edition test takes 52.8 s. Its subject is independence
  between bundles in one engine. The PR measures the smallest bundle count
  that still exercises engine eviction and uses it.
- About 35 read-only `test_query_*` files rebuild a registry per test, at
  54 ms each. They move to module-scoped fixtures one file at a time, with
  a test that counts connection opens.
- `test_refshape_agrees_with_reflection.py` skips 74 cases at run time;
  filtering at collection removes them.

**Layout.** `tests/unit/` gains one subdirectory per `src/sdmxlib`
subpackage, plus `repo/` for the 16 files that test tooling. The mapping
rule is tests.md §5.1. Before any file moves:

- the 26 files that find fixtures through `Path(__file__).parent.parent`
  switch to `tests.support.repo.ROOT`, because one directory deeper their
  `rglob` finds nothing and the test skips;
- the hard-coded test paths are updated: `tools/check_indexes.py:134-139`,
  the node IDs in `tests/support/im_rules.py` and
  `test_im_rule_census.py:252-266`, CLAUDE.md, the `EGM.md` files, the
  justfile, `tools/mutate_*.py`, and `ruff.toml:146` (D1e).

Each move PR shows the same collected count before and after, and no new
skip under `-rs`. Folding the 79 files under 100 lines into their
subject's file is optional, per file.

**Guard.** A test asserts no `test_*.py` sits directly in `tests/unit`,
with a sabotage case. The wall time and test counts are reported, because
they depend on the machine.

**Verification of the deletions.** `just mutate-area` over each writer
module, with the same test list before and after minus the deleted files.
The surviving-mutant count may not rise.

**Waits on.** Workstream 4's moves, for the layout move only.

### Workstream 6: make the internals consistent

**Exceptions.** One `SdmxlibError` root (D2). Each existing class keeps
its builtin base as a second base, so `except ValueError` keeps working.
Adding the root adds one name to `sl.*` and removes none. The failure
families under it are part of the API design.

**SQL.**

- New and touched code uses `$name` placeholders, which CLAUDE.md prefers.
  The 249 `?` sites change only when their code changes for another
  reason.
- One identifier-quoting helper in `_duckdb.py` in place of four copies.

**Typing.**

- One `ref_from_urn` witness helper for the copied
  `Ref[Metadataflow] | Ref[MetadataProvisionAgreement]` branch removes 10
  of the 25 `cast` calls.
- Annotate each `getattr(..., None)` receiver the issue's analysis finds
  unannotated (at most 43).
- CLAUDE.md records the two `TYPE_CHECKING` blocks that lack a reason.

**Caches.** `RestRegistry._refused` grows without bound and backs the
public `RestRegistry.refused`. Bounding it changes what users see, so it
is filed as its own issue. `_settled` and `_freshness` are already
bounded.

**Living text.** Remove history narration from `src/`: the issue
references in runtime error messages, and the "until #N" and "since #N"
phrases that describe the past. "Used to" has instrumental uses in `src/`
("Language tag used to pick", `sdmx_json/data_v1.py:101`), so its 86 hits
are judged by hand and the figure is reported.

**Issue references** (D3, decided by the maintainer).

- No docstring or `#:` doc comment carries an issue reference, in `src/`,
  `tests/`, `tools/`, `bench/` or `cli/src/`. A docstring says what the
  code or test does.
- A reference that explains a decision the code cannot explain moves to a
  plain comment beside the code: a surprising behaviour (the oracles'
  `#222` case-folding note), an open limitation, a measurement (the #380
  measurement in `istring_sql`'s docstring) or a rejected alternative.
- A reference that records only where the code came from goes. Code
  imported at 0.69.0 has no history before that commit, so its provenance
  references are lost; `history/gitlab/` keeps the issues themselves.
- An open limitation stated in a public docstring keeps its statement in
  words. The user docs page for that feature links the issue.
- A regression test names what it pins in its function name and
  docstring. Its issue moves to a comment when the issue holds the
  reproduction or the argument a reader needs.
- The plain-comment references are judged the same way, one subpackage
  per PR.

The order:

1. CLAUDE.md's "Issue references" section and oracle rule 2 state the rule
   first, so the cleanup PRs follow a written rule.
2. Workstream 0's ratchet on docstring references guards each cleanup PR.
3. One PR per subpackage of `src/`, then `tests/` by directory, then
   `tools/`, `bench/` and `cli/src/`. Each moves the references worth
   keeping into comments and deletes the rest.
4. At zero, `tools/check_docstrings.py` gains a fourth arm that parses each
   file and fails on a reference inside a docstring or `#:` comment, over
   all five trees. It shares one reference pattern with `check_prose`. Its
   sabotage cases in `test_check_docstrings.py` cover a docstring, an
   attribute docstring and a `#:` comment, and a plain comment that must
   not fail. The ratchet retires. `test_rendered_docstrings.py:81`, which
   asserts a full link, changes to assert no reference.

Commits that change only docstrings and comments are listed in a new
`.git-blame-ignore-revs`, and CONTRIBUTING.md says to set
`blame.ignoreRevsFile`.

**Guard.** The exception-root test asserts every exception class in
`src/` subclasses `SdmxlibError`, with a sabotage class. The `cast` ratchet,
and the docstring arm.

**Waits on.** Item 1.2 for the SQL helper's home.

## Decisions for the maintainer

| # | Decision | Answer or recommendation | Blocks |
|---|---|---|---|
| D1a | Add `tools/` to `ruff` and `pyrefly` in `pyrefly.toml` and the justfile | Approved on 2026-12-17 | 1.9 |
| D1b | Add `vulture` and `pytest-randomly` to the dev group, each with an upper bound | Approved on 2026-12-17 | Workstream 2's guard; Workstream 5's fixture conversions |
| D1c | Replace the `builders/**` S608 per-file entry in `ruff.toml` with one line suppression | Approved on 2026-12-17 | Workstream 3, S608 |
| D1d | Use pyrefly's `--baseline` file for the six TEMPORARY rules | Approved on 2026-12-17 | Workstream 0 |
| D1e | Update the test path in `ruff.toml:146` when the tests move | Approved on 2026-12-17 | Workstream 5 layout |
| D1f | Remove the ruff ignores that measure 0 (`FA`, `TD`, `FIX`, `ISC001`, the `__init__.py` per-file entry) and re-date the stale counts in both files' comments | Approved on 2026-12-17 | none |
| D1g | Convert the 23 `# type: ignore[...]` in `tests/` to `# pyrefly: ignore[kind]`, or fix the code | Approved on 2026-12-17 | none |
| D2 | Add `SdmxlibError` as a common root of every exception | Yes | Workstream 6 |
| D3 | No issue references in docstrings | Decided on 2026-12-17 | |

## Alternatives considered

- **pyrefly's `--baseline` for the TEMPORARY rules.** Taken (D1d), in
  place of a count ratchet that would read pyrefly's output and move with
  its releases.
- **An injected `FacetChecker` protocol** in place of moving `_facets.py`
  into `model/`. Rejected: `model` already loads lxml at import time, and
  the move makes that visible at no cost.
- **Typing `builders`' registry as a protocol** in place of moving
  `build_component_availability`. Rejected: `RegistryReader` has only `get`
  and `__contains__`, and the function uses the edition's connection, its
  availability and a private helper. The function belongs in `local/`.
- **Deleting the SDMX-JSON writer cases.** Rejected: nothing else asserts
  the JSON writer's groups, attachments and nested categories. They
  collapse into one whole-message round trip per fixture.

## Order

1. Workstream 0.
2. Workstream 1, then Workstreams 2 and 3, in any order.
3. Workstream 4: cycles, then splits, then duplication.
4. Workstream 5's deletions and cost cuts run alongside 2 to 4. Its layout
   move waits for Workstream 4.
5. Workstream 6. The CLAUDE.md change goes first; the issue-reference
   cleanup runs alongside the rest.

Releases from `main` continue as usual during the pass, because no
workstream breaks the public API.

## Issues

Filed on milestone 11 on 2026-12-17, after the D1 approvals.

| Workstream | Issues |
|---|---|
| 0 | GH-542 |
| 1 | GH-543 (1.1), GH-544 (1.2), GH-545 (1.3), GH-546 (1.4), GH-547 (1.5), GH-548 (1.6), GH-549 (1.7), GH-550 (1.8), GH-551 (1.9) |
| 2 | GH-552 |
| 3 | GH-553 (imports), GH-554 (`Operators[P]`), GH-555 (one-line fixes and reasons), GH-556 (D1f), GH-557 (D1g) |
| 4 | GH-558 (cycles), GH-559, GH-560, GH-561 (splits), GH-562 (duplication) |
| 5 | GH-563, GH-564, GH-565, GH-566 (deletions), GH-567 (cost), GH-568 (layout) |
| 6 | GH-569 (exceptions), GH-570 (SQL), GH-571 (typing), GH-572 (living text), GH-573 and GH-574 (issue references) |

GH-575, bounding `RestRegistry._refused`, changes behaviour and sits outside the milestone.

## Metrics

Measured on 2026-12-17. Workstream 0's script re-measures each row, and
the first run sets the "Today" column. Wall times are on the maintainer's
machine, `PYTEST_XDIST_AUTO_NUM_WORKERS=10 just test`.

| Metric | Today | Target | Guard | Workstream |
|---|---:|---:|---|---|
| **Tests** | | | | |
| Unit wall time | 177 s | ≤ 130 s | reported (machine) | 5 |
| Longest unit test | 52.8 s | ≤ 11 s | reported (machine) | 5 |
| Unit test functions | 6,035 | about 5,700 | reported | 5 |
| `test_*.py` directly in `tests/unit` | 477 | 0 | test | 5 |
| Silent skips on static fixtures | 10 | 0 | test | 1 |
| Uncalled `tests/support` functions | 9 | 0 | vulture | 1, 2 |
| **Suppressions and configuration** | | | | |
| Suppressions in `src/` | 49 | 25 | ratchet | 3 |
| — without a written reason | 19 | 0 | test | 3 |
| `# type: ignore` in `tests/` | 23 | 0 | ratchet | 3 |
| Findings under TEMPORARY pyrefly rules | 9,288 | no new finding | `--baseline` | 0 |
| `tools/` findings outside the gate | 86 | 0 | `just lint`, `just typecheck` | 1 |
| **Layout** | | | | |
| Subpackage cycles | 3 | 1 | test | 4 |
| Private names imported across subpackages | 17 | 0 | test | 4 |
| Dead symbols and modules | 16 | 0 | vulture, reachability test | 2 |
| Public names removed or renamed | 0 | 0 | snapshot test | all |
| Clone clusters, Jaccard ≥ 0.8 | 19 | 15 | reported | 4 |
| **Consistency** | | | | |
| Exception classes outside one root | 31 | 0 | test | 6 |
| Warnings outside `SdmxWarning` | 1 | 0 | test | 1 |
| `cast(` calls in `src/` | 25 | 15 | ratchet | 6 |
| Issue references in docstrings and `#:` comments | 3,186 | 0 | ratchet, then `check_docstrings` | 6 |
| Issue references in plain comments | 964 | set at the end of Workstream 6 | ratchet | 6 |
| RST `::` docstring lines | 32 | 0 | `check_docstrings` | 1 |
| Values quoted into SQL by hand | 5 | 0 | test | 1 |
| Identifier-quoting helpers | 4 | 1 | reported | 6 |
| Caches missing from `caching.md` | 5 | 0 | reported | 1 |

## Risks

- **A deleted test was the only check of something.** The deletion rule in
  Workstream 5 maps each assertion to its cover, and `just mutate-area`
  before and after shows whether surviving mutants rose.
  `fidelity.compare`'s normalisations (it ignores `Header`, additions and
  order) and `KNOWN_LOSSES` in `test_field_coverage.py` are what the covers
  exempt; a deleted assertion on an exempted field has no cover.
- **A test move skips tests.** Each move PR shows the collected count
  before and after and no new skip.
- **Module-scoped fixtures leak state.** Only read-only files convert, one
  at a time, and a test counts connection opens. Each converted file runs
  under `pytest-randomly` (D1b) with several seeds before it merges.
- **A guard cannot fail.** Each guard ships with its sabotage case, per
  CLAUDE.md's guard rule 3.

## Verification

- `just ci` green on every PR.
- `just quality` before and after each PR, with the rows that moved quoted
  in the PR description.
- `just test-properties` on every PR that touches `query/` or the oracles.
- `just mutate-area` on the writer modules before and after Workstream 5's
  round-trip deletions.
