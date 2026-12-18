r"""Union mutation kills across several LIGHT test selections.

`mutate_area` answers "does *this* test file pin *this* code". For a module
exercised by a dozen files — the query compiler is — that under-reports badly,
and the obvious fix of naming every file at once is worse than the disease.

## The measurement that forced this tool

`src/sdmxlib/query/_compile.py`, 1266 mutants:

    1 test file       killed 334   survived 209   timeout   0
    14 test files     killed 471   survived  30   timeout 205   (partial, 706/1266)

Both numbers are wrong, in opposite directions.

The narrow run's 209 survivors are mostly killed by the other thirteen files,
so 62% is not the module's score. But the broad run re-created the timeout artefact: mutmut
forks each mutant off a parent that has already run the whole selection
in-process, and children forked from a heavy parent are killed by `RLIMIT_CPU`
and booked as **timeouts** rather than hangs. 205 of 706 verdicts were that
artefact, and the run took 16 minutes for work the narrow one did in 60
seconds.

So: run several *light* selections, and union the kills. A mutant is a real
survivor only when **no** group killed it. Each parent stays light, so the
timeout count stays at zero and every verdict means what it says.

## Reading the output

Per-group lines are `mutate_area`'s tally for that group, with the same
caveats — a survivor in group 3 may be killed by group 5. Only the union line
at the end is a claim about the module.

`no_tests` is not a gap on its own: it counts mutants no test *in that group*
covers, which is the normal case when a module is split across many files.

## Usage

    uv run python tools/mutate_union.py src/sdmxlib/query/_compile.py \
        tests/unit/query/test_query_compile.py,tests/unit/query/test_query_trimming.py \
        tests/unit/query/test_query_select.py,tests/unit/query/test_query_group_by.py

Each argument after the module is one comma-separated group. Budget a few
minutes per group. Keep groups to two or three files: that keeps the
parent light.
"""

# The timeout artefact and its 205 verdicts are recorded in #303.

import json
import pathlib
import shutil
import signal
import subprocess
import sys
import types
from typing import Annotated

import typer

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import mutate_area as ma


def _restore(pyproject: pathlib.Path, original: str) -> None:
    pyproject.write_text(original, encoding="utf-8")


def main(
    module: Annotated[str, typer.Argument(help="Module to mutate, e.g. src/sdmxlib/query/_compile.py.")],
    groups: Annotated[list[str], typer.Argument(help="Comma-separated test files, one group per argument.")],
    *,
    max_children: Annotated[int, typer.Option(help="Forked mutant runners at once.")] = 8,
) -> None:
    """Mutate one module under each test group in turn and report the union of their kills."""
    test_groups = [g.split(",") for g in groups]
    pyproject = ma.PYPROJECT
    original = pyproject.read_text(encoding="utf-8")

    # A killed run must not leave the mutmut config behind: the next `just
    # check` would then be reading a pyproject nobody edited on purpose. The
    # `finally` covers the normal exit and Ctrl-C; these cover the signals that
    # would otherwise skip it. Learned by killing a 16-minute run and finding
    # `only_mutate` still rewritten.
    def _bail(_signum: int, _frame: types.FrameType | None) -> None:
        _restore(pyproject, original)
        raise SystemExit(130)

    signal.signal(signal.SIGTERM, _bail)
    signal.signal(signal.SIGINT, _bail)

    #: Mutants no group has killed yet — intersected down per group.
    surviving: set[str] | None = None
    totals: list[int] = []
    timed_out = False
    try:
        for index, tests in enumerate(test_groups, 1):
            pyproject.write_text(ma.rewrite(original, module, tests), encoding="utf-8")
            # `mutants/` caches verdicts keyed on the old config. Without this
            # wipe a later group inherits the previous one's results — and
            # worse, mutmut skips re-running mutants it already has a verdict
            # for, so that group's kills never reach the union. `mutate_area`
            # does the same for the same reason; omitting it cost a 10-minute
            # run that never reported a group.
            shutil.rmtree(ma.ROOT / "mutants", ignore_errors=True)
            subprocess.run(  # noqa: S603
                # Not bare `mutmut run`: the wrapper preloads the native extensions a
                # forked child would otherwise abort loading, and credits import-time
                # hits to the tests that can see them (#314, #458).
                [sys.executable, "tools/mutmut_forksafe.py", "run", "--max-children", str(max_children)],
                cwd=ma.ROOT,
                check=False,
                capture_output=True,
            )
            # `mutmut results` lists only the *interesting* verdicts — killed
            # mutants are omitted entirely. So a group's listing is exactly its
            # NOT-killed set, and "killed by this group" is the complement.
            # Parsing it for `killed` yields nothing, which is the bug this
            # replaced: every mutant looked like a survivor.
            results = subprocess.run(
                [sys.executable, "-m", "mutmut", "results"],
                cwd=ma.ROOT,
                check=False,
                capture_output=True,
                text=True,
            )
            not_killed = {
                stripped.partition(": ")[0]
                for line in results.stdout.splitlines()
                if (stripped := line.strip()).startswith("sdmxlib.")
            }
            # Intersect: a mutant survives the union only if no group killed
            # it. Killed in a later group means absent from that group's
            # listing, which drops it here. "no tests" and "timeout" stay,
            # because neither is a kill.
            surviving = not_killed if surviving is None else surviving & not_killed

            # The tallies come from `export-cicd-stats`, which writes every
            # verdict including the kills `results` hides.
            subprocess.run(
                [sys.executable, "-m", "mutmut", "export-cicd-stats"],
                cwd=ma.ROOT,
                check=False,
                capture_output=True,
            )
            stats_file = ma.ROOT / "mutants" / "mutmut-cicd-stats.json"
            stats = json.loads(stats_file.read_text(encoding="utf-8")) if stats_file.is_file() else {}
            names = " ".join(pathlib.Path(t).name for t in tests)
            typer.echo(
                f"group {index}: {names:56} killed={stats.get('killed', 0):4} "
                f"survived={stats.get('survived', 0):4} timeout={stats.get('timeout', 0):3} "
                f"no_tests={stats.get('no_tests', 0):4}",
            )
            totals.append(stats.get("killed", 0))
            timed_out = timed_out or bool(stats.get("timeout"))
    finally:
        _restore(pyproject, original)

    survivors = sorted(surviving or ())
    typer.echo(f"\n  mutants killed by some group : {sum(totals)} (per-group kills, may overlap)")
    typer.echo(f"  survived every group         : {len(survivors)}")
    if timed_out:
        typer.echo("\n  timeouts above are suspect — see #303. If a group reports many,")
        typer.echo("  it is too heavy; split it further.")
    if survivors:
        typer.echo("\n  real survivors (no group killed these):")
        for name in survivors:
            typer.echo(f"    {name}")


if __name__ == "__main__":
    typer.run(main)
