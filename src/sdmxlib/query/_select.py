"""What a `Query` turns into once it projects: `Select`, `Grouped`, `Page`, and the frames they return.

`Query.select` and `Query.group_by` build a `Select` or a `Grouped`;
`Query.page` builds a `Page`. The frame helpers here (`typed`, `labelled`,
`as_artefacts`) and the partitioned streaming (`partition_prefix`,
`stream_by_partition`) serve both `Query` and `Select`.

`query.py` imports this module. A `Select` or `Grouped` holds the query it
projects as a `Projectable`, the protocol of the `Query` members this module
reads, so this module does not import `query.py`.
"""

import itertools
from collections.abc import Callable, Iterator, Mapping, Sequence
from typing import Never, Protocol, Self, cast, override

import attrs
import duckdb
import polars as pl
import pyarrow as pa

from sdmxlib import polars as frames
from sdmxlib._read_errors import csv_errors, type_mismatch
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.representation import Facet
from sdmxlib.query._common import (
    Descending,
)
from sdmxlib.query._compile import (
    CompiledQuery,
    compile_projection,
    projection_paths,
)
from sdmxlib.query._expr import (
    Agg,
    AggPred,
    AnyAgg,
    AnyCol,
    AnyCols,
    Col,
    Cols,
    Cursor,
    OrderKey,
    Pred,
    RowKind,
    Temporal,
    Win,
    WinPred,
)
from sdmxlib.query._plan import Plan
from sdmxlib.session import frame_of, own_handle


class Partitionable(Protocol):
    """What `stream_by_partition` reads from the query it streams."""

    def _partition_values(self, partitions: tuple[str, ...]) -> list[tuple[object, ...]]:
        """The distinct values of the partition columns, in key order."""
        ...

    def _narrowed_to(self, partitions: tuple[str, ...], values: tuple[object, ...]) -> Self:
        """The query, restricted to one partition."""
        ...

    def _cursor(
        self,
        projection: frozenset[tuple[str, str]] | None = None,
        projected_paths: frozenset[tuple[str, ...]] = frozenset(),
    ) -> duckdb.DuckDBPyConnection:
        """The connection to run on, after any fetch the backend owes."""
        ...


class Projectable[R: RowKind](Partitionable, Protocol):
    """The `Query` members a `Select`, a `Grouped` and the partitioned stream read.

    `Query` satisfies it. Naming the members here keeps this module from
    importing `query.py`, which imports this module.
    """

    @property
    def root(self) -> Cols[R]:
        """The query's root columns."""
        ...

    @property
    def predicates(self) -> tuple[Pred[R], ...]:
        """The row predicates, in the order they were added."""
        ...

    @property
    def qualifiers(self) -> tuple[WinPred[R], ...]:
        """The window predicates, in the order they were added."""
        ...

    @property
    def order_keys(self) -> tuple[OrderKey, ...]:
        """The order the caller asked for."""
        ...

    @property
    def unordered(self) -> bool:
        """Whether the caller dropped the default order."""
        ...

    @property
    def source(self) -> object:
        """The store the query reads."""
        ...

    @property
    def source_label(self) -> str:
        """How to name that store in a message."""
        ...

    @property
    def _order(self) -> tuple[OrderKey, ...]:
        """The order the query runs in, with its tiebreak."""
        ...

    @property
    def _fetch_scope(self) -> str | None:
        """The scope a fetch-on-demand backend reads, or None."""
        ...

    @property
    def _prepare(
        self,
    ) -> Callable[[Plan[R], frozenset[tuple[str, str]] | None, frozenset[tuple[str, ...]]], None] | None:
        """The fetch the backend owes before a read, or None."""
        ...

    def limit(self, n: int) -> Self:
        """The query, keeping its first `n` rows."""
        ...

    def offset(self, n: int) -> Self:
        """The query, skipping its first `n` rows."""
        ...

    def _window_sql(self) -> str:
        """The SQL that applies the query's limit and offset."""
        ...

    def _is_ordered(self) -> bool:
        """Whether a read gives the rows in a defined order."""
        ...

    def _projection_columns(self, items: tuple[tuple[str, AnyCol | AnyAgg], ...]) -> frozenset[tuple[str, str]] | None:
        """The columns a projection reads, for the backend's fetch."""
        ...

    def _converting(self, reader: pa.RecordBatchReader) -> pa.RecordBatchReader:
        """`reader`, converting a scanned file's read errors as it is drained."""
        ...


