"""Unit tests for RestRegistry — no HTTP."""

from http.cookiejar import CookieJar
from typing import Literal

import httpx2
import pytest

import sdmxlib as sl
from sdmxlib.api.client import SdmxClient
from sdmxlib.api.providers import Provider, ProviderInfo
from sdmxlib.api.resources import RESOURCES_21, RESOURCES_30
from sdmxlib.api.session import Completeness
from sdmxlib.model.base import MaintainableArtefact
from sdmxlib.model.in_memory_registry import InMemoryRegistry
from tests.support.narrow import present

pytestmark = pytest.mark.unit

_ENDPOINT = "https://data-api.ecb.europa.eu/service"


def test_rest_registry_registry_starts_empty():
    with sl.RestRegistry(_ENDPOINT) as reg:
        assert len(reg.registry) == 0


def test_rest_registry_registry_is_same_instance():
    """registry property returns the same object on every call."""
    with sl.RestRegistry(_ENDPOINT) as reg:
        assert reg.registry is reg.registry


# ── Provider entries ──────────────────────────────────────────────────────────


def test_provider_ecb_is_provider_info():
    assert isinstance(Provider.ECB, ProviderInfo)


def test_provider_ecb_url():
    assert Provider.ECB.url == "https://data-api.ecb.europa.eu/service"


def test_provider_ecb_api_version():
    assert Provider.ECB.api == "2.1"


def test_provider_sdmx_global_api_version():
    assert Provider.SDMX_GLOBAL.api == "3.0"


def test_provider_subscript_access():
    assert Provider["ECB"] is Provider.ECB


def test_provider_subscript_missing():
    with pytest.raises(KeyError, match="UNKNOWN"):
        Provider["UNKNOWN"]


# ── RestRegistry accepts ProviderInfo ─────────────────────────────────────────


def test_rest_registry_accepts_provider_info():
    with sl.RestRegistry(Provider.ECB) as reg:
        assert isinstance(reg.registry, InMemoryRegistry)


def test_rest_registry_provider_info_overrides_api():
    """When a ProviderInfo is passed, its api field is used (not the default)."""
    # SDMX_GLOBAL has api="3.0"; construct and verify no error raised
    with sl.RestRegistry(Provider.SDMX_GLOBAL) as reg:
        assert isinstance(reg.registry, InMemoryRegistry)


# ── id + store ───────────────────────────────────────────────────────


def test_provider_carries_id():
    assert Provider.ECB.id == "ECB"
    assert Provider.SDMX_GLOBAL.id == "SDMX_GLOBAL"


def test_rest_registry_id_picked_up_from_provider():
    with sl.RestRegistry(Provider.ECB) as reg:
        assert reg.id == "ECB"


def test_rest_registry_explicit_id_wins_over_provider():
    with sl.RestRegistry(Provider.ECB, id="MY_ECB") as reg:
        assert reg.id == "MY_ECB"


def test_rest_registry_id_none_for_raw_url():
    with sl.RestRegistry(_ENDPOINT) as reg:
        assert reg.id is None


def test_store_requires_id():
    """A bare URL endpoint with store must supply id."""
    from sdmxlib.local import LocalRegistry

    with LocalRegistry(":memory:") as local, pytest.raises(ValueError, match="id"):
        sl.RestRegistry(_ENDPOINT, store=local).close()


