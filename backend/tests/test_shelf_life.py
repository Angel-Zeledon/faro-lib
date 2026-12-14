"""Shelf life and lots with expiry dates (backend/inventory/lot_service.py,
shelf_life_math.py).

Three groups. The pure class pins the arithmetic with answers worked out by
hand. The DB classes pin the endpoints (permission pair, tenant isolation,
state read back from the tables), the effect on the purchase recommendation,
the reception/undo round trip and the daily bell alert. The "nothing changes"
class is the contract of the feature: a product with no shelf life and no lots
gets exactly the recommendation it always got.
"""
import uuid
from datetime import date, timedelta

import pytest

from backend.db import session_store
from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.inventory import lot_service as lots
from backend.inventory import service as inv_svc
from backend.inventory import shelf_life_math as m
from backend.sessions.service import create_session
from tests.fixtures.planning_sessions import mark_completed, tenant_of

# Hand-worked numbers assume no order cadence (review period 0) and no
# assumed lead-time spread (conftest.no_lead_time_spread).
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")

TODAY = date(2026, 11, 30)


def _lot(qty, days, code="L", lot_id=None):
    return {"id": lot_id or code, "lot_code": code, "quantity": qty,
            "expiry_date": TODAY + timedelta(days=days), "warehouse": "principal"}


# ── Pure arithmetic, answers worked out by hand ──────────────────────────────

class TestFefoArithmetic:
    def test_lot_expiring_in_10_days_with_demand_3_and_50_units_puts_20_at_risk(self):
        effective = m.effective_lots([_lot(50, 10)], 50)
        judged = m.fefo_at_risk(effective, 3.0, TODAY)
        assert judged[0]["sold_before_expiry"] == 30.0     # 10 days x 3/day
        assert judged[0]["at_risk"] == 20.0                # 50 - 30
        assert judged[0]["expired"] is False and judged[0]["days_left"] == 10

    def test_a_lot_that_sells_out_in_time_has_nothing_at_risk(self):
        judged = m.fefo_at_risk(m.effective_lots([_lot(30, 10)], 30), 3.0, TODAY)
        assert judged[0]["at_risk"] == 0.0

    def test_units_left_on_an_expired_lot_free_the_demand_for_the_next_lot(self):
        # A: 10 units, expires day 2. At 3/day it sells 6 and loses 4. From day 2
        # the demand moves on to B: 100 units, expires day 20 -> 18 days x 3 = 54
        # sold, 46 at risk. (The naive "cumulative demand" rule would say 100 -
        # (60 - 10) = 50.)
        judged = m.fefo_at_risk(m.effective_lots([_lot(10, 2, "A"), _lot(100, 20, "B")], 110), 3.0, TODAY)
        by = {j["lot_code"]: j for j in judged}
        assert (by["A"]["sold_before_expiry"], by["A"]["at_risk"]) == (6.0, 4.0)
        assert (by["B"]["sold_before_expiry"], by["B"]["at_risk"]) == (54.0, 46.0)

    def test_a_lot_that_runs_out_early_hands_the_demand_to_the_next(self):
        # A: 6 units sells out in 2 days (expires day 10); B starts at day 2:
        # 8 days x 3 = 24 of its 100 sell before day 10? B expires day 12 -> 10
        # days x 3 = 30 sold, 70 at risk.
        judged = m.fefo_at_risk(m.effective_lots([_lot(6, 10, "A"), _lot(100, 12, "B")], 106), 3.0, TODAY)
        by = {j["lot_code"]: j for j in judged}
        assert by["A"]["at_risk"] == 0.0
        assert (by["B"]["sold_before_expiry"], by["B"]["at_risk"]) == (30.0, 70.0)

    def test_an_expired_lot_is_entirely_at_risk(self):
        judged = m.fefo_at_risk(m.effective_lots([_lot(40, -3)], 40), 3.0, TODAY)
        assert judged[0]["expired"] is True and judged[0]["at_risk"] == 40.0

    def test_zero_demand_loses_the_whole_lot(self):
        judged = m.fefo_at_risk(m.effective_lots([_lot(40, 30)], 40), 0.0, TODAY)
        assert judged[0]["at_risk"] == 40.0

    def test_lots_summing_above_stock_lose_the_earliest_first(self):
        # 100 recorded, 70 on the shelf: 30 units were sold, from the lot that
        # expires first.
        eff = m.effective_lots([_lot(40, 5, "A"), _lot(60, 15, "B")], 70)
        assert [(e["lot_code"], e["remaining"]) for e in eff] == [("A", 10.0), ("B", 60.0)]
        # ... and 45 on the shelf drains A entirely and eats into B.
        eff = m.effective_lots([_lot(40, 5, "A"), _lot(60, 15, "B")], 45)
        assert [(e["lot_code"], e["remaining"]) for e in eff] == [("B", 45.0)]

    def test_stock_above_the_lots_is_unlotted_and_never_at_risk(self):
        eff = m.effective_lots([_lot(10, 5)], 500)
        assert sum(e["remaining"] for e in eff) == 10.0


