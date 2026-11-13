"""The model's answer, parsed defensively and validated against the request.

Nothing the model says is trusted. A step survives only when:

* its `op` is one of the contract's ops;
* every `ref` is one the request sent, and that element is not disabled;
* the op fits the element: `fill` only into input/search/textarea, `select`
  only on a select (and, when the screen listed its options, only one of them
  — answered with the screen's own spelling), never `click` a heading;
* a `navigate` path is exactly one of the request's screens, or exactly the
  conversation's link (`context.link.path`) when that link's screen is one of
  them (`navigable_paths`), or one of the request's screens followed by a
  query the APP MAP declares opens a form or section on that screen
  (`app_map.form_queries`, e.g. `/pedidos?new=1`) — and only when the user is
  not already on that screen, where the page would not read it again;
* a `fill` into a search box is a search term, not a sentence: at most
  `MAX_SEARCH_WORDS` words (the model once typed the whole request into the
  settings search);
* a `fill` text is a non-empty string of at most `MAX_FILL_CHARS`;
* a `setting` names a known key with one of its values (theme: dark / light /
  toggle; language: es / en / pt / next) — nothing else crosses;
* it is among the first `MAX_STEPS`.

`rest` (consecutive actions): the model sees only the current screen, so when a
`navigate` — or a click that opens a form — is followed by more work it stops
there and returns the remaining instruction as text, which the client resolves
again on the screen as it then is. A rest
survives only as one line of at most `MAX_REST_CHARS`, only when every step
before it survived, and never equal to the command itself (that would ask the
same thing forever). With a rest, the plan ends at its first `navigate`: steps
the model put after it would point at refs of a screen it has not seen.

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

from backend.assistant import app_map
from backend.voice.schema import MAX_FILL_CHARS, MAX_REST_CHARS, MAX_STEPS, VoiceResolveRequest

log = logging.getLogger(__name__)

MAX_REPLY_CHARS = 240
# A search term is a name or a code ("Aceite Vegetal Girasol 900 ml caja x 12"
# is nine words); a longer text in a search box is a request typed into it.
MAX_SEARCH_WORDS = 10
_SCROLL_TO = {"up", "down", "top", "bottom"}
_FILLABLE = {"input", "search", "textarea"}
_SETTING_VALUES = {
    "theme": {"dark", "light", "toggle"},
    "language": {"es", "en", "pt", "next"},
}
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


def _rest(raw: Any, utterance: str) -> str | None:
    """The instruction left for the next screen, or None."""
    if not isinstance(raw, str):
        return None
    text = " ".join(raw.split())
    if not text or len(text) > MAX_REST_CHARS:
        return None
    if text.casefold() == " ".join(utterance.split()).casefold():
        return None
    return text


def _navigable(path: Any, screens: set[str], current: str) -> bool:
    """`path` is a request screen as sent, or a request screen plus a query the
    APP MAP declares for it — never on the screen the user is already on (the
    page reads its query once, on load: a navigate there would do nothing)."""
    if not isinstance(path, str):
        return False
    if path in screens:
        return True
    base, sep, query = path.partition("?")
    return (bool(sep) and base in screens and base != current
            and query in app_map.form_queries(base))


def _step(raw: Any, elements: dict, screens: set[str], current: str = "") -> dict | None:
    """The step in the contract's exact shape, or None when it breaks a rule."""
    if not isinstance(raw, dict):
        return None
    op = raw.get("op")

    if op == "back":
        return {"op": "back"}

    if op == "setting":
        key, value = raw.get("key"), raw.get("value")
        allowed = _SETTING_VALUES.get(key) if isinstance(key, str) else None
        if allowed is None or not isinstance(value, str) or value not in allowed:
            return None
        return {"op": "setting", "key": key, "value": value}

    if op == "navigate":
        path = raw.get("path")
        if _navigable(path, screens, current):
            return {"op": "navigate", "path": path}
        # A query the APP MAP does not declare is one the model made up
        # ("/archivos?new=1"). Dropping the whole step left the user hearing
        # "Voy a abrir…" and then nothing; the screen itself is still the right
        # place, so open it without the query. Never a screen the request did
        # not offer, and never the one the user is already on.
        if isinstance(path, str):
            base = _base_path(path)
            if base != path and base in screens and base != current:
                return {"op": "navigate", "path": base}
        return None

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
        if el.k == "search" and len(text.split()) > MAX_SEARCH_WORDS:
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


def _base_path(path: str) -> str:
    return path.split("?", 1)[0].split("#", 1)[0]


