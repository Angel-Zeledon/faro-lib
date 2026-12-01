"""Money at risk: the arithmetic, and nothing else.

For a commitment the outlook calls `will_miss` or `at_risk`: the shortfall in
units times the unit selling price, and (when the unit cost is known) the margin
on those units. Whole-number arithmetic on exact decimals: units are counted in
hundredths, prices in ten-thousandths, amounts in cents, so no float ever
multiplies another float and a total is the exact sum of the rows on screen.

The rules:

* Only `at_risk` and `will_miss` rows are eligible; others are `not_applicable`.
* Units = the shortfall rounded to 2 decimals, half to even on the float's exact
  binary value. No shortfall figure: `no_shortfall`, excluded.
* Price and cost round to 4 decimals the same way. Missing, not finite, not
  above zero (or rounding to zero) or above 1e9 is NOT AVAILABLE: a zero is not
  a price. No price: `no_price`, excluded, counted.
* amount = units x price, to cents half up (ties away from zero); margin =
  units x (price - cost), signed, to cents half away from zero. No cost: the
  amount counts, the margin does not.
"""
from __future__ import annotations

import math
from decimal import ROUND_HALF_EVEN, Context, Decimal
from typing import Optional

UNITS_PLACES = 2
PRICE_PLACES = 4
MAX_UNITS = 1e12
MAX_PRICE = 1e9
# units(1e-2) x price(1e-4) is 1e-6 of a currency unit; cents are 1e-2.
MICRO_PER_CENT = 10_000

_CTX = Context(prec=60)
ELIGIBLE = ("at_risk", "will_miss")

# What the commitment's own contract says about its SKU's unit price.
CONTRACT_ABSENT = ("absent", None)
CONTRACT_CONFLICT = ("conflict", None)


def contract_set(price: float) -> tuple:
    return ("set", price)


def resolve_price(contract: tuple, sku_price: Optional[float]) -> tuple[Optional[float], Optional[str]]:
    """The unit selling price of a commitment: the contract's price when the
    contract states one, else the SKU's price. A contract price that exists but
    cannot be used is NOT replaced by the SKU price (that would quote the
    customer a number the customer never agreed to)."""
    kind, value = contract
    if kind == "set":
        return value, "contract"
    if kind == "conflict":
        return None, None
    if sku_price is not None:
        return sku_price, "sku"
    return None, None


def scaled(x: Optional[float], places: int, cap: float) -> Optional[int]:
    """x rounded half-even to `places` decimals as an integer count of that
    unit, or None when x is missing, not finite, negative or above `cap`."""
    if x is None or not math.isfinite(x) or x < 0 or x > cap:
        return None
    q = Decimal(x).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN, context=_CTX)
    return int(q.scaleb(places))


def positive_price(x: Optional[float]) -> Optional[int]:
    """A usable price or cost in ten-thousandths: None for missing, zero or worse."""
    s = scaled(x, PRICE_PLACES, MAX_PRICE)
    return s if s else None


def to_cents(micro: int) -> int:
    """Divide by 10,000, rounding half away from zero."""
    half = MICRO_PER_CENT // 2
    if micro >= 0:
        return (micro + half) // MICRO_PER_CENT
    return -((-micro + half) // MICRO_PER_CENT)


def money(eligible: bool, shortfall: Optional[float], shortfall_is_minimum: bool,
          price: Optional[float], cost: Optional[float]) -> dict:
    def out(status: str, margin_status: str) -> dict:
        return {"status": status, "amount_cents": None, "margin_cents": None,
                "margin_status": margin_status, "is_minimum": False}

    if not eligible:
        return out("not_applicable", "not_applicable")
    units = scaled(shortfall, UNITS_PLACES, MAX_UNITS)
    if units is None:
        return out("no_shortfall", "no_shortfall")
    p = positive_price(price)
    if p is None:
        return out("no_price", "no_price")
    c = positive_price(cost)
    if c is not None:
        margin, margin_status = to_cents(units * (p - c)), "computed"
    else:
        margin, margin_status = None, "no_cost"
    return {"status": "computed", "amount_cents": to_cents(units * p), "margin_cents": margin,
            "margin_status": margin_status, "is_minimum": bool(shortfall_is_minimum)}


def rollup(rows: list[dict]) -> dict:
    t = {"eligible": 0, "computed": 0, "excluded_no_price": 0, "excluded_no_shortfall": 0,
         "amount_cents": 0, "has_minimum": False, "margin_rows": 0, "margin_cents": 0,
         "margin_excluded": 0}
    for r in rows:
        if r["status"] == "not_applicable":
            continue
        t["eligible"] += 1
        if r["status"] == "computed":
            t["computed"] += 1
            t["amount_cents"] += r["amount_cents"] or 0
            t["has_minimum"] = t["has_minimum"] or r["is_minimum"]
        elif r["status"] == "no_price":
            t["excluded_no_price"] += 1
        else:
            t["excluded_no_shortfall"] += 1
        if r["margin_status"] == "computed" and r["margin_cents"] is not None:
            t["margin_rows"] += 1
            t["margin_cents"] += r["margin_cents"]
        else:
            t["margin_excluded"] += 1
    return t


def fmt_cents(c: Optional[int]) -> Optional[str]:
    """Exact decimal text of an integer number of cents, e.g. -5 -> '-0.05'."""
    if c is None:
        return None
    sign = "-" if c < 0 else ""
    c = abs(c)
    return f"{sign}{c // 100}.{c % 100:02d}"


def fmt_price(x: Optional[float]) -> Optional[str]:
    """A price or cost the way it is used: 4 decimals, exact text; None when it
    is not available under the rules above."""
    p = positive_price(x)
    if p is None:
        return None
    return f"{p // 10_000}.{p % 10_000:04d}"
