"""
What-if replay: StockAI's policy and a simple rule over the company's own past.

Every expected number below was worked out by hand from the tiny series in
the test (the arithmetic is written next to it), so a change to the policy's
mechanics shows up as a wrong number, not as a vaguely different one.
"""

import math

import pytest

from forecasting_core.business.policy_backtest import simulate_policy
from forecasting_core.business.what_if import (
    observe, plan_walk_forward, simulate_reorder_last_period, summarize,
    what_if_sku, z_for,
)

# Four buckets of history before the window, then a five-bucket window with a
# spike on its third bucket.
HISTORY = [10.0, 10.0, 10.0, 10.0] + [10.0, 10.0, 30.0, 10.0, 10.0]
START, N = 4, 5
SS_SPIKE = 1.645 * 10.0 * math.sqrt(2)   # z(95%) * std 10 * sqrt(protection 2)


class TestWalkForwardPlan:

    def test_trailing_mean_and_spread_are_computed_from_the_past_only(self):
        # history [2, 4, 6, 8 | 5, 5, 5], lookback 3, protection 2
        #   i=0: past [4, 6, 8]  mean 6       std 2       -> 12,      1.645*2*sqrt2
        #   i=1: past [6, 8, 5]  mean 19/3    std sqrt(7/3)
        #   i=2: past [8, 5, 5]  mean 6       std sqrt(3)
        expected, safety, from_model = plan_walk_forward(
            [2, 4, 6, 8, 5, 5, 5], start=4, n=3, lookback=3, protection=2,
            service_level=0.95)
        assert list(expected) == pytest.approx([12.0, 38.0 / 3, 12.0])
        assert list(safety) == pytest.approx([
            1.645 * 2.0 * math.sqrt(2),
            1.645 * math.sqrt(7.0 / 3) * math.sqrt(2),
            1.645 * math.sqrt(3.0) * math.sqrt(2),
        ])
        assert from_model == 0

    def test_nothing_from_the_simulated_bucket_onward_is_visible(self):
        """Rewriting the future must not move a single past decision input."""
        base = [3.0, 7.0, 4.0, 9.0, 6.0, 2.0, 8.0, 5.0]
        exp_a, ss_a, _ = plan_walk_forward(base, 3, 5, 3, 2, 0.95)
        for k in range(5):
            changed = base[:3 + k] + [500.0] * (len(base) - 3 - k)
            exp_b, ss_b, _ = plan_walk_forward(changed, 3, 5, 3, 2, 0.95)
            # Buckets 0..k decided before bucket k's demand was known.
            assert list(exp_b[:k + 1]) == pytest.approx(list(exp_a[:k + 1]))
            assert list(ss_b[:k + 1]) == pytest.approx(list(ss_a[:k + 1]))

    def test_a_forecast_replaces_the_mean_bucket_by_bucket(self):
        # mean of the past is 10 throughout; forecast known for buckets 1, 2.
        # protection 2:  i=0 -> 10 (mean) + 40        = 50
        #                i=1 -> 40 + 60               = 100
        #                i=2 -> 60 + 10 (past window) = 70
        expected, _, from_model = plan_walk_forward(
            [10.0] * 7, start=4, n=3, lookback=4, protection=2,
            service_level=0.95, forecast=[None, 40.0, 60.0])
        assert list(expected) == pytest.approx([50.0, 100.0, 70.0])
        assert from_model == 2

    def test_z_uses_the_products_own_table(self):
        assert z_for(0.95) == 1.645
        assert z_for(0.98) == pytest.approx(2.0537, abs=1e-4)


