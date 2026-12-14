"""
What-if scenario simulation (PENDIENTES #7).

A scenario is a named list of typed rules bound to one forecast session:

    demand_multiplier  {multiplier, sku?|category?, date_from?, date_to?}
    promo              {multiplier, sku?|category?, date_from, date_to}
    supplier_delay     {extra_days, supplier?}
    safety_stock       {service_level}

Running one is a pure read. Demand rules are translated into ForecastingCore
ScenarioEngine rules (backend/scenarios/bridge.py) and applied to the session's
stored forecast; supply-side rules become overrides on the inputs of the
EXISTING inventory math — the semáforo, reorder point and recommended quantity
are never recomputed here, they come from
`backend.inventory.service` fed with scenario-adjusted inputs.

The run result is a BASE vs SCENARIO comparison at portfolio level plus the
per-SKU rows that moved the most.
"""

from __future__ import annotations

import logging
from typing import Any, Optional

from backend.db.connection import query, query_one, execute, _json
from backend.errors import AppError
from backend.sessions.planning_scope import refuse_unusable_session
from backend.inventory.defaults import SOURCE_USER
from backend.inventory.supplier_key import supplier_key

log = logging.getLogger(__name__)

# ── Rule schema ───────────────────────────────────────────────────────────────

RULE_TYPES = ("demand_multiplier", "promo", "supplier_delay", "safety_stock")

# Rule types whose effect is a multiplier on forecast demand. Both go through
# ScenarioEngine; `promo` exists as its own type so the UI (and any later
# reporting) can tell a commercial promotion apart from a generic what-if.
DEMAND_RULE_TYPES = ("demand_multiplier", "promo")

MIN_MULTIPLIER, MAX_MULTIPLIER = 0.01, 10.0
MAX_EXTRA_DAYS = 365
MIN_SERVICE_LEVEL, MAX_SERVICE_LEVEL = 0.50, 0.999

# Fields kept per rule type — anything else the caller sends is dropped so a
# saved scenario never carries junk that the runner would silently ignore.
_RULE_FIELDS: dict[str, tuple[str, ...]] = {
    "demand_multiplier": ("multiplier", "sku", "category", "date_from", "date_to", "label"),
    "promo":             ("multiplier", "sku", "category", "date_from", "date_to", "label"),
    "supplier_delay":    ("extra_days", "supplier", "label"),
    "safety_stock":      ("service_level", "label"),
}


def _as_float(value: Any, field: str) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        raise AppError(
            "scenario_rule_invalid_number",
            f"'{field}' must be a number",
            params={"field": field},
        )


def normalize_rule(raw: Any) -> dict:
    """
    Validate ONE rule and return it reduced to the fields its type uses.

    The API layer validates with Pydantic first; this runs again on rules read
    back from the DB, so a scenario saved by an older/looser client can never
    reach the runner in a shape it cannot interpret.
    """
    if not isinstance(raw, dict):
        raise AppError("scenario_rule_invalid", "Each rule must be an object")

    rule_type = str(raw.get("type") or "").strip()
    if rule_type not in RULE_TYPES:
        raise AppError(
            "scenario_rule_unknown_type",
            f"Unknown scenario rule type '{rule_type}'",
            params={"type": rule_type, "allowed": list(RULE_TYPES)},
        )

    out: dict = {"type": rule_type}
    for field in _RULE_FIELDS[rule_type]:
        if raw.get(field) is not None:
            out[field] = raw[field]

    if rule_type in DEMAND_RULE_TYPES:
        multiplier = _as_float(out.get("multiplier"), "multiplier")
        if not (MIN_MULTIPLIER <= multiplier <= MAX_MULTIPLIER):
            raise AppError(
                "scenario_multiplier_out_of_range",
                f"multiplier must be between {MIN_MULTIPLIER} and {MAX_MULTIPLIER}",
                params={"min": MIN_MULTIPLIER, "max": MAX_MULTIPLIER},
            )
        out["multiplier"] = multiplier
        if out.get("sku") and out.get("category"):
            raise AppError(
                "scenario_rule_sku_and_category",
                "A rule targets either a sku or a category, not both",
            )
        if rule_type == "promo" and not (out.get("date_from") and out.get("date_to")):
            raise AppError(
                "scenario_promo_requires_dates",
                "A promo rule requires date_from and date_to",
            )
        _check_date_order(out.get("date_from"), out.get("date_to"))

    elif rule_type == "supplier_delay":
        extra = _as_float(out.get("extra_days"), "extra_days")
        if not (0 <= extra <= MAX_EXTRA_DAYS):
            raise AppError(
                "scenario_extra_days_out_of_range",
                f"extra_days must be between 0 and {MAX_EXTRA_DAYS}",
                params={"max": MAX_EXTRA_DAYS},
            )
        out["extra_days"] = int(extra)

    elif rule_type == "safety_stock":
        level = _as_float(out.get("service_level"), "service_level")
        if not (MIN_SERVICE_LEVEL <= level <= MAX_SERVICE_LEVEL):
            raise AppError(
                "scenario_service_level_out_of_range",
                f"service_level must be between {MIN_SERVICE_LEVEL} and {MAX_SERVICE_LEVEL}",
                params={"min": MIN_SERVICE_LEVEL, "max": MAX_SERVICE_LEVEL},
            )
        out["service_level"] = level

    return out


