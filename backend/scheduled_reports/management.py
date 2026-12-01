"""Managing scheduled reports: the data side of the API (routes in
`backend/api/v1/scheduled_reports.py`).

The worker pass (`service.py`) claims due schedules and queues the mail; this
module is what a person drives from the screen: create, edit, pause, resume and
delete a schedule, choose its recipients, read its run history, keep the
external allow-list and honour the unsubscribe link.

Rules this module keeps:

* recipients are users of the caller's tenant (active, not limited to some
  warehouses: the report is company-wide) plus external addresses an ADMIN put
  on the allow-list; the worker checks both again at send time;
* every query carries the caller's tenant, never one from the request;
* the preview never mails and never stores: it asks the same builder the
  worker uses and returns what it said.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi.exceptions import RequestValidationError

from backend.activity.events import record_event
from backend.db.connection import query, query_one, transaction
from backend.errors import AppError
from backend.scheduled_reports import catalog
from backend.scheduled_reports.schedule_math import cron_for, next_run_after

# Sanity bounds, not plan gates: they keep one tenant from turning the report
# worker into a mail cannon, and apply to every tier alike.
MAX_SCHEDULES = 10
MAX_RECIPIENTS = 25
MAX_ALLOWLIST = 50
MAX_NAME = 100

SYSTEM_ACTOR = "system"


def not_found() -> AppError:
    return AppError("scheduled_report_not_found", "Scheduled report not found", status_code=404)


def value_error(field: str, message: str, value: Any = None) -> RequestValidationError:
    """A 422 shaped like pydantic's own `value_error` for a body field."""
    return RequestValidationError([{
        "type": "value_error", "loc": ("body", field), "msg": f"Value error, {message}",
        "input": value, "ctx": {"error": message},
    }])


def _iso(value: Any) -> Any:
    return value.isoformat() if hasattr(value, "isoformat") else value


# ── Rows ─────────────────────────────────────────────────────────────────────

def _schedule_json(row: dict, recipients: list[dict]) -> dict:
    return {
        "id": row["id"], "name": row["name"], "sections": row["sections"],
        "frequency": row["frequency"], "weekday": row["weekday"],
        "day_of_month": row["day_of_month"], "hour": row["hour"],
        "timezone": row["anchored_tz"], "enabled": row["enabled"],
        "paused_reason": row["paused_reason"], "paused_at": _iso(row["paused_at"]),
        "consecutive_failures": row["consecutive_failures"],
        "next_run_at": _iso(row["next_run_at"]), "last_run_at": _iso(row["last_run_at"]),
        "last_status": row["last_status"], "last_error": row["last_error"],
        "created_by": row["created_by"], "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]), "recipients": recipients,
    }


def load_schedule(tenant_id: str, schedule_id: str) -> dict:
    row = query_one("SELECT * FROM report_schedules WHERE id = %s AND tenant_id = %s",
                    (schedule_id, tenant_id))
    if row is None:
        raise not_found()
    return row


def skip_reason(*, kind: str, unsubscribed: bool, user_found: bool, user_active: bool,
                user_scoped: bool, user_has_email: bool, external_allowed: bool) -> Optional[str]:
    """Why the worker would skip this recipient, or None when it would send.
    Same codes, same order as `service.resolve_recipients`."""
    if unsubscribed:
        return "unsubscribed"
    if kind == "user":
        if not user_found:
            return "user_removed"
        if not user_active:
            return "user_inactive"
        if user_scoped:
            return "user_warehouse_scoped"
        if not user_has_email:
            return "user_without_email"
        return None
    return None if external_allowed else "external_not_allowed"


