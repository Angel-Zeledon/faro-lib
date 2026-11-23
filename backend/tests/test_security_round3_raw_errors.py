"""Round 3 of the security fixes: the text of an exception nobody wrote for a
reader (a library's, the database's, one carrying a server path) reaches neither
a response, nor a language model, nor a customer's webhook receiver. The log
keeps it."""
import ast
import io
import json
from pathlib import Path

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one
from backend.errors import AppError
from tests.test_lineage_manifest import _run
from tests.test_integration_forecasting import _make_mock_engine

# What a leaked message would look like.
BOOM = "could not open /srv/app/storage/PRIVATE-PATH/data.csv"
LEAK = "PRIVATE-PATH"
CSV = b"fecha,sku,cantidad\n" + b"".join(
    f"2026-01-{d:02d},A-1,{5 + d % 4}\n".encode() for d in range(1, 29))


def _source(client, headers) -> str:
    r = client.post("/api/v1/data-sources/file", headers=headers,
                    files={"file": ("ventas.csv", io.BytesIO(CSV), "text/csv")})
    assert r.status_code in (200, 201), r.text
    return r.json()["data"]["id"]


def _raise(exc):
    def fail(*_a, **_k):
        raise exc
    return fail


# ── The rule, over every route ───────────────────────────────────────────────

API = Path(__file__).resolve().parents[1] / "api"
# An `except` this wide can catch a library's exception.
BROAD = {"Exception", "BaseException", "TypeError", "ParserError"}


def _caught(handler: ast.ExceptHandler) -> set[str]:
    if handler.type is None:
        return {"Exception"}
    nodes = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
    return {getattr(n, "id", getattr(n, "attr", "")) for n in nodes}