def _check_date_order(date_from: Optional[str], date_to: Optional[str]) -> None:
    from datetime import date as _date

    parsed = {}
    for field, value in (("date_from", date_from), ("date_to", date_to)):
        if value is None:
            continue
        try:
            parsed[field] = _date.fromisoformat(str(value)[:10])
        except ValueError:
            raise AppError(
                "scenario_rule_invalid_date",
                f"'{field}' must be an ISO date (YYYY-MM-DD)",
                params={"field": field},
            )
    if "date_from" in parsed and "date_to" in parsed:
        if parsed["date_to"] < parsed["date_from"]:
            raise AppError(
                "scenario_rule_dates_reversed",
                "date_to must not be before date_from",
            )


def normalize_rules(raw_rules: Any) -> list[dict]:
    if raw_rules is None:
        return []
    if not isinstance(raw_rules, list):
        raise AppError("scenario_rules_invalid", "rules must be a list")
    return [normalize_rule(r) for r in raw_rules]


# ── Persistence ───────────────────────────────────────────────────────────────

def _refuse_non_planning(tenant_id: str, session_id: str) -> None:
    """A scenario is planning on a forecast: never on a session that does not
    exist in the tenant (404 `session_not_found`), nor on one that has not
    finished training (no forecast to compare against), a back-test (trained
    on truncated history) or an archived session (409
    `scenario_session_not_usable`, `params.reason`). Refused on save AND on
    run, so a deep link or an API call cannot do what the picker hides. A
    save on a missing id used to store an orphan scenario no screen lists."""
    refuse_unusable_session(
        tenant_id, session_id, code="scenario_session_not_usable",
        message="A scenario is built on a completed, active forecast: not on "
                "an unfinished run, a back-test or an archived session.")


def create_scenario(
    tenant_id: str,
    session_id: str,
    name: str,
    rules: list,
    created_by: Optional[str] = None,
) -> dict:
    clean_name = (name or "").strip()
    if not clean_name:
        raise AppError("scenario_name_required", "A scenario needs a name")
    clean_rules = normalize_rules(rules)
    _refuse_non_planning(tenant_id, session_id)
    row = query_one(
        """INSERT INTO scenarios (tenant_id, session_id, name, rules, created_by)
           VALUES (%s, %s, %s, %s, %s)
           RETURNING *""",
        (tenant_id, session_id, clean_name, _json(clean_rules), created_by),
    )
    return row


def list_scenarios(tenant_id: str, session_id: Optional[str] = None) -> list[dict]:
    if session_id:
        return query(
            """SELECT * FROM scenarios WHERE tenant_id = %s AND session_id = %s
               ORDER BY created_at DESC""",
            (tenant_id, session_id),
        )
    return query(
        "SELECT * FROM scenarios WHERE tenant_id = %s ORDER BY created_at DESC",
        (tenant_id,),
    )


