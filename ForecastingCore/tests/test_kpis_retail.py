"""Store KPIs (D2-09). Hand-derived values."""
import pytest

from forecasting_core.kpis.retail import (
    CategoryRow,
    cedis_fill_rate,
    gmroi_by_category,
    on_shelf_availability,
    shrink_breakdown,
    waste_pct,
)


def test_on_shelf_availability():
    # 3 SKUs x 10 days = 30 ranged store-days, 24 with stock
    assert on_shelf_availability(24, 30) == pytest.approx(0.80)
    assert on_shelf_availability(0, 0) is None


def test_waste_pct():
    assert waste_pct(1200, 60000) == pytest.approx(0.02)
    assert waste_pct(1200, 0) is None


def test_shrink_breakdown():
    r = shrink_breakdown({"theft_unknown": 300, "damaged": 500, "expiry": 400}, 60000)
    assert r["theft_unknown"] == pytest.approx(0.005)
    assert r["damaged"] == pytest.approx(0.008333, abs=5e-7)  # 500/60000
    assert r["expiry"] == pytest.approx(0.006667, abs=5e-7)  # 400/60000
    assert r["total"] == pytest.approx(0.02)  # 1200/60000
    z = shrink_breakdown({"expiry": 10}, 0)
    assert z == {"expiry": None, "total": None}


def test_cedis_fill_rate():
    assert cedis_fill_rate(930, 1000) == pytest.approx(0.93)
    assert cedis_fill_rate(0, 0) is None


def test_gmroi_by_category():
    # gross margin 500000 - 300000 = 200000; average inventory (90000 + 110000)/2 = 100000 -> 2.0
    rows = [CategoryRow("grocery", 500_000, 300_000, 90_000, 110_000),
            CategoryRow("empty", 10, 5, 0, 0)]
    r = gmroi_by_category(rows)
    assert r["grocery"] == pytest.approx(2.0)
    assert r["empty"] is None
    assert gmroi_by_category(rows, periods_per_year=4)["grocery"] == pytest.approx(8.0)


def test_negative_denominators_rejected():
    with pytest.raises(ValueError, match="denominator"):
        on_shelf_availability(1, -5)
    with pytest.raises(ValueError, match="denominator"):
        waste_pct(1, -1)
    with pytest.raises(ValueError, match="denominator"):
        shrink_breakdown({"expiry": 1}, -1)
    with pytest.raises(ValueError, match="denominator"):
        cedis_fill_rate(1, -1)


def test_gmroi_duplicate_categories_are_summed():
    # two rows of one category: margin (300-200)+(200-100) = 200 ; avg inventory (50+60)/2 + (30+40)/2 = 55+35 = 90
    rows = [CategoryRow("dairy", 300, 200, 50, 60), CategoryRow("dairy", 200, 100, 30, 40)]
    assert gmroi_by_category(rows)["dairy"] == pytest.approx(200 / 90)
