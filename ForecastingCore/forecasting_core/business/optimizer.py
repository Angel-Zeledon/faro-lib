"""
MILP inventory optimizer — decides, per SKU x warehouse x time bucket, how
much to purchase from suppliers and how much to transfer between warehouses,
minimizing total cost. Pure function, no DB/API.

The full model is written out below rather than left to a design document:
the variables, every constraint family and the objective. That is deliberate —
this docstring is the specification now.

Model (buckets t = 1..H, 1-indexed; t=0 is "now", a constant not a variable):
  order[i,w,t]:    int >= 0, units of SKU i arriving at warehouse w at t.
  transfer[i,a,b,t]: int >= 0, units of SKU i moved a->b (a != b), arriving at
                     t (forced to 0 while t <= the lane's transit buckets).
  inv[i,w,t]:      float >= 0, ending inventory of SKU i at warehouse w at t.
  short[i,w,t]:    float >= 0, unmet demand of SKU i at warehouse w at t.
  ship[a,b,t]:     binary, 1 when ANY unit moves on lane a->b arriving at t.
                   Only created for lanes whose fixed_cost > 0 (see below).
  below[i,w,t]:    float >= 0, units the bucket ends under the safety stock.
                   Only created when some SS is positive, and pinned to 0
                   where no floor applies (see below).

Balance (per i,w,t):
  inv[i,w,t] - inv[i,w,t-1] - order[i,w,t]
    - sum_{a!=w} transfer[i,a,w,t] + sum_{b!=w} transfer[i,w,b,t]
    - short[i,w,t] = -demand[i,w,t]
  (inv[i,w,0] is the constant stock0[i,w], folded into the t=1 row's RHS.)

Unmet demand is bounded by demand: short[i,w,t] <= demand[i,w,t]. A larger
"shortage" would credit the shelf with units that never existed.

Safety-stock floor (per i,w with SS[i,w] > 0, for t > lead_time_buckets[i]):
  inv[i,w,t] + below[i,w,t] >= ceil(SS[i,w])
  SOFT: `below` is charged max(stockout penalty, unit cost x (1 + 1e-2)) per
  unit and bucket, so the model is never infeasible and leaving the cushion
  unbuilt costs what a stockout costs — and never less than buying the unit,
  or the plan would ration stock it holds. It binds only from the first
  bucket an order can land in: before that nothing bought can help, and a floor there would only make the
  plan hold units back from customers to keep the cushion. The floor is held
  in WHOLE units, ceil(SS), because orders are whole units: against 18.1 the
  plan would otherwise buy 58 and leave 0.1 of a customer's demand unmet
  (0.1 x the penalty is cheaper than a 59th unit), where the Panel buys
  ceil(demand x P + SS - position) = 59. SS itself is the Panel's own figure,
  resolved by the caller (the engine stays DB-free); shortfalls are reported
  against it, not against the rounded floor.
  Known difference from the Panel: orders are whole units and the floor is
  ceil(SS), while the Panel rounds the whole quantity once, ceil(D - pos + SS).
  When D - pos is fractional the plan can buy ONE unit more than the Panel
  (D - pos = 40.5, SS = 18.1: the Panel orders ceil(58.6) = 59; the plan
  needs 40.5 + 19 = 59.5 -> 60). Not changed on purpose: with whole units
  bought, a fractional floor is met only by rounding the stock up.

Shipment linking (per fixed-cost lane a->b, bucket t and SKU i):
  transfer[i,a,b,t] - M[i] * ship[a,b,t] <= 0
  so a bucket carrying units on that lane must switch its binary on and pay
  the lane's fixed cost once (the binary is shared by every SKU's row, so one
  truck is charged once however many SKUs ride in it).

Objective (minimize):
  sum holding_cost[i]*inv + stockout_cost[i]*short + stockout_cost[i]*below
    + order_cost[i]*order + transfer_cost[a,b]*transfer
    + transfer_fixed_cost[a,b]*ship
  (transfer_cost[a,b] is the lane's cost per unit, falling back to the global
   transfer_cost for pairs the caller left unconfigured.)
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp


@dataclass
class OptimizationInput:
    skus: List[str]
    warehouses: List[str]
    horizon: int
    demand: Dict[Tuple[str, str], List[float]]       # (sku, warehouse) -> [horizon values]
    stock0: Dict[Tuple[str, str], float]              # (sku, warehouse) -> current stock
    lead_time_buckets: Dict[str, int]                 # sku -> lead time in buckets
    holding_cost: Dict[str, float]                    # sku -> cost per unit per bucket held
    stockout_cost: Dict[str, float]                   # sku -> penalty per unit short
    order_cost: Dict[str, float]                      # sku -> cost per unit purchased
    transfer_cost: float = 1.0                        # global cost per unit transferred
    # Per-lane overrides of the global transfer_cost, keyed by (from_wh, to_wh).
    # A pair absent here falls back to `transfer_cost`; the caller resolves what
    # a lane costs (this module stays DB-free).
    transfer_cost_by_lane: Dict[Tuple[str, str], float] = field(default_factory=dict)
    # Per-lane transit time in BUCKETS, keyed by (from_wh, to_wh). A transfer
    # dispatched at the start of the horizon cannot arrive before that many
    # buckets have elapsed, exactly like an order's lead_time_buckets. A pair
    # absent here is treated as arriving within the bucket (0), which is the
    # pre-feature "transfers are instant" behavior.
    transfer_lead_buckets: Dict[Tuple[str, str], int] = field(default_factory=dict)
    # Per-lane FIXED cost of one shipment, keyed by (from_wh, to_wh) — the
    # truck/dispatch charge you pay once no matter how many units ride along.
    # A pair absent here (or set to 0) costs nothing to dispatch, which is the
    # pre-feature behavior; see _lanes_with_fixed_cost for why that matters.
    transfer_fixed_cost_by_lane: Dict[Tuple[str, str], float] = field(default_factory=dict)
    # Safety stock in UNITS per (sku, warehouse): the projected stock is held
    # at or above it once an order can land (soft; see the module docstring).
    # Empty (the default) = no floor block at all, the pre-feature model.
    safety_stock: Dict[Tuple[str, str], float] = field(default_factory=dict)


@dataclass
class OptimizationResult:
    orders: Dict[Tuple[str, str, int], float]          # (sku, warehouse, t) -> qty
    transfers: Dict[Tuple[str, str, str, int], float]  # (sku, from_wh, to_wh, t) -> qty
    inventory: Dict[Tuple[str, str, int], float]       # (sku, warehouse, t) -> ending inv
    shortages: Dict[Tuple[str, str, int], float]       # (sku, warehouse, t) -> unmet demand
    total_cost: float
    status: str = "optimal"  # "optimal" | "fallback"
    # (sku, warehouse, t) -> units the bucket ends below the safety stock,
    # max(0, SS - inventory), for every bucket of every pair with a floor —
    # including the buckets before an order can land, which the plan cannot
    # lift. Empty when the input carried no floor.
    floor_shortfalls: Dict[Tuple[str, str, int], float] = field(default_factory=dict)


class VariableIndex:
    """
    Maps (sku, warehouse[, warehouse], bucket) tuples to flat vector positions
    for the MILP decision vector. Four contiguous blocks, in this order:
    order, transfer, inv, short — plus an OPTIONAL fifth block of shipment
    binaries, one per (fixed-cost lane, bucket), and an OPTIONAL sixth block,
    `below`, shaped like order/inv/short, when a safety-stock floor exists.
    Nothing outside this class ever hand-derives an offset.

    `fixed_cost_lanes` is the (already filtered) list of lanes that charge a
    fixed cost per shipment. When it is empty the fifth block has size 0, so
    n_vars and every other index are bit-for-bit what they were before the
    feature existed: a tenant with no fixed costs configured pays no binaries
    and no solver slowdown.
    """

    def __init__(
        self,
        skus: List[str],
        warehouses: List[str],
        horizon: int,
        fixed_cost_lanes: List[Tuple[str, str]] | None = None,
        safety_floor: bool = False,
    ):
        self.skus = list(skus)
        self.warehouses = list(warehouses)
        self.horizon = horizon
        self._sku_pos = {s: k for k, s in enumerate(self.skus)}
        self._wh_pos = {w: k for k, w in enumerate(self.warehouses)}

        n_sku = len(self.skus)
        n_wh = len(self.warehouses)
        # Ordered (a, b) pairs with a != b, in a fixed deterministic order.
        self._transfer_pairs = [
            (a, b) for a in self.warehouses for b in self.warehouses if a != b
        ]
        self._pair_pos = {pair: k for k, pair in enumerate(self._transfer_pairs)}
        n_pairs = len(self._transfer_pairs)

        self._block_size_owis = n_sku * n_wh * horizon       # order / inv / short block size
        self._block_size_transfer = n_sku * n_pairs * horizon

        # Lanes that charge a fixed cost, in a fixed deterministic order, and
        # only ones that are real ordered pairs of THESE warehouses (a stray
        # key must never mint a variable for a lane that cannot exist).
        self._fixed_cost_lanes = [
            pair for pair in sorted(set(fixed_cost_lanes or []))
            if pair in self._pair_pos
        ]
        self._ship_pos = {pair: k for k, pair in enumerate(self._fixed_cost_lanes)}
        self._block_size_ship = len(self._fixed_cost_lanes) * horizon

        self._order_offset = 0
        self._transfer_offset = self._order_offset + self._block_size_owis
        self._inv_offset = self._transfer_offset + self._block_size_transfer
        self._short_offset = self._inv_offset + self._block_size_owis
        self._ship_offset = self._short_offset + self._block_size_owis
        self._below_offset = self._ship_offset + self._block_size_ship
        self._block_size_below = self._block_size_owis if safety_floor else 0
        self.safety_floor = bool(safety_floor)

        self.n_vars = self._below_offset + self._block_size_below

    def _owis_flat(self, i: str, w: str, t: int) -> int:
        """Flat position WITHIN an order/inv/short-shaped block (before adding
        that block's offset)."""
        si = self._sku_pos[i]
        wi = self._wh_pos[w]
        ti = t - 1  # 1-indexed bucket -> 0-indexed slot
        return (si * len(self.warehouses) + wi) * self.horizon + ti

    def order_idx(self, i: str, w: str, t: int) -> int:
        return self._order_offset + self._owis_flat(i, w, t)

    def inv_idx(self, i: str, w: str, t: int) -> int:
        return self._inv_offset + self._owis_flat(i, w, t)

    def short_idx(self, i: str, w: str, t: int) -> int:
        return self._short_offset + self._owis_flat(i, w, t)

    def below_idx(self, i: str, w: str, t: int) -> int:
        """Units under the safety stock; only defined with a floor block."""
        if not self.safety_floor:
            raise ValueError("below_idx: this index has no safety-stock block")
        return self._below_offset + self._owis_flat(i, w, t)

    def transfer_idx(self, i: str, a: str, b: str, t: int) -> int:
        if a == b:
            raise ValueError(f"transfer_idx: source and destination warehouse are both '{a}'")
        si = self._sku_pos[i]
        pi = self._pair_pos[(a, b)]
        ti = t - 1
        flat = (si * len(self._transfer_pairs) + pi) * self.horizon + ti
        return self._transfer_offset + flat

    def ship_idx(self, a: str, b: str, t: int) -> int:
        """Position of the binary "lane a->b ships something arriving at t".
        Only defined for lanes that carry a fixed cost."""
        if (a, b) not in self._ship_pos:
            raise ValueError(f"ship_idx: lane '{a}'->'{b}' has no fixed cost, so no binary exists")
        return self._ship_offset + self._ship_pos[(a, b)] * self.horizon + (t - 1)

    def transfer_pairs(self) -> List[Tuple[str, str]]:
        """All valid (from_warehouse, to_warehouse) pairs, a != b."""
        return list(self._transfer_pairs)

    def fixed_cost_lanes(self) -> List[Tuple[str, str]]:
        """Lanes that got a shipment binary (empty = the block doesn't exist)."""
        return list(self._fixed_cost_lanes)


@dataclass
class MilpProblem:
    c: np.ndarray
    A_eq: np.ndarray
    b_eq: np.ndarray
    bounds: Bounds
    integrality: np.ndarray
    index: VariableIndex
    # Shipment-linking rows (A_ub @ x <= b_ub). None — not an empty array —
    # when no lane charges a fixed cost, so the solve stays a pure equality
    # problem exactly as before the fixed-cost feature.
    A_ub: np.ndarray | None = None
    b_ub: np.ndarray | None = None


def _lanes_with_fixed_cost(inp: OptimizationInput) -> List[Tuple[str, str]]:
    """Lanes whose fixed cost is strictly positive.

    A zero (or absent) fixed cost must produce NO binary: charging 0 once per
    shipment changes nothing about the optimum but would add one integer
    variable per lane per bucket, which is exactly the kind of silent solver
    slowdown existing tenants (none of whom have fixed costs configured)
    should never pay for.
    """
    return sorted(
        pair for pair, cost in (inp.transfer_fixed_cost_by_lane or {}).items()
        if float(cost or 0.0) > 0
    )


# How far above the purchase price the safety-stock penalty sits at least.
_BELOW_PENALTY_EPS = 1e-2


def _has_floor(inp: OptimizationInput) -> bool:
    """Whether any (sku, warehouse) carries a positive safety stock."""
    return any(float(v or 0.0) > 0 for v in (inp.safety_stock or {}).values())


def _below_penalty(inp: OptimizationInput, sku: str) -> float:
    """Per-unit, per-bucket charge for ending under the safety stock.

    At least the SKU's stockout penalty, and never under what a unit costs to
    buy (plus a sliver): with a penalty below the purchase price (a stockout
    multiplier under 1) leaving the cushion unbuilt would be the cheaper way to
    "meet" it, and the plan would hold back stock it already has.
    """
    return max(float(inp.stockout_cost[sku]),
               float(inp.order_cost.get(sku, 0.0)) * (1.0 + _BELOW_PENALTY_EPS))


def _floor_shortfalls(inp: OptimizationInput, inventory) -> Dict[Tuple[str, str, int], float]:
    """max(0, SS - ending inventory) for every bucket of every floored pair."""
    out: Dict[Tuple[str, str, int], float] = {}
    for (i, w), floor in (inp.safety_stock or {}).items():
        floor = float(floor or 0.0)
        if floor <= 0 or i not in inp.skus or w not in inp.warehouses:
            continue
        for t in range(1, inp.horizon + 1):
            out[(i, w, t)] = round(max(0.0, floor - float(inventory.get((i, w, t), 0.0))), 6)
    return out


def _shipment_big_m(inp: OptimizationInput, sku: str) -> float:
    """
    Upper bound on how many units of ONE SKU a lane can carry in one bucket.

    Derived from the problem's own numbers, not a magic constant: every unit
    of SKU i that can ever move is either already on hand somewhere (its
    stock0 across warehouses) or was purchased, and with all costs
    non-negative there is always an optimal plan that never buys more than
    that SKU's total demand over the horizon. So the system can never hold
    more than stock0 + demand units OF THAT SKU, and a single lane-bucket
    shipment of it is a subset of that. Being a valid bound on SOME optimal
    solution is what big-M needs; a tighter per-lane bound (donor stock only)
    would be wrong, because a donor can also relay units it received.

    Scoped PER SKU rather than to the whole catalogue on purpose. A single M
    summed over every SKU is dominated by the biggest SKU in the tenant, and
    the linking row is then satisfied by a ship value of (units moved / M).
    Once that ratio falls under the solver's integrality tolerance (~1e-6),
    HiGHS accepts the binary as "0" and the shipment rides for free — a
    catalogue holding a few million units silently switched the fixed cost
    off for every OTHER SKU. Verified against the real solver: with a 5e7-unit
    SKU in the same problem, a 2-unit shipment on a lane charging 1000 came
    back costing 0.00004. Per-SKU M keeps each row's scale tied to the units
    that row can actually carry, and disaggregating also tightens the LP
    relaxation.

    Floored at 1.0 so a degenerate all-zero instance still yields a usable
    (non-vacuous) constraint instead of pinning every transfer to zero.
    """
    stock = sum(
        float(qty) for (i, _w), qty in inp.stock0.items() if i == sku
    )
    demand = sum(
        float(v) for (i, _w), series in inp.demand.items() if i == sku for v in series
    )
    return max(stock + demand, 1.0)


def build_problem(inp: OptimizationInput) -> MilpProblem:
    fixed_cost_lanes = _lanes_with_fixed_cost(inp)
    floored = _has_floor(inp)
    idx = VariableIndex(inp.skus, inp.warehouses, inp.horizon, fixed_cost_lanes,
                        safety_floor=floored)
    n = idx.n_vars

    c = np.zeros(n)
    lb = np.zeros(n)
    ub = np.full(n, np.inf)
    integrality = np.zeros(n, dtype=int)

    for i in inp.skus:
        for w in inp.warehouses:
            for t in range(1, inp.horizon + 1):
                c[idx.order_idx(i, w, t)] = inp.order_cost[i]
                c[idx.inv_idx(i, w, t)] = inp.holding_cost[i]
                c[idx.short_idx(i, w, t)] = inp.stockout_cost[i]
                # Unmet demand cannot exceed demand (see the module docstring).
                ub[idx.short_idx(i, w, t)] = max(0.0, float(inp.demand[(i, w)][t - 1]))
                integrality[idx.order_idx(i, w, t)] = 1
                if floored:
                    k = idx.below_idx(i, w, t)
                    if (float(inp.safety_stock.get((i, w), 0.0) or 0.0) > 0
                            and t > inp.lead_time_buckets.get(i, 0)):
                        c[k] = _below_penalty(inp, i)
                    else:
                        ub[k] = 0  # no floor here: the variable is inert
                # Lead time: orders can't arrive before lead_time_buckets[i]
                # has elapsed from the start of the planning horizon.
                if t <= inp.lead_time_buckets.get(i, 0):
                    ub[idx.order_idx(i, w, t)] = 0
        for a, b in idx.transfer_pairs():
            lane_cost = inp.transfer_cost_by_lane.get((a, b), inp.transfer_cost)
            lane_lead = inp.transfer_lead_buckets.get((a, b), 0)
            for t in range(1, inp.horizon + 1):
                c[idx.transfer_idx(i, a, b, t)] = lane_cost
                integrality[idx.transfer_idx(i, a, b, t)] = 1
                # A lane that takes N buckets cannot deliver into buckets
                # 1..N — same gate as an order's lead time, so a slow lane
                # stops being a free instant teleport.
                if t <= lane_lead:
                    ub[idx.transfer_idx(i, a, b, t)] = 0

    # One binary PER (lane, bucket), not per lane: the fixed cost is what a
    # single dispatch on that lane costs, and two shipments in two different
    # buckets are two trucks. A per-lane-only binary would charge the fixed
    # cost once however many times the lane is used, making it free to split a
    # move across buckets — the exact behavior the fixed cost exists to
    # discourage. Conversely the binary is shared across SKUs, because one
    # truck carries the whole bucket's load regardless of how many SKUs ride
    # in it.
    for a, b in idx.fixed_cost_lanes():
        lane_fixed = float(inp.transfer_fixed_cost_by_lane[(a, b)])
        for t in range(1, inp.horizon + 1):
            k = idx.ship_idx(a, b, t)
            c[k] = lane_fixed
            ub[k] = 1
            integrality[k] = 1

    # Balance equality rows: one per (sku, warehouse, t).
    n_rows = len(inp.skus) * len(inp.warehouses) * inp.horizon
    A_eq = np.zeros((n_rows, n))
    b_eq = np.zeros(n_rows)
    row = 0
    for i in inp.skus:
        for w in inp.warehouses:
            for t in range(1, inp.horizon + 1):
                A_eq[row, idx.inv_idx(i, w, t)] = 1.0
                A_eq[row, idx.order_idx(i, w, t)] = -1.0
                A_eq[row, idx.short_idx(i, w, t)] = -1.0
                for a in inp.warehouses:
                    if a == w:
                        continue
                    A_eq[row, idx.transfer_idx(i, a, w, t)] = -1.0  # inbound
                    A_eq[row, idx.transfer_idx(i, w, a, t)] = 1.0   # outbound

                demand_t = inp.demand[(i, w)][t - 1]
                if t == 1:
                    # inv[i,w,0] is the constant stock0[i,w], not a variable,
                    # so it folds into this row's RHS instead of a column.
                    b_eq[row] = inp.stock0[(i, w)] - demand_t
                else:
                    A_eq[row, idx.inv_idx(i, w, t - 1)] = -1.0
                    b_eq[row] = -demand_t
                row += 1

    # Shipment-linking inequality rows, one per (fixed-cost lane, bucket, SKU):
    #   transfer[i,a,b,t] - M[i] * ship[a,b,t] <= 0
    # Nothing can ride the lane in that bucket unless its binary is on, and
    # because the binary costs money the solver only turns it on when it has
    # to. Every SKU's row points at the SAME binary, so the fixed cost is still
    # charged once per (lane, bucket) no matter how many SKUs share the truck —
    # the rows are split only so each one's big-M stays scaled to the units it
    # can carry (see _shipment_big_m). Built only when at least one lane
    # charges a fixed cost.
    A_ub = None
    b_ub = None
    ub_blocks: List[Tuple[np.ndarray, np.ndarray]] = []
    if idx.fixed_cost_lanes():
        big_m = {i: _shipment_big_m(inp, i) for i in inp.skus}
        n_ub_rows = len(idx.fixed_cost_lanes()) * inp.horizon * len(inp.skus)
        A_ub = np.zeros((n_ub_rows, n))
        b_ub = np.zeros(n_ub_rows)
        ub_row = 0
        for a, b in idx.fixed_cost_lanes():
            for t in range(1, inp.horizon + 1):
                for i in inp.skus:
                    A_ub[ub_row, idx.transfer_idx(i, a, b, t)] = 1.0
                    A_ub[ub_row, idx.ship_idx(a, b, t)] = -big_m[i]
                    ub_row += 1
        ub_blocks.append((A_ub, b_ub))

    # Safety-stock floor rows, -inv - below <= -SS, one per floored
    # (sku, warehouse) and bucket an order can land in.
    if floored:
        floor_rows = [
            (i, w, t, float(inp.safety_stock.get((i, w), 0.0) or 0.0))
            for i in inp.skus for w in inp.warehouses
            for t in range(inp.lead_time_buckets.get(i, 0) + 1, inp.horizon + 1)
            if float(inp.safety_stock.get((i, w), 0.0) or 0.0) > 0
        ]
        if floor_rows:
            A_floor = np.zeros((len(floor_rows), n))
            b_floor = np.zeros(len(floor_rows))
            for r, (i, w, t, floor) in enumerate(floor_rows):
                A_floor[r, idx.inv_idx(i, w, t)] = -1.0
                A_floor[r, idx.below_idx(i, w, t)] = -1.0
                b_floor[r] = -float(np.ceil(floor - 1e-9))  # whole units
            ub_blocks.append((A_floor, b_floor))
    if ub_blocks:
        A_ub = np.vstack([blk for blk, _ in ub_blocks])
        b_ub = np.concatenate([rhs for _, rhs in ub_blocks])

    bounds = Bounds(lb=lb, ub=ub)
    return MilpProblem(
        c=c, A_eq=A_eq, b_eq=b_eq, bounds=bounds, integrality=integrality,
        index=idx, A_ub=A_ub, b_ub=b_ub,
    )


# Hard ceiling on a single HiGHS solve. A pathological instance can otherwise
# spin a core for minutes; under a request burst that starves the server's
# thread pool and wedges the whole process. On timeout HiGHS returns a
# non-success status, so we degrade to the greedy fallback like any other
# unsolved case — a fast approximate answer beats an unbounded solve.
_SOLVE_TIME_LIMIT_S = 10.0

# Every HiGHS solve in this process runs on ONE dedicated thread.
#
# Concurrent solves deadlock. A mutex around `milp()` was the first fix and is
# NOT enough — measured 2026-08-06 with the lock in place, same tiny input
# (2 SKUs x 2 warehouses x 6 periods), a solve that takes 0.01s alone:
#
#     each concurrency test alone      -> passes in ~1.5s
#     both tests in ONE process        -> wedged, killed at 3m20 (exit 124)
#     8 threads x 2 rounds             -> wedged
#     8 threads x 3 and x 5 rounds     -> clean
#
# So it is a race, and serialising the call does not close it. The thread dump
# shows the expected shape — workers queued on the mutex, one inside
# `_highs_wrapper`, the MAIN thread stuck in `Thread.start()` — which is the
# tell: what breaks is not two solves overlapping, it is HiGHS being ENTERED
# FROM DIFFERENT OS THREADS across a process's life. Its internal scheduler
# does not survive that, and a mutex cannot express "always the same thread".
# A single-worker executor can, and that is the whole reason for it.
#
# (Ruled out, do not re-chase: the hundreds of `Windows fatal exception: access
# violation` lines faulthandler prints are first-chance exceptions HiGHS handles
# internally — a run with 57 of them exits 0 with no errors. And it is not raw
# concurrency: 1 thread x 20 rounds is clean.)
#
# scipy does not forward HiGHS's `threads` option (checked: `_milp` accepts no
# such key), so the solver's internal parallelism cannot be capped from here.
#
# Only the `milp()` call is handed off. Building the problem is pure Python and
# numpy, costs a fraction of the solve, and stays parallel — callers that arrive
# together still overlap on everything except the part that breaks.
#
# This lives in the ENGINE rather than in the API's `solve_slot` because it is a
# property of the solver, not of one caller: a script, the training worker, or a
# future endpoint would otherwise each have to remember. `solve_slot` remains
# the admission control that returns a fast 503 instead of queueing requests.
_SOLVE_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="stockai-milp")

