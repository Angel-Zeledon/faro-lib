"""Approve or reject a purchase order from a message: the four routes ported
from Rust (`approval-links` public page + decision, and the order's resend and
revoke routes).

Every state change is read back from `po_approval_links`, `po_approvals`,
`inventory_po_log`, `outbound_messages` and the activity log; every refusal is
asserted with the same tables unchanged. The issuing at request time and the
service-level decision rules are covered by `test_po_approval_links.py`.
"""

from __future__ import annotations

import hashlib
import json
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.config import settings
from backend.db.connection import execute, query, query_one
from backend.inventory import po_approval_service as svc
from backend.inventory import roi_service
from backend.users import service as user_svc

PUBLIC = "/api/v1/approval-links"
NEUTRAL = "approval_link_not_found"


def _po(tid, qty=100, cost=60.0, warehouse=None):
    return roi_service.log_po_generation(
        tid, "sess-test",
        [{"sku": f"A-{uuid4().hex[:6]}", "final_qty": qty, "unit_cost": cost, "status": "approved",
          "supplier": "Acme", "display_name": "Widget"}],
        destination_warehouse=warehouse,
    )["id"]


def _person(tid, role, *, approver=False, scope=None):
    email = f"{role}-{uuid4().hex[:8]}@example.com"
    user = user_svc.create_user(tenant_id=tid, email=email, password="TestPass123!", role=role,
                                full_name=f"{role.title()} {uuid4().hex[:4]}")
    user_svc.mark_verified(tid, user["id"])
    if approver:
        execute("UPDATE users SET can_approve_po = TRUE WHERE id = %s", (user["id"],))
    if scope is not None:
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s",
                (json.dumps(scope), user["id"]))
    token = create_access_token(user["id"], tid, role, email_verified=True)
    return {**user, "email": email, "headers": {"Authorization": f"Bearer {token}"}}


def _rule(tid, threshold=5000, below=None):
    execute("INSERT INTO po_approval_rules (tenant_id, threshold, self_approve_below, created_by) "
            "VALUES (%s, %s, %s, 'test')", (tid, threshold, below))


def _hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


@pytest.fixture(autouse=True)
def _on(client, monkeypatch):
    monkeypatch.setattr(settings, "approval_links_enabled", True)
    from backend.notifications import email as email_mod
    monkeypatch.setattr(email_mod, "send_po_approval_request_email", lambda **kw: True)
    monkeypatch.setattr(email_mod, "send_po_approval_decision_email", lambda **kw: True)


class World:
    def __init__(self, client, tid):
        self.client, self.tid = client, tid
        self.requester = _person(tid, "analyst")
        self.a1 = _person(tid, "admin", approver=True)
        self.a2 = _person(tid, "analyst", approver=True)
        self.viewer = _person(tid, "viewer")
        _rule(tid)
        self.po = _po(tid)
        r = client.post(f"/api/v1/inventory/po/{self.po}/approval/request", headers=self.requester["headers"])
        assert r.status_code == 200, r.text

    # `issue()` rotates the tokens the request made, so the raw tokens are only
    # known from the outbox rows it queues.
    def issue(self, headers=None):
        r = self.client.post(f"/api/v1/inventory/po/{self.po}/approval/links",
                             headers=headers or self.requester["headers"])
        assert r.status_code == 200, r.text
        return r.json()["data"]

    def token_for(self, person):
        row = query_one(
            """SELECT params FROM outbound_messages WHERE tenant_id = %s AND recipient = %s
                  AND kind = 'po_approval_request' ORDER BY created_at DESC LIMIT 1""",
            (self.tid, person["email"]))
        return row["params"]["decision_token"]

    def links(self):
        return query("SELECT * FROM po_approval_links WHERE po_log_id = %s ORDER BY approver_id, channel",
                     (self.po,))

    def approval(self):
        return query_one("SELECT * FROM po_approvals WHERE po_log_id = %s", (self.po,))

    def po_row(self):
        return query_one("SELECT approval_status, approved_amount FROM inventory_po_log WHERE id = %s",
                         (self.po,))

    def snapshot(self):
        return (
            [(r["id"], r["token_hash"], r["used_at"], r["revoked_at"], r["revoked_reason"], r["expires_at"])
             for r in self.links()],
            {k: v for k, v in self.approval().items()},
            self.po_row(),
            query_one("SELECT COUNT(*) AS n FROM activity_logs WHERE tenant_id = %s", (self.tid,))["n"],
            query_one("SELECT COUNT(*) AS n FROM outbound_messages WHERE tenant_id = %s", (self.tid,))["n"],
        )

    def get(self, token, **kw):
        return self.client.get(f"{PUBLIC}/{token}", **kw)

    def decide(self, token, body, **kw):
        return self.client.post(f"{PUBLIC}/{token}/decision", json=body, **kw)


