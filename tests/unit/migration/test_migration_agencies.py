"""The agency rule: every sub-agency a message's maintainers name is declared by its parent's scheme."""

from collections.abc import Callable

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Target

pytestmark = pytest.mark.unit

_TARGET = Target(version="3.0")


def _codelist(maintainer: str) -> sl.Codelist:
    return sl.Codelist(
        id="CL", maintainer=maintainer, version="1.0.0", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )


def _scheme(maintainer: str, *agencies: str) -> sl.AgencyScheme:
    return sl.AgencyScheme(
        id="AGENCIES",
        maintainer=maintainer,
        name={"en": "agencies"},
        agencies=[sl.Agency(id=a, name={"en": a}) for a in agencies],
    )


def _rules(plan: sl.migration.Plan) -> set[str]:
    return {f.rule for f in (*plan.changes, *plan.blocked) if f.rule.startswith("agency.")}


def _unnamed(plan: sl.migration.Plan) -> dict[str, sl.migration.Blocked]:
    """Each ``agency.unnamed`` block, by its URN after the class: ``CA1:AGENCIES(1.0).QOL`` for an agency."""
    return {b.urn.partition("=")[2]: b for b in plan.blocked if b.rule == "agency.unnamed"}


def test_a_sub_agency_without_names_is_blocked_once_for_itself_and_once_for_its_new_scheme():
    codelist = _codelist("CA1.QOL")
    plan = sl.migration.plan(sl.StructureMessage(codelists=[codelist]), target=_TARGET)
    blocked = _unnamed(plan)
    assert set(blocked) == {"CA1:AGENCIES(1.0).QOL", "CA1:AGENCIES(1.0)"}
    agency, scheme = blocked["CA1:AGENCIES(1.0).QOL"], blocked["CA1:AGENCIES(1.0)"]
    assert agency.urn == "urn:sdmx:org.sdmx.infomodel.base.Agency=CA1:AGENCIES(1.0).QOL"
    assert agency.reason.endswith("agency_names= has none for CA1.QOL")
    assert scheme.reason.endswith("agency_names= has none for CA1:AGENCIES")
    assert agency.holds == scheme.holds == (str(codelist.urn),)


def test_with_names_the_scheme_is_added_and_declares_the_agency():
    names = {"CA1.QOL": {"en": "Quality of Life"}, "CA1:AGENCIES": {"en": "CA1 agencies"}}
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1.QOL")]), target=_TARGET, agency_names=names)
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == (None, "QOL")
    migrated = plan.apply().message
    (scheme,) = migrated.agency_schemes
    assert (scheme.agency_id, scheme.id) == ("CA1", "AGENCIES")
    assert scheme.agencies["QOL"].name["en"].text == "Quality of Life"
    assert scheme.name["en"].text == "CA1 agencies"
    assert sl.to_xml(migrated, version="3.0")


def test_a_held_scheme_is_extended_and_needs_no_scheme_name():
    msg = sl.StructureMessage(codelists=[_codelist("CA1.QOL")], agency_schemes=[_scheme("CA1", "OTHER")])
    plan = sl.migration.plan(msg, target=_TARGET, agency_names={"CA1.QOL": {"en": "Quality of Life"}})
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == ("OTHER", "OTHER, QOL")
    (scheme,) = plan.apply().message.agency_schemes
    assert scheme.agencies.ids() == ["OTHER", "QOL"]


