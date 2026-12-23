"""`fmr.version-increment` for DSDs, MSDs, flows and agreements, judged on the versions the plan makes."""

import attrs
import pytest

import sdmxlib as sl
from sdmxlib.migration import Plan, Target
from tests.support.narrow import present

pytestmark = pytest.mark.unit

_FMR = Target.fmr("12.5.0")

_CONCEPTS = sl.ConceptScheme(
    id="CS",
    maintainer="AG",
    version="1.0",
    legacy_is_final=True,
    name={"en": "c"},
    concepts=[sl.Concept(id=c, name={"en": c}) for c in ("D", "E", "OBS")],
)


def _codelist(version: str, codes: str) -> sl.Codelist:
    return sl.Codelist(
        id="CL",
        maintainer="AG",
        version=version,
        legacy_is_final=True,
        name={"en": "c"},
        codes=[sl.Code(id=c, name={"en": c}) for c in codes],
    )


def _dsd(version: str, codelist: sl.Codelist, dimensions: str = "D") -> sl.DataStructure:
    return sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version=version,
        legacy_is_final=True,
        name={"en": "d"},
        dimensions=[
            sl.Dimension(id=d, concept=_CONCEPTS.ref_to(d), local_representation=sl.Ref.to(codelist))
            for d in dimensions
        ],
        measures=[sl.Measure(id="OBS", concept=_CONCEPTS.ref_to("OBS"), local_representation=sl.Facet(type="Double"))],
    )


def _flow(dsd: sl.DataStructure) -> sl.Dataflow:
    return sl.Dataflow(
        id="DF", maintainer="AG", version="1.0", legacy_is_final=True, name={"en": "f"}, structure=sl.Ref.to(dsd)
    )


def _asked(plan: Plan, kind: str) -> list[sl.migration.Question]:
    return [q for q in plan.questions if q.rule == "fmr.version-increment" and f".{kind}=" in q.urn]


def test_a_dsd_adding_a_dimension_short_of_the_next_major_is_asked_and_moved():
    codelist = _codelist("1.0", "AB")
    first, later = _dsd("1.0", codelist), _dsd("1.1", codelist, "DE")
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS], codelists=[codelist], data_structures=[first, later], dataflows=[_flow(later)]
    )
    plan = sl.migration.plan(msg, target=_FMR)
    (question,) = _asked(plan, "DataStructure")
    assert question.question.startswith("AG:DSD 1.1 changes dimensions from the final 1.0 before it")
    assert "FMR refuses a version that changes its components incompatibly short of the next major" in question.question
    migrated = plan.apply({question.key: "renumber"}).message
    assert sorted(d.version for d in migrated.data_structures) == ["1.0.0", "2.0.0"]
    structure = migrated.dataflows["AG:DF"].structure
    assert isinstance(structure, sl.Ref)
    assert structure.urn.version == "2.0.0"


def test_a_dsd_changing_only_its_name_asks_nothing():
    codelist = _codelist("1.0", "AB")
    first = _dsd("1.0", codelist)
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        codelists=[codelist],
        data_structures=[first, attrs.evolve(first, version="1.1", name={"en": "renamed"})],
    )
    assert _asked(sl.migration.plan(msg, target=_FMR), "DataStructure") == []


def _renumbered_codelist(policy: dict[str, str]) -> Plan:
    """CL 1.1 removes a code, and DSD 1.1 references it where DSD 1.0 references CL 1.0."""
    old, new = _codelist("1.0", "AB"), _codelist("1.1", "A")
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS], codelists=[old, new], data_structures=[_dsd("1.0", old), _dsd("1.1", new)]
    )
    return sl.migration.plan(msg, target=_FMR, policy=policy)


def test_a_dsd_is_asked_about_once_its_codelist_moves_to_the_increment():
    """CL 1.1 → 2.0.0 moves DSD 1.1's reference to another major, which FMR refuses short of DSD 2.0.0."""
    plan = _renumbered_codelist({"fmr.version-increment": "renumber"})
    (question,) = _asked(plan, "DataStructure")
    assert "changes dimension D from the final 1.0" in question.question
    migrated = plan.apply({q.key: "renumber" for q in plan.questions}).message
    assert sorted(c.version for c in migrated.codelists) == ["1.0.0", "2.0.0"]
    assert sorted(d.version for d in migrated.data_structures) == ["1.0.0", "2.0.0"]


def test_a_dsd_is_not_asked_about_while_its_codelist_stays_in_its_major():
    """Discrimination: kept, CL 1.1 becomes 1.1.0, in DSD 1.0's codelist's major, which FMR takes."""
    assert _asked(_renumbered_codelist({"fmr.version-increment": "keep"}), "DataStructure") == []


def _msd(version: str, *attributes: tuple[str, str]) -> sl.MetadataStructure:
    return sl.MetadataStructure(
        id="MSD",
        maintainer="AG",
        version=version,
        legacy_is_final=True,
        name={"en": "m"},
        attributes=[
            sl.MetadataAttribute(id=a, concept=_CONCEPTS.ref_to(a), local_representation=sl.Facet(type=t))
            for a, t in attributes
        ],
    )


