"""The registry rules FMR 12.5.0 enforces beyond the XSD, replayed.

`bench/fmr/registry_rules.py` recorded them against small messages of its own;
the migration's FMR target rests on these. Each assertion compares
what FMR did with what was sent, so it fails if the recording stops showing
the behaviour.
"""

# The replay is GH-407; the FMR target it supports is GH-399.

import json

import pytest

from sdmxlib.formats import parse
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


def test_what_was_sent_is_what_the_recorder_builds_now():
    for name, body in registry_rules.steps():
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
