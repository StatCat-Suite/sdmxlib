"""`DuckDBDataStore` and `LocalRegistry` both satisfy the `DataStore` protocol.

Two checks, because each sees what the other cannot. pyrefly checks the
assignment in `_as_data_stores` structurally, parameter types included. The
runtime comparison checks every protocol parameter's kind, annotation and
default, and a structural check accepts a different default.
"""

import inspect
from collections.abc import Callable

import pytest

import sdmxlib as sl
from sdmxlib.data_store import DataStore
from sdmxlib.local.data_store import DuckDBDataStore

pytestmark = pytest.mark.unit


def _as_data_stores(registry: sl.LocalRegistry, store: DuckDBDataStore) -> tuple[DataStore, DataStore]:
    """Never called; pyrefly fails this file if either is not a `DataStore`."""
    return registry, store


def _drift(method: Callable[..., None]) -> list[str]:
    """Each parameter of the protocol's `write_observations` that *method* lacks or spells differently."""
    wanted = inspect.signature(DataStore.write_observations, eval_str=True).parameters
    have = inspect.signature(method, eval_str=True).parameters
    found: list[str] = []
    for name, parameter in wanted.items():
        if name not in have:
            found.append(f"{name}: missing")
        elif (have[name].kind, str(have[name])) != (parameter.kind, str(parameter)):
            found.append(f"{have[name].kind.name} {have[name]}")
    return found


@pytest.mark.parametrize(
    "method", [DuckDBDataStore.write_observations, sl.LocalRegistry.write_observations], ids=["store", "registry"]
)
def test_each_implementation_takes_every_protocol_parameter(method: Callable[..., None]) -> None:
    assert _drift(method) == []


def test_the_comparison_reports_a_missing_parameter() -> None:
    class Narrow:
        def write_observations(self, *, schema: str, table: str) -> None: ...

    assert "source: missing" in _drift(Narrow.write_observations)


def test_the_comparison_reports_a_different_default() -> None:
    class Appending:
        def write_observations(self, *, schema: str, table: str, source: object, mode: str = "append") -> None: ...

    assert "KEYWORD_ONLY mode: str = 'append'" in _drift(Appending.write_observations)