def partition_prefix(root: AnyCols, order: Sequence[OrderKey]) -> tuple[str, ...]:
    """The partition columns a request for `order` can be served by, or `()`.

    A stream can be served partition by partition — bounded *and* ordered —
    only when the requested order begins with the partition columns, in their
    order and ascending. Then visiting partitions in key order and sorting
    inside each yields the same rows as one global sort, because partitions are
    disjoint on those columns.

    Ask for anything else and this cannot help: `ORDER BY TIME_PERIOD` over a
    table partitioned on `REF_AREA` interleaves partitions, and no per-partition
    plan reproduces that without merging them.
    """
    partitions = root.__partitions__
    if not partitions or len(order) < len(partitions):
        return ()
    for column, key in zip(partitions, order[: len(partitions)], strict=True):
        if not key.ascending or key.column.path or key.column.column != column:
            return ()
    return partitions


def stream_by_partition[Q: Partitionable](
    query: Q,
    partitions: tuple[str, ...],
    chunk_rows: int,
    compile_one: Callable[[Q], CompiledQuery],
) -> pa.RecordBatchReader | None:
    """One sorted read per partition, visited in key order.

    The rows are identical to a global sort's, because partitions are disjoint
    on the columns the order starts with. What differs is the memory: each sort
    covers one partition, so peak tracks the largest partition rather than the
    table — 39.7 MB against 126 MB over 4M rows on a partitioned DuckLake
    table, and lower still as partitions get smaller.

    Returns `None` when there is nothing to plan — no partition values, so the
    caller falls back to the ordinary path rather than streaming an empty
    reader with no schema to give it.
    """
    # The memory measurement is in #331.
    values = query._partition_values(partitions)
    if not values:
        return None

    def readers() -> Iterator[pa.RecordBatchReader]:
        for value in values:
            compiled = compile_one(query._narrowed_to(partitions, value))
            # A cursor each: the reader holds it until drained, and `from_batches`
            # does not pull the next partition until this one is finished — which
            # is exactly what keeps peak at one partition rather than their sum.
            cursor = own_handle(query._cursor())
            yield cursor.sql(compiled.sql, params=list(compiled.params)).to_arrow_reader(chunk_rows)

    stream = readers()
    first = next(stream)
    return _chain(itertools.chain([first], stream), first.schema)


def _chain(readers: Iterator[pa.RecordBatchReader], schema: pa.Schema) -> pa.RecordBatchReader:
    """Present several readers as one, without materialising any of them.

    `from_batches` pulls lazily, so the second partition's query does not run
    until the first is drained — which is what keeps peak memory at one
    partition rather than the sum.
    """
    return pa.RecordBatchReader.from_batches(schema, itertools.chain.from_iterable(readers))


def typed(frame: pl.DataFrame, root: AnyCols, columns: Mapping[str, str] | None = None) -> pl.DataFrame:
    """`frame` with each component's column typed from the DSD.

    The compiler is structure-agnostic, so DuckDB alone would hand back
    ``VARCHAR`` codes and whatever a producer wrote for values. The result is
    typed from the structure instead: a codelist's codes as `pl.Enum`, a
    `Facet`'s type as its polars type (`sdmxlib.polars.schema`). A root with
    no DSD, every structural one, is unchanged, as is any column that is not a component: an aggregate, an
    alias of one, an extra column.

    **Only what the DSD declares** — a codelist (or a measure dimension's
    concepts), a `Facet`, the time dimension's format. A component with no
    representation is typed by nothing, and keeps the type it is stored
    with: `schema`'s fallback for it is `pl.String`, which is right for a
    CSV, where everything is text, and wrong for a table, where it would
    turn a stored `DOUBLE` into text.

    `columns` maps a component id to the name it was projected under, as
    `labelled` takes it; without it, names are component ids.

    Raises:
        ValueError: If a value cannot take its component's type — a code its
            codelist does not list, text where the DSD declares a number or
            a date. Fail fast; the message names the way to the raw rows and
            to the report of every bad value.
    """
    dsd: object = getattr(root, "dsd", None)
    if not isinstance(dsd, DataStructure):
        return frame
    named = dict(columns) if columns is not None else {}
    declared = _declared_components(dsd)
    casts = {
        name: dtype
        for component, dtype in frames.schema(dsd).items()
        if component in declared
        if (name := named.get(component, component) if columns is not None else component) in frame.columns
        and frame.schema[name] != dtype
    }
    if not casts:
        return frame
    try:
        return frame.with_columns(_converted(name, frame.schema[name], dtype) for name, dtype in casts.items())
    except pl.exceptions.PolarsError as exc:
        raise type_mismatch(dsd.id, exc, raw_rows=True) from exc


