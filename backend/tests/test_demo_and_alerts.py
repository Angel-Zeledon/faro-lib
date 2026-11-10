"""
Tests for the one-click demo endpoint (POST /demo/quickstart) and the
WhatsApp-alert plumbing (users.whatsapp_number + alert send-now endpoint).
Feature spec: the 2026-07-05 proposals, sections 1.1 / 1.2 (doc retired in the
2026-08-11 docs cleanup; still in git history).
"""

from unittest import mock

import pytest

from backend.config import settings as config_settings
from backend.db.connection import query_one


class TestDemoQuickstart:
    def test_viewer_denied(self, client, viewer_headers):
        resp = client.post("/api/v1/demo/quickstart", headers=viewer_headers)
        assert resp.status_code == 403

    def test_demo_seeds_everything_and_queues_training(self, client, auth_headers, test_tenant):
        resp = client.post("/api/v1/demo/quickstart", headers=auth_headers)
        assert resp.status_code == 202, resp.text
        data = resp.json()["data"]
        sid, job_id, ds_id = data["session_id"], data["job_id"], data["dataset_id"]
        tid = test_tenant["id"]

        # Dataset row exists and its file is on disk
        ds = query_one("SELECT * FROM datasets WHERE id = %s AND tenant_id = %s", (ds_id, tid))
        assert ds is not None
        assert ds["file_type"] == "csv"
        from pathlib import Path
        assert Path(ds["file_path"]).exists()

        # Session is queued for training with the dataset attached
        sess = query_one("SELECT * FROM sessions WHERE id = %s AND tenant_id = %s", (sid, tid))
        assert sess is not None
        assert sess["status"] == "QUEUED"

        # All six config blobs were seeded
        cfg = query_one(
            "SELECT * FROM session_configs WHERE session_id = %s AND tenant_id = %s", (sid, tid)
        )
        assert cfg is not None
        for field in ("columns_cfg", "features_cfg", "models_cfg",
                      "validation_cfg", "forecast_cfg", "business_cfg"):
            assert cfg[field], f"{field} was not seeded"
        assert cfg["columns_cfg"]["schema_version"] == "canonical_v1"
        assert cfg["models_cfg"]["selected_models"] == [
            "global_lgbm", "lightgbm", "prophet", "croston", "xgboost",
        ]

        # A real job is queued
        job = query_one("SELECT * FROM jobs WHERE id = %s AND tenant_id = %s", (job_id, tid))
        assert job is not None
        assert job["status"] in ("QUEUED", "RUNNING", "COMPLETED")

        # Demo stock was seeded (all 5 SKUs on a fresh tenant)
        row = query_one(
            "SELECT COUNT(*) AS n FROM inventory_stock WHERE tenant_id = %s AND sku LIKE 'SKU-%%'",
            (tid,),
        )
        assert row["n"] >= 5

    def test_demo_returns_full_training_family(self, client, auth_headers, test_tenant):
        """The onboarding progress polls every family member, so the demo must
        return the whole granularity family (not just the base job). The bundled
        demo dataset spans ~15 months of daily data, so it fans out into at
        least the daily base + a weekly sibling."""
        resp = client.post("/api/v1/demo/quickstart", headers=auth_headers)
        assert resp.status_code == 202, resp.text
        data = resp.json()["data"]
        tid = test_tenant["id"]

        family = data.get("family")
        assert family is not None, "demo response must carry the training family"
        # The polled base job is the family's base job (finest grain).
        assert family["base_job_id"] == data["job_id"]

        members = family["sessions"]
        assert len(members) >= 2, "demo dataset should fan out into >= 2 grains"
        # Finest-first: the first member is the base, and its job is base_job_id.
        assert members[0]["job_id"] == family["base_job_id"]
        assert members[0]["session_id"] == data["session_id"]

        # Every member is a real, tagged, queued family session with its own job.
        seen_grains = set()
        for m in members:
            seen_grains.add(m["granularity"])
            sess = query_one(
                "SELECT family_id, granularity, status FROM sessions "
                "WHERE id = %s AND tenant_id = %s",
                (m["session_id"], tid),
            )
            assert sess is not None
            assert sess["family_id"] == family["family_id"]
            assert sess["granularity"] == m["granularity"]
            assert sess["status"] in ("QUEUED", "RUNNING", "COMPLETED")
            job = query_one(
                "SELECT status FROM jobs WHERE id = %s AND tenant_id = %s",
                (m["job_id"], tid),
            )
            assert job is not None
            assert job["status"] in ("QUEUED", "RUNNING", "COMPLETED")
        assert "daily" in seen_grains and "weekly" in seen_grains

    def test_demo_seed_reads_mostly_healthy(self, client, auth_headers, test_tenant):
        """The first impression must not be an alarm: of the seeded SKUs, at most
        two are urgent, a handful are 'order soon', and the majority are covered.

        The signal is computed after training, so this pins what the SEEDED
        stock implies: coverage in days (stock / recent average daily sales from
        the bundled CSV) as a multiple of the SKU's lead time, bucketed by the
        same bands as inventory/service.py (< 0.5x urgent, up to 1.0x order soon,
        up to 3x covered, beyond that surplus). Read straight from the DB rows.
        """
        import csv
        from backend.api.v1.demo import _DEMO_CSV

        resp = client.post("/api/v1/demo/quickstart", headers=auth_headers)
        assert resp.status_code == 202, resp.text

        sales: dict[str, list[float]] = {}
        with open(_DEMO_CSV, encoding="utf-8", newline="") as fh:
            for row in csv.DictReader(fh):
                sales.setdefault(row["sku"], []).append(float(row["cantidad"]))

        from backend.db.connection import query as query_all
        rows = query_all(
            "SELECT sku, current_stock, lead_time_days FROM inventory_stock "
            "WHERE tenant_id = %s", (test_tenant["id"],),
        )
        assert len(rows) >= 12, "a one-SKU-in-five alarm is what a 5-SKU demo showed"

        buckets = {"urgent": 0, "soon": 0, "ok": 0, "surplus": 0}
        for r in rows:
            recent = sales[r["sku"]][-90:]
            coverage_days = float(r["current_stock"]) / (sum(recent) / len(recent))
            ratio = coverage_days / float(r["lead_time_days"])
            if ratio < 0.5:
                buckets["urgent"] += 1
            elif ratio <= 1.0:
                buckets["soon"] += 1
            elif ratio < 3.0:
                buckets["ok"] += 1
            else:
                buckets["surplus"] += 1

        assert buckets["urgent"] in (1, 2), buckets
        assert 2 <= buckets["soon"] <= 4, buckets
        assert buckets["ok"] > len(rows) / 2, buckets
        assert sum(buckets.values()) == len(rows)

    def test_demo_does_not_overwrite_existing_stock(self, client, auth_headers, test_tenant):
        # Pre-set a stock value the demo would otherwise change
        put = client.put(
            "/api/v1/inventory/stock/SKU-001",
            json={"current_stock": 777, "lead_time_days": 3},
            headers=auth_headers,
        )
        assert put.status_code == 200

        resp = client.post("/api/v1/demo/quickstart", headers=auth_headers)
        assert resp.status_code == 202
        assert "SKU-001" not in resp.json()["data"]["stock_seeded"]

        row = query_one(
            "SELECT current_stock FROM inventory_stock WHERE tenant_id = %s AND sku = 'SKU-001'",
            (test_tenant["id"],),
        )
        assert float(row["current_stock"]) == 777.0


