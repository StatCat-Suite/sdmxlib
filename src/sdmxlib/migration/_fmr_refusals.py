"""The SDMX-ML 3.0 constructs FMR 12.5.0 refuses, and how a plan takes them out.

Each `Refusal` is one construct FMR's 3.0 reader or registry rules refuse,
named by the XPath its refusal was recorded under: the FMR oracle's ledger
(`bench/fmr/ledger.py`) removed exactly that from a document before FMR would
take it, and recorded FMR refusing the document without the removal.
`tests/integration/test_fmr_refusals.py` holds this table to the ledger's
12.5.0 adjustments for 3.0, both ways.

A plan finds a refusal by writing each artefact as SDMX-ML 3.0 and running
the XPaths over it, and asks one question per artefact and refusal:

- ``strip``: remove what the XPaths match and read the artefact back, which is
  what the ledger did. Offered where the artefact survives without it.
- ``omit``: leave the artefact out.
- ``keep``: send it, and FMR refuses it.

The recommendation is ``strip`` where what goes is presentational (links,
annotations) or a value the IM says is not expected, ``omit`` where FMR cannot
hold the artefact at all, and none where a person has to weigh a real loss.

One refusal needs more than an XPath. FMR refuses two component maps for the
same source and target ("Duplicate Mapping for Components: DIM-DIM"), which is
a comparison between siblings; `_duplicate_maps` makes it on the model.

Two more are outside the ledger, recorded by `bench/fmr/registry_rules.py`
(the ``msd-concept-*`` and ``time-period-*`` steps):

- **fmr.repeated-concept** (question): FMR refuses a metadata structure
  with two top-level metadata attributes whose concepts have one id
  ("Multiple references to the same concept id"), from one concept scheme or
  two. It takes attributes nested under another that repeat a concept.
  ``omit`` leaves the structure out and ``keep`` sends it to be refused.
  No option is recommended, and none strips: which attribute stays is the
  maintainer's to say.
- **fmr.time-period-id** (question): FMR reserves the id ``TIME_PERIOD`` for
  the time dimension. It refuses a data structure with an attribute of that
  id ("Attribute can not have an Id of 'TIME_PERIOD'"), whatever its concept,
  and one with a dimension of that id enumerated by a codelist, which it
  reads as the time dimension ("Time Dimension can not have a coded
  representation"). It takes a measure and a text dimension of that id, and
  an attribute of another id whose concept is ``TIME_PERIOD``. ``omit``
  leaves the structure out and ``keep`` sends it to be refused. No option
  is recommended, and none strips: a component's id is what data names it by.
"""

from collections.abc import Callable, Iterator
from functools import partial

import attrs
from attrs import frozen
from lxml import etree

from sdmxlib.formats import parse, to_xml
from sdmxlib.migration._omit import LEFT_OUT
from sdmxlib.migration._types import Omit, Option, Question, RuleEntry, Target, Transform, asked
from sdmxlib.model.datastructure import DataStructure
from sdmxlib.model.mapping import StructureMap
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadatastructure import MetadataStructure
from sdmxlib.model.ref import Ref, SupportsUrn, artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Recommendation = str | None


def _el(*names: str) -> str:
    """An XPath descending by local name, as the ledger writes them."""
    return "//" + "/".join(f"*[local-name()='{name}']" for name in names)


_L = "local-name()"

#: A local representation FMR refuses on a presentational metadata attribute:
#: a codelist, or a text format with a type other than String or with a facet.
_PRESENTED = (
    f"*[{_L}='Enumeration'] or *[{_L}='TextFormat']"
    f"[(@textType and @textType!='String') or @*[{_L}!='textType' and {_L}!='isMultiLingual'] or *]"
)


@frozen
class Refusal:
    """One construct FMR 12.5.0 refuses in SDMX-ML 3.0.

    Attributes:
        rule: The plan rule, ``fmr.<construct>``.
        xpaths: What the ledger removed, so what a plan looks for and strips.
        reason: FMR's refusal, or why the construct is refused.
        strip: Whether the artefact survives the removal.
        recommended: The option to pick when in doubt, or None.
        title: The rule's title in the catalogue.
        explanation: What FMR does, for a data owner.
    """

    rule: str
    xpaths: tuple[str, ...]
    reason: str
    strip: bool
    recommended: Recommendation
    title: str
    explanation: str


