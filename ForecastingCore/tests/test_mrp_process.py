"""D1-06: co/by-product runs, potency adjustment, garment cut plans (hand-derived values)."""
import pytest

from forecasting_core.mrp.coproducts import Output, potency_adjusted_qty, size_run
from forecasting_core.mrp.garments import cut_plan

OUTS = [Output("A", 0.60, "co_product"), Output("B", 0.35, "co_product"), Output("C", 0.05, "by_product")]


def test_size_run_default_pacing():
    # A: 600/0.60 = 1000 ; B: 300/0.35 = 857.14 -> A paces (largest run), run = 1000.
    plan = size_run({"A": 600, "B": 300}, OUTS)
    assert plan.run_qty == pytest.approx(1000.0, abs=1e-6)
    assert plan.pacing == "A"
    assert plan.outputs == pytest.approx({"A": 600.0, "B": 350.0, "C": 50.0}, abs=1e-6)
    assert plan.surplus == pytest.approx({"B": 50.0, "C": 50.0}, abs=1e-6)
    assert plan.shortfall == {}
    assert plan.unmet_by_product == {}


def test_size_run_b_paces():
    # B: 420/0.35 = 1200 > A: 600/0.6 = 1000 -> run 1200; A = 720 (surplus 120), B 420, C 60.
    plan = size_run({"A": 600, "B": 420}, OUTS)
    assert plan.run_qty == pytest.approx(1200.0, abs=1e-6)
    assert plan.pacing == "B"
    assert plan.outputs == pytest.approx({"A": 720.0, "B": 420.0, "C": 60.0}, abs=1e-6)
    assert plan.surplus == pytest.approx({"A": 120.0, "C": 60.0}, abs=1e-6)
    assert plan.shortfall == {}


def test_declared_pacing_reports_shortfall():
    # Pacing A declared: run 1000, B = 350 vs need 420 -> shortfall 70.
    plan = size_run({"A": 600, "B": 420}, OUTS, pacing="A")
    assert plan.run_qty == pytest.approx(1000.0, abs=1e-6)
    assert plan.pacing == "A"
    assert plan.shortfall == pytest.approx({"B": 70.0}, abs=1e-6)
    assert plan.surplus == pytest.approx({"C": 50.0}, abs=1e-6)


def test_by_product_never_drives():
    plan = size_run({"C": 100}, OUTS)
    assert plan.run_qty == 0.0
    assert plan.unmet_by_product == {"C": 100.0}
    assert plan.outputs == {"A": 0.0, "B": 0.0, "C": 0.0}


def test_unmet_by_product_when_run_is_positive():
    # Run 1000 yields C 50; by-product need 80 -> unmet max(0, 80 - 50) = 30 (the run is not enlarged).
    plan = size_run({"A": 600, "C": 80}, OUTS)
    assert plan.run_qty == pytest.approx(1000.0, abs=1e-6)
    assert plan.unmet_by_product == pytest.approx({"C": 30.0}, abs=1e-6)
    assert plan.surplus.get("C") is None


def test_shares_must_sum_to_one():
    with pytest.raises(ValueError):
        size_run({"A": 1}, [Output("A", 0.6, "co_product"), Output("B", 0.3, "co_product")])


def test_potency():
    # 200 * 100 / 95 = 210.526316 ; * 98 / 95 -> 206.315789 ; 100 % -> 200.
    assert potency_adjusted_qty(200, potency_pct=95) == pytest.approx(210.526316, abs=5e-7)
    assert potency_adjusted_qty(200, potency_pct=95, standard_pct=98) == pytest.approx(206.315789, abs=5e-7)
    assert potency_adjusted_qty(200, potency_pct=100) == pytest.approx(200.0, abs=1e-9)
    # chained with 2 % scrap: 210.526316 / 0.98 = 214.822771
    assert potency_adjusted_qty(200, potency_pct=95) / 0.98 == pytest.approx(214.822771, abs=5e-7)
    for bad in (0, -5):
        with pytest.raises(ValueError):
            potency_adjusted_qty(200, potency_pct=bad)


RATIO = {"S": 1, "M": 2, "L": 2, "XL": 1}
CONS = {"S": 1.1, "M": 1.2, "L": 1.3, "XL": 1.4}


def test_cut_plan_600():
    # per layer 6 -> 100 layers; lots ceil(100/25) = 4; S100 M200 L200 XL100.
    # net = 110 + 240 + 260 + 140 = 750 ; gross = 750 / 0.98 = 765.306122
    plan = cut_plan(600, RATIO, CONS, scrap_pct=2.0)
    assert plan.layers == 100
    assert plan.lots == 4
    assert plan.units_by_size == {"S": 100, "M": 200, "L": 200, "XL": 100}
    assert plan.surplus_units == 0
    assert plan.material_net == pytest.approx(750.0, abs=1e-6)
    assert plan.material_gross == pytest.approx(765.306122, abs=5e-7)


def test_cut_plan_rounds_up_to_whole_layers():
    # ceil(650/6) = 109 layers -> 654 units (surplus 4); lots ceil(109/25) = 5.
    # net = 109*1.1 + 218*1.2 + 218*1.3 + 109*1.4 = 119.9 + 261.6 + 283.4 + 152.6 = 817.5
    plan = cut_plan(650, RATIO, CONS)
    assert plan.layers == 109
    assert sum(plan.units_by_size.values()) == 654
    assert plan.surplus_units == 4
    assert plan.lots == 5
    assert plan.material_net == pytest.approx(817.5, abs=1e-6)
    assert plan.material_gross == pytest.approx(817.5, abs=1e-6)


def test_cut_plan_zero_units():
    plan = cut_plan(0, RATIO, CONS)
    assert (plan.layers, plan.lots, plan.surplus_units) == (0, 0, 0)
    assert plan.material_net == 0.0


def test_cut_plan_rejects_bad_input():
    with pytest.raises(ValueError):
        cut_plan(10, {}, {})
    with pytest.raises(ValueError):
        cut_plan(10, RATIO, CONS, scrap_pct=100.0)


def test_cut_plan_missing_consumption_raises():
    with pytest.raises(ValueError, match="missing_consumption:XL"):
        cut_plan(60, RATIO, {"S": 1.1, "M": 1.2, "L": 1.3})


def test_cut_plan_zero_ratio_size_needs_no_consumption():
    plan = cut_plan(60, {"S": 1, "M": 1, "XXL": 0}, {"S": 1.0, "M": 1.0})
    assert plan.material_net == pytest.approx(60.0, abs=1e-9)


def test_cut_plan_max_layers_must_be_positive():
    for bad in (0, -1):
        with pytest.raises(ValueError):
            cut_plan(10, RATIO, CONS, max_layers=bad)


def test_size_run_degenerate_inputs():
    with pytest.raises(ValueError):
        size_run({"Z": 5}, OUTS)  # unknown item
    with pytest.raises(ValueError):
        size_run({"A": 5}, OUTS, pacing="C")  # pacing must be a co-product
    with pytest.raises(ValueError):
        size_run({"A": 5}, OUTS, pacing="nope")
    with pytest.raises(ValueError):
        size_run({"A": 5}, [])


def test_outputs_validated():
    with pytest.raises(ValueError):  # share 0
        size_run({"A": 5}, [Output("A", 1.0, "co_product"), Output("B", 0.0, "co_product")])
    with pytest.raises(ValueError):  # bad kind
        size_run({"A": 5}, [Output("A", 1.0, "waste")])
    with pytest.raises(ValueError):  # duplicate item
        size_run({"A": 5}, [Output("A", 0.5, "co_product"), Output("A", 0.5, "co_product")])