#: `xs:boolean`'s lexical forms.
_BOOLEANS = {"true": True, "false": False, "1": True, "0": False}


def _converted(name: str, stored: pl.DataType, dtype: pl.DataType) -> pl.Expr:
    """Column `name`, stored as `stored`, as `dtype` — parsed when it is text.

    A cast is not a parse: polars 2.0 casts no text to a date, a datetime or a
    time (1.x did dates only), and no version casts text to a boolean. A value
    stored as ``VARCHAR`` — every observation column is — is parsed instead. A
    datetime with an offset lands in UTC, and every datetime is naive UTC, the
    store's convention (`sdmxlib._time`).
    """
    column = pl.col(name)
    if stored != pl.String():
        return column.cast(dtype)
    match dtype:
        case pl.Date():
            return column.str.to_date()
        case pl.Datetime():
            return column.str.to_datetime(time_unit=dtype.time_unit, time_zone="UTC").dt.replace_time_zone(None)
        case pl.Time():
            return column.str.to_time()
        case pl.Boolean():
            return column.replace_strict(_BOOLEANS, return_dtype=pl.Boolean)
        case _:
            return column.cast(dtype)


def _declared_components(dsd: DataStructure) -> frozenset[str]:
    """The components whose type the DSD states — see `typed`."""
    found = {
        c.id
        for c in (*dsd.dimensions, *dsd.attributes, *dsd.measures)
        if c.resolved_enumeration is not None or isinstance(c.representation, Facet)
    }
    if dsd.measure_dimension is not None and dsd.measure_dimension.concepts is not None:
        found.add(dsd.measure_dimension.id)
    if dsd.time_dimension is not None:
        found.add(dsd.time_dimension.id)
    return frozenset(found)


def labelled(
    frame: pl.DataFrame,
    root: AnyCols,
    labels: str | Sequence[str],
    suffix: str,
    columns: Mapping[str, str] | None = None,
) -> pl.DataFrame:
    """Attach label columns, or say why it cannot.

    An argument on the terminal rather than a `.labelled()` clause, because
    every other clause compiles to SQL and this one does not: it runs over the
    materialised frame. Saying so in the signature keeps the refinement chain
    meaning one thing.

    Raises:
        TypeError: If the root has no DSD — a query built straight from a
            store without `dsd=`, since a store cannot resolve one.
        ValueError: If nothing was labelled. Raised by `label`, and for the
            reason it was made to raise: a projection of columns that are none
            of them enumerated produces no label column, and silently returning
            the frame is how `with_labels=True` came to be a no-op.
    """
    # `isinstance`, not `getattr(root, "dsd", None)`. A *structural* root can
    # have a `dsd` too — `_Dataflow.dsd` is a declared edge — so the duck-test
    # passed for `q.dataflow` and handed an accessor object to `label`, which
    # died on `'_Dsd' object has no attribute 'measure_dimension'` a layer
    # down. The intended refusal never fired. This is the `hasattr` narrowing
    # hazard CLAUDE.md names, in the wild.
    dsd: object = getattr(root, "dsd", None)
    if dsd is None:
        msg = (
            "labels need this dataflow's structure, and this query has none. "
            "Build it through a registry — `reg.obs(flow)`, which resolves the DSD — "
            "or pass the structure to the store: `store.obs(binding, dsd=dsd)`."
        )
        raise TypeError(msg)
    if not isinstance(dsd, DataStructure):
        # A *structural* root can carry a `dsd` too — `_Dataflow.dsd` is a
        # declared edge — so the `getattr` above is satisfied by an accessor
        # and the intended refusal never fired. It died inside the label
        # builder instead, on `'_Dsd' object has no attribute
        # 'measure_dimension'`. The `hasattr`-cannot-narrow hazard, in the wild.
        msg = (
            f"labels turn observation codes into names, and this is a structural query over "
            f"{type(root).__name__.lstrip('_').lower()}. Use `reg.obs(flow_urn).frame(labels='en')` "
            f"for observations, or project the label you want here: "
            f"`select(name=q.codelist.name['en'])`."
        )
        raise TypeError(msg)
    return frames.label(frame.lazy(), dsd, lang=labels, suffix=suffix, columns=columns).collect()


