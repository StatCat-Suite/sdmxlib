# Stage 9: implementation readiness

**Target:** `docs/design/quality-pass.md`, commit efe22a6d. DetailedRange is
lines 102-504: the workstreams, Decisions, Order and releases, Metrics, Risks
and Verification. The document has no separate implementation-plan heading,
so the workstreams stand in for the plan. The codebase-details reviewers also
checked the Problem bullets (lines 9-45) and Method (lines 74-100), because
the workstreams rest on their figures.

**Reviewer lenses:**

- `egm-implementation-readiness`;
- `egm-codebase-details`, as two instances: A covered the Problem section,
  Method, Workstreams 0-4 and their metrics; B covered Workstreams 5-7, the
  Decisions, the Risks and their metrics;
- `egm-style`, whose findings on lines 102-504 are repeated here from the
  shared style pass in `critic_report.md`.

All three lenses applied the implementation-readiness standard.

**Date:** 2026-12-17

**Verdict:** not ready to split into issues. After deduplication within the
stage there are 9 blockers, 24 majors and 14 nits.

Most of Workstreams 1, 2 and 4 (cycles and splits), and the cost items of
Workstream 5, can become issues, because the evidence carries file:line for
them. Four things block the plan as a whole:

- the Workstream 0 ratchets are named but not designed;
- two of the test deletions lose assertions their named guards do not make;
- the order of the workstreams contradicts the dependencies they state;
- several figures the plan's targets rest on are wrong against the tree.

## Claims checked against the tree

| Claim (design line) | Result | Evidence |
|---|---|---|
| 101,700 lines in `src/` and 138,200 in `tests/` (11) | Confirmed | 101,694 and 138,210 |
| 477 files directly in `tests/unit` (18, 424) | Confirmed, with a caveat | 475 `test_*.py` plus `__init__.py` and `conftest.py`; both must stay at the top, so a target of 0 must count `test_*.py` only |
| No `test_every_predicate_kind_is_covered` in the hcode file; `codelist_with_hierarchy` never called (85-86) | Confirmed | `tests/support/strategies.py:446` |
| 7 uncalled oracle functions (22) | Confirmed | 5 in `hierarchy_oracle.py` (418, 423, 428, 435, 440), 2 in `oracle.py` (531, 556); the 9 at line 427 adds `inventory.leaf_of` (`inventory.py:108`) |
| `formats/_index.py` imported by nothing (80) | Confirmed | `formats/EGM.md:74` still documents `lookup` |
| Hand-quoted paths at `_trim.py:115, 122, 129` and `local/registry.py:812` (137) | Confirmed | `registry.py:812` escapes by hand with `.replace("'", "''")`; `_trim.py:121` also writes an unescaped `STORAGE_VERSION '{tag}'` |
| `writers.py:207` warns with `RuntimeWarning` (138) | Confirmed | the call starts at 207, the category is on 213 |
| 26 RST `::` sites (39, 139, 454) | **Wrong; 32** | 32 lines in 10 files, all inside docstrings; 17 of them in `local/registry.py` |
| 49 suppressions in `src/`, 16 `PLC0415`, 10 `bad-override`, 19 without a reason (24-25) | Confirmed | 33 `noqa` and 16 `pyrefly: ignore`; a grep finds 50 because `storage/readers.py:26` names one inside a docstring |
| The `model`/`_facets` cycle is hidden by deferred imports (30-31) | **Wrong** | both edges are module-level: `model/validation.py:31`, `_facets.py:25`; `layout.md:86-91` agrees |
| `storage/lazy.py` has one consumer, in `local/` (207) | **Wrong** | `storage/readers.py:145` imports `LazyCodelist` and `LazyHierarchy` at module level and builds them at 2903-2985; `query/accessors.py:106` imports them under `TYPE_CHECKING` |
| The four modules to split are 4,162, 3,254, 2,723 and 2,605 lines (220-223) | Confirmed | |
| 16 hand-written modules over 1,500 lines (31) | Confirmed | counts `_structure_dto.py` as hand-written |
| Moving `model/convert.py` takes `model/`'s `Any` from 14 to about 5 (225-226) | **Wrong** | `convert.py` holds 5 of the 14, so the move leaves 9 |
| `valid_to=` written by hand 37 times (233) | Confirmed for `_structure_ingest.py` | 104 in `src/` |
| Three `descendants_map` variants (238) | **Four** | `codelist.py:612`, `lazy.py:479`, `lazy.py:1137`, `model/_tree.py:343` |
| `tools/` is outside both linters (144) | Confirmed | `justfile:25`; `pyrefly.toml:58` |
| 23 `# type: ignore` in `tests/` (195) | Confirmed | `pyrefly.toml:102` still says 28 |
| `vulture`, `radon`, `pytest-randomly` available (156, 445, 485) | **Absent** | none is in `pyproject.toml` |
| 31 exception classes on four builtin bases (34) | Confirmed | `ValueError`, `Exception`, `KeyError`, `RuntimeError` |
| `cast(` count 25 (450) | Confirmed | counting `typing.cast` only; a plain grep finds 36 with polars `.cast(` |
| `_settled`, `_freshness` and `_refused` unbounded (297) | **Wrong for two** | `_settled` is bounded at 256 (`api/registry.py:305-309`); `_freshness` by `freshness_size` (`api/client.py:350-383`); only `_refused` (`api/registry.py:312`) is unbounded |
| 262 names in `sl.__all__` (41) | Confirmed | |
| Issue references 2,601 in docstrings (969, 1,502, 41, 49) and 1,588 in comments (35-36, 304) | Total plausible; split wrong | about 4,188 reference lines in all, against 2,601 + 1,588 = 4,189; the parts sum to 2,561; none of these figures is in the evidence |
| "used to" narration 46 (300, 453) | Unverifiable | 84-86 word-bounded hits, at least 7 of them instrumental ("used to pick", "used to build") |
| `.agency_id` in 11 sibling sites (389) | **12** | statcatlib 2, sdmxlib-rest 10 |
| sdmxlib-rest uses 35 lines of `rest.py` (391) | **31** | |
| `DataStore` has one implementation (393) | Contradicts lines 44-45 and 136 | `DuckDBDataStore` satisfies the protocol structurally and `LocalRegistry` lacks `lake_alias`; `WriteSource` from `data_store.py` is used by statcatlib (`sources/sdmx.py:24`, `store/working_copy.py:96`) |

