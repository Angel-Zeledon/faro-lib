"""Two-step sign-in management: enrollment, recovery codes and the tenant policy.

    GET  /mfa/status                       any signed-in user: own enrollment, codes left, tenant policy
    POST /mfa/enroll/begin                 a session, or an `enrollment_token`: new pending secret + otpauth URI
    POST /mfa/enroll/confirm               same: the first valid code activates it, returns the recovery codes ONCE
    POST /mfa/disable                      a session; re-auth with a code; refused while the tenant requires MFA
    POST /mfa/recovery-codes/regenerate    a session; re-auth with a code; replaces every code
    GET  /mfa/policy, PUT /mfa/policy      admin: who is enrolled; require MFA for the tenant
    POST /mfa/users/{user_id}/reset        admin: clear a locked-out person's enrollment

The sign-in half (the challenge, the code check, the token pair) is
`backend/api/v1/auth.py` + `backend/auth/mfa.py`; this module stores what that
half reads. Both use the same tables, the same TOTP algorithm, the same
recovery-code HMAC and the same Fernet key as the Rust routes they replaced, so
a person enrolled before the move keeps working.

Properties each route keeps:

* The secret is Fernet-encrypted under the key every other stored secret uses,
  recovery codes are stored as an HMAC, and neither the secret nor a code is
  ever logged or put in an audit row.
* Code guesses share the per-user `auth_rate_events` bucket `mfa:<user>` with
  the challenge verification (10 per 10 minutes), and an enrollment token
  allows 5 guesses in total.
* A TOTP time-step is accepted once (`last_used_step`, compare-and-set); a
  recovery code is burned by a compare-and-set on `used_at`.
* Requiring MFA is refused unless the acting admin is enrolled, so a tenant can
  never be locked out by its own policy; enabling it ends the sessions of
  password users who are not enrolled yet (they re-enter through the
  enrollment step of login).
* Social / enterprise sign-ins follow the identity provider's own MFA and are
  exempt; API keys are refused outright (internal tag `mfa`).
"""

from __future__ import annotations

import hashlib
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.security import HTTPAuthorizationCredentials
from pydantic import BaseModel, Field

from backend.activity.events import record_event
from backend.api.v1.auth import _check_rate
from backend.audit import note as audit_note
from backend.auth import mfa as mfa_svc
from backend.auth.guards import (
    CurrentUser, _BearerOrApiKey, get_current_user, require_admin_even_if_suspended, security,
)
from backend.auth.permissions import ensure_may_manage_user
from backend.db.connection import execute, query, query_one, transaction
from backend.errors import AppError
from backend.schemas.common import ok

router = APIRouter(prefix="/mfa", tags=["mfa"])


class _OptionalBearer(_BearerOrApiKey):
    """The credential if there is one. The enrollment routes also answer a
    person who has no session yet and holds an `enrollment_token` instead."""

    def __init__(self):
        super().__init__(auto_error=False)


_optional_security = _OptionalBearer()


# ── Errors ───────────────────────────────────────────────────────────────────

def _bad_code() -> AppError:
    return AppError("mfa_code_invalid", "Invalid or already used code.", status_code=401)


def _bad_challenge() -> AppError:
    return AppError(
        "mfa_challenge_invalid",
        "This sign-in step has expired or was already used. Sign in again.",
        status_code=401,
    )


def _unavailable() -> AppError:
    return AppError(
        "mfa_unavailable",
        "Two-step sign-in cannot store its secret: set INTEGRATIONS_SECRET_KEY or open "
        "the configuration panel once.",
        status_code=503,
    )


def _already_enrolled() -> AppError:
    return AppError(
        "mfa_already_enrolled", "Two-step sign-in is already on for this account.",
        status_code=409,
    )


def _not_enrolled() -> AppError:
    return AppError(
        "mfa_not_enrolled", "Two-step sign-in is not on for this account.", status_code=409,
    )


# ── Bodies ───────────────────────────────────────────────────────────────────

class CodeBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)


class EnrollBeginBody(BaseModel):
    enrollment_token: Optional[str] = Field(None, min_length=1, max_length=256)


