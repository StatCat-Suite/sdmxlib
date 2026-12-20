# sdmxlib development tasks

# A gitignored `.env` sets per-machine variables without exporting them — the
# bundle tier's `SDMXLIB_BENCH_BUNDLE`, chiefly, which has no default location.
set dotenv-load

default:
    @just --list

# ── Dev ───────────────────────────────────────────────────────────────────────

# Ruff, with its *warnings* treated as failures too (#283).
#
# Ruff exits 0 on a `warning:` line, so a warning never fails the gate — and
# the working habit that develops is to filter them out of check output as
# noise. Two of them ("Invalid `# noqa` directive", from the literal text
# `# noqa` appearing inside a doc comment) survived three milestones that way.
# A finding that cannot fail is a finding nobody acts on.
#
# ruff 0.16 has no native warnings-as-errors flag; re-check when it does.
[group('dev')]
lint:
    #!/usr/bin/env bash
    set -uo pipefail
    out=$(uv run ruff check src cli tests bench fuzz tools 2>&1)
    status=$?
    echo "$out"
    if [[ $status -ne 0 ]]; then exit $status; fi
    if grep -q "^warning:" <<< "$out"; then
        echo "error: ruff emitted warnings; they fail the gate (#283)." >&2
        exit 1
    fi

# pyrefly at `preset = "all"` minus a documented deny-list (see pyrefly.toml)
# is the only type checker (#425). Keep it at 0 findings.
#
# It covers `src`, `tests` and `bench`. `bench/` is in because it was outside
# every gate and rotted to an ImportError unnoticed: the API moved (`Registry`
# -> `LocalRegistry`, `urn` -> `urn_for`) and nothing said so. `tests/` carries
# two subtractions, in pyrefly.toml's `[[sub-config]]`. Dead suppressions fail
# here too — `unused-ignore` and `unused-type-ignore` are both on — which is
# what retired `check-dead-ignores`. The TEMPORARY rules' findings are held in
# `tools/baselines/pyrefly.json`: a new one fails, and so does a fixed one
# still listed there, until `uv run pyrefly check --prune-baseline` drops it.
[group('dev')]
typecheck:
    uv run pyrefly check --error-stale-baseline

[group('dev')]
checkfmt:
    uv run ruff format --check src cli tests bench fuzz tools

# Docstrings stay pure Google style — no RST roles, no NumPy sections (#374).
#
# Three arms, because `ruff.toml`'s `convention = "google"` is not the gate it
# looks like: ruff's pydocstyle rules check a docstring's *structure* and never
# read its markup. The grep this replaced covered the roles only; the other two
# arms catch a NumPy section header and, via pydoclint's DOC003, a Sphinx
# field-list docstring (`:param x:`) that carries no role and no underline for
# a grep to find.
[group('dev')]
check-docstrings:
    #!/usr/bin/env bash
    set -euo pipefail
    uv run python tools/check_docstrings.py --check

# Fail on the two Writing style rules a pattern can check exactly (GH-84): a
# Markdown heading that is a question, and a fixed list of colon reveals and
# hook clauses. The rest of the rules need a reader; see CLAUDE.md.
[group('dev')]
check-prose:
    uv run python tools/check_prose.py --check

# Fail if `Any` in src/ grows past the recorded baseline (#284).
#
# `ANN401` bans an `Any`-annotated parameter, which is what CLAUDE.md claims
# is enforced — but it does not look *inside* generic arguments, and that is
# where 112 of the 171 occurrences live. `def f(x: Any)` is a finding;
# `def f(x: dict[str, Any])` is silent.
#
# No linter in the stack has a rule for it, so this is a ratchet rather than
# a rule: the same technique the pyrefly deny-list uses, where a number that
# cannot grow stands in for a check nobody has written. Each issue in %16
# lowers `tools/any_baseline.txt`, and lowering it is a visible diff.
[group('dev')]
check-any:
    #!/usr/bin/env bash
    set -euo pipefail
    uv run python tools/count_any.py --check

# Fail if a quality ratchet moves off its baseline in `tools/baselines/`:
# suppressions by rule, `cast` calls, `# type: ignore` in tests/, and issue
# references in docstrings and comments. A drop is recorded with
# `python tools/quality_metrics.py --write`; a rise needs a reason in its PR.
[group('dev')]
check-quality:
    uv run python tools/quality_metrics.py --check

# Print every quality metric: the ratchets and the reported counts.
[group('dev')]
quality:
    uv run python tools/quality_metrics.py

