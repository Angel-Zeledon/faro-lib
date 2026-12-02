"""Cost centers, approval chains and an order's cost-center attribution, ported
from Rust to Python. Every claim about state is read back from the database.

    GET/POST /cost-centers, PATCH /cost-centers/{id}, GET /cost-centers/spend
    GET/POST /approval-chains, PATCH /approval-chains/{id}, POST /approval-chains/evaluate
    PUT /inventory/po/{id}/cost-center
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.db.connection import execute, query, query_one
from backend.inventory import roi_service
from backend.users import service as user_svc

CENTERS = "/api/v1/cost-centers"
CHAINS = "/api/v1/approval-chains"
ADMIN = {"kind": "role", "role": "admin"}
ANALYST = {"kind": "role", "role": "analyst"}


def _center(client, h, code, **over):
    r = client.post(CENTERS, json={"code": code, "name": f"Center {code}", **over}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _chain(client, h, bands=None, **over):
    body = {"name": "Chain", "bands": bands or [{"min_amount": 0, "levels": [ADMIN]}], **over}
    r = client.post(CHAINS, json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _po(tid, qty=100, cost=60.0, center=None, unit_cost=True):
    po = roi_service.log_po_generation(
        tid, "sess-test",
        [{"sku": f"A-{uuid4().hex[:6]}", "final_qty": qty, "unit_cost": cost if unit_cost else None,
          "status": "approved", "supplier": "Acme"}],
        cost_center_id=center)
    # The ordered lines the spend report sums (one row per line, as the order screen writes them).
    execute("DELETE FROM inventory_po_items WHERE po_log_id = %s", (po["id"],))
    execute("INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, final_qty, unit_cost, status) "
            "VALUES (%s, %s, %s, %s, %s, 'approved')",
            (po["id"], tid, f"A-{uuid4().hex[:6]}", qty, cost if unit_cost else None))
    return po["id"]


def _scoped(tid, role="analyst"):
    wh = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s) RETURNING id",
                   (tid, f"W-{uuid4().hex[:5]}"))["id"]
    u = user_svc.create_user(tenant_id=tid, email=f"{role}-{uuid4().hex[:8]}@example.com",
                             password="TestPass123!", role=role)
    user_svc.mark_verified(tid, u["id"])
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([wh]), u["id"]))
    return {"Authorization": f"Bearer {create_access_token(u['id'], tid, role, email_verified=True)}"}


def _row(table, id_):
    return query_one(f"SELECT * FROM {table} WHERE id = %s", (id_,))


# ── Cost centers ─────────────────────────────────────────────────────────────

class TestCenters:

    def test_admin_creates_and_it_is_stored(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "  OPS  ", parent_id=None)
        row = _row("cost_centers", c["id"])
        assert (row["tenant_id"], row["code"], row["name"], row["active"]) == (tid, "OPS", "Center   OPS", True)
        assert row["created_by"] == registered_user["user"]["id"]
        assert c["parent_id"] is None and c["active"] is True
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'cost_center.created' "
                       "AND resource = %s", (tid, c["id"]))
        assert ev["context"]["code"] == "OPS"

    def test_viewer_and_analyst_are_refused_and_nothing_is_written(self, client, viewer_headers, analyst_headers,
                                                                   registered_user):
        tid = registered_user["tenant"]["id"]
        for h in (viewer_headers, analyst_headers):
            r = client.post(CENTERS, json={"code": "X", "name": "X"}, headers=h)
            assert r.status_code == 403
        assert query("SELECT 1 FROM cost_centers WHERE tenant_id = %s", (tid,)) == []

    def test_a_user_limited_to_some_warehouses_cannot_change_settings(self, client, registered_user):
        tid = registered_user["tenant"]["id"]
        h = _scoped(tid, "admin")
        r = client.post(CENTERS, json={"code": "X", "name": "X"}, headers=h)
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_setting"
        assert query("SELECT 1 FROM cost_centers WHERE tenant_id = %s", (tid,)) == []

    def test_code_is_unique_ignoring_case(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        _center(client, auth_headers, "ops")
        r = client.post(CENTERS, json={"code": "OPS", "name": "again"}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "cost_center_code_taken"
        assert r.json()["error_params"] == {"code": "OPS"}
        assert len(query("SELECT 1 FROM cost_centers WHERE tenant_id = %s", (tid,))) == 1

    @pytest.mark.parametrize("body", [{"code": "  ", "name": "n"}, {"code": "c", "name": "  "}])
    def test_blank_text_is_named(self, client, auth_headers, body):
        r = client.post(CENTERS, json=body, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "cost_center_invalid"

    @pytest.mark.parametrize("body", [{}, {"code": "c"}, {"code": "", "name": "n"}, {"code": "c" * 41, "name": "n"},
                                      {"code": "c", "name": "n", "active": None}])
    def test_shape_errors_are_422(self, client, auth_headers, body):
        r = client.post(CENTERS, json=body, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"

    def test_tree_listing_is_depth_first_with_paths_and_chain_ids(self, client, auth_headers):
        root = _center(client, auth_headers, "AROOT")
        kid = _center(client, auth_headers, "BKID", parent_id=root["id"])
        _center(client, auth_headers, "CGRAND", parent_id=kid["id"])
        _center(client, auth_headers, "ZOTHER")
        ch = _chain(client, auth_headers, cost_center_id=kid["id"])
        items = client.get(CENTERS, headers=auth_headers).json()["data"]["items"]
        assert [(i["code"], i["depth"], i["path"]) for i in items] == [
            ("AROOT", 0, "AROOT"), ("BKID", 1, "AROOT / BKID"),
            ("CGRAND", 2, "AROOT / BKID / CGRAND"), ("ZOTHER", 0, "ZOTHER")]
        by_code = {i["code"]: i for i in items}
        assert by_code["BKID"]["chain_id"] == ch["id"] and by_code["AROOT"]["chain_id"] is None

    def test_a_viewer_reads_the_tree(self, client, auth_headers, viewer_headers):
        _center(client, auth_headers, "OPS")
        r = client.get(CENTERS, headers=viewer_headers)
        assert r.status_code == 200 and [i["code"] for i in r.json()["data"]["items"]] == ["OPS"]

    def test_other_tenants_centers_are_invisible(self, client, auth_headers, make_tenant_user_headers):
        other = make_tenant_user_headers(role="admin")
        _center(client, other, "THEIRS")
        assert client.get(CENTERS, headers=auth_headers).json()["data"]["items"] == []

    def test_parent_must_exist_be_active_and_not_loop(self, client, auth_headers):
        a = _center(client, auth_headers, "A")
        b = _center(client, auth_headers, "B", parent_id=a["id"])
        r = client.post(CENTERS, json={"code": "Z", "name": "z", "parent_id": "nope"}, headers=auth_headers)
        assert r.status_code == 404 and r.json()["error_code"] == "cost_center_not_found"
        r = client.patch(f"{CENTERS}/{a['id']}", json={"parent_id": b["id"]}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_params"]["problem"] == "cycle"
        assert _row("cost_centers", a["id"])["parent_id"] is None
        assert client.patch(f"{CENTERS}/{b['id']}", json={"active": False}, headers=auth_headers).status_code == 200
        r = client.post(CENTERS, json={"code": "Y", "name": "y", "parent_id": b["id"]}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "cost_center_inactive"

    def test_update_changes_only_what_is_sent_and_says_so(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        r = client.patch(f"{CENTERS}/{c['id']}", json={"name": "Operations"}, headers=auth_headers)
        assert r.status_code == 200 and r.json()["data"]["changed"] is True
        row = _row("cost_centers", c["id"])
        assert (row["code"], row["name"], row["active"]) == ("OPS", "Operations", True)
        ev = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'cost_center.updated'",
                   (tid,))
        assert len(ev) == 1 and ev[0]["context"]["cost_center_name"] == "Operations"
        # the same values again: no change, no event
        r = client.patch(f"{CENTERS}/{c['id']}", json={"name": "Operations"}, headers=auth_headers)
        assert r.json()["data"]["changed"] is False
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'cost_center.updated'",
                         (tid,))) == 1

    def test_update_permission_pair_and_404(self, client, auth_headers, analyst_headers, make_tenant_user_headers):
        c = _center(client, auth_headers, "OPS")
        r = client.patch(f"{CENTERS}/{c['id']}", json={"name": "hacked"}, headers=analyst_headers)
        assert r.status_code == 403 and _row("cost_centers", c["id"])["name"] == "Center OPS"
        other = make_tenant_user_headers(role="admin")
        for cid in (c["id"], "nope"):
            r = client.patch(f"{CENTERS}/{cid}", json={"name": "x"}, headers=other)
            assert r.status_code == 404 and r.json()["error_code"] == "cost_center_not_found"
        assert _row("cost_centers", c["id"])["name"] == "Center OPS"

    def test_clearing_the_parent_with_null(self, client, auth_headers):
        a = _center(client, auth_headers, "A")
        b = _center(client, auth_headers, "B", parent_id=a["id"])
        r = client.patch(f"{CENTERS}/{b['id']}", json={"parent_id": None}, headers=auth_headers)
        assert r.status_code == 200 and _row("cost_centers", b["id"])["parent_id"] is None

    def test_depth_is_capped(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        prev = None
        for i in range(33):                       # 33 nodes: a chain of depth 32 below the root
            prev = query_one("INSERT INTO cost_centers (tenant_id, code, name, parent_id, created_by) "
                             "VALUES (%s, %s, %s, %s, 'test') RETURNING id", (tid, f"N{i}", f"n{i}", prev))["id"]
        r = client.post(CENTERS, json={"code": "TOO", "name": "deep", "parent_id": prev}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_params"]["problem"] == "too_deep"
        assert query("SELECT 1 FROM cost_centers WHERE tenant_id = %s AND code = 'TOO'", (tid,)) == []


# ── Spend ────────────────────────────────────────────────────────────────────

class TestSpend:

    def test_orders_roll_up_to_every_ancestor(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        root = _center(client, auth_headers, "ROOT")
        kid = _center(client, auth_headers, "KID", parent_id=root["id"])
        _po(tid, 100, 60.0, center=kid["id"])                  # 6000
        _po(tid, 10, 5.0, center=root["id"])                   # 50
        _po(tid, 7, 0, center=kid["id"], unit_cost=False)      # unpriced: counted, never zero-priced
        _po(tid, 3, 10.0)                                      # no center
        r = client.get(f"{CENTERS}/spend", headers=auth_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        today = datetime.now(timezone.utc).date()
        assert d["from"] == today.replace(day=1).isoformat()
        by = {i["code"]: i for i in d["items"]}
        assert by["KID"]["own_ordered"] == 6000.0 and by["KID"]["rolled_up_ordered"] == 6000.0
        assert by["KID"]["unknown_cost_lines"] == 1 and by["KID"]["orders"] == 2
        assert by["ROOT"]["own_ordered"] == 50.0 and by["ROOT"]["rolled_up_ordered"] == 6050.0
        assert d["unattributed"] == {"ordered": 30.0, "unknown_cost_lines": 0, "orders": 1}

    def test_a_cancelled_order_does_not_count(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid, 10, 10.0, center=c["id"])
        execute("UPDATE inventory_po_log SET cancelled_at = NOW() WHERE id = %s", (po,))
        d = client.get(f"{CENTERS}/spend", headers=auth_headers).json()["data"]
        assert d["items"][0]["own_ordered"] == 0.0 and d["items"][0]["orders"] == 0

    def test_period_filters_and_validation(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        _po(tid, 10, 10.0, center=c["id"])
        d = client.get(f"{CENTERS}/spend?from=2020-01-01&to=2020-01-31", headers=auth_headers).json()["data"]
        assert (d["from"], d["to"]) == ("2020-01-01", "2020-01-31") and d["items"][0]["own_ordered"] == 0.0
        for qs, code in [("from=nope", "date_invalid_iso"), ("to=2020-13-45", "date_invalid_iso"),
                         ("from=2026-02-01&to=2026-01-01", "cost_center_period_invalid"),
                         ("from=2010-01-01&to=2026-01-01", "cost_center_period_invalid")]:
            r = client.get(f"{CENTERS}/spend?{qs}", headers=auth_headers)
            assert r.status_code == 422 and r.json()["error_code"] == code, qs

    def test_budgets_of_the_center_are_listed(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        today = date.today()
        execute("""INSERT INTO purchase_budgets (id, root_id, revision, period_type, tenant_id, scope_type,
                          scope_value, amount, currency, hard_cap, period_start, period_end, created_by)
                   VALUES (%s, %s, 1, 'custom', %s, 'cost_center', %s, 5000, 'USD', TRUE, %s, %s, 'test')""",
                (uuid4().hex, uuid4().hex, tid, c["id"], today.replace(day=1), today.replace(day=28)))
        d = client.get(f"{CENTERS}/spend", headers=auth_headers).json()["data"]
        (b,) = d["items"][0]["budgets"]
        assert (b["amount"], b["currency"], b["hard_cap"]) == (5000.0, "USD", True)

    def test_company_wide_only_and_other_tenants_orders_stay_out(self, client, auth_headers, registered_user,
                                                                 make_tenant_user_headers):
        tid = registered_user["tenant"]["id"]
        r = client.get(f"{CENTERS}/spend", headers=_scoped(tid, "viewer"))
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_scope_company_totals"
        other, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
        oc = _center(client, other, "OTHER")
        _po(other_tid, 10, 10.0, center=oc["id"])
        d = client.get(f"{CENTERS}/spend", headers=auth_headers).json()["data"]
        assert d["items"] == [] and d["unattributed"]["orders"] == 0


# ── Approval chains ──────────────────────────────────────────────────────────

class TestChains:

    def test_admin_creates_a_chain_with_sorted_canonical_bands(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        uid = registered_user["user"]["id"]
        c = _center(client, auth_headers, "OPS")
        d = _chain(client, auth_headers, cost_center_id=c["id"], name="Ops chain", bands=[
            {"min_amount": "5000.004", "levels": [{"kind": "users", "user_ids": [uid, uid]}]},
            {"min_amount": 100, "levels": [ANALYST, ADMIN]}])
        assert d["cost_center_code"] == "OPS" and d["active"] is True
        assert [b["min_amount"] for b in d["bands"]] == [100.0, 5000.0]
        assert d["bands"][1]["levels"][0]["user_ids"] == [uid]
        assert d["bands"][1]["levels"][0]["users"][0]["id"] == uid
        stored = query("SELECT min_amount, levels FROM approval_chain_bands WHERE chain_id = %s "
                       "ORDER BY min_amount", (d["id"],))
        assert [r["min_amount"] for r in stored] == [100.0, 5000.0]
        assert stored[0]["levels"] == [ANALYST, ADMIN]
        assert _row("approval_chains", d["id"])["created_by"] == uid
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'approval_chain.created'",
                       (tid,))
        assert ev["context"]["chain_name"] == "Ops chain" and ev["context"]["levels"] == 2

    def test_permission_pair(self, client, auth_headers, analyst_headers, viewer_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        body = {"name": "x", "bands": [{"min_amount": 0, "levels": [ADMIN]}]}
        for h in (analyst_headers, viewer_headers):
            assert client.post(CHAINS, json=body, headers=h).status_code == 403
        assert query("SELECT 1 FROM approval_chains WHERE tenant_id = %s", (tid,)) == []
        assert client.post(CHAINS, json=body, headers=auth_headers).status_code == 201

    @pytest.mark.parametrize("bands,field,problem", [
        ([{"min_amount": -1, "levels": [ADMIN]}], "bands[0].min_amount", "min_amount"),
        ([{"min_amount": 1, "levels": []}], "bands[0].levels", "levels"),
        ([{"min_amount": 1, "levels": [{"kind": "role", "role": "viewer"}]}], "bands[0].levels[0].role", "role"),
        ([{"min_amount": 1, "levels": [{"kind": "users", "user_ids": []}]}], "bands[0].levels[0].user_ids", "user_ids"),
        ([{"min_amount": 1, "levels": [{"kind": "x"}]}], "bands[0].levels[0].kind", "kind"),
        ([{"min_amount": 1, "levels": [ADMIN]}, {"min_amount": 1.004, "levels": [ADMIN]}],
         "bands[1].min_amount", "duplicate"),
        (["x"], "bands[0]", "not_an_object"),
        ([{"min_amount": 1, "levels": [ADMIN] * 6}], "bands[0].levels", "levels"),
    ])
    def test_bad_bands_name_where_they_are_wrong(self, client, auth_headers, registered_user, bands, field, problem):
        tid = registered_user["tenant"]["id"]
        r = client.post(CHAINS, json={"name": "x", "bands": bands}, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "approval_chain_invalid"
        assert r.json()["error_params"] == {"field": field, "problem": problem}
        assert query("SELECT 1 FROM approval_chains WHERE tenant_id = %s", (tid,)) == []

    def test_a_named_approver_must_be_an_active_admin_or_analyst_here(self, client, auth_headers, viewer_user,
                                                                       make_tenant_user_headers, registered_user):
        for uid in (viewer_user["user"]["id"], "ghost"):
            r = client.post(CHAINS, json={"name": "x", "bands": [
                {"min_amount": 0, "levels": [{"kind": "users", "user_ids": [uid]}]}]}, headers=auth_headers)
            assert r.status_code == 422 and r.json()["error_code"] == "approval_chain_user_invalid"
            assert r.json()["error_params"] == {"user_id": uid}

    def test_one_active_chain_per_center_and_one_default(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        _chain(client, auth_headers, cost_center_id=c["id"])
        _chain(client, auth_headers)                                  # the default
        for center in (c["id"], None):
            r = client.post(CHAINS, json={"name": "dup", "cost_center_id": center,
                                          "bands": [{"min_amount": 0, "levels": [ADMIN]}]}, headers=auth_headers)
            assert r.status_code == 409 and r.json()["error_code"] == "approval_chain_center_taken"
        assert len(query("SELECT 1 FROM approval_chains WHERE tenant_id = %s", (tid,))) == 2
        # an inactive chain may sit beside an active one
        assert client.post(CHAINS, json={"name": "off", "active": False, "cost_center_id": c["id"],
                                         "bands": [{"min_amount": 0, "levels": [ADMIN]}]},
                           headers=auth_headers).status_code == 201

    def test_the_center_must_exist_and_be_active(self, client, auth_headers):
        body = {"name": "x", "bands": [{"min_amount": 0, "levels": [ADMIN]}]}
        r = client.post(CHAINS, json={**body, "cost_center_id": "nope"}, headers=auth_headers)
        assert r.status_code == 404 and r.json()["error_code"] == "cost_center_not_found"
        c = _center(client, auth_headers, "OPS")
        client.patch(f"{CENTERS}/{c['id']}", json={"active": False}, headers=auth_headers)
        r = client.post(CHAINS, json={**body, "cost_center_id": c["id"]}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "cost_center_inactive"

    def test_list_names_people_and_offers_candidates(self, client, auth_headers, viewer_headers, registered_user,
                                                     analyst_user):
        uid = registered_user["user"]["id"]
        _chain(client, auth_headers, bands=[{"min_amount": 0, "levels": [{"kind": "users", "user_ids": [uid]}]}])
        d = client.get(CHAINS, headers=viewer_headers).json()["data"]
        assert d["max_levels"] == 5 and d["max_bands"] == 10
        assert d["items"][0]["bands"][0]["levels"][0]["users"] == [{"id": uid, "name": "Test Admin"}]
        assert {c["id"] for c in d["candidates"]} == {uid, analyst_user["user"]["id"]}

    def test_update_renames_replaces_bands_and_reports_change(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        ch = _chain(client, auth_headers)
        r = client.patch(f"{CHAINS}/{ch['id']}", json={
            "name": "Renamed", "bands": [{"min_amount": 10, "levels": [ANALYST]},
                                         {"min_amount": 500, "levels": [ANALYST, ADMIN]}]}, headers=auth_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["changed"] is True and r.json()["data"]["name"] == "Renamed"
        assert [x["min_amount"] for x in query(
            "SELECT min_amount FROM approval_chain_bands WHERE chain_id = %s ORDER BY min_amount", (ch["id"],))] \
            == [10.0, 500.0]
        ev = query_one("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = 'approval_chain.updated'",
                       (tid,))
        assert ev["context"]["levels"] == 2
        again = client.patch(f"{CHAINS}/{ch['id']}", json={"name": "Renamed"}, headers=auth_headers)
        assert again.json()["data"]["changed"] is False
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'approval_chain.updated'",
                         (tid,))) == 1

    def test_reactivating_into_a_taken_slot_is_refused(self, client, auth_headers):
        a = _chain(client, auth_headers, name="a")
        assert client.patch(f"{CHAINS}/{a['id']}", json={"active": False}, headers=auth_headers).status_code == 200
        _chain(client, auth_headers, name="b")                        # takes the default slot
        r = client.patch(f"{CHAINS}/{a['id']}", json={"active": True}, headers=auth_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "approval_chain_center_taken"
        assert _row("approval_chains", a["id"])["active"] is False

    def test_update_permission_pair_and_404(self, client, auth_headers, analyst_headers, make_tenant_user_headers):
        ch = _chain(client, auth_headers)
        assert client.patch(f"{CHAINS}/{ch['id']}", json={"name": "hacked"}, headers=analyst_headers).status_code == 403
        assert _row("approval_chains", ch["id"])["name"] == "Chain"
        other = make_tenant_user_headers(role="admin")
        for cid in (ch["id"], "nope"):
            r = client.patch(f"{CHAINS}/{cid}", json={"name": "x"}, headers=other)
            assert r.status_code == 404 and r.json()["error_code"] == "approval_chain_not_found"

    def test_blank_name_is_named(self, client, auth_headers):
        r = client.post(CHAINS, json={"name": "   ", "bands": [{"min_amount": 0, "levels": [ADMIN]}]},
                        headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_params"] == {"field": "name", "problem": "blank"}


# ── Evaluate ─────────────────────────────────────────────────────────────────

class TestEvaluate:

    def test_no_chain_means_nothing_required(self, client, viewer_headers):
        d = client.post(f"{CHAINS}/evaluate", json={"amount": 1000}, headers=viewer_headers).json()["data"]
        assert d["state"] == "not_required" and d["chain_id"] is None

    def test_the_band_for_the_value_and_fail_closed(self, client, auth_headers, viewer_headers):
        c = _center(client, auth_headers, "OPS")
        _chain(client, auth_headers, bands=[{"min_amount": 100, "levels": [ANALYST]},
                                            {"min_amount": 5000, "levels": [ANALYST, ADMIN]}])
        ev = lambda body: client.post(f"{CHAINS}/evaluate", json=body, headers=viewer_headers).json()["data"]  # noqa: E731
        assert ev({"amount": 50})["state"] == "not_required"
        mid = ev({"amount": 100})
        assert mid["state"] == "required" and mid["min_amount"] == 100.0 and mid["levels"] == [ANALYST]
        top = ev({"amount": 6000, "cost_center_id": c["id"]})
        assert top["min_amount"] == 5000.0 and len(top["levels"]) == 2
        assert top["fingerprint"].startswith(top["chain_id"] + "|5000.00|")
        assert ev({"amount": 1, "escalate": True})["min_amount"] == 5000.0
        assert ev({})["state"] == "unresolved" and ev({})["reason"] == "amount_unknown"
        assert ev({"amount": 1000, "cost_center_id": "ghost"})["reason"] == "cost_center_invalid"

    def test_body_is_validated(self, client, viewer_headers):
        r = client.post(f"{CHAINS}/evaluate", json={"amount": 2e12}, headers=viewer_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"


# ── Attribution of an order ──────────────────────────────────────────────────

class TestAttribution:

    def _put(self, client, h, po, center):
        return client.put(f"/api/v1/inventory/po/{po}/cost-center", json={"cost_center_id": center}, headers=h)

    def test_analyst_attributes_and_clears(self, client, auth_headers, analyst_headers, analyst_user,
                                           registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid)
        r = self._put(client, analyst_headers, po, c["id"])
        assert r.status_code == 200, r.text
        assert r.json()["data"] == {"po_log_id": po, "cost_center_id": c["id"], "changed": True}
        assert _row("inventory_po_log", po)["cost_center_id"] == c["id"]
        ev = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                       "AND action = 'purchase.order_cost_center_set' AND resource = %s", (tid, po))
        assert ev["user_id"] == analyst_user["user"]["id"] and ev["context"]["cost_center"] == "OPS"
        # the same value again: no change, no second event
        assert self._put(client, analyst_headers, po, c["id"]).json()["data"]["changed"] is False
        assert self._put(client, analyst_headers, po, None).json()["data"] == {
            "po_log_id": po, "cost_center_id": None, "changed": True}
        assert _row("inventory_po_log", po)["cost_center_id"] is None
        assert len(query("SELECT 1 FROM activity_logs WHERE tenant_id = %s "
                         "AND action = 'purchase.order_cost_center_set'", (tid,))) == 2

    def test_viewer_is_refused_and_the_order_is_unchanged(self, client, auth_headers, viewer_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid)
        assert self._put(client, viewer_headers, po, c["id"]).status_code == 403
        assert _row("inventory_po_log", po)["cost_center_id"] is None

    def test_unknown_order_center_and_other_tenants(self, client, auth_headers, registered_user,
                                                    make_tenant_user_headers):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid)
        r = self._put(client, auth_headers, "nope", c["id"])
        assert r.status_code == 404 and r.json()["error_code"] == "po_not_found"
        r = self._put(client, auth_headers, po, "ghost")
        assert r.status_code == 404 and r.json()["error_code"] == "cost_center_not_found"
        other = make_tenant_user_headers(role="admin")
        assert self._put(client, other, po, c["id"]).status_code == 404
        assert _row("inventory_po_log", po)["cost_center_id"] is None

    def test_inactive_center_and_missing_field(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        client.patch(f"{CENTERS}/{c['id']}", json={"active": False}, headers=auth_headers)
        po = _po(tid)
        r = self._put(client, auth_headers, po, c["id"])
        assert r.status_code == 409 and r.json()["error_code"] == "cost_center_inactive"
        r = client.put(f"/api/v1/inventory/po/{po}/cost-center", json={}, headers=auth_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"

    @pytest.mark.parametrize("sets,code,params", [
        ({"cancelled_at": "NOW()"}, "po_cancelled", {}),
        ({"sent_at": "NOW()"}, "po_cost_center_locked", {"reason": "sent"}),
        ({"approval_status": "'pending_approval'"}, "po_cost_center_locked", {"reason": "approval"}),
        ({"approval_status": "'approved'"}, "po_cost_center_locked", {"reason": "approval"}),
    ])
    def test_a_cancelled_sent_or_approving_order_is_locked(self, client, auth_headers, registered_user,
                                                           sets, code, params):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid)
        execute("UPDATE inventory_po_log SET " + ", ".join(f"{k} = {v}" for k, v in sets.items())
                + " WHERE id = %s", (po,))
        r = self._put(client, auth_headers, po, c["id"])
        assert r.status_code == 409 and r.json()["error_code"] == code
        assert r.json()["error_params"] == params
        assert _row("inventory_po_log", po)["cost_center_id"] is None

    def test_a_center_with_a_budget_is_chosen_when_the_order_is_created(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        root = _center(client, auth_headers, "ROOT")
        kid = _center(client, auth_headers, "KID", parent_id=root["id"])
        today = date.today()
        execute("""INSERT INTO purchase_budgets (id, root_id, revision, period_type, tenant_id, scope_type,
                          scope_value, amount, currency, hard_cap, period_start, period_end, created_by)
                   VALUES (%s, %s, 1, 'custom', %s, 'cost_center', %s, 5000, 'USD', TRUE, %s, %s, 'test')""",
                (uuid4().hex, uuid4().hex, tid, root["id"], today.replace(day=1), today.replace(day=28)))
        po = _po(tid)
        r = self._put(client, auth_headers, po, kid["id"])          # the budget sits on an ancestor
        assert r.status_code == 409 and r.json()["error_code"] == "po_cost_center_budgeted"
        assert r.json()["error_params"] == {"cost_center_id": kid["id"]}
        assert _row("inventory_po_log", po)["cost_center_id"] is None
        # moving OUT of a budgeted center is refused too
        po2 = _po(tid, center=kid["id"])
        r = self._put(client, auth_headers, po2, None)
        assert r.status_code == 409 and r.json()["error_code"] == "po_cost_center_budgeted"
        assert _row("inventory_po_log", po2)["cost_center_id"] == kid["id"]

    def test_scoped_user_cannot_touch_an_order_outside_their_warehouses(self, client, auth_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _center(client, auth_headers, "OPS")
        po = _po(tid)
        execute("UPDATE inventory_po_log SET destination_warehouse = 'Elsewhere' WHERE id = %s", (po,))
        h = _scoped(tid)
        r = self._put(client, h, po, c["id"])
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_out_of_scope"
        assert _row("inventory_po_log", po)["cost_center_id"] is None
