"""Defects found by a bug hunt over the three optional modules (2026-11-30)."""
import io
import json

import pytest

from backend.db.connection import execute, query_one
from backend.tests.test_module_quality import MAPPING, Q, make_csv, switch, upload
from backend.tests.test_module_procurement import _line, _on, _quote_body, _stock

PROC = "/api/v1/procurement"
PRICING = "/api/v1/pricing"


# ── quality: a partial settings update must keep the field it did not mention ──

def test_quality_settings_patch_keeps_the_field_it_does_not_mention(client, auth_headers, test_tenant):
    switch(client, auth_headers)
    ds = upload(client, auth_headers, make_csv(60)).json()["data"]
    url = f"{Q}/datasets/{ds['id']}/settings"
    assert client.patch(url, json={"target_scrap_pct": 4.0, "baseline_runs": 30}, headers=auth_headers).status_code == 200
    r = client.patch(url, json={"target_scrap_pct": 5.0}, headers=auth_headers)
    assert r.status_code == 200
    row = query_one("SELECT target_scrap_pct, baseline_runs FROM quality_datasets WHERE id=%s", (ds["id"],))
    assert row["target_scrap_pct"] == 5.0
    assert row["baseline_runs"] == 30, "a patch that only names the target erased the baseline"
    # an explicit null still clears a field
    r = client.patch(url, json={"baseline_runs": None}, headers=auth_headers)
    assert r.status_code == 200
    row = query_one("SELECT target_scrap_pct, baseline_runs FROM quality_datasets WHERE id=%s", (ds["id"],))
    assert row["target_scrap_pct"] == 5.0 and row["baseline_runs"] is None


def test_quality_infinite_parameter_cell_does_not_break_the_import(client, auth_headers, test_tenant):
    switch(client, auth_headers)
    lines = make_csv(60).decode().splitlines()
    lines[3] = lines[3].rsplit(",", 1)[0] + ",inf"          # line_speed = inf in one run
    r = upload(client, auth_headers, ("\n".join(lines) + "\n").encode())
    assert r.status_code == 201, r.text
    ds = r.json()["data"]
    n = query_one("SELECT COUNT(*) AS n FROM quality_runs WHERE dataset_id=%s", (ds["id"],))["n"]
    assert n == 60


# ── procurement: a non-finite or overflowing number never reaches the table ────

