# Consolidated EGM review: quality pass

- **Target:** `docs/design/quality-pass.md` (504 lines; FeatureRange 1..101,
  DetailedRange 102..504; the critic stage read 1..504)
- **Commit:** efe22a6d on `docs/quality-pass-design`; the design measures
  `main` at 40ded75e
- **Mode:** consolidated report, all five stages, no checkpoints
- **GoldfishContext:**
  - CLAUDE.md;
  - the five audit reports in
    `docs/design/evidence/quality-audit-2026-12-17/`;
  - the source, the tests and the tools;
  - the sibling checkouts, read-only.
- **Date:** 2026-12-17

## Verdict

The design cannot be approved as written. It needs a narrower scope and a
corrected statement of the current tree before its workstreams become
issues.

The diagnosis in the Problem section holds. The gate checks each change and
never the whole tree, and most of the agents' raw counts survived
re-measurement. The trouble is that one milestone carries five kinds of work:

- non-breaking cleanup;
- new guards;
- a breaking redesign of the public API;
- a campaign of test deletions;
- a change to a project rule.

Most of the 212 raw findings come from that mix, or from figures the design
restated wrongly from the evidence.

Four problems block it:

- **A1.** Breaking API changes sit in Workstreams 1, 4 and 7, so the claim
  that "only Workstream 7 changes the public API" is false. Workstream 7 is a
  separate design.
- **A2.** Workstream 5 deletes tests whose assertions the named guards do not
  make.
- **A3.** The new issue-reference rule contradicts Workstream 5 and
  CLAUDE.md. It also removes the only route back to the issue for code older
  than 0.69.0.
- **A4.** Several statements of the current tree contradict the code,
  including the Method section's own hand correction.

| Stage | Report | Blocker | Major | Nit |
|---|---|---:|---:|---:|
| 5 Initial zoom out | `zoom_out_report.md` | 0 | 9 | 6 |
| 6 Comprehension | `comprehension_report.md` | 4 | 21 | 10 |
| 7 Critic (design, structural, style) | `critic_report.md` | 3 | 47 | 53 |
| 8 Intermediate zoom out | `intermediate_zoom_out_report.md` | 3 | 8 | 1 |
| 9 Implementation readiness (readiness, codebase details ×2, style) | `implementation_readiness_report.md` | 9 | 24 | 14 |

The raw findings consolidate into 4 blockers, 12 majors and 5 nit groups.
Stage 8 downgraded some earlier blockers, and this report follows it for
three of them:

- the missing Alternatives section (critic D-B1 and S-B1) becomes major M10;
- the unreachable size targets (Stage 6 B2, Stage 9 R9) fold into major M1;
- the undefined metrics (Stage 6 B3) fold into major M2.

The cheaper fix for each of these is to delete or narrow, so none of them
blocks.

**Checked by the orchestrator against the source:**

- **Writer output is validated against the XSD.** `roundtrip_xml` validates
  the writer's output (`tests/support/roundtrip.py:106-125`). The ML
  round-trip cases the design deletes are the per-fixture check on written
  output.
- **The fidelity exemption tables are empty.** `_KNOWN_LOSSY` and
  `_REFUSED_ON_WRITE` are both empty dicts
  (`tests/unit/test_document_fidelity.py:53-65`), so the Risks check at
  lines 472-473 passes for any deletion.
- **The parity file.** `tests/unit/test_ml3_writer_parity.py` has 8 test
  functions (lines 452-531), none of which compares function by function.
  The check that each shared class carries the implementation is
  `test_ml3_fork_drift.py:146-158`.
- **`SingleFlight` keeps no values.** It discards the return value of its
  work (`src/sdmxlib/_singleflight.py:13-17, 74-89`).
- **`just mutate-module`.** It works only on modules in `only_mutate`
  (`justfile:315-328`), and no writer module is listed
  (`pyproject.toml:215-237`).
- **Missing dev dependencies.** `pyproject.toml` lacks `vulture`, `radon` and
  `pytest-randomly`.
- **"Used to" in `src/`.** There are 86 hits. Several are instrumental
  ("Language tag used to pick", `sdmx_json/data_v1.py:101`), so a fixed
  phrase in `check_prose` would flag correct text.
- **`serialize(`.** It appears 290 times in 88 test files, which Workstream
  7's removal of `serialize` would touch while Workstream 5 moves those
  files.
- **`sdmxlib.storage.lazy`.** 28 files under `tests/` import it; Stage 9's
  figure of 52 is wrong.
- **`.git-blame-ignore-revs`.** It does not exist yet, as the design says.

**Coverage limits:**

- No reviewer could run pyrefly, ruff or pytest. Three claims rest on the
  audit's runs:
  - `class Ref[T_co]` checks clean;
  - removing `SdmxUrn`'s UP046 suppression gives 148 errors;
  - the six TEMPORARY rules hold 9,288 findings.
- The counts of SQL `?` placeholders (249), unannotated `getattr` receivers
  (43) and narrative "used to" (46) could be checked only to within the
  right order of magnitude.
- The sibling call-site counts came from grepping the read-only checkouts.

## 🔴 Blockers

### A1. Take the breaking API work out of this milestone

**Design:** lines 47-56, 104-106, 136, 225-227, 326-379, 383-396, 408-410,
479-483.

