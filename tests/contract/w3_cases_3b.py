"""Wave 3b contract cases: PO reception, transfers, shrinkage.

Imported by `w3_cases` (`build_cases_3b`, `seed_pos_3b`); kept in its own file
so the first group's file stays small.
"""

from __future__ import annotations

API = "/api/v1"


def seed_pos_3b(db, side, seed_po) -> None:
    v = side.vars
    cur = db.cursor()
    v["po_all"] = seed_po(db, side, 2001, destination="principal", sent=True, lines=[
        ("A1", "principal", None, "approved", "Acme", 20), ("A2", "principal", None, "modified", "ACME ", 10),
        ("P-001", "principal", None, "rejected", "Beta", 4)])
    v["po_part"] = seed_po(db, side, 2002, destination="principal", lines=[
        ("A1", "principal", None, "approved", "Acme", 20), ("P-002", "principal", None, "approved", "Beta", 5)])
    v["po_multi_wh"] = seed_po(db, side, 2003, destination="principal", lines=[
        ("A1", "principal", None, "approved", "Acme", 6), ("A1", "Norte", None, "approved", "Acme", 6)])
    v["po_newrow"] = seed_po(db, side, 2004, destination="Norte", lines=[
        ("NEWSKU", "", None, "approved", "Zeta", 7), ("NEW2", "Este", None, "approved", "Zeta", 3)])
    v["po_cancel"] = seed_po(db, side, 2005, destination="principal",
                             lines=[("A1", "principal", None, "approved", "Acme", 3)])
    cur.execute("UPDATE inventory_po_log SET cancelled_at = NOW() WHERE id = %s", (v["po_cancel"],))
    v["po_dates"] = seed_po(db, side, 2006, destination="principal",
                            lines=[("A1", "principal", None, "approved", "Acme", 1000)])
    v["po_empty"] = seed_po(db, side, 2007, destination="principal",
                            lines=[("A1", "principal", None, "rejected", "Acme", 3)])
    cur.execute("INSERT INTO transfer_lanes (tenant_id, from_warehouse, to_warehouse, lead_time_days) "
                "VALUES (%s, 'principal', 'Norte', 4)", (side.fx.tenant_id,))


