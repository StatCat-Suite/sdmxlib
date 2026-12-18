"""DuckDB identifiers are quoted in one place, `sdmxlib._duckdb.quote_identifier`.

The check finds a copy of the quoting by the literal every copy needs, the
doubled double quote `'""'`, so a second copy fails here with its location.
"""

import ast
from pathlib import Path

import pytest

from sdmxlib._duckdb import quote_identifier
from tests.support.repo import ROOT

pytestmark = pytest.mark.unit


def _doubled_quote_sites(source: str, name: str) -> list[str]:
    return [
        f"{name}:{node.lineno}"
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and node.value == '""'
    ]


def _sites(root: Path) -> list[str]:
    return [
        site
        for path in sorted(root.rglob("*.py"))
        for site in _doubled_quote_sites(path.read_text(encoding="utf-8"), path.relative_to(root).as_posix())
    ]


def test_one_module_quotes_identifiers() -> None:
    sites = _sites(ROOT / "src" / "sdmxlib")
    assert [site.partition(":")[0] for site in sites] == ["_duckdb.py"], sites


def test_a_second_copy_is_found() -> None:
    """Sabotage: a private copy of the quoting is reported."""
    copy = "def _quoted(name: str) -> str:\n    return '\"' + name.replace('\"', '\"\"') + '\"'\n"
    assert _doubled_quote_sites(copy, "copy.py") == ["copy.py:2"]


@pytest.mark.parametrize(
    ("name", "quoted"),
    [("lake", '"lake"'), ("14100287", '"14100287"'), ('a"b', '"a""b"')],
    ids=["plain", "leading-digit", "inner-quote"],
)
def test_quote_identifier(name: str, quoted: str) -> None:
    assert quote_identifier(name) == quoted
