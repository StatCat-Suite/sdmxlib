"""The agency rule: every sub-agency a message's maintainers name is declared by its parent's scheme (GH-399)."""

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


def test_a_sub_agency_without_names_is_blocked_naming_what_is_missing():
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1.QOL")]), target=_TARGET)
    (blocked,) = [b for b in plan.blocked if b.rule == "agency.unnamed"]
    assert blocked.reason.endswith("agency_names= has none for CA1.QOL, CA1:AGENCIES")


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


def test_a_deeper_sub_agency_needs_its_own_parent_scheme():
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1.QOL.X")]), target=_TARGET)
    (blocked,) = [b for b in plan.blocked if b.rule == "agency.unnamed"]
    assert blocked.urn.endswith("AgencyScheme=CA1.QOL:AGENCIES(1.0)")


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
    """fdi-design's SDMX:AGENCIES declares 29 agencies, and not UNICEF, which maintains 19 artefacts (GH-440)."""
    msg = sl.StructureMessage(codelists=[_codelist("UNICEF")], agency_schemes=[_root("ESTAT")])
    (blocked,) = [b for b in sl.migration.plan(msg, target=_TARGET).blocked if b.rule == "agency.unnamed"]
    assert blocked.urn.endswith("AgencyScheme=SDMX:AGENCIES(1.0)")
    assert blocked.reason.endswith("agency_names= has none for UNICEF")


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
    msg = sl.StructureMessage(codelists=[_codelist("CA1.QOL")], agency_schemes=[_root("ESTAT"), _scheme("CA1", "QOL")])
    (blocked,) = [b for b in sl.migration.plan(msg, target=_TARGET).blocked if b.rule == "agency.unnamed"]
    assert blocked.urn.endswith("AgencyScheme=SDMX:AGENCIES(1.0)")
    assert blocked.reason.endswith("agency_names= has none for CA1")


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
    """design-dev serves no SDMX:AGENCIES, and an empty FMR refuses `STC`'s artefacts (GH-464)."""
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("STC")]), target=_FMR)
    (blocked,) = [b for b in plan.blocked if b.rule == "agency.unnamed"]
    assert blocked.urn.endswith("AgencyScheme=SDMX:AGENCIES(1.0)")
    assert blocked.reason.endswith("agency_names= has none for STC")


def test_on_fmr_a_named_top_level_agency_is_sent_in_a_scheme_under_fmrs_name():
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[_codelist("STC")]), target=_FMR, agency_names={"STC": {"en": "Statistics"}}
    )
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == (None, "STC")
    assert "fmr-12.5.0 declares 19 of its own" in change.reason
    migrated = plan.apply().message
    (scheme,) = migrated.agency_schemes
    assert (scheme.agency_id, scheme.id, scheme.name["en"].text) == ("SDMX", "AGENCIES", "SDMX Agency Scheme")
    assert scheme.agencies.ids() == ["STC"]
    assert sl.to_xml(migrated, version="3.0")


def test_on_fmr_an_agency_it_declares_asks_nothing():
    assert _rules(sl.migration.plan(sl.StructureMessage(codelists=[_codelist("ECB")]), target=_FMR)) == set()


def test_on_fmr_a_sub_agency_needs_its_top_level_agency_declared_too():
    """`CA1:AGENCIES` is refused while FMR cannot resolve its maintainer `CA1` (GH-464)."""
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_codelist("CA1.QOL")]), target=_FMR)
    blocked = {b.urn.rpartition("=")[2]: b.reason for b in plan.blocked if b.rule == "agency.unnamed"}
    assert set(blocked) == {"CA1:AGENCIES(1.0)", "SDMX:AGENCIES(1.0)"}
    assert blocked["SDMX:AGENCIES(1.0)"].endswith("agency_names= has none for CA1")


def test_on_fmr_a_held_root_scheme_is_extended_only_with_what_fmr_lacks():
    msg = sl.StructureMessage(
        codelists=[_codelist("ECB"), attrs.evolve(_codelist("STC"), id="CL2")], agency_schemes=[_root("UNICEF")]
    )
    plan = sl.migration.plan(msg, target=_FMR, agency_names={"STC": {"en": "Statistics"}})
    (change,) = [c for c in plan.changes if c.rule == "agency.scheme"]
    assert (change.before, change.after) == ("UNICEF", "UNICEF, STC")
    assert not [b for b in plan.blocked if b.rule == "agency.unnamed"]
