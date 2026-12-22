"""The FMR rules of a migration: what Fusion Metadata Registry 12.5.0 does beyond the XSD.

Each rule states a behaviour recorded against FMR 12.5.0 by
`bench/fmr/registry_rules.py` and replayed by
`tests/integration/test_fmr_registry_rules.py`, so the plan predicts what FMR
will do before anything is sent:

- **fmr.actual-constraint** (question): FMR refuses every `Actual`
  DataConstraint ("Submission of DataConstraints with Role specified as
  'Actual' is not supported"). Left out (recommended), or kept and refused.
- **fmr.next-major** (question): FMR judges each final version of a codelist,
  a concept scheme, a category scheme or a value list against the accepted final version numbered just
  before it, and refuses one that removes items short of the next major
  ("Version is lower then the expected version of 2.0.0"); it takes one at
  that major or past it, which asks nothing. One question per artefact,
  keyed on its first such version. Its final versions renumbered
  (recommended): each removal moves to the next major and every other
  version keeps its step from the one before, so ``1.5``, ``1.6`` (removes),
  ``1.7`` become ``1.5.0``, ``2.0.0``, ``2.1.0``, overriding the version
  rule's moves; or every final version before the last removal left out; or
  kept, naming each version FMR refuses. Blocked when a renumbered version
  is one the message holds as a non-final version. FMR judges a DSD and an
  MSD the same way by whether a version's change is compatible
  (`structure_findings`): a DSD short of the next major may add an optional
  attribute or measure, and an MSD any attribute, but neither may remove a
  component or change one's concept or representation, and a DSD may not
  change its dimensions or an attribute's usage or attachment. A reference
  counts by its major, so `plan` judges them once the item-scheme questions
  are answered, as a codelist the answers move to its next major changes the
  representations that reference it. FMR judges a dataflow and a
  metadataflow by the major of the structure each references, a provision
  agreement by its dataflow's, and a metadata provision agreement by its
  metadataflow's (`flow_findings`,
  `agreement_findings`): a later final version whose reference moves to a
  new major needs its own next major, and one whose reference moves a minor,
  or that changes only its name or annotations, is taken. `plan` judges them
  once the questions that can move what they reference are answered, and
  lists those questions in `Question.depends_on`. `Plan.apply` judges them
  again on the answers it is given (`Plan.settled`), so a row answer that
  keeps the structure in its major settles the flow's question.
- **fmr.related-dimensions** (change, no edit): FMR serves an attribute's
  related dimensions in the DSD's order.
- **fmr.related-measures** (change, no edit): FMR serves an observation
  attribute with no measure relationship, as 2.1's PrimaryMeasure
  relationship reads, as related to every measure of the DSD.
- **fmr.monolingual** (change, no edit): FMR drops ``isMultiLingual="false"``
  from the TextFormat of an attribute, a measure, a metadata attribute and a
  concept's core representation, and 3.0 reads one with none as
  multilingual. A dimension's TextFormat has no such flag.
- **fmr.bare-text-format** (change, no edit): FMR drops a TextFormat that
  says nothing but its multilinguality, a bare String, whether multilingual
  or not, from each of those four places and from a dimension, so the
  representation is served as none. A String with a facet, such as a
  length, is served as sent.
- **fmr.min-occurs** (change, no edit): FMR serves a metadata attribute it
  holds with no representation, sent so or by ``fmr.bare-text-format``, at
  ``0..unbounded`` as ``1..unbounded``. Every other recorded bound, ``0..1``
  to ``2..5``, is served as sent when written as `Target.fmr` writes it,
  with ``maxOccurs`` stated: FMR reads an absent one as unbounded.

FMR serves a metadata attribute nested in another as it serves a top-level
one, and a change's path runs through the parents as `sl.diff` writes it:
``attributes[VAR].children[VAR_NOTES].min_occurs``.
- **fmr.unbounded-occurs** (change, no edit): FMR serves a DSD attribute's,
  a measure's and a concept's ``maxOccurs="unbounded"`` as absent, which
  reads as 1, and spells a bound of 1 the same way in SDMX-JSON 2.0: a
  repeatable component stops being repeatable. A finite bound, ``0..3`` or
  ``2..5``, is served as sent; a metadata attribute's unbounded one is too.
- **fmr.id-case** (question): FMR upper-cases a maintainable id with
  lower-case letters (``CL_low`` is stored as ``CL_LOW``), and SDMX ids are
  case-sensitive, so a reference to the original stops resolving. Renamed to
  the upper-cased id with every reference following (recommended), or sent
  as it is for FMR to rename.
- **fmr.id-case-clash** (blocked): two artefacts of one class, agency and
  version whose ids differ only by case become one URN in FMR. At a legacy
  version the second submission replaces the first, losing it silently; at a
  final semantic version FMR refuses the second ("Semantically versioned
  structure can not be modified").

The constraint rules, ``fmr.constraint-content``, ``fmr.time-range``,
``fmr.key-validity`` and ``fmr.value-language``, are in `migration._fmr_constraints`, and the metadata
rules, ``fmr.metadata-link``, ``fmr.annotation-urls``, ``fmr.uri``,
``fmr.external-reference`` and ``fmr.external-without-url``, in
`migration._fmr_metadata`, and the time-facet rules, ``fmr.start-time`` and
``fmr.end-time``, in `migration._fmr_time`, and the structural details,
``fmr.optional-dimensions``, ``fmr.hierarchy-level``,
``fmr.frequency-format-mapping``, ``fmr.fixed-value-map-values``,
``fmr.fixed-value-map-annotation`` and ``fmr.attribute-list-annotations``,
in `migration._fmr_details`; all run here. ``fmr.unstable-reference`` is in
`migration._fmr_stability`, which `plan` runs after the other rules, since it
judges the versions their answers make.

`Target.fmr` also allows the deviation FMR shares with .Stat NSI: a code whose
parent is not an NCName (``non-ncname-parent``), which FMR accepts and serves
in SDMX-ML 3.0.0 though the XSD forbids it.
"""

