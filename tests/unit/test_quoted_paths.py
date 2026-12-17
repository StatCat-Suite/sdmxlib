"""A path holding a single quote reaches DuckDB intact.

Each statement that names a file binds the path as a parameter. A path put
into the SQL text by hand broke at the first `'`: `o'brien` closed the string
literal early and the statement failed to parse.
"""

import tempfile
from pathlib import Path

import pytest

import sdmxlib as sl
from sdmxlib.edition import check_edition
from sdmxlib.local.engine import EditionEngine
from tests.support.bundles import FLOW, make_bundle, publish

pytestmark = pytest.mark.unit


def test_an_edition_under_a_quoted_directory_publishes(tmp_path: Path) -> None:
    """Publishing compacts the store through `ATTACH`, once per copy it writes."""
    root = publish(make_bundle(tmp_path / "o'brien" / "b", 10))
    report = check_edition(root, at="publish")
    assert report.ok, "\n".join(map(str, report.findings))


def test_an_engine_opens_an_edition_under_a_quoted_directory(tmp_path: Path) -> None:
    """The engine attaches the edition's store and its lake by path."""
    root = publish(make_bundle(tmp_path / "o'brien" / "b", 10))
    engine = EditionEngine()
    try:
        with sl.LocalRegistry.edition(root, engine=engine) as reg:
            assert reg.obs(FLOW.urn).count() == 10
    finally:
        engine.close()


def test_a_read_only_edition_spills_under_a_quoted_temp_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = publish(make_bundle(tmp_path / "b", 10))
    temp = tmp_path / "o'brien"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    with sl.LocalRegistry.edition(root) as reg:
        (spill,) = reg.connection.execute("SELECT current_setting('temp_directory')").fetchone() or ("",)
    assert Path(str(spill)).parent == temp
