"""Per-tenant session and password policy: the admin routes.

    GET    /session-policy                    the tenant's policy, its bounds and who is locked out now
    PUT    /session-policy                    replace the policy
    DELETE /session-policy                    back to "no policy"
    POST   /session-policy/unlock/{user_id}   lift one person's lockout

`backend/auth/session_policy.py` ENFORCES what these routes store
(`tenant_session_policies` and the `users` lockout columns) at login, refresh,
password entry and in the JWT guard.

Admin only, and no API key may call them (a key must not loosen the rules that
protect the people: internal tag `session-policy`). `PUT` is a REPLACEMENT: a
field that is absent or null is "not set", so what the screen shows is exactly
what is enforced. Unknown fields are refused: a mistyped `max_session_hour`
that silently stored nothing would leave an admin believing sessions are
capped.

Every change that moves a setting records `account.session_policy_changed`
(names of what moved, never values), every unlock `account.user_unlocked`.
"""

from __future__ import annotations

from dataclasses import dataclass, fields
from datetime import timezone
from typing import Any, Optional

from fastapi import APIRouter, Body, Depends

from backend.activity.events import record_event
from backend.auth.guards import CurrentUser, require_admin
from backend.auth.session_policy import BOUNDS, DEFAULT_LOCKOUT_MINUTES
from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/session-policy", tags=["session-policy"])

REASON = "changed_by_an_account_admin"

# The integer settings, in the order the screen and the event list them.
INT_FIELDS = (
    "max_session_hours", "idle_timeout_minutes", "min_password_length",
    "password_max_age_days", "max_concurrent_sessions", "lockout_threshold",
    "lockout_minutes",
)
BOOL_FIELDS = ("require_mixed_case", "require_symbol")


@dataclass
class Policy:
    """The policy as the API speaks it. `None` / `False` = not set."""
    max_session_hours: Optional[int] = None
    idle_timeout_minutes: Optional[int] = None
    min_password_length: Optional[int] = None
    require_mixed_case: bool = False
    require_symbol: bool = False
    password_max_age_days: Optional[int] = None
    max_concurrent_sessions: Optional[int] = None
    lockout_threshold: Optional[int] = None
    lockout_minutes: Optional[int] = None

    def restricts(self) -> bool:
        """Whether anything is set (a row of nothing is the same as no row)."""
        return (any(getattr(self, f) is not None for f in INT_FIELDS if f != "lockout_minutes")
                or any(getattr(self, f) for f in BOOL_FIELDS))

    def changed_fields(self, other: "Policy") -> list[str]:
        """Names of the settings whose value differs, in declaration order.
        What the event records: never a value."""
        return [f for f in (*INT_FIELDS, *BOOL_FIELDS) if getattr(self, f) != getattr(other, f)]

    def to_json(self) -> dict:
        out: dict[str, Any] = {f: getattr(self, f) for f in INT_FIELDS}
        out.update({f: bool(getattr(self, f)) for f in BOOL_FIELDS})
        return out


# ── Validation (pure) ────────────────────────────────────────────────────────

def _read_int(field: str, raw: Any) -> Optional[int]:
    """A JSON integer (not a float, not a bool, not a string) or null."""
    if raw is None:
        return None
    if isinstance(raw, int) and not isinstance(raw, bool):
        low, high = BOUNDS[field]
        if raw < low or raw > high:
            raise AppError(
                "session_policy_out_of_range", f"{field} must be between {low} and {high}",
                status_code=422, params={"field": field, "min": low, "max": high, "value": raw},
            )
        return raw
    raise AppError(
        "session_policy_not_an_integer", f"{field} must be a whole number or null",
        status_code=422, params={"field": field, "value": raw},
    )


def _read_flag(field: str, raw: Any) -> bool:
    if raw is None:
        return False
    if isinstance(raw, bool):
        return raw
    raise AppError(
        "session_policy_not_a_boolean", f"{field} must be true or false",
        status_code=422, params={"field": field, "value": raw},
    )


