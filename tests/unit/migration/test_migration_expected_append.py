"""`Applied.expected_for`: what FMR is expected to do with a load under ``append``."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Expected, Target, _fmr_append, plan
from sdmxlib.migration._walk import fields
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.organisation import Agency, AgencyScheme

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codelist(version: str, id_: str = "CL", agency: str = "SDMX") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer=agency, version=version, name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _urn(version: str, id_: str = "CL", agency: str = "SDMX") -> str:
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


def test_a_later_stable_version_of_an_artefact_the_load_adds_is_accepted():
    """`FmrRegistry.submit` sends it under replace, which adds a version beside the one the load added."""
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"), _codelist("2.0.0"))
    found = applied.expected_for(action="append")
    assert _verdicts(found) == {
        "SDMX:CL(1.0.0)": "accepted",
        "SDMX:CL(1.1.0)": "accepted",
        "SDMX:CL(2.0.0)": "accepted",
    }


def test_a_later_version_of_an_artefact_the_registry_held_is_refused():
    """Discrimination: only an artefact the load itself adds has its later versions sent under replace."""
    applied = _applied(_codelist("1.1.0"), _codelist("1.2.0"))
    found = applied.expected_for(action="append", held=[_urn("1.0.0")])
    assert _verdicts(found) == {"SDMX:CL(1.1.0)": "refused", "SDMX:CL(1.2.0)": "refused"}
    assert found[_urn("1.2.0")] == Expected(
        urn=_urn("1.2.0"),
        verdict="refused",
        rule="fmr.append-held",
        reason="FMR holds it at the stable version 1.0.0, and under append refuses every other version",
    )
    # An unchanged resend adds nothing either: the registry held the artefact before the load.
    resent = _applied(_codelist("1.0.0"), _codelist("1.1.0"))
    again = resent.expected_for(action="append", held=[_codelist("1.0.0")])
    assert _verdicts(again) == {"SDMX:CL(1.0.0)": "unchanged", "SDMX:CL(1.1.0)": "refused"}


def test_a_version_named_in_replace_does_not_carry_the_later_ones_with_it():
    applied = _applied(_codelist("1.1.0"), _codelist("1.2.0"))
    found = applied.expected_for(action="append", held=[_urn("1.0.0")], replace=[_urn("1.1.0")])
    assert _verdicts(found) == {"SDMX:CL(1.1.0)": "accepted", "SDMX:CL(1.2.0)": "refused"}


def test_a_later_draft_of_an_artefact_the_load_adds_is_refused():
    # Replace overwrites a draft the registry holds, so `FmrRegistry.submit` sends a draft under append.
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0-draft"))
    found = applied.expected_for(action="append")
    assert _verdicts(found) == {"SDMX:CL(1.0.0)": "accepted", "SDMX:CL(1.1.0-draft)": "refused"}
    assert found[_urn("1.1.0-draft")].rule == "fmr.append-held"


@pytest.mark.parametrize("held", ["1.0.0-draft", "0.5.0", "1.0"])
def test_a_held_version_that_is_not_stable_refuses_nothing(held: str):
    applied = _applied(_codelist("1.1.0"))
    found = applied.expected_for(action="append", held=[_urn(held)])
    assert _verdicts(found) == {"SDMX:CL(1.1.0)": "accepted"}


@pytest.mark.parametrize("sent", ["1.1.0", "0.5.0", "1.1.0-draft", "3.0.0"])
def test_a_held_stable_version_refuses_every_other_version(sent: str):
    applied = _applied(_codelist(sent))
    found = applied.expected_for(action="append", held=[_urn("2.0.0"), _urn("1.0.0")])
    assert found[_urn(sent)].verdict == "refused"
    assert "stable version 2.0.0" in (found[_urn(sent)].reason or "")


def test_drafts_load_beside_each_other_and_the_first_stable_version_after_them():
    applied = _applied(_codelist("1.0.0-draft"), _codelist("1.1.0-draft"), _codelist("1.2.0"), _codelist("1.3.0"))
    assert _verdicts(applied.expected_for(action="append")) == {
        "SDMX:CL(1.0.0-draft)": "accepted",
        "SDMX:CL(1.1.0-draft)": "accepted",
        "SDMX:CL(1.2.0)": "accepted",
        "SDMX:CL(1.3.0)": "accepted",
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
    assert _verdicts(found) == {"SDMX:CL(1.1.0)": "accepted"}


def test_only_naming_an_artefact_the_message_lacks_is_an_error():
    applied = _applied(_codelist("1.0.0"))
    with pytest.raises(ValueError, match=r"only= names 1 artefact\(s\) the message does not hold"):
        applied.expected_for(action="append", only=[_urn("9.0.0")])


def test_a_referrer_of_a_version_append_refuses_follows_it():
    codelist = _codelist("1.1.0")
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="SDMX",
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
#: ESTAT as the registry's SDMX:AGENCIES declares it, for `held`.
_ESTAT = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ESTAT"


def test_an_agency_scheme_sent_is_accepted_though_the_registry_holds_it():
    applied = _applied(_agencies("SDMX", "ABS"), _codelist("1.0.0", agency="ABS"))
    found = applied.expected_for(action="append", held=[_ROOT])
    assert _verdicts(found) == {"SDMX:AGENCIES(1.0)": "accepted", "ABS:CL(1.0.0)": "accepted"}


def test_an_agency_whose_scheme_is_not_sent_is_refused_unless_the_registry_declares_it():
    applied = _applied(_agencies("SDMX", "ABS", "ESTAT"), _codelist("1.0.0", agency="ABS"), _codelist("1.0.0"))
    sent = [_urn("1.0.0", agency="ABS"), _urn("1.0.0")]
    found = applied.expected_for(action="append", held=[_ROOT], only=sent)
    # SDMX is the agency an FMR declares before a load; ABS is not.
    assert _verdicts(found) == {"ABS:CL(1.0.0)": "refused", "SDMX:CL(1.0.0)": "accepted"}
    assert found[sent[0]].rule == "fmr.append-agency"
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ABS"
    again = applied.expected_for(action="append", held=[_ROOT, declared], only=sent)
    assert _verdicts(again) == {"ABS:CL(1.0.0)": "accepted", "SDMX:CL(1.0.0)": "accepted"}


def test_a_sub_agency_needs_its_parents_scheme_sent_or_the_agency_declared():
    applied = _applied(_agencies("ESTAT", "SUB"), _codelist("1.0.0", agency="ESTAT.SUB"))
    codelist = _urn("1.0.0", agency="ESTAT.SUB")
    assert _verdicts(applied.expected_for(action="append", held=[_ESTAT])) == {
        "ESTAT:AGENCIES(1.0)": "accepted",
        "ESTAT.SUB:CL(1.0.0)": "accepted",
    }
    alone = applied.expected_for(action="append", held=[_ESTAT], only=[codelist])
    assert alone[codelist].rule == "fmr.append-agency"
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=ESTAT:AGENCIES(1.0).SUB"
    assert applied.expected_for(action="append", held=[declared], only=[codelist])[codelist].verdict == "accepted"


def test_an_agency_the_held_root_scheme_lacks_is_refused_and_refuses_its_message():
    """A registry started without demo data declares SDMX and what a load added, and not ESTAT."""
    # Regression: GH-710 holds the load FMR 12.5.0 refused whole.
    estat, sdmx = _codelist("1.0.0", agency="ESTAT"), _codelist("1.0.0")
    applied = _applied(estat, sdmx)
    held = [_agencies("SDMX", "SDMX", "STC")]
    one_each = applied.expected_for(action="append", held=held)
    assert _verdicts(one_each) == {"ESTAT:CL(1.0.0)": "refused", "SDMX:CL(1.0.0)": "accepted"}
    assert one_each[str(estat.urn)].rule == "fmr.append-agency"
    whole = applied.expected_for(action="append", held=held, granularity="message")
    assert _verdicts(whole) == {"ESTAT:CL(1.0.0)": "refused", "SDMX:CL(1.0.0)": "refused"}
    assert whole[str(sdmx.urn)].follows == str(estat.urn)
    # Discrimination: a held scheme that declares ESTAT takes both.
    declaring = applied.expected_for(action="append", held=[_agencies("SDMX", "SDMX", "ESTAT")], granularity="message")
    assert set(_verdicts(declaring).values()) == {"accepted"}


def test_a_target_with_no_fmr_registry_answers_append_as_replace():
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"), target=Target(version="3.0"))
    assert applied.expected_for(action="append") == applied.expected_for(action="replace")


def test_a_held_artefact_given_with_its_content_is_unchanged_when_it_is_the_one_sent():
    applied = _applied(_codelist("1.0.0"))
    found = applied.expected_for(action="append", held=[_codelist("1.0.0")])
    assert found[_urn("1.0.0")] == Expected(urn=_urn("1.0.0"), verdict="unchanged", reason="FMR holds it as it is sent")


def test_a_held_artefact_given_with_other_content_is_refused_naming_where_it_differs():
    applied = _applied(_codelist("1.0.0"))
    held = attrs.evolve(_codelist("1.0.0"), name={"en": "c", "fr": "c"})
    found = applied.expected_for(action="append", held=[held])[_urn("1.0.0")]
    assert (found.verdict, found.rule) == ("refused", "fmr.append-held")
    assert found.reason == (
        "FMR holds it with other content, at Codelist.name (languages), and under append refuses that"
    )


def test_a_held_artefact_with_its_items_in_another_order_is_other_content():
    """`sl.diff` compares items by id, and FMR counts the order of a codelist's codes."""
    sent = attrs.evolve(_codelist("1.0.0"), codes=[sl.Code(id=c, name={"en": c}) for c in "AB"])
    held = attrs.evolve(sent, codes=list(reversed(sent.codes)))
    assert sl.diff(sent, held, ids=True) == {}
    found = _applied(sent).expected_for(action="append", held=[held])[_urn("1.0.0")]
    assert found.verdict == "refused"
    assert "at Codelist.codes (order)" in (found.reason or "")


