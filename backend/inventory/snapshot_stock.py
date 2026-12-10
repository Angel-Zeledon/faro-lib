"""Recorded stock snapshots as the stock evidence for censored-demand recovery.

One decision, two callers that must agree on it: the training run
(`workers/runner.py::_attach_snapshot_stock`) uses the result, and the
pre-training gate (`sessions/data_gate.py`) tells the user beforehand whether a
stock history will be used — so the wizard never says "no stock column, the
forecast will run conservative" about a run that is about to correct exactly
that from the snapshots.

The pandas work lives at the boundary (`backend/dataframes/stock.py`); the
snapshot reading is `inventory.service.company_stock_by_day`.
"""

from __future__ import annotations

from typing import Optional


def stock_from_snapshots(tenant_id: str, df, group_col: Optional[str],
                         date_col: Optional[str]):
    """`df` plus `SNAPSHOT_STOCK_COLUMN` (company-wide stock per SKU and day, NaN
    on days without a snapshot), or None when the snapshots cannot be used:
    the file is not daily, or no snapshot of its SKUs falls on a day it covers.

    The caller decides whether a mapped stock column takes precedence; this
    only answers whether the snapshots CAN stand in for one.
    """
    from forecasting_core.data.censoring import SNAPSHOT_STOCK_COLUMN
    from backend.dataframes.stock import attach_stock_levels, daily_series_window
    from backend.inventory.service import company_stock_by_day

    window = daily_series_window(df, group_col, date_col)
    if window is None:
        return None
    skus, first_day, last_day = window
    levels = company_stock_by_day(tenant_id, skus, first_day, last_day)
    if not levels:
        return None
    out, n_matched = attach_stock_levels(
        df, group_col, date_col, levels, SNAPSHOT_STOCK_COLUMN)
    return out if n_matched else None
