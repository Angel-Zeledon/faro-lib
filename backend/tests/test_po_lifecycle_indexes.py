"""
The open-order reads stop scanning and stop asking once per supplier
(supply-chain program, task 8, item 6).

* `incoming_split` (every status load), the supplier scorecard and the overdue
  list asked `_effective_lead_time` once per supplier — two queries each.
  They now batch: one read of the receptions, one of the supplier cards.
* Indexes for the open PO lines, the audit (action, resource) lookups and the
  case-insensitive supplier-name lookups exist after migrating, idempotently.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import query, query_one
from backend.inventory import reception_service as rec_svc
from backend.inventory import service as inv_svc

INDEXES = ("po_log_open_idx", "po_items_ordered_idx", "activity_logs_action_resource_idx",
           "suppliers_lower_name_idx", "slto_lower_supplier_idx")


def test_the_indexes_exist():
    names = {r["indexname"] for r in query(
        "SELECT indexname FROM pg_indexes WHERE schemaname = 'public' AND indexname = ANY(%s)",
        (list(INDEXES),))}
    assert names == set(INDEXES)


def test_the_migration_is_idempotent():
    from backend.db.connection import execute
    from backend.inventory.po_lifecycle_migrations import MIGRATIONS
    for _name, sql in MIGRATIONS:
        execute(sql)   # a second run on a migrated database changes nothing and raises nothing


@pytest.fixture
def five_suppliers(test_tenant):
    tid = test_tenant["id"]
    names = [f"Prov {i} {uuid4().hex[:4]}" for i in range(5)]
    for i, name in enumerate(names):
        query_one("INSERT INTO suppliers (tenant_id, name, lead_time_days, lead_time_set_by) "
                  "VALUES (%s, %s, %s, 'user') RETURNING id", (tid, name, 10 + i))
        po = query_one(
            "INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at) "
            "VALUES (%s, 'pending', %s) RETURNING id",
            (tid, datetime.now(timezone.utc) - timedelta(days=40)))
        query_one(
            "INSERT INTO inventory_po_items (po_log_id, tenant_id, sku, supplier, final_qty, "
            "status, warehouse) VALUES (%s, %s, %s, %s, 10, 'approved', 'principal') RETURNING id",
            (po["id"], tid, f"SKU-{i}", name))
    return tid, names


def _count_calls(monkeypatch):
    from backend.inventory import lead_time_stats
    calls = {"stats": 0, "cards": 0}
    real_stats, real_query = lead_time_stats.supplier_lead_time_stats, rec_svc.query

    def stats(*a, **k):
        calls["stats"] += 1
        return real_stats(*a, **k)

    def q(sql, *a, **k):
        if "FROM suppliers" in sql:
            calls["cards"] += 1
        return real_query(sql, *a, **k)

    # reception_service imports it by name (module level), so patch it there.
    monkeypatch.setattr(rec_svc, "supplier_lead_time_stats", stats)
    monkeypatch.setattr(rec_svc, "query", q)
    return calls


def test_incoming_split_reads_every_suppliers_lead_time_in_one_batch(five_suppliers, monkeypatch):
    tid, _ = five_suppliers
    calls = _count_calls(monkeypatch)
    counted, excluded = inv_svc.incoming_split(tid)
    assert calls == {"stats": 1, "cards": 1}
    # Each line still judged with ITS supplier's declared lead time (10..14
    # days, 40 days ago): 40 > L + L for 10..14 days -> every line excluded.
    assert len(counted) == 0 and sorted(e["lead_time_days"] for e in excluded) == [10, 11, 12, 13, 14]


def test_the_overdue_list_reads_lead_times_in_one_batch(five_suppliers, monkeypatch):
    tid, names = five_suppliers
    calls = _count_calls(monkeypatch)
    rows = rec_svc.get_overdue_receptions(tid)
    assert calls == {"stats": 1, "cards": 1}
    assert {r["supplier"]: r["lead_time_used"] for r in rows} == {
        n: 10.0 + i for i, n in enumerate(names)}
    assert {r["lead_time_source"] for r in rows} == {"supplier_rule"}


def test_one_supplier_answers_as_before(five_suppliers):
    tid, names = five_suppliers
    assert rec_svc._effective_lead_time(tid, f"  {names[2].upper()} ") == (12.0, "supplier_rule")
    assert rec_svc._effective_lead_time(tid, "nobody") == (15.0, "default")


def test_a_card_is_found_through_the_shared_supplier_key(test_tenant):
    """Merged with task 7: the batched read matches cards by `supplier_key`,
    so a PO line spelled "Acme S.A." finds the card "ACME SA"."""
    tid = test_tenant["id"]
    tag = uuid4().hex[:4].upper()
    query_one("INSERT INTO suppliers (tenant_id, name, lead_time_days, lead_time_set_by) "
              "VALUES (%s, %s, 9, 'user') RETURNING id", (tid, f"ACME {tag} SA"))
    out = rec_svc.effective_lead_times(tid, [f"Acme {tag.lower()} S.A."])
    assert list(out.values()) == [(9.0, "supplier_rule")]
