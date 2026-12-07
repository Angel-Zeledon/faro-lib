"""
Planned promotions with an uplift learned from the company's own history.

A promotion is a plan: which SKUs (or categories), when, and what mechanic. What
it does to demand is not typed in a vacuum: StockAI measures it on the company's
past promotions (a promo flag / promo type / promo price in the sales file, and
past planned promotions once their dates have passed) and stores the result with
the promotion (`uplift_snapshot`). With no history the multiplier the person
typed is used, and the row says "typed".

The planned promotion reaches the recommendation through the SAME path the
calendar events use: `_active_events_window` returns it as an event-shaped dict
(marked `_promotion`), and `_event_demand_multiplier` resolves its per-SKU
multiplier with `resolve_for_item` below. Purchase quantities, the semaforo and
the plans therefore see it, and `events_applied` names it as a promotion.

When the dates have passed, `evaluate` measures what really happened against the
same baseline logic and stores planned vs actual on the promotion (`outcome`).

Statistics live in `forecasting_core.evaluation.promotion_uplift`; reading the
sales file lives in `backend/dataframes/promo_history.py`.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Any, Optional

from backend.db.connection import _json, execute, query, query_one
from backend.errors import AppError

log = logging.getLogger(__name__)

MECHANICS = ("discount_pct", "price", "two_for_one", "display")
SCOPE_TYPES = ("sku", "category")
MAX_SCOPE_VALUES = 500
# The dip after a promotion is looked at for as many days as the promotion ran,
# never more than this (mirrors the learner's MAX_DIP_OBS for daily data).
MAX_DIP_DAYS = 14
# A learned dip is applied to purchases only when it is a dip (below 1) and
# not absurdly deep; deeper readings are measurement noise on thin baselines.
MIN_DIP_FACTOR = 0.3


# ── Rows ─────────────────────────────────────────────────────────────────────

def _fmt(row: Optional[dict]) -> Optional[dict]:
    if row is None:
        return None
    out = dict(row)
    for k in ("start_date", "end_date"):
        if isinstance(out.get(k), (date, datetime)):
            out[k] = out[k].isoformat()[:10]
    for k in ("created_at", "updated_at", "evaluated_at"):
        if isinstance(out.get(k), datetime):
            out[k] = out[k].isoformat()
    return out


def get(tenant_id: str, promotion_id: str) -> Optional[dict]:
    return _fmt(query_one(
        "SELECT * FROM promotions WHERE tenant_id = %s AND id = %s",
        (tenant_id, promotion_id)))


def list_promotions(tenant_id: str) -> list[dict]:
    return [_fmt(r) for r in query(
        "SELECT * FROM promotions WHERE tenant_id = %s ORDER BY start_date DESC, created_at DESC",
        (tenant_id,))]


def require(tenant_id: str, promotion_id: str) -> dict:
    row = get(tenant_id, promotion_id)
    if not row:
        raise AppError("promotion_not_found", "Promotion not found", status_code=404)
    return row


# ── Validation ───────────────────────────────────────────────────────────────

def _clean_scope(scope_type: str, values: list[str]) -> list[str]:
    seen: dict[str, str] = {}
    for v in values or []:
        s = str(v).strip()
        if not s:
            continue
        if len(s) > 200:
            raise AppError("promotion_scope_value_too_long",
                           "A SKU or category name is longer than 200 characters",
                           params={"max": 200})
        seen.setdefault(s.lower() if scope_type == "category" else s, s)
    if not seen:
        raise AppError("promotion_scope_empty",
                       "A promotion needs at least one SKU or category")
    if len(seen) > MAX_SCOPE_VALUES:
        raise AppError("promotion_scope_too_large",
                       f"A promotion covers at most {MAX_SCOPE_VALUES} SKUs or categories",
                       params={"max": MAX_SCOPE_VALUES})
    return list(seen.values())


def _unknown_skus(tenant_id: str, skus: list[str]) -> list[str]:
    """SKUs of the list that have no stock row (a typo would plan a promotion
    that silently moves nothing)."""
    known = {r["sku"] for r in query(
        "SELECT DISTINCT sku FROM inventory_stock WHERE tenant_id = %s AND sku = ANY(%s)",
        (tenant_id, list(skus)))}
    return [s for s in skus if s not in known]


def _validate(tenant_id: str, data: dict) -> dict:
    try:
        start = date.fromisoformat(str(data["start_date"])[:10])
        end = date.fromisoformat(str(data["end_date"])[:10])
    except (KeyError, ValueError):
        raise AppError("promotion_invalid_dates", "start_date and end_date must be ISO dates")
    if end < start:
        raise AppError("promotion_end_before_start", "end_date must not be before start_date")
    if (end - start).days > 365:
        raise AppError("promotion_too_long", "A promotion cannot run longer than a year",
                       params={"max_days": 365})
    mechanic = data.get("mechanic")
    if mechanic not in MECHANICS:
        raise AppError("promotion_mechanic_invalid", "Unknown promotion mechanic",
                       params={"allowed": ", ".join(MECHANICS)})
    pct, price = data.get("discount_pct"), data.get("promo_price")
    if mechanic == "discount_pct" and not (pct is not None and 0 < float(pct) <= 100):
        raise AppError("promotion_discount_required",
                       "A percentage-discount promotion needs a discount between 0 and 100")
    if mechanic == "price" and not (price is not None and float(price) > 0):
        raise AppError("promotion_price_required",
                       "A price promotion needs a promotional price above zero")
    scope_type = data.get("scope_type")
    if scope_type not in SCOPE_TYPES:
        raise AppError("promotion_scope_invalid", "scope_type must be 'sku' or 'category'")
    scope_values = _clean_scope(scope_type, data.get("scope_values") or [])
    if scope_type == "sku":
        missing = _unknown_skus(tenant_id, scope_values)
        if missing:
            raise AppError("promotion_unknown_skus",
                           "These SKUs are not in the inventory: " + ", ".join(missing[:20]),
                           status_code=422,
                           params={"skus": ", ".join(missing[:20]), "count": len(missing)})
    warehouse = (data.get("warehouse") or "").strip() or None
    if warehouse and not query_one(
            "SELECT 1 FROM warehouses WHERE tenant_id = %s AND lower(name) = lower(%s)",
            (tenant_id, warehouse)):
        raise AppError("warehouse_not_found", "Warehouse not found",
                       status_code=404, params={"warehouse": warehouse})
    typed = float(data.get("typed_multiplier") if data.get("typed_multiplier") is not None else 1.0)
    return {
        "name": str(data["name"]).strip(), "start_date": start, "end_date": end,
        "mechanic": mechanic,
        "discount_pct": float(pct) if mechanic == "discount_pct" else None,
        "promo_price": float(price) if mechanic == "price" else None,
        "scope_type": scope_type, "scope_values": scope_values, "warehouse": warehouse,
        "typed_multiplier": typed, "note": (data.get("note") or None),
    }


# ── History: the sales file with its promotion flags ─────────────────────────

def _stock_categories(tenant_id: str) -> dict[str, str]:
    rows = query(
        "SELECT DISTINCT ON (sku) sku, category FROM inventory_stock "
        "WHERE tenant_id = %s AND category IS NOT NULL AND category <> '' "
        "ORDER BY sku, category", (tenant_id,))
    return {r["sku"]: r["category"] for r in rows}


def _stock_attributes(tenant_id: str) -> dict[str, dict]:
    """Category and supplier of every stock SKU (one row per SKU; when its
    warehouse rows disagree the alphabetically first non-empty value wins,
    as `_stock_categories` does)."""
    rows = query(
        "SELECT sku, MIN(NULLIF(TRIM(category), '')) AS category, "
        "MIN(NULLIF(TRIM(supplier), '')) AS supplier FROM inventory_stock "
        "WHERE tenant_id = %s GROUP BY sku", (tenant_id,))
    return {r["sku"]: {"category": r["category"], "supplier": r["supplier"]} for r in rows}


def _sibling_universe(in_scope: list[str], attrs: dict[str, dict]) -> set[str]:
    """SKUs that share a category or a supplier with any SKU of the promotion."""
    def key(v):
        return str(v).strip().lower() if v else ""
    cats = {key((attrs.get(s) or {}).get("category")) for s in in_scope} - {""}
    sups = {key((attrs.get(s) or {}).get("supplier")) for s in in_scope} - {""}
    return {s for s, a in attrs.items()
            if key(a.get("category")) in cats or key(a.get("supplier")) in sups}


def _sku_universe(tenant_id: str, promo: dict) -> tuple[list[str], dict[str, str]]:
    """(SKUs the promotion covers, category of every stock SKU)."""
    cats = _stock_categories(tenant_id)
    if promo["scope_type"] == "sku":
        return list(promo["scope_values"]), cats
    wanted = {v.strip().lower() for v in promo["scope_values"]}
    return [s for s, c in cats.items() if c.strip().lower() in wanted], cats


def _past_windows(tenant_id: str, today: date, exclude_id: Optional[str],
                  cats: dict[str, str]) -> dict[str, list[tuple[str, str]]]:
    """Dates of past planned promotions, per SKU, as history flags."""
    out: dict[str, list[tuple[str, str]]] = {}
    rows = query(
        "SELECT id, start_date, end_date, scope_type, scope_values FROM promotions "
        "WHERE tenant_id = %s AND active IS TRUE AND end_date < %s", (tenant_id, today))
    for r in rows:
        if r["id"] == exclude_id:
            continue
        vals = r["scope_values"] or []
        if r["scope_type"] == "sku":
            skus = list(vals)
        else:
            wanted = {str(v).strip().lower() for v in vals}
            skus = [s for s, c in cats.items() if c.strip().lower() in wanted]
        for s in skus:
            out.setdefault(s, []).append((r["start_date"].isoformat(), r["end_date"].isoformat()))
    return out


def _history_columns(tenant_id: str) -> dict:
    """The planning session's dataset and which of its columns say what, or
    {"error": code}."""
    from backend.datasets.service import get_dataset
    from backend.db import session_store
    from backend.inventory.service import get_latest_completed_session
    from backend.sessions.data_gate import resolve_columns

    latest = get_latest_completed_session(tenant_id)
    if not latest:
        return {"error": "no_session"}
    sid = latest["session_id"]
    from backend.sessions.service import get_session
    session = get_session(tenant_id, sid) or {}
    cols = resolve_columns(session_store.get_field(tenant_id, sid, "columns_cfg") or {})
    cmap = cols.get("canonical_mapping") or {}
    if not (cols.get("date") and cols.get("target") and cols.get("group")):
        return {"error": "columns_missing"}
    ds = get_dataset(tenant_id, session.get("dataset_id")) if session.get("dataset_id") else None
    if not ds or not ds.get("file_path"):
        return {"error": "no_dataset"}
    return {
        "session": session, "session_id": sid, "dataset": ds,
        "date": cols["date"], "target": cols["target"], "sku": cols["group"],
        "promo": cmap.get("promo"), "promo_type": cmap.get("promo_type"),
        "promo_price": cmap.get("promo_price"),
    }


def _read_history(tenant_id: str, src: dict, path: str, skus: set[str],
                  windows: dict) -> dict:
    from backend.dataframes.promo_history import read_observations
    try:
        return read_observations(
            path, date_col=src["date"], target_col=src["target"], sku_col=src["sku"],
            promo_col=src["promo"], promo_type_col=src["promo_type"],
            promo_price_col=src["promo_price"], only_skus=skus, extra_windows=windows)
    except Exception as exc:  # an unreadable file is a reason, not a 500
        log.warning("promotion history unreadable tenant=%s: %s", tenant_id, exc)
        return {"error": "unreadable"}


# ── Learning ─────────────────────────────────────────────────────────────────

def learn(tenant_id: str, promo: dict, today: Optional[date] = None) -> dict:
    """The uplift snapshot for this promotion: what StockAI learned for each of
    its SKUs from past promotions, or why it could not. It also carries
    `sibling_effects`: what the past promotions of these SKUs did to their
    category / supplier mates (read-only evidence, never applied to demand)."""
    from forecasting_core.evaluation.promotion_uplift import learn_promotion_uplift

    today = today or date.today()
    now = datetime.now(timezone.utc).isoformat()
    base = {"learned_at": now, "skus": {}, "categories": {}, "status": "no_history",
            "reason": None, "history_source": None}
    in_scope, cats = _sku_universe(tenant_id, promo)
    src = _history_columns(tenant_id)
    if "error" in src:
        return {**base, "reason": src["error"],
                "sibling_effects": _siblings_unavailable(src["error"])}
    # Category mates give a thin SKU something to be shrunk toward.
    cat_names = {cats[s].strip().lower() for s in in_scope if s in cats}
    relevant = set(in_scope) | {s for s, c in cats.items() if c.strip().lower() in cat_names}
    attrs = _stock_attributes(tenant_id)
    read_set = relevant | _sibling_universe(in_scope, attrs)
    windows = _past_windows(tenant_id, today, promo.get("id"), cats)
    hist = _read_history(tenant_id, src, src["dataset"]["file_path"], read_set,
                         {s: w for s, w in windows.items() if s in read_set})
    if "error" in hist:
        return {**base, "reason": hist["error"],
                "sibling_effects": _siblings_unavailable(hist["error"])}
    observations = hist["observations"]
    # The uplift learns from exactly the SKUs it always did: supplier mates
    # read for the sibling evidence must not move its pooled spread.
    learned = learn_promotion_uplift(
        {s: o for s, o in observations.items() if s in relevant},
        {s: c.strip().lower() for s, c in cats.items()})
    has_flags = bool(hist.get("flagged_skus", set()) & relevant)
    siblings = _siblings_from(observations, in_scope, attrs)
    skus = {s: e for s, e in learned["skus"].items() if s in set(in_scope)}
    categories = {c: e for c, e in learned["categories"].items() if c in cat_names}
    if not skus and not categories:
        return {**base, "reason": "no_promotions_in_history",
                "history_source": "flags" if has_flags else "none",
                "sibling_effects": siblings}
    return {
        **base, "status": "learned", "session_id": src["session_id"],
        "dataset_id": src["dataset"]["id"],
        "history_source": ("flags+planned" if has_flags and windows else
                           "flags" if has_flags else "planned"),
        "skus": skus, "categories": categories, "sibling_effects": siblings,
    }


# ── Siblings: what a promotion did to the products around it ────────────────
# Read-only evidence for the person planning (gap #15, cannibalisation and
# halo). The rule lives in forecasting_core.evaluation.promotion_siblings; it
# never changes a forecast or a purchase quantity.

# Focal SKUs returned in full; the rest are counted.
MAX_SIBLING_FOCAL_ROWS = 100


def _siblings_unavailable(reason: str) -> dict:
    return {"status": "unavailable", "reason": reason, "focal": [],
            "n_focal": 0, "n_with_effects": 0}


def _siblings_from(observations: dict, in_scope: list[str], attrs: dict) -> dict:
    from forecasting_core.evaluation.promotion_siblings import detect_sibling_effects

    res = detect_sibling_effects(observations, in_scope, attrs)
    rows = [{"sku": sku, **entry} for sku, entry in res["focal"].items()]
    rows.sort(key=lambda r: (r["status"] != "effects", -r["n_windows"], r["sku"]))
    return {
        "status": "computed", "reason": None,
        "focal": rows[:MAX_SIBLING_FOCAL_ROWS],
        "n_focal": res["n_focal"],
        "n_with_effects": sum(1 for r in rows if r["status"] == "effects"),
    }


def sibling_effects(tenant_id: str, scope_type: str, scope_values: list[str],
                    today: Optional[date] = None) -> dict:
    """For a promotion being planned (not saved yet): what the past promotions
    of its SKUs did to the other SKUs of their category or supplier.

    Returns `{"status": "computed" | "unavailable", "reason", "focal": [...],
    "n_focal", "n_with_effects"}`; a focal entry with nothing to report says
    why (`insufficient_evidence` + reason), never an empty answer."""
    if scope_type not in SCOPE_TYPES:
        raise AppError("promotion_scope_invalid", "scope_type must be 'sku' or 'category'")
    values = _clean_scope(scope_type, scope_values)
    today = today or date.today()
    in_scope, cats = _sku_universe(tenant_id, {"scope_type": scope_type, "scope_values": values})
    if not in_scope:
        return _siblings_unavailable("no_skus_in_scope")
    src = _history_columns(tenant_id)
    if "error" in src:
        return _siblings_unavailable(src["error"])
    attrs = _stock_attributes(tenant_id)
    read_set = set(in_scope) | _sibling_universe(in_scope, attrs)
    windows = _past_windows(tenant_id, today, None, cats)
    hist = _read_history(tenant_id, src, src["dataset"]["file_path"], read_set,
                         {s: w for s, w in windows.items() if s in read_set})
    if "error" in hist:
        return _siblings_unavailable(hist["error"])
    return _siblings_from(hist["observations"], in_scope, attrs)


def _save_snapshot(tenant_id: str, promotion_id: str, snapshot: dict) -> None:
    execute("UPDATE promotions SET uplift_snapshot = %s, updated_at = NOW() "
            "WHERE tenant_id = %s AND id = %s",
            (_json(snapshot), tenant_id, promotion_id))


# ── CRUD ─────────────────────────────────────────────────────────────────────

def create(tenant_id: str, user_id: Optional[str], data: dict) -> dict:
    v = _validate(tenant_id, data)
    pid = f"promo_{uuid.uuid4().hex[:12]}"
    execute(
        """INSERT INTO promotions
             (id, tenant_id, name, start_date, end_date, mechanic, discount_pct,
              promo_price, scope_type, scope_values, warehouse, typed_multiplier,
              note, created_by)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (pid, tenant_id, v["name"], v["start_date"], v["end_date"], v["mechanic"],
         v["discount_pct"], v["promo_price"], v["scope_type"], _json(v["scope_values"]),
         v["warehouse"], v["typed_multiplier"], v["note"], user_id))
    row = require(tenant_id, pid)
    _save_snapshot(tenant_id, pid, learn(tenant_id, row))
    return require(tenant_id, pid)


