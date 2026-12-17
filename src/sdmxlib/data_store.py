"""DataStore — the write side of the data plane behind a federated catalog.

A `DataStore` materialises observation rows into a table that a
`DataflowBinding` then names. `DuckDBDataStore` and `LocalRegistry`
implement it; an implementation may wrap any storage (DuckLake, raw Parquet,
Iceberg) behind the same `write_observations`.

The protocol covers writing only. Reading is `obs()`, which compiles a path
expression to SQL; a compiler is more than a protocol can require of an
arbitrary backend, so `Registry.obs` reads through the DuckDB store. A second
backend declares what it can push down as a capability
(`query/_pushdown.py`).

The store holds data only: it knows nothing about codelists, labels or DSDs.
Joining labels onto code columns is the `Registry`'s job, since only it has
the structure.
"""

from typing import Literal, Protocol, runtime_checkable

import duckdb
import polars as pl
import pyarrow as pa

type WriteSource = pl.DataFrame | pl.LazyFrame | pa.Table | pa.RecordBatchReader | duckdb.DuckDBPyRelation
"""What `write_observations` accepts as a source of rows.

Public and defined once, because it appears in the signature of a `Protocol`
method: anyone implementing `DataStore` outside this package has to name this
type. `duckdb`, `polars` and `pyarrow` are runtime dependencies, so the alias
is defined at runtime.
"""


@runtime_checkable
class DataStore(Protocol):
    """Write-side contract for the data plane.

    `DuckDBDataStore` and `LocalRegistry` satisfy it. An implementation may
    take further keyword arguments with defaults, as `DuckDBDataStore` takes
    ``lake_alias``. Reading goes through `obs()`; the module docstring says
    why it is not stated here.
    """

    def write_observations(
        self,
        *,
        schema: str,
        table: str,
        source: WriteSource,
        partition_by: tuple[str, ...] = (),
        sorted_by: tuple[str, ...] = (),
        mode: Literal["overwrite", "append", "merge"] = "overwrite",
        keys: tuple[str, ...] = (),
    ) -> None:
        """Materialise observation rows into a backend-managed table.

        Args:
            schema: Target schema, created if absent.
            table: Target table name.
            source: Rows to write. Polars frames and Arrow tables are the
                shapes every implementation accepts.
            partition_by: Columns to partition the table by, in order. An
                append or a merge keeps the table's partitioning and refuses
                this argument.
            sorted_by: Sort expressions over the table's columns, outermost
                first, kept as the table's layout. An implementation with no
                sort to set refuses a non-empty value.
            mode: ``"overwrite"`` replaces the whole table; ``"append"``
                inserts into an existing table, matching no keys; ``"merge"``
                replaces and inserts rows of an existing table by ``keys``.
            keys: For a merge, the columns that identify a row, each a column
                of both ``source`` and the table. Refused with another mode.
        """
        ...