import re
from collections.abc import Collection, Iterable, Iterator, Mapping
from itertools import pairwise

import attrs
from attrs import frozen

from sdmxlib.migration import _fmr_constraints, _fmr_details, _fmr_metadata, _fmr_time
from sdmxlib.migration._types import (
    Blocked,
    Change,
    Move,
    Omit,
    Option,
    Question,
    RuleEntry,
    Target,
    asked,
    registry_change,
)
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.category import Category
from sdmxlib.model.constraint import ConstraintType
from sdmxlib.model.dataflow import Dataflow
from sdmxlib.model.datastructure import AttachmentLevel, AttributeUsage, DataStructure, Dimension
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadata_provision import MetadataProvisionAgreement
from sdmxlib.model.metadataflow import Metadataflow
from sdmxlib.model.metadatastructure import MetadataAttribute, MetadataStructure
from sdmxlib.model.provision import ProvisionAgreement
from sdmxlib.model.ref import Ref, SupportsUrn, artefact_urn
from sdmxlib.model.representation import DataType, Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import version_key

type Finding = Change | Question | Blocked

#: Where the FMR rules' behaviour was recorded.
EVIDENCE = "bench/fmr/registry_rules.py"


#: The rules here, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    RuleEntry(
        id="fmr.actual-constraint",
        title="Actual data constraint",
        explanation="FMR refuses every data constraint whose role is Actual.",
        produces=("question",),
        source="registry",
        options={"omit": "left out of the result", "keep": "sent, and refused by FMR"},
        evidence=EVIDENCE,
    ),
    RuleEntry(
        id="fmr.next-major",
        title="Change short of the next major version",
        explanation=(
            "FMR refuses a final version that removes items, changes a structure in a way users of the "
            "previous version cannot follow, or references a structure or dataflow at a new major version, "
            "unless its own number moves to the next major version."
        ),
        produces=("question", "blocked"),
        source="registry",
        options={
            "major": "final versions renumbered so each such change starts a new major version; references follow",
            "omit-earlier": "every final version before the last such change left out",
            "keep": "sent as numbered, and FMR refuses each version short of its next major",
        },
        evidence=EVIDENCE,
    ),
    registry_change(
        "fmr.related-dimensions",
        "Related dimensions reordered",
        "FMR serves an attribute's related dimensions in the order of the data structure's dimensions.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.related-measures",
        "Attribute related to every measure",
        "FMR serves an observation attribute with no measure relationship as related to every measure.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.monolingual",
        "Single-language text served as multilingual",
        "FMR drops the flag that marks a text format as one language, so the text is served as multilingual.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.bare-text-format",
        "Plain string format dropped",
        "FMR drops a text format that says only that the value is a string, so it is served with no representation.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.min-occurs",
        "Optional metadata attribute served as required",
        "FMR serves a metadata attribute with no representation that may occur zero times as occurring at least once.",
        EVIDENCE,
    ),
    registry_change(
        "fmr.unbounded-occurs",
        "Repeatable component served as single",
        "FMR serves an attribute, a measure or a concept that may repeat without limit as occurring at most once.",
        EVIDENCE,
    ),
    RuleEntry(
        id="fmr.id-case",
        title="Lower-case letters in an id",
        explanation=(
            "FMR upper-cases an artefact id that has lower-case letters, so references to the original id stop "
            "resolving unless the artefact is renamed first."
        ),
        produces=("question",),
        source="registry",
        options={
            "rename": "renamed to the upper-cased id; references follow",
            "accept": (
                "sent as it is; FMR holds it under the upper-cased id, and references to the original stop resolving"
            ),
        },
        evidence=EVIDENCE,
    ),
    RuleEntry(
        id="fmr.id-case-clash",
        title="Ids that differ only by case",
        explanation=(
            "FMR holds two artefacts whose ids differ only by case under one id, so the second replaces the first "
            "or is refused."
        ),
        produces=("blocked",),
        source="registry",
        evidence=EVIDENCE,
    ),
)

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)

