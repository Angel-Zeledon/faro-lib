"""OpenAI's reasoning models (o-series, gpt-5 and its mini/nano) behind a
company's own AI provider.

They refuse a non-default `temperature` (a 400), and they pay their hidden
reasoning out of `max_completion_tokens`, so a small cap can come back empty.
The request body must leave temperature out for them, carry the caller's
reasoning effort, and stay exactly as before for every other model.
"""
from backend.ai.providers import adapters, catalog


def _body(provider, model, **kw):
    spec = catalog.get(provider)
    assert spec is not None, provider
    args = dict(system="s", messages=[{"role": "user", "content": "hi"}], max_tokens=100,
                tools=None, tool_choice=None, temperature=0.2)
    args.update(kw)
    return adapters.openai_body(spec, model=model, **args)


class TestWhichModelsReason:
    def test_reasoning_families(self):
        for m in ("gpt-5", "gpt-5-mini", "gpt-5-nano", "gpt-5.1-nano", "o1", "o3-mini", "o4-mini"):
            assert adapters.is_openai_reasoning_model(m), m

    def test_not_reasoning(self):
        for m in ("gpt-4.1-nano", "gpt-4o-mini", "gpt-5-chat-latest", "omni-moderation", "", None):
            assert not adapters.is_openai_reasoning_model(m), m


class TestTheBody:
    def test_gpt5_nano_gets_no_temperature_and_minimal_effort(self):
        b = _body("openai", "gpt-5-nano", reasoning_effort="minimal")
        assert "temperature" not in b
        assert b["reasoning_effort"] == "minimal"
        assert b["max_completion_tokens"] == 100 and "max_tokens" not in b

    def test_o_series_minimal_becomes_low(self):
        b = _body("openai", "o4-mini", reasoning_effort="minimal")
        assert b["reasoning_effort"] == "low"
        assert "temperature" not in b

    def test_no_effort_requested_sends_none(self):
        b = _body("openai", "gpt-5-mini")
        assert "reasoning_effort" not in b and "temperature" not in b

    def test_a_regular_openai_model_is_unchanged(self):
        b = _body("openai", "gpt-4.1-nano", reasoning_effort="minimal")
        assert b["temperature"] == 0.2
        assert "reasoning_effort" not in b

    def test_other_providers_are_unchanged(self):
        b = _body("groq", "gpt-5-nano", reasoning_effort="minimal")
        assert b["temperature"] == 0.2
        assert "reasoning_effort" not in b
        assert b["max_tokens"] == 100


class TestTheTenantClientDefault:
    def test_a_feature_that_names_no_effort_gets_minimal(self, monkeypatch):
        # The client builds the body through adapters.openai_body; capture it
        # instead of calling OpenAI.
        from backend.ai.providers import client as client_mod
        seen = {}
        real = adapters.openai_body

        def spy(spec, **kw):
            seen.update(kw)
            return real(spec, **kw)

        monkeypatch.setattr(client_mod.adapters, "openai_body", spy)

        class Stop(Exception):
            pass

        def boom(*a, **k):
            raise Stop()

        monkeypatch.setattr(client_mod, "call_with_retries", boom)
        monkeypatch.setattr(client_mod.store, "row", lambda tid: None)
        monkeypatch.setattr(client_mod.store, "breaker_state", lambda r, c: "closed")
        cfg = client_mod.store.ProviderConfig.__new__(client_mod.store.ProviderConfig)
        for k, v in dict(tenant_id="t1", provider="openai", model="gpt-5-nano", api_key="k",
                         temperature=None, max_tokens=None).items():
            object.__setattr__(cfg, k, v)
        msgs = client_mod._TenantMessages(cfg, timeout=5)
        try:
            msgs.create(max_tokens=350, system="s", messages=[{"role": "user", "content": "x"}])
        except Stop:
            pass
        assert seen.get("reasoning_effort") == "minimal"