def test_local_cache_serves_pinned_fetch_without_http(monkeypatch: pytest.MonkeyPatch):
    """A pinned URN already in the local store is served without HTTP.

    The plan goal: 'warmed federated paths match local-only latency.'
    """
    from sdmxlib.local import LocalRegistry
    from sdmxlib.model.codelist import Code, Codelist
    from sdmxlib.model.istring import InternationalString
    from sdmxlib.model.message import StructureMessage

    cl = Codelist(
        id="CL_FREQ",
        maintainer="ECB",
        version="1.0",
        name=InternationalString(en="Frequency"),
        codes=[Code(id="A", name=InternationalString(en="Annual"))],
    )

    call_count = {"n": 0}

    def _fake_get_artefact(self: SdmxClient, *args: object, **kwargs: object) -> StructureMessage:
        call_count["n"] += 1
        return StructureMessage(codelists=[cl])

    # The `get` path fetches through `get_artefact_if_changed`, which may
    # answer NOT_MODIFIED where the unconditional sibling cannot (#339).
    monkeypatch.setattr(SdmxClient, "get_artefact_if_changed", _fake_get_artefact)

    with LocalRegistry(":memory:") as local:
        # First fetch: HTTP, materialised through.
        with sl.RestRegistry(Provider.ECB, store=local) as reg:
            reg.get(Codelist.urn_for(agency="ECB", id="CL_FREQ", version="1.0"))
        assert call_count["n"] == 1

        # Second RestRegistry instance pointing to the same local store —
        # cold Session but warm local cache. Fetch must NOT hit HTTP.
        with sl.RestRegistry(Provider.ECB, store=local) as reg:
            result = reg.get(Codelist.urn_for(agency="ECB", id="CL_FREQ", version="1.0"))
        assert call_count["n"] == 1  # no extra HTTP call
        assert result is not None
        assert result.id == "CL_FREQ"


def test_local_cache_skipped_for_latest_urn(monkeypatch: pytest.MonkeyPatch):
    """A 'latest' URN re-fetches even when cached locally — version is under-specified."""
    from sdmxlib.local import LocalRegistry
    from sdmxlib.model.codelist import Code, Codelist
    from sdmxlib.model.istring import InternationalString
    from sdmxlib.model.message import StructureMessage

    cl = Codelist(
        id="CL_FREQ",
        maintainer="ECB",
        version="1.0",
        name=InternationalString(en="Frequency"),
        codes=[Code(id="A", name=InternationalString(en="Annual"))],
    )

    call_count = {"n": 0}

    def _fake_get_artefact(self: SdmxClient, *args: object, **kwargs: object) -> StructureMessage:
        call_count["n"] += 1
        return StructureMessage(codelists=[cl])

    # The `get` path fetches through `get_artefact_if_changed`, which may
    # answer NOT_MODIFIED where the unconditional sibling cannot (#339).
    monkeypatch.setattr(SdmxClient, "get_artefact_if_changed", _fake_get_artefact)

    with LocalRegistry(":memory:") as local:
        with sl.RestRegistry(Provider.ECB, store=local) as reg:
            reg.get(Codelist.urn_for(agency="ECB", id="CL_FREQ", version="1.0"))
        assert call_count["n"] == 1

        # Same content but URN says "latest" — must hit HTTP again.
        with sl.RestRegistry(Provider.ECB, store=local) as reg:
            reg.get(Codelist.urn_for(agency="ECB", id="CL_FREQ", version="latest"))
        assert call_count["n"] == 2


def test_store_writes_through_with_source_tag(monkeypatch: pytest.MonkeyPatch):
    """A successful fetch is written into the local store with source_registry=id."""
    from sdmxlib.local import LocalRegistry
    from sdmxlib.model.codelist import Code, Codelist
    from sdmxlib.model.istring import InternationalString
    from sdmxlib.model.message import StructureMessage

    cl = Codelist(
        id="CL_FREQ",
        maintainer="ECB",
        version="1.0",
        name=InternationalString(en="Frequency"),
        codes=[Code(id="A", name=InternationalString(en="Annual"))],
    )
    fake_msg = StructureMessage(codelists=[cl])

    def _fake_get_artefact(self: SdmxClient, *args: object, **kwargs: object) -> StructureMessage:
        return fake_msg

    # The `get` path fetches through `get_artefact_if_changed`, which may
    # answer NOT_MODIFIED where the unconditional sibling cannot (#339).
    monkeypatch.setattr(SdmxClient, "get_artefact_if_changed", _fake_get_artefact)

    with LocalRegistry(":memory:") as local, sl.RestRegistry(Provider.ECB, store=local) as reg:
        reg.get(Codelist.urn_for(agency="ECB", id="CL_FREQ", version="1.0"))
        # Artefact appears in the local store with the source tag
        cur = local._cursor
        row = present(cur).execute("SELECT source_registry FROM artefact WHERE artefact_type = 'Codelist'").fetchone()
        assert row == ("ECB",)