**Evidence:**

- Three changes outside Workstream 7 also break the public API:
  - Item 1.1's recommended answer to D6 drops `DataStore`, which is in
    `sl.*`. `WriteSource` from the same module is used by statcatlib
    (`sources/sdmx.py:24`, `store/working_copy.py:96`).
    `docs/cookbook/federation.md:424-428` presents `DataStore` as the
    extension point for other backends.
  - Workstream 4's `model/convert.py` move with D7 makes `to_dict` and
    `from_dict` internal. Both are in `sl.*`, and
    `docs/building_tutorial.md:477-538` teaches `from_dict`.
  - Workstream 4's `storage/lazy.py` move changes a path that
    `storage.__all__` exports (`storage/__init__.py:25, 30-39`) and
    `docs/api.md` renders (928, 970).
- The Risks bullet at lines 481-483 ("touch only private modules") is
  therefore false. Its re-export of `model/validation.py` contradicts
  `docs/upgrading.md:6-9` ("ships no deprecation shims").
- Workstream 7 carries design work of its own:
  - a new rule for validation ("`validate*` raises; `check*` returns
    findings");
  - a SQL fast path inside `LazyCodelist`, against the Non-goal on
    performance;
  - refusing `str` in the local lookups, which changes behaviour.
- D9 conflicts with CLAUDE.md, which leaves module-level privacy out of the
  public/private rule (`CLAUDE.md:820-823`).
- The proposed public module set excludes `model` and `query`. statcatlib
  imports `model.*` about 90 times (`api.md:280`).
- The demotions conflict with `test_public_surface.py:173-248`, which fails
  when a type in a public signature cannot be imported from an exported
  namespace.
- Goal 4 needs the siblings to move in one release. The Non-goal at lines
  70-72 says the siblings belong to other maintainers, so the milestone cannot
  close on its own.

**Change to the design:**

- Move Workstream 7, D2-D4, D6's "drop" branch, D7, D9, the D5 exception
  families, and the moves of `storage/lazy.py` and `model/convert.py` into a
  separate public-API design. That design gets its own sections on breaking
  changes and the siblings.
- Rewrite Goal 4 and lines 104-106 to state that this milestone changes no
  public name or public module path.
- Guard that statement with a snapshot test of the names in `sl.__all__`.
- Change item 1.1 to "realign the protocol and add a conformance test".
- Delete the re-export promise at line 482.

**Sources:** Stage 5 M1, M2, M8; Stage 6 M16-M18; critic D-M9, D-M12-D-M16,
S-M1; Stage 8 Z1; Stage 9 R6, R24.

### A2. Make every test deletion name a guard that asserts the same thing

**Design:** lines 91-96, 245-257, 470-475, 500-501.

**Evidence:**

- **The output validation goes.** The ML `test_roundtrip_*` cases validate
  the writer's output against the XSD (`tests/support/roundtrip.py:124`).
  "The XSD-validity cases stay" keeps only `test_input_fixture_is_xsd_valid`,
  which validates input. `test_document_fidelity` validates nothing.
- **The JSON writer loses its cover.**
  - `test_document_fidelity` reads SDMX-ML only (`test_document_fidelity.py:68`;
    `tests.md:73`).
  - The JSON cases assert groups, attribute usage and attachment, the time
    dimension, nested categories and categorisations
    (`test_sdmx_json_writer.py:162-251`).
  - The property guard and the strategies generate none of these
    (`test_roundtrip_property_guard.py:367-374`; `strategies.py:580-634`).
  - The audit recommended collapsing the JSON cases into one whole-message
    test (`tests.md:70-80`). The design deletes them instead.
- **The `.resolved` assertions go.** These have no cover:
  - `test_sdmx_json_writer.py:213-219, 262-268`;
  - `test_roundtrip_complete.py:251`.
- **The storage-reader cases go.** `test_every_field_survives_a_store_and_load`
  skips item lists (`tests/support/sentinels.py:150-194`) and sets every
  field to a non-default value. Deleting `test_storage_readers_round_trip.py`
  therefore loses:
  - the constraint regions;
  - nested categories;
  - the item-id targets;
  - `context_object is None`;
  - `max_occurs is None`;
  - the facet bounds (lines 101-436 of that file).
- **The parity paragraph describes tests that are elsewhere.** See A4.
- **The Risks and Verification checks prove nothing or cannot run.**
  - `_KNOWN_LOSSY` is empty.
  - The real exemptions are `fidelity.compare`'s normalisations (it ignores
    `Header`, additions and order: `fidelity.py:51, 63-67, 223-239`),
    `KNOWN_GAPS`, and `KNOWN_LOSSES` (`test_field_coverage.py:580-712`).
  - `just mutate-module` cannot reach the writer modules.

**Change to the design:**

- Add one rule to Workstream 5: "A deletion PR maps every deleted assertion
  to a covering assertion by file:line. No cover, no deletion."
- Name `test_store_round_trip.py` and `test_field_coverage.py` among the
  covers.
- Keep, or add before deleting:
  - a `test_written_fixture_is_xsd_valid[fixture]` in each ML writer file;
  - one whole-message JSON round trip per fixture;
  - the `.resolved` cases;
  - the default-valued and nested storage-reader cases.
