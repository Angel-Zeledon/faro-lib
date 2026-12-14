"""
A SKU whose next order lands past the optimizer's horizon gets the Panel's
quantity (math audit 2026-10-01, O1 — owner's decision "igual que el Panel").

Fix round 1 of the Wave A polish (controller ruling): the MILP horizon is first
EXTENDED to the farthest reach (lead time + review period) of the cart, capped
by the forecast's length and the engine's variable budget; only a SKU that still
cannot fit is sized like the Panel. The "equals the Panel" tests below therefore
give the SKU a forecast SHORTER than its reach (`steps=14`), which is the case
that still ends on the Panel; TestTheHorizonIsExtended pins the MILP side.

Before: with the defaults (15-day lead time, 14-day horizon) every SKU nobody
had configured was planned at 0 by the MILP — every arrival bucket was gated —
while /compras showed a real number for the same SKU from the semáforo.

Now such a SKU leaves the MILP and the optimizer reports exactly what
`get_inventory_status` (the Panel / morning briefing) recommends: demand ×
(lead time + review period) + safety stock − (on hand + on order), with its
MOQ floor and signal gate. Every SKU whose horizon reaches its next order is
optimized exactly as before.

Each "equals the Panel" test calls BOTH paths and compares them, so a change
to either side that makes them disagree goes red here.
"""

from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute
from backend.inventory import optimizer_service as opt_svc
from backend.inventory import service as inv_svc
from tests.fixtures.planning_sessions import completed


@pytest.fixture
def test_session(test_session):
    """A finished run: the planning endpoints refuse a DRAFT session (409
    planning_session_not_usable, reason not_completed)."""
    return completed(test_session)


def _sku():
    return f"O1-{uuid4().hex[:8]}"


def _forecast(tid, sid, skus, *, per_period=10.0, steps=30):
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": f"2026-01-{(i % 28) + 1:02d}", "value": per_period,
         "lower": per_period, "upper": per_period}
        for i in range(steps)]}} for sku in skus})


def _plan(tid, sid, horizon_days=14, period="daily"):
    stock_rows = inv_svc.list_stock(tid)
    planning = opt_svc.resolve_planning_inputs(tid, stock_rows)
    inp = opt_svc.build_optimization_input(
        tid, sid, horizon_days, stock_rows=stock_rows, period=period, planning=planning)
    result = opt_svc.solve(inp)
    return inp, result, opt_svc.serialize_optimization_result(
        inp, result, stock_rows, horizon_days=horizon_days, planning=planning)


def _panel_qty(tid, sid, sku, period="daily"):
    rows = inv_svc.get_inventory_status(tid, sid, 0.95, period)
    return next(r for r in rows if r["sku"] == sku)["recommended_qty"]


def _qty(out, sku):
    return sum(o["qty"] for o in out["orders"] if o["sku"] == sku)


def _stock(tid, sku, **fields):
    inv_svc.upsert_stock(tid, sku, {"unit_cost": 10.0, "moq": 1,
                                    "warehouse": "principal", **fields})


class TestEffectiveHorizonRule:

    @pytest.mark.parametrize("horizon,lead,review,expected", [
        (14, 15, 0, 16),   # the audit's case: past the horizon
        (14, 14, 0, 15),   # lead == horizon also admitted no arrival
        (14, 13, 0, 14),   # horizon reaches it: MILP as before
        (14, 10, 0, 14),
        (14, 10, 7, 17),   # a declared cadence the horizon does not reach
        (30, 10, 7, 30),
    ])
    def test_rule(self, horizon, lead, review, expected):
        assert opt_svc.effective_horizon_buckets(horizon, lead, review) == expected


