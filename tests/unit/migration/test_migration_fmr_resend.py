"""`Applied.expected_for`: an artefact sent under ``replace`` that the registry holds at the same URN."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Expected, Target, plan, rules

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codes(version: str, codes: str = "AB", id_: str = "CL") -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer="SDMX",
        name={"en": "c"},
        version=version,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _urn(version: str, id_: str = "CL") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist=SDMX:{id_}({version})"


def _applied(*sent: sl.Codelist) -> Applied:
    return plan(sl.StructureMessage(codelists=list(sent)), target=_FMR).apply()


def _replaced(sent: sl.Codelist, held: sl.Codelist | str) -> Expected:
    return _applied(sent).expected_for(action="replace", held=[held])[_urn(sent.version)]


def test_a_stable_version_held_with_other_content_is_refused():
    found = _replaced(_codes("1.0.0", "ABC"), _codes("1.0.0", "AB"))
    assert found == Expected(
        urn=_urn("1.0.0"),
        verdict="refused",
        rule="fmr.held-modified",
        reason=(
            "FMR holds it at a stable version with other content, at Codelist.codes[C] (only left), "
            "and refuses to modify one"
        ),
    )


@pytest.mark.parametrize("version", ["1.0.0-draft", "0.5.0"])
def test_a_version_that_is_not_stable_held_with_other_content_is_written_over(version: str):
    found = _replaced(_codes(version, "ABC"), _codes(version, "AB"))
    assert (found.verdict, found.rule) == ("accepted", "fmr.held-overwrite")
    assert found.reason == (
        "FMR holds it with other content, at Codelist.codes[C] (only left), "
        "and under replace writes the one sent over it"
    )


@pytest.mark.parametrize("version", ["1.0.0", "1.0.0-draft"])
def test_a_version_held_as_it_is_sent_is_unchanged(version: str):
    found = _replaced(_codes(version), _codes(version))
    assert (found.verdict, found.rule, found.reason) == ("unchanged", None, "FMR holds it as it is sent")


def test_a_held_version_named_by_its_urn_alone_is_not_compared():
    """Discrimination: the comparison reads the held content, which a URN does not carry."""
    assert _replaced(_codes("1.0.0-draft", "ABC"), _urn("1.0.0-draft")) == Expected(
        urn=_urn("1.0.0-draft"), verdict="accepted"
    )


def test_the_order_of_items_counts_as_content():
    found = _replaced(_codes("1.0.0-draft", "BA"), _codes("1.0.0-draft", "AB"))
    assert (found.verdict, found.rule) == ("accepted", "fmr.held-overwrite")
    assert "Codelist.codes (order)" in str(found.reason)


def test_one_modified_version_refuses_a_message_sent_whole():
    applied = _applied(_codes("1.0.0", "ABC"), _codes("1.0.0", id_="CL_NEW"))
    found = applied.expected_for(action="replace", held=[_codes("1.0.0", "AB")], granularity="message")
    assert found[_urn("1.0.0")].rule == "fmr.held-modified"
    assert found[_urn("1.0.0", "CL_NEW")].follows == _urn("1.0.0")


@pytest.mark.parametrize(
    ("version", "sent", "verdict", "rule"),
    [
        ("1.0.0-draft", "ABC", "accepted", "fmr.held-overwrite"),
        ("1.0.0", "ABC", "refused", "fmr.held-modified"),
        ("1.0.0-draft", "AB", "unchanged", None),
    ],
)
def test_an_append_judges_a_held_artefact_it_sends_under_replace_the_same_way(
    version: str, sent: str, verdict: str, rule: str | None
):
    applied = _applied(_codes(version, sent))
    held = [_codes(version, "AB")]
    found = applied.expected_for(action="append", held=held, replace=[_urn(version)])[_urn(version)]
    assert (found.verdict, found.rule) == (verdict, rule)


def test_an_append_refuses_a_held_draft_with_other_content_it_does_not_send_under_replace():
    """Discrimination: the action alone decides whether the draft is written over."""
    applied = _applied(_codes("1.0.0-draft", "ABC"))
    found = applied.expected_for(action="append", held=[_codes("1.0.0-draft", "AB")])[_urn("1.0.0-draft")]
    assert (found.verdict, found.rule) == ("refused", "fmr.append-held")


def test_both_rules_are_catalogued_as_predictions_the_plan_never_raises():
    entries = {entry.id: entry for entry in rules(_FMR)}
    assert entries["fmr.held-modified"].produces == entries["fmr.held-overwrite"].produces == ()
