"""
What-if on the company's own history (the /impacto screen's counterfactual).

"Had you bought what StockAI recommends over the last N months, what would
have happened?" The decision rules and the arithmetic live in ForecastingCore
(`forecasting_core.business.what_if`); this module only gathers the inputs and
states where every one of them came from:

  * demand        — the recorded sales of the dataset the ACTIVE planning
                    session trained on, summed per SKU at that session's grain;
  * the window    — the last N months of that dataset (not of the calendar:
                    the replay needs sales, and the file ends where it ends);
  * parameters    — each SKU's lead time, service level, MOQ, unit cost and
                    sale price as configured TODAY in inventory_stock, with the
                    product's defaults where a SKU has no row;
  * the forecast  — a completed back-test session of the same grain whose
                    forecast starts on or before the window (so it was trained
                    on data that ended before it), else the trailing average;
  * what the company actually did — its own stock record (`inventory_snapshots`)
                    and the order lines it placed in the app, for SKUs whose
                    record covers the window.

Read-only and cached per input fingerprint, so opening the screen twice costs
one replay and any change to stock, orders or the dataset recomputes it.
"""
from __future__ import annotations

import logging
import math
import os
from datetime import date, datetime, timedelta, timezone
from typing import Optional

from backend.db.connection import query, query_one

log = logging.getLogger(__name__)

# Planning grains the replay understands, with the days one bucket stands for.
BUCKET_DAYS = {"daily": 1, "weekly": 7, "monthly": 30}
_GRAIN_BY_FREQ = {None: "daily", "W-MON": "weekly", "MS": "monthly"}

# Trailing window the policy estimates demand from (~8 weeks), and the simple
# rule's review period (~1 month), in days; converted to buckets per grain.
LOOKBACK_DAYS = 56
RULE_PERIOD_DAYS = 30

# What a SKU with no inventory_stock row is planned with — the column defaults
# of inventory_stock itself, so the replay matches what the status screen would
# assume for the same SKU.
DEFAULT_LEAD_TIME_DAYS = 15
DEFAULT_SERVICE_LEVEL = 0.95
DEFAULT_MOQ = 1.0

# A screen-sized answer: the SKUs with most sales in the window are replayed,
# the payload says how many were left out, and the per-SKU table is shorter.
MAX_SKUS = 2000
MAX_SKU_ROWS = 50

# The company's record covers a SKU when its stock level is known on the day
# the window opens AND it was written on average at least once a week inside
# it — a level carried forward for months is not a record of anything.
RECORD_DAYS_PER_WRITE = 7

_CACHE: dict = {}
_CACHE_MAX = 64


# ── Calendar of buckets ───────────────────────────────────────────────────────

def _parse(d: str) -> date:
    return date.fromisoformat(d[:10])