def load_recipients(tenant_id: str, schedule_ids: list[str]) -> dict[str, list[dict]]:
    """The recipients of the given schedules, each with whether the worker would
    skip it right now (and why)."""
    rows = query(
        """SELECT r.schedule_id, r.id, r.kind, r.user_id, r.email, r.unsubscribed_at,
                  u.email AS user_email, u.full_name AS user_name, u.status AS user_status,
                  u.tenant_id AS user_tenant,
                  (u.warehouse_scope IS NOT NULL AND jsonb_typeof(u.warehouse_scope) <> 'null') AS user_scoped,
                  (a.email IS NOT NULL) AS allowed
             FROM report_schedule_recipients r
             LEFT JOIN users u ON r.kind = 'user' AND u.id = r.user_id
             LEFT JOIN report_external_allowlist a
                    ON r.kind = 'external' AND a.tenant_id = r.tenant_id AND a.email = r.email
            WHERE r.tenant_id = %s AND r.schedule_id = ANY(%s)
            ORDER BY r.created_at, r.id""", (tenant_id, schedule_ids))
    out: dict[str, list[dict]] = {}
    for r in rows:
        reason = skip_reason(
            kind=r["kind"], unsubscribed=r["unsubscribed_at"] is not None,
            user_found=r["user_email"] is not None and r["user_tenant"] == tenant_id,
            user_active=r["user_status"] == "active", user_scoped=bool(r["user_scoped"]),
            user_has_email=bool((r["user_email"] or "").strip()),
            external_allowed=bool(r["allowed"]))
        out.setdefault(r["schedule_id"], []).append({
            "id": r["id"], "kind": r["kind"], "user_id": r["user_id"],
            "email": r["user_email"] if r["kind"] == "user" else r["email"],
            "full_name": r["user_name"], "unsubscribed": r["unsubscribed_at"] is not None,
            "would_send": reason is None, "skip_reason": reason,
        })
    return out


def schedule_json(tenant_id: str, row: dict) -> dict:
    return _schedule_json(row, load_recipients(tenant_id, [row["id"]]).get(row["id"], []))


def change_summary(row: dict) -> dict:
    return {"name": row["name"], "sections": row["sections"], "frequency": row["frequency"],
            "weekday": row["weekday"], "day_of_month": row["day_of_month"], "hour": row["hour"],
            "enabled": row["enabled"]}


# ── Validation ───────────────────────────────────────────────────────────────

def clean_sections(raw: list[str]) -> list[str]:
    """Section codes in request order, unknown ones refused by name, duplicates dropped."""
    out: list[str] = []
    for s in raw:
        if s not in catalog.SECTIONS:
            raise AppError("scheduled_report_section_unknown", "Unknown report section",
                           status_code=422, params={"section": s})
        if s not in out:
            out.append(s)
    if not out:
        raise value_error("sections", "choose at least one section", raw)
    return out


def check_users(tenant_id: str, ids: list[str]) -> list[str]:
    """Each id must be an ACTIVE user of the caller's tenant and not limited to
    some warehouses (the report is company-wide). Deduplicated, order kept."""
    unique = list(dict.fromkeys(ids))
    rows = query(
        """SELECT id, status,
                  (warehouse_scope IS NOT NULL AND jsonb_typeof(warehouse_scope) <> 'null') AS scoped
             FROM users WHERE tenant_id = %s AND id = ANY(%s)""", (tenant_id, unique))
    by_id = {r["id"]: r for r in rows}
    for uid in unique:
        r = by_id.get(uid)
        if r is None:
            raise AppError("scheduled_report_recipient_not_in_tenant",
                           "That person is not a user of this account", status_code=422,
                           params={"user_id": uid})
        if r["status"] != "active":
            raise AppError("scheduled_report_recipient_not_in_tenant",
                           "That person is not an active user of this account", status_code=422,
                           params={"user_id": uid})
        if r["scoped"]:
            raise AppError("scheduled_report_recipient_scoped",
                           "A user limited to some warehouses cannot receive a company-wide report",
                           status_code=422, params={"user_id": uid})
    return unique


def normalize_email(raw: str) -> Optional[str]:
    """A deliberately plain address check: one `@`, something on each side, a
    dot in the domain, no spaces or control characters, at most 254 characters.
    Lower-cased and trimmed, because the allow-list compares exactly."""
    e = raw.strip().lower()
    if not e or len(e) > 254 or any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in e):
        return None
    local, at, domain = e.partition("@")
    if (not at or not local or not domain or "@" in domain or "." not in domain
            or domain.startswith(".") or domain.endswith(".") or ".." in domain
            or len(local.encode()) > 64 or any(c in e for c in '<>,;"\\()')):
        return None
    return e


