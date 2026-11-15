"""Where an answer's subject lives in the app: `{path, label}` for voice mode.

Owner, 2026-11-10: after "¿cuál fue el modelo ganador en Aceite 900 ml?" the
user says "ok, vamos ahí a verlo", and the app must know where "ahí" is. So a
reply carries a link to the screen that shows what it talked about — when the
subject is clear.

## Derived, not asked for

The link is NEVER read from the model's text. It is derived from the tools the
turn actually ran and the arguments and results they had: `get_forecast` that
found SKU-024 means `/pronosticos?sku=SKU-024`, whatever the prose says. A
model can mistype a path or be talked into one by text in the data; a tool
call that succeeded is a fact. The last subject-bearing call of the turn wins
(the answer is about what was looked up last), and a turn with no such call
has no link.

## Validated against the app's routes

`APP_SCREENS` is every route of `Frontend/src/components/layout/navItems.ts`
`SCREENS` (a test parses that file and fails when the two drift), and
`QUERY_PARAMS` the query each screen really reads on load — checked in the
page source, not guessed:

  * `/pronosticos?sku=` opens that product (Inventario's "Ver pronóstico");
    `?session=` opens that run;
  * `/precision?session=` opens that run's comparison;
  * `/proveedores?focus=` narrows the list to that supplier and highlights its
    row — and, for a name with NO supplier record, opens a pre-filled NEW
    supplier form, so it is only ever derived from a supplier card that exists.

A how-to answer (`get_app_guide`, the app map) links the screen where the task
is done — the bare path, never the query that would open its form.

Params a screen reads that START something (`/pedidos?new=1`) are
deliberately not allowed: a link is a place, never an action. Anything that
does not validate is dropped (`None`), not repaired. An admin-only screen is
never linked for another role. `/facturacion` is not a screen at all (it is
only where a checkout returns): the plan and its usage live in `/mi-cuenta`.
"""
from __future__ import annotations

import json
import re
from typing import Any, Iterable
from urllib.parse import parse_qsl, urlencode, urlsplit

# Same list, same order as navItems.ts SCREENS (test_voice_links.py parses it).
APP_SCREENS: tuple[str, ...] = (
    "/compras", "/pedidos", "/inventario", "/proveedores", "/pronosticos", "/asistente",
    "/configuracion", "/configurar-inventario", "/conteo-fisico", "/sincronizacion",
    "/escenarios", "/historial", "/precision", "/plan-de-demanda", "/consenso", "/impacto",
    "/mi-cuenta", "/usuarios", "/ventas", "/archivos", "/aprobaciones",
    "/organizacion", "/reportes-programados", "/automatizacion", "/api", "/instalacion",
    "/actividad", "/mensajes",
)
# navItems.ts `adminOnly: true`.
ADMIN_ONLY: frozenset[str] = frozenset({"/usuarios", "/aprobaciones", "/automatizacion",
                                        "/instalacion"})

# The query each screen reads on load and that only NAVIGATES (see header).
QUERY_PARAMS: dict[str, frozenset[str]] = {
    "/pronosticos": frozenset({"sku", "session"}),
    "/precision": frozenset({"session", "tab"}),
    "/proveedores": frozenset({"focus"}),
}

MAX_LINK_PATH_CHARS = 200
MAX_LABEL_CHARS = 80
_MAX_VALUE_CHARS = 100
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def validate_path(path: Any, role: str = "viewer") -> str | None:
    """`path` as a canonical app link, or None when it is not one: a registered
    screen (exactly), only the query that screen reads, short printable values.
    """
    if not isinstance(path, str) or not path.startswith("/") or len(path) > MAX_LINK_PATH_CHARS:
        return None
    if _CONTROL.search(path) or "#" in path or "//" in path:
        return None
    parts = urlsplit(path)
    if parts.scheme or parts.netloc or parts.path not in APP_SCREENS:
        return None
    if parts.path in ADMIN_ONLY and role != "admin":
        return None
    allowed = QUERY_PARAMS.get(parts.path, frozenset())
    pairs = parse_qsl(parts.query, keep_blank_values=True) if parts.query else []
    seen = set()
    for key, value in pairs:
        if key not in allowed or key in seen or not value.strip() \
                or len(value) > _MAX_VALUE_CHARS or _CONTROL.search(value):
            return None
        seen.add(key)
    return parts.path + (f"?{urlencode(pairs)}" if pairs else "")