def get_scenario(tenant_id: str, scenario_id: str) -> Optional[dict]:
    return query_one(
        "SELECT * FROM scenarios WHERE tenant_id = %s AND id = %s",
        (tenant_id, scenario_id),
    )


def delete_scenario(tenant_id: str, scenario_id: str) -> bool:
    if not get_scenario(tenant_id, scenario_id):
        return False
    execute(
        "DELETE FROM scenarios WHERE tenant_id = %s AND id = %s",
        (tenant_id, scenario_id),
    )
    return True


# ── Running a scenario ────────────────────────────────────────────────────────

def _series_keys_for(forecasts: dict, skus: set[str]) -> list[str]:
    """Forecast keys (possibly 'sku│store') whose base SKU is in `skus`."""
    from backend.inventory.series import split_key

    return [key for key in forecasts if split_key(str(key))[0] in skus]


def _skus_in_category(stock_rows: list[dict], category: str) -> set[str]:
    wanted = category.strip().lower()
    return {
        r["sku"] for r in stock_rows
        if (r.get("category") or "").strip().lower() == wanted
    }


def _build_demand_rules(rules: list[dict], forecasts: dict, stock_rows: list[dict]) -> list[dict]:
    """
    Translate the demand-side scenario rules into ForecastingCore rule dicts.

    A rule that names a sku/category is expanded into one core rule per matching
    forecast key, because a store-split session keys its series 'sku│store' and
    ScenarioEngine matches the key literally.
    """
    from backend.scenarios import bridge

    core_rules: list[dict] = []
    for rule in rules:
        if rule["type"] not in DEMAND_RULE_TYPES:
            continue
        label = rule.get("label") or rule["type"]
        date_from, date_to = rule.get("date_from"), rule.get("date_to")

        # A rule that reaches nothing used to change nothing in silence: the
        # screen then said "no change" for a product that was simply not in
        # this forecast, or for a category with no product in the inventory
        # (2026-11-03). Say which, instead of answering zeros.
        if rule.get("sku"):
            targets = _series_keys_for(forecasts, {str(rule["sku"])})
            if not targets:
                raise AppError(
                    "scenario_sku_not_in_forecast",
                    f"Product {rule['sku']} is not in this forecast.",
                    status_code=400, params={"sku": str(rule["sku"])},
                )
        elif rule.get("category"):
            targets = _series_keys_for(
                forecasts, _skus_in_category(stock_rows, str(rule["category"]))
            )
            if not targets:
                raise AppError(
                    "scenario_category_empty",
                    f"No product of category {rule['category']} is in this forecast with stock loaded.",
                    status_code=400, params={"category": str(rule["category"])},
                )
        else:
            targets = [None]  # every series

        for key in targets:
            core_rules.append(bridge.build_core_rule(
                series_key=key,
                multiplier=rule["multiplier"],
                date_start=date_from,
                date_end=date_to,
                label=label,
            ))
    return core_rules


def _touched_without_stock(core_rules: list[dict], forecasts: dict, items: list[dict]) -> list[dict]:
    """The products a demand rule reached that the semáforo could not judge
    for lack of stock (SIN_DATOS), sorted by code."""
    from backend.inventory.series import split_key

    if not core_rules:
        return []
    if any(r.get("sku") is None for r in core_rules):
        touched = {split_key(str(k))[0] for k in forecasts}
    else:
        touched = {split_key(str(r["sku"]))[0] for r in core_rules}
    rows = [{"sku": i["sku"], "display_name": i.get("display_name")}
            for i in items if i.get("signal") == "SIN_DATOS" and i["sku"] in touched]
    return sorted(rows, key=lambda r: r["sku"])


def _series_touched(core_rules: list[dict], forecasts: dict) -> int:
    """
    How many forecast series the demand rules actually reach — an untargeted
    rule is ONE core rule that hits every series, so counting core rules would
    under-report it. This is what the UI shows as "N series adjusted".
    """
    touched: set[str] = set()
    for rule in core_rules:
        if rule.get("sku") is None:
            touched |= {str(k) for k in forecasts}
        else:
            touched.add(str(rule["sku"]))
    return len(touched)