REFUSALS: tuple[Refusal, ...] = (
    Refusal(
        "fmr.partial-codelist",
        (_el("Codelist") + "[@isPartial='true']/@isPartial",),
        "FMR will not maintain a partial codelist ('A \"partial\" ItemScheme cannot be maintained independently')",
        strip=True,
        recommended="omit",
        title="Partial codelist",
        explanation="FMR will not hold a codelist marked partial on its own.",
    ),
    Refusal(
        "fmr.presentational-representation",
        (_el("MetadataAttribute") + f"[@isPresentational='true']/*[{_L}='LocalRepresentation'][{_PRESENTED}]",),
        "FMR refuses a presentational metadata attribute with a codelist or a text format that says more than "
        "String ('presentational so can not have coded representation', 'can not define a Text Format'); the IM "
        "expects no value for one",
        strip=True,
        recommended="strip",
        title="Presentational attribute with a representation",
        explanation=(
            "FMR refuses a presentational metadata attribute that has a codelist, or a text format with a type "
            "other than String or with a facet, and takes one with a plain String text format, which SDMX expects "
            "to hold no value."
        ),
    ),
    Refusal(
        "fmr.release-calendar",
        (f"//*[{_L}='ContentConstraint' or {_L}='DataConstraint'][*[{_L}='CubeRegion']]/*[{_L}='ReleaseCalendar']",),
        "FMR refuses a constraint with both a release calendar and cube regions ('Constraint with Release "
        "Calendar must not contain Cube Region restrictions')",
        strip=True,
        recommended=None,
        title="Constraint with a release calendar and cube regions",
        explanation="FMR refuses a constraint that has both a release calendar and cube regions.",
    ),
    Refusal(
        "fmr.empty-constraint",
        (f"//*[{_L}='DataConstraint'][not(*[{_L}='CubeRegion' or {_L}='DataKeySet'])]",),
        "FMR refuses a constraint with no cube region or key set ('A constraint must have at least one exclude "
        "or include Restrictions')",
        strip=False,
        recommended="omit",
        title="Empty constraint",
        explanation="FMR refuses a data constraint with no cube region and no key set.",
    ),
    Refusal(
        "fmr.nameless-value-item",
        (_el("ValueList", "ValueItem") + f"[not(*[{_L}='Name'])]",),
        "FMR's 3.0 reader fails on a value item with no name, which the XSD makes optional",
        strip=True,
        recommended=None,
        title="Value item with no name",
        explanation="FMR fails to read a value item with no name, which SDMX-ML 3.0 allows.",
    ),
    Refusal(
        "fmr.geo-grid-parent",
        (_el("GeoGridCodelist", "GeoGridCode", "Parent"),),
        "FMR loses a geo-grid code's GeoCell when the code has a parent ('Geogrid Code is missing required Geo Cell')",
        strip=True,
        recommended=None,
        title="Geo-grid code with a parent",
        explanation="FMR loses a geo-grid code's cell when the code has a parent, and refuses the code.",
    ),
    Refusal(
        "fmr.concept-role",
        (_el("DataStructureComponents") + f"//*[{_L}='ConceptRole']",),
        "FMR's 3.0 reader loses its place after a ConceptRole and refuses the component's next element",
        strip=True,
        recommended=None,
        title="Concept role on a component",
        explanation="FMR fails to read a data structure component that follows a concept role.",
    ),
    Refusal(
        "fmr.date-pattern-map",
        (_el("StructureMap", "DatePatternMap"),),
        "FMR's 3.0 reader takes a DatePatternMap and then refuses every ComponentMap after it",
        strip=True,
        recommended=None,
        title="Date pattern map",
        explanation="FMR refuses every component map that follows a structure map's date pattern map.",
    ),
    Refusal(
        "fmr.data-key-annotations",
        (_el("DataKeySet", "Key", "Annotations"),),
        "FMR's 3.0 reader refuses annotations on a data key, which the XSD declares first",
        strip=True,
        recommended="strip",
        title="Annotations on a data key",
        explanation="FMR refuses annotations on a constraint's data key.",
    ),
    Refusal(
        "fmr.data-key-time-range",
        (_el("DataKeySet", "Key", "Component") + f"[*[{_L}='TimeRange']]",),
        "FMR's 3.0 reader requires a Value on a data key's component, which the XSD lets be a TimeRange",
        strip=True,
        recommended=None,
        title="Time range on a data key",
        explanation="FMR requires a value on a data key's component, so it refuses a time range there.",
    ),
    Refusal(
        "fmr.geo-codelist-extension",
        (_el("GeographicCodelist", "CodelistExtension"), _el("GeoGridCodelist", "CodelistExtension")),
        "FMR's 3.0 reader refuses a CodelistExtension on a geographic or geo-grid codelist",
        strip=True,
        recommended=None,
        title="Extended geographic codelist",
        explanation="FMR refuses a geographic or geo-grid codelist that extends another codelist.",
    ),
    Refusal(
        "fmr.geo-code-in-codelist",
        (_el("Codelist", "GeoFeatureSetCode"), _el("Codelist", "GeoGridCode")),
        "FMR's 3.0 reader refuses a geographic code in a plain codelist, which the XSD's substitution group allows",
        strip=True,
        recommended=None,
        title="Geographic code in a plain codelist",
        explanation="FMR refuses a geographic code in a plain codelist.",
    ),
    Refusal(
        "fmr.sentinel-value",
        (_el("SentinelValue"),),
        "FMR's 3.0 reader refuses every SentinelValue",
        strip=True,
        recommended=None,
        title="Sentinel value",
        explanation=(
            "FMR refuses every sentinel value, a value that stands for something else, such as a missing number."
        ),
    ),
    Refusal(
        "fmr.component-link",
        (
            _el("DataStructureComponents") + f"//*[{_L}='Link']",
            _el("MetadataStructureComponents") + f"//*[{_L}='Link']",
            _el("Hierarchy") + f"/*//*[{_L}='Link']",
        ),
        "FMR's 3.0 reader refuses a com:Link inside a DSD's or MSD's components, or below a hierarchy",
        strip=True,
        recommended="strip",
        title="Link inside a component",
        explanation=(
            "FMR refuses a link inside a data or metadata structure's components, or below a hierarchy's top level."
        ),
    ),
    Refusal(
        "fmr.cube-region-annotations",
        (_el("CubeRegion", "Annotations"),),
        "FMR's 3.0 reader refuses annotations on a cube region",
        strip=True,
        recommended="strip",
        title="Annotations on a cube region",
        explanation="FMR refuses annotations on a constraint's cube region.",
    ),
    Refusal(
        "fmr.iso-concept-reference",
        (_el("Concept", "ISOConceptReference"),),
        "FMR resolves an ISOConceptReference as an SDMX concept, where it names an ISO 11179 one",
        strip=True,
        recommended=None,
        title="ISO concept reference",
        explanation="FMR reads a concept's ISO concept reference as an SDMX concept, where it names an ISO 11179 one.",
    ),
    Refusal(
        "fmr.no-reader",
        (
            _el("CategorySchemeMaps"),
            _el("ConceptSchemeMaps"),
            _el("OrganisationSchemeMaps"),
            _el("ReportingTaxonomyMaps"),
            _el("MetadataConstraints"),
        ),
        "FMR has no SDMX-ML 3.0 reader for category, concept or organisation scheme maps, reporting taxonomy maps "
        "or metadata constraints (HTTP 501)",
        strip=False,
        recommended="omit",
        title="Scheme map or metadata constraint",
        explanation=(
            "FMR cannot read a category, concept or organisation scheme map, a reporting taxonomy map or a "
            "metadata constraint in SDMX-ML 3.0."
        ),
    ),
    Refusal(
        "fmr.epoch-map",
        (_el("StructureMap", "EpochMap"),),
        "FMR's 3.0 reader refuses a structure map's EpochMap",
        strip=True,
        recommended=None,
        title="Epoch map",
        explanation="FMR refuses a structure map's epoch map.",
    ),
)