def test_an_msd_removing_an_attribute_is_asked_and_one_adding_an_attribute_is_not():
    removes = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        metadata_structures=[_msd("1.0", ("D", "String"), ("E", "String")), _msd("1.1", ("D", "String"))],
    )
    (question,) = _asked(sl.migration.plan(removes, target=_FMR), "MetadataStructure")
    assert "AG:MSD 1.1 changes attribute E from the final 1.0" in question.question
    adds = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        metadata_structures=[_msd("1.0", ("D", "String")), _msd("1.1", ("D", "String"), ("E", "String"))],
    )
    assert _asked(sl.migration.plan(adds, target=_FMR), "MetadataStructure") == []


def test_a_dsd_is_judged_only_for_fmr():
    codelist = _codelist("1.0", "AB")
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        codelists=[codelist],
        data_structures=[_dsd("1.0", codelist), _dsd("1.1", codelist, "DE")],
    )
    assert _asked(sl.migration.plan(msg, target=Target(version="3.0")), "DataStructure") == []


def _flows(dsd_policy: str | None) -> Plan:
    """DSD 1.1 adds a dimension to 1.0; DF and PA 1.1 reference the 1.1 versions where 1.0 references 1.0."""
    codelist = _codelist("1.0", "AB")
    dsds = [_dsd("1.0", codelist), _dsd("1.1", codelist, "DE")]
    flows = [attrs.evolve(_flow(dsd), version=dsd.version) for dsd in dsds]
    providers = sl.DataProviderScheme(
        id="DATA_PROVIDERS",
        maintainer="AG",
        version="1.0",
        name={"en": "p"},
        providers=[sl.DataProvider(id="P", name={"en": "p"})],
    )
    agreements = [
        sl.ProvisionAgreement(
            id="PA",
            maintainer="AG",
            version=flow.version,
            legacy_is_final=True,
            name={"en": "a"},
            dataflow=sl.Ref.to(flow),
            data_provider=providers.ref_to("P"),
        )
        for flow in flows
    ]
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        codelists=[codelist],
        data_structures=dsds,
        dataflows=flows,
        data_provider_schemes=[providers],
        provision_agreements=agreements,
    )
    return sl.migration.plan(msg, target=_FMR, policy={"fmr.version-increment": dsd_policy} if dsd_policy else None)


def test_a_dataflow_whose_dsd_moves_a_major_is_asked_and_its_agreement_follows():
    plan = _flows(None)
    (flow,) = _asked(plan, "Dataflow")
    assert flow.question.startswith("AG:DF 1.1 changes its data structure's major from the final 1.0 before it")
    assert "FMR refuses a version that moves a reference to a new major short of the next major" in flow.question
    (agreement,) = _asked(plan, "ProvisionAgreement")
    assert agreement.question.startswith("AG:PA 1.1 changes its dataflow's major from the final 1.0 before it")
    migrated = plan.apply({q.key: q.recommended for q in plan.questions if q.recommended}).message
    assert [(f.version, present(f.structure).urn.version) for f in migrated.dataflows] == [
        ("1.0.0", "1.0.0"),
        ("2.0.0", "2.0.0"),
    ]
    assert [(a.version, present(a.dataflow).urn.version) for a in migrated.provision_agreements] == [
        ("1.0.0", "1.0.0"),
        ("2.0.0", "2.0.0"),
    ]


def test_a_dataflow_is_not_asked_about_while_its_dsd_stays_in_its_major():
    """Discrimination: kept, DSD 1.1 becomes 1.1.0, in DSD 1.0's major, so DF 1.1 and PA 1.1 ask nothing."""
    plan = _flows("keep")
    assert _asked(plan, "Dataflow") == []
    assert _asked(plan, "ProvisionAgreement") == []


def _key(plan: Plan, kind: str) -> str:
    (question,) = _asked(plan, kind)
    return question.key


def test_a_flow_question_depends_on_its_structure_question_and_an_agreement_on_its_flow_question():
    """Each lists the question that can move what its versions reference."""
    plan = _flows(None)
    (flow,) = _asked(plan, "Dataflow")
    (agreement,) = _asked(plan, "ProvisionAgreement")
    assert flow.depends_on == (_key(plan, "DataStructure"),)
    assert agreement.depends_on == (flow.key,)


def test_keeping_the_dsd_in_its_major_settles_the_flow_and_agreement_questions():
    """A row answer of keep to the DSD leaves DF 1.1 in DSD 1.0's major, so nothing moves."""
    plan = _flows(None)
    flow, agreement = _key(plan, "Dataflow"), _key(plan, "ProvisionAgreement")
    answers = {_key(plan, "DataStructure"): "keep", flow: "renumber", agreement: "renumber"}
    assert plan.settled(answers) == {flow, agreement}
    applied = plan.apply(answers)
    assert [f.version for f in applied.message.dataflows] == ["1.0.0", "1.1.0"]
    assert [a.version for a in applied.message.provision_agreements] == ["1.0.0", "1.1.0"]
    assert all(flow not in fate.answers and agreement not in fate.answers for fate in applied.fates.values())
    assert plan.apply({_key(plan, "DataStructure"): "keep"}).message.dataflows[1].version == "1.1.0"


