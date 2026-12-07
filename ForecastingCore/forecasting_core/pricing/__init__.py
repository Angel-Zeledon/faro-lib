"""Price elasticity, price recommendations and what-if simulation.

Backs the optional "Precios y márgenes" module of the backend; the backend only
orchestrates, every number is computed here.
"""
from forecasting_core.pricing.elasticity import (
    estimate_elasticity,
    estimate_elasticity_pooled,
)
from forecasting_core.pricing.optimizer import (
    bounds,
    floor_economics,
    recommend_price,
    simulate_price,
    units_at,
)

__all__ = [
    "estimate_elasticity", "estimate_elasticity_pooled",
    "bounds", "floor_economics", "recommend_price", "simulate_price", "units_at",
]
