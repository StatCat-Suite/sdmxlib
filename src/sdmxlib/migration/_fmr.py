"""The FMR rules of a migration: what Fusion Metadata Registry 12.5.0 does beyond the XSD (GH-399).

Each rule states a behaviour recorded against FMR 12.5.0 by
`bench/fmr/registry_rules.py` and replayed by
`tests/integration/test_fmr_registry_rules.py`, so the plan predicts what FMR
will do before anything is sent:

- **fmr.actual-constraint** (question): FMR refuses every `Actual`
  DataConstraint ("Submission of DataConstraints with Role specified as
  'Actual' is not supported"). Left out (recommended), or kept and refused.
- **fmr.next-major** (question): FMR judges each final version of a codelist
  against the final version before it, and refuses a later one that removes
  codes short of the next major ("Version is lower then the expected
  version of 2.0.0"); it takes one at that major or past it, which asks
  nothing. Moved to that major (recommended), which overrides the version
  rule's move; or the earlier version left out; or kept and refused.
  Blocked when another version the message holds is already that major.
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
  or not, from each of those four places, so the representation is served
  as none. A String with a facet, such as a length, is served as sent.
- **fmr.min-occurs** (change, no edit): FMR serves a metadata attribute it
  holds with no representation, sent so or by ``fmr.bare-text-format``, at
  ``0..unbounded`` as ``1..unbounded``. Every other recorded bound, ``0..1``
  to ``2..5``, is served as sent when written as `Target.fmr` writes it,
  with ``maxOccurs`` stated: FMR reads an absent one as unbounded.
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
in `migration._fmr_details`; all run here.

`Target.fmr` also allows the deviation FMR shares with .Stat NSI: a code whose
parent is not an NCName (``non-ncname-parent``), which FMR accepts and serves
in SDMX-ML 3.0.0 though the XSD forbids it.
"""

import re
from collections.abc import Iterable, Iterator
from itertools import pairwise

import attrs

from sdmxlib.migration import _fmr_constraints, _fmr_details, _fmr_metadata, _fmr_time
from sdmxlib.migration._types import Blocked, Change, Move, Omit, Option, Question, Target
from sdmxlib.model.codelist import Codelist
from sdmxlib.model.constraint import ConstraintType
from sdmxlib.model.datastructure import AttachmentLevel
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.metadatastructure import MetadataAttribute
from sdmxlib.model.ref import SupportsUrn, artefact_urn
from sdmxlib.model.representation import DataType, Facet
from sdmxlib.model.urn import SdmxUrn
from sdmxlib.model.version import version_key

type Finding = Change | Question | Blocked

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = {
    "fmr.actual-constraint": ("omit", "keep"),
    "fmr.next-major": ("major", "omit-earlier", "keep"),
    "fmr.id-case": ("rename", "accept"),
}

_LEGACY = re.compile(r"^(0|[1-9]\d*)(\.(0|[1-9]\d*))?$")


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
                Option(id="keep", consequence="sent, and refused by FMR", edits=()),
            ),
            recommended="omit",
        )


def _final_semantic(codelist: Codelist) -> str | None:
    """The 3.x version a codelist moves to as a final one, or None when it is not final."""
    version = codelist.version
    if _LEGACY.match(version):
        if not codelist.legacy_is_final:
            return None
        parts = version.split(".")
        return ".".join([*parts, *["0"] * (3 - len(parts))])
    if "-" in version or codelist.legacy_is_final is False:
        return None
    return version


def _next_major(msg: StructureMessage) -> Iterator[Finding]:
    by_identity: dict[tuple[str, str], list[tuple[str, Codelist]]] = {}
    for codelist in msg.codelists:
        semantic = _final_semantic(codelist)
        if semantic is not None:
            by_identity.setdefault((codelist.agency_id, codelist.id), []).append((semantic, codelist))
    for finals in by_identity.values():
        ordered = sorted(finals, key=lambda pair: version_key(pair[0]))
        held = {semantic for semantic, _ in ordered}
        for (before_version, before), (version, codelist) in pairwise(ordered):
            removed = sorted(set(before.codes.ids()) - set(codelist.codes.ids()))
            if not removed or version_key(version) >= version_key(_major_after(before_version)):
                continue
            yield _next_major_finding(before, before_version, codelist, version, removed, held)


