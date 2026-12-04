"""The catalogue of migration rules, `sl.migration.rules` (GH-477)."""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

import sdmxlib as sl
from sdmxlib.migration import Change, Rule, RuleEntry, Target, _plan, omit, omit_agencies, rules

pytestmark = pytest.mark.unit

_MIGRATION = Path(sl.migration.__file__).parent

#: A string that reads as a rule id: a lower-case prefix, a dot, then more.
_RULE_ID = re.compile(r"^[a-z]+\.[a-z0-9][a-z0-9.-]*$")


def _rule_ids(source: str) -> set[str]:
    """Every string literal in *source* that reads as a rule id, docstrings aside."""
    tree = ast.parse(source)
    docstrings = {
        id(node.body[0].value)
        for node in ast.walk(tree)
        if isinstance(node, ast.Module | ast.ClassDef | ast.FunctionDef)
        and node.body
        and isinstance(node.body[0], ast.Expr)
        and isinstance(node.body[0].value, ast.Constant)
    }
    return {
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in docstrings
        and _RULE_ID.match(node.value)
    }


def _everything() -> tuple[RuleEntry, ...]:
    return rules(Target.fmr("12.5.0", rules=[omit("urn:x", reason="x"), omit_agencies("TEST")]))


def test_the_rule_ids_in_the_migration_code_are_the_catalogued_ones():
    named = set().union(*(_rule_ids(path.read_text()) for path in _MIGRATION.glob("*.py")))
    assert named == {entry.id for entry in _everything()}


def test_the_rule_id_scan_finds_an_uncatalogued_id():
    source = '"""A module."""\n\ndef f():\n    """fmr.in-a-docstring."""\n    return Change(rule="fmr.unknown")\n'
    assert _rule_ids(source) == {"fmr.unknown"}


def test_the_catalogue_holds_each_built_in_rule_once():
    plain = [entry.id for entry in rules(Target(version="3.0"))]
    fmr = [entry.id for entry in rules(Target.fmr("12.5.0"))]
    assert len(plain) == len(set(plain)) == 16
    assert len(fmr) == len(set(fmr)) == 63
    assert not any(rule.startswith("fmr.") for rule in plain)
    assert set(plain) < set(fmr)


def test_each_entry_has_a_title_and_a_one_sentence_explanation():
    for entry in _everything():
        assert entry.title, entry.id
        assert not entry.title.endswith("."), entry.id
        assert entry.explanation.endswith("."), entry.id
        assert ". " not in entry.explanation.removesuffix("."), entry.id


def test_a_registry_rule_names_its_evidence_and_no_other_does():
    for entry in _everything():
        assert (entry.evidence is not None) == (entry.source == "registry"), entry.id


def test_the_catalogue_declares_the_options_plan_validates_a_policy_against():
    asked = {entry.id: tuple(entry.options) for entry in _everything() if entry.options}
    assert asked == _plan.QUESTIONS


def test_a_callers_entries_follow_the_built_in_ones_each_id_once():
    target = Target.fmr("12.5.0", rules=[omit("urn:a", reason="a"), omit("urn:b", reason="b"), omit_agencies("T")])
    entries = rules(target)
    assert [entry.id for entry in entries[-2:]] == ["artefact.omitted", "agency.omitted"]
    assert [entry.id for entry in entries].count("artefact.omitted") == 1


def _entry(rule_id: str, title: str = "t") -> RuleEntry:
    return RuleEntry(id=rule_id, title=title, explanation="e.", produces=("change",), source="caller")


def test_a_callers_entry_cannot_claim_a_built_in_rule_id():
    target = Target(version="3.0", rules=[Rule(find=lambda _msg: iter(()), catalogue=[_entry("fmr.id-case")])])
    with pytest.raises(ValueError, match="built-in rule"):
        rules(target)


def test_two_callers_entries_for_one_id_must_agree():
    rule = Rule(find=lambda _msg: iter(()), catalogue=[_entry("local.x", "one")])
    other = Rule(find=lambda _msg: iter(()), catalogue=[_entry("local.x", "two")])
    with pytest.raises(ValueError, match="differently"):
        rules(Target(version="3.0", rules=[rule, other]))


def test_an_entry_offers_options_exactly_when_it_asks():
    with pytest.raises(ValueError, match="options exactly when"):
        RuleEntry(id="local.x", title="t", explanation="e.", produces=("question",), source="caller")
    with pytest.raises(ValueError, match="options exactly when"):
        RuleEntry(id="local.x", title="t", explanation="e.", produces=("change",), source="caller", options={"a": "a"})


def _final_codelist() -> sl.StructureMessage:
    codelist = sl.Codelist(
        id="CL",
        maintainer="OK",
        version="1.0",
        legacy_is_final=True,
        name={"en": "c"},
        codes=[sl.Code(id="A", name={"en": "a"})],
    )
    return sl.StructureMessage(codelists=[codelist])


def test_plan_refuses_a_built_in_finding_its_catalogue_lacks(monkeypatch: pytest.MonkeyPatch):
    plan = sl.migration.plan(_final_codelist(), target=Target(version="3.0"))
    assert [change.rule for change in plan.changes] == ["version.is-final-dropped", "version.semantic"]
    without = tuple(entry for entry in _plan._CATALOGUE if entry.id != "version.semantic")
    monkeypatch.setattr(_plan, "_CATALOGUE", without)
    with pytest.raises(RuntimeError, match=r"'version\.semantic' made a change"):
        sl.migration.plan(_final_codelist(), target=Target(version="3.0"))


def test_plan_refuses_a_built_in_finding_of_a_kind_its_entry_does_not_list(monkeypatch: pytest.MonkeyPatch):
    asks_only = tuple(
        RuleEntry(id=e.id, title=e.title, explanation=e.explanation, produces=("blocked",), source=e.source)
        if e.id == "version.semantic"
        else e
        for e in _plan._CATALOGUE
    )
    monkeypatch.setattr(_plan, "_CATALOGUE", asks_only)
    with pytest.raises(RuntimeError, match="does not list"):
        sl.migration.plan(_final_codelist(), target=Target(version="3.0"))


def test_a_callers_finding_of_a_kind_its_entry_does_not_list_is_refused():
    def find(msg: sl.StructureMessage) -> Iterator[Change]:
        for codelist in msg.codelists:
            yield Change(rule="local.x", urn=str(codelist.urn), path="", before=None, after=None, reason="r", edits=())

    blocks = RuleEntry(id="local.x", title="t", explanation="e.", produces=("blocked",), source="caller")
    target = Target(version="3.0", rules=[Rule(find=find, catalogue=[blocks])])
    with pytest.raises(ValueError, match="made a change"):
        sl.migration.plan(_final_codelist(), target=target)
