"""Cross-artefact reference validation: whether each reference a message makes resolves inside it.

`model.validation` re-exports the public names.
"""

from collections.abc import Iterable, Iterator, Sequence

import attrs
from attrs import frozen

from sdmxlib.model._items import spellings
from sdmxlib.model._refshape import can_reach_ref, item_fields, walk_fields
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.collections import ArtefactList, ItemList, SdmxItem
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import late_binds


@frozen
class ReferenceIssue:
    """A broken cross-artefact reference within a StructureMessage."""

    source: str
    target_urn: str
    message: str = "referenced artefact not found in message"

    def __str__(self) -> str:
        return f"BROKEN: {self.source} → {self.target_urn}"


class ReferenceValidationError(Exception):
    """Raised by ``validate_references()`` when any Ref fails to resolve.

    ``issues`` carries every broken reference in the message — not just
    the first — so a single catch surfaces the full set.
    """

    issues: list[ReferenceIssue]

    def __init__(self, issues: list[ReferenceIssue]) -> None:
        self.issues = issues
        super().__init__(self._format(issues))

    @staticmethod
    def _format(issues: list[ReferenceIssue]) -> str:
        n = len(issues)
        head_count = 5
        head = "\n".join(f"  {i}" for i in issues[:head_count])
        suffix = f"\n  ... and {n - head_count} more" if n > head_count else ""
        plural = "" if n == 1 else "s"
        return f"{n} broken reference{plural}:\n{head}{suffix}"


# ── Cross-artefact reference validation ──────────────────────────────────────


def _collect_known_urns(artefacts: Iterable[MaintainableArtefact]) -> set[str]:
    """Every artefact URN the message carries, scheme-level and item-level.

    **Item URNs are what this adds.** This used to expand items for
    `ConceptScheme` and nothing else, so every `Code`, `Category`, `Dimension`
    and `MetadataAttribute` reference failed to resolve against a message
    plainly containing its target — and `collect_refs`, on the other side of
    the compare, walks into items correctly (#383, #392), so the two halves
    disagreed about what an item is. On a real SDMX 3.0 message the check
    reported 1,388 broken references of which **zero** were broken: a caller
    could not filter the noise, because there was no signal in it (#404).

    Which fields hold items comes from `item_fields`, which reads the
    `sdmx_package` / `sdmx_class` pair the item classes declare. A table of
    (scheme, accessor) rows here is what this had in effect, and what it cost:
    a row is a thing to forget, and the one row present was written when
    concepts were the only item anyone had needed.

    One `SdmxUrn.make` per (scheme, item class) and a string concatenation per
    item, which is the same shape — and the same reasoning —
    `storage._item_urn_prefix` uses: every item URN of one scheme shares
    everything but its `item_id`, and `SdmxUrn.__str__` builds an item URN as
    exactly ``base + "." + item_id``. `tests/unit/model/test_validation.py`'s
    `test_item_urns_cost_one_make_per_scheme_and_item_class` asserts that count
    rather than a duration.

    What it does cost is one *string* per item, and at edition scale that is
    worth stating: a 500,000-code codelist takes **215 to 229 ms** over three
    interleaved arms and holds 69 MB for the length of the call. That is the
    price of the fix rather than a regression — the arm without item expansion
    is 0.1 ms because it registers one URN and answers nothing. If a caller ever
    needs it cheaper, the lever is the key: a ``(package, agency, id, version,
    item_id)`` tuple, or an id set per scheme, neither of which renders a
    string. Both were considered and the URN string won on being the thing a
    reference actually carries.
    """
    known: set[str] = set()
    for artefact in artefacts:
        if not isinstance(artefact, MaintainableArtefact):
            continue
        try:
            urn: SdmxUrn[object] = SdmxUrn.make(
                type(artefact),
                package=artefact.sdmx_package,
                artefact_class=artefact.sdmx_class,
                agency=artefact.agency_id,
                id=artefact.id,
                version=artefact.version,
            )
        except ValueError:
            # A malformed agency or id — refused as it is built (#492), so only
            # reachable unchecked. Skipping the artefact skips its items with it.
            continue
        known.add(str(urn))
        _add_item_urns(artefact, urn, known, {})
    return known