## Blockers

### R1. The design names the Workstream 0 ratchets and does not design them

**Scope:** lines 115-128 and 491-492.

`tools/count_any.py` shows what each ratchet needs:

- what it counts and how, by tokenize plus AST blanking of comments and
  docstrings (`count_any.py:22-45`);
- one baseline file (`tools/any_baseline.txt`);
- its own recipe in `just check` (`justfile:84-87, 119`);
- a test with must-count, must-not-count and baseline-matches-tree cases
  (`tests/unit/test_count_any.py:137-151`), which imports the tool by path
  because mutmut does not copy `tools/` (`:25-36`).

The design gives none of this. Each ratchet has an open question:

- **`getattr(..., None)` with an unannotated receiver.** The rule needs AST
  logic: a plain `Assign` whose value is a three-argument `getattr` with a
  constant `None`, and whose target has no earlier annotation in the same
  scope. The evidence calls 43 an upper bound (`consistency.md:120-123`).
- **Findings under the TEMPORARY rules.** A rule that is switched off
  produces no findings, so counting needs a second pyrefly run with an
  alternate configuration (`suppressions.md:16-19, 222-223`). The design
  must choose between pyrefly's `--baseline` with `--error-stale-baseline`
  and a counting script, and accept the cost of a second whole-tree pyrefly
  run inside `just check`.
- **Suppressions "by kind".** "Kind" could mean the rule code or the
  comment family. The count must use tokenize, because a grep finds a
  docstring site.
- **"Public docstrings".** The design does not define "public".
- **`sl.__all__` that can only fall.** Feature work on `main` that adds a
  public name fails `just check` until Workstream 7 lands. The design gives
  no rule for raising the baseline with a reason.

