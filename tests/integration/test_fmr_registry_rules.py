"""The registry rules FMR 12.5.0 enforces beyond the XSD, replayed.

`bench/fmr/registry_rules.py` recorded them against small messages of its own;
the migration's FMR target rests on these. Each assertion compares
what FMR did with what was sent, so it fails if the recording stops showing
the behaviour.
"""

# The replay is GH-407; the FMR target it supports is GH-399.

import json
from collections import Counter

import attrs
import httpx2
import pytest
from lxml import etree

from sdmxlib.api.submit import results_of
from sdmxlib.formats import parse
from sdmxlib.migration import Target, _fmr_append, plan
from sdmxlib.migration._fmr_refusals import _repeated_concepts
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.diff import diff, parse_path
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadatastructure import MetadataTarget, TargetObject
from sdmxlib.model.organisation import AgencyScheme
from sdmxlib.model.ref import Ref
from sdmxlib.model.representation import Facet
from tests.support.fmr_oracle import DEMO_AGENCIES, recordings

pytestmark = pytest.mark.integration

registry_rules = pytest.importorskip("bench.fmr.registry_rules")

_CASE = recordings("12.5.0") / "registry-rules"
_TARGET = Target.fmr("12.5.0")


def _outcome(step: str) -> dict[str, object]:
    loaded = json.loads((_CASE / "outcomes.json").read_text())
    assert isinstance(loaded, dict)
    found = loaded[step]
    assert isinstance(found, dict)
    return found


def _message(name: str) -> StructureMessage:
    msg = parse((_CASE / name).read_bytes())
    assert isinstance(msg, StructureMessage)
    return msg


def _steps() -> list[tuple[str, bytes]]:
    """The recorder's replace steps, typed here since `importorskip` gives an untyped module."""
    found: list[tuple[str, bytes]] = registry_rules.steps()
    return found


def _append_steps() -> list[tuple[str, str, bytes]]:
    """The recorder's append and agency scheme steps, each with its action."""
    found: list[tuple[str, str, bytes]] = registry_rules.append_steps()
    return found


def _resent() -> list[str]:
    """The recorder's resend probes, by name, read off its steps."""
    resends = [name for name, _, _ in _append_steps() if name.startswith("append-RESEND-") and name.endswith("-again")]
    return [name.removeprefix("append-RESEND-").removesuffix("-again") for name in resends]


def test_what_was_sent_is_what_the_recorder_builds_now():
    sent = [*_steps(), *((name, body) for name, _, body in _append_steps())]
    for name, body in sent:
        assert (_CASE / f"{name}.xml").read_bytes() == body, f"{name} changed: re-record with record-registry-rules"


def test_the_base_message_is_accepted_whole():
    outcome = _outcome("base")
    accepted = outcome["accepted"]
    assert isinstance(accepted, list)
    assert outcome["refusal"] is None
    assert len(accepted) == 5


def test_an_actual_data_constraint_is_refused():
    assert _outcome("actual")["refusal"] == (
        "urn:sdmx:org.sdmx.infomodel.registry.DataConstraint=AG:CC_ACTUAL(1.0.0): "
        "Submission of DataConstraints with Role specified as 'Actual' is not supported"
    )


def test_a_later_version_that_removes_codes_needs_the_next_major():
    assert _outcome("codelist-1.0.0")["refusal"] is None
    assert _outcome("codelist-1.1.0-removes")["refusal"] == (
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_V(1.1.0): "
        "Version is lower then the expected version of 2.0.0"
    )


def test_a_later_version_that_removes_codes_at_or_past_the_next_major_is_taken():
    """Removing codes at 2.0.0 after 1.1.0, then at 4.0.0 after 2.0.0."""
    # The behaviour is recorded in GH-434.
    assert _outcome("codelist-2.0.0-removes")["refusal"] is None
    assert _outcome("codelist-4.0.0-removes")["refusal"] is None


def test_a_later_version_that_only_adds_codes_is_a_minor():
    assert _outcome("codelist-1.1.0-adds")["refusal"] is None