def _as_utc(frame: pl.DataFrame, items: Sequence[tuple[str, AnyCol | AnyAgg]]) -> pl.DataFrame:
    """Label every projected `Temporal` column UTC.

    The store is UTC-naive by convention and `readers` re-attach the
    zone on the way out, so `reg.get(urn).valid_from` is tz-aware. Without
    this a projected frame gave the same field naive, and the two neither
    compare nor subtract.

    `replace_time_zone`, not `convert_time_zone`: the wall time is already
    UTC and must not move. That is the third row of `sdmxlib/_time.py`'s
    round-trip table — *same wall time, now labelled*.
    """
    # The UTC-naive convention is decided in #321.
    temporal = [name for name, item in items if isinstance(item, Temporal)]
    if not temporal:
        return frame

    return frame.with_columns(
        pl.col(name).dt.replace_time_zone("UTC") for name in temporal if frame[name].dtype == pl.Datetime
    )


def as_artefacts[T](built: Sequence[object]) -> list[T]:
    """The single place a resolver's `object` becomes the root's artefact type.

    `Resolver` is registered per root at runtime (`_RESOLVERS`, keyed by
    table), so no static type relates the callable to the accessor that
    selected it — the same shape `storage.readers.get_artefact` has, and the
    reason that one is allowed to return `Any`.

    The correspondence is real, and it is guarded rather than asserted here:
    `tests/unit/query/test_query_collect_types.py` runs every root and checks the
    element type against the accessor's declared `A`. Narrowing per element
    instead would need a runtime type to compare against, which is precisely
    what this function does not have — so the check lives where the map is
    known, and this stays one unchecked step rather than 21 scattered ones.
    """
    return cast("list[T]", list(built))


@attrs.frozen
class Grouped[R: RowKind, A = object]:
    """A query with its group keys fixed, waiting for aggregates.

    Deliberately not runnable on its own: grouping without aggregating is
    `select(...).unique()`, which already exists and says so. Every way out of
    here produces a `Select`.
    """

    _query: Projectable[R] = attrs.field(alias="query")
    keys: tuple[Col[R], ...]

    def agg(self, **named: Agg[R] | Col[R]) -> Select[R, A]:
        """Aggregate each group, yielding the keys followed by the aggregates.

        Keyword-only, because an aggregate has no name of its own to fall back
        on the way a column does — `count()` over two different columns would
        collide, and positionally-named output columns are how a projection
        silently reorders under a caller.

        An `Agg` here is a plain SQL aggregate over the group's rows, where the
        same expression in `select()` is a correlated subquery over a fan-out.
        The expression says what to compute and the clause says over what.

        Raises:
            TypeError: If no aggregates are given.
        """
        if not named:
            msg = "agg() needs at least one aggregate. For a plain row count per group, use .len()."
            raise TypeError(msg)
        for name, item in named.items():
            if isinstance(item, Win):
                msg = (
                    f"agg({name}=…) got a window, which is computed per row, not per group. "
                    "Select it from the ungrouped query, or aggregate here and rank afterwards."
                )
                raise TypeError(msg)
        # `projected_name`, not `column` — an observation key comes back as its
        # component id, exactly as `select()` and an unprojected frame do.
        # The physical name made grouping the one terminal still leaking
        # the binding's layout.
        items: list[tuple[str, AnyCol | AnyAgg]] = [(key.projected_name, key) for key in self.keys]
        items.extend(named.items())
        return Select(query=self._query, items=tuple(items), group_keys=self.keys, aggregated=True)

    def len(self) -> Select[R, A]:
        """Count rows per group, in a column named `len` — as polars names it.

        A method rather than a bare `count()` aggregate because it counts
        *rows*, not values of any column, so there is nothing to name it after.
        """
        # `projected_name`, not `column` — an observation key comes back as its
        # component id, exactly as `select()` and an unprojected frame do.
        # The physical name made grouping the one terminal still leaking
        # the binding's layout.
        items: list[tuple[str, AnyCol | AnyAgg]] = [(key.projected_name, key) for key in self.keys]
        items.append(("len", Agg[R]("count", ())))
        return Select(query=self._query, items=tuple(items), group_keys=self.keys, aggregated=True)

    @override
    def __repr__(self) -> str:
        by = ", ".join(key.column for key in self.keys)
        return f"<Grouped lazy by [{by}]>"