def test_a_held_artefact_named_by_urn_alone_is_refused_since_nothing_is_compared():
    applied = _applied(_codelist("1.0.0"))
    found = applied.expected_for(action="append", held=[_urn("1.0.0")])[_urn("1.0.0")]
    assert (found.verdict, found.rule) == ("refused", "fmr.append-held")
    assert (found.reason or "").endswith("the held content was not given to compare")


def test_an_identical_resend_is_unchanged_below_the_highest_stable_version_held():
    """FMR compares the artefact it holds at that URN before it looks at the other versions."""
    applied = _applied(_codelist("1.0.0"))
    found = applied.expected_for(action="append", held=[_codelist("1.0.0"), _urn("2.0.0")])
    assert _verdicts(found) == {"SDMX:CL(1.0.0)": "unchanged"}


def test_a_difference_the_registry_is_expected_to_make_is_not_other_content():
    """The held copy is the one FMR serves, under the upper-cased id it holds it by."""
    sent = _codelist("1.0.0", id_="CL_low")
    applied = plan(sl.StructureMessage.containing(sent), target=_FMR).apply(partial=True)
    (found,) = applied.expected_for(action="append", held=[attrs.evolve(sent, id="CL_LOW")]).values()
    assert (found.verdict, found.held) == ("unchanged", _urn("1.0.0", id_="CL_LOW"))
    (other,) = applied.expected_for(
        action="append", held=[attrs.evolve(sent, id="CL_LOW", name={"en": "other"})]
    ).values()
    assert other.verdict == "refused"