def update(tenant_id: str, promotion_id: str, data: dict) -> dict:
    cur = require(tenant_id, promotion_id)
    if cur["evaluated_at"]:
        raise AppError("promotion_evaluated",
                       "A promotion that was already measured is history and cannot change",
                       status_code=409)
    merged = {**cur, **{k: v for k, v in data.items() if v is not None}}
    v = _validate(tenant_id, merged)
    active = data.get("active", cur["active"])
    execute(
        """UPDATE promotions SET name=%s, start_date=%s, end_date=%s, mechanic=%s,
             discount_pct=%s, promo_price=%s, scope_type=%s, scope_values=%s,
             warehouse=%s, typed_multiplier=%s, note=%s, active=%s, updated_at=NOW()
           WHERE tenant_id=%s AND id=%s""",
        (v["name"], v["start_date"], v["end_date"], v["mechanic"], v["discount_pct"],
         v["promo_price"], v["scope_type"], _json(v["scope_values"]), v["warehouse"],
         v["typed_multiplier"], v["note"], bool(active), tenant_id, promotion_id))
    row = require(tenant_id, promotion_id)
    _save_snapshot(tenant_id, promotion_id, learn(tenant_id, row))
    return require(tenant_id, promotion_id)


def refresh_uplift(tenant_id: str, promotion_id: str) -> dict:
    """Learn again from the history as it is now (new sales, new past promotions)."""
    row = require(tenant_id, promotion_id)
    if row["evaluated_at"]:
        raise AppError("promotion_evaluated",
                       "A promotion that was already measured is history and cannot change",
                       status_code=409)
    _save_snapshot(tenant_id, promotion_id, learn(tenant_id, row))
    return require(tenant_id, promotion_id)


