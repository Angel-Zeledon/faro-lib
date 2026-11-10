"""Constrained purchase plan: the buyer's Excel pass, as one optimisation.

The Panel recommends a quantity per product, one product at a time. A buyer
then fixes that list by hand before it becomes purchase orders: cut it to the
money left in the period, round to the supplier's minimum and to whole cases,
step up to a price break when it pays, pad an order to the supplier's minimum
order value, fit it into whole containers, and bring forward products from the
same supplier that will need ordering soon so they ride the same shipment.
Done one rule at a time those fixes fight each other (rounding up to cases
breaks the budget, cutting for the budget breaks the supplier minimum). This
module solves them together. Pure function, no DB/API — the caller resolves
every number.

Lines
-----
* A NEED line is a product the Panel says to order (PEDIR_YA / PEDIR_PRONTO).
  `need_qty` is the Panel's quantity BEFORE its MOQ floor (the units actually
  needed); the MOQ is a constraint here, so the plan can report what it added.
* A SOON line is a product of the same supplier that does not need ordering
  yet but will within the caller's window. `need_qty` is the quantity it would
  be ordered with then; it is optional and only rides along when that saves
  money (a shipment, container space already paid for, or the cheapest way to
  reach a supplier minimum).

Model (one MILP; all quantities ordered NOW)
--------------------------------------------
  c[i]   int >= 0     cases ordered (units = pack[i] * c[i]; pack 1 = units)
  y[i]   binary       the line is ordered
  s[i]   >= 0         need units left uncovered (need lines only)
  e1[i]  >= 0         units above the need, within the coverage guard
  e2[i]  >= 0         units above the coverage guard
  t[i,k] binary       the order falls in price segment k (k = 0 is the base
                      cost below the first break; all-units pricing)
  x[i,k] >= 0         units priced at tier k (= the whole order when t = 1)
  d[i,k] >= 0         units the discount is credited on (<= x, <= tier min)
  z[S]   binary       supplier S ships now
  n[S]   int >= 0     containers / trucks to supplier S (only with a capacity)
  f[S]   binary       a separate later shipment is still needed for S's soon
                      lines (only for suppliers with soon lines and no capacity)

  need:   pack*c - e1 - e2 + s = need          s <= need
  soon:   pack*c - e1 - e2 - need*y = 0        y <= z[S]
  MOQ:    pack*c >= moq*y        pack*c <= U*y
  tiers:  min_k*t_k <= x_k <= (min_k+1 - gap)*t_k    sum_k t_k + t_0 = y
          0 <= pack*c - sum_k x_k <= (min_1 - gap)*t_0
  value:  v[i] = p0*pack*c + sum_k (p_k - p0)*x[i,k]
  S:      sum units <= M*z    sum units >= min_units*z    sum v >= min_value*z
          sum volume <= cap_v*n    sum weight <= cap_w*n
  joint:  f[S] + y[j] >= 1 for each soon j of S
  budget: sum_{i in B} v[i] <= remaining_B

Objective, in three stages (lexicographic, each stage keeps the previous
optimum): (1) uncover as little PEDIR_YA as possible, valued per unit at the
sale price (else the cost); (2) the same for PEDIR_PRONTO; (3) the cheapest
way to do it: shipments now + a later shipment still needed + holding cost of
anything bought ahead + the full price of units above the coverage guard +
the price-break discount (negative) - the freight a unit saves by riding in a
container already paid for. The base price of a needed unit is not a cost to
minimise: those units are bought now or later anyway.

The plan can always be met by ordering nothing, so it never fails as
"infeasible": what cannot be met shows up as uncovered need, and the report
says which constraint did it (`binding`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Optional

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

KIND_NEED = "need"
KIND_SOON = "soon"
ORDER_SIGNALS = ("PEDIR_YA", "PEDIR_PRONTO")

STATUS_OPTIMAL = "optimal"
STATUS_UNSOLVED = "unsolved"

# Per-line reasons (stable codes, rendered by the frontend).
REASON_MOQ = "moq"
REASON_CASE_PACK = "case_pack"
REASON_PRICE_BREAK = "price_break"
REASON_SUPPLIER_MINIMUM = "supplier_minimum"
REASON_CONTAINER_FILL = "container_fill"
REASON_JOINT = "joint_replenishment"
REASON_BUDGET = "budget"
REASON_COST_UNKNOWN = "cost_unknown"

_EPS = 1e-6
# How far below the next break a segment ends (quantities are whole cases, so
# any gap smaller than a unit is exact; this one is far above solver tolerance).
_SEGMENT_GAP = 1e-3
_SOLVE_TIME_LIMIT_S = 10.0


@dataclass(frozen=True)
class PriceTier:
    min_qty: float
    unit_price: float


@dataclass(frozen=True)
class PlanLine:
    key: str
    sku: str
    supplier: Optional[str]
    kind: str                       # KIND_NEED | KIND_SOON
    signal: str
    need_qty: float
    unit_cost: Optional[float] = None
    sale_price: Optional[float] = None
    moq: float = 1.0
    case_pack: Optional[float] = None
    unit_volume: Optional[float] = None
    unit_weight: Optional[float] = None
    # Units above which the line counts as overstock (the coverage guard).
    # None = the line's own floor: nothing past need/MOQ/case is safe to hold.
    max_qty: Optional[float] = None
    # Money per unit held above the need (holding cost until it sells).
    holding_per_unit: float = 0.0
    # SOON lines: money per unit for arriving `early_days` before needed.
    early_holding_per_unit: float = 0.0
    early_days: float = 0.0
    price_tiers: tuple[PriceTier, ...] = ()


@dataclass(frozen=True)
class SupplierTerms:
    supplier: str
    min_order_value: Optional[float] = None
    min_order_units: Optional[float] = None
    capacity_volume: Optional[float] = None
    capacity_weight: Optional[float] = None
    shipment_cost: float = 0.0


@dataclass(frozen=True)
class BudgetCap:
    key: str
    remaining: float
    line_keys: frozenset


@dataclass
class PlanResult:
    status: str
    lines: list[dict]
    suppliers: list[dict]
    budgets: list[dict]
    binding: list[dict]
    warnings: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"status": self.status, "lines": self.lines, "suppliers": self.suppliers,
                "budgets": self.budgets, "binding": self.binding, "warnings": self.warnings}


# ── helpers ──────────────────────────────────────────────────────────────────

def _pos(value: Any) -> Optional[float]:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def _pack(line: PlanLine) -> float:
    p = _pos(line.case_pack)
    return p if p is not None else 1.0


def _ceil_to(qty: float, step: float) -> float:
    if qty <= 0:
        return 0.0
    return math.ceil(qty / step - 1e-9) * step


def line_floor(line: PlanLine) -> float:
    """The smallest order the line can be placed with: its need, raised to the
    MOQ, rounded up to whole cases."""
    base = max(float(line.need_qty), float(line.moq or 0.0))
    return _ceil_to(base, _pack(line))


def _tiers(line: PlanLine) -> list[PriceTier]:
    """The supplier's ladder: positive minimum and price, one price per minimum
    (the lowest when a ladder repeats one), ascending. Without a base cost
    there is no base segment to price below the first break, so no ladder."""
    if _pos(line.unit_cost) is None:
        return []
    best: dict[float, float] = {}
    for t in line.price_tiers:
        m, p = _pos(t.min_qty), _pos(t.unit_price)
        if m is None or p is None:
            continue
        best[m] = min(p, best.get(m, p))
    return [PriceTier(m, best[m]) for m in sorted(best)]


# ── problem ──────────────────────────────────────────────────────────────────

class _Builder:
    """Allocates variables and rows; nothing else hand-derives an offset."""

    def __init__(self) -> None:
        self.lb: list[float] = []
        self.ub: list[float] = []
        self.integ: list[int] = []
        self.rows: list[dict[int, float]] = []
        self.rlo: list[float] = []
        self.rhi: list[float] = []

    def var(self, lb: float = 0.0, ub: float = np.inf, integer: bool = False) -> int:
        self.lb.append(lb)
        self.ub.append(ub)
        self.integ.append(1 if integer else 0)
        return len(self.lb) - 1

    def row(self, coefs: dict[int, float], lo: float = -np.inf, hi: float = np.inf) -> None:
        self.rows.append(coefs)
        self.rlo.append(lo)
        self.rhi.append(hi)

    def matrix(self, extra: list[np.ndarray]):
        """Sparse: a catalogue of hundreds of lines would be a dense matrix of
        tens of millions of zeros."""
        from scipy.sparse import coo_matrix
        r_idx, c_idx, vals = [], [], []
        for r, coefs in enumerate(self.rows):
            for j, val in coefs.items():
                if val != 0:
                    r_idx.append(r)
                    c_idx.append(j)
                    vals.append(val)
        base = len(self.rows)
        for k, vec in enumerate(extra):
            for j in np.nonzero(vec)[0]:
                r_idx.append(base + k)
                c_idx.append(int(j))
                vals.append(float(vec[j]))
        shape = (max(1, base + len(extra)), len(self.lb))
        return coo_matrix((vals, (r_idx, c_idx)), shape=shape).tocsr()


def _solve(builder: _Builder, c: np.ndarray, extra_rows: list[tuple[np.ndarray, float]]):
    """One HiGHS solve, on the engine's single solver thread (see optimizer)."""
    from forecasting_core.business.optimizer import _SOLVE_EXECUTOR, _SOLVE_WAIT_GRACE_S
    a = builder.matrix([vec for vec, _ in extra_rows])
    lo = list(builder.rlo) + [-np.inf] * len(extra_rows)
    hi = list(builder.rhi) + [bound for _, bound in extra_rows]
    if not lo:
        lo, hi = [-np.inf], [np.inf]
    lo, hi = np.array(lo), np.array(hi)
    res = _SOLVE_EXECUTOR.submit(
        milp, c, integrality=np.array(builder.integ),
        bounds=Bounds(np.array(builder.lb), np.array(builder.ub)),
        constraints=[LinearConstraint(a, lo, hi)],
        options={"time_limit": _SOLVE_TIME_LIMIT_S},
    ).result(timeout=_SOLVE_TIME_LIMIT_S + _SOLVE_WAIT_GRACE_S)
    if not getattr(res, "success", False) or res.x is None:
        return None
    return res


