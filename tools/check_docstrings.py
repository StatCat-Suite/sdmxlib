"""Fail when a docstring drifts from plain Google style or names an issue.

## Why this exists, when `ruff.toml` already says `convention = "google"`

Because that setting is not the gate it looks like. Ruff's pydocstyle rules
check a docstring's **structure** — summary line, blank lines, punctuation —
and never read its markup or reject a NumPy section header. In the sibling
statcatlib project (then pinax) the same line sat declared and unenforced for
the life of the file while 98 Sphinx roles and 13 NumPy-sectioned docstrings
accumulated underneath it.

sdmxlib is at zero on all four arms. Each runs as a regression guard, so it
costs nothing while the tree is clean and stops the drift that cost pinax (now
statcatlib) a branch.

## The four arms

1. **No Sphinx/RST roles.** A grep, because no tool in the ecosystem models
   this: pydoclint and griffe both parse ``:class:`X` `` as ordinary prose,
   correctly, since banning a markup dialect is house policy rather than a
   correctness property.
2. **No NumPy section underlines** — matched as a section *name* followed by a
   rule, never a bare rule. That distinction is load-bearing here: `_dto.py`
   and `metadata_annotation.py` carry three RST-flavoured **prose** headings
   that a naive ``^-{3,}$`` grep flags.
3. **pydoclint `DOC003`** — a docstring whose shape is not Google even without
   an underline. Off by default upstream; needs `--check-style-mismatch`.
4. **No issue reference in a docstring or `#:` doc comment**, over every tree
   the project writes Python in. A docstring says what the code does; a
   reference that explains a decision sits in a plain comment beside it
   (CLAUDE.md, "Where an issue reference may sit"). The pattern is
   `quality_metrics.ISSUE_REF`, the one its plain-comment count uses.

Only DOC003 is consulted. pydoclint's other codes report 602 findings on this
tree — 179 `DOC203`, 96 `DOC103`, 93 `DOC101`, 86 `DOC201` and the rest —
and whether any of those are worth having is a separate question this gate
takes no position on. Same discipline as the old `check_dead_ignores.py`
(retired with basedpyright), which ran a whole checker and consulted
one rule.

## Usage

    uv run python tools/check_docstrings.py           # report
    uv run python tools/check_docstrings.py --check   # exit 1 if any
"""

import ast
import importlib.util
import io
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated

import typer

#: Checked as a whole. Tests and benchmarks carry docstrings that are prose for
#: a reader rather than API documentation, and the convention this enforces is
#: about the published surface.
TARGET = "src"
#: Every tree checked: the library, and the `sdmxlib-cli` workspace member.
#: One that does not exist under the root is skipped.
TARGETS = (TARGET, "cli/src")
#: Every tree the issue-reference arm reads: the docstring rule in CLAUDE.md
#: covers tests, tools and benchmarks as well as the library.
REFERENCE_TARGETS = (*TARGETS, "tests", "tools", "bench", "fuzz")

#: Sphinx/RST cross-reference roles. The list is the dialect, not the subset
#: seen so far — a guard that only bans what already appeared bans nothing.
_ROLE_NAMES = (
    "class",
    "meth",
    "func",
    "mod",
    "attr",
    "obj",
    "exc",
    "data",
    "ref",
    "doc",
    "term",
    "const",
    "keyword",
    "envvar",
    "option",
)
ROLE_RE = re.compile(rf":(?:py:)?(?:{'|'.join(_ROLE_NAMES)}):`")

#: The RST literal-block marker: a line ending in ``::``, whether a bare
#: ``Example::`` or a sentence such as ``Use it like this::``. Google style ends
#: the line in one colon and indents the block below it.
LITERAL_BLOCK_RE = re.compile(r"::\s*$")

#: NumPy section names. A line holding one of these *followed by a rule* is a
#: NumPy section; a rule under anything else is a prose heading and fine.
_SECTIONS = (
    "Parameters",
    "Other Parameters",
    "Returns",
    "Yields",
    "Receives",
    "Raises",
    "Warns",
    "Warnings",
    "See Also",
    "Notes",
    "References",
    "Examples",
    "Attributes",
    "Methods",
)
SECTION_RE = re.compile(rf"^\s*(?:{'|'.join(_SECTIONS)})\s*$")
RULE_RE = re.compile(r"^\s*[-=~^]{3,}\s*$")

Finding = tuple[str, int, str]


def _targets(root: Path) -> list[str]:
    return [target for target in TARGETS if (root / target).is_dir()]


def _python_files(root: Path) -> list[Path]:
    files = (p for target in _targets(root) for p in (root / target).rglob("*.py"))
    return sorted(p for p in files if "__pycache__" not in p.parts)


def _issue_ref() -> re.Pattern[str]:
    """`quality_metrics.ISSUE_REF`, loaded by path: `tools/` is not a package."""
    spec = importlib.util.spec_from_file_location("quality_metrics", Path(__file__).with_name("quality_metrics.py"))
    if spec is None or spec.loader is None:
        msg = "tools/quality_metrics.py did not load"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    pattern: re.Pattern[str] = module.ISSUE_REF
    return pattern


