"""
Tests for the /hoy cart features 2.4 ("the why behind each recommendation")
and 2.10 (margin visible in the cart).

2.4 — every number behind a cart line (stock, daily demand, coverage, the lead
time ACTUALLY used and the reorder point) plus a plain-Spanish sentence must come
from the backend, and the lead time must prefer the one LEARNED from the
supplier's real receptions over the one configured on the SKU card.

2.10 — unit_margin per SKU, None (never 0) when precio_venta or
unit_cost is missing, so the cart can report those SKUs as excluded.
"""

import math
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from tests.fixtures.planning_sessions import completed_session, mark_completed, tenant_of

from backend.db.connection import execute, query_one
from backend.inventory.defaults import (
    DEFAULT_LEAD_TIME_DAYS,
    SOURCE_DEFAULT,
    SOURCE_FILE,
    SOURCE_LEARNED,
    SOURCE_USER,
)
from backend.inventory.service import (
    build_explanation,
    calc_unit_margin,
    get_learned_lead_times,
    resolve_lead_time,
)

# Hand-worked numbers over the lead time alone, with no assumed lead-time
# spread: see conftest.no_review_period and conftest.no_lead_time_spread.
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")



# ── Fixture override: @pytest.local fails email-validator — use @example.com ──

@pytest.fixture
def registered_user(test_tenant):
    from backend.users import service as user_svc
    email = f"admin-{uuid.uuid4().hex[:8]}@example.com"
    password = "TestPass123!"
    user = user_svc.create_user(
        tenant_id=test_tenant["id"], email=email, password=password,
        role="admin", full_name="Test Admin",
    )
    user_svc.mark_verified(test_tenant["id"], user["id"])
    return {"user": user, "tenant": test_tenant, "password": password, "email": email}


@pytest.fixture
def auth_headers(client, registered_user):
    resp = client.post("/api/v1/auth/login", json={
        "email": registered_user["email"], "password": registered_user["password"],
    })
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['data']['access_token']}"}


def _ok(resp, code=200):
    assert resp.status_code == code, f"Expected {code}, got {resp.status_code}: {resp.text}"
    return resp.json()["data"]


def _sku():
    return f"SKU-{uuid.uuid4().hex[:8].upper()}"


def _flat_forecast(daily: float, spread: float, days: int = 30) -> dict:
    """One model, constant daily demand — makes every derived number hand-checkable."""
    return {"lightgbm": {"forecast": [
        {
            "date": (datetime(2026, 1, 1) + timedelta(days=i)).date().isoformat(),
            "value": daily,
            "lower": max(0.0, daily - spread),
            "upper": daily + spread,
        }
        for i in range(days)
    ]}}


