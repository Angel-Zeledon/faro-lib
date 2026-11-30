"""Elasticity analysis: run it over the company's sales file, keep the result.

`run` is the only place that reads the (possibly large) sales file; everything
else reads the stored result. The stored header says which session and dataset
it came from, so a screen never shows an elasticity without its source.
"""
from __future__ import annotations

import json
import logging
from typing import Optional

from psycopg2.extras import execute_values

from backend.activity.events import record_event
from backend.dataframes import pricing_data
from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.inventory import service as inv
from backend.modules.pricing import source

log = logging.getLogger(__name__)


def effective(entry: dict) -> dict:
    """The elasticity a SKU is priced with: its own when it could be estimated,
    else its category's, else nothing (with the code that says why)."""
    own = entry.get("own") or {}
    cat = entry.get("category") or {}
    if own.get("status") == "ok":
        chosen, src = own, "sku"
    elif cat.get("status") == "ok":
        chosen, src = cat, "category"
    else:
        return {"elasticity": None, "ci_low": None, "ci_high": None, "source": None,
                "significant": False, "code": own.get("code") or "no_elasticity",
                "category_code": cat.get("code")}
    return {
        "elasticity": chosen["elasticity"], "ci_low": chosen["ci_low"], "ci_high": chosen["ci_high"],
        "se": chosen.get("se"), "source": src, "significant": chosen["ci_high"] < 0,
        "confidence": chosen.get("confidence"), "n_obs": chosen.get("n_obs"),
        "n_skus": chosen.get("n_skus"), "r2": chosen.get("r2"), "controls": chosen.get("controls"),
        "price_min": chosen.get("price_min", own.get("price_min")),
        "price_max": chosen.get("price_max", own.get("price_max")), "code": None,
    }


def header(tenant_id: str) -> Optional[dict]:
    return query_one("SELECT * FROM pricing_analysis WHERE tenant_id = %s", (tenant_id,))


def run(tenant_id: str, user_id: str, session_id: Optional[str] = None) -> dict:
    src = source.resolve(tenant_id, session_id)
    categories = {r["sku"]: r["category"] for r in inv.list_stock(tenant_id) if r.get("category")}
    result = pricing_data.analyze(src["path"], src["cols"], categories)
    status = result["status"]
    skus = result.get("skus") or {}
    meta = result.get("meta") or {}
    with transaction() as conn:
        query("DELETE FROM pricing_elasticity WHERE tenant_id = %s", (tenant_id,), conn=conn)
        if skus:
            with conn.cursor() as cur:
                execute_values(
                    cur, "INSERT INTO pricing_elasticity (tenant_id, sku, result) VALUES %s",
                    [(tenant_id, sku, json.dumps(entry)) for sku, entry in skus.items()],
                    template="(%s, %s, %s::jsonb)")
        query(
            """INSERT INTO pricing_analysis (tenant_id, session_id, dataset_id, status, meta,
                                             computed_by, computed_at)
               VALUES (%s, %s, %s, %s, %s::jsonb, %s, NOW())
               ON CONFLICT (tenant_id) DO UPDATE SET
                 session_id = EXCLUDED.session_id, dataset_id = EXCLUDED.dataset_id,
                 status = EXCLUDED.status, meta = EXCLUDED.meta,
                 computed_by = EXCLUDED.computed_by, computed_at = NOW()""",
            (tenant_id, src["session_id"], src["dataset_id"], status, json.dumps(meta), user_id),
            conn=conn)
    if status == "ok":
        record_event(tenant_id, user_id, "pricing.analysis_run", details={"pricing_rows": len(skus)})
    return overview(tenant_id)


def _load_entries(tenant_id: str) -> dict[str, dict]:
    rows = query("SELECT sku, result FROM pricing_elasticity WHERE tenant_id = %s", (tenant_id,))
    return {r["sku"]: r["result"] for r in rows}


def entry_for(tenant_id: str, sku: str) -> Optional[dict]:
    row = query_one("SELECT result FROM pricing_elasticity WHERE tenant_id = %s AND sku = %s",
                    (tenant_id, sku))
    return row["result"] if row else None


def overview(tenant_id: str) -> dict:
    """What the analysis found, in counts a screen can headline."""
    head = header(tenant_id)
    if not head:
        return {"analysis": None, "counts": None}
    entries = _load_entries(tenant_id)
    counts = {"skus": len(entries), "estimated_own": 0, "estimated_category": 0,
              "significant": 0, "refused": {}}
    for e in entries.values():
        eff = effective(e)
        if eff["source"] == "sku":
            counts["estimated_own"] += 1
        elif eff["source"] == "category":
            counts["estimated_category"] += 1
        else:
            counts["refused"][eff["code"]] = counts["refused"].get(eff["code"], 0) + 1
        if eff["significant"]:
            counts["significant"] += 1
    return {"analysis": {k: head[k] for k in ("session_id", "dataset_id", "status", "meta",
                                              "computed_at", "computed_by")},
            "counts": counts}


def list_elasticity(tenant_id: str, search: Optional[str] = None, limit: int = 100,
                    offset: int = 0) -> dict:
    entries = _load_entries(tenant_id)
    rows = []
    for sku in sorted(entries):
        if search and search.lower() not in sku.lower():
            continue
        e = entries[sku]
        eff = effective(e)
        rows.append({"sku": sku, **eff, "category_name": e.get("category_name"),
                     "recent_units_per_day": e.get("recent_units_per_day"),
                     "recent_price": e.get("recent_price"),
                     "price_last": (e.get("own") or {}).get("price_last"),
                     "n_distinct_prices": (e.get("own") or {}).get("n_distinct_prices")})
    return {"total": len(rows), "items": rows[offset:offset + limit]}


def price_history(tenant_id: str, sku: str, session_id: Optional[str] = None) -> dict:
    """What the SKU actually sold at (runs of constant price) from the sales file."""
    head = header(tenant_id)
    src = source.resolve(tenant_id, session_id or (head or {}).get("session_id"))
    return pricing_data.sku_history(src["path"], src["cols"], sku)


def require_analysis(tenant_id: str) -> dict:
    head = header(tenant_id)
    if not head or head["status"] != "ok":
        raise AppError("pricing_no_analysis",
                       "Run the price analysis first: nothing has been estimated yet.",
                       status_code=409, params={"status": (head or {}).get("status")})
    return head
