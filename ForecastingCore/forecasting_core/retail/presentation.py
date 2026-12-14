"""Presentation-stock order-up-to level (RET-05).

Named ``presentation_order_up_to`` so it never clashes with the generic
``policy.reorder_policy.order_up_to`` of the core.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class UpTo:
    level: float
    capped: bool
    floor_applied: bool
    display_exceeds_shelf: bool


def presentation_order_up_to(*, safety_stock: float, cycle_stock: float, display_min: float = 0.0,
                             shelf_max: float | None = None, backroom_max: float | None = None,
                             promo_display: float = 0.0, in_promo: bool = False) -> UpTo:
    """max(ss + cycle, display floor), capped by shelf + backroom; promo display added after the cap.

    The display floor never exceeds the shelf: ``effective_display_min = min(display_min, shelf_max)``
    and ``display_exceeds_shelf`` flags the clipped case.
    """
    exceeds = shelf_max is not None and display_min > shelf_max
    eff_display = min(display_min, shelf_max) if shelf_max is not None else display_min
    natural = safety_stock + cycle_stock
    base = max(natural, eff_display)
    floor_applied = eff_display > natural
    capped = False
    level = base
    if shelf_max is not None:
        cap = shelf_max + (backroom_max or 0.0)
        capped = base > cap
        level = min(base, cap)
    if in_promo:
        level += promo_display
    return UpTo(level=level, capped=capped, floor_applied=floor_applied, display_exceeds_shelf=exceeds)
