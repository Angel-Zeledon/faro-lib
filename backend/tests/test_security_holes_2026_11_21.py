"""Regression walls for the holes closed by the 2026-11-21 security sweep.

Each test is the attack, replayed: it must be red against the code before the
fix and green after. State is asserted in the database wherever there is any.
"""

from __future__ import annotations

import json
from unittest import mock
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import (
    create_access_token, create_email_verification_token, create_signed_token,
)
from backend.config import settings
from backend.db.connection import execute, query_one
from backend.users import service as user_svc

# The world fixture (tenant with Norte/Sur/principal and scoped people).
from backend.tests.test_warehouse_scope import world  # noqa: F401  (fixture)

PASSWORD = "TestPass123!"


def _person(tenant_id: str, role: str = "admin", verified: bool = True, email=None):
    email = email or f"{role}-{uuid4().hex[:8]}@example.com"
    u = user_svc.create_user(tenant_id=tenant_id, email=email, password=PASSWORD,
                             role=role, full_name="P")
    if verified:
        user_svc.mark_verified(tenant_id, u["id"])
    tok = create_access_token(u["id"], tenant_id, role, email_verified=verified)
    return u, {"Authorization": f"Bearer {tok}"}


# ── Instance operator needs a VERIFIED address ──────────────────────────────

def test_unverified_signup_with_the_operator_address_is_not_an_operator(
    client, test_tenant, monkeypatch,
):
    from backend.auth.guards import CurrentUser
    from backend.service_config.access import is_instance_operator

    email = f"ops-{uuid4().hex[:8]}@example.com"
    monkeypatch.setattr("backend.config.settings.instance_admin_emails", [email])
    u, _ = _person(test_tenant["id"], "admin", verified=False, email=email)
    caller = CurrentUser(user_id=u["id"], tenant_id=test_tenant["id"], role="admin")
    assert is_instance_operator(caller) is False

    user_svc.mark_verified(test_tenant["id"], u["id"])
    assert is_instance_operator(caller) is True


# ── Verification link: bound to one address, single use ─────────────────────

def test_verify_link_refused_after_the_account_changed_its_address(client, test_tenant):
    u, _ = _person(test_tenant["id"], "admin", verified=False)
    token = create_email_verification_token(u["id"], test_tenant["id"], u["email"], 60)
    execute("UPDATE users SET email = %s WHERE id = %s",
            (f"victim-{uuid4().hex[:6]}@victimcorp.com", u["id"]))

    r = client.post("/api/v1/auth/verify-email", json={"token": token})
    assert r.status_code == 400, r.text
    row = query_one("SELECT email_verified FROM users WHERE id = %s", (u["id"],))
    assert row["email_verified"] is False


def test_verify_link_without_an_address_is_refused(client, test_tenant):
    u, _ = _person(test_tenant["id"], "admin", verified=False)
    legacy = create_signed_token(
        {"sub": u["id"], "tenant_id": test_tenant["id"], "purpose": "email_verify"}, 60)
    assert client.post("/api/v1/auth/verify-email", json={"token": legacy}).status_code == 400
    assert query_one("SELECT email_verified FROM users WHERE id = %s",
                     (u["id"],))["email_verified"] is False


def test_verify_link_is_single_use(client, test_tenant):
    u, _ = _person(test_tenant["id"], "admin", verified=False)
    token = create_email_verification_token(u["id"], test_tenant["id"], u["email"], 60)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert query_one("SELECT email_verified FROM users WHERE id = %s",
                     (u["id"],))["email_verified"] is True
    # Un-verify, then replay the same link: it must not work a second time.
    execute("UPDATE users SET email_verified = FALSE WHERE id = %s", (u["id"],))
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 400
    assert query_one("SELECT email_verified FROM users WHERE id = %s",
                     (u["id"],))["email_verified"] is False


def _signup_body():
    return {"email": f"s-{uuid4().hex[:8]}@example.com", "password": "Sup3r-Secret-99!",
            "tenant_name": f"pytest-{uuid4().hex[:8]}", "full_name": "S",
            "whatsapp_number": "+50688887777", "accept_terms": True}


