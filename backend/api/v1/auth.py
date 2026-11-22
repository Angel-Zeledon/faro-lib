"""
Auth routes: signup, login, refresh, verify-email, forgot/reset password.
"""

import hashlib
import hmac
import logging
import random
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import APIRouter, Depends, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_security = HTTPBearer(auto_error=False)

from backend.auth.jwt_handler import (
    access_token_ttl_seconds, create_access_token, create_refresh_token,
    create_email_verification_token, create_signed_token, decode_token, hash_token,
)
from backend.auth.password import validate_strength
from backend.config import settings
from backend.db.connection import execute, query_one
from backend.errors import AppError
from backend.schemas.auth import (
    ForgotPasswordRequest, ForgotPasswordVerifyRequest,
    LoginRequest, MfaVerifyRequest, RefreshRequest,
    ResendVerificationRequest, ResetPasswordRequest, SignupRequest,
    VerifyEmailRequest,
)
from backend.schemas.common import ok
from backend.tenants.service import create_tenant, delete_empty_tenant
from backend.users import service as user_svc
from backend.users.terms import TERMS_VERSION

router = APIRouter(prefix="/auth", tags=["auth"])
log = logging.getLogger(__name__)

# ── Rate limiter ───────────────────────────────────────────────────────────────
# Primary store is Postgres (auth_rate_events) so the window survives restarts
# and is shared across workers/instances. The in-memory deque is only a fallback
# for when the DB is unreachable — in that case limiting is per-process again,
# which is still better than no limiting at all.
_rate_lock    = Lock()
_rate_buckets: dict[str, deque] = defaultdict(deque)

def _check_rate(key: str, max_attempts: int, window_secs: int) -> None:
    """Raise 429 if `key` has exceeded `max_attempts` in the last `window_secs`."""
    if settings.testing_mode:
        return  # testing mode: auth rate limiting disabled

    allowed: bool | None = None
    try:
        execute(
            "DELETE FROM auth_rate_events WHERE key = %s AND created_at < NOW() - make_interval(secs => %s)",
            (key, window_secs),
        )
        row = query_one("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s", (key,))
        n = int(row["n"]) if row else 0
        allowed = n < max_attempts
        if allowed:
            execute("INSERT INTO auth_rate_events (key) VALUES (%s)", (key,))
    except Exception:
        allowed = None  # DB unavailable/mocked → fall back to in-memory window

    if allowed is None:
        now = time.monotonic()
        with _rate_lock:
            dq = _rate_buckets[key]
            while dq and dq[0] < now - window_secs:
                dq.popleft()
            allowed = len(dq) < max_attempts
            if allowed:
                dq.append(now)

    if not allowed:
        raise AppError(
            "too_many_attempts",
            "Too many attempts. Please try again later.",
            status_code=429,
        )


def _reject_weak_password(password: str, tenant_id: str | None = None) -> None:
    """Guard every password entry point with one localizable code.

    ``validate_strength`` returns an English sentence per broken rule; the user
    must read this in their own language, so the rules travel as a single stable
    code and the frontend renders the full requirement list from
    ``errors.password_invalid``. The English sentence stays as the fallback
    ``message`` (and in the ``rule`` param) for clients with no mapping.

    ``tenant_id`` adds the tenant's own password policy on top (minimum length,
    mixed case, a symbol) as ``password_policy``. A path that has no tenant yet
    (signup creates it) passes none: the product rules are all there is.
    """
    valid, msg = validate_strength(password)
    if not valid:
        raise AppError("password_invalid", msg, status_code=400, params={"rule": msg})
    from backend.auth.session_policy import reject_password_against_policy
    reject_password_against_policy(password, tenant_id)


def _lookup_email(email: str) -> dict | None:
    """Find tenant_id + user_id for a global email (users.email is UNIQUE)."""
    return query_one(
        "SELECT id AS user_id, tenant_id FROM users WHERE email = %s",
        (email.lower().strip(),),
    )


def _hash_code(code: str) -> str:
    return hmac.new(settings.secret_key.encode(), code.encode(), hashlib.sha256).hexdigest()


