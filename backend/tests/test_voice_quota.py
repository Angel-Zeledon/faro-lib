"""Voice mode's daily ceilings (backend/voice/quota.py).

`max_voice_ai_calls_per_day` counts /voice/resolve and /voice/ask (one each);
`max_voice_transcription_seconds_per_day` counts seconds of audio sent to
/voice/transcribe. What has to be true:

1. Each ceiling is enforced at exactly the tier's number: the last unit goes
   through, the next request is refused with the structured 403 every other
   ceiling uses — and the refused request never reaches the provider.
2. N simultaneous requests with one unit left: exactly one reaches the model.
3. Corporate is unlimited (still counted, for the usage panel).
4. The counter is per UTC day: tomorrow starts at zero, and the refusal says
   when (`resets_at`).
5. Only what reached the provider stays counted: no key / breaker open is
   given back; a provider failure is not.
6. GET /entitlements reports the day's usage next to the ceilings.

The local .env runs TESTING_MODE=true, which bypasses every ceiling, so every
enforcing test turns it off itself (fixture `enforced`).
"""
from __future__ import annotations

import dataclasses
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from backend.ai.local_llm import LLMNotConfigured
from backend.ai.providers import catalog, store
from backend.assistant.core import AssistantReply
from backend.db.connection import execute, query, query_one
from backend.entitlements.plans import CORPORATE, DEMO, FREE, MAX, PLANS, PRO
from backend.tests.fake_llm_server import FakeProvider, Reply
from backend.tests.test_voice_resolve import _answer, _request
from backend.voice import quota

RESOLVE = "/api/v1/voice/resolve"
ASK = "/api/v1/voice/ask"
STT = "/api/v1/voice/transcribe"
KEY = "sk-test-" + "Q" * 24 + "quo9"
# 6,000 bytes of "webm": estimated at 6000 / 3000 = 2 seconds.
CLIP = b"\x1aE\xdf\xa3" + b"\x00" * 5996


# ── Fixtures and helpers ─────────────────────────────────────────────────────

@pytest.fixture
def enforced(monkeypatch, test_tenant):
    """Ceilings on (TESTING_MODE off), and the rate-limit windows this turns on
    cleaned afterwards (they are keyed by text, not owned by the tenant)."""
    from backend.config import settings
    monkeypatch.setattr(settings, "testing_mode", False)
    yield
    tid = test_tenant["id"]
    execute("DELETE FROM auth_rate_events WHERE key IN (%s, %s, %s)",
            (f"voice:{tid}", f"voice-ask:{tid}", f"voice-stt:{tid}"))


@pytest.fixture
def fake_llm(monkeypatch):
    """The instance model, faked: `fake_llm(reply)` -> the list of calls it got.
    `reply` may be an exception to raise."""
    def install(reply):
        calls: list[dict] = []
        lock = threading.Lock()

        class _Messages:
            def create(self, **kw):
                from backend.ai.local_llm import _ContentBlock, _LLMResponse, _Usage
                with lock:
                    calls.append(kw)
                if isinstance(reply, BaseException):
                    raise reply
                return _LLMResponse(content=[_ContentBlock(text=reply)],
                                    usage=_Usage(input_tokens=10, output_tokens=5))

        class _Client:
            messages = _Messages()

        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client",
                            lambda *a, **k: _Client())
        return calls
    return install


@pytest.fixture
def fake_core(monkeypatch):
    """The assistant core, faked: `fake_core(**reply_fields)` -> its calls."""
    def install(**fields):
        calls: list[dict] = []

        def _answer_core(tenant_id, user_id, channel, message, history=None, **kw):
            calls.append({"tenant_id": tenant_id})
            return AssistantReply(text="Pide aceite hoy.",
                                  source=fields.get("source", "assistant"),
                                  language="es", channel=channel,
                                  **{k: v for k, v in fields.items() if k != "source"})
        monkeypatch.setattr("backend.assistant.answer", _answer_core)
        return calls
    return install


