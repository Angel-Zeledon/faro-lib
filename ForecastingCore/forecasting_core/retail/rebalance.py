"""Lateral rebalancing between stores (RET-24)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Lane:
    per_unit: float
    fixed: float = 0.0
    assumed: bool = False

    def cost(self, qty: float) -> float:
        return self.fixed + self.per_unit * qty


DEFAULT_LANE = Lane(per_unit=0.0, fixed=0.0, assumed=True)


@dataclass(frozen=True)
class Proposal:
    from_location: str
    to_location: str
    qty: float
    transfer_cost: float
    margin_at_risk: float
    assumed_lane: bool


def rebalance(excess: Mapping[str, float], shortage: Mapping[str, float], *, unit_margin: float,
              lanes: Mapping[tuple[str, str], Lane]) -> list[Proposal]:
    """Move excess to shortages when the transfer cost is below the margin at risk.

    Greedy ranking: shortage locations are served in name order; for each, donors are ranked by the
    total transfer cost of the quantity they would send now (fixed + per_unit * min(excess, need)),
    cheapest first, ties by name. A donor takes min(its remaining excess, remaining need); a move that
    costs at least its margin at risk is not proposed (and the next donor is tried). A pair with no
    lane uses the default 1-day free lane (``DEFAULT_LANE``), labelled ``assumed=True``.
    """
    left = {k: v for k, v in excess.items() if v > 0}
    out: list[Proposal] = []
    for to_loc in sorted(shortage):
        need = shortage[to_loc]
        if need <= 0:
            continue
        ranked = []
        for frm, avail in left.items():
            lane = lanes.get((frm, to_loc), DEFAULT_LANE)
            if avail <= 0:
                continue
            ranked.append((lane.cost(min(avail, need)), frm, lane))
        ranked.sort(key=lambda t: (t[0], t[1]))
        for _, frm, lane in ranked:
            if need <= 0:
                break
            qty = min(left[frm], need)
            cost = lane.cost(qty)
            at_risk = qty * unit_margin
            if cost < at_risk:
                out.append(Proposal(frm, to_loc, qty, cost, at_risk, lane.assumed))
                left[frm] -= qty
                need -= qty
    return out