# A 6-digit OTP has 10^6 combinations; keeping the window short and burning the
# code after a few wrong guesses is what makes brute force infeasible.
from backend.config import OTP_EXPIRE_MINUTES as _OTP_EXPIRE_MINUTES
_OTP_MAX_ATTEMPTS   = 5


def _issue_reset_otp(user_id: str, tenant_id: str) -> str:
    """Generate a 6-digit OTP for password reset (purpose='reset', lives OTP_EXPIRE_MINUTES)."""
    code = f"{random.SystemRandom().randint(0, 999999):06d}"
    execute(
        "DELETE FROM pw_change_codes WHERE user_id = %s AND purpose = 'reset' AND used = FALSE",
        (user_id,),
    )
    execute(
        """INSERT INTO pw_change_codes (id, user_id, tenant_id, code_hash, expires_at, purpose)
           VALUES (gen_random_uuid()::text, %s, %s, %s, %s, 'reset')""",
        (user_id, tenant_id, _hash_code(code),
         datetime.now(timezone.utc) + timedelta(minutes=_OTP_EXPIRE_MINUTES)),
    )
    return code


# ── Endpoints ──────────────────────────────────────────────────────────────

@router.post("/signup", status_code=status.HTTP_201_CREATED)
async def signup(body: SignupRequest, request: Request):
    # Each signup creates a tenant and mails a stranger in the product's name;
    # without a ceiling a script could do both without end.
    from backend.api.v1.trial import _client_address
    _check_rate(f"signup:{_client_address(request)}",
                max_attempts=10, window_secs=3600)
    # First, before anything is created: an account nobody agreed to the terms
    # of is not one we should hold data for.
    if body.accept_terms is not True:
        raise AppError(
            "terms_not_accepted",
            "You must accept the Terms of Service and the Privacy Policy to create an account.",
            status_code=400,
        )

    _reject_weak_password(body.password)

    if _lookup_email(body.email):
        raise AppError(
            "email_already_registered", "Email already registered", status_code=409,
        )

    # A number already VERIFIED by someone else authenticates the inbound
    # WhatsApp bot as that person — signup must not be able to claim it.
    #
    # The check covers any holder, not just a verified one, because that is what
    # the database enforces: `users_whatsapp_number_uniq` is unique over every
    # non-null number. While this only rejected verified holders, a signup
    # reusing an unverified number sailed past the guard and died on the index
    # with an unhandled UniqueViolation — a 500 where the person needed to be
    # told the number was taken.
    from backend.whatsapp.identity import normalize_phone

    phone = normalize_phone(body.whatsapp_number)
    if query_one("SELECT id FROM users WHERE whatsapp_number = %s", (phone,)):
        raise AppError(
            "whatsapp_number_taken",
            "This WhatsApp number is already linked to another account",
            status_code=409,
        )

    tenant = create_tenant(body.tenant_name)
    # The tenant row exists before its first user does, so anything that stops
    # the user being created strands an empty tenant that nobody can ever log
    # into — and the guards above are checks, not locks, so two simultaneous
    # signups can still collide on the index. Undo the tenant and report the
    # collision the same way the pre-check does.
    try:
        user = user_svc.create_user(
            tenant_id=tenant["id"],
            email=body.email,
            password=body.password,
            role="admin",
            full_name=body.full_name,
            whatsapp_number=phone,
            terms_version=TERMS_VERSION,
        )
    except Exception as exc:
        delete_empty_tenant(tenant["id"])
        if "users_whatsapp_number_uniq" in str(exc):
            raise AppError(
                "whatsapp_number_taken",
                "This WhatsApp number is already linked to another account",
                status_code=409,
            )
        if "users_email" in str(exc) or "email" in str(exc).lower():
            raise AppError(
                "email_already_registered", "Email already registered",
                status_code=409,
            )
        raise

    verify_token = create_email_verification_token(
        user["id"], tenant["id"], body.email, expires_minutes=60 * 24,
    )
    verify_url = f"{settings.frontend_url}/verify-email?token={verify_token}"
    from backend.notifications import email as email_mod
    from backend.notifications.email import send_verification_email
    email_sent = send_verification_email(body.email, body.full_name or "", verify_url)
    log.info("[signup] user=%s email_sent=%s", user["id"], email_sent)

    return ok({
        "user": user,
        "tenant": {"id": tenant["id"], "name": tenant["name"]},
        "email_sent": email_sent,
        # Stable code, not prose: the UI renders the Spanish (CLAUDE.md). Without
        # it a signup with no mail transport still told the user to go check
        # their inbox for a link that was never generated a delivery attempt.
        "email_error": None if email_sent else email_mod.failure_reason(),
        # Honest fallback: when the installation has NO mail transport, hand
        # the link straight to the person who just created the account — the
        # alternative is an account nobody, including its owner, can activate.
        # Only then: with a transport configured, a send can be MADE to fail
        # (exhaust the provider's quota, then sign up with someone else's
        # address), and the link on screen would "verify" an inbox the caller
        # never read. A transient failure is retried with resend-verification.
        "verify_url": (verify_url if not email_sent
                       and email_mod.failure_reason() == "not_configured"
                       else None),
        "message": (
            "Account created. Check your email to verify."
            if email_sent else
            "Account created but verification email could not be sent. "
            "Use the verification link returned with this response."
        ),
    })


