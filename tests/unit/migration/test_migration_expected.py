"""`Applied.expected`: what the target registry is expected to do with each migrated artefact."""

from typing import Literal

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Change, Expected, Target, _fmr_refusals, _omit, plan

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
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=sl.Ref.to(codelist))],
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


def _served(scheme: sl.ConceptScheme) -> sl.ConceptScheme:
    """*scheme* as FMR serves it, with each change `_read_back` predicts made."""
    (concept,) = scheme.concepts
    facet = concept.core_representation
    assert isinstance(facet, sl.Facet)
    served = attrs.evolve(facet, is_multilingual=True, start_time="2020-01-01T00:00:00", end_time="2030-01-01T00:00:00")
    return attrs.evolve(scheme, concepts=[attrs.evolve(concept, core_representation=served)])


def test_covers_each_path_fmr_changed_on_reading_back():
    scheme = _timed()
    applied = plan(sl.StructureMessage(concept_schemes=[scheme]), target=_FMR).apply(
        {_key("fmr.end-time", scheme): "keep"}
    )
    expected = applied.expected[str(scheme.urn)]
    paths = sl.diff(scheme, _served(scheme), ids=True)
    assert len(paths) == 3
    assert all(expected.covers(path) for path in paths)


def test_covers_no_path_on_another_item_or_field():
    """Discrimination: a change on a sibling item or another field of the same artefact is unexpected."""
    scheme = _timed()
    expected = Expected(
        urn=str(scheme.urn),
        verdict="accepted",
        read_back=[
            Change(
                rule="fmr.start-time",
                urn=str(scheme.urn),
                path="concepts[T].core_representation",
                before=None,
                after=None,
                reason="r",
                edits=(),
            )
        ],
    )
    assert expected.covers("ConceptScheme.concepts[T].core_representation (type)")
    assert expected.covers("ConceptScheme.concepts[T].core_representation.start_time")
    assert not expected.covers("ConceptScheme.concepts[U].core_representation.start_time")
    assert not expected.covers("ConceptScheme.concepts[T].core_representation_x")
    assert not expected.covers("ConceptScheme.concepts[T].name (text)")
    assert not expected.covers("ConceptScheme.concepts[TT].core_representation")


def test_covers_refuses_a_normalised_path():
    expected = Expected(urn="u", verdict="accepted")
    with pytest.raises(ValueError, match=r"ids=True"):
        expected.covers("ConceptScheme.concepts[].core_representation.start_time")


def _agencies(maintainer: str, *ids: str) -> sl.AgencyScheme:
    return sl.AgencyScheme(
        id="AGENCIES",
        maintainer=maintainer,
        name={"en": "agencies"},
        agencies=[sl.Agency(id=id_, name={"en": id_}) for id_ in ids],
    )


def _kept(expected: Expected) -> list[str]:
    return [change.path for change in expected.read_back if change.rule == "fmr.root-agencies-kept"]


def test_the_root_agency_scheme_expects_the_agencies_the_plans_held_scheme_declares():
    """FMR adds the agencies sent to its own, so those the scheme sent lacks read back with it."""
    scheme = _agencies("SDMX", "SDMX", "AG")
    msg = sl.StructureMessage(agency_schemes=[scheme])
    held = _agencies("SDMX", "SDMX", "IAEG", "ECB")
    expected = plan(msg, target=_FMR, held=[held]).apply().expected[str(scheme.urn)]
    assert _kept(expected) == ["agencies[ECB]", "agencies[IAEG]"]
    assert expected.covers("AgencyScheme.agencies[IAEG] (only right)")
    assert not expected.covers("AgencyScheme.agencies[XX] (only right)")


def test_with_nothing_held_fmr_keeps_sdmx_alone():
    """A new FMR declares SDMX in SDMX:AGENCIES and nothing else."""
    # The 18 other agencies of the sdmxio image are its demo data.
    sent = _agencies("SDMX", "AG")
    expected = plan(sl.StructureMessage(agency_schemes=[sent]), target=_FMR).apply().expected[str(sent.urn)]
    assert _kept(expected) == ["agencies[SDMX]"]


def test_only_fmr_and_only_its_root_scheme_keep_agencies():
    """Discrimination: FMR replaces a sub-agency scheme whole, and a plain target predicts nothing."""
    root, sub = _agencies("SDMX", "SDMX", "AG"), _agencies("AG", "S1")
    msg = sl.StructureMessage(agency_schemes=[root, sub])
    assert _kept(plan(msg, target=_FMR).apply().expected[str(sub.urn)]) == []
    assert _kept(plan(msg, target=Target(version="3.0")).apply().expected[str(root.urn)]) == []


