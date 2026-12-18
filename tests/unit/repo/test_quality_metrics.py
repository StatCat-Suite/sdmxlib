"""The quality-metrics counters count what they claim, and the ratchets can fail.

Each counter gets text it must count and text it must not. Each ratchet
direction gets a sabotage case: a tree that rose, a tree that fell, and a tree
that held, checked against a recorded baseline.
"""

import importlib.util
import json
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from types import ModuleType
from typing import Protocol, TypeGuard

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit


class _Ratchet(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def measure(self) -> Callable[[Path], Counter[str]]: ...
    def baseline_path(self, root: Path = ...) -> Path: ...


class _Tool(Protocol):
    """The part of `tools/quality_metrics.py` these tests call, typed."""

    ISSUE_REF: re.Pattern[str]
    RATCHETS: tuple[_Ratchet, ...]

    def comment_issue_refs(self, text: str) -> int: ...
    def suppressions(self, text: str) -> Counter[str]: ...
    def casts(self, text: str) -> int: ...
    def type_ignores(self, text: str) -> int: ...
    def unannotated_getattr(self, text: str) -> int: ...
    def count_test_functions(self, text: str) -> int: ...
    def pyrefly_held(self, report: str, root: Path = ...) -> Counter[str]: ...
    def read_baseline(self, path: Path) -> Counter[str] | None: ...
    def write_baseline(self, ratchet: _Ratchet, counts: Counter[str], path: Path | None = ...) -> None: ...
    def check(self, ratchets: tuple[_Ratchet, ...], root: Path) -> list[str]: ...


def _is_tool(module: ModuleType) -> TypeGuard[_Tool]:
    """Whether *module* has every member `_Tool` names."""
    members = {name for name in dir(_Tool) if not name.startswith("_")} | set(_Tool.__annotations__)
    return all(hasattr(module, name) for name in members)


def _load() -> _Tool:
    """Load the tool by path.

    A test importing from `tools/` aborts the mutation run, which copies only
    `src/` and `tests/` (see test_count_any.py).
    """
    spec = importlib.util.spec_from_file_location("quality_metrics", ROOT / "tools" / "quality_metrics.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert _is_tool(module)
    return module


qm = _load()

_REF = "#" + "12"  # built, so this file's own text carries no reference


@pytest.mark.parametrize("text", [_REF, "!3", "%4", "GH-5", f"see {_REF}.", f"({_REF})"])
def test_issue_ref_matches_each_tracker_form(text: str) -> None:
    assert len(qm.ISSUE_REF.findall(text)) == 1


@pytest.mark.parametrize("text", ["&#123;", "a/b#1", "x#1", "#fff", "#1f77b4", "100%4", "%5d", "x!=1", "GH-x"])
def test_issue_ref_ignores_lookalikes(text: str) -> None:
    assert qm.ISSUE_REF.findall(text) == []


def test_comment_refs_skip_hash_colon_comments() -> None:
    text = f"#: Attribute doc {_REF}.\nx = 1\n# Plain comment {_REF}.\n"
    assert qm.comment_issue_refs(text) == 1


def test_refs_in_string_values_count_as_neither() -> None:
    text = f'x = "value {_REF}"\ny = f(" # not a comment {_REF}")\n'
    assert qm.comment_issue_refs(text) == 0


def test_suppressions_are_keyed_by_tool_and_code() -> None:
    text = (
        "import a  # noqa: PLC0415\n"
        "import b  # noqa: E501, F401\n"
        "c = 1  # noqa\n"
        "d = 1  # pyrefly: ignore[bad-return]\n"
        "e = 1  # type: ignore[attr-defined]\n"
        "# ruff: disable[S608]\n"
    )
    assert qm.suppressions(text) == Counter(
        {
            "noqa:PLC0415": 1,
            "noqa:E501": 1,
            "noqa:F401": 1,
            "noqa": 1,
            "pyrefly:bad-return": 1,
            "type:attr-defined": 1,
            "ruff-disable:S608": 1,
        }
    )


def test_suppressions_ignore_directives_quoted_in_strings() -> None:
    text = 'msg = "write # noqa: E501 to silence it"\n"""Docstring naming # pyrefly: ignore[x]."""\n'
    assert qm.suppressions(text) == Counter()


def test_casts_count_both_spellings_only() -> None:
    text = "from typing import cast\nimport typing\na = cast(int, x)\nb = typing.cast(int, x)\nc = obj.cast(x)\n"
    assert qm.casts(text) == 2


def test_type_ignores_count_bracketed_and_bare() -> None:
    text = "a = 1  # type: ignore\nb = 1  # type: ignore[misc]\nc = 1  # pyrefly: ignore[misc]\n"
    assert qm.type_ignores(text) == 2


def test_unannotated_getattr_counts_plain_three_argument_assignments() -> None:
    text = "a = getattr(o, 'x', None)\nb: int | None = getattr(o, 'x', None)\nc = getattr(o, 'x')\n"
    assert qm.unannotated_getattr(text) == 1


def test_counters_survive_a_file_that_does_not_parse() -> None:
    text = f"def broken(:\n    # comment {_REF}\n"
    assert qm.casts(text) == 0
    assert qm.comment_issue_refs(text) == 1  # tokenizing needs no parse
    assert qm.count_test_functions(text) == 0


def test_count_test_functions_includes_methods() -> None:
    text = "def test_a() -> None: ...\nclass TestB:\n    def test_c(self) -> None: ...\ndef helper() -> None: ...\n"
    assert qm.count_test_functions(text) == 2


def test_baseline_round_trips(tmp_path: Path) -> None:
    path = tmp_path / "demo.txt"
    qm.write_baseline(qm.RATCHETS[0], Counter({"b": 2, "a": 1, "zero": 0}), path)
    assert qm.read_baseline(path) == Counter({"a": 1, "b": 2})


def _tree(root: Path, source: str) -> _Ratchet:
    """A repository root whose `src/` holds *source*, and the suppression ratchet over it."""
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "m.py").write_text(source, encoding="utf-8")
    (root / "tools" / "baselines").mkdir(parents=True, exist_ok=True)
    ratchet = qm.RATCHETS[0]
    assert ratchet.name == "suppressions"
    return ratchet


def test_check_holds_when_the_tree_matches_its_baseline(tmp_path: Path) -> None:
    ratchet = _tree(tmp_path, "import a  # noqa: PLC0415\n")
    qm.write_baseline(ratchet, ratchet.measure(tmp_path), ratchet.baseline_path(tmp_path))
    assert qm.check((ratchet,), tmp_path) == []


def test_check_fails_on_a_rise(tmp_path: Path) -> None:
    ratchet = _tree(tmp_path, "import a  # noqa: PLC0415\n")
    qm.write_baseline(ratchet, ratchet.measure(tmp_path), ratchet.baseline_path(tmp_path))
    _tree(tmp_path, "import a  # noqa: PLC0415\nimport b  # noqa: PLC0415\n")
    (failure,) = qm.check((ratchet,), tmp_path)
    assert "noqa:PLC0415: 1 -> 2" in failure
    assert "say why" in failure


def test_check_fails_on_a_fall(tmp_path: Path) -> None:
    ratchet = _tree(tmp_path, "import a  # noqa: PLC0415\n")
    qm.write_baseline(ratchet, ratchet.measure(tmp_path), ratchet.baseline_path(tmp_path))
    _tree(tmp_path, "import a\n")
    (failure,) = qm.check((ratchet,), tmp_path)
    assert "noqa:PLC0415: 1 -> 0" in failure
    assert "--write" in failure


def test_check_fails_when_one_key_rises_as_another_falls(tmp_path: Path) -> None:
    """A keyed baseline: a swap keeps the total and still fails."""
    ratchet = _tree(tmp_path, "import a  # noqa: PLC0415\n")
    qm.write_baseline(ratchet, ratchet.measure(tmp_path), ratchet.baseline_path(tmp_path))
    _tree(tmp_path, "import a  # noqa: E501\n")
    (failure,) = qm.check((ratchet,), tmp_path)
    assert "noqa:E501: 0 -> 1" in failure
    assert "noqa:PLC0415: 1 -> 0" in failure


def test_check_fails_without_a_baseline(tmp_path: Path) -> None:
    ratchet = _tree(tmp_path, "x = 1\n")
    (failure,) = qm.check((ratchet,), tmp_path)
    assert "no baseline" in failure


def test_every_ratchet_has_a_baseline_file() -> None:
    names = {path.stem for path in (ROOT / "tools" / "baselines").glob("*.txt")}
    assert names == {ratchet.name for ratchet in qm.RATCHETS}


def _finding(path: str, name: str, *, baselined: bool) -> dict[str, object]:
    return {"path": path, "name": name, "baselined": baselined, "concise_description": "d"}


def test_pyrefly_held_counts_each_baselined_finding_by_rule_and_file(tmp_path: Path) -> None:
    """Two findings with one key count twice, and an unbaselined finding is not held."""
    report = json.dumps(
        {
            "errors": [
                _finding("m.py", "explicit-any-use", baselined=True),
                _finding("m.py", "explicit-any-use", baselined=True),
                _finding(str(tmp_path / "pkg" / "n.py"), "explicit-any-use", baselined=True),
                _finding("m.py", "bad-return", baselined=False),
            ]
        }
    )
    assert qm.pyrefly_held(report, tmp_path) == Counter({"explicit-any-use m.py": 2, "explicit-any-use pkg/n.py": 1})


#: One explicit-`Any` local per line, each at the column pyrefly reports as 9,
#: so pyrefly's own baseline holds them all with the entry it was given for the first.
_ANY_LOCALS = "from typing import Any\n\n\ndef f(x: Any) -> None:\n{body}"


def _pyrefly_project(root: Path, names: list[str]) -> _Ratchet:
    """A pyrefly project at *root* with one explicit-`Any` local per name, and the pyrefly ratchet over it."""
    (root / "pyrefly.toml").write_text(
        'project-includes = ["m.py"]\nbaseline = "baseline.json"\n[errors]\nexplicit-any-use = true\n',
        encoding="utf-8",
    )
    body = "".join(f"    {name} = x\n" for name in names)
    (root / "m.py").write_text(_ANY_LOCALS.format(body=body), encoding="utf-8")
    entry = {
        "column": 9,
        "path": "m.py",
        "name": "explicit-any-use",
        "concise_description": "The type of `a` is an explicit `Any`",
        "severity": "error",
    }
    (root / "baseline.json").write_text(json.dumps({"errors": [entry]}), encoding="utf-8")
    (root / "tools" / "baselines").mkdir(parents=True, exist_ok=True)
    (ratchet,) = (r for r in qm.RATCHETS if r.name == "pyrefly")
    return ratchet


def test_the_pyrefly_ratchet_fails_on_a_finding_pyrefly_s_baseline_hides(tmp_path: Path) -> None:
    """pyrefly's one-entry baseline suppresses `b` beside `a`; the ratchet's count does not."""
    ratchet = _pyrefly_project(tmp_path, ["a"])
    held = ratchet.measure(tmp_path)
    assert held == Counter({"explicit-any-use m.py": 1})
    qm.write_baseline(ratchet, held, ratchet.baseline_path(tmp_path))
    assert qm.check((ratchet,), tmp_path) == []
    _pyrefly_project(tmp_path, ["a", "b"])
    alone = subprocess.run(
        [sys.executable, "-m", "pyrefly", "check"], cwd=tmp_path, capture_output=True, text=True, check=False
    )
    assert alone.returncode == 0, f"pyrefly's baseline now reports the new finding itself:\n{alone.stdout}"
    (failure,) = qm.check((ratchet,), tmp_path)
    assert "explicit-any-use m.py: 1 -> 2" in failure