@router.post("/verify-email")
async def verify_email(body: VerifyEmailRequest):
    # Expired and malformed collapse into one code on purpose: the user's next
    # step is identical (request a new link), and `str(e)` is jwt's own English.
    try:
        payload = decode_token(body.token)
    except ValueError as e:
        raise AppError("verification_token_invalid", str(e), status_code=400)

    if payload.get("purpose") != "email_verify":
        raise AppError(
            "verification_token_invalid", "Invalid token purpose", status_code=400,
        )

    # The link proves control of ONE address: the one it was mailed to. It is
    # refused once the account's address is a different one (see
    # jwt_handler.create_email_verification_token), and burned on use so a
    # copy left in a mailbox or a proxy log cannot re-verify a later address.
    from backend.auth.blocklist import is_revoked, revoke

    target = user_svc.get_user(payload.get("tenant_id", ""), payload.get("sub", ""))
    token_email = (payload.get("email") or "").strip().lower()
    if (not target or not token_email
            or (target.get("email") or "").strip().lower() != token_email):
        raise AppError(
            "verification_token_invalid",
            "This link is for a different address", status_code=400,
        )
    jti = payload.get("jti")
    if jti and is_revoked(jti):
        # The same link opened twice — a double click, a reload, a mail
        # scanner that followed it first, React's dev double effect — for an
        # address it already verified: that is a success, not an error page
        # telling the user the link is broken. Anything else is a replay.
        if target.get("email_verified"):
            return ok({"message": "Email verified. You can now log in."})
        raise AppError(
            "verification_token_invalid", "This link was already used",
            status_code=400,
        )

    user_svc.mark_verified(payload["tenant_id"], payload["sub"])
    if jti and payload.get("exp"):
        revoke(jti, datetime.fromtimestamp(payload["exp"], tz=timezone.utc))
    return ok({"message": "Email verified. You can now log in."})


@router.post("/resend-verification")
async def resend_verification(body: ResendVerificationRequest):
    """Re-send the verification link. The only self-service escape from a
    verification mail that never arrived (spam is routine on @hotmail/@yahoo).

    Rate limited, and the response is deliberately identical for an unknown
    address, an already-verified one and a real resend — same anti-enumeration
    criterion as ``forgot-password`` below. The outcome goes to the log only.
    """
    email = body.email.lower().strip()
    # Rate first, before the lookup, so a hit costs the same for every address.
    _check_rate(f"resend-verify:{email}", max_attempts=3, window_secs=900)

    entry = _lookup_email(email)
    if entry:
        user = user_svc.get_user(entry["tenant_id"], entry["user_id"])
        if user and not user.get("email_verified"):
            verify_token = create_email_verification_token(
                user["id"], entry["tenant_id"], user["email"],
                expires_minutes=60 * 24,
            )
            verify_url = f"{settings.frontend_url}/verify-email?token={verify_token}"
            from backend.notifications.email import send_verification_email
            sent = send_verification_email(
                user["email"], (user.get("full_name") or "").strip(), verify_url,
            )
            log.info("[resend-verification] user=%s sent=%s", user["id"], sent)
        else:
            log.info("[resend-verification] no-op for email=%s (already verified)", email)
    else:
        log.info("[resend-verification] no-op for unknown email=%s", email)

    return ok({
        "message": "If the account exists and is not verified, "
                   "a verification link has been sent.",
    })


