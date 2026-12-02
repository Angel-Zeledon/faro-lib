"""Continuous audit export to the customer's SIEM: configuration, cursor and
delivery-log routes. Delivery itself is the worker loop in
`backend/audit_stream/service.py`; these routes only write `audit_streams`
(ported from the Rust API, which served them until now).

* `GET    /audit-stream`               destination, state and lag
* `PUT    /audit-stream`               create / change the destination
* `DELETE /audit-stream`               remove it (and its delivery log)
* `POST   /audit-stream/enable`        turn it on (clears an auto-disable)
* `POST   /audit-stream/disable`       turn it off; the cursor is kept
* `POST   /audit-stream/rotate-secret` new HMAC secret, returned once
* `POST   /audit-stream/replay`        move the cursor BACK (by cursor or time)
* `POST   /audit-stream/test`          one signed test record
* `GET    /audit-stream/deliveries`    the delivery log

The loop and these routes meet only through the table: the cursor moves forward
by the loop's compare-and-set and backward by `replay`, and the loop discards a
late success whose cursor was replayed under it.

Admin only, never an API key (the trail names people), and refused to an admin
limited to some warehouses, exactly like `GET /audit`. A destination is per
tenant. The signing secret is shown once, never read back.
"""
from __future__ import annotations

import secrets
from datetime import datetime, timezone
from typing import Any, Optional

from fastapi import APIRouter, Depends, Query, Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel, Field, StrictInt

from backend import audit
from backend.audit_stream import destination, policy
from backend.audit_stream.policy import format_cursor, parse_cursor
from backend.auth import warehouse_scope as wscope
from backend.auth.guards import CurrentUser, require_admin
from backend.datasources import network
from backend.db.connection import execute, query, query_one, transaction
from backend.entitlements.guards import require_active_analyst
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/audit-stream", tags=["audit-stream"])

DEFAULT_BATCH_SIZE = 500
MAX_BATCH_SIZE = 1000
MAX_LOG_PAGE = 200
PENDING_CAP = 100_000


# -- Auth ---------------------------------------------------------------------

def admin_read(user: CurrentUser = Depends(require_admin)) -> CurrentUser:
    wscope.require_company_wide(user)
    return user


def admin_write(user: CurrentUser = Depends(require_admin)) -> CurrentUser:
    require_active_analyst(user)
    wscope.require_company_wide(user)
    return user


# -- Helpers ------------------------------------------------------------------

def _not_configured() -> AppError:
    return AppError("audit_stream_not_configured", "No audit stream is configured", status_code=404)


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _present(tenant_id: str) -> dict:
    """The status the screen shows: the destination, whether it is on, how far
    it got, how far behind it is. Never the secret."""
    row = query_one(
        """SELECT url, enabled, disabled_at, disabled_reason, cursor_xid, cursor_seq, batch_size,
                  consecutive_failures, failure_days, last_error, last_status_code, last_attempt_at,
                  last_success_at, delivered_records, next_attempt_at, test_requested_at,
                  secret_rotated_at, created_at, updated_at
             FROM audit_streams WHERE tenant_id = %s""", (tenant_id,))
    if row is None:
        return {"configured": False}
    xid, seq = int(row["cursor_xid"]), int(row["cursor_seq"])
    # Rows after the cursor, counted up to a cap, and the age of the oldest: a
    # stream held back by a slow writer or a failing destination shows up here
    # as growth, not as silence.
    pending = query_one(
        """SELECT COUNT(*) AS n FROM (SELECT 1 FROM activity_logs
            WHERE tenant_id = %s AND stream_xid IS NOT NULL AND (stream_xid, stream_seq) > (%s, %s)
            LIMIT %s) t""", (tenant_id, xid, seq, PENDING_CAP + 1))["n"]
    oldest = query_one(
        """SELECT created_at FROM activity_logs
            WHERE tenant_id = %s AND stream_xid IS NOT NULL AND (stream_xid, stream_seq) > (%s, %s)
            ORDER BY stream_xid, stream_seq LIMIT 1""", (tenant_id, xid, seq))
    lag_seconds = None
    if oldest is not None:
        created = oldest["created_at"]
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        lag_seconds = max(0, int((datetime.now(timezone.utc) - created).total_seconds()))
    url = row["url"]
    return {
        "configured": True,
        "url": url,
        "host": destination.host_of(url),
        "enabled": bool(row["enabled"]),
        "disabled_at": _iso(row["disabled_at"]),
        "disabled_reason": row["disabled_reason"],
        "batch_size": int(row["batch_size"]),
        "cursor": format_cursor(xid, seq),
        "pending_records": min(int(pending), PENDING_CAP),
        "pending_capped": int(pending) > PENDING_CAP,
        "lag_seconds": lag_seconds,
        "delivered_records": int(row["delivered_records"]),
        "consecutive_failures": int(row["consecutive_failures"]),
        "failure_days": int(row["failure_days"]),
        "last_error": row["last_error"],
        "last_status_code": row["last_status_code"],
        "last_attempt_at": _iso(row["last_attempt_at"]),
        "last_success_at": _iso(row["last_success_at"]),
        "next_attempt_at": _iso(row["next_attempt_at"]),
        "test_pending": row["test_requested_at"] is not None,
        "secret_rotated_at": _iso(row["secret_rotated_at"]),
        "created_at": _iso(row["created_at"]),
        "updated_at": _iso(row["updated_at"]),
    }


