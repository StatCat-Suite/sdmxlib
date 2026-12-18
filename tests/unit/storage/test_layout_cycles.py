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

Between modules, an import at module level is an edge, and an import inside
a function or class is not, since it runs after every module has loaded. The
module cycles left are the four that run through a `TYPE_CHECKING` block,
each named in `CLAUDE.md` with its reason.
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


#: The module-level cycles, each through one `TYPE_CHECKING` block.
KNOWN_MODULE_CYCLES = [
    frozenset({"sdmxlib.local._scan", "sdmxlib.local.data_store", "sdmxlib.local.registry"}),
    frozenset(
        {
            "sdmxlib.model._items",
            "sdmxlib.model._refshape",
            "sdmxlib.model.base",
            "sdmxlib.model.collections",
            "sdmxlib.model.organisation",
            "sdmxlib.model.ref",
        }
    ),
    frozenset({"sdmxlib.model.datastructure", "sdmxlib.model.metadatastructure"}),
    frozenset(
        {
            "sdmxlib.query._closure",
            "sdmxlib.query._pushdown",
            "sdmxlib.query.accessors",
            "sdmxlib.query.query",
            "sdmxlib.storage.lazy",
        }
    ),
]


def _modules() -> dict[str, Path]:
    return {".".join(_module_name(path)): path for path in PACKAGE.rglob("*.py")}


def _module_of(parts: list[str], modules: Mapping[str, Path]) -> str | None:
    """The longest dotted prefix of `parts` that names a module of `sdmxlib`."""
    for end in range(len(parts), 1, -1):
        name = ".".join(parts[:end])
        if name in modules:
            return name
    return None


def module_graph() -> dict[str, set[str]]:
    """Each module's module-level imports of other `sdmxlib` modules, the package root left out."""
    modules = _modules()
    graph: dict[str, set[str]] = {}
    for name, path in modules.items():
        edges = graph.setdefault(name, set())
        for statement in ast.parse(path.read_text()).body:
            if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            for parts in _imported(path, ast.Module(body=[statement], type_ignores=[])):
                target = _module_of(parts, modules)
                if target not in {None, name, "sdmxlib"}:
                    edges.add(str(target))
    return graph


def test_the_module_cycles_are_the_type_checking_ones() -> None:
    assert cycles(module_graph()) == sorted(KNOWN_MODULE_CYCLES, key=sorted)


def test_a_module_level_import_back_is_a_module_cycle() -> None:
    graph = module_graph()
    assert "sdmxlib.query._select" in graph["sdmxlib.query.query"]
    graph["sdmxlib.query._select"].add("sdmxlib.query.query")
    assert frozenset({"sdmxlib.query._select", "sdmxlib.query.query"}) <= next(
        cycle for cycle in cycles(graph) if "sdmxlib.query._select" in cycle
    )
