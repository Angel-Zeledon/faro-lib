"""S&OP forecast consensus: the ledger behind `/consensus/*` and
`/sessions/{id}/consensus/*` (originally ported from the Rust API, retired 2026-11-30).

Each function (sales, finance, operations) submits an adjustment, in basis
points, to the statistical forecast of a SKU for a period, with a reason. Every
revision stays (who, when, why). A tenant rule turns the current submissions
into one consensus percentage per SKU and period (`arithmetic`), a person with
the authority approves the frozen result, and ONLY an approved version reaches
planning: `inventory/forecast_adjustment_service.py` reads it where it decides
purchase demand. Nothing here retrains or touches the engine's output.

Every route needs company-wide access (a consensus moves every warehouse's
purchase demand) and a signed-in person (the tag is internal: no API key).
"""
from __future__ import annotations

import bisect
import logging
from datetime import date, timezone
from typing import Any, Optional

from backend.activity.events import record_event
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser
from backend.consensus import arithmetic as math_
from backend.consensus.arithmetic import FUNCTIONS
from backend.db.connection import _json, execute, query, query_one, transaction
from backend.errors import AppError
from backend.sessions import service as session_svc

log = logging.getLogger(__name__)

# The list a function chooses from. Stable codes: the frontend renders the
# label. The first nine are the forecast-adjustment reasons.
REASONS = ("promotion", "price_change", "new_customer", "lost_customer", "seasonality", "supply_issue",
           "market_news", "data_error", "budget_target", "capacity_constraint", "other")
MAX_NOTE_LENGTH = 300
MAX_SPAN_DAYS = 400
# The widest a submission or a company's caps may go: demand cannot fall below
# zero nor claim a tenfold jump. A company's admin sets its own caps inside it.
MIN_BP = -10_000
MAX_BP = 100_000
# The caps a company starts from: +/-50% (supply-chain audit 2026-12-13). A
# +200% "override" agreed in a meeting is the bullwhip's favourite door; a
# company that needs more widens its own caps, up to MIN_BP..MAX_BP.
DEFAULT_CAP_DOWN_BP = -5_000
DEFAULT_CAP_UP_BP = 5_000
# Current submissions one forecast may hold, lines one version may freeze, and
# versions one company keeps.
MAX_CURRENT_SUBMISSIONS = 20_000
MAX_LINES = 50_000
MAX_VERSIONS = 1000
MAX_NAME_LENGTH = 120
MAX_COMMENT_LENGTH = 1000
MIN_DECISION_COMMENT = 3
STATUSES = ("proposed", "approved", "rejected", "withdrawn", "superseded")

NAME_SQL = "COALESCE(NULLIF(u.full_name, ''), split_part(u.email, '@', 1))"


def err(code: str, message: str, status: int, params: Optional[dict] = None) -> AppError:
    return AppError(code, message, status_code=status, params=params or {})


def pct_label(bp: int) -> str:
    """"+15.00%" from basis points."""
    return f"{bp / 100.0:+.2f}%"


def lock(conn: Any, tenant_id: str) -> None:
    """Serialise every write of one tenant's consensus ledger, so two approvals
    can never both leave a version published and the ceilings cannot be overrun
    by parallel writes."""
    execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"consensus:{tenant_id}",), conn=conn)


def caller_guard(user: CurrentUser) -> None:
    """Always company-wide."""
    wscope.require_company_wide(user)


# -- Settings -----------------------------------------------------------------

def _config(row: dict) -> dict:
    return {
        "rule": row["rule"], "priority": list(row["priority"]),
        "weights": {"sales": row["weight_sales"], "finance": row["weight_finance"],
                    "operations": row["weight_operations"]},
        "cap_down_bp": row["cap_down_bp"], "cap_up_bp": row["cap_up_bp"],
    }


def rule_json(c: dict) -> dict:
    """The rule as it is frozen into a version and shown on screen."""
    return {"rule": c["rule"], "priority": list(c["priority"]),
            "weights": {f: c["weights"][f] for f in FUNCTIONS},
            "cap_down_bp": c["cap_down_bp"], "cap_up_bp": c["cap_up_bp"]}


def load_settings(tenant_id: str) -> Optional[dict]:
    row = query_one(
        """SELECT rule, priority, weight_sales, weight_finance, weight_operations, cap_down_bp, cap_up_bp,
                  updated_by, updated_at
             FROM consensus_settings WHERE tenant_id = %s""", (tenant_id,))
    if row is None:
        return None
    prio = row["priority"]
    if (row["rule"] not in ("priority", "weighted") or not isinstance(prio, list) or len(prio) != 3
            or any(p not in FUNCTIONS for p in prio)):
        log.error("consensus_settings of %s holds an unreadable rule", tenant_id)
        raise AppError("internal_error", "An unexpected error occurred.", status_code=500)
    return {"config": _config(row), "updated_by": row["updated_by"], "updated_at": row["updated_at"]}