**Change:** give Workstream 0 a table with one row per ratchet. Each row
names the metric, the counting rule, the scope, the baseline path, the
recipe, the test file and the sabotage case. The table must match every
"ratchet" row in the Metrics table. State the policy for raising a baseline,
as `count_any.py:234-236` does.

### R2. The round-trip deletions lose output validation against the XSD and coverage of the JSON writer

**Scope:** lines 245-248.

- Every ML `test_roundtrip_*` case calls `roundtrip_xml`. It validates the
  writer's output against the official XSD before re-parsing
  (`tests/support/roundtrip.py:106-125`, confirmed by the orchestrator).
- These cases are the only per-fixture check that each written ML 2.1, 3.0
  and 3.1 document is valid against the schema, the check CLAUDE.md's "SDMX-ML
  XSD validation" section describes.
- "The XSD-validity cases stay" names `test_input_fixture_is_xsd_valid`,
  which validates the input fixtures.
- `test_document_fidelity` compares documents without validating them, and
  `test_roundtrip_complete.py` validates nothing.
- The JSON `test_roundtrip_*` functions in `test_sdmx_json_writer.py` have no
  document-level guard. `test_document_fidelity` reads SDMX-ML only
  (`tests.md:73`). The audit proposed one whole-message JSON comparison per
  fixture, and the design dropped it.

**Change:**

- Add `test_written_fixture_is_xsd_valid[fixture]` in each ML writer file
  before the deletion, or keep one validating round trip per fixture.
- Add the JSON whole-message test before the JSON cases go.
- Name both in the Workstream 5 bullet.

### R3. The guard named for `test_storage_readers_round_trip.py` does not cover it

**Scope:** lines 249-251.

`test_every_field_survives_a_store_and_load` builds sentinels for top-level
fields only. Item lists and other generic types come back `Unsupported` and
are skipped (`tests/support/sentinels.py:150-194`). Deleting the file loses
these assertions from `test_storage_readers_round_trip.py`:

- the `DataConstraint` region's `include`, a key's `dimension_id` and its
  code set (101-105);
- nested categories A → A1 with their names (134-138);
- a `Categorisation` target's `item_id` (173);
- a `HierarchyAssociation`'s `linked_object.item_id` and
  `context_object is None` (211, 240);
- the items of an `AgencyScheme` and a `DataProviderScheme` (265-266,
  289-290);
- a `ProvisionAgreement`'s `data_provider.item_id` (323);
- a `RepresentationMap`'s `mappings` (354);
- the MSD attribute tree with `max_occurs is None` (385-389);
- a `MetadataAttribute` facet's min, max, start, end and decimals (431-436).

`test_store_round_trip.py`, a recursive census over `maximal.message()`, is
the closer guard. `maximal` holds default values, so the default-valued cases
stay uncovered.

**Change:** name `test_store_round_trip.py` as the covering guard. List the
assertions above and keep the nested and default-valued cases. Name the five
skipped classes (four fixed-id schemes and `MetadataSet`) and choose how the
sentinel builder covers them.

### R4. Workstreams 5 and 6 give contradictory rules for issue references in test docstrings

**Scope:** lines 277-279 and 303-314.

Workstream 5 keeps one line naming the issue for a regression test.
Workstream 6 allows no reference in any docstring, and its fourth arm of
`check_docstrings` fails on Workstream 5's result.

**Change:** state one rule.

### R5. Removing issue references relies on a route back to the issue that does not exist for older code

**Scope:** lines 305-307 and 486-490.

- GitHub's history starts at a single commit that imported sdmxlib 0.69.0
  (`justfile:576-577`).
- For any line older than 0.69.0, `git blame` and `git log -L` stop at that
  import commit, which names no issue.
- CLAUDE.md says the tree cites the GitLab tracker about 4,350 times
  (`CLAUDE.md:146-148`). For that code, the reference in the text is the only
  link to `history/gitlab/`.

**Change:** do one of the following, and restate the Risks mitigation to
match.

