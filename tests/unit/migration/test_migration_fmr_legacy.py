"""`fmr.legacy-reference`: FMR refuses a semantic version that references a two-part one (GH-488)."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Target, plan

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")


def _referrer(version: str, external: str = "1.0") -> tuple[sl.StructureMessage, sl.DataStructure]:
    """A DSD at *version* over a codelist held elsewhere at *external*, and the concept scheme it uses."""
    concepts = sl.ConceptScheme(
        id="CS", maintainer="AG", version="1.0.0", name={"en": "cs"}, concepts=[sl.Concept(id="D", name={"en": "d"})]
    )
    codelist = sl.Ref[sl.Codelist].unresolved(sl.Codelist.urn_for(agency="EXT", id="CL", version=external))
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version=version,
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), representation=codelist)],
    )
    return sl.StructureMessage(concept_schemes=[concepts], data_structures=[dsd]), dsd


def _asked(msg: sl.StructureMessage, external: str) -> list[str]:
    planned = plan(msg, target=_FMR, policy={"version.external": external})
    return [q.urn for q in planned.questions if q.rule == "fmr.legacy-reference"]


@pytest.mark.parametrize("version", ["1.0.0", "1.0.0-draft", "0.1.0"])
def test_a_semantic_referrer_of_a_version_left_at_two_parts_is_asked_about(version: str):
    msg, dsd = _referrer(version)
    assert _asked(msg, "leave") == [str(dsd.urn)]


@pytest.mark.parametrize("answer", ["final", "draft"])
def test_moving_the_external_reference_asks_nothing(answer: str):
    msg, _ = _referrer("1.0.0-draft")
    assert _asked(msg, answer) == []


def test_a_two_part_version_the_message_holds_asks_nothing():
    msg, dsd = _referrer("1.0.0")
    held = sl.Codelist(
        id="CL", maintainer="EXT", version="1.0", name={"en": "c"}, codes=[sl.Code(id="A", name={"en": "a"})]
    )
    with_it = sl.StructureMessage(concept_schemes=msg.concept_schemes, data_structures=[dsd], codelists=[held])
    assert [q for q in plan(with_it, target=_FMR).questions if q.rule == "fmr.legacy-reference"] == []


def test_omit_leaves_the_referrer_out_and_keep_expects_fmr_to_refuse_it():
    msg, dsd = _referrer("1.0.0-draft")
    planned = plan(msg, target=_FMR, policy={"version.external": "leave"})
    key = f"fmr.legacy-reference@{dsd.urn}"
    assert planned.apply({key: "omit"}).fates[str(dsd.urn)].kind == "omitted"
    expected = planned.apply({key: "keep"}).expected[str(dsd.urn)]
    assert (expected.verdict, expected.rule) == ("refused", "fmr.legacy-reference")


def test_apply_refuses_an_answer_that_leaves_a_reference_the_plan_did_not_ask_about():
    msg, _ = _referrer("1.0.0-draft")
    planned = plan(msg, target=_FMR, policy={"version.external": "final"})
    (external,) = [q for q in planned.questions if q.rule == "version.external"]
    with pytest.raises(ValueError, match="a semantic version that references a two-part version"):
        planned.apply({external.key: "leave"})
