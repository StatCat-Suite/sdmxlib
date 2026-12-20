"""Fail on code nothing uses: vulture at 60 % confidence over the library and its support code.

Vulture reads every module in `TARGETS` and `EVIDENCE` and reports a name no
module uses. Only findings under `TARGETS` count. The rest of the tree is
evidence of use and is never reported: a helper in `tests/support` that only
`tests/unit` calls is used.

`ALLOWED` lists the names vulture cannot see a use of, each with the reason it
is used anyway. An entry that no longer matches a finding fails the check too,
so the list shrinks when the code does.

Vulture does not report a module nothing imports.
`tests/unit/repo/test_module_reachability.py` covers that.

## Usage

    uv run python tools/check_dead.py           # report
    uv run python tools/check_dead.py --check   # exit 1 on a finding or a stale entry
"""

from pathlib import Path
from typing import Annotated, NamedTuple

import typer
import vulture

ROOT = Path(__file__).resolve().parents[1]
#: Reported: the library and the code that supports its tests, tools and benchmarks.
TARGETS = ("src", "tests/support", "tools", "bench")
#: Read for uses only.
EVIDENCE = ("tests", "cli", "fuzz", "examples")
MIN_CONFIDENCE = 60

_TYPER = "a typer command, registered by its decorator"
_FIELD = "a field the decoder or encoder fills by name (msgspec, TypedDict, `asdict`)"
_MEMBER = "an enum member, reached by value"
_DSL = "a query-language accessor attribute, reached as `q.<kind>.<name>`"
_ORACLE = "a recursive predicate the oracle models and the path language omits by design"
_HTTPX = "an httpx client option `SdmxClient` forwards by name"

#: (path, name) → why the name is used although vulture sees no use.
ALLOWED: dict[tuple[str, str], str] = {
    ("bench/fmr/__main__.py", "record_command"): _TYPER,
    ("bench/fmr/__main__.py", "record_registry_rules_command"): _TYPER,
    ("bench/pysdmx_oracle/__main__.py", "record_command"): _TYPER,
    ("bench/sweep/__main__.py", "delta_command"): _TYPER,
    ("bench/sweep/__main__.py", "show"): _TYPER,
    ("bench/seal/measure_seal.py", "CENSUS"): _MEMBER,
    ("bench/seal/measure_seal.py", "peak_rss"): _FIELD,
    ("bench/sweep/analyse.py", "parse_error"): _FIELD,
    ("bench/sweep/analyse.py", "read_gained"): _FIELD,
    ("bench/sweep/analyse.py", "read_gained_derivable"): _FIELD,
    ("bench/sweep/analyse.py", "read_lost"): _FIELD,
    ("bench/sweep/analyse.py", "read_lost_derivable"): _FIELD,
    ("bench/sweep/analyse.py", "schema_invalid"): _FIELD,
    ("bench/sweep/fetch.py", "fetched_at"): _FIELD,
    **dict.fromkeys(
        (
            ("src/sdmxlib/api/client.py", name)
            for name in (
                "cert",
                "default_encoding",
                "follow_redirects",
                "http1",
                "http2",
                "limits",
                "max_redirects",
                "mounts",
                "trust_env",
            )
        ),
        _HTTPX,
    ),
    ("src/sdmxlib/api/providers.py", "__class_getitem__"): "serves `Provider['X']`",
    ("src/sdmxlib/api/providers.py", "IMF"): _MEMBER,
    **dict.fromkeys(
        (
            ("src/sdmxlib/formats/data_format.py", name)
            for name in (
                "SDMX_ML_2_1_GENERIC_TIME_SERIES",
                "SDMX_ML_2_1_STRUCTURE_SPECIFIC",
                "SDMX_ML_2_1_STRUCTURE_SPECIFIC_TIME_SERIES",
            )
        ),
        _MEMBER,
    ),
    ("src/sdmxlib/formats/sdmx_json/structure_values.py", "coreRepresentation"): _FIELD,
    ("src/sdmxlib/inventory/_format.py", "actor"): _FIELD,
    ("src/sdmxlib/inventory/_format.py", "expired_at"): _FIELD,
    ("src/sdmxlib/storage/_manifest.py", "sdmxlib_version"): _FIELD,
    ("src/sdmxlib/model/header.py", "APPEND"): _MEMBER,
    ("src/sdmxlib/model/header.py", "DELETE"): _MEMBER,
    **dict.fromkeys(
        (
            ("src/sdmxlib/model/mapping.py", name)
            for name in ("DESCRIPTION", "MICROSECOND", "MID_PERIOD", "MILLISECOND", "NANOSECOND")
        ),
        _MEMBER,
    ),
    **dict.fromkeys(
        (
            ("src/sdmxlib/model/representation.py", name)
            for name in (
                "Alpha",
                "BasicTimePeriod",
                "BigInteger",
                "Count",
                "DateTime",
                "Day",
                "Duration",
                "Float",
                "GregorianDay",
                "GregorianTimePeriod",
                "GregorianYear",
                "GregorianYearMonth",
                "InclusiveValueRange",
                "Incremental",
                "Long",
                "Month",
                "Numeric",
                "ReportingDay",
                "ReportingMonth",
                "ReportingSemester",
                "ReportingTimePeriod",
                "ReportingTrimester",
                "ReportingWeek",
                "ReportingYear",
                "Short",
                "StandardTimePeriod",
                "URI",
            )
        ),
        _MEMBER,
    ),
    ("src/sdmxlib/query/accessors.py", "CollectedCodelist"): "named by string forward references in `_Codelist`",
    ("src/sdmxlib/query/accessors.py", "CollectedHierarchy"): "named by string forward references in `_Hierarchy`",
    **dict.fromkeys(
        (
            ("src/sdmxlib/query/accessors.py", name)
            for name in (
                "annotation_url",
                "link_urn",
                "organisation_unit_scheme",
                "scheme_map",
                "target_region",
            )
        ),
        _DSL,
    ),
    **dict.fromkeys(
        (
            (path, name)
            for path in ("tests/support/oracle.py", "tests/support/hierarchy_oracle.py")
            for name in ("any_ancestor_matches", "any_descendant_matches", "has_no_narrower", "is_ancestor_of")
        ),
        _ORACLE,
    ),
    ("tools/mkdocs_issue_links.py", "extendMarkdown"): "Python-Markdown calls it to register an extension",
    ("tools/mutmut_forksafe.py", "get_mutant_runner"): "replaces mutmut's own function, which mutmut calls",
}