def test_expected_for_replace_counts_the_agencies_of_the_held_root_scheme():
    """`expected_for` counts the agencies of the scheme it is given as held, whatever the plan was given."""
    scheme = _agencies("SDMX", "SDMX", "AG")
    applied = plan(sl.StructureMessage(agency_schemes=[scheme]), target=_FMR).apply()
    held = _agencies("SDMX", "SDMX", "AG", "IAEG", "XX")
    found = applied.expected_for(action="replace", held=[held])[str(scheme.urn)]
    assert _kept(found) == ["agencies[IAEG]", "agencies[XX]"]
    assert found.covers("AgencyScheme.agencies[XX] (only right)")
    assert _kept(applied.expected_for(action="replace")[str(scheme.urn)]) == []


def test_an_append_of_the_root_scheme_states_only_what_an_append_keeps():
    scheme = _agencies("SDMX", "SDMX", "AG")
    applied = plan(sl.StructureMessage(agency_schemes=[scheme]), target=_FMR).apply()
    found = applied.expected_for(action="append")[str(scheme.urn)]
    assert {change.rule for change in found.read_back} == {"fmr.append-agencies-kept"}


def _time_period(dsd: sl.DataStructure, concepts: sl.ConceptScheme, codelist: sl.Codelist) -> sl.StructureMessage:
    return sl.StructureMessage(codelists=[codelist], concept_schemes=[concepts], data_structures=[dsd])


@pytest.mark.parametrize(
    ("component", "named"),
    [("attribute", "an attribute"), ("dimension", "a dimension enumerated by a codelist")],
)
def test_an_attribute_or_a_coded_dimension_named_time_period_is_asked_about(component: str, named: str):
    codelist = _codelist()
    msg, dsd, _ = _chain(codelist)
    (concepts,) = msg.concept_schemes
    if component == "attribute":
        attribute = sl.Attribute(
            id="TIME_PERIOD",
            concept=concepts.ref_to("D"),
            attachment=sl.AttachmentLevel.SERIES,
            related_dimensions=["D"],
            local_representation=sl.Facet(type="String"),
        )
        reserved = attrs.evolve(dsd, attributes=[attribute])
    else:
        coded = sl.Dimension(id="TIME_PERIOD", concept=concepts.ref_to("D"), local_representation=sl.Ref.to(codelist))
        reserved = attrs.evolve(dsd, dimensions=[*dsd.dimensions, coded])
    found = plan(_time_period(reserved, concepts, codelist), target=_FMR)
    (question,) = [q for q in found.questions if q.rule == "fmr.time-period-id"]
    assert question.question == (
        "AG:DSD(1.0.0): FMR reserves the id TIME_PERIOD for the time dimension, and refuses a data structure that "
        f"gives it to {named}. What should happen to it?"
    )
    assert ([o.id for o in question.options], question.recommended) == (["omit", "keep"], None)
    assert found.apply({question.key: "keep"}).expected[question.urn].verdict == "refused"


def test_a_text_dimension_named_time_period_asks_nothing():
    codelist = _codelist()
    msg, dsd, _ = _chain(codelist)
    (concepts,) = msg.concept_schemes
    text = sl.Dimension(id="TIME_PERIOD", concept=concepts.ref_to("D"), local_representation=sl.Facet(type="String"))
    found = plan(_time_period(attrs.evolve(dsd, dimensions=[*dsd.dimensions, text]), concepts, codelist), target=_FMR)
    assert [q for q in found.questions if q.rule == "fmr.time-period-id"] == []


def _reserved_chain() -> tuple[sl.StructureMessage, sl.DataStructure, sl.Dataflow, sl.Categorisation]:
    """A DSD with an attribute named ``TIME_PERIOD``, its flow, and a categorisation of the flow."""
    codelist = _codelist()
    msg, dsd, flow = _chain(codelist)
    (concepts,) = msg.concept_schemes
    attribute = sl.Attribute(
        id="TIME_PERIOD",
        concept=concepts.ref_to("D"),
        attachment=sl.AttachmentLevel.SERIES,
        related_dimensions=["D"],
        local_representation=sl.Facet(type="String"),
    )
    reserved = attrs.evolve(dsd, attributes=[attribute])
    scheme = sl.CategoryScheme(
        id="TOPICS",
        maintainer="AG",
        version="1.0.0",
        name={"en": "t"},
        categories=[sl.Category(id="T", name={"en": "t"})],
    )
    categorisation = sl.Categorisation(
        id="CAT",
        maintainer="AG",
        version="1.0.0",
        name={"en": "c"},
        source=sl.Ref.to(flow),
        target=sl.Ref[sl.Category].unresolved(scheme.ref_to("T").urn),
    )
    msg = attrs.evolve(msg, data_structures=[reserved], category_schemes=[scheme], categorisations=[categorisation])
    return msg, reserved, flow, categorisation


