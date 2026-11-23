"""Round 3 of the security fixes: what a response, a log line or a file mode
must not give away (credential-bearing URLs, server paths, raw exceptions)."""
import io
import logging
import os
from datetime import datetime, timezone
from uuid import uuid4

import pytest

from backend.config import Settings, settings
from backend.db.connection import execute, query, query_one
from backend.webhooks import service as hooks

DROPS = "/api/v1/file-drop/sources"
HOOKS = "/api/v1/webhooks"
SECRET_LINK = "https://erp.example.com:8443/export/PATH-TOKEN/ventas.csv?sig=QUERY-TOKEN"
MASKED_LINK = "https://erp.example.com:8443/***"


# ── A file-drop link carries its credential in the URL ───────────────────────

def _new_drop(client, headers, url=SECRET_LINK):
    return client.post(DROPS, headers=headers, json={
        "name": f"drop-{uuid4().hex[:6]}", "kind": "url", "config": {"url": url}})


def _stored(source_id):
    return query_one("SELECT config FROM file_drop_sources WHERE id = %s", (source_id,))["config"]


class TestFileDropUrlIsMasked:

    def test_no_role_reads_the_path_or_the_query_and_the_link_is_kept_whole(
            self, client, auth_headers, analyst_headers, viewer_headers):
        created = _new_drop(client, auth_headers)
        assert created.status_code == 201, created.text
        sid = created.json()["data"]["id"]
        assert created.json()["data"]["config"]["url"] == MASKED_LINK
        for headers in (viewer_headers, analyst_headers, auth_headers):
            listed = client.get(DROPS, headers=headers)
            assert "TOKEN" not in listed.text
            assert listed.json()["data"][0]["config"]["url"] == MASKED_LINK
        assert _stored(sid)["url"] == SECRET_LINK

    def test_saving_the_masked_link_back_keeps_the_stored_one(
            self, client, auth_headers, viewer_headers):
        sid = _new_drop(client, auth_headers).json()["data"]["id"]
        body = {"config": {"url": MASKED_LINK, "file_name": "ventas.csv"}}

        denied = client.patch(f"{DROPS}/{sid}", json=body, headers=viewer_headers)
        assert denied.status_code == 403
        assert _stored(sid) == {"url": SECRET_LINK, "file_name": None}

        saved = client.patch(f"{DROPS}/{sid}", json=body, headers=auth_headers)
        assert saved.status_code == 200, saved.text
        assert _stored(sid) == {"url": SECRET_LINK, "file_name": "ventas.csv"}
        assert "TOKEN" not in saved.text

    def test_a_new_link_replaces_the_stored_one(self, client, auth_headers):
        sid = _new_drop(client, auth_headers).json()["data"]["id"]
        other = "https://files.example.org/a.csv?k=1"
        assert client.patch(f"{DROPS}/{sid}", json={"config": {"url": other}},
                            headers=auth_headers).status_code == 200
        assert _stored(sid)["url"] == other

    def test_the_mask_of_another_link_is_refused_not_stored(self, client, auth_headers):
        sid = _new_drop(client, auth_headers).json()["data"]["id"]
        resp = client.patch(f"{DROPS}/{sid}", json={"config": {"url": "https://other.example.com/***"}},
                            headers=auth_headers)
        assert resp.status_code == 400 and resp.json()["error_code"] == "file_drop_config_invalid"
        assert _stored(sid)["url"] == SECRET_LINK

    @pytest.mark.parametrize("url", ["https://user:pass@erp.example.com/x.csv",
                                     "https://token@erp.example.com/x.csv"])
    def test_credentials_inside_the_link_are_refused(
            self, client, auth_headers, test_tenant, url):
        resp = _new_drop(client, auth_headers, url)
        assert resp.status_code == 400, resp.text
        assert resp.json()["error_params"]["field"] == "url"
        assert query("SELECT 1 FROM file_drop_sources WHERE tenant_id = %s",
                     (test_tenant["id"],)) == []


# ── So does a webhook URL ────────────────────────────────────────────────────

SLACK = "https://hooks.slack.com/services/T0/B0/HOOK-TOKEN"


@pytest.fixture
def _no_webhook_network(monkeypatch):
    monkeypatch.setattr(hooks.network, "resolve_allowed", lambda *a, **k: [])
    monkeypatch.setattr(hooks, "kick", lambda: None)


