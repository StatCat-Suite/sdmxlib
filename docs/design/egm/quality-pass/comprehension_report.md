# Stage 6: comprehension

**Target:** `docs/design/quality-pass.md`, commit efe22a6d. FeatureRange lines
1-101 (Problem, Goals, Non-goals, Method); DetailedRange lines 102-504
(workstreams, Decisions, Order, Metrics, Risks, Verification).
**Reviewer lens:** `egm-comprehension`, against the re-implementation standard
**Date:** 2026-12-17

**Verdict:** the design does not pass the re-implementation standard. It has 4
blockers, 21 majors and 10 nits.

A new contributor could finish items 1.2, 1.3, 1.6 and 1.8 of Workstream 1
from this document alone. Most other workstreams need one of two things: a
design choice the document leaves open, or a trip into an evidence report.
Several metric targets cannot be reached with the work the design lists.

## Blockers

### B1. Workstreams 5 and 6 give contradictory rules for issue references in test docstrings

**Scope:** lines 277-279 and 303-314.

- Line 278 says the history in test docstrings "gives way to one line naming
  the issue where the test pins a regression".
- Line 303 says no docstring carries an issue reference, and lines 312-314
  move a regression test's issue to a comment only when the issue holds the
  reproduction.
- The new fourth arm of `check_docstrings` (line 315) would fail on exactly
  the one-line references that Workstream 5 tells the contributor to write.
- Commit efe22a6d ("drop issue references from docstrings") suggests that
  Workstream 6 states the current intent and that lines 277-279 are left
  over from an earlier draft.

**Change:** rewrite lines 277-279 so that a test docstring keeps one line
saying what the test pins, with no issue reference, and point to Workstream
6's rule for comments.

### B2. The design cannot reach its target for the largest module

**Scope:** line 440, lines 64-67 and 216-223.

- The target is a largest hand-written module of at most 2,500 lines.
- Line 65 keeps `query/_expr.py` as it is, and that module has 3,151 lines
  (`layout.md:213`).
- `storage/writers.py` (3,134 lines) and `storage/readers.py` (3,077 lines)
  are not among the four splits. Workstream 4's duplication helpers take a
  few hundred lines out of them, short of the 600 or more each would need to
  lose.
- The target cannot be met, so the closing rule at line 502 either always
  fails or needs a recorded exception.

**Change:** restate the target, for example as "largest module outside the
Non-goals list ≤ 2,500", or add splits for `storage/writers.py` and
`storage/readers.py`.

### B3. A contributor cannot build the Workstream 0 metrics script from the design

**Scope:** lines 110-128, metric rows 428, 442, 443 and 445.

- The design defines none of these metrics:
  - "Clone clusters, Jaccard ≥ 0.8";
  - "radon grade D or worse";
  - "Literal-only duplicate test groups";
  - "Private names imported across subpackages";
  - "findings under each TEMPORARY pyrefly rule".
- The evidence README (line 6) says the agents' scripts under
  `audit/scratch/` were not kept.
- The settings of the clone detector exist only at `layout.md:12`. It uses
  normalised-AST 6-token shingles over functions of 15 lines or more, joins
  pairs by union-find, and excludes a nested function paired with its parent.
- The radon command (`uvx radon cc -s -n D src`) exists only at
  `layout.md:546`.
- Counting findings under a rule that is switched off needs a second pyrefly
  run with only the TEMPORARY rules on (`suppressions.md:222`). The design
  says neither this nor the names of the six rules:
  - `explicit-any-use`;
  - `partially-unknown-type`;
  - `unknown-attribute-access`;
  - `open-unpacking`;
  - `unknown-return-type`;
  - `implicit-any-lambda`.
- Every other workstream's done-check depends on this script, so a
  contributor cannot reproduce 19, 7, 105, 17 or 9,288.

**Change:** in Workstream 0, define each metric in a short entry giving the
tool or algorithm, its parameters and its scope. Name the six TEMPORARY rules
and say how findings under them are counted.

### B4. Several "test" and "ratchet" guards in the metrics table have no design behind them

**Scope:** lines 424-466 against the Design sections.

- No Design section describes the guard these rows name:
  - line 424, files directly in `tests/unit`, guarded by "test";
  - line 432, suppressions without a written reason, guarded by "test", with
    no definition of a written reason;
  - line 442, private names imported across subpackages, guarded by "test",
    though Workstream 4's only guard (line 213) is the acyclic import-graph
    test;
  - line 448, exception classes outside one root, guarded by "test";
  - line 449, warnings outside `SdmxWarning`, guarded by "test";
  - line 463, registry lookups that accept a bare `str`, guarded by "test".
