"""B1-00: one planning clock for the whole status computation, Python and SQL.

The semaforo read the date from `date.today()`, `datetime.now(utc)` AND the
database's `CURRENT_DATE` / `NOW()`; a test froze only the Python half. Every
read now goes through `backend.planning.clock`, and the queries that compared
against the database clock take the date as a parameter. The status path's
calendar day is the TENANT's (`tenant_today`): the one clock the semaforo, the
optimizer and the snapshot all agree on.

Fixture dates are derived from `date.today()` (never fixed calendar dates), so a
"frozen vs real" comparison cannot drift as the real calendar moves on.
"""
import ast
import re
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from backend.db.connection import execute, query
from backend.inventory import lot_service, supplier_service as sup_svc
from backend.inventory import service as inv_svc
from backend.planning import clock

FROZEN = date.today() + timedelta(days=400)
UTC_MINUS_6 = ZoneInfo("America/Costa_Rica")


def _po(tenant_id: str, supplier: str, sent_on: date) -> None:
    po_id = f"po_{uuid4().hex[:10]}"
    sent = datetime(sent_on.year, sent_on.month, sent_on.day, 12, tzinfo=timezone.utc)
    execute("INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, sent_at) "
            "VALUES (%s, %s, 'sess_x', %s, %s)", (po_id, tenant_id, sent, sent))
    execute("INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, supplier, final_qty, status) "
            "VALUES (%s, %s, 'SKU-1', %s, 10, 'approved')", (po_id, tenant_id, supplier))


def _local_evening(monkeypatch, tenant_day: date) -> None:
    """The planning instant is 23:30 on `tenant_day` in a UTC-6 tenant: the UTC
    calendar date is already the NEXT day, the tenant's is not."""
    instant = datetime.combine(tenant_day + timedelta(days=1), time(5, 30), tzinfo=timezone.utc)
    monkeypatch.setattr(clock, "now", lambda: instant)
    monkeypatch.setattr(inv_svc, "_tenant_zone", lambda _tid: UTC_MINUS_6)


def test_frozen_clock_moves_python_and_sql(test_tenant):
    tid = test_tenant["id"]
    sku = f"CLK-{uuid4().hex[:6]}"

    # A lot expiring 3 days after the frozen day, with stock on the shelf to hold it.
    inv_svc.upsert_stock(tid, sku, {"current_stock": 50.0, "lead_time_days": 7, "moq": 1.0})
    lot_service.create_lot(tid, sku, "principal", "L1", (FROZEN + timedelta(days=3)).isoformat(), 20, None)
    # An event starting the day after the frozen day.
    event = inv_svc.create_event(tid, {"name": "clock event",
                                       "start_date": (FROZEN + timedelta(days=1)).isoformat(),
                                       "end_date": (FROZEN + timedelta(days=8)).isoformat()})
    # Supplier A ordered 30/20/10 days before the frozen day (inside its 180-day lookback);
    # supplier B 250/240/230 days before: outside the frozen lookback but inside the REAL
    # clock's (the real today is ~400 days earlier), so only the planning clock excludes it.
    a, b = f"Prov-A-{uuid4().hex[:6]}", f"Prov-B-{uuid4().hex[:6]}"
    for ago in (30, 20, 10):
        _po(tid, a, FROZEN - timedelta(days=ago))
    for ago in (250, 240, 230):
        _po(tid, b, FROZEN - timedelta(days=ago))

    with clock.frozen(FROZEN):
        summary = lot_service.alert_expiring_lots(tid)
        upcoming = [e["id"] for e in inv_svc.get_upcoming_events(tid, days_ahead=5)]
        learned = sup_svc.get_learned_review_period_map(tid)

    assert summary["tenants"] == 1 and summary["alerted"] == 1
    logged = query("SELECT context FROM activity_logs WHERE tenant_id = %s AND action = %s",
                   (tid, lot_service.ALERT_ACTION))
    assert [r["context"]["days_left"] for r in logged] == [3]
    assert upcoming == [event["id"]]
    assert learned[a.lower()] == 10.0
    assert b.lower() not in learned

    # The same questions on the real clock: the frozen day is over a year away.
    assert [e["id"] for e in inv_svc.get_upcoming_events(tid, days_ahead=5)] == []
    assert lot_service.alert_expiring_lots(tid)["tenants"] == 0