def _learn_lead_time(client, headers, *, sku: str, supplier: str, days_ago: int) -> str:
    """
    Makes StockAI LEARN a real lead time for `supplier` by walking the actual
    product flow: log a PO, backdate it, then record its reception today.
    Returns the po_log_id.
    """
    resp = client.post(
        "/api/v1/inventory/log-po",
        params={"session_id": completed_session(tenant_of(headers))},
        json={"items": [{
            "sku": sku, "display_name": f"Prod {sku}", "supplier": supplier,
            "signal": "PEDIR_YA", "recommended_qty": 10,
            "final_qty": 10, "unit_cost": 1.0, "status": "approved",
        }]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    po_id = resp.json()["data"]["id"]

    execute(
        "UPDATE inventory_po_log SET generated_at = %s WHERE id = %s",
        (datetime.now(timezone.utc) - timedelta(days=days_ago), po_id),
    )
    recv = client.post(f"/api/v1/inventory/po/{po_id}/receive", json={}, headers=headers)
    assert recv.status_code == 200, recv.text
    return po_id


# ── 2.4 — unit tests, hand-verifiable numbers ────────────────────────────────

class TestResolveLeadTime:
    def test_prefers_learned_over_configured(self):
        lt, source, learned = resolve_lead_time(7, "Acme", {"acme": 11.6})
        assert (lt, source, learned) == (12, SOURCE_LEARNED, 11.6)  # 11.6 rounds to 12

    def test_falls_back_to_the_cascade_answer_when_supplier_never_delivered(self):
        """With no receptions the source is whatever the SKU > supplier >
        category > global cascade already resolved and passed in. It used to be
        the flat literal 'configured', which was a lie for every tenant who had
        configured nothing."""
        assert resolve_lead_time(7, "Acme", {}, SOURCE_USER) == (7, SOURCE_USER, None)

    def test_an_unconfigured_lead_time_stays_labelled_default(self):
        """The regression this whole change exists to prevent."""
        assert resolve_lead_time(
            DEFAULT_LEAD_TIME_DAYS, "Acme", {}, SOURCE_DEFAULT,
        ) == (DEFAULT_LEAD_TIME_DAYS, SOURCE_DEFAULT, None)

    def test_supplier_name_matched_case_insensitively(self):
        lt, source, _ = resolve_lead_time(7, "  ACME  ", {"acme": 9.0})
        assert (lt, source) == (9, SOURCE_LEARNED)

    def test_no_supplier_on_sku_keeps_the_cascade_answer(self):
        assert resolve_lead_time(
            15, None, {"acme": 9.0}, SOURCE_FILE,
        ) == (15, SOURCE_FILE, None)

    def test_learned_never_rounds_down_to_zero(self):
        """A 0.2-day observation must not produce a 0-day lead time (division traps)."""
        lt, source, _ = resolve_lead_time(7, "Acme", {"acme": 0.2})
        assert lt == 1 and source == SOURCE_LEARNED


class TestMargenUnitario:
    def test_price_minus_cost(self):
        assert calc_unit_margin(5.90, 3.50) == 2.40

    def test_none_when_price_missing(self):
        assert calc_unit_margin(None, 3.50) is None

    def test_none_when_cost_missing(self):
        assert calc_unit_margin(5.90, None) is None

    def test_zero_margin_is_zero_not_none(self):
        """0 ('I sell at cost') must stay distinguishable from 'margin unknown'."""
        assert calc_unit_margin(3.50, 3.50) == 0.0

    def test_negative_margin_is_reported_not_clamped(self):
        assert calc_unit_margin(3.00, 3.50) == -0.50


class TestExplanation:
    """`build_explanation` now returns {code, params, text} instead of a Spanish
    sentence: the Spanish moved to the frontend i18n catalog (CLAUDE.md) and the
    numbers travel structured, so the copy can be rewritten without a backend
    deploy. `text` is the English fallback for a client with no mapping."""

    def test_carries_every_business_number_as_a_parameter(self):
        exp = build_explanation(
            current_stock=120, daily_demand=8.0, coverage_days=15.0,
            lead_time=12, lead_time_source=SOURCE_LEARNED, reorder_point=110.0,
            signal="PEDIR_PRONTO",
        )
        assert exp["code"] == "inventory_explain_reorder"
        assert exp["params"] == {
            "current_stock": 120.0, "daily_demand": 8.0, "coverage_days": 15.0,
            "lead_time_days": 12, "lead_time_source": SOURCE_LEARNED,
            "lead_time_rule_scope": None, "reorder_point": 110.0,
            "signal": "PEDIR_PRONTO",
        }
        assert "learned from their real deliveries" in exp["text"]
        assert "this week" in exp["text"]

    def test_a_lead_time_the_user_set_is_labelled_as_theirs(self):
        exp = build_explanation(
            current_stock=10, daily_demand=5.0, coverage_days=2.0,
            lead_time=7, lead_time_source=SOURCE_USER, reorder_point=40.0,
            signal="PEDIR_YA",
        )
        assert exp["params"]["lead_time_source"] == SOURCE_USER
        assert "you configured" in exp["text"]
        assert "urgent" in exp["text"]

    def test_an_unconfigured_lead_time_admits_it_is_our_assumption(self):
        """The sentence the product used to get wrong: it claimed the lead time
        was "configurado" when nobody had configured anything."""
        exp = build_explanation(
            current_stock=10, daily_demand=5.0, coverage_days=2.0,
            lead_time=DEFAULT_LEAD_TIME_DAYS, lead_time_source=SOURCE_DEFAULT,
            reorder_point=40.0, signal="PEDIR_YA",
        )
        assert exp["params"]["lead_time_source"] == SOURCE_DEFAULT
        assert "we assume" in exp["text"]
        assert "you have not configured this supplier" in exp["text"]
        assert "configured)" not in exp["text"]

    def test_no_ml_vocabulary_leaks_into_the_sentence(self):
        text = build_explanation(
            current_stock=10, daily_demand=5.0, coverage_days=2.0,
            lead_time=7, lead_time_source=SOURCE_USER, reorder_point=40.0,
            signal="PEDIR_YA",
        )["text"].lower()
        for jargon in ("forecast", "modelo", "lightgbm", "safety stock", "z-score", "wape"):
            assert jargon not in text, f"ML jargon leaked: {jargon}"

    def test_a_row_covered_by_incoming_names_the_order_on_its_way(self):
        """The shelf alone would order, what lands within the protection
        interval brings the position to OK (Wave A polish, Task 1 minor): the
        sentence must say why a row with 2 days of shelf cover is quiet."""
        exp = build_explanation(
            current_stock=50, daily_demand=22.0, coverage_days=2.3,
            lead_time=5, lead_time_source=SOURCE_USER, reorder_point=300.0,
            signal="OK", incoming_due=300.0, covered_by_incoming=True,
        )
        assert exp["code"] == "inventory_explain_reorder"
        assert exp["params"]["covered_by_incoming"] is True
        assert exp["params"]["incoming_due"] == 300.0
        assert "300 units already on their way" in exp["text"]
        assert "nothing to order" in exp["text"]

    def test_a_row_not_covered_carries_no_incoming_clause(self):
        exp = build_explanation(
            current_stock=500, daily_demand=22.0, coverage_days=22.7,
            lead_time=5, lead_time_source=SOURCE_USER, reorder_point=300.0,
            signal="OK", incoming_due=40.0, covered_by_incoming=False,
        )
        assert "covered_by_incoming" not in exp["params"]
        assert "incoming_due" not in exp["params"]
        assert "on their way" not in exp["text"]

    def test_zero_demand_does_not_claim_a_coverage_window(self):
        exp = build_explanation(
            current_stock=50, daily_demand=0.0, coverage_days=None,
            lead_time=7, lead_time_source=SOURCE_DEFAULT, reorder_point=0.0,
            signal="SOBRESTOCK",
        )
        assert exp["code"] == "inventory_explain_no_demand"
        assert "projects no sales" in exp["text"]
        assert "lasts you" not in exp["text"]


# ── 2.4 — integration: the status endpoint really carries these fields ───────

class TestLearnedLeadTimeThreshold:
    """
    On thin evidence the learned average must NOT replace the configured lead
    time: a single late delivery (holiday, strike, stranded truck) would rewrite
    the supplier's lead time for all their SKUs and move the signal because of
    an accident.
    """

    def test_learned_lead_time_needs_min_observations(
        self, client, auth_headers, test_tenant,
    ):
        from backend.inventory.service import MIN_LEAD_TIME_OBSERVATIONS

        tid = test_tenant["id"]
        supplier = f"Sparse-{uuid.uuid4().hex[:6]}"

        # One single, very late reception: an accident, not a pattern.
        _learn_lead_time(client, auth_headers, sku=_sku(), supplier=supplier, days_ago=30)
        obs = query_one(
            """SELECT COUNT(*)::int AS n FROM supplier_lead_time_obs
               WHERE tenant_id = %s AND LOWER(supplier) = LOWER(%s)""",
            (tid, supplier),
        )
        assert obs["n"] == 1, "the observation was in fact recorded"
        assert supplier.lower() not in get_learned_lead_times(tid), \
            "at n=1 the average must not count as learned"

        # Once the minimum is reached, it is learned.
        for _ in range(MIN_LEAD_TIME_OBSERVATIONS - 1):
            _learn_lead_time(client, auth_headers, sku=_sku(), supplier=supplier, days_ago=30)
        assert round(get_learned_lead_times(tid)[supplier.lower()]) == 30, \
            f"at n={MIN_LEAD_TIME_OBSERVATIONS} the average describes the supplier"

    def test_below_threshold_the_configured_lead_time_is_what_drives_the_signal(
        self, client, auth_headers, test_tenant,
    ):
        """Dropping it from the map is not enough: the recommendation must use the configured one."""
        from backend.db import session_store
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        supplier = f"Single-{uuid.uuid4().hex[:6]}"
        sku = _sku()

        _learn_lead_time(client, auth_headers, sku=_sku(), supplier=supplier, days_ago=30)
        client.put(
            f"/api/v1/inventory/stock/{sku}",
            json={"current_stock": 20, "lead_time_days": 5, "moq": 1,
                  "supplier": supplier, "unit_cost": 3.5, "sale_price": 5.9},
            headers=auth_headers,
        )

        session_id = mark_completed(create_session(tid, "usr_test", "threshold-test")["id"])
        session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0, 4.0)})

        item = next(
            i for i in _ok(client.get(
                f"/api/v1/inventory/status?session_id={session_id}", headers=auth_headers,
            ))["items"] if i["sku"] == sku
        )

        assert item["lead_time_source"] == SOURCE_USER
        assert item["lead_time_days"] == 5, "not the 30 of the single freak delivery"
        assert item["lead_time_learned"] is None
        # 5 days of lead time -> 50 units of lead-time demand, not 300.
        assert item["lead_time_demand"] == 50.0