- Keep the GitLab-era references that predate the import commit, or move
  them into comments.
- Before any deletion, generate a lookup from file and line to each removed
  reference, and say where it is kept.

### R6. The order of the workstreams contradicts the dependencies they state

**Scope:** lines 400-410.

- **Workstream 3.** Line 401 lets it run in any order, and lines 403-404 make
  its hoists wait for Workstream 4. Per `suppressions.md:76`, the 14 hoist
  today. Only the import into `builders` at `local/registry.py:1754` waits
  on Workstream 4.
- **Item 1.1 needs D6.** Its recommended outcome, dropping `DataStore`,
  removes a name from `sl.*`. That is an API break outside Workstream 7.
- **Workstream 4 breaks public module paths.**
  - `storage.__all__` exports `lazy` and `readers`
    (`storage/__init__.py:25, 30-39`), and 52 test files import
    `sdmxlib.storage.lazy`.
  - `model/convert.py` is public.
  - The Risks bullet at line 481 ("touch only private modules") is wrong.
- **Workstreams 4 and 5 collide.** Workstream 5 moves the test files that
  Workstream 4's module moves force edits to: `storage.lazy` and
  `query._edges` imports.
- **The Workstream 7 branch collides with Workstreams 4 and 6.**
  - Workstream 4 splits `local/registry.py` and moves `Select` to
    `query/_select.py`.
  - Workstream 6 converts `?` placeholders file by file over the same files.
  - Workstream 7 edits all of them on a long-lived branch.
- **Interim releases.** The plan does not say whether `main` ships releases
  while Workstreams 2-6 land.

**Change:**

- List each real dependency.
- Move the public part of items 1.1 and 4 into Workstream 7.
- Cut the Workstream 7 branch after Workstream 4 and the SQL and exception
  PRs of Workstream 6 merge, and say how often it rebases onto `main`.

### R7. Moving `storage/lazy.py` into `local/` creates a `storage`/`local` cycle

**Scope:** lines 205-207.

`storage/readers.get_artefact` builds the lazy facades. After the move,
`storage.readers` imports `local`. The audit's own plan (`layout.md:143-151`)
covers this with two steps that the design leaves out:

- stop the eager import of `readers`;
- give `get_artefact`'s two lazy branches a facade factory that
  `local.registry` supplies.

**Change:**

- State that `storage/__init__.py` stops importing both `lazy` and `readers`.
- Specify how `get_artefact` obtains the facades.
- Say whether `sdmxlib.storage.lazy` keeps a re-export or breaks, and if it
  breaks, add a `docs/upgrading.md` entry.

### R8. The cache bullet cannot be carried out with `SingleFlight`

**Scope:** lines 296-297.

- `SingleFlight` records that a key ran and discards the work's return value.
  It has no getter (`src/sdmxlib/_singleflight.py:13-17, 74-89`, confirmed by
  the orchestrator).
- All three caches hold values:
  - `_settled` maps the latest version to a pinned URN;
  - `_freshness` maps a key to a `Freshness`, read at `client.py:573`;
  - `_refused` maps a URN to a `Refusal`. `_raise_if_refused` iterates it
    (`registry.py:493-508`), and the public `RestRegistry.refused` property
    returns it (403-411).
- Bounding `_refused` with eviction drops refusals. `.refused` would show
  fewer entries, and `get` would stop raising the reason. That is new
  behaviour, which the Non-goals rule out.

**Change:**

- Choose the mechanism for `_settled` and `_freshness`: the
  `_FIFOCache` value cache, or a value variant of `SingleFlight`.
- Tie `_refused` to a lifecycle (cleared on close or refetch) instead of
  evicting by FIFO.
- Correct "(unbounded today)".

### R9. The layout size targets are out of reach with the planned splits

**Scope:** metric rows 439-440 and lines 216-223.

The audit's own sizes after the splits (`layout.md:257, 295, 315, 327`) are:

- `validation.py`, about 1,600 lines;
- `local/registry.py`, about 2,240;
- `query.py`, about 1,970;
- the new `formats/serialisable.py`, about 1,770.