_LEGACY = re.compile(r"^(0|[1-9][0-9]*)(\.(0|[1-9][0-9]*))?\Z")


def findings(msg: StructureMessage, plan_target: Target) -> Iterator[Finding]:
    """Every FMR finding for *msg*, when the target is an FMR release."""
    if plan_target.registry is None or not plan_target.registry.startswith("fmr-"):
        return
    yield from _actual_constraints(msg)
    yield from _next_major(msg)
    yield from _related_dimensions(msg)
    yield from _related_measures(msg)
    yield from _text_formats(msg)
    yield from _min_occurs(msg)
    yield from _unbounded_occurs(msg)
    yield from _fmr_constraints.findings(msg)
    yield from _fmr_metadata.findings(msg)
    yield from _fmr_time.findings(msg)
    yield from _fmr_details.findings(msg)
    yield from _id_case(msg)


def _urn(artefact: SupportsUrn) -> SdmxUrn[object]:
    return SdmxUrn.parse(str(artefact_urn(artefact)))


def _actual_constraints(msg: StructureMessage) -> Iterator[Finding]:
    for constraint in msg.constraints:
        if constraint.constraint_type is not ConstraintType.ACTUAL:
            continue
        urn = _urn(constraint)
        yield Question(
            key=f"fmr.actual-constraint@{urn}",
            rule="fmr.actual-constraint",
            urn=str(urn),
            question=f"FMR refuses every Actual DataConstraint, and {urn.agency}:{urn.id} is one. Leave it out?",
            options=(
                Option(id="omit", consequence="left out of the result", edits=(Omit(urn=urn),)),
                Option(id="keep", consequence="sent, and refused by FMR", edits=(), refuses=(str(urn),)),
            ),
            recommended="omit",
        )


def _final_semantic(artefact: MaintainableArtefact) -> str | None:
    """The 3.x version *artefact* moves to as a final one, or None when it is not final."""
    version = artefact.version
    flag: bool | None = getattr(artefact, "legacy_is_final", None)
    if _LEGACY.match(version):
        if not flag:
            return None
        parts = version.split(".")
        return ".".join([*parts, *["0"] * (3 - len(parts))])
    if "-" in version or flag is False:
        return None
    return version


def _versioned(msg: StructureMessage) -> Iterator[tuple[MaintainableArtefact, frozenset[str]]]:
    """Each artefact whose versions FMR judges by the items they remove, with its item ids."""
    for codelist in msg.codelists:
        yield codelist, frozenset(codelist.codes.ids())
    for scheme in msg.concept_schemes:
        yield scheme, frozenset(scheme.concepts.ids())
    for scheme in msg.category_schemes:
        yield scheme, frozenset(_category_paths(scheme.categories, ""))
    for value_list in msg.value_lists:
        yield value_list, frozenset(value.id for value in value_list.items)


def _category_paths(categories: Iterable[Category], prefix: str) -> Iterator[str]:
    """Each category's path from the scheme, depth first: a category's id is unique only among its siblings."""
    for category in categories:
        path = f"{prefix}{category.id}"
        yield path
        yield from _category_paths(category.categories, f"{path}.")


@frozen
class _Final:
    """One final version in a run: the artefact, its 3.x version and its shape.

    The shape maps each fact FMR judges a later version by to its value. A
    later version short of the next major must keep every fact of the one
    before with the same value: for an item scheme each fact is an item, so
    one it drops is an item removed; for a structure a fact is a component or
    a list of them (`structure_findings`).
    """

    artefact: MaintainableArtefact
    version: str
    shape: Mapping[str, str]