class TestWhatsappNumber:
    def test_set_and_clear_whatsapp_number(self, client, auth_headers, registered_user, test_tenant):
        resp = client.patch(
            "/api/v1/users/me",
            json={"whatsapp_number": "+573001234567"},
            headers=auth_headers,
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["data"]["whatsapp_number"] == "+573001234567"

        # Independent DB verification
        row = query_one(
            "SELECT whatsapp_number FROM users WHERE tenant_id = %s AND email = %s",
            (test_tenant["id"], registered_user["email"]),
        )
        assert row["whatsapp_number"] == "+573001234567"

        # Empty string clears it (opt-out)
        resp = client.patch("/api/v1/users/me", json={"whatsapp_number": ""}, headers=auth_headers)
        assert resp.status_code == 200
        row = query_one(
            "SELECT whatsapp_number FROM users WHERE tenant_id = %s AND email = %s",
            (test_tenant["id"], registered_user["email"]),
        )
        assert row["whatsapp_number"] is None

    def test_invalid_number_rejected(self, client, auth_headers):
        for bad in ("3001234567", "+0012345", "hola", "+57 300 123"):
            resp = client.patch(
                "/api/v1/users/me", json={"whatsapp_number": bad}, headers=auth_headers
            )
            assert resp.status_code == 422, f"'{bad}' should be rejected, got {resp.status_code}"


class TestAlertSendNow:
    def test_viewer_denied(self, client, viewer_headers):
        resp = client.post(
            "/api/v1/inventory/alerts/send-now",
            params={"session_id": "sess_x"},
            headers=viewer_headers,
        )
        assert resp.status_code == 403

    def test_no_risk_no_send(self, client, auth_headers, test_session, registered_user):
        # A COMPLETED session with no forecast stored has no inventory status
        # items → nothing to alert. (This used a DRAFT session and expected the
        # same 202: an alert computed on a run that never trained. An unfinished
        # session is now refused, see test_an_unfinished_session_is_refused.)
        from backend.db.connection import execute
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s AND tenant_id = %s",
                (test_session["id"], registered_user["tenant"]["id"]))
        resp = client.post(
            "/api/v1/inventory/alerts/send-now",
            params={"session_id": test_session["id"]},
            headers=auth_headers,
        )
        assert resp.status_code == 202
        assert resp.json()["data"]["sent"] is False
        # A stable code, never a Spanish sentence from backend logic.
        assert resp.json()["data"]["reason"] == "no_skus_at_risk"

    def test_an_unfinished_session_is_refused(self, client, auth_headers, test_session):
        with mock.patch(
            "backend.notifications.email.send_inventory_alert_email", return_value=True
        ) as send:
            resp = client.post(
                "/api/v1/inventory/alerts/send-now",
                params={"session_id": test_session["id"]},
                headers=auth_headers,
            )
        assert resp.status_code == 409, resp.text
        assert resp.json()["error_code"] == "planning_session_not_usable"
        assert resp.json()["error_params"] == {"reason": "not_completed"}
        assert send.call_count == 0


