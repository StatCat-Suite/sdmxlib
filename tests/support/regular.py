"""Equality of regular languages, decided over every string (GH-504).

sdmxlib holds its id and version regexes to the patterns the SDMX schemas
publish. Sampling strings compares the two only on the samples; this module
compiles each pattern to a nondeterministic automaton and searches the
product of the two subset constructions breadth first, which visits every
pair of reachable states and so decides equality. On a difference it returns
the shortest string one side accepts and the other refuses.

Three dialects are read, each with its own meaning for the same text:

- ``"re.match"``: a Python pattern as `re.Pattern.match` applies it. The
  match is anchored at the start and may end anywhere, ``$`` also matches
  before a final newline, ``\\Z`` only at the end, ``\\d`` is any character
  `str.isdecimal` accepts, and ``.`` is anything but a newline.
- ``"xsd"``: an XML Schema pattern facet. It matches the whole value; ``^``
  and ``$`` are ordinary characters, ``\\d`` is Unicode category ``Nd``, and
  ``.`` is anything but a newline or a carriage return.
- ``"json-schema"``: a JSON Schema ``pattern``, an ECMAScript regex that may
  match anywhere in the value. ``$`` matches only at the end, ``\\d`` is
  ``[0-9]``, and ``.`` is anything but a line terminator.

Syntax a dialect would read differently, or that this module does not
model, raises `UnsupportedPatternError` rather than being read with another meaning:
XSD's ``\\i``, ``\\c``, ``\\p{...}`` and class subtraction, Python's
lookarounds, backreferences and inline flags, and the shorthand classes
``\\w`` and ``\\s``.

A language is one or more automata and a rule over which of them accept, so
`union`, `intersection` and `exactly_one` (JSON Schema's ``oneOf``) compose
without building a new automaton. Characters run over all of Unicode, held
as sorted codepoint intervals; `ascii_only` restricts a language to ASCII.
"""

import bisect
import functools
import unicodedata
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from itertools import pairwise
from typing import Literal, NoReturn

from attrs import frozen

type Dialect = Literal["re.match", "xsd", "json-schema"]

_MAX = 0x110000

#: A set of characters: sorted, disjoint, non-adjacent ``(first, last)`` codepoint ranges.
type CharSet = tuple[tuple[int, int], ...]


class UnsupportedPatternError(ValueError):
    """A pattern uses syntax this module does not read, or reads differently in another dialect."""


def _chars(*ranges: tuple[int, int]) -> CharSet:
    merged: list[tuple[int, int]] = []
    for first, last in sorted(ranges):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], last))
        else:
            merged.append((first, last))
    return tuple(merged)


def _one(char: str) -> CharSet:
    return ((ord(char), ord(char)),)


def _union(*sets: CharSet) -> CharSet:
    return _chars(*(r for s in sets for r in s))


def _complement(chars: CharSet) -> CharSet:
    out: list[tuple[int, int]] = []
    start = 0
    for first, last in chars:
        if first > start:
            out.append((start, first - 1))
        start = last + 1
    if start < _MAX:
        out.append((start, _MAX - 1))
    return tuple(out)


def _intersect(a: CharSet, b: CharSet) -> CharSet:
    return _complement(_union(_complement(a), _complement(b)))


def _contains(chars: CharSet, code: int) -> bool:
    index = bisect.bisect_right(chars, (code, _MAX)) - 1
    return index >= 0 and chars[index][0] <= code <= chars[index][1]


def _scan(accepts: Callable[[str], bool]) -> CharSet:
    found: list[tuple[int, int]] = []
    start: int | None = None
    for code in range(_MAX):
        if accepts(chr(code)):
            if start is None:
                start = code
        elif start is not None:
            found.append((start, code - 1))
            start = None
    if start is not None:
        found.append((start, _MAX - 1))
    return tuple(found)


@functools.cache
def _python_digits() -> CharSet:
    return _scan(str.isdecimal)


@functools.cache
def _nd() -> CharSet:
    return _scan(lambda char: unicodedata.category(char) == "Nd")


_ANY = ((0, _MAX - 1),)
_ASCII = ((0, 0x7F),)
_ASCII_DIGITS = ((ord("0"), ord("9")),)


