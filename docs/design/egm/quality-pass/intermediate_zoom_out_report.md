# Stage 8: intermediate zoom out

**Target:** `docs/design/quality-pass.md` (lines 1-504, full file), commit
efe22a6d
**Reviewer lens:** `egm-zoom-out`, against the zoom-out standard
**Inputs:** the reports of Stages 5, 6, 7 and 9
**Date:** 2026-12-17

**Verdict:** revise. 3 blockers, 8 majors and 1 nit.

The objective is clear, and the root cause the design names holds: the gate
checks each change and never the whole tree. The trouble is scope. One
milestone carries five kinds of work:

- non-breaking cleanup;
- new guards;
- a breaking redesign of the public API;
- a campaign of test deletions that drops coverage;
- a change to a project rule on issue references.

Most of the roughly 120 earlier findings come from that mix. Adding every
earlier proposal would make the design too heavy. Several are detail for
issue bodies, and several exist only because work that belongs in another
design sits in this one.

## Which proposed additions the design needs

| Proposed addition | Where it belongs |
|---|---|
| Split Workstream 7 into its own design | In the design. It simplifies the most (Z1). |
| A Breaking-changes section | Unneeded once Workstream 7 leaves. One sentence in Non-goals says this milestone breaks nothing. |
| D10, the rewrite of CLAUDE.md's issue-reference rule | Unneeded if the ban leaves this milestone (Z3). |
| A table per deletion mapping each assertion to its cover | One sentence of rule in the design ("a deletion PR maps every deleted assertion to a covering one by file:line; no cover, no deletion"). The tables go in the PRs. |
| A specification table for each ratchet (Stage 9 R1) | One line per ratchet in the design. The baseline paths, recipes, tests and sabotage cases go in the Workstream 0 issue. |
| An Alternatives section | Short. It covers the four choices this milestone still makes (Z11). |
| A trailer at the end of each workstream | Too heavy. One list of dependencies in the Order section. |
| Milestones that deliver the guards first (Stage 5 M9) | Adopt, in the shape below. |
| A definition for every metric (Stage 6 B3) | Mostly unneeded once the unowned "reported" rows go (Z4). |
| Lists from the evidence (the suppressions without a reason, the cross-package imports, the bool parameters, the test-layout edits) | Issue bodies. The design says once that each issue carries its share of the evidence. |

## How far to trust the agents' figures

Most of the agents' raw counts held. Stage 9 confirmed these:

- the line counts and the 477 files in `tests/unit`;
- the 7 oracle functions;
- the 49 suppressions, 16 `PLC0415`, 10 `bad-override` and 19 without a
  reason;
- the 16 large modules and the sizes of the four modules to split;
- the 31 exception classes, 23 `type: ignore`, 25 casts and 262 names.

The errors came in where the design restated or combined the evidence, or
added figures of its own:

- **RST `::` sites.** Method re-measured 32 (line 81), and the body still
  says 26 (lines 39, 139, 454).
- **The `model`/`_facets` cycle.** `layout.md:86-91` says module-level
  imports form it. The design says deferred imports hide it (lines 30-31).
- **Consumers of `storage/lazy.py`.** `layout.md:146-151` names the readers
  branches and a facade factory. The design says "its one consumer" (line
  207).
- **`convert.py` and `Any`.** `layout.md:73-80` pairs the move with a change
  to `collections.to_dict`. The design kept only the move, which leaves 9
  `Any` uses where it promises about 5.
- **Caches.** `consistency.md:24-26` says only `_refused` is unbounded. The
  design says all three are (line 297).
- **Issue references.** None of 2,601, 969, 1,502, 1,588 or 918 appears in
  the evidence, and the parts sum to 2,561.
- **Size targets.** They contradict the audit's own sizes after the splits
  (`layout.md:257, 295, 315, 327`).
- **The parity correction.** It names the wrong file. The checks are in
  `test_ml3_fork_drift.py:149, 164`.

The reviewers' own figures drift too. Stage 9 said 52 test files import
`sdmxlib.storage.lazy`, and Stage 6 and `layout.md` say 32. A grep by the
orchestrator finds 28 files under `tests/`.

**Change:** carry fewer figures.

- State a figure only where a decision rests on it, and cite the evidence
  line.
- Move figures the design derives itself into the evidence with their
  method, or drop them.
- Fill the Metrics "Today" column from the first run of the Workstream 0
  script, and set targets from that baseline.
