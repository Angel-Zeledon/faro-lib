"""One spoken question, answered out loud: `POST /voice/ask`.

Voice mode's two halves (owner, 2026-11-10): an ACTION runs silently — the
panel shows what was done — and a request for INFORMATION is answered OUT LOUD.
This is the second half. It is not a planner and has no model call of its own:
the question goes to the one assistant core (`backend/assistant/`, channel
"voice"), the same answers the chat and the WhatsApp bot give, shaped to be
heard (`assistant/channels.py` VoiceChannel: 1-3 plain sentences, screens by
name, at most MAX_SPOKEN_ANSWER_CHARS).

What it keeps from the core, on purpose:

* **It never 503s for a missing key or a failing model.** The core answers from
  the data by rules and says why (`source: "rules"`); the browser speaks that.
  Only an unexpected failure of the core itself is `voice_llm_unavailable`.
* **It writes nothing but meters.** A voice question is not saved as a chat:
  the client keeps the last few turns and sends them as `history`. The rows
  touched are the shared rate-limit window (skipped in testing mode) and the
  day's voice usage counter (`quota.py`, the daily ceiling).
* **It never logs the question** (nor the screen text). The log line carries
  counts, tokens and time.

Two additions for "know any figure without going there" (owner, 2026-11-10):
`screen` — what the client read off the visible screen — goes to the core as
delimited, untrusted data, so "¿por qué está en rojo?" is answered about THIS
screen; and the answer may carry `link` {path, label}, the screen that shows
its subject, derived from the tools the core ran (`assistant/links.py`).
"""
from __future__ import annotations

import logging
import time

from backend.errors import AppError
from backend.voice import quota
from backend.voice.schema import VoiceAskRequest
from backend.voice.service import rate_limit

log = logging.getLogger(__name__)

# The user is standing there waiting for the voice to answer, so this is much
# shorter than the chat's (api/v1/chats.py LLM_BUDGET_S, ~23 s): one model call
# with tools, maybe a second, and the rules answer when that does not fit. Well
# under the Next proxy's ~30 s cut (chats.PROXY_CEILING_S).
ASK_BUDGET_S = 12.0

# A separate window from /voice/resolve (`voice:`), same ceiling. A question
# often costs a resolve first (the model is what says "this is a question"), so
# a shared window would charge one utterance twice and let a burst of commands
# silence the answers; separately each stays bounded at the chat's 20 a minute.
RATE_LIMIT_BUCKET = "voice-ask"


def _message(req: VoiceAskRequest) -> str:
    # Only the path, never its query: the screen is context, not a request. The
    # schema already refuses whitespace in it, so it cannot carry a sentence.
    path = req.path.split("?", 1)[0].split("#", 1)[0] or "/"
    return f"{req.question}\n\n(The user is on the {path} screen.)"


def answer_spoken(tenant_id: str, user_id: str, role: str,
                  req: VoiceAskRequest) -> tuple[object, dict]:
    """The core's answer to one validated question, shaped to be heard:
    `(AssistantReply, VoiceAskResponse)`. No meter and no log line — `ask` adds
    both around it, and `backend/scripts/voice_ask_eval.py` runs exactly this
    against a tenant's real provider without spending its daily voice calls."""
    # Looked up at call time so a test's patch of the core is what runs.
    from backend import assistant
    from backend.assistant.channels import get_channel

    history = [{"role": t.role, "content": t.content} for t in req.history]
    try:
        reply = assistant.answer(
            tenant_id, user_id, "voice", _message(req), history,
            role=role, language=req.lang, budget_s=ASK_BUDGET_S,
            screen=req.screen,
        )
    except Exception:  # noqa: BLE001 - the core answers by rules on every model failure; this is a bug
        log.exception("[voice-ask] the assistant core failed (tenant=%s)", tenant_id)
        raise AppError(
            "voice_llm_unavailable",
            "The assistant could not answer the spoken question.",
            status_code=503, params={"reason": "assistant_failed"},
        ) from None

    # The core already shaped it for the voice channel; running the same
    # deterministic, idempotent pass again guarantees the contract (no markup,
    # no URLs, capped) whatever produced the text.
    text = get_channel("voice", language=reply.language or req.lang).format(reply.text)
    source = "rules" if reply.source == "rules" else "model"

    # Where the answer's subject lives (contract.ts VoiceAskResponse.link):
    # derived by the core from the tools it ran, validated here again against
    # the app's routes so nothing else can reach the client as a link.
    link = _valid_link(getattr(reply, "link", None), role)

    out = {"answer": text, "source": source, "grounded": bool(reply.grounded)}
    if link:
        out["link"] = link
    return reply, out


def ask(tenant_id: str, user_id: str, role: str, req: VoiceAskRequest) -> dict:
    """`VoiceAskResponse` for one validated request."""
    rate_limit(tenant_id, RATE_LIMIT_BUCKET)
    # The daily ceiling (`quota.py`): one voice AI call per question, however
    # many model rounds the core takes.
    held = quota.reserve(tenant_id, quota.AI)
    started = time.monotonic()

    reply, out = answer_spoken(tenant_id, user_id, role, req)

    # Answered by rules without a request ever leaving the server (no key, or
    # the company's provider paused): nothing was spent, the call is given back.
    # Any other rules answer (a timeout, a provider error) may have been billed
    # and stays counted.
    if reply.source == "rules" and (
            reply.reason in quota.NOT_SENT_REASONS
            or (reply.provider_error or {}).get("code") in quota.NOT_SENT_REASONS):
        quota.release(held)

    log.info("[voice-ask] tenant=%s user=%s lang=%s history=%d screen=%d source=%s reason=%s "
             "grounded=%s tools=%d link=%s tokens_in=%s tokens_out=%s chars=%d ms=%d",
             tenant_id, user_id, req.lang, len(req.history), len(req.screen or ""),
             out["source"], reply.reason, reply.grounded, len(reply.tools_used or []),
             bool(out.get("link")), getattr(reply, "tokens_in", None),
             getattr(reply, "tokens_out", None), len(out["answer"]),
             int((time.monotonic() - started) * 1000))
    return out


def _valid_link(link: object, role: str) -> dict | None:
    from backend.assistant.links import MAX_LABEL_CHARS, validate_path
    if not isinstance(link, dict):
        return None
    path = validate_path(link.get("path"), role)
    label = link.get("label")
    if not path or not isinstance(label, str) or not label.strip():
        return None
    return {"path": path, "label": label.strip()[:MAX_LABEL_CHARS]}
