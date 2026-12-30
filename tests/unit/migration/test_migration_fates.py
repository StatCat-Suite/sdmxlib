"""`Plan.apply` reports what it did with each artefact, and the old to new URN map."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Fate, Target, omit, plan
from tests.support import repo

pytestmark = pytest.mark.unit

_3_0 = Target(version="3.0")


def _codelist(id_: str = "CL", agency: str = "AG") -> sl.Codelist:
    return sl.Codelist(
        id=id_, maintainer=agency, version="1.0", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _chain() -> tuple[sl.StructureMessage, sl.Codelist, sl.DataStructure, sl.Dataflow, sl.Codelist]:
    """A codelist, the DSD it enumerates, that DSD's flow, and a codelist nothing references, all at 2.1's ``1.0``."""
    codelist, alone = _codelist(), _codelist("CL_ALONE")
    concepts = sl.ConceptScheme(
        id="CS", maintainer="AG", version="1.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=sl.Ref.to(codelist))],
    )
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0", name={"en": "f"}, structure=sl.Ref.to(dsd))
    msg = sl.StructureMessage(
        codelists=[codelist, alone], concept_schemes=[concepts], data_structures=[dsd], dataflows=[flow]
    )
    return msg, codelist, dsd, flow, alone


def _key(rule: str, artefact: sl.Codelist | sl.DataStructure | sl.Dataflow) -> str:
    return f"{rule}@{artefact.urn}"


def _at(artefact: sl.Codelist | sl.DataStructure | sl.Dataflow, version: str) -> str:
    return str(artefact.urn).replace("(1.0)", f"({version})")


def test_a_moved_artefact_names_its_new_urn_and_the_answer_behind_it():
    msg, codelist, *_ = _chain()
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    assert applied.fates[str(codelist.urn)] == Fate(
        urn=str(codelist.urn),
        kind="migrated",
        new_urn=_at(codelist, "1.0.0"),
        answers={_key("version.non-final", codelist): "final"},
    )


def test_moves_maps_each_moved_source_urn_to_the_urn_in_the_result():
    msg, codelist, dsd, flow, alone = _chain()
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    concepts = str(msg.concept_schemes[0].urn)
    assert applied.moves == {str(a.urn): _at(a, "1.0.0") for a in (codelist, alone, dsd, flow)} | {
        concepts: concepts.replace("(1.0)", "(1.0.0)")
    }
    assert {str(a.urn) for a in applied.message.all_artefacts()} == set(applied.moves.values())


def test_moves_leaves_out_an_artefact_that_kept_its_urn():
    """Discrimination for the map: open questions under ``partial=True`` move nothing, so the map is empty."""
    msg, codelist, *_ = _chain()
    applied = plan(msg, target=_3_0).apply(partial=True)
    assert applied.moves == {}
    fate = applied.fates[str(codelist.urn)]
    assert (fate.kind, fate.new_urn, fate.answers) == ("migrated", str(codelist.urn), {})


def test_an_omitted_artefact_names_the_rule_and_the_reason():
    msg, codelist, dsd, flow, alone = _chain()
    target = Target(version="3.0", rules=[omit(str(codelist.urn), reason="held back")])
    applied = plan(msg, target=target, policy={"version.non-final": "final"}).apply()
    held = applied.fates[str(codelist.urn)]
    assert (held.kind, held.new_urn, held.rule, held.reason) == ("omitted", None, "artefact.omitted", "held back")
    assert held.changes == (_key("artefact.omitted", codelist),)
    # What references it goes with it, each saying why.
    assert applied.fates[str(dsd.urn)].reason == f"it references {codelist.urn}, which is left out"
    assert applied.fates[str(flow.urn)].kind == "omitted"
    assert applied.fates[str(alone.urn)].kind == "migrated"


def test_an_artefact_left_out_by_an_answer_names_the_question_and_its_consequence():
    msg, _, _, _, alone = _chain()
    answers = {_key("version.non-final", alone): "omit"}
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply(answers)
    fate = applied.fates[str(alone.urn)]
    assert (fate.kind, fate.rule) == ("omitted", "version.non-final")
    assert fate.reason is not None
    assert fate.reason.startswith("left out of the result")
    assert fate.answers == answers


def test_an_added_scheme_names_the_rule_that_added_it():
    sub = _codelist("CL_SUB", agency="AG.SUB")
    names = {"AG.SUB": {"en": "sub"}, "AG:AGENCIES": {"en": "AG agencies"}}
    applied = plan(
        sl.StructureMessage(codelists=[sub]), target=_3_0, policy={"version.non-final": "final"}, agency_names=names
    ).apply()
    scheme = str(sl.AgencyScheme.urn_for(agency="AG", id="AGENCIES", version="1.0"))
    fate = applied.fates[scheme]
    assert (fate.kind, fate.new_urn, fate.rule) == ("added", scheme, "agency.scheme")
    assert fate.changes == (f"agency.scheme@{scheme}",)
    assert scheme not in applied.moves


def test_a_rename_and_a_version_move_compose_into_one_new_urn():
    low = _codelist("cl_low")
    policy = {"fmr.id-case": "rename", "version.non-final": "final"}
    applied = plan(sl.StructureMessage(codelists=[low]), target=Target.fmr("12.5.0"), policy=policy).apply(partial=True)
    fate = applied.fates[str(low.urn)]
    assert fate.new_urn == "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_LOW(1.0.0)"
    assert fate.answers == {_key("fmr.id-case", low): "rename", _key("version.non-final", low): "final"}
    assert applied.moves == {str(low.urn): fate.new_urn}


def _applied() -> list[tuple[sl.StructureMessage, Applied]]:
    """Each kind of fate, alone and together, with the message planned."""
    msg, codelist, *_ = _chain()
    final = {"version.non-final": "final"}
    names = {"AG.SUB": {"en": "sub"}, "AG:AGENCIES": {"en": "AG agencies"}}
    with_sub = sl.StructureMessage(
        codelists=[*msg.codelists, _codelist("CL_SUB", agency="AG.SUB")],
        concept_schemes=msg.concept_schemes,
        data_structures=msg.data_structures,
        dataflows=msg.dataflows,
    )
    leave_out = Target(version="3.0", rules=[omit(str(codelist.urn), reason="held back")])
    bound = _bound()
    no_dsd = Target(version="3.0", rules=[omit(str(bound.data_structures[0].urn), reason="held back")])
    return [
        (msg, plan(msg, target=_3_0).apply(partial=True)),
        (msg, plan(msg, target=_3_0, policy=final).apply()),
        (msg, plan(msg, target=leave_out, policy=final).apply()),
        (with_sub, plan(with_sub, target=leave_out, policy=final, agency_names=names).apply()),
        (bound, plan(bound, target=no_dsd, policy=final).apply()),
    ]


#: The association `_bound`'s hierarchy would get, which goes with the DSD the last scenario leaves out.
_UNMADE = "urn:sdmx:org.sdmx.infomodel.codelist.HierarchyAssociation=TEST:HCL_GEO@DSD@REF_AREA(1.0)"

#: For each scenario of `_applied`, the artefacts sdmxlib would have added and left out.
_LEFT_OUT_ADDS: tuple[set[str], ...] = (set(), set(), set(), set(), {_UNMADE})


def _bound() -> sl.StructureMessage:
    """with_hierarchy.xml's HCL and codelist, with a DSD whose one dimension that codelist enumerates."""
    msg = sl.read(repo.ROOT / "tests" / "fixtures" / "sdmx_ml21" / "with_hierarchy.xml")
    assert isinstance(msg, sl.StructureMessage)
    concepts = sl.ConceptScheme(
        id="CS",
        maintainer="TEST",
        version="1.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id="REF_AREA", name={"en": "a"})],
    )
    dimension = sl.Dimension(
        id="REF_AREA", concept=concepts.ref_to("REF_AREA"), local_representation=sl.Ref.to(msg.codelists[0])
    )
    dsd = sl.DataStructure(id="DSD", maintainer="TEST", version="1.0", name={"en": "d"}, dimensions=[dimension])
    return attrs.evolve(msg, header=msg.header, concept_schemes=[concepts], data_structures=[dsd])