- Replace the `_KNOWN_LOSSY` check with a check against `compare`'s
  normalisations and `KNOWN_LOSSES`.
- Replace `just mutate-module` with `just mutate-area MODULE TESTS` over the
  same test list before and after, minus the deleted files. State an
  acceptance criterion.
- File the critic's larger additions as follow-up issues: an ml31 driver for
  the property guard, the three orphan `KNOWN_GAPS` entries, and mutation
  over seven modules.

**Sources:** critic D-B2, D-M1-D-M3; Stage 6 M12; Stage 8 Z2; Stage 9 R2, R3,
R15, R25.

### A3. Replace the issue-reference ban with enforcement of the current rule, or make the ban a decision with its gaps closed

**Design:** lines 35-36, 124, 277-279, 300-324, 451-452, 486-490.

**Evidence:**

- **Workstreams 5 and 6 contradict each other.**
  - Lines 277-279 keep "one line naming the issue" for a regression test.
  - Lines 303-314 allow no reference in any docstring, so the fourth
    `check_docstrings` arm fails on Workstream 5's result.
  - Both workstreams rewrite the same test docstrings, in parallel.
- **The rule conflicts with CLAUDE.md in three places.**
  - `CLAUDE.md:159-168` keeps a reference for an open limitation or
    follow-up, a recorded measurement or decision, or a test pinning a
    regression. The design's keep-list for comments drops "open limitation".
  - Oracle rule 2 (`CLAUDE.md:393-399`) requires citing the issue for
    surprising behaviour, and `tests/support/oracle.py:172-208` and
    `hierarchy_oracle.py:22, 164-192` do so.
  - The audit's example of a reference kept for a good reason is a docstring:
    the #380 measurement in the docstring of `istring_sql`
    (`storage/resolve.py:49-58`; `consistency.md:285-288`).
  - Public docstrings that cite open limitations lose the link users see in
    the rendered API reference. A reader of an installed wheel cannot run
    `git blame`.
- **The route back to the issue fails for older code.** GitHub's history
  starts at one commit importing sdmxlib 0.69.0 (`justfile:576-578`). For
  older lines, `git blame` and `git log -L` stop at a commit that names no
  issue. CLAUDE.md counts about 4,350 GitLab references in the tree.
- **The figures are not in the evidence.** None of 2,601, 969, 1,502, 1,588
  or 918 appears in it, and 969 + 1,502 + 41 + 49 = 2,561.
  `consistency.md:216-224` gives 820 bare `#N` in `src/` docstrings.
- **The guard as designed misses its scope and leaves a gap.**
  - `tools/check_docstrings.py:54-57` scans `src` and `cli/src` only.
  - Its arms read every line, so a fourth arm built the same way flags
    comments.
  - `test_check_docstrings.py:117-128` pins three arms.
  - `test_rendered_docstrings.py:81` asserts that a full link is present.
  - The arm lands last, so the cleanup goes unguarded for its whole length.
- **The ratchets overlap.** The Workstream 0 ratchet on "bare `#N` in public
  docstrings" (line 124) duplicates the arm, and the ratchet on comment
  references sits in `just quality`, which is outside the gate.
- **The current rule removes most of the count.** `consistency.md:230-236`
  finds that most references are provenance tags, which GH-85 already
  forbids.

**Change to the design:** choose one of the following.

- **(a) Recommended by Stage 8.** Enforce CLAUDE.md's current rule.
  - Remove the provenance tags.
  - Remove bare `#N` from public docstrings.
  - Guard it with an AST-based check over docstrings, sharing one reference
    regex with `check_prose` and covering `!N` and `%N`.
  - Delete the sentence at lines 277-279 and Workstream 6's ban.
- **(b) Keep the ban as a new decision, D10.** Close these gaps first:
  - keep or relocate GitLab-era references to code older than 0.69.0, or
    generate a lookup from file and line to each removed reference;
  - restate oracle rule 2 and the "open limitation" case;
  - land the CLAUDE.md edit first;
  - ratchet every docstring reference in `just check` until the arm lands;
  - widen the arm's targets to `tests`, `tools`, `bench`, `cli/src` and
    `fuzz`;
  - rewrite `test_rendered_docstrings.py`;
  - put the measured counts and their method in `consistency.md` §4.

Under either option, remove the ratchet at line 124.

**Sources:** Stage 5 M4-M6; Stage 6 B1, M4; critic D-M7, S-D4, S-D5; Stage 8
Z3; Stage 9 R4, R5, R10-R13.

### A4. Correct the statements of the current tree that the code contradicts

**Design:** lines 29-45, 81, 91-96, 139, 166-170, 198, 207, 225-226, 252-253,
297, 304-311, 389-393, 454.

**Evidence, each checked against the source:**

