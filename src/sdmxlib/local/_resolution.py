"""Reference resolution for a store read: every unresolved `Ref` in a graph, in batched rounds.

`RefResolution.resolve_refs` walks an artefact read from the store, collects
its unresolved references, loads their targets in one batched read per parent
scheme, and repeats over the targets until nothing is left to resolve. It needs
two things of the registry: the connection lazy artefacts read through, and the
dictionary that records refused reads.
"""

import functools
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Final

import duckdb

from sdmxlib._duckdb import first
from sdmxlib.local._caches import CallScopedMemo, FIFOCache
from sdmxlib.model._items import find_item, owner_classes
from sdmxlib.model._refshape import can_reach_ref, walk_plan
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ArtefactList, ItemList
from sdmxlib.model.errors import Refusal
from sdmxlib.model.ref import Ref
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.storage import readers, resolve
from sdmxlib.storage._kinds import NAME_TO_CLASS as _TYPE_REGISTRY
from sdmxlib.storage.lazy import LazyCodelist, LazyHierarchy

#: Item classes with a batched by-URN read, so resolving a few does not load a
#: whole scheme (#378). A hierarchy node's stored URN carries its path, which
#: is exactly what a reference to it carries, so it can join the codes (#439).
_TARGETED_READS: Final[dict[str, Callable[[duckdb.DuckDBPyConnection, Sequence[str]], Mapping[str, object]]]] = {
    "Code": resolve.codes_by_urn,
    "HierarchicalCode": resolve.hcodes_by_urn,
}


def _memo_items(parent: object, owner: type, item_urns: list[SdmxUrn[object]], memo: CallScopedMemo) -> None:
    """Memoise each of *item_urns* found in *parent*, by path (#439)."""
    for parsed in item_urns:
        target = find_item(parent, parsed, owner)
        if target is not None:
            memo.set_local(str(parsed), target)


def _owner_of(artefact_class: str) -> type[MaintainableArtefact] | None:
    """The stored scheme class holding items of URN class *artefact_class*.

    Derived from the model (`model._items.owner_classes`), not listed: the
    resolver kept a two-row table — `Concept` and `Code` — so a reference to a
    category, a hierarchy node or a metadata attribute was never resolved by a
    `LocalRegistry` while an `InMemoryRegistry` resolved it (#439). The first
    owner that storage registers; the model has no item class with two today.
    """
    for owner in owner_classes(artefact_class):
        if _TYPE_REGISTRY.get(owner.__name__) is owner:
            return owner
    return None


@functools.lru_cache(maxsize=512)
def _scheme_urn_for(artefact_class: str, package: str, agency: str, resource_id: str, version: str) -> str | None:
    """The parent scheme's URN string for an item URN's parts, or None.

    **Keyed on everything but the item id**, which is the point: every item
    URN in one scheme answers identically, and the readers hand these over in
    batches of hundreds of thousands — 499,138 on the 2021 Census Profile's
    `H_CP_GEO_FED`, one per node. Deriving it per item built and stringified
    an `SdmxUrn` half a million times for one string per codelist.

    The same observation `SdmxUrn.parse_item` makes about the scheme half of
    an item URN, one level up: there it is the *parse* that re-derives a
    constant, here it is the *construction*.

    Bounded by count at 512 like `parse_item`'s, and right for the same reason
    it would be wrong in #386 — the entries are one short string per scheme in
    play, uniform and tiny.

    Returns:
        The URN string, or `None` when the item's class has no known parent
        scheme, or that scheme is not a registered type. Both mean nothing can
        resolve the item, and the caller drops it.
    """
    del package  # The owner's own package, as `scheme_urn_of` takes it — see there.
    owner = _owner_of(artefact_class)
    if owner is None:
        return None
    return str(
        SdmxUrn.make(
            owner,
            package=owner.sdmx_package,
            artefact_class=owner.sdmx_class,
            agency=agency,
            id=resource_id,
            version=version,
        )
    )


def _drain_ref_containers(
    obj: object,
    ref_containers: frozenset[str],
    pending: list[tuple[object, str | None, Ref[object]]],
) -> None:
    """Record the `Ref`s of every container-of-`Ref` field on *obj* (#392).

    Reached only for the three classes that have such a field; `walk_plan` has
    already removed them from the fields the caller loops over, so this and
    that loop cannot double-count.
    """
    for name in ref_containers:
        value: Iterable[object] | None = getattr(obj, name, None)
        if value is not None:
            _collect_container_refs(obj, value, pending)