@pytest.fixture
def openai_fake(monkeypatch):
    """The company's OpenAI pointed at a loopback fake (nothing can reach a real key)."""
    from backend.config import settings
    fake = FakeProvider()
    monkeypatch.setattr(settings, "ai_provider_allow_private_hosts", True)
    monkeypatch.setattr(settings, "ai_provider_connect_timeout_s", 1.0)
    spec = catalog.PROVIDERS["openai"]
    monkeypatch.setitem(catalog.PROVIDERS, "openai",
                        dataclasses.replace(spec, base_url=fake.base + "/v1"))
    fake.on("/audio/transcriptions", Reply(200, {"text": "pedir arroz"}))
    yield fake
    fake.close()


def _store_openai(tid: str) -> None:
    store.save(tid, provider="openai", model="gpt-4.1-mini", base_url="", api_key=KEY,
               organization="", project="", temperature=None, max_tokens=None,
               enabled=True, actor="usr_test")


def _tier(tid: str, tier: str) -> None:
    execute("UPDATE tenants SET tier = %s, quota = '{}'::jsonb WHERE id = %s", (tier, tid))


def _seed(tid: str, kind: str, amount: int, day=None) -> None:
    execute(
        """INSERT INTO voice_usage_daily (tenant_id, day, kind, amount) VALUES (%s, %s, %s, %s)
           ON CONFLICT (tenant_id, day, kind) DO UPDATE SET amount = EXCLUDED.amount""",
        (tid, day or quota.utc_day(), kind, amount))


def _used(tid: str, kind: str, day=None) -> int:
    row = query_one("SELECT amount FROM voice_usage_daily WHERE tenant_id = %s AND day = %s "
                    "AND kind = %s", (tid, day or quota.utc_day(), kind))
    return int(row["amount"]) if row else 0


def _limit_events(tid: str, limit_key: str) -> list[dict]:
    return query("SELECT action, resource FROM activity_logs WHERE tenant_id = %s "
                 "AND action = 'limit.reached' AND resource = %s", (tid, limit_key))


def _clip(client, headers, clip=CLIP):
    return client.post(STT, headers=headers, data={"lang": "es"},
                       files={"file": ("voice.webm", clip, "audio/webm")})


def _next_midnight_iso() -> str:
    today = datetime.now(timezone.utc).date()
    midnight = datetime(today.year, today.month, today.day, tzinfo=timezone.utc)
    return (midnight + timedelta(days=1)).isoformat()


# ── 0. The plan data ─────────────────────────────────────────────────────────

def test_the_ceilings_by_tier_are_the_owners_numbers():
    got = {t: (p.max_voice_ai_calls_per_day, p.max_voice_transcription_seconds_per_day)
           for t, p in PLANS.items()}
    assert got == {DEMO: (20, 300), FREE: (50, 900), PRO: (300, 3600),
                   MAX: (1000, 10_800), CORPORATE: (None, None)}


def test_the_refusal_is_the_shape_the_web_app_renders():
    from backend.error_codes import all_bridge_codes
    for key in quota.LIMIT_KEYS.values():
        assert f"plan_limit_{key}" in all_bridge_codes(), key


# ── 1. Enforced at exactly the limit, and a refusal never reaches the model ──

def test_resolve_takes_the_free_tiers_last_call_and_refuses_the_next(
        client, auth_headers, test_tenant, enforced, fake_llm):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    calls = fake_llm(_answer([{"op": "back"}]))
    _seed(tid, quota.AI, 49)

    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 200, r.text
    assert _used(tid, quota.AI) == 50 and len(calls) == 1

    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 403
    body = r.json()
    assert body["error_code"] == "PLAN_LIMIT_REACHED"
    assert body["error_params"] == {
        "limit": "max_voice_ai_calls_per_day", "current": 50, "max": 50, "tier": "free",
        "kind": "ai", "resets_at": _next_midnight_iso()}
    assert len(calls) == 1, "the refused command must not reach the model"
    assert _used(tid, quota.AI) == 50

    # A second refusal the same day is not a second activity event.
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 403
    assert len(_limit_events(tid, "max_voice_ai_calls_per_day")) == 1
    assert len(calls) == 1


