"""Free-text names that join two tables go through ONE normaliser (`name_key`):
supplier lead-time stats, reception, fulfilment rules, allocation, store -> warehouse
(ingestion audit t5 + the T1 review carry-over)."""
from backend.db.connection import execute, query_one
from backend.inventory.supplier_key import name_key, supplier_key


def _po(tid):
    return query_one(
        "INSERT INTO inventory_po_log (tenant_id, session_id, sku_count, total_units, total_value, reception_status) "
        "VALUES (%s, 'sess-nk', 1, 1, 1, 'received') RETURNING id", (tid,))["id"]


def test_one_normaliser_serves_suppliers_and_places():
    assert name_key is supplier_key
    for a, b in [("Distribuidora Pérez S.A. ", "distribuidora perez SA"),
                 ("Sucursal  Peña", "sucursal pena"), ("Norte", " NORTE ")]:
        assert name_key(a) == name_key(b)
    assert name_key("Andina-Norte") != name_key("AndinaNorte")


def test_lead_time_stats_pool_spellings_of_one_supplier(test_tenant):
    from backend.inventory.lead_time_stats import supplier_lead_time_stats
    tid = test_tenant["id"]
    po = _po(tid)
    for i, (name, days) in enumerate([("Acme S.A.", 10), ("ACME SA", 12), ("acme  sa ", 14), ("Otro", 40)]):
        execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, observed_at) "
                "VALUES (%s,%s,%s,%s, NOW() - (%s || ' days')::interval)", (tid, name, po, days, 10 - i))
    stats = supplier_lead_time_stats(tid)
    assert set(stats) == {"acme sa", "otro"}
    assert stats["acme sa"][2] == 3                       # one supplier, three receptions
    only = supplier_lead_time_stats(tid, "Acme, S.A.")
    assert set(only) == {"acme sa"} and only["acme sa"][2] == 3


def test_stats_lookup_finds_the_supplier_under_any_spelling(test_tenant):
    tid = test_tenant["id"]
    po = _po(tid)
    for i, days in enumerate((9, 10, 11, 12)):
        execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, observed_at) "
                "VALUES (%s,%s,%s,%s, NOW() - (%s || ' days')::interval)",
                (tid, ["Acme S.A.", "ACME SA"][i % 2], po, days, 10 - i))
    from backend.inventory.lead_time_stats import supplier_lead_time_stats
    assert supplier_lead_time_stats(tid, "acme sa").get(supplier_key("Acme S.A. "))[2] == 4


def test_fulfilment_rules_and_cards_match_through_the_normaliser():
    from backend.fulfillment import data as fd
    rules = fd._LeadRules(supplier={supplier_key("distribuidora perez SA"): 7})
    assert fd._rule_hit(rules, "Distribuidora Pérez S.A.", None) == 7
    assert fd._sup_key("Distribuidora Pérez S.A.") == fd._sup_key("distribuidora perez sa")


def test_fulfilment_card_and_stock_default_rules_keyed_by_supplier_key(test_tenant):
    from backend.fulfillment import data as fd
    tid = test_tenant["id"]
    execute("INSERT INTO suppliers (id, tenant_id, name, lead_time_days, lead_time_set_by, active) "
            "VALUES (gen_random_uuid()::text, %s, 'Distribuidora Pérez S.A.', 9, 'user', TRUE)", (tid,))
    assert fd._supplier_cards(tid) == {"distribuidora perez sa": (9, True)}
    rules = fd._lead_rules(tid)
    assert fd._rule_hit(rules, "distribuidora perez SA", None) == 9