def test_unfrozen_clock_is_real_today():
    assert clock.today() == date.today()
    assert clock.frozen_as_of() is None
    before = datetime.now(timezone.utc)
    got = clock.now()
    after = datetime.now(timezone.utc)
    assert got.tzinfo is not None and got.utcoffset() == timedelta(0)
    assert before <= got <= after


def test_frozen_clock_is_noon_utc_and_resets():
    with clock.frozen(FROZEN):
        assert clock.today() == FROZEN and clock.frozen_as_of() == FROZEN
        assert clock.now() == datetime.combine(FROZEN, time(12, 0), tzinfo=timezone.utc)
        with clock.frozen(FROZEN + timedelta(days=9)):
            assert clock.today() == FROZEN + timedelta(days=9)
        assert clock.today() == FROZEN
    assert clock.today() == date.today() and clock.frozen_as_of() is None


@pytest.mark.real_tenant_zone
@pytest.mark.parametrize("zone", ["America/Costa_Rica", "Asia/Tokyo"])
def test_tenant_today_follows_the_frozen_clock(test_tenant, monkeypatch, zone):
    tid = test_tenant["id"]
    if zone != "America/Costa_Rica":  # Tokyo is not a stored zone of the product: pin it directly
        monkeypatch.setattr("backend.api.v1.timezone.zoneinfo_of", lambda _t: ZoneInfo(zone))
    with clock.frozen(FROZEN):
        assert inv_svc.tenant_today(tid) == FROZEN
    # An explicit instant still wins (existing callers/tests pass `now`).
    assert inv_svc.tenant_today(tid, now=datetime(2026, 3, 9, 3, 0, tzinfo=timezone.utc)) == (
        date(2026, 3, 8) if zone == "America/Costa_Rica" else date(2026, 3, 9))


# ── snapshot freshness: the planning clock, the tenant's day, the frozen marker ──

def _fresh_meta(snap, **over):
    live_day = inv_svc.tenant_today("ten_x")
    meta = {"tenant_id": "ten_x", "inputs_version": 3, "code_hash": snap.code_hash(),
            "computed_on": live_day, "computed_at": clock.now(), "as_of": clock.frozen_as_of()}
    return {**meta, **over}


def test_snapshot_freshness_reads_the_planning_clock():
    from backend.inventory import status_snapshot as snap
    with clock.frozen(FROZEN):
        meta = _fresh_meta(snap)
        assert snap.is_fresh(meta, 3)
        assert not snap.is_fresh({**meta, "computed_on": FROZEN - timedelta(days=1)}, 3)


def test_snapshot_computed_in_the_future_is_never_fresh():
    from backend.inventory import status_snapshot as snap
    meta = _fresh_meta(snap, computed_at=clock.now() + timedelta(minutes=10))
    assert not snap.is_fresh(meta, 3)


def test_frozen_and_live_snapshots_never_serve_each_other_on_the_same_day():
    """Isolates the `as_of` clause: both metas carry the SAME computed_at (noon UTC on the
    frozen day) and the same computed_on, and the live direction is judged at that very
    instant (`now=`), so version, code, day and age all match; only `as_of` can say no."""
    from backend.inventory import status_snapshot as snap
    noon = datetime.combine(FROZEN, time(12, 0), tzinfo=timezone.utc)
    base = {"tenant_id": "ten_x", "inputs_version": 3, "code_hash": snap.code_hash(),
            "computed_on": FROZEN, "computed_at": noon}
    live = {**base, "as_of": None}                 # computed on the real clock
    frozen_meta = {**base, "as_of": FROZEN}        # computed under frozen(FROZEN)
    # Live run, judged at the same instant: takes its own kind, refuses the frozen one.
    assert snap.is_fresh(live, 3, now=noon)
    assert not snap.is_fresh(frozen_meta, 3, now=noon)
    # Frozen run (now() is that instant): takes its own kind, refuses the live one.
    with clock.frozen(FROZEN):
        assert snap.is_fresh(frozen_meta, 3)
        assert not snap.is_fresh(live, 3)


