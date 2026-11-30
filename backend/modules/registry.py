"""The optional modules that exist. A module is added here and nowhere else.

`key` is stable (stored per company); `route` is the screen it opens; the
title and description are i18n keys the frontend renders (`modules.<key>.*`).
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    key: str
    route: str


MODULES: tuple[Module, ...] = (
    # Industrial quality and production waste: predict scrap from process
    # parameters (temperature, line speed, humidity, raw-material lot...) and
    # flag deviations. backend/modules/quality/.
    Module("quality", "/calidad-y-merma"),
    # Procurement intelligence: compare supplier quotes, price gaps between
    # branches and suppliers, input price forecasts, negotiation briefs.
    # backend/modules/procurement/.
    Module("procurement", "/compras-estrategicas"),
    # Dynamic pricing and margins: price elasticity, competitor prices, price and
    # promotion recommendations that respect stock and costs.
    # backend/modules/pricing/.
    Module("pricing", "/precios-y-margenes"),
)

KEYS: frozenset[str] = frozenset(m.key for m in MODULES)
