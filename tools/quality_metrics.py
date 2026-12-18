"""Measure the quality-pass metrics, and hold the countable ones with ratchets.

## What it measures

Each metric is a counter over the tree. A *ratchet* is a counter whose
counts are recorded in a baseline file under `tools/baselines/`; a
*reported* metric is printed and never fails anything.

A ratchet's baseline is a set of keyed counts (a rule code, or a tree), so
a fall in one key cannot hide a rise in another. `--check` fails when any
key moves off its baseline in either direction, the way `count_any.py`
does: a rise is a new occurrence to fix, and a fall is progress to record
with `--write`, so the lowered baseline shows in the diff. A PR that raises
a baseline says why in its description.

The ratchets:

- `suppressions`: suppression comments in `src/` and `cli/src/`, keyed by
  tool and rule code (`noqa:PLC0415`, `pyrefly:bad-override`).
- `cast`: calls to `typing.cast` in `src/` and `cli/src/`.
- `getattr`: three-argument `getattr` calls bound to a name without an
  annotation in `src/` and `cli/src/`; each binds an `Any`.
- `type-ignore`: `# type: ignore` comments in `tests/`, which suppress the
  whole line whatever their bracket says.
- `issue-refs-comments`: issue references (`#N`, `!N`, `%N`, `GH-N`) in plain
  comments, keyed by tree. A reference in a docstring or `#:` comment fails
  `tools/check_docstrings.py`, which reads the same `ISSUE_REF`.

- `pyrefly`: the findings pyrefly's baseline (`tools/baselines/pyrefly.json`)
  suppresses, keyed by rule and file. pyrefly matches a baseline entry on
  path, column and rule alone, ignoring the message and how many findings
  share them, so its baseline hides a new finding of a held rule at a column
  the file already uses. This count catches it.

## How it counts

Comments are found with `tokenize`, so a `#` inside a string is no comment.
Docstrings are found with the AST: any string statement in a module, class
or function body, which includes attribute docstrings. A file that does not
parse is skipped by the AST counters and still tokenised where it can be.

## Usage

    python tools/quality_metrics.py            # print every metric
    python tools/quality_metrics.py --check    # fail if a ratchet moved
    python tools/quality_metrics.py --write    # record every ratchet's counts
"""

import ast
import importlib.util
import io
import json
import re
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated

import typer

ROOT = Path(__file__).resolve().parent.parent
BASELINES = ROOT / "tools" / "baselines"
PYREFLY_BASELINE = BASELINES / "pyrefly.json"

#: The library's own code.
LIBRARY = ("src", "cli/src")
#: Every tree that carries Python the project writes.
PYTHON_TREES = ("src", "cli/src", "tests", "tools", "bench", "fuzz")

#: An issue reference: a GitLab issue, merge request or milestone, or a
#: GitHub issue. The lookbehind keeps `&#123;` (an XML character reference),
#: `a/b#1` (a URL fragment) and `x1` from matching.
ISSUE_REF = re.compile(r"(?<![\w/&])[#!%]\d+\b|\bGH-\d+\b")

_NOQA = re.compile(r"#\s*noqa(?::\s*(?P<codes>[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*))?", re.IGNORECASE)
_BRACKETED = re.compile(r"#\s*(?P<tool>pyrefly|type|pyright):\s*ignore(?:\[(?P<codes>[^\]]*)\])?")
_RUFF_BLOCK = re.compile(r"#\s*ruff:\s*(?P<form>disable|enable|ignore|file-ignore)\[(?P<codes>[^\]]*)\]")


def python_files(trees: tuple[str, ...], root: Path = ROOT) -> Iterator[tuple[str, Path]]:
    """Each `.py` file under *trees*, with the tree it belongs to."""
    for tree in trees:
        base = root / tree
        if base.is_dir():
            for path in sorted(base.rglob("*.py")):
                yield tree, path


def comments(text: str) -> Iterator[str]:
    """Each comment token in *text*, `#` included."""
    try:
        for token in tokenize.generate_tokens(io.StringIO(text).readline):
            if token.type == tokenize.COMMENT:
                yield token.string
    except tokenize.TokenError, IndentationError, SyntaxError:
        return


def suppressions(text: str) -> Counter[str]:
    """Suppression comments in *text*, keyed `tool:code` (`tool` when it names no code)."""
    found: Counter[str] = Counter()
    for comment in comments(text):
        if match := _NOQA.search(comment):
            codes = match["codes"]
            for code in re.split(r"\s*,\s*", codes) if codes else [""]:
                found[f"noqa:{code}" if code else "noqa"] += 1
        if match := _BRACKETED.search(comment):
            codes = [c.strip() for c in (match["codes"] or "").split(",") if c.strip()]
            for code in codes or [""]:
                found[f"{match['tool']}:{code}" if code else match["tool"]] += 1
        if match := _RUFF_BLOCK.search(comment):
            for code in (c.strip() for c in match["codes"].split(",") if c.strip()):
                found[f"ruff-{match['form']}:{code}"] += 1
    return found


