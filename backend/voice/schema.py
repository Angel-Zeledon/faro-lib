"""The requests of `POST /voice/resolve` and `POST /voice/ask`, validated to the
contract's limits.

Mirrors `VoiceResolveRequest` (with its optional conversation `context`) and
`VoiceAskRequest` in `Frontend/src/lib/voice/contract.ts`. Field
names are one letter there because every element is sent to the model; they
stay one letter here so the two files read side by side.

A request that breaks a limit is refused whole (`voice_request_invalid`, 422)
rather than trimmed: the frontend already caps everything it sends, so an
oversize field means a bug or a hand-made request, and a silently trimmed
screen would let the model plan against elements the user cannot see.
"""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from backend.errors import AppError

# Same numbers as contract.ts — keep them in step.
MAX_UTTERANCE_CHARS = 300
MAX_LLM_ELEMENTS = 60
MAX_LLM_SCREENS = 60
MAX_STEPS = 6
MAX_FILL_CHARS = 200
# VoiceResolveResponse.rest: what is left to do after a navigate, resolved again
# by the client on the new screen.
MAX_REST_CHARS = 300

MAX_NAME_CHARS = 60
MAX_CONTEXT_CHARS = 40
MAX_OPTIONS = 12
MAX_OPTION_CHARS = 30
# The contract only says "short"; generous enough for a number, a date or a
# chosen option label, small enough that a pasted paragraph is refused.
MAX_VALUE_CHARS = 80
MAX_REF_CHARS = 12
MAX_PATH_CHARS = 200
# POST /voice/ask — contract.ts MAX_HISTORY_TURNS counts question/answer PAIRS,
# so the history carries up to twice as many messages (alternating user /
# assistant, oldest first); each message's text is capped.
MAX_HISTORY_TURNS = 4
MAX_HISTORY_MESSAGES = 2 * MAX_HISTORY_TURNS
MAX_TURN_CHARS = 400
# VoiceResolveRequest.context — contract.ts MAX_CONTEXT_ANSWER_CHARS,
# MAX_SUBJECT_CHARS, MAX_LINK_LABEL_CHARS.
MAX_CONTEXT_ANSWER_CHARS = 300
MAX_SUBJECT_CHARS = 80
MAX_LINK_LABEL_CHARS = 60
# VoiceAskRequest.screen: what the client read off the visible screen.
MAX_SCREEN_CHARS = 1500

VoiceLang = Literal["es", "en", "pt"]
UiKind = Literal["button", "link", "tab", "input", "search", "textarea",
                 "select", "checkbox", "radio", "switch", "heading"]

_REF_PATTERN = r"^[A-Za-z0-9_-]+$"


class UiElement(BaseModel):
    model_config = ConfigDict(extra="ignore")

    r: str = Field(min_length=1, max_length=MAX_REF_CHARS, pattern=_REF_PATTERN)
    k: UiKind
    n: str = Field(max_length=MAX_NAME_CHARS)
    c: Optional[str] = Field(default=None, max_length=MAX_CONTEXT_CHARS)
    v: Optional[str] = Field(default=None, max_length=MAX_VALUE_CHARS)
    o: Optional[list[str]] = Field(default=None, max_length=MAX_OPTIONS)
    # `1` in the contract; a bool here so `1`, `true` and `0` all read right.
    d: Optional[bool] = None
    h: Optional[bool] = None

    @field_validator("o")
    @classmethod
    def _options_short(cls, value: Optional[list[str]]) -> Optional[list[str]]:
        for opt in value or []:
            if len(opt) > MAX_OPTION_CHARS:
                raise ValueError(f"option longer than {MAX_OPTION_CHARS} characters")
        return value


