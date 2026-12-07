"""
CLAUDE.md, Language: backend logic never holds a Spanish string.

What the user reads is either English (the frontend renders `errors.<code>` /
its own catalogue entry from the code and params the API ships) or, for the
channels the frontend never sees — email, WhatsApp, PDF, a downloaded CSV — a
Spanish value pulled from `backend/notifications/locale.py`, keyed in English.

The rule kept being broken in the same quiet way: a sentence composed in Spanish
inside a service, returned as a plain string, and printed verbatim. Measured on
screen with the UI set to English, before this guard existed:

  · "/hoy" printed whole Spanish paragraphs under the heading "Suggested action:"
  · "/inventario" listed excluded products with a Spanish explanation
  · "/proveedores/scorecard" said "Acme está tardando 12 días, no 7"

None of those raised anything. This test is the thing that fails instead.

Deliberately narrow, so it stays a signal rather than noise:
  · only STRING CONSTANTS in the AST — comments and docstrings are prose about
    the code, and domain words like "semáforo" belong in them;
  · only Spanish-specific characters plus a short list of unambiguous words. A
    Spanish sentence with no accent and none of those words gets through, which
    is fine: this is a regression guard, not a proof.
"""

import ast
import pathlib

import pytest

_BACKEND = pathlib.Path(__file__).resolve().parent.parent

_SPANISH_CHARS = set("áéíóúÁÉÍÓÚñÑ¿¡")

# Words that are Spanish and cannot plausibly be an English identifier, a column
# name or a code. Kept short on purpose.
_SPANISH_WORDS = {
    "pedido", "pedidos", "pedir", "proveedor", "proveedores", "unidades",
    "inventario", "sobrestock", "quiebre", "quiebres", "cobertura", "bodega",
    "existencias", "recepcion", "orden", "ordenes", "reabastecer",
    # Added after the first version of this guard passed while
    # `transfer_service.close_transfer` was still writing "Faltante al cerrar
    # transferencia ..." into a shrinkage note the UI renders. Accent-free
    # Spanish is the blind spot of a character-based check, so the word list is
    # what has to carry it.
    "faltante", "faltantes", "transferencia", "transferencias", "traslado",
    "traslados", "cerrar", "sucursal", "tienda", "compra", "compras", "venta",
    "ventas", "cantidad", "stock actual", "costo", "precio", "fecha", "señal",
}

# Values, not copy: the semáforo's signals are persisted on stock rows and in PO
# history, and renaming them is a data migration (CLAUDE.md lists them as
# deliberately Spanish). A literal made only of these is not a finding — and
# neither is an English sentence that names them, which is how the query
# parameter's own description reads.
_PERSISTED_VOCABULARY = {
    "pedir_ya", "pedir_pronto", "ok", "sobrestock", "sin_datos", "principal",
}

# Files whose Spanish is the product, not a leak.
_ALLOWED = {
    # App routes the assistant deep-links to: routes are deliberately Spanish
    # (CLAUDE.md, "Language"), and these are paths, not copy.
    "assistant/channels.py",
    # THE catalogue. Every Spanish string for a backend-only channel lives here.
    "notifications/locale.py",
    # LatAm commercial calendar: event names and descriptions are reference DATA
    # the user picks from, and their keys are matched against real user records.
    "inventory/calendar_catalog.py",
    # Demo/seed rows: fake customer data in the language of the market. Product
    # and supplier names are what a LatAm distributor's catalogue looks like.
    "scripts/seed_demo.py",
    "api/v1/demo.py",
    # Same category, one step further: these three BUILD Spanish documents
    # rather than returning Spanish from a code path. Two are PDFs whose text
    # lives outside the backend — the end-user manual (docs/manual/) and the
    # technical manual (docs/tech/) — and the third is the conversation a demo
    # tenant shows on screen. What is left in the builders themselves is the
    # cover and the section headings of the Spanish edition. Their Spanish is
    # the artifact, and there is no English-plus-i18n form for a document whose
    # whole point is to be read in Spanish. `scripts/gen_config_docs.py`
    # deliberately did NOT join them: the deployment reference it writes is for
    # whoever operates the install, so it is English, like the `.env.example`
    # it is generated beside.
    "scripts/build_manual.py",
    "scripts/build_tech_manual.py",
    "scripts/seed_demo_screens.py",
    # Header aliases matched against the columns of real uploaded files
    # ("fecha", "ventas", "proveedor"). These read user input; they are not copy.
    "utils/stock_import.py",
    # Same category for the suppliers / purchase-order importers: header aliases
    # ("proveedor", "orden de compra") read from uploaded files, plus the
    # example rows of the downloadable templates (a LatAm distributor's data).
    "inventory/bulk_import.py",
    # Same category for inventory sync's mapping assistant: column and table
    # names of real customer databases ("existencia", "bodega", "costo") it
    # matches to propose a mapping. They read the customer's schema; not copy.
    "inventory_sync/suggest.py",
    # Same category, three more readers of user data: the header names that
    # identify the date / product / store of a sales file when no confirmed
    # mapping exists (sales_merge), the table and column names of a customer's
    # database the sales assistant scores to propose a query (sales_suggest),
    # and the stock-file header aliases of the table-file sync (tablefile).
    "dataframes/sales_merge.py",
    "datasources/sales_suggest.py",
    "inventory_sync/tablefile.py",
    # Dev script that fills docs examples: its CSV headers are user-data aliases.
    "scripts/capture_api_examples.py",
    "datasources/service.py",
    # Same category: the words people type when asking the assistant about
    # suppliers, orders or overstock, matched against the user's message to
    # rank the account context. Never shown to anyone.
    "assistant/vocabulary.py",
    # The voice resolver prompt quotes the deictic words a user SAYS ("ahí",
    # "eso", "lá") so the model can resolve follow-ups: user vocabulary, not copy.
    "voice/prompt.py",
    # Spoken interrogatives it recognises and the press verbs ("pulsa", "toque
    # em") the client's step splitter reads back: vocabulary, not copy.
    "voice/plan.py",
    # The app map: the labels each screen SHOWS in es / en / pt (what the model
    # matches against the names of the elements on screen, checked against
    # translations.ts by test_voice_appmap.py) and the words users SAY for each
    # task. Values read from the UI and from user input, not copy.
    "assistant/app_map.py",
    # The voice evaluation's utterances: what users say, in their languages.
    "scripts/voice_eval.py",
    # The spoken-answer evaluation: questions users ask in their languages, and
    # the refusal phrases a model writes in them ("no puedo", "revisa la
    # pantalla") that the grader looks for. Fixtures and model-output
    # vocabulary, never shown to a user.
    "scripts/voice_ask_eval.py",
    # The figure checker reads the scale words an answer is WRITTEN with
    # ("17 mil", "2 millones", "1 millón") to compare the figure at the value
    # it says. Model-output vocabulary it parses, never shown to anyone.
    "assistant/grounding.py",
    "dataframes/canonical.py",
    # More readers of user data, same category: header aliases of the pricing,
    # competitor-price and quality uploads ("precio", "tienda", "fecha"), the
    # units plants write into a quantity header ("kg_entrada", "unidades"), the
    # values of a promotion flag that mean "not promoted" ("sin promoción"),
    # and the element/attribute names the Mexican and Brazilian electronic
    # invoice schemas define ("Cantidad", "Fecha", "compra"). Read, never shown.
    "dataframes/pricing_data.py",
    "dataframes/promo_history.py",
    "dataframes/quality.py",
    "modules/pricing/ledger.py",
    "inventory/einvoice_parse.py",
    # Canonical COLUMN names, not copy: this module writes a CSV that StockAI's own
    # detector reads back, and the quick-start config names the columns in it.
    # Renaming them would break the round trip, not translate anything.
    "sessions/defaults.py",
    # Legacy Spanish DB column names being renamed forward by the migration.
    "db/migrations.py",
}


