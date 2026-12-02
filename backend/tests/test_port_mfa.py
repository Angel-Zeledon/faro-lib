"""Two-step sign-in management routes (`/api/v1/mfa/*`), ported from Rust.

Every route runs at least once, with the viewer/analyst/admin pairs the routes
define, another tenant's user as a 404, and every state change asserted in the
database. The last class is the one that protects people already enrolled:
rows written BYTE FOR BYTE as the retired Rust service wrote them (Fernet
secret under the instance key, HMAC recovery-code hashes, `last_used_step`) are
read and used by these routes and by the login that Python already served.
"""

import hashlib
import hmac
import json
from pathlib import Path
from uuid import uuid4

import pytest

from backend.auth import mfa
from backend.config import settings
from backend.db.connection import execute, query, query_one

VECTORS = json.loads(
    (Path(__file__).resolve().parents[2] / "backend-rs" / "test-vectors" / "mfa.json").read_text(encoding="utf-8")
)

BASE = "/api/v1/mfa"


# ── helpers ──────────────────────────────────────────────────────────────────

def _post(client, path, headers=None, body=None):
    return client.post(f"{BASE}{path}", headers=headers or {}, json=body)


def _enroll(client, headers):
    """begin + confirm through the routes. Returns (secret, recovery_codes)."""
    begun = _post(client, "/enroll/begin", headers, {}).json()["data"]
    code = mfa.hotp(begun["secret"], mfa.time_step())
    done = _post(client, "/enroll/confirm", headers, {"code": code})
    assert done.status_code == 200, done.text
    return begun["secret"], done.json()["data"]["recovery_codes"]


def _row(user_id):
    return query_one("SELECT * FROM user_mfa WHERE user_id = %s", (user_id,))


def _codes(user_id):
    return query("SELECT code_hash, used_at FROM user_mfa_recovery_codes WHERE user_id = %s", (user_id,))


