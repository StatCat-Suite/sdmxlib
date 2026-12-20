"""`CANONICAL_FORM` 2, and an edition at form 1 beside one at form 2.

sdmxlib 0.100.0 renamed a component's ``representation`` field to
``local_representation`` and so changed the canonical text, while every
manifest still recorded form ``"1"``. Form ``"2"`` names that text. A form 1
manifest still decodes, and no check compares its fingerprints with form 2's:
each place that would gives one finding naming both forms, and `seal` carries
nothing from a form 1 manifest into a form 2 one.
"""

import json
from pathlib import Path

import msgspec
import pytest

import sdmxlib as sl
from sdmxlib.edition import (
    CANONICAL_FORM,
    MANIFEST_NAME,
    Finding,
    Manifest,
    check_edition,
    fold_overlays,
    read_manifest,
    seal,
)
from sdmxlib.storage._manifest import decode_manifest, encode_manifest
from tests.support.bundles import make_bundle, publish
from tests.unit.edition.test_edition_cut_from import _PRODUCER, FULL, URN, _product, _structures

pytestmark = pytest.mark.unit

_NEVER = "fingerprints at different forms are never compared"


def _restamp(edition: Path, form: str, **changes: object) -> Manifest:
    """Rewrite `edition`'s manifest at canonical form `form`, as an earlier sdmxlib would have sealed it."""
    manifest = msgspec.structs.replace(read_manifest(edition), canonical_form=form, **changes)
    (edition / MANIFEST_NAME).write_bytes(encode_manifest(manifest))
    return manifest


def _next(edition: Path) -> Path:
    """The next edition of `edition`'s product, unchanged and unsealed."""
    with sl.LocalRegistry.build(edition.parent, previous=edition.name) as builder:
        return builder.edition_dir


def test_the_form_is_2_and_a_sealed_manifest_records_it(tmp_path: Path) -> None:
    edition = publish(make_bundle(tmp_path / "b", 10))
    assert CANONICAL_FORM == "2"
    assert json.loads((edition / MANIFEST_NAME).read_text())["canonical_form"] == "2"


def test_a_form_1_manifest_decodes(tmp_path: Path) -> None:
    edition = publish(make_bundle(tmp_path / "b", 10))
    sealed = read_manifest(edition)
    raw: dict[str, object] = json.loads((edition / MANIFEST_NAME).read_text())
    raw["canonical_form"] = "1"

    decoded = decode_manifest(json.dumps(raw).encode(), edition / MANIFEST_NAME)

    assert decoded == msgspec.structs.replace(sealed, canonical_form="1")
    _restamp(edition, "1")
    assert read_manifest(edition).canonical_form == "1"
    with sl.LocalRegistry.edition(edition) as reg:
        assert reg.manifest == msgspec.structs.replace(sealed, canonical_form="1")


def test_an_expected_manifest_at_form_1_is_refused_and_not_compared(tmp_path: Path) -> None:
    first = publish(make_bundle(tmp_path / "b", 10))
    older = _restamp(first, "1", content_fingerprint="0" * 64)
    second = _next(first)
    seal(second, product_id="b", producer=_PRODUCER)

    findings = [f for f in check_edition(second, at="publish", expect=older).findings if f.check == "expect"]

    assert findings == [
        Finding("expect", MANIFEST_NAME, f"canonical_form 2, the expected manifest's is 1: {_NEVER}"),
    ]


def test_a_form_1_edition_is_not_recomputed_at_form_2(tmp_path: Path) -> None:
    edition = publish(make_bundle(tmp_path / "b", 10))
    _restamp(edition, "1")

    report = check_edition(edition, at="publish")

    assert [f for f in report.findings if f.check == "fingerprints"] == [
        Finding("fingerprints", MANIFEST_NAME, f"canonical_form 1, this sdmxlib computes 2: {_NEVER}"),
    ]


def test_a_structures_edition_at_form_1_is_refused_and_not_compared(tmp_path: Path) -> None:
    structures, fingerprint = _structures(tmp_path / "s")
    product = _product(tmp_path / "p", FULL.partial(["A1"]), {URN: fingerprint})
    _restamp(structures, "1")

    report = check_edition(product, at="publish", structures=structures)

    assert [(f.subject, f.detail) for f in report.findings if f.check == "partials"] == [
        (str(structures), f"canonical_form 1, this manifest's is 2: {_NEVER}"),
    ]


def test_a_partial_is_compared_with_the_structures_edition_at_its_own_form(tmp_path: Path) -> None:
    older, fingerprint = _structures(tmp_path / "old")
    _restamp(older, "1")
    current, _ = _structures(tmp_path / "new")
    product = _product(tmp_path / "p", FULL.partial(["A1"]), {URN: fingerprint})

    report = check_edition(product, at="publish", structures=(older, current))

    assert [(f.subject, f.detail) for f in report.findings if f.check == "partials"] == [
        (str(older), f"canonical_form 1, this manifest's is 2: {_NEVER}"),
    ]


def test_seal_carries_no_partial_of_from_a_form_1_manifest(tmp_path: Path) -> None:
    _, fingerprint = _structures(tmp_path / "s")
    first = _product(tmp_path / "p", FULL.partial(["A1"]), {URN: fingerprint})
    _restamp(first, "1")
    second = _next(first)

    seal(second, product_id="product", producer=_PRODUCER)

    (entry,) = (a for a in read_manifest(second).artefacts if a.urn == URN)
    assert (entry.partial, entry.partial_of) == (True, None)


def test_a_fold_carries_no_partial_of_from_a_form_1_manifest(tmp_path: Path) -> None:
    _, fingerprint = _structures(tmp_path / "s")
    first = _product(tmp_path / "p", FULL.partial(["A1"]), {URN: fingerprint})
    _restamp(first, "1")

    folded = fold_overlays(first, [])

    (entry,) = (a for a in folded.artefacts if a.urn == URN)
    assert (entry.partial, entry.partial_of) == (True, None)
    assert folded.canonical_form == "2"


def test_seal_carries_no_table_fingerprint_from_a_form_1_manifest(tmp_path: Path) -> None:
    """The earlier manifest's binding fingerprint is replaced with a wrong one: carried, it would show."""
    first = publish(make_bundle(tmp_path / "b", 10))
    sealed = read_manifest(first)
    (binding,) = sealed.bindings
    wrong = (msgspec.structs.replace(binding, fingerprint="0:0"),)
    for form, expected in (("2", "0:0"), ("1", binding.fingerprint)):
        _restamp(first, form, bindings=wrong)
        second = _next(first)
        (count,) = seal(second, product_id="b", producer=_PRODUCER).bindings
        assert count.fingerprint == expected, f"previous edition at form {form}"