def _head_position() -> tuple[int, int]:
    """The stream's position as it is right now: the snapshot's `xmin`, minus
    one, with the last sequence value handed out so far (every row of a
    finished transaction has a sequence at or below it). Everything at or below
    it is "already happened"; everything written afterwards, including by a
    transaction that is open right now, has a larger transaction id and is
    delivered. A new destination starts here, so connecting it does not flood a
    SIEM with history (replay does that on request)."""
    xmin = query_one("SELECT pg_snapshot_xmin(pg_current_snapshot())::text::bigint AS v")["v"]
    seq = query_one("SELECT last_value AS v FROM activity_logs_stream_seq")["v"]
    return int(xmin) - 1, int(seq)


# -- Reads --------------------------------------------------------------------

@router.get("")
def get_config(user: CurrentUser = Depends(admin_read)):
    return ok(_present(user.tenant_id))


# Registered before nothing else shares the prefix, but keep the static path
# explicit so a future `/{x}` cannot shadow it.
@router.get("/deliveries")
def deliveries(
    status: Optional[str] = Query(None, pattern="^(delivered|failed|superseded)$"),
    kind: Optional[str] = Query(None, pattern="^(batch|test)$"),
    limit: int = Query(50, ge=1, le=MAX_LOG_PAGE),
    user: CurrentUser = Depends(admin_read),
):
    rows = query(
        """SELECT id, kind, status, records, bytes, first_cursor, last_cursor, status_code, error,
                  duration_ms, created_at
             FROM audit_stream_deliveries
            WHERE tenant_id = %s AND (%s::text IS NULL OR status = %s) AND (%s::text IS NULL OR kind = %s)
            ORDER BY created_at DESC, id LIMIT %s""",
        (user.tenant_id, status or None, status or None, kind or None, kind or None, limit))
    return ok([{
        "id": r["id"], "kind": r["kind"], "status": r["status"],
        "records": int(r["records"]), "bytes": int(r["bytes"]),
        "first_cursor": r["first_cursor"], "last_cursor": r["last_cursor"],
        "status_code": r["status_code"], "error": r["error"],
        "duration_ms": r["duration_ms"], "created_at": _iso(r["created_at"]),
    } for r in rows])


# -- Writes -------------------------------------------------------------------

class PutBody(BaseModel):
    url: str = Field(None, min_length=1, max_length=destination.MAX_URL_LENGTH)
    batch_size: Optional[StrictInt] = Field(None, ge=1, le=MAX_BATCH_SIZE)


