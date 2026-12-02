"""Recurring delivery schedules, ported from Rust to Python:

    GET, POST   /recurring-deliveries
    POST        /recurring-deliveries/preview
    GET, PATCH  /recurring-deliveries/{id}
    POST        /recurring-deliveries/{id}/status

plus the materialiser pass the worker runs. Every claim about state is read back
from the database.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.auth.jwt_handler import create_access_token
from backend.db.connection import execute, query, query_one
from backend.inventory import recurring_delivery_dates as rdd
from backend.inventory import recurring_delivery_service as svc
from backend.users import service as user_svc

URL = "/api/v1/recurring-deliveries"


def _body(**over):
    today = date.today()
    b = {"customer": "ACME", "sku": "SKU-R", "quantity": 25, "frequency": "weekly", "weekday": 2,
         "start_date": today.isoformat(), "end_date": (today + timedelta(days=90)).isoformat()}
    b.update(over)
    return b


def _create(client, h, **over):
    r = client.post(URL, json=_body(**over), headers=h)
    assert r.status_code == 201, r.text
    return r.json()["data"]


def _expected_dates(**over):
    b = _body(**over)
    spec = {"frequency": b["frequency"], "weekday": b.get("weekday"), "day_of_month": b.get("day_of_month"),
            "start_date": date.fromisoformat(b["start_date"]), "end_date": date.fromisoformat(b["end_date"]),
            "holiday_dates": [date.fromisoformat(d) for d in b.get("holiday_dates", [])],
            "avoid_weekends": b.get("avoid_weekends", False), "shift_rule": b.get("shift_rule", "after")}
    today = date.today()
    return rdd.occurrences(spec, today, today + timedelta(days=180))


def _rows(sid, **where):
    sql = "SELECT * FROM committed_demand WHERE contract_root_id = %s"
    args = [sid]
    for k, v in where.items():
        sql += f" AND {k} = %s"
        args.append(v)
    return query(sql + " ORDER BY delivery_date", tuple(args))


def _schedule(sid):
    return query_one("SELECT * FROM recurring_delivery_schedules WHERE id = %s", (sid,))


def _scoped(tid, role="analyst"):
    wh = {n: query_one("INSERT INTO warehouses (tenant_id, name) VALUES (%s, %s) RETURNING id",
                       (tid, f"{n}-{uuid4().hex[:4]}"))["id"] for n in ("mine", "theirs")}
    u = user_svc.create_user(tenant_id=tid, email=f"{role}-{uuid4().hex[:8]}@example.com",
                             password="TestPass123!", role=role)
    user_svc.mark_verified(tid, u["id"])
    execute("UPDATE users SET warehouse_scope = %s::jsonb WHERE id = %s", (json.dumps([wh["mine"]]), u["id"]))
    h = {"Authorization": f"Bearer {create_access_token(u['id'], tid, role, email_verified=True)}"}
    return wh, h


# ── Preview ──────────────────────────────────────────────────────────────────

class TestPreview:

    def test_dates_and_totals_without_writing(self, client, viewer_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        r = client.post(f"{URL}/preview", json=_body(), headers=viewer_headers)   # a viewer may preview
        assert r.status_code == 200, r.text
        d = r.json()["data"]
        want = rdd.occurrences(
            {"frequency": "weekly", "weekday": 2, "day_of_month": None, "start_date": date.today(),
             "end_date": date.today() + timedelta(days=90), "holiday_dates": [], "avoid_weekends": False,
             "shift_rule": "after"},
            date.today() - timedelta(days=62), date.today() + timedelta(days=152))
        assert d["total"] == len(want) and d["truncated"] is False and d["skipped"] == 0
        assert [x["delivery_date"] for x in d["deliveries"]] == [dl.isoformat() for _, dl in want]
        assert d["total_units"] == 25 * len(want) and d["quantity"] == 25.0
        assert query("SELECT 1 FROM recurring_delivery_schedules WHERE tenant_id = %s", (tid,)) == []

    def test_holidays_shift_and_skip(self, client, viewer_headers):
        first = _expected_dates()[0][0]
        body = _body(holiday_dates=[first.isoformat()])
        d = client.post(f"{URL}/preview", json=body, headers=viewer_headers).json()["data"]
        moved = next(x for x in d["deliveries"] if x["nominal_date"] == first.isoformat())
        assert moved["shifted"] is True and moved["delivery_date"] == (first + timedelta(days=1)).isoformat()
        d = client.post(f"{URL}/preview", json={**body, "shift_rule": "skip"}, headers=viewer_headers).json()["data"]
        assert d["skipped"] == 1 and all(x["nominal_date"] != first.isoformat() for x in d["deliveries"])

    def test_requires_a_login(self, client):
        assert client.post(f"{URL}/preview", json=_body()).status_code in (401, 403)


# ── Create ───────────────────────────────────────────────────────────────────

class TestCreate:

    def test_viewer_is_refused_and_nothing_is_written(self, client, viewer_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        assert client.post(URL, json=_body(), headers=viewer_headers).status_code == 403
        assert query("SELECT 1 FROM recurring_delivery_schedules WHERE tenant_id = %s", (tid,)) == []
        assert query("SELECT 1 FROM committed_demand WHERE tenant_id = %s", (tid,)) == []

    def test_analyst_creates_and_the_commitments_are_made_at_once(self, client, analyst_headers, analyst_user,
                                                                   registered_user):
        tid = registered_user["tenant"]["id"]
        d = _create(client, analyst_headers, reference="PO-1", note="n", holiday_dates=["2030-01-01"])
        want = _expected_dates(holiday_dates=["2030-01-01"])
        row = _schedule(d["id"])
        assert d["id"].startswith("rds_") and row["tenant_id"] == tid
        assert (row["customer"], row["sku"], row["quantity"], row["frequency"], row["weekday"]) == \
            ("ACME", "SKU-R", 25.0, "weekly", 2)
        assert (row["status"], row["revision"], row["horizon_days"]) == ("active", 1, 180)
        assert row["created_by"] == analyst_user["user"]["id"] and row["last_materialised_at"] is not None
        assert row["holiday_dates"] == ["2030-01-01"] and row["reference"] == "PO-1"
        rows = _rows(d["id"])
        assert [r["delivery_date"] for r in rows] == [dl for _, dl in want]
        assert [r["contract_release_date"] for r in rows] == [n for n, _ in want]
        assert all((r["status"], r["source"], r["contract_id"], r["customer"], r["quantity"], r["note"]) ==
                   ("open", "contract", d["id"], "ACME", 25.0, "PO-1") for r in rows)
        assert d["materialised"] == len(want) and d["updated"] == 0 and d["withdrawn"] == 0
        assert d["progress"]["open"] == len(want) and d["progress"]["missing"] == 0
        assert d["progress"]["next_delivery"]["date"] == want[0][1].isoformat()
        assert [x["delivery_date"] for x in d["deliveries"]] == [dl.isoformat() for _, dl in want]
        ev = query_one("SELECT user_id, context FROM activity_logs WHERE tenant_id = %s "
                       "AND action = 'recurring_delivery.created' AND resource = %s", (tid, d["id"]))
        assert ev["user_id"] == analyst_user["user"]["id"] and ev["context"]["frequency"] == "weekly"

    def test_monthly_rule_and_dropped_irrelevant_rule(self, client, analyst_headers):
        d = _create(client, analyst_headers, frequency="monthly", day_of_month=15, weekday=3)
        row = _schedule(d["id"])
        assert (row["weekday"], row["day_of_month"]) == (None, 15)
        d = _create(client, analyst_headers, frequency="semimonthly", sku="SKU-S", weekday=1, day_of_month=9)
        assert (_schedule(d["id"])["weekday"], _schedule(d["id"])["day_of_month"]) == (None, None)

    def test_the_materialiser_pass_is_idempotent_and_recorded(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        n = len(_rows(d["id"]))
        summary = svc.run_pass()
        assert summary["failed"] == 0 and summary["created"] == 0 and summary["schedules"] >= 1
        assert len(_rows(d["id"])) == n
        # a deleted future row is made again by the pass (the schedule is still owed it)
        execute("DELETE FROM committed_demand WHERE id = %s", (_rows(d["id"])[-1]["id"],))
        assert svc.run_pass()["created"] >= 1 and len(_rows(d["id"])) == n
        svc.run_daily_recurring_materialisation()
        loop = query_one("SELECT last_status, last_error FROM system_loop_runs WHERE loop = 'recurring_deliveries'")
        assert loop["last_status"] == "completed" and loop["last_error"] is None
        assert _schedule(d["id"])["last_materialise_error"] is None

    def test_a_failing_schedule_is_recorded_and_does_not_stop_the_pass(self, client, analyst_headers, monkeypatch):
        bad = _create(client, analyst_headers, sku="SKU-BAD")
        good = _create(client, analyst_headers, sku="SKU-GOOD")
        execute("DELETE FROM committed_demand WHERE contract_root_id IN (%s, %s)", (bad["id"], good["id"]))
        real = svc.fill

        def flaky(conn, s, on, horizon):
            if s["id"] == bad["id"]:
                raise RuntimeError("boom")
            return real(conn, s, on, horizon)

        monkeypatch.setattr(svc, "fill", flaky)
        summary = svc.run_pass()
        assert summary["failed"] == 1
        assert _schedule(bad["id"])["last_materialise_error"] == "boom"
        assert _rows(bad["id"]) == [] and len(_rows(good["id"])) > 0
        svc.run_daily_recurring_materialisation()
        loop = query_one("SELECT last_status, last_error FROM system_loop_runs WHERE loop = 'recurring_deliveries'")
        assert loop["last_status"] == "failed" and "1 of" in loop["last_error"]

    @pytest.mark.parametrize("over,code", [
        ({"customer": "   "}, "recurring_delivery_customer_required"),
        ({"sku": "  "}, "recurring_delivery_sku_required"),
        ({"frequency": "daily"}, "recurring_delivery_frequency_invalid"),
        ({"weekday": None}, "recurring_delivery_weekday_required"),
        ({"frequency": "monthly", "weekday": None}, "recurring_delivery_day_of_month_required"),
        ({"weekday": 7}, "recurring_delivery_field_invalid"),
        ({"weekday": 1.5}, "recurring_delivery_field_invalid"),
        ({"weekday": "2"}, "recurring_delivery_field_invalid"),
        ({"horizon_days": 0}, "recurring_delivery_field_invalid"),
        ({"start_date": "nope"}, "date_invalid_iso"),
        ({"end_date": "2020-01-01"}, "recurring_delivery_period_invalid"),
        ({"start_date": "2020-01-01", "end_date": "2020-02-01"}, "recurring_delivery_period_ended"),
        ({"end_date": "2099-01-01"}, "recurring_delivery_period_too_long"),
        ({"holiday_dates": ["2030-01-01", "nope"]}, "recurring_delivery_holiday_invalid"),
        ({"holiday_dates": "2030-01-01"}, "recurring_delivery_holiday_invalid"),
        ({"holiday_dates": ["2030-01-01"] * 51}, "recurring_delivery_too_many_holidays"),
        ({"avoid_weekends": True}, "recurring_delivery_weekend_rule_invalid"),
        ({"shift_rule": "never"}, "recurring_delivery_shift_rule_invalid"),
    ])
    def test_bad_terms_are_named_and_write_nothing(self, client, analyst_headers, registered_user, over, code):
        tid = registered_user["tenant"]["id"]
        r = client.post(URL, json=_body(**over), headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == code, r.text
        assert query("SELECT 1 FROM recurring_delivery_schedules WHERE tenant_id = %s", (tid,)) == []

    def test_a_window_with_no_delivery_is_refused(self, client, analyst_headers):
        first = _expected_dates()[0][0]
        r = client.post(URL, json=_body(start_date=(first + timedelta(days=1)).isoformat(),
                                        end_date=(first + timedelta(days=3)).isoformat()), headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "recurring_delivery_no_deliveries"

    @pytest.mark.parametrize("over", [{"quantity": 0}, {"quantity": 2e9}, {"customer": ""}, {"sku": "x" * 201},
                                      {"frequency": "x" * 21}, {"avoid_weekends": None}, {"shift_rule": None}])
    def test_shape_errors_are_422(self, client, analyst_headers, over):
        r = client.post(URL, json=_body(**over), headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "validation_error"

    def test_unknown_warehouse_is_a_404(self, client, analyst_headers):
        r = client.post(URL, json=_body(warehouse_id="ghost"), headers=analyst_headers)
        assert r.status_code == 404 and r.json()["error_code"] == "recurring_delivery_warehouse_unknown"

    def test_scoped_user_must_name_one_of_their_warehouses(self, client, registered_user):
        tid = registered_user["tenant"]["id"]
        wh, h = _scoped(tid)
        r = client.post(URL, json=_body(), headers=h)
        assert r.status_code == 422 and r.json()["error_code"] == "recurring_delivery_warehouse_required"
        r = client.post(URL, json=_body(warehouse_id=wh["theirs"]), headers=h)
        assert r.status_code == 403 and r.json()["error_code"] == "warehouse_out_of_scope"
        assert query("SELECT 1 FROM recurring_delivery_schedules WHERE tenant_id = %s", (tid,)) == []
        d = _create(client, h, warehouse_id=wh["mine"])
        assert _schedule(d["id"])["warehouse_id"] == wh["mine"] and d["warehouse_name"].startswith("mine-")
        assert {r["warehouse_id"] for r in _rows(d["id"])} == {wh["mine"]}


# ── Read ─────────────────────────────────────────────────────────────────────

class TestRead:

    def test_list_filter_and_one(self, client, analyst_headers, viewer_headers):
        a = _create(client, analyst_headers)
        b = _create(client, analyst_headers, sku="SKU-B")
        client.post(f"{URL}/{b['id']}/status", json={"status": "paused", "expected_revision": 1},
                    headers=analyst_headers)
        d = client.get(URL, headers=viewer_headers).json()["data"]
        assert d["statuses"] == ["active", "paused", "cancelled"]
        assert {i["id"] for i in d["items"]} == {a["id"], b["id"]}
        assert all("deliveries" not in i for i in d["items"])               # the list is light
        assert [i["id"] for i in client.get(f"{URL}?status=paused", headers=viewer_headers)
                .json()["data"]["items"]] == [b["id"]]
        one = client.get(f"{URL}/{a['id']}", headers=viewer_headers).json()["data"]
        assert one["id"] == a["id"] and len(one["deliveries"]) == len(_rows(a["id"]))
        assert one["effective_horizon_days"] == 180 and one["period_ended"] is False

    def test_bad_status_filter_is_422(self, client, viewer_headers):
        r = client.get(f"{URL}?status=bogus", headers=viewer_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "recurring_delivery_status_invalid"

    def test_unknown_and_other_tenants_schedules_are_404(self, client, analyst_headers, make_tenant_user_headers):
        d = _create(client, analyst_headers)
        other = make_tenant_user_headers(role="admin")
        assert client.get(URL, headers=other).json()["data"]["items"] == []
        for sid in (d["id"], "nope"):
            r = client.get(f"{URL}/{sid}", headers=other)
            assert r.status_code == 404 and r.json()["error_code"] == "recurring_delivery_not_found"

    def test_progress_counts_fulfilled_overdue_and_missing(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        rows = _rows(d["id"])
        execute("UPDATE committed_demand SET status = 'fulfilled' WHERE id = %s", (rows[0]["id"],))
        execute("UPDATE committed_demand SET delivery_date = %s WHERE id = %s",
                (date.today() - timedelta(days=3), rows[1]["id"]))
        execute("DELETE FROM committed_demand WHERE id = %s", (rows[2]["id"],))
        p = client.get(f"{URL}/{d['id']}", headers=analyst_headers).json()["data"]["progress"]
        assert (p["fulfilled"], p["overdue"], p["missing"]) == (1, 1, 1)
        assert p["delivered_units"] == 25.0 and p["open"] == len(rows) - 2
        assert p["next_delivery"]["date"] == rows[3]["delivery_date"].isoformat()

    def test_scoped_user_sees_only_their_warehouses_schedules(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        wh, h = _scoped(tid)
        company = _create(client, analyst_headers)
        mine = _create(client, h, warehouse_id=wh["mine"])
        assert [i["id"] for i in client.get(URL, headers=h).json()["data"]["items"]] == [mine["id"]]
        r = client.get(f"{URL}/{company['id']}", headers=h)
        assert r.status_code == 404 and r.json()["error_code"] == "recurring_delivery_not_found"


# ── Update ───────────────────────────────────────────────────────────────────

class TestUpdate:

    def test_viewer_is_refused_and_the_schedule_is_unchanged(self, client, analyst_headers, viewer_headers):
        d = _create(client, analyst_headers)
        r = client.patch(f"{URL}/{d['id']}", json={**_body(quantity=99), "expected_revision": 1},
                         headers=viewer_headers)
        assert r.status_code == 403
        assert _schedule(d["id"])["quantity"] == 25.0 and _schedule(d["id"])["revision"] == 1

    def test_editing_revises_only_the_future_open_rows(self, client, analyst_headers, analyst_user, registered_user):
        tid = registered_user["tenant"]["id"]
        d = _create(client, analyst_headers)
        rows = _rows(d["id"])
        execute("UPDATE committed_demand SET status = 'fulfilled' WHERE id = %s", (rows[0]["id"],))
        execute("UPDATE committed_demand SET status = 'cancelled' WHERE id = %s", (rows[1]["id"],))
        r = client.patch(f"{URL}/{d['id']}", json={**_body(quantity=40, customer="ACME 2"), "expected_revision": 1},
                         headers=analyst_headers)
        assert r.status_code == 200, r.text
        out = r.json()["data"]
        assert (out["revision"], out["quantity"], out["customer"]) == (2, 40.0, "ACME 2")
        assert out["updated"] == len(rows) - 2 and out["withdrawn"] == 0 and out["materialised"] == 0
        after = {r["id"]: r for r in _rows(d["id"])}
        assert after[rows[0]["id"]]["quantity"] == 25.0 and after[rows[0]["id"]]["status"] == "fulfilled"
        assert after[rows[1]["id"]]["quantity"] == 25.0 and after[rows[1]["id"]]["status"] == "cancelled"
        assert all(r["quantity"] == 40.0 and r["customer"] == "ACME 2" for k, r in after.items()
                   if k not in (rows[0]["id"], rows[1]["id"]))
        ev = query_one("SELECT user_id FROM activity_logs WHERE tenant_id = %s "
                       "AND action = 'recurring_delivery.revised' AND resource = %s", (tid, d["id"]))
        assert ev["user_id"] == analyst_user["user"]["id"]

    def test_a_shorter_end_date_withdraws_the_rows_it_no_longer_owes(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        rows = _rows(d["id"])
        new_end = rows[2]["delivery_date"]
        r = client.patch(f"{URL}/{d['id']}", json={**_body(end_date=new_end.isoformat()), "expected_revision": 1},
                         headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["withdrawn"] == len(rows) - 3
        live = [x for x in _rows(d["id"]) if x["contract_withdrawn_at"] is None and x["status"] == "open"]
        assert len(live) == 3
        gone = [x for x in _rows(d["id"]) if x["contract_withdrawn_at"] is not None]
        assert len(gone) == len(rows) - 3 and all(x["status"] == "cancelled" for x in gone)

    def test_stale_sku_locked_and_cancelled(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        r = client.patch(f"{URL}/{d['id']}", json={**_body(), "expected_revision": 4}, headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "recurring_delivery_stale"
        assert r.json()["error_params"] == {"revision": 1}
        r = client.patch(f"{URL}/{d['id']}", json={**_body(sku="OTHER"), "expected_revision": 1},
                         headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "recurring_delivery_sku_locked"
        assert _schedule(d["id"])["revision"] == 1
        client.post(f"{URL}/{d['id']}/status", json={"status": "cancelled", "expected_revision": 1},
                    headers=analyst_headers)
        r = client.patch(f"{URL}/{d['id']}", json={**_body(), "expected_revision": 2}, headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "recurring_delivery_final"

    def test_404_and_validation(self, client, analyst_headers, make_tenant_user_headers):
        d = _create(client, analyst_headers)
        other = make_tenant_user_headers(role="admin")
        for h, sid in ((other, d["id"]), (analyst_headers, "nope")):
            r = client.patch(f"{URL}/{sid}", json={**_body(), "expected_revision": 1}, headers=h)
            assert r.status_code == 404 and r.json()["error_code"] == "recurring_delivery_not_found"
        for rev in (0, "x", None):
            r = client.patch(f"{URL}/{d['id']}", json={**_body(), "expected_revision": rev}, headers=analyst_headers)
            assert r.status_code == 422 and r.json()["error_code"] == "validation_error"
        r = client.patch(f"{URL}/{d['id']}", json=_body(), headers=analyst_headers)      # revision missing
        assert r.status_code == 422
        assert _schedule(d["id"])["revision"] == 1


# ── Status ───────────────────────────────────────────────────────────────────

class TestStatus:

    def test_pause_withdraws_the_future_and_resume_makes_it_again(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        d = _create(client, analyst_headers)
        rows = _rows(d["id"])
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "paused", "expected_revision": 1},
                        headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["status"] == "paused" and r.json()["data"]["withdrawn"] == len(rows)
        assert _schedule(d["id"])["status"] == "paused" and _schedule(d["id"])["revision"] == 2
        assert all(x["status"] == "cancelled" and x["contract_withdrawn_at"] is not None for x in _rows(d["id"]))
        assert svc.run_pass(tid)["schedules"] == 0                      # a paused schedule is not topped up
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "active", "expected_revision": 2},
                        headers=analyst_headers)
        assert r.json()["data"]["materialised"] == len(rows)
        live = [x for x in _rows(d["id"]) if x["contract_withdrawn_at"] is None]
        assert len(live) == len(rows) and all(x["status"] == "open" for x in live)
        ev = query("SELECT 1 FROM activity_logs WHERE tenant_id = %s AND action = 'recurring_delivery.status_changed' "
                   "AND resource = %s", (tid, d["id"]))
        assert len(ev) == 2

    def test_cancelled_is_final_and_bad_moves_are_named(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "active", "expected_revision": 1},
                        headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "recurring_delivery_transition_invalid"
        assert r.json()["error_params"] == {"from": "active", "to": "active"}
        assert client.post(f"{URL}/{d['id']}/status", json={"status": "cancelled", "expected_revision": 1},
                           headers=analyst_headers).status_code == 200
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "active", "expected_revision": 2},
                        headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_params"] == {"from": "cancelled", "to": "active"}

    def test_stale_unknown_status_viewer_and_404(self, client, analyst_headers, viewer_headers,
                                                  make_tenant_user_headers):
        d = _create(client, analyst_headers)
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "paused", "expected_revision": 3},
                        headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "recurring_delivery_stale"
        r = client.post(f"{URL}/{d['id']}/status", json={"status": "bogus", "expected_revision": 1},
                        headers=analyst_headers)
        assert r.status_code == 422 and r.json()["error_code"] == "recurring_delivery_status_invalid"
        assert client.post(f"{URL}/{d['id']}/status", json={"status": "paused", "expected_revision": 1},
                           headers=viewer_headers).status_code == 403
        other = make_tenant_user_headers(role="admin")
        assert client.post(f"{URL}/{d['id']}/status", json={"status": "paused", "expected_revision": 1},
                           headers=other).status_code == 404
        assert _schedule(d["id"])["status"] == "active" and _schedule(d["id"])["revision"] == 1
        assert client.post(f"{URL}/{d['id']}/status", json={"status": "paused"},
                           headers=analyst_headers).status_code == 422

    def test_a_delivered_row_survives_a_cancel(self, client, analyst_headers):
        d = _create(client, analyst_headers)
        first = _rows(d["id"])[0]
        execute("UPDATE committed_demand SET status = 'fulfilled' WHERE id = %s", (first["id"],))
        client.post(f"{URL}/{d['id']}/status", json={"status": "cancelled", "expected_revision": 1},
                    headers=analyst_headers)
        row = query_one("SELECT status, contract_withdrawn_at FROM committed_demand WHERE id = %s", (first["id"],))
        assert row["status"] == "fulfilled" and row["contract_withdrawn_at"] is None


class TestHorizon:

    @pytest.mark.parametrize("own,lead,want", [(180, 0.0, 180), (180, 100.0, 180), (180, 150.5, 211),
                                               (30, 20.0, 80), (180, 9999.0, 730), (180, float("nan"), 180)])
    def test_the_horizon_follows_the_lead_time_with_a_margin(self, own, lead, want):
        assert svc.horizon_for(own, lead) == want

    def test_a_long_lead_time_extends_what_is_materialised(self, client, analyst_headers, registered_user):
        tid = registered_user["tenant"]["id"]
        execute("INSERT INTO inventory_stock (tenant_id, sku, lead_time_days) VALUES (%s, 'SKU-L', 250)", (tid,))
        d = _create(client, analyst_headers, sku="SKU-L", end_date=(date.today() + timedelta(days=700)).isoformat(),
                    horizon_days=30)
        assert d["effective_horizon_days"] == 310 and d["horizon_days"] == 30
        last = _rows(d["id"])[-1]["delivery_date"]
        assert last <= date.today() + timedelta(days=310)
        assert last > date.today() + timedelta(days=300)
