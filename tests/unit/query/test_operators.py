"""`==` and `!=` on the expression classes build predicates, through `model._operators.Operators`.

Checked both ways: `assert_type` for pyrefly, which reads this file, and
`isinstance` at run time, which catches a base earlier in the MRO (an attrs
class with `eq=True`) supplying its own `__eq__`.
"""

from typing import assert_type

import pytest

import sdmxlib as sl
from sdmxlib.model.expr import ItemPredicate
from sdmxlib.query._expr import AggCompare, Compare, Pred, WinPred
from sdmxlib.query.accessors import CodeRow, q

pytestmark = pytest.mark.unit


def test_a_column_comparison_is_a_predicate() -> None:
    assert isinstance(assert_type(q.code.id == "A", Pred[CodeRow]), Compare)
    assert isinstance(assert_type(q.code.id != "A", Pred[CodeRow]), Compare)


def test_an_aggregate_comparison_is_an_aggregate_predicate() -> None:
    count = q.code.children.count()
    assert isinstance(assert_type(count == 0, AggCompare[CodeRow]), AggCompare)
    assert isinstance(assert_type(count != 0, AggCompare[CodeRow]), AggCompare)


def test_a_caseless_comparison_is_a_predicate() -> None:
    assert isinstance(assert_type(q.code.id.str.caseless == "a", Pred[CodeRow]), Compare)


def test_a_window_comparison_is_a_window_predicate() -> None:
    rank = q.code.id.rank().over()
    assert isinstance(assert_type(rank == 1, WinPred[CodeRow]), WinPred)


def test_an_item_expression_comparison_is_an_item_predicate() -> None:
    assert isinstance(assert_type(sl.item("id") == "FREQ", ItemPredicate), ItemPredicate)
    assert isinstance(assert_type(sl.item("id") != "FREQ", ItemPredicate), ItemPredicate)


def test_the_expressions_hash_by_identity() -> None:
    column, count = q.code.id, q.code.children.count()
    assert {column: 1, count: 2} == {column: 1, count: 2}
    assert hash(column) == id(column)
    assert hash(count) == id(count)
