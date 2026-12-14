"""
Planned promotions with a learned uplift.

Real Postgres rows, the real status computation, a real sales file read through
the real dataframe boundary. The uplift the engine learns is pinned against a
KNOWN answer (history where promotions triple sales and leave a 20% dip).
"""
import io
import random
from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute, query, query_one
from backend.inventory import promotion_service as svc
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session

# The quantities below are worked by hand over the lead time alone with no
# cushion (`10/day x 20 days - 50 on hand`): the subject here is the uplift,
# not the order cadence (assumed weekly since 2026-12-07) nor the assumed
# lead-time spread (0.2 x L since 2026-12-13), which have their own tests in
# test_supplier_review_period.py and test_inventory_position_signal.py.
pytestmark = pytest.mark.usefixtures("no_review_period", "no_lead_time_spread")

H0 = date(2025, 1, 1)
PROMO_WINDOWS = [(60, 5), (140, 5), (220, 5), (300, 5)]   # (offset, days)


def _sku() -> str:
    return f"SKU-{uuid4().hex[:8].upper()}"


def _history_csv(skus, windows, uplift=3.0, dip=0.8, days=400, flag_col=True, seed=3):
    """sku,date,units[,promo]: base 100/day, `uplift` inside the windows, `dip`
    for as many days right after, 3% noise."""
    rnd = random.Random(seed)
    mult = [1.0] * days
    flag = [0] * days
    for off, n in windows:
        for k in range(n):
            mult[off + k], flag[off + k] = uplift, 1
        for k in range(n, 2 * n):
            mult[off + k] = dip
    head = "sku,date,units" + (",promo" if flag_col else "")
    lines = [head]
    for s in skus:
        for i in range(days):
            u = round(100 * mult[i] * (1 + rnd.gauss(0, 0.03)), 3)
            lines.append(f"{s},{(H0 + timedelta(days=i)).isoformat()},{u}"
                         + (f",{flag[i]}" if flag_col else ""))
    return "\n".join(lines).encode()


def _planning_session(client, headers, tenant_id, csv: bytes, with_promo_col=True) -> str:
    ds = client.post("/api/v1/datasets",
                     files={"file": (f"hist-{uuid4().hex[:6]}.csv", csv, "text/csv")},
                     headers=headers)
    assert ds.status_code == 201, ds.text
    sid = create_session(tenant_id, "usr_test", f"promo-{uuid4().hex[:6]}")["id"]
    execute("UPDATE sessions SET dataset_id = %s, status = 'COMPLETED', "
            "granularity = 'daily', updated_at = NOW() + interval '1 hour' WHERE id = %s",
            (ds.json()["data"]["id"], sid))
    mapping = {"sku": "sku", "date": "date", "demand": "units"}
    if with_promo_col:
        mapping["promo"] = "promo"
    session_store.set_field(tenant_id, sid, "columns_cfg",
                            {"schema_version": "canonical_v1", "canonical_mapping": mapping})
    return sid


def _stock(tenant_id, sid, sku, *, category="Drinks", per_day=10.0, lead=20, stock=50.0):
    inv_svc.upsert_stock(tenant_id, sku, {
        "current_stock": stock, "lead_time_days": lead, "moq": 1.0, "category": category})
    pts = [{"date": (date.today() + timedelta(days=i)).isoformat(), "value": per_day}
           for i in range(40)]
    session_store.set_forecasts(tenant_id, sid, {
        **(session_store.get_forecasts(tenant_id, sid) or {}),
        sku: {"lightgbm": {"forecast": pts}}})


def _row(tenant_id, sid, sku) -> dict:
    return {i["sku"]: i for i in inv_svc.get_inventory_status(tenant_id, sid)}[sku]


def _body(skus, start, end, **kw):
    return {"name": "Weekend sale", "start_date": start.isoformat(), "end_date": end.isoformat(),
            "mechanic": "discount_pct", "discount_pct": 20, "scope_type": "sku",
            "scope_values": list(skus), **kw}


@pytest.fixture(autouse=True)
def _skus_exist_for_these_tests(monkeypatch):
    """These tests plan promotions on bare SKU codes; the real "unknown SKU" check
    is exercised in test_polish_core.py."""
    monkeypatch.setattr(svc, "_unknown_skus", lambda tenant_id, skus: [])


@pytest.fixture
def tid(registered_user):
    return registered_user["tenant"]["id"]


# ── Learning from the company's own history ─────────────────────────────────