def _apply_supply_rules(
    rules: list[dict],
    stock_rows: list[dict],
    learned_lead_times: dict,
    base_service_level: float,
    tenant_id: Optional[str] = None,
) -> tuple[list[dict], dict, float]:
    """
    Supply-side overrides: returns (stock_rows, learned_lead_times,
    service_level) to feed the inventory math with. Inputs are never mutated.

    A supplier delay is added to BOTH the configured lead time on the SKU row
    and the learned-from-receptions average, because `resolve_lead_time` prefers
    whichever it has — the delay must land regardless of which one wins.

    Two things had to be true for the delay to land, and neither was:

    1. **The result has to be believed.** These rows are fed to
       `_compute_inventory_status`, which resolves lead time through
       `stock_defaults_service.resolve_field` — and that honours the row's own
       value ONLY when `lead_time_set_by` says a human set it. The scenario
       wrote the number and never the provenance, so for every SKU whose lead
       time was not configured by hand (the majority) the delayed value was
       discarded and the supplier rule, or the 15-day default, won instead. You
       simulated "my supplier is 21 days late" before high season, the screen
       answered *"this scenario changes no purchasing decision"*, and you did
       not buy ahead.

    2. **It has to be added to the right base.** `row["lead_time_days"]` is the
       RAW column, `NOT NULL DEFAULT 15`. A SKU whose real lead time comes from
       a supplier rule of 45 was delayed to 15+21=36 — shorter than its
       undelayed reality. The base is now the resolved value, the same one the
       semáforo plans on.

    `tenant_id` is what makes (2) possible: without it there is no rule index to
    resolve against and the old raw-column behaviour is kept, so existing
    callers cannot break.
    """
    rows = [dict(r) for r in stock_rows]
    learned = dict(learned_lead_times or {})
    service_level = base_service_level

    rule_index = None
    if tenant_id:
        from backend.inventory import stock_defaults_service as _sd_svc
        rule_index = _sd_svc.build_rule_index(tenant_id)

    def _effective_lead_time(row: dict) -> int:
        """What the semáforo would plan this SKU on, before the delay."""
        if rule_index is not None:
            from backend.inventory import stock_defaults_service as _sd_svc
            value, _source, _scope = _sd_svc.resolve_field(
                "lead_time_days", row, rule_index,
                supplier=(row.get("supplier") or None),
                category=(row.get("category") or None),
            )
            if value is not None:
                return int(value)
        return int(row.get("lead_time_days") or 15)

    for rule in rules:
        if rule["type"] == "supplier_delay":
            extra = int(rule["extra_days"])
            if extra <= 0:
                continue
            # Names compare through `supplier_key` (accents, punctuation,
            # spaces, case), like every other supplier lookup.
            target = supplier_key(rule.get("supplier")) or None
            # A supplier no stock row names delays nothing: the comparison
            # came back identical and read as "a 7-day delay changes nothing".
            if target is not None and not any(
                supplier_key(r.get("supplier")) == target for r in rows
            ):
                raise AppError(
                    "scenario_supplier_unknown",
                    f"No product with stock loaded has supplier {rule.get('supplier')}.",
                    status_code=400, params={"supplier": str(rule.get("supplier"))},
                )
            for row in rows:
                if target is None or supplier_key(row.get("supplier")) == target:
                    current = _effective_lead_time(row)
                    row["lead_time_days"] = min(MAX_EXTRA_DAYS, current + extra)
                    # Without this the number above is written and then ignored.
                    # These rows are in-memory copies that never reach the DB,
                    # so claiming the value is deliberate is exactly right: in a
                    # what-if, the user IS stating the lead time.
                    row["lead_time_set_by"] = SOURCE_USER
            # `learned` is keyed by `supplier_key` (trim, spaces, case, accents).
            for learned_key in list(learned):
                if target is None or learned_key == target:
                    learned[learned_key] = min(
                        float(MAX_EXTRA_DAYS), float(learned[learned_key]) + extra
                    )
        elif rule["type"] == "safety_stock":
            service_level = float(rule["service_level"])
            # A per-SKU service_level on the stock row wins over the argument in
            # the inventory math, so the scenario level has to replace it too —
            # otherwise the rule would silently do nothing for those SKUs.
            for row in rows:
                row["service_level"] = service_level

    return rows, learned, service_level