def test_a_declared_sub_agency_and_a_top_level_agency_ask_nothing():
    declared = sl.StructureMessage(codelists=[_codelist("CA1.QOL")], agency_schemes=[_scheme("CA1", "QOL")])
    assert _rules(sl.migration.plan(declared, target=_TARGET)) == set()
    assert _rules(sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1")]), target=_TARGET)) == set()


def test_a_deeper_sub_agency_needs_every_agency_above_it_declared():
    """``CA1.QOL`` maintains nothing in the message but the scheme that must declare ``X``."""
    codelist = _codelist("CA1.QOL.X")
    plan = sl.migration.plan(sl.StructureMessage(codelists=[codelist]), target=_TARGET)
    blocked = _unnamed(plan)
    assert set(blocked) == {
        "CA1.QOL:AGENCIES(1.0).X",
        "CA1.QOL:AGENCIES(1.0)",
        "CA1:AGENCIES(1.0).QOL",
        "CA1:AGENCIES(1.0)",
    }
    assert blocked["CA1:AGENCIES(1.0).QOL"].holds == (str(codelist.urn),)


def test_a_held_parent_scheme_is_extended_with_the_agency_a_new_scheme_needs():
    """The parent's scheme declares other agencies, and gains the one that maintains the scheme added."""
    names = {"CA1.QOL": {"en": "Quality of life"}, "CA1.QOL.X": {"en": "X"}, "CA1.QOL:AGENCIES": {"en": "QOL"}}
    msg = sl.StructureMessage(codelists=[_codelist("CA1.QOL.X")], agency_schemes=[_scheme("CA1", "ENV")])
    plan = sl.migration.plan(msg, target=_TARGET, agency_names=names)
    assert _rules(plan) == {"agency.scheme"}
    schemes = {scheme.agency_id: scheme.agencies.ids() for scheme in plan.apply().message.agency_schemes}
    assert schemes == {"CA1": ["ENV", "QOL"], "CA1.QOL": ["X"]}


def test_every_sub_agency_of_one_parent_is_declared_in_one_change():
    msg = sl.StructureMessage(codelists=[_codelist("CA1.QOL"), attrs.evolve(_codelist("CA1.ENV"), id="CL2")])
    names = {"CA1.QOL": {"en": "q"}, "CA1.ENV": {"en": "e"}, "CA1:AGENCIES": {"en": "a"}}
    plan = sl.migration.plan(msg, target=_TARGET, agency_names=names)
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert change.after == "ENV, QOL"


def _root(*agencies: str) -> sl.AgencyScheme:
    """The `SDMX:AGENCIES` a .Stat NSI space serves, declaring *agencies*."""
    return _scheme("SDMX", *agencies)


def test_a_top_level_agency_the_held_root_scheme_lacks_is_blocked_without_a_name():
    """fdi-design's SDMX:AGENCIES declares 29 agencies, and not UNICEF, which maintains 19 artefacts."""
    # Regression: GH-440.
    codelist = _codelist("UNICEF")
    msg = sl.StructureMessage(codelists=[codelist], agency_schemes=[_root("ESTAT")])
    blocked = _unnamed(sl.migration.plan(msg, target=_TARGET))
    assert set(blocked) == {"SDMX:AGENCIES(1.0).UNICEF"}
    assert blocked["SDMX:AGENCIES(1.0).UNICEF"].reason.endswith("agency_names= has none for UNICEF")
    assert blocked["SDMX:AGENCIES(1.0).UNICEF"].holds == (str(codelist.urn),)


def test_a_named_top_level_agency_extends_the_held_root_scheme():
    msg = sl.StructureMessage(codelists=[_codelist("UNICEF")], agency_schemes=[_root("ESTAT")])
    plan = sl.migration.plan(msg, target=_TARGET, agency_names={"UNICEF": {"en": "UNICEF"}})
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == ("ESTAT", "ESTAT, UNICEF")
    migrated = plan.apply().message
    (scheme,) = migrated.agency_schemes
    assert scheme.agencies.ids() == ["ESTAT", "UNICEF"]
    assert sl.to_xml(migrated, version="3.0")


def test_a_sub_agency_needs_its_top_level_agency_in_the_held_root_scheme():
    codelist, scheme = _codelist("CA1.QOL"), _scheme("CA1", "QOL")
    msg = sl.StructureMessage(codelists=[codelist], agency_schemes=[_root("ESTAT"), scheme])
    blocked = _unnamed(sl.migration.plan(msg, target=_TARGET))
    assert set(blocked) == {"SDMX:AGENCIES(1.0).CA1"}
    assert blocked["SDMX:AGENCIES(1.0).CA1"].reason.endswith("agency_names= has none for CA1")
    # CA1 undeclared holds back what it maintains and what its sub-agencies do.
    assert set(blocked["SDMX:AGENCIES(1.0).CA1"].holds) == {str(codelist.urn), str(scheme.urn)}


def test_a_top_level_agency_the_root_scheme_declares_or_sdmx_itself_asks_nothing():
    declared = sl.StructureMessage(codelists=[_codelist("UNICEF")], agency_schemes=[_root("UNICEF")])
    assert _rules(sl.migration.plan(declared, target=_TARGET)) == set()
    sdmx = sl.StructureMessage(codelists=[_codelist("SDMX")], agency_schemes=[_root("ESTAT")])
    assert _rules(sl.migration.plan(sdmx, target=_TARGET)) == set()


def test_an_agency_whose_artefacts_a_caller_leaves_out_needs_no_declaring():
    msg = sl.StructureMessage(codelists=[_codelist("UNICEF")], agency_schemes=[_root("ESTAT")])
    target = Target(version="3.0", rules=[sl.migration.omit_agencies("UNICEF")])
    assert _rules(sl.migration.plan(msg, target=target)) == {"agency.omitted"}


_FMR = Target.fmr("12.5.0")


def test_on_fmr_a_top_level_agency_it_does_not_declare_is_blocked_without_a_name():
    """design-dev serves no SDMX:AGENCIES, and an FMR that declares SDMX alone refuses `STC`'s artefacts."""
    # Regression: GH-464.
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("STC")]), target=_FMR)
    blocked = _unnamed(plan)
    assert set(blocked) == {"SDMX:AGENCIES(1.0).STC"}
    assert blocked["SDMX:AGENCIES(1.0).STC"].reason.endswith("agency_names= has none for STC")