class TestEqualsThePanel:

    def test_the_audit_case(self, test_tenant, test_session):
        """10/day, lead time 15, horizon 14, nothing on hand: the MILP planned 0.

        No supplier, so no cadence is declared or learned: the semáforo plans
        on the assumed weekly review (DEFAULT_REVIEW_PERIOD_DAYS = 7, since
        2026-12-07), and the line protects lead time + review = 15 + 7 = 22
        days — the Panel's own protection interval."""
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku], steps=14)   # shorter than its reach of 22

        inp, result, out = _plan(tid, sid, 14)
        panel = _panel_qty(tid, sid, sku)
        assert panel >= 150, "the Panel covers at least the 15 days of lead time"
        assert _qty(out, sku) == panel
        assert sku not in inp.skus, "the MILP must not plan it a second time"
        line = next(o for o in out["orders"] if o["sku"] == sku)
        assert line["sized_like_panel"] is True
        assert line["effective_horizon_days"] == 22   # 15 lead + 7 assumed cadence
        assert out["extended_lines"] == 1
        assert result.status == "optimal", "no SKU left for the solver is not a fallback"

    def test_with_stock_on_order_and_a_review_period(
        self, test_tenant, test_session, monkeypatch,
    ):
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        supplier = f"Weekly-{uuid4().hex[:6]}"
        execute("INSERT INTO suppliers (tenant_id, name, review_period_days) "
                "VALUES (%s, %s, 7)", (tid, supplier))
        _stock(tid, sku, current_stock=60, lead_time_days=15, supplier=supplier)
        _forecast(tid, sid, [sku], steps=14)
        monkeypatch.setattr(inv_svc, "get_incoming_qty",
                            lambda _tid: {(sku, "principal"): 40.0})
        monkeypatch.setattr(inv_svc, "incoming_split", lambda _tid: ([
            {"sku": sku, "warehouse": "principal", "qty": 40.0, "kind": "po",
             "reference": "OC-TEST", "source_id": "x"}], []))

        _inp, _r, out = _plan(tid, sid, 14)
        panel = _panel_qty(tid, sid, sku)
        assert panel > 0
        assert _qty(out, sku) == panel
        line = next(o for o in out["orders"] if o["sku"] == sku)
        assert line["effective_horizon_days"] == 22   # 15 + 7

        # The on-order units are netted on both sides: without them both grow
        # by exactly the same 40.
        monkeypatch.setattr(inv_svc, "get_incoming_qty", lambda _tid: {})
        monkeypatch.setattr(inv_svc, "incoming_split", lambda _tid: ([], []))
        _inp, _r, out2 = _plan(tid, sid, 14)
        assert _qty(out2, sku) == _panel_qty(tid, sid, sku) == panel + 40

    def test_a_sku_the_panel_says_not_to_order_gets_no_line(self, test_tenant, test_session):
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=5000, lead_time_days=15)
        _forecast(tid, sid, [sku], steps=14)
        _inp, _r, out = _plan(tid, sid, 14)
        assert _panel_qty(tid, sid, sku) == 0
        assert _qty(out, sku) == 0
        assert all(o["sku"] != sku for o in out["orders"])

    def test_weekly_tenant(self, test_tenant, test_session):
        """Weekly: horizon 14 days = 2 buckets, lead 15 days = 3 buckets, plus
        the assumed review (1 bucket): reach 4, past a 2-bucket forecast."""
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku], per_period=70.0, steps=2)

        _inp, _r, out = _plan(tid, sid, 14, period="weekly")
        panel = _panel_qty(tid, sid, sku, period="weekly")
        assert panel > 0
        assert _qty(out, sku) == panel

    def test_the_cash_check_prices_the_same_line(
        self, client, auth_headers, test_tenant, test_session,
    ):
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku], steps=14)
        resp = client.post("/api/v1/inventory/cash-calendar/fit",
                           params={"session_id": sid, "horizon_days": 14},
                           json={"budget": 1_000_000}, headers=auth_headers)
        assert resp.status_code == 200, resp.text
        line = next(x for x in resp.json()["data"]["lines"] if x["sku"] == sku)
        assert line["amount"] == pytest.approx(_panel_qty(tid, sid, sku) * 10.0)