@pytest.mark.parametrize("index", range(5))
def test_the_fates_account_for_every_source_artefact_and_every_artefact_in_the_result(index: int):
    msg, applied = _applied()[index]
    source = {str(a.urn) for a in msg.all_artefacts()}
    kept = {f.new_urn for f in applied.fates.values() if f.kind != "omitted"}
    assert {f.urn for f in applied.fates.values() if f.kind != "added"} == source | _LEFT_OUT_ADDS[index]
    assert {str(a.urn) for a in applied.message.all_artefacts()} == kept


def test_the_scenarios_reach_every_kind_of_fate():
    """Discrimination for the accounting test: its scenarios hold a fate of each kind."""
    kinds = {fate.kind for _, applied in _applied() for fate in applied.fates.values()}
    assert kinds == {"migrated", "omitted", "added"}


@pytest.mark.parametrize("index", range(5))
def test_the_expectations_are_exactly_the_artefacts_in_the_result(index: int):
    _msg, applied = _applied()[index]
    assert set(applied.expected) == {str(a.urn) for a in applied.message.all_artefacts()}
    assert all(urn == expected.urn for urn, expected in applied.expected.items())


def _item(kind: str, artefact: sl.Codelist | sl.ConceptScheme | sl.DataStructure, item_id: str, version: str) -> str:
    """The URN of *artefact*'s item *item_id*, a *kind*, with the owner at *version*."""
    return f"urn:sdmx:org.sdmx.infomodel.{kind}=AG:{artefact.id}({version}).{item_id}"