def test_store_to_warehouse_match_ignores_accents_and_flags_the_rest(test_tenant):
    from backend.inventory import service as svc
    from backend.inventory import warehouse_service as wh
    tid = test_tenant["id"]
    execute("INSERT INTO warehouses (tenant_id, name) VALUES (%s, 'Sucursal Peña')", (tid,))
    forecasts = {"A│sucursal pena": {}, "A│Sucursal Lejana": {}, "B│Sucursal Lejana": {}}
    assert svc.stores_without_warehouse(tid, "none", forecasts=forecasts) == ["Sucursal Lejana"]
    assert svc.stores_without_warehouse(tid, "none", forecasts={"A": {}}) == []
    # the write boundary canonicalises through the same key
    assert wh.resolve_canonical_name(tid, "SUCURSAL PENA") == "Sucursal Peña"
    assert wh.resolve_canonical_name(tid, "Nueva") == "Nueva"


# ── Fix round 1: scorecard, drift, confirmations, cost alerts ────────────────

def test_scorecard_pools_spellings_and_joins_the_card_through_the_key(test_tenant):
    from backend.inventory import reception_service as rec
    tid = test_tenant["id"]
    po = _po(tid)
    execute("INSERT INTO suppliers (id, tenant_id, name, lead_time_days, lead_time_set_by, active) "
            "VALUES (gen_random_uuid()::text, %s, 'Distribuidora Pérez S.A.', 12, 'user', TRUE)", (tid,))
    for i, (name, d) in enumerate([("Distribuidora Perez SA", 10), ("distribuidora pérez s.a.", 11), ("DISTRIBUIDORA PEREZ SA", 20)]):
        execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, observed_at) "
                "VALUES (%s,%s,%s,%s, NOW() - (%s || ' days')::interval)", (tid, name, po, d, 9 - i))
    rows = [r for r in rec.get_supplier_scorecard(tid) if r.get("n_receptions")]
    assert len(rows) == 1 and rows[0]["n_receptions"] == 3
    assert rows[0]["lead_time_declarado"] == 12 and rows[0]["on_time_rate"] is not None


def test_drift_alerts_pool_punctuation_variants(test_tenant):
    from backend.inventory import supplier_health_service as health
    tid = test_tenant["id"]
    po = _po(tid)
    series = [("Acme S.A.", 10), ("ACME SA", 10), ("Acme S.A.", 10), ("acme sa", 11), ("Acme SA", 10),
              ("ACME S.A.", 30), ("Acme SA", 31), ("acme s.a.", 30)]
    for i, (name, d) in enumerate(series):
        execute("INSERT INTO supplier_lead_time_obs (tenant_id, supplier, po_log_id, lead_time_days, observed_at) "
                "VALUES (%s,%s,%s,%s, NOW() - (%s || ' days')::interval)", (tid, name, po, d, 60 - i))
    assert len(health.get_lead_time_deviations(tid)) == 1


def test_wscope_fold_is_the_shared_normaliser():
    from backend.auth import warehouse_scope as ws
    assert ws._fold("Sucursal  Peña S.A.") == name_key("sucursal pena sa")


def test_inventory_status_does_not_decode_forecasts_for_the_unmatched_stores(
        client, auth_headers, completed_session, monkeypatch):
    """The snapshot path answers from the generation's stored list; the live
    path decodes the session's forecasts once for rows AND stores."""
    from backend.db import session_store
    calls = {"n": 0}
    real = session_store.get_forecasts

    def counting(*a, **k):
        calls["n"] += 1
        return real(*a, **k)

    sid = completed_session["id"]
    client.get(f"/api/v1/inventory/status?session_id={sid}", headers=auth_headers)   # builds the snapshot
    monkeypatch.setattr(session_store, "get_forecasts", counting)
    r = client.get(f"/api/v1/inventory/status?session_id={sid}", headers=auth_headers)
    assert r.status_code == 200 and "stores_without_warehouse" in r.json()["data"]
    assert calls["n"] == 0


def test_display_spelling_is_one_rule_for_drift_and_scorecard():
    from backend.inventory.supplier_key import display_spelling
    assert display_spelling("ACME SA", "Acme S.A.") == display_spelling("Acme S.A.", "ACME SA") == "ACME SA"
    assert display_spelling(None, "x") == "x"
