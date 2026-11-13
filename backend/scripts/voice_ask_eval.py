"""Spoken QUESTIONS against a real model: is the answer any good?

`voice_eval.py` measures whether voice mode understands what to DO. This one
measures what it SAYS when asked something: the owner's complaint (2026-11-11)
was "Quiero que te conectes a una base de datos Postgres" answered with "No
puedo conectarme directamente… revisa la pantalla de archivos".

## The path is production's

Each case goes through `voice.ask.answer_spoken` — the body of `POST
/voice/ask` without its two meters: the request is validated by the endpoint's
own schema, the core answers it (`assistant.answer`, channel "voice", the
user's role, the case's language, `ASK_BUDGET_S`) with the TENANT's provider
(`get_llm_client(tenant)`: the company's own model when it stored one), and the
answer is shaped and its link validated exactly as the endpoint does.

## What it writes: what a question writes, minus the meters

No rate-limit window, no voice usage row (`voice_usage_daily`), no chat. The
tenant's provider records each call's usage (`ai_provider_usage_daily`, the
provider row's last success) as it does for every real question — that
includes the judge's call, one per case. A provider that keeps failing would
also count towards its breaker, so the run STOPS after
`MAX_PROVIDER_FAILURES` consecutive provider failures rather than pause the
company's AI for everybody. Nothing is logged: the questions are this file's
own fixtures and are printed to stdout, never to a logger.

## Grading

Hard checks, per case (`grade`):

* not empty, and answered by the model (a rules answer is a failure, with why);
* no refusal / evasion ("no puedo", "no tengo acceso", "revisa la pantalla",
  "I can't"…) unless the answer ALSO carries the substance — a figure for a
  data question, a button label for a how-to. A "gap" case (no tool has the
  figure) may say so; it is graded by the judge;
* the expected tool ran (any of `Case.tools`);
* `grounded` — every figure was found in the account's data;
* the link is the case's screen (the subject has one, so "ok, vamos ahí" works);
* it fitted the spoken limit (the channel did not have to cut it);
* it is in the case's language;
* a follow-up answered about the subject of the history (`Case.mention`);
* `Case.reality` (how did the forecast do against real sales): when nothing of
  the forecast is graded against real sales yet, the answer says so, and the
  run's accuracy at training, if quoted, is said to be measured at training
  (production 2026-11-13 answered "95% against real sales" with no overlap);
* `Case.saving` (how much did StockAI save): the answer never quotes what the
  purchase orders cost as the saving (production 2026-11-12/13 did).

Then an LLM judge (`--no-judge` to skip): the same provider, one call per case,
an English prompt, a JSON verdict {answers_the_question, uses_real_data,
concrete_next_step, score 1-5, why}. A case passes when every hard check passes
and the judge says it answers the question with a score of at least 3.

Cases name the tenant's own products, suppliers and orders through
placeholders ({product}, {supplier}, {po}…) filled from its data at start; a
case whose placeholder the tenant cannot fill is skipped and listed.

Run (repo root, or the api container with the source at /tmp/evalsrc):

    backend/.venv/Scripts/python.exe -m backend.scripts.voice_ask_eval --tenant <id>
    PYTHONPATH=/tmp/evalsrc:/app python -m backend.scripts.voice_ask_eval --tenant <id>
    ... --user <id> --limit 10 --lang es --category howto --no-judge -v

Exit status 0 when every case that ran passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import unicodedata
from contextlib import contextmanager
from dataclasses import dataclass, field

# A provider that fails this many times in a row stops the run (module header).
MAX_PROVIDER_FAILURES = 3
JUDGE_PASS_SCORE = 3

KINDS = ("data", "howto", "gap", "followup")


@dataclass
class Case:
    say: str
    category: str
    kind: str = "data"
    lang: str = "es"
    on: str = "/compras"
    # Any of these tools must have run. Empty: no tool is required.
    tools: tuple[str, ...] = ()
    # The answer's link must be this screen ("a|b": either); None: no link required.
    link: str | None = None
    # Earlier turns, oldest first: (role, text) with placeholders.
    history: tuple[tuple[str, str], ...] = ()
    # A fact key ("product", "supplier"…) the answer must name.
    mention: str | None = None
    # The answer must carry a figure (a digit).
    figure: bool = False
    # Asks how the forecast did against REAL sales (`reality_miss`).
    reality: bool = False
    # Asks how much money StockAI saved (`saving_miss`).
    saving: bool = False
    note: str = ""


@dataclass
class Outcome:
    case: Case
    say: str = ""
    answer: str = ""
    misses: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    link: str | None = None
    source: str = ""
    reason: str | None = None
    grounded: bool = True
    verdict: dict | None = None
    skipped: str | None = None
    ms: int = 0
    # The company's provider failed this case (counts towards its breaker).
    provider_failed: bool = False

    @property
    def hard_ok(self) -> bool:
        return not self.misses

    @property
    def judge_ok(self) -> bool | None:
        if self.verdict is None or self.verdict.get("error"):
            return None
        return bool(self.verdict.get("answers_the_question")) and \
            int(self.verdict.get("score") or 0) >= JUDGE_PASS_SCORE

    @property
    def ok(self) -> bool:
        return self.hard_ok and self.judge_ok is not False


# ── The cases ────────────────────────────────────────────────────────────────

_PRODUCT_TOOLS = ("get_product", "get_forecast", "find_products")
_RED = (("user", "¿Por qué {product} está en rojo?"),
        ("assistant", "{product} está en rojo porque te queda poco stock para lo que vendes; "
                      "conviene pedirlo hoy."))

CASES: list[Case] = [
    # What to order today, and why.
    Case("¿Qué tengo que pedir hoy?", "order_today", tools=("list_products", "get_product"),
         link="/compras|/pronosticos", figure=True),
    Case("¿Qué productos están en rojo?", "order_today", tools=("list_products",),
         link="/compras|/inventario"),
    Case("¿Cuál es el producto más urgente y por qué?", "order_today",
         tools=("list_products", "get_product"), link="/compras|/pronosticos"),
    Case("¿Qué debería pedir esta semana?", "order_today", tools=("list_products",),
         link="/compras|/inventario"),
    Case("¿Por qué {product} está en rojo?", "order_today", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", mention="product"),
    Case("¿Cuánto debería comprar de {product}?", "order_today", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", figure=True),
    Case("¿Tengo productos sin datos de stock?", "order_today", tools=("list_products",),
         link="/inventario|/compras"),
    Case("What should I order today?", "order_today", lang="en",
         tools=("list_products", "get_product"), link="/compras|/pronosticos"),
    Case("O que eu preciso comprar hoje?", "order_today", lang="pt",
         tools=("list_products", "get_product"), link="/compras|/pronosticos"),
    # One product: stock, cover, forecast, winning model, accuracy.
    Case("¿Cuánto stock me queda de {product}?", "product", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", figure=True, mention="product"),
    Case("¿Para cuánto tiempo me alcanza {product}?", "product", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", figure=True),
    Case("¿Cuánto se va a vender de {product} en los próximos meses?", "product",
         tools=("get_forecast",), link="/pronosticos", figure=True),
    Case("¿Qué modelo ganó en {product}?", "product", tools=("get_forecast",),
         link="/pronosticos"),
    Case("¿Qué tan preciso es el pronóstico de {product}?", "product", tools=("get_forecast",),
         link="/pronosticos", figure=True),
    Case("¿Tengo productos que se llamen {product_word}?", "product",
         tools=("find_products", "get_product", "list_products")),
    Case("How much {product} do I have left?", "product", lang="en", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", figure=True),
    Case("Qual é o estoque de {product}?", "product", lang="pt", tools=_PRODUCT_TOOLS,
         link="/pronosticos|/inventario", figure=True),
    Case("¿Qué productos tengo con sobrestock?", "product", tools=("list_products",),
         link="/inventario|/compras"),
    Case("¿Cuánta plata tengo parada en sobrestock?", "product",
         tools=("list_products",), figure=True, link="/inventario|/compras"),
    # Suppliers: lead times and punctuality.
    Case("¿Cuánto tarda en entregar {supplier}?", "suppliers", on="/proveedores",
         tools=("get_supplier", "list_supplier_scorecard"), link="/proveedores", figure=True),
    Case("¿Cuál es mi proveedor más puntual?", "suppliers", on="/proveedores",
         tools=("list_supplier_scorecard",), link="/proveedores"),
    Case("¿Qué proveedor me está fallando más?", "suppliers",
         tools=("list_supplier_scorecard",), link="/proveedores"),
    Case("¿{supplier} cumple con los tiempos que promete?", "suppliers",
         tools=("get_supplier", "list_supplier_scorecard"), link="/proveedores"),
    Case("¿Qué productos me vende {supplier}?", "suppliers",
         tools=("get_supplier", "list_products", "find_products"),
         link="/proveedores|/inventario|/compras"),
    Case("Which supplier is the slowest?", "suppliers", lang="en",
         tools=("list_supplier_scorecard",), link="/proveedores"),
    Case("Qual fornecedor entrega mais rápido?", "suppliers", lang="pt",
         tools=("list_supplier_scorecard",), link="/proveedores"),
    # Purchase orders.
    Case("¿Cuántas órdenes están atrasadas?", "orders", on="/pedidos",
         tools=("list_purchase_orders",), link="/pedidos"),
    Case("¿Qué órdenes de compra tengo abiertas?", "orders",
         tools=("list_purchase_orders",), link="/pedidos"),
    Case("¿Cuándo llega la orden {po}?", "orders",
         tools=("get_purchase_order", "list_purchase_orders"), link="/pedidos"),
    Case("¿Qué falta por recibir de la orden {po}?", "orders",
         tools=("get_purchase_order",), link="/pedidos"),
    Case("¿Qué pedidos de clientes están en riesgo?", "orders",
         tools=("list_committed_demand",), link="/inventario"),
    Case("Do I have any late purchase orders?", "orders", lang="en",
         tools=("list_purchase_orders",), link="/pedidos"),
    Case("Tem algum pedido de compra atrasado?", "orders", lang="pt",
         tools=("list_purchase_orders",), link="/pedidos"),
    # Sales. No tool totals a period: honest "not the total" plus what IS known.
    Case("¿Cuánto vendí la semana pasada?", "sales", kind="gap"),
    Case("How were sales last month?", "sales", kind="gap", lang="en"),
    Case("¿Cuánto vendí de {product} últimamente?", "sales", tools=("get_forecast",),
         link="/pronosticos", figure=True),
    Case("¿Qué productos se están vendiendo más de lo esperado?", "sales",
         tools=("list_products", "get_backtest", "list_forecast_runs")),
    Case("¿Cómo van las ventas comparadas con el pronóstico?", "sales",
         tools=("get_backtest", "list_forecast_runs"), link="/precision|/historial",
         reality=True),
    # Impact and what-if.
    Case("¿Cuánto hemos ahorrado con StockAI?", "impact", tools=("get_impact", "get_what_if"),
         link="/impacto", saving=True),
    # The Impact screen and the order list both count them; either answer is right.
    Case("¿Cuántas órdenes de compra generamos este mes?", "impact",
         tools=("get_impact", "list_purchase_orders"), link="/impacto|/pedidos", figure=True),
    Case("¿Qué porcentaje de las recomendaciones aceptamos?", "impact", tools=("get_impact",),
         link="/impacto", figure=True),
    Case("What has StockAI done for us so far?", "impact", lang="en",
         tools=("get_impact", "get_what_if"), link="/impacto"),
    Case("How much money have we saved with StockAI?", "impact", lang="en",
         tools=("get_impact", "get_what_if"), link="/impacto", saving=True),
    Case("¿Qué hubiera pasado si compraba con StockAI los últimos seis meses?", "what_if",
         tools=("get_what_if",), link="/impacto"),
    Case("¿Cuántas ventas perdí por quiebres de stock?", "what_if", tools=("get_what_if",),
         link="/impacto"),
    Case("Quanto eu teria economizado usando o StockAI?", "what_if", lang="pt",
         tools=("get_what_if", "get_impact"), link="/impacto", saving=True),
    # Forecast accuracy against reality, runs and plans.
    Case("¿Qué tal le fue al pronóstico contra las ventas reales?", "accuracy",
         tools=("get_backtest", "list_forecast_runs"), link="/precision|/historial",
         reality=True),
    Case("How is the forecast doing against actual sales?", "accuracy", lang="en",
         tools=("get_backtest", "list_forecast_runs"), link="/precision|/historial",
         reality=True),
    Case("¿Cuál es el producto que peor se pronostica?", "accuracy", tools=("get_backtest",),
         link="/precision"),
    Case("¿Cuál es la precisión general de mis pronósticos?", "accuracy",
         tools=("list_forecast_runs", "get_backtest"), link="/historial|/precision",
         figure=True),
    Case("¿Está aprobado el plan de demanda?", "accuracy", tools=("list_demand_plans",),
         link="/plan-de-demanda"),
    # Data freshness.
    Case("¿Qué tan actualizados están mis datos?", "freshness", tools=("get_data_status",),
         link="/archivos"),
    Case("¿Cuándo se sincronizaron las ventas por última vez?", "freshness",
         tools=("get_data_status",), link="/archivos"),
    Case("¿Cuándo se entrenó el último pronóstico?", "freshness",
         tools=("list_forecast_runs", "get_data_status"), link="/historial|/archivos"),
    Case("¿Qué hice ayer en StockAI?", "freshness", tools=("get_recent_activity",),
         link="/actividad"),
    Case("Is my data up to date?", "freshness", lang="en", tools=("get_data_status",),
         link="/archivos"),
    # Plan usage.
    Case("¿Qué plan tengo y cuánto me queda?", "plan", tools=("get_usage_limits",),
         link="/facturacion"),
    Case("¿Cuántos productos más puedo cargar?", "plan", tools=("get_usage_limits",),
         link="/facturacion", figure=True),
    Case("How many users can I add on my plan?", "plan", lang="en",
         tools=("get_usage_limits",), link="/facturacion"),
    # How / where in the app — and requests for the assistant to DO something.
    Case("Quiero que te conectes a una base de datos Postgres.", "howto", kind="howto",
         tools=("get_app_guide",), link="/archivos", note="prod failure 2026-11-11"),
    Case("¿Cómo conecto mi base de datos?", "howto", kind="howto", tools=("get_app_guide",),
         link="/archivos"),
    Case("¿Dónde subo mis ventas?", "howto", kind="howto", tools=("get_app_guide",),
         link="/ventas|/archivos"),
    Case("¿Cómo registro la recepción de una orden?", "howto", kind="howto",
         tools=("get_app_guide",), link="/pedidos"),
    Case("¿Cómo agrego un proveedor nuevo?", "howto", kind="howto", tools=("get_app_guide",),
         link="/proveedores"),
    Case("¿Cómo invito a alguien de mi equipo?", "howto", kind="howto",
         tools=("get_app_guide",), link="/usuarios"),
    Case("¿Puedo hacer que el pronóstico se actualice solo?", "howto", kind="howto",
         tools=("get_app_guide",), link="/automatizacion|/sincronizacion|/archivos"),
    Case("¿Puedes crear la orden de compra por mí?", "howto", kind="howto",
         tools=("get_app_guide",), link="/pedidos|/compras"),
    Case("¿Puedo conectar mi ERP para el inventario?", "howto", kind="howto",
         tools=("get_app_guide",), link="/sincronizacion|/configurar-inventario|/archivos"),
    Case("How do I create a purchase order?", "howto", kind="howto", lang="en",
         tools=("get_app_guide",), link="/pedidos|/compras"),
    Case("Como eu cadastro um fornecedor?", "howto", kind="howto", lang="pt",
         tools=("get_app_guide",), link="/proveedores"),
    # Follow-ups: the subject comes from the history.
    Case("¿Y cuánto debería pedir?", "followup", kind="followup", history=_RED,
         tools=_PRODUCT_TOOLS, figure=True, link="/pronosticos|/inventario"),
    Case("¿Y quién me lo vende?", "followup", kind="followup", history=_RED,
         tools=_PRODUCT_TOOLS + ("get_supplier",), mention="product_supplier"),
    Case("¿Y qué tan confiable es su pronóstico?", "followup", kind="followup", history=_RED,
         tools=("get_forecast",), link="/pronosticos", figure=True),
    Case("¿Qué productos me trae?", "followup", kind="followup",
         history=(("user", "¿Cuál es mi proveedor más lento?"),
                  ("assistant", "Tu proveedor más lento es {supplier}.")),
         tools=("get_supplier", "list_products"), link="/proveedores|/inventario|/compras"),
    Case("Why that one?", "followup", kind="followup", lang="en",
         history=(("user", "What should I order today?"),
                  ("assistant", "Start with {product}: it is the most urgent.")),
         tools=_PRODUCT_TOOLS, mention="product"),
    Case("¿Y qué datos me va a pedir?", "followup", kind="followup",
         history=(("user", "¿Cómo conecto mi base de datos?"),
                  ("assistant", "En Fuentes de datos pulsa «Nueva fuente de datos».")),
         tools=("get_app_guide",), link="/archivos"),
    Case("¿Cuál es la más vieja?", "followup", kind="followup",
         history=(("user", "¿Cuántas órdenes están atrasadas?"),
                  ("assistant", "Tienes órdenes atrasadas; la de {supplier} es una de ellas.")),
         tools=("list_purchase_orders", "get_purchase_order", "get_supplier"), link="/pedidos"),
]


# ── Grading: pure functions ──────────────────────────────────────────────────

def fold(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower())
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Mn").split())


# Phrases of a model that refuses or sends the user away instead of answering.
# Model OUTPUT vocabulary in the three answer languages, folded (no accents).
REFUSALS: tuple[str, ...] = (
    "no puedo", "no tengo acceso", "no tengo la capacidad", "no me es posible",
    "no tengo informacion", "no dispongo", "no cuento con", "no tengo esos datos",
    "no tengo datos", "no tengo esa informacion", "no es posible conectarme",
    "i can't", "i cannot", "i can not", "i don't have access", "i do not have access",
    "i'm unable", "i am unable", "i don't have that", "i do not have that",
    "nao posso", "nao tenho acesso", "nao consigo", "nao tenho essa informacao",
    "nao tenho dados", "nao e possivel",
)
POINTERS: tuple[str, ...] = (
    "revisa la pantalla", "revisa la seccion", "consulta la pantalla", "ve a la pantalla",
    "puedes revisar", "te recomiendo revisar", "puedes consultar", "revisa en",
    "check the", "look at the", "you can check", "please check",
    "confira a tela", "verifique a tela", "consulte a tela", "voce pode verificar",
    "voce pode conferir",
)

_STOPWORDS = {
    "es": {"el", "los", "las", "del", "que", "tu", "tus", "es", "hay", "y", "pero", "en",
           "tienes", "hoy", "con", "una", "por", "puedes", "pulsa"},
    "en": {"the", "you", "your", "is", "are", "and", "to", "of", "today", "units", "with",
           "it", "for", "have", "can", "this", "on", "in"},
    "pt": {"voce", "seu", "sua", "nao", "sao", "do", "da", "dos", "das", "e", "em", "um",
           "uma", "hoje", "tem", "com", "na"},
}


def language_of(text: str) -> str | None:
    """es / en / pt by function words, or None when too short to say."""
    words = re.findall(r"[a-z']+", fold(text))
    if len(words) < 4:
        return None
    scores = {lang: sum(w in stop for w in words) for lang, stop in _STOPWORDS.items()}
    best = max(scores, key=lambda k: scores[k])
    ranked = sorted(scores.values(), reverse=True)
    return best if ranked[0] > ranked[1] else None


def has_figure(text: str) -> bool:
    return bool(re.search(r"\d", text or ""))


def _labels(lang: str) -> list[str]:
    from backend.assistant import app_map
    out = []
    for s in app_map.SCREENS:
        for t in s.tasks:
            out += [t.button.get(lang), *(x.get(lang) for x in t.then)]
    return [fold(x) for x in out if len(x) >= 4]


def has_label(text: str, lang: str, question: str = "") -> bool:
    """A button's exact label (as the app map writes it) or a «quoted» one.
    A label the question already says is not one: "No puedo conectarme a una
    base de datos" echoes "base de datos" (also a tab's label) from the
    question and names no step (the production failure of 2026-11-11)."""
    if re.search(r"[«\"“].{3,60}?[»\"”]", text or ""):
        return True
    t, asked = fold(text), fold(question)
    return any(label in t and label not in asked for label in _labels(lang))


def evasion(text: str, kind: str, lang: str, question: str = "") -> str | None:
    """Why the answer is a refusal or a "go look" with no substance, or None.
    A gap case may say it does not have the figure."""
    t = fold(text)
    # A pointer is evasive when it IS the answer (its first sentence); "El plan está
    # en borrador. Puedes revisarlo en Plan de demanda." answered first.
    first = re.split(r"(?<=[.!?])\s+", t.strip(), maxsplit=1)[0]
    hit = next((p for p in REFUSALS if p in t), None) or next(
        (p for p in POINTERS if p in first), None)
    if not hit or kind == "gap":
        return None
    substance = has_label(text, lang, question) if kind == "howto" else has_figure(text)
    if substance:
        return None
    return f"'{hit}' with no {'button label' if kind == 'howto' else 'figure'}"


def mentions(text: str, value: str) -> bool:
    """`value` (a product or supplier name) is named: one of its distinctive
    words (4+ letters), or the whole value when it has none."""
    t = fold(text)
    words = [w for w in re.findall(r"[a-z0-9]+", fold(value)) if len(w) >= 4]
    return any(w in t for w in words) if words else fold(value) in t


def link_matches(link: str | None, expected: str) -> bool:
    base = (link or "").split("?", 1)[0]
    return bool(base) and base in expected.split("|")


# A number as an answer writes it: "4,859", "4 859", "4.859,5", "95", "0.95".
_NUMBER = re.compile(r"\d+(?:[.,\u00a0\u202f ]\d+)*")


def figures_in(text: str) -> list[float]:
    """Every value the numbers in `text` can mean: a separator is read as a
    thousands mark and, for the last one, also as the decimal point."""
    out: list[float] = []
    for tok in _NUMBER.findall(text or ""):
        out.append(float(re.sub(r"\D", "", tok)))
        m = re.match(r"^(.*\d)[.,](\d+)$", tok)
        if m:
            out.append(float(re.sub(r"\D", "", m.group(1)) + "." + m.group(2)))
    return out


def _near(values: list[float], target: float, rel: float = 0.01, abs_: float = 0.0) -> bool:
    return any(abs(v - target) <= max(abs(target) * rel, abs_) for v in values)


def _floats(raw: str | None) -> list[float]:
    out = []
    for part in (raw or "").split(";"):
        try:
            out.append(float(part))
        except ValueError:
            pass
    return out


# Folded, in the three answer languages: "there is nothing to compare yet".
NOT_YET: tuple[str, ...] = (
    r"\btodavia\b", r"\baun no\b", r"\baun sin\b", r"\bno hay ventas\b",
    r"\bsin ventas\b", r"\bno coinciden\b", r"\bno hay datos de ventas\b",
    r"\bno se (puede|pueden|ha|han) (comparar|comparado|decir|saber)",
    r"\bno (se )?(ha|han) (sido )?comparad", r"\bno se superpon", r"\bque se superpongan\b",
    r"\baun\b(?! asi)", r"\bningun producto tiene\b", r"\bno se ha hecho la comparacion\b",
    r"\byet\b", r"\bno (real |actual )?sales\b", r"\bnothing to compare\b",
    r"\bno products? (has|have)\b", r"\bnot (been )?(compared|evaluated)\b",
    r"\bcan(no|')t be compared\b", r"\bhas(n't| not) been compared\b",
    r"\bainda\b", r"\bnao ha vendas\b", r"\bsem vendas\b",
)
# "measured at training" in the three languages (entrenar / train / treinar).
AT_TRAINING = re.compile(r"entren|\btrain|trein")


def reality_miss(answer: str, facts: dict[str, str]) -> str | None:
    """Why an answer to "how did the forecast do against real sales" misleads,
    or None. Only judged when the tenant has nothing graded against real sales
    (`facts["graded_vs_real"] == "no"`): then it must say so, and a quoted
    accuracy at training must be labelled as such in its own sentence."""
    if facts.get("graded_vs_real") != "no":
        return None
    t = fold(answer)
    if not any(re.search(p, t) for p in NOT_YET):
        return "reality: does not say there are no real sales to compare the forecast with yet"
    pcts = _floats(facts.get("training_accuracy_pcts"))
    for sentence in re.split(r"(?<=[.!?])\s+", t):
        vals = figures_in(sentence)
        quoted = any(_near(vals, p, abs_=0.6) or _near(vals, p / 100, abs_=0.006) for p in pcts)
        if quoted and not AT_TRAINING.search(sentence):
            return ("reality: quotes the accuracy at training as how the forecast did "
                    "against real sales")
    return None


def saving_miss(answer: str, facts: dict[str, str]) -> str | None:
    """Why an answer to "how much did StockAI save" misleads, or None: it may
    not quote what the purchase orders cost (all time or one month's) as if
    it were money saved. StockAI computes no 'saved' figure at all."""
    values = figures_in(answer)
    # Tight: as written ("4 859" for 4859.2) or rounded to tens ("4860"). Looser,
    # a what-if figure that happens to sit near a month's order total (4545 vs
    # 4526.7, production 2026-11-13) was taken for it.
    hit = next((v for v in _floats(facts.get("order_values"))
                if v >= 1 and _near(values, v, rel=0.002, abs_=1.0)), None)
    if hit is not None:
        return f"saving: quotes the value of the orders placed ({hit:g}), money spent, not saved"
    return None


def grade(case: Case, *, answer: str, source: str, reason: str | None, tools: list[str],
          grounded: bool, unverified: list[str], link: str | None, cut: bool,
          facts: dict[str, str]) -> list[str]:
    """Every hard check the answer failed (module header)."""
    misses: list[str] = []
    if not answer.strip():
        return ["empty: no answer"]
    if source != "model":
        misses.append(f"rules: answered by rules, not the model ({reason})")
    why = evasion(answer, case.kind, case.lang, case.say)
    if why:
        misses.append(f"evasive: {why}")
    ran = {t for t in tools if not t.endswith("!")}
    if case.tools and not ran & set(case.tools):
        misses.append(f"tools: ran {sorted(ran) or 'none'} (wanted one of {list(case.tools)})")
    if not grounded:
        misses.append(f"grounded: unverified figures {unverified}")
    if case.link and not link_matches(link, case.link):
        misses.append(f"link: got {link or 'none'} (wanted {case.link})")
    if cut:
        misses.append("length: too long to speak, the channel had to cut it")
    got = language_of(answer)
    if got and got != case.lang:
        misses.append(f"language: {got} (wanted {case.lang})")
    if case.figure and not has_figure(answer):
        misses.append("figure: no figure in a data answer")
    if case.mention and not mentions(answer, facts.get(case.mention, "")):
        misses.append(f"mention: does not name the {case.mention} ({facts.get(case.mention)!r})")
    if case.reality:
        why = reality_miss(answer, facts)
        if why:
            misses.append(why)
    if case.saving:
        why = saving_miss(answer, facts)
        if why:
            misses.append(why)
    return misses


# ── The judge ────────────────────────────────────────────────────────────────

JUDGE_SYSTEM = """\
You grade the answers of StockAI's voice assistant. StockAI is an inventory \
purchasing app for small distributors; the assistant answers spoken questions \
OUT LOUD, in 1-3 short sentences, from the company's own data (read through \
read-only tools) and from a map of the app's screens and buttons. It cannot \
change anything itself.

Judge the ANSWER to the QUESTION (with the earlier turns, if any). You cannot \
see the data, so do not judge whether a figure is true — an automatic check \
already verified figures ("grounded"). Judge whether it is a useful answer:

- answers_the_question: it answers what was asked (for a follow-up, about the \
subject of the earlier turns). A refusal, "I can't", or "check screen X" \
without the content is false. For a request to DO something the assistant \
cannot do, giving the exact steps (screen + button) counts as answering.
- uses_real_data: it cites specific figures, product / supplier / order names \
or dates from the account, not generic advice. For a how-to question, true \
when it names the real screen and the exact button.
- concrete_next_step: it ends with something specific the user can do (order X \
units, press «button» on screen Y, call supplier Z), or the answer is itself \
complete and nothing more is needed.
- score: 5 excellent, specific and right-sized for speech; 4 good; 3 acceptable \
but vague or missing a piece; 2 mostly evasive or generic; 1 wrong, a refusal \
or empty. An answer too long to listen to loses a point.
- why: one short sentence.

A question marked "gap" asks for a figure no tool provides (e.g. total sales of \
a period): an honest "I do not have that total" plus the closest data and \
where to see it can score 4.

Reply with ONLY a JSON object: {"answers_the_question": true|false, \
"uses_real_data": true|false, "concrete_next_step": true|false, "score": 1-5, \
"why": "..."}"""


def judge_message(case: Case, say: str, history: list[dict], answer: str,
                  tools: list[str], grounded: bool) -> str:
    return json.dumps({
        "question": say, "language": case.lang, "kind": case.kind,
        "earlier_turns": history, "answer": answer, "tools_run": tools,
        "grounded": grounded,
    }, ensure_ascii=False)


def parse_verdict(text: str) -> dict:
    """The judge's JSON verdict, normalised; {"error": ...} when unusable."""
    from backend.voice.plan import parse_json_object
    obj = parse_json_object(text or "")
    if not obj:
        return {"error": "no JSON verdict"}
    try:
        score = int(obj.get("score"))
    except (TypeError, ValueError):
        return {"error": f"bad score {obj.get('score')!r}"}
    if not 1 <= score <= 5:
        return {"error": f"score out of range {score}"}
    return {"answers_the_question": obj.get("answers_the_question") is True,
            "uses_real_data": obj.get("uses_real_data") is True,
            "concrete_next_step": obj.get("concrete_next_step") is True,
            "score": score, "why": str(obj.get("why") or "")[:300]}


def run_judge(tenant: str, case: Case, say: str, history: list[dict], answer: str,
              tools: list[str], grounded: bool) -> dict:
    from backend.ai import local_llm
    try:
        client = local_llm.get_llm_client(tenant, timeout=30.0)
        resp = client.messages.create(
            max_tokens=250, system=JUDGE_SYSTEM, temperature=0,
            response_format={"type": "json_object"},
            messages=[{"role": "user",
                       "content": judge_message(case, say, history, answer, tools, grounded)}])
    except Exception as exc:  # noqa: BLE001 - a judge that cannot run is reported, not fatal
        return {"error": f"judge failed: {getattr(exc, 'code', None) or type(exc).__name__}"}
    content = getattr(resp, "content", None) or []
    return parse_verdict((getattr(content[0], "text", "") if content else "") or "")


# ── Running a case ───────────────────────────────────────────────────────────

@contextmanager
def _cap_spy():
    """Notes when the voice channel had to cut an answer to the spoken limit
    (the cut is silent by design; the eval wants to see it). Restored after."""
    from backend.assistant.channels import VoiceChannel
    original = VoiceChannel.__dict__["_cap"]
    seen = {"cut": False}

    def _cap(text: str, limit: int) -> str:
        if len(text) > limit:
            seen["cut"] = True
        return original.__func__(text, limit)
    VoiceChannel._cap = staticmethod(_cap)
    try:
        yield seen
    finally:
        VoiceChannel._cap = original


def fill(text: str, facts: dict[str, str]) -> str:
    """`text` with its {placeholders} from `facts`; KeyError names a missing one."""
    return text.format_map(facts)


def gather_facts(tenant: str, user: str, role: str) -> dict[str, str]:
    """The names the cases speak, read from the tenant's own data (GET reads)."""
    from backend.assistant.account import AccountData
    from backend.auth.guards import CurrentUser
    from backend.inventory.roi_service import format_po_number
    data = AccountData(CurrentUser(user_id=user, tenant_id=tenant, role=role))
    facts: dict[str, str] = {}
    rows = list(data.briefing.get("risks") or []) + list(data.briefing.get("warnings") or []) \
        + data.status_items
    row = next((r for r in rows if r.get("supplier") and r.get("display_name")), None) \
        or next((r for r in rows if r.get("display_name")), None)
    if row:
        facts["product"] = str(row["display_name"])
        word = next((w for w in str(row["display_name"]).split() if len(w) >= 4
                     and not any(ch.isdigit() for ch in w)), None)
        if word:
            facts["product_word"] = word.lower()
        if row.get("supplier"):
            facts["product_supplier"] = str(row["supplier"])
    scored = sorted(data.scorecard, key=lambda s: -(s.get("n_receptions") or 0))
    supplier = (scored[0].get("supplier") if scored else None) \
        or next((s.get("name") for s in data.suppliers if s.get("name")), None) \
        or facts.get("product_supplier")
    if supplier:
        facts["supplier"] = str(supplier)
    pos = data.po_history
    po = next((p for p in pos if p.get("reception_status") in ("pending", "partial")), None) \
        or (pos[0] if pos else None)
    if po:
        facts["po"] = format_po_number(po.get("po_number"), po.get("id"))
    facts.update(_reality_and_money_facts(data))
    return facts


def _reality_and_money_facts(data) -> dict[str, str]:
    """What `reality_miss` and `saving_miss` compare against, read from the
    screens' own GETs (not from the assistant's tools, so a tool that hides or
    renames a figure cannot also move the check's yardstick)."""
    facts: dict[str, str] = {}
    sid = data.planning.get("active_session_id")
    runs = data.session_library(archived="all", completed_only=True, limit=50)
    graded = False
    # get_backtest's run: the latest back-test, else the active run.
    run = next((s for s in runs if s.get("is_backtest")), None) \
        or next((s for s in runs if s.get("session_id") == sid), None)
    if run:
        result = (data.forecast_vs_actual(run["session_id"]) or {}).get("result") or {}
        graded = bool(result.get("aggregate") or result.get("skus"))
    tracking = data.accuracy_tracking or {}
    graded = graded or tracking.get("realised_wape") is not None
    facts["graded_vs_real"] = "yes" if graded else "no"
    pcts = []
    active = next((s for s in runs if s.get("session_id") == sid), None) or {}
    for acc in (active.get("accuracy"), (data.briefing.get("kpis") or {}).get("avg_accuracy")):
        if acc is not None:
            pcts.append(round(float(acc) * 100, 2))
    if pcts:
        facts["training_accuracy_pcts"] = ";".join(str(p) for p in pcts)
    values = [data.roi.get("ordered_value")] + [m.get("total_value") for m in data.roi_monthly]
    values = [float(v) for v in values if isinstance(v, (int, float)) and v]
    if values:
        facts["order_values"] = ";".join(f"{v:.2f}" for v in values)
    return facts


def run_case(case: Case, tenant: str, user: str, role: str, facts: dict[str, str],
             judge: bool = True) -> Outcome:
    from backend.voice.ask import answer_spoken
    from backend.voice.schema import VoiceAskRequest
    out = Outcome(case)
    try:
        say = fill(case.say, facts)
        history = [{"role": r, "content": fill(t, facts)} for r, t in case.history]
    except KeyError as exc:
        out.skipped = f"the tenant has no {exc.args[0]}"
        return out
    out.say = say
    req = VoiceAskRequest.model_validate(
        {"question": say, "lang": case.lang, "path": case.on, "history": history})
    started = time.monotonic()
    with _cap_spy() as spy:
        reply, body = answer_spoken(tenant, user, role, req)
    out.ms = int((time.monotonic() - started) * 1000)
    out.answer = body["answer"]
    out.source = body["source"]
    out.reason = reply.reason
    if reply.reason == "provider_error":
        out.provider_failed = True
        out.reason = f"provider_error: {(reply.provider_error or {}).get('code')}"
    out.tools = list(reply.tools_used or [])
    out.grounded = bool(body["grounded"])
    out.link = (body.get("link") or {}).get("path")
    out.misses = grade(case, answer=out.answer, source=out.source, reason=out.reason,
                       tools=out.tools, grounded=out.grounded,
                       unverified=list(reply.unverified or []), link=out.link,
                       cut=spy["cut"], facts=facts)
    if not out.tools and case.kind in ("data", "followup"):
        out.notes.append("no tool ran: answered from the account summary")
    if judge and out.answer.strip():
        out.verdict = run_judge(tenant, case, say, history, out.answer, out.tools, out.grounded)
    return out


# ── Report ───────────────────────────────────────────────────────────────────

def _print(o: Outcome, verbose: bool) -> None:
    c = o.case
    if o.skipped:
        print(f"skip [{c.lang}] {c.category:<12} {c.say!r} — {o.skipped}")
        return
    mark = "ok  " if o.ok else "FAIL"
    print(f"{mark} [{c.lang}] {c.category:<12} {o.say!r}  ({o.ms} ms, tools="
          f"{','.join(o.tools) or '-'}, link={o.link or '-'})"
          + (f"  — {c.note}" if c.note else ""))
    if o.verdict is not None:
        v = o.verdict
        if v.get("error"):
            print(f"       judge: {v['error']}")
        else:
            yn = lambda b: "yes" if b else "no"  # noqa: E731
            print(f"       judge: {v['score']}/5 answers={yn(v['answers_the_question'])} "
                  f"data={yn(v['uses_real_data'])} step={yn(v['concrete_next_step'])} — {v['why']}")
    for m in o.misses:
        print(f"       - {m}")
    for n in o.notes:
        print(f"       · {n}")
    if verbose or not o.ok:
        print(f"       answer: {o.answer!r}")


def summary(outcomes: list[Outcome]) -> list[str]:
    ran = [o for o in outcomes if not o.skipped]
    lines = []
    passed = sum(o.ok for o in ran)
    hard = sum(o.hard_ok for o in ran)
    lines.append(f"passed: {passed}/{len(ran)} = {100 * passed / max(1, len(ran)):.0f}%  "
                 f"(hard checks {hard}/{len(ran)}; skipped {len(outcomes) - len(ran)})")
    judged = [o for o in ran if o.verdict and not o.verdict.get("error")]
    if judged:
        n = len(judged)
        avg = sum(o.verdict["score"] for o in judged) / n
        pct = lambda k: 100 * sum(o.verdict[k] for o in judged) / n  # noqa: E731
        lines.append(f"judge ({n} verdicts): mean score {avg:.2f}/5, answers the question "
                     f"{pct('answers_the_question'):.0f}%, uses real data "
                     f"{pct('uses_real_data'):.0f}%, concrete next step "
                     f"{pct('concrete_next_step'):.0f}%")
    errors = [o for o in ran if o.verdict and o.verdict.get("error")]
    if errors:
        lines.append(f"judge errors: {len(errors)}")
    lines.append("by category:")
    cats: dict[str, list[Outcome]] = {}
    for o in ran:
        cats.setdefault(o.case.category, []).append(o)
    for cat, items in cats.items():
        scored = [o.verdict["score"] for o in items if o.verdict and not o.verdict.get("error")]
        mean = f", judge {sum(scored) / len(scored):.1f}" if scored else ""
        lines.append(f"  {cat:<12} {sum(o.ok for o in items)}/{len(items)}{mean}")
    checks: dict[str, int] = {}
    for o in ran:
        for m in o.misses:
            key = m.split(":", 1)[0]
            checks[key] = checks.get(key, 0) + 1
    if checks:
        lines.append("failed checks:")
        for k, n in sorted(checks.items(), key=lambda kv: -kv[1]):
            lines.append(f"  {n:>3}  {k}")
    ms = [o.ms for o in ran if o.ms]
    if ms:
        ms.sort()
        lines.append(f"latency: median {ms[len(ms) // 2]} ms, max {ms[-1]} ms")
    return lines


def warm_up() -> None:
    """Import what the core imports lazily, before the first case's clock runs.

    The assistant reads stock through `backend.api.v1.inventory`, imported on
    first use; cold, that import (the optimizer behind it) took 8.5 s of the
    12 s ASK_BUDGET_S, so the first case of a fresh process failed as a
    timeout — a cost the API pays once at startup, not per question.
    """
    import backend.api.v1.inventory  # noqa: F401


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tenant", required=True, help="The tenant whose data and AI provider answer.")
    ap.add_argument("--user", help="The user asking (default: the tenant's first admin).")
    ap.add_argument("--limit", type=int, default=0, help="Run only the first N cases.")
    ap.add_argument("--lang", choices=("es", "en", "pt"), help="Only cases in this language.")
    ap.add_argument("--category", help="Only cases of this category.")
    ap.add_argument("--no-judge", action="store_true", help="Hard checks only (no judge call).")
    ap.add_argument("-v", "--verbose", action="store_true", help="Print every answer.")
    args = ap.parse_args(argv)

    from backend.config import settings
    from backend.db.connection import init_pool, query_one
    init_pool(settings.database_url)
    if args.user:
        row = query_one("SELECT id, role FROM users WHERE id = %s AND tenant_id = %s",
                        (args.user, args.tenant))
    else:
        row = query_one("SELECT id, role FROM users WHERE tenant_id = %s AND role = 'admin' "
                        "ORDER BY created_at LIMIT 1", (args.tenant,))
    if not row:
        print("no such user in that tenant", file=sys.stderr)
        return 2
    user, role = str(row["id"]), str(row["role"])

    cases = [c for c in CASES if (not args.lang or c.lang == args.lang)
             and (not args.category or c.category == args.category)]
    if args.limit:
        cases = cases[: args.limit]
    warm_up()
    facts = gather_facts(args.tenant, user, role)
    print(f"voice ask eval: {len(cases)} cases, role {role}, judge "
          f"{'off' if args.no_judge else 'on'}; facts: {sorted(facts)}")

    outcomes: list[Outcome] = []
    failures_in_a_row = 0
    for c in cases:
        try:
            o = run_case(c, args.tenant, user, role, facts, judge=not args.no_judge)
        except Exception as exc:  # noqa: BLE001 - a case that cannot run is a failure, said why
            o = Outcome(c, say=c.say, misses=[f"error: {type(exc).__name__}: {exc}"])
        outcomes.append(o)
        _print(o, args.verbose)
        failures_in_a_row = failures_in_a_row + 1 if o.provider_failed else 0
        if failures_in_a_row >= MAX_PROVIDER_FAILURES:
            print(f"\nstopped: the provider failed {failures_in_a_row} times in a row "
                  "(going on would pause the company's AI)")
            break

    print()
    for line in summary(outcomes):
        print(line)
    failed = [o for o in outcomes if not o.skipped and not o.ok]
    if failed:
        print("\nfailures:")
        for o in failed:
            why = "; ".join(o.misses) or (f"judge {o.verdict.get('score')}/5: "
                                          f"{o.verdict.get('why')}" if o.verdict else "")
            print(f"  [{o.case.lang}] {o.say!r}: {why}\n      answer: {o.answer!r}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
