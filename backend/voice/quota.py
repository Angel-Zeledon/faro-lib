"""Voice mode's daily ceilings: model calls, and seconds of transcribed audio.

Owner's request (2026-11-10): keep voice mode's AI spend bounded. Two numbers
per tier in `backend/entitlements/plans.py` — never a feature gate, every tier
has room and `corporate` is unlimited (None):

* `max_voice_ai_calls_per_day` (kind `ai`): one per /voice/resolve and one per
  /voice/ask. A question that takes several model rounds (tools, a grounding
  rewrite) still counts once: this bounds utterances, the per-call token caps
  bound each one.
* `max_voice_transcription_seconds_per_day` (kind `transcription`): seconds of
  audio sent to /voice/transcribe.

Commands the browser resolves on its own never reach these endpoints, so they
keep working when both are spent.

How it counts
-------------
* **Per tenant, per UTC calendar day**, in `voice_usage_daily` (tenant, day,
  kind). The day turns at 00:00 UTC — `resets_at` in the refusal says when.
* **Reserved before the provider call, by ONE conditional upsert.** The row
  lock `ON CONFLICT DO UPDATE` takes serialises concurrent requests, and its
  `WHERE amount < ceiling` is re-evaluated against the committed amount, so N
  parallel requests with one unit left let exactly one through. No read-then-
  write window, no advisory lock held across the model call.
* **Only what reached the provider stays counted.** A reservation is given back
  when nothing left our server: no AI key configured (`not_configured`), or
  the company's provider paused by its breaker (`circuit_open`). Everything
  else counts — a timeout, a 4xx/5xx, a connection that dropped mid-request —
  because we cannot know whether the provider billed it, and counting what
  might have cost is the side that keeps spend bounded.
* **"Reached" means nothing is left: refused while `used >= ceiling`.** For
  calls (+1 each) that is exactly `used + 1 <= ceiling`. For seconds, the clip
  that crosses the line is let through and counted in full, so a day can end
  at most one clip past the ceiling (the client closes clips at
  MAX_CLIP_SECONDS = 20 s); refusing it instead would turn a conservative
  estimate into a refusal while seconds remain.
* **Transcription seconds:** OpenAI's `usage.seconds` when the response carries
  it (duration-billed models). `gpt-4o-mini-transcribe` reports tokens, not
  seconds, so in practice the ESTIMATE below is what counts: reserved before
  the call, replaced by the reported figure when there is one.
* **TESTING_MODE counts but never refuses**, like every ceiling
  (`entitlements.service.enforce_limit`).

The refusal is the shape every other ceiling uses, so the web app renders it
with no special case (`errorMessage.ts`, the upgrade dialog): HTTP 403,
`error_code` `PLAN_LIMIT_REACHED`, `error_params` {limit, current, max, tier,
kind, resets_at}.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from fastapi import HTTPException, status

from backend.db.connection import execute, query_one

log = logging.getLogger(__name__)

AI = "ai"
TRANSCRIPTION = "transcription"
LIMIT_KEYS: dict[str, str] = {
    AI: "max_voice_ai_calls_per_day",
    TRANSCRIPTION: "max_voice_transcription_seconds_per_day",
}

# Provider-call outcomes that mean no request left this server: the
# reservation is given back (see "Only what reached the provider").
NOT_SENT_REASONS = frozenset({"not_configured", "circuit_open"})

# The clip-length estimate when the provider does not report seconds.
# Compressed clips (webm/ogg/mp4/mpeg): the client records at 32 kbps
# (Frontend/src/components/voice/serverRecognition.ts AUDIO_BITS_PER_SECOND),
# i.e. ~4,000 bytes a second. Dividing by 3,000 instead over-counts our own
# clips by about a third — never under, even when Opus' variable bitrate lands
# below its target on quiet speech. A client recording at a higher bitrate is
# under-counted; the 2 MB clip ceiling still bounds that per request.
COMPRESSED_BYTES_PER_SECOND = 3_000
# WAV: the byte rate from the RIFF header when it is sane; otherwise 8 kHz
# 16-bit mono (16,000 bytes/s), the lowest PCM rate in common use, so a header
# we cannot read over-counts rather than under.
WAV_FALLBACK_BYTES_PER_SECOND = 16_000
_WAV_HEADER_BYTES = 44


def _now() -> datetime:
    """The clock. A function so tests can move the day."""
    return datetime.now(timezone.utc)


def utc_day(now: Optional[datetime] = None) -> date:
    return (now or _now()).astimezone(timezone.utc).date()


def resets_at(now: Optional[datetime] = None) -> str:
    """The next 00:00 UTC, ISO 8601."""
    nxt = datetime.combine(utc_day(now) + timedelta(days=1), time.min, tzinfo=timezone.utc)
    return nxt.isoformat()


@dataclass(frozen=True)
class Reservation:
    tenant_id: str
    kind: str
    day: date
    amount: int


# ── Reading ──────────────────────────────────────────────────────────────────

def used_today(tenant_id: str, kind: str, now: Optional[datetime] = None) -> int:
    row = query_one(
        "SELECT amount FROM voice_usage_daily WHERE tenant_id = %s AND day = %s AND kind = %s",
        (tenant_id, utc_day(now), kind),
    )
    return int(row["amount"]) if row else 0


def usage_today(tenant_id: str, now: Optional[datetime] = None) -> dict[str, int]:
    """{limit key: used today} for both kinds, in one query."""
    rows = query_one(
        """SELECT COALESCE(SUM(amount) FILTER (WHERE kind = 'ai'), 0)            AS ai,
                  COALESCE(SUM(amount) FILTER (WHERE kind = 'transcription'), 0) AS stt
             FROM voice_usage_daily WHERE tenant_id = %s AND day = %s""",
        (tenant_id, utc_day(now)),
    ) or {}
    return {LIMIT_KEYS[AI]: int(rows.get("ai") or 0),
            LIMIT_KEYS[TRANSCRIPTION]: int(rows.get("stt") or 0)}


def _tenant(tenant_id: str) -> dict:
    return query_one("SELECT tier, quota FROM tenants WHERE id = %s", (tenant_id,)) or {"quota": {}}


def _ceiling(tenant: dict, kind: str) -> Optional[int]:
    """The enforced ceiling, or None (unlimited, or TESTING_MODE)."""
    from backend.config import settings
    from backend.entitlements.service import tenant_limits
    if settings.testing_mode:
        return None
    value = tenant_limits(tenant).get(LIMIT_KEYS[kind])
    return None if value is None else int(value)


# ── Refusing ─────────────────────────────────────────────────────────────────

def _refuse(tenant_id: str, tenant: dict, kind: str, ceiling: int, day: date,
            now: Optional[datetime]) -> HTTPException:
    """Mark the refusal, record it once a day, and build the 403."""
    from backend.entitlements.service import tenant_tier
    limit_key = LIMIT_KEYS[kind]
    # Upsert so a ceiling of 0 (no row yet) is marked too. `first` is true only
    # when THIS statement set `refused_at` (NOW() is the statement's own
    # transaction time; an earlier refusal's timestamp is older).
    row = query_one(
        """INSERT INTO voice_usage_daily (tenant_id, day, kind, amount, refused_at)
           VALUES (%s, %s, %s, 0, NOW())
           ON CONFLICT (tenant_id, day, kind) DO UPDATE
               SET refused_at = COALESCE(voice_usage_daily.refused_at, NOW())
           RETURNING amount, (refused_at = NOW()) AS first""",
        (tenant_id, day, kind),
    ) or {}
    used = int(row.get("amount") or 0)
    if row.get("first"):
        # A refusal in the browser is explained by the error it gets; the
        # activity log is where an admin sees WHY voice mode went quiet. Once
        # a day per kind, not once per spoken phrase.
        try:
            from backend.activity.events import record_event
            record_event(
                tenant_id, "system", "limit.reached", resource=limit_key,
                details={"limit": limit_key, "ceiling": ceiling},
                reason="plan_limit_reached",
                reason_params={"limit": limit_key, "current": used, "max": ceiling},
                status="error",
            )
        except Exception:  # noqa: BLE001 - never let the audit break the guard
            log.exception("[voice-quota] could not record the ceiling for tenant=%s", tenant_id)
    log.info("[voice-quota] refused tenant=%s kind=%s used=%d max=%d",
             tenant_id, kind, used, ceiling)
    return HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail={"code": "PLAN_LIMIT_REACHED", "limit": limit_key,
                "current": used, "max": ceiling, "tier": tenant_tier(tenant),
                "kind": kind, "resets_at": resets_at(now)},
    )


def ensure_room(tenant_id: str, kind: str, now: Optional[datetime] = None) -> None:
    """Refuse when nothing is left today, WITHOUT reserving. A cheap early
    check (one row read) for a route that would otherwise read a 2 MB upload
    first; `reserve` is still the authoritative, race-free check."""
    tenant = _tenant(tenant_id)
    ceiling = _ceiling(tenant, kind)
    if ceiling is None:
        return
    if used_today(tenant_id, kind, now) >= ceiling:
        raise _refuse(tenant_id, tenant, kind, ceiling, utc_day(now), now)


# ── Reserving, giving back, settling ─────────────────────────────────────────

def reserve(tenant_id: str, kind: str, amount: int = 1,
            now: Optional[datetime] = None) -> Reservation:
    """Count `amount` against today's ceiling, or raise the 403 when nothing is
    left. Call it after validation and immediately before the provider call."""
    amount = max(1, int(amount))
    day = utc_day(now)
    tenant = _tenant(tenant_id)
    ceiling = _ceiling(tenant, kind)
    if ceiling is None:
        execute(
            """INSERT INTO voice_usage_daily (tenant_id, day, kind, amount)
               VALUES (%s, %s, %s, %s)
               ON CONFLICT (tenant_id, day, kind) DO UPDATE
                   SET amount = voice_usage_daily.amount + EXCLUDED.amount""",
            (tenant_id, day, kind, amount),
        )
        return Reservation(tenant_id, kind, day, amount)
    if ceiling <= 0:
        raise _refuse(tenant_id, tenant, kind, ceiling, day, now)
    row = query_one(
        """INSERT INTO voice_usage_daily (tenant_id, day, kind, amount)
           VALUES (%s, %s, %s, %s)
           ON CONFLICT (tenant_id, day, kind) DO UPDATE
               SET amount = voice_usage_daily.amount + EXCLUDED.amount
               WHERE voice_usage_daily.amount < %s
           RETURNING amount""",
        (tenant_id, day, kind, amount, ceiling),
    )
    if row is None:
        raise _refuse(tenant_id, tenant, kind, ceiling, day, now)
    return Reservation(tenant_id, kind, day, amount)


def release(held: Optional[Reservation]) -> None:
    """Give a reservation back: the request never left our server. On the
    reservation's own day, so a call that straddles midnight refunds the day
    it was charged to."""
    if held is None:
        return
    try:
        execute(
            """UPDATE voice_usage_daily SET amount = GREATEST(amount - %s, 0)
                WHERE tenant_id = %s AND day = %s AND kind = %s""",
            (held.amount, held.tenant_id, held.day, held.kind),
        )
    except Exception:  # noqa: BLE001 - a refund that failed over-counts; never break the answer
        log.exception("[voice-quota] could not give back %s for tenant=%s",
                      held.kind, held.tenant_id)


def settle(held: Optional[Reservation], actual: int) -> None:
    """Replace the reserved estimate with what the provider reported."""
    if held is None:
        return
    delta = max(1, int(actual)) - held.amount
    if delta == 0:
        return
    try:
        execute(
            """UPDATE voice_usage_daily SET amount = GREATEST(amount + %s, 0)
                WHERE tenant_id = %s AND day = %s AND kind = %s""",
            (delta, held.tenant_id, held.day, held.kind),
        )
    except Exception:  # noqa: BLE001 - the transcript is worth more than the meter
        log.exception("[voice-quota] could not settle %s for tenant=%s",
                      held.kind, held.tenant_id)


# ── The clip-length estimate ─────────────────────────────────────────────────

def _wav_byte_rate(audio: bytes) -> Optional[int]:
    """The byte rate of a canonical RIFF/WAVE header, or None."""
    if len(audio) < _WAV_HEADER_BYTES or audio[:4] != b"RIFF" or audio[8:12] != b"WAVE" \
            or audio[12:16] != b"fmt ":
        return None
    rate = int.from_bytes(audio[28:32], "little")
    # 8 kHz 8-bit mono up to 192 kHz 32-bit stereo; anything else is not a header.
    return rate if 8_000 <= rate <= 1_536_000 else None


def estimate_seconds(audio: bytes, content_type: str) -> int:
    """Whole seconds of audio in a clip, rounded up, at least 1. Errs high."""
    if content_type in ("audio/wav", "audio/x-wav"):
        rate = _wav_byte_rate(audio)
        if rate:
            return max(1, math.ceil(max(0, len(audio) - _WAV_HEADER_BYTES) / rate))
        return max(1, math.ceil(len(audio) / WAV_FALLBACK_BYTES_PER_SECOND))
    return max(1, math.ceil(len(audio) / COMPRESSED_BYTES_PER_SECOND))


def reported_seconds(seconds: Optional[float]) -> Optional[int]:
    """The provider's figure as whole seconds (rounded up), or None."""
    if seconds is None:
        return None
    return max(1, math.ceil(float(seconds)))
