"""Voice mode's server transcription (`backend/voice/transcribe.py`).

    GET  /voice/capabilities  -> VoiceCapabilities
    POST /voice/transcribe    multipart file + lang + hints -> VoiceTranscribeResponse
                              (Frontend/src/lib/voice/contract.ts)

Any signed-in role may call both: transcribing a clip changes nothing, and a
viewer may speak to voice mode like anyone else. Included by
`backend/api/v1/voice.py`, so it carries that router's internal `voice` tag
(`backend/api/public_surface.py`): an API key has no microphone.

The body is read here with a hard byte ceiling BEFORE it is parsed: Starlette's
form parser would otherwise spool an upload of any size to disk first.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request as StarletteRequest

from backend.auth.guards import CurrentUser, get_current_user
from backend.schemas.common import ok
from backend.voice import quota as voice_quota
from backend.voice import transcribe as stt

router = APIRouter()

# The clip plus the multipart framing, `lang` and up to MAX_HINTS hints of
# MAX_HINT_CHARS characters (4 bytes each at worst, JSON-quoted).
_MAX_BODY_BYTES = stt.MAX_CLIP_BYTES + 64 * 1024


async def _read_capped(request: Request) -> bytes:
    declared = request.headers.get("content-length")
    if declared and declared.isdigit() and int(declared) > _MAX_BODY_BYTES:
        raise stt.invalid("file", "too_large", max_bytes=stt.MAX_CLIP_BYTES)
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > _MAX_BODY_BYTES:
            raise stt.invalid("file", "too_large", max_bytes=stt.MAX_CLIP_BYTES)
        chunks.append(chunk)
    return b"".join(chunks)


@router.get("/voice/capabilities")
async def voice_capabilities(user: CurrentUser = Depends(get_current_user)):
    """No network call: one row read, so the client can ask on every open."""
    return ok(await run_in_threadpool(stt.capabilities, user.tenant_id))


@router.post("/voice/transcribe")
async def transcribe_voice_clip(request: Request, user: CurrentUser = Depends(get_current_user)):
    # Unavailable is answered before the clip is even read: the client then
    # uses the browser's recogniser, and nothing was uploaded for nothing.
    caps = await run_in_threadpool(stt.capabilities, user.tenant_id)
    if not caps["server_transcription"]:
        raise stt.unavailable()
    # The day's seconds already spent: refused before a 2 MB clip is read. The
    # authoritative, race-free reservation happens in `stt.transcribe`.
    await run_in_threadpool(voice_quota.ensure_room, user.tenant_id, voice_quota.TRANSCRIPTION)

    ctype = (request.headers.get("content-type") or "").split(";", 1)[0].strip().lower()
    if ctype != "multipart/form-data":
        raise stt.invalid("body", "not_multipart")
    body = await _read_capped(request)

    sent = body

    async def _replay():
        nonlocal sent
        chunk, sent = sent, b""
        return {"type": "http.request", "body": chunk, "more_body": False}

    try:
        form = await StarletteRequest(request.scope, _replay).form(max_files=1, max_fields=4)
    except Exception:  # noqa: BLE001 - a malformed multipart body is the client's error
        raise stt.invalid("body", "not_multipart") from None
    try:
        upload = form.get("file")
        if upload is None or isinstance(upload, str) or not hasattr(upload, "read"):
            raise stt.invalid("file", "missing")
        content_type = stt.normalise_content_type(getattr(upload, "content_type", None))
        if content_type is None:
            raise stt.invalid("file", "unsupported_type",
                              accepted=sorted(set(stt.AUDIO_TYPES)))
        audio = await upload.read(stt.MAX_CLIP_BYTES + 1)
        if len(audio) > stt.MAX_CLIP_BYTES:
            raise stt.invalid("file", "too_large", max_bytes=stt.MAX_CLIP_BYTES)
        if not audio:
            raise stt.invalid("file", "empty")
        lang = stt.parse_lang(form.get("lang"))
        hints = stt.parse_hints(form.get("hints"))
    finally:
        await form.close()

    result = await run_in_threadpool(stt.transcribe, user.tenant_id, user.user_id,
                                     audio=audio, content_type=content_type,
                                     lang=lang, hints=hints)
    return ok(result)
