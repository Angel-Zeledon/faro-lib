"""
Lost sales during stockouts, recovered from the stock history the tenant already
keeps (business audit, 2026-12-07).

A sales file with no stock column used to switch censored-demand recovery off:
a day the shelf was empty read as a day nobody wanted the product, and the
forecast learned the stockout as a demand collapse. The tenant's
`inventory_snapshots` often hold the evidence anyway. These tests write real
snapshot rows and read back the numbers the engine trained on and the payload
stored for the run — never only a status code.

Rules under test:
  * a day with snapshot stock <= 0 (company-wide) is a stockout and is lifted;
  * a day WITHOUT a snapshot is never judged — no evidence, no recovery;
  * a SKU whose snapshots show stock is left exactly as the file says;
  * a tenant with no snapshots trains exactly as before;
  * a mapped stock column, and a non-daily file, are left alone.
"""
import csv
import io
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from backend.db import session_store
from backend.db.connection import execute, query, query_one
from backend.inventory.service import company_stock_by_day
from backend.workers.runner import _attach_snapshot_stock
from forecasting_core.data.censoring import (
    SNAPSHOT_STOCK_COLUMN, recover_censored_demand,
)

START = date(2026, 3, 1)
COLS = {"date": "fecha", "target": "ventas", "group_keys": ["producto"], "inventory": ""}


@pytest.fixture
def tid(test_tenant):
    tenant_id = test_tenant["id"]
    yield tenant_id
    # Tenant deletion does not cascade here (no FK to tenants).
    execute("DELETE FROM inventory_snapshots WHERE tenant_id = %s", (tenant_id,))


def _snap(tenant_id, sku, day: date, stock: float, warehouse="principal", hour=12):
    at = datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc)
    execute(
        "INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, warehouse, recorded_at) "
        "VALUES (%s, %s, %s, %s, %s)",
        (tenant_id, sku, stock, warehouse, at),
    )


def _sales(skus=("A",), days=30, per_day=10.0, zero_days=()):
    rows = []
    for sku in skus:
        for i in range(days):
            rows.append({"fecha": pd.Timestamp(START + timedelta(days=i)),
                         "producto": sku,
                         "ventas": 0.0 if (sku, i) in zero_days else per_day})
    return pd.DataFrame(rows)


def _train_frame(tenant_id, df, cols=None):
    """What the runner hands the engine, then the engine's own censoring pass."""
    columns = SimpleNamespace(inventory="")
    out = _attach_snapshot_stock(tenant_id, df, dict(cols or COLS), columns)
    recovered, report = recover_censored_demand(
        out, "fecha", "ventas", "producto", columns.inventory or None)
    return out, columns, recovered, report


class TestStockoutDaysAreLifted:
    def test_ten_of_thirty_zero_stock_days_are_lifted_to_the_sku_level(self, tid):
        stockout = set(range(20, 30))
        df = _sales(zero_days={("A", i) for i in stockout})
        for i in range(30):
            _snap(tid, "A", START + timedelta(days=i), 0.0 if i in stockout else 40.0)

        attached, columns, recovered, report = _train_frame(tid, df)

        assert columns.inventory == SNAPSHOT_STOCK_COLUMN
        assert attached[SNAPSHOT_STOCK_COLUMN].notna().sum() == 30
        assert report.inventory_source == "snapshots"
        assert report.n_flagged == 10 and report.n_recovered == 10
        lifted = recovered.loc[sorted(stockout), "ventas"].to_numpy()
        assert np.allclose(lifted, 10.0), lifted
        assert report.units_recovered == pytest.approx(100.0)
        # The file's own figures on in-stock days are what they were.
        assert np.allclose(recovered.loc[:19, "ventas"].to_numpy(), 10.0)
        # The helper column never reaches feature engineering.
        assert SNAPSHOT_STOCK_COLUMN not in recovered.columns

    def test_a_date_without_a_snapshot_is_not_lifted(self, tid):
        # Zero sales on days 20..29; a snapshot only on day 29 (stock 0) and on
        # the in-stock days 0..19. Days 20..28 have no evidence.
        df = _sales(zero_days={("A", i) for i in range(20, 30)})
        for i in range(20):
            _snap(tid, "A", START + timedelta(days=i), 40.0)
        _snap(tid, "A", START + timedelta(days=29), 0.0)

        attached, _, recovered, report = _train_frame(tid, df)

        assert attached.loc[20:28, SNAPSHOT_STOCK_COLUMN].isna().all()
        assert report.n_flagged == 1 and report.n_recovered == 1
        assert recovered.loc[29, "ventas"] == pytest.approx(10.0)
        assert (recovered.loc[20:28, "ventas"] == 0.0).all()

    def test_a_sku_with_stock_in_its_snapshots_is_untouched(self, tid):
        stockout = set(range(20, 30))
        zero = {("A", i) for i in stockout} | {("B", i) for i in (5, 22)}
        df = _sales(skus=("A", "B"), zero_days=zero)
        for i in range(30):
            day = START + timedelta(days=i)
            _snap(tid, "A", day, 0.0 if i in stockout else 40.0)
            _snap(tid, "B", day, 25.0)

        _, _, recovered, report = _train_frame(tid, df)

        b_in = df[df["producto"] == "B"]["ventas"].to_numpy()
        b_out = recovered[recovered["producto"] == "B"]["ventas"].to_numpy()
        np.testing.assert_array_equal(b_out, b_in)   # its two zeros stay zeros
        assert report.skus_affected == ["A"]


