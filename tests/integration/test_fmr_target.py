"""`Target.fmr`: the plan predicts what FMR 12.5.0 does, checked against what it did.

The registry-rules recording (`bench/fmr/registry_rules.py`) sent FMR small
messages and kept its answers. Here the same messages are planned against
`Target.fmr("12.5.0")`, and each prediction is held against the recording:
a refusal the plan foresees is one FMR made, with the version FMR named, and
a change the plan reports is what FMR served.
"""

import json
import re
from collections import Counter

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Target, _fmr
from sdmxlib.migration._plan import QUESTIONS
from sdmxlib.model.diff import parse_path
from tests.support.fmr_oracle import recordings
from tests.support.narrow import present

registry_rules = pytest.importorskip("bench.fmr.registry_rules")

pytestmark = pytest.mark.integration

_CASE = recordings("12.5.0") / "registry-rules"
_TARGET = Target.fmr("12.5.0")


def _read(name: str) -> sl.StructureMessage:
    msg = sl.parse((_CASE / name).read_bytes())
    assert isinstance(msg, sl.StructureMessage)
    return msg


def _refusal(step: str) -> str | None:
    outcomes = json.loads((_CASE / "outcomes.json").read_text())
    refusal = outcomes[step]["refusal"]
    assert refusal is None or isinstance(refusal, str)
    return refusal


def _outcome(step: str) -> dict[str, object]:
    outcomes = json.loads((_CASE / "outcomes.json").read_text())
    found = outcomes[step]
    assert isinstance(found, dict)
    return found


def _merged(*names: str) -> sl.StructureMessage:
    """The recorded documents as one message, as a migration would hold them."""
    msgs = [_read(name) for name in names]
    merged = sl.StructureMessage(
        concept_schemes=[a for m in msgs for a in m.concept_schemes],
        category_schemes=[a for m in msgs for a in m.category_schemes],
        value_lists=[a for m in msgs for a in m.value_lists],
        codelists=[a for m in msgs for a in m.codelists],
        data_structures=[a for m in msgs for a in m.data_structures],
        dataflows=[a for m in msgs for a in m.dataflows],
        metadata_structures=[a for m in msgs for a in m.metadata_structures],
        metadataflows=[a for m in msgs for a in m.metadataflows],
        data_provider_schemes=[a for m in msgs for a in m.data_provider_schemes],
        provision_agreements=[a for m in msgs for a in m.provision_agreements],
        metadata_provider_schemes=[a for m in msgs for a in m.metadata_provider_schemes],
        metadata_provision_agreements=[a for m in msgs for a in m.metadata_provision_agreements],
        constraints=[a for m in msgs for a in m.constraints],
    )
    # The thirteen kinds the recordings hold; anything else would be lost here.
    assert len(merged.all_artefacts()) == sum(len(m.all_artefacts()) for m in msgs)
    return merged


def _plan(*names: str) -> Plan:
    return sl.migration.plan(_merged(*names), target=_TARGET)


def test_the_fmr_target_is_3_0_with_the_parent_deviation():
    assert (_TARGET.version, _TARGET.allow, _TARGET.registry) == ("3.0", frozenset({"non-ncname-parent"}), "fmr-12.5.0")


def test_an_unrecorded_release_is_refused():
    with pytest.raises(ValueError, match=r"no recorded FMR rules for '12.4.2'; the releases recorded are \['12.5.0'\]"):
        Target.fmr("12.4.2")


def test_the_plan_asks_about_the_actual_constraint_fmr_refused():
    plan = _plan("base.xml", "actual.xml")
    (question,) = [q for q in plan.questions if q.rule == "fmr.actual-constraint"]
    assert question.urn in str(_refusal("actual"))
    assert question.recommended == "omit"


def test_the_plan_foresees_the_major_fmr_expected():
    plan = _plan("codelist-1.0.0.xml", "codelist-1.1.0-removes.xml")
    (question,) = [q for q in plan.questions if q.rule == "fmr.version-increment"]
    assert question.urn in str(_refusal("codelist-1.1.0-removes"))
    (move,) = question.option("renumber").edits
    assert isinstance(move, sl.migration.Move)
    assert str(_refusal("codelist-1.1.0-removes")).endswith(f"expected version of {move.new.version}")


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("codelist-1.1.0-adds.xml", "codelist-2.0.0-removes.xml"),
        ("codelist-2.0.0-removes.xml", "codelist-4.0.0-removes.xml"),
    ],
)
def test_a_version_at_or_past_the_next_major_asks_nothing_and_fmr_took_it(before: str, after: str):
    """The removal is at the major FMR expects, or past it."""
    # The FMR finding is in GH-434.
    plan = _plan(before, after)
    first, later = _merged(before, after).codelists
    assert set(first.codes.ids()) - set(later.codes.ids())
    assert [q for q in plan.questions if q.rule == "fmr.version-increment"] == []
    assert [b for b in plan.blocked if b.rule == "fmr.version-increment"] == []
    assert _refusal(after.removesuffix(".xml")) is None


def test_a_version_short_of_the_next_major_is_still_asked_when_the_major_is_past_it():
    """Discrimination: 1.1.0 removing codes asks, though 2.0.0 and 4.0.0 are in the message too."""
    plan = _plan("codelist-1.0.0.xml", "codelist-1.1.0-removes.xml", "codelist-4.0.0-removes.xml")
    assert [q.urn for q in plan.questions if q.rule == "fmr.version-increment"] == [
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_V(1.1.0)"
    ]


@pytest.mark.parametrize("kind", ["codelist", "conceptscheme", "categoryscheme", "valuelist"])
def test_the_plan_foresees_each_item_scheme_fmr_refused(kind: str):
    """A question for the removal FMR refused short of 2.0.0, none for the one it took at 2.0.0."""
    # The FMR finding is in GH-467.
    refused = _plan(f"{kind}-1.0.0.xml", f"{kind}-1.1.0-removes.xml")
    question = _increment(refused)
    assert str(_refusal(f"{kind}-1.1.0-removes")).startswith(f"{question.urn}: ")
    (move,) = question.option("renumber").edits
    assert isinstance(move, sl.migration.Move)
    assert str(_refusal(f"{kind}-1.1.0-removes")).endswith(f"expected version of {move.new.version}")
    taken = _plan(f"{kind}-1.0.0.xml", f"{kind}-2.0.0-removes.xml")
    assert [f for f in (*taken.questions, *taken.blocked) if f.rule == "fmr.version-increment"] == []
    assert _refusal(f"{kind}-2.0.0-removes") is None


def test_the_planned_item_schemes_are_the_recorded_ones():
    """`fmr.version-increment` judges exactly the classes the recording shows FMR versioning by their items."""
    recorded = _merged(*(f"{kind}-1.0.0.xml" for kind in ("codelist", *registry_rules.SCHEMES)))
    planned = {
        artefact.sdmx_class for artefact, _ in [*_fmr._item_shaped(recorded), *_fmr._concept_shaped(recorded, {}, ())]
    }
    assert planned == {"Codelist", "ConceptScheme", "CategoryScheme", "ValueList"}
    assert len(recorded.all_artefacts()) == len(planned)


