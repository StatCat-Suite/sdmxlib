"""What a sealed store leaves out, and puts back when a builder extends it (GH-165).

A sealed edition is never written, so its keys enforce nothing; their
indexes cost it space on every tier-1 pull, and some buy reads. Measured on
the census edition (1,022 MB rebuilt), by the edition tier's read benchmarks
with each structure dropped, interleaved with the baseline:

| structure | size | read cost |
| --- | --- | --- |
| ``hierarchy_node``'s primary key and ``UNIQUE (hierarchy_urn, path)`` | 261 MB | none |
| ``artefact_ref``'s primary key | 184 MB | none |
| ``artefact_ref``'s two indexes | 76 MB | none |
| ``annotation``'s four indexes | 70 MB | a small hierarchy's eager read 2x |
| ``code``'s primary key | 69 MB | a small hierarchy's eager read 2x |

So `compact_for_publication` drops the first three and keeps the rest, and
writes the store into a fresh file, which also leaves out its free blocks.
`restore` puts them back on a store `LocalRegistry.build` copied to extend,
so a store being written always has its keys.

The tables are rebuilt from the schema's own definition: a fresh store is
read for each column's type, default and ``NOT NULL``, so a trimmed table
keeps every column constraint and only its keys go.
"""

import functools
from pathlib import Path

import duckdb

from sdmxlib._duckdb import first, quote_identifier
from sdmxlib.storage._files import fsync_directory, fsync_file
from sdmxlib.storage.schema import create_schema

#: Tables whose keys a sealed store leaves out.
TRIMMED_TABLES = ("artefact_ref", "hierarchy_node")
#: Explicit indexes a sealed store leaves out.
TRIMMED_INDEXES = ("idx_ref_role", "idx_ref_target")


@functools.cache
def _definitions() -> tuple[dict[str, str], dict[str, str], dict[str, tuple[str, ...]], dict[str, str]]:
    """From a fresh store: each trimmed table's full and keyless DDL, each table's kept indexes, the trimmed ones."""
    conn = duckdb.connect()
    create_schema(conn).close()
    full: dict[str, str] = {}
    keyless: dict[str, str] = {}
    for table in TRIMMED_TABLES:
        (sql,) = first(
            conn.execute("SELECT sql FROM duckdb_tables() WHERE schema_name = 'sdmx' AND table_name = ?", [table])
        ) or ("",)
        full[table] = str(sql)
        columns: list[tuple[str, str, str | None, bool]] = conn.execute(
            """
            SELECT column_name, data_type, column_default, is_nullable
            FROM duckdb_columns() WHERE schema_name = 'sdmx' AND table_name = ? ORDER BY column_index
            """,
            [table],
        ).fetchall()
        parts = [
            " ".join(
                [quote_identifier(name), kind]
                + ([f"DEFAULT {default}"] if default is not None else [])
                + ([] if nullable else ["NOT NULL"])
            )
            for name, kind, default, nullable in columns
        ]
        keyless[table] = f"CREATE TABLE sdmx.{quote_identifier(table)} ({', '.join(parts)})"
    kept: dict[str, tuple[str, ...]] = {}
    trimmed: dict[str, str] = {}
    for table, name, sql in conn.execute(
        "SELECT table_name, index_name, sql FROM duckdb_indexes() WHERE schema_name = 'sdmx' ORDER BY ALL"
    ).fetchall():
        if name in TRIMMED_INDEXES:
            trimmed[str(name)] = str(sql)
        else:
            kept[str(table)] = (*kept.get(str(table), ()), str(sql))
    conn.close()
    return full, keyless, kept, trimmed


def _rebuild(conn: duckdb.DuckDBPyConnection, table: str, ddl: str) -> None:
    """Recreate `table` in the current catalog as `ddl` defines it, with its rows and kept indexes."""
    # The new table is built under another name and renamed once the old one
    # is dropped: a table with an index on it cannot be renamed.
    building = f"{table}__building"
    named = next((f"sdmx.{n}" for n in (quote_identifier(table), table) if f"sdmx.{n}" in ddl), None)
    if named is None:
        msg = f"the DDL for {table} does not name sdmx.{table}: {ddl[:80]}"
        raise ValueError(msg)
    conn.execute(ddl.replace(named, f"sdmx.{quote_identifier(building)}", 1))
    conn.execute(f"INSERT INTO sdmx.{quote_identifier(building)} SELECT * FROM sdmx.{quote_identifier(table)}")
    conn.execute(f"DROP TABLE sdmx.{quote_identifier(table)}")
    conn.execute(f"ALTER TABLE sdmx.{quote_identifier(building)} RENAME TO {quote_identifier(table)}")
    for index in _definitions()[2].get(table, ()):
        conn.execute(index)


def compact_for_publication(meta: Path) -> None:
    """Rewrite the store at `meta` without the trimmed keys and indexes, into a fresh file.

    Every other table, index, view, sequence and row is copied as it is,
    and the new file keeps the store's DuckDB storage version.
    """
    mid = meta.with_name(meta.name + ".trim")
    new = meta.with_name(meta.name + ".new")
    for leftover in (mid, new):
        leftover.unlink(missing_ok=True)
    conn = duckdb.connect()
    try:
        conn.execute("ATTACH $path AS src (READ_ONLY)", {"path": str(meta)})
        # Written at the storage version the store was written at, which a
        # producer may have chosen so that older readers open the edition.
        row: tuple[object, ...] = first(
            conn.execute("SELECT tags['storage_version'] FROM duckdb_databases() WHERE database_name = 'src'")
        ) or (None,)
        (tag,) = row
        storage = {"version": str(tag).rstrip("+")} if tag else {}
        option = " (STORAGE_VERSION $version)" if storage else ""
        conn.execute(f"ATTACH $path AS mid{option}", {"path": str(mid), **storage})
        conn.execute("COPY FROM DATABASE src TO mid")
        conn.execute("USE mid.sdmx")
        keyless = _definitions()[1]
        for table in TRIMMED_TABLES:
            _rebuild(conn, table, keyless[table])
        conn.execute("CHECKPOINT mid")
        conn.execute(f"ATTACH $path AS dst{option}", {"path": str(new), **storage})
        conn.execute("COPY FROM DATABASE mid TO dst")
        conn.execute("CHECKPOINT dst")
    finally:
        conn.close()
    mid.unlink()
    fsync_file(new)
    new.replace(meta)
    fsync_directory(meta.parent)


def restore(conn: duckdb.DuckDBPyConnection) -> None:
    """Put the trimmed keys and indexes back on the store `conn` reads, where they are missing.

    A store published before the trim still has them, and is left as it is.
    """
    full = _definitions()[0]
    for table in TRIMMED_TABLES:
        (keyed,) = first(
            conn.execute(
                """
            SELECT count(*) > 0 FROM duckdb_constraints()
            WHERE database_name = current_database() AND schema_name = 'sdmx'
              AND table_name = ? AND constraint_type = 'PRIMARY KEY'
            """,
                [table],
            )
        ) or (False,)
        if not keyed:
            _rebuild(conn, table, full[table])
    for name in TRIMMED_INDEXES:
        (present,) = first(
            conn.execute(
                "SELECT count(*) > 0 FROM duckdb_indexes() WHERE database_name = current_database() AND index_name = ?",
                [name],
            )
        ) or (False,)
        if not present:
            conn.execute(_definitions()[3][name])
