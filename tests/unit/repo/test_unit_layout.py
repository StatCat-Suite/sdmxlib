"""`tests/unit` mirrors `src/sdmxlib`: every test file sits in a subdirectory.

One subdirectory per subpackage (`model/`, `formats/sdmx_ml/`, `query/`, ...),
`toplevel/` for the modules directly under `src/sdmxlib`, and `repo/` for the
tests of the repository's own tooling. A test file added directly under
`tests/unit` fails here with its name.
"""

from pathlib import Path

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit


def _stray(directory: Path) -> list[str]:
    return sorted(path.name for path in directory.glob("test_*.py"))


def test_no_test_file_sits_directly_in_tests_unit() -> None:
    assert _stray(ROOT / "tests" / "unit") == []


def test_a_stray_test_file_is_found(tmp_path: Path) -> None:
    """Sabotage: the check names a test file placed at the top."""
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "test_nested.py").write_text("")
    (tmp_path / "test_stray.py").write_text("")
    (tmp_path / "conftest.py").write_text("")
    assert _stray(tmp_path) == ["test_stray.py"]


def test_each_subdirectory_is_a_package() -> None:
    """The test modules import each other as `tests.unit.<dir>.<module>`, which needs an `__init__.py` at each level."""
    unit = ROOT / "tests" / "unit"
    missing = [
        str(directory.relative_to(unit))
        for directory in unit.rglob("*")
        if directory.is_dir() and directory.name != "__pycache__" and not (directory / "__init__.py").is_file()
    ]
    assert missing == []
