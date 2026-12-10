"""`tests.support.regular` reads each dialect as its engine does, and refuses what it does not model (GH-504)."""

import functools
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st
from lxml import etree

from sdmxlib.model import _rules, version
from tests.support.regular import (
    Dialect,
    UnsupportedPatternError,
    accepts,
    ascii_only,
    difference,
    exactly_one,
    intersection,
    language,
    union,
)

pytestmark = pytest.mark.unit

#: Patterns over the syntax the schemas and sdmxlib use, with mutants of each.
_PYTHON = [
    _rules.ID_PATTERN,
    _rules.NCNAME_PATTERN,
    _rules.AGENCY_PATTERN,
    version._GRAMMAR_21.pattern,
    version._GRAMMAR_30.pattern,
    version._WILDCARD.pattern,
    version._GRAMMAR_30.pattern.replace(r"\Z", "$"),
    version._GRAMMAR_30.pattern.replace("[0-9]", r"\d"),
    r"^a{2,3}(b|c)?\.d*\Z",
    r"^(?:x|y)+$|^z",
    r"[^a-c]?.e",
]
_XSD = [
    r"[A-Za-z0-9_@$\-]+",
    r"[A-Za-z][A-Za-z0-9_\-]*(\.[A-Za-z][A-Za-z0-9_\-]*)*",
    r"(0|[1-9]\d*)(\.(0|[1-9]\d*))?",
    r"((0|[1-9]\d*)\+?)(\.((0|[1-9]\d*))){2}",
    r"^a$",
    r"a{2,3}.[^b]",
]
#: Strings at each boundary the dialects differ on: a final newline, a
#: carriage return, a line separator, non-ASCII digits, the empty string, and
#: the shapes the patterns above take.
_BOUNDARIES = [
    "", "a", "a\n", "a\r", "\n", "0", "0\n", "00", "1\u0660", "\u0660", "\u0967", "\u2028",
    "A", "A\n", "A.b", "A.", ".A", "$", "$\n", "_", "-", "@",
    "1.0", "1.0\n", "1.0.0", "1.0.0\n", "1.0.0-a", "1.0.0-01", "1.0.0-a.1", "1+.0.0", "1.0+.0", "1+.0.0+",
    "aa", "aab", "aaa.e", "aaaa", "xyx", "z", "zq", "de", "be",
]  # fmt: skip

#: Tokens Hypothesis builds further strings from.
_TOKENS = ["a", "A", "b", "x", "z", "0", "1", "9", ".", "+", "-", "_", "@", "$", "^", "\n", "\r", "\u0660", "\u2028"]


def _python_cases() -> list[tuple[str, str]]:
    return [(pattern, text) for pattern in _PYTHON for text in _BOUNDARIES]


@pytest.mark.parametrize(("pattern", "text"), _python_cases())
def test_a_python_pattern_is_read_as_re_match_reads_it_at_each_boundary(pattern: str, text: str):
    assert accepts(language(pattern, "re.match"), text) == bool(re.match(pattern, text))


@given(st.sampled_from(_PYTHON), st.lists(st.sampled_from(_TOKENS), max_size=8).map("".join))
def test_a_python_pattern_is_read_as_re_match_reads_it(pattern: str, text: str) -> None:
    assert accepts(language(pattern, "re.match"), text) == bool(re.match(pattern, text))


@functools.cache
def _schema(pattern: str) -> etree.XMLSchema:
    return etree.XMLSchema(
        etree.fromstring(
            '<xs:schema xmlns:xs="http://www.w3.org/2001/XMLSchema"><xs:element name="v"><xs:simpleType>'
            f'<xs:restriction base="xs:string"><xs:pattern value="{pattern}"/></xs:restriction>'
            "</xs:simpleType></xs:element></xs:schema>"
        )
    )


def _libxml2(pattern: str, text: str) -> bool:
    document = etree.Element("v")
    document.text = text
    return _schema(pattern).validate(etree.ElementTree(document))


#: XML reads a carriage return in element content as a newline, so libxml2
#: never sees one there.
_XML_BOUNDARIES = [text for text in _BOUNDARIES if "\r" not in text]


