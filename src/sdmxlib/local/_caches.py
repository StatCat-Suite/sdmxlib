"""The caches a `LocalRegistry` read resolves references through.

`FIFOCache` is the registry's bounded cross-call resolver cache, weighed in
items (`weigh`); `CallScopedMemo` layers one read's entries over it; and
`MemoResolver` is what each `Ref` that read builds finds its target in.
"""

import threading
from typing import Final, Protocol, override

from sdmxlib.model.collections import ItemList
from sdmxlib.model.ref import UnresolvedRef
from sdmxlib.model.urn import SdmxUrn


class Closable(Protocol):
    """A registry `MemoResolver` reads for, as far as it asks: whether it is closed."""

    @property
    def closed(self) -> bool:
        """Whether the registry is closed."""
        ...


#: Items the resolver cache may hold across calls, and the reason for it.
#:
#: **Items, not entries.** The bound used to be 256 *entries*, which said
#: nothing about memory because entries differ in size by four orders of
#: magnitude: on the 2021 Census Profile edition the five largest artefacts total ~4.4 GB and
#: occupy 5 of 256 slots, so a service could sit on 4.4 GB while its counter
#: read 2% full. `docs/design/caching.md` requires a runtime cache to be
#: bounded, and that satisfied it on paper only (#386).
#:
#: **What an item weighs**, measured on the 2021 Census Profile edition with `tracemalloc`, in
#: one process so a one-time 4.4 MB warm-up is not charged to each artefact:
#:
#: | artefact | items | retained | bytes/item |
#: | --- | --- | --- | --- |
#: | `CL_GEOGRAPHY` (`Codelist`) | 579,951 | 404.5 MB | **731** |
#: | `H_CP_GEO_FED2023` (`Hierarchy`) | 499,143 | 913.1 MB | 1,918 |
#: | `H_CP_GEO_ADMINISTRATIVE` | 63,404 | 130.6 MB | 2,061 |
#: | `H_CP_GEO_FSA` | 1,660 | 3.3 MB | ~2,000 |
#: | `H_CP_GEO_HCCSS` | 28 | 0.07 MB | — |
#: | `DF_CP_2021` (`Dataflow`) | 0 | 0.08 MB | — |
#:
#: So the cost is linear in items *within* a class and the spread *across*
#: classes is 2.9x, not 10,000x — which is what makes an item count a fair
#: weigher where an entry count was not.
#:
#: **1,000,000 items is therefore 0.7 GB of codes to 2.0 GB of nodes.** It
#: holds either of that edition's two largest artefacts outright — the codelist
#: at 0.40 GB or the largest hierarchy at 0.91 GB — but not both at once. A
#: consumer who needs both raises it; the point of the number is that raising
#: it is now a memory decision someone can make.
DEFAULT_RESOLVE_CACHE_ITEMS = 1_000_000


#: What an artefact retaining no items still weighs.
#:
#: Measured above: a zero-item artefact retains 0.00-0.08 MB, which is roughly
#: what 64 items weigh at ~1 KB each. A pure weigher would call these free and
#: lose the one thing an entry count was good at — bounding a flood of small
#: artefacts. At this floor, filling the default budget with nothing but empty
#: artefacts costs ~15,600 entries and ~1 GB, which is the budget behaving as
#: written.
#:
#: It is also what a *lazy* artefact weighs, and correctly so: `LazyCodelist`
#: holds a URN and a connection, not 579,951 codes.
ITEM_FLOOR = 64


#: Attributes that hold an artefact's items, most-populous first.
#:
#: Probed in order and the first `ItemList` or `tuple` wins — a tuple because
#: that is what `Hierarchy.codes` is since a node id stopped naming one node
#: (#439). Exact-type rather than `isinstance`, which is what keeps a lazy
#: artefact off this path: a
#: `LazyCodelist.codes` is a `Query`, and asking it for a length would run SQL
#: — a weigher that queries the database on every insert is not a weigher.
#:
#: `Hierarchy.codes` is the *flat* index over every node, not `tree`, which
#: holds only the roots. The two are the same objects (#383), so counting both
#: would double, and counting `tree` alone would weigh a 499,143-node
#: hierarchy as 1.
#:
#: `tests/unit/local/test_resolver_cache_weight.py` fails when a model class grows an
#: `ItemList` field this list does not reach, so a new scheme type cannot go
#: quietly unweighed.
ITEM_ATTRS: Final = (
    "codes",
    "concepts",
    "categories",
    "agencies",
    "providers",
    "consumers",
    "organisation_units",
    "dimensions",
    "attributes",
    "items",
)