@pytest.mark.parametrize("field,value", [
    ("unit_price", float("nan")), ("unit_price", float("inf")), ("unit_price", 1e30),
    ("quantity", float("nan")), ("quantity", 1e30), ("moq", float("inf")),
])
def test_quote_line_numbers_must_be_finite_and_in_range(client, auth_headers, analyst_headers, test_tenant,
                                                         field, value):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "P-1", "Prod 1")
    ln = _line("P-1", 5.0)
    ln[field] = value
    body = json.dumps(_quote_body("Acme", [ln]))   # json.dumps writes NaN / Infinity literally
    r = client.post(f"{PROC}/quotes", content=body, headers={**analyst_headers, "Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert query_one("SELECT COUNT(*)::int AS n FROM procurement_quotes WHERE tenant_id=%s", (tid,))["n"] == 0


def test_quote_shipment_cost_must_be_finite(client, auth_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "P-1", "Prod 1")
    body = json.dumps(_quote_body("Acme", [_line("P-1", 5.0)], shipment_cost=float("nan")))
    r = client.post(f"{PROC}/quotes", content=body, headers={**analyst_headers, "Content-Type": "application/json"})
    assert r.status_code == 422, r.text
    assert query_one("SELECT COUNT(*)::int AS n FROM procurement_quotes WHERE tenant_id=%s", (tid,))["n"] == 0


def test_brief_premium_nan_is_refused_not_a_500(client, auth_headers, viewer_headers):
    _on(client, auth_headers)
    r = client.get(f"{PROC}/negotiation-brief?supplier=Acme&walk_away_premium_pct=nan", headers=viewer_headers)
    assert r.status_code == 422, r.text


# ── pricing: a SKU containing "/" is a real SKU and must reach its routes ──────

def test_pricing_routes_accept_a_sku_with_a_slash(client, auth_headers, analyst_headers, test_tenant):
    tid = test_tenant["id"]
    assert client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers).status_code == 200
    _stock(tid, "AB/12", "Slash product")
    r = client.post(f"{PRICING}/competitors", json={"sku": "AB/12", "competitor": "Rival", "price": 9.5},
                    headers=analyst_headers)
    assert r.status_code == 201, r.text
    hist = client.get(f"{PRICING}/competitors/AB%2F12/history", headers=auth_headers)
    assert hist.status_code == 200, hist.text
    assert len(hist.json()["data"]) == 1
    # No analysis yet: the answer is the module's own 409, not a route-not-found 404.
    detail = client.get(f"{PRICING}/skus/AB%2F12", headers=auth_headers)
    assert detail.status_code == 409 and detail.json()["error_code"] == "pricing_no_analysis", detail.text
    hist2 = client.get(f"{PRICING}/skus/AB%2F12/price-history", headers=auth_headers)
    assert hist2.status_code == 409 and hist2.json()["error_code"] == "pricing_no_session", hist2.text


def test_simulating_an_absurd_price_is_refused_not_a_float_overflow(monkeypatch):
    from backend.errors import AppError
    from backend.modules.pricing import recommend

    inp = {"elasticity": {"elasticity": -9.0, "ci_low": -9.5, "ci_high": -8.5, "source": "sku"},
           "current_price": 10.0, "units_per_day": 5.0, "unit_cost": 6.0, "current_stock": 50.0,
           "price_source": "sale_price", "baseline_source": "forecast", "signal": "OK",
           "competitor": None, "settings": {"competitor_band_pct": None}}
    monkeypatch.setattr(recommend, "_sku_inputs", lambda tid, sku: (inp, {}))
    with pytest.raises(AppError) as exc:
        recommend.simulate("t", "SKU", 1e-300)
    assert exc.value.status_code == 422 and exc.value.code == "pricing_invalid_price"


def test_quality_preview_maps_qty_scrap_and_offers_only_numeric_parameters(client, auth_headers):
    switch(client, auth_headers)
    rows = ["timestamp,qty_in,qty_scrap,operator,temperature"]
    for i in range(20):
        rows.append(f"2026-03-01T{i:02d}:00:00Z,1000,{20 + i},{'Ana' if i % 2 else 'Luis'},{180 + i}")
    r = client.post(f"{Q}/preview", headers=auth_headers,
                    files={"file": ("r.csv", io.BytesIO("\n".join(rows).encode()), "text/csv")})
    assert r.status_code == 200, r.text
    d = r.json()["data"]
    assert d["suggested_mapping"]["qty_scrap"] == "qty_scrap"
    assert d["suggested_mapping"]["qty_in"] == "qty_in"
    assert "operator" in d["columns"] and "operator" not in d["numeric_columns"]
    assert "temperature" in d["numeric_columns"]
    assert "operator" not in d["suggested_mapping"]["parameters"]


# ── quality: the dataset ceiling holds under simultaneous imports ──────────────

def test_two_simultaneous_imports_cannot_exceed_the_dataset_ceiling(client, auth_headers, test_tenant, monkeypatch):
    import threading
    from backend.dataframes import quality as dq
    from backend.modules.quality import service as qsvc

    switch(client, auth_headers)
    tid = test_tenant["id"]
    uid = query_one("SELECT id FROM users WHERE tenant_id=%s LIMIT 1", (tid,))["id"]
    monkeypatch.setattr(qsvc, "MAX_DATASETS", 1)
    gate = threading.Barrier(2, timeout=20)
    real = dq.parse_runs

    def parse_after_both_checked(*a, **k):
        gate.wait()                       # both imports have passed the early count check
        return real(*a, **k)
    monkeypatch.setattr(dq, "parse_runs", parse_after_both_checked)
    content = make_csv(40)
    results = []

    def go(name):
        try:
            qsvc.import_file(tid, uid, name, content, "r.csv", MAPPING)
            results.append("ok")
        except Exception as exc:  # noqa: BLE001
            results.append(getattr(exc, "code", repr(exc)))

    ts = [threading.Thread(target=go, args=(n,)) for n in ("a", "b")]
    [t.start() for t in ts]
    [t.join(60) for t in ts]
    assert sorted(results) == ["ok", "quality_dataset_limit"], results
    assert query_one("SELECT COUNT(*)::int AS n FROM quality_datasets WHERE tenant_id=%s", (tid,))["n"] == 1


# ── pricing: previous_price follows the dates, not the order of entry ──────────

def test_a_backdated_price_gets_the_entry_before_it_and_fixes_the_one_after(client, auth_headers,
                                                                          analyst_headers, test_tenant):
    tid = test_tenant["id"]
    assert client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers).status_code == 200
    _stock(tid, "PL-1", "Price log product")
    for price, day in ((10.0, "2026-01-01"), (14.0, "2026-03-01"), (12.0, "2026-02-01")):
        r = client.post(f"{PRICING}/price-log", json={"sku": "PL-1", "price": price, "effective_date": day},
                        headers=analyst_headers)
        assert r.status_code == 201, r.text
    rows = {str(r["effective_date"]): r["previous_price"] for r in
            __import__("backend.db.connection", fromlist=["query"]).query(
                "SELECT effective_date, previous_price FROM pricing_price_log WHERE tenant_id=%s AND sku='PL-1'",
                (tid,))}
    assert rows == {"2026-01-01": None, "2026-02-01": 10.0, "2026-03-01": 12.0}


# ── procurement: confirming the same quote twice saves it once ─────────────────

def test_saving_a_quote_twice_with_the_same_token_creates_one_quote(client, auth_headers, analyst_headers,
                                                                   test_tenant):
    tid = test_tenant["id"]
    _on(client, auth_headers)
    _stock(tid, "P-1", "Prod 1")
    body = _quote_body("Acme", [_line("P-1", 5.0)], client_token="tok-1")
    first = client.post(f"{PROC}/quotes", json=body, headers=analyst_headers)
    second = client.post(f"{PROC}/quotes", json=body, headers=analyst_headers)
    assert first.status_code == 201 and second.status_code == 201, (first.text, second.text)
    assert first.json()["data"]["id"] == second.json()["data"]["id"]
    assert query_one("SELECT COUNT(*)::int AS n FROM procurement_quotes WHERE tenant_id=%s", (tid,))["n"] == 1
    assert query_one("SELECT COUNT(*)::int AS n FROM procurement_quote_lines WHERE tenant_id=%s", (tid,))["n"] == 1
    # a different confirmation is a different quote
    third = client.post(f"{PROC}/quotes", json={**body, "client_token": "tok-2"}, headers=analyst_headers)
    assert third.status_code == 201 and third.json()["data"]["id"] != first.json()["data"]["id"]