# Only public PyPI may be named in this repository. Development happens on
# machines that resolve through a private corporate mirror, and a lockfile,
# an `index-url`, or a stray `.netrc` would publish one organisation's
# internal infrastructure to every consumer of a public library. The guard is
# an allow-list rather than a search for the mirror's hostname: writing that
# hostname into the gate would itself be the leak.
# Unused code under src, tests/support, tools and bench; the rest of the tree
# counts as uses. Names vulture cannot see a use of sit in the tool's ALLOWED.
[group('dev')]
check-dead:
    uv run python tools/check_dead.py --check

[group('dev')]
check-indexes:
    #!/usr/bin/env bash
    set -euo pipefail
    uv run python tools/check_indexes.py --check

# Rewrite `formats/sdmx_ml/_allowed_children.py` from the vendored XSDs (#436).
#
# Run after refreshing `tests/schemas/`. The readers refuse an artefact holding
# an element its schema allows nowhere under that parent, and this table is
# what "allows" means; `test_closed_world.py` fails while it is stale.
[group('dev')]
generate-allowed-children:
    uv run python tools/generate_allowed_children.py

# Lint the GitHub workflows with zizmor (GH-220): unpinned actions, over-broad
# permissions, template injection. Offline, so it fits the inner loop; the
# hosted `zizmor` workflow adds the online audits.
[group('dev')]
lint-workflows:
    uv run zizmor --offline .

# Lint + typecheck (inner dev loop)
[group('dev')]
check: lint checkfmt check-docstrings check-prose check-any check-quality check-dead check-indexes lint-workflows typecheck

# Advisories `just audit` skips, each as `--ignore-vuln ID` with its reason.
# None today.
AUDIT_IGNORES := ""

# Check the locked dependencies against known vulnerabilities (GH-220).
#
# Reads the local uv.lock, which is gitignored, so it audits the environment
# this machine runs. Needs the network for the advisory database.
[group('test')]
audit:
    #!/usr/bin/env bash
    set -euo pipefail
    requirements=$(mktemp)
    trap 'rm -f "$requirements"' EXIT
    uv export --frozen --format requirements-txt --no-emit-workspace --quiet > "$requirements"
    uv run pip-audit -r "$requirements" --require-hashes --disable-pip --progress-spinner off {{AUDIT_IGNORES}}

# Format code
[group('dev')]
fmt:
    uv run ruff format src cli tests bench fuzz tools
    uv run ruff check --fix src cli tests bench fuzz tools

# ── Test ──────────────────────────────────────────────────────────────────────

# Run unit tests, in parallel across every core.
#
# Serial, the unit tier was 8m31s of `just ci`'s ~10 min; on 8 workers it is
# ~3m10s with the same tests and the same Hypothesis example counts — this
# changes how fast the suite runs, not what it checks. `--dist worksteal`
# measured the same as the default, so the default stays.
#
# `-p no:benchmark`: pytest-benchmark refuses to run under xdist, and the
# warning it raises is an error under our `filterwarnings`. No unit test uses
# the `benchmark` fixture (the bench tier does, and runs serially); one that
# did would fail here with "fixture not found", not pass silently.
#
# Then the `serial` tests, alone. Each races 16 or 32 threads of DuckDB reads
# (#75), and under `-n` the other workers keep every core busy, so each thread
# waits on a CPU slice to take the GIL back after every query: 22 s alone
# became 125-149 s in the pool, and it set the tier's wall time. Run after,
# they cost their own ~29 s, and the whole tier 170-220 s became ~140 s.
#
# `--dist worksteal` lets an idle worker take queued tests from a busy one.
# Under the default `load` scheduling, workers finish their share and wait
# on the one holding the long tests: the parallel half measured 134.5, 136.5
# and 142.9 s under `load` and 119.2 and 126.9 s under `worksteal`, runs
# interleaved, on 10 CPUs (GH-567).
[group('test')]
test:
    uv run pytest -m "unit and not serial" -n auto --dist worksteal -p no:benchmark
    uv run pytest -m "unit and serial" -p no:benchmark

# Run documentation example tests
[group('test')]
test-docs:
    uv run pytest -m docs

# Run all tests with coverage — same selection as `just ci`, so the reported
# number is the one the gate actually enforces.
[group('test')]
coverage:
    uv run pytest -m "unit or docs or integration" --cov --cov-report=term-missing --cov-report=xml --cov-report=html
    @echo "HTML report: htmlcov/index.html"

# Run integration tests (replays from cassettes; no network required)
[group('test')]
test-integration:
    uv run pytest -m integration --block-network

