"""A forecast adjustment or event counts on the days it covers, inside the SAME
window the order is sized for (the protection period P = L + R), and once.

Supply-chain audit 2026-12-13, Task 9. The demand over P used to be the
adjusted rate (blended over the lead time L only) times P: a +30 % adjustment on
6 days of a 15-day lead time added 106 units to a 22-day order while the
promotion itself sells 72 extra, and an event that falls in the review period
(after the lead time) counted for nothing. Now the demand over P is the sum of
the daily adjusted forecast over exactly the days of P.
"""
from __future__ import annotations

from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.inventory import forecast_adjustment_service as adj_svc
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session

TODAY = date(2026, 3, 2)


def _adj(start_off, end_off, pct, *, reason="promotion", ident="a1"):
    return {"id": ident, "pct": pct, "mode": "percent", "reason_code": reason,
            "created_by": "u", "start_date": TODAY + timedelta(days=start_off),
            "end_date": TODAY + timedelta(days=end_off)}


def _event(start_off, end_off, mult, ident="e1", name="Hot Sale"):
    return {"id": ident, "name": name, "multiplier": mult,
            "start_date": TODAY + timedelta(days=start_off),
            "end_date": TODAY + timedelta(days=end_off)}


def _extra_units(base: float, mult: float, window: float) -> float:
    """Units the factor adds over the window, for a flat `base` per day."""
    return base * window * (mult - 1.0)


# -- Pure: the arithmetic over the window -----------------------------------

@pytest.mark.offline
@pytest.mark.parametrize("window", [15, 22])
def test_plus_30_percent_on_6_days_adds_exactly_the_promotion_units(window):
    mult, applied = adj_svc.demand_multiplier([_adj(0, 5, 30)], TODAY, window)
    assert _extra_units(40, mult, window) == pytest.approx(72.0)
    assert applied[0]["overlap_days"] == 6 and applied[0]["window_days"] == window


@pytest.mark.offline
def test_an_adjustment_outside_the_window_adds_nothing():
    mult, applied = adj_svc.demand_multiplier([_adj(30, 35, 30)], TODAY, 22)
    assert mult == 1.0 and applied == []


@pytest.mark.offline
def test_an_event_outside_the_window_adds_nothing():
    mult, applied = adj_svc.stack_with_events(
        [], TODAY, 22, 1.0, [], {}, [])
    assert mult == 1.0 and applied == []
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, 22, [_event(25, 30, 2.0)], {})
    assert ev_mult == 1.0 and ev_applied == [] and daily == {}


@pytest.mark.offline
def test_an_event_counts_on_its_own_days_inside_the_window():
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, 22, [_event(16, 20, 2.0)], {})
    assert _extra_units(40, ev_mult, 22) == pytest.approx(40 * 5 * 1.0)
    assert len(ev_applied) == 1 and sorted(daily) == [TODAY + timedelta(days=i) for i in range(16, 21)]


@pytest.mark.offline
def test_the_same_day_counts_once_the_larger_factor_wins_day_by_day():
    """Event x2.0 on days 0-9, a +50 % promotion adjustment on days 5-14.
    Day by day: days 0-9 take 2.0 (the larger), days 10-14 take 1.5 -> extra
    10 + 2.5 = 12.5 rate-days. The blended-factor shortcut gave 10."""
    window = 15
    events = [_event(0, 9, 2.0)]
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, window, events, {})
    mult, applied = adj_svc.stack_with_events(
        [_adj(5, 14, 50)], TODAY, window, ev_mult, ev_applied, daily, events)
    assert _extra_units(1.0, mult, window) == pytest.approx(12.5)
    (entry,) = applied
    assert entry["overlaps_event"] == "Hot Sale"
    # They share days 5-9, where the event's x2.0 is the larger; days 10-14 carry
    # the adjustment alone (no event), so they are not an overlap.
    assert entry["counted"] is False
    assert entry["days_counted"] == 0 and entry["days_overlapping_event"] == 5


@pytest.mark.offline
def test_a_adjustment_and_event_on_the_same_days_apply_once():
    window = 22
    events = [_event(0, 5, 1.3)]
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, window, events, {})
    mult, applied = adj_svc.stack_with_events(
        [_adj(0, 5, 50)], TODAY, window, ev_mult, ev_applied, daily, events)
    assert _extra_units(40, mult, window) == pytest.approx(40 * 6 * 0.5)   # not 1.3 * 1.5
    assert applied[0]["counted"] is True


@pytest.mark.offline
def test_another_reason_compounds_on_the_same_day():
    window = 22
    events = [_event(0, 5, 1.3)]
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, window, events, {})
    mult, applied = adj_svc.stack_with_events(
        [_adj(0, 5, 50, reason="new_customer")], TODAY, window, ev_mult, ev_applied, daily, events)
    assert _extra_units(40, mult, window) == pytest.approx(40 * 6 * (1.3 * 1.5 - 1))
    assert "overlaps_event" not in applied[0]