# ── SdmxClient URL building ───────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("endpoint", "api", "artefact_class", "agency", "resource_id", "version", "expected"),
    [
        pytest.param(
            "https://example.com/service",
            "2.1",
            "DataStructure",
            "ECB",
            "ECB_EXR1",
            "latest",
            "https://example.com/service/datastructure/ECB/ECB_EXR1/latest",
            id="v21",
        ),
        pytest.param(
            "https://example.com/sdmx/v2",
            "3.0",
            "DataStructure",
            "ECB",
            "ECB_EXR1",
            "latest",
            "https://example.com/sdmx/v2/structure/datastructure/ECB/ECB_EXR1/~",
            id="v30_latest",
        ),
        pytest.param(
            "https://example.com/sdmx/v2",
            "3.0",
            "Codelist",
            "BIS",
            "CL_FREQ",
            "1.0",
            "https://example.com/sdmx/v2/structure/codelist/BIS/CL_FREQ/1.0",
            id="v30_explicit_version",
        ),
    ],
)
def test_client_resource_url(
    endpoint: str, api: str, artefact_class: str, agency: str, resource_id: str, version: str, expected: str
):
    client = SdmxClient(endpoint, api=api)
    url = client._resource_url(artefact_class, agency, resource_id, version)
    assert url == expected
    client.close()


def test_client_v21_collection_url():
    client = SdmxClient("https://example.com/service", api="2.1")
    url = client._collection_url("Dataflow", "ECB")
    assert url == "https://example.com/service/dataflow/ECB"
    client.close()


@pytest.mark.parametrize(
    ("endpoint", "api", "expected"),
    [
        pytest.param("https://example.com/service", "2.1", "https://example.com/service/dataflow/all", id="v21"),
        pytest.param(
            "https://example.com/sdmx/v2", "3.0", "https://example.com/sdmx/v2/structure/dataflow/*", id="v30"
        ),
    ],
)
def test_client_collection_url_with_no_agency(endpoint: str, api: str, expected: str):
    client = SdmxClient(endpoint, api=api)
    url = client._collection_url("Dataflow", None)
    assert url == expected
    client.close()


def test_a_data_provider_scheme_is_requested_as_dataproviderscheme():
    """A data provider scheme is requested as `dataproviderscheme`; a registry refused
    `dataproviderorganisationscheme` with a 422."""
    # Regression: GH-465.
    with SdmxClient("https://example.com/sdmx/v2", api="3.0") as v3:
        url = v3._resource_url("DataProviderScheme", "IMF", "DATA_PROVIDERS", "1.0")
        assert url == "https://example.com/sdmx/v2/structure/dataproviderscheme/IMF/DATA_PROVIDERS/1.0"
    with SdmxClient("https://example.com/service", api="2.1") as v1:
        url = v1._resource_url("DataProviderScheme", "IMF", "DATA_PROVIDERS", "1.0")
        assert url == "https://example.com/service/dataproviderscheme/IMF/DATA_PROVIDERS/1.0"


def test_a_data_constraint_is_a_contentconstraint_on_the_21_api():
    with SdmxClient("https://example.com/service", api="2.1") as v1:
        assert v1._collection_url("DataConstraint", "ECB") == "https://example.com/service/contentconstraint/ECB"
    with SdmxClient("https://example.com/sdmx/v2", api="3.0") as v3:
        assert v3._collection_url("DataConstraint", "ECB") == "https://example.com/sdmx/v2/structure/dataconstraint/ECB"


