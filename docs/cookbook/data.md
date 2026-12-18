# Fetching and Working with Observation Data

Recipes for fetching SDMX observation data, filtering, and converting to
Polars DataFrames. Every recipe goes through one object: the `ObsQuery` that
`reg.obs(flow)` returns — over a provider, a local store, or a file.

---

## Fetching data from a registry

`reg.obs(flow)` takes the dataflow — as a URN, a `Ref`, or a
`Dataflow` you already hold — and returns a lazy query. The registry fetches
the structure when it builds the query, and the data when a terminal such as
`frame()` runs.

```python
import sdmxlib as sl

with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    df = obs.filter(
        obs.col("FREQ") == "M",
        obs.col("CURRENCY") == "USD",
        obs.col("CURRENCY_DENOM") == "EUR",
        obs.col("EXR_TYPE") == "SP00",
        obs.col("EXR_SUFFIX") == "A",
        obs.col("TIME_PERIOD") >= "2020-01",
    ).frame()

    print(isinstance(obs, sl.ObsQuery))  # True
    print(obs.structure.dimensions.ids())  # ['FREQ', 'CURRENCY', 'CURRENCY_DENOM', 'EXR_TYPE', 'EXR_SUFFIX', 'TIME_PERIOD']
    print([m.id for m in obs.structure.measures])  # ['OBS_VALUE']
```

`obs.structure` is the dataflow's `DataStructure`, so everything the structure
pages describe — dimensions, codelists, labels — is one attribute away.

Or pass a `Dataflow` you already fetched:

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    flow = reg.get(sl.Dataflow.urn_for(agency="ECB", id="EXR"), resolve=True)
    obs = reg.obs(flow)
    df = obs.filter(obs.col("FREQ") == "M", obs.col("CURRENCY") == "USD").frame()
```

---

## Filtering with named dimensions

A filter names components by id. Unnamed dimensions are wildcards, and calling
`.filter()` again adds to what is already there — a query is refined, never
mutated.

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    monthly = obs.filter(obs.col("FREQ") == "M", obs.col("CURRENCY").is_in(["USD", "GBP"]))

    # Equivalent chained form
    monthly = obs.filter(obs.col("FREQ") == "M").filter(obs.col("CURRENCY").is_in(["USD", "GBP"]))

    monthly.explain()  # the SQL over the fetched rows, and that it fetches first
    df = monthly.frame()
```

What the provider can answer — a code per key position, a period bound — is
**pushed down** into the REST key and `startPeriod`/`endPeriod`; anything else
runs locally over what came back. If nothing the provider can answer narrows
the request, a filter that runs locally raises `PushdownError` instead of
downloading the whole dataflow.

---

## Pivoting long-format data to wide

Many flows expose indicators as a regular dimension — commonly named `MEASURE`,
`INDICATOR`, or `SUBJECT` — so the data arrives long, one `OBS_VALUE` per
indicator per row. `pivot(on=...)` spreads that dimension into a column per
code:

```python
# OECD KEI — "MEASURE" is a regular dimension, not a formal MeasureDimension
with sl.RestRegistry(sl.Provider.OECD) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="OECD.SDD.STES", id="DSD_KEI@DF_KEI"))
    wide = obs.filter(
        obs.col("REF_AREA").is_in(["USA", "DEU", "FRA"]),
        obs.col("MEASURE").is_in(["GDP", "GFCF"]),  # pushed down to the provider
    ).pivot(on="MEASURE")
```

The columns are the codes the codelist lists, in its order — a code with no
rows after the filter is still a column, so the frame's shape does not depend
on the data. Every other dimension forms the index.

For flows with a formal SDMX 2.1 `<MeasureDimension>`, `on=` is not needed —
`pivot()` reads the axis from the DSD. Without one, and without `on=`, the
error lists the enumerated dimensions that could be the axis:

```text
ValueError: pivot() needs an axis: DSD_KEI declares no measure dimension.
Pass on= one of its enumerated dimensions: REF_AREA, FREQ, MEASURE, UNIT_MEASURE, ACTIVITY.
```

---

## Streaming large data to a file

