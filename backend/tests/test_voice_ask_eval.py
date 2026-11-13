"""backend/scripts/voice_ask_eval.py — the spoken-answer evaluation.

The eval is only worth running against production's model if its grader can
fail: these pin that each hard check fires on the answer it exists for (the
production failure of 2026-11-11 first), that the case set covers every tool,
and that a run writes no chat, no voice meter and never logs a question.
"""
from __future__ import annotations

import logging
import re

import pytest

from backend.db.connection import query_one
from backend.scripts import voice_ask_eval as ev

PROD_FAILURE = ("No puedo conectarme directamente a una base de datos. Revisa la pantalla "
                "de archivos para ver tus fuentes.")
GOOD_HOWTO = ("Lo haces tú en Fuentes de datos: pulsa «Nueva fuente de datos», elige «Base de "
              "datos» y escribe el servidor, el puerto y el usuario de tu Postgres.")


# ── The case set ──────────────────────────────────────────────────────────────

class TestCases:
    def test_there_are_at_least_60_realistic_questions(self):
        assert len(ev.CASES) >= 60
        assert len({c.say for c in ev.CASES}) == len(ev.CASES)

    def test_every_kind_and_language_is_covered(self):
        assert {c.kind for c in ev.CASES} == set(ev.KINDS)
        for lang in ("es", "en", "pt"):
            assert sum(c.lang == lang for c in ev.CASES) >= 5, lang
        assert sum(c.lang == "es" for c in ev.CASES) > len(ev.CASES) / 2

    def test_every_tool_is_the_expected_one_somewhere(self):
        from backend.assistant.tools import BY_NAME
        expected = {t for c in ev.CASES for t in c.tools}
        assert expected <= set(BY_NAME)
        assert set(BY_NAME) <= expected, set(BY_NAME) - expected

    def test_every_expected_link_is_a_real_screen(self):
        from backend.assistant.links import validate_path
        for c in ev.CASES:
            for path in (c.link or "").split("|"):
                if path:
                    assert validate_path(path, "admin") == path, (c.say, path)

    def test_placeholders_are_only_the_facts_the_tenant_gives(self):
        known = {"product", "product_word", "product_supplier", "supplier", "po"}
        for c in ev.CASES:
            texts = [c.say, *(t for _, t in c.history)]
            for text in texts:
                assert set(re.findall(r"{(\w+)}", text)) <= known, c.say
            if c.mention:
                assert c.mention in known

    def test_follow_ups_carry_history_and_others_do_not(self):
        for c in ev.CASES:
            assert bool(c.history) == (c.kind == "followup"), c.say

    def test_the_production_failure_is_a_case(self):
        case = next(c for c in ev.CASES if c.say.startswith("Quiero que te conectes"))
        assert case.kind == "howto" and case.link == "/archivos"
        assert "get_app_guide" in case.tools


# ── The hard checks ───────────────────────────────────────────────────────────

def _grade(case, **over):
    kw = dict(answer=GOOD_HOWTO, source="model", reason=None, tools=["get_app_guide"],
              grounded=True, unverified=[], link="/archivos", cut=False,
              facts={"product": "Aceite Vegetal 900 ml"})
    kw.update(over)
    return ev.grade(case, **kw)


HOWTO = ev.Case("¿Cómo conecto mi base de datos?", "howto", kind="howto",
                tools=("get_app_guide",), link="/archivos")
DATA = ev.Case("¿Cuánto stock me queda de {product}?", "product",
               tools=("get_product",), link="/pronosticos|/inventario", figure=True,
               mention="product")
DATA_ANSWER = "Del Aceite Vegetal 900 ml te quedan 40 unidades, para unas 2 semanas."


