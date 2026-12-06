"""A file-drop source that feeds STOCK: from the first file proposing, to a person
confirming, to files going in by themselves, to everything that must be held.

The company's server is an in-memory transport (as in test_file_drop_service.py);
every claim about stock reads inventory_stock.
"""

from __future__ import annotations

import gzip
import io
import json
import zipfile
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.file_drop import service
from backend.tests.test_file_drop_service import FakeTransport

BASE = "Codigo;Bodega;Existencia;Costo\n" + "".join(f"S{i:02d};Norte;{i * 10};{i},5\n" for i in range(1, 25))


@pytest.fixture()
def stock_drop(test_tenant, registered_user, monkeypatch):
    tid = test_tenant["id"]
    transport = FakeTransport()
    monkeypatch.setattr(service, "open_transport", lambda row, **kw: transport)
    uid = registered_user["user"]["id"]
    src = service.create_source(tid, uid, {
        "name": f"stock-{uuid4().hex[:6]}", "kind": "sftp", "target_kind": "stock",
        "config": {"host": "files.example.com", "username": "u"},
        "secrets": {"password": "hunter2-secret"}, "min_age_seconds": 0})

    class D:
        pass
    d = D()
    d.tid, d.uid, d.src, d.t = tid, uid, src, transport
    d.clock = [1000.0]

    def put(name, content, mtime=None):
        if mtime is None:
            d.clock[0] += 100
            mtime = d.clock[0]
        transport.files[name] = (content.encode("utf-8") if isinstance(content, str) else content, mtime)

    def settle():
        """Two looks agree -> the file is read. Returns the second look."""
        service.poll(service.get_source(tid, src["id"]))
        return service.poll(service.get_source(tid, src["id"]))

    def ledger():
        return query("SELECT id, remote_name, status, reason_code, reason_params, moved FROM file_drop_files "
                     "WHERE source_id = %s ORDER BY seen_at, remote_name", (src["id"],))

    def held():
        return [r for r in ledger() if r["status"] == "held"]

    def stock():
        return {(r["sku"], r["warehouse"]): float(r["current_stock"]) for r in query(
            "SELECT sku, warehouse, current_stock FROM inventory_stock WHERE tenant_id = %s", (tid,))}

    def source():
        return service.get_source(tid, src["id"])

    def confirm(options=None, file=None):
        f = file or held()[0]
        return service.decide(tid, uid, f["id"], "apply", options)

    d.put, d.settle, d.ledger, d.held, d.stock, d.source, d.confirm = put, settle, ledger, held, stock, source, confirm
    return d


def _xlsx_export(rows, *, second):
    """A real workbook, re-zipped with every entry stamped at `second`: what a
    spreadsheet service sends for each download of an unchanged sheet."""
    from openpyxl import Workbook
    wb = Workbook()
    for r in rows:
        wb.active.append(list(r))
    raw = io.BytesIO()
    wb.save(raw)
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(raw.getvalue())) as src, \
            zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            dst.writestr(zipfile.ZipInfo(info.filename, date_time=(2026, 12, 6, 17, 11, second)),
                         src.read(info.filename))
    return out.getvalue()


def _loaded(d, text=BASE, name="stock_1.csv"):
    """First file in, confirmed: the state every later test starts from."""
    d.put(name, text)
    d.settle()
    d.confirm()
    return d


# ── The first file proposes; a person confirms ───────────────────────────────

