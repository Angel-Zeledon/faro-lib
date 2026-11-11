"""GET /voice/capabilities and POST /voice/transcribe (backend/voice/transcribe.py).

OpenAI is the local fake in `fake_llm_server.py` (conftest refuses any
non-loopback address, so nothing here can reach or bill a real key). Every test
asserts on what the browser receives AND on what was — or was not — sent to
the provider, because the two promises of this endpoint are "the clip goes to
the company's own OpenAI key, biased by the hints" and "a bad clip never leaves
the server".
"""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timezone

import pytest

from backend.ai.providers import catalog, store
from backend.db.connection import execute, query_one
from backend.tests.fake_llm_server import FakeProvider, Reply, openai_error
from backend.voice import transcribe as stt

CAPS = "/api/v1/voice/capabilities"
URL = "/api/v1/voice/transcribe"
KEY = "sk-test-" + "T" * 24 + "stt9"
INSTANCE_KEY = "sk-instance-deepseek-" + "D" * 20
CLIP = b"\x1aE\xdf\xa3" + b"\x00fake-webm-opus-frames" * 50


# ── Fixtures ────────────────────────────────────────────────────────────────

@pytest.fixture
def fake():
    f = FakeProvider()
    yield f
    f.close()


@pytest.fixture(autouse=True)
def fast_and_local(monkeypatch):
    """Loopback allowed (the fake lives there), short timeouts, and an instance
    DeepSeek key that must never travel with a transcription."""
    from backend.config import settings
    monkeypatch.setattr(settings, "ai_provider_allow_private_hosts", True)
    monkeypatch.setattr(settings, "ai_provider_connect_timeout_s", 1.0)
    monkeypatch.setattr(settings, "ai_provider_breaker_threshold", 5)
    monkeypatch.setattr(settings, "ai_provider_breaker_cooldown_s", 60)
    monkeypatch.setattr(settings, "deepseek_api_key", INSTANCE_KEY, raising=False)


@pytest.fixture
def openai_fake(fake, monkeypatch):
    """The `openai` catalogue entry pointed at the fake."""
    spec = catalog.PROVIDERS["openai"]
    monkeypatch.setitem(catalog.PROVIDERS, "openai",
                        dataclasses.replace(spec, base_url=fake.base + "/v1"))
    fake.on("/audio/transcriptions", Reply(200, {"text": " Aceite Girasol La Favorita x12 "}))
    return fake


def _store(tid: str, provider="openai", model="gpt-4.1-mini", key=KEY, enabled=True, **kw):
    """Through the same store call the settings card's PUT /ai-provider/config uses."""
    store.save(tid, provider=provider, model=model, base_url=kw.get("base_url", ""),
               api_key=key, organization=kw.get("organization", ""),
               project=kw.get("project", ""), temperature=None, max_tokens=None,
               enabled=enabled, actor="usr_test")


def _post(client, headers, *, clip=CLIP, ctype="audio/webm", lang="es", hints=None,
          filename="voice.webm"):
    data = {"lang": lang}
    if hints is not None:
        data["hints"] = hints if isinstance(hints, str) else json.dumps(hints)
    if clip is None:
        # Still multipart, just without the file part.
        files = {k: (None, v) for k, v in data.items()}
        return client.post(URL, headers=headers, files=files)
    files = {"file": (filename, clip, ctype)}
    return client.post(URL, headers=headers, data=data, files=files)


def _row(tid: str) -> dict:
    return query_one("SELECT * FROM tenant_ai_providers WHERE tenant_id = %s", (tid,)) or {}


def _sent(fake: FakeProvider):
    return fake.calls("/audio/transcriptions")


def _field(body: bytes, name: str) -> str:
    """The value of a plain multipart field in a raw body."""
    marker = f'name="{name}"'.encode()
    at = body.index(marker)
    start = body.index(b"\r\n\r\n", at) + 4
    end = body.index(b"\r\n--", start)
    return body[start:end].decode("utf-8")


# ── Capabilities ────────────────────────────────────────────────────────────

