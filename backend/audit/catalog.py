"""What the audit trail covers, in one place.

An audit entry answers: WHO did WHAT to WHICH object, WHEN, and what changed.
Two sources feed the one trail, normalised by `backend/audit/service.py`:

* **Catalogued routes** (this file). `AuditMiddleware` writes an
  `audit.<noun>.<verb>` row after a successful call to any route listed in
  `ROUTES`, naming the actor from the request itself. Doing it in a middleware
  rather than in each handler is the point: the next endpoint somebody adds to a
  listed router is covered by adding one line here, and an endpoint cannot be
  "forgotten" in the middle of a handler. A handler that knows more (the
  previous value, the id of the object it just created) adds it with
  `backend.audit.note(request, ...)`.
* **Legacy events** that already record who/what (`record_event` rows and the
  one `session.delete` row). They are NOT written a second time; `LEGACY`
  maps them onto the same shape for reading.

Never put a secret in a note. Service credentials, passwords and key material
are not summarised, only their existence and target.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

PREFIX = "audit."


@dataclass(frozen=True)
class AuditRoute:
    action: str                          # "dataset.deleted" (stored as "audit.dataset.deleted")
    target_type: str
    target_param: Optional[str] = None   # path parameter that names the object


def _r(action: str, target_type: str, param: Optional[str] = None) -> AuditRoute:
    return AuditRoute(action, target_type, param)


# (HTTP method, route template without /api/v1) -> what it means.
ROUTES: dict[tuple[str, str], AuditRoute] = {
    # sessions (a forecast). Deleting one is already recorded by `session.delete`.
    ("POST", "/sessions"):                          _r("session.created", "session"),
    ("PATCH", "/sessions/{session_id}"):            _r("session.updated", "session", "session_id"),
    ("POST", "/sessions/{session_id}/train"):       _r("session.training_started", "session", "session_id"),
    ("POST", "/sessions/{session_id}/retry"):       _r("session.training_retried", "session", "session_id"),
    ("GET", "/sessions/{session_id}/export-config"): _r("export.session_config", "session", "session_id"),
    ("GET", "/sessions/{session_id}/artifacts/download/{artifact_path:path}"):
        _r("export.artifact", "session", "session_id"),
    ("POST", "/sessions/{session_id}/reports/generate"): _r("export.report", "session", "session_id"),
    # schedules
    ("POST", "/sessions/{session_id}/schedule"):    _r("schedule.saved", "schedule", "session_id"),
    ("DELETE", "/sessions/{session_id}/schedule"):  _r("schedule.deleted", "schedule", "session_id"),
    # datasets
    ("POST", "/datasets"):                          _r("dataset.created", "dataset"),
    # bulk clear after a bad upload, and its undo
    ("POST", "/data-cleanup/inventory"):            _r("data.inventory_cleared", "data_cleanup"),
    ("POST", "/data-cleanup/suppliers"):            _r("data.suppliers_cleared", "data_cleanup"),
    ("POST", "/data-cleanup/{cleanup_id}/restore"): _r("data.cleanup_restored", "data_cleanup", "cleanup_id"),
    ("POST", "/data-sources/file"):                 _r("dataset.created", "dataset"),
    # Two-step sign-in: an admin changes the tenant policy, or clears a
    # locked-out person's enrollment (backend/api/v1/mfa.py).
    ("PUT", "/mfa/policy"):                         _r("config.changed", "setting"),
    ("POST", "/mfa/users/{user_id}/reset"):         _r("user.mfa_reset", "user", "user_id"),
    ("POST", "/data-sources/sql"):                  _r("dataset.created", "dataset"),
    ("POST", "/data-sources/{source_id}/file"):     _r("dataset.replaced", "dataset", "source_id"),
    ("POST", "/data-sources/{source_id}/append"):   _r("dataset.appended", "dataset", "source_id"),
    ("PATCH", "/data-sources/{source_id}"):         _r("dataset.updated", "dataset", "source_id"),
    ("PATCH", "/data-sources/{source_id}/query"):   _r("dataset.updated", "dataset", "source_id"),
    ("PATCH", "/data-sources/{source_id}/sql-config"): _r("dataset.updated", "dataset", "source_id"),
    ("POST", "/data-sources/{source_id}/materialize"): _r("dataset.materialized", "dataset", "source_id"),
    ("POST", "/data-sources/{source_id}/save-as-new"): _r("dataset.created", "dataset", "source_id"),
    ("POST", "/data-sources/{source_id}/export-query"): _r("export.query", "dataset", "source_id"),
    # Caller-written SQL run on the customer's database: who, which source,
    # a hash of the statement and the row count (the handler's note).
    ("POST", "/data-sources/{source_id}/execute-query"): _r("dataset.query_run", "dataset", "source_id"),
    # The staged connection test: it stores the verdict that gates every query,
    # and it makes this server connect to the customer's database.
    ("POST", "/data-sources/{source_id}/test-connection"): _r("dataset.connection_tested", "dataset", "source_id"),
    ("DELETE", "/data-sources/{source_id}"):        _r("dataset.deleted", "dataset", "source_id"),
    # inventory sync: what is read from the customer's database and written to stock
    ("POST", "/inventory-sync/profiles"):               _r("inventory_sync.profile_created", "inventory_sync"),
    ("PATCH", "/inventory-sync/profiles/{profile_id}"): _r("inventory_sync.profile_updated", "inventory_sync", "profile_id"),
    ("DELETE", "/inventory-sync/profiles/{profile_id}"): _r("inventory_sync.profile_deleted", "inventory_sync", "profile_id"),
    ("POST", "/inventory-sync/profiles/{profile_id}/enable"): _r("inventory_sync.profile_enabled", "inventory_sync", "profile_id"),
    ("POST", "/inventory-sync/profiles/{profile_id}/disable"): _r("inventory_sync.profile_disabled", "inventory_sync", "profile_id"),
    ("POST", "/inventory-sync/profiles/{profile_id}/run"): _r("inventory_sync.run_started", "inventory_sync", "profile_id"),
    ("POST", "/inventory-sync/refresh"):                _r("inventory_sync.refresh_requested", "inventory_sync"),
    ("POST", "/inventory-sync/profiles/apply"):         _r("inventory_sync.profile_applied", "inventory_sync"),
    ("POST", "/inventory-sync/profiles/{profile_id}/ingest"): _r("inventory_sync.rows_pushed", "inventory_sync", "profile_id"),
    # users (invites, role changes and deactivation are recorded by their own events)
    ("PATCH", "/users/{user_id}/permissions"):      _r("user.permissions_changed", "user", "user_id"),
    # warehouses
    ("POST", "/inventory/warehouses"):              _r("warehouse.created", "warehouse"),
    ("PATCH", "/inventory/warehouses/{name}"):      _r("warehouse.updated", "warehouse", "name"),
    ("PUT", "/inventory/warehouses/{name}/legal-entity"): _r("warehouse.legal_entity_changed", "warehouse", "name"),
    ("PUT", "/inventory/warehouses/lanes"):         _r("warehouse.lanes_changed", "warehouse"),
    ("DELETE", "/inventory/warehouses/lanes"):      _r("warehouse.lanes_changed", "warehouse"),
    # configuration
    ("PUT", "/planning"):                           _r("config.changed", "setting"),
    ("PATCH", "/tenant/timezone"):                  _r("config.changed", "setting"),
    ("PATCH", "/tenant/currency"):                  _r("config.changed", "setting"),
    # Custom roles (backend/api/v1/roles.py): audited with before/after.
    ("POST", "/roles"):                             _r("role.created", "role"),
    ("PATCH", "/roles/{role_id}"):                  _r("role.updated", "role", "role_id"),
    ("DELETE", "/roles/{role_id}"):                 _r("role.deleted", "role", "role_id"),
    ("PUT", "/users/{user_id}/custom-role"):        _r("user.role_assigned", "user", "user_id"),
    # Continuous audit export (backend/api/v1/audit_stream.py).
    ("PUT", "/audit-stream"):                       _r("audit_stream.configured", "audit_stream"),
    ("DELETE", "/audit-stream"):                    _r("audit_stream.deleted", "audit_stream"),
    ("POST", "/audit-stream/enable"):               _r("audit_stream.enabled", "audit_stream"),
    ("POST", "/audit-stream/disable"):              _r("audit_stream.disabled", "audit_stream"),
    ("POST", "/audit-stream/rotate-secret"):        _r("audit_stream.secret_rotated", "audit_stream"),
    ("POST", "/audit-stream/replay"):               _r("audit_stream.replayed", "audit_stream"),
    ("POST", "/audit-stream/test"):                 _r("audit_stream.tested", "audit_stream"),
    ("PUT", "/inventory/signal-thresholds"):        _r("config.changed", "setting"),
    # purchase-order approval: who must approve what is company policy
    ("POST", "/inventory/po-approval/rules"):       _r("config.changed", "setting"),
    # Purchasing autopilot: a rule per supplier, and a person asking for a run.
    ("PUT", "/inventory/autopilot/rules/{supplier_id}"): _r("autopilot_rule.saved", "autopilot_rule", "supplier_id"),
    ("POST", "/inventory/autopilot/run"):           _r("autopilot_rule.run_requested", "autopilot_rule"),
    ("PATCH", "/inventory/po-approval/rules/{rule_id}"): _r("config.changed", "setting", "rule_id"),
    ("DELETE", "/inventory/po-approval/rules/{rule_id}"): _r("config.changed", "setting", "rule_id"),
    ("PUT", "/inventory/po-approval/approvers/{user_id}"): _r("user.permissions_changed", "user", "user_id"),
    ("DELETE", "/inventory/signal-thresholds"):     _r("config.changed", "setting"),
    ("POST", "/inventory/service-level-classes/apply"): _r("config.changed", "setting"),
    ("PUT", "/inventory/service-target"):           _r("config.changed", "setting"),
    ("PUT", "/service-config/tenant/services/{service_key}"):    _r("config.changed", "setting", "service_key"),
    ("DELETE", "/service-config/tenant/services/{service_key}"): _r("config.changed", "setting", "service_key"),
    # sales received by e-mail: the webhook writes its own row (the actor is the
    # system, not a signed-in person); the two admin actions go through here.
    ("POST", "/inbound/email"):                     _r("inbound_email.received", "dataset"),
    ("POST", "/inbound-email/regenerate"):          _r("inbound_email.address_regenerated", "inbound_email"),
    ("PUT", "/inbound-email/senders"):              _r("inbound_email.senders_changed", "inbound_email"),
    # integrations a person wires up
    # the company's own AI provider: which one, whether the key changed (never
    # the key), and each connection test with its outcome code
    ("PUT", "/ai-provider/config"):                 _r("ai_provider.saved", "ai_provider"),
    ("POST", "/ai-provider/test"):                  _r("ai_provider.tested", "ai_provider"),
    ("POST", "/ai-provider/reset"):                 _r("ai_provider.reset", "ai_provider"),
    ("POST", "/webhooks"):                          _r("webhook.created", "webhook"),
    ("DELETE", "/webhooks/{webhook_id}"):           _r("webhook.deleted", "webhook", "webhook_id"),
    ("POST", "/webhooks/{webhook_id}/rotate-secret"): _r("webhook.secret_rotated", "webhook", "webhook_id"),
    ("POST", "/webhooks/{webhook_id}/test"):        _r("webhook.tested", "webhook", "webhook_id"),
    ("POST", "/webhooks/{webhook_id}/enable"):      _r("webhook.enabled", "webhook", "webhook_id"),
    ("POST", "/documents"):                         _r("document.created", "document"),
    ("DELETE", "/documents/{doc_id}"):              _r("document.deleted", "document", "doc_id"),
    # a person telling us what happened (the text itself is never audited)
    ("POST", "/feedback"):                          _r("feedback.sent", "feedback"),
    # data leaving the product
    ("GET", "/tenant/export"):                      _r("export.tenant_data", "tenant"),
    ("GET", "/inventory/status/export-po"):         _r("export.purchase_orders", "purchase_order"),
    ("GET", "/purchase-orders/export/file"):        _r("export.purchase_orders_erp", "purchase_order"),
    ("POST", "/purchase-orders/{po_log_id}/erp-reference"):
        _r("purchase_order.erp_acknowledged", "purchase_order", "po_log_id"),
    # file drops: the credentials of the company's own server, and what may replace a dataset
    ("POST", "/file-drop/sources"):                 _r("file_drop.source_created", "file_drop_source"),
    ("PATCH", "/file-drop/sources/{source_id}"):    _r("file_drop.source_updated", "file_drop_source", "source_id"),
    ("DELETE", "/file-drop/sources/{source_id}"):   _r("file_drop.source_deleted", "file_drop_source", "source_id"),
    ("POST", "/file-drop/sources/{source_id}/host-key"): _r("file_drop.host_key_accepted", "file_drop_source", "source_id"),
    ("POST", "/file-drop/files/{file_id}/decision"): _r("file_drop.file_decided", "file_drop_file", "file_id"),
    ("POST", "/sandbox"):                           _r("sandbox.created", "sandbox"),
    ("DELETE", "/sandbox/{sandbox_id}"):            _r("sandbox.deleted", "sandbox", "sandbox_id"),
    # Documents a buyer forwards to other people. Each handler notes what left
    # (rows or bytes, format) so the row answers "what did they take".
    ("GET", "/inventory/report/pdf"):               _r("export.inventory_pdf", "session"),
    ("GET", "/sessions/{session_id}/reports/{format}"): _r("export.session_report", "session", "session_id"),
    ("GET", "/audit/export"):                       _r("export.audit_log", "audit_log"),
    # Paying for the plan. Who opened a checkout or the subscription page is
    # audited here; what the provider then confirmed is recorded by the
    # webhook as a `billing.*` event (LEGACY below), with "system" as actor.
    ("POST", "/billing/checkout"):                  _r("billing.checkout_started", "billing"),
    ("POST", "/billing/portal"):                    _r("billing.portal_opened", "billing"),
    # ONVO: who asked us to read a payment back, and who scheduled or undid
    # the end of the subscription (ONVO has no portal: the app is it).
    ("POST", "/billing/onvo/confirm"):              _r("billing.payment_checked", "billing"),
    ("POST", "/billing/onvo/cancel"):               _r("billing.cancellation_changed", "billing"),
    # Scheduled management reports (api/v1/scheduled_reports.py). Who defined, changed, paused or removed a recurring report,
    # and which external address an admin allowed to receive them.
    ("POST", "/scheduled-reports"):                 _r("report_schedule.created", "report_schedule"),
    ("PATCH", "/scheduled-reports/{schedule_id}"):  _r("report_schedule.updated", "report_schedule", "schedule_id"),
    ("DELETE", "/scheduled-reports/{schedule_id}"): _r("report_schedule.deleted", "report_schedule", "schedule_id"),
    ("POST", "/scheduled-reports/{schedule_id}/pause"):  _r("report_schedule.paused", "report_schedule", "schedule_id"),
    ("POST", "/scheduled-reports/{schedule_id}/resume"): _r("report_schedule.resumed", "report_schedule", "schedule_id"),
    ("POST", "/scheduled-reports/allowed-recipients"):   _r("report_recipient.allowed", "report_recipient"),
    ("DELETE", "/scheduled-reports/allowed-recipients/{email}"):
        _r("report_recipient.removed", "report_recipient", "email"),
}


# Routes that were once served ONLY by the Rust service (retired 2026-11-30) and
# are now served by Python (api/v1/roles.py, audit_stream.py, mfa.py). The name is
# kept because tests import it. They are part of ROUTES so the filter vocabulary
# is one list; `test_every_catalogued_route_is_a_real_route` allows exactly these.
RUST_ONLY_ROUTES: dict[tuple[str, str], AuditRoute] = {
    # Custom roles (backend/api/v1/roles.py): audited with before/after.
    ("POST", "/roles"):                             _r("role.created", "role"),
    ("PATCH", "/roles/{role_id}"):                  _r("role.updated", "role", "role_id"),
    ("DELETE", "/roles/{role_id}"):                 _r("role.deleted", "role", "role_id"),
    ("PUT", "/users/{user_id}/custom-role"):        _r("user.role_assigned", "user", "user_id"),
    # Continuous audit export (backend/api/v1/audit_stream.py).
    ("PUT", "/audit-stream"):                       _r("audit_stream.configured", "audit_stream"),
    ("DELETE", "/audit-stream"):                    _r("audit_stream.deleted", "audit_stream"),
    ("POST", "/audit-stream/enable"):               _r("audit_stream.enabled", "audit_stream"),
    ("POST", "/audit-stream/disable"):              _r("audit_stream.disabled", "audit_stream"),
    ("POST", "/audit-stream/rotate-secret"):        _r("audit_stream.secret_rotated", "audit_stream"),
    ("POST", "/audit-stream/replay"):               _r("audit_stream.replayed", "audit_stream"),
    ("POST", "/audit-stream/test"):                 _r("audit_stream.tested", "audit_stream"),
    # Two-step sign-in: an admin changes the tenant policy, or clears a
    # locked-out person's enrollment (backend/api/v1/mfa.py).
    ("PUT", "/mfa/policy"):                         _r("config.changed", "setting"),
    ("POST", "/mfa/users/{user_id}/reset"):         _r("user.mfa_reset", "user", "user_id"),
}
ROUTES.update(RUST_ONLY_ROUTES)

# Rows that already carry who/what, mapped onto the audit shape for reading.
# legacy action -> (target_type, audit action name)
LEGACY: dict[str, tuple[str, str]] = {
    "session.delete":                  ("session", "session.deleted"),
    # Sessions are permanent: "delete" archives, and archiving, restoring and
    # running a back-test are each an act the trail must show.
    "session.archive":                 ("session", "session.archived"),
    "session.restore":                 ("session", "session.restored"),
    "session.backtest":                ("session", "session.backtest_started"),
    "training.completed":              ("session", "session.training_completed"),
    "training.failed":                 ("session", "session.training_failed"),
    "training.blocked":                ("session", "session.training_blocked"),
    "account.user_invited":            ("user", "user.invited"),
    "account.user_role_changed":       ("user", "user.role_changed"),
    "account.user_deactivated":        ("user", "user.deactivated"),
    "account.user_reactivated":        ("user", "user.reactivated"),
    # SCIM provisioning: written with actor "scim" (the identity provider).
    "account.scim_user_created":       ("user", "user.provisioned"),
    "account.scim_user_updated":       ("user", "user.provisioning_updated"),
    "account.scim_user_deactivated":   ("user", "user.deprovisioned"),
    "account.scim_user_reactivated":   ("user", "user.reprovisioned"),
    "account.scim_role_changed":       ("user", "user.role_changed"),
    "account.scim_request_refused":    ("user", "user.provisioning_refused"),
    "account.scim_token_created":      ("scim_token", "scim_token.created"),
    "account.scim_token_revoked":      ("scim_token", "scim_token.revoked"),
    "account.scim_settings_changed":   ("scim_token", "scim_token.changed"),
    "account.ip_allowlist_changed":    ("ip_allowlist", "ip_allowlist.changed"),
    "account.ip_access_refused":       ("ip_allowlist", "ip_allowlist.access_refused"),
    # Session and password policy: the admin routes write these events
    # themselves (api/v1/session_policy.py), not through a catalogued ROUTES entry.
    "account.session_policy_changed":  ("session_policy", "session_policy.changed"),
    "account.user_locked_out":         ("user", "user.locked_out"),
    "account.user_unlocked":           ("user", "user.unlocked"),
    "account.saml_config_changed":     ("sso_config", "sso_config.changed"),
    "account.saml_config_removed":      ("sso_config", "sso_config.removed"),
    "account.api_key_created":         ("api_key", "api_key.created"),
    "account.api_key_revoked":         ("api_key", "api_key.revoked"),
    "account.oauth_grant_created":     ("oauth_grant", "oauth_grant.created"),
    "account.oauth_grant_revoked":     ("oauth_grant", "oauth_grant.revoked"),
    "purchase.order_generated":        ("purchase_order", "purchase_order.created"),
    # Written by the purchasing autopilot (actor: who ran it, or "system").
    "purchase.order_autopilot":        ("purchase_order", "purchase_order.autopilot_created"),
    "purchase.autopilot_run":          ("autopilot_rule", "autopilot_rule.run_completed"),
    "purchase.autopilot_run_failed":   ("autopilot_rule", "autopilot_rule.run_failed"),
    "purchase.order_sent":             ("purchase_order", "purchase_order.sent"),
    "purchase.order_not_sent":         ("purchase_order", "purchase_order.not_sent"),
    "purchase.supplier_confirmed":     ("purchase_order", "purchase_order.supplier_confirmed"),
    "purchase.supplier_changes_proposed": ("purchase_order", "purchase_order.supplier_changes_proposed"),
    "purchase.supplier_change_accepted": ("purchase_order", "purchase_order.supplier_change_accepted"),
    "purchase.einvoice_received":      ("purchase_order", "purchase_order.einvoice_received"),
    "purchase.supplier_link_reopened": ("purchase_order", "purchase_order.supplier_link_reopened"),
    "purchase.supplier_link_revoked":  ("purchase_order", "purchase_order.supplier_link_revoked"),
    "purchase.reception_recorded":     ("purchase_order", "purchase_order.received"),
    "purchase.reception_undone":       ("purchase_order", "purchase_order.reception_undone"),
    "purchase.order_unsent":           ("purchase_order", "purchase_order.unsent"),
    "purchase.order_paid":             ("purchase_order", "purchase_order.paid"),
    "purchase.order_unpaid":           ("purchase_order", "purchase_order.unpaid"),
    "purchase.order_cancelled":        ("purchase_order", "purchase_order.cancelled"),
    "purchase.order_uncancelled":      ("purchase_order", "purchase_order.uncancelled"),
    "purchase.order_balance_closed":   ("purchase_order", "purchase_order.balance_closed"),
    "purchase.order_balance_reopened": ("purchase_order", "purchase_order.balance_reopened"),
    "purchase.approval_requested":     ("purchase_order", "purchase_order.approval_requested"),
    "purchase.approval_approved":       ("purchase_order", "purchase_order.approval_approved"),
    "purchase.approval_rejected":       ("purchase_order", "purchase_order.approval_rejected"),
    "approval_delegation.created":     ("approval_delegation", "approval_delegation.created"),
    "approval_delegation.revoked":     ("approval_delegation", "approval_delegation.revoked"),
    "purchase.approval_level_approved": ("purchase_order", "purchase_order.approval_level_approved"),
    "purchase.order_cost_center_set":   ("purchase_order", "purchase_order.cost_center_set"),
    "cost_center.created":              ("cost_center", "cost_center.created"),
    "cost_center.updated":              ("cost_center", "cost_center.updated"),
    "approval_chain.created":           ("approval_chain", "approval_chain.created"),
    "approval_chain.updated":           ("approval_chain", "approval_chain.updated"),
    "purchase.approval_links_sent":    ("purchase_order", "purchase_order.approval_links_sent"),
    "purchase.approval_links_revoked": ("purchase_order", "purchase_order.approval_links_revoked"),
    "forecast.adjusted":               ("forecast_adjustment", "forecast_adjustment.created"),
    "forecast.spike_excluded":         ("spike_edit", "spike_edit.created"),
    "forecast.spike_restored":         ("spike_edit", "spike_edit.reverted"),
    "forecast.analogy_defined":        ("sku_analogy", "sku_analogy.created"),
    "forecast.analogy_reverted":       ("sku_analogy", "sku_analogy.reverted"),
    "module.enabled":                  ("module", "module.enabled"),
    "module.disabled":                 ("module", "module.disabled"),
    "quality.dataset_imported":        ("quality_dataset", "quality_dataset.imported"),
    "quality.dataset_deleted":         ("quality_dataset", "quality_dataset.deleted"),
    "quality.deviations_found":        ("quality_dataset", "quality_dataset.deviations_found"),
    "procurement.quote_saved":         ("procurement_quote", "procurement_quote.created"),
    "procurement.quote_deleted":       ("procurement_quote", "procurement_quote.deleted"),
    "pricing.price_recorded":          ("pricing_price", "pricing_price.recorded"),
    "pricing.competitor_prices_recorded": ("pricing_competitor", "pricing_competitor.recorded"),
    "pricing.recommendation_approved": ("pricing_recommendation", "pricing_recommendation.approved"),
    "pricing.sale_price_written":      ("pricing_recommendation", "pricing_recommendation.sale_price_written"),
    "pricing.settings_changed":        ("pricing_settings", "pricing_settings.changed"),
    "pricing.analysis_run":            ("pricing_analysis", "pricing_analysis.run"),
    "committed_demand.created":        ("committed_demand", "committed_demand.created"),
    "committed_demand.imported":       ("committed_demand", "committed_demand.imported"),
    "committed_demand.changed":        ("committed_demand", "committed_demand.changed"),
    "customer_portal.link_created":    ("customer_portal_link", "customer_portal_link.created"),
    "customer_portal.link_revoked":    ("customer_portal_link", "customer_portal_link.revoked"),
    "customer_portal.link_reopened":   ("customer_portal_link", "customer_portal_link.reopened"),
    "customer_portal.link_updated":    ("customer_portal_link", "customer_portal_link.updated"),
    "customer_portal.promise_set":     ("customer_portal_link", "customer_portal_link.promise_set"),
    "customer_portal.received":        ("customer_portal_link", "customer_portal_link.acknowledged"),
    "customer_portal.date_objected":   ("customer_portal_link", "customer_portal_link.date_objected"),
    "allocation.priorities_changed":   ("stock_allocation", "stock_allocation.priorities_changed"),
    "allocation.applied":              ("stock_allocation", "stock_allocation.applied"),
    "allocation.released":             ("stock_allocation", "stock_allocation.released"),
    "supply_contract.created":         ("supply_contract", "supply_contract.created"),
    "supply_contract.revised":         ("supply_contract", "supply_contract.revised"),
    "supply_contract.status_changed":  ("supply_contract", "supply_contract.status_changed"),
    "currency_rate.created":         ("currency_rate", "currency_rate.created"),
    "currency_rate.changed":         ("currency_rate", "currency_rate.changed"),
    "currency_rate.deleted":         ("currency_rate", "currency_rate.deleted"),
    "recurring_delivery.created":      ("recurring_delivery", "recurring_delivery.created"),
    "recurring_delivery.revised":      ("recurring_delivery", "recurring_delivery.revised"),
    "recurring_delivery.status_changed": ("recurring_delivery", "recurring_delivery.status_changed"),
    "supply_contract.renewed":         ("supply_contract", "supply_contract.renewed"),
    "purchase_budget.created":       ("purchase_budget", "purchase_budget.created"),
    "purchase_budget.revised":       ("purchase_budget", "purchase_budget.revised"),
    "purchase_budget.exceeded":      ("purchase_budget", "purchase_budget.exceeded"),
    "purchase_budget.override":      ("purchase_budget", "purchase_budget.override"),
    "demand_plan.created":             ("demand_plan", "demand_plan.created"),
    "demand_plan.submitted":           ("demand_plan", "demand_plan.submitted"),
    "demand_plan.approved":            ("demand_plan", "demand_plan.approved"),
    "demand_plan.rejected":            ("demand_plan", "demand_plan.rejected"),
    "demand_plan.commented":           ("demand_plan", "demand_plan.commented"),
    "consensus.adjustment_submitted":  ("consensus_adjustment", "consensus_adjustment.submitted"),
    "consensus.version_proposed":      ("consensus_version", "consensus_version.proposed"),
    "consensus.version_approved":      ("consensus_version", "consensus_version.approved"),
    "consensus.version_rejected":      ("consensus_version", "consensus_version.rejected"),
    "consensus.version_withdrawn":     ("consensus_version", "consensus_version.withdrawn"),
    "consensus.rule_changed":          ("consensus_rule", "consensus_rule.changed"),
    "data.stock_imported":             ("bulk_import", "bulk_import.stock"),
    "data.stock_import_partial":       ("bulk_import", "bulk_import.stock"),
    "data.suppliers_imported":         ("bulk_import", "bulk_import.suppliers"),
    "data.suppliers_import_partial":   ("bulk_import", "bulk_import.suppliers"),
    "data.orders_imported":            ("bulk_import", "bulk_import.purchase_orders"),
    "data.orders_import_partial":      ("bulk_import", "bulk_import.purchase_orders"),
    "data.transfer_created":           ("transfer", "transfer.created"),
    "data.transfer_requested":  ("transfer", "transfer.requested"),
    "data.transfer_approved":   ("transfer", "transfer.approved"),
    "data.transfer_rejected":   ("transfer", "transfer.rejected"),
    "data.transfer_reversed":   ("transfer", "transfer.reversed"),
    "data.shrinkage_recorded":         ("shrinkage", "shrinkage.recorded"),
    "data.stock_count_applied":        ("stock_count", "stock_count.applied"),
    # Organization hierarchy: the handshake and the grants (backend/organizations/).
    "org.link_created":                ("organization", "organization.link_created"),
    "org.link_accepted":               ("organization", "organization.link_accepted"),
    "org.link_revoked":                ("organization", "organization.link_revoked"),
    "org.grant_added":                 ("organization", "organization.grant_added"),
    "org.grant_removed":               ("organization", "organization.grant_removed"),
    "api_write":                       ("api_call", "api_call.write"),
    "billing.plan_activated":          ("billing", "billing.plan_activated"),
    "billing.plan_downgraded":         ("billing", "billing.plan_downgraded"),
    "billing.payment_failed":          ("billing", "billing.payment_failed"),
    "billing.subscription_changed":    ("billing", "billing.subscription_changed"),
    "audit_stream.auto_disabled":      ("audit_stream", "audit_stream.auto_disabled"),
    # Written by the report worker and by the unsubscribe link (actor "system").
    "scheduled_report.auto_paused":    ("report_schedule", "report_schedule.auto_paused"),
    "scheduled_report.unsubscribed":   ("report_schedule", "report_schedule.unsubscribed"),
}

# Catalogue entries that were once Rust-only routes (the scheduled-reports
# routes, api/v1/scheduled_reports.py, now served by Python). The name is kept
# because tests import it; `test_audit_trail` reads this tuple.
RUST_ONLY: tuple[tuple[str, str], ...] = (
    ("POST", "/scheduled-reports"),
    ("PATCH", "/scheduled-reports/{schedule_id}"),
    ("DELETE", "/scheduled-reports/{schedule_id}"),
    ("POST", "/scheduled-reports/{schedule_id}/pause"),
    ("POST", "/scheduled-reports/{schedule_id}/resume"),
    ("POST", "/scheduled-reports/allowed-recipients"),
    ("DELETE", "/scheduled-reports/allowed-recipients/{email}"),
)

# The target types the trail can be filtered by.
TARGET_TYPES = sorted({r.target_type for r in ROUTES.values()}
                      | {t for t, _ in LEGACY.values()})


def audit_action(action: str) -> str:
    return PREFIX + action


def actions_for_target_type(target_type: str) -> list[str]:
    """Every stored action name whose target is `target_type`."""
    found = [audit_action(r.action) for r in ROUTES.values() if r.target_type == target_type]
    found += [legacy for legacy, (t, _) in LEGACY.items() if t == target_type]
    return sorted(set(found))


def all_stored_actions() -> list[str]:
    return sorted({audit_action(r.action) for r in ROUTES.values()} | set(LEGACY))