def casts(text: str) -> int:
    """Calls to `cast(...)` or `typing.cast(...)` in *text*."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0
    total = 0
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (isinstance(func, ast.Name) and func.id == "cast") or (
            isinstance(func, ast.Attribute)
            and func.attr == "cast"
            and isinstance(func.value, ast.Name)
            and func.value.id == "typing"
        ):
            total += 1
    return total


def type_ignores(text: str) -> int:
    """`# type: ignore` comments in *text*, with or without a bracket."""
    return sum(1 for comment in comments(text) if re.search(r"#\s*type:\s*ignore\b", comment))


def comment_issue_refs(text: str) -> int:
    """Issue references in the plain comments of *text*: every comment but `#:`."""
    return sum(len(ISSUE_REF.findall(c[1:])) for c in comments(text) if not c.startswith("#:"))


def unannotated_getattr(text: str) -> int:
    """Plain assignments of a three-argument `getattr`, which bind an `Any`."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Assign)
        and isinstance(node.value, ast.Call)
        and isinstance(node.value.func, ast.Name)
        and node.value.func.id == "getattr"
        and len(node.value.args) == 3
    )


def count_test_functions(text: str) -> int:
    """Functions named `test_*` in *text*, methods included."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return 0
    return sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_")
    )


def _per_file(trees: tuple[str, ...], count: Callable[[str], int], root: Path) -> int:
    return sum(count(path.read_text(encoding="utf-8")) for _, path in python_files(trees, root))


def _per_tree(trees: tuple[str, ...], count: Callable[[str], int], root: Path) -> Counter[str]:
    found: Counter[str] = Counter()
    for tree, path in python_files(trees, root):
        if n := count(path.read_text(encoding="utf-8")):
            found[tree] += n
    return found


def _suppressions(root: Path) -> Counter[str]:
    found: Counter[str] = Counter()
    for _, path in python_files(LIBRARY, root):
        found.update(suppressions(path.read_text(encoding="utf-8")))
    return found


def pyrefly_held(report: str, root: Path = ROOT) -> Counter[str]:
    """The baselined findings in a `pyrefly check --output-format json` *report*, keyed `rule path`."""
    decoded: dict[str, list[dict[str, object]]] = json.loads(report)
    held: Counter[str] = Counter()
    for finding in decoded["errors"]:
        if finding.get("baselined") is not True:
            continue
        path = Path(str(finding["path"]))
        if path.is_absolute():
            path = path.relative_to(root)
        held[f"{finding['name']} {path.as_posix()}"] += 1
    return held


def _pyrefly(root: Path) -> Counter[str]:
    """Run pyrefly over the project at *root*, reporting baselined findings as warnings, and count them."""
    run = subprocess.run(
        [sys.executable, "-m", "pyrefly", "check", "--baseline-error-level", "warn", "--output-format", "json"],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if not run.stdout.strip():
        msg = f"pyrefly wrote no report (exit {run.returncode}):\n{run.stderr}"
        raise RuntimeError(msg)
    return pyrefly_held(run.stdout, root)


@dataclass(frozen=True)
class Ratchet:
    """A metric held at its recorded counts.

    Attributes:
        name: The baseline's file name, without `.txt`.
        description: One line for the table and the baseline's header.
        measure: The keyed counts for a repository root.
    """

    name: str
    description: str
    measure: Callable[[Path], Counter[str]]

    def baseline_path(self, root: Path = ROOT) -> Path:
        """Where the recorded counts live, under repository *root*."""
        return root / "tools" / "baselines" / f"{self.name}.txt"


@dataclass(frozen=True)
class Reported:
    """A metric printed for the record; nothing reads it as a gate.

    Attributes:
        description: One line for the table.
        measure: The value for a repository root.
    """

    description: str
    measure: Callable[[Path], int]


RATCHETS = (
    Ratchet("suppressions", "Suppression comments in the library, by rule", _suppressions),
    Ratchet("cast", "`typing.cast` calls in the library", lambda r: Counter({"total": _per_file(LIBRARY, casts, r)})),
    Ratchet(
        "getattr",
        "Three-argument `getattr` bound without an annotation",
        lambda r: Counter({"total": _per_file(LIBRARY, unannotated_getattr, r)}),
    ),
    Ratchet("type-ignore", "`# type: ignore` comments in tests/", lambda r: _per_tree(("tests",), type_ignores, r)),
    Ratchet(
        "issue-refs-comments",
        "Issue references in plain comments, by tree",
        lambda r: _per_tree(PYTHON_TREES, comment_issue_refs, r),
    ),
    Ratchet("pyrefly", "Findings pyrefly's baseline suppresses, by rule and file", _pyrefly),
)


def _pyrefly_baseline_entries(_root: Path) -> int:
    if not PYREFLY_BASELINE.exists():
        return 0
    errors = json.loads(PYREFLY_BASELINE.read_text(encoding="utf-8")).get("errors", [])
    return len(errors) if isinstance(errors, list) else 0


def _any_total(root: Path) -> int:
    spec = importlib.util.spec_from_file_location("count_any", root / "tools" / "count_any.py")
    if spec is None or spec.loader is None:
        return 0
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    survey: Callable[[], dict[str, int]] = module.survey
    return sum(survey().values())


REPORTED = (
    Reported("Unit test functions", lambda r: _per_file(("tests/unit",), count_test_functions, r)),
    Reported("`test_*.py` directly in tests/unit", lambda r: len(list((r / "tests" / "unit").glob("test_*.py")))),
    Reported("`Any` as a type in src/ (ratcheted by `just check-any`)", _any_total),
    Reported("Entries in pyrefly's baseline file", _pyrefly_baseline_entries),
)


def read_baseline(path: Path) -> Counter[str] | None:
    """The keyed counts recorded in *path*, or None if there is no file."""
    if not path.exists():
        return None
    counts: Counter[str] = Counter()
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            value, key = stripped.split(maxsplit=1)
            counts[key] = int(value)
    return counts


def write_baseline(ratchet: Ratchet, counts: Counter[str], path: Path | None = None) -> None:
    """Record *counts* as *ratchet*'s baseline."""
    lines = [
        f"# {ratchet.description}.",
        "# Written by `python tools/quality_metrics.py --write`; a raised count",
        "# needs a reason in its PR. See tools/quality_metrics.py.",
        *(f"{counts[key]} {key}" for key in sorted(counts) if counts[key]),
    ]
    (path or ratchet.baseline_path()).write_text("\n".join(lines) + "\n", encoding="utf-8")


