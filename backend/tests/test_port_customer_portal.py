"""The customer portal, ported from Rust to Python (`/customer-portal/...`).

Tenant routes: a person's JWT. Public routes: no login, the link's token is the
credential, and they must keep every property of the Rust service: one
identical 404 for every bad link, hardened headers on EVERY answer (errors
included), rate limits, a capped body, and a whitelist of what a customer sees.
Every claim about state is read back from the database.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.config import settings
from backend.db.connection import execute, query, query_one
from backend.inventory import customer_portal_service as svc
from backend.users import service as user_svc

BASE = "/api/v1/customer-portal"
HARDENING = {"cache-control": "no-store", "referrer-policy": "no-referrer",
             "x-robots-tag": "noindex, nofollow"}


def _commit(tid, customer="ACME", sku="SKU-1", qty=40, days=30, status="open", **extra):
    cols = {"tenant_id": tid, "sku": sku, "delivery_date": date.today() + timedelta(days=days),
            "quantity": qty, "customer": customer, "created_by": "u", "status": status, **extra}
    names = ", ".join(cols)
    marks = ", ".join(["%s"] * len(cols))
    return query_one(f"INSERT INTO committed_demand ({names}) VALUES ({marks}) RETURNING id",
                     tuple(cols.values()))["id"]


@pytest.fixture
def world(client, registered_user, analyst_headers, viewer_headers, auth_headers):
    tid = registered_user["tenant"]["id"]
    execute("INSERT INTO inventory_stock (tenant_id, sku, display_name, current_stock, unit_cost, supplier) "
            "VALUES (%s, 'SKU-1', '  Widget deluxe ', 777, 12.5, 'SECRET SUPPLIER')", (tid,))
    w = type("W", (), {})()
    w.tid, w.analyst, w.viewer, w.admin = tid, analyst_headers, viewer_headers, auth_headers
    w.c1 = _commit(tid, sku="SKU-1", qty=40, days=30, note="internal note", probability=0.5)
    w.c2 = _commit(tid, sku="SKU-2", qty=5, days=10)
    w.other = _commit(tid, customer="Other Co", sku="SKU-1", qty=99, days=20)
    w.withdrawn = _commit(tid, sku="SKU-3", qty=1, days=5, contract_withdrawn_at="2026-01-01")
    return w


def _link(client, w, customer="ACME", **over):
    r = client.post(f"{BASE}/links", json={"customer": customer, **over}, headers=w.analyst)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _public(client, token, ip=None):
    return client.get(f"{BASE}/public/{token}", headers={"X-Forwarded-For": ip or f"10.{uuid4().int % 250}.1.1"})


def _respond(client, token, body, ip=None):
    return client.post(f"{BASE}/public/{token}/respond", json=body,
                       headers={"X-Forwarded-For": ip or f"10.{uuid4().int % 250}.2.2"})


def _row(link_id):
    return query_one("SELECT * FROM customer_portal_links WHERE id = %s", (link_id,))


def _events(link_id):
    return query("SELECT * FROM customer_portal_events WHERE link_id = %s ORDER BY created_at", (link_id,))


def _scoped(tid, role="viewer"):
    wh = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s) RETURNING id",
                   (tid, f"W-{uuid4().hex[:5]}"))["id"]
    u = user_svc.create_user(tenant_id=tid, email=f"{role}-{uuid4().hex[:8]}@example.com",
                             password="TestPass123!", role=role)
    user_svc.mark_verified(tid, u["id"])
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([wh]), u["id"]))
    return {"Authorization": f"Bearer {create_access_token(u['id'], tid, role, email_verified=True)}"}


# ── Tenant: customers and links ──────────────────────────────────────────────

class TestCustomers:

    def test_lists_customers_with_counts_including_contract_only_ones(self, client, world):
        execute("""INSERT INTO supply_contracts (id, tenant_id, root_id, revision, customer, lines, period_start,
                       period_end, schedule_kind, tolerance_pct, status, created_by)
                   VALUES ('sc1', %s, 'sc1', 1, 'Contract Only', '[]'::jsonb, CURRENT_DATE, CURRENT_DATE + 30,
                           'monthly', 0, 'draft', 'u')""", (world.tid,))
        d = client.get(f"{BASE}/customers", headers=world.viewer).json()["data"]
        by = {c["customer"]: c for c in d}
        assert by["ACME"] == {"customer": "ACME", "open_commitments": 2, "commitments": 2}
        assert by["Other Co"]["commitments"] == 1
        assert by["Contract Only"] == {"customer": "Contract Only", "open_commitments": 0, "commitments": 0}

    def test_a_user_limited_to_some_warehouses_is_refused(self, client, world):
        h = _scoped(world.tid)
        for path in ("customers", "links"):
            r = client.get(f"{BASE}/{path}", headers=h)
            assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"

    def test_requires_a_login_and_never_an_api_key(self, client, world):
        assert client.get(f"{BASE}/customers").status_code in (401, 403)


class TestCreateLink:

    def test_viewer_is_refused_and_nothing_is_written(self, client, world):
        r = client.post(f"{BASE}/links", json={"customer": "ACME"}, headers=world.viewer)
        assert r.status_code == 403
        assert query("SELECT 1 FROM customer_portal_links WHERE tenant_id = %s", (world.tid,)) == []

    def test_analyst_creates_a_link_whose_token_is_shown_once_and_stored_hashed(self, client, world,
                                                                                analyst_user):
        r = client.post(f"{BASE}/links", json={"customer": " acme ", "language": "en", "share_dates": True,
                                              "expires_in_days": 10}, headers=world.analyst)
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        token = d["token"]
        assert len(token) == 43 and d["url"].endswith(f"/cliente/{token}")
        link = d["link"]
        row = _row(link["id"])
        assert row["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
        assert token not in json.dumps({k: str(v) for k, v in row.items()})
        assert (row["customer"], row["customer_key"], row["language"], row["share_dates"]) == \
            ("acme", "acme", "en", True)
        assert row["created_by"] == analyst_user["user"]["id"] and row["tenant_id"] == world.tid
        left = query_one("SELECT EXTRACT(EPOCH FROM (expires_at - NOW()))/86400 AS days "
                         "FROM customer_portal_links WHERE id = %s", (link["id"],))["days"]
        assert 9.9 < float(left) <= 10.0
        assert (link["status"], link["commitments"], link["received"], link["objections"]) == ("active", 2, 0, 0)
        assert "token" not in link and "token_hash" not in link
        ev = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                       "AND action = 'customer_portal.link_created' AND resource = %s", (world.tid, link["id"]))
        assert ev["user_id"] == analyst_user["user"]["id"] and ev["context"]["customer"] == "acme"

    def test_default_expiry_is_ninety_days(self, client, world):
        d = _link(client, world)
        left = query_one("SELECT EXTRACT(EPOCH FROM (expires_at - NOW()))/86400 AS days "
                         "FROM customer_portal_links WHERE id = %s", (d["link"]["id"],))["days"]
        assert 89.9 < float(left) <= 90.0 and _row(d["link"]["id"])["language"] == "es"

    def test_unknown_or_blank_customer_is_named(self, client, world):
        r = client.post(f"{BASE}/links", json={"customer": "Nobody"}, headers=world.analyst)
        assert r.status_code == 422 and r.json()["error_code"] == "customer_portal_customer_unknown"
        assert r.json()["error_params"] == {"customer": "Nobody"}
        r = client.post(f"{BASE}/links", json={"customer": "   "}, headers=world.analyst)
        assert r.status_code == 422 and r.json()["error_code"] == "customer_portal_customer_required"
        assert query("SELECT 1 FROM customer_portal_links WHERE tenant_id = %s", (world.tid,)) == []

    @pytest.mark.parametrize("body", [{}, {"customer": ""}, {"customer": "ACME", "language": "fr"},
                                      {"customer": "ACME", "expires_in_days": 0},
                                      {"customer": "ACME", "expires_in_days": 366},
                                      {"customer": "ACME", "share_dates": "maybe"}])
    def test_shape_errors_are_422(self, client, world, body):
        r = client.post(f"{BASE}/links", json=body, headers=world.analyst)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"

    def test_a_contract_only_customer_can_have_a_link(self, client, world):
        execute("""INSERT INTO supply_contracts (id, tenant_id, root_id, revision, customer, lines, period_start,
                       period_end, schedule_kind, tolerance_pct, status, created_by)
                   VALUES ('sc2', %s, 'sc2', 1, 'Contract Only', '[]'::jsonb, CURRENT_DATE, CURRENT_DATE + 30,
                           'monthly', 0, 'draft', 'u')""", (world.tid,))
        assert _link(client, world, "contract only")["link"]["commitments"] == 0

    def test_the_tenant_wide_cap_on_links(self, client, world):
        execute("""INSERT INTO customer_portal_links (tenant_id, customer, customer_key, token_hash, expires_at,
                       created_by)
                   SELECT %s, 'ACME', 'acme', md5(random()::text || g::text), NOW() + interval '1 day', 'u'
                     FROM generate_series(1, 500) g""", (world.tid,))
        r = client.post(f"{BASE}/links", json={"customer": "ACME"}, headers=world.analyst)
        assert r.status_code == 422 and r.json()["error_code"] == "customer_portal_link_limit"
        assert r.json()["error_params"] == {"max": 500}

    def test_scoped_analyst_is_refused(self, client, world):
        r = client.post(f"{BASE}/links", json={"customer": "ACME"}, headers=_scoped(world.tid, "analyst"))
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"
        assert query("SELECT 1 FROM customer_portal_links WHERE tenant_id = %s", (world.tid,)) == []


class TestManageLinks:

    def test_list_and_get_never_show_a_credential(self, client, world):
        d = _link(client, world)
        lid = d["link"]["id"]
        listing = client.get(f"{BASE}/links", headers=world.viewer)
        assert listing.status_code == 200 and [x["id"] for x in listing.json()["data"]] == [lid]
        detail = client.get(f"{BASE}/links/{lid}", headers=world.viewer)
        assert detail.status_code == 200, detail.text
        body = detail.json()["data"]
        assert {c["id"] for c in body["commitments"]} == {world.c1, world.c2}      # not Other Co, not withdrawn
        first = next(c for c in body["commitments"] if c["id"] == world.c1)
        assert first["description"] == "Widget deluxe" and first["promised_date"] is None
        assert first["response"] is None and body["events"] == []
        for text in (listing.text, detail.text):
            assert d["token"] not in text and _row(lid)["token_hash"] not in text

    def test_other_tenants_links_are_404_everywhere(self, client, world, make_tenant_user_headers):
        d = _link(client, world)
        lid = d["link"]["id"]
        other = make_tenant_user_headers(role="admin")
        for method, path, body in [("get", f"/links/{lid}", None), ("patch", f"/links/{lid}", {"share_dates": True}),
                                   ("post", f"/links/{lid}/revoke", None), ("post", f"/links/{lid}/reopen", None),
                                   ("put", f"/links/{lid}/promised-dates",
                                    {"commitment_id": world.c1, "promised_date": None})]:
            r = getattr(client, method)(f"{BASE}{path}", headers=other, **({"json": body} if body else {}))
            assert r.status_code == 404 and r.json()["error_code"] == "customer_portal_link_not_found", path
        assert client.get(f"{BASE}/links", headers=other).json()["data"] == []
        assert _row(lid)["revoked_at"] is None and _row(lid)["share_dates"] is False

    def test_share_dates_switch(self, client, world, analyst_user):
        lid = _link(client, world)["link"]["id"]
        r = client.patch(f"{BASE}/links/{lid}", json={"share_dates": True}, headers=world.viewer)
        assert r.status_code == 403 and _row(lid)["share_dates"] is False
        r = client.patch(f"{BASE}/links/{lid}", json={"share_dates": True}, headers=world.analyst)
        assert r.json()["data"]["changed"] is True and r.json()["data"]["link"]["share_dates"] is True
        assert _row(lid)["share_dates"] is True
        assert client.patch(f"{BASE}/links/{lid}", json={"share_dates": True},
                            headers=world.analyst).json()["data"]["changed"] is False
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'customer_portal.link_updated'",
                         (world.tid,))) == 1
        assert client.patch(f"{BASE}/links/{lid}", json={}, headers=world.analyst).status_code == 422

    def test_revoke_then_reopen(self, client, world, analyst_user):
        d = _link(client, world, expires_in_days=2)
        lid, token = d["link"]["id"], d["token"]
        assert client.post(f"{BASE}/links/{lid}/revoke", headers=world.viewer).status_code == 403
        assert _row(lid)["revoked_at"] is None and _public(client, token).status_code == 200
        r = client.post(f"{BASE}/links/{lid}/revoke", headers=world.analyst)
        assert r.json()["data"]["changed"] is True and r.json()["data"]["link"]["status"] == "revoked"
        row = _row(lid)
        assert row["revoked_at"] is not None and row["revoked_by"] == analyst_user["user"]["id"]
        assert _public(client, token).status_code == 404
        assert client.post(f"{BASE}/links/{lid}/revoke", headers=world.analyst).json()["data"]["changed"] is False
        # reopening: same token again, expiry pushed to at least 30 days
        assert client.post(f"{BASE}/links/{lid}/reopen", headers=world.viewer).status_code == 403
        r = client.post(f"{BASE}/links/{lid}/reopen", headers=world.analyst)
        assert r.json()["data"]["changed"] is True and r.json()["data"]["link"]["status"] == "active"
        row = _row(lid)
        assert row["revoked_at"] is None and row["reopened_by"] == analyst_user["user"]["id"]
        left = query_one("SELECT EXTRACT(EPOCH FROM (expires_at - NOW()))/86400 AS days "
                         "FROM customer_portal_links WHERE id = %s", (lid,))["days"]
        assert 29.9 < float(left) <= 30.0
        assert _public(client, token).status_code == 200
        assert client.post(f"{BASE}/links/{lid}/reopen", headers=world.analyst).json()["data"]["changed"] is False
        actions = [r["action"] for r in query(
            "SELECT action FROM activity_logs WHERE tenant_id = %s AND action LIKE 'customer_portal.link_%%' "
            "ORDER BY created_at", (world.tid,))]
        assert actions == ["customer_portal.link_created", "customer_portal.link_revoked",
                           "customer_portal.link_reopened"]

    def test_an_expired_link_can_be_reopened(self, client, world):
        d = _link(client, world)
        lid = d["link"]["id"]
        execute("UPDATE customer_portal_links SET expires_at = NOW() - interval '1 day' WHERE id = %s", (lid,))
        assert _public(client, d["token"]).status_code == 404
        assert client.get(f"{BASE}/links/{lid}", headers=world.viewer).json()["data"]["link"]["status"] == "expired"
        assert client.post(f"{BASE}/links/{lid}/reopen", headers=world.analyst).json()["data"]["changed"] is True
        assert _public(client, d["token"]).status_code == 200


class TestPromisedDates:

    def _put(self, client, h, lid, **body):
        return client.put(f"{BASE}/links/{lid}/promised-dates", json=body, headers=h)

    def test_a_scoped_analyst_cannot_promise_a_date_and_nothing_is_written(self, client, world):
        # The route is listed as allowed in test_warehouse_scope_coverage because
        # its scope check lives in `_writer`; this pins that it holds.
        lid = _link(client, world, share_dates=True)["link"]["id"]
        target = (date.today() + timedelta(days=45)).isoformat()
        r = self._put(client, _scoped(world.tid, "analyst"), lid, commitment_id=world.c1, promised_date=target)
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"
        assert query("SELECT 1 FROM customer_portal_promised_dates WHERE commitment_id = %s", (world.c1,)) == []

    def test_set_change_and_clear(self, client, world, analyst_user):
        lid = _link(client, world, share_dates=True)["link"]["id"]
        target = (date.today() + timedelta(days=45)).isoformat()
        r = self._put(client, world.analyst, lid, commitment_id=world.c1, promised_date=target)
        assert r.status_code == 200 and r.json()["data"] == {"commitment_id": world.c1, "promised_date": target}
        row = query_one("SELECT * FROM customer_portal_promised_dates WHERE commitment_id = %s", (world.c1,))
        assert row["promised_date"].isoformat() == target and row["set_by"] == analyst_user["user"]["id"]
        # the commitment's own date is not touched
        assert query_one("SELECT delivery_date FROM committed_demand WHERE id = %s", (world.c1,))[
            "delivery_date"] == date.today() + timedelta(days=30)
        later = (date.today() + timedelta(days=60)).isoformat()
        self._put(client, world.analyst, lid, commitment_id=world.c1, promised_date=later)
        assert len(query("SELECT 1 FROM customer_portal_promised_dates WHERE commitment_id = %s", (world.c1,))) == 1
        shown = client.get(f"{BASE}/links/{lid}", headers=world.viewer).json()["data"]["commitments"]
        assert next(c for c in shown if c["id"] == world.c1)["promised_date"] == later
        r = self._put(client, world.analyst, lid, commitment_id=world.c1, promised_date=None)
        assert r.json()["data"]["promised_date"] is None
        assert query("SELECT 1 FROM customer_portal_promised_dates WHERE commitment_id = %s", (world.c1,)) == []
        ev = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'customer_portal.promise_set' "
                   "ORDER BY created_at", (world.tid,))
        assert [e["context"]["promised_date"] for e in ev if "promised_date" in e["context"]] == [target, later]
        assert ev[0]["context"]["sku"] == "SKU-1"

    def test_viewer_is_refused_and_nothing_is_stored(self, client, world):
        lid = _link(client, world)["link"]["id"]
        r = self._put(client, world.viewer, lid, commitment_id=world.c1, promised_date="2030-01-01")
        assert r.status_code == 403
        assert query("SELECT 1 FROM customer_portal_promised_dates WHERE tenant_id = %s", (world.tid,)) == []

    @pytest.mark.parametrize("value,code", [("nope", "date_invalid_iso"), ("1999-12-31", "customer_portal_date_invalid"),
                                            ("2999-01-01", "customer_portal_date_invalid")])
    def test_bad_dates_are_named(self, client, world, value, code):
        lid = _link(client, world)["link"]["id"]
        r = self._put(client, world.analyst, lid, commitment_id=world.c1, promised_date=value)
        assert r.status_code == 422 and r.json()["error_code"] == code
        assert query("SELECT 1 FROM customer_portal_promised_dates WHERE tenant_id = %s", (world.tid,)) == []

    def test_only_a_commitment_of_the_links_customer(self, client, world):
        lid = _link(client, world)["link"]["id"]
        for cid in (world.other, world.withdrawn, "ghost"):
            r = self._put(client, world.analyst, lid, commitment_id=cid, promised_date="2030-01-01")
            assert r.status_code == 404 and r.json()["error_code"] == "customer_portal_commitment_not_found"
        assert query("SELECT 1 FROM customer_portal_promised_dates WHERE tenant_id = %s", (world.tid,)) == []

    def test_the_date_field_is_required(self, client, world):
        lid = _link(client, world)["link"]["id"]
        assert self._put(client, world.analyst, lid, commitment_id=world.c1).status_code == 422


# ── Public: what the customer sees ───────────────────────────────────────────

class TestPublicView:

    def test_the_page_is_a_strict_whitelist(self, client, world):
        d = _link(client, world, language="en")
        r = _public(client, d["token"])
        assert r.status_code == 200, r.text
        for k, v in HARDENING.items():
            assert r.headers[k] == v
        page = r.json()["data"]
        assert set(page) == set(svc.PUBLIC_PAGE_KEYS)
        assert page["customer"] == "ACME" and page["language"] == "en" and page["share_dates"] is False
        assert page["company"] == query_one("SELECT name FROM tenants WHERE id = %s", (world.tid,))["name"]
        assert [c["id"] for c in page["commitments"]] == [world.c2, world.c1]      # by delivery date; no Other Co
        first = page["commitments"][1]
        assert set(first) == set(svc.PUBLIC_COMMITMENT_KEYS) - {"promised_date"}
        assert (first["sku"], first["description"], first["quantity"], first["status"]) == \
            ("SKU-1", "Widget deluxe", 40.0, "open")
        assert first["requested_date"] == (date.today() + timedelta(days=30)).isoformat()
        assert page["commitments"][0]["description"] == "SKU-2"              # no stock name: the SKU itself
        text = r.text
        for secret in ("internal note", "SECRET SUPPLIER", "777", "12.5", "Other Co", "probability", "warehouse",
                       "created_by", d["token"]):
            assert secret not in text

    def test_promised_dates_show_only_when_shared_and_set(self, client, world):
        d = _link(client, world)
        lid = d["link"]["id"]
        target = (date.today() + timedelta(days=45)).isoformat()
        client.put(f"{BASE}/links/{lid}/promised-dates", headers=world.analyst,
                   json={"commitment_id": world.c1, "promised_date": target})
        page = _public(client, d["token"]).json()["data"]
        assert all("promised_date" not in c for c in page["commitments"])          # the link does not share
        client.patch(f"{BASE}/links/{lid}", json={"share_dates": True}, headers=world.analyst)
        page = _public(client, d["token"]).json()["data"]
        by = {c["id"]: c for c in page["commitments"]}
        assert by[world.c1]["promised_date"] == target and "promised_date" not in by[world.c2]

    def test_viewing_stamps_the_last_viewed_time(self, client, world):
        d = _link(client, world)
        assert _row(d["link"]["id"])["last_viewed_at"] is None
        _public(client, d["token"])
        assert _row(d["link"]["id"])["last_viewed_at"] is not None

    def test_a_withdrawn_contract_row_is_not_shown(self, client, world):
        d = _link(client, world)
        ids = {c["id"] for c in _public(client, d["token"]).json()["data"]["commitments"]}
        assert world.withdrawn not in ids and ids == {world.c1, world.c2}

    def test_the_latest_answer_is_shown_as_my_response(self, client, world):
        d = _link(client, world)
        assert _respond(client, d["token"], {"commitment_id": world.c1, "response": "received"}).status_code == 201
        mine = {c["id"]: c["my_response"] for c in _public(client, d["token"]).json()["data"]["commitments"]}
        assert mine == {world.c1: "received", world.c2: None}

    def test_every_bad_link_is_the_same_404_with_the_same_headers(self, client, world):
        d = _link(client, world)
        revoked = _link(client, world)
        expired = _link(client, world)
        client.post(f"{BASE}/links/{revoked['link']['id']}/revoke", headers=world.analyst)
        execute("UPDATE customer_portal_links SET expires_at = NOW() - interval '1 day' WHERE id = %s",
                (expired["link"]["id"],))
        bad = ["x" * 43, "short", "y" * 200, "a b" * 20, revoked["token"], expired["token"], d["token"][:-1] + "!"]
        answers = []
        for token in bad:
            r = _public(client, token)
            assert r.status_code == 404, token
            for k, v in HARDENING.items():
                assert r.headers[k] == v
            answers.append(r.json())
        assert all(a == answers[0] for a in answers)
        assert answers[0]["error_code"] == "customer_portal_unavailable" and answers[0]["error_params"] == {}
        assert _public(client, d["token"]).status_code == 200

    def test_a_tenant_login_is_not_needed_and_not_used(self, client, world):
        d = _link(client, world)
        r = client.get(f"{BASE}/public/{d['token']}", headers={"Authorization": "Bearer garbage"})
        assert r.status_code == 200


# ── Public: the customer's answer ────────────────────────────────────────────

class TestRespond:

    def test_received_is_recorded_once(self, client, world, analyst_user):
        d = _link(client, world)
        lid = d["link"]["id"]
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "received"}, ip="9.9.9.9")
        assert r.status_code == 201 and r.json()["data"] == {"recorded": True, "duplicate": False,
                                                           "response": "received"}
        for k, v in HARDENING.items():
            assert r.headers[k] == v
        (ev,) = _events(lid)
        assert (ev["commitment_id"], ev["response"], ev["comment"], ev["tenant_id"]) == \
            (world.c1, "received", None, world.tid)
        assert ev["ip_hash"] and "9.9.9.9" not in ev["ip_hash"] and len(ev["ip_hash"]) == 32
        bell = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                         "AND action = 'customer_portal.received'", (world.tid,))
        assert bell["user_id"] == analyst_user["user"]["id"] and bell["context"]["sku"] == "SKU-1"
        again = _respond(client, d["token"], {"commitment_id": world.c1, "response": "received"})
        assert again.status_code == 200 and again.json()["data"]["duplicate"] is True
        assert len(_events(lid)) == 1
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'customer_portal.received'",
                         (world.tid,))) == 1

    def test_a_date_objection_needs_a_comment_and_reaches_the_bell(self, client, world, analyst_user):
        d = _link(client, world)
        lid = d["link"]["id"]
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "date_objection"})
        assert r.status_code == 422 and r.json()["error_params"] == {"reason": "comment_required"}
        assert _events(lid) == []
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "date_objection",
                                          "comment": "  Needs to be May  "})
        assert r.status_code == 201 and r.json()["data"]["response"] == "date_objection"
        (ev,) = _events(lid)
        assert ev["comment"] == "Needs to be May"
        bell = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                         "AND action = 'customer_portal.date_objected'", (world.tid,))
        assert bell["user_id"] == analyst_user["user"]["id"]
        assert bell["context"]["severity"] == "warning" and bell["context"]["reason"] == "customer_date_objection"
        assert bell["context"]["delivery_date"] == (date.today() + timedelta(days=30)).isoformat()
        # objections may be repeated (the buyer reads the latest), and the tenant sees them
        assert _respond(client, d["token"], {"commitment_id": world.c1, "response": "date_objection",
                                             "comment": "again"}).status_code == 201
        detail = client.get(f"{BASE}/links/{lid}", headers=world.viewer).json()["data"]
        assert detail["link"]["objections"] == 2 and len(detail["events"]) == 2
        mine = next(c for c in detail["commitments"] if c["id"] == world.c1)
        assert mine["response"] == "date_objection" and mine["response_comment"] == "again"

    def test_another_customers_or_unknown_commitment_is_not_on_the_page(self, client, world):
        d = _link(client, world)
        for cid in (world.other, world.withdrawn, "ghost"):
            r = _respond(client, d["token"], {"commitment_id": cid, "response": "received"})
            assert r.status_code == 404 and r.json()["error_code"] == "customer_portal_commitment_not_found"
            for k, v in HARDENING.items():
                assert r.headers[k] == v
        assert _events(d["link"]["id"]) == []

    def test_a_closed_commitment_takes_no_objection(self, client, world):
        d = _link(client, world)
        execute("UPDATE committed_demand SET status = 'fulfilled' WHERE id = %s", (world.c1,))
        execute("UPDATE committed_demand SET status = 'cancelled' WHERE id = %s", (world.c2,))
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "date_objection", "comment": "x"})
        assert r.status_code == 409 and r.json()["error_code"] == "customer_portal_commitment_closed"
        assert r.json()["error_params"] == {"status": "fulfilled"}
        # "received" is still welcome on a fulfilled one, but not on a cancelled one
        assert _respond(client, d["token"], {"commitment_id": world.c1, "response": "received"}).status_code == 201
        r = _respond(client, d["token"], {"commitment_id": world.c2, "response": "received"})
        assert r.status_code == 409 and r.json()["error_params"] == {"status": "cancelled"}
        assert len(_events(d["link"]["id"])) == 1

    def test_unknown_token_is_the_same_404_whatever_the_body(self, client, world):
        for body in ({"commitment_id": world.c1, "response": "received"}, {"junk": 1}):
            r = _respond(client, "z" * 43, body)
            assert r.status_code == 404 and r.json()["error_code"] == "customer_portal_unavailable"
            for k, v in HARDENING.items():
                assert r.headers[k] == v
        r = client.post(f"{BASE}/public/{'z' * 43}/respond", content=b"x" * 40000,
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 404

    @pytest.mark.parametrize("raw,reason", [
        (b"not json", "body_invalid"), (b"[1]", "body_invalid"), (b"null", "body_invalid"),
        (b'{"commitment_id":"a","response":"received","extra":1}', "unknown_field"),
        (b'{"response":"received"}', "commitment_invalid"),
        (b'{"commitment_id":"a b","response":"received"}', "commitment_invalid"),
        (b'{"commitment_id":"a\'; DROP","response":"received"}', "commitment_invalid"),
        (b'{"commitment_id":5,"response":"received"}', "commitment_invalid"),
        (b'{"commitment_id":"a"}', "response_invalid"),
        (b'{"commitment_id":"a","response":"fulfilled"}', "response_invalid"),
        (b'{"commitment_id":"a","response":"date_objection","comment":" "}', "comment_required"),
        (b'{"commitment_id":"a","response":"received","comment":7}', "comment_invalid"),
        (b'{"commitment_id":"a","response":"received","comment":"x\\u0000y"}', "comment_invalid"),
        (b'{"commitment_id":"a","response":"received","comment":"x\\u001by"}', "comment_invalid"),
        (b'{"commitment_id":"a","response":"received","comment":"' + b"x" * 501 + b'"}', "comment_too_long"),
    ])
    def test_the_answer_is_validated_strictly(self, client, world, raw, reason):
        d = _link(client, world)
        r = client.post(f"{BASE}/public/{d['token']}/respond", content=raw,
                        headers={"Content-Type": "application/json", "X-Forwarded-For": "10.7.7.7"})
        assert r.status_code == 422, r.text
        assert r.json()["error_code"] == "customer_portal_invalid_response"
        assert r.json()["error_params"] == {"reason": reason}
        for k, v in HARDENING.items():
            assert r.headers[k] == v
        assert _events(d["link"]["id"]) == []

    def test_a_comment_of_exactly_500_characters_is_accepted(self, client, world):
        d = _link(client, world)
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "received", "comment": "x" * 500})
        assert r.status_code == 201 and len(_events(d["link"]["id"])[0]["comment"]) == 500

    def test_an_oversized_body_is_413_before_it_is_parsed(self, client, world):
        d = _link(client, world)
        r = client.post(f"{BASE}/public/{d['token']}/respond", content=b" " * (16 * 1024 + 1),
                        headers={"Content-Type": "application/json"})
        assert r.status_code == 413 and r.json()["error_code"] == "customer_portal_body_too_large"
        assert r.json()["error_params"] == {"max_kb": 16}
        for k, v in HARDENING.items():
            assert r.headers[k] == v

    def test_one_link_cannot_flood_one_commitment(self, client, world):
        d = _link(client, world)
        lid = d["link"]["id"]
        for _ in range(20):
            execute("INSERT INTO customer_portal_events (tenant_id, link_id, commitment_id, response, comment) "
                    "VALUES (%s, %s, %s, 'date_objection', 'x')", (world.tid, lid, world.c1))
        r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "date_objection", "comment": "y"})
        assert r.status_code == 429 and r.json()["error_code"] == "too_many_attempts"
        assert len(_events(lid)) == 20


# ── Rate limits ──────────────────────────────────────────────────────────────

class TestRateLimits:

    @pytest.fixture(autouse=True)
    def _limits_on(self, monkeypatch):
        monkeypatch.setattr(settings, "testing_mode", False)

    def test_writes_are_limited_per_link_and_the_429_is_hardened(self, client, world):
        d = _link(client, world)
        codes = []
        for i in range(11):
            r = _respond(client, d["token"], {"commitment_id": world.c1, "response": "received"},
                         ip=f"172.16.{uuid4().int % 250}.{i + 1}")
            codes.append(r.status_code)
        assert codes[:10] == [201] + [200] * 9 and codes[10] == 429
        for k, v in HARDENING.items():
            assert r.headers[k] == v
        assert r.json()["error_code"] == "too_many_attempts"

    def test_writes_are_limited_per_address_even_for_unknown_links(self, client, world):
        ip = f"192.0.{uuid4().int % 250}.7"
        codes = [client.post(f"{BASE}/public/{uuid4().hex}{uuid4().hex[:11]}/respond", json={},
                             headers={"X-Forwarded-For": ip}).status_code for _ in range(21)]
        assert codes[:20] == [404] * 20 and codes[20] == 429

    def test_reads_are_limited_per_link(self, client, world):
        d = _link(client, world)
        codes = [_public(client, d["token"], ip=f"172.17.{uuid4().int % 250}.{i + 1}").status_code
                 for i in range(61)]
        assert codes[:60] == [200] * 60 and codes[60] == 429

    def test_rate_rows_never_hold_the_token(self, client, world):
        d = _link(client, world)
        _public(client, d["token"], ip="198.51.100.9")
        keys = [r["key"] for r in query("SELECT key FROM auth_rate_events WHERE key LIKE 'customer_portal:%%'")]
        assert any(k.endswith("198.51.100.9") for k in keys)
        assert all(d["token"] not in k for k in keys)
        assert any(k.startswith("customer_portal:read:link:") for k in keys)


# ── Pure rules ───────────────────────────────────────────────────────────────

class TestPure:

    def test_no_internal_field_name_is_on_the_whitelists(self):
        for banned in ("stock", "cost", "unit_cost", "probability", "note", "warehouse", "supplier", "warehouse_id",
                       "customer_key", "token", "token_hash", "created_by", "verdict", "on_top_of_base",
                       "contract_id", "source", "min_stock", "current_stock"):
            assert banned not in svc.PUBLIC_COMMITMENT_KEYS and banned not in svc.PUBLIC_PAGE_KEYS

    def test_promised_date_window(self):
        today = date(2026, 10, 6)
        svc.check_promised_date(date(2027, 1, 1), today)
        svc.check_promised_date(date(2036, 10, 6), today)
        for bad in (date(2036, 10, 7), date(1999, 12, 31)):
            with pytest.raises(Exception) as e:
                svc.check_promised_date(bad, today)
            assert getattr(e.value, "code", None) == "customer_portal_date_invalid"
        svc.check_promised_date(date(2036, 2, 28), date(2028, 2, 29))      # Feb 29 has no +10y twin