def test_a_version_is_judged_against_the_final_version_numbered_before_it():
    """1.2.0 adds to 1.1.0 and is taken after 4.0.0, which it removes codes from."""
    # The behaviour is recorded in GH-468.
    sent = _message("codelist-1.2.0-adds.xml").codelists["AG:CL_V"].codes.ids()
    assert set(_message("codelist-1.1.0-adds.xml").codelists["AG:CL_V"].codes.ids()) < set(sent)
    assert set(_message("codelist-4.0.0-removes.xml").codelists["AG:CL_V"].codes.ids()) - set(sent)
    assert _outcome("codelist-1.2.0-adds")["refusal"] is None


@pytest.mark.parametrize("kind", registry_rules.SCHEMES)
def test_an_item_scheme_that_removes_items_needs_the_next_major(kind: str):
    """FMR versions a concept scheme, a category scheme and a value list as it does a codelist."""
    # The behaviour is recorded in GH-467.
    assert _outcome(f"{kind}-1.0.0")["refusal"] is None
    refusal = _outcome(f"{kind}-1.1.0-removes")["refusal"]
    assert isinstance(refusal, str)
    assert refusal.endswith("(1.1.0): Version is lower then the expected version of 2.0.0")
    assert _outcome(f"{kind}-2.0.0-removes")["refusal"] is None


@pytest.mark.parametrize(("referrer", "refused"), [("final", True), ("draft", True), ("zero", True), ("legacy", False)])
def test_a_semantic_version_cannot_reference_a_legacy_one(referrer: str, *, refused: bool):
    """A semantic referrer, stable or not, cannot reference a two-part version; a legacy one can."""
    # The behaviour is recorded in GH-466.
    refusal = _outcome(f"reference-{referrer}-to-legacy")["refusal"]
    assert (refusal is not None) == refused
    if refusal is not None:
        assert isinstance(refusal, str)
        assert "Semantically versioned structure can not reference 2 part versioned structure" in refusal


def test_related_dimensions_come_back_in_the_dsd_order():
    sent = _message("base.xml").data_structures["AG:DSD"].attributes["A1"].related_dimensions
    served = _message("back/AG-ml30.xml").data_structures["AG:DSD"].attributes["A1"].related_dimensions
    assert sent == ["D2", "D1"]
    assert served == ["D1", "D2"]


def test_a_monolingual_metadata_attribute_comes_back_with_no_text_format():
    """FMR drops a bare monolingual String; the bounds, maxOccurs written out, come back as sent."""
    # The behaviour is recorded in GH-443.
    sent = _message("base.xml").metadata_structures["AG:MSD"].attributes["MA"]
    served = _message("back/AG-ml30.xml").metadata_structures["AG:MSD"].attributes["MA"]
    assert sent.representation == Facet(type="String", is_multilingual=False)
    assert served.representation is None
    assert (sent.min_occurs, sent.max_occurs) == (0, 1)
    assert (served.min_occurs, served.max_occurs) == (0, 1)


def test_a_non_ncname_parent_is_accepted_and_served():
    assert _outcome("codelist-non-ncname-parents")["refusal"] is None
    served = _message("back/AG-ml30.xml").codelists["AG:CL_P"]
    assert {code.id: code.parent_id for code in served.codes} == {"_T": None, "1": "_T", "2": "1"}


def test_a_lower_case_id_is_upper_cased():
    """FMR accepts ``CL_low`` as ``CL_LOW``, so a reference to ``CL_low`` no longer resolves."""
    # The behaviour is recorded in GH-426.
    assert _outcome("codelist-lower-case-1.0")["accepted"] == [
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_LOW(1.0)"
    ]
    served = {codelist.id for codelist in _message("back/AG-ml30.xml").codelists}
    assert "CL_LOW" in served
    assert "CL_low" not in served


