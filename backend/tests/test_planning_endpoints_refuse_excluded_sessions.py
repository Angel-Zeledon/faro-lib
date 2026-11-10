"""Planning endpoints refuse a session id that cannot drive planning.

The resolvers never pick one and the screens filter them out of every picker,
but an endpoint that takes an explicit `session_id` planned on whatever it was
handed: a deep link, an API key or the assistant could read the semaforo of a
forecast trained on deliberately truncated history, log a purchase order
against a run retired from the library (CLAUDE.md: back-test and archived
sessions never drive planning), or plan on a run that has not finished
training, which answered with an empty semaforo, a zero-line order or a
briefing saying there was nothing to buy when nothing had been computed.

Each one now answers:
- 409 `planning_session_not_usable` with `reason` = not_completed | backtest |
  archived, for a session of the tenant that cannot drive planning;
- 404 `session_not_found` for an id that is not a session of the tenant.

And writes nothing: every refusal is checked against the tables the planning
endpoints write to.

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
NOT_FOUND = "session_not_found"

# Every status a session passes through before it may drive planning.
UNFINISHED_STATUSES = ["DRAFT", "DATASET_LOADED", "MODELS_CONFIGURED", "QUEUED",
                       "RUNNING", "FAILED", "CANCELLED"]
KINDS = ["not_completed", "not_found", "backtest", "archived"]


def _session(tid, *, backtest=False, archived=False, status="COMPLETED"):
    """A daily session (COMPLETED unless told otherwise) with a forecast for one
    stocked SKU that needs ordering (stock 1, demand 5 a day). An unfinished one
    carries the same forecast on purpose: what is refused is the status, not
    the absence of data."""
    sid = create_session(tid, "usr_test", f"pl-{uuid4().hex[:6]}")["id"]
    session_store.set_forecasts(tid, sid, {"SKU-PL": {"lightgbm": {"forecast": [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 5.0}
        for i in range(14)]}}})
    execute(
        "UPDATE sessions SET status = %s, granularity = 'daily', family_id = id, "
        "is_backtest = %s, archived_at = CASE WHEN %s THEN NOW() END WHERE id = %s",
        (status, backtest, archived, sid))
    inv_svc.upsert_stock(tid, "SKU-PL", {"current_stock": 1, "lead_time_days": 7,
                                          "unit_cost": 10, "warehouse": "principal"})
    return sid


def _po_count(tid):
    return query_one("SELECT COUNT(*) AS n FROM inventory_po_log WHERE tenant_id = %s",
                     (tid,))["n"]


def _footprint(tid):
    """What a planning endpoint can leave behind: purchase orders, activity rows
    (a test-fire alert records one), stored service levels and scenarios."""
    def n(table):
        return query_one(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = %s",
                         (tid,))["n"]
    levels = query_one(
        "SELECT COALESCE(string_agg(sku || '=' || COALESCE(service_level::text, '-'), ','"
        " ORDER BY sku), '') AS v FROM inventory_stock WHERE tenant_id = %s", (tid,))["v"]
    return {"po": n("inventory_po_log"), "activity": n("activity_logs"),
            "scenarios": n("scenarios"), "service_levels": levels}


def _make(tid, kind):
    """The session id under test for one refusal `kind`."""
    if kind == "not_found":
        return f"sess_{uuid4().hex[:12]}"
    if kind == "not_completed":
        return _session(tid, status="RUNNING")
    return _session(tid, backtest=kind == "backtest", archived=kind == "archived")


def _assert_refused(r, kind, label):
    if kind == "not_found":
        assert r.status_code == 404, f"{label}: {r.status_code} {r.text[:300]}"
        assert r.json()["error_code"] == NOT_FOUND
        return
    assert r.status_code == 409, f"{label}: {r.status_code} {r.text[:300]}"
    assert r.json()["error_code"] == CODE
    assert r.json()["error_params"] == {"reason": kind}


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
    ("POST", "/api/v1/inventory/signal-thresholds/preview",
     {"session_id": "{sid}", "reset": True}),
    ("GET", "/api/v1/inventory/service-level-classes?session_id={sid}", None),
    ("POST", "/api/v1/ai/narrative/morning", {"session_id": "{sid}"}),
    ("POST", "/api/v1/ai/narrative/inventory", {"session_id": "{sid}"}),
]

# Endpoints that write (or send) when they are allowed through.
_WRITES = [
    ("POST", "/api/v1/inventory/log-po?session_id={sid}",
     {"items": [{"sku": "SKU-PL", "recommended_qty": 30, "final_qty": 30,
                 "status": "approved"}]}),
    ("POST", "/api/v1/inventory/service-level-classes/apply",
     {"abc": "A", "session_id": "{sid}"}),
    ("POST", "/api/v1/inventory/alerts/send-now?session_id={sid}", None),
]

_ALL = _READS + _WRITES
_IDS = [f"{m} {p.split('?')[0]}" for m, p, _ in _ALL]


def _call(client, headers, method, path, body, sid):
    url = path.replace("{sid}", sid)
    payload = None
    if body is not None:
        payload = {k: (v.replace("{sid}", sid) if isinstance(v, str) else v)
                   for k, v in body.items()}
    return client.request(method, url, json=payload, headers=headers)


class TestEveryPlanningEndpointRefusesASessionThatCannotPlan:
    @pytest.mark.parametrize("kind", KINDS)
    @pytest.mark.parametrize("method,path,body", _ALL, ids=_IDS)
    def test_refused_with_the_reason_and_nothing_is_written(
            self, client, analyst_headers, test_tenant, kind, method, path, body):
        tid = test_tenant["id"]
        _session(tid)  # an active plan exists: the refusal is not "no plan at all"
        sid = _make(tid, kind)
        before = _footprint(tid)
        r = _call(client, analyst_headers, method, path, body, sid)
        _assert_refused(r, kind, f"{method} {path}")
        assert _footprint(tid) == before

    @pytest.mark.parametrize("method,path,body", _ALL, ids=_IDS)
    def test_a_completed_active_session_is_served_to_an_analyst(
            self, client, analyst_headers, test_tenant, method, path, body):
        """The control: the same call on a COMPLETED, active session goes
        through, so the refusals above are about the session and nothing else."""
        sid = _session(test_tenant["id"])
        r = _call(client, analyst_headers, method, path, body, sid)
        assert r.status_code < 400, f"{method} {path}: {r.status_code} {r.text[:300]}"

    def test_a_viewer_is_denied_the_writes_before_anything_else(
            self, client, viewer_headers, test_tenant):
        tid = test_tenant["id"]
        sid = _session(tid)
        before = _footprint(tid)
        for method, path, body in _WRITES:
            r = _call(client, viewer_headers, method, path, body, sid)
            assert r.status_code == 403, f"{method} {path}: {r.status_code} {r.text[:300]}"
        assert _footprint(tid) == before

    @pytest.mark.parametrize("status", UNFINISHED_STATUSES)
    def test_every_unfinished_status_is_refused(self, client, analyst_headers,
                                                test_tenant, status):
        tid = test_tenant["id"]
        sid = _session(tid, status=status)
        r = client.get(f"/api/v1/inventory/status?session_id={sid}", headers=analyst_headers)
        _assert_refused(r, "not_completed", status)
        r = client.post(f"/api/v1/inventory/log-po?session_id={sid}", headers=analyst_headers)
        _assert_refused(r, "not_completed", status)
        assert _po_count(tid) == 0

    def test_another_tenants_session_is_not_found(self, client, analyst_headers,
                                                  test_tenant, make_tenant_user_headers):
        """A session id of ANOTHER tenant is answered exactly like one that does
        not exist: nothing about it is confirmed, nothing is written."""
        _h, other_tid = make_tenant_user_headers(role="admin", return_tenant_id=True)
        foreign = _session(other_tid)
        tid = test_tenant["id"]
        before = _footprint(tid)
        r = client.post(f"/api/v1/inventory/log-po?session_id={foreign}",
                        headers=analyst_headers)
        _assert_refused(r, "not_found", "foreign log-po")
        assert _footprint(tid) == before
        assert _po_count(other_tid) == 0


class TestReadsOfANormalSession:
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

    @pytest.mark.parametrize("kind", KINDS)
    def test_the_bi_semaforo_feed_refuses_the_session(self, test_tenant, kind):
        from backend.auth.guards import CurrentUser
        from backend.bi_datasets import service as bi_svc
        from backend.errors import AppError
        sid = _make(test_tenant["id"], kind)
        user = CurrentUser("usr_test", test_tenant["id"], "admin")
        with pytest.raises(AppError) as exc:
            bi_svc.inventory_status(user, {"session_id": sid}, 1, 10)
        if kind == "not_found":
            assert (exc.value.code, exc.value.status_code) == (NOT_FOUND, 404)
        elif kind == "not_completed":
            # Every BI dataset shares one session resolver, whose code for an
            # unfinished run predates this rule and is part of the BI contract.
            assert (exc.value.code, exc.value.status_code) == ("session_still_training", 409)
            assert exc.value.params == {"status": "RUNNING"}
        else:
            assert (exc.value.code, exc.value.status_code) == (CODE, 409)
            assert exc.value.params == {"reason": kind}

    def test_the_bi_semaforo_feed_serves_a_completed_session(self, test_tenant):
        from backend.auth.guards import CurrentUser
        from backend.bi_datasets import service as bi_svc
        sid = _session(test_tenant["id"])
        user = CurrentUser("usr_test", test_tenant["id"], "admin")
        bi_svc.inventory_status(user, {"session_id": sid}, 1, 10)  # does not raise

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

    @pytest.mark.parametrize("kind", KINDS)
    def test_an_order_on_an_unusable_session_is_refused_and_nothing_is_written(
            self, client, analyst_headers, test_tenant, kind):
        tid = test_tenant["id"]
        sid = _make(tid, kind)
        r = client.post(f"/api/v1/inventory/log-po?session_id={sid}", headers=analyst_headers,
                        json={"items": [{"sku": "SKU-PL", "recommended_qty": 30,
                                         "final_qty": 30, "status": "approved"}]})
        _assert_refused(r, kind, "log-po")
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

    @pytest.mark.parametrize("kind", KINDS)
    def test_analyst_on_an_unusable_session_is_refused_and_nothing_changes(
            self, client, analyst_headers, test_tenant, kind):
        tid = test_tenant["id"]
        _session(tid)  # the SKU row exists whatever the kind
        sid = _make(tid, kind)
        before = self._levels(tid)
        r = client.post("/api/v1/inventory/service-level-classes/apply",
                        json={"abc": "A", "session_id": sid}, headers=analyst_headers)
        _assert_refused(r, kind, "service-level-classes/apply")
        assert self._levels(tid) == before

    def test_analyst_on_a_normal_session_is_served(self, client, analyst_headers, test_tenant):
        sid = _session(test_tenant["id"])
        r = client.post("/api/v1/inventory/service-level-classes/apply",
                        json={"abc": "A", "session_id": sid}, headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert r.json()["data"]["abc"] == "A"
