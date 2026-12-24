"""`FmrRegistry.submit` against FMR 12.5.0, replayed from cassettes.

Recorded against a local FMR (`bench/fmr/README.md`, the ``fmr-12.5``
container on port 8081), never a public registry: submitting writes. Each test
first adds agency ``AG`` to FMR's own ``SDMX:AGENCIES``, so a test stands
alone.

To re-record against a fresh container:
``pytest tests/integration/test_fmr_submit.py --record-mode=all``.
"""

from collections.abc import Callable

import attrs
import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.api.submit import (
    SubmissionNotHeldError,
    SubmissionReport,
    SubmissionResult,
    results_of,
    submit_url,
    with_follows,
    with_held,
)
from sdmxlib.migration import Target
from sdmxlib.model._order import submission_order
from sdmxlib.model.urn import SdmxUrn
from tests.support.fmr_oracle import DEMO_AGENCIES
from tests.support.narrow import present

pytestmark = pytest.mark.integration

registry_rules = pytest.importorskip("bench.fmr.registry_rules")
_build_base: Callable[[], sl.StructureMessage] = registry_rules.base
_build_actual: Callable[[sl.StructureMessage], sl.StructureMessage] = registry_rules.actual

_ENDPOINT = "http://127.0.0.1:8081/ws/public/sdmxapi/rest"
_TARGET = Target.fmr("12.5.0")


@pytest.fixture(scope="module")
def vcr_config() -> dict[str, object]:
    """The integration matchers, and no Authorization header in a cassette."""
    return {"match_on": ["method", "scheme", "host", "port", "path", "query"], "filter_headers": ["authorization"]}


def _fmr() -> sl.FmrRegistry:
    return sl.FmrRegistry(_ENDPOINT, auth=("root", "password"))


def _with_agency(fmr: sl.FmrRegistry) -> None:
    """FMR's SDMX:AGENCIES, with AG added, submitted back."""
    # A local first: pyrefly does not solve `present(fmr.get(...))` through the generic call.
    held = fmr.get(sl.AgencyScheme.urn_for(agency="SDMX", id="AGENCIES", version="1.0"))
    agencies = present(held)
    # The cassette's FMR ran with the image's demo data.
    assert set(agencies.agencies.ids()) - {"AG"} == DEMO_AGENCIES | {"SDMX"}
    if "AG" not in agencies.agencies.ids():
        agencies = agencies.add(sl.Agency(id="AG", name={"en": "test agency"}))
    report = fmr.submit(sl.StructureMessage(agency_schemes=[agencies]), target=_TARGET)
    assert report.refused == ()


def _base() -> sl.StructureMessage:
    return _build_base()


@pytest.mark.vcr
def test_each_artefact_is_accepted_and_read_back(monkeypatch: pytest.MonkeyPatch):
    with _fmr() as fmr:
        _with_agency(fmr)
        bodies = _sent_bodies(fmr, monkeypatch)
        report = fmr.submit(_base(), target=_TARGET)
        assert len(report.accepted) == 5
        assert report.refused == ()
        report.verify(fmr)
    # The MSD's metadata attribute, 0..1, goes with the maxOccurs FMR reads as unbounded when absent (GH-443).
    (msd,) = [body for body in bodies if b"<str:MetadataStructure " in body]
    assert b'<str:MetadataAttribute id="MA" minOccurs="0" maxOccurs="1">' in msd


def _sent_bodies(fmr: sl.FmrRegistry, monkeypatch: pytest.MonkeyPatch) -> list[bytes]:
    """The documents *fmr* posts from now on, collected as they are sent."""
    bodies: list[bytes] = []
    post = fmr._client.post_structures

    def recording(url: str, body: bytes, *, action: str) -> httpx2.Response:
        bodies.append(body)
        return post(url, body, action=action)

    monkeypatch.setattr(fmr._client, "post_structures", recording)
    return bodies


@pytest.mark.vcr
def test_resubmitting_what_fmr_holds_is_unchanged():
    with _fmr() as fmr:
        _with_agency(fmr)
        fmr.submit(_base(), target=_TARGET)
        again = fmr.submit(_base(), target=_TARGET)
    assert len(again.unchanged) == 5
    assert again.accepted == ()


@pytest.mark.vcr
def test_a_refusal_names_its_artefact_and_the_rest_load():
    base = _base()
    actual = _build_actual(base)
    with _fmr() as fmr:
        _with_agency(fmr)
        report = fmr.submit(attrs.evolve(base, constraints=actual.constraints), target=_TARGET)
    (refused,) = report.refused
    assert refused.urn.endswith("DataConstraint=AG:CC_ACTUAL(1.0.0)")
    assert refused.reason == "Submission of DataConstraints with Role specified as 'Actual' is not supported"
    assert len(report.accepted) + len(report.unchanged) == 5


