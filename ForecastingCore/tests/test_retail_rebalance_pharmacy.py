"""Lateral rebalancing, pharmacy return window, generic substitution (D2-08). Hand-derived values."""
import pytest

from forecasting_core.retail.pharmacy import RtvLot, redistribute_demand, rtv_candidates
from forecasting_core.retail.rebalance import Lane, rebalance


def test_rebalance_proposed():
    # qty = min(40, 25) = 25; cost = 20 + 0.5*25 = 32.5; margin at risk = 25*3 = 75
    out = rebalance({"A": 40}, {"B": 25}, unit_margin=3.0, lanes={("A", "B"): Lane(per_unit=0.5, fixed=20)})
    assert len(out) == 1
    p = out[0]
    assert (p.from_location, p.to_location) == ("A", "B")
    assert p.qty == pytest.approx(25.0) and p.transfer_cost == pytest.approx(32.5)
    assert p.margin_at_risk == pytest.approx(75.0) and p.assumed_lane is False


def test_rebalance_not_worth_it():
    # cost = 80 + 12.5 = 92.5 > 75 -> no proposal
    assert rebalance({"A": 40}, {"B": 25}, unit_margin=3.0, lanes={("A", "B"): Lane(per_unit=0.5, fixed=80)}) == []


def test_rebalance_flags_assumed_lane():
    out = rebalance({"A": 40}, {"B": 25}, unit_margin=3.0,
                    lanes={("A", "B"): Lane(per_unit=0.0, fixed=0.0, assumed=True)})
    assert out[0].assumed_lane is True and out[0].transfer_cost == 0.0


def test_rebalance_prefers_cheaper_donor():
    # A: 0.5*25 = 12.5 ; C: 0.2*25 = 5.0 -> C
    lanes = {("A", "B"): Lane(per_unit=0.5), ("C", "B"): Lane(per_unit=0.2)}
    out = rebalance({"A": 40, "C": 40}, {"B": 25}, unit_margin=3.0, lanes=lanes)
    assert [(p.from_location, p.qty) for p in out] == [("C", 25.0)]


def test_rebalance_orders_donors_by_total_cost_not_per_unit():
    # per_unit alone says A (0.1) is cheaper, but its fixed 50 makes it cost 52.5 vs C 0.5*25 = 12.5
    lanes = {("A", "B"): Lane(per_unit=0.1, fixed=50), ("C", "B"): Lane(per_unit=0.5)}
    out = rebalance({"A": 40, "C": 40}, {"B": 25}, unit_margin=5.0, lanes=lanes)
    assert [p.from_location for p in out] == ["C"]


def test_rebalance_splits_across_donors():
    lanes = {("A", "B"): Lane(per_unit=0.1), ("C", "B"): Lane(per_unit=0.2)}
    out = rebalance({"A": 10, "C": 40}, {"B": 25}, unit_margin=3.0, lanes=lanes)
    # A (cost 1.0 for 10... ranked by cost at qty 25: A 2.5, C 5.0): A gives 10, C gives 15
    assert [(p.from_location, p.qty) for p in out] == [("A", 10.0), ("C", 15.0)]


def test_rtv_window():
    # 120 - 0.5*60 = 90
    r = rtv_candidates([RtvLot("L1", 120, 60)], window_days=90, daily_rate=0.5)
    assert len(r) == 1 and r[0].lot == "L1" and r[0].qty_to_return == pytest.approx(90.0)
    assert r[0].days_to_expiry == 60
    assert rtv_candidates([RtvLot("L2", 120, 120)], window_days=90, daily_rate=0.5) == []
    assert rtv_candidates([RtvLot("L3", 120, -5)], window_days=90, daily_rate=0.5) == []
    # sells through before expiry: nothing to return
    assert rtv_candidates([RtvLot("L4", 20, 60)], window_days=90, daily_rate=0.5) == []


def test_substitution():
    # A's 4/day * 0.5 = 2 moves to B and C in proportion 6:2 -> +1.5, +0.5
    out = redistribute_demand({"A": 4, "B": 6, "C": 2}, {"A": False, "B": True, "C": True}, transfer_rate=0.5)
    assert out == pytest.approx({"B": 7.5, "C": 2.5})
    assert set(out) == {"B", "C"}
    same = redistribute_demand({"A": 4, "B": 6}, {"A": True, "B": True}, transfer_rate=0.5)
    assert same == {"A": 4, "B": 6}


def test_rebalance_default_lane_is_free_and_assumed():
    # no lane A->B: default 1-day free lane, labelled assumed
    out = rebalance({"A": 40}, {"B": 25}, unit_margin=3.0, lanes={})
    assert len(out) == 1 and out[0].assumed_lane is True
    assert out[0].transfer_cost == 0.0 and out[0].qty == pytest.approx(25.0)


def test_rebalance_default_lane_ranks_with_real_lanes():
    # donor C has no lane (free, assumed) so it beats A's priced lane
    out = rebalance({"A": 40, "C": 40}, {"B": 25}, unit_margin=3.0, lanes={("A", "B"): Lane(per_unit=0.5)})
    assert [(p.from_location, p.assumed_lane) for p in out] == [("C", True)]


def test_rtv_consumes_lots_fefo():
    # rate 1/day. L1 (60 d, 120 u) sells 60 -> return 60. L2 (80 d, 100 u): by day 80 only 80 units
    # of demand exist and 60 went to L1, so 20 sell -> return 80 (not 100 - 80 = 20).
    lots = [RtvLot("L2", 100, 80), RtvLot("L1", 120, 60)]  # given out of order
    r = rtv_candidates(lots, window_days=90, daily_rate=1.0)
    assert [(s.lot, s.qty_to_return) for s in r] == [("L1", pytest.approx(60.0)), ("L2", pytest.approx(80.0))]


def test_rtv_expired_lot_does_not_consume_demand():
    lots = [RtvLot("OLD", 500, -3), RtvLot("L1", 120, 60)]
    r = rtv_candidates(lots, window_days=90, daily_rate=1.0)
    assert [(s.lot, s.qty_to_return) for s in r] == [("L1", pytest.approx(60.0))]


def test_substitution_nothing_in_stock_is_unserved():
    out = redistribute_demand({"A": 4, "B": 6}, {"A": False, "B": False}, transfer_rate=0.5)
    assert out == {"__unserved__": pytest.approx(10.0)}


def test_substitution_zero_rates_split_equally():
    out = redistribute_demand({"A": 4, "B": 0, "C": 0}, {"A": False, "B": True, "C": True}, transfer_rate=0.5)
    assert out == pytest.approx({"B": 1.0, "C": 1.0})


def test_transfer_rate_validated():
    for bad in (-0.1, 1.1):
        with pytest.raises(ValueError, match="transfer_rate"):
            redistribute_demand({"A": 1}, {"A": True}, transfer_rate=bad)