def _digits(dialect: Dialect) -> CharSet:
    match dialect:
        case "re.match":
            return _python_digits()
        case "xsd":
            return _nd()
        case "json-schema":
            return _ASCII_DIGITS


_LINE_SEPARATOR = chr(0x2028)
_PARAGRAPH_SEPARATOR = chr(0x2029)


def _dot(dialect: Dialect) -> CharSet:
    match dialect:
        case "re.match":
            return _complement(_one("\n"))
        case "xsd":
            return _complement(_union(_one("\n"), _one("\r")))
        case "json-schema":
            return _complement(_union(_one("\n"), _one("\r"), _one(_LINE_SEPARATOR), _one(_PARAGRAPH_SEPARATOR)))


# ── Syntax ───────────────────────────────────────────────────────────────


@frozen
class _Chars:
    chars: CharSet


@frozen
class _Cat:
    parts: tuple[_Node, ...]


@frozen
class _Alt:
    branches: tuple[_Node, ...]


@frozen
class _Repeat:
    node: _Node
    least: int
    most: int | None


#: An assertion: ``start`` holds at position 0; ``end`` at the end of the
#: value; ``end-or-newline`` (Python's ``$``) there or before a final newline.
@frozen
class _Assert:
    kind: Literal["start", "end", "end-or-newline"]


type _Node = _Chars | _Cat | _Alt | _Repeat | _Assert

_ESCAPED = {
    "n": "\n",
    "r": "\r",
    "t": "\t",
    **{char: char for char in ".-+*?()[]{}|\\^$/"},
}

_QUANTIFIERS = {"*": (0, None), "+": (1, None), "?": (0, 1)}


class _Parser:
    def __init__(self, pattern: str, dialect: Dialect) -> None:
        self.text = pattern
        self.dialect = dialect
        self.at = 0

    def fail(self, what: str) -> NoReturn:
        msg = f"{self.dialect} pattern {self.text!r}: {what} at offset {self.at}"
        raise UnsupportedPatternError(msg)

    def peek(self, ahead: int = 0) -> str | None:
        at = self.at + ahead
        return self.text[at] if at < len(self.text) else None

    def take(self) -> str:
        char = self.text[self.at]
        self.at += 1
        return char

    def parse(self) -> _Node:
        node = self.alternation()
        if self.at != len(self.text):
            self.fail("an unbalanced ')'")
        return node

    def alternation(self) -> _Node:
        branches = [self.sequence()]
        while self.peek() == "|":
            self.take()
            branches.append(self.sequence())
        return branches[0] if len(branches) == 1 else _Alt(tuple(branches))

    def sequence(self) -> _Node:
        parts: list[_Node] = []
        while self.peek() not in {None, "|", ")"}:
            parts.append(self.quantified(self.atom()))
        return parts[0] if len(parts) == 1 else _Cat(tuple(parts))

    def atom(self) -> _Node:
        char = self.take()
        if char in "*+?{":
            self.fail(f"a quantifier {char!r} with nothing to repeat")
        if char in "]}":
            self.fail(f"an unescaped {char!r}")
        anchored = self.dialect != "xsd"
        match char:
            case "(":
                return self.group()
            case "[":
                return _Chars(self.charclass())
            case ".":
                return _Chars(_dot(self.dialect))
            case "^" if anchored:
                return _Assert("start")
            case "$" if anchored:
                return _Assert("end-or-newline" if self.dialect == "re.match" else "end")
            case "\\":
                return self.escape()
            case _:
                return _Chars(_one(char))

    def group(self) -> _Node:
        if self.peek() == "?":
            if self.dialect == "xsd" or self.peek(1) != ":":
                self.fail("a group construct other than '(?:'")
            self.at += 2
        node = self.alternation()
        if self.peek() != ")":
            self.fail("an unclosed '('")
        self.take()
        return node

    def escape(self) -> _Node:
        if self.peek() is None:
            self.fail("a trailing backslash")
        char = self.take()
        if self.dialect == "re.match" and char == "Z":
            return _Assert("end")
        if self.dialect == "re.match" and char == "A":
            return _Assert("start")
        return _Chars(self.class_escape(char))

    def class_escape(self, char: str) -> CharSet:
        if char == "d":
            return _digits(self.dialect)
        if char == "D":
            return _complement(_digits(self.dialect))
        if char not in _ESCAPED:
            self.fail(f"the escape '\\{char}'")
        return _one(_ESCAPED[char])

    def charclass(self) -> CharSet:
        negated = self.peek() == "^"
        if negated:
            self.take()
        parts = [self.class_member()]
        while self.peek() != "]":
            parts.append(self.class_member())
        self.take()
        chars = _union(*parts)
        return _complement(chars) if negated else chars

    def class_member(self) -> CharSet:
        """The next member of a class: a character, a range, or an escape such as ``\\d``."""
        if self.peek() is None:
            self.fail("an unclosed '['")
        if self.peek() == "[":
            self.fail("a '[' inside a class (XSD subtraction, or a Python nested set)")
        low = self.class_char()
        if low is None:
            self.take()
            return self.class_escape(self.take())
        if self.peek() != "-" or self.peek(1) in {"]", None}:
            return ((low, low),)
        if self.peek(1) == "[":
            self.fail("class subtraction")
        self.take()
        high = self.class_char()
        if high is None or high < low:
            self.fail("a range that does not end in one character after its start")
        return ((low, high),)

    def class_char(self) -> int | None:
        """The codepoint of the next class member, or None when it is a multi-character escape."""
        char = self.take()
        if char != "\\":
            return ord(char)
        escaped = self.peek()
        if escaped in _ESCAPED:
            self.take()
            return ord(_ESCAPED[escaped])
        self.at -= 1
        return None

    def quantified(self, node: _Node) -> _Node:
        while True:
            char = self.peek()
            if char in _QUANTIFIERS:
                self.take()
                least, most = _QUANTIFIERS[char]
                node = _Repeat(node, least, most)
            elif char == "{":
                node = self.braces(node)
            else:
                return node
            if self.peek() in {"?", "+"} and self.dialect != "xsd":
                self.fail("a lazy or possessive quantifier")
            if isinstance(node.node, _Assert):
                self.fail("a repeated assertion")

    def braces(self, node: _Node) -> _Repeat:
        end = self.text.find("}", self.at)
        body = self.text[self.at + 1 : end] if end > 0 else ""
        least, comma, most = body.partition(",")
        if not (least.isascii() and least.isdigit() and most.isascii() and (most.isdigit() or not most)):
            self.fail("a '{' that is not a quantifier")
        self.at = end + 1
        if not comma:
            return _Repeat(node, int(least), int(least))
        return _Repeat(node, int(least), int(most) if most else None)