class TestWhatsappTransport:
    @pytest.mark.offline
    def test_not_configured_is_noop(self):
        from backend.notifications import whatsapp

        with mock.patch.object(config_settings, "twilio_account_sid", ""):
            assert whatsapp.send_whatsapp("+573001234567", "hola") is False

    # NOTE: this targets _transport_send, not _send — conftest patches _send
    # session-wide (the .env carries real Twilio creds).
    @pytest.mark.offline
    def test_configured_posts_to_twilio(self):
        from backend.notifications import whatsapp

        fake_resp = mock.Mock(status_code=201)
        fake_resp.raise_for_status = mock.Mock()
        with mock.patch.object(config_settings, "twilio_account_sid", "AC123"), \
             mock.patch.object(config_settings, "twilio_auth_token", "tok"), \
             mock.patch.object(config_settings, "twilio_whatsapp_from", "whatsapp:+14155238886"), \
             mock.patch("httpx.post", return_value=fake_resp) as post:
            whatsapp._transport_send("+573001234567", "hola", None)
        args, kwargs = post.call_args
        assert "AC123" in args[0]
        assert kwargs["data"]["To"] == "whatsapp:+573001234567"
        assert kwargs["data"]["Body"] == "hola"

    @pytest.mark.offline
    def test_send_whatsapp_reports_transport_success(self):
        from backend.notifications import whatsapp

        with mock.patch.object(config_settings, "twilio_account_sid", "AC123"), \
             mock.patch.object(config_settings, "twilio_auth_token", "tok"), \
             mock.patch.object(config_settings, "twilio_whatsapp_from", "whatsapp:+14155238886"), \
             mock.patch.object(whatsapp, "_send") as transport:
            assert whatsapp.send_whatsapp("+573001234567", "hola") is True
            # The fourth argument is the tenant scope, added on 2026-09-13 so a
            # tenant that pasted its own Twilio sender messages its own people
            # from it. None here means the instance's channel.
            transport.assert_called_once_with("+573001234567", "hola", None, None)
            transport.side_effect = RuntimeError("twilio down")
            assert whatsapp.send_whatsapp("+573001234567", "hola") is False

    @pytest.mark.offline
    def test_alert_text_contains_items_and_url(self):
        from backend.notifications.whatsapp import build_inventory_alert_text

        text = build_inventory_alert_text(
            [{"sku": "SKU-001", "display_name": "Aceite 1L", "coverage_days": 2.0,
              "recommended_qty": 120}],
            [{"sku": "SKU-002"}],
            "http://localhost:5000/hoy",
        )
        assert "Aceite 1L" in text
        assert "120" in text
        assert "http://localhost:5000/hoy" in text
        assert "🔴" in text and "🟡" in text