class TestPurchaseCap:
    def test_shelf_life_30_caps_500_at_30_times_demand_minus_usable_stock(self):
        cap = m.purchase_cap(30, 10.0, usable=100.0)
        assert cap["cap"] == 200                           # 30 x 10 - 100
        qty, note = m.apply_cap(500.0, cap, moq=1)
        assert qty == 200.0
        assert (note["uncapped_qty"], note["capped_qty"], note["below_moq"]) == (500.0, 200.0, False)
        assert note["demand_in_shelf_life"] == 300.0 and note["usable_stock"] == 100.0

    def test_a_recommendation_that_already_fits_is_untouched_and_unexplained(self):
        qty, note = m.apply_cap(150.0, m.purchase_cap(30, 10.0, 100.0), moq=1)
        assert qty == 150.0 and note is None

    def test_a_cap_below_the_supplier_minimum_orders_nothing_and_says_so(self):
        qty, note = m.apply_cap(500.0, m.purchase_cap(30, 10.0, 290.0), moq=50)   # cap 10 < 50
        assert qty == 0.0 and note["below_moq"] is True and note["cap"] == 10

    def test_stock_beyond_shelf_life_demand_caps_at_zero(self):
        qty, note = m.apply_cap(500.0, m.purchase_cap(30, 10.0, 400.0), moq=1)
        assert qty == 0.0 and note["cap"] == 0

    def test_no_shelf_life_or_no_demand_figure_caps_nothing(self):
        assert m.purchase_cap(None, 10.0, 0) is None
        assert m.purchase_cap(30, None, 0) is None
        assert m.apply_cap(500.0, None, 1) == (500.0, None)

    def test_usable_stock_excludes_what_will_expire_and_includes_incoming(self):
        assert m.usable_stock(100, 20, 15) == 95.0
        assert m.usable_stock(10, 50, 0) == 0.0

    def test_assess_counts_the_lots_expiring_stock_out_of_the_usable_stock(self):
        # 100 on hand, 50 of the lot's units will expire (day 5, 10/day sells
        # 50): usable 50, cap 300 - 50 = 250.
        qty, note, expiry = m.assess(30, [_lot(100, 5)], 100.0, 10.0, 0.0, 2.0, 500.0, 1, TODAY)
        assert qty == 250.0 and note["usable_stock"] == 50.0
        assert expiry["at_risk_units"] == 50.0 and expiry["value_at_risk"] == 100.0


# ── DB: a completed forecast to read recommendations from ────────────────────

def _flat_session(tid, sku, per_day=10.0, lead_time=60, stock=100.0, shelf_life=None, **extra):
    sid = mark_completed(create_session(tid, "usr_test", f"sl-{uuid.uuid4().hex[:6]}")["id"])
    data = {"current_stock": stock, "lead_time_days": lead_time, "moq": 1.0, **extra}
    if shelf_life is not None:
        data["shelf_life_days"] = shelf_life
    inv_svc.upsert_stock(tid, sku, data)
    start = date.today()
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": per_day}
        for i in range(80)]}}})
    return sid