#: Each structure probe, and the step holding what it references.
_PROBES = {
    **{f"dsd-{p}": "probe-items" for p in registry_rules.DSD_CHANGES},
    **{f"msd-{p}": "probe-items" for p in registry_rules.MSD_CHANGES},
    **{f"{kind}-{p}": "flow-items" for kind in registry_rules.FLOW_KINDS for p in registry_rules.FLOW_CHANGES},
}


@pytest.mark.parametrize("probe", sorted(_PROBES))
def test_the_plan_foresees_each_structure_change_fmr_refused(probe: str):
    """A question exactly when FMR refused the change at 1.1.0, moving it to the version FMR named."""
    # The FMR findings are in GH-474, GH-521 and GH-532.
    items = f"{_PROBES[probe]}.xml"
    plan = _plan(items, f"{probe}-1.0.0.xml", f"{probe}-1.1.0.xml")
    asked = [q for q in plan.questions if q.rule == "fmr.version-increment"]
    refusal = _refusal(f"{probe}-1.1.0")
    assert bool(asked) == (refusal is not None)
    if asked:
        (question,) = asked
        assert str(refusal).startswith(f"{question.urn}: ")
        (move,) = question.option("renumber").edits
        assert isinstance(move, sl.migration.Move)
        assert str(refusal).endswith(f"expected version of {move.new.version}")
    taken = _plan(items, f"{probe}-1.0.0.xml", f"{probe}-2.0.0.xml")
    assert [f for f in (*taken.questions, *taken.blocked) if f.rule == "fmr.version-increment"] == []
    assert _refusal(f"{probe}-2.0.0") is None


@pytest.mark.parametrize("probe", sorted(_PROBES))
def test_the_plan_foresees_each_change_fmr_refused_at_a_patch_version(probe: str):
    """A question exactly when FMR refused the change at 1.0.1, moving it to the minor or major FMR named."""
    plan = _plan(f"{_PROBES[probe]}.xml", f"{probe}-patch-1.0.0.xml", f"{probe}-patch-1.0.1.xml")
    asked = [q for q in plan.questions if q.rule == "fmr.version-increment"]
    refusal = _refusal(f"{probe}-patch-1.0.1")
    assert bool(asked) == (refusal is not None)
    if asked:
        (question,) = asked
        assert str(refusal).startswith(f"{question.urn}: ")
        (move,) = question.option("renumber").edits
        assert isinstance(move, sl.migration.Move)
        assert str(refusal).endswith(f"expected version of {move.new.version}")


def test_the_patch_probes_need_each_step():
    """Discrimination: at 1.0.1 FMR took some probes, and named a minor for some and a major for others."""
    expected = Counter(str(_refusal(f"{probe}-patch-1.0.1")).rsplit(" ", 1)[-1] for probe in _PROBES)
    assert expected == {"None": 15, "1.1.0": 10, "2.0.0": 26}


@pytest.mark.parametrize("kind", ["codelist", "conceptscheme", "categoryscheme", "valuelist"])
def test_the_plan_moves_an_item_added_at_a_patch_to_the_minor_fmr_expected(kind: str):
    """1.0.3 adds an item to 1.0.0: FMR refused it for 1.1.0, where the plan moves it, and took it sent at 1.1.0."""
    refused = _plan(f"{kind}-patch-1.0.0.xml", f"{kind}-patch-1.0.3-adds.xml")
    question = _increment(refused)
    assert "adds C to the final 1.0.0 before it" in question.question
    assert "short of the next minor" in question.question
    (move,) = question.option("renumber").edits
    assert isinstance(move, sl.migration.Move)
    assert (move.old.version, move.new.version) == ("1.0.3", "1.1.0")
    assert str(_refusal(f"{kind}-patch-1.0.3-adds")).endswith("expected version of 1.1.0")
    taken = _plan(f"{kind}-patch-1.0.0.xml", f"{kind}-patch-1.1.0-adds.xml")
    assert [f for f in (*taken.questions, *taken.blocked) if f.rule == "fmr.version-increment"] == []
    assert _refusal(f"{kind}-patch-1.1.0-adds") is None


def _concept_probes() -> list[str]:
    """Each concept change the recorder sent, read off the step that holds its first version."""
    outcomes: dict[str, object] = json.loads((_CASE / "outcomes.json").read_text())
    found = [re.fullmatch(r"concept-(.+)-1\.0\.0", step) for step in outcomes]
    return sorted(match[1] for match in found if match is not None)


_CONCEPT_PROBES = _concept_probes()


def test_the_concept_probes_are_the_fourteen_recorded():
    assert len(_CONCEPT_PROBES) == 14
    assert {"string", "codelist-minor", "parent", "name"} <= set(_CONCEPT_PROBES)


@pytest.mark.parametrize("version", ["1.0.1", "1.1.0"])
@pytest.mark.parametrize("probe", _CONCEPT_PROBES)
def test_the_plan_foresees_each_concept_change_fmr_refused(probe: str, version: str):
    """A question exactly when FMR refused the changed concept at *version*, moving it to the version FMR named."""
    plan = _plan("probe-items.xml", f"concept-{probe}-1.0.0.xml", f"concept-{probe}-{version}.xml")
    asked = [q for q in plan.questions if q.rule == "fmr.version-increment"]
    refusal = _refusal(f"concept-{probe}-{version}")
    assert bool(asked) == (refusal is not None)
    if asked:
        (question,) = asked
        assert str(refusal).startswith(f"{question.urn}: ")
        (move,) = question.option("renumber").edits
        assert isinstance(move, sl.migration.Move)
        assert str(refusal).endswith(f"expected version of {move.new.version}")


def test_the_concept_probes_need_each_step():
    """Discrimination: FMR took some concept changes, and named a minor for one and a major for others."""
    expected = Counter(
        str(_refusal(f"concept-{probe}-{version}")).rsplit(" ", 1)[-1]
        for probe in _CONCEPT_PROBES
        for version in ("1.0.1", "1.1.0")
    )
    assert expected == {"None": 11, "1.1.0": 1, "2.0.0": 16}


def test_the_structure_probes_discriminate():
    """Discrimination: FMR refused some probes at 1.1.0 and took others, so the test above can fail either way."""
    refused = {probe for probe in _PROBES if _refusal(f"{probe}-1.1.0") is not None}
    assert refused
    assert set(_PROBES) - refused


def test_keep_names_the_version_fmr_refused():
    """FMR refused 1.1.0 and took 2.0.0, which removes from 1.0.0 at the next major."""
    # The FMR finding is in GH-468.
    plan = _plan("codelist-1.0.0.xml", "codelist-1.1.0-removes.xml", "codelist-2.0.0-removes.xml")
    assert _increment(plan).option("keep").consequence == "sent as they are, and FMR refuses 1.1.0"
    assert _refusal("codelist-1.1.0-removes") is not None
    assert _refusal("codelist-2.0.0-removes") is None


def test_a_version_that_only_adds_codes_asks_nothing_and_fmr_took_it():
    plan = _plan("codelist-1.0.0.xml", "codelist-1.1.0-adds.xml")
    assert [q for q in plan.questions if q.rule == "fmr.version-increment"] == []
    assert _refusal("codelist-1.1.0-adds") is None