def _item_prefix(scheme_urn: SdmxUrn[object], item_cls: type[SdmxItem]) -> str:
    """The prefix every item URN of one scheme and item class shares.

    The package comes from the *item* class, which is where SDMX puts it: an
    organisation is ``base.Agency`` whatever scheme holds it. It agrees with
    the scheme's package everywhere in the model — an `AgencyScheme` is also
    ``base`` — and reading it off the item is the declaration rather than the
    coincidence.

    Cannot raise: `SdmxUrn.make` validates only the agency and the id, and both
    are the ones the scheme URN was already built from.
    """
    base: SdmxUrn[object] = SdmxUrn.make(
        item_cls,
        package=item_cls.sdmx_package,
        artefact_class=item_cls.sdmx_class,
        agency=scheme_urn.agency,
        id=scheme_urn.id,
        version=scheme_urn.version,
    )
    return f"{base}."


def _add_item_urns(
    owner: object,
    scheme_urn: SdmxUrn[object],
    known: set[str],
    prefixes: dict[str, str],
    path: str = "",
) -> None:
    """Register the item URNs of *owner*, recursing into nested items.

    `prefixes` is keyed by item class and shared down the recursion, so a
    9,000-node category scheme costs one `SdmxUrn.make`, not 9,000.

    Two shapes, and the difference is not cosmetic. A **container** field holds
    the scheme's items and nests — `Category.categories`,
    `MetadataAttribute.children` — so its elements accumulate a dotted path. A
    **single** item field is either a component the scheme contains
    (`DataStructure.time_dimension`, which SDMX gives its own item URN and
    which no accessor column in a table could have named) or a same-scheme
    sibling pointer (`Agency.parent`, `HierarchicalCode.level`). Both belong at
    the scheme, flat, and neither nests through that field: the parent agency
    and the level are also in `agencies` and `levels`.

    A nested item is registered by its path alone — the item part SDMX gives
    its URN (``Category=AG:CS(1.0).PARENT.CHILD``). Its bare leaf id is not
    registered: it may repeat in another branch and so names no single item
    (#439), and SDMX's 2.1 ``<Ref>`` carries the path too (``@id`` is a
    ``NestedIDType``). Every real registry swept writes the path.
    """
    for name, item_cls in item_fields(type(owner)):
        value: object = getattr(owner, name, None)
        if value is None:
            continue
        prefix = prefixes.get(item_cls.sdmx_class)
        if prefix is None:
            prefix = _item_prefix(scheme_urn, item_cls)
            prefixes[item_cls.sdmx_class] = prefix
        if isinstance(value, (ItemList, ArtefactList, list, tuple)):
            for item in value:
                _add_nested_item(item, prefix, scheme_urn, known, prefixes, path)
        elif (single_id := _item_id(value)) is not None:
            known.add(prefix + single_id)


def _add_nested_item(
    item: object,
    prefix: str,
    scheme_urn: SdmxUrn[object],
    known: set[str],
    prefixes: dict[str, str],
    path: str,
) -> None:
    """One element of an item container, by path, then its children."""
    item_id = _item_id(item)
    if item_id is None:
        return
    nested = f"{path}.{item_id}" if path else item_id
    known.add(prefix + nested)
    _add_item_urns(item, scheme_urn, known, prefixes, nested)


def _item_id(item: object) -> str | None:
    """An item's id, or None when it has none to register."""
    item_id: object = getattr(item, "id", None)
    return item_id if isinstance(item_id, str) and item_id else None


def _versions_present(artefacts: Iterable[MaintainableArtefact]) -> dict[tuple[str, str, str], tuple[str, ...]]:
    """`(package, agency, id)` → the versions of it the message carries.

    What a version-less reference needs. SDMX writes "no version" for *latest*,
    and this check registers an artefact under the version it has — so a
    dataflow pointing at ``DataStructure=AG:DSD1`` read as broken while the DSD
    sat in the same message at 1.0.0. The readers' own resolution index has
    always registered both spellings (`_common.index_artefact`); this one
    registered neither alias, and the symptom was indistinguishable from #404's
    (a target plainly present, reported missing).

    Keyed by the *maintainable's* package, which is also an item URN's package:
    SDMX puts a scheme and its items in one package throughout — `Code` and
    `Codelist` are both ``codelist``, `Agency` and `AgencyScheme` both ``base``.
    """
    found: dict[tuple[str, str, str], list[str]] = {}
    for artefact in artefacts:
        if not isinstance(artefact, MaintainableArtefact):
            continue
        found.setdefault((artefact.sdmx_package, artefact.agency_id, artefact.id), []).append(artefact.version)
    return {key: tuple(versions) for key, versions in found.items()}


