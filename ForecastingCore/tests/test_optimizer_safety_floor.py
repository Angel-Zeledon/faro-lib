"""
Safety-stock floor in the MILP (Wave A polish, fix round 2).

The Panel sizes an order as demand over (lead time + review) + safety stock
- position. The MILP had no safety-stock term, so for the same SKU it bought
the horizon's shortfall only (40 where the Panel said 59). The floor is a
SOFT constraint, one per (sku, warehouse, bucket an order can reach):

    inv[i,w,t] + below[i,w,t] >= ceil(SS[i,w])  for t > lead_time_buckets[i]

with `below` charged at the SKU's stockout penalty, so the model is never
infeasible and leaving the cushion unbuilt costs what a stockout costs. The
floor is held in whole units because orders are whole units.

Shared scenario (the usable-stock fixture of the backend, in engine terms):
10 units a bucket, 100 on hand, lead time 7 buckets, horizon 14, unit cost 2,
stockout penalty 6, SS 18.1.
"""
import pytest

from forecasting_core.business.optimizer import (
    OptimizationInput, VariableIndex, optimize,
)


def _inp(stock=100.0, floor=18.1, horizon=14, lead=7, stockout=6.0):
    return OptimizationInput(
        skus=["A"],
        warehouses=["W1"],
        horizon=horizon,
        demand={("A", "W1"): [10.0] * horizon},
        stock0={("A", "W1"): stock},
        lead_time_buckets={"A": lead},
        holding_cost={"A": 2.0 * 0.20 / 365},
        stockout_cost={"A": stockout},
        order_cost={"A": 2.0},
        safety_stock={("A", "W1"): floor} if floor else {},
    )


def _ordered(result):
    return sum(q for (i, _w, _t), q in result.orders.items() if i == "A")


def test_without_a_floor_the_plan_buys_only_the_horizons_shortfall():
    # 10 x 14 - 100 = 40: the pre-round-2 number, kept when no floor is given.
    result = optimize(_inp(floor=None))
    assert result.status == "optimal"
    assert _ordered(result) == pytest.approx(40.0)
    assert result.floor_shortfalls == {}


def test_the_floor_buys_the_panels_quantity():
    # Panel: 10 x 14 + 18.1 - 100 = 58.1 -> 59. The model holds the floor in
    # whole units, ceil(18.1) = 19: the last bucket must end at
    # 100 + orders - 140 >= 19, so orders >= 59 = ceil(58.1). Falling short
    # of it costs the stockout penalty (6) per unit, buying costs 2 (plus a
    # cent of holding), so it buys. (Held at a fractional 18.1, it bought 58
    # and left 0.1 of a customer's demand unmet, which costs 0.6 < 2.)
    result = optimize(_inp())
    assert result.status == "optimal"
    assert _ordered(result) == pytest.approx(59.0)
    # Bucket 7 ends at 100 - 70 = 30 >= 18.1 before anything can land, and
    # every later bucket is held at or above the floor: nothing below it.
    assert max(result.floor_shortfalls.values()) == pytest.approx(0.0)
    assert result.inventory[("A", "W1", 14)] >= 18.1 - 1e-6


def test_the_lead_time_is_a_cap_the_floor_reports_instead_of_rationing():
    # 50 on hand: without orders the shelf ends bucket t at 50 - 10t, so
    # bucket 4 ends at 10 (8.1 below 18.1) and buckets 5..7 at 0 (18.1 below)
    # — nothing ordered can land before bucket 8. The plan does NOT hold units
    # back from customers to keep the cushion (that would be rationing): the
    # floor only binds from the first bucket an order can reach.
    result = optimize(_inp(stock=50.0))
    assert result.status == "optimal"
    short = result.floor_shortfalls
    assert short[("A", "W1", 3)] == pytest.approx(0.0)      # 20 >= 18.1
    assert short[("A", "W1", 4)] == pytest.approx(8.1)
    assert short[("A", "W1", 5)] == pytest.approx(18.1)
    assert short[("A", "W1", 7)] == pytest.approx(18.1)
    for t in range(8, 15):
        assert short[("A", "W1", t)] == pytest.approx(0.0), t
    # Customers are served while stock lasts: no shortage until bucket 6.
    assert result.shortages[("A", "W1", 4)] == pytest.approx(0.0)
    assert result.shortages[("A", "W1", 5)] == pytest.approx(0.0)
    # From bucket 8: 7 buckets x 10 + the floor in whole units (19), from an
    # empty shelf = 89 = ceil(70 + 18.1).
    assert _ordered(result) == pytest.approx(89.0)