def _row(tid, sid, sku):
    return {i["sku"]: i for i in inv_svc.get_inventory_status(tid, sid)}[sku]


def _sku():
    return f"SL-{uuid.uuid4().hex[:6]}"


class TestRecommendationCap:
    def test_shelf_life_30_caps_a_recommendation_of_500_at_200(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku)                       # 10/day x 60 - 100 = 500
        assert _row(tid, sid, sku)["recommended_qty"] == 500.0

        inv_svc.upsert_stock(tid, sku, {"shelf_life_days": 30})
        row = _row(tid, sid, sku)
        assert row["recommended_qty"] == 200.0              # 30 x 10 - 100 usable
        why = row["calc_explanation"]["shelf_life"]
        assert (why["uncapped_qty"], why["capped_qty"], why["cap"]) == (500.0, 200.0, 200)
        assert why["shelf_life_days"] == 30 and why["usable_stock"] == 100.0
        assert row["calc_explanation"]["final_qty"] == 200.0
        assert row["shelf_life_days"] == 30
        # DB: the column holds what was typed
        stored = query_one("SELECT shelf_life_days FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                           (tid, sku))
        assert stored["shelf_life_days"] == 30

    def test_a_lot_that_will_expire_lowers_the_usable_stock_and_raises_the_cap(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)
        lots.create_lot(tid, sku, "principal", "L1", date.today() + timedelta(days=5), 100, "u1")
        row = _row(tid, sid, sku)
        # 100 units, 10/day, expires in 5 days: 50 sell, 50 are lost -> usable 50 -> cap 250
        assert row["expiry"]["at_risk_units"] == 50.0
        assert row["recommended_qty"] == 250.0
        assert row["calc_explanation"]["shelf_life"]["usable_stock"] == 50.0

    def test_a_cap_below_the_moq_recommends_nothing_and_flags_it(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, stock=290.0, lead_time=60)   # 600 - 290 = 310 wanted
        inv_svc.upsert_stock(tid, sku, {"shelf_life_days": 30, "moq": 50})
        row = _row(tid, sid, sku)                                  # cap 300 - 290 = 10 < moq 50
        assert row["recommended_qty"] == 0
        assert row["calc_explanation"]["shelf_life"]["below_moq"] is True

    def test_zero_clears_the_shelf_life(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _flat_session(tid, sku, shelf_life=30)
        inv_svc.upsert_stock(tid, sku, {"shelf_life_days": 0})
        stored = query_one("SELECT shelf_life_days FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                           (tid, sku))
        assert stored["shelf_life_days"] is None


class TestCapReadsTheSameIncomingAsThePosition:
    """The cap subtracts the incoming the inventory position counts (due within
    the protection interval, R-2 of 2026-12-13), not every open order: an
    order landing after the interval cannot protect it, so it must not shrink
    what may be bought for it either (Wave A polish)."""

    def _incoming(self, monkeypatch, sku, qty, arrives_in_days):
        arrival = (date.today() + timedelta(days=arrives_in_days)).isoformat()
        rows = [{"sku": sku, "warehouse": "principal", "qty": float(qty), "kind": "transfer",
                 "reference": "TR-TEST", "source_id": "x", "expected_arrival": arrival}]
        monkeypatch.setattr(inv_svc, "incoming_split", lambda _tid: (rows, []))

    def test_an_order_landing_after_the_interval_does_not_shrink_the_cap(
            self, test_tenant, monkeypatch):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)      # 10/day, lead 60, 100 on hand
        self._incoming(monkeypatch, sku, 150, arrives_in_days=90)
        row = _row(tid, sid, sku)
        # Not due within the 60-day interval: the position is the shelf (100),
        # uncapped 10 x 60 - 100 = 500, cap 30 x 10 - 100 = 200.
        assert row["recommended_qty"] == 200.0
        assert row["calc_explanation"]["shelf_life"]["usable_stock"] == 100.0

    def test_an_order_due_within_the_interval_still_counts(self, test_tenant, monkeypatch):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)
        self._incoming(monkeypatch, sku, 150, arrives_in_days=10)
        row = _row(tid, sid, sku)
        # Due within 60 days: position 250, uncapped 600 - 250 = 350,
        # cap 300 - 250 = 50.
        assert row["recommended_qty"] == 50.0
        assert row["calc_explanation"]["shelf_life"]["usable_stock"] == 250.0

    def test_the_per_warehouse_row_caps_the_same_way(self, test_tenant, monkeypatch):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)
        self._incoming(monkeypatch, sku, 150, arrives_in_days=90)
        row = next(i for i in inv_svc.get_inventory_status_by_warehouse(tid, sid)
                   if i["sku"] == sku)
        assert row["recommended_qty"] == 200.0


