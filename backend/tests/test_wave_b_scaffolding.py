"""Wave B scaffolding: new packages and migration modules are registered once,
and the status snapshot invalidates on policy code, lanes, BOMs and module switches."""
import importlib

import pytest

from backend.db.connection import execute, query, query_one

NEW_MODULES = (
    "backend.contract.migrations",
    "backend.inventory.masters_v2_migrations",
    "backend.inventory.snapshots_v2_migrations",
    "backend.inventory.documents_v2_migrations",
    "backend.inventory.receptions_v2_migrations",
    "backend.inventory.orders_v2_migrations",
    "backend.inventory.bom_promo_v2_migrations",
    "backend.planning.migrations",
    "backend.planning.shares_migrations",
    "backend.forecast_store.migrations",
    "backend.inventory.cost_learning_migrations",
    "backend.inventory.masters_v2_backfill_migrations",
    "backend.contract.ledger_migrations",
)


def _names():
    from backend.db import migrations
    return [m[0] for m in migrations._MIGRATIONS]


def test_wave_a_baseline_present():
    from backend.inventory.defaults import DEFAULT_LEAD_TIME_CV
    assert DEFAULT_LEAD_TIME_CV == 0.2


@pytest.mark.parametrize("mod", NEW_MODULES + ("backend.inventory.status_snapshot_v2_migrations",))
def test_module_shape(mod):
    m = importlib.import_module(mod)
    assert isinstance(m.MIGRATIONS, list)
    assert isinstance(m.STATUS_INPUT_TABLES, tuple)


def test_planning_declares_the_unwatched_status_tables():
    from backend.planning.migrations import STATUS_INPUT_TABLES
    assert STATUS_INPUT_TABLES == ("transfer_lanes", "bom_items", "tenant_modules")


def test_wave_b_modules_registered_in_order():
    from backend.db import migrations
    names = _names()
    # Empty modules carry no names, so prove order through the registration source:
    src = open(migrations.__file__, encoding="utf-8").read()
    positions = [src.index(f"from {m} import") for m in NEW_MODULES]
    promo = src.index("from backend.inventory.promotion_migrations import")
    bump_fn_block = src.index("_STATUS_SNAPSHOT = [")
    assert positions == sorted(positions)
    assert promo < positions[0] and positions[-1] < bump_fn_block
    v2 = src.index("from backend.inventory.status_snapshot_v2_migrations import")
    assert v2 > src.index("_MIGRATIONS += _STATUS_SNAPSHOT\n")
    # Names of any module that already has migrations sit between promotions and the trigger fn.
    last_promo = max(i for i, n in enumerate(names) if n in {x[0] for x in importlib.import_module(
        "backend.inventory.promotion_migrations").MIGRATIONS})
    fn = names.index("create_status_inputs_bump_fn")
    assert last_promo < fn
    for mod in NEW_MODULES:
        for n, _ in importlib.import_module(mod).MIGRATIONS:
            assert last_promo < names.index(n) < fn
    for n, _ in importlib.import_module("backend.inventory.status_snapshot_v2_migrations").MIGRATIONS:
        assert names.index(n) > fn
    # The watched tuple includes the planning tables, and the triggers exist for them.
    assert {"transfer_lanes", "bom_items", "tenant_modules"} <= set(migrations.STATUS_INPUT_TABLES)


def test_run_all_twice_on_fresh_db():
    from backend.db.migrations import run_all
    run_all()
    run_all()
    have = {r["tgname"] for r in query("SELECT tgname FROM pg_trigger WHERE tgname LIKE 'status_bump_%%'")}
    for table in ("transfer_lanes", "bom_items", "tenant_modules"):
        for op in ("insert", "update", "delete"):
            assert f"status_bump_{table}_{op}" in have


