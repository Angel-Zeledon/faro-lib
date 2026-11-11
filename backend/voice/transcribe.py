"""Server-side speech transcription for voice mode, through the company's OpenAI key.

Owner's request (2026-11-10): the browser's recogniser is not precise enough —
it hears "aceite vegetal" fine and mangles the product and supplier names a
distributor actually says. OpenAI's transcription model takes a `prompt`, and a
prompt made of the names on the user's screen (`hints`) is what fixes that.

Contract: `Frontend/src/lib/voice/contract.ts` (VoiceTranscribeResponse,
VoiceCapabilities, MAX_CLIP_BYTES, MAX_HINTS). Routes:
`backend/api/v1/voice_transcribe.py`.

Rules this module keeps:

* **Only the company's own OpenAI provider.** Available when the company
  stored an ENABLED provider whose catalogue key is `openai` and whose API key
  can be decrypted. Never the instance's DeepSeek key (DeepSeek has no
  transcription endpoint, and "whichever key exists" is the chain
  `backend/ai/local_llm.py` removed). Azure OpenAI is the `custom` provider
  with a deployment-shaped URL; it is NOT offered: its transcription route
  differs and nothing here could be tested against it.
* **Unavailable is a 409, not a failure.** `voice_transcription_unavailable`
  tells the client to use the browser's recogniser, exactly as before.
* **The audio is never stored and never logged**, and neither is the
  transcript. The log line carries sizes, timings and the outcome.
* **The call goes through `providers.transport`** — pinned DNS, no redirects,
  a byte ceiling and a deadline — with the headers `adapters.openai_headers`
  builds for every other OpenAI call (Bearer key, Organization, Project).
* **Failures are recorded on the provider row** like `providers.client` does
  (last failure, breaker, usage row, the once-a-day activity event), so the
  settings card shows a dead key whichever feature found it. The usage row is
  labelled with the transcription model, not the chat model.
* **Metered against the plan's daily ceiling** of transcribed seconds
  (`quota.py`): reserved before the call, refused with `PLAN_LIMIT_REACHED`
  (403) when the day's seconds are spent, given back only when nothing was
  sent (breaker open).
* **No retries.** Someone is waiting with the microphone open; on any failure
  the client falls back to the browser's recogniser at once, which beats a
  second attempt that may also be billed.
"""
from __future__ import annotations

import dataclasses
import json
import logging
import time
from typing import Any, Optional

from backend.errors import AppError

log = logging.getLogger(__name__)

# The model the clip is sent to. `gpt-4o-mini-transcribe` honours `prompt` and
# `language`, and costs a fraction of `gpt-4o-transcribe`.
TRANSCRIBE_MODEL = "gpt-4o-mini-transcribe"
TRANSCRIBE_PATH = "/audio/transcriptions"
# A spoken command waits on this; it also has to stay under the Next proxy's
# ~30 s ceiling.
TRANSCRIBE_TIMEOUT_S = 15.0

# From the contract (Frontend/src/lib/voice/contract.ts).
MAX_CLIP_BYTES = 2_000_000
MAX_HINTS = 80
MAX_HINT_CHARS = 40
LANGS = ("es", "en", "pt")
# The prompt is a bias, not a document: ~800 characters holds every hint a
# screen sends in practice, and a longer prompt only costs tokens.
MAX_PROMPT_CHARS = 800
PROMPT_LEAD = "Vocabulary that may appear: "

# Accepted clip types and the file name OpenAI is sent: it decides the audio
# format from the EXTENSION, so a webm clip named ".mp3" is refused upstream.
AUDIO_TYPES: dict[str, str] = {
    "audio/webm": "clip.webm",
    "audio/ogg": "clip.ogg",
    "audio/mp4": "clip.mp4",
    "audio/wav": "clip.wav",
    "audio/x-wav": "clip.wav",
    "audio/mpeg": "clip.mp3",
}

