"""Every suppression comment in `src/` says why it is there.

A reason sits after the rule code on the same line (`# noqa: S608  # why`,
`# noqa: A001 - why`) or in a comment on the line directly above, past any
decorators, so one comment can cover a decorated method. Comment
tokens only, so a suppression quoted in a docstring is prose and is skipped.
"""

import io
import re
import tokenize

import pytest

from tests.support.repo import ROOT

pytestmark = pytest.mark.unit

SRC = ROOT / "src" / "sdmxlib"

_SUPPRESSION = re.compile(
    r"#\s*(?:noqa:\s*[A-Z]+[0-9]+(?:\s*,\s*[A-Z]+[0-9]+)*|pyrefly:\s*ignore\[[a-z-]+(?:,\s*[a-z-]+)*\])"
)
_SEPARATORS = " \t#-—:;"


def unexplained(source: str) -> list[int]:
    """The lines of `source` whose suppression carries no reason."""
    lines = source.splitlines()
    found: list[int] = []
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type != tokenize.COMMENT:
            continue
        match = _SUPPRESSION.search(token.string)
        if match is None:
            continue
        after = token.string[match.end() :].strip(_SEPARATORS)
        row = token.start[0]
        if not after and not _comment_above(lines, row):
            found.append(row)
    return found


def _comment_above(lines: list[str], row: int) -> bool:
    """Whether a comment ends directly above line `row` (1-based), past decorators."""
    index = row - 2
    while index >= 0 and lines[index].strip().startswith("@"):
        index -= 1
    return index >= 0 and lines[index].strip().startswith("#")


def test_every_suppression_in_src_says_why() -> None:
    missing = [
        f"{path.relative_to(SRC.parents[1])}:{row}"
        for path in sorted(SRC.rglob("*.py"))
        for row in unexplained(path.read_text())
    ]
    assert missing == [], f"suppressions without a reason: {missing}"


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("x = 1\ny = 'a' * 200  # noqa: E501\n", id="noqa"),
        pytest.param("x = 1\ny = f()  # pyrefly: ignore[bad-return]\n", id="pyrefly_ignore"),
    ],
)
def test_a_bare_suppression_is_reported(source: str) -> None:
    assert unexplained(source) == [2]


def test_a_reason_on_the_line_is_accepted() -> None:
    assert unexplained("y = 'a' * 200  # noqa: E501 - a URL\n") == []
    assert unexplained("y = f()  # pyrefly: ignore[bad-return]  # phantom T\n") == []


@pytest.mark.parametrize(
    "source",
    [
        pytest.param("x = 1\n# a URL\ny = 'a' * 200  # noqa: E501\n", id="reason_on_the_line_above"),
        pytest.param('"""Carries a scoped ``# noqa: ANN401``."""\n', id="quoted_in_a_docstring"),
    ],
)
def test_a_suppression_that_is_not_bare_is_accepted(source: str) -> None:
    assert unexplained(source) == []


def test_a_reason_above_the_decorators_is_accepted() -> None:
    source = (
        "class C:\n    # why\n    @override\n    def __eq__(self, o):  # pyrefly: ignore[bad-override]\n        pass\n"
    )
    assert unexplained(source) == []
