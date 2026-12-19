"""`upgrade_schema`: a store at 2.52, 2.53 or 2.54 upgraded to the current schema in place.

The stores under `tests/fixtures/stores/` were written by sdmxlib 0.95.0
(2.52), by commit 54acc82c (2.53) and by sdmxlib 0.99.0 (2.54) from the
SDMX-ML 3.0 fixtures, with
`tools/make_store_fixture.py`. A fresh store is read from the same files by
this build, so "answers the same" compares the upgraded store with the store
this build writes for the same input.
"""

import hashlib
import lzma
from pathlib import Path

import duckdb
import pytest

import sdmxlib as sl
from sdmxlib.edition import Producer, seal
from sdmxlib.model.message import StructureMessage
from sdmxlib.storage import schema, upgrade_schema
from sdmxlib.storage._trim import compact_for_publication
from sdmxlib.storage.schema import (
    SCHEMA_VERSION,
    UPGRADABLE_FROM,
    ReadOnlySchemaError,
    StoreSchemaError,
    get_schema_version,
)
from tests.support import maximal
from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

_FIXTURES = ROOT / "tests" / "fixtures" / "stores"
_SOURCES = ROOT / "tests" / "fixtures" / "sdmx_ml30"
_PRODUCER = Producer(name="test-upgrade", version="1.0")

_VERSIONS = sorted(UPGRADABLE_FROM)


def _fixture(version: str, path: Path) -> Path:
    """The store written at `version`, decompressed to `path`."""
    path.write_bytes(lzma.decompress((_FIXTURES / f"schema-{version}.duckdb.xz").read_bytes()))
    return path


def _fresh(path: Path) -> Path:
    """A store this build writes from the fixtures' sources."""
    with sl.LocalRegistry(path) as reg:
        for source in sorted(_SOURCES.glob("*.xml")):
            sl.parse(source.read_bytes(), registry=reg, strict=False)
    return path


#: The tables an upgrade from each version adds: 2.53's `MetadataConstraint`
#: ones and 2.54's `ReportingTaxonomy` ones. 2.55 adds a column, and no table.
_TAXONOMY_TABLES = frozenset(
    {
        "reporting_category",
        "reporting_category_dataflow",
        "reporting_category_dsd",
        "reporting_category_metadataflow",
        "reporting_category_msd",
        "reporting_taxonomy",
        "reporting_taxonomy_map",
    }
)
_ADDED_TABLES: dict[str, frozenset[str]] = {
    "2.52": _TAXONOMY_TABLES
    | {
        "metadata_constraint",
        "metadata_constraint_metadata_set",
        "metadata_constraint_metadataflow",
        "metadata_constraint_msd",
        "metadata_constraint_provision",
        "metadata_constraint_queryable_source",
        "metadata_target_region",
    },
    "2.53": _TAXONOMY_TABLES,
    "2.54": frozenset(),
}

#: The column 2.55 adds to the tables holding a component's representation.
_LOCAL_FLAG = "representation_is_local"
_FLAGGED = ("dsd_component", "metadata_attribute")


def _rows(path: Path, *, without_flag: bool = False) -> dict[str, list[str]]:
    """Every row of every ``sdmx`` table, rendered and sorted, read with plain DuckDB; less `_LOCAL_FLAG` if asked."""
    with duckdb.connect(str(path), read_only=True) as conn:
        rows: list[tuple[str]] = conn.execute(
            "SELECT table_name FROM duckdb_tables() WHERE schema_name = 'sdmx' ORDER BY table_name"
        ).fetchall()
        tables = [name for (name,) in rows]
        flagged: tuple[str, ...] = _FLAGGED if without_flag else ()
        return {
            name: sorted(
                repr(row)
                for row in conn.execute(
                    f'SELECT * EXCLUDE ({_LOCAL_FLAG}) FROM sdmx."{name}"'
                    if name in flagged
                    else f'SELECT * FROM sdmx."{name}"'
                ).fetchall()
            )
            for name in tables
        }


def _catalog(path: Path) -> dict[str, list[tuple[object, ...]]]:
    """The ``sdmx`` schema as DuckDB's catalog describes it: tables, columns, constraints, indexes and views."""
    queries = {
        "tables": "SELECT table_name, sql FROM duckdb_tables() WHERE schema_name = 'sdmx'",
        "columns": (
            "SELECT table_name, column_name, column_index, data_type, column_default, is_nullable "
            "FROM duckdb_columns() WHERE schema_name = 'sdmx'"
        ),
        "constraints": (
            "SELECT table_name, constraint_type, constraint_text, constraint_column_names "
            "FROM duckdb_constraints() WHERE schema_name = 'sdmx'"
        ),
        "indexes": "SELECT table_name, index_name, sql FROM duckdb_indexes() WHERE schema_name = 'sdmx'",
        "views": "SELECT view_name, sql FROM duckdb_views() WHERE schema_name = 'sdmx' AND NOT internal",
    }
    with duckdb.connect(str(path), read_only=True) as conn:
        return {kind: sorted(conn.execute(sql).fetchall(), key=repr) for kind, sql in queries.items()}


