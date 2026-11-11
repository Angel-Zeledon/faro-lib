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

Exit status 0 when every case passed, 1 otherwise.
"""
from __future__ import annotations

import argparse
import sys
import time
import unicodedata
from dataclasses import dataclass, field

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


def _resolve(tenant: str | None, say: str, lang: str, on: str, elements: list[dict],
             context: dict | None):
    from backend.voice import plan as voice_plan
    from backend.voice.schema import VoiceResolveRequest
    from backend.voice.service import _call_model
    body = {"utterance": say, "lang": lang, "path": on, "elements": elements,
            "screens": _screens(lang)}
    if context:
        body["context"] = context
    req = VoiceResolveRequest.model_validate(body)
    resp = _call_model(tenant, req)
    content = getattr(resp, "content", None) or []
    text = (getattr(content[0], "text", "") if content else "") or ""
    usage = getattr(resp, "usage", None)
    tokens = (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "output_tokens", 0) or 0)
    return voice_plan.validate_plan(voice_plan.parse_json_object(text), req), elements, tokens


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
            from backend import assistant
            reply = assistant.answer(tenant, user, "voice", c.say, [], role="admin",
                                     language=c.lang, budget_s=20.0)
            got = (reply.link or {}).get("path", "")
            if got.split("?", 1)[0] != c.link:
                out.misses.append(f"answer link {got or 'none'} (wanted {c.link}); "
                                  f"answer: {reply.text[:160]!r}")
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


def _print(o: Outcome, verbose: bool) -> None:
    c = o.case
    mark = "ok  " if o.ok else "MISS"
    print(f"{mark} [{c.lang}] {c.on:<22} {c.say!r}  ({o.ms} ms, {o.tokens} tok)"
          + (f"  — {c.note}" if c.note else ""))
    for m in o.misses:
        print(f"       - {m}")
    if verbose or not o.ok:
        print(f"       plan: {o.plan}")
        if o.hop2:
            print(f"       hop2: {o.hop2}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tenant", help="Use this tenant's AI provider (and its data for questions).")
    ap.add_argument("--user", help="With --tenant: the user questions are asked as "
                                   "(default: the tenant's first admin).")
    ap.add_argument("--limit", type=int, default=0, help="Run only the first N cases.")
    ap.add_argument("--lang", choices=("es", "en", "pt"), help="Only cases in this language.")
    ap.add_argument("-v", "--verbose", action="store_true", help="Print every plan.")
    args = ap.parse_args(argv)

    cases = [c for c in CASES if not args.lang or c.lang == args.lang]
    if args.limit:
        cases = cases[: args.limit]

    user = args.user
    if args.tenant:
        from backend.config import settings
        from backend.db.connection import init_pool, query_one
        init_pool(settings.database_url)
        if not user:
            row = query_one("SELECT id FROM users WHERE tenant_id = %s AND role = 'admin' "
                            "ORDER BY created_at LIMIT 1", (args.tenant,))
            user = str(row["id"]) if row else None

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
    return 0 if not misses else 1


if __name__ == "__main__":
    sys.exit(main())