#: The refusal `_duplicate_maps` finds on the model, with the ledger XPath its
#: recording was made under (it removed every component map after the first).
DUPLICATE_MAPS = Refusal(
    "fmr.duplicate-component-maps",
    (_el("StructureMap", "ComponentMap") + f"[preceding-sibling::*[{_L}='ComponentMap']]",),
    "FMR refuses two component maps for the same source and target ('Duplicate Mapping for Components')",
    strip=True,
    recommended=None,
    title="Duplicate component maps",
    explanation="FMR refuses two component maps with the same source and target.",
)

#: The ledger where each refusal was recorded.
_EVIDENCE = "bench/fmr/ledger.py"


def _entry(refusal: Refusal) -> RuleEntry:
    options = {
        **({"strip": "written without what FMR refuses"} if refusal.strip else {}),
        "omit": LEFT_OUT,
        "keep": "sent as it is, and refused by FMR",
    }
    return RuleEntry(
        id=refusal.rule,
        title=refusal.title,
        explanation=refusal.explanation,
        produces=("question",),
        source="registry",
        options=options,
        evidence=_EVIDENCE,
    )


#: The refusal `_repeated_concepts` finds on the model. No XPath: the ledger
#: holds no document with one, and nothing is stripped for it.
REPEATED_CONCEPT = Refusal(
    "fmr.repeated-concept",
    (),
    "FMR refuses a metadata structure with two top-level metadata attributes whose concepts have one id "
    "('Multiple references to the same concept id')",
    strip=False,
    recommended=None,
    title="Concept id used by two top-level metadata attributes",
    explanation=(
        "FMR refuses a metadata structure in which two top-level metadata attributes use concepts with the same id."
    ),
)

