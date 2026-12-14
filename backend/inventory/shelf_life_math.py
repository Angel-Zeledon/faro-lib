"""Shelf-life arithmetic lives in ForecastingCore
(`forecasting_core/policy/shelf_life.py`, CLAUDE.md: planning maths moves to
ForecastingCore). This module re-exports it so the backend keeps one import."""
from forecasting_core.policy.shelf_life import (  # noqa: F401
    apply_cap,
    assess,
    cap_to_shelf_life,
    effective_lots,
    expiry_assessment,
    fefo_at_risk,
    purchase_cap,
    risk_summary,
    usable_on_hand,
    usable_stock,
)
