"""Optional pricing module: off by default, elasticity recovered from the company's
own sales file, recommendations inside guard-rails, approval that touches the
stock row's sale price only when the company allowed it."""
import io
import json

import numpy as np
import pandas as pd
import pytest

from backend.db.connection import execute, query, query_one
from backend.inventory import service as inv
from backend.modules.pricing import context as pricing_context

API = "/api/v1/pricing"
LEVELS = (8.0, 9.0, 10.0, 11.0, 12.0)


def _sales(sku, e, seed, n=420, with_price=True, flat=False):
    rng = np.random.default_rng(seed)
    dates = np.datetime64("2025-01-01") + np.arange(n)
    levels = rng.choice(LEVELS, size=n // 9 + 1)
    price = np.repeat(levels, 9)[:n].astype(float)
    if flat:
        price = np.full(n, 10.0)
    dow = (dates.astype(int) + 3) % 7
    month = dates.astype("datetime64[M]").astype(int) % 12
    mu = 40 * (price / 10.0) ** e * np.array([1, 1, 1.05, 1.1, 1.3, 1.5, .8])[dow] \
        * (1 + .3 * np.sin(2 * np.pi * month / 12))
    units = mu * np.exp(rng.normal(0, .08, n))
    df = pd.DataFrame({"sku": sku, "date": pd.to_datetime(dates).strftime("%Y-%m-%d"),
                       "sales": units.round(2)})
    if with_price:
        df["price"] = price
    return df


def _csv(frames):
    return pd.concat(frames).to_csv(index=False).encode()


# SKU-A: e=-1.5 (OK), SKU-U: e=-3 and about to run out, SKU-O: overstock, SKU-F: price never moved
SKUS = {"SKU-A": -1.5, "SKU-U": -3.0, "SKU-O": -2.0}


def _dataset_bytes(with_price=True):
    frames = [_sales(s, e, i, with_price=with_price) for i, (s, e) in enumerate(SKUS.items())]
    frames.append(_sales("SKU-F", -1.5, 9, flat=True, with_price=with_price))
    return _csv(frames)


@pytest.fixture
def pricing_company(client, auth_headers, registered_user):
    """The company with the module on, a completed session over a sales file that
    carries a price column, and stock rows with cost and sale price."""
    tid = registered_user["tenant"]["id"]
    assert client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers).status_code == 200
    return _company(client, auth_headers, tid, _dataset_bytes())


def _company(client, headers, tid, content, name="sales.csv"):
    ds = client.post("/api/v1/datasets", files={"file": (name, content, "text/csv")}, headers=headers)
    assert ds.status_code == 201, ds.text
    sess = client.post("/api/v1/sessions", json={"name": "pricing-test", "description": "x"}, headers=headers)
    sid = sess.json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/dataset", json={"dataset_id": ds.json()["data"]["id"]}, headers=headers)
    client.get(f"/api/v1/sessions/{sid}/inspect", headers=headers)
    client.post(f"/api/v1/sessions/{sid}/configure/columns",
                json={"date_column": "date", "target_column": "sales", "sku_column": "sku"}, headers=headers)
    execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s AND tenant_id = %s", (sid, tid))
    for sku in list(SKUS) + ["SKU-F"]:
        inv.upsert_stock(tid, sku, {"current_stock": 100.0, "unit_cost": 6.0, "sale_price": 10.0,
                                    "category": "Bebidas"})
    return {"tid": tid, "sid": sid, "dataset_id": ds.json()["data"]["id"]}


def _ctx(overrides=None):
    base = {"signal": "OK", "daily_demand": None, "coverage_days": 30.0, "current_stock": 100.0,
            "unit_cost": 6.0, "sale_price": 10.0, "category": "Bebidas", "display_name": None,
            "has_forecast": False, "dead_capital": False}
    overrides = overrides or {}
    return {s: {**base, **overrides.get(s, {})} for s in list(SKUS) + ["SKU-F"]}


@pytest.fixture
def fake_context(monkeypatch):
    state = {"data": _ctx()}
    monkeypatch.setattr(pricing_context, "load_inventory_context", lambda tid, sid: state["data"])
    return state


