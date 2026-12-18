"""Differential properties for the query compiler, over `sdmx.hierarchy_node`.

The companion to `test_properties_query_code.py`, and the reason
`tests/support/hierarchy_oracle.py` survived §3. `model/hierarchy_query.py`
was retired with `model/code_query.py`, and the 1,307-line property file that
held it to account went with it — but the *oracle* is not a test of that
module. It is a pure-Python specification of what these predicates mean,
written to share no code with any compiler, so it holds the new one to the
same account for the cost of a port.

Deleting the oracle along with its old caller would have been the quiet loss
in this milestone: the compiler that replaced four DSLs would then have
differential coverage over codes and none over placements, and nothing would
have said so.

**Why this is not a copy of the code properties.** The two relations differ
where it matters to a compiler: a placement is keyed `(hierarchy_urn, path)`
— its id may repeat in another branch (#439) — its self-reference is
`parent_path`, and it
carries `level_id` and an optional `code_urn` that codes have no analogue for.
Every one of those is a distinct edge or column declaration, and a wrong one
compiles cleanly and answers wrongly.

**What does not port.** The five recursive predicates the oracle models —
`has_ancestor`, `is_ancestor_of`, `has_no_narrower`, `any_ancestor_matches`,
`any_descendant_matches`. The path language has none by design: recursion
stays a named domain verb, which is what keeps every path finite. They are
asserted absent rather than left unmentioned, exactly as in the code file.
"""

from __future__ import annotations

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from sdmxlib.local.registry import LocalRegistry
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.hierarchy import Hierarchy
from sdmxlib.query import _expr as qx
from sdmxlib.query._expr import Pred
from sdmxlib.query.accessors import HCodeRow, q
from tests.support import hierarchy_oracle as oracle
from tests.support.narrow import present
from tests.support.strategies import codelist_with_hierarchy, forest_hierarchies

pytestmark = pytest.mark.unit

