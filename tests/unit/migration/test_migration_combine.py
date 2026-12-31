"""`combine`: several sources' `Applied` as one load."""

from collections.abc import Iterator, Mapping

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Applied, Change, Combined, Expected, Omit, Rule, RuleEntry, Target, combine, plan
from sdmxlib.model.organisation import Agency, AgencyScheme

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")
_INCREMENT = "fmr.version-increment"
_ROOT = "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=SDMX:AGENCIES(1.0)"


def _codes(version: str, codes: str = "A", id_: str = "X", agency: str = "SDMX", name: str = "c") -> sl.Codelist:
    return sl.Codelist(
        id=id_,
        maintainer=agency,
        version=version,
        name={"en": name},
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _urn(version: str, id_: str = "X", agency: str = "SDMX") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist={agency}:{id_}({version})"


def _referrer(codelist: sl.Codelist) -> sl.ConceptScheme:
    return sl.ConceptScheme(
        id="CS",
        maintainer="SDMX",
        version="1.0.0",
        name={"en": "cs"},
        concepts=[sl.Concept(id="C", name={"en": "c"}, core_representation=sl.Ref.to(codelist))],
    )


_CS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=SDMX:CS(1.0.0)"


def _agencies(*ids: str, names: dict[str, str] | None = None) -> AgencyScheme:
    return AgencyScheme(
        id="AGENCIES",
        maintainer="SDMX",
        name={"en": "agencies"},
        agencies=[Agency(id=i, name={"en": (names or {}).get(i, i)}) for i in ids],
    )


def _applied(
    *artefacts: sl.MaintainableArtefact,
    target: Target = _FMR,
    policy: dict[str, str] | None = None,
    held: tuple[str, ...] = (),
) -> Applied:
    return plan(sl.StructureMessage.containing(*artefacts), target=target, policy=policy, held=held).apply()


def _verdicts(found: Mapping[str, Expected]) -> dict[str, str]:
    return {urn.partition("=")[2]: expected.verdict for urn, expected in found.items()}


def _two_sources() -> tuple[Applied, Applied]:
    """Two sources that load in neither order: each holds a version below one of the other's."""
    first = _applied(_codes("1.0.0"), _codes("1.7.0", "AB", id_="Y"))
    second = _applied(_codes("1.1.0", "AB"), _codes("1.6.0", id_="Y"))
    return first, second


@pytest.mark.parametrize("action", ["replace", "append"])
def test_versions_spread_across_sources_load_in_one_load(action: str):
    assert action in ("replace", "append")
    first, second = _two_sources()
    together = combine(first, second)
    found = together.expected_for(action="append" if action == "append" else "replace")
    assert _verdicts(found) == {
        "SDMX:X(1.0.0)": "accepted",
        "SDMX:X(1.1.0)": "accepted",
        "SDMX:Y(1.6.0)": "accepted",
        "SDMX:Y(1.7.0)": "accepted",
    }


def test_the_same_sources_refuse_a_version_in_either_order_one_at_a_time():
    """Discrimination: the scenario is one where a version is refused unless the sources load together."""
    first, second = _two_sources()
    after_first = second.expected_for(action="replace", held=first.message.all_artefacts())
    after_second = first.expected_for(action="replace", held=second.message.all_artefacts())
    assert (after_first[_urn("1.6.0", "Y")].verdict, after_first[_urn("1.6.0", "Y")].rule) == (
        "refused",
        "fmr.lower-version",
    )
    assert (after_second[_urn("1.0.0")].verdict, after_second[_urn("1.0.0")].rule) == ("refused", "fmr.lower-version")


def test_the_message_holds_every_artefact_once_and_origins_names_its_sources():
    shared = _codes("1.0.0")
    together = combine(_applied(shared, _codes("1.0.0", id_="Y")), _applied(shared, _codes("1.0.0", id_="Z")))
    assert [codelist.id for codelist in together.message.codelists] == ["X", "Y", "Z"]
    assert together.origins == {_urn("1.0.0"): (0, 1), _urn("1.0.0", "Y"): (0,), _urn("1.0.0", "Z"): (1,)}
    assert len(together.sources) == 2


def _refusing() -> Applied:
    """One source with a version its own plan expects refused for its step, and a referrer that follows it."""
    removed = _codes("1.1.0", "A")
    return _applied(_codes("1.0.0", "AB"), removed, _referrer(removed), policy={_INCREMENT: "keep"})


def test_one_source_combined_expects_what_the_source_expects():
    source = _refusing()
    refused = source.expected[_urn("1.1.0")]
    assert (refused.verdict, refused.rule) == ("refused", _INCREMENT)
    assert (source.expected[_CS].verdict, source.expected[_CS].follows) == ("refused", _urn("1.1.0"))
    together = combine(source)
    assert together.message.all_artefacts() == source.message.all_artefacts()
    assert together.expected == source.expected
    held = [_urn("1.0.0", "OTHER")]
    for action in ("replace", "append"):
        for granularity in ("artefact", "message"):
            assert together.expected_for(action=action, held=held, granularity=granularity) == source.expected_for(
                action=action, held=held, granularity=granularity
            )


def test_a_version_is_judged_for_its_step_from_another_sources_version():
    first, second = _applied(_codes("1.0.0", "AB")), _applied(_codes("1.0.1", "A"))
    assert _verdicts(first.expected) == {"SDMX:X(1.0.0)": "accepted"}
    assert _verdicts(second.expected) == {"SDMX:X(1.0.1)": "accepted"}
    found = combine(first, second).expected[_urn("1.0.1")]
    assert (found.verdict, found.rule) == ("refused", _INCREMENT)
    assert found.reason is not None
    assert "2.0.0" in found.reason


def test_a_version_at_its_step_from_another_sources_version_is_accepted():
    together = combine(_applied(_codes("1.0.0", "AB")), _applied(_codes("2.0.0", "A")))
    assert _verdicts(together.expected) == {"SDMX:X(1.0.0)": "accepted", "SDMX:X(2.0.0)": "accepted"}


def test_a_step_is_from_the_highest_version_accepted_before_it_and_a_sources_own_refusal_keeps_its_reason():
    source = _applied(_codes("1.0.0", "AB"), _codes("1.1.0", "A"), policy={_INCREMENT: "keep"})
    other = _applied(_codes("1.2.0", "A"))
    found = combine(source, other).expected
    assert found[_urn("1.1.0")] == source.expected[_urn("1.1.0")]
    # 1.1.0 is refused, so 1.2.0 is judged against 1.0.0, which it takes a code from.
    assert (found[_urn("1.2.0")].verdict, found[_urn("1.2.0")].rule) == ("refused", _INCREMENT)


def test_sent_as_one_message_the_versions_of_the_sources_do_not_refuse_each_other():
    together = combine(_applied(_codes("1.0.0", "AB")), _applied(_codes("1.0.1", "A")))
    whole = together.expected_for(action="replace", granularity="message")
    assert _verdicts(whole) == {"SDMX:X(1.0.0)": "accepted", "SDMX:X(1.0.1)": "accepted"}
    one_each = together.expected_for(action="replace")
    assert _verdicts(one_each) == {"SDMX:X(1.0.0)": "accepted", "SDMX:X(1.0.1)": "refused"}


def test_a_referrer_in_one_source_follows_a_version_refused_for_another_sources():
    removed = _codes("1.0.1", "A")
    together = combine(_applied(_codes("1.0.0", "AB")), _applied(removed, _referrer(removed)))
    found = together.expected[_CS]
    assert (found.verdict, found.follows) == ("refused", _urn("1.0.1"))


def test_one_urn_with_other_content_is_refused_naming_each_and_where_they_differ():
    first = _applied(_codes("1.0.0", name="one"), _codes("1.0.0", id_="Y", name="one"), _codes("1.0.0", id_="Z"))
    second = _applied(_codes("1.0.0", name="two"), _codes("1.0.0", id_="Y", name="two"), _codes("1.0.0", id_="Z"))
    with pytest.raises(ValueError, match=r"differ on 2 artefact\(s\)") as raised:
        combine(first, second)
    message = str(raised.value)
    assert f"{_urn('1.0.0')}: sources 0 and 1 differ at Codelist.name" in message
    assert f"{_urn('1.0.0', 'Y')}: sources 0 and 1 differ at Codelist.name" in message
    assert _urn("1.0.0", "Z") not in message


def test_one_urn_with_its_codes_in_another_order_is_other_content():
    with pytest.raises(ValueError, match=r"Codelist\.codes \(order\)"):
        combine(_applied(_codes("1.0.0", "AB")), _applied(_codes("1.0.0", "BA")))


def test_sources_with_different_targets_are_refused():
    with pytest.raises(ValueError, match="source 1 has another"):
        combine(_applied(_codes("1.0.0")), _applied(_codes("1.0.0"), target=Target(version="3.0")))


def test_no_source_is_refused():
    with pytest.raises(ValueError, match="at least one"):
        combine()


def test_a_target_that_is_not_fmr_combines_without_judging_versions():
    target = Target(version="3.0")
    together = combine(_applied(_codes("1.0.0", "AB"), target=target), _applied(_codes("1.0.1", "A"), target=target))
    assert _verdicts(together.expected) == {"SDMX:X(1.0.0)": "accepted", "SDMX:X(1.0.1)": "accepted"}
    assert together.expected_for(action="append") == dict(together.expected)


def test_an_agency_scheme_of_several_sources_declares_the_agencies_of_each():
    first = _applied(_agencies("ABS"), _codes("1.0.0", agency="ABS"))
    second = _applied(_agencies("ESTAT"), _codes("1.0.0", agency="ESTAT"))
    together = combine(first, second)
    (scheme,) = together.message.agency_schemes
    assert scheme.agencies.ids() == ["ABS", "ESTAT"]
    assert together.origins[_ROOT] == (0, 1)
    found = together.expected_for(action="append")
    assert _verdicts(found) == {
        "SDMX:AGENCIES(1.0)": "accepted",
        "ABS:X(1.0.0)": "accepted",
        "ESTAT:X(1.0.0)": "accepted",
    }


def _kept(expected: Expected) -> list[object]:
    return [change.after for change in expected.read_back if change.rule == "fmr.root-agencies-kept"]


def test_an_agency_another_sources_scheme_sends_is_not_expected_kept_by_the_registry():
    held = ("urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).ESTAT",)
    first = _applied(_agencies("ABS"), held=held)
    assert _kept(first.expected[_ROOT]) == ["ESTAT", "SDMX"]
    assert _kept(combine(first, _applied(_agencies("ESTAT"), held=held)).expected[_ROOT]) == ["SDMX"]
    assert _kept(combine(first, _applied(_agencies("OECD"), held=held)).expected[_ROOT]) == ["ESTAT", "SDMX"]


def test_an_agency_two_sources_declare_differently_is_refused():
    first = _applied(_agencies("ABS", "ESTAT"))
    second = _applied(_agencies("ABS", names={"ABS": "Australia"}))
    with pytest.raises(ValueError, match=r"AGENCIES\(1\.0\): sources 0 and 1 differ at AgencyScheme\.agencies\[ABS\]"):
        combine(first, second)


def _without(urn: str) -> Rule:
    """A caller's rule that leaves *urn* out and keeps what references it."""

    def find(msg: sl.StructureMessage) -> Iterator[Change]:
        if any(str(sl.artefact_urn(artefact)) == urn for artefact in msg.all_artefacts()):
            edits = (Omit(urn=sl.SdmxUrn.parse(urn)),)
            yield Change(rule="local.out", urn=urn, path="", before=None, after=None, reason="out", edits=edits)

    entry = RuleEntry(id="local.out", title="Out", explanation="Left out.", produces=("change",), source="caller")
    return Rule(find=find, catalogue=[entry])


def test_an_artefact_one_source_left_out_is_sent_from_a_source_that_holds_it():
    target = Target.fmr("12.5.0", rules=[_without(_urn("1.0.0"))])
    codelist = _codes("1.0.0")
    first = _applied(codelist, _referrer(codelist), target=target)
    assert first.fates[_urn("1.0.0")].kind == "omitted"
    assert (first.expected[_CS].verdict, first.expected[_CS].follows) == ("refused", _urn("1.0.0"))
    alone = combine(first, _applied(_codes("1.0.0", id_="Y"), target=target))
    assert (alone.expected[_CS].verdict, alone.expected[_CS].follows) == ("refused", _urn("1.0.0"))
    # The target's rule would leave the codelist out of any source planned for it, so this one is built.
    holder = Applied(
        message=sl.StructureMessage.containing(codelist),
        fates={},
        expected={_urn("1.0.0"): Expected(urn=_urn("1.0.0"), verdict="accepted")},
        target=target,
        resolved={_urn("1.0.0"): Expected(urn=_urn("1.0.0"), verdict="accepted")},
    )
    together = combine(first, holder)
    assert together.origins[_urn("1.0.0")] == (1,)
    assert _verdicts(together.expected) == {"SDMX:CS(1.0.0)": "accepted", "SDMX:X(1.0.0)": "accepted"}
    assert together.sources[0].fates[_urn("1.0.0")].kind == "omitted"


def test_replaces_are_those_of_every_source_each_once():
    held = (_urn("1.0.0"), _urn("1.0.0", "Y"))
    first = _applied(_codes("1.1.0", "AB"), policy={"fmr.held-version": "replace"}, held=held)
    second = _applied(
        _codes("1.1.0", "AB"), _codes("1.1.0", "AB", id_="Y"), policy={"fmr.held-version": "replace"}, held=held
    )
    together = combine(first, second)
    assert together.replaces == (_urn("1.1.0"), _urn("1.1.0", "Y"))
    found = together.expected_for(action="append", held=held, replace=together.replaces)
    assert _verdicts(found) == {"SDMX:X(1.1.0)": "accepted", "SDMX:Y(1.1.0)": "accepted"}
    assert _verdicts(together.expected_for(action="append", held=held)) == {
        "SDMX:X(1.1.0)": "refused",
        "SDMX:Y(1.1.0)": "refused",
    }


def test_urns_of_two_sources_that_differ_only_in_case_are_refused_for_fmr():
    first = _applied(_codes("1.0.0", id_="Cl"), policy={"fmr.id-case": "accept"})
    second = _applied(_codes("1.0.0", id_="CL"))
    with pytest.raises(ValueError, match="FMR holds an id upper-cased"):
        combine(first, second)
    plain = Target(version="3.0")
    together = combine(
        _applied(_codes("1.0.0", id_="Cl"), target=plain), _applied(_codes("1.0.0", id_="CL"), target=plain)
    )
    assert len(together.message.codelists) == 2


def test_written_gives_an_artefact_of_the_message_and_refuses_another_urn():
    together: Combined = combine(*_two_sources())
    found = together.written(_urn("1.6.0", "Y"))
    assert found is not None
    assert str(found.urn) == _urn("1.6.0", "Y")
    with pytest.raises(ValueError, match="holds no such artefact"):
        together.written(_urn("9.0.0"))


def _eurostat(description: str | None = "The statistical office", name: str = "Eurostat") -> AgencyScheme:
    """A ``SDMX:AGENCIES`` a source holds, declaring ``ESTAT``."""
    agency = Agency(id="ESTAT", name={"en": name})
    if description is not None:
        agency = attrs.evolve(agency, description={"en": description})
    return AgencyScheme(id="AGENCIES", maintainer="SDMX", name={"en": "SDMX Agency Scheme"}, agencies=[agency])


def _needing(id_: str, *held: AgencyScheme, name: str = "ESTAT from agency_names") -> Applied:
    """A source with a codelist ``ESTAT`` maintains, whose plan names the agency where no scheme held declares it."""
    msg = sl.StructureMessage.containing(*held, _codes("1.0.0", id_=id_, agency="ESTAT"))
    return plan(msg, target=_FMR, agency_names={"ESTAT": {"en": name}}).apply()


def _estat(together: Combined) -> Agency:
    (scheme,) = together.message.agency_schemes
    return scheme.agencies["ESTAT"]


def test_an_agency_declared_from_agency_names_gives_way_to_one_a_source_holds():
    holder = _applied(_eurostat(), _codes("1.0.0", agency="ESTAT"))
    needing = _needing("Y")
    assert needing.fates[_ROOT].kind == "added"
    (made_up,) = needing.message.agency_schemes
    assert made_up.agencies["ESTAT"].name["en"].text == "ESTAT from agency_names"
    for sources in ((holder, needing), (needing, holder)):
        together = combine(*sources)
        assert _estat(together) == _eurostat().agencies["ESTAT"]
        assert len(together.origins[_ROOT]) == 2


def test_an_agency_added_to_a_scheme_the_source_holds_gives_way_too():
    """The source's own scheme lacks the agency, so its fate is `migrated` and only the record tells it apart."""
    own = AgencyScheme(
        id="AGENCIES",
        maintainer="SDMX",
        name={"en": "SDMX Agency Scheme"},
        agencies=[Agency(id="ABS", name={"en": "ABS"})],
    )
    extended = _needing("Y", own)
    assert extended.fates[_ROOT].kind == "migrated"
    holder = _applied(_eurostat(), _codes("1.0.0", agency="ESTAT"))
    for sources in ((holder, extended), (extended, holder)):
        together = combine(*sources)
        (scheme,) = together.message.agency_schemes
        assert sorted(scheme.agencies.ids()) == ["ABS", "ESTAT"]
        assert _estat(together) == _eurostat().agencies["ESTAT"]


def test_a_scheme_added_whole_gives_way_to_the_fields_of_one_a_source_holds():
    held = attrs.evolve(_eurostat(), name={"en": "Our agencies"})
    holder = _applied(held, _codes("1.0.0", agency="ESTAT"))
    for sources in ((holder, _needing("Y")), (_needing("Y"), holder)):
        (scheme,) = combine(*sources).message.agency_schemes
        assert scheme.name["en"].text == "Our agencies"


def test_an_agency_two_sources_hold_differently_is_still_refused():
    """Discrimination: the agency gives way only where sdmxlib declared it."""
    first = _applied(_eurostat(), _codes("1.0.0", agency="ESTAT"))
    second = _applied(_eurostat(description=None), _codes("1.0.0", id_="Y", agency="ESTAT"))
    with pytest.raises(ValueError, match=r"differ at AgencyScheme\.agencies\[ESTAT\]\.description"):
        combine(first, second)


def test_two_names_given_in_agency_names_for_one_agency_are_refused():
    with pytest.raises(ValueError, match=r"differ at AgencyScheme\.agencies\[ESTAT\]\.name"):
        combine(_needing("X", name="Eurostat"), _needing("Y", name="ESTAT"))


def test_one_name_given_in_agency_names_by_two_sources_is_one_agency():
    together = combine(_needing("X"), _needing("Y"))
    assert _estat(together).name["en"].text == "ESTAT from agency_names"


def test_an_agency_gives_way_through_a_third_source_and_two_held_ones_still_differ():
    holder = _applied(_eurostat(), _codes("1.0.0", agency="ESTAT"))
    together = combine(_needing("Y"), _needing("Z"), holder)
    assert _estat(together) == _eurostat().agencies["ESTAT"]
    other = _applied(_eurostat(description="Another text"), _codes("1.0.0", id_="W", agency="ESTAT"))
    with pytest.raises(ValueError, match=r"sources 0 and 2 differ at AgencyScheme\.agencies\[ESTAT\]\.description"):
        combine(holder, _needing("Y"), other)
