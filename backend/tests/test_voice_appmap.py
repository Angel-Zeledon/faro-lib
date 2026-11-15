"""The app map (`backend/assistant/app_map.py`): what every screen is for and
which button starts each task — and the three places that read it.

Owner, 2026-11-11: "Ayúdeme para conectarme a una base de datos" was planned as
"go to Configuración and type the request into its search box", and "Quiero que
te conectes a una base de datos Postgres" was answered as a question with no
link. The model knew the screens' names and nothing else.

* **No drift from the frontend.** Every navItems screen has an entry, in order,
  and nothing else does; every label with a key is that key's es / en / pt text
  in translations.ts; a literal label is in the page source; every query that
  opens a form is one its page reads. Parsed here, so the map cannot quietly
  name a button the app no longer shows.
* **The resolver** gets the map in its system prompt (labels in the request's
  language) and the rules that make "quiero que…" an action, a rest that names
  the button, and no request typed into a search box. Its validation accepts a
  navigate to a query the map declares — only that query, only on a screen the
  request offered, never on the screen the user is already on.
* **The assistant** answers how / where questions with `get_app_guide`, and the
  answer's link is the screen where the task is done — never the query that
  opens its form.

The model is always scripted.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from backend.assistant import app_map, links, tools
from backend.voice import plan as voice_plan
from backend.voice.prompt import SYSTEM_PROMPT, system_prompt
from backend.voice.schema import VoiceResolveRequest

FRONTEND = Path(__file__).resolve().parents[2] / "Frontend" / "src"
URL = "/api/v1/voice/resolve"


# ── Parsing the frontend ─────────────────────────────────────────────────────

def _nav_screens() -> list[dict]:
    src = (FRONTEND / "components" / "layout" / "navItems.ts").read_text(encoding="utf-8")
    settings = re.search(r"SETTINGS_HREF\s*=\s*'([^']+)'", src).group(1)
    body = src[src.index("export const SCREENS"):]
    body = body[:body.index("\n]\n")]
    out = []
    for entry in re.findall(r"\{\s*href:[^\n]*\}", body):
        href = re.search(r"href:\s*(?:'([^']+)'|(SETTINGS_HREF))", entry)
        out.append({"href": href.group(1) or settings,
                    "label_key": re.search(r"labelKey:\s*'([^']+)'", entry).group(1),
                    "admin_only": "adminOnly: true" in entry})
    return out


_STRING = r"""'((?:[^'\\]|\\.)*)'|"((?:[^"\\]|\\.)*)"|`((?:[^`\\]|\\.)*)`"""


def _catalogue() -> dict[str, dict[str, str]]:
    """{lang: {key: value}} for es / en / pt of translations.ts."""
    src = (FRONTEND / "i18n" / "translations.ts").read_text(encoding="utf-8")
    starts = sorted((m.start(), m.group(1)) for m in re.finditer(r"^  (es|en|pt): \{", src, re.M))
    out = {}
    for i, (begin, lang) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(src)
        block = src[begin:end]
        entries = {}
        for m in re.finditer(r"^\s*(?:'([^']+)'|\"([^\"]+)\"|([\w.]+))\s*:\s*(?:" + _STRING + r")",
                             block, re.M):
            key = m.group(1) or m.group(2) or m.group(3)
            raw = next(g for g in (m.group(4), m.group(5), m.group(6)) if g is not None)
            entries.setdefault(key, re.sub(r"\\(.)", r"\1", raw))
        out[lang] = entries
    assert set(out) == {"es", "en", "pt"}
    return out


CATALOGUE = _catalogue()


def _labels():
    """(where, label) for every label the map cites."""
    for s in app_map.SCREENS:
        yield f"{s.path} name", s.name
        for t in s.tasks:
            yield f"{s.path} «{t.button.es}»", t.button
            for x in t.then:
                yield f"{s.path} «{t.button.es}» then «{x.es}»", x


def _page_sources(path: str) -> str:
    """Every source file under the route, and the components they import."""
    route = FRONTEND / "app" / path.strip("/")
    texts = [p.read_text(encoding="utf-8") for p in route.rglob("*.tsx")]
    return "\n".join(texts)


_ALL_SOURCES: str | None = None


def _all_sources() -> str:
    global _ALL_SOURCES
    if _ALL_SOURCES is None:
        # Pages and components, and the catalogues outside translations.ts
        # (the installation screen's copy lives in i18n/serviceConfig*.ts).
        files = [p for d in ("app", "components") for p in (FRONTEND / d).rglob("*.tsx")]
        files += [p for p in (FRONTEND / "i18n").glob("*.ts") if p.name != "translations.ts"]
        _ALL_SOURCES = "\n".join(p.read_text(encoding="utf-8") for p in files)
    return _ALL_SOURCES