_EXAMPLES = max(5, present(settings.default).max_examples // 5)
_STRING_OPS = ["contains", "starts_with", "ends_with"]


def _rows(hierarchy: Hierarchy) -> list[oracle.Row]:
    return oracle.flatten(hierarchy)


def _ids(reg: LocalRegistry, *predicates: Pred[HCodeRow]) -> list[str]:
    """Matching placement ids, sorted — `oracle.evaluate` returns a list and
    `sdmx.hierarchy_node` stores no declaration order to align it with."""
    return sorted(reg.query(q.hcode).filter(*predicates).ids())


def _expected(pred: oracle.Pred, rows: list[oracle.Row]) -> list[str]:
    return sorted(oracle.evaluate(pred, rows))


def _target(data: st.DataObject, rows: list[oracle.Row]) -> str:
    return data.draw(st.sampled_from([r.id for r in rows] + ["zz"]), label="target")


# ── the columns a placement has of its own ────────────────────────────────


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_id_predicates_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    target = _target(data, rows)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.id == target) == _expected(oracle.id_eq(target), rows)
        assert _ids(reg, q.hcode.id != target) == _expected(oracle.id_eq(target, negate=True), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_uri_predicates_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """`uri` is a path since #444; a node without one is NULL, and `!=` drops it."""
    rows = _rows(hierarchy)
    target = data.draw(st.sampled_from([r.node.uri for r in rows if r.node.uri is not None] + ["zz"]), label="uri")
    op = data.draw(st.sampled_from(["contains", "starts_with", "ends_with"]), label="op")
    fragment = data.draw(st.sampled_from([target, target[:1], target[-1:]]), label="fragment")
    match = {"contains": q.hcode.uri.str.contains, "starts_with": q.hcode.uri.str.starts_with}
    match["ends_with"] = q.hcode.uri.str.ends_with
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.uri == target) == _expected(oracle.uri_eq(target), rows)
        assert _ids(reg, q.hcode.uri != target) == _expected(oracle.uri_eq(target, negate=True), rows)
        assert _ids(reg, q.hcode.uri.is_null()) == _expected(oracle.uri_is_null(), rows)
        assert _ids(reg, match[op](fragment)) == _expected(oracle.uri_match(op, fragment), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_parent_predicates_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """`parent.id` is the trimmed form of `parent_node_id` — the hop and the
    stored reference are one query, so this checks the column through the
    only spelling the language offers."""
    rows = _rows(hierarchy)
    target = _target(data, rows)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.parent.id == target) == _expected(oracle.parent_eq(target), rows)
        assert _ids(reg, q.hcode.parent.id.is_null()) == _expected(oracle.parent_is_null(), rows)
        assert _ids(reg, q.hcode.parent.id.is_not_null()) == _expected(oracle.parent_is_null(negate=True), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_depth_agrees_with_a_fresh_traversal(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """The oracle re-derives depth by walking `parent_id`; the column is baked
    by the writer. So this checks the bake as well as the predicate — the
    invariant `docs/design/caching.md` implies and nothing else enforces.
    """
    rows = _rows(hierarchy)
    wanted = data.draw(st.integers(min_value=0, max_value=4), label="depth")
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.depth == wanted) == _expected(oracle.depth_eq(wanted), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_level_agrees_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """A column codes have no analogue for, and one where the accessor changed
    in this milestone: `level_id` became the `level` edge, and `level.id`
    trims back to the same column."""
    rows = _rows(hierarchy)
    levels = [level for level in {oracle._level_id(r) for r in rows} if level is not None]
    target = data.draw(st.sampled_from([*levels, "zz"]) if levels else st.just("zz"), label="level")
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.level.id == target) == _expected(oracle.level_eq(target), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_level_predicates_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """A node below the deepest declared level has none, and SQL's NULL rules apply."""
    rows = _rows(hierarchy)
    levels = sorted({r.node.level.id for r in rows if r.node.level is not None})
    target = data.draw(st.sampled_from([*levels, "zz"]), label="level")
    op = data.draw(st.sampled_from(_STRING_OPS), label="op")
    fragment = data.draw(st.sampled_from([target, target[:1], target[-1:]]), label="fragment")
    level = q.hcode.level.id
    match = {"contains": level.str.contains, "starts_with": level.str.starts_with, "ends_with": level.str.ends_with}
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, level != target) == _expected(oracle.level_eq(target, negate=True), rows)
        assert _ids(reg, match[op](fragment)) == _expected(oracle.level_match(op, fragment), rows)
        assert _ids(reg, level.is_null()) == _expected(oracle.level_is_null(), rows)
        assert _ids(reg, level.is_not_null()) == _expected(oracle.level_is_null(negate=True), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_code_predicates_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """`code.urn` is the stored reference; a node that names no code is NULL."""
    rows = _rows(hierarchy)
    urns = sorted({str(r.node.code.urn) for r in rows if r.node.code is not None})
    target = data.draw(st.sampled_from([*urns, "zz"]), label="urn")
    op = data.draw(st.sampled_from(_STRING_OPS), label="op")
    fragment = data.draw(st.sampled_from([target, target[:8], target[-3:]]), label="fragment")
    urn = q.hcode.code.urn
    match = {"contains": urn.str.contains, "starts_with": urn.str.starts_with, "ends_with": urn.str.ends_with}
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, urn == target) == _expected(oracle.code_eq(target), rows)
        assert _ids(reg, urn != target) == _expected(oracle.code_eq(target, negate=True), rows)
        assert _ids(reg, match[op](fragment)) == _expected(oracle.code_match(op, fragment), rows)
        assert _ids(reg, urn.is_null()) == _expected(oracle.code_is_null(), rows)
        assert _ids(reg, urn.is_not_null()) == _expected(oracle.code_is_null(negate=True), rows)


@given(pair=codelist_with_hierarchy(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_the_code_edge_joins_on_the_reference_not_the_node_id(
    pair: tuple[Codelist, Hierarchy], data: st.DataObject
) -> None:
    """Node ids differ from the code ids they reference in this strategy, so a
    compiler joining `node_id = code_id` answers wrongly here."""
    codelist, hierarchy = pair
    rows = _rows(hierarchy)
    referenced = sorted({present(r.node.code).urn.item_id or "" for r in rows})
    target = data.draw(st.sampled_from([*referenced, "zz"]), label="code id")
    with LocalRegistry(":memory:") as reg:
        reg.add_all([codelist, hierarchy])
        found = _ids(reg, q.hcode.code.id == target)
        expected = sorted(r.id for r in rows if r.node.code is not None and r.node.code.urn.item_id == target)
        assert found == expected


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_depth_comparisons_agree_with_a_fresh_traversal(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    op = data.draw(st.sampled_from(["<", "<=", ">", ">="]), label="op")
    wanted = data.draw(st.integers(min_value=0, max_value=4), label="depth")
    depth = q.hcode.depth
    compiled = {"<": depth < wanted, "<=": depth <= wanted, ">": depth > wanted, ">=": depth >= wanted}
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, compiled[op]) == _expected(oracle.depth_cmp(op, wanted), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_is_in_agrees_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    wanted = data.draw(st.lists(st.sampled_from([r.id for r in rows]), max_size=4, unique=True), label="wanted")
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        assert _ids(reg, q.hcode.id.is_in(wanted)) == _expected(oracle.in_set(wanted), rows)


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_the_annotation_binder_agrees_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """`.any()` holds its predicates to one annotation. The strategy gives a
    node several annotations of one type, which is where two separate
    `EXISTS` would match two different annotations and disagree."""
    rows = _rows(hierarchy)
    pairs = sorted({(a.type, a.title) for r in rows for a in r.node.annotations if a.type and a.title})
    if not pairs:
        return
    ann_type, title = data.draw(st.sampled_from(pairs), label="pair")
    op = data.draw(st.sampled_from(_STRING_OPS), label="op")
    fragment = data.draw(st.sampled_from([title, title[:1], title[-1:]]), label="fragment")
    by_title = {
        "contains": q.annotation.title.str.contains,
        "starts_with": q.annotation.title.str.starts_with,
        "ends_with": q.annotation.title.str.ends_with,
    }
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        same = q.hcode.annotations.any(q.annotation.type == ann_type, q.annotation.title == title)
        assert _ids(reg, same) == _expected(oracle.annotation_eq(ann_type, title), rows)
        matched = q.hcode.annotations.any(q.annotation.type == ann_type, by_title[op](fragment))
        assert _ids(reg, matched) == _expected(oracle.annotation_match(ann_type, op, fragment), rows)


# ── ancestry, which is a stored fact rather than recursion ────────────────


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_ancestry_agrees_with_a_fresh_traversal(hierarchy: Hierarchy, data: st.DataObject) -> None:
    """`ancestors` reads the baked `ancestor_ids`; the oracle walks the tree.

    The two agreeing is what makes the bake trustworthy, and it is the only
    check on it — a wrong bake compiles and answers wrongly.
    """
    rows = _rows(hierarchy)
    target = _target(data, rows)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        found = _ids(reg, q.hcode.ancestors.id == target)
        expected = sorted(r.id for r in rows if target in oracle.ancestor_ids(r.path, rows))
        assert found == expected
        # The edge itself joins on path (#439): the same walk, by path.
        path = data.draw(st.sampled_from([r.path for r in rows]), label="path")
        by_path = _ids(reg, q.hcode.ancestors.nested_id == path)
        assert by_path == sorted(r.id for r in rows if path in oracle.ancestors(r.path, rows))


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_descendants_are_the_same_edge_read_backwards(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    target = _target(data, rows)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        found = _ids(reg, q.hcode.descendants.id == target)
        # Every node with *some* descendant whose id is the target — a leaf
        # id may sit in several branches (#439), so this is a union.
        expected = sorted(
            r.id for r in rows if any(d.id == target and r.path in oracle.ancestors(d.path, rows) for d in rows)
        )
        assert found == expected


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_leaves_are_the_placements_with_no_children(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        found = _ids(reg, q.hcode.children.count() == 0)
        parents = {r.parent_id for r in rows if r.parent_id is not None}
        assert found == sorted(r.id for r in rows if r.id not in parents)


# ── the boolean algebra ───────────────────────────────────────────────────


@given(hierarchy=forest_hierarchies(), data=st.data())
@settings(max_examples=_EXAMPLES, deadline=None)
def test_and_or_and_not_agree_with_the_oracle(hierarchy: Hierarchy, data: st.DataObject) -> None:
    rows = _rows(hierarchy)
    first, second = _target(data, rows), _target(data, rows)
    with LocalRegistry(":memory:") as reg:
        reg.add(hierarchy)
        left, right = q.hcode.id == first, q.hcode.parent.id == second
        o_left, o_right = oracle.id_eq(first), oracle.parent_eq(second)
        assert _ids(reg, left & right) == _expected(oracle.and_(o_left, o_right), rows)
        assert _ids(reg, left | right) == _expected(oracle.or_(o_left, o_right), rows)
        assert _ids(reg, ~left) == _expected(oracle.not_(o_left), rows)


# ── the guards that keep the above honest ─────────────────────────────────


def _subclasses[T](base: type[T]) -> list[type[T]]:
    """Every class below `base`, so a kind defined outside `_expr` counts too.

    The caller keeps the library's own: test modules subclass `Pred` as well.
    """
    return [found for sub in base.__subclasses__() for found in (sub, *_subclasses(sub))]


def test_every_predicate_kind_is_covered() -> None:
    """Counted off the module, so a predicate kind added without a property
    fails here rather than going untested over placements."""
    kinds = {cls.__name__ for cls in _subclasses(qx.Pred) if cls.__module__.startswith("sdmxlib.")}
    covered = {
        "Compare",  # id, uri, parent, depth, level, code equality and depth order
        "Match",  # the three string ops over uri, level, code and annotation title
        "InSet",  # test_is_in_agrees_with_the_oracle
        "IsNull",  # uri, parent, level, code
        "BoolOp",  # test_and_or_and_not_agree_with_the_oracle
        "Not",  # test_and_or_and_not_agree_with_the_oracle
        "Quantified",  # test_the_annotation_binder_agrees_with_the_oracle
        "ArrayHas",  # test_ancestry_agrees_with_a_fresh_traversal
        "AggCompare",  # test_leaves_are_the_placements_with_no_children
        # By example, as in test_properties_query_code.py: no oracle models a
        # second query or foreign SQL without restating the compiler.
        "RowIn",
        "InRelation",
    }
    assert kinds == covered, f"untested predicate kinds: {kinds - covered}"


def test_the_recursive_predicates_are_absent_by_design() -> None:
    """The oracle models five the path language does not have.

    Stated rather than left as a gap: recursion is a named domain verb on the
    artefact (`h.narrower_transitive`), which is what keeps every path finite
    and the compiler free of recursive CTEs. The verbs themselves are covered
    in `test_query_hierarchy.py`, against the same baked columns.
    """
    modelled = {"has_ancestor", "is_ancestor_of", "has_no_narrower", "any_ancestor_matches", "any_descendant_matches"}
    assert modelled <= set(vars(oracle)), "the oracle stopped modelling these — the claim below is stale"
    for name in ("has_ancestor", "is_ancestor_of", "has_no_narrower"):
        assert not hasattr(q.hcode, name)