@router.post("/login")
async def login(body: LoginRequest, request: Request):
    _check_rate(f"login:{body.email.lower()}", max_attempts=5, window_secs=300)
    entry = _lookup_email(body.email)
    if not entry:
        # Unknown address and wrong password share one code deliberately —
        # distinguishing them would make login an account-enumeration oracle.
        raise AppError("invalid_credentials", "Invalid credentials", status_code=401)

    # A company that made single sign-on mandatory for this address's domain has
    # no password door. Refused BEFORE the password is looked at, so a correct
    # one proves nothing and the answer does not depend on it; the same fact is
    # public at /auth/sso/discover, so this reveals nothing new.
    from backend.auth.sso import service as sso_service
    if sso_service.enforced_for(entry["tenant_id"], body.email):
        raise AppError(
            "sso_required",
            "Your company requires signing in with its identity provider.",
            status_code=403,
        )

    # The tenant's session policy, None for every tenant that set nothing (the
    # common case: one read, then the login below is unchanged). A locked
    # account is refused BEFORE the password is looked at.
    from backend.auth import session_policy
    policy = session_policy.get_policy(entry["tenant_id"])
    session_policy.refuse_if_locked(entry["tenant_id"], entry["user_id"], policy)

    user = user_svc.verify_credentials(entry["tenant_id"], body.email, body.password)
    if not user:
        session_policy.record_failed_login(entry["tenant_id"], entry["user_id"], policy)
        raise AppError("invalid_credentials", "Invalid credentials", status_code=401)
    session_policy.clear_failed_logins(entry["tenant_id"], entry["user_id"], policy)

    # A trial account between its end and the hourly reaper. After the
    # password matched, so it says nothing to somebody guessing addresses.
    from backend.tenants.service import get_tenant
    from backend.trial.service import is_expired_trial
    if is_expired_trial(get_tenant(entry["tenant_id"])):
        raise AppError(
            "trial_account_expired",
            "This trial account has ended. Start a new one from the home page.",
            status_code=403,
        )

    # An unverified address no longer blocks the login. It travels in the token
    # instead (`email_verified` claim), and backend/auth/guards.py demands
    # verification only on the actions that reach outside the tenant. Refusing
    # here stranded anyone whose verification mail landed in spam — with no
    # self-service way out and nothing of the product seen.
    email_verified = bool(user.get("email_verified"))

    # The tenant's IP allowlist, after the password matched (so a refusal tells
    # nobody guessing addresses which tenants filter by network).
    from backend.ip_allowlist import service as ip_allowlist
    ip_allowlist.enforce(request, entry["tenant_id"], user["id"])

    user_status = user.get("status", "active")
    if user_status != "active":
        if user_status == "pending_confirmation":
            raise AppError(
                "account_pending_confirmation",
                "Account pending email verification. Check your inbox.",
                status_code=403,
            )
        raise AppError(
            "account_not_active",
            "Account is not active. Contact your administrator.",
            status_code=403,
            params={"status": user_status},
        )

    # After the password matched and the account is active: an expired password
    # says nothing to somebody guessing, and the person can reset it right away.
    expired = session_policy.password_age_refusal(user, policy)
    if expired is not None:
        raise expired

    # Second factor. Only this password door asks for it: social and
    # enterprise sign-ins carry the identity provider's own proof (and policy)
    # and never reach here; API keys are machine credentials. A user with an
    # active enrollment, or in a tenant that REQUIRES MFA, gets no session yet:
    # the answer is a challenge, and `/auth/mfa/verify` mints the tokens.
    from backend.auth import mfa as mfa_svc
    if mfa_svc.active_enrollment(user["id"]):
        raw, ttl = mfa_svc.create_challenge(user["id"], user["tenant_id"], mfa_svc.PURPOSE_LOGIN)
        return ok({
            "mfa_required": True,
            "mfa_token": raw,
            "methods": ["totp", "recovery_code"],
            "expires_in": ttl,
        })
    if mfa_svc.tenant_requires_mfa(user["tenant_id"]):
        raw, ttl = mfa_svc.create_challenge(user["id"], user["tenant_id"], mfa_svc.PURPOSE_ENROLL)
        return ok({
            "mfa_enrollment_required": True,
            "enrollment_token": raw,
            "expires_in": ttl,
        })

    return ok(_complete_login(user, email_verified))