def not_configured() -> AppError:
    return err("consensus_rule_not_configured", "Choose how the consensus is decided before proposing one", 409)


def approvers(tenant_id: str) -> list[str]:
    """Active admins, plus analysts flagged as purchase-order approvers: the same
    people who decide on a demand plan."""
    rows = query(
        """SELECT id FROM users
            WHERE tenant_id = %s AND status = 'active'
              AND (role = 'admin' OR (role = 'analyst' AND can_approve_po))
            ORDER BY full_name NULLS LAST, email""", (tenant_id,))
    return [r["id"] for r in rows]


def members_json(tenant_id: str) -> dict:
    """Who speaks for which function: `{function: [{user_id, name}]}`."""
    rows = query(
        f"""SELECT m.function, m.user_id, {NAME_SQL} AS name
              FROM consensus_members m LEFT JOIN users u ON u.id = m.user_id AND u.tenant_id = m.tenant_id
             WHERE m.tenant_id = %s ORDER BY name, m.user_id""", (tenant_id,))
    out: dict[str, list] = {f: [] for f in FUNCTIONS}
    for r in rows:
        if r["function"] in out:
            out[r["function"]].append({"user_id": r["user_id"], "name": r["name"]})
    return out


def my_functions(user: CurrentUser) -> list[str]:
    rows = query("SELECT function FROM consensus_members WHERE tenant_id = %s AND user_id = %s",
                 (user.tenant_id, user.user_id))
    return sorted((r["function"] for r in rows), key=lambda f: FUNCTIONS.index(f) if f in FUNCTIONS else 9)


def submit_rights(user: CurrentUser, mine: list[str]) -> dict:
    """Who may submit for which function: members of it, and an administrator for any."""
    return {f: user.role == "admin" or f in mine for f in FUNCTIONS}


def settings_response(user: CurrentUser) -> dict:
    settings = load_settings(user.tenant_id)
    mine = my_functions(user)
    people = approvers(user.tenant_id)
    if settings is not None:
        rule = rule_json(settings["config"])
        updated: Any = {"by": settings["updated_by"], "at": settings["updated_at"].astimezone(timezone.utc).isoformat()}
    else:
        # Shown as a starting point in the form; `configured: false` says nobody chose it.
        rule = rule_json({"rule": "priority", "priority": list(FUNCTIONS),
                          "weights": {f: 1 for f in FUNCTIONS},
                          "cap_down_bp": DEFAULT_CAP_DOWN_BP, "cap_up_bp": DEFAULT_CAP_UP_BP})
        updated = None
    candidates: Any = None
    if user.role == "admin":
        rows = query(
            f"""SELECT u.id, {NAME_SQL} AS name, u.role FROM users u
                 WHERE u.tenant_id = %s AND u.status = 'active' AND u.role IN ('admin', 'analyst')
                 ORDER BY name, u.id""", (user.tenant_id,))
        candidates = [{"user_id": r["id"], "name": r["name"], "role": r["role"]} for r in rows]
    return {
        "configured": settings is not None, "settings": rule, "updated": updated,
        "functions": list(FUNCTIONS), "reasons": list(REASONS),
        "members": members_json(user.tenant_id), "my_functions": mine,
        "can_submit": submit_rights(user, mine), "can_approve": user.user_id in people,
        "approver_count": len(people), "candidates": candidates,
    }