# How long a caller waits for the solver thread before giving up on it. HiGHS
# already gets `time_limit_s`; this is the outer bound that keeps the promise
# the time limit alone cannot keep — that a solve never wedges its caller. If
# the solver thread ever does hang, callers time out and degrade to the greedy
# fallback instead of blocking forever, so the product answers (worse) rather
# than disappearing.
_SOLVE_WAIT_GRACE_S = 5.0


# Past this many decision variables the MILP is not attempted and the greedy
# fallback answers. Read at call time, so a caller sizing its horizon against
# it (backend optimizer_service) and the solve agree on one number.
MAX_VARS_BEFORE_FALLBACK = 5000


def optimize(
    inp: OptimizationInput,
    max_vars_before_fallback: Optional[int] = None,
    time_limit_s: float = _SOLVE_TIME_LIMIT_S,
) -> OptimizationResult:
    """
    Does not raise on structurally-valid-but-incomplete input: an oversized
    problem, missing dict keys, or short/mismatched demand lists all degrade
    to _fallback_recommend (whose own lookups use .get() defaults, see its
    docstring) rather than propagating. This does not cover type-contract
    violations (e.g. a None where OptimizationInput's dataclass declares a
    List/Dict) — those aren't a real path since callers build this from DB
    rows, and are left to raise rather than silently masked.

    A solver time limit (time_limit_s) bounds a single solve; a timed-out
    solve returns a non-success status and degrades to the fallback.
    """
    try:
        idx = VariableIndex(
            inp.skus, inp.warehouses, inp.horizon, _lanes_with_fixed_cost(inp),
            safety_floor=_has_floor(inp))
    except Exception:
        # Even the index can't be built from a sufficiently malformed input
        # (e.g. non-list skus/warehouses) — fall back with an empty index.
        idx = VariableIndex([], [], 0)

    if max_vars_before_fallback is None:
        max_vars_before_fallback = MAX_VARS_BEFORE_FALLBACK
    if idx.n_vars > max_vars_before_fallback:
        return _fallback_recommend(inp, idx)

    try:
        problem = build_problem(inp)
        constraints = [LinearConstraint(problem.A_eq, lb=problem.b_eq, ub=problem.b_eq)]
        if problem.A_ub is not None:
            constraints.append(
                LinearConstraint(problem.A_ub, lb=-np.inf, ub=problem.b_ub))
        res = _SOLVE_EXECUTOR.submit(
            milp,
            problem.c,
            integrality=problem.integrality,
            bounds=problem.bounds,
            constraints=constraints,
            options={"time_limit": time_limit_s},
        ).result(timeout=time_limit_s + _SOLVE_WAIT_GRACE_S)
    except Exception:
        # Includes concurrent.futures.TimeoutError from the wait above: a solver
        # thread that stops answering degrades to the fallback like any other
        # unsolved case, rather than holding the caller.
        return _fallback_recommend(inp, idx)

    if not getattr(res, "success", False):
        return _fallback_recommend(inp, problem.index)

    return _decode_solution(inp, problem, res.x)