def plan_purchases(
    lines: list[PlanLine],
    suppliers: Optional[list[SupplierTerms]] = None,
    budgets: Optional[list[BudgetCap]] = None,
) -> PlanResult:
    """Solve the constrained plan. Never raises on a solver failure: it returns
    `status="unsolved"` with every line at its own floor and a warning, so the
    caller shows the Panel's numbers rather than an invented plan."""
    keys = [ln.key for ln in lines]
    if len(set(keys)) != len(keys):
        raise ValueError("plan lines need unique keys")
    terms = {t.supplier: t for t in (suppliers or [])}
    budgets = list(budgets or [])
    budgeted = set().union(*[set(b.line_keys) for b in budgets]) if budgets else set()

    warnings: list[dict] = []
    # A line with no cost cannot be counted against a budget: never treat it as
    # free. It is left out of the plan, named, and counted in a warning.
    excluded = {ln.key for ln in lines
                if ln.key in budgeted and _pos(ln.unit_cost) is None}
    if excluded:
        warnings.append({"code": "cost_unknown_in_budget",
                         "params": {"count": sum(1 for ln in lines
                                                 if ln.key in excluded and ln.kind == KIND_NEED)}})
    # Soon lines only ever ride along with a supplier that ships for a need.
    need_suppliers = {ln.supplier for ln in lines if ln.kind == KIND_NEED}
    active = [ln for ln in lines if ln.key not in excluded
              and (ln.kind == KIND_NEED or ln.supplier in need_suppliers)
              and float(ln.need_qty) > 0]

    if not active:
        return _assemble(lines, terms, budgets, {}, excluded, STATUS_OPTIMAL, warnings, None)

    b = _Builder()
    v: dict[str, dict[str, Any]] = {}
    by_supplier: dict[Optional[str], list[PlanLine]] = {}
    for ln in active:
        by_supplier.setdefault(ln.supplier, []).append(ln)

    def _hard_cap(ln: PlanLine) -> float:
        """A bound on units no optimal plan exceeds, scaled to this line."""
        t = terms.get(ln.supplier)
        cap = max(line_floor(ln), float(ln.max_qty or 0.0))
        cap = max([cap] + [float(x.min_qty) for x in _tiers(ln)])
        if t is not None:
            cap += float(t.min_order_units or 0.0)
            p0 = _pos(ln.unit_cost)
            if p0 is not None and _pos(t.min_order_value) is not None:
                cap += float(t.min_order_value) / p0
        return _ceil_to(cap, _pack(ln)) + _pack(ln)

    for ln in active:
        pack = _pack(ln)
        cap = _hard_cap(ln)
        lv: dict[str, Any] = {"pack": pack, "cap": cap}
        lv["c"] = b.var(0, cap / pack, integer=True)
        lv["y"] = b.var(0, 1, integer=True)
        lv["e1"] = b.var(0, np.inf)
        lv["e2"] = b.var(0, np.inf)
        need = float(ln.need_qty)
        b.ub[lv["e1"]] = max(0.0, max(line_floor(ln), float(ln.max_qty or 0.0)) - need)
        if ln.kind == KIND_NEED:
            lv["s"] = b.var(0, need)
            b.row({lv["c"]: pack, lv["e1"]: -1, lv["e2"]: -1, lv["s"]: 1}, need, need)
        else:
            b.row({lv["c"]: pack, lv["e1"]: -1, lv["e2"]: -1, lv["y"]: -need}, 0, 0)
        moq = max(float(ln.moq or 0.0), 0.0)
        if moq > 0:
            b.row({lv["c"]: pack, lv["y"]: -moq}, 0, np.inf)
        b.row({lv["c"]: pack, lv["y"]: -cap}, -np.inf, 0)
        # All-units price ladder, as exact segments: the order falls in exactly
        # one of [0, m1) at the base cost, [m1, m2) at p1, ... [mK, cap] at pK.
        # x_k carries the order when it is in segment k; the base segment's
        # units are q - sum x_k. Exact for any ladder, so a supplier minimum
        # VALUE is met at the price the supplier will actually invoice.
        lv["tiers"] = []
        ladder = [tier for tier in _tiers(ln) if float(tier.min_qty) <= cap]
        if ladder:
            t_base = b.var(0, 1, integer=True)
            lv["t_base"] = t_base
        for k, tier in enumerate(ladder):
            nxt = float(ladder[k + 1].min_qty) if k + 1 < len(ladder) else None
            t_k = b.var(0, 1, integer=True)
            x_k = b.var(0, np.inf)
            # d_k: the units the discount is CREDITED on in the objective — the
            # order up to the tier's own minimum (or the floor, if larger). A
            # unit past that is not a saving: it is a unit bought ahead, and
            # without this cap every discounted unit would look like money
            # saved and the plan would buy up to the coverage guard.
            #
            # A tier past the coverage guard earns no credit at all: stepping up
            # to it would make the product overstock, which the price-break
            # advice already refuses (`price_break_service`, guardrail b). It is
            # still PRICED (x, t) — when a supplier minimum pushes the order
            # past it anyway, the supplier charges the tier price.
            guard_qty = max(line_floor(ln), float(ln.max_qty or 0.0))
            credit_cap = (max(line_floor(ln), float(tier.min_qty))
                          if float(tier.min_qty) <= guard_qty + _EPS else 0.0)
            d_k = b.var(0, credit_cap)
            b.row({d_k: 1, x_k: -1}, -np.inf, 0)
            b.row({x_k: 1, t_k: -(cap if nxt is None else nxt - _SEGMENT_GAP)}, -np.inf, 0)
            b.row({x_k: 1, t_k: -float(tier.min_qty)}, 0, np.inf)
            lv["tiers"].append((tier, t_k, x_k))
            lv.setdefault("credit", []).append((tier, d_k))
        if ladder:
            # One segment when ordered, none when not.
            b.row({**{t_k: 1 for _, t_k, _ in lv["tiers"]}, t_base: 1, lv["y"]: -1}, 0, 0)
            # Base units = q - sum x_k: never negative, and below the first
            # break when the base segment is the one chosen (0 otherwise).
            rest = {lv["c"]: pack, **{x_k: -1 for _, _, x_k in lv["tiers"]}}
            b.row(rest, 0, np.inf)
            b.row({**rest, t_base: -(float(ladder[0].min_qty) - _SEGMENT_GAP)}, -np.inf, 0)
        v[ln.key] = lv

    def _value_coefs(ln: PlanLine) -> dict[int, float]:
        """Money of the line at its tier price. Empty when the cost is unknown."""
        p0 = _pos(ln.unit_cost)
        if p0 is None:
            return {}
        lv = v[ln.key]
        coefs = {lv["c"]: p0 * lv["pack"]}
        for tier, _t, x_k in lv["tiers"]:
            coefs[x_k] = float(tier.unit_price) - p0
        return coefs

    sv: dict[Optional[str], dict[str, Any]] = {}
    for sup, sup_lines in by_supplier.items():
        t = terms.get(sup)
        s_vars: dict[str, Any] = {"z": b.var(0, 1, integer=True)}
        units = {}
        for ln in sup_lines:
            units[v[ln.key]["c"]] = v[ln.key]["pack"]
        big = sum(v[ln.key]["cap"] for ln in sup_lines)
        b.row({**units, s_vars["z"]: -big}, -np.inf, 0)
        for ln in sup_lines:
            if ln.kind == KIND_SOON:
                b.row({v[ln.key]["y"]: 1, s_vars["z"]: -1}, -np.inf, 0)
        if t is not None:
            if _pos(t.min_order_units) is not None:
                b.row({**units, s_vars["z"]: -float(t.min_order_units)}, 0, np.inf)
            # A minimum order VALUE can only be checked against lines with a
            # price; with none priced it is unreachable, so it is not imposed
            # (and the caller is told) rather than silently blocking the order.
            priced = [ln for ln in sup_lines if _pos(ln.unit_cost) is not None]
            if _pos(t.min_order_value) is not None and not priced:
                warnings.append({"code": "supplier_minimum_value_unpriced",
                                 "params": {"supplier": sup}})
            if _pos(t.min_order_value) is not None and priced:
                coefs: dict[int, float] = {}
                for ln in sup_lines:
                    for j, val in _value_coefs(ln).items():
                        coefs[j] = coefs.get(j, 0.0) + val
                coefs[s_vars["z"]] = -float(t.min_order_value)
                b.row(coefs, 0, np.inf)
            cap_v, cap_w = _pos(t.capacity_volume), _pos(t.capacity_weight)
            if cap_v is not None or cap_w is not None:
                s_vars["n"] = b.var(0, np.inf, integer=True)
                if cap_v is not None:
                    b.row({**{v[ln.key]["c"]: v[ln.key]["pack"] * float(ln.unit_volume or 0.0)
                              for ln in sup_lines}, s_vars["n"]: -cap_v}, -np.inf, 0)
                if cap_w is not None:
                    b.row({**{v[ln.key]["c"]: v[ln.key]["pack"] * float(ln.unit_weight or 0.0)
                              for ln in sup_lines}, s_vars["n"]: -cap_w}, -np.inf, 0)
            soon = [ln for ln in sup_lines if ln.kind == KIND_SOON]
            if soon and "n" not in s_vars and float(t.shipment_cost or 0.0) > 0:
                s_vars["f"] = b.var(0, 1, integer=True)
                for ln in soon:
                    b.row({s_vars["f"]: 1, v[ln.key]["y"]: 1}, 1, np.inf)
        sv[sup] = s_vars

    for cap_row in budgets:
        coefs = {}
        for ln in active:
            if ln.key in cap_row.line_keys:
                for j, val in _value_coefs(ln).items():
                    coefs[j] = coefs.get(j, 0.0) + val
        if coefs:
            b.row(coefs, -np.inf, max(0.0, float(cap_row.remaining)))

    n = len(b.lb)

    def _uncovered_vec(signal: str) -> np.ndarray:
        vec = np.zeros(n)
        for ln in active:
            if ln.kind == KIND_NEED and ln.signal == signal:
                weight = _pos(ln.sale_price) or _pos(ln.unit_cost) or 1.0
                vec[v[ln.key]["s"]] = weight
        return vec

    money = np.zeros(n)
    for ln in active:
        lv = v[ln.key]
        p0 = _pos(ln.unit_cost) or 0.0
        money[lv["e1"]] += float(ln.holding_per_unit)
        money[lv["e2"]] += float(ln.holding_per_unit) + p0
        if ln.kind == KIND_SOON:
            money[lv["y"]] += float(ln.early_holding_per_unit) * float(ln.need_qty)
        for tier, d_k in lv.get("credit", []):
            money[d_k] += float(tier.unit_price) - p0
        t = terms.get(ln.supplier)
        if t is not None and "n" in sv[ln.supplier] and float(t.shipment_cost or 0.0) > 0:
            share = 0.0
            if _pos(t.capacity_volume) is not None:
                share = max(share, float(ln.unit_volume or 0.0) / float(t.capacity_volume))
            if _pos(t.capacity_weight) is not None:
                share = max(share, float(ln.unit_weight or 0.0) / float(t.capacity_weight))
            credit = float(t.shipment_cost) * share
            # Freight a unit bought ahead saves on a later shipment: only for
            # units that would otherwise travel later (bought ahead), never for
            # units above the coverage guard.
            money[lv["e1"]] -= credit
            if ln.kind == KIND_SOON:
                money[lv["y"]] -= credit * float(ln.need_qty)
    for sup, s_vars in sv.items():
        t = terms.get(sup)
        cost = float(t.shipment_cost or 0.0) if t is not None else 0.0
        if cost > 0:
            money[s_vars["n"] if "n" in s_vars else s_vars["z"]] += cost
            if "f" in s_vars:
                money[s_vars["f"]] += cost

    try:
        locks: list[tuple[np.ndarray, float]] = []
        for signal in ORDER_SIGNALS:
            vec = _uncovered_vec(signal)
            if not vec.any():
                continue
            res = _solve(b, vec, locks)
            if res is None:
                raise RuntimeError("stage failed")
            best = float(vec @ res.x)
            locks.append((vec, best + 1e-7 * max(1.0, abs(best)) + 1e-6))
        res = _solve(b, money, locks)
        if res is None:
            raise RuntimeError("stage failed")
    except Exception:
        warnings.append({"code": "constraints_not_applied", "params": {}})
        return _assemble(lines, terms, budgets, {}, excluded, STATUS_UNSOLVED, warnings, None)

    x = res.x
    solved = {}
    for ln in active:
        lv = v[ln.key]
        qty = round(lv["pack"] * round(float(x[lv["c"]])), 6)
        tier = None
        for t_obj, t_k, _x_k in lv["tiers"]:
            if round(float(x[t_k])) == 1:
                tier = t_obj
        solved[ln.key] = {
            "qty": qty,
            "short": round(float(x[lv["s"]]), 6) if "s" in lv else 0.0,
            "tier": tier,
        }
    sup_out = {}
    for sup, s_vars in sv.items():
        sup_out[sup] = {
            "ships": round(float(x[s_vars["z"]])) == 1,
            "containers": round(float(x[s_vars["n"]])) if "n" in s_vars else None,
            "later_shipment": (round(float(x[s_vars["f"]])) == 1) if "f" in s_vars else None,
        }
    return _assemble(lines, terms, budgets, solved, excluded, STATUS_OPTIMAL, warnings, sup_out)


