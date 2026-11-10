"""
Tests for supplier data health (feature 2.5) and supplier lead-time
deviation detection (feature 3.3).

Both features exist to stop a silent failure:
  2.5  POST /po/{id}/send skips suppliers with no contact channel without
       telling anyone. The health endpoint must flag EXACTLY that set — the
       tests below pin the two together so they cannot drift apart.
  3.3  The deviation rule must fire on a real shift and stay quiet on noise.
       Both directions are tested; a detector that only ever fires is as
       useless as one that never does.
"""

import uuid
from unittest import mock

import pytest

from backend.db.connection import execute, query_one
from backend.inventory import supplier_health_service as health_svc
from tests.fixtures.planning_sessions import completed_session, tenant_of


# ── Helpers ───────────────────────────────────────────────────────────────────

def _make_supplier(tenant_id: str, name: str, *, email=None, whatsapp=None,
                   lead_time_days: int = 10, active: bool = True) -> str:
    row = query_one(
        """INSERT INTO suppliers (tenant_id, name, email, whatsapp, lead_time_days, active)
           VALUES (%s, %s, %s, %s, %s, %s) RETURNING id""",
        (tenant_id, name, email, whatsapp, lead_time_days, active),
    )
    return row["id"]


def _make_po(client, headers, *, sku: str, supplier: str, qty: float = 10.0) -> str:
    resp = client.post(
        "/api/v1/inventory/log-po",
        params={"session_id": completed_session(tenant_of(headers))},
        json={"items": [{
            "sku": sku, "display_name": f"Prod {sku}", "supplier": supplier,
            "signal": "PEDIR_YA", "recommended_qty": qty,
            "final_qty": qty, "unit_cost": 1.0, "status": "approved",
        }]},
        headers=headers,
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["data"]["id"]


def _row_for(rows: list[dict], supplier: str) -> dict | None:
    return next((r for r in rows if r["supplier"] == supplier), None)


# ══════════════════════════════════════════════════════════════════════════════
# 2.5 — Supplier contact health
# ══════════════════════════════════════════════════════════════════════════════

class TestContactHealthDetection:
    def test_supplier_without_email_or_whatsapp_is_flagged(self, client, test_tenant):
        tid = test_tenant["id"]
        prov = f"SinContacto-{uuid.uuid4().hex[:6]}"
        sup_id = _make_supplier(tid, prov)

        row = _row_for(health_svc.get_contact_health(tid), prov)

        assert row is not None, "supplier with no contact channel must be flagged"
        assert row["reason"] == "no_contact"
        assert row["supplier_id"] == sup_id
        assert row["has_email"] is False
        assert row["has_whatsapp"] is False

    def test_supplier_with_email_is_not_flagged(self, client, test_tenant):
        """Negative case: having ONE channel is enough for the send path."""
        tid = test_tenant["id"]
        prov = f"ConEmail-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov, email="ventas@acme.test")

        assert _row_for(health_svc.get_contact_health(tid), prov) is None

    def test_supplier_with_only_whatsapp_is_not_flagged(self, client, test_tenant):
        tid = test_tenant["id"]
        prov = f"ConWA-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov, whatsapp="+50588887777")

        assert _row_for(health_svc.get_contact_health(tid), prov) is None

    def test_phone_alone_does_not_count_as_contact(self, client, test_tenant):
        """phone is not used by the send path, so it must not clear the flag."""
        tid = test_tenant["id"]
        prov = f"SoloTel-{uuid.uuid4().hex[:6]}"
        execute(
            "INSERT INTO suppliers (tenant_id, name, phone) VALUES (%s, %s, %s)",
            (tid, prov, "+50522223333"),
        )

        row = _row_for(health_svc.get_contact_health(tid), prov)
        assert row is not None
        assert row["reason"] == "no_contact"

    def test_supplier_on_po_with_no_supplier_record_is_flagged(self, client, auth_headers, test_tenant):
        """The easiest gap to miss: a name typed on a PO with no supplier record."""
        tid = test_tenant["id"]
        prov = f"Fantasma-{uuid.uuid4().hex[:6]}"
        _make_po(client, auth_headers, sku=f"GH-{uuid.uuid4().hex[:6]}", supplier=prov)

        row = _row_for(health_svc.get_contact_health(tid), prov)

        assert row is not None, "a supplier with no record must be flagged"
        assert row["reason"] == "no_supplier_record"
        assert row["supplier_id"] is None

    def test_inactive_supplier_is_not_flagged(self, client, test_tenant):
        tid = test_tenant["id"]
        prov = f"Inactivo-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov, active=False)

        assert _row_for(health_svc.get_contact_health(tid), prov) is None

    def test_tenant_isolation(self, client, test_tenant):
        """A flagged supplier must not leak into another tenant's health list."""
        from backend.tenants.service import create_tenant
        tid = test_tenant["id"]
        prov = f"Aislado-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov)

        other = create_tenant(f"pytest-other-{uuid.uuid4().hex[:8]}")
        try:
            assert _row_for(health_svc.get_contact_health(other["id"]), prov) is None
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


class TestContactHealthRelevance:
    def test_open_po_marks_supplier_as_relevant(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        prov = f"Pendiente-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov)
        _make_po(client, auth_headers, sku=f"REL-{uuid.uuid4().hex[:6]}", supplier=prov)

        row = _row_for(health_svc.get_contact_health(tid), prov)

        assert row["has_open_pos"] is True
        assert row["open_pos"] == 1

    def test_supplier_with_no_orders_is_flagged_but_not_relevant(self, client, test_tenant):
        """Still returned — the /hoy cart filter needs the full flagged set —
        but marked dormant so surfaces can leave it out."""
        tid = test_tenant["id"]
        prov = f"Dormido-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov)

        row = _row_for(health_svc.get_contact_health(tid), prov)

        assert row is not None
        assert row["has_open_pos"] is False
        assert row["open_pos"] == 0

    def test_received_po_no_longer_counts_as_relevant(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        prov = f"Recibido-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov)
        sku = f"RCV-{uuid.uuid4().hex[:6]}"
        po = _make_po(client, auth_headers, sku=sku, supplier=prov)

        before = _row_for(health_svc.get_contact_health(tid), prov)
        assert before["open_pos"] == 1

        resp = client.post(f"/api/v1/inventory/po/{po}/receive", json={}, headers=auth_headers)
        assert resp.status_code == 200, resp.text

        after = _row_for(health_svc.get_contact_health(tid), prov)
        assert after["open_pos"] == 0
        assert after["has_open_pos"] is False


class TestContactHealthMatchesSendBehaviour:
    """The warning's whole value is that it predicts the send outcome. If
    these ever disagree, the banner is lying to the buyer."""

    def test_flagged_suppliers_are_exactly_the_ones_send_skips(
        self, client, auth_headers, test_tenant,
    ):
        tid = test_tenant["id"]
        ok_prov      = f"Contactable-{uuid.uuid4().hex[:6]}"
        no_contact   = f"SinCanal-{uuid.uuid4().hex[:6]}"
        no_record     = f"NoRecord-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, ok_prov, email="ok@acme.test")
        _make_supplier(tid, no_contact)

        # One PO spanning all three suppliers.
        resp = client.post(
            "/api/v1/inventory/log-po",
            params={"session_id": completed_session(tenant_of(auth_headers))},
            json={"items": [
                {"sku": f"A-{uuid.uuid4().hex[:5]}", "supplier": p, "signal": "PEDIR_YA",
                 "recommended_qty": 5, "final_qty": 5,
                 "unit_cost": 1.0, "status": "approved"}
                for p in (ok_prov, no_contact, no_record)
            ]},
            headers=auth_headers,
        )
        assert resp.status_code == 201, resp.text
        po_id = resp.json()["data"]["id"]

        flagged = {
            r["supplier"] for r in health_svc.get_contact_health(tid)
            if r["has_open_pos"]
        }

        send = client.post(f"/api/v1/inventory/po/{po_id}/send", headers=auth_headers)
        assert send.status_code == 200, send.text
        data = send.json()["data"]
        skipped    = {s["supplier"] for s in data["skipped"]}
        unresolved = {u["supplier"] for u in data["unresolved"]}

        # The send now separates the two ways an order fails to reach someone:
        # a known supplier with no channel on file (skipped) vs a name that
        # matches no supplier record at all (unresolved, previously dropped in
        # silence). Contact health flags both, and must keep matching their union.
        assert skipped == {no_contact}
        assert unresolved == {no_record}
        assert flagged == skipped | unresolved, (
            f"health endpoint promised {flagged} would not be reached, "
            f"send reported skipped={skipped} unresolved={unresolved}"
        )


class TestContactHealthEndpoint:
    def test_viewer_can_read(self, client, viewer_headers):
        resp = client.get("/api/v1/inventory/suppliers/contact-health", headers=viewer_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json()["data"], list)

    def test_unauthenticated_rejected(self, client):
        resp = client.get("/api/v1/inventory/suppliers/contact-health")
        assert resp.status_code == 401

    def test_endpoint_returns_the_flagged_supplier(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        prov = f"Endpoint-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov)

        resp = client.get("/api/v1/inventory/suppliers/contact-health", headers=auth_headers)
        assert resp.status_code == 200
        assert _row_for(resp.json()["data"], prov) is not None


class TestFixingContactDataPermissionPair:
    """The banner's one-click CTA leads to PATCH /suppliers/{id}. That is the
    mutating step of feature 2.5, so it carries the permission pair: viewer
    denied with the row untouched, analyst succeeds with the row changed."""

    def test_viewer_cannot_fix_contact_and_row_is_unchanged(
        self, client, viewer_headers, test_tenant,
    ):
        tid = test_tenant["id"]
        prov = f"PermV-{uuid.uuid4().hex[:6]}"
        sup_id = _make_supplier(tid, prov)

        resp = client.patch(
            f"/api/v1/inventory/suppliers/{sup_id}",
            json={"email": "nuevo@acme.test"},
            headers=viewer_headers,
        )
        assert resp.status_code == 403

        # State unchanged in the DB…
        row = query_one("SELECT email, whatsapp FROM suppliers WHERE id = %s", (sup_id,))
        assert row["email"] is None
        assert row["whatsapp"] is None
        # …and therefore still flagged.
        assert _row_for(health_svc.get_contact_health(tid), prov) is not None

    def test_analyst_can_fix_contact_and_supplier_stops_being_flagged(
        self, client, analyst_headers, test_tenant,
    ):
        tid = test_tenant["id"]
        prov = f"PermA-{uuid.uuid4().hex[:6]}"
        sup_id = _make_supplier(tid, prov)
        assert _row_for(health_svc.get_contact_health(tid), prov) is not None

        resp = client.patch(
            f"/api/v1/inventory/suppliers/{sup_id}",
            json={"email": "compras@acme.test"},
            headers=analyst_headers,
        )
        assert resp.status_code == 200, resp.text

        row = query_one("SELECT email FROM suppliers WHERE id = %s", (sup_id,))
        assert row["email"] == "compras@acme.test"
        assert _row_for(health_svc.get_contact_health(tid), prov) is None


# ══════════════════════════════════════════════════════════════════════════════
# 3.3 — Lead-time deviation
# ══════════════════════════════════════════════════════════════════════════════

class TestDeviationRuleFires:
    """Series that MUST trigger an alert."""

    def test_clear_sustained_shift_is_detected(self):
        # Baseline hovers around 7 days, the last three land around 12.
        series = [7, 8, 7, 6, 7, 12, 12, 13]
        alert = health_svc._evaluate_supplier("Acme", series)

        assert alert is not None, "a 5-day sustained shift must fire"
        assert alert["lead_time_historical"] == 7.0
        assert alert["lead_time_recent"] == 12.0
        assert alert["deviation_days"] == 5.0
        assert alert["z_score"] >= health_svc.Z_THRESHOLD
        assert alert["n_baseline"] == 5
        assert alert["n_recent"] == 3
        # The sentence the buyer reads is built by the frontend from the code and
        # the params; the backend only ships those plus an English fallback.
        assert alert["message_code"] == "supplier_taking_longer"
        assert alert["message_params"] == {"supplier": "Acme", "recent": "12", "historical": "7"}
        assert alert["message"] == "Acme is taking 12 days, not 7"

    def test_shift_from_a_perfectly_consistent_supplier_is_detected(self):
        """MAD == 0 here; the sigma floor must still let a real shift through."""
        series = [7, 7, 7, 7, 7, 11, 11, 11]
        alert = health_svc._evaluate_supplier("Consistente", series)

        assert alert is not None
        assert alert["deviation_days"] == 4.0
        # Floor is max(1.0, 0.10 * 7) = 1.0 -> z = 4.0
        assert alert["sigma"] == 1.0
        assert alert["z_score"] == 4.0
        assert alert["severity"] == "medium"

    def test_extreme_shift_is_marked_high_severity(self):
        series = [5, 5, 5, 5, 5, 30, 30, 30]
        alert = health_svc._evaluate_supplier("Desastre", series)

        assert alert is not None
        assert alert["z_score"] >= 2 * health_svc.Z_THRESHOLD
        assert alert["severity"] == "high"

    def test_minimum_viable_history_fires(self):
        """Exactly MIN_BASELINE + MIN_RECENT observations."""
        series = [6, 6, 6, 6, 14, 14]
        alert = health_svc._evaluate_supplier("Justo", series)

        assert alert is not None
        assert alert["n_baseline"] == health_svc.MIN_BASELINE
        assert alert["n_recent"] == health_svc.MIN_RECENT


class TestDeviationRuleStaysQuiet:
    """Series that MUST NOT trigger an alert. A detector that fires on
    everything gets ignored, which is the same as not existing."""

    def test_stable_supplier_does_not_fire(self):
        series = [7, 8, 7, 6, 7, 7, 8, 7]
        assert health_svc._evaluate_supplier("Estable", series) is None

    def test_naturally_erratic_supplier_does_not_fire(self):
        """Wide historical spread -> a large sigma -> the same absolute delay
        is not evidence of a shift. This is the MAD doing its job."""
        series = [4, 14, 6, 18, 5, 16, 15, 17]
        assert health_svc._evaluate_supplier("Errático", series) is None

    def test_supplier_getting_faster_does_not_fire(self):
        """One-sided by design: good news is not an alert."""
        series = [14, 15, 14, 13, 14, 5, 5, 6]
        assert health_svc._evaluate_supplier("Mejorando", series) is None

    def test_single_freak_late_delivery_does_not_fire(self):
        """The recent window is summarised by its MEDIAN, so one outlier in a
        window of three cannot move it."""
        series = [7, 7, 7, 7, 7, 7, 40, 7]
        assert health_svc._evaluate_supplier("UnRetraso", series) is None

    def test_tiny_wobble_from_a_consistent_supplier_does_not_fire(self):
        """MAD == 0 would make z infinite; the practical-significance floor
        keeps a half-day drift off the buyer's screen."""
        series = [7, 7, 7, 7, 7, 7.5, 7.5, 7.5]
        assert health_svc._evaluate_supplier("Casi", series) is None

    @pytest.mark.parametrize("series", [
        [],
        [10],
        [10, 20],
        [7, 7, 7, 15, 15],          # baseline of 3 < MIN_BASELINE
    ])
    def test_insufficient_history_does_not_fire(self, series):
        assert health_svc._evaluate_supplier("Nuevo", series) is None


class TestDeviationFromRealReceptions:
    """End-to-end through the real reception path, not synthetic series."""

    def _observe(self, tid: str, supplier: str, days: float, seq: int) -> None:
        """Writes one real supplier_lead_time_obs row via a real PO row, so
        the reading query and its ordering are exercised too."""
        po = query_one(
            """INSERT INTO inventory_po_log (tenant_id, session_id, sku_count)
               VALUES (%s, %s, %s) RETURNING id""",
            (tid, f"sess_{uuid.uuid4().hex[:6]}", 1),
        )
        execute(
            """INSERT INTO supplier_lead_time_obs
                   (tenant_id, supplier, po_log_id, lead_time_days, observed_at)
               VALUES (%s, %s, %s, %s, NOW() + (%s || ' seconds')::interval)""",
            (tid, supplier, po["id"], days, seq),
        )

    def test_shifted_supplier_appears_stable_supplier_does_not(self, client, test_tenant):
        tid = test_tenant["id"]
        late   = f"Tarde-{uuid.uuid4().hex[:6]}"
        steady = f"Firme-{uuid.uuid4().hex[:6]}"

        for i, d in enumerate([7, 7, 8, 7, 7, 12, 12, 13]):
            self._observe(tid, late, d, i)
        for i, d in enumerate([9, 9, 10, 9, 9, 9, 10, 9]):
            self._observe(tid, steady, d, i)

        alerts = health_svc.get_lead_time_deviations(tid)
        names = {a["supplier"] for a in alerts}

        assert late in names, "supplier that drifted late must be reported"
        assert steady not in names, "stable supplier must not be reported"

        row = next(a for a in alerts if a["supplier"] == late)
        assert row["lead_time_historical"] == 7.0
        assert row["lead_time_recent"] == 12.0

    def test_receiving_pos_late_produces_an_alert(self, client, auth_headers, test_tenant):
        """Drives supplier_lead_time_obs purely through POST /po/{id}/receive."""
        tid = test_tenant["id"]
        prov = f"RealPO-{uuid.uuid4().hex[:6]}"
        _make_supplier(tid, prov, lead_time_days=5)

        # 5 baseline receptions at ~5 days, then 3 at ~15 days.
        plan = [
            ("2026-01-01", "2026-01-06"), ("2026-01-10", "2026-01-15"),
            ("2026-01-20", "2026-01-25"), ("2026-02-01", "2026-02-06"),
            ("2026-02-10", "2026-02-15"),
            ("2026-03-01", "2026-03-16"), ("2026-03-20", "2026-04-04"),
            ("2026-04-10", "2026-04-25"),
        ]
        for ordered_on, arrived_on in plan:
            sku = f"LT-{uuid.uuid4().hex[:6]}"
            po = _make_po(client, auth_headers, sku=sku, supplier=prov)
            execute(
                "UPDATE inventory_po_log SET generated_at = %s WHERE id = %s",
                (f"{ordered_on}T00:00:00Z", po),
            )
            resp = client.post(
                f"/api/v1/inventory/po/{po}/receive",
                json={"received_at": f"{arrived_on}T00:00:00Z"},
                headers=auth_headers,
            )
            assert resp.status_code == 200, resp.text

        alerts = health_svc.get_lead_time_deviations(tid)
        row = next((a for a in alerts if a["supplier"] == prov), None)

        assert row is not None, "8 real receptions shifting 5d -> 15d must alert"
        assert row["lead_time_historical"] == 5.0
        assert row["lead_time_recent"] == 15.0
        assert row["message_params"] == {"supplier": prov, "recent": "15", "historical": "5"}
        assert row["message"] == f"{prov} is taking 15 days, not 5"

    def test_tenant_isolation(self, client, test_tenant):
        from backend.tenants.service import create_tenant
        tid = test_tenant["id"]
        prov = f"Priv-{uuid.uuid4().hex[:6]}"
        for i, d in enumerate([7, 7, 8, 7, 7, 12, 12, 13]):
            self._observe(tid, prov, d, i)

        other = create_tenant(f"pytest-other-{uuid.uuid4().hex[:8]}")
        try:
            names = {a["supplier"] for a in health_svc.get_lead_time_deviations(other["id"])}
            assert prov not in names
        finally:
            execute("DELETE FROM tenants WHERE id = %s", (other["id"],))


class TestSkuSupplierUpsertDoesNotResetIsPrimary:
    """upsert_sku_supplier's ON CONFLICT branch must behave like its sibling
    update_supplier: no fields to set means no-op, not an unconditional
    write of is_primary back to the column's schema default (TRUE)."""

    def test_upsert_with_no_fields_leaves_is_primary_untouched(
        self, client, test_tenant,
    ):
        from backend.inventory import supplier_service as sup_svc

        tid = test_tenant["id"]
        sku = f"SKUSUP-{uuid.uuid4().hex[:6]}"
        sup_id = _make_supplier(tid, f"ProvLink-{uuid.uuid4().hex[:6]}")

        link = sup_svc.upsert_sku_supplier(tid, sku, sup_id, {"is_primary": False})
        assert link["is_primary"] is False

        # Re-upsert with no updatable fields at all — must not touch is_primary.
        link2 = sup_svc.upsert_sku_supplier(tid, sku, sup_id, {})
        assert link2["is_primary"] is False, (
            "upsert with empty data must not reset is_primary to the schema default"
        )


class TestLeadTimeAlertsEndpoint:
    def test_viewer_can_read(self, client, viewer_headers):
        resp = client.get("/api/v1/inventory/suppliers/lead-time-alerts", headers=viewer_headers)
        assert resp.status_code == 200
        assert isinstance(resp.json()["data"], list)

    def test_unauthenticated_rejected(self, client):
        resp = client.get("/api/v1/inventory/suppliers/lead-time-alerts")
        assert resp.status_code == 401

    def test_endpoint_reports_the_shifted_supplier(self, client, auth_headers, test_tenant):
        tid = test_tenant["id"]
        prov = f"EP-{uuid.uuid4().hex[:6]}"
        helper = TestDeviationFromRealReceptions()
        for i, d in enumerate([6, 6, 7, 6, 6, 14, 14, 15]):
            helper._observe(tid, prov, d, i)

        resp = client.get("/api/v1/inventory/suppliers/lead-time-alerts", headers=auth_headers)
        assert resp.status_code == 200
        assert prov in {a["supplier"] for a in resp.json()["data"]}


class TestDailyLeadTimeAlertJob:
    """The 8:00 UTC worker pass (backend/workers/worker.py)."""

    def test_emails_admins_about_a_drifting_supplier(self, client, test_tenant, registered_user):
        tid = test_tenant["id"]
        prov = f"Daily-{uuid.uuid4().hex[:6]}"
        helper = TestDeviationFromRealReceptions()
        for i, d in enumerate([7, 7, 8, 7, 7, 13, 13, 14]):
            helper._observe(tid, prov, d, i)

        with mock.patch(
            "backend.notifications.email.send_supplier_lead_time_alert_email"
        ) as send:
            health_svc.run_daily_supplier_lead_time_alerts()

        recipients = [c.kwargs["to"] for c in send.call_args_list]
        assert registered_user["email"] in recipients, "tenant admin must be notified"

        sent = next(
            c for c in send.call_args_list if c.kwargs["to"] == registered_user["email"]
        )
        suppliers = {d["supplier"] for d in sent.kwargs["deviations"]}
        assert prov in suppliers

    def test_no_email_when_every_supplier_is_stable(self, client, test_tenant, registered_user):
        tid = test_tenant["id"]
        prov = f"Quiet-{uuid.uuid4().hex[:6]}"
        helper = TestDeviationFromRealReceptions()
        for i, d in enumerate([9, 9, 10, 9, 9, 9, 10, 9]):
            helper._observe(tid, prov, d, i)

        with mock.patch(
            "backend.notifications.email.send_supplier_lead_time_alert_email"
        ) as send:
            health_svc.run_daily_supplier_lead_time_alerts()

        recipients = [c.kwargs["to"] for c in send.call_args_list]
        assert registered_user["email"] not in recipients, (
            "a stable supplier must not generate a daily email"
        )
