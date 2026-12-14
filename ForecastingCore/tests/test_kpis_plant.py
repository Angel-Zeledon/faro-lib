"""D1-09: shared KPI formulas (kpis.common) and plant KPIs (kpis.plant); hand-derived values."""
import pytest

from forecasting_core.kpis import common as c
from forecasting_core.kpis import plant as p


def test_common_service_and_inventory_formulas():
    assert c.fill_rate_units(9400, 10000) == pytest.approx(0.94, abs=1e-9)
    assert c.fill_rate_lines(180, 200) == pytest.approx(0.90, abs=1e-9)
    assert c.otif(150, 200) == pytest.approx(0.75, abs=1e-9)
    assert c.weeks_of_supply(300, 60) == pytest.approx(5.0, abs=1e-9)
    assert c.inventory_turns(300000, 100000) == pytest.approx(3.0, abs=1e-9)
    assert c.inventory_turns(300000, 100000, periods_per_year=4) == pytest.approx(12.0, abs=1e-9)
    assert c.gmroi(200000, 100000) == pytest.approx(2.0, abs=1e-9)
    assert c.gmroi(200000, 100000, periods_per_year=2) == pytest.approx(4.0, abs=1e-9)
    assert c.average_inventory(90000, 110000) == pytest.approx(100000.0, abs=1e-9)
    # sell-through = sold / (received + opening) = 600 / 1000
    assert c.sell_through(600, 700, 300) == pytest.approx(0.60, abs=1e-9)
    assert c.dead_stock_pct(12000, 150000) == pytest.approx(0.08, abs=1e-9)
    assert c.ratio(1, 4) == pytest.approx(0.25, abs=1e-9)


def test_wape_and_forecast_bias():
    # |a-f| = 2, 2, 3 -> 7 ; sum actual 60 -> 7/60 = 0.116667
    assert c.wape([10, 20, 30], [12, 18, 33]) == pytest.approx(7 / 60, abs=1e-9)
    # (sum f - sum a) / sum a = (63 - 60) / 60 = 0.05 ; positive = over-forecast
    assert c.forecast_bias_pct([10, 20, 30], [12, 18, 33]) == pytest.approx(0.05, abs=1e-9)
    assert c.forecast_bias_pct([10, 20, 30], [8, 18, 27]) == pytest.approx(-7 / 60, abs=1e-9)
    assert not hasattr(c, "bias")  # name reserved by forecasting_core.evaluation.metrics.bias


def test_zero_denominators_are_none_and_empty_never_raises():
    assert c.ratio(1, 0) is None
    assert c.fill_rate_units(5, 0) is None
    assert c.fill_rate_lines(0, 0) is None
    assert c.otif(0, 0) is None
    assert c.weeks_of_supply(10, 0) is None
    assert c.inventory_turns(10, 0) is None
    assert c.gmroi(10, 0) is None
    assert c.sell_through(5, 0, 0) is None
    assert c.dead_stock_pct(5, 0) is None
    assert c.wape([], []) is None
    assert c.wape([0, 0], [1, 1]) is None
    assert c.forecast_bias_pct([], []) is None
    assert c.forecast_bias_pct([0], [3]) is None
    assert c.average_inventory(0, 0) == 0.0
    assert p.capacity_utilisation(5, 0) is None
    assert p.schedule_adherence([]) is None
    assert p.rm_days_of_supply(5, 0) is None
    assert p.production_waste_pct(0, 0) is None


def test_capacity_utilisation_and_rm_days():
    assert p.capacity_utilisation(76, 80) == pytest.approx(0.95, abs=1e-9)
    assert p.rm_days_of_supply(900, 60) == pytest.approx(15.0, abs=1e-9)


def test_schedule_adherence():
    # 20 due: 15 done in their week with good >= 95 % of planned -> 15/20 = 0.75.
    orders = [p.DueOrder(due_week=10, completed_week=10, planned_qty=100, good_qty=100) for _ in range(14)]
    orders.append(p.DueOrder(10, 10, 100, 95))  # exactly 95 %: counts -> 15 counted
    orders.append(p.DueOrder(10, 11, 100, 100))  # a week late: does not count
    orders.append(p.DueOrder(10, 10, 100, 94))  # 94 % complete: does not count
    orders.append(p.DueOrder(10, None, 100, 0))  # not completed
    orders.append(p.DueOrder(10, 9, 100, 100))  # completed early: not in its due week
    orders.append(p.DueOrder(10, 12, 100, 100))  # two weeks late
    assert len(orders) == 20
    assert p.schedule_adherence(orders) == pytest.approx(0.75, abs=1e-9)


def test_production_waste_and_stage_split():
    # scrap / (good + scrap) = 30 / 1000
    assert p.production_waste_pct(30, 970) == pytest.approx(0.03, abs=1e-9)
    s = p.inventory_by_stage(40000, 10000, 50000)
    assert s["rm_value"] == 40000 and s["wip_value"] == 10000 and s["fg_value"] == 50000
    assert s["rm_share"] == pytest.approx(0.4, abs=1e-9)
    assert s["wip_share"] == pytest.approx(0.1, abs=1e-9)
    assert s["fg_share"] == pytest.approx(0.5, abs=1e-9)
    z = p.inventory_by_stage(0, 0, 0)
    assert z["rm_share"] == z["wip_share"] == z["fg_share"] == 0.0


def test_wape_and_bias_reject_mismatched_lengths():
    with pytest.raises(ValueError):
        c.wape([1, 2], [1])
    with pytest.raises(ValueError):
        c.forecast_bias_pct([1, 2], [1])