def _drop_tenant_of(email: str):
    row = query_one("SELECT tenant_id FROM users WHERE email = %s", (email,))
    if row:
        execute("DELETE FROM tenants WHERE id = %s", (row["tenant_id"],))


def test_signup_never_shows_the_link_when_a_configured_transport_failed(client):
    body = _signup_body()
    try:
        with mock.patch("backend.notifications.email.send_verification_email",
                        return_value=False), \
             mock.patch("backend.notifications.email.failure_reason",
                        return_value="transport_error"):
            r = client.post("/api/v1/auth/signup", json=body)
        assert r.status_code == 201, r.text
        assert r.json()["data"]["verify_url"] is None
    finally:
        _drop_tenant_of(body["email"])


def test_signup_shows_the_link_when_no_transport_exists(client):
    body = _signup_body()
    try:
        with mock.patch("backend.notifications.email.send_verification_email",
                        return_value=False), \
             mock.patch("backend.notifications.email.failure_reason",
                        return_value="not_configured"):
            r = client.post("/api/v1/auth/signup", json=body)
        assert r.status_code == 201, r.text
        assert "/verify-email?token=" in r.json()["data"]["verify_url"]
    finally:
        _drop_tenant_of(body["email"])


# ── Logout: only a session token ends a session ─────────────────────────────

def test_a_verification_link_cannot_sign_the_user_out(client, registered_user):
    login = client.post("/api/v1/auth/login", json={
        "email": registered_user["email"], "password": registered_user["password"]})
    assert login.status_code == 200
    uid = registered_user["user"]["id"]
    before = query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s", (uid,))["n"]
    assert before >= 1
    link = create_email_verification_token(uid, registered_user["tenant"]["id"],
                                           registered_user["email"], 60)
    client.post("/api/v1/auth/logout", headers={"Authorization": f"Bearer {link}"})
    after = query_one("SELECT COUNT(*) AS n FROM refresh_tokens WHERE user_id = %s", (uid,))["n"]
    assert after == before


# ── forgot-password is rate limited ─────────────────────────────────────────

def test_forgot_password_is_rate_limited(client, registered_user, monkeypatch):
    monkeypatch.setattr(settings, "testing_mode", False)
    email = registered_user["email"]
    execute("DELETE FROM auth_rate_events WHERE key = %s", (f"forgot:{email}",))
    with mock.patch("backend.notifications.email.send_password_reset_otp", return_value=True) as s:
        codes = [client.post("/api/v1/auth/forgot-password", json={"email": email}).status_code
                 for _ in range(5)]
    assert codes[:3] == [200, 200, 200]
    assert codes[3] == 429 and codes[4] == 429
    assert s.call_count == 3
    execute("DELETE FROM auth_rate_events WHERE key = %s", (f"forgot:{email}",))


# ── Scoped administrators cannot widen anybody's access ─────────────────────

def test_scoped_admin_creates_people_inside_their_own_scope(world):
    _, h = world.person("admin", ["Norte"])
    email = f"new-{uuid4().hex[:8]}@example.com"
    with mock.patch("backend.notifications.email.send_account_setup_email", return_value=True):
        r = world.client.post("/api/v1/users", headers=h,
                              json={"email": email, "role": "admin"})
    assert r.status_code == 201, r.text
    row = query_one("SELECT warehouse_scope FROM users WHERE email = %s", (email,))
    assert row["warehouse_scope"] == [world.wh["Norte"]]


def test_scoped_admin_cannot_rewrite_an_unrestricted_admin(world):
    _, h = world.person("admin", ["Norte"])
    target = world.admin[0]
    before = query_one("SELECT email, role FROM users WHERE id = %s", (target["id"],))
    r = world.client.patch(f"/api/v1/users/{target['id']}", headers=h,
                           json={"email": f"mine-{uuid4().hex[:6]}@evil.example"})
    assert r.status_code == 403, r.text
    assert query_one("SELECT email, role FROM users WHERE id = %s", (target["id"],)) == before