def test_keeping_the_flow_settles_only_the_agreement_question():
    """DF 1.1 kept at 1.1.0 is refused, and PA 1.1 then references it in DF 1.0's major."""
    plan = _flows(None)
    flow, agreement = _key(plan, "Dataflow"), _key(plan, "ProvisionAgreement")
    assert plan.settled({flow: "keep"}) == {agreement}
    applied = plan.apply({flow: "keep"}, partial=True)
    (kept,) = [f for f in applied.message.dataflows if f.version == "1.1.0"]
    assert applied.expected[str(kept.urn)].verdict == "refused"
    assert [a.version for a in applied.message.provision_agreements] == ["1.0.0", "1.1.0"]


def test_a_flow_question_stands_while_its_dsd_moves_a_major():
    """Discrimination: at the plan's own answers nothing is settled."""
    plan = _flows(None)
    assert plan.settled({}) == frozenset()
    assert plan.settled({q.key: "renumber" for q in plan.questions if q.rule == "fmr.version-increment"}) == frozenset()


def _metadata_flows(msd_policy: str | None) -> Plan:
    """MSD 1.1 removes an attribute of 1.0; MDF 1.1 and MPA 1.1.0 reference the 1.1 versions, the 1.0s the 1.0s.

    FMR 12.5.0 holds a metadata provision agreement to its metadataflow's
    major. The agreement is 3.0's alone, so it carries a semantic version.
    """
    # FMR 12.5.0's behaviour is recorded in GH-532.
    msds = [_msd("1.0", ("D", "String"), ("E", "String")), _msd("1.1", ("D", "String"))]
    flows = [
        sl.Metadataflow(
            id="MDF",
            maintainer="AG",
            version=msd.version,
            legacy_is_final=True,
            name={"en": "f"},
            structure=sl.Ref.to(msd),
            targets=("urn:sdmx:org.sdmx.infomodel.datastructure.Dataflow=AG:DF(*)",),
        )
        for msd in msds
    ]
    providers = sl.MetadataProviderScheme(
        id="METADATA_PROVIDERS",
        maintainer="AG",
        version="1.0",
        name={"en": "p"},
        providers=[sl.MetadataProvider(id="P", name={"en": "p"})],
    )
    agreements = [
        sl.MetadataProvisionAgreement(
            id="MPA",
            maintainer="AG",
            version=f"{flow.version}.0",
            name={"en": "a"},
            metadataflow=sl.Ref.to(flow),
            metadata_provider=providers.ref_to("P"),
        )
        for flow in flows
    ]
    msg = sl.StructureMessage(
        concept_schemes=[_CONCEPTS],
        metadata_structures=msds,
        metadataflows=flows,
        metadata_provider_schemes=[providers],
        metadata_provision_agreements=agreements,
    )
    return sl.migration.plan(msg, target=_FMR, policy={"fmr.version-increment": msd_policy} if msd_policy else None)


def test_a_metadata_agreement_whose_metadataflow_moves_a_major_is_asked_and_moved():
    plan = _metadata_flows(None)
    (agreement,) = _asked(plan, "MetadataProvisionAgreement")
    assert agreement.question.startswith("AG:MPA 1.1.0 changes its metadataflow's major from the final 1.0.0 before it")
    assert agreement.depends_on == (_key(plan, "Metadataflow"),)
    migrated = plan.apply({q.key: q.recommended for q in plan.questions if q.recommended}).message
    assert [(a.version, present(a.metadataflow).urn.version) for a in migrated.metadata_provision_agreements] == [
        ("1.0.0", "1.0.0"),
        ("2.0.0", "2.0.0"),
    ]


def test_a_metadata_agreement_is_not_asked_about_while_its_msd_stays_in_its_major():
    """Discrimination: kept, MSD 1.1 becomes 1.1.0, in MSD 1.0's major, so MDF 1.1 and MPA 1.1.0 ask nothing."""
    plan = _metadata_flows("keep")
    assert _asked(plan, "Metadataflow") == []
    assert _asked(plan, "MetadataProvisionAgreement") == []


def test_keeping_the_metadataflow_settles_the_metadata_agreement_question():
    """MDF 1.1 kept at 1.1.0 is refused, and MPA 1.1.0 then references it in MDF 1.0's major."""
    plan = _metadata_flows(None)
    flow, agreement = _key(plan, "Metadataflow"), _key(plan, "MetadataProvisionAgreement")
    assert plan.settled({flow: "keep"}) == {agreement}
    applied = plan.apply({flow: "keep"}, partial=True)
    assert [a.version for a in applied.message.metadata_provision_agreements] == ["1.0.0", "1.1.0"]
