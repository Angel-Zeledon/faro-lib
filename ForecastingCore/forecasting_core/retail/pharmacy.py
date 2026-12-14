"""Pharmacy return-to-vendor window and generic substitution (RET-18)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping, Sequence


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
    """Lots inside the vendor return window; the quantity expected to sell before expiry stays.

    Expired lots (negative days) are write-offs, not returns; a lot that sells through is omitted.
    """
    out: list[RtvSuggestion] = []
    for lot in lots:
        if 0 <= lot.days_to_expiry <= window_days:
            qty = max(0.0, lot.qty - daily_rate * lot.days_to_expiry)
            if qty > 0:
                out.append(RtvSuggestion(lot.lot, qty, lot.days_to_expiry))
    return out


def redistribute_demand(rates: Mapping[str, float], in_stock: Mapping[str, bool], *,
                        transfer_rate: float) -> dict[str, float]:
    """Move ``transfer_rate`` of out-of-stock demand to in-stock items, proportional to their own rates.

    Out-of-stock items are omitted from the result. With no in-stock item the result is empty.
    """
    live = {k: v for k, v in rates.items() if in_stock.get(k, True)}
    moved = sum(v for k, v in rates.items() if not in_stock.get(k, True)) * transfer_rate
    total = sum(live.values())
    out: dict[str, float] = {}
    for k, v in live.items():
        share = v / total if total > 0 else 1 / len(live)
        out[k] = v + moved * share
    return out