class TestStatusExposesWhyFields:
    def test_learned_lead_time_replaces_configured_one_in_the_recommendation(
        self, client, auth_headers, test_tenant,
    ):
        """
        The supplier's card says 5 days but their real deliveries took ~12.
        The recommendation must be built on 12 — and say so.
        """
        from backend.db import session_store
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        prov = f"Lento-{uuid.uuid4().hex[:6]}"
        sku = _sku()

        # The receptions below credit their own units back into stock, so they run
        # against throwaway SKUs — the SKU under test keeps the stock we set.
        # Three of them: below MIN_LEAD_TIME_OBSERVATIONS the learned average is
        # deliberately ignored (see test_learned_lead_time_needs_min_observations).
        for _ in range(3):
            _learn_lead_time(client, auth_headers, sku=_sku(), supplier=prov, days_ago=12)
        client.put(
            f"/api/v1/inventory/stock/{sku}",
            json={"current_stock": 20, "lead_time_days": 5, "moq": 1,
                  "supplier": prov, "unit_cost": 3.5, "sale_price": 5.9},
            headers=auth_headers,
        )

        # The observation was really persisted (state assertion, not an echo).
        obs = query_one(
            """SELECT COUNT(*)::int AS n, AVG(lead_time_days) AS avg_days
               FROM supplier_lead_time_obs
               WHERE tenant_id = %s AND LOWER(supplier) = LOWER(%s)""",
            (tid, prov),
        )
        assert obs["n"] == 3
        assert 11.5 <= float(obs["avg_days"]) <= 12.5
        assert round(get_learned_lead_times(tid)[prov.lower()]) == 12

        session_id = mark_completed(create_session(tid, "usr_test", "why-test")["id"])
        session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0, 4.0)})

        item = next(
            i for i in _ok(client.get(
                f"/api/v1/inventory/status?session_id={session_id}", headers=auth_headers,
            ))["items"] if i["sku"] == sku
        )

        assert item["lead_time_source"] == SOURCE_LEARNED
        assert item["lead_time_configured"] == 5
        assert item["lead_time_days"] == 12          # NOT the configured 5
        assert 11.5 <= item["lead_time_learned"] <= 12.5

        # Hand-checkable: demand 10/day, lead 12 -> 120 units of lead-time demand;
        # safety = z(0.95)=1.645 * sigma * sqrt(12); reorder point is their sum.
        #
        # The fixture's forecast points carry `upper` and no `q90`, and `upper`
        # is the TOP of a band — about a 90th percentile — not a sigma. The
        # 4.0 spread is therefore divided by z90 to recover one. Before that,
        # the caller received ~1.28 sigma and applied z(0.95) on top, so the
        # configured 95% service level was really being served at about 98%.
        from backend.inventory.service import _Q90_Z

        assert item["daily_demand"] == 10.0
        assert item["lead_time_demand"] == 120.0
        expected_safety = 1.645 * (4.0 / _Q90_Z) * math.sqrt(12)
        assert item["reorder_point"] == pytest.approx(120.0 + expected_safety, abs=0.05)

        # Coverage: 20 units / 10 per day = 2 days -> below 12*0.5 -> PEDIR_YA.
        assert item["coverage_days"] == 2.0
        assert item["signal"] == "PEDIR_YA"

        assert item["explanation_code"] == "inventory_explain_reorder"
        assert item["explanation_params"]["lead_time_days"] == 12
        assert item["explanation_params"]["lead_time_source"] == SOURCE_LEARNED
        assert item["explanation_params"]["current_stock"] == 20.0

    def test_without_receptions_the_configured_lead_time_is_used_and_labelled(
        self, client, auth_headers, test_tenant,
    ):
        from backend.db import session_store
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        sku = _sku()
        client.put(
            f"/api/v1/inventory/stock/{sku}",
            json={"current_stock": 20, "lead_time_days": 8, "moq": 1,
                  "supplier": f"Nuevo-{uuid.uuid4().hex[:6]}"},
            headers=auth_headers,
        )
        session_id = mark_completed(create_session(tid, "usr_test", "why-test-2")["id"])
        session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0, 0.0)})

        item = next(
            i for i in _ok(client.get(
                f"/api/v1/inventory/status?session_id={session_id}", headers=auth_headers,
            ))["items"] if i["sku"] == sku
        )
        assert item["lead_time_source"] == SOURCE_USER
        assert item["lead_time_days"] == 8
        assert item["lead_time_learned"] is None
        # spread 0 -> no safety stock -> reorder point is pure lead-time demand.
        assert item["reorder_point"] == 80.0
        assert item["explanation_params"]["lead_time_source"] == SOURCE_USER
        assert "you configured" in item["explanation"]

    def test_briefing_cart_lines_carry_the_same_why_fields(
        self, client, auth_headers, test_tenant,
    ):
        """The /hoy cart is built from morning-briefing risks — not /status."""
        from backend.db import session_store
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        sku = _sku()
        client.put(
            f"/api/v1/inventory/stock/{sku}",
            json={"current_stock": 5, "lead_time_days": 10, "moq": 1,
                  "unit_cost": 3.5, "sale_price": 5.9},
            headers=auth_headers,
        )
        session_id = mark_completed(create_session(tid, "usr_test", "briefing-why")["id"])
        session_store.set_forecasts(tid, session_id, {sku: _flat_forecast(10.0, 1.0)})

        data = _ok(client.get(
            f"/api/v1/inventory/morning-briefing?session_id={session_id}", headers=auth_headers,
        ))
        line = next(r for r in data["risks"] if r["sku"] == sku)
        for field in ("explanation", "reorder_point", "lead_time_source",
                      "daily_demand", "current_stock", "coverage_days", "unit_margin"):
            assert field in line, f"missing {field} in the cart line"
        assert line["explanation"]
        assert line["unit_margin"] == 2.40