def test_the_major_answer_overrides_the_version_rule_move():
    """1.1 is final in 2.1, so the version rule moves it to 1.1.0; FMR wants 2.0.0, and the answer wins."""
    first = sl.Codelist(
        id="CL",
        maintainer="AG",
        name={"en": "c"},
        version="1.0",
        legacy_is_final=True,
        codes=[sl.Code(id=c, name={"en": c}) for c in "AB"],
    )
    later = attrs.evolve(first, version="1.1", codes=[sl.Code(id="A", name={"en": "A"})])
    plan = sl.migration.plan(sl.StructureMessage(codelists=[first, later]), target=_TARGET)
    assert [c.after for c in plan.changes if c.rule == "version.semantic"] == ["1.0.0", "1.1.0"]
    migrated = plan.apply({q.key: "renumber" for q in plan.questions}).message
    assert sorted(c.version for c in migrated.codelists) == ["1.0.0", "2.0.0"]


def _legacy(version: str, codes: str) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        name={"en": "c"},
        version=version,
        legacy_is_final=True,
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def test_a_legacy_major_that_removes_codes_asks_nothing():
    """.Stat's CL_OBS_STATUS: 1.0 and 2.0, which removes codes, become 1.0.0 and 2.0.0."""
    # The case is in GH-434.
    plan = sl.migration.plan(sl.StructureMessage(codelists=[_legacy("1.0", "AB"), _legacy("2.0", "A")]), target=_TARGET)
    assert [f for f in (*plan.questions, *plan.blocked) if f.rule == "fmr.version-increment"] == []


def _increment(plan: Plan) -> sl.migration.Question:
    (question,) = [q for q in plan.questions if q.rule == "fmr.version-increment"]
    return question


def _versions(msg: sl.StructureMessage) -> list[str]:
    return sorted((c.version for c in msg.codelists), key=sl.version_key)


def test_a_major_already_held_moves_up_with_the_run():
    """1.1 removes codes and 2.0 is held: the run becomes 1.0.0, 2.0.0, 3.0.0."""
    # The case is in GH-468.
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[_legacy("1.0", "AB"), _legacy("1.1", "A"), _legacy("2.0", "A")]),
        target=_TARGET,
    )
    assert [b for b in plan.blocked if b.rule == "fmr.version-increment"] == []
    assert _increment(plan).urn.endswith("Codelist=AG:CL(1.1)")
    assert _versions(plan.apply({q.key: "renumber" for q in plan.questions}).message) == ["1.0.0", "2.0.0", "3.0.0"]


def test_the_versions_after_a_moved_one_keep_their_steps():
    """CL_AREA: 1.6 removes a code from 1.5 and 1.7 adds to 1.6, so 1.6 → 2.0.0 and 1.7 → 2.1.0."""
    # CL_AREA is the example recorded in GH-468.
    run = [_legacy("1.5", "ABC"), _legacy("1.6", "AB"), _legacy("1.7", "ABDE")]
    concepts = sl.ConceptScheme(
        id="CS",
        maintainer="AG",
        version="1.0",
        legacy_is_final=True,
        name={"en": "c"},
        concepts=[sl.Concept(id="D", name={"en": "D"})],
    )
    dsd = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0",
        legacy_is_final=True,
        name={"en": "d"},
        dimensions=[sl.Dimension(id="D", concept=concepts.ref_to("D"), local_representation=sl.Ref.to(run[2]))],
    )
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=run, concept_schemes=[concepts], data_structures=[dsd]), target=_TARGET
    )
    question = _increment(plan)
    assert [
        (str(m.old), m.new.version) for m in question.option("renumber").edits if isinstance(m, sl.migration.Move)
    ] == [
        ("urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL(1.6)", "2.0.0"),
        ("urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL(1.7)", "2.1.0"),
    ]
    migrated = plan.apply({q.key: "renumber" for q in plan.questions}).message
    assert _versions(migrated) == ["1.5.0", "2.0.0", "2.1.0"]
    reference = migrated.data_structures["AG:DSD"].dimensions["D"].representation
    assert isinstance(reference, sl.Ref)
    assert reference.urn.version == "2.1.0"


def test_a_run_with_two_removals_asks_once():
    """1.1 and 1.3 each remove codes: one question, keyed on 1.1."""
    # The case is in GH-468.
    run = [_legacy("1.0", "ABC"), _legacy("1.1", "AB"), _legacy("1.2", "ABD"), _legacy("1.3", "AD")]
    plan = sl.migration.plan(sl.StructureMessage(codelists=run), target=_TARGET)
    question = _increment(plan)
    assert question.urn.endswith("Codelist=AG:CL(1.1)")
    assert "and 1 later version does too" in question.question
    assert _versions(plan.apply({question.key: "renumber"}).message) == ["1.0.0", "2.0.0", "2.1.0", "3.0.0"]
    assert _versions(plan.apply({question.key: "omit-earlier"}).message) == ["1.3.0"]
    # FMR judges each against the accepted version before it, here 1.0, and
    # each removes a code of 1.0's.
    assert question.option("keep").consequence == "sent as they are, and FMR refuses 1.1, 1.2, 1.3"


def test_keep_names_only_the_versions_fmr_refuses():
    """Discrimination: 1.2 restores 1.1's removal, so FMR takes it against 1.0 once 1.1 is refused."""
    run = [_legacy("1.0", "AB"), _legacy("1.1", "A"), _legacy("1.2", "ABC")]
    plan = sl.migration.plan(sl.StructureMessage(codelists=run), target=_TARGET)
    assert _increment(plan).option("keep").consequence == "sent as they are, and FMR refuses 1.1"


def test_a_patch_after_a_moved_version_stays_a_patch():
    run = [
        _legacy("1.0", "AB"),
        attrs.evolve(_legacy("1.1", "A"), version="1.1.0"),
        attrs.evolve(_legacy("1.1", "A"), version="1.1.1"),
    ]
    plan = sl.migration.plan(sl.StructureMessage(codelists=run), target=_TARGET)
    assert _versions(plan.apply({q.key: "renumber" for q in plan.questions}).message) == ["1.0.0", "2.0.0", "2.0.1"]


def test_a_concept_scheme_that_removes_concepts_is_asked():
    """FMR applies the rule to a concept scheme too."""
    # The FMR finding is in GH-467.

    def scheme(version: str, concepts: str) -> sl.ConceptScheme:
        return sl.ConceptScheme(
            id="CS",
            maintainer="AG",
            name={"en": "c"},
            version=version,
            legacy_is_final=True,
            concepts=[sl.Concept(id=c, name={"en": c}) for c in concepts],
        )

    plan = sl.migration.plan(
        sl.StructureMessage(concept_schemes=[scheme("1.1", "AB"), scheme("1.2", "A")]), target=_TARGET
    )
    assert _increment(plan).urn == "urn:sdmx:org.sdmx.infomodel.conceptscheme.ConceptScheme=AG:CS(1.2)"
    migrated = plan.apply({q.key: "renumber" for q in plan.questions}).message
    assert sorted(s.version for s in migrated.concept_schemes) == ["1.1.0", "2.0.0"]


