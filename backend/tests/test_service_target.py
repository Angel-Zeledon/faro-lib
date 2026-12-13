"""
What the company's service level means: per order cycle (default) or fill rate.

`backend/inventory/service_target.py` stores the choice on the tenant's global
planning rule; `service._fill_rate_z` turns a fill-rate target into a z from
the standard normal loss function. These tests cover, in order:

  1. The math: G(z) at known points, the bisection, the edges (no demand, no
     variability, a negative z floored at 0).
  2. `cycle` — and no setting at all — is today's number to the digit.
  3. The worked example through the REAL status computation for a tenant set
     to each mode: d=10/day, sigma_d=5/day, L=15, R=7 (declared on the
     supplier). sigma_P = 5*sqrt(22) = 23.45. Cycle 95% -> z=1.645 -> SS 38.6.
     Fill rate 95%, Q = 10*7 = 70 -> shortage 3.5 -> G(z)=0.149 ->
     SS ~15.8 (z=0.674). The per-warehouse view must agree with the aggregate.
  4. A SKU whose cushion is the engine's measured band keeps the cycle
     formula under fill rate, and its breakdown says so.
  5. The cached status (snapshot) is invalidated by the choice.
  6. The API: viewer reads but cannot write (403, DB unchanged); analyst and
     admin write (DB row asserted); a bad value is refused and changes nothing.
"""
import math
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import query_one
from backend.inventory import service as inv_svc
from backend.inventory import service_target as st
from backend.inventory import signal_thresholds as sig_th
from backend.inventory import status_snapshot
from backend.inventory import supplier_service as sup_svc
from backend.inventory.service import (
    _Q90_Z,
    _normal_loss,
    _safety_stock,
    _calc_recommended,
    _z_for_fill_rate,
)
from backend.sessions.service import create_session

URL = "/api/v1/inventory/service-target"

SIGMA_P = 5.0 * math.sqrt(22.0)  # 23.4521...


def _stored_target(tenant_id: str):
    row = query_one(
        "SELECT service_target FROM stock_defaults "
        "WHERE tenant_id = %s AND scope_type = 'global' AND scope_value = ''",
        (tenant_id,),
    )
    return row["service_target"] if row else None


# ─────────────────────────────────────────────────────────────────────────────
# 1. The math
# ─────────────────────────────────────────────────────────────────────────────

class TestNormalLossAndBisection:

    def test_loss_function_at_known_points(self):
        # G(0) = phi(0) = 1/sqrt(2 pi); G(1.645) and G(-1) from published tables.
        assert _normal_loss(0.0) == pytest.approx(0.398942, abs=1e-6)
        assert _normal_loss(1.645) == pytest.approx(0.020886, abs=1e-5)
        assert _normal_loss(-1.0) == pytest.approx(1.083315, abs=1e-5)

    def test_solved_z_reproduces_the_target_shortage(self):
        z = _z_for_fill_rate(0.95, SIGMA_P, 70.0)
        assert SIGMA_P * _normal_loss(z) == pytest.approx(3.5, abs=1e-6)
        assert z == pytest.approx(0.6741, abs=1e-3)

    def test_no_demand_or_no_variability_has_no_answer(self):
        assert _z_for_fill_rate(0.95, 0.0, 70.0) is None
        assert _z_for_fill_rate(0.95, SIGMA_P, 0.0) is None

    def test_a_target_the_cycle_stock_already_serves_gives_a_negative_z_and_zero_cushion(self):
        # 50% fill rate on a long cycle: shortage allowed = 0.5*700 = 350 units
        # per cycle, way above sigma_P*G(0). z comes out negative (returned as
        # solved), and the cushion is floored at 0.
        z = _z_for_fill_rate(0.5, SIGMA_P, 700.0)
        assert z < 0
        ss = _safety_stock(5.0, 22.0, 0.5, avg_daily=10.0, review_period=70.0,
                           service_target="fill_rate")
        assert ss == 0.0


# ─────────────────────────────────────────────────────────────────────────────
# 2. cycle is today's number exactly
# ─────────────────────────────────────────────────────────────────────────────

