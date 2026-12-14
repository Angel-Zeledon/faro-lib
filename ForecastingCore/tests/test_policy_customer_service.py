"""Hand-derived tests for customer service metrics (C09)."""
from datetime import date

import pytest

from forecasting_core.policy.customer_service import (
    OrderLine,
    attribute_excess,
    backorder_aging,
    credit_factor,
    line_fill_rate,
    otif,
    unit_fill_rate,
)

TODAY = date(2026, 12, 14)


def _line(ref, ordered, shipped, due, ship=None, promised=None, customer="A"):
    return OrderLine(order_ref="O", line_ref=ref, customer=customer, item="X", ordered_qty=ordered,
                     shipped_qty=shipped, due_date=due, promised_date=promised, ship_date=ship)


def _lines():
    return [
        _line("L1", 100, 100, date(2026, 12, 1), ship=date(2026, 12, 1)),   # on time, full
        _line("L2", 50, 40, date(2026, 12, 1), ship=date(2026, 12, 1)),     # on time, short 10
        _line("L3", 30, 30, date(2026, 12, 1), ship=date(2026, 12, 3)),     # full, 2 days late
        _line("L4", 20, 0, date(2026, 11, 1)),                              # never shipped
    ]


def test_line_fill_rate():
    # full lines: L1, L4? no (0<20). L1 and L3 -> 2 of 4
    assert line_fill_rate(_lines(), TODAY) == pytest.approx(0.5)
    # tol 0.2: L2 counts (40 >= 50*0.8 = 40) -> 3 of 4
    assert line_fill_rate(_lines(), TODAY, tol=0.2) == pytest.approx(0.75)


def test_unit_fill_rate():
    # (100 + 40 + 30 + 0) / (100 + 50 + 30 + 20) = 170/200
    assert unit_fill_rate(_lines(), TODAY) == pytest.approx(0.85)


def test_otif():
    # only L1 is on time and in full -> 1/4
    assert otif(_lines(), TODAY) == pytest.approx(0.25)
    # grace 2: L3 shipped 12-03 <= 12-01 + 2 -> counts -> 2/4
    assert otif(_lines(), TODAY, grace_days=2) == pytest.approx(0.5)


def test_backorder_aging():
    # L2 open 10, due 12-01 -> 13 days late -> '8-14'; L4 open 20, due 11-01 -> 43 days -> '31+'
    assert backorder_aging(_lines(), TODAY) == {"0-7": 0.0, "8-14": 10.0, "15-30": 0.0, "31+": 20.0}


def test_backorder_aging_bucket_edges():
    lines = [
        _line("a", 5, 0, date(2026, 12, 13)),  # 1 day -> 0-7
        _line("b", 5, 0, date(2026, 12, 7)),   # 7 days -> 0-7
        _line("c", 5, 0, date(2026, 12, 6)),   # 8 days -> 8-14
        _line("d", 5, 0, date(2026, 11, 30)),  # 14 days -> 8-14
        _line("e", 5, 0, date(2026, 11, 29)),  # 15 days -> 15-30
        _line("f", 5, 0, date(2026, 11, 14)),  # 30 days -> 15-30
        _line("g", 5, 0, date(2026, 11, 13)),  # 31 days -> 31+
        _line("h", 5, 0, date(2026, 12, 14)),  # due today -> not past due
    ]
    assert backorder_aging(lines, TODAY) == {"0-7": 10.0, "8-14": 10.0, "15-30": 10.0, "31+": 5.0}


def test_credit_factor():
    assert credit_factor("hold", True) == 0.0
    assert credit_factor(None, True) == 0.5
    assert credit_factor("ok", False) == 1.0
    assert credit_factor("over_limit", False) == 0.5
    assert credit_factor("hold", False, hold=0.25) == 0.25
    assert credit_factor("ok", True, over=0.7) == 0.7


def test_attribute_excess():
    assert attribute_excess({"A": 60, "B": 30, "C": 10}) == [
        ("A", pytest.approx(0.6)), ("B", pytest.approx(0.3)), ("C", pytest.approx(0.1))]
    assert attribute_excess({"A": 0, "B": 0}) == []


def test_ties_ordered_by_customer_name():
    assert attribute_excess({"B": 5, "A": 5}) == [("A", pytest.approx(0.5)), ("B", pytest.approx(0.5))]


