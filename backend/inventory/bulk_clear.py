"""Clear a company's stock or suppliers after a bad upload — and take it back.

Owner's request (2026-11-03): "there should be an option to clear the
inventory or the suppliers in case incorrect data was uploaded". Until now
the only way was one product or one supplier at a time.

Rules that make a bulk clear safe enough to offer:

* **Every clear can be undone.** The stock rows are copied WHOLE (`to_jsonb`
  of the row, so a column added next year is covered too) into
  `data_cleanups.payload` in the same transaction that deletes them; a restore
  rebuilds them with `jsonb_populate_recordset`. Suppliers are not deleted at
  all: they are deactivated (purchase orders keep pointing at them) and the
  restore reactivates exactly the ones this clear touched.
* **A restore never overwrites.** Stock uploaded after the clear wins
  (`ON CONFLICT DO NOTHING`); the answer says how many rows came back and how
  many were skipped, so nothing is silently half-restored.
* **One restore per clear.** A second one answers `cleanup_already_restored`.
* **Nothing else is touched.** Sessions, forecasts, purchase orders, receptions,
  per-SKU supplier links and rules stay; this clears what an upload writes.
"""
from __future__ import annotations

from typing import Optional

from backend.db.connection import query, query_one, transaction
from backend.errors import AppError

KINDS = ("inventory", "suppliers")



def _public(row: dict) -> dict:
    return {
        "id": row["id"], "kind": row["kind"], "row_count": row["row_count"],
        "created_at": row["created_at"], "created_by": row.get("created_by"),
        "restored_at": row.get("restored_at"), "restored_count": row.get("restored_count"),
        "skipped_count": row.get("skipped_count"),
    }


def confirm_matches(tenant_name: Optional[str], typed: Optional[str]) -> bool:
    """The person typed the company's name: the same check the whole-tenant
    erasure uses, so a misclick cannot empty a company."""
    norm = lambda s: " ".join((s or "").split()).casefold()
    return bool(norm(tenant_name)) and norm(tenant_name) == norm(typed)


def clear_inventory(tenant_id: str, user_id: str) -> dict:
    with transaction() as conn:
        snap = query_one(
            """SELECT COUNT(*)::int AS n,
                      COALESCE(jsonb_agg(to_jsonb(s)), '[]'::jsonb) AS rows
                 FROM inventory_stock s WHERE s.tenant_id = %s""",
            (tenant_id,), conn=conn,
        )
        if not snap["n"]:
            raise AppError("cleanup_nothing_to_clear", "There is no stock to clear.",
                           status_code=409, params={"kind": "inventory"})
        row = query_one(
            """INSERT INTO data_cleanups (tenant_id, kind, row_count, payload, created_by)
               VALUES (%s, 'inventory', %s, %s, %s) RETURNING *""",
            (tenant_id, snap["n"], _as_json(snap["rows"]), user_id), conn=conn,
        )
        query("DELETE FROM inventory_stock WHERE tenant_id = %s RETURNING 1", (tenant_id,), conn=conn)
    return _public(row)


def clear_suppliers(tenant_id: str, user_id: str) -> dict:
    with transaction() as conn:
        ids = [r["id"] for r in query(
            "SELECT id FROM suppliers WHERE tenant_id = %s AND active = TRUE ORDER BY id",
            (tenant_id,), conn=conn,
        )]
        if not ids:
            raise AppError("cleanup_nothing_to_clear", "There are no active suppliers to clear.",
                           status_code=409, params={"kind": "suppliers"})
        row = query_one(
            """INSERT INTO data_cleanups (tenant_id, kind, row_count, payload, created_by)
               VALUES (%s, 'suppliers', %s, %s, %s) RETURNING *""",
            (tenant_id, len(ids), _as_json(ids), user_id), conn=conn,
        )
        query(
            "UPDATE suppliers SET active = FALSE WHERE tenant_id = %s AND id = ANY(%s) RETURNING 1",
            (tenant_id, ids), conn=conn,
        )
    return _public(row)


def restore(tenant_id: str, cleanup_id: str, user_id: str) -> dict:
    with transaction() as conn:
        row = query_one(
            "SELECT * FROM data_cleanups WHERE id = %s AND tenant_id = %s FOR UPDATE",
            (cleanup_id, tenant_id), conn=conn,
        )
        if not row:
            raise AppError("cleanup_not_found", "That cleanup does not exist.", status_code=404)
        if row["restored_at"] is not None:
            raise AppError("cleanup_already_restored", "That cleanup was already undone.",
                           status_code=409)
        if row["kind"] == "inventory":
            # The plan's SKU ceiling, like every other stock write. Without it,
            # "clear → import a fresh 100 → restore the old 100" doubled a free
            # catalogue, and the cycle could repeat. Counted under the tenant
            # lock, on this transaction, for the rows that would be NEW.
            from backend.entitlements.service import enforce_limit, take_tenant_lock
            from backend.inventory import service as inv_svc
            take_tenant_lock(tenant_id, conn)
            existing = {(r["sku"], r["warehouse"]) for r in query(
                "SELECT sku, warehouse FROM inventory_stock WHERE tenant_id = %s",
                (tenant_id,), conn=conn)}
            incoming = {(r.get("sku"), r.get("warehouse")) for r in (row["payload"] or [])
                        if isinstance(r, dict)}
            # Distinct SKUs the tenant stocks nowhere yet (`count_stock`).
            adding = len(inv_svc.new_skus(existing, incoming - existing))
            if adding:
                enforce_limit(tenant_id, "max_skus",
                              inv_svc.count_stock(tenant_id, conn=conn), adding=adding, conn=conn)
            back = query(
                """INSERT INTO inventory_stock
                   SELECT * FROM jsonb_populate_recordset(NULL::inventory_stock, %s)
                   ON CONFLICT DO NOTHING RETURNING 1""",
                (_as_json(row["payload"]),), conn=conn,
            )
        else:
            back = query(
                """UPDATE suppliers SET active = TRUE
                    WHERE tenant_id = %s AND id = ANY(%s) AND active = FALSE RETURNING 1""",
                (tenant_id, list(row["payload"])), conn=conn,
            )
        restored = len(back)
        skipped = row["row_count"] - restored
        done = query_one(
            """UPDATE data_cleanups
                  SET restored_at = NOW(), restored_by = %s, restored_count = %s, skipped_count = %s
                WHERE id = %s RETURNING *""",
            (user_id, restored, skipped, cleanup_id), conn=conn,
        )
    return _public(done)


def recent(tenant_id: str, limit: int = 20) -> list[dict]:
    return [_public(r) for r in query(
        """SELECT * FROM data_cleanups WHERE tenant_id = %s
            ORDER BY created_at DESC LIMIT %s""",
        (tenant_id, limit),
    )]


def _as_json(value):
    from psycopg2.extras import Json
    return Json(value)