class EnrollConfirmBody(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    enrollment_token: Optional[str] = Field(None, min_length=1, max_length=256)


class PolicyBody(BaseModel):
    required: bool


# ── Shared plumbing ──────────────────────────────────────────────────────────

def _token_hash(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()


def _mfa_row(user_id: str) -> Optional[dict]:
    return query_one(
        "SELECT secret_enc, status, last_used_step FROM user_mfa WHERE user_id = %s",
        (user_id,),
    )


def _is_active(user_id: str) -> bool:
    row = _mfa_row(user_id)
    return bool(row and row["status"] == "active")


def _tenant_requires(tenant_id: str) -> bool:
    return mfa_svc.tenant_requires_mfa(tenant_id)


def _recovery_remaining(user_id: str) -> int:
    return mfa_svc.recovery_codes_remaining(user_id)


def _user_email(user_id: str, tenant_id: str) -> Optional[tuple[str, str]]:
    row = query_one(
        "SELECT email, status FROM users WHERE id = %s AND tenant_id = %s",
        (user_id, tenant_id),
    )
    return (row["email"], row["status"] or "active") if row else None


def _decrypt(row: dict) -> str:
    try:
        return mfa_svc._secret(row)
    except mfa_svc.SecretUnreadable:
        raise _unavailable() from None


def _encrypt(secret: str) -> str:
    try:
        return mfa_svc.encrypt_secret(secret)
    except mfa_svc.SecretUnreadable:
        raise _unavailable() from None


def _rate(user_id: str) -> None:
    _check_rate(f"mfa:{user_id}", max_attempts=10, window_secs=600)


def _verify_second_factor(user_id: str, code: str) -> Optional[str]:
    try:
        return mfa_svc.verify_second_factor(user_id, code)
    except mfa_svc.SecretUnreadable:
        raise _unavailable() from None


def _reauth(user: CurrentUser, code: str) -> None:
    """Re-authentication for a sensitive change: rate-limited, then a valid code."""
    _rate(user.user_id)
    if _verify_second_factor(user.user_id, code) is None:
        raise _bad_code()


class _Actor:
    __slots__ = ("user_id", "tenant_id", "token_hash", "session")

    def __init__(self, user_id, tenant_id, token_hash=None, session=None):
        self.user_id, self.tenant_id = user_id, tenant_id
        self.token_hash, self.session = token_hash, session


async def _resolve_actor(
    request: Request, credentials: Optional[HTTPAuthorizationCredentials],
    enrollment_token: Optional[str], *, spend_attempt: bool,
) -> _Actor:
    """A signed-in session, or the enrollment token a user the tenant requires
    to enrol receives at login instead of a session."""
    if enrollment_token:
        digest = _token_hash(enrollment_token)
        if spend_attempt:
            row = query_one(
                """UPDATE mfa_challenges SET attempts = attempts + 1
                    WHERE token_hash = %s AND purpose = 'enroll' AND consumed_at IS NULL
                      AND expires_at > NOW() AND attempts < %s
                RETURNING user_id, tenant_id""",
                (digest, mfa_svc.CHALLENGE_MAX_ATTEMPTS),
            )
        else:
            row = query_one(
                """SELECT user_id, tenant_id FROM mfa_challenges
                    WHERE token_hash = %s AND purpose = 'enroll' AND consumed_at IS NULL
                      AND expires_at > NOW() AND attempts < %s""",
                (digest, mfa_svc.CHALLENGE_MAX_ATTEMPTS),
            )
        if not row:
            raise _bad_challenge()
        found = _user_email(row["user_id"], row["tenant_id"])
        if not found or found[1] != "active":
            raise _bad_challenge()
        return _Actor(row["user_id"], row["tenant_id"], token_hash=digest)
    if credentials is None:
        # No credential at all: answer exactly what any signed-in route does.
        credentials = await security(request)
    user = get_current_user(request, credentials)
    return _Actor(user.user_id, user.tenant_id, session=user)


def _store_recovery_codes(conn, user_id: str, tenant_id: str, codes: list[str]) -> None:
    execute("DELETE FROM user_mfa_recovery_codes WHERE user_id = %s", (user_id,), conn=conn)
    for code in codes:
        execute(
            "INSERT INTO user_mfa_recovery_codes (user_id, tenant_id, code_hash) VALUES (%s, %s, %s)",
            (user_id, tenant_id, mfa_svc.recovery_code_hash(code)),
            conn=conn,
        )


# ── GET /mfa/status ──────────────────────────────────────────────────────────

@router.get("/status")
def status(user: CurrentUser = Depends(get_current_user)):
    row = _mfa_row(user.user_id)
    enrolled = bool(row and row["status"] == "active")
    pending = bool(row and row["status"] == "pending")
    required = _tenant_requires(user.tenant_id)
    return ok({
        "enrolled": enrolled,
        "pending": pending,
        "recovery_codes_remaining": _recovery_remaining(user.user_id) if enrolled else 0,
        "required_by_tenant": required,
        "can_disable": enrolled and not required,
    })


# ── POST /mfa/enroll/begin ───────────────────────────────────────────────────

@router.post("/enroll/begin")
async def enroll_begin(
    request: Request, body: Optional[EnrollBeginBody] = None,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_security),
):
    actor = await _resolve_actor(
        request, credentials, body.enrollment_token if body else None, spend_attempt=False,
    )
    if _is_active(actor.user_id):
        raise _already_enrolled()
    found = _user_email(actor.user_id, actor.tenant_id)
    if not found:
        raise AppError("user_not_found", "User not found", status_code=404)
    email = found[0]
    secret = mfa_svc.generate_secret()
    enc = _encrypt(secret)
    # A repeated "begin" replaces the pending secret; an active row is never
    # touched (the WHERE), even if two requests race.
    changed = query(
        """INSERT INTO user_mfa (user_id, tenant_id, secret_enc, status, last_used_step, created_at, confirmed_at)
           VALUES (%s, %s, %s, 'pending', NULL, NOW(), NULL)
           ON CONFLICT (user_id) DO UPDATE
              SET secret_enc = EXCLUDED.secret_enc, status = 'pending', last_used_step = NULL,
                  created_at = NOW(), confirmed_at = NULL
            WHERE user_mfa.status <> 'active'
        RETURNING user_id""",
        (actor.user_id, actor.tenant_id, enc),
    )
    if not changed:
        raise _already_enrolled()
    return ok({
        "secret": secret,
        "otpauth_uri": mfa_svc.otpauth_uri(mfa_svc.ISSUER, email, secret),
        "issuer": mfa_svc.ISSUER,
        "account": email,
        "digits": mfa_svc.DIGITS,
        "period": mfa_svc.PERIOD_SECONDS,
    })


# ── POST /mfa/enroll/confirm ─────────────────────────────────────────────────

@router.post("/enroll/confirm")
async def enroll_confirm(
    request: Request, body: EnrollConfirmBody,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_security),
):
    # The enrollment token spends one of its five guesses on every call.
    actor = await _resolve_actor(
        request, credentials, body.enrollment_token, spend_attempt=True,
    )
    _rate(actor.user_id)

    row = _mfa_row(actor.user_id)
    if not row:
        raise AppError("mfa_enrollment_not_started", "Start the enrollment first.", status_code=409)
    if row["status"] != "pending":
        raise _already_enrolled()
    secret = _decrypt(row)
    step = mfa_svc.matching_step(secret, body.code, last_used_step=None)
    if step is None:
        raise _bad_code()
    codes = mfa_svc.generate_recovery_codes()

    with transaction() as conn:
        # Compare-and-set on the status: two confirms cannot both activate and
        # each hand out a different set of recovery codes.
        activated = query(
            """UPDATE user_mfa SET status = 'active', confirmed_at = NOW(), last_used_step = %s
                WHERE user_id = %s AND status = 'pending' RETURNING user_id""",
            (step, actor.user_id), conn=conn,
        )
        if len(activated) != 1:
            raise _already_enrolled()
        _store_recovery_codes(conn, actor.user_id, actor.tenant_id, codes)
        if actor.token_hash:
            execute(
                "UPDATE mfa_challenges SET consumed_at = NOW() WHERE token_hash = %s AND consumed_at IS NULL",
                (actor.token_hash,), conn=conn,
            )

    record_event(actor.tenant_id, actor.user_id, "account.mfa_enrolled", resource=actor.user_id)
    return ok({
        "enrolled": True,
        "recovery_codes": codes,
        # An enrollment token is not a session: the person signs in again.
        "sign_in_again": actor.session is None,
    })


