"""Static probe: an observation column offers what it really supports.

Not a pytest module — it is type checked, by `just typecheck`.

`ObsQuery.col()` returns an `Untyped` and declares one, so the string
predicates `Untyped` inherits through `.str` — `contains`, `starts_with`,
`ends_with`, the `caseless` rung — are visible to every checker and every
reader. A declared `Col`, which carries `__eq__` and little else, hid them
while they compiled and ran correctly; `Observations.__getitem__` had the same
mismatch one level down.

These are exactly SDMX-REST 2.2.2's component-filter operators: `co`, `nc`,
`sw`, `ew` (and `ne`/`lt`/`le`/`gt`/`ge`, which the comparisons cover).
"""

# Regressions: #413 (the declared `Col`) and #347 (`Observations.__getitem__`).

from typing import assert_type

import sdmxlib as sl
from sdmxlib.query._expr import AggCompare, Pred, Untyped
from sdmxlib.query._select import Select
from sdmxlib.query.observations import ObsQuery, ObsRow


def _the_declaration(obs: ObsQuery) -> None:
    assert_type(obs.col("GEO"), Untyped[ObsRow])


def _sdmx_rest_string_operators(obs: ObsQuery) -> None:
    geo = obs.col("GEO")
    assert_type(geo.str.contains("Census"), Pred[ObsRow])  # co:
    assert_type(~geo.str.contains("Census"), Pred[ObsRow])  # nc:
    assert_type(geo.str.starts_with("Census"), Pred[ObsRow])  # sw:
    assert_type(geo.str.ends_with("Division"), Pred[ObsRow])  # ew:
    assert_type(geo.str.caseless.contains("census"), Pred[ObsRow])


def _comparisons_too(obs: ObsQuery) -> None:
    """`ne`/`lt`/`le`/`gt`/`ge` — lexical on text, which suits ISO periods."""
    period = obs.col("TIME_PERIOD")
    assert_type(period != "2020", Pred[ObsRow])
    assert_type(period >= "2020", Pred[ObsRow])
    assert_type(period < "2021", Pred[ObsRow])


def _root_aggregate(obs: ObsQuery) -> None:
    """`Query.agg` + `sl.len()`: the row kind is taken from the query."""
    assert_type(obs.agg(SEX=obs.col("SEX").unique(), n=sl.len()), Select[ObsRow, object])
    assert_type(obs.agg(n=sl.len()), Select[ObsRow, object])


def _having_takes_an_aggregate_comparison(obs: ObsQuery) -> None:
    """`Agg`'s comparisons declare `AggCompare`, which `having` takes."""
    over_one = obs.col("AGE").count() > 1
    assert_type(over_one, AggCompare[ObsRow])
    obs.group_by(obs.col("SEX")).agg(n=sl.len()).having(over_one)