def test_ask_shares_the_ai_ceiling_with_resolve(
        client, auth_headers, test_tenant, enforced, fake_llm, fake_core):
    tid = test_tenant["id"]
    _tier(tid, PRO)
    llm_calls = fake_llm(_answer([{"op": "back"}]))
    core_calls = fake_core()
    _seed(tid, quota.AI, 298)

    assert client.post(ASK, json={"question": "¿Qué pido hoy?", "lang": "es", "path": "/hoy"},
                       headers=auth_headers).status_code == 200
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 200
    assert _used(tid, quota.AI) == 300

    r = client.post(ASK, json={"question": "¿Y mañana?", "lang": "es", "path": "/hoy"},
                    headers=auth_headers)
    assert r.status_code == 403
    assert r.json()["error_params"]["limit"] == "max_voice_ai_calls_per_day"
    assert r.json()["error_params"]["max"] == 300
    assert len(core_calls) == 1 and len(llm_calls) == 1
    assert _used(tid, quota.AI) == 300


def test_transcription_takes_the_demo_tiers_last_seconds_and_refuses_the_next(
        client, auth_headers, test_tenant, enforced, openai_fake):
    tid = test_tenant["id"]
    _tier(tid, DEMO)
    _store_openai(tid)
    _seed(tid, quota.TRANSCRIPTION, 299)

    r = _clip(client, auth_headers)
    assert r.status_code == 200, r.text
    # 299 + the 2-second estimate: the clip that crosses the line is let through.
    assert _used(tid, quota.TRANSCRIPTION) == 301
    assert len(openai_fake.calls("/audio/transcriptions")) == 1

    r = _clip(client, auth_headers)
    assert r.status_code == 403
    assert r.json()["error_code"] == "PLAN_LIMIT_REACHED"
    assert r.json()["error_params"] == {
        "limit": "max_voice_transcription_seconds_per_day", "current": 301, "max": 300,
        "tier": "demo", "kind": "transcription", "resets_at": _next_midnight_iso()}
    assert len(openai_fake.calls("/audio/transcriptions")) == 1, \
        "the refused clip must not reach OpenAI"
    assert _used(tid, quota.TRANSCRIPTION) == 301


def test_the_providers_reported_seconds_replace_the_estimate(
        client, auth_headers, test_tenant, enforced, openai_fake):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    _store_openai(tid)
    openai_fake.on("/audio/transcriptions", Reply(200, {
        "text": "hola", "usage": {"type": "duration", "seconds": 7.2}}))
    assert _clip(client, auth_headers).status_code == 200
    assert _used(tid, quota.TRANSCRIPTION) == 8  # 7.2 rounded up, not the 2 s estimate


def test_the_estimate_errs_high():
    # Our own client records at 32 kbps (~4,000 bytes/s): 20 s of it is never
    # estimated below 20 s.
    assert quota.estimate_seconds(b"x" * 80_000, "audio/webm") >= 20
    assert quota.estimate_seconds(b"x" * 10, "audio/ogg") == 1
    # A WAV header's byte rate is read: 16 kHz 16-bit mono = 32,000 B/s.
    header = (b"RIFF" + (0).to_bytes(4, "little") + b"WAVE" + b"fmt "
              + (16).to_bytes(4, "little") + (1).to_bytes(2, "little")
              + (1).to_bytes(2, "little") + (16_000).to_bytes(4, "little")
              + (32_000).to_bytes(4, "little") + (2).to_bytes(2, "little")
              + (16).to_bytes(2, "little") + b"data" + (0).to_bytes(4, "little"))
    assert len(header) == 44
    assert quota.estimate_seconds(header + b"\x00" * 96_000, "audio/wav") == 3
    # An unreadable header falls back to the lowest common PCM rate.
    assert quota.estimate_seconds(b"\x00" * 48_000, "audio/wav") == 3


