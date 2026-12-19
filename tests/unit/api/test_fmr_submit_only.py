"""`FmrRegistry.submit(only=...)`: send some of a message's artefacts, checked as the whole message."""

import httpx2
import pytest

import sdmxlib as sl

pytestmark = pytest.mark.unit

_SUBMIT = "https://fmr.example.org/ws/secure/sdmxapi/rest/"


def _message(*, parent: str = "A") -> sl.StructureMessage:
    """A codelist and a concept scheme whose concept takes it, so the scheme goes second."""
    codelist = sl.Codelist(
        id="CL",
        maintainer="AG",
        name={"en": "cl"},
        version="1.0.0",
        codes=[sl.Code(id=parent, name={"en": "a"}), sl.Code(id="B", name={"en": "b"}, parent_id=parent)],
    )
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        name={"en": "cs"},
        version="1.0.0",
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )
    return sl.StructureMessage(concept_schemes=[scheme], codelists=[codelist])


_CL = "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL(1.0.0)"
_CS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS(1.0.0)"


def _submitting(sent: list[list[str]]) -> sl.FmrRegistry:
    """An FMR that accepts every POST, recording the URNs each one carried."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        posted = sl.parse(request.content)
        assert isinstance(posted, sl.StructureMessage)
        urns = [str(sl.artefact_urn(a)) for a in posted.all_artefacts()]
        sent.append(urns)
        results = "".join(
            f'<SubmissionResult><URN>{urn}</URN><StatusMessage status="Success"/></SubmissionResult>' for urn in urns
        )
        return httpx2.Response(200, content=f"<RegistryInterface>{results}</RegistryInterface>".encode())

    return sl.FmrRegistry(
        "https://fmr.example.org/sdmx/v2", submit_url=_SUBMIT, transport=httpx2.MockTransport(handler)
    )


def test_only_sends_the_artefacts_it_names():
    sent: list[list[str]] = []
    with _submitting(sent) as fmr:
        report = fmr.submit(_message(), only=[_CS])
    assert sent == [[_CS]]
    assert [result.urn for result in report.results] == [_CS]


def test_only_sends_in_the_whole_messages_order():
    """The scheme references the codelist, so the codelist goes first, however `only` lists them."""
    sent: list[list[str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message(), only=[_CS, sl.SdmxUrn.parse(_CL)])
    assert sent == [[_CL], [_CS]]


def test_only_sends_one_document_of_the_named_artefacts():
    sent: list[list[str]] = []
    with _submitting(sent) as fmr:
        report = fmr.submit(_message(), only=[_CS], granularity="message")
    assert sent == [[_CS]]
    assert [result.urn for result in report.results] == [_CS]


def test_only_naming_an_artefact_the_message_lacks_is_refused_before_anything_is_sent():
    sent: list[list[str]] = []
    missing = _CS.replace("CS(1.0.0)", "OTHER(1.0.0)")
    with (
        _submitting(sent) as fmr,
        pytest.raises(ValueError, match=r"only= names 1 artefact\(s\) the message does not hold"),
    ):
        fmr.submit(_message(), only=[missing])
    assert sent == []


def test_the_whole_message_is_checked_though_only_part_is_sent():
    """The codelist cannot be written in SDMX-ML 3.0, so nothing is sent, though only the scheme was named."""
    sent: list[list[str]] = []
    with _submitting(sent) as fmr, pytest.raises(sl.ValidationError, match="cannot name"):
        fmr.submit(_message(parent="1"), only=[_CS])
    assert sent == []


def test_without_only_every_artefact_is_sent():
    sent: list[list[str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message())
    assert sent == [[_CL], [_CS]]