@pytest.fixture
def w(client, test_tenant):
    world = World(client, test_tenant["id"])
    world.issue()
    return world


def _neutral(resp):
    assert resp.status_code == 404, resp.text
    body = resp.json()
    assert body["error_code"] == NEUTRAL
    assert body["detail"] == "This link is not valid or is no longer available"
    assert body["error_params"] == {}
    return body


def _no_store(resp):
    assert resp.headers["cache-control"] == "no-store"
    assert resp.headers["referrer-policy"] == "no-referrer"
    assert resp.headers["x-robots-tag"] == "noindex, nofollow"


# ── Issuing and revoking (signed in) ─────────────────────────────────────────

class TestIssue:
    def test_one_hashed_expiring_link_per_approver_and_never_for_the_requester(self, w):
        out = w.issue()
        assert out["po_log_id"] == w.po and out["approvers"] == 2 and out["links"] == 2
        assert out["queued"] == {"email": 2, "whatsapp": 0}
        rows = w.links()
        assert {r["approver_id"] for r in rows} == {w.a1["id"], w.a2["id"]}
        assert all(r["channel"] == "email" and r["scope"] == "decide" and r["used_at"] is None for r in rows)
        assert all(r["approval_id"] == w.approval()["id"] for r in rows)
        for person in (w.a1, w.a2):
            token = w.token_for(person)
            mine = [r for r in rows if r["approver_id"] == person["id"]][0]
            assert mine["token_hash"] == _hash(token) and token not in json.dumps(
                [dict(r, expires_at=str(r["expires_at"])) for r in rows], default=str)
        hours = query_one("SELECT EXTRACT(EPOCH FROM (expires_at - NOW()))/3600 AS h FROM po_approval_links "
                          "WHERE po_log_id = %s LIMIT 1", (w.po,))["h"]
        assert 71 < float(hours) <= 72
        [ev] = [e for e in query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = %s "
                                 "ORDER BY created_at DESC", (w.tid, "purchase.approval_links_sent"))][:1]
        assert ev["resource"] == w.po and ev["context"]["count"] == 2

    def test_re_issuing_rotates_the_token_and_the_old_link_dies(self, w):
        old = w.token_for(w.a1)
        before = w.get(old)
        assert before.status_code == 200
        w.issue()
        new = w.token_for(w.a1)
        assert new != old
        _neutral(w.get(old))
        assert w.get(new).status_code == 200

    def test_a_used_link_is_never_reopened_by_re_issuing(self, w):
        token = w.token_for(w.a2)
        assert w.decide(token, {"decision": "approved"}).status_code == 200
        # The request is decided now: nothing is open to resend.
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links", headers=w.requester["headers"])
        assert r.status_code == 409 and r.json()["error_code"] == "po_approval_not_requested"
        _neutral(w.get(token))

    def test_a_viewer_is_refused_and_nothing_is_queued(self, w):
        before = w.snapshot()
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links", headers=w.viewer["headers"])
        assert r.status_code == 403 and r.json()["error_code"] == "role_not_permitted"
        assert w.snapshot() == before

    def test_the_switch_off_issues_nothing_and_answers_as_if_no_link_existed(self, w, monkeypatch):
        old = w.token_for(w.a1)
        monkeypatch.setattr(settings, "approval_links_enabled", False)
        before = w.snapshot()
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links", headers=w.requester["headers"])
        assert r.status_code == 409 and r.json()["error_code"] == "approval_links_disabled"
        _neutral(w.get(old))
        assert w.snapshot() == before

    def test_it_needs_an_open_request_and_an_order_of_the_caller(self, client, test_tenant, make_tenant_user_headers):
        tid = test_tenant["id"]
        analyst = _person(tid, "analyst")
        _rule(tid)
        po = _po(tid)
        r = client.post(f"/api/v1/inventory/po/{po}/approval/links", headers=analyst["headers"])
        assert r.status_code == 409 and r.json()["error_code"] == "po_approval_not_requested"
        assert query("SELECT 1 FROM po_approval_links WHERE po_log_id = %s", (po,)) == []
        other = make_tenant_user_headers(role="analyst")
        r = client.post(f"/api/v1/inventory/po/{po}/approval/links", headers=other)
        assert r.status_code == 404 and r.json()["error_code"] == "po_not_found"

    def test_a_chained_request_is_not_decidable_from_a_message(self, w):
        execute("UPDATE po_approvals SET chain_levels = '[]'::jsonb WHERE po_log_id = %s", (w.po,))
        before = w.snapshot()
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links", headers=w.requester["headers"])
        assert r.status_code == 409 and r.json()["error_code"] == "approval_links_chain_unsupported"
        _neutral(w.get(w.token_for(w.a1)))
        assert w.snapshot() == before

    def test_whatsapp_only_for_a_verified_number_and_only_the_link(self, w, monkeypatch):
        from backend.notifications import whatsapp as wa
        monkeypatch.setattr(wa, "is_configured", lambda tenant_id=None: True)
        execute("UPDATE users SET whatsapp_number = '+50688887777', whatsapp_verified_at = NOW() "
                "WHERE id = %s", (w.a1["id"],))
        execute("UPDATE users SET whatsapp_number = '+50688886666' WHERE id = %s", (w.a2["id"],))
        out = w.issue()
        assert out["queued"] == {"email": 2, "whatsapp": 1} and out["links"] == 3
        [msg] = query("SELECT * FROM outbound_messages WHERE tenant_id = %s AND channel = 'whatsapp'", (w.tid,))
        assert msg["kind"] == "po_approval_link" and msg["recipient"] == "+50688887777"
        assert set(msg["params"]) == {"po_log_id", "amount", "decision_token", "approver_id"}
        link = query_one("SELECT token_hash FROM po_approval_links WHERE channel = 'whatsapp' AND po_log_id = %s",
                         (w.po,))
        assert link["token_hash"] == _hash(msg["params"]["decision_token"])

    def test_re_sending_is_rate_limited_per_order(self, w, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)
        execute("DELETE FROM auth_rate_events WHERE key = %s", (f"approval_link:issue:{w.po}",))
        for _ in range(5):
            assert w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links",
                                 headers=w.requester["headers"]).status_code == 200
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links", headers=w.requester["headers"])
        assert r.status_code == 429 and r.json()["error_code"] == "too_many_attempts"

    def test_a_scoped_caller_outside_the_orders_warehouse_is_refused(self, w):
        wid = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s) RETURNING id",
                        (w.tid, f"Other-{uuid4().hex[:5]}"))["id"]
        scoped = _person(w.tid, "analyst", scope=[wid])
        before = w.snapshot()
        elsewhere = _po(w.tid, warehouse=f"Elsewhere-{uuid4().hex[:5]}")
        r = w.client.post(f"/api/v1/inventory/po/{elsewhere}/approval/links", headers=scoped["headers"])
        assert r.status_code == 403
        assert query("SELECT 1 FROM po_approval_links WHERE po_log_id = %s", (elsewhere,)) == []
        assert w.snapshot() == before