def _summarize(items: list[dict]) -> dict:
    """Portfolio totals of one semáforo run."""
    total_units = 0.0
    purchase_value = 0.0
    skus_to_order = 0
    for item in items:
        qty = float(item.get("recommended_qty") or 0.0)
        if qty > 0:
            skus_to_order += 1
            total_units += qty
            cost = item.get("unit_cost")
            if cost is not None:
                purchase_value += qty * float(cost)
    return {
        "skus_evaluated":  len(items),
        "skus_to_order":    skus_to_order,
        "total_units_to_order": round(total_units, 2),
        "estimated_purchase_value": round(purchase_value, 2),
        "order_now":  sum(1 for i in items if i.get("signal") == "PEDIR_YA"),
        "order_soon": sum(1 for i in items if i.get("signal") == "PEDIR_PRONTO"),
        "ok":          sum(1 for i in items if i.get("signal") == "OK"),
        "overstock":   sum(1 for i in items if i.get("signal") == "SOBRESTOCK"),
        "no_data":     sum(1 for i in items if i.get("signal") == "SIN_DATOS"),
    }


_DELTA_KEYS = (
    "skus_to_order", "total_units_to_order", "estimated_purchase_value",
    "order_now", "order_soon", "ok", "overstock", "no_data",
)


def _deltas(base: dict, scenario: dict) -> dict:
    out: dict = {}
    for key in _DELTA_KEYS:
        diff = (scenario.get(key) or 0) - (base.get(key) or 0)
        out[key] = round(diff, 2) if isinstance(diff, float) else diff
    return out


def _changed_rows(base_items: list[dict], scenario_items: list[dict], limit: int) -> list[dict]:
    """Per-SKU rows where the scenario changed the quantity or the signal."""
    base_by_sku = {i["sku"]: i for i in base_items}
    rows: list[dict] = []
    for scenario_item in scenario_items:
        sku = scenario_item["sku"]
        base_item = base_by_sku.get(sku, {})
        base_qty = float(base_item.get("recommended_qty") or 0.0)
        scenario_qty = float(scenario_item.get("recommended_qty") or 0.0)
        base_signal = base_item.get("signal")
        scenario_signal = scenario_item.get("signal")
        if abs(scenario_qty - base_qty) < 1e-9 and base_signal == scenario_signal:
            continue
        cost = scenario_item.get("unit_cost")
        rows.append({
            "sku":            sku,
            "display_name":   scenario_item.get("display_name"),
            "supplier":       scenario_item.get("supplier"),
            "category":       scenario_item.get("category"),
            "current_stock":  scenario_item.get("current_stock"),
            "base_signal":     base_signal,
            "scenario_signal": scenario_signal,
            "base_qty":         round(base_qty, 2),
            "scenario_qty":     round(scenario_qty, 2),
            "delta_qty":        round(scenario_qty - base_qty, 2),
            "delta_value": round((scenario_qty - base_qty) * float(cost), 2) if cost is not None else None,
            "base_daily_demand":      base_item.get("daily_demand"),
            "scenario_daily_demand":  scenario_item.get("daily_demand"),
            "base_lead_time_days":      base_item.get("lead_time_days"),
            "scenario_lead_time_days":  scenario_item.get("lead_time_days"),
            "base_coverage_days":      base_item.get("coverage_days"),
            "scenario_coverage_days":  scenario_item.get("coverage_days"),
        })
    rows.sort(key=lambda r: -abs(r["delta_qty"]))
    return rows[:limit]


def _session_period(tenant_id: str, session_id: str) -> str:
    """The planning grain one step of this session's forecast stands for."""
    from backend.sessions import planning_service
    return (planning_service.period_of_session(tenant_id, session_id)
            or planning_service.get_planning(tenant_id).get("period", "daily"))


SERIES_MAX_SKUS = 5
SERIES_MAX_STEPS = 26


