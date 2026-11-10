"""An open session follows the account as it is NOW, not as it was at login.

Found by the people/access browser walk (Frontend/tests/people_access.mjs):
an analyst demoted to viewer kept writing with the token of the session it
already had open (201, and the row landed), and a person an admin deactivated
kept reading (200) and writing (201) for the rest of the access token's 15
minutes. The guard trusted the role claim and never looked at the status.

Also here, from the same walk:
- reactivating a person left no trace in the activity log, while deactivating
  did;
- the password-change request did not say how long its code lives, so the
  screen printed its own (wrong) number.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one


def _login(client, who: dict) -> dict:
    r = client.post("/api/v1/auth/login",
                    json={"email": who["email"], "password": who["password"]})
    assert r.status_code == 200, r.text
    return r.json()["data"]


def _bearer(session: dict) -> dict:
    return {"Authorization": f"Bearer {session['access_token']}"}


def _write_supplier(client, headers: dict, name: str):
    return client.post("/api/v1/inventory/suppliers", json={"name": name}, headers=headers)


def _suppliers_named(tenant_id: str, name: str) -> int:
    return query_one(
        "SELECT COUNT(*) AS n FROM suppliers WHERE tenant_id = %s AND name = %s",
        (tenant_id, name),
    )["n"]


def _events(tenant_id: str, action: str, resource: str) -> list[dict]:
    from backend.db.connection import query
    return query(
        "SELECT action, user_id, resource, context FROM activity_logs "
        "WHERE tenant_id = %s AND action = %s AND resource = %s",
        (tenant_id, action, resource),
    )


class TestARoleChangeReachesTheOpenSession:
    def test_a_demoted_analyst_cannot_write_with_the_session_already_open(
        self, client, auth_headers, analyst_user,
    ):
        tid = analyst_user["tenant"]["id"]
        uid = analyst_user["user"]["id"]
        session = _login(client, analyst_user)

        before = f"Before demotion {uuid4().hex[:6]}"
        r = _write_supplier(client, _bearer(session), before)
        assert r.status_code == 201, r.text
        assert _suppliers_named(tid, before) == 1

        r = client.patch(f"/api/v1/users/{uid}", json={"role": "viewer"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query_one("SELECT role FROM users WHERE id = %s", (uid,))["role"] == "viewer"

        after = f"After demotion {uuid4().hex[:6]}"
        r = _write_supplier(client, _bearer(session), after)
        assert r.status_code == 403, r.text
        assert r.json().get("error_code") == "role_not_permitted"
        assert _suppliers_named(tid, after) == 0, "the demoted session still wrote"

        # Reading is still allowed: the person is a viewer now, not locked out.
        assert client.get("/api/v1/users/me", headers=_bearer(session)).status_code == 200

    def test_a_promoted_viewer_can_write_with_the_session_already_open(
        self, client, auth_headers, viewer_user,
    ):
        tid = viewer_user["tenant"]["id"]
        uid = viewer_user["user"]["id"]
        session = _login(client, viewer_user)

        refused = f"As viewer {uuid4().hex[:6]}"
        r = _write_supplier(client, _bearer(session), refused)
        assert r.status_code == 403, r.text
        assert _suppliers_named(tid, refused) == 0

        r = client.patch(f"/api/v1/users/{uid}", json={"role": "analyst"}, headers=auth_headers)
        assert r.status_code == 200, r.text

        allowed = f"As analyst {uuid4().hex[:6]}"
        r = _write_supplier(client, _bearer(session), allowed)
        assert r.status_code == 201, r.text
        assert _suppliers_named(tid, allowed) == 1


class TestADeactivationCutsTheOpenSession:
    def test_the_open_session_can_neither_read_nor_write_nor_renew(
        self, client, auth_headers, analyst_user,
    ):
        tid = analyst_user["tenant"]["id"]
        uid = analyst_user["user"]["id"]
        session = _login(client, analyst_user)
        assert client.get("/api/v1/users/me", headers=_bearer(session)).status_code == 200

        r = client.patch(f"/api/v1/users/{uid}/status", json={"status": "inactive"},
                         headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query_one("SELECT status FROM users WHERE id = %s", (uid,))["status"] == "inactive"

        r = client.get("/api/v1/users/me", headers=_bearer(session))
        assert r.status_code == 401, r.text
        assert r.json().get("error_code") == "account_not_active"

        name = f"Written while inactive {uuid4().hex[:6]}"
        r = _write_supplier(client, _bearer(session), name)
        assert r.status_code == 401, r.text
        assert _suppliers_named(tid, name) == 0, "the deactivated session still wrote"

        r = client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
        assert r.status_code == 401, r.text

    def test_the_same_token_works_again_once_reactivated(
        self, client, auth_headers, analyst_user,
    ):
        # The token was never revoked, only refused while the account was
        # inactive: once it is active again the same (unexpired) token works.
        uid = analyst_user["user"]["id"]
        session = _login(client, analyst_user)
        client.patch(f"/api/v1/users/{uid}/status", json={"status": "suspended"}, headers=auth_headers)
        assert client.get("/api/v1/users/me", headers=_bearer(session)).status_code == 401
        client.patch(f"/api/v1/users/{uid}/status", json={"status": "active"}, headers=auth_headers)
        assert client.get("/api/v1/users/me", headers=_bearer(session)).status_code == 200

    def test_a_non_active_account_cannot_renew_even_with_a_surviving_refresh_token(
        self, client, analyst_user,
    ):
        # Deactivation through the endpoint deletes refresh tokens; a status set
        # any other way (here: straight in the table) must not leave a session
        # that renews itself.
        uid = analyst_user["user"]["id"]
        session = _login(client, analyst_user)
        execute("UPDATE users SET status = 'pending_confirmation' WHERE id = %s", (uid,))
        assert query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s",
                         (uid,))["n"] >= 1, "precondition: the refresh token survived"

        r = client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
        assert r.status_code == 401, r.text
        assert r.json().get("error_code") == "account_not_active"

    def test_a_deleted_account_token_is_refused(self, client, auth_headers, analyst_user):
        tid = analyst_user["tenant"]["id"]
        uid = analyst_user["user"]["id"]
        session = _login(client, analyst_user)

        r = client.delete(f"/api/v1/users/{uid}", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query_one("SELECT 1 AS x FROM users WHERE id = %s", (uid,)) is None

        assert client.get("/api/v1/users/me", headers=_bearer(session)).status_code == 401
        name = f"Written after deletion {uuid4().hex[:6]}"
        assert _write_supplier(client, _bearer(session), name).status_code == 401
        assert _suppliers_named(tid, name) == 0


    def test_the_progress_socket_refuses_a_deactivated_account(
        self, client, auth_headers, analyst_user,
    ):
        from starlette.websockets import WebSocketDisconnect
        tid = analyst_user["tenant"]["id"]
        uid = analyst_user["user"]["id"]
        token = _login(client, analyst_user)["access_token"]
        url = f"/ws/jobs/job_{uuid4().hex[:8]}/progress?token={token}&tenant_id={tid}"

        # Control: while active, the socket gets past authentication and only
        # then finds no such job (4004).
        with pytest.raises(WebSocketDisconnect) as before:
            with client.websocket_connect(url) as ws:
                ws.receive_json()
        assert before.value.code == 4004

        client.patch(f"/api/v1/users/{uid}/status", json={"status": "inactive"}, headers=auth_headers)
        with pytest.raises(WebSocketDisconnect) as after:
            with client.websocket_connect(url) as ws:
                ws.receive_json()
        assert after.value.code == 4003


class TestReactivationIsRecorded:
    def test_reactivating_leaves_an_event_like_deactivating_does(
        self, client, auth_headers, registered_user, analyst_user,
    ):
        tid = analyst_user["tenant"]["id"]
        uid = analyst_user["user"]["id"]

        client.patch(f"/api/v1/users/{uid}/status", json={"status": "inactive"}, headers=auth_headers)
        assert len(_events(tid, "account.user_deactivated", uid)) == 1
        assert _events(tid, "account.user_reactivated", uid) == []

        r = client.patch(f"/api/v1/users/{uid}/status", json={"status": "active"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert query_one("SELECT status FROM users WHERE id = %s", (uid,))["status"] == "active"

        rows = _events(tid, "account.user_reactivated", uid)
        assert len(rows) == 1
        assert rows[0]["user_id"] == registered_user["user"]["id"]
        assert rows[0]["context"]["email"] == analyst_user["email"]

        # Setting an already-active account to active again is not an event.
        client.patch(f"/api/v1/users/{uid}/status", json={"status": "active"}, headers=auth_headers)
        assert len(_events(tid, "account.user_reactivated", uid)) == 1

    @pytest.mark.parametrize("who", ["viewer_headers", "analyst_headers"])
    def test_only_an_admin_can_reactivate(self, request, client, who, test_tenant):
        from backend.users import service as user_svc
        headers = request.getfixturevalue(who)
        target = user_svc.create_user(
            tenant_id=test_tenant["id"], email=f"off-{uuid4().hex[:8]}@example.com",
            password="TestPass123!", role="analyst",
        )
        execute("UPDATE users SET status = 'inactive' WHERE id = %s", (target["id"],))

        r = client.patch(f"/api/v1/users/{target['id']}/status", json={"status": "active"},
                         headers=headers)
        assert r.status_code == 403, r.text
        assert query_one("SELECT status FROM users WHERE id = %s",
                         (target["id"],))["status"] == "inactive"
        assert _events(test_tenant["id"], "account.user_reactivated", target["id"]) == []


class TestPasswordChangeRequestTellsTheTruth:
    def test_it_reports_the_real_lifetime_of_the_code(self, client, auth_headers, registered_user):
        from backend.config import OTP_EXPIRE_MINUTES
        uid = registered_user["user"]["id"]
        r = client.post("/api/v1/users/me/change-password/request",
                        json={"new_password": "AnotherPass456!"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["email_sent"] is True
        assert data["expires_in_minutes"] == OTP_EXPIRE_MINUTES

        # The number on screen is the one the stored code actually has.
        row = query_one(
            "SELECT expires_at FROM pw_change_codes WHERE user_id = %s AND purpose = 'change' "
            "AND used = FALSE ORDER BY created_at DESC LIMIT 1", (uid,),
        )
        left = row["expires_at"] - datetime.now(timezone.utc)
        assert timedelta(minutes=OTP_EXPIRE_MINUTES - 1) < left <= timedelta(minutes=OTP_EXPIRE_MINUTES)

    def test_a_code_that_was_not_mailed_says_so(self, client, auth_headers, monkeypatch):
        from backend.notifications import email as email_mod

        def refuse(*a, **k):
            raise RuntimeError("provider said no")
        monkeypatch.setattr(email_mod, "_send", refuse)

        r = client.post("/api/v1/users/me/change-password/request",
                        json={"new_password": "AnotherPass456!"}, headers=auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["email_sent"] is False
        assert data["email_error"] in ("transport_error", "not_configured")
        assert isinstance(data["expires_in_minutes"], int)


class TestPasswordResetRequestTellsTheTruth:
    """The forgot-password screen printed its own "15 minutes"; it now prints
    the lifetime the stored reset code really has."""

    def test_it_reports_the_real_lifetime_of_the_reset_code(self, client, registered_user):
        from backend.config import OTP_EXPIRE_MINUTES
        uid = registered_user["user"]["id"]
        r = client.post("/api/v1/auth/forgot-password", json={"email": registered_user["email"]})
        assert r.status_code == 200, r.text
        assert r.json()["data"]["expires_in_minutes"] == OTP_EXPIRE_MINUTES

        row = query_one(
            "SELECT expires_at FROM pw_change_codes WHERE user_id = %s AND purpose = 'reset' "
            "AND used = FALSE ORDER BY created_at DESC LIMIT 1", (uid,),
        )
        assert row is not None, "no reset code was stored"
        left = row["expires_at"] - datetime.now(timezone.utc)
        assert timedelta(minutes=OTP_EXPIRE_MINUTES - 1) < left <= timedelta(minutes=OTP_EXPIRE_MINUTES)

    def test_an_unknown_address_gets_the_same_answer(self, client, registered_user):
        """The lifetime must not become an enumeration oracle: same body either way."""
        known = client.post("/api/v1/auth/forgot-password", json={"email": registered_user["email"]})
        unknown = client.post("/api/v1/auth/forgot-password",
                              json={"email": f"nobody-{uuid4().hex[:8]}@example.com"})
        assert known.status_code == unknown.status_code == 200
        assert known.json()["data"] == unknown.json()["data"]