class TestRevoke:
    def test_it_kills_every_open_link_and_is_audited(self, w):
        old = w.token_for(w.a1)
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links/revoke", headers=w.requester["headers"])
        assert r.status_code == 200 and r.json()["data"] == {"po_log_id": w.po, "revoked": 2}
        rows = w.links()
        assert all(r["revoked_at"] is not None and r["revoked_reason"] == "revoked"
                   and r["revoked_by"] == w.requester["id"] and r["used_at"] is None for r in rows)
        _neutral(w.get(old))
        [ev] = query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = 'purchase.approval_links_revoked'",
                     (w.tid,))
        assert ev["resource"] == w.po and ev["context"]["count"] == 2
        # the request itself is untouched
        assert w.approval()["status"] == "requested"

    def test_repeating_it_revokes_nothing_and_writes_no_second_event(self, w):
        url = f"/api/v1/inventory/po/{w.po}/approval/links/revoke"
        w.client.post(url, headers=w.requester["headers"])
        r = w.client.post(url, headers=w.requester["headers"])
        assert r.status_code == 200 and r.json()["data"]["revoked"] == 0
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                         "AND action = 'purchase.approval_links_revoked'", (w.tid,))) == 1

    def test_a_viewer_is_refused_and_the_links_stay_open(self, w):
        before = w.snapshot()
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links/revoke", headers=w.viewer["headers"])
        assert r.status_code == 403
        assert w.snapshot() == before

    def test_another_tenant_cannot_revoke_and_an_unknown_order_is_404(self, w, make_tenant_user_headers):
        other = make_tenant_user_headers(role="analyst")
        before = w.snapshot()
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/links/revoke", headers=other)
        assert r.status_code == 404 and r.json()["error_code"] == "po_not_found"
        r = w.client.post(f"/api/v1/inventory/po/{uuid4()}/approval/links/revoke", headers=w.requester["headers"])
        assert r.status_code == 404
        assert w.snapshot() == before


