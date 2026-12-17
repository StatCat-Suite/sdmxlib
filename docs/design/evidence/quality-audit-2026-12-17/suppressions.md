# sdmxlib suppression and checker-subtraction audit

Date: 2026-12-17. Tree: `main` at 40ded75e (v0.98.0), clean. Tools: ruff 0.17.1, pyrefly 1.5.2.
Read-only: no repo file was edited. Scratch work is in
`audit/scratch/`, scripts in `.../audit/tools/`.

## Method

- **ruff noqa sites.** Each `# noqa` in `src/` was removed in turn and the file piped through
  `ruff check --stdin-filename <real path>`. That keeps the project config and per-file-ignores
  (`tools/unnoqa.py`).
- **pyrefly sites and the PEP 695 claims.** I made a `.py`-only copy of src/cli/tests/bench plus
  `pyrefly.toml` (`scratch/base`). On that copy the baseline is `0 errors (100 suppressed)`, the
  same as the repo. Each variant then edits one site and reruns the whole project
  (`tools/variant.py`).
- **Config subtractions.** ruff: `--config 'lint.ignore = []' --select RULE` for global ignores,
  and `--config 'lint.per-file-ignores = {}'` for per-file ones. pyrefly: two scratch configs with
  absolute paths, one with every `= false` flipped to `true` and one with only the TEMPORARY rules
  on (`scratch/pyrefly_all.toml`, `scratch/pyrefly_temp.toml`).
- **PLC0415.** Each lazy import was hoisted to module level in a copy of `src/sdmxlib`. Then every
  one of the 214 modules was imported *first* in a fresh interpreter, which catches cycles that
  depend on import order (`tools/hoist.py`, `tools/allentries.py`). Finally all 14 non-cycle
  imports were hoisted together into one copy, and the same 214-entry sweep was run on it
  (`tools/hoist_all.py`).

Neither checker reports a dead suppression in the gated scope. `just lint` has RUF100 on and
reports 0. pyrefly's `unused-ignore` and `unused-type-ignore` are on and report 0. **Every `src/`
suppression still fires when removed.** The audit question is therefore which ones the code can
make unnecessary.

## Inventory

| Location | Count | Kinds |
|---|---|---|
| `src/` | **49** real (grep shows 50; `storage/readers.py:26` is a docstring mention) | 33 noqa, 16 pyrefly |
| `cli/src/` | **0** | none |
| `tests/` | **92** | 23 `# type: ignore[...]`, 43 `# pyrefly: ignore[...]`, 26 noqa |
| `tools/` | **24** | 7 T201, 7 S607, 5 S603, 3 F401, 2 PLC0415 (outside both gates, see below) |
| `bench/ fuzz/ examples/` | 1 | none worth noting |

src by kind: PLC0415 16, pyrefly bad-override 10, pyrefly bad-return 4, N818 3, ANN401 2,
UP046 2, TRY004 2, and one each of A001, SIM118, PLC0414, FBT001, S608, ARG003, BLE001, D205,
pyrefly missing-attribute and pyrefly implicit-any-attribute.

## src/ — every site

Classes: **SJ** = still justified (genuine boundary or tool limit, reason recorded);
**FIX** = code change makes the finding go away; **DEAD** = no longer fires (none in src);
**RM** = reason missing at the site.

### PLC0415 (16): two real cycles; the other 14 hoist cleanly

`import sdmxlib` already loads every target module except `builders.contentconstraint`.
Measured with `sys.modules` after `import sdmxlib`; loaded targets include `formats.sdmx_csv.reader`,
`sdmxlib.polars`, `attrs`, `duckdb`, `storage.schema`, `storage._kinds`, `model._items`,
`query.accessors`, `local.data_store` and `local.registry`. So none of the "lazy for speed"
reasons buys anything. The hoist sweep:

| Site | Import | Stated reason | Hoist result | Class |
|---|---|---|---|---|
| `storage/lazy.py:312` | `model._items.item_ref` | "lazy: model imports storage nowhere" (which argues *for* a top-level import) | 214/214 OK | FIX |
| `local/registry.py:1680` | `local.data_store.DuckDBDataStore` | "(cycle)" | **Already imported at line 57.** Redundant. | FIX (delete) |
| `local/registry.py:1754` | `builders.contentconstraint.build_component_availability` | "(cycle)" | **214/214 fail**: `contentconstraint` imports `EditionRegistry, LocalRegistry` from `local.registry` (line 36; uses `isinstance(registry, LocalRegistry)` at 406) | SJ (real cycle), restructurable |
| `model/urn.py:245` | `model._items.owner_urn` | "cycle: _items imports base, which imports urn" | **214/214 fail** (`MaintainableArtefact` partially initialised) | SJ (real cycle) |
| `api/registry.py:729` | `local.registry.LocalRegistry` | "(cycle)" | **Already imported at line 40.** Redundant. | FIX (delete) |
| `api/registry.py:1361` | `formats.sdmx_csv.reader` (3 names) | "lazy: defer CSV import" | OK; module already loaded by `import sdmxlib` | FIX |
| `query/_execute.py:92` | `attrs` | "the alternative is a module cycle" | `attrs` is third-party, so it cannot be in a cycle; OK | FIX |
| `query/query.py:151` | `sdmxlib.polars.label, schema` | "imported where used" | OK | FIX |
| `query/query.py:319` | `query.accessors` | "cycle: accessors is below us" | OK | FIX |
| `query/query.py:359` | `polars as pl` | "type-only import, deferred as everywhere else" | **Already imported at line 25.** Redundant. | FIX (delete) |
| `query/_pushdown.py:525`, `:545` | `query.accessors` (twice) | "cycle: accessors has no need of us" | OK | FIX (one top-level import) |
| `query/accessors.py:469`, `:477` | `storage._kinds` | "cycle: storage imports accessors" | OK (`storage/lazy.py` imports accessors, but `_kinds` does not) | FIX |
| `query/schema.py:27` | `duckdb` | "deferred so importing sdmxlib does not build a schema" (importing duckdb builds nothing; the schema is built inside a `functools.cache` function) | OK | FIX |
| `query/schema.py:29` | `storage.schema.create_schema` | none | OK | FIX + RM |

With all 14 hoisted together, every one of the 214 modules still imports first without error.
Caveat: the sweep proves import-time safety only; the test suite was not run.

Fixes for the two real cycles:

- **`local/registry.py:1754`.** `build_component_availability` is a local-store operation: it reads
  `registry.connection` and `binding_for`, and branches on `isinstance(..., LocalRegistry)`. Move it
  and its `_resolve_key_slot_ids`, `_time_dimension_id` and `_held_values` helpers out of
  `builders/` into `local/` (for example `local/_availability.py`). That removes the
  builders → local edge. Alternatively, type `registry` as a Protocol and replace the `isinstance`
  with a capability method. Either way the noqa goes.
- **`model/urn.py:245`.** `owner_urn` needs `owner_classes`, which reflects over every scheme class.
  A URN value type asking the model's class registry is an inherent dependency. Keep the local
  import, or move `SdmxUrn.owner()` out of `SdmxUrn` (an API change). The reason is recorded.
  Classified SJ.

Net effect: PLC0415 in src goes from 16 to 1, or to 2 if `contentconstraint` is left as is.

### pyrefly bad-override (10): one root cause, one fix

Sites: `model/expr.py:112, 120` (`ItemExpr`), `query/_expr.py:533, 536` (aggregate),
`836, 849` (column `Pred`), `2258, 2262` (window `WinPred`), `2493, 2496` (case-fold column).

All ten are `__eq__`/`__ne__` returning a predicate object instead of `bool`. That is a deliberate
breach of `object.__eq__`'s contract, the same one polars `Expr` and SQLAlchemy `ColumnElement`
make, and both carry `# type: ignore[override]` for it. pyrefly is right to report it. The kind is
**SJ**, but none of the ten sites records a reason (**RM**). The use of `@override` is also
inconsistent: 836, 849, 2258 and 2262 have it; 112, 120, 533, 536, 2493 and 2496 do not. pyrefly's
`missing-override-decorator` does not fire on `object` dunders (probe in `scratch/probe/p.py`).

