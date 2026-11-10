"""
Decision quality (stability.md §17(b)): every purchase decision scored against
what happened. Hand-computed outcomes on a tiny scenario, the reception hook
that records the stock each order landed on, and the read endpoint.

The scenario (all orders placed 2026-03-02 00:00 UTC unless said otherwise;
the plan of the day recorded 2026-03-01; overstock_factor at its default 3):

  SKU   demand/day  lead  reorder pt  promise  ABC   supplier
  DQ-A      10       10      130        0.95    A     Acme
  DQ-B       5       10       60        0.90    B     Acme
  DQ-C       2       10       24        0.95    A     Beta

  PO1 (Acme): DQ-A x100, DQ-B x200, completed 2026-03-14 (12 days).
  PO2 (Beta): DQ-C x50, completed 2026-03-20 (18 days).
  PO3 (Acme): DQ-A x50 on 2026-03-06, never received.

  DQ-A stock: 20 at order, counted 15 on 03-05 and 0 on 03-09, 0 when the
        truck came -> STOCKOUT. Lands on 0+100 = 100 -> 10 days = 1.43 weeks.
        SOBRESTOCK at max(3x10, 2x130/10) = 30 days -> not over-bought.
        12 days <= 10 + 2 grace -> on time, 2.0 days past the plan.
  DQ-B stock: 40 at order, counted 25 on 03-08, 10 when the truck came ->
        measured, no stockout. Lands on 210 -> 42 days = 6.0 weeks >= 30
        -> over-bought. On time.
  DQ-C stock: 30 at order, never counted during the wait, 12 when the truck
        came (a positive reading carried from before: not evidence) ->
        UNMEASURED. Lands on 62 -> 31 days = 4.43 weeks >= max(30, 24) ->
        over-bought. 18 days > 12 -> late by 8.0.
  PO3 / DQ-A: open; due 03-06 + 10 + 2 = 03-18, long past -> overdue.

  Service: measured 2, stockouts 1 -> achieved 0.5 against a promised
  mean(0.95, 0.90) = 0.925. On time 2 of 3, mean lateness 8.0. Cover median
  4.43 weeks, over-bought 2 of 3.
"""
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query, query_one
from backend.inventory import decision_outcomes as dq
from backend.inventory import reception_service as rec_svc
from backend.inventory import recommendation_log

UTC = timezone.utc


def _at(y, m, d):
    return datetime(y, m, d, tzinfo=UTC)


def _plan(sku, demand, lead, rop, promise, abc):
    return {
        "sku": sku, "signal": "PEDIR_YA", "recommended_qty": 0.0,
        "current_stock": 0.0, "reorder_point": rop, "daily_demand": demand,
        "lead_time_days": lead, "calc_explanation": {"safety_stock": rop - demand * lead},
        "service_level": promise, "abc": abc,
    }


def _set_stock(tenant_id, sku, level):
    execute(
        """INSERT INTO inventory_stock (tenant_id, sku, current_stock, warehouse)
           VALUES (%s, %s, %s, 'principal')
           ON CONFLICT (tenant_id, sku, warehouse) DO UPDATE
           SET current_stock = EXCLUDED.current_stock""",
        (tenant_id, sku, level),
    )


def _count(tenant_id, sku, level, when):
    """A stock reading, as an upload or a sync writes it."""
    execute(
        "INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, warehouse, recorded_at) "
        "VALUES (%s, %s, %s, 'principal', %s)",
        (tenant_id, sku, level, when),
    )


def _po(tenant_id, ordered_at, lines):
    po = query_one(
        "INSERT INTO inventory_po_log (tenant_id, session_id, sku_count, total_units) "
        "VALUES (%s, 'sess-dq', %s, %s) RETURNING id",
        (tenant_id, len(lines), sum(q for _, q, _ in lines)),
    )
    for sku, qty, supplier in lines:
        execute(
            "INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, supplier, "
            "recommended_qty, final_qty, status) VALUES (%s, %s, %s, %s, %s, %s, 'approved')",
            (po["id"], tenant_id, sku, supplier, qty, qty),
        )
    execute("UPDATE inventory_po_log SET generated_at = %s WHERE id = %s", (ordered_at, po["id"]))
    return po["id"]


