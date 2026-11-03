"""Rows and columns are stored on every way a file enters, and filled for a
file stored without them (2026-11-03: Fuentes de datos showed size and type
but no rows or columns for any sales file whose column step never finished,
and for every old .xls)."""
import io

from backend.db.connection import execute, query_one
from backend.dataframes.io import count_table

CSV = b"fecha;sku;cantidad\n2026-01-01;A;1\n2026-01-02;A;2\n2026-01-03;B;3\n\n"


def test_count_table_reads_a_semicolon_csv_and_ignores_blank_lines():
    assert count_table(CSV, ".csv") == (3, 3)


def test_count_table_reads_the_first_excel_sheet():
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["sku", "fecha", "cantidad", "tienda"])
    wb.active.append(["A", "2026-01-01", 1, "X"])
    wb.create_sheet("otra").append(["x"] * 9)
    buf = io.BytesIO(); wb.save(buf)
    assert count_table(buf.getvalue(), ".xlsx") == (1, 4)


def test_an_unreadable_file_has_no_counts_rather_than_wrong_ones():
    assert count_table(b"\x00\x01garbage", ".xlsx") == (None, None)


def test_a_sales_upload_stores_rows_and_columns_at_once(client, analyst_headers):
    r = client.post("/api/v1/datasets", files={"file": ("ventas.csv", CSV, "text/csv")}, headers=analyst_headers)
    assert r.status_code in (200, 201), r.text
    ds = (r.json().get("data") or r.json())
    row = query_one("SELECT row_count, column_count FROM datasets WHERE id = %s", (ds["id"],))
    assert (row["row_count"], row["column_count"]) == (3, 3)


def test_a_file_stored_without_counts_gets_them_when_listed(client, analyst_headers):
    r = client.post("/api/v1/data-sources/file", files={"file": ("old.csv", CSV, "text/csv")}, headers=analyst_headers)
    src = r.json()["data"]
    execute("UPDATE datasets SET row_count = NULL, column_count = NULL WHERE id = %s", (src["id"],))
    listed = client.get("/api/v1/data-sources?limit=50", headers=analyst_headers).json()["data"]
    items = listed["items"] if isinstance(listed, dict) else listed
    mine = next(i for i in items if i["id"] == src["id"])
    assert (mine["row_count"], mine["column_count"]) == (3, 3)
    row = query_one("SELECT row_count, column_count FROM datasets WHERE id = %s", (src["id"],))
    assert (row["row_count"], row["column_count"]) == (3, 3)   # written back, once
