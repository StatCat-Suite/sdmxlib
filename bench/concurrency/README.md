# Concurrency / read-path benchmarks

Pinned baseline numbers used to gauge perf impact of the concurrency
refactor in issues #75–#79. Not part of `just ci` — these run on demand.

## Usage

```bash
just bench-concurrency          # run all workloads, print delta vs baselines.json
just bench-concurrency-update   # overwrite baselines.json with current numbers
```

Workloads live in `bench_concurrency.py`. Baselines live in
`baselines.json`, pinned to a specific library version (`_version` key in
the file). Regressions print visibly but do **not** fail the run — bumping
the baseline is an explicit decision via `just bench-concurrency-update`.

## What's measured

| Workload | What it stresses |
|---|---|
| `single_get_dataflow_cold`, `single_get_dataflow_warm` | bare `reg.get(urn)` cost for a leaf artefact, with the cache cold and warm |
| `single_get_codelist_eager` | `reg.get(urn, eager=True)` — Ref resolution path |
| `single_code_map` | `reg.code_map(...)` — direct SQL helper |
| `concurrent_get_mixed_{N}w` | mixed `reg.get` at N workers, ops/sec |
| `concurrent_cache_hit_32w` | 32 threads × same URN — the FIFO-cache canary |

## Errors

The harness counts per-worker errors and reports them alongside throughput.
Each registry thread reads through its own cursor (#75), so every concurrent
workload reports zero errors.
