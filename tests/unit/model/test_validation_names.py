"""`model.validation` keeps every public name it had before it was split into four private modules.

The split moved the reference checks to `_references.py`, the advisories to
`_advisories.py`, what each wire format refuses to `_serialisable.py`, and the
checks two of them share to `_shared_checks.py`. `validation` re-exports the
public names, so `from sdmxlib.model.validation import check_serialisable`
reads as it did.
"""

import ast

import pytest

from sdmxlib.model import validation
from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

#: The public names of `model.validation` before the split: the 16 it defined
#: and the three it re-exports from `model.errors`.
NAMES = [
    "DEVIATIONS",
    "Deviation",
    "LossyReadError",
    "ReferenceIssue",
    "ReferenceValidationError",
    "SdmxConformanceError",
    "SdmxErrorMessage",
    "SdmxParseError",
    "ValidationError",
    "ValidationIssue",
    "check_metadata_serialisable",
    "check_serialisable",
    "check_writable",
    "metadata_set_advisories",
    "metadata_sets_advisories",
    "partial_scheme_advisories",
    "reference_issues",
    "validate",
    "validate_references",
]

PARTS = ("_advisories", "_references", "_serialisable", "_shared_checks")


def test_validation_exports_the_names_it_had() -> None:
    assert sorted(validation.__all__) == NAMES
    assert all(hasattr(validation, name) for name in NAMES)


def test_the_moved_names_are_re_exported_from_their_new_homes() -> None:
    assert validation.check_serialisable.__module__ == "sdmxlib.model._serialisable"
    assert validation.validate_references.__module__ == "sdmxlib.model._references"
    assert validation.partial_scheme_advisories.__module__ == "sdmxlib.model._advisories"
    assert validation.validate.__module__ == "sdmxlib.model.validation"


def test_no_part_imports_validation_back() -> None:
    for part in PARTS:
        tree = ast.parse((ROOT / "src" / "sdmxlib" / "model" / f"{part}.py").read_text())
        imported = {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        assert "sdmxlib.model.validation" not in imported, part