def _next_major(msg: StructureMessage) -> Iterator[Finding]:
    yield from _judged((artefact, dict.fromkeys(items, "")) for artefact, items in _versioned(msg))


def _judged(shaped: Iterable[tuple[MaintainableArtefact, Mapping[str, str]]]) -> Iterator[Finding]:
    """An `fmr.next-major` finding per artefact whose final versions FMR refuses as they are."""
    runs: dict[tuple[str, str, str], list[_Final]] = {}
    held: dict[tuple[str, str, str], set[str]] = {}
    for artefact, shape in shaped:
        identity = (artefact.sdmx_class, artefact.agency_id, artefact.id)
        semantic = _final_semantic(artefact)
        if semantic is None:
            held.setdefault(identity, set()).add(artefact.version)
        else:
            runs.setdefault(identity, []).append(_Final(artefact, semantic, shape))
    for identity, finals in runs.items():
        run = sorted(finals, key=lambda final: version_key(final.version))
        finding = _next_major_run(run, held.get(identity, set()))
        if finding is not None:
            yield finding


def _short(before: _Final, after: _Final) -> list[str]:
    """The facts of *before* that *after* drops or changes short of the next major, which FMR refuses."""
    if version_key(after.version) >= version_key(_major_after(before.version)):
        return []
    return sorted(fact for fact, value in before.shape.items() if after.shape.get(fact) != value)


def _wording(artefact: MaintainableArtefact) -> tuple[str, str, str]:
    """How a question names what a version does to the one before, and the change FMR refuses, for one and many."""
    if isinstance(artefact, DataStructure | MetadataStructure):
        return "changes", "changes its components incompatibly", "change their components incompatibly"
    if isinstance(artefact, Dataflow | Metadataflow | ProvisionAgreement | MetadataProvisionAgreement):
        return "changes", "moves a reference to a new major", "move a reference to a new major"
    return "removes", "removes items", "remove items"


def structure_findings(
    msg: StructureMessage, versions: Mapping[str, str], omitted: Collection[str]
) -> Iterator[Finding]:
    """`fmr.next-major` for each DSD and MSD, judged on the versions the plan's other findings make.

    FMR 12.5.0 refuses a later final version of a DSD that, short of the next
    major, adds, removes or reorders dimensions; adds a mandatory attribute or
    measure; removes an attribute or a measure; or changes a component's
    concept, its representation, or an attribute's usage or attachment. It
    takes one that adds an optional attribute or measure, or changes only
    names and annotations. A reference counts by its major: a codelist moved
    from 1.0.0 to 1.1.0 changes nothing, and one moved to 2.0.0, as the
    item-scheme answers can move it, changes the representation. An MSD
    needs the next major to remove an attribute or change its representation;
    any attribute it adds is taken. `bench/fmr/registry_rules.py` records each
    case.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
    """
    dsds = ((dsd, _dsd_shape(dsd, versions)) for dsd in msg.data_structures if str(_urn(dsd)) not in omitted)
    msds = (
        (msd, dict(_msd_facts(msd.attributes, "", versions)))
        for msd in msg.metadata_structures
        if str(_urn(msd)) not in omitted
    )
    yield from _judged([*dsds, *msds])


def flow_findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Finding]:
    """`fmr.next-major` for each dataflow and metadataflow, judged on the planned major of its structure.

    FMR 12.5.0 refuses a later final dataflow or metadataflow whose structure
    reference moves to a new major short of the flow's own next major, and
    takes one whose reference moves a minor, or that changes only its name or
    annotations. `bench/fmr/registry_rules.py` records each case.
    `plan` runs this once the DSD and MSD questions are answered, as those
    answers can move a structure to its next major.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out. A question's
            `Question.depends_on` lists those of each structure a version of
            the flow references.
    """
    flows: list[tuple[MaintainableArtefact, Mapping[str, str]]] = [
        (flow, {"its data structure's major": _referenced(flow.structure, versions)}) for flow in msg.dataflows
    ]
    flows.extend(
        (flow, {"its metadata structure's major": _referenced(flow.structure, versions)}) for flow in msg.metadataflows
    )
    kept = [(flow, shape) for flow, shape in flows if str(_urn(flow)) not in omitted]
    targets = [
        *((flow, flow.structure) for flow in msg.dataflows),
        *((flow, flow.structure) for flow in msg.metadataflows),
    ]
    yield from _depending(_judged(kept), targets, movers or {})