class TestCycleIsUnchanged:

    @pytest.mark.parametrize("args", [
        (5.0, 22.0, 0.95), (1.0, 14.0, 0.97), (12.0, 30.0, 0.99), (3.0, 8.0, 0.9),
    ])
    def test_default_and_explicit_cycle_match_the_classical_formula(self, args):
        sigma, lead, sl = args
        legacy = _safety_stock(sigma, lead, sl, avg_daily=10.0, lead_time_std=2.0)
        explicit = _safety_stock(sigma, lead, sl, avg_daily=10.0, lead_time_std=2.0,
                                 review_period=7.0, service_target="cycle")
        assert legacy == explicit
        z = inv_svc._z_for(sl)
        assert legacy == pytest.approx(math.sqrt((z * sigma * math.sqrt(lead)) ** 2
                                                 + (z * 10.0 * 2.0) ** 2))

    def test_calc_recommended_default_is_cycle(self):
        assert _calc_recommended(50, 10.0, 1.0, 14, 10, 0.95) == 97.0
        assert _calc_recommended(50, 10.0, 1.0, 14, 10, 0.95, service_target="cycle") == 97.0

    def test_worked_example_pure(self):
        cycle = _safety_stock(5.0, 22.0, 0.95, avg_daily=10.0, review_period=7.0)
        fill = _safety_stock(5.0, 22.0, 0.95, avg_daily=10.0, review_period=7.0,
                             service_target="fill_rate")
        assert cycle == pytest.approx(1.645 * SIGMA_P, abs=1e-9)   # 38.58
        assert cycle == pytest.approx(38.58, abs=0.01)
        assert fill == pytest.approx(15.81, abs=0.01)
        # No review period: the order cycle is the lead time (Q = 10*15).
        fill_no_r = _safety_stock(5.0, 15.0, 0.95, avg_daily=10.0,
                                  service_target="fill_rate")
        z = _z_for_fill_rate(0.95, 5.0 * math.sqrt(15.0), 150.0)
        assert fill_no_r == pytest.approx(max(0.0, z * 5.0 * math.sqrt(15.0)))


# ─────────────────────────────────────────────────────────────────────────────
# 3–5. Through the real status computation
# ─────────────────────────────────────────────────────────────────────────────

def _noisy_forecast(value: float, sigma: float, n_points: int = 40) -> dict:
    """Flat demand `value` with a q90 band that `_point_sigma` reads back as
    exactly `sigma` per step."""
    start = date.today()
    return {"lightgbm": {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": value,
         "q90": value + sigma * _Q90_Z}
        for i in range(n_points)
    ]}}


def _seed_worked_example(test_tenant) -> tuple[str, str]:
    """d=10/day, sigma=5/day, L=15 (stock row + supplier), R=7 declared on the
    supplier, lead-time std 0, stock 0 — so the order is the reorder point."""
    tid = test_tenant["id"]
    sku = f"SKU-{uuid4().hex[:8].upper()}"
    supplier = f"Prov-{uuid4().hex[:6]}"
    sup_svc.create_supplier(tid, {
        "name": supplier, "lead_time_days": 15, "lead_time_std": 0,
        "review_period_days": 7,
    })
    inv_svc.upsert_stock(tid, sku, {
        "current_stock": 0.0, "lead_time_days": 15, "moq": 1.0, "supplier": supplier,
    })
    session_id = create_session(tid, "usr_test", f"svc-target-{uuid4().hex[:6]}")["id"]
    session_store.set_forecasts(tid, session_id, {sku: _noisy_forecast(10.0, 5.0)})
    return sku, session_id


def _row(tenant_id, session_id, sku):
    by_sku = {i["sku"]: i for i in inv_svc.get_inventory_status(tenant_id, session_id)}
    return by_sku[sku]


def _wh_rows(tenant_id, session_id, sku):
    return [r for r in inv_svc.get_inventory_status_by_warehouse(tenant_id, session_id)
            if r["sku"] == sku and r.get("reorder_point") is not None]


