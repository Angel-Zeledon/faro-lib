"""
Tenant data export (ZIP) and cascade delete — Costa Rica Ley 8968 / GDPR-style
right to export and erasure.

Every query here is scoped by tenant_id (or, for the `tenants` row itself, by
id) so a request for one tenant can never surface another tenant's rows.
Secrets are never exported: `hashed_password`, refresh-token hashes,
password-change-code hashes, API-key hashes and webhook signing secrets are
either excluded via an explicit column list or the whole table is omitted
(see _OMITTED_FROM_EXPORT below).

FK cascade note (verified against backend/db/migrations.py): `tenants(id)` is
declared `ON DELETE CASCADE` on exactly four child tables — users, sessions,
datasets, jobs — plus whatever cascades transitively from those (e.g.
refresh_tokens/pw_change_codes/user_permissions via users; session_configs/
session_results/training_logs via sessions). Every OTHER tenant-scoped table
(inventory_stock, suppliers, inventory_po_log/items, documents, api_keys,
webhooks, chats, etc.) declares `tenant_id TEXT NOT NULL` with NO foreign key
at all, so a bare `DELETE FROM tenants` would silently orphan that data
instead of erasing it. `delete_tenant()` below therefore deletes every
tenant-scoped table explicitly, children-before-parents, inside one
transaction, and only then deletes the `tenants` row (which cascades
whatever the explicit list already emptied).
"""
import io
import json
import logging
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from backend.config import settings
from backend.db.connection import get_conn, query, query_one
from backend.errors import AppError

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# Export
# ─────────────────────────────────────────────────────────────────────────────

