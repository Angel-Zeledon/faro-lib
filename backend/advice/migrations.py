"""Schema for the advice cache (see `backend/advice/cache.py`).

* `ai_advice_cache`: the last advice written for one tenant, one scope
  (`account` for the purchasing panel and the digest, `sku:<session>:<sku>` for
  a product's explanation) and one language. `evidence_hash` is a hash of every
  fact the advice was built from: a page view whose facts hash the same reads
  this row instead of calling the model again. One row per key, overwritten, so
  the table never grows past (scopes x languages) per tenant.

Derived data only — erasing it loses nothing but a model call.
"""

MIGRATIONS: list[tuple[str, str]] = [
    ("create_ai_advice_cache",
     """CREATE TABLE IF NOT EXISTS ai_advice_cache (
         tenant_id      TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         scope          TEXT NOT NULL,
         language       TEXT NOT NULL,
         evidence_hash  TEXT NOT NULL,
         source         TEXT NOT NULL,
         payload        JSONB NOT NULL,
         created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         PRIMARY KEY (tenant_id, scope, language)
     )"""),
]