def test_a_case_clash_replaces_a_legacy_version_and_is_refused_at_a_semantic_one():
    """The second of two ids differing only by case takes the first one's URN."""
    # The behaviour is recorded in GH-426.
    served = _message("back/AG-ml30.xml").codelists
    assert _outcome("codelist-case-clash-1.0")["refusal"] is None
    assert served["AG:CL_LOW"].codes.ids() == ["X", "Y"]
    assert _outcome("codelist-case-clash-1.0.0")["refusal"] == (
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_SEM(1.0.0): "
        "Semantically versioned structure can not be modified"
    )
    assert served["AG:CL_SEM"].codes.ids() == ["A", "B"]


# The refusals are recorded in GH-474.
#: The structure probes FMR refused at 1.1.0; it took every other one there.
_STRUCTURE_REFUSED = {
    "dsd-adds-dimension",
    "dsd-removes-dimension",
    "dsd-reorders-dimensions",
    "dsd-dimension-concept",
    "dsd-dimension-codelist",
    "dsd-dimension-codelist-major",
    "dsd-adds-mandatory-attribute",
    "dsd-removes-attribute",
    "dsd-attribute-usage",
    "dsd-attribute-type",
    "dsd-attribute-attachment",
    "dsd-adds-mandatory-measure",
    "dsd-removes-measure",
    "dsd-measure-type",
    "dsd-attribute-repeatable",
    "dsd-attribute-min-occurs",
    "msd-removes-attribute",
    "msd-attribute-type",
    "msd-attribute-max-unbounded",
    "msd-attribute-max-lowered",
    "msd-attribute-max-bounded",
    "msd-attribute-presentational",
    "dataflow-structure-major",
    "metadataflow-structure-major",
    "provision-structure-major",
    "metadata-provision-structure-major",
}

_STRUCTURE_PROBES = [
    *(f"dsd-{p}" for p in registry_rules.DSD_CHANGES),
    *(f"msd-{p}" for p in registry_rules.MSD_CHANGES),
    *(f"{kind}-{p}" for kind in registry_rules.FLOW_KINDS for p in registry_rules.FLOW_CHANGES),
]


def test_every_refused_structure_probe_is_one_the_recorder_sends():
    assert set(_STRUCTURE_PROBES) > _STRUCTURE_REFUSED


@pytest.mark.parametrize("probe", _STRUCTURE_PROBES)
def test_a_structure_change_short_of_the_next_major_is_refused_or_taken_as_recorded(probe: str):
    """FMR versions a DSD and an MSD by whether a change is compatible, and a flow by its reference's major.

    FMR takes each at 2.0.0.
    """
    # The behaviour is recorded in GH-474, GH-521 and GH-532.
    assert _outcome(f"{probe}-1.0.0")["refusal"] is None
    refusal = _outcome(f"{probe}-1.1.0")["refusal"]
    if probe in _STRUCTURE_REFUSED:
        assert isinstance(refusal, str)
        assert refusal.endswith("(1.1.0): Version is lower then the expected version of 2.0.0")
    else:
        assert refusal is None
    assert _outcome(f"{probe}-2.0.0")["refusal"] is None


def test_a_legacy_and_a_semantic_version_of_one_codelist_are_two_artefacts():
    """FMR holds X.Y and X.Y.0 side by side, each with its own content, however they are sent."""
    # Whether a migration can keep X.Y beside a held X.Y.0 rests on this (GH-649).
    served = _message("back/AG-ml30.xml")
    for id_ in ("CL_PAIR", "CL_PAIR_REVERSED", "CL_PAIR_TOGETHER"):
        langs = {
            codelist.version: sorted(codelist.codes[0].name.keys())
            for codelist in served.codelists
            if codelist.id == id_
        }
        assert langs == {"1.0": ["en"], "1.0.0": ["en", "fr"]}, id_
    for step in (
        "codelist-pair-1.0",
        "codelist-pair-1.0.0",
        "codelist-pair-reversed-1.0.0",
        "codelist-pair-reversed-1.0",
        "codelist-pair-one-message",
    ):
        assert _outcome(step)["refusal"] is None, step
    references: dict[str, str] = {}
    for scheme in served.concept_schemes:
        representation = scheme.concepts[0].core_representation
        if scheme.id.startswith("CS_PAIR_") and isinstance(representation, Ref):
            references[scheme.version] = str(representation.urn)
    assert references == {
        "1.0": "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_PAIR(1.0)",
        "1.0.0": "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_PAIR(1.0.0)",
    }