# (file stem, table, SELECT column list). "*" means every column is safe to
# export; an explicit list is used wherever a column must be excluded.
_EXPORT_SPECS: list[tuple[str, str, str]] = [
    ("users", "users",
     "id, tenant_id, email, full_name, role, email_verified, status, "
     "last_login_at, pending_email, whatsapp_number, terms_accepted_at, "
     "terms_version, created_at, updated_at"),
    ("datasets", "datasets", "*"),
    ("sessions", "sessions", "*"),
    ("session_configs", "session_configs", "*"),
    ("session_results", "session_results", "*"),
    ("training_logs", "training_logs", "*"),
    ("jobs", "jobs", "*"),
    ("inventory_stock", "inventory_stock", "*"),
    ("inventory_snapshots", "inventory_snapshots", "*"),
    ("inventory_events", "inventory_events", "*"),
    ("inventory_event_multipliers", "inventory_event_multipliers", "*"),
    ("promotions", "promotions", "*"),
    ("inventory_po_log", "inventory_po_log", "*"),
    ("inventory_po_items", "inventory_po_items", "*"),
    # Supplier confirmation links. The link's token hash is a credential and is
    # never exported — who was asked, when, and what they answered is.
    ("po_confirmation_requests", "po_confirmation_requests",
     "id, tenant_id, po_log_id, supplier, requested_date, language, expires_at, "
     "revoked_at, revoked_by, created_by, created_at, token_issued_at, "
     "last_viewed_at, submitted_at, reopened_at, reopened_by, delivered_at"),
    ("po_line_confirmations", "po_line_confirmations", "*"),
    ("po_confirmation_acceptances", "po_confirmation_acceptances", "*"),
    ("supplier_invoices", "supplier_invoices", "*"),
    # Customer portal links. The link's token hash is a credential and is never
    # exported (nor is the keyed address hash of an answer).
    ("customer_portal_links", "customer_portal_links",
     "id, tenant_id, customer, customer_key, language, share_dates, expires_at, "
     "revoked_at, revoked_by, created_by, created_at, last_viewed_at, reopened_at, "
     "reopened_by"),
    ("customer_portal_promised_dates", "customer_portal_promised_dates", "*"),
    ("customer_portal_events", "customer_portal_events",
     "id, tenant_id, link_id, commitment_id, response, comment, created_at"),
    ("inventory_shrinkage", "inventory_shrinkage", "*"),
    ("stock_counts", "stock_counts", "*"),
    ("stock_count_lines", "stock_count_lines", "*"),
    ("stock_adjustments", "stock_adjustments", "*"),
    ("inventory_overstock_snapshots", "inventory_overstock_snapshots", "*"),
    ("inventory_roi_email_log", "inventory_roi_email_log", "*"),
    ("suppliers", "suppliers", "*"),
    ("sku_suppliers", "sku_suppliers", "*"),
    ("supplier_lead_time_obs", "supplier_lead_time_obs", "*"),
    ("po_reception_stock_events", "po_reception_stock_events", "*"),
    ("supplier_price_breaks", "supplier_price_breaks", "*"),
    ("bom_items", "bom_items", "*"),
    ("warehouses", "warehouses", "*"),
    ("documents", "documents", "*"),
    # What the person typed on the feedback dialog. The screenshot FILES travel
    # in the zip too (feedback_screenshots/), see build_export_zip.
    ("feedback_reports", "feedback_reports", "*"),
    # Who took which training test, when, and the score.
    ("learning_attempts", "learning_attempts", "*"),
    ("chats", "chats", "*"),
    ("chat_messages", "chat_messages", "*"),
    ("accuracy_snapshots", "accuracy_snapshots", "*"),
    ("forecast_overrides", "forecast_overrides", "*"),
    ("forecast_adjustments", "forecast_adjustments", "*"),
    ("committed_demand", "committed_demand", "*"),
    ("inventory_lots", "inventory_lots", "*"),
    ("allocation_customer_priorities", "allocation_customer_priorities", "*"),
    ("allocation_tier_policy", "allocation_tier_policy", "*"),
    ("allocation_runs", "allocation_runs", "*"),
    ("stock_reservations", "stock_reservations", "*"),
    ("supply_contracts", "supply_contracts", "*"),
    ("recurring_delivery_schedules", "recurring_delivery_schedules", "*"),
    ("purchase_budgets", "purchase_budgets", "*"),
    # Multicurrency: the tenant's own exchange-rate table (what its orders
    # were valued at); a PO line keeps the rate it used, this keeps the rest.
    ("exchange_rates", "exchange_rates", "*"),
    ("demand_plan_versions", "demand_plan_versions", "*"),
    ("demand_plan_version_events", "demand_plan_version_events", "*"),
    ("consensus_settings", "consensus_settings", "*"),
    ("consensus_members", "consensus_members", "*"),
    ("consensus_submissions", "consensus_submissions", "*"),
    ("consensus_versions", "consensus_versions", "*"),
    ("consensus_version_events", "consensus_version_events", "*"),
    ("consensus_evidence", "consensus_evidence", "*"),
    ("spike_edits", "spike_edits", "*"),
    ("tenant_modules", "tenant_modules", "*"),
    ("quality_datasets", "quality_datasets", "*"),
    ("quality_runs", "quality_runs", "*"),
    ("quality_analyses", "quality_analyses", "*"),
    ("procurement_quotes", "procurement_quotes", "*"),
    ("procurement_quote_lines", "procurement_quote_lines", "*"),
    ("pricing_settings", "pricing_settings", "*"),
    ("pricing_price_log", "pricing_price_log", "*"),
    ("pricing_competitor_prices", "pricing_competitor_prices", "*"),
    ("pricing_analysis", "pricing_analysis", "*"),
    ("pricing_elasticity", "pricing_elasticity", "*"),
    ("pricing_recommendations", "pricing_recommendations", "*"),
    # Online-store connections: everything but the encrypted credentials and the
    # one-time authorisation hashes.
    ("commerce_connections", "commerce_connections",
     "id, tenant_id, vendor, name, shop_ref, status, enabled, sync_stock, sales_dataset_id, "
     "stock_profile_id, interval_minutes, window_days, history_days, reforecast_on_change, "
     "latest_date, tested_at, last_run_at, last_ok_at, last_changed_at, last_error_code, "
     "stock_state, created_by, created_at, updated_at"),
    # Accounting connections: the same, without credentials or authorisation hashes.
    ("accounting_connections", "accounting_connections",
     "id, tenant_id, vendor, name, company_ref, company_name, status, enabled, interval_minutes, "
     "stock_profile_id, tested_at, previewed_at, last_run_at, last_ok_at, last_error_code, "
     "created_by, created_at, updated_at"),
    ("spike_edit_applications", "spike_edit_applications", "*"),
    ("sku_analogies", "sku_analogies", "*"),
    # Inventory sync: the profiles (no secrets live here; the connection's
    # password stays on the data source) and the run log.
    ("inventory_sync_profiles", "inventory_sync_profiles", "*"),
    ("inventory_sync_runs", "inventory_sync_runs", "*"),
    ("po_approval_rules", "po_approval_rules", "*"),
    ("po_autopilot_rules", "po_autopilot_rules", "*"),
    ("po_autopilot_runs", "po_autopilot_runs", "*"),
    ("po_approvals", "po_approvals", "*"),
    ("po_approval_delegations", "po_approval_delegations", "*"),
    ("po_approval_steps", "po_approval_steps", "*"),
    ("cost_centers", "cost_centers", "*"),
    ("approval_chains", "approval_chains", "*"),
    ("approval_chain_bands", "approval_chain_bands", "*"),
    # Decision links: who was sent one, when, and whether it was used. The
    # token hash is a credential and is never exported.
    ("po_approval_links", "po_approval_links",
     "id, tenant_id, po_log_id, approval_id, approver_id, scope, channel, expires_at, "
     "created_by, created_at, issued_at, last_viewed_at, used_at, used_decision, "
     "revoked_at, revoked_by, revoked_reason"),
    ("scheduled_jobs", "scheduled_jobs", "*"),
    ("schedule_runs", "schedule_runs", "*"),
    ("session_manifests", "session_manifests", "*"),
    ("session_accuracy_tracking", "session_accuracy_tracking", "*"),
    # The address token is a credential: only who may send, never the token.
    ("inbound_email_addresses", "inbound_email_addresses",
     "tenant_id, allowed_senders, created_at, rotated_at"),
    ("inbound_email_messages", "inbound_email_messages", "*"),
    # key_hash / secret are never exported — only metadata about the key/hook.
    ("api_keys", "api_keys", "id, tenant_id, name, last_used, created_at"),
    # Calls per key per day: what a call-based bill is computed from.
    ("api_usage_daily", "api_usage_daily", "*"),
    # Connected AI apps (OAuth): who approved which client, at what level, and
    # whether it was revoked. Token and code hashes are credentials and are
    # never exported; one-time codes are erased but not exported.
    ("oauth_grants", "oauth_grants",
     "id, tenant_id, user_id, client_id, scope, resource, created_at, last_used_at, "
     "revoked_at, revoked_by, revoked_reason"),
    ("webhooks", "webhooks",
     "id, tenant_id, url, events, created_at, created_by, warehouse_scope, "
     "disabled_at, disabled_reason, failure_days, last_failure_on, secret_rotated_at"),
    # The delivery log without the payload (the receiver has it). The
    # once-per-transition state table is internal bookkeeping, erased but not
    # exported.
    ("webhook_deliveries", "webhook_deliveries",
     "id, tenant_id, webhook_id, event_id, event_type, is_test, status, attempts, "
     "last_status_code, last_error, next_attempt_at, created_at, last_attempt_at, "
     "delivered_at"),
    # The message outbox without its payload: `params` can hold a one-time
    # code or a link while a row is pending (scrubbed when it ends).
    ("outbound_messages", "outbound_messages",
     "id, tenant_id, channel, kind, recipient, status, attempts, next_attempt_at, expires_at, "
     "last_error, created_by, created_at, last_attempt_at, sent_at"),
    # The audit stream destination: where, whether it is on and how far it got.
    # Never the signing secret.
    ("audit_streams", "audit_streams",
     "tenant_id, url, enabled, disabled_at, disabled_reason, cursor_xid, cursor_seq, "
     "batch_size, consecutive_failures, failure_days, last_error, last_status_code, "
     "last_attempt_at, last_success_at, delivered_records, created_by, created_at, "
     "updated_at, secret_rotated_at"),
    ("audit_stream_deliveries", "audit_stream_deliveries", "*"),
    # Scheduled management reports: the definition, who gets it, the external
    # addresses an admin allowed, and what each period sent.
    ("report_schedules", "report_schedules", "*"),
    ("report_schedule_recipients", "report_schedule_recipients", "*"),
    ("report_external_allowlist", "report_external_allowlist", "*"),
    ("report_schedule_runs", "report_schedule_runs", "*"),
    ("user_permissions", "user_permissions", "*"),
    ("custom_roles", "custom_roles", "*"),
    # Which sign-in providers each person linked. Who they are at Google /
    # Microsoft / Apple is the person's data, so it travels with the export.
    ("user_identities", "user_identities",
     "id, user_id, tenant_id, provider, subject, email, created_at, last_used_at"),
    # SCIM provisioning. The token travels as metadata only - never its hash.
    ("scim_tokens", "scim_tokens",
     "id, tenant_id, manage_admins, created_at, created_by, last_used_at, "
     "revoked_at, revoked_by"),
    ("scim_events", "scim_events", "*"),
    ("scim_user_links", "scim_user_links", "*"),
    ("ip_allowlist_policies", "ip_allowlist_policies", "*"),
    ("ip_allowlist_entries", "ip_allowlist_entries", "*"),
    # The tenant's session and password policy: limits only, no secret.
    ("tenant_session_policies", "tenant_session_policies", "*"),
    # The company's own AI provider: which one, which model and its health.
    # The key's ciphertext and its hint are credentials and never exported.
    ("tenant_ai_providers", "tenant_ai_providers",
     "tenant_id, provider, model, base_url, organization, project, temperature, "
     "max_tokens, enabled, created_at, created_by, updated_at, updated_by, "
     "last_test_at, last_test_ok, last_test_code, last_success_at, last_failure_at, "
     "last_failure_code, consecutive_failures"),
    ("ai_provider_usage_daily", "ai_provider_usage_daily", "*"),
    # Voice mode's daily usage against its ceilings (calls, seconds of audio).
    ("voice_usage_daily", "voice_usage_daily", "*"),
    # Paying for the plan. No secret lives in these tables (keys and webhook
    # secrets are instance configuration, never per tenant); the provider ids
    # are the tenant's own records at Stripe / PayPal, so they travel.
    ("billing_customers", "billing_customers", "*"),
    ("billing_subscriptions", "billing_subscriptions", "*"),
    ("billing_events", "billing_events", "*"),
    # Data contract v2 (backend/contract/): every load with its findings, before-images and
    # recipes. The server-side file path and the worker lease are internal and stay out; the
    # uploaded files themselves travel under loads/<id>/ (see build_export_zip).
    ("items", "items", "*"),
    ("item_uoms", "item_uoms", "*"),
    ("customers", "customers", "*"),
    ("price_lists", "price_lists", "*"),
    ("location_calendars", "location_calendars", "*"),
    ("legal_entities", "legal_entities", "*"),
    ("data_loads", "data_loads",
     "id, tenant_id, source_id, entity, contract_version, mode, scope, recipe_id, recipe_revision, "
     "answers, manifest, status, counts, file_sha256, no_changes_of, created_by, created_at, "
     "updated_at, applied_at, undone_at, error"),
    ("data_load_issues", "data_load_issues", "*"),
    ("data_load_changes", "data_load_changes", "*"),
    ("load_recipes", "load_recipes", "*"),
]

