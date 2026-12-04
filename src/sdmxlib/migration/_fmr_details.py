"""The FMR rules for structural details FMR 12.5.0 drops or reshapes (GH-452).

Recorded by the FMR oracle's ``3.0-maximal`` load
(`tests/integration/fmr/12.5.0/3.0-maximal/`), where each detail appears
once and FMR drops it whole or reshapes it one way. All are changes, no
edit: nothing sent in another form keeps them.

- **fmr.optional-dimensions** (change, no edit): FMR drops an attribute
  relationship's optional dimensions, a DSD attribute's and a metadata
  attribute usage's.
- **fmr.hierarchy-level** (change, no edit): FMR drops a hierarchical code's
  level.
- **fmr.frequency-format-mapping** (change, no edit): FMR drops a structure
  map's frequency format mappings.
- **fmr.fixed-value-map-values** (change, no edit): FMR joins a fixed value
  map's several values into one, ``Y`` and ``Z`` as ``Y,Z``.
- **fmr.fixed-value-map-annotation** (change, no edit): FMR moves a fixed
  value map's annotations onto its structure map.
- **fmr.attribute-list-annotations** (change, no edit): FMR drops an MSD
  attribute list's annotations.
"""

from collections.abc import Iterator

from sdmxlib.migration._types import Change, RuleEntry, registry_change
from sdmxlib.migration._walk import fields
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.hierarchy import Hierarchy, Level
from sdmxlib.model.mapping import StructureMap
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadatastructure import MetadataStructure
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

#: Where the structural details were recorded.
_EVIDENCE = "tests/integration/fmr/12.5.0/3.0-maximal/"

#: The structural-detail rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    registry_change(
        "fmr.optional-dimensions",
        "Optional dimensions dropped",
        "FMR drops the optional dimensions of an attribute's relationship.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.hierarchy-level",
        "Hierarchy level dropped",
        "FMR drops the level of a code in a hierarchy.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.frequency-format-mapping",
        "Frequency format mappings dropped",
        "FMR drops a structure map's frequency format mappings.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.fixed-value-map-values",
        "Fixed value map values joined",
        "FMR joins the values of a fixed value map into one, Y and Z as Y,Z.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.fixed-value-map-annotation",
        "Fixed value map annotations moved",
        "FMR moves a fixed value map's annotations onto its structure map.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.attribute-list-annotations",
        "Attribute list annotations dropped",
        "FMR drops the annotations of a metadata structure's attribute list.",
        _EVIDENCE,
    ),
)


def findings(msg: StructureMessage) -> Iterator[Change]:
    """Every structural-detail finding for *msg*."""
    for artefact in msg.all_artefacts():
        urn = SdmxUrn.parse(str(artefact_urn(artefact)))
        if isinstance(artefact, DataStructure):
            yield from _optional_dimensions(urn, artefact)
        elif isinstance(artefact, Hierarchy):
            for path, name, value in fields(artefact, ""):
                if name == "level" and isinstance(value, Level):
                    yield _change(urn, "fmr.hierarchy-level", f"{path}.{name}".removeprefix("."), _LEVEL)
        elif isinstance(artefact, StructureMap):
            yield from _structure_map(urn, artefact)
        elif isinstance(artefact, MetadataStructure) and len(artefact.attribute_list_annotations):
            yield _change(urn, "fmr.attribute-list-annotations", "attribute_list_annotations", _LIST_ANNOTATIONS)


_LEVEL = "FMR drops a hierarchical code's level"
_LIST_ANNOTATIONS = "FMR drops an MSD attribute list's annotations"


def _optional_dimensions(urn: SdmxUrn[object], dsd: DataStructure) -> Iterator[Change]:
    usages = [("attributes", a.id, a.optional_dimensions) for a in dsd.attributes]
    usages += [("metadata_attributes", a.id, a.optional_dimensions) for a in dsd.metadata_attributes]
    for field, id_, optional in usages:
        if optional:
            path = f"{field}[{id_}].optional_dimensions"
            yield _change(
                urn, "fmr.optional-dimensions", path, "FMR drops an attribute relationship's optional dimensions"
            )


def _structure_map(urn: SdmxUrn[object], structure_map: StructureMap) -> Iterator[Change]:
    if structure_map.frequency_format_mappings:
        reason = "FMR drops a structure map's frequency format mappings"
        yield _change(urn, "fmr.frequency-format-mapping", "frequency_format_mappings", reason)
    moved = False
    for index, fixed in enumerate(structure_map.fixed_value_maps):
        if len(fixed.values) > 1:
            reason = "FMR joins a fixed value map's values into one, separated by commas"
            yield _change(urn, "fmr.fixed-value-map-values", f"fixed_value_maps[{index}].values", reason)
        if len(fixed.annotations):
            moved = True
            reason = "FMR moves a fixed value map's annotations onto its structure map"
            yield _change(urn, "fmr.fixed-value-map-annotation", f"fixed_value_maps[{index}].annotations", reason)
    if moved:
        reason = "FMR adds the fixed value maps' annotations to the structure map's"
        yield _change(urn, "fmr.fixed-value-map-annotation", "annotations", reason)


def _change(urn: SdmxUrn[object], rule: str, path: str, reason: str) -> Change:
    return Change(rule=rule, urn=str(urn), path=path, before=None, after=None, reason=reason, edits=())
