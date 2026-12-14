"""Usable stock: on-hand minus what expires before it can be sold
(supply-chain program, task 8). The FEFO arithmetic itself is pinned in
backend/tests/test_shelf_life.py; these pin the two pieces the semáforo now
reads BEFORE it judges a product."""
from datetime import date, timedelta

from forecasting_core.policy.shelf_life import (
    assess, cap_to_shelf_life, expiry_assessment, usable_on_hand)

TODAY = date(2026, 12, 13)


def _lot(qty, days):
    return {"id": "L", "lot_code": "L", "quantity": qty,
            "expiry_date": TODAY + timedelta(days=days)}


def test_250_expiring_in_5_days_at_10_a_day_leaves_100_usable_of_300():
    at_risk, expiry = expiry_assessment([_lot(250, 5)], 300.0, 10.0, 2.0, TODAY)
    # 50 of the lot sell in 5 days, 200 are lost; the other 50 carry no expiry.
    assert at_risk == 200.0
    assert usable_on_hand(300.0, at_risk) == 100.0
    assert expiry["at_risk_units"] == 200.0 and expiry["value_at_risk"] == 400.0
    assert expiry["days_to_next_expiry"] == 5 and expiry["demand_known"] is True


def test_no_lots_means_nothing_at_risk_and_no_summary():
    assert expiry_assessment([], 300.0, 10.0, None, TODAY) == (0.0, None)


def test_without_demand_only_expired_lots_are_at_risk():
    at_risk, expiry = expiry_assessment([_lot(40, -1), _lot(60, 3)], 100.0, None, None, TODAY)
    assert at_risk == 40.0 and expiry["demand_known"] is False


def test_usable_never_goes_below_zero():
    assert usable_on_hand(50.0, 80.0) == 0.0


def test_assess_is_the_two_pieces_composed():
    lots = [_lot(100, 5)]
    at_risk, expiry = expiry_assessment(lots, 100.0, 10.0, 2.0, TODAY)
    capped, note = cap_to_shelf_life(30, 10.0, usable_on_hand(100.0, at_risk), 500.0, 1)
    assert assess(30, lots, 100.0, 10.0, 0.0, 2.0, 500.0, 1, TODAY) == (capped, note, expiry)
    assert capped == 250.0