- Prefer structural targets ("0 sites the guard flags", "the acyclicity test
  passes") over absolute counts.

## A smaller, sounder shape

- **Milestone A: guards and defects, with no breaking change.**
  - Workstream 0, cut down: generalise `count_any.py` into a few
    unambiguous ratchets.
  - Workstream 1, with item 1.1 changed to "realign the protocol and add a
    conformance test".
  - Workstream 2.
  - The code-only removals of Workstream 3, with D1 listed change by change.
  - The cycle fixes that move only private modules: `_facets`, `_edges`,
    moving the builders function, and the eager-import change.
  - The acyclicity guard, with the `storage.lazy` edge recorded as known.
  - A snapshot test of `sl.__all__`.
- **Milestone B: cost and pruning of the test suite.**
  - Workstream 5 under the rule "no cover, no deletion".
  - The cost items.
  - The layout move, with the collected test count checked before and after
    each move.
- **Milestone C: internal consistency.**
  - The `validation.py` split inside `model/`, the other three splits and
    the four duplication helpers.
  - The `SdmxlibError` root.
  - The typing items.
  - The SQL helpers.
- **A separate design for the public API.**
  - Workstream 7, with D2-D4, the "drop" branch of D6, D7 and D9.
  - The exception families (D5).
  - The moves of `storage/lazy.py` and `model/convert.py`.
  - Its own sections on breaking changes and the siblings.
- **Out of this pass.**
  - The issue-reference ban, replaced by enforcement of CLAUDE.md's current
    rule.
  - The bulk conversion from `?` to `$name`.
  - The move of the caches onto `SingleFlight`.

## The least the design must change to be approvable

1. Move Workstream 7 into a separate design, together with D2-D4, the drop
   branch of D6, D7, D9, the moves of `storage/lazy.py` and
   `model/convert.py`, and the D5 families. State that this milestone
   changes no public name or public module path, and guard that statement
   with an `sl.__all__` snapshot test.
2. Take the docstring ban out of Workstream 6 (lines 303-324), and the
   matching sentence out of Workstream 5 (lines 277-279). Enforce
   CLAUDE.md's existing rule: no bare `#N` in public docstrings, and no
   provenance tags. Guard it with an AST-based check.
3. Add the deletion rule to Workstream 5. Keep:
   - the XSD validation of the writer's output;
   - a JSON whole-message test;
   - the `.resolved` cases;
   - the default-valued storage-reader cases.

   Correct lines 91-96 and line 252.
4. Rebuild the Metrics table.
   - Fill "Today" from the script.
   - Keep only rows that have a guard or an owning item.
   - Drop the unreachable size targets and the radon and clone targets.
   - Close the milestone when its issues are closed and its guards sit in
     `just check`.
   - Narrow Goals 1 and 3 to match.
5. Keep only the Workstream 0 ratchets that have an unambiguous counting
   rule. State that they follow the `count_any.py` pattern, and run every
   ratchet in `just check`.
6. Fix the layering.
   - Split `validation.py` inside `model/`.
   - Move `build_component_availability` into `local/`.
   - Drop the cache move onto `SingleFlight`.
7. Correct the figures that drive work, and give one list of dependencies in
   the Order section. The figures to correct are:
   - 32 `::` sites;
   - a `PLC0415` target of 1;
   - the wording of the `_facets` cycle;
   - which caches are bounded;
   - the `Any` arithmetic.
8. List each protected change under D1 on its own line.

## Findings

### Z1. Blocker: one milestone holds a non-breaking cleanup and a breaking API redesign

**Scope:** lines 47-56, 104-106, 136, 225-227, 326-379, 381-396, 408-410,
479-483.

- Three changes outside Workstream 7 break the API:
  - item 1.1 removes `sl.DataStore`;
  - the `convert.py` move with D7 makes `to_dict` and `from_dict` internal,
    though `docs/building_tutorial.md` teaches `from_dict`;
  - the `storage/lazy.py` move changes a path that `docs/api.md` renders.
- The Workstream 7 demotions conflict with `test_public_surface.py:173`.
- `docs/upgrading.md` rules out the re-export promised at line 482.
- The root cause in the Problem section is that the gate never checks the
  whole tree, and Workstreams 0-6 address it. API unification is a different
  problem.

**Change:** split the work as in minimum change 1.

### Z2. Blocker: Workstream 5 deletes assertions that nothing else makes

**Scope:** lines 91-96, 245-253, 470-475, 500-501.

- `tests/support/roundtrip.py:124` validates each written ML document
  against the XSD, and the design keeps only the validation of input
  fixtures.
- `test_document_fidelity.py:68` reads SDMX-ML only.
- The sentinel guard skips item lists.
- `_KNOWN_LOSSY` is empty.
- The parity paragraph names the wrong file.

**Change:** make minimum change 3. The critic's additions (an ml31 driver
for the property guard, mutation runs over seven modules) are new work for
follow-up issues. The deletion rule covers the risk at lower cost.