def weigh(value: object) -> int:
    """What one cache entry counts against the bound, in items.

    O(1): a length of an already-built `ItemList`, never a traversal and never
    a query. `docs/design/caching.md` asks that a cache not pay to know its own
    size, and an estimate in bytes would cost a walk of the whole graph on
    every insert.

    Returns:
        The item count, never below `ITEM_FLOOR`.
    """
    for attr in ITEM_ATTRS:
        items: object = getattr(value, attr, None)
        # `type(...) is` rather than `isinstance`: a subclass could be lazy,
        # and the point of the check is "already in memory", not "list-like".
        if type(items) is ItemList or type(items) is tuple:
            return max(len(items), ITEM_FLOOR)
    return ITEM_FLOOR


class FIFOCache(dict[str, object]):
    """Bounded resolver cache. FIFO eviction, lock-free reads.

    Subclasses `dict` (not ``OrderedDict``) so that ``get`` /
    ``__contains__`` / ``__getitem__`` are plain dict ops — GIL-atomic
    in CPython and safe for multiple concurrent reader threads with no
    locking. Mutations (insert, evict, clear) hold a per-instance
    `Lock`.

    Eviction is FIFO (insertion order) rather than LRU. FIFO is a
    deliberate choice over LRU here: tracking recency would require
    mutating the cache on every hit, which would force every cache hit
    onto the lock and serialise reader threads. At realistic working-set
    sizes for SDMX parent-scheme reuse, the hit-rate difference between
    FIFO and LRU is small; the lock-free read path is more valuable.
    Documented as a known trade-off in ``docs/design/concurrency.md`` — revisit
    if ``resolve_cache_info()`` ever shows poor hit rates against a
    working set that should otherwise fit.

    ``maxitems == 0`` disables caching — inserts are silently dropped.

    **Bounded in items, not entries (#386).** See `DEFAULT_RESOLVE_CACHE_ITEMS`
    for what an item weighs and why an entry count was not a bound at all. The
    running total is maintained under the same lock the insert and eviction
    already held, so reads stay lock-free — the property this class exists for
    — and the concurrency design is unchanged.

    **An entry heavier than the whole bound is refused, not admitted.**
    Caffeine and Guava admit such an entry and let the eviction loop remove it
    again; the cost of that here is that inserting one 3 M-node hierarchy would
    first evict everything else on its way to evicting itself, so a single
    over-budget read empties the cache. Refusing keeps the resident weight
    under the bound at every instant and keeps a giant from displacing the
    working set it cannot join. `refused` counts them, so a consumer asking
    "why does this never cache" has somewhere to look.

    Hit/miss counters are best-effort under concurrency: lockless ``+=``
    on the counter ints races, so under contention the reported numbers
    may slightly under-count. They remain useful as a diagnostic.
    """

    def __init__(self, maxitems: int) -> None:
        super().__init__()
        if maxitems < 0:
            msg = f"resolve_cache_items must be >= 0, got {maxitems}"
            raise ValueError(msg)
        self.maxitems = maxitems
        self.hits = 0
        self.misses = 0
        self.refused = 0
        #: Weight per resident key, so eviction can subtract without re-weighing
        #: a value whose item count may have been mutated since it was stored.
        self._weights: dict[str, int] = {}
        self._weight = 0
        self._lock = threading.Lock()

    @property
    def weight(self) -> int:
        """Items currently resident. Never above `maxitems`."""
        return self._weight

    @override
    def __setitem__(self, key: str, value: object) -> None:
        if self.maxitems == 0:
            return
        weight = weigh(value)
        if weight > self.maxitems:
            # Weighed before the lock: an entry that cannot be admitted needs
            # no exclusion, and the counter is best-effort like hits/misses.
            self.refused += 1
            return
        with self._lock:
            # Replacing a resident key: drop its old weight rather than adding
            # to it, or a re-resolved artefact would inflate the total until
            # eviction emptied a cache that was never over its bound.
            self._weight -= self._weights.get(key, 0)
            super().__setitem__(key, value)
            self._weights[key] = weight
            self._weight += weight
            # Evict insertion-oldest entries past the cap. ``next(iter(self))``
            # is the first-inserted key for plain dicts in Python 3.7+. The
            # entry just inserted cannot be evicted here: it is the newest, and
            # it fits on its own or it was refused above.
            while self._weight > self.maxitems:
                oldest = next(iter(self))
                self._weight -= self._weights.pop(oldest)
                super().__delitem__(oldest)

    @override
    def get(self, key: str, default: object = None) -> object:
        # Lock-free read: plain dict ``__contains__`` / ``__getitem__``
        # are GIL-atomic in CPython. The counter increments race under
        # concurrency — accepted (see class docstring).
        if super().__contains__(key):
            self.hits += 1
            return super().__getitem__(key)
        self.misses += 1
        return default

    @override
    def clear(self) -> None:
        with self._lock:
            super().clear()
            self._weights.clear()
            self._weight = 0

    def reset_stats(self) -> None:
        self.hits = 0
        self.misses = 0
        self.refused = 0