def _relevant_modules():
    for path in _BACKEND.rglob("*.py"):
        rel = path.relative_to(_BACKEND)
        if any(p.startswith(".") or p == "__pycache__" for p in rel.parts):
            continue
        if rel.parts[0] == "tests" or rel.as_posix() in _ALLOWED:
            continue
        yield rel, path


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """id() of every string Constant that is a docstring, so prose is skipped."""
    out = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef,
                                 ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if (body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)):
            out.add(id(body[0].value))
    return out


def _spanish_literals(path: pathlib.Path) -> list[tuple[int, str]]:
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    skip = _docstring_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if id(node) in skip:
            continue
        text = node.value
        words = {w.strip(".,:;!?()").lower() for w in text.split()}
        flagged = (set(text) & _SPANISH_CHARS) or (words & _SPANISH_WORDS)
        if flagged and not (words - _PERSISTED_VOCABULARY):
            continue          # the literal is only persisted signal values
        if words & _SPANISH_WORDS and not (words & _SPANISH_WORDS) - _PERSISTED_VOCABULARY:
            continue          # ...or an English sentence that merely names them
        if flagged:
            found.append((node.lineno, text[:90]))
    return found


def test_the_audit_actually_reads_the_modules_it_claims_to():
    """A check that walks nothing prints OK forever. Pin the files that carried
    the defects this guard exists for."""
    scanned = {rel.as_posix() for rel, _ in _relevant_modules()}
    for expected in ("ai/narrative_service.py", "inventory/service.py",
                     "inventory/supplier_health_service.py", "whatsapp/tools.py",
                     "workers/runner.py", "api/v1/inventory.py"):
        assert expected in scanned, f"the audit never opened {expected}"
    assert len(scanned) > 50, f"only {len(scanned)} modules scanned"


def test_no_spanish_string_literal_in_backend_logic():
    offenders = []
    for rel, path in _relevant_modules():
        for lineno, text in _spanish_literals(path):
            offenders.append(f"{rel.as_posix()}:{lineno}  {text!r}")
    assert not offenders, (
        "Spanish string literal in backend logic. What the user reads must be "
        "English + a code the frontend renders, or a key in "
        "backend/notifications/locale.py for email/WhatsApp/PDF/CSV:\n  "
        + "\n  ".join(offenders)
    )


def test_the_catalogue_renders_every_key_it_declares():
    """A template whose params do not match its call site fails at send time, on
    a channel nobody is watching. Rendering each key with a permissive mapping
    proves the placeholders at least parse."""
    from backend.notifications import locale

    class _Any(dict):
        def __missing__(self, key):  # noqa: D105
            return "x"

    broken = []
    for key, template in locale._ES.items():
        try:
            template.format_map(_Any())
        except (IndexError, KeyError, ValueError) as e:
            broken.append(f"{key}: {e}")
    assert not broken, "unrenderable catalogue templates:\n  " + "\n  ".join(broken)


@pytest.mark.parametrize("key", [
    "wa_help", "wa_apology", "inventory_pdf_title", "po_pdf_heading",
    "inventory_csv_col_sku", "unit_day_one",
])
def test_the_keys_this_sweep_introduced_exist(key):
    """Named explicitly: a rename that drops one of these makes `render_es` raise
    KeyError inside a PDF build or a WhatsApp reply."""
    from backend.notifications.locale import _ES
    assert key in _ES
