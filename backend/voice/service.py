"""One resolve: rate limit, daily ceiling, one LLM call, validation, a usage line in the log.

The model is the company's chosen provider when it stored one, otherwise the
instance's DeepSeek — `get_llm_client(tenant_id)`, the same entry point every
other AI feature uses. There is no fallback between them and no rule-based
answer here: when the model cannot be reached the caller gets
`voice_llm_unavailable` (503) with a `reason`, and the frontend tells the user
that only simple (locally understood) commands work right now.
"""
from __future__ import annotations

import logging
import time

import httpx

from backend.errors import AppError
from backend.voice import plan as voice_plan
from backend.voice import prompt as voice_prompt
from backend.voice import quota
from backend.voice.schema import VoiceResolveRequest

log = logging.getLogger(__name__)

# A spoken command waits on this answer, so it must come back fast; it also has
# to fit well under the Next proxy's ~30 s ceiling (api/v1/chats.py).
LLM_TIMEOUT_S = 15.0
# A plan of six steps with a short sentence is ~150 tokens of JSON; the cap only
# keeps a rambling model from running up the bill and the wait. Higher than the
# JSON needs because an OpenAI reasoning model (gpt-5-nano/mini) pays its
# thinking out of the same cap — only tokens actually generated are billed.
MAX_OUTPUT_TOKENS = 600

# The chat's ceiling, per organization: 20 model calls a minute. Most voice
# commands never get here (the browser resolves them with no model).
RATE_LIMIT_MAX = 20
RATE_LIMIT_WINDOW_S = 60


def _unavailable(reason: str) -> AppError:
    return AppError(
        "voice_llm_unavailable",
        "The AI behind voice commands is unavailable right now; only simple commands work.",
        status_code=503, params={"reason": reason},
    )


def _client(tenant_id: str):
    # Looked up on the module at call time so conftest's suite-wide patch (and
    # a test's own) decides what runs.
    from backend.ai import local_llm
    return local_llm.get_llm_client(tenant_id, timeout=LLM_TIMEOUT_S)


def rate_limit(tenant_id: str, bucket: str = "voice") -> None:
    """RATE_LIMIT_MAX calls per RATE_LIMIT_WINDOW_S per organization, counted
    in `bucket` (`voice` for /voice/resolve, `voice-ask` for /voice/ask).

    The auth limiter (shared Postgres window, in-memory when the DB is
    unreachable, skipped under TESTING_MODE); 429 `too_many_attempts`."""
    from backend.api.v1.auth import _check_rate
    _check_rate(f"{bucket}:{tenant_id}", max_attempts=RATE_LIMIT_MAX,
                window_secs=RATE_LIMIT_WINDOW_S)


def _call_model(tenant_id: str, req: VoiceResolveRequest):
    from backend.ai.local_llm import LLMNotConfigured
    from backend.ai.providers.errors import ProviderError

    try:
        client = _client(tenant_id)
        return client.messages.create(
            max_tokens=MAX_OUTPUT_TOKENS,
            system=voice_prompt.system_prompt(req.lang),
            messages=[{"role": "user", "content": voice_prompt.user_message(req)}],
            temperature=0,
            response_format={"type": "json_object"},
            # Fast and short: a voice command is a lookup, not an analysis.
            # Only OpenAI reasoning models read it (providers/adapters.py).
            reasoning_effort="minimal",
        )
    except LLMNotConfigured:
        log.warning("[voice] no AI key configured (tenant=%s)", tenant_id)
        raise _unavailable("not_configured") from None
    except ProviderError as exc:
        log.warning("[voice] company AI provider failed (tenant=%s): %s", tenant_id, exc.code)
        raise _unavailable(exc.code) from None
    except httpx.TimeoutException:
        log.warning("[voice] AI call timed out (tenant=%s)", tenant_id)
        raise _unavailable("timeout") from None
    except httpx.HTTPStatusError as exc:
        status = exc.response.status_code if exc.response is not None else 0
        reason = {402: "no_credit", 401: "invalid_key", 403: "invalid_key",
                  429: "rate_limited"}.get(status, "provider_error")
        log.warning("[voice] AI call answered %s (tenant=%s)", status, tenant_id)
        raise _unavailable(reason) from None
    except httpx.HTTPError as exc:
        log.warning("[voice] AI unreachable (tenant=%s): %s", tenant_id, type(exc).__name__)
        raise _unavailable("unreachable") from None
    except Exception:  # noqa: BLE001 - any other failure is still "no model", said out loud
        log.exception("[voice] AI call failed (tenant=%s)", tenant_id)
        raise _unavailable("provider_error") from None


def resolve(tenant_id: str, user_id: str, req: VoiceResolveRequest) -> dict:
    """`VoiceResolveResponse` for one validated request."""
    rate_limit(tenant_id)
    # The daily ceiling (`quota.py`): one model call, reserved before it is
    # made and given back when it never left the server.
    held = quota.reserve(tenant_id, quota.AI)
    started = time.monotonic()
    try:
        resp = _call_model(tenant_id, req)
    except AppError as exc:
        if exc.params.get("reason") in quota.NOT_SENT_REASONS:
            quota.release(held)
        raise

    content = getattr(resp, "content", None) or []
    text = (getattr(content[0], "text", "") if content else "") or ""
    answer = voice_plan.parse_json_object(text)
    if answer is None:
        log.info("[voice] model answer was not a JSON object (tenant=%s, %d chars)",
                 tenant_id, len(text))
    result = voice_plan.validate_plan(answer, req)

    usage = getattr(resp, "usage", None)
    log.info("[voice] tenant=%s user=%s elements=%d screens=%d tokens_in=%s tokens_out=%s "
             "steps=%d understood=%s ms=%d",
             tenant_id, user_id, len(req.elements), len(req.screens),
             getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None),
             len(result["steps"]), result["understood"],
             int((time.monotonic() - started) * 1000))
    return result
