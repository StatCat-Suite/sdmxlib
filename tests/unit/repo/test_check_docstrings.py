"""Tests for `tools/check_docstrings.py` — the docstring convention gate.

A gate tool needs tests for the reason `test_count_any.py` gives: when it
breaks, it breaks **open**. A check that finds nothing reports the same green
whether the tree is clean or the check is broken, and nobody investigates a
passing gate.

That is not hypothetical here. The pydoclint arm shipped reading `proc.stdout`,
which is empty — pydoclint 0.9 writes findings to stderr — so it reported a
clean tree on a file it had just flagged. It was caught by sabotaging the arm,
and the cases below are the standing version of that sabotage.

Two things get equal weight: that each arm **catches** its own violation, and
that the NumPy arm does **not** fire on a prose heading. The issue predicted the
second by name, because `_dto.py` and `metadata_annotation.py` head prose with
an RST rule and a naive `^-{3,}$` grep calls all three NumPy sections.
"""

# The issue is #374.

from __future__ import annotations

import importlib.util
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Protocol, TypeGuard

import pytest

from tests.support.repo import ROOT

_TOOL = ROOT / "tools" / "check_docstrings.py"

type _Finding = tuple[str, int, str]
type _Arm = Callable[[Path], list[_Finding]]


class _Tool(Protocol):
    """The part of `tools/check_docstrings.py` these tests call, typed."""

    TARGET: str
    REFERENCE_TARGETS: tuple[str, ...]
    ARMS: tuple[tuple[str, _Arm], ...]

    def rst_markup(self, root: Path) -> list[_Finding]: ...
    def numpy_sections(self, root: Path) -> list[_Finding]: ...
    def style_mismatches(self, root: Path) -> list[_Finding]: ...
    def issue_references(self, root: Path) -> list[_Finding]: ...


def _is_tool(module: ModuleType) -> TypeGuard[_Tool]:
    """Whether *module* has every member `_Tool` names."""
    members = {name for name in dir(_Tool) if not name.startswith("_")} | set(_Tool.__annotations__)
    return all(hasattr(module, name) for name in members)


def _load() -> _Tool:
    """Load the tool by path: a test importing from `tools/` aborts the mutation run."""
    spec = importlib.util.spec_from_file_location("check_docstrings", _TOOL)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert _is_tool(module)
    return module


check_docstrings = _load()

pytestmark = pytest.mark.unit


def _tree(tmp_path: Path, body: str) -> Path:
    """A throwaway root holding `src/probe.py`, so the arms can scan it."""
    src = tmp_path / check_docstrings.TARGET / "pkg"
    src.mkdir(parents=True)
    (src / "probe.py").write_text(body, encoding="utf-8")
    return tmp_path


# ── arm 1: Sphinx / RST markup ────────────────────────────────────────────


@pytest.mark.parametrize(
    "role",
    [":class:`Codelist`", ":meth:`get`", ":func:`parse`", ":exc:`ValueError`", ":py:attr:`id`", ":ref:`guide`"],
)
def test_a_sphinx_role_is_found(tmp_path: Path, role: str) -> None:
    """The list is the dialect, not the subset seen so far.

    A guard that only bans what already appeared bans nothing — `:exc:`,
    `:ref:` and the `py:`-prefixed spellings had never occurred here, which is
    exactly why they are the ones that would slip in.
    """
    found = check_docstrings.rst_markup(_tree(tmp_path, f'"""Summary naming {role} the RST way."""\n'))
    assert len(found) == 1
    assert role in found[0][2]


@pytest.mark.parametrize(
    ("body", "finding"),
    [
        pytest.param(
            '"""Summary.\n\n    Example::\n\n        x = 1\n    """\n',
            "RST literal block: Example::",
            id="example_section",
        ),
        pytest.param(
            '"""Summary.\n\n    Use it as a context manager::\n\n        with x:\n            pass\n    """\n',
            "RST literal block: Use it as a context manager::",
            id="prose_line_ending_in_a_marker",
        ),
    ],
)
def test_an_rst_literal_block_is_found(tmp_path: Path, body: str, finding: str) -> None:
    """RST opens a literal block after `Example::` and at the end of any sentence, `like this::`."""
    found = check_docstrings.rst_markup(_tree(tmp_path, body))
    assert [f[2] for f in found] == [finding]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(
            '"""Summary naming std::vector and x[::2] mid-line."""\nx = [1, 2][::2]\n', id="double_colon_inside_a_line"
        ),
        pytest.param('"""Summary.\n\n    Example:\n        x = 1\n    """\n', id="google_example_section"),
    ],
)
def test_text_that_is_not_markup_is_not_found(tmp_path: Path, body: str) -> None:
    """A `::` inside a line opens no block, and one colon is the Google spelling, which must stay legal."""
    assert check_docstrings.rst_markup(_tree(tmp_path, body)) == []


# ── arm 2: NumPy sections, and the false positive it must avoid ───────────