| Design says | The code says |
|---|---|
| 26 RST `::` sites (39, 139, 454) | 32 lines in 10 files, all in docstrings. Method's own hand check (line 81) is right. |
| Deferred imports hide the `model`/`_facets` cycle (30-31) | Both edges are module-level: `model/validation.py:31` and `_facets.py:25` |
| `storage/lazy.py`'s one consumer is in `local/` (207) | `storage/readers.py:145` imports it at module level; `query/accessors.py:106` under `TYPE_CHECKING` |
| Moving `convert.py` takes `model/`'s `Any` from 14 to about 5 (225-226) | `convert.py` holds 5 of the 14, so 9 remain. The audit paired the move with a change to `collections.to_dict` that the design dropped. |
| `_settled`, `_freshness`, `_refused` are unbounded (297) | `_settled` is bounded at 256 and `_freshness` by `freshness_size`; only `_refused` is unbounded |
| The parity file holds the discrimination check and per-function comparisons (91-96, 252) | The check is `test_ml3_fork_drift.py:146-158`. The per-flag test is at `:164`. The parity file holds 8 vocabulary and marker tests. |
| 14 hoists wait on Workstream 4; "two real cycles stay … which Workstream 4 removes" (166-170) | `suppressions.md:76` hoists all 14 today, at import time only, with the test suite unrun. `layout.md:153-155` ties about 6 of them to the `storage`/`query` fix. The target is 1. |
| 49 → 19 suppressions (198) | The bullets reach 20-21. The `bad-return` merge (4 → 3) is missing, and the S608 change adds a line suppression. |
| `DataStore` has one implementation (393) | Lines 44-45 and 136 name two |
| 11 sibling `.agency_id` sites; 35 `rest.py` lines (389, 391) | 12 sites and 31 lines |
| Issue references 2,601 = 969 + 1,502 + 41 + 49 (35-36, 304) | The parts sum to 2,561 |

**Change to the design:**

- Correct each row.
- For every figure that drives work, cite the evidence line.
- Move figures the design derives itself (the issue references, "about 850
  lines") into the evidence with their method, or delete them.
- Fill the Metrics "Today" column from the first run of the Workstream 0
  script, and state that a figure that differs on that run changes the issue's
  target.

**Sources:** Stage 6 M5, M10; critic D-M2, D-M14, S-F8, S-F9; Stage 8 Z5;
Stage 9's table of checked claims and R16.

## 🟡 Majors

### M1. Rebuild the Metrics table so that every row is reachable and owned

**Design:** lines 49-54, 412-466, 502-503.

**Evidence:**

- **The size targets cannot be met.**
  - The largest-module target (≤ 2,500 lines) fails while three modules stay
    over 3,000: `query/_expr.py` (3,151), which the Non-goals keep, and
    `storage/writers.py` (3,134) and `storage/readers.py` (3,077), which no
    item touches.
  - The audit's own sizes after the splits (`layout.md:257, 295, 315, 327`)
    leave about 15 modules over 1,500 lines against a target of ≤ 11.
- **Some rows have no owning work.**
  - No workstream lowers the radon row (445).
  - No item unifies the `get` signatures (row 462).
  - The `?` conversion, the `getattr` ratchet and the issue references in
    runtime messages have no rows.
- **Some targets are left open.** "Falling" (434, 452) has no end value, so
  the closing rule is undefined for those rows.
- **Goal 3 promises more guards than the table delivers.** Goal 3 promises a
  guard for each kind of finding, and 19 or more rows are "reported" only.
- **Some other targets need work the design does not list.**
  - Two tests take about 10.1-10.3 s and break the ≤ 10 s target
    (`tests.md:299-300`).
  - Removing about 25 names gives about 237 against a target of about 220.

**Change:**

- Add a Workstream column.
- Keep only rows with a guard or an owning item.
- Drop the size, radon and clone targets, or add the splits that reach them.
- Give each "falling" row an end value.
- Close the milestone when its issues are closed and its guards run in
  `just check`.
- Narrow Goals 1 and 3 to match.

**Sources:** Stage 5 M7; Stage 6 B2, M8, M9, M18; critic S-M5, S-M6,
S-D11-S-D13; Stage 8 Z4; Stage 9 R9.

### M2. Specify the Workstream 0 ratchets, starting from `count_any.py`

**Design:** lines 110-128, 193-194, 319, 415, 459, 491-492.

**Evidence:**

- **The existing ratchet already shows the pattern.** `tools/count_any.py`
  with `tools/any_baseline.txt` already ratchets in both directions with
  `--write`. Its test shows the pattern: tokenize plus AST, import by path,
  and must-count and must-not-count cases (`test_count_any.py:25-36,
  137-151`).
- **The design defines none of its ratchets.**
  - It gives no counting rule, baseline path, recipe, test or sabotage case.
  - "Kind" is ambiguous.
  - The `getattr` rule needs scope-aware AST analysis, and 43 is an upper
    bound.
- **The TEMPORARY-rule ratchet reads pyrefly output.**
  - Its counts need a second pyrefly run with an alternate configuration
    (`suppressions.md:222-223, 253-255`).
  - `check.yml` resolves dependencies fresh, so a pyrefly release inside the
    bound can fail the gate with no code change.
- **The two ratchet lists disagree.**
  - Rows 426, 431, 433 and 452 are marked "ratchet" and are missing from the
    Workstream 0 list.
  - The `getattr` ratchet has no row.
  - Line 319 puts one ratchet in `just quality`, which is outside `check`,
    `ci-fast` and `ci`.
- **The `sl.__all__` ratchet has two flaws.**
  - The count is a proxy (guard rule 4): swapping one name for another keeps
    it green.
  - A ratchet that can only fall blocks feature PRs that add a name.
- **The metric definitions live outside the design.** Clone clusters, radon
  grade, literal-only duplicate groups and the cross-package private names
  are defined only in the evidence, and the audit's scripts were not kept.

**Change:**

- State that Workstream 0 generalises `count_any.py`.
- Keep the ratchets that have an unambiguous rule: suppressions by rule code
  (counted with tokenize), `typing.cast`, and `# type: ignore` in `tests/`.
- Use pyrefly's `--baseline` for the TEMPORARY rules, or report them only.
- Report the `getattr` figure.
- Replace the `sl.__all__` count with a snapshot of the names.
- Run every ratchet in `just check`.
- State the policy for raising a baseline with a reason
  (`count_any.py:234-236`).
- Put the details of each ratchet in the Workstream 0 issue.

**Sources:** Stage 5 N1; Stage 6 B3, M1; critic D-M6, S-D1-S-D3; Stage 8 Z6;
Stage 9 R1.

### M3. Make each guard able to fail on its subject

**Design:** lines 156-159, 427, 432, 441-449, 453, 463-465, 491-492.

**Evidence:**

- **The vulture guard misses its subject.**
  - At 80 % confidence, vulture reports only unused imports, unused arguments
    and unreachable code. Unused functions, classes and attributes rate 60 %,
    which is the level at which the audit found them (`layout.md:441`).
  - Vulture never reports a module that nothing imports, such as
    `formats/_index.py`.
  - The guard runs over `src`, and row 427 is about `tests/support`.
  - Vulture is not a dependency.
- **The `check_prose` guard for "used to" does not exist.**
  - `check_prose`'s phrase list must match only sure violations
    (`check_prose.py:52-54`).
  - "Used to" is instrumental in at least 7 places in `src/`.
- **Several "test" guards start at zero and have no designed sabotage case**
  (guard rule 3). These are rows 424, 432, 442, 448, 449 and 463.
- **Row 465 loses its subject if the protocol is dropped.**
- **Row 432 has no definition of a "written reason".**
- **The security row is only reported.** Hand-quoted SQL (455) is
  "reported".

**Change:**

- Run vulture at 60 % over `src`, `tests/support`, `tools` and `bench`,
  with a whitelist file and a sabotage case. Add a check that every module is
  reachable by import.
- Add `vulture` as a dev dependency with an upper bound.
- Report the "used to" metric, or define narrow patterns with a sabotage
  test.
- For each "test" guard, name the test and its sabotage case in the owning
  workstream.
- Make row 455 a guard.

**Sources:** Stage 6 B4, M3; critic D-M5, D-M6; Stage 8 Z12; Stage 9 R14,
R22; orchestrator check on "used to".

### M4. Fix the moves that break the layering they set out to fix

**Design:** lines 204-211, 220, 225-227, 344.

**Evidence:**

- Moving `storage/lazy.py` into `local/` makes `storage.readers` import
  `local`. The audit's plan to avoid that (a facade factory, and no eager
  import of `readers`; `layout.md:143-151`) is missing.