# ── reporting ────────────────────────────────────────────────────────────────

def _unit_price(line: PlanLine, tier: Optional[PriceTier]) -> Optional[float]:
    if tier is not None:
        return float(tier.unit_price)
    return _pos(line.unit_cost)


def _assemble(lines, terms, budgets, solved, excluded, status, warnings, sup_out) -> PlanResult:
    out_lines: list[dict] = []
    for ln in lines:
        floor = line_floor(ln) if ln.kind == KIND_NEED else 0.0
        if ln.key in excluded:
            qty, short, tier = 0.0, float(ln.need_qty) if ln.kind == KIND_NEED else 0.0, None
        elif status != STATUS_OPTIMAL:
            # Unsolved: each need line at its own floor, nothing brought forward.
            qty, short, tier = floor, 0.0, None
        elif ln.key in solved:
            qty, short, tier = solved[ln.key]["qty"], solved[ln.key]["short"], solved[ln.key]["tier"]
        else:
            qty, short, tier = 0.0, 0.0, None
        price = _unit_price(ln, tier)
        out_lines.append({
            "key": ln.key, "sku": ln.sku, "supplier": ln.supplier, "kind": ln.kind,
            "signal": ln.signal, "need_qty": float(ln.need_qty),
            "floor_qty": floor, "planned_qty": qty,
            "uncovered_qty": round(short, 6),
            "unit_cost": _pos(ln.unit_cost), "unit_price": price,
            "value": None if price is None else round(price * qty, 2),
            "price_tier_min_qty": None if tier is None else float(tier.min_qty),
            "early_days": float(ln.early_days) if ln.kind == KIND_SOON else None,
            "reasons": [],
        })
    by_key = {o["key"]: o for o in out_lines}
    line_by_key = {ln.key: ln for ln in lines}

    # Suppliers: what ships, its money, units, volume, weight and fill.
    sup_rows: list[dict] = []
    for sup in sorted({ln.supplier for ln in lines}, key=lambda s: (s is None, s or "")):
        mine = [o for o in out_lines if o["supplier"] == sup and o["planned_qty"] > 0]
        t = terms.get(sup)
        units = sum(o["planned_qty"] for o in mine)
        value = sum(o["value"] or 0.0 for o in mine)
        volume = sum(o["planned_qty"] * float(line_by_key[o["key"]].unit_volume or 0.0) for o in mine)
        weight = sum(o["planned_qty"] * float(line_by_key[o["key"]].unit_weight or 0.0) for o in mine)
        info = (sup_out or {}).get(sup) or {}
        containers = info.get("containers")
        row = {
            "supplier": sup, "lines": len(mine), "units": round(units, 6),
            "value": round(value, 2), "volume": round(volume, 6), "weight": round(weight, 6),
            "unknown_cost_lines": sum(1 for o in mine if o["value"] is None),
            "min_order_value": None if t is None else _pos(t.min_order_value),
            "min_order_units": None if t is None else _pos(t.min_order_units),
            "capacity_volume": None if t is None else _pos(t.capacity_volume),
            "capacity_weight": None if t is None else _pos(t.capacity_weight),
            "shipment_cost": 0.0 if t is None else float(t.shipment_cost or 0.0),
            "containers": containers,
            "fill_volume": (round(volume / (containers * t.capacity_volume), 4)
                            if containers and t is not None and _pos(t.capacity_volume) else None),
            "fill_weight": (round(weight / (containers * t.capacity_weight), 4)
                            if containers and t is not None and _pos(t.capacity_weight) else None),
            "missing_volume_lines": sum(1 for o in mine if t is not None and _pos(t.capacity_volume)
                                        and _pos(line_by_key[o["key"]].unit_volume) is None),
            "missing_weight_lines": sum(1 for o in mine if t is not None and _pos(t.capacity_weight)
                                        and _pos(line_by_key[o["key"]].unit_weight) is None),
            "later_shipment_avoided": (info.get("later_shipment") is False),
        }
        sup_rows.append(row)
        if row["missing_volume_lines"] or row["missing_weight_lines"]:
            warnings.append({"code": "container_missing_size",
                             "params": {"supplier": sup,
                                        "count": max(row["missing_volume_lines"],
                                                     row["missing_weight_lines"])}})
    sup_by = {r["supplier"]: r for r in sup_rows}

    # Budgets: used money and whether it bound.
    budget_rows = []
    for cap_row in budgets:
        used = sum(by_key[k]["value"] or 0.0 for k in cap_row.line_keys if k in by_key)
        remaining = max(0.0, float(cap_row.remaining))
        uncovered = [by_key[k] for k in cap_row.line_keys
                     if k in by_key and by_key[k]["kind"] == KIND_NEED
                     and by_key[k]["uncovered_qty"] > _EPS and k not in excluded]
        budget_rows.append({
            "key": cap_row.key, "remaining": round(remaining, 2), "used": round(used, 2),
            "left": round(remaining - used, 2),
            "binding": bool(uncovered) and status == STATUS_OPTIMAL,
        })
    binding_budgets = [r for r in budget_rows if r["binding"]]

    # Reasons per line, then the summary of what bound and what it cost.
    agg: dict[str, dict] = {}

    def _add(code: str, key: str, units: float = 0.0, money: float = 0.0, **params):
        entry = agg.setdefault(code, {"constraint": code, "products": 0, "units": 0.0,
                                      "value": 0.0, "skus": []})
        entry["products"] += 1
        entry["units"] = round(entry["units"] + units, 6)
        entry["value"] = round(entry["value"] + money, 2)
        entry["skus"].append(by_key[key]["sku"])
        for k2, val in params.items():
            entry.setdefault(k2, val)

    leftover: dict[str, float] = {}
    for o in out_lines:
        ln = line_by_key[o["key"]]
        p = o["unit_price"] or 0.0
        if o["key"] in excluded:
            o["reasons"].append(REASON_COST_UNKNOWN)
            continue
        if status != STATUS_OPTIMAL:
            continue
        if ln.kind == KIND_SOON:
            if o["planned_qty"] > 0:
                o["reasons"].append(REASON_JOINT)
                _add(REASON_JOINT, o["key"], o["planned_qty"], (o["value"] or 0.0))
            continue
        if o["uncovered_qty"] > _EPS and not any(o["key"] in r.line_keys for r in budgets):
            # Nothing but a budget can leave need uncovered (ordering more is
            # always allowed); said as it is if that ever stops being true.
            o["reasons"].append("uncovered")
        elif o["uncovered_qty"] > _EPS:
            o["reasons"].append(REASON_BUDGET)
            entry = agg.setdefault(REASON_BUDGET, {
                "constraint": REASON_BUDGET, "products": 0, "units": 0.0, "value": 0.0,
                "skus": [], "stays": {"PEDIR_YA": 0, "PEDIR_PRONTO": 0},
                "partial": 0, "budgets": [r["key"] for r in binding_budgets]})
            entry["products"] += 1
            entry["units"] = round(entry["units"] + o["uncovered_qty"], 6)
            entry["value"] = round(entry["value"] + o["uncovered_qty"] * (_pos(ln.unit_cost) or 0.0), 2)
            entry["skus"].append(o["sku"])
            if ln.signal in entry["stays"]:
                entry["stays"][ln.signal] += 1
            if o["planned_qty"] > 0:
                entry["partial"] += 1
        if o["planned_qty"] <= 0:
            continue
        need = float(ln.need_qty)
        pack = _pack(ln)
        moq = float(ln.moq or 0.0)
        # Walk the floor: need -> MOQ -> whole cases -> whatever came on top.
        level = min(o["planned_qty"], need)
        if moq > level + _EPS and o["planned_qty"] >= moq - _EPS:
            o["reasons"].append(REASON_MOQ)
            _add(REASON_MOQ, o["key"], moq - level, (moq - level) * p)
            level = moq
        cased = min(_ceil_to(level, pack), o["planned_qty"])
        if pack > 1 and cased > level + _EPS:
            o["reasons"].append(REASON_CASE_PACK)
            _add(REASON_CASE_PACK, o["key"], cased - level, (cased - level) * p)
            level = cased
        extra = o["planned_qty"] - level
        if extra > _EPS and o["price_tier_min_qty"] is not None                 and o["price_tier_min_qty"] > level + _EPS:
            stepped = min(extra, _ceil_to(o["price_tier_min_qty"], pack) - level)
            saving = ((_pos(ln.unit_cost) or 0.0) - p) * o["planned_qty"]
            o["reasons"].append(REASON_PRICE_BREAK)
            _add(REASON_PRICE_BREAK, o["key"], stepped, stepped * p, saving=0.0)
            agg[REASON_PRICE_BREAK]["saving"] = round(
                agg[REASON_PRICE_BREAK].get("saving", 0.0) + saving, 2)
            extra -= stepped
        if extra > _EPS:
            leftover[o["key"]] = extra
    # What is still on top is the supplier minimum's (up to the gap the lines
    # left below it) and then the container's: space already paid for, filled
    # with units that sell within the coverage guard.
    for sup in sorted({line_by_key[k].supplier for k in leftover}, key=lambda x: x or ""):
        t = terms.get(sup)
        mine = [o for o in out_lines if o["supplier"] == sup and o["planned_qty"] > 0]
        base_units = sum(o["planned_qty"] - leftover.get(o["key"], 0.0) for o in mine)
        base_value = sum((o["planned_qty"] - leftover.get(o["key"], 0.0)) * (o["unit_price"] or 0.0)
                         for o in mine)
        gap_units = max(0.0, float((t.min_order_units if t else 0) or 0.0) - base_units)
        gap_value = max(0.0, float((t.min_order_value if t else 0) or 0.0) - base_value)
        has_min = t is not None and bool(_pos(t.min_order_value) or _pos(t.min_order_units))
        containers = (sup_by.get(sup) or {}).get("containers")
        for o in sorted((o for o in mine if o["key"] in leftover), key=lambda o: o["key"]):
            extra = leftover[o["key"]]
            price = o["unit_price"] or 0.0
            for_min = 0.0
            if gap_units > _EPS or gap_value > _EPS:
                by_value = math.ceil(gap_value / price - 1e-9) if price > 0 else 0.0
                for_min = min(extra, max(gap_units, by_value))
                gap_units = max(0.0, gap_units - for_min)
                gap_value = max(0.0, gap_value - for_min * price)
            fill = extra - for_min
            if fill > _EPS and not containers and has_min:
                # Whole cases past the gap: still the minimum's doing.
                for_min, fill = extra, 0.0
            if for_min > _EPS:
                o["reasons"].append(REASON_SUPPLIER_MINIMUM)
                _add(REASON_SUPPLIER_MINIMUM, o["key"], for_min, for_min * price)
            if fill > _EPS and containers:
                o["reasons"].append(REASON_CONTAINER_FILL)
                _add(REASON_CONTAINER_FILL, o["key"], fill, fill * price)
    # The tier discount also applies to lines whose floor already reached it.
    for o in out_lines:
        ln = line_by_key[o["key"]]
        if (status == STATUS_OPTIMAL and o["price_tier_min_qty"] is not None
                and REASON_PRICE_BREAK not in o["reasons"]):
            saving = ((_pos(ln.unit_cost) or 0.0) - (o["unit_price"] or 0.0)) * o["planned_qty"]
            entry = agg.setdefault(REASON_PRICE_BREAK, {"constraint": REASON_PRICE_BREAK,
                                                        "products": 0, "units": 0.0,
                                                        "value": 0.0, "skus": []})
            entry["saving"] = round(entry.get("saving", 0.0) + saving, 2)
    if REASON_JOINT in agg:
        avoided = [r for r in sup_rows if r["later_shipment_avoided"]]
        agg[REASON_JOINT]["shipments_saved"] = len(avoided)
        agg[REASON_JOINT]["shipment_cost_saved"] = round(
            sum(r["shipment_cost"] for r in avoided), 2)
    for r in sup_rows:
        if r["containers"]:
            entry = agg.setdefault("container", {"constraint": "container", "products": 0,
                                                 "units": 0.0, "value": 0.0, "skus": [],
                                                 "suppliers": []})
            entry["suppliers"].append({
                "supplier": r["supplier"], "containers": r["containers"],
                "fill_volume": r["fill_volume"], "fill_weight": r["fill_weight"],
                "shipment_cost": round(r["shipment_cost"] * r["containers"], 2)})
        if r["lines"] and (r["min_order_value"] or r["min_order_units"]):
            entry = agg.get(REASON_SUPPLIER_MINIMUM)
            if entry is not None:
                entry.setdefault("suppliers", [])
                if r["supplier"] not in [s["supplier"] for s in entry["suppliers"]]:
                    entry["suppliers"].append({"supplier": r["supplier"],
                                               "min_order_value": r["min_order_value"],
                                               "min_order_units": r["min_order_units"],
                                               "value": r["value"], "units": r["units"]})
    order = [REASON_BUDGET, REASON_SUPPLIER_MINIMUM, "container", REASON_MOQ, REASON_CASE_PACK,
             REASON_PRICE_BREAK, REASON_JOINT, REASON_CONTAINER_FILL]
    binding = [agg[k] for k in order if k in agg]
    for entry in binding:
        entry["skus"] = sorted(set(entry["skus"]))
    return PlanResult(status=status, lines=out_lines, suppliers=sup_rows,
                      budgets=budget_rows, binding=binding, warnings=warnings)