def _run_analysis(client, headers):
    r = client.post(f"{API}/analysis/run", json={}, headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


# ───────────────────────────── module off / permissions ───────────────────────

OFF_ROUTES = [
    ("GET", "/overview", None), ("GET", "/settings", None), ("PUT", "/settings", {"max_step_pct": 5}),
    ("POST", "/analysis/run", {}), ("GET", "/elasticity", None), ("GET", "/skus/SKU-A", None),
    ("POST", "/recommendations/generate", None), ("GET", "/recommendations", None),
    ("POST", "/recommendations/x/approve", None), ("POST", "/recommendations/x/dismiss", None),
    ("POST", "/simulate", {"sku": "SKU-A", "new_price": 9}), ("GET", "/price-log", None),
    ("POST", "/price-log", {"sku": "SKU-A", "price": 9}), ("GET", "/competitors", None),
    ("POST", "/competitors", {"sku": "SKU-A", "competitor": "X", "price": 9}),
]


@pytest.mark.parametrize("method,path,body", OFF_ROUTES)
def test_every_route_answers_409_when_the_company_has_the_module_off(
        client, auth_headers, analyst_headers, test_tenant, method, path, body):
    tid = test_tenant["id"]
    r = client.request(method, API + path, json=body, headers=analyst_headers) if body is not None \
        else client.request(method, API + path, headers=analyst_headers)
    assert r.status_code == 409, r.text
    assert r.json()["error_code"] == "module_not_enabled"
    for table in ("pricing_settings", "pricing_price_log", "pricing_competitor_prices", "pricing_analysis",
                  "pricing_elasticity", "pricing_recommendations"):
        assert query(f"SELECT 1 FROM {table} WHERE tenant_id = %s", (tid,)) == [], table


def test_viewer_is_denied_every_write_and_nothing_changes(client, viewer_headers, auth_headers, registered_user):
    tid = registered_user["tenant"]["id"]
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    writes = [("PUT", "/settings", {"write_sale_price": True}), ("POST", "/analysis/run", {}),
              ("POST", "/recommendations/generate", None), ("POST", "/recommendations/x/approve", None),
              ("POST", "/recommendations/x/dismiss", None),
              ("POST", "/price-log", {"sku": "A", "price": 5}),
              ("POST", "/competitors", {"sku": "A", "competitor": "X", "price": 5})]
    for method, path, body in writes:
        kw = {"json": body} if body is not None else {}
        assert client.request(method, API + path, headers=viewer_headers, **kw).status_code == 403, path
    up = client.post(f"{API}/competitors/import", files={"file": ("c.csv", b"sku,competitor,price\nA,X,5\n")},
                     headers=viewer_headers)
    assert up.status_code == 403
    for table in ("pricing_settings", "pricing_price_log", "pricing_competitor_prices", "pricing_analysis",
                  "pricing_recommendations"):
        assert query(f"SELECT 1 FROM {table} WHERE tenant_id = %s", (tid,)) == [], table
    # A viewer may read.
    assert client.get(f"{API}/overview", headers=viewer_headers).status_code == 200


# ───────────────────────────── elasticity from the company's file ─────────────

def test_the_elasticity_of_a_known_curve_is_recovered_from_the_uploaded_file(client, auth_headers, pricing_company):
    data = _run_analysis(client, auth_headers)
    tid = pricing_company["tid"]
    assert data["analysis"]["status"] == "ok" and data["analysis"]["session_id"] == pricing_company["sid"]
    row = query_one("SELECT result FROM pricing_elasticity WHERE tenant_id = %s AND sku = 'SKU-A'", (tid,))
    own = row["result"]["own"]
    assert own["status"] == "ok"
    assert own["elasticity"] == pytest.approx(-1.5, abs=0.2)
    assert own["ci_low"] < -1.5 < own["ci_high"] < 0
    assert (own["price_min"], own["price_max"]) == pytest.approx((8.0, 12.0))
    steep = query_one("SELECT result FROM pricing_elasticity WHERE tenant_id = %s AND sku = 'SKU-U'", (tid,))
    assert steep["result"]["own"]["elasticity"] == pytest.approx(-3.0, abs=0.35)


def test_a_price_that_never_moved_is_refused_with_a_code_not_a_number(client, auth_headers, pricing_company):
    data = _run_analysis(client, auth_headers)
    flat = query_one("SELECT result FROM pricing_elasticity WHERE tenant_id = %s AND sku = 'SKU-F'",
                     (pricing_company["tid"],))["result"]
    assert flat["own"]["status"] == "refused" and flat["own"]["code"] == "no_price_variation"
    assert flat["own"]["elasticity"] is None
    # Same category as three estimable SKUs: it borrows the category's elasticity, and says so.
    listing = client.get(f"{API}/elasticity?search=SKU-F", headers=auth_headers).json()["data"]["items"][0]
    assert listing["source"] == "category" and listing["elasticity"] == pytest.approx(-2.0, abs=0.7)
    assert data["counts"]["estimated_category"] == 1 and data["counts"]["estimated_own"] == 3


def test_a_file_with_no_price_column_says_so_and_invents_no_history(client, auth_headers, registered_user):
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    _company(client, auth_headers, registered_user["tenant"]["id"], _dataset_bytes(with_price=False))
    data = _run_analysis(client, auth_headers)
    assert data["analysis"]["status"] == "no_price_column"
    assert query("SELECT 1 FROM pricing_elasticity WHERE tenant_id = %s",
                 (registered_user["tenant"]["id"],)) == []
    rec = client.post(f"{API}/recommendations/generate", headers=auth_headers)
    assert rec.status_code == 409 and rec.json()["error_code"] == "pricing_no_analysis"


def test_price_history_comes_from_the_file_as_runs_of_constant_price(client, auth_headers, pricing_company):
    _run_analysis(client, auth_headers)
    hist = client.get(f"{API}/skus/SKU-A/price-history", headers=auth_headers).json()["data"]
    assert hist["status"] == "ok" and len(hist["runs"]) > 10
    assert {r["price"] for r in hist["runs"]} <= set(LEVELS)
    flat = client.get(f"{API}/skus/SKU-F/price-history", headers=auth_headers).json()["data"]
    assert len(flat["runs"]) == 1 and flat["runs"][0]["price"] == 10.0


# ───────────────────────────── recommendations and guard-rails ────────────────

def test_a_recommendation_never_goes_below_cost_and_never_discounts_a_sku_about_to_run_out(
        client, auth_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.put(f"{API}/settings", json={"min_margin_pct": 20, "max_step_pct": 20}, headers=auth_headers)
    # Without the signal SKU-U (elastic) WOULD be marked down...
    fake_context["data"] = _ctx()
    free = client.get(f"{API}/skus/SKU-U", headers=auth_headers).json()["data"]["recommendation"]
    assert free["action"] == "lower" and free["recommended_price"] < 10.0
    # ...and with PEDIR_YA it must not be.
    fake_context["data"] = _ctx({"SKU-U": {"signal": "PEDIR_YA"}, "SKU-O": {"signal": "SOBRESTOCK",
                                                                           "current_stock": 5000.0,
                                                                           "daily_demand": 40.0, "has_forecast": True}})
    made = client.post(f"{API}/recommendations/generate", headers=auth_headers).json()["data"]
    assert made["created"] >= 1
    rows = query("SELECT * FROM pricing_recommendations WHERE tenant_id = %s AND status = 'proposed'", (tid,))
    by_sku = {r["sku"]: r for r in rows}
    assert "SKU-U" not in by_sku or by_sku["SKU-U"]["recommended_price"] >= by_sku["SKU-U"]["current_price"]
    for r in rows:
        assert r["recommended_price"] >= 6.0 / (1 - 0.20) - 0.01, r["sku"]       # cost + minimum margin
        assert abs(r["recommended_price"] / r["current_price"] - 1) <= 0.2 + 1e-9  # one step at most
    assert by_sku["SKU-A"]["action"] in ("raise", "lower")
    # The overstocked SKU gets a promotion, not a margin maximum, and says how long.
    assert by_sku["SKU-O"]["action"] == "promotion"
    assert by_sku["SKU-O"]["recommended_price"] < by_sku["SKU-O"]["current_price"]
    assert by_sku["SKU-O"]["payload"]["result"]["promotion_days"] >= 1
    # The uncertainty comes from the elasticity interval.
    res = by_sku["SKU-A"]["payload"]["result"]
    assert res["delta_if_elasticity_low"]["margin"] != res["delta_if_elasticity_high"]["margin"]


def test_a_sku_without_cost_gets_a_code_instead_of_a_price(client, auth_headers, pricing_company, fake_context):
    _run_analysis(client, auth_headers)
    fake_context["data"] = _ctx({"SKU-A": {"unit_cost": None}})
    rec = client.get(f"{API}/skus/SKU-A", headers=auth_headers).json()["data"]["recommendation"]
    assert rec["action"] == "hold" and rec["code"] == "no_unit_cost" and rec["recommended_price"] is None


def test_generating_again_supersedes_the_open_suggestions(client, auth_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.post(f"{API}/recommendations/generate", headers=auth_headers)
    first = {r["id"] for r in query("SELECT id FROM pricing_recommendations WHERE tenant_id = %s", (tid,))}
    client.post(f"{API}/recommendations/generate", headers=auth_headers)
    old = query("SELECT status FROM pricing_recommendations WHERE id = ANY(%s)", (list(first),))
    assert old and {r["status"] for r in old} == {"superseded"}
    assert query("SELECT 1 FROM pricing_recommendations WHERE tenant_id = %s AND status = 'proposed'", (tid,))


# ───────────────────────────── approval ────────────────────────────────────────

def _open_rec(client, headers, tid, sku="SKU-A"):
    client.post(f"{API}/recommendations/generate", headers=headers)
    return query_one("SELECT * FROM pricing_recommendations WHERE tenant_id = %s AND sku = %s "
                     "AND status = 'proposed'", (tid, sku))


def _sale_price(tid, sku):
    return query_one("SELECT sale_price FROM inventory_stock WHERE tenant_id = %s AND sku = %s", (tid, sku))["sale_price"]


def test_approving_logs_the_price_but_leaves_the_stock_sale_price_alone_by_default(
        client, auth_headers, viewer_headers, analyst_headers, analyst_user, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    rec = _open_rec(client, auth_headers, tid)
    url = f"{API}/recommendations/{rec['id']}/approve"
    assert client.post(url, headers=viewer_headers).status_code == 403
    assert query_one("SELECT status FROM pricing_recommendations WHERE id = %s", (rec["id"],))["status"] == "proposed"
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []

    r = client.post(url, headers=analyst_headers)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["sale_price_written"] is False
    done = query_one("SELECT * FROM pricing_recommendations WHERE id = %s", (rec["id"],))
    assert done["status"] == "approved" and done["decided_by"] == analyst_user["user"]["id"]
    log = query_one("SELECT * FROM pricing_price_log WHERE tenant_id = %s", (tid,))
    assert (log["sku"], log["source"], log["recommendation_id"]) == ("SKU-A", "recommendation", rec["id"])
    assert log["price"] == rec["recommended_price"]
    assert _sale_price(tid, "SKU-A") == 10.0                      # untouched
    assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'pricing.sale_price_written'",
                 (tid,)) == []
    assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'pricing.recommendation_approved'",
                 (tid,))
    # Deciding twice is refused.
    assert client.post(url, headers=analyst_headers).status_code == 409


def test_approving_writes_the_sale_price_only_when_the_company_turned_that_option_on(
        client, auth_headers, analyst_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    assert client.put(f"{API}/settings", json={"write_sale_price": True}, headers=analyst_headers).status_code == 200
    assert query_one("SELECT write_sale_price FROM pricing_settings WHERE tenant_id = %s", (tid,))["write_sale_price"]
    assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'pricing.settings_changed'", (tid,))
    rec = _open_rec(client, auth_headers, tid)
    r = client.post(f"{API}/recommendations/{rec['id']}/approve", headers=analyst_headers)
    assert r.status_code == 200 and r.json()["data"]["sale_price_written"] is True
    assert _sale_price(tid, "SKU-A") == pytest.approx(rec["recommended_price"])
    assert _sale_price(tid, "SKU-U") == 10.0                      # nobody else moved
    assert query_one("SELECT sale_price_written FROM pricing_recommendations WHERE id = %s",
                     (rec["id"],))["sale_price_written"] is True
    assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'pricing.sale_price_written'", (tid,))


def test_an_approval_is_refused_when_the_facts_changed_since_the_suggestion(
        client, auth_headers, analyst_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.put(f"{API}/settings", json={"max_step_pct": 20}, headers=auth_headers)
    rec = _open_rec(client, auth_headers, tid, "SKU-U")
    assert rec["action"] == "lower"                               # elastic and healthy: a cut
    fake_context["data"] = _ctx({"SKU-U": {"signal": "PEDIR_YA"}})
    r = client.post(f"{API}/recommendations/{rec['id']}/approve", headers=analyst_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "pricing_stale_stock_signal"
    assert r.json()["error_params"]["reason"] == "stock_signal"
    assert query_one("SELECT status FROM pricing_recommendations WHERE id = %s", (rec["id"],))["status"] == "proposed"
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []
    # A cost that rose above the suggested price is refused too.
    fake_context["data"] = _ctx({"SKU-U": {"unit_cost": 9.5}})
    r = client.post(f"{API}/recommendations/{rec['id']}/approve", headers=analyst_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "pricing_stale_below_cost_floor"


def test_dismissing_keeps_the_suggestion_and_changes_no_price(client, auth_headers, analyst_headers,
                                                              pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    rec = _open_rec(client, auth_headers, tid)
    assert client.post(f"{API}/recommendations/{rec['id']}/dismiss", headers=analyst_headers).status_code == 200
    assert query_one("SELECT status FROM pricing_recommendations WHERE id = %s", (rec["id"],))["status"] == "dismissed"
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []
    assert _sale_price(tid, "SKU-A") == 10.0


def test_another_company_cannot_see_or_decide_a_recommendation(
        client, auth_headers, pricing_company, fake_context, make_tenant_user_headers):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    rec = _open_rec(client, auth_headers, tid)
    other = make_tenant_user_headers(role="admin")
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=other)
    for action in ("approve", "dismiss"):
        r = client.post(f"{API}/recommendations/{rec['id']}/{action}", headers=other)
        assert r.status_code == 404 and r.json()["error_code"] == "pricing_recommendation_not_found"
    assert query_one("SELECT status FROM pricing_recommendations WHERE id = %s", (rec["id"],))["status"] == "proposed"
    assert client.get(f"{API}/recommendations", headers=other).json()["data"] == []


# ───────────────────────────── competitors, price log, settings, simulator ────

def test_competitor_prices_are_recorded_compared_and_validated(client, auth_headers, analyst_headers,
                                                               viewer_headers, pricing_company):
    tid = pricing_company["tid"]
    body = {"sku": "SKU-A", "competitor": "Super Norte", "price": 9.0, "observed_on": "2026-11-01"}
    assert client.post(f"{API}/competitors", json=body, headers=viewer_headers).status_code == 403
    assert client.post(f"{API}/competitors", json=body, headers=analyst_headers).status_code == 201
    row = query_one("SELECT * FROM pricing_competitor_prices WHERE tenant_id = %s", (tid,))
    assert (row["sku"], row["competitor"], row["price"], str(row["observed_on"]), row["source"]) == (
        "SKU-A", "Super Norte", 9.0, "2026-11-01", "manual")
    assert client.post(f"{API}/competitors", json={**body, "sku": "NOPE"}, headers=analyst_headers).status_code == 404
    assert client.post(f"{API}/competitors", json={**body, "price": -1}, headers=analyst_headers).status_code == 422
    assert client.post(f"{API}/competitors", json={**body, "observed_on": "2999-01-01"},
                       headers=analyst_headers).status_code == 422
    client.post(f"{API}/competitors", json={**body, "competitor": "Mayorista", "price": 11.0,
                                            "observed_on": "2026-11-20"}, headers=analyst_headers)
    items = client.get(f"{API}/competitors", headers=viewer_headers).json()["data"]["items"]
    assert len(items) == 1 and items[0]["our_price"] == 10.0 and items[0]["n"] == 2
    assert (items[0]["low"], items[0]["high"], items[0]["position"]["where"]) == (9.0, 11.0, "within")
    assert items[0]["position"]["gap_vs_low_pct"] == pytest.approx(11.11, abs=0.01)
    # A newer observation of the same competitor replaces the older one in the comparison.
    client.post(f"{API}/competitors", json={**body, "price": 12.5, "observed_on": "2026-11-25"},
                headers=analyst_headers)
    item = client.get(f"{API}/competitors", headers=viewer_headers).json()["data"]["items"][0]
    assert item["low"] == 11.0 and item["position"]["where"] == "below_all"


def test_competitor_import_stores_the_good_rows_and_lists_the_bad_ones(client, analyst_headers, pricing_company):
    tid = pricing_company["tid"]
    csv = (b"sku,competitor,price,date,url\n"
           b"SKU-A,Super Norte,9.5,2026-11-02,https://x.example/a\n"
           b"SKU-U,Super Norte,abc,2026-11-02,\n"
           b"GHOST,Super Norte,5,2026-11-02,\n"
           b"SKU-O,,5,2026-11-02,\n"
           b"SKU-F,Mayorista,8.25,2026-11-03,\n")
    r = client.post(f"{API}/competitors/import", files={"file": ("comp.csv", csv, "text/csv")}, headers=analyst_headers)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["imported"] == 2 and data["rejected_count"] == 3
    assert {(x["row"], x["code"]) for x in data["rejected"]} == {(3, "invalid_price"), (4, "unknown_sku"),
                                                                 (5, "invalid_competitor")}
    stored = query("SELECT sku, price, source, url FROM pricing_competitor_prices WHERE tenant_id = %s ORDER BY sku", (tid,))
    assert [(s["sku"], s["price"], s["source"]) for s in stored] == [("SKU-A", 9.5, "import"), ("SKU-F", 8.25, "import")]
    assert stored[0]["url"] == "https://x.example/a"
    bad = client.post(f"{API}/competitors/import", files={"file": ("c.csv", b"foo,bar\n1,2\n", "text/csv")},
                      headers=analyst_headers)
    assert bad.status_code == 422 and bad.json()["error_code"] == "pricing_import_columns"


def test_a_competitor_band_caps_the_recommended_price(client, auth_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.put(f"{API}/settings", json={"max_step_pct": 20}, headers=auth_headers)
    client.post(f"{API}/competitors", json={"sku": "SKU-A", "competitor": "X", "price": 10.0}, headers=auth_headers)
    client.put(f"{API}/settings", json={"competitor_band_pct": 0}, headers=auth_headers)
    detail = client.get(f"{API}/skus/SKU-A", headers=auth_headers).json()["data"]["recommendation"]
    assert detail["bounds"]["high"] <= 10.0 and detail["bounds"]["high_rule"] == "competitor_band"
    assert detail.get("recommended_price") is None or detail["recommended_price"] <= 10.0


def test_the_price_log_chains_previous_prices_and_validates(client, analyst_headers, viewer_headers, pricing_company):
    tid = pricing_company["tid"]
    assert client.post(f"{API}/price-log", json={"sku": "SKU-A", "price": 9.5}, headers=viewer_headers).status_code == 403
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []
    assert client.post(f"{API}/price-log", json={"sku": "SKU-A", "price": 9.5,
                                                 "effective_date": "2026-11-01"}, headers=analyst_headers).status_code == 201
    assert client.post(f"{API}/price-log", json={"sku": "SKU-A", "price": 10.5, "note": "Black Friday over"},
                       headers=analyst_headers).status_code == 201
    rows = query("SELECT price, previous_price, source, note FROM pricing_price_log WHERE tenant_id = %s "
                 "ORDER BY created_at", (tid,))
    assert [(r["price"], r["previous_price"], r["source"]) for r in rows] == [(9.5, None, "manual"), (10.5, 9.5, "manual")]
    for bad in ({"sku": "SKU-A", "price": 0}, {"sku": "SKU-A", "price": "x"}, {"sku": "GHOST", "price": 5}):
        assert client.post(f"{API}/price-log", json=bad, headers=analyst_headers).status_code in (404, 422)
    assert len(query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,))) == 2
    assert query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'pricing.price_recorded'", (tid,))
    assert len(client.get(f"{API}/price-log?sku=SKU-A", headers=viewer_headers).json()["data"]) == 2


def test_settings_default_without_a_row_validate_and_persist(client, auth_headers, analyst_headers, viewer_headers,
                                                             registered_user, test_tenant):
    tid = registered_user["tenant"]["id"]
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    got = client.get(f"{API}/settings", headers=viewer_headers).json()["data"]
    assert got["write_sale_price"] is False and got["min_margin_pct"] == 10.0 and got["stored"] is False
    assert query("SELECT 1 FROM pricing_settings WHERE tenant_id = %s", (tid,)) == []     # reading wrote nothing
    for bad in ({"max_step_pct": 0}, {"max_step_pct": 90}, {"min_margin_pct": -1}, {"target_coverage_days": 1}):
        r = client.put(f"{API}/settings", json=bad, headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "pricing_invalid_setting", bad
    assert query("SELECT 1 FROM pricing_settings WHERE tenant_id = %s", (tid,)) == []
    ok = client.put(f"{API}/settings", json={"max_step_pct": 7, "competitor_band_pct": 5}, headers=analyst_headers)
    assert ok.status_code == 200
    row = query_one("SELECT * FROM pricing_settings WHERE tenant_id = %s", (tid,))
    assert (row["max_step_pct"], row["competitor_band_pct"], row["write_sale_price"]) == (7, 5, False)
    client.put(f"{API}/settings", json={"clear_competitor_band": True}, headers=analyst_headers)
    assert query_one("SELECT competitor_band_pct FROM pricing_settings WHERE tenant_id = %s", (tid,))["competitor_band_pct"] is None


def test_the_simulator_matches_the_curve_and_reports_coverage(client, auth_headers, viewer_headers, pricing_company,
                                                              fake_context):
    _run_analysis(client, auth_headers)
    fake_context["data"] = _ctx({"SKU-A": {"daily_demand": 20.0, "has_forecast": True, "current_stock": 200.0}})
    detail = client.get(f"{API}/skus/SKU-A", headers=viewer_headers).json()["data"]["inputs"]
    e = detail["elasticity"]["elasticity"]
    p_ref, q0 = detail["baseline_price"], detail["units_per_day"]
    r = client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 11.0, "horizon_days": 30}, headers=viewer_headers)
    assert r.status_code == 200, r.text
    sim = r.json()["data"]
    q_new = q0 * (11.0 / 10.0) ** e
    assert sim["expected"]["units"] == pytest.approx(q_new * 30, rel=1e-6)
    assert sim["expected"]["margin"] == pytest.approx(q_new * 30 * 5.0, rel=1e-6)
    assert sim["coverage_days_now"] == pytest.approx(200.0 / q0)
    assert sim["coverage_days_new"] == pytest.approx(200.0 / q_new)
    assert sim["delta_if_elasticity_low"]["units"] != sim["delta_if_elasticity_high"]["units"]
    # A price below cost is shown with a warning, not hidden.
    low = client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 5.0}, headers=viewer_headers).json()["data"]
    assert "below_cost" in low["warnings"]
    # Elasticity typed by the user is labelled as theirs.
    mine = client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 11.0, "elasticity": -0.5},
                       headers=viewer_headers).json()["data"]
    assert mine["elasticity_source"] == "user" and mine["elasticity"] == -0.5
    assert client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 11.0, "elasticity": 0.5},
                       headers=viewer_headers).status_code == 422