def test_a_renumbered_version_held_as_non_final_is_blocked():
    non_final = attrs.evolve(_legacy("1.0", "A"), version="2.0.0", legacy_is_final=False)
    plan = sl.migration.plan(
        sl.StructureMessage(codelists=[_legacy("1.0", "AB"), _legacy("1.1", "A"), non_final]), target=_TARGET
    )
    (blocked,) = [b for b in plan.blocked if b.rule == "fmr.version-increment"]
    assert blocked.urn.endswith("Codelist=AG:CL(1.1)")
    assert "makes 2.0.0, which the message holds as a non-final version" in blocked.reason


def test_the_reported_related_dimension_order_is_what_fmr_served():
    plan = _plan("base.xml")
    (change,) = [c for c in plan.changes if c.rule == "fmr.related-dimensions"]
    served = _read("back/AG-ml30.xml").data_structures["AG:DSD"].attributes["A1"].related_dimensions
    assert change.after == ", ".join(served or [])
    assert change.before != change.after


def _predicted(plan: Plan, artefact: sl.MaintainableArtefact) -> set[str]:
    """The `sl.diff` paths the plan's read-back changes on *artefact* name, and its ``keep`` answers'."""
    urn = str(sl.artefact_urn(artefact))
    changed = {
        f"{type(artefact).__name__}.{re.sub(r'\[[^]]*\]', '[]', change.path)}"
        for change in plan.changes
        # sl.diff compares related dimensions as a set, so FMR's reordering is no difference to it.
        if change.urn == urn
        and change.rule.startswith("fmr.")
        and not change.edits
        and change.rule != "fmr.related-dimensions"
    }
    if any(q.urn == urn and q.rule == "fmr.end-time" for q in plan.questions):
        changed |= _period_ends(artefact)
    if isinstance(artefact, sl.DataConstraint) and any(
        q.urn == urn and q.rule == "fmr.constraint-content" for q in plan.questions
    ):
        changed |= _content_paths(artefact)
    return changed


def _period_ends(artefact: sl.MaintainableArtefact) -> set[str]:
    """The end times `fmr.end-time`'s ``keep`` leaves for FMR to shorten: each that is no date-time."""
    if not isinstance(artefact, sl.DataStructure):
        return set()
    # Each component's written representation, by its path: a time
    # dimension's field, an attribute's own.
    written: list[tuple[str, object]] = [
        *(
            [("time_dimension.representation", artefact.time_dimension.representation)]
            if artefact.time_dimension is not None
            else []
        ),
        *(("attributes[].local_representation", a.local_representation) for a in artefact.attributes),
    ]
    return {
        f"DataStructure.{path}.end_time"
        for path, representation in written
        if isinstance(representation, sl.Facet)
        and representation.end_time is not None
        and "T" not in representation.end_time
    }


def _content_paths(constraint: sl.DataConstraint) -> set[str]:
    """What `fmr.constraint-content`'s ``keep`` leaves FMR to change: an exclusion's include, a key set value set."""
    regions = constraint.regions
    components = [c for key_set in constraint.data_key_sets for key in key_set.keys for c in key.components]
    flat = sl.CascadeSelection.SELF_ONLY
    found = {
        "DataConstraint.regions[].keys[].include": any(not k.include and k.values for r in regions for k in r.keys),
        "DataConstraint.regions[].components[].include": any(
            not c.include and c.values for r in regions for c in r.components
        ),
        "DataConstraint.data_key_sets[].keys[].components[].include": any(
            not c.include and c.values for c in components
        ),
        "DataConstraint.data_key_sets[].keys[].components[].values": any(
            c.include and (len(c.values) > 1 or any(v.cascade is not flat for v in c.values)) for c in components
        ),
    }
    return {path for path, hit in found.items() if hit}


@pytest.mark.parametrize(
    "step",
    [
        "base",
        "read-back",
        "read-back-multilingual",
        "read-back-occurrences",
        "read-back-component-occurrences",
        "read-back-constraints",
        "read-back-constraints-rewritten",
        "read-back-metadata",
        "read-back-time-facets",
    ],
)
def test_the_read_back_changes_are_every_change_fmr_served(step: str):
    """Each path FMR served changed is a predicted one, and each predicted one FMR served changed."""
    # The FMR finding is in GH-442.
    sent = _read(f"{step}.xml")
    served = _read("back/AG-ml30.xml")
    plan = _plan(f"{step}.xml")
    compared = 0
    for artefact in (
        *sent.data_structures,
        *sent.metadata_structures,
        *sent.concept_schemes,
        *sent.constraints,
        *sent.codelists,
    ):
        held = {str(sl.artefact_urn(a)): a for a in served.all_artefacts()}
        back = held[str(sl.artefact_urn(artefact))]
        found = {re.sub(r" \((?:type|length)\)$", "", path) for path in sl.diff(artefact, back)}
        assert found == _predicted(plan, artefact), f"{artefact.agency_id}:{artefact.id}"
        compared += bool(found)
    assert (
        compared
        == {
            "base": 2,
            "read-back": 2,
            "read-back-multilingual": 3,
            "read-back-occurrences": 1,
            "read-back-component-occurrences": 2,
            "read-back-constraints": 7,
            "read-back-constraints-rewritten": 0,
            "read-back-metadata": 10,
            "read-back-time-facets": 1,
        }[step]
    )


_READ_BACK_STEPS = {
    "base": 2,
    "read-back": 6,
    "read-back-multilingual": 5,
    "read-back-occurrences": 7,
    "read-back-component-occurrences": 26,
    "read-back-constraints": 8,
    "read-back-constraints-rewritten": 0,
    "read-back-metadata": 10,
    "read-back-time-facets": 16,
}


def _kept(plan: Plan) -> sl.migration.Applied:
    """*plan* applied with each read-back question answered ``keep``, so FMR changes what it was sent."""
    kept = ("fmr.end-time", "fmr.constraint-content")
    return plan.apply({q.key: "keep" for q in plan.questions if q.rule in kept}, partial=True)


def _matches(change: sl.migration.Change, path: str) -> bool:
    """Whether *change* alone covers *path*."""
    return sl.migration.Expected(urn=change.urn, verdict="accepted", read_back=[change]).covers(path)


@pytest.mark.parametrize("step", list(_READ_BACK_STEPS))
def test_expected_covers_each_item_fmr_changed_and_nothing_else(step: str):
    """`Expected.covers` matches each item-level path FMR served changed to a predicted change.

    The guard that `Change.path` and `sl.diff(..., ids=True)` spell an item
    alike: a prediction spelt otherwise covers no path, and fails here.
    """
    # Regression: GH-538.
    sent = _read(f"{step}.xml")
    held = {str(sl.artefact_urn(a)): a for a in _read("back/AG-ml30.xml").all_artefacts()}
    expected = _kept(_plan(f"{step}.xml")).expected
    found = 0
    for artefact in sent.all_artefacts():
        urn = str(sl.artefact_urn(artefact))
        paths = sl.diff(artefact, held[urn], ids=True)
        found += len(paths)
        assert [path for path in paths if not expected[urn].covers(path)] == [], urn
        # sl.diff compares related dimensions as a set, so FMR's reordering is no difference to it.
        idle = [
            change.path
            for change in expected[urn].read_back
            if change.rule != "fmr.related-dimensions" and not any(_matches(change, path) for path in paths)
        ]
        assert idle == [], urn
    assert found == _READ_BACK_STEPS[step]


