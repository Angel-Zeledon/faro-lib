"""The lead time each supplier is PLANNED with, learned from real receptions
and weighted toward the recent ones.

Why weighted
------------
It used to be the plain average of every reception ever recorded. A supplier
who delivered in 20 days for two years (24 receptions) and then started taking
35 (port congestion, a new customs rule) was still planned at 22 days after
four slow deliveries in a row: at 10 units a day that is ~130 units short for
as long as the delay lasts, discovered as stockouts (business audit
2026-12-07; Silver, Pyke & Thomas, *Inventory and Production Management in
Supply Chains*, 4th ed., ch. 6: estimate lead time from recent observations).

The weight halves every `HALF_LIFE_RECEPTIONS` receptions back. With 3, the
latest four receptions carry about 60% of the weight once a supplier has a
long history, so the 20->35 supplier above is planned at ~29 days after four
slow deliveries instead of 22; one freak delivery in a steady history moves
the estimate by about a fifth of its deviation, not the whole of it.

The supplier scorecard keeps the plain historical average: that is a record
of what happened, not a plan.
"""

from __future__ import annotations

import math
from typing import Iterable, Optional

from backend.db.connection import query
from backend.inventory.supplier_key import supplier_key

HALF_LIFE_RECEPTIONS = 3.0
_DECAY = 0.5 ** (1.0 / HALF_LIFE_RECEPTIONS)


def weighted_stats(newest_first: Iterable[float]) -> tuple[Optional[float], Optional[float], int]:
    """(weighted mean, weighted sample std, n) of lead times listed NEWEST
    FIRST. The std uses the effective sample size (Kish), so a long steady
    history is not mistaken for certainty and two receptions still give a
    spread. Mean/std are None with no observations; std is None with one."""
    values = [float(v) for v in newest_first if v is not None and math.isfinite(float(v))]
    n = len(values)
    if n == 0:
        return None, None, 0
    weights = [_DECAY ** i for i in range(n)]
    sw = sum(weights)
    mean = sum(w * v for w, v in zip(weights, values)) / sw
    if n < 2:
        return mean, None, n
    n_eff = sw * sw / sum(w * w for w in weights)
    var = sum(w * (v - mean) ** 2 for w, v in zip(weights, values)) / sw
    var *= n_eff / (n_eff - 1) if n_eff > 1 else 1.0
    return mean, math.sqrt(max(0.0, var)), n


def supplier_lead_time_stats(tenant_id: str, supplier: Optional[str] = None,
                             ) -> dict[str, tuple[float, Optional[float], int]]:
    """`{supplier_key(supplier): (weighted mean days, weighted std days, receptions)}`
    for every supplier with at least one reception (or only `supplier`).
    Callers apply their own minimum-evidence rule to `n`."""
    # Receptions are grouped in Python by `supplier_key`, so "Acme S.A." and
    # "ACME SA" pool their observations (SQL LOWER() kept them apart); a
    # single-supplier read filters the same way below.
    # Newest first (the weights favour recent receptions). Receptions recorded
    # in the same instant used to fall back on `id`, a random UUID, so the
    # weighted mean changed from one read to the next; the tie now breaks on
    # the order the reception belongs to and then on the value itself (task 8).
    sql = ("SELECT supplier, lead_time_days FROM supplier_lead_time_obs "
           "WHERE tenant_id = %s "
           "ORDER BY observed_at DESC, po_log_id DESC, lead_time_days, id")
    by_supplier: dict[str, list[float]] = {}
    wanted = supplier_key(supplier) if supplier is not None else None
    for r in query(sql, (tenant_id,)):
        key = supplier_key(r.get("supplier"))
        if not key or (wanted is not None and key != wanted):
            continue
        if r.get("lead_time_days") is not None:
            by_supplier.setdefault(key, []).append(float(r["lead_time_days"]))
    out: dict[str, tuple[float, Optional[float], int]] = {}
    for name, values in by_supplier.items():
        mean, std, n = weighted_stats(values)
        if mean is not None:
            out[name] = (mean, std, n)
    return out
