"""sdmxlib's id and version regexes accept exactly the strings their schema types do.

Each regex is compared with the schema type it implements as a regular
language over every string (`tests.support.regular`), read from the vendored
schemas under `tests/schemas/`. A failure names the shortest string the two
disagree on and which side accepts it.

The SDMX-ML version types read ``\\d`` as XML Schema does, any Unicode
decimal digit; sdmxlib's version regexes take ASCII digits, as SDMX-JSON's
do, so those types are compared within ASCII. Equality there also shows the
regex accepts nothing outside ASCII.
"""

import json
from collections.abc import Callable

import pytest
from lxml import etree

from sdmxlib.model import _rules, urn, version
from tests.support.regular import Language, ascii_only, difference, exactly_one, intersection, language, union
from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

_XS = "{http://www.w3.org/2001/XMLSchema}"


def _xsd_type(release: str, name: str) -> Language:
    """*name* in SDMX-ML *release*: a union of its member types, or its patterns within its base type's."""
    tree = etree.parse(
        str(ROOT / "tests" / "schemas" / f"sdmx_ml{release.replace('.', '')}" / "SDMXCommonReferences.xsd")
    )
    (simple,) = [t for t in tree.iter(f"{_XS}simpleType") if t.get("name") == name]
    label = f"SDMX-ML {release} {name}"
    members = simple.find(f"{_XS}union")
    if members is not None:
        return union(label, *(_xsd_type(release, member) for member in (members.get("memberTypes") or "").split()))
    restriction = simple.find(f"{_XS}restriction")
    assert restriction is not None, label
    patterns = [p.get("value") or "" for p in restriction.findall(f"{_XS}pattern")]
    own = union(label, *(language(p, "xsd") for p in patterns))
    base = restriction.get("base") or ""
    return own if base.startswith("xs:") else intersection(label, own, _xsd_type(release, base))


def _json_type(release: str, kind: str, name: str) -> Language:
    """*name* in the SDMX-JSON *release* *kind* schema, with its ``$ref``, ``anyOf``, ``oneOf`` and ``allOf``."""
    schema = json.loads(
        (ROOT / "tests" / "schemas" / "sdmx_json" / release / f"sdmx-json-{kind}-schema.json").read_text()
    )
    definitions = schema.get("definitions") or schema["$defs"]
    label = f"SDMX-JSON {release} {kind} {name}"

    def read(node: dict[str, object]) -> Language:
        parts: list[Language] = []
        for key, value in node.items():
            match key, value:
                case "pattern", str():
                    parts.append(language(value, "json-schema"))
                case "$ref", str():
                    parts.append(read(definitions[value.rsplit("/", 1)[1]]))
                case "anyOf", list():
                    parts.append(union(label, *(read(v) for v in value)))
                case "oneOf", list():
                    parts.append(exactly_one(label, *(read(v) for v in value)))
                case "allOf", list():
                    parts.append(intersection(label, *(read(v) for v in value)))
                case ("type", "string") | ("description" | "default" | "title" | "examples", _):
                    # Annotations: they constrain no value.
                    pass
                case _:
                    pytest.fail(f"{label}: {key!r} is not read here")
        assert parts, f"{label} constrains nothing this test reads"
        return intersection(label, *parts)

    return read(definitions[name])


def _ours(name: str, *patterns: str) -> Language:
    return union(name, *(language(p, "re.match") for p in patterns))


_ID = _ours("ID_PATTERN", _rules.ID_PATTERN)
_NCNAME = _ours("NCNAME_PATTERN", _rules.NCNAME_PATTERN)
_AGENCY = _ours("AGENCY_PATTERN", _rules.AGENCY_PATTERN)
_URN_ID = _ours("urn._ID_RE", urn._ID_RE.pattern)
_URN_AGENCY = _ours("urn._AGENCY_RE", urn._AGENCY_RE.pattern)
_GRAMMAR_21 = _ours("_GRAMMAR_21", version._GRAMMAR_21.pattern)
_GRAMMAR_30 = _ours("_GRAMMAR_30", version._GRAMMAR_30.pattern)
_SEMANTIC = _ours("_SEMANTIC_RE", version._SEMANTIC_RE.pattern)
#: What `version._referenceable` takes for a 3.0 reference, and for a 3.1 or SDMX-JSON one.
_REFERENCE_30 = _ours(
    "a 3.0 reference version",
    version._GRAMMAR_30.pattern,
    version._WILDCARD.pattern,
    version._WILDCARD_30_ONLY.pattern,
)
_REFERENCE_31 = _ours("a 3.1 or SDMX-JSON reference version", version._GRAMMAR_30.pattern, version._WILDCARD.pattern)