def test_a_shortage_cannot_mint_stock_to_meet_the_floor():
    # Unmet demand is bounded by demand. Unbounded, a "shortage" larger than
    # what customers asked for credits the shelf with units that never
    # existed, and they then stand in for the floor. It pays exactly when the
    # stockout penalty is under the purchase price (a configured multiplier
    # under 1): here 1 against a price of 2, so 18.1 phantom units would cost
    # 18.1 once instead of 2 x 19 bought. With the bound the shelf can only
    # hold what was bought: every bucket's inventory is at most the units
    # bought so far (it opens empty).
    result = optimize(_inp(stock=0.0, stockout=1.0))
    assert result.status == "optimal"
    bought = 0.0
    for t in range(1, 15):
        bought += result.orders[("A", "W1", t)]
        assert result.shortages[("A", "W1", t)] <= 10.0 + 1e-6
        assert result.inventory[("A", "W1", t)] <= bought + 1e-6


def test_the_floor_block_is_sized_once_per_sku_warehouse_bucket():
    plain = VariableIndex(["A", "B"], ["W1", "W2"], 5)
    floored = VariableIndex(["A", "B"], ["W1", "W2"], 5, safety_floor=True)
    assert floored.n_vars == plain.n_vars + 2 * 2 * 5
    assert floored.below_idx("B", "W2", 5) == floored.n_vars - 1


def test_the_fallback_also_orders_up_to_the_floor():
    # Over the variable ceiling the greedy fallback answers, and it holds the
    # same whole-unit floor (19) once an order can land. Bucket 7 ends at 30;
    # bucket 8 needs 10 + 19 - 30 < 0 -> 0 (ends at 20); bucket 9 needs
    # 10 + 19 - 20 = 9; buckets 10..14 need 10 each. Total 9 + 50 = 59, the
    # Panel's ceil(140 + 18.1 - 100).
    result = optimize(_inp(), max_vars_before_fallback=1)
    assert result.status == "fallback"
    assert _ordered(result) == pytest.approx(59.0)
    assert max(result.floor_shortfalls.values()) == pytest.approx(0.0)


def test_a_stockout_penalty_under_the_purchase_price_does_not_ration_the_floor():
    # Stockout multiplier 0.5: penalty 1 against a unit price of 2. No demand,
    # nothing on hand, the floor (19 whole units) binds at bucket 8 only (lead
    # 7, horizon 8). Charged at the stockout penalty alone, leaving the
    # cushion unbuilt costs 19 x 1 = 19, against 19 x 2 = 38 to buy it, so
    # the floor would never be met. Charged at max(penalty, price x 1.01) =
    # 2.02, leaving it costs 19 x 2.02 = 38.38 > 38 + holding (19 x 0.0011),
    # so the plan buys the 19.
    inp = _inp(stock=0.0, horizon=8, stockout=1.0)
    inp.demand[("A", "W1")] = [0.0] * 8
    result = optimize(inp)
    assert result.status == "optimal"
    assert _ordered(result) == pytest.approx(19.0)
    assert result.floor_shortfalls[("A", "W1", 8)] == pytest.approx(0.0)


def test_whole_unit_floor_can_buy_one_more_than_the_panel_when_demand_is_fractional():
    # Documented difference (see the module docstring). Demand 13 x 10 + 10.5
    # = 140.5 over the horizon, 100 on hand: D - pos = 40.5. Panel:
    # ceil(40.5 + 18.1) = 59. Plan: orders are whole units and the floor is
    # ceil(18.1) = 19, so it must end at >= 19: 100 + q - 140.5 >= 19 ->
    # q >= 59.5 -> 60.
    inp = _inp()
    inp.demand[("A", "W1")] = [10.0] * 13 + [10.5]
    result = optimize(inp)
    assert result.status == "optimal"
    assert _ordered(result) == pytest.approx(60.0)