def check_externals(tenant_id: str, raw: list[str]) -> list[str]:
    """Each address must be well formed and on the tenant's allow-list."""
    clean: list[str] = []
    for r in raw:
        e = normalize_email(r)
        if e is None:
            raise AppError("scheduled_report_external_invalid", "That is not a valid email address",
                           status_code=422, params={"email": r})
        if e not in clean:
            clean.append(e)
    rows = query("SELECT email FROM report_external_allowlist WHERE tenant_id = %s AND email = ANY(%s)",
                 (tenant_id, clean))
    allowed = {r["email"] for r in rows}
    for e in clean:
        if e not in allowed:
            raise AppError("scheduled_report_external_not_allowed",
                           "An administrator has not allowed that address to receive reports",
                           status_code=422, params={"email": e})
    return clean


def compute_next(tenant_id: str, cron_expr: str) -> tuple[str, datetime]:
    """The next firing from now, in the tenant's CURRENT zone; also returns the
    zone name the run was computed in (stored as `anchored_tz`)."""
    from backend.api.v1.timezone import timezone_of
    zone = timezone_of(tenant_id)
    # No "+24 h" fallback: a schedule that cannot say when it runs next is an
    # error (a 500), not a guess at a different hour.
    return zone, next_run_after(cron_expr, zone, datetime.now(timezone.utc))


def _cron(frequency: str, weekday: Optional[int], day_of_month: Optional[int], hour: int) -> str:
    try:
        return cron_for(frequency, weekday, day_of_month, hour)
    except ValueError as exc:
        raise value_error("frequency", str(exc)) from None


# ── Schedules ────────────────────────────────────────────────────────────────

def catalogue(tenant_id: str) -> dict:
    from backend.api.v1.timezone import timezone_of
    return {"sections": list(catalog.SECTIONS), "frequencies": list(catalog.FREQUENCIES),
            "timezone": timezone_of(tenant_id),
            "limits": {"schedules": MAX_SCHEDULES, "recipients": MAX_RECIPIENTS,
                       "allowed_external": MAX_ALLOWLIST, "name_length": MAX_NAME}}


def list_schedules(tenant_id: str) -> dict:
    rows = query("SELECT * FROM report_schedules WHERE tenant_id = %s ORDER BY created_at DESC, id",
                 (tenant_id,))
    recipients = load_recipients(tenant_id, [r["id"] for r in rows])
    return {"items": [_schedule_json(r, recipients.get(r["id"], [])) for r in rows]}