# Run the same tests against real SDMX REST endpoints (requires network).
# --disable-recording bypasses VCR entirely; without it the cassettes replay
# and nothing reaches the network, which is what this recipe used to do.
[group('test')]
test-live:
    uv run pytest -m integration --disable-recording

# Re-record VCR cassettes from live endpoints (requires network)
[group('test')]
record-cassettes:
    uv run pytest -m integration --record-mode=all

# Re-record ONE test's cassette (requires network). Prefer this to
# `record-cassettes`: that rewrites all of them, so a change to one test
# arrives as sixty modified files and a reviewer cannot see which recording
# actually moved. Takes a `-k` expression.
#
# just record-cassette test_resolve_partial_false_has_more_codes_than_partial
[group('test')]
record-cassette selector:
    uv run pytest -m integration --record-mode=all -k "{{ selector }}"

# Run the bundle tier's **assertions** — everything that asserts a property,
# without the eight pytest-benchmark measurements that only report a number.
#
# The split is by what the two halves are *for*, not by what they cost: an
# assertion has to fail when the code regresses, a measurement is a table you
# read. `--benchmark-skip` happens to draw exactly that line, since the
# measuring tests are the ones taking the `benchmark` fixture.
#
# In `ci` because a tier the gate never runs cannot fail, and #386 proved it:
# renaming `resolve_cache_size` to `resolve_cache_items` passed `just check`,
# passed 6,284 unit tests, and left this tier with 19 errors that nobody would
# have seen. Skips in ~0 s on a machine without the bundle, and says so.
#
# Without the `recompute` assertions, which redo publishing's own work: the
# census `publish` check recomputes every fingerprint, about 6.5 minutes and
# every core. `just bench-bundle` runs them. `SDMXLIB_BENCH_THREADS` (default
# 4) caps DuckDB's threads in this tier, so a run leaves the machine usable.
#
# Run the bundle tier's assertions, without the `recompute` ones
[group('test')]
bench-bundle-assertions *ARGS:
    uv run pytest tests/bench -m "bench and bundle and not recompute" --benchmark-skip {{ BENCH_COLS }} -rs {{ ARGS }}

# A bundle's data files read from Azurite, an S3 server and a GCS emulator,
# each in a container pinned by digest (GH-180). Without a container runtime it
# skips and says so on its own line. About 20 s once the images are pulled.
#
# Run the object-store tier
[group('test')]
test-stores *ARGS:
    uv run pytest tests/stores -m stores -p no:benchmark -rs {{ ARGS }}

# Everything in the gate but the bundle tier: lint, typecheck, unit, docs,
# cassette-replayed integration and the docs build. The loop to run while
# working, before the full `ci`.
#
# The gate without the bundle tier (about 3 minutes)
[group('test')]
ci-fast: check test test-docs test-integration docs-build

# Full CI gate: `ci-fast` + the bundle tier's assertions + the object-store tier.
# Integration is in the gate because it replays offline in ~3 s and covers the
# HTTP-facing modules that unit tests structurally cannot. The bundle
# assertions are in it because they are the only thing standing between a
# rename in `LocalRegistry`'s public API and a silently broken tier — ~96 s on
# the machine that holds the bundle, nothing anywhere else. The object-store
# tier is in it because only a real store's HTTP API shows a remote read break.
[group('test')]
ci: ci-fast audit bench-bundle-assertions test-stores

# Run the property-based tests with 20x the examples (local hunting; #215)
[group('test')]
test-properties:
    HYPOTHESIS_PROFILE=deep uv run pytest -m unit -k propert

# ── Mutation testing ──────────────────────────────────────────────────────────
# Local only, never CI. Coverage says a line ran; this says whether a test would
# have noticed it being wrong. See #213 and docs/design/mutation-testing.md.
#
# Budget an hour or more for the full scope, not the "~11 min" the pilot cost in
# #213 — the suite has roughly tripled since. Use `mutate-module` while working;
# the full run is for establishing a baseline.
#
# Two traps, both paid for in #252:
#
#   * Changing `[tool.mutmut]` in pyproject.toml alters the config fingerprint
#     and forces a full stats recollection — several minutes before the first
#     mutant runs. Time a scoped run *without* touching config, or you are
#     timing the recollection. (This invalidated one of #252's experiments.)
#   * mutmut forks per mutant, and a child that dies is booked as a timeout.
#     `tests/conftest.py` sets `no_proxy` so httpx cannot reach macOS
#     SystemConfiguration, which is not fork-safe and segfaulted 356 children.