def delete(tenant_id: str, promotion_id: str) -> None:
    row = require(tenant_id, promotion_id)
    if row["evaluated_at"]:
        raise AppError("promotion_evaluated",
                       "A promotion that was already measured is history and cannot be deleted",
                       status_code=409)
    execute("DELETE FROM promotions WHERE tenant_id = %s AND id = %s",
            (tenant_id, promotion_id))


# ── Resolution: what the recommendation uses ─────────────────────────────────

def _resolve(promo: dict, sku: Optional[str], category: Optional[str]) -> Optional[dict]:
    """{multiplier, source, n_promotions, low, high, dip_factor} for one SKU of a
    promotion, or None when the SKU is not in its scope.

    source: "learned" (the SKU's own promotions, shrunk when few), "category"
    (the category's promotions) or "typed" (the number the person entered)."""
    cat_key = (category or "").strip().lower()
    if promo["scope_type"] == "sku":
        if sku is None or sku not in promo["scope_values"]:
            return None
    else:
        wanted = {str(v).strip().lower() for v in promo["scope_values"]}
        if not cat_key or cat_key not in wanted:
            return None
    snap = promo.get("uplift_snapshot") or {}
    entry = (snap.get("skus") or {}).get(sku or "")
    if entry and entry.get("uplift"):
        return {"multiplier": float(entry["uplift"]),
                "source": "learned" if entry.get("source") != "category" else "category",
                "n_promotions": int(entry.get("n_promotions") or 0),
                "low": entry.get("low"), "high": entry.get("high"),
                "dip_factor": entry.get("dip_factor")}
    cat = (snap.get("categories") or {}).get(cat_key)
    if cat and cat.get("uplift"):
        return {"multiplier": float(cat["uplift"]), "source": "category",
                "n_promotions": int(cat.get("n_promotions") or 0),
                "low": cat.get("low"), "high": cat.get("high"),
                "dip_factor": cat.get("dip_factor")}
    return {"multiplier": float(promo["typed_multiplier"]), "source": "typed",
            "n_promotions": 0, "low": None, "high": None, "dip_factor": None}