def agreement_findings(
    msg: StructureMessage,
    versions: Mapping[str, str],
    omitted: Collection[str],
    movers: Mapping[str, Collection[str]] | None = None,
) -> Iterator[Finding]:
    """`fmr.next-major` for each provision agreement, judged on the planned major of its dataflow or metadataflow.

    FMR 12.5.0 holds a provision agreement to the dataflow rule of
    `flow_findings` on its dataflow, and a metadata provision
    agreement on its metadataflow. `plan` runs this once the flow
    questions are answered, as those answers can move a flow to its next
    major.

    Args:
        msg: The message the plan reads.
        versions: Each moved artefact's URN, as text, to its planned version.
        omitted: The URNs, as text, the plan leaves out.
        movers: As `flow_findings` takes them; a question depends on those
            of each flow a version of the agreement references.
    """
    agreements: list[tuple[MaintainableArtefact, Mapping[str, str]]] = [
        (agreement, {"its dataflow's major": _referenced(agreement.dataflow, versions)})
        for agreement in msg.provision_agreements
    ]
    agreements.extend(
        (agreement, {"its metadataflow's major": _referenced(agreement.metadataflow, versions)})
        for agreement in msg.metadata_provision_agreements
    )
    kept = [(agreement, shape) for agreement, shape in agreements if str(_urn(agreement)) not in omitted]
    targets = [
        *((agreement, agreement.dataflow) for agreement in msg.provision_agreements),
        *((agreement, agreement.metadataflow) for agreement in msg.metadata_provision_agreements),
    ]
    yield from _depending(_judged(kept), targets, movers or {})


def _depending(
    found: Iterable[Finding],
    targets: Iterable[tuple[MaintainableArtefact, object]],
    movers: Mapping[str, Collection[str]],
) -> Iterator[Finding]:
    """*found*, each question listing the *movers* of what a version of its artefact references.

    Args:
        found: The findings of one judge.
        targets: Each artefact of the judged kind, with the reference it is
            judged on.
        movers: Each artefact's URN, as text, to the keys of the questions
            with an option that moves or leaves it out.
    """
    referenced: dict[tuple[str, str, str], list[str]] = {}
    for artefact, target in targets:
        if isinstance(target, Ref):
            urn = _urn(artefact)
            owner = str(SdmxUrn.parse(str(target.urn)).owner())
            referenced.setdefault((urn.artefact_class, urn.agency, urn.id), []).append(owner)
    for finding in found:
        if isinstance(finding, Question):
            urn = SdmxUrn.parse(finding.urn)
            owners = referenced.get((urn.artefact_class, urn.agency, urn.id), [])
            keys = dict.fromkeys(key for owner in owners for key in movers.get(owner, ()))
            yield attrs.evolve(finding, depends_on=tuple(keys))
        else:
            yield finding


def _major(version: str) -> str:
    return version.split("-", 1)[0].split(".", 1)[0]


def _referenced(value: object, versions: Mapping[str, str]) -> str:
    """A concept or representation as FMR compares it: a reference at its planned major, else the value."""
    if not isinstance(value, Ref):
        return repr(value)
    urn = SdmxUrn.parse(str(value.urn))
    owner = str(urn.owner())
    item = f".{urn.item_id}" if urn.item_id else ""
    return f"{urn.artefact_class}={urn.agency}:{urn.id}({_major(versions.get(owner, urn.version))}){item}"


def _dsd_shape(dsd: DataStructure, versions: Mapping[str, str]) -> dict[str, str]:
    dimensions = [*dsd.dimensions, *([dsd.time_dimension] if dsd.time_dimension is not None else [])]
    shape = {"dimensions": ", ".join(dimension.id for dimension in dimensions)}
    for dimension in dimensions:
        own = dimension.local_representation if isinstance(dimension, Dimension) else dimension.representation
        shape[f"dimension {dimension.id}"] = f"{_referenced(dimension.concept, versions)} {_referenced(own, versions)}"
    for attribute in dsd.attributes:
        shape[f"attribute {attribute.id}"] = " ".join(
            (
                _referenced(attribute.concept, versions),
                _referenced(attribute.local_representation, versions),
                attribute.usage.value,
                str(attribute.attachment),
                ",".join(sorted(attribute.related_dimensions or ())),
                str(attribute.related_group),
            )
        )
    for measure in dsd.measures:
        shape[f"measure {measure.id}"] = (
            f"{_referenced(measure.concept, versions)} {_referenced(measure.local_representation, versions)}"
        )
    for kind, components in (("attributes", dsd.attributes), ("measures", dsd.measures)):
        mandatory = sorted(c.id for c in components if c.usage is AttributeUsage.MANDATORY)
        shape[f"mandatory {kind}"] = ", ".join(mandatory)
    return shape