# Mutate ONE module against ONE narrow set of tests. Start here.
#
#   just mutate-area src/sdmxlib/model/codelist.py tests/unit/model/test_codelist_skos.py
#
# Narrow is not only faster, it is more *correct*. mutmut forks each mutant off
# a parent that has already run the whole selected suite in-process, and
# children forked from a heavy parent are pathological — they get killed by
# RLIMIT_CPU and booked as timeouts (#303). Measured on the same function:
#
#   full test selection    14 mutants   14 timeouts   93 s
#   one test file          16 mutants    0 timeouts    7 s   <- correctly survived
#
# The score is "does this test file pin this code", not a module-wide score.
# See tools/mutate_area.py.
[group('mutate')]
mutate-area MODULE +TESTS:
    @uv run python tools/mutate_area.py {{ MODULE }} {{ TESTS }}

# Run mutation over the whole configured scope. Hours — prefer `mutate-area`
# unless you need a baseline. Goes through `tools/mutmut_forksafe.py`. That
# wrapper runs mutmut's fork-server mode (`process_isolation`), which keeps
# polars out of the forking parent (#314, and most of #303). It also preloads
# the native extensions and credits import-time hits (#458).
[group('mutate')]
mutate *ARGS:
    uv run python tools/mutmut_forksafe.py run --max-children 8 {{ ARGS }}

# Mutate one module or function:
#   just mutate-module sdmxlib.model.codelist
#   just mutate-module sdmxlib.model.validation.x__validate_hierarchy
#
# mutmut has no path flag, and it does **not** accept a prefix — passing one
# fails with "Filtered for specific mutants, but nothing matches". Only exact
# mutant names work, so this expands the prefix against `mutmut results` first.
#
# That means the module must already be in `only_mutate` and have been
# collected once. Widening the scope requires editing pyproject, which changes
# the config fingerprint and forces a full stats recollection — see the note
# above. `just mutate-scope` prints what is currently configured.
[group('mutate')]
mutate-module PREFIX *ARGS:
    #!/usr/bin/env bash
    set -uo pipefail
    names=$(uv run mutmut results | tr -d ' ' | cut -d: -f1 | grep "^{{ PREFIX }}" || true)
    if [ -z "$names" ]; then
        echo "no mutants match '{{ PREFIX }}'" >&2
        echo "is it in only_mutate? run: just mutate-scope" >&2
        exit 1
    fi
    echo "$(echo "$names" | wc -l | tr -d ' ') mutants match '{{ PREFIX }}'"
    uv run python tools/mutmut_forksafe.py run --max-children 8 {{ ARGS }} $names

# What `only_mutate` currently covers, and how big each entry is
[group('mutate')]
mutate-scope:
    @uv run python tools/mutate_scope.py

# Show surviving mutants
[group('mutate')]
mutate-results:
    uv run mutmut results

# Show one mutant's diff: just mutate-show sdmxlib.model.validation.x_validate_references__mutmut_4
[group('mutate')]
mutate-show MUTANT:
    uv run mutmut show {{ MUTANT }}

# ── Benchmarks ────────────────────────────────────────────────────────────────
# Local-only performance harness. Excluded from `just test` / `just ci` via
# the `bench` marker. See bench/README.md for the workflow.

# Calibration for microsecond-scale benchmarks. The query-DSL compile
# benchmarks run at 2-8 us, where pytest-benchmark's defaults time a *single*
# iteration per round: one scheduler blip or GC pause lands whole in a sample.
# Measured on the query suite, defaults vs these flags:
#
#   stddev / median, single-predicate compile   14%  ->  1.5%
#   iterations per round                          1  ->  1000
#   high-side outliers (of ~32k rounds)        1611  ->  3
#
# `min-time` makes calibration pack many iterations into each round so timer
# overhead amortises; `disable-gc` removes the long tail; `warmup` settles
# caches. Medians barely move under these — it was always the *spread* that
# was untrustworthy, which is why comparisons must read median and IQR, never
# mean and stddev.
#
# Run-to-run drift on identical code with these flags is <= 2%. Treat a delta
# under ~3% as noise; 5% is probably real; 10% certainly is.
BENCH_OPTS := "--benchmark-min-time=0.0005 --benchmark-disable-gc --benchmark-warmup=on"
BENCH_COLS := "--benchmark-columns=median,iqr,outliers,rounds,iterations --benchmark-sort=name"