@pytest.mark.vcr
def test_a_message_submission_refuses_everything_for_one_problem():
    """Discrimination: the same content as one message gets one verdict for all of it."""
    base = _base()
    actual = _build_actual(base)
    with _fmr() as fmr:
        _with_agency(fmr)
        report = fmr.submit(attrs.evolve(base, constraints=actual.constraints), target=_TARGET, granularity="message")
    assert len(report.results) == 6
    assert {result.status for result in report.results} <= {"refused", "unchanged"}
    assert any("Actual" in (result.reason or "") for result in report.refused)


def _unresolvable() -> sl.StructureMessage:
    """A concept scheme of an agency FMR does not declare, and a DSD and flow built on it."""
    concepts = sl.ConceptScheme(
        id="CS_NOPE",
        maintainer="NOPE",
        version="1.0.0",
        name={"en": "c"},
        concepts=[sl.Concept(id=c, name={"en": c}) for c in ("D1", "OBS")],
    )
    dsd = sl.DataStructure(
        id="DSD_NOPE",
        maintainer="AG",
        version="1.0.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D1", concept=concepts.ref_to("D1"), local_representation=sl.Facet(type="String"))],
        measures=[sl.Measure(id="OBS", concept=concepts.ref_to("OBS"), local_representation=sl.Facet(type="Double"))],
    )
    flow = sl.Dataflow(id="DF_NOPE", maintainer="AG", version="1.0.0", name={"en": "f"}, structure=sl.Ref.to(dsd))
    return sl.StructureMessage(concept_schemes=[concepts], data_structures=[dsd], dataflows=[flow])


@pytest.mark.vcr
def test_a_refusal_names_the_refusal_it_follows():
    """The DSD quotes a Concept of the refused scheme, the flow quotes the refused DSD."""
    # The FMR finding is in GH-481.
    msg = _unresolvable()
    with _fmr() as fmr:
        _with_agency(fmr)
        report = fmr.submit(msg, target=_TARGET)
    by_id = {SdmxUrn.parse(result.urn).id: result for result in report.refused}
    assert set(by_id) == {"CS_NOPE", "DSD_NOPE", "DF_NOPE"}
    assert by_id["CS_NOPE"].follows is None
    assert by_id["DSD_NOPE"].follows == by_id["CS_NOPE"].urn
    assert by_id["DF_NOPE"].follows == by_id["DSD_NOPE"].urn


@pytest.mark.vcr
def test_an_upper_cased_id_names_the_urn_fmr_holds():
    """FMR holds ``cl_held`` as ``CL_HELD``, whether the submission creates it or finds it unchanged."""
    # The FMR finding is in GH-481.
    codes = sl.Codelist(
        id="cl_held", maintainer="AG", version="1.0.0", name={"en": "c"}, codes=[sl.Code(id="X", name={"en": "x"})]
    )
    msg = sl.StructureMessage(codelists=[codes])
    with _fmr() as fmr:
        _with_agency(fmr)
        first = fmr.submit(msg, target=_TARGET)
        again = fmr.submit(msg, target=_TARGET)
        first.verify(fmr)
    upper = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_HELD(1.0.0)"
    (result,) = first.results
    assert result.urn == str(sl.artefact_urn(codes))
    assert result.held == upper
    (unchanged,) = again.results
    assert (unchanged.status, unchanged.held) == ("unchanged", upper)


# ── Offline ────────────────────────────────────────────────────────────────


def _interface(*results: tuple[str, str, str | None]) -> httpx2.Response:
    """A ``RegistryInterface`` holding one SubmissionResult per (urn, status, text)."""
    parts = []
    for urn, status, text in results:
        message = f"<reg:MessageText><com:Text>{text}</com:Text></reg:MessageText>" if text else ""
        parts.append(
            "<reg:SubmissionResult><reg:SubmittedStructure><reg:MaintainableObject>"
            f"<URN>{urn}</URN></reg:MaintainableObject></reg:SubmittedStructure>"
            f'<reg:StatusMessage status="{status}">{message}</reg:StatusMessage></reg:SubmissionResult>'
        )
    body = (
        '<message:RegistryInterface xmlns:message="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message" '
        'xmlns:com="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common" '
        'xmlns:reg="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/registry">'
        f"<message:SubmitStructureResponse>{''.join(parts)}</message:SubmitStructureResponse></message:RegistryInterface>"
    )
    return httpx2.Response(200, content=body.encode())


_CL = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:{}(1.0.0)"
_CS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS(1.0.0)"
_DSD = "urn:sdmx:org.sdmx.infomodel.datastructure.DataStructure=AG:DSD(1.0.0)"
_QUOTING_CONCEPT = (
    "Could not resolve reference from structure Measure 'AG:DSD(1.0.0).OBS' to structure Concept "
    "'urn:sdmx:org.sdmx.infomodel.conceptscheme.Concept=AG:CS(1.0.0).OBS'"
)


def test_a_result_fmr_names_by_its_upper_cased_id_is_matched_to_the_urn_sent():
    """FMR 12.5.0's answer to ``AG:cl_low``, as recorded: a Success naming ``AG:CL_LOW``."""
    (result,) = results_of(_interface((_CL.format("CL_LOW"), "Success", None)), [_CL.format("cl_low")])
    assert result == SubmissionResult(urn=_CL.format("cl_low"), status="accepted", held=_CL.format("CL_LOW"))