def test_is_fresh_judges_the_day_of_the_instant_it_is_given():
    """`now=` reaches the tenant-day conversion: 23:30 local in UTC-6 is the NEXT UTC day."""
    from backend.inventory import status_snapshot as snap
    day = FROZEN
    late = datetime.combine(day + timedelta(days=1), time(5, 30), tzinfo=timezone.utc)
    meta = {"tenant_id": "ten_x", "inputs_version": 1, "code_hash": snap.code_hash(),
            "computed_on": day, "computed_at": late, "as_of": None}
    inv_svc_zone = inv_svc._tenant_zone
    try:
        inv_svc._tenant_zone = lambda _t: UTC_MINUS_6
        assert snap.is_fresh(meta, 1, now=late)
        assert not snap.is_fresh({**meta, "computed_on": day + timedelta(days=1)}, 1, now=late)
    finally:
        inv_svc._tenant_zone = inv_svc_zone


def test_snapshot_meta_stores_the_frozen_marker_column():
    cols = {r["column_name"] for r in query(
        "SELECT column_name FROM information_schema.columns "
        "WHERE table_name = 'inventory_status_snapshot_meta'")}
    assert "as_of" in cols


# ── the status path's day is the tenant's (UTC-6 tenant at 23:30 local) ──

def test_status_path_uses_the_tenants_day_at_the_boundary(test_tenant, monkeypatch):
    from backend.inventory import committed_demand_service as cd
    from backend.inventory import status_snapshot as snap
    tid = test_tenant["id"]
    tenant_day = date.today() + timedelta(days=3)
    _local_evening(monkeypatch, tenant_day)
    assert clock.now().date() == tenant_day + timedelta(days=1)   # UTC says tomorrow
    assert inv_svc.tenant_today(tid) == tenant_day                # the tenant says today

    # An event whose last day is the tenant's today is still upcoming.
    event = inv_svc.create_event(tid, {"name": "boundary", "start_date": tenant_day.isoformat(),
                                       "end_date": tenant_day.isoformat()})
    assert [e["id"] for e in inv_svc.get_upcoming_events(tid, days_ahead=1)] == [event["id"]]

    # A snapshot computed "today" (tenant day) is fresh; the UTC day would call it yesterday's.
    assert snap.is_fresh({"tenant_id": tid, "inputs_version": 1, "code_hash": snap.code_hash(),
                          "computed_on": tenant_day, "computed_at": clock.now(), "as_of": None}, 1)

    # An expiry today is 0 days left (not -1), a commitment due today is not overdue.
    sku = f"BND-{uuid4().hex[:6]}"
    inv_svc.upsert_stock(tid, sku, {"current_stock": 30.0, "lead_time_days": 7, "moq": 1.0})
    lot_service.create_lot(tid, sku, "principal", "L1", tenant_day.isoformat(), 10, None)
    assert [i["days_left"] for i in lot_service.get_expiry_risk(tid, [])["items"]] == [0]
    cid = cd.create(tid, "usr_test", sku=sku, delivery_date=tenant_day.isoformat(), quantity=5)["id"]
    row = [r for r in cd.list_for_tenant(tid) if r["id"] == cid][0]
    assert row["overdue"] is False


def test_morning_briefing_date_is_the_tenants_day(test_tenant, monkeypatch):
    tenant_day = date.today() + timedelta(days=3)
    _local_evening(monkeypatch, tenant_day)
    out = inv_svc.get_morning_briefing(test_tenant["id"], "sess_none")
    assert out["date"] == tenant_day.isoformat()


