"""Planning endpoints refuse a back-test or an archived session passed by id.

The resolvers never pick one and the screens filter them out of every picker,
but an endpoint that takes an explicit `session_id` planned on whatever it was
handed: a deep link, an API key or the assistant could read the semaforo of a
forecast trained on deliberately truncated history, or log a purchase order
against a run retired from the library (CLAUDE.md: back-test and archived
sessions never drive planning). Each one now answers 409
`planning_session_not_usable` with `reason` = backtest | archived.

The what-if replay (`what_if_service`) reads back-test forecasts on purpose and
is not covered here.
"""

from datetime import date, timedelta
from uuid import uuid4

import pytest

from backend.db import session_store
from backend.db.connection import execute, query_one
from backend.inventory import service as inv_svc
from backend.sessions.service import create_session

CODE = "planning_session_not_usable"


def _session(tid, *, backtest=False, archived=False):
    """A COMPLETED daily session with a forecast for one stocked SKU that needs
    ordering (stock 1, demand 5 a day)."""
    sid = create_session(tid, "usr_test", f"pl-{uuid4().hex[:6]}")["id"]
    session_store.set_forecasts(tid, sid, {"SKU-PL": {"lightgbm": {"forecast": [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 5.0}
        for i in range(14)]}}})
    execute(
        "UPDATE sessions SET status = 'COMPLETED', granularity = 'daily', family_id = id, "
        "is_backtest = %s, archived_at = CASE WHEN %s THEN NOW() END WHERE id = %s",
        (backtest, archived, sid))
    inv_svc.upsert_stock(tid, "SKU-PL", {"current_stock": 1, "lead_time_days": 7,
                                          "unit_cost": 10, "warehouse": "principal"})
    return sid


def _po_count(tid):
    return query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                     (tid,))["n"]


# (method, path, json body) — `{sid}` is replaced by the session under test.
_READS = [
    ("GET", "/api/v1/inventory/status?session_id={sid}", None),
    ("GET", "/api/v1/inventory/dashboard-summary?session_id={sid}", None),
    ("GET", "/api/v1/inventory/morning-briefing?session_id={sid}", None),
    ("GET", "/api/v1/inventory/forecast-money?session_id={sid}", None),
    ("GET", "/api/v1/inventory/status/export-po?session_id={sid}", None),
    ("GET", "/api/v1/inventory/setup-gaps?session_id={sid}", None),
    ("GET", "/api/v1/inventory/production-requirements?session_id={sid}", None),
    ("GET", "/api/v1/inventory/report/pdf?session_id={sid}", None),
    ("GET", "/api/v1/inventory/purchase-plan?session_id={sid}", None),
    ("GET", "/api/v1/inventory/optimize?session_id={sid}", None),
    ("POST", "/api/v1/inventory/price-breaks/evaluate?session_id={sid}", None),
    ("POST", "/api/v1/inventory/cash-calendar/fit?session_id={sid}", None),
    ("POST", "/api/v1/inventory/events/simulate",
     {"session_id": "{sid}", "start_date": date.today().isoformat(),
      "end_date": (date.today() + timedelta(days=7)).isoformat(), "multiplier": 1.5}),
    ("POST", "/api/v1/inventory/budget/plan", {"session_id": "{sid}"}),
    ("POST", "/api/v1/inventory/signal-thresholds/preview", {"session_id": "{sid}"}),
    ("GET", "/api/v1/inventory/service-level-classes?session_id={sid}", None),
    ("POST", "/api/v1/ai/narrative/morning", {"session_id": "{sid}"}),
    ("POST", "/api/v1/ai/narrative/inventory", {"session_id": "{sid}"}),
]


def _call(client, headers, method, path, body, sid):
    url = path.replace("{sid}", sid)
    payload = None
    if body is not None:
        payload = {k: (v.replace("{sid}", sid) if isinstance(v, str) else v)
                   for k, v in body.items()}
    return client.request(method, url, json=payload, headers=headers)