# ── POST /mfa/disable ────────────────────────────────────────────────────────

@router.post("/disable")
def disable(body: CodeBody, user: CurrentUser = Depends(get_current_user)):
    if not _is_active(user.user_id):
        raise _not_enrolled()
    if _tenant_requires(user.tenant_id):
        raise AppError(
            "mfa_required_by_tenant",
            "Your organization requires two-step sign-in, so it cannot be turned off.",
            status_code=403,
        )
    _reauth(user, body.code)
    with transaction() as conn:
        execute("DELETE FROM user_mfa_recovery_codes WHERE user_id = %s", (user.user_id,), conn=conn)
        execute("DELETE FROM user_mfa WHERE user_id = %s", (user.user_id,), conn=conn)
    record_event(
        user.tenant_id, user.user_id, "account.mfa_disabled", resource=user.user_id,
        reason="mfa_disabled_by_the_user",
    )
    return ok({"enrolled": False})


# ── POST /mfa/recovery-codes/regenerate ──────────────────────────────────────

@router.post("/recovery-codes/regenerate")
def regenerate_codes(body: CodeBody, user: CurrentUser = Depends(get_current_user)):
    if not _is_active(user.user_id):
        raise _not_enrolled()
    _reauth(user, body.code)
    codes = mfa_svc.generate_recovery_codes()
    with transaction() as conn:
        _store_recovery_codes(conn, user.user_id, user.tenant_id, codes)
    record_event(
        user.tenant_id, user.user_id, "account.mfa_recovery_codes_regenerated",
        resource=user.user_id,
    )
    return ok({"recovery_codes": codes})