@attrs.frozen
class Page[R: RowKind, A = object]:
    """One page of results, and where the next one starts.

    Not a query — it has already run. So it extracts rather than refines, which
    is why it carries the dunders `Query` refuses: there is nothing left to
    push down.
    """

    urns: tuple[str, ...]
    #: `None` when the page was short, meaning nothing follows it.
    cursor: Cursor[R] | None
    _resolve: Resolver | None = attrs.field(eq=False, repr=False, alias="resolve")

    def collect(self) -> list[A]:
        """Resolve this page's rows to domain objects.

        Each URN is handed over as a one-tuple, which is exactly right for
        every root `page()` accepts: it needs a `urn` column, and on all of
        those the key *is* that column. Pinned by a test, since the day a root
        has a URN and a wider key this becomes silently wrong.

        Raises:
            TypeError: If nothing can build objects from this root's rows.
        """
        if self._resolve is None:
            msg = "this page's rows have no domain object to become. Use .urns()."
            raise TypeError(msg)
        return as_artefacts(self._resolve([(urn,) for urn in self.urns]))

    def __len__(self) -> int:
        return len(self.urns)

    def __bool__(self) -> bool:
        return bool(self.urns)


class Resolver(Protocol):
    """Turns a root's key rows into domain objects.

    Registered per root by the registry, because building domain objects is
    `storage.readers`' job rather than the compiler's.

    `annotations` exists because the annotation read is a *separate query* for
    some roots and inseparable for others. Roots that cannot skip it
    raise on `annotations=False` rather than accepting and ignoring it — a flag
    silently ignored leaves the caller measuring no improvement with no way to
    learn why.
    """

    # What the annotation read costs is measured in #381.
    def __call__(self, keys: Sequence[tuple[object, ...]], *, annotations: bool = True) -> Sequence[object]:
        """Build one object per key row, in the order the keys were given."""
        ...


