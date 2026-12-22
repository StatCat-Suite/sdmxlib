"""`FmrRegistry.submit` drops what the registry read before it, so a read after it asks FMR again."""

import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.model.registry import SupportsGet
from tests.support.narrow import present

pytestmark = pytest.mark.unit

_SUBMIT = "https://fmr.example.org/ws/secure/sdmxapi/rest/"


def _codelist(name: str, id_: str = "CL_STALE_READ") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer="AG", version="1.0.0-draft", name={"en": name}, codes=[sl.Code(id="A", name={"en": "A"})]
    )


def _fmr(reads: list[str], *, refuse: bool = False, store: sl.LocalRegistry | None = None) -> sl.FmrRegistry:
    """An FMR that holds each codelist posted to it and serves the one a GET names, recording each GET's path."""
    holding: dict[str, sl.Codelist] = {}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method == "GET":
            reads.append(request.url.path)
            served = [held for id_, held in holding.items() if f"/{id_}/" in request.url.path]
            if not served:
                return httpx2.Response(404)
            return httpx2.Response(200, content=sl.to_xml(sl.StructureMessage.containing(*served), version="3.0"))
        if refuse:
            return httpx2.Response(400, content=b"<Error><Text>refused</Text></Error>")
        message = sl.parse(request.content)
        assert isinstance(message, sl.StructureMessage)
        holding.update({codelist.id: codelist for codelist in message.codelists})
        results = "".join(
            f'<SubmissionResult><URN>{codelist.urn}</URN><StatusMessage status="Success"/></SubmissionResult>'
            for codelist in message.codelists
        )
        return httpx2.Response(200, content=f"<RegistryInterface>{results}</RegistryInterface>".encode())

    return sl.FmrRegistry(
        "https://fmr.example.org/sdmx/v2",
        submit_url=_SUBMIT,
        transport=httpx2.MockTransport(handler),
        id="fmr" if store is not None else None,
        store=store,
    )


_URN = sl.Codelist.urn_for(agency="AG", id="CL_STALE_READ", version="1.0.0-draft")
_OTHER = sl.Codelist.urn_for(agency="AG", id="CL_OTHER", version="1.0.0-draft")


def _name(fmr: sl.FmrRegistry) -> str:
    return present(_read(fmr, _URN)).name["en"].text


def _read(fmr: SupportsGet, urn: sl.SdmxUrn[sl.Codelist]) -> sl.Codelist | None:
    """`fmr.get(urn)`, through the protocol `SubmissionReport.verify` reads a registry by."""
    return fmr.get(urn)


def test_a_read_after_a_submit_returns_what_the_submit_sent():
    reads: list[str] = []
    with _fmr(reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_codelist("before")))
        assert _name(fmr) == "before"
        fmr.submit(sl.StructureMessage.containing(_codelist("after")))
        assert _name(fmr) == "after"
    assert len(reads) == 2


def test_a_second_read_with_no_submit_between_asks_fmr_once():
    """The discrimination check for the test above: the copy read is held until a submit."""
    reads: list[str] = []
    with _fmr(reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_codelist("before")))
        assert _name(fmr) == "before"
        assert _name(fmr) == "before"
    assert len(reads) == 1


def test_a_submit_drops_what_was_read_of_an_artefact_it_did_not_send():
    """FMR rewrites artefacts a submit did not carry, an agency scheme for one."""
    reads: list[str] = []
    other = _codelist("other", "CL_OTHER")
    with _fmr(reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(other))
        assert _OTHER not in fmr
        first = _read(fmr, _OTHER)
        assert _OTHER in fmr
        fmr.submit(sl.StructureMessage.containing(_codelist("after")))
        assert _OTHER not in fmr
        again = _read(fmr, _OTHER)
        assert (first, again) == (other, other)
    assert len(reads) == 2


def test_a_refused_submit_drops_what_was_read_too():
    reads: list[str] = []
    with _fmr(reads) as fmr:
        fmr.submit(sl.StructureMessage.containing(_codelist("before")))
        assert _name(fmr) == "before"
    with _fmr(reads, refuse=True) as refusing:
        refusing.load(sl.to_xml(sl.StructureMessage.containing(_codelist("loaded")), version="3.0"))
        assert _URN in refusing
        report = refusing.submit(sl.StructureMessage.containing(_codelist("after")))
        assert [result.status for result in report.results] == ["refused"]
        assert _URN not in refusing


def test_a_read_after_a_submit_replaces_the_copy_in_the_store():
    reads: list[str] = []
    with sl.LocalRegistry(":memory:") as store, _fmr(reads, store=store) as fmr:
        fmr.submit(sl.StructureMessage.containing(_codelist("before")))
        assert _name(fmr) == "before"
        assert present(store.get(_URN)).name["en"].text == "before"
        fmr.submit(sl.StructureMessage.containing(_codelist("after")))
        assert _URN not in fmr
        assert _name(fmr) == "after"
        assert present(store.get(_URN)).name["en"].text == "after"
    assert len(reads) == 2
