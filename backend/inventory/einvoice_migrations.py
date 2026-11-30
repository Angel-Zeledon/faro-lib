"""Schema for supplier electronic invoices (see `einvoice_service.py`).

Additive only. A company that never imports an invoice has an empty table and a
NULL `suppliers.tax_id`: nothing in the product reads either of them.

* `supplier_invoices` — one row per imported invoice. The parsed document is
  kept as JSON (the draft is recomputed from it against the CURRENT state of the
  orders, so a draft never goes stale). Two unique indexes make the same
  invoice impossible to take in twice: the SHA-256 of the file, and the
  document's own identity (CFDI UUID / NF-e access key / DTE issuer+type+folio).
  Confirmed rows are kept for good; a draft can be discarded.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("add_suppliers_tax_id",
     "ALTER TABLE suppliers ADD COLUMN IF NOT EXISTS tax_id TEXT"),
    ("create_supplier_invoices",
     """CREATE TABLE IF NOT EXISTS supplier_invoices (
         id              TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id       TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         format          TEXT NOT NULL,
         file_sha256     TEXT NOT NULL,
         document_key    TEXT NOT NULL,
         invoice_number  TEXT,
         supplier_tax_id TEXT,
         supplier_name   TEXT,
         issue_date      TEXT,
         currency        TEXT,
         total           FLOAT,
         parsed          JSONB NOT NULL,
         status          TEXT NOT NULL DEFAULT 'draft',
         po_log_id       TEXT,
         supplier_id     TEXT,
         applied         JSONB,
         created_by      TEXT NOT NULL,
         created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         confirmed_by    TEXT,
         confirmed_at    TIMESTAMPTZ
     )"""),
    ("create_supplier_invoices_sha_idx",
     "CREATE UNIQUE INDEX IF NOT EXISTS supplier_invoices_sha_idx "
     "ON supplier_invoices (tenant_id, file_sha256)"),
    ("create_supplier_invoices_key_idx",
     "CREATE UNIQUE INDEX IF NOT EXISTS supplier_invoices_key_idx "
     "ON supplier_invoices (tenant_id, document_key)"),
]
