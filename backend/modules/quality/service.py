"""The `quality` module: production runs in, waste analysis out.

Reads core tables (inventory unit costs, the bill of materials, datasets and SQL
sources) and never writes them, except that a SQL source is materialized into a
dataset through the datasources service, exactly as the sales wizard does. The
module's own rows live in `quality_*`.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Optional

import psycopg2.extras

from backend.activity.events import record_event
from backend.dataframes import quality as dq
from backend.db.connection import execute, get_conn, query, query_one
from backend.errors import AppError
from backend.utils.ids import generate_id

log = logging.getLogger(__name__)

MAX_DATASETS = 20
FIELDS = ("timestamp", "line", "product", "lot", "qty_in", "qty_scrap", "qty_out", "waste_pct")
_FMT = {".xlsx": "excel", ".xls": "excel", ".json": "json", ".parquet": "parquet"}
_REJECTED = 422


def _fmt(suffix: str) -> str:
    return _FMT.get(suffix.lower(), "csv")


def _not_found(dataset_id: str) -> AppError:
    return AppError("quality_dataset_not_found", "Production dataset not found.", status_code=404,
                    params={"dataset_id": dataset_id})


def _get(tenant_id: str, dataset_id: str) -> dict:
    row = query_one("SELECT * FROM quality_datasets WHERE id = %s AND tenant_id = %s", (dataset_id, tenant_id))
    if not row:
        raise _not_found(dataset_id)
    return row


# ── Mapping ─────────────────────────────────────────────────────────────────────

def clean_mapping(mapping: dict, columns: list[str]) -> dict:
    """Check a mapping against the file's columns; every problem is a code."""
    def bad(field: str, problem: str, **extra) -> AppError:
        # `reason` is what the screen keys its sentence on
        # (`errors.quality_mapping_invalid.<reason>`); without it the generic
        # sentence printed the raw codes, "(lot: column_reused)".
        return AppError("quality_mapping_invalid", f"Column mapping is not valid: {field} ({problem}).",
                        status_code=_REJECTED,
                        params={"field": field, "problem": problem, "reason": problem, **extra})

    m = {f: (mapping.get(f) or None) for f in FIELDS}
    if not m["timestamp"]:
        raise bad("timestamp", "required")
    seen: dict[str, str] = {}
    for f, c in m.items():
        if c is None:
            continue
        if c not in columns:
            raise bad(f, "unknown_column", column=str(c)[:100])
        if c in seen:
            raise bad(f, "column_reused", column=str(c)[:100], other=seen[c])
        seen[c] = f
    if not (m["waste_pct"] or (m["qty_in"] and (m["qty_scrap"] or m["qty_out"]))):
        raise bad("scrap", "scrap_source_missing")
    params = mapping.get("parameters")
    if params is not None:
        params = [p for p in dict.fromkeys(params) if p not in seen]
        for p in params:
            if p not in columns:
                raise bad("parameters", "unknown_column", column=str(p)[:100])
        # The import analyses at most MAX_PARAMETERS; it used to keep the first
        # ones and drop the rest the person had ticked, without a word.
        if len(params) > dq.MAX_PARAMETERS:
            raise bad("parameters", "too_many_parameters", max=dq.MAX_PARAMETERS, chosen=len(params))
    m["parameters"] = params
    return m


# ── Reading a file or a dataset ────────────────────────────────────────────────

def _check_upload(content: bytes, filename: str) -> str:
    from backend.datasources.service import _reject_oversized_upload, _reject_unsupported_extension
    suffix = Path(filename or "").suffix.lower()
    _reject_unsupported_extension(suffix)
    _reject_oversized_upload(len(content))
    return suffix


def _unreadable(exc: Exception) -> AppError:
    return AppError("quality_file_unreadable", "The file could not be read as a table.",
                    status_code=_REJECTED, params={"reason": type(exc).__name__})


def preview_file(content: bytes, filename: str) -> dict:
    suffix = _check_upload(content, filename)
    try:
        return dq.preview(content, _fmt(suffix))
    except Exception as exc:  # noqa: BLE001 — any parser failure is the same answer
        raise _unreadable(exc) from None


def _core_dataset_path(tenant_id: str, dataset_id: str) -> str:
    from backend.datasets.service import get_dataset
    ds = get_dataset(tenant_id, dataset_id)
    if not ds or not ds.get("file_path"):
        raise AppError("quality_source_dataset_not_found", "Dataset not found.", status_code=404,
                       params={"dataset_id": dataset_id})
    if not Path(ds["file_path"]).is_file():
        raise AppError("quality_source_dataset_missing_file", "The dataset's file is no longer in storage.",
                       status_code=_REJECTED, params={"dataset_id": dataset_id})
    return ds["file_path"]