# The append probes, GH-673.

_REPLACES = "Can not process submission with action APPEND as it is attempting to REPLACE the structure"


def _replaced(step: str) -> str | None:
    """The held artefact a refused append names, as `SubmissionResult.replaces` reads it; None for one FMR took."""
    refusal = _outcome(step)["refusal"]
    if refusal is None:
        return None
    assert isinstance(refusal, str)
    assert refusal.startswith(_REPLACES), refusal
    body = f"<Error><Text>{refusal}</Text></Error>".encode()
    (result,) = results_of(httpx2.Response(400, content=body), ["urn:sent"])
    return result.replaces


def _codelist_urn(id_: str, version: str) -> str:
    return f"urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_APP_{id_}({version})"


@pytest.mark.parametrize("then", ["minor-adds", "major", "draft", "major-0", "legacy"])
def test_append_refuses_every_other_version_of_an_artefact_held_at_a_stable_version(then: str):
    assert _outcome("append-STABLE-1.0.0")["refusal"] is None
    assert _replaced(f"append-STABLE-then-{then}") == _codelist_urn("STABLE", "1.0.0")


def test_append_takes_a_held_artefact_only_when_it_is_identical():
    identical = _outcome("append-STABLE-again-identical")
    assert (identical["status"], identical["accepted"], identical["refusal"]) == (200, [], None)
    assert _replaced("append-STABLE-again-changed") == _codelist_urn("STABLE", "1.0.0")
    assert _replaced("append-DRAFT-again-changed") == _codelist_urn("DRAFT", "1.0.0-draft")


@pytest.mark.parametrize(
    "steps",
    [
        ("DRAFT-1.0.0-draft", "DRAFT-then-draft", "DRAFT-then-stable"),
        ("ZERO-0.5.0", "ZERO-then-major-0", "ZERO-then-stable"),
        ("LEGACY-1.0", "LEGACY-then-legacy", "LEGACY-then-stable"),
    ],
)
def test_append_takes_a_version_beside_a_draft_a_major_0_or_a_legacy_one(steps: tuple[str, ...]):
    for step in steps:
        outcome = _outcome(f"append-{step}")
        assert outcome["refusal"] is None, step
        assert outcome["accepted"] != [], step


def test_append_names_the_highest_stable_version_held():
    assert _replaced("append-DRAFT-then-second-stable") == _codelist_urn("DRAFT", "1.2.0")
    assert _replaced("append-HIGHEST-then-between") == _codelist_urn("HIGHEST", "2.0.0")


def test_append_takes_two_stable_versions_in_one_message():
    assert _outcome("append-TOGETHER-one-message")["accepted"] == [
        _codelist_urn("TOGETHER", "1.0.0"),
        _codelist_urn("TOGETHER", "1.1.0"),
    ]


#: The resend FMR takes as unchanged and the comparison counts as other content.
_REORDERED = "append-RESEND-annotation-order-again"


def _declared(agency: str, parent: str = "SDMX") -> str:
    return f"urn:sdmx:org.sdmx.infomodel.base.Agency={parent}:AGENCIES(1.0).{agency}"


#: The image's demo agencies, which the recorded FMR declared before the recorder ran.
_DEMO = [_declared(agency) for agency in sorted(DEMO_AGENCIES)]