_ML: tuple[str, ...] = ("2.1", "3.0", "3.1")

#: Each regex, and each schema type it implements. A thunk, so a schema the
#: module cannot read fails its own case.
_CASES: dict[str, tuple[Language, Callable[[], Language]]] = {
    **{f"ID_PATTERN = SDMX-ML {r} IDType": (_ID, lambda r=r: _xsd_type(r, "IDType")) for r in _ML},
    **{f"NCNAME_PATTERN = SDMX-ML {r} NCNameIDType": (_NCNAME, lambda r=r: _xsd_type(r, "NCNameIDType")) for r in _ML},
    **{
        f"NCNAME_PATTERN = SDMX-JSON {r} structure NCNameIDType": (
            _NCNAME,
            lambda r=r: _json_type(r, "structure", "NCNameIDType"),
        )
        for r in ("1.0", "2.0", "2.1")
    },
    **{
        f"AGENCY_PATTERN = SDMX-ML {r} NestedNCNameIDType": (_AGENCY, lambda r=r: _xsd_type(r, "NestedNCNameIDType"))
        for r in _ML
    },
    **{
        f"AGENCY_PATTERN = SDMX-JSON {r} {k} NestedNCNameIDType": (
            _AGENCY,
            lambda r=r, k=k: _json_type(r, k, "NestedNCNameIDType"),
        )
        for r, k in (
            ("1.0", "structure"),
            ("2.0", "structure"),
            ("2.0", "metadata"),
            ("2.1", "structure"),
            ("2.1", "metadata"),
        )
    },
    **{f"urn._ID_RE = SDMX-ML {r} IDType": (_URN_ID, lambda r=r: _xsd_type(r, "IDType")) for r in _ML},
    **{
        f"urn._AGENCY_RE = SDMX-ML {r} NestedIDType": (_URN_AGENCY, lambda r=r: _xsd_type(r, "NestedIDType"))
        for r in _ML
    },
    **{
        f"urn._AGENCY_RE = SDMX-JSON {r} structure NestedIDType": (
            _URN_AGENCY,
            lambda r=r: _json_type(r, "structure", "NestedIDType"),
        )
        for r in ("2.0", "2.1")
    },
    "_GRAMMAR_21 = SDMX-ML 2.1 VersionType": (_GRAMMAR_21, lambda: _xsd_type("2.1", "VersionType")),
    "_GRAMMAR_21 = SDMX-JSON 1.0 structure VersionType": (
        _GRAMMAR_21,
        lambda: _json_type("1.0", "structure", "VersionType"),
    ),
    **{
        f"_GRAMMAR_30 = SDMX-ML {r} VersionType, in ASCII": (
            _GRAMMAR_30,
            lambda r=r: ascii_only(_xsd_type(r, "VersionType")),
        )
        for r in ("3.0", "3.1")
    },
    **{
        f"_GRAMMAR_30 = SDMX-JSON {r} structure VersionType": (
            _GRAMMAR_30,
            lambda r=r: _json_type(r, "structure", "VersionType"),
        )
        for r in ("2.0", "2.1")
    },
    **{
        f"_SEMANTIC_RE = SDMX-JSON {r} metadata VersionType": (
            _SEMANTIC,
            lambda r=r: _json_type(r, "metadata", "VersionType"),
        )
        for r in ("2.0", "2.1")
    },
    **{
        f"_SEMANTIC_RE = SDMX-ML {r} SemanticVersionNumberType, in ASCII": (
            _SEMANTIC,
            lambda r=r: ascii_only(_xsd_type(r, "SemanticVersionNumberType")),
        )
        for r in ("3.0", "3.1")
    },
    "3.0 reference = SDMX-ML 3.0 VersionReferenceType, in ASCII": (
        _REFERENCE_30,
        lambda: ascii_only(_xsd_type("3.0", "VersionReferenceType")),
    ),
    "3.1 reference = SDMX-ML 3.1 VersionReferenceType, in ASCII": (
        _REFERENCE_31,
        lambda: ascii_only(_xsd_type("3.1", "VersionReferenceType")),
    ),
    "SDMX-JSON reference = SDMX-JSON 2.0 structure VersionReferenceType": (
        _REFERENCE_31,
        lambda: _json_type("2.0", "structure", "VersionReferenceType"),
    ),
}


@pytest.mark.parametrize("case", sorted(_CASES))
def test_the_regex_accepts_exactly_what_the_schema_type_does(case: str):
    ours, schema = _CASES[case]
    found = difference(ours, schema())
    assert found is None, str(found)