def _seed_scenario(tid):
    recommendation_log.record_recommendations(tid, "sess-dq", [
        _plan("DQ-A", 10.0, 10, 130.0, 0.95, "A"),
        _plan("DQ-B", 5.0, 10, 60.0, 0.90, "B"),
        _plan("DQ-C", 2.0, 10, 24.0, 0.95, "A"),
    ], as_of=date(2026, 3, 1))

    for sku, level in (("DQ-A", 20), ("DQ-B", 40), ("DQ-C", 30)):
        _set_stock(tid, sku, level)
        _count(tid, sku, level, _at(2026, 3, 1))
    _count(tid, "DQ-A", 15, _at(2026, 3, 5))
    _count(tid, "DQ-A", 0, _at(2026, 3, 9))
    _count(tid, "DQ-B", 25, _at(2026, 3, 8))

    po1 = _po(tid, _at(2026, 3, 2), [("DQ-A", 100, "Acme"), ("DQ-B", 200, "Acme")])
    po2 = _po(tid, _at(2026, 3, 2), [("DQ-C", 50, "Beta")])
    po3 = _po(tid, _at(2026, 3, 6), [("DQ-A", 50, "Acme")])

    # The stock the system holds when each truck comes.
    _set_stock(tid, "DQ-A", 0)
    _set_stock(tid, "DQ-B", 10)
    rec_svc.receive_po(tid, po1, "user-dq", received_at=_at(2026, 3, 14))
    _set_stock(tid, "DQ-C", 12)
    rec_svc.receive_po(tid, po2, "user-dq", received_at=_at(2026, 3, 20))
    return po1, po2, po3


# ── The scenario, end to end ─────────────────────────────────────────────────

class TestScenario:
    def test_summary_matches_the_hand_computation(self, test_tenant):
        tid = test_tenant["id"]
        _seed_scenario(tid)
        r = dq.get_decision_quality(tid, date(2026, 3, 1), date(2026, 3, 31))
        s = r["summary"]
        assert (s["decisions"], s["open"], s["overdue"], s["complete"], s["without_context"]) == (4, 1, 1, 3, 0)
        assert s["service"] == {
            "measured": 2, "unmeasured": 1, "stockouts": 1, "achieved_rate": 0.5,
            "promised_rate": 0.925, "promised_measured": 2,
            "achieved_rate_where_promised": 0.5,
        }
        assert s["on_time"] == {"measured": 3, "on_time": 2, "rate": 0.6667, "mean_days_late": 8.0}
        assert s["cover"] == {"measured": 3, "median_weeks": 4.43, "overstocked": 2,
                              "overstocked_rate": 0.6667}

    def test_breakdowns_by_abc_supplier_sku_and_month(self, test_tenant):
        tid = test_tenant["id"]
        _seed_scenario(tid)
        r = dq.get_decision_quality(tid, date(2026, 3, 1), date(2026, 3, 31))

        abc = {row["abc_class"]: row for row in r["by_abc"]}
        assert set(abc) == {"A", "B"}
        assert abc["A"]["decisions"] == 3
        assert abc["A"]["service"]["measured"] == 1
        assert abc["A"]["service"]["achieved_rate"] == 0.0
        assert abc["A"]["service"]["promised_rate"] == 0.95
        assert abc["B"]["service"]["achieved_rate"] == 1.0
        assert abc["B"]["service"]["promised_rate"] == 0.9

        sup = {row["supplier"]: row for row in r["by_supplier"]}
        assert sup["Acme"]["on_time"]["rate"] == 1.0
        assert sup["Acme"]["service"]["stockouts"] == 1
        assert sup["Beta"]["on_time"] == {"measured": 1, "on_time": 0, "rate": 0.0, "mean_days_late": 8.0}
        assert sup["Beta"]["service"]["unmeasured"] == 1

        skus = {row["sku"]: row for row in r["by_sku"]}
        assert skus["DQ-A"]["decisions"] == 2 and skus["DQ-A"]["open"] == 1
        assert skus["DQ-B"]["cover"]["median_weeks"] == 6.0
        assert skus["DQ-C"]["cover"]["median_weeks"] == 4.43
        # Worst first: the SKU with a stockout leads the table.
        assert r["by_sku"][0]["sku"] == "DQ-A"

        assert [m["month"] for m in r["trend"]] == ["2026-03"]
        assert r["trend"][0]["service"]["achieved_rate"] == 0.5

    def test_measuring_since_names_where_each_record_starts(self, test_tenant):
        tid = test_tenant["id"]
        _seed_scenario(tid)
        since = dq.measuring_since(tid)
        assert since["plan_of_the_day"] == "2026-03-01"
        assert since["promised_service_level"] == "2026-03-01"
        # The arrival record starts when it was WRITTEN, not at the back-dated
        # reception it describes.
        assert since["stock_on_arrival"] == datetime.now(UTC).date().isoformat()

    def test_a_cancelled_order_is_not_a_decision(self, test_tenant):
        tid = test_tenant["id"]
        _, po2, _ = _seed_scenario(tid)
        execute("UPDATE inventory_po_log SET cancelled_at = NOW() WHERE id = %s", (po2,))
        r = dq.get_decision_quality(tid, date(2026, 3, 1), date(2026, 3, 31))
        assert r["summary"]["decisions"] == 3
        assert "Beta" not in {row["supplier"] for row in r["by_supplier"]}