def test_simulating_before_any_analysis_is_a_409_with_a_code(client, auth_headers, pricing_company):
    r = client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 9}, headers=auth_headers)
    assert r.status_code == 409 and r.json()["error_code"] == "pricing_no_analysis"


def test_the_real_inventory_context_loads_for_a_session_without_forecasts(pricing_company):
    ctx = pricing_context.load_inventory_context(pricing_company["tid"], pricing_company["sid"])
    assert isinstance(ctx, dict)        # no forecast: nothing invented, nothing raised
    assert all(v["daily_demand"] is None for v in ctx.values())


def test_switching_the_module_off_hides_it_but_keeps_its_data(client, auth_headers, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.put("/api/v1/modules/pricing", json={"enabled": False}, headers=auth_headers)
    assert client.get(f"{API}/overview", headers=auth_headers).status_code == 409
    assert query("SELECT 1 FROM pricing_elasticity WHERE tenant_id = %s", (tid,))
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    assert client.get(f"{API}/overview", headers=auth_headers).json()["data"]["counts"]["skus"] == 4


# ───────────────────────────── polish (2026-12-06) ─────────────────────────────

ROOT = "/api/v1"


def _routes():
    """Every route of the pricing router, as (method, path with placeholders filled)."""
    from backend.modules.pricing.api import router
    out = []
    for route in router.routes:
        path = route.path.replace("{sku:path}", "SKU-A").replace("{rec_id}", "x")
        for method in sorted(route.methods):
            out.append((method, path))
    return out


def _call(client, method, path, headers):
    if path.endswith("/competitors/import"):
        return client.post(ROOT + path, files={"file": ("c.csv", b"sku,competitor,price\nSKU-A,X,5\n")},
                           headers=headers)
    kw = {"json": {"sku": "SKU-A", "competitor": "X", "price": 5, "new_price": 5}} \
        if method in ("POST", "PUT") else {}
    return client.request(method, ROOT + path, headers=headers, **kw)


def test_every_route_of_the_router_is_off_when_the_module_is_off(client, analyst_headers, test_tenant):
    """OFF_ROUTES is a hand list; this walks the router itself, so a route added
    later (or the import / history routes the list never named) cannot answer
    for a company that has the module off."""
    routes = _routes()
    assert len(routes) >= 18
    for method, path in routes:
        r = _call(client, method, path, analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "module_not_enabled", (method, path, r.text)
    assert query("SELECT 1 FROM pricing_competitor_prices WHERE tenant_id = %s", (test_tenant["id"],)) == []


def _scope(user_id, scope):
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
            (None if scope is None else json.dumps(scope), user_id))


def test_a_warehouse_scoped_user_gets_no_company_wide_pricing_route(
        client, auth_headers, analyst_headers, analyst_user, pricing_company):
    """The module prices a product for the whole company from its stock summed over
    every warehouse, and an approval writes the sale price on every warehouse's
    row. A user limited to some warehouses saw those totals and could write
    those prices; every route now refuses them, as other company-wide screens do."""
    _scope(analyst_user["user"]["id"], [])
    for method, path in _routes():
        r = _call(client, method, path, analyst_headers)
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals", (
            method, path, r.text)
    tid = pricing_company["tid"]
    for table in ("pricing_competitor_prices", "pricing_price_log", "pricing_settings", "pricing_analysis"):
        assert query(f"SELECT 1 FROM {table} WHERE tenant_id = %s", (tid,)) == [], table