def _screen_name(path: str, language: str) -> str:
    from backend.assistant import app_map
    from backend.notifications.locale import render
    slug = path.strip("/")
    try:
        return render(language, f"screen_name_{slug}")
    except KeyError:
        # Every screen's own name is in the app map (checked against
        # translations.ts); the catalogue only names the ones answers used first.
        return app_map.screen_name(path, language) or slug


def make_link(path: str, language: str, subject: str | None = None,
              role: str = "viewer") -> dict | None:
    """{path, label} or None. The label is the screen's name in the user's
    language, then the subject as the data writes it ("Pronósticos · Aceite")."""
    valid = validate_path(path, role)
    if not valid:
        return None
    label = _screen_name(valid.split("?", 1)[0], language)
    subject = _CONTROL.sub(" ", str(subject or "")).strip()
    if subject:
        label = f"{label} · {subject}"
    if len(label) > MAX_LABEL_CHARS:
        label = label[: MAX_LABEL_CHARS - 1].rstrip() + "…"
    return {"path": valid, "label": label}


def _q(path: str, **params: str) -> str:
    return f"{path}?{urlencode(params)}"


def _target(name: str, args: dict, result: dict) -> tuple[str, str | None] | None:
    """(path, subject) for one successful tool call, or None when the call has
    no subject a screen shows (a search, a miss)."""
    if result.get("error") or result.get("found") is False:
        return None
    if name == "get_forecast":
        sku = result.get("sku")
        return (_q("/pronosticos", sku=sku), result.get("display_name") or sku) if sku else None
    if name == "get_product":
        sku = result.get("sku")
        if not sku:
            return None
        name_ = (result.get("status") or {}).get("display_name") or sku
        # A product with a stock signal is a forecast product: /pronosticos opens
        # on it (its card shows stock, signal and the order). Without one there
        # is nothing to open but the inventory list.
        return (_q("/pronosticos", sku=sku), name_) if result.get("status") else ("/inventario", name_)
    if name == "list_products":
        signal = str(args.get("signal") or "").upper()
        return ("/compras", None) if signal in ("", "PEDIR_YA", "PEDIR_PRONTO") \
            and not args.get("supplier") else ("/inventario", None)
    if name == "get_supplier":
        card = result.get("card") or {}
        if card.get("name"):
            return _q("/proveedores", focus=card["name"]), card["name"]
        # Scored but with no supplier record: no `focus` (it would open a NEW
        # supplier form). The subject is the name as the data writes it, never
        # the model's argument.
        return "/proveedores", (result.get("performance") or {}).get("supplier")
    if name == "list_supplier_scorecard":
        return "/proveedores", None
    if name == "list_purchase_orders":
        return "/pedidos", None
    if name == "get_purchase_order":
        return "/pedidos", result.get("reference")
    if name == "list_committed_demand":
        return "/inventario", None
    if name == "get_recent_activity":
        return "/actividad", None
    if name == "list_forecast_runs":
        return "/historial", None
    if name == "get_backtest":
        sid = result.get("session_id")
        return (_q("/precision", session=sid), result.get("session_name")) if sid else None
    if name in ("get_impact", "get_what_if"):
        return "/impacto", None
    if name == "get_data_status":
        return "/archivos", None
    if name == "get_usage_limits":
        # Mi cuenta › "Uso y límites": the ceilings, their usage and the plan.
        return "/mi-cuenta", None
    if name == "list_demand_plans":
        return "/plan-de-demanda", None
    if name == "get_app_guide":
        # "¿Cómo conecto mi base de datos?" -> the screen where it is done, so
        # "ok, vamos ahí" goes there. The screen, never a query that opens its
        # form: the person presses the button the answer named.
        matches = result.get("matches") or []
        first = matches[0] if matches and isinstance(matches[0], dict) else {}
        path = first.get("path")
        return (path, None) if isinstance(path, str) else None
    return None


def derive(calls: Iterable[tuple[str, dict, dict | str, bool]], language: str,
           role: str = "viewer") -> dict | None:
    """The link for a turn from its tool calls `(name, args, result, ok)`,
    oldest first: the latest call with a subject whose link validates.

    `result` is the handler's dict (`tools.call_tool`), whole even when the
    text the model read was capped; JSON text is accepted too, and text that
    does not parse is skipped rather than guessed at."""
    for name, args, result, ok in reversed(list(calls)):
        if not ok:
            continue
        if isinstance(result, str):
            try:
                result = json.loads(result)
            except ValueError:
                continue
        if not isinstance(result, dict):
            continue
        target = _target(name, args if isinstance(args, dict) else {}, result)
        if not target:
            continue
        link = make_link(target[0], language, target[1], role)
        if link:
            return link
    return None