def parse_policy(obj: dict[str, Any]) -> Policy:
    """The policy a PUT body describes. Unknown keys are refused, a lockout
    period without a threshold is refused, and a threshold without a period gets
    the default one written out (the stored row says what is enforced)."""
    for key in obj:
        if key not in INT_FIELDS and key not in BOOL_FIELDS:
            raise AppError(
                "session_policy_unknown_field", f"Unknown setting '{key}'",
                status_code=422, params={"field": key},
            )
    policy = Policy()
    for f in INT_FIELDS:
        if f in obj:
            setattr(policy, f, _read_int(f, obj[f]))
    for f in BOOL_FIELDS:
        if f in obj:
            setattr(policy, f, _read_flag(f, obj[f]))
    if policy.lockout_threshold is None and policy.lockout_minutes is not None:
        raise AppError(
            "session_policy_lockout_needs_threshold", "lockout_minutes needs lockout_threshold",
            status_code=422, params={"field": "lockout_minutes"},
        )
    if policy.lockout_threshold is not None and policy.lockout_minutes is None:
        policy.lockout_minutes = DEFAULT_LOCKOUT_MINUTES
    return policy


# ── Storage ──────────────────────────────────────────────────────────────────

_COLUMNS = ("max_session_hours, idle_timeout_minutes, min_password_length, require_mixed_case, "
            "require_symbol, password_max_age_days, max_concurrent_sessions, "
            "lockout_threshold, lockout_minutes, updated_at, updated_by")


def _iso(dt) -> Optional[str]:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def _load(tenant_id: str) -> Optional[tuple[Policy, Any, Optional[str]]]:
    row = query_one(
        f"SELECT {_COLUMNS} FROM tenant_session_policies WHERE tenant_id = %s", (tenant_id,),
    )
    if not row:
        return None
    names = {f.name for f in fields(Policy)}
    policy = Policy(**{k: v for k, v in row.items() if k in names})
    policy.require_mixed_case = bool(policy.require_mixed_case)
    policy.require_symbol = bool(policy.require_symbol)
    return policy, row["updated_at"], row["updated_by"]


def _locked_users(tenant_id: str, lockout_on: bool) -> list[dict]:
    if not lockout_on:
        return []
    rows = query(
        """SELECT id, email, full_name, locked_until, failed_login_count
             FROM users
            WHERE tenant_id = %s AND locked_until IS NOT NULL AND locked_until > NOW()
            ORDER BY locked_until DESC, id
            LIMIT 200""",
        (tenant_id,),
    )
    return [
        {"user_id": r["id"], "email": r["email"], "full_name": r["full_name"],
         "locked_until": _iso(r["locked_until"]), "failed_attempts": r["failed_login_count"]}
        for r in rows
    ]


def _view(tenant_id: str) -> dict:
    stored = _load(tenant_id)
    policy, updated_at, updated_by = (stored[0], _iso(stored[1]), stored[2]) if stored else (Policy(), None, None)
    return {
        "policy": policy.to_json(),
        # True when nothing is enforced: sessions and passwords behave as they
        # did before this feature existed.
        "is_default": not policy.restricts(),
        "updated_at": updated_at,
        "updated_by": updated_by,
        "bounds": {f: {"min": low, "max": high} for f, (low, high) in BOUNDS.items()},
        "defaults": {
            "access_token_minutes": 15,
            "refresh_token_days": 7,
            "max_sessions_per_person": 5,
            "min_password_length": 8,
            "lockout_minutes": DEFAULT_LOCKOUT_MINUTES,
        },
        "locked_users": _locked_users(tenant_id, policy.lockout_threshold is not None),
    }


def _clear_all_locks(conn, tenant_id: str) -> None:
    """With no lockout setting nothing is enforced, so no old lock may survive
    to come back to life the day the setting is switched on again."""
    execute(
        """UPDATE users SET failed_login_count = 0, locked_until = NULL
            WHERE tenant_id = %s AND (failed_login_count <> 0 OR locked_until IS NOT NULL)""",
        (tenant_id,), conn=conn,
    )