def test_every_regex_is_compared():
    """Each regex held to a schema, with the number of schema types it is held to."""
    held: dict[str, int] = {}
    for ours, _ in _CASES.values():
        held[ours.name] = held.get(ours.name, 0) + 1
    assert held == {
        "ID_PATTERN": 3,
        "NCNAME_PATTERN": 6,
        "AGENCY_PATTERN": 8,
        "urn._ID_RE": 3,
        "urn._AGENCY_RE": 5,
        "_GRAMMAR_21": 2,
        "_GRAMMAR_30": 4,
        "_SEMANTIC_RE": 4,
        "a 3.0 reference version": 1,
        "a 3.1 or SDMX-JSON reference version": 2,
    }


def test_the_schema_types_differ_where_the_formats_do():
    """Discrimination: the schemas themselves disagree where SDMX does, and the check says where."""
    found = difference(_xsd_type("2.1", "VersionType"), _xsd_type("3.0", "VersionType"))
    assert found is not None
    assert (found.text, found.accepted_by) == ("00", "SDMX-ML 2.1 VersionType")
    found = difference(_REFERENCE_30, _REFERENCE_31)
    assert found is not None
    assert (found.text, found.accepted_by) == ("0+.0.0+", "a 3.0 reference version")
    found = difference(_xsd_type("3.0", "VersionType"), ascii_only(_xsd_type("3.0", "VersionType")))
    assert found is not None
    # ARABIC-INDIC DIGIT ZERO: XML Schema's \d takes any Unicode decimal digit.
    assert (found.text, found.accepted_by) == ("1" + chr(0x660), "SDMX-ML 3.0 VersionType")


# The mutants come from GH-504's mutant run.
#: Each mutant is one edit to a regex in the scope, and the shortest string
#: that tells it from the schema type.
_MUTANTS = [
    pytest.param(
        version._GRAMMAR_30.pattern.replace(r"(\.(0|[1-9][0-9]*)){2}", r"(\.(0|[1-9][0-9]*)){2,3}"),
        "0." * 3 + "0",
        id="four-version-parts",
    ),
    pytest.param(
        version._GRAMMAR_30.pattern.replace("[1-9][0-9]*)(", "[1-9][0-9]{0,5})(", 1),
        "1000000",
        id="numbers-capped-at-six-digits",
    ),
    pytest.param(version._GRAMMAR_30.pattern.replace("A-Za-z", "A-Za-pr-z"), "0.0.0-q", id="no-q-in-prerelease"),
    pytest.param(
        version._GRAMMAR_30.pattern.replace("[A-Za-z0-9-]*", "[A-Za-z0-9-]{0,5}"),
        "0.0.0--------",
        id="prerelease-capped",
    ),
    pytest.param(version._GRAMMAR_30.pattern.replace(r"\Z", "$"), "0\n", id="dollar-takes-a-final-newline"),
    pytest.param(
        version._GRAMMAR_30.pattern.replace("[1-9][0-9]*", r"[1-9]\d*"), "1" + chr(0x660), id="unicode-digits"
    ),
]


@pytest.mark.parametrize(("mutant", "shortest"), _MUTANTS)
def test_a_mutant_version_regex_is_reported_with_its_shortest_difference(mutant: str, shortest: str):
    """Discrimination: each mutant the sampling tests missed, or that they could not express, is found."""
    found = difference(_ours("mutant", mutant), ascii_only(_xsd_type("3.0", "VersionType")))
    assert found is not None
    assert found.text == shortest


@pytest.mark.parametrize(
    ("mutant", "schema_type", "shortest"),
    [
        pytest.param(_rules.ID_PATTERN.replace("+", "{1,40}"), "IDType", "$" * 41, id="id-capped-at-40"),
        pytest.param(
            _rules.AGENCY_PATTERN.replace(r"(\.[A-Za-z]", r"(\.[A-Za-z0-9]"),
            "NestedNCNameIDType",
            "A.0",
            id="agency-digit",
        ),
        pytest.param(_rules.NCNAME_PATTERN.replace("0-9", "0-68-9"), "NCNameIDType", "A7", id="ncname-no-7"),
        pytest.param(_rules.NCNAME_PATTERN.replace(r"\Z", "$"), "NCNameIDType", "A\n", id="ncname-final-newline"),
    ],
)
def test_a_mutant_id_regex_is_reported_with_its_shortest_difference(mutant: str, schema_type: str, shortest: str):
    found = difference(_ours("mutant", mutant), _xsd_type("3.0", schema_type))
    assert found is not None
    assert found.text == shortest
