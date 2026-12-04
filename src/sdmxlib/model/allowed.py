"""The codes a structure's Allowed data constraints leave each component (GH-491).

A data constraint narrows what a dataflow's data may hold. `allowed_codes`
applies the Allowed ones to each enumerated component of a DSD, the way the
SDMX information model combines them:

- Constraints intersect: data satisfies every Allowed constraint attached to
  the flow, its DSD and its provision agreements. An Actual constraint
  describes data held, not data allowed, and is skipped.
- Within one constraint, its included cube regions are a union, and a region
  that does not mention a component leaves that component unconstrained.
  An excluded region removes codes only when it names one component:
  excluding a combination of codes removes no single code. Included data key
  sets give each dimension the union of the keys' values; an excluded key set
  removes values only through its one-dimension keys. The IM gives a
  constraint cube regions or data key sets; one that holds both is read as
  the intersection of the two.
- A value set with ``include=False`` allows the codelist's other codes. A
  value's cascade selects the code and its descendants (``true``) or its
  descendants alone (``excluderoot``).
- A time range constrains no codes, and neither does a 2.1 MeasureDimension,
  which a concept scheme enumerates.

A component no constraint narrows is left out of the result: its whole
codelist applies.
"""

from collections.abc import Iterable, Mapping
from datetime import date, datetime, time

from sdmxlib.model.codelist import CascadeSelection, CodelistLike
from sdmxlib.model.constraint import (
    ComponentValueSet,
    ConstraintType,
    CubeRegion,
    DataConstraint,
    DataKey,
    DataKeySet,
    KeyValue,
    RegionValue,
)
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.period import period_bounds
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.registry import SupportsGetAll

type _Codes = frozenset[str]


def allowed_codes(
    structure: DataStructure | Dataflow, constraints: Iterable[DataConstraint], *, at: date | None = None
) -> dict[str, frozenset[str]]:
    """The codes *constraints* leave each enumerated component of *structure*.

    Example:
        allowed = sl.allowed_codes(flow, [constraint])
        allowed["REF_AREA"]   # frozenset({'CA', 'US'})

    Args:
        structure: The DSD, or a dataflow whose DSD resolves.
        constraints: The constraints that apply, such as those attached to
            the flow, its DSD and its provision agreements. Actual ones are
            skipped.
        at: A date or date-time: only values, value sets and data keys valid
            then count. None counts every one, whatever its validity.

    Returns:
        Each component id a constraint narrows, with the code ids left: the
        codes of its codelist or value list the constraints allow.

    Raises:
        ValueError: If a dataflow names no DSD, a constraint narrows a
            component whose codelist is not resolved, or one names values by
            ``remove_prefix``, which needs the codelist extension's prefix.
    """
    dsd = _structure_of(structure)
    enumerations = _Enumerations(dsd)
    moment = _moment(at)
    narrowed: dict[str, _Codes] = {}
    for constraint in constraints:
        if constraint.constraint_type is not ConstraintType.ALLOWED:
            continue
        for component_id, codes in _constraint(constraint, enumerations, moment).items():
            narrowed[component_id] = narrowed[component_id] & codes if component_id in narrowed else codes
    return narrowed


def attached_constraints(registry: SupportsGetAll, dataflow: Dataflow) -> list[DataConstraint]:
    """The Allowed constraints *registry* holds attached to *dataflow*, its DSD or a provision agreement for it.

    A reference counts when it names the artefact's URN exactly.
    """
    flow = str(artefact_urn(dataflow))
    dsd = str(dataflow.structure.urn) if dataflow.structure is not None else None
    agreements = {
        str(artefact_urn(agreement))
        for agreement in registry.get_all(ProvisionAgreement)
        if agreement.dataflow is not None and str(agreement.dataflow.urn) == flow
    }
    found = []
    for constraint in registry.get_all(DataConstraint):
        if constraint.constraint_type is not ConstraintType.ALLOWED:
            continue
        attachment = constraint.attachment
        names = {
            *(str(ref.urn) for ref in attachment.dataflows),
            *(str(ref.urn) for ref in attachment.data_structures),
            *(str(ref.urn) for ref in attachment.provision_agreements),
        }
        if flow in names or dsd in names or names & agreements:
            found.append(constraint)
    return found


def _structure_of(structure: DataStructure | Dataflow) -> DataStructure:
    if isinstance(structure, DataStructure):
        return structure
    if structure.structure is None:
        msg = f"{artefact_urn(structure)} names no data structure, so no constraint can be applied to it"
        raise ValueError(msg)
    return structure.structure()