class CallScopedMemo(dict[str, object]):
    """Per-call resolver memo layered over the persistent FIFO cache.

    Two reasons for the overlay rather than passing the cache directly:

    1. **Correctness under tight cache sizes (incl. ``maxitems=0``).** The
       resolver writes URN→target during one phase and reads them back in
       a later phase of the same call. If those writes went straight to
       the cache, an entry could be evicted before the read — leaving Refs
       unresolved for callers using a small (or disabled) cache. The
       overlay holds in-flight entries in an unbounded per-call dict so
       single-call resolution is independent of cache size.
    2. **Promote-on-success.** Entries written during the call enter the
       persistent cache only at the end of the call, via `promote`.
       That keeps partial-failure semantics clean: if a call raises
       midway, the persistent cache is unchanged.
    """

    def __init__(self, cache: FIFOCache) -> None:
        super().__init__()
        self._cache = cache
        self._local_only: set[str] = set()

    def set_local(self, key: str, value: object) -> None:
        """Remember for this call only — never promoted to the persistent cache.

        Scheme *items* go here. They are wanted for the rest of the call, and
        they must not enter the shared cache, because there are hundreds of
        thousands of them and it holds 256 entries.

        Measured before this existed: reading a 1,660-node hierarchy left the
        cache holding 256 `Code` entries and **no `Codelist`** — the parent
        scheme it had just loaded was evicted by the items it had just
        resolved. So the caching that `docs/design/performance.md` §Layer 3
        describes was being defeated by its own item memoisation for any
        artefact with more than 256 items, and every later eager read paid full
        price again. The items were near-useless in the cache regardless: a
        different hierarchy wants different codes (#378).
        """
        self[key] = value
        self._local_only.add(key)

    @override
    def __contains__(self, key: object) -> bool:
        return super().__contains__(key) or self._cache.__contains__(key)

    @override
    def get(self, key: str, default: object = None) -> object:
        if super().__contains__(key):
            return super().__getitem__(key)
        return self._cache.get(key, default)

    def promote(self) -> None:
        """Copy this call's resolved entries into the persistent cache.

        Entries recorded through `set_local` are skipped — see its docstring.
        """
        for k, v in self.items():
            if k not in self._local_only:
                self._cache[k] = v


class MemoResolver:
    """What a `Ref` a store read builds finds its target in: that read's memo (#492).

    The memo holds what the read loaded, items included, over the registry's
    shared cache, so a lookup is a dict hit — `get` would rebuild the target
    from DuckDB, 1.4 to 2.5 ms each. Once the registry is closed a lookup raises,
    rather than hand out an artefact whose lazy parts can no longer read.
    """

    __slots__ = ("_memo", "_registry")

    def __init__(self, registry: Closable, memo: CallScopedMemo) -> None:
        self._registry = registry
        self._memo = memo

    def lookup(self, urn: SdmxUrn[object], /) -> object | None:
        """What the read that bound the `Ref` loaded for *urn*, or None.

        Raises:
            UnresolvedRef: If the registry is closed.
        """
        if self._registry.closed:
            raise UnresolvedRef(urn, f"{urn} cannot be resolved: {self._registry!r} is closed")
        return self._memo.get(str(urn))
