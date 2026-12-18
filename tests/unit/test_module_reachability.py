"""Every module under `src/sdmxlib` is reachable by import from a declared root.

Vulture (`tools/check_dead.py`) reports unused names but never a module nothing
imports. This walks the import statements, function-local and `TYPE_CHECKING`
ones included, from the roots: `sdmxlib` itself, every module `docs/api.md`
documents, and `_EXTRA_ROOTS`. A module the walk never reaches is dead, or a
public entry point the docs do not name.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

_SRC = ROOT / "src"

#: Public modules `docs/api.md` does not document, each with the reason it is public.
_EXTRA_ROOTS = {
    "sdmxlib.builders": (
        "the availability and metadata builders, public by their path (docs/upgrading.md); "
        "a producer or server imports them, and nothing in sdmxlib does"
    ),
    "sdmxlib.formats.sdmx_json_1_0": (
        "the SDMX-JSON 1.0 ContentConstraint writer for the REST availability endpoint, "
        "public by its path; nothing in sdmxlib, sdmxlib-rest or statcatlib imports it"
    ),
}


def _modules(src: Path) -> dict[str, Path]:
    """Dotted module name → file, for every module under `src/sdmxlib`."""
    found: dict[str, Path] = {}
    for path in (src / "sdmxlib").rglob("*.py"):
        parts = list(path.relative_to(src).with_suffix("").parts)
        if parts[-1] == "__init__":
            parts.pop()
        found[".".join(parts)] = path
    return found


def _imported(name: str, path: Path) -> Iterator[str]:
    """Every dotted name an import statement in `path` could load, relative imports resolved."""
    package = name if path.name == "__init__.py" else name.rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                parent = package.split(".")[: len(package.split(".")) - node.level + 1]
                base = ".".join([*parent, *([node.module] if node.module else [])])
            yield base
            yield from (f"{base}.{alias.name}" for alias in node.names)


def _documented(modules: dict[str, Path]) -> set[str]:
    """The modules `docs/api.md` names in a `:::` directive: the longest module prefix of each target."""
    roots: set[str] = set()
    for directive in re.finditer(r"^::: (sdmxlib[\w.]*)", (ROOT / "docs" / "api.md").read_text(), re.MULTILINE):
        parts = directive.group(1).split(".")
        roots.add(next(".".join(parts[:i]) for i in range(len(parts), 0, -1) if ".".join(parts[:i]) in modules))
    return roots


def unreachable(modules: dict[str, Path], roots: set[str]) -> set[str]:
    """The modules no chain of imports from `roots` loads."""
    seen: set[str] = set()
    pending = list(roots)
    while pending:
        name = pending.pop()
        if name in seen or name not in modules:
            continue
        seen.add(name)
        parts = name.split(".")
        # Importing a module imports every package above it.
        pending.extend(".".join(parts[:i]) for i in range(1, len(parts)))
        pending.extend(found for found in _imported(name, modules[name]) if found.startswith("sdmxlib"))
    return set(modules) - seen


def test_every_module_is_reachable_from_a_declared_root() -> None:
    modules = _modules(_SRC)
    roots = {"sdmxlib", *_documented(modules), *_EXTRA_ROOTS}
    assert unreachable(modules, roots) == set()


def test_an_extra_root_is_not_already_documented() -> None:
    """An entry here that `docs/api.md` also names is redundant; drop it."""
    assert not set(_EXTRA_ROOTS) & _documented(_modules(_SRC))


def test_a_module_nothing_imports_is_reported(tmp_path: Path) -> None:
    """Sabotage: an orphan module beside a package that imports one sibling."""
    package = tmp_path / "sdmxlib"
    package.mkdir()
    (package / "__init__.py").write_text("from sdmxlib import used\nfrom . import relative\n")
    (package / "used.py").write_text("")
    (package / "relative.py").write_text("")
    (package / "orphan.py").write_text("")
    assert unreachable(_modules(tmp_path), {"sdmxlib"}) == {"sdmxlib.orphan"}
