"""The app map: what every StockAI screen is for and how each task starts there.

Owner, 2026-11-11: "the model is very dumb, it has almost no context of what the
app does". Voice mode's planner knew the NAMES of the screens and the elements
of the screen the user stood on, nothing else, so "ayúdame a conectarme a una
base de datos" went to Configuración and typed the request into its search box,
and the assistant answered "how do I connect my database?" with "check the files
screen". Both now read this one description:

* `render_for_resolver(lang)` — compact, appended to the voice resolver's
  system prompt (`backend/voice/prompt.py`), with the labels the user's screen
  shows in that language, so the model can say "go to /archivos, then press
  «Nueva fuente de datos»".
* `guide(topic, ...)` — the assistant's `get_app_guide` tool
  (`backend/assistant/tools.py`): which screen, which button, what it asks
  for, who may do it. `links.py` turns its first match into the answer's link.
* `overview()` — one English line per screen for the assistant's system
  prompt (`core.DEEP_LINKS`).
* `form_queries(path)` — the queries a screen reads on load that OPEN a form or
  a section (`/pedidos?new=1`). The resolver may navigate to them; an answer's
  link may not (`links.py`: a link is a place, never an action).

## Checked against the frontend, not trusted

`backend/tests/test_voice_appmap.py` parses the frontend and fails when this
file drifts from it: every `navItems.ts` SCREENS route has an entry and no
entry is anything else; every label with an i18n key is that key's es / en /
pt value in `Frontend/src/i18n/translations.ts` (a literal label must appear
in the page source); every query in `form_queries` is one its page reads;
every button `Task.opens` names is marked as an opener where the page renders
it, and no button the map leaves unmarked is.
Labels were taken from each page's source, 2026-11-11.

## Language

The descriptions are English (prompt text). The labels are the app's own
Spanish / English / Portuguese copy — what the model matches against the
names of the elements on screen — and the `says` lists are the words users
SAY when they want each task, matched against their message. Both are values
read from the UI and from user input, not copy this module writes, which is
why it is on the allow-list of `test_no_spanish_in_backend_logic.py`.
"""
from __future__ import annotations

import math
import re
import unicodedata
from dataclasses import dataclass, field

LANGS = ("es", "en", "pt")


@dataclass(frozen=True)
class Label:
    """A visible label in the three UI languages. `key` is its i18n key in
    translations.ts; empty when the page renders the text literally."""
    key: str
    es: str
    en: str
    pt: str

    def get(self, lang: str) -> str:
        return getattr(self, lang if lang in LANGS else "es")


def L(key: str, es: str, en: str, pt: str) -> Label:  # noqa: N802 - reads as data
    return Label(key, es, en, pt)


@dataclass(frozen=True)
class Task:
    """One thing a user starts on a screen.

    `button` is the control that starts it. `does` is English; `{0}`, `{1}`…
    stand for `then[0]`, `then[1]`… — controls inside what the button opens,
    rendered in the request's language. `query` opens it on load, when the page
    reads one (`form_queries`). `who`: "" anyone who can open the screen,
    "editor" analysts and admins (hidden from viewers), "admin" admins only.
    `says`: how users ask for it, per language. `minor`: see the field.

    `opens` / `then_opens`: see below. Voice mode presses a button the page
    marks as only opening something at once, and asks "Voy a: …" before any
    other (`Frontend/src/components/voice/executor.ts`, `gateFor`)."""
    button: Label
    does: str
    then: tuple[Label, ...] = ()
    query: str = ""
    who: str = ""
    says: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Left out of the resolver's map to keep it short (the screen's purpose
    # still names the capability, and on that screen the button is in
    # ELEMENTS); always in `guide()`.
    minor: bool = False
    # True when `button` only OPENS something — a form, a panel, a dialog, a
    # menu, a section — and writes nothing until a later button inside it is
    # pressed. Every element that renders it carries `data-voice-opens` (or
    # `aria-haspopup`, or is a disclosure), and voice presses it without
    # asking. False for anything that saves, creates, sends, approves, applies
    # or uploads — and for tabs and links, which the executor knows by their
    # role and need no flag. test_voice_appmap.py holds the page to it.
    opens: bool = False
    # The same, for the controls in `then` (by index) that only open or choose
    # inside what `button` opened: «Base de datos» / «Subir archivo» pick the
    # kind of source in the new-source panel without submitting it.
    then_opens: tuple[int, ...] = ()

    def describe(self, lang: str) -> str:
        return self.does.format(*(f"«{t.get(lang)}»" for t in self.then))


@dataclass(frozen=True)
class Screen:
    path: str
    name: Label
    purpose: str
    tasks: tuple[Task, ...] = ()
    admin: bool = False
    says: dict[str, tuple[str, ...]] = field(default_factory=dict)


def _says(es: str = "", en: str = "", pt: str = "") -> dict[str, tuple[str, ...]]:
    """Phrases separated by ";" per language (keeps the table below readable)."""
    return {lang: tuple(p.strip() for p in text.split(";") if p.strip())
            for lang, text in (("es", es), ("en", en), ("pt", pt)) if text}


# ── The map ──────────────────────────────────────────────────────────────────
# Same order as navItems.ts SCREENS. Keep each line short: the whole map is
# sent with every model-planned voice command (target: ≤ ~2.5k tokens).

_NOT_VIEWERS = "editor"

