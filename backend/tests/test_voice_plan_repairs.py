"""Deterministic repairs of the voice resolver's plan (`backend/voice/plan.py`).

The production eval against the company's gpt-4.1-mini (2026-11-11) showed two
misses common enough not to leave to the model:

* it navigated to the right screen and left no `rest`, so the form the user
  asked for never opened ("¿cómo conecto mi base de datos?" → /archivos and
  nothing more): the app map now names the button;
* it answered a data question ("¿qué tengo que pedir hoy?") with no steps and
  understood=false: a spoken question now goes to /voice/ask.

And the guard that matters most: a plain navigation ("abre inventario") must
never grow a click.
"""
from __future__ import annotations

import pytest

from backend.voice import plan as voice_plan
from backend.voice.schema import VoiceResolveRequest

pytestmark = pytest.mark.offline

_SCREENS = [{"p": p, "n": n} for p, n in (
    ("/compras", "Panel de compras"), ("/archivos", "Fuentes de datos"),
    ("/proveedores", "Proveedores"), ("/pedidos", "Pedidos"), ("/inventario", "Inventario"),
)]


def _req(utterance: str, lang: str = "es", path: str = "/compras") -> VoiceResolveRequest:
    return VoiceResolveRequest(utterance=utterance, lang=lang, path=path,
                               elements=[{"r": "e1", "k": "link", "n": "Pedidos"}],
                               screens=_SCREENS)


def _navigate(path: str, rest=None, understood=True) -> dict:
    out = {"steps": [{"op": "navigate", "path": path}], "reply": "Voy", "understood": understood,
           "intent": "action"}
    if rest is not None:
        out["rest"] = rest
    return out


class TestRestFromTheAppMap:

    @pytest.mark.parametrize("said,lang,want", [
        ("¿cómo conecto mi base de datos?", "es",
         "pulsa «Nueva fuente de datos» y luego pulsa «Base de datos»"),
        ("Ayúdeme para conectarme a una base de datos.", "es",
         "pulsa «Nueva fuente de datos» y luego pulsa «Base de datos»"),
        ("Connect my MySQL database", "en", "press «New Data Source» and then press «Database»"),
        ("como eu conecto meu banco de dados?", "pt",
         "toque em «Nova fonte de dados» e depois toque em «Banco de dados»"),
    ])
    def test_a_navigate_without_rest_gets_the_tasks_button(self, said, lang, want):
        out = voice_plan.validate_plan(_navigate("/archivos"), _req(said, lang))
        assert out["steps"] == [{"op": "navigate", "path": "/archivos"}]
        assert out["rest"] == want

    @pytest.mark.parametrize("said,path", [
        ("abre inventario", "/inventario"), ("ve a proveedores", "/proveedores"),
        ("muéstrame los pedidos", "/pedidos"), ("abre fuentes de datos", "/archivos"),
    ])
    def test_a_plain_navigation_never_grows_a_click(self, said, path):
        out = voice_plan.validate_plan(_navigate(path), _req(said))
        assert "rest" not in out, out

    def test_the_models_own_rest_wins(self):
        out = voice_plan.validate_plan(_navigate("/archivos", rest="pulsa «Subir archivo»"),
                                       _req("conecta mi base de datos"))
        assert out["rest"] == "pulsa «Subir archivo»"

    def test_the_submit_is_never_chosen(self, monkeypatch):
        # A task's LAST control is its submit: pressing it would write. Here the
        # request names only the submit, and the rest still stops at the button.
        from backend.assistant import app_map
        task = app_map.Task(app_map.L("", "Nuevo evento", "New event", "Novo evento"), "form; then {0}",
                            then=(app_map.L("", "Guardar evento", "Save event", "Salvar evento"),))
        monkeypatch.setattr(app_map, "best_task", lambda topic, path: task)
        assert voice_plan.task_rest("guardar evento", "/configurar-inventario", "es") ==             "pulsa «Nuevo evento»"


class TestQuestionsWithoutAPlan:

    @pytest.mark.parametrize("said,lang", [
        ("¿qué tengo que pedir hoy?", "es"), ("what should I order today?", "en"),
        ("dime cuánto vendí la semana pasada", "es"), ("quanto estoque tem de óleo", "pt"),
    ])
    def test_a_spoken_question_with_no_plan_is_answered(self, said, lang):
        answer = {"steps": [], "reply": "Ya estás en el panel", "understood": False,
                  "intent": "action"}
        out = voice_plan.validate_plan(answer, _req(said, lang))
        assert out == {"steps": [], "reply": None, "understood": True, "intent": "question"}

    @pytest.mark.parametrize("said", ["pulsa el botón morado", "Quiero que te conectes a Postgres"])
    def test_a_command_with_no_plan_stays_not_understood(self, said):
        answer = {"steps": [], "reply": "No encuentro ese botón", "understood": False}
        out = voice_plan.validate_plan(answer, _req(said))
        assert out["understood"] is False and out["intent"] == "action"
        assert out["reply"] == "No encuentro ese botón"

    def test_a_question_that_did_plan_keeps_its_plan(self):
        out = voice_plan.validate_plan(_navigate("/archivos"), _req("¿dónde conecto mi base de datos?"))
        assert out["intent"] == "action" and out["steps"][0]["path"] == "/archivos"
