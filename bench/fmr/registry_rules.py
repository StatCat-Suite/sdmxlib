"""Record the registry rules FMR enforces beyond the XSD, for the migration's FMR target (GH-407).

Loading a .Stat space into FMR 12.5.0 (GH-399) showed four behaviours the
oracle's documents do not exercise. Each is recorded here against a small
message of its own, so the replay test (`test_fmr_registry_rules.py`) and the
migration's FMR rules rest on what FMR did rather than on a note:

- an `Actual` DataConstraint is refused;
- a later final version that removes codes from the one before is refused
  short of the next major and accepted at it or past it, and one that only
  adds codes is accepted;
- an attribute's related dimensions come back in the DSD's order;
- a metadata attribute's ``isMultiLingual="false"`` comes back true;
- a code whose parent is not an NCName (``1``, ``_T``) is accepted in
  SDMX-ML 3.0.0, which the XSD forbids, and served back with its parent;
- a facet-only representation on an attribute or a concept, and an
  observation attribute, served back (GH-442), and each text format sent
  multilingual as well (GH-447), a metadata attribute's occurrence bounds
  (GH-443), and a component's and a concept's (GH-452);
- a maintainable id with lower-case letters, and a second one differing from
  it only by case (GH-426).

Writes ``<version>/registry-rules/`` beside the oracle's recordings: each
document sent, FMR's outcome for it, and what FMR then serves.
"""

import json
from collections.abc import Collection
from pathlib import Path

from bench.fmr import documents
from bench.fmr.record import FORMATS, RECORDINGS, Fmr, outcome
from sdmxlib.formats import to_xml
from sdmxlib.migration import Target
from sdmxlib.model.codelist import Code, Codelist
from sdmxlib.model.concept import Concept, ConceptScheme
from sdmxlib.model.constraint import ConstraintAttachment, CubeRegion, DataConstraint, KeyValue
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import AttachmentLevel, Attribute, DataStructure, Dimension, Measure, TimeDimension
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.ref import Ref
from sdmxlib.model.representation import Facet
from sdmxlib.model.validation import Deviation

_AGENCY = "AG"
#: The target the documents are written for, as a migration loads them.
_TARGET = Target.fmr("12.5.0")


def base() -> StructureMessage:
    """A DSD whose attribute relates to its dimensions out of order, its flow, and an MSD with a monolingual facet."""
    concepts = ConceptScheme(
        id="CS",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "concepts"},
        concepts=[Concept(id=c, name={"en": c}) for c in ("D1", "D2", "A1", "OBS", "MA")],
    )
    codes = Codelist(
        id="CL",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "codes"},
        codes=[Code(id=c, name={"en": c}) for c in "XY"],
    )
    dsd = DataStructure(
        id="DSD",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "dsd"},
        dimensions=[Dimension(id=d, concept=concepts.ref_to(d), representation=Ref.to(codes)) for d in ("D1", "D2")],
        attributes=[
            Attribute(
                id="A1",
                concept=concepts.ref_to("A1"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D2", "D1"],
            )
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), representation=Facet(type="Double"))],
    )
    flow = Dataflow(id="DF", maintainer=_AGENCY, version="1.0.0", name={"en": "flow"}, structure=Ref.to(dsd))
    msd = MetadataStructure(
        id="MSD",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "msd"},
        attributes=[
            MetadataAttribute(
                id="MA", concept=concepts.ref_to("MA"), representation=Facet(type="String", is_multilingual=False)
            )
        ],
    )
    return StructureMessage(
        concept_schemes=[concepts],
        codelists=[codes],
        data_structures=[dsd],
        dataflows=[flow],
        metadata_structures=[msd],
    )


def actual(base: StructureMessage) -> StructureMessage:
    """An Actual constraint on the base's flow."""
    (flow,) = base.dataflows
    constraint = DataConstraint(
        id="CC_ACTUAL",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "actual"},
        constraint_type="Actual",
        attachment=ConstraintAttachment(dataflows=[Ref.to(flow)]),
        regions=[CubeRegion(keys=[KeyValue(dimension_id="D1", values=["X"])])],
    )
    return StructureMessage(constraints=[constraint])