### Z3. Blocker: the issue-reference ban conflicts with project rules and cuts the only route to older issues

**Scope:** lines 35-36, 277-279, 300-324, 451-452, 486-490.

- The ban conflicts with `CLAUDE.md:159-168` and with oracle rule 2
  (`CLAUDE.md:393-399`).
- GitHub's history starts at a single commit that imported 0.69.0
  (`justfile:576-578`). For older lines, `git blame` lands on a commit that
  names no issue.
- None of the design's counts is in the evidence.
- `consistency.md` §4 finds that most references are provenance tags, which
  GH-85 already forbids.

**Change:** make minimum change 2. Bring a wider ban back as its own
maintainer decision once the route to pre-0.69.0 issues has an answer.

### Z4. Major: the Metrics table sets the closing rule, and many of its targets are unreachable or unowned

**Scope:** lines 49-54, 412-466, 502-503.

- The largest-module target cannot be met while `query/_expr.py`,
  `storage/writers.py` and `storage/readers.py` stay over 3,000 lines.
- The four splits leave about 15 modules over 1,500 lines.
- No workstream lowers the radon count.
- The "used to" guard does not exist, and the phrase is often instrumental.
- 19 or more rows are only "reported".

**Change:** make minimum change 4.

### Z5. Major: the design restates evidence loosely, and the errors flow into work items

**Scope:** lines 29-45, 81, 98-100, 139, 169-170, 207, 225-226, 229, 297,
304-311, 414.

**Evidence:** see "How far to trust the agents' figures".

**Change:** cite the evidence line for each figure that drives work, and
delete the figures nothing depends on.

### Z6. Major: Workstream 0 proposes ratchets it cannot define, and misses the existing tool

**Scope:** lines 110-128, 319, 415.

- `tools/count_any.py` with `tools/any_baseline.txt` already ratchets in
  both directions.
- The `getattr` rule needs scope-aware AST analysis.
- The TEMPORARY-rule counts move with pyrefly releases inside the version
  bound, because `check.yml` resolves dependencies fresh.
- A count of `sl.__all__` is a proxy for the names.
- `just quality` is outside the gate.

**Change:**

- Keep ratchets on suppressions by rule code (counted with tokenize), on
  `typing.cast`, and on `# type: ignore` in `tests/`.
- Use pyrefly's own baseline for the TEMPORARY rules, or report them only.
- Report the `getattr` figure.
- Run every ratchet in `just check`.

### Z7. Major: three of the moves break the layering they set out to fix

**Scope:** lines 204-211, 220, 225-227.

- `storage.readers` would import `local` (`storage/readers.py:145`).
- `model`'s `validate(version=)` would import `formats`.
- `model/__init__.py:5` re-exports `convert`.
- `RegistryReader` lacks the members `builders` uses.

**Change:**

- Split `validation.py` within `model/`.
- Move `build_component_availability` into `local/`.
- Defer the moves of `lazy.py` and `convert.py` to the API design.
- Keep the `_facets` move.

### Z8. Major: the Order section contradicts the stated dependencies, and the evidence contradicts itself

**Scope:** lines 166-170, 198, 400-410.

- `suppressions.md:76` hoists all 14 imports, and `:77` says the test suite
  was not run on that copy.
- `layout.md:153-155` ties about 6 of the 14 to the `storage`/`query` fix.
- The design follows one side of the evidence without saying so.

**Change:** hoist once `just test` passes with the imports hoisted, set the
target to 1, and give one list of dependencies.

### Z9. Major: four items change code where the audit found no defect

**Scope:** lines 283-299.

- **SQL placeholders.** The bulk conversion from `?` to `$name` touches 249
  sites, where CLAUDE.md only prefers `$name`.
- **Caches.** The `SingleFlight` move cannot hold values, `_settled` is
  already bounded, and bounding `_refused` changes a public property.
- **Exception families.** The families are design work.
- **Small test files.** Folding the 79 of them is churn on top of the
  layout move.

**Change:**

- Use `$name` in touched code only.
- Drop the cache bullet, and file `_refused` as an issue about behaviour.
- Add the `SdmxlibError` root alone.
- Make the folds optional.

### Z10. Major: D1 bundles several protected changes into one answer

**Scope:** lines 144, 186-197, 388.

**Change:** list each change on its own line:

- the `tools/` include in `pyrefly.toml`;
- the new S608 line suppression;
- the two `bad-override` suppressions that move;
- the 23 `type: ignore` conversions.

### Z11. Major: the design drops alternatives the evidence names without giving a reason

**Scope:** lines 102-379.

**Change:** add a short Alternatives section covering these four:

- pyrefly's `--baseline`;
- an injected `FacetChecker`;
- moving the builders function;
- collapsing the JSON round trips into one test.

### Z12. Nit: the vulture guard cannot fail on dead functions

**Scope:** lines 156-159; metric rows 427 and 444.

**Change:** run vulture at 60 % confidence with a whitelist file, add it as a
dev dependency with an upper bound, and add a sabotage case.

## Earlier findings ranked by how much they affect the approach

1. **The API break is spread across workstreams.** Stage 5 M1 and M2;
   critic S-M1 and D-M12 to D-M16; Stage 9 R6 and R24.
2. **Test deletions lose coverage.** Stage 9 R2 and R3; critic D-B2, D-M1
   and D-M2.
3. **The issue-reference ban.** Stage 5 M4 to M6; Stage 6 B1; critic D-M7;
   Stage 9 R4, R5 and R10 to R12. R5 deserves more weight than it got,
   because it shows the ban's rationale fails for all code older than 0.69.0.
4. **The Metrics table and the closing rule.** Stage 6 B2, B4 and M9;
   Stage 9 R9; Stage 5 M7; critic D-M6.
5. **The design of the ratchets.** Stage 9 R1; Stage 6 M1; critic D-M6.
6. **Layering errors in the moves.** Stage 9 R7, R17 and R21; critic D-M10.
7. **Order and dependencies.** Stage 5 M3; Stage 9 R6; critic S-M2.
8. **The cache bullet.** Stage 9 R8; critic D-M8.
9. **Protected changes in D1.** Stage 5 M8; critic D-M17; Stage 9 R23.
10. **The configuration of vulture.** Critic D-M5; Stage 9 R22.
11. **Alternatives, workstream trailers and style.**

## Earlier findings that are overstated or wrong

- **Critic D-B1 and S-B1 (Alternatives as a blocker).** These apply the
  feature-spec standard to a cleanup design. Downgrade them to a major that
  covers the four alternatives the evidence names.
- **Stage 6 B2 and B3, and Stage 9 R9, as blockers.** The problems are real,
  and the cheapest fix is to delete the unowned targets. Downgrade them to
  major.
- **Critic D-M11 ("puts lxml into the model package").** `model` already
  imports lxml at import time, through `validation.py:31` into
  `_facets.py:23`. The move makes an existing dependency visible.
  Downgrade it to nit.
- **Critic S-F5.** The wrong part of lines 29-31 is "hidden by deferred
  imports" for `model`/`_facets`. With the package-`__init__` edges excluded,
  "no module-level import cycle" holds.
- **Stage 5 M3.** It is partly overstated, because the evidence contradicts
  itself.
- **Stage 9 R21.** The arithmetic is right. The fuller remedy restores the
  `collections.to_dict` half of the audit's proposal.
- **Stage 9 R6's 52 test files.** The orchestrator's grep finds 28.
- **Critic D-B2's remedies and D-M19.** The ml31 driver, the repairs to the
  `KNOWN_GAPS` orphans, the wide mutation runs, the rule-1 bounds and the
  Hypothesis divisor are all new work. File them as follow-up issues.
- **Critic S-M7 and S-M4.** The Breaking-changes section and the workstream
  trailers are unneeded once Workstream 7 leaves.

## Claims checked against the code

- `SingleFlight` discards return values and can only `clear()`
  (`_singleflight.py:74-145`).
- `_settled` is bounded at 256, and only `_refused` is unbounded
  (`api/registry.py:305-312`).
- `_facets` imports lxml and `model.representation` at module level.
- `model/__init__.py:5` imports `convert`, and `convert.py` has 5 `Any`.
- 32 lines in 10 files end in `::`.
- `storage/readers.py:145` imports `storage.lazy` at module level.
- `roundtrip.py:124` validates the writer's output against the XSD.
- `test_document_fidelity.py` reads SDMX-ML only.
- `check_docstrings.py:57` scans `src` and `cli/src` only.
- GitHub's history starts at the 0.69.0 import (`justfile:576-578`).
- `vulture`, `radon` and `pytest-randomly` are absent from `pyproject.toml`.
- `test_public_surface.py` has no snapshot of the names.
- `docs/cookbook/federation.md:426` presents `DataStore` as the protocol for
  backends other than DuckDB.
