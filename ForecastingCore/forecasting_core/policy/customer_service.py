"""Customer service metrics, credit factor and burst attribution (pure stdlib, wired later by C28/C29).

Evaluable-line rule (all rate functions): a line is evaluable when it has shipped
(`ship_date` set) or `(promised_date or due_date) + grace_days < today`. Lines not yet due
are excluded from numerator and denominator; a line with ordered_qty = 0 is excluded from
the line-based rates and contributes 0 to the unit rate.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from datetime import date, timedelta
from typing import Iterable, Mapping


@dataclass(frozen=True)
class OrderLine:
    order_ref: str
    line_ref: str
    customer: str
    item: str
    ordered_qty: float
    shipped_qty: float
    due_date: date
    promised_date: date | None = None
    ship_date: date | None = None


def _target(line: OrderLine) -> date:
    return line.promised_date or line.due_date


def _evaluable(lines: Iterable[OrderLine], today: date, grace_days: int = 0) -> list[OrderLine]:
    # a ship_date after today is a plan, not a fact: the line is not evaluable yet
    return [
        ln for ln in lines
        if ln.ordered_qty > 0
        and (ln.ship_date is None or ln.ship_date <= today)
        and (ln.ship_date is not None or _target(ln) + timedelta(days=grace_days) < today)
    ]


def line_fill_rate(lines, today: date, *, tol: float = 0.0) -> float | None:
    """Evaluable lines with shipped >= ordered*(1-tol) over evaluable lines; None if none."""
    ev = _evaluable(lines, today)
    if not ev:
        return None
    ok = sum(1 for ln in ev if ln.shipped_qty >= ln.ordered_qty * (1 - tol))
    return ok / len(ev)


def unit_fill_rate(lines, today: date) -> float | None:
    """Sum(min(shipped, ordered)) / Sum(ordered) over evaluable lines; None if none."""
    ev = _evaluable(lines, today)
    if not ev:
        return None
    return sum(min(ln.shipped_qty, ln.ordered_qty) for ln in ev) / sum(ln.ordered_qty for ln in ev)


def otif(lines, today: date, *, in_full_tol: float = 0.0, grace_days: int = 0) -> float | None:
    """On-time-in-full share: shipped >= ordered*(1-tol) and ship_date <= target + grace_days."""
    ev = _evaluable(lines, today, grace_days)
    if not ev:
        return None
    ok = 0
    for ln in ev:
        if ln.ship_date is None:
            continue  # unshipped but past due: a failure
        in_full = ln.shipped_qty >= ln.ordered_qty * (1 - in_full_tol)
        on_time = ln.ship_date <= _target(ln) + timedelta(days=grace_days)
        ok += in_full and on_time
    return ok / len(ev)


def backorder_aging(lines, today: date) -> dict[str, float]:
    """Open qty max(0, ordered - shipped) of lines with due_date < today, by days past due."""
    buckets = {"0-7": 0.0, "8-14": 0.0, "15-30": 0.0, "31+": 0.0}
    for ln in lines:
        late = (today - ln.due_date).days
        if late <= 0:
            continue
        open_qty = max(0.0, ln.ordered_qty - ln.shipped_qty)
        if late <= 7:
            buckets["0-7"] += open_qty
        elif late <= 14:
            buckets["8-14"] += open_qty
        elif late <= 30:
            buckets["15-30"] += open_qty
        else:
            buckets["31+"] += open_qty
    return buckets


def credit_factor(credit_status: str | None, over_limit: bool, *, hold: float = 0.0, over: float = 0.5) -> float:
    """hold wins over over-limit; otherwise 1.0."""
    if credit_status == "hold":
        return hold
    if credit_status == "over_limit" or over_limit:
        return over
    return 1.0


def attribute_excess(excess_by_customer: Mapping[str, float]) -> list[tuple[str, float]]:
    """(customer, share) by share desc, ties by name. Negative excess is clipped to 0;
    customers with zero clipped excess are omitted; an all-zero input returns []."""
    if not all(math.isfinite(v) for v in excess_by_customer.values()):
        raise ValueError("excess values must be finite")
    clipped = {c: max(0.0, v) for c, v in excess_by_customer.items()}
    total = sum(clipped.values())
    if total <= 0:
        return []
    shares = [(c, v / total) for c, v in clipped.items() if v > 0]
    return sorted(shares, key=lambda cs: (-cs[1], cs[0]))
