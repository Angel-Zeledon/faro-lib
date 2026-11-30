"""Side-by-side comparison of supplier quotes for one SKU.

Prices arrive already converted to the company currency (the backend owns the
exchange rates); an option that could not be converted carries `unit_price_base`
None and is shown but never ranked, because ranking it would be a guess.
"""
from __future__ import annotations

from typing import Optional, Sequence


def landed_unit_price(unit_price_base: Optional[float], quantity: Optional[float],
                      shipment_share_base: Optional[float]) -> Optional[float]:
    """Unit price plus this line's share of the quote's shipment cost per unit.
    None when the shipment cost or the quantity is unknown (never 'zero shipping')."""
    if unit_price_base is None or shipment_share_base is None or not quantity or quantity <= 0:
        return None
    return unit_price_base + shipment_share_base / quantity


def compare_options(options: Sequence[dict], last_paid_price: Optional[float]) -> dict:
    """Rank the options of one SKU and state the saving against the last price paid.

    Option keys used: unit_price_base, landed_unit_base, quantity. They are ranked
    by landed price when EVERY rankable option has one, else by unit price (and
    `ranked_by` says which). `savings_vs_last_paid` = (last paid - best price) x
    the best option's quantity, None when either is unknown; it may be negative
    (the best quote is dearer than the last purchase) and is never clamped.
    """
    rankable = [o for o in options if o.get("unit_price_base") is not None]
    use_landed = bool(rankable) and all(o.get("landed_unit_base") is not None for o in rankable)
    ranked_by = "landed" if use_landed else "unit_price"
    field = "landed_unit_base" if use_landed else "unit_price_base"
    ordered = sorted(rankable, key=lambda o: (o[field], o.get("delivery_days") or 10 ** 6))
    best_value = ordered[0][field] if ordered else None
    rank_of = {id(o): i + 1 for i, o in enumerate(ordered)}
    out = []
    for src in options:
        o = dict(src)
        if o.get("unit_price_base") is None:
            o.update(rank=None, vs_best_pct=None, is_best=False)
        else:
            o["rank"] = rank_of[id(src)]
            o["vs_best_pct"] = (round(100.0 * (o[field] - best_value) / best_value, 2)
                                if best_value else None)
            o["is_best"] = o["rank"] == 1
        out.append(o)
    out.sort(key=lambda o: (o["rank"] is None, o["rank"] or 0))
    best = ordered[0] if ordered else None
    saving = None
    if best is not None and last_paid_price is not None and best.get("quantity"):
        saving = round((last_paid_price - best["unit_price_base"]) * float(best["quantity"]), 2)
    return {"options": out, "ranked_by": ranked_by if best else None,
            "best_quote_line_id": best.get("quote_line_id") if best else None,
            "last_paid_price": last_paid_price,
            "best_vs_last_paid_pct": (round(100.0 * (best["unit_price_base"] - last_paid_price)
                                            / last_paid_price, 2)
                                      if best is not None and last_paid_price else None),
            "savings_vs_last_paid": saving}