def build_cases_3b(C) -> list:
    cs: list = []
    add = cs.append
    P = f"{API}/inventory/po"
    T = f"{API}/inventory/transfers"
    H = f"{API}/inventory/shrinkage"

    r = "GET /inventory/po/{id}/items"
    add(C("items pending", "GET", f"{P}/{{po_all}}/items", route=r))
    add(C("items viewer", "GET", f"{P}/{{po_all}}/items", who="viewer", route=r))
    add(C("items not found", "GET", f"{P}/nope/items", route=r))
    add(C("items foreign", "GET", f"{P}/{{foreign_po}}/items", route=r))
    add(C("items no auth", "GET", f"{P}/{{po_all}}/items", who="none", route=r))
    add(C("items scoped out of scope", "GET", f"{P}/{{po_all}}/items", who="analyst", scope=["Norte"], route=r))

    r = "POST /inventory/po/{id}/receive"

    def R(k):
        return f"{P}/{{{k}}}/receive"

    add(C("receive viewer denied", "POST", R("po_all"), who="viewer", route=r))
    add(C("receive no auth", "POST", R("po_all"), who="none", route=r))
    add(C("receive read key refused", "POST", R("po_all"), who="key_read", route=r))
    add(C("receive not found", "POST", f"{P}/nope/receive", route=r))
    add(C("receive foreign", "POST", R("foreign_po"), route=r))
    add(C("receive scoped out of scope", "POST", R("po_all"), who="analyst", scope=["Norte"], route=r))
    add(C("receive cancelled order", "POST", R("po_cancel"), route=r))
    add(C("receive no ordered lines", "POST", R("po_empty"), route=r))
    add(C("receive invalid json", "POST", R("po_all"), raw=b"{nope", route=r, vol={"ctx", "loc"}))
    add(C("receive body not an object", "POST", R("po_all"), body=[1], route=r))
    add(C("receive lines wrong shape", "POST", R("po_all"), body={"lines": "x", "received_at": 5}, route=r))
    add(C("receive line validation", "POST", R("po_all"),
          body={"lines": [{"sku": 1, "received_qty": -1}, 5, {}]}, route=r))
    add(C("receive bad date", "POST", R("po_all"), body={"received_at": "nope"}, route=r))
    add(C("receive date before the order", "POST", R("po_all"), body={"received_at": "2020-01-01"}, route=r))
    add(C("receive sku not in order", "POST", R("po_all"),
          body={"lines": [{"sku": "NOPE", "received_qty": 1}]}, route=r))
    add(C("receive rejected line sku", "POST", R("po_all"),
          body={"lines": [{"sku": "P-001", "received_qty": 1}]}, route=r))
    add(C("receive over pending", "POST", R("po_all"),
          body={"lines": [{"sku": "A1", "received_qty": 20.5}]}, route=r))
    add(C("receive over pending big", "POST", R("po_all"),
          body={"lines": [{"sku": "A1", "received_qty": 1234567.5}]}, route=r))
    add(C("receive sku in two warehouses", "POST", R("po_multi_wh"),
          body={"lines": [{"sku": "A1", "received_qty": 1}]}, route=r))
    add(C("receive empty lines is not_received", "POST", R("po_part"), body={"lines": []}, route=r))
    add(C("receive partial", "POST", R("po_part"), who="analyst",
          body={"lines": [{"sku": "A1", "received_qty": 7.5}], "received_at": "2026-10-03"}, route=r))
    add(C("receive partial again", "POST", R("po_part"),
          body={"lines": [{"sku": "A1", "received_qty": 12.5}, {"sku": "P-002", "received_qty": 5}],
                "received_at": "2026-10-04T12:30:00-05:00"}, route=r))
    add(C("receive complete order again", "POST", R("po_part"), route=r))
    add(C("receive everything, two spellings of one supplier", "POST", R("po_all"), who="analyst", route=r))
    add(C("receive creates rows and a warehouse", "POST", R("po_newrow"),
          body={"received_at": "2026-10-05T08:00:00Z"}, route=r))
    add(C("receive all in a second order", "POST", R("po_multi_wh"),
          body={"received_at": "20261005T101500.5+0530"}, route=r))
    add(C("receive week date", "POST", R("po_dates"),
          body={"lines": [{"sku": "A1", "received_qty": 1}], "received_at": "2026-W40-3"}, route=r))
    add(C("receive naive datetime with micros", "POST", R("po_dates"),
          body={"lines": [{"sku": "A1", "received_qty": 2}], "received_at": "2026-10-05 10:15:30.123456789"},
          route=r))
    add(C("receive text quantity", "POST", R("po_dates"),
          body={"lines": [{"sku": "A1", "received_qty": "3.5"}]}, route=r))
    add(C("receive empty received_at", "POST", R("po_dates"),
          body={"lines": [{"sku": "A1", "received_qty": 1}], "received_at": ""}, route=r))

    # ── transfers ───────────────────────────────────────────────────────────
    r = "POST /inventory/transfers"
    ok_items = [{"sku": "A1", "qty": 1}]
    add(C("transfer create", "POST", T, who="analyst", route=r, save={"tr1": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte",
                "items": [{"sku": "A1", "qty": 5}, {"sku": "A2", "qty": 2.5}, {"sku": "A1", "qty": 1}],
                "notes": "w3 transfer"}))
    add(C("transfer create other lane", "POST", T, route=r, save={"tr2": "data.id"},
          body={"from_warehouse": "Norte", "to_warehouse": "Sur",
                "items": [{"sku": "M1", "qty": 3}, {"sku": "A1", "qty": 10}]}))
    add(C("transfer create for the loss", "POST", T, route=r, save={"tr3": "data.id"},
          body={"from_warehouse": "Sur", "to_warehouse": "principal",
                "items": [{"sku": "SUR1", "qty": 6}, {"sku": "P-003", "qty": 4}]}))
    add(C("transfer create insufficient", "POST", T, route=r,
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A2", "qty": 1234567}]}))
    add(C("transfer create sku not at origin", "POST", T, route=r,
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "B1", "qty": 1}]}))
    add(C("transfer create same warehouse", "POST", T, route=r,
          body={"from_warehouse": "Norte", "to_warehouse": " Norte ", "items": ok_items}))
    add(C("transfer create unknown warehouse", "POST", T, route=r,
          body={"from_warehouse": "Nowhere", "to_warehouse": "Norte", "items": ok_items}))
    add(C("transfer create unknown destination", "POST", T, route=r,
          body={"from_warehouse": "Norte", "to_warehouse": "Nowhere", "items": ok_items}))
    add(C("transfer create wrong case is not canonical here", "POST", T, route=r,
          body={"from_warehouse": "norte", "to_warehouse": "Sur", "items": ok_items}))
    add(C("transfer create blank names", "POST", T, route=r,
          body={"from_warehouse": "  ", "to_warehouse": "Sur", "items": ok_items}))
    add(C("transfer create no items", "POST", T, route=r,
          body={"from_warehouse": "Norte", "to_warehouse": "Sur", "items": []}))
    add(C("transfer create blank sku", "POST", T, route=r,
          body={"from_warehouse": "Norte", "to_warehouse": "Sur", "items": [{"sku": "  ", "qty": 1}]}))
    add(C("transfer create validation", "POST", T, route=r,
          body={"from_warehouse": 1, "items": [{"sku": 5, "qty": 0}, "x"], "notes": "n" * 2001}))
    add(C("transfer create missing items", "POST", T, route=r, body={"from_warehouse": "a", "to_warehouse": "b"}))
    add(C("transfer create viewer denied", "POST", T, who="viewer", route=r,
          body={"from_warehouse": "Norte", "to_warehouse": "Sur", "items": ok_items}))
    add(C("transfer create no auth", "POST", T, who="none", route=r, body={}))
    add(C("transfer create scoped origin out of scope", "POST", T, who="analyst", scope=["Sur"], route=r,
          body={"from_warehouse": "Norte", "to_warehouse": "Sur", "items": ok_items}))

    r = "GET /inventory/transfers"
    add(C("transfer list", "GET", T, route=r))
    add(C("transfer list status", "GET", f"{T}?status=in_transit", route=r))
    add(C("transfer list unknown status", "GET", f"{T}?status=nope", route=r))
    add(C("transfer list scoped either end", "GET", T, who="analyst", scope=["Sur"], route=r))
    add(C("transfer list viewer", "GET", T, who="viewer", route=r))
    add(C("transfer list no auth", "GET", T, who="none", route=r))

    def X(k, a):
        return f"{T}/{{{k}}}/{a}"

    r = "POST /inventory/transfers/{id}/receive"
    add(C("transfer receive viewer denied", "POST", X("tr1", "receive"), who="viewer", body={}, route=r))
    add(C("transfer receive no body", "POST", X("tr1", "receive"), route=r))
    add(C("transfer receive lines wrong", "POST", X("tr1", "receive"), body={"lines": [1, "x"]}, route=r))
    add(C("transfer receive lines not a list", "POST", X("tr1", "receive"), body={"lines": 5}, route=r))
    add(C("transfer receive scoped out of scope", "POST", X("tr1", "receive"), who="analyst",
          scope=["principal"], body={}, route=r))
    add(C("transfer receive not found", "POST", f"{T}/nope/receive", body={}, route=r))
    add(C("transfer receive sku not in it", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "ZZ", "received_qty": 1}]}, route=r))
    add(C("transfer receive over outstanding", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "A2", "received_qty": 99.5}]}, route=r))
    add(C("transfer receive text quantity", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "A2", "received_qty": "abc"}]}, route=r))
    add(C("transfer receive list quantity", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "A2", "received_qty": [1]}]}, route=r))
    add(C("transfer receive negative", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "A2", "received_qty": -1}]}, route=r))
    add(C("transfer receive nothing", "POST", X("tr1", "receive"),
          body={"lines": [{"sku": "A2", "received_qty": 0}]}, route=r))
    add(C("transfer receive partial", "POST", X("tr1", "receive"), who="analyst",
          body={"lines": [{"sku": "A2", "received_qty": "1.5"}]}, route=r))
    add(C("transfer cancel after a receipt", "POST", X("tr1", "cancel"),
          route="POST /inventory/transfers/{id}/cancel"))
    add(C("transfer receive the rest", "POST", X("tr1", "receive"), body={}, route=r))
    add(C("transfer receive a received one", "POST", X("tr1", "receive"), body={}, route=r))
    add(C("transfer receive creates the row at destination", "POST", X("tr2", "receive"), body={}, route=r))

    r = "POST /inventory/transfers/{id}/cancel"
    add(C("transfer cancel viewer denied", "POST", X("tr3", "cancel"), who="viewer", route=r))
    add(C("transfer cancel scoped out of scope", "POST", X("tr3", "cancel"), who="analyst",
          scope=["principal"], route=r))
    add(C("transfer cancel not found", "POST", f"{T}/nope/cancel", route=r))
    rc = "POST /inventory/transfers/{id}/close"
    add(C("transfer close an in-transit one", "POST", X("tr3", "close"), route=rc))
    add(C("transfer receive partial for a loss", "POST", X("tr3", "receive"),
          body={"lines": [{"sku": "SUR1", "received_qty": 2}]}, route="POST /inventory/transfers/{id}/receive"))
    add(C("transfer close with loss", "POST", X("tr3", "close"), who="analyst", route=rc))
    add(C("transfer close again", "POST", X("tr3", "close"), route=rc))
    add(C("transfer close viewer denied", "POST", X("tr3", "close"), who="viewer", route=rc))
    add(C("transfer cancel a closed one", "POST", X("tr3", "cancel"), route=r))
    add(C("transfer create to cancel", "POST", T, route="POST /inventory/transfers", save={"tr4": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Sur",
                "items": [{"sku": "A1", "qty": 4}, {"sku": "P-001", "qty": 1}]}))
    add(C("transfer cancel", "POST", X("tr4", "cancel"), who="analyst", route=r))
    add(C("transfer cancel again", "POST", X("tr4", "cancel"), route=r))
    add(C("transfer list at the end", "GET", T, route="GET /inventory/transfers"))

    # ── shrinkage ───────────────────────────────────────────────────────────
    r = "POST /inventory/shrinkage"
    base = {"sku": "A1", "quantity": 1, "reason": "gift"}
    add(C("shrinkage record", "POST", H, who="analyst", route=r,
          body={"sku": "A1", "quantity": 2, "reason": "breakage", "notes": "caja"}))
    add(C("shrinkage canonical warehouse and date", "POST", H, route=r,
          body={**base, "quantity": 1.25, "warehouse": " norte ", "occurred_at": "2026-10-02T09:00:00-06:00"}))
    add(C("shrinkage without a cost", "POST", H, route=r, body={"sku": "A2", "quantity": 1, "reason": "expiry"}))
    add(C("shrinkage invalid reason", "POST", H, route=r, body={**base, "reason": "theft"}))
    add(C("shrinkage more than stock", "POST", H, route=r, body={"sku": "A2", "quantity": 1e6, "reason": "gift"}))
    add(C("shrinkage unknown sku", "POST", H, route=r, body={**base, "sku": "NOPE"}))
    add(C("shrinkage sku in another warehouse", "POST", H, route=r,
          body={"sku": "A2", "quantity": 1, "reason": "gift", "warehouse": "Sur"}))
    add(C("shrinkage bad date", "POST", H, route=r, body={**base, "occurred_at": "yesterday"}))
    add(C("shrinkage zero quantity", "POST", H, route=r, body={**base, "quantity": 0}))
    add(C("shrinkage validation", "POST", H, route=r, body={"sku": 3, "quantity": "x"}))
    add(C("shrinkage viewer denied", "POST", H, who="viewer", route=r, body=base))
    add(C("shrinkage read key refused", "POST", H, who="key_read", route=r, body=base))
    add(C("shrinkage write key", "POST", H, who="key_write", route=r, body=base))
    add(C("shrinkage scoped out of scope", "POST", H, who="analyst", scope=["Norte"], route=r,
          body={"sku": "A2", "quantity": 1, "reason": "gift"}))
    r = "GET /inventory/shrinkage"
    add(C("shrinkage list", "GET", H, route=r))
    add(C("shrinkage list by sku", "GET", f"{H}?sku=A1&limit=2", route=r))
    add(C("shrinkage list limit invalid", "GET", f"{H}?limit=0", route=r))
    add(C("shrinkage list scoped", "GET", H, who="analyst", scope=["Norte"], route=r))
    add(C("shrinkage list no auth", "GET", H, who="none", route=r))
    rr = "GET /inventory/shrinkage/reasons"
    add(C("shrinkage reasons", "GET", f"{H}/reasons", route=rr))
    add(C("shrinkage reasons viewer", "GET", f"{H}/reasons", who="viewer", route=rr))
    add(C("shrinkage reasons no auth", "GET", f"{H}/reasons", who="none", route=rr))
    return cs