def _codelist(version: str, codes: str, id_: str = "CL_V") -> StructureMessage:
    return StructureMessage(
        codelists=[
            Codelist(
                id=id_,
                maintainer=_AGENCY,
                version=version,
                name={"en": "versioned"},
                codes=[Code(id=c, name={"en": c}) for c in codes],
            )
        ]
    )


def _read_back() -> StructureMessage:
    """What fdi-design's DSDs hold that FMR serves back changed (GH-442).

    An observation attribute (2.1's PrimaryMeasure relationship) and a series
    one, each with a facet-only representation, one the bare String type
    and one with a length; concepts with the same two core representations;
    and a dimension with a facet and a time dimension, so every text format
    a DSD carries is served back once.
    """
    concepts = ConceptScheme(
        id="CS_RB",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "read back"},
        concepts=[
            Concept(id="D1", name={"en": "D1"}),
            Concept(id="D2", name={"en": "D2"}),
            Concept(id="TIME_PERIOD", name={"en": "TIME_PERIOD"}),
            Concept(id="OBS", name={"en": "OBS"}),
            Concept(id="A_STR", name={"en": "A_STR"}, core_representation=Facet(type="String")),
            Concept(id="A_LEN", name={"en": "A_LEN"}, core_representation=Facet(type="String", max_length=10)),
        ],
    )
    codes = Codelist(
        id="CL_RB", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_RB",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "read back"},
        dimensions=[
            Dimension(id="D1", concept=concepts.ref_to("D1"), representation=Ref.to(codes)),
            Dimension(id="D2", concept=concepts.ref_to("D2"), representation=Facet(type="String", max_length=4)),
        ],
        time_dimension=TimeDimension(concept=concepts.ref_to("TIME_PERIOD")),
        attributes=[
            Attribute(
                id="A_STR",
                concept=concepts.ref_to("A_STR"),
                attachment=AttachmentLevel.OBSERVATION,
                representation=Facet(type="String"),
            ),
            Attribute(
                id="A_LEN",
                concept=concepts.ref_to("A_LEN"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                representation=Facet(type="String", max_length=10),
            ),
        ],
        measures=[Measure(id="OBS", concept=concepts.ref_to("OBS"), representation=Facet(type="Double"))],
    )
    return StructureMessage(concept_schemes=[concepts], codelists=[codes], data_structures=[dsd])


def _multilingual() -> StructureMessage:
    """Each text format `_read_back` sends monolingual, sent multilingual (GH-447).

    A multilingual `Facet` writes no ``isMultiLingual``, the 3.0 default, so
    each place that can carry the flag (an attribute, a measure, a metadata
    attribute and a concept's core representation) gets a bare String and a
    String with a length.
    """
    multilingual = Facet(type="String", is_multilingual=True)
    with_length = Facet(type="String", max_length=10, is_multilingual=True)
    ids = ("D1", "OBS", "M_STR", "M_LEN", "N_STR", "N_LEN")
    concepts = ConceptScheme(
        id="CS_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        concepts=[
            Concept(
                id=c,
                name={"en": c},
                core_representation={"M_STR": multilingual, "M_LEN": with_length}.get(c),
            )
            for c in ids
        ],
    )
    codes = Codelist(
        id="CL_ML", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), representation=Ref.to(codes))],
        attributes=[
            Attribute(
                id=a,
                concept=concepts.ref_to(a),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                representation=representation,
            )
            for a, representation in (("M_STR", multilingual), ("M_LEN", with_length))
        ],
        measures=[
            Measure(id="OBS", concept=concepts.ref_to("OBS"), representation=Facet(type="Double")),
            Measure(id="N_STR", concept=concepts.ref_to("N_STR"), representation=multilingual),
            Measure(id="N_LEN", concept=concepts.ref_to("N_LEN"), representation=with_length),
        ],
    )
    msd = MetadataStructure(
        id="MSD_ML",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "multilingual"},
        attributes=[
            MetadataAttribute(id=a, concept=concepts.ref_to(a), representation=representation)
            for a, representation in (("M_STR", multilingual), ("M_LEN", with_length))
        ],
    )
    return StructureMessage(
        concept_schemes=[concepts], codelists=[codes], data_structures=[dsd], metadata_structures=[msd]
    )