# ── The public page ──────────────────────────────────────────────────────────

class TestPage:
    def test_the_page_shows_the_summary_and_no_cost_data_beyond_the_total(self, w):
        r = w.get(w.token_for(w.a1))
        assert r.status_code == 200, r.text
        _no_store(r)
        d = r.json()["data"]
        assert set(d) == {"reference", "buyer", "amount", "currency", "requested_by_name", "requested_at",
                          "note", "warehouse", "suppliers", "line_count", "lines", "can_approve",
                          "can_reject", "approver_name", "expires_at", "comment_max"}
        assert d["amount"] == pytest.approx(6000) and d["suppliers"] == ["Acme"]
        assert d["line_count"] == 1 and d["comment_max"] == 500
        assert d["can_approve"] is True and d["can_reject"] is True
        assert d["approver_name"] == w.a1["full_name"] and d["requested_by_name"] == w.requester["full_name"]
        assert set(d["lines"][0]) == {"sku", "name", "quantity", "supplier"}
        assert d["lines"][0]["name"] == "Widget" and d["lines"][0]["quantity"] == 100
        assert d["currency"]["code"]
        assert "unit_cost" not in json.dumps(d) and "token" not in json.dumps(d)

    def test_a_get_changes_nothing_however_often_a_scanner_prefetches_it(self, w):
        token = w.token_for(w.a1)
        before = w.snapshot()
        for _ in range(5):
            assert w.get(token).status_code == 200
        assert w.snapshot() == before
        assert w.links()[0]["last_viewed_at"] is None

    def test_every_bad_link_is_the_same_answer_with_the_same_headers(self, w):
        token = w.token_for(w.a1)
        bad = {
            "unknown": "A" * 43,
            "malformed": "short",
            "garbage": "x" * 500,
        }
        bodies = []
        for token_ in bad.values():
            r = w.get(token_)
            bodies.append(_neutral(r))
            _no_store(r)
        # used, revoked and expired look exactly the same
        execute("UPDATE po_approval_links SET expires_at = NOW() - INTERVAL '1 minute' WHERE token_hash = %s",
                (_hash(token),))
        r = w.get(token)
        bodies.append(_neutral(r))
        _no_store(r)
        assert all(b == bodies[0] for b in bodies)

    def test_the_switch_off_answers_as_if_no_link_existed(self, w, monkeypatch):
        token = w.token_for(w.a1)
        monkeypatch.setattr(settings, "approval_links_enabled", False)
        _neutral(w.get(token))
        _neutral(w.decide(token, {"decision": "approved"}))
        assert w.approval()["status"] == "requested"

    def test_an_approver_who_lost_the_flag_or_was_deactivated_can_no_longer_use_the_link(self, w):
        token = w.token_for(w.a2)
        execute("UPDATE users SET can_approve_po = FALSE WHERE id = %s", (w.a2["id"],))
        _neutral(w.get(token))
        before = w.snapshot()
        _neutral(w.decide(token, {"decision": "approved"}))
        assert w.snapshot() == before
        execute("UPDATE users SET can_approve_po = TRUE, status = 'inactive' WHERE id = %s", (w.a2["id"],))
        _neutral(w.get(token))

    def test_a_demoted_approver_cannot_decide_even_with_a_valid_link(self, w):
        token = w.token_for(w.a2)
        execute("UPDATE users SET role = 'viewer' WHERE id = %s", (w.a2["id"],))
        _neutral(w.get(token))
        before = w.snapshot()
        _neutral(w.decide(token, {"decision": "approved"}))
        assert w.snapshot() == before

    def test_a_cancelled_order_is_not_decided_from_a_message(self, w):
        token = w.token_for(w.a1)
        execute("UPDATE inventory_po_log SET cancelled_at = NOW() WHERE id = %s", (w.po,))
        _neutral(w.get(token))
        before = w.snapshot()
        _neutral(w.decide(token, {"decision": "approved"}))
        assert w.snapshot() == before

    def test_a_warehouse_scoped_approver_cannot_see_or_decide_an_order_outside_their_scope(self, client, test_tenant):
        tid = test_tenant["id"]
        wid = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s) RETURNING id",
                        (tid, f"North-{uuid4().hex[:5]}"))["id"]
        requester = _person(tid, "analyst")
        scoped = _person(tid, "analyst", approver=True, scope=[wid])
        _rule(tid)
        po = _po(tid, warehouse=f"Elsewhere-{uuid4().hex[:5]}")
        client.post(f"/api/v1/inventory/po/{po}/approval/request", headers=requester["headers"])
        client.post(f"/api/v1/inventory/po/{po}/approval/links", headers=requester["headers"])
        token = query_one("SELECT params FROM outbound_messages WHERE recipient = %s AND kind = 'po_approval_request'",
                          (scoped["email"],))["params"]["decision_token"]
        _neutral(client.get(f"{PUBLIC}/{token}"))
        _neutral(client.post(f"{PUBLIC}/{token}/decision", json={"decision": "approved"}))
        assert query_one("SELECT status FROM po_approvals WHERE po_log_id = %s", (po,))["status"] == "requested"

    def test_a_decided_request_answers_neutral_for_every_other_link(self, w):
        t1, t2 = w.token_for(w.a1), w.token_for(w.a2)
        assert w.decide(t1, {"decision": "approved"}).status_code == 200
        _neutral(w.get(t2))
        _neutral(w.decide(t2, {"decision": "rejected", "comment": "too late for that"}))
        assert w.approval()["status"] == "approved"


