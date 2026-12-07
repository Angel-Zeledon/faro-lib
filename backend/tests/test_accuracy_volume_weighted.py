"""Every catalogue-wide accuracy figure is volume-weighted.

A distributor's catalogue is mostly long tail. The history screen, the
"all products" comparison and the forecast-vs-actual reading used to take the
plain mean of per-SKU (or per-day) WAPEs, so one SKU that sells next to nothing
decided the number: a real 2,006-SKU run read "0 %" (its plain mean was
-94,557,451%) while total miss over total units gave 24.7%; another read 95.9%
because 1,325 never-selling SKUs each scored a perfect 0 (83.7% weighted).
"""

import uuid

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one


def _row(sku, wape, mae, model="xgboost", steps=7, folds=2):
    return {"sku": sku, "model": model, "wape": wape, "mae": mae,
            "horizon_steps": steps, "n_folds": folds, "type": "model"}


# A seller of 100 units/point forecast within 10%, and a tail SKU that sold
# 0.0001 units/point and was missed by 0.5 (WAPE 5,000).
BIG = _row("SKU-BIG", 0.10, 10.0)
TAIL = _row("SKU-TAIL", 5000.0, 0.5)
# Says nothing: no demand and no miss, and the engine's epsilon WAPE.
ZERO = _row("SKU-ZERO", 0.0, 0.0)
EPSILON = _row("SKU-EPS", 9e8, 0.3)

EXPECTED = 1 - (10.0 * 14 + 0.5 * 14) / (10.0 * 14 / 0.10 + 0.5 * 14 / 5000.0)


def _set_rows(tenant_id, session_id, rows):
    session_store.set_training_result(tenant_id, session_id, {
        "metrics": {"rows": rows, "n_skus": len({r["sku"] for r in rows})}})


def _history_item(client, headers, session_id):
    r = client.get("/api/v1/sessions/summary", headers=headers,
                   params={"status": "COMPLETED", "limit": 50})
    assert r.status_code == 200, r.text
    return next(s for s in r.json()["data"]["items"] if s["id"] == session_id)


class TestHistoryHeadline:
    def test_a_long_tail_sku_does_not_sink_the_run(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        _set_rows(test_tenant["id"], completed_session["id"], [BIG, TAIL, ZERO, EPSILON])
        item = _history_item(client, auth_headers, completed_session["id"])
        plain_mean = 1 - (0.10 + 5000.0) / 2
        assert plain_mean < 0, "the fixture must reproduce the old failure"
        assert item["accuracy"] == pytest.approx(EXPECTED, abs=1e-6)
        assert item["accuracy"] > 0.89

    def test_never_selling_skus_do_not_inflate_it(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        zeros = [_row(f"SKU-Z{i}", 0.0, 0.0) for i in range(50)]
        _set_rows(test_tenant["id"], completed_session["id"], [_row("SKU-BIG", 0.40, 40.0), *zeros])
        item = _history_item(client, auth_headers, completed_session["id"])
        assert item["accuracy"] == pytest.approx(0.60, abs=1e-6)

    def test_a_catalogue_with_nothing_to_measure_has_no_accuracy(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        _set_rows(test_tenant["id"], completed_session["id"], [ZERO, EPSILON])
        item = _history_item(client, auth_headers, completed_session["id"])
        assert item["accuracy"] is None

    def test_sorting_by_accuracy_uses_the_same_figure(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        _set_rows(test_tenant["id"], completed_session["id"], [BIG, TAIL])
        r = client.get("/api/v1/sessions/summary", headers=auth_headers,
                       params={"sort": "accuracy", "order": "desc"})
        assert r.status_code == 200, r.text
        assert r.json()["data"]["items"][0]["id"] == completed_session["id"]


class TestAllProductsComparison:
    def test_total_accuracy_is_units_weighted(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        tid, sid = test_tenant["id"], completed_session["id"]
        hist = [{"date": f"2025-01-{d:02d}", "value": 1.0} for d in range(1, 29)]
        fc = [{"date": f"2025-02-{d:02d}", "value": 1.0} for d in range(1, 8)]
        session_store.set_forecasts(tid, sid, {
            "SKU-BIG": {"xgboost": {"historical": hist, "forecast": fc}},
            "SKU-TAIL": {"xgboost": {"historical": hist, "forecast": fc}},
        })
        _set_rows(tid, sid, [BIG, TAIL])
        r = client.get(f"/api/v1/sessions/{sid}/forecast-total", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["accuracy_wape"] == pytest.approx(1 - EXPECTED, abs=1e-6)


class TestForecastVsActual:
    def test_overall_reading_is_total_miss_over_total_sold(
        self, client, auth_headers, test_tenant, completed_session,
    ):
        tid, sid = test_tenant["id"], completed_session["id"]
        readings = [
            ("SKU-BIG", "2025-03-01", 90.0, 100.0),
            ("SKU-BIG", "2025-03-02", 110.0, 100.0),
            ("SKU-TAIL", "2025-03-01", 3.0, 1.0),    # WAPE 200% on one unit
            ("SKU-TAIL", "2025-03-02", 1.0, 0.0),    # a miss on a zero day
        ]
        for sku, day, f, a in readings:
            execute(
                "INSERT INTO accuracy_snapshots (id, tenant_id, session_id, sku, date, forecasted, actual, mae, wape) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (uuid.uuid4().hex, tid, sid, sku, day, f, a, abs(f - a), abs(f - a) / a if a else None))
        stored = query_one("SELECT COUNT(*) AS n FROM accuracy_snapshots WHERE session_id = %s", (sid,))
        assert stored["n"] == 4
        r = client.get(f"/api/v1/sessions/{sid}/accuracy", headers=auth_headers)
        assert r.status_code == 200, r.text
        # (10 + 10 + 2 + 1) / (100 + 100 + 1 + 0); the plain mean of the three
        # defined WAPEs would be (0.1 + 0.1 + 2.0) / 3 = 0.733.
        assert r.json()["data"]["overall_wape"] == pytest.approx(23 / 201, abs=1e-9)

    def test_no_sales_means_no_reading(self, client, auth_headers, test_tenant, completed_session):
        tid, sid = test_tenant["id"], completed_session["id"]
        execute(
            "INSERT INTO accuracy_snapshots (id, tenant_id, session_id, sku, date, forecasted, actual, mae, wape) "
            "VALUES (%s,%s,%s,'SKU-A','2025-03-01',4,0,4,NULL)", (uuid.uuid4().hex, tid, sid))
        r = client.get(f"/api/v1/sessions/{sid}/accuracy", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["overall_wape"] is None
