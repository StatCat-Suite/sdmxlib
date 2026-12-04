"""`Applied.expected`: what the target registry is expected to do with each migrated artefact (GH-479)."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Expected, Target, _fmr_refusals, plan

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _codelist(id_: str = "CL", *, external: bool = False) -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer="AG",
        version="1.0.0",
        name={"en": "c"},
        codes=[sl.Code(id="A", name={"en": "a"})],
        is_external_reference=external,
    )


def _chain(codelist: sl.Codelist) -> tuple[sl.StructureMessage, sl.DataStructure, sl.Dataflow]:
    """*codelist*, a DSD it enumerates, and that DSD's flow, all final."""
    concepts = sl.ConceptScheme(
        id="CS", maintainer="AG", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), representation=sl.Ref.to(codelist))],
    )
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name={"en": "f"}, structure=sl.Ref.to(dsd))
    msg = sl.StructureMessage(codelists=[codelist], concept_schemes=[concepts], data_structures=[dsd], dataflows=[flow])
    return msg, dsd, flow


def _key(rule: str, artefact: sl.Codelist | sl.ConceptScheme) -> str:
    return f"{rule}@{artefact.urn}"


def test_every_artefact_of_the_result_has_an_expectation():
    msg, _, _ = _chain(_codelist())
    applied = plan(msg, target=Target(version="3.0")).apply()
    assert list(applied.expected) == [str(sl.artefact_urn(a)) for a in applied.message.all_artefacts()]
    assert {expected.verdict for expected in applied.expected.values()} == {"accepted"}


def test_a_kept_refusal_is_refused_and_each_referrer_follows_it():
    codelist = _codelist(external=True)
    msg, dsd, flow = _chain(codelist)
    key = _key("fmr.external-without-url", codelist)
    expected = plan(msg, target=_FMR).apply({key: "keep"}).expected
    assert expected[str(codelist.urn)] == Expected(
        urn=str(codelist.urn),
        verdict="refused",
        rule="fmr.external-without-url",
        reason="sent, and refused by FMR",
    )
    assert expected[str(dsd.urn)].follows == str(codelist.urn)
    assert expected[str(flow.urn)].follows == str(dsd.urn)
    assert expected[str(flow.urn)].verdict == "refused"
    assert expected[str(flow.urn)].rule is None
    others = {
        urn: e.verdict for urn, e in expected.items() if urn not in {str(codelist.urn), str(dsd.urn), str(flow.urn)}
    }
    assert set(others.values()) == {"accepted"}


def test_an_answer_that_avoids_the_refusal_expects_acceptance():
    codelist = _codelist(external=True)
    msg, _, _ = _chain(codelist)
    expected = plan(msg, target=_FMR).apply({_key("fmr.external-without-url", codelist): "internal"}).expected
    assert {e.verdict for e in expected.values()} == {"accepted"}


def test_an_open_question_counts_as_its_artefact_sent_as_it_is():
    codelist = _codelist(external=True)
    msg, _, _ = _chain(codelist)
    expected = plan(msg, target=_FMR).apply(partial=True).expected
    assert expected[str(codelist.urn)].verdict == "refused"


def _lower() -> sl.Codelist:
    return sl.Codelist(
        id="CL_low",
        maintainer="AG",
        version="1.0",
        legacy_is_final=True,
        name={"en": "c"},
        codes=[sl.Code(id="A", name={"en": "a"})],
    )


def test_an_accepted_lower_case_id_is_held_upper_cased_at_its_migrated_version():
    lower = _lower()
    applied = plan(sl.StructureMessage(codelists=[lower]), target=_FMR).apply({_key("fmr.id-case", lower): "accept"})
    sent = str(lower.urn).replace("(1.0)", "(1.0.0)")
    assert applied.expected[sent].verdict == "held"
    assert applied.expected[sent].held == sent.replace("CL_low", "CL_LOW")
    assert applied.expected[sent].rule == "fmr.id-case"


def test_a_renamed_id_is_accepted_under_its_new_urn():
    lower = _lower()
    applied = plan(sl.StructureMessage(codelists=[lower]), target=_FMR).apply({_key("fmr.id-case", lower): "rename"})
    assert applied.expected == {
        str(lower.urn).replace("CL_low(1.0)", "CL_LOW(1.0.0)"): Expected(
            urn=str(lower.urn).replace("CL_low(1.0)", "CL_LOW(1.0.0)"), verdict="accepted"
        )
    }


def _timed() -> sl.ConceptScheme:
    facet = sl.Facet(
        type="ObservationalTimePeriod", is_sequence=True, time_interval="P1Y", start_time="2020", end_time="2030"
    )
    return sl.ConceptScheme(
        id="CS_TIME",
        maintainer="AG",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id="T", name={"en": "t"}, core_representation=facet)],
    )


def _read_back(scheme: sl.ConceptScheme, answer: str) -> list[tuple[str, str]]:
    applied = plan(sl.StructureMessage(concept_schemes=[scheme]), target=_FMR).apply(
        {_key("fmr.end-time", scheme): answer}
    )
    return [(change.rule, change.path) for change in applied.expected[str(scheme.urn)].read_back]


def test_read_back_lists_what_fmr_changes_and_what_a_kept_answer_leaves_it_to_change():
    scheme = _timed()
    changed = [
        ("fmr.monolingual", "concepts[T].core_representation.is_multilingual"),
        ("fmr.start-time", "concepts[T].core_representation.start_time"),
    ]
    assert _read_back(scheme, "keep") == [*changed, ("fmr.end-time", "concepts[T].core_representation.end_time")]
    assert _read_back(scheme, "instant") == changed


@pytest.mark.parametrize("refusal", [*_fmr_refusals.REFUSALS, _fmr_refusals.DUPLICATE_MAPS], ids=lambda r: r.rule)
def test_each_refusals_keep_answer_expects_fmr_to_refuse_the_artefact(refusal: _fmr_refusals.Refusal):
    codelist = _codelist()
    question = _fmr_refusals._question(refusal, codelist)
    assert question.option("keep").refuses == (str(codelist.urn),)
    assert all(option.refuses == () for option in question.options if option.id != "keep")
