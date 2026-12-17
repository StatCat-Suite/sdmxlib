# EGM review of the quality-pass design

An Elephant-and-Goldfish Model review of
[`quality-pass.md`](../../quality-pass.md), run on 2026-12-17 in consolidated
mode over all five stages. The draft reviewed is at commit efe22a6d on the
`docs/quality-pass-design` branch.

The design is a whole-tree quality pass over sdmxlib in eight workstreams:

- a metrics script with ratchets;
- defects the audit found;
- dead code;
- suppressions and checker configuration;
- module layout;
- tests;
- internal consistency, including a ban on issue references in docstrings;
- a breaking public-API pass.

Its figures come from the five audit reports in
[`evidence/quality-audit-2026-12-17/`](../../evidence/quality-audit-2026-12-17/README.md).
The reviewers checked the design's claims against the source, the tests, the
tools, CLAUDE.md and the read-only sibling checkouts, as well as against the
audit reports.

| stage | report |
|---|---|
| 5, initial zoom out | [`zoom_out_report.md`](zoom_out_report.md) |
| 6, comprehension | [`comprehension_report.md`](comprehension_report.md) |
| 7, critic (design, structural, style) | [`critic_report.md`](critic_report.md) |
| 8, intermediate zoom out | [`intermediate_zoom_out_report.md`](intermediate_zoom_out_report.md) |
| 9, implementation readiness (readiness, codebase details, style) | [`implementation_readiness_report.md`](implementation_readiness_report.md) |
| all five, merged into 4 blockers, 12 majors and 5 nit groups | [`consolidated_review_report.md`](consolidated_review_report.md) |

The design has no implementation-plan heading, so the workstreams after line
101 served as the plan. The critic stage read the whole file. One style pass
covered both ranges, and Stage 9 repeats its findings on lines 102-504. Stage
9 used two codebase-details reviewers, one for Workstreams 0-4 and one for
Workstreams 5-7.

The reports are kept as written, so their findings and line numbers describe
the draft at efe22a6d. Stage 9's figure of 52 test files importing
`sdmxlib.storage.lazy` was checked afterwards, and the true count is 28; the
consolidated report uses 28.

## What came of it

The maintainer answered the two scope questions on 2026-12-17:

- The breaking public-API work moved to its own design,
  [`public-api-pass.md`](../../public-api-pass.md), with the review's open
  questions (A1, M12). It gets its own review.
- The ban on issue references in docstrings stands, with the gaps A3 named
  closed: the CLAUDE.md change lands first, a ratchet guards the cleanup,
  the check covers `tests/`, `tools/`, `bench/` and `cli/src/`, references
  that explain a decision move to comments, and the counts and their
  method are in
  [`issue-references.md`](../../evidence/quality-audit-2026-12-17/issue-references.md).

Revision 2 of the quality pass applies the other findings: the deletion
rule and the kept checks (A2), the corrected figures (A4), the Metrics
table with a workstream per row (M1), ratchets built on `count_any.py`
(M2), guards with sabotage cases (M3), the moves kept within their layer
(M4), one dependency order (M5), the cache item narrowed to `_refused`
(M6), D1 split per protected change (M7), runnable verification steps
(M8), the test-move preconditions (M9), an Alternatives section (M10) and
the SQL gaps (M11).