def _add_months(d: date, k: int) -> date:
    m = d.month - 1 + k
    return date(d.year + m // 12, m % 12 + 1, 1)


def _step(d: date, grain: str, k: int = 1) -> date:
    if grain == "monthly":
        return _add_months(d, k)
    return d + timedelta(days=k * BUCKET_DAYS[grain])


def bucket_span(label: date, grain: str) -> tuple[date, date]:
    """[first day, last day] a bucket label stands for. Weekly labels are the
    week's closing Monday (pandas W-MON); monthly ones the 1st of the month."""
    if grain == "weekly":
        return label - timedelta(days=6), label
    if grain == "monthly":
        return label, _add_months(label, 1) - timedelta(days=1)
    return label, label


def bucket_labels(first: date, last: date, grain: str) -> list[date]:
    """Every bucket label from `first` to `last`, gaps included — a day (week,
    month) with no recorded sale is a bucket that sold zero, not a missing one."""
    out = []
    d = first
    while d <= last:
        out.append(d)
        d = _step(d, grain)
    return out


def window_buckets(months: int, grain: str) -> int:
    return max(1, int(round(months * 30 / BUCKET_DAYS[grain])))


def _days_to_buckets(days: float, grain: str) -> int:
    return max(1, int(round(days / BUCKET_DAYS[grain])))


# ── The company's own record ──────────────────────────────────────────────────

def _stock_points(tenant_id: str, skus: list[str], since: datetime, until: datetime):
    """Per SKU: (opening level before `since` or None, [(day, level)] inside).

    Tenant-wide levels — the sum over warehouses, one point per day — read the
    same way `inventory.service.tenant_wide_history` reads them.
    """
    from backend.inventory.service import tenant_wide_daily_levels

    rows_by: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, warehouse, current_stock, recorded_at FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at >= %s
             AND recorded_at < %s AND warehouse IS NOT NULL
           ORDER BY recorded_at ASC""",
            (tenant_id, skus, since, until)):
        rows_by.setdefault(r["sku"], []).append(r)
    opening_by: dict[str, dict[str, float]] = {}
    for r in query(
        """SELECT DISTINCT ON (sku, warehouse) sku, warehouse, current_stock
           FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at < %s
             AND warehouse IS NOT NULL
           ORDER BY sku, warehouse, recorded_at DESC""",
            (tenant_id, skus, since)):
        opening_by.setdefault(r["sku"], {})[r["warehouse"]] = float(r["current_stock"])
    # Rows written before snapshots carried a warehouse are tenant-wide already.
    legacy_by: dict[str, list[dict]] = {}
    for r in query(
        """SELECT sku, current_stock, recorded_at FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at >= %s
             AND recorded_at < %s AND warehouse IS NULL
           ORDER BY recorded_at ASC""",
            (tenant_id, skus, since, until)):
        legacy_by.setdefault(r["sku"], []).append(r)
    legacy_open = {r["sku"]: float(r["current_stock"]) for r in query(
        """SELECT DISTINCT ON (sku) sku, current_stock FROM inventory_snapshots
           WHERE tenant_id = %s AND sku = ANY(%s) AND recorded_at < %s
             AND warehouse IS NULL
           ORDER BY sku, recorded_at DESC""",
        (tenant_id, skus, since))}

    out = {}
    for sku in set(rows_by) | set(opening_by) | set(legacy_by) | set(legacy_open):
        opening = opening_by.get(sku)
        points = tenant_wide_daily_levels(rows_by.get(sku, []), opening) + [
            (r["recorded_at"], float(r["current_stock"])) for r in legacy_by.get(sku, [])]
        points.sort(key=lambda p: p[0])
        open_level = (sum(opening.values()) if opening
                      else legacy_open.get(sku))
        out[sku] = (open_level, [(at.astimezone(timezone.utc).date(), lvl) for at, lvl in points])
    return out


def observed_levels(
    opening: Optional[float], points: list[tuple[date, float]],
    spans: list[tuple[date, date]],
) -> Optional[list[float]]:
    """The recorded level at the close of each bucket, or None when the record
    does not cover the window (see RECORD_DAYS_PER_WRITE). Pure."""
    if opening is None or not spans:
        return None
    window_days = (spans[-1][1] - spans[0][0]).days + 1
    written_days = {d for d, _ in points}
    if len(written_days) < math.ceil(window_days / RECORD_DAYS_PER_WRITE):
        return None
    levels, level, j = [], opening, 0
    for _first, last in spans:
        while j < len(points) and points[j][0] <= last:
            level = points[j][1]
            j += 1
        levels.append(float(level))
    return levels


def _order_lines(tenant_id: str, skus: list[str], since: datetime, until: datetime) -> dict:
    """Order lines the company placed in the app inside the window, per SKU:
    standing orders only, lines it kept (approved/modified) with units > 0."""
    return {r["sku"]: (int(r["lines"]), float(r["units"])) for r in query(
        """SELECT i.sku, COUNT(*) AS lines, COALESCE(SUM(i.final_qty), 0) AS units
           FROM inventory_po_items i
           JOIN inventory_po_log l ON l.id = i.po_log_id AND l.tenant_id = i.tenant_id
           WHERE i.tenant_id = %s AND i.sku = ANY(%s)
             AND l.cancelled_at IS NULL
             AND i.status IN ('approved', 'modified') AND i.final_qty > 0
             AND l.generated_at >= %s AND l.generated_at < %s
           GROUP BY i.sku""",
        (tenant_id, skus, since, until))}


# ── Forecast from a back-test session ─────────────────────────────────────────

def _backtest_forecast(tenant_id: str, grain: str, window_first: date) -> Optional[dict]:
    """The newest completed back-test of this grain whose forecast starts on or
    before the window — its training data ended before the window opened, so
    reading it on any window bucket peeks at nothing. None when there is none."""
    from backend.forecast_check.service import _champion_forecasts

    for s in query(
        """SELECT id, name FROM sessions
           WHERE tenant_id = %s AND is_backtest AND status = 'COMPLETED'
             AND archived_at IS NULL AND COALESCE(granularity, 'daily') = %s
           ORDER BY updated_at DESC LIMIT 5""",
            (tenant_id, grain)):
        try:
            fc = _champion_forecasts(tenant_id, s["id"])
        except Exception:  # noqa: BLE001 - an unreadable back-test is skipped, not fatal
            log.warning("what_if: back-test %s unreadable", s["id"], exc_info=True)
            continue
        dates = [d for series in fc.values() for d in series]
        if not dates:
            continue
        if _parse(min(dates)) <= window_first <= _parse(max(dates)):
            return {"session_id": s["id"], "name": s["name"], "forecasts": fc}
    return None


# ── Entry point ───────────────────────────────────────────────────────────────

def _fingerprint(tenant_id: str) -> tuple:
    row = query_one(
        """SELECT
             (SELECT COUNT(*) FROM inventory_stock WHERE tenant_id = %s) AS stock_n,
             (SELECT MAX(updated_at) FROM inventory_stock WHERE tenant_id = %s) AS stock_at,
             (SELECT COUNT(*) FROM inventory_snapshots WHERE tenant_id = %s) AS snap_n,
             (SELECT COUNT(*) FROM inventory_po_items WHERE tenant_id = %s) AS lines_n,
             (SELECT MAX(GREATEST(generated_at, cancelled_at)) FROM inventory_po_log
               WHERE tenant_id = %s) AS po_at,
             (SELECT MAX(updated_at) FROM sessions WHERE tenant_id = %s) AS sessions_at,
             -- The order cadence each SKU is simulated with comes from its
             -- supplier; neither table has an updated_at, so the settings
             -- themselves are hashed — a changed cadence must not keep
             -- serving the replay computed with the old one.
             (SELECT md5(string_agg(id || ':' || active::text || ':'
                                    || COALESCE(review_period_days, 0)::text, ',' ORDER BY id))
                FROM suppliers WHERE tenant_id = %s) AS suppliers_h,
             (SELECT md5(string_agg(sku || '>' || supplier_id || ':' || is_primary::text,
                                    ',' ORDER BY sku, supplier_id))
                FROM sku_suppliers WHERE tenant_id = %s) AS sku_suppliers_h""",
        (tenant_id,) * 8) or {}
    return tuple(str(row.get(k)) for k in
                 ("stock_n", "stock_at", "snap_n", "lines_n", "po_at", "sessions_at",
                  "suppliers_h", "sku_suppliers_h"))


def _status(status: str, **extra) -> dict:
    return {"status": status, **extra}


def compute_what_if(tenant_id: str, months: int) -> dict:
    """The /impacto what-if payload. ``status`` is ``ok`` or says why not:
    ``no_session`` / ``dataset_missing`` / ``columns_missing`` / ``no_rows`` /
    ``unreadable`` / ``insufficient_history`` (with ``max_months``) /
    ``no_series``."""
    from backend.dataframes.actuals import load_actual_series
    from backend.datasets.service import get_dataset
    from backend.sessions import planning_service
    from backend.sessions import service as session_svc
    from backend.workers.runner import build_engine_config

    session_id = planning_service.resolve_active_session(tenant_id)
    if not session_id:
        return _status("no_session")
    session = session_svc.get_session(tenant_id, session_id) or {}
    ds = get_dataset(tenant_id, session["dataset_id"]) if session.get("dataset_id") else None
    path = (ds or {}).get("file_path")
    if not path or not os.path.exists(path):
        return _status("dataset_missing", session_id=session_id)

    st = os.stat(path)
    key = (tenant_id, session_id, path, st.st_mtime_ns, st.st_size, int(months),
           _fingerprint(tenant_id))
    hit = _CACHE.get(key)
    if hit is not None:
        return hit

    cfg = build_engine_config(tenant_id, session_id)
    cols = cfg["columns"]
    target_freq = (cfg.get("granularity") or {}).get("target_freq")
    grain = (session.get("granularity") or "").lower()
    if grain not in BUCKET_DAYS:
        grain = _GRAIN_BY_FREQ.get(target_freq, "daily")
    group = [k for k in (cols.get("group_keys") or []) if k][:1]

    try:
        loaded = load_actual_series(path, cols["date"], cols["target"], group, target_freq)
    except Exception:  # noqa: BLE001 - an unreadable file is a reason, not a 500
        log.warning("what_if: dataset unreadable tenant=%s", tenant_id, exc_info=True)
        return _status("unreadable", session_id=session_id)
    if "error" in loaded:
        return _status(loaded["error"], session_id=session_id)
    series = loaded["series"]
    all_labels = sorted({_parse(d) for s in series.values() for d in s})
    if not all_labels:
        return _status("no_series", session_id=session_id)

    labels = bucket_labels(all_labels[0], all_labels[-1], grain)
    n = window_buckets(months, grain)
    lookback = _days_to_buckets(LOOKBACK_DAYS, grain)
    rule_period = _days_to_buckets(RULE_PERIOD_DAYS, grain)
    min_history = max(2, rule_period)
    start = len(labels) - n
    if start < min_history:
        spare = max(0, len(labels) - min_history)
        return _status(
            "insufficient_history", session_id=session_id, grain=grain,
            max_months=int(spare * BUCKET_DAYS[grain] // 30),
            history_buckets=len(labels), required_buckets=n + min_history)

    index = {d: i for i, d in enumerate(labels)}
    histories: dict[str, list[float]] = {}
    for sku, by_date in series.items():
        h = [0.0] * len(labels)
        for d, v in by_date.items():
            i = index.get(_parse(d))
            if i is not None:
                h[i] = max(0.0, float(v))
        if any(h[max(0, start - lookback):]):
            histories[str(sku)] = h
    if not histories:
        return _status("no_series", session_id=session_id)

    ranked = sorted(histories, key=lambda s: (-sum(histories[s][start:]), s))
    skus = ranked[:MAX_SKUS]

    spans = [bucket_span(d, grain) for d in labels[start:]]
    since = datetime.combine(spans[0][0], datetime.min.time(), tzinfo=timezone.utc)
    until = datetime.combine(spans[-1][1] + timedelta(days=1), datetime.min.time(),
                             tzinfo=timezone.utc)

    from backend.inventory import supplier_service as sup_svc
    from backend.inventory.service import (
        _aggregate_stock_rows_by_sku, _resolve_review_period_days,
        _resolve_review_period_source, list_stock,
    )
    stock = _aggregate_stock_rows_by_sku(list_stock(tenant_id))
    # The order cadence the Panel's recommendation uses (`_calc_recommended`'s
    # review period): the SKU's supplier — its own field, else its primary
    # supplier — and that supplier's declared `review_period_days`. The replay
    # used to review EVERY bucket regardless, so a buyer who orders weekly was
    # shown a policy that ordered daily: hundreds of times the order lines and
    # far less stock than the recommendation it claims to replay would carry.
    # Declared, else learned from the order book, else the assumed weekly
    # cycle — the same resolution as the semáforo; the payload counts the
    # SKUs that ran on the assumption.
    primary_suppliers = sup_svc.get_primary_suppliers_map(tenant_id)
    review_period_map, review_period_sources = sup_svc.get_effective_review_periods(tenant_id)
    record = _stock_points(tenant_id, skus, since, until)
    lines = _order_lines(tenant_id, skus, since, until)
    backtest = _backtest_forecast(tenant_id, grain, labels[start])

    from forecasting_core.business.what_if import summarize, what_if_sku

    rows: list[dict] = []
    lead_days_used: list[float] = []
    service_used: list[float] = []
    review_used: list[int] = []
    defaults = {"lead_time": 0, "service_level": 0, "review": 0}
    for sku in skus:
        row = stock.get(sku) or {}
        supplier = row.get("supplier") or (primary_suppliers.get(sku) or {}).get("supplier_name")
        review_days = _resolve_review_period_days(supplier, review_period_map)
        if _resolve_review_period_source(supplier, review_period_sources) == "default":
            defaults["review"] += 1
        review = max(1, int(round(review_days / BUCKET_DAYS[grain])))
        review_used.append(review)
        lead_days = row.get("lead_time_days")
        if lead_days is None:
            lead_days = DEFAULT_LEAD_TIME_DAYS
            defaults["lead_time"] += 1
        level = row.get("service_level")
        if level is None:
            level = DEFAULT_SERVICE_LEVEL
            defaults["service_level"] += 1
        lead_days_used.append(float(lead_days))
        service_used.append(float(level))
        lead = int(round(float(lead_days) / BUCKET_DAYS[grain]))

        forecast = None
        fc = (backtest or {}).get("forecasts", {}).get(sku)
        if fc:
            ahead = labels[start:] + [_step(labels[-1], grain, k) for k in range(1, lead + 2)]
            forecast = [fc.get(d.isoformat()) for d in ahead]

        opening, points = record.get(sku, (None, []))
        levels = observed_levels(opening, points, spans)
        observed = None
        if levels is not None:
            n_lines, units = lines.get(sku, (0, 0.0))
            observed = {"levels": levels, "orders_placed": n_lines, "units_ordered": units}

        result = what_if_sku(
            histories[sku], start, n,
            lead_time=lead, service_level=float(level), lookback=lookback,
            rule_period=rule_period, review_period=review,
            unit_cost=(float(row["unit_cost"]) if row.get("unit_cost") is not None else None),
            sale_price=(float(row["sale_price"]) if row.get("sale_price") is not None else None),
            moq=float(row.get("moq") if row.get("moq") is not None else DEFAULT_MOQ),
            initial_stock=(opening if levels is not None else None),
            forecast=forecast, observed=observed,
        )
        rows.append({"sku": sku, "display_name": row.get("display_name"),
                     "lead_time_days": float(lead_days), **result})

    covered = [r for r in rows if r["actual"] is not None]
    actual = None
    if covered:
        actual = {
            "observed": summarize(covered, "actual"),
            "stockai": summarize(covered, "stockai"),
            "simple_rule": summarize(covered, "simple_rule"),
        }

    def _spread(vals: list[float]) -> dict:
        s = sorted(vals)
        return {"min": s[0], "max": s[-1], "median": s[len(s) // 2]}

    payload = {
        "status": "ok",
        "session_id": session_id,
        "session_name": session.get("name"),
        "dataset_id": ds["id"],
        "dataset_name": ds.get("name"),
        "grain": grain,
        "bucket_days": BUCKET_DAYS[grain],
        "window": {
            "months": int(months), "buckets": n,
            "from": spans[0][0].isoformat(), "to": spans[-1][1].isoformat(),
        },
        "assumptions": {
            "demand": "recorded_sales",
            "unmet_demand": "lost",
            "lookback_buckets": lookback,
            # Spread of the per-SKU review period in buckets; `undeclared_skus`
            # had no supplier cadence and were reviewed every bucket.
            "review_buckets": {**_spread([float(v) for v in review_used]),
                               "undeclared_skus": defaults["review"]},
            "rule_period_buckets": rule_period,
            "lead_time_days": {**_spread(lead_days_used),
                               "defaulted_skus": defaults["lead_time"],
                               "default": DEFAULT_LEAD_TIME_DAYS},
            "service_level": {**_spread(service_used),
                              "defaulted_skus": defaults["service_level"],
                              "default": DEFAULT_SERVICE_LEVEL},
            "starting_stock": {
                "stock_record": sum(1 for r in rows if r["starting_stock_source"] == "stock_record"),
                "assumed_order_up_to": sum(
                    1 for r in rows if r["starting_stock_source"] == "assumed_order_up_to"),
            },
            "forecast": {
                "backtest_session_id": (backtest or {}).get("session_id"),
                "backtest_session_name": (backtest or {}).get("name"),
                "skus_from_backtest": sum(1 for r in rows if r["forecast_buckets_from_model"]),
                "skus_trailing_average": sum(
                    1 for r in rows if not r["forecast_buckets_from_model"]),
            },
            "unit_cost_skus": sum(1 for r in rows if r["stockai"]["capital_tied_up"] is not None),
            "sale_price_skus": sum(1 for r in rows if r["stockai"]["lost_sales_value"] is not None),
            "parameters_as_of": datetime.now(timezone.utc).date().isoformat(),
        },
        "skus_simulated": len(rows),
        "skus_with_sales": len(histories),
        "stockai": summarize(rows, "stockai"),
        "simple_rule": summarize(rows, "simple_rule"),
        "actual": actual,
        "actual_skus": len(covered),
        "skus": rows[:MAX_SKU_ROWS],
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }
    if len(_CACHE) >= _CACHE_MAX:
        _CACHE.clear()
    _CACHE[key] = payload
    return payload