class Finding(NamedTuple):
    """One name vulture reports, under one of `TARGETS`."""

    path: str
    line: int
    name: str
    kind: str


def findings(root: Path) -> list[Finding]:
    """Every unused name under `TARGETS`, with the rest of the tree as evidence of use."""
    scanned = [str(root / part) for part in (*TARGETS, *EVIDENCE) if (root / part).exists()]
    scavenger = vulture.Vulture()
    scavenger.scavenge(scanned)
    found: list[Finding] = []
    for item in scavenger.get_unused_code(min_confidence=MIN_CONFIDENCE):
        path = Path(item.filename).resolve().relative_to(root.resolve()).as_posix()
        if any(path == target or path.startswith(f"{target}/") for target in TARGETS):
            found.append(Finding(path, item.first_lineno, item.name, item.typ))
    return sorted(found)


def check(root: Path, allowed: dict[tuple[str, str], str]) -> tuple[list[Finding], list[tuple[str, str]]]:
    """The findings `allowed` does not cover, and the entries of `allowed` no finding matches."""
    found = findings(root)
    seen = {(finding.path, finding.name) for finding in found}
    unexplained = [finding for finding in found if (finding.path, finding.name) not in allowed]
    stale = sorted(key for key in allowed if key not in seen)
    return unexplained, stale


def main(
    *,
    check_only: Annotated[bool, typer.Option("--check", help="Exit 1 on a finding or a stale entry.")] = False,
) -> None:
    """Report the unused names under `TARGETS`."""
    unexplained, stale = check(ROOT, ALLOWED)
    for finding in unexplained:
        typer.echo(f"{finding.path}:{finding.line}: unused {finding.kind} {finding.name!r}")
    for path, name in stale:
        typer.echo(f"{path}: ALLOWED names {name!r}, which vulture no longer reports; remove the entry")
    if not unexplained and not stale:
        typer.echo(f"{', '.join(TARGETS)}: no unused code")
    elif check_only:
        raise typer.Exit(1)


if __name__ == "__main__":
    typer.run(main)
