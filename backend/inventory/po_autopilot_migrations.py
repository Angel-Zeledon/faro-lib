"""Schema for the purchasing autopilot (see `po_autopilot_service.py`).

Additive only: two new tables. The orders the autopilot writes are ordinary
`inventory_po_log` rows told apart by `source = 'autopilot'` (a value of an
existing free-text column), so no core table gains a column.
"""

MIGRATIONS: list[tuple[str, str]] = [
    # One rule per supplier. `max_order_total` is required: an autopilot with no
    # ceiling is the one configuration that can hurt a company overnight.
    # `approve_authority_id` is the administrator who last put (or kept) the
    # rule in `approve` mode: an approval written by the rule is recorded under
    # that person's name, and only while they are still an active admin.
    ("create_po_autopilot_rules",
     """CREATE TABLE IF NOT EXISTS po_autopilot_rules (
         id                    TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id             TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         supplier_id           TEXT NOT NULL,
         enabled               BOOLEAN NOT NULL DEFAULT FALSE,
         mode                  TEXT NOT NULL DEFAULT 'draft'
                               CHECK (mode IN ('draft', 'approve')),
         max_order_total       DOUBLE PRECISION NOT NULL CHECK (max_order_total > 0),
         min_receptions        INT NOT NULL DEFAULT 3 CHECK (min_receptions >= 0),
         require_within_budget BOOLEAN NOT NULL DEFAULT TRUE,
         approve_authority_id  TEXT,
         created_by            TEXT NOT NULL,
         updated_by            TEXT NOT NULL,
         created_at            TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         updated_at            TIMESTAMPTZ NOT NULL DEFAULT NOW()
     )"""),
    ("create_po_autopilot_rules_supplier_uniq",
     "CREATE UNIQUE INDEX IF NOT EXISTS po_autopilot_rules_supplier_uniq "
     "ON po_autopilot_rules (tenant_id, supplier_id)"),
    # One row per run, scheduled or requested. `summary` is what the run did and,
    # when it wrote nothing, why: the screen reads it so a quiet morning is
    # never mistaken for a run that never happened.
    ("create_po_autopilot_runs",
     """CREATE TABLE IF NOT EXISTS po_autopilot_runs (
         id           TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
         tenant_id    TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
         run_date     DATE NOT NULL,
         trigger      TEXT NOT NULL CHECK (trigger IN ('schedule', 'manual')),
         actor        TEXT NOT NULL,
         status       TEXT NOT NULL DEFAULT 'running'
                      CHECK (status IN ('running', 'completed', 'failed')),
         outcome      TEXT,
         summary      JSONB,
         started_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
         finished_at  TIMESTAMPTZ
     )"""),
    # The daily pass runs at most once per tenant per day, whatever restarts.
    ("create_po_autopilot_runs_daily_uniq",
     "CREATE UNIQUE INDEX IF NOT EXISTS po_autopilot_runs_daily_uniq "
     "ON po_autopilot_runs (tenant_id, run_date) WHERE trigger = 'schedule'"),
    # And never two at once for a tenant: both would read the same plan and
    # order the same goods twice.
    ("create_po_autopilot_runs_one_running",
     "CREATE UNIQUE INDEX IF NOT EXISTS po_autopilot_runs_one_running "
     "ON po_autopilot_runs (tenant_id) WHERE status = 'running'"),
    ("create_po_autopilot_runs_recent_idx",
     "CREATE INDEX IF NOT EXISTS po_autopilot_runs_recent_idx "
     "ON po_autopilot_runs (tenant_id, started_at DESC)"),
]