SCREENS: tuple[Screen, ...] = (
    Screen("/compras", L("nav.hoy", "Panel de compras", "Purchasing Panel", "Painel de compras"),
           "today's purchasing: product cards to order now (red) or this week (amber), a cart, "
           "budget, transfers between warehouses.",
           (Task(L("hoy.btn_approve", "Aprobar", "Approve", "Aprovar"),
                 "on a product card: puts that line in the cart (quantity editable)",
                 who=_NOT_VIEWERS, says=_says("aprobar la compra del aceite", "approve this line")),
            Task(L("hoy.btn_download_po", "Descargar orden de compra",
                   "Download purchase order", "Baixar pedido de compra"),
                 "in the cart bar: creates the purchase order from the cart, then {0}",
                 then=(L("hoy.generate_send_btn", "Enviar a proveedores ahora",
                         "Send to suppliers now", "Enviar aos fornecedores agora"),),
                 who=_NOT_VIEWERS,
                 says=_says("generar la orden de compra", "generate the purchase order",
                            "gerar pedido de compra")),
            Task(L("budget.new", "Nuevo presupuesto", "New budget", "Novo orçamento"),
                 "purchase budget form: period, amount, scope", who=_NOT_VIEWERS,
                 says=_says("crear un presupuesto de compras", "set a purchase budget"),
                 minor=True, opens=True)),
           says=_says("qué tengo que pedir hoy; panel de compras", "what to order today",
                      "o que comprar hoje")),
    Screen("/pedidos", L("nav.orders", "Pedidos", "Orders", "Pedidos"),
           "purchase orders: create, send to suppliers, record arrivals, mark paid, cancel, "
           "approve; transfers tab.",
           (Task(L("po.manual_new_order", "Nueva orden", "New order", "Novo pedido"),
                 "form: supplier, products, quantities, unit cost; saved with «Crear orden»",
                 query="new=1", who=_NOT_VIEWERS,
                 says=_says("crear una orden de compra; hacer un pedido manual",
                            "create a purchase order", "criar um pedido de compra"), opens=True),
            Task(L("po.reception_btn_register", "Registrar llegada", "Log arrival",
                   "Registrar chegada"),
                 "on an order row ({0} when late): quantity arrived per product, or {1}",
                 then=(L("attention.confirm_arrival", "Confirmar llegada", "Confirm arrival",
                         "Confirmar chegada"),
                       L("po.reception_btn_all_arrived", "Llegó todo completo",
                         "Everything arrived", "Chegou tudo completo")),
                 who=_NOT_VIEWERS,
                 says=_says("registrar una recepción; llegó el pedido", "receive an order",
                            "receber pedido"), opens=True, then_opens=(0,)),
            Task(L("roi.send_po", "Enviar pedido", "Send order", "Enviar pedido"),
                 "on an order row: sends it to its supplier (email/WhatsApp)", who=_NOT_VIEWERS,
                 says=_says("enviar la orden al proveedor", "send the order to the supplier")),
            Task(L("mobile.more_actions", "Más acciones", "More actions", "Mais ações"),
                 "on an order row: mark paid, cancel, undo send or reception", who=_NOT_VIEWERS,
                 says=_says("marcar la orden como pagada; cancelar una orden", "mark as paid"),
                 opens=True),
            Task(L("bulk.orders.open_button", "Importar órdenes", "Import orders",
                   "Importar pedidos"),
                 "import orders from a CSV/Excel file", who=_NOT_VIEWERS, minor=True, opens=True),
            Task(L("po.erp_open", "Exportar al ERP", "Export to ERP", "Exportar para o ERP"),
                 "download approved orders in the ERP's file format", minor=True, opens=True)),
           says=_says("ver mis órdenes de compra", "purchase orders")),
    Screen("/inventario", L("nav.inventory", "Inventario", "Inventory", "Estoque"),
           "stock per product with its signal and order quantity; product data (cost, lead time, "
           "supplier, minimum); warehouses; events; committed customer demand. There is no "
           "add-product button: products come from a stock file, a sync or the sales.",
           (Task(L("inventory.view_update", "Actualizar stock", "Update stock", "Atualizar estoque"),
                 "editor: stock, lead days and supplier per product; {0} opens the stock-file "
                 "importer (CSV/Excel, map columns)",
                 then=(L("inventory.btn_import_csv_arrow", "Importar CSV →", "Import CSV →",
                         "Importar CSV →"),),
                 who=_NOT_VIEWERS,
                 says=_says("cargar el stock; actualizar existencias", "update my stock",
                            "atualizar estoque"), opens=True, then_opens=(0,)),
            Task(L("inventory.title_edit", "Editar", "Edit", "Editar"),
                 "on a product row (tab «Todos los productos»): its cost, price, lead time, "
                 "supplier, minimum order", who=_NOT_VIEWERS,
                 says=_says("cambiar el costo de un producto", "change a product's lead time"),
                 opens=True),
            Task(L("inventory.menu_more", "Más acciones", "More actions", "Mais ações"),
                 "menu: {0} (breakage, expiry), {1}, {2}",
                 then=(L("inventory.shrinkage_btn_register", "Registrar salida", "Log stock-out",
                         "Registrar saída"),
                       L("count.page_title", "Conteo físico", "Stock count", "Contagem física"),
                       L("nav.inventory_sync", "Sincronización de inventario", "Inventory sync",
                         "Sincronização de estoque")),
                 who=_NOT_VIEWERS, says=_says("registrar una merma", "log a stock-out"),
                 opens=True, then_opens=(0, 1, 2)),
            Task(L("inventory.wh_add_btn", "Agregar bodega", "Add warehouse", "Adicionar depósito"),
                 "name a new warehouse", who=_NOT_VIEWERS,
                 says=_says("agregar una bodega", "add a warehouse"), minor=True, opens=True),
            Task(L("inventory.menu_analysis", "Análisis", "Analysis", "Análise"),
                 "views: money not moving, rising costs, committed demand ({0})",
                 then=(L("committed.add", "Agregar compromiso", "Add commitment",
                         "Adicionar compromisso"),),
                 says=_says("demanda comprometida de un cliente", "committed demand"),
                 opens=True, then_opens=(0,)),
            Task(L("inventory.events_section_title", "Eventos y temporadas", "Events and seasons",
                   "Eventos e temporadas"),
                 "events that lift demand: {0}",
                 then=(L("inventory.events_btn_add", "Agregar evento o temporada",
                         "Add event or season", "Adicionar evento ou temporada"),),
                 says=_says("agregar Black Friday", "add a season"),
                 minor=True, opens=True, then_opens=(0,))),
           says=_says("ver mi inventario", "inventory", "estoque")),
    Screen("/proveedores", L("nav.suppliers", "Proveedores", "Suppliers", "Fornecedores"),
           "suppliers: contact, lead time, payment terms, minimum order, price breaks; "
           "scorecard of real performance.",
           (Task(L("suppliers.add_supplier", "Agregar proveedor", "Add supplier",
                   "Adicionar fornecedor"),
                 "form «Nuevo proveedor»: name, email, phone, WhatsApp, terms, lead time, minimums",
                 who=_NOT_VIEWERS,
                 says=_says("crear un proveedor; agregar proveedor nuevo", "add a supplier",
                            "cadastrar fornecedor"), opens=True),
            Task(L("suppliers.row_edit", "Editar", "Edit", "Editar"),
                 "on a supplier row: same form, to change lead time, contact or minimums",
                 who=_NOT_VIEWERS, says=_says("cambiar el tiempo de entrega del proveedor"),
                 opens=True),
            Task(L("bulk.suppliers.open_button", "Importar proveedores", "Import suppliers",
                   "Importar fornecedores"),
                 "import suppliers from CSV/Excel", who=_NOT_VIEWERS, minor=True, opens=True),
            Task(L("suppliers.scorecard_link", "Scorecard", "Scorecard", "Scorecard"),
                 "real lead time, on-time and fill rate per supplier",
                 says=_says("qué proveedor cumple a tiempo", "supplier scorecard"), minor=True)),
           says=_says("proveedores", "suppliers", "fornecedores")),
    Screen("/pronosticos", L("nav.skus", "Pronósticos", "Forecasts", "Previsões"),
           "each product's forecast chart, model and error, for the run chosen in "
           "«Actualización:».",
           (Task(L("reforecast.action", "Actualizar con las ventas nuevas",
                   "Update with the new sales", "Atualizar com as vendas novas"),
                 "new forecast with newer sales, same models (only when newer sales exist)",
                 who=_NOT_VIEWERS, says=_says("actualizar el pronóstico", "refresh the forecast")),
            Task(L("spike.add", "Excluir un periodo", "Exclude a period", "Excluir um período"),
                 "exclude an outlier period: from, to, reason", who=_NOT_VIEWERS,
                 says=_says("excluir un pico de ventas", "exclude a spike"),
                 minor=True, opens=True),
            Task(L("skus.btn_export", "Exportar", "Export", "Exportar"),
                 "chart as CSV, PNG, PDF or Excel", minor=True, opens=True)),
           says=_says("ver el pronóstico de un producto", "a product's forecast",
                      "previsão de um produto")),
    Screen("/asistente", L("nav.analyst", "Asistente IA", "AI Assistant", "Assistente IA"),
           "chat with the AI about this account's products, orders and suppliers.",
           (Task(L("analyst.new_chat", "Nueva conversación", "New Chat", "Nova conversa"),
                 "empty chat"),),
           says=_says("preguntarle a la IA; abrir el asistente", "ask the AI",
                      "perguntar à IA")),
    Screen("/configuracion", L("nav.config", "Configuración", "Settings", "Configurações"),
           "settings hub: one row per settings screen, and a search box to FIND a screen "
           "(never a place to type a request).",
           (Task(L("aiProvider.page_title", "Modelo de IA", "AI model", "Modelo de IA"),
                 "row: the company's own AI provider and key (OpenAI, Claude, Gemini)",
                 who="admin", says=_says("usar mi propia llave de OpenAI", "use my own AI key")),
            Task(L("inbound.title", "Ventas por correo", "Sales by e-mail", "Vendas por e-mail"),
                 "card: an address to forward sales files to", who="admin",
                 says=_says("mandar las ventas por correo", "email my sales file"))),
           says=_says("abrir la configuración", "settings", "configurações")),
    Screen("/configurar-inventario",
           L("nav.inventory_setup", "Configurar inventario", "Set up inventory",
             "Configurar estoque"),
           "first setup: import your system's stock file; fill stock, cost and lead time of the "
           "top products; stock-signal rules; service level per ABC class.",
           (Task(L("setupStock.import.pick", "Elegir archivo", "Choose file", "Escolher arquivo"),
                 "stock file (CSV/Excel) as your system exports it; map columns", who=_NOT_VIEWERS,
                 says=_says("importar el stock desde Excel", "import my stock file",
                            "importar estoque")),
            Task(L("inventory.thresholds_save", "Guardar reglas", "Save rules", "Salvar regras"),
                 "when a product turns PEDIR YA or SOBRESTOCK", who=_NOT_VIEWERS,
                 says=_says("cambiar las reglas del semáforo", "change the signal rules"))),
           says=_says("configurar el inventario inicial", "set up inventory")),
    Screen("/conteo-fisico", L("count.page_title", "Conteo físico", "Stock count",
                               "Contagem física"),
           "physical count with the phone: scan or type codes, then apply the differences.",
           (Task(L("count.start", "Empezar conteo", "Start counting", "Iniciar contagem"),
                 "pick warehouse/category, scan, {0}, then {1}",
                 then=(L("count.finish", "Terminar", "Finish", "Concluir"),
                       L("count.rv_apply_all", "Aplicar todas las diferencias",
                         "Apply all differences", "Aplicar todas as diferenças")),
                 who=_NOT_VIEWERS,
                 says=_says("hacer un conteo físico; contar la bodega", "do a stock take",
                            "fazer contagem de estoque")),),),
    Screen("/sincronizacion",
           L("nav.inventory_sync", "Sincronización de inventario", "Inventory sync",
             "Sincronização de estoque"),
           "stock kept in step with the customer's database or ERP (connect it first in Fuentes "
           "de datos), and SFTP/S3/URL folders feeding sales or stock.",
           (Task(L("isync.new", "Nueva sincronización", "New sync", "Nova sincronização"),
                 "wizard: database, table or query, columns, frequency", who=_NOT_VIEWERS,
                 says=_says("sincronizar el inventario con mi ERP", "sync stock from my database",
                            "sincronizar estoque"), opens=True),
            Task(L("filedrop.add", "Agregar carpeta", "Add a file drop", "Adicionar pasta"),
                 "SFTP, S3 or link folder: server, user, folder, sales or stock", who="admin",
                 says=_says("cargar ventas desde SFTP; conectar carpeta SFTP", "SFTP folder"),
                 opens=True),
            Task(L("isync.run_now", "Sincronizar ahora", "Sync now", "Sincronizar agora"),
                 "pull the stock now", who=_NOT_VIEWERS, minor=True)),),
    Screen("/escenarios", L("nav.scenarios", "Escenarios", "Scenarios", "Cenários"),
           "what-if simulation on a forecast run against the current plan; saved scenarios.",
           (Task(L("scenarios.add_rule", "Agregar regla", "Add rule", "Adicionar regra"),
                 "a rule: demand change, promotion, supplier delay or safety stock"),
            Task(L("scenarios.run", "Simular", "Simulate", "Simular"), "runs it")),
           says=_says("simular un escenario; qué pasa si vendo más", "run a what-if",
                      "simular um cenário")),
    Screen("/historial", L("nav.sessions", "Historial", "History", "Histórico"),
           "every forecast run: open, rename, archive, restore. Planning uses the newest "
           "completed run; there is no switch.",
           (Task(L("sessions.rename_action", "Renombrar", "Rename", "Renomear"), "on a run row",
                 who=_NOT_VIEWERS, minor=True, opens=True),
            Task(L("sessions.archive_action", "Archivar", "Archive", "Arquivar"),
                 "on a run row: hides it, never erased", who=_NOT_VIEWERS)),
           says=_says("historial de entrenamientos; pronósticos anteriores", "past forecast runs")),
    Screen("/precision", L("precision.page_title", "Pronóstico vs. realidad",
                           "Forecast vs. reality", "Previsão vs. realidade"),
           "a run's forecast graded against what sold (WAPE, bias, per product).",
           (Task(L("precision.backtest_run", "Hacer la prueba", "Run the back-test",
                   "Fazer o teste"),
                 "back-test: hide the last periods and grade", who=_NOT_VIEWERS,
                 says=_says("hacer una prueba histórica", "run a backtest")),
            Task(L("precision.tab_decisions", "Decisiones de compra", "Purchase decisions",
                   "Decisões de compra"),
                 "quality of past purchase decisions", query="tab=decisions")),
           says=_says("comparar el pronóstico con lo vendido; qué tan bueno fue el pronóstico",
                      "forecast accuracy", "precisão da previsão")),
    Screen("/plan-de-demanda", L("nav.demand_plan", "Plan de demanda", "Demand plan",
                                 "Plano de demanda"),
           "freeze the demand plan as a version and get it signed off (does not change orders).",
           (Task(L("demand_plan.save", "Guardar versión", "Save version", "Salvar versão"),
                 "name, periods, note", who=_NOT_VIEWERS),
            Task(L("demand_plan.submit", "Pasar a aprobación", "Submit for approval",
                   "Enviar para aprovação"), "on a draft version", who=_NOT_VIEWERS, minor=True)),
           says=_says("plan de demanda; congelar el plan", "demand plan")),
    Screen("/consenso", L("nav.consensus", "Consenso de demanda", "Demand consensus",
                          "Consenso de demanda"),
           "S&OP: sales, finance and operations adjust the forecast in %; an approver publishes "
           "one consensus that planning uses.",
           (Task(L("consensus.submit", "Enviar ajuste", "Submit adjustment", "Enviar ajuste"),
                 "product, function, dates, %, reason", who=_NOT_VIEWERS),
            Task(L("consensus.approve", "Aprobar y publicar", "Approve and publish",
                   "Aprovar e publicar"), "on a proposed version", who=_NOT_VIEWERS, minor=True)),
           says=_says("ajustar el pronóstico de ventas; consenso", "S&OP consensus")),
    Screen("/impacto", L("nav.roi", "Impacto", "Impact", "Impacto"),
           "read-only: orders generated, value managed, adoption, and a what-if of buying with "
           "StockAI.",
           says=_says("cuánto ahorramos; impacto", "my ROI; how much did I save",
                      "quanto economizei")),
    Screen("/mi-cuenta", L("nav.account", "Mi cuenta", "My account", "Minha conta"),
           "personal: name, password, two-step sign-in, WhatsApp number, language, theme; "
           "company: usage and limits, the plan and its payment (buy Pro or Max, manage the "
           "subscription), currency, time zone, planning period.",
           (Task(L("change_pw_btn", "Cambiar contraseña", "Change password", "Alterar senha"),
                 "new password, then a code sent by email",
                 says=_says("cambiar mi contraseña", "change my password", "alterar senha"),
                 opens=True),
            Task(L("mfa.enable", "Activar", "Turn on", "Ativar"),
                 "two-step verification (section Seguridad)",
                 says=_says("activar verificación en dos pasos", "turn on 2FA"), minor=True),
            Task(L("config.wa_send_code", "Enviar código", "Send code", "Enviar código"),
                 "link my WhatsApp number (code check)", says=_says("vincular mi WhatsApp")),
            Task(L("limits.section.cta", "Necesito más espacio", "I need more room",
                   "Preciso de mais espaço"),
                 "write-to-us dialog for more SKUs, users or limits",
                 says=_says("necesito más SKUs", "I need more room"), opens=True),
            # The plan's own card («Plan y pago», under Uso y límites). It was
            # also a /facturacion screen; that route is now only where a
            # checkout returns, never a place to send anyone (owner, 2026-11-13).
            Task(L("billing.manage.cta", "Administrar suscripción", "Manage subscription",
                   "Gerenciar assinatura"),
                 "in «Plan y pago»: change the payment method or cancel the renewal", who="admin",
                 says=_says("cancelar mi suscripción; actualizar mi tarjeta",
                            "manage my subscription")),
            Task(L("billing.method.card", "Tarjeta (Stripe)", "Card (Stripe)", "Cartão (Stripe)"),
                 "in «Plan y pago»: buy Pro or Max by card (also «PayPal»)", who="admin",
                 says=_says("cambiar de plan; pasar a Pro", "upgrade my plan",
                            "mudar de plano"))),
           says=_says("mi cuenta; mi perfil; qué plan tengo; cuánto me queda del plan; facturación",
                      "my account; my plan; billing", "minha conta; meu plano")),
    Screen("/usuarios", L("nav.users", "Usuarios", "Users", "Usuários"),
           "the company's people: invite, role, status; custom roles, SSO, IP allow-list.",
           (Task(L("users.create_user", "Crear usuario", "Create user", "Criar usuário"),
                 "invite: name, email, role (Administrador, Analista, Visor)",
                 says=_says("invitar a un usuario; agregar a alguien del equipo",
                            "invite a teammate", "convidar um usuário"), opens=True),
            Task(L("users.edit_title", "Editar", "Edit", "Editar"),
                 "on a person's row: change role or email",
                 says=_says("cambiar el rol de un usuario", "change a user's role"), opens=True),
            Task(L("users.change_status", "Cambiar estado", "Change status", "Alterar status"),
                 "on a person's row: active, inactive, suspended", minor=True, opens=True)),
           admin=True),
    Screen("/ventas", L("nav.data", "Mis ventas", "My sales", "Minhas vendas"),
           "load sales history (CSV/Excel) and train the forecast: the user drops or picks the "
           "file, confirms columns, it trains. Not for viewers.",
           (Task(L("qs.reuse_tab_existing", "Usar un archivo ya subido",
                   "Use a file you already uploaded", "Usar um arquivo já enviado"),
                 "train again with an uploaded file", who=_NOT_VIEWERS),
            Task(L("qs.clone_tab", "Repetir una carga anterior", "Repeat a previous upload",
                   "Repetir um envio anterior"),
                 "retrain with the same file and columns", who=_NOT_VIEWERS,
                 says=_says("entrenar otra vez; repetir el pronóstico", "retrain")),
            Task(L("qs.options_title", "Opciones", "Options", "Opções"),
                 "horizon, granularity, country", minor=True, opens=True)),
           says=_says("subir mis ventas; cargar el excel de ventas; entrenar el pronóstico",
                      "upload my sales; train the forecast", "enviar minhas vendas")),
    Screen("/archivos", L("data.page_title", "Fuentes de datos", "Data sources",
                          "Fontes de dados"),
           "sales files and database connections (PostgreSQL, MySQL/MariaDB, SQL Server, Oracle, "
           "MongoDB): add, test, query, keep sales in sync. Training is in Mis ventas.",
           (Task(L("data.new_data_source", "Nueva fuente de datos", "New Data Source",
                   "Nova fonte de dados"),
                 "panel with tabs {0} (CSV, Excel) and {1} (connection form, engine PostgreSQL by "
                 "default; host, port, database, user, password; then {2})",
                 then=(L("data.file_upload", "Subir archivo", "File Upload", "Enviar arquivo"),
                       L("data.sql_database", "Base de datos", "Database", "Banco de dados"),
                       L("data.btn_create_connection", "Crear conexión", "Create Connection",
                         "Criar conexão")),
                 who=_NOT_VIEWERS,
                 says=_says("conectar mi base de datos; conectarme a Postgres; conectar SQL Server",
                            "connect my database", "conectar banco de dados"),
                 opens=True, then_opens=(0, 1)),
            Task(L("data.tab_query_editor", "Editor de consultas", "Query Editor",
                   "Editor de consultas"),
                 "on a connected database: SQL; {0} keeps sales in sync from the saved query",
                 then=(L("salessync.start", "Conectar y cargar ventas", "Connect and load sales",
                         "Conectar e carregar vendas"),),
                 who=_NOT_VIEWERS,
                 says=_says("sincronizar las ventas desde mi base de datos", "sync my sales")),
            Task(L("data.btn_test_connection", "Probar conexión", "Test Connection",
                   "Testar conexão"),
                 "on a selected database source", who=_NOT_VIEWERS, minor=True),
            Task(L("data.tab_replace_file", "Actualizar archivo", "Update file",
                   "Atualizar arquivo"),
                 "on a file source: add this month's sales or replace the file",
                 who=_NOT_VIEWERS)),
           says=_says("mis archivos; fuentes de datos", "data sources", "fontes de dados")),
    Screen("/aprobaciones", L("nav.po_approval", "Aprobación de órdenes", "Order approval",
                              "Aprovação de pedidos"),
           "who approves purchase orders: approvers, value rules, cost centers, chains.",
           (Task(L("po_approval.rule_add_btn", "Agregar regla", "Add rule", "Adicionar regra"),
                 "value from which approval is needed; warehouse, supplier",
                 says=_says("configurar quién aprueba las órdenes", "set up order approvals")),
            Task(L("cc.chain_add", "Agregar una cadena", "Add a chain", "Adicionar uma cadeia"),
                 "approval levels by amount", minor=True, opens=True)),
           admin=True),
    Screen("/organizacion", L("nav.organization", "Organización", "Organization", "Organização"),
           "a holding and its subsidiaries: consolidated views, link codes, access.",
           (Task(L("org.link_create", "Crear código", "Create code", "Criar código"),
                 "a code a subsidiary uses to join", says=_says("unir una filial",
                                                                "link a subsidiary")),
            Task(L("org.join_btn", "Aceptar vínculo", "Accept link", "Aceitar vínculo"),
                 "join a holding with its code", minor=True)),),
    Screen("/reportes-programados",
           L("nav.scheduled_reports", "Reportes programados", "Scheduled reports",
             "Relatórios agendados"),
           "recurring management reports by email.",
           (Task(L("sr.new", "Nuevo reporte", "New report", "Novo relatório"),
                 "name, weekly/monthly, day, hour, sections, recipients", who=_NOT_VIEWERS,
                 says=_says("programar un reporte semanal por correo", "schedule a report",
                            "agendar relatório"), opens=True),),),
    Screen("/automatizacion", L("nav.automation", "Automatización", "Automation", "Automação"),
           "scheduled forecast retraining, API keys, webhooks.",
           (Task(L("settings.save_schedule", "Guardar programación", "Save schedule",
                   "Salvar programação"),
                 "tab «Tareas programadas»: run, frequency, hour",
                 says=_says("que el pronóstico se actualice solo", "retrain automatically")),
            Task(L("settings.tab_api_keys", "API Keys", "API Keys", "Chaves de API"),
                 "tab: {0} (name, read or read-write)",
                 then=(L("settings.generate_key", "Generar key", "Generate key", "Gerar chave"),),
                 says=_says("crear una llave de API", "create an API key", "criar chave de API"),
                 then_opens=(0,)),
            Task(L("settings.tab_webhooks", "Avisos automáticos", "Automatic notices",
                   "Avisos automáticos"),
                 "tab: {0}",
                 then=(L("settings.add_webhook", "Agregar webhook", "Add webhook",
                         "Adicionar webhook"),),
                 says=_says("agregar un webhook", "add a webhook"), minor=True, then_opens=(0,))),
           admin=True),
    Screen("/api", L("nav.api", "API", "API", "API"),
           "API reference and console with a pasted key, MCP setup; keys are created in "
           "Automatización.",
           (Task(L("apidocs.get_your_key", "Generar una clave", "Generate a key", "Gerar uma chave"),
                 "goes to Automatización"),),
           says=_says("documentación de la API; conectar por MCP", "API docs")),
    Screen("/instalacion", L("nav.installation", "Instalación", "Installation", "Instalação"),
           "this installation's services (operator) and the company's own channels.",
           (Task(L("", "Mis canales", "My channels", "Meus canais"),
                 "the company's own email sender, WhatsApp and SMS", who="admin",
                 says=_says("configurar el correo de envío", "set up our email sender")),),
           admin=True),
    Screen("/actividad", L("nav.activity", "Qué ha pasado", "What happened", "O que aconteceu"),
           "everything StockAI did for the account; admins: who did what.",
           (Task(L("audit.tab_audit", "Auditoría", "Audit trail", "Auditoria"),
                 "who did what and when; export CSV", who="admin",
                 says=_says("quién borró este proveedor", "audit trail")),),
           says=_says("qué ha pasado en la cuenta; historial de actividad", "recent activity",
                      "o que aconteceu")),
    Screen("/mensajes", L("nav.messages", "Mensajes", "Messages", "Mensagens"),
           "direct messages between teammates.",
           (Task(L("messages.search_people", "Buscar persona…", "Search for a person…",
                   "Buscar pessoa…"),
                 "type the colleague's name, then click it to write",
                 says=_says("mandarle un mensaje a un compañero", "message a teammate",
                            "enviar mensagem")),),),
)

