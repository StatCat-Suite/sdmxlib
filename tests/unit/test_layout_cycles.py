"""The subpackages of `sdmxlib` import each other in one direction, but for one named cycle.

The graph counts every import statement, the deferred and `TYPE_CHECKING`
ones too: a function-level import still ties two subpackages together, and
it is how a cycle hides. A node is a subpackage of `sdmxlib` (`model`,
`storage`) or a top-level module (`polars`, `session`). The package root is
left out, because `sdmxlib/__init__.py` imports every subpackage to build
`sl.*`, and a module that writes `import sdmxlib as sl` would otherwise close
a cycle through it.

`storage` and `query` are the one cycle: `storage/lazy.py` builds `Query`
objects for `LazyCodelist` and `LazyHierarchy`, and `query` reads the edge
graph and the artefact kinds from `storage`. Breaking it moves the public
`storage/lazy.py`, which `docs/design/public-api-pass.md` takes up.
"""

import ast
from collections.abc import Iterator, Mapping
from pathlib import Path

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

PACKAGE = ROOT / "src" / "sdmxlib"

#: The one cycle the layout keeps, and why is in the module docstring.
KNOWN_CYCLES = [frozenset({"query", "storage"})]


def _module_name(path: Path) -> list[str]:
    parts = list(path.relative_to(PACKAGE.parent).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return parts


def _node(parts: list[str]) -> str | None:
    """The subpackage or top-level module a dotted `sdmxlib` name belongs to; None for the root."""
    if parts[0] != "sdmxlib" or len(parts) < 2:
        return None
    return parts[1]


def _imported(path: Path, tree: ast.Module) -> Iterator[list[str]]:
    """Every `sdmxlib` module `tree` imports, as dotted parts, relative imports resolved."""
    here = _module_name(path)
    package = here if path.name == "__init__.py" else here[:-1]
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield alias.name.split(".")
        elif isinstance(node, ast.ImportFrom):
            base = package[: len(package) - node.level + 1] if node.level else []
            module = [*base, *(node.module.split(".") if node.module else [])]
            for alias in node.names:
                yield [*module, alias.name]


def import_graph() -> dict[str, set[str]]:
    """Each node's outgoing edges to other nodes."""
    graph: dict[str, set[str]] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        source = _node(_module_name(path))
        if source is None:
            continue
        edges = graph.setdefault(source, set())
        for parts in _imported(path, ast.parse(path.read_text())):
            target = _node(parts)
            if target is not None and target != source:
                edges.add(target)
    return graph


def _reachable(graph: Mapping[str, set[str]], start: str) -> set[str]:
    """Every node a path from `start` reaches, `start` included only through a cycle."""
    seen: set[str] = set()
    frontier = list(graph.get(start, set()))
    while frontier:
        node = frontier.pop()
        if node not in seen:
            seen.add(node)
            frontier.extend(graph.get(node, set()))
    return seen


def cycles(graph: Mapping[str, set[str]]) -> list[frozenset[str]]:
    """The groups of two or more nodes that each reach every other, sorted."""
    reach = {node: _reachable(graph, node) for node in graph}
    found: set[frozenset[str]] = set()
    for node, reached in reach.items():
        group = frozenset({node} | {other for other in reached if node in reach.get(other, set())})
        if len(group) > 1:
            found.add(group)
    return sorted(found, key=sorted)


def test_the_only_cycle_is_storage_and_query() -> None:
    assert cycles(import_graph()) == KNOWN_CYCLES


def test_the_graph_holds_the_layers() -> None:
    graph = import_graph()
    assert "storage" in graph["query"]
    assert "query" in graph["storage"]
    assert "model" in graph["local"]
    assert "local" in graph["builders"]


def test_an_edge_from_model_to_storage_is_a_cycle() -> None:
    graph = import_graph()
    graph["model"].add("storage")
    assert any("model" in cycle for cycle in cycles(graph))


def test_a_deferred_import_is_an_edge() -> None:
    source = "def f():\n    from sdmxlib.storage import schema\n"
    module = PACKAGE / "model" / "probe.py"
    imported = list(_imported(module, ast.parse(source)))
    assert imported == [["sdmxlib", "storage", "schema"]]


def test_a_relative_import_resolves_against_its_package() -> None:
    module = PACKAGE / "builders" / "__init__.py"
    imported = list(_imported(module, ast.parse("from .contentconstraint import x\n")))
    assert imported == [["sdmxlib", "builders", "contentconstraint", "x"]]