def _decode_solution(inp: OptimizationInput, problem: MilpProblem, x) -> OptimizationResult:
    idx = problem.index
    orders, transfers, inventory, shortages = {}, {}, {}, {}
    for i in inp.skus:
        for w in inp.warehouses:
            for t in range(1, inp.horizon + 1):
                orders[(i, w, t)] = round(float(x[idx.order_idx(i, w, t)]), 6)
                inventory[(i, w, t)] = round(float(x[idx.inv_idx(i, w, t)]), 6)
                shortages[(i, w, t)] = round(float(x[idx.short_idx(i, w, t)]), 6)
        for a, b in idx.transfer_pairs():
            for t in range(1, inp.horizon + 1):
                transfers[(i, a, b, t)] = round(float(x[idx.transfer_idx(i, a, b, t)]), 6)

    total_cost = float(problem.c @ x)
    return OptimizationResult(
        orders=orders, transfers=transfers, inventory=inventory,
        shortages=shortages, total_cost=total_cost, status="optimal",
        floor_shortfalls=_floor_shortfalls(inp, inventory),
    )


def _fallback_recommend(inp: OptimizationInput, idx: VariableIndex) -> OptimizationResult:
    """
    Per-(sku, warehouse) ROP-style fallback, ignoring transfers entirely:
    order enough each bucket to cover that bucket's demand net of running
    stock, never going negative. Used when the MILP solve fails, raises, or
    the problem is too large to solve in reasonable time.

    Every lookup into inp's dicts uses .get() with a zero default rather than
    bare `[]` access: this function is optimize()'s last line of defense, so
    it must degrade gracefully on the same malformed/missing key that made
    build_problem raise, instead of raising again itself.

    On-hand stock (`running`) is always available regardless of lead time —
    only NEW orders are gated by lead_time_buckets, mirroring build_problem's
    ub=0 bound on order[i,w,t] for t <= lead: an order can't be placed to
    arrive before its lead time elapses, but stock already on hand is not
    discarded while waiting for it.

    It holds the same safety-stock floor as the MILP: once an order can land,
    each bucket orders up to its demand PLUS the floor, so the fallback does
    not quietly drop the cushion the solve would have kept.
    """
    orders, transfers, inventory, shortages = {}, {}, {}, {}
    total_cost = 0.0
    for i in inp.skus:
        lead = inp.lead_time_buckets.get(i, 0)
        order_cost_i = inp.order_cost.get(i, 0.0)
        holding_cost_i = inp.holding_cost.get(i, 0.0)
        stockout_cost_i = inp.stockout_cost.get(i, 0.0)
        for w in inp.warehouses:
            running = inp.stock0.get((i, w), 0.0)
            demand_list = inp.demand.get((i, w), [])
            floor = max(0.0, float((inp.safety_stock or {}).get((i, w), 0.0) or 0.0))
            floor = float(np.ceil(floor - 1e-9))  # whole units, as in the MILP
            for t in range(1, inp.horizon + 1):
                demand_t = demand_list[t - 1] if t - 1 < len(demand_list) else 0.0
                if t > lead:
                    # naive: order exactly the shortfall against this bucket's
                    # demand plus the safety stock, net of on-hand stock
                    # carried from prior buckets.
                    order_qty = max(0.0, demand_t + floor - running)
                else:
                    # Lead time not yet elapsed: no new order can arrive this
                    # bucket, but on-hand stock still covers demand.
                    order_qty = 0.0
                orders[(i, w, t)] = order_qty
                ending = running + order_qty - demand_t
                shortage = max(0.0, -ending)
                ending = max(0.0, ending)
                inventory[(i, w, t)] = ending
                shortages[(i, w, t)] = shortage
                running = ending
                total_cost += (
                    order_cost_i * order_qty
                    + holding_cost_i * ending
                    + stockout_cost_i * shortage
                )
        for a, b in idx.transfer_pairs():
            for t in range(1, inp.horizon + 1):
                transfers[(i, a, b, t)] = 0.0

    try:
        floor_shortfalls = _floor_shortfalls(inp, inventory)
    except Exception:
        floor_shortfalls = {}
    return OptimizationResult(
        orders=orders, transfers=transfers, inventory=inventory,
        shortages=shortages, total_cost=total_cost, status="fallback",
        floor_shortfalls=floor_shortfalls,
    )