def test_no_route_answers_with_the_text_of_an_exception_it_caught_broadly():
    found = []
    for path in sorted(API.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for handler in (n for n in ast.walk(tree) if isinstance(n, ast.ExceptHandler)):
            if not handler.name or not (_caught(handler) & BROAD):
                continue
            for raised in (n for n in ast.walk(handler) if isinstance(n, ast.Raise) and n.exc):
                call = raised.exc
                if not (isinstance(call, ast.Call)
                        and getattr(call.func, "id", "") in ("HTTPException", "AppError")):
                    continue
                if any(isinstance(n, ast.Name) and n.id == handler.name for n in ast.walk(call)):
                    found.append(f"{path.name}:{raised.lineno}")
    assert found == [], "use internal_error(), or a stable code with a fixed sentence"


# ── Data sources ─────────────────────────────────────────────────────────────

class TestDataSourceFailures:

    def test_a_library_error_reading_the_file_is_a_code(
            self, client, analyst_headers, viewer_headers, monkeypatch):
        sid = _source(client, analyst_headers)
        monkeypatch.setattr("backend.dataframes.io.dataset_preview", _raise(ValueError(BOOM)))
        r = client.get(f"/api/v1/data-sources/{sid}/preview", headers=viewer_headers)
        assert r.status_code == 400, r.text
        assert r.json()["error_code"] == "dataset_load_failed" and LEAK not in r.text

    def test_our_own_coded_refusals_still_pass_through(self, client, analyst_headers, monkeypatch):
        sid = _source(client, analyst_headers)
        execute("UPDATE datasets SET row_count = 99999999 WHERE id = %s", (sid,))
        r = client.get(f"/api/v1/data-sources/{sid}/edit-table", headers=analyst_headers)
        assert r.json()["error_code"] == "dataset_too_many_rows_to_edit"

    def test_a_source_gone_mid_request_is_still_not_found(self, client, analyst_headers, monkeypatch):
        from backend.datasources import service as svc
        with pytest.raises(AppError) as e:
            svc.get_preview("ten-none", "ds-none")
        assert e.value.code == "data_source_not_found" and e.value.status_code == 404

    def test_the_analysis_answers_a_fixed_sentence(self, client, analyst_headers):
        sid = _source(client, analyst_headers)
        r = client.get(f"/api/v1/data-sources/{sid}/analyze/A-1", headers=analyst_headers,
                       params={"date_col": "fecha", "target_col": "sku", "sku_col": "sku"})
        assert r.status_code == 422 and r.json()["error_code"] == "analysis_failed"
        assert r.json()["detail"] == "The data could not be analyzed with these columns."


# ── The wizard ───────────────────────────────────────────────────────────────

class TestWizardFailures:

    def test_a_malformed_column_mapping_does_not_print_the_validator(
            self, client, analyst_headers, configured_session, test_tenant):
        sid = configured_session["id"]
        before = session_store.get_field(test_tenant["id"], sid, "columns_cfg")
        r = client.post(f"/api/v1/sessions/{sid}/configure/columns", headers=analyst_headers,
                        json={"canonical_mapping": "PRIVATE-PATH"})
        assert r.status_code == 422, r.text
        assert r.json()["error_code"] == "columns_config_invalid"
        # The field at fault is named; pydantic's own prose and the value are not.
        assert "canonical_mapping" in r.json()["error_params"]["reason"]
        assert "pydantic" not in r.text.lower() and LEAK not in r.text
        assert session_store.get_field(test_tenant["id"], sid, "columns_cfg") == before

    def test_the_guide_that_could_not_run_says_only_that(
            self, client, analyst_headers, test_session, test_tenant, monkeypatch):
        sid = test_session["id"]
        up = client.post(f"/api/v1/sessions/{sid}/upload", headers=analyst_headers,
                         files={"file": ("v.csv", io.BytesIO(CSV), "text/csv")})
        assert up.status_code == 201, up.text
        monkeypatch.setattr("backend.dataframes.guided.analyze_file", _raise(RuntimeError(BOOM)))
        r = client.get(f"/api/v1/sessions/{sid}/inspect", headers=analyst_headers)
        assert r.status_code == 200 and LEAK not in r.text
        assert r.json()["data"]["guidance_error"] == "guided_reading_failed"
        stored = session_store.get_field(test_tenant["id"], sid, "inspection")
        assert stored["guidance_error"] == "guided_reading_failed"

    def test_a_file_the_guide_cannot_read_is_a_code(self, test_tenant, monkeypatch):
        from backend.dataframes.guided import GuidedReadError
        from backend.guided import service as guided
        monkeypatch.setattr(guided, "_dataset_path", lambda *_a: "x")
        monkeypatch.setattr("backend.dataframes.guided.analyze_file", _raise(GuidedReadError(BOOM)))
        with pytest.raises(AppError) as e:
            guided.preview(test_tenant["id"], {"id": "sess-none", "dataset_id": "ds-none"}, {}, None)
        assert e.value.code == "guided_reading_unreadable"
        assert LEAK not in e.value.message and LEAK not in str(e.value.params)


# ── Reports and the tenant export ────────────────────────────────────────────

class TestReportAndExport:

    def test_a_report_that_crashed_stores_and_shows_a_code(
            self, client, analyst_headers, completed_session, monkeypatch):
        from backend.api.v1 import reports
        sid = completed_session["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        monkeypatch.setattr(reports, "_export_excel", _raise(RuntimeError(BOOM)))
        made = client.post(f"/api/v1/sessions/{sid}/reports/generate", headers=analyst_headers,
                           json={"type": "operational", "formats": ["excel"]})
        assert made.status_code == 200, made.text
        run = query_one("SELECT status, error_code, error_detail FROM report_runs "
                        "WHERE session_id = %s ORDER BY created_at DESC LIMIT 1", (sid,))
        assert (run["status"], run["error_code"]) == ("failed", "generation_error")
        assert LEAK not in (run["error_detail"] or "")
        for path in ("reports/excel", "reports/status"):
            assert LEAK not in client.get(f"/api/v1/sessions/{sid}/{path}", headers=analyst_headers).text

    def test_an_error_inside_the_export_is_not_reported_as_a_missing_company(
            self, client, auth_headers, monkeypatch):
        from backend.tenants import data_export
        monkeypatch.setattr(data_export, "_dump", _raise(ValueError(BOOM)))
        r = client.get("/api/v1/tenant/export", headers=auth_headers)
        assert r.status_code == 500 and LEAK not in r.text
        assert r.json()["error_code"] == "internal_error"

    def test_a_missing_company_is_still_a_404_with_its_code(self):
        from backend.tenants import data_export
        with pytest.raises(AppError) as e:
            data_export.build_export_zip("ten-none")
        assert e.value.code == "tenant_not_found" and e.value.status_code == 404
        assert "ten-none" not in e.value.message


# ── What a model is told, and what is stored as its answer ───────────────────

class TestModelsNeverReadExceptions:

    def test_a_tool_call_that_is_not_json(self):
        from backend.assistant import tools
        run = tools.call_tool(None, next(iter(tools.BY_NAME)), "{" + LEAK)
        assert run.ok is False
        assert json.loads(run.text) == {"error": "arguments must be a JSON object"}

    def test_a_tool_that_failed(self, monkeypatch):
        from types import SimpleNamespace
        from backend.assistant import tools
        monkeypatch.setitem(tools.BY_NAME, "boom", SimpleNamespace(handler=_raise(KeyError(BOOM))))
        run = tools.call_tool(None, "boom", "{}")
        assert run.ok is False and LEAK not in run.text and "KeyError" not in run.text
        assert "could not be read" in run.text

    def test_a_bad_argument_is_still_explained(self, monkeypatch):
        from types import SimpleNamespace
        from backend.assistant import tools
        monkeypatch.setitem(tools.BY_NAME, "boom", SimpleNamespace(
            handler=_raise(tools.ToolInputError("name is required"))))
        assert json.loads(tools.call_tool(None, "boom", "{}").text) == {"error": "name is required"}

    @pytest.mark.parametrize("where", ["client", "call"])
    def test_the_narrator_answers_a_code_and_no_narrative(
            self, client, analyst_headers, test_session, monkeypatch, where):
        from types import SimpleNamespace
        from backend.ai import narrator
        fails = _raise(RuntimeError(BOOM))
        broken = SimpleNamespace(messages=SimpleNamespace(create=fails))
        monkeypatch.setattr("backend.ai.local_llm.get_llm_client",
                            fails if where == "client" else lambda *_a, **_k: broken)
        out = narrator.narrate({"a": 1}, "context")
        assert out["source"] == "error" and out["narrative"] == ""
        assert out["error"] == "ai_generation_failed"
        r = client.post(f"/api/v1/sessions/{test_session['id']}/analyst/narrate",
                        headers=analyst_headers, json={"data": {"a": 1}, "context": "c"})
        assert r.status_code == 502 and LEAK not in r.text
        assert r.json()["error_code"] == "ai_generation_failed"

    def test_the_analyst_fallback_does_not_answer_with_the_exception(self, test_tenant, monkeypatch):
        from backend.ai.rag_service import RAGService
        monkeypatch.setattr("backend.ai.local_llm.get_llm_client", _raise(RuntimeError(BOOM)))
        out = RAGService()._fallback(test_tenant["id"], "no-session", "usr", "q", None)
        assert out["source"] == "error" and LEAK not in json.dumps(out)

    def test_an_mcp_tool_that_raised_a_value_error_is_reported_without_it(
            self, client, auth_headers, test_tenant, monkeypatch):
        import dataclasses
        from backend.mcp import catalog
        execute("UPDATE tenants SET tier = 'pro' WHERE id = %s", (test_tenant["id"],))
        key = client.post("/api/v1/api-keys", json={"name": "mcp", "scope": "read"},
                          headers=auth_headers).json()["data"]["key"]

        async def handler(*_a, **_k):
            raise ValueError(BOOM)
        name = "get_planning_context"
        monkeypatch.setitem(catalog.BY_NAME, name,
                            dataclasses.replace(catalog.BY_NAME[name], handler=handler))
        r = client.post("/api/v1/mcp", headers={"Authorization": f"Bearer {key}"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": name, "arguments": {}}})
        assert r.status_code == 200, r.text
        assert r.json()["result"]["isError"] is True and LEAK not in r.text


# ── A failed training, as the outside world hears it ─────────────────────────

class TestTrainingFailureLeavesAsACode:

    def _fail(self, client, headers, session, tenant_id, monkeypatch, exc):
        from backend.training.progress_broadcaster import broadcaster
        from backend.workers import runner
        hooks, frames = [], []
        monkeypatch.setattr(runner, "fire_webhooks", lambda t, e, p: hooks.append((e, p)))
        monkeypatch.setattr(broadcaster, "broadcast_sync", lambda j, m: frames.append(m))
        client.post(f"/api/v1/sessions/{session['id']}/train", headers=headers)
        engine = _make_mock_engine(n_skus=2)
        engine.train.side_effect = exc
        job_id = _run(tenant_id, session["id"], engine)
        payload = next(p for e, p in hooks if e == "job.failed")
        frame = next(m for m in frames if m["type"] == "failed")
        return job_id, payload, frame

    def test_an_unexpected_error_is_training_failed(
            self, client, auth_headers, configured_session, registered_user, monkeypatch):
        tid = registered_user["tenant"]["id"]
        job_id, payload, frame = self._fail(
            client, auth_headers, configured_session, tid, monkeypatch, RuntimeError(BOOM))
        assert payload == {"job_id": job_id, "session_id": configured_session["id"],
                           "error": "training_failed"}
        assert frame == {"type": "failed", "job_id": job_id, "error": "training_failed"}
        # The operator digest reads the job row: the detail stays there.
        row = query_one("SELECT status, error FROM jobs WHERE id = %s", (job_id,))
        assert row["status"] == "FAILED" and LEAK in row["error"]

    def test_a_known_data_code_passes_through(
            self, client, auth_headers, configured_session, registered_user, monkeypatch):
        from backend.workers.runner import TrainingDataError
        _, payload, frame = self._fail(
            client, auth_headers, configured_session, registered_user["tenant"]["id"],
            monkeypatch, TrainingDataError("no_models_trained"))
        assert payload["error"] == frame["error"] == "no_models_trained"

    def test_a_coded_refusal_passes_its_code_not_its_sentence(
            self, client, auth_headers, configured_session, registered_user, monkeypatch):
        _, payload, frame = self._fail(
            client, auth_headers, configured_session, registered_user["tenant"]["id"],
            monkeypatch, AppError("dataset_file_missing", BOOM))
        assert payload["error"] == frame["error"] == "dataset_file_missing"


# ── Delivery history ─────────────────────────────────────────────────────────

def test_a_scoped_digest_that_crashed_records_a_code(test_tenant, registered_user, monkeypatch):
    from backend.notifications import scoped_digest
    recorded = []
    monkeypatch.setattr(scoped_digest, "recipient_user", _raise(RuntimeError(BOOM)))
    monkeypatch.setattr(scoped_digest, "_record_failure",
                        lambda t, r, action, channel, reason: recorded.append(reason))
    recipients = [{"id": registered_user["user"]["id"], "email": "x@example.com"}]
    scoped_digest.send_scoped_inventory_alerts(
        test_tenant["id"], recipients, [], inventory_url="u", period="daily")
    scoped_digest.send_scoped_freshness_reminders(
        test_tenant["id"], recipients, {}, sales_age=1, stock_age=1, sales_late=True,
        stock_late=True, upload_url="u", email_action="freshness_reminder_email",
        whatsapp_action="freshness_reminder_whatsapp")
    assert recorded == ["scoped_digest_failed", "scoped_digest_failed"]