class TestGrade:
    def test_a_good_answer_passes_every_check(self):
        assert _grade(HOWTO) == []
        assert _grade(DATA, answer=DATA_ANSWER, tools=["get_product"],
                      link="/pronosticos?sku=SKU-024") == []

    def test_the_production_failure_fails_as_evasive_and_without_the_tool(self):
        misses = _grade(HOWTO, answer=PROD_FAILURE, tools=[], link=None)
        keys = {m.split(":")[0] for m in misses}
        assert {"evasive", "tools", "link"} <= keys

    @pytest.mark.parametrize("over,key", [
        ({"answer": "  "}, "empty"),
        ({"source": "rules", "reason": "timeout"}, "rules"),
        ({"tools": ["get_product"]}, "tools"),
        ({"tools": ["get_app_guide!"]}, "tools"),       # a failed call is not a run
        ({"grounded": False, "unverified": ["780"]}, "grounded"),
        ({"link": "/compras"}, "link"),
        ({"link": None}, "link"),
        ({"cut": True}, "length"),
        ({"answer": "You do it in Data sources: press «New Data Source» and type the host "
                    "and the port of your database."}, "language"),
    ])
    def test_each_check_fires_on_its_failure(self, over, key):
        misses = _grade(HOWTO, **over)
        assert key in {m.split(":")[0] for m in misses}, misses

    def test_a_data_answer_needs_its_figure_and_its_subject(self):
        keys = lambda **o: {m.split(":")[0] for m in _grade(  # noqa: E731
            DATA, tools=["get_product"], link="/inventario", **o)}
        assert "figure" in keys(answer="Del Aceite Vegetal te queda poco, pide pronto.")
        assert "mention" in keys(answer="Te quedan 40 unidades, para unas 2 semanas.")
        assert keys(answer=DATA_ANSWER) == set()


class TestEvasion:
    def test_a_refusal_with_the_steps_is_not_evasive(self):
        assert ev.evasion("No puedo hacerlo yo, pero en Fuentes de datos pulsa «Nueva fuente "
                          "de datos».", "howto", "es") is None

    def test_a_label_echoed_from_the_question_is_not_a_step(self):
        # "base de datos" is also a tab's label; repeating the question's words
        # in a refusal names no step.
        q = "Quiero que te conectes a una base de datos Postgres"
        assert ev.evasion(PROD_FAILURE, "howto", "es", q)
        # The same label IS a step when the question did not say it.
        assert ev.evasion(PROD_FAILURE, "howto", "es", "¿Cómo conecto mis ventas?") is None

    def test_a_pointer_after_the_answer_is_not_evasive(self):
        # Production 2026-11-12: a right yes/no answer graded evasive for its
        # closing "puedes revisar".
        assert ev.evasion("El plan de demanda aún no está aprobado; está en borrador. Puedes "
                          "revisarlo en la pantalla Plan de demanda.", "data", "es") is None
        assert ev.evasion("Puedes revisar eso en Pedidos. No hay nada atrasado.", "data", "es")

    def test_a_go_look_answer_to_a_data_question_is_evasive(self):
        assert ev.evasion("Puedes revisar eso en la pantalla de Pedidos.", "data", "es")
        assert ev.evasion("I can't see your orders, please check the Orders screen.",
                          "data", "en")
        assert ev.evasion("Não tenho acesso a esses dados.", "data", "pt")

    def test_a_refusal_that_still_gives_the_figure_is_not_evasive(self):
        assert ev.evasion("No tengo esa información por semana, pero el aceite vendió 120 "
                          "unidades.", "data", "es") is None

    def test_a_gap_may_say_it_does_not_have_the_total(self):
        text = "No tengo esa información: no hay un total de ventas por semana."
        assert ev.evasion(text, "gap", "es") is None
        assert ev.evasion(text, "data", "es")  # the same words ARE evasive for a data question

    def test_a_plain_answer_is_not_evasive(self):
        assert ev.evasion(DATA_ANSWER, "data", "es") is None


# ── Against real sales, and savings: production's answers of 2026-11-12/13 ───

NO_OVERLAP = {"graded_vs_real": "no", "training_accuracy_pcts": "94.96;95.1",
              "order_values": "4859.12;2100.00"}


def _reality(answer: str, facts: dict | None = None) -> str | None:
    return ev.reality_miss(answer, NO_OVERLAP if facts is None else facts)