# ── The decision ─────────────────────────────────────────────────────────────

class TestDecision:
    def test_approving_runs_the_in_app_path_and_leaves_the_trail(self, w):
        t1, t2 = w.token_for(w.a1), w.token_for(w.a2)
        r = w.decide(t1, {"decision": "approved", "comment": "ok by me"})
        assert r.status_code == 200, r.text
        _no_store(r)
        data = r.json()["data"]
        assert data["decided"] is True and data["decision"] == "approved" and data["reference"]
        a = w.approval()
        assert a["status"] == "approved" and a["decided_by"] == w.a1["id"]
        assert a["decided_channel"] == "message" and a["comment"] == "ok by me" and a["decided_at"] is not None
        assert w.po_row()["approval_status"] == "approved"
        assert w.po_row()["approved_amount"] == pytest.approx(6000)
        by_hash = {r["token_hash"]: r for r in w.links()}
        used = by_hash[_hash(t1)]
        assert used["used_at"] is not None and used["used_decision"] == "approved"
        other = by_hash[_hash(t2)]
        assert other["used_at"] is None and other["revoked_reason"] == "decided" and other["revoked_at"]
        [ev] = query("SELECT * FROM activity_logs WHERE tenant_id = %s AND action = 'purchase.approval_approved'",
                     (w.tid,))
        assert ev["user_id"] == w.a1["id"] and ev["resource"] == w.po
        assert ev["context"]["channel"] == "message" and ev["context"]["decision_comment"] == "ok by me"
        assert ev["context"]["value"] == pytest.approx(6000)

    def test_rejecting_needs_its_reason_and_the_link_survives_the_refusal(self, w):
        token = w.token_for(w.a1)
        before = w.snapshot()
        for body in ({"decision": "rejected"}, {"decision": "rejected", "comment": "no"}):
            r = w.decide(token, body)
            assert r.status_code == 422 and r.json()["error_code"] == "po_approval_reason_required"
            _no_store(r)
        assert w.snapshot() == before
        r = w.decide(token, {"decision": "rejected", "comment": "too expensive this month"})
        assert r.status_code == 200 and r.json()["data"]["decision"] == "rejected"
        a = w.approval()
        assert a["status"] == "rejected" and a["decided_channel"] == "message"
        po = w.po_row()
        assert po["approval_status"] == "rejected" and po["approved_amount"] is None
        assert query_one("SELECT used_decision FROM po_approval_links WHERE token_hash = %s",
                         (_hash(token),))["used_decision"] == "rejected"
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'purchase.approval_rejected'",
                         (w.tid,))) == 1

    def test_replaying_a_used_link_is_the_neutral_answer_and_changes_nothing(self, w):
        token = w.token_for(w.a1)
        assert w.decide(token, {"decision": "approved"}).status_code == 200
        before = w.snapshot()
        for body in ({"decision": "approved"}, {"decision": "rejected", "comment": "changed my mind"}):
            r = w.decide(token, body)
            _neutral(r)
            _no_store(r)
        _neutral(w.get(token))
        assert w.snapshot() == before

    def test_an_expired_or_revoked_link_decides_nothing(self, w):
        t1, t2 = w.token_for(w.a1), w.token_for(w.a2)
        execute("UPDATE po_approval_links SET expires_at = NOW() - INTERVAL '1 second' WHERE token_hash = %s",
                (_hash(t1),))
        execute("UPDATE po_approval_links SET revoked_at = NOW() WHERE token_hash = %s", (_hash(t2),))
        before = w.snapshot()
        _neutral(w.decide(t1, {"decision": "approved"}))
        _neutral(w.decide(t2, {"decision": "approved"}))
        assert w.snapshot() == before and w.approval()["status"] == "requested"

    def test_an_in_app_decision_kills_the_links(self, w):
        t1 = w.token_for(w.a1)
        r = w.client.post(f"/api/v1/inventory/po/{w.po}/approval/approve", headers=w.a2["headers"], json={})
        assert r.status_code == 200, r.text
        assert all(row["revoked_reason"] == "decided" for row in w.links())
        assert w.approval()["decided_channel"] is None
        _neutral(w.get(t1))
        _neutral(w.decide(t1, {"decision": "approved"}))

    def test_a_link_decides_as_its_own_approver_and_only_on_its_own_order(self, w):
        other_po = _po(w.tid)
        w.client.post(f"/api/v1/inventory/po/{other_po}/approval/request", headers=w.requester["headers"])
        t1 = w.token_for(w.a1)
        assert w.decide(t1, {"decision": "approved"}).status_code == 200
        assert w.approval()["decided_by"] == w.a1["id"]
        untouched = query_one("SELECT status FROM po_approvals WHERE po_log_id = %s", (other_po,))
        assert untouched["status"] == "requested"

    def test_self_approval_is_refused_through_a_link_but_rejecting_is_allowed(self, client, test_tenant):
        tid = test_tenant["id"]
        me = _person(tid, "admin", approver=True)
        other = _person(tid, "admin", approver=True)
        _rule(tid, threshold=5000)                      # no self-approval limit
        po = _po(tid)
        client.post(f"/api/v1/inventory/po/{po}/approval/request", headers=me["headers"])
        approval = query_one("SELECT id FROM po_approvals WHERE po_log_id = %s", (po,))["id"]
        from backend.inventory import po_approval_link_service as links
        [issued] = links.issue_links(tid, po, approval, [{"id": me["id"], "email": me["email"]}],
                                     created_by=me["id"])
        token = issued["token"]
        page = client.get(f"{PUBLIC}/{token}").json()["data"]
        assert page["can_approve"] is False and page["can_reject"] is True
        r = client.post(f"{PUBLIC}/{token}/decision", json={"decision": "approved"})
        assert r.status_code == 403 and r.json()["error_code"] == "po_approval_self_approval"
        assert query_one("SELECT status FROM po_approvals WHERE id = %s", (approval,))["status"] == "requested"
        assert query_one("SELECT used_at FROM po_approval_links WHERE id = %s", (issued["link_id"],))["used_at"] is None
        r = client.post(f"{PUBLIC}/{token}/decision", json={"decision": "rejected", "comment": "mine, cancelled"})
        assert r.status_code == 200
        assert query_one("SELECT status FROM po_approvals WHERE id = %s", (approval,))["status"] == "rejected"

    def test_two_simultaneous_uses_of_one_link_decide_exactly_once(self, w):
        """The link is spent inside the decision's transaction, so the second use
        blocks on the row lock, finds it used and gets the neutral refusal."""
        from concurrent.futures import ThreadPoolExecutor
        from backend.errors import AppError
        from backend.inventory import po_approval_link_service as links
        token = w.token_for(w.a1)
        bodies = [{"decision": "approved"}, {"decision": "rejected", "comment": "rejecting at once"}]

        def hit(body):
            try:
                return links.decide_with_token(token, json.dumps(body).encode())["decided"]
            except AppError as exc:
                return exc.code

        with ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(hit, bodies))
        assert sorted(map(str, outcomes)) == sorted([NEUTRAL, "True"])
        assert w.approval()["status"] in ("approved", "rejected")
        assert query_one("SELECT COUNT(*) AS n FROM po_approval_links WHERE po_log_id = %s AND used_at IS NOT NULL",
                         (w.po,))["n"] == 1

    @pytest.mark.parametrize("body,field", [
        ({}, "decision"), ({"decision": "maybe"}, "decision"), ({"decision": None}, "decision"),
        ({"decision": "approved", "comment": 5}, "comment"),
        ({"decision": "approved", "comment": "x" * 501}, "comment"),
        ([], "body"), ("text", "body"),
    ])
    def test_the_body_is_strict_and_a_refusal_burns_nothing(self, w, body, field):
        token = w.token_for(w.a1)
        before = w.snapshot()
        r = w.decide(token, body)
        assert r.status_code == 422 and r.json()["error_code"] == "approval_link_invalid_request"
        assert r.json()["error_params"] == {"field": field}
        _no_store(r)
        assert w.snapshot() == before

    def test_garbage_and_oversized_bodies_are_refused_before_anything_happens(self, w):
        token = w.token_for(w.a1)
        before = w.snapshot()
        r = w.client.post(f"{PUBLIC}/{token}/decision", content=b"{not json", headers={"content-type": "application/json"})
        assert r.status_code == 422 and r.json()["error_params"] == {"field": "body"}
        big = json.dumps({"decision": "approved", "comment": "x" * 9000}).encode()
        r = w.client.post(f"{PUBLIC}/{token}/decision", content=big, headers={"content-type": "application/json"})
        assert r.status_code == 413 and r.json()["error_code"] == "approval_link_body_too_large"
        assert r.json()["error_params"] == {"max_kb": 8}
        assert w.snapshot() == before

    def test_a_comment_of_exactly_500_characters_is_accepted(self, w):
        r = w.decide(w.token_for(w.a1), {"decision": "approved", "comment": "y" * 500})
        assert r.status_code == 200
        assert len(w.approval()["comment"]) == 500