ISSUE_REF = _issue_ref()


def _doc_texts(text: str) -> Iterator[tuple[int, str]]:
    """Each docstring and `#:` comment in *text*, with the line it starts on."""
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            for statement in node.body:
                if (
                    isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant)
                    and isinstance(statement.value.value, str)
                ):
                    yield statement.lineno, statement.value.value
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT and token.string.startswith("#:"):
            yield token.start[0], token.string[2:]


def issue_references(root: Path) -> list[Finding]:
    """Every issue reference in a docstring or `#:` comment under `REFERENCE_TARGETS`."""
    found: list[Finding] = []
    for target in REFERENCE_TARGETS:
        if not (root / target).is_dir():
            continue
        for path in sorted((root / target).rglob("*.py")):
            if "__pycache__" in path.parts:
                continue
            for number, doc in _doc_texts(path.read_text(encoding="utf-8")):
                found.extend(
                    (str(path.relative_to(root)), number, f"issue reference {ref}") for ref in ISSUE_REF.findall(doc)
                )
    return found


def rst_markup(root: Path) -> list[Finding]:
    """Every Sphinx role and RST literal-block marker under `TARGET`."""
    found: list[Finding] = []
    for path in _python_files(root):
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            if ROLE_RE.search(line):
                found.append((str(path.relative_to(root)), number, f"Sphinx role: {line.strip()}"))
            elif LITERAL_BLOCK_RE.search(line):
                found.append((str(path.relative_to(root)), number, f"RST literal block: {line.strip()}"))
    return found


def numpy_sections(root: Path) -> list[Finding]:
    """Every NumPy section header — a section *name* underlined by a rule.

    Deliberately not every underlined line. Three module docstrings here head
    prose with an RST rule (`_dto.py:11`, `metadata_annotation.py:15` and `:35`)
    and are perfectly good Google-style docstrings; a rule-only match calls all
    three NumPy sections.
    """
    found: list[Finding] = []
    for path in _python_files(root):
        lines = path.read_text(encoding="utf-8").splitlines()
        for number, line in enumerate(lines[:-1], start=1):
            if SECTION_RE.match(line) and RULE_RE.match(lines[number]):
                found.append((str(path.relative_to(root)), number, f"NumPy section: {line.strip()!r} underlined"))
    return found


def style_mismatches(root: Path) -> list[Finding]:
    """Pydoclint's DOC003 — a docstring that is not Google style.

    Every other code is discarded. pydoclint exits non-zero whenever it reports
    anything, which here is the normal case, so only a crash counts as failure.
    """
    proc = subprocess.run(  # noqa: S603
        [
            "uv",
            "run",
            "pydoclint",
            "--style=google",
            "--check-style-mismatch=True",
            "--arg-type-hints-in-docstring=False",
            "--quiet",
            *_targets(root),
        ],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode not in (0, 1):
        sys.stderr.write(f"pydoclint failed to run:\n{proc.stdout[-2000:]}\n{proc.stderr[-2000:]}\n")
        raise SystemExit(2)

    # **stderr, not stdout.** pydoclint 0.9 writes its findings to stderr and
    # leaves stdout empty, so a parser reading stdout reports a clean tree
    # forever. Caught by sabotaging the arm rather than by reading the docs —
    # which is the argument for sabotaging every arm of a gate that starts at
    # zero, since "no findings" is what it says when it works *and* when it
    # does not.
    found: list[Finding] = []
    current = ""
    for raw in (proc.stderr + proc.stdout).splitlines():
        line = raw.rstrip()
        if line.endswith(".py"):
            current = line
        elif "DOC003" in line:
            number, _, message = line.strip().partition(":")
            found.append((current, int(number) if number.isdigit() else 0, message.strip() or line.strip()))
    return found


ARMS = (
    ("Sphinx/RST markup", rst_markup),
    ("NumPy section headers", numpy_sections),
    ("pydoclint DOC003 (not Google style)", style_mismatches),
    ("Issue references in docstrings", issue_references),
)


def main(*, check: Annotated[bool, typer.Option(help="Exit 1 when any finding is present.")] = False) -> None:
    """Docstring convention gate."""
    root = Path(__file__).resolve().parent.parent
    total = 0
    for label, arm in ARMS:
        found = arm(root)
        total += len(found)
        if not found:
            print(f"  ok    {label}")
            continue
        print(f"  FAIL  {label} — {len(found)}")
        for file, line, message in found:
            print(f"          {file}:{line}  {message}")

    if not total:
        print(f"{', '.join(f'{target}/' for target in _targets(root))}: docstrings are plain Google style")
        return
    if check:
        print(
            f"\n{total} finding(s). CLAUDE.md's convention is pure Google-style "
            "docstrings, with no RST roles, no NumPy sections and no issue references. "
            "A reference that explains a decision moves to a plain comment beside the code."
        )
        raise typer.Exit(1)


if __name__ == "__main__":
    typer.run(main)