def test_a_scoped_analyst_cannot_approve_a_sale_price_onto_every_warehouse(
        client, auth_headers, analyst_headers, analyst_user, pricing_company, fake_context):
    tid = pricing_company["tid"]
    _run_analysis(client, auth_headers)
    client.put(f"{API}/settings", json={"write_sale_price": True}, headers=auth_headers)
    rec = _open_rec(client, auth_headers, tid)
    url = f"{API}/recommendations/{rec['id']}/approve"
    _scope(analyst_user["user"]["id"], [])
    r = client.post(url, headers=analyst_headers)
    assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"
    assert query_one("SELECT status FROM pricing_recommendations WHERE id = %s", (rec["id"],))["status"] == "proposed"
    assert _sale_price(tid, "SKU-A") == 10.0
    assert query("SELECT 1 FROM pricing_price_log WHERE tenant_id = %s", (tid,)) == []
    # The same analyst with every warehouse approves it.
    _scope(analyst_user["user"]["id"], None)
    r = client.post(url, headers=analyst_headers)
    assert r.status_code == 200 and r.json()["data"]["sale_price_written"] is True
    assert _sale_price(tid, "SKU-A") == pytest.approx(rec["recommended_price"])


def _import(client, headers, content, name="comp.csv"):
    return client.post(f"{API}/competitors/import", files={"file": (name, content, "text/csv")}, headers=headers)


