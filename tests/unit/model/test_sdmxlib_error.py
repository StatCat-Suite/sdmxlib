"""`SdmxlibError` is the base of every exception sdmxlib defines.

The walk imports every module under `sdmxlib` and collects each exception
class defined there. A class missing the root fails by name.
"""

import importlib
import pkgutil

import pytest

import sdmxlib
import sdmxlib as sl
from sdmxlib.api.submit import SubmissionNotHeldError
from sdmxlib.model.istring import MissingTagError

pytestmark = pytest.mark.unit


def _defined_exceptions() -> set[type[BaseException]]:
    """Every exception class, warnings aside, whose home module is under `sdmxlib`."""
    found: set[type[BaseException]] = set()
    for info in pkgutil.walk_packages(sdmxlib.__path__, "sdmxlib."):
        module = importlib.import_module(info.name)
        members: dict[str, object] = vars(module)
        for value in members.values():
            if (
                isinstance(value, type)
                and issubclass(value, BaseException)
                and not issubclass(value, Warning)
                and value.__module__ == module.__name__
            ):
                found.add(value)
    return found


def _rootless(classes: set[type[BaseException]]) -> list[str]:
    """The qualified names of the classes in *classes* that do not subclass `SdmxlibError`."""
    return sorted(f"{c.__module__}.{c.__qualname__}" for c in classes if not issubclass(c, sl.SdmxlibError))


def test_every_exception_sdmxlib_defines_subclasses_the_root() -> None:
    assert _rootless(_defined_exceptions()) == []


def test_the_walk_finds_exceptions_in_every_layer() -> None:
    """A walk that finds nothing passes the test above, so it must find these."""
    names = {c.__qualname__ for c in _defined_exceptions()}
    expected = {
        "SdmxlibError",
        "ValidationError",
        "MissingTagError",
        "RegistryUnavailable",
        "StoreSchemaError",
        "RawSqlError",
        "InventoryError",
        "OverlayError",
    }
    assert expected <= names, f"the walk missed {sorted(expected - names)}"


def test_a_class_without_the_root_is_reported() -> None:
    class StrayError(ValueError):
        pass

    assert _rootless({StrayError, sl.SdmxParseError}) == [f"{__name__}.{StrayError.__qualname__}"]


@pytest.mark.parametrize(
    ("error", "builtin"),
    [
        (sl.SdmxParseError, ValueError),
        (MissingTagError, KeyError),
        (SubmissionNotHeldError, RuntimeError),
    ],
)
def test_an_exception_keeps_its_builtin_base(error: type[Exception], builtin: type[Exception]) -> None:
    """`except ValueError` written before the root existed still catches what it caught."""
    assert issubclass(error, sl.SdmxlibError)
    assert issubclass(error, builtin)


def test_a_warning_is_not_an_error() -> None:
    """Warnings have their own root, `SdmxWarning`, and `except SdmxlibError` never sees one."""
    assert not issubclass(sl.SdmxWarning, sl.SdmxlibError)