def _resolves(urn: SdmxUrn[object], known: set[str], versions: dict[tuple[str, str, str], tuple[str, ...]]) -> bool:
    """Whether *urn* names something the message contains, under any spelling.

    Exact match first, which is what nearly every reference gets and costs one
    set lookup — `SdmxUrn.__str__` is cached on the frozen URN, so even that
    string is already built. The alternates are computed only for a reference
    that just failed, so tolerating a spelling costs nothing per item and
    nothing per resolving reference.
    """
    if str(urn) in known:
        return True
    return any(str(alternate) in known for alternate in _alternate_spellings(urn, versions))


def _alternate_spellings(
    urn: SdmxUrn[object],
    versions: dict[tuple[str, str, str], tuple[str, ...]],
) -> Iterator[SdmxUrn[object]]:
    """The other URNs that would name the same artefact, excluding *urn* itself.

    Two axes, and they compose: the class spellings SDMX changed between
    versions (`_items.CLASS_ALIAS_GROUPS`) and, for a version-less reference,
    each version of that artefact the message actually carries; for a
    late-bound one (`1.0+.0`), each version it binds to (`version.late_binds`).
    A reference naming an explicit version is left alone — a different version
    is a different artefact, not a different spelling of this one.
    """
    present = versions.get((urn.package, urn.agency, urn.id), ())
    if urn.is_latest:
        resolved_versions = present
    else:
        resolved_versions = tuple(version for version in present if late_binds(urn.version, version))
    for artefact_class in spellings(urn.artefact_class):
        for version in (urn.version, *resolved_versions):
            if artefact_class == urn.artefact_class and version == urn.version:
                continue
            yield attrs.evolve(urn, artefact_class=artefact_class, version=version)


def collect_refs(artefact: object, prefix: str) -> list[tuple[str, Ref[object]]]:
    """Every `(path, ref)` this artefact reaches, however deeply nested.

    **The descent comes from the class, not from a list here (#148).** This
    used to read the artefact's own `Ref`-typed fields and then hand-descend
    into `DataStructure` components and `Hierarchy` codes, which meant a `Ref`
    anywhere else was invisible — and `validate_references` documents itself as
    a *closed-world* check, so a ref it cannot see is a ref it silently passes.

    Measured before the change: a dangling concept ref on a
    `MetadataAttribute` was missed whether nested or top-level, and so was
    `Metadataflow.targets`, because a `Ref` in a plain list is in neither
    hand-listed type. Six model fields are bare `list`/`tuple` of `Ref` and
    every one of them was unreachable.

    `walk_fields` is the same per-class shape `local._resolution.RefResolution._collect_refs`
    and `in_memory_registry._walk_refs` already resolve and intern by (#376),
    so this stops being the odd one out. It is conservative where it cannot
    read a declaration, which costs a wasted `getattr` and never a missed ref.

    The three walkers stay separate deliberately. They want different things
    at each ref — collect, intern, record a path — and two of them are the hot
    path #376 cut from 52% of an eager read, so a shared path-building
    generator would deoptimise them to spare this one its ten lines.
    """
    results: list[tuple[str, Ref[object]]] = []
    _walk_refs_into(artefact, prefix, results, set())
    return results


def element_path(path: str, item: object, index: int) -> str:
    """One element's path — by id where it has one, by position otherwise.

    An error naming `attributes[REF_AREA]` is worth more than `attributes[3]`,
    and a bare `Ref` in a list has no id of its own — `Ref.id` is a property
    reading the URN, so this costs no resolution.
    """
    label: object = getattr(item, "id", None)
    return f"{path}[{label if isinstance(label, str) else index}]"