# Per organization. With voice-activity detection every spoken phrase is one
# clip: a fast speaker produces one every 3-4 s (~15-20 a minute), so 40 lets
# two people use voice mode at once, while a runaway loop (a VAD firing on
# background noise, a stuck client) is stopped within a minute instead of
# billing the company's key all afternoon.
RATE_LIMIT_MAX = 40
RATE_LIMIT_WINDOW_S = 60

# ProviderError code -> the `reason` the client receives. The client falls
# back to the browser's recogniser on every one of them; the reason only
# decides what the admin is told.
_REASONS: dict[str, str] = {
    "invalid_key": "invalid_key",
    "quota_exceeded": "no_credit",
    "rate_limited": "rate_limited",
    "timeout": "timeout",
    "unreachable": "unreachable",
    "circuit_open": "paused",
}


# ── Errors ───────────────────────────────────────────────────────────────────

def invalid(field: str, reason: str, **params: Any) -> AppError:
    return AppError("voice_request_invalid", "The voice clip could not be read.",
                    status_code=422, params={"field": field, "reason": reason, **params})


def unavailable() -> AppError:
    return AppError(
        "voice_transcription_unavailable",
        "Server transcription needs OpenAI as the company's AI provider; "
        "the browser's recogniser is used instead.",
        status_code=409,
    )


def failed(reason: str) -> AppError:
    return AppError("voice_transcription_failed",
                    "The voice clip could not be transcribed.",
                    status_code=502, params={"reason": reason})


# ── Availability ─────────────────────────────────────────────────────────────

def _openai_config(tenant_id: str):
    """The company's provider config when it can transcribe, else None.
    One indexed row read and a decrypt: no network."""
    from backend.ai.providers import store
    cfg = store.load_active(tenant_id)
    if cfg is None or cfg.provider != "openai" or not cfg.api_key:
        return None
    return cfg


def capabilities(tenant_id: str) -> dict:
    """`VoiceCapabilities`."""
    return {"server_transcription": _openai_config(tenant_id) is not None}


# ── Validation ───────────────────────────────────────────────────────────────

def normalise_content_type(raw: Optional[str]) -> Optional[str]:
    """`audio/webm;codecs=opus` -> `audio/webm`, or None when not accepted."""
    base = (raw or "").split(";", 1)[0].strip().lower()
    return base if base in AUDIO_TYPES else None


def parse_lang(raw: Any) -> str:
    lang = (raw or "").strip().lower() if isinstance(raw, str) else ""
    if lang not in LANGS:
        raise invalid("lang", "unsupported")
    return lang