class TestStockAIReplay:

    def test_exact_replay_on_a_spike(self):
        # plan (lookback 4, lead 1 + review 1 = protection 2):
        #   i=0..2  past all 10        -> rop 20, safety 0
        #   i=3,4   past has the 30    -> mean 15, std 10 -> rop 30 + SS_SPIKE
        # start stock = order-up-to at i=0 = 20
        #   t0: pos 20 >= 20, no order; sell 10           -> 10
        #   t1: pos 10 <  20, order 10 (arr t2); sell 10   -> 0   (empty)
        #   t2: +10; pos 10 < 20, order 10 (arr t3); want 30, sell 10, short 20 -> 0 (empty)
        #   t3: +10; pos 10, rop 53.26 -> order ceil(43.26)=44 (arr t4); sell 10 -> 0 (empty)
        #   t4: +44; pos 44, rop 53.26 -> order ceil(9.26)=10; sell 10 -> 34
        out = what_if_sku(HISTORY, START, N, lead_time=1, service_level=0.95,
                          lookback=4, rule_period=2, moq=1.0, unit_cost=2.0,
                          sale_price=5.0)
        assert out["starting_stock"] == 20.0
        assert out["starting_stock_source"] == "assumed_order_up_to"
        s = out["stockai"]
        assert s["units_ordered"] == 74.0
        assert s["orders_placed"] == 4
        assert s["units_short"] == 20.0
        assert s["stockout_buckets"] == 1
        assert s["empty_buckets"] == 3
        assert s["avg_inventory"] == pytest.approx(8.8)        # (10+0+0+0+34)/5
        assert s["peak_inventory"] == 34.0
        assert s["capital_tied_up"] == pytest.approx(17.6)     # 8.8 * 2
        assert s["lost_sales_value"] == 100.0                  # 20 * 5
        assert s["fill_rate"] == pytest.approx(round(1 - 20 / 70, 4))

    def test_the_simple_rule_replays_last_periods_sales(self):
        # period 2, lead 1, start 20
        #   i0: order h[2:4]=20 (arr i1); sell 10        -> 10
        #   i1: +20 -> 30; sell 10                       -> 20
        #   i2: order h[4:6]=20 (arr i3); want 30, short 10 -> 0 (empty)
        #   i3: +20; sell 10                             -> 10
        #   i4: order h[6:8]=40 (lands after the window); sell 10 -> 0 (empty)
        out = what_if_sku(HISTORY, START, N, lead_time=1, service_level=0.95,
                          lookback=4, rule_period=2, moq=1.0)
        r = out["simple_rule"]
        assert r["units_ordered"] == 80.0
        assert r["orders_placed"] == 3
        assert r["units_short"] == 10.0
        assert r["stockout_buckets"] == 1
        assert r["empty_buckets"] == 2
        assert r["avg_inventory"] == pytest.approx(8.0)        # (10+20+0+10+0)/5
        assert r["capital_tied_up"] is None
        assert r["lost_sales_value"] is None

    def test_a_recorded_starting_stock_is_used_for_both_columns(self):
        out = what_if_sku(HISTORY, START, N, lead_time=1, service_level=0.95,
                          lookback=4, rule_period=2, moq=1.0, initial_stock=100.0)
        assert out["starting_stock"] == 100.0
        assert out["starting_stock_source"] == "stock_record"
        # 100 on hand covers the whole 70 of demand without an order from the rule
        # arriving in time to matter: nothing is lost by either column.
        assert out["stockai"]["units_short"] == 0.0
        assert out["simple_rule"]["units_short"] == 0.0

    def test_simple_rule_first_review_looks_only_backwards(self):
        out = simulate_reorder_last_period(
            [1.0, 2.0, 3.0, 99.0], start=3, n=1, lead_time=1, period=3,
            initial_stock=0.0)
        assert out.units_ordered == 6.0      # 1 + 2 + 3, never the 99


class TestEngineMechanics:

    def test_a_zero_lead_time_order_reaches_the_shelf_the_same_bucket(self):
        out = simulate_policy(demand=[10.0, 10.0], forecast=[10.0, 10.0],
                              lead_time=0, safety_stock=0.0, initial_stock=0.0)
        assert out.units_ordered == 20.0
        assert out.stockout_buckets == 0

    def test_moq_as_a_minimum_is_a_floor_not_a_pack_size(self):
        common = dict(demand=[0.0], forecast=[], lead_time=1, safety_stock=0.0,
                      initial_stock=0.0, expected_demand=[30.0])
        assert simulate_policy(**common, moq=25.0, moq_is_minimum=True).units_ordered == 30.0
        assert simulate_policy(**common, moq=25.0).units_ordered == 50.0
        assert simulate_policy(**common, moq=40.0, moq_is_minimum=True).units_ordered == 40.0


class TestObservedAndSummary:

    def test_observed_reports_only_what_a_stock_record_shows(self):
        out = observe([4, 5, 6, 7], [5, 0, -2, 3], orders_placed=2,
                      units_ordered=40.0, unit_cost=2.0).to_dict()
        assert out["empty_buckets"] == 2
        assert out["avg_inventory"] == 2.0          # (5 + 0 + 0 + 3) / 4
        assert out["capital_tied_up"] == 4.0
        assert out["orders_placed"] == 2
        assert out["total_demand"] == 22.0
        assert out["units_short"] is None and out["fill_rate"] is None

    def test_summary_sums_and_says_how_many_skus_priced_it(self):
        a = what_if_sku(HISTORY, START, N, lead_time=1, service_level=0.95,
                        lookback=4, rule_period=2, moq=1.0, unit_cost=2.0, sale_price=5.0)
        b = what_if_sku(HISTORY, START, N, lead_time=1, service_level=0.95,
                        lookback=4, rule_period=2, moq=1.0)
        total = summarize([a, b], "stockai")
        assert total["skus"] == 2
        assert total["total_demand"] == 140.0
        assert total["units_short"] == 40.0
        assert total["fill_rate"] == pytest.approx(round(1 - 40 / 140, 4))
        assert total["lost_sales_value"] == 100.0
        assert total["lost_sales_value_skus"] == 1
        assert total["capital_tied_up"] == pytest.approx(17.6)
        assert total["capital_skus"] == 1
        assert total["avg_inventory"] == pytest.approx(17.6)   # 8.8 + 8.8 units
        assert total["orders_placed"] == 8
        assert total["empty_buckets"] == 6
        assert summarize([a, b], "actual") is None