# ── 2.10 — integration: margin data reaches the cart, gaps are visible ──────

class TestMargenEnCarrito:
    def test_margin_present_and_null_when_price_or_cost_missing(
        self, client, auth_headers, test_tenant,
    ):
        from backend.db import session_store
        from backend.sessions.service import create_session

        tid = test_tenant["id"]
        sku_full, sku_no_price, sku_no_cost = _sku(), _sku(), _sku()

        client.put(f"/api/v1/inventory/stock/{sku_full}",
                   json={"current_stock": 5, "lead_time_days": 10,
                         "unit_cost": 3.5, "sale_price": 5.9},
                   headers=auth_headers)
        client.put(f"/api/v1/inventory/stock/{sku_no_price}",
                   json={"current_stock": 5, "lead_time_days": 10, "unit_cost": 3.5},
                   headers=auth_headers)
        client.put(f"/api/v1/inventory/stock/{sku_no_cost}",
                   json={"current_stock": 5, "lead_time_days": 10, "sale_price": 5.9},
                   headers=auth_headers)

        session_id = mark_completed(create_session(tid, "usr_test", "margin-test")["id"])
        session_store.set_forecasts(tid, session_id, {
            s: _flat_forecast(10.0, 1.0) for s in (sku_full, sku_no_price, sku_no_cost)
        })

        items = {i["sku"]: i for i in _ok(client.get(
            f"/api/v1/inventory/status?session_id={session_id}", headers=auth_headers,
        ))["items"]}

        assert items[sku_full]["unit_margin"] == 2.40
        assert items[sku_full]["sale_price"] == 5.9
        # Missing data must be None so the cart can COUNT these as excluded
        # instead of quietly adding a 0-margin line to the total.
        assert items[sku_no_price]["unit_margin"] is None
        assert items[sku_no_cost]["unit_margin"] is None