def save_settings(user: CurrentUser, *, rule: str, priority_raw: list, weights: dict,
                  cap_down: int, cap_up: int, members: Optional[list[tuple[str, str]]]) -> dict:
    """Validate and store the rule (and, when given, who speaks for which function)."""
    if rule not in ("priority", "weighted"):
        raise err("consensus_rule_invalid", "Choose priority or weighted", 422, {"rule": rule})
    names = [v if isinstance(v, str) else "" for v in priority_raw]
    if not (len(names) == 3 and len(set(names)) == 3 and all(n in FUNCTIONS for n in names)):
        raise err("consensus_priority_invalid",
                  "List sales, finance and operations once each, in order of priority", 422,
                  {"priority": names})
    if rule == "weighted" and sum(weights.values()) == 0:
        raise err("consensus_weights_invalid", "At least one function needs a weight above zero", 422)
    if members is not None:
        ids = [m[1] for m in members]
        found = query(
            """SELECT id FROM users WHERE tenant_id = %s AND id = ANY(%s) AND status = 'active'
                  AND role IN ('admin', 'analyst')""", (user.tenant_id, ids))
        known = {r["id"] for r in found}
        for fn, uid in members:
            if uid not in known:
                raise err("consensus_member_invalid",
                          "Only an active administrator or analyst of this company can speak for a function",
                          422, {"user_id": uid, "function": fn})
    with transaction() as conn:
        lock(conn, user.tenant_id)
        execute(
            """INSERT INTO consensus_settings
                   (tenant_id, rule, priority, weight_sales, weight_finance, weight_operations,
                    cap_down_bp, cap_up_bp, updated_by, updated_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, NOW())
               ON CONFLICT (tenant_id) DO UPDATE SET
                   rule = EXCLUDED.rule, priority = EXCLUDED.priority,
                   weight_sales = EXCLUDED.weight_sales, weight_finance = EXCLUDED.weight_finance,
                   weight_operations = EXCLUDED.weight_operations, cap_down_bp = EXCLUDED.cap_down_bp,
                   cap_up_bp = EXCLUDED.cap_up_bp, updated_by = EXCLUDED.updated_by, updated_at = NOW()""",
            (user.tenant_id, rule, _json(names), weights["sales"], weights["finance"], weights["operations"],
             cap_down, cap_up, user.user_id), conn=conn)
        if members is not None:
            execute("DELETE FROM consensus_members WHERE tenant_id = %s", (user.tenant_id,), conn=conn)
            done: set[tuple[str, str]] = set()
            for fn, uid in members:
                if (fn, uid) in done:
                    continue
                done.add((fn, uid))
                execute("INSERT INTO consensus_members (tenant_id, function, user_id, assigned_by) "
                        "VALUES (%s, %s, %s, %s)", (user.tenant_id, fn, uid, user.user_id), conn=conn)
    record_event(user.tenant_id, user.user_id, "consensus.rule_changed", details={"rule": rule})
    return settings_response(user)


# -- Sessions -----------------------------------------------------------------

def get_session(tenant_id: str, session_id: str) -> dict:
    s = session_svc.get_session(tenant_id, session_id)
    if s is None:
        raise AppError("session_not_found", "Session not found", status_code=404)
    return s


def usable_session(tenant_id: str, session_id: str) -> dict:
    """A completed, active, real (not back-test) forecast: the only kind a
    consensus is built on."""
    s = get_session(tenant_id, session_id)
    status = s.get("status") or ""
    if status != "COMPLETED":
        raise err("session_still_training", f"Session must be COMPLETED. Current: {status}", 409,
                  {"status": status})
    reason = None
    if s.get("archived_at") is not None:
        reason = "archived"
    elif s.get("is_backtest"):
        reason = "backtest"
    if reason:
        raise err("consensus_session_not_usable", "A consensus is built on a completed, active forecast",
                  409, {"reason": reason})
    return s


# -- Submissions --------------------------------------------------------------

_SUBMISSION_COLS = """a.id, a.session_id, a.sku, a.function, a.start_date, a.end_date, a.pct_bp,
    a.reason_code, a.reason_note, a.revision, a.created_by, a.created_at, a.superseded_by, a.superseded_at"""


def submission_sql(extra_where: str, tail: str) -> str:
    return (f"SELECT {_SUBMISSION_COLS}, {NAME_SQL} AS created_by_name FROM consensus_submissions a "
            f"LEFT JOIN users u ON u.id = a.created_by AND u.tenant_id = a.tenant_id "
            f"WHERE a.tenant_id = %s AND a.session_id = %s {extra_where} {tail}")


def list_submissions(user: CurrentUser, session_id: str, *, sku: Optional[str], function: Optional[str],
                     include_superseded: bool, limit: int, offset: int) -> dict:
    get_session(user.tenant_id, session_id)
    clauses = ""
    params: list[Any] = [user.tenant_id, session_id]
    if sku:
        clauses += " AND a.sku = %s"
        params.append(sku)
    if function:
        clauses += " AND a.function = %s"
        params.append(function)
    if not include_superseded:
        clauses += " AND a.superseded_by IS NULL"
    rows = query(submission_sql(clauses, f"ORDER BY a.sku, a.start_date, a.function, a.created_at "
                                         f"LIMIT {int(limit)} OFFSET {int(offset)}"), tuple(params))
    total = query_one("SELECT COUNT(*) AS n FROM consensus_submissions a "
                      f"WHERE a.tenant_id = %s AND a.session_id = %s {clauses}", tuple(params))["n"]
    mine = my_functions(user)
    return {"functions": list(FUNCTIONS), "reasons": list(REASONS), "items": rows, "total": total,
            "limit": limit, "offset": offset, "my_functions": mine, "can_submit": submit_rights(user, mine)}