#: The modelled maintainables one REST generation has no resource for. Exact,
#: so a class moving in or out of either API fails here.
_ONLY_21 = frozenset({"AttachmentConstraint", "HierarchicalCodelist", "StructureSet"})
_ONLY_30 = frozenset(
    {
        "CategorySchemeMap",
        "ConceptSchemeMap",
        "Hierarchy",
        "HierarchyAssociation",
        "MetadataProviderScheme",
        "MetadataProvisionAgreement",
        "OrganisationSchemeMap",
        "RepresentationMap",
        "ReportingTaxonomyMap",
        "StructureMap",
        "ValueList",
    }
)


def _modelled_structure_classes() -> set[str]:
    """Every public concrete maintainable's SDMX class, less MetadataSet (served under /metadata).

    A concrete class assigns `sdmx_class`; an abstract base only declares it.
    """
    names = {
        cls.sdmx_class
        for cls in vars(sl).values()
        if isinstance(cls, type) and issubclass(cls, MaintainableArtefact) and "sdmx_class" in vars(cls)
    }
    return names - {"MetadataSet"}


@pytest.mark.parametrize(
    ("api", "endpoint", "spec", "absent"),
    [
        ("2.1", "https://example.com/service", RESOURCES_21, _ONLY_30),
        ("3.0", "https://example.com/sdmx/v2", RESOURCES_30, _ONLY_21),
    ],
)
def test_every_modelled_class_requests_a_resource_its_api_names(
    api: Literal["2.1", "3.0"], endpoint: str, spec: tuple[str, ...], absent: frozenset[str]
):
    """Each class's path is a resource the REST spec lists, or the class is absent there."""
    classes = _modelled_structure_classes()
    assert absent <= classes, f"{sorted(absent - classes)} are no longer modelled"
    with SdmxClient(endpoint, api=api) as client:
        wrong = {cls: client._resource_path(cls) for cls in classes - absent if client._resource_path(cls) not in spec}
        assert wrong == {}
        named = {cls for cls in absent if client._resource_path(cls) in spec}
        assert named == set(), f"{sorted(named)} have a {api} resource; take them off the absent list"


# ── Forwarded httpx2 options ───────────────────────────────────────────────────
#
# HttpxOptions must not narrow below httpx2's own parameter types: sdmxlib never
# reads these values, and httpx2 normalises them at construction, so every
# spelling httpx2 accepts has to reach it unchanged. Written as separate literal
# call sites rather than a parametrize list, which would erase the argument
# types to `object` and need a suppression per call. As literals they also
# type-check against the declared shape under `basedpyright tests/...` — though
# note both checkers are scoped to `src` in the default gate, so the runtime
# assertions are what CI actually enforces.


def test_client_forwards_every_params_spelling():
    expected = httpx2.QueryParams({"detail": "full"})
    clients = [
        SdmxClient(_ENDPOINT, params={"detail": "full"}),
        SdmxClient(_ENDPOINT, params=[("detail", "full")]),
        SdmxClient(_ENDPOINT, params=(("detail", "full"),)),
        SdmxClient(_ENDPOINT, params="detail=full"),
        SdmxClient(_ENDPOINT, params=b"detail=full"),
        SdmxClient(_ENDPOINT, params=httpx2.QueryParams({"detail": "full"})),
    ]
    for client in clients:
        assert client._client.params == expected
        client.close()


def test_client_forwards_non_str_param_values():
    """httpx2 accepts int/bool/None and sequences; the shape must not reject them."""
    client = SdmxClient(_ENDPOINT, params={"limit": 100, "refs": ["parents", "children"]})
    assert client._client.params == httpx2.QueryParams({"limit": 100, "refs": ["parents", "children"]})
    client.close()


def test_client_forwards_every_cookies_spelling():
    clients = [
        SdmxClient(_ENDPOINT, cookies={"session": "abc"}),
        SdmxClient(_ENDPOINT, cookies=[("session", "abc")]),
        SdmxClient(_ENDPOINT, cookies=CookieJar()),
        SdmxClient(_ENDPOINT, cookies=httpx2.Cookies({"session": "abc"})),
    ]
    for client in clients:
        assert isinstance(client._client.cookies, httpx2.Cookies)
        client.close()


