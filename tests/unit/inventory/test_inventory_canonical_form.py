"""A leaf entry's ``canonical_form``: the form its fingerprints hash, copied from its manifest.

The sharded catalog spec's §6.3 defines it as an optional 1.x field. An entry
without it reads with it unset, and its form is read from its manifest.
"""

from pathlib import Path

import jsonschema
import msgspec
import pytest

from sdmxlib.edition import CANONICAL_FORM
from sdmxlib.inventory import (
    Leaf,
    LiveInventory,
    decode_leaf,
    encode,
    local_fetch,
    record,
    reinstate,
    release,
    retire,
    rollback,
    routing_fields,
    schema,
    verify_entry,
)
from sdmxlib.storage._manifest import Manifest
from tests.support.inventory import NOW, PRODUCER, write_version

pytestmark = pytest.mark.unit

_SCHEMA = "2.55"
_A, _B = (f"01a18e00-0000-7000-8000-00000000000{n}" for n in range(1, 3))


def _manifest(canonical_form: str) -> Manifest:
    return Manifest(
        format_version="3.0",
        product_id="p",
        edition_id=_A,
        previous=None,
        created_at=NOW,
        producer=PRODUCER,
        sdmxlib_version="0",
        schema_version=_SCHEMA,
        duckdb_version="v1",
        duckdb_storage_version=1,
        ducklake_version=None,
        ducklake_spec_version=None,
        data_path="../data/",
        files=(),
        bindings=(),
        artefacts=(),
        canonical_form=canonical_form,
    )


def _recorded(
    leaf: Leaf | None, edition: str, previous: str | None, *, form: str | None, embargo: bool = False
) -> Leaf:
    return record(
        leaf,
        product_id="p",
        kind="data",
        lifecycle="revisable",
        edition_id=edition,
        previous=previous,
        manifest_sha256="0" * 64,
        schema_version=_SCHEMA,
        embargo=embargo,
        now=NOW,
        release_at=NOW if embargo else None,
        canonical_form=form,
    )


class _Document(msgspec.Struct, kw_only=True):
    """A leaf document with its entries as plain JSON objects, to read or break a key."""

    format_version: str
    product_id: str
    kind: str
    lifecycle: str
    editions: list[dict[str, object]]


_DOCUMENT = msgspec.json.Decoder(_Document)
_OBJECT = msgspec.json.Decoder(dict[str, object])


def _document(leaf: Leaf) -> _Document:
    return _DOCUMENT.decode(encode(leaf))


def _leaf_schema() -> dict[str, object]:
    return _OBJECT.decode(schema("leaf"))


def _plain(document: _Document) -> dict[str, object]:
    return _OBJECT.decode(msgspec.json.encode(document))


def test_a_new_entry_records_its_manifests_canonical_form() -> None:
    for form in (CANONICAL_FORM, "1"):
        fields = routing_fields(_manifest(form))
        assert fields.canonical_form == form
        leaf = _recorded(None, _A, None, form=fields.canonical_form)
        assert leaf.editions[0].canonical_form == form
        assert _document(leaf).editions[0]["canonical_form"] == form


def test_an_entry_recorded_without_it_writes_no_key_and_reads_it_unset() -> None:
    leaf = _recorded(None, _A, None, form=None)
    assert "canonical_form" not in _document(leaf).editions[0]
    assert decode_leaf(encode(leaf)).editions[0].canonical_form is msgspec.UNSET


def test_a_leaf_written_before_the_field_still_reads() -> None:
    """A leaf as an earlier sdmxlib wrote it, with no ``canonical_form`` key, decodes with it unset."""
    document = _document(_recorded(None, _A, None, form=CANONICAL_FORM))
    del document.editions[0]["canonical_form"]
    entry = decode_leaf(msgspec.json.encode(document)).editions[0]
    assert entry.canonical_form is msgspec.UNSET


def test_the_field_round_trips_and_meets_the_leaf_schema() -> None:
    leaf = _recorded(_recorded(None, _A, None, form=None), _B, _A, form=CANONICAL_FORM)
    assert decode_leaf(encode(leaf)) == leaf
    document = _document(leaf)
    assert [e.get("canonical_form") for e in document.editions] == [None, CANONICAL_FORM]
    jsonschema.validate(_plain(document), _leaf_schema())


def test_the_leaf_schema_refuses_a_canonical_form_that_is_not_a_string() -> None:
    document = _document(_recorded(None, _A, None, form=CANONICAL_FORM))
    document.editions[0]["canonical_form"] = 2
    with pytest.raises(jsonschema.ValidationError, match="is not of type 'string'"):
        jsonschema.validate(_plain(document), _leaf_schema())


def test_every_transition_carries_the_canonical_form() -> None:
    """Release, supersede, rollback and reinstate keep an entry's ``canonical_form`` (spec §6.4)."""
    first = _recorded(None, _A, None, form="1")
    second = release(_recorded(first, _B, _A, form=CANONICAL_FORM, embargo=True), _B, now=NOW)
    back = rollback(second, schema_version=_SCHEMA, if_live=_B, now=NOW)
    for leaf in (second, back):
        assert [e.canonical_form for e in leaf.editions] == ["1", CANONICAL_FORM]
    kept, stones = retire(second, [_A], now=NOW)
    reinstated, _ = reinstate(
        kept,
        stones,
        edition_id=_A,
        previous=None,
        manifest_sha256="0" * 64,
        schema_version=_SCHEMA,
        now=NOW,
        canonical_form="1",
    )
    assert [e.canonical_form for e in reinstated.editions] == ["1", CANONICAL_FORM]


def test_the_live_view_carries_the_canonical_form_or_none(tmp_path: Path) -> None:
    write_version(
        tmp_path,
        {
            "p": _recorded(None, _A, None, form=CANONICAL_FORM),
            "q": msgspec.structs.replace(_recorded(None, _A, None, form=None), product_id="q"),
        },
    )
    view = LiveInventory(local_fetch(tmp_path), schema_version=_SCHEMA).refresh()
    assert view.head("p").canonical_form == CANONICAL_FORM
    assert view.head("q").canonical_form is None


def test_verify_entry_checks_a_filled_canonical_form_against_the_manifest() -> None:
    entry = _recorded(None, _A, None, form=CANONICAL_FORM).editions[0]
    assert verify_entry(entry, _manifest(CANONICAL_FORM)) == []
    assert verify_entry(_recorded(None, _A, None, form=None).editions[0], _manifest("1")) == []
    found = verify_entry(entry, _manifest("1"))
    assert found == [f"p's {_A}: canonical_form {CANONICAL_FORM} is not its manifest's 1"]
