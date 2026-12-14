"""The arithmetic of sharing scarce stock among committed customers.

Originally ported from the Rust API (retired 2026-11-30). Pure integers, no I/O,
no clock: every amount is in micro-units (1e-6 of a unit) and every day is a
plain day number, so the result is EXACT and the same inputs give the same
answer on every machine. The independent reference
(`tests/reference/allocation_reference.py`) is compared with this module for
exact equality in `test_port_allocation.py`.

The model. One SKU, one supply timeline `S(t)`: the stock on hand plus every
confirmed arrival dated on or before day `t`. A claim is a commitment's expected
units (quantity x probability) due on its delivery day. A claim can only be
served from supply that exists by its day, so an allocation `x` is feasible
when, for EVERY day `t`:

    sum of x[i] over claims with effective day <= t   <=   S(t)

(a claim overdue today counts as due today). Supply that arrives after a
claim's day never serves it. The order of service:

1. Tiers, lowest number first (tier 1 is served before tier 2 ...). A tier is
   served completely, as far as the supply allows, before the next one sees a
   unit.
2. Inside a tier, either earliest delivery date first (ties by id), or, for a
   fair-share tier, proportionally: every member gets the same fraction of its
   units, found by progressive filling so that a member whose date is capped by
   early supply does not hold back members due later.

It is ADVISORY: nothing here (or in its callers) writes a stock row.
"""
from __future__ import annotations

import bisect
import hashlib
import math
from dataclasses import dataclass, field
from datetime import date
from typing import Optional

DEFAULT_TIER = 5
MIN_TIER = 1
MAX_TIER = 9
# More commitments than this on one SKU is refused rather than answered slowly
# (the allocation is quadratic in the number of claims).
MAX_CLAIMS_PER_SKU = 5000


def round_half_away(x: float) -> float:
    """f64::round: halves away from zero (Python's `round` is half-to-even)."""
    a = abs(x)
    f = math.floor(a)
    r = f + 1 if a - f >= 0.5 else f
    return math.copysign(r, x)


def to_micro(quantity: float, probability: float) -> int:
    """Micro-units of a commitment's expected units: `round(quantity x
    probability x 1e6)`, never below 1 so a tiny claim still shows up."""
    v = round_half_away(quantity * probability * 1e6)
    if not math.isfinite(v) or v < 1.0:
        return 1
    if v >= 9.0e15:
        return 9_000_000_000_000_000
    return int(v)


def micro_to_units(m: int) -> float:
    return m / 1e6


units = micro_to_units


def day_number(d: date) -> int:
    return d.toordinal()


def allocate(claims: list[dict], today: int, stock: int, arrivals: list[dict],
             fair_tiers: list[int]) -> list[int]:
    """What each claim gets, in the order the claims were given, in micro-units
    (`0 <= allocated <= units`). claims: [{id, tier, delivery_day, units}],
    arrivals: [{day|None, qty}]."""
    n = len(claims)
    eff = [max(c["delivery_day"], today) for c in claims]
    units_ = [max(c["units"], 0) for c in claims]
    alloc = [0] * n

    base = max(stock, 0)
    steps = [(max(today if a["day"] is None else a["day"], today), a["qty"]) for a in arrivals if a["qty"] > 0]

    days = sorted(set(eff) | {d for d, _ in steps})
    supply = [base + sum(q for d, q in steps if d <= t) for t in days]
    at = [bisect.bisect_left(days, e) for e in eff]
    # cum[k]: units allocated so far to claims due on or before days[k].
    cum = [0] * len(days)

    for tier in sorted({c["tier"] for c in claims}):
        members = [i for i in range(n) if claims[i]["tier"] == tier]
        if tier in fair_tiers:
            _fair_fill(members, at, units_, alloc, cum, supply)
        else:
            members.sort(key=lambda i: (claims[i]["delivery_day"], claims[i]["id"]))
            for i in members:
                x = units_[i]
                for k in range(at[i], len(days)):
                    x = min(x, supply[k] - cum[k])
                x = max(x, 0)
                alloc[i] = x
                for k in range(at[i], len(cum)):
                    cum[k] += x
    return alloc


def _fair_fill(members: list[int], at: list[int], units_: list[int], alloc: list[int], cum: list[int],
               supply: list[int]) -> None:
    """Progressive filling for one fair-share tier. All still-active members
    share one ratio; the binding day is the one whose slack (supply minus what
    is already fixed on claims due by then) divided by the active units due by
    then is smallest. Members due by that day are frozen at
    `floor(ratio * units)`, the rest continue with the slack that is left."""
    active = list(members)
    while active:
        u_act = [0] * len(cum)
        for m in active:
            u_act[at[m]] += units_[m]
        for k in range(1, len(u_act)):
            u_act[k] += u_act[k - 1]
        # (slack, active units, day index) of the tightest day; ties keep the LATER day.
        best: Optional[tuple[int, int, int]] = None
        for k in range(len(cum)):
            if u_act[k] == 0:
                continue
            slack = max(supply[k] - cum[k], 0)
            if slack >= u_act[k]:
                continue  # everyone due by this day fits in full
            if best is None or slack * best[1] <= best[0] * u_act[k]:
                best = (slack, u_act[k], k)
        if best is None:
            for m in active:
                alloc[m] = units_[m]
                for k in range(at[m], len(cum)):
                    cum[k] += units_[m]
            return
        slack, total, k_star = best
        still = []
        for m in active:
            if at[m] <= k_star:
                x = slack * units_[m] // total
                alloc[m] = x
                for k in range(at[m], len(cum)):
                    cum[k] += x
            else:
                still.append(m)
        active = still


# -- Engine -------------------------------------------------------------------

def customer_key(name: str) -> str:
    """The key a free-text customer name is matched with."""
    return name.strip().casefold()


