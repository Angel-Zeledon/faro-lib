"""D1-08: shelf-life windows, raw-material expiry risk, campaign cycles (hand-derived values)."""
from datetime import date

import pytest

from forecasting_core.mrp.campaigns import FamilyRun, merge_into_cycle, sequence_runs
from forecasting_core.mrp.shelf import RmLot, produce_no_earlier_than, rm_expiry_risk


def test_produce_no_earlier_than():
    # window = 120 - 45 = 75 days ; 2027-03-31 minus 75 d = 2027-01-15 (31-day Jan: 03-31 -> 01-15)
    assert produce_no_earlier_than(date(2027, 3, 31), shelf_life_days=120, mrsl_days=45) == date(2027, 1, 15)
    with pytest.raises(ValueError, match="mrsl_exceeds_shelf_life"):
        produce_no_earlier_than(date(2027, 3, 31), shelf_life_days=120, mrsl_days=120)


def test_rm_expiry_risk():
    # FEFO: 02-01 takes 300 from lot0 (200 left). Lot0 expires 02-10, so 02-15 and 03-01 come from lot1.
    # at risk 200 ; consumption after expiry 300 + 300 = 600 ; pull forward min(200, 600) = 200.
    # Lot1 (expires 05-01, after the last consumption) is outside the horizon and not reported.
    lots = [RmLot(500, date(2027, 2, 10)), RmLot(800, date(2027, 5, 1))]
    cons = {date(2027, 2, 1): 300, date(2027, 2, 15): 300, date(2027, 3, 1): 300}
    risks = rm_expiry_risk(lots, cons)
    assert len(risks) == 1
    r = risks[0]
    assert (r.lot_index, r.expiry) == (0, date(2027, 2, 10))
    assert r.qty_at_risk == pytest.approx(200.0, abs=1e-6)
    assert r.pull_forward_qty == pytest.approx(200.0, abs=1e-6)


def test_lot_is_usable_through_its_expiry_date():
    # Consumption exactly on the expiry day still draws from the lot (day <= expiry): nothing at risk.
    lots = [RmLot(300, date(2027, 2, 10)), RmLot(800, date(2027, 5, 1))]
    cons = {date(2027, 2, 10): 300, date(2027, 3, 1): 100}
    assert rm_expiry_risk(lots, cons) == []


def test_pull_forward_capped_by_later_consumption():
    # lot0 500 expires 02-10, nothing used before; only 150 consumed after -> at risk 500, pull forward 150.
    lots = [RmLot(500, date(2027, 2, 10)), RmLot(800, date(2027, 5, 1))]
    r = rm_expiry_risk(lots, {date(2027, 3, 1): 150})[0]
    assert r.qty_at_risk == pytest.approx(500.0, abs=1e-6)
    assert r.pull_forward_qty == pytest.approx(150.0, abs=1e-6)


REQ = {
    date(2027, 1, 10): 800,
    date(2027, 1, 20): 600,
    date(2027, 1, 30): 700,
    date(2027, 2, 2): 300,
}


def test_merge_into_cycle():
    # slots 01-04, 01-18, 02-01, 02-15, 03-01. Windows: s1 800 ; s2 600+700 = 1300 ; s3 300.
    # s1: need 800 > carry 0 -> run max(800, 2000) = 2000, carry 1200.
    # s2: need 1300 > 1200 -> net 100 raised to min run 2000, carry 1200 + 2000 - 1300 = 1900.
    # s3: need 300 <= carry 1900 -> no run (carry 1600).
    runs = merge_into_cycle(REQ, anchor=date(2027, 1, 4), cycle_days=14, min_run=2000, horizon_end=date(2027, 3, 1))
    assert [(r.slot_date, r.qty) for r in runs] == [(date(2027, 1, 4), 2000), (date(2027, 1, 18), 2000)]


def test_requirement_below_min_run_still_runs_min():
    runs = merge_into_cycle({date(2027, 1, 6): 100}, anchor=date(2027, 1, 4), cycle_days=14, min_run=2000,
                            horizon_end=date(2027, 3, 1))
    assert [(r.slot_date, r.qty) for r in runs] == [(date(2027, 1, 4), 2000)]


def test_requirement_before_anchor_goes_to_first_slot():
    runs = merge_into_cycle({date(2026, 12, 20): 500}, anchor=date(2027, 1, 4), cycle_days=14, min_run=100,
                            horizon_end=date(2027, 2, 1))
    assert [(r.slot_date, r.qty) for r in runs] == [(date(2027, 1, 4), 500)]


def test_run_larger_than_min_when_need_exceeds_it():
    runs = merge_into_cycle({date(2027, 1, 5): 3500}, anchor=date(2027, 1, 4), cycle_days=14, min_run=2000,
                            horizon_end=date(2027, 2, 1))
    assert runs[0].qty == pytest.approx(3500.0, abs=1e-6)


def test_sequence_runs():
    runs = [FamilyRun("x", 10, 3), FamilyRun("y", 20, 1), FamilyRun("z", 30, 2)]
    s = sequence_runs(runs, changeover_hours=2)
    assert [r.rank for r in s.order] == [1, 2, 3]
    assert s.changeover_hours == pytest.approx(4.0, abs=1e-9)
    assert sequence_runs(runs[:1], changeover_hours=2).changeover_hours == 0.0
    assert sequence_runs([], changeover_hours=2).changeover_hours == 0.0


def test_expiry_with_stock_and_no_later_consumption_is_reported_with_zero_pull_forward():
    lots = [RmLot(500, date(2027, 2, 10))]
    risks = rm_expiry_risk(lots, {date(2027, 2, 1): 100}, horizon_end=date(2027, 3, 1))
    assert len(risks) == 1
    assert risks[0].qty_at_risk == pytest.approx(400.0, abs=1e-6)
    assert risks[0].pull_forward_qty == 0.0


def test_lots_expiring_after_horizon_end_not_reported():
    lots = [RmLot(500, date(2027, 4, 1))]
    assert rm_expiry_risk(lots, {date(2027, 2, 1): 100}, horizon_end=date(2027, 3, 1)) == []


def test_default_horizon_is_last_consumption_date_and_empty_inputs():
    lots = [RmLot(500, date(2027, 2, 10))]
    assert rm_expiry_risk(lots, {}) == []  # no consumption, no horizon
    assert rm_expiry_risk([], {date(2027, 2, 1): 5}) == []
    r = rm_expiry_risk(lots, {date(2027, 2, 10): 100})  # expires ON the last consumption date
    assert len(r) == 1 and r[0].qty_at_risk == pytest.approx(400.0, abs=1e-6)


def test_merge_into_cycle_degenerate_inputs():
    for bad in (0, -7):
        with pytest.raises(ValueError):
            merge_into_cycle(REQ, anchor=date(2027, 1, 4), cycle_days=bad, min_run=1, horizon_end=date(2027, 3, 1))
    with pytest.raises(ValueError):
        merge_into_cycle(REQ, anchor=date(2027, 3, 1), cycle_days=14, min_run=1, horizon_end=date(2027, 1, 4))


def test_pre_anchor_requirement_marks_run_late():
    runs = merge_into_cycle({date(2026, 12, 20): 500, date(2027, 1, 20): 100}, anchor=date(2027, 1, 4),
                            cycle_days=14, min_run=100, horizon_end=date(2027, 2, 1))
    assert runs[0].late is True and runs[0].qty == pytest.approx(500.0, abs=1e-6)
    assert runs[1].late is False