The sinks write a batch at a time, each typed from the DSD as `frame()` would
type it, so the file holds what a frame would without the frame ever existing:

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    monthly = obs.filter(obs.col("FREQ") == "M")
    monthly.sink_parquet("exr.parquet")
    monthly.sink_csv("exr.csv")
    monthly.sink_json("exr.json", lang="en")  # an SDMX-JSON 2.0 data message
```

A query over a provider **fetches first**, and by default into the registry's
own in-memory store — so for a multi-GB flow, give the registry a store on
disk. The fetch then lands in the file, and the sink streams out of it:

```python
with sl.LocalRegistry("lfs_store.duckdb") as local, sl.RestRegistry(sl.Provider.ESTAT, store=local) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ESTAT", id="LFSI_EMP_A", version="1.0"))
    obs.sink_parquet("lfs.parquet")
```

---

## Downloading the provider's own bytes

`obs()` parses what arrives into a store it can query. When you want
the file the provider actually sent — to keep it, to hand it to a tool that reads
SDMX-ML, or to attach it to a bug report — use `download`, which parses
nothing.

```python
with sl.RestRegistry(sl.Provider.ESTAT) as reg:
    flow = sl.Dataflow.urn_for(agency="ESTAT", id="LFSI_EMP_A", version="1.0")

    # To memory.
    body = reg.download(flow, fmt=sl.DataFormat.SDMX_CSV_2_0_0, key="A.T.Y15-64")

    # Or straight to disk, in chunks — the form for a multi-GB flow.
    path = reg.download(flow, fmt=sl.DataFormat.SDMX_ML_3_0, to="lfs.xml")
```

**The format is asked for, never guessed.** `fmt` is required and becomes the
`Accept` header, so SDMX-ML and SDMX-JSON are both reachable. Two checks keep
the argument honest:

- a destination whose extension contradicts `fmt` is refused before the
  request goes out (`.xml` holding CSV bytes misleads every later reader of the
  file). Extensions sdmxlib does not recognise — `.dat`, `.gz`, none at all —
  are left alone.
- a response whose `Content-Type` is not the format requested is refused.
  Providers that ignore `Accept` are common, and a download has no downstream
  step that would notice.

`sl.DataFormat` has one member per format the standard actually defines, which
is not a free cross-product — SDMX-ML 2.1 carries data under four distinct
media types, and `data+xml` only appears at 3.0:

| member | media type |
| --- | --- |
| `SDMX_CSV_1_0_0` | `application/vnd.sdmx.data+csv;version=1.0.0` |
| `SDMX_CSV_2_0_0` | `application/vnd.sdmx.data+csv;version=2.0.0` |
| `SDMX_CSV_2_1_0` | `application/vnd.sdmx.data+csv;version=2.1.0` |
| `SDMX_JSON_1_0_0` | `application/vnd.sdmx.data+json;version=1.0.0` |
| `SDMX_JSON_2_0_0` | `application/vnd.sdmx.data+json;version=2.0.0` |
| `SDMX_ML_2_1_GENERIC` | `application/vnd.sdmx.genericdata+xml;version=2.1` |
| `SDMX_ML_2_1_GENERIC_TIME_SERIES` | `application/vnd.sdmx.generictimeseriesdata+xml;version=2.1` |
| `SDMX_ML_2_1_STRUCTURE_SPECIFIC` | `application/vnd.sdmx.structurespecificdata+xml;version=2.1` |
| `SDMX_ML_2_1_STRUCTURE_SPECIFIC_TIME_SERIES` | `application/vnd.sdmx.structurespecifictimeseriesdata+xml;version=2.1` |
| `SDMX_ML_3_0` | `application/vnd.sdmx.data+xml;version=3.0.0` |
| `SDMX_ML_3_1` | `application/vnd.sdmx.data+xml;version=3.1.0` |

A download costs **exactly one request** — it needs no DSD, because there is no
key to widen and no columns to interpret. `obs()`, by contrast, resolves the
structure first so it can name columns by component id.

---

## Streaming a large query result

When you are **querying** a large local dataflow and want the rows in your own
code rather than in a file, use `stream()`, which yields
`pyarrow.RecordBatch` instead of materialising a frame:

```python
with sl.LocalRegistry("lake.duckdb") as local:
    obs = local.obs(flow_urn)
    for batch in obs.filter(obs.col("REF_AREA") == "CAN").stream():
        process(batch)          # one chunk at a time