class TestLearning:
    def test_flagged_history_learns_about_triple_and_reaches_the_recommendation(
            self, client, auth_headers, analyst_headers, tid):
        a, b = _sku(), _sku()
        sid = _planning_session(client, auth_headers, tid, _history_csv([a, b], PROMO_WINDOWS))
        _stock(tid, sid, a)
        _stock(tid, sid, b)
        before = _row(tid, sid, a)
        assert before["recommended_qty"] == 150.0

        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([a], today, today + timedelta(days=30)))
        assert r.status_code == 201, r.text
        pid = r.json()["data"]["id"]

        snap = query_one("SELECT uplift_snapshot FROM promotions WHERE id = %s", (pid,))["uplift_snapshot"]
        assert snap["status"] == "learned" and snap["history_source"] == "flags"
        entry = snap["skus"][a]
        assert entry["n_promotions"] == 4
        assert abs(entry["uplift"] - 3.0) < 0.25, entry
        assert entry["low"] < entry["uplift"] < entry["high"]
        assert abs(entry["dip_factor"] - 0.8) < 0.1

        after = _row(tid, sid, a)
        applied = [e for e in after["calc_explanation"]["events_applied"] if e.get("kind") == "promotion"]
        assert len(applied) == 1
        assert applied[0]["promotion_id"] == pid and applied[0]["uplift_source"] == "learned"
        assert applied[0]["n_promotions"] == 4
        # Window fully covered: demand_lt = 10 * uplift * 20 - 50.
        assert after["recommended_qty"] == pytest.approx(10 * entry["uplift"] * 20 - 50, abs=1.0)  # rounded up to whole units
        assert after["recommended_qty"] > before["recommended_qty"] * 2.5
        # A SKU outside the scope does not move.
        assert _row(tid, sid, b)["recommended_qty"] == 150.0

    def test_past_planned_promotions_teach_a_file_with_no_promo_columns(
            self, client, auth_headers, analyst_headers, tid):
        a = _sku()
        sid = _planning_session(client, auth_headers, tid,
                                _history_csv([a], PROMO_WINDOWS, flag_col=False),
                                with_promo_col=False)
        _stock(tid, sid, a)
        for off, n in PROMO_WINDOWS:           # the company planned them back then
            s = H0 + timedelta(days=off)
            r = client.post("/api/v1/promotions", headers=analyst_headers,
                            json=_body([a], s, s + timedelta(days=n - 1)))
            assert r.status_code == 201
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([a], today, today + timedelta(days=10)))
        snap = r.json()["data"]["uplift_snapshot"]
        assert snap["history_source"] == "planned"
        assert abs(snap["skus"][a]["uplift"] - 3.0) < 0.3, snap["skus"][a]
        assert snap["skus"][a]["n_promotions"] == 4

    def test_a_thin_sku_is_pulled_toward_its_category(
            self, client, auth_headers, analyst_headers, tid):
        rich = [_sku() for _ in range(3)]
        thin = _sku()
        rows = [_history_csv(rich, PROMO_WINDOWS, uplift=2.0).decode()]
        rows.append("\n".join(_history_csv([thin], [(100, 5)], uplift=4.0, seed=8)
                              .decode().splitlines()[1:]))
        sid = _planning_session(client, auth_headers, tid, "\n".join(rows).encode())
        for s in rich + [thin]:
            _stock(tid, sid, s)
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([thin], today, today + timedelta(days=5)))
        e = r.json()["data"]["uplift_snapshot"]["skus"][thin]
        assert e["source"] == "shrunk" and e["n_promotions"] == 1
        assert 2.0 < e["uplift"] < 4.0 and abs(e["raw_uplift"] - 4.0) < 0.4

    def test_category_scope_covers_every_sku_of_the_category(
            self, client, auth_headers, analyst_headers, tid):
        a, b = _sku(), _sku()
        sid = _planning_session(client, auth_headers, tid, _history_csv([a, b], PROMO_WINDOWS))
        _stock(tid, sid, a, category="Drinks")
        _stock(tid, sid, b, category="drinks")
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers, json={
            **_body(["DRINKS"], today, today + timedelta(days=30)), "scope_type": "category"})
        assert r.status_code == 201
        for s in (a, b):
            ev = [e for e in _row(tid, sid, s)["calc_explanation"]["events_applied"]
                  if e.get("kind") == "promotion"]
            assert ev and abs(ev[0]["multiplier"] - 3.0) < 0.3

    def test_post_promotion_dip_lowers_the_order_for_the_days_after(
            self, client, auth_headers, analyst_headers, tid):
        a = _sku()
        sid = _planning_session(client, auth_headers, tid, _history_csv([a], PROMO_WINDOWS))
        _stock(tid, sid, a)
        before = _row(tid, sid, a)["recommended_qty"]
        today = date.today()
        # Ran for 5 days and ended yesterday: its dip covers the next 5 days.
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([a], today - timedelta(days=5), today - timedelta(days=1)))
        assert r.status_code == 201
        row = _row(tid, sid, a)
        dips = [e for e in row["calc_explanation"]["events_applied"] if e.get("kind") == "promotion_dip"]
        assert len(dips) == 1 and dips[0]["multiplier"] < 1.0
        assert dips[0]["overlap_days"] == 5
        assert row["recommended_qty"] < before