def test_expected_covers_the_maximal_load_but_its_minimal_spelling():
    """On the 3.0-maximal load, each item-level path FMR changed is covered, less `_MINIMAL_SPELLING`'s."""
    # Regression: GH-538.
    case = recordings("12.5.0") / "3.0-maximal"
    sent = sl.parse((case / "sent.xml").read_bytes(), strict=False)
    assert isinstance(sent, sl.StructureMessage)
    held: dict[str, sl.MaintainableArtefact] = {}
    for agency in ("AG", "AG_MD"):
        served = sl.parse((case / "back" / f"{agency}-ml30.xml").read_bytes(), strict=False)
        held |= {str(sl.artefact_urn(a)): a for a in served.all_artefacts()}
    expected = _kept(sl.migration.plan(sent, target=_TARGET)).expected
    uncovered: set[str] = set()
    found = 0
    for artefact in sent.all_artefacts():
        urn = str(sl.artefact_urn(artefact))
        if urn not in held:
            continue
        paths = sl.diff(artefact, held[urn], ids=True)
        found += len(paths)
        uncovered |= {path for path in paths if not expected[urn].covers(path)}
    assert uncovered == {
        "MetadataStructure.attributes[MA].children[MA_CHILD].min_occurs",
        "MetadataStructure.attributes[MA].children[MA_CHILD].max_occurs (type)",
        "MetadataStructure.attributes[MA].max_occurs (type)",
        "MetadataStructure.attributes[MA_CHILD].max_occurs (type)",
    }
    normalised = {f"{cls}.{re.sub(r'\[[^]]*\]', '[]', where)}" for cls, where, _ in map(parse_path, uncovered)}
    assert normalised == _MINIMAL_SPELLING
    # MA_CHILD names concept CHILD and states no representation, so FMR's
    # respelling of CHILD's start and end times is counted on CHILD alone.
    assert found == 190


def test_a_bare_text_format_is_served_as_no_representation():
    plan = _plan("read-back.xml")
    bare = {(c.urn.rsplit("=", 1)[1], c.path) for c in plan.changes if c.rule == "fmr.bare-text-format"}
    assert bare == {
        ("AG:DSD_RB(1.0.0)", "attributes[A_STR].local_representation"),
        ("AG:CS_RB(1.0.0)", "concepts[A_STR].core_representation"),
    }
    served = _read("back/AG-ml30.xml")
    assert served.data_structures["AG:DSD_RB"].attributes["A_STR"].local_representation is None
    assert served.concept_schemes["AG:CS_RB"].concepts["A_STR"].core_representation is None


def test_a_multilingual_bare_text_format_is_served_as_no_representation():
    """FMR drops a bare String whatever its multilinguality; one with a length it serves as sent."""
    # The FMR finding is in GH-447.
    plan = _plan("read-back-multilingual.xml")
    bare = {(c.urn.rsplit("=", 1)[1], c.path) for c in plan.changes if c.rule == "fmr.bare-text-format"}
    assert bare == {
        ("AG:DSD_ML(1.0.0)", "attributes[M_STR].local_representation"),
        ("AG:DSD_ML(1.0.0)", "measures[N_STR].local_representation"),
        ("AG:MSD_ML(1.0.0)", "attributes[M_STR].local_representation"),
        ("AG:CS_ML(1.0.0)", "concepts[M_STR].core_representation"),
    }
    sent = _read("read-back-multilingual.xml")
    served = _read("back/AG-ml30.xml")
    dsd, msd = served.data_structures["AG:DSD_ML"], served.metadata_structures["AG:MSD_ML"]
    concepts = served.concept_schemes["AG:CS_ML"].concepts
    assert [dsd.attributes["M_STR"].local_representation, dsd.measures["N_STR"].local_representation] == [None, None]
    assert [msd.attributes["M_STR"].representation, concepts["M_STR"].core_representation] == [None, None]
    # The discrimination: the same places with a length keep their text format.
    sent_dsd = sent.data_structures["AG:DSD_ML"]
    assert dsd.attributes["M_LEN"].local_representation == sent_dsd.attributes["M_LEN"].local_representation
    assert dsd.measures["N_LEN"].local_representation == sent_dsd.measures["N_LEN"].local_representation
    assert isinstance(concepts["M_LEN"].core_representation, sl.Facet)


def test_a_dimensions_bare_text_format_is_served_as_no_representation():
    """FMR drops a dimension's bare String as it does an attribute's; one with a length it serves as sent."""
    # The FMR finding is in GH-623.
    plan = _plan("read-back-dimension-bare.xml")
    bare = {(c.urn.rsplit("=", 1)[1], c.path) for c in plan.changes if c.rule == "fmr.bare-text-format"}
    assert bare == {("AG:DSD_BARE(1.0.0)", "dimensions[D_STR].local_representation")}
    assert not [c for c in plan.changes if c.rule == "fmr.monolingual" and c.path.startswith("dimensions[")]
    sent = _read("read-back-dimension-bare.xml").data_structures["AG:DSD_BARE"]
    served = _read("back/AG-ml30.xml").data_structures["AG:DSD_BARE"]
    assert served.dimensions["D_STR"].local_representation is None
    assert isinstance(sent.dimensions["D_STR"].local_representation, sl.Facet)
    # The discrimination: a dimension's String with a length keeps its text format.
    assert served.dimensions["D_LEN"].local_representation == sent.dimensions["D_LEN"].local_representation


def test_fmr_serves_each_metadata_attribute_bound_as_sent_but_one():
    """With maxOccurs written out, FMR keeps every bound but 0..unbounded with no representation."""
    # The FMR finding is in GH-443.
    sent = _read("read-back-occurrences.xml").metadata_structures["AG:MSD_OCC"]
    served = _read("back/AG-ml30.xml").metadata_structures["AG:MSD_OCC"]
    changed = {
        a.id: (a.min_occurs, a.max_occurs, served.attributes[a.id].min_occurs, served.attributes[a.id].max_occurs)
        for a in sent.attributes
        if (a.min_occurs, a.max_occurs) != (served.attributes[a.id].min_occurs, served.attributes[a.id].max_occurs)
    }
    assert changed == {"N0_U": (0, None, 1, None)}
    assert len(sent.attributes) == 12
    plan = _plan("read-back-occurrences.xml")
    assert [c.path for c in plan.changes if c.rule == "fmr.min-occurs"] == ["attributes[N0_U].min_occurs"]
    assert b'id="R0_1" minOccurs="0" maxOccurs="1"' in (_CASE / "read-back-occurrences.xml").read_bytes()