class TestResendTransport:
    # NOTE: these call _transport_send, not _send — conftest patches _send
    # globally (so signups in other tests never send real email), which would
    # make assertions here trivially pass against the mock.

    @pytest.mark.offline
    def test_resend_used_when_key_present(self):
        from backend.notifications import email as email_mod

        fake_resp = mock.Mock(status_code=200)
        fake_resp.raise_for_status = mock.Mock()
        with mock.patch.object(config_settings, "resend_api_key", "re_test_123"), \
             mock.patch("httpx.post", return_value=fake_resp) as post:
            email_mod._transport_send("dest@example.com", "Prueba", "<b>hola</b>")
        args, kwargs = post.call_args
        assert args[0] == "https://api.resend.com/emails"
        assert kwargs["headers"]["Authorization"] == "Bearer re_test_123"
        assert kwargs["json"]["to"] == ["dest@example.com"]

    @pytest.mark.offline
    def test_no_transport_raises_and_contacts_no_provider(self):
        """
        With no credentials the dispatch raises instead of returning quietly.
        A silent return here is what let every `try: _send() ... return True`
        caller report an invite or a purchase order as sent to nobody.
        """
        from backend.notifications import email as email_mod

        with mock.patch.object(config_settings, "resend_api_key", ""), \
             mock.patch.object(config_settings, "smtp_user", ""), \
             mock.patch("httpx.post") as post, \
             mock.patch("smtplib.SMTP") as smtp:
            with pytest.raises(email_mod.EmailNotConfigured):
                email_mod._transport_send("dest@example.com", "Prueba", "<b>hola</b>")
        post.assert_not_called()
        smtp.assert_not_called()

class TestSmtpTransport:
    """The SMTP sender speaks both TLS styles, verifies the certificate and has a deadline."""

    @pytest.mark.offline
    @pytest.mark.parametrize("port", [587, 2525])
    def test_starttls_ports_negotiate_tls_with_a_verified_context_and_a_timeout(self, port):
        from backend.notifications import email as email_mod

        with mock.patch.object(config_settings, "smtp_server", "smtp.example.com"), \
             mock.patch.object(config_settings, "smtp_port", port), \
             mock.patch.object(config_settings, "smtp_user", "me@example.com"), \
             mock.patch.object(config_settings, "smtp_pass", "secret"), \
             mock.patch("smtplib.SMTP") as plain, mock.patch("smtplib.SMTP_SSL") as ssl_cls:
            email_mod._send_smtp("dest@example.com", "Prueba", "<b>hola</b>")

        ssl_cls.assert_not_called()
        args, kwargs = plain.call_args
        assert args == ("smtp.example.com", port)
        assert kwargs["timeout"] == email_mod._SMTP_TIMEOUT_SECONDS
        server = plain.return_value.__enter__.return_value
        starttls_kwargs = server.starttls.call_args.kwargs
        assert starttls_kwargs["context"].verify_mode.name == "CERT_REQUIRED"
        server.login.assert_called_once_with("me@example.com", "secret")
        server.sendmail.assert_called_once()

    @pytest.mark.offline
    def test_port_465_uses_implicit_tls_and_never_calls_starttls(self):
        from backend.notifications import email as email_mod

        with mock.patch.object(config_settings, "smtp_server", "smtp.example.com"), \
             mock.patch.object(config_settings, "smtp_port", 465), \
             mock.patch.object(config_settings, "smtp_user", "me@example.com"), \
             mock.patch.object(config_settings, "smtp_pass", "secret"), \
             mock.patch("smtplib.SMTP") as plain, mock.patch("smtplib.SMTP_SSL") as ssl_cls:
            email_mod._send_smtp("dest@example.com", "Prueba", "<b>hola</b>")

        plain.assert_not_called()
        args, kwargs = ssl_cls.call_args
        assert args == ("smtp.example.com", 465)
        assert kwargs["timeout"] == email_mod._SMTP_TIMEOUT_SECONDS
        assert kwargs["context"].verify_mode.name == "CERT_REQUIRED"
        server = ssl_cls.return_value.__enter__.return_value
        server.starttls.assert_not_called()
        server.login.assert_called_once_with("me@example.com", "secret")

    @pytest.mark.offline
    def test_a_login_failure_raises_instead_of_reporting_a_send(self):
        import smtplib
        from backend.notifications import email as email_mod

        with mock.patch.object(config_settings, "resend_api_key", ""), \
             mock.patch.object(config_settings, "smtp_user", "me@example.com"), \
             mock.patch.object(config_settings, "smtp_pass", "wrong"), \
             mock.patch("smtplib.SMTP") as plain:
            server = plain.return_value.__enter__.return_value
            server.login.side_effect = smtplib.SMTPAuthenticationError(535, b"bad credentials")
            with pytest.raises(smtplib.SMTPAuthenticationError):
                email_mod._transport_send("dest@example.com", "Prueba", "<b>hola</b>")
        server.sendmail.assert_not_called()

