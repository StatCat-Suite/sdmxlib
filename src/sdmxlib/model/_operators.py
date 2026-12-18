"""`==` and `!=` that build a predicate, for the filter and query expression classes.

An expression class answers `col == 1` with a predicate object, as polars'
`Expr` and SQLAlchemy's `ColumnElement` do. That breaks `object.__eq__`'s
contract, which promises a `bool`, so pyrefly reports each such override as
`bad-override`. `Operators` holds the two overrides, and their one approved
suppression, for every class that inherits it; the class implements
`_compare`.
"""

from typing import Literal, override

type CompareOp = Literal["=", "!="]


class Operators[P]:
    """Mixin: `==` and `!=` return a `P` built by `_compare`.

    Hashed by identity, since `==` answers a `P` rather than a bool. A subclass
    that overrides `__eq__` itself loses the hash and defines its own. List
    `Operators` first among the bases: an attrs base with `eq=True` defines
    its own `__eq__`, which would otherwise come first.
    """

    __slots__ = ()

    def _compare(self, op: CompareOp, other: object) -> P:
        """The predicate for `self <op> other`."""
        raise NotImplementedError

    # `object.__eq__` returns `bool`; these return the predicate, which is the
    # feature. polars and SQLAlchemy suppress the same report.
    @override
    def __eq__(self, other: object) -> P:  # pyrefly: ignore[bad-override]
        return self._compare("=", other)

    # The same breach as `__eq__`, for the same reason.
    @override
    def __ne__(self, other: object) -> P:  # pyrefly: ignore[bad-override]
        return self._compare("!=", other)

    @override
    def __hash__(self) -> int:
        return id(self)