def test_optimizer_and_semaforo_read_the_same_day_at_the_boundary(test_tenant, monkeypatch):
    from backend.db import session_store
    from backend.inventory import optimizer_service as opt_svc
    from backend.sessions.service import create_session
    from tests.fixtures.planning_sessions import mark_completed
    tid = test_tenant["id"]
    tenant_day = date.today() + timedelta(days=3)
    sku = f"OPT-{uuid4().hex[:6]}"
    sid = mark_completed(create_session(tid, "usr_test", f"clk-{uuid4().hex[:6]}")["id"])
    inv_svc.upsert_stock(tid, sku, {"current_stock": 100.0, "lead_time_days": 7, "moq": 1.0})
    lot_service.create_lot(tid, sku, "principal", "L1",
                           (tenant_day + timedelta(days=30)).isoformat(), 60, None)
    session_store.set_forecasts(tid, sid, {sku: {"lightgbm": {"forecast": [
        {"date": (date.today() + timedelta(days=i)).isoformat(), "value": 5.0} for i in range(80)]}}})

    seen: dict[str, set] = {"semaforo": set(), "optimizer": set()}
    who = {"now": "semaforo"}
    real = inv_svc.usable_on_hand_for

    def spy(lots, current_stock, daily_demand, unit_cost, today):
        seen[who["now"]].add(today)
        return real(lots, current_stock, daily_demand, unit_cost, today)

    monkeypatch.setattr(inv_svc, "usable_on_hand_for", spy)
    _local_evening(monkeypatch, tenant_day)
    inv_svc.get_inventory_status(tid, sid)
    who["now"] = "optimizer"
    opt_svc.build_optimization_input(tid, sid, horizon_days=14)
    assert seen == {"semaforo": {tenant_day}, "optimizer": {tenant_day}}


def test_marking_an_analogy_superseded_uses_the_planning_clock(test_tenant):
    from backend.inventory import analogy_service
    tid = test_tenant["id"]
    aid = f"an_{uuid4().hex[:8]}"
    execute("INSERT INTO sku_analogies (id, tenant_id, new_sku, reference_skus, created_by) "
            "VALUES (%s, %s, 'NEW-1', '[]'::jsonb, 'usr_test')", (aid, tid))
    with clock.frozen(FROZEN):
        analogy_service.mark_superseded(tid, [aid], "sess_x")
    row = query("SELECT superseded_at FROM sku_analogies WHERE id = %s", (aid,))[0]
    assert row["superseded_at"] == datetime.combine(FROZEN, time(12, 0), tzinfo=timezone.utc)


# ── the guard: no raw clock anywhere on the status path (opt-OUT) ──────────

_SQL_CLOCK = re.compile(
    r"CURRENT_DATE|CURRENT_TIMESTAMP|CURRENT_TIME\b|LOCALTIMESTAMP|LOCALTIME\b|\bnow\s*\(\s*\)"
    r"|clock_timestamp\s*\(|statement_timestamp\s*\(|transaction_timestamp\s*\(", re.I)
_BANNED_CALLS = {"datetime.date.today", "datetime.datetime.now", "datetime.datetime.utcnow",
                 "datetime.datetime.today", "time.time", "time.time_ns"}


