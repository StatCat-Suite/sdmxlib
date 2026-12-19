"""`RestRegistry.allowed_codes` against FMR 12.5.0, replayed from a cassette.

The test loads a flow, its DSD and a provision agreement into a local FMR
(the ``fmr-12.5`` container on port 8081), each with an Allowed constraint,
and one constraint on another flow. It then reads the flow's allowed codes
back through FMR's SDMX REST 2.1 endpoint. Each constraint leaves out a code
the other two allow, so the answer holds only when FMR serves all three:
the flow's with ``references=all``, and the DSD's and the agreement's with
``references=parents``.

To re-record against a fresh container:
``pytest tests/integration/test_fmr_allowed_codes.py --record-mode=all``.
"""

import pytest

import sdmxlib as sl
from sdmxlib.migration import Target
from sdmxlib.model.constraint import ConstraintAttachment, CubeRegion, DataConstraint, KeyValue
from sdmxlib.model.organisation import DataProvider, DataProviderScheme
from sdmxlib.model.provision import ProvisionAgreement
from tests.support.narrow import present

pytestmark = pytest.mark.integration

_ENDPOINT = "http://127.0.0.1:8081/ws/public/sdmxapi/rest"
_TARGET = Target.fmr("12.5.0")
_NAME = {"en": "n"}


@pytest.fixture(scope="module")
def vcr_config() -> dict[str, object]:
    """The integration matchers, and no Authorization header in a cassette."""
    return {"match_on": ["method", "scheme", "host", "port", "path", "query"], "filter_headers": ["authorization"]}


def _constrained(id_: str, codes: list[str], attachment: ConstraintAttachment) -> DataConstraint:
    return DataConstraint(
        id=id_,
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        attachment=attachment,
        regions=[CubeRegion(keys=[KeyValue(dimension_id="REF_AREA", values=codes)])],
    )


def _message() -> tuple[sl.StructureMessage, sl.Dataflow]:
    concepts = sl.ConceptScheme(
        id="CS_AC",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        concepts=[sl.Concept(id=c, name=_NAME) for c in ("REF_AREA", "FREQ", "OBS_VALUE")],
    )
    geo = sl.Codelist(
        id="CL_AC_GEO",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        codes=[
            sl.Code(id=code, name=_NAME, parent_id=parent)
            for code, parent in {"CA": None, "ON": "CA", "TOR": "ON", "QC": "CA", "US": None}.items()
        ],
    )
    freq = sl.Codelist(
        id="CL_AC_FREQ", maintainer="AG", version="1.0.0", name=_NAME, codes=[sl.Code(id="A", name=_NAME)]
    )
    dsd = sl.DataStructure(
        id="DSD_AC",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        dimensions=[
            sl.Dimension(id="REF_AREA", concept=concepts.ref_to("REF_AREA"), local_representation=sl.Ref.to(geo)),
            sl.Dimension(id="FREQ", concept=concepts.ref_to("FREQ"), local_representation=sl.Ref.to(freq)),
        ],
        # SDMX-ML 2.1 requires a primary measure: FMR's 2.1 endpoint leaves out a DSD with none.
        measures=[sl.Measure(id="OBS_VALUE", concept=concepts.ref_to("OBS_VALUE"))],
    )
    flow = sl.Dataflow(id="DF_AC", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(dsd))
    other = sl.Dataflow(id="DF_AC_OTHER", maintainer="AG", version="1.0.0", name=_NAME, structure=sl.Ref.to(dsd))
    providers = DataProviderScheme(
        id="DATA_PROVIDERS", maintainer="AG", version="1.0", name=_NAME, providers=[DataProvider(id="P1", name=_NAME)]
    )
    agreement = ProvisionAgreement(
        id="PA_AC",
        maintainer="AG",
        version="1.0.0",
        name=_NAME,
        dataflow=sl.Ref.to(flow),
        data_provider=providers.ref_to("P1"),
    )
    constraints = [
        _constrained("CC_AC_FLOW", ["CA", "US", "ON", "TOR"], ConstraintAttachment(dataflows=[sl.Ref.to(flow)])),
        _constrained("CC_AC_DSD", ["CA", "US", "QC", "TOR"], ConstraintAttachment(data_structures=[sl.Ref.to(dsd)])),
        _constrained(
            "CC_AC_PA", ["CA", "US", "QC", "ON"], ConstraintAttachment(provision_agreements=[sl.Ref.to(agreement)])
        ),
        _constrained("CC_AC_OTHER", ["CA"], ConstraintAttachment(dataflows=[sl.Ref.to(other)])),
    ]
    msg = sl.StructureMessage(
        concept_schemes=[concepts],
        codelists=[geo, freq],
        data_structures=[dsd],
        dataflows=[flow, other],
        data_provider_schemes=[providers],
        provision_agreements=[agreement],
        constraints=constraints,
    )
    return msg, flow


def _with_agency(fmr: sl.FmrRegistry) -> None:
    """FMR's SDMX:AGENCIES, with AG added, submitted back."""
    # A local first: pyrefly does not solve `present(fmr.get(...))` through the generic call.
    scheme = fmr.get(sl.AgencyScheme.urn_for(agency="SDMX", id="AGENCIES", version="1.0"))
    held = present(scheme)
    if "AG" not in held.agencies.ids():
        report = fmr.submit(
            sl.StructureMessage(agency_schemes=[held.add(sl.Agency(id="AG", name={"en": "test agency"}))]),
            target=_TARGET,
        )
        assert report.refused == ()


@pytest.mark.vcr
def test_the_codes_fmr_serves_constraints_for_are_the_ones_each_constraint_leaves():
    msg, flow = _message()
    with sl.FmrRegistry(_ENDPOINT, auth=("root", "password")) as fmr:
        _with_agency(fmr)
        assert fmr.submit(msg, target=_TARGET).refused == ()
    with sl.FmrRegistry(_ENDPOINT) as fmr:
        assert fmr.allowed_codes(flow) == {"REF_AREA": frozenset({"CA", "US"})}
