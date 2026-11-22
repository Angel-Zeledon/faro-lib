"""Legacy Excel (.xls) uploads. "Mis ventas" has always accepted .xls, but
pandas reads it only through xlrd, which was not installed: every .xls upload
failed (found by the training-content audit, 2026-11-22). The fixture is a
real Excel 97-2003 file (OLE2), 60 rows of fecha/sku/cantidad.

State is asserted from Postgres and from the stored file, not the response.
"""
from pathlib import Path

import pytest

from backend.db.connection import query_one
from backend.dataframes import io as df_io

pytestmark = pytest.mark.integration

FIXTURE = Path(__file__).parent / "fixtures" / "ventas_legacy.xls"


def test_the_fixture_is_a_real_xls():
    assert FIXTURE.read_bytes()[:8] == bytes.fromhex("d0cf11e0a1b11ae1")


def test_an_xls_is_counted_and_read():
    raw = FIXTURE.read_bytes()
    assert df_io.count_table(raw, ".xls") == (60, 3)
    rows = df_io.read_rows(raw, "excel")
    assert len(rows) == 60
    assert set(rows[0]) == {"fecha", "sku", "cantidad"}
    assert {r["sku"] for r in rows} == {"SKU-001", "SKU-002"}


def test_uploading_an_xls_stores_a_readable_dataset(client, analyst_headers, analyst_user):
    r = client.post(
        "/api/v1/datasets",
        files={"file": ("ventas_legacy.xls", FIXTURE.read_bytes(), "application/vnd.ms-excel")},
        headers=analyst_headers,
    )
    assert r.status_code == 201, r.text
    row = query_one("SELECT * FROM datasets WHERE id = %s", (r.json()["data"]["id"],))
    assert row["tenant_id"] == analyst_user["tenant"]["id"]
    assert row["row_count"] == 60
