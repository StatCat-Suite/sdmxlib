"""`from_normalized`, the `InternationalString` constructor for the store and format readers."""

import sys

from sdmxlib.model.istring import EMPTY, InternationalString


def from_normalized(pairs: dict[str, str]) -> InternationalString:
    """Build from a map whose tags are already normalised, without checking them.

    For the store readers, whose rows were normalised as they were written,
    and for the format readers, which normalise each tag themselves to refuse
    a bad one as a contradiction. `check_edition` reports a store holding a
    tag `normalize_tag` would change.

    One call deep, as the store path's call-count bounds hold it
    (`tests/bench/test_bundle_reads.py`).
    """
    if not pairs:
        return EMPTY
    obj = InternationalString.__new__(InternationalString)
    obj._data = {sys.intern(k): v for k, v in pairs.items()}
    return obj