def _referrer(codelist: sl.Codelist, version: str = "1.0.0") -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="SDMX",
        version=version,
        name={"en": "cs"},
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )


def test_a_reference_to_an_artefact_neither_sent_nor_held_is_refused():
    codelist = _codelist("1.0.0")
    scheme = _referrer(codelist)
    applied = _applied(codelist, scheme)
    found = applied.expected_for(action="append", only=[scheme.urn])[str(scheme.urn)]
    assert found == Expected(
        urn=str(scheme.urn),
        verdict="refused",
        rule="fmr.append-reference",
        reason=f"it references {codelist.urn}, which the load does not send and the registry does not hold",
    )


@pytest.mark.parametrize("version", ["1.0.0", "1.0.0-draft"])
def test_a_reference_resolves_to_an_artefact_sent_or_held(version: str):
    codelist = _codelist(version)
    scheme = _referrer(codelist, version=version)
    applied = _applied(codelist, scheme)
    assert set(_verdicts(applied.expected_for(action="append")).values()) == {"accepted"}
    alone = applied.expected_for(action="append", held=[_urn(version)], only=[scheme.urn])
    assert _verdicts(alone) == {f"SDMX:CS({version})": "accepted"}


def test_a_reference_resolves_to_a_held_artefact_under_the_id_fmr_upper_cases():
    codelist = _codelist("1.0", id_="CL_low")
    scheme = _referrer(codelist, version="1.0")
    applied = plan(sl.StructureMessage.containing(codelist, scheme), target=_FMR).apply(partial=True)
    found = applied.expected_for(action="append", held=[_urn("1.0", id_="CL_LOW")], only=[scheme.urn])
    assert [expected.verdict for expected in found.values()] == ["accepted"]


