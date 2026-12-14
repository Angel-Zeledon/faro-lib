"""Schema for the purchase-order lifecycle fixes (supply-chain program, task 8).

Every statement is idempotent (IF NOT EXISTS), so a re-run on a migrated
database is a no-op.

* `inventory_po_items.short_closed_qty` — units the buyer stopped waiting for
  when they closed the balance of a part-received order ("Cerrar saldo",
  `po_close_balance_service`). NULL = the line was never short-closed.
* `inventory_po_log.balance_closed_at` / `balance_closed_by` — when and by whom
  the order's remaining balance was closed.
* `suppliers.over_delivery_tolerance_pct` — how much more than ordered a
  reception may book for this supplier, in percent. NULL = not declared; the
  reception then applies 0 % (today's behaviour), labelled `default`.
* Indexes for the reads that scanned whole tables: the open-order lines
  `service.incoming_split` reads on every status load, the audit lookups by
  (action, resource) the alert de-duplication does, and the case-insensitive
  supplier-name lookups.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("add_po_items_short_closed_qty",
     "ALTER TABLE inventory_po_items ADD COLUMN IF NOT EXISTS short_closed_qty "
     "DOUBLE PRECISION CHECK (short_closed_qty IS NULL OR short_closed_qty >= 0)"),
    ("add_po_log_balance_closed_at",
     "ALTER TABLE inventory_po_log ADD COLUMN IF NOT EXISTS balance_closed_at TIMESTAMPTZ"),
    ("add_po_log_balance_closed_by",
     "ALTER TABLE inventory_po_log ADD COLUMN IF NOT EXISTS balance_closed_by TEXT"),
    ("add_suppliers_over_delivery_tolerance_pct",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS over_delivery_tolerance_pct "
     "DOUBLE PRECISION CHECK (over_delivery_tolerance_pct IS NULL "
     "OR (over_delivery_tolerance_pct >= 0 AND over_delivery_tolerance_pct <= 100))"),
    # Open orders only: incoming_split, the overdue list and the reception
    # nudge read POs that can still take goods in, never the full history.
    ("create_po_log_open_idx",
     "CREATE INDEX IF NOT EXISTS po_log_open_idx ON inventory_po_log (tenant_id) "
     "WHERE cancelled_at IS NULL AND reception_status IN ('pending', 'partial', 'not_received')"),
    ("create_po_items_ordered_idx",
     "CREATE INDEX IF NOT EXISTS po_items_ordered_idx ON inventory_po_items (po_log_id) "
     "WHERE status IN ('approved', 'modified')"),
    ("create_activity_logs_action_resource_idx",
     "CREATE INDEX IF NOT EXISTS activity_logs_action_resource_idx "
     "ON activity_logs (tenant_id, action, resource)"),
    ("create_suppliers_lower_name_idx",
     "CREATE INDEX IF NOT EXISTS suppliers_lower_name_idx ON suppliers (tenant_id, LOWER(name))"),
    ("create_slto_lower_supplier_idx",
     "CREATE INDEX IF NOT EXISTS slto_lower_supplier_idx "
     "ON supplier_lead_time_obs (tenant_id, LOWER(supplier))"),
]
