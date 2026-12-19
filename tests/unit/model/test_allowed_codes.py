"""`sl.allowed_codes` and the registries' `allowed_codes`: the codes Allowed constraints leave."""

from collections.abc import Iterator
from datetime import date

import pytest

import sdmxlib as sl
from sdmxlib.model.codelist import CascadeSelection
from sdmxlib.model.constraint import (
    ComponentValueSet,
    ConstraintAttachment,
    ConstraintType,
    CubeRegion,
    DataConstraint,
    DataKey,
    DataKeySet,
    KeyValue,
    RegionValue,
    TimeBound,
    TimeRange,
)
from sdmxlib.model.in_memory_registry import InMemoryRegistry
from sdmxlib.model.ref import SupportsUrn
from tests.support.factories import concept_ref

pytestmark = pytest.mark.unit

_NAME = {"en": "n"}


def _codelist(id_: str, codes: dict[str, str | None]) -> sl.Codelist:
    """A codelist of *codes*, each id with its parent."""
    return sl.Codelist(
        id=id_,
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        codes=[sl.Code(id=code, name=_NAME, parent_id=parent) for code, parent in codes.items()],
    )


_GEO = _codelist("CL_GEO", {"CA": None, "ON": "CA", "TOR": "ON", "QC": "CA", "US": None})
_FREQ = _codelist("CL_FREQ", {"A": None, "Q": None, "M": None})
_STATUS = _codelist("CL_STATUS", {"F": None, "P": None, "E": None})


def _dsd() -> sl.DataStructure:
    return sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        dimensions=[
            sl.Dimension(id="REF_AREA", concept=concept_ref("REF_AREA"), local_representation=sl.Ref.to(_GEO)),
            sl.Dimension(id="FREQ", concept=concept_ref("FREQ"), local_representation=sl.Ref.to(_FREQ)),
        ],
        attributes=[
            sl.Attribute(
                id="STATUS",
                concept=concept_ref("STATUS"),
                local_representation=sl.Ref.to(_STATUS),
                attachment=sl.AttachmentLevel.DATASET,
            )
        ],
    )


def _constraint(
    *regions: CubeRegion,
    key_sets: tuple[DataKeySet, ...] = (),
    kind: ConstraintType = ConstraintType.ALLOWED,
    id_: str = "DC",
    attachment: ConstraintAttachment | None = None,
) -> DataConstraint:
    return DataConstraint(
        id=id_,
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        constraint_type=kind,
        regions=regions,
        data_key_sets=key_sets,
        attachment=attachment or ConstraintAttachment(),
    )


def _region(*keys: KeyValue, include: bool = True, components: tuple[ComponentValueSet, ...] = ()) -> CubeRegion:
    return CubeRegion(include=include, keys=keys, components=components)


def _allowed(*constraints: DataConstraint, at: date | None = None) -> dict[str, frozenset[str]]:
    return sl.allowed_codes(_dsd(), constraints, at=at)


def test_an_included_region_leaves_its_listed_codes_and_only_the_ones_the_codelist_holds():
    assert _allowed(_constraint(_region(KeyValue(dimension_id="REF_AREA", values=["CA", "US", "XX"])))) == {
        "REF_AREA": frozenset({"CA", "US"})
    }


def test_a_component_no_constraint_mentions_is_left_out():
    assert "FREQ" not in _allowed(_constraint(_region(KeyValue(dimension_id="REF_AREA", values=["CA"]))))


def test_included_regions_are_a_union_and_one_that_omits_a_component_frees_it():
    both = _constraint(
        _region(KeyValue(dimension_id="REF_AREA", values=["CA"]), KeyValue(dimension_id="FREQ", values=["A"])),
        _region(KeyValue(dimension_id="REF_AREA", values=["US"])),
    )
    assert _allowed(both) == {"REF_AREA": frozenset({"CA", "US"})}


def test_an_excluded_value_set_leaves_the_other_codes():
    region = _region(KeyValue(dimension_id="FREQ", values=["M"], include=False))
    assert _allowed(_constraint(region)) == {"FREQ": frozenset({"A", "Q"})}