# ── Automata ─────────────────────────────────────────────────────────────


class _Builder:
    """A Thompson construction: character and conditional empty transitions."""

    def __init__(self) -> None:
        self.chars: list[list[tuple[CharSet, int]]] = []
        self.empty: list[list[tuple[str | None, int]]] = []
        #: The states after each Python ``$``, which must not consume after it.
        self.newline_ends: list[int] = []

    def state(self) -> int:
        self.chars.append([])
        self.empty.append([])
        return len(self.chars) - 1

    def build(self, node: _Node, start: int, end: int) -> None:
        match node:
            case _Chars(chars=chars):
                self.chars[start].append((chars, end))
            case _Cat(parts=parts):
                self.chain(parts, start, end)
            case _Alt(branches=branches):
                for branch in branches:
                    self.build(branch, start, end)
            case _Repeat():
                self.repeat(node, start, end)
            case _Assert(kind="end-or-newline"):
                self.empty[start].append(("end", end))
                newline = self.state()
                self.chars[start].append((_one("\n"), newline))
                self.empty[newline].append(("end", end))
                self.newline_ends.append(end)
            case _Assert(kind=kind):
                self.empty[start].append((kind, end))

    def chain(self, parts: Sequence[_Node], start: int, end: int) -> None:
        """*parts* one after another from *start* to *end*; none is the empty string."""
        here = start
        for part in parts:
            after = self.state()
            self.build(part, here, after)
            here = after
        self.empty[here].append((None, end))

    def repeat(self, node: _Repeat, start: int, end: int) -> None:
        self.chain([node.node] * node.least, start, here := self.state())
        if node.most is None:
            body = self.state()
            self.build(node.node, here, body)
            self.empty[body].append((None, here))
            self.empty[here].append((None, end))
            return
        for _ in range(node.most - node.least):
            after = self.state()
            self.empty[here].append((None, end))
            self.build(node.node, here, after)
            here = after
        self.empty[here].append((None, end))