@router.put("")
def put_config(body: PutBody, request: Request, user: CurrentUser = Depends(admin_write)):
    tid = user.tenant_id
    given_url = "url" in body.model_fields_set
    existing = query_one("SELECT url FROM audit_streams WHERE tenant_id = %s", (tid,))
    if given_url:
        url: Optional[str] = body.url.strip()
    elif existing is not None:
        url = None
    else:
        raise RequestValidationError([{
            "type": "missing", "loc": ("body", "url"), "msg": "Field required",
            "input": body.model_dump(exclude_unset=True)}])
    if url is not None:
        destination.check_destination(url, allow_private=network.allow_private_hosts())

    shown_secret: Optional[str] = None
    if existing is None:
        secret = secrets.token_hex(32)
        xid, seq = _head_position()
        # `ON CONFLICT DO NOTHING` + a re-read: two first PUTs racing leave ONE
        # row, and only the winner is shown a secret.
        inserted = query_one(
            """INSERT INTO audit_streams (tenant_id, url, secret, cursor_xid, cursor_seq, batch_size, created_by)
               VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT (tenant_id) DO NOTHING
               RETURNING tenant_id""",
            (tid, url or "", secret, xid, seq, body.batch_size or DEFAULT_BATCH_SIZE, user.user_id))
        if inserted is not None:
            shown_secret = secret
    if shown_secret is None:
        # An existing destination: change what was given. A new URL clears the
        # failure history of the old one (they say nothing about the new one)
        # and is tried at once; it does not turn a disabled stream back on.
        changed = query_one(
            """UPDATE audit_streams
                  SET url = COALESCE(%s, url),
                      batch_size = COALESCE(%s, batch_size),
                      consecutive_failures = CASE WHEN %s THEN 0 ELSE consecutive_failures END,
                      failure_days = CASE WHEN %s THEN 0 ELSE failure_days END,
                      last_failure_on = CASE WHEN %s THEN NULL ELSE last_failure_on END,
                      last_error = CASE WHEN %s THEN NULL ELSE last_error END,
                      next_attempt_at = CASE WHEN %s THEN NOW() ELSE next_attempt_at END,
                      updated_at = NOW()
                WHERE tenant_id = %s
            RETURNING tenant_id""",
            (url, body.batch_size, *([url is not None] * 5), tid))
        if changed is None:
            raise _not_configured()

    host = destination.host_of(url) if url is not None else None
    audit.note(request, label=host,
               after={"host": host, "batch_size": body.batch_size,
                      "created": shown_secret is not None})
    data = _present(tid)
    if shown_secret is not None:
        data["secret"] = shown_secret
    return ok(data)


@router.delete("")
def delete_config(request: Request, user: CurrentUser = Depends(admin_write)):
    tid = user.tenant_id
    with transaction() as conn:
        removed = query_one("DELETE FROM audit_streams WHERE tenant_id = %s RETURNING url",
                            (tid,), conn=conn)
        if removed is None:
            raise _not_configured()
        execute("DELETE FROM audit_stream_deliveries WHERE tenant_id = %s", (tid,), conn=conn)
    audit.note(request, label=destination.host_of(removed["url"]))
    return ok({"deleted": True})


@router.post("/enable")
def enable(user: CurrentUser = Depends(admin_write)):
    changed = query_one(
        """UPDATE audit_streams
              SET enabled = TRUE, disabled_at = NULL, disabled_reason = NULL,
                  consecutive_failures = 0, failure_days = 0, last_failure_on = NULL, last_error = NULL,
                  next_attempt_at = NOW(), updated_at = NOW()
            WHERE tenant_id = %s RETURNING tenant_id""", (user.tenant_id,))
    if changed is None:
        raise _not_configured()
    return ok(_present(user.tenant_id))