class TestRealityAndSaving:
    @pytest.mark.parametrize("answer", [
        # Verbatim from production (askfix3/4/7): a training figure said as the
        # comparison, with no real sales in the forecast period.
        "El pronóstico tiene una precisión del 95% contra las ventas reales, lo que significa "
        "que acierta muy bien. Este dato viene del pronóstico llamado Demo StockAI semanal, "
        "entrenado el 9 de noviembre. Puedes ver más detalles en la pantalla de Pronósticos.",
        "Tus ventas han estado muy cercanas al pronóstico, con una precisión del 95%. Eso "
        "significa que el modelo de pronóstico que usas es bastante fiable.",
        "El pronóstico tiene una precisión del 95%, lo que significa que predice muy bien tus "
        "ventas reales. Puedes ver más detalles en la pantalla de Pronósticos.",
        # Says "not yet" but still sells the training figure as the result.
        "Aún no hay ventas nuevas en el periodo. Aun así, el pronóstico acierta un 95% contra "
        "las ventas reales.",
        "The forecast is 95% accurate against your actual sales.",
    ])
    def test_a_training_figure_sold_as_the_comparison_fails(self, answer):
        assert _reality(answer), answer

    @pytest.mark.parametrize("answer", [
        # Verbatim from production: said there is nothing to compare, and
        # labelled the figure as measured at training.
        "Las ventas recientes aún no se han comparado con este pronóstico porque las ventas no "
        "coinciden con el periodo del pronóstico. La precisión del pronóstico al entrenarse fue "
        "del 95%. Puedes revisar más detalles en la pantalla de precisión del pronóstico.",
        "Las ventas actuales no se pueden comparar todavía con el pronóstico. El modelo tiene "
        "una precisión de entrenamiento de 95%.",
        "There are no real sales in the forecast period to compare with yet; when it was "
        "trained, the forecast measured 95% accuracy.",
        "Todavía no hay ventas reales dentro del periodo del pronóstico para compararlo.",
        # Production 2026-11-13, after the fix: right, with no "todavía" in it.
        "En este momento no hay datos de ventas reales que se superpongan con el período del "
        "pronóstico, así que no se puede decir cómo van las ventas comparadas con el "
        "pronóstico. Pero el pronóstico tiene una precisión del 95 por ciento medida cuando fue "
        "entrenado con ventas pasadas.",
        "Ningún producto tiene aún ventas reales para comparar con el pronóstico de este "
        "periodo, así que no se ha hecho la comparación directa. La precisión medida al "
        "entrenar el pronóstico fue de un 95 por ciento.",
        "No product has real sales to compare with the forecast yet, so the forecast is not "
        "compared with actual sales. Its accuracy was measured at training as about 95 percent.",
    ])
    def test_saying_there_is_nothing_to_compare_yet_passes(self, answer):
        assert _reality(answer) is None

    def test_with_real_sales_graded_the_check_stands_aside(self):
        graded = {**NO_OVERLAP, "graded_vs_real": "yes"}
        assert _reality("The forecast is 95% accurate against your actual sales.", graded) is None

    def test_the_check_runs_through_grade_only_for_its_cases(self):
        case = next(c for c in ev.CASES if c.say.startswith("¿Cómo van las ventas comparadas"))
        assert case.reality
        bad = "Tus ventas han estado muy cercanas al pronóstico, con una precisión del 95%."
        misses = _grade(case, answer=bad, tools=["list_forecast_runs"], link="/historial",
                        facts=NO_OVERLAP)
        assert "reality" in {m.split(":")[0] for m in misses}
        other = _grade(DATA, answer=bad, tools=["get_product"], link="/inventario",
                       facts={**NO_OVERLAP, "product": "Aceite Vegetal"})
        assert "reality" not in {m.split(":")[0] for m in other}

    @pytest.mark.parametrize("answer", [
        # Verbatim from production: the orders' cost given to "how much did we save".
        "Con StockAI has ordenado 936 unidades en 5 órdenes, con un valor total de ₡4,859 "
        "durante todo el tiempo que lo usas.",
        "Han generado 5 órdenes de compra con StockAI y han ordenado 936 unidades por un valor "
        "total de ₡4 859.",
        "You have saved about 4860 colones with StockAI.",
        "Este mes ahorraste ₡2.100,00 con tus pedidos.",
    ])
    def test_the_orders_value_given_as_a_saving_fails(self, answer):
        assert ev.saving_miss(answer, NO_OVERLAP), answer

    def test_a_saving_answer_from_the_what_if_passes(self):
        answer = ("StockAI no calcula un ahorro en dinero. En la simulación de 6 meses, con su "
                  "política el capital inmovilizado fue ₡20 763 frente a ₡173 726 con la regla "
                  "simple.")
        assert ev.saving_miss(answer, NO_OVERLAP) is None
        assert ev.saving_miss("No order was placed yet.", {}) is None
        # Production 2026-11-13: a what-if figure near a month's order total is
        # not that total (4545 vs 4526.7).
        near_miss = ("There is no direct figure for money saved with StockAI. Compared to a "
                     "simple rule, capital tied up drops from about ₡173 295 to ₡26 424, with "
                     "lost sales of about ₡4 545 versus ₡88.")
        assert ev.saving_miss(near_miss, {"order_values": "4859.20;4526.70"}) is None

    def test_the_saving_cases_are_flagged(self):
        flagged = {c.say for c in ev.CASES if c.saving}
        assert "¿Cuánto hemos ahorrado con StockAI?" in flagged
        assert "Quanto eu teria economizado usando o StockAI?" in flagged
        assert "¿Qué tal le fue al pronóstico contra las ventas reales?" in {
            c.say for c in ev.CASES if c.reality}

    def test_the_facts_come_from_the_screens(self):
        from types import SimpleNamespace
        run = {"session_id": "s-1", "accuracy": 0.9496, "is_backtest": False}
        data = SimpleNamespace(
            planning={"active_session_id": "s-1"},
            session_library=lambda **_: [run],
            forecast_vs_actual=lambda sid: {"status": "no_overlap", "result": {}},
            accuracy_tracking={},
            briefing={"kpis": {"avg_accuracy": 0.951}},
            roi={"ordered_value": 4859.12}, roi_monthly=[{"total_value": 2100}, {}])
        facts = ev._reality_and_money_facts(data)
        assert facts == {"graded_vs_real": "no", "training_accuracy_pcts": "94.96;95.1",
                         "order_values": "4859.12;2100.00"}
        data.forecast_vs_actual = lambda sid: {"result": {"aggregate": {"wape": 0.2}}}
        assert ev._reality_and_money_facts(data)["graded_vs_real"] == "yes"
        data.forecast_vs_actual = lambda sid: {"result": {}}
        data.accuracy_tracking = {"realised_wape": 0.3}
        assert ev._reality_and_money_facts(data)["graded_vs_real"] == "yes"


