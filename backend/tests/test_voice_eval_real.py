"""backend/scripts/voice_eval.py --export-cases / --real: grading what the
browser really sends to /voice/resolve (captured by
Frontend/tests/voice_capture.mjs).

Pure: no model, no database writes. The resolver is a fake, so each test pins
one way the grader must fail (or pass) on a captured record.
"""
from __future__ import annotations

import json

import pytest

from backend.scripts import voice_eval as ev

SCREENS = [{"p": "/compras", "n": "Compras"}, {"p": "/archivos", "n": "Fuentes de datos"},
           {"p": "/pedidos", "n": "Órdenes de compra"}, {"p": "/proveedores", "n": "Proveedores"}]
SIDEBAR = [{"r": "e1", "k": "link", "n": "Compras"}, {"r": "e2", "k": "link", "n": "Pedidos"}]
NEW_SOURCE = {"r": "e9", "k": "button", "n": "Nueva fuente de datos"}


def _case(say: str) -> ev.Case:
    return next(c for c in ev.CASES if c.say == say)


def _body(utterance: str, path: str, elements: list[dict], context: dict | None = None) -> dict:
    body = {"utterance": utterance, "lang": "es", "path": path, "elements": elements,
            "screens": SCREENS}
    if context:
        body["context"] = context
    return body


def _probe(route: str, utterance: str, path: str, elements: list[dict], scan: str = "s1",
           steps: list[dict] | None = None, context: dict | None = None) -> dict:
    return {"utterance": utterance, "on": path, "route": route,
            "local": {"confidence": 0.9, "steps": steps or []} if route == "local" else None,
            "body": _body(utterance, path, elements, context), "scan": scan}


def _record(c: ev.Case, probes: list[dict], hops: list[dict] | None = None) -> dict:
    return {"id": ev.case_id(c), "lang": c.lang, "say": c.say, "on": c.on,
            "probes": probes, "hops": hops or []}


def _fake_model(answers: dict[str, dict]):
    """resolve(body) → the plan for that utterance, and a token count."""
    calls = []

    def resolve(body: dict):
        calls.append(body["utterance"])
        return answers[body["utterance"]], 10
    resolve.calls = calls
    return resolve


# ── --export-cases ────────────────────────────────────────────────────────────

class TestExport:
    def test_every_case_has_a_unique_stable_id(self):
        out = ev.export_cases()
        assert len(out) == len(ev.CASES)
        ids = [c["id"] for c in out]
        assert len(set(ids)) == len(ids)
        assert ev.case_id(_case("crea una orden de compra")) == "es-crea-una-orden-de-compra"

    def test_two_cases_with_one_id_are_refused(self):
        c = _case("crea una orden de compra")
        with pytest.raises(ValueError, match="share the id"):
            ev.export_cases([c, ev.Case(c.say)])

    def test_the_press_label_is_in_the_case_language(self):
        out = {c["id"]: c for c in ev.export_cases()}
        assert out["pt-quero-conectar-meu-banco-de-dados"]["press_label"] == "Nova fonte de dados"
        assert out["en-connect-my-mysql-database"]["press_label"] == "New Data Source"
        assert out["es-crea-una-orden-de-compra"]["press_label"] is None

    def test_the_cli_prints_ascii_json_only(self, capsys):
        assert ev.main(["--export-cases"]) == 0
        printed = capsys.readouterr().out
        assert printed.isascii()
        cases = json.loads(printed)
        assert {c["say"] for c in cases} == {c.say for c in ev.CASES}


# ── Reading the capture ───────────────────────────────────────────────────────

