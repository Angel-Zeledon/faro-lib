//! `backend/audit/catalog.py`, as DATA: which routes write an `audit.*` row
//! (ROUTES) and which older event rows the trail reads in the same shape
//! (LEGACY). Copied entry for entry; `GET /audit/filters` serves the derived
//! vocabularies, so the contract test compares both lists against Python on
//! every run and a one-sided edit turns it red.

pub const PREFIX: &str = "audit.";

#[derive(Debug, Clone, Copy)]
pub struct AuditRoute {
    pub method: &'static str,
    /// Route template without `/api/v1`, exactly as FastAPI declares it.
    pub template: &'static str,
    pub action: &'static str,
    pub target_type: &'static str,
    pub target_param: Option<&'static str>,
}

const fn r(method: &'static str, template: &'static str, action: &'static str, target_type: &'static str,
           target_param: Option<&'static str>) -> AuditRoute {
    AuditRoute { method, template, action, target_type, target_param }
}

pub const ROUTES: &[AuditRoute] = &[
    r("POST", "/sessions", "session.created", "session", None),
    r("PATCH", "/sessions/{session_id}", "session.updated", "session", Some("session_id")),
    r("POST", "/sessions/{session_id}/train", "session.training_started", "session", Some("session_id")),
    r("GET", "/sessions/{session_id}/export-config", "export.session_config", "session", Some("session_id")),
    r("GET", "/sessions/{session_id}/artifacts/download/{artifact_path:path}", "export.artifact", "session", Some("session_id")),
    r("POST", "/sessions/{session_id}/reports/generate", "export.report", "session", Some("session_id")),
    r("POST", "/sessions/{session_id}/schedule", "schedule.saved", "schedule", Some("session_id")),
    r("DELETE", "/sessions/{session_id}/schedule", "schedule.deleted", "schedule", Some("session_id")),
    r("POST", "/datasets", "dataset.created", "dataset", None),
    r("POST", "/data-cleanup/inventory", "data.inventory_cleared", "data_cleanup", None),
    r("POST", "/data-cleanup/suppliers", "data.suppliers_cleared", "data_cleanup", None),
    r("POST", "/data-cleanup/{cleanup_id}/restore", "data.cleanup_restored", "data_cleanup", Some("cleanup_id")),
    r("POST", "/data-sources/file", "dataset.created", "dataset", None),
    r("POST", "/data-sources/sql", "dataset.created", "dataset", None),
    r("POST", "/data-sources/{source_id}/file", "dataset.replaced", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/append", "dataset.appended", "dataset", Some("source_id")),
    r("PATCH", "/data-sources/{source_id}", "dataset.updated", "dataset", Some("source_id")),
    r("PATCH", "/data-sources/{source_id}/query", "dataset.updated", "dataset", Some("source_id")),
    r("PATCH", "/data-sources/{source_id}/sql-config", "dataset.updated", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/materialize", "dataset.materialized", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/save-as-new", "dataset.created", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/export-query", "export.query", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/execute-query", "dataset.query_run", "dataset", Some("source_id")),
    r("POST", "/data-sources/{source_id}/test-connection", "dataset.connection_tested", "dataset", Some("source_id")),
    r("DELETE", "/data-sources/{source_id}", "dataset.deleted", "dataset", Some("source_id")),
    r("POST", "/inventory-sync/profiles", "inventory_sync.profile_created", "inventory_sync", None),
    r("PATCH", "/inventory-sync/profiles/{profile_id}", "inventory_sync.profile_updated", "inventory_sync", Some("profile_id")),
    r("DELETE", "/inventory-sync/profiles/{profile_id}", "inventory_sync.profile_deleted", "inventory_sync", Some("profile_id")),
    r("POST", "/inventory-sync/profiles/{profile_id}/enable", "inventory_sync.profile_enabled", "inventory_sync", Some("profile_id")),
    r("POST", "/inventory-sync/profiles/{profile_id}/disable", "inventory_sync.profile_disabled", "inventory_sync", Some("profile_id")),
    r("POST", "/inventory-sync/profiles/{profile_id}/run", "inventory_sync.run_started", "inventory_sync", Some("profile_id")),
    r("POST", "/inventory-sync/refresh", "inventory_sync.refresh_requested", "inventory_sync", None),
    r("POST", "/inventory-sync/profiles/apply", "inventory_sync.profile_applied", "inventory_sync", None),
    r("POST", "/inventory-sync/profiles/{profile_id}/ingest", "inventory_sync.rows_pushed", "inventory_sync", Some("profile_id")),
    r("PATCH", "/users/{user_id}/permissions", "user.permissions_changed", "user", Some("user_id")),
    r("POST", "/roles", "role.created", "role", None),
    r("PATCH", "/roles/{role_id}", "role.updated", "role", Some("role_id")),
    r("DELETE", "/roles/{role_id}", "role.deleted", "role", Some("role_id")),
    r("PUT", "/users/{user_id}/custom-role", "user.role_assigned", "user", Some("user_id")),
    r("POST", "/inventory/warehouses", "warehouse.created", "warehouse", None),
    r("PATCH", "/inventory/warehouses/{name}", "warehouse.updated", "warehouse", Some("name")),
    r("PUT", "/inventory/warehouses/{name}/legal-entity", "warehouse.legal_entity_changed", "warehouse", Some("name")),
    r("PUT", "/inventory/warehouses/lanes", "warehouse.lanes_changed", "warehouse", None),
    r("DELETE", "/inventory/warehouses/lanes", "warehouse.lanes_changed", "warehouse", None),
    r("PUT", "/planning", "config.changed", "setting", None),
    r("PATCH", "/tenant/timezone", "config.changed", "setting", None),
    r("PATCH", "/tenant/currency", "config.changed", "setting", None),
    r("PUT", "/inventory/signal-thresholds", "config.changed", "setting", None),
    r("POST", "/inventory/po-approval/rules", "config.changed", "setting", None),
    r("PATCH", "/inventory/po-approval/rules/{rule_id}", "config.changed", "setting", Some("rule_id")),
    r("DELETE", "/inventory/po-approval/rules/{rule_id}", "config.changed", "setting", Some("rule_id")),
    r("PUT", "/inventory/po-approval/approvers/{user_id}", "user.permissions_changed", "user", Some("user_id")),
    r("DELETE", "/inventory/signal-thresholds", "config.changed", "setting", None),
    r("POST", "/inventory/service-level-classes/apply", "config.changed", "setting", None),
    r("PUT", "/service-config/tenant/services/{service_key}", "config.changed", "setting", Some("service_key")),
    r("DELETE", "/service-config/tenant/services/{service_key}", "config.changed", "setting", Some("service_key")),
    r("POST", "/inbound/email", "inbound_email.received", "dataset", None),
    r("POST", "/inbound-email/regenerate", "inbound_email.address_regenerated", "inbound_email", None),
    r("PUT", "/inbound-email/senders", "inbound_email.senders_changed", "inbound_email", None),
    r("PUT", "/ai-provider/config", "ai_provider.saved", "ai_provider", None),
    r("POST", "/ai-provider/test", "ai_provider.tested", "ai_provider", None),
    r("POST", "/ai-provider/reset", "ai_provider.reset", "ai_provider", None),
    r("POST", "/webhooks", "webhook.created", "webhook", None),
    r("DELETE", "/webhooks/{webhook_id}", "webhook.deleted", "webhook", Some("webhook_id")),
    r("POST", "/webhooks/{webhook_id}/rotate-secret", "webhook.secret_rotated", "webhook", Some("webhook_id")),
    r("POST", "/webhooks/{webhook_id}/test", "webhook.tested", "webhook", Some("webhook_id")),
    r("POST", "/webhooks/{webhook_id}/enable", "webhook.enabled", "webhook", Some("webhook_id")),
    r("PUT", "/mfa/policy", "config.changed", "setting", None),
    r("POST", "/mfa/users/{user_id}/reset", "user.mfa_reset", "user", Some("user_id")),
    r("PUT", "/audit-stream", "audit_stream.configured", "audit_stream", None),
    r("DELETE", "/audit-stream", "audit_stream.deleted", "audit_stream", None),
    r("POST", "/audit-stream/enable", "audit_stream.enabled", "audit_stream", None),
    r("POST", "/audit-stream/disable", "audit_stream.disabled", "audit_stream", None),
    r("POST", "/audit-stream/rotate-secret", "audit_stream.secret_rotated", "audit_stream", None),
    r("POST", "/audit-stream/replay", "audit_stream.replayed", "audit_stream", None),
    r("POST", "/audit-stream/test", "audit_stream.tested", "audit_stream", None),
    r("POST", "/documents", "document.created", "document", None),
    r("DELETE", "/documents/{doc_id}", "document.deleted", "document", Some("doc_id")),
    r("POST", "/feedback", "feedback.sent", "feedback", None),
    r("GET", "/tenant/export", "export.tenant_data", "tenant", None),
    r("GET", "/inventory/status/export-po", "export.purchase_orders", "purchase_order", None),
    r("GET", "/purchase-orders/export/file", "export.purchase_orders_erp", "purchase_order", None),
    r("POST", "/purchase-orders/{po_log_id}/erp-reference", "purchase_order.erp_acknowledged", "purchase_order", Some("po_log_id")),
    r("POST", "/file-drop/sources", "file_drop.source_created", "file_drop_source", None),
    r("PATCH", "/file-drop/sources/{source_id}", "file_drop.source_updated", "file_drop_source", Some("source_id")),
    r("DELETE", "/file-drop/sources/{source_id}", "file_drop.source_deleted", "file_drop_source", Some("source_id")),
    r("POST", "/file-drop/sources/{source_id}/host-key", "file_drop.host_key_accepted", "file_drop_source", Some("source_id")),
    r("POST", "/file-drop/files/{file_id}/decision", "file_drop.file_decided", "file_drop_file", Some("file_id")),
    r("POST", "/sandbox", "sandbox.created", "sandbox", None),
    r("DELETE", "/sandbox/{sandbox_id}", "sandbox.deleted", "sandbox", Some("sandbox_id")),
    r("GET", "/inventory/report/pdf", "export.inventory_pdf", "session", None),
    r("GET", "/sessions/{session_id}/reports/{format}", "export.session_report", "session", Some("session_id")),
    r("GET", "/audit/export", "export.audit_log", "audit_log", None),
    r("POST", "/billing/checkout", "billing.checkout_started", "billing", None),
    r("POST", "/billing/portal", "billing.portal_opened", "billing", None),
    r("POST", "/billing/onvo/confirm", "billing.payment_checked", "billing", None),
    r("POST", "/billing/onvo/cancel", "billing.cancellation_changed", "billing", None),
    r("POST", "/scheduled-reports", "report_schedule.created", "report_schedule", None),
    r("PATCH", "/scheduled-reports/{schedule_id}", "report_schedule.updated", "report_schedule", Some("schedule_id")),
    r("DELETE", "/scheduled-reports/{schedule_id}", "report_schedule.deleted", "report_schedule", Some("schedule_id")),
    r("POST", "/scheduled-reports/{schedule_id}/pause", "report_schedule.paused", "report_schedule", Some("schedule_id")),
    r("POST", "/scheduled-reports/{schedule_id}/resume", "report_schedule.resumed", "report_schedule", Some("schedule_id")),
    r("POST", "/scheduled-reports/allowed-recipients", "report_recipient.allowed", "report_recipient", None),
    r("DELETE", "/scheduled-reports/allowed-recipients/{email}", "report_recipient.removed", "report_recipient", Some("email")),
];

/// legacy stored action -> (target_type, audit action name).
pub const LEGACY: &[(&str, &str, &str)] = &[
    ("session.delete", "session", "session.deleted"),
    ("session.archive", "session", "session.archived"),
    ("session.restore", "session", "session.restored"),
    ("session.backtest", "session", "session.backtest_started"),
    ("training.completed", "session", "session.training_completed"),
    ("training.failed", "session", "session.training_failed"),
    ("training.blocked", "session", "session.training_blocked"),
    ("account.user_invited", "user", "user.invited"),
    ("account.user_role_changed", "user", "user.role_changed"),
    ("account.user_deactivated", "user", "user.deactivated"),
    ("account.user_reactivated", "user", "user.reactivated"),
    ("account.scim_user_created", "user", "user.provisioned"),
    ("account.scim_user_updated", "user", "user.provisioning_updated"),
    ("account.scim_user_deactivated", "user", "user.deprovisioned"),
    ("account.scim_user_reactivated", "user", "user.reprovisioned"),
    ("account.scim_role_changed", "user", "user.role_changed"),
    ("account.scim_request_refused", "user", "user.provisioning_refused"),
    ("account.scim_token_created", "scim_token", "scim_token.created"),
    ("account.scim_token_revoked", "scim_token", "scim_token.revoked"),
    ("account.scim_settings_changed", "scim_token", "scim_token.changed"),
    ("account.ip_allowlist_changed", "ip_allowlist", "ip_allowlist.changed"),
    ("account.ip_access_refused", "ip_allowlist", "ip_allowlist.access_refused"),
    ("account.session_policy_changed", "session_policy", "session_policy.changed"),
    ("account.user_locked_out", "user", "user.locked_out"),
    ("account.user_unlocked", "user", "user.unlocked"),
    ("account.saml_config_changed", "sso_config", "sso_config.changed"),
    ("account.saml_config_removed", "sso_config", "sso_config.removed"),
    ("account.api_key_created", "api_key", "api_key.created"),
    ("account.api_key_revoked", "api_key", "api_key.revoked"),
    ("account.oauth_grant_created", "oauth_grant", "oauth_grant.created"),
    ("account.oauth_grant_revoked", "oauth_grant", "oauth_grant.revoked"),
    ("purchase.order_generated", "purchase_order", "purchase_order.created"),
    ("purchase.order_sent", "purchase_order", "purchase_order.sent"),
    ("purchase.order_not_sent", "purchase_order", "purchase_order.not_sent"),
    ("purchase.supplier_confirmed", "purchase_order", "purchase_order.supplier_confirmed"),
    ("purchase.supplier_changes_proposed", "purchase_order", "purchase_order.supplier_changes_proposed"),
    ("purchase.supplier_change_accepted", "purchase_order", "purchase_order.supplier_change_accepted"),
    ("purchase.supplier_link_reopened", "purchase_order", "purchase_order.supplier_link_reopened"),
    ("purchase.supplier_link_revoked", "purchase_order", "purchase_order.supplier_link_revoked"),
    ("purchase.reception_recorded", "purchase_order", "purchase_order.received"),
    ("purchase.reception_undone", "purchase_order", "purchase_order.reception_undone"),
    ("purchase.order_unsent", "purchase_order", "purchase_order.unsent"),
    ("purchase.order_paid", "purchase_order", "purchase_order.paid"),
    ("purchase.order_unpaid", "purchase_order", "purchase_order.unpaid"),
    ("purchase.order_cancelled", "purchase_order", "purchase_order.cancelled"),
    ("purchase.order_uncancelled", "purchase_order", "purchase_order.uncancelled"),
    ("purchase.approval_requested", "purchase_order", "purchase_order.approval_requested"),
    ("purchase.approval_approved", "purchase_order", "purchase_order.approval_approved"),
    ("purchase.approval_rejected", "purchase_order", "purchase_order.approval_rejected"),
    ("approval_delegation.created", "approval_delegation", "approval_delegation.created"),
    ("approval_delegation.revoked", "approval_delegation", "approval_delegation.revoked"),
    ("purchase.approval_level_approved", "purchase_order", "purchase_order.approval_level_approved"),
    ("purchase.order_cost_center_set", "purchase_order", "purchase_order.cost_center_set"),
    ("cost_center.created", "cost_center", "cost_center.created"),
    ("cost_center.updated", "cost_center", "cost_center.updated"),
    ("approval_chain.created", "approval_chain", "approval_chain.created"),
    ("approval_chain.updated", "approval_chain", "approval_chain.updated"),
    ("purchase.approval_links_sent", "purchase_order", "purchase_order.approval_links_sent"),
    ("purchase.approval_links_revoked", "purchase_order", "purchase_order.approval_links_revoked"),
    ("forecast.adjusted", "forecast_adjustment", "forecast_adjustment.created"),
    ("forecast.spike_excluded", "spike_edit", "spike_edit.created"),
    ("forecast.spike_restored", "spike_edit", "spike_edit.reverted"),
    ("forecast.analogy_defined", "sku_analogy", "sku_analogy.created"),
    ("forecast.analogy_reverted", "sku_analogy", "sku_analogy.reverted"),
    ("committed_demand.created", "committed_demand", "committed_demand.created"),
    ("committed_demand.imported", "committed_demand", "committed_demand.imported"),
    ("committed_demand.changed", "committed_demand", "committed_demand.changed"),
    ("customer_portal.link_created", "customer_portal_link", "customer_portal_link.created"),
    ("customer_portal.link_revoked", "customer_portal_link", "customer_portal_link.revoked"),
    ("customer_portal.link_reopened", "customer_portal_link", "customer_portal_link.reopened"),
    ("customer_portal.link_updated", "customer_portal_link", "customer_portal_link.updated"),
    ("customer_portal.promise_set", "customer_portal_link", "customer_portal_link.promise_set"),
    ("customer_portal.received", "customer_portal_link", "customer_portal_link.acknowledged"),
    ("customer_portal.date_objected", "customer_portal_link", "customer_portal_link.date_objected"),
    ("allocation.priorities_changed", "stock_allocation", "stock_allocation.priorities_changed"),
    ("allocation.applied", "stock_allocation", "stock_allocation.applied"),
    ("allocation.released", "stock_allocation", "stock_allocation.released"),
    ("supply_contract.created", "supply_contract", "supply_contract.created"),
    ("supply_contract.revised", "supply_contract", "supply_contract.revised"),
    ("supply_contract.status_changed", "supply_contract", "supply_contract.status_changed"),
    ("currency_rate.created", "currency_rate", "currency_rate.created"),
    ("currency_rate.changed", "currency_rate", "currency_rate.changed"),
    ("currency_rate.deleted", "currency_rate", "currency_rate.deleted"),
    ("recurring_delivery.created", "recurring_delivery", "recurring_delivery.created"),
    ("recurring_delivery.revised", "recurring_delivery", "recurring_delivery.revised"),
    ("recurring_delivery.status_changed", "recurring_delivery", "recurring_delivery.status_changed"),
    ("supply_contract.renewed", "supply_contract", "supply_contract.renewed"),
    ("purchase_budget.created", "purchase_budget", "purchase_budget.created"),
    ("purchase_budget.revised", "purchase_budget", "purchase_budget.revised"),
    ("purchase_budget.exceeded", "purchase_budget", "purchase_budget.exceeded"),
    ("purchase_budget.override", "purchase_budget", "purchase_budget.override"),
    ("demand_plan.created", "demand_plan", "demand_plan.created"),
    ("demand_plan.submitted", "demand_plan", "demand_plan.submitted"),
    ("demand_plan.approved", "demand_plan", "demand_plan.approved"),
    ("demand_plan.rejected", "demand_plan", "demand_plan.rejected"),
    ("demand_plan.commented", "demand_plan", "demand_plan.commented"),
    ("consensus.adjustment_submitted", "consensus_adjustment", "consensus_adjustment.submitted"),
    ("consensus.version_proposed", "consensus_version", "consensus_version.proposed"),
    ("consensus.version_approved", "consensus_version", "consensus_version.approved"),
    ("consensus.version_rejected", "consensus_version", "consensus_version.rejected"),
    ("consensus.version_withdrawn", "consensus_version", "consensus_version.withdrawn"),
    ("consensus.rule_changed", "consensus_rule", "consensus_rule.changed"),
    ("data.stock_imported", "bulk_import", "bulk_import.stock"),
    ("data.stock_import_partial", "bulk_import", "bulk_import.stock"),
    ("data.suppliers_imported", "bulk_import", "bulk_import.suppliers"),
    ("data.suppliers_import_partial", "bulk_import", "bulk_import.suppliers"),
    ("data.orders_imported", "bulk_import", "bulk_import.purchase_orders"),
    ("data.orders_import_partial", "bulk_import", "bulk_import.purchase_orders"),
    ("data.transfer_created", "transfer", "transfer.created"),
    ("data.transfer_requested", "transfer", "transfer.requested"),
    ("data.transfer_approved", "transfer", "transfer.approved"),
    ("data.transfer_rejected", "transfer", "transfer.rejected"),
    ("data.transfer_reversed", "transfer", "transfer.reversed"),
    ("data.shrinkage_recorded", "shrinkage", "shrinkage.recorded"),
    ("data.stock_count_applied", "stock_count", "stock_count.applied"),
    ("org.link_created", "organization", "organization.link_created"),
    ("org.link_accepted", "organization", "organization.link_accepted"),
    ("org.link_revoked", "organization", "organization.link_revoked"),
    ("org.grant_added", "organization", "organization.grant_added"),
    ("org.grant_removed", "organization", "organization.grant_removed"),
    ("api_write", "api_call", "api_call.write"),
    ("billing.plan_activated", "billing", "billing.plan_activated"),
    ("billing.plan_downgraded", "billing", "billing.plan_downgraded"),
    ("billing.payment_failed", "billing", "billing.payment_failed"),
    ("billing.subscription_changed", "billing", "billing.subscription_changed"),
    ("audit_stream.auto_disabled", "audit_stream", "audit_stream.auto_disabled"),
    ("scheduled_report.auto_paused", "report_schedule", "report_schedule.auto_paused"),
    ("scheduled_report.unsubscribed", "report_schedule", "report_schedule.unsubscribed"),
];

fn sorted_unique(mut v: Vec<String>) -> Vec<String> {
    v.sort();
    v.dedup();
    v
}

pub fn route(method: &str, template: &str) -> Option<&'static AuditRoute> {
    ROUTES.iter().find(|r| r.method == method && r.template == template)
}

