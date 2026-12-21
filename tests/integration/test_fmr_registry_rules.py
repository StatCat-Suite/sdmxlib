"""The registry rules FMR 12.5.0 enforces beyond the XSD, replayed.

`bench/fmr/registry_rules.py` recorded them against small messages of its own;
the migration's FMR target rests on these. Each assertion compares
what FMR did with what was sent, so it fails if the recording stops showing
the behaviour.
"""

# The replay is GH-407; the FMR target it supports is GH-399.

import json

import httpx2
import pytest
from lxml import etree

from sdmxlib.api.submit import results_of
from sdmxlib.formats import parse
from sdmxlib.migration import _fmr_append
from sdmxlib.migration._agencies import FMR_ROOT_AGENCIES
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import Ref
from sdmxlib.model.representation import Facet
from tests.support.fmr_oracle import recordings

pytestmark = pytest.mark.integration

registry_rules = pytest.importorskip("bench.fmr.registry_rules")

_CASE = recordings("12.5.0") / "registry-rules"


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
    "msd-removes-attribute",
    "msd-attribute-type",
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


def test_the_append_prediction_agrees_with_fmr_at_every_recorded_step():
    """Each step judged alone against what FMR had accepted before it, as a load one artefact at a time meets it."""
    held: set[str] = set()
    compared = 0
    refusals = 0
    for name, action, body in _append_steps():
        if not name.startswith("append-") or name.endswith(("again-identical", "one-message")):
            continue
        message = parse(body)
        assert isinstance(message, StructureMessage)
        (urn,) = (str(artefact.urn) for artefact in message.all_artefacts())
        outcome = _outcome(name)
        if action == "APPEND":
            predicted = _fmr_append.expected(message, {}, held=held, only=None, registry="fmr-12.5.0")[urn]
            assert (predicted.verdict == "refused") == (outcome["refusal"] is not None), name
            compared += 1
            refusals += predicted.verdict == "refused"
        if outcome["refusal"] is None:
            held.add(urn)
    # Every single-artefact append step but the identical resend, which a caller does not send.
    assert (compared, refusals) == (19, 9)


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
    assert served >= sent | FMR_ROOT_AGENCIES["fmr-12.5.0"]
    assert len(FMR_ROOT_AGENCIES["fmr-12.5.0"] - sent) == 18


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