#: The occurrence bounds `_occurrences` sends, as (min, max); None is unbounded.
OCCURRENCES: tuple[tuple[int, int | None], ...] = ((0, 1), (1, 1), (0, 3), (2, 5), (0, None), (1, None))


def _occurrences(suffix: str = "OCC") -> StructureMessage:
    """Metadata attributes at each of `OCCURRENCES`, with a representation and without one (GH-443).

    The representation, a String with a length, is one FMR serves as sent
    (GH-447). Each attribute is named for its bounds and whether it has one:
    ``R0_1`` is ``0..1`` with a representation, ``N0_U`` ``0..unbounded``
    without. The artefacts are ``CS_<suffix>`` and ``MSD_<suffix>``.
    """
    cases = [
        (f"{kind}{low}_{'U' if high is None else high}", kind == "R", low, high)
        for kind in ("R", "N")
        for low, high in OCCURRENCES
    ]
    concepts = ConceptScheme(
        id=f"CS_{suffix}",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "occurrences"},
        concepts=[Concept(id=id_, name={"en": id_}) for id_, *_ in cases],
    )
    with_length = Facet(type="String", max_length=10)
    attributes = [
        MetadataAttribute(
            id=id_,
            concept=concepts.ref_to(id_),
            representation=with_length if represented else None,
            min_occurs=low,
            max_occurs=high,
        )
        for id_, represented, low, high in cases
    ]
    msd = MetadataStructure(
        id=f"MSD_{suffix}", maintainer=_AGENCY, version="1.0.0", name={"en": "occurrences"}, attributes=attributes
    )
    return StructureMessage(concept_schemes=[concepts], metadata_structures=[msd])


def _component_occurrences() -> StructureMessage:
    """DSD attributes, measures and concepts at each of `OCCURRENCES` (GH-452).

    A component's bounds sit on its representation, so each has one: an
    attribute a String with a length (``F``) or a codelist (``E``), a measure
    a Double, a concept a String with a length. Each is named for its kind
    and bounds: ``AF0_1`` is a text-format attribute at ``0..1``, ``M1_U`` a
    measure at ``1..unbounded``.
    """
    bounds = [(f"{low}_{'U' if high is None else high}", low, high) for low, high in OCCURRENCES]
    ids = [f"{kind}{name}" for kind in ("AF", "AE", "M", "C") for name, _, _ in bounds]
    with_length = Facet(type="String", max_length=10)
    concepts = ConceptScheme(
        id="CS_COMP",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "component occurrences"},
        concepts=[
            Concept(id="D1", name={"en": "D1"}),
            *(
                Concept(
                    id=id_,
                    name={"en": id_},
                    core_representation=with_length if id_.startswith("C") else None,
                    min_occurs=low if id_.startswith("C") else 1,
                    max_occurs=high if id_.startswith("C") else 1,
                )
                for id_, (_, low, high) in zip(ids, bounds * 4, strict=True)
            ),
        ],
    )
    codes = Codelist(
        id="CL_COMP", maintainer=_AGENCY, version="1.0.0", name={"en": "codes"}, codes=[Code(id="X", name={"en": "X"})]
    )
    dsd = DataStructure(
        id="DSD_COMP",
        maintainer=_AGENCY,
        version="1.0.0",
        name={"en": "component occurrences"},
        dimensions=[Dimension(id="D1", concept=concepts.ref_to("D1"), representation=Ref.to(codes))],
        attributes=[
            Attribute(
                id=f"{kind}{name}",
                concept=concepts.ref_to(f"{kind}{name}"),
                attachment=AttachmentLevel.SERIES,
                related_dimensions=["D1"],
                representation=with_length if kind == "AF" else Ref.to(codes),
                min_occurs=low,
                max_occurs=high,
            )
            for kind in ("AF", "AE")
            for name, low, high in bounds
        ],
        measures=[
            Measure(
                id=f"M{name}",
                concept=concepts.ref_to(f"M{name}"),
                representation=Facet(type="Double"),
                min_occurs=low,
                max_occurs=high,
            )
            for name, low, high in bounds
        ],
    )
    return StructureMessage(concept_schemes=[concepts], codelists=[codes], data_structures=[dsd])


