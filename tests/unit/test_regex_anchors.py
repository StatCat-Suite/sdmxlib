"""Every validating regex in `src/` ends in \\Z (GH-529).

In Python's `re`, `$` matches at the end of the string and also before a final
newline, so `re.match(r"^1\\.0$", "1.0\\n")` matches. A regex that judges a
whole value ends in \\Z instead. The inventory below finds every string
constant in `src/` that ends in an unescaped `$`; each one left has a reason.
"""

import ast
import importlib
import json
import re
from importlib import resources

import msgspec
import pytest

from sdmxlib.formats.sdmx_csv.reader import parse_dataflow_id
from sdmxlib.inventory._format import Sha256
from sdmxlib.migration import _fmr_stability
from sdmxlib.model.rewrite import strip_leading_zeros
from tests.support.regular import difference, language
from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

_SRC = ROOT / "src"

#: The strings in `src/` that end in `$` and stay that way, with the reason.
_KEPT = {
    # The catalog's format_version rule exists only in the JSON Schema, where
    # ECMAScript's `$` matches at the end of the string alone.
    ("sdmxlib/inventory/_format.py", r"^2\.[0-9]+$"),
    # The `$` `_ecmascript` writes into the schemas in place of \Z.
    ("sdmxlib/inventory/_format.py", "$"),
    # Matched with `search` for a version suffix in a reported name.
    ("sdmxlib/edition/_remote.py", r"-\d+$"),
    # Runs in DuckDB, whose RE2 `$` matches at the end of the text alone.
    (
        "sdmxlib/storage/_references.py",
        r"^urn:sdmx:org\.sdmx\.infomodel\.([^.]+)\.([^=]+)=([^:]+):([^.(]+)(?:\(([^)]+)\))?(?:\.(.+))?$",
    ),
    # Message text and a token, not regexes.
    ("sdmxlib/query/raw.py", " has a $"),
    ("sdmxlib/query/raw.py", "$"),
}


def _dollar_ended(source: str) -> set[str]:
    """The string constants in *source* that end in an unescaped `$`."""
    return {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.endswith("$")
        and not node.value.endswith("\\$")
    }


def test_only_the_kept_strings_end_in_dollar() -> None:
    found = {
        (str(path.relative_to(_SRC)), value)
        for path in sorted(_SRC.rglob("*.py"))
        for value in _dollar_ended(path.read_text(encoding="utf-8"))
    }
    assert found == _KEPT


def test_the_inventory_finds_a_dollar_ended_regex() -> None:
    """The guard reports only what `_KEPT` lists, so feed it two more."""
    source = '_X = re.compile(r"^[a-z]+$")\nmsg = "costs $"\nok = r"^a\\Z"\nescaped = r"a\\$"'
    assert _dollar_ended(source) == {"^[a-z]+$", "costs $"}


#: A regex, a value it takes, and the value with a final newline.
_ANCHORED = [
    ("sdmxlib.edition._write", "_TAG", "A:DSD(1.0)"),
    ("sdmxlib.formats.sdmx_csv.reader", "_DATAFLOW_RE", "A:DF(1.0)"),
    ("sdmxlib.formats.sdmx_json._data_common", "_FREQ_MULTIPLE", "A5"),
    ("sdmxlib.formats.sdmx_json._data_common", "_ISO_DURATION", "P1Y"),
    ("sdmxlib.local.engine", "_MEMORY", "4GB"),
    ("sdmxlib.local.object_store", "_IDENTIFIER", "my_secret"),
    ("sdmxlib.migration._fmr", "_LEGACY", "1.0"),
    ("sdmxlib.migration._versions", "_LEGACY", "1.0"),
    ("sdmxlib.migration._fmr_stability", "_SEMANTIC", "1.0.0-draft"),
    ("sdmxlib.migration._fmr_stability", "_LEGACY", "1.0"),
    ("sdmxlib.model.rewrite", "_LEADING_ZEROS", "01.0"),
    ("sdmxlib.model.urn", "_URN_RE", "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=A:CL(1.0)"),
    ("sdmxlib.model.urn", "_ITEM_ID_RE", "A.B"),
    ("sdmxlib.model.version", "_FINAL", "1.0.0"),
    ("sdmxlib.model.version", "_STABLE", "1.0"),
    ("sdmxlib.model.version", "_VERSION", "1.0"),
    ("sdmxlib.inventory._format", "_SHA256", "a" * 64),
    ("sdmxlib.inventory._format", "_SEGMENT_PATH", f"history/1/{'0' * 12}-{'0' * 12}-{'0' * 36}.jsonl"),
    ("sdmxlib.inventory._format", "_MAJOR_1", "1.2"),
]