def _major_after(version: str) -> str:
    """The next major after the semantic *version*, such as ``2.0.0`` after ``1.4.2``."""
    return f"{int(version.split('.', 1)[0]) + 1}.0.0"


def _next_major_finding(
    before: Codelist, before_version: str, codelist: Codelist, version: str, removed: list[str], held: set[str]
) -> Finding:
    urn, earlier = _urn(codelist), _urn(before)
    major = _major_after(before_version)
    shown = ", ".join(removed[:3]) + (f" and {len(removed) - 3} more" if len(removed) > 3 else "")
    if major in held:
        return Blocked(
            rule="fmr.next-major",
            urn=str(urn),
            reason=(
                f"{codelist.id} {version} removes {shown} from {before_version}, so FMR expects {major}, "
                f"which the message already holds; renumber the versions with sl.rewrite"
            ),
        )
    return Question(
        key=f"fmr.next-major@{urn}",
        rule="fmr.next-major",
        urn=str(urn),
        question=(
            f"{urn.agency}:{codelist.id} {version} removes {shown} from the final {before_version} before it, "
            f"and FMR refuses that short of the next major, {major}. What should it be?"
        ),
        options=(
            Option(
                id="major",
                consequence=f"moves to {major}; references follow",
                edits=(Move(old=urn, new=SdmxUrn[object](urn.package, urn.artefact_class, urn.agency, urn.id, major)),),
            ),
            Option(id="omit-earlier", consequence=f"{before_version} is left out", edits=(Omit(urn=earlier),)),
            Option(id="keep", consequence=f"stays {version}, and FMR refuses it", edits=()),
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
    for urn, path, representation in _representations(msg):
        if not isinstance(representation, Facet):
            continue
        if _bare(representation):
            yield Change(
                rule="fmr.bare-text-format",
                urn=str(urn),
                path=path,
                before="Facet",
                after=None,
                reason="FMR drops a bare String TextFormat, multilingual or not, and serves no representation",
                edits=(),
            )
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


def _representations(msg: StructureMessage) -> Iterator[tuple[SdmxUrn[object], str, object]]:
    """Each representation whose TextFormat can say isMultiLingual, with its artefact and path.

    A dimension's and a time dimension's cannot, and FMR serves those as sent.
    """
    for dsd in msg.data_structures:
        urn = _urn(dsd)
        for attribute in dsd.attributes:
            yield urn, f"attributes[{attribute.id}].representation", attribute.representation
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}].representation", measure.representation
    for msd in msg.metadata_structures:
        urn = _urn(msd)
        for attribute in _every_attribute(msd.attributes):
            yield urn, f"attributes[{attribute.id}].representation", attribute.representation
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}].core_representation", concept.core_representation


def _min_occurs(msg: StructureMessage) -> Iterator[Finding]:
    """`fmr.min-occurs`, for each metadata attribute FMR serves with a minimum of 1 for 0."""
    for msd in msg.metadata_structures:
        for attribute in _every_attribute(msd.attributes):
            representation = attribute.representation
            served_bare = representation is None or (isinstance(representation, Facet) and _bare(representation))
            if served_bare and attribute.min_occurs == 0 and attribute.max_occurs is None:
                yield Change(
                    rule="fmr.min-occurs",
                    urn=str(_urn(msd)),
                    path=f"attributes[{attribute.id}].min_occurs",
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
            yield urn, f"attributes[{attribute.id}]", attribute.representation, attribute.max_occurs
        for measure in dsd.measures:
            yield urn, f"measures[{measure.id}]", measure.representation, measure.max_occurs
    for scheme in msg.concept_schemes:
        urn = _urn(scheme)
        for concept in scheme.concepts:
            yield urn, f"concepts[{concept.id}]", concept.core_representation, concept.max_occurs


def _bare(facet: Facet) -> bool:
    """Whether *facet* writes as a TextFormat with nothing but isMultiLingual: a String with no facets."""
    return facet.type in {None, DataType.String} and attrs.evolve(facet, type=None) == Facet(
        is_multilingual=facet.is_multilingual
    )


def _every_attribute(attributes: Iterable[MetadataAttribute]) -> Iterator[MetadataAttribute]:
    """Each metadata attribute and, depth first, its children."""
    for attribute in attributes:
        yield attribute
        yield from _every_attribute(attribute.children)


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
                ),
            ),
            recommended="rename",
        )