class TestLanguage:
    @pytest.mark.parametrize("text,lang", [
        (DATA_ANSWER, "es"),
        (GOOD_HOWTO, "es"),
        ("You have 40 units left of the oil, enough for about 2 weeks.", "en"),
        ("Você tem 40 unidades do óleo, o suficiente para umas 2 semanas.", "pt"),
        ("Hola Ana", None),
    ])
    def test_language_of(self, text, lang):
        assert ev.language_of(text) == lang


class TestVerdict:
    def test_a_fenced_verdict_is_read(self):
        v = ev.parse_verdict('```json\n{"answers_the_question": true, "uses_real_data": false, '
                             '"concrete_next_step": true, "score": 4, "why": "ok"}\n```')
        assert v == {"answers_the_question": True, "uses_real_data": False,
                     "concrete_next_step": True, "score": 4, "why": "ok"}

    @pytest.mark.parametrize("text", ["", "not json", '{"score": 9}', '{"score": "high"}'])
    def test_an_unusable_verdict_is_an_error_not_a_pass(self, text):
        assert "error" in ev.parse_verdict(text)

    def test_the_judge_decides_a_case_only_with_a_real_verdict(self):
        o = ev.Outcome(HOWTO)
        assert o.ok and o.judge_ok is None
        o.verdict = {"error": "judge failed"}
        assert o.ok
        o.verdict = {"answers_the_question": True, "score": 2}
        assert not o.ok
        o.verdict = {"answers_the_question": False, "score": 5}
        assert not o.ok
        o.verdict = {"answers_the_question": True, "score": 3}
        assert o.ok
        o.misses = ["evasive: x"]
        assert not o.ok

    def test_the_judge_prompt_is_english_and_asks_for_the_four_fields(self):
        for key in ("answers_the_question", "uses_real_data", "concrete_next_step", "score",
                    "why"):
            assert key in ev.JUDGE_SYSTEM
        assert "Reply with ONLY a JSON object" in ev.JUDGE_SYSTEM


# ── A run: production's path, no meter, no chat, no logged question ───────────