def _parented() -> StructureMessage:
    """Codes whose parents are not NCNames, `1` and SDMX's `_T`, which the 3.0.0 XSD cannot name (GH-398)."""
    codes = [
        Code(id="_T", name={"en": "total"}),
        Code(id="1", name={"en": "one"}, parent_id="_T"),
        Code(id="2", name={"en": "two"}, parent_id="1"),
    ]
    return StructureMessage(
        codelists=[Codelist(id="CL_P", maintainer=_AGENCY, version="1.0.0", name={"en": "parents"}, codes=codes)]
    )


def _sent(msg: StructureMessage, *, validate: bool = True, allow: Collection[Deviation] = frozenset()) -> bytes:
    """*msg* in SDMX-ML 3.0 as `FmrRegistry.submit` writes it for `Target.fmr`, the defaults FMR misreads stated."""
    return to_xml(msg, version="3.0", validate=validate, allow=allow, stated_defaults=_TARGET.stated_defaults)


def steps() -> list[tuple[str, bytes]]:
    """Each step's name and the document it submits, in order."""
    built = base()
    return [
        ("base", _sent(built)),
        ("actual", _sent(actual(built), validate=False)),
        ("codelist-1.0.0", _sent(_codelist("1.0.0", "AB"))),
        ("codelist-1.1.0-removes", _sent(_codelist("1.1.0", "A"))),
        ("codelist-1.1.0-adds", _sent(_codelist("1.1.0", "ABC"))),
        # Removing codes at the next major, and at a major past it (GH-434).
        ("codelist-2.0.0-removes", _sent(_codelist("2.0.0", "A"))),
        ("codelist-4.0.0-removes", _sent(_codelist("4.0.0", "Z"))),
        ("codelist-non-ncname-parents", _sent(_parented(), allow={"non-ncname-parent"})),
        ("read-back", _sent(_read_back())),
        ("read-back-multilingual", _sent(_multilingual())),
        ("read-back-occurrences", _sent(_occurrences())),
        # The same bounds as `to_xml` writes them by default, minimal: FMR
        # reads an absent maxOccurs as unbounded.
        ("read-back-occurrences-minimal", to_xml(_occurrences("OCC_MIN"), version="3.0")),
        ("read-back-component-occurrences", _sent(_component_occurrences())),
        # A lower-case id, then one differing from it only by case, at a
        # legacy version FMR lets a submission replace and at a final
        # semantic one it does not (GH-426).
        ("codelist-lower-case-1.0", _sent(_codelist("1.0", "AB", "CL_low"))),
        ("codelist-case-clash-1.0", _sent(_codelist("1.0", "XY", "CL_LOW"))),
        ("codelist-lower-case-1.0.0", _sent(_codelist("1.0.0", "AB", "CL_sem"))),
        ("codelist-case-clash-1.0.0", _sent(_codelist("1.0.0", "XY", "CL_SEM"))),
    ]


def _write(path: Path, content: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, str):
        path.write_text(content)
    else:
        path.write_bytes(content)


def record(url: str, auth: tuple[str, str]) -> Path:
    """Record each step against the FMR at `url`; the directory written."""
    fmr = Fmr(url, auth)
    out = RECORDINGS / fmr.version() / "registry-rules"
    planned = steps()
    setup = documents.setup([body for _, body in planned])
    agencies = [_AGENCY]
    fmr.wipe(agencies)
    fmr.submit(setup).raise_for_status()
    _write(out / "setup.xml", setup)
    outcomes: dict[str, dict[str, object]] = {}
    for name, body in planned:
        _write(out / f"{name}.xml", body)
        outcomes[name] = outcome(fmr.submit(body))
    _write(out / "outcomes.json", json.dumps(outcomes, indent=2, sort_keys=True) + "\n")
    served = fmr.fetch(_AGENCY, FORMATS["ml30"][0])
    _write(out / "back" / f"{_AGENCY}-ml30.xml", served.content)
    fmr.wipe(agencies)
    return out