Only `_common.py` drops below 1,500, so the count stays near 16 against a
target of 11 or fewer. The Non-goals keep `query/_expr.py` (3,151 lines), and
nothing touches `storage/writers.py` (3,134) or `storage/readers.py` (3,077),
so a largest module of 2,500 lines or fewer is out of reach.

**Change:** set targets the planned work reaches, or add the splits that
reach these targets.

## Majors

- **R10. The fourth `check_docstrings` arm reaches the wrong trees and is
  unguarded until the end (lines 315-318).**
  - `TARGETS = ("src", "cli/src")` (`tools/check_docstrings.py:54-57`), and
    the existing arms read every line, so a docstring-only arm needs AST
    parsing.
  - The design must rule on `#:` attribute comments and on full Markdown
    links.
  - `test_every_arm_is_registered` (`test_check_docstrings.py:117-128`) pins
    three arms, CLAUDE.md says "Three arms", and the sabotage helper writes
    under `src` only (`:38-43`).
  - The line 303-305 list omits `cli/src` and `fuzz/`.
  - "Lands with the last cleanup PR" leaves the cleanup unguarded for months.
    Until the CLAUDE.md edit lands, CLAUDE.md still tells agents to keep
    references.
  - Land the CLAUDE.md edit first, add a falling ratchet in `just check`
    over the arm's full scope, and replace it with the arm at zero.
- **R11. The new rule breaks `tests/unit/test_rendered_docstrings.py`.** That
  test enforces "link in full or leave it out" through `check_prose.ISSUE_RE`.
  Its line 81 asserts that `edition._overlay.apply_overlays` carries the full
  link `issues/19`. Say whether the test is rewritten or deleted, and share
  one reference regex; `ISSUE_RE` lacks `!N` and `%N`.
- **R12. The rule conflicts with more of CLAUDE.md than the "Issue
  references" section.**
  - Oracle rule 2 (`CLAUDE.md:393-399`) requires citing the issue where
    behaviour is surprising, and `tests/support/oracle.py:172-208` does so
    for #222.
  - The keep-list for comments omits "an open limitation or follow-up".
- **R13. A ratchet that runs only in `just quality` guards nothing (lines 319,
  415, 452).** `just quality` is outside `check`, `ci-fast` and `ci`. Put the
  ratchet on comment references in `just check`.
- **R14. The "used to" guard (line 453) does not exist and cannot work as a
  fixed phrase.** `check_prose` has no such arm. Its phrase list must match
  only sure violations (`check_prose.py:52-54`). "Used to" is often
  instrumental, at these sites among others:
  - `builders/contentconstraint.py:89`;
  - `sdmx_json/data_v1.py:101` and `data_v2.py:122`;
  - `sdmx_json/writer.py:227`;
  - `sdmx_ml/_common.py:625` and `_v3_writer.py:1566`;
  - `model/diff.py:33`.

  Define narrow patterns with a sabotage test, or report the metric.
- **R15. Verification and Risks name checks that cannot run.**
  - `-p randomly` fails to load, because pytest-randomly is not installed.
  - `just mutate-module` on the writer modules stops with "no mutants match".
    No writer module is in `only_mutate` (`pyproject.toml:215-237`;
    `justfile:315-328`), and widening the scope forces a full stats
    recollection. Use `just mutate-area MODULE TESTS` and state a threshold.
  - The check of `_KNOWN_LOSSY` proves nothing, because the table is empty
    (`test_document_fidelity.py:59-65`). The equivalences in
    `tests/support/fidelity.py` are what exempt fields from the comparison.
  - `.git-blame-ignore-revs` does not exist. `blame.ignoreRevsFile` is set
    per clone. The rename of regression tests at line 312 changes code, so
    those PRs are not mechanical.
  - The "reference machine" is undefined.