def _upgraded(version: str, tmp_path: Path) -> Path:
    path = _fixture(version, tmp_path / f"{version}.duckdb")
    with duckdb.connect(str(path)) as conn:
        assert upgrade_schema(conn) == version
    return path


def _stamped(path: Path, version: str) -> Path:
    with duckdb.connect(str(path)) as conn:
        conn.execute("UPDATE sdmx._meta SET value = ? WHERE key = 'schema_version'", [version])
    return path


def _eager(artefact: object) -> object:
    """`artefact`, with a lazy codelist or hierarchy materialised, since a facade compares by identity."""
    materialize = getattr(artefact, "materialize", None)
    return materialize() if callable(materialize) else artefact


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.mark.parametrize("version", _VERSIONS)
def test_the_fixture_is_at_its_version_and_holds_artefacts(version: str, tmp_path: Path):
    """Each fixture is a store at the version it is named for, so the tests below upgrade from it."""
    path = _fixture(version, tmp_path / "store.duckdb")
    with duckdb.connect(str(path), read_only=True) as conn:
        assert get_schema_version(conn) == version
    assert len(_rows(path)["artefact"]) == 54


@pytest.mark.parametrize("version", _VERSIONS)
def test_an_upgrade_keeps_every_row_and_stamps_the_version(version: str, tmp_path: Path):
    before = _rows(_fixture(version, tmp_path / "before.duckdb"))
    upgraded = _upgraded(version, tmp_path)
    after = _rows(upgraded, without_flag=True)
    meta = "_meta"
    assert {name: rows for name, rows in after.items() if name in before and name != meta} == {
        name: rows for name, rows in before.items() if name != meta
    }
    assert {name for name, rows in after.items() if name not in before and rows} == set()
    assert after[meta] == sorted(
        [*(row for row in before[meta] if "schema_version" not in row), repr(("schema_version", SCHEMA_VERSION))]
    )
    assert set(after) - set(before) == _ADDED_TABLES[version]
    # Before 2.55 a store held each component's representation as its own.
    with duckdb.connect(str(upgraded), read_only=True) as conn:
        flags = {
            table: conn.execute(f"SELECT DISTINCT {_LOCAL_FLAG} FROM sdmx.{table}").fetchall() for table in _FLAGGED
        }
    assert flags == {"dsd_component": [(True,)], "metadata_attribute": [(True,)]}


@pytest.mark.parametrize("version", _VERSIONS)
def test_an_upgraded_store_has_the_schema_of_a_fresh_one(version: str, tmp_path: Path):
    fresh = tmp_path / "fresh.duckdb"
    with sl.LocalRegistry(fresh):
        pass
    assert _catalog(_upgraded(version, tmp_path)) == _catalog(fresh)


def test_the_schema_comparison_sees_a_missing_table(tmp_path: Path):
    """The comparison above can fail: the fixture before its upgrade differs from a fresh store."""
    fresh = tmp_path / "fresh.duckdb"
    with sl.LocalRegistry(fresh):
        pass
    assert _catalog(_fixture("2.52", tmp_path / "old.duckdb")) != _catalog(fresh)


@pytest.mark.parametrize("version", _VERSIONS)
def test_an_upgraded_store_answers_as_a_fresh_one(version: str, tmp_path: Path):
    fresh = _fresh(tmp_path / "fresh.duckdb")
    with sl.LocalRegistry(_upgraded(version, tmp_path)) as old, sl.LocalRegistry(fresh) as new:
        urns = old.artefacts().urns()
        assert sorted(urns) == sorted(new.artefacts().urns())
        assert len(urns) == 54
        for urn in urns:
            parsed = sl.SdmxUrn.parse(urn)
            assert _eager(old.get(parsed)) == _eager(new.get(parsed)), urn
        q = sl.q
        assert old.query(q.codelist.codes).ids() == new.query(q.codelist.codes).ids()
        assert old.query(q.dataflow).ids() == new.query(q.dataflow).ids()


@pytest.mark.parametrize("version", _VERSIONS)
def test_an_upgraded_store_takes_a_metadata_constraint_and_a_reporting_taxonomy(version: str, tmp_path: Path):
    message = maximal.message()
    assert isinstance(message, StructureMessage)
    constraint = message.metadata_constraints[0]
    taxonomy = message.reporting_taxonomies[0]
    q = sl.q
    with sl.LocalRegistry(_upgraded(version, tmp_path)) as reg:
        reg.add_all([constraint, taxonomy])
        assert reg.get(constraint.urn) == constraint
        assert reg.get(taxonomy.urn) == taxonomy
        assert reg.query(q.metadata_constraint).ids() == [constraint.id]
        assert reg.query(q.reporting_category).filter(q.reporting_category.taxonomy.id == taxonomy.id).ids()
        assert len(reg.artefacts().urns()) == 56