def _events(tenant_id, action):
    return query("SELECT user_id, resource, context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                 "ORDER BY created_at", (tenant_id, action))


def _next_code(secret, offset=1):
    """A valid code on a step later than any used so far (steps are single use)."""
    return mfa.hotp(secret, mfa.time_step() + offset)


@pytest.fixture(autouse=True)
def instance_key(monkeypatch):
    """The key Rust reads (`INTEGRATIONS_SECRET_KEY`) is set for every test here."""
    from cryptography.fernet import Fernet
    from backend.service_config import crypto
    monkeypatch.setattr(settings, "integrations_secret_key", Fernet.generate_key().decode())
    crypto.reset_cache()
    yield
    crypto.reset_cache()


@pytest.fixture
def real_rate_limits(monkeypatch):
    monkeypatch.setattr(settings, "testing_mode", False)
    yield
    execute("DELETE FROM auth_rate_events WHERE key LIKE 'mfa:%%'")


@pytest.fixture
def other_tenant_user(make_tenant_user_headers):
    headers, tenant_id = make_tenant_user_headers(role="admin", return_tenant_id=True)
    user = query_one("SELECT id FROM users WHERE tenant_id = %s", (tenant_id,))
    return {"headers": headers, "tenant_id": tenant_id, "user_id": user["id"]}


# ── GET /mfa/status ──────────────────────────────────────────────────────────

class TestStatus:
    def test_not_enrolled(self, client, auth_headers):
        r = client.get(f"{BASE}/status", headers=auth_headers)
        assert r.status_code == 200
        assert r.json()["data"] == {
            "enrolled": False, "pending": False, "recovery_codes_remaining": 0,
            "required_by_tenant": False, "can_disable": False,
        }
        assert r.json()["success"] is True and "timestamp" in r.json()["meta"]

    def test_any_role_may_read_its_own(self, client, viewer_headers, analyst_headers):
        for h in (viewer_headers, analyst_headers):
            assert client.get(f"{BASE}/status", headers=h).status_code == 200

    def test_pending_then_enrolled_with_codes_left(self, client, auth_headers):
        _post(client, "/enroll/begin", auth_headers, {})
        assert client.get(f"{BASE}/status", headers=auth_headers).json()["data"]["pending"] is True
        _enroll(client, auth_headers)
        data = client.get(f"{BASE}/status", headers=auth_headers).json()["data"]
        assert data["enrolled"] is True and data["pending"] is False
        assert data["recovery_codes_remaining"] == 10 and data["can_disable"] is True

    def test_requires_a_signed_in_person(self, client):
        assert client.get(f"{BASE}/status").status_code in (401, 403)


# ── enrolment ────────────────────────────────────────────────────────────────

class TestEnroll:
    def test_begin_stores_an_encrypted_pending_secret(self, client, auth_headers, registered_user):
        r = _post(client, "/enroll/begin", auth_headers, {})
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert (data["issuer"], data["digits"], data["period"]) == ("StockAI", 6, 30)
        assert data["account"] == registered_user["email"]
        assert len(data["secret"]) == 32
        assert data["otpauth_uri"].startswith("otpauth://totp/StockAI:")
        assert f"secret={data['secret']}" in data["otpauth_uri"]
        row = _row(registered_user["user"]["id"])
        assert row["status"] == "pending" and row["last_used_step"] is None and row["confirmed_at"] is None
        # never the plaintext at rest; the instance key opens it
        assert data["secret"] not in row["secret_enc"]
        from backend.service_config.crypto import decrypt_value
        assert decrypt_value(row["secret_enc"]) == data["secret"]

    def test_begin_with_no_body_at_all(self, client, auth_headers):
        assert client.post(f"{BASE}/enroll/begin", headers=auth_headers).status_code == 200

    def test_a_second_begin_replaces_the_pending_secret(self, client, auth_headers, registered_user):
        first = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]["secret"]
        second = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]["secret"]
        assert first != second
        from backend.service_config.crypto import decrypt_value
        assert decrypt_value(_row(registered_user["user"]["id"])["secret_enc"]) == second
        assert query_one("SELECT COUNT(*) AS n FROM user_mfa WHERE user_id = %s",
                         (registered_user["user"]["id"],))["n"] == 1

    def test_confirm_activates_and_hands_out_ten_codes_once(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        secret, codes = _enroll(client, auth_headers)
        assert len(codes) == 10 and len(set(codes)) == 10
        for c in codes:
            assert len(c) == 11 and c[5] == "-"
            assert all(ch in mfa.RECOVERY_ALPHABET for ch in c.replace("-", ""))
        row = _row(uid)
        assert row["status"] == "active" and row["confirmed_at"] is not None
        assert row["last_used_step"] >= mfa.time_step() - 1
        # stored as HMAC(SECRET_KEY, "mfa-recovery:" + code), never the code
        stored = {r["code_hash"] for r in _codes(uid)}
        assert stored == {hmac.new(settings.secret_key.encode(), f"mfa-recovery:{c.replace('-', '')}".encode(),
                                   hashlib.sha256).hexdigest() for c in codes}
        assert not any(c in " ".join(stored) for c in codes)
        assert [r for r in _events(registered_user["tenant"]["id"], "account.mfa_enrolled")
                if r["resource"] == uid]

    def test_confirm_with_a_wrong_code_changes_nothing(self, client, auth_headers, registered_user):
        begun = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]
        good = mfa.hotp(begun["secret"], mfa.time_step())
        wrong = "000000" if good != "000000" else "111111"
        r = _post(client, "/enroll/confirm", auth_headers, {"code": wrong})
        assert r.status_code == 401 and r.json()["error_code"] == "mfa_code_invalid"
        assert _row(registered_user["user"]["id"])["status"] == "pending"
        assert _codes(registered_user["user"]["id"]) == []

    def test_confirm_before_begin_and_after_activation(self, client, auth_headers):
        r = _post(client, "/enroll/confirm", auth_headers, {"code": "123456"})
        assert r.status_code == 409 and r.json()["error_code"] == "mfa_enrollment_not_started"
        _enroll(client, auth_headers)
        again = _post(client, "/enroll/confirm", auth_headers, {"code": "123456"})
        assert again.status_code == 409 and again.json()["error_code"] == "mfa_already_enrolled"
        begin = _post(client, "/enroll/begin", auth_headers, {})
        assert begin.status_code == 409 and begin.json()["error_code"] == "mfa_already_enrolled"

    def test_an_active_enrolment_is_never_overwritten_by_begin(self, client, auth_headers, registered_user):
        secret, _ = _enroll(client, auth_headers)
        before = _row(registered_user["user"]["id"])["secret_enc"]
        _post(client, "/enroll/begin", auth_headers, {})
        assert _row(registered_user["user"]["id"])["secret_enc"] == before

    def test_body_validation(self, client, auth_headers):
        assert _post(client, "/enroll/confirm", auth_headers, {}).status_code == 422
        assert _post(client, "/enroll/confirm", auth_headers, {"code": ""}).status_code == 422
        assert _post(client, "/enroll/confirm", auth_headers, {"code": "x" * 65}).status_code == 422
        assert _post(client, "/enroll/confirm", auth_headers, {"code": "1", "enrollment_token": "x" * 257}).status_code == 422

    def test_a_missing_key_is_503_writes_nothing_and_never_generates_one(
            self, client, auth_headers, registered_user, monkeypatch, tmp_path):
        monkeypatch.setattr(settings, "integrations_secret_key", "")
        monkeypatch.setattr(settings, "storage_path", str(tmp_path))
        r = _post(client, "/enroll/begin", auth_headers, {})
        assert r.status_code == 503 and r.json()["error_code"] == "mfa_unavailable"
        assert _row(registered_user["user"]["id"]) is None
        assert list(tmp_path.iterdir()) == [], "no key file may be generated"

    def test_the_key_file_of_the_instance_is_read_like_rust_reads_it(
            self, client, auth_headers, registered_user, monkeypatch, tmp_path):
        from cryptography.fernet import Fernet
        key = Fernet.generate_key().decode()
        (tmp_path / "instance_secret.key").write_text(key + "\n", encoding="utf-8")
        monkeypatch.setattr(settings, "integrations_secret_key", "")
        monkeypatch.setattr(settings, "storage_path", str(tmp_path))
        begun = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]
        stored = _row(registered_user["user"]["id"])["secret_enc"]
        assert Fernet(key.encode()).decrypt(stored.encode()).decode() == begun["secret"]

    def test_roles_viewer_and_analyst_enrol_themselves_too(self, client, viewer_headers, analyst_headers,
                                                          viewer_user, analyst_user):
        for headers, who in ((viewer_headers, viewer_user), (analyst_headers, analyst_user)):
            _enroll(client, headers)
            assert _row(who["user"]["id"])["status"] == "active"

    def test_no_credential_is_refused(self, client):
        assert client.post(f"{BASE}/enroll/begin", json={}).status_code in (401, 403)
        assert client.post(f"{BASE}/enroll/confirm", json={"code": "123456"}).status_code in (401, 403)