# Load files bigger than this (or past the total) are listed in the manifest, not archived: the
# archive is built in memory.
_LOAD_FILE_MAX_BYTES = 25 * 1024 * 1024
_LOAD_FILES_TOTAL_MAX_BYTES = 200 * 1024 * 1024

# Deliberately NOT exported: pure security/credential artifacts, not "the
# tenant's data" in the Ley 8968 / GDPR sense — refresh_tokens and
# pw_change_codes store only hashes anyway, and auth_rate_events is keyed by a
# generic rate-limit key (may mix identifiers across tenants), not owned rows.
_OMITTED_FROM_EXPORT = (
    "refresh_tokens", "pw_change_codes", "auth_rate_events",
    # MFA: an encrypted TOTP secret, hashed recovery codes and challenge tokens.
    "user_mfa", "user_mfa_recovery_codes", "mfa_challenges",
)


def _json_default(obj: Any) -> str:
    if isinstance(obj, datetime):
        return obj.isoformat()
    return str(obj)


def _dump(rows: Any) -> bytes:
    return json.dumps(rows, default=_json_default, indent=2, ensure_ascii=False).encode("utf-8")


def build_export_zip(tenant_id: str) -> bytes:
    """
    Builds an in-memory ZIP with one JSON file per tenant-owned table plus a
    manifest.json. Returns the ZIP's raw bytes.
    """
    tenant = query_one("SELECT * FROM tenants WHERE id = %s", (tenant_id,))
    if tenant is None:
        raise AppError("tenant_not_found", "Tenant not found", status_code=404)

    buf = io.BytesIO()
    manifest: dict[str, Any] = {
        "tenant_id": tenant_id,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "tables": {},
        "omitted": list(_OMITTED_FROM_EXPORT),
    }

    with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("tenant.json", _dump(tenant))
        manifest["tables"]["tenant"] = 1

        for stem, table, cols in _EXPORT_SPECS:
            rows = query(f"SELECT {cols} FROM {table} WHERE tenant_id = %s", (tenant_id,))
            if table == "session_results":
                # The compressed forecasts leave as readable JSON, never as bytes.
                from backend.db.session_store import decode_forecasts
                rows = [{**{k: v for k, v in r.items() if k != "forecasts_z"},
                         "forecasts": decode_forecasts(r)} for r in rows]
            zf.writestr(f"{stem}.json", _dump(rows))
            manifest["tables"][stem] = len(rows)

        # The tenant's side of the organization hierarchy. A child never gets
        # the parent's identity (see organizations/service.py export_rows).
        from backend.organizations.service import export_rows as _org_rows
        for stem, rows in _org_rows(tenant_id).items():
            zf.writestr(f"{stem}.json", _dump(rows))
            manifest["tables"][stem] = len(rows)

        # The screenshots are the tenant's data like any uploaded file: they
        # travel with the export, under the report id that names them.
        shots = 0
        for row in query(
            "SELECT screenshot_path FROM feedback_reports "
            "WHERE tenant_id = %s AND screenshot_path IS NOT NULL", (tenant_id,),
        ):
            try:
                from backend.feedback.service import screenshot_abspath
                f = screenshot_abspath(tenant_id, row["screenshot_path"])
                if f.is_file():
                    zf.write(f, f"feedback_screenshots/{f.name}")
                    shots += 1
            except (OSError, ValueError) as exc:
                log.warning("export: skipped a feedback screenshot: %s", exc)
        manifest["feedback_screenshots"] = shots

        # The files behind the loads (uploads and pushed rows). One that is too big for an
        # in-memory archive is named in the manifest instead of silently dropped.
        from backend.storage import paths
        sent, skipped, total = 0, [], 0
        for row in query("SELECT id, file_path FROM data_loads WHERE tenant_id = %s AND file_path IS NOT NULL "
                         "ORDER BY created_at", (tenant_id,)):
            folder = paths.load_dir(tenant_id, row["id"]).resolve()
            f = Path(row["file_path"]).resolve()
            if folder not in f.parents or not f.is_file():
                continue
            size = f.stat().st_size
            if size > _LOAD_FILE_MAX_BYTES or total + size > _LOAD_FILES_TOTAL_MAX_BYTES:
                skipped.append(row["id"])
                continue
            zf.write(f, f"loads/{row['id']}/{f.name}")
            sent, total = sent + 1, total + size
        manifest["load_files"] = sent
        manifest["load_files_skipped"] = skipped

        zf.writestr("manifest.json", json.dumps(manifest, indent=2, ensure_ascii=False))

    return buf.getvalue()


