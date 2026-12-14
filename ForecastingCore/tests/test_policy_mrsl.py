"""Hand-derived tests for minimum remaining shelf life (C16). Today is 2026-12-14."""
from datetime import date, timedelta

import pytest

from forecasting_core.policy.mrsl import (
    Lot, allocatable_by_customer, mrsl_days_for, purchase_cap_mrsl, receipt_acceptable,
    sellable_units,
)

TODAY = date(2026, 12, 14)


def _in(days):
    return TODAY + timedelta(days=days)


def test_mrsl_days_for():
    assert mrsl_days_for(None, 0.6, 75) == 45          # 0.6*75 = 45
    assert mrsl_days_for(30, 0.6, 75) == 45            # stricter of 30 and 45
    assert mrsl_days_for(60, 0.6, 75) == 60            # stricter of 60 and 45
    assert mrsl_days_for(30, None, None) == 30
    assert mrsl_days_for(None, None, None) is None
    assert mrsl_days_for(None, 0.6, None) is None
    # 0.07*100 = 7.000000000000001 must not ceil to 8
    assert mrsl_days_for(None, 0.07, 100) == 7


def test_allocatable_by_customer():
    lots = [Lot(100, _in(30)), Lot(50, _in(60))]
    # SUPER-A needs >= 45 days: only the 60-day lot -> 50 ; TIENDA-B >= 15: both -> 150
    assert allocatable_by_customer(lots, TODAY, {"SUPER-A": 45, "TIENDA-B": 15}) == {
        "SUPER-A": 50, "TIENDA-B": 150}


def test_boundary_is_inclusive():
    assert sellable_units([Lot(10, _in(45))], TODAY, 45) == 10
    assert sellable_units([Lot(10, _in(44))], TODAY, 45) == 0


def test_no_expiry_lot_sellable_for_all():
    assert sellable_units([Lot(40, None)], TODAY, 90) == 40


@pytest.mark.parametrize("status", ["quarantine", "blocked", "recalled"])
def test_blocked_lot_never_sellable(status):
    assert sellable_units([Lot(40, _in(100), status)], TODAY, None) == 0


def test_expired_lot_never_sellable():
    # expiry 12-13, today 12-14, mrsl None -> 0
    assert sellable_units([Lot(40, date(2026, 12, 13))], TODAY, None) == 0
    assert sellable_units([Lot(40, TODAY)], TODAY, None) == 40  # expires today: not before today


def test_mrsl_none_counts_all_released_unexpired():
    lots = [Lot(10, _in(1)), Lot(20, None), Lot(5, _in(-1)), Lot(7, _in(5), "blocked")]
    assert sellable_units(lots, TODAY, None) == 30


def test_purchase_cap():
    # arrives with 70 days left, MRSL 45 -> 25 sellable days * 10/day = 250
    assert purchase_cap_mrsl(70, 45, 10) == pytest.approx(250)
    assert purchase_cap_mrsl(40, 45, 10) == 0


def test_negative_inputs_rejected():
    with pytest.raises(ValueError):
        sellable_units([Lot(-1, _in(10))], TODAY, None)
    with pytest.raises(ValueError):
        purchase_cap_mrsl(70, 45, -1)
    assert purchase_cap_mrsl(70, 45, 0) == 0


def test_receipt_acceptable():
    assert receipt_acceptable(100, 120) is False   # remaining 100 vs MRSL 120
    assert receipt_acceptable(130, 120) is True    # remaining 130 vs MRSL 120
    assert receipt_acceptable(120, 120) is True
    assert receipt_acceptable(5, None) is True
