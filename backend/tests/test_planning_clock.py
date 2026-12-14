"""B1-00: one planning clock for the whole status computation, Python and SQL.

The semaforo read the date from `date.today()`, `datetime.now(utc)` AND the
database's `CURRENT_DATE` / `NOW()`; a test froze only the Python half. Every
read now goes through `backend.planning.clock`, and the three queries that
compared against the database clock take the date as a parameter.
"""
import ast
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from backend.db.connection import execute, query
from backend.inventory import lot_service, supplier_service as sup_svc
from backend.inventory import service as inv_svc
from backend.planning import clock

FROZEN = date(2027, 3, 1)


def _po(tenant_id: str, supplier: str, sent_on: date) -> None:
    po_id = f"po_{uuid4().hex[:10]}"
    sent = datetime(sent_on.year, sent_on.month, sent_on.day, 12, tzinfo=timezone.utc)
    execute("INSERT INTO inventory_po_log (id, tenant_id, session_id, generated_at, sent_at) "
            "VALUES (%s, %s, 'sess_x', %s, %s)", (po_id, tenant_id, sent, sent))
    execute("INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, supplier, final_qty, status) "
            "VALUES (%s, %s, 'SKU-1', %s, 10, 'approved')", (po_id, tenant_id, supplier))


def test_frozen_clock_moves_python_and_sql(test_tenant):
    tid = test_tenant["id"]
    sku = f"CLK-{uuid4().hex[:6]}"

    # A lot expiring 2027-03-04 and stock on the shelf to hold it.
    inv_svc.upsert_stock(tid, sku, {"current_stock": 50.0, "lead_time_days": 7, "moq": 1.0})
    lot_service.create_lot(tid, sku, "principal", "L1", "2027-03-04", 20, None)
    # An event starting 2027-03-02.
    event = inv_svc.create_event(tid, {"name": "clock event", "start_date": "2027-03-02",
                                       "end_date": "2027-03-09"})
    # Supplier A ordered on 2027-01-31, 02-10, 02-20 (inside the lookback of the frozen day);
    # supplier B on 2026-07-01, 07-11, 07-21: inside the REAL clock's 180 days, outside the frozen one's.
    a, b = f"Prov-A-{uuid4().hex[:6]}", f"Prov-B-{uuid4().hex[:6]}"
    for d in (date(2027, 1, 31), date(2027, 2, 10), date(2027, 2, 20)):
        _po(tid, a, d)
    for d in (date(2026, 7, 1), date(2026, 7, 11), date(2026, 7, 21)):
        _po(tid, b, d)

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

    # The same questions on the real clock (2027-03 is still in the future).
    assert [e["id"] for e in inv_svc.get_upcoming_events(tid, days_ahead=5)] == []
    assert lot_service.alert_expiring_lots(tid)["tenants"] == 0


def test_unfrozen_clock_is_real_today():
    assert clock.today() == date.today()
    before = datetime.now(timezone.utc)
    got = clock.now()
    after = datetime.now(timezone.utc)
    assert got.tzinfo is not None and got.utcoffset() == timedelta(0)
    assert before <= got <= after


def test_frozen_clock_is_noon_utc_and_resets():
    with clock.frozen(FROZEN):
        assert clock.today() == FROZEN
        assert clock.now() == datetime(2027, 3, 1, 12, 0, tzinfo=timezone.utc)
        with clock.frozen(date(2028, 1, 1)):
            assert clock.today() == date(2028, 1, 1)
        assert clock.today() == FROZEN
    assert clock.today() == date.today()


@pytest.mark.real_tenant_zone
@pytest.mark.parametrize("zone", ["America/Costa_Rica", "Asia/Tokyo"])
def test_tenant_today_follows_the_frozen_clock(test_tenant, monkeypatch, zone):
    tid = test_tenant["id"]
    if zone != "America/Costa_Rica":  # Tokyo is not a stored zone of the product: pin it directly
        monkeypatch.setattr("backend.api.v1.timezone.zoneinfo_of", lambda _t: ZoneInfo(zone))
    with clock.frozen(date(2027, 3, 1)):
        assert inv_svc.tenant_today(tid) == date(2027, 3, 1)
    # An explicit instant still wins (existing callers/tests pass `now`).
    assert inv_svc.tenant_today(tid, now=datetime(2026, 3, 9, 3, 0, tzinfo=timezone.utc)) == (
        date(2026, 3, 8) if zone == "America/Costa_Rica" else date(2026, 3, 9))