class TestEndpoint:
    def test_viewer_reads_the_scorecard(self, client, viewer_headers, test_tenant):
        _seed_scenario(test_tenant["id"])
        r = client.get("/api/v1/inventory/decision-quality", headers=viewer_headers,
                       params={"from_date": "2026-03-01", "to_date": "2026-03-31"})
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["window"] == {"from": "2026-03-01", "to": "2026-03-31"}
        assert data["summary"]["service"]["achieved_rate"] == 0.5
        assert data["grace_days"] == rec_svc.FILL_RATE_GRACE_DAYS

    def test_another_tenant_sees_none_of_it(self, client, analyst_headers, test_tenant):
        from backend.tenants.service import create_tenant
        other = create_tenant(f"pytest-dq-{uuid4().hex[:10]}")
        try:
            _seed_scenario(other["id"])
            r = client.get("/api/v1/inventory/decision-quality", headers=analyst_headers,
                           params={"from_date": "2026-03-01", "to_date": "2026-03-31"})
            assert r.status_code == 200
            assert r.json()["data"]["summary"]["decisions"] == 0
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


# ── One decision, rule by rule ───────────────────────────────────────────────

_CTX = {"lead_time_days": 10.0, "avg_daily_demand": 2.0, "reorder_point": 24.0,
        "service_level": 0.95, "abc_class": "A"}


def _cycle(received=None, status="received"):
    return {"ordered_at": _at(2026, 5, 1), "received_at": received,
            "reception_status": status if received else "pending"}