class TestReadsRefuseAnExcludedSession:
    @pytest.mark.parametrize("kind", ["backtest", "archived"])
    @pytest.mark.parametrize("method,path,body", _READS,
                             ids=[f"{m} {p.split('?')[0]}" for m, p, _ in _READS])
    def test_refused_with_the_reason(self, client, auth_headers, test_tenant,
                                     kind, method, path, body):
        sid = _session(test_tenant["id"], backtest=kind == "backtest",
                       archived=kind == "archived")
        r = _call(client, auth_headers, method, path, body, sid)
        assert r.status_code == 409, f"{method} {path}: {r.status_code} {r.text[:300]}"
        assert r.json()["error_code"] == CODE
        assert r.json()["error_params"] == {"reason": kind}

    def test_the_status_of_a_normal_session_is_still_served(
            self, client, auth_headers, test_tenant):
        sid = _session(test_tenant["id"])
        r = client.get(f"/api/v1/inventory/status?session_id={sid}", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert [i["sku"] for i in r.json()["data"]["items"]] == ["SKU-PL"]

    def test_the_po_export_of_a_normal_session_is_still_served(
            self, client, auth_headers, test_tenant):
        sid = _session(test_tenant["id"])
        r = client.get(f"/api/v1/inventory/status/export-po?session_id={sid}",
                       headers=auth_headers)
        assert r.status_code == 200, r.text
        assert "SKU-PL" in r.text

    def test_the_bi_semaforo_feed_refuses_a_backtest(self, test_tenant):
        from backend.auth.guards import CurrentUser
        from backend.bi_datasets import service as bi_svc
        from backend.errors import AppError
        sid = _session(test_tenant["id"], backtest=True)
        user = CurrentUser("usr_test", test_tenant["id"], "admin")
        with pytest.raises(AppError) as exc:
            bi_svc.inventory_status(user, {"session_id": sid}, 1, 10)
        assert exc.value.code == CODE

    def test_the_status_without_a_session_still_resolves_the_active_one(
            self, client, auth_headers, test_tenant):
        _session(test_tenant["id"])
        r = client.get("/api/v1/inventory/status", headers=auth_headers)
        assert r.status_code == 200, r.text
        assert [i["sku"] for i in r.json()["data"]["items"]] == ["SKU-PL"]


class TestLoggingAPurchaseOrder:
    """`POST /inventory/log-po` writes an order: the permission pair plus the
    refusal, each asserted on the table."""

    def test_viewer_is_denied_and_no_order_is_written(
            self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        r = client.post(f"/api/v1/inventory/log-po?session_id={sid}", headers=viewer_headers)
        assert r.status_code == 403, r.text
        assert _po_count(tid) == 0

    def test_analyst_logs_an_order_on_a_normal_session(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        r = client.post(f"/api/v1/inventory/log-po?session_id={sid}", headers=analyst_headers)
        assert r.status_code == 201, r.text
        row = query_one("SELECT session_id FROM inventory_po_log WHERE tenant_id = %s", (tid,))
        assert row == {"session_id": sid}

    @pytest.mark.parametrize("kind", ["backtest", "archived"])
    def test_an_order_on_an_excluded_session_is_refused_and_nothing_is_written(
            self, client, analyst_headers, test_tenant, kind):
        tid = test_tenant["id"]
        sid = _session(tid, backtest=kind == "backtest", archived=kind == "archived")
        r = client.post(f"/api/v1/inventory/log-po?session_id={sid}", headers=analyst_headers,
                        json={"items": [{"sku": "SKU-PL", "recommended_qty": 30,
                                         "final_qty": 30, "status": "approved"}]})
        assert r.status_code == 409, r.text
        assert r.json()["error_code"] == CODE
        assert r.json()["error_params"] == {"reason": kind}
        assert _po_count(tid) == 0


class TestApplyingAServiceLevelClass:
    """`POST /inventory/service-level-classes/apply` writes service levels."""

    def _levels(self, tid):
        return query_one("SELECT service_level FROM inventory_stock "
                         "WHERE tenant_id = %s AND sku = 'SKU-PL'", (tid,))

    def test_viewer_is_denied_and_nothing_changes(self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        before = self._levels(tid)
        r = client.post("/api/v1/inventory/service-level-classes/apply",
                        json={"abc": "A", "session_id": sid}, headers=viewer_headers)
        assert r.status_code == 403, r.text
        assert self._levels(tid) == before

    def test_analyst_on_a_backtest_is_refused_and_nothing_changes(
            self, client, analyst_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid, backtest=True)
        before = self._levels(tid)
        r = client.post("/api/v1/inventory/service-level-classes/apply",
                        json={"abc": "A", "session_id": sid}, headers=analyst_headers)
        assert r.status_code == 409, r.text
        assert r.json()["error_code"] == CODE
        assert self._levels(tid) == before

    def test_analyst_on_a_normal_session_is_served(self, client, analyst_headers, test_tenant):
        sid = _session(test_tenant["id"])
        r = client.post("/api/v1/inventory/service-level-classes/apply",
                        json={"abc": "A", "session_id": sid}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["abc"] == "A"
