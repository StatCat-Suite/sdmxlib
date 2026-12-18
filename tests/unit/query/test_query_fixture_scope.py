"""The read-only query modules open one registry each, shared by their tests.

A `LocalRegistry(":memory:")` costs about 54 ms to open and close, and these
modules only read theirs, so each builds it once with `scope="module"`. This
counts how often pytest sets each module's registry fixture up, from pytest's
own plan (`--setup-plan`, which runs no test), so a fixture narrowed back to
function scope fails here with the number of times it would open.

A module joins by widening its fixture: the scan below finds it. A module whose
tests write to their registry keeps a function-scoped fixture, and each
converted module was run under `-p randomly` with several seeds first.
"""

import ast
from collections import Counter
from collections.abc import Generator
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

_HERE = Path(__file__).parent
_FIXTURES = frozenset({"reg", "registry"})


def _module_scoped(path: Path) -> bool:
    for node in ast.parse(path.read_text()).body:
        if isinstance(node, ast.FunctionDef) and node.name in _FIXTURES:
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and any(
                    k.arg == "scope" and isinstance(k.value, ast.Constant) and k.value.value == "module"
                    for k in decorator.keywords
                ):
                    return True
    return False


_SHARED = sorted(path for path in _HERE.glob("test_query_*.py") if _module_scoped(path))


class _SetupCounter:
    def __init__(self) -> None:
        self.setups: Counter[str] = Counter()
        self.requests: Counter[str] = Counter()

    @pytest.hookimpl(wrapper=True)
    def pytest_fixture_setup(
        self, fixturedef: pytest.FixtureDef[object], request: pytest.FixtureRequest
    ) -> Generator[None, object, object]:
        if fixturedef.argname in _FIXTURES:
            self.setups[request.path.name] += 1
        return (yield)

    def pytest_collection_finish(self, session: pytest.Session) -> None:
        self.requests = Counter(
            item.path.name
            for item in session.items
            if isinstance(item, pytest.Function) and _FIXTURES & set(item.fixturenames)
        )


def test_the_shared_registries_are_found() -> None:
    assert len(_SHARED) == 24, [path.name for path in _SHARED]


def test_each_read_only_query_module_opens_its_registry_once() -> None:
    counter = _SetupCounter()
    args = [*map(str, _SHARED), "--setup-plan", "-q", "-p", "no:cacheprovider", "-p", "no:randomly"]
    assert pytest.main(args, plugins=[counter]) == pytest.ExitCode.OK
    assert counter.setups == Counter({path.name: 1 for path in _SHARED})


def test_the_counter_sees_a_function_scoped_registry() -> None:
    """Discrimination: `test_query_raw.py` closes its registry in a test, so it keeps one per test."""
    path = _HERE / "test_query_raw.py"
    counter = _SetupCounter()
    assert (
        pytest.main([str(path), "--setup-plan", "-q", "-p", "no:cacheprovider"], plugins=[counter])
        == pytest.ExitCode.OK
    )
    assert counter.setups == counter.requests
    assert counter.requests[path.name] > 1, "test_query_raw.py no longer discriminates"