@attrs.frozen
class Select[R: RowKind, A = object]:
    """A projected query. `collect` is the only executing call.

    Deliberately **not** filterable. `select` is not a row refinement — it
    changes what a row *is* — so a predicate added afterwards would be about
    the projection rather than about the relation, and the refinement laws say
    nothing about that. Filter first, then project. `query-composition.md`
    records this as one of the two rows that test whether the principle is
    real: both errors predate it and both fall out of it.
    """

    _query: Projectable[R] = attrs.field(alias="query")
    items: tuple[tuple[str, AnyCol | AnyAgg], ...]
    distinct: bool = False
    #: Non-empty when this frame came from `group_by`, in which case its
    #: aggregates are plain `GROUP BY` aggregates rather than correlated
    #: subqueries.
    group_keys: tuple[Col[R], ...] = ()
    #: True when every item is a plain aggregate over the query's rows — a
    #: `group_by().agg()` (with keys) or a root `Query.agg()` (without).
    #: Separate from `group_keys` because zero keys is a real case: one row
    #: summarising the whole filtered query.
    aggregated: bool = False
    #: `HAVING` terms — predicates over the *groups*, not over the rows.
    having_terms: tuple[AggPred, ...] = ()

    #: Sort keys as `(1-based projected position, ascending)`.
    #:
    #: Positions rather than expressions because a projection can only be
    #: sorted by what it projected: the row it produces has no other columns,
    #: and an aggregate has no name until `agg` gives it one. Resolving at
    #: `order_by` time also means the refusal names the mistake — "not one of
    #: the projected columns" — rather than surfacing as a binder error.
    order: tuple[tuple[int, bool], ...] = ()

    def order_by(self, *keys: Col[R] | Agg[R] | Descending[Col[R]] | Descending[Agg[R]] | str) -> Self:
        """Sort the projection, replacing any order already set.

        Keys must be projected. The top-N shape is what this is for:

            reg.query(q.dataflow).group_by(q.dataflow.agency).agg(
                n=q.dataflow.id.count(),
            ).order_by(...).limit(3)

        Raises:
            TypeError: If a key is not one of the projected items.
        """
        resolved: list[tuple[int, bool]] = []
        for key in keys:
            item: object = key.key if isinstance(key, Descending) else key
            resolved.append((self._position_of(item), not isinstance(key, Descending)))
        return attrs.evolve(self, order=tuple(resolved))

    @staticmethod
    def _same_expression(item: object, projected: object) -> bool:
        """Whether two projected expressions denote the same thing.

        Same class *and* same canonical form. Without the class check a
        `Str` and an `Agg` that happened to canonicalise alike would match;
        with it, the two families are compared only against their own kind.
        """
        if type(item) is not type(projected):
            return False
        if isinstance(item, AnyCol) and isinstance(projected, AnyCol):
            return projected.__canonical__() == item.__canonical__()
        if isinstance(item, AnyAgg) and isinstance(projected, AnyAgg):
            return projected.__canonical__() == item.__canonical__()
        return False

    def _position_of(self, item: object) -> int:
        """1-based position of `item` in the projection.

        Three ways to name a projected item, in the order a caller reaches for
        them:

        * **identity** — they held the object they passed to `agg`;
        * **its output name** — `order_by("n")`, which is what SQL and polars
          both accept and the only spelling available when the projection was
          built somewhere else;
        * **structurally** — an equal column or aggregate, so writing the same
          expression twice works. It has to be structural because every
          accessor read builds a fresh object, and until `Agg.__canonical__`
          existed this covered columns only, which meant
          `select(n=count()).order_by(count())` failed while the identical
          program with the aggregate in a variable succeeded.
        """
        if isinstance(item, str):
            for position, (name, _) in enumerate(self.items, start=1):
                if name == item:
                    return position
        for position, (_, projected) in enumerate(self.items, start=1):
            if projected is item:
                return position
            if self._same_expression(item, projected):
                return position
        names = ", ".join(name for name, _ in self.items)
        if item is None:
            # `order_by(None)` is a *row*-order decision and a projection has
            # no row order of its own — it inherits the query's. Named here
            # rather than left to the generic message, which would say
            # "NoneType is not among (…)" and read as a typo.
            msg = (
                f"order_by(None) declines the row order, which belongs to the "
                f"query rather than to a projection of it. Call it before "
                f"select(): q.order_by(None).select({names})."
            )
            raise TypeError(msg)
        shown = f"{item!r}" if isinstance(item, str) else type(item).__name__
        msg = (
            f"order_by() on a projection takes one of its own columns, and "
            f"{shown} is not among them ({names}). A projected "
            f"row has no other columns to sort by; sort before select() to "
            f"order by one the projection drops."
        )
        raise TypeError(msg)

    def limit(self, n: int) -> Self:
        """Narrow to at most `n` rows — `Query.limit` over the projection."""
        return attrs.evolve(self, query=self._query.limit(n))

    def offset(self, n: int) -> Self:
        """Skip `n` rows — `Query.offset` over the projection."""
        return attrs.evolve(self, query=self._query.offset(n))

    def unique(self) -> Self:
        """Collapse duplicate rows — `SELECT DISTINCT`.

        **Full-row only, and takes no arguments.** A subset form fails twice
        over: `filter(keep).unique(agency)` and `unique(agency).filter(keep)`
        return different rows, so it would not commute with `filter`, and it
        leaves *which* row of each group survives unspecified. Excluding it
        keeps `unique` in the commuting set rather than adding a carve-out to
        the third composition law. A caller wanting one row per group has
        `group_by(...).agg(...)`, which says which one.

        It lives on the projection rather than on `Query` because the rows of a
        keyed relation are already distinct — `unique()` before `select()`
        would always be a no-op.
        """
        return attrs.evolve(self, distinct=True)

    def having(self, *predicates: AggPred) -> Self:
        """Keep only the groups satisfying `predicates` — SQL's `HAVING`.

        The clause `filter` cannot be. `filter` asks about a *row* and
        `group_by` has replaced rows with groups, so a row predicate is no
        longer meaningful — which is what `filter` refuses and should keep
        refusing. A predicate about the group is a different question and had
        no spelling at all:

            reg.query(q.dataflow).group_by(q.dataflow.agency).agg(
                n=q.dataflow.id.count(),
            ).having(q.dataflow.id.count() > 10).collect()

        Note the aggregate is written out again rather than referred to by its
        output name. That is deliberate: `n` is a label on the result, while
        `HAVING` runs *before* the result exists, and SQL dialects disagree
        about whether the alias is visible there. Writing the aggregate says
        what is computed without depending on that.

        **Only meaningful after `group_by`.** An ungrouped projection has one
        row per root row, and an aggregate over it is a correlated subquery the
        root's own `filter` already accepts — `filter(q.codelist.codes.count()
        > 3)` — so there is nothing `having` would add and a second spelling
        would only be a way to get it wrong.

        Terms accumulate and are ANDed, as `filter` does on `Query`, so
        `.having(a).having(b)` and `.having(a, b)` are the same query.
        """
        if not self.group_keys:
            msg = (
                "having() needs a group_by(): it asks about groups, and an unprojected "
                "row has none. An aggregate over the root's own fan-out is a row "
                "predicate — put it in filter() before select(), e.g. "
                "filter(q.codelist.codes.count() > 3)."
            )
            raise TypeError(msg)
        for predicate in predicates:
            if not isinstance(predicate, AggPred):
                got = type(predicate).__name__
                bad = (
                    f"having() takes a comparison against an aggregate, got {got}. "
                    f"Write the aggregate and compare it — `q.dataflow.id.count() > 10` — "
                    f"not a plain column predicate, which belongs in filter() before select()."
                )
                raise TypeError(bad)
        return attrs.evolve(self, having_terms=(*self.having_terms, *predicates))

    def filter(self, *_: object) -> Never:
        """Always raises. Filter before projecting.

        `having()` is the grouped counterpart — see there for why the two are
        different questions rather than two spellings of one.
        """
        msg = (
            "cannot filter() a projected query: select() changes what a row "
            "is, so a predicate afterwards would be about the projection "
            "rather than the relation. Filter first, then select()."
        )
        raise TypeError(msg)

    @property
    def columns(self) -> tuple[str, ...]:
        """The projected names, in order — the `SqlRelation` contract.

        Known without asking the database: a projection names its own columns.
        """
        return tuple(name for name, _ in self.items)

    @property
    def source(self) -> object:
        """The database this frame reads — `sdmxlib.sql.HasSource`.

        On `Select` rather than only on `Query` because a frame is what
        `is_in` is handed: `select()` is what turns a query into a
        single-column relation, so this is the object whose source a consumer
        needs (§5.9).
        """
        return self._query.source

    @property
    def source_label(self) -> str:
        """How to name this frame's database in an error. See `Query`."""
        return self._query.source_label

    def to_sql(self, *, ordered: bool = True) -> CompiledQuery:
        """Compile without executing.

        `ordered=False` drops the `ORDER BY`, for `stream` — see there for why
        an unordered stream is the difference between bounded and unbounded
        memory.
        """
        # A grouped *or* distinct frame drops the row-level **default** order:
        # the natural order of a code is `position`, which is neither a group
        # key nor a projected column, so carrying it in is a binder error
        # rather than a preference. An order the caller *asked* for is a
        # different matter — `group_by` refuses it earlier, and `unique()`
        # reports it through `_check_distinct_order`, which names the fix.
        #
        # `unique()` needs this as much as `group_by`: without it,
        # `cl.codes.select(...).unique()` is impossible — the default order
        # makes it refuse, and `order_by()` with no arguments clears the
        # caller's keys and falls back to that same default, so no spelling
        # would work.
        row_order = self._query.order_keys if (self.aggregated or self.distinct) else self._query._order
        if self._query.unordered:
            # Drops the grouped and `unique()` tiebreaks along with the row
            # order, which is the point: those exist so groups come back in a
            # stable order, and this is the caller saying they do not need one.
            row_order = None
        if not ordered:
            row_order = None
        compiled = compile_projection(
            self._query.root,
            self._query.predicates,
            self.items,
            order=row_order,
            distinct=self.distinct,
            qualify=self._query.qualifiers,
            group_keys=self.group_keys,
            aggregated=self.aggregated,
            having=self.having_terms,
            positional_order=self.order,
            fetch_scope=self._query._fetch_scope,
        )
        return compiled._replace(sql=compiled.sql + self._query._window_sql())

    def explain(self) -> str:
        """A human-readable plan. Runs nothing.

        **Says when rows are fetched first, because the SQL alone does not.**
        A query served over HTTP compiles to an ordinary `SELECT` over the
        store it will be materialised into — so without this line the plan
        reads as a local table scan, and the request that fills that table is
        invisible. The distinction is worth a line: it is the difference
        between reading rows that are already here and downloading them.
        """
        compiled = self.to_sql()
        binds = ", ".join(repr(p) for p in compiled.params) or "none"
        # A Select has no prepare of its own; it delegates to the query it projects.
        fetches = self._query._prepare is not None
        fetch = "\n-- fetches before running; the SQL below is over materialised rows" if fetches else ""
        return f"{compiled.sql}\n-- binds: {binds}{fetch}"

    @csv_errors
    def collect(self, *, labels: str | Sequence[str] = (), label_suffix: str = "_label") -> pl.DataFrame:
        """Execute and return a `polars.DataFrame`. The only executing call.

        `labels` attaches a human-readable column per enumerated component and
        language — `REF_AREA_label_en`. **The language is always in the name**,
        including for one, so adding a second later does not rename the first
        and break whatever read it. `label_suffix` renames the middle part:
        `label_suffix="_name"` gives `REF_AREA_name_en`.

        A column projected under an alias is labelled under that alias — the
        name in the frame is the name a caller reads.

        Args:
            labels: One or more BCP-47 tags. Empty attaches nothing.
            label_suffix: Between the column and the language.

        Raises:
            TypeError: If labels are asked of a query with no DSD — one built
                from a store rather than a catalog.
            ValueError: If no projected column is enumerated, so labelling
                would add nothing. See `labelled`.
        """
        compiled = self.to_sql()
        cursor = self._query._cursor(self._query._projection_columns(self.items), projection_paths(self.items))
        # component id -> the name it was projected under, so an aliased column
        # is typed and labelled under the alias.
        aliases = {item.projected_name: name for name, item in self.items if isinstance(item, AnyCol)}
        frame = _as_utc(frame_of(cursor.sql(compiled.sql, params=list(compiled.params))), self.items)
        frame = typed(frame, self._query.root, aliases)
        if not labels:
            return frame
        return labelled(frame, self._query.root, labels, label_suffix, aliases)

    def stream(self, chunk_rows: int = 10_000) -> pa.RecordBatchReader:
        """The same rows as `collect`, in Arrow batches instead of one frame.

        For a result too large to hold. **Measured, not assumed**, on 4M rows
        of three columns:

            collect()                     441 MB peak RSS
            stream(chunk_rows=1_000)        5 MB
            stream(chunk_rows=50_000)       5 MB
            stream(chunk_rows=500_000)     ~8 MB

        and the streamed figure does not move at 8M rows, where `collect()`
        roughly doubles. That is what "bounded" means here, and it is the
        reason to reach for this at all.

        **Measured against rows that are already in the store**, which is the
        local case and is not every case. A query served over HTTP fetches
        first, so the figures above describe the stream and not the fetch:

        | where the rows are | bounded? |
        | --- | --- |
        | an edition, or any file-backed store | yes — the figures above |
        | fetched, into a file-backed `store=` | yes, after a full download |
        | fetched, into a `RestRegistry`'s own in-memory store | **no** — materialised in RAM first |

        The third row is the default when no `store=` is given, and `explain()`
        is what tells the two apart: it says whether a query fetches. Streaming
        a large remote result wants a `store=` on disk.

        **`chunk_rows` is not the knob it looks like.** What decides bounded
        from unbounded is whether the query *sorts*, because a sort has to
        materialise the whole result before the first batch can leave. Every
        query carries a key tiebreak by default — see `_is_ordered` — and while
        a stream still did, this cost 210 MB at 4M rows and 368 MB at 8M
        *whatever* `chunk_rows` said: 1,000 and 50,000 measured identically.
        Chunk size only starts to cost anything once it is large enough to be a
        buffer in its own right.

        So size `chunk_rows` for the **consumer** — a writer's preferred batch,
        an HTTP chunk — not for memory. 10k to 50k is a reasonable default and
        anything under a few hundred thousand costs nothing measurable.

        **Both spellings work, and that is the reader's doing rather than a
        choice made here.** `pa.RecordBatchReader` is an iterator *and* a
        context manager, so:

            for batch in query.stream():          # simple
                ...

            with query.stream() as batches:       # deterministic close
                for batch in batches:
                    ...

        The second is worth preferring for a stream abandoned part-way — a
        `break`, an exception, an HTTP client that hangs up. Without it the
        cursor is released whenever the reader is collected, which is soon but
        not defined.

        Arrow batches rather than polars frames because that is what a writer
        wants — CSV, parquet, an HTTP body — and `pl.from_arrow(batch)` is a
        cheap zero-copy step for a caller who wants the other thing (the
        `pl.DataFrame(batch)` constructor is ~2x slower). Converting
        here would force it on everyone.

        Args:
            chunk_rows: Target rows per batch. The last batch is short.

        Returns:
            A reader over the result. Nothing has run when it is returned;
            the first pull executes.
        """
        partitions = partition_prefix(self._query.root, self._query._order)
        if partitions:
            by_partition = stream_by_partition(
                self._query,
                partitions,
                chunk_rows,
                # A projection has to be re-applied over the narrowed query;
                # a plain one has nothing to re-apply, which is the whole of
                # the difference between the two callers.
                lambda narrowed: attrs.evolve(self, query=narrowed).to_sql(),
            )
            if by_partition is not None:
                return self._query._converting(by_partition)
        compiled = self.to_sql(ordered=self._query._is_ordered())
        # A cursor of its own, not the shared handle: two concurrent streams
        # on one connection would overwrite each other's row buffer (#75), and
        # the reader holds this one until it is exhausted or closed.
        cursor = own_handle(
            self._query._cursor(self._query._projection_columns(self.items), projection_paths(self.items))
        )
        return self._query._converting(
            cursor.sql(compiled.sql, params=list(compiled.params)).to_arrow_reader(chunk_rows)
        )

    @override
    def __repr__(self) -> str:
        names = ", ".join(name for name, _ in self.items)
        unique = " unique" if self.distinct else ""
        return f"<Select lazy{unique} [{names}]>"