# `-m "bench and not bundle"` deselects the real-bundle tier (#379). That tier
# reads a 2.6 GB bundle which is not, and cannot be, in the repo — so leaving
# it in would make `just bench` mean one thing on the machine that has the
# bundle and another everywhere else, and `bench/baselines/NAME/wall.json`
# would hold a different set of rows depending on who saved it. Run it with
# `just bench-bundle`.
#
# Run wall-time benchmarks (pytest-benchmark), synthetic fixtures only
[group('bench')]
bench *ARGS:
    uv run pytest tests/bench -m "bench and not bundle" --benchmark-only {{ BENCH_OPTS }} {{ BENCH_COLS }} {{ ARGS }}

# Run memory benchmarks (pytest-memray); --benchmark-disable so each test runs once
[group('bench')]
bench-mem:
    uv run pytest tests/bench -m "bench and not bundle" --memray --benchmark-disable

# Run both wall + memory
[group('bench')]
bench-all: bench bench-mem

# Needs $SDMXLIB_BENCH_BUNDLE pointing at a published bundle's publication
# directory (one holding `manifest.json`), in the environment or a `.env`. Unset, the
# tier skips and says so on its own line. *Set and wrong* is an error — that
# distinction is the issue: the previous real-data hook pointed at a workspace
# that no longer existed and reported it as three skips in the tail of the
# output for months.
#
# No `--benchmark-only`: this tier carries count assertions alongside its
# benchmarks, and those are the part that must fail when the code regresses.
# Assertions for open defects are `xfail(strict=True)` against their issue, so
# this recipe is green today and goes red the moment a fix lands without its
# marker removed.
#
# Run the real-bundle read benchmarks (#379, milestone %18)
[group('bench')]
bench-bundle *ARGS:
    uv run pytest tests/bench -m "bench and bundle" {{ BENCH_COLS }} -rs {{ ARGS }}

# sdmxlib against pysdmx and sdmx1 on one BIS corpus in SDMX-ML 2.1, 3.0 and
# SDMX-JSON 2.0: read/write speed, content agreement, and whether each
# library's output is schema-valid and readable by the others. Needs the
# optional `bench-compete` group; a report for humans, never in `ci`. See
# bench/compete/README.md.
#
# Compare sdmxlib with pysdmx and sdmx1 (speed, agreement, validity)
[group('bench')]
bench-compete *ARGS:
    uv run --group bench-compete python -m bench.compete {{ ARGS }}

# sdmxlib and pysdmx on single large codelists: UNSD CL_COMMODITY (68k
# codes), ECB CL_PROVIDER_FM_ID (104k), synthetic ones to 500k, and the
# bundle's CL_GEOGRAPHY (580k) when present. Fetches ~6 min on first run.
# sdmx1 is left out: its 2.1 writer is quadratic, minutes per round at 500k.
#
# Compare sdmxlib and pysdmx on very large codelists (scaling)
[group('bench')]
bench-compete-scale *ARGS:
    uv run --group bench-compete python -m bench.compete.scale {{ ARGS }}

# Network, and gigabytes on first fetch — never in `ci`. Fetches into the
# gitignored cache, then rewrites bench/sweep/summaries/. See
# bench/sweep/README.md.
#
# just sweep OECD          # one registry
# just sweep all           # every registry in bench/sweep/endpoints.py
#
# Sweep live registries through parse → validate → store → every writer (%20)
[group('bench')]
sweep +REGISTRIES:
    uv run python -m bench.sweep fetch {{ REGISTRIES }}
    uv run python -m bench.sweep run {{ REGISTRIES }}

# For iterating on sdmxlib itself, which is what the summaries measure.
#
# Re-analyse the cached registry documents without fetching
[group('bench')]
sweep-run +REGISTRIES:
    uv run python -m bench.sweep run {{ REGISTRIES }}

# Print a sweep summary's non-empty findings
[group('bench')]
sweep-show +REGISTRIES:
    uv run python -m bench.sweep show {{ REGISTRIES }}

# Needs a local Fusion Metadata Registry you may write to — never a public one,
# and never in `ci`, which replays the recordings instead
# (tests/integration/test_fmr_oracle.py). See bench/fmr/README.md.
#
# Record what FMR makes of our documents, for the replay test (#457)
[group('bench')]
fmr-record URL='http://127.0.0.1:8080':
    uv run python -m bench.fmr record --url {{ URL }}

# pysdmx is the optional `bench-compete` group, installed into a throwaway
# environment (`--isolated`) so it never lands in the project's: it brings
# pandas, which changes DuckDB's timings. Never in `ci`, which replays the
# recordings instead (tests/integration/test_pysdmx_oracle.py). See
# bench/pysdmx_oracle/README.md.
#
# Record what pysdmx makes of our SDMX-ML 3.1, for the replay test (#457)
[group('bench')]
pysdmx-record:
    uv run --isolated --group bench-compete python -m bench.pysdmx_oracle record