# ─────────────────────────────────────────────────────────────────────────────
# Cascade delete
# ─────────────────────────────────────────────────────────────────────────────

# Tenant-scoped tables NOT covered by an FK cascade from `tenants`, deleted
# explicitly, children-before-parents so no live FK constraint is ever
# tripped (see module docstring for the verification against migrations.py).
_DELETE_ORDER: list[str] = [
    # Both added 2026-09-13. They DO carry `REFERENCES tenants(id) ON DELETE
    # CASCADE`, so their rows were already going with the tenant — the
    # behavioural test proves it. They are listed anyway because this list is
    # the reviewable answer to "what belongs to a tenant", and a table that is
    # only cleaned by a cascade is one `ON DELETE` clause away from being
    # forgotten for real. The guard that names them is doing its job.
    "service_config",
    "training_run_metrics",
    # Added with the SSO and persisted-model work. All three carry
    # `REFERENCES tenants(id) ON DELETE CASCADE`, so the rows already left with
    # the tenant; listed because this list is the reviewable answer to "what
    # belongs to a tenant".
    "sso_domains",
    "sso_providers",
    "saml_providers",   # 2026-10-06, cascades from tenants like its OIDC sibling
    # SCIM (2026-10-05): all three cascade from tenants (the links also from
    # users); listed for the same reason. Links before `users` below.
    "scim_events",
    "scim_user_links",
    "scim_tokens",
    # IP allowlist: both cascade from tenants; listed for the same reason.
    "ip_allowlist_entries",
    "ip_allowlist_policies",
    # Session and password policy (cascades from tenants; listed for the same reason).
    "tenant_session_policies",
    # A company's own AI provider and its usage (both cascade from tenants).
    "ai_provider_usage_daily",
    "tenant_ai_providers",
    # Voice mode's daily usage (cascades from tenants; listed for the same reason).
    "voice_usage_daily",
    "model_artifacts",
    # Data feeds (2026-11-09): sales kept in step with a database, file drops
    # (ledger before its sources) and the ERP's own numbers written back on
    # purchase orders. The file-drop tables cascade from tenants; listed for the
    # same reason as the rest. `sales_syncs` and `po_erp_references` are only
    # cleaned here.
    "sales_syncs",
    "commerce_connections",
    "accounting_connections",
    "file_drop_files",
    "file_drop_sources",
    "po_erp_references",
    # Billing (2026-10-05). The first two cascade from tenants; the event log
    # has no FK (an event may name no known tenant) and is only removed here.
    # Erasing the tenant does NOT cancel a live subscription at the provider:
    # whoever erases a paying account cancels it there first.
    "billing_events",
    "billing_subscriptions",
    "billing_customers",
    "upgrade_requests",
    "whatsapp_conversations",
    "chat_messages",
    "chats",
    "po_approval_delegations",
    "po_approval_steps",
    "po_approval_links",
    "po_approvals",
    "po_approval_rules",
    # Purchasing autopilot (both cascade from tenants; listed for review).
    "po_autopilot_runs",
    "po_autopilot_rules",
    "approval_chain_bands",
    "approval_chains",
    "cost_centers",
    "forecast_adjustments",
    # Customer portal (2026-10-06): all three cascade from tenants (the promised
    # dates also from the commitment they belong to, so they go first here);
    # listed because this list is the reviewable answer to "what belongs to a
    # tenant". Answers before the links they hang from.
    "customer_portal_events",
    "customer_portal_promised_dates",
    "customer_portal_links",
    # Stock allocation (advisory data; all four cascade from tenants).
    "stock_reservations",
    "allocation_runs",
    "allocation_tier_policy",
    "allocation_customer_priorities",
    "committed_demand",
    "inventory_lots",
    "supply_contracts",
    "recurring_delivery_schedules",
    "purchase_budgets",
    # Nothing references a rate row by FK (a PO line copies the rate and keeps
    # the id as plain text), so it can go at any point.
    "exchange_rates",
    # Demand plan versions are permanent (immutable rows); only whole-tenant
    # erasure removes them. Events first: they reference their version.
    "demand_plan_version_events",
    "demand_plan_versions",
    # The consensus ledgers: events reference their version, so they go first.
    "consensus_version_events",
    "consensus_versions",
    "consensus_submissions",
    "consensus_members",
    "consensus_settings",
    "consensus_evidence",
    "spike_edit_applications",
    "spike_edits",
    "quality_analyses",
    "quality_runs",
    "quality_datasets",
    # Procurement module: lines reference their quote, so they go first.
    "procurement_quote_lines",
    "procurement_quotes",
    "tenant_modules",
    # Optional pricing module (backend/modules/pricing/).
    "pricing_recommendations",
    "pricing_elasticity",
    "pricing_analysis",
    "pricing_competitor_prices",
    "pricing_price_log",
    "pricing_settings",
    "sku_analogies",
    # Cached advice text (backend/advice/): derived, cascades from the tenant.
    "ai_advice_cache",
    # Inventory sync, children first (all cascade from the tenant too).
    "inventory_sync_staging",
    "inventory_sync_warehouses",
    "inventory_sync_suppliers",
    "inventory_sync_idempotency",
    "inventory_sync_ingest_batches",
    "inventory_sync_applied_movements",
    "inventory_sync_ledger_balances",
    "inventory_sync_keys",
    "inventory_sync_runs",
    "inventory_sync_profiles",
    # Supplier confirmation answers, newest dependency first. They cascade from
    # the tenant, listed because this is the reviewable answer to "what belongs
    # to a tenant".
    "supplier_invoices",
    "po_confirmation_acceptances",
    "po_line_confirmations",
    "po_confirmation_requests",
    "inventory_po_items",
    "supplier_lead_time_obs",
    "po_reception_stock_events",
    "inventory_po_log",
    "sku_suppliers",
    "supplier_price_breaks",
    "suppliers",
    "inventory_event_multipliers",
    "inventory_events",
    "promotions",
    "bom_items",
    "inventory_transfer_items",
    "inventory_transfer_log",
    "transfer_lanes",
    "warehouses",
    "stock_defaults",
    "data_cleanups",
    "inventory_stock",
    "inventory_status_snapshot",
    "inventory_status_snapshot_meta",
    "inventory_snapshots",
    "inventory_recommendation_log",
    "stock_count_ops",
    "stock_count_lines",
    "stock_counts",
    "stock_adjustments",
    "inventory_shrinkage",
    "inventory_overstock_snapshots",
    "inventory_roi_email_log",
    "accuracy_snapshots",
    "forecast_overrides",
    "scheduled_jobs",
    "schedule_runs",
    "session_manifests",
    "session_accuracy_tracking",
    "inbound_email_messages",
    "inbound_email_addresses",
    "webhook_deliveries",
    "outbound_messages",
    "report_schedule_runs",
    "report_schedule_recipients",
    "report_schedules",
    "report_external_allowlist",
    "webhook_transition_state",
    "audit_stream_deliveries",
    "audit_streams",
    "webhooks",
    "api_usage_daily",
    "api_keys",
    # Connected AI apps (OAuth). Both cascade from tenants and from users; listed
    # because this list is the reviewable answer to "what belongs to a tenant".
    # Before `users`: both reference it.
    "oauth_codes",
    "oauth_grants",
    # Master data v2 (Task 11): no foreign keys, children listed before parents anyway.
    "item_uoms",
    "items",
    "customers",
    "price_lists",
    "location_calendars",
    "legal_entities",
    "data_load_changes",
    "data_load_issues",
    "data_loads",
    "load_recipes",
    "documents",
    "feedback_reports",
    "learning_attempts",
    "user_permissions",
    "custom_roles",
    "user_identities",
    "user_mfa_recovery_codes",
    "user_mfa",
    "mfa_challenges",
    "refresh_tokens",
    "pw_change_codes",
    "training_logs",
    "session_results",
    "session_configs",
    "report_runs",
    "scenarios",
    "jobs",
    "sessions",
    "datasets",
    "direct_messages",
    "activity_logs",
    "user_preferences",
    "users",
    # The trigger ledger goes last: deleting any table above appends to it.
    "status_input_bumps",
]

