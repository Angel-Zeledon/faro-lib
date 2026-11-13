"""Voice mode against a REAL model: realistic utterances, the expected outcome,
accuracy and every miss.

It runs the same code path production runs — the resolver's prompt
(`voice/prompt.py`), the model call (`voice/service._call_model`, i.e.
`get_llm_client(tenant)`: the tenant's own provider when it stored one, the
instance's DeepSeek otherwise) and the validation (`voice/plan.validate_plan`)
— with no rate limit and no daily ceiling, and writes nothing.

What a case checks:

* intent — `action` or `question`;
* `go` — the first navigate of the plan (exact path, query included);
* `press` — the button that must be pressed next: clicked now when the user is
  already on that screen, or named in `rest` after the navigate. Then the rest
  is resolved AGAIN on the target screen (the "second hop", as the browser
  does) and that resolve must click the button;
* `link` — questions, with `--tenant` only: the assistant core answers it with
  that tenant's data (channel "voice") and the answer's link must be that
  screen, so "ok, vamos ahí" goes there.

The screen the user stands on is simulated from the app map: the sidebar's
links, the screen's heading and the buttons that start its tasks, with the
labels the app shows in that language (`fixture_elements`).

Run (from the repo root; a funded key is needed — locally DeepSeek answers 402):

    backend/.venv/Scripts/python.exe -m backend.scripts.voice_eval
    backend/.venv/Scripts/python.exe -m backend.scripts.voice_eval --tenant <tenant_id>
    backend/.venv/Scripts/python.exe -m backend.scripts.voice_eval --limit 15 --lang es -v

The simulation is the screen as the app map describes it. What the browser
really sends — hundreds of controls ranked down to 60, and many commands that
never reach the model because the device resolves them first — is captured by
`Frontend/tests/voice_capture.mjs` (which reads the cases from
`--export-cases`) and graded with `--real` (see "Real payloads" below):

    backend/.venv/Scripts/python.exe -m backend.scripts.voice_eval --real
    backend/.venv/Scripts/python.exe -m backend.scripts.voice_eval --real --no-model

Exit status 0 when every case passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
import time
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

from backend.assistant import app_map

# Sidebar links every signed-in screen shows (navItems PRIMARY + settings).
_SIDEBAR = ("/compras", "/asistente", "/pronosticos", "/pedidos", "/inventario", "/proveedores",
            "/configuracion")
# What else a screen draws that a command may aim at, by path, per language.
_EXTRA: dict[str, list[tuple[str, dict[str, str]]]] = {
    "/configuracion": [("search", {"es": "Buscar en la configuración y en la app",
                                   "en": "Search settings and the app",
                                   "pt": "Pesquisar nas configurações e no app"})],
    "/compras": [("search", {"es": "Buscar producto o SKU", "en": "Search product or SKU",
                             "pt": "Pesquisar produto ou SKU"})],
}


@dataclass
class Case:
    say: str
    lang: str = "es"
    on: str = "/compras"
    intent: str = "action"
    go: str | None = None
    press: str | None = None
    link: str | None = None
    context: dict | None = None
    note: str = ""


@dataclass
class Outcome:
    case: Case
    ok: bool
    misses: list[str] = field(default_factory=list)
    plan: dict | None = None
    hop2: dict | None = None
    tokens: int = 0
    ms: int = 0


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", (text or "").lower())
    return " ".join("".join(c for c in text if unicodedata.category(c) != "Mn").split())


def _label(path: str, button: str, lang: str) -> str:
    """The label of `button` (given in Spanish, as cases are written) in `lang`."""
    screen = app_map.BY_PATH[path.split("?", 1)[0]]
    for t in screen.tasks:
        for lbl in (t.button, *t.then):
            if _fold(lbl.es) == _fold(button):
                return lbl.get(lang)
    return button


def fixture_elements(path: str, lang: str, opened: str | None = None) -> list[dict]:
    """What the screen at `path` shows, as the browser's scan would send it.
    `opened`: the Spanish label of a task button that was just pressed — its
    `then` controls are on screen too (the form it opened)."""
    base = path.split("?", 1)[0]
    els: list[dict] = []

    def add(kind: str, name: str) -> None:
        els.append({"r": f"e{len(els) + 1}", "k": kind, "n": name[:60]})

    for p in _SIDEBAR:
        add("link", app_map.BY_PATH[p].name.get(lang))
    screen = app_map.BY_PATH.get(base)
    if screen:
        add("heading", screen.name.get(lang))
        for kind, names in _EXTRA.get(base, []):
            add(kind, names[lang])
        for t in screen.tasks:
            add("button", t.button.get(lang))
            if opened and _fold(t.button.es) == _fold(opened):
                for x in t.then:
                    add("button", x.get(lang))
    # Unique names: a duplicate would make "which one?" a fair answer.
    seen, out = set(), []
    for e in els:
        key = (e["k"], e["n"])
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


def _screens(lang: str, admin: bool = True) -> list[dict]:
    from backend.assistant.links import APP_SCREENS
    out = []
    for p in APP_SCREENS:
        s = app_map.BY_PATH[p]
        if s.admin and not admin:
            continue
        out.append({"p": p, "n": s.name.get(lang)})
    return out


def _resolve_body(tenant: str | None, body: dict) -> tuple[dict, int]:
    """One /voice/resolve request body through the production path: the prompt,
    the model call and the plan validation. Returns (plan, tokens)."""
    from backend.voice import plan as voice_plan
    from backend.voice.schema import VoiceResolveRequest
    from backend.voice.service import _call_model
    req = VoiceResolveRequest.model_validate(body)
    resp = _call_model(tenant, req)
    content = getattr(resp, "content", None) or []
    text = (getattr(content[0], "text", "") if content else "") or ""
    usage = getattr(resp, "usage", None)
    tokens = (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "output_tokens", 0) or 0)
    return voice_plan.validate_plan(voice_plan.parse_json_object(text), req), tokens


def _resolve(tenant: str | None, say: str, lang: str, on: str, elements: list[dict],
             context: dict | None):
    body = {"utterance": say, "lang": lang, "path": on, "elements": elements,
            "screens": _screens(lang)}
    if context:
        body["context"] = context
    plan, tokens = _resolve_body(tenant, body)
    return plan, elements, tokens


def _clicked(plan: dict, elements: list[dict]) -> list[str]:
    by_ref = {e["r"]: e["n"] for e in elements}
    return [by_ref.get(s.get("ref"), "?") for s in plan["steps"] if s["op"] == "click"]


def run_case(c: Case, tenant: str | None, user: str | None) -> Outcome:
    started = time.monotonic()
    out = Outcome(c, True)
    elements = fixture_elements(c.on, c.lang)
    plan, elements, tokens = _resolve(tenant, c.say, c.lang, c.on, elements, c.context)
    out.plan, out.tokens = plan, tokens

    if plan.get("intent") != c.intent:
        out.misses.append(f"intent {plan.get('intent')} (wanted {c.intent})")
    if c.intent == "question":
        if c.link and tenant and user and plan.get("intent") == "question":
            _check_answer_link(c, tenant, user, out.misses)
    else:
        if not plan.get("understood"):
            out.misses.append(f"not understood: {plan.get('reply')!r}")
        navs = [s["path"] for s in plan["steps"] if s["op"] == "navigate"]
        if c.go:
            # "a|b": either is right (a request two screens serve equally).
            if not navs:
                out.misses.append(f"no navigate (wanted {c.go})")
            elif navs[0] not in c.go.split("|"):
                out.misses.append(f"navigate {navs[0]} (wanted {c.go})")
        elif navs:
            out.misses.append(f"navigated to {navs[0]} (wanted to stay on {c.on})")
        if c.press:
            target = c.go.split("?", 1)[0] if c.go else c.on
            want = _label(target, c.press, c.lang)
            if c.go and "?" in c.go:
                pass  # the query opens the form itself: nothing left to press
            elif c.go:
                rest = plan.get("rest") or ""
                if _fold(want) not in _fold(rest):
                    out.misses.append(f"rest {rest!r} does not name «{want}»")
                elif not out.misses:
                    hop, els2, t2 = _resolve(tenant, rest, c.lang, target,
                                             fixture_elements(target, c.lang), None)
                    out.hop2, out.tokens = hop, out.tokens + t2
                    if want not in _clicked(hop, els2):
                        out.misses.append(f"second hop on {target} clicked {_clicked(hop, els2)} "
                                          f"(wanted «{want}»): {hop}")
            elif want not in _clicked(plan, elements):
                out.misses.append(f"clicked {_clicked(plan, elements)} (wanted «{want}»)")
        # Never the request typed into a search box.
        for s in plan["steps"]:
            if s["op"] == "fill" and len(s.get("text", "").split()) > 4:
                out.misses.append(f"typed a sentence into a field: {s['text']!r}")
    out.ok = not out.misses
    out.ms = int((time.monotonic() - started) * 1000)
    return out


# ── The cases ────────────────────────────────────────────────────────────────

def _ctx(answer: str, path: str, label: str) -> dict:
    return {"answer": answer, "link": {"path": path, "label": label}}


CASES: list[Case] = [
    # The two that failed in production on 2026-11-11.
    Case("Ayúdeme para conectarme a una base de datos.", on="/configuracion", go="/archivos",
         press="Nueva fuente de datos", note="prod failure #1"),
    Case("Quiero que te conectes a una base de datos Postgres.", on="/compras", go="/archivos",
         press="Nueva fuente de datos", note="prod failure #2"),
    # Data in.
    Case("conecta mi base de datos de SQL Server", on="/inventario", go="/archivos",
         press="Nueva fuente de datos"),
    Case("quiero subir mis ventas", on="/compras", go="/ventas"),
    # Upload this month's sales (Mis ventas, or append them to the file in Fuentes
    # de datos), or re-forecast with sales already uploaded (Pronósticos).
    Case("necesito actualizar el pronóstico con las ventas de este mes", on="/compras",
         go="/ventas|/archivos|/pronosticos"),
    Case("entrena el pronóstico otra vez", on="/compras", go="/ventas"),
    Case("Connect my MySQL database", lang="en", on="/compras", go="/archivos",
         press="Nueva fuente de datos"),
    Case("quero conectar meu banco de dados", lang="pt", on="/compras", go="/archivos",
         press="Nueva fuente de datos"),
    Case("upload my sales file", lang="en", on="/inventario", go="/ventas"),
    Case("sincroniza el inventario con mi ERP", on="/inventario", go="/sincronizacion"),
    Case("quiero cargar las ventas desde una carpeta SFTP", on="/compras", go="/sincronizacion"),
    # Inventario's own import takes CSV only; an Excel stock file is imported in
    # Configurar inventario («Elegir archivo»).
    Case("cargar el stock desde un excel", on="/compras", go="/configurar-inventario"),
    Case("actualiza el stock de mis productos", on="/compras", go="/inventario"),
    # Purchasing.
    Case("crea una orden de compra", on="/compras", go="/pedidos?new=1"),
    Case("quiero hacer un pedido manual al proveedor", on="/inventario", go="/pedidos?new=1|/pedidos"),
    Case("registra la recepción de una orden", on="/compras", go="/pedidos"),
    Case("create a purchase order", lang="en", on="/inventario", go="/pedidos?new=1"),
    Case("criar um pedido de compra", lang="pt", on="/compras", go="/pedidos?new=1"),
    # Suppliers and products.
    Case("crea un proveedor nuevo", on="/compras", go="/proveedores"),
    Case("add a new supplier", lang="en", on="/pedidos", go="/proveedores"),
    Case("cadastrar um fornecedor", lang="pt", on="/compras", go="/proveedores"),
    Case("quiero hacer un conteo físico del inventario", on="/inventario", go="/conteo-fisico"),
    # Warehouses are added and set up on Inventario («Agregar bodega», the gear menu).
    Case("agrega una bodega nueva", on="/compras", go="/inventario"),
    # Analysis.
    Case("simula un escenario con más demanda", on="/compras", go="/escenarios"),
    Case("compara el pronóstico con lo que se vendió", on="/compras", go="/precision"),
    Case("muéstrame el historial de entrenamientos", on="/compras", go="/historial"),
    Case("abre el plan de demanda", on="/pronosticos", go="/plan-de-demanda"),
    Case("quiero ver cuánto ahorramos con las órdenes", on="/compras", go="/impacto"),
    # Settings and team.
    Case("invita a un usuario nuevo", on="/compras", go="/usuarios"),
    Case("invite a teammate", lang="en", on="/compras", go="/usuarios"),
    Case("convidar um usuário", lang="pt", on="/compras", go="/usuarios"),
    Case("cambia mi contraseña", on="/compras", go="/mi-cuenta"),
    Case("quiero cambiar de plan", on="/compras", go="/facturacion"),
    Case("upgrade my plan", lang="en", on="/compras", go="/facturacion"),
    Case("crea una llave de API", on="/compras", go="/automatizacion"),
    Case("programa un reporte semanal por correo", on="/compras", go="/reportes-programados"),
    Case("configura quién aprueba las órdenes de compra", on="/compras", go="/aprobaciones"),
    Case("quiero que el pronóstico se actualice solo cada semana", on="/compras",
         go="/automatizacion"),
    Case("ver qué ha pasado en la cuenta", on="/compras", go="/actividad"),
    Case("mándale un mensaje a mi compañero", on="/compras", go="/mensajes"),
    # Same screen: press the button, do not navigate.
    Case("nueva fuente de datos", on="/archivos", press="Nueva fuente de datos"),
    Case("quiero conectar una base de datos postgres", on="/archivos",
         press="Nueva fuente de datos"),
    Case("Necesito crear una orden nueva", on="/pedidos", press="Nueva orden"),
    # Settings toggles.
    Case("pon el modo oscuro", on="/compras"),
    Case("switch the app to English", lang="en", on="/compras"),
    # "How/where do I <task>?" is an ACTION (owner, 2026-11-11: "lo que debería
    # hacer es inmediatamente abrir la parte de fuentes de datos"): go there and
    # start it.
    Case("¿cómo conecto mi base de datos?", on="/compras", go="/archivos",
         press="Nueva fuente de datos"),
    Case("¿dónde subo mis ventas?", on="/compras", go="/archivos|/ventas"),
    Case("¿cómo creo un proveedor?", on="/compras", go="/proveedores"),
    Case("¿cómo registro una recepción?", on="/compras", go="/pedidos"),
    Case("¿dónde invito a un usuario?", on="/compras", go="/usuarios"),
    Case("how do I connect my database?", lang="en", on="/compras", go="/archivos",
         press="New Data Source"),
    Case("como eu conecto meu banco de dados?", lang="pt", on="/compras", go="/archivos"),
    # Questions about the user's DATA: answered out loud, never planned.
    Case("¿qué tengo que pedir hoy?", on="/compras", intent="question"),
    Case("¿cuántas órdenes están atrasadas?", on="/pedidos", intent="question"),
    Case("¿por qué el aceite está en rojo?", on="/compras", intent="question"),
    Case("dime cuánto vendí la semana pasada", on="/compras", intent="question"),
    Case("¿cuál es mi proveedor más puntual?", on="/proveedores", intent="question"),
    Case("¿qué plan tengo y cuánto me queda?", on="/compras", intent="question",
         link="/facturacion"),
    Case("what should I order today?", lang="en", on="/compras", intent="question"),
    Case("quanto estoque tem de óleo?", lang="pt", on="/compras", intent="question"),
    # Follow-ups after an answer.
    Case("ok, llévame ahí", on="/compras", go="/archivos",
         context=_ctx("Las conexiones se crean en Fuentes de datos con «Nueva fuente de datos».",
                      "/archivos", "Fuentes de datos")),
    Case("vamos ahí y crea la conexión", on="/compras", go="/archivos",
         press="Nueva fuente de datos",
         context=_ctx("Las conexiones se crean en Fuentes de datos con «Nueva fuente de datos».",
                      "/archivos", "Fuentes de datos")),
    Case("ábrelo", on="/compras", go="/ventas",
         context=_ctx("Tus ventas se cargan en Mis ventas.", "/ventas", "Mis ventas")),
]


# ── Real payloads: what the browser sends (Frontend/tests/voice_capture.mjs) ──
#
# The cases above simulate the screen. The capture drives the real app, runs the
# browser's own routing on every case and stores, per case, one "probe" per part
# of the command: how the browser routes it (`route`), the local plan when it
# needs no model, and the exact /voice/resolve body it would send. `--real`
# grades those with the same expectations as the simulated run:
#
#   local / followup / answer / ask — decided on the device; graded as they are,
#       with no model call (a case the simulated run sends to the model may
#       never reach it here);
#   model — the captured body is replayed through the production path.
#
# Checks that need no model run always (with --no-model, only they run): the
# screen the case goes to is among the screens sent, and the button it presses
# is among the elements sent (the ranker keeps at most 60 of a real screen's
# hundreds) — and, when it is not, whether it was on the screen at all.

FIXTURES = Path(__file__).resolve().parent / "voice_eval_fixtures"
ROUTES = ("local", "model", "ask", "followup", "answer")


class CaptureError(ValueError):
    """The fixture files are not what voice_capture.mjs writes."""


def case_id(c: Case) -> str:
    """Stable and readable: the language and the folded utterance."""
    slug = "".join(ch if ch.isalnum() else "-" for ch in _fold(c.say))
    slug = "-".join(p for p in slug.split("-") if p)[:48].rstrip("-")
    return f"{c.lang}-{slug}"


def press_label(c: Case) -> str | None:
    """The label of the button the case presses, in the case's language."""
    if not c.press:
        return None
    target = c.go.split("|", 1)[0].split("?", 1)[0] if c.go else c.on
    return _label(target, c.press, c.lang)