def test_competitor_import_reads_decimal_comma_prices(client, viewer_headers, analyst_headers, pricing_company):
    """LatAm files write 12,50. They were rejected row by row as invalid prices."""
    tid = pricing_company["tid"]
    csv = ("sku;competidor;precio;fecha\n"
           "SKU-A;Super Norte;12,50;2026-11-02\n"
           "SKU-F;Mayorista;1.250,75;2026-11-03\n"
           "SKU-O;Tienda;₡ 9,90;2026-11-03\n").encode("utf-8")
    assert _import(client, viewer_headers, csv).status_code == 403
    assert query("SELECT 1 FROM pricing_competitor_prices WHERE tenant_id = %s", (tid,)) == []
    r = _import(client, analyst_headers, csv)
    assert r.status_code == 200, r.text
    assert r.json()["data"]["imported"] == 3 and r.json()["data"]["rejected_count"] == 0, r.text
    stored = {s["sku"]: s["price"] for s in query(
        "SELECT sku, price FROM pricing_competitor_prices WHERE tenant_id = %s", (tid,))}
    assert stored == {"SKU-A": 12.5, "SKU-F": 1250.75, "SKU-O": 9.9}


def test_competitor_import_refuses_a_dot_that_could_be_thousands_or_decimals(client, analyst_headers,
                                                                             pricing_company):
    """"1.250" next to "980" is 1250 or 1.25 and nothing in the file says which.
    It was stored as 1.25 in silence; now that row is refused with its reason
    and the unambiguous row still goes in."""
    tid = pricing_company["tid"]
    csv = b"sku,competitor,price\nSKU-A,Super Norte,1.250\nSKU-F,Mayorista,980\n"
    r = _import(client, analyst_headers, csv)
    assert r.status_code == 200, r.text
    data = r.json()["data"]
    assert data["imported"] == 1 and data["rejected"] == [{"row": 2, "code": "ambiguous_price"}], data
    stored = query("SELECT sku, price FROM pricing_competitor_prices WHERE tenant_id = %s", (tid,))
    assert [(s["sku"], s["price"]) for s in stored] == [("SKU-F", 980.0)]


