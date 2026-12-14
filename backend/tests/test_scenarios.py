"""
What-if scenario simulation (PENDIENTES #7).

Covers persistence (DB asserts on the `scenarios` table), the permission pair
for every mutating endpoint, and REAL behavior of the run endpoint: a demand
multiplier must strictly increase the units to order, a supplier delay must
push SKUs into PEDIR_YA, and an empty scenario must produce zero deltas.

The session used here carries a hand-built, fully deterministic forecast
(constant 10 units/day) so every expected signal/quantity is arithmetic, not a
snapshot of random fixture data.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db.connection import query, query_one

# Constant demand makes the semáforo arithmetic exact:
#   lead time 10 days, no cadence declared → assumed weekly review (7 days):
#   protection interval P = 10 + 7 = 17 days → demand over P = 170 units
#   sigma per point = (upper − value) / z90 = 2 / 1.2816 = 1.5605
#   no lead-time spread declared → assumed sigma_L = 0.2 × 10 = 2 days
#   safety = z·sqrt(P·sigma² + d²·sigma_L²) with z(95%) = 1.645 (see TestDemandMultiplier)
_DAILY = 10.0
_UPPER = 12.0
_LOWER = 8.0
_LEAD_TIME = 10
_FC_START = date(2030, 1, 1)
_FC_DAYS = 30


def _forecast_series() -> dict:
    return {
        "historical": [
            {"date": (_FC_START - timedelta(days=_FC_DAYS - i)).isoformat(), "value": _DAILY}
            for i in range(_FC_DAYS)
        ],
        "forecast": [
            {
                "date": (_FC_START + timedelta(days=i)).isoformat(),
                "value": _DAILY,
                "lower": _LOWER,
                "upper": _UPPER,
            }
            for i in range(_FC_DAYS)
        ],
    }


def _complete(tenant_id: str, session_id: str) -> None:
    from backend.db.connection import execute
    execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s AND tenant_id = %s",
            (session_id, tenant_id))


def _completed_session(tenant_id: str) -> str:
    """Another COMPLETED session of the tenant, with no forecasts stored."""
    from backend.sessions.service import create_session
    sid = create_session(tenant_id, "usr_test", f"scn-{uuid4().hex[:6]}")["id"]
    _complete(tenant_id, sid)
    return sid


@pytest.fixture
def scenario_session(client, auth_headers, registered_user, test_session):
    """
    Session with deterministic forecasts + stock for three SKUs:

        SCN_A  stock  40 → coverage  4d → PEDIR_YA
        SCN_B  stock  90 → coverage  9d → PEDIR_PRONTO (→ PEDIR_YA if lead ×2)
        SCN_C  stock 250 → coverage 25d → OK
    """
    from backend.db import session_store
    from backend.inventory import service as inv_svc

    tenant_id = registered_user["tenant"]["id"]
    session_id = test_session["id"]

    forecasts = {sku: {"lightgbm": _forecast_series()} for sku in ("SCN_A", "SCN_B", "SCN_C")}
    session_store.set_forecasts(tenant_id, session_id, forecasts)
    # A scenario is built on a finished forecast only: the API refuses an
    # unfinished run (409 scenario_session_not_usable, reason not_completed).
    _complete(tenant_id, session_id)

    stock = {"SCN_A": (40.0, "Bebidas"), "SCN_B": (90.0, "Abarrotes"), "SCN_C": (250.0, "Abarrotes")}
    for sku, (units, category) in stock.items():
        inv_svc.upsert_stock(tenant_id, sku, {
            "current_stock":  units,
            "lead_time_days": _LEAD_TIME,
            "moq":            1.0,
            "unit_cost":      2.0,
            "supplier":       "Proveedor Uno",
            "category":       category,
        })

    return {"tenant_id": tenant_id, "session_id": session_id}


def _run(client, headers, session_id, rules):
    resp = client.post(
        f"/api/v1/sessions/{session_id}/scenarios/preview",
        json={"rules": rules},
        headers=headers,
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ── Baseline sanity: the fixture really produces the signals we reason about ──

class TestBaseline:
    def test_base_run_matches_hand_computed_semaforo(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"], [])
        base = data["base"]
        assert base["skus_evaluated"] == 3
        assert base["order_now"] == 1        # SCN_A
        assert base["order_soon"] == 1       # SCN_B
        assert base["ok"] == 1               # SCN_C
        # SCN_A: 170 demand over P + 34.56 safety − 40 stock = 164.56 → ceil(MOQ 1) = 165
        # (worked in TestDemandMultiplier)
        by_sku = {c["sku"]: c for c in data["changes"]}
        assert by_sku == {}, "an empty scenario must not report any change"
        assert base["total_units_to_order"] > 0


# ── Anti-false-positive guard ────────────────────────────────────────────────

class TestEmptyScenario:
    def test_no_rules_gives_zero_deltas(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"], [])
        assert data["base"] == data["scenario"]
        assert data["delta"] == {
            "skus_to_order": 0, "total_units_to_order": 0.0,
            "estimated_purchase_value": 0.0, "order_now": 0, "order_soon": 0,
            "ok": 0, "overstock": 0, "no_data": 0,
        }
        assert data["changes"] == []
        assert data["applied"]["series_adjusted"] == 0

    def test_multiplier_of_one_changes_nothing(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.0}])
        assert data["applied"]["series_adjusted"] == 3   # rules really were applied…
        assert data["delta"]["total_units_to_order"] == 0.0   # …and ×1.0 is a no-op
        assert data["changes"] == []


# ── Real behavior of each rule type ──────────────────────────────────────────

class TestDemandMultiplier:
    def test_x15_strictly_increases_units_to_order(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.5}])

        base, scenario = data["base"], data["scenario"]
        assert scenario["total_units_to_order"] > base["total_units_to_order"]
        assert data["delta"]["total_units_to_order"] > 0
        assert scenario["estimated_purchase_value"] > base["estimated_purchase_value"]

        # The fixture's points carry `upper` but no `q90`, so sigma comes from
        # the legacy branch of `_point_sigma`. `upper` is the TOP of a band —
        # about a 90th percentile — not a standard deviation, so it is divided
        # by z90 (1.2816) to recover one. Returning the raw spread handed the
        # caller ~1.28 sigma and the caller applied z(0.95) again, serving a
        # configured 95% service level at roughly 98%.
        #
        #
        # The protection interval is lead time + the assumed weekly review,
        # P = 10 + 7 = 17 days, and the cushion adds the assumed lead-time
        # spread sigma_L = 0.2 × 10 = 2 days in quadrature (SS = z·sqrt(P·σ² +
        # d²·σ_L²)); the multiplier scales the demand and its band, not σ_L.
        #
        #   sigma      = (12 − 10) / 1.2816                          = 1.5605
        #   base   SS  = sqrt((1.645·1.5605·√17)² + (1.645·10·2)²)
        #              = sqrt(10.584² + 32.900²)                      = 34.561
        #          qty = 10·17 + 34.561 − 40 = 164.56                 → ceil = 165
        #   ×1.5   SS  = sqrt((1.645·2.3408·√17)² + (1.645·15·2)²)
        #              = sqrt(15.877² + 49.350²)                      = 51.841
        #          qty = 15·17 + 51.841 − 40 = 266.84                 → ceil = 267
        row = next(c for c in data["changes"] if c["sku"] == "SCN_A")
        assert row["base_qty"] == 165.0
        assert row["scenario_qty"] == 267.0
        assert row["delta_qty"] == 102.0
        assert row["scenario_daily_demand"] == 15.0
        assert row["delta_value"] == 204.0     # 102 units × $2

    def test_lower_multiplier_decreases_units_to_order(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 0.5}])
        assert data["delta"]["total_units_to_order"] < 0
        assert data["scenario"]["order_now"] <= data["base"]["order_now"]

    def test_sku_scoped_rule_touches_only_that_sku(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 2.0, "sku": "SCN_A"}])
        assert data["applied"]["series_adjusted"] == 1
        assert [c["sku"] for c in data["changes"]] == ["SCN_A"]

    def test_category_scoped_rule_expands_to_its_skus(self, client, auth_headers, scenario_session):
        # ×3 is big enough to move BOTH Abarrotes SKUs off their base signal,
        # so the assertion proves the category expanded to two series and left
        # the Bebidas SKU alone.
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 3.0, "category": "Abarrotes"}])
        assert data["applied"]["series_adjusted"] == 2      # SCN_B + SCN_C
        assert sorted(c["sku"] for c in data["changes"]) == ["SCN_B", "SCN_C"]
        assert next(c for c in data["changes"] if c["sku"] == "SCN_C")["scenario_daily_demand"] == 30.0

    def test_unknown_category_is_refused_not_answered_with_zeros(self, client, auth_headers, scenario_session):
        # It used to "match nothing" and answer zeros, which the screen showed
        # as "no change" (2026-11-03). A rule that reaches nothing says so.
        resp = client.post(
            f"/api/v1/sessions/{scenario_session['session_id']}/scenarios/preview",
            json={"rules": [{"type": "demand_multiplier", "multiplier": 3.0, "category": "No Existe"}]},
            headers=auth_headers,
        )
        assert resp.status_code == 400, resp.text
        assert resp.json()["error_code"] == "scenario_category_empty"

    def test_a_product_not_in_the_forecast_is_refused(self, client, auth_headers, scenario_session):
        resp = client.post(
            f"/api/v1/sessions/{scenario_session['session_id']}/scenarios/preview",
            json={"rules": [{"type": "demand_multiplier", "multiplier": 3.0, "sku": "scn_a"}]},
            headers=auth_headers,
        )
        assert resp.status_code == 400, resp.text
        assert resp.json()["error_code"] == "scenario_sku_not_in_forecast"
        assert resp.json()["error_params"]["sku"] == "scn_a"

    def test_a_product_without_stock_is_named_instead_of_showing_no_change(
        self, client, auth_headers, scenario_session,
    ):
        # Owner, 2026-11-03: x3 on a product "threw everything to zeros". Its
        # stock was not loaded: the forecast changed, no order could be computed.
        from backend.db import session_store
        tid, sid = scenario_session["tenant_id"], scenario_session["session_id"]
        forecasts = session_store.get_forecasts(tid, sid)
        forecasts["SCN_NOSTOCK"] = {"lightgbm": _forecast_series()}
        session_store.set_forecasts(tid, sid, forecasts)

        data = _run(client, auth_headers, sid,
                    [{"type": "demand_multiplier", "multiplier": 3.0, "sku": "SCN_NOSTOCK"}])
        assert data["applied"]["series_adjusted"] == 1
        assert data["changes"] == []
        assert data["without_stock_count"] == 1
        assert [r["sku"] for r in data["without_stock"]] == ["SCN_NOSTOCK"]

    def test_products_with_stock_are_not_listed_as_without_stock(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 2.0, "sku": "SCN_A"}])
        assert data["without_stock_count"] == 0
        assert data["without_stock"] == []


class TestPromoWindow:
    def test_promo_outside_the_lead_time_window_has_no_effect(self, client, auth_headers, scenario_session):
        """The semáforo only averages the first `lead_time` forecast buckets, so a
        promo starting after them must not move a single unit — proof the date
        filter is real and not ignored."""
        data = _run(client, auth_headers, scenario_session["session_id"], [{
            "type": "promo", "multiplier": 2.0,
            "date_from": (_FC_START + timedelta(days=20)).isoformat(),
            "date_to":   (_FC_START + timedelta(days=29)).isoformat(),
        }])
        assert data["applied"]["series_adjusted"] == 3
        assert data["delta"]["total_units_to_order"] == 0.0

    def test_promo_inside_the_window_increases_orders(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"], [{
            "type": "promo", "multiplier": 2.0,
            "date_from": _FC_START.isoformat(),
            "date_to":   (_FC_START + timedelta(days=9)).isoformat(),
        }])
        assert data["delta"]["total_units_to_order"] > 0

    def test_promo_without_dates_is_rejected(self, client, auth_headers, scenario_session):
        resp = client.post(
            f"/api/v1/sessions/{scenario_session['session_id']}/scenarios/preview",
            json={"rules": [{"type": "promo", "multiplier": 2.0}]},
            headers=auth_headers,
        )
        assert resp.status_code == 422, resp.text


class TestSupplierDelay:
    def test_delay_pushes_more_skus_into_pedir_ya(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "supplier_delay", "extra_days": 10}])

        assert data["base"]["order_now"] == 1
        assert data["scenario"]["order_now"] > data["base"]["order_now"]
        assert data["delta"]["order_now"] >= 1
        # Doubling the lead time doubles the lead-time demand → more to order.
        assert data["delta"]["total_units_to_order"] > 0

        row = next(c for c in data["changes"] if c["sku"] == "SCN_B")
        assert row["base_signal"] == "PEDIR_PRONTO"
        assert row["scenario_signal"] == "PEDIR_YA"
        assert row["base_lead_time_days"] == _LEAD_TIME
        assert row["scenario_lead_time_days"] == _LEAD_TIME + 10

    def test_delay_for_a_supplier_no_product_has_is_refused(self, client, auth_headers, scenario_session):
        # It used to answer with an identical comparison, which read as "a
        # 30-day delay changes nothing" when the name simply matched no row.
        resp = client.post(
            f"/api/v1/sessions/{scenario_session['session_id']}/scenarios/preview",
            json={"rules": [{"type": "supplier_delay", "extra_days": 30, "supplier": "Proveedor Fantasma"}]},
            headers=auth_headers,
        )
        assert resp.status_code == 400, resp.text
        body = resp.json()
        assert body["error_code"] == "scenario_supplier_unknown", body
        assert body["error_params"]["supplier"] == "Proveedor Fantasma"

    def test_delay_scoped_to_the_right_supplier_applies(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "supplier_delay", "extra_days": 10, "supplier": "proveedor uno"}])
        assert data["delta"]["total_units_to_order"] > 0


class TestSafetyStock:
    def test_higher_service_level_orders_more(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "safety_stock", "service_level": 0.99}])
        # z goes 1.645 → 2.326, so the safety cushion (and the order) grows.
        assert data["delta"]["total_units_to_order"] > 0
        assert data["applied"]["service_level"] == 0.99
        row = next(c for c in data["changes"] if c["sku"] == "SCN_A")
        assert row["scenario_qty"] > row["base_qty"]
        assert row["base_signal"] == row["scenario_signal"] == "PEDIR_YA"

    def test_lower_service_level_orders_less(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "safety_stock", "service_level": 0.90}])
        assert data["delta"]["total_units_to_order"] < 0


class TestCombinedRules:
    def test_demand_and_delay_compound(self, client, auth_headers, scenario_session):
        only_demand = _run(client, auth_headers, scenario_session["session_id"],
                           [{"type": "demand_multiplier", "multiplier": 1.5}])
        both = _run(client, auth_headers, scenario_session["session_id"], [
            {"type": "demand_multiplier", "multiplier": 1.5},
            {"type": "supplier_delay", "extra_days": 10},
        ])
        assert (both["scenario"]["total_units_to_order"]
                > only_demand["scenario"]["total_units_to_order"])


# ── Persistence + permissions ────────────────────────────────────────────────

def _count_scenarios(tenant_id: str) -> int:
    return query_one(
        "SELECT COUNT(*) AS n FROM scenarios WHERE tenant_id = %s", (tenant_id,)
    )["n"]


class TestScenarioCrud:
    def test_analyst_creates_scenario_row_with_its_rules(
        self, client, analyst_headers, scenario_session
    ):
        tenant_id, session_id = scenario_session["tenant_id"], scenario_session["session_id"]
        name = f"Black Friday {uuid4().hex[:6]}"
        rules = [
            {"type": "demand_multiplier", "multiplier": 1.4, "label": "BF"},
            {"type": "supplier_delay", "extra_days": 5},
        ]
        resp = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": name, "rules": rules},
            headers=analyst_headers,
        )
        assert resp.status_code == 201, resp.text
        scenario_id = resp.json()["data"]["id"]

        row = query_one("SELECT * FROM scenarios WHERE id = %s", (scenario_id,))
        assert row is not None
        assert row["tenant_id"] == tenant_id
        assert row["session_id"] == session_id
        assert row["name"] == name
        assert row["rules"] == [
            {"type": "demand_multiplier", "multiplier": 1.4, "label": "BF"},
            {"type": "supplier_delay", "extra_days": 5},
        ]
        assert row["created_by"]

    def test_viewer_cannot_create_and_db_is_unchanged(
        self, client, viewer_headers, scenario_session
    ):
        tenant_id, session_id = scenario_session["tenant_id"], scenario_session["session_id"]
        before = _count_scenarios(tenant_id)
        resp = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "no debería guardarse", "rules": []},
            headers=viewer_headers,
        )
        assert resp.status_code == 403, resp.text
        assert _count_scenarios(tenant_id) == before

    def test_viewer_cannot_delete_and_row_survives(
        self, client, analyst_headers, viewer_headers, scenario_session
    ):
        session_id = scenario_session["session_id"]
        created = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "para borrar", "rules": []},
            headers=analyst_headers,
        )
        scenario_id = created.json()["data"]["id"]

        resp = client.delete(f"/api/v1/scenarios/{scenario_id}", headers=viewer_headers)
        assert resp.status_code == 403, resp.text
        assert query_one("SELECT id FROM scenarios WHERE id = %s", (scenario_id,)) is not None

        resp = client.delete(f"/api/v1/scenarios/{scenario_id}", headers=analyst_headers)
        assert resp.status_code == 200, resp.text
        assert query_one("SELECT id FROM scenarios WHERE id = %s", (scenario_id,)) is None

    def test_list_is_scoped_to_tenant_and_session(
        self, client, analyst_headers, auth_headers, scenario_session
    ):
        tenant_id, session_id = scenario_session["tenant_id"], scenario_session["session_id"]
        client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "mio", "rules": []},
            headers=analyst_headers,
        )
        # A scenario of the same tenant on ANOTHER session must not show up.
        # (That other session used to be the made-up id "otra-sesion", and the
        # save was accepted: an orphan scenario on a session that does not
        # exist. Saving there is now a 404, so the other session is real.)
        other = _completed_session(tenant_id)
        created = client.post(
            f"/api/v1/sessions/{other}/scenarios",
            json={"name": "otra", "rules": []},
            headers=analyst_headers,
        )
        assert created.status_code == 201, created.text
        resp = client.get(f"/api/v1/sessions/{session_id}/scenarios", headers=auth_headers)
        assert resp.status_code == 200
        names = [s["name"] for s in resp.json()["data"]]
        assert "mio" in names and "otra" not in names

        rows = query("SELECT session_id FROM scenarios WHERE tenant_id = %s", (tenant_id,))
        assert {r["session_id"] for r in rows} == {session_id, other}

    def test_get_unknown_scenario_is_404(self, client, auth_headers):
        resp = client.get("/api/v1/scenarios/no-existe", headers=auth_headers)
        assert resp.status_code == 404

    def test_delete_unknown_scenario_is_404(self, client, analyst_headers):
        resp = client.delete("/api/v1/scenarios/no-existe", headers=analyst_headers)
        assert resp.status_code == 404

    def test_invalid_rule_type_is_rejected_and_nothing_is_saved(
        self, client, analyst_headers, scenario_session
    ):
        tenant_id, session_id = scenario_session["tenant_id"], scenario_session["session_id"]
        before = _count_scenarios(tenant_id)
        resp = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "mala", "rules": [{"type": "teletransporte", "multiplier": 2}]},
            headers=analyst_headers,
        )
        assert resp.status_code == 422, resp.text
        assert _count_scenarios(tenant_id) == before


class TestRunSavedScenario:
    def test_saved_scenario_runs_with_its_own_rules(
        self, client, analyst_headers, auth_headers, scenario_session
    ):
        session_id = scenario_session["session_id"]
        created = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "Navidad +50%",
                  "rules": [{"type": "demand_multiplier", "multiplier": 1.5}]},
            headers=analyst_headers,
        )
        scenario_id = created.json()["data"]["id"]

        resp = client.post(
            f"/api/v1/sessions/{session_id}/scenarios/{scenario_id}/run",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["scenario_id"] == scenario_id
        assert data["name"] == "Navidad +50%"
        assert data["delta"]["total_units_to_order"] > 0

        inline = _run(client, auth_headers, session_id,
                      [{"type": "demand_multiplier", "multiplier": 1.5}])
        assert data["scenario"] == inline["scenario"]

    def test_running_a_scenario_of_another_session_is_404(
        self, client, analyst_headers, auth_headers, scenario_session
    ):
        session_id = scenario_session["session_id"]
        created = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "x", "rules": []},
            headers=analyst_headers,
        )
        scenario_id = created.json()["data"]["id"]
        resp = client.post(
            f"/api/v1/sessions/sesion-ajena/scenarios/{scenario_id}/run",
            headers=auth_headers,
        )
        assert resp.status_code == 404

    def test_run_is_a_pure_read(self, client, analyst_headers, auth_headers, scenario_session):
        """Running must not write anything — the scenario row and the stock rows
        stay byte-identical."""
        tenant_id, session_id = scenario_session["tenant_id"], scenario_session["session_id"]
        created = client.post(
            f"/api/v1/sessions/{session_id}/scenarios",
            json={"name": "solo lectura",
                  "rules": [{"type": "supplier_delay", "extra_days": 20},
                            {"type": "safety_stock", "service_level": 0.99}]},
            headers=analyst_headers,
        )
        scenario_id = created.json()["data"]["id"]

        before = query(
            "SELECT sku, lead_time_days, service_level, current_stock FROM inventory_stock "
            "WHERE tenant_id = %s ORDER BY sku", (tenant_id,))
        row_before = query_one("SELECT * FROM scenarios WHERE id = %s", (scenario_id,))

        resp = client.post(
            f"/api/v1/sessions/{session_id}/scenarios/{scenario_id}/run",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text

        after = query(
            "SELECT sku, lead_time_days, service_level, current_stock FROM inventory_stock "
            "WHERE tenant_id = %s ORDER BY sku", (tenant_id,))
        assert after == before
        assert query_one("SELECT * FROM scenarios WHERE id = %s", (scenario_id,)) == row_before

    def test_session_without_forecasts_returns_a_valid_empty_comparison(
        self, client, auth_headers, test_tenant
    ):
        # This ran on the made-up id "sesion-sin-forecast" and expected a 200:
        # a session that does not exist was planned on as if it were empty. A
        # missing id is now a 404 (TestScenarioSessionMustBeUsable); an empty
        # comparison is what a COMPLETED run with no stored forecast gives.
        sid = _completed_session(test_tenant["id"])
        data = _run(client, auth_headers, sid,
                    [{"type": "demand_multiplier", "multiplier": 2.0}])
        assert data["base"]["skus_evaluated"] == 0
        assert data["scenario"]["skus_evaluated"] == 0
        assert data["delta"]["total_units_to_order"] == 0.0
        assert data["changes"] == []


# ── The session a scenario is built on must exist and be finished ────────────

def _unfinished_session(tenant_id: str, status: str) -> str:
    from backend.db.connection import execute
    from backend.sessions.service import create_session
    sid = create_session(tenant_id, "usr_test", f"scn-{uuid4().hex[:6]}")["id"]
    execute("UPDATE sessions SET status = %s WHERE id = %s", (status, sid))
    return sid


class TestScenarioSessionMustBeUsable:
    """Save, preview and run used to accept any session id: one that does not
    exist stored an orphan scenario no screen lists, and one still training
    answered an all-zero comparison as if the plan had nothing to buy. Both
    are refused now, and nothing is stored."""

    @pytest.mark.parametrize("status", ["DRAFT", "MODELS_CONFIGURED", "QUEUED",
                                        "RUNNING", "FAILED"])
    def test_saving_on_an_unfinished_session_is_refused_and_nothing_is_stored(
        self, client, analyst_headers, test_tenant, status
    ):
        tid = test_tenant["id"]
        sid = _unfinished_session(tid, status)
        before = _count_scenarios(tid)
        resp = client.post(f"/api/v1/sessions/{sid}/scenarios",
                           json={"name": "temprano", "rules": []}, headers=analyst_headers)
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_code"] == "scenario_session_not_usable"
        assert resp.json()["error_params"] == {"reason": "not_completed"}
        assert _count_scenarios(tid) == before

    def test_saving_on_a_missing_session_is_404_and_nothing_is_stored(
        self, client, analyst_headers, test_tenant
    ):
        tid = test_tenant["id"]
        before = _count_scenarios(tid)
        resp = client.post(f"/api/v1/sessions/sess_{uuid4().hex[:12]}/scenarios",
                           json={"name": "huerfano", "rules": []}, headers=analyst_headers)
        assert resp.status_code == 404, resp.text
        assert resp.json()["error_code"] == "session_not_found"
        assert _count_scenarios(tid) == before

    def test_previewing_on_an_unfinished_session_is_refused(
        self, client, auth_headers, test_tenant
    ):
        sid = _unfinished_session(test_tenant["id"], "RUNNING")
        resp = client.post(f"/api/v1/sessions/{sid}/scenarios/preview",
                           json={"rules": []}, headers=auth_headers)
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_code"] == "scenario_session_not_usable"
        assert resp.json()["error_params"] == {"reason": "not_completed"}

    def test_previewing_on_a_missing_session_is_404(self, client, auth_headers):
        resp = client.post(f"/api/v1/sessions/sess_{uuid4().hex[:12]}/scenarios/preview",
                           json={"rules": []}, headers=auth_headers)
        assert resp.status_code == 404, resp.text
        assert resp.json()["error_code"] == "session_not_found"

    def test_running_a_saved_scenario_while_its_session_retrains_is_refused(
        self, client, analyst_headers, auth_headers, scenario_session
    ):
        """A saved scenario whose session went back to training (a retrain
        re-queues the same session) is not run against a half-written forecast."""
        from backend.db.connection import execute
        tid, sid = scenario_session["tenant_id"], scenario_session["session_id"]
        created = client.post(f"/api/v1/sessions/{sid}/scenarios",
                              json={"name": "guardado", "rules": []}, headers=analyst_headers)
        assert created.status_code == 201, created.text
        scenario_id = created.json()["data"]["id"]
        execute("UPDATE sessions SET status = 'RUNNING' WHERE id = %s", (sid,))
        row_before = query_one("SELECT * FROM scenarios WHERE id = %s", (scenario_id,))

        resp = client.post(f"/api/v1/sessions/{sid}/scenarios/{scenario_id}/run",
                           headers=auth_headers)
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_params"] == {"reason": "not_completed"}
        assert query_one("SELECT * FROM scenarios WHERE id = %s", (scenario_id,)) == row_before
        assert _count_scenarios(tid) == 1


# ── Bridge: the demand adjustment goes through ForecastingCore ───────────────

class TestForecastBridge:
    @pytest.mark.offline
    def test_bridge_scales_values_and_preserves_missing_bands(self):
        from backend.scenarios import bridge

        forecasts = {
            "A": {"m1": {"historical": [{"date": "2029-12-31", "value": 5.0}],
                         "forecast": [{"date": "2030-01-01", "value": 10.0,
                                       "lower": 8.0, "upper": 12.0}]}},
            "B": {"m1": {"forecast": [{"date": "2030-01-01", "value": 4.0}]}},
        }
        out = bridge.apply_rules_to_forecasts(
            forecasts, [bridge.build_core_rule(series_key=None, multiplier=2.0)]
        )

        assert out["A"]["m1"]["forecast"][0]["value"] == 20.0
        assert out["A"]["m1"]["forecast"][0]["upper"] == 24.0
        assert out["A"]["m1"]["forecast"][0]["lower"] == 16.0
        assert out["A"]["m1"]["historical"] == [{"date": "2029-12-31", "value": 5.0}]
        # A point stored without bands must not gain fabricated ones.
        assert out["B"]["m1"]["forecast"][0] == {"date": "2030-01-01", "value": 8.0}
        # Input untouched.
        assert forecasts["A"]["m1"]["forecast"][0]["value"] == 10.0

    @pytest.mark.offline
    def test_bridge_is_identity_without_rules(self):
        from backend.scenarios import bridge

        forecasts = {"A": {"m1": {"forecast": [{"date": "2030-01-01", "value": 10.0}]}}}
        assert bridge.apply_rules_to_forecasts(forecasts, []) is forecasts

    @pytest.mark.offline
    def test_store_keyed_series_are_targeted_by_bare_sku(self):
        from backend.scenarios import service as scn_svc

        forecasts = {"A│Tienda 1": {}, "A│Tienda 2": {}, "B│Tienda 1": {}}
        rules = scn_svc._build_demand_rules(
            [{"type": "demand_multiplier", "multiplier": 2.0, "sku": "A"}],
            forecasts, [],
        )
        assert sorted(r["sku"] for r in rules) == ["A│Tienda 1", "A│Tienda 2"]


class TestRunGranularity:
    """A step of a weekly run is a week of demand. The scenario must read the
    forecast at the run's own grain, exactly as the purchase panel does, or the
    comparison's base is 7x the panel's numbers for the same run."""

    def _set_grain(self, scenario_session, grain):
        from backend.db.connection import execute
        execute("UPDATE sessions SET granularity = %s WHERE id = %s AND tenant_id = %s",
                (grain, scenario_session["session_id"], scenario_session["tenant_id"]))

    def test_weekly_run_base_matches_the_panel_at_weekly_grain(self, client, auth_headers, scenario_session):
        from backend.inventory import service as inv_svc
        self._set_grain(scenario_session, "weekly")
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.0}])

        weekly = inv_svc.get_inventory_status(
            scenario_session["tenant_id"], scenario_session["session_id"], 0.95, "weekly")
        daily = inv_svc.get_inventory_status(
            scenario_session["tenant_id"], scenario_session["session_id"], 0.95, "daily")
        units = lambda items: round(sum(float(i.get("recommended_qty") or 0) for i in items), 2)
        # The fixture must tell the two grains apart, or this test proves nothing.
        assert units(weekly) != units(daily)
        assert data["base"]["total_units_to_order"] == units(weekly)

    def test_the_result_states_the_unit_of_its_per_period_figures(
            self, client, auth_headers, scenario_session):
        """`changes[].base_daily_demand` is per WEEK on a weekly run; the result
        says so, so the screen stops labelling it "Demanda diaria" (O11)."""
        self._set_grain(scenario_session, "weekly")
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.5}])
        assert data["period"] == "weekly" and data["coverage_unit"] == "week"
        self._set_grain(scenario_session, "monthly")
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.5}])
        assert data["period"] == "monthly" and data["coverage_unit"] == "month"

    def test_daily_run_keeps_the_daily_grain(self, client, auth_headers, scenario_session):
        from backend.inventory import service as inv_svc
        self._set_grain(scenario_session, "daily")
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.0}])
        daily = inv_svc.get_inventory_status(
            scenario_session["tenant_id"], scenario_session["session_id"], 0.95, "daily")
        assert data["base"]["total_units_to_order"] == round(
            sum(float(i.get("recommended_qty") or 0) for i in daily), 2)


class TestStatusReadsTheRunsGrain:
    def test_a_weekly_run_is_served_at_weekly_grain(self, client, auth_headers, scenario_session):
        from backend.db.connection import execute
        from backend.inventory import service as inv_svc
        execute("UPDATE sessions SET granularity = 'weekly' WHERE id = %s AND tenant_id = %s",
                (scenario_session["session_id"], scenario_session["tenant_id"]))
        resp = client.get(
            f"/api/v1/inventory/status?session_id={scenario_session['session_id']}",
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()["data"]
        assert body["period"] == "weekly"
        weekly = inv_svc.get_inventory_status(
            scenario_session["tenant_id"], scenario_session["session_id"], 0.95, "weekly")
        daily = inv_svc.get_inventory_status(
            scenario_session["tenant_id"], scenario_session["session_id"], 0.95, "daily")
        units = lambda items: round(sum(float(i.get("recommended_qty") or 0) for i in items), 2)
        assert units(weekly) != units(daily)
        assert units(body["items"]) == units(weekly)


class TestDemandSeries:
    """Per period, normal vs scenario demand of the products that changed: the
    curve the chart draws must be the one the semáforo planned on."""

    def test_a_named_product_comes_with_its_curve_scaled_by_the_rule(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 2.0, "sku": "SCN_A"}])
        series = data["series"]
        assert [s["sku"] for s in series] == ["SCN_A"]
        pts = series[0]["points"]
        assert pts and all(abs(p["scenario"] - 2 * p["base"]) < 1e-6 for p in pts)
        assert series[0]["window"] >= 1
        assert series[0]["scenario_qty"] >= series[0]["base_qty"]

    def test_a_rule_that_changes_nothing_still_explains_with_a_flat_curve(self, client, auth_headers, scenario_session):
        data = _run(client, auth_headers, scenario_session["session_id"],
                    [{"type": "demand_multiplier", "multiplier": 1.0}])
        assert data["series"], "even with no change the chart shows the main sellers"
        assert all(p["scenario"] == p["base"] for s in data["series"] for p in s["points"])
        assert len(data["series"]) <= 5