def test_under_replace_a_reference_outside_the_message_is_assumed_to_resolve():
    codelist = _codelist("1.0.0")
    scheme = _referrer(codelist)
    applied = _applied(codelist, scheme)
    assert _verdicts(applied.expected_for(action="replace", only=[scheme.urn])) == {"SDMX:CS(1.0.0)": "accepted"}


def test_an_agency_no_scheme_declares_is_refused_unless_the_registry_declares_it():
    """A sub-agency scheme is one more artefact of its maintainer, which the parent's scheme must declare."""
    scheme = _agencies("ABS.SUB", "X")
    applied = _applied(_agencies("SDMX", "ABS"), scheme, target=Target(version="3.0", registry="fmr-12.5.0"))
    found = applied.expected_for(action="append")[str(scheme.urn)]
    assert (found.verdict, found.rule) == ("refused", "fmr.append-agency")
    assert found.reason == ("no agency scheme sent declares the agency ABS.SUB, and the registry does not declare it")
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=ABS:AGENCIES(1.0).SUB"
    assert applied.expected_for(action="append", held=[declared])[str(scheme.urn)].verdict == "accepted"


def test_a_held_agency_scheme_given_with_its_content_declares_its_agencies():
    applied = _applied(_agencies("ESTAT", "SUB"), _codelist("1.0.0", agency="ESTAT.SUB"))
    codelist = _urn("1.0.0", agency="ESTAT.SUB")
    found = applied.expected_for(action="append", held=[_agencies("ESTAT", "SUB")], only=[codelist])
    assert _verdicts(found) == {"ESTAT.SUB:CL(1.0.0)": "accepted"}


def _kept(expected: Expected) -> list[str]:
    assert {change.rule for change in expected.read_back} <= {"fmr.append-agencies-kept"}
    return [change.path for change in expected.read_back]


def test_a_held_agency_scheme_reads_back_with_what_the_registry_held():
    sent = _agencies("ESTAT", "S1", "S2")
    held = AgencyScheme(
        id="AGENCIES",
        maintainer="ESTAT",
        name={"en": "held", "fr": "tenu"},
        agencies=[Agency(id="S1", name={"en": "held S1"}), Agency(id="S0", name={"en": "S0"})],
    )
    applied = _applied(sent)
    found = applied.expected_for(action="append", held=[held, _ESTAT])[str(sent.urn)]
    assert found.verdict == "accepted"
    assert _kept(found) == ["name", "agencies[S0]", "agencies[S1].name"]
    served = held.add([sent.agencies["S2"]])
    assert all(found.covers(path) for path in sl.diff(sent, served, ids=True))
    # The agency added reads back as sent, so a difference in it is not predicted.
    assert not found.covers("AgencyScheme.agencies[S2].name (text)")