- Moving serialisability to `formats/` while `validate(version=)` stays in
  `model` makes `model` import `formats`.
- Region A keeps wire checks (`validation.py:1276, 1300`) and uses helpers
  from region E.
- `model/__init__.py:5` re-exports `convert`.
- `RegistryReader` has only `get` and `__contains__`. `builders` uses these:
  - `binding_for` and `connection`;
  - `availability`;
  - `isinstance(registry, LocalRegistry)`;
  - the private `_msd_urn_behind` (`contentconstraint.py:116-408`;
    `metadata_annotation.py:108`).

**Change:**

- Split `validation.py` within `model/`.
- Move `build_component_availability` into `local/` (`suppressions.md:81-86`).
- Defer the `lazy.py` and `convert.py` moves to the API design (A1).
- Keep the `_facets` move. It makes visible an lxml dependency that `model`
  already has at import time.

**Sources:** critic D-M9-D-M11; Stage 6 M15, M17; Stage 8 Z7; Stage 9 R7,
R17, R21.

### M5. Give one list of dependencies in the Order section

**Design:** lines 104-106, 166-170, 294-295, 383-384, 398-410.

**Evidence:**

- **Workstream 3 against Workstream 4.** Step 2 runs Workstream 3 in any
  order, and step 3 says its hoists depend on Workstream 4. The evidence
  disagrees with itself on which hoists wait (`suppressions.md:76-77`
  against `layout.md:153-155`).
- **Workstream 6 waits on Workstreams 4 and 1.** Its `TYPE_CHECKING` item
  waits on Workstream 4, and its SQL path helper on item 1.2.
- **Workstream 5 against Workstream 4.**
  - Workstream 5 mirrors the subpackage layout that Workstream 4 changes.
  - Both workstreams edit the test files that import `storage.lazy` (28
    files) and `query._edges`.
- **The Workstream 7 branch collides with the rest.**
  - It edits `local/registry.py` and `query/query.py` while Workstream 4
    splits them and Workstream 6 rewrites their SQL.
  - Removing `serialize` touches 88 test files.
- **Decisions gate other workstreams.** D6 gates step 1 and D7 gates
  Workstream 4, so "the pass waits on the answer only for its own
  workstream" (383-384) is false.
- **Releases are unplanned.** The design does not say whether `main` ships
  releases in the meantime.

**Change:**