#: The refusal `_time_period_ids` finds on the model. No XPath, as for
#: `REPEATED_CONCEPT`.
TIME_PERIOD_ID = Refusal(
    "fmr.time-period-id",
    (),
    "FMR reserves the id TIME_PERIOD for the time dimension, and refuses a data structure that gives it to",
    strip=False,
    recommended=None,
    title="TIME_PERIOD as the id of an attribute or a coded dimension",
    explanation=(
        "FMR refuses a data structure with an attribute, or a dimension enumerated by a codelist, whose id is "
        "TIME_PERIOD, which it reserves for the time dimension."
    ),
)

#: The id FMR reserves for the time dimension.
_TIME_PERIOD = "TIME_PERIOD"

#: The refusal rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    *(_entry(refusal) for refusal in (*REFUSALS, DUPLICATE_MAPS)),
    attrs.evolve(_entry(REPEATED_CONCEPT), evidence="bench/fmr/registry_rules.py (msd-concept-*)"),
    attrs.evolve(_entry(TIME_PERIOD_ID), evidence="bench/fmr/registry_rules.py (time-period-*)"),
)

#: Each refusal rule that asks, and the options its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)

type Artefact = SupportsUrn


def findings(msg: StructureMessage, target: Target) -> Iterator[Question]:
    """A question per artefact of *msg* and construct FMR refuses in it, for an FMR target."""
    if target.registry is None or not target.registry.startswith("fmr-"):
        return
    for artefact in msg.all_artefacts():
        tree = _written(artefact)
        for refusal in REFUSALS:
            if tree is not None and any(tree.xpath(xpath) for xpath in refusal.xpaths):
                yield _question(refusal, artefact)
        if isinstance(artefact, StructureMap) and _duplicate_maps(artefact):
            yield _question(DUPLICATE_MAPS, artefact)
        if isinstance(artefact, MetadataStructure):
            repeated = _repeated_concepts(artefact)
            if repeated:
                yield _question(REPEATED_CONCEPT, artefact, detail=f" ({', '.join(repeated)})")
        if isinstance(artefact, DataStructure):
            reserved = _time_period_ids(artefact)
            if reserved:
                yield _question(TIME_PERIOD_ID, artefact, detail=f" {' and '.join(reserved)}")