- **R16. The PLC0415 reasoning and the suppression arithmetic are wrong
  (lines 166-170, 198, 430-431).**
  - Several of the 14 hoists have nothing to do with `storage`/`query`:
    - the CSV reader at `api/registry.py:1361`;
    - attrs at `query/_execute.py:92`;
    - polars at `query/query.py:151` and `:359`;
    - duckdb at `query/schema.py:27`;
    - two redundant imports.
  - The text says the `local`/`builders` edge both stays and goes, so the
    target is 1, not 2.
  - The 49-to-19 total needs the merge of `bad-return` from 4 to 3 in
    `api/session.py`'s `_held[T]`, which the design leaves out.
  - The new S608 line suppression adds a site.
  - As written, the steps reach about 20-21 suppressions.
- **R17. The protocol for `builders` is open, and one option cannot work
  (lines 208-209).** `RegistryReader` has only `get` and `__contains__`
  (`model/registry.py:116`). The builders use:
  - `binding_for` and `connection` (`contentconstraint.py:116, 125, 261,
    270`);
  - `availability` (`:408`);
  - `isinstance(registry, LocalRegistry)` (`:406`);
  - the private `_msd_urn_behind` (`metadata_annotation.py:108`).

  Name the protocol and its members, or move `build_component_availability`
  into `local/`.
- **R18. Item 1.2 leaves the mechanism and the helper's home open (line
  137).** `local/object_store.sql_literal` lives above `storage`, so
  importing it from `storage/_trim.py` breaks the layering. Say where the
  helper lives and state per statement whether the value is bound or
  quoted. Check whether DuckDB binds a parameter in `ATTACH` or
  `SET temp_directory`. Include `_trim.py:121`.
- **R19. Item 1.3 names no class (line 138).** Changing the category also
  changes behaviour for anyone filtering `RuntimeWarning`. Name the class,
  its module and whether `sl` exports it.
- **R20. Deleting `_UNWRITABLE` breaks tests the design does not mention
  (lines 148-153).** These import it:
  - `test_closed_world.py:41`;
  - `test_field_coverage.py:57`;
  - `test_properties_roundtrip.py:64`, which also parametrizes over it at
    701-830.

  `im_rules.py:993` lists `_check_writer_coverage`. List every test and
  `im_rules` change.
- **R21. The `Any` figure and its guard are wrong (lines 225-226, row 446).**
  The move leaves 9 `Any` in `model/`. `check-any` counts all of `src/`, so
  it cannot guard a figure for `model/` alone. `model/__init__.py:5`
  re-exports `convert`, so the move would make `model` import `formats`.
  Make the move conditional on D7.
- **R22. The vulture guard misses `tests/support` and the tools are not
  installed (lines 156-159, rows 427, 444, 445).**
  - The audit ran vulture at 60 % confidence and the guard runs at 80 %.
  - The design does not define "render API".
  - Add `vulture` and `radon` to the dev group with upper bounds, and name
    the allow-list file.
- **R23. Item 1.9 changes configuration that D1 does not cover (line 144).**
  It edits `project-includes` in `pyrefly.toml` and the `lint`, `checkfmt`
  and `fmt` paths in the justfile. The design also leaves open whether
  `tools/` gets per-file ignores like `bench/`. Line 192's "7 are stale"
  undercounts: taken one by one, more than 20 comment counts in the two files
  are stale.
- **R24. Workstream 7 items cannot be implemented without more decisions.**
  - **Five local lookups.** They are unnamed. Four of them are deleted
    elsewhere in the plan (`api.md:179-181`).
  - **About 25 names.** §3.1 lists 43 names. `RowKind`, `Session` and
    `SupportsGet` are not among them.
  - **116 bool parameters.** There is no list and no rule for which 10 stay.
  - **D2 is incomplete.** It misses the `agency_id` members of the
    `Maintainable` and `SdmxRef` protocols
    (`model/collections.py:98-101`, `model/ref.py:36-39`) and the
    `"agency_id"` key in `convert.py:320, 339`.
  - **The enumeration row.** Dropping 3 of the 9 leaves 6, against a target
    of 4. The fate of `codes` and `representation()` is open.
  - **`versions.py`.** It holds `strip_leading_zeros`, reachable only as
    `sl.versions.strip_leading_zeros`.
  - **The public module set.** It excludes `query` and `model`, which the
    demoted names and the siblings use.
  - **Docs and CLAUDE.md.** About 65 hits on removed names in the user docs,
    plus CLAUDE.md's examples (`.codes`, `sl.item`), are out of scope as
    written.
  - **Sibling coordination.** The design names no exact grep, no filing
    date, no pre-release pin, no owner of the version ranges, and no fallback
    if a sibling cannot move.