@pytest.mark.usefixtures("_no_webhook_network")
class TestWebhookUrlIsMaskedBelowAnalyst:

    def _create(self, client, headers):
        made = client.post(HOOKS, json={"url": SLACK, "events": ["job.failed"]}, headers=headers)
        assert made.status_code == 200, made.text
        return made.json()["data"]["id"]

    def test_a_viewer_sees_the_host_an_analyst_and_an_admin_the_whole_url(
            self, client, auth_headers, analyst_headers, viewer_headers):
        hid = self._create(client, analyst_headers)
        seen = client.get(HOOKS, headers=viewer_headers)
        assert "HOOK-TOKEN" not in seen.text
        assert seen.json()["data"][0]["url"] == "https://hooks.slack.com/***"
        for headers in (analyst_headers, auth_headers):
            assert client.get(HOOKS, headers=headers).json()["data"][0]["url"] == SLACK
        assert query_one("SELECT url FROM webhooks WHERE id = %s", (hid,))["url"] == SLACK

    @pytest.mark.parametrize("scope,shown", [("read", "https://hooks.slack.com/***"),
                                             ("write", SLACK)])
    def test_a_read_key_sees_the_host_and_a_write_key_the_whole_url(
            self, client, auth_headers, analyst_headers, scope, shown):
        self._create(client, analyst_headers)
        key = client.post("/api/v1/api-keys", json={"name": f"k-{scope}", "scope": scope},
                          headers=auth_headers).json()["data"]["key"]
        listed = client.get(HOOKS, headers={"Authorization": f"Bearer {key}"})
        assert listed.status_code == 200, listed.text
        assert listed.json()["data"][0]["url"] == shown

    def test_creating_one_logs_the_host_only(self, client, analyst_headers, caplog):
        with caplog.at_level(logging.INFO):
            self._create(client, analyst_headers)
        text = "\n".join(r.getMessage() for r in caplog.records)
        assert "hooks.slack.com" in text and "HOOK-TOKEN" not in text


# ── A placeholder signing key never reaches production ───────────────────────

def _settings(key, environment="production"):
    return Settings(_env_file=None, secret_key=key, environment=environment, testing_mode=False,
                    database_url="postgresql://u:p@localhost/db", frontend_url="https://x.example")


class TestSecretKeyFloor:

    @pytest.mark.offline
    @pytest.mark.parametrize("key", [
        "", "   ", "short-key-123", "change-me-to-a-long-random-string",
        "CHANGE-ME-to-a-long-random-string", "ci-secret-not-used-in-production", "changeme" * 5,
    ])
    def test_production_refuses_a_placeholder_or_a_tiny_key_without_printing_it(self, key):
        with pytest.raises(Exception, match="SECRET_KEY") as e:
            _settings(key)
        assert not key.strip() or key not in str(e.value)

    @pytest.mark.offline
    def test_production_boots_with_a_long_random_key(self):
        import secrets
        for key in (secrets.token_hex(32), secrets.token_urlsafe(32), "x" * 32):
            assert _settings(key).secret_key == key

    @pytest.mark.offline
    def test_a_short_but_not_tiny_key_boots_and_warns_without_printing_it(self, caplog):
        key = "q8Zr2mT0vLp6Xw1Ks4"   # 18 characters
        with caplog.at_level(logging.WARNING):
            assert _settings(key).secret_key == key
        text = "\n".join(r.getMessage() for r in caplog.records)
        assert "SECRET_KEY" in text and key not in text

    @pytest.mark.offline
    @pytest.mark.parametrize("environment", ["development", "staging", "test"])
    def test_elsewhere_the_placeholder_still_boots(self, environment):
        assert _settings("change-me-to-a-long-random-string", environment).environment == environment


# ── Where a file lives on the server is nobody's business ────────────────────

CSV = b"fecha,sku,cantidad\n2026-01-01,A,1\n2026-01-02,A,2\n"


class TestNoServerPathInDatasetResponses:

    def test_datasets_and_data_sources_do_not_carry_file_path(
            self, client, analyst_headers, viewer_headers, test_session):
        def up(path, name):
            return client.post(path, headers=analyst_headers,
                               files={"file": (name, io.BytesIO(CSV), "text/csv")})

        made = up("/api/v1/data-sources/file", "a.csv")
        assert made.status_code in (200, 201), made.text
        dsid = made.json()["data"]["id"]
        stored = query_one("SELECT file_path FROM datasets WHERE id = %s", (dsid,))["file_path"]
        assert os.path.exists(stored)

        answers = [
            made,
            up("/api/v1/datasets", "b.csv"),
            client.patch(f"/api/v1/data-sources/{dsid}", json={"name": "Renombrado"},
                         headers=analyst_headers),
            up(f"/api/v1/data-sources/{dsid}/file", "c.csv"),
            up(f"/api/v1/data-sources/{dsid}/append", "d.csv"),
            client.post(f"/api/v1/data-sources/{dsid}/save-as-new", headers=analyst_headers,
                        json={"name": "copia", "columns": ["sku"], "rows": [{"sku": "A"}]}),
            up(f"/api/v1/sessions/{test_session['id']}/upload", "e.csv"),
        ] + [client.get(path, headers=viewer_headers) for path in (
            "/api/v1/datasets", f"/api/v1/datasets/{dsid}",
            "/api/v1/data-sources", f"/api/v1/data-sources/{dsid}")]
        for r in answers:
            assert r.status_code in (200, 201), f"{r.request.url}: {r.text}"
            assert "file_path" not in r.text, str(r.request.url)
        # Reading the data still works: the path is hidden, not lost.
        prev = client.get(f"/api/v1/data-sources/{dsid}/preview", headers=viewer_headers)
        assert prev.status_code == 200 and prev.json()["data"]["rows"]


# ── /health is public: codes, never the text of an exception ─────────────────