@pytest.mark.parametrize(("pattern", "text"), [(p, t) for p in _XSD for t in _XML_BOUNDARIES])
def test_an_xsd_pattern_is_read_as_libxml2_reads_it_at_each_boundary(pattern: str, text: str):
    assert accepts(language(pattern, "xsd"), text) == _libxml2(pattern, text)


@given(st.sampled_from(_XSD), st.lists(st.sampled_from([t for t in _TOKENS if t != "\r"]), max_size=8).map("".join))
def test_an_xsd_pattern_is_read_as_libxml2_reads_it(pattern: str, text: str) -> None:
    assert accepts(language(pattern, "xsd"), text) == _libxml2(pattern, text)


@pytest.mark.parametrize(
    ("pattern", "accepted", "refused"),
    [
        pytest.param("^a$", ["a"], ["a\n", "ba"], id="anchored"),
        pytest.param("a", ["a", "bab"], ["b"], id="a-search"),
        pytest.param(r"^\d$", ["7"], [chr(0x660)], id="ascii-digits"),
        pytest.param("^.$", ["a", chr(0x660)], ["\n", "\r", chr(0x2028)], id="dot"),
    ],
)
def test_a_json_schema_pattern_is_an_ecmascript_search(pattern: str, accepted: list[str], refused: list[str]):
    found = language(pattern, "json-schema")
    assert [text for text in accepted if not accepts(found, text)] == []
    assert [text for text in refused if accepts(found, text)] == []


@pytest.mark.parametrize(
    ("pattern", "dialect"),
    [
        pytest.param(r"\i\c*", "xsd", id="xsd-name-start"),
        pytest.param(r"\p{L}+", "xsd", id="xsd-category"),
        pytest.param(r"[a-z-[aeiou]]", "xsd", id="xsd-subtraction"),
        pytest.param(r"(?:a)", "xsd", id="xsd-group-construct"),
        pytest.param(r"^(?=a)a", "re.match", id="lookahead"),
        pytest.param(r"^(?P<x>a)", "re.match", id="named-group"),
        pytest.param(r"^(a)\1", "re.match", id="backreference"),
        pytest.param(r"^\w+$", "re.match", id="word-class"),
        pytest.param(r"^\s", "json-schema", id="space-class"),
        pytest.param(r"^a*?$", "re.match", id="lazy"),
        pytest.param(r"^a$b", "re.match", id="consumes-after-dollar"),
        pytest.param(r"^a{x}", "re.match", id="brace-literal"),
        pytest.param(r"^(a", "re.match", id="unclosed-group"),
        pytest.param(r"^[a", "re.match", id="unclosed-class"),
    ],
)
def test_syntax_this_module_does_not_model_is_refused(pattern: str, dialect: Dialect):
    with pytest.raises(UnsupportedPatternError, match=re.escape(repr(pattern))):
        language(pattern, dialect)


def test_an_xsd_dot_takes_neither_line_end():
    """XML Schema Part 2, F.1.1: ``.`` is ``[^\\n\\r]``. libxml2 cannot show it, as XML turns ``\\r`` into ``\\n``."""
    dot = language(".", "xsd")
    assert [char for char in "\n\ra\u2028" if accepts(dot, char)] == ["a", "\u2028"]


def test_difference_finds_the_shortest_string_and_the_side_that_accepts_it():
    left = language("^ab*\\Z", "re.match", "left")
    right = language("ab{0,2}", "xsd", "right")
    found = difference(left, right)
    assert found is not None
    assert (found.text, found.accepted_by, found.refused_by) == ("abbb", "left", "right")
    assert difference(right, left) is not None
    assert difference(left, left) is None


def test_the_combinators_compose_the_languages_they_name():
    a, b = language("a+", "xsd", "a"), language("[ab]+", "xsd", "ab")
    assert difference(intersection("both", a, b), a) is None
    assert difference(union("either", a, b), b) is None
    only = exactly_one("one", a, b)
    assert (accepts(only, "a"), accepts(only, "b"), accepts(only, "ab")) == (False, True, True)
    digits = language(r"\d", "xsd", "digit")
    assert accepts(digits, chr(0x660))
    assert not accepts(ascii_only(digits), chr(0x660))
    assert accepts(ascii_only(digits), "0")
