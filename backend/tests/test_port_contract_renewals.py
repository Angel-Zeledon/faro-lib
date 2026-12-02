"""The contract renewal routes, ported from Rust to Python:

    GET  /supply-contracts/renewals
    GET  /supply-contracts/{root_id}/comparison
    POST /supply-contracts/{root_id}/renew

Every claim about state is read back from the database.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.db.connection import execute, query, query_one
from backend.users import service as user_svc

URL = "/api/v1/supply-contracts"


def _today() -> date:
    """The service reads the UTC date."""
    return datetime.now(timezone.utc).date()


def _body(**over):
    today = _today()
    b = {
        "customer": "Renewal Corp",
        "lines": [{"sku": "SKU-R", "total_quantity": 1200, "unit_price": 3.5}],
        "period_start": (today - timedelta(days=60)).isoformat(),
        "period_end": (today + timedelta(days=100)).isoformat(),
        "schedule_kind": "monthly",
        "status": "active",
    }
    b.update(over)
    return b


def _create(client, headers, **over):
    r = client.post(URL, json=_body(**over), headers=headers)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _current(root_id):
    return query_one("SELECT * FROM supply_contracts WHERE root_id = %s AND superseded_by IS NULL",
                     (root_id,))


def _count(tid):
    return query_one("SELECT COUNT(*) AS n FROM supply_contracts WHERE tenant_id = %s", (tid,))["n"]


def _plus_months(d: date, k: int) -> date:
    m = d.month - 1 + k
    return date(d.year + m // 12, m % 12 + 1, d.day)


# ── GET /supply-contracts/renewals ───────────────────────────────────────────

class TestRenewalsList:

    def test_lists_an_active_contract_with_its_state(self, client, analyst_headers, viewer_headers):
        c = _create(client, analyst_headers, notice_days=30, auto_renew=True,
                    period_end=(_today() + timedelta(days=50)).isoformat())
        r = client.get(f"{URL}/renewals", headers=viewer_headers)      # a viewer may read
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        assert d["within_days"] == 90 and d["default_lead_days"] == [60, 30, 7]
        assert d["today"] == datetime.now(timezone.utc).date().isoformat()
        (item,) = d["items"]
        assert item["root_id"] == c["root_id"] and item["customer"] == "Renewal Corp"
        assert item["renewal"]["bucket"] == "due_soon"
        assert item["renewal"]["days_to_expiry"] == 50
        assert item["renewal"]["notice_deadline"] == (_today() + timedelta(days=20)).isoformat()
        assert item["renewal"]["notice_days"] == 30 and item["renewal"]["auto_renew"] is True
        assert item["renewal_lead_days"] is None and item["renewal_lead_days_is_default"] is True
        assert item["renewal_lead_days_effective"] == [60, 30, 7]
        assert set(item["comparison"]) == {"committed_units", "due_to_date", "delivered_units",
                                           "shortfall_to_date", "fill_rate_pct", "term_fill_pct",
                                           "late_deliveries", "overdue_open", "fulfilled_undated"}

    def test_far_contracts_are_counted_not_listed(self, client, analyst_headers):
        _create(client, analyst_headers, period_end=(_today() + timedelta(days=400)).isoformat())
        d = client.get(f"{URL}/renewals?within_days=30", headers=analyst_headers).json()["data"]
        assert d["items"] == [] and d["later_count"] == 1

    def test_bucket_filter_counts_what_it_hides(self, client, analyst_headers):
        _create(client, analyst_headers, period_end=(_today() + timedelta(days=20)).isoformat())
        d = client.get(f"{URL}/renewals?bucket=expired", headers=analyst_headers).json()["data"]
        assert d["items"] == [] and d["filtered_out_by_bucket"] == 1
        d = client.get(f"{URL}/renewals?bucket=due_soon", headers=analyst_headers).json()["data"]
        assert len(d["items"]) == 1

    @pytest.mark.parametrize("qs", ["within_days=0", "within_days=731", "bucket=later", "within_days=x"])
    def test_bad_query_is_a_422(self, client, analyst_headers, qs):
        assert client.get(f"{URL}/renewals?{qs}", headers=analyst_headers).status_code == 422

    def test_draft_and_other_tenants_contracts_are_not_listed(self, client, analyst_headers,
                                                              make_tenant_user_headers):
        _create(client, analyst_headers, status="draft")
        other = make_tenant_user_headers(role="analyst")
        _create(client, other)
        d = client.get(f"{URL}/renewals", headers=analyst_headers).json()["data"]
        assert d["items"] == []

    def test_a_renewed_contract_is_hidden_and_counted(self, client, analyst_headers):
        c = _create(client, analyst_headers)
        assert client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                           headers=analyst_headers).status_code == 201
        d = client.get(f"{URL}/renewals", headers=analyst_headers).json()["data"]
        assert d["items"] == [] and d["hidden_renewed"] == 1

    def test_requires_a_login(self, client):
        assert client.get(f"{URL}/renewals").status_code in (401, 403)

    def test_renewals_is_not_read_as_a_contract_id(self, client, analyst_headers):
        r = client.get(f"{URL}/renewals", headers=analyst_headers)
        assert r.status_code == 200 and "items" in r.json()["data"]

    def test_scoped_user_sees_only_their_warehouses(self, client, registered_user, analyst_headers):
        tid = registered_user["tenant"]["id"]
        norte = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, 'Norte') RETURNING id", (tid,))["id"]
        soon = (_today() + timedelta(days=50)).isoformat()
        _create(client, analyst_headers, customer="Company wide", period_end=soon)
        _create(client, analyst_headers, customer="Norte only", warehouse_id=norte, period_end=soon)
        u = user_svc.create_user(tenant_id=tid, email=f"s-{uuid4().hex[:8]}@example.com",
                                 password="TestPass123!", role="analyst")
        user_svc.mark_verified(tid, u["id"])
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([norte]), u["id"]))
        h = {"Authorization": f"Bearer {create_access_token(u['id'], tid, 'analyst', email_verified=True)}"}
        d = client.get(f"{URL}/renewals", headers=h).json()["data"]
        assert [i["customer"] for i in d["items"]] == ["Norte only"]
        assert {i["customer"] for i in client.get(f"{URL}/renewals", headers=analyst_headers).json()["data"]["items"]} \
            == {"Company wide", "Norte only"}


# ── GET /supply-contracts/{root_id}/comparison ───────────────────────────────

class TestComparison:

    def test_committed_against_delivered(self, client, analyst_headers, viewer_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _create(client, analyst_headers)
        rid = c["root_id"]
        live = query("SELECT id, quantity, contract_release_date FROM committed_demand "
                     "WHERE tenant_id = %s AND contract_root_id = %s ORDER BY contract_release_date", (tid, rid))
        assert live, "an active contract materialises its releases"
        first = live[0]
        # delivered three days AFTER the release date it stands for: a late delivery
        execute("UPDATE committed_demand SET status = 'fulfilled', status_changed_at = %s WHERE id = %s",
                (datetime.combine(first["contract_release_date"] + timedelta(days=3), datetime.min.time(),
                                  tzinfo=timezone.utc), first["id"]))
        r = client.get(f"{URL}/{rid}/comparison", headers=viewer_headers)
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        cmp = d["comparison"]
        assert d["root_id"] == rid and d["customer"] == "Renewal Corp" and d["status"] == "active"
        assert d["tolerance_pct"] == 0.0
        assert cmp["delivered_units"] == round(first["quantity"], 4)
        assert cmp["late_deliveries"] == 1 and cmp["max_days_late"] == 3
        assert cmp["committed_units"] == 1200.0
        assert d["term_days"] == 161 and d["elapsed_days"] == 61
        assert d["renewal"]["bucket"] in ("due_soon", "upcoming")
        assert d["renewed_to_root_id"] is None and d["renewed_from_root_id"] is None
        assert [l["sku"] for l in cmp["lines"]] == ["SKU-R"]

    def test_a_draft_has_no_renewal_state(self, client, analyst_headers):
        c = _create(client, analyst_headers, status="draft")
        d = client.get(f"{URL}/{c['root_id']}/comparison", headers=analyst_headers).json()["data"]
        assert d["renewal"] is None

    def test_names_the_renewal_in_both_directions(self, client, analyst_headers):
        c = _create(client, analyst_headers)
        n = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                        headers=analyst_headers).json()["data"]
        old = client.get(f"{URL}/{c['root_id']}/comparison", headers=analyst_headers).json()["data"]
        new = client.get(f"{URL}/{n['root_id']}/comparison", headers=analyst_headers).json()["data"]
        assert old["renewed_to_root_id"] == n["root_id"]
        assert new["renewed_from_root_id"] == c["root_id"]

    def test_unknown_and_other_tenants_contracts_are_404(self, client, analyst_headers,
                                                         make_tenant_user_headers):
        other = make_tenant_user_headers(role="analyst")
        theirs = _create(client, other)
        for rid in ("nope", theirs["root_id"]):
            r = client.get(f"{URL}/{rid}/comparison", headers=analyst_headers)
            assert r.status_code == 404 and r.json()["error_code"] == "supply_contract_not_found"

    def test_scoped_user_cannot_read_a_company_wide_contract(self, client, registered_user, analyst_headers):
        tid = registered_user["tenant"]["id"]
        norte = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, 'Norte') RETURNING id", (tid,))["id"]
        c = _create(client, analyst_headers)
        u = user_svc.create_user(tenant_id=tid, email=f"s-{uuid4().hex[:8]}@example.com",
                                 password="TestPass123!", role="viewer")
        user_svc.mark_verified(tid, u["id"])
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([norte]), u["id"]))
        h = {"Authorization": f"Bearer {create_access_token(u['id'], tid, 'viewer', email_verified=True)}"}
        r = client.get(f"{URL}/{c['root_id']}/comparison", headers=h)
        assert r.status_code == 403 and r.json()["error_code"] == "supply_contract_scope_company_wide"


# ── POST /supply-contracts/{root_id}/renew ───────────────────────────────────

class TestRenew:

    def test_viewer_is_refused_and_nothing_is_written(self, client, analyst_headers, viewer_headers,
                                                       registered_user):
        tid = registered_user["tenant"]["id"]
        c = _create(client, analyst_headers)
        before = _count(tid)
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=viewer_headers)
        assert r.status_code == 403
        assert _count(tid) == before

    def test_analyst_renews_into_a_new_draft_lineage(self, client, analyst_headers, analyst_user,
                                                      registered_user):
        tid = registered_user["tenant"]["id"]
        c = _create(client, analyst_headers, notice_days=45, auto_renew=True, renewal_lead_days=[90, 14],
                    reference="PO-9", note="keep me")
        old = _current(c["root_id"])
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=analyst_headers)
        assert r.status_code == 201, r.text
        d = r.json()["data"]
        new = _current(d["root_id"])
        assert new is not None and new["id"] == d["id"] == d["root_id"]
        assert (new["revision"], new["status"]) == (1, "draft")
        assert new["renewed_from_root_id"] == c["root_id"]
        # the same length of term, starting the day after the old one ended
        assert new["period_start"] == old["period_end"] + timedelta(days=1)
        assert (new["period_end"] - new["period_start"]) == (old["period_end"] - old["period_start"])
        assert (new["customer"], new["reference"], new["note"]) == ("Renewal Corp", "PO-9", "keep me")
        assert new["lines"] == old["lines"] and new["schedule_kind"] == "monthly"
        assert (new["notice_days"], new["auto_renew"], new["renewal_lead_days"]) == (45, True, [90, 14])
        assert new["created_by"] == analyst_user["user"]["id"]
        assert d["status"] == "draft" and d["prices_carried"] is True and d["materialised"] == 0
        assert d["releases"] is None and d["renewed_from_root_id"] == c["root_id"]
        assert d["period_start"] == new["period_start"].isoformat()
        # the old contract is untouched, and a draft materialises nothing
        after = _current(c["root_id"])
        assert (after["revision"], after["status"]) == (old["revision"], old["status"])
        assert query("SELECT 1 FROM committed_demand WHERE contract_root_id = %s", (d["root_id"],)) == []
        ev = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                       "AND action = 'supply_contract.renewed' AND resource = %s", (tid, d["root_id"]))
        assert ev["user_id"] == analyst_user["user"]["id"]
        assert ev["context"]["renewed_from"] == c["root_id"] and ev["context"]["customer"] == "Renewal Corp"

    def test_a_whole_month_term_keeps_its_month_boundaries(self, client, analyst_headers):
        today = _today()
        start = today.replace(day=1)
        end = _plus_months(start, 3) - timedelta(days=1)
        c = _create(client, analyst_headers, period_start=start.isoformat(), period_end=end.isoformat())
        d = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                        headers=analyst_headers).json()["data"]
        assert d["period_start"] == _plus_months(start, 3).isoformat()
        assert d["period_end"] == (_plus_months(start, 6) - timedelta(days=1)).isoformat()

    def test_an_explicit_schedule_is_shifted_with_the_term(self, client, analyst_headers):
        today = _today()
        start = today.replace(day=1)
        end = _plus_months(start, 3) - timedelta(days=1)
        r1, r2 = start.replace(day=5), _plus_months(start, 2).replace(day=20)
        c = _create(client, analyst_headers, period_start=start.isoformat(), period_end=end.isoformat(),
                    schedule_kind="explicit",
                    lines=[{"sku": "SKU-R"}],
                    releases=[{"sku": "SKU-R", "date": r1.isoformat(), "quantity": 10},
                              {"sku": "SKU-R", "date": r2.isoformat(), "quantity": 20}])
        d = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                        headers=analyst_headers).json()["data"]
        assert d["releases"] == 2 and d["prices_carried"] is False
        new = _current(d["root_id"])
        assert [(x["date"], x["quantity"]) for x in new["releases"]] == [
            (_plus_months(r1, 3).isoformat(), 10.0), (_plus_months(r2, 3).isoformat(), 20.0)]

    def test_stale_revision_is_a_409_and_writes_nothing(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _create(client, analyst_headers)
        before = _count(tid)
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 5}, headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "supply_contract_stale"
        assert r.json()["error_params"] == {"revision": 1}
        assert _count(tid) == before

    def test_the_same_contract_cannot_be_renewed_twice(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        c = _create(client, analyst_headers)
        first = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                            headers=analyst_headers).json()["data"]
        before = _count(tid)
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "supply_contract_already_renewed"
        assert r.json()["error_params"] == {"renewed_root_id": first["root_id"]}
        assert _count(tid) == before
        # a cancelled renewal frees the contract to be renewed again
        assert client.post(f"{URL}/{first['root_id']}/status",
                           json={"status": "cancelled", "expected_revision": 1},
                           headers=analyst_headers).status_code == 200
        assert client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1},
                           headers=analyst_headers).status_code == 201

    def test_only_active_or_closed_contracts_renew(self, client, analyst_headers):
        c = _create(client, analyst_headers, status="draft")
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "supply_contract_renewal_status_invalid"
        assert r.json()["error_params"] == {"status": "draft"}

    def test_a_term_that_already_ended_is_refused(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        old_start = _today() - timedelta(days=900)
        c = _create(client, analyst_headers)
        execute("UPDATE supply_contracts SET status = 'closed', period_start = %s, period_end = %s "
                "WHERE root_id = %s", (old_start, old_start + timedelta(days=100), c["root_id"]))
        before = _count(tid)
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "supply_contract_renewal_period_elapsed"
        assert _count(tid) == before

    def test_unknown_and_other_tenants_contracts_are_404(self, client, analyst_headers, make_tenant_user_headers,
                                                         registered_user):
        other, other_tid = make_tenant_user_headers(role="analyst", return_tenant_id=True)
        theirs = _create(client, other)
        for rid in ("nope", theirs["root_id"]):
            r = client.post(f"{URL}/{rid}/renew", json={"expected_revision": 1}, headers=analyst_headers)
            assert r.status_code == 404 and r.json()["error_code"] == "supply_contract_not_found"
        assert _count(other_tid) == 1

    @pytest.mark.parametrize("body", [{}, {"expected_revision": 0}, {"expected_revision": "x"},
                                      {"expected_revision": 1.5}, {"expected_revision": None}])
    def test_body_is_validated(self, client, analyst_headers, body):
        c = _create(client, analyst_headers)
        r = client.post(f"{URL}/{c['root_id']}/renew", json=body, headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"

    def test_scoped_user_cannot_renew_a_company_wide_contract(self, client, registered_user, analyst_headers):
        tid = registered_user["tenant"]["id"]
        norte = query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, 'Norte') RETURNING id", (tid,))["id"]
        c = _create(client, analyst_headers)
        u = user_svc.create_user(tenant_id=tid, email=f"s-{uuid4().hex[:8]}@example.com",
                                 password="TestPass123!", role="analyst")
        user_svc.mark_verified(tid, u["id"])
        execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([norte]), u["id"]))
        h = {"Authorization": f"Bearer {create_access_token(u['id'], tid, 'analyst', email_verified=True)}"}
        before = _count(tid)
        r = client.post(f"{URL}/{c['root_id']}/renew", json={"expected_revision": 1}, headers=h)
        assert r.status_code == 403 and r.json()["error_code"] == "supply_contract_scope_company_wide"
        assert _count(tid) == before
