"""Defects found hunting the shelf-life, promotions and e-invoice features."""

from __future__ import annotations

from backend.inventory import einvoice_service as einv


class TestEinvoicePriceStatus:
    def test_a_zero_or_negative_invoiced_price_is_never_a_price_change(self):
        # A bonus unit is invoiced at 0; booking that as the order line's cost
        # would wipe the cost history supplier-inflation alerts read.
        assert einv.price_status(0.0, 2.5) == ("unknown", None)
        assert einv.price_status(-1.0, 2.5) == ("unknown", None)

    def test_a_real_price_change_still_counts(self):
        assert einv.price_status(2.6, 2.5)[0] == "above"
        assert einv.price_status(2.4, 2.5)[0] == "below"


# ── Promotions ───────────────────────────────────────────────────────────────

from datetime import timedelta

from backend.db.connection import query, query_one
from tests.test_promotions import (H0, _body, _history_csv, _planning_session, _sku, _stock, tid)  # noqa: F401


class TestPromotionMeasuredTooEarly:
    def test_measuring_before_the_sales_are_loaded_does_not_lock_the_promotion(
            self, client, auth_headers, analyst_headers, tid):
        a = _sku()
        from backend.inventory import service as inv_svc
        inv_svc.upsert_stock(tid, a, {"current_stock": 5})
        start = H0 + timedelta(days=200)
        pid = client.post("/api/v1/promotions", headers=analyst_headers,
                          json=_body([a], start, start + timedelta(days=5),
                                     typed_multiplier=1.5)).json()["data"]["id"]
        # No finished forecast yet: nothing to read sales from.
        r = client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = query_one("SELECT outcome, evaluated_at FROM promotions WHERE id = %s", (pid,))
        assert row["outcome"]["status"] == "insufficient_data" and row["outcome"]["reason"]
        assert row["evaluated_at"] is None           # still open

        # The sales arrive; measuring again now works and closes it.
        sid = _planning_session(client, auth_headers, tid,
                                _history_csv([a], [(200, 6)], uplift=2.0, flag_col=False),
                                with_promo_col=False)
        _stock(tid, sid, a)
        r = client.post(f"/api/v1/promotions/{pid}/evaluate", headers=analyst_headers)
        assert r.status_code == 200, r.text
        row = query_one("SELECT outcome, evaluated_at FROM promotions WHERE id = %s", (pid,))
        assert row["outcome"]["status"] == "measured"
        assert row["evaluated_at"] is not None


# ── Shelf life ───────────────────────────────────────────────────────────────

class TestExpiryRiskForCompaniesWithoutLots:
    def test_the_bar_does_not_compute_the_whole_status_when_there_are_no_lots(
            self, client, auth_headers, monkeypatch):
        # Every Inventario load asks this endpoint. A company that never
        # records a lot must not pay for a full inventory status to be told so.
        from backend.inventory import service as inv_svc

        def boom(*a, **k):
            raise AssertionError("status computed for a company with no lots")

        monkeypatch.setattr(inv_svc, "get_inventory_status", boom)
        monkeypatch.setattr(inv_svc, "get_stock_only_status", boom)
        r = client.get("/api/v1/inventory/expiry-risk", headers=auth_headers)
        assert r.status_code == 200, r.text
        data = r.json()["data"]
        assert data["items"] == [] and data["tracked_skus"] == 0
        assert data["summary"]["lot_count"] == 0


# ── E-invoice: hostile nesting ───────────────────────────────────────────────

import time

from backend.inventory import einvoice_parse as parse


class TestNestedAddendaCannotStallTheParser:
    def test_thousands_of_nested_addenda_parse_in_linear_time(self):
        depth = 6000
        xml = (
            '<Comprobante TipoDeComprobante="I" Fecha="2026-11-01T10:00:00">'
            '<Emisor Rfc="AAA010101AAA" Nombre="Proveedor"/>'
            '<Conceptos><Concepto Cantidad="1" ValorUnitario="2" Descripcion="Tornillo"/></Conceptos>'
            + "<Addenda>" * depth + '<NumeroOrden>OC-000007</NumeroOrden>' + "</Addenda>" * depth
            + "</Comprobante>"
        ).encode()
        started = time.monotonic()
        (inv,) = parse.parse_einvoice(xml)
        assert time.monotonic() - started < 3.0
        assert parse.reference_numbers(inv["references"]) == {7}