# ── No drift ─────────────────────────────────────────────────────────────────

class TestNoDriftFromTheFrontend:

    def test_the_parsers_read_the_files(self):
        assert len(_nav_screens()) >= 25
        assert all(len(CATALOGUE[lang]) > 3000 for lang in ("es", "en", "pt"))
        assert CATALOGUE["es"]["data.new_data_source"] == "Nueva fuente de datos"

    def test_every_navitems_screen_has_an_entry_in_order_and_nothing_else_does(self):
        assert tuple(s.path for s in app_map.SCREENS) == tuple(s["href"] for s in _nav_screens())
        assert tuple(s.path for s in app_map.SCREENS) == links.APP_SCREENS

    def test_admin_only_matches_navitems(self):
        assert {s.path for s in app_map.SCREENS if s.admin} == \
            {s["href"] for s in _nav_screens() if s["admin_only"]}

    def test_each_screen_is_named_by_its_navitems_label(self):
        by_href = {s["href"]: s["label_key"] for s in _nav_screens()}
        for s in app_map.SCREENS:
            assert s.name.key == by_href[s.path], s.path

    @pytest.mark.parametrize("where,label", list(_labels()), ids=lambda x: str(x)[:60])
    def test_every_label_is_what_the_app_shows(self, where, label):
        if label.key:
            for lang in ("es", "en", "pt"):
                got = CATALOGUE[lang].get(label.key)
                assert got is not None, f"{where}: {label.key} has no {lang} text"
                assert got == label.get(lang), f"{where} [{lang}]: map says {label.get(lang)!r}, app shows {got!r}"
        else:
            for lang in ("es", "en", "pt"):
                assert f"'{label.get(lang)}'" in _all_sources(), \
                    f"{where}: literal {label.get(lang)!r} is in no page source"

    @pytest.mark.parametrize("path,query", [(s.path, t.query) for s in app_map.SCREENS
                                            for t in s.tasks if t.query])
    def test_every_form_query_is_one_its_page_reads(self, path, query):
        key, _, value = query.partition("=")
        src = _page_sources(path)
        assert re.search(r"\.get\(\s*['\"]" + re.escape(key) + r"['\"]\s*\)", src), \
            f"{path} does not read ?{key}= — navigating there would open nothing"
        assert f"'{value}'" in src or f'"{value}"' in src, f"{path} never compares ?{key}= to {value!r}"

    def test_there_are_form_queries_and_none_is_a_return_marker(self):
        queries = {(s.path, t.query) for s in app_map.SCREENS for t in s.tasks if t.query}
        assert ("/pedidos", "new=1") in queries
        # Where a payment provider sends the buyer back is not a form to open
        # (and since 2026-11-13 not a screen of the map at all).
        assert not any(p == "/facturacion" for p, _ in queries)
        assert not any("checkout" in q for _, q in queries)

    @pytest.mark.parametrize("lang", ["es", "en", "pt"])
    def test_the_rendered_map_is_compact(self, lang):
        text = app_map.render_for_resolver(lang)
        # ~4 characters a token for this mix of English and labels: <= ~2.5k tokens.
        assert len(text) <= 11_000, len(text)
        for s in app_map.SCREENS:
            assert f"\n{s.path} «{s.name.get(lang)}»" in text

    def test_every_screen_says_what_it_is_for_and_how_users_ask(self):
        for s in app_map.SCREENS:
            assert len(s.purpose) >= 20, s.path
            asked = {lang for lang in ("es", "en", "pt") if s.says.get(lang)
                     or any(t.says.get(lang) for t in s.tasks)}
            assert asked >= {"es", "en"}, f"{s.path} has no user phrasings in {set('es en') - asked}"


# ── Openers: the buttons voice presses without asking ───────────────────────
#
# Owner, 2026-11-11: "Conéctate a una base de datos" planned /archivos →
# «Nueva fuente de datos» → «Base de datos», and voice asked "Voy a: …" before
# each click, though neither changes anything. The executor now presses at
# once a button that DECLARES it only opens something (`data-voice-opens`,
# `aria-haspopup`, or a disclosure: `aria-expanded`, <summary>); every other
# click still asks. The map says which buttons those are (`Task.opens`,
# `Task.then_opens`), and this holds the pages to it in both directions:
# every rendering of an opener's label is marked, and no rendering of any
# other label is — a marked save button would run without a yes.

