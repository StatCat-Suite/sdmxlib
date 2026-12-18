"""Checks and constants that both `validation` and `_serialisable` use."""

from sdmxlib.model.codelist import CascadeSelection
from sdmxlib.model.constraint import (
    DataConstraint,
)
from sdmxlib.model.errors import ValidationIssue
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.representation import Facet

#: The one version every format allows an organisation scheme (#416), pinned
#: by the same schema mechanism as its id: SDMX-ML 2.1 declares the attribute
#: `fixed="1.0"`; 3.0 and 3.1 declare it `use="prohibited"`, so the reader
#: supplies `1.0`; and SDMX-JSON 2.0 / 2.1 give `MaintainableWithoutVersionType`
#: `"version": {"const": "1.0"}`, from which every organisation-scheme type
#: derives.
#:
#: Format-independent, so checked here rather than per format. It used to be a
#: per-format check (#230) that covered SDMX-ML only, on the belief that
#: SDMX-JSON "round-trips the version untouched" — it did, because its writer
#: checked nothing, and the document was schema-invalid. That check also
#: predated `MetadataProviderScheme` and never covered it, so its 3.x writer
#: dropped a non-default version silently and the reader brought back `1.0`.
FIXED_SCHEME_VERSION = "1.0"
#: SDMX's `TimeDataType`: the `textType`s a time dimension may declare. Every
#: SDMX-ML version types the time dimension's format `TimeTextFormatType`,
#: whose `textType` is this enumeration, identical in 2.1, 3.0 and 3.1 —
#: `test_time_text_type.py` reads it out of all three schemas and compares.
TIME_DATA_TYPES = frozenset(
    {
        "ObservationalTimePeriod",
        "StandardTimePeriod",
        "BasicTimePeriod",
        "GregorianTimePeriod",
        "GregorianYear",
        "GregorianYearMonth",
        "GregorianDay",
        "ReportingTimePeriod",
        "ReportingYear",
        "ReportingSemester",
        "ReportingTrimester",
        "ReportingQuarter",
        "ReportingMonth",
        "ReportingWeek",
        "ReportingDay",
        "DateTime",
        "TimeRange",
    }
)


def check_cascade_in_2_1(dc: DataConstraint, version: str, issues: list[ValidationIssue]) -> None:
    """2.1's `cascadeValues` is a boolean, so `EXCLUDE_ROOT` has no 2.1 form (#422).

    Refused rather than written as either boolean: `true` would select the
    code itself, `false` none of its descendants — both change which codes
    the region names.
    """
    if version != "2.1":
        return
    issues.extend(
        ValidationIssue(
            path=f"DataConstraint:{dc.id}.regions[{r}].{kind}[{selection_id}].values[{value.value}].cascade",
            message="SDMX-ML 2.1's cascadeValues is true or false; excluderoot has no 2.1 form — write 3.x",
        )
        for r, region in enumerate(dc.regions)
        for kind, selection_id, selection in (
            *(("keys", kv.dimension_id, kv) for kv in region.keys),
            *(("components", c.component_id, c) for c in region.components),
        )
        for value in selection.values
        if value.cascade is CascadeSelection.EXCLUDE_ROOT
    )


def check_empty_keys_in_ml(dc: DataConstraint, version: str, issues: list[ValidationIssue]) -> None:
    """SDMX-ML requires a key value's `Value+` or `TimeRange` (#433).

    `CubeRegionKeyType` makes the choice mandatory in 2.1, 3.0 and 3.1, so a
    key with no values — a lake with no rows for a component, or a time range
    some reader lost — has no SDMX-ML form; SDMX-JSON's `anyOf` allows it.
    Refused rather than omitted: dropping the key would widen the region to
    every value of that dimension.
    """
    if version == "json":
        return
    message = (
        f"a key value with no values and no time range has no SDMX-ML {version} form "
        "(KeyValue requires one); write SDMX-JSON, or give the key its values"
    )
    issues.extend(
        ValidationIssue(path=f"DataConstraint:{dc.id}.regions[{r}].keys[{kv.dimension_id}]", message=message)
        for r, region in enumerate(dc.regions)
        for kv in region.keys
        if not kv.values and kv.time_range is None
    )


def no_sentinels(facet: Facet | None, path: str, issues: list[ValidationIssue]) -> None:
    """A sentinel value belongs to a *text* format, never an enumeration or coding format (#422).

    SDMX 3.x puts ``SentinelValue`` on ``TextFormatType`` and its component
    restrictions; ``CodedTextFormatType`` (an ``EnumerationFormat``) and
    ``CodingTextFormatType`` (a level's ``CodingFormat``) have none. `Facet`
    serves all three, so the model could hold what no format can write — until
    #508 made it a rule of the artefacts that carry one, checked as built.
    """
    if facet is not None and facet.sentinel_values:
        issues.append(
            ValidationIssue(
                path=path, message="a sentinel value belongs to a text format; an enumeration or coding format has none"
            )
        )


def check_duplicate_maintainables(msg: StructureMessage, issues: list[ValidationIssue]) -> None:
    """No two maintainables of a class may share (id, agency, version) (#231).

    Every container element in every SDMX-ML version carries an ``xs:unique``
    over ``@id``, ``@agencyID`` and ``@version`` — ``UniqueCodelist`` on
    ``<Codelists>``, ``UniqueDataflow`` on ``<Dataflows>``, and so on for 36 of
    them in 3.0. Together they say the obvious thing: a message is a set of
    distinct artefacts, not a list that may repeat one.

    Unenforced until #231, and invisible for the usual reason — an identity
    constraint sits beside the element declaration rather than inside the type,
    so reading `CodelistType` tells you nothing about it. Two codelists with
    the same id serialised happily and every schema rejected the result.

    Version-independent: 2.1, 3.0 and 3.1 all state it. The item-level
    ``xs:unique`` over ``@id`` alone — ``<Codelist>``'s own constraint on its
    codes — is a different rule, already enforced by `_check_duplicate_ids`.
    """
    seen: dict[tuple[str, str, str, str], int] = {}
    for artefact in msg.all_artefacts():
        cls = type(artefact).__name__
        key = (
            cls,
            getattr(artefact, "id", "?"),
            getattr(artefact, "agency_id", "?"),
            getattr(artefact, "version", "?"),
        )
        seen[key] = seen.get(key, 0) + 1
    for (cls, artefact_id, agency, version), count in seen.items():
        if count > 1:
            issues.append(
                ValidationIssue(
                    path=f"{cls}:{artefact_id}",
                    message=(
                        f"the message carries {count} {cls} artefacts with id={artefact_id!r}, "
                        f"agency={agency!r} and version={version!r}; every SDMX-ML version requires "
                        "them to be unique within the message"
                    ),
                )
            )