def create_schedule(tenant_id: str, user_id: str, *, name: str, sections: list[str], frequency: str,
                    weekday: Optional[int], day_of_month: Optional[int], hour: Optional[int],
                    user_ids: list[str], external_emails: list[str], raw_body: dict) -> dict:
    if frequency == "weekly":
        if weekday is None:
            raise value_error("weekday", "a weekly report needs a weekday from 1 to 7")
    elif weekday is not None:
        raise value_error("weekday", "weekday is only for a weekly report", raw_body.get("weekday"))
    if frequency == "monthly":
        if day_of_month is None:
            raise value_error("day_of_month", "a monthly report needs a day of the month from 1 to 28")
    elif day_of_month is not None:
        raise value_error("day_of_month", "day_of_month is only for a monthly report",
                          raw_body.get("day_of_month"))
    if hour is None:
        raise value_error("hour", "hour is required")
    chosen = clean_sections(sections)
    users = check_users(tenant_id, user_ids)
    externals = check_externals(tenant_id, external_emails)
    if len(users) + len(externals) > MAX_RECIPIENTS:
        raise AppError("scheduled_report_too_many_recipients", "Too many recipients",
                       status_code=422, params={"max": MAX_RECIPIENTS})
    if not users and not externals:
        raise AppError("scheduled_report_no_recipients", "A report needs at least one recipient",
                       status_code=422)
    cron_expr = _cron(frequency, weekday, day_of_month, hour)
    zone, next_at = compute_next(tenant_id, cron_expr)

    # The ceiling is counted and the row inserted under one tenant-scoped
    # advisory lock, so two simultaneous creates cannot both pass it.
    with transaction() as conn:
        query("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"report_schedules:{tenant_id}",), conn=conn)
        count = query("SELECT COUNT(*) AS n FROM report_schedules WHERE tenant_id = %s",
                      (tenant_id,), conn=conn)[0]["n"]
        if int(count) >= MAX_SCHEDULES:
            raise AppError("scheduled_report_limit_reached",
                           "This account already has the maximum number of scheduled reports",
                           status_code=409, params={"max": MAX_SCHEDULES})
        new_id = query(
            """INSERT INTO report_schedules (tenant_id, name, sections, frequency, weekday, day_of_month,
                                             hour, cron_expr, anchored_tz, next_run_at, created_by)
               VALUES (%s, %s, %s::jsonb, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id""",
            (tenant_id, name, json.dumps(chosen), frequency, weekday, day_of_month, hour, cron_expr,
             zone, next_at, user_id), conn=conn)[0]["id"]
        for uid in users:
            query("INSERT INTO report_schedule_recipients (schedule_id, tenant_id, kind, user_id) "
                  "VALUES (%s, %s, 'user', %s)", (new_id, tenant_id, uid), conn=conn)
        for email in externals:
            query("INSERT INTO report_schedule_recipients (schedule_id, tenant_id, kind, email) "
                  "VALUES (%s, %s, 'external', %s)", (new_id, tenant_id, email), conn=conn)
    return load_schedule(tenant_id, new_id)


def update_schedule(tenant_id: str, schedule_id: str, *, fields: dict, raw_body: dict) -> tuple[dict, dict]:
    """(before, after) rows. `fields` holds only what the caller sent (None for
    "keep"); recipient lists replace their kind's set, keeping the rows that
    stay so an unsubscribe survives."""
    current = load_schedule(tenant_id, schedule_id)
    frequency = fields.get("frequency") or current["frequency"]
    weekday = fields.get("weekday")
    day_of_month = fields.get("day_of_month")
    if frequency == "weekly":
        if weekday is None:
            if current["frequency"] != "weekly":
                raise value_error("weekday", "a weekly report needs a weekday from 1 to 7")
            weekday = current["weekday"]
    else:
        if weekday is not None:
            raise value_error("weekday", "weekday is only for a weekly report", raw_body.get("weekday"))
        weekday = None
    if frequency == "monthly":
        if day_of_month is None:
            if current["frequency"] != "monthly":
                raise value_error("day_of_month", "a monthly report needs a day of the month from 1 to 28")
            day_of_month = current["day_of_month"]
    else:
        if day_of_month is not None:
            raise value_error("day_of_month", "day_of_month is only for a monthly report",
                              raw_body.get("day_of_month"))
        day_of_month = None
    hour = fields.get("hour") if fields.get("hour") is not None else current["hour"]
    name = fields.get("name") or current["name"]
    sections = (clean_sections(fields["sections"]) if fields.get("sections") is not None
                else list(current["sections"] or []))
    new_users = check_users(tenant_id, fields["user_ids"]) if fields.get("user_ids") is not None else None
    new_externals = (check_externals(tenant_id, fields["external_emails"])
                     if fields.get("external_emails") is not None else None)
    cron_expr = _cron(frequency, weekday, day_of_month, hour)
    from backend.api.v1.timezone import timezone_of
    timing_changed = cron_expr != current["cron_expr"] or timezone_of(tenant_id) != current["anchored_tz"]
    if timing_changed:
        zone, next_at = compute_next(tenant_id, cron_expr)
    else:
        zone, next_at = current["anchored_tz"], current["next_run_at"]

    with transaction() as conn:
        # Serialise edits of one schedule so two replacements of the recipient set cannot interleave.
        if not query("SELECT id FROM report_schedules WHERE id = %s AND tenant_id = %s FOR UPDATE",
                     (schedule_id, tenant_id), conn=conn):
            raise not_found()
        query("""UPDATE report_schedules SET name = %s, sections = %s::jsonb, frequency = %s, weekday = %s,
                        day_of_month = %s, hour = %s, cron_expr = %s, anchored_tz = %s, next_run_at = %s,
                        updated_at = NOW()
                  WHERE id = %s AND tenant_id = %s""",
              (name, json.dumps(sections), frequency, weekday, day_of_month, hour, cron_expr, zone,
               next_at, schedule_id, tenant_id), conn=conn)
        if new_users is not None:
            query("""DELETE FROM report_schedule_recipients
                      WHERE schedule_id = %s AND tenant_id = %s AND kind = 'user' AND NOT (user_id = ANY(%s))""",
                  (schedule_id, tenant_id, new_users), conn=conn)
            for uid in new_users:
                query("""INSERT INTO report_schedule_recipients (schedule_id, tenant_id, kind, user_id)
                         VALUES (%s, %s, 'user', %s)
                         ON CONFLICT (schedule_id, user_id) WHERE user_id IS NOT NULL DO NOTHING""",
                      (schedule_id, tenant_id, uid), conn=conn)
        if new_externals is not None:
            query("""DELETE FROM report_schedule_recipients
                      WHERE schedule_id = %s AND tenant_id = %s AND kind = 'external' AND NOT (email = ANY(%s))""",
                  (schedule_id, tenant_id, new_externals), conn=conn)
            for email in new_externals:
                query("""INSERT INTO report_schedule_recipients (schedule_id, tenant_id, kind, email)
                         VALUES (%s, %s, 'external', %s)
                         ON CONFLICT (schedule_id, email) WHERE email IS NOT NULL DO NOTHING""",
                      (schedule_id, tenant_id, email), conn=conn)
        total = int(query("SELECT COUNT(*) AS n FROM report_schedule_recipients "
                          "WHERE schedule_id = %s AND tenant_id = %s", (schedule_id, tenant_id), conn=conn)[0]["n"])
        if total == 0:
            raise AppError("scheduled_report_no_recipients", "A report needs at least one recipient",
                           status_code=422)
        if total > MAX_RECIPIENTS:
            raise AppError("scheduled_report_too_many_recipients", "Too many recipients",
                           status_code=422, params={"max": MAX_RECIPIENTS})
    return current, load_schedule(tenant_id, schedule_id)


def delete_schedule(tenant_id: str, schedule_id: str) -> dict:
    current = load_schedule(tenant_id, schedule_id)
    with transaction() as conn:
        for table, column in (("report_schedule_runs", "schedule_id"),
                              ("report_schedule_recipients", "schedule_id"),
                              ("report_schedules", "id")):
            query(f"DELETE FROM {table} WHERE {column} = %s AND tenant_id = %s",
                  (schedule_id, tenant_id), conn=conn)
    return current


def pause_schedule(tenant_id: str, schedule_id: str) -> tuple[dict, dict]:
    """Idempotent: pausing a paused schedule keeps the ORIGINAL reason and time."""
    current = load_schedule(tenant_id, schedule_id)
    query("""UPDATE report_schedules SET enabled = FALSE, paused_reason = 'user', paused_at = NOW(),
                    updated_at = NOW()
              WHERE id = %s AND tenant_id = %s AND enabled""", (schedule_id, tenant_id))
    return current, load_schedule(tenant_id, schedule_id)


def resume_schedule(tenant_id: str, schedule_id: str) -> tuple[dict, Optional[dict]]:
    """(schedule, the row as it was before, or None when it was already running).
    From NOW: a resumed report never "catches up" on the weeks it was paused."""
    current = load_schedule(tenant_id, schedule_id)
    if current["enabled"]:
        return current, None
    active = int(query_one(
        "SELECT COUNT(*) AS n FROM report_schedule_recipients "
        "WHERE schedule_id = %s AND tenant_id = %s AND unsubscribed_at IS NULL",
        (schedule_id, tenant_id))["n"])
    if active == 0:
        raise AppError("scheduled_report_no_recipients",
                       "Everyone unsubscribed or was removed; add a recipient before resuming",
                       status_code=409)
    zone, next_at = compute_next(tenant_id, current["cron_expr"])
    query("""UPDATE report_schedules SET enabled = TRUE, paused_reason = NULL, paused_at = NULL,
                    consecutive_failures = 0, last_error = NULL, anchored_tz = %s, next_run_at = %s,
                    updated_at = NOW()
              WHERE id = %s AND tenant_id = %s""", (zone, next_at, schedule_id, tenant_id))
    return load_schedule(tenant_id, schedule_id), current


# ── Run history ──────────────────────────────────────────────────────────────

def run_history(tenant_id: str, schedule_id: str, limit: int) -> dict:
    load_schedule(tenant_id, schedule_id)
    rows = query(
        """SELECT id, period_key, due_at, status, attempts, recipients_queued, recipients_skipped, error,
                  started_at, finished_at
             FROM report_schedule_runs WHERE tenant_id = %s AND schedule_id = %s
            ORDER BY due_at DESC, started_at DESC LIMIT %s""", (tenant_id, schedule_id, limit))
    ids = [r["id"] for r in rows]
    # What the outbox did with each run's mails: the run says "queued", this says whether they LEFT.
    delivery: dict[str, dict[str, int]] = {}
    for d in query(
            """SELECT split_part(dedupe_key, ':', 2) AS run_id, status, COUNT(*) AS n FROM outbound_messages
                WHERE tenant_id = %s AND kind = 'scheduled_report' AND split_part(dedupe_key, ':', 2) = ANY(%s)
                GROUP BY 1, 2""", (tenant_id, ids)):
        delivery.setdefault(d["run_id"], {})[d["status"]] = int(d["n"])
    items = []
    for r in rows:
        d = delivery.get(r["id"], {})
        items.append({
            "id": r["id"], "period": r["period_key"], "due_at": _iso(r["due_at"]),
            "status": r["status"], "attempts": r["attempts"],
            "recipients_queued": r["recipients_queued"], "recipients_skipped": r["recipients_skipped"],
            "error": r["error"], "started_at": _iso(r["started_at"]), "finished_at": _iso(r["finished_at"]),
            "delivery": {k: d.get(k, 0) for k in ("sent", "pending", "failed", "abandoned")},
        })
    return {"items": items}


# ── The external allow-list ──────────────────────────────────────────────────

def list_allowed(tenant_id: str) -> dict:
    rows = query("SELECT email, added_by, created_at FROM report_external_allowlist "
                 "WHERE tenant_id = %s ORDER BY email", (tenant_id,))
    return {"items": [{"email": r["email"], "added_by": r["added_by"], "created_at": _iso(r["created_at"])}
                      for r in rows], "max": MAX_ALLOWLIST}


def add_allowed(tenant_id: str, user_id: str, raw: str) -> tuple[str, bool]:
    """(email, created). A duplicate does not count against the ceiling."""
    email = normalize_email(raw)
    if email is None:
        raise AppError("scheduled_report_external_invalid", "That is not a valid email address",
                       status_code=422, params={"email": raw})
    with transaction() as conn:
        query("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"report_allowlist:{tenant_id}",), conn=conn)
        count = int(query("SELECT COUNT(*) AS n FROM report_external_allowlist WHERE tenant_id = %s",
                          (tenant_id,), conn=conn)[0]["n"])
        existing = query("SELECT email FROM report_external_allowlist WHERE tenant_id = %s AND email = %s",
                         (tenant_id, email), conn=conn)
        if not existing and count >= MAX_ALLOWLIST:
            raise AppError("scheduled_report_allowlist_full",
                           "The list of allowed external addresses is full", status_code=409,
                           params={"max": MAX_ALLOWLIST})
        query("""INSERT INTO report_external_allowlist (tenant_id, email, added_by) VALUES (%s, %s, %s)
                 ON CONFLICT (tenant_id, email) DO NOTHING""", (tenant_id, email, user_id), conn=conn)
    return email, not existing


def remove_allowed(tenant_id: str, raw_email: str) -> str:
    """Schedules that name it keep the row; the worker skips it (`external_not_allowed`)."""
    email = raw_email.strip().lower()
    gone = query("DELETE FROM report_external_allowlist WHERE tenant_id = %s AND email = %s RETURNING email",
                 (tenant_id, email))
    if not gone:
        raise AppError("scheduled_report_allowed_recipient_not_found",
                       "That address is not on the list", status_code=404)
    return email


# ── Preview ──────────────────────────────────────────────────────────────────

def preview(tenant_id: str, sections: list[str], frequency: str, name: str) -> dict:
    """Renders for the CALLER only, sends nothing, writes nothing: the same
    builder and the same HTML the worker's mail would carry."""
    from backend.scheduled_reports import builder, render
    try:
        report = builder.build_report(tenant_id, sections, frequency)
        report["schedule_name"] = name
        _, html = render.render_email(report, schedule_name=name, open_url="#", unsubscribe_url="#")
    except Exception:  # noqa: BLE001 - a preview that cannot be built is a 503, not a 500
        import logging
        logging.getLogger(__name__).exception(
            "[scheduled-reports] preview could not be rendered tenant=%s", tenant_id)
        raise AppError("scheduled_report_preview_unavailable",
                       "The report preview could not be built right now", status_code=503,
                       params={"reason": "build_failed"}) from None
    return {"preview": True, "sent": False, "report": report, "html": html}


# ── The unsubscribe link (public) ────────────────────────────────────────────

def invalid_link() -> AppError:
    return AppError("report_unsubscribe_link_invalid", "This link is not valid", status_code=400)


def _recipient_schedule(recipient_id: str) -> Optional[dict]:
    return query_one(
        """SELECT s.name, s.id, (r.unsubscribed_at IS NOT NULL) AS done FROM report_schedule_recipients r
             JOIN report_schedules s ON s.id = r.schedule_id AND s.tenant_id = r.tenant_id
            WHERE r.id = %s""", (recipient_id,))


def unsubscribe_info(secret: str, token: str) -> dict:
    """What the link is for. Changes nothing, so a mail scanner that prefetches
    links cannot unsubscribe anyone."""
    from backend.scheduled_reports import tokens
    rid = tokens.verify(secret, token)
    if rid is None:
        raise invalid_link()
    found = _recipient_schedule(rid)
    return {"valid": True, "schedule_name": found["name"] if found else None,
            "already_unsubscribed": found["done"] if found else True}


def unsubscribe(secret: str, token: str) -> dict:
    """Stop sending this report to this recipient. Idempotent."""
    from backend.scheduled_reports import tokens
    rid = tokens.verify(secret, token)
    if rid is None:
        raise invalid_link()
    marked = query(
        """UPDATE report_schedule_recipients SET unsubscribed_at = NOW()
            WHERE id = %s AND unsubscribed_at IS NULL
        RETURNING schedule_id, tenant_id, kind, user_id, email""", (rid,))
    if not marked:
        # Already unsubscribed, or the schedule (and with it the row) is gone:
        # either way nothing more is sent.
        found = _recipient_schedule(rid)
        return {"unsubscribed": True, "already": True, "schedule_name": found["name"] if found else None}
    row = marked[0]
    schedule_id, tenant_id = row["schedule_id"], row["tenant_id"]
    if row["kind"] == "user":
        who = query_one("SELECT email FROM users WHERE id = %s AND tenant_id = %s",
                        (row["user_id"], tenant_id))
        email = who["email"] if who else None
    else:
        email = row["email"]
    named = query_one("SELECT name FROM report_schedules WHERE id = %s AND tenant_id = %s",
                      (schedule_id, tenant_id))
    schedule_name = named["name"] if named else ""
    record_event(tenant_id, SYSTEM_ACTOR, "scheduled_report.unsubscribed", resource=schedule_id,
                 details={"schedule_name": schedule_name, "email": email})
    # Nobody left: pause the schedule out loud instead of leaving it to run empty every week.
    left = int(query_one(
        "SELECT COUNT(*) AS n FROM report_schedule_recipients "
        "WHERE schedule_id = %s AND tenant_id = %s AND unsubscribed_at IS NULL",
        (schedule_id, tenant_id))["n"])
    if left == 0:
        paused = query(
            """UPDATE report_schedules SET enabled = FALSE, paused_reason = 'no_recipients',
                      paused_at = NOW(), updated_at = NOW()
                WHERE id = %s AND tenant_id = %s AND enabled RETURNING id""", (schedule_id, tenant_id))
        if paused:
            record_event(tenant_id, SYSTEM_ACTOR, "scheduled_report.auto_paused", resource=schedule_id,
                         reason="report_no_recipients", details={"schedule_name": schedule_name})
    return {"unsubscribed": True, "already": False, "schedule_name": schedule_name}