@pytest.mark.parametrize("section", ["Parameters", "Returns", "Raises", "Attributes", "See Also", "Notes"])
def test_a_numpy_section_is_found(tmp_path: Path, section: str) -> None:
    body = f'"""Summary.\n\n    {section}\n    {"-" * len(section)}\n    x : int\n        A thing.\n    """\n'
    found = check_docstrings.numpy_sections(_tree(tmp_path, body))
    assert len(found) == 1, f"{section} underlined is a NumPy section"
    assert section in found[0][2]


@pytest.mark.parametrize(
    "heading",
    ["Conventions for wire Structs — read before adding one", "Why a *projection*, not persisted DSD content"],
)
def test_a_prose_heading_is_not_a_numpy_section(tmp_path: Path, heading: str) -> None:
    """The false positive the issue named, taken verbatim from the two files it named.

    `_dto.py` and `metadata_annotation.py` head prose with an RST rule. Matching
    a bare rule calls those NumPy sections and fails a clean tree, which is the
    one outcome worse than not checking at all.
    """
    body = f'"""Summary.\n\n{heading}\n{"-" * len(heading)}\nBecause.\n"""\n'
    assert check_docstrings.numpy_sections(_tree(tmp_path, body)) == []


def test_a_google_section_is_not_a_numpy_section(tmp_path: Path) -> None:
    """`Returns:` with a colon and no rule is the Google spelling."""
    body = '"""Summary.\n\n    Returns:\n        int: A thing.\n    """\n'
    assert check_docstrings.numpy_sections(_tree(tmp_path, body)) == []


def test_a_rule_on_the_last_line_does_not_run_off_the_end(tmp_path: Path) -> None:
    """The arm looks one line ahead; a section name as the final line must not raise."""
    assert check_docstrings.numpy_sections(_tree(tmp_path, "# Returns\nReturns")) == []


# ── arm 4: issue references ───────────────────────────────────────────────

_REF = "#" + "12"  # built, so this file's own text carries no reference


@pytest.mark.parametrize(
    ("body", "line"),
    [
        pytest.param(f'"""Module {_REF}."""\n', 1, id="module_docstring"),
        pytest.param('def f() -> None:\n    """Function GH-5."""\n', 2, id="function_docstring"),
        pytest.param('class C:\n    """Class."""\n\n    x = 1\n    """Attribute !3."""\n', 5, id="attribute_docstring"),
        pytest.param("#: Doc comment %4.\nx = 1\n", 1, id="doc_comment"),
    ],
)
def test_an_issue_reference_in_a_docstring_is_found(tmp_path: Path, body: str, line: int) -> None:
    """Each tracker form, in each place a reader takes as documentation, at its line."""
    found = check_docstrings.issue_references(_tree(tmp_path, body))
    assert [(f[0], f[1]) for f in found] == [("src/pkg/probe.py", line)]


@pytest.mark.parametrize(
    "body",
    [
        pytest.param(f"x = 1  # Regression: {_REF}.\n", id="plain_comment"),
        pytest.param(f'x = "value {_REF}"\n', id="string_value"),
        pytest.param('"""Colour #fff, a fragment a/b#1, and &#123;."""\n', id="lookalikes"),
        pytest.param(f"def broken(:\n    # {_REF}\n", id="file_that_does_not_parse"),
    ],
)
def test_a_reference_outside_a_docstring_is_not_found(tmp_path: Path, body: str) -> None:
    """A plain comment is where a reference belongs, and a string value is data."""
    assert check_docstrings.issue_references(_tree(tmp_path, body)) == []


@pytest.mark.parametrize("target", ["tests", "tools", "bench", "fuzz", "cli/src"])
def test_the_reference_arm_reads_every_tree_the_project_writes(tmp_path: Path, target: str) -> None:
    """The rule covers tests, tools and benchmarks, beyond the published surface the other arms read."""
    probe = tmp_path / target / "probe.py"
    probe.parent.mkdir(parents=True)
    probe.write_text(f'"""Probe {_REF}."""\n', encoding="utf-8")
    assert [f[0] for f in check_docstrings.issue_references(tmp_path)] == [f"{target}/probe.py"]
    assert target in check_docstrings.REFERENCE_TARGETS


# ── the arms are wired in ─────────────────────────────────────────────────


def test_every_arm_is_registered() -> None:
    """`ARMS` is what `main` iterates, so an arm not in it does not run.

    The failure mode this catches is silent: adding a check function and
    forgetting the tuple leaves a green gate that never calls it.
    """
    registered = {arm for _, arm in check_docstrings.ARMS}
    assert registered == {
        check_docstrings.rst_markup,
        check_docstrings.numpy_sections,
        check_docstrings.style_mismatches,
        check_docstrings.issue_references,
    }


def test_the_pydoclint_arm_reads_the_stream_pydoclint_writes_to() -> None:
    """pydoclint 0.9 writes findings to **stderr** and leaves stdout empty.

    Asserted against the source rather than by running pydoclint, because the
    bug this guards is a parser reading the wrong stream — which produces no
    findings, which is indistinguishable from a clean tree in any end-to-end
    check. If a later pydoclint moves to stdout, this fails and says where to
    look.
    """
    source = _TOOL.read_text(encoding="utf-8")
    assert "proc.stderr" in source, "the arm must consult stderr, where pydoclint writes"