pub fn legacy(stored: &str) -> Option<(&'static str, &'static str)> {
    LEGACY.iter().find(|(s, ..)| *s == stored).map(|(_, t, a)| (*t, *a))
}

pub fn audit_action(action: &str) -> String {
    format!("{PREFIX}{action}")
}

/// `TARGET_TYPES`.
pub fn target_types() -> Vec<String> {
    sorted_unique(
        ROUTES.iter().map(|r| r.target_type.to_string())
            .chain(LEGACY.iter().map(|(_, t, _)| t.to_string()))
            .collect(),
    )
}

/// `service.audit_actions()`.
pub fn audit_actions() -> Vec<String> {
    sorted_unique(
        ROUTES.iter().map(|r| r.action.to_string())
            .chain(LEGACY.iter().map(|(_, _, a)| a.to_string()))
            .collect(),
    )
}

/// `actions_for_target_type`.
pub fn actions_for_target_type(target_type: &str) -> Vec<String> {
    sorted_unique(
        ROUTES.iter().filter(|r| r.target_type == target_type).map(|r| audit_action(r.action))
            .chain(LEGACY.iter().filter(|(_, t, _)| *t == target_type).map(|(s, ..)| s.to_string()))
            .collect(),
    )
}

/// `all_stored_actions`.
pub fn all_stored_actions() -> Vec<String> {
    sorted_unique(
        ROUTES.iter().map(|r| audit_action(r.action))
            .chain(LEGACY.iter().map(|(s, ..)| s.to_string()))
            .collect(),
    )
}