@router.post("/disable")
def disable(user: CurrentUser = Depends(admin_write)):
    # Already off keeps its original reason and time (an auto-disable stays one).
    changed = query_one(
        """UPDATE audit_streams
              SET enabled = FALSE,
                  disabled_at = CASE WHEN enabled THEN NOW() ELSE disabled_at END,
                  disabled_reason = CASE WHEN enabled THEN 'manual' ELSE disabled_reason END,
                  updated_at = NOW()
            WHERE tenant_id = %s RETURNING tenant_id""", (user.tenant_id,))
    if changed is None:
        raise _not_configured()
    return ok(_present(user.tenant_id))


@router.post("/rotate-secret")
def rotate_secret(user: CurrentUser = Depends(admin_write)):
    secret = secrets.token_hex(32)
    changed = query_one(
        """UPDATE audit_streams SET secret = %s, secret_rotated_at = NOW(), updated_at = NOW()
            WHERE tenant_id = %s RETURNING tenant_id""", (secret, user.tenant_id))
    if changed is None:
        raise _not_configured()
    return ok({"secret": secret})


def _replay_invalid(reason: str) -> AppError:
    return AppError(
        "audit_stream_replay_invalid",
        "Give exactly one of `cursor` (as returned in a record) or `since` (an ISO date or time)",
        status_code=422, params={"reason": reason})


class ReplayBody(BaseModel):
    cursor: Optional[str] = Field(None, max_length=64)
    since: Optional[str] = Field(None, max_length=64)


@router.post("/replay")
def replay(body: ReplayBody, request: Request, user: CurrentUser = Depends(admin_write)):
    tid = user.tenant_id
    cursor, since = body.cursor, body.since
    # The cursor to set: the position BEFORE the first row to replay.
    target: Optional[tuple[int, int]]
    if cursor is not None and since is None:
        target = parse_cursor(cursor)
        if target is None:
            raise _replay_invalid("cursor_malformed")
    elif cursor is None and since is not None:
        at = destination.parse_since(since)
        if at is None:
            raise _replay_invalid("since_malformed")
        first = query_one(
            """SELECT stream_xid, stream_seq FROM activity_logs
                WHERE tenant_id = %s AND stream_xid IS NOT NULL AND created_at >= %s
                ORDER BY stream_xid, stream_seq LIMIT 1""", (tid, at))
        # One step before it, so that row is the first one delivered.
        target = (int(first["stream_xid"]), int(first["stream_seq"]) - 1) if first else None
    else:
        raise _replay_invalid("exactly_one")

    current = query_one("SELECT cursor_xid, cursor_seq FROM audit_streams WHERE tenant_id = %s", (tid,))
    if current is None:
        raise _not_configured()
    if target is None:
        # `since` is after every row: there is nothing to replay.
        return ok({"cursor": format_cursor(int(current["cursor_xid"]), int(current["cursor_seq"])),
                   "moved": False})
    xid, seq = target
    # Backwards only, and atomically: a cursor ahead of the current one would
    # SKIP rows the destination never got, which is the one thing this stream
    # never does.
    moved = query_one(
        """UPDATE audit_streams SET cursor_xid = %s, cursor_seq = %s, next_attempt_at = NOW(),
                  updated_at = NOW()
            WHERE tenant_id = %s AND (cursor_xid, cursor_seq) >= (%s, %s)
        RETURNING tenant_id""", (xid, seq, tid, xid, seq))
    if moved is None:
        raise AppError(
            "audit_stream_cursor_ahead",
            "That cursor is ahead of the stream's position; a replay can only go back",
            status_code=422, params={"cursor": format_cursor(xid, seq)})
    audit.note(request, after={"cursor": format_cursor(xid, seq)})
    return ok({"cursor": format_cursor(xid, seq), "moved": True})


@router.post("/test")
def test_delivery(user: CurrentUser = Depends(admin_write)):
    # Due now, so the loop picks it up within its poll, even in a retry backoff.
    changed = query_one(
        """UPDATE audit_streams
              SET test_requested_at = NOW(), next_attempt_at = LEAST(next_attempt_at, NOW()),
                  updated_at = NOW()
            WHERE tenant_id = %s RETURNING tenant_id""", (user.tenant_id,))
    if changed is None:
        raise _not_configured()
    return ok({"queued": True})