# What moved in one registry's sweep summary since REF — paste into the MR
[group('bench')]
sweep-delta REGISTRY REF='main':
    #!/usr/bin/env bash
    set -euo pipefail
    before=$(mktemp)
    git show "{{ REF }}:bench/sweep/summaries/{{ REGISTRY }}.json" > "$before" 2>/dev/null || true
    uv run python -m bench.sweep delta "$before" "bench/sweep/summaries/{{ REGISTRY }}.json"
    rm -f "$before"

# Snapshot the current bench results under bench/baselines/NAME/
[group('bench')]
bench-save NAME:
    #!/usr/bin/env bash
    set -euo pipefail
    DIR="bench/baselines/{{ NAME }}"
    mkdir -p "${DIR}"
    uv run pytest tests/bench -m "bench and not bundle" --benchmark-only {{ BENCH_OPTS }} \
        --benchmark-json="${DIR}/wall.json" --benchmark-columns=median,iqr
    uv run pytest tests/bench -m "bench and not bundle" --memray --benchmark-disable --memray-bin-path="${DIR}/mem" --memray-bin-prefix=mem
    echo "Saved baseline → ${DIR}"

# Diff current wall+mem against a saved baseline NAME; report-only
[group('bench')]
bench-compare NAME:
    #!/usr/bin/env bash
    set -euo pipefail
    DIR="bench/baselines/{{ NAME }}"
    if [[ ! -f "${DIR}/wall.json" ]]; then
        echo "error: no baseline at ${DIR}" >&2
        exit 1
    fi
    uv run pytest tests/bench -m "bench and not bundle" --benchmark-only --benchmark-compare="${DIR}/wall.json" --benchmark-columns=mean,median --benchmark-sort=name
    echo ""
    echo "Memory: re-run \`just bench-mem\` and eyeball against ${DIR}/mem/"

# ── Docs ──────────────────────────────────────────────────────────────────────

# The docs recipes put the repository root on PYTHONPATH, so the builder can
# import the Markdown extension `mkdocs.yml` names as `tools.mkdocs_issue_links`.

# Serve the docs site with Zensical (hot-reload)
[group('docs')]
docs:
    PYTHONPATH="{{ justfile_directory() }}" uv run zensical serve

# Build the static docs site with Zensical, from `mkdocs.yml`. `--strict` because a dangling mkdocstrings
# reference is otherwise a warning nobody reads: the §6 rename left
# `::: sdmxlib.local.registry.Registry` behind and the site went on building
# with a hole where the class reference should be. In the gate for that
# reason — the docs are part of the deliverable and the only check that reads
# every `:::` directive.
[group('docs')]
docs-build:
    PYTHONPATH="{{ justfile_directory() }}" uv run zensical build --strict

# ── Bench (concurrency suite) ─────────────────────────────────────────────────
# Standalone concurrency stress harness (issues #75–#79). Lives under
# bench/concurrency/. Distinct from the general pytest-benchmark suite
# defined above.

# Run concurrency benchmarks; compare to bench/concurrency/baselines.json
[group('bench')]
bench-concurrency:
    uv run python bench/concurrency/bench_concurrency.py

# Overwrite bench/concurrency/baselines.json with current numbers
[group('bench')]
bench-concurrency-update:
    uv run python bench/concurrency/bench_concurrency.py --update

# Tier-3 reads of a publication's data files in Azurite, per DuckDB cache
# setting (GH-185); uploads every data file, so not in `just ci`
#
# Measure tier-3 requests and bytes per cache setting
[group('bench')]
bench-tier3 EDITION *ARGS:
    uv run python -m bench.tier3.bench_tier3 {{ EDITION }} {{ ARGS }}

# Overwrite bench/tier3/baselines.json with current numbers
[group('bench')]
bench-tier3-update EDITION *ARGS:
    uv run python -m bench.tier3.bench_tier3 {{ EDITION }} --update {{ ARGS }}

# ── Release ───────────────────────────────────────────────────────────────────

# Step 1 — Preview next version and unreleased changelog (no files changed)
[group('release')]
release-1-preview:
    @echo "Next version: $(git-cliff --bumped-version)"
    @echo ""
    @git-cliff --bump --unreleased

