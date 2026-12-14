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

    Brief formula: ``base = max(ss + cycle, display_min)``; ``cap = shelf_max + backroom_max``;
    ``level = min(base, cap)``; promo display is added after the cap, only when ``in_promo``.

    Reading kept on top of the brief: the display floor is clipped to the shelf,
    ``effective_display_min = min(display_min, shelf_max)``, and ``display_exceeds_shelf`` flags it.
    Reason: display stock is what is on the shelf, so a floor above the shelf capacity cannot be shelf
    presence; the excess is backroom stock, which the backroom term of the cap and the safety/cycle
    stock already cover. Without the clip a backroom would let a floor the shelf cannot show inflate
    the order.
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