def _complete_login(user: dict, email_verified: bool) -> dict:
    """Stamp the login and mint the token pair. The one place that does it for
    the password door, with or without a second factor in front."""
    user_svc.update_last_login(user["tenant_id"], user["id"])

    access_token = create_access_token(
        user["id"], user["tenant_id"], user["role"], email_verified=email_verified,
    )
    raw_refresh, hashed_refresh = create_refresh_token()
    user_svc.add_refresh_token(user["tenant_id"], user["id"], hashed_refresh)

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": access_token_ttl_seconds(),
        "user": {
            "id": user["id"],
            "email": user["email"],
            "full_name": user.get("full_name"),
            "role": user["role"],
            "tenant_id": user["tenant_id"],
            # The UI needs it to explain why an outward action is unavailable
            # and to offer the resend, without decoding the token itself.
            "email_verified": email_verified,
        },
    }


@router.post("/mfa/verify")
async def mfa_verify(body: MfaVerifyRequest):
    """Second step of a password login: the challenge token plus a code.

    The code is a 6-digit authenticator code or a recovery code. Throttled the
    way the reset OTP is: per-user in `auth_rate_events`, and per challenge by
    an atomic attempt counter (five guesses, then the challenge is dead and the
    user signs in again, which is itself rate limited).
    """
    from backend.auth import mfa as mfa_svc

    challenge = mfa_svc.claim_attempt(body.mfa_token, mfa_svc.PURPOSE_LOGIN)
    if not challenge:
        raise AppError(
            "mfa_challenge_invalid",
            "This sign-in step has expired or was already used. Sign in again.",
            status_code=401,
        )
    _check_rate(f"mfa:{challenge['user_id']}", max_attempts=10, window_secs=600)

    method = mfa_svc.verify_second_factor(challenge["user_id"], body.code)
    if method is None:
        raise AppError("mfa_code_invalid", "Invalid or already used code.", status_code=401)
    if not mfa_svc.consume(challenge["token_hash"]):
        # Two requests raced with this token and the other one won.
        raise AppError(
            "mfa_challenge_invalid",
            "This sign-in step has expired or was already used. Sign in again.",
            status_code=401,
        )

    user = query_one("SELECT * FROM users WHERE id = %s", (challenge["user_id"],))
    if not user:
        raise AppError("mfa_challenge_invalid", "Account no longer exists.", status_code=401)
    # State may have changed in the few minutes between the password and the
    # code: re-check what the password step checked.
    if (user.get("status") or "active") != "active":
        raise AppError(
            "account_not_active",
            "Account is not active. Contact your administrator.",
            status_code=403,
            params={"status": user.get("status") or ""},
        )
    from backend.tenants.service import get_tenant
    from backend.trial.service import is_expired_trial
    if is_expired_trial(get_tenant(user["tenant_id"])):
        raise AppError(
            "trial_account_expired",
            "This trial account has ended. Start a new one from the home page.",
            status_code=403,
        )

    if method == "recovery":
        from backend.activity.events import record_event
        record_event(
            user["tenant_id"], user["id"], "account.mfa_recovery_code_used",
            details={"remaining": mfa_svc.recovery_codes_remaining(user["id"])},
            reason="recovery_code_used_to_sign_in",
        )

    return ok(_complete_login(user, bool(user.get("email_verified"))))


