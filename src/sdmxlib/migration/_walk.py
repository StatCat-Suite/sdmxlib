"""A walk over an artefact's fields at every depth, for the rules that read a field wherever it appears.

`fields` yields each public field with the path to its owner, entering item
lists and tuples by id, or by index for a member with none. The paths read as `sl.diff`'s once the indexes are
dropped, so a rule's `Change.path` names what `sl.diff` reports.
"""

from collections.abc import Iterator, Sequence
from typing import TypeIs

import attrs

from sdmxlib.model.annotations import Annotations
from sdmxlib.model.collections import ItemList
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.ref import Ref
from sdmxlib.model.urn import SdmxUrn


def _is_attrs(value: object) -> TypeIs[attrs.AttrsInstance]:
    """`attrs.has(type(value))`, narrowing `value` rather than the discarded `type(value)`."""
    return not isinstance(value, type) and attrs.has(type(value))


def fields(value: object, path: str) -> Iterator[tuple[str, str, object]]:
    """Each public field of *value* and of what it holds, depth first, with the path to its owner.

    A reference, a URN and a string are leaves; an item list's items and a
    tuple's members are entered by id where they have one, as ``codes[X]``,
    and by index otherwise.
    """
    if not _is_attrs(value) or _is_leaf(value):
        return
    for field in attrs.fields(type(value)):
        if field.name.startswith("_"):
            continue
        member: object = getattr(value, field.name)
        yield path, field.name, member
        where = f"{path}.{field.name}"
        items = _members(member)
        if items is None:
            yield from fields(member, where)
            continue
        for index, item in enumerate(items):
            yield from fields(item, f"{where}[{_key(item, index)}]")


def _key(item: object, index: int) -> str:
    """*item*'s id, or *index* for one with none."""
    id_: object = getattr(item, "id", None)
    return id_ if isinstance(id_, str) else str(index)


def _is_leaf(value: object) -> bool:
    """Whether the walk stops at *value*: a reference, a URN, a text, or the annotations `_field` reads."""
    return isinstance(value, (Ref, SdmxUrn, InternationalString, Annotations))


def _members(value: object) -> Sequence[object] | None:
    """The members of an item list or a tuple, or None for anything else."""
    if isinstance(value, ItemList):
        return list(value)
    if isinstance(value, tuple):
        return value
    return None