class _Enumerations:
    """Each enumerated component's codes and hierarchy, read once and only when a constraint names it."""

    def __init__(self, dsd: DataStructure) -> None:
        self._components = {
            component.id: component
            for component in (*dsd.dimensions, *dsd.attributes, *dsd.measures)
            if component.is_enumerated
        }
        self._codes: dict[str, _Codes] = {}
        self._narrower: dict[str, Mapping[str, tuple[str, ...]]] = {}

    def __contains__(self, component_id: str) -> bool:
        return component_id in self._components

    def codes(self, component_id: str) -> _Codes:
        """Every code id of the component's codelist or value list."""
        if component_id not in self._codes:
            ids = self._components[component_id].code_ids()
            if ids is None:
                msg = f"{component_id}: its codelist is not resolved, so a constraint on it cannot be applied"
                raise ValueError(msg)
            self._codes[component_id] = frozenset(ids)
        return self._codes[component_id]

    def selected(self, component_id: str, values: Iterable[RegionValue]) -> _Codes:
        """The codes *values* select, each cascade expanded."""
        chosen: set[str] = set()
        for value in values:
            if value.cascade is not CascadeSelection.EXCLUDE_ROOT:
                chosen.add(value.value)
            if value.cascade is not CascadeSelection.SELF_ONLY:
                chosen.update(self._descendants(component_id, value.value))
        return frozenset(chosen)

    def _descendants(self, component_id: str, code_id: str) -> set[str]:
        if component_id not in self._narrower:
            codelist = self._components[component_id].resolved_enumeration
            self._narrower[component_id] = codelist.narrower_map() if isinstance(codelist, CodelistLike) else {}
        narrower = self._narrower[component_id]
        found: set[str] = set()
        pending = list(narrower.get(code_id, ()))
        while pending:
            child = pending.pop()
            if child not in found:
                found.add(child)
                pending.extend(narrower.get(child, ()))
        return found


def _constraint(constraint: DataConstraint, enumerations: _Enumerations, moment: datetime | None) -> dict[str, _Codes]:
    """What one constraint leaves each component it narrows."""
    narrowed = _regions(constraint.regions, enumerations, moment)
    for component_id, codes in _key_sets(constraint.data_key_sets, enumerations, moment).items():
        narrowed[component_id] = narrowed[component_id] & codes if component_id in narrowed else codes
    return narrowed


def _regions(regions: Iterable[CubeRegion], enumerations: _Enumerations, moment: datetime | None) -> dict[str, _Codes]:
    included = [region for region in regions if region.include]
    excluded = [region for region in regions if not region.include]
    narrowed: dict[str, _Codes] = {}
    if included:
        selections = [_region(region, enumerations, moment) for region in included]
        for component_id in set.intersection(*(set(selection) for selection in selections)):
            narrowed[component_id] = frozenset().union(*(selection[component_id] for selection in selections))
    for region in excluded:
        if len(region.keys) + len(region.components) != 1:
            continue
        for component_id, codes in _region(region, enumerations, moment).items():
            narrowed[component_id] = narrowed.get(component_id, enumerations.codes(component_id)) - codes
    return narrowed


def _region(region: CubeRegion, enumerations: _Enumerations, moment: datetime | None) -> dict[str, _Codes]:
    """The codes a cube region selects for each enumerated component it names, as an included region reads."""
    selection: dict[str, _Codes] = {}
    sets: list[tuple[str, KeyValue | ComponentValueSet]] = [
        *((key.dimension_id, key) for key in region.keys),
        *((component.component_id, component) for component in region.components),
    ]
    for component_id, value_set in sets:
        if component_id not in enumerations or value_set.time_range is not None:
            continue
        if isinstance(value_set, KeyValue) and not _valid(value_set.valid_from, value_set.valid_to, moment):
            continue
        if value_set.remove_prefix:
            msg = (
                f"{component_id}: a value set names its values without the codelist extension's prefix "
                "(remove_prefix), which allowed_codes does not read"
            )
            raise ValueError(msg)
        values = [value for value in value_set.values if _valid(value.valid_from, value.valid_to, moment)]
        listed = enumerations.selected(component_id, values) & enumerations.codes(component_id)
        codes = listed if value_set.include else enumerations.codes(component_id) - listed
        selection[component_id] = selection[component_id] & codes if component_id in selection else codes
    return selection


def _key_sets(sets: Iterable[DataKeySet], enumerations: _Enumerations, moment: datetime | None) -> dict[str, _Codes]:
    included = [(key_set, key) for key_set in sets if key_set.is_included for key in key_set.keys]
    excluded = [key for key_set in sets if not key_set.is_included for key in key_set.keys]
    narrowed: dict[str, _Codes] = {}
    if included:
        keys = [dict(key.values) for _, key in included if _valid_key(key, moment)]
        named = set.intersection(*(set(dict(key.values)) for _, key in included))
        for component_id in (c for c in named if c in enumerations):
            codes = frozenset(key[component_id] for key in keys)
            narrowed[component_id] = codes & enumerations.codes(component_id)
    for key in excluded:
        if len(key.values) != 1 or not _valid_key(key, moment):
            continue
        ((component_id, value),) = key.values
        if component_id in enumerations:
            narrowed[component_id] = narrowed.get(component_id, enumerations.codes(component_id)) - {value}
    return narrowed


def _valid_key(key: DataKey, moment: datetime | None) -> bool:
    return _valid(key.valid_from, key.valid_to, moment)


def _moment(at: date | None) -> datetime | None:
    if at is None:
        return None
    if isinstance(at, datetime):
        return at.replace(tzinfo=None)
    return datetime.combine(at, time())


def _valid(valid_from: str | None, valid_to: str | None, moment: datetime | None) -> bool:
    """Whether *moment* falls within the validity, or True when there is no moment or a bound does not read."""
    if moment is None:
        return True
    start = _extent(valid_from, first=True) if valid_from is not None else None
    end = _extent(valid_to, first=False) if valid_to is not None else None
    return (start is None or start <= moment) and (end is None or moment <= end)


def _extent(period: str, *, first: bool) -> datetime | None:
    """The first or last second of *period*, a time period or a date-time; None when it does not read."""
    bounds = period_bounds(period)
    if bounds is not None:
        return datetime.fromisoformat(bounds[0] if first else bounds[1])
    try:
        return datetime.fromisoformat(period).replace(tzinfo=None)
    except ValueError:
        return None
