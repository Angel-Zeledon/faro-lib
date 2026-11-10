"""`GET /inventory/roi/what-if`: the last N months replayed with StockAI's policy,
with a simple rule, and set against what the company's own records show.

The dataset is tiny and regular on purpose, so every expected number below is
worked out by hand in the comment next to it:

  * SKU A sells 10 every day from 2026-01-01 to 2026-03-31 (90 days).
  * SKU B sells 6 every third day; the other days are simply absent from the
    file and must be read as zero sales, not as missing buckets.

With months=1 the window is the last 30 days, 2026-03-02 .. 2026-03-31, and
the 60 days before it are the history the policy learns from.
"""
import csv
import io
from datetime import date, datetime, timedelta, timezone

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one
from backend.sessions.service import force_status

URL = "/api/v1/inventory/roi/what-if"
DAY0 = date(2026, 1, 1)


def _csv() -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["date", "sku", "sales"])
    for i in range(90):
        d = (DAY0 + timedelta(days=i)).isoformat()
        w.writerow([d, "A", 10])
        if i % 3 == 0:
            w.writerow([d, "B", 6])
    return buf.getvalue().encode()


def _active_session(client, headers, tenant_id: str) -> str:
    r = client.post("/api/v1/datasets",
                    files={"file": ("history.csv", _csv(), "text/csv")}, headers=headers)
    assert r.status_code == 201, r.text
    ds_id = r.json()["data"]["id"]
    r = client.post("/api/v1/sessions", json={"name": "what-if"}, headers=headers)
    assert r.status_code == 201, r.text
    sid = r.json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/dataset", json={"dataset_id": ds_id}, headers=headers)
    client.get(f"/api/v1/sessions/{sid}/inspect", headers=headers)
    r = client.post(f"/api/v1/sessions/{sid}/configure/columns",
                    json={"date_column": "date", "target_column": "sales", "sku_column": "sku"},
                    headers=headers)
    assert r.status_code in (200, 201), r.text
    force_status(tenant_id, sid, "COMPLETED")
    return sid


def _stock_a(tenant_id: str, unit_cost: float = 3.0) -> None:
    execute(
        """INSERT INTO inventory_stock (tenant_id, sku, display_name, current_stock,
               lead_time_days, service_level, unit_cost, sale_price, moq)
           VALUES (%s, 'A', 'Product A', 0, 2, 0.95, %s, 7, 1)""",
        (tenant_id, unit_cost))