def test_moved_resolves_an_item_through_its_owners_move():
    msg, codelist, dsd, _flow, _alone = _chain()
    (concepts,) = msg.concept_schemes
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    for kind, owner, item_id in (
        ("codelist.Code", codelist, "A"),
        ("conceptscheme.Concept", concepts, "D"),
        ("datastructure.Dimension", dsd, "D"),
    ):
        assert applied.moved(_item(kind, owner, item_id, "1.0")) == _item(kind, owner, item_id, "1.0.0")


def test_moved_on_an_artefact_is_its_entry_in_moves():
    msg, codelist, *_ = _chain()
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    assert applied.moved(str(codelist.urn)) == applied.moves[str(codelist.urn)] == _at(codelist, "1.0.0")


def test_moved_keeps_the_urn_of_what_did_not_move():
    msg, codelist, *_ = _chain()
    applied = plan(msg, target=_3_0).apply(partial=True)
    item = _item("codelist.Code", codelist, "A", "1.0")
    assert applied.moved(item) == item


def test_moved_is_none_for_an_item_of_an_artefact_left_out_or_an_item_the_result_lacks():
    msg, codelist, *_ = _chain()
    leave_out = Target(version="3.0", rules=[omit(str(codelist.urn), reason="held back")])
    applied = plan(msg, target=leave_out, policy={"version.non-final": "final"}).apply()
    assert applied.moved(_item("codelist.Code", codelist, "A", "1.0")) is None
    kept = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    assert kept.moved(_item("codelist.Code", codelist, "NOPE", "1.0")) is None


def test_moved_refuses_a_urn_the_source_did_not_hold():
    msg, *_ = _chain()
    applied = plan(msg, target=_3_0, policy={"version.non-final": "final"}).apply()
    with pytest.raises(ValueError, match="did not hold"):
        applied.moved("urn:sdmx:org.sdmx.infomodel.codelist.Code=AG:OTHER(1.0).A")
    with pytest.raises(ValueError, match="Invalid SDMX URN"):
        applied.moved("not a urn")


def test_moved_refuses_an_artefact_the_migration_added():
    _msg, applied = _applied()[3]
    (added,) = [fate.urn for fate in applied.fates.values() if fate.kind == "added"]
    with pytest.raises(ValueError, match="did not hold"):
        applied.moved(added)
