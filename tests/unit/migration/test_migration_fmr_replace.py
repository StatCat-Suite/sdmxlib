"""`expected_for(action="replace", held=...)`: a version below the latest the registry holds."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Target, plan

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codelist(version: str, id_: str = "CL") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer="AG", version=version, name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _urn(version: str, id_: str = "CL") -> str:
    return str(sl.Codelist.urn_for(agency="AG", id=id_, version=version))


def _applied(*codelists: sl.Codelist, target: Target = _FMR) -> Applied:
    return plan(sl.StructureMessage(codelists=list(codelists)), target=target).apply()


def _verdicts(applied: Applied, *held: str | sl.Codelist, granularity: str = "artefact") -> dict[str, str]:
    assert granularity in ("artefact", "message")
    found = applied.expected_for(
        action="replace", held=held, granularity="message" if granularity == "message" else "artefact"
    )
    return {sl.SdmxUrn.parse(urn).version: expected.verdict for urn, expected in found.items()}


def test_a_version_below_a_held_one_of_its_major_is_refused_with_the_reason():
    applied = _applied(_codelist("1.0.1"))
    found = applied.expected_for(action="replace", held=[_urn("1.1.0")])[_urn("1.0.1")]
    assert (found.verdict, found.rule) == ("refused", "fmr.lower-version")
    assert found.reason == (
        "FMR holds it at 1.1.0, and refuses a stable version lower than the highest it holds in the same major"
    )


def test_a_held_artefact_counts_as_its_urn_does():
    assert _verdicts(_applied(_codelist("1.0.1")), _codelist("1.1.0")) == {"1.0.1": "refused"}


@pytest.mark.parametrize(
    ("held", "sent"),
    [
        ("2.0.0", "1.5.0"),
        ("1.1.0-draft", "1.0.0"),
        ("1.1.0", "1.0.1-draft"),
        ("0.2.0", "0.1.0"),
        ("1.1.0", "1.1.0"),
        ("1.1.0", "1.1.1"),
    ],
    ids=["earlier-major", "draft-held", "draft-sent", "major-0", "resent", "higher"],
)
def test_a_version_fmr_does_not_judge_is_accepted(held: str, sent: str):
    assert _verdicts(_applied(_codelist(sent)), _urn(held)) == {sent: "accepted"}


def test_another_artefact_held_refuses_nothing():
    """Discrimination: the held version is of the artefact sent, upper-cased as FMR holds an id."""
    applied = _applied(_codelist("1.0.1"))
    assert _verdicts(applied, _urn("1.1.0", "OTHER")) == {"1.0.1": "accepted"}
    assert _verdicts(applied, _urn("1.1.0", "CL")) == {"1.0.1": "refused"}


def test_the_versions_of_one_load_do_not_refuse_each_other():
    applied = _applied(_codelist("1.1.0"), _codelist("1.0.1"))
    assert _verdicts(applied) == {"1.0.1": "accepted", "1.1.0": "accepted"}
    assert _verdicts(applied, granularity="message") == {"1.0.1": "accepted", "1.1.0": "accepted"}


def test_one_lower_version_refuses_the_message_it_is_sent_in():
    applied = _applied(_codelist("1.0.1"), _codelist("1.2.0"))
    assert _verdicts(applied, _urn("1.1.0")) == {"1.0.1": "refused", "1.2.0": "accepted"}
    whole = applied.expected_for(action="replace", held=[_urn("1.1.0")], granularity="message")
    assert whole[_urn("1.2.0")].follows == _urn("1.0.1")
    assert whole[_urn("1.0.1")].rule == "fmr.lower-version"


def test_a_referrer_of_the_refused_version_follows_it():
    lower = _codelist("1.0.1")
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(lower))],
    )
    applied = plan(sl.StructureMessage(codelists=[lower], concept_schemes=[scheme]), target=_FMR).apply()
    found = applied.expected_for(action="replace", held=[_urn("1.1.0")])[str(scheme.urn)]
    assert (found.verdict, found.follows, found.rule) == ("refused", _urn("1.0.1"), None)


def test_only_the_artefacts_sent_are_answered():
    applied = _applied(_codelist("1.0.1"), _codelist("1.2.0"))
    found = applied.expected_for(action="replace", held=[_urn("1.1.0")], only=[_urn("1.2.0")])
    assert {urn: expected.verdict for urn, expected in found.items()} == {_urn("1.2.0"): "accepted"}


def test_a_target_that_is_not_fmr_refuses_nothing():
    applied = _applied(_codelist("1.0.1"), target=Target(version="3.0"))
    assert _verdicts(applied, _urn("1.1.0")) == {"1.0.1": "accepted"}
