"""Optional module `procurement`: quotations from PDF/Excel/CSV, comparison, price
gaps, price forecast, negotiation brief. Prices come from received purchase-order
lines seeded here, so every expected number is known in advance."""
import io
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest

from backend.db.connection import execute, query, query_one

URL = "/api/v1/procurement"


# ── seeding ───────────────────────────────────────────────────────────────────

def _on(client, auth_headers):
    r = client.put("/api/v1/modules/procurement", json={"enabled": True}, headers=auth_headers)
    assert r.status_code == 200, r.text


def _stock(tid, sku, name):
    if not query_one("SELECT 1 FROM inventory_stock WHERE tenant_id=%s AND sku=%s", (tid, sku)):
        execute("""INSERT INTO inventory_stock (tenant_id, sku, display_name, current_stock, unit_cost, moq)
                   VALUES (%s,%s,%s,10,1,1)""", (tid, sku, name))


def _reception(tid, sku, supplier, price, qty, days_ago, warehouse="principal", status="received"):
    po = str(uuid.uuid4())
    at = datetime.now(timezone.utc) - timedelta(days=days_ago)
    execute("""INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, reception_status, received_at)
               VALUES (%s,%s,%s,%s,%s,%s)""",
            (po, tid, "s_" + uuid.uuid4().hex[:6], at - timedelta(days=1), status,
             at if status != "pending" else None))
    execute("""INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, display_name, supplier, status,
                   recommended_qty, final_qty, received_qty, unit_cost, warehouse)
               VALUES (%s,%s,%s,%s,%s,'approved',%s,%s,%s,%s,%s)""",
            (po, tid, sku, sku, supplier, qty, qty, qty if status != "pending" else None, price, warehouse))
    return po


def _xlsx(rows) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _pdf(lines) -> bytes:
    from reportlab.pdfgen import canvas
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    y = 800
    for ln in lines:
        c.drawString(50, y, ln)
        y -= 18
    c.save()
    return buf.getvalue()


def _parse(client, headers, name, data, **form):
    return client.post(f"{URL}/quotes/parse", files={"file": (name, data)}, data=form, headers=headers)


def _count(tid):
    return query_one("SELECT COUNT(*)::int AS n FROM procurement_quotes WHERE tenant_id=%s", (tid,))["n"]


def _quote_body(supplier, lines, **kw):
    return {"supplier_name": supplier, "lines": lines, **kw}


def _line(sku, price, qty=100, **kw):
    return {"sku": sku, "code": sku, "description": sku, "unit_price": price, "quantity": qty, **kw}