def _question(refusal: Refusal, artefact: Artefact, *, detail: str = "") -> Question:
    urn = SdmxUrn.parse(str(artefact_urn(artefact)))
    options = [
        *(
            [Option(id="strip", consequence="written without it", edits=(Transform(urn=urn, name=refusal.rule),))]
            if refusal.strip
            else []
        ),
        Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
        Option(id="keep", consequence="sent as it is, and refused by FMR", edits=(), refuses=(str(urn),)),
    ]
    return Question(
        key=f"{refusal.rule}@{urn}",
        rule=refusal.rule,
        urn=str(urn),
        question=f"{urn.agency}:{urn.id}({urn.version}): {refusal.reason}{detail}. What should happen to it?",
        options=tuple(options),
        recommended=refusal.recommended,
    )


def _written(artefact: Artefact) -> etree._Element | None:
    """*artefact* alone as SDMX-ML 3.0, parsed; None when 3.0 has nothing to write for it."""
    body = to_xml(StructureMessage.containing(artefact), version="3.0", allow={"non-ncname-parent"}, validate=False)
    root = etree.fromstring(body)
    structures = root.find("{*}Structures")
    return root if structures is not None and len(structures) else None


def _duplicate_maps(structure_map: StructureMap) -> bool:
    pairs = [(component.sources, component.targets) for component in structure_map.maps]
    return len(pairs) != len(set(pairs))


def _repeated_concepts(structure: MetadataStructure) -> list[str]:
    """Each concept id two or more of *structure*'s top-level attributes use, with the attributes using it."""
    using: dict[str, list[str]] = {}
    for attribute in structure.attributes:
        concept = attribute.concept
        if concept is not None and concept.urn.item_id is not None:
            using.setdefault(concept.urn.item_id, []).append(attribute.id)
    return [f"{concept}: {' and '.join(ids)}" for concept, ids in using.items() if len(ids) > 1]


def _time_period_ids(structure: DataStructure) -> list[str]:
    """Each kind of component of *structure* with the id FMR reserves for the time dimension and refuses there."""
    found: list[str] = []
    if _TIME_PERIOD in structure.attributes.ids():
        found.append("an attribute")
    for dimension in structure.dimensions:
        own = dimension.local_representation
        if dimension.id == _TIME_PERIOD and isinstance(own, Ref) and own.urn.artefact_class == "Codelist":
            found.append("a dimension enumerated by a codelist")
    return found


def _strip_xpaths(xpaths: tuple[str, ...], artefact: Artefact) -> Artefact:
    """*artefact* without what *xpaths* match in its 3.0 form, read back."""
    body = to_xml(StructureMessage.containing(artefact), version="3.0", allow={"non-ncname-parent"}, validate=False)
    root = etree.fromstring(body)
    for xpath in xpaths:
        hits = root.xpath(xpath)
        for hit in hits if isinstance(hits, list) else []:
            if isinstance(hit, etree._ElementUnicodeResult) and hit.is_attribute:
                owner, name = hit.getparent(), hit.attrname
                if isinstance(owner, etree._Element) and name is not None:
                    del owner.attrib[name]
            elif isinstance(hit, etree._Element) and (parent := hit.getparent()) is not None:
                parent.remove(hit)
    read = parse(etree.tostring(root))
    urn = str(artefact_urn(artefact))
    for candidate in read.all_artefacts() if isinstance(read, StructureMessage) else []:
        if str(artefact_urn(candidate)) == urn and isinstance(candidate, type(artefact)):
            return candidate
    msg = f"{urn} did not survive stripping; offer omit for this refusal instead"
    raise ValueError(msg)


def _dedupe_maps(artefact: Artefact) -> Artefact:
    """A structure map with each source and target pair mapped once, the first kept."""
    if not isinstance(artefact, StructureMap):
        return artefact
    seen: set[tuple[tuple[str, ...], tuple[str, ...]]] = set()
    kept = []
    for component in artefact.maps:
        pair = (component.sources, component.targets)
        if pair not in seen:
            seen.add(pair)
            kept.append(component)
    return attrs.evolve(artefact, maps=kept)


#: The transform each ``strip`` option names.
TRANSFORMS: dict[str, Callable[[Artefact], Artefact]] = {
    **{refusal.rule: partial(_strip_xpaths, refusal.xpaths) for refusal in REFUSALS if refusal.strip},
    DUPLICATE_MAPS.rule: _dedupe_maps,
}