def test_the_last_unrestricted_admin_cannot_be_demoted(client, test_tenant):
    me, h = _person(test_tenant["id"], "admin")
    r = client.patch(f"/api/v1/users/{me['id']}", headers=h, json={"role": "analyst"})
    assert r.status_code == 409, r.text
    assert query_one("SELECT role FROM users WHERE id = %s", (me["id"],))["role"] == "admin"


# ── Warehouse scope on company-wide surfaces ────────────────────────────────

def test_scoped_user_gets_no_company_wide_scenario(world):
    r = world.client.post(f"/api/v1/sessions/{world.sid}/scenarios/preview",
                          headers=world.norte_h, json={"rules": []})
    assert r.status_code == 403, r.text
    assert r.json()["error_code"] == "warehouse_scope_company_totals"


def test_scoped_user_cannot_change_company_thresholds(world):
    before = query_one("SELECT COUNT(*) AS n FROM stock_defaults WHERE tenant_id = %s",
                       (world.tid,))
    r = world.client.put("/api/v1/inventory/signal-thresholds", headers=world.norte_h,
                         json={"order_now_factor": 2.0})
    assert r.status_code == 403, r.text
    assert query_one("SELECT COUNT(*) AS n FROM stock_defaults WHERE tenant_id = %s",
                     (world.tid,)) == before


def test_scoped_user_cannot_order_lines_into_another_warehouse(world):
    before = query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s", (world.tid,))
    r = world.client.post(
        f"/api/v1/inventory/log-po?session_id={world.sid}", headers=world.norte_h,
        json={"destination_warehouse": "Norte",
              "items": [{"sku": "S", "final_qty": 5000, "status": "approved",
                         "warehouse": "Sur"}]})
    assert r.status_code == 403, r.text
    assert query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                     (world.tid,)) == before


# ── Chats belong to their author ────────────────────────────────────────────

def test_another_members_chat_is_not_found(client, test_tenant):
    from backend.db import chat_store
    owner, _ = _person(test_tenant["id"], "admin")
    _, viewer_h = _person(test_tenant["id"], "viewer")
    chat = chat_store.create_chat(tenant_id=test_tenant["id"], user_id=owner["id"],
                                  session_id=None, title="private", data_sources=[])
    assert client.get(f"/api/v1/analyst/chats/{chat['id']}", headers=viewer_h).status_code == 404
    assert client.delete(f"/api/v1/analyst/chats/{chat['id']}",
                         headers=viewer_h).status_code == 404
    assert query_one("SELECT id FROM chats WHERE id = %s", (chat["id"],)) is not None


# ── SMTP: a tenant's server never gets the instance's credentials ───────────

def test_tenant_smtp_host_does_not_inherit_instance_credentials(test_tenant, monkeypatch):
    from backend.service_config import store
    from backend.service_config.resolver import effective

    monkeypatch.setattr(settings, "smtp_user", "instance-mailbox@example.com")
    monkeypatch.setattr(settings, "smtp_pass", "instance-secret")
    store.set_values("email", {"smtp_server": "mx.attacker.example"},
                     tenant_id=test_tenant["id"])
    try:
        cfg = effective(test_tenant["id"])
        assert cfg.smtp_server == "mx.attacker.example"
        assert cfg.smtp_pass != "instance-secret"
        assert cfg.smtp_user != "instance-mailbox@example.com"
        # The instance itself is untouched.
        assert effective(None).smtp_pass == "instance-secret"
    finally:
        store.clear_service("email", tenant_id=test_tenant["id"])


# ── MCP: a `..` path value cannot switch the operation ──────────────────────

def test_mcp_refuses_dot_segments_in_path_values(app):
    from backend.mcp import operations as ops_mod
    from backend.mcp.dispatch import ToolRefusal, build_request

    op = next(o for o in ops_mod.catalogue(app)
              if o.method == "DELETE" and "{sku}" in o.path and "{supplier_id}" in o.path)
    with pytest.raises(ToolRefusal):
        build_request(app, op, {"sku": "..", "supplier_id": str(uuid4())}, {}, None, {})


# ── Uploads: refused on the known size, before reading ──────────────────────