def test_competitor_import_from_excel_matches_numeric_product_codes(client, analyst_headers, pricing_company):
    """Excel hands a code column with one blank cell back as floats: 12345
    became "12345.0" and the row was rejected as an unknown product."""
    tid = pricing_company["tid"]
    inv.upsert_stock(tid, "12345", {"current_stock": 5.0, "unit_cost": 3.0, "sale_price": 6.0})
    buf = io.BytesIO()
    pd.DataFrame({"sku": [12345, None], "competitor": ["Rival", "Otro"], "price": [5.5, 6.0]}).to_excel(
        buf, index=False)
    r = client.post(f"{API}/competitors/import", headers=analyst_headers,
                    files={"file": ("comp.xlsx", buf.getvalue(),
                                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["imported"] == 1, r.text
    assert r.json()["data"]["rejected"] == [{"row": 3, "code": "unknown_sku"}], r.text
    rows = query("SELECT sku, price FROM pricing_competitor_prices WHERE tenant_id = %s", (tid,))
    assert [(x["sku"], x["price"]) for x in rows] == [("12345", 5.5)]


def test_an_import_over_five_mb_names_the_row_ceiling_the_message_quotes(client, analyst_headers,
                                                                         pricing_company):
    """The sentence reads "at most {max} rows or 5 MB"; the byte check sent only
    `max_mb`, so the screen printed a raw {max}."""
    big = b"sku,competitor,price\n" + b"SKU-A,X,5\n" * (5 * 1024 * 1024 // 10 + 10)
    r = _import(client, analyst_headers, big)
    assert r.status_code == 413 and r.json()["error_code"] == "pricing_import_too_large"
    assert r.json()["error_params"]["max"] == 5000
    assert query("SELECT 1 FROM pricing_competitor_prices WHERE tenant_id = %s", (pricing_company["tid"],)) == []


def test_an_invalid_setting_names_which_one_as_a_reason_the_screen_translates(client, analyst_headers,
                                                                              pricing_company):
    """The sentence quoted the internal field name ("min_margin_pct") to the user."""
    r = client.put(f"{API}/settings", json={"min_margin_pct": 99}, headers=analyst_headers)
    assert r.status_code == 422 and r.json()["error_code"] == "pricing_invalid_setting"
    assert r.json()["error_params"]["reason"] == "min_margin_pct"
    assert query("SELECT 1 FROM pricing_settings WHERE tenant_id = %s", (pricing_company["tid"],)) == []


def test_a_sales_file_written_with_decimal_commas_is_analysed(client, auth_headers, registered_user):
    """A LatAm sales file ("8,00" ; "38,51") read every price as missing: the
    analysis said "ok" and refused every product with `no_price`, and every
    fractional quantity row was dropped."""
    tid = registered_user["tenant"]["id"]
    client.put("/api/v1/modules/pricing", json={"enabled": True}, headers=auth_headers)
    frames = [_sales(s, e, i) for i, (s, e) in enumerate(SKUS.items())]
    content = pd.concat(frames).to_csv(index=False, sep=";", decimal=",").encode()
    assert b"8,0" in content and b";" in content
    _company(client, auth_headers, tid, content)
    data = _run_analysis(client, auth_headers)
    assert data["analysis"]["status"] == "ok"
    own = query_one("SELECT result FROM pricing_elasticity WHERE tenant_id = %s AND sku = 'SKU-A'",
                    (tid,))["result"]["own"]
    assert own["status"] == "ok", own
    assert own["elasticity"] == pytest.approx(-1.5, abs=0.2)
    assert (own["price_min"], own["price_max"]) == pytest.approx((8.0, 12.0))


def test_a_sales_price_column_that_could_be_thousands_or_decimals_is_refused_not_guessed(tmp_path):
    from backend.dataframes import pricing_data
    path = tmp_path / "s.csv"
    rows = ["sku;date;sales;price"] + [f"A;2025-01-{d:02d};5;₡{'1.250' if d % 2 else '980'}" for d in range(1, 29)]
    path.write_text("\n".join(rows), encoding="utf-8")
    res = pricing_data.analyze(str(path), {"sku": "sku", "date": "date", "units": "sales", "mapped": {}})
    assert res["status"] == "ambiguous_number_format"


def test_the_simulator_treats_a_zero_cost_as_unknown_like_the_recommendation(
        client, auth_headers, viewer_headers, pricing_company, fake_context):
    """A recommendation holds with `no_unit_cost` on a cost of 0; the simulator
    showed a margin equal to the revenue for the same product."""
    _run_analysis(client, auth_headers)
    fake_context["data"] = _ctx({"SKU-A": {"unit_cost": 0.0, "daily_demand": 20.0, "has_forecast": True}})
    rec = client.get(f"{API}/skus/SKU-A", headers=viewer_headers).json()["data"]["recommendation"]
    assert rec["code"] == "no_unit_cost"
    sim = client.post(f"{API}/simulate", json={"sku": "SKU-A", "new_price": 11.0}, headers=viewer_headers)
    assert sim.status_code == 200, sim.text
    data = sim.json()["data"]
    assert "no_unit_cost" in data["warnings"]
    assert data["expected"]["margin"] is None and data["current"]["margin"] is None
