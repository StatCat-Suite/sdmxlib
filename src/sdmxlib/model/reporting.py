"""ReportingTaxonomy and ReportingCategory: the parts a reporting framework asks for ([GH-24](https://github.com/StatCat-Suite/sdmxlib/issues/24))."""

from datetime import datetime
from typing import ClassVar, override

from attrs import field, frozen

from sdmxlib._time import as_utc
from sdmxlib.model._invariants import enforce
from sdmxlib.model._items import item_ref
from sdmxlib.model._refshape import derived_view
from sdmxlib.model._rules import id_type, maintained_by, named, version_type
from sdmxlib.model._tree import PathIndex, PathNavigation
from sdmxlib.model.annotations import Annotations
from sdmxlib.model.base import MaintainableArtefact, NameableArtefact
from sdmxlib.model.collections import ItemList, to_itemlist
from sdmxlib.model.istring import InternationalString
from sdmxlib.model.link import Link, to_links
from sdmxlib.model.organisation import Agency, _to_agency, _to_annotations, _to_istring
from sdmxlib.model.ref import Ref, refuse_urn_text, to_refs
from sdmxlib.model.urn import ParsesUrn

#: What a category's `structures` may name: the IM's `StructuralMetadata`, a structure.
STRUCTURES: tuple[str, ...] = ("DataStructure", "MetadataStructure")
#: What a category's `flows` may name: the IM's `ProvisioningMetadata`, a structure usage.
FLOWS: tuple[str, ...] = ("Dataflow", "Metadataflow")


@frozen(unsafe_hash=False)
class ReportingCategory(NameableArtefact, ParsesUrn):
    """One part of a reporting framework: the structures, or the flows, it groups.

    Categories nest, as a category scheme's do. A category names data and
    metadata structures (``StructuralMetadata``) or dataflows and
    metadataflows (``ProvisioningMetadata``), one kind or the other.

    Attributes:
        id: Its id.
        name: Its name.
        description: Its description.
        categories: The categories nested in it.
        structures: The data and metadata structures it groups.
        flows: The dataflows and metadataflows it groups.
        annotations: Its annotations.
        uri: SDMX ``@uri``.
        links: SDMX 3.x's ``<com:Link>`` elements.
    """

    sdmx_package: ClassVar[str] = "categoryscheme"
    sdmx_class: ClassVar[str] = "ReportingCategory"

    id: str = field(validator=id_type)
    name: InternationalString = field(converter=_to_istring, validator=named, kw_only=True)
    description: InternationalString = field(factory=InternationalString, converter=_to_istring)
    categories: ItemList[ReportingCategory] = field(factory=ItemList, converter=to_itemlist)
    structures: tuple[Ref[object], ...] = field(factory=tuple, converter=to_refs, validator=refuse_urn_text)
    flows: tuple[Ref[object], ...] = field(factory=tuple, converter=to_refs, validator=refuse_urn_text)
    annotations: Annotations = field(factory=Annotations, converter=_to_annotations)
    uri: str | None = None
    links: tuple[Link, ...] = field(factory=tuple, converter=to_links)

    def __attrs_post_init__(self) -> None:
        """``ReportingCategoryType`` is a choice of structures or flows, each of two classes.

        Raises:
            ValueError: If the category names both, or names something else
                under either.
        """
        if self.structures and self.flows:
            msg = (
                f"reporting category {self.id!r} names both structures and flows; "
                "SDMX allows one or the other (ReportingCategoryType's choice)"
            )
            raise ValueError(msg)
        for name, refs, allowed in (("structures", self.structures, STRUCTURES), ("flows", self.flows, FLOWS)):
            for ref in refs:
                if ref.urn.artefact_class not in allowed:
                    msg = (
                        f"reporting category {self.id!r} names a {ref.urn.artefact_class} under {name}; "
                        f"SDMX allows {' or '.join(allowed)} there"
                    )
                    raise ValueError(msg)


@frozen(unsafe_hash=False)
class ReportingTaxonomy(MaintainableArtefact, PathNavigation[ReportingCategory]):
    """A scheme of reporting categories: how a reporting framework is composed.

    Example:
        ReportingTaxonomy(
            id="RT", maintainer="AG", name={"en": "Quarterly report"},
            categories=[ReportingCategory(id="BOP", name={"en": "Balance of payments"}, flows=[sl.Ref.to(flow)])],
        )

    Attributes:
        id: Its id.
        maintainer: Its agency.
        version: Its version.
        name: Its name.
        description: Its description.
        legacy_is_final: SDMX 2.1's ``isFinal``, kept only where it disagrees
            with the version.
        categories: Its top-level categories.
        annotations: Its annotations.
        valid_from: When it starts to apply.
        valid_to: When it stops applying.
        uri: SDMX ``@uri``.
        links: SDMX 3.x's ``<com:Link>`` elements.
        is_external_reference: SDMX ``@isExternalReference``.
        service_url: SDMX ``@serviceURL``.
        structure_url: SDMX ``@structureURL``.
        is_partial_language: SDMX 3.1 ``@isPartialLanguage``.
        is_partial: SDMX ``@isPartial``: the scheme holds a subset of its categories.
    """

    sdmx_package: ClassVar[str] = "categoryscheme"
    sdmx_class: ClassVar[str] = "ReportingTaxonomy"
    msg_field: ClassVar[str] = "reporting_taxonomies"

    id: str = field(validator=id_type)
    maintainer: Agency = field(converter=_to_agency, validator=maintained_by)
    version: str = field(default="1.0", validator=version_type)
    name: InternationalString = field(converter=_to_istring, validator=named, kw_only=True)
    description: InternationalString = field(factory=InternationalString, converter=_to_istring)
    legacy_is_final: bool | None = None
    categories: ItemList[ReportingCategory] = field(factory=ItemList, converter=to_itemlist)
    annotations: Annotations = field(factory=Annotations, converter=_to_annotations)
    valid_from: datetime | None = field(default=None, converter=as_utc)
    valid_to: datetime | None = field(default=None, converter=as_utc)
    uri: str | None = None
    links: tuple[Link, ...] = field(factory=tuple, converter=to_links)
    is_external_reference: bool = False
    service_url: str | None = None
    structure_url: str | None = None
    is_partial_language: bool = False
    is_partial: bool = False
    _tree: PathIndex[ReportingCategory] = field(init=False, repr=False, eq=False, metadata=derived_view())

    def ref_to(self, path: str) -> Ref[ReportingCategory]:
        """A resolved `Ref` to a category in this taxonomy, by its dotted path.

        Raises:
            KeyError: If no category has this path.
        """
        return item_ref(self, path, ReportingCategory)

    def __attrs_post_init__(self) -> None:
        # Construction, not mutation: the one write a frozen class makes to itself (#492).
        object.__setattr__(self, "_tree", PathIndex(self.categories, lambda c: c.categories))
        # Its whole-artefact rules, once the index they read is built (#492).
        enforce(self)

    @property
    @override
    def _paths(self) -> PathIndex[ReportingCategory]:
        return self._tree

    def roots(self) -> ItemList[ReportingCategory]:
        """Its top-level categories."""
        return self.categories