# ── Permission pair on the mutating endpoint the cart's margin depends on ────

class TestPricingPermissionPair:
    def test_viewer_cannot_set_prices_and_db_is_unchanged(
        self, client, auth_headers, viewer_headers, test_tenant,
    ):
        tid = test_tenant["id"]
        sku = _sku()
        client.put(f"/api/v1/inventory/stock/{sku}",
                   json={"current_stock": 5, "lead_time_days": 10,
                         "unit_cost": 3.5, "sale_price": 5.9},
                   headers=auth_headers)

        resp = client.patch(f"/api/v1/inventory/stock/{sku}",
                            json={"sale_price": 99.0}, headers=viewer_headers)
        assert resp.status_code == 403

        row = query_one(
            "SELECT sale_price FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
            (tid, sku),
        )
        assert float(row["sale_price"]) == 5.9  # untouched
        assert calc_unit_margin(float(row["sale_price"]), 3.5) == 2.40

    def test_analyst_can_set_prices_and_margin_follows_in_the_db(
        self, client, analyst_headers, test_tenant,
    ):
        tid = test_tenant["id"]
        sku = _sku()
        client.put(f"/api/v1/inventory/stock/{sku}",
                   json={"current_stock": 5, "lead_time_days": 10,
                         "unit_cost": 3.5, "sale_price": 5.9},
                   headers=analyst_headers)

        resp = client.patch(f"/api/v1/inventory/stock/{sku}",
                            json={"sale_price": 7.0}, headers=analyst_headers)
        assert resp.status_code == 200, resp.text

        row = query_one(
            "SELECT sale_price, unit_cost FROM inventory_stock "
            "WHERE tenant_id = %s AND sku = %s",
            (tid, sku),
        )
        assert float(row["sale_price"]) == 7.0
        assert calc_unit_margin(
            float(row["sale_price"]), float(row["unit_cost"]),
        ) == 3.50
