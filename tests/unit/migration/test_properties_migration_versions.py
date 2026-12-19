"""The version rules never plan a mapping `sl.rewrite` refuses, whatever the answers.

A 2.1 message can hold one artefact at a legacy ``X.Y`` and at ``X.Y.0``,
and reference versions it does not hold. Every combination of answers to
the plan's questions applies: no two artefacts come to share a URN.
"""

from collections.abc import Callable

import attrs
import pytest
from hypothesis import find, given
from hypothesis import strategies as st

import sdmxlib as sl
from sdmxlib.migration import Plan, Target

pytestmark = pytest.mark.unit

_TARGET = Target(version="3.0")

#: Versions that collide when moved: legacy ones and their X.Y.0, and a
#: minor above, so a bump has something to step over.
_VERSIONS = ("1.0", "1.0.0", "1.1", "1.1.0", "1.2", "2.0", "2.0.0")


def _codelist(version: str, flag: bool | None) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="A",
        name={"en": "cl"},
        version=version,
        legacy_is_final=flag,
        codes=[sl.Code(id="X", name={"en": "x"})],
    )


@st.composite
def _messages(draw: st.DrawFn) -> sl.StructureMessage:
    """CL at some of `_VERSIONS`, and a concept scheme referencing CL at some of them, held or not."""
    versions = draw(st.lists(st.sampled_from(_VERSIONS), min_size=1, max_size=5, unique=True))
    flags = draw(st.lists(st.sampled_from([True, False, None]), min_size=len(versions), max_size=len(versions)))
    named = draw(st.lists(st.sampled_from(_VERSIONS), min_size=1, max_size=3, unique=True))
    concepts = [
        sl.Concept(
            id=f"C{index}",
            name={"en": "c"},
            core_representation=sl.Ref[sl.Codelist].unresolved(
                sl.Codelist.urn_for(agency="A", id="CL", version=version)
            ),
        )
        for index, version in enumerate(named)
    ]
    scheme = sl.ConceptScheme(
        id="CS", maintainer="A", name={"en": "cs"}, version="1.0", legacy_is_final=True, concepts=concepts
    )
    return sl.StructureMessage(
        codelists=[_codelist(v, f) for v, f in zip(versions, flags, strict=True)], concept_schemes=[scheme]
    )


def _plan(msg: sl.StructureMessage) -> Plan:
    return sl.migration.plan(msg, target=_TARGET)


@given(msg=_messages(), data=st.data())
def test_every_combination_of_answers_applies(msg: sl.StructureMessage, data: st.DataObject):
    plan = _plan(msg)
    answers = {
        question.key: data.draw(st.sampled_from([o.id for o in question.options]), label=question.key)
        for question in plan.questions
    }
    applied = plan.apply(answers)
    urns = [str(sl.artefact_urn(artefact)) for artefact in applied.message.all_artefacts()]
    assert len(urns) == len(set(urns))


def _asks(rule: str, option: str) -> Callable[[sl.StructureMessage], bool]:
    def asks(msg: sl.StructureMessage) -> bool:
        return any(q.rule == rule and option in {o.id for o in q.options} for q in _plan(msg).questions)

    return asks


@pytest.mark.parametrize(
    ("rule", "option"),
    [
        ("version.semantic-clash", "keep-semantic"),
        ("version.semantic-clash", "bump"),
        ("version.non-final", "draft"),
        ("version.semantic-non-final", "draft"),
        ("version.external", "final"),
    ],
)
def test_the_strategy_makes_each_colliding_question(rule: str, option: str):
    """The property sees a clash, a version the plan moves, and a redirect onto a held version."""
    found = find(_messages(), _asks(rule, option))
    assert any(q.rule == rule for q in _plan(found).questions)


def test_the_strategy_makes_a_redirect_onto_a_held_version():
    """A reference to 1.0, which the message lacks, answered `final`, names the held 1.0.0."""

    def redirects(msg: sl.StructureMessage) -> bool:
        held = {c.version for c in msg.codelists}
        return (
            any(q.rule == "version.external" and q.urn.endswith("CL(1.0)") for q in _plan(msg).questions)
            and "1.0.0" in held
        )

    found = find(_messages(), redirects)
    plan = _plan(found)
    (question,) = [q for q in plan.questions if q.rule == "version.external"]
    others = {q.key: q.options[-1].id for q in plan.questions if q.key != question.key}
    applied = plan.apply({**others, question.key: "final"})
    assert attrs.evolve(sl.Codelist.urn_for(agency="A", id="CL", version="1.0.0")) in {
        sl.SdmxUrn.parse(str(sl.artefact_urn(c))) for c in applied.message.codelists
    }