# ── No history: the typed multiplier, said as typed ─────────────────────────

class TestTypedFallback:
    def test_without_a_session_the_typed_multiplier_is_used_and_labelled(
            self, client, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        sid = create_session(tenant, "usr_test", "typed")["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        a = _sku()
        _stock(tenant, sid, a)
        today = date.today()
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([a], today, today + timedelta(days=30), typed_multiplier=1.5))
        assert r.status_code == 201, r.text
        snap = r.json()["data"]["uplift_snapshot"]
        assert snap["status"] == "no_history" and snap["reason"] == "columns_missing"
        row = _row(tenant, sid, a)
        applied = [e for e in row["calc_explanation"]["events_applied"] if e.get("kind") == "promotion"][0]
        assert applied["uplift_source"] == "typed" and applied["multiplier"] == 1.5
        assert row["recommended_qty"] == pytest.approx(10 * 1.5 * 20 - 50)

    def test_a_promotion_with_no_uplift_typed_changes_nothing(
            self, client, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        sid = create_session(tenant, "usr_test", "typed1")["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        a = _sku()
        _stock(tenant, sid, a)
        before = _row(tenant, sid, a)["recommended_qty"]
        today = date.today()
        client.post("/api/v1/promotions", headers=analyst_headers,
                    json=_body([a], today, today + timedelta(days=30)))
        assert _row(tenant, sid, a)["recommended_qty"] == before


# ── Nothing changes for a company that does not use it ──────────────────────

class TestInvisibleWithoutPromotions:
    def test_status_rows_are_identical_with_and_without_the_promotion_path(
            self, monkeypatch, test_tenant):
        tenant = test_tenant["id"]
        sid = create_session(tenant, "usr_test", "inv")["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        skus = [_sku() for _ in range(3)]
        for s in skus:
            _stock(tenant, sid, s)
        today = date.today()
        inv_svc.create_event(tenant, {"name": "Semana Santa", "start_date": today,
                                      "end_date": today + timedelta(days=30), "multiplier": 2.0})
        with_path = inv_svc.get_inventory_status(tenant, sid)
        monkeypatch.setattr(svc, "event_shaped", lambda *_a, **_k: [])
        without_path = inv_svc.get_inventory_status(tenant, sid)
        strip = lambda rows: [{k: v for k, v in r.items() if k != "calc_explanation"} for r in rows]  # noqa: E731
        assert strip(with_path) == strip(without_path)
        assert [r["calc_explanation"]["events_applied"] for r in with_path] == \
               [r["calc_explanation"]["events_applied"] for r in without_path]
        # The calendar event's entry gained no new keys.
        assert all("kind" not in e for r in with_path for e in r["calc_explanation"]["events_applied"])
        assert query_one("SELECT COUNT(*) AS n FROM promotions WHERE tenant_id = %s", (tenant,))["n"] == 0

    def test_deleting_the_promotion_restores_the_old_number_exactly(
            self, client, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        sid = create_session(tenant, "usr_test", "restore")["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        a = _sku()
        _stock(tenant, sid, a)
        before = _row(tenant, sid, a)
        today = date.today()
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([a], today, today + timedelta(days=30), typed_multiplier=2.0)
                          ).json()["data"]["id"]
        assert _row(tenant, sid, a)["recommended_qty"] != before["recommended_qty"]
        assert client.delete(f"/api/v1/promotions/{pid}", headers=analyst_headers).status_code == 204
        assert _row(tenant, sid, a) == before

    def test_an_inactive_promotion_does_not_move_the_recommendation(
            self, client, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        sid = create_session(tenant, "usr_test", "inactive")["id"]
        execute("UPDATE sessions SET status = 'COMPLETED' WHERE id = %s", (sid,))
        a = _sku()
        _stock(tenant, sid, a)
        before = _row(tenant, sid, a)["recommended_qty"]
        today = date.today()
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([a], today, today + timedelta(days=30), typed_multiplier=2.0)
                          ).json()["data"]["id"]
        r = client.patch(f"/api/v1/promotions/{pid}", json={"active": False}, headers=analyst_headers)
        assert r.status_code == 200 and r.json()["data"]["active"] is False
        assert _row(tenant, sid, a)["recommended_qty"] == before


# ── Planned vs actual, after the dates ──────────────────────────────────────

class TestEvaluation:
    def _past_promo(self, client, headers, tid, analyst_headers, typed=1.5):
        a = _sku()
        start = H0 + timedelta(days=200)
        sid = _planning_session(client, headers, tid,
                                _history_csv([a], [(200, 6)], uplift=2.0, flag_col=False),
                                with_promo_col=False)
        _stock(tid, sid, a)
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body([a], start, start + timedelta(days=5), typed_multiplier=typed))
        assert r.status_code == 201, r.text
        return a, r.json()["data"]["id"]

    def test_evaluate_stores_planned_against_actual(
            self, client, auth_headers, analyst_headers, tid):
        a, pid = self._past_promo(client, auth_headers, tid, analyst_headers)
        r = client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = query_one("SELECT outcome, evaluated_at FROM promotions WHERE id = %s", (pid,))
        assert row["evaluated_at"] is not None
        out = row["outcome"]
        assert out["status"] == "measured"
        assert out["overall"]["planned_uplift"] == 1.5
        assert abs(out["overall"]["actual_uplift"] - 2.0) < 0.2
        assert out["overall"]["error_pct"] < -15       # planned 1.5, got ~2.0
        assert out["skus"][0]["sku"] == a and out["skus"][0]["planned_source"] == "typed"

    def test_a_measured_promotion_is_history(self, client, auth_headers, analyst_headers, tid):
        _a, pid = self._past_promo(client, auth_headers, tid, analyst_headers)
        client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        assert client.patch(f"/api/v1/promotions/{pid}", json={"name": "x"},
                            headers=analyst_headers).status_code == 409
        assert client.delete(f"/api/v1/promotions/{pid}", headers=analyst_headers).status_code == 409
        assert query_one("SELECT name FROM promotions WHERE id = %s", (pid,))["name"] == "Weekend sale"

    def test_cannot_measure_before_the_last_day(self, client, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        today = date.today()
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([_sku()], today, today + timedelta(days=3))).json()["data"]["id"]
        r = client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        assert r.status_code == 409 and r.json()["error_code"] == "promotion_not_finished"
        assert query_one("SELECT evaluated_at FROM promotions WHERE id = %s", (pid,))["evaluated_at"] is None

    def test_no_data_for_the_window_is_stated_not_invented(
            self, client, analyst_headers, test_tenant):
        a = _sku()
        past = date.today() - timedelta(days=30)
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([a], past, past + timedelta(days=3))).json()["data"]["id"]
        client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        out = query_one("SELECT outcome FROM promotions WHERE id = %s", (pid,))["outcome"]
        assert out["status"] == "insufficient_data" and out["overall"] is None and out["reason"]

    def test_evaluate_due_measures_only_finished_ones(
            self, client, auth_headers, analyst_headers, tid):
        _a, pid = self._past_promo(client, auth_headers, tid, analyst_headers)
        today = date.today()
        fut = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([_sku()], today, today + timedelta(days=3))).json()["data"]["id"]
        r = client.post("/api/v1/promotions/evaluate-due", headers=analyst_headers)
        assert r.status_code == 200
        assert query_one("SELECT evaluated_at FROM promotions WHERE id = %s", (pid,))["evaluated_at"]
        assert query_one("SELECT evaluated_at FROM promotions WHERE id = %s", (fut,))["evaluated_at"] is None


# ── Permissions, tenants, validation ────────────────────────────────────────

class TestApi:
    def test_viewer_cannot_plan_a_promotion_analyst_can(
            self, client, viewer_headers, analyst_headers, test_tenant):
        tenant = test_tenant["id"]
        today = date.today()
        body = _body([_sku()], today, today + timedelta(days=3))
        r = client.post("/api/v1/promotions", json=body, headers=viewer_headers)
        assert r.status_code == 403
        assert query_one("SELECT COUNT(*) AS n FROM promotions WHERE tenant_id = %s", (tenant,))["n"] == 0
        r = client.post("/api/v1/promotions", json=body, headers=analyst_headers)
        assert r.status_code == 201
        row = query_one("SELECT * FROM promotions WHERE tenant_id = %s", (tenant,))
        assert row["name"] == "Weekend sale" and row["created_by"]

    def test_viewer_can_read_but_not_change_or_measure_or_delete(
            self, client, viewer_headers, analyst_headers, test_tenant):
        today = date.today()
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([_sku()], today, today + timedelta(days=3))).json()["data"]["id"]
        assert client.get("/api/v1/promotions", headers=viewer_headers).status_code == 200
        assert client.get(f"/api/v1/promotions/{pid}", headers=viewer_headers).status_code == 200
        for method, url, kw in (("patch", f"/api/v1/promotions/{pid}", {"json": {"name": "z"}}),
                                ("delete", f"/api/v1/promotions/{pid}", {}),
                                ("post", f"/api/v1/promotions/{pid}/evaluate", {}),
                                ("post", f"/api/v1/promotions/{pid}/refresh-uplift", {}),
                                ("post", "/api/v1/promotions/evaluate-due", {})):
            assert getattr(client, method)(url, headers=viewer_headers, **kw).status_code == 403
        row = query_one("SELECT name, evaluated_at FROM promotions WHERE id = %s", (pid,))
        assert row["name"] == "Weekend sale" and row["evaluated_at"] is None

    def test_another_tenant_cannot_see_or_touch_it(
            self, client, analyst_headers, make_tenant_user_headers, test_tenant):
        today = date.today()
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([_sku()], today, today + timedelta(days=3))).json()["data"]["id"]
        other = make_tenant_user_headers(role="admin")
        assert client.get("/api/v1/promotions", headers=other).json()["data"]["items"] == []
        for method, url, kw in (("get", f"/api/v1/promotions/{pid}", {}),
                                ("patch", f"/api/v1/promotions/{pid}", {"json": {"name": "z"}}),
                                ("delete", f"/api/v1/promotions/{pid}", {}),
                                ("post", f"/api/v1/promotions/{pid}/evaluate", {}),
                                ("post", f"/api/v1/promotions/{pid}/refresh-uplift", {})):
            r = getattr(client, method)(url, headers=other, **kw)
            assert r.status_code == 404 and r.json()["error_code"] == "promotion_not_found"
        assert query_one("SELECT name FROM promotions WHERE id = %s", (pid,))["name"] == "Weekend sale"

    @pytest.mark.parametrize("patch, code", [
        ({"end_date": "2020-01-01"}, "promotion_end_before_start"),
        ({"mechanic": "discount_pct", "discount_pct": None}, "promotion_discount_required"),
        ({"mechanic": "price", "promo_price": None}, "promotion_price_required"),
        ({"mechanic": "buy_3_get_1"}, "promotion_mechanic_invalid"),
        ({"scope_values": ["  "]}, "promotion_scope_empty"),
        ({"scope_type": "brand"}, "promotion_scope_invalid"),
        ({"warehouse": "Atlantis"}, "warehouse_not_found"),
    ])
    def test_refusals_carry_a_code_and_write_nothing(
            self, client, analyst_headers, test_tenant, patch, code):
        today = date.today()
        body = {**_body([_sku()], today, today + timedelta(days=3)), **patch}
        r = client.post("/api/v1/promotions", json=body, headers=analyst_headers)
        assert r.status_code in (404, 422), r.text
        assert r.json()["error_code"] == code
        assert query_one("SELECT COUNT(*) AS n FROM promotions WHERE tenant_id = %s",
                         (test_tenant["id"],))["n"] == 0

    def test_a_promotion_for_one_warehouse_never_moves_the_company_view(self):
        promo = {"id": "p", "scope_type": "sku", "scope_values": ["X"], "warehouse": "Norte",
                 "typed_multiplier": 2.0, "uplift_snapshot": None}
        ev = {"_promotion": promo}
        assert svc.resolve_for_item(ev, {"sku": "X", "category": None}) is None
        assert svc.resolve_for_item(ev, {"sku": "X", "warehouse": "Sur"}) is None
        mult, _src, extra = svc.resolve_for_item(ev, {"sku": "X", "warehouse": " norte "})
        assert mult == 2.0 and extra["uplift_source"] == "typed"

    def test_tenant_erasure_lists_promotions(self):
        from backend.tenants import data_export
        src = open(data_export.__file__, encoding="utf-8").read()
        assert src.count('"promotions"') >= 2