def test_a_held_agency_scheme_named_by_urns_reads_back_with_its_own_fields_and_held_agencies_covered():
    sent = _agencies("ESTAT", "S1", "S2")
    held = [str(sent.urn), "urn:sdmx:org.sdmx.infomodel.base.Agency=ESTAT:AGENCIES(1.0).S1", _ESTAT]
    found = _applied(sent).expected_for(action="append", held=held)[str(sent.urn)]
    assert found.verdict == "accepted"
    assert found.covers("AgencyScheme.name (languages)")
    assert found.covers("AgencyScheme.agencies[S1].description (text)")
    assert not found.covers("AgencyScheme.agencies[S2].name (text)")


def test_the_root_agency_scheme_reads_back_with_the_agencies_the_registry_declares():
    sent = _agencies("SDMX", "ABS", "ECB")
    declared = [f"urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).{agency}" for agency in ("IAEG", "ECB")]
    found = _applied(sent).expected_for(action="append", held=declared)[_ROOT]
    assert found.verdict == "accepted"
    assert found.covers("AgencyScheme.agencies[IAEG] (only right)")
    assert found.covers("AgencyScheme.agencies[ECB].contacts (length)")
    assert not found.covers("AgencyScheme.agencies[ABS].name (text)")
    # With nothing held, the registry declares SDMX alone.
    bare = _applied(sent).expected_for(action="append")[_ROOT]
    assert bare.covers("AgencyScheme.agencies[SDMX] (only right)")
    assert not bare.covers("AgencyScheme.agencies[IAEG] (only right)")


def test_an_agency_scheme_whose_agencies_the_registry_declares_is_unchanged():
    sent = _agencies("SDMX", "ECB", "BIS")
    held = [_agencies("SDMX", "SDMX", "ECB", "BIS", "IAEG")]
    found = _applied(sent).expected_for(action="append", held=held)[_ROOT]
    assert (found.verdict, found.reason) == ("unchanged", "FMR declares every agency it sends")
    assert _applied(sent).expected_for(action="append")[_ROOT].verdict == "accepted"


def test_an_agency_scheme_the_registry_lacks_is_appended_as_it_is():
    sent = _agencies("ESTAT", "S1")
    assert _applied(sent).expected_for(action="append", held=[_ESTAT])[str(sent.urn)] == Expected(
        urn=str(sent.urn), verdict="accepted"
    )


def test_versions_sent_in_one_message_do_not_refuse_each_other():
    applied = _applied(_codelist("1.0.0"), _codelist("1.1.0"), _codelist("2.0.0"))
    found = applied.expected_for(action="append", granularity="message")
    assert set(_verdicts(found).values()) == {"accepted"}
    # Discrimination: one POST each, a later draft is refused, and in one message it is not.
    drafted = _applied(_codelist("1.0.0"), _codelist("1.1.0-draft"))
    assert list(_verdicts(drafted.expected_for(action="append")).values()) == ["accepted", "refused"]
    together = drafted.expected_for(action="append", granularity="message")
    assert list(_verdicts(together).values()) == ["accepted", "accepted"]


def test_one_refusal_refuses_every_artefact_of_a_message():
    applied = _applied(_codelist("1.1.0"), _codelist("1.0.0", id_="CL_NEW"), _codelist("1.0.0", id_="CL_SAME"))
    held = [_urn("1.0.0"), _codelist("1.0.0", id_="CL_SAME")]
    found = applied.expected_for(action="append", held=held, granularity="message")
    assert _verdicts(found) == {
        "SDMX:CL(1.1.0)": "refused",
        "SDMX:CL_NEW(1.0.0)": "refused",
        "SDMX:CL_SAME(1.0.0)": "refused",
    }
    assert found[_urn("1.1.0")].rule == "fmr.append-held"
    assert found[_urn("1.0.0", id_="CL_NEW")] == Expected(
        urn=_urn("1.0.0", id_="CL_NEW"),
        verdict="refused",
        reason=f"it is sent in one message with {_urn('1.1.0')}, which the target refuses",
        follows=_urn("1.1.0"),
    )
    # Sent one at a time, each has its own verdict.
    assert _verdicts(applied.expected_for(action="append", held=held)) == {
        "SDMX:CL(1.1.0)": "refused",
        "SDMX:CL_NEW(1.0.0)": "accepted",
        "SDMX:CL_SAME(1.0.0)": "unchanged",
    }