def navigable_paths(req: VoiceResolveRequest) -> set[str]:
    """Every path a `navigate` step may take: the request's screens, plus the
    conversation's link (`context.link.path`, "vamos ahí") exactly as sent —
    and only when that link's own screen is one of the request's screens. A
    path that merely looks like the link, or a link to a screen the request did
    not offer, is not in the set."""
    paths = {s.p for s in req.screens}
    link = req.context.link if req.context else None
    if link is not None and _base_path(link.path) in paths:
        paths.add(link.path)
    return paths


# ── Deterministic repairs (prod eval vs gpt-4.1-mini, 2026-11-11) ───────────
# Two misses the model made often enough to stop leaving them to it:
#   * it navigated to the right screen and left no `rest`, so the form the
#     user asked for never opened ("¿cómo conecto mi base de datos?");
#   * it answered a data question with no steps and understood=false
#     ("¿qué tengo que pedir hoy?" said "you are already on that screen").

_QUESTION_OPENERS = (
    "que ", "qué ", "cuanto", "cuánto", "cuanta", "cuánta", "cual", "cuál", "por que", "por qué",
    "porque", "quien", "quién", "donde", "dónde", "cuando", "cuándo", "dime", "explica",
    "what", "how much", "how many", "which", "why", "who", "when", "tell me", "explain",
    "quanto", "quanta", "qual", "quais", "por que", "quem", "onde", "me diz", "me diga", "explique",
)


def looks_like_question(utterance: str) -> bool:
    """A spoken QUESTION by its shape: «¿…?», or an interrogative / "tell me"
    opener. Used only when the model returned no runnable plan."""
    text = " ".join(str(utterance or "").split()).casefold()
    if not text:
        return False
    if text.startswith("¿") or text.endswith("?"):
        return True
    text = text.lstrip("¡¿ ")
    return any(text.startswith(o) for o in _QUESTION_OPENERS)


_PRESS = {"es": ("pulsa «{0}»", " y luego pulsa «{0}»"),
          "en": ("press «{0}»", " and then press «{0}»"),
          "pt": ("toque em «{0}»", " e depois toque em «{0}»")}


def task_rest(utterance: str, path: str, lang: str) -> str | None:
    """The `rest` the app map gives for `utterance` on screen `path`: press the
    button that starts the best-matching task there, and then the one choice
    inside it the user named («Base de datos» for "conectar mi base de datos").
    The last control a task lists is its submit, never chosen here."""
    from backend.assistant import app_map
    lang = lang if lang in _PRESS else "es"
    task = app_map.best_task(utterance, path)
    if task is None:
        return None
    first, then = _PRESS[lang]
    text = first.format(task.button.get(lang))
    words = app_map.words(utterance)
    for choice in task.then[:-1]:
        if app_map.overlaps(words, choice.get(lang)):
            text += then.format(choice.get(lang))
            break
    return text if len(text) <= MAX_REST_CHARS else None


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
        return _no_plan(reply, req)

    rest = _rest(answer.get("rest"), req.utterance)
    if answer.get("rest") is not None and rest is None:
        log.info("[voice] dropped the model's rest (not a line of at most %d chars, or the "
                 "command itself)", MAX_REST_CHARS)

    elements = {e.r: e for e in req.elements}
    screens = navigable_paths(req)
    current = _base_path(req.path)
    steps: list[dict] = []
    complete = True
    for raw in raw_steps[:MAX_STEPS]:
        step = _step(raw, elements, screens, current)
        if step is None:
            log.info("[voice] dropped model step %r and everything after it",
                     str(raw)[:120])
            complete = False
            break
        steps.append(step)
        if rest and step["op"] == "navigate":
            if len(raw_steps) > len(steps):
                log.info("[voice] dropped %d model steps after a navigate; rest carries them",
                         len(raw_steps) - len(steps))
            break
    if len(raw_steps) > MAX_STEPS and len(steps) == MAX_STEPS:
        log.info("[voice] model proposed %d steps; kept the first %d", len(raw_steps), MAX_STEPS)

    if not steps:
        return _no_plan(reply, req)
    plan = _plan(steps, reply, True)
    # A plan with a hole is not the plan asked for: nothing runs after it.
    if rest and complete:
        plan["rest"] = rest
    elif complete and steps[-1]["op"] == "navigate":
        filled = task_rest(req.utterance, _base_path(steps[-1]["path"]), req.lang)
        if filled:
            log.info("[voice] the model left no rest after a navigate; the app map gave one")
            plan["rest"] = filled
    return plan


def _no_plan(reply: str | None, req: VoiceResolveRequest) -> dict:
    """Nothing runnable. A data question goes to /voice/ask instead of a
    "didn't understand"."""
    if looks_like_question(req.utterance):
        log.info("[voice] no plan for a spoken question; answered as a question")
        return {"steps": [], "reply": None, "understood": True, "intent": "question"}
    return _plan([], reply, False)