def _demand_series(tenant_id: str, session_id: str, period: str, forecasts: dict,
                   scenario_forecasts: dict, core_rules: list[dict], changes: list[dict],
                   base_items: list[dict], scenario_items: list[dict]) -> list[dict]:
    """Per period, what each changed product would sell normally and under the
    scenario, with what the order is judged against (owner's request,
    2026-11-03: see the variance the simulation makes, period by period, and
    why it orders more or why it does not need to).

    The curve is the one the semáforo plans on (`_avg_forecast_curve`, the
    product's best model), so the chart and the quantities cannot disagree.
    Products: the ones a rule names, else the biggest changes, at most five.
    `window` is how many periods the lead time spans: the demand the order has
    to cover before stock can be replenished.
    """
    from backend.inventory import service as inv_svc
    from backend.inventory.series import rollup_by_sku, split_key

    named = []
    for r in core_rules:
        sku = r.get("sku")
        if sku is not None:
            bare = split_key(str(sku))[0]
            if bare not in named:
                named.append(bare)
    order = named or [c["sku"] for c in changes]
    if not order:
        # A rule over everything that changed no order: still show the largest
        # sellers, so "nothing to order" can be explained with a chart.
        order = [i["sku"] for i in sorted(base_items, key=lambda i: -(i.get("daily_demand") or 0))
                 if i.get("has_forecast")]
    base_by = {i["sku"]: i for i in base_items}
    scen_by = {i["sku"]: i for i in scenario_items}
    base_fc = rollup_by_sku(forecasts)
    scen_fc = rollup_by_sku(scenario_forecasts)
    best: dict = {}
    try:
        from backend.db import session_store
        from backend.inventory.service import best_model_by_sku
        res = session_store.get_training_result(tenant_id, session_id) or {}
        best = best_model_by_sku((res.get("metrics") or {}).get("rows") or [])
    except Exception:  # noqa: BLE001 - without it the curve averages the models
        best = {}

    out: list[dict] = []
    for sku in order:
        if len(out) >= SERIES_MAX_SKUS:
            break
        if sku not in base_fc or sku not in scen_fc:
            continue
        b_curve = inv_svc._avg_forecast_curve(base_fc[sku], SERIES_MAX_STEPS, best.get(sku))
        s_curve = inv_svc._avg_forecast_curve(scen_fc[sku], SERIES_MAX_STEPS, best.get(sku))
        if not b_curve:
            continue
        s_by_step = {p["step"]: p["value"] for p in s_curve}
        b_item, s_item = base_by.get(sku) or {}, scen_by.get(sku) or {}
        lead = b_item.get("lead_time_days") or 0
        out.append({
            "sku": sku,
            "display_name": b_item.get("display_name"),
            "points": [{"date": p["date"], "base": round(p["value"], 2),
                        "scenario": round(s_by_step.get(p["step"], p["value"]), 2)} for p in b_curve],
            "window": inv_svc._steps_for_lead_time(lead, period) if lead else 1,
            "lead_time_days": lead,
            "scenario_lead_time_days": s_item.get("lead_time_days"),
            "current_stock": b_item.get("current_stock"),
            "incoming_qty": b_item.get("incoming_qty") or 0,
            "base_qty": b_item.get("recommended_qty") or 0,
            "scenario_qty": s_item.get("recommended_qty") or 0,
            "base_signal": b_item.get("signal"),
            "scenario_signal": s_item.get("signal"),
        })
    return out