**Proposed fix (10 → 2):** a generic operator mixin in `model/`. `model/` cannot import `query/`,
but `query/` can import `model/`:

```python
class Operators[P]:
    __slots__ = ()
    def _compare(self, op: str, other: object) -> P: raise NotImplementedError
    @override
    def __eq__(self, other: object) -> P:  # pyrefly: ignore[bad-override]  -- DSL operator; see polars Expr
        return self._compare("=", other)
    @override
    def __ne__(self, other: object) -> P:  # pyrefly: ignore[bad-override]
        return self._compare("!=", other)

class Col[R](Operators[Pred[R]]):
    @override
    def _compare(self, op: str, other: object) -> Pred[R]: ...
```

Probed under `preset = "all"` (`scratch/probe/q.py`): 0 errors, 2 suppressed, and
`assert_type(c == 1, Pred[int])` holds. Each class's body, including the `None` refusal at 836 and
`Fold.CASE` at 2493, moves into `_compare`. The mixin can also own `__hash__ = id`, which most of
these classes define by hand. The two remaining ignores carry the written reason once.

### pyrefly bad-return (4)

`model/in_memory_registry.py:240` (`get`: store value to phantom `T`), `:248` (`get_all`:
`_by_type` values to `list[T]`), `api/session.py:163, 184` (`get`, `get_at_least`: `_map` value to
`T`).

CLAUDE.md endorses exactly this pattern: "localize the one unsafe `object -> T` step to the
accessor (e.g. a `get[T]` return with an approved `# pyrefly: ignore[...]`)". `T` is a phantom on
`SdmxUrn`, so no runtime check can recover it. **SJ**, but **RM**: none of the four says so.
The two `session.py` sites can be one: have `get` and `get_at_least` call a private `_held[T](key,
urn: SdmxUrn[T]) -> T | None` that carries the single ignore. Net 4 → 3.

### The rest

| Site | Rule | Stated reason | Verdict |
|---|---|---|---|
| `model/message.py:354` | pyrefly missing-attribute | none | **FIX + RM.** Replace `cls.__attrs_attrs__` with `attrs.fields(cls)`. Variant run: 0 errors, suppressed count 100 → 99. |
| `model/annotations.py:164` | pyrefly implicit-any-attribute | "mutable container, explicitly unhashable" | **FIX.** Write `__hash__: ClassVar[None] = None`, the spelling `message.py:107` already uses (its comment explains why it is correct). Variant run: 0 errors. A bare `__hash__ = None` still fires. |
| `model/ref.py:173` | UP046 | "basedpyright infers `T` invariant … pyrefly does not … verified against both checkers" | **FIX: the reason has expired.** basedpyright was retired in #425, and this comment itself says pyrefly accepts PEP 695 here. Variant `class Ref[T_co]:` gives **0 errors** over src+tests+bench. Drop the module `T_co` TypeVar if nothing else uses it. |
| `model/urn.py:56` | UP046 | "phantom; pyrefly infers invariant … verified against both checkers" | **SJ, stale wording.** Variant `class SdmxUrn[T_co]:` gives **148 errors** under pyrefly 1.5.2 (`SdmxUrn[Codelist]` not assignable to `SdmxUrn[object]`). Still needed. Rewrite the comment to drop basedpyright and "both checkers", and record the 148. |
| `model/urn.py:138` | ARG003 | phantom type witness | SJ. Documented in CLAUDE.md as the `type[T]` witness pattern. |
| `model/ref.py:281` | ANN401 | dynamic proxy (`Ref.__getattr__`) | SJ. One of CLAUDE.md's two named exceptions. |
| `storage/readers.py:2787` | ANN401 | runtime dispatch on artefact_type | SJ. CLAUDE.md's other named exception. |
| `model/ref.py:398` | N818 (`UnresolvedRef`) | **none** | SJ in substance (public exception name; renaming is a break) but **RM**. Add the reason. |
| `api/policy.py:31` | N818 (`RegistryUnavailable`) | "#46 vocabulary" | SJ |
| `model/validation.py:234` | N818 (`SdmxErrorMessage`) | SDMX's element name | SJ |
| `builders/contentconstraint.py:340, 344` | TRY004 ×2 | "data/registry condition, not a caller type bug" (on 340 only) | **FIX.** `_resolve_key_slot_ids` redoes the flow → DSD hop that `EditionRegistry.dsd()` (local/registry.py:1790) already provides, and its own docstring says it "Mirrors … `LocalRegistry.dsd`". Use `dsd = registry.dsd(dataflow_urn)`; `if dsd is None: raise ValueError(...)`. No `isinstance` guard means no TRY004, and the duplicate code goes. Fits naturally with moving this module's registry code into `local/`. |
| `local/registry.py:3211` | FBT001 | **none** | **FIX + RM.** Make the parameter keyword-only: `_refuse_annotation_opt_out(*, annotations: bool, root: str)`. Private function, so only its callers change. |
| `api/registry.py:454-461` | D205 | **none** | **FIX + RM.** Two-line docstring summary on `_absorb`; rewrite it as one sentence on one line. |
| `__init__.py:241` | A001 (`sl.len`) | mirrors polars' `pl.len()`; module never calls the builtin | SJ |
| `formats/sdmx_ml/_closed_world.py:215` | SIM118 | ruff's fix (`for name in node`) iterates lxml *children*, and `node.attrib` costs +7% of a parse (#446) | SJ. A genuine tool false positive: ruff assumes dict semantics. Measured. |
| `storage/readers.py:144` | PLC0414 (`code_map as code_map`) | "re-export" | SJ, with an option: the one runtime caller (`local/registry.py:2517`, `readers.code_map`) could import from `storage._projections` directly. The module docstrings advertise `readers.code_map`, though, so the re-export is the documented surface. |
| `model/rollup.py:137` | S608 | composes a subquery from `AncestorMap.to_sql`'s constant template; no bind form for a subquery | SJ. A scoped line noqa is the shape ruff.toml asks for outside the exempt directories. |
| `query/_expr.py:2409` | BLE001 | a producer's failure (from `getattr(relation, "source")`) is not this call's | SJ. A deliberate structural probe; the reason is recorded. |