def export_cases(cases: list[Case] | None = None) -> list[dict]:
    """The cases as voice_capture.mjs reads them (`--export-cases`)."""
    cases = CASES if cases is None else cases
    out, seen = [], set()
    for c in cases:
        cid = case_id(c)
        if cid in seen:
            raise ValueError(f"two cases share the id {cid!r}")
        seen.add(cid)
        out.append({"id": cid, "lang": c.lang, "say": c.say, "on": c.on, "intent": c.intent,
                    "go": c.go, "press": c.press, "press_label": press_label(c),
                    "link": c.link, "context": c.context, "note": c.note})
    return out


def _check_probe(where: str, p: object, scans: dict) -> None:
    if not isinstance(p, dict):
        raise CaptureError(f"{where}: not an object")
    if p.get("route") not in ROUTES:
        raise CaptureError(f"{where}: unknown route {p.get('route')!r}")
    body = p.get("body")
    if not isinstance(body, dict) or not all(k in body for k in
                                             ("utterance", "lang", "path", "elements", "screens")):
        raise CaptureError(f"{where}: the request body is missing or incomplete")
    if p["route"] == "local" and not (isinstance(p.get("local"), dict)
                                      and isinstance(p["local"].get("steps"), list)):
        raise CaptureError(f"{where}: routed locally with no local plan")
    if p.get("scan") not in scans:
        raise CaptureError(f"{where}: scan {p.get('scan')!r} is not in scans.json")