- Line 465 (protocols their implementations do not satisfy, guarded by
  "test") depends on D6. Item 1.1 adds a conformance test only if the
  protocol is realigned, and D6 recommends dropping it, which leaves no test.
- Line 453 guards "used to" with `check_prose`. `tools/check_prose.py`
  checks question headings, a fixed list of phrases and bare issue
  references in the user docs. No workstream adds a "used to" rule to it.
- Line 427 guards uncalled `tests/support` functions with vulture, but the
  vulture guard at line 156 runs over `src` only.

**Change:** describe each guard in a sentence in its workstream, saying what
it checks, where it lives and which sabotage case ships with it. Where no
guard is designed, change the Guard column to "reported".

## Majors

- **M1. The two ratchet lists disagree.**
  - Lines 426 (silent skips) and 433 (`# type: ignore` in `tests/`) are
    marked "ratchet", but Workstream 0 ratchets only suppressions in `src/`
    and has no ratchet on skips.
  - Workstream 0 ratchets `getattr(..., None)` receivers, and the table has
    no row for them.
  - Workstream 0 ratchets bare `#N` in public docstrings, and line 451 guards
    that row with `check_docstrings`.
  - Line 415 places ratchets in `just check`, and line 319 places the
    ratchet on comment references in `just quality`.

  Make one list the source and align the other with it.
- **M2. The `tools/` findings row names half its guard (line 437).** 86 is
  81 ruff plus 5 pyrefly findings, and `just typecheck` guards the pyrefly
  half. Adding `tools` to pyrefly's `project-includes`
  (`suppressions.md:214`) edits `pyrefly.toml`, and D1 does not cover item
  1.9.
- **M3. The vulture guard differs from the run that found the dead code
  (line 156).**
  - The audit ran at 60 % confidence over `src cli tests bench tools fuzz`
    (`layout.md:441`). The guard runs at 80 % over `src` only.
  - "Render API" is undefined; the evidence means `formats/render.py`
    (`layout.md:464`).
  - The allow-list omits the enum members and TypedDict fields that the
    audit rejected as false positives.
  - Vulture is not a dev dependency.
- **M4. The issue-reference counts do not sum and are not in the evidence
  (lines 35-36, 304-305).** 969 + 1,502 + 41 + 49 = 2,561, short of 2,601.
  `consistency.md:409-411` reports different measures: 1,744 `#N` in `src/`
  across all text, 224 `GH-N`, and 102 public docstrings with a bare `#N`.
- **M5. The RST `::` count is 26 in some places and 32 in others.** Lines
  39, 139 and 454 say 26, and line 81 says 32. A contributor cannot tell
  whether item 1.4 is done after 26 fixes or after 32.
- **M6. "17 private names" counts imports (lines 210, 442).** `layout.md`
  §1.6 has 17 imports of 10 distinct names.
- **M7. The reference machine is undefined (lines 272-273, 420).** Line 19
  says "10 workers" and the table says `-n auto`.
- **M8. The target for the longest single test needs work the design does
  not list (line 421).** Besides the 52.8 s test, `tests.md:299-300` shows a
  10.30 s module fixture in `test_mutmut_forksafe.py` and a 10.08 s test in
  `test_references_sql.py`.
- **M9. Three layout targets have no matching work.**
  - Four splits take 16 modules over 1,500 lines to 12, and the target is
    11 or fewer.
  - No workstream lowers the radon grade D count.
  - The four helpers are not mapped to clone clusters, and their "about 850
    lines" differs from the 726 lines in the Problem section.
- **M10. The suppression arithmetic does not reach 19 (lines 166-198).**
  - The design leaves out the merge of `bad-return` from 4 to 3
    (`suppressions.md:170`).
  - "Five one-line fixes" covers six sites.
  - The S608 change adds a line suppression.
  - The text says both 2 and 1 for the function-level imports that stay
    (lines 169-170).
  - Adding suppression comments needs approval, and D1 covers only the
    configuration files.
- **M11. The design does not list "the 19 that lack" a written reason (line
  184).** The list is at `suppressions.md:172`, and the other bullets remove
  several of the 19.
- **M12. "The five schemes it skips" are four schemes and `MetadataSet`
  (lines 250-251; `tests.md:93-98`).** The evidence offers two methods, and
  the design does not choose between them.