class TestCompanyWideStock:
    def test_one_empty_warehouse_is_not_a_stockout_while_another_holds_stock(self, tid):
        d0, d1, d2 = START, START + timedelta(days=1), START + timedelta(days=2)
        _snap(tid, "A", d0, 30.0, warehouse="principal")
        _snap(tid, "A", d0, 0.0, warehouse="norte")
        # Day 1: only Norte is recounted (still 0); principal's 30 still stands.
        _snap(tid, "A", d1, 0.0, warehouse="norte")
        # Day 2: both at zero — the company is out.
        _snap(tid, "A", d2, 0.0, warehouse="principal")
        _snap(tid, "A", d2, 0.0, warehouse="norte", hour=13)

        levels = company_stock_by_day(tid, ["A"], d0, d2)

        assert levels == {"A": {d0: 30.0, d1: 30.0, d2: 0.0}}

    def test_a_warehouse_level_before_the_window_counts_as_its_opening(self, tid):
        _snap(tid, "A", START - timedelta(days=10), 12.0, warehouse="principal")
        _snap(tid, "A", START + timedelta(days=3), 0.0, warehouse="norte")

        levels = company_stock_by_day(tid, ["A"], START, START + timedelta(days=5))

        assert levels == {"A": {START + timedelta(days=3): 12.0}}

    def test_days_outside_the_window_are_not_read(self, tid):
        _snap(tid, "A", START - timedelta(days=1), 0.0, warehouse=None)
        _snap(tid, "A", START + timedelta(days=31), 0.0, warehouse=None)
        assert company_stock_by_day(tid, ["A"], START, START + timedelta(days=29)) == {}


class TestDayBoundary:
    """A count at 9 pm in Costa Rica is 03:00 UTC the next day."""

    def _late_evening_count(self, tid):
        # 2026-03-02 03:00 UTC == 2026-03-01 21:00 in America/Costa_Rica (UTC-6).
        execute(
            "INSERT INTO inventory_snapshots (tenant_id, sku, current_stock, warehouse, recorded_at) "
            "VALUES (%s, 'A', 0, 'principal', %s)",
            (tid, datetime(2026, 3, 2, 3, tzinfo=timezone.utc)),
        )

    def test_a_stored_timezone_buckets_in_the_tenants_own_day(self, tid):
        from backend.tenants.service import update_settings
        update_settings(tid, {"timezone": "America/Costa_Rica"})
        self._late_evening_count(tid)

        levels = company_stock_by_day(tid, ["A"], date(2026, 3, 1), date(2026, 3, 2))

        assert levels == {"A": {date(2026, 3, 1): 0.0}}

    def test_no_stored_timezone_buckets_in_utc(self, tid):
        from backend.tenants.service import get_settings
        assert "timezone" not in get_settings(tid), "fixture assumption"
        self._late_evening_count(tid)

        levels = company_stock_by_day(tid, ["A"], date(2026, 3, 1), date(2026, 3, 2))

        assert levels == {"A": {date(2026, 3, 2): 0.0}}