BY_PATH: dict[str, Screen] = {s.path: s for s in SCREENS}


# ── Queries that open something ─────────────────────────────────────────────

def form_queries(path: str) -> frozenset[str]:
    """The exact queries (`new=1`) that open a task's form or section on
    `path` when the page loads. Only what `Task.query` declares."""
    screen = BY_PATH.get(path)
    if not screen:
        return frozenset()
    return frozenset(t.query for t in screen.tasks if t.query)


def screen_name(path: str, lang: str) -> str | None:
    screen = BY_PATH.get(path.split("?", 1)[0])
    return screen.name.get(lang) if screen else None


# ── Rendering ────────────────────────────────────────────────────────────────

# The resolver sees only what the user's screen shows: a button a viewer does
# not see is not in ELEMENTS, so who may press it is left to `guide()`.
_MAX_SAYS_RENDERED = 3


def _task_line(task: Task, path: str, lang: str) -> str:
    line = f"«{task.button.get(lang)}» → {task.describe(lang)}"
    if task.who == "admin":
        line += " [admin]"
    if task.query:
        line += f" (or navigate {path}?{task.query})"
    return line


def render_for_resolver(lang: str) -> str:
    """The APP MAP block of the resolver's system prompt, labels in `lang`."""
    lines = ["APP MAP (path «screen name» [admin]: what it is for. Tasks: «button» → what it "
             "opens. Users say: ...):"]
    for s in SCREENS:
        head = f"{s.path} «{s.name.get(lang)}»{' [admin]' if s.admin else ''}: {s.purpose}"
        tasks = [t for t in s.tasks if not t.minor]
        if tasks:
            head += " Tasks: " + "; ".join(_task_line(t, s.path, lang) for t in tasks) + "."
        # Minor tasks as labels only: without them the model answered "agregar
        # una bodega" with "that feature does not exist" (prod eval 2026-11-11).
        minor = [t for t in s.tasks if t.minor]
        if minor:
            head += " Also: " + ", ".join(f"«{t.button.get(lang)}»" for t in minor) + "."
        words = list(s.says.get(lang, ()))
        for t in tasks:
            words.extend(t.says.get(lang, ()))
        words = list(dict.fromkeys(words))[:_MAX_SAYS_RENDERED]
        if words:
            head += " Users say: " + ", ".join(words) + "."
        lines.append(head)
    return "\n".join(lines)