class TestEvaluateDecision:
    def test_a_reception_that_found_zero_is_a_stockout_without_any_count(self):
        out = dq.evaluate_decision(
            _cycle(_at(2026, 5, 11)), _CTX, [],
            [{"stock_before": 0.0, "stock_after": 20.0, "received_at": _at(2026, 5, 11),
              "completes_order": True}])
        assert out["stock_measured"] is True and out["stockout"] is True
        assert out["min_stock_observed"] == 0.0

    def test_a_positive_stale_reading_at_reception_is_not_evidence(self):
        out = dq.evaluate_decision(
            _cycle(_at(2026, 5, 11)), _CTX, [(_at(2026, 4, 28), 50.0)],
            [{"stock_before": 8.0, "stock_after": 28.0, "received_at": _at(2026, 5, 11),
              "completes_order": True}])
        assert out["stock_measured"] is False and out["stockout"] is None

    def test_readings_count_only_strictly_inside_the_lead_time(self):
        history = [(_at(2026, 5, 1), 0.0), (_at(2026, 5, 6), 4.0), (_at(2026, 5, 11), 0.0)]
        out = dq.evaluate_decision(_cycle(_at(2026, 5, 11)), _CTX, history, [])
        assert out["stock_measured"] is True
        assert out["stockout"] is False and out["min_stock_observed"] == 4.0

    def test_on_time_boundary_is_lead_time_plus_grace(self):
        grace = rec_svc.FILL_RATE_GRACE_DAYS
        exactly = _at(2026, 5, 1) + timedelta(days=10 + grace)
        out = dq.evaluate_decision(_cycle(exactly), _CTX, [], [])
        assert out["on_time"] is True and out["days_late"] == float(grace)
        later = exactly + timedelta(hours=12)
        out = dq.evaluate_decision(_cycle(later), _CTX, [], [])
        assert out["on_time"] is False and out["days_late"] == grace + 0.5

    def test_cover_reads_the_last_delivery_not_an_earlier_partial(self):
        events = [
            {"stock_before": 3.0, "stock_after": 13.0, "received_at": _at(2026, 5, 8), "completes_order": False},
            {"stock_before": 9.0, "stock_after": 49.0, "received_at": _at(2026, 5, 11), "completes_order": True},
        ]
        out = dq.evaluate_decision(_cycle(_at(2026, 5, 11)), _CTX, [], events)
        assert out["cover_days_on_arrival"] == 24.5          # 49 / 2
        assert out["cover_weeks_on_arrival"] == 3.5
        assert out["overstock_boundary_days"] == 30.0         # max(3 x 10, 2 x 24/2)
        assert out["overstocked_on_arrival"] is False

    def test_a_sku_finished_by_an_earlier_partial_still_has_its_cover(self):
        # The SKU's units all came on 05-08; the 05-11 event that completed the
        # order brought other SKUs only, so it wrote no row for this one.
        events = [{"stock_before": 3.0, "stock_after": 13.0, "received_at": _at(2026, 5, 8),
                   "completes_order": False}]
        out = dq.evaluate_decision(_cycle(_at(2026, 5, 11)), _CTX, [], events)
        assert out["cover_days_on_arrival"] == 6.5           # 13 / 2

    def test_overstock_boundary_takes_the_reorder_point_multiple_when_larger(self):
        ctx = {**_CTX, "reorder_point": 40.0}                 # 20 days of cover
        assert dq.overstock_boundary_days(ctx, None) == 40.0  # 2 x 20 > 3 x 10
        assert dq.overstock_boundary_days(ctx, {"overstock_factor": 5.0}) == 50.0

    def test_an_open_order_is_never_scored(self):
        out = dq.evaluate_decision(_cycle(None), _CTX, [(_at(2026, 5, 3), 0.0)], [],
                                   now=_at(2026, 5, 12))
        assert out["state"] == "open"
        assert out["stockout"] is None and out["on_time"] is None
        assert out["overdue"] is False                         # due 05-13
        out = dq.evaluate_decision(_cycle(None), _CTX, [], [], now=_at(2026, 5, 14))
        assert out["overdue"] is True

    def test_no_plan_means_no_on_time_or_cover_verdict(self):
        out = dq.evaluate_decision(
            _cycle(_at(2026, 5, 20)), None, [(_at(2026, 5, 4), 0.0)],
            [{"stock_before": 1.0, "stock_after": 60.0, "received_at": _at(2026, 5, 20),
              "completes_order": True}])
        assert out["has_context"] is False
        assert out["stockout"] is True                         # stock facts need no plan
        assert out["on_time"] is None and out["cover_weeks_on_arrival"] is None


class TestContextLookup:
    def test_latest_day_at_or_before_the_order_within_the_lookback(self):
        rows = [{"recorded_on": date(2026, 5, 1), "x": 1},
                {"recorded_on": date(2026, 5, 4), "x": 2},
                {"recorded_on": date(2026, 5, 9), "x": 3}]
        assert dq.context_for(rows, date(2026, 5, 8))["x"] == 2
        lookback = dq.CONTEXT_LOOKBACK_DAYS
        assert dq.context_for(rows[:1], date(2026, 5, 1) + timedelta(days=lookback))["x"] == 1
        assert dq.context_for(rows[:1], date(2026, 5, 1) + timedelta(days=lookback + 1)) is None


# ── What is recorded from now on ─────────────────────────────────────────────