@frozen
class _Automaton:
    chars: tuple[tuple[tuple[CharSet, int], ...], ...]
    empty: tuple[tuple[tuple[str | None, int], ...], ...]
    start: int
    final: int

    def closure(self, states: Iterable[int], *, at_start: bool, at_end: bool) -> frozenset[int]:
        seen = set(states)
        pending = list(seen)
        while pending:
            for condition, target in self.empty[pending.pop()]:
                allowed = condition is None or (condition == "start" and at_start) or (condition == "end" and at_end)
                if allowed and target not in seen:
                    seen.add(target)
                    pending.append(target)
        return frozenset(seen)

    def step(self, states: frozenset[int], code: int) -> frozenset[int]:
        moved = {target for state in states for chars, target in self.chars[state] if _contains(chars, code)}
        return self.closure(moved, at_start=False, at_end=False)

    def accepts(self, states: frozenset[int]) -> bool:
        return self.final in self.closure(states, at_start=False, at_end=True)

    def initial(self) -> frozenset[int]:
        return self.closure([self.start], at_start=True, at_end=False)

    def accepts_empty(self) -> bool:
        return self.final in self.closure([self.start], at_start=True, at_end=True)


def _automaton(pattern: str, dialect: Dialect) -> _Automaton:
    node = _Parser(pattern, dialect).parse()
    builder = _Builder()
    start, end = builder.state(), builder.state()
    first, last = start, end
    if dialect == "json-schema":
        # A search: any prefix, then the pattern.
        first = builder.state()
        builder.chars[first].append((_ANY, first))
        builder.empty[first].append((None, start))
    builder.build(node, start, end)
    automaton = _Automaton(
        chars=tuple(tuple(c) for c in builder.chars),
        empty=tuple(tuple(e) for e in builder.empty),
        start=first,
        final=last,
    )
    for target in builder.newline_ends:
        reachable = automaton.closure([target], at_start=False, at_end=True)
        if any(automaton.chars[state] for state in reachable):
            msg = f"re.match pattern {pattern!r}: '$' followed by a pattern that consumes characters"
            raise UnsupportedPatternError(msg)
    if dialect in {"re.match", "json-schema"}:
        # The match may end before the value does.
        suffix = builder.state()
        builder.empty[last].append((None, suffix))
        builder.chars[suffix].append((_ANY, suffix))
        final = builder.state()
        builder.empty[suffix].append((None, final))
        automaton = _Automaton(
            chars=tuple(tuple(c) for c in builder.chars),
            empty=tuple(tuple(e) for e in builder.empty),
            start=first,
            final=final,
        )
    return automaton


def _restricted(automaton: _Automaton, chars: CharSet) -> _Automaton:
    return _Automaton(
        chars=tuple(
            tuple((_intersect(own, chars), target) for own, target in edges if _intersect(own, chars))
            for edges in automaton.chars
        ),
        empty=automaton.empty,
        start=automaton.start,
        final=automaton.final,
    )


# ── Languages ────────────────────────────────────────────────────────────


@frozen
class Language:
    """The strings a rule over some automata accepts.

    Attributes:
        name: What the language is, for a failure message.
        automata: The automata, each reading the whole value.
        rule: Whether a value is in the language, given which automata accept it.
    """

    name: str
    automata: tuple[_Automaton, ...]
    rule: Callable[[Sequence[bool]], bool]


def language(pattern: str, dialect: Dialect, name: str | None = None) -> Language:
    """The strings *pattern* accepts, read in *dialect*.

    Raises:
        UnsupportedPatternError: If the pattern uses syntax this module does not read.
    """
    return Language(name=name or f"{dialect} {pattern!r}", automata=(_automaton(pattern, dialect),), rule=all)


