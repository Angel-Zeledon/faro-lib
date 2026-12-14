"""Shared KPI formulas (pure maths, no I/O).

Every function returns ``float | None``: ``None`` when the denominator is 0 (or an input series is empty) so a
caller never shows a made-up number; nothing here raises on empty input. Ratios are fractions, not percent (0.94, not 94), whatever the function name says.
"""
from __future__ import annotations

from collections.abc import Sequence


def ratio(num: float, den: float) -> float | None:
    return None if den == 0 else num / den


def fill_rate_units(shipped: float, ordered: float) -> float | None:
    return ratio(shipped, ordered)


def fill_rate_lines(complete_lines: int, lines: int) -> float | None:
    return ratio(complete_lines, lines)


def otif(lines_on_time_in_full: int, lines: int) -> float | None:
    return ratio(lines_on_time_in_full, lines)


def weeks_of_supply(on_hand: float, avg_weekly_forecast: float) -> float | None:
    return ratio(on_hand, avg_weekly_forecast)


def average_inventory(opening: float, closing: float) -> float:
    return (opening + closing) / 2


def inventory_turns(cogs: float, avg_inventory: float, periods_per_year: float = 1.0) -> float | None:
    """``cogs / avg_inventory`` annualised by ``periods_per_year`` (cogs of a quarter -> 4)."""
    r = ratio(cogs, avg_inventory)
    return None if r is None else r * periods_per_year


def gmroi(gross_margin: float, avg_inventory: float, periods_per_year: float = 1.0) -> float | None:
    r = ratio(gross_margin, avg_inventory)
    return None if r is None else r * periods_per_year


def sell_through(sold: float, received: float, opening: float) -> float | None:
    """``sold / (received + opening)``."""
    return ratio(sold, received + opening)


def dead_stock_pct(dead_value: float, inventory_value: float) -> float | None:
    return ratio(dead_value, inventory_value)


def wape(actual: Sequence[float], forecast: Sequence[float]) -> float | None:
    """``sum|actual - forecast| / sum|actual|``; ``None`` for empty input or no demand."""
    if len(actual) != len(forecast):
        raise ValueError("series_length_mismatch")
    return ratio(sum(abs(a - f) for a, f in zip(actual, forecast)), sum(abs(a) for a in actual))


def forecast_bias_pct(actual: Sequence[float], forecast: Sequence[float]) -> float | None:
    """``(sum(forecast) - sum(actual)) / sum(actual)`` as a fraction; positive = over-forecast.

    Deliberately not called ``bias``: ``forecasting_core.evaluation.metrics.bias`` is a different quantity
    (mean signed error in units).
    """
    if len(actual) != len(forecast):
        raise ValueError("series_length_mismatch")
    return ratio(sum(forecast) - sum(actual), sum(actual))
