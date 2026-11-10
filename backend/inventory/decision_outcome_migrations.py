"""Schema for scoring purchase DECISIONS against what happened (stability.md §17(b)).

`decision_outcomes.py` judges every ordered PO line against reality: did the
stock last until the order arrived, how many weeks of cover did it land on, and
did the supplier deliver within the lead time the plan assumed. Most of what
that needs was already being written — the recommendation of the day
(`inventory_recommendation_log`), the order (`inventory_po_log` / `_items`), the
stock levels (`inventory_snapshots`). Three things were not, and are recorded
from the moment this ships, never reconstructed:

* `inventory_recommendation_log.service_level` — the service level the day's
  recommendation PROMISED. `inventory_stock.service_level` holds only today's
  value, so an achieved rate compared against it would be compared against a
  promise nobody made at the time.
* `inventory_recommendation_log.abc_class` — the class the SKU was planned in
  that day (the semáforo recomputes it on every pass; it was never stored).
* `po_reception_stock_events` — the tenant-wide stock of each SKU immediately
  before and after each reception call. A stock snapshot is written at a
  reception, but it is per warehouse, dated by the server clock rather than by
  the (possibly back-dated) reception, and keeps no "before". "How many weeks of
  cover did this order land on" and "was the shelf empty when the truck came"
  are both read from here.

Additive. A tenant with no receptions has an empty table and two NULL columns.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("add_recommendation_log_service_level",
     "ALTER TABLE inventory_recommendation_log ADD COLUMN IF NOT EXISTS service_level FLOAT"),
    ("add_recommendation_log_abc_class",
     "ALTER TABLE inventory_recommendation_log ADD COLUMN IF NOT EXISTS abc_class TEXT"),
    ("create_po_reception_stock_events",
     """CREATE TABLE IF NOT EXISTS po_reception_stock_events (
         id              TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id       TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         po_log_id       TEXT NOT NULL REFERENCES inventory_po_log(id) ON DELETE CASCADE,
         sku             TEXT NOT NULL,
         received_qty    FLOAT NOT NULL,
         -- NULL when the SKU had no stock row in any warehouse before this
         -- reception: a product never stocked is not an empty shelf.
         stock_before    FLOAT,
         stock_after     FLOAT NOT NULL,
         received_at     TIMESTAMPTZ NOT NULL,
         completes_order BOOLEAN NOT NULL DEFAULT FALSE,
         created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_po_reception_stock_events_po_idx",
     "CREATE INDEX IF NOT EXISTS po_reception_stock_events_po_idx "
     "ON po_reception_stock_events (tenant_id, po_log_id)"),
]