- Hoist once `just test` passes with the imports hoisted, and set the
  target to 1.
- Write one dependency list in the Order section.
- Add a "Blocks" column to the Decisions table.
- Make Workstream 5's layout move wait for Workstream 4's moves.
- If Workstream 7 stays, cut its branch after Workstreams 4 and 6 merge,
  and state a rebase policy.

**Sources:** Stage 5 M3; Stage 6 N6; critic S-M2; Stage 8 Z8; Stage 9 R6.

### M6. Drop the move of the caches onto `SingleFlight`

**Design:** lines 143, 296-299.

**Evidence:**

- `SingleFlight` records that a key ran and discards the value
  (`_singleflight.py:13-17, 74-89`).
- `_settled` and `_freshness` hold values, and both are already bounded
  (`api/registry.py:305-309`; `api/client.py:350-383`).
- `_refused` backs the public `RestRegistry.refused` and
  `_raise_if_refused` (`api/registry.py:403-411, 493-508`). Evicting from it
  changes what users see, which the Non-goals forbid.

**Change:**

- Delete the bullet, and keep item 1.8's correction of `caching.md`.
- File `_refused` as an issue about behaviour, with an invalidation tied to a
  lifecycle.
- Correct "(unbounded today)".

**Sources:** Stage 5 N6; critic D-M8; Stage 8 Z9; Stage 9 R8.

### M7. Make each decision answerable on its own

**Design:** lines 136-142, 186-197, 208, 294-295, 381-396.

**Evidence:**

- **D1 bundles changes that need separate approval** under CLAUDE.md's
  protected-files rule:
  - the `tools/` include in `pyrefly.toml` and the justfile paths (item 1.9);
  - the new S608 line suppression;
  - the two `bad-override` suppressions that move, which pyrefly reports
    correctly (`suppressions.md:99-102`);
  - the 23 `type: ignore` conversions;
  - the configuration the TEMPORARY-rule ratchet needs.
- **D3** rests on a call-site count nobody has taken.
- **D5** lists five exception families where line 286 lists three, and maps
  none of the 31 classes to a family.
- **D6** gives a wrong reason and leaves `WriteSource` homeless.
- **D7** says nothing calls the functions, and a tutorial teaches them. The
  two evidence reports disagree on it (`layout.md:73-82`, `api.md:131`).
- **D8** is an engineering measurement, as its own recommendation says.
- **D9** omits its sibling cost and its conflict with CLAUDE.md.
- **Four choices have no decision attached** (lines 140, 142, 208, 294-295).

**Change:**

- List each protected change under D1 on its own line.
- Measure D3's call sites before asking.
- Move D8 into Workstream 5.
- Resolve the four open choices in the text. The evidence answers three of
  them:
  - item 1.5: add the `q.hcode` properties;
  - item 1.7: the recorded-oracle pattern of `test_pysdmx_oracle.py`;
  - line 208: move the builders function.
- Move D2-D4, D6-D7 and D9 with A1.

**Sources:** Stage 5 M8; Stage 6 M19, M21; critic D-M14-D-M17, S-M8; Stage 8
Z10; Stage 9 R23, R28, R30, R31.

### M8. Make the Verification and Risks steps runnable

**Design:** lines 268, 272-273, 420, 470-503.

**Evidence:**

- **`-p randomly`** fails, because pytest-randomly is not installed.
- **`just mutate-module`** cannot reach the writer modules. Widening
  `only_mutate` forces a full stats recollection (`justfile:272-275`).
- **"Reference machine"** is undefined. Line 19 says 10 workers and line 420
  says `-n auto`.
- **`.git-blame-ignore-revs`** needs `blame.ignoreRevsFile` set in each
  clone. The Workstream 6 PRs rename tests and judge comments, so they are
  not mechanical.
- **The design gives two `git` commands:** `git log -L` (line 307) and
  `git log -S` (line 488).
- **No step reacts to a changed baseline.** When a re-measured figure
  differs, no step changes the issue's target (lines 98-100, 414).

**Change:**

- Add the dev dependencies with upper bounds, or name another way to
  randomise test order.
- Use `just mutate-area`.
- Define the machine and the command.
- List only text-only commits in `.git-blame-ignore-revs`.
- Say what a changed baseline does to an issue.

**Sources:** Stage 6 M7, N8, N9; critic S-F3, S-F10; Stage 9 R15, R38.

### M9. List what the test-layout move breaks, and check the collected count on every move

**Design:** lines 275-279, 424.

**Evidence:**

- **Moved tests can skip where they should fail.**
  - 26 files find their fixtures with
    `Path(__file__).parent.parent / "fixtures"`.
  - One directory deeper, an `rglob` finds nothing, and an empty parameter
    set skips the test where it should fail.
- **Hard-coded paths break.**
  - `tools/check_indexes.py:134-139` hard-codes
    `tests/unit/test_check_indexes.py`.
  - Pytest node IDs are stored in `tests/support/im_rules.py` and
    `test_im_rule_census.py:252-266`.
  - Test paths are cited in CLAUDE.md, the EGM.md files, the justfile,
    `tools/mutate_*.py` and `ruff.toml:146`, a protected file.
- **The target of 0 is unreachable as worded.** `__init__.py` and
  `conftest.py` stay at the top of `tests/unit`.