def _events(tid, po_id):
    return query(
        """SELECT sku, received_qty, stock_before, stock_after, completes_order, received_at
           FROM po_reception_stock_events WHERE tenant_id = %s AND po_log_id = %s
           ORDER BY received_at""",
        (tid, po_id),
    )


class TestReceptionHook:
    def test_partial_then_complete_records_each_event(self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        _set_stock(tid, "DQ-H", 5)
        po = _po(tid, _at(2026, 4, 1), [("DQ-H", 10, "Acme")])
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=analyst_headers,
                        json={"received_at": "2026-04-10", "lines": [{"sku": "DQ-H", "received_qty": 4}]})
        assert r.status_code == 200, r.text
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=analyst_headers,
                        json={"received_at": "2026-04-12"})
        assert r.status_code == 200, r.text
        rows = _events(tid, po)
        assert [(e["received_qty"], e["stock_before"], e["stock_after"], e["completes_order"])
                for e in rows] == [(4.0, 5.0, 9.0, False), (6.0, 9.0, 15.0, True)]
        assert rows[1]["received_at"] == _at(2026, 4, 12)

    def test_viewer_cannot_receive_and_nothing_is_recorded(self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        _set_stock(tid, "DQ-V", 5)
        po = _po(tid, _at(2026, 4, 1), [("DQ-V", 10, "Acme")])
        r = client.post(f"/api/v1/inventory/po/{po}/receive", headers=viewer_headers, json={})
        assert r.status_code == 403
        assert _events(tid, po) == []
        assert query_one("SELECT reception_status FROM inventory_po_log WHERE id = %s",
                         (po,))["reception_status"] == "pending"

    def test_stock_sums_every_warehouse(self, test_tenant):
        tid = test_tenant["id"]
        _set_stock(tid, "DQ-W", 7)
        execute("INSERT INTO inventory_stock (tenant_id, sku, current_stock, warehouse) "
                "VALUES (%s, 'DQ-W', 3, 'norte')", (tid,))
        po = _po(tid, _at(2026, 4, 1), [("DQ-W", 10, "Acme")])
        rec_svc.receive_po(tid, po, "user-dq", received_at=_at(2026, 4, 9))
        (e,) = _events(tid, po)
        assert (e["stock_before"], e["stock_after"]) == (10.0, 20.0)

    def test_a_never_stocked_sku_has_no_before(self, test_tenant):
        tid = test_tenant["id"]
        po = _po(tid, _at(2026, 4, 1), [("DQ-NEW", 10, "Acme")])
        rec_svc.receive_po(tid, po, "user-dq", received_at=_at(2026, 4, 9))
        (e,) = _events(tid, po)
        assert e["stock_before"] is None and e["stock_after"] == 10.0

    def test_undoing_a_reception_removes_its_outcome(self, test_tenant):
        tid = test_tenant["id"]
        _set_stock(tid, "DQ-U", 5)
        po = _po(tid, _at(2026, 4, 1), [("DQ-U", 10, "Acme")])
        rec_svc.receive_po(tid, po, "user-dq", received_at=_at(2026, 4, 9))
        assert len(_events(tid, po)) == 1
        rec_svc.unreceive_po(tid, po, "user-dq")
        assert _events(tid, po) == []


class TestRecommendationLogPromise:
    def test_the_promise_and_class_of_the_day_are_stored(self, test_tenant):
        tid = test_tenant["id"]
        recommendation_log.record_recommendations(tid, "sess-dq", [
            _plan("DQ-P1", 3.0, 7, 30.0, 0.97, "B"),
            _plan("DQ-P2", 3.0, 7, 30.0, None, "?"),
        ], as_of=date(2026, 6, 1))
        rows = {r["sku"]: r for r in query(
            "SELECT sku, service_level, abc_class FROM inventory_recommendation_log "
            "WHERE tenant_id = %s", (tid,))}
        assert (rows["DQ-P1"]["service_level"], rows["DQ-P1"]["abc_class"]) == (0.97, "B")
        assert (rows["DQ-P2"]["service_level"], rows["DQ-P2"]["abc_class"]) == (None, None)