@pytest.mark.parametrize(("module", "name", "value"), _ANCHORED, ids=[f"{m}.{n}" for m, n, _ in _ANCHORED])
def test_a_regex_takes_its_value_and_refuses_it_with_a_final_newline(module: str, name: str, value: str) -> None:
    found: object = getattr(importlib.import_module(module), name)
    pattern = found if isinstance(found, re.Pattern) else re.compile(str(found))
    assert pattern.search(value)
    assert pattern.search(value + "\n") is None


# ── through the functions that use them ───────────────────────────────────


def test_a_dataflow_value_with_a_final_newline_is_refused() -> None:
    assert parse_dataflow_id("A:DF(1.0)") == ("A", "DF", "1.0")
    with pytest.raises(ValueError, match="Cannot parse DATAFLOW value"):
        parse_dataflow_id("A:DF(1.0)\n")


@pytest.mark.parametrize("version", ["1.0.0\n", "1\u0661.0.0"], ids=["newline", "arabic-indic"])
def test_fmr_reads_no_semantic_version_outside_the_grammar(version: str) -> None:
    assert _fmr_stability.stable("1.0.0")
    assert not _fmr_stability.semantic(version)
    assert not _fmr_stability.stable(version)


@pytest.mark.parametrize("version", ["1.0\n", "1\u0661.0"], ids=["newline", "arabic-indic"])
def test_fmr_reads_no_legacy_version_outside_the_grammar(version: str) -> None:
    assert _fmr_stability.legacy("1.0")
    assert not _fmr_stability.legacy(version)


def test_leading_zeros_come_off_ascii_digits_only() -> None:
    """`int` reads any decimal digit, so `\\d` rewrote `0` then U+0661 (Arabic-Indic one) as `1`."""
    assert strip_leading_zeros("01.0") == "1.0"
    assert strip_leading_zeros("0\u0661.0") == "0\u0661.0"
    assert strip_leading_zeros("01.0\n") == "01.0\n"


def test_a_sha256_with_a_final_newline_does_not_decode() -> None:
    assert msgspec.json.decode(json.dumps("a" * 64).encode(), type=Sha256) == "a" * 64
    with pytest.raises(msgspec.ValidationError):
        msgspec.json.decode(json.dumps("a" * 64 + "\n").encode(), type=Sha256)


# ── the inventory schemas say what the decoder checks ─────────────────────


def _schema_patterns() -> set[str]:
    """Every ``pattern`` in the shipped inventory schemas."""
    found: set[str] = set()

    def walk(node: object) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key == "pattern" and isinstance(value, str):
                    found.add(value)
                else:
                    walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for path in (resources.files("sdmxlib.inventory") / "schemas").iterdir():
        walk(json.loads(path.read_text(encoding="utf-8")))
    return found


@pytest.mark.parametrize("name", ["_SHA256", "_SEGMENT_PATH", "_MAJOR_1"])
def test_each_decoder_pattern_and_its_schema_pattern_accept_the_same_strings(name: str) -> None:
    ours = str(getattr(importlib.import_module("sdmxlib.inventory._format"), name))
    shipped = ours.removesuffix("\\Z") + "$"
    assert shipped in _schema_patterns()
    assert difference(language(ours, "re.match", name), language(shipped, "json-schema", "schema")) is None


def test_the_schema_comparison_sees_a_final_newline() -> None:
    """The same pattern ending in `$` under `re` takes one string more."""
    found = difference(language("^1\\.[0-9]+$", "re.match"), language("^1\\.[0-9]+$", "json-schema"))
    assert found is not None
    assert found.text == "1.0\n"