@pytest.mark.usefixtures("no_review_period")
class TestWhatTheHorizonReachesIsUnchanged:
    """The audit's control, worked before the assumed weekly cadence existed:
    with no review period, lead 10 + 1 bucket = 11 <= 14 and the MILP plans
    it. Under the assumed cadence the same SKU needs 10 + 7 = 17 > 14 and is
    sized like the Panel instead — pinned in TestNeverDroppedSilently."""

    def test_golden_lead_10_horizon_14(self, test_tenant, test_session):
        """The audit's own control: lead 10, horizon 14 ordered 40 (buckets
        11-14). Same plan, by the MILP — plus, since fix round 2, the Panel's
        safety stock held from the first bucket an order can land in.

        By hand: lower = upper = value, so sigma_d = 0; the assumed lead-time
        spread is sigma_L = 0.2 x 10 = 2 days; P = L = 10 (no review period
        here). SS = 1.645 x sqrt(10 x 0 + 10^2 x 2^2) = 1.645 x 20 = 32.9,
        held in whole units, 33. Nothing on hand, arrivals from bucket 11:
        4 x 10 + 33 = 73."""
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=10)
        _forecast(tid, sid, [sku])

        inp, _r, out = _plan(tid, sid, 14)
        assert inp.skus == [sku]
        assert inp.horizon == 14
        assert _qty(out, sku) == 73
        assert out["orders"][0]["sized_like_panel"] is False
        assert out["orders"][0]["safety_stock"] == 32.9
        # Buckets 1-10 end at 0, 32.9 under the floor: no order can land yet.
        assert out["orders"][0]["safety_stock_met"] is False
        assert out["orders"][0]["safety_stock_shortfall"] == 32.9
        assert out["extended_lines"] == 0

    def test_a_milp_sku_is_planned_the_same_beside_a_panel_sku(
        self, test_tenant, test_session,
    ):
        tid, sid = test_tenant["id"], test_session["id"]
        short, long_ = _sku(), _sku()
        _stock(tid, short, current_stock=0, lead_time_days=10)
        _forecast(tid, sid, [short])
        _inp, _r, alone = _plan(tid, sid, 14)

        _stock(tid, long_, current_stock=0, lead_time_days=20)
        _forecast(tid, sid, [short])
        # long_ reaches 21 buckets; its forecast holds 14, so it cannot extend
        # the horizon and stays on the Panel.
        session_store.set_forecasts(tid, sid, {
            **session_store.get_forecasts(tid, sid),
            long_: {"lightgbm": {"forecast": [
                {"date": f"2026-01-{i + 1:02d}", "value": 10.0, "lower": 10.0, "upper": 10.0}
                for i in range(14)]}}})
        inp, _r, together = _plan(tid, sid, 14)

        assert inp.skus == [short]
        # 73: see test_golden_lead_10_horizon_14.
        assert _qty(together, short) == _qty(alone, short) == 73
        assert _qty(together, long_) == _panel_qty(tid, sid, long_)


class TestNeverDroppedSilently:
    """Owner ruling (Wave A polish): a SKU whose lead time + review period
    passes the horizon is never silently left out of the plan. The horizon is
    extended when the forecast reaches that far; when it does not, the SKU is
    sized like the Panel and the line says so."""

    def test_a_sku_whose_reach_passes_the_forecast_gets_the_flagged_panel_line(
        self, test_tenant, test_session,
    ):
        # 10/day, lead 10, no supplier -> assumed review 7: reach 17, past a
        # 14-step forecast.
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=10)
        _forecast(tid, sid, [sku], steps=14)

        inp, _r, out = _plan(tid, sid, 14)
        assert sku not in inp.skus
        line = next(o for o in out["orders"] if o["sku"] == sku)
        assert line["sized_like_panel"] is True
        assert line["effective_horizon_days"] == 17   # 10 lead + 7 assumed cadence
        # The Panel's quantity, by hand: lower = upper = value, so the demand
        # term of the cushion is 0; the assumed spread sigma_L = 0.2 x 10 = 2
        # days gives z x d x sigma_L = 1.645 x 10 x 2 = 32.9. Need over the
        # protection interval 10 x 17 = 170, nothing on hand:
        # 170 + 32.9 = 202.9 -> 203 whole units.
        panel = _panel_qty(tid, sid, sku)
        assert panel == 203
        assert line["qty"] == panel
        assert out["extended_lines"] == 1

    def test_a_short_lead_sku_still_goes_to_the_milp(self, test_tenant, test_session):
        # lead 5 + assumed review 7 = 12 <= 14: the horizon reaches it.
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=5)
        _forecast(tid, sid, [sku])
        inp, _r, out = _plan(tid, sid, 14)
        assert inp.skus == [sku]
        assert _qty(out, sku) > 0
        assert out["extended_lines"] == 0


