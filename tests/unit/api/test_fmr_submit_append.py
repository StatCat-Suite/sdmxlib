"""`FmrRegistry.submit(action="append")`: agency schemes added to, and a refused replacement named."""

import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.api.submit import merged, results_of
from sdmxlib.model.organisation import Agency, AgencyScheme

pytestmark = pytest.mark.unit

_SUBMIT = "https://fmr.example.org/ws/secure/sdmxapi/rest/"
_ROOT = "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=SDMX:AGENCIES(1.0)"
_SUB = "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=AG:AGENCIES(1.0)"
_CL = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=NEW:CL(1.0.0)"


def _scheme(maintainer: str, *ids: str, name: str = "sent") -> AgencyScheme:
    return AgencyScheme(
        id="AGENCIES",
        maintainer=maintainer,
        name={"en": name},
        agencies=[Agency(id=i, name={"en": f"{name} {i}"}) for i in ids],
    )


def _codelist() -> sl.Codelist:
    return sl.Codelist(
        id="CL", maintainer="NEW", version="1.0.0", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


type Posted = tuple[str, dict[str, list[str]]]


def _fmr(holding: list[AgencyScheme], posts: list[Posted], reads: list[str]) -> sl.FmrRegistry:
    """An FMR serving the schemes in *holding* and accepting every POST, recording the action and what each carried."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            reads.append(request.url.path)
            served = [s for s in holding if f"/agencyscheme/{s.agency_id}/AGENCIES/" in request.url.path]
            if not served:
                return httpx2.Response(404)
            return httpx2.Response(200, content=sl.to_xml(sl.StructureMessage.containing(*served), version="3.0"))
        message = sl.parse(request.content)
        assert isinstance(message, sl.StructureMessage)
        carried = {
            str(a.urn): [agency.id for agency in a.agencies] if isinstance(a, AgencyScheme) else []
            for a in message.all_artefacts()
        }
        posts.append((request.headers["ACTION"], carried))
        results = "".join(
            f'<SubmissionResult><URN>{urn}</URN><StatusMessage status="Success"/></SubmissionResult>' for urn in carried
        )
        return httpx2.Response(200, content=f"<RegistryInterface>{results}</RegistryInterface>".encode())

    return sl.FmrRegistry(
        "https://fmr.example.org/sdmx/v2", submit_url=_SUBMIT, transport=httpx2.MockTransport(handler)
    )


def test_append_adds_new_agencies_to_the_held_root_scheme_under_replace():
    posts: list[Posted] = []
    held = _scheme("SDMX", "SDMX", "ESTAT", name="held")
    with _fmr([held], posts, []) as fmr:
        report = fmr.submit(
            sl.StructureMessage.containing(_scheme("SDMX", "ESTAT", "NEW"), _codelist()), action="append"
        )
    # FMR adds the agencies sent to its own SDMX:AGENCIES, so only the new one goes.
    assert posts == [("REPLACE", {_ROOT: ["NEW"]}), ("APPEND", {_CL: []})]
    assert report.accepted == (_ROOT, _CL)


def test_append_sends_a_held_sub_agency_scheme_whole_with_the_agencies_it_lacked():
    posts: list[Posted] = []
    with _fmr([_scheme("AG", "S1", "S2", name="held")], posts, []) as fmr:
        fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S2", "S3")), action="append")
    # FMR replaces any other agency scheme whole, so the held agencies go with the new one.
    assert posts == [("REPLACE", {_SUB: ["S1", "S2", "S3"]})]


def test_an_agency_both_schemes_declare_stays_as_the_registry_holds_it():
    held = _scheme("AG", "S1", name="held")
    adding = merged(_scheme("AG", "S1", "S2"), held)
    assert adding is not None
    assert adding.name["en"].text == "held"
    assert [(agency.id, agency.name["en"].text) for agency in adding.agencies] == [("S1", "held S1"), ("S2", "sent S2")]


def test_append_posts_nothing_for_a_scheme_whose_agencies_the_registry_declares():
    posts: list[Posted] = []
    with _fmr([_scheme("AG", "S1", "S2")], posts, []) as fmr:
        report = fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S1")), action="append")
    assert posts == []
    assert report.unchanged == (_SUB,)


def test_append_appends_an_agency_scheme_the_registry_lacks():
    posts: list[Posted] = []
    with _fmr([], posts, []) as fmr:
        fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S1")), action="append")
    assert posts == [("APPEND", {_SUB: ["S1"]})]


def test_append_reads_the_held_scheme_from_the_registry_each_time():
    """A cached scheme would drop the agencies added since it was read."""
    posts: list[Posted] = []
    reads: list[str] = []
    holding = [_scheme("AG", "S1")]
    with _fmr(holding, posts, reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S2")), action="append")
        holding[0] = _scheme("AG", "S1", "S2", "OTHER")
        fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S3")), action="append")
    assert len(reads) == 2
    assert posts[1] == ("REPLACE", {_SUB: ["S1", "S2", "OTHER", "S3"]})


def test_append_of_one_document_sends_the_agency_schemes_first_and_apart():
    posts: list[Posted] = []
    with _fmr([_scheme("SDMX", "SDMX")], posts, []) as fmr:
        report = fmr.submit(
            sl.StructureMessage.containing(_scheme("SDMX", "NEW"), _codelist()), action="append", granularity="message"
        )
    assert posts == [("REPLACE", {_ROOT: ["NEW"]}), ("APPEND", {_CL: []})]
    assert [result.urn for result in report.results] == [_ROOT, _CL]


def test_only_holds_an_agency_scheme_back_from_an_append():
    posts: list[Posted] = []
    reads: list[str] = []
    with _fmr([_scheme("SDMX", "SDMX")], posts, reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_scheme("SDMX", "NEW"), _codelist()), action="append", only=[_CL])
    assert posts == [("APPEND", {_CL: []})]
    assert reads == []


def test_replace_sends_an_agency_scheme_as_it_is():
    posts: list[Posted] = []
    reads: list[str] = []
    with _fmr([_scheme("AG", "S1")], posts, reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_scheme("AG", "S2")))
    assert posts == [("REPLACE", {_SUB: ["S2"]})]
    assert reads == []


_REFUSAL = (
    b'<message:Error xmlns:message="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/message" '
    b'xmlns:com="http://www.sdmx.org/resources/sdmxml/schemas/v2_1/common"><message:ErrorMessage code="400">'
    b"<com:Text>Can not process submission with action APPEND as it is attempting to REPLACE the structure "
    b"'urn:sdmx:org.sdmx.infomodel.codelist.Codelist=NEW:CL(1.0.0)'.  Change action to REPLACE for submission "
    b"to succeed.</com:Text></message:ErrorMessage></message:Error>"
)


def test_a_refused_append_names_the_held_artefact_it_would_replace():
    sent = _CL.replace("1.0.0", "1.1.0")
    (result,) = results_of(httpx2.Response(400, content=_REFUSAL), [sent])
    assert result.status == "refused"
    assert result.replaces == _CL


def test_another_refusal_names_no_replaced_artefact():
    body = _REFUSAL.replace(
        b"Can not process submission with action APPEND as it is attempting to REPLACE", b"Could not resolve"
    )
    (result,) = results_of(httpx2.Response(400, content=body), [_CL])
    assert result.status == "refused"
    assert result.replaces is None
