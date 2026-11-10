"""What to tell a buyer today, decided by rules over the account's own data.

The candidates are DETERMINISTIC on purpose. A model never decides what is
worth saying, what is urgent or what the numbers are: this module does, from
the same reads the screens make (`AccountData` — every one a GET endpoint
function). The model, when there is one, only rewords these items
(`service.py`), and every number it writes is checked against the facts listed
here.

Each candidate covers a situation at the level of the WHOLE account, which the
per-product cards on /compras do not show: where the overstock money sits, a
late order that carries a red product, a supplier slowing down under products
at risk, a sync that stopped feeding the forecast, a forecast that fell behind
its own data. Items that /compras already shows in its own panel (the list of
late orders, the demand-peak cards, the "data is blind" banner) are still built
— the daily digest has no such panels — but carry `shown_on_compras` so the
screen leaves them out.

An item:

    code              stable identifier of the situation
    text_code         the wording to use (a code can have variants, e.g. a sync
                      that failed today vs. one silent for a week)
    priority          0-100, higher first; `severity` is derived from it
    params            what the sentence interpolates — counts and percentages
                      as numbers, money pre-formatted in the tenant's currency
                      (only the backend knows it), dates as ISO strings
    facts             the evidence: every number a reworded sentence may use
    action            {route, code}: the screen that settles it and the label
    shown_on_compras  True when /compras already shows this in its own panel
    text              the sentence in English (API clients, the model's
                      reference, the fallback of a client with no catalogue)

Copy for people lives elsewhere: `advice.<text_code>` in the frontend
catalogue, `advice_<text_code>` in `backend/notifications/locale.py` for the
digest. Both are keyed by `text_code` and fed `params`.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Optional

MAX_ITEMS = 7

# Thresholds, each with the reason it sits where it does.
# A demand trend counts as a shift at +/-25% over the last two weeks: the
# briefing already lists every product with a trend, and below a quarter the
# move is within what a normal fortnight does.
DEMAND_SHIFT_PCT = 25.0
# Several products moving together is the account-level signal; one product
# moving is already a recommendation line on /compras.
DEMAND_SHIFT_MIN_PRODUCTS = 2
# A supplier is "unreliable" below 70% on time, and only once its on-time rate
# is measurable at all (the scorecard's own sample floor).
ON_TIME_FLOOR = 0.70
# A forecast is "behind its data" when the database holds a week more of sales
# than the forecast was trained on.
FORECAST_BEHIND_DAYS = 7
# A demand peak is worth a line when its order-by date is this close.
SPIKE_HORIZON_DAYS = 14
# How many names a sentence lists.
MAX_NAMES = 3

ROUTES = {
    "data_sources": "/archivos",
    "stock_sync":   "/sincronizacion",
    "sales":        "/ventas",
    "inventory":    "/inventario",
    "orders":       "/pedidos",
    "suppliers":    "/proveedores",
    "forecasts":    "/pronosticos",
    "accuracy":     "/precision",
}

# English wording, keyed by text_code. The same params as the catalogues.
TEXTS_EN: dict[str, str] = {
    "sales_sync_failing":
        "The sales sync with “{source}” has brought no new sales for {days} days. "
        "Until it is fixed, the forecast keeps planning on old sales.",
    "sales_sync_failing_recent":
        "The sales sync with “{source}” failed on its latest runs. "
        "Check the connection before the forecast falls behind.",
    "stock_sync_failing":
        "Your stock sync “{source}” has not updated stock in {days} days. "
        "Until it does, the stock signal judges today with old quantities.",
    "stock_sync_failing_recent":
        "Your stock sync “{source}” failed on its latest runs. "
        "The quantities on screen are still the ones from its last good run.",
    "stock_sync_never_ran":
        "Your stock sync “{source}” has never completed a run, "
        "so the stock signal has no quantities from it yet.",
    "forecast_behind_sales":
        "Your forecast was trained on sales up to {through}, but your database "
        "already has sales up to {latest} ({days} more days). Update the forecast "
        "so today's quantities count them.",
    "sales_data_stale":
        "Your newest sales are {days} days old. The forecast is extrapolating from "
        "there: upload the latest sales so it plans on what is selling now.",
    "stock_data_stale":
        "Nobody has updated the stock quantities in {days} days. Every sale since "
        "then is missing from the stock signal: load today's stock.",
    "no_stock_data_all":
        "None of your products has stock on record ({total} without stock), so the "
        "stock signal cannot judge them. Load your stock to get real recommendations.",
    "no_stock_data_some":
        "Products with no stock on record: {n} of {total}. They stay out of today's "
        "recommendations until you load their stock.",
    "late_order_holds_risk":
        "Order {reference} from {supplier} was due on {due} and has not arrived; it "
        "carries products you are about to run out of: {names}. Ask {supplier} for a "
        "firm date before ordering them again.",
    "overdue_orders":
        "Orders past their expected arrival: {n}. The oldest, from {supplier}, was "
        "due on {due}. Record what arrived so stock and lead times stay true.",
    "supplier_slower_hits_risk":
        "{supplier} is taking {recent} days to deliver instead of its usual {usual}, "
        "and products at risk depend on it: {names}. Order them earlier or ask for "
        "a firm date.",
    "supplier_unreliable":
        "{supplier} arrived on time in only {pct}% of its last {receptions} deliveries. "
        "Its products need a larger cushion than its declared lead time suggests.",
    "supplier_unreliable_hits_risk":
        "{supplier} arrived on time in only {pct}% of its last {receptions} deliveries, "
        "and products at risk depend on it: {names}. Keep a larger cushion for them "
        "or line up a second supplier.",
    # `amount` is the WHOLE stock value of the overstocked products, not the
    # part above their overstock line, so it is worded as what they hold — not
    # as money the overstock ties up or a pause would free (math audit O11).
    "overstock_concentrated":
        "You hold {amount} in overstocked products. {names} hold {top_amount} of it "
        "({pct}%): pause their next orders first.",
    "overstock_single":
        "You hold {amount} in overstocked products, all of it in {names}. Pause its "
        "next order so no more cash gets tied up.",
    "demand_rising":
        "Demand is rising for several products at once (up to +{pct}%): {names}. If "
        "it holds, they will need to be ordered sooner; check their forecasts before "
        "the next order.",
    "demand_falling":
        "Demand is falling for several products (down to {pct}%): {names}. Hold their "
        "next orders so stock does not pile up.",
    "upcoming_spike":
        "{name} is heading for a peak (+{pct}%) around {peak_date}. To have the stock "
        "in time, order by {order_by}.",
    "upcoming_spike_late":
        "{name} is heading for a peak (+{pct}%) around {peak_date} and the date to "
        "order in time ({order_by}) has passed. Order now or expect to fall short.",
    "accuracy_dropping":
        "Your forecast is missing by more than when it was trained: its error went "
        "from {baseline}% to {realised}% on the sales since. Retrain it with the "
        "latest sales.",
    "committed_at_risk":
        "Customer commitments not covered by stock and arrivals: {n}. The first falls "
        "due on {date} ({customer}).",
    "committed_at_risk_late":
        "Customer commitments not covered by stock and arrivals: {n}. The first falls "
        "due on {date} ({customer}), and for some the date to order in time has "
        "already passed.",
}


# ── Small helpers ────────────────────────────────────────────────────────────

def _today(today: Optional[date]) -> date:
    return today or datetime.now(timezone.utc).date()


def _as_date(value: Any) -> Optional[date]:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _clean(value: float) -> float | int:
    """A figure as a sentence shows it: whole numbers without '.0'."""
    v = round(float(value), 1)
    return int(v) if v.is_integer() else v


def _name(item: dict) -> str:
    return str(item.get("display_name") or item.get("sku") or "")


def _names(items: list[dict]) -> str:
    return ", ".join(_name(i) for i in items[:MAX_NAMES])


def severity(priority: int) -> str:
    if priority >= 85:
        return "critical"
    if priority >= 60:
        return "warning"
    return "info"


def _item(code: str, priority: int, params: dict, action: tuple[str, str], *,
          text_code: Optional[str] = None, facts: Optional[dict] = None,
          shown_on_compras: bool = False) -> dict:
    tc = text_code or code
    return {
        "code": code,
        "text_code": tc,
        "priority": int(priority),
        "severity": severity(priority),
        "params": params,
        "facts": {**params, **(facts or {})},
        "action": {"route": ROUTES[action[0]], "code": action[1]},
        "shown_on_compras": shown_on_compras,
        "text": TEXTS_EN[tc].format(**params),
    }


def _at_risk(data) -> list[dict]:
    """Red, then amber products, as the briefing lists them."""
    b = data.briefing or {}
    return list(b.get("risks") or []) + list(b.get("warnings") or [])


def _by_supplier(items: list[dict], supplier: str) -> list[dict]:
    key = (supplier or "").strip().casefold()
    return [i for i in items if (i.get("supplier") or "").strip().casefold() == key and key]


# ── The rules ────────────────────────────────────────────────────────────────

def _sales_syncs(data, today: date) -> list[dict]:
    out = []
    for s in data.sales_syncs or []:
        if s.get("enabled") is False or s.get("status") not in ("error", "blocked"):
            continue
        since = _as_date(s.get("last_ok_at")) or _as_date(s.get("created_at"))
        days = (today - since).days if since else 0
        params = {"source": s.get("source_name") or "?", "days": days,
                  "error": s.get("last_error_code")}
        out.append(_item(
            "sales_sync_failing", 96 if s.get("status") == "blocked" else 84, params,
            ("data_sources", "review_connection"),
            text_code="sales_sync_failing" if days >= 2 else "sales_sync_failing_recent"))
    return out


_STOCK_SYNC_PRIORITY = {"blocked": 95, "degraded": 86, "paused": 80, "stale": 74}


def _stock_syncs(data) -> list[dict]:
    out = []
    for p in data.stock_sync_health or []:
        status = p.get("status")
        if not p.get("enabled") or status not in _STOCK_SYNC_PRIORITY:
            continue
        age_s = p.get("last_success_age_s")
        days = int(age_s // 86400) if age_s is not None else None
        params = {"source": p.get("name") or "?", "days": days if days is not None else 0,
                  "status": status, "failures": int(p.get("consecutive_failures") or 0)}
        if days is None:
            text_code = "stock_sync_never_ran"
        elif days >= 2:
            text_code = "stock_sync_failing"
        else:
            text_code = "stock_sync_failing_recent"
        out.append(_item("stock_sync_failing", _STOCK_SYNC_PRIORITY[status], params,
                         ("stock_sync", "review_sync"), text_code=text_code))
    return out


def _forecast_behind(data) -> list[dict]:
    through = _as_date(((data.freshness or {}).get("sales") or {}).get("data_through"))
    latest = max((d for d in (_as_date(s.get("latest_date")) for s in data.sales_syncs or []
                              if s.get("status") == "ok") if d), default=None)
    if not through or not latest:
        return []
    days = (latest - through).days
    if days < FORECAST_BEHIND_DAYS:
        return []
    return [_item("forecast_behind_sales", 70,
                  {"through": through.isoformat(), "latest": latest.isoformat(), "days": days},
                  ("sales", "update_forecast"))]


def _stale_data(data, *, stock_sync_reported: bool) -> list[dict]:
    out = []
    fresh = data.freshness or {}
    sales = fresh.get("sales") or {}
    # A company whose sales come from a sync hears about the sync instead.
    if sales.get("state") in ("stale", "blind") and not (data.sales_syncs or []):
        blind = sales["state"] == "blind"
        out.append(_item("sales_data_stale", 80 if blind else 58,
                         {"days": int(sales.get("age_days") or 0)},
                         ("sales", "upload_sales"), shown_on_compras=blind))
    stock = fresh.get("stock") or {}
    if stock.get("state") in ("stale", "blind") and not stock_sync_reported:
        blind = stock["state"] == "blind"
        out.append(_item("stock_data_stale", 82 if blind else 60,
                         {"days": int(stock.get("age_days") or 0)},
                         ("inventory", "update_stock"), shown_on_compras=blind))
    return out


def _no_stock(data) -> list[dict]:
    k = (data.briefing or {}).get("kpis") or {}
    n, total = int(k.get("sin_datos") or 0), int(k.get("total_skus") or 0)
    if n <= 0 or total <= 0:
        return []
    # /compras prints its own "N of M products not counted" line with the same
    # link, under the KPIs: the digest needs this item, the screen does not.
    if n >= total:
        return [_item("no_stock_data", 88, {"n": n, "total": total},
                      ("inventory", "load_stock"), text_code="no_stock_data_all",
                      shown_on_compras=True)]
    return [_item("no_stock_data", 50, {"n": n, "total": total},
                  ("inventory", "load_stock"), text_code="no_stock_data_some",
                  shown_on_compras=True)]


def _late_orders(data) -> list[dict]:
    from backend.inventory.roi_service import format_po_number

    overdue = sorted(data.overdue_pos or [], key=lambda o: -(o.get("days_overdue") or 0))
    if not overdue:
        return []
    risk = {i.get("sku"): i for i in _at_risk(data)}
    numbers = {p.get("id"): p.get("po_number") for p in data.po_history or []}
    out: list[dict] = []
    seen: set = set()
    # The five most overdue are enough: past them the list is history, and each
    # one costs a read of its lines.
    for o in overdue[:5]:
        key = (o.get("po_log_id"), o.get("supplier"))
        if key in seen or len(out) >= 2:
            continue
        seen.add(key)
        lines = (data.po_items(o.get("po_log_id")) or {}).get("items") or []
        supplier = (o.get("supplier") or "").strip().casefold()
        hits = []
        for line in lines:
            if supplier and (line.get("supplier") or "").strip().casefold() != supplier:
                continue
            item = risk.get(line.get("sku"))
            if item is not None and item not in hits:
                hits.append(item)
        if not hits:
            continue
        red = any(i.get("signal") == "PEDIR_YA" for i in hits)
        out.append(_item(
            "late_order_holds_risk", 93 if red else 82,
            {"reference": format_po_number(numbers.get(o.get("po_log_id")), o.get("po_log_id")),
             "supplier": o.get("supplier") or "?", "due": o.get("expected_arrival"),
             "names": _names(hits), "n": len(hits)},
            ("orders", "open_orders"),
            facts={"days_overdue": o.get("days_overdue")}))
    # Every late order, for the digest. /compras lists them in its own panel.
    ids = {o.get("po_log_id") for o in overdue}
    oldest = overdue[0]
    out.append(_item(
        "overdue_orders", 62,
        {"n": len(ids), "supplier": oldest.get("supplier") or "?",
         "due": oldest.get("expected_arrival")},
        ("orders", "record_reception"),
        facts={"days_overdue": oldest.get("days_overdue")}, shown_on_compras=True))
    return out


def _suppliers(data) -> list[dict]:
    risk = _at_risk(data)
    out: list[dict] = []
    slower: set[str] = set()
    for a in data.lead_time_alerts or []:
        hits = _by_supplier(risk, a.get("supplier") or "")
        if not hits:
            continue          # the drift alone is /compras' own banner
        slower.add((a.get("supplier") or "").strip().casefold())
        out.append(_item(
            "supplier_slower_hits_risk", 78,
            {"supplier": a.get("supplier"), "recent": _clean(_num(a.get("lead_time_recent"))),
             "usual": _clean(_num(a.get("lead_time_historical"))),
             "names": _names(hits), "n": len(hits)},
            ("suppliers", "open_suppliers"),
            facts={"deviation_days": a.get("deviation_days")}))
    unreliable = []
    for r in data.scorecard or []:
        rate = r.get("on_time_rate")
        name = (r.get("supplier") or "").strip()
        if (not r.get("on_time_measurable") or rate is None or float(rate) >= ON_TIME_FLOOR
                or not name or name.casefold() in slower):
            continue
        unreliable.append(r)
    unreliable.sort(key=lambda r: float(r.get("on_time_rate") or 0))
    for r in unreliable[:2]:
        hits = _by_supplier(risk, r.get("supplier") or "")
        params = {"supplier": r.get("supplier"), "pct": round(float(r["on_time_rate"]) * 100),
                  "receptions": int(r.get("n_receptions") or 0)}
        if hits:
            params.update({"names": _names(hits), "n": len(hits)})
        out.append(_item(
            "supplier_unreliable", 72 if hits else 62, params,
            ("suppliers", "open_suppliers"),
            text_code="supplier_unreliable_hits_risk" if hits else "supplier_unreliable",
            facts={"on_time_rate": r.get("on_time_rate")}))
    return out


def _overstock(data) -> list[dict]:
    b = data.briefing or {}
    k = b.get("kpis") or {}
    capital = _num(k.get("capital_in_overstock"))
    over = [i for i in b.get("overstocked") or [] if _num(i.get("inventory_value")) > 0]
    if capital <= 0 or not over:
        return []
    top = over[:MAX_NAMES]
    top_value = sum(_num(i.get("inventory_value")) for i in top)
    pct = round(top_value / capital * 100) if capital else 0
    total_value = _num(k.get("total_inventory_value"))
    # More than a quarter of the warehouse's value parked in overstock is a
    # cash problem, not a footnote.
    priority = 60 if total_value and capital / total_value > 0.25 else 52
    params = {"amount": data.money(capital), "n": int(k.get("overstock") or len(over)),
              "names": _names(top), "top_amount": data.money(top_value), "pct": pct}
    facts = {"stock_value_of_overstocked_products": round(capital, 2),
             "top_value": round(top_value, 2),
             "total_inventory_value": round(total_value, 2)}
    if len(over) == 1:
        return [_item("overstock_concentrated", priority, params, ("inventory", "review_overstock"),
                      text_code="overstock_single", facts=facts)]
    return [_item("overstock_concentrated", priority, params, ("inventory", "review_overstock"),
                  facts=facts)]


def _demand(data) -> list[dict]:
    changes = [i for i in (data.briefing or {}).get("demand_changes") or []
               if i.get("demand_trend_pct") is not None]
    out = []
    up = sorted([i for i in changes if _num(i["demand_trend_pct"]) >= DEMAND_SHIFT_PCT],
                key=lambda i: -_num(i["demand_trend_pct"]))
    if len(up) >= DEMAND_SHIFT_MIN_PRODUCTS:
        out.append(_item("demand_rising", 48,
                         {"n": len(up), "names": _names(up),
                          "pct": round(_num(up[0]["demand_trend_pct"]))},
                         ("forecasts", "open_forecasts")))
    down = sorted([i for i in changes if _num(i["demand_trend_pct"]) <= -DEMAND_SHIFT_PCT],
                  key=lambda i: _num(i["demand_trend_pct"]))
    if len(down) >= DEMAND_SHIFT_MIN_PRODUCTS:
        out.append(_item("demand_falling", 46,
                         {"n": len(down), "names": _names(down),
                          "pct": round(_num(down[0]["demand_trend_pct"]))},
                         ("forecasts", "open_forecasts")))
    return out


def _spikes(data, today: date) -> list[dict]:
    soon = []
    for s in (data.briefing or {}).get("demand_spikes") or []:
        order_by = _as_date(s.get("order_by_date"))
        if order_by is None:
            continue
        if s.get("already_late") or (order_by - today).days <= SPIKE_HORIZON_DAYS:
            soon.append((order_by, s))
    if not soon:
        return []
    order_by, s = sorted(soon, key=lambda t: t[0])[0]
    late = bool(s.get("already_late")) or order_by < today
    return [_item(
        "upcoming_spike", 76 if late else 64,
        {"name": _name(s), "pct": int(round(_num(s.get("uplift_pct")))),
         "peak_date": s.get("peak_date"), "order_by": order_by.isoformat()},
        ("forecasts", "open_forecasts"),
        text_code="upcoming_spike_late" if late else "upcoming_spike",
        facts={"lead_time_days": s.get("lead_time_days")}, shown_on_compras=True)]


def _accuracy(data) -> list[dict]:
    t = data.accuracy_tracking or {}
    if t.get("status") != "degraded":
        return []
    base, real = t.get("baseline_wape"), t.get("realised_wape")
    if base is None or real is None:
        return []
    return [_item("accuracy_dropping", 68,
                  {"baseline": round(float(base) * 100), "realised": round(float(real) * 100)},
                  ("accuracy", "review_accuracy"),
                  facts={"degradation_pct": t.get("degradation_pct")})]


def _commitments(data) -> list[dict]:
    items = [i for i in (data.committed_demand or {}).get("items") or [] if i.get("at_risk")]
    if not items:
        return []
    items.sort(key=lambda i: str(i.get("delivery_date") or ""))
    first = items[0]
    late = any(i.get("order_date_passed") for i in items)
    return [_item(
        "committed_at_risk", 86 if late else 74,
        {"n": len(items), "customer": first.get("customer") or first.get("sku") or "?",
         "date": str(first.get("delivery_date") or "")[:10]},
        ("inventory", "review_commitments"),
        text_code="committed_at_risk_late" if late else "committed_at_risk",
        facts={"shortfall": round(sum(_num(i.get("shortfall")) for i in items), 2)})]


# ── Assembly ─────────────────────────────────────────────────────────────────

def build_candidates(data, *, today: Optional[date] = None, limit: int = MAX_ITEMS) -> list[dict]:
    """Every situation that applies today, most important first, at most `limit`.

    `data` is an `AccountData` (or anything with the same attributes — the
    tests pass a stub). A section that could not be read is simply absent: it
    contributes no item rather than a wrong one.
    """
    today = _today(today)
    stock_syncs = _stock_syncs(data)
    items = (
        _sales_syncs(data, today) + stock_syncs + _forecast_behind(data)
        + _stale_data(data, stock_sync_reported=bool(stock_syncs))
        + _no_stock(data) + _late_orders(data) + _suppliers(data) + _overstock(data)
        + _demand(data) + _spikes(data, today) + _accuracy(data) + _commitments(data)
    )
    items.sort(key=lambda i: (-i["priority"], i["code"], i["text"]))
    return items[:limit]