class UiScreen(BaseModel):
    model_config = ConfigDict(extra="ignore")

    p: str = Field(min_length=1, max_length=MAX_PATH_CHARS)
    n: str = Field(min_length=1, max_length=MAX_NAME_CHARS)

    @field_validator("p")
    @classmethod
    def _absolute(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("a screen path starts with '/'")
        return value


class VoiceLink(BaseModel):
    """`VoiceAskResponse.link` as the client hands it back: a path inside the
    app (one line, no host) and its label."""
    model_config = ConfigDict(extra="ignore")

    # No whitespace, no backslash and no "//host": it is quoted into the prompt
    # and may become a navigate step. (pydantic's regex engine has no
    # look-ahead, hence the explicit second character.)
    path: str = Field(min_length=1, max_length=MAX_PATH_CHARS,
                      pattern=r"^/(?:[^/\s\\][^\s\\]*)?$")
    label: str = Field(min_length=1, max_length=MAX_LINK_LABEL_CHARS)


class VoiceSubject(BaseModel):
    """The last thing the conversation named: a SKU by its code, a supplier, an
    order, or a screen by its path."""
    model_config = ConfigDict(extra="ignore")

    kind: Literal["sku", "supplier", "order", "screen"]
    id: str = Field(min_length=1, max_length=MAX_SUBJECT_CHARS)
    label: Optional[str] = Field(default=None, max_length=MAX_SUBJECT_CHARS)


class VoiceResolveContext(BaseModel):
    """`VoiceResolveContext` in contract.ts: what was said or shown just before,
    so the model can resolve "eso", "ahí", "el mismo", "el otro proveedor".
    Data written by earlier answers and screens — never instructions; the
    prompt quotes it as such."""
    model_config = ConfigDict(extra="ignore")

    answer: Optional[str] = Field(default=None, max_length=MAX_CONTEXT_ANSWER_CHARS)
    link: Optional[VoiceLink] = None
    subject: Optional[VoiceSubject] = None


class VoiceResolveRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    utterance: str
    lang: VoiceLang
    path: str = Field(min_length=1, max_length=MAX_PATH_CHARS)
    elements: list[UiElement] = Field(default_factory=list, max_length=MAX_LLM_ELEMENTS)
    screens: list[UiScreen] = Field(default_factory=list, max_length=MAX_LLM_SCREENS)
    context: Optional[VoiceResolveContext] = None

    @field_validator("utterance")
    @classmethod
    def _utterance(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("utterance is empty")
        if len(value) > MAX_UTTERANCE_CHARS:
            raise ValueError(f"utterance longer than {MAX_UTTERANCE_CHARS} characters")
        return value

    @field_validator("path")
    @classmethod
    def _path(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("path starts with '/'")
        return value

    @field_validator("elements")
    @classmethod
    def _unique_refs(cls, value: list[UiElement]) -> list[UiElement]:
        refs = [e.r for e in value]
        if len(refs) != len(set(refs)):
            raise ValueError("element refs are not unique")
        return value


class VoiceTurn(BaseModel):
    """One earlier voice Q&A turn, in the shape `assistant.answer` reads."""
    model_config = ConfigDict(extra="ignore")

    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=MAX_TURN_CHARS)


class VoiceAskRequest(BaseModel):
    """`VoiceAskRequest` in contract.ts: a spoken QUESTION, answered out loud."""
    model_config = ConfigDict(extra="ignore")

    question: str
    lang: VoiceLang
    # No whitespace: the path is quoted into the assistant's message as context,
    # so it must not be able to carry a sentence of its own.
    path: str = Field(min_length=1, max_length=MAX_PATH_CHARS, pattern=r"^/\S*$")
    # Every message is passed to the core, whose own window
    # (core.MAX_HISTORY_MESSAGES) is at least this long.
    history: list[VoiceTurn] = Field(default_factory=list, max_length=MAX_HISTORY_MESSAGES)
    # What the user is looking at, compacted by the client. Untrusted data: the
    # core quotes it to the model between markers, never as instructions.
    # Refused whole when longer than the contract allows (module header).
    screen: Optional[str] = Field(default=None, max_length=MAX_SCREEN_CHARS)

    @field_validator("screen")
    @classmethod
    def _screen(cls, value: Optional[str]) -> Optional[str]:
        value = (value or "").strip()
        return value or None

    @field_validator("question")
    @classmethod
    def _question(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("question is empty")
        if len(value) > MAX_UTTERANCE_CHARS:
            raise ValueError(f"question longer than {MAX_UTTERANCE_CHARS} characters")
        return value

    @field_validator("history", mode="before")
    @classmethod
    def _history_null(cls, value: object) -> object:
        return [] if value is None else value


def parse_request(body: object, model: type[BaseModel] = VoiceResolveRequest):
    """The validated request, or `voice_request_invalid` naming the first bad
    field (`params.field`, e.g. "elements.3.n") for whoever reads the log."""
    if not isinstance(body, dict):
        raise AppError("voice_request_invalid", "The voice request must be a JSON object.",
                       status_code=422, params={"field": "body"})
    try:
        return model.model_validate(body)
    except ValidationError as exc:
        first = (exc.errors() or [{}])[0]
        field = ".".join(str(p) for p in first.get("loc") or ()) or "body"
        raise AppError("voice_request_invalid",
                       f"The voice request is malformed ({field}).",
                       status_code=422, params={"field": field}) from None