@pytest.mark.parametrize(
    ("cascade", "codes"),
    [
        (CascadeSelection.SELF_ONLY, {"CA"}),
        (CascadeSelection.INCLUDE_DESCENDANTS, {"CA", "ON", "TOR", "QC"}),
        (CascadeSelection.EXCLUDE_ROOT, {"ON", "TOR", "QC"}),
    ],
)
def test_a_cascade_selects_the_descendants(cascade: CascadeSelection, codes: set[str]):
    value = RegionValue(value="CA", cascade=cascade)
    assert _allowed(_constraint(_region(KeyValue(dimension_id="REF_AREA", values=[value])))) == {
        "REF_AREA": frozenset(codes)
    }


def test_an_excluded_region_on_one_component_removes_its_codes_and_one_on_several_removes_none():
    one = _region(KeyValue(dimension_id="REF_AREA", values=["US"]), include=False)
    several = _region(
        KeyValue(dimension_id="REF_AREA", values=["CA"]), KeyValue(dimension_id="FREQ", values=["A"]), include=False
    )
    assert _allowed(_constraint(one)) == {"REF_AREA": frozenset({"CA", "ON", "TOR", "QC"})}
    assert _allowed(_constraint(several)) == {}


def test_constraints_intersect_and_an_actual_one_is_skipped():
    first = _constraint(_region(KeyValue(dimension_id="REF_AREA", values=["CA", "US"])), id_="ONE")
    second = _constraint(_region(KeyValue(dimension_id="REF_AREA", values=["US", "QC"])), id_="TWO")
    actual = _constraint(_region(KeyValue(dimension_id="REF_AREA", values=["QC"])), kind=ConstraintType.ACTUAL)
    assert _allowed(first, second, actual) == {"REF_AREA": frozenset({"US"})}


def test_included_keys_give_each_dimension_every_key_names_the_union_of_their_values():
    keys = DataKeySet(
        is_included=True,
        keys=[
            DataKey(values=[("REF_AREA", "CA"), ("FREQ", "A")]),
            DataKey(values=[("REF_AREA", "US")]),
        ],
    )
    assert _allowed(_constraint(key_sets=(keys,))) == {"REF_AREA": frozenset({"CA", "US"})}


def test_an_excluded_one_dimension_key_removes_its_value_and_a_key_on_several_removes_none():
    excluded = DataKeySet(
        is_included=False,
        keys=[DataKey(values=[("REF_AREA", "CA")]), DataKey(values=[("REF_AREA", "US"), ("FREQ", "A")])],
    )
    assert _allowed(_constraint(key_sets=(excluded,))) == {"REF_AREA": frozenset({"ON", "TOR", "QC", "US"})}


def test_a_key_set_constraint_and_a_region_constraint_intersect():
    keys = _constraint(key_sets=(DataKeySet(keys=[DataKey(values=[("REF_AREA", "CA")])]),), id_="KEYS")
    region = _constraint(_region(KeyValue(dimension_id="REF_AREA", values=["CA", "US"])), id_="REGION")
    assert _allowed(keys, region) == {"REF_AREA": frozenset({"CA"})}


def test_an_attributes_values_are_narrowed_too():
    region = _region(components=(ComponentValueSet(component_id="STATUS", values=["F", "P"]),))
    assert _allowed(_constraint(region)) == {"STATUS": frozenset({"F", "P"})}


def test_a_time_range_narrows_no_codes():
    window = TimeRange(start=TimeBound(period="2020-01-01"))
    assert _allowed(_constraint(_region(KeyValue(dimension_id="FREQ", time_range=window)))) == {}


def test_at_counts_only_the_values_valid_then():
    values = [RegionValue(value="CA", valid_to="2019-12-31"), RegionValue(value="US", valid_from="2020-01-01")]
    constraint = _constraint(_region(KeyValue(dimension_id="REF_AREA", values=values)))
    assert _allowed(constraint) == {"REF_AREA": frozenset({"CA", "US"})}
    assert _allowed(constraint, at=date(2019, 6, 1)) == {"REF_AREA": frozenset({"CA"})}
    assert _allowed(constraint, at=date(2021, 6, 1)) == {"REF_AREA": frozenset({"US"})}


def test_a_dataflow_is_read_through_its_dsd():
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(_dsd()))
    constraint = _constraint(_region(KeyValue(dimension_id="FREQ", values=["A"])))
    assert sl.allowed_codes(flow, [constraint]) == {"FREQ": frozenset({"A"})}


