"""`FmrRegistry.submit(replace=...)`: an append that sends the artefacts named under ``REPLACE``."""

import httpx2
import pytest

import sdmxlib as sl

pytestmark = pytest.mark.unit

_SUBMIT = "https://fmr.example.org/ws/secure/sdmxapi/rest/"
_CL = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL(1.1.0)"
_CS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS(1.0.0)"
_OTHER = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_OTHER(1.0.0)"


def _codelist(id_: str, version: str) -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer="AG", name={"en": "cl"}, version=version, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _message() -> sl.StructureMessage:
    """A concept scheme, the codelist its concept takes, which goes first, and another codelist."""
    codelist = _codelist("CL", "1.1.0")
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        name={"en": "cs"},
        version="1.0.0",
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )
    return sl.StructureMessage(concept_schemes=[scheme], codelists=[codelist, _codelist("CL_OTHER", "1.0.0")])


def _submitting(sent: list[tuple[str, str]]) -> sl.FmrRegistry:
    """An FMR that accepts every POST, recording each one's ``ACTION`` and the URN it carried."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        posted = sl.parse(request.content)
        assert isinstance(posted, sl.StructureMessage)
        urns = [str(sl.artefact_urn(a)) for a in posted.all_artefacts()]
        sent.extend((request.headers["ACTION"], urn) for urn in urns)
        results = "".join(
            f'<SubmissionResult><URN>{urn}</URN><StatusMessage status="Success"/></SubmissionResult>' for urn in urns
        )
        return httpx2.Response(200, content=f"<RegistryInterface>{results}</RegistryInterface>".encode())

    return sl.FmrRegistry(
        "https://fmr.example.org/sdmx/v2", submit_url=_SUBMIT, transport=httpx2.MockTransport(handler)
    )


def test_replace_sends_the_artefacts_it_names_under_replace_in_their_place():
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        report = fmr.submit(_message(), action="append", replace=[_CL])
    assert sent == [("REPLACE", _CL), ("APPEND", _OTHER), ("APPEND", _CS)]
    assert [result.urn for result in report.results] == [_CL, _OTHER, _CS]


def test_an_append_with_no_replace_sends_every_artefact_under_append():
    """Discrimination: the action differs only for what replace names."""
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message(), action="append")
    assert {action for action, _ in sent} == {"APPEND"}
    assert len(sent) == 3


def test_replace_sends_none_of_what_only_holds_back():
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message(), action="append", only=[_CS, _OTHER], replace=[_CL])
    assert sent == [("APPEND", _OTHER), ("APPEND", _CS)]


@pytest.mark.parametrize(
    ("action", "granularity", "message"),
    [
        ("replace", "artefact", "action='replace' takes none"),
        ("delete", "artefact", "action='delete' takes none"),
        ("append", "message", 'it takes granularity="artefact"'),
    ],
)
def test_replace_is_refused_for_a_load_that_sends_under_one_action(action: str, granularity: str, message: str):
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr, pytest.raises(ValueError, match=message):
        fmr.submit(
            _message(),
            action="replace" if action == "replace" else "delete" if action == "delete" else "append",
            granularity="message" if granularity == "message" else "artefact",
            replace=[_CL],
        )
    assert sent == []


def test_replace_refuses_an_artefact_the_message_does_not_hold():
    sent: list[tuple[str, str]] = []
    missing = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL(9.9.9)"
    with (
        _submitting(sent) as fmr,
        pytest.raises(ValueError, match=r"replace= names 1 artefact\(s\) the message does not hold"),
    ):
        fmr.submit(_message(), action="append", replace=[missing])
    assert sent == []