def test_on_fmr_a_named_top_level_agency_is_sent_in_a_scheme_under_fmrs_name():
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[_codelist("STC")]), target=_FMR, agency_names={"STC": {"en": "Statistics"}}
    )
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == (None, "STC")
    assert "FMR's own SDMX:AGENCIES declares 1, and FMR adds the agencies sent to them" in change.reason
    migrated = plan.apply().message
    (scheme,) = migrated.agency_schemes
    assert (scheme.agency_id, scheme.id, scheme.name["en"].text) == ("SDMX", "AGENCIES", "SDMX Agency Scheme")
    assert scheme.agencies.ids() == ["STC"]
    assert sl.to_xml(migrated, version="3.0")


def test_on_fmr_an_agency_the_held_root_scheme_declares_asks_nothing():
    msg = sl.StructureMessage(codelists=[_codelist("ECB")])
    assert _rules(sl.migration.plan(msg, target=_FMR, held=[_root("SDMX", "ECB")])) == set()
    declared = "urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ECB"
    assert _rules(sl.migration.plan(msg, target=_FMR, held=[declared])) == set()
    # A scheme named by URN alone declares nothing known, and another agency's scheme no top-level agency.
    for held in (str(_root().urn), _scheme("ECB", "ECB")):
        assert set(_unnamed(sl.migration.plan(msg, target=_FMR, held=[held]))) == {"SDMX:AGENCIES(1.0).ECB"}


def test_on_fmr_with_nothing_held_only_sdmx_is_declared():
    """A new FMR 12.5.0 declares SDMX alone; the sdmxio image's demo data adds ESTAT and 17 more."""
    msg = sl.StructureMessage(codelists=[_codelist("ESTAT"), attrs.evolve(_codelist("SDMX"), id="CL2")])
    assert set(_unnamed(sl.migration.plan(msg, target=_FMR))) == {"SDMX:AGENCIES(1.0).ESTAT"}
    named = sl.migration.plan(msg, target=_FMR, agency_names={"ESTAT": {"en": "Eurostat"}})
    (scheme,) = named.apply().message.agency_schemes
    assert scheme.agencies.ids() == ["ESTAT"]


def test_on_fmr_the_scheme_sent_declares_what_the_held_root_scheme_lacks():
    msg = sl.StructureMessage(codelists=[_codelist("ESTAT"), attrs.evolve(_codelist("STC"), id="CL2")])
    names = {"ESTAT": {"en": "Eurostat"}, "STC": {"en": "Statistics"}}
    plan = sl.migration.plan(msg, target=_FMR, agency_names=names, held=[_root("SDMX", "STC")])
    (scheme,) = plan.apply().message.agency_schemes
    assert scheme.agencies.ids() == ["ESTAT"]


def test_on_fmr_a_sub_agency_needs_its_top_level_agency_declared_too():
    """`CA1:AGENCIES` is refused while FMR cannot resolve its maintainer `CA1`."""
    # Regression: GH-464.
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1.QOL")]), target=_FMR)
    # FMR's own SDMX:AGENCIES has a name, so only CA1's scheme needs one.
    assert set(_unnamed(plan)) == {"CA1:AGENCIES(1.0).QOL", "CA1:AGENCIES(1.0)", "SDMX:AGENCIES(1.0).CA1"}