def _as_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        raise err("date_invalid_iso", f"{field} must be an ISO date (YYYY-MM-DD)", 422, {"field": field})


def _dates_invalid(message: str, start: date, end: date) -> AppError:
    return err("consensus_dates_invalid", message, 422,
               {"start_date": start.isoformat(), "end_date": end.isoformat()})


def sku_in_forecast(tenant_id: str, session_id: str, sku: str) -> bool:
    """Does any series of the forecast belong to this SKU? (A series key is `sku`
    or `sku|store`.) A typo must be refused, not become a consensus that moves nothing."""
    row = query_one(
        """SELECT EXISTS (
               SELECT 1 FROM session_results r,
                    jsonb_object_keys(CASE WHEN jsonb_typeof(r.forecasts) = 'object'
                                           THEN r.forecasts ELSE '{}'::jsonb END) k
                WHERE r.session_id = %s AND r.tenant_id = %s AND split_part(k, '│', 1) = %s) AS found""",
        (session_id, tenant_id, sku))
    return bool(row["found"])


def create_submission(user: CurrentUser, session_id: str, *, sku: str, function: str, start_date: str,
                      end_date: str, pct_bp: int, reason_code: str, reason_note: Optional[str]) -> dict:
    sku = sku.strip()
    if not sku:
        raise err("consensus_sku_required", "Choose a product to adjust", 422)
    if function not in FUNCTIONS:
        raise err("consensus_function_invalid", "Choose sales, finance or operations", 422,
                  {"function": function})
    if reason_code not in REASONS:
        raise err("consensus_reason_invalid", "Choose a reason from the list", 422, {"reason": reason_code})
    note = (reason_note or "").strip()[:MAX_NOTE_LENGTH] or None
    if reason_code == "other" and note is None:
        raise err("consensus_note_required", "Say what the reason is when you choose 'other'", 422)
    start = _as_date(start_date, "start_date")
    end = _as_date(end_date, "end_date")
    if end < start:
        raise _dates_invalid("The end date is before the start", start, end)
    if (end - start).days > MAX_SPAN_DAYS:
        raise _dates_invalid("That period is too long to adjust", start, end)
    if not (MIN_BP <= pct_bp <= MAX_BP):
        raise err("consensus_out_of_range",
                  "That change would take demand below zero or past ten times the forecast", 422,
                  {"pct_bp": pct_bp})
    usable_session(user.tenant_id, session_id)
    # Who may speak for a function: its members, and an administrator for any.
    if user.role != "admin" and function not in my_functions(user):
        raise err("consensus_not_member", "You do not speak for that function", 403, {"function": function})
    if not sku_in_forecast(user.tenant_id, session_id, sku):
        raise err("consensus_sku_unknown", "This forecast has no product with that code", 404, {"sku": sku})

    with transaction() as conn:
        lock(conn, user.tenant_id)
        current = query_one(
            "SELECT COUNT(*) AS n FROM consensus_submissions "
            "WHERE tenant_id = %s AND session_id = %s AND superseded_by IS NULL",
            (user.tenant_id, session_id), conn=conn)["n"]
        clashes = query(
            """SELECT id, start_date, end_date FROM consensus_submissions
                WHERE tenant_id = %s AND session_id = %s AND sku = %s AND function = %s
                  AND superseded_by IS NULL AND start_date <= %s AND end_date >= %s""",
            (user.tenant_id, session_id, sku, function, end, start), conn=conn)
        replaces: Optional[str] = None
        for c in clashes:
            if c["start_date"] == start and c["end_date"] == end:
                replaces = c["id"]
            else:
                # Replacing part of a period would silently drop the rest of it.
                raise err("consensus_overlap",
                          "That period overlaps one this function already submitted for the product; "
                          "revise that exact period instead", 409,
                          {"sku": sku, "function": function, "submission_id": c["id"],
                           "start_date": c["start_date"].isoformat(), "end_date": c["end_date"].isoformat()})
        if replaces is None and current >= MAX_CURRENT_SUBMISSIONS:
            raise err("consensus_limit", "This forecast already holds the maximum number of adjustments",
                      409, {"max": MAX_CURRENT_SUBMISSIONS})
        revision = query_one(
            """SELECT COALESCE(MAX(revision), 0) + 1 AS r FROM consensus_submissions
                WHERE tenant_id = %s AND session_id = %s AND sku = %s AND function = %s
                  AND start_date = %s AND end_date = %s""",
            (user.tenant_id, session_id, sku, function, start, end), conn=conn)["r"]
        new_id = query_one(
            """INSERT INTO consensus_submissions
                   (tenant_id, session_id, sku, function, start_date, end_date, pct_bp, reason_code, reason_note,
                    revision, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user.tenant_id, session_id, sku, function, start, end, pct_bp, reason_code, note, revision,
             user.user_id), conn=conn)["id"]
        if replaces is not None:
            execute("UPDATE consensus_submissions SET superseded_by = %s, superseded_at = NOW() "
                    "WHERE id = %s AND tenant_id = %s", (new_id, replaces, user.tenant_id), conn=conn)

    row = query_one(submission_sql("AND a.id = %s", ""), (user.tenant_id, session_id, new_id))
    record_event(user.tenant_id, user.user_id, "consensus.adjustment_submitted", resource=new_id,
                 details={"sku": sku, "function": function, "adjustment": pct_label(pct_bp),
                          "adjustment_reason": reason_code})
    return row


# -- Consensus lines ----------------------------------------------------------

def _submissions_for_math(rows: list[dict]) -> list[dict]:
    return [{"id": r["id"], "sku": r["sku"], "function": r["function"], "start": r["start_date"].toordinal(),
             "end": r["end_date"].toordinal(), "pct_bp": r["pct_bp"]} for r in rows]


_CURRENT_SQL = """SELECT id, sku, function, start_date, end_date, pct_bp FROM consensus_submissions
                   WHERE tenant_id = %s AND session_id = %s AND superseded_by IS NULL
                   ORDER BY sku, start_date, function"""


def compute(config: dict, subs: list[dict]) -> list[dict]:
    try:
        return math_.consensus_lines(config, subs)
    except math_.InconsistentSubmissions as e:
        raise err("consensus_inconsistent", "Two current adjustments of one function overlap on a product",
                  409, {"sku": e.sku})


def line_json(l: dict) -> dict:
    return {
        "sku": l["sku"],
        "start_date": date.fromordinal(l["start"]).isoformat(),
        "end_date": date.fromordinal(l["end"]).isoformat(),
        "pct_bp": l["pct_bp"], "source": l["source"],
        "inputs": [{"function": i["function"], "pct_bp": i["pct_bp"], "submission_id": i["submission_id"],
                    "capped": i["capped"]} for i in l["inputs"]],
    }


def _page(lines: list[dict], sku: Optional[str], offset: int, limit: int) -> dict:
    filtered = [l for l in lines if sku is None or l.get("sku") == sku]
    return {"items": filtered[offset:offset + limit], "total": len(filtered), "offset": offset, "limit": limit}


def preview(user: CurrentUser, session_id: str, *, sku: Optional[str], limit: int, offset: int) -> dict:
    get_session(user.tenant_id, session_id)
    settings = load_settings(user.tenant_id)
    if settings is None:
        raise not_configured()
    subs = _submissions_for_math(query(_CURRENT_SQL, (user.tenant_id, session_id)))
    lines = [line_json(l) for l in compute(settings["config"], subs)]
    return {"rule": rule_json(settings["config"]), "n_submissions": len(subs),
            "sku_count": len({s["sku"] for s in subs}), "line_count": len(lines),
            "lines": _page(lines, sku, offset, limit)}


# -- Versions -----------------------------------------------------------------

_VERSION_COLS = """v.id, v.session_id, v.name, v.note, v.rule, v.line_count, v.sku_count, v.status,
    v.created_by, v.created_at, v.decided_by, v.decided_at, v.decision_comment, v.self_approved"""


def version_sql(where_clause: str, tail: str) -> str:
    return (f"SELECT {_VERSION_COLS}, {NAME_SQL} AS created_by_name, d.name_ AS decided_by_name, "
            f"s.name AS session_name FROM consensus_versions v "
            f"LEFT JOIN users u ON u.id = v.created_by AND u.tenant_id = v.tenant_id "
            f"LEFT JOIN (SELECT id, tenant_id, COALESCE(NULLIF(full_name, ''), split_part(email, '@', 1)) "
            f"AS name_ FROM users) d ON d.id = v.decided_by AND d.tenant_id = v.tenant_id "
            f"LEFT JOIN sessions s ON s.id = v.session_id AND s.tenant_id = v.tenant_id "
            f"WHERE v.tenant_id = %s {where_clause} {tail}")


def version_not_found() -> AppError:
    return err("consensus_version_not_found", "Consensus version not found", 404)


def _insert_event(conn: Any, tenant_id: str, version_id: str, from_status: Optional[str], to_status: str,
                  actor_id: str, comment: Optional[str], details: dict) -> None:
    execute(
        """INSERT INTO consensus_version_events (tenant_id, version_id, from_status, to_status, actor_id,
                                                 comment, details)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (tenant_id, version_id, from_status, to_status, actor_id, comment, _json(details)), conn=conn)