def _store(tenant_id: str, user_id: str, p: Policy) -> None:
    with transaction() as conn:
        # `password_max_age_since` restarts whenever the age limit changes (and
        # is empty when there is none): passwords that are already old get the
        # whole limit from the day it is set, instead of an instant lockout.
        execute(
            """INSERT INTO tenant_session_policies
                   (tenant_id, max_session_hours, idle_timeout_minutes, min_password_length,
                    require_mixed_case, require_symbol, password_max_age_days, password_max_age_since,
                    max_concurrent_sessions, lockout_threshold, lockout_minutes, updated_at, updated_by)
               VALUES (%(t)s, %(h)s, %(i)s, %(l)s, %(mc)s, %(sy)s, %(age)s,
                       CASE WHEN %(age)s::int IS NULL THEN NULL ELSE NOW() END,
                       %(cs)s, %(lt)s, %(lm)s, NOW(), %(u)s)
               ON CONFLICT (tenant_id) DO UPDATE SET
                   max_session_hours = EXCLUDED.max_session_hours,
                   idle_timeout_minutes = EXCLUDED.idle_timeout_minutes,
                   min_password_length = EXCLUDED.min_password_length,
                   require_mixed_case = EXCLUDED.require_mixed_case,
                   require_symbol = EXCLUDED.require_symbol,
                   password_max_age_days = EXCLUDED.password_max_age_days,
                   password_max_age_since = CASE
                       WHEN EXCLUDED.password_max_age_days IS NULL THEN NULL
                       WHEN tenant_session_policies.password_max_age_days
                            IS NOT DISTINCT FROM EXCLUDED.password_max_age_days
                           THEN tenant_session_policies.password_max_age_since
                       ELSE NOW() END,
                   max_concurrent_sessions = EXCLUDED.max_concurrent_sessions,
                   lockout_threshold = EXCLUDED.lockout_threshold,
                   lockout_minutes = EXCLUDED.lockout_minutes,
                   updated_at = NOW(),
                   updated_by = EXCLUDED.updated_by""",
            {"t": tenant_id, "h": p.max_session_hours, "i": p.idle_timeout_minutes,
             "l": p.min_password_length, "mc": p.require_mixed_case, "sy": p.require_symbol,
             "age": p.password_max_age_days, "cs": p.max_concurrent_sessions,
             "lt": p.lockout_threshold, "lm": p.lockout_minutes, "u": user_id},
            conn=conn,
        )
        if p.lockout_threshold is None:
            _clear_all_locks(conn, tenant_id)


def _record_changed(user: CurrentUser, changed: list[str]) -> None:
    if not changed:
        return
    record_event(
        user.tenant_id, user.user_id, "account.session_policy_changed",
        resource="session-policy", details={"settings": changed}, reason=REASON,
    )


# ── Handlers ─────────────────────────────────────────────────────────────────

@router.get("")
def get_policy(user: CurrentUser = Depends(require_admin)):
    return ok(_view(user.tenant_id))


@router.put("")
def put_policy(body: dict[str, Any] = Body(...), user: CurrentUser = Depends(require_admin)):
    wanted = parse_policy(body)
    stored = _load(user.tenant_id)
    before = stored[0] if stored else Policy()
    _store(user.tenant_id, user.user_id, wanted)
    # Never report a save that did not land.
    after = _load(user.tenant_id)
    if after is None or after[0] != wanted:
        raise AppError("session_policy_not_saved", "The policy could not be saved", status_code=500)
    _record_changed(user, before.changed_fields(wanted))
    return ok(_view(user.tenant_id))


@router.delete("")
def reset_policy(user: CurrentUser = Depends(require_admin)):
    stored = _load(user.tenant_id)
    before = stored[0] if stored else Policy()
    with transaction() as conn:
        execute("DELETE FROM tenant_session_policies WHERE tenant_id = %s", (user.tenant_id,), conn=conn)
        _clear_all_locks(conn, user.tenant_id)
    _record_changed(user, before.changed_fields(Policy()))
    return ok(_view(user.tenant_id))


@router.post("/unlock/{user_id}")
def unlock(user_id: str, user: CurrentUser = Depends(require_admin)):
    # Scoped to the caller's tenant in the statement itself: another tenant's
    # user id is simply not found.
    found = query_one(
        """SELECT email,
                  ((locked_until IS NOT NULL AND locked_until > NOW()) OR failed_login_count <> 0) AS was_locked
             FROM users WHERE id = %s AND tenant_id = %s""",
        (user_id, user.tenant_id),
    )
    if not found:
        raise AppError("user_not_found", "User not found", status_code=404)
    execute(
        "UPDATE users SET failed_login_count = 0, locked_until = NULL WHERE id = %s AND tenant_id = %s",
        (user_id, user.tenant_id),
    )
    was_locked = bool(found["was_locked"])
    if was_locked:
        record_event(
            user.tenant_id, user.user_id, "account.user_unlocked", resource=user_id,
            details={"email": found["email"]}, reason=REASON,
        )
    return ok({"user_id": user_id, "unlocked": was_locked})