class TestTheGateSaysWhatTheRunWillDo:
    """The wizard must not warn "no stock column, the forecast will run
    conservative" about a run that is about to correct it from snapshots."""

    def _session(self, client, headers, csv_bytes):
        r = client.post("/api/v1/datasets",
                        files={"file": ("ventas.csv", csv_bytes, "text/csv")},
                        headers=headers)
        assert r.status_code == 201, r.text
        sid = client.post("/api/v1/sessions", json={"name": "gate"},
                          headers=headers).json()["data"]["id"]
        client.post(f"/api/v1/sessions/{sid}/dataset",
                    json={"dataset_id": r.json()["data"]["id"]}, headers=headers)
        client.get(f"/api/v1/sessions/{sid}/inspect", headers=headers)
        r = client.post(f"/api/v1/sessions/{sid}/configure/columns",
                        json={"canonical_mapping": {"sku": "producto", "date": "fecha",
                                                    "demand": "ventas"}},
                        headers=headers)
        assert r.status_code == 200, r.text
        return sid

    def _types(self, client, headers, sid):
        r = client.get(f"/api/v1/sessions/{sid}/data-gate", headers=headers)
        assert r.status_code == 200, r.text
        return {i["type"]: i for i in r.json()["data"]["issues"]}

    def test_with_snapshots_in_the_window_it_announces_them(
        self, client, auth_headers, registered_user,
    ):
        tenant_id = registered_user["tenant"]["id"]
        try:
            for i in (3, 4, 5):
                _snap(tenant_id, "A", START + timedelta(days=i), 20.0)
            sid = self._session(client, auth_headers, _csv())
            issues = self._types(client, auth_headers, sid)
            assert "censored_demand_no_inventory" not in issues
            assert issues["censored_demand_from_snapshots"]["params"]["stock_source"] == "snapshots"
        finally:
            execute("DELETE FROM inventory_snapshots WHERE tenant_id = %s", (tenant_id,))

    def test_without_snapshots_it_keeps_the_warning(
        self, client, auth_headers, registered_user,
    ):
        sid = self._session(client, auth_headers, _csv())
        issues = self._types(client, auth_headers, sid)
        assert "censored_demand_no_inventory" in issues
        assert "censored_demand_from_snapshots" not in issues


class TestNothingChangesWithoutEvidence:
    def test_a_tenant_with_no_snapshots_trains_on_the_file_as_it_is(self, tid):
        assert query("SELECT 1 FROM inventory_snapshots WHERE tenant_id = %s", (tid,)) == []
        df = _sales(zero_days={("A", i) for i in range(20, 30)})

        attached, columns, recovered, report = _train_frame(tid, df)

        assert attached is df, "no snapshots: the frame must be the very same object"
        assert columns.inventory == ""
        assert report.skipped_reason == "no_inventory_column_mapped"
        assert report.inventory_source is None
        pd.testing.assert_frame_equal(recovered, df)

    def test_snapshots_outside_the_training_window_change_nothing(self, tid):
        _snap(tid, "A", START + timedelta(days=90), 0.0)
        df = _sales()
        attached, columns, _, _ = _train_frame(tid, df)
        assert attached is df and columns.inventory == ""

    def test_a_mapped_stock_column_always_wins(self, tid):
        for i in range(30):
            _snap(tid, "A", START + timedelta(days=i), 0.0)
        df = _sales()
        df["existencias"] = 50.0
        columns = SimpleNamespace(inventory="existencias")
        out = _attach_snapshot_stock(
            tid, df, {**COLS, "inventory": "existencias"}, columns)
        assert out is df and columns.inventory == "existencias"
        assert SNAPSHOT_STOCK_COLUMN not in out.columns

    def test_a_weekly_file_is_left_alone(self, tid):
        rows = [{"fecha": pd.Timestamp(START + timedelta(weeks=i)), "producto": "A",
                 "ventas": 70.0} for i in range(20)]
        df = pd.DataFrame(rows)
        for i in range(20):
            _snap(tid, "A", START + timedelta(weeks=i), 0.0)
        columns = SimpleNamespace(inventory="")
        out = _attach_snapshot_stock(tid, df, dict(COLS), columns)
        assert out is df and columns.inventory == ""