def _aliases(tree: ast.AST) -> dict:
    """local name -> what it was imported as, so `import datetime as dt`,
    `from datetime import datetime as X` and `from time import time` are all seen."""
    amap = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                amap[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(n, ast.ImportFrom) and n.module:
            for a in n.names:
                amap[a.asname or a.name] = f"{n.module}.{a.name}"
    return amap


def _dotted(node: ast.AST):
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return list(reversed(parts))
    return None


def raw_clock_hits(path: Path) -> list[tuple[str, int, str]]:
    """(outermost function, line, what) for every raw clock read in a module.
    Docstrings are prose, not SQL, and are skipped."""
    tree = ast.parse(path.read_text(encoding="utf8"))
    amap = _aliases(tree)
    docstrings = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            body = n.body
            if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
                docstrings.add(id(body[0].value))
    hits: list[tuple[str, int, str]] = []

    def visit(node: ast.AST, outer: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and outer == "<module>":
            outer = node.name
        if isinstance(node, ast.Call):
            dotted = _dotted(node.func)
            if dotted:
                full = ".".join([amap.get(dotted[0], dotted[0])] + dotted[1:])
                if full in _BANNED_CALLS:
                    hits.append((outer, node.lineno, full + "()"))
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docstrings:
            found = _SQL_CLOCK.search(node.value)
            if found:
                hits.append((outer, node.lineno, f"SQL {found.group(0)}"))
        for child in ast.iter_child_nodes(node):
            visit(child, outer)

    visit(tree, "<module>")
    return hits


# Modules that hold both status-path reads and writes: EVERY function is scanned; the ones
# below are the only ones allowed a raw clock, each for a stated reason (a write stamps the
# moment the thing really happened; housekeeping runs on rows the real clock stamped).
MIXED = {
    "inventory/service.py": {
        "upsert_stock": "write: updated_at = NOW() stamps the real moment of the edit",
        "generate_inventory_pdf": "report header: the print date of a document, not a number",
    },
    "inventory/supplier_service.py": {},
    "inventory/lot_service.py": {},
    "inventory/status_snapshot.py": {
        "_trim_bump_ledger": "housekeeping on status_input_bumps rows stamped by the real clock (at DEFAULT NOW())",
    },
    "inventory/committed_demand_service.py": {
        "update": "write: updated_at = NOW()",
        "set_status": "write: status_changed_at / updated_at = NOW()",
    },
    "inventory/forecast_adjustment_service.py": {
        "create": "write: supersedes the previous adjustment at the real moment (superseded_at = NOW())",
    },
    "inventory/reception_service.py": {
        "mark_po_sent": "write: sent_at = NOW()",
        "receive_po": "write: received_at defaults to the real moment of the reception",
        "unreceive_po": "write: reverses a reception, stock updated_at = NOW()",
    },
    "inventory/recommendation_log.py": {
        "record_recommendations": "write: updated_at = NOW() on the log row (the filing DAY comes from _as_of)",
    },
    "inventory/analogy_service.py": {
        "revert": "write: reverted_at = NOW()",
    },
    "inventory/stock_defaults_service.py": {
        "set_stock_default": "write: updated_at = NOW()",
    },
    "inventory/warehouse_service.py": {},
    "inventory/promotion_service.py": {
        "learn": "promotion learning job, not read by the status computation (wall-clock run stamp)",
        "sibling_effects": "promotion post-mortem read, not on the status path",
        "evaluate": "promotion post-mortem (measures what already happened), not on the status path",
        "evaluate_due": "promotion post-mortem scheduler, not on the status path",
        "_save_snapshot": "write: updated_at = NOW()",
        "update": "write: updated_at = NOW()",
    },
    "inventory/po_confirmation_service.py": {
        "_now": "supplier-link/token lifecycle runs on the wall clock (expiry of a secret), not a planning number",
        "issue_link": "write: token_issued_at = NOW()",
        "mark_delivered": "write: delivered_at = NOW()",
        "portal_view": "write: last_viewed_at = NOW()",
        "submit": "write: submitted_at = NOW()",
        "reopen": "write: reopened_at = NOW()",
        "revoke": "write: revoked_at = NOW()",
    },
    "inventory/purchase_budget_service.py": {
        "order_lock": "PO-write budget gate on the day the order is written, not read by the status computation",
        "assert_fits_hard_budgets": "PO-write budget gate on the day the order is written, not read by the status computation",
        "revise": "write: superseded_at = NOW()",
    },
    "inventory/signal_thresholds.py": {
        "set_signal_thresholds": "write: updated_at = NOW()",
        "clear_signal_thresholds": "write: updated_at = NOW()",
    },
    "inventory/service_target.py": {
        "set_service_target": "write: updated_at = NOW()",
    },
    "inventory/what_if_service.py": {
        "compute_what_if": "report stamps (computed_at / parameters_as_of) of a what-if, not an input of the status numbers",
    },
}
# Modules with no clock at all, status-path roots included (`build_optimization_input`,
# `evaluate_cart`, `plan`).
CLEAN = ["inventory/lead_time_stats.py", "inventory/shelf_life_math.py",
         "inventory/price_break_service.py", "inventory/purchase_plan_service.py",
         "inventory/optimizer_service.py", "inventory/transfer_lane_service.py"]

# The status roots must exist where the guard says they do (a rename must not silently
# drop one out of the scan) and, in service.py, must not be exempt.
STATUS_ROOTS = {
    "inventory/service.py": ["_compute_inventory_status", "get_inventory_status_by_warehouse",
                             "generate_recommendations", "get_morning_briefing", "build_explanation"],
    "inventory/optimizer_service.py": ["build_optimization_input"],
    "inventory/price_break_service.py": ["evaluate_cart"],
    "inventory/purchase_plan_service.py": ["plan"],
}


def _backend() -> Path:
    return Path(__file__).resolve().parents[1]


def test_no_raw_clock_on_status_path():
    offenders = []
    for rel, exempt in MIXED.items():
        for fn, line, what in raw_clock_hits(_backend() / rel):
            if fn not in exempt:
                offenders.append(f"{rel}:{line} {fn} {what}")
    for rel in CLEAN:
        offenders += [f"{rel}:{line} {fn} {what}" for fn, line, what in raw_clock_hits(_backend() / rel)]
    assert offenders == []


def test_exempt_functions_exist_and_do_use_a_raw_clock():
    """An exemption that no longer applies is a hole in the guard: remove it."""
    stale = []
    for rel, exempt in MIXED.items():
        used = {fn for fn, _line, _what in raw_clock_hits(_backend() / rel)}
        stale += [f"{rel}:{fn}" for fn in exempt if fn not in used]
        assert all(reason.strip() for reason in exempt.values())
    assert stale == []


def test_status_roots_are_scanned_and_never_exempt():
    for rel, roots in STATUS_ROOTS.items():
        tree = ast.parse((_backend() / rel).read_text(encoding="utf8"))
        defined = {n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        assert set(roots) <= defined, (rel, set(roots) - defined)
        assert not set(roots) & set(MIXED.get(rel, {})), rel
        assert rel in MIXED or rel in CLEAN, rel


def test_the_guard_sees_aliased_clocks_and_every_sql_clock(tmp_path):
    src = tmp_path / "m.py"
    src.write_text(
        "import datetime as dt\nimport time as t\n"
        "from datetime import datetime as X, date as D\nfrom time import time as wall\n"
        "def a(): return dt.date.today()\n"
        "def b(): return X.now()\n"
        "def c(): return D.today()\n"
        "def d(): return t.time() + wall()\n"
        "def e(): return dt.datetime.utcnow()\n"
        "def f(): return ('SELECT clock_timestamp()', 'x statement_timestamp()', 'transaction_timestamp()',\n"
        "                 'LOCALTIMESTAMP', 'now()', 'NOW ()', 'CURRENT_DATE')\n"
        "def g():\n    '''prose that mentions NOW() is not SQL'''\n    return 1\n",
        encoding="utf8")
    hits = raw_clock_hits(src)
    by_fn = {}
    for fn, _l, what in hits:
        by_fn.setdefault(fn, []).append(what)
    assert set(by_fn) == {"a", "b", "c", "d", "e", "f"}
    assert len(by_fn["d"]) == 2
    assert sorted(w.replace("SQL ", "").lower() for w in by_fn["f"]) == sorted(
        ["clock_timestamp(", "statement_timestamp(", "transaction_timestamp(", "localtimestamp",
         "now()", "now ()", "current_date"])
