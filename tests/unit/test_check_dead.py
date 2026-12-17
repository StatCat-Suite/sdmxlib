"""Tests for `tools/check_dead.py`, the unused-code gate.

A check that finds nothing prints the same whether the tree is clean or the
check is broken, so each case feeds it a tree with a known answer.
"""

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import NamedTuple, Protocol, TypeGuard

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit


class _Finding(NamedTuple):
    path: str
    line: int
    name: str
    kind: str


class _Tool(Protocol):
    """The part of `tools/check_dead.py` these tests call, typed."""

    ALLOWED: dict[tuple[str, str], str]

    def findings(self, root: Path) -> list[_Finding]: ...
    def check(
        self, root: Path, allowed: dict[tuple[str, str], str]
    ) -> tuple[list[_Finding], list[tuple[str, str]]]: ...


def _is_tool(module: ModuleType) -> TypeGuard[_Tool]:
    """Whether *module* has every member `_Tool` names."""
    members = {name for name in dir(_Tool) if not name.startswith("_")} | set(_Tool.__annotations__)
    return all(hasattr(module, name) for name in members)


def _load() -> _Tool:
    """Load the tool by path: a test importing from `tools/` aborts the mutation run."""
    spec = importlib.util.spec_from_file_location("check_dead", ROOT / "tools" / "check_dead.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert _is_tool(module)
    return module


check_dead = _load()


def _tree(tmp_path: Path, files: dict[str, str]) -> Path:
    for relative, text in files.items():
        path = tmp_path / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return tmp_path


_USED_AND_UNUSED = "def used():\n    return 1\n\n\ndef unused():\n    return used()\n"


def test_an_unused_function_is_found(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"src/pkg/mod.py": _USED_AND_UNUSED})
    assert [(f.path, f.name) for f in check_dead.findings(root)] == [("src/pkg/mod.py", "unused")]


def test_a_use_in_the_evidence_counts(tmp_path: Path) -> None:
    """A support helper that only a unit test calls is used, and the test itself is never reported."""
    root = _tree(
        tmp_path,
        {
            "tests/support/helpers.py": "def helper():\n    return 1\n",
            "tests/unit/test_it.py": "from tests.support.helpers import helper\n\n\ndef test_x():\n    helper()\n",
        },
    )
    assert check_dead.findings(root) == []


def test_an_allowed_name_passes_and_a_stale_entry_fails(tmp_path: Path) -> None:
    root = _tree(tmp_path, {"src/pkg/mod.py": _USED_AND_UNUSED})
    allowed = {("src/pkg/mod.py", "unused"): "a reason", ("src/pkg/mod.py", "gone"): "a reason"}
    unexplained, stale = check_dead.check(root, allowed)
    assert unexplained == []
    assert stale == [("src/pkg/mod.py", "gone")]


def test_every_allowed_entry_gives_a_reason() -> None:
    assert all(reason.strip() for reason in check_dead.ALLOWED.values())