def run_scenario(
    tenant_id: str,
    session_id: str,
    rules: list,
    *,
    period: Optional[str] = None,
    service_level: float = 0.95,
    top_changes: int = 50,
    scenario_id: Optional[str] = None,
    name: Optional[str] = None,
) -> dict:
    """
    BASE vs SCENARIO comparison for one session. Nothing is persisted.

    The base run and the scenario run share the SAME loaded forecast/stock/
    lead-time inputs, so any difference in the output is caused by the rules
    and nothing else (no re-query in between, no ordering drift).
    """
    from backend.db import session_store
    from backend.inventory import service as inv_svc
    from backend.scenarios import bridge

    clean_rules = normalize_rules(rules)
    _refuse_non_planning(tenant_id, session_id)

    # The grain the semáforo reads the forecast in must be the grain the
    # forecast WAS made in: one step of a weekly run is a week of demand. The
    # endpoints never passed it, so a weekly or monthly run had each step read
    # as one DAY and the base of the comparison came out 7x / 30x the real
    # need (owner's ×3 test, 2026-11-03: 36,466 units on a weekly run whose
    # panel said 2,534). The run's own granularity decides; a run that
    # predates the column falls back to the company's planning period.
    if period is None:
        period = _session_period(tenant_id, session_id)

    forecasts = session_store.get_forecasts(tenant_id, session_id) or {}
    stock_rows = inv_svc.list_stock(tenant_id)
    learned_lead_times = inv_svc.get_learned_lead_times(tenant_id)

    # `_compute_inventory_status` is the ONLY entry point of the semáforo that
    # accepts preloaded inputs, which is exactly what a what-if needs: same
    # math, different inputs. Reimplementing any of it here would fork the
    # business rules.
    base_items = inv_svc._compute_inventory_status(
        tenant_id, session_id, service_level,
        forecasts=forecasts,
        stock_rows=stock_rows,
        learned_lead_times=learned_lead_times,
        period=period,
    )

    core_rules = _build_demand_rules(clean_rules, forecasts, stock_rows)
    series_adjusted = _series_touched(core_rules, forecasts)
    scenario_forecasts = bridge.apply_rules_to_forecasts(forecasts, core_rules)
    scenario_rows, scenario_learned, scenario_service_level = _apply_supply_rules(
        clean_rules, stock_rows, learned_lead_times, service_level, tenant_id,
    )

    scenario_items = inv_svc._compute_inventory_status(
        tenant_id, session_id, scenario_service_level,
        forecasts=scenario_forecasts,
        stock_rows=scenario_rows,
        learned_lead_times=scenario_learned,
        period=period,
    )

    base_summary = _summarize(base_items)
    scenario_summary = _summarize(scenario_items)
    without_stock = _touched_without_stock(core_rules, forecasts, scenario_items)
    changes = _changed_rows(base_items, scenario_items, top_changes)
    try:
        series = _demand_series(tenant_id, session_id, period, forecasts, scenario_forecasts,
                                core_rules, changes,
                                base_items, scenario_items)
    except Exception:  # noqa: BLE001 - the chart is an explanation, never a reason to fail the run
        log.exception("scenario: demand series failed for session=%s", session_id)
        series = []

    return {
        "scenario_id": scenario_id,
        "name":         name,
        "session_id":   session_id,
        "rules":        clean_rules,
        "base":         base_summary,
        "scenario":     scenario_summary,
        "delta":        _deltas(base_summary, scenario_summary),
        "changes":      changes,
        # The grain this comparison was read at, and the unit its per-period
        # figures are in: `base_daily_demand` / `*_coverage_days` in
        # `changes` are per WEEK on a weekly run (legacy names), and the
        # screen labelled them "Demanda diaria" whatever the grain (O11).
        "period":        period,
        "coverage_unit": inv_svc._coverage_unit(period),
        # Per period, normal vs scenario demand of the products that changed.
        "series":       series,
        # Products the rules reached whose stock is not loaded: their forecast
        # DID change, but without knowing what is on hand no order can be
        # computed, so they never show in `changes`. Listed so the screen says
        # why instead of showing zeros.
        "without_stock": without_stock[:top_changes],
        "without_stock_count": len(without_stock),
        "applied": {
            "demand_rules":   sum(1 for r in clean_rules if r["type"] in DEMAND_RULE_TYPES),
            "series_adjusted": series_adjusted,
            "service_level":  scenario_service_level,
        },
    }


def run_saved_scenario(tenant_id: str, session_id: str, scenario_id: str, **kwargs) -> dict:
    scenario = get_scenario(tenant_id, scenario_id)
    if not scenario:
        raise AppError("scenario_not_found", "Scenario not found", status_code=404)
    if scenario["session_id"] != session_id:
        raise AppError(
            "scenario_session_mismatch",
            "This scenario belongs to a different session",
            status_code=404,
            params={"session_id": scenario["session_id"]},
        )
    return run_scenario(
        tenant_id, session_id, scenario.get("rules") or [],
        scenario_id=scenario_id, name=scenario.get("name"), **kwargs,
    )