def test_a_result_under_the_urn_sent_holds_no_other():
    """Discrimination for the case-insensitive match: an id already upper-case has no held URN."""
    (result,) = results_of(_interface((_CL.format("CL"), "Success", None)), [_CL.format("CL")])
    assert result == SubmissionResult(urn=_CL.format("CL"), status="accepted")


def test_a_refusal_quoting_an_item_follows_the_refused_scheme_that_owns_it():
    results = results_of(
        _interface((_CS, "Failure", "Concept Scheme refused"), (_DSD, "Failure", _QUOTING_CONCEPT)), [_CS, _DSD]
    )
    cs, dsd = with_follows(results)
    assert cs.follows is None
    assert dsd.follows == _CS


def test_a_refusal_quoting_an_artefact_not_refused_here_is_its_own():
    """Sabotage: the scheme the DSD quotes was accepted, so the DSD's refusal follows nothing."""
    results = results_of(_interface((_CS, "Success", None), (_DSD, "Failure", _QUOTING_CONCEPT)), [_CS, _DSD])
    assert [result.follows for result in with_follows(results)] == [None, None]


def test_a_refusal_quoting_its_own_urn_follows_nothing():
    own = f"Semantically versioned structure can not be modified: '{_DSD}'"
    (result,) = with_follows(results_of(_interface((_DSD, "Failure", own)), [_DSD]))
    assert result.follows is None


def test_an_unchanged_lower_case_id_is_read_back_upper_cased():
    held = sl.Codelist(id="CL_LOW", maintainer="AG", version="1.0.0", name={"en": "c"})
    registry = sl.InMemoryRegistry()
    registry.add(held)
    sent = [
        SubmissionResult(urn=_CL.format("cl_low"), status="unchanged"),
        SubmissionResult(urn=_CL.format("cl_gone"), status="unchanged"),
        SubmissionResult(urn=_CL.format("CL_LOW"), status="unchanged"),
    ]
    assert [result.held for result in with_held(sent, registry)] == [_CL.format("CL_LOW"), None, None]


def test_verify_reads_an_artefact_back_under_the_urn_held():
    held = sl.Codelist(id="CL_LOW", maintainer="AG", version="1.0.0", name={"en": "c"})
    registry = sl.InMemoryRegistry()
    registry.add(held)
    accepted = SubmissionResult(urn=_CL.format("cl_low"), status="accepted", held=_CL.format("CL_LOW"))
    SubmissionReport((accepted,)).verify(registry)
    with pytest.raises(SubmissionNotHeldError, match="cl_low"):
        SubmissionReport((SubmissionResult(urn=_CL.format("cl_low"), status="accepted"),)).verify(registry)


def test_the_submission_url_is_derived_from_a_public_endpoint():
    assert submit_url(_ENDPOINT) == "http://127.0.0.1:8081/ws/secure/sdmxapi/rest/"
    with pytest.raises(ValueError, match="pass submit_url= to FmrRegistry"):
        submit_url("https://registry.sdmx.org/sdmx/v2")


def test_the_global_registry_cannot_be_submitted_to_without_a_url():
    with sl.FmrRegistry() as fmr, pytest.raises(ValueError, match="has no /ws/public/"):
        fmr.submit(_base())


def test_the_order_loads_what_is_referenced_and_the_declaring_scheme_first():
    base = _base()
    agencies = sl.AgencyScheme(id="AGENCIES", maintainer="SDMX", name={"en": "a"}).add(
        sl.Agency(id="AG", name={"en": "ag"})
    )
    later = attrs.evolve(base.codelists[0], version="2.0.0")
    msg = attrs.evolve(base, agency_schemes=[agencies], codelists=[later, base.codelists[0]])
    order = [f"{a.sdmx_class}:{a.id}({a.version})" for a in submission_order(msg)]
    assert order[0] == "AgencyScheme:AGENCIES(1.0)"
    assert order.index("Codelist:CL(1.0.0)") < order.index("Codelist:CL(2.0.0)")
    assert order.index("ConceptScheme:CS(1.0.0)") < order.index("DataStructure:DSD(1.0.0)")
    assert order.index("DataStructure:DSD(1.0.0)") < order.index("Dataflow:DF(1.0.0)")


def test_verify_names_what_the_registry_does_not_serve():
    kept = sl.Codelist(id="KEPT", maintainer="AG", version="1.0.0", name={"en": "k"})
    holds = sl.InMemoryRegistry()
    holds.add(kept)
    report = SubmissionReport(
        (
            SubmissionResult(urn=str(sl.artefact_urn(kept)), status="accepted"),
            SubmissionResult(urn="urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:GONE(1.0.0)", status="accepted"),
        )
    )
    with pytest.raises(
        SubmissionNotHeldError, match=r"^1 artefact\(s\) reported accepted and not served: .*GONE\(1\.0\.0\)$"
    ):
        report.verify(holds)