def test_the_append_prediction_agrees_with_fmr_at_every_recorded_step():
    """Each step judged against the artefacts FMR had accepted before it, with their content."""
    held: dict[str, MaintainableArtefact] = {}
    verdicts: Counter[str] = Counter()
    for name, action, body in _append_steps():
        if not name.startswith("append-"):
            continue
        message = parse(body)
        assert isinstance(message, StructureMessage)
        sent = {str(artefact.urn): artefact for artefact in message.all_artefacts()}
        outcome = _outcome(name)
        taken = outcome["accepted"]
        assert isinstance(taken, list)
        accepted = [str(urn) for urn in taken]
        if action == "APPEND":
            predicted = _fmr_append.expected(
                message,
                {},
                held=[_declared("AG"), *_DEMO],
                content=held,
                only=None,
                target=_TARGET,
                whole=len(sent) > 1,
            )
            refused = dict.fromkeys(sent, "refused")
            loaded = dict.fromkeys(sent, "unchanged") | dict.fromkeys(accepted, "accepted")
            recorded = refused if outcome["refusal"] is not None else loaded
            found = {urn: expected.verdict for urn, expected in predicted.items()}
            # FMR takes a resend whose annotations are only reordered; `_fmr_append` says why it is not predicted.
            assert found == (refused if name == _REORDERED else recorded), name
            verdicts.update(recorded.values())
        held |= {urn: sent[urn] for urn in accepted}
    assert verdicts == {"accepted": 22, "unchanged": 4, "refused": 20}


def test_append_counts_every_difference_but_the_order_of_annotations_as_other_content():
    for probe in _resent():
        assert _outcome(f"append-RESEND-{probe}")["refusal"] is None, probe
        again = _outcome(f"append-RESEND-{probe}-again")
        if probe == "annotation-order":
            assert (again["status"], again["accepted"], again["refusal"]) == (200, [], None)
        else:
            assert _replaced(f"append-RESEND-{probe}-again") == _codelist_urn(
                f"RESEND_{probe.upper().replace('-', '_')}", "1.0.0"
            ), probe
    assert len(_resent()) == 8


def test_append_takes_an_identical_resend_below_the_highest_stable_version_held():
    outcome = _outcome("append-HIGHEST-again-lower-identical")
    assert (outcome["status"], outcome["accepted"], outcome["refusal"]) == (200, [], None)


def test_append_refuses_a_whole_message_for_one_artefact_it_would_replace():
    assert _outcome("append-TOGETHER-new-and-identical")["accepted"] == [_codelist_urn("NEW_1", "1.0.0")]
    assert _replaced("append-TOGETHER-new-and-changed") == _codelist_urn("STABLE", "1.0.0")
    # The codelist sent beside the changed one was not taken: alone, it is new.
    assert _outcome("append-TOGETHER-new-alone")["accepted"] == [_codelist_urn("NEW_2", "1.0.0")]


def test_a_reference_to_an_artefact_neither_sent_nor_held_is_refused():
    assert _outcome("append-REFERENCE-unresolved")["refusal"] == (
        "Could not resolve reference from structure Concept 'AG:CS_APP_REFERENCE(1.0.0).C' to structure Codelist "
        "'urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_APP_NOWHERE(1.0.0)'"
    )


def test_a_sub_agency_scheme_whose_maintainer_no_scheme_declares_is_refused():
    assert _outcome("append-AGENCY-scheme-undeclared")["refusal"] == (
        "Could not resolve reference from structure Agency Scheme 'AG.SX:AGENCIES(1.0)' to structure Agency "
        f"'{_declared('SX', 'AG')}'"
    )


@pytest.mark.parametrize(
    ("probe", "refused"),
    [("top-level", True), ("two-schemes", True), ("nested", False), ("parent-and-child", False)],
)
def test_two_top_level_metadata_attributes_with_one_concept_id_are_refused(probe: str, *, refused: bool):
    """The plan's ``fmr.repeated-concept`` question is asked of the structures FMR refused, and of no other."""
    assert _outcome("msd-concept-items")["refusal"] is None
    refusal = _outcome(f"msd-concept-{probe}")["refusal"]
    (structure,) = _message(f"msd-concept-{probe}.xml").metadata_structures
    assert bool(_repeated_concepts(structure)) == refused
    if refused:
        assert isinstance(refusal, str)
        assert refusal.endswith(
            "Multiple references to the same concept id : "
            f"urn:sdmx:org.sdmx.infomodel.metadatastructure.MetadataAttribute={structure.agency_id}:"
            f"{structure.id}(1.0.0).PX"
        )
    else:
        assert refusal is None