def _walk_refs_into(
    obj: object,
    prefix: str,
    results: list[tuple[str, Ref[object]]],
    seen: set[int],
) -> None:
    """Recursive half of `collect_refs`, accumulating into `results`.

    `seen` is by `id()` and per call, mirroring the walkers this now matches:
    the model is a graph — a `Level` is shared by every node at that level —
    so without it a wide hierarchy reports the same ref once per referrer.
    """
    cls = type(obj)
    if isinstance(obj, type) or not can_reach_ref(cls):
        return
    oid = id(obj)
    if oid in seen:
        return
    seen.add(oid)

    for name in walk_fields(cls):
        value: object = getattr(obj, name, None)
        if value is None:
            continue
        path = f"{prefix}.{name}"
        if isinstance(value, Ref):
            results.append((path, value))
        elif isinstance(value, (ItemList, ArtefactList, list, tuple)):
            _walk_elements(value, path, results, seen)
        elif attrs.has(type(value)):
            _walk_refs_into(value, path, results, seen)


def _walk_elements(
    items: Iterable[object],
    path: str,
    results: list[tuple[str, Ref[object]]],
    seen: set[int],
) -> None:
    """One collection field's elements.

    **Both guards come before the path is built**, and that is the whole cost
    of this loop on a large scheme. A codelist's `codes` is walked now where
    the hand-listed descent skipped it entirely, and `can_reach_ref(Code)` is
    False — so each of 579,951 elements must cost a cached class lookup rather
    than an f-string and a `getattr`.

    Three arms measured back to back on an idle machine, since this project
    has been burned by wall-clock A/B under load before (#385):

    | | 10k codes | 100k codes | 50-dim DSD |
    | --- | --- | --- | --- |
    | the hand-listed walk | 0.0 ms | 0.0 ms | 26.3 us |
    | path built first | 1.0 ms | 10.7 ms | 36.2 us |
    | **guards first** | 0.4 ms | **4.3 ms** | 34.8 us |

    The old walk is 0 ms on a codelist because it never looked at one — that
    column is the price of the fix, not a regression against a working
    baseline. The DSD column is a real ~30% on a shape it did cover, which
    buys correctness on every shape it did not.
    """
    for index, item in enumerate(items):
        if isinstance(item, Ref):
            results.append((element_path(path, item, index), item))
        elif can_reach_ref(type(item)) and not isinstance(item, type):
            _walk_refs_into(item, element_path(path, item, index), results, seen)


def validate_references(msg: StructureMessage) -> None:
    """Check that all Refs within a message resolve to artefacts in that message.

    This is a closed-world check — every outgoing Ref must point to a URN
    of an artefact also present in the message. Partial editions (e.g. a
    dataflow without its DSD) will fail and must use ref-resolution
    against a richer registry instead.

    An **item** reference resolves against the items of a scheme in the
    message: a `HierarchicalCode` pointing at a `Code`, a `Categorisation` at a
    `Category`, a `HierarchyAssociation` at the `Dimension` it organises. Three
    spellings of the same target are accepted, because all three are written in
    practice — a nested item by dotted path or by leaf id, a component under
    either the 2.1 or the 3.0 class name, and any artefact with its version
    omitted, which SDMX reads as *latest*.

    Raises:
        ReferenceValidationError: If any Ref fails to resolve.
            ``error.issues`` carries the full accumulated list.
    """
    issues = reference_issues(msg.all_artefacts())
    if issues:
        raise ReferenceValidationError(issues)


def reference_issues(
    artefacts: Sequence[MaintainableArtefact], also: Iterable[MaintainableArtefact] = ()
) -> list[ReferenceIssue]:
    """Every reference in `artefacts`, and in `also`, that resolves to nothing in `artefacts`.

    `validate_references` over a collection rather than a message, and without
    the raise. ``also`` holds artefacts whose references are checked without
    being targets themselves: an edition's metadata sets, which a
    `StructureMessage` has no slot for, but whose metadataflows and targets
    must be in the store (GH-67).

    Args:
        artefacts: What references may resolve to, each checked too.
        also: More artefacts to check, which nothing resolves to.

    Returns:
        One issue per reference that resolves to nothing, in artefact order.
    """
    known = _collect_known_urns(artefacts)
    versions = _versions_present(artefacts)
    issues: list[ReferenceIssue] = []

    for artefact in [*artefacts, *also]:
        cls_name = type(artefact).__name__
        artefact_id: object = getattr(artefact, "id", "?")
        prefix = f"{cls_name}:{artefact_id}"
        for path, ref in collect_refs(artefact, prefix):
            if not _resolves(ref.urn, known, versions):
                issues.append(ReferenceIssue(source=path, target_urn=str(ref.urn)))
    return issues