def _combined(name: str, languages: Sequence[Language], rule: Callable[[Sequence[bool]], bool]) -> Language:
    spans: list[tuple[int, int]] = []
    automata: list[_Automaton] = []
    for found in languages:
        spans.append((len(automata), len(automata) + len(found.automata)))
        automata.extend(found.automata)

    def combined(bits: Sequence[bool]) -> bool:
        return rule([found.rule(bits[a:b]) for found, (a, b) in zip(languages, spans, strict=True)])

    return Language(name=name, automata=tuple(automata), rule=combined)


def union(name: str, *languages: Language) -> Language:
    """The strings any of *languages* accepts."""
    return _combined(name, languages, any)


def intersection(name: str, *languages: Language) -> Language:
    """The strings every one of *languages* accepts."""
    return _combined(name, languages, all)


def exactly_one(name: str, *languages: Language) -> Language:
    """The strings exactly one of *languages* accepts, as JSON Schema's ``oneOf``."""
    return _combined(name, languages, lambda bits: sum(bits) == 1)


def ascii_only(found: Language) -> Language:
    """The strings of *found* made only of ASCII characters."""
    return Language(
        name=f"{found.name}, in ASCII",
        automata=tuple(_restricted(automaton, _ASCII) for automaton in found.automata),
        rule=found.rule,
    )


@frozen
class Difference:
    """A shortest string two languages disagree on.

    Attributes:
        text: The string.
        accepted_by: The name of the language that accepts it.
        refused_by: The name of the one that refuses it.
    """

    text: str
    accepted_by: str
    refused_by: str

    def __str__(self) -> str:
        return f"{self.accepted_by} accepts {self.text!r} and {self.refused_by} refuses it"


def _symbols(automata: Iterable[_Automaton]) -> list[int]:
    """One codepoint from each class of characters every transition treats alike."""
    sets = {chars for automaton in automata for edges in automaton.chars for chars, _ in edges}
    bounds = {0, _MAX}
    for chars in sets:
        for first, last in chars:
            bounds.update((first, last + 1))
    points = sorted(bounds)
    by_signature: dict[tuple[bool, ...], int] = {}
    ordered = sorted(sets)
    for first, after in pairwise(points):
        signature = tuple(_contains(chars, first) for chars in ordered)
        printable = max(first, 0x21) if max(first, 0x21) < after else first
        by_signature.setdefault(signature, printable)
    return sorted(by_signature.values())


#: A pair of state sets `difference` visits: whether no character has been
#: read, as an assertion of the start holds only then, and each automaton's states.
type _Key = tuple[bool, tuple[frozenset[int], ...]]


def difference(left: Language, right: Language) -> Difference | None:
    """A shortest string *left* and *right* disagree on, or None when they accept the same strings.

    Breadth first over the pairs of state sets the two reach, which are
    finitely many, so None is a proof of equality.
    """
    automata = (*left.automata, *right.automata)
    split = len(left.automata)
    symbols = _symbols(automata)
    start: _Key = (True, tuple(automaton.initial() for automaton in automata))
    parent: dict[_Key, tuple[_Key, int] | None] = {start: None}
    queue = deque([start])
    while queue:
        key = queue.popleft()
        at_start, states = key
        if at_start:
            bits = [automaton.accepts_empty() for automaton in automata]
        else:
            bits = [automaton.accepts(own) for automaton, own in zip(automata, states, strict=True)]
        ours, theirs = left.rule(bits[:split]), right.rule(bits[split:])
        if ours != theirs:
            text: list[str] = []
            step = parent[key]
            while step is not None:
                key, code = step
                text.append(chr(code))
                step = parent[key]
            accepted, refused = (left, right) if ours else (right, left)
            return Difference(text="".join(reversed(text)), accepted_by=accepted.name, refused_by=refused.name)
        for code in symbols:
            after: _Key = (
                False,
                tuple(automaton.step(own, code) for automaton, own in zip(automata, states, strict=True)),
            )
            if after not in parent:
                parent[after] = (key, code)
                queue.append(after)
    return None


def accepts(found: Language, text: str) -> bool:
    """Whether *found* accepts *text*, by running its automata: the reading `difference` decides over."""
    bits: list[bool] = []
    for automaton in found.automata:
        if not text:
            bits.append(automaton.accepts_empty())
            continue
        states = automaton.initial()
        for char in text:
            states = automaton.step(states, ord(char))
        bits.append(automaton.accepts(states))
    return found.rule(bits)