def overview() -> dict[str, str]:
    """{path: purpose} for every screen, in navItems order (English)."""
    return {s.path: s.purpose for s in SCREENS}


# ── Matching a topic to screens and tasks ────────────────────────────────────

_STOP = frozenset("""
a al algo como con cual de del donde el en es esta este esto hacer hago la las lo los me mi mis
muy necesito o para pero por puedo quiero se ser si su sus tengo tu un una unos unas y ya
ayuda ayudame ayudeme favor cosa cosas app aplicacion stockai pantalla
ver veo mira abre abrir abreme muestra muestrame llevame quisiera
an and are can could do does for from have how i in is it me my of on or the this to want
what where which with would you your please need help screen see show open take
as com da das do dos e em eu meu minha na no nos o os para por que quero preciso um uma voce
""".split())


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", str(text or "").lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def _tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", _fold(text)) if len(t) >= 3 and t not in _STOP]


def _same(a: str, b: str) -> bool:
    """One word, give or take its ending: "conectar" ~ "conexion" ~ "conecta",
    "proveedor" ~ "proveedores". Short words (sql, erp, api) must be equal."""
    if a == b:
        return True
    n = min(len(a), len(b), 5)
    if n >= 4 and a[:n] == b[:n]:
        return True
    # A first-person verb ("subo", "creo", "pago") against its infinitive
    # ("subir", "crear", "pagar"): the stem without the final "o".
    for x, y in ((a, b), (b, a)):
        if 4 <= len(x) <= 6 and x.endswith("o") and len(y) > len(x) - 1 \
                and y.startswith(x[:-1]):
            return True
    return False


