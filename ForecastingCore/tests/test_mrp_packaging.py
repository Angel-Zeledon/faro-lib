"""D1-07: returnable packaging, artwork run-out, subcontract dates (hand-derived values)."""
from datetime import date

import pytest

from forecasting_core.mrp.packaging import (
    artwork_runout,
    learn_return_rate,
    moq_vs_obsolescence,
    returnable_buy_qty,
)
from forecasting_core.mrp.subcontract import components_ship_by, subcontract_dates


def test_learn_return_rate():
    # lag 1: returned[1..3] = 900+940+920 = 2760 ; shipped[0..2] = 3000 -> 0.92
    assert learn_return_rate([1000] * 4, [0, 900, 940, 920], lag_periods=1) == pytest.approx(0.92, abs=1e-9)


def test_learn_return_rate_lag_two():
    # lag 2: returned[2..3] = 940+920 = 1860 ; shipped[0..1] = 2000 -> 0.93
    assert learn_return_rate([1000] * 4, [0, 900, 940, 920], lag_periods=2) == pytest.approx(0.93, abs=1e-9)


def test_returnable_buy():
    # 10,000 * 0.08 = 800 new + 10,000 * 0.92 * 0.02 = 184 replacement of lost returns -> 984
    assert returnable_buy_qty(10_000, return_rate=0.92, loss_rate=0.02) == pytest.approx(984.0, abs=1e-6)
    assert returnable_buy_qty(10_000, return_rate=1.0, loss_rate=0.0) == pytest.approx(0.0, abs=1e-9)


def test_artwork_runout():
    # usage until change 400*60 = 24,000 ; stock 50,000 ; usable 24,000 ; obsolete 26,000 ; value 26,000*0.05 = 1,300
    r = artwork_runout(on_hand=20_000, open_po_qty=30_000, daily_usage=400, days_to_change=60, unit_cost=0.05)
    assert r.usable_before_change == pytest.approx(24_000.0, abs=1e-6)
    assert r.obsolete_qty == pytest.approx(26_000.0, abs=1e-6)
    assert r.obsolete_value == pytest.approx(1_300.0, abs=1e-6)
    assert r.excess_open_po_qty == pytest.approx(26_000.0, abs=1e-6)


def test_artwork_runout_stock_covers_less_than_usage():
    # stock 5,000 < usage 24,000 -> everything usable, nothing obsolete.
    r = artwork_runout(on_hand=5_000, open_po_qty=0, daily_usage=400, days_to_change=60, unit_cost=0.05)
    assert r.usable_before_change == pytest.approx(5_000.0, abs=1e-6)
    assert r.obsolete_qty == 0.0 and r.excess_open_po_qty == 0.0


def test_moq_obsolescence():
    # MOQ 50,000 - need 24,000 = 26,000 excess * 0.05 = 1,300
    m = moq_vs_obsolescence(moq=50_000, need_until_change=24_000, unit_cost=0.05)
    assert m.excess_qty == pytest.approx(26_000.0, abs=1e-6)
    assert m.obsolescence_value == pytest.approx(1_300.0, abs=1e-6)
    assert moq_vs_obsolescence(moq=1_000, need_until_change=24_000, unit_cost=0.05).excess_qty == 0.0


def test_subcontract_dates():
    d = subcontract_dates(send_date=date(2027, 3, 1), subcontract_lead_days=10, transit_to_days=2)
    assert d.components_arrive == date(2027, 3, 3)
    assert d.receipt_due == date(2027, 3, 11)
    # need 03-20, LT 10 -> components leave 03-10
    assert components_ship_by(fg_need_date=date(2027, 3, 20), subcontract_lead_days=10) == date(2027, 3, 10)
    # lead is door-to-door (includes transit): round trip with subcontract_dates
    ship = components_ship_by(fg_need_date=date(2027, 3, 20), subcontract_lead_days=10)
    assert subcontract_dates(send_date=ship, subcontract_lead_days=10, transit_to_days=2).receipt_due == date(2027, 3, 20)


def test_empty_series_raises_value_error():
    with pytest.raises(ValueError):
        learn_return_rate([], [])
    with pytest.raises(ValueError):
        learn_return_rate([100], [50], lag_periods=1)  # nothing at t >= lag with a shipped[t-lag]
    with pytest.raises(ValueError):
        learn_return_rate([100, 100], [50])  # length mismatch


def test_artwork_runout_rejects_negative_inputs():
    base = dict(on_hand=1, open_po_qty=1, daily_usage=1, days_to_change=1, unit_cost=1)
    for k in base:
        with pytest.raises(ValueError):
            artwork_runout(**{**base, k: -1})


def test_subcontract_rejects_negative_lead_or_transit():
    with pytest.raises(ValueError):
        subcontract_dates(send_date=date(2027, 3, 1), subcontract_lead_days=-1)
    with pytest.raises(ValueError):
        subcontract_dates(send_date=date(2027, 3, 1), subcontract_lead_days=1, transit_to_days=-1)
    with pytest.raises(ValueError):
        components_ship_by(fg_need_date=date(2027, 3, 20), subcontract_lead_days=-1)


def test_components_ship_by_has_no_transit_parameter():
    with pytest.raises(TypeError):
        components_ship_by(fg_need_date=date(2027, 3, 20), subcontract_lead_days=10, transit_to_days=2)
