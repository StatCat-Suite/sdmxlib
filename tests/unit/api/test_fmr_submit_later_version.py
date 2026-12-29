"""`FmrRegistry.submit(action="append")`: a later stable version of an artefact the load adds goes under ``REPLACE``."""

import httpx2
import pytest

import sdmxlib as sl

pytestmark = pytest.mark.unit

_SUBMIT = "https://fmr.example.org/ws/secure/sdmxapi/rest/"


def _codelist(version: str, id_: str = "CL") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer="AG", name={"en": "cl"}, version=version, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _urn(version: str, id_: str = "CL") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:{id_}({version})"


def _submitting(sent: list[tuple[str, str]], answers: dict[str, str] | None = None) -> sl.FmrRegistry:
    """An FMR recording each POST's ``ACTION`` and version, and answering it as *answers* says, by version.

    An answer is ``Success``, ``Failure`` or ``Unchanged`` (a 200 that names no result); ``Success`` when not given.
    """

    def handler(request: httpx2.Request) -> httpx2.Response:
        posted = sl.parse(request.content)
        assert isinstance(posted, sl.StructureMessage)
        results = ""
        for artefact in posted.all_artefacts():
            urn = sl.artefact_urn(artefact)
            sent.append((request.headers["ACTION"], f"{urn.id}({urn.version})"))
            answer = (answers or {}).get(urn.version, "Success")
            if answer != "Unchanged":
                results += f'<SubmissionResult><URN>{urn}</URN><StatusMessage status="{answer}"/></SubmissionResult>'
        return httpx2.Response(200, content=f"<RegistryInterface>{results}</RegistryInterface>".encode())

    return sl.FmrRegistry(
        "https://fmr.example.org/sdmx/v2", submit_url=_SUBMIT, transport=httpx2.MockTransport(handler)
    )


def _message(*versions: str) -> sl.StructureMessage:
    return sl.StructureMessage(codelists=[_codelist(version) for version in versions])


def test_a_later_stable_version_of_an_artefact_the_load_adds_goes_under_replace():
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        report = fmr.submit(_message("1.0.0", "1.1.0", "2.0.0"), action="append")
    assert sent == [("APPEND", "CL(1.0.0)"), ("REPLACE", "CL(1.1.0)"), ("REPLACE", "CL(2.0.0)")]
    assert [result.status for result in report.results] == ["accepted", "accepted", "accepted"]


def test_another_artefact_at_the_same_version_goes_under_append():
    """Discrimination: the action follows the artefact, by class, agency and id."""
    sent: list[tuple[str, str]] = []
    message = sl.StructureMessage(codelists=[_codelist("1.0.0"), _codelist("1.1.0", "CL_OTHER")])
    with _submitting(sent) as fmr:
        fmr.submit(message, action="append")
    assert sent == [("APPEND", "CL(1.0.0)"), ("APPEND", "CL_OTHER(1.1.0)")]


def test_an_id_that_differs_only_in_case_is_the_artefact_fmr_holds():
    sent: list[tuple[str, str]] = []
    message = sl.StructureMessage(codelists=[_codelist("1.0.0", "Cl"), _codelist("1.1.0", "CL")])
    with _submitting(sent) as fmr:
        fmr.submit(message, action="append")
    assert [action for action, _ in sent] == ["APPEND", "REPLACE"]


@pytest.mark.parametrize("answer", ["Failure", "Unchanged"])
def test_a_first_version_fmr_did_not_add_leaves_the_next_under_append(answer: str):
    # Refused, or held already as sent: the load added nothing, so the next version is the registry owner's to add.
    sent: list[tuple[str, str]] = []
    with _submitting(sent, {"1.0.0": answer}) as fmr:
        fmr.submit(_message("1.0.0", "1.1.0"), action="append")
    assert sent == [("APPEND", "CL(1.0.0)"), ("APPEND", "CL(1.1.0)")]


@pytest.mark.parametrize("versions", [("1.0.0", "1.1.0-draft"), ("1.0.0-draft", "1.1.0"), ("0.9.0", "1.0.0")])
def test_a_version_that_is_not_stable_neither_goes_under_replace_nor_sends_the_next_under_it(
    versions: tuple[str, str],
):
    # Replace overwrites a draft the registry holds, and FMR refuses nothing beside a version that is not stable.
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message(*versions), action="append")
    assert {action for action, _ in sent} == {"APPEND"}
    assert len(sent) == 2


def test_a_version_named_in_replace_does_not_send_the_later_ones_under_replace():
    # The registry held the artefact before the load, so each new version of it is named, or refused.
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message("1.1.0", "1.2.0"), action="append", replace=[_urn("1.1.0")])
    assert sent == [("REPLACE", "CL(1.1.0)"), ("APPEND", "CL(1.2.0)")]


def test_one_message_goes_under_append_whole():
    sent: list[tuple[str, str]] = []
    with _submitting(sent) as fmr:
        fmr.submit(_message("1.0.0", "1.1.0"), action="append", granularity="message")
    assert sent == [("APPEND", "CL(1.0.0)"), ("APPEND", "CL(1.1.0)")]
