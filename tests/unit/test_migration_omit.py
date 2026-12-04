"""Leaving artefacts out by URN, and what references them (GH-441); one hop of references (GH-13)."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Target, omit, referrers

pytestmark = pytest.mark.unit


def _codelist(id_: str = "CL", version: str = "1.0.0") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer="AG", version=version, name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _concepts() -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS", maintainer="AG", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )


def _dsd(id_: str, representation: sl.Ref[sl.Codelist]) -> sl.DataStructure:
    return sl.DataStructure(
        id=id_,
        maintainer="AG",
        version="1.0.0",
        name={"en": id_},
        dimensions=[sl.Dimension(id="D", concept=_concepts().ref_to("D"), representation=representation)],
    )


def _chain() -> tuple[sl.StructureMessage, sl.Codelist, sl.DataStructure, sl.Dataflow, sl.Codelist]:
    """A codelist, the DSD it enumerates, that DSD's flow, and a codelist nothing references."""
    codelist, kept = _codelist(), _codelist("CL_KEPT")
    dsd = _dsd("DSD", sl.Ref.to(codelist))
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name={"en": "df"}, structure=sl.Ref.to(dsd))
    msg = sl.StructureMessage(
        codelists=[codelist, kept], concept_schemes=[_concepts()], data_structures=[dsd], dataflows=[flow]
    )
    return msg, codelist, dsd, flow, kept


# ── outbound_refs ──────────────────────────────────────────────────────────


def test_outbound_refs_names_each_maintainable_once_and_items_by_their_scheme():
    _, codelist, dsd, flow, _ = _chain()
    assert [str(urn) for urn in sl.outbound_refs(dsd)] == sorted([str(codelist.urn), str(_concepts().urn)])
    assert [str(urn) for urn in sl.outbound_refs(flow)] == [str(dsd.urn)]
    assert sl.outbound_refs(codelist) == []


def test_outbound_refs_keeps_a_late_bound_version_as_spelled():
    wildcard = sl.Codelist.urn_for(agency="AG", id="CL", version="1+.0.0")
    (named, _) = sl.outbound_refs(_dsd("DSD", sl.Ref[sl.Codelist].unresolved(wildcard)))
    assert str(named) == str(wildcard)


# ── referrers ──────────────────────────────────────────────────────────────


def test_referrers_follow_transitively_each_naming_what_it_references():
    msg, codelist, dsd, flow, _ = _chain()
    assert referrers(msg, [str(codelist.urn)]) == {str(dsd.urn): str(codelist.urn), str(flow.urn): str(dsd.urn)}


def test_referrers_of_what_nothing_references_are_none():
    msg, _, _, flow, kept = _chain()
    assert referrers(msg, [str(kept.urn), str(flow.urn)]) == {}


def test_referrers_follow_a_late_bound_reference_and_a_urn_the_message_lacks():
    """The DSD names CL 1.0+.0, which binds 1.4.0 and not 2.0.0; the message need not hold either."""
    dsd = _dsd("DSD", sl.Ref[sl.Codelist].unresolved(sl.Codelist.urn_for(agency="AG", id="CL", version="1.0+.0")))
    msg = sl.StructureMessage(concept_schemes=[_concepts()], data_structures=[dsd])
    missing = str(_codelist(version="1.4.0").urn)
    assert referrers(msg, [missing]) == {str(dsd.urn): missing}
    assert referrers(msg, [str(_codelist(version="2.0.0").urn)]) == {}


# ── omit ───────────────────────────────────────────────────────────────────


def _omitted(plan: sl.migration.Plan) -> dict[str, str]:
    return {change.urn: change.reason for change in plan.changes if change.rule == "artefact.omitted"}


def test_omit_leaves_out_the_named_artefacts_and_their_referrers():
    msg, codelist, dsd, flow, kept = _chain()
    plan = sl.migration.plan(msg, target=Target(version="3.0", rules=[omit(str(codelist.urn), reason="held back")]))
    assert _omitted(plan) == {
        str(codelist.urn): "held back",
        str(dsd.urn): f"it references {codelist.urn}, which is left out",
        str(flow.urn): f"it references {dsd.urn}, which is left out",
    }
    held = {str(artefact.urn) for artefact in plan.apply().message.all_artefacts()}
    assert held == {str(kept.urn), str(_concepts().urn)}


def test_omit_of_a_urn_the_message_lacks_leaves_out_only_its_referrers():
    msg, codelist, dsd, flow, _ = _chain()
    absent = msg.codelists[str(codelist.urn).rsplit("=", 1)[1]]
    without = sl.StructureMessage(
        codelists=[c for c in msg.codelists if c is not absent],
        concept_schemes=msg.concept_schemes,
        data_structures=[dsd],
        dataflows=[flow],
    )
    plan = sl.migration.plan(without, target=Target(version="3.0", rules=[omit(str(codelist.urn), reason="gone")]))
    assert set(_omitted(plan)) == {str(dsd.urn), str(flow.urn)}