def resolve_for_item(ev: dict, item: dict) -> Optional[tuple[float, str, dict]]:
    """(multiplier, multiplier_source, extra fields for the `events_applied`
    entry) of an event-shaped promotion for a status item, or None when the
    promotion does not touch it. Called by `_event_demand_multiplier`."""
    promo = ev["_promotion"]
    wh = promo.get("warehouse")
    if wh:
        # A promotion for one warehouse never moves the company-wide view (its
        # share of the SKU's demand is not known there); the per-warehouse rows
        # carry their warehouse.
        item_wh = item.get("warehouse")
        if not item_wh or item_wh.strip().lower() != wh.strip().lower():
            return None
    res = _resolve(promo, item.get("sku"), item.get("category"))
    if res is None:
        return None
    extra = {
        "kind": "promotion", "promotion_id": promo["id"],
        "uplift_source": res["source"], "n_promotions": res["n_promotions"],
        "uplift_low": res["low"], "uplift_high": res["high"],
    }
    if ev.get("_dip"):
        d = res["dip_factor"]
        if d is None or not (MIN_DIP_FACTOR <= d < 1.0):
            return None
        extra["kind"] = "promotion_dip"
        return float(d), "event", extra
    return res["multiplier"], "event", extra


def event_shaped(tenant_id: str, today: date) -> list[dict]:
    """Active promotions that have not entirely passed, as event-shaped dicts
    for `_active_events_window` (one tenant-wide query), plus the post-promotion
    dip of each as a second event."""
    rows = query(
        "SELECT * FROM promotions WHERE tenant_id = %s AND active IS TRUE "
        "AND end_date >= %s ORDER BY start_date",
        (tenant_id, today - timedelta(days=MAX_DIP_DAYS)))
    out: list[dict] = []
    for r in rows:
        promo = _fmt(r)
        if r["end_date"] >= today:
            out.append({"id": r["id"], "name": r["name"], "start_date": r["start_date"],
                        "end_date": r["end_date"], "multiplier": float(r["typed_multiplier"]),
                        "_promotion": promo})
        dip_days = min((r["end_date"] - r["start_date"]).days + 1, MAX_DIP_DAYS)
        dip_end = r["end_date"] + timedelta(days=dip_days)
        snap = r.get("uplift_snapshot") or {}
        has_dip = any(e.get("dip_factor") for e in (snap.get("skus") or {}).values()) or \
            any(e.get("dip_factor") for e in (snap.get("categories") or {}).values())
        if has_dip and dip_end >= today:
            out.append({"id": f"{r['id']}:dip", "name": r["name"],
                        "start_date": r["end_date"] + timedelta(days=1), "end_date": dip_end,
                        "multiplier": 1.0, "_promotion": promo, "_dip": True})
    return out