def test_negative_excess_clipped():
    # A clipped to 0 and omitted; B = 10/10
    assert attribute_excess({"A": -5, "B": 10}) == [("B", 1.0)]


def test_no_lines_returns_none():
    assert line_fill_rate([], TODAY) is None
    assert unit_fill_rate([], TODAY) is None
    assert otif([], TODAY) is None
    assert backorder_aging([], TODAY) == {"0-7": 0.0, "8-14": 0.0, "15-30": 0.0, "31+": 0.0}


def test_not_yet_due_lines_excluded():
    future = _line("F", 10, 0, date(2026, 12, 20))
    base = _lines()
    # 12-14: F is not due and unshipped -> excluded, the rates stay as before
    assert line_fill_rate(base + [future], TODAY) == pytest.approx(0.5)
    assert unit_fill_rate(base + [future], TODAY) == pytest.approx(0.85)
    assert otif(base + [future], TODAY) == pytest.approx(0.25)
    # 12-21: F is past due and unshipped -> a failure, denominator 5 / 210
    t2 = date(2026, 12, 21)
    assert line_fill_rate(base + [future], t2) == pytest.approx(2 / 5)
    assert unit_fill_rate(base + [future], t2) == pytest.approx(170 / 210)
    assert otif(base + [future], t2) == pytest.approx(1 / 5)


def test_promised_date_overrides_due_for_evaluability_and_otif():
    # due 12-01 but promised 12-20: not evaluable on 12-14 while unshipped
    ln = _line("P", 10, 0, date(2026, 12, 1), promised=date(2026, 12, 20))
    assert line_fill_rate([ln], TODAY) is None
    shipped = _line("S", 10, 10, date(2026, 12, 1), ship=date(2026, 12, 10), promised=date(2026, 12, 10))
    assert otif([shipped], TODAY) == 1.0


def test_zero_ordered_line_excluded():
    zero = _line("Z", 0, 0, date(2026, 12, 1), ship=date(2026, 12, 1))
    assert line_fill_rate(_lines() + [zero], TODAY) == pytest.approx(0.5)
    assert unit_fill_rate(_lines() + [zero], TODAY) == pytest.approx(0.85)
    assert otif(_lines() + [zero], TODAY) == pytest.approx(0.25)
    assert line_fill_rate([zero], TODAY) is None


def test_shipped_above_ordered_is_capped():
    over = _line("O", 10, 14, date(2026, 12, 1), ship=date(2026, 12, 1))
    # contribution min(14,10) = 10 over ordered 10
    assert unit_fill_rate([over], TODAY) == pytest.approx(1.0)
    short = _line("S", 10, 0, date(2026, 12, 1))
    # (10 + 0) / (10 + 10) = 0.5 (not 14/20)
    assert unit_fill_rate([over, short], TODAY) == pytest.approx(0.5)


def test_line_due_exactly_today_unshipped_is_excluded():
    due_today = _line("T", 10, 0, TODAY)
    assert line_fill_rate([due_today], TODAY) is None
    assert unit_fill_rate([due_today], TODAY) is None
    assert otif([due_today], TODAY) is None
    # the day after it is past due and unshipped -> a failure
    assert line_fill_rate([due_today], date(2026, 12, 15)) == 0.0
    # grace_days=1 pushes the evaluable date out by one day
    assert otif([due_today], date(2026, 12, 15), grace_days=1) is None
    assert otif([due_today], date(2026, 12, 16), grace_days=1) == 0.0


def test_future_ship_date_is_not_evaluable():
    scheduled = _line("F", 10, 10, date(2026, 12, 1), ship=date(2026, 12, 20))
    assert line_fill_rate([scheduled], TODAY) is None
    assert unit_fill_rate([scheduled], TODAY) is None
    assert otif([scheduled], TODAY) is None
    # alongside a real line it changes nothing
    assert line_fill_rate(_lines() + [scheduled], TODAY) == pytest.approx(0.5)
    assert line_fill_rate([scheduled], date(2026, 12, 20)) == 1.0


def test_attribute_excess_rejects_non_finite():
    for bad in (float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            attribute_excess({"A": 5.0, "B": bad})