@dataclass
class _Doc:
    screen: Screen
    task: Task | None
    strong: list[str]   # labels and what users say
    weak: list[str]     # descriptions
    # Its own phrases (screen: names and what users say; task: its button and
    # what users say), each as words: a request that holds a whole phrase is
    # about THIS, not about a screen that merely mentions the same words.
    phrases: list[list[str]] = field(default_factory=list)


def _docs() -> list[_Doc]:
    out = []
    for s in SCREENS:
        names = [s.name.get(lang) for lang in LANGS]
        says = [p for lang in LANGS for p in s.says.get(lang, ())]
        out.append(_Doc(s, None, _tokens(" ".join(names + says)), _tokens(s.purpose),
                        [_tokens(p) for p in names + says]))
        for t in s.tasks:
            buttons = [t.button.get(lang) for lang in LANGS]
            # What the button opens is weak evidence: «Conteo físico» inside
            # Inventario's menu is a way to the stock-count screen, not it.
            inner = [x.get(lang) for x in t.then for lang in LANGS]
            tsays = [p for lang in LANGS for p in t.says.get(lang, ())]
            out.append(_Doc(s, t, _tokens(" ".join(buttons + tsays + names)),
                            _tokens(" ".join([t.does, s.purpose] + inner)),
                            [_tokens(p) for p in buttons + tsays]))
    return out


