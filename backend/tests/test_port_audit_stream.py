"""Audit stream: the configuration, cursor and delivery-log routes, ported from
the Rust API. Delivery itself is `backend/audit_stream/service.py`
(`test_audit_stream.py`); here every claim is read back from `audit_streams`,
`audit_stream_deliveries` and the audit trail.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.audit_stream import destination
from backend.audit_stream import service as stream_service
from backend.db.connection import execute, query, query_one
from backend.errors import AppError

API = "/api/v1/audit-stream"
GOOD = "https://8.8.8.8/siem/in"


def code(r):
    return r.json().get("error_code")


def row(tid: str):
    return query_one("SELECT * FROM audit_streams WHERE tenant_id = %s", (tid,))


def audit_rows(tid: str, action: str) -> list[dict]:
    out = []
    for r in query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s ORDER BY created_at",
                   (tid, f"audit.{action}")):
        c = r["context"]
        out.append(json.loads(c) if isinstance(c, str) else c)
    return out


@pytest.fixture(autouse=True)
def _public_addresses_only(monkeypatch):
    from backend.config import settings
    monkeypatch.setattr(settings, "sql_sources_allow_private_hosts", False)


@pytest.fixture
def tid(test_tenant):
    return test_tenant["id"]


@pytest.fixture
def configured(client, auth_headers, tid):
    r = client.put(API, json={"url": GOOD}, headers=auth_headers)
    assert r.status_code == 200, r.text
    return r.json()["data"]


# -- Guards: admin only, never a key, never a scoped admin --------------------------

class TestGuards:
    READS = [("GET", ""), ("GET", "/deliveries")]
    WRITES = [("PUT", "", {"url": GOOD}), ("DELETE", "", None), ("POST", "/enable", None),
              ("POST", "/disable", None), ("POST", "/rotate-secret", None),
              ("POST", "/replay", {"cursor": "0:0"}), ("POST", "/test", None)]

    @pytest.mark.parametrize("who", ["analyst_headers", "viewer_headers"])
    def test_every_route_is_refused_to_non_admins_and_writes_nothing(self, client, who, tid, request):
        h = request.getfixturevalue(who)
        for method, path, *body in [(m, p, None) for m, p in self.READS] + self.WRITES:
            r = client.request(method, API + path, json=(body[0] if body else None), headers=h)
            assert r.status_code == 403 and code(r) == "role_not_permitted", (method, path)
        assert row(tid) is None

    def test_no_token_is_401(self, client):
        assert client.get(API).status_code == 401
        assert client.put(API, json={"url": GOOD}).status_code == 401

    def test_an_api_key_never_reaches_the_stream(self, client, auth_headers, tid):
        r = client.post("/api/v1/api-keys", json={"name": "k", "scope": "write"}, headers=auth_headers)
        if r.status_code not in (200, 201):
            pytest.skip("key minting unavailable here")
        d = r.json()["data"]
        h = {"Authorization": f"Bearer {d.get('key') or d.get('api_key') or d.get('token')}"}
        r = client.get(API, headers=h)
        assert r.status_code == 403 and code(r) == "api_key_route_not_exposed"
        r = client.put(API, json={"url": GOOD}, headers=h)
        assert r.status_code == 403 and row(tid) is None

    def test_an_admin_limited_to_some_warehouses_is_refused(self, client, auth_headers, registered_user, tid):
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
                ("[]", registered_user["user"]["id"]))
        r = client.get(API, headers=auth_headers)
        assert r.status_code == 403 and code(r) == "warehouse_scope_company_totals"
        r = client.get(f"{API}/deliveries", headers=auth_headers)
        assert r.status_code == 403 and code(r) == "warehouse_scope_company_totals"
        r = client.put(API, json={"url": GOOD}, headers=auth_headers)
        assert r.status_code == 403 and code(r) == "warehouse_scope_company_totals"
        assert row(tid) is None


# -- GET / PUT / DELETE ----------------------------------------------------------------

class TestConfig:
    def test_unconfigured(self, client, auth_headers):
        r = client.get(API, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"configured": False}

    def test_first_put_creates_shows_the_secret_once_and_starts_at_the_head(self, client, auth_headers,
                                                                              registered_user, tid):
        r = client.put(API, json={"url": GOOD, "batch_size": 100}, headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        secret = d["secret"]
        assert len(secret) == 64 and int(secret, 16) >= 0
        assert d["configured"] is True and d["host"] == "8.8.8.8" and d["url"] == GOOD
        assert d["enabled"] is True and d["batch_size"] == 100 and d["delivered_records"] == 0
        assert d["pending_records"] == 0 and d["pending_capped"] is False and d["lag_seconds"] is None
        assert d["test_pending"] is False and "secret_rotated_at" in d
        s = row(tid)
        assert s["secret"] == secret and s["url"] == GOOD and s["batch_size"] == 100
        assert s["created_by"] == registered_user["user"]["id"] and s["enabled"] is True
        assert d["cursor"] == f"{s['cursor_xid']}:{s['cursor_seq']}"
        # a new destination does not flood the SIEM with history: it starts at the head
        assert s["cursor_xid"] > 0
        aud = audit_rows(tid, "audit_stream.configured")
        assert len(aud) == 1 and aud[0]["target_label"] == "8.8.8.8"
        assert aud[0]["after"] == {"host": "8.8.8.8", "batch_size": 100, "created": True}
        # the secret is never read back
        again = client.get(API, headers=auth_headers).json()["data"]
        assert "secret" not in again and secret not in json.dumps(again)

    def test_default_batch_size(self, client, auth_headers, tid):
        client.put(API, json={"url": GOOD}, headers=auth_headers)
        assert row(tid)["batch_size"] == 500

    def test_a_second_put_changes_what_was_given_and_shows_no_secret(self, client, auth_headers, configured, tid):
        execute("UPDATE audit_streams SET consecutive_failures = 4, failure_days = 2, last_error = 'boom', "
                "last_failure_on = CURRENT_DATE, next_attempt_at = NOW() + interval '1 day', enabled = FALSE, "
                "disabled_reason = 'failing_for_days' WHERE tenant_id = %s", (tid,))
        secret = row(tid)["secret"]
        r = client.put(API, json={"url": "https://1.1.1.1/new"}, headers=auth_headers)
        assert r.status_code == 200 and "secret" not in r.json()["data"]
        s = row(tid)
        assert s["url"] == "https://1.1.1.1/new" and s["secret"] == secret and s["batch_size"] == 500
        # the old destination's failure history says nothing about the new one; tried at once
        assert (s["consecutive_failures"], s["failure_days"], s["last_error"], s["last_failure_on"]) == (0, 0, None, None)
        assert s["next_attempt_at"] <= datetime.now(timezone.utc) + timedelta(seconds=5)
        # but it does not turn a disabled stream back on
        assert s["enabled"] is False and s["disabled_reason"] == "failing_for_days"
        aud = audit_rows(tid, "audit_stream.configured")
        assert aud[-1]["after"]["created"] is False and aud[-1]["target_label"] == "1.1.1.1"

    def test_batch_size_only_keeps_the_url_and_the_failure_state(self, client, auth_headers, configured, tid):
        execute("UPDATE audit_streams SET consecutive_failures = 3 WHERE tenant_id = %s", (tid,))
        r = client.put(API, json={"batch_size": 7}, headers=auth_headers)
        assert r.status_code == 200
        s = row(tid)
        assert (s["url"], s["batch_size"], s["consecutive_failures"]) == (GOOD, 7, 3)

    def test_first_put_needs_a_url(self, client, auth_headers, tid):
        r = client.put(API, json={"batch_size": 5}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "validation_error"
        assert r.json()["detail"][0]["loc"][-1] == "url" and r.json()["detail"][0]["type"] == "missing"
        assert row(tid) is None

    @pytest.mark.parametrize("body", [
        {"url": GOOD, "batch_size": 0}, {"url": GOOD, "batch_size": 1001}, {"url": GOOD, "batch_size": "5"},
        {"url": GOOD, "batch_size": 1.5}, {"url": GOOD, "batch_size": True}, {"url": 5}, {"url": ""},
        {"url": None}, {"url": "x" * 2049},
    ])
    def test_invalid_bodies(self, client, auth_headers, tid, body):
        r = client.put(API, json=body, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "validation_error", body
        assert row(tid) is None

    def test_batch_size_error_types(self, client, auth_headers):
        r = client.put(API, json={"url": GOOD, "batch_size": 0}, headers=auth_headers)
        assert r.json()["detail"][0]["type"] == "greater_than_equal"
        r = client.put(API, json={"url": GOOD, "batch_size": 1001}, headers=auth_headers)
        assert r.json()["detail"][0]["type"] == "less_than_equal"
        r = client.put(API, json={"url": GOOD, "batch_size": "5"}, headers=auth_headers)
        assert r.json()["detail"][0]["type"] == "int_type"

    @pytest.mark.parametrize("url,ecode", [
        ("http://8.8.8.8/x", "audit_stream_url_invalid"),
        ("https://user:pw@8.8.8.8/x", "audit_stream_url_invalid"),
        ("https://8.8.8.8:0/x", "audit_stream_url_invalid"),
        ("not a url", "audit_stream_url_invalid"),
        ("https://169.254.169.254/latest", "audit_stream_host_forbidden"),
        ("https://[fe80::1]/x", "audit_stream_host_forbidden"),
        ("https://10.0.0.5/in", "audit_stream_host_not_allowed"),
        ("https://127.0.0.1/in", "audit_stream_host_not_allowed"),
        ("https://nonexistent-host.invalid/in", "audit_stream_host_unresolvable"),
    ])
    def test_the_destination_is_checked_at_save_time(self, client, auth_headers, tid, url, ecode):
        r = client.put(API, json={"url": url}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == ecode, r.text
        assert row(tid) is None

    def test_a_private_address_is_allowed_when_the_installation_says_so(self, client, auth_headers, tid, monkeypatch):
        from backend.config import settings
        monkeypatch.setattr(settings, "sql_sources_allow_private_hosts", True)
        assert client.put(API, json={"url": "https://10.0.0.5/in"}, headers=auth_headers).status_code == 200
        r = client.put(API, json={"url": "https://169.254.169.254/x"}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "audit_stream_host_forbidden"
        assert row(tid)["url"] == "https://10.0.0.5/in"

    def test_delete_removes_destination_and_its_log(self, client, auth_headers, configured, tid):
        execute("INSERT INTO audit_stream_deliveries (tenant_id, kind, status, records) VALUES (%s, 'batch', 'delivered', 1)", (tid,))
        r = client.delete(API, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"deleted": True}
        assert row(tid) is None
        assert query_one("SELECT COUNT(*) AS n FROM audit_stream_deliveries WHERE tenant_id = %s", (tid,))["n"] == 0
        assert audit_rows(tid, "audit_stream.deleted")[0]["target_label"] == "8.8.8.8"
        r = client.delete(API, headers=auth_headers)
        assert r.status_code == 404 and code(r) == "audit_stream_not_configured"

    def test_another_tenants_stream_is_never_touched(self, client, auth_headers, configured, tid):
        from backend.tenants.service import create_tenant
        other = create_tenant(f"pytest-{uuid4().hex[:10]}")
        try:
            execute("INSERT INTO audit_streams (tenant_id, url, secret) VALUES (%s, 'https://9.9.9.9/x', 's')", (other["id"],))
            execute("INSERT INTO audit_stream_deliveries (tenant_id, kind, status) VALUES (%s, 'batch', 'failed')", (other["id"],))
            client.delete(API, headers=auth_headers)
            assert row(other["id"])["url"] == "https://9.9.9.9/x"
            assert query_one("SELECT COUNT(*) AS n FROM audit_stream_deliveries WHERE tenant_id = %s", (other["id"],))["n"] == 1
            assert client.get(API, headers=auth_headers).json()["data"] == {"configured": False}
        finally:
            execute("DELETE FROM audit_streams WHERE tenant_id = %s", (other["id"],))
            execute("DELETE FROM audit_stream_deliveries WHERE tenant_id = %s", (other["id"],))
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))

    def test_lag_and_pending_show_a_backlog(self, client, auth_headers, configured, tid, registered_user):
        for i in range(3):
            execute("INSERT INTO activity_logs (id, tenant_id, user_id, action, created_at) "
                    "VALUES (%s, %s, %s, 'x.y', NOW() - interval '2 minutes')",
                    (f"act-{uuid4().hex[:10]}", tid, registered_user["user"]["id"]))
        execute("UPDATE activity_logs SET created_at = NOW() - interval '2 minutes' "
                "WHERE tenant_id = %s AND stream_xid IS NOT NULL", (tid,))
        d = client.get(API, headers=auth_headers).json()["data"]
        assert d["pending_records"] >= 3 and 100 <= d["lag_seconds"] < 400


# -- enable / disable / rotate / test ----------------------------------------------------------

class TestActions:
    @pytest.mark.parametrize("path", ["/enable", "/disable", "/rotate-secret", "/test"])
    def test_not_configured_is_404(self, client, auth_headers, path):
        r = client.post(API + path, headers=auth_headers)
        assert r.status_code == 404 and code(r) == "audit_stream_not_configured"

    def test_disable_then_enable(self, client, auth_headers, configured, tid):
        r = client.post(f"{API}/disable", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["enabled"] is False
        s = row(tid)
        assert s["enabled"] is False and s["disabled_reason"] == "manual" and s["disabled_at"] is not None
        first_at = s["disabled_at"]
        client.post(f"{API}/disable", headers=auth_headers)
        assert row(tid)["disabled_at"] == first_at  # already off keeps its time
        execute("UPDATE audit_streams SET consecutive_failures = 5, failure_days = 2, last_error = 'x' WHERE tenant_id = %s", (tid,))
        r = client.post(f"{API}/enable", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["enabled"] is True
        s = row(tid)
        assert (s["enabled"], s["disabled_reason"], s["disabled_at"], s["consecutive_failures"],
                s["failure_days"], s["last_error"]) == (True, None, None, 0, 0, None)
        assert len(audit_rows(tid, "audit_stream.disabled")) == 2
        assert len(audit_rows(tid, "audit_stream.enabled")) == 1

    def test_an_auto_disable_keeps_its_reason_through_a_manual_disable(self, client, auth_headers, configured, tid):
        execute("UPDATE audit_streams SET enabled = FALSE, disabled_at = NOW(), disabled_reason = 'failing_for_days' "
                "WHERE tenant_id = %s", (tid,))
        client.post(f"{API}/disable", headers=auth_headers)
        assert row(tid)["disabled_reason"] == "failing_for_days"

    def test_rotate_secret_returns_it_once_and_stores_it(self, client, auth_headers, configured, tid):
        old = row(tid)["secret"]
        r = client.post(f"{API}/rotate-secret", headers=auth_headers)
        assert r.status_code == 200
        new = r.json()["data"]["secret"]
        s = row(tid)
        assert new != old and len(new) == 64 and s["secret"] == new and s["secret_rotated_at"] is not None
        assert "secret" not in client.get(API, headers=auth_headers).json()["data"]
        assert len(audit_rows(tid, "audit_stream.secret_rotated")) == 1

    def test_test_queues_one_signed_record_for_the_loop(self, client, auth_headers, configured, tid):
        execute("UPDATE audit_streams SET next_attempt_at = NOW() + interval '1 hour' WHERE tenant_id = %s", (tid,))
        r = client.post(f"{API}/test", headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"queued": True}
        s = row(tid)
        assert s["test_requested_at"] is not None and s["next_attempt_at"] <= datetime.now(timezone.utc) + timedelta(seconds=5)
        assert client.get(API, headers=auth_headers).json()["data"]["test_pending"] is True
        assert len(audit_rows(tid, "audit_stream.tested")) == 1
        # the worker loop picks exactly that request up and logs the delivery
        sent = []
        from backend.webhooks.service import Attempt
        claimed = stream_service.claim_due(tenant_id=tid)
        assert len(claimed) == 1
        outcome = stream_service.deliver_stream(claimed[0], send=lambda url, body, headers: (sent.append((url, body, headers)), Attempt(200, None))[1])
        assert outcome == "test" and len(sent) == 1
        assert json.loads(sent[0][1].decode().strip())["kind"] == "test"
        log = client.get(f"{API}/deliveries", headers=auth_headers).json()["data"]
        assert [(d["kind"], d["status"], d["records"]) for d in log] == [("test", "delivered", 1)]


# -- replay -----------------------------------------------------------------------------------------

class TestReplay:
    def _put_cursor(self, tid, xid, seq):
        execute("UPDATE audit_streams SET cursor_xid = %s, cursor_seq = %s WHERE tenant_id = %s", (xid, seq, tid))

    def test_by_cursor_moves_back_and_audits(self, client, auth_headers, configured, tid):
        self._put_cursor(tid, 500, 900)
        r = client.post(f"{API}/replay", json={"cursor": "400:100"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"cursor": "400:100", "moved": True}
        s = row(tid)
        assert (s["cursor_xid"], s["cursor_seq"]) == (400, 100)
        assert audit_rows(tid, "audit_stream.replayed")[0]["after"] == {"cursor": "400:100"}

    def test_the_same_position_is_allowed(self, client, auth_headers, configured, tid):
        self._put_cursor(tid, 500, 900)
        r = client.post(f"{API}/replay", json={"cursor": "500:900"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["moved"] is True

    def test_a_cursor_ahead_is_refused_and_nothing_moves(self, client, auth_headers, configured, tid):
        self._put_cursor(tid, 500, 900)
        for ahead in ("500:901", "501:0"):
            r = client.post(f"{API}/replay", json={"cursor": ahead}, headers=auth_headers)
            assert r.status_code == 422 and code(r) == "audit_stream_cursor_ahead"
            assert r.json()["error_params"] == {"cursor": ahead}
        s = row(tid)
        assert (s["cursor_xid"], s["cursor_seq"]) == (500, 900)
        assert audit_rows(tid, "audit_stream.replayed") == []

    def test_by_time_lands_one_step_before_the_first_row(self, client, auth_headers, configured, tid, registered_user):
        old = datetime.now(timezone.utc) - timedelta(days=3)
        execute("INSERT INTO activity_logs (id, tenant_id, user_id, action, created_at) VALUES (%s, %s, %s, 'a.b', %s)",
                (f"act-{uuid4().hex[:10]}", tid, registered_user["user"]["id"], old))
        first = query_one("SELECT stream_xid, stream_seq FROM activity_logs WHERE tenant_id = %s AND created_at >= %s "
                          "AND stream_xid IS NOT NULL ORDER BY stream_xid, stream_seq LIMIT 1",
                          (tid, old - timedelta(minutes=1)))
        self._put_cursor(tid, first["stream_xid"] + 10, 10 ** 9)
        since = (old - timedelta(hours=1)).isoformat()
        r = client.post(f"{API}/replay", json={"since": since}, headers=auth_headers)
        assert r.status_code == 200, r.text
        want = f"{first['stream_xid']}:{first['stream_seq'] - 1}"
        assert r.json()["data"] == {"cursor": want, "moved": True}
        s = row(tid)
        assert (s["cursor_xid"], s["cursor_seq"]) == (first["stream_xid"], first["stream_seq"] - 1)
        assert s["next_attempt_at"] <= datetime.now(timezone.utc) + timedelta(seconds=5)

    def test_a_date_since_after_every_row_moves_nothing(self, client, auth_headers, configured, tid):
        self._put_cursor(tid, 500, 900)
        tomorrow = (datetime.now(timezone.utc) + timedelta(days=2)).date().isoformat()
        r = client.post(f"{API}/replay", json={"since": tomorrow}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"cursor": "500:900", "moved": False}
        s = row(tid)
        assert (s["cursor_xid"], s["cursor_seq"]) == (500, 900)

    @pytest.mark.parametrize("body,reason", [
        ({}, "exactly_one"),
        ({"cursor": "1:1", "since": "2026-01-01"}, "exactly_one"),
        ({"cursor": None, "since": None}, "exactly_one"),
        ({"cursor": "nope"}, "cursor_malformed"),
        ({"cursor": "-1:2"}, "cursor_malformed"),
        ({"since": "yesterday"}, "since_malformed"),
        ({"since": "2026-13-01"}, "since_malformed"),
    ])
    def test_invalid_replays(self, client, auth_headers, configured, tid, body, reason):
        self._put_cursor(tid, 500, 900)
        r = client.post(f"{API}/replay", json=body, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "audit_stream_replay_invalid", r.text
        assert r.json()["error_params"] == {"reason": reason}
        assert (row(tid)["cursor_xid"], row(tid)["cursor_seq"]) == (500, 900)

    def test_body_validation_and_not_configured(self, client, auth_headers, tid):
        r = client.post(f"{API}/replay", json={"cursor": "x" * 65}, headers=auth_headers)
        assert r.status_code == 422 and code(r) == "validation_error"
        r = client.post(f"{API}/replay", json={"cursor": "1:1"}, headers=auth_headers)
        assert r.status_code == 404 and code(r) == "audit_stream_not_configured"


# -- deliveries ----------------------------------------------------------------------------------------------

class TestDeliveries:
    def _log(self, tid, kind, status, n=0, when=None):
        execute("INSERT INTO audit_stream_deliveries (tenant_id, kind, status, records, bytes, first_cursor, last_cursor, "
                "status_code, error, duration_ms, created_at) VALUES (%s, %s, %s, %s, 10, '1:1', '1:2', 200, NULL, 5, "
                "COALESCE(%s, NOW()))", (tid, kind, status, n, when))

    def test_newest_first_with_filters_and_limit(self, client, auth_headers, tid):
        now = datetime.now(timezone.utc)
        self._log(tid, "batch", "delivered", 3, now - timedelta(minutes=3))
        self._log(tid, "batch", "failed", 2, now - timedelta(minutes=2))
        self._log(tid, "test", "delivered", 1, now - timedelta(minutes=1))
        d = client.get(f"{API}/deliveries", headers=auth_headers).json()["data"]
        assert [(x["kind"], x["status"]) for x in d] == [("test", "delivered"), ("batch", "failed"), ("batch", "delivered")]
        assert set(d[0]) == {"id", "kind", "status", "records", "bytes", "first_cursor", "last_cursor",
                             "status_code", "error", "duration_ms", "created_at"}
        d = client.get(f"{API}/deliveries?status=failed", headers=auth_headers).json()["data"]
        assert [x["status"] for x in d] == ["failed"]
        d = client.get(f"{API}/deliveries?kind=test", headers=auth_headers).json()["data"]
        assert [x["kind"] for x in d] == ["test"]
        assert len(client.get(f"{API}/deliveries?limit=2", headers=auth_headers).json()["data"]) == 2
        for q in ("?limit=0", "?limit=201", "?status=weird", "?kind=weird", "?limit=abc"):
            r = client.get(f"{API}/deliveries{q}", headers=auth_headers)
            assert r.status_code == 422 and code(r) == "validation_error", q

    def test_only_this_tenants_log(self, client, auth_headers, tid):
        from backend.tenants.service import create_tenant
        other = create_tenant(f"pytest-{uuid4().hex[:10]}")
        try:
            self._log(other["id"], "batch", "failed", 9)
            assert client.get(f"{API}/deliveries", headers=auth_headers).json()["data"] == []
        finally:
            execute("DELETE FROM audit_stream_deliveries WHERE tenant_id = %s", (other["id"],))
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


# -- The URL / cursor / since parsers ---------------------------------------------------------------------------

class TestParsers:
    @pytest.mark.parametrize("url,want", [
        ("https://siem.example.com/in", ("siem.example.com", 443)),
        ("HTTPS://SIEM.Example.com:8443/x?y=1#z", ("siem.example.com", 8443)),
        ("https://[2606:4700::1111]:444/p", ("2606:4700::1111", 444)),
        ("https://h.example.com", ("h.example.com", 443)),
        ("https://h.example.com?q", ("h.example.com", 443)),
    ])
    def test_valid_urls(self, url, want):
        assert destination.parse_https(url) == want

    @pytest.mark.parametrize("bad", [
        "http://a.com/", "ftp://a.com", "a.com", "", "https://", "https:///x", "https://user@a.com/",
        "https://user:pw@a.com/", "https://a.com:0/", "https://a.com:99999/", "https://a.com:x/",
        "https://a.com:/", "https://a.com\\@b.com/", "https://a.com /x", "https://a.com/\n", "https://[::1/x",
        "https://[::1]x/", "https://a.com@b.com/", "https://exämple.com/", "https://a.com/" + "x" * 2048,
    ])
    def test_refused_urls(self, bad):
        with pytest.raises(AppError) as e:
            destination.parse_https(bad)
        assert e.value.code == "audit_stream_url_invalid" and e.value.status_code == 422

    def test_since_accepts_a_date_or_an_rfc3339_instant(self):
        assert destination.parse_since("2026-10-01").isoformat() == "2026-10-01T00:00:00+00:00"
        assert destination.parse_since("2026-10-01T12:30:00Z").isoformat() == "2026-10-01T12:30:00+00:00"
        assert destination.parse_since("2026-10-01T12:30:00-05:00").isoformat() == "2026-10-01T17:30:00+00:00"
        assert destination.parse_since("2026-10-01T12:30:00.123456789Z").microsecond == 123456
        for bad in ["", "yesterday", "2026-13-01", "2026-10-01 12:00", "1696118400"]:
            assert destination.parse_since(bad) is None, bad