def _collect_container_refs(
    owner: object,
    value: Iterable[object],
    pending: list[tuple[object, str | None, Ref[object]]],
) -> None:
    """Record the unresolved `Ref`s of a container-of-`Ref`s field (#392).

    Reached only for a field `ref_container_fields` names — five in the whole
    model, each holding a handful of elements — so the `isinstance` here is
    free. Asking it of *every* container's elements was not: on `CL_GEOGRAPHY`
    that was 579,951 questions the class already knew the answer to, and the
    entire measured cost of this fix before the branch moved to the field.

    `None` for the field name because a `Ref` inside a container has no
    `owner.name`; nothing is assigned to either kind any more (#492).
    """
    pending.extend((owner, None, item) for item in value if isinstance(item, Ref) and not item.resolved)


class RefResolution:
    """Resolves the references of artefacts read from one store.

    Built per read: `lazy_conn` is what a lazy artefact the read builds keeps
    to read through later, and `refused` collects the reads the store refused,
    as the registry's `refusals()` reports them.
    """

    __slots__ = ("lazy_conn", "refused")

    def __init__(self, lazy_conn: duckdb.DuckDBPyConnection | None, refused: dict[str, Refusal]) -> None:
        self.lazy_conn = lazy_conn
        self.refused = refused

    def _pending_urns(
        self,
        pending: list[tuple[object, str | None, Ref[object]]],
        memo: dict[str, object],
    ) -> list[SdmxUrn[object]]:
        """The distinct URNs in *pending* that *memo* cannot already answer."""
        needed: list[SdmxUrn[object]] = []
        seen: set[str] = set()
        for _owner, _name, ref in pending:
            urn_str = str(ref.urn)
            if urn_str in memo or urn_str in seen:
                continue
            seen.add(urn_str)
            needed.append(ref.urn)
        return needed

    def _frontier(
        self,
        pending: list[tuple[object, str | None, Ref[object]]],
        memo: dict[str, object],
        walked: set[int],
    ) -> list[object]:
        """The targets the memo now holds and no round has walked: the next frontier.

        Nothing is written: each `Ref` is bound to this call's memo as it was
        built (#492), so filling the memo is what resolved it. Following the
        new targets is what makes transitive references resolve within one
        call.
        """
        frontier: list[object] = []
        for _owner, _name, ref in pending:
            target = memo.get(str(ref.urn))
            if target is not None and id(target) not in walked:
                frontier.append(target)
        return frontier

    def resolve_refs(
        self,
        cur: duckdb.DuckDBPyConnection,
        obj: object,
        *,
        memo: CallScopedMemo | None = None,
        walked: set[int] | None = None,
    ) -> None:
        """Resolve every unresolved ``Ref`` in *obj*'s attrs graph.

        A breadth-first walk whose rounds are three named stages:

        1. `_collect_refs` — recursive Python-only walk recording
           ``(owner, field_name, Ref)`` for unresolved Refs; no SQL.
        2. `_pending_urns` + `_resolve_urns` — deduplicate, then bulk-load,
           populating a shared per-call memo keyed by URN string.
        3. `_frontier` — the newly reached targets, the next round's work, so
           transitive references resolve in the same call (a DSD ref resolves
           to a Codelist whose own Refs also get resolved). Nothing is
           assigned: every `Ref` built here is bound to the memo (#492).

        Idempotent: already-resolved Refs are skipped. ``memo`` and ``walked``
        may be passed in to share state across artefacts (`get_all`'s batch
        path does).
        """
        if memo is None:
            # A memo over a zero-sized cache: per-call only, nothing promoted.
            # Concrete rather than a plain dict because `_resolve_scheme_items`
            # needs `set_local` to keep scheme items out of the shared cache
            # (#378).
            memo = CallScopedMemo(FIFOCache(0))
        if walked is None:
            walked = set()

        frontier: list[object] = [obj]
        while frontier:
            pending: list[tuple[object, str | None, Ref[object]]] = []
            for item in frontier:
                self._collect_refs(item, walked, pending)
            if not pending:
                break

            needed = self._pending_urns(pending, memo)
            if needed:
                self._resolve_urns(cur, needed, memo)

            frontier = self._frontier(pending, memo, walked)

    def _collect_refs(
        self,
        obj: object,
        walked: set[int],
        pending: list[tuple[object, str | None, Ref[object]]],
    ) -> None:
        """Pure-Python walk that records unresolved Refs into *pending*.

        `can_reach_ref` subsumes the `attrs.has` guard this used to open with,
        and answers from a per-class cache rather than re-deriving the class's
        shape per object. For a `Code` it is False, so the walk returns without
        reading a single field — 579,951 times on the 2021 Census Profile's
        `CL_GEOGRAPHY`, where this function was 52% of the eager read (#376).

        A class that returns False is deliberately *not* added to `walked`.
        Marking it would cost a `set` entry per object for a lookup that can
        only ever short-circuit a call that already returns immediately. The
        frontier in `resolve_refs` still terminates: a re-visited object
        contributes nothing to `pending`, and the next frontier is built from
        `pending`.
        """
        # Bind the class once: `attrs.has` is a TypeGuard, and a guard on a
        # `type(obj)` *call* lands on the discarded call expression, not on
        # `obj` — so it cannot be carried to the next use. A local can.
        # Mirrors `InMemoryRegistry._walk_refs`.
        cls = type(obj)
        if isinstance(obj, type) or not can_reach_ref(cls):
            return
        oid = id(obj)
        if oid in walked:
            return
        walked.add(oid)

        # One cached lookup, not two: `walk_plan` returns the fields to read
        # with the container-of-`Ref` ones already removed, so #392's case
        # costs this walk a branch and no extra call. Three classes in the
        # model have such a field and this runs once per object in the graph —
        # 499,138 times on `H_CP_GEO_FED` — so a per-field branch would have
        # charged every node for a shape almost none of them has.
        fields, ref_containers = walk_plan(cls)
        if ref_containers:
            _drain_ref_containers(obj, ref_containers, pending)

        for name in fields:
            value: object = getattr(obj, name, None)
            if value is None:
                continue
            if isinstance(value, Ref):
                if not value.resolved:
                    pending.append((obj, name, value))
            elif isinstance(value, (ItemList, ArtefactList, list, tuple)):
                for item in value:
                    self._collect_refs(item, walked, pending)
            else:
                # No `attrs.has(...) and not isinstance(value, type)` guard:
                # `_collect_refs` opens with exactly that pair, so re-asking it
                # here only decided whether the early return happened at this
                # frame or the next. Dropping it costs a call on a non-attrs
                # leaf and buys the branch #392 needs.
                self._collect_refs(value, walked, pending)

    def _resolve_urns(
        self,
        cur: duckdb.DuckDBPyConnection,
        urns: list[SdmxUrn[object]],
        memo: CallScopedMemo,
    ) -> None:
        """Bulk-load the targets for *urns*, populating *memo* in place.

        Item URNs (Code, Concept, …) are grouped by their parent scheme URN,
        so the work is one batched read per distinct scheme rather than one per
        ref — O(distinct parent schemes) in SQL round-trips, not O(refs), which
        is what makes large Hierarchies and wide DSDs tractable.

        Since #378 that read fetches *the items asked for* rather than the
        whole scheme. The grouping still matters — it is what makes a single
        batched read possible — but the read is now proportional to the answer
        instead of to the scheme.
        """
        item_urns_by_parent, top_urns = self._partition_urns(urns)
        for parent_urn_str, item_urns in item_urns_by_parent.items():
            self._resolve_scheme_items(cur, parent_urn_str, item_urns, memo)
        self._resolve_top_urns(cur, top_urns, memo)

    def _partition_urns(
        self, urns: list[SdmxUrn[object]]
    ) -> tuple[dict[str, list[SdmxUrn[object]]], list[SdmxUrn[object]]]:
        """Split *urns* into item URNs grouped by parent scheme, and top-level URNs.

        Item URNs whose artefact class has no known parent scheme are dropped —
        nothing can resolve them, so they simply stay absent from the memo.

        Args:
            urns: The URNs to partition.

        Returns:
            A ``(item_urns_by_parent, top_urns)`` pair.
        """
        item_urns_by_parent: dict[str, list[SdmxUrn[object]]] = {}
        top_urns: list[SdmxUrn[object]] = []
        for parsed in urns:
            if parsed.item_id is None:
                top_urns.append(parsed)
                continue
            parent_urn_str = self._parent_scheme_urn(parsed)
            if parent_urn_str is None:
                continue
            item_urns_by_parent.setdefault(parent_urn_str, []).append(parsed)
        return item_urns_by_parent, top_urns

    def _resolve_scheme_items(
        self,
        cur: duckdb.DuckDBPyConnection,
        parent_urn_str: str,
        item_urns: list[SdmxUrn[object]],
        memo: CallScopedMemo,
    ) -> None:
        """Memoise every requested item, reading as little as possible for it.

        Three routes, in order of cost:

        1. **A scheme already resolved** — free, and covers the caller who
           genuinely wants the whole thing.
        2. **A targeted batched read** of exactly the item URNs asked for. This
           is the #378 fix. The previous behaviour loaded the item's *entire*
           parent scheme, which is why a 28-node hierarchy over `CL_GEOGRAPHY`
           cost 2.09 s to read 28 codes out of 579,951. Reading only what was
           asked for is never slower and up to 178x faster — see
           `resolve.codes_by_urn` for the measurements.
        3. **Loading the scheme**, for the two cases (2) cannot serve.

        Any item that turns out not to exist is skipped rather than raising: an
        absent memo entry is how an unresolvable Ref is expressed.

        Args:
            cur: Cursor to read through.
            parent_urn_str: URN of the scheme holding every URN in *item_urns*.
            item_urns: Item URNs to resolve. Must be non-empty.
            memo: Resolution memo, mutated in place.
        """
        sample = item_urns[0]
        owner = _owner_of(sample.artefact_class)
        if owner is None:
            return
        if self._items_from_cached_scheme(parent_urn_str, owner, item_urns, memo):
            return
        targeted = _TARGETED_READS.get(sample.artefact_class)
        if targeted is not None and sample.version != "latest":
            for urn_str, item in targeted(cur, [str(u) for u in item_urns]).items():
                memo.set_local(urn_str, item)
            return
        self._items_from_loaded_scheme(cur, parent_urn_str, owner, sample, item_urns, memo)

    def _items_from_cached_scheme(
        self,
        parent_urn_str: str,
        owner: type,
        item_urns: list[SdmxUrn[object]],
        memo: CallScopedMemo,
    ) -> bool:
        """Serve the items from a scheme already built, if there is one.

        Free when it hits, and it is why the targeted read below does not have
        to worry about a caller who *does* want the whole scheme: if something
        else in this call (or a recent one) already loaded it, that is used.

        A cached `LazyCodelist` or `LazyHierarchy` does not count: its
        subscript queries the store once per item, where the targeted read
        queries once per scheme. A data structure's read caches its codelists
        as facades, and a 499,138-node hierarchy read after it took 337 s
        instead of 0.8 s (GH-150).
        """
        parent = memo.get(parent_urn_str)
        if parent is None or isinstance(parent, (LazyCodelist, LazyHierarchy)):
            return False
        _memo_items(parent, owner, item_urns, memo)
        return True

    def _items_from_loaded_scheme(
        self,
        cur: duckdb.DuckDBPyConnection,
        parent_urn_str: str,
        owner: type,
        sample: SdmxUrn[object],
        item_urns: list[SdmxUrn[object]],
        memo: CallScopedMemo,
    ) -> None:
        """Load the whole parent scheme, then take the items from it.

        The pre-#378 path, kept for the two cases the targeted read cannot
        serve: a `Concept`, which has no batched by-URN reader (concept schemes
        are small — 349 concepts in the whole 2021 Census Profile edition — so there is
        nothing to win by adding one), and a `version="latest"` item URN, whose
        stored `code_urn` carries a concrete version instead and so cannot be
        matched directly.
        """
        parent = self._load_parent_scheme(cur, parent_urn_str, owner, sample, memo)
        if parent is None:
            return
        _memo_items(parent, owner, item_urns, memo)

    def _resolve_top_urns(
        self,
        cur: duckdb.DuckDBPyConnection,
        top_urns: list[SdmxUrn[object]],
        memo: dict[str, object],
    ) -> None:
        """Load each maintainable URN not already memoized, one round-trip apiece.

        Args:
            cur: Cursor to load through.
            top_urns: Maintainable-level URNs (no ``item_id``).
            memo: Resolution memo, mutated in place.
        """
        for parsed in top_urns:
            urn_str = str(parsed)
            if urn_str in memo:
                continue
            target = readers.get_artefact(cur, urn_str, lazy_conn=self.lazy_conn, refused=self.refused)
            if target is not None:
                memo[urn_str] = target

    def _parent_scheme_urn(self, parsed: SdmxUrn[object]) -> str | None:
        """The parent scheme URN string for an item-level URN, or None.

        A thin unpack over `_scheme_urn_for`, which does the work and holds
        the cache — see there for why there is one.
        """
        return _scheme_urn_for(parsed.artefact_class, parsed.package, parsed.agency, parsed.id, parsed.version)

    def _load_parent_scheme(
        self,
        cur: duckdb.DuckDBPyConnection,
        parent_urn_str: str,
        owner: type,
        sample: SdmxUrn[object],
        memo: dict[str, object],
    ) -> object | None:
        """Load (eager) a parent scheme for item resolution, memoized.

        Honours the version=``"latest"`` fallback that the previous
        per-ref resolver used.
        """
        # The memo is heterogeneous by construction; annotate on the way out
        # so the Any does not ride along into the caller.
        cached: object | None = memo.get(parent_urn_str)
        if cached is not None:
            return cached
        parent = readers.get_artefact(cur, parent_urn_str, eager=True, refused=self.refused)
        if parent is None and sample.version == "latest":
            row = first(
                cur.execute(
                    """
                SELECT urn FROM artefact
                WHERE artefact_type = ? AND agency_id = ? AND resource_id = ?
                """,
                    [owner.__name__, sample.agency, sample.id],
                )
            )
            if row:
                parent = readers.get_artefact(cur, row[0], eager=True, refused=self.refused)
        if parent is not None:
            memo[parent_urn_str] = parent
        return parent