_DOCS: list[_Doc] | None = None


def _score(query: list[str], doc: _Doc, idf: dict[str, float]) -> float:
    total = 0.0
    for q in query:
        if any(_same(q, w) for w in doc.strong):
            total += 2.0 * idf.get(q, 1.0)
        elif any(_same(q, w) for w in doc.weak):
            total += 1.0 * idf.get(q, 1.0)
    for phrase in doc.phrases:
        if len(phrase) >= 2 and all(any(_same(w, q) for q in query) for w in phrase):
            total += 1.5 * len(phrase)
    return total


def words(text: str) -> list[str]:
    """The content words of `text`, as the map matches them."""
    return list(dict.fromkeys(_tokens(text)))


def overlaps(query: list[str], label: str) -> bool:
    """True when a word of `label` is one of `query`'s, give or take its ending."""
    return any(_same(q, w) for w in _tokens(label) for q in query)


def best_task(topic: str, path: str) -> Task | None:
    """The task on screen `path` that `topic` asks for, or None when no task
    there matches it. Used by the voice resolver to finish a plan the model
    left half done (`voice/plan.task_rest`)."""
    global _DOCS
    if _DOCS is None:
        _DOCS = _docs()
    query = words(topic)
    if not query:
        return None
    docs = [d for d in _DOCS if d.task is not None and d.screen.path == path]
    if not docs:
        return None
    n = len(_DOCS)
    idf = {q: 1.0 + math.log(n / (1 + sum(1 for d in _DOCS if any(_same(q, w) for w in d.strong + d.weak))))
           for q in query}
    scored = sorted(((_score(query, d, idf), i, d) for i, d in enumerate(docs)),
                    key=lambda x: (-x[0], x[1]))
    # Only a task the request names by its OWN words (its button, what users
    # say for it) — not by the screen's name: "abre inventario" is a
    # navigation, and must never grow a click on Inventario's first button.
    screen = docs[0].screen
    screen_words = set(_tokens(" ".join([screen.name.get(lg) for lg in LANGS]
                                        + [p for lg in LANGS for p in screen.says.get(lg, ())])))
    asked = [q for q in query if not any(_same(q, w) for w in screen_words)]
    for score, _i, d in scored:
        if score <= 0:
            break
        t = d.task
        own = _tokens(" ".join([t.button.get(lg) for lg in LANGS]
                               + [p for lg in LANGS for p in t.says.get(lg, ())]))
        if any(_same(q, w) for q in asked for w in own):
            return t
    return None