def test_a_current_store_is_left_alone(tmp_path: Path):
    path = tmp_path / "store.duckdb"
    with sl.LocalRegistry(path):
        pass
    digest = _digest(path)
    with duckdb.connect(str(path)) as conn:
        assert upgrade_schema(conn) == SCHEMA_VERSION
    assert _digest(path) == digest


@pytest.mark.parametrize("stamped", ["2.51", "9.99"], ids=["older", "newer"])
def test_another_version_is_refused_and_kept(stamped: str, tmp_path: Path):
    path = _stamped(_fixture("2.52", tmp_path / "store.duckdb"), stamped)
    before = _rows(path)
    with duckdb.connect(str(path)) as conn, pytest.raises(StoreSchemaError, match=rf"schema {stamped}.*2\.52, 2\.53"):
        upgrade_schema(conn)
    assert _rows(path) == before


def test_a_store_without_the_schema_is_refused(tmp_path: Path):
    with (
        duckdb.connect(str(tmp_path / "empty.duckdb")) as conn,
        pytest.raises(StoreSchemaError, match="no sdmx schema"),
    ):
        upgrade_schema(conn)


def test_a_read_only_connection_is_refused(tmp_path: Path):
    path = _fixture("2.52", tmp_path / "store.duckdb")
    digest = _digest(path)
    with duckdb.connect(str(path), read_only=True) as conn, pytest.raises(ReadOnlySchemaError, match="read-write"):
        upgrade_schema(conn)
    assert _digest(path) == digest


def test_a_failing_statement_rolls_the_upgrade_back(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """The last statement fails after every table is created; none of them is left."""
    path = _fixture("2.52", tmp_path / "store.duckdb")
    catalog, rows = _catalog(path), _rows(path)
    monkeypatch.setattr(schema, "_DDL", schema._DDL + "\nSELECT * FROM no_such_table;\n")
    with duckdb.connect(str(path)) as conn, pytest.raises(duckdb.CatalogException, match="no_such_table"):
        upgrade_schema(conn)
    assert (_catalog(path), _rows(path)) == (catalog, rows)


def test_a_store_shaped_otherwise_is_refused_and_rolled_back(tmp_path: Path):
    """A 2.52 store with a column 2.52 never had: the DDL leaves it, and the shape check refuses."""
    path = _fixture("2.52", tmp_path / "store.duckdb")
    with duckdb.connect(str(path)) as conn:
        conn.execute("ALTER TABLE sdmx.code ADD COLUMN stray TEXT")
    catalog, rows = _catalog(path), _rows(path)
    with duckdb.connect(str(path)) as conn, pytest.raises(StoreSchemaError, match=r"rolled back.*code stray"):
        upgrade_schema(conn)
    assert (_catalog(path), _rows(path)) == (catalog, rows)


def _sealed_at_2_52(product: Path) -> str:
    """A sealed edition whose store is the 2.52 fixture, trimmed as a seal trims it; its edition id."""
    with sl.LocalRegistry.build(product) as reg:
        edition = reg.edition_dir
    seal(edition, product_id="p", producer=_PRODUCER)
    store = edition / "metadata.duckdb"
    _fixture("2.52", store)
    compact_for_publication(store)
    return edition.name


def test_build_refuses_a_2_52_edition_without_upgrade(tmp_path: Path):
    previous = _sealed_at_2_52(tmp_path / "product")
    with pytest.raises(StoreSchemaError, match=r"schema 2\.52"):
        sl.LocalRegistry.build(tmp_path / "product", previous=previous)


def test_build_with_upgrade_extends_a_2_52_edition_and_seals_at_the_current_schema(tmp_path: Path):
    product = tmp_path / "product"
    previous = _sealed_at_2_52(product)
    sealed = product / previous / "metadata.duckdb"
    digest = _digest(sealed)
    with sl.LocalRegistry.build(product, previous=previous, upgrade=True) as reg:
        assert get_schema_version(reg.connection) == SCHEMA_VERSION
        assert len(reg.artefacts().urns()) == 54
        reg.add(maximal.message().reporting_taxonomies[0])
        edition = reg.edition_dir
    assert _digest(sealed) == digest
    seal(edition, product_id="p", producer=_PRODUCER)
    with sl.LocalRegistry.edition(edition) as reg:
        assert len(reg.artefacts().urns()) == 55


def test_the_fixtures_are_kept_beside_the_script_that_writes_them():
    """`tools/make_store_fixture.py` names each fixture it writes."""
    script = (ROOT / "tools" / "make_store_fixture.py").read_text(encoding="utf-8")
    for version in _VERSIONS:
        assert f"tests/fixtures/stores/schema-{version}.duckdb.xz" in script
        assert (_FIXTURES / f"schema-{version}.duckdb.xz").is_file()