class TestNothingChangesWithoutTheData:
    """The contract: a product that does not use shelf life or lots is untouched."""

    def test_a_product_without_data_keeps_every_number_and_gains_no_key(self, test_tenant):
        tid = test_tenant["id"]
        plain, other = _sku(), _sku()
        sid = _flat_session(tid, plain)
        before = _row(tid, sid, plain)
        assert before["recommended_qty"] == 500.0           # hand figure: 10 x 60 - 100
        assert "shelf_life_days" not in before and "expiry" not in before
        assert "shelf_life" not in before["calc_explanation"]

        # Another product gets a shelf life and a lot: this one must not move.
        inv_svc.upsert_stock(tid, other, {"current_stock": 40, "shelf_life_days": 7})
        lots.create_lot(tid, other, "principal", "X", date.today() + timedelta(days=3), 40, "u1")
        after = _row(tid, sid, plain)
        assert after == before

    def test_a_shelf_life_that_does_not_bind_changes_nothing(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku)
        base = _row(tid, sid, sku)
        inv_svc.upsert_stock(tid, sku, {"shelf_life_days": 365})   # 3650 - 100 >> 500
        row = _row(tid, sid, sku)
        assert row["recommended_qty"] == base["recommended_qty"] == 500.0
        assert "shelf_life" not in row["calc_explanation"]
        for key in ("signal", "coverage_days", "reorder_point", "daily_demand", "lead_time_days"):
            assert row[key] == base[key], key

    def test_empty_tables_give_an_empty_risk_list(self, client, auth_headers, test_tenant):
        r = client.get("/api/v1/inventory/expiry-risk", headers=auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["items"] == [] and data["summary"]["lot_count"] == 0 and data["tracked_skus"] == 0


# ── DB: the lot endpoints ────────────────────────────────────────────────────

class TestLotEndpoints:
    def test_viewer_cannot_record_a_lot_and_nothing_is_written(self, client, viewer_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        r = client.post("/api/v1/inventory/lots", headers=viewer_headers,
                        json={"sku": sku, "expiry_date": "2027-01-31", "quantity": 5})
        assert r.status_code == 403
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s", (tid,)) == []

    def test_analyst_records_lists_changes_and_removes_a_lot(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        r = client.post("/api/v1/inventory/lots", headers=analyst_headers,
                        json={"sku": sku, "lot_code": "A-1", "expiry_date": "2027-01-31", "quantity": 5})
        assert r.status_code == 201, r.text
        lot_id = r.json()["data"]["id"]
        row = query_one("SELECT * FROM inventory_lots WHERE id = %s", (lot_id,))
        assert (row["tenant_id"], row["sku"], row["lot_code"], float(row["quantity"])) == (tid, sku, "A-1", 5.0)
        assert row["expiry_date"] == date(2027, 1, 31) and row["source"] == "manual"

        listed = client.get(f"/api/v1/inventory/lots?sku={sku}", headers=analyst_headers).json()["data"]
        assert [l["id"] for l in listed] == [lot_id]

        r = client.patch(f"/api/v1/inventory/lots/{lot_id}", headers=analyst_headers,
                         json={"quantity": 8, "expiry_date": "2027-02-15"})
        assert r.status_code == 200, r.text
        row = query_one("SELECT quantity, expiry_date, lot_code FROM inventory_lots WHERE id = %s", (lot_id,))
        assert (float(row["quantity"]), row["expiry_date"], row["lot_code"]) == (8.0, date(2027, 2, 15), "A-1")

        r = client.delete(f"/api/v1/inventory/lots/{lot_id}", headers=analyst_headers)
        assert r.status_code == 204
        assert query_one("SELECT 1 FROM inventory_lots WHERE id = %s", (lot_id,)) is None

    def test_a_lot_for_an_unknown_product_or_with_a_bad_date_is_refused(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        r = client.post("/api/v1/inventory/lots", headers=analyst_headers,
                        json={"sku": "NOPE-" + sku, "expiry_date": "2027-01-31", "quantity": 5})
        assert r.status_code == 404
        r = client.post("/api/v1/inventory/lots", headers=analyst_headers,
                        json={"sku": sku, "expiry_date": "next tuesday", "quantity": 5})
        assert r.status_code == 422 and r.json()["error_code"] == "lot_expiry_invalid"
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s", (tid,)) == []

    def test_another_tenant_cannot_see_change_or_delete_the_lot(self, client, analyst_headers, test_tenant,
                                                              make_tenant_user_headers):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        lot = lots.create_lot(tid, sku, "principal", "A", date.today() + timedelta(days=9), 5, "u1")
        other = make_tenant_user_headers(role="admin")
        assert client.get("/api/v1/inventory/lots", headers=other).json()["data"] == []
        assert client.patch(f"/api/v1/inventory/lots/{lot['id']}", headers=other, json={"quantity": 1}).status_code == 404
        assert client.delete(f"/api/v1/inventory/lots/{lot['id']}", headers=other).status_code == 404
        assert float(query_one("SELECT quantity FROM inventory_lots WHERE id = %s", (lot["id"],))["quantity"]) == 5.0

    def test_bulk_is_all_or_nothing(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        good = {"sku": sku, "lot_code": "G", "expiry_date": "2027-03-01", "quantity": 2}
        bad = {"sku": sku, "lot_code": "B", "expiry_date": "not-a-date", "quantity": 2}
        r = client.post("/api/v1/inventory/lots/bulk", headers=analyst_headers, json={"rows": [good, bad]})
        assert r.status_code == 422 and r.json()["error_params"]["row"] == 2
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s", (tid,)) == []
        r = client.post("/api/v1/inventory/lots/bulk", headers=analyst_headers, json={"rows": [good]})
        assert r.status_code == 201 and r.json()["data"]["created"] == 1
        assert query_one("SELECT source FROM inventory_lots WHERE tenant_id = %s", (tid,))["source"] == "import"


class TestExpiryRiskList:
    def test_known_answer_through_the_endpoint(self, client, auth_headers, test_tenant):
        # 50 units, 3/day, expires in 10 days -> 20 at risk; at 4.00 each -> 80.00.
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, per_day=3.0, lead_time=5, stock=50.0, unit_cost=4.0)
        lots.create_lot(tid, sku, "principal", "K1", date.today() + timedelta(days=10), 50, "u1")
        from backend.sessions import planning_service
        assert planning_service.resolve_active_session(tid) == sid
        data = client.get("/api/v1/inventory/expiry-risk", headers=auth_headers).json()["data"]
        assert data["summary"]["units_at_risk"] == 20.0 and data["summary"]["value_at_risk"] == 80.0
        assert data["summary"]["lot_count"] == 1 and data["summary"]["sku_count"] == 1
        item = data["items"][0]
        assert (item["sku"], item["lot_code"], item["at_risk"], item["quantity_left"]) == (sku, "K1", 20.0, 50.0)
        assert item["days_left"] == 10 and item["value_at_risk"] == 80.0 and item["demand_known"] is True

    def test_a_lot_without_unit_cost_is_listed_unpriced_not_free(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        _flat_session(tid, sku, per_day=3.0, lead_time=5, stock=50.0)
        lots.create_lot(tid, sku, "principal", "K2", date.today() + timedelta(days=10), 50, "u1")
        data = client.get("/api/v1/inventory/expiry-risk", headers=auth_headers).json()["data"]
        assert data["items"][0]["value_at_risk"] is None
        assert data["summary"]["unpriced_lot_count"] == 1 and data["summary"]["value_at_risk"] == 0

    def test_without_a_forecast_only_expired_lots_count(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 30, "unit_cost": 2.0})
        lots.create_lot(tid, sku, "principal", "OLD", date.today() - timedelta(days=2), 10, "u1")
        lots.create_lot(tid, sku, "principal", "NEW", date.today() + timedelta(days=20), 20, "u1")
        data = client.get("/api/v1/inventory/expiry-risk", headers=auth_headers).json()["data"]
        assert [(i["lot_code"], i["at_risk"], i["expired"], i["demand_known"]) for i in data["items"]] == \
            [("OLD", 10.0, True, False)]


# ── DB: reception records lots, undoing it removes them ──────────────────────

def _po(client, headers, sku, qty):
    from tests.fixtures.planning_sessions import completed_session
    r = client.post(
        "/api/v1/inventory/log-po", params={"session_id": completed_session(tenant_of(headers))},
        json={"items": [{"sku": sku, "display_name": sku, "supplier": "Prov", "signal": "PEDIR_YA",
                         "recommended_qty": qty, "final_qty": qty, "unit_cost": 2.5, "status": "approved"}]},
        headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["data"]["id"]


class TestReceptionLots:
    def test_reception_with_lot_and_expiry_records_the_lot_and_undo_removes_it(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        client.put(f"/api/v1/inventory/stock/{sku}", json={"current_stock": 5}, headers=auth_headers)
        po = _po(client, auth_headers, sku, 40)
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=auth_headers, json={
            "lines": [{"sku": sku, "received_qty": 40, "lot_code": "R-9", "expiry_date": "2027-06-30"}]})
        assert r.status_code == 200, r.text
        row = query_one("SELECT * FROM inventory_lots WHERE tenant_id = %s AND sku = %s", (tid, sku))
        assert (row["lot_code"], float(row["quantity"]), row["expiry_date"], row["po_log_id"], row["source"]) == \
            ("R-9", 40.0, date(2027, 6, 30), po, "reception")

        r = client.post(f"/api/v1/inventory/po/{po}/unreceive", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s AND sku = %s", (tid, sku)) == []

    def test_reception_without_lot_fields_records_no_lot(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        po = _po(client, auth_headers, sku, 10)
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=auth_headers,
                        json={"lines": [{"sku": sku, "received_qty": 10}]})
        assert r.status_code == 200, r.text
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s", (tid,)) == []

    def test_a_lot_code_without_a_date_is_refused_and_nothing_is_received(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        po = _po(client, auth_headers, sku, 10)
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=auth_headers,
                        json={"lines": [{"sku": sku, "received_qty": 10, "lot_code": "X"}]})
        assert r.status_code == 422 and r.json()["error_code"] == "lot_expiry_required"
        assert query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s", (po,))["reception_status"] == "pending"
        assert query("SELECT 1 FROM inventory_lots WHERE tenant_id = %s", (tid,)) == []


# ── Daily bell alerts ────────────────────────────────────────────────────────

def _alerts(tid, lot_id=None):
    sql = "SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'inventory.lot_expiring'"
    params = [tid]
    if lot_id:
        sql += " AND resource = %s"
        params.append(lot_id)
    return query(sql, tuple(params))


class TestExpiryAlerts:
    def test_thresholds_are_raised_once_each_and_only_with_stock_left(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 40})
        lot = lots.create_lot(tid, sku, "principal", "AL", date.today() + timedelta(days=25), 40, "u1")
        far = lots.create_lot(tid, sku, "principal", "FAR", date.today() + timedelta(days=200), 5, "u1")

        lots.alert_expiring_lots(tid, today=date.today())
        rows = _alerts(tid, lot["id"])
        assert len(rows) == 1 and rows[0]["context"]["lead_days"] == 30 and rows[0]["context"]["days_left"] == 25
        assert rows[0]["context"]["severity"] == "warning" and rows[0]["context"]["reason"] == "lot_expiring"
        assert _alerts(tid, far["id"]) == []                      # 200 days away: silent

        lots.alert_expiring_lots(tid, today=date.today())          # the same day again: no duplicate
        assert len(_alerts(tid, lot["id"])) == 1

        lots.alert_expiring_lots(tid, today=date.today() + timedelta(days=20))   # 5 days left
        assert sorted(r["context"]["lead_days"] for r in _alerts(tid, lot["id"])) == [7, 30]

        lots.alert_expiring_lots(tid, today=date.today() + timedelta(days=27))   # 2 days past
        got = _alerts(tid, lot["id"])
        assert sorted(r["context"]["lead_days"] for r in got) == [0, 7, 30]
        assert any(r["context"]["reason"] == "lot_expired" for r in got)

    def test_a_lot_with_no_stock_left_does_not_alert(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 0})       # sold out: the lot is gone
        lot = lots.create_lot(tid, sku, "principal", "GONE", date.today() + timedelta(days=3), 40, "u1")
        lots.alert_expiring_lots(tid, today=date.today())
        assert _alerts(tid, lot["id"]) == []

    def test_the_alert_reaches_the_bell(self, client, auth_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        inv_svc.upsert_stock(tid, sku, {"current_stock": 10})
        lots.create_lot(tid, sku, "principal", "BELL", date.today() + timedelta(days=4), 10, "u1")
        lots.alert_expiring_lots(tid, today=date.today())
        from backend.activity import events
        from backend.notifications import alert_history
        assert events.EVENTS["inventory.lot_expiring"].severity == "warning"
        assert "inventory.lot_expiring" in alert_history._bell_event_actions()
        r = client.get("/api/v1/alerts", headers=auth_headers)
        assert r.status_code == 200, r.text
        entries = [e for e in r.json()["data"]["items"] if e.get("action") == "inventory.lot_expiring"]
        assert len(entries) == 1 and entries[0]["details"]["sku"] == sku
        assert entries[0]["reason"] == "lot_expiring" and entries[0]["details"]["days_left"] == 4

    def test_due_lead_picks_the_tightest_unraised_threshold(self):
        assert lots.due_lead(40, set()) is None
        assert lots.due_lead(30, set()) == 30
        assert lots.due_lead(5, set()) == 7                 # not 30 as well
        assert lots.due_lead(5, {30}) == 7
        assert lots.due_lead(5, {7}) is None
        assert lots.due_lead(-1, {30, 7}) == 0


# ── Import / sync can carry a shelf life ─────────────────────────────────────

class TestShelfLifeIsMappable:
    def test_the_stock_file_detects_a_shelf_life_column(self):
        from backend.utils import stock_import
        mapping = stock_import.detect_mapping(["Codigo", "Existencia", "Vida util dias"])
        assert mapping["shelf_life_days"] == "Vida util dias"
        assert "shelf_life_days" in stock_import.INT_FIELDS

    def test_a_sync_mapping_accepts_and_bounds_it(self):
        from backend.inventory_sync import fields as F
        mapping = F.normalize_mapping({"sku": "S", "current_stock": "Q", "shelf_life_days": "SL"})
        assert mapping["shelf_life_days"]["column"] == "SL"
        assert F.BOUNDS["shelf_life_days"] == (1, 3650)
        with pytest.raises(AppError):
            F.normalize_mapping({"sku": "S", "current_stock": "Q", "nope": "X"})

    def test_the_bulk_import_writes_it(self, client, analyst_headers, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        csv = f"sku,current_stock,shelf_life_days\n{sku},20,45\n".encode()
        r = client.post("/api/v1/inventory/bulk", headers=analyst_headers,
                        files={"file": ("stock.csv", csv, "text/csv")})
        assert r.status_code in (200, 201), r.text
        assert query_one("SELECT shelf_life_days FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                         (tid, sku))["shelf_life_days"] == 45


# ── The constrained purchase plan respects the same cap ──────────────────────

class TestConstrainedPlanRespectsTheCap:
    @staticmethod
    def _row(shelf=None, antes=500.0):
        calc = {"daily_demand": 10.0, "antes_moq": antes}
        if shelf is not None:
            calc["shelf_life"] = shelf
        return {"sku": "P", "signal": "PEDIR_YA", "recommended_qty": antes, "calc_explanation": calc,
                "lead_time_days": 60, "current_stock": 100, "incoming_qty": 0, "unit_cost": 2.0, "moq": 1}

    def test_without_a_shelf_life_the_need_is_the_panels_number(self):
        from backend.inventory.purchase_plan_service import build_lines
        lines, _ = build_lines([self._row()], {}, {}, {}, 0.2, None)
        assert [ln.need_qty for ln in lines] == [500.0]

    def test_with_a_cap_the_need_is_cut_to_it(self):
        from backend.inventory.purchase_plan_service import build_lines
        shelf = {"cap": 200, "capped_qty": 200.0, "uncapped_qty": 500.0}
        lines, _ = build_lines([self._row(shelf)], {}, {}, {}, 0.2, None)
        assert [ln.need_qty for ln in lines] == [200.0]

    def test_a_cap_of_zero_leaves_the_product_out_of_the_plan(self):
        from backend.inventory.purchase_plan_service import build_lines
        shelf = {"cap": 0, "capped_qty": 0.0, "uncapped_qty": 500.0}
        lines, shown = build_lines([self._row(shelf)], {}, {}, {}, 0.2, None)
        assert lines == [] and shown == {}


class TestPerWarehouseCap:
    """Business audit 2026-12-07: the per-warehouse view must cap the order at
    what sells before it expires, exactly like the company-wide row."""

    def _wh_row(self, tid, sid, sku):
        rows = [r for r in inv_svc.get_inventory_status_by_warehouse(tid, sid) if r["sku"] == sku]
        assert len(rows) == 1
        return rows[0]

    def test_the_warehouse_row_is_capped_like_the_aggregate(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)          # wants 500, cap 30 x 10 - 100
        stored = query_one("SELECT shelf_life_days FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
                           (tid, sku))
        assert stored["shelf_life_days"] == 30
        row = self._wh_row(tid, sid, sku)
        assert row["recommended_qty"] == 200.0
        assert row["recommended_qty"] == _row(tid, sid, sku)["recommended_qty"]
        assert (row["shelf_life"]["uncapped_qty"], row["shelf_life"]["capped_qty"]) == (500.0, 200.0)
        assert row["shelf_life_days"] == 30

    def test_the_warehouse_reads_its_own_lots(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku, shelf_life=30)
        wh = self._wh_row(tid, sid, sku)["warehouse"]
        lots.create_lot(tid, sku, wh, "L1", date.today() + timedelta(days=5), 100, "u1")
        row = self._wh_row(tid, sid, sku)
        # 100 units, 10/day, 5 days left: 50 sell, 50 lost -> usable 50 -> cap 250
        assert row["expiry"]["at_risk_units"] == 50.0
        assert row["recommended_qty"] == 250.0

    def test_a_product_without_shelf_life_gains_no_key(self, test_tenant):
        tid, sku = test_tenant["id"], _sku()
        sid = _flat_session(tid, sku)
        row = self._wh_row(tid, sid, sku)
        assert row["recommended_qty"] == 500.0
        assert "shelf_life" not in row and "expiry" not in row and "shelf_life_days" not in row