# storage/<category>/<tenant_id>/... — see backend/storage/paths.py. Every
# category there roots a per-tenant directory the same way, so removal is a
# single rmtree per category instead of one helper per file type.
_STORAGE_CATEGORIES = (
    "tenants", "users", "sessions", "datasets", "jobs", "artifacts",
    "pos", "documents", "logs", "feedback",
)


def _delete_storage_files(tenant_id: str) -> list[str]:
    """Best-effort removal of on-disk files under storage/**/{tenant_id}."""
    removed: list[str] = []
    base = Path(settings.storage_path)
    for category in _STORAGE_CATEGORIES:
        target = base / category / tenant_id
        if target.exists():
            try:
                shutil.rmtree(target)
                removed.append(str(target))
            except OSError as exc:
                log.warning("Could not remove storage dir %s: %s", target, exc)
    return removed


def _delete_load_storage(tenant_id: str) -> list[str]:
    """storage/<tenant_id>/loads (every load's raw file and staging parts, and the `_incoming`
    uploads not yet attached to a load), then the tenant folder itself once it is empty."""
    removed: list[str] = []
    tenant_root = Path(settings.storage_path) / tenant_id
    loads_dir = tenant_root / "loads"
    if loads_dir.exists():
        try:
            shutil.rmtree(loads_dir)
            removed.append(str(loads_dir))
        except OSError as exc:
            log.warning("Could not remove load files %s: %s", loads_dir, exc)
    try:
        tenant_root.rmdir()
    except OSError:
        pass  # absent, or something else still lives in it
    return removed


def delete_tenant(tenant_id: str) -> dict:
    """
    Cascade-deletes a tenant and ALL of its data in a single transaction, then
    best-effort removes its on-disk storage. Explicit per-table deletes are
    used instead of relying solely on FK cascade because most tenant-scoped
    tables have no FK to `tenants` at all (see module docstring).
    """
    with get_conn() as conn:
        # Organization links name the tenant in TWO columns (parent and child),
        # which the `tenant_id` loop below cannot see. The surviving side of
        # each live link is told in its own activity feed, then every link and
        # grant is deleted. Must run before the tenants row goes.
        from backend.organizations.service import end_links_for_erasure
        end_links_for_erasure(conn, tenant_id)
        with conn.cursor() as cur:
            for table in _DELETE_ORDER:
                cur.execute(f"DELETE FROM {table} WHERE tenant_id = %s", (tenant_id,))
            cur.execute("DELETE FROM tenants WHERE id = %s", (tenant_id,))

    removed_dirs = _delete_storage_files(tenant_id) + _delete_load_storage(tenant_id)
    return {"tenant_id": tenant_id, "removed_storage_dirs": removed_dirs}