```

Measured on 4M rows of three columns:

| terminal | peak RSS |
| --- | --- |
| `frame()` | 441 MB |
| `stream(chunk_rows=1_000)` | 5 MB |
| `stream(chunk_rows=50_000)` | 5 MB |
| `stream(chunk_rows=500_000)` | ~8 MB |

and the streamed figure does not move at 8M rows, where `frame()` roughly
doubles.

### `chunk_rows` sets the batch size

In that table, 1,000 and 50,000 measure **identically**. Chunk size
decides the batch your consumer receives — size it for a writer's preferred
batch or an HTTP chunk — and starts costing anything only once it is large
enough to be a buffer in its own right.

### A sort decides peak memory

!!! warning "An ordered stream is not bounded"

    A sort has to materialise the whole result before the first batch can
    leave. So an ordered stream holds the entire result in memory no matter
    what `chunk_rows` says — measured at **210 MB on 4M rows and 368 MB on
    8M**, identical at `chunk_rows` of 1,000 and 50,000.

    No error or warning marks it. A caller who reaches for `stream()` because
    `frame()` ran out of memory, then adds `.order_by(...)`, is back to the
    same memory use with no indication why, and `chunk_rows` does not change
    it.

```text
obs.filter(...).stream()                      # bounded — 5 MB
obs.filter(...).order_by(obs.col("TIME_PERIOD")).stream()   # not bounded
```

`stream()` drops the default key tiebreak for exactly this reason, so an
unordered stream really is unordered — do not rely on the row order of a
streamed result, even when it looks stable.

One order is bounded: one that begins with the table's partition columns, in
their order and ascending. `stream()` then reads one partition at a time,
sorted within it, and the rows come out as one global sort would give them,
because partitions are disjoint on those columns. Peak memory follows the
largest partition instead of the table: 39.7 MB against 126 MB over 4M rows.
The partition columns are the ones the lake's DuckLake catalog records, which
the producer set with `write_observations(partition_by=...)`.

For any other order with bounded memory, sort at the **sink** rather than in
the query: write the stream to Parquet and sort on read.

### `frame()` can drop the tiebreak too — `order_by(None)`

By default every terminal except `stream()` sorts on all of the dataflow's
dimensions, whether the caller needs the order or not. A dimension enumerated
by a codelist or a value list sorts by its code's position in the codelist,
then by the code id; `TIME_PERIOD` and an unenumerated dimension sort as
stored. Each enumerated dimension adds one join to its codelist's positions,
unless a key passed to `order_by` already sorts by that column:

```sql
FROM lake.census.obs s0
LEFT JOIN sdmx.code s0_k0 ON s0_k0.codelist_urn = ? AND s0_k0.code_id = s0.REF_AREA
LEFT JOIN sdmx.code s0_k1 ON s0_k1.codelist_urn = ? AND s0_k1.code_id = s0.CHARACTERISTIC
...
ORDER BY coalesce(s0_k0.position, 2147483647), s0.REF_AREA NULLS LAST,
         coalesce(s0_k1.position, 2147483647), s0.CHARACTERISTIC NULLS LAST,
         ..., s0.TIME_PERIOD NULLS LAST
```

So the first page of a query holds the top of each codelist: characteristics
`1`, `2`, `3`, … rather than `1`, `10`, `100`. A code the codelist does not
list sorts after every code it does. An explicit
`order_by(obs.col("CHARACTERISTIC"))` sorts the codes as text, as `==` and `<`
compare them and as polars sorts the frame's `pl.Enum` column, whose
categories are the code ids in sorted order.

The order reads the codelist the registry stores, so it holds for as long as
that codelist does:

- A codelist version that lists its codes in another order changes the order
  of every dataflow it enumerates. Within one edition the codelist is
  fixed, and so is the order.
- A registry that does not hold the codelist sorts that dimension as text. So
  does `DuckDBDataStore.obs(binding)` without `dsd=`, for every dimension. One
  dataflow can therefore come back in codelist order from its edition and in
  text order from a store without its structures.
- A cursor carries the key values alone, so `after()` accepts one taken under
  another order and continues in the current one. A page walk that spans a
  change of codelist can skip or repeat rows. Start the walk again.

That clause exists so `limit`/`offset` paging is stable, and on a codelist it
is free. On observations it is not. Measured on the 4,261,081-row
`CensusDivision` partition of the 2021 Census Profile edition, three columns
selected, best of 3, DuckDB on 4 threads:

| | ms |
| --- | --- |
| `select(...).collect()` | 450 |
| `order_by(None).select(...).collect()` | **183** |
| `frame()` — 27 columns | 800 |
| `order_by(None).frame()` | **408** |

```python
with sl.LocalRegistry("lake.duckdb") as local:
    obs = local.obs(flow_urn)
    frame = obs.filter(obs.col("REF_AREA") == "CAN").order_by(None).frame()