class TestEnrollmentToken:
    """The person the tenant requires to enrol has a token, not a session."""

    def _token(self, user, tenant_id):
        raw, _ = mfa.create_challenge(user["id"], tenant_id, mfa.PURPOSE_ENROLL)
        return raw

    def test_enrol_with_the_token_alone(self, client, registered_user):
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        token = self._token(registered_user["user"], tid)
        begun = _post(client, "/enroll/begin", None, {"enrollment_token": token})
        assert begun.status_code == 200, begun.text
        # begin does not spend a guess; confirm does
        assert query_one("SELECT attempts FROM mfa_challenges WHERE user_id = %s", (uid,))["attempts"] == 0
        code = mfa.hotp(begun.json()["data"]["secret"], mfa.time_step())
        done = _post(client, "/enroll/confirm", None, {"code": code, "enrollment_token": token})
        assert done.status_code == 200, done.text
        assert done.json()["data"]["sign_in_again"] is True and len(done.json()["data"]["recovery_codes"]) == 10
        ch = query_one("SELECT attempts, consumed_at FROM mfa_challenges WHERE user_id = %s", (uid,))
        assert ch["attempts"] == 1 and ch["consumed_at"] is not None
        assert _row(uid)["status"] == "active"
        # consumed: the token opens nothing any more
        r = _post(client, "/enroll/begin", None, {"enrollment_token": token})
        assert r.status_code == 401 and r.json()["error_code"] == "mfa_challenge_invalid"

    def test_a_session_confirm_does_not_say_sign_in_again(self, client, auth_headers):
        begun = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]
        code = mfa.hotp(begun["secret"], mfa.time_step())
        done = _post(client, "/enroll/confirm", auth_headers, {"code": code}).json()["data"]
        assert done["sign_in_again"] is False

    def test_five_guesses_kill_the_token(self, client, registered_user):
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        token = self._token(registered_user["user"], tid)
        begun = _post(client, "/enroll/begin", None, {"enrollment_token": token}).json()["data"]
        good = mfa.hotp(begun["secret"], mfa.time_step())
        wrong = "000000" if good != "000000" else "111111"
        for _ in range(5):
            r = _post(client, "/enroll/confirm", None, {"code": wrong, "enrollment_token": token})
            assert r.json()["error_code"] == "mfa_code_invalid"
        r = _post(client, "/enroll/confirm", None, {"code": good, "enrollment_token": token})
        assert r.status_code == 401 and r.json()["error_code"] == "mfa_challenge_invalid"
        assert _row(uid)["status"] == "pending"

    def test_unknown_expired_wrong_purpose_and_inactive_user_tokens(self, client, registered_user):
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        for token in ("nope",):
            r = _post(client, "/enroll/begin", None, {"enrollment_token": token})
            assert r.status_code == 401 and r.json()["error_code"] == "mfa_challenge_invalid"
        login_token, _ = mfa.create_challenge(uid, tid, mfa.PURPOSE_LOGIN)
        assert _post(client, "/enroll/begin", None, {"enrollment_token": login_token}).status_code == 401
        token = self._token(registered_user["user"], tid)
        execute("UPDATE mfa_challenges SET expires_at = NOW() - INTERVAL '1 second' WHERE user_id = %s", (uid,))
        assert _post(client, "/enroll/begin", None, {"enrollment_token": token}).status_code == 401
        token = self._token(registered_user["user"], tid)
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (uid,))
        assert _post(client, "/enroll/begin", None, {"enrollment_token": token}).status_code == 401
        assert _row(uid) is None


