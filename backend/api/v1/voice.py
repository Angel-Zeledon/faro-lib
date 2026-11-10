"""Voice mode: plan UI steps for a spoken command (`backend/voice/`).

    POST /voice/resolve   VoiceResolveRequest -> VoiceResolveResponse
                          (Frontend/src/lib/voice/contract.ts)

Any signed-in role may call it: it only PLANS. The steps run in the user's own
browser, with the user's own session, so they can do exactly what the user
could do by hand — and the API behind each button still checks the role.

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
from backend.voice import resolve
from backend.voice.schema import parse_request
from backend.api.v1.voice_transcribe import router as _transcribe_router

router = APIRouter(tags=["voice"])
# Server transcription (GET /voice/capabilities, POST /voice/transcribe) lives in
# its own module; included here so it carries this router's `voice` tag.
router.include_router(_transcribe_router)


@router.post("/voice/resolve")
async def resolve_voice_command(request: Request, user: CurrentUser = Depends(get_current_user)):
    """The body is read here (a malformed one is `voice_request_invalid`, not
    FastAPI's generic 422), and the model call runs in the thread pool: it
    blocks, and on the event loop it would stall every other request."""
    raw = await request.body()
    try:
        body = json.loads(raw or b"null")
    except (ValueError, UnicodeDecodeError):
        raise AppError("voice_request_invalid", "The voice request is not valid JSON.",
                       status_code=422, params={"field": "body"}) from None
    req = parse_request(body)
    result = await run_in_threadpool(resolve, user.tenant_id, user.user_id, req)
    return ok(result)