# ── 2. Concurrency ───────────────────────────────────────────────────────────

def test_parallel_commands_with_one_call_left_reach_the_model_once(
        test_tenant, enforced, fake_llm):
    from backend.voice import service
    from backend.voice.schema import parse_request
    tid = test_tenant["id"]
    _tier(tid, DEMO)
    calls = fake_llm(_answer([{"op": "back"}]))
    _seed(tid, quota.AI, 19)
    req = parse_request(_request())
    barrier = threading.Barrier(8)

    def one(_):
        barrier.wait()
        try:
            service.resolve(tid, "usr_x", req)
            return "ok"
        except HTTPException as exc:
            return exc.detail["code"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(one, range(8)))
    assert sorted(outcomes) == ["PLAN_LIMIT_REACHED"] * 7 + ["ok"]
    assert len(calls) == 1
    assert _used(tid, quota.AI) == 20


def test_parallel_clips_with_seconds_left_reserve_once(test_tenant, enforced):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    _seed(tid, quota.TRANSCRIPTION, 899)
    barrier = threading.Barrier(6)

    def one(_):
        barrier.wait()
        try:
            quota.reserve(tid, quota.TRANSCRIPTION, 5)
            return "ok"
        except HTTPException:
            return "refused"

    with ThreadPoolExecutor(max_workers=6) as pool:
        outcomes = list(pool.map(one, range(6)))
    assert outcomes.count("ok") == 1
    assert _used(tid, quota.TRANSCRIPTION) == 904


# ── 3. Corporate is unlimited ────────────────────────────────────────────────

def test_corporate_is_never_refused_and_still_counted(
        client, auth_headers, test_tenant, enforced, fake_llm, openai_fake):
    tid = test_tenant["id"]
    _tier(tid, CORPORATE)
    calls = fake_llm(_answer([{"op": "back"}]))
    _seed(tid, quota.AI, 1_000_000)
    _seed(tid, quota.TRANSCRIPTION, 1_000_000)
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 200
    # Stored after the resolve: with OpenAI stored, resolve would go to it.
    _store_openai(tid)
    assert _clip(client, auth_headers).status_code == 200
    assert len(calls) == 1
    assert _used(tid, quota.AI) == 1_000_001
    assert _used(tid, quota.TRANSCRIPTION) == 1_000_002


def test_testing_mode_counts_but_never_refuses(client, auth_headers, test_tenant, fake_llm):
    tid = test_tenant["id"]
    _tier(tid, DEMO)
    fake_llm(_answer([{"op": "back"}]))
    _seed(tid, quota.AI, 20)
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 200
    assert _used(tid, quota.AI) == 21


def test_a_per_tenant_quota_override_wins_over_the_tier(
        client, auth_headers, test_tenant, enforced, fake_llm):
    from backend.db.connection import _json
    tid = test_tenant["id"]
    _tier(tid, FREE)
    execute("UPDATE tenants SET quota = %s WHERE id = %s",
            (_json({"max_voice_ai_calls_per_day": 1}), tid))
    fake_llm(_answer([{"op": "back"}]))
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 200
    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 403 and r.json()["error_params"]["max"] == 1


# ── 4. A new UTC day ─────────────────────────────────────────────────────────