# ── End to end: the real queue, the real engine, the stored payload ──────────

def _csv(days=60, stockout=range(40, 50)) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["fecha", "producto", "ventas"])
    for i in range(days):
        v = 0.0 if i in stockout else 10.0 * (1 + 0.05 * ((i % 5) - 2))
        w.writerow([(START + timedelta(days=i)).isoformat(), "A", round(v, 3)])
    return buf.getvalue().encode()


def _train(client, headers, tenant_id, data: bytes) -> str:
    from backend.training.job_service import list_jobs_for_session
    from backend.workers.runner import run_training_job

    r = client.post("/api/v1/datasets", files={"file": ("ventas.csv", data, "text/csv")},
                    headers=headers)
    assert r.status_code == 201, r.text
    dataset_id = r.json()["data"]["id"]
    sid = client.post("/api/v1/sessions", json={"name": "snapshots"},
                      headers=headers).json()["data"]["id"]
    client.post(f"/api/v1/sessions/{sid}/dataset", json={"dataset_id": dataset_id},
                headers=headers)
    client.get(f"/api/v1/sessions/{sid}/inspect", headers=headers)
    r = client.post(f"/api/v1/sessions/{sid}/configure/columns",
                    json={"canonical_mapping": {"sku": "producto", "date": "fecha",
                                                "demand": "ventas"}},
                    headers=headers)
    assert r.status_code == 200, r.text
    client.post(f"/api/v1/sessions/{sid}/configure/features",
                json={"lags": [1, 7], "rolling": [7], "diffs": [1], "calendar": True},
                headers=headers)
    r = client.post(f"/api/v1/sessions/{sid}/configure/models",
                    json={"mode": "selected", "selected_models": ["lightgbm"],
                          "hyperparameters": {"lightgbm": {"n_estimators": 30}}},
                    headers=headers)
    assert r.status_code == 200, r.text
    r = client.post(f"/api/v1/sessions/{sid}/train", headers=headers)
    assert r.status_code == 202, r.text
    job = list_jobs_for_session(tenant_id, sid)[0]
    run_training_job(tenant_id, sid, job["id"])
    status = query_one("SELECT status FROM sessions WHERE id=%s AND tenant_id=%s",
                       (sid, tenant_id))["status"]
    assert status == "COMPLETED"
    return sid


def _censoring_corrections(tenant_id, sid):
    result = session_store.get_training_result(tenant_id, sid)
    return [c for c in result["warnings"]["corrections"]
            if c["action"] == "censored_demand_recovered"]


@pytest.mark.integration
class TestTrainingJob:
    def test_a_run_says_it_recovered_stockouts_from_snapshots(
        self, client, auth_headers, registered_user,
    ):
        tenant_id = registered_user["tenant"]["id"]
        try:
            for i in range(60):
                _snap(tenant_id, "A", START + timedelta(days=i),
                      0.0 if 40 <= i < 50 else 35.0)
            sid = _train(client, auth_headers, tenant_id, _csv())

            corrections = _censoring_corrections(tenant_id, sid)
            assert len(corrections) == 1, corrections
            c = corrections[0]
            assert c["inventory_source"] == "snapshots"
            assert c["n_recovered"] == 10
            # The full gap: 10 days back to ~10/day. Before recovery ran ahead
            # of the outlier clip, the clip lifted these zeros to ~4.5 first
            # and this read +54.5.
            assert c["units_recovered"] == pytest.approx(100.0, abs=3.0)
            # The run's stored config still says the file had no stock column.
            result = session_store.get_training_result(tenant_id, sid)
            assert result["config"]["columns"]["inventory"] == ""
        finally:
            execute("DELETE FROM inventory_snapshots WHERE tenant_id = %s", (tenant_id,))

    def test_a_tenant_without_snapshots_gets_no_recovery(
        self, client, auth_headers, registered_user,
    ):
        tenant_id = registered_user["tenant"]["id"]
        assert query("SELECT 1 FROM inventory_snapshots WHERE tenant_id = %s",
                     (tenant_id,)) == []
        sid = _train(client, auth_headers, tenant_id, _csv())
        assert _censoring_corrections(tenant_id, sid) == []