- **The mapping is undefined.** The design gives no mapping rule for a test
  of several subpackages, and does not list the 16 tooling files.

**Change:**

- Convert fixture paths to `tests.support.repo.ROOT` first.
- Require each move PR to show the same collected count before and after,
  with no new skips under `-rs`.
- List the files to modify, the protected `ruff.toml` among them.
- Count only `test_*.py` in row 424.
- Give the mapping rule, or link `tests.md` §3.3.
- Make the folds of small files optional.

**Sources:** Stage 6 M14; critic D-M4; Stage 8 Z9; Stage 9 R27.

### M10. Add a short Alternatives section

**Design:** lines 102-379.

**Evidence:** the evidence names four alternatives that the design drops
without a reason:

- pyrefly's `--baseline` (`suppressions.md:253-255`);
- an injected `FacetChecker` (`layout.md:133-136`);
- moving `build_component_availability` (`suppressions.md:81-86`);
- collapsing the JSON round trips into one test (`tests.md:70-80`).

The feature-spec standard requires that a spec record the options it
rejected (`language-tags.md:279` does).

**Change:** give each of the four alternatives one sentence, saying whether it
was taken or rejected and why. Choices as small as the test directory names
need no entry.

**Sources:** critic D-B1, S-B1 (downgraded per Stage 8); Stage 8 Z11.

### M11. Close the SQL gaps in item 1.2 and narrow the `$name` conversion

**Design:** lines 137, 287-290, 455.

**Evidence:**

- **The helper's home breaks the layering.**
  `local/object_store.sql_literal` lives above `storage`, so
  `storage/_trim.py` cannot import it.
- **Two literals are left out.**
  - `_trim.py:121` writes an unescaped `STORAGE_VERSION '{tag}'`.
  - `local/data_store.py:326-332` interpolates a caller-supplied `ATTACH`
    URL and a raw options clause, and `_split_attach_spec` (954-971) quotes
    nothing (`consistency.md:307-312`).
- **Binding is unchecked.** Whether DuckDB binds a parameter in `ATTACH` or
  `SET temp_directory` is unverified.
- **The `$name` bullet contradicts itself.** It says both "new and touched
  code" and "the 249 convert".
  - The conversion has no metric row.
  - CLAUDE.md only prefers `$name`.
  - Dynamic placeholder lists (`rest.py:183`) need generated names.

**Change:**

- Put the helper in `storage/` or `_duckdb.py`.
- State per statement whether its value is bound or quoted.
- Add `_trim.py:121` and the `ATTACH` path in `data_store.py`, or document the
  latter as a raw-SQL API.
- Limit `$name` to touched code.

**Sources:** Stage 6 N4, N5; critic D-M18; Stage 8 Z9; Stage 9 R18, R29.

### M12. Carry the Workstream 7 specifics into the API design

**Design:** lines 334-379.

These findings move with A1 and must be settled there.

- **The local lookups.** The five lookups that take a `str` are unnamed, and
  four of them are deleted elsewhere (`api.md:179-181`).
- **The names leaving `sl.*`.** "About 25" leaves the list open. §3.1 lists
  43, and `RowKind`, `Session` and `SupportsGet` are not among them.
- **The enumeration row.** Dropping 3 of 9 members leaves 6 against a target
  of 4. The fate of `codes` and `representation()` is open.
- **D2.** It misses the `agency_id` members of the `Maintainable` and
  `SdmxRef` protocols and the `"agency_id"` key in `convert.py`.
- **`versions.py`.** It holds `strip_leading_zeros`, which is reachable only
  at `sl.versions`.
- **The existing guard.** `test_public_surface.py` fails on the demotions.
- **The documentation.** About 65 hits in the user docs and CLAUDE.md's
  examples (`.codes`, `sl.item`) use removed names.
- **The siblings.** The design names no exact grep per change, no filing
  date, no pre-release pin and no fallback if a sibling cannot move.

**Sources:** Stage 6 M18; critic D-M13; Stage 9 R24.

## 🟢 Nits