def test_fmr_reads_an_absent_max_occurs_as_unbounded():
    """Why `Target.fmr` states maxOccurs: written minimal, every bound of 1 comes back unbounded."""
    # The FMR finding is in GH-443.
    sent = _read("read-back-occurrences-minimal.xml").metadata_structures["AG:MSD_OCC_MIN"]
    served = _read("back/AG-ml30.xml").metadata_structures["AG:MSD_OCC_MIN"]
    assert b'maxOccurs="1"' not in (_CASE / "read-back-occurrences-minimal.xml").read_bytes()
    assert {a.id: served.attributes[a.id].max_occurs for a in sent.attributes if a.max_occurs == 1} == dict.fromkeys(
        ("R0_1", "R1_1", "N0_1", "N1_1")
    )
    assert _TARGET.stated_defaults == {"MetadataAttribute/@maxOccurs"}


def test_fmr_serves_an_unbounded_component_as_bounded_by_one():
    """FMR keeps every finite bound and serves maxOccurs='unbounded' as 1."""
    # The FMR finding is in GH-452.
    sent = _read("read-back-component-occurrences.xml")
    served = _read("back/AG-ml30.xml")
    dsd, back = sent.data_structures["AG:DSD_COMP"], served.data_structures["AG:DSD_COMP"]
    concepts, held = sent.concept_schemes["AG:CS_COMP"].concepts, served.concept_schemes["AG:CS_COMP"].concepts
    pairs = [
        *((c.id, c.min_occurs, c.max_occurs, back.attributes[c.id]) for c in dsd.attributes),
        *((c.id, c.min_occurs, c.max_occurs, back.measures[c.id]) for c in dsd.measures),
        *((c.id, c.min_occurs, c.max_occurs, held[c.id]) for c in concepts if c.id.startswith("C")),
    ]
    assert len(pairs) == 24
    changed = {
        id_: (low, high, b.min_occurs, b.max_occurs)
        for id_, low, high, b in pairs
        if (low, high) != (b.min_occurs, b.max_occurs)
    }
    unbounded = {id_ for id_, _, high, _ in pairs if high is None}
    assert set(changed) == unbounded
    assert all((b_low, b_high) == (low, 1) for low, _, b_low, b_high in changed.values())
    plan = _plan("read-back-component-occurrences.xml")
    predicted = {c.path for c in plan.changes if c.rule == "fmr.unbounded-occurs"}
    assert {re.sub(r"^\w+\[(\w+)\]\.max_occurs$", r"\1", path) for path in predicted} == unbounded


def test_fmr_includes_what_a_constraint_excluded_and_keeps_the_rewrite():
    """FMR drops include='false'; `rewrite` lists the codes left, which FMR serves as sent."""
    # The FMR finding is in GH-452.
    served = _read("back/AG-ml30.xml").constraints
    region_key = served["AG:CC_KEY_EXCL"].regions[0].keys[0]
    assert (region_key.include, {v.value for v in region_key.values}) == (True, {"X"})
    (component,) = served["AG:CC_KEYSET_COMPONENT_EXCL"].data_key_sets[0].keys[0].components
    assert (component.include, {v.value for v in component.values}) == (True, {"Y"})
    plan = _plan("read-back-constraints.xml")
    asked = {q.urn.rsplit(":", 1)[1]: q for q in plan.questions if q.rule == "fmr.constraint-content"}
    assert sorted(asked) == ["CC_KEYSET_COMPONENT_EXCL(1.0.0)", "CC_KEY_EXCL(1.0.0)"]
    assert {q.recommended for q in asked.values()} == {"rewrite"}
    listed = _read("read-back-constraints-rewritten.xml").constraints
    key = listed["AG:CC_KEY_EXCL_LISTED"].regions[0].keys[0]
    assert (key.include, {v.value for v in key.values}) == (True, {"Y"})
    assert served["AG:CC_KEY_EXCL_LISTED"] == listed["AG:CC_KEY_EXCL_LISTED"]


def test_fmr_drops_a_key_values_time_range_and_validity():
    served = _read("back/AG-ml30.xml").constraints
    assert served["AG:CC_TIME"].regions[0].keys == ()
    assert [k.dimension_id for k in served["AG:CC_TIME_KEY"].regions[0].keys] == ["D1"]
    (key,) = served["AG:CC_KEY_VALID"].regions[0].keys
    assert (key.valid_from, key.valid_to) == (None, None)
    rules = {(c.rule, c.urn.rsplit(":", 1)[1]) for c in _plan("read-back-constraints.xml").changes}
    assert {r for r in rules if r[0] in {"fmr.time-range", "fmr.key-validity"}} == {
        ("fmr.time-range", "CC_TIME(1.0.0)"),
        ("fmr.time-range", "CC_TIME_KEY(1.0.0)"),
        ("fmr.time-range", "CC_TIME_VALID(1.0.0)"),
        ("fmr.key-validity", "CC_KEY_VALID(1.0.0)"),
    }


_METADATA_RULES = frozenset({"fmr.metadata-link", "fmr.annotation-urls", "fmr.uri", "fmr.external-reference"})
_METADATA_PATH = re.compile(r".*(?:\.links|\.urls|\.urls\[\]\.lang|uri|\.is_external_reference)")

#: Paths the metadata rules predict on the maximal load that `sl.diff` cannot
#: see, since FMR changes what holds them whole: it drops a structure map's
#: frequency format mappings, a hierarchical code's level and an MSD attribute
#: list's annotations, and moves a fixed value map's annotation onto its map.
_MASKED = {
    "StructureMap.annotations[].urls",
    "StructureMap.fixed_value_maps[].annotations[].urls",
    "StructureMap.frequency_format_mappings[].annotations[].urls",
    "StructureMap.frequency_format_mappings[].links",
    "Hierarchy.tree[].level.annotations[].urls",
    "Hierarchy.tree[].children[].level.annotations[].urls",
    "MetadataStructure.attribute_list_annotations[].urls",
}


def test_the_metadata_rules_predict_the_maximal_load():
    """At every depth of the oracle's 3.0-maximal load, what FMR served changed is what the rules predict."""
    # The FMR finding is in GH-452.
    case = recordings("12.5.0") / "3.0-maximal"
    sent = sl.parse((case / "sent.xml").read_bytes(), strict=False)
    assert isinstance(sent, sl.StructureMessage)
    served = sl.parse((case / "back" / "AG-ml30.xml").read_bytes(), strict=False)
    plan = sl.migration.plan(sent, target=_TARGET)
    held = {str(sl.artefact_urn(a)): a for a in served.all_artefacts()}
    found: set[str] = set()
    predicted: set[str] = set()
    for artefact in sent.all_artefacts():
        urn = str(sl.artefact_urn(artefact))
        if urn not in held:
            continue
        paths = (re.sub(r" \((?:type|length)\)$", "", path) for path in sl.diff(artefact, held[urn]))
        found |= {path for path in paths if _METADATA_PATH.fullmatch(path)}
        predicted |= {
            f"{type(artefact).__name__}.{re.sub(r'\[[^]]*\]', '[]', c.path)}"
            for c in plan.changes
            if c.urn == urn and c.rule in _METADATA_RULES
        }
    assert found - predicted == set()
    assert predicted - found == _MASKED
    assert len(found) == 128