class TestParse:
    def _doc(self, **change) -> tuple[dict, dict]:
        c = _case("crea una orden de compra")
        rec = _record(c, [_probe("model", c.say, "/compras", SIDEBAR)])
        rec["probes"][0].update(change)
        return {"cases": [rec]}, {"s1": SIDEBAR}

    def test_a_good_capture_reads(self):
        doc, scans = self._doc()
        assert ev.parse_capture(doc, scans)[0]["id"] == "es-crea-una-orden-de-compra"

    @pytest.mark.parametrize("change, error", [
        ({"route": "guess"}, "unknown route"),
        ({"body": {"utterance": "x"}}, "incomplete"),
        ({"route": "local", "local": None}, "no local plan"),
        ({"scan": "nope"}, "not in scans.json"),
    ])
    def test_a_broken_probe_is_named(self, change, error):
        doc, scans = self._doc(**change)
        with pytest.raises(ev.CaptureError, match=error):
            ev.parse_capture(doc, scans)

    def test_a_case_captured_twice_or_without_probes_is_refused(self):
        doc, scans = self._doc()
        with pytest.raises(ev.CaptureError, match="captured twice"):
            ev.parse_capture({"cases": doc["cases"] * 2}, scans)
        doc["cases"][0]["probes"] = []
        with pytest.raises(ev.CaptureError, match="no probes"):
            ev.parse_capture(doc, scans)

    def test_a_missing_fixture_says_how_to_make_it(self, tmp_path):
        with pytest.raises(ev.CaptureError, match="voice_capture.mjs"):
            ev.load_capture(tmp_path)

    def test_stale_and_missing_records_are_told_apart(self):
        c1, c2 = _case("crea una orden de compra"), _case("crea un proveedor nuevo")
        good = _record(c1, [_probe("ask", c1.say, "/compras", SIDEBAR)])
        renamed = {**_record(c2, [_probe("ask", c2.say, "/compras", SIDEBAR)]), "say": "old words"}
        gone = {**good, "id": "es-a-case-that-was-removed"}
        pairs, stale, missing = ev.match_capture([good, renamed, gone], [c1, c2])
        assert [c for _, c in pairs] == [c1]
        assert stale == [ev.case_id(c2), "es-a-case-that-was-removed"]
        assert missing == [c2]


# ── Grading what was decided on the device ────────────────────────────────────