def guide(topic: str, lang: str | None = None, role: str = "viewer", limit: int = 3) -> list[dict]:
    """The screens (best first) where `topic` is done, each with its best
    matching tasks: {path, screen, purpose, admin_only, tasks:[{button, does,
    who}]}. Labels in `lang` (all three when None). Never includes a task's
    query: an answer points at a place; the person presses the button."""
    global _DOCS
    if _DOCS is None:
        _DOCS = _docs()
    query = list(dict.fromkeys(_tokens(topic)))
    if not query:
        return []
    n = len(_DOCS)
    idf = {q: 1.0 + math.log(n / (1 + sum(1 for d in _DOCS if any(_same(q, w) for w in d.strong + d.weak))))
           for q in query}
    scored = [(_score(query, d, idf), i, d) for i, d in enumerate(_DOCS)]
    scored = [x for x in scored if x[0] > 0]
    if not scored:
        return []
    best = max(x[0] for x in scored)
    # Weak hits (one generic word) are noise next to a strong match.
    scored = [x for x in scored if x[0] >= best * 0.5]
    scored.sort(key=lambda x: (-x[0], x[1]))

    def label(lbl: Label) -> str | dict:
        return lbl.get(lang) if lang in LANGS else {k: lbl.get(k) for k in LANGS}

    results: dict[str, dict] = {}
    for score, _i, d in scored:
        s = d.screen
        entry = results.get(s.path)
        if entry is None:
            if len(results) >= limit:
                continue
            entry = results[s.path] = {
                "path": s.path, "screen": label(s.name), "purpose": s.purpose,
                "admin_only": s.admin, "tasks": [],
            }
            if s.admin and role != "admin":
                entry["note"] = "Only an administrator of the company can open this screen."
        if d.task is not None and len(entry["tasks"]) < 3:
            t = d.task
            lng = lang if lang in LANGS else "es"
            entry["tasks"].append({
                "button": label(t.button),
                "does": t.describe(lng),
                "who": {"admin": "administrators only", "editor": "analysts and administrators "
                        "(a viewer does not see it)"}.get(t.who, "anyone who can open the screen"),
            })
    return list(results.values())