def _msd_facts(
    attributes: Iterable[MetadataAttribute], prefix: str, versions: Mapping[str, str]
) -> Iterator[tuple[str, str]]:
    """Each metadata attribute's path and its concept and representation, depth first."""
    for attribute in attributes:
        path = f"{prefix}{attribute.id}"
        concept = _referenced(attribute.concept, versions)
        yield f"attribute {path}", f"{concept} {_referenced(attribute.local_representation, versions)}"
        yield from _msd_facts(attribute.children, f"{path}.", versions)


def _major_after(version: str) -> str:
    """The next major after the semantic *version*, such as ``2.0.0`` after ``1.4.2``."""
    return f"{int(version.split('.', 1)[0]) + 1}.0.0"


def _parts(version: str) -> tuple[int, int, int]:
    major, minor, patch = (int(part) for part in version.split("."))
    return major, minor, patch


def _renumbered(run: list[_Final]) -> list[str]:
    """Each version of *run* once every removal short of the next major moves to it.

    A moved version takes the next major after the one before it, as
    renumbered; every other version keeps its step from the one before it, so
    ``1.5``, ``1.6`` (removes), ``1.7`` become ``1.5.0``, ``2.0.0``, ``2.1.0``.
    Versions before the first removal keep their numbers.
    """
    versions = [run[0].version]
    for before, after in pairwise(run):
        previous = _parts(versions[-1])
        if _short(before, after):
            versions.append(f"{previous[0] + 1}.0.0")
            continue
        old, new = _parts(before.version), _parts(after.version)
        if new[0] != old[0]:
            versions.append(f"{previous[0] + new[0] - old[0]}.{new[1]}.{new[2]}")
        elif new[1] != old[1]:
            versions.append(f"{previous[0]}.{previous[1] + new[1] - old[1]}.{new[2]}")
        else:
            versions.append(f"{previous[0]}.{previous[1]}.{previous[2] + new[2] - old[2]}")
    return versions


def _refused_as_sent(run: list[_Final]) -> list[_Final]:
    """The versions of *run* FMR refuses when sent as they are.

    FMR judges each version against the accepted final version numbered just
    before it, so one sent after a refused version is judged against the
    version before that.
    """
    accepted: list[_Final] = [run[0]]
    refused: list[_Final] = []
    for final in run[1:]:
        if _short(accepted[-1], final):
            refused.append(final)
        else:
            accepted.append(final)
    return refused


def _shown(values: list[str]) -> str:
    return ", ".join(values[:3]) + (f" and {len(values) - 3} more" if len(values) > 3 else "")


def _next_major_run(run: list[_Final], held: set[str]) -> Finding | None:
    """The `fmr.next-major` finding for *run*, one artefact's final versions in order; None when FMR takes them."""
    removals = [(before, after) for before, after in pairwise(run) if _short(before, after)]
    if not removals:
        return None
    first_before, first = removals[0]
    urn = _urn(first.artefact)
    name = f"{urn.agency}:{urn.id}"
    verb, change, changes = _wording(first.artefact)
    renumbered = _renumbered(run)
    moved = [(final, new) for final, new in zip(run, renumbered, strict=True) if new != final.version]
    clashes = sorted(new for _, new in moved if new in held)
    if clashes:
        return Blocked(
            rule="fmr.next-major",
            urn=str(urn),
            reason=(
                f"{name} {first.artefact.version} {verb} {_shown(_short(first_before, first))} from "
                f"{first_before.artefact.version}, and renumbering its final versions for FMR makes "
                f"{', '.join(clashes)}, which the message holds as a non-final version; "
                "renumber the versions with sl.rewrite"
            ),
        )
    others = len(removals) - 1
    also = ""
    if others == 1:
        also = f", and 1 later version {change} too"
    elif others > 1:
        also = f", and {others} later versions {changes} too"
    last_before, _ = removals[-1]
    earlier = run[: run.index(last_before) + 1]
    refused = _refused_as_sent(run)
    return Question(
        key=f"fmr.next-major@{urn}",
        rule="fmr.next-major",
        urn=str(urn),
        question=(
            f"{name} {first.artefact.version} {verb} {_shown(_short(first_before, first))} from the final "
            f"{first_before.artefact.version} before it{also}, and FMR refuses a version that {change} "
            f"short of the next major. What should its versions be?"
        ),
        options=(
            Option(
                id="major",
                consequence=(
                    "moves "
                    + ", ".join(f"{final.artefact.version} to {new}" for final, new in moved)
                    + "; references follow"
                ),
                edits=tuple(
                    Move(old=old, new=attrs.evolve(old, version=new))
                    for old, new in ((_urn(final.artefact), new) for final, new in moved)
                ),
            ),
            Option(
                id="omit-earlier",
                consequence=f"{_shown([final.artefact.version for final in earlier])} left out",
                edits=tuple(Omit(urn=_urn(final.artefact)) for final in earlier),
            ),
            Option(
                id="keep",
                consequence=(
                    f"sent as they are, and FMR refuses {_shown([final.artefact.version for final in refused])}"
                ),
                edits=(),
                refuses=tuple(str(_urn(final.artefact)) for final in refused),
            ),
        ),
        recommended="major",
    )