class TestDeviceRoutes:
    def test_a_local_navigate_to_the_right_screen_passes_without_a_model(self):
        c = _case("crea un proveedor nuevo")
        rec = _record(c, [_probe("local", c.say, "/compras", SIDEBAR,
                                 steps=[{"op": "navigate", "path": "/proveedores"}])])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert o.ok and o.graded and o.route == "local", o.misses
        assert o.tokens == 0

    def test_a_local_click_on_a_link_counts_as_its_href(self):
        c = _case("crea un proveedor nuevo")
        step = {"op": "click", "ref": "e3", "k": "link", "n": "Proveedores", "href": "/proveedores"}
        rec = _record(c, [_probe("local", c.say, "/compras", SIDEBAR, steps=[step])])
        assert ev.grade_real(rec, c, {"s1": SIDEBAR}).ok

    def test_a_local_navigate_to_the_wrong_screen_is_a_miss(self):
        c = _case("crea un proveedor nuevo")
        rec = _record(c, [_probe("local", c.say, "/compras", SIDEBAR,
                                 steps=[{"op": "navigate", "path": "/pedidos"}])])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert not o.ok
        assert any("navigate /pedidos on the device" in m for m in o.misses)

    def test_a_local_navigate_that_drops_the_press_is_a_miss(self):
        # The device has no `rest`: "connect my database" opened Fuentes de
        # datos and stopped there.
        c = _case("conecta mi base de datos de SQL Server")
        rec = _record(c, [_probe("local", c.say, "/inventario", SIDEBAR,
                                 steps=[{"op": "navigate", "path": "/archivos"}])])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert not o.ok
        assert any("nothing goes on to press «Nueva fuente de datos»" in m for m in o.misses)

    def test_an_action_sent_to_ask_as_a_question_is_a_miss(self):
        c = _case("¿cómo conecto mi base de datos?")
        rec = _record(c, [_probe("ask", c.say, "/compras", SIDEBAR)])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert not o.ok
        assert any("intent question on the device" in m for m in o.misses)

    def test_a_question_sent_to_ask_passes(self):
        c = _case("¿qué tengo que pedir hoy?")
        rec = _record(c, [_probe("ask", c.say, "/compras", SIDEBAR)])
        assert ev.grade_real(rec, c, {"s1": SIDEBAR}).ok

    def test_a_follow_up_goes_where_the_answer_linked(self):
        c = _case("ok, llévame ahí")
        ctx = {"answer": "…", "link": {"path": "/archivos", "label": "Fuentes de datos"}}
        rec = _record(c, [_probe("followup", "ok, llévame ahí", "/compras", SIDEBAR, context=ctx)])
        assert ev.grade_real(rec, c, {"s1": SIDEBAR}).ok
        rec["probes"][0]["body"].pop("context")
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert not o.ok and any("not understood" in m for m in o.misses)

    def test_a_chain_presses_in_its_second_part(self):
        c = _case("vamos ahí y crea la conexión")
        ctx = {"answer": "…", "link": {"path": "/archivos", "label": "Fuentes de datos"}}
        click = {"op": "click", "ref": "e9", "k": "button", "n": "Nueva fuente de datos"}
        rec = _record(c, [
            _probe("followup", "vamos ahí", "/compras", SIDEBAR, context=ctx),
            _probe("local", "crea la conexión", "/archivos", SIDEBAR + [NEW_SOURCE], steps=[click]),
        ])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]})
        assert o.ok and o.route == "followup→local", o.misses
        rec["probes"][1]["local"]["steps"] = [{"op": "scroll", "to": "down"}]
        assert not ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]}).ok

    def test_a_chain_whose_second_part_needs_the_model(self):
        c = _case("vamos ahí y crea la conexión")
        ctx = {"answer": "…", "link": {"path": "/archivos", "label": "Fuentes de datos"}}
        rec = _record(c, [
            _probe("followup", "vamos ahí", "/compras", SIDEBAR, context=ctx),
            _probe("model", "crea la conexión", "/archivos", SIDEBAR + [NEW_SOURCE]),
        ])
        scans = {"s1": SIDEBAR + [NEW_SOURCE]}
        # No model: nothing to conclude about the press, and nothing wrong sent.
        o = ev.grade_real(rec, c, scans)
        assert o.ok and not o.graded, o.misses
        # With one: it must press the button.
        presses = _fake_model({"crea la conexión": {"steps": [{"op": "click", "ref": "e9"}],
                                                    "understood": True, "intent": "action"}})
        assert ev.grade_real(rec, c, scans, presses).ok
        wrong = _fake_model({"crea la conexión": {"steps": [{"op": "click", "ref": "e1"}],
                                                  "understood": True, "intent": "action"}})
        o = ev.grade_real(rec, c, scans, wrong)
        assert any("nothing goes on to press" in m for m in o.misses)
        # The button cut from what the second part sends is a miss even with no model.
        rec["probes"][1]["body"]["elements"] = SIDEBAR
        o = ev.grade_real(rec, c, scans)
        assert any("cut by the ranker" in m for m in o.misses)


# ── What is sent to the model ─────────────────────────────────────────────────

