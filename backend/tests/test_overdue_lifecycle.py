"""
The overdue list follows the same lifecycle as "on its way" (supply-chain
program, task 8, fix round 1).

`incoming_split` stopped counting rejected orders, declined lines and the
part of a line the supplier confirmed short; the overdue-receptions list did
not, so the same order was "not coming" on the Panel and "late, chase it" on
/pedidos. It now drops an order whose approval was rejected, a line the
supplier declined, and a line whose accepted (lower) quantity has arrived.
"""
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from backend.db.connection import query_one
from backend.inventory import reception_service as rec_svc
from tests.test_incoming_po_lifecycle import _answer


@pytest.fixture
def s(test_tenant):
    # A supplier with no receptions and no card: the default 15-day lead time.
    return {"tid": test_tenant["id"], "sku": f"OVD_{uuid4().hex[:8]}",
            "supplier": f"Prov OVD {uuid4().hex[:6]}"}


def _old_po(s, qty, *, received=0.0, approval_status=None, lines=1):
    po = query_one(
        """INSERT INTO inventory_po_log (tenant_id, reception_status, generated_at, approval_status)
           VALUES (%s, %s, %s, %s) RETURNING id""",
        (s["tid"], "partial" if received else "pending",
         datetime.now(timezone.utc) - timedelta(days=60), approval_status))
    items = [query_one(
        """INSERT INTO inventory_po_items
               (po_log_id, tenant_id, sku, supplier, final_qty, received_qty, unit_cost,
                status, warehouse)
           VALUES (%s, %s, %s, %s, %s, %s, 5.0, 'approved', 'principal') RETURNING id""",
        (po["id"], s["tid"], f"{s['sku']}-{n}", s["supplier"], qty, received))["id"]
        for n in range(lines)]
    return po["id"], items


def _overdue(s, po_id):
    return [r for r in rec_svc.get_overdue_receptions(s["tid"]) if r["po_log_id"] == po_id]


def test_a_sixty_day_old_order_is_overdue(s):
    po_id, _ = _old_po(s, 100)
    assert len(_overdue(s, po_id)) == 1


def test_a_rejected_order_is_not_overdue(s):
    po_id, _ = _old_po(s, 100, approval_status="rejected")
    assert _overdue(s, po_id) == []


def test_an_order_whose_every_line_was_declined_is_not_overdue(s):
    po_id, items = _old_po(s, 100, lines=2)
    req, _ = _answer(s, po_id, items[0], status="declined", supplier=s["supplier"])
    _answer(s, po_id, items[1], status="declined", supplier=s["supplier"], request_id=req)
    assert _overdue(s, po_id) == []


def test_one_declined_line_leaves_the_other_overdue(s):
    po_id, items = _old_po(s, 100, lines=2)
    _answer(s, po_id, items[0], status="declined", supplier=s["supplier"])
    assert len(_overdue(s, po_id)) == 1


def test_an_accepted_lower_quantity_that_fully_arrived_is_not_overdue(s):
    po_id, items = _old_po(s, 300, received=200)
    _answer(s, po_id, items[0], status="changed", qty=200, accept=True, supplier=s["supplier"])
    assert _overdue(s, po_id) == []


def test_a_short_confirmation_nobody_accepted_is_still_overdue(s):
    po_id, items = _old_po(s, 300, received=200)
    _answer(s, po_id, items[0], status="changed", qty=200, accept=False, supplier=s["supplier"])
    assert len(_overdue(s, po_id)) == 1
