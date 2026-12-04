"""The FMR rules for a text format's start and end time (GH-452).

Recorded by `bench/fmr/registry_rules.py` (``read-back-time-facets``): an
attribute per spelling, year to date-time, and the time dimension. FMR 12.5.0
serves every period it is given as the date-time of its first second, the
start and the end alike, and a date-time as sent:

- **fmr.start-time** (change, no edit): a start time is served as its
  period's first second, ``2020`` as ``2020-01-01T00:00:00``. The start of a
  period is its first second, so the range starts where it did.
- **fmr.end-time** (question): an end time is served as its period's first
  second too, ``2030`` as ``2030-01-01T00:00:00``, so the range loses all of
  its last period but that second. ``instant`` (recommended) sends each end
  as its period's last second, ``2030-12-31T23:59:59``, a date-time FMR
  serves as sent; ``keep`` sends it for FMR to shorten. One question per
  artefact, since the rewrite is one `Transform` of it.

A period is read by `sdmxlib.model.period.period_bounds`, so a spelling it
does not read (a date-time, a ``<start>/<duration>`` interval) is left as it
is.
"""

from collections.abc import Callable, Iterator

from lxml import etree

from sdmxlib.formats import parse, to_xml
from sdmxlib.migration._types import Blocked, Change, Option, Question, RuleEntry, Transform, asked, registry_change
from sdmxlib.migration._walk import fields
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.period import period_bounds
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.representation import Facet
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Question | Blocked

#: Where the time-facet rules' behaviour was recorded.
_EVIDENCE = "bench/fmr/registry_rules.py (read-back-time-facets)"

#: The time-facet rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    registry_change(
        "fmr.start-time",
        "Start time served as a date-time",
        "FMR serves a text format's start time as the first second of its period, so the range starts where it did.",
        _EVIDENCE,
    ),
    RuleEntry(
        id="fmr.end-time",
        title="End time shortened",
        explanation=(
            "FMR serves a text format's end time as the first second of its period, so the range loses the rest "
            "of its last period."
        ),
        produces=("question",),
        source="registry",
        options={
            "instant": "each end sent as its period's last second, which FMR serves as sent",
            "keep": "sent; FMR serves each end as its period's first second",
        },
        evidence=_EVIDENCE,
    ),
)

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)


def findings(msg: StructureMessage) -> Iterator[Finding]:
    """Every time-facet finding for *msg*."""
    for artefact in msg.all_artefacts():
        urn = SdmxUrn.parse(str(artefact_urn(artefact)))
        ends: list[Change] = []
        for path, name, value in fields(artefact, ""):
            if not isinstance(value, Facet):
                continue
            where = f"{path}.{name}".removeprefix(".")
            start = value.start_time
            if start is not None and (bounds := period_bounds(start)) is not None:
                yield Change(
                    rule="fmr.start-time",
                    urn=str(urn),
                    path=f"{where}.start_time",
                    before=start,
                    after=bounds[0],
                    reason="FMR serves a start time as its period's first second",
                    edits=(),
                )
            end = value.end_time
            if end is not None and (bounds := period_bounds(end)) is not None:
                ends.append(
                    Change(
                        rule="fmr.end-time",
                        urn=str(urn),
                        path=f"{where}.end_time",
                        before=end,
                        after=bounds[0],
                        reason="FMR serves an end time as its period's first second",
                        edits=(),
                    )
                )
        if ends:
            yield _end_time(urn, ends)


def _end_time(urn: SdmxUrn[object], ends: list[Change]) -> Question:
    """*ends* are what FMR changes when the ends are sent as they are."""
    listed = ", ".join(f"{end.path} ({end.before})" for end in ends)
    return Question(
        key=f"fmr.end-time@{urn}",
        rule="fmr.end-time",
        urn=str(urn),
        question=(
            f"FMR serves an end time as its period's first second, so {urn.agency}:{urn.id}'s ranges lose all of "
            f"their last period ({listed}). Send each end as its period's last second?"
        ),
        options=(
            Option(
                id="instant",
                consequence="each end sent as its period's last second, which FMR serves as sent",
                edits=(Transform(urn=urn, name="fmr.end-time"),),
            ),
            Option(
                id="keep",
                consequence="sent; FMR serves each end as its period's first second",
                edits=(),
                read_back=ends,
            ),
        ),
        recommended="instant",
    )


def _end_instants(artefact: SupportsUrn) -> MaintainableArtefact:
    """*artefact* with each ``endTime`` that names a period rewritten as the period's last second."""
    body = to_xml(StructureMessage.containing(artefact), version="3.0", allow={"non-ncname-parent"}, validate=False)
    root = etree.fromstring(body)
    for element in root.iter():
        end = element.get("endTime")
        bounds = period_bounds(end) if end is not None else None
        if bounds is not None:
            element.set("endTime", bounds[1])
    read = parse(etree.tostring(root))
    urn = str(artefact_urn(artefact))
    for candidate in read.all_artefacts() if isinstance(read, StructureMessage) else []:
        if str(artefact_urn(candidate)) == urn:
            return candidate
    msg = f"{urn} was not read back after its end times were rewritten"
    raise ValueError(msg)


#: The transform `fmr.end-time`'s ``instant`` names.
TRANSFORMS: dict[str, Callable[[SupportsUrn], SupportsUrn]] = {"fmr.end-time": _end_instants}