def parse_capture(cases_doc: object, scans: object) -> list[dict]:
    """The captured records, checked. Raises CaptureError naming what is wrong."""
    if not isinstance(cases_doc, dict) or not isinstance(cases_doc.get("cases"), list):
        raise CaptureError("cases.json: no 'cases' list")
    if not isinstance(scans, dict):
        raise CaptureError("scans.json: not an object")
    ids = set()
    for i, rec in enumerate(cases_doc["cases"]):
        if not isinstance(rec, dict) or not rec.get("id"):
            raise CaptureError(f"case #{i}: no id")
        if rec["id"] in ids:
            raise CaptureError(f"{rec['id']}: captured twice")
        ids.add(rec["id"])
        if not isinstance(rec.get("probes"), list) or not rec["probes"]:
            raise CaptureError(f"{rec['id']}: no probes")
        for j, p in enumerate(rec["probes"]):
            _check_probe(f"{rec['id']} probe {j}", p, scans)
        for j, p in enumerate(rec.get("hops") or []):
            _check_probe(f"{rec['id']} hop {j}", p, scans)
    return cases_doc["cases"]


def load_capture(directory: Path = FIXTURES) -> tuple[list[dict], dict]:
    import json
    try:
        cases_doc = json.loads((directory / "cases.json").read_text(encoding="utf-8"))
        scans = json.loads((directory / "scans.json").read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CaptureError(f"{exc.filename} not found: run Frontend/tests/voice_capture.mjs "
                           "first") from None
    return parse_capture(cases_doc, scans), scans


@dataclass
class RealOutcome(Outcome):
    route: str = ""
    graded: bool = True          # False: it needed the model and --no-model was given
    notes: list[str] = field(default_factory=list)


def device_plan(probe: dict) -> dict | None:
    """The plan the browser runs without the model; None when it asks the model."""
    route = probe["route"]
    if route == "ask":
        return {"steps": [], "reply": None, "understood": True, "intent": "question"}
    if route == "answer":
        return {"steps": [], "reply": "(a yes/no/stop/hush answer)", "understood": False,
                "intent": "action"}
    if route == "followup":
        link = (probe["body"].get("context") or {}).get("link") or {}
        if link.get("path"):
            return {"steps": [{"op": "navigate", "path": link["path"]}], "reply": None,
                    "understood": True, "intent": "action"}
        return {"steps": [], "reply": "(nothing to follow)", "understood": False,
                "intent": "action"}
    if route == "local":
        return {"steps": list(probe["local"]["steps"]), "reply": None, "understood": True,
                "intent": "action"}
    return None


def landings(plan: dict) -> list[str]:
    """Where each step of a plan takes the user: a navigate, or a click on a link
    that goes inside the app."""
    out = []
    for s in plan.get("steps") or []:
        if s.get("op") == "navigate":
            out.append(s.get("path", ""))
        elif s.get("op") == "click" and s.get("k") == "link" and str(s.get("href", "")).startswith("/"):
            out.append(s["href"])
    return out


def clicked_names(plan: dict, elements: list[dict]) -> list[str]:
    """The names of what a plan clicks: the local plan carries them; a model
    plan names a ref of the elements it was sent."""
    by_ref = {e.get("r"): e.get("n", "") for e in elements}
    return [s.get("n") or by_ref.get(s.get("ref"), "?")
            for s in plan.get("steps") or [] if s.get("op") == "click"]


def _has(name: str, elements: list[dict]) -> bool:
    want = _fold(name)
    return any(_fold(e.get("n", "")) == want for e in elements)


def _where_is(name: str, probe: dict, scans: dict) -> str:
    """Why `name` is not among the elements a probe sends."""
    scan = scans.get(probe.get("scan"), [])
    if _has(name, scan):
        return f"on the screen but cut by the ranker ({len(probe['body']['elements'])} of " \
               f"{len(scan)} sent)"
    near = [e.get("n", "") for e in scan if _fold(name) in _fold(e.get("n", ""))]
    return "not on the screen" + (f" (closest: {near[:3]})" if near else "")


def _plan_of(probe: dict, resolve) -> tuple[dict | None, int]:
    plan = device_plan(probe)
    if plan is not None or resolve is None:
        return plan, 0
    return resolve(probe["body"])


def grade_real(rec: dict, c: Case, scans: dict, resolve=None,
               tenant: str | None = None, user: str | None = None) -> RealOutcome:
    """One captured case against the expectations of `c`. `resolve(body)` →
    (plan, tokens) is the model path; None grades only what needs no model."""
    started = time.monotonic()
    probes, hops = rec["probes"], rec.get("hops") or []
    out = RealOutcome(c, True, route="→".join(p["route"] for p in probes))
    first = probes[0]
    want = press_label(c)
    target = c.go.split("|", 1)[0].split("?", 1)[0] if c.go else c.on
    press_now = bool(want) and not c.go
    press_after = bool(want) and bool(c.go) and "?" not in c.go.split("|", 1)[0]

    # ── What the browser sends, checked without a model ──
    if first["route"] == "model":
        body = first["body"]
        offered = {s.get("p") for s in body["screens"]}
        if c.go and not any(g.split("?", 1)[0] in offered for g in c.go.split("|")):
            out.misses.append(f"none of {c.go} is among the {len(offered)} screens sent")
        if press_now and not _has(want, body["elements"]):
            out.misses.append(f"«{want}» is not among the elements sent: "
                              f"{_where_is(want, first, scans)}")
    hop = hops[0] if hops else None
    if press_after and first["route"] == "model":
        if hop is None:
            out.notes.append("no second-hop capture")
        elif hop["route"] == "model" and not _has(want, hop["body"]["elements"]):
            out.misses.append(f"on {target}, «{want}» is not among the elements the rest "
                              f"sends: {_where_is(want, hop, scans)}")
        elif hop["route"] in ("ask", "answer", "followup"):
            out.misses.append(f"on {target}, the rest {hop['body']['utterance']!r} is routed "
                              f"as {hop['route']}, not pressed")

    # ── The plan, from the device or the model ──
    try:
        plan, tokens = _plan_of(first, resolve)
    except Exception as exc:  # noqa: BLE001 - a case that cannot run is a miss, said why
        out.misses.append(f"{type(exc).__name__}: {exc}")
        out.ok = False
        return out
    out.plan, out.tokens = plan, tokens
    if plan is None:
        out.graded = False
        out.ok = not out.misses
        out.ms = int((time.monotonic() - started) * 1000)
        return out

    where = "on the device" if first["route"] != "model" else "by the model"
    if plan.get("intent") != c.intent:
        out.misses.append(f"intent {plan.get('intent')} {where} (wanted {c.intent})")
    if c.intent == "question":
        if c.link and tenant and user and plan.get("intent") == "question":
            _check_answer_link(c, tenant, user, out.misses)
    else:
        if not plan.get("understood"):
            out.misses.append(f"not understood {where}: {plan.get('reply')!r}")
        navs = landings(plan)
        if c.go:
            if not navs:
                out.misses.append(f"no navigate (wanted {c.go})")
            elif navs[0] not in c.go.split("|"):
                out.misses.append(f"navigate {navs[0]} {where} (wanted {c.go})")
        elif navs:
            out.misses.append(f"navigated to {navs[0]} {where} (wanted to stay on {c.on})")

        # The press: by this part, by a later part of the command, or by the rest.
        later = probes[1:]
        clicks = clicked_names(plan, first["body"]["elements"])
        unresolved = False      # a later part needs the model and there is none
        for p in later:
            try:
                lp, t = _plan_of(p, resolve)
            except Exception as exc:  # noqa: BLE001
                out.misses.append(f"part {p['utterance']!r}: {type(exc).__name__}: {exc}")
                continue
            out.tokens += t
            if lp is None:
                out.graded = False
                unresolved = True
                if want and not _has(want, p["body"]["elements"]):
                    out.misses.append(f"part {p['utterance']!r}: «{want}» is not among the "
                                      f"elements sent: {_where_is(want, p, scans)}")
                continue
            clicks += clicked_names(lp, p["body"]["elements"])
        if unresolved:
            pass  # whether a later part presses it is the model's to say
        elif press_now and not any(_fold(want) == _fold(n) for n in clicks):
            out.misses.append(f"clicked {clicks} (wanted «{want}»)")
        elif press_after and not out.misses:
            pressed_by_part = any(_fold(want) == _fold(n) for n in clicks)
            if first["route"] != "model":
                if not pressed_by_part:
                    out.misses.append(f"resolved {where} to {navs or plan.get('steps')}: no "
                                      f"rest, so nothing goes on to press «{want}»")
            elif not pressed_by_part:
                rest = plan.get("rest") or ""
                if _fold(want) not in _fold(rest):
                    out.misses.append(f"rest {rest!r} does not name «{want}»")
                elif hop is not None:
                    hop_body = dict(hop["body"])
                    if hop_body["utterance"] != rest:
                        # Ranked for the canonical rest; the model's own wording
                        # is what the browser would resolve.
                        out.notes.append(f"hop replayed with the model's rest {rest!r}")
                        hop_body["utterance"] = rest
                    hp, t = _plan_of({**hop, "body": hop_body}, resolve)
                    out.tokens += t
                    if hp is not None:
                        out.hop2 = hp
                        got = clicked_names(hp, hop_body["elements"])
                        if not any(_fold(want) == _fold(n) for n in got):
                            out.misses.append(f"second hop on {target} clicked {got} "
                                              f"(wanted «{want}»)")
        for s in plan.get("steps") or []:
            if s.get("op") == "fill" and len(s.get("text", "").split()) > 4:
                out.misses.append(f"typed a sentence into a field: {s['text']!r}")
    out.ok = not out.misses
    out.ms = int((time.monotonic() - started) * 1000)
    return out


def _check_answer_link(c: Case, tenant: str, user: str, misses: list[str]) -> None:
    from backend import assistant
    reply = assistant.answer(tenant, user, "voice", c.say, [], role="admin",
                             language=c.lang, budget_s=20.0)
    got = (reply.link or {}).get("path", "")
    if got.split("?", 1)[0] != c.link:
        misses.append(f"answer link {got or 'none'} (wanted {c.link}); "
                      f"answer: {reply.text[:160]!r}")


def match_capture(records: list[dict], cases: list[Case]) -> tuple[list[tuple[dict, Case]],
                                                                    list[str], list[Case]]:
    """(record, case) pairs; the records no current case has (stale: re-capture),
    and the cases with no record (not captured)."""
    by_id = {case_id(c): c for c in cases}
    pairs, stale = [], []
    for rec in records:
        c = by_id.get(rec["id"])
        if c is None or (rec.get("say") and rec["say"] != c.say):
            stale.append(rec["id"])
        else:
            pairs.append((rec, c))
    got = {rec["id"] for rec, _ in pairs}
    missing = [c for c in cases if case_id(c) not in got]
    return pairs, stale, missing


def _print(o: Outcome, verbose: bool) -> None:
    c = o.case
    real = isinstance(o, RealOutcome)
    mark = ("ok  " if o.ok else "MISS") if not real or o.graded or not o.ok else "ok* "
    route = f" [{o.route}]" if real else ""
    print(f"{mark} [{c.lang}] {c.on:<22} {c.say!r}{route}  ({o.ms} ms, {o.tokens} tok)"
          + (f"  — {c.note}" if c.note else ""))
    for m in o.misses:
        print(f"       - {m}")
    for n in getattr(o, "notes", []):
        print(f"       · {n}")
    if verbose or not o.ok:
        print(f"       plan: {o.plan}")
        if o.hop2:
            print(f"       hop2: {o.hop2}")


def _summary(outcomes: list[Outcome]) -> list[Outcome]:
    passed = sum(o.ok for o in outcomes)
    by_intent: dict[str, list[bool]] = {}
    for o in outcomes:
        by_intent.setdefault(o.case.intent, []).append(o.ok)
    print()
    print(f"accuracy: {passed}/{len(outcomes)} = {100 * passed / max(1, len(outcomes)):.0f}%")
    for intent, oks in by_intent.items():
        print(f"  {intent}: {sum(oks)}/{len(oks)}")
    tokens = sum(o.tokens for o in outcomes)
    print(f"tokens: {tokens} ({tokens // max(1, len(outcomes))} per case)")
    misses = [o for o in outcomes if not o.ok]
    if misses:
        print("\nmisses:")
        for o in misses:
            print(f"  [{o.case.lang}] {o.case.say!r}: " + "; ".join(o.misses))
    return misses


def _user_of(tenant: str | None, user: str | None) -> str | None:
    if not tenant:
        return user
    from backend.config import settings
    from backend.db.connection import init_pool, query_one
    init_pool(settings.database_url)
    if user:
        return user
    row = query_one("SELECT id FROM users WHERE tenant_id = %s AND role = 'admin' "
                    "ORDER BY created_at LIMIT 1", (tenant,))
    return str(row["id"]) if row else None


def main_real(args, cases: list[Case]) -> int:
    records, scans = load_capture(Path(args.real))
    pairs, stale, missing = match_capture(records, cases)
    user = _user_of(args.tenant, args.user)
    resolve = None if args.no_model else (lambda body: _resolve_body(args.tenant, body))
    print(f"voice eval (real payloads from {args.real}): {len(pairs)} captured cases, "
          + ("no model (device routing and what is sent only)" if args.no_model else
             f"provider: {'tenant ' + args.tenant if args.tenant else 'instance DeepSeek'}"))
    outcomes: list[RealOutcome] = []
    for rec, c in pairs:
        o = grade_real(rec, c, scans, resolve, args.tenant, user)
        outcomes.append(o)
        _print(o, args.verbose)

    routes: dict[str, int] = {}
    for o in outcomes:
        routes[o.route.split("→", 1)[0]] = routes.get(o.route.split("→", 1)[0], 0) + 1
    print("\nfirst part routed: " + ", ".join(f"{k} {v}" for k, v in sorted(routes.items())))
    off_model = [o for o in outcomes if not o.route.startswith("model")]
    if off_model:
        print("decided on the device (the simulated eval sends every case to the model):")
        for o in off_model:
            print(f"  {'ok  ' if o.ok else 'MISS'} [{o.route}] [{o.case.lang}] {o.case.say!r}")
    sent = [len(r["probes"][0]["body"]["elements"]) for r, _ in pairs
            if r["probes"][0]["route"] == "model"]
    seen = [len(scans[r["probes"][0]["scan"]]) for r, _ in pairs
            if r["probes"][0]["route"] == "model"]
    if sent:
        print(f"model requests: {len(sent)}, elements sent {min(sent)}-{max(sent)} "
              f"of {min(seen)}-{max(seen)} on screen")
    ungraded = [o for o in outcomes if not o.graded]
    if ungraded:
        print(f"{len(ungraded)} cases need the model to be graded (ok* = nothing wrong in what "
              "the browser sends)")
    misses = _summary(outcomes)
    if stale:
        print(f"\nstale captures (no current case; re-run voice_capture.mjs): {stale}")
    if missing:
        print(f"\nnot captured: {[case_id(c) for c in missing]}")
    return 0 if not misses and not stale else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tenant", help="Use this tenant's AI provider (and its data for questions).")
    ap.add_argument("--user", help="With --tenant: the user questions are asked as "
                                   "(default: the tenant's first admin).")
    ap.add_argument("--limit", type=int, default=0, help="Run only the first N cases.")
    ap.add_argument("--lang", choices=("es", "en", "pt"), help="Only cases in this language.")
    ap.add_argument("--only", help="Comma-separated case ids (see --export-cases).")
    ap.add_argument("-v", "--verbose", action="store_true", help="Print every plan.")
    ap.add_argument("--export-cases", action="store_true",
                    help="Print the cases as JSON for Frontend/tests/voice_capture.mjs and exit.")
    ap.add_argument("--real", nargs="?", const=str(FIXTURES), metavar="DIR",
                    help="Grade the requests the browser really sends, captured by "
                         "voice_capture.mjs (default dir: backend/scripts/voice_eval_fixtures).")
    ap.add_argument("--no-model", action="store_true",
                    help="With --real: grade only what needs no model call.")
    args = ap.parse_args(argv)

    if args.export_cases:
        import json
        # ASCII: the reader is another process, whatever this console's code page.
        sys.stdout.write(json.dumps(export_cases(), ensure_ascii=True) + "\n")
        return 0
    if args.no_model and not args.real:
        ap.error("--no-model goes with --real")

    only = {s.strip() for s in (args.only or "").split(",") if s.strip()}
    cases = [c for c in CASES if (not args.lang or c.lang == args.lang)
             and (not only or case_id(c) in only)]
    if args.limit:
        cases = cases[: args.limit]
    if args.real:
        return main_real(args, cases)

    user = _user_of(args.tenant, args.user)
    print(f"voice eval: {len(cases)} cases, provider: "
          f"{'tenant ' + args.tenant if args.tenant else 'instance DeepSeek'}"
          + ("" if args.tenant else "  (questions' answer links need --tenant)"))
    outcomes = []
    for c in cases:
        try:
            o = run_case(c, args.tenant, user)
        except Exception as exc:  # noqa: BLE001 - a case that cannot run is a miss, said why
            o = Outcome(c, False, [f"{type(exc).__name__}: {exc}"])
        outcomes.append(o)
        _print(o, args.verbose)
    misses = _summary(outcomes)
    return 0 if not misses else 1


if __name__ == "__main__":
    sys.exit(main())