- **M13. "About 440 tests" mixes parametrized cases with test functions
  (lines 20, 242).** The design also does not say which 75 of the 105
  literal-only groups fold.
- **M14. The `tests/unit` layout is underspecified (lines 275-277).** The 16
  tooling test files are not listed. The design gives no rule for a file that
  covers several subpackages, and no rule for choosing the "subject's file".
- **M15. Workstream 4 leaves design choices open.**
  - It offers "`SupportsDsd` or the existing `RegistryReader`" without
    choosing.
  - It does not define the arrow in `query -> storage`.
  - It never writes out the layer order that the acyclicity test asserts.
- **M16. The Risks claim about Workstream 4's moves is wrong (line 481).**
  `storage/lazy.py` is a public path that 32 test files import, and
  `formats/serialisable.py` is a new public path.
- **M17. The design does not say whether the `convert.py` move depends on
  D7 (lines 225-227 and 394).** The `Any` target at line 446 depends on the
  move.
- **M18. Workstream 7 has items the metrics table lacks, and items that
  conflict.**
  - No item unifies `get` (line 462).
  - Three of the five lookups to retype at line 356 are deleted at line 342.
  - `api.md` §3.1 says "about 14 names" (`api.md:255`) and `api.md:325` says
    "about 25".
- **M19. Item 1.7 names neither the dependency group nor the tier.**
- **M20. "%4" (line 69) resolves to the wrong milestone.** In this repo `%4`
  is the closed GitLab milestone "Cleanup follow-ups"
  (`history/gitlab/README.md:30`), which is no coverage milestone.
- **M21. The count of dead `tests/support` functions includes `leaf_of`
  (`tests.md:280`), which no workstream deletes.** Item 1.5 also gives no
  rule for choosing between its two fixes. The evidence gives one: check
  whether `q.hcode` still exposes `level.contains`, `level.is_null()`,
  `code ==`, `contains` and `is_null()` (`tests.md:272-277`).

## Nits

- **N1.** "Dead symbols and modules: 16" includes 6 constants. Workstream 2
  lists the `_UNWRITABLE` table separately although it is already among the
  9 symbols.
- **N2.** "Unannotated receiver" (line 123) reads as the object `getattr` is
  called on. The evidence means the unannotated assignment target.
- **N3.** "A `str` is not identity" (line 357) is a section of
  `docs/upgrading.md` (line 1121). Link it.
- **N4.** The evidence also flags `local/data_store.py:330` (`ATTACH {url}`)
  and `_trim.py:121` (`storage_version`) (`consistency.md:307, 311`). Include
  them in item 1.2 or say why they are left out.
- **N5.** The conversion from `?` to `$name` (line 287) has no metric row and
  no done-criterion.
- **N6.** Lines 401-404 put Workstream 3 in any order, yet its function-level
  imports wait on Workstream 4.
- **N7.** Line 329 omits D9. Item 1.1 does not say to fix the stale `EGM.md`
  signature if the protocol is dropped.
- **N8.** Line 488 says `git log -S` and line 307 says `git log -L`. Define
  "one `!` commit" as the Conventional Commits marker for a breaking change.
- **N9.** "10 workers" (line 19) and "`-n auto`" (line 420) describe the run
  differently.
- **N10.** `tools/quality_metrics.py` is written in Workstream 0, and `tools/`
  stays outside lint until item 1.9. State that the script passes the
  checkers from the start.

## Where a contributor must open an evidence report to act

- **Workstream 0:** the definition of every non-trivial metric. The scripts
  that produced the figures were not kept.
- **Workstream 2:** `layout.md` §4, for the symbol list and the vulture false
  positives.
- **Workstream 3:** `suppressions.md`, for the following:
  - the 19 missing reasons;
  - the 7 stale counts;
  - the 14 imports that can be hoisted;
  - the `bad-return` merge.
- **Workstream 4:** `layout.md` §1.6 for the private names, §2 for the split
  boundaries and §3 for the clusters.
- **Workstream 5:** `tests.md` §1.1-1.5 and §3.3, for which files and
  functions to delete or keep.
- **Workstream 6:** `consistency.md`, for the two `TYPE_CHECKING` blocks, the
  43 `getattr` sites and the identifier-quoting copies.
- **Workstream 7:** `api.md` §3.1 and §6.

The design should either pull these lists in or state that each issue body
carries its share of the evidence.
