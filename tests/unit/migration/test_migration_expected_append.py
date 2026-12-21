"""`Applied.expected_for`: what FMR is expected to do with a load under ``append``."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Expected, Target, plan
from sdmxlib.model.organisation import Agency, AgencyScheme

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codelist(version: str, id_: str = "CL", agency: str = "ESTAT") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer=agency, version=version, name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _urn(version: str, id_: str = "CL", agency: str = "ESTAT") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist={agency}:{id_}({version})"


def _applied(*artefacts: sl.MaintainableArtefact, target: Target = _FMR) -> Applied:
    return plan(sl.StructureMessage.containing(*artefacts), target=target).apply()


def _verdicts(expected: dict[str, Expected]) -> dict[str, str]:
    return {urn.rpartition("=")[2]: found.verdict for urn, found in expected.items()}


def test_replace_answers_as_expected_does_in_the_order_sent():
    applied = _applied(_codelist("1.1.0"), _codelist("1.0.0"))
    found = applied.expected_for(action="replace")
    assert list(found) == [_urn("1.0.0"), _urn("1.1.0")]
    assert found == {urn: applied.expected[urn] for urn in found}


def test_the_second_stable_version_sent_is_refused_under_append():
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"), _codelist("2.0.0"))
    found = applied.expected_for(action="append")
    assert _verdicts(found) == {
        "ESTAT:CL(1.0.0)": "accepted",
        "ESTAT:CL(1.1.0)": "refused",
        "ESTAT:CL(2.0.0)": "refused",
    }
    assert found[_urn("2.0.0")] == Expected(
        urn=_urn("2.0.0"),
        verdict="refused",
        rule="fmr.append-held",
        reason="FMR holds it at the stable version 1.0.0, and under append refuses every other version",
    )
    # The same message loads whole under replace, so the two actions can disagree.
    assert set(_verdicts(applied.expected_for(action="replace")).values()) == {"accepted"}


@pytest.mark.parametrize("held", ["1.0.0-draft", "0.5.0", "1.0"])
def test_a_held_version_that_is_not_stable_refuses_nothing(held: str):
    applied = _applied(_codelist("1.1.0"))
    found = applied.expected_for(action="append", held=[_urn(held)])
    assert _verdicts(found) == {"ESTAT:CL(1.1.0)": "accepted"}


@pytest.mark.parametrize("sent", ["1.1.0", "0.5.0", "1.1.0-draft", "3.0.0"])
def test_a_held_stable_version_refuses_every_other_version(sent: str):
    applied = _applied(_codelist(sent))
    found = applied.expected_for(action="append", held=[_urn("2.0.0"), _urn("1.0.0")])
    assert found[_urn(sent)].verdict == "refused"
    assert "stable version 2.0.0" in (found[_urn(sent)].reason or "")


def test_drafts_load_beside_each_other_and_the_first_stable_version_after_them():
    applied = _applied(_codelist("1.0.0-draft"), _codelist("1.1.0-draft"), _codelist("1.2.0"), _codelist("1.3.0"))
    assert _verdicts(applied.expected_for(action="append")) == {
        "ESTAT:CL(1.0.0-draft)": "accepted",
        "ESTAT:CL(1.1.0-draft)": "accepted",
        "ESTAT:CL(1.2.0)": "accepted",
        "ESTAT:CL(1.3.0)": "refused",
    }


def test_an_artefact_the_registry_holds_is_refused_when_sent():
    applied = _applied(_codelist("1.0.0-draft"))
    found = applied.expected_for(action="append", held=[_urn("1.0.0-draft")])
    assert found[_urn("1.0.0-draft")].rule == "fmr.append-held"
    assert found[_urn("1.0.0-draft")].verdict == "refused"


def test_a_held_id_is_matched_as_fmr_upper_cases_it():
    # The id question is left open, so the codelist goes as it is and FMR holds it as CL_LOW.
    applied = plan(sl.StructureMessage.containing(_codelist("1.1.0", id_="CL_low")), target=_FMR).apply(partial=True)
    found = applied.expected_for(action="append", held=[_urn("1.0.0", id_="CL_LOW")])
    assert [expected.verdict for expected in found.values()] == ["refused"]


def test_only_limits_what_is_sent_and_so_what_is_held_later():
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"))
    found = applied.expected_for(action="append", only=[_urn("1.1.0")])
    assert _verdicts(found) == {"ESTAT:CL(1.1.0)": "accepted"}


def test_only_naming_an_artefact_the_message_lacks_is_an_error():
    applied = _applied(_codelist("1.0.0"))
    with pytest.raises(ValueError, match=r"only= names 1 artefact\(s\) the message does not hold"):
        applied.expected_for(action="append", only=[_urn("9.0.0")])


def test_a_referrer_of_a_version_append_refuses_follows_it():
    codelist = _codelist("1.1.0")
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="ESTAT",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )
    applied = _applied(codelist, scheme)
    found = applied.expected_for(action="append", held=[_urn("1.0.0")])
    assert found[str(scheme.urn)] == Expected(
        urn=str(scheme.urn),
        verdict="refused",
        reason=f"it references {codelist.urn}, which the target refuses",
        follows=str(codelist.urn),
    )


def _agencies(maintainer: str, *ids: str) -> AgencyScheme:
    return AgencyScheme(
        id="AGENCIES",
        maintainer=maintainer,
        name={"en": "agencies"},
        agencies=[Agency(id=i, name={"en": i}) for i in ids],
    )


_ROOT = "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=SDMX:AGENCIES(1.0)"


def test_an_agency_scheme_sent_is_accepted_though_the_registry_holds_it():
    applied = _applied(_agencies("SDMX", "ABS"), _codelist("1.0.0", agency="ABS"))
    found = applied.expected_for(action="append", held=[_ROOT])
    assert _verdicts(found) == {"SDMX:AGENCIES(1.0)": "accepted", "ABS:CL(1.0.0)": "accepted"}


def test_an_agency_whose_scheme_is_not_sent_is_refused_unless_the_registry_declares_it():
    applied = _applied(_agencies("SDMX", "ABS", "ESTAT"), _codelist("1.0.0", agency="ABS"), _codelist("1.0.0"))
    sent = [_urn("1.0.0", agency="ABS"), _urn("1.0.0")]
    found = applied.expected_for(action="append", held=[_ROOT], only=sent)
    # ESTAT is one of the agencies an empty FMR declares; ABS is not.
    assert _verdicts(found) == {"ABS:CL(1.0.0)": "refused", "ESTAT:CL(1.0.0)": "accepted"}
    assert found[sent[0]].rule == "fmr.append-agency"
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ABS"
    again = applied.expected_for(action="append", held=[_ROOT, declared], only=sent)
    assert _verdicts(again) == {"ABS:CL(1.0.0)": "accepted", "ESTAT:CL(1.0.0)": "accepted"}


def test_a_sub_agency_needs_its_parents_scheme_sent_or_the_agency_declared():
    applied = _applied(_agencies("ESTAT", "SUB"), _codelist("1.0.0", agency="ESTAT.SUB"))
    codelist = _urn("1.0.0", agency="ESTAT.SUB")
    assert _verdicts(applied.expected_for(action="append")) == {
        "ESTAT:AGENCIES(1.0)": "accepted",
        "ESTAT.SUB:CL(1.0.0)": "accepted",
    }
    assert applied.expected_for(action="append", only=[codelist])[codelist].rule == "fmr.append-agency"
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=ESTAT:AGENCIES(1.0).SUB"
    assert applied.expected_for(action="append", held=[declared], only=[codelist])[codelist].verdict == "accepted"


def test_a_target_with_no_fmr_registry_answers_append_as_replace():
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"), target=Target(version="3.0"))
    assert applied.expected_for(action="append") == applied.expected_for(action="replace")