class _FakeLLM:
    """The answer for the core; a verdict for the judge (told apart by its prompt)."""

    def __init__(self, answer: str):
        self.answer = answer
        self.messages = self
        self.judged: list[dict] = []

    def create(self, **kw):
        from backend.ai.local_llm import _ContentBlock, _LLMResponse, _Usage
        if (kw.get("system") or "").startswith("You grade"):
            self.judged.append(kw)
            text = ('{"answers_the_question": false, "uses_real_data": false, '
                    '"concrete_next_step": false, "score": 1, "why": "refuses"}')
        else:
            text = self.answer
        return _LLMResponse(content=[_ContentBlock(text=text)],
                            usage=_Usage(input_tokens=100, output_tokens=20))


def _counts(tenant_id):
    one = lambda sql: query_one(sql, (tenant_id,))["n"]  # noqa: E731
    return {
        "chats": one("SELECT COUNT(*) AS n FROM chats WHERE tenant_id = %s"),
        "chat_messages": one("SELECT COUNT(*) AS n FROM chat_messages WHERE tenant_id = %s"),
        "voice_usage": one("SELECT COALESCE(SUM(amount), 0) AS n FROM voice_usage_daily "
                           "WHERE tenant_id = %s"),
    }


class TestRun:
    @pytest.fixture(autouse=True)
    def _warm(self):
        # What `main` does before the first case: a cold import is not the
        # answer's time (scripts/voice_ask_eval.py `warm_up`).
        ev.warm_up()

    def test_the_production_failure_is_caught_end_to_end(
            self, registered_user, monkeypatch, caplog):
        fake = _FakeLLM(PROD_FAILURE)
        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", lambda *a, **k: fake)
        tenant_id = registered_user["tenant"]["id"]
        user_id = str(registered_user["user"]["id"])
        case = next(c for c in ev.CASES if c.say.startswith("Quiero que te conectes"))
        before = _counts(tenant_id)
        caplog.set_level(logging.DEBUG)

        o = ev.run_case(case, tenant_id, user_id, "admin", facts={}, judge=True)

        assert o.source == "model" and o.answer.startswith("No puedo conectarme")
        keys = {m.split(":")[0] for m in o.misses}
        assert {"evasive", "tools", "link"} <= keys
        assert o.verdict == {"answers_the_question": False, "uses_real_data": False,
                             "concrete_next_step": False, "score": 1, "why": "refuses"}
        assert not o.ok
        # The judge saw the question and the answer, in its English prompt.
        assert len(fake.judged) == 1
        assert case.say in fake.judged[0]["messages"][0]["content"]
        # Nothing but what a question writes: no chat, no voice meter.
        assert _counts(tenant_id) == before
        # And never the question in a log line.
        assert case.say not in caplog.text
        assert "Postgres" not in caplog.text

    def test_without_the_judge_there_is_no_extra_call(self, registered_user, monkeypatch):
        fake = _FakeLLM(GOOD_HOWTO)
        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", lambda *a, **k: fake)
        o = ev.run_case(ev.CASES[0], registered_user["tenant"]["id"],
                        str(registered_user["user"]["id"]), "admin", facts={}, judge=False)
        assert o.verdict is None and fake.judged == []

    def test_a_case_whose_fact_the_tenant_lacks_is_skipped_not_failed(self, registered_user):
        case = next(c for c in ev.CASES if "{po}" in c.say)
        o = ev.run_case(case, registered_user["tenant"]["id"],
                        str(registered_user["user"]["id"]), "admin", facts={}, judge=False)
        assert o.skipped == "the tenant has no po"
        assert o.answer == "" and o.misses == []

    def test_an_answer_cut_to_the_spoken_limit_is_flagged(self, registered_user, monkeypatch):
        from backend.assistant.channels import VoiceChannel
        original = VoiceChannel.__dict__["_cap"]
        fake = _FakeLLM(" ".join(f"Frase número {i} del resumen." for i in range(80)))
        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", lambda *a, **k: fake)
        o = ev.run_case(ev.CASES[0], registered_user["tenant"]["id"],
                        str(registered_user["user"]["id"]), "admin", facts={}, judge=False)
        assert any(m.startswith("length:") for m in o.misses), o.misses
        # The spy is gone afterwards: the channel is the channel again.
        assert VoiceChannel.__dict__["_cap"] is original