def test_the_root_agency_scheme_reads_back_as_the_append_prediction_covers():
    """FMR's ``SDMX:AGENCIES`` differs from a scheme sent only where the prediction says it keeps its own."""
    (served,) = _message("back/SDMX-AGENCIES-ml30.xml").agency_schemes
    (sent,) = _message("agencies-root-append.xml").agency_schemes
    predicted = _fmr_append.expected(
        StructureMessage(agency_schemes=[sent]),
        {},
        held=[_declared("AG"), _declared("AG_MD"), *_DEMO],
        content={},
        only=None,
        target=_TARGET,
    )[str(sent.urn)]
    differences = diff(sent, served, ids=True)
    uncovered = [path for path in differences if not predicted.covers(path)]
    # The registry declares AG and the oracle's AG_MD beside its own. The agency it lacked is the
    # one difference a held scheme does not explain: the recorder sent the scheme under APPEND,
    # which FMR refused, so it was never added.
    assert uncovered == ["AgencyScheme.agencies[AG_UNDECLARED] (only left)"]
    assert len(differences) > len(uncovered)
    assert {change.rule for change in predicted.read_back} == {"fmr.append-agencies-kept"}


def test_the_root_agency_scheme_reads_back_as_the_replace_prediction_covers():
    """FMR's ``SDMX:AGENCIES`` differs from the scheme the setup sent only by the agencies it kept."""
    (served,) = _message("back/SDMX-AGENCIES-ml30.xml").agency_schemes
    setup = etree.fromstring((_CASE / "setup.xml").read_bytes())
    ids = [str(agency.get("id")) for agency in setup.iter("{*}Agency")]
    sent = attrs.evolve(served, agencies=[served.agencies[id_] for id_ in ids])
    applied = plan(StructureMessage(agency_schemes=[sent]), target=_TARGET, held=_DEMO).apply()
    written = applied.written(sent.urn)
    assert isinstance(written, AgencyScheme)
    differences = diff(written, served, ids=True)
    demo = applied.expected[str(sent.urn)]
    # FMR held the oracle's AG_MD before the setup, beside the demo agencies the plan was given.
    assert [path for path in differences if not demo.covers(path)] == ["AgencyScheme.agencies[AG_MD] (only right)"]
    # A plan given nothing held expects SDMX alone, which the setup sent, so it covers no agency kept.
    bare = plan(StructureMessage(agency_schemes=[sent]), target=_TARGET).apply().expected[str(sent.urn)]
    assert len([path for path in differences if not bare.covers(path)]) == 19
    held = applied.expected_for(action="replace", held=[served])[str(sent.urn)]
    assert [path for path in differences if not held.covers(path)] == []
    assert len(differences) == 19


# The agency scheme probes, GH-674.

_SUB_SCHEME = "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=AG:AGENCIES(1.0)"


def test_append_refuses_an_agency_scheme_the_registry_holds():
    assert _replaced("agencies-root-append") == "urn:sdmx:org.sdmx.infomodel.base.AgencyScheme=SDMX:AGENCIES(1.0)"
    assert _outcome("agencies-sub-append-new")["accepted"] == [_SUB_SCHEME]
    assert _replaced("agencies-sub-append-held") == _SUB_SCHEME


def test_replace_adds_the_agencies_sent_to_the_root_scheme_and_keeps_its_own():
    # The recorder's setup states a version on the scheme, which `parse` refuses, so its ids are read as XML.
    setup = etree.fromstring((_CASE / "setup.xml").read_bytes())
    sent = {agency.get("id") for agency in setup.iter("{*}Agency")}
    root = _message("back/SDMX-AGENCIES-ml30.xml").agency_schemes
    served = {agency.id for scheme in root for agency in scheme.agencies}
    assert sent == {"AG", "SDMX"}
    assert served >= sent | DEMO_AGENCIES
    assert len(DEMO_AGENCIES - sent) == 18