```

There are three states:

```text
obs.order_by(obs.col("TIME_PERIOD"))   # sort, then the tiebreak
obs.order_by()                         # clear the keys, keep the tiebreak
obs.order_by(None)                     # no ORDER BY at all
```

!!! warning "An unordered query cannot be paged"

    `limit`, `offset`, `after` and `page` all **raise** on a query that called
    `order_by(None)`. A window over an unspecified scan order silently skips
    and repeats rows between calls, and the tiebreak exists to prevent that.
    Order it — `order_by()` restores the tiebreak alone — or read it
    whole with `stream()`.

    `count`, `exists` and `preview` work unchanged. `one`, `one_or_none`
    and `first` build artefacts, so an observation query refuses them with
    `TypeError` in any order.

---

## Loading a local SDMX-CSV file

A file read through a registry is the same query: `reg.scan_csv(path)` reads
the file's `STRUCTURE_ID` (or 1.0's `DATAFLOW`) column, resolves that dataflow
and its structure through the registry, and returns an `ObsQuery` over the
file's rows.

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.scan_csv("ecb_exr.csv")  # reads the file's STRUCTURE_ID, fetches the DSD
    df = obs.frame()                   # and filter, pivot, validate, sink_* all apply
```

A path is read in place on every query; bytes are loaded once.
`reg.scan_json(source)` does the same for an SDMX-JSON data message, either
version.

A file or message that cannot be read raises `sl.SdmxParseError`, as
`sl.parse` does for a structure message; a value that does not fit its
component's type, such as text where the DSD declares a number, raises a
`ValueError` naming `.validate()`. Both are raised when the data is read:
on the scan for bytes and SDMX-JSON, and on the query that reads the row for
a path. A REST `obs()` response raises the same two when it is fetched.

A scan reads the observations of one structure and keeps none of a data
set's own properties:

- Rows and data sets marked `Information`, `Append`, `Replace` or, in
  SDMX-CSV 2.1, `Merge` read as observations; the action is dropped. A
  `Delete` data set or `D` row raises `sl.SdmxParseError`, since its rows
  say what to remove, and so does an SDMX-CSV `ACTION` the format does not
  define, such as `d` or an empty cell.
- Rows or data sets that follow more than one dataflow, data structure or
  provision agreement raise `sl.SdmxParseError`.
- A data set's `setId`, reporting, validity and publication dates, and the
  header's `DataSetAction` and `DataSetID`, are not read.
- `sl.parse` refuses a data message, SDMX-ML's included: sdmxlib has no
  SDMX-ML data reader.

Writing observations with `write_observations` is a load, not an SDMX
update: `mode="overwrite"` replaces the whole table, which an SDMX
`Replace` does not, and `mode="append"` adds rows without matching keys.

### Applying a revision delta with `mode="merge"`

A revisable product's daily delta adds new periods and revises earlier ones.
`mode="merge"` applies it by `keys`, the columns that identify an
observation. A producer usually merges into an edition started with
`LocalRegistry.build(product, previous=edition_id)`, which holds the earlier
edition's rows; this example writes the table first:

```python
import polars as pl

table = pl.DataFrame(
    {"GEO": ["CA", "CA", "ON"], "TIME_PERIOD": ["2020", "2021", "2020"], "OBS_VALUE": [1.0, 2.0, 3.0]}
)
# Revises CA 2021 and adds ON 2021.
delta = pl.DataFrame({"GEO": ["CA", "ON"], "TIME_PERIOD": ["2021", "2021"], "OBS_VALUE": [2.5, 4.0]})

with sl.LocalRegistry.build("t14100287") as reg:
    reg.write_observations(schema="codr", table="obs", source=table)
    reg.write_observations(
        schema="codr", table="obs", source=delta, mode="merge", keys=("GEO", "TIME_PERIOD")
    )
    rows = reg.connection.execute(
        f"SELECT GEO, TIME_PERIOD, OBS_VALUE FROM {reg.lake_alias}.codr.obs ORDER BY ALL"
    ).fetchall()

print(rows)  # [('CA', '2020', 1.0), ('CA', '2021', 2.5), ('ON', '2020', 3.0), ('ON', '2021', 4.0)]
```

- A delta row whose keys match a table row replaces that row, a delta row
  with no match is inserted, and table rows the delta does not name stay.
  Keys match when equal, and a null key matches a null key.
- It runs as one DuckLake `MERGE INTO`, so the delta commits as one snapshot
  or not at all: a failure leaves the table as it was.
- `keys` is required, and each key must be a column of both the delta and
  the table. The delta and the table must have the same columns, by name, in
  any order.
- A delta holding one key twice is refused with an error naming the key,
  before anything is written.
- The table must exist. A merge keeps its partitioning and sort, so it
  refuses `partition_by` and `sorted_by`, as an append does.
- A merge cannot withdraw an observation. A delta whose rows say what to
  remove needs a separate `DELETE` through `reg.connection`.

The replaced rows leave a DuckLake delete file, and `seal` rewrites every
table holding one, so the sealed edition ships none. A table in a catalog
that is not DuckLake merges the same way, as one DuckDB transaction.

---

## Filtering by code

`obs.col(id)` names a component, and an id the dataflow does not have raises
there — at the filter — rather than as an empty result later.

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))

    # Single code
    obs.filter(obs.col("FREQ") == "M").frame()

    # Multiple codes
    obs.filter(obs.col("CURRENCY").is_in(["USD", "GBP"])).frame()

    # Combined with a period bound
    obs.filter(obs.col("FREQ") == "M", obs.col("TIME_PERIOD") >= "2020-02").frame()
```

---

## Collecting with human-readable labels

`frame(labels="en")` adds a `{col}_label_en` column beside each enumerated
column and keeps the codes. The language is in the name, so several fit in one
frame.

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))

    df = obs.frame()
    # CURRENCY: pl.Enum([...]) → "USD"

    df_labelled = obs.frame(labels="en")
    # CURRENCY → "USD", CURRENCY_label_en → "US dollar"

    obs.frame(labels=["en", "fr"])  # CURRENCY, CURRENCY_label_en, CURRENCY_label_fr, ...
```

To filter on a label, label first and filter the frame:

```python
import polars as pl

with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    monthly = obs.frame(labels="en").filter(pl.col("FREQ_label_en") == "Monthly")
```

---

## Validating data against the DSD

`frame()` is typed from the DSD, so a code its codelist does not list stops the
read — on the first one. `validate()` reads the raw rows instead and names
every value that does not fit, with a count. Empty means clean.

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    report = obs.validate()

    if report.is_empty():
        print("All values valid")
    else:
        print(report)
        # ┌──────────┬───────────────┬───────┐
        # │ column   │ invalid_value │ count │
        # ╞══════════╪═══════════════╪═══════╡
        # │ FREQ     │ X             │ 12    │
        # └──────────┴───────────────┴───────┘
```

---

## Projecting and aggregating

`select` and `group_by` run in the query — locally, after the fetch — and
return a frame typed the same way:

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))

    # Projection, under names of your choosing
    obs.select(obs.col("CURRENCY"), period=obs.col("TIME_PERIOD"), value=obs.col("OBS_VALUE")).collect()

    # Aggregation
    obs.group_by(obs.col("CURRENCY")).agg(n=sl.len()).collect()
```

For anything else, `frame()` is a plain `polars.DataFrame` — from there it is
polars all the way down:

```python
with sl.RestRegistry(sl.Provider.ECB) as reg:
    obs = reg.obs(sl.Dataflow.urn_for(agency="ECB", id="EXR"))
    df = obs.frame(labels="en")
    df.sort("CURRENCY_label_en", "TIME_PERIOD")
```