def test_snapshot_freshness_reads_the_planning_clock():
    from backend.inventory import status_snapshot as snap
    with clock.frozen(FROZEN):
        meta = {"inputs_version": 3, "code_hash": snap.code_hash(),
                "computed_on": FROZEN, "computed_at": clock.now()}
        assert snap.is_fresh(meta, 3)
        assert not snap.is_fresh({**meta, "computed_on": FROZEN - timedelta(days=1)}, 3)
    # Outside the freeze the same row is a day in the future of nothing: not today's.
    assert not snap.is_fresh(meta, 3)


# Functions on the status call graph (`_compute_inventory_status`,
# `get_inventory_status_by_warehouse`, `generate_recommendations`,
# `get_morning_briefing`, `build_explanation`, `optimizer_service.build_optimization_input`,
# `price_break_service.evaluate_cart`, `purchase_plan_service.plan`): their READS use the planning
# clock. `None` = the whole module. Writes (`created_at = NOW()`) elsewhere in the same modules keep
# the real clock, so those modules are checked function by function.
STATUS_PATH = {
    "inventory/service.py": {
        "tenant_today", "incoming_split", "get_incoming_detail", "get_stock_history",
        "get_stock_history_batch", "get_upcoming_events", "get_catalog_state",
        "_compute_inventory_status",
    },
    "inventory/supplier_service.py": {"get_learned_review_period_map"},
    "inventory/lot_service.py": {"get_expiry_risk", "alert_expiring_lots"},
    "inventory/status_snapshot.py": {"is_fresh", "refresh", "ensure_fresh"},
    "inventory/lead_time_stats.py": None,
    "inventory/shelf_life_math.py": None,
    "inventory/price_break_service.py": None,
    "inventory/purchase_plan_service.py": None,
    "inventory/optimizer_service.py": None,
    "inventory/committed_demand_service.py": {"_clean", "_fmt", "list_for_tenant", "annotate_risk"},
    "inventory/forecast_adjustment_service.py": {"active_by_sku"},
    "inventory/reception_service.py": {"get_overdue_receptions", "_fill_counts_for"},
    "inventory/recommendation_log.py": {"_as_of"},
}
_SQL_CLOCK = re.compile(r"CURRENT_DATE|CURRENT_TIMESTAMP|\bNOW\s*\(\)", re.I)


def _raw_clock_calls(path: Path, only: "set[str] | None") -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf8"))
    scopes = [tree] if only is None else [
        n for n in ast.walk(tree)
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name in only]
    if only is not None:
        missing = only - {n.name for n in scopes}
        assert not missing, f"{path.name}: listed functions not found: {sorted(missing)}"
    hits = []
    for scope in scopes:
        for n in ast.walk(scope):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
                owner = getattr(n.func.value, "id", None) or getattr(n.func.value, "attr", None)
                if (owner, n.func.attr) in {("date", "today"), ("datetime", "now"),
                                            ("datetime", "utcnow"), ("time", "time")}:
                    hits.append(f"{path.name}:{n.lineno} {owner}.{n.func.attr}()")
            elif isinstance(n, ast.Constant) and isinstance(n.value, str) and _SQL_CLOCK.search(n.value):
                hits.append(f"{path.name}:{n.lineno} SQL {_SQL_CLOCK.search(n.value).group(0)}")
    return hits


def test_no_raw_clock_on_status_path():
    backend = Path(__file__).resolve().parents[1]
    offenders = []
    for rel, only in STATUS_PATH.items():
        offenders += _raw_clock_calls(backend / rel, only)
    assert offenders == []