/// `service._stored_for_action`: the catalogued name first, then the legacy
/// names in LEGACY order.
pub fn stored_for_action(action: &str) -> Vec<String> {
    let mut stored = Vec::new();
    if ROUTES.iter().any(|r| r.action == action) {
        stored.push(audit_action(action));
    }
    stored.extend(LEGACY.iter().filter(|(_, _, a)| *a == action).map(|(s, ..)| s.to_string()));
    stored
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The sizes are COMPUTED from `backend/audit/catalog.py` (the source of
    /// truth), not copied into this file: a new audit action no longer needs a
    /// magic number edited on this side, and a one-sided edit still fails.
    #[test]
    fn vocabularies_have_the_python_sizes() {
        use std::collections::BTreeSet;
        let src = include_str!("../../../backend/audit/catalog.py").replace("\r\n", "\n");
        let routes_main = src.split("ROUTES: dict").nth(1).unwrap().split("\n}\n").next().unwrap();
        // Routes only the Rust API serves live in a second dict (`RUST_ONLY_ROUTES`) that is
        // merged into ROUTES at import time, so both blocks are the catalogue.
        let routes_rust_only = src.split("RUST_ONLY_ROUTES: dict").nth(1).unwrap().split("\n}\n").next().unwrap();
        let routes_block = format!("{routes_main}\n{routes_rust_only}");
        let legacy_block = src.split("LEGACY: dict").nth(1).unwrap().split("\n}\n").next().unwrap();
        let route_re = regex::Regex::new(r#"\("(\w+)",\s*"[^"]+"\):\s*_r\("([\w.]+)",\s*"(\w+)""#).unwrap();
        let legacy_re = regex::Regex::new(r#""([\w.]+)":\s*\("(\w+)",\s*"([\w.]+)"\)"#).unwrap();
        let py_routes: Vec<(String, String)> =
            route_re.captures_iter(&routes_block).map(|c| (c[2].to_string(), c[3].to_string())).collect();
        let py_legacy: Vec<(String, String, String)> = legacy_re
            .captures_iter(legacy_block)
            .map(|c| (c[1].to_string(), c[2].to_string(), c[3].to_string()))
            .collect();
        assert_eq!(ROUTES.len(), py_routes.len(), "ROUTES differ from backend/audit/catalog.py");
        assert_eq!(LEGACY.len(), py_legacy.len(), "LEGACY differs from backend/audit/catalog.py");
        let targets: BTreeSet<&str> = py_routes.iter().map(|r| r.1.as_str())
            .chain(py_legacy.iter().map(|l| l.1.as_str())).collect();
        let actions: BTreeSet<&str> = py_routes.iter().map(|r| r.0.as_str())
            .chain(py_legacy.iter().map(|l| l.2.as_str())).collect();
        let stored: BTreeSet<String> = py_routes.iter().map(|r| format!("audit.{}", r.0))
            .chain(py_legacy.iter().map(|l| l.0.clone())).collect();
        assert_eq!(target_types().len(), targets.len());
        assert_eq!(audit_actions().len(), actions.len());
        assert_eq!(all_stored_actions().len(), stored.len());
        // and the entries themselves, not only how many
        let ours: BTreeSet<(String, String, String)> =
            LEGACY.iter().map(|(s, t, a)| (s.to_string(), t.to_string(), a.to_string())).collect();
        assert_eq!(ours, py_legacy.into_iter().collect::<BTreeSet<_>>());
        assert!(target_types().contains(&"audit_log".to_string()));
        assert!(all_stored_actions().contains(&"api_write".to_string()));
        assert_eq!(stored_for_action("bulk_import.stock"),
            vec!["data.stock_imported".to_string(), "data.stock_import_partial".to_string()]);
        assert_eq!(route("DELETE", "/webhooks/{webhook_id}").unwrap().target_param, Some("webhook_id"));
    }

    /// ROUTES and LEGACY re-counted from the Python source, so an entry added
    /// on one side only turns this red before any contract run.
    #[test]
    fn entry_counts_are_read_from_catalog_py() {
        let src = include_str!("../../../backend/audit/catalog.py").replace("\r\n", "\n");
        let block = |head: &str| src.split(head).nth(1).unwrap().split("\n}\n").next().unwrap().to_string();
        // `RUST_ONLY_ROUTES` is merged into ROUTES at import (`ROUTES.update(...)`),
        // so the catalogue is both blocks.
        let routes = format!(
            "{}\n{}",
            block("\nROUTES: dict[tuple[str, str], AuditRoute] = {"),
            block("RUST_ONLY_ROUTES: dict[tuple[str, str], AuditRoute] = {"),
        );
        let legacy = block("LEGACY: dict[str, tuple[str, str]] = {");
        let route_keys = regex::Regex::new(r#"(?m)^\s+\("(GET|POST|PUT|PATCH|DELETE)", "[^"]+"\):"#).unwrap();
        let legacy_keys = regex::Regex::new(r#"(?m)^\s+"[a-z_.]+":\s+\("#).unwrap();
        assert!(src.contains("ROUTES.update(RUST_ONLY_ROUTES)"), "catalog.py no longer merges RUST_ONLY_ROUTES");
        assert_eq!(route_keys.find_iter(&routes).count(), ROUTES.len());
        assert_eq!(legacy_keys.find_iter(&legacy).count(), LEGACY.len());
    }
}