# ── module off ────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("method,path", [
    ("get", "/suppliers"), ("get", "/quotes"), ("get", "/comparison"), ("get", "/price-gaps"),
    ("get", "/price-forecast?sku=X"), ("get", "/negotiation-brief?supplier=Acme"),
])
def test_every_read_is_409_when_the_module_is_off(client, auth_headers, path, method):
    r = getattr(client, method)(URL + path, headers=auth_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "module_not_enabled"


def test_writes_are_409_and_write_nothing_when_the_module_is_off(client, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    _stock(tid, "A1", "Alpha")
    r = client.post(f"{URL}/quotes", json=_quote_body("Acme", [_line("A1", 5)]), headers=analyst_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "module_not_enabled"
    assert _count(tid) == 0
    r = _parse(client, analyst_headers, "q.csv", b"code,price\nA1,5\n")
    assert r.status_code == 409


# ── reading files ─────────────────────────────────────────────────────────────

def test_excel_quote_is_read_matched_and_nothing_is_saved(client, auth_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "TS-001", "Widget blue 10cm")
    _stock(tid, "TS-002", "Gadget large steel")
    data = _xlsx([["Acme quotation"], [],
                  ["Código", "Descripción", "Cantidad", "Precio unitario", "Moneda", "Plazo", "Validez"],
                  ["ts 001", "whatever", 100, "1.100,50", "USD", 7, "2026-12-31"],
                  [None, "Large steel gadget", 20, 15, None, None, None],
                  ["ZZ-1", "Chocolate cake", 5, 3, None, None, None]])
    r = _parse(client, analyst_headers, "quote.xlsx", data)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    by_desc = {l["description"]: l for l in d["lines"]}
    exact = by_desc["whatever"]
    assert (exact["sku"], exact["match_method"], exact["match_confidence"]) == ("TS-001", "exact_code", 1.0)
    assert exact["unit_price"] == 1100.5 and exact["currency"] == "USD" and exact["delivery_days"] == 7
    fuzzy = by_desc["Large steel gadget"]
    assert fuzzy["sku"] == "TS-002" and fuzzy["match_method"] == "fuzzy_description"
    assert 0.6 <= fuzzy["match_confidence"] < 1.0
    assert by_desc["Chocolate cake"]["sku"] is None
    assert d["mapping"]["unit_price"] == 3
    assert _count(tid) == 0


def test_csv_with_an_explicit_column_mapping(client, auth_headers, analyst_headers, test_tenant):
    _on(client, auth_headers)
    _stock(test_tenant["id"], "A1", "Alpha")
    csv = "ref;nombre;uds;importe\nA1;Alpha;10;4,25\n".encode()
    r = _parse(client, analyst_headers, "q.csv", csv,
               mapping=json.dumps({"code": "ref", "description": "nombre", "quantity": "uds", "unit_price": "importe"}))
    assert r.status_code == 200, r.text
    ln = r.json()["data"]["lines"][0]
    assert (ln["sku"], ln["unit_price"], ln["quantity"]) == ("A1", 4.25, 10)


def test_a_generated_pdf_is_read_with_header_facts(client, auth_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "SKU-001", "Widget blue")
    pdf = _pdf(["QUOTATION Q-77   Currency: USD", "Valid until 2026-12-31   Lead time: 12 days",
                "Code Description Qty Unit price Total",
                "SKU-001 Widget blue 100 2.50 250.00", "SKU-009 Unknown thing 20 15.00 300.00"])
    r = _parse(client, analyst_headers, "q.pdf", pdf)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["kind"] == "pdf" and d["header"]["currency"] == "USD"
    got = {l["code"]: l for l in d["lines"]}
    assert got["SKU-001"]["sku"] == "SKU-001" and got["SKU-001"]["unit_price"] == 2.5
    assert got["SKU-001"]["delivery_days"] == 12 and got["SKU-001"]["valid_until"] == "2026-12-31"
    assert got["SKU-009"]["sku"] is None
    assert _count(tid) == 0


def test_a_pdf_without_text_is_refused_with_a_code(client, auth_headers, analyst_headers):
    _on(client, auth_headers)
    r = _parse(client, analyst_headers, "scan.pdf", _pdf([]))
    assert r.status_code == 422 and r.json()["error_code"] == "procurement_pdf_no_text"


@pytest.mark.parametrize("name,data,status,code", [
    ("q.docx", b"x", 415, "procurement_file_type_unsupported"),
    ("q.csv", b"", 400, "procurement_file_empty"),
    ("q.xlsx", b"not an excel", 422, "procurement_file_unreadable"),
])
def test_bad_files_answer_with_a_code(client, auth_headers, analyst_headers, name, data, status, code):
    _on(client, auth_headers)
    r = _parse(client, analyst_headers, name, data)
    assert r.status_code == status and r.json()["error_code"] == code


def test_ai_extraction_is_optional_and_falls_back_to_the_heuristic_lines(client, auth_headers, analyst_headers,
                                                                         test_tenant, monkeypatch):
    from backend.modules.procurement import service
    _on(client, auth_headers)
    _stock(test_tenant["id"], "SKU-001", "Widget blue")
    pdf = _pdf(["SKU-001 Widget blue 100 2.50 250.00"])

    def boom(*a, **k):
        raise RuntimeError("no key")
    monkeypatch.setattr(service, "_llm_lines", boom)
    d = _parse(client, analyst_headers, "q.pdf", pdf, use_ai="true").json()["data"]
    assert [w["code"] for w in d["warnings"]] == ["ai_unavailable"]
    assert d["lines"][0]["unit_price"] == 2.5

    monkeypatch.setattr(service, "_llm_lines", lambda t, text: [
        {"code": "SKU-001", "description": "Widget blue", "quantity": 100.0, "unit_price": 2.4,
         "currency": None, "delivery_days": None, "moq": None, "valid_until": None, "source": "ai line 1"}])
    d = _parse(client, analyst_headers, "q.pdf", pdf, use_ai="true").json()["data"]
    assert d["warnings"] == [] and d["lines"][0]["unit_price"] == 2.4 and d["lines"][0]["sku"] == "SKU-001"


def test_a_viewer_cannot_read_a_file(client, auth_headers, viewer_headers):
    _on(client, auth_headers)
    assert _parse(client, viewer_headers, "q.csv", b"code,price\nA,1\n").status_code == 403


# ── saving ────────────────────────────────────────────────────────────────────

def test_save_quote_permission_pair_and_db_state(client, auth_headers, analyst_headers, viewer_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "A1", "Alpha")
    body = _quote_body("Acme", [_line("A1", 5.5, 10, delivery_days=7), {"code": "X", "unit_price": 2}],
                       currency="USD", shipment_cost=40, valid_until="2099-01-01", source_filename="q.xlsx",
                       source_kind="excel")
    r = client.post(f"{URL}/quotes", json=body, headers=viewer_headers)
    assert r.status_code == 403 and _count(tid) == 0
    r = client.post(f"{URL}/quotes", json=body, headers=analyst_headers)
    assert r.status_code == 201, r.text
    qid = r.json()["data"]["id"]
    q = query_one("SELECT * FROM procurement_quotes WHERE id=%s", (qid,))
    assert (q["tenant_id"], q["supplier_name"], q["currency"], float(q["shipment_cost"])) == (tid, "Acme", "USD", 40.0)
    lines = query("SELECT * FROM procurement_quote_lines WHERE quote_id=%s ORDER BY line_no", (qid,))
    assert [(l["sku"], float(l["unit_price"])) for l in lines] == [("A1", 5.5), (None, 2.0)]
    assert query_one("SELECT 1 FROM activity_logs WHERE tenant_id=%s AND action='procurement.quote_saved'", (tid,))

    # listing carries the unmatched count
    lst = client.get(f"{URL}/quotes", headers=viewer_headers).json()["data"]
    assert lst[0]["n_lines"] == 2 and lst[0]["n_unmatched"] == 1

    # delete: permission pair, then lines go with the quote
    assert client.delete(f"{URL}/quotes/{qid}", headers=viewer_headers).status_code == 403
    assert _count(tid) == 1
    assert client.delete(f"{URL}/quotes/{qid}", headers=analyst_headers).status_code == 200
    assert _count(tid) == 0
    assert query("SELECT 1 FROM procurement_quote_lines WHERE quote_id=%s", (qid,)) == []


@pytest.mark.parametrize("mutate,code", [
    (lambda b: b["lines"].__setitem__(0, _line("NOPE", 5)), "procurement_unknown_sku"),
    (lambda b: b["lines"].__setitem__(0, _line("A1", 0)), "procurement_line_price_invalid"),
    (lambda b: b.update(currency="XXX"), "currency_not_supported"),
    (lambda b: b.update(supplier_name="  "), "procurement_supplier_required"),
    (lambda b: b.update(lines=[]), "procurement_lines_invalid"),
    (lambda b: b.update(shipment_cost=-1), "procurement_shipment_invalid"),
])
def test_invalid_quotes_are_refused_and_write_nothing(client, auth_headers, analyst_headers, test_tenant, mutate, code):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "A1", "Alpha")
    body = _quote_body("Acme", [_line("A1", 5)])
    mutate(body)
    r = client.post(f"{URL}/quotes", json=body, headers=analyst_headers)
    assert r.status_code in (400, 422) and r.json()["error_code"] == code
    assert _count(tid) == 0


def test_another_company_cannot_see_or_delete_a_quote(client, auth_headers, analyst_headers, test_tenant,
                                                      make_tenant_user_headers):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "A1", "Alpha")
    qid = client.post(f"{URL}/quotes", json=_quote_body("Acme", [_line("A1", 5)]),
                      headers=analyst_headers).json()["data"]["id"]
    other, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
    client.put("/api/v1/modules/procurement", json={"enabled": True}, headers=other)
    assert client.get(f"{URL}/quotes/{qid}", headers=other).status_code == 404
    assert client.delete(f"{URL}/quotes/{qid}", headers=other).status_code == 404
    assert client.get(f"{URL}/quotes", headers=other).json()["data"] == []
    assert _count(tid) == 1


# ── comparison ────────────────────────────────────────────────────────────────

def test_comparison_converts_currency_spreads_shipment_and_states_the_saving(client, auth_headers, analyst_headers,
                                                                           viewer_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "TS-001", "Widget blue")
    from backend.fx import service as fx
    base_code = fx.base_currency(tid)
    execute("""INSERT INTO exchange_rates (id, tenant_id, currency, base_currency, rate, effective_date, created_by)
               VALUES (%s,%s,'USD',%s,500,%s,'t')""", (uuid.uuid4().hex, tid, base_code, date.today() - timedelta(days=1)))
    po = _reception(tid, "TS-001", "Acme", 1200.0, 100, days_ago=30)
    for d in (5, 5, 20):
        execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days) VALUES (%s,'Acme',%s,%s)",
                (tid, po, d))
    execute("INSERT INTO suppliers (tenant_id, name, lead_time_days, lead_time_set_by) VALUES (%s,'Acme',10,'user')", (tid,))

    def post(supplier, price, **kw):
        r = client.post(f"{URL}/quotes", json=_quote_body(supplier, [_line("TS-001", price, 100, delivery_days=kw.pop("dd", 7))], **kw),
                        headers=analyst_headers)
        assert r.status_code == 201, r.text
    post("Acme", 1100.0, shipment_cost=6000)                       # landed 1160
    post("Beta", 2.3, currency="USD", shipment_cost=0, dd=14)      # 1150 CRC base, landed 1150
    post("Gamma", 9.0, currency="EUR")                             # no EUR rate: shown, never ranked
    post("Delta", 900.0, valid_until=(date.today() - timedelta(days=1)).isoformat())   # expired

    d = client.get(f"{URL}/comparison", params={"sku": "TS-001"}, headers=viewer_headers).json()["data"]
    assert d["base_currency"] == base_code
    row = d["skus"][0]
    assert row["ranked_by"] == "landed"
    by = {o["supplier"]: o for o in row["options"]}
    assert set(by) == {"Acme", "Beta", "Gamma"}                    # Delta expired
    assert by["Beta"]["unit_price_base"] == 1150.0 and by["Beta"]["is_best"] is True
    assert by["Acme"]["landed_unit_base"] == 1160.0 and by["Acme"]["rank"] == 2
    assert by["Gamma"]["unconverted"] is True and by["Gamma"]["rank"] is None
    assert row["last_paid_price"] == 1200.0 and row["savings_vs_last_paid"] == pytest.approx(5000.0)
    assert d["total_savings_vs_last_paid"] == pytest.approx(5000.0)
    assert by["Acme"]["on_time_rate"] == pytest.approx(2 / 3, abs=0.01) and by["Acme"]["on_time_measurable"] is True
    assert by["Beta"]["on_time_rate"] is None