def test_on_fmr_a_held_root_scheme_is_extended_only_with_what_fmr_lacks():
    msg = sl.StructureMessage(
        codelists=[_codelist("ECB"), attrs.evolve(_codelist("STC"), id="CL2")], agency_schemes=[_root("UNICEF")]
    )
    plan = sl.migration.plan(msg, target=_FMR, agency_names={"STC": {"en": "Statistics"}}, held=[_root("SDMX", "ECB")])
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == ("UNICEF", "UNICEF, STC")
    assert not [b for b in plan.blocked if b.rule == "agency.unnamed"]


# ── One block per agency, and leaving them out (GH-480) ────────────────────


def test_a_scheme_declares_the_named_agencies_and_blocks_only_the_unnamed():
    qol, env = _codelist("CA1.QOL"), attrs.evolve(_codelist("CA1.ENV"), id="CL2")
    names = {"CA1.QOL": {"en": "q"}, "CA1:AGENCIES": {"en": "a"}}
    plan = sl.migration.plan(sl.StructureMessage(codelists=[qol, env]), target=_TARGET, agency_names=names)
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert change.after == "QOL"
    blocked = _unnamed(plan)
    assert set(blocked) == {"CA1:AGENCIES(1.0).ENV"}
    assert blocked["CA1:AGENCIES(1.0).ENV"].holds == (str(env.urn),)


def _unicef() -> tuple[sl.StructureMessage, sl.Codelist, sl.DataStructure, sl.Codelist]:
    """A UNICEF codelist, an ESTAT DSD it enumerates, an ESTAT codelist alone, and a root scheme lacking UNICEF."""
    unicef, alone = _codelist("UNICEF"), _codelist("ESTAT")
    concepts = sl.ConceptScheme(
        id="CS", maintainer="ESTAT", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="ESTAT",
        version="1.0.0",
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=sl.Ref.to(unicef))],
    )
    msg = sl.StructureMessage(
        codelists=[unicef, alone], concept_schemes=[concepts], data_structures=[dsd], agency_schemes=[_root("ESTAT")]
    )
    return msg, unicef, dsd, alone


def test_unnamed_omit_leaves_out_what_an_unnamed_agency_maintains_and_what_references_it():
    msg, unicef, dsd, alone = _unicef()
    plan = sl.migration.plan(msg, target=_TARGET, unnamed="omit")
    assert _unnamed(plan) == {}
    left_out = {c.urn: c.reason for c in plan.changes if c.rule == "agency.unnamed"}
    assert set(left_out) == {str(unicef.urn), str(dsd.urn)}
    assert left_out[str(unicef.urn)].startswith("UNICEF has no name in agency_names=")
    applied = plan.apply()
    assert applied.fates[str(unicef.urn)].rule == "agency.unnamed"
    assert applied.fates[str(alone.urn)].kind == "migrated"


def test_unnamed_block_is_the_default_and_holds_back_the_same_artefact():
    """Discrimination for ``omit``: the same message blocks, with the artefact it leaves out in ``holds``."""
    msg, unicef, *_ = _unicef()
    plan = sl.migration.plan(msg, target=_TARGET)
    assert [c for c in plan.changes if c.rule == "agency.unnamed"] == []
    assert _unnamed(plan)["SDMX:AGENCIES(1.0).UNICEF"].holds == (str(unicef.urn),)


def test_unnamed_omit_leaves_out_what_a_new_scheme_with_no_name_would_declare():
    codelist = _codelist("CA1.QOL")
    names = {"CA1.QOL": {"en": "q"}}
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[codelist]), target=_TARGET, agency_names=names, unnamed="omit"
    )
    (change,) = [c for c in plan.changes if c.rule == "agency.unnamed"]
    assert change.urn == str(codelist.urn)
    assert change.reason.startswith("CA1:AGENCIES has no name")
    assert plan.blocked == ()


#: `plan` with its argument types erased, to pass a value its annotation refuses.
_loose_plan: Callable[..., object] = sl.migration.plan


def test_unnamed_takes_block_or_omit():
    with pytest.raises(ValueError, match="it takes 'block' or 'omit'"):
        _loose_plan(sl.StructureMessage(), target=_TARGET, unnamed="drop")
