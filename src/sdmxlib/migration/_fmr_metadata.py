"""The FMR rules for an artefact's metadata: links, annotation URLs, uri and isExternalReference.

Recorded by `bench/fmr/registry_rules.py` (``read-back-metadata`` and
``external-without-uri``), one variant per codelist, and checked at every
depth against the oracle's ``3.0-maximal`` load. FMR 12.5.0 keeps a link of
any other ``rel``, two of them included, and an artefact's ``structureURL``
and ``serviceURL``. It changes four things, wherever in an artefact they
appear:

- **fmr.metadata-link** (change, no edit): FMR drops every link whose
  ``rel`` is ``"metadata"``.
- **fmr.annotation-urls** (change, no edit): FMR keeps an annotation's last
  URL alone, and drops its language.
- **fmr.uri** (change, no edit): FMR drops an artefact's ``uri``, an MSD
  attribute list's and a DSD metadata attribute usage's. It keeps an
  item's, any other component's and a DSD component list's.
- **fmr.external-reference** (change, no edit): FMR serves
  ``isExternalReference="true"`` as false; it holds the content it was sent.
- **fmr.external-without-url** (question): FMR refuses an artefact that says
  it is external and gives no ``structureURL`` or ``serviceURL`` ("Structure
  declares itself as being externally referenced but does not supply a
  URI"), and with it every artefact of a message sent whole. ``internal``
  sends it as not external, as FMR would serve it; ``omit`` leaves it out;
  ``keep`` sends it to be refused. No option is recommended: whether the
  artefact holds its content, or is a stub of one held elsewhere, is the
  caller's to know.
"""

import re
from collections.abc import Iterator

from sdmxlib.migration._omit import LEFT_OUT
from sdmxlib.migration._types import (
    Blocked,
    Change,
    Omit,
    Option,
    Question,
    RuleEntry,
    SetField,
    asked,
    registry_change,
)
from sdmxlib.migration._walk import fields
from sdmxlib.model.annotations import Annotations
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.diff import member_key
from sdmxlib.model.link import Link
from sdmxlib.model.message import StructureMessage
from sdmxlib.model.ref import artefact_urn
from sdmxlib.model.urn import SdmxUrn

type Finding = Change | Question | Blocked

#: Where the metadata rules' behaviour was recorded.
_EVIDENCE = "bench/fmr/registry_rules.py (read-back-metadata, external-without-uri)"

#: The metadata rules, for `rules`.
CATALOGUE: tuple[RuleEntry, ...] = (
    registry_change(
        "fmr.metadata-link",
        "Metadata link dropped",
        "FMR drops every link whose relationship is metadata.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.annotation-urls",
        "Annotation URLs reduced to one",
        "FMR keeps only an annotation's last URL, without its language.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.uri",
        "Artefact URI dropped",
        "FMR drops the URI of an artefact, of a metadata structure's attribute list and of a metadata attribute usage.",
        _EVIDENCE,
    ),
    registry_change(
        "fmr.external-reference",
        "External reference flag cleared",
        "FMR serves an artefact marked as an external reference as not external, with the content it was sent.",
        _EVIDENCE,
    ),
    RuleEntry(
        id="fmr.external-without-url",
        title="External artefact with no URL",
        explanation="FMR refuses an artefact marked as an external reference that gives no URL to find it at.",
        produces=("question",),
        source="registry",
        options={
            "internal": "sent as not external, as FMR serves every external artefact it takes",
            "omit": LEFT_OUT,
            "keep": "sent, and refused by FMR",
        },
        evidence=_EVIDENCE,
    ),
)

#: Each rule here that asks, and the option ids its questions take.
QUESTIONS: dict[str, tuple[str, ...]] = asked(CATALOGUE)


#: The uris FMR drops: an artefact's own, an MSD attribute list's and a DSD's
#: metadata attribute usage's. It keeps an item's, any other component's and
#: a DSD component list's.
_DROPPED_URI = re.compile(r"uri|attribute_list_uri|metadata_attributes\[[^]]+\]\.uri")


def findings(msg: StructureMessage) -> Iterator[Finding]:
    """Every metadata finding for *msg*."""
    for artefact in msg.all_artefacts():
        urn = SdmxUrn.parse(str(artefact_urn(artefact)))
        yield from _external(artefact, urn)
        for path, name, value in fields(artefact, ""):
            yield from _field(urn, path, name, value)


def _field(urn: SdmxUrn[object], path: str, name: str, value: object) -> Iterator[Change]:
    """The read-back change FMR makes to one field, if any."""
    where = f"{path}.{name}".removeprefix(".")
    if isinstance(value, Annotations):
        for index, annotation in enumerate(value):
            urls = annotation.urls
            if len(urls) > 1:
                yield _change(
                    "fmr.annotation-urls",
                    urn,
                    f"{where}[{member_key(annotation, index)}].urls",
                    "FMR keeps an annotation's last URL alone",
                )
            elif len(urls) == 1 and urls[0].lang is not None:
                yield _change(
                    "fmr.annotation-urls",
                    urn,
                    f"{where}[{member_key(annotation, index)}].urls[0].lang",
                    "FMR drops an annotation URL's language",
                )
    elif name == "links" and _links(value) and any(link.rel == "metadata" for link in _links(value)):
        yield _change("fmr.metadata-link", urn, where, "FMR drops every link whose rel is 'metadata'")
    elif _DROPPED_URI.fullmatch(where) and isinstance(value, str):
        yield _change(
            "fmr.uri",
            urn,
            where,
            "FMR drops an artefact's uri, an MSD attribute list's and a metadata attribute usage's",
        )


def _external(artefact: MaintainableArtefact, urn: SdmxUrn[object]) -> Iterator[Finding]:
    if not artefact.is_external_reference:
        return
    if artefact.structure_url is not None or artefact.service_url is not None:
        yield _change(
            "fmr.external-reference",
            urn,
            "is_external_reference",
            "FMR serves isExternalReference='true' as false: it holds the content it was sent",
        )
        return
    yield Question(
        key=f"fmr.external-without-url@{urn}",
        rule="fmr.external-without-url",
        urn=str(urn),
        question=(
            f"{urn.agency}:{urn.id} says it is external and gives no structureURL or serviceURL, which FMR refuses, "
            "with every artefact of a message sent whole. Send it as not external?"
        ),
        options=(
            Option(
                id="internal",
                consequence="sent as not external, as FMR serves every external artefact it takes",
                edits=(SetField(urn=urn, name="is_external_reference", value=False),),
            ),
            Option(id="omit", consequence=LEFT_OUT, edits=(Omit(urn=urn, referrers=True),)),
            Option(id="keep", consequence="sent, and refused by FMR", edits=(), refuses=(str(urn),)),
        ),
        recommended=None,
    )


def _change(rule: str, urn: SdmxUrn[object], path: str, reason: str) -> Change:
    return Change(rule=rule, urn=str(urn), path=path, before=None, after=None, reason=reason, edits=())


def _links(value: object) -> tuple[Link, ...]:
    if isinstance(value, tuple):
        return tuple(link for link in value if isinstance(link, Link))
    return ()