_IMPORT = re.compile(r"""\bfrom\s+['"]((?:@/|\.{1,2}/)[^'"]+)['"]""")
_TAG = re.compile(r"(?<![\w$.])<(/?)([A-Za-z][\w.]*)")
_CLICKABLE_TAGS = {"button", "a", "summary", "Link"}
# Components that render the attribute themselves (checked below).
_SELF_DECLARED = {"MenuButton": ("components/ui/MenuButton.tsx", 'aria-haspopup="menu"')}
# An opener whose label is also on the submit button of the form it opens.
# That submit writes: it must stay unmarked, and it must be there (otherwise
# the exception has outlived its reason).
_SUBMIT_SHARES_LABEL = {
    ("app/usuarios/page.tsx", "users.create_user"),
    ("app/usuarios/UsersMobile.tsx", "users.create_user"),
}


def _strip_comments(src: str) -> str:
    """Comments blanked out, offsets kept. A comment starts after whitespace or
    `{` (JSX), never inside "https://" or "*/*"."""
    blank = lambda m: m.group(1) + re.sub(r"[^\n]", " ", m.group(0)[len(m.group(1)):])  # noqa: E731
    src = re.sub(r"(^|[\s{(])/\*.*?\*/", blank, src, flags=re.S | re.M)
    return re.sub(r"(^|\s)//[^\n]*", blank, src, flags=re.M)


