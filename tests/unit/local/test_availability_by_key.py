"""`availability(flow, key=)` on a local and a REST registry, one call meaning one thing.

The local answer is computed over `test_builders_component_availability_stored`'s
twelve rows, which are not a full cross product, so a key changes what the
other dimensions hold. The REST answer is served by a mock provider, once per
form a provider may answer in: SDMX-ML 3.1's `AvailabilityConstraint`, and
3.0's and 2.1's Actual data constraint.
"""

from collections.abc import Callable, Iterator
from pathlib import Path

import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.local.registry import EditionRegistry
from sdmxlib.model.constraint import AvailabilityConstraint, ConstraintType
from sdmxlib.query._rest import availability_key
from tests.unit.builders.test_builders_component_availability_stored import _CONCEPTS, _DSD, _FLOW, store

pytestmark = pytest.mark.unit

__all__ = ["store"]


def _held(availability: AvailabilityConstraint | None) -> dict[str, set[str]]:
    """Each component's values in the availability's one region."""
    assert availability is not None
    region = availability.region
    return {
        selection.dimension_id if isinstance(selection, sl.KeyValue) else selection.component_id: {
            v.value for v in selection.values
        }
        for selection in (*region.keys, *region.components)
    }


# ── the key ──────────────────────────────────────────────────────────────


def test_a_key_is_dotted_in_slot_order_with_its_values_joined():
    assert availability_key(_DSD, {"GENDER": "1", "FREQ": ["Q", "A"]}, "2.1") == "A+Q..1"


def test_a_string_value_is_one_value_never_its_letters():
    """`"CA"` is Canada; iterated, it would be `C+A`."""
    # The trap is #261's.
    assert availability_key(_DSD, {"REF_AREA": "CA"}, "2.1") == ".CA."


@pytest.mark.parametrize("key", [None, {}, {"FREQ": []}])
def test_a_key_that_narrows_nothing_is_all(key: dict[str, list[str]] | None):
    assert availability_key(_DSD, key, "2.1") == "all"


def test_a_key_naming_no_key_dimension_is_refused():
    with pytest.raises(ValueError, match=r"\['OBS_STATUS'\] are not key dimensions of DSD"):
        availability_key(_DSD, {"OBS_STATUS": "A"}, "2.1")


# ── the local registry ───────────────────────────────────────────────────


@pytest.fixture
def bundle(store: Path) -> Iterator[EditionRegistry]:
    with EditionRegistry(store) as reg:
        yield reg


def test_a_key_narrows_what_every_other_dimension_holds(bundle: EditionRegistry):
    """Mexico is annual and total-only: the key decides each other dimension's values."""
    held = _held(bundle.availability(_FLOW, key={"REF_AREA": "MX"}))
    assert held == {"FREQ": {"A"}, "REF_AREA": {"MX"}, "GENDER": {"_T"}}


def test_without_a_key_the_stored_answer_is_read(bundle: EditionRegistry):
    held = _held(bundle.availability(_FLOW))
    assert held == {"FREQ": {"A", "Q"}, "REF_AREA": {"CA", "US", "MX"}, "GENDER": {"_T", "1", "2"}}


def test_a_flow_bound_nowhere_has_no_availability(bundle: EditionRegistry):
    other = sl.Dataflow.urn_for(agency="SDMX", id="ELSEWHERE", version="1.0")
    assert bundle.availability(other, key={"FREQ": "A"}) is None


# ── the REST registry ────────────────────────────────────────────────────


def _actual(dsd: sl.DataStructure) -> sl.DataConstraint:
    return sl.DataConstraint(
        id="AVAIL",
        maintainer="SDMX",
        name={"en": "availability"},
        constraint_type=ConstraintType.ACTUAL,
        attachment=sl.ConstraintAttachment(dataflows=[sl.Ref.to(_FLOW)]),
        regions=[sl.CubeRegion(keys=[sl.KeyValue(dimension_id=d.id, values=["A"]) for d in dsd.dimensions[:1]])],
    )


def _structures(version: str) -> bytes:
    msg = sl.StructureMessage(concept_schemes=[_CONCEPTS], data_structures=[_DSD], dataflows=[_FLOW])
    return sl.to_xml(msg, version=version, validate=False)


def _provider(answer: Callable[[], httpx2.Response], seen: list[httpx2.URL], version: str):
    def handler(request: httpx2.Request) -> httpx2.Response:
        if "availab" in request.url.path:
            seen.append(request.url)
            return answer()
        return httpx2.Response(200, content=_structures(version), headers={"content-type": "application/xml"})

    return httpx2.MockTransport(handler)


def _xml(msg: sl.StructureMessage, version: str) -> Callable[[], httpx2.Response]:
    body = sl.to_xml(msg, version=version, validate=False)
    return lambda: httpx2.Response(200, content=body, headers={"content-type": "application/xml"})


@pytest.mark.parametrize(
    ("api", "answer_version", "path"),
    [
        ("3.0", "3.0", "/s/availability/dataflow/SDMX/F/1.0/A..1/all"),
        ("3.0", "3.1", "/s/availability/dataflow/SDMX/F/1.0/A..1/all"),
        ("2.1", "2.1", "/s/availableconstraint/SDMX,F,1.0/A..1/all/all"),
    ],
)
def test_a_provider_is_asked_the_key_and_its_answer_read_in_each_form(api: str, answer_version: str, path: str):
    """3.1 answers an `AvailabilityConstraint`; 3.0 and 2.1 an Actual constraint, which converts to one."""
    constraint = _actual(_DSD)
    if answer_version == "3.1":
        answer = sl.StructureMessage(availability_constraints=[constraint.to_availability_constraint()])
    else:
        answer = sl.StructureMessage(constraints=[constraint])
    seen: list[httpx2.URL] = []
    transport = _provider(_xml(answer, answer_version), seen, api)
    with sl.RestRegistry("https://x.test/s", id="SDMX", api=api, transport=transport) as reg:
        found = reg.availability(_FLOW.urn, key={"FREQ": "A", "GENDER": "1"})
    (url,) = seen
    assert (url.path, url.params.get("mode")) == (path, "exact")
    assert found == constraint.to_availability_constraint()


def test_no_results_found_is_no_availability():
    """A 404 is SDMX-REST's "no results found": no data matches the key."""
    transport = _provider(lambda: httpx2.Response(404), [], "3.0")
    with sl.RestRegistry("https://x.test/s", id="SDMX", api="3.0", transport=transport) as reg:
        assert reg.availability(_FLOW.urn, key={"FREQ": "M"}) is None


def test_an_answer_with_no_availability_is_refused():
    allowed = sl.DataConstraint(id="ALLOWED", maintainer="SDMX", name={"en": "allowed"})
    transport = _provider(_xml(sl.StructureMessage(constraints=[allowed]), "3.0"), [], "3.0")
    with (
        sl.RestRegistry("https://x.test/s", id="SDMX", api="3.0", transport=transport) as reg,
        pytest.raises(ValueError, match="holds 0 availabilities, not one"),
    ):
        reg.availability(_FLOW.urn)