def test_a_message_with_no_refusal_keeps_each_verdict():
    applied = _applied(_codelist("1.0.0", id_="CL_NEW"), _codelist("1.0.0", id_="CL_SAME"))
    found = applied.expected_for(action="append", held=[_codelist("1.0.0", id_="CL_SAME")], granularity="message")
    assert _verdicts(found) == {"SDMX:CL_NEW(1.0.0)": "accepted", "SDMX:CL_SAME(1.0.0)": "unchanged"}


def test_an_agency_scheme_goes_ahead_of_a_message_and_keeps_its_own_verdict():
    """`FmrRegistry.submit` sends each agency scheme alone under append, whatever the granularity."""
    applied = _applied(_agencies("SDMX", "ABS"), _codelist("1.0.0", agency="ABS"), _codelist("1.1.0"))
    found = applied.expected_for(action="append", held=[_urn("1.0.0")], granularity="message")
    assert _verdicts(found) == {
        "SDMX:AGENCIES(1.0)": "accepted",
        "ABS:CL(1.0.0)": "refused",
        "SDMX:CL(1.1.0)": "refused",
    }
    assert found[_urn("1.0.0", agency="ABS")].follows == _urn("1.1.0")


def test_under_replace_one_refusal_refuses_every_artefact_of_a_message():
    msd = _repeating_msd()
    applied = plan(sl.StructureMessage.containing(_codelist("1.0.0"), *_concepts(), msd), target=_FMR).apply(
        {f"fmr.repeated-concept@{msd.urn}": "keep"}
    )
    assert _verdicts(applied.expected_for(action="replace"))["SDMX:CL(1.0.0)"] == "accepted"
    found = applied.expected_for(action="replace", granularity="message")
    assert set(_verdicts(found).values()) == {"refused"}
    assert found[_urn("1.0.0")].follows == str(msd.urn)
    assert found[str(msd.urn)].rule == "fmr.repeated-concept"


def test_a_target_with_no_fmr_registry_ignores_the_granularity():
    applied = _applied(_codelist("1.0.0"), target=Target(version="3.0"))
    assert applied.expected_for(action="replace", granularity="message") == applied.expected


def _concepts() -> list[sl.ConceptScheme]:
    return [
        sl.ConceptScheme(
            id=id_,
            maintainer="SDMX",
            version="1.0.0",
            name={"en": "cs"},
            concepts=[sl.Concept(id="C", name={"en": "c"})],
        )
        for id_ in ("CS_ONE", "CS_TWO")
    ]


def _attribute(
    id_: str, scheme: sl.ConceptScheme, children: list[MetadataAttribute] | None = None
) -> MetadataAttribute:
    return MetadataAttribute(id=id_, concept=scheme.ref_to("C"), max_occurs=1, children=children or [])


def _repeating_msd() -> MetadataStructure:
    one, two = _concepts()
    return MetadataStructure(
        id="MSD",
        maintainer="SDMX",
        version="1.0.0",
        name={"en": "msd"},
        attributes=[_attribute("A1", one), _attribute("A2", two)],
    )


def test_the_fields_a_held_agency_scheme_keeps_are_every_field_but_its_identity_and_agencies():
    names = {name for path, name, _ in fields(_agencies("ESTAT", "S1"), "") if not path}
    assert set(_fmr_append._SCHEME_FIELDS) == names - {"id", "maintainer", "version", "agencies"}
    assert len(_fmr_append._SCHEME_FIELDS) == 12