def _related_dimensions(msg: StructureMessage) -> Iterator[Finding]:
    for dsd in msg.data_structures:
        order = {dimension.id: position for position, dimension in enumerate(dsd.dimensions)}
        for attribute in dsd.attributes:
            related = attribute.related_dimensions
            if not related:
                continue
            served = sorted(related, key=lambda d: order.get(d, len(order)))
            if served != list(related):
                yield Change(
                    rule="fmr.related-dimensions",
                    urn=str(_urn(dsd)),
                    path=f"attributes[{attribute.id}].related_dimensions",
                    before=", ".join(related),
                    after=", ".join(served),
                    reason="FMR serves an attribute's related dimensions in the DSD's order",
                    edits=(),
                )


def _related_measures(msg: StructureMessage) -> Iterator[Finding]:
    for dsd in msg.data_structures:
        measures = dsd.measures.ids()
        for attribute in dsd.attributes:
            if attribute.attachment is AttachmentLevel.OBSERVATION and attribute.related_measures is None and measures:
                yield Change(
                    rule="fmr.related-measures",
                    urn=str(_urn(dsd)),
                    path=f"attributes[{attribute.id}].related_measures",
                    before=None,
                    after=", ".join(measures),
                    reason=(
                        "FMR serves an observation attribute with no measure relationship as related to every measure"
                    ),
                    edits=(),
                )


def _text_formats(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.monolingual` and `fmr.bare-text-format`, for each text format FMR serves changed."""
    for dsd in msg.data_structures:
        for dimension in dsd.dimensions:
            if isinstance(dimension.local_representation, Facet) and _bare(dimension.local_representation):
                yield _bare_change(_urn(dsd), f"dimensions[{dimension.id}].local_representation")
    for urn, path, representation in _representations(msg):
        if not isinstance(representation, Facet):
            continue
        if _bare(representation):
            yield _bare_change(urn, path)
        elif not representation.is_multilingual:
            yield Change(
                rule="fmr.monolingual",
                urn=str(urn),
                path=f"{path}.is_multilingual",
                before="False",
                after="True",
                reason="FMR drops a TextFormat's isMultiLingual='false', and 3.0 reads one with none as multilingual",
                edits=(),
            )


def _bare_change(urn: SdmxUrn[object], path: str) -> Change:
    return Change(
        rule="fmr.bare-text-format",
        urn=str(urn),
        path=path,
        before="Facet",
        after=None,
        reason="FMR drops a bare String TextFormat, multilingual or not, and serves no representation",
        edits=(),
    )


def _representations(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], str, object]]:
    """Each representation whose TextFormat can say isMultiLingual, with its artefact and path.

    A dimension's and a time dimension's cannot, and FMR serves those as sent.
    """
    for dsd in msg.data_structures:
        urn = _urn(dsd)
        for attribute in dsd.attributes:
            yield urn, f"attributes[{attribute.id}].local_representation", attribute.local_representation
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}].local_representation", measure.local_representation
    for msd in msg.metadata_structures:
        urn = _urn(msd)
        for path, attribute in _metadata_attributes(msd.attributes):
            yield urn, f"{path}.local_representation", attribute.local_representation
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}].core_representation", concept.core_representation


def _min_occurs(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.min-occurs`, for each metadata attribute FMR serves with a minimum of 1 for 0."""
    for msd in msg.metadata_structures:
        for path, attribute in _metadata_attributes(msd.attributes):
            representation = attribute.local_representation
            served_bare = representation is None or (isinstance(representation, Facet) and _bare(representation))
            if served_bare and attribute.min_occurs == 0 and attribute.max_occurs is None:
                yield Change(
                    rule="fmr.min-occurs",
                    urn=str(_urn(msd)),
                    path=f"{path}.min_occurs",
                    before="0",
                    after="1",
                    reason="FMR serves a metadata attribute with no representation at 0..unbounded as 1..unbounded",
                    edits=(),
                )


def _unbounded_occurs(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.unbounded-occurs`, for each component and concept whose unbounded maximum FMR serves as 1.

    The bounds are written on the representation, so one with none carries no
    bounds to lose.
    """
    for urn, path, representation, max_occurs in _bounded(msg):
        if max_occurs is None and representation is not None:
            yield Change(
                rule="fmr.unbounded-occurs",
                urn=str(urn),
                path=f"{path}.max_occurs",
                before=None,
                after="1",
                reason=(
                    "FMR serves a component's or a concept's maxOccurs='unbounded' as absent, which reads as 1: "
                    "the component stops being repeatable"
                ),
                edits=(),
            )


def _bounded(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], str, object, int | None]]:
    """Each DSD attribute, measure and concept, with its artefact, path, representation and maximum."""
    for dsd in msg.data_structures:
        urn = _urn(dsd)
        for attribute in dsd.attributes:
            yield urn, f"attributes[{attribute.id}]", attribute.local_representation, attribute.max_occurs
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}]", measure.local_representation, measure.max_occurs
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}]", concept.core_representation, concept.max_occurs