def parse_hints(raw: Any) -> list[str]:
    """The optional `hints` field: a JSON array of strings. Each one is trimmed
    to MAX_HINT_CHARS, blanks dropped, duplicates (case-insensitive) dropped."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return []
    if not isinstance(raw, str):
        raise invalid("hints", "not_json")
    try:
        items = json.loads(raw)
    except (ValueError, UnicodeDecodeError):
        raise invalid("hints", "not_json") from None
    if not isinstance(items, list):
        raise invalid("hints", "not_a_list")
    if len(items) > MAX_HINTS:
        raise invalid("hints", "too_many", max=MAX_HINTS)
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            raise invalid("hints", "not_a_string")
        # Control characters have no business in a vocabulary list.
        text = " ".join("".join(c if c.isprintable() else " " for c in item).split())
        text = text[:MAX_HINT_CHARS].strip()
        key = text.casefold()
        if text and key not in seen:
            seen.add(key)
            out.append(text)
    return out


def _fold(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return " ".join(s.replace("·", " ").split())


def echoes_prompt(text: str, hints: list[str]) -> bool:
    """True when the "transcript" is our own vocabulary prompt read back.

    A known failure of OpenAI's transcription models: given a clip with no
    clear speech (silence, a knock, a breath) they return the PROMPT as the
    text. With the screen's names as the prompt that came back as "Navegación
    principal, USD, Panel de compras, …, Política de cookies" — a command the
    user never said, which voice mode then tried to act on. Three or more of
    the comma/period-separated segments being exact hints (or half of them,
    with at least two) is the prompt, not a person.
    """
    folded = _fold(text)
    if not folded:
        return False
    if folded.startswith(_fold(PROMPT_LEAD).rstrip(": ")):
        return True
    known = {_fold(h) for h in hints if h}
    if not known:
        return False
    import re as _re
    segments = [seg.strip(" .") for seg in _re.split(r"[,.;\n]+", folded) if seg.strip(" .")]
    hits = sum(1 for seg in segments if seg in known)
    return hits >= 3 or (hits >= 2 and hits * 2 >= len(segments))


def build_prompt(hints: list[str]) -> str:
    """The bias prompt, cut at a whole hint so no name arrives half-spelled."""
    if not hints:
        return ""
    prompt = PROMPT_LEAD
    for i, hint in enumerate(hints):
        piece = hint if i == 0 else ", " + hint
        if len(prompt) + len(piece) + 1 > MAX_PROMPT_CHARS:
            break
        prompt += piece
    return prompt + "." if prompt != PROMPT_LEAD else ""


# ── The call ─────────────────────────────────────────────────────────────────

def _rate_limit(tenant_id: str) -> None:
    # Same limiter as /voice/resolve (shared Postgres window, skipped under
    # TESTING_MODE), its own bucket: a clip and a plan are different costs.
    from backend.api.v1.auth import _check_rate
    _check_rate(f"voice-stt:{tenant_id}", max_attempts=RATE_LIMIT_MAX,
                window_secs=RATE_LIMIT_WINDOW_S)


def _record_failure(cfg, exc, threshold: int) -> None:
    from backend.ai.providers import store
    from backend.ai.providers.client import _alert_once_a_day
    from backend.ai.providers.errors import COUNTS_FOR_BREAKER
    try:
        store.record_failure(cfg, exc.code, exc.message,
                             counts=exc.code in COUNTS_FOR_BREAKER, threshold=threshold)
        _alert_once_a_day(cfg, exc)
    except Exception:  # noqa: BLE001 - bookkeeping never replaces the real error
        log.error("[voice-stt] could not record the provider failure", exc_info=True)


def _usage_tokens(data: dict) -> tuple[int, int, Optional[float]]:
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    seconds = usage.get("seconds")
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) or seconds < 0:
        seconds = None
    tin = usage.get("input_tokens")
    tout = usage.get("output_tokens")
    return (int(tin) if isinstance(tin, int) else 0,
            int(tout) if isinstance(tout, int) else 0,
            float(seconds) if seconds is not None else None)


def transcribe(tenant_id: str, user_id: str, *, audio: bytes, content_type: str,
               lang: str, hints: list[str]) -> dict:
    """`VoiceTranscribeResponse` for one validated clip. Blocking: run it in
    the thread pool."""
    from backend.ai.providers import adapters, catalog, store, transport
    from backend.ai.providers import client as pclient
    from backend.ai.providers.errors import ProviderError, classify_http, scrub

    from backend.voice import quota

    cfg = _openai_config(tenant_id)
    if cfg is None:
        raise unavailable()
    _rate_limit(tenant_id)
    # The daily ceiling (`quota.py`): the clip's estimated length is reserved
    # before anything is sent, and replaced by the provider's own figure when
    # the response reports one.
    held = quota.reserve(tenant_id, quota.TRANSCRIPTION,
                         quota.estimate_seconds(audio, content_type))

    s = pclient._settings()
    # The usage row names what actually ran; the breaker and the failure
    # columns are per company, so the chat card sees a dead key too.
    stt_cfg = dataclasses.replace(cfg, model=TRANSCRIBE_MODEL)
    started = time.monotonic()
    outcome = "ok"
    seconds: Optional[float] = None
    try:
        row = store.row(tenant_id)
        state = store.breaker_state(row, s["cooldown"])
        if state == "open" or (state == "half_open"
                               and not store.claim_probe(tenant_id, s["cooldown"])):
            # Paused after repeated failures: no network call, no new failure,
            # and nothing spent, so the reserved seconds are given back.
            quota.release(held)
            raise failed(_REASONS["circuit_open"])

        spec = catalog.get(cfg.provider)
        base = pclient.base_url_of(cfg)
        headers = adapters.openai_headers(spec, api_key=cfg.api_key, base_url=base,
                                          organization=cfg.organization, project=cfg.project)
        headers.pop("Content-Type", None)  # httpx writes the multipart boundary
        form = {"model": TRANSCRIBE_MODEL, "language": lang, "response_format": "json"}
        prompt = build_prompt(hints)
        if prompt:
            form["prompt"] = prompt
        files = {"file": (AUDIO_TYPES[content_type], audio, content_type)}

        try:
            res = transport.request(
                "POST", adapters.join_url(base, TRANSCRIBE_PATH), headers=headers,
                connect_timeout=min(float(s["connect"]), TRANSCRIBE_TIMEOUT_S),
                read_timeout=TRANSCRIBE_TIMEOUT_S,
                deadline=time.monotonic() + TRANSCRIBE_TIMEOUT_S,
                allow_private_hosts=s["allow_private"], form_data=form, files=files)
            if not 200 <= res.status < 300:
                raise classify_http(res.status, res.body, res.headers,
                                    model=TRANSCRIBE_MODEL, secrets=cfg.secrets())
            try:
                data = res.json()
            except (ValueError, UnicodeDecodeError):
                raise ProviderError("malformed_response", "transcription is not JSON",
                                    params={"reason": "not_json"}, phase="read")
            text = data.get("text") if isinstance(data, dict) else None
            if not isinstance(text, str):
                raise ProviderError("malformed_response", "transcription has no text",
                                    params={"reason": "no_text"}, phase="read")
        except ProviderError as exc:
            exc.message = scrub(exc.message, cfg.secrets())
            _record_failure(stt_cfg, exc, s["threshold"])
            outcome = exc.code
            raise failed(_REASONS.get(exc.code, "provider_error")) from None

        tin, tout, seconds = _usage_tokens(data)
        if seconds is not None:
            quota.settle(held, quota.reported_seconds(seconds))
        try:
            store.record_success(stt_cfg, tin, tout)
        except Exception:  # noqa: BLE001 - the transcript is worth more than the meter
            log.error("[voice-stt] could not record the provider success", exc_info=True)
        text = text.strip()
        if echoes_prompt(text, hints):
            # Counted and billed like any clip, but nothing was said.
            log.warning("[voice-stt] discarded a transcript that echoed the vocabulary prompt "
                        "(tenant=%s, %d chars)", tenant_id, len(text))
            outcome = "prompt_echo"
            text = ""
        result: dict = {"text": text}
        if seconds is not None:
            result["seconds"] = round(seconds, 2)
        return result
    except AppError as exc:
        if outcome == "ok":
            outcome = str(exc.params.get("reason") or exc.code)
        raise
    except Exception:  # noqa: BLE001 - any other failure is still "not transcribed", said out loud
        outcome = "crash"
        log.exception("[voice-stt] transcription crashed (tenant=%s)", tenant_id)
        raise failed("provider_error") from None
    finally:
        # Sizes and timings only: never the audio, never the transcript.
        log.info("[voice-stt] tenant=%s user=%s type=%s bytes=%d lang=%s hints=%d "
                 "seconds=%s ms=%d outcome=%s",
                 tenant_id, user_id, content_type, len(audio), lang, len(hints),
                 seconds, int((time.monotonic() - started) * 1000), outcome)