def drift(baseline: Counter[str], current: Counter[str]) -> list[str]:
    """One line per key whose count moved, rises first."""
    keys = sorted(set(baseline) | set(current))
    rises = [f"  {k}: {baseline[k]} -> {current[k]}" for k in keys if current[k] > baseline[k]]
    falls = [f"  {k}: {baseline[k]} -> {current[k]}" for k in keys if current[k] < baseline[k]]
    return rises + falls


def check(ratchets: tuple[Ratchet, ...] = RATCHETS, root: Path = ROOT) -> list[str]:
    """The failure message for each ratchet off its baseline; empty when all hold."""
    failures: list[str] = []
    for ratchet in ratchets:
        baseline = read_baseline(ratchet.baseline_path(root))
        if baseline is None:
            failures.append(f"{ratchet.name}: no baseline; run `python tools/quality_metrics.py --write`")
            continue
        current = ratchet.measure(root)
        moved = drift(baseline, current)
        if not moved:
            continue
        rose = any(current[k] > baseline[k] for k in set(baseline) | set(current))
        advice = (
            "Remove the new occurrence, or raise the baseline with --write and say why in the PR."
            if rose
            else "Record the drop with --write, so the lower baseline shows in the diff."
        )
        failures.append(
            f"{ratchet.name} moved off its baseline ({ratchet.baseline_path(root).name}):\n"
            + "\n".join(moved)
            + f"\n  {advice}"
        )
    return failures


def main(
    *,
    check_only: Annotated[bool, typer.Option("--check", help="Fail if a ratchet moved off its baseline.")] = False,
    write: Annotated[bool, typer.Option(help="Record every ratchet's current counts as its baseline.")] = False,
) -> None:
    """Print the quality metrics, or check or record the ratchets."""
    if write:
        BASELINES.mkdir(exist_ok=True)
        for ratchet in RATCHETS:
            counts = ratchet.measure(ROOT)
            write_baseline(ratchet, counts)
            typer.echo(f"{ratchet.name}: {sum(counts.values())}")
        return
    if check_only:
        failures = check()
        for failure in failures:
            typer.echo(f"error: {failure}", err=True)
        if failures:
            raise typer.Exit(1)
        return
    for ratchet in RATCHETS:
        counts = ratchet.measure(ROOT)
        typer.echo(f"{sum(counts.values()):7,d}  {ratchet.description} (ratchet)")
        for key in sorted(counts, key=lambda k: (-counts[k], k)):
            typer.echo(f"{counts[key]:13,d}  {key}")
    for metric in REPORTED:
        typer.echo(f"{metric.measure(ROOT):7,d}  {metric.description}")


if __name__ == "__main__":
    typer.run(main)