def _bare(facet: Facet) -> bool:
    """Whether *facet* writes as a TextFormat with nothing but isMultiLingual: a String with no facets."""
    return facet.type in {None, DataType.String} and attrs.evolve(facet, type=None) == Facet(
        is_multilingual=facet.is_multilingual
    )


def _metadata_attributes(
    attributes: Iterable[MetadataAttribute], path: str = "attributes"
) -> Iterator[tuple[str, MetadataAttribute]]:
    """Each metadata attribute and, depth first, its children, with its path as `sl.diff` writes it.

    A child's path runs through its parents: ``attributes[VAR].children[VAR_NOTES]``.
    """
    for attribute in attributes:
        where = f"{path}[{attribute.id}]"
        yield where, attribute
        yield from _metadata_attributes(attribute.children, f"{where}.children")


def _id_case(msg: StructureMessage) -> Iterator[Finding]:
    by_folded: dict[tuple[str, str, str, str], list[SdmxUrn[object]]] = {}
    for artefact in msg.all_artefacts():
        urn = _urn(artefact)
        by_folded.setdefault((urn.artefact_class, urn.agency, urn.id.upper(), urn.version), []).append(urn)
    for (_cls, _agency, upper, _version), urns in by_folded.items():
        if len(urns) > 1:
            shown = " and ".join(f"{urn.agency}:{urn.id}({urn.version})" for urn in urns)
            yield Blocked(
                rule="fmr.id-case-clash",
                urn=str(urns[0]),
                reason=(
                    f"FMR upper-cases ids, so {shown} are one artefact there, {upper}: at a legacy version the "
                    "second submission replaces the first, and at a final semantic one FMR refuses it; give one "
                    "of them another id with sl.rewrite"
                ),
            )
            continue
        (urn,) = urns
        if urn.id == upper:
            continue
        renamed = SdmxUrn[object](urn.package, urn.artefact_class, urn.agency, upper, urn.version)
        yield Question(
            key=f"fmr.id-case@{urn}",
            rule="fmr.id-case",
            urn=str(urn),
            question=(
                f"FMR stores {urn.agency}:{urn.id} as {upper}, and SDMX ids are case-sensitive, so a reference to "
                f"{urn.id} stops resolving. Rename it to {upper}?"
            ),
            options=(
                Option(
                    id="rename",
                    consequence=f"renamed to {upper}; references follow",
                    edits=(Move(old=urn, new=renamed),),
                ),
                Option(
                    id="accept",
                    consequence=(
                        f"sent as {urn.id}; FMR stores it as {upper}, and references to {urn.id} stop resolving"
                    ),
                    edits=(),
                    held_id=upper,
                ),
            ),
            recommended="rename",
        )