def test_an_unresolved_codelist_or_remove_prefix_is_refused():
    unresolved = sl.DataStructure(
        id="DSD",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        dimensions=[
            sl.Dimension(
                id="FREQ",
                concept=concept_ref("FREQ"),
                local_representation=sl.Ref[sl.Codelist].unresolved(sl.Codelist.urn_for(agency="AG", id="CL_FREQ")),
            )
        ],
    )
    constraint = _constraint(_region(KeyValue(dimension_id="FREQ", values=["A"])))
    with pytest.raises(ValueError, match="not resolved"):
        sl.allowed_codes(unresolved, [constraint])
    prefixed = _constraint(_region(KeyValue(dimension_id="FREQ", values=["A"], remove_prefix=True)))
    with pytest.raises(ValueError, match="remove_prefix"):
        _allowed(prefixed)


def _attached(id_: str, codes: list[str], attachment: ConstraintAttachment) -> DataConstraint:
    return _constraint(_region(KeyValue(dimension_id="REF_AREA", values=codes)), id_=id_, attachment=attachment)


def _artefacts() -> tuple[sl.Dataflow, list[SupportsUrn]]:
    """A flow, its DSD and a provision agreement, each with an Allowed constraint, and two that do not apply.

    Each of the three leaves out a code the other two allow, so the answer,
    CA and US, holds only when all three apply; the constraint on another
    flow and the Actual one would each narrow it to one code.
    """
    dsd = _dsd()
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(dsd))
    other = sl.Dataflow(id="OTHER", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(dsd))
    agreement = sl.ProvisionAgreement(id="PA", maintainer="AG", version="1.0.0", name=_NAME, dataflow=sl.Ref.to(flow))
    constraints = [
        _attached("ON_FLOW", ["CA", "US", "ON", "TOR"], ConstraintAttachment(dataflows=[sl.Ref.to(flow)])),
        _attached("ON_DSD", ["CA", "US", "QC", "TOR"], ConstraintAttachment(data_structures=[sl.Ref.to(dsd)])),
        _attached("ON_PA", ["CA", "US", "QC", "ON"], ConstraintAttachment(provision_agreements=[sl.Ref.to(agreement)])),
        _attached("ON_OTHER", ["CA"], ConstraintAttachment(dataflows=[sl.Ref.to(other)])),
        _constraint(
            _region(KeyValue(dimension_id="REF_AREA", values=["US"])),
            id_="ACTUAL",
            kind=ConstraintType.ACTUAL,
            attachment=ConstraintAttachment(dataflows=[sl.Ref.to(flow)]),
        ),
    ]
    return flow, [_GEO, _FREQ, _STATUS, dsd, flow, other, agreement, *constraints]


def test_an_in_memory_registry_applies_the_constraints_on_the_flow_its_dsd_and_its_agreements():
    flow, artefacts = _artefacts()
    reg = InMemoryRegistry()
    reg.add_all(artefacts)
    assert reg.allowed_codes(flow) == {"REF_AREA": frozenset({"CA", "US"})}


@pytest.fixture
def local() -> Iterator[sl.LocalRegistry]:
    with sl.LocalRegistry(":memory:") as registry:
        yield registry


def test_a_local_registry_answers_as_the_in_memory_one(local: sl.LocalRegistry):
    flow, artefacts = _artefacts()
    local.add_all(artefacts)
    held = local.get(sl.Dataflow.parse_urn(str(flow.urn)))
    assert isinstance(held, sl.Dataflow)
    assert local.allowed_codes(held) == {"REF_AREA": frozenset({"CA", "US"})}


def test_a_local_registry_expands_a_cascade_through_its_stored_codelist(local: sl.LocalRegistry):
    dsd = _dsd()
    flow = sl.Dataflow(id="DF", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(dsd))
    value = RegionValue(value="ON", cascade=CascadeSelection.INCLUDE_DESCENDANTS)
    constraint = _constraint(
        _region(KeyValue(dimension_id="REF_AREA", values=[value])),
        attachment=ConstraintAttachment(dataflows=[sl.Ref.to(flow)]),
    )
    local.add_all([_GEO, _FREQ, _STATUS, dsd, flow, constraint])
    held = local.get(sl.Dataflow.parse_urn(str(flow.urn)))
    assert isinstance(held, sl.Dataflow)
    assert local.allowed_codes(held) == {"REF_AREA": frozenset({"ON", "TOR"})}