## Nits

- **R25.** The `ml3` parity bullet (lines 252-253) describes tests that are
  in other files. The discrimination check is `test_ml3_fork_drift.py:149`,
  and the per-flag test is at `:164`. `test_ml3_writer_parity.py` compares
  vocabularies (452-531). List which of its 9 functions stay.
- **R26.** The JSON speed-up (lines 261-263) has no equivalence check across
  the 2,579 verdicts and no plan for shapes with no enclosing artefact, such
  as `meta/sender/id` (`test_json_read_assumptions.py:176`).
- **R27.** The test layout move (lines 275-277) needs these edits listed:
  - `__init__.py` in each new directory;
  - `SELF_EXEMPT` in `tools/check_indexes.py:134-139`;
  - the node IDs in `tests/support/im_rules.py` and
    `test_im_rule_census.py:252-266`;
  - the test paths cited in CLAUDE.md, the EGM.md files, the justfile,
    `tools/mutate_*.py` and `ruff.toml:146`, a protected file.
- **R28.** The exception families differ between Workstream 6 (three) and D5
  (five), and none of the 31 classes is assigned to a family.
- **R29.** The SQL bullet says both "new and touched code" and "the 249
  convert". No metric row tracks it.
- **R30.** Item 1.5's either/or: the predicate-kind count is module-wide in
  `test_properties_query_code.py:312-340`. The gap is the missing properties
  for `q.hcode.code` and `q.hcode.level` (`query/accessors.py:739-798`).
  Choose to add the properties.
- **R31.** Item 1.7 offers a tier that does not exist: no gate tier installs
  `bench-compete`. The recorded-oracle pattern of
  `tests/integration/test_pysdmx_oracle.py` fits.
- **R32.** The "about 850 lines" removed by duplication (line 229) against
  the audit's 300 + 330 + 110 + 32 = 772. The 15 copies include
  `put_structure_map`, which writes no organisation scheme.
- **R33.** `model/_tree.py:343` already defines `descendants_map`. Say
  whether the new function is that one.
- **R34.** The TRY004 fix rewrites `_resolve_key_slot_ids`
  (`contentconstraint.py:328-345`) and is longer than one line. Two more
  redundant imports exist at `local/registry.py:1680` and
  `query/query.py:359`.
- **R35.** A ratchet cannot recognise skips "on static fixtures" (line 426).
  Report the metric instead.
- **R36.** Name the typing probes (`tests/typing/probe_registry_expect.py`,
  `probe_codelist_like.py`) before deleting the `isinstance` tests (line
  256).
- **R37.** Collection-time filtering (line 269) should assert that the
  filtered classes appear in the populated graph
  (`test_refshape_agrees_with_reflection.py:183`).
- **R38.** "Before its issue starts" (lines 98-100, 414) gives no step for
  changing an issue's target when the re-measured figure differs.

## Style findings in DetailedRange

From the shared style pass; the full text is in `critic_report.md`, entries
S-D1 to S-D33. The majors there are:

- the ratchet set and where it runs (S-D1);
- "guard" in Goal 3 against the Guard column (S-D2);
- the colon reveal at line 319 (S-D3);
- the contradiction between Workstreams 5 and 6 (S-D4);
- the dropped "open limitation" category (S-D5);
- the cycle count at lines 168-170 (S-D6);
- item 1.5's unconditioned branches (S-D7);
- the unnamed milestone at line 112 (S-D8);
- the enumeration row's missing members (S-D9);
- the unsourced "A `str` is not identity" (S-D10).