@pytest.mark.parametrize(
    ("api", "url"),
    [
        ("2.1", "https://fmr.example.org/sdmx/v2/codelist/AG/CL/1.0.0"),
        ("3.0", "https://fmr.example.org/sdmx/v2/structure/codelist/AG/CL/1.0.0"),
    ],
)
def test_fmr_registry_reads_through_the_api_it_is_given(api: str, url: str):
    """FMR serves 3.0 at /sdmx/v2, which reads a migration back as it was sent."""
    with sl.FmrRegistry("https://fmr.example.org/sdmx/v2", api=api) as fmr:
        assert fmr._client._resource_url("Codelist", "AG", "CL", "1.0.0") == url


@pytest.mark.parametrize(
    ("endpoint", "url"),
    [
        pytest.param(None, "https://registry.sdmx.org/sdmx/v2/structure/codelist/AG/CL/1.0.0", id="default"),
        pytest.param(
            "https://fmr.example.org/sdmx/v2/",
            "https://fmr.example.org/sdmx/v2/structure/codelist/AG/CL/1.0.0",
            id="v2-slash",
        ),
        pytest.param(
            "https://fmr.example.org/ws/public/sdmxapi/rest",
            "https://fmr.example.org/ws/public/sdmxapi/rest/codelist/AG/CL/1.0.0",
            id="sdmxapi-rest",
        ),
    ],
)
def test_fmr_registry_reads_the_api_its_endpoint_path_serves(endpoint: str | None, url: str):
    """Without `api=`, an FMR endpoint under /sdmx/v2 is read as 3.0 and any other as 2.1."""
    registry = sl.FmrRegistry() if endpoint is None else sl.FmrRegistry(endpoint)
    with registry as fmr:
        assert fmr._client._resource_url("Codelist", "AG", "CL", "1.0.0") == url


def _refusals(*urns: sl.SdmxUrn[object]) -> sl.StructureMessage:
    return sl.StructureMessage(
        refused=tuple(sl.Refusal(artefact_class=urn.artefact_class, urn=str(urn), reason="bad") for urn in urns)
    )


def test_a_lookup_reads_only_the_asked_artefacts_refusals(monkeypatch: pytest.MonkeyPatch):
    """With 500 other artefacts refused, a lookup parses the asked one's two refusals and no more."""
    others = [sl.Codelist.urn_for(agency="ECB", id=f"CL_{n}", version="1.0") for n in range(500)]
    mine = [sl.Codelist.urn_for(agency="ECB", id="CL_MINE", version=v) for v in ("1.0", "2.0")]
    with sl.RestRegistry("https://example.test/service", id="ECB") as reg:
        reg._absorb(_refusals(*others, *mine), completeness=Completeness.UNRESOLVED)
        parsed: list[str] = []
        real = sl.SdmxUrn.parse

        def counting(text: str) -> sl.SdmxUrn[object]:
            parsed.append(text)
            return real(text)

        monkeypatch.setattr(sl.SdmxUrn, "parse", staticmethod(counting))
        reg._raise_if_refused(sl.Codelist.urn_for(agency="ECB", id="CL_MINE", version="3.0"))
        assert sorted(parsed) == sorted(str(urn) for urn in mine)
        assert len(reg.refused) == 502


def test_a_refused_artefact_raises_at_its_version_and_at_latest():
    refused = sl.Codelist.urn_for(agency="ECB", id="CL_BAD", version="1.0")
    with sl.RestRegistry("https://example.test/service", id="ECB") as reg:
        reg._absorb(_refusals(refused), completeness=Completeness.UNRESOLVED)
        for asked in (refused, sl.Codelist.urn_for(agency="ECB", id="CL_BAD")):
            with pytest.raises(sl.SdmxConformanceError, match="was served and refused: bad"):
                reg._raise_if_refused(asked)
        reg._raise_if_refused(sl.Codelist.urn_for(agency="ECB", id="CL_BAD", version="2.0"))
