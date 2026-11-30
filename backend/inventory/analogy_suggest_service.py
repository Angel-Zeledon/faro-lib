"""Suggested reference products for a new product (orchestration only).

The ranking lives in `forecasting_core.inference.analogy_suggest`; this module
gathers what it ranks: the catalogue attributes the company recorded on its
stock rows (category, brand, supplier, unit of measure, price, name) and, when a
completed session's dataset can be read, each product's sales per period.

Nothing here writes. A suggestion is a list for a person to read; defining the
analogy stays the explicit `POST /sku-analogies` they make themselves.

Degrades in the open: a dataset that cannot be read leaves the ranking on
attributes alone and says so in `history_status`, never an error.
"""

from __future__ import annotations

import logging
from typing import Optional

from backend.db.connection import query
from backend.errors import AppError
from backend.inventory import analogy_service

log = logging.getLogger(__name__)

_COLUMNS = """sku, display_name, category, brand, supplier, unit_of_measure,
              sale_price, unit_cost"""


def _catalog_row(r: dict) -> dict:
    price = r.get("sale_price")
    if price is None:
        price = r.get("unit_cost")
    return {
        "sku": r["sku"], "name": r.get("display_name"), "category": r.get("category"),
        "brand": r.get("brand"), "supplier": r.get("supplier"),
        "unit_of_measure": r.get("unit_of_measure"), "price": price,
    }


def _one_row_per_sku(rows: list[dict]) -> list[dict]:
    """`inventory_stock` holds one row per (sku, warehouse); a product is one
    candidate however many warehouses stock it. Each attribute is the first one
    any of its rows recorded."""
    merged: dict[str, dict] = {}
    for r in rows or []:
        base = merged.setdefault(r["sku"], dict(r))
        for key, value in r.items():
            if base.get(key) is None and value is not None:
                base[key] = value
    return list(merged.values())


def _load_sales(tenant_id: str) -> tuple[dict[str, list[float]], str]:
    """({sku: units per period in time order}, status). status is ``ok`` or the
    reason there is no sales history to compare (``no_session``,
    ``no_dataset``, ``unreadable`` or the loader's own)."""
    from backend.dataframes.actuals import load_actual_series
    from backend.datasets.service import get_dataset
    from backend.forecast_check import service as fc_service
    from backend.sessions.planning_service import resolve_active_session
    from backend.sessions.service import get_session
    from backend.workers.runner import build_engine_config

    session_id = resolve_active_session(tenant_id)
    session = get_session(tenant_id, session_id) if session_id else None
    if not session:
        return {}, "no_session"
    dataset = get_dataset(tenant_id, session.get("dataset_id")) if session.get("dataset_id") else None
    if not dataset:
        return {}, "no_dataset"
    try:
        cfg = build_engine_config(tenant_id, session["id"])
        cols = cfg["columns"]
        group_cols = fc_service.grading_group_cols(tenant_id, session["id"], cols)
        # One key per series, or a SKU's stores would be compared as separate
        # products and none would match the catalogue's plain SKU.
        if len(group_cols) != 1:
            return {}, "per_store_series"
        target_freq = (cfg.get("granularity") or {}).get("target_freq")
        loaded = load_actual_series(dataset["file_path"], cols["date"], cols["target"],
                                    group_cols, target_freq)
    except Exception as exc:  # an unreadable file is a reason, not a 500
        log.warning("analogy suggestions: could not read sales for %s: %s", tenant_id, exc)
        return {}, "unreadable"
    if "error" in loaded:
        return {}, str(loaded["error"])
    return {str(sku): [pts[d] for d in sorted(pts)] for sku, pts in loaded["series"].items()}, "ok"


def suggest(tenant_id: str, sku: str, limit: int = 5) -> dict:
    """Up to ``limit`` (max 5) existing products that look like ``sku``."""
    from forecasting_core.inference.analogy_suggest import suggest_references

    target_rows = query(
        f"SELECT {_COLUMNS} FROM inventory_stock WHERE tenant_id = %s AND sku = %s ORDER BY warehouse",
        (tenant_id, sku))
    if not target_rows:
        raise AppError("analogy_sku_unknown", "That product is not in your catalogue.",
                       status_code=404, params={"sku": sku})

    target_row = _one_row_per_sku(target_rows)[0]
    others = _one_row_per_sku(query(
        f"SELECT {_COLUMNS} FROM inventory_stock WHERE tenant_id = %s AND sku <> %s ORDER BY sku, warehouse",
        (tenant_id, sku)))
    # A product that itself borrows its forecast is no reference for another.
    borrowing = set(analogy_service.active_by_sku(tenant_id))
    sales, history_status = _load_sales(tenant_id)

    target = _catalog_row(target_row)
    target["sales"] = sales.get(sku, [])
    candidates = []
    for r in others:
        if r["sku"] in borrowing:
            continue
        cand = _catalog_row(r)
        cand["sales"] = sales.get(r["sku"], [])
        # With sales readable, a product without any has no forecast to lend.
        if history_status == "ok" and not cand["sales"]:
            continue
        candidates.append(cand)

    ranked = suggest_references(target, candidates, limit=limit)
    names = {c["sku"]: c["name"] for c in candidates}
    return {
        "sku": sku,
        "basis": ranked["basis"],
        "reason": ranked["reason"],
        "history_status": history_status,
        "suggestions": [{**s, "name": names.get(s["sku"])} for s in ranked["suggestions"]],
    }
