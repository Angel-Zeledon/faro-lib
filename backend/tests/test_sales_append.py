"""Adding sales to a stored file instead of replacing it (2026-11-03).

New date+product rows are added, an existing one is updated, nothing is ever
removed, and the previous file is kept. Asserts the file on disk and the DB row,
not just the status code, and the viewer/analyst pair.
"""
import io
from pathlib import Path

from backend.db.connection import query_one

HISTORY = b"sku,fecha,cantidad\n" + b"".join(
    f"A1,2026-01-{d:02d},{d}\n".encode() for d in range(1, 11))


def _upload(client, headers, content=HISTORY, name="historia.csv"):
    resp = client.post("/api/v1/data-sources/file",
                       files={"file": (name, content, "text/csv")}, headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


def _append(client, headers, source_id, content, name="nuevas.csv", ctype="text/csv"):
    return client.post(f"/api/v1/data-sources/{source_id}/append",
                       files={"file": (name, content, ctype)}, headers=headers)


def _lines(source_id):
    row = query_one("SELECT file_path, row_count FROM datasets WHERE id=%s", (source_id,))
    return Path(row["file_path"]).read_text(encoding="utf-8").strip().splitlines(), row


def test_new_days_and_a_new_product_are_added_and_history_is_kept(client, analyst_headers):
    src = _upload(client, analyst_headers)
    new = b"sku,fecha,cantidad\nA1,2026-01-11,50\nB7,2026-01-11,3\n"
    resp = _append(client, analyst_headers, src["id"], new)
    assert resp.status_code == 200, resp.text
    stats = resp.json()["data"]["append"]
    assert stats["added"] == 2 and stats["replaced"] == 0 and stats["total_rows"] == 12
    assert stats["products_new"] == 1
    lines, row = _lines(src["id"])
    assert row["row_count"] == 12
    assert "A1,2026-01-01,1" in lines and "A1,2026-01-11,50" in lines and "B7,2026-01-11,3" in lines


def test_a_day_already_loaded_is_updated_not_duplicated(client, analyst_headers):
    src = _upload(client, analyst_headers)
    resp = _append(client, analyst_headers, src["id"], b"sku,fecha,cantidad\nA1,2026-01-05,500\n")
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["append"]["replaced"] == 1
    lines, row = _lines(src["id"])
    assert row["row_count"] == 10
    assert "A1,2026-01-05,500" in lines and "A1,2026-01-05,5" not in lines


def test_the_same_date_spelled_differently_is_the_same_day(client, analyst_headers):
    src = _upload(client, analyst_headers)
    resp = _append(client, analyst_headers, src["id"], b"sku,fecha,cantidad\nA1,05/01/2026,77\n")
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["append"]["replaced"] == 1
    lines, row = _lines(src["id"])
    assert row["row_count"] == 10


def test_sending_the_same_file_twice_changes_nothing(client, analyst_headers):
    src = _upload(client, analyst_headers)
    first = _lines(src["id"])[0]
    resp = _append(client, analyst_headers, src["id"], HISTORY)
    assert resp.status_code == 200, resp.text
    assert resp.json()["data"]["append"]["added"] == 0
    assert sorted(_lines(src["id"])[0][1:]) == sorted(first[1:])


def test_an_excel_file_is_added_to_a_csv_history(client, analyst_headers):
    import openpyxl
    src = _upload(client, analyst_headers)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["sku", "fecha", "cantidad"])
    ws.append(["A1", "2026-01-12", 9])
    buf = io.BytesIO()
    wb.save(buf)
    resp = _append(client, analyst_headers, src["id"], buf.getvalue(), name="ayer.xlsx",
                   ctype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert resp.status_code == 200, resp.text
    assert _lines(src["id"])[1]["row_count"] == 11


def test_different_columns_are_refused_and_the_file_is_untouched(client, analyst_headers):
    src = _upload(client, analyst_headers)
    before = _lines(src["id"])[0]
    resp = _append(client, analyst_headers, src["id"], b"producto,dia,unidades\nA1,2026-01-11,5\n")
    assert resp.status_code == 400, resp.text
    assert resp.json()["error_code"] == "sales_append_columns_differ"
    assert _lines(src["id"])[0] == before


def test_the_previous_file_is_kept_aside(client, analyst_headers):
    src = _upload(client, analyst_headers)
    _append(client, analyst_headers, src["id"], b"sku,fecha,cantidad\nA1,2026-01-11,50\n")
    row = query_one("SELECT file_path FROM datasets WHERE id=%s", (src["id"],))
    kept = list((Path(row["file_path"]).parent / "previous").rglob("data.*"))
    assert kept and kept[0].read_bytes() == HISTORY


def test_viewer_is_refused_and_nothing_changes(client, analyst_headers, viewer_headers):
    src = _upload(client, analyst_headers)
    before = _lines(src["id"])
    resp = _append(client, viewer_headers, src["id"], b"sku,fecha,cantidad\nA1,2026-01-11,50\n")
    assert resp.status_code == 403
    assert _lines(src["id"]) == before


def test_another_tenants_source_is_not_found(client, analyst_headers):
    resp = _append(client, analyst_headers, "ds_does_not_exist", b"sku,fecha,cantidad\nA1,2026-01-11,5\n")
    assert resp.status_code == 404


def test_codes_and_quantities_are_written_back_exactly_as_they_were(client, analyst_headers):
    # A merge rewrites the whole history. It used to read it with type
    # inference: the code "00123" came back as 123 (a different product for
    # every later join) and every quantity as "5.0".
    src = _upload(client, analyst_headers,
                  b"sku,fecha,cantidad\n00123,2026-01-01,5\n00123,2026-01-02,\n")
    resp = _append(client, analyst_headers, src["id"], b"sku,fecha,cantidad\n00777,2026-01-03,2\n")
    assert resp.status_code == 200, resp.text
    lines, row = _lines(src["id"])
    assert lines == ["sku,fecha,cantidad", "00123,2026-01-01,5", "00123,2026-01-02,",
                     "00777,2026-01-03,2"]
    assert row["row_count"] == 3