@pytest.mark.offline
def test_an_event_that_lost_every_day_is_not_named_as_the_overlap():
    """Two declared events on the same days: the larger (Hot Sale x2.0) governs
    every day and the smaller (Feria x1.3) is superseded. A promotion
    adjustment on those days overlaps the event that applied, not the one
    that applied nowhere (Wave A polish, Task 9 minor)."""
    window = 22
    events = [_event(0, 5, 1.3, ident="e1", name="Feria"),
              _event(0, 5, 2.0, ident="e2", name="Hot Sale")]
    ev_mult, ev_applied, daily = inv_svc._event_demand_multiplier_daily(
        {"sku": "S"}, TODAY, window, events, {})
    assert {e["event_name"]: e["superseded_by"] for e in ev_applied} == {
        "Feria": "Hot Sale", "Hot Sale": None}
    mult, applied = adj_svc.stack_with_events(
        [_adj(0, 5, 50)], TODAY, window, ev_mult, ev_applied, daily, events)
    assert applied[0]["overlaps_event"] == "Hot Sale"
    # Hot Sale's x2.0 is larger than +50 % on every shared day.
    assert _extra_units(40, mult, window) == pytest.approx(40 * 6 * 1.0)


# -- Through the recommendation: R > 0 ---------------------------------------

def _flat_session(test_tenant, sku, per_day=40.0, lead_time=15, stock=500.0):
    tid = test_tenant["id"]
    sid = create_session(tid, "usr_test", f"win-{uuid4().hex[:6]}")["id"]
    inv_svc.upsert_stock(tid, sku, {"current_stock": stock, "lead_time_days": lead_time, "moq": 1.0})
    start = date.today()
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": (start + timedelta(days=i)).isoformat(), "value": per_day} for i in range(60)]}}})
    return sid


def _row(test_tenant, sid, sku):
    return {i["sku"]: i for i in inv_svc.get_inventory_status(test_tenant["id"], sid)}[sku]


@pytest.fixture
def weekly_review(monkeypatch):
    monkeypatch.setattr(inv_svc, "DEFAULT_REVIEW_PERIOD_DAYS", 7)
    monkeypatch.setattr(inv_svc, "DEFAULT_LEAD_TIME_CV", 0.0)


class TestThroughTheRecommendation:
    """Flat 40/day, L = 15, R = 7 (P = 22), stock 500."""

    def test_the_adjustment_adds_only_its_own_units_over_p(self, test_tenant, weekly_review):
        sku = f"WIN-{uuid4().hex[:6]}"
        sid = _flat_session(test_tenant, sku)
        today = date.today()
        base = _row(test_tenant, sid, sku)
        assert base["lead_time_demand"] == pytest.approx(880.0)
        adj_svc.create(test_tenant["id"], sid, "u1", sku=sku, start_date=today,
                       end_date=today + timedelta(days=5), mode="percent", value=30,
                       reason_code="promotion")
        row = _row(test_tenant, sid, sku)
        assert row["lead_time_demand"] == pytest.approx(880.0 + 72.0)
        exp = row["calc_explanation"]
        assert exp["protection_interval_days"] == 22
        assert exp["base_demand_over_protection"] == pytest.approx(880.0)
        assert exp["adjustment_units"] == pytest.approx(72.0)
        assert exp["event_units"] == pytest.approx(0.0)

    def test_an_event_in_the_review_period_counts_and_one_past_p_does_not(
            self, test_tenant, weekly_review):
        sku = f"WIN-{uuid4().hex[:6]}"
        sid = _flat_session(test_tenant, sku)
        today = date.today()
        inv_svc.create_event(test_tenant["id"], {
            "name": "In review", "start_date": today + timedelta(days=16),
            "end_date": today + timedelta(days=20), "multiplier": 2.0})
        inv_svc.create_event(test_tenant["id"], {
            "name": "After P", "start_date": today + timedelta(days=22),
            "end_date": today + timedelta(days=28), "multiplier": 3.0})
        exp = _row(test_tenant, sid, sku)["calc_explanation"]
        assert exp["event_units"] == pytest.approx(40 * 5 * 1.0)
        assert [e["event_name"] for e in exp["events_applied"]] == ["In review"]

    def test_event_and_promotion_on_the_same_days_apply_once(self, test_tenant, weekly_review):
        sku = f"WIN-{uuid4().hex[:6]}"
        sid = _flat_session(test_tenant, sku)
        today = date.today()
        inv_svc.create_event(test_tenant["id"], {
            "name": "Hot Sale", "start_date": today, "end_date": today + timedelta(days=5),
            "multiplier": 1.3})
        adj_svc.create(test_tenant["id"], sid, "u1", sku=sku, start_date=today,
                       end_date=today + timedelta(days=5), mode="percent", value=50,
                       reason_code="promotion")
        row = _row(test_tenant, sid, sku)
        assert row["lead_time_demand"] == pytest.approx(880.0 + 40 * 6 * 0.5)
        exp = row["calc_explanation"]
        assert exp["event_units"] + exp["adjustment_units"] == pytest.approx(120.0)