# ── GET / PUT /mfa/policy ────────────────────────────────────────────────────

@router.get("/policy")
def get_policy(user: CurrentUser = Depends(require_admin_even_if_suspended)):
    required = _tenant_requires(user.tenant_id)
    rows = query(
        """SELECT u.id, u.email, u.full_name, u.role,
                  EXISTS (SELECT 1 FROM user_mfa m WHERE m.user_id = u.id AND m.status = 'active') AS enrolled
             FROM users u
            WHERE u.tenant_id = %s AND COALESCE(u.status, 'active') NOT IN ('inactive', 'suspended')
            ORDER BY u.email
            LIMIT 1000""",
        (user.tenant_id,),
    )
    users = [
        {"id": r["id"], "email": r["email"], "full_name": r["full_name"],
         "role": r["role"], "enrolled": bool(r["enrolled"])}
        for r in rows
    ]
    return ok({
        "required": required,
        "enrolled_users": sum(1 for u in users if u["enrolled"]),
        "total_users": len(users),
        "users": users,
    })


@router.put("/policy")
def put_policy(request: Request, body: PolicyBody, user: CurrentUser = Depends(require_admin_even_if_suspended)):
    required = body.required
    was = _tenant_requires(user.tenant_id)
    if required and not _is_active(user.user_id):
        # A policy that locks its own author out helps nobody.
        raise AppError(
            "mfa_admin_not_enrolled",
            "Turn on two-step sign-in for your own account before requiring it for everyone.",
            status_code=409,
        )
    ended_sessions = 0
    if was != required:
        with transaction() as conn:
            execute("UPDATE tenants SET mfa_required = %s WHERE id = %s",
                    (required, user.tenant_id), conn=conn)
            if required:
                # Password users who are not enrolled yet lose their sessions, so
                # the requirement binds now and not when their refresh token
                # finally expires; they come back through the enrollment step.
                # People who sign in through an identity provider are exempt.
                ids = [r["id"] for r in query(
                    """UPDATE users SET sessions_invalid_before = NOW()
                        WHERE tenant_id = %s AND has_password = TRUE
                          AND NOT EXISTS (SELECT 1 FROM user_mfa m
                                           WHERE m.user_id = users.id AND m.status = 'active')
                    RETURNING id""",
                    (user.tenant_id,), conn=conn,
                )]
                ended_sessions = len(ids)
                execute("DELETE FROM refresh_tokens WHERE user_id = ANY(%s)", (ids,), conn=conn)
        record_event(
            user.tenant_id, user.user_id, "account.mfa_policy_changed",
            details={"mfa_required": required}, reason="changed_by_an_account_admin",
        )
    audit_note(request, before={"mfa_required": was}, after={"mfa_required": required})
    return ok({"required": required, "sessions_ended": ended_sessions})


# ── POST /mfa/users/{user_id}/reset ──────────────────────────────────────────

@router.post("/users/{user_id}/reset")
def reset_user(user_id: str, request: Request, admin: CurrentUser = Depends(require_admin_even_if_suspended)):
    # Tenant-scoped: another tenant's user is "not found", never "forbidden".
    found = _user_email(user_id, admin.tenant_id)
    if not found:
        raise AppError("user_not_found", "User not found", status_code=404)
    email = found[0]
    if user_id == admin.user_id:
        raise AppError(
            "mfa_reset_self_refused",
            "Use your own recovery code or the disable option to change your own second factor.",
            status_code=400,
        )
    # A restricted admin (custom role) may not strip the second factor of
    # somebody whose powers exceed their own: the role routes' rule.
    ensure_may_manage_user(admin.tenant_id, admin.user_id, user_id)
    if _mfa_row(user_id) is None:
        raise _not_enrolled()
    with transaction() as conn:
        execute("DELETE FROM user_mfa_recovery_codes WHERE user_id = %s", (user_id,), conn=conn)
        execute("DELETE FROM user_mfa WHERE user_id = %s", (user_id,), conn=conn)
        # A reset is for a lost device. Whatever session is open under that
        # account may belong to whoever holds it, so it ends too.
        execute("DELETE FROM refresh_tokens WHERE user_id = %s", (user_id,), conn=conn)
        execute("UPDATE users SET sessions_invalid_before = NOW() WHERE id = %s AND tenant_id = %s",
                (user_id, admin.tenant_id), conn=conn)
        execute("DELETE FROM mfa_challenges WHERE user_id = %s", (user_id,), conn=conn)
    record_event(
        admin.tenant_id, admin.user_id, "account.mfa_reset", resource=user_id,
        details={"email": email}, reason="mfa_reset_by_an_account_admin",
    )
    audit_note(request, target_id=user_id, label=email,
               before={"mfa": "enrolled"}, after={"mfa": "reset"})
    return ok({"reset": user_id})