class TestModelRoute:
    def test_with_no_model_it_is_ungraded_but_not_a_miss(self):
        c = _case("nueva fuente de datos")
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR + [NEW_SOURCE])])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]})
        assert o.ok and not o.graded and o.plan is None

    def test_a_button_cut_by_the_ranker_is_a_miss_even_with_no_model(self):
        c = _case("nueva fuente de datos")
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR)])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]})
        assert not o.ok
        assert any("cut by the ranker (2 of 3 sent)" in m for m in o.misses)

    def test_a_button_missing_from_the_screen_names_the_closest(self):
        c = _case("nueva fuente de datos")
        near = {"r": "e7", "k": "button", "n": "Nueva fuente de datos SQL"}
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR)])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [near]})
        assert any("not on the screen" in m and "Nueva fuente de datos SQL" in m
                   for m in o.misses)

    def test_a_screen_not_offered_is_a_miss(self):
        c = _case("invita a un usuario nuevo")
        rec = _record(c, [_probe("model", c.say, "/compras", SIDEBAR)])
        o = ev.grade_real(rec, c, {"s1": SIDEBAR})
        assert any("none of /usuarios is among the 4 screens sent" in m for m in o.misses)

    def test_the_captured_body_is_what_the_model_gets(self):
        c = _case("nueva fuente de datos")
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR + [NEW_SOURCE])])
        seen = []

        def resolve(body):
            seen.append(body)
            return {"steps": [{"op": "click", "ref": "e9"}], "understood": True,
                    "intent": "action", "reply": None}, 7
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert o.ok and o.graded and o.tokens == 7, o.misses
        assert seen == [rec["probes"][0]["body"]]

    def test_the_model_clicking_another_button_is_a_miss(self):
        c = _case("nueva fuente de datos")
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR + [NEW_SOURCE])])
        resolve = _fake_model({c.say: {"steps": [{"op": "click", "ref": "e1"}],
                                       "understood": True, "intent": "action"}})
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert any("clicked ['Compras']" in m for m in o.misses)

    def _navigate_then_press(self, hop_route: str, hop_steps=None):
        c = _case("conecta mi base de datos de SQL Server")
        rest = "pulsa «Nueva fuente de datos»"
        hop = _probe(hop_route, rest, "/archivos", SIDEBAR + [NEW_SOURCE], scan="s2",
                     steps=hop_steps)
        rec = _record(c, [_probe("model", c.say, "/inventario", SIDEBAR)], hops=[hop])
        return c, rec, rest

    def test_navigate_with_a_rest_and_a_second_hop_that_presses(self):
        c, rec, rest = self._navigate_then_press("model")
        resolve = _fake_model({
            c.say: {"steps": [{"op": "navigate", "path": "/archivos"}], "rest": rest,
                    "understood": True, "intent": "action"},
            rest: {"steps": [{"op": "click", "ref": "e9"}], "understood": True, "intent": "action"},
        })
        o = ev.grade_real(rec, c, {"s1": SIDEBAR, "s2": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert o.ok, o.misses
        assert resolve.calls == [c.say, rest] and o.tokens == 20

    def test_a_rest_that_does_not_name_the_button_is_a_miss(self):
        c, rec, _ = self._navigate_then_press("model")
        resolve = _fake_model({c.say: {"steps": [{"op": "navigate", "path": "/archivos"}],
                                       "understood": True, "intent": "action"}})
        o = ev.grade_real(rec, c, {"s1": SIDEBAR, "s2": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert any("does not name «Nueva fuente de datos»" in m for m in o.misses)

    def test_the_hop_is_replayed_with_the_models_own_rest(self):
        c, rec, _ = self._navigate_then_press("model")
        own = "pulsa «Nueva fuente de datos» y luego pulsa «Base de datos»"
        resolve = _fake_model({
            c.say: {"steps": [{"op": "navigate", "path": "/archivos"}], "rest": own,
                    "understood": True, "intent": "action"},
            own: {"steps": [{"op": "click", "ref": "e1"}], "understood": True, "intent": "action"},
        })
        o = ev.grade_real(rec, c, {"s1": SIDEBAR, "s2": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert resolve.calls == [c.say, own]
        assert any("second hop on /archivos clicked ['Compras']" in m for m in o.misses)
        assert any("model's rest" in n for n in o.notes)

    def test_a_hop_resolved_locally_needs_no_second_call(self):
        click = [{"op": "click", "ref": "e9", "k": "button", "n": "Nueva fuente de datos"}]
        c, rec, rest = self._navigate_then_press("local", click)
        resolve = _fake_model({c.say: {"steps": [{"op": "navigate", "path": "/archivos"}],
                                       "rest": rest, "understood": True, "intent": "action"}})
        o = ev.grade_real(rec, c, {"s1": SIDEBAR, "s2": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert o.ok, o.misses
        assert resolve.calls == [c.say]

    def test_a_rest_routed_as_a_question_is_a_miss_with_no_model(self):
        c, rec, _ = self._navigate_then_press("ask")
        o = ev.grade_real(rec, c, {"s1": SIDEBAR, "s2": SIDEBAR + [NEW_SOURCE]})
        assert any("is routed as ask" in m for m in o.misses)

    def test_a_model_failure_is_a_miss_that_says_why(self):
        c = _case("nueva fuente de datos")
        rec = _record(c, [_probe("model", c.say, "/archivos", SIDEBAR + [NEW_SOURCE])])

        def resolve(body):
            raise RuntimeError("402 no credit")
        o = ev.grade_real(rec, c, {"s1": SIDEBAR + [NEW_SOURCE]}, resolve)
        assert not o.ok and o.misses == ["RuntimeError: 402 no credit"]