- **N1. Prose against CLAUDE.md's writing style.**
  - Contrast by negation at lines 12-15 ("The gate checks … It does not
    check …").
  - A punchline at lines 62-63 ("Library performance is not.").
  - Framing by absence at line 29 and in the heading at line 68.
  - Colon reveals at lines 175-176, 192 and 319-320.
  - "Has lost" and "has drifted" narrate history (lines 21, 44).
  - Workstream headings should name the work (for example "Workstream 0: add
    the metrics script and ratchets").
  - Rewrites are in `critic_report.md` S-F1-S-F23 and S-D14-S-D33.
- **N2. Units and terms.**
  - Use one unit: test function or parametrized case (lines 20, 242, 422).
  - Use one term for the pyrefly entries: subtractions or rules.
  - Reconcile the duplication figures: 726 against 850 lines (and the audit's
    772).
  - Reconcile the agency spellings (3 against "four") and the exception
    families (three against five).
  - Expand "IM rules".
  - Define "the siblings" and "the six registries" at first use.
  - Use one arrow style.
  - Name `%4`. It resolves to the closed GitLab milestone "Cleanup
    follow-ups" (`history/gitlab/README.md:30`), which is not a coverage
    milestone.
- **N3. Small factual slips.**
  - There are four `descendants_map` variants, and `model/_tree.py:343`
    already defines one.
  - The TRY004 fix rewrites `_resolve_key_slot_ids` and is longer than one
    line.
  - Two more redundant imports exist (`local/registry.py:1680`,
    `query/query.py:359`).
  - Deleting `_UNWRITABLE` needs edits in `test_closed_world.py`,
    `test_field_coverage.py`, `test_properties_roundtrip.py` and
    `im_rules.py:993`.
  - `leaf_of` is the ninth uncalled helper and has no owner.
  - Item 1.3 names no warning class, and its line is 213.
  - "7 are stale" undercounts the stale comment counts in the two checker
    files.
  - The 15 per-type copies include `put_structure_map`, which writes no
    organisation scheme.
- **N4. Audit findings left out of the design.** Record these as follow-up
  issues or as turned down:
  - about 50 bounds that break guard rule 1, including the discrimination
    checks the design keeps (`test_document_fidelity.py:128`, `> 15`;
    `test_ml3_writer_parity.py:455`, `> 25`);
  - the divisor on Hypothesis examples, which contradicts CLAUDE.md's "full
    width" (`tests.md:222-248, 351-360`).
- **N5. Shape of the document.**
  - Give each item one owning workstream: path quoting (1.2 and 6), the
    `caching.md` table (1.8 and 6), and the test fixes (1.5-1.7 and 5).
  - Use one sub-structure across the workstreams.
  - Add anchors for the decision IDs.
  - Say that each issue body carries its share of the evidence.

## Traceability matrix

| Consolidated | Stage 5 | Stage 6 | Stage 7 | Stage 8 | Stage 9 |
|---|---|---|---|---|---|
| A1 | M1, M2, M8 | M16-M18 | D-M9, D-M12-D-M16, S-M1 | Z1 | R6, R24 |
| A2 | | M12 | D-B2, D-M1-D-M3 | Z2 | R2, R3, R15, R25 |
| A3 | M4-M6 | B1, M4 | D-M7, S-D4, S-D5 | Z3 | R4, R5, R10-R13 |
| A4 | M3 | M5, M10 | D-M2, D-M14, S-F8, S-F9, nits | Z5 | checked-claims table, R16 |
| M1 | M7 | B2, M8, M9, M18 | S-M5, S-M6, S-D11-S-D13 | Z4 | R9 |
| M2 | N1 | B3, M1 | D-M6, S-D1-S-D3 | Z6 | R1 |
| M3 | N2 | B4, M3 | D-M5, D-M6 | Z12 | R14, R22 |
| M4 | | M15, M17 | D-M9-D-M11 | Z7 | R7, R17, R21 |
| M5 | M3 | N6 | S-M2 | Z8 | R6 |
| M6 | N6 | | D-M8 | Z9 | R8 |
| M7 | M8 | M19, M21 | D-M14-D-M17, S-M8 | Z10 | R23, R28, R30, R31 |
| M8 | N4 | M7, N8, N9 | S-F3, S-F10, S-D32 | | R15, R38 |
| M9 | | M14 | D-M4 | Z9 | R27 |
| M10 | | | D-B1, S-B1 | Z11 | |
| M11 | | N4, N5 | D-M18 | Z9 | R18, R29 |
| M12 | | M18 | D-M13 | | R24 |
| N1 | | | S-F1, S-F5-S-F7, S-F14, S-D3, S-D14-S-D33 | | style |
| N2 | N5 | M6, M13, M20 | S-F2, S-F11-S-F23 | | |
| N3 | | M11, M21, N1 | design nits | | R19, R20, R32-R34 |
| N4 | | | D-M19 | | |
| N5 | | | S-M3, S-M4, structural nits | | R35-R37 |

## Answers to the questions in the review brief

- **Are the numeric and file:line claims true?** Most raw counts are. The
  errors are listed in A4, and they cluster where the design restated the
  evidence: the `::` count, the `_facets` cycle, the consumers of `lazy.py`,
  the `Any` arithmetic, the cache bounds, the issue-reference sums, and the
  parity correction.
- **Is each test deletion safe?** No, for three groups: the ML round trips
  (output validation), the JSON round trips, and the storage-reader round
  trip. The ml3 bullet points at tests that are elsewhere. See A2.
- **Are the scope and order sound?** The scope is too wide (A1). The order
  contradicts the stated dependencies (M5). Releasing the API breaks
  together is sound as an aim, but breaks in Workstreams 1 and 4 escape that
  release.
- **Can each guard fail?** Several cannot (M2, M3):
  - vulture at 80 %;
  - a ratchet in `just quality`;
  - a count of `sl.__all__`;
  - "used to" in `check_prose`;
  - a ratchet on checker output that moves with pyrefly releases;
  - "test" guards with no sabotage case.
- **Are D1-D9 answerable?** D1, D3, D6, D7, D8 and D9 need reframing, and
  four open choices need a decision (M7).
- **Does the issue-reference bullet hang together?** No. It contradicts
  Workstream 5, CLAUDE.md's "Issue references" section and oracle rule 2.
  Its route back to the issue fails for pre-0.69.0 code, its counts are
  outside the evidence, and its guard reads the wrong trees (A3).
- **Does the prose follow CLAUDE.md?** Mostly. The violations are listed in
  N1.