@router.post("/refresh")
async def refresh(body: RefreshRequest, request: Request):
    token_hash = hash_token(body.refresh_token)
    user = user_svc.validate_refresh_token(token_hash)
    if not user:
        raise AppError(
            "refresh_token_invalid", "Invalid or expired refresh token", status_code=401,
        )
    # Deactivation deletes the refresh tokens, but a status an admin sets by
    # other means (suspended, back to pending) must not leave a session that
    # renews itself: an account that may not sign in may not renew either.
    if (user.get("status") or "active") != "active":
        raise AppError(
            "account_not_active",
            "Account is not active. Contact your administrator.",
            status_code=401,
            params={"status": user.get("status") or ""},
        )
    from backend.tenants.service import get_tenant
    from backend.trial.service import is_expired_trial
    if is_expired_trial(get_tenant(user["tenant_id"])):
        raise AppError(
            "trial_account_expired",
            "This trial account has ended. Start a new one from the home page.",
            status_code=401,
        )

    # A session opened inside the office must not keep renewing outside it.
    from backend.ip_allowlist import service as ip_allowlist
    ip_allowlist.enforce(request, user["tenant_id"], user["id"])
    # The tenant's maximum session length and idle timeout: a session past
    # either cannot be renewed (and its refresh token is deleted).
    from backend.auth import session_policy
    session_policy.enforce_refresh(user, token_hash)

    # Re-read from the row, not from the old token: a user who verifies mid
    # session gets the full-access claim on their next refresh (≤15 min) with
    # no re-login, and a re-issued token can never upgrade itself.
    started = user.get("session_started_at")
    access_token = create_access_token(
        user["id"], user["tenant_id"], user["role"],
        email_verified=bool(user.get("email_verified")),
        # The new token must still know when the SESSION began (its own `iat`
        # is now), or a maximum session length could be renewed forever.
        session_started_at=started.timestamp() if started else None,
    )
    return ok({
        "access_token": access_token,
        "token_type": "bearer",
        "expires_in": access_token_ttl_seconds(),
        "email_verified": bool(user.get("email_verified")),
    })


@router.post("/forgot-password")
async def forgot_password(body: ForgotPasswordRequest):
    # Rate first, before the lookup, so a hit costs the same for every address
    # (same criterion as resend-verification). Unlimited, each call mailed the
    # victim AND replaced their pending code: a mail bomb, a way to keep the
    # real owner from ever finishing a reset, and fresh codes to guess against.
    _check_rate(f"forgot:{str(body.email).lower().strip()}",
                max_attempts=3, window_secs=900)
    entry = _lookup_email(body.email)
    if entry:
        code = _issue_reset_otp(entry["user_id"], entry["tenant_id"])
        from backend.notifications.email import send_password_reset_otp
        sent = send_password_reset_otp(body.email, code)
        log.info("[forgot-password] OTP issued for email=%s sent=%s", body.email, sent)

    # Deliberately never reports delivery: the response is identical for an
    # unknown address, and leaking "sent/not sent" would turn this into an
    # account-enumeration oracle. The outcome goes to the server log only.
    # The code's lifetime is the same for every address, so it leaks nothing,
    # and the screen prints it instead of a "15 minutes" of its own.
    return ok({
        "message": "If the email exists, a verification code has been sent.",
        "expires_in_minutes": _OTP_EXPIRE_MINUTES,
    })