def test_the_counter_starts_again_at_utc_midnight(
        client, auth_headers, test_tenant, enforced, fake_llm, monkeypatch):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    calls = fake_llm(_answer([{"op": "back"}]))
    late = datetime(2031, 3, 9, 23, 59, 58, tzinfo=timezone.utc)
    monkeypatch.setattr(quota, "_now", lambda: late)
    _seed(tid, quota.AI, 50, day=late.date())

    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 403
    assert r.json()["error_params"]["resets_at"] == "2031-03-10T00:00:00+00:00"
    assert calls == []

    early = datetime(2031, 3, 10, 0, 0, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(quota, "_now", lambda: early)
    assert client.post(RESOLVE, json=_request(), headers=auth_headers).status_code == 200
    assert len(calls) == 1
    assert _used(tid, quota.AI, day=early.date()) == 1
    assert _used(tid, quota.AI, day=late.date()) == 50, "yesterday's row is left as it was"


# ── 5. Only what reached the provider stays counted ──────────────────────────

def test_no_key_gives_the_call_back(client, auth_headers, test_tenant, enforced, fake_llm):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    fake_llm(LLMNotConfigured("no key"))
    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 503
    assert r.json()["error_params"] == {"reason": "not_configured"}
    assert _used(tid, quota.AI) == 0


def test_a_provider_failure_stays_counted(client, auth_headers, test_tenant, enforced, fake_llm):
    import httpx
    tid = test_tenant["id"]
    _tier(tid, FREE)
    calls = fake_llm(httpx.ReadTimeout("slow"))
    r = client.post(RESOLVE, json=_request(), headers=auth_headers)
    assert r.status_code == 503 and r.json()["error_params"] == {"reason": "timeout"}
    assert len(calls) == 1
    assert _used(tid, quota.AI) == 1


@pytest.mark.parametrize("fields,counted", [
    ({"source": "rules", "reason": "not_configured"}, 0),
    ({"source": "rules", "reason": "provider_error",
      "provider_error": {"provider": "openai", "code": "circuit_open", "params": {}}}, 0),
    ({"source": "rules", "reason": "timeout"}, 1),
    ({"source": "assistant"}, 1),
])
def test_ask_gives_back_only_what_never_left(
        client, auth_headers, test_tenant, enforced, fake_core, fields, counted):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    fake_core(**fields)
    r = client.post(ASK, json={"question": "¿Qué pido?", "lang": "es", "path": "/hoy"},
                    headers=auth_headers)
    assert r.status_code == 200, r.text
    assert _used(tid, quota.AI) == counted


def test_a_paused_provider_gives_the_seconds_back(
        client, auth_headers, test_tenant, enforced, openai_fake):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    _store_openai(tid)
    execute("UPDATE tenant_ai_providers SET breaker_opened_at = %s WHERE tenant_id = %s",
            (datetime.now(timezone.utc), tid))
    r = _clip(client, auth_headers)
    assert r.status_code == 502 and r.json()["error_params"] == {"reason": "paused"}
    assert openai_fake.requests == []
    assert _used(tid, quota.TRANSCRIPTION) == 0


# ── 6. The usage panel ───────────────────────────────────────────────────────

def test_entitlements_reports_todays_voice_usage(client, auth_headers, test_tenant):
    tid = test_tenant["id"]
    _tier(tid, FREE)
    _seed(tid, quota.AI, 12)
    _seed(tid, quota.TRANSCRIPTION, 75)
    _seed(tid, quota.AI, 40, day=quota.utc_day() - timedelta(days=1))  # yesterday: not today
    data = client.get("/api/v1/entitlements", headers=auth_headers).json()["data"]
    assert data["limits"]["max_voice_ai_calls_per_day"] == 50
    assert data["limits"]["max_voice_transcription_seconds_per_day"] == 900
    assert data["usage"]["max_voice_ai_calls_per_day"] == 12
    assert data["usage"]["max_voice_transcription_seconds_per_day"] == 75
    assert data["usage"]["voice_ai_calls_today"] == 12
    assert data["usage"]["voice_transcription_seconds_today"] == 75


def test_the_usage_table_goes_with_the_tenant():
    from backend.tenants import data_export
    assert "voice_usage_daily" in data_export._DELETE_ORDER
    assert any(spec[0] == "voice_usage_daily" for spec in data_export._EXPORT_SPECS)
