"""What the AI features are TOLD about inventory must be true, and in the unit
it is measured in (docs/stability.md §16 l and the math audit's O9).

Three reader/writer mismatches, each the same shape — a reader and a writer that
agree on a name and disagree on what is behind it:

* the RAG inventory chunk quoted a `holding_cost` the engine never emits
  ("estimated holding cost 0.00" on every session) and turned an unknown
  stockout risk into "0.0%";
* the analyst's no-RAG fallback read `recommended`, a key no status row has, so
  every product's recommended quantity reached the model as null;
* per-period coverage and demand reached the model labelled as days — for a
  weekly tenant, four weeks of stock read as four days.

No test here reaches a real model: the client is replaced by a recorder that
keeps what it was sent.
"""

import json
import re
from pathlib import Path

import pytest

from backend.db import session_store
from backend.sessions.service import create_session


# ── A model that only listens ────────────────────────────────────────────────

class _RecordingClient:
    """Stands in for the LLM client: records every call, answers "ok"."""

    def __init__(self):
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kwargs):
        self.calls.append(kwargs)

        class _Block:
            text = "ok"

        class _Resp:
            content = [_Block()]

        return _Resp()

    def last_user_message(self) -> str:
        return self.calls[-1]["messages"][-1]["content"]


def _forecast(per_bucket_demand: float, n: int = 30) -> dict:
    pts = [{"date": f"2026-01-{i + 1:02d}", "value": per_bucket_demand,
            "lower": per_bucket_demand, "upper": per_bucket_demand}
           for i in range(n)]
    return {"lightgbm": {"forecast": pts}}


def _put_stock(client, headers, sku, **fields):
    r = client.put(f"/api/v1/inventory/stock/{sku}", json=fields, headers=headers)
    assert r.status_code == 200, r.text


def _planning(period: str):
    return lambda _tid: {"period": period, "horizon": 4,
                         "available_periods": ["daily", period], "max_horizon": 26}


# ── 1. The RAG inventory chunk ───────────────────────────────────────────────

class TestRagInventoryChunk:
    def _chunk_text(self, rec: dict) -> str:
        from backend.ai.rag_service import RAGService
        chunks = RAGService._build_chunks(
            "sess", "ten", "usr", "name",
            {"inventory": {"recommendations": [rec]}}, {}, {},
        )
        return next(c["text"] for c in chunks if c["metadata"]["chunk_type"] == "inventory")

    def test_no_holding_cost_is_stated(self):
        """The engine's recommendation (summary_df's columns) has no holding
        cost, so the chunk must not quote one — least of all a 0.00."""
        text = self._chunk_text({
            "sku": "A1", "action": "UNKNOWN", "stockout_risk": None,
            "reorder_point": 120.0, "safety_stock": 30.0, "days_coverage": None,
            "forecast_mean": 10.0, "overstock_alert": False,
        })
        assert "holding cost" not in text
        assert "0.00" not in text
        assert "reorder point 120.0 units" in text
        assert "safety stock 30.0 units" in text

    def test_an_unknown_stockout_risk_is_not_reported_as_zero(self):
        text = self._chunk_text({
            "sku": "A1", "action": "UNKNOWN", "stockout_risk": None,
            "reorder_point": 120.0, "safety_stock": 30.0,
        })
        assert "0.0%" not in text
        assert "stockout risk unknown" in text
        assert "Recommended action: UNKNOWN" in text

    def test_a_known_stockout_risk_is_still_quoted(self):
        text = self._chunk_text({
            "sku": "A1", "action": "REORDER", "stockout_risk": 0.25,
            "reorder_point": 120.0, "safety_stock": 30.0,
        })
        assert "stockout risk 25.0%" in text


# ── 2 + 3. The analyst's no-RAG fallback context ─────────────────────────────