@router.post("/forgot-password/verify")
async def forgot_password_verify(body: ForgotPasswordVerifyRequest):
    _check_rate(f"otp:{body.email.lower()}", max_attempts=10, window_secs=600)
    entry = _lookup_email(body.email)
    if not entry:
        raise AppError("reset_code_invalid", "Invalid or expired code.", status_code=400)

    row = query_one(
        """SELECT id, code_hash FROM pw_change_codes
           WHERE user_id = %s AND purpose = 'reset' AND used = FALSE AND expires_at > NOW()
                 AND attempts < %s
           ORDER BY created_at DESC LIMIT 1""",
        (entry["user_id"], _OTP_MAX_ATTEMPTS),
    )
    if not row:
        raise AppError("reset_code_invalid", "Invalid or expired code.", status_code=400)
    if not hmac.compare_digest(row["code_hash"], _hash_code(body.code.strip())):
        # Count the failure; after _OTP_MAX_ATTEMPTS wrong guesses the code is dead
        # and the user must request a new one.
        execute(
            "UPDATE pw_change_codes SET attempts = attempts + 1 WHERE id = %s",
            (row["id"],),
        )
        raise AppError("reset_code_invalid", "Invalid or expired code.", status_code=400)

    execute("UPDATE pw_change_codes SET used = TRUE WHERE id = %s", (row["id"],))

    reset_token = create_signed_token(
        {"sub": entry["user_id"], "tenant_id": entry["tenant_id"], "purpose": "password_reset"},
        expires_minutes=10,
    )
    log.info("[forgot-password/verify] OTP verified for email=%s", body.email)
    return ok({"reset_token": reset_token})


@router.post("/reset-password")
async def reset_password(body: ResetPasswordRequest):
    try:
        payload = decode_token(body.token)
    except ValueError as e:
        raise AppError("reset_token_invalid", str(e), status_code=400)

    if payload.get("purpose") != "password_reset":
        raise AppError("reset_token_invalid", "Invalid token", status_code=400)

    # One reset per token. The OTP that buys this token is burned on use
    # (`pw_change_codes.used`), but the token itself was a plain signed JWT with
    # nothing marking it spent — so it kept working for its full 15 minutes.
    # Walked 2026-08-10: replaying the very same token after a completed reset
    # returned 200 and changed the password a second time, locking the real
    # owner out of the account they had just recovered.
    #
    # It matters more than a generic replay because this token travels in the
    # URL of /reset-password: it survives in browser history, in a shared
    # screen, in whatever logs a proxy keeps.
    #
    # The blocklist `/logout` already uses is exactly the right store, and the
    # token already carries a `jti` — no new machinery.
    from backend.auth.blocklist import is_revoked, revoke

    jti = payload.get("jti")
    if jti and is_revoked(jti):
        raise AppError("reset_token_invalid", "This reset link was already used",
                       status_code=400)

    # Deliberately BEFORE the burn: a password rejected for being weak must
    # leave the token usable, or the user's first typo costs them the link.
    _reject_weak_password(body.new_password, payload.get("tenant_id"))

    user_svc.update_password(payload["tenant_id"], payload["sub"], body.new_password)
    if jti and payload.get("exp"):
        revoke(jti, datetime.fromtimestamp(payload["exp"], tz=timezone.utc))
    # This claim is now true, and was not until 2026-08-10. `update_password`
    # used to delete refresh tokens only, so a session could not be RENEWED
    # while an access token already in someone's hands kept full write access
    # for the rest of its 15 minutes — measured, not theorised. It now also
    # stamps `users.sessions_invalid_before`, which guards.py refuses tokens
    # against, so an intruder's live token dies with this call.
    return ok({"message": "Password updated. All sessions have been signed out."})


@router.post("/logout")
async def logout(credentials: HTTPAuthorizationCredentials = Depends(_security)):
    if credentials:
        try:
            payload = decode_token(credentials.credentials)
            # Only a session token ends a session. Verification and reset
            # links are signed by the same key and travel in URLs, and any
            # holder of one used to be able to sign the user out everywhere.
            if payload.get("type") != "access":
                return ok({"message": "Logged out"})
            jti     = payload.get("jti")
            exp     = payload.get("exp")
            user_id = payload.get("sub")
            if jti and exp:
                from backend.auth.blocklist import revoke
                revoke(jti, datetime.fromtimestamp(exp, tz=timezone.utc))
            if user_id:
                user_svc.revoke_all_tokens(payload.get("tenant_id", ""), user_id)
        except ValueError:
            pass
    return ok({"message": "Logged out"})