class TestCapabilities:

    def test_no_provider_stored_means_no_server_transcription(self, client, auth_headers):
        r = client.get(CAPS, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"server_transcription": False}

    def test_openai_stored_and_enabled_turns_it_on(self, client, auth_headers, test_tenant):
        _store(test_tenant["id"])
        r = client.get(CAPS, headers=auth_headers)
        assert r.json()["data"] == {"server_transcription": True}

    @pytest.mark.parametrize("provider,extra", [
        ("deepseek", {}),
        ("groq", {}),
        # Azure OpenAI is the `custom` provider: not offered (see module header).
        ("custom", {"base_url": "https://acme.openai.azure.com/openai/deployments/x"}),
    ])
    def test_any_other_provider_is_off(self, client, auth_headers, test_tenant, provider, extra):
        _store(test_tenant["id"], provider=provider, model="m-1", **extra)
        r = client.get(CAPS, headers=auth_headers)
        assert r.json()["data"] == {"server_transcription": False}

    def test_a_disabled_openai_provider_is_off(self, client, auth_headers, test_tenant):
        _store(test_tenant["id"], enabled=False)
        assert client.get(CAPS, headers=auth_headers).json()["data"]["server_transcription"] is False

    def test_an_unreadable_key_is_off(self, client, auth_headers, test_tenant):
        _store(test_tenant["id"])
        execute("UPDATE tenant_ai_providers SET api_key_enc = 'gAAAAA-not-a-token' "
                "WHERE tenant_id = %s", (test_tenant["id"],))
        assert client.get(CAPS, headers=auth_headers).json()["data"]["server_transcription"] is False

    def test_a_viewer_may_ask_and_no_token_is_401(self, client, viewer_headers, test_tenant):
        _store(test_tenant["id"])
        r = client.get(CAPS, headers=viewer_headers)
        assert r.status_code == 200 and r.json()["data"]["server_transcription"] is True
        assert client.get(CAPS).status_code == 401

    def test_the_routes_are_not_on_the_api_key_surface(self):
        from backend.api.public_surface import INTERNAL_TAGS
        from backend.main import app
        tags = {tuple(r.tags) for r in app.routes
                if getattr(r, "path", "") in (URL, CAPS)}
        assert tags == {("voice",)}
        assert "voice" in INTERNAL_TAGS


# ── Transcription: the happy path and what is sent ──────────────────────────