@dataclass
class Policy:
    # customer_key -> (display name, tier)
    priorities: dict[str, tuple[str, int]] = field(default_factory=dict)
    fair_tiers: list[int] = field(default_factory=list)

    def with_overrides(self, tier_overrides: list[tuple[str, int]], fair_tiers: Optional[list[int]]) -> "Policy":
        """The saved policy with what-if overrides laid over it."""
        p = Policy(dict(self.priorities), list(self.fair_tiers))
        for customer, tier in tier_overrides:
            p.priorities[customer_key(customer)] = (customer.strip(), tier)
        if fair_tiers is not None:
            p.fair_tiers = sorted(set(fair_tiers))
        return p

    def tier_of(self, customer: Optional[str]) -> tuple[int, str]:
        key = customer_key(customer) if customer is not None else ""
        hit = self.priorities.get(key) if key else None
        if hit is not None:
            return hit[1], "customer"
        return DEFAULT_TIER, "default"


@dataclass
class OpenCommitment:
    id: str
    sku: str
    customer: Optional[str]
    delivery_date: date
    quantity: float
    probability: float


@dataclass
class ArrivalDetail:
    kind: str  # po | transfer | what_if
    reference: str
    qty_micro: int
    date: Optional[date]
    # supplier_promise | lead_time | transfer | no_lead_time | overdue | what_if
    source: str


@dataclass
class SkuSupply:
    # Micro-units on hand across warehouses; None = no stock row at all.
    stock_micro: Optional[int] = None
    counted: list[ArrivalDetail] = field(default_factory=list)
    uncounted: list[ArrivalDetail] = field(default_factory=list)


@dataclass
class Line:
    commitment_id: str
    customer: Optional[str]
    tier: int
    tier_source: str
    delivery_date: date
    overdue: bool
    quantity: float
    probability: float
    units_micro: int
    allocated_micro: int = 0

    @property
    def short_micro(self) -> int:
        return self.units_micro - self.allocated_micro


@dataclass
class SkuResult:
    sku: str
    # "ok", or "stock_unknown" when the SKU has no stock row (nothing is allocated).
    status: str
    lines: list[Line]
    stock_micro: Optional[int]
    counted: list[ArrivalDetail]
    uncounted: list[ArrivalDetail]
    fair_tiers: list[int]
    result_hash: str = ""

    def demand_micro(self) -> int:
        return sum(l.units_micro for l in self.lines)

    def allocated_micro(self) -> int:
        return sum(l.allocated_micro for l in self.lines)

    def short_micro(self) -> int:
        return self.demand_micro() - self.allocated_micro()

    def contested(self) -> bool:
        return self.status == "ok" and self.short_micro() > 0


def compute_sku(sku: str, commitments: list[OpenCommitment], supply: SkuSupply,
                extra: list[tuple[date, int]], policy: Policy, today: date) -> SkuResult:
    """One SKU's allocation. `extra` are what-if arrivals (a hypothetical
    order). Lines come back in service order: tier, then delivery date, then id."""
    lines: list[Line] = []
    for c in commitments:
        tier, source = policy.tier_of(c.customer)
        name = c.customer.strip() if c.customer is not None else None
        lines.append(Line(
            commitment_id=c.id, customer=name or None, tier=tier, tier_source=source,
            delivery_date=c.delivery_date, overdue=c.delivery_date < today, quantity=c.quantity,
            probability=c.probability, units_micro=to_micro(c.quantity, c.probability)))
    lines.sort(key=lambda l: (l.tier, l.delivery_date, l.commitment_id))

    result = SkuResult(sku=sku, status="ok", lines=lines, stock_micro=supply.stock_micro,
                       counted=list(supply.counted), uncounted=list(supply.uncounted),
                       fair_tiers=list(policy.fair_tiers))
    for d, qty in extra:
        result.counted.append(ArrivalDetail("what_if", "", qty, d, "what_if"))
    if supply.stock_micro is None:
        # No stock row: no verdict. Never a zero that reads as "all short".
        result.status = "stock_unknown"
        result.result_hash = hash_of(result, today)
        return result
    claims = [{"id": l.commitment_id, "tier": l.tier, "delivery_day": day_number(l.delivery_date),
               "units": l.units_micro} for l in result.lines]
    arrivals = [{"day": day_number(a.date) if a.date is not None else None, "qty": a.qty_micro}
                for a in result.counted]
    got = allocate(claims, day_number(today), supply.stock_micro, arrivals, policy.fair_tiers)
    for line, a in zip(result.lines, got):
        line.allocated_micro = a
    result.result_hash = hash_of(result, today)
    return result


def _opt(v: Optional[int]) -> str:
    """The `Some(n)` / `None` text of an optional integer, the form hashes
    already minted (by the retired Rust service too) were computed over."""
    return "None" if v is None else f"Some({v})"


def hash_of(r: SkuResult, today: date) -> str:
    """SHA-256 over every input the allocation read and every number it produced."""
    s = f'v1|{r.sku}|{day_number(today)}|"{r.status}"|{_opt(r.stock_micro)}'
    for a in r.counted:
        s += f"|a:{a.kind}:{_opt(day_number(a.date) if a.date is not None else None)}:{a.qty_micro}"
    s += "|f:[" + ", ".join(str(t) for t in r.fair_tiers) + "]"
    for l in r.lines:
        s += f"|l:{l.commitment_id}:{l.tier}:{day_number(l.delivery_date)}:{l.units_micro}:{l.allocated_micro}"
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def arrival_json(a: ArrivalDetail) -> dict:
    return {"kind": a.kind, "reference": a.reference or None, "quantity": units(a.qty_micro),
            "date": a.date.isoformat() if a.date is not None else None, "source": a.source}