def test_fmr_refuses_an_external_artefact_with_no_url():
    refusal = _refusal("external-without-uri")
    assert "externally referenced but does not supply a URI" in str(refusal)
    plan = _plan("external-without-uri.xml")
    (question,) = [q for q in plan.questions if q.rule == "fmr.external-without-url"]
    assert ([o.id for o in question.options], question.recommended) == (["internal", "omit", "keep"], None)
    (codelist,) = plan.apply({question.key: "internal"}, partial=True).message.codelists
    assert codelist.is_external_reference is False
    # The discrimination: one with a structure URL is taken, and served as not external.
    served = _read("back/AG-ml30.xml").codelists["AG:CL_EXTERNAL"]
    assert (served.is_external_reference, served.structure_url) == (False, "https://example.org/structure.xml")


def test_fmr_serves_a_period_as_its_first_second_and_instant_keeps_the_end():
    """Start and end alike come back as the period's first second; a date-time end as sent."""
    # The FMR finding is in GH-452.
    sent = _read("read-back-time-facets.xml").data_structures["AG:DSD_TF"]
    served = _read("back/AG-ml30.xml").data_structures["AG:DSD_TF"]
    pairs = {
        a.id: (a.representation, served.attributes[a.id].representation)
        for a in sent.attributes
        if isinstance(a.representation, sl.Facet)
    }
    ends = {id_: (s.end_time, b.end_time) for id_, (s, b) in pairs.items() if isinstance(b, sl.Facet)}
    assert ends == {
        "T_YEAR": ("2030", "2030-01-01T00:00:00"),
        "T_QUARTER": ("2030-Q4", "2030-10-01T00:00:00"),
        "T_MONTH": ("2030-12", "2030-12-01T00:00:00"),
        "T_DATE": ("2030-12-31", "2030-12-31T00:00:00"),
        "T_DATETIME": ("2030-12-31T23:59:59", "2030-12-31T23:59:59"),
    }
    plan = _plan("read-back-time-facets.xml")
    (question,) = [q for q in plan.questions if q.rule == "fmr.end-time"]
    assert question.recommended == "instant"
    applied = plan.apply({question.key: "instant"}, partial=True).message.data_structures["AG:DSD_TF"]
    rewritten = [present(applied.time_dimension), *applied.attributes]
    assert {c.id: c.representation.end_time for c in rewritten if isinstance(c.representation, sl.Facet)} == {
        "TIME_PERIOD": "2030-12-31T23:59:59",
        **dict.fromkeys(("T_YEAR", "T_QUARTER", "T_MONTH", "T_DATE", "T_DATETIME"), "2030-12-31T23:59:59"),
    }


def test_the_time_rules_predict_the_maximal_load():
    """On the oracle's 3.0-maximal load, each start FMR changed is predicted, each end FMR changed is asked."""
    # The FMR finding is in GH-452.
    case = recordings("12.5.0") / "3.0-maximal"
    sent = sl.parse((case / "sent.xml").read_bytes(), strict=False)
    assert isinstance(sent, sl.StructureMessage)
    served = sl.parse((case / "back" / "AG-ml30.xml").read_bytes(), strict=False)
    plan = sl.migration.plan(sent, target=_TARGET)
    held = {str(sl.artefact_urn(a)): a for a in served.all_artefacts()}
    asked = {q.urn for q in plan.questions if q.rule == "fmr.end-time"}
    starts: set[str] = set()
    predicted: set[str] = set()
    ended: set[str] = set()
    for artefact in sent.all_artefacts():
        urn = str(sl.artefact_urn(artefact))
        if urn not in held:
            continue
        paths = {re.sub(r" \((?:type|length)\)$", "", path) for path in sl.diff(artefact, held[urn])}
        starts |= {f"{urn} {path}" for path in paths if path.endswith(".start_time")}
        if any(path.endswith(".end_time") for path in paths):
            ended.add(urn)
        predicted |= {
            f"{urn} {type(artefact).__name__}.{re.sub(r'\[[^]]*\]', '[]', c.path)}"
            for c in plan.changes
            if c.urn == urn and c.rule == "fmr.start-time"
        }
    assert starts == predicted
    assert ended <= asked
    # MA_CHILD names concept CHILD and states no representation, so FMR's
    # respelling of CHILD's start and end times is counted on CHILD alone.
    assert (len(starts), len(ended)) == (6, 2)


#: What FMR did not serve back of the maximal load, and why no plan rule covers it here.
_MAXIMAL_UNSERVED = {
    # FMR upper-cases a lower-case id, which fmr.id-case asks about.
    "AG:CC_data_provider(1.0)",
    "AG:CC_data_structures(1.0)",
    "AG:CC_provision_agreements(1.0)",
    # FMR serves a 3.0 organisation unit scheme with the @version the schema
    # prohibits, which the reader refuses: the oracle's fmr-invalid.
    "AG:UNITS(1.0)",
}

# The FMR finding is in GH-443.
#: Changes on the maximal load from the minimal maxOccurs spelling it was sent
#: in, which Target.fmr's stated maxOccurs avoids.
_MINIMAL_SPELLING = {
    "MetadataStructure.attributes[].children[].max_occurs",
    "MetadataStructure.attributes[].children[].min_occurs",
    "MetadataStructure.attributes[].max_occurs",
}

#: Predicted paths `sl.diff` cannot see, since FMR drops or moves what holds
#: them whole: a time-range key and component (taking a key's validity, and a
#: value's language and an exclusion in the same component list, with them), frequency format mappings, a hierarchical
#: code's level, an MSD attribute list's annotations, and a fixed value map's
#: annotation, moved onto its structure map.
_MAXIMAL_MASKED = {
    "DataConstraint.regions[].keys[].valid_from",
    "DataConstraint.regions[].keys[].valid_to",
    "DataConstraint.regions[].components[].values",
    "DataConstraint.regions[].components[].include",
    "StructureMap.annotations[].urls",
    "StructureMap.fixed_value_maps[].annotations[].urls",
    "StructureMap.frequency_format_mappings[].annotations[].urls",
    "StructureMap.frequency_format_mappings[].links",
    "Hierarchy.tree[].level.annotations[].urls",
    "Hierarchy.tree[].children[].level.annotations[].urls",
    "MetadataStructure.attribute_list_annotations[].urls",
}