def propose(user: CurrentUser, session_id: str, *, name: str, note: Optional[str]) -> dict:
    name = name.strip()
    if not name:
        raise err("consensus_name_required", "Give the version a name", 422)
    note = (note or "").strip() or None
    usable_session(user.tenant_id, session_id)
    settings = load_settings(user.tenant_id)
    if settings is None:
        raise not_configured()
    with transaction() as conn:
        lock(conn, user.tenant_id)
        subs = _submissions_for_math(query(_CURRENT_SQL, (user.tenant_id, session_id), conn=conn))
        lines = compute(settings["config"], subs)
        if not lines:
            raise err("consensus_nothing_to_propose",
                      "No function has submitted an adjustment that counts under the current rule", 409)
        if len(lines) > MAX_LINES:
            raise err("consensus_too_large", "This consensus has too many lines to freeze as one version",
                      409, {"lines": len(lines), "max": MAX_LINES})
        versions = query_one("SELECT COUNT(*) AS n FROM consensus_versions WHERE tenant_id = %s",
                             (user.tenant_id,), conn=conn)["n"]
        if versions >= MAX_VERSIONS:
            raise err("consensus_version_limit",
                      "This company already keeps the maximum number of consensus versions", 409,
                      {"max": MAX_VERSIONS})
        skus = {l["sku"] for l in lines}
        vid = query_one(
            """INSERT INTO consensus_versions
                   (tenant_id, session_id, name, note, rule, lines, line_count, sku_count, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (user.tenant_id, session_id, name, note, _json(rule_json(settings["config"])),
             _json([line_json(l) for l in lines]), len(lines), len(skus), user.user_id), conn=conn)["id"]
        _insert_event(conn, user.tenant_id, vid, None, "proposed", user.user_id, note, {})
    record_event(user.tenant_id, user.user_id, "consensus.version_proposed", resource=vid,
                 details={"plan_name": name, "skus": len(skus), "lines": len(lines)})
    return version_detail(user, vid, None, 0, 100)


def list_versions(user: CurrentUser, session_id: Optional[str]) -> dict:
    if session_id:
        rows = query(version_sql("AND v.session_id = %s", "ORDER BY v.created_at DESC LIMIT 200"),
                     (user.tenant_id, session_id))
    else:
        rows = query(version_sql("", "ORDER BY v.created_at DESC LIMIT 200"), (user.tenant_id,))
    people = approvers(user.tenant_id)
    return {"items": rows, "statuses": list(STATUSES), "approver_count": len(people),
            "can_approve": user.user_id in people, "max_versions": MAX_VERSIONS}


def _revised_count(tenant_id: str, lines: list[dict], conn: Any = None) -> int:
    ids = [i["submission_id"] for l in lines for i in (l.get("inputs") or []) if i.get("submission_id")]
    return query_one(
        "SELECT COUNT(*) AS n FROM consensus_submissions "
        "WHERE tenant_id = %s AND id = ANY(%s) AND superseded_by IS NOT NULL",
        (tenant_id, ids), conn=conn)["n"]


def version_detail(user: CurrentUser, version_id: str, sku: Optional[str], offset: int, limit: int) -> dict:
    """The version, a page of its lines, its events, and what the approver must
    know: has an input been revised since, and has every period already passed."""
    out = query_one(version_sql("AND v.id = %s", ""), (user.tenant_id, version_id))
    if out is None:
        raise version_not_found()
    lines = query_one("SELECT lines FROM consensus_versions WHERE id = %s AND tenant_id = %s",
                      (version_id, user.tenant_id))["lines"] or []
    revised = _revised_count(user.tenant_id, lines)
    now = date.today().isoformat()
    expired = all((l.get("end_date") or "") < now for l in lines)
    out["lines"] = _page(lines, sku, offset, limit)
    out["revised_inputs"] = revised
    out["expired"] = expired
    out["events"] = query(
        f"""SELECT e.id, e.from_status, e.to_status, e.actor_id, e.comment, e.details, e.created_at,
                   {NAME_SQL} AS actor_name
              FROM consensus_version_events e LEFT JOIN users u ON u.id = e.actor_id AND u.tenant_id = e.tenant_id
             WHERE e.tenant_id = %s AND e.version_id = %s ORDER BY e.id""", (user.tenant_id, version_id))
    people = approvers(user.tenant_id)
    out["approver_count"] = len(people)
    out["can_approve"] = user.user_id in people
    return out


def decide(user: CurrentUser, version_id: str, decision: str, comment: Optional[str]) -> dict:
    comment = (comment or "").strip() or None
    from_status, to_status = {"approve": ("proposed", "approved"), "reject": ("proposed", "rejected"),
                              "withdraw": ("approved", "withdrawn")}[decision]
    if decision != "approve" and len(comment or "") < MIN_DECISION_COMMENT:
        raise err("consensus_reason_required", "Say why", 422, {"min": MIN_DECISION_COMMENT})
    people = approvers(user.tenant_id)
    if user.user_id not in people:
        raise err("consensus_not_approver",
                  "Only an administrator or a flagged approver can decide on a consensus", 403)
    self_approved = False
    superseded = 0
    with transaction() as conn:
        lock(conn, user.tenant_id)
        current = query_one(
            """SELECT status, session_id, created_by, name, lines FROM consensus_versions
                WHERE id = %s AND tenant_id = %s FOR UPDATE""", (version_id, user.tenant_id), conn=conn)
        if current is None:
            raise version_not_found()
        if current["status"] != from_status:
            raise err("consensus_transition_invalid", "This version cannot move to that status from where it is",
                      409, {"from": current["status"], "to": to_status})
        name = current["name"]
        if decision == "approve":
            if current["created_by"] == user.user_id:
                if len(people) > 1:
                    raise err("consensus_self_approval",
                              "Somebody other than the person who proposed it must approve it", 403,
                              {"approvers": len(people)})
                self_approved = True  # the only approver there is; recorded as such
            lines = current["lines"] or []
            revised = _revised_count(user.tenant_id, lines, conn=conn)
            if revised > 0:
                # A function changed its number after this was proposed: publishing
                # it would publish a figure that function has since withdrawn.
                raise err("consensus_version_stale",
                          "A function has revised its adjustment since this was proposed; propose it again",
                          409, {"revised": revised})
            now = date.today().isoformat()
            if all((l.get("end_date") or "") < now for l in lines):
                raise err("consensus_version_expired", "Every period of this consensus has already passed", 409)
            usable_session(user.tenant_id, current["session_id"])
            # One published consensus per forecast: the one it replaces stays, marked.
            older = query(
                "SELECT id FROM consensus_versions WHERE tenant_id = %s AND session_id = %s "
                "AND status = 'approved' AND id <> %s", (user.tenant_id, current["session_id"], version_id),
                conn=conn)
            for o in older:
                execute("UPDATE consensus_versions SET status = 'superseded' WHERE id = %s AND tenant_id = %s",
                        (o["id"], user.tenant_id), conn=conn)
                _insert_event(conn, user.tenant_id, o["id"], "approved", "superseded", user.user_id, None,
                              {"superseded_by": version_id})
                superseded += 1
        changed = query(
            """UPDATE consensus_versions SET status = %s, decided_by = %s, decided_at = NOW(),
                      decision_comment = %s, self_approved = %s
                WHERE id = %s AND tenant_id = %s AND status = %s RETURNING id""",
            (to_status, user.user_id, comment, self_approved, version_id, user.tenant_id, from_status),
            conn=conn)
        if len(changed) != 1:
            raise err("consensus_transition_invalid", "This version cannot move to that status from where it is",
                      409, {"from": current["status"], "to": to_status})
        _insert_event(conn, user.tenant_id, version_id, from_status, to_status, user.user_id, comment,
                      {"self_approved": True} if self_approved else {})

    action = {"approve": "consensus.version_approved", "reject": "consensus.version_rejected",
              "withdraw": "consensus.version_withdrawn"}[decision]
    details: dict[str, Any] = {"superseded": superseded} if decision == "approve" else {}
    details["plan_name"] = name
    details["decision_comment"] = comment or ""
    record_event(user.tenant_id, user.user_id, action, resource=version_id, details=details)
    out = version_detail(user, version_id, None, 0, 100)
    out["superseded"] = superseded
    out["self_approved"] = self_approved
    return out


# -- Forecast value added -----------------------------------------------------

def _group_rows(items: list[dict], label: str, key) -> list[dict]:
    rows = math_.forecast_value_added_by(items, key, lambda g: g["point"])
    return [{label: k, **f} for k, f in rows]


def _evidence_in(ev: dict[str, tuple[list[int], list[dict]]], sku: str, start: int, end: int) -> list[dict]:
    entry = ev.get(sku)
    if entry is None:
        return []
    days, rows = entry
    lo = bisect.bisect_left(days, start)
    hi = bisect.bisect_right(days, end)
    return rows[lo:hi]


def fva(user: CurrentUser, session_id: str) -> dict:
    get_session(user.tenant_id, session_id)
    subs = query(submission_sql("AND a.superseded_by IS NULL", "ORDER BY a.sku, a.start_date, a.function"),
                 (user.tenant_id, session_id))
    versions = query(version_sql("AND v.session_id = %s AND v.status IN ('approved', 'withdrawn', 'superseded')",
                                 "ORDER BY v.created_at"), (user.tenant_id, session_id))
    head: dict[str, Any] = {
        "session_id": session_id, "n_submissions": len(subs), "n_neutral": 0, "n_ungraded": 0,
        "n_graded_submissions": 0, "evidence": None,
        "by_function": [], "by_user": [], "by_reason": [], "by_submission": [], "consensus": [],
    }
    if not subs and not versions:
        head["status"] = "no_adjustments"
        return head
    rows = query(
        """SELECT sku, period, base, actual, dataset_id, refreshed_at FROM consensus_evidence
            WHERE tenant_id = %s AND session_id = %s ORDER BY sku, period""", (user.tenant_id, session_id))
    if not rows:
        head["status"] = "no_evidence"
        return head
    ev: dict[str, tuple[list[int], list[dict]]] = {}
    first = last = dataset = refreshed = None
    for r in rows:
        period = r["period"]
        first = period if first is None else min(first, period)
        last = period if last is None else max(last, period)
        dataset = r["dataset_id"]
        refreshed = r["refreshed_at"] if refreshed is None else max(refreshed, r["refreshed_at"])
        days, items = ev.setdefault(r["sku"], ([], []))
        days.append(period.toordinal())
        items.append({"base": r["base"], "actual": r["actual"]})
    head["evidence"] = {
        "rows": len(rows), "first_period": first.isoformat() if first else None,
        "last_period": last.isoformat() if last else None, "dataset_id": dataset,
        "refreshed_at": refreshed.astimezone(timezone.utc).isoformat() if refreshed else None,
    }

    # Every current adjustment against the statistical forecast it adjusted.
    graded: list[dict] = []
    per_submission: list[dict] = []
    neutral = ungraded = graded_subs = 0
    names: dict[str, Optional[str]] = {}
    sub_info: dict[str, dict] = {}
    for m in subs:
        sid, uid = m["id"], m["created_by"]
        names[uid] = m["created_by_name"]
        sub_info[sid] = m
        bp = m["pct_bp"]
        if bp == 0:
            neutral += 1  # "agree with the model": not a bet, nothing to grade
            continue
        points = _evidence_in(ev, m["sku"], m["start_date"].toordinal(), m["end_date"].toordinal())
        if not points:
            ungraded += 1
            continue
        graded_subs += 1
        for e in points:
            g = {"function": m["function"], "user": uid, "reason": m["reason_code"], "submission": sid,
                 "point": {"base": e["base"], "pct_bp": bp, "actual": e["actual"]}}
            graded.append(g)
            per_submission.append(dict(g))
    head["n_neutral"] = neutral
    head["n_ungraded"] = ungraded
    head["n_graded_submissions"] = graded_subs
    head["by_function"] = _group_rows(graded, "function", lambda g: g["function"])
    by_user = _group_rows(graded, "user", lambda g: g["user"])
    for row in by_user:
        row["name"] = names.get(row["user"])
    head["by_user"] = by_user
    head["by_reason"] = _group_rows(graded, "reason", lambda g: g["reason"])
    by_sub = _group_rows(per_submission, "submission_id", lambda g: g["submission"])[:300]
    for row in by_sub:
        row["submission"] = sub_info.get(row["submission_id"])
    head["by_submission"] = by_sub

    # Each consensus that was published, against the same statistical forecast.
    consensus = []
    for v in versions:
        lines = query_one("SELECT lines FROM consensus_versions WHERE id = %s AND tenant_id = %s",
                          (v["id"], user.tenant_id))["lines"] or []
        pts: list[dict] = []
        for l in lines:
            try:
                s = date.fromisoformat(l["start_date"])
                e = date.fromisoformat(l["end_date"])
                sku = l["sku"]
            except (KeyError, TypeError, ValueError):
                continue
            bp = l.get("pct_bp") or 0
            for p in _evidence_in(ev, sku, s.toordinal(), e.toordinal()):
                pts.append({"base": p["base"], "pct_bp": bp, "actual": p["actual"]})
        consensus.append({
            "version_id": v["id"], "name": v["name"], "status": v["status"], "decided_at": v["decided_at"],
            "decided_by_name": v["decided_by_name"], "line_count": v["line_count"],
            "fva": math_.forecast_value_added(pts),
        })
    head["consensus"] = consensus
    head["status"] = "ok"
    return head