# ── Rate limits ──────────────────────────────────────────────────────────────

class TestRateLimits:
    def test_reads_count_per_link_even_for_unknown_links(self, client, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)
        token = "".join(["Z"] * 20 + ["q"] * 23)
        execute("DELETE FROM auth_rate_events WHERE key LIKE 'approval_link:%%'")
        codes = [client.get(f"{PUBLIC}/{token}", headers={"x-forwarded-for": f"10.9.{i // 250}.{i % 250}"}).status_code
                 for i in range(62)]
        assert codes[:60] == [404] * 60 and codes[60:] == [429, 429]
        r = client.get(f"{PUBLIC}/{token}", headers={"x-forwarded-for": "10.99.0.1"})
        assert r.status_code == 429 and r.json()["error_code"] == "too_many_attempts"
        _no_store(r)
        key = f"approval_link:read:link:{_hash(token)[:24]}"
        assert query_one("SELECT COUNT(*) AS n FROM auth_rate_events WHERE key = %s", (key,))["n"] == 60
        # the rate rows hold a digest, never the token
        assert query("SELECT 1 FROM auth_rate_events WHERE key LIKE %s", (f"%{token}%",)) == []

    def test_writes_are_limited_per_address(self, client, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)
        execute("DELETE FROM auth_rate_events WHERE key LIKE 'approval_link:%%'")
        ip = f"10.8.{uuid4().int % 250}.{uuid4().int % 250}"
        codes = []
        for i in range(21):
            token = f"{i:02d}" + "w" * 41
            codes.append(client.post(f"{PUBLIC}/{token}/decision", json={"decision": "approved"},
                                     headers={"x-forwarded-for": ip}).status_code)
        assert codes[:20] == [404] * 20 and codes[20] == 429