# ── After the dates: planned vs actual ───────────────────────────────────────

def evaluate(tenant_id: str, promotion_id: str, today: Optional[date] = None) -> dict:
    """Measure what a finished promotion really did, per SKU and overall, and
    store it next to what was planned. Idempotent: an evaluated promotion is
    returned as it is."""
    from forecasting_core.evaluation.promotion_uplift import measure_promotion

    today = today or date.today()
    promo = require(tenant_id, promotion_id)
    if promo["evaluated_at"]:
        return promo
    if date.fromisoformat(promo["end_date"]) >= today:
        raise AppError("promotion_not_finished",
                       "A promotion can be measured only after its last day",
                       status_code=409, params={"end_date": promo["end_date"]})
    in_scope, cats = _sku_universe(tenant_id, promo)
    src = _history_columns(tenant_id)
    outcome: dict[str, Any] = {"status": "insufficient_data", "reason": None, "skus": [],
                               "overall": None}
    if "error" in src:
        outcome["reason"] = src["error"]
    else:
        windows = _past_windows(tenant_id, today, promotion_id, cats)
        paths = _dataset_paths(tenant_id, src, promo)
        hist: dict = {"error": "no_dataset"}
        for path in paths:
            hist = _read_history(tenant_id, src, path, set(in_scope),
                                 {s: w for s, w in windows.items() if s in set(in_scope)})
            if "error" not in hist and _covers(hist["observations"], promo):
                break
        if "error" in hist:
            outcome["reason"] = hist["error"]
        else:
            outcome = _measure_all(promo, hist["observations"], measure_promotion, cats)
    # Only a real measurement closes the promotion. "No sales file yet" / "the
    # file stops before the last day" is a reason to try again once the sales
    # are loaded, not a verdict: locking it would leave the promotion unable to
    # ever be measured, edited or deleted.
    stamp = "evaluated_at = NOW(), " if outcome.get("status") == "measured" else ""
    execute(f"UPDATE promotions SET outcome = %s, {stamp}updated_at = NOW() "
            "WHERE tenant_id = %s AND id = %s", (_json(outcome), tenant_id, promotion_id))
    return require(tenant_id, promotion_id)


