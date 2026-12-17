# Quality audit, 2026-12-17

Five read-only audits of the whole tree at `main` 40ded75e (v0.98.0), the
evidence behind [`quality-pass.md`](../../quality-pass.md). Each was written by
one agent over one dimension, with file:line evidence and today's value of
each metric it proposes. Paths under `audit/scratch/` name the agents'
working scripts, which were not kept.

| report | dimension |
|---|---|
| [`tests.md`](tests.md) | redundancy, cost, weak guards, skips and layout of the test suite |
| [`suppressions.md`](suppressions.md) | every suppression comment in `src/`, and the `ruff.toml` and `pyrefly.toml` subtractions, re-measured |
| [`layout.md`](layout.md) | the import graph, oversized modules, clone clusters, dead code and complexity |
| [`api.md`](api.md) | the public surface: duplicate ways, inconsistent spellings, names that need not be public |
| [`consistency.md`](consistency.md) | caches, typing escapes, exception types, history in living text, SQL style, warnings |
| [`issue-references.md`](issue-references.md) | issue references by position (docstring, `#:` comment, comment, string), with the counting script |

Five claims were re-checked by hand before the design was written, and one
recommendation was corrected; `quality-pass.md`'s Method section lists them.
The figures are as measured on that day.