def test_every_change_fmr_made_to_the_maximal_load_is_accounted_for():
    """Each path FMR changed on the oracle's 3.0-maximal load is predicted, asked, or named here.

    Asked: a constraint `fmr.constraint-content` asks about changes as its
    ``keep`` sends it, and an artefact `fmr.end-time` asks about loses its
    period ends.
    """
    # The FMR finding is in GH-452.
    case = recordings("12.5.0") / "3.0-maximal"
    sent = sl.parse((case / "sent.xml").read_bytes(), strict=False)
    assert isinstance(sent, sl.StructureMessage)
    held: dict[str, sl.MaintainableArtefact] = {}
    for agency in ("AG", "AG_MD"):
        served = sl.parse((case / "back" / f"{agency}-ml30.xml").read_bytes(), strict=False)
        held |= {str(sl.artefact_urn(a)): a for a in served.all_artefacts()}
    plan = sl.migration.plan(sent, target=_TARGET)
    asked = {(q.urn, q.rule) for q in plan.questions}
    unserved: set[str] = set()
    unexplained: set[str] = set()
    masked: set[str] = set()
    found = 0
    for artefact in sent.all_artefacts():
        urn = str(sl.artefact_urn(artefact))
        if urn not in held:
            unserved.add(urn.rsplit("=", 1)[1])
            continue
        paths = {re.sub(r" \((?:type|length)\)$", "", path) for path in sl.diff(artefact, held[urn])}
        found += len(paths)
        predicted = _predicted(plan, artefact)
        for path in paths - predicted - _MINIMAL_SPELLING:
            content = (urn, "fmr.constraint-content") in asked and re.search(r"\.(include|values)$", path)
            ended = (urn, "fmr.end-time") in asked and path.endswith(".end_time")
            if not (content or ended):
                unexplained.add(path)
        masked |= predicted - paths
    assert unserved == _MAXIMAL_UNSERVED
    assert unexplained == set()
    assert masked == _MAXIMAL_MASKED
    # MA_CHILD names concept CHILD and states no representation, so FMR's
    # respelling of CHILD's start and end times is counted on CHILD alone.
    assert found == 179
    details = {c.rule for c in plan.changes if c.rule in _DETAIL_RULES}
    assert details == _DETAIL_RULES


_DETAIL_RULES = {
    "fmr.optional-dimensions",
    "fmr.hierarchy-level",
    "fmr.frequency-format-mapping",
    "fmr.fixed-value-map-values",
    "fmr.fixed-value-map-annotation",
    "fmr.attribute-list-annotations",
}


def test_an_observation_attribute_is_served_related_to_every_measure():
    (change,) = [c for c in _plan("read-back.xml").changes if c.rule == "fmr.related-measures"]
    served = _read("back/AG-ml30.xml").data_structures["AG:DSD_RB"].attributes["A_STR"].related_measures
    assert (change.before, change.after) == (None, ", ".join(served or ()))


def test_non_ncname_parents_apply_and_fmr_took_them():
    plan = _plan("codelist-non-ncname-parents.xml")
    migrated = plan.apply().message
    assert sl.to_xml(migrated, version="3.0", allow=_TARGET.allow)
    assert _refusal("codelist-non-ncname-parents") is None
    with pytest.raises(sl.ValidationError, match="cannot name"):
        sl.migration.plan(_read("codelist-non-ncname-parents.xml"), target=Target(version="3.0")).apply()


def test_a_plain_3_0_target_asks_none_of_the_fmr_questions():
    """Discrimination: the FMR rules are the target's, not 3.0's."""
    plan = sl.migration.plan(
        _merged(
            "base.xml",
            "actual.xml",
            "codelist-1.0.0.xml",
            "codelist-1.1.0-removes.xml",
            "codelist-lower-case-1.0.xml",
            "codelist-case-clash-1.0.xml",
        ),
        target=Target(version="3.0"),
    )
    assert {f.rule for f in (*plan.changes, *plan.questions, *plan.blocked) if f.rule.startswith("fmr.")} == set()


def test_the_plan_asks_to_rename_the_lower_case_id_fmr_upper_cased():
    plan = _plan("codelist-lower-case-1.0.0.xml")
    (question,) = [q for q in plan.questions if q.rule == "fmr.id-case"]
    assert question.recommended == "rename"
    (move,) = question.option("rename").edits
    assert isinstance(move, sl.migration.Move)
    assert _outcome("codelist-lower-case-1.0.0")["accepted"] == [str(move.new)]


def test_the_rename_composes_with_the_version_move():
    codelist = sl.Codelist(
        id="CL_low",
        maintainer="AG",
        version="1.0",
        legacy_is_final=True,
        name={"en": "c"},
        codes=[sl.Code(id="A", name={"en": "A"})],
    )
    flow_dsd = sl.StructureMessage(codelists=[codelist])
    plan = sl.migration.plan(flow_dsd, target=_TARGET, policy={"fmr.id-case": "rename"})
    (migrated,) = plan.apply().message.codelists
    assert (migrated.id, migrated.version) == ("CL_LOW", "1.0.0")


def test_the_plan_blocks_the_case_clash_fmr_lost_an_artefact_to():
    plan = _plan("codelist-lower-case-1.0.xml", "codelist-case-clash-1.0.xml")
    (blocked,) = [b for b in plan.blocked if b.rule == "fmr.id-case-clash"]
    assert blocked.urn.endswith("Codelist=AG:CL_low(1.0)")
    assert [q for q in plan.questions if q.rule == "fmr.id-case"] == []
    assert _outcome("codelist-case-clash-1.0")["accepted"] == [
        "urn:sdmx:org.sdmx.infomodel.codelist.Codelist=AG:CL_LOW(1.0)"
    ]
    semantic = _plan("codelist-lower-case-1.0.0.xml", "codelist-case-clash-1.0.0.xml")
    assert [b.rule for b in semantic.blocked if b.rule == "fmr.id-case-clash"] == ["fmr.id-case-clash"]
    assert "can not be modified" in str(_refusal("codelist-case-clash-1.0.0"))


def test_every_fmr_rule_fires_on_the_recordings():
    plan = _plan(
        "base.xml",
        "actual.xml",
        "codelist-1.0.0.xml",
        "codelist-1.1.0-removes.xml",
        "codelist-lower-case-1.0.xml",
        "codelist-case-clash-1.0.xml",
        "codelist-lower-case-1.0.0.xml",
        "read-back.xml",
        "read-back-occurrences.xml",
        "read-back-component-occurrences.xml",
        "read-back-constraints.xml",
        "read-back-constraint-details.xml",
        "read-back-metadata.xml",
        "external-without-uri.xml",
        "read-back-time-facets.xml",
        "probe-items.xml",
        "time-period-attribute.xml",
        "constraint-code-items.xml",
        "constraint-code-key.xml",
    )
    fired = {f.rule for f in (*plan.changes, *plan.questions, *plan.blocked) if f.rule.startswith("fmr.")}
    assert fired == {
        "fmr.actual-constraint",
        "fmr.version-increment",
        "fmr.related-dimensions",
        "fmr.related-measures",
        "fmr.monolingual",
        "fmr.bare-text-format",
        "fmr.min-occurs",
        "fmr.unbounded-occurs",
        "fmr.constraint-content",
        "fmr.constraint-code",
        "fmr.time-period-id",
        "fmr.value-language",
        "fmr.time-range",
        "fmr.key-validity",
        "fmr.metadata-link",
        "fmr.annotation-urls",
        "fmr.uri",
        "fmr.external-reference",
        "fmr.external-without-url",
        "fmr.start-time",
        "fmr.end-time",
        "fmr.id-case",
        "fmr.id-case-clash",
    }
    assert set(_fmr.QUESTIONS) == {"fmr.actual-constraint", "fmr.version-increment", "fmr.id-case"}
    assert set(_fmr.QUESTIONS) <= set(QUESTIONS)
    assert QUESTIONS["fmr.constraint-content"] == ("rewrite", "omit", "keep")