class TestHealthShowsCodesOnly:

    @pytest.mark.parametrize("stored,shown", [
        ("OperationalError: connection to server at 10.0.0.5 failed", "unexpected_error"),
        ("missed_beyond_catchup_window", "missed_beyond_catchup_window"),
        ("send_failed:1/2", "send_failed:1/2"),
        ("RuntimeError", "RuntimeError"),
        (None, None),
    ])
    def test_the_error_of_a_loop_is_a_code(self, client, stored, shown):
        from backend.workers import loop_state
        loop = loop_state.OPERATOR_DIGEST
        saved = query_one("SELECT * FROM system_loop_runs WHERE loop = %s", (loop,))
        try:
            loop_state.mark_run(loop, datetime.now(timezone.utc),
                                status=loop_state.STATUS_FAILED, error=stored)
            answer = client.get("/health")
            row = next(x for x in answer.json()["loops"] if x["loop"] == loop)
            assert row["last_error"] == shown
            assert "10.0.0.5" not in answer.text
        finally:
            execute("DELETE FROM system_loop_runs WHERE loop = %s", (loop,))
            if saved:
                execute("""INSERT INTO system_loop_runs (loop, last_boundary, last_run_at,
                               last_status, last_error) VALUES (%s, %s, %s, %s, %s)""",
                        (loop, saved["last_boundary"], saved["last_run_at"],
                         saved["last_status"], saved["last_error"]))


# ── The generated key file is never readable by others, not even briefly ─────

class TestInstanceKeyFile:

    @pytest.fixture(autouse=True)
    def _no_env_key(self, monkeypatch, tmp_path):
        from backend.service_config import crypto
        monkeypatch.setattr("backend.config.settings.integrations_secret_key", "")
        monkeypatch.setattr("backend.config.settings.storage_path", tmp_path)
        crypto.reset_cache()
        yield
        crypto.reset_cache()

    def test_it_is_created_exclusively_with_owner_only_mode(self, monkeypatch):
        from backend.service_config import crypto
        opened = []
        real = os.open

        def spy(path, flags, mode=0o777, **kw):
            if str(path).endswith(crypto.KEY_FILENAME):
                opened.append((flags, mode))
            return real(path, flags, mode, **kw)

        monkeypatch.setattr(os, "open", spy)
        assert crypto.active_key()
        assert len(opened) == 1
        flags, mode = opened[0]
        assert flags & os.O_EXCL and flags & os.O_CREAT and mode == 0o600

    def test_a_process_that_lost_the_race_uses_the_key_of_the_winner(self, monkeypatch, tmp_path):
        from cryptography.fernet import Fernet
        from backend.service_config import crypto
        winner = Fernet.generate_key().decode()
        real = os.open

        def other_process_first(path, flags, mode=0o777, **kw):
            if str(path).endswith(crypto.KEY_FILENAME) and flags & os.O_CREAT:
                monkeypatch.setattr(os, "open", real)
                (tmp_path / crypto.KEY_FILENAME).write_text(winner, encoding="utf-8")
            return real(path, flags, mode, **kw)

        monkeypatch.setattr(os, "open", other_process_first)
        assert crypto.active_key() == winner
        assert (tmp_path / crypto.KEY_FILENAME).read_text(encoding="utf-8") == winner

    def test_an_empty_file_is_still_replaced(self, tmp_path):
        from backend.service_config import crypto
        (tmp_path / crypto.KEY_FILENAME).write_text("", encoding="utf-8")
        key = crypto.active_key()
        assert key and (tmp_path / crypto.KEY_FILENAME).read_text(encoding="utf-8").strip() == key


# ── The WhatsApp code in the response is a development convenience only ──────

class TestDebugCode:

    @pytest.mark.parametrize("environment", ["staging", "production", "demo", ""])
    def test_nowhere_but_development_and_test(
            self, client, auth_headers, registered_user, monkeypatch, environment):
        monkeypatch.setattr(settings, "environment", environment)
        monkeypatch.setattr("backend.notifications.whatsapp.is_configured", lambda *_a, **_k: False)
        resp = client.post("/api/v1/users/me/whatsapp/link", headers=auth_headers,
                           json={"whatsapp_number": "+573009990031"})
        assert resp.status_code == 503 and "debug_code" not in resp.text
        assert resp.json()["error_code"] == "whatsapp_delivery_unavailable"
        # Refused before any state is touched.
        assert query_one("SELECT COUNT(*) AS n FROM pw_change_codes WHERE user_id = %s "
                         "AND purpose = 'whatsapp'", (registered_user["user"]["id"],))["n"] == 0

    @pytest.mark.parametrize("environment", ["development", "test"])
    def test_still_there_in_development_and_test(self, client, auth_headers, monkeypatch, environment):
        monkeypatch.setattr(settings, "environment", environment)
        monkeypatch.setattr("backend.notifications.whatsapp.is_configured", lambda *_a, **_k: False)
        resp = client.post("/api/v1/users/me/whatsapp/link", headers=auth_headers,
                           json={"whatsapp_number": "+573009990032"})
        assert resp.status_code == 200 and len(resp.json()["data"]["debug_code"]) == 6