# Step 2 — Start release/vX from origin/main and write CHANGELOG.md (pass VERSION to override)
[group('release')]
release-2-changelog VERSION='':
    #!/usr/bin/env bash
    # By default git-cliff determines the next version from commit messages.
    # Pass VERSION to pin (e.g. when a "!" breaking-change marker would push
    # an unwanted major bump):
    #   just release-2-changelog              # auto
    #   just release-2-changelog 0.14.0       # pin
    #
    # Prepend the unreleased section, never regenerate the file: GitHub's
    # history starts at a single "sdmxlib 0.69.0" commit, so every entry
    # before 0.69.1 exists only in CHANGELOG.md.
    set -euo pipefail
    if [[ -n "$(git status --porcelain)" ]]; then
        echo "error: the working tree has changes; commit or stash them first" >&2
        exit 1
    fi
    git fetch origin --tags
    git switch --detach origin/main
    OVERRIDE="{{ VERSION }}"
    if [[ -n "${OVERRIDE}" ]]; then
        NEXT="v${OVERRIDE#v}"
        git switch -c "release/${NEXT}"
        echo "Writing changelog pinned to ${NEXT}..."
        git-cliff --unreleased --tag "${NEXT}" --prepend CHANGELOG.md
    else
        NEXT=$(git-cliff --bumped-version)
        git switch -c "release/${NEXT}"
        echo "Writing changelog for ${NEXT}..."
        git-cliff --unreleased --bump --prepend CHANGELOG.md
    fi
    echo ""
    echo "Review CHANGELOG.md, then run: just release-3-pr"

# Step 3 — Bump the version, commit, push release/vX and open its PR
[group('release')]
release-3-pr:
    #!/usr/bin/env bash
    # The version comes from the branch release-2-changelog started, so a
    # pinned version is given once.
    set -euo pipefail
    BRANCH=$(git branch --show-current)
    if [[ "${BRANCH}" != release/v* ]]; then
        echo "error: not on a release/vX branch (run just release-2-changelog)" >&2
        exit 1
    fi
    VER="${BRANCH#release/}"
    just release-check-upgrading "${VER}"
    uv version "${VER#v}"
    # sdmxlib-cli is released with sdmxlib at the same version, pinned to it
    # (GH-67); `test_the_cli_is_locked_to_sdmxlibs_version` holds the three.
    uv version --package sdmxlib-cli "${VER#v}"
    sed -i.bak -E 's/"sdmxlib==[^"]+"/"sdmxlib=='"${VER#v}"'"/' cli/pyproject.toml && rm cli/pyproject.toml.bak
    git add CHANGELOG.md pyproject.toml cli/pyproject.toml
    git commit -m "chore(release): ${VER}"
    git push -u origin "${BRANCH}"
    NOTES=$(just release-notes "${VER}")
    gh pr create --base main --head "${BRANCH}" --title "chore(release): ${VER}" --body "${NOTES}"
    echo "Run just ci on this branch; when it is green, run: just release-4-merge"

# Step 4 — Merge the release PR, tag its merge commit, mint the GitHub release
[group('release')]
release-4-merge:
    #!/usr/bin/env bash
    # Run from the release/vX branch, only after a green `just ci` on it:
    # hosted CI runs no tests, so nothing else stands between this and main.
    set -euo pipefail
    BRANCH=$(git branch --show-current)
    if [[ "${BRANCH}" != release/v* ]]; then
        echo "error: not on a release/vX branch" >&2
        exit 1
    fi
    VER="${BRANCH#release/}"
    if [[ "$(gh pr view "${BRANCH}" --json state --jq .state)" != MERGED ]]; then
        gh pr merge "${BRANCH}" --merge
    fi
    # `gh pr merge` has exited 0 without merging; trust the state, not the exit.
    STATE=$(gh pr view "${BRANCH}" --json state --jq .state)
    if [[ "${STATE}" != MERGED ]]; then
        echo "error: the ${BRANCH} PR is ${STATE}, not merged" >&2
        exit 1
    fi
    MERGE=$(gh pr view "${BRANCH}" --json mergeCommit --jq .mergeCommit.oid)
    git fetch origin
    git switch main
    git merge --ff-only origin/main
    git tag -a "${VER}" -m "${VER}" "${MERGE}"
    git push origin "${VER}"
    NOTES=$(just release-notes "${VER}")
    gh release create "${VER}" --verify-tag --title "${VER}" --notes "${NOTES}"
    git branch -D "${BRANCH}"
    # The repo deletes a merged PR's branch itself (delete-branch-on-merge,
    # GH-58), so the remote branch is usually gone already. Delete it only if it
    # is still there, so a real failure to delete still stops the recipe (GH-89).
    if git ls-remote --exit-code --heads origin "${BRANCH}" >/dev/null; then
        git push origin --delete "${BRANCH}"
    fi
    git switch --detach "${VER}"
    echo "Released ${VER} on GitHub; checked out at the tag"
    echo "Next: just release-5-pypi"

