"""`RestRegistry.allowed_codes`: the constraints on a flow, its DSD and its agreements, read over REST (GH-491).

A provider answers ``references=all`` on a dataflow with what refers to the
flow, its constraints and provision agreements, and what it references. A
constraint on the DSD refers to the DSD, and one on a provision agreement
refers to the agreement, so neither arrives with the flow. Each request here
gets only what a provider would answer it with, so the test fails unless the
registry asks for the DSD's and the agreement's parents too.
"""

import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.model.provision import ProvisionAgreement
from tests.unit.model.test_allowed_codes import _artefacts

pytestmark = pytest.mark.unit


def _served() -> tuple[sl.Dataflow, dict[str, bytes]]:
    """The flow, and the answer to each request by the resource it asks for."""
    flow, artefacts = _artefacts()
    by_id = {getattr(artefact, "id", ""): artefact for artefact in artefacts}
    codelists = [a for a in artefacts if isinstance(a, sl.Codelist)]
    dsd = by_id["DSD"]
    agreement = by_id["PA"]
    assert isinstance(dsd, sl.DataStructure)
    assert isinstance(agreement, ProvisionAgreement)

    def message(*held: object) -> bytes:
        return sl.to_xml(
            sl.StructureMessage(
                codelists=[a for a in held if isinstance(a, sl.Codelist)],
                data_structures=[a for a in held if isinstance(a, sl.DataStructure)],
                dataflows=[a for a in held if isinstance(a, sl.Dataflow)],
                provision_agreements=[a for a in held if isinstance(a, ProvisionAgreement)],
                constraints=[a for a in held if isinstance(a, sl.DataConstraint)],
            ),
            version="3.0",
            validate=False,
        )

    return flow, {
        "dataflow": message(flow, dsd, *codelists, agreement, by_id["ON_FLOW"], by_id["ACTUAL"]),
        "datastructure": message(dsd, flow, by_id["OTHER"], by_id["ON_DSD"]),
        "provisionagreement": message(agreement, by_id["ON_PA"]),
    }


def test_the_constraints_on_the_flow_its_dsd_and_its_agreement_are_read_and_applied():
    flow, answers = _served()
    seen: list[tuple[str, str]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        resource = next(part for part in request.url.path.split("/") if part in answers)
        seen.append((resource, request.url.params.get("references", "")))
        return httpx2.Response(200, content=answers[resource], headers={"content-type": "application/xml"})

    with sl.RestRegistry("https://x.test/s", id="AG", api="3.0", transport=httpx2.MockTransport(handler)) as reg:
        assert reg.allowed_codes(flow) == {"REF_AREA": frozenset({"CA", "US"})}
        assert reg.allowed_codes(flow) == {"REF_AREA": frozenset({"CA", "US"})}

    assert seen == [("dataflow", "all"), ("datastructure", "parents"), ("provisionagreement", "parents")]