# ── 2026-11 additions: what Python gained after the first port ──────────────

def _entity(**by_name):
    """A `prepare` hook: set (or clear) the legal entity of warehouses on this side."""
    def run(side, db):
        cur = db.cursor()
        for name, entity in by_name.items():
            cur.execute("UPDATE warehouses SET legal_entity = %s WHERE tenant_id = %s AND name = %s",
                        (entity, side.fx.tenant_id, name))
    return run


def _account(who="analyst", status=None, role=None):
    """A `prepare` hook: change the stored status / role of this side's analyst (or viewer).
    The analyst is also put back to `analyst` when the viewer is the subject, so each case starts clean."""
    def run(side, db):
        cur = db.cursor()
        uid = side.fx.analyst_id if who == "analyst" else side.fx.viewer_id
        if status is not None:
            cur.execute("UPDATE users SET status = %s WHERE id = %s", (status, uid))
        if role is not None:
            cur.execute("UPDATE users SET role = %s WHERE id = %s", (role, uid))
        if who == "viewer":
            cur.execute("UPDATE users SET status = 'active', role = 'analyst' WHERE id = %s", (side.fx.analyst_id,))
    return run


def _sql(statement, *params):
    """A `prepare` hook running one statement scoped to this side's tenant (`%(t)s`)."""
    def run(side, db):
        db.cursor().execute(statement, {"t": side.fx.tenant_id, **dict(enumerate(params))})
    return run