# Run by release-3-pr before anything is committed or pushed. A release whose
# CHANGELOG.md section has "### Breaking Changes" must have changed
# docs/upgrading.md since the previous tag, the page that promises to cover
# every breaking change. 0.68.0 moved the store schema without a word there,
# and a bundle built by 0.67 was then emptied on open (GH-57)
#
# Refuse a breaking release whose upgrade guide is unchanged since the last tag
[group('release')]
release-check-upgrading VERSION:
    #!/usr/bin/env bash
    set -euo pipefail
    RAW="{{ VERSION }}"
    VER="v${RAW#v}"
    # Under pipefail, `release-notes | grep -q` fails on a match when grep's early
    # exit kills release-notes with SIGPIPE (GH-369), so the notes are captured
    # first. A failed release-notes, such as a version with no section, stops here.
    NOTES=$(just release-notes "${VER}")
    if ! grep -q '^### Breaking Changes' <<< "${NOTES}"; then
        echo "${VER} has no breaking changes; docs/upgrading.md need not change"
        exit 0
    fi
    PREV=$(git describe --tags --abbrev=0 --exclude "${VER}" HEAD)
    if git diff --quiet "${PREV}" HEAD -- docs/upgrading.md; then
        echo "error: ${VER} has breaking changes, but docs/upgrading.md is unchanged since ${PREV}." >&2
        echo "       Add a section for each one on main first, then rerun this step." >&2
        exit 1
    fi
    echo "${VER} has breaking changes, and docs/upgrading.md changed since ${PREV}"

# Steps 3 and 4 take their text from here, not from git-cliff's regeneration
# from commits, which would drop what was written by hand after step 2.
# Print a version's CHANGELOG.md section, as edited
[group('release')]
release-notes VERSION:
    #!/usr/bin/env bash
    set -euo pipefail
    VER="{{ VERSION }}"
    NOTES=$(awk -v head="## [${VER#v}]" 'index($0, head) == 1 {f = 1; next} /^## \[/ {f = 0} f' CHANGELOG.md | sed '/./,$!d')
    if [[ -z "${NOTES}" ]]; then
        echo "error: CHANGELOG.md has no section for ${VER#v}" >&2
        exit 1
    fi
    printf '%s\n' "${NOTES}"

# Step 5 — Follow the release workflow's publish, then check both packages on PyPI
[group('release')]
release-5-pypi:
    #!/usr/bin/env bash
    # Publishing runs on GitHub (`.github/workflows/release.yml`, GH-238):
    # step 4's `gh release create` starts it, it builds from the tag, and it
    # waits for the maintainer to approve the `pypi` environment in the
    # Actions tab before it uploads. This step waits for that run and then
    # asks PyPI for both packages at the tag's version.
    set -euo pipefail
    if ! VER=$(git describe --tags --exact-match HEAD 2>/dev/null); then
        echo "error: HEAD is not a release tag; run git switch --detach vX.Y.Z" >&2
        exit 1
    fi
    RUN=""
    for _ in $(seq 1 12); do
        RUN=$(gh run list --workflow release.yml --event release --limit 20 \
            --json databaseId,headBranch --jq ".[] | select(.headBranch == \"${VER}\") | .databaseId" | head -1)
        [[ -n "${RUN}" ]] && break
        sleep 5
    done
    if [[ -z "${RUN}" ]]; then
        echo "error: no release workflow run for ${VER}; did step 4 publish the GitHub release?" >&2
        exit 1
    fi
    echo "Approve the pypi environment: $(gh run view "${RUN}" --json url --jq .url)"
    if ! gh run watch "${RUN}" --exit-status; then
        echo "error: the release run failed; fix the cause, then gh run rerun ${RUN} --failed" >&2
        echo "       and run this step again (files already on PyPI are skipped)" >&2
        exit 1
    fi
    for PACKAGE in sdmxlib sdmxlib-cli; do
        if ! curl -fsS "https://pypi.org/pypi/${PACKAGE}/${VER#v}/json" >/dev/null; then
            echo "error: PyPI has no ${PACKAGE} ${VER#v}" >&2
            exit 1
        fi
    done
    echo "Published ${VER} to PyPI, with attestations; signed files are on the GitHub release"