def _get(client, headers, months=1) -> dict:
    r = client.get(f"{URL}?months={months}", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _sku(payload: dict, sku: str) -> dict:
    return next(r for r in payload["skus"] if r["sku"] == sku)


def _at(day: str) -> datetime:
    return datetime.fromisoformat(day).replace(hour=12, tzinfo=timezone.utc)


@pytest.fixture
def tenant_id(registered_user):
    return registered_user["tenant"]["id"]


class TestReplayWithoutARecord:

    def test_window_assumptions_and_exact_replay(self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        d = _get(client, auth_headers)

        assert d["status"] == "ok"
        assert d["grain"] == "daily"
        assert d["window"] == {"months": 1, "buckets": 30,
                               "from": "2026-03-02", "to": "2026-03-31"}
        assert d["skus_simulated"] == 2
        a = _sku(d, "A")
        # No stock record: both columns start from StockAI's order-up-to level,
        # 10/day x (lead 2 + review 1) + safety 0 (the past never varied) = 30.
        assert a["starting_stock"] == 30.0
        assert a["starting_stock_source"] == "assumed_order_up_to"
        assert a["lead_time_days"] == 2.0

        # StockAI, rop 30 every day:
        #   t0 pos 30, no order -> 20;  t1 pos 20, order 10 -> 10
        #   t2 pos 20 (10 in transit), order 10 -> 0 ... every later day an
        #   arrival of 10, an order of 10 and a shelf that closes at 0.
        s = a["stockai"]
        assert s["orders_placed"] == 29 and s["units_ordered"] == 290.0
        assert s["units_short"] == 0.0 and s["stockout_buckets"] == 0
        assert s["empty_buckets"] == 28
        assert s["avg_inventory"] == 1.0                       # (20 + 10) / 30
        assert s["capital_tied_up"] == 3.0
        assert s["lost_sales_value"] == 0.0

        # Simple rule: day 1 orders the previous 30 days' 300 (lands day 3),
        # then nothing until the window ends. Closes 20, 10, 300, 290, ... 30.
        r = a["simple_rule"]
        assert r["orders_placed"] == 1 and r["units_ordered"] == 300.0
        assert r["units_short"] == 0.0 and r["empty_buckets"] == 0
        assert r["avg_inventory"] == 155.0                     # 4650 / 30
        assert r["capital_tied_up"] == 465.0

        # B has no inventory row: the product's defaults, said out loud.
        b = _sku(d, "B")
        assert b["lead_time_days"] == 15.0
        assert b["stockai"]["total_demand"] == 60.0            # 10 sale days x 6
        assert b["stockai"]["capital_tied_up"] is None
        assert d["assumptions"]["lead_time_days"]["defaulted_skus"] == 1
        assert d["assumptions"]["unit_cost_skus"] == 1
        assert d["assumptions"]["starting_stock"] == {
            "stock_record": 0, "assumed_order_up_to": 2}
        assert d["assumptions"]["forecast"]["skus_trailing_average"] == 2
        assert d["assumptions"]["lookback_buckets"] == 56
        assert d["assumptions"]["rule_period_buckets"] == 30

        assert d["stockai"]["total_demand"] == 360.0
        assert d["stockai"]["capital_tied_up"] == 3.0 and d["stockai"]["capital_skus"] == 1
        assert d["actual"] is None and d["actual_skus"] == 0

    def test_too_short_a_history_says_how_far_back_it_can_go(
            self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        d = _get(client, auth_headers, months=12)
        assert d["status"] == "insufficient_history"
        assert d["max_months"] == 2                            # (90 - 30) days / 30

    def test_no_completed_session(self, client, auth_headers):
        assert _get(client, auth_headers)["status"] == "no_session"

    def test_a_changed_cost_is_not_served_from_the_cache(
            self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        assert _sku(_get(client, auth_headers), "A")["stockai"]["capital_tied_up"] == 3.0
        execute("UPDATE inventory_stock SET unit_cost = 4, updated_at = NOW() "
                "WHERE tenant_id = %s AND sku = 'A'", (tenant_id,))
        assert _sku(_get(client, auth_headers), "A")["stockai"]["capital_tied_up"] == 4.0


class TestTheSuppliersOrderCadence:
    """The replay reviews each SKU as often as the Panel's recommendation
    assumes the buyer orders: its supplier's `review_period_days`. It used to
    review every bucket regardless, so a weekly buyer was shown a policy that
    ordered daily."""

    def _weekly_supplier_for_a(self, tenant_id: str, review_days: int = 7) -> None:
        execute("INSERT INTO suppliers (tenant_id, name, review_period_days, active) "
                "VALUES (%s, 'Weekly Co', %s, TRUE)", (tenant_id, review_days))
        execute("UPDATE inventory_stock SET supplier = 'Weekly Co' "
                "WHERE tenant_id = %s AND sku = 'A'", (tenant_id,))

    def test_a_weekly_supplier_is_reviewed_weekly(self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        self._weekly_supplier_for_a(tenant_id)
        d = _get(client, auth_headers)

        a = _sku(d, "A")
        # Order-up-to: 10/day x (lead 2 + review 7) + safety 0 = 90.
        assert a["starting_stock"] == 90.0
        # Reviews only on buckets 0, 7, 14, 21 and 28 of the 30-day window.
        assert 1 <= a["stockai"]["orders_placed"] <= 5
        assert a["stockai"]["units_short"] == 0.0
        # B has no supplier: reviewed every bucket, and the payload says so.
        assert _sku(d, "B")["stockai"]["orders_placed"] > 5
        assert d["assumptions"]["review_buckets"] == {
            "min": 1.0, "max": 7.0, "median": 7.0, "undeclared_skus": 1}

    def test_no_supplier_cadence_reviews_every_bucket(self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        d = _get(client, auth_headers)
        assert _sku(d, "A")["stockai"]["orders_placed"] == 29
        assert d["assumptions"]["review_buckets"] == {
            "min": 1.0, "max": 1.0, "median": 1.0, "undeclared_skus": 2}

    def test_a_changed_cadence_is_not_served_from_the_cache(
            self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        self._weekly_supplier_for_a(tenant_id)
        assert _sku(_get(client, auth_headers), "A")["starting_stock"] == 90.0
        execute("UPDATE suppliers SET review_period_days = 14 "
                "WHERE tenant_id = %s AND name = 'Weekly Co'", (tenant_id,))
        # 10/day x (2 + 14) = 160.
        assert _sku(_get(client, auth_headers), "A")["starting_stock"] == 160.0


class TestAgainstTheCompanysOwnRecord:

    def _record(self, tenant_id: str) -> None:
        # Opening level 50 the day before the window, then five writes inside it
        # (>= one a week over 30 days, so the record covers the window).
        for day, level in [("2026-03-01", 50), ("2026-03-05", 0), ("2026-03-10", 40),
                           ("2026-03-15", 0), ("2026-03-20", 25), ("2026-03-25", 10)]:
            execute("INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, "
                    "warehouse, recorded_at) VALUES (%s, 'A', %s, 'principal', %s)",
                    (tenant_id, level, _at(day)))

    def _po(self, tenant_id: str, day: str, lines: list, cancelled: bool = False) -> None:
        row = query_one(
            "INSERT INTO inventory_po_log (tenant_id, generated_at, cancelled_at) "
            "VALUES (%s, %s, %s) RETURNING id",
            (tenant_id, _at(day), _at(day) if cancelled else None))
        for sku, status, qty in lines:
            execute("INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, "
                    "recommended_qty, final_qty, status) VALUES (%s, %s, %s, %s, %s, %s)",
                    (row["id"], tenant_id, sku, qty, qty, status))

    def test_observed_column_and_same_skus_comparison(self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        self._record(tenant_id)
        self._po(tenant_id, "2026-03-06", [("A", "approved", 40)])
        self._po(tenant_id, "2026-03-16", [("A", "modified", 25), ("A", "rejected", 0)])
        self._po(tenant_id, "2026-03-20", [("A", "approved", 100)], cancelled=True)
        self._po(tenant_id, "2026-02-15", [("A", "approved", 30)])     # before the window

        d = _get(client, auth_headers)
        assert d["actual_skus"] == 1
        a = _sku(d, "A")
        assert a["starting_stock"] == 50.0 and a["starting_stock_source"] == "stock_record"

        # Closing levels: 50 x3 (Mar 2-4), 0 x5, 40 x5, 0 x5, 25 x5, 10 x7.
        obs = d["actual"]["observed"]
        assert obs["skus"] == 1
        assert obs["empty_buckets"] == 10
        assert obs["avg_inventory"] == 18.17                   # 545 / 30
        assert obs["capital_tied_up"] == 54.5                  # 545 / 30 * 3
        assert obs["orders_placed"] == 2 and obs["units_ordered"] == 65.0
        assert obs["units_short"] is None and obs["fill_rate"] is None
        assert obs["total_demand"] == 300.0

        # StockAI from the recorded 50: no order until t3 (pos 20 < 30); from
        # t4 on, the shelf closes at 0 with 10 arriving and 10 ordered each day.
        s = d["actual"]["stockai"]
        assert s["skus"] == 1
        assert s["orders_placed"] == 27 and s["units_ordered"] == 270.0
        assert s["empty_buckets"] == 26
        assert s["avg_inventory"] == 3.33                      # (40+30+20+10) / 30
        assert s["units_short"] == 0.0

        # Simple rule from 50: 300 lands on day 3; closes 40, 30, 320 ... 50.
        r = d["actual"]["simple_rule"]
        assert r["avg_inventory"] == 175.0                     # 5250 / 30
        assert r["empty_buckets"] == 0 and r["orders_placed"] == 1

        assert d["assumptions"]["starting_stock"] == {
            "stock_record": 1, "assumed_order_up_to": 1}

    def test_a_sparse_record_does_not_count_as_one(self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        # Opening level plus a single write in 30 days: a level carried forward
        # for a month says nothing about the month.
        for day, level in [("2026-03-01", 50), ("2026-03-15", 5)]:
            execute("INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, "
                    "warehouse, recorded_at) VALUES (%s, 'A', %s, 'principal', %s)",
                    (tenant_id, level, _at(day)))
        d = _get(client, auth_headers)
        assert d["actual"] is None and d["actual_skus"] == 0
        assert _sku(d, "A")["starting_stock_source"] == "assumed_order_up_to"


class TestBacktestForecast:

    def test_a_backtest_trained_before_the_window_drives_the_policy(
            self, client, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        _stock_a(tenant_id)
        r = client.post("/api/v1/sessions", json={"name": "bt"}, headers=auth_headers)
        bt = r.json()["data"]["id"]
        execute("UPDATE sessions SET is_backtest = TRUE, granularity = 'daily' "
                "WHERE id = %s AND tenant_id = %s", (bt, tenant_id))
        points = [{"date": (date(2026, 3, 1) + timedelta(days=k)).isoformat(), "value": 20.0}
                  for k in range(41)]                          # Mar 1 .. Apr 10
        session_store.set_forecasts(tenant_id, bt, {"A": {"m": {"forecast": points}}})
        force_status(tenant_id, bt, "COMPLETED")

        d = _get(client, auth_headers)
        f = d["assumptions"]["forecast"]
        assert f["backtest_session_id"] == bt
        assert f["skus_from_backtest"] == 1 and f["skus_trailing_average"] == 1
        # rop = 20 x 3 = 60 every day, start 60: closes 50, 40, then 30 for good,
        # ordering 10 a day from t1.
        s = _sku(d, "A")["stockai"]
        assert _sku(d, "A")["starting_stock"] == 60.0
        assert s["orders_placed"] == 29 and s["units_ordered"] == 290.0
        assert s["avg_inventory"] == 31.0                      # (50 + 40 + 28*30) / 30
        assert s["empty_buckets"] == 0

    def test_a_backtest_that_starts_after_the_window_opens_is_not_used(
            self, client, auth_headers, tenant_id):
        """Its training data overlaps the window: reading it would be peeking."""
        _active_session(client, auth_headers, tenant_id)
        r = client.post("/api/v1/sessions", json={"name": "bt-late"}, headers=auth_headers)
        bt = r.json()["data"]["id"]
        execute("UPDATE sessions SET is_backtest = TRUE, granularity = 'daily' "
                "WHERE id = %s AND tenant_id = %s", (bt, tenant_id))
        points = [{"date": (date(2026, 3, 10) + timedelta(days=k)).isoformat(), "value": 99.0}
                  for k in range(30)]
        session_store.set_forecasts(tenant_id, bt, {"A": {"m": {"forecast": points}}})
        force_status(tenant_id, bt, "COMPLETED")
        d = _get(client, auth_headers)
        assert d["assumptions"]["forecast"]["backtest_session_id"] is None
        assert d["assumptions"]["forecast"]["skus_from_backtest"] == 0


class TestAccess:

    def test_viewer_can_read_and_nothing_is_written(
            self, client, viewer_headers, auth_headers, tenant_id):
        _active_session(client, auth_headers, tenant_id)
        count = ("SELECT (SELECT COUNT(*) FROM inventory_po_log WHERE tenant_id = %s) "
                 "+ (SELECT COUNT(*) FROM inventory_snapshots WHERE tenant_id = %s) "
                 "+ (SELECT COUNT(*) FROM inventory_stock WHERE tenant_id = %s) AS n")
        before = query_one(count, (tenant_id,) * 3)["n"]
        assert _get(client, viewer_headers)["status"] == "ok"
        assert query_one(count, (tenant_id,) * 3)["n"] == before

    def test_requires_authentication(self, client):
        assert client.get(URL).status_code in (401, 403)

    def test_months_out_of_range_is_refused(self, client, auth_headers):
        assert client.get(f"{URL}?months=13", headers=auth_headers).status_code == 422
