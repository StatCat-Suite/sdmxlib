"""Tests for sdmxlib.formats.sdmx_csv.reader — the short URN a file names its structure by.

Reading a file is `reg.scan_csv`'s, tested in `test_scan_registry.py`.
"""

import pytest

from sdmxlib.formats.sdmx_csv.reader import parse_dataflow_id

pytestmark = pytest.mark.unit


# ── parse_dataflow_id ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("text", "agency", "flow_id", "version"),
    [
        pytest.param("ESTAT:STS_INPR_M(1.0)", "ESTAT", "STS_INPR_M", "1.0", id="basic"),
        pytest.param("AG_SUB:CENSUS_PROFILE(2021)", "AG_SUB", "CENSUS_PROFILE", "2021", id="underscored_agency"),
    ],
)
def test_parse_dataflow_id(text: str, agency: str, flow_id: str, version: str):
    assert parse_dataflow_id(text) == (agency, flow_id, version)


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("ESTAT:STS_INPR_M", id="missing_version"),
        pytest.param("STS_INPR_M(1.0)", id="missing_agency"),
        pytest.param("", id="empty"),
    ],
)
def test_parse_dataflow_id_rejects(text: str):
    with pytest.raises(ValueError, match="expected 'AGENCY:ID"):
        parse_dataflow_id(text)
