"""The model's answer, parsed defensively and validated against the request.

Nothing the model says is trusted. A step survives only when:

* its `op` is one of the contract's ops;
* every `ref` is one the request sent, and that element is not disabled;
* the op fits the element: `fill` only into input/search/textarea, `select`
  only on a select (and, when the screen listed its options, only one of them
  — answered with the screen's own spelling), never `click` a heading;
* a `navigate` path is exactly one of the request's screens;
* a `fill` text is a non-empty string of at most `MAX_FILL_CHARS`;
* it is among the first `MAX_STEPS`.

Validation STOPS at the first step that breaks a rule and keeps what came
before it. Skipping the bad step and running the rest could do something the
user never asked for: "type 50 in quantity and save" with an invented ref for
the quantity box would still press Save.

When the model said it did not understand, its steps are discarded: a plan the
model itself doubts is not run. When no step survives, `understood` is false and
the model's sentence (a question, or why) is still passed on.

`intent` is "question" only when the model said exactly that (the user asked
for information; the client sends it to `/voice/ask`), and then nothing else
the model said survives. Anything else is "action".
"""
from __future__ import annotations

import json
import logging
import re
from typing import Any

from backend.voice.schema import MAX_FILL_CHARS, MAX_STEPS, VoiceResolveRequest

log = logging.getLogger(__name__)

MAX_REPLY_CHARS = 240
_SCROLL_TO = {"up", "down", "top", "bottom"}
_FILLABLE = {"input", "search", "textarea"}
_FENCE = re.compile(r"^```[a-zA-Z]*\s*|\s*```$")


def parse_json_object(text: str) -> dict | None:
    """The first JSON object in the model's text, or None.

    JSON mode should give a bare object, but a model may still wrap it in a
    ```json fence or put a sentence before it."""
    if not text:
        return None
    text = _FENCE.sub("", text.strip())
    start = text.find("{")
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    return obj if isinstance(obj, dict) else None


def _reply(raw: Any) -> str | None:
    if not isinstance(raw, str):
        return None
    text = " ".join(raw.split())
    if not text:
        return None
    return text[:MAX_REPLY_CHARS]


def _step(raw: Any, elements: dict, screens: set[str]) -> dict | None:
    """The step in the contract's exact shape, or None when it breaks a rule."""
    if not isinstance(raw, dict):
        return None
    op = raw.get("op")

    if op == "back":
        return {"op": "back"}

    if op == "navigate":
        path = raw.get("path")
        return {"op": "navigate", "path": path} if isinstance(path, str) and path in screens else None

    if op == "scroll":
        if "ref" in raw:
            ref = raw.get("ref")
            el = elements.get(ref) if isinstance(ref, str) else None
            return {"op": "scroll", "ref": ref} if el is not None and not el.d else None
        to = raw.get("to")
        return {"op": "scroll", "to": to} if to in _SCROLL_TO else None

    if op not in ("click", "fill", "select"):
        return None
    ref = raw.get("ref")
    el = elements.get(ref) if isinstance(ref, str) else None
    if el is None or el.d:
        return None

    if op == "click":
        return {"op": "click", "ref": ref} if el.k != "heading" else None

    if op == "fill":
        text = raw.get("text")
        if el.k not in _FILLABLE or not isinstance(text, str):
            return None
        if not text.strip() or len(text) > MAX_FILL_CHARS:
            return None
        return {"op": "fill", "ref": ref, "text": text}

    # select
    option = raw.get("option")
    if el.k != "select" or not isinstance(option, str) or not option.strip():
        return None
    if el.o:
        wanted = option.strip().casefold()
        match = next((o for o in el.o if o.strip().casefold() == wanted), None)
        if match is None:
            return None
        option = match
    elif len(option) > MAX_FILL_CHARS:
        return None
    return {"op": "select", "ref": ref, "option": option}


def _plan(steps: list, reply: str | None, understood: bool) -> dict:
    return {"steps": steps, "reply": reply, "understood": understood, "intent": "action"}


def validate_plan(answer: dict | None, req: VoiceResolveRequest) -> dict:
    """`VoiceResolveResponse` built only from what survives the rules above."""
    if not isinstance(answer, dict):
        return _plan([], None, False)

    # A question is answered by POST /voice/ask, out loud; nothing runs on
    # screen. Steps and a reply that came with it are dropped: the client would
    # otherwise act on a request for information, or say a second answer.
    if answer.get("intent") == "question":
        if answer.get("steps"):
            log.info("[voice] model marked a question and still proposed steps; dropped them")
        return {"steps": [], "reply": None, "understood": True, "intent": "question"}

    reply = _reply(answer.get("reply"))
    raw_steps = answer.get("steps")
    if answer.get("understood") is False or not isinstance(raw_steps, list):
        return _plan([], reply, False)

    elements = {e.r: e for e in req.elements}
    screens = {s.p for s in req.screens}
    steps: list[dict] = []
    for raw in raw_steps[:MAX_STEPS]:
        step = _step(raw, elements, screens)
        if step is None:
            log.info("[voice] dropped model step %r and everything after it",
                     str(raw)[:120])
            break
        steps.append(step)
    if len(raw_steps) > MAX_STEPS and len(steps) == MAX_STEPS:
        log.info("[voice] model proposed %d steps; kept the first %d", len(raw_steps), MAX_STEPS)

    if not steps:
        return _plan([], reply, False)
    return _plan(steps, reply, True)