def test_an_fmr_omit_leaves_out_what_references_the_artefact():
    msg, dsd, flow, categorisation = _reserved_chain()
    found = plan(msg, target=_FMR)
    (question,) = [q for q in found.questions if q.rule == "fmr.time-period-id"]
    assert question.option("omit").consequence == "left out of the result, with what references it"
    applied = found.apply({question.key: "omit"})
    left = {urn for urn, fate in applied.fates.items() if fate.kind == "omitted"}
    assert left == {str(dsd.urn), str(flow.urn), str(categorisation.urn)}
    assert {str(sl.artefact_urn(a)) for a in applied.message.all_artefacts()} == {
        str(a.urn) for a in (*msg.codelists, *msg.concept_schemes, *msg.category_schemes)
    }
    assert {e.verdict for e in applied.expected.values()} == {"accepted"}
    flow_fate, categorisation_fate = applied.fates[str(flow.urn)], applied.fates[str(categorisation.urn)]
    assert (flow_fate.rule, flow_fate.reason) == (
        "fmr.time-period-id",
        f"it references {dsd.urn}, which is left out",
    )
    assert categorisation_fate.reason == f"it references {flow.urn}, which is left out"
    assert categorisation_fate.answers == {question.key: "omit"}


def test_an_fmr_keep_leaves_the_referrers_in_and_refuses_them():
    """Discrimination: only the omit takes the referrers out."""
    msg, dsd, flow, categorisation = _reserved_chain()
    found = plan(msg, target=_FMR)
    (question,) = [q for q in found.questions if q.rule == "fmr.time-period-id"]
    applied = found.apply({question.key: "keep"})
    assert [fate.kind for fate in applied.fates.values()].count("omitted") == 0
    assert applied.expected[str(flow.urn)].follows == str(dsd.urn)
    assert applied.expected[str(categorisation.urn)].follows == str(flow.urn)


def test_an_omit_in_favour_of_another_version_takes_no_referrers():
    urn = sl.Codelist.urn_for(agency="AG", id="CL", version="1.0")
    with pytest.raises(ValueError, match="nothing follows it out"):
        sl.migration.Omit(urn=urn, by=attrs.evolve(urn, version="1.0.0"), referrers=True)


def _left_out(codelist: sl.Codelist) -> tuple[sl.migration.Applied, sl.DataStructure, sl.Dataflow]:
    """An FMR result that left *codelist* out and kept the DSD and flow that reference it."""
    msg, dsd, flow = _chain(codelist)
    kept = attrs.evolve(msg, codelists=[])
    urns = [str(sl.artefact_urn(a)) for a in kept.all_artefacts()]
    resolved = {urn: Expected(urn=urn, verdict="accepted") for urn in urns}
    fates = {urn: sl.migration.Fate(urn=urn, kind="migrated", new_urn=urn) for urn in urns}
    fates[str(codelist.urn)] = sl.migration.Fate(urn=str(codelist.urn), kind="omitted", new_urn=None)
    applied = sl.migration.Applied(
        message=kept,
        fates=fates,
        expected=_omit.unresolved(kept, resolved, [str(codelist.urn)]),
        target=_FMR,
        resolved=resolved,
    )
    return applied, dsd, flow


def test_a_reference_to_an_artefact_left_out_is_expected_refused():
    codelist = _codelist()
    applied, dsd, flow = _left_out(codelist)
    found = applied.expected
    assert (found[str(dsd.urn)].verdict, found[str(dsd.urn)].follows) == ("refused", str(codelist.urn))
    assert found[str(dsd.urn)].reason == f"it references {codelist.urn}, which the plan leaves out"
    assert (found[str(flow.urn)].verdict, found[str(flow.urn)].follows) == ("refused", str(dsd.urn))
    assert found[str(flow.urn)].reason == f"it references {dsd.urn}, which the target refuses"
    assert [e.verdict for e in found.values()].count("refused") == 2
    assert applied.expected_for(action="replace") == dict(found)


@pytest.mark.parametrize("action", ["replace", "append"])
def test_a_reference_to_an_artefact_left_out_and_held_is_not_refused(action: Literal["replace", "append"]):
    codelist = _codelist()
    applied, dsd, flow = _left_out(codelist)
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).AG"
    found = applied.expected_for(action=action, held=[codelist, declared])
    assert (found[str(dsd.urn)].verdict, found[str(flow.urn)].verdict) == ("accepted", "accepted")
    refused = applied.expected_for(action=action, held=[declared])
    assert (refused[str(dsd.urn)].verdict, refused[str(flow.urn)].verdict) == ("refused", "refused")