def test_every_value_source_has_a_label_in_all_three_locales():
    import re
    from pathlib import Path
    from backend.inventory.defaults import VALUE_SOURCES
    root = Path(__file__).resolve().parents[2] / "Frontend" / "src"
    # Same rule as sourceLabelKey in lib/inventoryDefaults.ts.
    assert "provenance.${s}" in (root / "lib" / "inventoryDefaults.ts").read_text(encoding="utf-8")
    src = (root / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for s in VALUE_SOURCES:
        key = f"provenance.{s}" if s in ("sync", "derived", "preset") else f"inventory.source_{s}"
        n = len(re.findall(r"['\"]" + re.escape(key) + r"['\"]\s*:", src))
        assert n == 3, (key, n)


def test_value_sources_prefix_unchanged():
    from backend.inventory import defaults as d
    assert d.VALUE_SOURCES[:5] == ("user", "file", "supplier_rule", "learned", "default")
    assert d.VALUE_SOURCES[5:] == ("sync", "derived", "preset")
    assert d.ASSUMED_SOURCES == frozenset({"preset", "default"})


def test_lane_bom_and_module_switch_bump_status(test_tenant):
    tid = test_tenant["id"]

    def bumps(src):
        return query_one(
            "SELECT COUNT(*) AS n FROM status_input_bumps WHERE tenant_id = %s AND source = %s",
            (tid, src))["n"]

    execute("INSERT INTO transfer_lanes (tenant_id, from_warehouse, to_warehouse) VALUES (%s, 'a', 'b')", (tid,))
    assert bumps("transfer_lanes") == 1
    execute("INSERT INTO bom_items (tenant_id, parent_sku, child_sku) VALUES (%s, 'P', 'C')", (tid,))
    assert bumps("bom_items") == 1
    execute("INSERT INTO tenant_modules (tenant_id, module_key, enabled) VALUES (%s, 'quality', TRUE)", (tid,))
    assert bumps("tenant_modules") == 1


def _generation(tid):
    row = query_one("SELECT generation FROM inventory_status_snapshot_meta WHERE tenant_id = %s", (tid,))
    return row["generation"] if row else None


def test_bump_helper_makes_snapshot_stale(registered_user, completed_session):
    from backend.inventory import status_snapshot as ss
    from tests.fixtures.synthetic_data import seed_completed_session

    tid, sid = registered_user["tenant"]["id"], completed_session["id"]
    seed_completed_session(tid, sid, n_skus=5)
    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    gen0 = _generation(tid)
    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    assert _generation(tid) == gen0
    ss.bump(tid, "business_profile")
    assert query_one("SELECT COUNT(*) AS n FROM status_input_bumps WHERE tenant_id = %s AND source = 'business_profile'",
                     (tid,))["n"] == 1
    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    assert _generation(tid) == gen0 + 1


def test_bump_joins_the_callers_transaction(test_tenant):
    from backend.db.connection import get_conn
    from backend.inventory import status_snapshot as ss
    tid = test_tenant["id"]
    with pytest.raises(RuntimeError):
        with get_conn() as conn:
            ss.bump(tid, "rolled_back", conn=conn)
            raise RuntimeError
    assert query_one("SELECT COUNT(*) AS n FROM status_input_bumps WHERE tenant_id = %s", (tid,))["n"] == 0


def test_code_hash_covers_planning_and_policy(tmp_path, monkeypatch):
    from backend.inventory import status_snapshot as ss
    ss._code_hash_cache = None
    before = ss.code_hash()
    planning = tmp_path / "planning"
    planning.mkdir()
    (planning / "rule.py").write_text("X = 1\n")
    monkeypatch.setattr(ss, "_code_dirs", lambda: [planning])
    ss._code_hash_cache = None
    with_temp = ss.code_hash()
    (planning / "rule.py").write_text("X = 2\n")
    ss._code_hash_cache = None
    changed = ss.code_hash()
    ss._code_hash_cache = None
    assert len({before, with_temp, changed}) == 3
    # The real directories are the planning package and the policy package.
    monkeypatch.undo()
    names = {p.name for p in ss._code_dirs()}
    assert names == {"planning", "policy"}