def build_cases_r4(C) -> list:
    cs: list = []
    add = cs.append
    S = f"{API}/inventory/stock"
    P = f"{API}/inventory/po"
    T = f"{API}/inventory/transfers"

    # ── stock: new fields and the PUT target warehouse ──────────────────────
    r = "PUT /inventory/stock/{sku}"
    add(C("put service level", "PUT", f"{S}/A2", who="analyst", route=r,
          body={"current_stock": 11, "service_level": 0.99}))
    for bad in (0, 1, 1.5, -0.1, "abc", [0.5]):
        add(C(f"put service level out of range {bad!r}", "PUT", f"{S}/A2", route=r,
              body={"current_stock": 11, "service_level": bad}))
    add(C("put case pack and unit dimensions", "PUT", f"{S}/A2", route=r,
          body={"current_stock": 12, "case_pack": 24, "unit_volume_m3": 0.002, "unit_weight_kg": 1.5}))
    add(C("put case pack negative", "PUT", f"{S}/A2", route=r,
          body={"current_stock": 12, "case_pack": -1, "unit_volume_m3": -0.1, "unit_weight_kg": 2e9}))
    add(C("put no warehouse, sku in two", "PUT", f"{S}/A1", route=r, body={"current_stock": 90}))
    add(C("put no warehouse, sku in two (no principal)", "PUT", f"{S}/M1", route=r, body={"current_stock": 5}))
    add(C("put no warehouse, blank name", "PUT", f"{S}/M1", route=r, body={"current_stock": 5, "warehouse": "  "}))
    add(C("put no warehouse, sku only in another warehouse", "PUT", f"{S}/SUR1", route=r,
          body={"current_stock": 13, "notes": "sur only"}))
    add(C("put no warehouse, new sku goes to the default", "PUT", f"{S}/BRAND-NEW", who="analyst", route=r,
          body={"current_stock": 4, "supplier": "Zeta"}))
    add(C("put no warehouse, scoped to the one row it has", "PUT", f"{S}/A1", who="analyst", scope=["Norte"],
          route=r, body={"current_stock": 41}))
    add(C("put no warehouse, scoped with no row in scope", "PUT", f"{S}/A2", who="analyst", scope=["Norte"],
          route=r, body={"current_stock": 3}))
    add(C("put named warehouse is used as sent", "PUT", f"{S}/A1", route=r,
          body={"current_stock": 99, "warehouse": "norte"}))
    r = "PATCH /inventory/stock/{sku}"
    add(C("patch service level", "PATCH", f"{S}/A2", who="analyst", route=r, body={"service_level": 0.9}))
    add(C("patch service level one", "PATCH", f"{S}/A2", route=r, body={"service_level": 1}))
    add(C("patch case pack and dimensions", "PATCH", f"{S}/SUR1", route=r,
          body={"case_pack": 6, "unit_volume_m3": 0.5, "unit_weight_kg": 0}))
    add(C("patch dimensions invalid", "PATCH", f"{S}/SUR1", route=r,
          body={"case_pack": "x", "unit_volume_m3": -1}))

    # ── reception leaves its stock outcome; undoing it removes it ───────────
    r = "POST /inventory/po/{id}/unreceive"
    add(C("unreceive an order received here (drops its stock events)", "POST", f"{P}/{{po_part}}/unreceive",
          route=r))
    add(C("receive again after the undo", "POST", f"{P}/{{po_part}}/receive", route="POST /inventory/po/{id}/receive",
          body={"lines": [{"sku": "A1", "received_qty": 20}], "received_at": "2026-10-06"}))

    # ── transfers between legal entities ────────────────────────────────────
    rc = "POST /inventory/transfers"
    ent = _entity(principal="Acme SA", Norte="Beta SRL", Sur=None)
    add(C("transfer between entities waits for approval", "POST", T, route=rc, save={"tp1": "data.id"},
          prepare=ent, who="analyst",
          body={"from_warehouse": "principal", "to_warehouse": "Norte",
                "items": [{"sku": "A1", "qty": 5}, {"sku": "A2", "qty": 2}], "notes": "r4 pending"}))
    add(C("transfer between entities, insufficient stock is refused up front", "POST", T, route=rc,
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A2", "qty": 1234567}]}))
    add(C("transfer to a warehouse with no entity sends at once", "POST", T, route=rc, save={"tp_now": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Sur", "items": [{"sku": "A1", "qty": 1}],
                "notes": "r4 no entity"}))
    add(C("transfer between warehouses of the same entity (case-insensitive) sends at once", "POST", T,
          route=rc, prepare=_entity(Sur="beta srl"), save={"tp_same": "data.id"},
          body={"from_warehouse": "Norte", "to_warehouse": "Sur", "items": [{"sku": "M1", "qty": 1}],
                "notes": "r4 same entity"}))
    add(C("transfer list pending", "GET", f"{T}?status=pending_approval", route="GET /inventory/transfers"))
    add(C("transfer receive a pending one", "POST", f"{T}/{{tp1}}/receive", body={},
          route="POST /inventory/transfers/{id}/receive"))
    add(C("transfer close a pending one", "POST", f"{T}/{{tp1}}/close", route="POST /inventory/transfers/{id}/close"))

    ra = "POST /inventory/transfers/{id}/approve"
    add(C("approve analyst denied", "POST", f"{T}/{{tp1}}/approve", who="analyst", body={}, route=ra))
    add(C("approve viewer denied", "POST", f"{T}/{{tp1}}/approve", who="viewer", body={}, route=ra))
    add(C("approve no auth", "POST", f"{T}/{{tp1}}/approve", who="none", route=ra))
    add(C("approve read key refused", "POST", f"{T}/{{tp1}}/approve", who="key_read", route=ra))
    add(C("approve not found", "POST", f"{T}/nope/approve", route=ra))
    add(C("approve comment too long", "POST", f"{T}/{{tp1}}/approve", body={"comment": "c" * 501}, route=ra))
    add(C("approve comment wrong type", "POST", f"{T}/{{tp1}}/approve", body={"comment": 5}, route=ra))
    add(C("approve body not an object", "POST", f"{T}/{{tp1}}/approve", body=[1], route=ra))
    add(C("approve invalid json", "POST", f"{T}/{{tp1}}/approve", raw=b"{nope", route=ra, vol={"ctx", "loc"}))
    add(C("approve an in-transit one", "POST", f"{T}/{{tp_now}}/approve", route=ra))
    add(C("approve with a comment", "POST", f"{T}/{{tp1}}/approve", body={"comment": "ok, go"}, route=ra))
    add(C("approve again", "POST", f"{T}/{{tp1}}/approve", route=ra))
    add(C("transfer create to approve without stock", "POST", T, route=rc, save={"tp2": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A2", "qty": 6}],
                "notes": "r4 starved"}))
    add(C("sell the stock meanwhile", "PATCH", f"{S}/A2", route="PATCH /inventory/stock/{sku}",
          body={"current_stock": 1, "warehouse": "principal"}))
    add(C("approve refuses when the stock is gone", "POST", f"{T}/{{tp2}}/approve", route=ra))
    add(C("transfer create to reject", "POST", T, route=rc, save={"tp3": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A1", "qty": 2}],
                "notes": "r4 rejected"}))

    rr = "POST /inventory/transfers/{id}/reject"
    add(C("reject analyst denied", "POST", f"{T}/{{tp3}}/reject", who="analyst", body={}, route=rr))
    add(C("reject viewer denied", "POST", f"{T}/{{tp3}}/reject", who="viewer", body={}, route=rr))
    add(C("reject not found", "POST", f"{T}/nope/reject", route=rr))
    add(C("reject comment too long", "POST", f"{T}/{{tp3}}/reject", body={"comment": "c" * 501}, route=rr))
    add(C("reject with a comment", "POST", f"{T}/{{tp3}}/reject", body={"comment": "not this month"}, route=rr))
    add(C("reject again", "POST", f"{T}/{{tp3}}/reject", route=rr))
    add(C("approve a rejected one", "POST", f"{T}/{{tp3}}/approve", route=ra))
    add(C("cancel a rejected one", "POST", f"{T}/{{tp3}}/cancel", route="POST /inventory/transfers/{id}/cancel"))
    add(C("transfer create to cancel while pending", "POST", T, route=rc, save={"tp4": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A1", "qty": 3}],
                "notes": "r4 cancelled"}))
    add(C("cancel a pending one (nothing is credited back)", "POST", f"{T}/{{tp4}}/cancel", who="analyst",
          route="POST /inventory/transfers/{id}/cancel"))
    add(C("cancel it again", "POST", f"{T}/{{tp4}}/cancel", route="POST /inventory/transfers/{id}/cancel"))
    add(C("approve a cancelled one", "POST", f"{T}/{{tp4}}/approve", route=ra))

    # ── reversal ────────────────────────────────────────────────────────────
    rv = "POST /inventory/transfers/{id}/reverse"
    add(C("reverse analyst denied", "POST", f"{T}/{{tp1}}/reverse", who="analyst", body={"reason": "x"}, route=rv))
    add(C("reverse viewer denied", "POST", f"{T}/{{tp1}}/reverse", who="viewer", body={"reason": "x"}, route=rv))
    add(C("reverse no auth", "POST", f"{T}/{{tp1}}/reverse", who="none", route=rv))
    add(C("reverse without a body", "POST", f"{T}/{{tp1}}/reverse", route=rv))
    add(C("reverse without a reason", "POST", f"{T}/{{tp1}}/reverse", body={}, route=rv))
    add(C("reverse reason too long", "POST", f"{T}/{{tp1}}/reverse", body={"reason": "r" * 501}, route=rv))
    add(C("reverse reason empty", "POST", f"{T}/{{tp1}}/reverse", body={"reason": ""}, route=rv))
    add(C("reverse reason blank", "POST", f"{T}/{{tp1}}/reverse", body={"reason": "   \t "}, route=rv))
    add(C("reverse not found", "POST", f"{T}/nope/reverse", body={"reason": "x"}, route=rv))
    add(C("reverse one still in transit", "POST", f"{T}/{{tp1}}/reverse", body={"reason": "too early"}, route=rv))
    add(C("receive the approved transfer", "POST", f"{T}/{{tp1}}/receive", body={},
          route="POST /inventory/transfers/{id}/receive"))
    add(C("reverse a received transfer, spaces in the reason are collapsed", "POST", f"{T}/{{tp1}}/reverse", who="admin",
          body={"reason": "  spaced   out  reason "}, route=rv))
    add(C("reverse a reversed one", "POST", f"{T}/{{tp1}}/reverse", body={"reason": "again"}, route=rv))
    add(C("cancel a reversed one", "POST", f"{T}/{{tp1}}/cancel", route="POST /inventory/transfers/{id}/cancel"))
    add(C("transfer create to reverse partly", "POST", T, route=rc, save={"tp5": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte",
                "items": [{"sku": "A1", "qty": 4}, {"sku": "P-003", "qty": 2}], "notes": "r4 partial"}))
    add(C("approve it", "POST", f"{T}/{{tp5}}/approve", route=ra))
    add(C("receive part of it", "POST", f"{T}/{{tp5}}/receive", body={"lines": [{"sku": "A1", "received_qty": 1}]},
          route="POST /inventory/transfers/{id}/receive"))
    add(C("reverse a partly received transfer", "POST", f"{T}/{{tp5}}/reverse", body={"reason": "wrong lane"},
          route=rv))
    add(C("transfer create to lose the destination stock", "POST", T, route=rc, save={"tp6": "data.id"},
          body={"from_warehouse": "principal", "to_warehouse": "Norte", "items": [{"sku": "A1", "qty": 2}],
                "notes": "r4 gone"}))
    add(C("approve the last one", "POST", f"{T}/{{tp6}}/approve", route=ra))
    add(C("receive the last one", "POST", f"{T}/{{tp6}}/receive", body={},
          route="POST /inventory/transfers/{id}/receive"))
    add(C("destination stock is sold", "PATCH", f"{S}/A1", route="PATCH /inventory/stock/{sku}",
          body={"current_stock": 0, "warehouse": "Norte"}))
    add(C("reverse refuses when the destination no longer has the units", "POST", f"{T}/{{tp6}}/reverse",
          body={"reason": "late"}, route=rv))
    add(C("destination restocked", "PATCH", f"{S}/A1", route="PATCH /inventory/stock/{sku}",
          body={"current_stock": 50, "warehouse": "Norte"}))
    add(C("origin row removed before the reversal", "POST", f"{T}/{{tp6}}/reverse", route=rv,
          prepare=_sql("DELETE FROM inventory_stock WHERE tenant_id = %(t)s AND sku = 'A1' AND warehouse = 'principal'"),
          body={"reason": "origin gone"}))
    add(C("list after the reversals", "GET", T, route="GET /inventory/transfers"))
    add(C("legal entities cleared", "GET", f"{T}?status=reversed", route="GET /inventory/transfers",
          prepare=_entity(principal=None, Norte=None, Sur=None)))

    # ── the account behind a token is read on every request ─────────────────
    ra_ = "GET /inventory/stock"
    add(C("a deactivated account is refused at once", "GET", S, who="analyst", route=ra_,
          prepare=_account(status="inactive")))
    add(C("a deactivated account cannot write either", "PATCH", f"{S}/A2", who="analyst",
          route="PATCH /inventory/stock/{sku}", body={"notes": "x"}))
    add(C("a pending account is refused", "GET", S, who="viewer", route=ra_,
          prepare=_account(who="viewer", status="pending_confirmation")))
    add(C("a demoted analyst writes as the viewer it now is", "PATCH", f"{S}/A2", who="analyst",
          route="PATCH /inventory/stock/{sku}", body={"notes": "x"},
          prepare=_account(status="active", role="viewer")))
    add(C("a promoted viewer writes as the analyst it now is", "PATCH", f"{S}/A2", who="viewer",
          route="PATCH /inventory/stock/{sku}", body={"notes": "promoted"},
          prepare=_account(who="viewer", status="active", role="analyst")))
    add(C("accounts back to normal", "GET", S, who="analyst", route=ra_,
          prepare=_account(who="viewer", status="active", role="viewer")))
    return cs
