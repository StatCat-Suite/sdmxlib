"""The ``fmr.unstable-reference`` rule's options, judged on the message alone."""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Move, Target

pytestmark = pytest.mark.unit


def _codelist(version: str, flag: bool | None) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="A",
        name={"en": "cl"},
        version=version,
        legacy_is_final=flag,
        codes=[sl.Code(id="X", name={"en": "x"})],
    )


def _referencing(*codelists: sl.Codelist) -> sl.StructureMessage:
    """A final concept scheme whose concepts take *codelists* as their representations."""
    scheme = sl.ConceptScheme(
        id="CS",
        maintainer="A",
        name={"en": "cs"},
        version="1.0",
        legacy_is_final=True,
        concepts=[
            sl.Concept(id=f"C{n}", name={"en": "c"}, core_representation=sl.Ref[sl.Codelist].unresolved(c.urn))
            for n, c in enumerate(codelists)
        ],
    )
    return sl.StructureMessage(codelists=list(codelists), concept_schemes=[scheme])


def test_stabilise_is_not_offered_when_two_versions_of_one_artefact_would_both_move_to_1_0_0():
    """``1.0`` projects to ``1.0.0-draft`` and ``0.2`` is major 0: each one's stable version is ``1.0.0``."""
    plan = sl.migration.plan(_referencing(_codelist("1.0", None), _codelist("0.2", True)), target=Target.fmr("12.5.0"))
    (question,) = [q for q in plan.questions if q.rule == "fmr.unstable-reference"]
    assert [option.id for option in question.options] == ["draft-referrer", "omit-referrer", "keep"]


def test_stabilise_moves_each_unstable_version_to_its_own_stable_one():
    """The discrimination case: ``1.1`` and ``0.2`` move to ``1.1.0`` and ``1.0.0``, which differ."""
    plan = sl.migration.plan(_referencing(_codelist("1.1", None), _codelist("0.2", True)), target=Target.fmr("12.5.0"))
    (question,) = [q for q in plan.questions if q.rule == "fmr.unstable-reference"]
    moves = {(e.old.version, e.new.version) for e in question.option("stabilise").edits if isinstance(e, Move)}
    assert moves == {("1.1", "1.1.0"), ("0.2", "1.0.0")}