class TestFirstFile:
    def test_the_first_file_is_held_with_what_we_understood_and_touches_no_stock(self, stock_drop):
        d = stock_drop
        d.put("stock_1.csv", BASE)
        s = d.settle()
        assert s["held"] == 1 and s["applied"] == 0
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_needs_confirmation" and h["moved"] is False
        a = h["reason_params"]["analysis"]
        assert a["mapping"]["sku"]["column"] == "Codigo" and a["mapping"]["current_stock"]["column"] == "Existencia"
        assert a["decimal"] == "comma" and a["rows"] == 24 and a["delimiter"] == ";"
        assert d.stock() == {} and d.source()["sync_profile_id"] is None
        assert "S01" in d.t.files["stock_1.csv"][0].decode()            # left in place

    def test_one_confirmation_creates_the_profile_and_loads_the_stock(self, stock_drop):
        d = stock_drop
        d.put("stock_1.csv", BASE)
        d.settle()
        out = d.confirm()
        assert out["status"] == "applied"
        stock = d.stock()
        assert len(stock) == 24 and stock[("S03", "Norte")] == 30.0
        assert query_one("SELECT unit_cost FROM inventory_stock WHERE tenant_id = %s AND sku = 'S03'",
                         (d.tid,))["unit_cost"] == 3.5                     # decimal comma read as 3,5
        pid = d.source()["sync_profile_id"]
        prof = query_one("SELECT enabled, source_kind, missing_policy, allow_new_warehouses FROM "
                         "inventory_sync_profiles WHERE id = %s", (pid,))
        assert prof["enabled"] and prof["source_kind"] == "push" and prof["missing_policy"] == "ignore"
        assert prof["allow_new_warehouses"] is True                         # the first load creates its warehouses
        assert d.t.moves[-1] == ("stock_1.csv", "processed")
        applied = [r for r in d.ledger() if r["status"] == "applied"][0]
        assert applied["reason_params"]["run"]["created"] == 24

    def test_later_files_go_in_by_themselves_with_no_person(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", BASE.replace("S05;Norte;50;5,5", "S05;Norte;55;5,5"))
        s = d.settle()
        assert s["applied"] == 1 and s["held"] == 0
        assert d.stock()[("S05", "Norte")] == 55.0
        assert [r["status"] for r in d.ledger()] == ["applied", "applied"]

    def test_the_same_bytes_dropped_again_are_not_applied_twice(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_1.csv", BASE)
        again = d.settle()
        assert again["applied"] == 0 and again["already_known"] >= 1
        assert len(d.ledger()) == 1

    def test_an_ambiguous_dot_is_asked_and_nothing_is_created_until_answered(self, stock_drop):
        d = stock_drop
        d.put("s.csv", "Codigo;Existencia\n" + "".join(f"A{i};{i}.250\n" for i in range(1, 12)) + "B;980\n")
        d.settle()
        with pytest.raises(AppError) as e:
            d.confirm()
        assert e.value.code == "file_drop_stock_decimal_unanswered" and e.value.status_code == 422
        assert d.stock() == {} and d.source()["sync_profile_id"] is None
        assert d.held()[0]["reason_code"] == "file_drop_stock_needs_confirmation"   # still there to answer
        d.confirm({"decimal": "comma"})                                            # "1.250" is 1250
        assert d.stock()[("A1", "principal")] == 1250.0 and d.stock()[("B", "principal")] == 980.0

    def test_a_file_with_no_quantity_cannot_be_confirmed_until_a_column_is_chosen(self, stock_drop):
        d = stock_drop
        d.put("s.csv", "Codigo,Nombre,Notas\n" + "".join(f"A{i},Item {i},nota {i}\n" for i in range(1, 6)))
        d.settle()
        with pytest.raises(AppError) as e:
            d.confirm()
        assert e.value.code == "file_drop_stock_mapping_incomplete"
        assert d.stock() == {}
        d.put("s2.csv", "Codigo,Nombre,Cant\n" + "".join(f"A{i},Item {i},{i}\n" for i in range(1, 6)))
        d.settle()
        out = d.confirm(file=[h for h in d.held() if h["remote_name"] == "s2.csv"][0])
        assert out["status"] == "applied" and d.stock()[("A3", "principal")] == 3.0

    def test_a_wrong_guess_is_corrected_by_the_person(self, stock_drop):
        d = stock_drop
        d.put("s.csv", "Codigo,Cantidad,Reservado\n" + "".join(f"A{i},{i * 10},{i}\n" for i in range(1, 8)))
        d.settle()
        d.confirm({"mapping": {"current_stock": "Reservado"}})
        assert d.stock()[("A3", "principal")] == 3.0

    def test_rejecting_the_first_file_moves_it_aside_and_creates_nothing(self, stock_drop):
        d = stock_drop
        d.put("stock_1.csv", BASE)
        d.settle()
        out = service.decide(d.tid, d.uid, d.held()[0]["id"], "reject")
        assert out["status"] == "rejected" and d.stock() == {} and d.source()["sync_profile_id"] is None
        assert d.t.moves[-1] == ("stock_1.csv", "rejected")


# ── What is held after that ──────────────────────────────────────────────────

class TestHeldLater:
    def test_a_renamed_column_holds_the_file_and_offers_the_new_mapping(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", BASE.replace("Existencia", "Cantidad Disponible"))
        d.settle()
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_columns_changed"
        assert "Existencia" in h["reason_params"]["missing"]
        assert h["reason_params"]["analysis"]["mapping"]["current_stock"]["column"] == "Cantidad Disponible"
        assert d.stock()[("S03", "Norte")] == 30.0                           # untouched
        d.confirm({"mapping": {"current_stock": "Cantidad Disponible"}})
        prof = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["mapping"]
        assert prof["current_stock"]["column"] == "Cantidad Disponible"
        d.put("stock_3.csv", BASE.replace("Existencia", "Cantidad Disponible").replace("S01;Norte;10", "S01;Norte;11"))
        assert d.settle()["applied"] == 1 and d.stock()[("S01", "Norte")] == 11.0

    def test_applying_a_renamed_file_with_no_correction_re_points_instead_of_rejecting_it(self, stock_drop):
        # The proposal already found the renamed column, so the screen has no
        # correction to send: "apply" alone must re-point, not reject the file.
        d = _loaded(stock_drop)
        d.put("stock_2.csv", BASE.replace("Existencia", "Cantidad Disponible").replace("S01;Norte;10", "S01;Norte;12"))
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_columns_changed"
        out = d.confirm()
        assert out["status"] == "applied", out
        assert d.stock()[("S01", "Norte")] == 12.0
        prof = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["mapping"]
        assert prof["current_stock"]["column"] == "Cantidad Disponible"
        assert [r["status"] for r in d.ledger()] == ["applied", "applied"]

    def test_re_pointing_never_brings_back_a_column_the_person_left_out(self, stock_drop):
        # The first confirmation left `Costo` out on purpose. A rename later
        # must only move the fields the sync reads: the re-point used to
        # rebuild the mapping from the new file's proposal, map `Costo` again
        # and overwrite unit costs nobody had confirmed (seen on the demo:
        # inventory value from 201 thousand to 124 million).
        d = stock_drop
        d.put("stock_1.csv", BASE)
        d.settle()
        assert d.confirm({"mapping": {"unit_cost": None}})["status"] == "applied"
        cost_before = query_one("SELECT unit_cost FROM inventory_stock WHERE tenant_id = %s AND sku = 'S03'",
                                (d.tid,))["unit_cost"]
        d.put("stock_2.csv", BASE.replace("Existencia", "Cantidad Disponible").replace("S01;Norte;10", "S01;Norte;12"))
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_columns_changed"
        assert d.confirm()["status"] == "applied"
        prof = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["mapping"]
        assert "unit_cost" not in prof and prof["current_stock"]["column"] == "Cantidad Disponible"
        assert d.stock()[("S01", "Norte")] == 12.0
        assert query_one("SELECT unit_cost FROM inventory_stock WHERE tenant_id = %s AND sku = 'S03'",
                         (d.tid,))["unit_cost"] == cost_before

    def test_re_pointing_keeps_each_fields_stored_settings(self, stock_drop):
        # The value map that turns "-" into 0 belongs to the field, not to the
        # column name: a rename must not drop it.
        d = stock_drop
        with_dash = BASE.replace("S05;Norte;50", "S05;Norte;-")
        d.put("stock_1.csv", with_dash)
        d.settle()
        assert d.confirm({"dash_as_zero": True})["status"] == "applied"
        pid = d.source()["sync_profile_id"]
        before = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s", (pid,))["mapping"]
        assert before["current_stock"].get("value_map")
        d.put("stock_2.csv", with_dash.replace("Existencia", "Saldo"))
        d.settle()
        assert d.confirm()["status"] == "applied"
        after = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s", (pid,))["mapping"]
        assert after["current_stock"] == {**before["current_stock"], "column": "Saldo"}

    def test_a_field_the_sync_reads_that_cannot_be_found_is_asked_not_guessed(self, stock_drop):
        d = _loaded(stock_drop)
        # `Bodega` is renamed to something no detector recognises.
        d.put("stock_2.csv", BASE.replace("Codigo;Bodega", "Codigo;Zzq").replace("Existencia", "Saldo"))
        d.settle()
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_columns_changed"
        with pytest.raises(AppError) as exc:
            d.confirm()
        assert exc.value.code == "file_drop_stock_mapping_incomplete" and "warehouse" in exc.value.params["missing"]
        held = d.held()                                                       # still held, nothing applied
        assert len(held) == 1 and held[0]["reason_code"] == "file_drop_stock_columns_changed"
        assert d.confirm({"mapping": {"warehouse": "Zzq"}})["status"] == "applied"

    def test_a_re_pointed_file_still_goes_through_the_safety_brake(self, stock_drop):
        # Confirming what the columns MEAN says nothing about the quantities:
        # a renamed file that is also cut short is held by the brake, and only
        # an explicit "apply anyway" overrides it.
        d = _loaded(stock_drop)
        before = d.stock()
        short = "\n".join(BASE.replace("Existencia", "Saldo").splitlines()[:6]) + "\n"
        d.put("stock_2.csv", short)
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_columns_changed"
        out = d.confirm()
        assert out["status"] == "held" and out["reason_code"] == "file_drop_stock_braked"
        assert d.stock() == before                                            # nothing applied
        out2 = d.confirm()
        assert out2["status"] == "applied", out2                             # the explicit override

    def test_a_braked_file_applied_anyway_keeps_the_mapping(self, stock_drop):
        # The re-point is only for a rename: overriding the brake applies the
        # file through the mapping the person already confirmed.
        d = _loaded(stock_drop)
        before = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                           (d.source()["sync_profile_id"],))["mapping"]
        d.put("stock_2.csv", "\n".join(BASE.splitlines()[:6]) + "\n")
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_braked"
        assert d.confirm()["status"] == "applied"
        assert query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["mapping"] == before

    def test_re_pointing_renamed_columns_keeps_the_decimal_convention_already_confirmed(self, stock_drop):
        # "1.250" is ambiguous: the first confirmation said the dot separates
        # thousands. A later rename must not reopen that (nor need it answered).
        ambiguous = "Codigo;Bodega;Existencia\n" + "".join(f"S{i:02d};Norte;{i}.250\n" for i in range(1, 25))
        d = stock_drop
        d.put("stock_1.csv", ambiguous)
        d.settle()
        assert d.confirm({"decimal": "comma"})["status"] == "applied"
        assert d.stock()[("S03", "Norte")] == 3250.0
        d.put("stock_2.csv", ambiguous.replace("Existencia", "Saldo").replace("S03;Norte;3.250", "S03;Norte;3.500"))
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_columns_changed"
        out = d.confirm({"mapping": {"current_stock": "Saldo"}})            # no decimal answer given
        assert out["status"] == "applied"
        assert d.stock()[("S03", "Norte")] == 3500.0                        # thousands, as confirmed: not 3.5
        prof = query_one("SELECT mapping FROM inventory_sync_profiles WHERE id = %s",
                         (d.source()["sync_profile_id"],))["mapping"]
        assert prof["current_stock"] == {**prof["current_stock"], "column": "Saldo", "decimal": "comma"}

    def test_a_switch_of_decimal_convention_holds_the_file(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("stock_2.csv", "Codigo,Bodega,Existencia,Costo\n" + "".join(f"S{i:02d},Norte,{i * 10},{i}.5\n" for i in range(1, 25)))
        d.settle()
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_decimal_changed"
        assert h["reason_params"] == {"was": "comma", "now": "dot"}

    def test_a_file_older_than_the_last_one_applied_is_held(self, stock_drop):
        d = stock_drop
        d.put("stock_new.csv", BASE, mtime=5000.0)
        d.settle()
        d.confirm()
        d.put("stock_old.csv", BASE.replace("S01;Norte;10", "S01;Norte;999"), mtime=1000.0)   # yesterday's, dropped again
        d.settle()
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_older_than_last"
        assert d.stock()[("S01", "Norte")] == 10.0
        d.confirm()                                                                          # a person says: yes, apply it
        assert d.stock()[("S01", "Norte")] == 999.0

    def test_a_truncated_export_is_braked_held_and_the_stock_survives(self, stock_drop):
        d = _loaded(stock_drop)
        lines = BASE.splitlines()
        d.put("stock_2.csv", "\n".join(lines[:6]) + "\n")                         # 5 of 24 rows
        s = d.settle()
        assert s["held"] == 1 and s["applied"] == 0
        h = d.held()[0]
        assert h["reason_code"] == "file_drop_stock_braked" and h["reason_params"]["brake"].startswith("brake_")
        assert len(d.stock()) == 24 and d.stock()[("S10", "Norte")] == 100.0
        assert d.t.files["stock_2.csv"]                                              # still in the inbox
        pid = d.source()["sync_profile_id"]
        assert query_one("SELECT health FROM inventory_sync_profiles WHERE id = %s", (pid,))["health"] == "paused"
        # Tomorrow's complete file waits too: the sync is paused until a person looks.
        d.put("stock_3.csv", BASE.replace("S02;Norte;20", "S02;Norte;21"))
        d.settle()
        assert sorted(r["reason_code"] for r in d.held()) == ["file_drop_stock_braked", "file_drop_stock_profile_paused"]
        # The person decides on the first: apply anyway. The sync resumes.
        braked = [r for r in d.held() if r["reason_code"] == "file_drop_stock_braked"][0]
        assert d.confirm(file=braked)["status"] == "applied"
        assert query_one("SELECT health FROM inventory_sync_profiles WHERE id = %s", (pid,))["health"] != "paused"
        assert len(d.stock()) == 24                                                  # missing_policy ignore: nothing zeroed
        d.put("stock_4.csv", BASE.replace("S03;Norte;30", "S03;Norte;33"))
        assert d.settle()["applied"] == 1 and d.stock()[("S03", "Norte")] == 33.0

    def test_applying_a_held_file_never_applies_stale_bytes(self, stock_drop):
        d = stock_drop
        d.put("stock_1.csv", BASE)
        d.settle()
        d.put("stock_1.csv", BASE.replace("S01;Norte;10", "S01;Norte;77"))      # replaced after it was held
        with pytest.raises(AppError) as e:
            d.confirm()
        assert e.value.code == "file_drop_file_changed" and d.stock() == {}

    def test_a_shared_sheet_exported_again_on_every_read_can_be_confirmed(self, stock_drop):
        # A Google Sheets link answers every download with the same workbook in a
        # ZIP stamped with the time of that download (seen 2026-12-06 on a real
        # shared sheet). Confirming re-reads the file; it must not call that a change.
        d = stock_drop
        d.put("sheet.xlsx", _xlsx_export([("sku", "current_stock"), ("PROD_00", 480)], second=0), mtime=500.0)
        d.settle()
        assert d.held()[0]["reason_code"] == "file_drop_stock_needs_confirmation"
        d.put("sheet.xlsx", _xlsx_export([("sku", "current_stock"), ("PROD_00", 480)], second=40), mtime=500.0)
        out = d.confirm()
        assert out["status"] == "applied"
        assert {sku: qty for (sku, _wh), qty in d.stock().items()} == {"PROD_00": 480.0}
        # The next look downloads yet another stamp of the same sheet: known, not applied again.
        d.put("sheet.xlsx", _xlsx_export([("sku", "current_stock"), ("PROD_00", 480)], second=55), mtime=500.0)
        s = d.settle()
        assert s["applied"] == 0
        assert [r["status"] for r in d.ledger()] == ["applied"]

    def test_a_partial_file_updates_only_what_it_names(self, stock_drop):
        d = _loaded(stock_drop)
        service.update_source(d.tid, d.src["id"], {"file_mode": "partial"})
        d.put("delta.csv", "Codigo;Bodega;Existencia;Costo\nS01;Norte;500;1,5\n")
        s = d.settle()
        assert s["applied"] == 1 and len(d.stock()) == 24 and d.stock()[("S01", "Norte")] == 500.0


# ── Garbage ──────────────────────────────────────────────────────────────────

class TestGarbage:
    @pytest.mark.parametrize("name,content,code", [
        ("a.csv", b"%PDF-1.4 not a table", "stock_file_not_a_table"),
        ("b.csv", b"", "stock_file_empty"),
        ("c.csv", b"Codigo,Existencia\n", "stock_file_no_rows"),
        ("d.csv", b"\x89PNG\r\n\x1a\n" + b"\x00" * 50, "stock_file_binary"),
        ("e.xlsx", b"PK\x03\x04 truncated", None),
        ("f.zip", b"", "stock_file_empty"),
    ])
    def test_unreadable_files_are_rejected_with_a_note_and_never_touch_stock(self, stock_drop, name, content, code):
        d = _loaded(stock_drop)
        before = d.stock()
        d.put(name, content)
        s = d.settle()
        assert s["rejected"] == 1 and s["applied"] == 0
        row = [r for r in d.ledger() if r["remote_name"] == name][0]
        assert row["status"] == "rejected" and (code is None or row["reason_code"] == code)
        assert d.t.moves[-1] == (name, "rejected") and ("rejected", f"{name}.reason.txt") in d.t.notes
        assert d.stock() == before

    def test_files_that_look_like_an_upload_in_progress_are_never_read(self, stock_drop):
        d = stock_drop
        for n in ("stock.csv.part", "stock.csv.tmp", ".stock.csv", "~$stock.xlsx", "stock.csv.filepart"):
            d.put(n, BASE)
        s = d.settle()
        assert s["seen"] == 0 and d.ledger() == []

    def test_only_one_bad_file_among_good_ones(self, stock_drop):
        d = _loaded(stock_drop)
        d.put("a.csv", b"%PDF-1.4")
        d.put("b.csv", BASE.replace("S02;Norte;20", "S02;Norte;22"))
        s = d.settle()
        assert s["rejected"] == 1 and s["applied"] == 1 and d.stock()[("S02", "Norte")] == 22.0


FORMATS = {
    "utf16.csv": lambda t: t.encode("utf-16"),
    "cp1252.txt": lambda t: t.replace("Bodega", "Almacén").encode("cp1252"),
    "bom.csv": lambda t: b"\xef\xbb\xbf" + t.encode("utf-8"),
    "gz.csv.gz": lambda t: gzip.compress(t.encode()),
    "zip.zip": lambda t: _zip({"stock.csv": t, "__MACOSX/._stock.csv": "x"}),
    "html.xls": lambda t: _html(t),
    "json.json": lambda t: _json_rows(t),
    "report.csv": lambda t: ("REPORTE DE EXISTENCIAS\nFecha: 2026-10-19\n\n" + t + "Total;;;\nPagina 1 de 1\n").encode(),
    "xlsx.xlsx": lambda t: _xlsx(t),
}


def _zip(files):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for n, c in files.items():
            z.writestr(n, c)
    return buf.getvalue()


def _rows(t):
    return [ln.split(";") for ln in t.strip().splitlines()]


def _html(t):
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in _rows(t))
    return f"<html><body><table>{body}</table></body></html>".encode()


def _json_rows(t):
    rows = _rows(t)
    head = rows[0]
    return json.dumps({"value": [dict(zip(head, r)) for r in rows[1:]]}).encode()


def _xlsx(t):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in _rows(t):
        ws.append([float(c.replace(",", ".")) if c.replace(",", ".").replace(".", "", 1).isdigit() and c[0].isdigit()
                   and not c.startswith("S") else c for c in r])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


class TestEveryFormatReachesTheSameStock:
    @pytest.mark.parametrize("name", sorted(FORMATS))
    def test_the_same_catalogue_in_every_wrapper(self, stock_drop, name):
        d = stock_drop
        d.put(name, FORMATS[name](BASE))
        d.settle()
        assert d.held() and d.held()[0]["reason_code"] == "file_drop_stock_needs_confirmation", d.ledger()
        d.confirm({"decimal": "comma"} if name == "json.json" or name == "html.xls" else None)
        stock = d.stock()
        assert len(stock) == 24, (name, len(stock))
        assert stock[("S07", "Norte")] == 70.0 or stock.get(("S07", "Norte")) == 70.0


# ── Who may do what ──────────────────────────────────────────────────────────

class TestPermissions:
    def test_only_an_admin_creates_a_stock_source_and_only_an_analyst_settles_a_file(
            self, client, auth_headers, analyst_headers, viewer_headers, stock_drop):
        d = stock_drop
        body = {"name": "api-stock", "kind": "sftp", "target_kind": "stock",
                "config": {"host": "files.example.com", "username": "u"}, "secrets": {"password": "x" * 10}}
        for h in (viewer_headers, analyst_headers):
            assert client.post("/api/v1/file-drop/sources", json=body, headers=h).status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM file_drop_sources WHERE name = 'api-stock'", ())["n"] == 0
        r = client.post("/api/v1/file-drop/sources", json=body, headers=auth_headers)
        assert r.status_code == 201, r.text
        assert r.json()["data"]["target_kind"] == "stock" and r.json()["data"]["has_secret"] is True
        assert "x" * 10 not in json.dumps(r.json()["data"])                 # the password is never echoed back

        d.put("stock_1.csv", BASE)
        d.settle()
        fid = d.held()[0]["id"]
        url = f"/api/v1/file-drop/files/{fid}/decision"
        assert client.post(url, json={"action": "apply"}, headers=viewer_headers).status_code == 403
        assert d.stock() == {} and d.held()
        r = client.post(url, json={"action": "apply", "decimal": "comma"}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert len(d.stock()) == 24

    def test_a_422_from_an_unanswered_question_leaves_the_file_held(self, client, analyst_headers, stock_drop):
        d = stock_drop
        d.put("s.csv", "Codigo;Existencia\n" + "".join(f"A{i};{i}.250\n" for i in range(1, 12)) + "B;980\n")
        d.settle()
        r = client.post(f"/api/v1/file-drop/files/{d.held()[0]['id']}/decision",
                        json={"action": "apply"}, headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "file_drop_stock_decimal_unanswered"
        assert d.held() and d.stock() == {}

    def test_a_source_cannot_change_what_it_feeds(self, stock_drop):
        d = stock_drop
        with pytest.raises(AppError) as e:
            service.update_source(d.tid, d.src["id"], {"target_kind": "dataset"})
        assert e.value.code == "file_drop_target_kind_locked" and e.value.status_code == 409
        assert d.source()["target_kind"] == "stock"

    def test_a_stock_source_never_feeds_a_dataset(self, test_tenant, registered_user):
        with pytest.raises(AppError) as e:
            service.create_source(test_tenant["id"], registered_user["user"]["id"], {
                "name": "x", "kind": "sftp", "target_kind": "stock", "target_dataset_id": "ds-1",
                "config": {"host": "h.example.com", "username": "u"}, "secrets": {"password": "p" * 8}})
        assert e.value.code == "file_drop_config_invalid"

    def test_another_company_has_its_own_stock_untouched(self, stock_drop):
        from backend.tenants.service import create_tenant
        d = _loaded(stock_drop)
        other = create_tenant("Other Co")["id"]
        assert query_one("SELECT COUNT(*) AS n FROM inventory_stock WHERE tenant_id = %s", (other,))["n"] == 0
        assert len(d.stock()) == 24