# ── Shelf life saved from the product edit row (PATCH) ───────────────────────

class TestShelfLifeThroughPatch:
    def _stock_rows(self, tid, sku):
        return {r["warehouse"]: r["shelf_life_days"] for r in query(
            "SELECT warehouse, shelf_life_days FROM inventory_stock WHERE tenant_id = %s AND sku = %s",
            (tid, sku))}

    def test_patch_saves_shelf_life_on_a_single_warehouse_sku(self, client, analyst_headers, test_tenant):
        from backend.inventory import service as inv_svc
        tid = test_tenant["id"]
        inv_svc.upsert_stock(tid, "SL-ONE", {"current_stock": 5, "warehouse": "principal"})
        r = client.patch("/api/v1/inventory/stock/SL-ONE", json={"shelf_life_days": 30},
                         headers=analyst_headers)
        assert r.status_code == 200, r.text
        assert self._stock_rows(tid, "SL-ONE") == {"principal": 30}

    def test_patch_saves_shelf_life_on_every_warehouse_of_a_multi_warehouse_sku(
            self, client, analyst_headers, test_tenant):
        from backend.inventory import service as inv_svc
        tid = test_tenant["id"]
        inv_svc.upsert_stock(tid, "SL-TWO", {"current_stock": 5, "warehouse": "principal"})
        inv_svc.upsert_stock(tid, "SL-TWO", {"current_stock": 7, "warehouse": "Norte"})
        for wh in ("principal", "Norte"):
            r = client.patch("/api/v1/inventory/stock/SL-TWO",
                             json={"shelf_life_days": 45, "warehouse": wh}, headers=analyst_headers)
            assert r.status_code == 200, r.text
        assert self._stock_rows(tid, "SL-TWO") == {"principal": 45, "Norte": 45}


# ── Promotions: unknown SKUs ─────────────────────────────────────────────────

class TestPromotionUnknownSkus:
    def test_unknown_skus_are_refused_with_a_code_and_nothing_is_written(
            self, client, analyst_headers, test_tenant):
        from backend.inventory import service as inv_svc
        tid = test_tenant["id"]
        inv_svc.upsert_stock(tid, "REAL-1", {"current_stock": 3})
        today = H0 + timedelta(days=400)
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body(["REAL-1", "TYPO-9", "TYPO-8"], today, today + timedelta(days=3)))
        assert r.status_code == 422, r.text
        body = r.json()
        assert body["error_code"] == "promotion_unknown_skus"
        assert "TYPO-9" in body["error_params"]["skus"] and "TYPO-8" in body["error_params"]["skus"]
        assert "REAL-1" not in body["error_params"]["skus"]
        assert query_one("SELECT COUNT(*) AS n FROM promotions WHERE tenant_id = %s", (tid,))["n"] == 0

    def test_known_skus_are_accepted_and_a_patch_cannot_introduce_a_typo(
            self, client, analyst_headers, test_tenant):
        from backend.inventory import service as inv_svc
        tid = test_tenant["id"]
        inv_svc.upsert_stock(tid, "REAL-2", {"current_stock": 3})
        today = H0 + timedelta(days=400)
        r = client.post("/api/v1/promotions", headers=analyst_headers,
                        json=_body(["REAL-2"], today, today + timedelta(days=3)))
        assert r.status_code == 201, r.text
        pid = r.json()["data"]["id"]
        r = client.patch(f"/api/v1/promotions/{pid}", headers=analyst_headers,
                         json={"scope_values": ["REAL-2", "NOPE"]})
        assert r.status_code == 422 and r.json()["error_code"] == "promotion_unknown_skus"
        row = query_one("SELECT scope_values FROM promotions WHERE id = %s", (pid,))
        assert row["scope_values"] == ["REAL-2"]
