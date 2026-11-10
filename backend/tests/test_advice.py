"""Advice over the company's own data (`backend/advice/`): the purchasing
panel, the daily digest and the per-product explanation.

What is pinned here:

  * the RULES decide what is said — exact codes, params and wording for each
    situation, from a stub account and from a real seeded one;
  * the MODEL only rewords — a reworded item with a figure that is not in its
    facts is replaced by its rule wording, and the response says so;
  * no model, a failing model or an unreadable answer gives the rule version,
    marked `degraded` with the reason;
  * the cache bills the model once per change of facts, never per page view;
  * one company never reads another's advice;
  * the 08:00 digest carries the same advice, through the locale catalogue.

The model is always a scripted fake (conftest also patches the factory
suite-wide).
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.ai.local_llm import LLMNotConfigured, _ContentBlock, _LLMResponse
from backend.db.connection import execute, query, query_one


# ── A stub account for the pure rules ────────────────────────────────────────

class Stub:
    """The attributes `build_candidates` reads, nothing else."""

    def __init__(self, **kw):
        self.planning = {"active_session_id": "sess-1"}
        self.briefing = {}
        self.freshness = {}
        self.overdue_pos = []
        self.po_history = []
        self.lead_time_alerts = []
        self.scorecard = []
        self.sales_syncs = []
        self.stock_sync_health = []
        self.accuracy_tracking = {}
        self.committed_demand = {}
        self._po_items = {}
        for k, v in kw.items():
            setattr(self, k, v)

    def po_items(self, po_log_id):
        return self._po_items.get(po_log_id, {})

    def money(self, amount):
        return f"${float(amount):,.0f}"


TODAY = date(2026, 11, 9)


def _build(stub, **kw):
    from backend.advice.candidates import build_candidates
    return build_candidates(stub, today=TODAY, **kw)


def _one(items, code):
    found = [i for i in items if i["code"] == code]
    assert len(found) == 1, f"expected one {code}, got {[i['code'] for i in items]}"
    return found[0]


RED = {"sku": "A-1", "display_name": "Aceite 1L", "signal": "PEDIR_YA", "supplier": "Andina"}
AMBER = {"sku": "B-2", "display_name": "Arroz 5kg", "signal": "PEDIR_PRONTO", "supplier": "Costa"}


class TestRules:

    def test_a_late_order_carrying_a_red_product_is_named_with_the_order_and_product(self):
        stub = Stub(
            briefing={"risks": [RED], "warnings": [AMBER]},
            overdue_pos=[{"po_log_id": "po1", "supplier": "Andina",
                          "expected_arrival": "2026-11-01", "days_overdue": 8}],
            po_history=[{"id": "po1", "po_number": 12}],
            _po_items={"po1": {"items": [{"sku": "A-1", "supplier": "Andina"},
                                         {"sku": "Z-9", "supplier": "Andina"}]}},
        )
        items = _build(stub)
        late = _one(items, "late_order_holds_risk")
        assert late["params"] == {"reference": "OC-000012", "supplier": "Andina",
                                  "due": "2026-11-01", "names": "Aceite 1L", "n": 1}
        assert late["priority"] == 93 and late["severity"] == "critical"
        assert late["action"] == {"route": "/pedidos", "code": "open_orders"}
        assert late["shown_on_compras"] is False
        assert late["text"] == (
            "Order OC-000012 from Andina was due on 2026-11-01 and has not arrived; it "
            "carries products you are about to run out of: Aceite 1L. Ask Andina for a "
            "firm date before ordering them again.")
        # The plain "orders are late" list is /compras' own panel: built for the
        # digest, flagged so the screen leaves it out.
        generic = _one(items, "overdue_orders")
        assert generic["shown_on_compras"] is True
        assert generic["params"] == {"n": 1, "supplier": "Andina", "due": "2026-11-01"}
        assert items[0]["code"] == "late_order_holds_risk"

    def test_a_late_order_with_nothing_at_risk_is_not_called_a_risk(self):
        stub = Stub(
            briefing={"risks": [RED]},
            overdue_pos=[{"po_log_id": "po1", "supplier": "Andina",
                          "expected_arrival": "2026-11-01", "days_overdue": 8}],
            _po_items={"po1": {"items": [{"sku": "OTHER", "supplier": "Andina"}]}},
        )
        codes = [i["code"] for i in _build(stub)]
        assert "late_order_holds_risk" not in codes
        assert "overdue_orders" in codes

    def test_overstock_says_where_the_money_sits(self):
        stub = Stub(briefing={
            "kpis": {"capital_in_overstock": 10000, "overstock": 4, "total_inventory_value": 20000},
            "overstocked": [
                {"sku": "X", "display_name": "Harina", "inventory_value": 5000},
                {"sku": "Y", "display_name": "Azúcar", "inventory_value": 2000},
                {"sku": "Z", "display_name": "Sal", "inventory_value": 1000},
                {"sku": "W", "display_name": "Café", "inventory_value": 500},
            ]})
        item = _one(_build(stub), "overstock_concentrated")
        assert item["params"] == {"amount": "$10,000", "n": 4, "names": "Harina, Azúcar, Sal",
                                  "top_amount": "$8,000", "pct": 80}
        # `capital_in_overstock` is the WHOLE stock value of the overstocked
        # products, so the sentence says that and no more: "tied up in
        # overstock" claimed every unit on those shelves was excess (O11).
        assert item["text"] == ("You hold $10,000 in overstocked products. Harina, Azúcar, Sal "
                                "hold $8,000 of it (80%): pause their next orders first.")
        assert item["facts"]["stock_value_of_overstocked_products"] == 10000
        assert "capital_in_overstock" not in item["facts"]
        # Half of the warehouse's value in overstock is a cash problem.
        assert item["priority"] == 60

    def test_overstock_in_a_single_product_uses_its_own_wording(self):
        stub = Stub(briefing={"kpis": {"capital_in_overstock": 900, "overstock": 1},
                              "overstocked": [{"sku": "X", "display_name": "Harina",
                                               "inventory_value": 900}]})
        item = _one(_build(stub), "overstock_concentrated")
        assert item["text_code"] == "overstock_single"
        assert item["text"] == ("You hold $900 in overstocked products, all of it in Harina. "
                                "Pause its next order so no more cash gets tied up.")

    @pytest.mark.parametrize("age_s, text_code", [
        (5 * 86400, "stock_sync_failing"),
        (3600, "stock_sync_failing_recent"),
        (None, "stock_sync_never_ran"),
    ])
    def test_a_failing_stock_sync_is_worded_by_how_long_it_has_been_silent(self, age_s, text_code):
        stub = Stub(stock_sync_health=[{
            "name": "ERP bodega", "status": "blocked", "enabled": True,
            "last_success_age_s": age_s, "consecutive_failures": 4}])
        item = _one(_build(stub), "stock_sync_failing")
        assert item["text_code"] == text_code
        assert item["priority"] == 95
        assert item["action"]["route"] == "/sincronizacion"
        if text_code == "stock_sync_failing":
            assert item["params"]["days"] == 5
            assert item["text"].startswith("Your stock sync “ERP bodega” has not updated stock in 5 days.")

    def test_a_healthy_or_disabled_sync_says_nothing(self):
        stub = Stub(
            stock_sync_health=[{"name": "a", "status": "ok", "enabled": True},
                               {"name": "b", "status": "blocked", "enabled": False}],
            sales_syncs=[{"source_name": "x", "status": "ok", "enabled": True},
                         {"source_name": "y", "status": "error", "enabled": False}])
        assert _build(stub) == []

    def test_a_failing_sales_sync_counts_days_since_its_last_good_run(self):
        stub = Stub(sales_syncs=[{
            "source_name": "SQL ventas", "status": "error", "enabled": True,
            "last_ok_at": "2026-11-02T06:00:00+00:00", "created_at": "2026-10-01T00:00:00+00:00",
            "last_error_code": "data_source_unreachable"}])
        item = _one(_build(stub), "sales_sync_failing")
        assert item["params"] == {"source": "SQL ventas", "days": 7,
                                  "error": "data_source_unreachable"}
        assert item["priority"] == 84
        assert item["action"] == {"route": "/archivos", "code": "review_connection"}

    def test_a_forecast_behind_the_database_says_by_how_much(self):
        stub = Stub(
            freshness={"sales": {"data_through": "2026-10-20", "state": "fresh", "age_days": 20}},
            sales_syncs=[{"source_name": "SQL", "status": "ok", "latest_date": "2026-11-08"}])
        item = _one(_build(stub), "forecast_behind_sales")
        assert item["params"] == {"through": "2026-10-20", "latest": "2026-11-08", "days": 19}

    def test_stale_stock_is_reported_once_and_blind_stock_is_left_to_the_banner(self):
        stale = _one(_build(Stub(freshness={"stock": {"state": "stale", "age_days": 9}})),
                     "stock_data_stale")
        assert stale["params"] == {"days": 9} and stale["shown_on_compras"] is False
        blind = _one(_build(Stub(freshness={"stock": {"state": "blind", "age_days": 30}})),
                     "stock_data_stale")
        assert blind["shown_on_compras"] is True and blind["priority"] == 82
        # A failing stock sync already explains the silence.
        both = _build(Stub(freshness={"stock": {"state": "stale", "age_days": 9}},
                           stock_sync_health=[{"name": "s", "status": "stale", "enabled": True,
                                               "last_success_age_s": 9 * 86400}]))
        assert [i["code"] for i in both] == ["stock_sync_failing"]

    def test_uncounted_catalogue_is_worded_by_how_much_of_it_is_uncounted(self):
        all_ = _one(_build(Stub(briefing={"kpis": {"sin_datos": 5, "total_skus": 5}})),
                    "no_stock_data")
        assert all_["text_code"] == "no_stock_data_all" and all_["priority"] == 88
        some = _one(_build(Stub(briefing={"kpis": {"sin_datos": 2, "total_skus": 5}})),
                    "no_stock_data")
        assert some["text"] == ("Products with no stock on record: 2 of 5. They stay out of "
                                "today's recommendations until you load their stock.")

    def test_a_slower_supplier_is_advice_only_when_products_at_risk_depend_on_it(self):
        alert = {"supplier": "andina", "lead_time_recent": 12.0, "lead_time_historical": 7.0,
                 "deviation_days": 5.0}
        item = _one(_build(Stub(briefing={"risks": [RED]}, lead_time_alerts=[alert])),
                    "supplier_slower_hits_risk")
        assert item["params"] == {"supplier": "andina", "recent": 12, "usual": 7,
                                  "names": "Aceite 1L", "n": 1}
        assert _build(Stub(briefing={"risks": [AMBER]}, lead_time_alerts=[alert])) == []

    def test_an_unreliable_supplier_needs_a_measurable_rate_below_the_floor(self):
        rows = [
            {"supplier": "Costa", "on_time_rate": 0.5, "on_time_measurable": True, "n_receptions": 6},
            {"supplier": "Sur", "on_time_rate": 0.4, "on_time_measurable": False, "n_receptions": 1},
            {"supplier": "Norte", "on_time_rate": 0.9, "on_time_measurable": True, "n_receptions": 9},
        ]
        items = _build(Stub(briefing={"warnings": [AMBER]}, scorecard=rows))
        item = _one(items, "supplier_unreliable")
        assert item["text_code"] == "supplier_unreliable_hits_risk"
        assert item["params"] == {"supplier": "Costa", "pct": 50, "receptions": 6,
                                  "names": "Arroz 5kg", "n": 1}

    def test_demand_shifts_need_several_products_moving_together(self):
        one = Stub(briefing={"demand_changes": [
            {"sku": "a", "display_name": "A", "demand_trend_pct": 60}]})
        assert _build(one) == []
        many = Stub(briefing={"demand_changes": [
            {"sku": "a", "display_name": "A", "demand_trend_pct": 30},
            {"sku": "b", "display_name": "B", "demand_trend_pct": 61.6},
            {"sku": "c", "display_name": "C", "demand_trend_pct": -40},
            {"sku": "d", "display_name": "D", "demand_trend_pct": -26},
            {"sku": "e", "display_name": "E", "demand_trend_pct": 10}]})
        items = _build(many)
        assert _one(items, "demand_rising")["params"] == {"n": 2, "names": "B, A", "pct": 62}
        assert _one(items, "demand_falling")["params"] == {"n": 2, "names": "C, D", "pct": -40}

    def test_a_demand_peak_whose_order_date_passed_is_urgent(self):
        spike = {"sku": "a", "display_name": "Panettone", "uplift_pct": 180,
                 "peak_date": "2026-12-20", "order_by_date": "2026-11-05", "already_late": True}
        item = _one(_build(Stub(briefing={"demand_spikes": [spike]})), "upcoming_spike")
        assert item["text_code"] == "upcoming_spike_late" and item["priority"] == 76
        assert item["shown_on_compras"] is True

    def test_accuracy_dropping_quotes_both_errors(self):
        item = _one(_build(Stub(accuracy_tracking={
            "status": "degraded", "baseline_wape": 0.182, "realised_wape": 0.351,
            "degradation_pct": 93})), "accuracy_dropping")
        assert item["params"] == {"baseline": 18, "realised": 35}

    def test_commitments_at_risk_name_the_first_due(self):
        item = _one(_build(Stub(committed_demand={"items": [
            {"sku": "a", "customer": "Super Uno", "delivery_date": "2026-11-20", "at_risk": True,
             "shortfall": 30, "order_date_passed": False},
            {"sku": "b", "customer": "Hotel Dos", "delivery_date": "2026-11-12", "at_risk": True,
             "shortfall": 5, "order_date_passed": True},
            {"sku": "c", "customer": "Ok", "delivery_date": "2026-11-10", "at_risk": False}]})),
            "committed_at_risk")
        assert item["text_code"] == "committed_at_risk_late"
        assert item["params"] == {"n": 2, "customer": "Hotel Dos", "date": "2026-11-12"}
        assert item["facts"]["shortfall"] == 35

    def test_most_important_first_and_never_more_than_the_limit(self):
        stub = Stub(
            briefing={"risks": [RED], "kpis": {"sin_datos": 1, "total_skus": 9,
                                                 "capital_in_overstock": 10, "overstock": 1},
                      "overstocked": [{"sku": "X", "display_name": "H", "inventory_value": 10}]},
            stock_sync_health=[{"name": "s", "status": "blocked", "enabled": True,
                                "last_success_age_s": None}],
            accuracy_tracking={"status": "degraded", "baseline_wape": 0.1, "realised_wape": 0.3})
        items = _build(stub)
        assert [i["priority"] for i in items] == sorted((i["priority"] for i in items), reverse=True)
        assert items[0]["code"] == "stock_sync_failing"
        assert len(_build(stub, limit=2)) == 2


# ── A scripted model ─────────────────────────────────────────────────────────

class EchoLLM:
    """Answers the advice prompt by echoing each finding's rule wording, after
    an optional `mutate(items)`; or returns `raw`; or raises `exc`."""

    def __init__(self, mutate=None, raw=None, exc=None, summary=""):
        self.mutate, self.raw, self.exc, self.summary = mutate, raw, exc, summary
        self.calls = 0
        self.messages = self

    def create(self, **kw):
        self.calls += 1
        if self.exc is not None:
            raise self.exc
        if self.raw is not None:
            return _LLMResponse(content=[_ContentBlock(text=self.raw)])
        user = kw["messages"][0]["content"]
        findings = [json.loads(line) for line in user.splitlines() if line.startswith('{"id"')]
        items = [{"id": f["id"], "text": f["rule_wording"]} for f in findings]
        if self.mutate:
            self.mutate(items)
        body = json.dumps({"summary": self.summary, "items": items}, ensure_ascii=False)
        return _LLMResponse(content=[_ContentBlock(text=f"```json\n{body}\n```")])


@pytest.fixture
def llm(monkeypatch):
    def install(fake):
        def factory(*a, **k):
            if isinstance(fake, Exception):
                raise fake
            return fake
        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", factory)
        return fake
    return install


def _two_items():
    stub = Stub(
        briefing={"risks": [RED], "kpis": {"sin_datos": 2, "total_skus": 5}},
        overdue_pos=[{"po_log_id": "po1", "supplier": "Andina",
                      "expected_arrival": "2026-11-01", "days_overdue": 8}],
        po_history=[{"id": "po1", "po_number": 12}],
        _po_items={"po1": {"items": [{"sku": "A-1", "supplier": "Andina"}]}})
    return [i for i in _build(stub) if i["code"] in ("late_order_holds_risk", "no_stock_data")]


class TestTheModelOnlyRewords:

    def test_a_grounded_rewording_is_used(self, llm):
        from backend.advice.service import reword
        items = _two_items()
        llm(EchoLLM(summary="Two things today, starting with order OC-000012."))
        out = reword(items, "es", None)
        assert out["source"] == "ai" and out["degraded"] is False
        assert [i["source"] for i in out["items"]] == ["ai", "ai"]
        assert out["items"][0]["ai_text"] == items[0]["text"]
        assert out["summary"] == "Two things today, starting with order OC-000012."

    def test_an_invented_number_puts_that_item_back_on_its_rule_wording(self, llm):
        from backend.advice.service import reword
        items = _two_items()

        def invent(out):
            out[0]["text"] += " Pide 780 unidades hoy."
        llm(EchoLLM(mutate=invent, summary="Hay 98,700 en juego hoy."))
        out = reword(items, "es", None)
        first, second = out["items"]
        assert first["source"] == "rules" and first["ai_text"] is None
        assert first["unverified"] == ["780"]
        assert second["source"] == "ai"
        assert out["replaced"] == 1 and out["source"] == "mixed"
        # A summary with a figure nobody gave it is dropped, not shown.
        assert out["summary"] is None

    def test_a_correctly_written_date_is_not_an_invented_number(self, llm):
        from backend.advice.service import reword
        items = _two_items()

        def localize(out):
            out[0]["text"] = ("La orden OC-000012 de Andina debía llegar el 1 de noviembre; "
                              "llama a Andina hoy.")
        llm(EchoLLM(mutate=localize))
        assert reword(items, "es", None)["items"][0]["source"] == "ai"

    def test_no_model_gives_the_rule_version_and_says_why(self, llm):
        from backend.advice.service import reword
        llm(LLMNotConfigured("no key"))
        out = reword(_two_items(), "en", None)
        assert out["source"] == "rules" and out["degraded"] is True
        assert out["reason"] == "not_configured"
        assert all(i["ai_text"] is None for i in out["items"])

    @pytest.mark.parametrize("fake, reason", [
        (EchoLLM(raw="Sure! Here is my advice: order more."), "llm_error"),
        (EchoLLM(exc=RuntimeError("402 Payment Required")), "llm_error"),
    ])
    def test_a_failing_or_unreadable_model_gives_the_rule_version(self, llm, fake, reason):
        from backend.advice.service import reword
        llm(fake)
        out = reword(_two_items(), "es", None)
        assert out["source"] == "rules" and out["reason"] == reason and out["degraded"] is True

    def test_a_company_provider_error_is_reported_by_its_code(self, llm):
        from backend.advice.service import reword
        from backend.ai.providers.errors import ProviderError
        llm(EchoLLM(exc=ProviderError("quota_exceeded", "no credit")))
        assert reword(_two_items(), "es", None)["reason"] == "quota_exceeded"


# ── A real seeded account ────────────────────────────────────────────────────

def _seed(tid: str) -> dict:
    """SKU_001 red with a 10-day-late order from its supplier, SKU_002 with no
    stock on record, SKU_003 overstocked."""
    from backend.inventory import service as inv_svc
    from backend.inventory import supplier_service

    supplier_service.create_supplier(tid, {"name": "Andina Piloto", "lead_time_days": 30})
    inv_svc.upsert_stock(tid, "SKU_001", {"display_name": "Aceite Piloto", "current_stock": 0,
                                          "unit_cost": 3, "supplier": "Andina Piloto",
                                          "lead_time_days": 30})
    inv_svc.upsert_stock(tid, "SKU_003", {"display_name": "Harina Piloto",
                                          "current_stock": 500000, "unit_cost": 2,
                                          "supplier": "Costa Piloto", "lead_time_days": 5})
    generated = datetime.now(timezone.utc) - timedelta(days=40)
    po = query_one(
        """INSERT INTO inventory_po_log
               (tenant_id, session_id, sku_count, total_units, total_value, reception_status,
                generated_at, po_number)
           VALUES (%s, 'sess-x', 1, 50, 150, 'pending', %s, 4127) RETURNING id, po_number""",
        (tid, generated))
    assert po["po_number"] == 4127
    execute(
        """INSERT INTO inventory_po_items
               (po_log_id, tenant_id, sku, display_name, supplier, status,
                recommended_qty, final_qty, unit_cost, warehouse)
           VALUES (%s, %s, 'SKU_001', 'Aceite Piloto', 'Andina Piloto', 'approved',
                   50, 50, 3, 'principal')""",
        (po["id"], tid))
    return {"po_number": po["po_number"],
            "due": (generated + timedelta(days=30)).date().isoformat()}


def _advice(client, headers, lang="es"):
    resp = client.get(f"/api/v1/ai/advice?language={lang}", headers=headers)
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


class TestTheAccountEndpoint:

    def test_rule_version_on_a_seeded_account(self, client, auth_headers, registered_user,
                                              completed_session, llm):
        tid = registered_user["tenant"]["id"]
        seeded = _seed(tid)
        llm(LLMNotConfigured("no key"))

        data = _advice(client, auth_headers)
        assert data["has_forecast"] is True
        assert data["source"] == "rules" and data["degraded"] is True
        assert data["reason"] == "not_configured"
        by_code = {i["code"]: i for i in data["items"]}
        late = by_code["late_order_holds_risk"]
        assert late["params"] == {"reference": f"OC-{seeded['po_number']:06d}",
                                  "supplier": "Andina Piloto", "due": seeded["due"],
                                  "names": "Aceite Piloto", "n": 1}
        assert late["action"]["route"] == "/pedidos"
        assert by_code["no_stock_data"]["params"] == {"n": 1, "total": 3}
        assert by_code["overstock_concentrated"]["text_code"] == "overstock_single"
        assert "Harina Piloto" in by_code["overstock_concentrated"]["params"]["names"]
        # Nothing was stored for a company with no model: the first answer
        # after a key is configured must not wait behind a cached rule version.
        assert query("SELECT 1 FROM ai_advice_cache WHERE tenant_id = %s", (tid,)) == []

    def test_no_forecast_means_no_advice_and_says_so(self, client, auth_headers, llm):
        fake = llm(EchoLLM())
        data = _advice(client, auth_headers)
        assert data["has_forecast"] is False and data["items"] == []
        assert fake.calls == 0

    def test_the_model_is_billed_once_per_change_of_facts(self, client, auth_headers,
                                                          registered_user, completed_session, llm):
        from backend.inventory import service as inv_svc
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        fake = llm(EchoLLM())

        first = _advice(client, auth_headers)
        assert first["source"] == "ai" and first["cached"] is False
        second = _advice(client, auth_headers)
        assert second["cached"] is True and fake.calls == 1
        assert second["items"] == first["items"]
        row = query_one("SELECT source, language FROM ai_advice_cache "
                        "WHERE tenant_id = %s AND scope = 'account'", (tid,))
        assert row == {"source": "ai", "language": "es"}

        # Another language is another answer.
        _advice(client, auth_headers, lang="en")
        assert fake.calls == 2

        # A fact changes (SKU_002 gets counted): a new call, and the advice moved.
        inv_svc.upsert_stock(tid, "SKU_002", {"display_name": "Sal Piloto", "current_stock": 10})
        third = _advice(client, auth_headers)
        assert fake.calls == 3 and third["cached"] is False
        assert "no_stock_data" not in {i["code"] for i in third["items"]}

    def test_a_failing_model_is_not_retried_on_every_page_view(self, client, auth_headers,
                                                              registered_user, completed_session,
                                                              llm):
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        fake = llm(EchoLLM(exc=RuntimeError("402 Payment Required")))
        assert _advice(client, auth_headers)["reason"] == "llm_error"
        assert _advice(client, auth_headers)["cached"] is True
        assert fake.calls == 1
        assert query_one("SELECT source FROM ai_advice_cache WHERE tenant_id = %s",
                         (tid,))["source"] == "rules"
        # ...but only for a quarter of an hour.
        execute("UPDATE ai_advice_cache SET created_at = NOW() - INTERVAL '16 minutes' "
                "WHERE tenant_id = %s", (tid,))
        _advice(client, auth_headers)
        assert fake.calls == 2

    def test_a_viewer_reads_it_and_another_company_never_sees_it(
            self, client, auth_headers, viewer_headers, registered_user, completed_session,
            make_tenant_user_headers, llm):
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        llm(LLMNotConfigured("no key"))
        assert any(i["code"] == "late_order_holds_risk"
                   for i in _advice(client, viewer_headers)["items"])

        other = make_tenant_user_headers("admin")
        foreign = _advice(client, other["headers"] if isinstance(other, dict) and "headers" in other
                          else other)
        assert foreign["has_forecast"] is False and foreign["items"] == []
        assert "Aceite Piloto" not in json.dumps(foreign)

    def test_unauthenticated_is_refused(self, client):
        assert client.get("/api/v1/ai/advice").status_code == 401


# ── The digest ───────────────────────────────────────────────────────────────

class TestTheDigest:

    def test_the_08_00_digest_carries_the_top_advice_in_the_catalogue_wording(
            self, monkeypatch, registered_user, completed_session, llm):
        from backend.config import settings
        from backend.inventory import service as inv_svc
        from backend.notifications import email as email_mod
        from backend.notifications import whatsapp as wa_mod
        from backend.notifications.locale import render_date, render_es

        tid = registered_user["tenant"]["id"]
        seeded = _seed(tid)
        llm(LLMNotConfigured("no key"))
        monkeypatch.setattr(inv_svc, "get_tenants_with_active_sessions",
                            lambda: [{"tenant_id": tid}])
        sent: list[dict] = []
        monkeypatch.setattr(email_mod, "send_inventory_alert_email",
                            lambda **kw: sent.append(kw) or True)
        texts: list[str] = []
        real_build = wa_mod.build_inventory_alert_text
        monkeypatch.setattr(wa_mod, "build_inventory_alert_text",
                            lambda *a, **kw: texts.append(real_build(*a, **kw)) or texts[-1])

        inv_svc.run_daily_inventory_alerts()

        assert len(sent) == 1
        advice = sent[0]["advice"]
        assert advice["rules_only"] is True
        due = render_date(date.fromisoformat(seeded["due"]))
        expected_first = render_es(
            "advice_late_order_holds_risk", reference=f"OC-{seeded['po_number']:06d}",
            supplier="Andina Piloto", due=due, names="Aceite Piloto", n=1)
        assert advice["items"][0]["text"] == expected_first
        assert advice["items"][0]["url"] == f"{settings.frontend_url.rstrip('/')}/pedidos"
        assert len(advice["items"]) <= 3
        # The WhatsApp built in the same pass lists the same advice, with the note.
        assert render_es("digest_advice_whatsapp_title") in texts[0]
        assert render_es("digest_advice_rules_note") in texts[0]
        assert f"• {expected_first}" in texts[0]

    def test_the_email_prints_the_advice_escaped_with_the_rule_note(self, monkeypatch):
        from backend.notifications import email as email_mod
        from backend.notifications.locale import render_es
        captured = {}
        monkeypatch.setattr(email_mod, "_send",
                            lambda to, subject, html, **kw: captured.update(html=html))
        ok = email_mod.send_inventory_alert_email(
            to="buyer@example.com", critical_items=[{"sku": "A", "coverage_days": 1}],
            warning_items=[], inventory_url="https://app/compras",
            advice={"items": [{"text": "Pide a <Andina> & Co.", "url": "https://app/pedidos"}],
                    "rules_only": True})
        assert ok is True
        html = captured["html"]
        assert render_es("digest_advice_title") in html
        assert render_es("digest_advice_rules_note") in html
        assert "Pide a &lt;Andina&gt; &amp; Co." in html and "<Andina>" not in html
        assert 'href="https://app/pedidos"' in html

    def test_without_advice_the_digest_is_unchanged(self, monkeypatch):
        from backend.notifications import whatsapp as wa_mod
        from backend.notifications.locale import render_es
        text = wa_mod.build_inventory_alert_text([{"sku": "A", "coverage_days": 1}], [], "u")
        assert render_es("digest_advice_whatsapp_title") not in text


# ── One product ──────────────────────────────────────────────────────────────

class FixedLLM:
    def __init__(self, text):
        self.text, self.calls, self.messages = text, 0, self

    def create(self, **kw):
        self.calls += 1
        self.last = kw
        return _LLMResponse(content=[_ContentBlock(text=self.text)])


def _explain(client, headers, session_id, sku="SKU_001", lang="es"):
    return client.post("/api/v1/ai/narrative/forecast-explanation", headers=headers,
                       json={"sku": sku, "session_id": session_id, "language": lang})


def _row(client, headers, sku):
    resp = client.get("/api/v1/inventory/status", headers=headers)
    assert resp.status_code == 200, resp.text
    return next(i for i in resp.json()["data"]["items"] if i["sku"] == sku)


class TestTheProductExplanation:

    def test_rule_version_explains_the_number_and_the_next_step(
            self, client, auth_headers, registered_user, completed_session, llm):
        _seed(registered_user["tenant"]["id"])
        llm(LLMNotConfigured("no key"))
        row = _row(client, auth_headers, "SKU_001")
        assert row["signal"] == "PEDIR_YA", "the fixture must put SKU_001 in the red"

        resp = _explain(client, auth_headers, completed_session["id"])
        assert resp.status_code == 200, resp.text
        data = resp.json()["data"]
        assert data["fallback"] is True and data["reason"] == "not_configured"
        assert data["explanation_code"] == row["explanation_code"]
        assert data["explanation_params"] == row["explanation_params"]
        codes = [ln["code"] for ln in data["lines"]]
        assert codes[0] == "qty_breakdown" and codes[-1] == "do_order_now_from"
        qty = row["recommended_qty"]
        qty = int(qty) if float(qty).is_integer() else qty
        assert data["lines"][-1]["params"] == {"qty": qty, "supplier": "Andina Piloto"}
        assert data["lines"][-1]["text"] == f"What to do: order {qty} units from Andina Piloto today."
        assert data["action"] == {"route": "/compras", "code": "open_purchasing"}

    def test_a_grounded_rewording_is_shown_and_cached(
            self, client, auth_headers, registered_user, completed_session, llm):
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        row = _row(client, auth_headers, "SKU_001")
        qty = row["recommended_qty"]
        text = f"Aceite Piloto está en cero. Pide {qty:,.0f} unidades a Andina Piloto hoy."
        fake = llm(FixedLLM(text))
        first = _explain(client, auth_headers, completed_session["id"]).json()["data"]
        assert first["source"] == "ai" and first["fallback"] is False
        assert first["explanation"] == text
        again = _explain(client, auth_headers, completed_session["id"]).json()["data"]
        assert again["cached"] is True and fake.calls == 1
        assert query_one("SELECT source FROM ai_advice_cache WHERE tenant_id = %s AND scope = %s",
                         (tid, f"sku:{completed_session['id']}:SKU_001"))["source"] == "ai"

    def test_an_invented_number_falls_back_to_the_rule_version(
            self, client, auth_headers, registered_user, completed_session, llm):
        _seed(registered_user["tenant"]["id"])
        llm(FixedLLM("Pide 98765 unidades a Andina Piloto hoy."))
        data = _explain(client, auth_headers, completed_session["id"]).json()["data"]
        assert data["fallback"] is True and data["reason"] == "unverified"
        assert data["unverified"] == ["98765"]
        assert "98765" not in data["explanation"]

    def test_another_companys_product_is_not_found(
            self, client, registered_user, completed_session, make_tenant_user_headers, llm):
        _seed(registered_user["tenant"]["id"])
        llm(LLMNotConfigured("no key"))
        other = make_tenant_user_headers("admin")
        headers = other["headers"] if isinstance(other, dict) and "headers" in other else other
        resp = _explain(client, headers, completed_session["id"])
        assert resp.status_code == 404
        assert "Aceite Piloto" not in resp.text


# ── Math audit O11: every figure named for what it is ───────────────────────

class RecordingEcho(EchoLLM):
    """EchoLLM that keeps the last prompt it was sent."""

    def create(self, **kw):
        self.user = kw["messages"][0]["content"]
        return super().create(**kw)


def _overstocked_stock_value(tid: str) -> float:
    """What the overstocked product (SKU_003, `_seed`) holds, read from the DB."""
    row = query_one("SELECT current_stock, unit_cost FROM inventory_stock "
                    "WHERE tenant_id = %s AND sku = 'SKU_003'", (tid,))
    return float(row["current_stock"]) * float(row["unit_cost"])


class TestTheOverstockFigureIsWhatItSays:
    """`kpis.capital_in_overstock` is the WHOLE stock value of the SOBRESTOCK
    products, not the part above their overstock line. It was quoted as money
    "inmovilizado / parado / tied up" in overstock that a pause "would free" —
    every unit on those shelves counted as excess. Each place it reaches now
    names it as the stock value of the overstocked products."""

    def test_the_digest_sentence_quotes_it_as_stock_in_overstocked_products(
            self, client, auth_headers, registered_user, completed_session, llm):
        from backend.advice.digest import render_item
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        llm(LLMNotConfigured("no key"))
        row = _row(client, auth_headers, "SKU_003")
        assert row["signal"] == "SOBRESTOCK"
        assert row["inventory_value"] == pytest.approx(_overstocked_stock_value(tid))

        item = {i["code"]: i for i in _advice(client, auth_headers)["items"]}["overstock_concentrated"]
        es = render_item(item, "es")
        en = render_item(item, "en")
        assert es.startswith(f"Tienes {item['params']['amount']} en productos con sobrestock, "
                             "todo en Harina Piloto."), es
        assert "parados" not in es and "liberar ese dinero" not in es
        assert en.startswith(f"You hold {item['params']['amount']} in overstocked products"), en
        assert "tied up in overstock" not in en

    def test_the_model_is_handed_it_under_its_real_name(
            self, client, auth_headers, registered_user, completed_session, llm):
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        fake = llm(RecordingEcho())
        _advice(client, auth_headers)
        assert fake.calls == 1
        findings = [json.loads(line) for line in fake.user.splitlines() if line.startswith('{"id"')]
        over = next(f for f in findings if f["situation"] == "overstock_concentrated")
        assert "capital_in_overstock" not in over["facts"]
        assert over["facts"]["stock_value_of_overstocked_products"] == pytest.approx(
            _overstocked_stock_value(tid))

    def test_the_morning_narrative_does_not_call_it_money_a_pause_frees(
            self, monkeypatch, registered_user, completed_session):
        from backend.ai import narrative_service
        from backend.inventory import service as inv_svc
        tid = registered_user["tenant"]["id"]
        _seed(tid)
        monkeypatch.setattr(narrative_service, "_get_client", lambda *a, **k: None)
        briefing = inv_svc.get_morning_briefing(tid, completed_session["id"])
        assert briefing["kpis"]["capital_in_overstock"] == pytest.approx(_overstocked_stock_value(tid))

        out = narrative_service.generate_morning_narrative(briefing, tenant_id=tid)
        assert out["fallback"] is True
        assert "of stock sits in overstocked products" in out["narrative"]
        assert "tied up in overstock" not in out["narrative"]
        point = next(p for p in out["key_points"] if p["code"] == "capital_in_overstock")
        assert point["text"].endswith(" in overstocked products")


class TestTheProductExplanationNamesThePeriod:
    """A weekly run's row carries demand PER WEEK under the legacy name
    `daily_demand`. Handed to the model under that name, it read a week of
    demand as a day's and told the buyer the product sold that much a day."""

    def _weekly(self, tid, sid):
        execute("UPDATE sessions SET granularity = 'weekly' WHERE id = %s AND tenant_id = %s",
                (sid, tid))

    def test_weekly_demand_reaches_the_model_as_demand_per_week(
            self, client, auth_headers, registered_user, completed_session, llm):
        tid, sid = registered_user["tenant"]["id"], completed_session["id"]
        _seed(tid)
        self._weekly(tid, sid)
        resp = client.get(f"/api/v1/inventory/status?session_id={sid}", headers=auth_headers)
        assert resp.status_code == 200, resp.text
        body = resp.json()["data"]
        assert body["coverage_unit"] == "week"
        row = next(i for i in body["items"] if i["sku"] == "SKU_001")

        fake = llm(FixedLLM("Pide hoy."))
        assert _explain(client, auth_headers, sid).status_code == 200
        user = fake.last["messages"][0]["content"]
        facts = json.loads(user.split("FACTS:\n", 1)[1].split("\n\nRULE EXPLANATION", 1)[0])
        assert "daily_demand" not in facts
        assert facts["demand_per_week"] == row["daily_demand"]
        assert "coverage_days" not in facts
        assert "Coverage is in weeks" in fake.last["system"]

    def test_a_daily_run_keeps_demand_per_day(
            self, client, auth_headers, registered_user, completed_session, llm):
        tid, sid = registered_user["tenant"]["id"], completed_session["id"]
        _seed(tid)
        execute("UPDATE sessions SET granularity = 'daily' WHERE id = %s AND tenant_id = %s",
                (sid, tid))
        row = _row(client, auth_headers, "SKU_001")
        fake = llm(FixedLLM("Pide hoy."))
        assert _explain(client, auth_headers, sid).status_code == 200
        user = fake.last["messages"][0]["content"]
        facts = json.loads(user.split("FACTS:\n", 1)[1].split("\n\nRULE EXPLANATION", 1)[0])
        assert facts["demand_per_day"] == row["daily_demand"]
        assert "daily_demand" not in facts
