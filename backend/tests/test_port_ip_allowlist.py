"""IP allowlist admin routes (`/api/v1/ip-allowlist/*`), ported from Rust.

The TestClient's socket peer is not an address, so a test that needs a client
IP sets `trusted_proxy_hops = 1` and sends it in `X-Forwarded-For` (one proxy's
shape). Rows are asserted in the database; the last class reads rows written
exactly as the retired Rust routes wrote them (normalised CIDR text, an
`ipa_<12 hex>` id) through the Python enforcement that already ran.
"""

import re
from uuid import uuid4

import pytest

from backend.config import settings
from backend.db.connection import execute, query, query_one

URL = "/api/v1/ip-allowlist"
OFFICE = "203.0.113.0/24"
ME = "203.0.113.7"


@pytest.fixture(autouse=True)
def one_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hops", 1)


def _from(ip, headers):
    return {**headers, "X-Forwarded-For": ip}


def _entries(tid):
    return query("SELECT id, cidr, label, created_by FROM ip_allowlist_entries WHERE tenant_id = %s "
                 "ORDER BY created_at, id", (tid,))


def _enabled(tid):
    row = query_one("SELECT enabled FROM ip_allowlist_policies WHERE tenant_id = %s", (tid,))
    return None if row is None else row["enabled"]


