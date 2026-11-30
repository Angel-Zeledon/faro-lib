"""The numbers and rule-based findings behind a supplier negotiation brief.

Everything is derived from the company's own purchases, the open quotes and the
supplier's scorecard; nothing is assumed. Findings are `{code, params}` so the
screen can word them in the user's language; `render_english` words the same
findings in English (used for the printed text fallback and as grounding for an
optional AI-polished narrative).
"""
from __future__ import annotations

from typing import Any, Optional

ON_TIME_LOW = 0.85
FILL_LOW = 0.95
GAP_MIN_PCT = 1.0
DEFAULT_WALK_AWAY_PREMIUM_PCT = 3.0
"""Walk-away = the best alternative's price plus this premium: a supplier is worth
keeping for a little more than the alternative (switching has a cost), not much more."""


def sku_position(row: dict, walk_away_premium_pct: float = DEFAULT_WALK_AWAY_PREMIUM_PCT) -> dict:
    """Target and walk-away for one SKU of one supplier.

    `row`: own_price (what this supplier charged, company currency), own_qty
    (bought from them in the window), benchmark_price (the cheapest alternative
    price known: another supplier's received price or an open quote, or None).
    No benchmark -> no target and no walk-away (`status: no_benchmark`): the
    brief says it cannot argue a price it has nothing to compare to.
    """
    own, bench = row.get("own_price"), row.get("benchmark_price")
    out = dict(row)
    if own is None or bench is None or bench <= 0:
        out.update(status="no_benchmark", gap_pct=None, target_price=None, walk_away_price=None,
                   potential_saving=None)
        return out
    gap = 100.0 * (own - bench) / bench
    out["gap_pct"] = round(gap, 2)
    out["walk_away_price"] = round(bench * (1 + walk_away_premium_pct / 100.0), 4)
    if gap >= GAP_MIN_PCT:
        out.update(status="above_market", target_price=round(bench, 4),
                   potential_saving=round((own - bench) * float(row.get("own_qty") or 0), 2))
    else:
        out.update(status="competitive", target_price=round(own, 4), potential_saving=0.0)
    return out


def build_findings(facts: dict) -> list[dict]:
    """Rule-based findings, most important first. `facts` as assembled by
    `backend.modules.procurement.service.negotiation_facts`."""
    f: list[dict] = []
    vol = facts.get("volume") or {}
    if vol.get("value") is not None:
        share = vol.get("share_pct")
        f.append({"code": "volume", "params": {
            "value": vol["value"], "orders": vol.get("n_orders"), "skus": vol.get("n_skus"),
            "months": facts.get("window_months"), "share_pct": share}})
    perf = facts.get("performance")
    if perf:
        if perf.get("on_time_measurable") and perf.get("on_time_rate") is not None \
                and perf["on_time_rate"] < ON_TIME_LOW:
            f.append({"code": "on_time_low", "params": {"rate_pct": round(100 * perf["on_time_rate"], 1)}})
        if perf.get("fill_measurable") and perf.get("fill_rate") is not None \
                and perf["fill_rate"] < FILL_LOW:
            f.append({"code": "fill_low", "params": {"rate_pct": round(100 * perf["fill_rate"], 1)}})
        if not perf.get("on_time_measurable") and not perf.get("fill_measurable"):
            f.append({"code": "performance_unmeasured", "params": {}})
    else:
        f.append({"code": "performance_unmeasured", "params": {}})
    skus = facts.get("skus") or []
    above = [s for s in skus if s.get("status") == "above_market"]
    if above:
        f.append({"code": "above_market", "params": {
            "skus": len(above), "of": len(skus),
            "saving": round(sum(s["potential_saving"] for s in above), 2)}})
    rising = [s for s in skus if (s.get("trend") or {}).get("trend") == "up"]
    if rising:
        f.append({"code": "price_rising", "params": {
            "skus": len(rising), "worst_sku": max(
                rising, key=lambda s: s["trend"].get("change_pct_per_30_days") or 0)["sku"]}})
    quote_cheaper = [s for s in above if s.get("benchmark_source") == "quote"]
    if quote_cheaper:
        f.append({"code": "quote_cheaper", "params": {"skus": len(quote_cheaper)}})
    nob = [s for s in skus if s.get("status") == "no_benchmark"]
    if nob:
        f.append({"code": "no_benchmark", "params": {"skus": len(nob)}})
    if not skus:
        f.append({"code": "no_purchases", "params": {"months": facts.get("window_months")}})
    return f


def render_english(supplier: str, findings: list[dict]) -> str:
    """The findings as plain English sentences, one per line."""
    p: dict[str, Any]
    lines = []
    for item in findings:
        c, p = item["code"], item["params"]
        if c == "volume":
            share = f", {p['share_pct']}% of what is bought from all suppliers" if p.get("share_pct") is not None else ""
            lines.append(f"Over the last {p['months']} months we bought {p['value']:,.2f} from {supplier} "
                         f"({p['orders']} orders, {p['skus']} products{share}).")
        elif c == "on_time_low":
            lines.append(f"{supplier} delivers on time only {p['rate_pct']}% of the time.")
        elif c == "fill_low":
            lines.append(f"{supplier} fills only {p['rate_pct']}% of the quantity ordered.")
        elif c == "performance_unmeasured":
            lines.append("There are not enough receptions yet to judge on-time delivery or fill rate.")
        elif c == "above_market":
            lines.append(f"{p['skus']} of {p['of']} products are priced above the best alternative we know; "
                         f"at those prices the difference is {p['saving']:,.2f} for the quantities bought.")
        elif c == "price_rising":
            lines.append(f"The price is trending up on {p['skus']} products (steepest: {p['worst_sku']}).")
        elif c == "quote_cheaper":
            lines.append(f"A competing open quote is cheaper on {p['skus']} products.")
        elif c == "no_benchmark":
            lines.append(f"{p['skus']} products have no alternative price to compare with; no target is set for them.")
        elif c == "no_purchases":
            lines.append(f"No received purchases from this supplier in the last {p['months']} months.")
    return "\n".join(lines)