def _tag_end(src: str, i: int) -> int:
    """Index of the '>' that ends the opening tag starting at `i`."""
    depth, quote = 0, None
    while i < len(src):
        c = src[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "'\"`":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == ">" and depth == 0:
            return i
        i += 1
    raise AssertionError("unterminated JSX tag")


class _Jsx:
    """Elements of one source file: (name, start, open_end, end)."""

    def __init__(self, rel: str, src: str):
        self.rel, self.src = rel, _strip_comments(src)
        self.elements: list[tuple[str, int, int, int]] = []
        stack: list[tuple[str, int, int]] = []
        for m in _TAG.finditer(self.src):
            name = m.group(2)
            if m.group(1):  # closing tag
                names = [s[0] for s in stack]
                if name in names:
                    while stack:
                        n, start, open_end = stack.pop()
                        self.elements.append((n, start, open_end, m.end()))
                        if n == name:
                            break
                continue
            end = _tag_end(self.src, m.end())
            if self.src[end - 1] == "/":
                self.elements.append((name, m.start(), end, end))
            else:
                stack.append((name, m.start(), end))

    def occurrences(self, key: str) -> list[int]:
        out = [m.start() for m in re.finditer(r"['\"]" + re.escape(key) + r"['\"]", self.src)]
        for m in re.finditer(r"\bt\(\s*`([^`]*\$\{[^`]*)`", self.src):
            pattern = "".join(r"[\w-]+" if part.startswith("${") else re.escape(part)
                              for part in re.split(r"(\$\{[^}]*\})", m.group(1)))
            if re.fullmatch(pattern, key):
                out.append(m.start(1))
        return out

    def _object_around(self, p: int) -> str:
        depth, a = 0, p
        while a > 0:
            a -= 1
            if self.src[a] == "}":
                depth += 1
            elif self.src[a] == "{":
                if depth == 0:
                    break
                depth -= 1
        depth, b = 0, p
        while b < len(self.src):
            if self.src[b] == "{":
                depth += 1
            elif self.src[b] == "}":
                if depth == 0:
                    break
                depth -= 1
            b += 1
        return self.src[a:b + 1]

    def rendering(self, p: int) -> tuple[str, str] | None:
        """What renders the label at `p` as something to press: ("item", the
        object literal) for a menu item / action with a handler, ("tag", the
        clickable element's opening tag), or None when it is not pressed
        (a heading, a tab definition, a sheet title, a plain variable)."""
        before = self.src[max(0, p - 80):p]
        if re.search(r"\blabel(?:Key)?:\s*(?:t\(\s*)?$", before):
            obj = self._object_around(p)
            return ("item", obj) if re.search(r"\bon(?:Select|Click)\s*:", obj) else None
        around = sorted((e for e in self.elements if e[1] <= p < e[3]), key=lambda e: -e[1])
        if not around:
            return None
        name, start, open_end, _ = around[0]
        if p <= open_end:  # a prop of this very element (aria-label, title, label)
            candidates = [around[0]]
        else:
            candidates = around
        for name, start, open_end, _ in candidates:
            tag = self.src[start:open_end + 1]
            if name in _CLICKABLE_TAGS or name.endswith("Button") \
                    or re.search(r"""\brole=["'](?:button|menuitem|tab)["']""", tag):
                return ("tag", tag)
        return None


_JSX_CACHE: dict[Path, _Jsx] = {}


def _jsx(path: Path) -> _Jsx:
    if path not in _JSX_CACHE:
        _JSX_CACHE[path] = _Jsx(path.relative_to(FRONTEND).as_posix(), path.read_text(encoding="utf-8"))
    return _JSX_CACHE[path]


def _resolve(spec: str, importer: Path) -> Path | None:
    base = FRONTEND / spec[2:] if spec.startswith("@/") else (importer.parent / spec)
    for cand in (Path(f"{base}.tsx"), base / "index.tsx"):
        cand = cand.resolve()
        if cand.is_file() and cand.parts[-2:-1] != ("i18n",):
            return cand
    return None


def _screen_files(path: str) -> list[Path]:
    """The route's .tsx files and every .tsx component they import, transitively."""
    todo = sorted((FRONTEND / "app" / path.strip("/")).rglob("*.tsx"))
    seen: set[Path] = set()
    while todo:
        f = todo.pop().resolve()
        if f in seen:
            continue
        seen.add(f)
        for m in _IMPORT.finditer(f.read_text(encoding="utf-8")):
            dep = _resolve(m.group(1), f)
            if dep and dep not in seen:
                todo.append(dep)
    return sorted(seen)


def _renderings(path: str, key: str) -> list[tuple[str, str, str]]:
    """(file, kind, text) for every pressable rendering of `key` on a screen."""
    out = []
    for f in _screen_files(path):
        doc = _jsx(f)
        for p in doc.occurrences(key):
            r = doc.rendering(p)
            if r:
                out.append((doc.rel, *r))
    return out


def _marked(kind: str, text: str) -> bool:
    """Would the executor press it without asking?"""
    if kind == "item":
        return bool(re.search(r"\bopens:\s*true\b", text))
    name = re.match(r"<([\w.]+)", text).group(1)
    return (name == "summary" or name in _SELF_DECLARED
            or bool(re.search(r"\b(data-voice-opens|aria-haspopup=|aria-expanded=)", text)))


def _classified() -> list[tuple[str, str, bool]]:
    """(screen path, label key, opens) for every keyed button and then-control."""
    out = []
    for s in app_map.SCREENS:
        for t in s.tasks:
            out.append((s.path, t.button.key, t.opens))
            out += [(s.path, x.key, i in t.then_opens) for i, x in enumerate(t.then)]
    return [x for x in out if x[1]]


_OPENERS = [(p, k) for p, k, opens in _classified() if opens]
_OTHERS = [(p, k) for p, k, opens in _classified() if not opens]


class TestOpeners:

    def test_the_map_names_the_openers_the_owner_hit(self):
        new_source = next(t for t in app_map.BY_PATH["/archivos"].tasks
                          if t.button.key == "data.new_data_source")
        assert new_source.opens
        assert {new_source.then[i].key for i in new_source.then_opens} == \
            {"data.file_upload", "data.sql_database"}
        # The button that creates the connection writes: never an opener.
        assert "data.btn_create_connection" not in {new_source.then[i].key
                                                   for i in new_source.then_opens}
        assert len(_OPENERS) >= 25

    def test_then_opens_points_inside_then(self):
        for s in app_map.SCREENS:
            for t in s.tasks:
                assert all(0 <= i < len(t.then) for i in t.then_opens), (s.path, t.button.es)
                assert len(set(t.then_opens)) == len(t.then_opens), (s.path, t.button.es)

    def test_no_label_is_both_an_opener_and_not(self):
        both = {(p, k) for p, k in _OPENERS} & {(p, k) for p, k in _OTHERS}
        assert not both, both

    def test_components_that_declare_it_themselves_do(self):
        for _name, (rel, attr) in _SELF_DECLARED.items():
            assert attr in (FRONTEND / rel).read_text(encoding="utf-8")
        menu = (FRONTEND / "components" / "ui" / "MenuButton.tsx").read_text(encoding="utf-8")
        assert menu.count("data-voice-opens={item.opens || undefined}") == 2
        states = (FRONTEND / "components" / "ui" / "States.tsx").read_text(encoding="utf-8")
        assert "data-voice-opens={a.opens || undefined}" in states

    def test_the_parser_finds_what_the_owner_pressed(self):
        """«Nueva fuente de datos»: the sidebar button and the phone's sticky
        bar; «Base de datos»: the type chooser in both forms."""
        got = _renderings("/archivos", "data.new_data_source")
        assert [kind for _, kind, _ in got] == ["tag", "tag"], got
        assert len(_renderings("/archivos", "data.sql_database")) == 2
        # A heading with the same label is not something to press.
        assert all(text.startswith("<button") for _, _, text in got)

    @pytest.mark.parametrize("path,key", _OPENERS, ids=lambda x: str(x))
    def test_every_rendering_of_an_opener_is_marked(self, path, key):
        found = _renderings(path, key)
        assert found, f"{path}: nothing pressable renders {key!r} — the map names a button the page does not have"
        unmarked = [(f, text) for f, kind, text in found if not _marked(kind, text)]
        # The one submit button that shares the label (see _SUBMIT_SHARES_LABEL).
        for f in {f for f, _ in unmarked if (f, key) in _SUBMIT_SHARES_LABEL}:
            unmarked.remove(next(u for u in unmarked if u[0] == f))
        assert not unmarked, \
            f"{path}: {key!r} is not marked as an opener (data-voice-opens / aria-haspopup / " \
            f"opens: true) — voice will ask before pressing it:\n" + \
            "\n".join(f"{f}: {text[:200]}" for f, text in unmarked)

    @pytest.mark.parametrize("path,key", _OTHERS, ids=lambda x: str(x))
    def test_no_rendering_of_anything_else_is_marked(self, path, key):
        for f, kind, text in _renderings(path, key):
            assert not _marked(kind, text), \
                f"{path}: {key!r} in {f} is marked as an opener, but the map says it does more than " \
                f"open — voice would press it without asking:\n{text[:300]}"

    def test_a_submit_that_shares_an_openers_label_stays_unmarked(self):
        for rel, key in _SUBMIT_SHARES_LABEL:
            doc = _jsx(FRONTEND / rel)
            pressable = [doc.rendering(p) for p in doc.occurrences(key)]
            unmarked = [r for r in pressable if r and not _marked(*r)]
            assert len(unmarked) == 1, f"{rel}: expected exactly one unmarked submit for {key}"
            assert "onClick" in unmarked[0][1] or "type=\"submit\"" in unmarked[0][1]


# ── The resolver ─────────────────────────────────────────────────────────────

class _FakeMessages:
    def __init__(self, reply_text, calls):
        self._reply = reply_text
        self.calls = calls

    def create(self, **kwargs):
        from backend.ai.local_llm import _ContentBlock, _LLMResponse, _Usage
        self.calls.append(kwargs)
        return _LLMResponse(content=[_ContentBlock(text=self._reply)],
                            usage=_Usage(input_tokens=100, output_tokens=20))


@pytest.fixture
def resolver_llm(monkeypatch):
    def install(reply: dict):
        calls: list[dict] = []

        class _Client:
            def __init__(self, *_a, **_k):
                self.messages = _FakeMessages(json.dumps(reply), calls)

        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", lambda *a, **k: _Client())
        return calls
    return install


SETTINGS_SCREEN = [
    {"r": "e1", "k": "link", "n": "Panel de compras"},
    {"r": "e2", "k": "search", "n": "Buscar en la configuración y en la app"},
    {"r": "e3", "k": "link", "n": "Fuentes de datos"},
]


def _body(utterance="Ayúdeme para conectarme a una base de datos.", path="/configuracion",
          lang="es", elements=None, screens=None):
    return {
        "utterance": utterance, "lang": lang, "path": path,
        "elements": SETTINGS_SCREEN if elements is None else elements,
        "screens": screens if screens is not None else [
            {"p": s.path, "n": s.name.get(lang)} for s in app_map.SCREENS if not s.admin],
    }


def _req(**kw) -> VoiceResolveRequest:
    return VoiceResolveRequest.model_validate(_body(**kw))


class TestResolverPrompt:

    def test_the_model_reads_the_map_with_the_screens_own_labels(self, client, auth_headers,
                                                                 resolver_llm):
        calls = resolver_llm({"steps": [{"op": "navigate", "path": "/archivos"}],
                              "reply": "Te llevo a Fuentes de datos", "understood": True,
                              "rest": "pulsa «Nueva fuente de datos» y luego «Base de datos»"})
        r = client.post(URL, json=_body(), headers=auth_headers)
        assert r.status_code == 200, r.text
        system = calls[0]["system"]
        assert "APP MAP" in system and system.endswith(app_map.render_for_resolver("es"))
        line = next(ln for ln in system.split("\n") if ln.startswith("/archivos "))
        assert "«Fuentes de datos»" in line and "«Nueva fuente de datos»" in line
        assert "«Base de datos»" in line and "PostgreSQL" in line
        # The plan the browser gets: go there, then press the named button.
        assert r.json()["data"] == {
            "steps": [{"op": "navigate", "path": "/archivos"}], "reply": "Te llevo a Fuentes de datos",
            "understood": True, "intent": "action",
            "rest": "pulsa «Nueva fuente de datos» y luego «Base de datos»"}

    def test_in_english_the_labels_are_the_english_screen_labels(self, client, auth_headers,
                                                                  resolver_llm):
        calls = resolver_llm({"steps": [{"op": "back"}], "reply": "ok", "understood": True})
        client.post(URL, json=_body("connect my database", lang="en", elements=[]),
                    headers=auth_headers)
        line = next(ln for ln in calls[0]["system"].split("\n") if ln.startswith("/archivos "))
        assert "«Data sources»" in line and "«New Data Source»" in line
        the_map = calls[0]["system"].split("\nAPP MAP", 1)[1]
        assert "«Nueva fuente de datos»" not in the_map and "«Fuentes de datos»" not in the_map

    def test_the_rules_that_failed_in_production_are_stated(self):
        p = system_prompt("es")
        # "Quiero que te conectes a Postgres" was answered as a question.
        assert "even when the app cannot literally do it by itself" in p
        assert '"quiero que..."' in p
        # The request was typed into the settings search box.
        assert "Never type the user's request into a search box" in p
        # rest names the button, not the user's words.
        assert "names the button to press as the APP MAP writes it" in p
        # A click that opens a form ends the plan; the form's fields come next.
        assert "If that click opens a form, panel or dialog, STOP after it" in p
        # "Quiero ver cuánto ahorramos" was answered aloud instead of opening
        # the screen (owner, 2026-11-13); the device now hands it to the model.
        assert "Wanting to SEE something, even followed by a question word" in p
        assert '"quiero ver cuánto ahorramos con las órdenes"' in p
        # A one-user company asking for Mensajes was told "an administrator
        # must do it" — there is nobody else. Only an [admin] screen says so.
        assert "If the APP MAP marks that screen [admin], reply that an administrator must do it" in p
        assert "never send a user who may be the only person in the company to an administrator" in p
        assert "reply saying an administrator must do it" not in p

    def test_the_system_prompt_is_fixed_per_language_and_carries_no_request_data(
            self, client, auth_headers, resolver_llm):
        calls = resolver_llm({"steps": [{"op": "back"}], "reply": "ok", "understood": True})
        client.post(URL, json=_body("secreto-987 abre pedidos"), headers=auth_headers)
        client.post(URL, json=_body("otra cosa", path="/compras"), headers=auth_headers)
        assert calls[0]["system"] == calls[1]["system"] == system_prompt("es")
        assert "secreto-987" not in calls[0]["system"]
        assert system_prompt("es").startswith(SYSTEM_PROMPT)
        assert system_prompt("en") != system_prompt("es")


class TestPlanValidation:

    def _plan(self, steps, rest=None, **req):
        answer = {"steps": steps, "reply": "ok", "understood": True}
        if rest:
            answer["rest"] = rest
        return voice_plan.validate_plan(answer, _req(**req))

    def test_a_declared_form_query_is_a_navigate_the_browser_runs(self):
        plan = self._plan([{"op": "navigate", "path": "/pedidos?new=1"}], path="/compras",
                          utterance="crea una orden de compra")
        assert plan["steps"] == [{"op": "navigate", "path": "/pedidos?new=1"}]

    @pytest.mark.parametrize("path, base", [
        ("/pedidos?new=2", "/pedidos"), ("/pedidos?new=1&x=1", "/pedidos"),
        ("/pedidos?xnew=1", "/pedidos"), ("/mi-cuenta?checkout=success", "/mi-cuenta"),
        ("/archivos?new=1", "/archivos"), ("/pedidos?", "/pedidos"), ("/archivos#nueva", "/archivos"),
    ])
    def test_a_made_up_query_opens_the_screen_without_it(self, path, base):
        """The model invented "/archivos?new=1": the whole step used to be
        dropped and the user heard "Voy a abrir…" followed by nothing. The
        query never reaches the browser; the screen it named does."""
        plan = self._plan([{"op": "navigate", "path": path}], path="/compras")
        assert plan["steps"] == [{"op": "navigate", "path": base}]

    def test_the_checkout_return_page_is_never_a_place_to_go(self):
        """/facturacion only repeated Mi cuenta's «Plan y pago» card; it is kept
        as the page a payment provider returns to, and is no screen of the map:
        not offered to the browser's list, not navigable, not a how-to answer."""
        assert "/facturacion" not in app_map.BY_PATH
        assert all(s["p"] != "/facturacion" for s in _body()["screens"])
        for path in ("/facturacion", "/facturacion?checkout=success"):
            plan = self._plan([{"op": "navigate", "path": path}], path="/compras")
            assert plan["steps"] == [], path
        found = app_map.guide("cambiar de plan; administrar mi suscripción", "es", "admin")
        assert found and found[0]["path"] == "/mi-cuenta", [f["path"] for f in found]

    @pytest.mark.parametrize("path", ["/nope?new=1", "/usuarios?x=1"])
    def test_a_made_up_query_on_a_screen_not_offered_is_still_refused(self, path):
        screens = [{"p": "/compras", "n": "Panel de compras"}, {"p": "/pedidos", "n": "Pedidos"}]
        plan = self._plan([{"op": "navigate", "path": path}], path="/compras", screens=screens)
        assert plan["steps"] == [] and plan["understood"] is False

    def test_a_made_up_query_on_the_current_screen_does_nothing(self):
        plan = self._plan([{"op": "navigate", "path": "/archivos?new=1"}], path="/archivos")
        assert plan["steps"] == []

    def test_never_on_the_screen_the_user_is_already_on(self):
        """The page reads its query once, on load: there the model must press
        the button instead."""
        plan = self._plan([{"op": "navigate", "path": "/pedidos?new=1"}], path="/pedidos")
        assert plan["steps"] == []

    def test_never_to_a_screen_the_request_did_not_offer(self):
        screens = [{"p": "/compras", "n": "Panel de compras"}]
        plan = self._plan([{"op": "navigate", "path": "/pedidos?new=1"}], path="/compras",
                          screens=screens)
        assert plan["steps"] == []
        plan = self._plan([{"op": "navigate", "path": "/usuarios"}], path="/compras",
                          screens=screens)
        assert plan["steps"] == []

    def test_a_sentence_typed_into_a_search_box_is_refused(self):
        """What production did with "Ayúdeme para conectarme a una base de datos"."""
        typed = "opción para conectar la base de datos y sigue las instrucciones ahí"
        plan = self._plan([{"op": "fill", "ref": "e2", "text": typed}])
        assert plan["steps"] == [] and plan["understood"] is False
        plan = self._plan([{"op": "fill", "ref": "e2", "text": "Aceite Vegetal Girasol 900 ml"}])
        assert plan["steps"] == [{"op": "fill", "ref": "e2", "text": "Aceite Vegetal Girasol 900 ml"}]

    def test_a_click_that_opens_a_form_may_leave_the_rest_for_it(self):
        els = [{"r": "e1", "k": "button", "n": "Nueva fuente de datos"}]
        plan = self._plan([{"op": "click", "ref": "e1"}], rest="pulsa «Base de datos»",
                          path="/archivos", elements=els, utterance="conecta postgres")
        assert plan["steps"] == [{"op": "click", "ref": "e1"}]
        assert plan["rest"] == "pulsa «Base de datos»"


# ── The assistant: get_app_guide and the link ───────────────────────────────

class TestGuide:

    @pytest.mark.parametrize("topic,lang,path,button", [
        ("conectarme a una base de datos", "es", "/archivos", "Nueva fuente de datos"),
        ("quiero que te conectes a una base de datos Postgres", "es", "/archivos",
         "Nueva fuente de datos"),
        ("connect my MySQL database", "en", "/archivos", "New Data Source"),
        ("conectar meu banco de dados", "pt", "/archivos", "Nova fonte de dados"),
        ("crear un proveedor", "es", "/proveedores", "Agregar proveedor"),
        ("add a supplier", "en", "/proveedores", "Add supplier"),
    ])
    def test_the_task_is_found_with_its_button_in_the_users_language(self, topic, lang, path,
                                                                    button):
        found = app_map.guide(topic, lang, "admin")
        assert found and found[0]["path"] == path, found
        assert button in [t["button"] for t in found[0]["tasks"]], found[0]

    @pytest.mark.parametrize("topic,path", [
        ("subir mis ventas", "/ventas"),
        ("entrenar el pronóstico", "/ventas"),
        ("invitar a un usuario", "/usuarios"),
        ("cambiar de plan", "/mi-cuenta"),
        ("registrar la recepción de una orden", "/pedidos"),
        ("crear una llave de API", "/automatizacion"),
        ("conectar una carpeta SFTP", "/sincronizacion"),
        ("hacer un conteo físico", "/conteo-fisico"),
        ("simular un escenario", "/escenarios"),
        ("cambiar mi contraseña", "/mi-cuenta"),
    ])
    def test_common_tasks_land_on_their_screen(self, topic, path):
        found = app_map.guide(topic, "es", "admin")
        assert found and found[0]["path"] == path, [f["path"] for f in found]

    def test_nothing_matches_a_topic_the_app_does_not_cover(self):
        assert app_map.guide("receta de pizza margarita", "es") == []
        assert app_map.guide("", "es") == []

    def test_a_guide_never_carries_the_query_that_opens_a_form(self):
        for topic in ("crear una orden de compra", "nueva orden", "create a purchase order"):
            text = json.dumps(app_map.guide(topic, "es", "admin"), ensure_ascii=False)
            assert "?new=" not in text and "new=1" not in text

    def test_an_admin_screen_says_so_to_anyone_else(self):
        found = app_map.guide("invitar a un usuario", "es", "viewer")
        assert found[0]["path"] == "/usuarios" and "administrator" in found[0]["note"]
        assert "note" not in app_map.guide("invitar a un usuario", "es", "admin")[0]


class TestGuideTool:

    def test_it_is_a_read_only_catalogue_entry(self):
        assert "get_app_guide" in tools.BY_NAME
        spec = tools.BY_NAME["get_app_guide"].openai_spec()["function"]
        assert spec["parameters"]["required"] == ["topic"]

    def test_it_answers_in_the_conversations_language(self):
        from types import SimpleNamespace
        data = SimpleNamespace(language="en", user=SimpleNamespace(role="analyst"))
        out = tools.get_app_guide(data, {"topic": "connect a database"})
        assert out["matches"][0]["path"] == "/archivos"
        assert "New Data Source" in json.dumps(out)
        with pytest.raises(tools.ToolInputError):
            tools.get_app_guide(data, {"topic": "  "})

    def test_the_link_is_the_screen_where_the_task_is_done(self):
        result = {"matches": app_map.guide("conectar base de datos", "es", "analyst")}
        assert links.derive([("get_app_guide", {"topic": "x"}, result, True)], "es") == \
            {"path": "/archivos", "label": "Fuentes de datos"}

    def test_an_admin_screen_is_linked_for_an_admin_only(self):
        result = {"matches": app_map.guide("invitar a un usuario", "es", "viewer")}
        call = [("get_app_guide", {"topic": "x"}, result, True)]
        assert links.derive(call, "es", role="viewer") is None
        assert links.derive(call, "es", role="admin") == {"path": "/usuarios", "label": "Usuarios"}

    def test_no_match_no_link(self):
        assert links.derive([("get_app_guide", {}, {"matches": []}, True)], "es") is None


class _ToolLLM:
    """Round 1: call get_app_guide; round 2: the answer."""

    def __init__(self, topic, text):
        self.script = [topic, text]
        self.calls: list[dict] = []
        self.messages = self

    def create(self, **kw):
        from backend.ai.local_llm import _ContentBlock, _LLMResponse, _ToolCall
        self.calls.append(kw)
        item = self.script.pop(0)
        if len(self.calls) == 1:
            call = _ToolCall(id="c1", name="get_app_guide", arguments=json.dumps({"topic": item}))
            return _LLMResponse(content=[_ContentBlock(text="")], tool_calls=[call], message={
                "role": "assistant", "content": "", "tool_calls": [
                    {"id": "c1", "type": "function",
                     "function": {"name": "get_app_guide", "arguments": call.arguments}}]})
        return _LLMResponse(content=[_ContentBlock(text=item)])


class TestCoreHowTo:

    def test_a_how_to_question_is_answered_from_the_guide_with_a_link(
            self, registered_user, monkeypatch):
        from backend import assistant
        fake = _ToolLLM("conectar mi base de datos",
                        "Ve a Fuentes de datos y pulsa «Nueva fuente de datos», luego «Base de datos».")
        monkeypatch.setattr("backend.ai.local_llm.get_local_llm_client", lambda *a, **k: fake)
        reply = assistant.answer(registered_user["tenant"]["id"], registered_user["user"]["id"],
                                 "voice", "¿cómo conecto mi base de datos?", [], role="admin",
                                 language="es")
        assert reply.source == "assistant" and reply.tools_used == ["get_app_guide"]
        assert reply.link == {"path": "/archivos", "label": "Fuentes de datos"}
        system = fake.calls[0]["system"]
        assert "call get_app_guide" in system and "Never a vague" in system
        assert "get_app_guide" in [t["function"]["name"] for t in fake.calls[0]["tools"]]
        # The model read the screen's own Spanish labels.
        tool_msg = json.loads(fake.calls[1]["messages"][-1]["content"])
        assert tool_msg["matches"][0]["tasks"][0]["button"] == "Nueva fuente de datos"

    def test_every_screen_is_in_the_assistants_prompt(self):
        from types import SimpleNamespace
        from backend.assistant.channels import get_channel
        from backend.assistant.core import _system_prompt
        ctx = SimpleNamespace(first_name="Ana", company="Acme", language="es", text="x")
        p = _system_prompt(ctx, SimpleNamespace(coverage_unit="week"), get_channel("web"))
        for s in app_map.SCREENS:
            assert f"{s.path} (" in p, s.path