class TestTheEndpointSaysWhichLinesAreThePanels:

    def test_optimize(self, client, auth_headers, test_tenant, test_session):
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku], steps=14)
        resp = client.get("/api/v1/inventory/optimize",
                          params={"session_id": sid, "horizon_days": 14},
                          headers=auth_headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["status"] == "optimal"
        line = next(o for o in data["orders"] if o["sku"] == sku)
        assert line["qty"] == _panel_qty(tid, sid, sku)
        assert line["sized_like_panel"] is True
        assert data["extended_lines"] == 1


class TestTheHorizonIsExtended:
    """Fix round 1 ruling: the MILP horizon is max(requested, the farthest
    reach that fits the forecast and the variable budget)."""

    def test_lead_15_and_the_assumed_cadence_is_solved_by_the_milp(
        self, test_tenant, test_session,
    ):
        # Lead 15 + assumed review 7 = 22 buckets; the forecast holds 30.
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku])

        inp, result, out = _plan(tid, sid, 14)
        assert inp.skus == [sku] and inp.horizon == 22
        assert result.status == "optimal"
        line = next(o for o in out["orders"] if o["sku"] == sku)
        assert line["sized_like_panel"] is False
        # Arrivals are admitted from bucket 16 (t > lead time): buckets 16-22,
        # 7 x 10 = 70 units, nothing on hand — plus the Panel's safety stock
        # (fix round 2): sigma_d = 0, sigma_L = 0.2 x 15 = 3 days, so
        # SS = 1.645 x 10 x 3 = 49.35, held in whole units, 50. 70 + 50 = 120.
        assert line["qty"] == 120
        assert line["safety_stock"] == 49.35
        assert out["horizon_days"] == 14
        assert out["effective_horizon_days"] == 22
        assert out["extended_lines"] == 0

    def test_the_endpoint_reports_the_effective_horizon(
        self, client, auth_headers, test_tenant, test_session,
    ):
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku])
        resp = client.get("/api/v1/inventory/optimize",
                          params={"session_id": sid, "horizon_days": 14},
                          headers=auth_headers)
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["horizon_days"] == 14 and data["effective_horizon_days"] == 22
        assert next(o for o in data["orders"] if o["sku"] == sku)["sized_like_panel"] is False

    def test_the_variable_budget_is_respected(self, test_tenant, test_session, monkeypatch):
        """One SKU, one warehouse: 4 variables per bucket (order, inv, short,
        and `below`, the safety-stock floor of fix round 2). 14 buckets = 56
        fit a budget of 60; 22 buckets = 88 do not, so the horizon stays 14
        and the SKU is sized like the Panel."""
        from forecasting_core.business import optimizer as engine
        monkeypatch.setattr(engine, "MAX_VARS_BEFORE_FALLBACK", 60)
        tid, sid, sku = test_tenant["id"], test_session["id"], _sku()
        _stock(tid, sku, current_stock=0, lead_time_days=15)
        _forecast(tid, sid, [sku])
        inp, _r, out = _plan(tid, sid, 14)
        assert inp.horizon == 14 and sku not in inp.skus
        line = next(o for o in out["orders"] if o["sku"] == sku)
        assert line["sized_like_panel"] is True
        assert out["effective_horizon_days"] == 14