class TestTranscribe:

    def test_without_openai_it_is_409_and_nothing_is_sent(self, client, auth_headers,
                                                         test_tenant, openai_fake):
        r = _post(client, auth_headers)
        assert r.status_code == 409, r.text
        assert r.json()["error_code"] == "voice_transcription_unavailable"
        _store(test_tenant["id"], provider="deepseek", model="deepseek-chat")
        r = _post(client, auth_headers)
        assert r.status_code == 409
        assert openai_fake.requests == []

    def test_no_token_is_401_and_nothing_is_sent(self, client, test_tenant, openai_fake):
        _store(test_tenant["id"])
        assert _post(client, {}).status_code == 401
        assert openai_fake.requests == []

    def test_a_viewer_gets_the_text_stripped(self, client, viewer_headers, test_tenant,
                                             openai_fake):
        _store(test_tenant["id"])
        r = _post(client, viewer_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"text": "Aceite Girasol La Favorita x12"}

    def test_the_request_carries_model_language_prompt_and_the_company_key(
            self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"], organization="org-acme", project="proj_stock")
        hints = ["Compras", "Aceite Girasol La Favorita", "Distribuidora Sur"]
        r = _post(client, auth_headers, lang="pt", hints=hints,
                  ctype="audio/webm;codecs=opus")
        assert r.status_code == 200, r.text

        sent = _sent(openai_fake)
        assert len(sent) == 1
        req = sent[0]
        assert req.method == "POST" and req.path == "/v1/audio/transcriptions"
        assert req.headers["authorization"] == f"Bearer {KEY}"
        assert req.headers["openai-organization"] == "org-acme"
        assert req.headers["openai-project"] == "proj_stock"
        assert req.headers["content-type"].startswith("multipart/form-data; boundary=")
        body = req.body
        assert isinstance(body, bytes)
        assert _field(body, "model") == "gpt-4o-mini-transcribe"
        assert _field(body, "language") == "pt"
        assert _field(body, "response_format") == "json"
        assert _field(body, "prompt") == (
            "Vocabulary that may appear: Compras, Aceite Girasol La Favorita, Distribuidora Sur.")
        # The clip itself, named so OpenAI reads it as webm, with its type.
        assert b'name="file"; filename="clip.webm"' in body
        assert b"Content-Type: audio/webm" in body
        assert CLIP in body
        # Never the instance's DeepSeek key, anywhere.
        everything = json.dumps(req.headers).encode() + body
        assert INSTANCE_KEY.encode() not in everything

    @pytest.mark.parametrize("ctype,filename", [
        ("audio/ogg", "clip.ogg"), ("audio/mp4", "clip.mp4"), ("audio/wav", "clip.wav"),
        ("audio/x-wav", "clip.wav"), ("audio/mpeg", "clip.mp3"),
    ])
    def test_every_accepted_type_is_named_for_its_format(
            self, client, auth_headers, test_tenant, openai_fake, ctype, filename):
        _store(test_tenant["id"])
        assert _post(client, auth_headers, ctype=ctype).status_code == 200
        assert f'filename="{filename}"'.encode() in _sent(openai_fake)[0].body

    def test_hints_are_trimmed_deduplicated_and_the_prompt_capped(
            self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        long_name = "Harina de Trigo Todo Uso Premium Extra Fina 25kg"  # 49 chars
        hints = ["  Arroz 1kg  ", "ARROZ 1KG", "", "   ", long_name, "arroz 1kg"]
        assert _post(client, auth_headers, hints=hints).status_code == 200
        prompt = _field(_sent(openai_fake)[0].body, "prompt")
        assert prompt == f"Vocabulary that may appear: Arroz 1kg, {long_name[:40].strip()}."

        # 80 hints of 40 chars would be ~3.4k characters: cut at a whole name.
        many = [f"Producto numero {i:02d} " + "x" * 30 for i in range(80)]
        assert _post(client, auth_headers, hints=many).status_code == 200
        prompt = _field(_sent(openai_fake)[1].body, "prompt")
        assert len(prompt) <= stt.MAX_PROMPT_CHARS
        assert prompt.endswith(".")
        names = prompt[len(stt.PROMPT_LEAD):-1].split(", ")
        assert names == [h[:40] for h in many[:len(names)]] and len(names) > 5

    def test_no_hints_sends_no_prompt(self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        assert _post(client, auth_headers).status_code == 200
        assert b'name="prompt"' not in _sent(openai_fake)[0].body

    @pytest.mark.parametrize("reply", [{"text": ""}, {"text": "   \n "}])
    def test_silence_is_an_empty_text(self, client, auth_headers, test_tenant, openai_fake, reply):
        _store(test_tenant["id"])
        openai_fake.on("/audio/transcriptions", Reply(200, reply))
        r = _post(client, auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"text": ""}

    def test_the_vocabulary_prompt_read_back_is_discarded(
            self, client, auth_headers, test_tenant, openai_fake):
        # Owner's report (2026-11-10): a clip with no clear speech came back as
        # the screen's names — a "command" the user never said.
        _store(test_tenant["id"])
        echo = ("Navegación principal, USD, Panel de compras, Asistente IA, Pronósticos, "
                "Pedidos 2, Inventario, Proveedores, Cerrar sesión.")
        openai_fake.on("/audio/transcriptions", Reply(200, {"text": echo}))
        hints = ["Panel de compras", "Asistente IA", "Pronósticos", "Inventario", "Proveedores"]
        r = _post(client, auth_headers, hints=json.dumps(hints))
        assert r.status_code == 200 and r.json()["data"]["text"] == ""

    def test_a_real_command_naming_a_hint_passes(self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        openai_fake.on("/audio/transcriptions", Reply(200, {"text": "Ve a proveedores."}))
        hints = ["Panel de compras", "Inventario", "Proveedores"]
        r = _post(client, auth_headers, hints=json.dumps(hints))
        assert r.json()["data"]["text"] == "Ve a proveedores."

    def test_seconds_are_returned_when_the_provider_reports_them(
            self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        openai_fake.on("/audio/transcriptions",
                       Reply(200, {"text": "hola", "usage": {"type": "duration", "seconds": 3}}))
        assert _post(client, auth_headers).json()["data"] == {"text": "hola", "seconds": 3.0}


# ── Refused before anything leaves ──────────────────────────────────────────

class TestRefusedLocally:

    @pytest.mark.parametrize("kwargs,field,reason", [
        ({"ctype": "text/plain"}, "file", "unsupported_type"),
        ({"ctype": "video/webm"}, "file", "unsupported_type"),
        ({"ctype": "application/octet-stream"}, "file", "unsupported_type"),
        ({"clip": b""}, "file", "empty"),
        ({"clip": None}, "file", "missing"),
        ({"lang": "fr"}, "lang", "unsupported"),
        ({"lang": ""}, "lang", "unsupported"),
        ({"hints": "not json"}, "hints", "not_json"),
        ({"hints": '{"a": 1}'}, "hints", "not_a_list"),
        ({"hints": [1, 2]}, "hints", "not_a_string"),
        ({"hints": [f"h{i}" for i in range(81)]}, "hints", "too_many"),
    ])
    def test_bad_input_is_422_and_nothing_is_sent(self, client, auth_headers, test_tenant,
                                                  openai_fake, kwargs, field, reason):
        _store(test_tenant["id"])
        r = _post(client, auth_headers, **kwargs)
        assert r.status_code == 422, r.text
        body = r.json()
        assert body["error_code"] == "voice_request_invalid"
        assert body["error_params"]["field"] == field
        assert body["error_params"]["reason"] == reason
        assert openai_fake.requests == []

    def test_a_clip_one_byte_over_the_limit_is_422(self, client, auth_headers, test_tenant,
                                                   openai_fake):
        _store(test_tenant["id"])
        r = _post(client, auth_headers, clip=b"\x00" * (stt.MAX_CLIP_BYTES + 1))
        assert r.status_code == 422
        assert r.json()["error_params"]["reason"] == "too_large"
        assert openai_fake.requests == []

    def test_a_body_past_the_ceiling_is_refused_before_parsing(
            self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        r = _post(client, auth_headers, clip=b"\x00" * (stt.MAX_CLIP_BYTES + 200_000))
        assert r.status_code == 422
        assert r.json()["error_params"] == {"field": "file", "reason": "too_large",
                                            "max_bytes": stt.MAX_CLIP_BYTES}
        assert openai_fake.requests == []

    def test_a_json_body_is_422(self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        r = client.post(URL, headers=auth_headers, json={"lang": "es"})
        assert r.status_code == 422
        assert r.json()["error_params"] == {"field": "body", "reason": "not_multipart"}
        assert openai_fake.requests == []

    def test_a_paused_provider_is_not_called(self, client, auth_headers, test_tenant, openai_fake):
        _store(test_tenant["id"])
        execute("UPDATE tenant_ai_providers SET breaker_opened_at = %s WHERE tenant_id = %s",
                (datetime.now(timezone.utc), test_tenant["id"]))
        r = _post(client, auth_headers)
        assert r.status_code == 502
        assert r.json()["error_params"] == {"reason": "paused"}
        assert openai_fake.requests == []


# ── Provider failures ───────────────────────────────────────────────────────

class TestProviderFailures:

    @pytest.mark.parametrize("reply,reason,code", [
        (Reply(401, openai_error("Incorrect API key provided: sk-test-***", "invalid_request_error",
                                 "invalid_api_key")), "invalid_key", "invalid_key"),
        (Reply(403, openai_error("Project does not have access", "invalid_request_error")),
         "invalid_key", "invalid_key"),
        (Reply(402, openai_error("Payment required", "billing_error")), "no_credit",
         "quota_exceeded"),
        (Reply(429, openai_error("You exceeded your current quota", "insufficient_quota",
                                 "insufficient_quota")), "no_credit", "quota_exceeded"),
        (Reply(429, openai_error("Rate limit reached", "requests", "rate_limit_exceeded"),
               headers={"Retry-After": "2"}), "rate_limited", "rate_limited"),
        (Reply(500, openai_error("The server had an error", "server_error")),
         "provider_error", "provider_down"),
        (Reply(400, openai_error("Audio file might be corrupted or unsupported",
                                 "invalid_request_error")), "provider_error", "bad_request"),
        (Reply(200, b"<html>not json</html>"), "provider_error", "malformed_response"),
        (Reply(200, {"transcript": "wrong shape"}), "provider_error", "malformed_response"),
        (Reply(200, b"", drop=True), "unreachable", "unreachable"),
    ])
    def test_each_failure_is_502_with_its_reason_and_recorded_once(
            self, client, auth_headers, test_tenant, openai_fake, reply, reason, code):
        tid = test_tenant["id"]
        _store(tid)
        openai_fake.on("/audio/transcriptions", reply)
        r = _post(client, auth_headers)
        assert r.status_code == 502, r.text
        body = r.json()
        assert body["error_code"] == "voice_transcription_failed"
        assert body["error_params"] == {"reason": reason}
        assert KEY not in r.text
        assert len(_sent(openai_fake)) == 1, "a transcription is never retried"
        row = _row(tid)
        assert row["last_failure_code"] == code
        assert KEY not in (row["last_failure_message"] or "")
        usage = query_one(
            "SELECT calls, failures FROM ai_provider_usage_daily "
            "WHERE tenant_id = %s AND model = %s", (tid, stt.TRANSCRIBE_MODEL))
        assert usage == {"calls": 1, "failures": 1}

    def test_a_slow_provider_is_a_timeout(self, client, auth_headers, test_tenant, openai_fake,
                                          monkeypatch):
        _store(test_tenant["id"])
        monkeypatch.setattr(stt, "TRANSCRIBE_TIMEOUT_S", 0.5)
        openai_fake.on("/audio/transcriptions", Reply(200, {"text": "late"}, delay_s=1.5))
        r = _post(client, auth_headers)
        assert r.status_code == 502
        assert r.json()["error_params"] == {"reason": "timeout"}
        assert _row(test_tenant["id"])["last_failure_code"] == "timeout"

    def test_repeated_dead_key_failures_pause_the_provider(
            self, client, auth_headers, test_tenant, openai_fake, monkeypatch):
        from backend.config import settings
        monkeypatch.setattr(settings, "ai_provider_breaker_threshold", 2)
        _store(test_tenant["id"])
        openai_fake.on("/audio/transcriptions",
                       Reply(401, openai_error("Incorrect API key", "invalid_request_error")))
        for _ in range(2):
            assert _post(client, auth_headers).json()["error_params"] == {"reason": "invalid_key"}
        assert _row(test_tenant["id"])["breaker_opened_at"] is not None
        r = _post(client, auth_headers)
        assert r.json()["error_params"] == {"reason": "paused"}
        assert len(_sent(openai_fake)) == 2


# ── Writes and the per-tenant rate limit ────────────────────────────────────

def _counts(tid: str) -> dict:
    def n(sql):
        return query_one(sql, (tid,))["n"]
    return {
        "chats": n("SELECT COUNT(*) AS n FROM chats WHERE tenant_id = %s"),
        "chat_messages": n("SELECT COUNT(*) AS n FROM chat_messages WHERE tenant_id = %s"),
        "activity_logs": n("SELECT COUNT(*) AS n FROM activity_logs WHERE tenant_id = %s"),
        "sessions": n("SELECT COUNT(*) AS n FROM sessions WHERE tenant_id = %s"),
    }


class TestWritesAndRateLimit:

    def test_a_transcription_writes_only_the_provider_bookkeeping(
            self, client, auth_headers, test_tenant, openai_fake):
        tid = test_tenant["id"]
        _store(tid)
        execute("UPDATE tenant_ai_providers SET consecutive_failures = 3 WHERE tenant_id = %s",
                (tid,))
        openai_fake.on("/audio/transcriptions", Reply(200, {
            "text": "pedir arroz",
            "usage": {"type": "tokens", "input_tokens": 57, "output_tokens": 4}}))
        before = _counts(tid)
        for _ in range(2):
            assert _post(client, auth_headers).status_code == 200
        assert _counts(tid) == before
        row = _row(tid)
        assert row["last_success_at"] is not None and row["consecutive_failures"] == 0
        usage = query_one(
            "SELECT calls, failures, input_tokens, output_tokens FROM ai_provider_usage_daily "
            "WHERE tenant_id = %s AND model = %s", (tid, stt.TRANSCRIBE_MODEL))
        assert usage == {"calls": 2, "failures": 0, "input_tokens": 114, "output_tokens": 8}
        # The chat model's meter is untouched by a transcription.
        assert query_one("SELECT COUNT(*) AS n FROM ai_provider_usage_daily "
                         "WHERE tenant_id = %s AND model = 'gpt-4.1-mini'", (tid,))["n"] == 0

    def test_the_tenant_window_refuses_the_call_past_the_limit(
            self, client, auth_headers, test_tenant, openai_fake, monkeypatch):
        from backend.config import settings
        monkeypatch.setattr(settings, "testing_mode", False)
        monkeypatch.setattr(stt, "RATE_LIMIT_MAX", 3)
        tid = test_tenant["id"]
        _store(tid)
        key = f"voice-stt:{tid}"
        try:
            for i in range(3):
                r = _post(client, auth_headers)
                assert r.status_code == 200, f"call {i + 1}: {r.text}"
            r = _post(client, auth_headers)
            assert r.status_code == 429
            assert r.json()["error_code"] == "too_many_attempts"
            assert len(_sent(openai_fake)) == 3, "the refused clip must not reach OpenAI"
            assert query_one("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s",
                             (key,))["n"] == 3
            # Its own bucket: the planner's window is untouched.
            assert query_one("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s",
                             (f"voice:{tid}",))["n"] == 0
        finally:
            execute("DELETE FROM auth_rate_events WHERE key = %s", (key,))


def test_the_default_limit_is_the_documented_one():
    assert (stt.RATE_LIMIT_MAX, stt.RATE_LIMIT_WINDOW_S) == (40, 60)