def preview_dataset(tenant_id: str, dataset_id: str) -> dict:
    path = _core_dataset_path(tenant_id, dataset_id)
    try:
        return {"dataset_id": dataset_id, **dq.preview(path, None)}
    except Exception as exc:  # noqa: BLE001
        raise _unreadable(exc) from None


def materialize_source(tenant_id: str, user_id: str, source_id: str, sql: Optional[str],
                       name: Optional[str]) -> dict:
    """Run a saved SQL query of the company's data sources and keep the result as
    a dataset (the sales wizard's own path), then preview it for mapping."""
    from backend.datasources import service as ds_service
    created = ds_service.materialize_sql_source(tenant_id, user_id, source_id, sql=sql, name=name)
    return preview_dataset(tenant_id, created["id"])


# ── Import ───────────────────────────────────────────────────────────────────────

def _import(tenant_id: str, user_id: str, name: str, kind: str, ref: Optional[str],
            source: Any, fmt: Optional[str], mapping: dict) -> dict:
    count = query_one("SELECT COUNT(*) AS n FROM quality_datasets WHERE tenant_id = %s", (tenant_id,))["n"]
    if count >= MAX_DATASETS:
        raise AppError("quality_dataset_limit", "Too many production datasets; delete one first.",
                       status_code=_REJECTED, params={"max": MAX_DATASETS})
    try:
        cols = dq.preview(source, fmt, sample_rows=0)["columns"]
    except Exception as exc:  # noqa: BLE001
        raise _unreadable(exc) from None
    m = clean_mapping(mapping, cols)
    try:
        parsed = dq.parse_runs(source, fmt, m)
    except ValueError as exc:
        if str(exc).startswith("too_many_runs"):
            raise AppError("quality_too_many_runs", "The file has more runs than the module analyses.",
                           status_code=_REJECTED, params={"max": dq.MAX_RUNS}) from None
        raise _unreadable(exc) from None
    except Exception as exc:  # noqa: BLE001
        raise _unreadable(exc) from None
    runs = parsed["runs"]
    if not runs:
        raise AppError("quality_no_usable_runs", "No row could be read as a production run.",
                       status_code=_REJECTED, params={"rejected": parsed["rejected"], "rows": parsed["rows_read"]})
    dataset_id = generate_id("qd")
    name = (name or "").strip()[:200] or dataset_id
    with get_conn() as conn:
        with conn.cursor() as cur:
            # Count and insert as one step per company: two imports arriving together
            # must not both see room for the last dataset.
            cur.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"quality_import:{tenant_id}",))
            cur.execute("SELECT COUNT(*) AS n FROM quality_datasets WHERE tenant_id = %s", (tenant_id,))
            if cur.fetchone()["n"] >= MAX_DATASETS:
                raise AppError("quality_dataset_limit", "Too many production datasets; delete one first.",
                               status_code=_REJECTED, params={"max": MAX_DATASETS})
            cur.execute(
                """INSERT INTO quality_datasets
                   (id, tenant_id, name, source_kind, source_ref, mapping, parameters, run_count, rejected, created_by)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (dataset_id, tenant_id, name, kind, ref, psycopg2.extras.Json(m),
                 psycopg2.extras.Json(parsed["parameters"]), len(runs),
                 psycopg2.extras.Json(parsed["rejected"]), user_id))
            psycopg2.extras.execute_values(
                cur,
                "INSERT INTO quality_runs (tenant_id, dataset_id, run_ts, line, sku, lot, qty_in, qty_scrap, scrap_pct, params) VALUES %s",
                [(tenant_id, dataset_id, r["run_ts"], r["line"], r["sku"], r["lot"], r["qty_in"], r["qty_scrap"],
                  r["scrap_pct"], psycopg2.extras.Json(r["params"])) for r in runs],
                page_size=1000)
    record_event(tenant_id, user_id, "quality.dataset_imported", resource=dataset_id,
                 details={"dataset_name": name, "runs": len(runs)})
    return public(_get(tenant_id, dataset_id))


def import_file(tenant_id: str, user_id: str, name: str, content: bytes, filename: str, mapping: dict) -> dict:
    suffix = _check_upload(content, filename)
    return _import(tenant_id, user_id, name, "upload", filename[:200], content, _fmt(suffix), mapping)


def import_dataset(tenant_id: str, user_id: str, name: str, dataset_id: str, mapping: dict) -> dict:
    path = _core_dataset_path(tenant_id, dataset_id)
    row = query_one("SELECT parent_id FROM datasets WHERE id = %s AND tenant_id = %s", (dataset_id, tenant_id))
    kind = "sql" if row and row.get("parent_id") else "dataset"
    return _import(tenant_id, user_id, name, kind, dataset_id, path, None, mapping)


# ── Reads ────────────────────────────────────────────────────────────────────────

def public(row: dict) -> dict:
    return {
        "id": row["id"], "name": row["name"], "source_kind": row["source_kind"], "source_ref": row["source_ref"],
        "mapping": row["mapping"], "parameters": row["parameters"], "run_count": row["run_count"],
        "rejected": row["rejected"], "target_scrap_pct": row["target_scrap_pct"],
        "baseline_runs": row["baseline_runs"], "created_at": row["created_at"].isoformat(),
    }


def list_datasets(tenant_id: str) -> list[dict]:
    rows = query(
        """SELECT d.*, (a.dataset_id IS NOT NULL) AS analyzed, a.status AS analysis_status,
                  a.analyzed_at
           FROM quality_datasets d LEFT JOIN quality_analyses a ON a.dataset_id = d.id
           WHERE d.tenant_id = %s ORDER BY d.created_at DESC""", (tenant_id,))
    return [{**public(r), "analyzed": r["analyzed"], "analysis_status": r["analysis_status"],
             "analyzed_at": r["analyzed_at"].isoformat() if r["analyzed_at"] else None} for r in rows]


def get_dataset(tenant_id: str, dataset_id: str) -> dict:
    return public(_get(tenant_id, dataset_id))


def list_runs(tenant_id: str, dataset_id: str, limit: int, offset: int) -> dict:
    _get(tenant_id, dataset_id)
    rows = query(
        """SELECT id, run_ts, line, sku, lot, qty_in, qty_scrap, scrap_pct, params FROM quality_runs
           WHERE dataset_id = %s AND tenant_id = %s ORDER BY run_ts DESC, id DESC LIMIT %s OFFSET %s""",
        (dataset_id, tenant_id, limit, offset))
    total = query_one("SELECT COUNT(*) AS n FROM quality_runs WHERE dataset_id = %s", (dataset_id,))["n"]
    return {"total": total, "items": [{**r, "run_ts": r["run_ts"].isoformat()} for r in rows]}


def update_settings(tenant_id: str, dataset_id: str, changes: dict) -> dict:
    """Change the named settings only: a key that is absent keeps its stored value,
    a key set to None clears it."""
    _get(tenant_id, dataset_id)
    cols = [c for c in ("target_scrap_pct", "baseline_runs") if c in changes]
    if cols:
        execute(f"UPDATE quality_datasets SET {', '.join(f'{c} = %s' for c in cols)} WHERE id = %s AND tenant_id = %s",
                (*[changes[c] for c in cols], dataset_id, tenant_id))
    return get_dataset(tenant_id, dataset_id)


def delete_dataset(tenant_id: str, user_id: str, dataset_id: str) -> None:
    ds = _get(tenant_id, dataset_id)
    execute("DELETE FROM quality_datasets WHERE id = %s AND tenant_id = %s", (dataset_id, tenant_id))
    record_event(tenant_id, user_id, "quality.dataset_deleted", resource=dataset_id,
                 details={"dataset_name": ds["name"]})


# ── Analysis ─────────────────────────────────────────────────────────────────────

def _unit_costs(tenant_id: str, skus: list[str]) -> dict[str, float]:
    if not skus:
        return {}
    rows = query("SELECT sku, unit_cost FROM inventory_stock WHERE tenant_id = %s AND sku = ANY(%s) "
                 "AND unit_cost IS NOT NULL", (tenant_id, skus))
    return {r["sku"]: float(r["unit_cost"]) for r in rows}


def _store(dataset_id: str, tenant_id: str, status: str, result=None, code=None, params=None) -> None:
    execute(
        """INSERT INTO quality_analyses (dataset_id, tenant_id, status, refusal_code, refusal_params, result,
                                         narrative, narrative_source, analyzed_at)
           VALUES (%s,%s,%s,%s,%s,%s,NULL,NULL,NOW())
           ON CONFLICT (dataset_id) DO UPDATE SET status = EXCLUDED.status, refusal_code = EXCLUDED.refusal_code,
             refusal_params = EXCLUDED.refusal_params, result = EXCLUDED.result, narrative = NULL,
             narrative_source = NULL, analyzed_at = NOW()""",
        (dataset_id, tenant_id, status, code, psycopg2.extras.Json(params) if params is not None else None,
         psycopg2.extras.Json(result) if result is not None else None))


def analyze(tenant_id: str, user_id: str, dataset_id: str) -> dict:
    ds = _get(tenant_id, dataset_id)
    runs = query(
        """SELECT id, run_ts, line, sku, lot, qty_in, qty_scrap, scrap_pct, params FROM quality_runs
           WHERE dataset_id = %s AND tenant_id = %s ORDER BY run_ts, id""", (dataset_id, tenant_id))
    skus = sorted({r["sku"] for r in runs if r["sku"]})
    try:
        result = dq.analyze(runs, list(ds["parameters"]), target_pct=ds["target_scrap_pct"],
                            baseline_runs=ds["baseline_runs"], unit_costs=_unit_costs(tenant_id, skus))
    except dq.QualityRefused as exc:
        _store(dataset_id, tenant_id, "refused", code=exc.code, params=exc.params)
        raise AppError(exc.code, exc.message, status_code=_REJECTED, params=exc.params) from None
    _store(dataset_id, tenant_id, "ok", result=result)
    _alert(tenant_id, user_id, ds, result)
    return get_analysis(tenant_id, dataset_id)


def _alert(tenant_id: str, user_id: str, ds: dict, result: dict) -> None:
    """One bell entry per analysis that finds deviations in runs the last
    analysis had not seen. Never an e-mail."""
    seen = ds["last_alerted_ts"]
    since = seen if seen else datetime.fromisoformat(result["data"]["recent_cutoff"])
    fresh = [d for d in result["deviations"]
             if (datetime.fromisoformat(d["run_ts"]) > since if seen else datetime.fromisoformat(d["run_ts"]) >= since)]
    execute("UPDATE quality_datasets SET last_alerted_ts = %s WHERE id = %s AND tenant_id = %s",
            (result["data"]["last_run"], ds["id"], tenant_id))
    if not fresh:
        return
    series = sorted({d["series"] for d in fresh})[:3]
    record_event(tenant_id, user_id, "quality.deviations_found", resource=ds["id"],
                 details={"dataset_name": ds["name"], "deviations": len(fresh)},
                 reason="quality_runs_off_limits",
                 reason_params={"dataset_name": ds["name"], "deviations": len(fresh), "series": ", ".join(series)})


def get_analysis(tenant_id: str, dataset_id: str) -> dict:
    _get(tenant_id, dataset_id)
    row = query_one("SELECT * FROM quality_analyses WHERE dataset_id = %s AND tenant_id = %s", (dataset_id, tenant_id))
    if not row:
        return {"status": "none", "result": None}
    return {"status": row["status"], "refusal_code": row["refusal_code"], "refusal_params": row["refusal_params"],
            "result": row["result"], "narrative": row["narrative"], "narrative_source": row["narrative_source"],
            "analyzed_at": row["analyzed_at"].isoformat()}


# ── Narrative (optional AI, always with the rule-based text) ────────────────────

_LANG = {"es": "Spanish", "en": "English", "pt": "Brazilian Portuguese"}


def narrative(tenant_id: str, dataset_id: str, lang: str) -> dict:
    a = get_analysis(tenant_id, dataset_id)
    if a["status"] != "ok":
        raise AppError("quality_not_analyzed", "Run the analysis first.", status_code=409)
    res = a["result"]
    rules_text = "\n".join(r["text"] for r in res["recommendations"]) or "No finding to report."
    text, source, reason = rules_text, "rules", None
    try:
        from backend.ai.local_llm import get_llm_client
        client = get_llm_client(tenant_id, timeout=45.0)
    except Exception as exc:  # noqa: BLE001 — LLMNotConfigured and friends
        client, reason = None, "not_configured"
        log.info("quality narrative: no AI client for tenant=%s: %s", tenant_id, exc)
    if client is not None:
        facts = {"waste": res["waste"]["total"], "model": {k: res["model"][k] for k in ("kind", "cv_r2", "reliable", "runs")},
                 "findings": [r["text"] for r in res["recommendations"]],
                 "deviations": res["deviation_total"], "target_pct": res["target_pct"]}
        system = ("You write a short briefing (at most 120 words) for a plant manager from production-waste "
                  "findings. Use ONLY the facts given; never invent numbers, causes or remedies beyond them. "
                  f"Answer in {_LANG.get(lang, 'English')}.")
        try:
            resp = client.messages.create(max_tokens=500, system=system,
                                          messages=[{"role": "user", "content": json.dumps(facts, default=str)}])
            content = getattr(resp, "content", None) or []
            out = (getattr(content[0], "text", "") if content else "").strip()
            if out:
                text, source = out, "llm"
            else:
                reason = "llm_error"
        except Exception as exc:  # noqa: BLE001
            reason = "llm_error"
            log.warning("quality narrative: model call failed: %s", exc)
    execute("UPDATE quality_analyses SET narrative = %s, narrative_source = %s WHERE dataset_id = %s AND tenant_id = %s",
            (text, source, dataset_id, tenant_id))
    return {"narrative": text, "source": source, "degraded_reason": reason}


# ── Link to core (read only) ───────────────────────────────────────────────────

def _materials(tenant_id: str, parent_sku: str,
                visible: Callable[[list[dict]], list[dict]]) -> list[dict]:
    """The bill of materials of one product, one row per material.

    Stock is per (product, warehouse): joining it straight onto the BOM listed a
    material once per warehouse that holds it. `current_stock` is the sum over
    the warehouses the caller may see (`visible`), None when none of them holds
    the material — never another warehouse's figure."""
    bom = query("SELECT child_sku, quantity, unit FROM bom_items WHERE tenant_id = %s AND parent_sku = %s "
                "ORDER BY child_sku", (tenant_id, parent_sku))
    if not bom:
        return []
    stock = query("SELECT sku, warehouse, display_name, current_stock FROM inventory_stock "
                  "WHERE tenant_id = %s AND sku = ANY(%s) ORDER BY sku, warehouse",
                  (tenant_id, [b["child_sku"] for b in bom]))
    names: dict[str, str] = {}
    for s in stock:
        if s["display_name"] and s["sku"] not in names:
            names[s["sku"]] = s["display_name"]
    on_hand: dict[str, float] = {}
    for s in visible(stock):
        if s["current_stock"] is not None:
            on_hand[s["sku"]] = on_hand.get(s["sku"], 0.0) + float(s["current_stock"])
    return [{"sku": b["child_sku"], "name": names.get(b["child_sku"]), "unit": b["unit"],
             "per_unit": float(b["quantity"]), "current_stock": on_hand.get(b["child_sku"])} for b in bom]


def material_impact(tenant_id: str, dataset_id: str,
                    visible: Optional[Callable[[list[dict]], list[dict]]] = None) -> dict:
    """What the predicted scrap of recent runs means for raw-material use, from
    the bill of materials. Read-only: nothing here reaches a purchase decision.

    `visible` narrows per-warehouse stock rows to the caller's warehouse scope
    (the router passes `warehouse_scope.filter_rows`); None means every warehouse."""
    visible = visible or (lambda rows: rows)
    a = get_analysis(tenant_id, dataset_id)
    if a["status"] != "ok":
        return {"available": False, "reason": "not_analyzed", "items": []}
    res = a["result"]
    if not res["model"]["reliable"]:
        return {"available": False, "reason": "model_unreliable", "items": []}
    items = []
    for s in res["sku_expected_scrap"]:
        avg_in = s["avg_qty_in"]
        if avg_in is None:
            continue
        scrap_units = avg_in * s["predicted_scrap_pct"] / 100
        extra = avg_in * (s["predicted_scrap_pct"] - s["baseline_scrap_pct"]) / 100
        bom = _materials(tenant_id, s["sku"], visible)
        items.append({
            "sku": s["sku"], "recent_runs": s["recent_runs"], "predicted_scrap_pct": s["predicted_scrap_pct"],
            "baseline_scrap_pct": s["baseline_scrap_pct"], "avg_qty_in": avg_in,
            "scrap_units_per_run": scrap_units, "extra_scrap_units_per_run": extra, "has_bom": bool(bom),
            "materials": [{**b, "scrap_qty_per_run": b["per_unit"] * scrap_units,
                           "extra_qty_per_run": b["per_unit"] * extra} for b in bom],
        })
    items.sort(key=lambda i: i["extra_scrap_units_per_run"], reverse=True)
    return {"available": True, "reason": None, "items": items}