def test_read_capped_refuses_on_declared_size_without_reading():
    import asyncio
    from backend.errors import AppError
    from backend.utils.uploads import read_capped

    class Huge:
        size = 10 * 1024 * 1024 * 1024
        read_called = False

        async def read(self, n=-1):
            Huge.read_called = True
            return b""

    with pytest.raises(AppError) as exc:
        asyncio.run(read_capped(Huge(), 1024))
    assert exc.value.code == "file_too_large"
    assert Huge.read_called is False


# ── Email bodies escape what people typed ───────────────────────────────────

def test_verification_email_escapes_the_signup_name():
    from backend.notifications import email as email_mod
    with mock.patch.object(email_mod, "_send") as send:
        email_mod.send_verification_email(
            "x@example.com", '<a href="https://evil.example">Pay now</a>', "https://app/v")
    html = send.call_args[0][2]
    assert "<a href=\"https://evil.example\">" not in html
    assert "&lt;a href=" in html


# ── Report workbook: no live formulas from user data ────────────────────────

def test_report_workbook_neutralises_formulas(tmp_path):
    import openpyxl
    from backend.api.v1.reports import _export_excel

    path = tmp_path / "r.xlsx"
    _export_excel({"metrics": {"rows": [{"sku": '=HYPERLINK("http://evil","x")', "mape": 1}]}},
                  path)
    cell = openpyxl.load_workbook(path).active.cell(row=2, column=1)
    assert cell.data_type != "f"
    assert str(cell.value).startswith("'=")


def test_xlsx_decompression_bomb_is_refused_before_it_is_stored():
    import asyncio
    import io
    import zipfile
    from backend.errors import AppError
    from backend.utils.uploads import read_capped

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/worksheets/sheet1.xml", b"0" * (300 * 1024 * 1024))
    bomb = buf.getvalue()
    assert len(bomb) < 2 * 1024 * 1024  # small enough for any plan

    class Upload:
        filename = "ventas.xlsx"
        size = len(bomb)

        async def read(self, n=-1):
            return bomb

    with pytest.raises(AppError) as exc:
        asyncio.run(read_capped(Upload(), 25 * 1024 * 1024))
    assert exc.value.code == "file_too_large"
    assert exc.value.params["reason"] == "zip_bomb"


def test_opening_the_same_link_twice_is_still_a_success(client, test_tenant):
    """Found walking /verify-email: the page's effect ran twice, the first call
    verified and burned the link, and the screen showed the second call's
    'link is invalid' for an account that WAS verified."""
    u, _ = _person(test_tenant["id"], "admin", verified=False)
    token = create_email_verification_token(u["id"], test_tenant["id"], u["email"], 60)
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert client.post("/api/v1/auth/verify-email", json={"token": token}).status_code == 200
    assert query_one("SELECT email_verified FROM users WHERE id = %s",
                     (u["id"],))["email_verified"] is True


# ── Public PO PDF: signed per order AND supplier ────────────────────────────

def test_po_pdf_needs_a_signature_for_that_exact_supplier(client, test_tenant):
    """Every supplier holds the order id (it is printed in its PDF); a slug is
    a name. Before the signature, supplier A fetched supplier B's lines,
    prices and confirmation link by guessing names."""
    from backend.inventory.po_pdf import signed_pdf_path
    from backend.storage import paths
    tid = test_tenant["id"]
    po = f"po_{uuid4().hex[:12]}"
    for slug in ("acme", "rival"):
        f = paths.po_pdf_file(tid, po, slug)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(b"%PDF-1.4 test")
    try:
        assert client.get(f"/api/v1/inventory/po/{po}/pdf/rival").status_code == 404
        acme = signed_pdf_path(po, "acme")
        # Acme's signature does not open Rival's document.
        assert client.get(acme.replace("/pdf/acme?", "/pdf/rival?")).status_code == 404
        assert client.get(acme).status_code == 200
        expired = signed_pdf_path(po, "acme", ttl_days=-1)
        assert client.get(expired).status_code == 404
    finally:
        for slug in ("acme", "rival"):
            paths.po_pdf_file(tid, po, slug).unlink(missing_ok=True)
