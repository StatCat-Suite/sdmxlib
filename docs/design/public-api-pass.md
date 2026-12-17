# Public API pass: one way to do each thing

**Status:** outline. It holds the public-API work split out of
[`quality-pass.md`](quality-pass.md) after that design's
[EGM review](egm/quality-pass/README.md) (finding A1), with the questions
the review left open. It needs the maintainer's decisions and its own EGM
review before it becomes issues. No code has changed.
**Date:** 2026-12-17, against `main` at 40ded75e (v0.98.0).
**Evidence:** [api.md](evidence/quality-audit-2026-12-17/api.md), with
sibling call-site counts in §6.

## Problem

`sl.*` exports 262 names, and the package has 117 public module paths
that the two sibling libraries, statcatlib and sdmxlib-rest, import from
directly. Several operations have more than one spelling:

- A component's enumeration is reachable through 9 members.
- An agency id is spelled `agency`, `agency_id` and `maintainer`.
- `get` has 4 signatures across the six registry classes
  (`RestRegistry`, `FmrRegistry`, `FederatedRegistry`, `LocalRegistry`,
  `EditionRegistry`, `InMemoryRegistry`).
- Labels are chosen with `lang=` in `sdmxlib.polars` and with `labels=` in
  `Query.frame` and `Select.collect`.

## Goals

- One spelling for each operation and each concept.
- A declared set of public modules, each with an `__all__`.
- Every break ships in one minor release, with a `docs/upgrading.md`
  section per change and an issue on each sibling's tracker filed before
  the release.

## Proposed changes

**One way to do each thing:**

| Operation | Today | Proposed |
|---|---|---|
| Reach a component's enumeration | `representation`, `representation()`, `codelist`, `value_list`, `codes`, `code_ids()`, `resolved_codelist`, `resolved_enumeration`, `enumeration_urn` | Keep `representation`, `codelist`, `value_list`, `code_ids()`; drop `resolved_codelist`, `resolved_enumeration`, `enumeration_urn`. Open: `codes` (Q1) |
| Read a file | `read`, `parse`, `RestRegistry.load`, `read_all_structures` | `read`, and `read_all_structures` for a directory |
| Write a message | `serialize`, `to_xml`, `to_json`, with different `version` defaults | `to_xml`, `to_json` |
| List artefacts | `get_all`, `artefacts`, `query` | `query(sl.q.*)`; `get_all` on `InMemoryRegistry` only |
| Look up one codelist | `get`, `codelist`, `code_map`, `dsd_code_map` | `get`, and the model's `code_map(lang=)`. A faster `code_map` inside `LazyCodelist` is a performance issue of its own |
| Filter a collection | lambda, `sl.item`, `sl.q` | lambda and `sl.q` |
| Validate | `validate`, `check_serialisable`, `validate_references`, `validate_binding`, `check_binding_drift`, `ObsQuery.validate` | Open: the naming rule (Q2) |
| Open a sealed edition | `LocalRegistry.edition`, `EditionRegistry.edition` | `EditionRegistry.edition` |
| Run raw SQL | `execute`, `sql`, `session`, `connection` | `sql` and `session` |

**One spelling for each concept:**

- Agency: `maintainer` for the `Agency` object, `agency` for the id. The
  `.agency_id` property becomes `.agency`, as do the `agency_id` members of
  the `Maintainable` and `SdmxRef` protocols and the `"agency_id"` key in
  `model/convert.py` (D2).
- Language: `labels=` and `label_suffix=` become `lang=` and `suffix=`.
- Flows: `allowed_codes`, `applicable_hierarchies` and `unique_hierarchy`
  take `flow:` with the same union as `obs`.
- Item ids: the item-id parameter of `drop`, `ref_to`, `get` and the tree
  navigators becomes positional-only.
- Model constructors become `kw_only`, keeping `id` positional (D3).

**Moved here from the quality pass**, because each changes a public name
or path:

- Drop the `DataStore` protocol, or keep it realigned (D6). It appears in
  `docs/cookbook/federation.md:424-428` as the extension point for other
  backends, and statcatlib uses `WriteSource` from the same module.
- Move `model/convert.py` to `formats/`, and decide whether `to_dict` and
  `from_dict` stay public (D7). `docs/building_tutorial.md:477-538` teaches
  `from_dict`.
- Move `storage/lazy.py` to `local/`, which breaks the `storage`/`query`
  cycle ([layout.md F1.2](evidence/quality-audit-2026-12-17/layout.md)).
  `storage.__all__` exports it and `docs/api.md` renders it. 28 test files
  import it.
- Stop `storage/__init__.py` importing `lazy` and `readers` eagerly.
- The exception families under `SdmxlibError`, with each of the 31
  classes mapped to one (D5).

**A smaller surface:** the query-compiler and infrastructure names in
[api.md §3.1](evidence/quality-audit-2026-12-17/api.md) (43 names) leave
`sl.*` and stay importable from their subpackage. `versions.py` goes, and
`strip_leading_zeros`, reachable only at `sl.versions`, moves into `sl.*` or
goes with it. `session.py` and `sql.py` move under their users. `rest.py`,
the server-side REST key parser, moves to `query/rest_key.py` (D4).

## Open questions from the review

- **Q1.** Whether `codes` and `representation()` stay among the
  enumeration members.
- **Q2.** The validation naming rule. "`validate*` raises, `check*` returns
  findings" is a new rule, and `check_serialisable` folding into
  `validate(version=)` makes `model` depend on wire-format knowledge.
- **Q3.** Which five local lookups take a bare `str` today, and whether
  refusing it is a behaviour change to ship here.
- **Q4.** `test_public_surface.py:173-248` fails when a type in a public
  signature cannot be imported from an exported namespace. Each demoted
  name that appears in a public signature needs a home.
- **Q5.** The public module set. CLAUDE.md leaves module-level privacy out
  of the public/private rule, and statcatlib imports `model.*` about 90
  times, so a set that excludes `model` and `query` contradicts both (D9).
- **Q6.** The user docs and CLAUDE.md's examples use about 65 names this
  pass removes (`.codes`, `sl.item`).
- **Q7.** The sibling plan: the `git grep` per change, the filing date of
  each sibling issue, a pre-release for the siblings to pin, and what
  happens if a sibling cannot move in time.
- **Q8.** Sequencing against the quality pass. This pass edits
  `local/registry.py` and `query/query.py`, which the quality pass splits,
  and removing `serialize` touches 290 call sites in 88 test files that
  the quality pass moves. Cut the branch after quality-pass Workstreams 4
  to 6 merge.

## Decisions for the maintainer

| # | Decision | Recommendation |
|---|---|---|
| D2 | `.agency_id` → `.agency` | Yes. 12 sibling sites |
| D3 | `kw_only=True` on model classes, keeping `id` positional | Measure the call sites in `tests/` and the siblings first |
| D4 | Where `rest.py` goes, and whether its names stay in `sl.*` | `query/rest_key.py`, names leave `sl.*`; 31 sdmxlib-rest lines |
| D5 | The exception families under `SdmxlibError` | To be proposed with the class map |
| D6 | `DataStore`: drop, or keep it realigned | Keep it realigned if the federation cookbook's extension point is wanted; drop it otherwise |
| D7 | `to_dict` / `from_dict`: public or internal | Open: a tutorial teaches `from_dict` |
| D9 | Declare the public module set | Open, per Q5 |