class TestRagFallbackContext:
    def _context(self, monkeypatch, tid: str, sid: str, period: str) -> dict:
        import backend.ai.local_llm as local_llm
        import backend.sessions.planning_service as ps
        from backend.ai.rag_service import RAGService

        fake = _RecordingClient()
        monkeypatch.setattr(local_llm, "get_llm_client", lambda *a, **k: fake)
        monkeypatch.setattr(ps, "resolve_active_session", lambda _tid: sid)
        monkeypatch.setattr(ps, "get_planning", _planning(period))

        out = RAGService()._fallback(tid, sid, "usr_test", "what should I order?", None)
        assert out["source"] == "fallback", out
        msg = fake.last_user_message()
        return json.loads(re.search(r"```json\n(.*?)\n```", msg, re.S).group(1))

    def _status_row(self, tid, sid, sku, period):
        from backend.inventory.service import get_inventory_status
        return next(r for r in get_inventory_status(tid, sid, period=period) if r["sku"] == sku)

    def test_weekly_figures_are_named_in_weeks_and_the_quantity_arrives(
        self, client, auth_headers, test_tenant, monkeypatch
    ):
        tid = test_tenant["id"]
        sid = create_session(tid, "usr_test", "rag-weekly")["id"]
        # 10 units/week, 5 on hand, 14-day lead time: half a week of stock,
        # PEDIR_YA, and a positive quantity to order.
        _put_stock(client, auth_headers, "RW1", current_stock=5, lead_time_days=14, moq=1)
        session_store.set_forecasts(tid, sid, {"RW1": _forecast(10.0)})

        row = self._status_row(tid, sid, "RW1", "weekly")
        assert row["signal"] == "PEDIR_YA"
        assert (row["recommended_qty"] or 0) > 0

        ctx = self._context(monkeypatch, tid, sid, "weekly")
        inv = next(r for r in ctx["inventory"] if r["sku"] == "RW1")

        assert ctx["inventory_planning_period"] == "weekly"
        # Named in weeks, carrying the per-week figures the screen shows.
        assert inv["coverage_weeks"] == row["coverage_days"] == 0.5
        assert inv["demand_per_week"] == row["daily_demand"] == 10.0
        # And not under a name that says days.
        assert "coverage_days" not in inv and "daily_demand" not in inv
        # The lead time is a calendar duration and stays in days.
        assert inv["lead_time_days"] == 14
        # The real quantity, not the null a non-existent key used to give.
        assert inv["recommended_qty"] == row["recommended_qty"]

    def test_daily_figures_are_named_in_days(
        self, client, auth_headers, test_tenant, monkeypatch
    ):
        tid = test_tenant["id"]
        sid = create_session(tid, "usr_test", "rag-daily")["id"]
        _put_stock(client, auth_headers, "RD1", current_stock=40, lead_time_days=14, moq=1)
        session_store.set_forecasts(tid, sid, {"RD1": _forecast(10.0)})

        ctx = self._context(monkeypatch, tid, sid, "daily")
        inv = next(r for r in ctx["inventory"] if r["sku"] == "RD1")
        assert ctx["inventory_planning_period"] == "daily"
        assert inv["coverage_days"] == 4.0
        assert inv["demand_per_day"] == 10.0
        assert inv["recommended_qty"] == self._status_row(tid, sid, "RD1", "daily")["recommended_qty"]


# ── 3. The inventory insight narrative ───────────────────────────────────────

