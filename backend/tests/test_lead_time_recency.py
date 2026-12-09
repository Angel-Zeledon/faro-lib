"""Learned lead time is weighted toward recent receptions (business audit
2026-12-07): a supplier that slowed down is planned at its new speed, not at
the all-time average."""
from uuid import uuid4

import pytest

from backend.db.connection import execute, query_one
from backend.inventory import service as inv_svc
from backend.inventory.lead_time_stats import weighted_stats
from backend.inventory.reception_service import _effective_lead_time


def _obs(tid, supplier, days, days_ago):
    po = f"po_{uuid4().hex[:10]}"
    execute("INSERT INTO inventory_po_log (id, tenant_id, session_id) VALUES (%s, %s, 'sess_x')", (po, tid))
    execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, observed_at) "
            "VALUES (%s, %s, %s, %s, NOW() - (%s || ' days')::interval)", (tid, supplier, po, days, str(days_ago)))


def test_a_supplier_that_slowed_down_is_planned_near_its_new_speed(test_tenant):
    tid, name = test_tenant["id"], f"Prov-{uuid4().hex[:6]}"
    for i in range(24):
        _obs(tid, name, 20, 400 - i * 10)
    for i in range(4):
        _obs(tid, name, 35, 30 - i * 7)
    stored = query_one("SELECT COUNT(*) AS n, AVG(lead_time_days) AS a FROM supplier_lead_time_obs "
                       "WHERE tenant_id = %s AND supplier = %s", (tid, name))
    assert stored["n"] == 28 and float(stored["a"]) == pytest.approx(22.14, abs=0.01)
    learned = inv_svc.get_learned_lead_times(tid)[name.lower()]
    assert learned == pytest.approx(29.1, abs=0.1)
    assert _effective_lead_time(tid, name) == (pytest.approx(learned), "learned")
    assert inv_svc.get_learned_lead_time_stds(tid)[name.lower()] > 5


def test_a_steady_supplier_reads_exactly_its_speed():
    assert weighted_stats([12.0] * 8) == (12.0, 0.0, 8)


def test_one_freak_delivery_moves_it_a_fifth_not_all_the_way():
    mean, _std, _n = weighted_stats([40.0] + [20.0] * 20)
    assert 23.0 < mean < 25.5


def test_fewer_than_three_receptions_are_not_trusted(test_tenant):
    tid, name = test_tenant["id"], f"Prov-{uuid4().hex[:6]}"
    _obs(tid, name, 9, 20)
    _obs(tid, name, 9, 10)
    assert name.lower() not in inv_svc.get_learned_lead_times(tid)