def _covers(observations: dict, promo: dict) -> bool:
    end = promo["end_date"]
    return any(rows and max(r[0] for r in rows) >= end for rows in observations.values())


def _dataset_paths(tenant_id: str, src: dict, promo: dict) -> list[str]:
    """Files to try, best first: those whose dates reach the promotion's end
    (a sales file uploaded after the promotion), then the planning session's."""
    from backend.datasets.service import get_dataset
    from backend.forecast_check import service as fc_service

    paths: list[str] = []
    try:
        cands = fc_service._candidates(tenant_id, src["session"], src["date"],
                                       promo["start_date"], promo["end_date"])
        for c in fc_service._rank_for_auto_pick(cands, None)[:fc_service.MAX_CANDIDATES_TRIED]:
            ds = get_dataset(tenant_id, c["dataset_id"])
            if ds and ds.get("file_path"):
                paths.append(ds["file_path"])
    except Exception as exc:
        log.warning("promotion evaluate: dataset ranking failed tenant=%s: %s", tenant_id, exc)
    own = src["dataset"]["file_path"]
    return paths + ([own] if own not in paths else [])


def _measure_all(promo: dict, observations: dict, measure, cats: dict) -> dict:
    rows: list[dict] = []
    for sku, obs in observations.items():
        m = measure(obs, promo["start_date"], promo["end_date"])
        if not m or m.get("uplift") is None:
            continue
        res = _resolve(promo, sku, cats.get(sku))
        planned = (res or {}).get("multiplier") if res else None
        rows.append({
            "sku": sku, "planned_uplift": planned,
            "planned_source": (res or {}).get("source"),
            "actual_uplift": round(m["uplift"], 4),
            "promo_units": round(m["promo_units"], 3),
            "baseline_units": round(m["baseline_units"], 3),
            "dip_ratio": round(m["dip_ratio"], 4) if m.get("dip_ratio") is not None else None,
        })
    if not rows:
        return {"status": "insufficient_data", "reason": "no_comparable_baseline",
                "skus": [], "overall": None}
    promo_units = sum(r["promo_units"] for r in rows)
    base_units = sum(r["baseline_units"] for r in rows)
    planned_rows = [r for r in rows if r["planned_uplift"]]
    planned_overall = (sum(r["planned_uplift"] * r["baseline_units"] for r in planned_rows)
                       / sum(r["baseline_units"] for r in planned_rows)) if planned_rows else None
    actual_overall = promo_units / base_units if base_units > 0 else None
    dips = [r["dip_ratio"] for r in rows if r["dip_ratio"] is not None]
    return {
        "status": "measured", "reason": None,
        "skus": sorted(rows, key=lambda r: -r["baseline_units"])[:200],
        "overall": {
            "planned_uplift": round(planned_overall, 4) if planned_overall else None,
            "actual_uplift": round(actual_overall, 4) if actual_overall else None,
            "error_pct": (round((planned_overall / actual_overall - 1) * 100, 1)
                          if planned_overall and actual_overall else None),
            "n_skus": len(rows), "extra_units": round(promo_units - base_units, 1),
            "dip_ratio": round(sorted(dips)[len(dips) // 2], 4) if dips else None,
        },
    }


def evaluate_due(tenant_id: str, today: Optional[date] = None) -> list[dict]:
    """Measure every active promotion whose last day has passed."""
    today = today or date.today()
    due = query(
        "SELECT id FROM promotions WHERE tenant_id = %s AND evaluated_at IS NULL "
        "AND end_date < %s ORDER BY end_date", (tenant_id, today))
    return [evaluate(tenant_id, r["id"], today) for r in due]
