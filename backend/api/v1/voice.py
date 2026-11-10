"""Voice mode: plan UI steps for a spoken command (`backend/voice/`).

    POST /voice/resolve   VoiceResolveRequest -> VoiceResolveResponse
    POST /voice/ask       VoiceAskRequest -> VoiceAskResponse
                          (Frontend/src/lib/voice/contract.ts)

Any signed-in role may call both. Resolve only PLANS: the steps run in the
user's own browser, with the user's own session, so they can do exactly what the
user could do by hand — and the API behind each button still checks the role.
Ask only READS: the assistant core answers with the caller's role, through the
same GET reads the screens use.

Internal tag (`backend/api/public_surface.py`): an API key has no screen to
drive.
"""
from __future__ import annotations

import json

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool

from backend.auth.guards import CurrentUser, get_current_user
from backend.errors import AppError
from backend.schemas.common import ok
from backend.voice import ask, resolve
from backend.voice.schema import VoiceAskRequest, parse_request
from backend.api.v1.voice_transcribe import router as _transcribe_router

router = APIRouter(tags=["voice"])
# Server transcription (GET /voice/capabilities, POST /voice/transcribe) lives in
# its own module; included here so it carries this router's `voice` tag.
router.include_router(_transcribe_router)


async def _json_body(request: Request) -> object:
    """The body, read here so a malformed one is `voice_request_invalid`, not
    FastAPI's generic 422."""
    raw = await request.body()
    try:
        return json.loads(raw or b"null")
    except (ValueError, UnicodeDecodeError):
        raise AppError("voice_request_invalid", "The voice request is not valid JSON.",
                       status_code=422, params={"field": "body"}) from None


@router.post("/voice/resolve")
async def resolve_voice_command(request: Request, user: CurrentUser = Depends(get_current_user)):
    """The model call runs in the thread pool: it blocks, and on the event loop
    it would stall every other request."""
    req = parse_request(await _json_body(request))
    result = await run_in_threadpool(resolve, user.tenant_id, user.user_id, req)
    return ok(result)


@router.post("/voice/ask")
async def ask_voice_question(request: Request, user: CurrentUser = Depends(get_current_user)):
    """A spoken question, answered in 1-3 sentences made to be heard. Never a
    503 for a missing key or a failing model (the answer then comes from the
    data by rules, `source: "rules"`); nothing is saved as a chat."""
    req = parse_request(await _json_body(request), VoiceAskRequest)
    result = await run_in_threadpool(ask, user.tenant_id, user.user_id, user.role, req)
    return ok(result)