## src/ summary

| Class | Sites |
|---|---|
| FIX (code change removes it) | 14 PLC0415 + Ref UP046 + message missing-attribute + annotations implicit-any-attribute + 2 TRY004 + FBT001 + D205 = **21** |
| Reducible by consolidation | bad-override 10 → 2 (−8), bad-return 4 → 3 (−1) = **−9** |
| SJ, kept as is | 2 PLC0415 (real cycles), SdmxUrn UP046, ARG003, 2 ANN401, 3 N818, A001, SIM118, PLC0414, S608, BLE001 = **14** (plus 2 bad-override and 3 bad-return after consolidation) |
| RM (reason missing) | all 10 bad-override, all 4 bad-return, `UnresolvedRef` N818, FBT001, D205, message missing-attribute, schema.py:29 PLC0415 = **19** |
| DEAD | 0 |

If every fix and consolidation lands, src goes from **49 → 19**.

## ruff.toml subtractions

Counts are over the `just lint` scope (`src cli tests bench fuzz`). Brackets give src+cli only.

| Rule | Findings if re-enabled | Comment's claim | Verdict |
|---|---|---|---|
| D203 / D213 | 672 / 2114 | conflict with D211/D212 | SJ (mutually exclusive pairs) |
| COM812 | 2307 [859] | formatter handles it | SJ |
| SLF001 | 395 [120] | 0% true positive (#207) | SJ (measured) |
| **FA** | **0** | 3.14 needs no `__future__` | **DEAD.** FA rules cannot fire at `target-version = py314`. The entry is decorative. |
| D105 / D107 | 70 / 28 | self-evident / class docstring | SJ (style) |
| PLR0911 | 12 [9] | dispatch functions | SJ |
| PLR0913 | 85 [67] | PLR0917 polices positionals | SJ |
| PLR2004 | 658 [**15**] | "hundreds of noqa-justified call sites" | SJ for tests; the claim is stale for src (15). Consider a tests-only per-file ignore and fixing the 15. |
| **TD / FIX** | **0 / 0** | "active development" | **DEAD today**: no TODO/FIXME anywhere. Either drop them (a future TODO then needs the format) or record that they guard nothing. |
| CPY001 | 828 | not used | SJ |
| SIM108 | 2 [1] | single hit, `_data_common.py:280` | SJ, claim accurate |
| **ISC001** | **0** | formatter conflict | **DEAD**: 0 findings, and `ruff format` emits no conflict warning with it enabled under 0.17.1 |
| ERA001 | 28 [1] | docstring examples false-positive | Claim inaccurate: 27 of 28 are in `tests/typing/probe_*.py` and the one src hit is `model/collections.py:369` (`# "AGENCY:ID(version)"`). Could be a `tests/typing/**` per-file ignore with the rule on in src. |
| TC | 965 [556] | PEP 649; CLAUDE.md requires real imports | SJ |

Per-file-ignores:

| Entry | Findings it hides now | Comment's claim | Verdict |
|---|---|---|---|
| `__init__.py` = E402, F401, I | **0** | re-exports, unordered imports | **DEAD** |
| `storage/**` S608 | 46 | | SJ (policy) |
| `local/**` S608 | 14 | | SJ |
| `query/**` S608 | 13 | | SJ |
| `session.py` S608 | 2 | | SJ, but its own file argues against range ignores: 2 sites could be scoped noqa |
| `builders/**` S608 | **1** | | **FIX by the file's own rule** ("a directory-wide ignore that covers a single justified site is the shape this repo treats with suspicion"). Replace with one scoped noqa. |
| S608 raw-footprint claim | src now **76** (claimed 41), tests **38** (claimed 7) | | **Stale**; S608 sites have nearly doubled. |
| `tests/**` D, ANN, S101, ARG, PLC0415, RUF002, S311, DTZ, FBT, S608 | 5100, 3343, 11585, 136, 311, 12, 3, 47, 35, 38 | | SJ (test-code policy) |
| `examples/**` | n/a | | `examples/` is **not in `just lint`'s path list**. The entry configures a directory nothing lints. |
| `bench/**` | — | | SJ |

**Scope gap:** `tools/` (24 suppressions) is linted by neither `just lint` nor `pyrefly`. pyrefly's
`project-includes` is src, cli, bench, tests. Run directly, ruff reports **81 findings** in
`tools/`, including a dead `noqa: S603` at `tools/mutate_union.py:138` (RUF100). Running pyrefly
with `-c pyrefly.toml tools/*.py` reports 5 errors (2 bad-assignment, 1 unbound-name,
2 missing-import). CLAUDE.md says the typer arguments in `bench/` and `tools/` let "pyrefly check
every use", which is true for bench only.

## pyrefly.toml subtractions — claimed vs measured today

Measured with all subtractions on at once. For the TEMPORARY rules a second run turned on only
those rules, and the counts matched.

| Rule | Claimed | Today src+cli / tests / bench | Note |
|---|---|---|---|
| implicit-bool | 557 | 1459 / 698 / 93 | grown 2.6× in src (house style, SJ) |
| unknown-argument-type | 137 | 62 / 1029 / 15 | |
| unknown-variable-type | 20 | 58 / 1209 / 22 | |
| unused-call-result | 106 | 224 / 1755 / 57 | |
| explicit-any | 241 | 33 / 204 / 1 | ratcheted separately |
| implicit-reexport | 13 | 35 / 58 / 3 | "revisit as an API-surface pass" |
| **explicit-any-use** (TEMPORARY in src) | 1320 / 2153 / 51 | **1366 / 2196 / 51** | rising |
| **partially-unknown-type** (TEMPORARY in src) | 579 / 1857 / 75 | **595 / 1872 / 75** | rising |
| protected-access | 98 / 131 / 0 | 94 / 131 / 0 | SJ (SLF001 reasoning) |
| unknown-from-error | 78 / 127 / 0 | 78 / 128 / 0 | SJ |
| unused-type-ignore = true | "28 sites remain, all in tests/" | **23** | comment stale; CLAUDE.md's 23 is correct |

`[[sub-config]] tests/**`:

| Rule | Claimed | Today | |
|---|---|---|---|
| unannotated-return (standing) | 1842 | 2253 | |
| implicit-any-parameter (standing) | 917 | 1018 | |
| **unknown-attribute-access** (TEMPORARY) | 2119 | **2389** (+270) | |
| **open-unpacking** (TEMPORARY) | 371 | **440** (+69) | |
| **unknown-return-type** (TEMPORARY) | 91 | **121** (+30) | |
| **implicit-any-lambda** (TEMPORARY) | 134 | **183** (+49) | |

**Every TEMPORARY rule's count has risen since it was recorded.** A rule that is off cannot stop new
findings: the six TEMPORARY subtractions hold 9,288 findings (explicit-any-use 3,613 and
partially-unknown-type 2,542 across src, tests and bench, of which 2,087 are in src+cli+bench; and
3,133 from the four tests-only rules). That total matches the INFO line of the TEMPORARY-only run. The fix is a count ratchet like `check-any`: either pyrefly's
`--baseline` file with `--error-stale-baseline`, or a small `tools/` script that counts each
TEMPORARY kind and fails on any rise.

## tests/ suppressions (92)

| Kind | Count |
|---|---|
| `# pyrefly: ignore[...]` | 43: bad-argument-type 23, missing-attribute 8, no-matching-overload 4, unsupported-operation 3, bad-argument-count 2, not-iterable 1, bad-override 1, bad-assignment 1 |
| `# type: ignore[...]` (generic, so a blanket line suppression) | **23**, which confirms CLAUDE.md: arg-type 6, union-attr 4, misc 4, attr-defined 4, type-arg 2, assignment 2, index 1. They sit in 16 files, the most in `test_ref.py` (4). The mypy-style codes are decorative under pyrefly. Converting them needs approval. |
| noqa | 26: S310 8, S603 6, BLE001 4, E712 3, E711 1, UP006 1, T201 1, S102 1, PLW0603 1. The E711/E712 ones test DSL `==` overloads, and UP006 is "the point of the test"; all plausible. |

All are live: pyrefly reports 0 unused, and ruff RUF100 reports 0 over tests.

## Any ratchet

`tools/count_any.py`: **34, baseline 34**, passes. 14 of the 34 are in `sdmxlib/model/`
(convert.py 5, collections.py 4, and one each in _refshape, expr, message, ref, validation),
although CLAUDE.md says `Any` "must not leak into `sdmxlib.model`". This is outside this audit's
remit and worth a look.

## Metrics a milestone could track (values today)

| Metric | Today | Target after the fixes above |
|---|---|---|
| src suppression comments (noqa + pyrefly) | 49 (33 + 16) | 19 |
| — PLC0415 in src | 16 | 1–2 |
| — bad-override in src | 10 | 2 |
| — bad-return in src | 4 | 3 |
| — src suppressions without a written reason | 19 | 0 |
| cli/src suppressions | 0 | 0 |
| tests suppressions | 92 (23 type:ignore, 43 pyrefly, 26 noqa) | — |
| tests `# type: ignore` (blanket) | 23 | 0 (convert to `pyrefly: ignore[kind]`) |
| tools suppressions / tools findings outside any gate | 24 / ruff 81, pyrefly 5 | tools under `just lint` + pyrefly |
| ruff global ignores | 17 entries (FA, TD, FIX, ISC001 measure 0) | 13 |
| ruff per-file-ignore entries | 9 (`__init__.py` measures 0; `builders/**` S608 covers 1 site) | 7 |
| pyrefly `[errors]` subtractions | 10 off, 1 explicitly on | — |
| pyrefly suppressed count (`pyrefly check` INFO line) | 100 | ~89 |
| TEMPORARY pyrefly rules | 6 (2 src, 4 tests) | ratcheted, then falling |
| TEMPORARY findings | 9,288 total: src+cli+bench 2,087; tests 7,201 (of which 3,133 from the 4 tests-only rules) | ratchet: never rises |
| Any baseline | 34 (14 in model/) | — |
| Stale count claims in config comments | 7 (S608 41/7, type-ignore 28, PLR2004 "hundreds", ERA001 rationale, every pyrefly count) | 0, or re-measured with dates |