# ── disable / regenerate ─────────────────────────────────────────────────────

class TestDisable:
    def test_with_a_totp_code(self, client, auth_headers, registered_user):
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        secret, _ = _enroll(client, auth_headers)
        r = _post(client, "/disable", auth_headers, {"code": _next_code(secret)})
        assert r.status_code == 200 and r.json()["data"] == {"enrolled": False}
        assert _row(uid) is None and _codes(uid) == []
        ev = [e for e in _events(tid, "account.mfa_disabled") if e["resource"] == uid]
        assert ev and ev[0]["context"]["reason"] == "mfa_disabled_by_the_user"

    def test_with_a_recovery_code_which_is_burned_then_removed(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        _, codes = _enroll(client, auth_headers)
        assert _post(client, "/disable", auth_headers, {"code": codes[0].lower().replace("-", " ")}).status_code == 200
        assert _row(uid) is None

    def test_a_wrong_code_changes_nothing(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        secret, _ = _enroll(client, auth_headers)
        r = _post(client, "/disable", auth_headers, {"code": "000000"})
        assert r.status_code == 401 and r.json()["error_code"] == "mfa_code_invalid"
        assert _row(uid)["status"] == "active" and len(_codes(uid)) == 10

    def test_a_replayed_totp_step_is_refused(self, client, auth_headers, registered_user):
        secret, _ = _enroll(client, auth_headers)
        used = mfa.hotp(secret, mfa.time_step())   # the step confirm just spent
        r = _post(client, "/disable", auth_headers, {"code": used})
        assert r.status_code == 401 and r.json()["error_code"] == "mfa_code_invalid"

    def test_not_enrolled(self, client, auth_headers):
        r = _post(client, "/disable", auth_headers, {"code": "123456"})
        assert r.status_code == 409 and r.json()["error_code"] == "mfa_not_enrolled"

    def test_refused_while_the_tenant_requires_it(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        secret, _ = _enroll(client, auth_headers)
        execute("UPDATE tenants SET mfa_required = TRUE WHERE id = %s", (registered_user["tenant"]["id"],))
        r = _post(client, "/disable", auth_headers, {"code": _next_code(secret)})
        assert r.status_code == 403 and r.json()["error_code"] == "mfa_required_by_tenant"
        assert _row(uid)["status"] == "active"
        assert client.get(f"{BASE}/status", headers=auth_headers).json()["data"]["can_disable"] is False

    def test_the_guess_throttle_is_shared_with_login(self, client, auth_headers, registered_user, real_rate_limits):
        uid = registered_user["user"]["id"]
        secret, _ = _enroll(client, auth_headers)
        # the confirm that enrolled already took one of the ten slots
        for _ in range(9):
            assert _post(client, "/disable", auth_headers, {"code": "000000"}).json()["error_code"] == "mfa_code_invalid"
        r = _post(client, "/disable", auth_headers, {"code": _next_code(secret)})
        assert r.status_code == 429 and r.json()["error_code"] == "too_many_attempts"
        assert query_one("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s", (f"mfa:{uid}",))["n"] == 10
        assert _row(uid)["status"] == "active"

    def test_body_validation(self, client, auth_headers):
        assert _post(client, "/disable", auth_headers, {}).status_code == 422
        assert _post(client, "/disable", auth_headers, {"code": ""}).status_code == 422


class TestRegenerate:
    def test_replaces_every_code(self, client, auth_headers, registered_user):
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        secret, old = _enroll(client, auth_headers)
        r = _post(client, "/recovery-codes/regenerate", auth_headers, {"code": _next_code(secret)})
        assert r.status_code == 200, r.text
        new = r.json()["data"]["recovery_codes"]
        assert len(new) == 10 and not set(new) & set(old)
        stored = {x["code_hash"] for x in _codes(uid)}
        assert stored == {mfa.recovery_code_hash(c) for c in new}
        assert mfa.recovery_code_hash(old[0]) not in stored
        assert [e for e in _events(tid, "account.mfa_recovery_codes_regenerated") if e["resource"] == uid]
        assert _row(uid)["status"] == "active"

    def test_wrong_code_keeps_the_old_codes(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        _, old = _enroll(client, auth_headers)
        r = _post(client, "/recovery-codes/regenerate", auth_headers, {"code": "000000"})
        assert r.status_code == 401
        assert {x["code_hash"] for x in _codes(uid)} == {mfa.recovery_code_hash(c) for c in old}

    def test_not_enrolled(self, client, auth_headers):
        r = _post(client, "/recovery-codes/regenerate", auth_headers, {"code": "123456"})
        assert r.status_code == 409 and r.json()["error_code"] == "mfa_not_enrolled"

    def test_a_used_recovery_code_does_not_come_back(self, client, auth_headers, registered_user):
        uid = registered_user["user"]["id"]
        secret, codes = _enroll(client, auth_headers)
        r = _post(client, "/recovery-codes/regenerate", auth_headers, {"code": codes[0]})
        assert r.status_code == 200
        # codes[0] was burned and is gone with the old set
        assert len(_codes(uid)) == 10 and all(x["used_at"] is None for x in _codes(uid))


# ── policy ───────────────────────────────────────────────────────────────────

class TestPolicy:
    def test_get_lists_the_active_people_and_who_is_enrolled(self, client, auth_headers, registered_user,
                                                             viewer_user, analyst_user):
        _enroll(client, auth_headers)
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (analyst_user["user"]["id"],))
        r = client.get(f"{BASE}/policy", headers=auth_headers)
        assert r.status_code == 200
        d = r.json()["data"]
        assert d["required"] is False and d["total_users"] == 2 and d["enrolled_users"] == 1
        by_id = {u["id"]: u for u in d["users"]}
        assert set(by_id) == {registered_user["user"]["id"], viewer_user["user"]["id"]}
        assert by_id[registered_user["user"]["id"]]["enrolled"] is True
        assert by_id[viewer_user["user"]["id"]]["enrolled"] is False
        assert set(by_id[viewer_user["user"]["id"]]) == {"id", "email", "full_name", "role", "enrolled"}
        assert [u["email"] for u in d["users"]] == sorted(u["email"] for u in d["users"])

    def test_non_admins_cannot_read_or_write_it(self, client, analyst_headers, viewer_headers, registered_user):
        for h in (analyst_headers, viewer_headers):
            assert client.get(f"{BASE}/policy", headers=h).status_code == 403
            assert client.put(f"{BASE}/policy", headers=h, json={"required": True}).status_code == 403
        assert query_one("SELECT mfa_required FROM tenants WHERE id = %s",
                         (registered_user["tenant"]["id"],))["mfa_required"] is False

    def test_requiring_it_needs_the_admin_to_be_enrolled(self, client, auth_headers, registered_user):
        r = client.put(f"{BASE}/policy", headers=auth_headers, json={"required": True})
        assert r.status_code == 409 and r.json()["error_code"] == "mfa_admin_not_enrolled"
        assert query_one("SELECT mfa_required FROM tenants WHERE id = %s",
                         (registered_user["tenant"]["id"],))["mfa_required"] is False

    def test_requiring_it_ends_the_sessions_of_unenrolled_password_users(
            self, client, auth_headers, registered_user, viewer_user, viewer_headers):
        tid, admin_id = registered_user["tenant"]["id"], registered_user["user"]["id"]
        viewer_id = viewer_user["user"]["id"]
        _enroll(client, auth_headers)
        assert query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s", (viewer_id,))["n"] == 1
        r = client.put(f"{BASE}/policy", headers=auth_headers, json={"required": True})
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"required": True, "sessions_ended": 1}
        # the viewer (not enrolled, password) loses the session; the enrolled admin keeps it
        assert query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s", (viewer_id,))["n"] == 0
        assert query_one("SELECT sessions_invalid_before FROM users WHERE id = %s",
                         (viewer_id,))["sessions_invalid_before"] is not None
        assert query_one("SELECT sessions_invalid_before FROM users WHERE id = %s",
                         (admin_id,))["sessions_invalid_before"] is None
        assert query_one("SELECT mfa_required FROM tenants WHERE id = %s", (tid,))["mfa_required"] is True
        assert client.get(f"{BASE}/status", headers=viewer_headers).status_code == 401
        ev = _events(tid, "account.mfa_policy_changed")
        assert ev and ev[0]["context"]["mfa_required"] is True
        assert ev[0]["context"]["reason"] == "changed_by_an_account_admin"
        # and the login of an unenrolled person now asks for the enrolment step
        login = client.post("/api/v1/auth/login", json={"email": viewer_user["email"],
                                                         "password": viewer_user["password"]})
        assert login.json()["data"]["mfa_enrollment_required"] is True

    def test_turning_it_off_and_a_no_op_write(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _enroll(client, auth_headers)
        client.put(f"{BASE}/policy", headers=auth_headers, json={"required": True})
        n = len(_events(tid, "account.mfa_policy_changed"))
        again = client.put(f"{BASE}/policy", headers=auth_headers, json={"required": True})
        assert again.json()["data"]["sessions_ended"] == 0
        assert len(_events(tid, "account.mfa_policy_changed")) == n, "unchanged value is not an event"
        off = client.put(f"{BASE}/policy", headers=auth_headers, json={"required": False})
        assert off.json()["data"] == {"required": False, "sessions_ended": 0}
        assert query_one("SELECT mfa_required FROM tenants WHERE id = %s", (tid,))["mfa_required"] is False
        assert len(_events(tid, "account.mfa_policy_changed")) == n + 1

    def test_the_write_is_in_the_audit_trail(self, client, auth_headers, registered_user):
        _enroll(client, auth_headers)
        client.put(f"{BASE}/policy", headers=auth_headers, json={"required": True})
        row = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                        "AND action = 'audit.config.changed'", (registered_user["tenant"]["id"],))
        assert row["user_id"] == registered_user["user"]["id"]
        assert row["context"]["before"] == {"mfa_required": False}
        assert row["context"]["after"] == {"mfa_required": True}

    def test_body_validation(self, client, auth_headers):
        assert client.put(f"{BASE}/policy", headers=auth_headers, json={}).status_code == 422
        assert client.put(f"{BASE}/policy", headers=auth_headers, json={"required": "maybe"}).status_code == 422


# ── admin reset ──────────────────────────────────────────────────────────────

class TestReset:
    def _enrolled_viewer(self, client, viewer_headers, viewer_user):
        _enroll(client, viewer_headers)
        execute("INSERT INTO mfa_challenges (token_hash, user_id, tenant_id, purpose, expires_at) "
                "VALUES (%s, %s, %s, 'login', NOW() + INTERVAL '5 minutes')",
                (uuid4().hex, viewer_user["user"]["id"], viewer_user["tenant"]["id"]))

    def test_clears_enrolment_codes_sessions_and_challenges(
            self, client, auth_headers, registered_user, viewer_headers, viewer_user):
        vid, tid = viewer_user["user"]["id"], registered_user["tenant"]["id"]
        self._enrolled_viewer(client, viewer_headers, viewer_user)
        r = _post(client, f"/users/{vid}/reset", auth_headers)
        assert r.status_code == 200 and r.json()["data"] == {"reset": vid}
        assert _row(vid) is None and _codes(vid) == []
        assert query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s", (vid,))["n"] == 0
        assert query_one("SELECT COUNT(*) AS n FROM mfa_challenges WHERE user_id = %s", (vid,))["n"] == 0
        assert query_one("SELECT sessions_invalid_before FROM users WHERE id = %s", (vid,))["sessions_invalid_before"]
        # the open session no longer works
        assert client.get(f"{BASE}/status", headers=viewer_headers).status_code == 401
        ev = [e for e in _events(tid, "account.mfa_reset") if e["resource"] == vid]
        assert ev and ev[0]["context"]["email"] == viewer_user["email"]
        assert ev[0]["context"]["reason"] == "mfa_reset_by_an_account_admin"
        audit = query_one("SELECT resource, context FROM activity_logs WHERE tenant_id = %s "
                          "AND action = 'audit.user.mfa_reset'", (tid,))
        assert audit["resource"] == vid
        assert audit["context"]["target_label"] == viewer_user["email"]
        assert audit["context"]["before"] == {"mfa": "enrolled"}
        assert audit["context"]["after"] == {"mfa": "reset"}

    def test_viewer_and_analyst_are_refused_and_nothing_changes(
            self, client, viewer_headers, analyst_headers, viewer_user, auth_headers):
        vid = viewer_user["user"]["id"]
        _enroll(client, viewer_headers)
        # re-login: enrolment does not end the viewer's own session
        for h in (viewer_headers, analyst_headers):
            r = _post(client, f"/users/{vid}/reset", h)
            assert r.status_code == 403
        assert _row(vid)["status"] == "active" and len(_codes(vid)) == 10

    def test_not_enrolled_is_a_conflict(self, client, auth_headers, viewer_user):
        r = _post(client, f"/users/{viewer_user['user']['id']}/reset", auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "mfa_not_enrolled"

    def test_unknown_user_and_another_tenants_user_are_not_found(self, client, auth_headers, other_tenant_user):
        execute("INSERT INTO user_mfa (user_id, tenant_id, secret_enc, status) VALUES (%s, %s, 'x', 'active')",
                (other_tenant_user["user_id"], other_tenant_user["tenant_id"]))
        for uid in ("usr_missing", other_tenant_user["user_id"]):
            r = _post(client, f"/users/{uid}/reset", auth_headers)
            assert r.status_code == 404 and r.json()["error_code"] == "user_not_found"
        assert _row(other_tenant_user["user_id"]) is not None

    def test_an_admin_cannot_reset_themselves(self, client, auth_headers, registered_user):
        _enroll(client, auth_headers)
        r = _post(client, f"/users/{registered_user['user']['id']}/reset", auth_headers)
        assert r.status_code == 400 and r.json()["error_code"] == "mfa_reset_self_refused"
        assert _row(registered_user["user"]["id"])["status"] == "active"


# ── Suspended (expired-trial) tenants: Rust's rule per route ─────────────────

def test_an_expired_trial_admin_may_still_manage_two_step_sign_in(client, make_tenant_user_headers, monkeypatch):
    headers, tid = make_tenant_user_headers(role="admin", expired_trial=True, return_tenant_id=True)
    monkeypatch.setattr(settings, "testing_mode", False)
    assert client.get(f"{BASE}/policy", headers=headers).status_code == 200
    uid = query_one("SELECT id FROM users WHERE tenant_id = %s", (tid,))["id"]
    _enroll(client, headers)
    r = client.put(f"{BASE}/policy", headers=headers, json={"required": True})
    assert r.status_code == 200, r.text
    assert query_one("SELECT mfa_required FROM tenants WHERE id = %s", (tid,))["mfa_required"] is True


# ── API keys never reach these routes ────────────────────────────────────────

def test_an_api_key_is_refused(client, registered_user):
    from backend.auth.api_key_auth import hash_key
    raw = f"sk_live_{uuid4().hex}{uuid4().hex}"
    execute(
        """INSERT INTO api_keys (id, tenant_id, name, key_hash, role, created_by, last4)
           VALUES (gen_random_uuid()::text, %s, 'k', %s, 'viewer', 'usr_test', %s)""",
        (registered_user["tenant"]["id"], hash_key(raw), raw[-4:]),
    )
    h = {"Authorization": f"Bearer {raw}"}
    assert client.get(f"{BASE}/status", headers=h).status_code in (401, 403)
    assert client.get(f"{BASE}/policy", headers=h).status_code in (401, 403)
    assert client.post(f"{BASE}/enroll/begin", headers=h, json={}).status_code in (401, 403)
    assert _row(registered_user["user"]["id"]) is None


# ── Rows written by the retired Rust service ─────────────────────────────────

class TestRustWrittenRows:
    """A person enrolled before the move must keep working: the stored bytes
    are exactly what Rust wrote (Fernet token under the instance key, HMAC
    recovery-code hash under SECRET_KEY, TOTP step)."""

    SECRET = VECTORS["fernet"]["plaintext"]          # JBSWY3DPEHPK3PXP

    @pytest.fixture
    def rust_enrolled(self, registered_user, monkeypatch):
        monkeypatch.setattr(settings, "integrations_secret_key", VECTORS["fernet"]["key"])
        monkeypatch.setattr(settings, "secret_key", VECTORS["recovery"]["secret_key"])
        from backend.service_config import crypto
        crypto.reset_cache()
        uid, tid = registered_user["user"]["id"], registered_user["tenant"]["id"]
        # the token the Rust fernet crate and Python's `cryptography` both decrypt
        execute(
            """INSERT INTO user_mfa (user_id, tenant_id, secret_enc, status, last_used_step, created_at, confirmed_at)
               VALUES (%s, %s, %s, 'active', 1, NOW(), NOW())""",
            (uid, tid, VECTORS["fernet"]["token"]),
        )
        for case in VECTORS["recovery"]["cases"][1:]:
            execute("INSERT INTO user_mfa_recovery_codes (user_id, tenant_id, code_hash) VALUES (%s, %s, %s)",
                    (uid, tid, case["hash"]))
        yield registered_user
        crypto.reset_cache()

    def _headers(self, client, who):
        r = client.post("/api/v1/auth/login", json={"email": who["email"], "password": who["password"]})
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["mfa_required"] is True
        code = mfa.hotp(self.SECRET, mfa.time_step())
        v = client.post("/api/v1/auth/mfa/verify", json={"mfa_token": data["mfa_token"], "code": code})
        assert v.status_code == 200, v.text
        return {"Authorization": f"Bearer {v.json()['data']['access_token']}"}

    def test_status_sees_the_rust_enrolment(self, client, rust_enrolled):
        h = self._headers(client, rust_enrolled)
        d = client.get(f"{BASE}/status", headers=h).json()["data"]
        assert d["enrolled"] is True and d["recovery_codes_remaining"] == 2

    def test_a_code_from_the_rust_secret_opens_disable(self, client, rust_enrolled):
        h = self._headers(client, rust_enrolled)
        uid = rust_enrolled["user"]["id"]
        r = _post(client, "/disable", h, {"code": mfa.hotp(self.SECRET, mfa.time_step() + 1)})
        assert r.status_code == 200, r.text
        assert _row(uid) is None

    def test_a_rust_recovery_hash_is_found_by_the_python_hmac(self, client, rust_enrolled):
        h = self._headers(client, rust_enrolled)
        uid = rust_enrolled["user"]["id"]
        r = _post(client, "/disable", h, {"code": "23456 789ab"})     # vector: 23456-789AB
        assert r.status_code == 200, r.text
        assert _row(uid) is None

    def test_regenerate_replaces_the_rust_written_codes(self, client, rust_enrolled):
        h = self._headers(client, rust_enrolled)
        uid = rust_enrolled["user"]["id"]
        r = _post(client, "/recovery-codes/regenerate", h, {"code": mfa.hotp(self.SECRET, mfa.time_step() + 1)})
        assert r.status_code == 200, r.text
        old = {c["hash"] for c in VECTORS["recovery"]["cases"]}
        stored = {x["code_hash"] for x in _codes(uid)}
        assert len(stored) == 10 and not stored & old

    def test_an_undecryptable_secret_is_reported_not_a_500(self, client, rust_enrolled, monkeypatch):
        h = self._headers(client, rust_enrolled)
        from cryptography.fernet import Fernet
        from backend.service_config import crypto
        monkeypatch.setattr(settings, "integrations_secret_key", Fernet.generate_key().decode())
        crypto.reset_cache()
        r = _post(client, "/disable", h, {"code": mfa.hotp(self.SECRET, mfa.time_step() + 1)})
        assert r.status_code == 503 and r.json()["error_code"] == "mfa_unavailable"

    def test_what_python_writes_is_what_rust_reads(self, client, registered_user, auth_headers):
        """The Rust reader needs: a Fernet token that decrypts to a base32
        secret, a 64-hex recovery hash, and the otpauth URI in the same shape."""
        from backend.service_config.crypto import decrypt_value
        begun = _post(client, "/enroll/begin", auth_headers, {}).json()["data"]
        stored = decrypt_value(_row(registered_user["user"]["id"])["secret_enc"])
        assert stored == begun["secret"] and mfa._decode_secret(stored)
        assert mfa.otpauth_uri("StockAI", "ana+x@example.com", "JBSWY3DPEHPK3PXP") == (
            "otpauth://totp/StockAI:ana%2Bx%40example.com?secret=JBSWY3DPEHPK3PXP&issuer=StockAI"
            "&algorithm=SHA1&digits=6&period=30"
        )
        assert mfa.otpauth_uri("a~b", "c d", "S").startswith("otpauth://totp/a%7Eb:c%20d?")