class TestThroughTheStatus:

    def test_cycle_tenant_gets_the_classical_cushion(self, test_tenant):
        sku, session_id = _seed_worked_example(test_tenant)
        row = _row(test_tenant["id"], session_id, sku)
        exp = row["calc_explanation"]
        assert exp["review_period_days"] == 7
        assert exp["protection_interval_days"] == pytest.approx(22.0)
        assert exp["safety_stock"] == pytest.approx(38.58, abs=0.01)
        assert exp["service_target"] == "cycle"
        assert exp["service_target_configured"] == "cycle"
        assert row["reorder_point"] == pytest.approx(220.0 + 38.58, abs=0.01)

    def test_fill_rate_tenant_gets_the_fill_rate_cushion(self, test_tenant):
        sku, session_id = _seed_worked_example(test_tenant)
        st.set_service_target(test_tenant["id"], "fill_rate")
        assert _stored_target(test_tenant["id"]) == "fill_rate"

        row = _row(test_tenant["id"], session_id, sku)
        exp = row["calc_explanation"]
        assert exp["safety_stock"] == pytest.approx(15.81, abs=0.01)
        assert exp["service_target"] == "fill_rate"
        assert exp["service_target_configured"] == "fill_rate"
        assert row["reorder_point"] == pytest.approx(220.0 + exp["safety_stock"], abs=0.01)
        # Stock 0, nothing incoming: the order is the whole reorder point,
        # rounded up to a whole unit.
        assert row["recommended_qty"] == pytest.approx(math.ceil(220.0 + exp["safety_stock"]))

        # Back to cycle: the classical number returns, to the cent.
        st.set_service_target(test_tenant["id"], "cycle")
        exp2 = _row(test_tenant["id"], session_id, sku)["calc_explanation"]
        assert exp2["safety_stock"] == pytest.approx(38.58, abs=0.01)
        assert exp2["service_target"] == "cycle"

    def test_per_warehouse_view_agrees_with_the_aggregate(self, test_tenant):
        sku, session_id = _seed_worked_example(test_tenant)
        for target, ss in (("cycle", 38.58), ("fill_rate", 15.81)):
            st.set_service_target(test_tenant["id"], target)
            agg = _row(test_tenant["id"], session_id, sku)
            wh = _wh_rows(test_tenant["id"], session_id, sku)
            assert len(wh) == 1, wh
            assert wh[0]["reorder_point"] == pytest.approx(agg["reorder_point"], abs=0.01)
            assert wh[0]["reorder_point"] == pytest.approx(220.0 + ss, abs=0.01)

    def test_measured_band_keeps_the_cycle_formula_and_says_so(self, test_tenant):
        tid = test_tenant["id"]
        sku, session_id = _seed_worked_example(test_tenant)
        # A measured cumulative band for the winning model: 30 units at 95%
        # for the 22-day protection interval.
        session_store.set_training_result(tid, session_id, {
            "metrics": {"rows": [{"sku": sku, "model": "lightgbm", "wape": 0.1}]},
            "demand_risk": {sku: {"model": "lightgbm", "method": "residual_bank",
                                  "cumulative_offsets": {"22": {"0.5": 0.0, "0.9": 20.0,
                                                                "0.95": 30.0}}}},
        })
        st.set_service_target(tid, "fill_rate")
        exp = _row(tid, session_id, sku)["calc_explanation"]
        assert exp["safety_stock_method"] == "residual_bank", exp
        assert exp["safety_stock"] == pytest.approx(30.0, abs=0.01)
        assert exp["service_target"] == "cycle"
        assert exp["service_target_configured"] == "fill_rate"

    def test_the_cached_status_is_invalidated_by_the_choice(self, test_tenant):
        tid = test_tenant["id"]
        sku, session_id = _seed_worked_example(test_tenant)
        first = status_snapshot.read_status(tid, session_id, 0.95, "daily", skus=sku)
        assert first is not None
        assert first["items"][0]["calc_explanation"]["safety_stock"] == pytest.approx(38.58, abs=0.01)

        st.set_service_target(tid, "fill_rate")
        second = status_snapshot.read_status(tid, session_id, 0.95, "daily", skus=sku)
        assert second is not None
        assert second["items"][0]["calc_explanation"]["safety_stock"] == pytest.approx(15.81, abs=0.01)

    def test_clearing_the_signal_thresholds_keeps_the_choice(self, test_tenant):
        """Both settings share the global planning row: resetting the semáforo
        multipliers used to delete a row left with no other field set."""
        tid = test_tenant["id"]
        st.set_service_target(tid, "fill_rate")
        sig_th.set_signal_thresholds(tid, "global", None,
                                     {"order_now_factor": 0.4, "overstock_factor": 3.0})
        assert sig_th.clear_signal_thresholds(tid, "global", None) is True
        assert _stored_target(tid) == "fill_rate"


# ─────────────────────────────────────────────────────────────────────────────
# 6. The API — permission pairs, DB state asserted
# ─────────────────────────────────────────────────────────────────────────────

class TestServiceTargetApi:

    def test_viewer_reads_the_default(self, client, viewer_headers, test_tenant):
        r = client.get(URL, headers=viewer_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["service_target"] == "cycle"
        assert data["source"] == "default"
        assert set(data["options"]) == {"cycle", "fill_rate"}

    def test_viewer_cannot_write_and_nothing_changes(self, client, viewer_headers, test_tenant):
        r = client.put(URL, json={"service_target": "fill_rate"}, headers=viewer_headers)
        assert r.status_code == 403, r.text
        assert _stored_target(test_tenant["id"]) is None

    def test_analyst_writes_and_the_row_lands(self, client, analyst_headers, test_tenant):
        r = client.put(URL, json={"service_target": "fill_rate"}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["service_target"] == "fill_rate"
        assert r.json()["data"]["source"] == "global"
        assert _stored_target(test_tenant["id"]) == "fill_rate"
        assert client.get(URL, headers=analyst_headers).json()["data"]["service_target"] == "fill_rate"

    def test_admin_writes_and_it_is_audited(self, client, auth_headers, test_tenant):
        r = client.put(URL, json={"service_target": "fill_rate"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        r = client.put(URL, json={"service_target": "cycle"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert _stored_target(test_tenant["id"]) == "cycle"
        audit_row = query_one(
            "SELECT COUNT(*) AS n FROM activity_logs "
            "WHERE tenant_id = %s AND action = 'audit.config.changed'",
            (test_tenant["id"],),
        )
        assert audit_row["n"] == 2

    def test_a_bad_value_is_refused_and_nothing_changes(self, client, analyst_headers, test_tenant):
        client.put(URL, json={"service_target": "fill_rate"}, headers=analyst_headers)
        r = client.put(URL, json={"service_target": "per_unit"}, headers=analyst_headers)
        assert r.status_code == 422, r.text
        assert r.json()["error_code"] == "service_target_invalid"
        assert _stored_target(test_tenant["id"]) == "fill_rate"
