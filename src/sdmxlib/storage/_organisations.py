"""Where each organisation scheme stores its items.

The five organisation schemes store their items in five tables with the same
columns, but for the names of the URN and id columns; an organisation unit's
table adds ``parent_id``. `OrganisationTable` names those columns once, and
the shared writer (`writers`) and reader (`readers`) take one.
"""

from typing import NamedTuple


class OrganisationTable(NamedTuple):
    """The item table of one organisation scheme, and the names its rows use."""

    #: The scheme's ``artefact_type`` in ``sdmx.artefact``.
    scheme: str
    #: The SDMX class of one item, which its URN names.
    item: str
    table: str
    urn_column: str
    id_column: str
    #: Whether the table has a ``parent_id`` column.
    has_parent: bool = False

    @property
    def item_columns(self) -> list[str]:
        """The columns that describe one item, in the order the writer and reader use."""
        parent = ["parent_id"] if self.has_parent else []
        return [self.urn_column, self.id_column, *parent, "name", "description", "uri"]


AGENCIES = OrganisationTable("AgencyScheme", "Agency", "agency", "agency_urn", "agency_id")
DATA_PROVIDERS = OrganisationTable("DataProviderScheme", "DataProvider", "data_provider", "provider_urn", "provider_id")
# The decision is in #315.
#: A table of its own rather than rows in `data_provider`; the
#: `metadata_provider` DDL says why.
METADATA_PROVIDERS = OrganisationTable(
    "MetadataProviderScheme", "MetadataProvider", "metadata_provider", "provider_urn", "provider_id"
)
DATA_CONSUMERS = OrganisationTable("DataConsumerScheme", "DataConsumer", "data_consumer", "consumer_urn", "consumer_id")
ORGANISATION_UNITS = OrganisationTable(
    "OrganisationUnitScheme", "OrganisationUnit", "organisation_unit", "unit_urn", "unit_id", has_parent=True
)