class TestInventoryInsightUnits:
    def _prompt(self, monkeypatch, items, period):
        import backend.ai.narrative_service as ns
        fake = _RecordingClient()
        monkeypatch.setattr(ns, "_get_client", lambda *a, **k: fake)
        out = ns.generate_inventory_insight(items, period=period)
        assert out["fallback"] is False
        return fake.last_user_message()

    def test_weekly_coverage_is_labelled_in_weeks(self, monkeypatch):
        items = [{"sku": "A1", "display_name": "Aceite", "signal": "PEDIR_YA",
                  "abc": "A", "coverage_days": 3.0}]
        prompt = self._prompt(monkeypatch, items, "weekly")
        assert "Aceite (3 weeks of coverage)" in prompt
        assert "3d coverage" not in prompt

    def test_daily_coverage_is_labelled_in_days(self, monkeypatch):
        items = [{"sku": "A1", "display_name": "Aceite", "signal": "PEDIR_YA",
                  "abc": "A", "coverage_days": 3.0}]
        assert "Aceite (3 days of coverage)" in self._prompt(monkeypatch, items, "daily")

    def test_an_unknown_coverage_neither_raises_nor_becomes_zero(self, monkeypatch):
        """`.get('coverage_days', 0)` returns None for a present-but-null key,
        and `:.0f` raised on it, failing the whole insight."""
        items = [{"sku": "A1", "display_name": "Aceite", "signal": "PEDIR_YA",
                  "abc": "A", "coverage_days": None}]
        prompt = self._prompt(monkeypatch, items, "weekly")
        assert "Aceite (coverage unknown)" in prompt

    def test_the_endpoint_passes_the_planning_period(
        self, client, auth_headers, test_tenant, monkeypatch
    ):
        import backend.ai.narrative_service as ns
        import backend.sessions.planning_service as ps
        tid = test_tenant["id"]
        sid = create_session(tid, "usr_test", "insight-weekly")["id"]
        _put_stock(client, auth_headers, "IW1", current_stock=5, lead_time_days=14, moq=1)
        session_store.set_forecasts(tid, sid, {"IW1": _forecast(10.0)})
        # A finished run: the endpoint refuses one still training (409).
        from backend.db.connection import execute
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        monkeypatch.setattr(ps, "get_planning", _planning("weekly"))
        fake = _RecordingClient()
        monkeypatch.setattr(ns, "_get_client", lambda *a, **k: fake)

        r = client.post("/api/v1/ai/narrative/inventory", headers=auth_headers,
                        json={"session_id": sid, "profile": "distributor"})
        assert r.status_code == 200, r.text
        prompt = fake.last_user_message()
        # 5 on hand against 10/week rounds to "0 weeks" (O11, rounding); what
        # matters here is the unit: weeks, never "d".
        assert re.search(r"IW1 \(\d+ weeks? of coverage\)", prompt), prompt
        assert "d coverage" not in prompt


# ── 4. The frontend type matches what the engine serialises ──────────────────

class TestInventoryRecommendationContract:
    def test_frontend_type_lists_exactly_the_emitted_columns(self):
        """`GET /sessions/{id}/inventory` returns `summary_df` rows. The type
        declared `holding_cost`, which is never emitted; the dataclass field is
        `days_of_coverage` but the serialised column is `days_coverage`."""
        from forecasting_core.business.inventory import InventoryAdvisor
        advisor = InventoryAdvisor()
        recs = advisor.batch_recommend({"A": [1.0, 2.0, 3.0]})
        emitted = set(advisor.summary_df(recs).columns)

        ts = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "lib" / "types.ts"
        body = re.search(r"export interface InventoryRecommendation \{(.*?)\n\}",
                         ts.read_text(encoding="utf-8"), re.S).group(1)
        declared = set(re.findall(r"^\s+(\w+)\??\s*:", body, re.M))

        assert declared == emitted
        assert "days_coverage" in emitted and "holding_cost" not in emitted

    def test_the_action_union_covers_unknown(self):
        from forecasting_core.business.inventory import InventoryAdvisor
        rec = InventoryAdvisor().recommend("A", [1.0, 2.0])
        assert rec.action == "UNKNOWN"
        ts = Path(__file__).resolve().parents[2] / "Frontend" / "src" / "lib" / "types.ts"
        body = re.search(r"export interface InventoryRecommendation \{(.*?)\n\}",
                         ts.read_text(encoding="utf-8"), re.S).group(1)
        assert "'UNKNOWN'" in body


def test_the_morning_narrative_labels_its_accuracy_as_measured_at_training(monkeypatch):
    """A bare "average_forecast_accuracy" was retold as "95% against real
    sales" when no sale had been compared yet (eval, 2026-11-13)."""
    from backend.ai import narrative_service
    seen = {}
    monkeypatch.setattr(narrative_service, "_get_client", lambda *a, **k: object())
    monkeypatch.setattr(narrative_service, "_call_llm",
                        lambda client, prompt, **k: seen.setdefault("prompt", prompt) and "ok")
    narrative_service.generate_morning_narrative({"kpis": {"avg_accuracy": 0.9496}})
    prompt = seen["prompt"]
    assert '"forecast_accuracy_measured_at_training_not_against_real_sales": "95.0%"' in prompt
    assert "average_forecast_accuracy" not in prompt