def test_replace_of_a_sub_agency_scheme_drops_the_agencies_not_sent():
    assert _outcome("agencies-sub-replace-drops")["accepted"] == [_SUB_SCHEME]
    assert _outcome("agencies-sub-dropped-codelist")["refusal"] == (
        "Could not resolve reference from structure Codelist 'AG.S1:CL_MAINTAINED(1.0.0)' to structure Agency "
        "'urn:sdmx:org.sdmx.infomodel.base.Agency=AG:AGENCIES(1.0).S1'"
    )
    assert _outcome("agencies-sub-replace-both")["accepted"] == [_SUB_SCHEME]
    assert _outcome("agencies-sub-declared-codelist")["refusal"] is None


def test_replace_cannot_drop_an_agency_that_maintains_an_artefact():
    refusal = _outcome("agencies-sub-replace-drops-maintainer")["refusal"]
    assert isinstance(refusal, str)
    assert "the update removes a structure urn:sdmx:org.sdmx.infomodel.base.Agency=AG:AGENCIES(1.0).S1" in refusal


def test_an_artefact_of_an_agency_the_registry_does_not_declare_is_refused():
    assert _outcome("agencies-undeclared-codelist")["refusal"] == (
        "Could not resolve reference from structure Codelist 'AG_UNDECLARED:CL_MAINTAINED(1.0.0)' to structure "
        "Agency 'urn:sdmx:org.sdmx.infomodel.base.Agency=SDMX:AGENCIES(1.0).AG_UNDECLARED'"
    )


_NESTED = "urn:sdmx:org.sdmx.infomodel.metadatastructure.MetadataStructure=AG:MSD_NEST(1.0.0)"
_NESTED_CONCEPTS = "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS_NEST(1.0.0)"


def test_a_nested_metadata_attribute_is_served_changed_where_the_plan_says_by_its_path():
    """Each difference between the nested structure sent and served is a read-back change, at `sl.diff`'s path."""
    sent = _message("read-back-nested.xml")
    served = _message("back/AG-ml30.xml").metadata_structures["AG:MSD_NEST"]
    differences = diff(sent.metadata_structures["AG:MSD_NEST"], served, ids=True)
    changes = [c for c in plan(sent, target=_TARGET).changes if c.urn == _NESTED and c.rule.startswith("fmr.")]
    assert {parse_path(path)[1] for path in differences} == {change.path for change in changes}
    assert Counter(change.rule for change in changes) == {
        "fmr.monolingual": 4,
        "fmr.bare-text-format": 4,
        "fmr.min-occurs": 4,
    }
    # A parent and its child are served alike: each kind of change is half on a child.
    assert Counter(".children[" in change.path for change in changes) == {True: 6, False: 6}
    assert "attributes[PB0_U].children[CB0_U].min_occurs" in {change.path for change in changes}


def test_append_takes_a_held_metadata_structure_sent_with_what_the_format_leaves_out():
    """A metadata structure FMR holds is unchanged when it differs only by its 2.1 targets and the read-back."""
    assert _outcome("nested-resend") == {"status": 200, "accepted": [], "refusal": None}
    source = _message("read-back-nested.xml")
    target = MetadataTarget(
        id="T", target_objects=[TargetObject(id="F", kind="IdentifiableObjectTarget", object_type="Dataflow")]
    )
    msd = attrs.evolve(source.metadata_structures["AG:MSD_NEST"], targets=(target,))
    served = _message("back/AG-ml30.xml")
    held = [served.concept_schemes["AG:CS_NEST"], served.metadata_structures["AG:MSD_NEST"]]
    applied = plan(StructureMessage.containing(*source.concept_schemes, msd), target=_TARGET).apply()
    found = applied.expected_for(action="append", held=[*held, _declared("AG")])
    assert {urn: expected.verdict for urn, expected in found.items()} == {
        _NESTED_CONCEPTS: "unchanged",
        _NESTED: "unchanged",
    }
    assert len(found[_NESTED].read_back) == 12
    # The message's own artefact carries the targets, and the one written does not.
    in_message = applied.message.metadata_structures["AG:MSD_NEST"]
    written = applied.written(_NESTED)
    assert isinstance(written, type(in_message))
    assert (len(in_message.targets), len(written.targets)) == (1, 0)
    assert "MetadataStructure.targets (length)" in diff(in_message, held[1], ids=True)
