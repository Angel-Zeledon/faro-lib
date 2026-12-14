import json
from datetime import date
from pathlib import Path

from backend.db.connection import execute, query_one
from backend.planning import registry as planning_registry


def test_modules_list_unchanged():
    from backend.modules.registry import KEYS, MODULES
    assert [(m.key, m.route) for m in MODULES] == [
        ("quality", "/calidad-y-merma"),
        ("procurement", "/compras-estrategicas"),
        ("pricing", "/precios-y-margenes"),
    ]
    assert KEYS == {"quality", "procurement", "pricing"}


def test_migration_names_unchanged():
    from backend.db import migrations
    fixture = Path(__file__).parent / "fixtures" / "migration_names_before_b3.json"
    assert [n for n, _ in migrations._MIGRATIONS] == json.loads(fixture.read_text())


def test_manifests_carry_their_routers_and_migrations():
    from backend.modules.loader import load_manifests, resolve
    for m in load_manifests():
        assert m.migrations
        for ref in m.routers:
            assert resolve(ref).prefix == f"/{m.key}"


class _Fake:
    key = "fake_src"
    covers_flows = frozenset()

    def demand(self, tenant_id, ctx):
        return []


class _FakeSupply:
    key = "fake_supply"

    def supply(self, tenant_id, ctx):
        return []


def test_fake_manifest_source_only_when_enabled(test_tenant, monkeypatch):
    from backend.modules import registry as mreg
    planning_registry._ensure_manifest_sources()
    monkeypatch.setattr(planning_registry, "_DEMAND", list(planning_registry._DEMAND))
    monkeypatch.setattr(planning_registry, "_SUPPLY", list(planning_registry._SUPPLY))
    monkeypatch.setattr(mreg, "KEYS", mreg.KEYS | {"fake"})
    planning_registry.register_demand_source(_Fake(), module_key="fake")
    planning_registry.register_supply_source(_FakeSupply(), module_key="fake")
    tid = test_tenant["id"]
    assert "fake_src" not in [s.key for s in planning_registry.demand_sources_for(tid)]
    execute("INSERT INTO tenant_modules (tenant_id, module_key, enabled) VALUES (%s, 'fake', TRUE)", (tid,))
    assert "fake_src" in [s.key for s in planning_registry.demand_sources_for(tid)]
    assert "fake_supply" in [s.key for s in planning_registry.supply_sources_for(tid)]
    execute("UPDATE tenant_modules SET enabled = FALSE WHERE tenant_id = %s", (tid,))
    assert "fake_src" not in [s.key for s in planning_registry.demand_sources_for(tid)]


def test_duplicate_source_key_is_refused(monkeypatch):
    monkeypatch.setattr(planning_registry, "_DEMAND", [])
    planning_registry.register_demand_source(_Fake())
    import pytest
    with pytest.raises(ValueError):
        planning_registry.register_demand_source(_Fake())


def test_module_switch_makes_status_stale(registered_user, completed_session):
    from backend.inventory import status_snapshot as ss
    from backend.modules import service
    from tests.fixtures.synthetic_data import seed_completed_session

    tid, sid = registered_user["tenant"]["id"], completed_session["id"]
    seed_completed_session(tid, sid, n_skus=5)

    def gen():
        return query_one("SELECT generation FROM inventory_status_snapshot_meta WHERE tenant_id = %s", (tid,))["generation"]

    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    g0 = gen()
    service.set_enabled(tid, registered_user["user"]["id"], "quality", True)
    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    assert gen() == g0 + 1
    service.set_enabled(tid, registered_user["user"]["id"], "quality", False)
    ss.ensure_fresh(tid, sid, 0.95, "monthly")
    assert gen() == g0 + 2