# ── price gaps ────────────────────────────────────────────────────────────────

def test_price_gaps_use_only_received_lines_in_the_window_and_compute_the_known_saving(client, auth_headers,
                                                                                     viewer_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _reception(tid, "G-1", "Acme", 10.0, 100, 100, warehouse="north")
    _reception(tid, "G-1", "Acme", 12.0, 50, 50, warehouse="south")
    _reception(tid, "G-1", "Beta", 11.0, 10, 20, warehouse="north")
    _reception(tid, "G-1", "Cheap", 1.0, 999, 10, status="pending")          # never received: ignored
    _reception(tid, "G-1", "Old", 5.0, 100, 800, warehouse="north")           # outside 12 months
    _reception(tid, "G-2", "Acme", 7.0, 10, 30)                                # one group: not a gap
    d = client.get(f"{URL}/price-gaps", params={"months": 12}, headers=viewer_headers).json()["data"]
    assert [g["sku"] for g in d["gaps"]] == ["G-1"]
    g = d["gaps"][0]
    assert g["best"]["avg_price"] == 10.0 and g["gap_pct"] == 20.0
    assert g["savings"] == pytest.approx(110.0) and d["total_savings"] == pytest.approx(110.0)
    wide = client.get(f"{URL}/price-gaps", params={"months": 60}, headers=viewer_headers).json()["data"]
    assert wide["gaps"][0]["best"]["avg_price"] == 5.0         # the old purchase is now in the window
    bad = client.get(f"{URL}/price-gaps", params={"months": 0}, headers=viewer_headers)
    assert bad.status_code == 422 and bad.json()["error_code"] == "procurement_invalid_window"


# ── price forecast ────────────────────────────────────────────────────────────

def test_price_forecast_recovers_a_known_monthly_trend(client, auth_headers, viewer_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    for i in range(12):                                    # +2.0 per 30 days, exactly
        _reception(tid, "F-1", "Acme", 100.0 + 2.0 * i, 10, days_ago=30 * (11 - i) + 5)
    d = client.get(f"{URL}/price-forecast", params={"sku": "F-1"}, headers=viewer_headers).json()["data"]
    assert d["method"] == "theil_sen" and d["trend"] == "up" and d["n_observations"] == 12
    assert d["change_per_30_days"] == pytest.approx(2.0, abs=0.1)
    f30 = d["forecast"][0]
    assert f30["horizon_days"] == 30 and f30["price"] == pytest.approx(124.0, abs=0.7)
    assert f30["low"] <= f30["price"] <= f30["high"]


def test_price_forecast_refuses_with_a_code_when_there_is_too_little_history(client, auth_headers, viewer_headers,
                                                                          test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _reception(tid, "F-2", "Acme", 10.0, 10, 100)
    _reception(tid, "F-2", "Acme", 11.0, 10, 20)
    r = client.get(f"{URL}/price-forecast", params={"sku": "F-2"}, headers=viewer_headers)
    assert r.status_code == 422 and r.json()["error_code"] == "procurement_insufficient_price_history"
    assert r.json()["error_params"]["n_observations"] == 2
    r = client.get(f"{URL}/price-forecast", params={"sku": "NEVER-BOUGHT"}, headers=viewer_headers)
    assert r.status_code == 422 and r.json()["error_params"]["n_observations"] == 0


# ── negotiation brief ─────────────────────────────────────────────────────────

def _brief_world(client, tid, analyst_headers):
    _stock(tid, "G-1", "Widget G")
    _stock(tid, "H-1", "Widget H")
    _reception(tid, "G-1", "Acme", 10.0, 100, 100)
    _reception(tid, "G-1", "Acme", 12.0, 50, 50)
    _reception(tid, "H-1", "Acme", 5.0, 10, 40)
    _reception(tid, "G-1", "Beta", 11.0, 10, 20)
    r = client.post(f"{URL}/quotes", json=_quote_body("Gamma", [_line("G-1", 10.5, 100)]), headers=analyst_headers)
    assert r.status_code == 201, r.text


def test_brief_targets_come_from_the_best_alternative_and_say_when_there_is_none(client, auth_headers,
                                                                              analyst_headers, viewer_headers,
                                                                              test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _brief_world(client, tid, analyst_headers)
    r = client.get(f"{URL}/negotiation-brief", params={"supplier": "acme"}, headers=viewer_headers)
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    vol = d["volume"]
    assert vol["value"] == pytest.approx(1650.0) and vol["n_orders"] == 3 and vol["n_skus"] == 2
    assert vol["share_pct"] == pytest.approx(100 * 1650 / 1760, abs=0.1)
    s = {x["sku"]: x for x in d["skus"]}
    g = s["G-1"]
    assert g["own_price"] == 12.0 and g["benchmark_price"] == 10.5 and g["benchmark_source"] == "quote"
    assert g["benchmark_supplier"] == "Gamma" and g["status"] == "above_market"
    assert g["target_price"] == 10.5 and g["walk_away_price"] == pytest.approx(10.815)
    assert g["potential_saving"] == pytest.approx((12.0 - 10.5) * 150)
    h = s["H-1"]
    assert h["status"] == "no_benchmark" and h["target_price"] is None and h["walk_away_price"] is None
    codes = [f["code"] for f in d["findings"]]
    assert codes[0] == "volume" and {"above_market", "quote_cheaper", "no_benchmark"} <= set(codes)
    # three fully received orders: fill rate is measured (and fine); no lead-time history -> no on-time claim
    assert d["performance"]["fill_rate"] == 1.0 and d["performance"]["on_time_rate"] is None
    assert "fill_low" not in codes and "on_time_low" not in codes
    assert "Acme" in d["text"] and d["narrative"] is None and d["narrative_status"] is None
    # the walk-away premium is the caller's to set
    d2 = client.get(f"{URL}/negotiation-brief", params={"supplier": "Acme", "walk_away_premium_pct": 10},
                    headers=viewer_headers).json()["data"]
    assert {x["sku"]: x for x in d2["skus"]}["G-1"]["walk_away_price"] == pytest.approx(11.55)


def test_brief_narrative_is_optional_and_degrades_with_a_status(client, auth_headers, analyst_headers, viewer_headers,
                                                                test_tenant, monkeypatch):
    from backend.advice import service as advice
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _brief_world(client, tid, analyst_headers)
    params = {"supplier": "Acme", "narrative": "true", "lang": "es"}

    monkeypatch.setattr(advice, "get_client", lambda tenant_id: None)
    d = client.get(f"{URL}/negotiation-brief", params=params, headers=viewer_headers).json()["data"]
    assert d["narrative"] is None and d["narrative_status"] == "not_configured" and d["findings"]

    class _Msg:
        text = "Open at 10.50."

    class _Resp:
        content = [_Msg()]

    class _Client:
        class messages:
            @staticmethod
            def create(**kw):
                assert "Spanish" in kw["system"]
                return _Resp()
    monkeypatch.setattr(advice, "get_client", lambda tenant_id: _Client())
    d = client.get(f"{URL}/negotiation-brief", params=params, headers=viewer_headers).json()["data"]
    assert d["narrative"] == "Open at 10.50." and d["narrative_status"] == "ok"


def test_brief_for_a_supplier_never_bought_from_says_so_instead_of_inventing(client, auth_headers, viewer_headers):
    _on(client, auth_headers)
    d = client.get(f"{URL}/negotiation-brief", params={"supplier": "Nobody"}, headers=viewer_headers).json()["data"]
    assert d["volume"]["value"] is None and d["skus"] == []
    assert "no_purchases" in [f["code"] for f in d["findings"]]


# ── polish 2026-12-06: what a person was told vs what was true ────────────────

def test_a_table_quote_in_one_foreign_currency_carries_it_to_the_quote(client, auth_headers, analyst_headers,
                                                                       test_tenant):
    """A spreadsheet whose lines all say USD used to come back with no quote
    currency (only PDFs had a header), so the screen left the currency box empty
    and the quote was saved - and compared - as if USD prices were the company's
    own currency."""
    _on(client, auth_headers)
    _stock(test_tenant["id"], "A1", "Alpha")
    r = _parse(client, analyst_headers, "q.csv", b"code,price,currency\nA1,5,usd\nB2,7,USD\n")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["header"]["currency"] == "USD"
    assert "mixed_currencies" not in [w["code"] for w in d["warnings"]]


def test_a_table_quote_in_two_currencies_says_so_instead_of_picking_one(client, auth_headers, analyst_headers):
    _on(client, auth_headers)
    r = _parse(client, analyst_headers, "q.csv", b"code,price,currency\nA1,5,USD\nB2,7,EUR\nC3,1,\n")
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert (d["header"] or {}).get("currency") is None
    warn = [w for w in d["warnings"] if w["code"] == "mixed_currencies"]
    assert warn and warn[0]["params"]["currencies"] == "EUR, USD"


@pytest.mark.parametrize("bad", [9, -1, True])
def test_a_mapping_to_a_column_that_does_not_exist_is_refused(client, auth_headers, analyst_headers, bad):
    """Index 9 of a 2-column file used to read every price as blank (all lines
    skipped, 200); -1 silently read the LAST column."""
    _on(client, auth_headers)
    r = _parse(client, analyst_headers, "q.csv", b"code,price\nA1,5\n",
               mapping=json.dumps({"code": 0, "unit_price": bad}))
    assert r.status_code == 422 and r.json()["error_code"] == "procurement_mapping_invalid", r.text


def test_a_mapping_by_index_reaches_a_column_whose_header_is_blank(client, auth_headers, analyst_headers):
    _on(client, auth_headers)
    r = _parse(client, analyst_headers, "q.csv", b"code,,price\nA1,4.5,99\n",
               mapping=json.dumps({"code": 0, "unit_price": 1}))
    assert r.status_code == 200, r.text
    assert [l["unit_price"] for l in r.json()["data"]["lines"]] == [4.5]


def _xlsx_sheets(sheets) -> bytes:
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    for name, rows in sheets:
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_an_excel_quote_whose_lines_are_not_on_the_first_sheet_is_read(client, auth_headers, analyst_headers):
    """The first non-empty sheet was the only one read: a cover sheet of
    conditions answered "no lines found" for a file full of prices."""
    _on(client, auth_headers)
    data = _xlsx_sheets([("Condiciones", [["Payment 30 days"], ["Delivery FOB"]]),
                         ("Items", [["Code", "Price"], ["A1", 5], ["B2", 6]])])
    d = _parse(client, analyst_headers, "q.xlsx", data).json()["data"]
    assert [l["code"] for l in d["lines"]] == ["A1", "B2"]
    assert "sheets_ignored" not in [w["code"] for w in d["warnings"]]


def test_an_excel_quote_with_prices_on_two_sheets_names_the_sheet_it_did_not_read(client, auth_headers,
                                                                                  analyst_headers):
    _on(client, auth_headers)
    data = _xlsx_sheets([("Tools", [["Code", "Price"], ["A1", 5]]),
                         ("Parts", [["Code", "Price"], ["B2", 6], ["B3", 7]])])
    d = _parse(client, analyst_headers, "q.xlsx", data).json()["data"]
    assert [l["code"] for l in d["lines"]] == ["A1"]
    warn = [w for w in d["warnings"] if w["code"] == "sheets_ignored"]
    assert warn and warn[0]["params"] == {"used": "Tools", "sheets": "Parts"}


def _scope_user(tid, user, names):
    ids = []
    for n in names:
        row = query_one("SELECT id FROM warehouses WHERE tenant_id=%s AND name=%s", (tid, n))
        if not row:
            row = query_one("INSERT INTO warehouses (tenant_id, name, is_default) VALUES (%s,%s,false) RETURNING id",
                            (tid, n))
        ids.append(row["id"])
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps(ids), user["user"]["id"]))


def test_a_user_limited_to_one_warehouse_sees_only_its_purchases(client, auth_headers, viewer_headers, viewer_user,
                                                                 test_tenant):
    """Price gaps listed every branch's prices and quantities, and the forecast
    and the brief were built from every branch's purchases, for a person whose
    access is limited to one warehouse."""
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "G-1", "Widget G")
    _reception(tid, "G-1", "Acme", 10.0, 100, 100, warehouse="Norte")
    _reception(tid, "G-1", "Beta", 12.0, 50, 60, warehouse="Norte")
    _reception(tid, "G-1", "Acme", 30.0, 70, 20, warehouse="Sur")
    _scope_user(tid, viewer_user, ["Norte"])

    gaps = client.get(f"{URL}/price-gaps", params={"months": 12}, headers=viewer_headers).json()["data"]
    assert {r["warehouse"] for g in gaps["gaps"] for r in g["groups"]} == {"Norte"}
    assert gaps["n_observations"] == 2
    assert gaps["total_savings"] == pytest.approx(100.0)             # 50 x (12 - 10)

    brief = client.get(f"{URL}/negotiation-brief", params={"supplier": "Acme"}, headers=viewer_headers).json()["data"]
    assert brief["volume"]["value"] == pytest.approx(1000.0) and brief["volume"]["n_orders"] == 1

    # the last price paid behind a quote comparison is a Norte price, not Sur's
    analyst_sees = client.post(f"{URL}/quotes", json=_quote_body("Gamma", [_line("G-1", 11.0, 10)]),
                               headers=auth_headers)
    assert analyst_sees.status_code == 201, analyst_sees.text
    row = client.get(f"{URL}/comparison", headers=viewer_headers).json()["data"]["skus"][0]
    assert row["last_paid_price"] == 12.0

    r = client.get(f"{URL}/price-forecast", params={"sku": "G-1"}, headers=viewer_headers)
    assert r.status_code == 422 and r.json()["error_params"]["n_observations"] == 2

    # the same company, unrestricted, still sees every branch
    full = client.get(f"{URL}/price-gaps", params={"months": 12}, headers=auth_headers).json()["data"]
    assert full["n_observations"] == 3
    assert client.get(f"{URL}/comparison", headers=auth_headers).json()["data"]["skus"][0]["last_paid_price"] == 30.0
