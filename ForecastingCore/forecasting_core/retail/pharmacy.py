"""Pharmacy return-to-vendor window and generic substitution (RET-18)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


UNSERVED = "__unserved__"


@dataclass(frozen=True)
class RtvLot:
    lot: str
    qty: float
    days_to_expiry: int


@dataclass(frozen=True)
class RtvSuggestion:
    lot: str
    qty_to_return: float
    days_to_expiry: int


def rtv_candidates(lots: Sequence[RtvLot], *, window_days: int, daily_rate: float) -> list[RtvSuggestion]:
    """Lots inside the vendor return window; what sells before expiry stays.

    Lots are consumed first-expired-first-out: demand up to a lot's expiry (``daily_rate * days``) is
    shared with the earlier-expiring lots, so a later lot's sell-through is what is left of that demand
    after the earlier lots took theirs. Expired lots (negative days) are write-offs, not returns, and
    take no demand. A lot that sells through is omitted. Result is in FEFO order.
    """
    out: list[RtvSuggestion] = []
    sold_before = 0.0
    for lot in sorted((l for l in lots if l.days_to_expiry >= 0), key=lambda l: l.days_to_expiry):
        sellable = max(0.0, daily_rate * lot.days_to_expiry - sold_before)
        sold = min(lot.qty, sellable)
        sold_before += sold
        if lot.days_to_expiry <= window_days and lot.qty - sold > 0:
            out.append(RtvSuggestion(lot.lot, lot.qty - sold, lot.days_to_expiry))
    return out


def redistribute_demand(rates: Mapping[str, float], in_stock: Mapping[str, bool], *,
                        transfer_rate: float) -> dict[str, float]:
    """Move ``transfer_rate`` of out-of-stock demand to in-stock items, proportional to their own rates.

    Out-of-stock items are omitted from the result. When nothing is in stock the whole out-of-stock
    demand is returned under ``UNSERVED``. If every in-stock rate is zero the moved demand is split equally.
    """
    if not 0.0 <= transfer_rate <= 1.0:
        raise ValueError(f"transfer_rate must be in [0, 1], got {transfer_rate}")
    live = {k: v for k, v in rates.items() if in_stock.get(k, True)}
    moved = sum(v for k, v in rates.items() if not in_stock.get(k, True)) * transfer_rate
    total = sum(live.values())
    if not live:
        return {UNSERVED: sum(rates.values())} if rates else {}
    out: dict[str, float] = {}
    for k, v in live.items():
        share = v / total if total > 0 else 1 / len(live)
        out[k] = v + moved * share
    return out