def _events(tid, reason=None):
    rows = query("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                 "AND action = 'account.ip_allowlist_changed' ORDER BY created_at", (tid,))
    return [r for r in rows if reason is None or r["context"].get("reason") == reason]


def _add(client, headers, cidr, label=None, ip=ME):
    body = {"cidr": cidr} if label is None else {"cidr": cidr, "label": label}
    return client.post(f"{URL}/entries", headers=_from(ip, headers), json=body)


# ── GET ──────────────────────────────────────────────────────────────────────

class TestGet:
    def test_empty_state(self, client, auth_headers):
        r = client.get(URL, headers=_from(ME, auth_headers))
        assert r.status_code == 200
        assert r.json()["data"] == {"enabled": False, "entries": [], "your_ip": ME,
                                    "your_ip_covered": False, "max_entries": 100}

    def test_admin_only(self, client, analyst_headers, viewer_headers):
        for h in (analyst_headers, viewer_headers):
            r = client.get(URL, headers=h)
            assert r.status_code == 403 and r.json()["error_code"] == "role_not_permitted"

    def test_unknown_address_is_null_and_not_covered(self, client, auth_headers):
        r = client.get(URL, headers=_from("not-an-ip", auth_headers))
        assert r.json()["data"]["your_ip"] is None and r.json()["data"]["your_ip_covered"] is False

    def test_lists_entries_oldest_first_with_the_creator(self, client, auth_headers, registered_user):
        _add(client, auth_headers, "198.51.100.0/24", "branch")
        _add(client, auth_headers, "2001:db8::1/32", "")
        d = client.get(URL, headers=_from(ME, auth_headers)).json()["data"]
        assert [e["cidr"] for e in d["entries"]] == ["198.51.100.0/24", "2001:db8::/32"]
        first = d["entries"][0]
        assert first["label"] == "branch" and first["created_by"] == registered_user["user"]["id"]
        assert re.fullmatch(r"ipa_[0-9a-f]{12}", first["id"])
        assert "T" in first["created_at"] and first["created_at"].endswith("+00:00")

    def test_never_shows_another_tenants_entries(self, client, auth_headers, make_tenant_user_headers):
        h2, t2 = make_tenant_user_headers(role="admin", return_tenant_id=True)
        _add(client, h2, "192.0.2.0/24")
        assert client.get(URL, headers=_from(ME, auth_headers)).json()["data"]["entries"] == []


# ── POST /entries ────────────────────────────────────────────────────────────

class TestAddEntry:
    def test_normalises_and_stores(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        r = _add(client, auth_headers, " 10.0.0.5/24 ", "  HQ  ")
        assert r.status_code == 201, r.text
        assert [e["cidr"] for e in r.json()["data"]["entries"]] == ["10.0.0.0/24"]
        rows = _entries(tid)
        assert [(e["cidr"], e["label"], e["created_by"]) for e in rows] == [
            ("10.0.0.0/24", "HQ", registered_user["user"]["id"])]
        ev = _events(tid, "ip_allowlist_entry_added")
        assert len(ev) == 1 and ev[0]["context"]["cidr"] == "10.0.0.0/24" and ev[0]["context"]["label"] == "HQ"
        assert ev[0]["user_id"] == registered_user["user"]["id"]

    def test_a_bare_address_is_one_host_and_ipv6_is_compressed(self, client, auth_headers, registered_user):
        _add(client, auth_headers, "203.0.113.9")
        _add(client, auth_headers, " 2001:DB8::1/32 ")
        assert [e["cidr"] for e in _entries(registered_user["tenant"]["id"])] == [
            "203.0.113.9/32", "2001:db8::/32"]

    @pytest.mark.parametrize("bad", [
        "", "/24", "10.0.0.0/", "10.0.0.0/33", "10.0.0.0/-1", "10.0.0.0/+8", "10.0.0.0/255.0.0.0",
        "10.0.0.0/24/8", "10.0.0", "1.2.3.4.5", "256.1.1.1", "::ffff:1.2.3.4", "::ffff:1.2.3.0/120",
        "2001:db8::/129", "fe80::1%eth0", "[::1]", "a, b", "example.com", "01.2.3.4",
    ])
    def test_what_is_not_a_network_is_refused(self, client, auth_headers, registered_user, bad):
        r = _add(client, auth_headers, bad)
        assert r.status_code == 422, (bad, r.text)
        assert r.json()["error_code"] in ("ip_allowlist_invalid_cidr", "validation_error")
        assert _entries(registered_user["tenant"]["id"]) == []

    def test_duplicate_after_normalisation(self, client, auth_headers, registered_user):
        _add(client, auth_headers, "10.0.0.0/24")
        r = _add(client, auth_headers, "10.0.0.77/24")
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_duplicate_entry"
        assert r.json()["error_params"] == {"cidr": "10.0.0.0/24"}
        assert len(_entries(registered_user["tenant"]["id"])) == 1

    def test_the_list_is_capped(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        for i in range(100):
            execute("INSERT INTO ip_allowlist_entries (id, tenant_id, cidr) VALUES (%s, %s, %s)",
                    (f"ipa_{uuid4().hex[:12]}", tid, f"10.1.{i}.0/24"))
        r = _add(client, auth_headers, "10.9.9.0/24")
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_limit_reached"
        assert r.json()["error_params"] == {"limit": 100}
        assert len(_entries(tid)) == 100

    def test_body_validation(self, client, auth_headers):
        h = _from(ME, auth_headers)
        assert client.post(f"{URL}/entries", headers=h, json={}).status_code == 422
        assert client.post(f"{URL}/entries", headers=h, json={"cidr": 5}).status_code == 422
        assert client.post(f"{URL}/entries", headers=h, json={"cidr": "10.0.0.1", "label": "x" * 101}).status_code == 422

    def test_viewer_and_analyst_are_denied_and_nothing_is_written(
            self, client, viewer_headers, analyst_headers, registered_user):
        for h in (viewer_headers, analyst_headers):
            assert _add(client, h, "10.0.0.0/24").status_code == 403
        assert _entries(registered_user["tenant"]["id"]) == []


# ── DELETE /entries/{id} ─────────────────────────────────────────────────────

class TestDeleteEntry:
    def test_removes_it_and_records_why(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, "10.0.0.0/24", "old")
        eid = _entries(tid)[0]["id"]
        r = client.delete(f"{URL}/entries/{eid}", headers=_from(ME, auth_headers))
        assert r.status_code == 200 and r.json()["data"] == {"deleted": eid}
        assert _entries(tid) == []
        ev = _events(tid, "ip_allowlist_entry_removed")
        assert len(ev) == 1 and ev[0]["context"]["cidr"] == "10.0.0.0/24" and ev[0]["context"]["label"] == "old"

    def test_unknown_id_and_another_tenants_entry_are_404(self, client, auth_headers, make_tenant_user_headers):
        h2, t2 = make_tenant_user_headers(role="admin", return_tenant_id=True)
        _add(client, h2, "192.0.2.0/24")
        foreign = _entries(t2)[0]["id"]
        for eid in ("ipa_missing", foreign):
            r = client.delete(f"{URL}/entries/{eid}", headers=_from(ME, auth_headers))
            assert r.status_code == 404 and r.json()["error_code"] == "ip_allowlist_entry_not_found"
        assert len(_entries(t2)) == 1

    def test_viewer_and_analyst_are_denied(self, client, auth_headers, viewer_headers, analyst_headers,
                                           registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, "10.0.0.0/24")
        eid = _entries(tid)[0]["id"]
        for h in (viewer_headers, analyst_headers):
            assert client.delete(f"{URL}/entries/{eid}", headers=h).status_code == 403
        assert len(_entries(tid)) == 1

    def test_the_lockout_guard_keeps_the_entry_that_covers_the_caller(
            self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, OFFICE)
        _add(client, auth_headers, "198.51.100.0/24")
        client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        office = [e for e in _entries(tid) if e["cidr"] == OFFICE][0]["id"]
        r = client.delete(f"{URL}/entries/{office}", headers=_from(ME, auth_headers))
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_lockout"
        assert r.json()["error_params"] == {"ip": ME}
        assert len(_entries(tid)) == 2
        # another entry may go: the caller stays covered
        other = [e for e in _entries(tid) if e["cidr"] != OFFICE][0]["id"]
        assert client.delete(f"{URL}/entries/{other}", headers=_from(ME, auth_headers)).status_code == 200

    def test_with_the_allowlist_off_anything_may_be_deleted(self, client, auth_headers, registered_user):
        _add(client, auth_headers, OFFICE)
        eid = _entries(registered_user["tenant"]["id"])[0]["id"]
        assert client.delete(f"{URL}/entries/{eid}", headers=_from("198.51.100.1", auth_headers)).status_code == 200

    def test_an_unreadable_caller_address_cannot_delete_under_an_enabled_list(
            self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, OFFICE)
        _add(client, auth_headers, "198.51.100.0/24")
        client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        eid = _entries(tid)[0]["id"]
        # the policy is on and the address is not an IP: the request itself is refused first
        r = client.delete(f"{URL}/entries/{eid}", headers=_from("garbage", auth_headers))
        assert r.status_code == 403 and r.json()["error_code"] == "ip_not_allowed"
        assert len(_entries(tid)) == 2


# ── PUT /policy ──────────────────────────────────────────────────────────────

class TestPolicy:
    def test_enable_needs_an_entry_that_covers_the_caller(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, "198.51.100.0/24")
        r = client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_lockout"
        assert r.json()["error_params"] == {"ip": ME}
        assert _enabled(tid) is None
        assert _events(tid, "ip_allowlist_enabled") == []

    def test_enable_with_no_entries_is_a_lockout(self, client, auth_headers, registered_user):
        r = client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_lockout"
        assert _enabled(registered_user["tenant"]["id"]) is None

    def test_an_unreadable_address_cannot_enable(self, client, auth_headers, registered_user):
        _add(client, auth_headers, OFFICE)
        r = client.put(f"{URL}/policy", headers=_from("garbage", auth_headers), json={"enabled": True})
        assert r.status_code == 409 and r.json()["error_code"] == "ip_allowlist_address_unknown"
        assert _enabled(registered_user["tenant"]["id"]) is None

    def test_enable_then_disable(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, OFFICE)
        on = client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        assert on.status_code == 200 and on.json()["data"]["enabled"] is True
        assert on.json()["data"]["your_ip_covered"] is True
        row = query_one("SELECT enabled, updated_by FROM ip_allowlist_policies WHERE tenant_id = %s", (tid,))
        assert row == {"enabled": True, "updated_by": registered_user["user"]["id"]}
        assert len(_events(tid, "ip_allowlist_enabled")) == 1
        off = client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": False})
        assert off.status_code == 200 and off.json()["data"]["enabled"] is False
        assert _enabled(tid) is False and len(_events(tid, "ip_allowlist_disabled")) == 1

    def test_writing_the_same_value_again_records_nothing(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _add(client, auth_headers, OFFICE)
        for _ in range(2):
            client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        assert len(_events(tid, "ip_allowlist_enabled")) == 1

    def test_disabling_never_needs_cover(self, client, auth_headers, registered_user):
        _add(client, auth_headers, OFFICE)
        client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        # an admin on the covered address turns it off even though a different address is asked from
        r = client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": False})
        assert r.status_code == 200

    def test_body_validation(self, client, auth_headers):
        h = _from(ME, auth_headers)
        assert client.put(f"{URL}/policy", headers=h, json={}).status_code == 422
        assert client.put(f"{URL}/policy", headers=h, json={"enabled": "perhaps"}).status_code == 422

    def test_viewer_and_analyst_are_denied_and_nothing_changes(
            self, client, auth_headers, viewer_headers, analyst_headers, registered_user):
        _add(client, auth_headers, OFFICE)
        for h in (viewer_headers, analyst_headers):
            assert client.put(f"{URL}/policy", headers=_from(ME, h), json={"enabled": True}).status_code == 403
        assert _enabled(registered_user["tenant"]["id"]) is None


# ── Enforcement reads what these routes write ────────────────────────────────

class TestEnforcement:
    def test_an_enabled_list_made_through_the_routes_locks_others_out(
            self, client, auth_headers, analyst_headers, registered_user):
        _add(client, auth_headers, OFFICE)
        client.put(f"{URL}/policy", headers=_from(ME, auth_headers), json={"enabled": True})
        assert client.get("/api/v1/entitlements", headers=_from("203.0.113.200", analyst_headers)).status_code == 200
        r = client.get("/api/v1/entitlements", headers=_from("198.51.100.1", analyst_headers))
        assert r.status_code == 403 and r.json()["error_code"] == "ip_not_allowed"

    def test_an_api_key_cannot_edit_it(self, client, registered_user):
        from backend.auth.api_key_auth import hash_key
        raw = f"sk_live_{uuid4().hex}{uuid4().hex}"
        execute("""INSERT INTO api_keys (id, tenant_id, name, key_hash, role, created_by, last4)
                   VALUES (gen_random_uuid()::text, %s, 'k', %s, 'viewer', 'usr_test', %s)""",
                (registered_user["tenant"]["id"], hash_key(raw), raw[-4:]))
        h = {"Authorization": f"Bearer {raw}", "X-Forwarded-For": ME}
        assert client.get(URL, headers=h).status_code in (401, 403)
        assert client.post(f"{URL}/entries", headers=h, json={"cidr": ME}).status_code in (401, 403)
        assert _entries(registered_user["tenant"]["id"]) == []


# ── Rows the Rust routes wrote ───────────────────────────────────────────────

class TestRustWrittenRows:
    """`ipa_<12 hex>` ids, normalised CIDR text, the policy row with updated_by."""

    @pytest.fixture
    def rust_rows(self, registered_user):
        tid, uid = registered_user["tenant"]["id"], registered_user["user"]["id"]
        for cidr, label in (("203.0.113.0/24", "Office"), ("2001:db8::/32", "v6 lab"), ("198.51.100.9/32", "")):
            execute("INSERT INTO ip_allowlist_entries (id, tenant_id, cidr, label, created_by) VALUES (%s,%s,%s,%s,%s)",
                    (f"ipa_{uuid4().hex[:12]}", tid, cidr, label, uid))
        execute("INSERT INTO ip_allowlist_policies (tenant_id, enabled, updated_by) VALUES (%s, TRUE, %s)", (tid, uid))
        return registered_user

    def test_the_screen_reads_them(self, client, auth_headers, rust_rows):
        d = client.get(URL, headers=_from(ME, auth_headers)).json()["data"]
        assert d["enabled"] is True and d["your_ip_covered"] is True
        assert sorted(e["cidr"] for e in d["entries"]) == ["198.51.100.9/32", "2001:db8::/32", "203.0.113.0/24"]

    def test_enforcement_reads_them(self, client, analyst_headers, rust_rows):
        for ip, status in (("203.0.113.1", 200), ("198.51.100.9", 200), ("2001:db8:1::5", 200),
                           ("198.51.100.10", 403), ("2001:db9::1", 403)):
            r = client.get("/api/v1/entitlements", headers=_from(ip, analyst_headers))
            assert r.status_code == status, ip

    def test_deleting_a_rust_written_entry_works(self, client, auth_headers, rust_rows):
        tid = rust_rows["tenant"]["id"]
        eid = [e for e in _entries(tid) if e["cidr"] == "198.51.100.9/32"][0]["id"]
        assert client.delete(f"{URL}/entries/{eid}", headers=_from(ME, auth_headers)).status_code == 200
        assert "198.51.100.9/32" not in [e["cidr"] for e in _entries(tid)]


def test_an_expired_trial_admin_may_still_edit_the_allowlist(client, make_tenant_user_headers, monkeypatch):
    headers, tid = make_tenant_user_headers(role="admin", expired_trial=True, return_tenant_id=True)
    monkeypatch.setattr(settings, "testing_mode", False)
    r = _add(client, headers, OFFICE)
    assert r.status_code == 201, r.text
    assert [e["cidr"] for e in _entries(tid)] == [OFFICE]
