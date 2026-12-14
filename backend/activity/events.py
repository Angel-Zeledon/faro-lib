"""
The single vocabulary of things StockAI tells the user it did, and why.

Before this module the activity log recorded almost nothing: one row for a
deleted session, one per API-key call, and one per scheduled send. Everything
else the product does — a training that failed at 3 a.m., a sync the data gate
refused, a ceiling that stopped a write, a purchase order that reached nobody,
an import that dropped 37 rows — happened in silence, and the only trace was a
line in a log file the tenant cannot read. The owner's instruction (2026-09-16)
is that the user should always know what happened AND why.

Three rules this module exists to enforce:

1. **One action name, declared once.** A typo'd action name would write a row
   nothing can ever read back, which is the silent failure this whole feature
   is meant to end. `record_event` refuses an action that is not declared here.

2. **Every event carries its WHY as a code, not as prose.** `reason` is an
   English identifier the frontend renders through `events.reason.<code>` with
   `reason_params` interpolated — the same contract as `AppError`. No Spanish
   in backend logic, and a translator can reorder the sentence.

3. **Severity decides where it surfaces, not whether it is recorded.**
   Everything is recorded. `critical` and `warning` reach the bell, because
   they need a decision; `info` is the history the activity screen shows. A
   bell that lists every successful import is a bell people stop reading, and
   an event that is only in a log file may as well not exist. Both failure
   modes are avoided by recording everything and routing by severity.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Optional

log = logging.getLogger(__name__)

# Severities, in the order the UI ranks them.
CRITICAL = "critical"   # something the user relies on is broken or wrong now
WARNING  = "warning"    # it still works, but it will stop or mislead soon
INFO     = "info"       # it worked; here is what happened

SEVERITIES = (CRITICAL, WARNING, INFO)

# Severities that reach the bell. The rest are history, not an interruption.
BELL_SEVERITIES = (CRITICAL, WARNING)


@dataclass(frozen=True)
class EventSpec:
    """One thing that can happen, and how it is presented.

    `kind` groups actions the user thinks of as one thing (a training that
    finished and one that failed are both "training"), so the UI can filter by
    kind without knowing every action name.

    `detail_keys` is a WHITELIST, for the same reason `alert_history` has one:
    the context blob is written by many call sites and must not start leaking
    whatever a future one puts in it. It is also the exact set of params the
    frontend's i18n string may interpolate, so a copy change and a payload
    change cannot drift apart unnoticed.
    """
    kind:        str
    severity:    str
    detail_keys: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.severity not in SEVERITIES:
            raise ValueError(f"unknown severity {self.severity!r}")


# ── The vocabulary ────────────────────────────────────────────────────────────
#
# Grouped by the question the user is asking when they look. Adding an entry
# here is half the work: `test_events_vocabulary.py` fails until the frontend
# catalogue has copy for the action and for every reason code it can carry.

EVENTS: dict[str, EventSpec] = {
    # ── Forecasting ──────────────────────────────────────────────────────────
    "training.completed": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("session_id", "session_name", "skus", "best_model", "period"),
    ),
    # Critical, not warning: every screen in the product reads the active
    # session. A training that failed overnight means the buyer opens the app
    # to yesterday's numbers, or to nothing at all, with no other signal.
    "training.failed": EventSpec(
        kind="training", severity=CRITICAL,
        detail_keys=("session_id", "session_name", "started_by"),
    ),
    "training.blocked": EventSpec(
        kind="training", severity=WARNING,
        detail_keys=("session_id", "session_name", "issues"),
    ),
    # Raised ONCE per degradation episode by the realised-accuracy tracker
    # (forecast_check/tracking.py): the forecast is doing materially worse
    # against sales that arrived after training than it did at training time.
    # A notification only; nothing retrains by itself.
    "forecast.accuracy_degraded": EventSpec(
        kind="training", severity=WARNING,
        detail_keys=("session_id", "session_name", "degradation_pct"),
    ),
    # A person changed what a product's forecast says for a period. Recorded
    # next to the immutable adjustment row so the activity feed answers "who
    # moved this number, and why" without opening the precision screen.
    "forecast.adjusted": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "adjustment", "adjustment_reason"),
    ),
    # A person marked a past period of a product as a one-off (excluded from the
    # baseline at the next training), or undid that mark.
    "forecast.spike_excluded": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "period", "spike_reason"),
    ),
    "forecast.spike_restored": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "period", "spike_reason"),
    ),
    # A person said a new product will sell like others (forecast by analogy),
    # or undid that statement.
    "forecast.analogy_defined": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "references"),
    ),
    "forecast.analogy_reverted": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "references"),
    ),
    # An administrator switched an optional module on or off (backend/modules/).
    "module.enabled": EventSpec(kind="account", severity=INFO, detail_keys=("module",)),
    "module.disabled": EventSpec(kind="account", severity=INFO, detail_keys=("module",)),
    # Optional module `quality` (backend/modules/quality/): production data in,
    # and runs the analysis found outside control limits or predicted above the
    # target scrap. The deviations reach the bell; nothing is e-mailed.
    "quality.dataset_imported": EventSpec(kind="data", severity=INFO, detail_keys=("dataset_name", "runs")),
    "quality.dataset_deleted": EventSpec(kind="data", severity=INFO, detail_keys=("dataset_name",)),
    "quality.deviations_found": EventSpec(kind="data", severity=WARNING, detail_keys=("dataset_name", "deviations")),
    # A data load (backend/contract/loads.py) was written to the company's data, or taken back.
    "data_load.applied": EventSpec(kind="data", severity=INFO, detail_keys=("entity", "rows")),
    "data_load.undone": EventSpec(kind="data", severity=INFO, detail_keys=("entity", "rows")),
    # Procurement module: a person confirmed a supplier quotation, or removed one.
    "procurement.quote_saved": EventSpec(kind="purchase", severity=INFO, detail_keys=("supplier", "lines")),
    "procurement.quote_deleted": EventSpec(kind="purchase", severity=INFO, detail_keys=("supplier", "lines")),
    # Optional pricing module (backend/modules/pricing/): what a person recorded or approved.
    "pricing.price_recorded": EventSpec(kind="data", severity=INFO, detail_keys=("sku", "price")),
    "pricing.competitor_prices_recorded": EventSpec(
        kind="data", severity=INFO, detail_keys=("competitor", "pricing_rows")),
    "pricing.recommendation_approved": EventSpec(kind="data", severity=INFO, detail_keys=("sku", "price")),
    "pricing.sale_price_written": EventSpec(kind="data", severity=INFO, detail_keys=("sku", "price")),
    "pricing.settings_changed": EventSpec(kind="account", severity=INFO, detail_keys=("pricing_option",)),
    "pricing.analysis_run": EventSpec(kind="data", severity=INFO, detail_keys=("pricing_rows",)),
    # Demand plan versions (inventory/demand_plan_service.py): a frozen plan and
    # its sign-off. A record and a measurement; none of these moves a purchase.
    "demand_plan.created": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "skus", "periods"),
    ),
    "demand_plan.submitted": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name",),
    ),
    "demand_plan.approved": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "decision_comment", "superseded"),
    ),
    "demand_plan.rejected": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "decision_comment"),
    ),
    "demand_plan.commented": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name",),
    ),
    # S&OP forecast consensus (routes in api/v1/consensus.py): a
    # function's adjustment of the statistical forecast, the tenant's rule, and
    # the sign-off of a frozen consensus. Unlike a demand plan, an APPROVED
    # consensus is read by planning (inventory/forecast_adjustment_service.py).
    "consensus.adjustment_submitted": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("sku", "function", "adjustment", "adjustment_reason"),
    ),
    "consensus.version_proposed": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "skus", "lines"),
    ),
    "consensus.version_approved": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "decision_comment", "superseded"),
    ),
    "consensus.version_rejected": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "decision_comment"),
    ),
    "consensus.version_withdrawn": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("plan_name", "decision_comment"),
    ),
    "consensus.rule_changed": EventSpec(
        kind="training", severity=INFO,
        detail_keys=("rule",),
    ),

    # ── Purchasing ───────────────────────────────────────────────────────────
    # Customer orders placed ahead of time, entered by a person. They move the
    # purchase recommendation, so who entered or closed one is recorded.
    "committed_demand.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "quantity", "delivery_date", "customer"),
    ),
    "committed_demand.imported": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("rows",),
    ),
    "committed_demand.changed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "status"),
    ),
    # The customer portal (api/v1/customer_portal.py): a private,
    # read-only link where a corporate customer sees their own commitments. The
    # tenant's acts carry the person's name; the customer's two answers are
    # recorded under the person who made the link, and never change a commitment.
    "customer_portal.link_created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer",),
    ),
    "customer_portal.link_revoked": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer",),
    ),
    "customer_portal.link_reopened": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer",),
    ),
    "customer_portal.link_updated": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer",),
    ),
    "customer_portal.promise_set": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "sku", "promised_date"),
    ),
    "customer_portal.received": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "sku"),
    ),
    # The customer says the date does not work: a person must read the comment
    # and decide, so it reaches the bell.
    "customer_portal.date_objected": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("customer", "sku", "delivery_date"),
    ),
    # Stock allocation among committed customers (advisory data): who
    # changed the customer priority order, who recorded reservations for a SKU
    # and how many units stayed short, and who released them. None of these
    # moves a stock row.
    "allocation.priorities_changed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customers",),
    ),
    "allocation.applied": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "reserved", "short"),
    ),
    "allocation.released": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "reservations"),
    ),
    # Blanket contracts: every save is a new revision, so the feed names who
    # created, revised, activated, closed or cancelled one.
    "supply_contract.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "lines", "revision", "status"),
    ),
    "supply_contract.revised": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "lines", "revision", "status"),
    ),
    "supply_contract.status_changed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "lines", "revision", "status"),
    ),
    # Recurring delivery schedules (api/v1/recurring_deliveries.py):
    # who created, edited, paused or cancelled a standing delivery instruction.
    "recurring_delivery.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "sku", "quantity", "frequency", "revision", "status"),
    ),
    "recurring_delivery.revised": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "sku", "quantity", "frequency", "revision", "status"),
    ),
    "recurring_delivery.status_changed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "sku", "quantity", "frequency", "revision", "status"),
    ),
    # A person renewed a contract: the next term was created as a new draft
    # contract (the detail renewed_from is the lineage it renews).
    "supply_contract.renewed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("customer", "lines", "revision", "status", "renewed_from"),
    ),
    # Raised by the daily pass (inventory/contract_renewal_alerts.py) at each
    # alert lead time before an ACTIVE contract's notice deadline / end date,
    # and once when it ended while still active. A warning: somebody has to
    # decide, and an expired contract the buyer still plans against is silent.
    "supply_contract.renewal_due": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("customer", "days_left", "lead_days", "expiry_date",
                     "notice_deadline", "auto_renew"),
    ),
    # Lots with expiry dates (inventory/lot_service.py). A person recorded,
    # changed or removed a lot by hand; receptions and imports record the lot
    # inside their own events.
    "inventory.lot_recorded": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "lot_code", "expiry_date", "quantity"),
    ),
    "inventory.lots_imported": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("rows",),
    ),
    "inventory.lot_removed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("sku", "lot_code", "expiry_date", "quantity"),
    ),
    # Raised by the daily pass at 30 and 7 days before a lot with stock left
    # expires, and once on/after its date. A warning: stock past its date
    # cannot be sold, and nobody opens the lot list every morning.
    "inventory.lot_expiring": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("sku", "lot_code", "expiry_date", "days_left", "lead_days", "quantity"),
    ),
    # Purchase budgets (inventory/purchase_budget_service.py): who set or changed
    # a cap, and every order that went past what a cap had left (with the reason
    # a person gave, when an administrator overrode a hard cap).
    # Exchange rates (api/v1/fx_rates.py): who entered, changed
    # or removed a rate that purchase totals and budget checks convert with.
    "currency_rate.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("currency", "rate", "effective_date"),
    ),
    "currency_rate.changed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("currency", "rate", "effective_date"),
    ),
    "currency_rate.deleted": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("currency", "rate", "effective_date"),
    ),
    "purchase_budget.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("budget_scope", "amount", "period"),
    ),
    "purchase_budget.revised": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("budget_scope", "amount", "period"),
    ),
    "purchase_budget.exceeded": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("budget_scope", "over_by", "override_reason", "reference"),
    ),
    "purchase_budget.override": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("budget_scope", "over_by", "override_reason", "reference"),
    ),
    "purchase.order_generated": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "lines", "value", "suppliers"),
    ),
    # The purchasing autopilot wrote an order on its own (po_autopilot_service).
    # Info: the order exists and can be cancelled like any other; the checks it
    # passed and the rule that wrote it travel with the event.
    "purchase.order_autopilot": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "lines", "value", "supplier", "autopilot_mode",
                     "autopilot_rule", "autopilot_checks", "autopilot_approval"),
    ),
    # One autopilot run. Info either way; when it wrote nothing, or held lines,
    # the reason says why so a quiet morning is never mistaken for a run that
    # did not happen.
    "purchase.autopilot_run": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("created", "autopilot_held"),
    ),
    "purchase.autopilot_run_failed": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("created", "autopilot_held"),
    ),
    "purchase.order_sent": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "sent", "skipped"),
    ),
    # The buyer believes the order is on its way. It is not.
    "purchase.order_not_sent": EventSpec(
        kind="purchase", severity=CRITICAL,
        detail_keys=("reference", "skipped"),
    ),
    # The supplier answered the confirmation link (inventory/po_confirmation_
    # service.py). Everything confirmed is history; a proposed change or a
    # declined line needs the buyer's decision, so it reaches the bell.
    "purchase.supplier_confirmed": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "supplier", "confirmed"),
    ),
    "purchase.supplier_changes_proposed": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference", "supplier", "confirmed", "changed", "declined"),
    ),
    # A person accepted a supplier's promised date: it now drives that order's
    # expected arrival. Recorded under their name, because it moves a decision.
    "purchase.supplier_change_accepted": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "supplier", "sku", "promised_date"),
    ),
    # A person booked a supplier's electronic invoice (XML) as the reception of
    # an order (inventory/einvoice_service.py); the reception itself is logged
    # separately as purchase.reception_recorded.
    "purchase.einvoice_received": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "invoice_number", "supplier", "prices_changed"),
    ),
    "purchase.supplier_link_reopened": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "supplier"),
    ),
    "purchase.supplier_link_revoked": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "supplier"),
    ),
    "purchase.reception_recorded": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "sku_count", "units", "warehouse"),
    ),
    # Reverses a reception: stock moved back out, a lead time un-learned.
    # Warning, not info — unlike a routine reception this is a correction of
    # something already acted on (the semáforo and the scorecard both moved on
    # the strength of the original reception), and the tenant should see it
    # without having to go looking in the plain history feed.
    "purchase.reception_undone": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference", "sku_count", "units", "warehouse"),
    ),
    # Reverses `sent_at`. Same reasoning as reception_undone: it un-anchors the
    # cash calendar, so it belongs on the bell, not only in the quiet feed.
    # (It no longer changes incoming stock: every open PO counts as on its way,
    # sent or not — see service.get_incoming_detail.)
    "purchase.order_unsent": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference",),
    ),
    # The buyer said the order's invoice is settled: it leaves the cash
    # calendar. Info — a routine bookkeeping step, like a reception.
    "purchase.order_paid": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference",),
    ),
    # Puts money back on the cash calendar, so it reaches the bell like every
    # other reversal.
    "purchase.order_unpaid": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference",),
    ),
    # The order is abandoned: its units stop counting as on the way, so the
    # semáforo may ask for them again. Warning, because every recommendation
    # for its SKUs moves on the strength of it.
    "purchase.order_cancelled": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference", "cancel_reason"),
    ),
    "purchase.order_uncancelled": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference",),
    ),
    # "Cerrar saldo": the remainder of a part-received order stops counting as
    # on the way (task 8), so the semáforo may ask for those units again.
    "purchase.order_balance_closed": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference", "units"),
    ),
    "purchase.order_balance_reopened": EventSpec(
        kind="purchase", severity=WARNING,
        detail_keys=("reference",),
    ),
    # The approval workflow (opt-in: only tenants with an approval rule ever
    # see these). Info on purpose: the approver is reached through the bell's
    # attention rows and an email, which are addressed to THEM; a tenant-wide
    # bell entry for every request would be noise for everyone else.
    "purchase.approval_requested": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "value"),
    ),
    # `on_behalf_of` names the approver a substitute stood in for (approval
    # delegation); absent when the approver decided for themselves.
    "purchase.approval_approved": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "value", "decision_comment", "on_behalf_of", "channel"),
    ),
    "purchase.approval_rejected": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "value", "decision_comment", "on_behalf_of", "channel"),
    ),
    # An approver named a substitute for a date range, or ended that early. The
    # actor is the delegator; `delegate` is the substitute's name.
    "approval_delegation.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("delegate", "starts_on", "ends_on"),
    ),
    "approval_delegation.revoked": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("delegate",),
    ),
    # Cost centers and approval chains (inventory/po_chain_service.py; the
    # management routes are api/v1/cost_centers.py). A chained order is approved only when its
    # LAST level approves; each earlier level is recorded here instead, so the
    # feed never says "approved" about an order that still waits for somebody.
    "purchase.approval_level_approved": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "value", "level", "decision_comment"),
    ),
    "purchase.order_cost_center_set": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "cost_center"),
    ),
    "cost_center.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("code", "cost_center_name"),
    ),
    "cost_center.updated": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("code", "cost_center_name", "active"),
    ),
    "approval_chain.created": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("chain_name", "levels"),
    ),
    "approval_chain.updated": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("chain_name", "levels", "active"),
    ),
    # `channel` (on approved / rejected above) is how the decision was taken:
    # absent for the app, `message` for a decision link in an email or WhatsApp
    # message.
    # Decision links (approve or reject from a message). Sent and revoked are
    # acts of a person on an order, so the trail shows them; the decision itself
    # is the approval_approved / approval_rejected event above.
    "purchase.approval_links_sent": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "count"),
    ),
    "purchase.approval_links_revoked": EventSpec(
        kind="purchase", severity=INFO,
        detail_keys=("reference", "count"),
    ),

    # ── Sales received by e-mail (backend/inbound_email/) ────────────────────
    "inbound_email.ingested": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("filename", "email"),
    ),
    # The file is stored but nobody has said which column is the date, the
    # product and the quantity of THIS file. Never guessed: the user confirms
    # the columns in the app.
    "inbound_email.needs_review": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("filename", "email"),
    ),
    # A teammate mailed a file and it was not taken (too big, unreadable,
    # over the plan's ceiling). Strangers never reach this: they are logged
    # and never answered.
    "inbound_email.rejected": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("filename", "email"),
    ),

    # ── Connected databases (SQL data sources) ──────────────────────────────
    # A scheduled retraining could not read its connected database, so it did
    # not train (rather than train on stale data). Critical: the forecast the
    # buyer reads tomorrow is the old one, and the only other trace was a row
    # in the schedule's history nobody opens.
    "data.sql_refresh_failed": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("source_name",),
    ),

    # ── Inventory sync from the customer's database (backend/inventory_sync/) ─
    # A clean run is history. A failure is a warning (the stock shown is the
    # last good sync, unchanged); the safety brake and a sync that has not
    # succeeded in twice its interval are critical — the buyer is reading
    # stock that may no longer be true.
    "inventory_sync.run_succeeded": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("profile_name", "created", "updated", "unchanged", "rejected"),
    ),
    "inventory_sync.run_failed": EventSpec(
        kind="data", severity=WARNING,
        # The error code travels in reason_params; a raw code is not a detail
        # a buyer can read.
        detail_keys=("profile_name",),
    ),
    "inventory_sync.braked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("profile_name",),
    ),
    "inventory_sync.stale": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("profile_name", "hours"),
    ),
    # A profile stopped and waits for a person (blocked: credentials, grants,
    # firewall, a too-large source; paused for schema drift). Raised once per
    # change of state, never per attempt.
    "inventory_sync.blocked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("profile_name",),
    ),
    # A ledger reconcile found our running balance and the source's SUM apart
    # (late, back-dated, edited or deleted movements) and applied the source.
    "inventory_sync.ledger_drift": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("profile_name", "keys_drifted"),
    ),
    # A profile that was failing or stopped works again.
    "inventory_sync.recovered": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("profile_name",),
    ),
    # Fields a person edited by hand that the source overwrote (the conflict
    # rule: the source wins for the fields a profile maps).
    "inventory_sync.manual_edits_overwritten": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("profile_name", "edits_replaced"),
    ),

    # ── Sales kept in step with a database (backend/sales_sync/) ────────────
    # Loading and applying are history. A sync that keeps failing or stopped
    # needs a person, so it reaches the bell; so does a re-forecast schedule
    # the sync created on its own (somebody should know it exists).
    "sales_sync.created": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("source_name", "rows"),
    ),
    "sales_sync.run_applied": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("source_name", "rows", "latest_date"),
    ),
    "sales_sync.run_failed": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("source_name",),
    ),
    "sales_sync.blocked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("source_name",),
    ),
    "sales_sync.recovered": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("source_name",),
    ),
    "sales_sync.schedule_created": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("session_name",),
    ),

    # ── Online stores (backend/commerce/) ────────────────────────────────────
    # Same split as the sales sync: connecting and applying are history; a
    # connection that stopped or keeps failing, and stock held by the safety
    # brake, need a person, so they reach the bell.
    "commerce.connected": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name", "vendor"),
    ),
    "commerce.sync_applied": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name", "rows", "latest_date"),
    ),
    "commerce.sync_failed": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("connection_name",),
    ),
    "commerce.blocked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("connection_name",),
    ),
    "commerce.recovered": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name",),
    ),
    "commerce.stock_held": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("connection_name",),
    ),

    # ── Accounting systems (backend/accounting/) ─────────────────────────────
    # Same split as the online stores: connecting and importing are history; a
    # connection that stopped or keeps failing, and stock held by the brake,
    # need a person.
    "accounting.connected": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name", "vendor"),
    ),
    "accounting.sync_applied": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name", "items", "suppliers_created"),
    ),
    "accounting.sync_failed": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("connection_name",),
    ),
    "accounting.blocked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("connection_name",),
    ),
    "accounting.recovered": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("connection_name",),
    ),
    "accounting.stock_held": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("connection_name",),
    ),

    # ── File drops (backend/file_drop/) ──────────────────────────────────────
    # A file applied is history. A file held for a person or rejected, and a source
    # that stopped or keeps failing, need a decision, so they reach the bell.
    "file_drop.file_applied": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("source_name", "file_name", "rows"),
    ),
    "file_drop.file_held": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("source_name", "file_name"),
    ),
    "file_drop.file_rejected": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("source_name", "file_name"),
    ),
    "file_drop.source_blocked": EventSpec(
        kind="data", severity=CRITICAL,
        detail_keys=("source_name",),
    ),
    "file_drop.source_failed": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("source_name",),
    ),

    # ── Data the tenant put in ───────────────────────────────────────────────
    "data.stock_imported": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    # Rows the file had and the database did not get. Not an error the import
    # can refuse — the rest of the file is good — but the user has to be told,
    # because "83 imported" after a 120-row preview is the only signal today.
    "data.stock_import_partial": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    # Bulk imports of suppliers and of purchase orders. Same two-event shape as
    # the stock import: a clean one is history, one that dropped rows is a
    # warning the user is told about.
    "data.suppliers_imported": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    "data.suppliers_import_partial": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    "data.orders_imported": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    "data.orders_import_partial": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("rows_read", "rows_written", "duplicate_rows", "rejected_rows"),
    ),
    "data.shrinkage_recorded": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku", "quantity", "warehouse", "shrinkage_reason"),
    ),
    # A physical count applied: one document, so counted rather than named.
    "data.stock_count_applied": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("warehouse", "lines", "units"),
    ),
    # A transfer is one document with many lines, so it is counted, not named:
    # a per-SKU event would put ten rows in the feed for one decision.
    "data.transfer_created": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku_count", "units", "from_warehouse", "to_warehouse"),
    ),
    "data.transfer_requested": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku_count", "units", "from_warehouse", "to_warehouse",
                     "decision_comment"),
    ),
    "data.transfer_approved": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku_count", "units", "from_warehouse", "to_warehouse",
                     "decision_comment"),
    ),
    "data.transfer_rejected": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku_count", "units", "from_warehouse", "to_warehouse",
                     "decision_comment"),
    ),
    "data.transfer_reversed": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("sku_count", "units", "from_warehouse", "to_warehouse",
                     "decision_comment"),
    ),

    # ── Ceilings ─────────────────────────────────────────────────────────────
    # A refused write the user may be watching (the screen says so) or may not
    # (the nightly sync). Recorded either way, so the second case stops being
    # invisible.
    "limit.reached": EventSpec(
        kind="limit", severity=WARNING,
        detail_keys=("limit", "ceiling", "attempted_by"),
    ),

    # ── Account and access ───────────────────────────────────────────────────
    "account.user_invited": EventSpec(
        kind="account", severity=INFO, detail_keys=("email", "role"),
    ),
    "account.user_role_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "role", "previous_role"),
    ),
    "account.user_deactivated": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    # Giving access back is a warning for the same reason losing it is: it is
    # one of the things an admin gets asked about later.
    "account.user_reactivated": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    # Custom roles (backend/auth/permissions.py): changing what a role may do,
    # or who holds it, changes who can do what, so each one reaches the bell.
    "account.custom_role_created": EventSpec(
        kind="account", severity=WARNING, detail_keys=("role_name",),
    ),
    "account.custom_role_updated": EventSpec(
        kind="account", severity=WARNING, detail_keys=("role_name",),
    ),
    "account.custom_role_deleted": EventSpec(
        kind="account", severity=WARNING, detail_keys=("role_name",),
    ),
    "account.custom_role_assigned": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "role_name"),
    ),
    "account.api_key_created": EventSpec(
        kind="account", severity=WARNING, detail_keys=("key_name", "role"),
    ),
    "account.api_key_revoked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("key_name",),
    ),
    # An AI app (claude.ai, ChatGPT...) connected through OAuth: a credential
    # that acts as the person who approved it, so it reaches the bell like a key.
    "account.oauth_grant_created": EventSpec(
        kind="account", severity=WARNING, detail_keys=("client_name", "level"),
    ),
    "account.oauth_grant_revoked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("client_name",),
    ),
    # Organization hierarchy (backend/organizations/): a holding reading its
    # subsidiaries through an explicit, two-sided link. `label` is the holding's
    # own name for the subsidiary, `member` the holding's person who got or lost
    # access. Recorded by the organization routes (api/v1/organization.py).
    # Ending a link is a warning: whoever depended on the
    # consolidated view, or whoever gave access to it, should see why it stopped.
    "org.link_created": EventSpec(
        kind="account", severity=INFO, detail_keys=("label",),
    ),
    "org.link_accepted": EventSpec(
        kind="account", severity=INFO, detail_keys=("label",),
    ),
    "org.link_revoked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("label",),
    ),
    "org.grant_added": EventSpec(
        kind="account", severity=INFO, detail_keys=("label", "member"),
    ),
    "org.grant_removed": EventSpec(
        kind="account", severity=INFO, detail_keys=("label", "member"),
    ),
    # Social sign-in (backend/auth/social/). A new way into an account is a
    # warning, not history: "I did not link Google" is something only the owner
    # can notice, and only if it is put where they look.
    "account.signed_up_with_provider": EventSpec(
        kind="account", severity=INFO, detail_keys=("provider", "email"),
    ),
    "account.provider_linked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("provider", "email"),
    ),
    "account.provider_unlinked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("provider", "email"),
    ),
    # Enterprise sign-on (backend/auth/sso/) and warehouse scopes. Who got in
    # through the company provider, who was created by it, whose role a group
    # changed, and every change of the configuration or of what a person may
    # see: the things an administrator is asked about in an audit.
    "account.sso_sign_in": EventSpec(
        kind="account", severity=INFO, detail_keys=("email",),
    ),
    "account.sso_user_created": EventSpec(
        kind="account", severity=INFO, detail_keys=("email", "role"),
    ),
    "account.sso_role_mapped": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "role", "previous_role"),
    ),
    "account.sso_sign_in_refused": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    "account.sso_config_changed": EventSpec(
        kind="account", severity=WARNING,
        detail_keys=("issuer", "enabled", "enforce_sso", "domains"),
    ),
    "account.sso_config_removed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("issuer",),
    ),
    # SAML sign-on (backend/auth/saml/) is the sibling of the OIDC provider and
    # records the same sign-in events above; only its configuration differs.
    "account.saml_config_changed": EventSpec(
        kind="account", severity=WARNING,
        detail_keys=("idp_entity_id", "enabled", "enforce_sso", "domains"),
    ),
    "account.saml_config_removed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("idp_entity_id",),
    ),
    "account.warehouse_scope_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "warehouses"),
    ),
    # An outbound webhook that failed on several different days was switched
    # off (backend/webhooks/service.py). Warning, with the host so the admin
    # knows which receiver to fix before re-enabling it.
    "webhook.auto_disabled": EventSpec(
        kind="account", severity=WARNING, detail_keys=("host",),
    ),
    # The continuous audit export (backend/audit_stream/) failed on several
    # different days, or its address was refused, and was switched off. Warning:
    # the customer's SIEM no longer receives the trail until an admin re-enables
    # it (the cursor is kept, so nothing is skipped).
    "audit_stream.auto_disabled": EventSpec(
        kind="account", severity=WARNING, detail_keys=("host",),
    ),
    # The company's own AI provider (backend/ai/providers/) failed — a rejected
    # key, an exhausted quota, a dead endpoint. Recorded at most once per UTC
    # day per tenant, by whichever call (chat, WhatsApp bot, narrative) hit it
    # first, so a broken key at 3 a.m. is in the bell at 8 and not 300 times.
    "ai_provider.failing": EventSpec(
        kind="account", severity=WARNING,
        # The error CODE travels in reason_params, not as a detail: the feed
        # prints details as "Label: value", and a raw code is not copy.
        detail_keys=("provider", "model"),
    ),
    # SCIM provisioning (backend/scim/). The actor is "scim": the company's
    # identity provider did these, not a person in the app. Losing or regaining
    # access and a changed role are warnings - the things an admin is asked
    # about - while a created person or a renamed one is history.
    "account.scim_user_created": EventSpec(
        kind="account", severity=INFO, detail_keys=("email", "role"),
    ),
    "account.scim_user_updated": EventSpec(
        kind="account", severity=INFO, detail_keys=("email", "changes"),
    ),
    "account.scim_user_deactivated": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    "account.scim_user_reactivated": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    "account.scim_role_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "role", "previous_role"),
    ),
    # A write the provider asked for and this product refused (last admin,
    # ceiling, another tenant's address...). The code is a reason param.
    "account.scim_request_refused": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "operation"),
    ),
    "account.scim_token_created": EventSpec(
        kind="account", severity=WARNING, detail_keys=("manage_admins", "rotated"),
    ),
    "account.scim_token_revoked": EventSpec(
        kind="account", severity=WARNING, detail_keys=(),
    ),
    "account.scim_settings_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("manage_admins",),
    ),
    # Two-step sign-in (backend/auth/mfa.py, api/v1/mfa.py). Turning
    # it off, resetting somebody's, using a recovery code and changing the
    # tenant policy are the moments an owner is asked "who did that?", so they
    # are warnings; enrolling and renewing the recovery codes are history.
    "account.mfa_enrolled": EventSpec(
        kind="account", severity=INFO, detail_keys=(),
    ),
    "account.mfa_disabled": EventSpec(
        kind="account", severity=WARNING, detail_keys=(),
    ),
    "account.mfa_recovery_codes_regenerated": EventSpec(
        kind="account", severity=INFO, detail_keys=(),
    ),
    "account.mfa_recovery_code_used": EventSpec(
        kind="account", severity=WARNING, detail_keys=("remaining",),
    ),
    "account.mfa_reset": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),
    "account.mfa_policy_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("mfa_required",),
    ),

    # IP allowlist (backend/ip_allowlist/ and its admin routes). A change
    # to who may reach the account is a warning (an admin did it, and "I did not
    # do that" is only noticed if it is shown). What was done is carried by the
    # reason (entry added / removed, policy enabled / disabled), so no detail is
    # a bare code the feed would print untranslated. A refusal names the address
    # that was turned away; the actor says whether it was a person or a key.
    "account.ip_allowlist_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("cidr", "label"),
    ),
    "account.ip_access_refused": EventSpec(
        kind="account", severity=WARNING, detail_keys=("ip",),
    ),
    # Session and password policy (backend/auth/session_policy.py; the admin
    # routes are api/v1/session_policy.py). A change to what every person of the tenant
    # must satisfy is a warning, with the names of the settings that moved (never
    # a value that could weaken a guess); a lockout is the thing an admin is
    # asked about the next morning, and an unlock says who lifted it.
    "account.session_policy_changed": EventSpec(
        kind="account", severity=WARNING, detail_keys=("settings",),
    ),
    "account.user_locked_out": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email", "attempts"),
    ),
    "account.user_unlocked": EventSpec(
        kind="account", severity=WARNING, detail_keys=("email",),
    ),

    # ── Paying for the plan (backend/billing/) ───────────────────────────────
    # Written by a VERIFIED provider webhook (or the hourly sweep applying what
    # one already stored), with "system" as the actor: no person did these.
    "billing.plan_activated": EventSpec(
        kind="billing", severity=INFO,
        detail_keys=("provider", "tier", "previous_tier"),
    ),
    # Critical: everything above the free ceilings stops accepting new rows
    # (nothing is deleted), and the admin has to hear it from us first.
    "billing.plan_downgraded": EventSpec(
        kind="billing", severity=CRITICAL,
        detail_keys=("provider", "tier", "previous_tier"),
    ),
    # A payment bounced. The plan stays until `grace_until`; this is the
    # moment to fix the card, not after the downgrade.
    "billing.payment_failed": EventSpec(
        kind="billing", severity=WARNING,
        detail_keys=("provider", "grace_until"),
    ),
    # Renewal set to stop, resumed, or another state change that did not move
    # the tier (yet).
    "billing.subscription_changed": EventSpec(
        kind="billing", severity=INFO,
        detail_keys=("provider", "status", "renews_at"),
    ),
    # ── Scheduled management reports (backend/scheduled_reports/) ────────────
    # "queued" is what is true: the report was built and handed to the outbox.
    # Whether the mail then left is the outbox's row, shown in the run history.
    "scheduled_report.queued": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("schedule_name", "recipients", "skipped"),
    ),
    # The report could not be built or could not be handed over at all.
    "scheduled_report.failed": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("schedule_name",),
    ),
    # Stopped after repeated failures (or with nobody left to send to): the
    # management team stops receiving it until somebody resumes it.
    "scheduled_report.auto_paused": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("schedule_name", "failures"),
    ),
    # A due run that the worker could not make in time (it was down for longer
    # than the catch-up window). Skipped, not sent late.
    "scheduled_report.skipped": EventSpec(
        kind="data", severity=WARNING,
        detail_keys=("schedule_name",),
    ),
    # Somebody used the link in a report to stop receiving it.
    "scheduled_report.unsubscribed": EventSpec(
        kind="data", severity=INFO,
        detail_keys=("schedule_name", "email"),
    ),
}


# ── Reason codes ──────────────────────────────────────────────────────────────
#
# The WHY. Declared, not free text, so the frontend can render it in the user's
# language and so a reason cannot quietly become a sentence written in backend
# logic. Every code here needs `events.reason.<code>` in the frontend
# catalogue; the vocabulary test enforces it.

REASONS: tuple[str, ...] = (
    # training refusals
    "engine_error",
    "dataset_missing",
    "data_gate_blocked",
    # a scheduled retrain skipped because the day's training ceiling is spent
    "training_cap_reached",
    # the live forecast's error against real sales vs its training-time error
    "realised_accuracy_below_training",
    # delivery
    "supplier_has_no_contact",
    "no_transport_configured",
    "transport_error",
    # a supplier answered the confirmation link with a different date/quantity
    # or declined a line; nothing applies until the buyer accepts it
    "supplier_proposed_changes",
    # a customer said, on the customer portal, that a commitment's date does not
    # work; the commitment itself is unchanged until a person edits it
    "customer_date_objection",
    # ceilings
    "plan_limit_reached",
    # account and access — the WHY of a role change or a new machine credential
    # is that a person with admin rights did it. Said out loud, because the
    # only useful reaction to "I did not do that" is to look at who has access.
    "changed_by_an_account_admin",
    # an AI app was connected (OAuth) by the person it acts for, on /autorizar;
    # disconnected by a person; or cut off because one of its one-time
    # credentials was presented twice (a sign it was copied)
    "connected_by_a_person",
    "revoked_by_a_person",
    "oauth_token_replayed",
    # the tenant's lockout policy locked the account after repeated wrong passwords
    "too_many_failed_logins",
    # social sign-in: the provider vouched for the address, so the account
    # gained that way in; and the variant where the password nobody had
    # verified was dropped because the provider proved the mailbox.
    "linked_at_provider_sign_in",
    "linked_unverified_password_removed",
    "unlinked_by_the_account_owner",
    # enterprise sign-on: a group at the company provider changed a role, and a
    # sign-in the tenant's own provider flow refused (the code is a param)
    "mapped_from_identity_provider_groups",
    "sso_sign_in_refused",
    # SCIM: the company's identity provider made the change, and a change it
    # asked for that was refused (the code is a param)
    "provisioned_by_identity_provider",
    "scim_request_refused",
    # the caller's address is outside the tenant's IP allowlist
    "ip_not_in_allowlist",
    # an account admin changed the IP allowlist (written by the admin routes)
    "ip_allowlist_entry_added",
    "ip_allowlist_entry_removed",
    "ip_allowlist_enabled",
    "ip_allowlist_disabled",
    # two-step sign-in: the person turned it off themselves, an admin cleared a
    # locked-out person's enrollment, and a one-time recovery code opened a login
    "mfa_disabled_by_the_user",
    "mfa_reset_by_an_account_admin",
    "recovery_code_used_to_sign_in",
    # imports
    "rows_rejected_by_validation",
    "duplicate_rows_collapsed",
    # reversals — the WHY of an un-receive or un-send is that a person decided
    # the original action was a mistake and corrected it themselves.
    "reversed_by_user",
    # a person cancelled the order themselves
    "cancelled_by_user",
    # a person closed the balance of a part-received order themselves
    "balance_closed_by_user",
    # sales received by e-mail
    "inbound_columns_unconfirmed",
    "inbound_unreadable_file",
    "inbound_file_too_large",
    "inbound_duplicate_file",
    "inbound_no_usable_attachment",
    # quality module: the analysis found runs off the control limits or above the target
    "quality_runs_off_limits",
    # paying for the plan: the provider confirmed a payment, a subscription
    # ran out (cancelled period over, grace over, expired), a charge bounced
    "payment_confirmed_by_provider",
    "subscription_lapsed",
    "payment_failed_at_provider",
    # connected databases: the scheduled refresh could not read the source;
    # `reason_params.error_code` names the failure for the screen to explain
    "sql_source_refresh_failed",
    # inventory sync: a run failed (`error_code` names why), the safety brake
    # stopped a run (`brake` names which check), no success within twice the
    # interval, and the source overwrote fields edited by hand
    "inventory_sync_run_failed",
    "inventory_sync_safety_brake",
    "inventory_sync_not_succeeding",
    "inventory_sync_source_wins",
    "inventory_sync_needs_action",
    "inventory_sync_ledger_drift_healed",
    # file drops: a file was held for a person (`code` says why), rejected (`code`
    # says why), or the source stopped / keeps failing (`code` names the failure)
    "file_drop_file_held",
    "file_drop_file_rejected",
    "file_drop_source_stopped",
    "file_drop_source_failing",
    # a sales sync stopped (needs a person) or keeps failing; params: source_name, code
    "sales_sync_stopped",
    "sales_sync_failing",
    # an online-store connection stopped, keeps failing, or its stock was held; params: connection_name, code
    "commerce_sync_stopped",
    "commerce_sync_failing",
    "commerce_stock_held",
    # an accounting connection stopped, keeps failing, or its stock was held; params: connection_name, code
    "accounting_sync_stopped",
    "accounting_sync_failing",
    "accounting_stock_held",
    # an outbound webhook gave up on `days` different days in a row
    "webhook_failing_for_days",
    # the audit stream gave up on `days` different days, or its address is refused
    "audit_stream_failing_for_days",
    "audit_stream_host_refused",
    # the company's own AI provider refused or failed a call;
    # `reason_params.error_code` is one of backend/ai/providers/errors.CODES
    "ai_provider_call_failed",
    # organization links: which side ended it, or that an erased tenant did
    "org_revoked_by_parent",
    "org_revoked_by_child",
    "org_tenant_erased",
    # contract renewal alerts: the end date is near, the notice deadline is near,
    # the end date passed with the contract still active
    "contract_expiring",
    "lot_expiring",
    "lot_expired",
    "contract_notice_deadline",
    "contract_expired",
    # scheduled management reports
    "report_build_failed",
    "report_failed_repeatedly",
    "report_missed_window",
    "report_no_recipients",
    # purchasing autopilot: lines held for a person, nothing to order, no plan to
    # read, every order failing to write, the run itself failing (`error_code`)
    "autopilot_lines_held",
    "autopilot_nothing_to_order",
    "autopilot_no_active_session",
    "autopilot_orders_failed",
    "autopilot_run_failed",
    # generic tail — an event whose cause the call site genuinely does not know
    "unknown",
)


def spec_for(action: str) -> EventSpec:
    try:
        return EVENTS[action]
    except KeyError:
        raise ValueError(
            f"unknown event action {action!r} — declare it in "
            f"backend/activity/events.py before recording it"
        ) from None


def record_event(
    tenant_id: str,
    user_id: str,
    action: str,
    *,
    resource: Optional[str] = None,
    details: Optional[dict[str, Any]] = None,
    reason: Optional[str] = None,
    reason_params: Optional[dict[str, Any]] = None,
    status: str = "success",
) -> None:
    """Record one thing that happened, with its reason.

    `reason` is required for anything that is not `INFO`: a warning the user
    cannot act on is worse than silence, because it costs attention and returns
    nothing. The call site knows why; the user should not have to guess.

    Never raises on a write failure. These calls sit inside the paths they
    describe — a reception, a sync, a training — and an audit row is not worth
    failing a reception over. A write that fails is logged at ERROR, which is
    the one place a silent failure here is acceptable, because the alternative
    is losing the user's actual work.
    """
    spec = spec_for(action)
    if spec.severity != INFO and not reason:
        raise ValueError(
            f"{action!r} is {spec.severity} and must carry a reason: a warning "
            f"the user cannot act on costs attention and returns nothing"
        )
    if reason is not None and reason not in REASONS:
        raise ValueError(
            f"unknown reason {reason!r} — declare it in REASONS "
            f"(backend/activity/events.py)"
        )

    supplied = details or {}
    unknown_keys = set(supplied) - set(spec.detail_keys)
    if unknown_keys:
        # Loud in tests, harmless in production: the row is still written with
        # the keys the spec allows. A detail the feed cannot show is a copy bug,
        # not a reason to lose the event.
        log.warning(
            "record_event: %s carried undeclared detail keys %s — they will not "
            "reach the feed", action, sorted(unknown_keys),
        )

    context: dict[str, Any] = {
        k: supplied[k] for k in spec.detail_keys if supplied.get(k) is not None
    }
    context["severity"] = spec.severity
    context["kind"] = spec.kind
    if reason:
        context["reason"] = reason
    if reason_params:
        context["reason_params"] = reason_params

    try:
        from backend.activity.service import log_action
        log_action(tenant_id, user_id, action, resource=resource,
                   context=context, status=status)
    except Exception:  # noqa: BLE001 — see the docstring
        log.exception("record_event: could not record %s for tenant=%s", action, tenant_id)
