// Help center — api-paso-a-paso: the public API, step by step, for developers.
//
// Every figure and behaviour below was read from the code on 2026-10-22, and
// every request/response was run against a local backend with a real write key
// on a trial tenant (shapes trimmed, ids shortened):
//   backend/entitlements/plans.py          which tiers have the API / MCP, keys and daily ceilings
//   backend/auth/api_key_auth.py           120 calls/min per key, daily window, metering
//   backend/auth/guards.py                 Bearer or X-API-Key, plan check, route exposure, scope, 429
//   backend/api/public_surface.py          EXPOSED_TAGS / INTERNAL_TAGS
//   backend/main.py, backend/errors.py     the error envelope (detail, error_code, error_params)
//   backend/api/deprecation.py             Deprecation / Sunset / Link headers, 180-day notice
//   backend/sandbox/service.py             7 days, 2 live, demo ceilings, write key shown once
//   backend/po_erp/*                       ERP feed: cursor, 10 s holdback, 100/500 page, formats
//   backend/api/v1/inventory_sync.py, backend/inventory_sync/ingest.py   push profiles, batch_id
//   backend/file_drop/service.py           file drop (screen-only: tag `file-drop` is internal)
//   backend/webhooks/{catalog,signing,policy}.py   events, X-StockAI-Signature, 1/5/15/40 min retries
//   backend/mcp/, mcp_server/              the API's actions as tools (writes need write access,
//                                          destructive ones confirm: true), stdio pipe; full list on
//                                          /desarrolladores#mcp-herramientas (src/data/mcp-tools.json)
//   sdk/python/stockai_client.py, sdk/typescript/stockai-client.ts
//   integrations/n8n/*.json, integrations/README.md
import type { DocSectionContent } from '@/i18n/docs/types'
import type { DocPageIdOf } from '@/i18n/docs/tree'

// ── Code samples (language-neutral; shared by both languages) ─────────────────

const BASE = `https://app.stockai.es/api/v1`

const ENVELOPE_OK = `{
  "success": true,
  "data": { ... },
  "meta": { "timestamp": "2026-10-23T02:45:23.756880+00:00" }
}`

const FIRST_CALL = `export STOCKAI_KEY="sk_live_..."   # from your secret manager, never from the repository

curl https://app.stockai.es/api/v1/planning \\
  -H "Authorization: Bearer $STOCKAI_KEY"`

const FIRST_CALL_RESPONSE = `{
  "success": true,
  "data": {
    "period": "daily",
    "horizon": 14,
    "available_periods": ["daily", "weekly"],
    "max_horizon": 90,
    "period_source": "auto",
    "period_reason": "natural_frequency",
    "requested_period": null,
    "active_session_id": "sess_cc9ab9137953"
  },
  "meta": { "timestamp": "2026-10-23T02:45:23.756880+00:00" }
}`

const ENTITLEMENTS_CALL = `curl https://app.stockai.es/api/v1/entitlements \\
  -H "Authorization: Bearer $STOCKAI_KEY"

# "data": {
#   "tier": "pro",
#   "limits":   { "max_api_keys": 3, "max_api_calls_per_day": 2000, ... },
#   "features": { "api": true, "mcp": true, "whatsapp_bot": true },
#   "usage":    { "max_api_keys": 1, ... }
# }`

const HEADERS = `# The usual way
curl https://app.stockai.es/api/v1/planning -H "Authorization: Bearer sk_live_..."

# For tools that cannot set Authorization (Power BI web connector, Excel Power Query, Looker)
curl https://app.stockai.es/api/v1/planning -H "X-API-Key: sk_live_..."`

const ERR_INVALID = `HTTP/1.1 401 Unauthorized
{"detail":"API key is invalid or expired","error_code":"api_key_invalid","error_params":{}}`

const ERR_NOT_EXPOSED = `HTTP/1.1 403 Forbidden
{"detail":"This endpoint cannot be called with an API key.",
 "error_code":"api_key_route_not_exposed",
 "error_params":{"reason":"internal tag 'users': user and password management belongs to people, not to a credential"}}`

const ERR_VALIDATION = `HTTP/1.1 422 Unprocessable Entity
{"detail":[{"type":"less_than_equal","loc":["query","limit"],
            "msg":"Input should be less than or equal to 500","input":"9999","ctx":{"le":500}}],
 "error_code":"validation_error"}`

const RETRY_LOOP = `import time, uuid, requests

def call(method, url, key, *, json=None, idempotency_key=None, tries=5):
    headers = {"Authorization": f"Bearer {key}"}
    if idempotency_key:
        headers["Idempotency-Key"] = idempotency_key      # same value on every retry
    for attempt in range(tries):
        r = requests.request(method, url, headers=headers, json=json, timeout=60)
        if r.status_code == 429:                          # rate limited
            time.sleep(int(r.headers.get("Retry-After", "60")))
            continue
        if r.status_code >= 500:                          # internal_error, server_busy
            time.sleep(2 ** attempt)
            continue
        return r
    r.raise_for_status()

# One order = one idempotency key, generated ONCE and reused on every retry.
key_for_this_order = str(uuid.uuid4())`

const IDEMPOTENT_PO = `curl -X POST "https://app.stockai.es/api/v1/inventory/log-po?session_id=$SESSION" \\
  -H "Authorization: Bearer $STOCKAI_KEY" \\
  -H "Content-Type: application/json" \\
  -H "Idempotency-Key: 6f1c2a0e-1b7d-4c55-9a51-3f0f4e0b8d21" \\
  -d '{"items":[{"sku":"SKU-001","recommended_qty":120,"final_qty":100,
                 "status":"modified","unit_cost":2.5,"supplier":"Distribuidora Andina"}]}'

# First call:  201, "replayed": false  -> the order was created
# Same call again (same key, same lines): 200, "replayed": true -> the FIRST order, nothing new
# Same key, different lines: 409 po_idempotency_key_reused`

const DEPRECATION_HEADERS = `HTTP/1.1 200 OK
Deprecation: @1798761600
Sunset: Tue, 29 Jun 2027 00:00:00 GMT
Link: </v2/alerts>; rel="successor-version", <https://app.stockai.es/desarrolladores#versionado>; rel="deprecation"`

const SANDBOX_FLOW = `# 1. An administrator presses "Create sandbox" (Automation > API Keys).
#    The card shows the sandbox key ONCE, plus a login to look at it in the app.
export STOCKAI_KEY="sk_live_..."      # the SANDBOX key

# 2. Build against it exactly as against production: same URL, same routes.
curl https://app.stockai.es/api/v1/planning -H "Authorization: Bearer $STOCKAI_KEY"

# 3. When it works, swap the key for a production one. Nothing else changes.`

const STOCK_PAGE = `curl "https://app.stockai.es/api/v1/inventory/stock/page?limit=50&offset=0&warehouse=principal&q=SKU-0" \\
  -H "Authorization: Bearer $STOCKAI_KEY"`

const STOCK_PUT = `# Create or replace a SKU's record (current_stock is required)
curl -X PUT https://app.stockai.es/api/v1/inventory/stock/SKU-001 \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"current_stock":120,"min_stock":20,"lead_time_days":7,"unit_cost":2.5,
       "moq":12,"supplier":"Distribuidora Andina","warehouse":"principal"}'

# Change one field of a record that already exists (never creates one)
curl -X PATCH https://app.stockai.es/api/v1/inventory/stock/SKU-001 \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"current_stock":118}'`

const STOCK_RECORD = `{
  "sku": "SKU-001", "display_name": "SKU-001", "warehouse": "principal",
  "current_stock": 120.0, "min_stock": 0.0, "lead_time_days": 7,
  "unit_cost": 2.5, "moq": 12.0, "supplier": "Distribuidora Andina",
  "product_type": "finished_good", "service_level": 0.95,
  "lead_time_set_by": "user", "unit_cost_set_by": "user", "moq_set_by": "user",
  "updated_at": "2026-10-01T08:00:00+00:00"
}`

const BULK = `# 1. Preview: what was detected and what would be written. Writes nothing.
curl -X POST https://app.stockai.es/api/v1/inventory/bulk/preview \\
  -H "Authorization: Bearer $STOCKAI_KEY" -F "file=@stock.csv"

# 2. Import. Optional fields: mapping (JSON text), warehouse, thousands_dot, only_fill_missing
curl -X POST https://app.stockai.es/api/v1/inventory/bulk \\
  -H "Authorization: Bearer $STOCKAI_KEY" -F "file=@stock.csv" -F "warehouse=principal"`

const SUPPLIER_CREATE = `curl -X POST https://app.stockai.es/api/v1/inventory/suppliers \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"name":"Distribuidora Andina","email":"ventas@andina.example",
       "lead_time_days":7,"payment_terms":"30 dias","payment_terms_days":30,
       "erp_code":"PRV-0042"}'`

const STATUS_CALL = `curl "https://app.stockai.es/api/v1/inventory/status?signal=PEDIR_YA&supplier=Andina" \\
  -H "Authorization: Bearer $STOCKAI_KEY"`

const STATUS_ROW = `{
  "period": "daily", "coverage_unit": "day",
  "items": [{
    "sku": "SKU-002", "signal": "PEDIR_YA",
    "current_stock": 42.0, "reorder_point": 5919.28, "recommended_qty": 5878.0,
    "coverage_days": 0.1,
    "lead_time_days": 7, "lead_time_source": "user",
    "unit_cost": 5.2,    "unit_cost_source": "user",
    "moq": 25.0,         "moq_source": "user",
    "supplier": "Granos del Valle",
    "explanation_code": "inventory_explain_reorder",
    "explanation_params": { "signal": "PEDIR_YA", "daily_demand": 757.97, "coverage_days": 0.1,
                            "current_stock": 42.0, "reorder_point": 5919.28,
                            "lead_time_days": 7, "lead_time_source": "user" },
    ...
  }]
}`

const COUNT_FLOW = `# Open a count for one warehouse
curl -X POST https://app.stockai.es/api/v1/inventory/stock-counts \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"warehouse":"principal","notes":"Monthly count"}'

# Record what was counted, line by line
curl -X PUT https://app.stockai.es/api/v1/inventory/stock-counts/$COUNT_ID/lines \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"sku":"SKU-001","quantity":117,"mode":"set"}'
# mode "add" (default) accumulates, e.g. one scan = one unit; "set" replaces the counted total.
# client_ref (optional): an id per scan, so a retried request is ignored.

# See the differences, then apply them to the stock
curl https://app.stockai.es/api/v1/inventory/stock-counts/$COUNT_ID/preview -H "Authorization: Bearer $STOCKAI_KEY"
curl -X POST https://app.stockai.es/api/v1/inventory/stock-counts/$COUNT_ID/apply -H "Authorization: Bearer $STOCKAI_KEY"`

const TRANSFER = `curl -X POST https://app.stockai.es/api/v1/inventory/transfers \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"from_warehouse":"principal","to_warehouse":"norte",
       "items":[{"sku":"SKU-001","qty":10}],"notes":"Weekly rebalancing"}'`

const NIGHTLY = `#!/usr/bin/env bash
set -euo pipefail
API=https://app.stockai.es/api/v1
AUTH="Authorization: Bearer $STOCKAI_KEY"

# 1. Replace the sales file in place (same source id, same column mapping)
curl -sf -X POST "$API/data-sources/$SOURCE_ID/file" -H "$AUTH" -F "file=@/exports/sales.csv"

# 2. Which session is active right now (ask every time, never hard-code it)
SESSION=$(curl -sf "$API/planning" -H "$AUTH" | jq -r '.data.active_session_id')

# 3. Retrain (skip this if the session has a schedule: it retrains when the file changes)
curl -sf -X POST "$API/sessions/$SESSION/train" -H "$AUTH" \\
     -H "Content-Type: application/json" -d '{}'

# 4. Wait while it is QUEUED or RUNNING. Watching only RUNNING exits on the first pass.
while :; do
  ST=$(curl -sf "$API/sessions/$SESSION/train/status" -H "$AUTH" | jq -r '.data.status')
  case "$ST" in QUEUED|RUNNING) sleep 10 ;; *) break ;; esac
done
echo "Training finished: $ST"`

const TRAIN_STATUS = `{
  "session_id": "sess_cc9ab9137953",
  "status": "RUNNING",
  "job_id": "job_fe6d1a76b4f2",
  "job": {
    "status": "RUNNING",
    "created_by": "usr_97c71ad04a86",
    "progress": { "step": "ml_training", "message": "Training ML models", "percent": 27 },
    "error": null
  }
}`

const FORECAST_SERIES = `curl "https://app.stockai.es/api/v1/sessions/$SESSION/forecast-series/SKU-001" \\
  -H "Authorization: Bearer $STOCKAI_KEY"

# "data": {
#   "sku": "SKU-001", "model": "ets", "available_models": ["ets"],
#   "historical": [{ "date": "2024-01-01", "value": 25.0 }, ...],
#   "forecast":   [{ "date": "2025-04-01", "value": 40.67,
#                    "p10": 35.53, "p50": 40.67, "p90": 45.81,
#                    "lower": 34.07, "upper": 47.26 }, ...]
# }`

const SCHEDULE = `curl -X POST https://app.stockai.es/api/v1/sessions/$SESSION/schedule \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"cron_expr":"0 6 * * 1","enabled":true}'`

const BI_DATASET = `curl "https://app.stockai.es/api/v1/datasets/forecast-points?format=csv&page=1" \\
  -H "X-API-Key: $STOCKAI_KEY" -o forecast-points.csv`

const LOG_PO_RESPONSE = `{
  "id": "fc92e89e-b1c7-4eab-807f-97d173565d19",
  "po_number": 1,
  "session_id": "sess_b70dd9d55a81",
  "sku_count": 1, "total_units": 100.0, "total_value": 250.0,
  "suggested_count": 1, "approved_count": 1, "modified_count": 1, "rejected_count": 0,
  "reception_status": "pending",
  "destination_warehouse": null,
  "source": "forecast",
  "replayed": false
}`

const MANUAL_PO = `curl -X POST https://app.stockai.es/api/v1/inventory/po \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -H "Idempotency-Key: 0b9a7d4e-2f61-4f0e-9a7b-6c8f1d2e3a45" \\
  -d '{"supplier_id":"de7514c0-44b6-41c5-90d6-877801d45fc5",
       "lines":[{"sku":"SKU-004","qty":60,"unit_cost":3.1}],
       "destination_warehouse":"principal"}'`

const RECEIVE = `# Partial reception: 60 of the 100 units arrived. received_at is optional (default: now)
# and cannot be earlier than the order date (422 reception_date_before_order).
curl -X POST https://app.stockai.es/api/v1/inventory/po/$PO_ID/receive \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"lines":[{"sku":"SKU-001","received_qty":60}]}'

# "data": { "po_log_id": "fc92e89e-...", "reception_status": "partial",
#           "received_at": "2026-10-23T03:00:31.257904+00:00", "lead_time_days": 0.0,
#           "items": [{ "sku": "SKU-001", "final_qty": 100.0, "received_qty": 60.0, ... }] }`

const FEED = `curl "https://app.stockai.es/api/v1/purchase-orders/export?limit=100" \\
  -H "Authorization: Bearer $STOCKAI_KEY"`

const FEED_RESPONSE = `{
  "orders": [{
    "id": "fc92e89e-b1c7-4eab-807f-97d173565d19",
    "number": "OC-000001",
    "state": "open",                      // open | partially_received | received | cancelled
    "cancelled_at": null, "cancel_reason": null,
    "created_at": "2026-10-22T20:59:16.750335-06:00",
    "documents": [{                       // one per supplier
      "document_id": "fc92e89e-b1c7-4eab-807f-97d173565d19:-",   // stable on every export
      "number": "OC-000001",
      "supplier": { "id": null, "name": "Distribuidora Andina",
                    "erp_code": null, "mapped": false },          // no erp_code yet: flagged
      "currency": null, "mixed_currency": false,
      "order_date": "2026-10-22",
      "expected_date": "2026-11-06", "expected_date_source": "model",
      "warehouse": "principal",
      "erp_reference": null, "acknowledged": false,
      "lines": [{ "line_id": "d3afc717-a782-4298-9375-b7033d9722be", "sku": "SKU-001",
                  "name": null, "quantity": 100.0, "received_quantity": 0.0,
                  "unit_cost": 2.5, "currency": null, "total": 250.0 }]
    }]
  }],
  "next_cursor": "po_10",
  "has_more": false,
  "held_back": 0
}`

const FEED_LOOP = `CURSOR=$(cat .stockai_cursor 2>/dev/null || true)
while :; do
  PAGE=$(curl -sf "$API/purchase-orders/export?limit=100\${CURSOR:+&since=$CURSOR}" -H "$AUTH")
  echo "$PAGE" | jq -c '.data.orders[]' | while read -r ORDER; do
    import_into_erp "$ORDER"            # your code; match on documents[].document_id
  done
  CURSOR=$(echo "$PAGE" | jq -r '.data.next_cursor // empty')
  [ -n "$CURSOR" ] && echo "$CURSOR" > .stockai_cursor     # save AFTER importing
  [ "$(echo "$PAGE" | jq -r '.data.has_more')" = "true" ] || break
done`

const ERP_FILE = `curl "https://app.stockai.es/api/v1/purchase-orders/export/file?po_ids=$PO_ID&format=sap" \\
  -H "Authorization: Bearer $STOCKAI_KEY" -o purchase_orders_sap.txt`

const ERP_REF = `curl -X POST https://app.stockai.es/api/v1/purchase-orders/$PO_ID/erp-reference \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"reference":"4500012345"}'
# Several suppliers on the order? Say which document: {"reference":"...","supplier_id":"de7514c0-..."}

# "data": { "changed": true, "po_log_id": "fc92e89e-...", "reference": "4500012345",
#           "document_id": "fc92e89e-...:-", "number": "OC-000001" }
# The same call again: "changed": false. A different number for the same document: 409.`

const PUSH_PROFILE = `curl -X POST https://app.stockai.es/api/v1/inventory-sync/profiles \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -H "Idempotency-Key: erp-push-profile-1" \\
  -d '{"name":"ERP push","source_kind":"push","default_warehouse":"principal",
       "mapping":{"sku":{"column":"item_code"},
                  "current_stock":{"column":"on_hand"},
                  "warehouse":{"column":"site"}}}'

# 201 -> "data": { "id": "isp_d194eddb57d3", "source_kind": "push", "enabled": false,
#                  "mode": "full", "missing_policy": "ignore", "negative_policy": "reject",
#                  "duplicate_policy": "reject", "brake_max_vanished_pct": 20.0, ... }`

const PUSH_DRY = `curl -X POST https://app.stockai.es/api/v1/inventory-sync/profiles/$PROFILE/ingest \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"batch_id":"night-2026-10-22","dry_run":true,
       "rows":[{"item_code":"SKU-001","on_hand":118,"site":"principal"},
               {"item_code":"SKU-002","on_hand":"42","site":"principal"},
               {"item_code":"","on_hand":5}]}'`

const PUSH_DRY_RESPONSE = `"result": {
  "rows_read": 3, "valid": 2, "rejected": 1,
  "rejected_by_code": { "sku_blank": 1 },
  "rejected_sample":  [{ "code": "sku_blank", "params": {}, "sku": null, "row": 3 }],
  "would_create": 0, "would_update": 2, "would_leave_unchanged": 0,
  "changes_sample": [
    { "sku": "SKU-001", "warehouse": "principal", "action": "update",
      "fields": { "current_stock": { "before": 100.0, "after": 118.0 } } },
    { "sku": "SKU-002", "warehouse": "principal", "action": "update",
      "fields": { "current_stock": { "before": 570.0, "after": 42.0 } } }
  ],
  "brake_warning": null, "stock_model": "snapshot"
}`

const PUSH_REAL = `# Turn the profile on (refused with inventory_sync_dry_run_required until a dry run passed)
curl -X POST https://app.stockai.es/api/v1/inventory-sync/profiles/$PROFILE/enable \\
  -H "Authorization: Bearer $STOCKAI_KEY"

# Send the batch for real
curl -X POST https://app.stockai.es/api/v1/inventory-sync/profiles/$PROFILE/ingest \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"batch_id":"night-2026-10-22",
       "rows":[{"item_code":"SKU-001","on_hand":118,"site":"principal"},
               {"item_code":"SKU-002","on_hand":"42","site":"principal"}]}'

# "data": { "batch_id": "night-2026-10-22", "replayed": false,
#           "run": { "id": "isr_052d3da33a21", "status": "success", "run_kind": "push",
#                    "rows_read": 2, "rows_valid": 2, "created": 0, "updated": 2,
#                    "unchanged": 0, "rejected": 0, "duration_ms": 500 } }
# Same batch_id + same rows again: "replayed": true, same run, nothing applied twice.
# Same batch_id + different rows: 409 inventory_sync_batch_id_reused.`

const PUSH_NDJSON = `printf '{"item_code":"SKU-003","on_hand":7}\\n{"item_code":"SKU-005","on_hand":9}\\n' |
curl -X POST "https://app.stockai.es/api/v1/inventory-sync/profiles/$PROFILE/ingest?batch_id=nd-1" \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/x-ndjson" --data-binary @-`

const PUSH_SNAPSHOT = `# A full catalogue in 3 parts: the same snapshot_id, last=true only on the final part.
.../ingest  {"batch_id":"snap-22-a","snapshot_id":"snap-22","last":false,"rows":[...]}
.../ingest  {"batch_id":"snap-22-b","snapshot_id":"snap-22","last":false,"rows":[...]}
.../ingest  {"batch_id":"snap-22-c","snapshot_id":"snap-22","last":true, "rows":[...]}
# Parts are staged; the last one applies the whole snapshot with every safety brake.`

const OVERVIEW = `curl https://app.stockai.es/api/v1/inventory-sync/overview -H "Authorization: Bearer $STOCKAI_KEY"

# "data": {
#   "state": "fresh",                 // none | waiting | fresh | attention | blocked
#   "attention": [],                  // what only a person can settle, worst first
#   "sources": [{
#     "id": "isp_d194eddb57d3", "name": "ERP push", "origin": "push",
#     "state": "fresh", "health": "healthy", "enabled": true,
#     "data_as_of": "2026-10-22T20:46:46-06:00", "running": false, "expected_minutes": 60,
#     "last_run": { "id": "isr_17e09a684d26", "status": "success", "rows_read": 2,
#                   "created": 0, "updated": 2, "unchanged": 0, "rejected": 0,
#                   "error_code": null, "brake_overridden": false },
#     "files_7d": null
#   }],
#   "data_as_of": "2026-10-22T20:46:46-06:00"
# }`

const HEALTH_STRICT = `# For an uptime checker: answers 503 when any profile is not ok
curl -i "https://app.stockai.es/api/v1/inventory-sync/health?strict=true" -H "Authorization: Bearer $STOCKAI_KEY"`

const APPLY_DOC = `curl -X POST "https://app.stockai.es/api/v1/inventory-sync/profiles/apply?dry_run=true" \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  --data-binary @inventory-sync.json
# The document format: GET /inventory-sync/schema/profile.json ("schema": "stockai.inventory-sync/v1").
# Export an existing one: GET /inventory-sync/profiles/{id}/export?format=yaml`

const WEBHOOK_CREATE = `curl -X POST https://app.stockai.es/api/v1/webhooks \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"url":"https://example.com/stockai-hook",
       "events":["purchase_order.approved","stockout.imminent"]}'

# "data": { "id": "123c733f-b575-4326-ac35-574383fb219a",
#           "url": "https://example.com/stockai-hook",
#           "events": ["purchase_order.approved", "stockout.imminent"],
#           "warehouse_ids": null,
#           "secret": "<64 hex characters, shown only now>" }`

const WEBHOOK_ENVELOPE = `POST /stockai-hook HTTP/1.1
Content-Type: application/json
User-Agent: StockAI-Webhooks/1
X-StockAI-Event: purchase_order.approved
X-StockAI-Delivery: 17cca2cb-7b41-4d8d-9407-8610ed8a5a3a
X-StockAI-Signature: t=1792468800,v1=5f2c...e91a

{
  "id": "evt_ced69c658fc14c5ea9d36307eda14da0",
  "type": "purchase_order.approved",
  "api_version": "2026-10-05",
  "occurred_at": "2026-10-23T02:46:00Z",
  "tenant_id": "ten_...",
  "data": {
    "po_log_id": "47e8f955-...", "po_number": 8, "warehouse": "principal",
    "warehouse_id": "b30808fc-...", "sku_count": 3, "total_units": 420.0,
    "total_value": 1310.0, "approved_amount": 1310.0, "decided_by": "..."
  }
}`

const VERIFY_PY = `import hashlib, hmac, time

def verify(secret: str, header: str, raw_body: bytes, tolerance: int = 300) -> bool:
    parts = dict(p.split("=", 1) for p in header.split(",") if "=" in p)
    try:
        t, given = int(parts["t"]), parts["v1"]
    except (KeyError, ValueError):
        return False
    if abs(time.time() - t) > tolerance:            # older than 5 minutes: replay
        return False
    expected = hmac.new(secret.encode(), f"{t}.".encode() + raw_body,
                        hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, given)

# Flask:  verify(SECRET, request.headers["X-StockAI-Signature"], request.get_data())
# Then deduplicate on the envelope's "id" before acting.`

const VERIFY_NODE = `import crypto from 'node:crypto'

export function verify(secret, header, rawBody, tolerance = 300) {
  const parts = Object.fromEntries(header.split(',').map(p => p.split('=')))
  const t = Number(parts.t)
  if (!t || !parts.v1 || Math.abs(Date.now() / 1000 - t) > tolerance) return false
  const expected = crypto.createHmac('sha256', secret)
    .update(t + '.').update(rawBody).digest('hex')
  const a = Buffer.from(expected), b = Buffer.from(parts.v1)
  return a.length === b.length && crypto.timingSafeEqual(a, b)
}

// Express: app.post('/stockai-hook', express.raw({ type: 'application/json' }), (req, res) => {
//   if (!verify(SECRET, req.get('X-StockAI-Signature') || '', req.body)) return res.sendStatus(400)
//   res.sendStatus(200)   // answer fast; do the work afterwards
// })`

const WEBHOOK_OPS = `# Send a test event (type webhook.test) and read the delivery log
curl -X POST https://app.stockai.es/api/v1/webhooks/$HOOK/test -H "Authorization: Bearer $STOCKAI_KEY"
curl "https://app.stockai.es/api/v1/webhooks/$HOOK/deliveries?status=failed&limit=50" \\
  -H "Authorization: Bearer $STOCKAI_KEY"

# [{ "event_id": "evt_ced69c...", "event_type": "webhook.test", "is_test": true,
#    "status": "failed", "attempts": 1, "last_status_code": 405, "last_error": "http_405",
#    "next_attempt_at": null, ... }]

# New secret (the old one stops verifying at once), switch back on, remove
curl -X POST   https://app.stockai.es/api/v1/webhooks/$HOOK/rotate-secret -H "Authorization: Bearer $STOCKAI_KEY"
curl -X POST   https://app.stockai.es/api/v1/webhooks/$HOOK/enable        -H "Authorization: Bearer $STOCKAI_KEY"
curl -X DELETE https://app.stockai.es/api/v1/webhooks/$HOOK               -H "Authorization: Bearer $STOCKAI_KEY"`

const MCP_REMOTE = `URL      https://app.stockai.es/api/v1/mcp
Auth     sign in with your StockAI account (OAuth)
         or  Authorization: Bearer sk_live_...`

const MCP_DESKTOP = `{
  "mcpServers": {
    "stockai": {
      "command": "python",
      "args": ["/absolute/path/to/stockai_mcp.py"],
      "env": {
        "STOCKAI_URL": "https://app.stockai.es",
        "STOCKAI_API_KEY": "sk_live_..."
      }
    }
  }
}`

const MCP_CURL = `# 1. Handshake
curl -X POST https://app.stockai.es/api/v1/mcp \\
  -H "Authorization: Bearer $STOCKAI_KEY" -H "Content-Type: application/json" \\
  -d '{"jsonrpc":"2.0","id":1,"method":"initialize",
       "params":{"protocolVersion":"2025-06-18","capabilities":{},
                 "clientInfo":{"name":"curl","version":"1"}}}'
# -> "result": { "protocolVersion": "2025-06-18",
#                "serverInfo": { "name": "stockai", ... }, "instructions": "..." }

# 2. The catalogue
curl -X POST https://app.stockai.es/api/v1/mcp -H "Authorization: Bearer $STOCKAI_KEY" \\
  -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":2,"method":"tools/list"}'
# -> the tool catalogue: name, description, inputSchema and annotations
#    (readOnlyHint / destructiveHint) for each tool

# 3. A call
curl -X POST https://app.stockai.es/api/v1/mcp -H "Authorization: Bearer $STOCKAI_KEY" \\
  -H "Content-Type: application/json" \\
  -d '{"jsonrpc":"2.0","id":3,"method":"tools/call",
       "params":{"name":"get_inventory_status","arguments":{"signal":"PEDIR_YA","limit":20}}}'
# -> "result": { "content": [{ "type": "text", "text": "..." }],
#                "structuredContent": { ... }, "isError": false }`

const SDK_PY = `# Copy sdk/python/stockai_client.py next to your code. Standard library only.
from stockai_client import StockAI, StockAIError

api = StockAI("sk_live_...")                       # base_url="https://app.stockai.es" by default
# api = StockAI(key, base_url="https://stockai.yourcompany.com", timeout=60.0)

planning = api.get_planning()["data"]              # every call returns the full envelope
session = planning["active_session_id"]

urgent = api.get_inventory_status(signal="PEDIR_YA")["data"]["items"]

try:
    api.post_inventory_log_po(
        session_id=session,
        idempotency_key="6f1c2a0e-1b7d-4c55-9a51-3f0f4e0b8d21",
        body={"items": [{"sku": "SKU-001", "recommended_qty": 120,
                         "final_qty": 100, "status": "modified"}]},
    )
except StockAIError as e:
    print(e.status, e.error_code, e.error_params, e.retry_after)

# A file upload
with open("sales.csv", "rb") as f:
    api.post_data_sources_source_id_file("ds_66dede3ccf04",
                                         files={"file": ("sales.csv", f.read())})`

const SDK_TS = `// Copy sdk/typescript/stockai-client.ts into your project. No dependencies (fetch only).
import { StockAI, StockAIError } from './stockai-client'

const api = new StockAI(process.env.STOCKAI_KEY!)   // or new StockAI(key, 'https://stockai.yourcompany.com')

const planning = (await api.get_planning()).data
const urgent = (await api.get_inventory_status({ signal: 'PEDIR_YA' })).data.items

try {
  await api.post_inventory_log_po({
    session_id: planning.active_session_id,
    'Idempotency-Key': crypto.randomUUID(),
    body: { items: [{ sku: 'SKU-001', recommended_qty: 120, final_qty: 100, status: 'modified' }] },
  })
} catch (e) {
  if (e instanceof StockAIError) console.log(e.status, e.errorCode, e.errorParams, e.retryAfter)
}`

const SDK_RAW = `# Python: push rows through the generic request() (the generated ingest method sends no body)
api.request("POST", f"/inventory-sync/profiles/{profile_id}/ingest",
            body={"batch_id": "night-2026-10-22", "rows": rows})

// TypeScript
await api.request('POST', '/inventory-sync/profiles/' + profileId + '/ingest',
                  { body: { batch_id: 'night-2026-10-22', rows } })`

const ZAPIER_VERIFY = `// Code by Zapier (JavaScript). Inputs: secret, signature (the X-StockAI-Signature header), body (raw text)
const crypto = require('crypto')
const parts = Object.fromEntries(inputData.signature.split(',').map(p => p.split('=')))
const fresh = Math.abs(Date.now() / 1000 - Number(parts.t)) <= 300
const expected = crypto.createHmac('sha256', inputData.secret)
  .update(parts.t + '.' + inputData.body).digest('hex')
output = [{ valid: fresh && expected === parts.v1 }]`

// ── Pages ─────────────────────────────────────────────────────────────────────

export const API_PASO_A_PASO: DocSectionContent<DocPageIdOf<'api-paso-a-paso'>> = {
  es: {
    'api-paso-a-paso/empezar': {
      title: 'Empezar con la API',
      nav: 'Empezar',
      description:
        'Qué es la API de StockAI, qué planes la incluyen, cuál es la URL base y cómo hacer tu primera llamada de principio a fin.',
      blocks: [
        { t: 'p', text: 'La API de StockAI deja que tu ERP, tu punto de venta o un script tuyo haga lo mismo que una persona hace en la app: subir las ventas, actualizar el stock, entrenar, leer el semáforo, registrar y recibir órdenes de compra y sacar las órdenes aprobadas hacia tu ERP. Esta sección es la guía paso a paso; la referencia completa de cada endpoint, generada desde el código, está en [la documentación para desarrolladores](/desarrolladores).' },
        { t: 'h2', id: 'what-you-can-do', text: 'Qué puedes hacer con la API' },
        { t: 'dl', items: [
          ['Catálogo e inventario', 'Leer y escribir el stock por SKU y bodega, proveedores, bodegas, conteos físicos y traslados. Ver [Catálogo e inventario](/docs/api-paso-a-paso/catalogo-e-inventario).'],
          ['Pronósticos y sesiones', 'Reemplazar el archivo de ventas, entrenar, consultar el estado del entrenamiento y leer pronósticos, precisión y resultados. Ver [Pronósticos y sesiones](/docs/api-paso-a-paso/pronosticos-y-sesiones).'],
          ['Pedidos y proveedores', 'Registrar órdenes, recibirlas y sacar las aprobadas hacia tu ERP con un cursor. Ver [Pedidos y proveedores](/docs/api-paso-a-paso/pedidos-y-proveedores).'],
          ['Sincronización', 'Empujar el stock desde tu sistema en lotes idempotentes y vigilar que esté al día. Ver [Sincronización y archivos](/docs/api-paso-a-paso/sincronizacion-y-archivos).'],
          ['Webhooks', 'Que StockAI avise a tu sistema cuando se aprueba una orden o un producto está por agotarse. Ver [Webhooks](/docs/api-paso-a-paso/webhooks).'],
          ['MCP', 'Conectar Claude, ChatGPT u otro asistente de IA, que hace lo mismo que la API conversando contigo. Ver [MCP](/docs/api-paso-a-paso/mcp).'],
        ] },
        { t: 'h2', id: 'who', text: 'Quién puede usarla' },
        { t: 'p', text: 'La API y el servidor MCP son funciones de pago. Lo que decide si tu cuenta los tiene es su plan:' },
        { t: 'table', head: ['Plan', 'API y MCP', 'Llaves', 'Llamadas por día y por llave'], rows: [
          ['Gratis', 'No', '0', '0'],
          ['Pro (`pro`)', 'Sí', '3', '2.000'],
          ['Max (`max`)', 'Sí', '10', '20.000'],
          ['Corporativo', 'Sí', 'Sin límite', 'Sin límite'],
          ['Prueba de 24 h y sandbox (`demo`)', 'Sí', '1', '200'],
        ] },
        { t: 'p', text: 'En todos los planes con API, cada llave tiene además un tope de **120 llamadas por minuto**. Si tu cuenta no incluye la API, crear una llave o usar una que ya existía se rechaza con `403` y `error_code: "plan_feature_locked"`. Dentro de la cuenta, crear llaves lo pueden hacer analistas y administradores; un usuario de solo lectura no.' },
        { t: 'code', text: ENTITLEMENTS_CALL },
        { t: 'p', text: '`GET /entitlements` te dice, con la misma llave, en qué plan está tu cuenta, sus topes y cuántas llaves usa: útil para que tu integración avise antes de chocar con un límite.' },
        { t: 'h2', id: 'base-url', text: 'La URL base y el formato de las respuestas' },
        { t: 'code', text: BASE },
        { t: 'p', text: 'Si StockAI corre en un servidor propio de tu empresa, cambia `app.stockai.es` por su dominio; todo lo demás es igual. Todas las rutas de esta guía cuelgan de `/api/v1`.' },
        { t: 'p', text: 'Toda respuesta correcta viene envuelta del mismo modo. Lo que buscas está siempre dentro de `data`:' },
        { t: 'code', text: ENVELOPE_OK },
        { t: 'p', text: 'Una respuesta con error no trae `data`: trae `detail` (un texto en inglés para personas) y casi siempre `error_code` y `error_params`. Tu código debe decidir por `error_code`, nunca por el texto. Los detalles están en [Límites y errores](/docs/api-paso-a-paso/limites-y-errores).' },
        { t: 'h2', id: 'first-call', text: 'Tu primera llamada, paso a paso' },
        { t: 'steps', items: [
          'Entra a StockAI como analista o administrador y abre [Automatización](app:/automatizacion), pestaña «API Keys».',
          'Pulsa «Generar key», escribe un nombre que diga qué sistema la usará (por ejemplo «ERP nocturno»), elige «Solo leer» y pulsa «Crear».',
          'Copia la llave con «Copiar». Empieza por `sk_live_` y **no se vuelve a mostrar**. Guárdala en el gestor de secretos de tu sistema, nunca en el código.',
          'Desde una terminal, llama a `GET /planning` con la llave en la cabecera `Authorization`:',
        ] },
        { t: 'code', text: FIRST_CALL },
        { t: 'p', text: 'La respuesta te dice con qué detalle (`period`: día, semana o mes) y sobre cuántos períodos (`horizon`) está calculado todo lo demás, y sobre todo `active_session_id`: la actualización con la que la app calcula hoy el semáforo.' },
        { t: 'code', text: FIRST_CALL_RESPONSE },
        { t: 'note', tone: 'info', title: 'Pide la sesión activa cada vez', text: '`active_session_id` cambia cada vez que se entrena una actualización nueva. No la guardes en tu configuración: pídela al empezar cada corrida. Si es `null`, la cuenta todavía no tiene una actualización entrenada y el semáforo no tiene de dónde salir.' },
        { t: 'steps', items: [
          'Con ese id ya puedes leer el semáforo: `GET /inventory/status?session_id=...` (el parámetro es opcional; sin él se usa la sesión activa).',
          'Cuando el sistema vaya a escribir (subir ventas, registrar órdenes), crea una segunda llave «Leer y escribir». Mira [Llaves y autenticación](/docs/api-paso-a-paso/claves-y-autenticacion).',
          'Antes de tocar datos reales, prueba contra un [sandbox](/docs/api-paso-a-paso/sandbox-y-versiones).',
        ] },
        { t: 'h2', id: 'try-in-app', text: 'Probar sin escribir código' },
        { t: 'p', text: 'La pantalla [API](app:/api) de la app muestra la URL base de tu instalación, tiene un campo para pegar tu llave y un botón «Ejecutar» en cada llamada que la corre de verdad contra tu cuenta. Sirve para ver la forma real de una respuesta antes de programar nada.' },
      ],
    },

    'api-paso-a-paso/claves-y-autenticacion': {
      title: 'Llaves y autenticación',
      nav: 'Llaves',
      description:
        'Cómo crear, guardar, rotar y revocar llaves `sk_live_`, la diferencia entre lectura y escritura, y las cabeceras con las que se autentica cada llamada.',
      blocks: [
        { t: 'p', text: 'Una llave de API es la credencial de un **sistema**, no de una persona. No pertenece a quien la creó: sigue funcionando si esa persona se va de la empresa y no gana permisos si la ascienden. Todo lo que escribe queda registrado a nombre de la llave (`api_key:<id>`), no de su creador.' },
        { t: 'h2', id: 'create', text: 'Crear una llave en la app' },
        { t: 'steps', items: [
          'Abre [Automatización](app:/automatizacion) y entra a la pestaña «API Keys». Necesitas ser analista o administrador.',
          'Pulsa «Generar key». Aparece un formulario en línea.',
          'En «Nombre de la key (ej. \'Integración ERP\')» escribe el nombre del sistema que la usará. Es lo que verás en la lista y en el registro de consumo.',
          'Elige el permiso: «Solo leer» o «Leer y escribir». Viene en «Solo leer»: si tu integración sube archivos o registra órdenes, cámbialo a propósito.',
          'Pulsa «Crear». Arriba aparece «Key generada — cópiala ahora. No se volverá a mostrar.» con la llave completa y el botón «Copiar».',
          'Pulsa «Copiar», pégala en el gestor de secretos de tu sistema y cierra el aviso con la ✕.',
        ] },
        { t: 'note', tone: 'warn', title: 'Se muestra una sola vez', text: 'StockAI guarda solo una huella (SHA-256) de la llave y sus últimos 4 caracteres. Nadie, ni siquiera el soporte, puede volver a mostrártela. Si la pierdes, crea otra y revoca la anterior.' },
        { t: 'h3', id: 'list', text: 'La lista de llaves' },
        { t: 'dl', items: [
          ['Nombre', 'El nombre que le diste al crearla.'],
          ['Permiso', '«Lectura» o «Lectura y escritura».'],
          ['Creada', 'La fecha de creación.'],
          ['Último uso', 'El día de la última llamada que hizo, o «Nunca». Se actualiza como mucho una vez por minuto: sirve para saber si una llave sigue en uso antes de revocarla.'],
          ['Revocar', 'Borra la llave. Pide confirmación: «¿Revocar esta API key? Las apps que la usen dejarán de funcionar.»'],
        ] },
        { t: 'p', text: 'Si todavía no hay ninguna, la pestaña dice «Aún no tienes API keys.». Debajo de la lista está la tarjeta «Sandbox para desarrolladores»: ver [Sandbox y versiones](/docs/api-paso-a-paso/sandbox-y-versiones).' },
        { t: 'h2', id: 'scopes', text: 'Lectura o escritura' },
        { t: 'table', head: ['Permiso en la app', '`scope`', 'Actúa como', 'Puede'], rows: [
          ['Solo leer', '`read`', 'Usuario de solo lectura (`viewer`)', 'Todo lo que solo consulta: semáforo, stock, pronósticos, órdenes, el feed para tu ERP, la salud de la sincronización, y las herramientas MCP de lectura.'],
          ['Leer y escribir', '`write`', 'Analista (`analyst`)', 'Además: subir archivos, entrenar, editar stock y proveedores, registrar y recibir órdenes, empujar stock, crear webhooks, y las herramientas MCP que escriben.'],
        ] },
        { t: 'p', text: 'Ninguna llave puede ser administrador. Una llave de lectura que intenta escribir recibe `403` con `error_code: "api_key_scope_insufficient"` y `error_params: {"required_scope": "write", "key_scope": "read"}`. Usa la llave más débil que alcance: una de lectura para un tablero de BI o un asistente, una de escritura solo para el proceso que de verdad escribe.' },
        { t: 'note', tone: 'info', title: 'Llaves limitadas a bodegas', text: 'Si quien crea la llave tiene acceso solo a algunas bodegas, la llave nace limitada a esas mismas bodegas: nunca alcanza más que su creador.' },
        { t: 'h2', id: 'headers', text: 'Cómo se manda la llave' },
        { t: 'p', text: 'Va en la cabecera `Authorization` con el prefijo `Bearer`. Para herramientas de BI que no permiten esa cabecera, también se acepta `X-API-Key`. Si mandas las dos, gana `Authorization`. **Nunca** pongas la llave en la URL: los proxies y el historial del navegador guardan las URLs.' },
        { t: 'code', text: HEADERS },
        { t: 'h2', id: 'what-a-key-cannot-do', text: 'Lo que una llave nunca alcanza' },
        { t: 'p', text: 'Con una llave se llega a casi todo lo que hace la app. Hay rutas que son de una persona y no de un sistema, y responden `403 api_key_route_not_exposed` (en `error_params.reason` viene el motivo):' },
        { t: 'ul', items: [
          'Iniciar sesión, usuarios, roles y la gestión de las propias llaves (una llave no puede crear, listar ni revocar llaves).',
          'Preferencias personales, mensajes del equipo y conversaciones con el asistente.',
          'Exportar o borrar la cuenta, la configuración de la instalación y el proveedor de IA.',
          'Decisiones que llevan el nombre de una persona: aprobar órdenes, cancelarlas o marcarlas pagadas, pedidos comprometidos de clientes, contratos, presupuestos, ajustes de pronóstico y consenso.',
          'Configurar la entrega de archivos (SFTP/S3) y crear un sandbox: lo hace un administrador en la pantalla.',
        ] },
        { t: 'code', text: ERR_NOT_EXPOSED },
        { t: 'h2', id: 'rotate', text: 'Rotar una llave sin cortar el servicio' },
        { t: 'steps', items: [
          'Crea una llave nueva con el mismo permiso y un nombre que la distinga (por ejemplo «ERP nocturno 2026-10»).',
          'Cámbiala en el gestor de secretos de tu sistema y despliega.',
          'Espera a que «Último uso» de la llave vieja deje de moverse y la nueva muestre la fecha de hoy.',
          'Revoca la vieja con «Revocar».',
        ] },
        { t: 'p', text: 'Ten en cuenta el tope de llaves de tu plan (3 en Pro, 10 en Max): para rotar necesitas un lugar libre durante unos minutos.' },
        { t: 'h2', id: 'revoke', text: 'Revocar' },
        { t: 'p', text: 'Revocar es inmediato e irreversible: la siguiente llamada con esa llave recibe `401 api_key_invalid`, igual que una llave que nunca existió (a propósito: no se revela si existió). Las llamadas que hizo antes siguen contando en el consumo del mes.' },
        { t: 'code', text: ERR_INVALID },
        { t: 'h2', id: 'audit', text: 'Qué queda registrado' },
        { t: 'ul', items: [
          'Cada escritura de una llave queda en el registro de la cuenta con el nombre de la llave, la ruta y el resultado.',
          'Lo que se rechaza en la puerta (`401`, `403` de alcance o permiso, `429`) no deja registro ni cuenta como consumo: si escribes con una llave de lectura, lo verás en tu lado, no en el registro.',
          'Cada llave nueva genera el evento «se creó una API key», visible para los administradores.',
        ] },
      ],
    },

    'api-paso-a-paso/limites-y-errores': {
      title: 'Límites, errores y reintentos',
      nav: 'Límites y errores',
      description:
        'Los topes por minuto y por día de cada plan, cómo se mide el consumo, la forma de los errores, qué reintentar y cómo evitar duplicados con llaves de idempotencia.',
      blocks: [
        { t: 'h2', id: 'limits', text: 'Los topes' },
        { t: 'table', head: ['Plan', 'Por minuto y por llave', 'Por día y por llave', 'Llaves'], rows: [
          ['Gratis', '—', '0 (sin API)', '0'],
          ['Pro', '120', '2.000', '3'],
          ['Max', '120', '20.000', '10'],
          ['Corporativo', '120', 'Sin tope', 'Sin tope'],
          ['Prueba y sandbox', '120', '200', '1'],
        ] },
        { t: 'ul', items: [
          'Los topes son **por llave**: dos integraciones con llaves distintas no se estorban.',
          'La ventana por minuto son los últimos 60 segundos; la diaria, las últimas 24 horas.',
          'Al pasarte recibes `429` con `error_code: "rate_limited"` y la cabecera `Retry-After: 60`. Espera esos segundos antes de reintentar.',
          'Las 120 por minuto alcanzan para el trabajo real de una integración (un envío nocturno y su consulta de estado). Si las rozas, casi siempre hay un bucle: filtra en el servidor (`?signal=PEDIR_YA`) en vez de pedir todo y descartar.',
        ] },
        { t: 'h2', id: 'metering', text: 'Cómo se mide el consumo' },
        { t: 'p', text: 'Cada llamada que pasa todos los controles suma uno al día (UTC) de esa llave. Las rechazadas — llave inválida, ruta no expuesta, llave de lectura escribiendo, plan sin API, tope superado — no cuentan. Un administrador ve el consumo del mes por día y por llave en la pantalla [API](app:/api); las llaves revocadas siguen apareciendo con lo que consumieron.' },
        { t: 'h2', id: 'errors', text: 'La forma de un error' },
        { t: 'p', text: 'Los errores no traen `data`. Traen `detail` (texto en inglés, para personas, que puede cambiar de redacción) y un `error_code` estable con sus `error_params`. Decide siempre por `error_code` o por el código HTTP.' },
        { t: 'code', text: ERR_VALIDATION },
        { t: 'p', text: 'En los errores de validación (`422 validation_error`), `detail` es una lista: cada elemento dice en `loc` qué campo falló y en `msg` por qué.' },
        { t: 'table', head: ['HTTP', '`error_code`', 'Qué pasó', 'Qué hacer'], rows: [
          ['401', '`unauthenticated`', 'No mandaste credencial.', 'Agrega `Authorization: Bearer sk_live_...`.'],
          ['401', '`api_key_invalid`', 'Llave desconocida, revocada o vencida.', 'No reintentes: cambia la llave.'],
          ['403', '`plan_feature_locked`', 'El plan de la cuenta no incluye la API (o MCP).', 'No reintentes: hace falta otro plan.'],
          ['403', '`api_key_route_not_exposed`', 'Esa ruta no se puede usar con una llave.', 'Hazlo en la app.'],
          ['403', '`api_key_scope_insufficient`', 'Llave de lectura en una ruta que escribe.', 'Usa una llave de escritura.'],
          ['404', '`not_found`', 'Ruta inexistente, o un recurso que no existe en tu cuenta.', 'Revisa la ruta y el id.'],
          ['405', '`method_not_allowed`', 'Método equivocado para esa ruta.', 'Revisa GET/POST/PUT/PATCH/DELETE.'],
          ['409', 'p. ej. `session_not_trainable`, `po_idempotency_key_reused`', 'El estado no permite la operación, o una llave de idempotencia se reusó con otro contenido.', 'No reintentes igual: lee `error_params`.'],
          ['422', '`validation_error` u otro código', 'El cuerpo o los parámetros no son válidos.', 'Corrige la petición.'],
          ['429', '`rate_limited`', 'Tope por minuto o por día.', 'Espera `Retry-After` segundos.'],
          ['500', '`internal_error`', 'Fallo inesperado del servidor.', 'Reintenta con espera creciente.'],
          ['503', '`server_busy`', 'El servidor está saturado.', 'Reintenta con espera creciente.'],
        ] },
        { t: 'h2', id: 'retries', text: 'Qué reintentar' },
        { t: 'ul', items: [
          '**Sí**: `429` (después de `Retry-After`), `500`, `503` y los cortes de red.',
          '**No**: los `4xx` restantes. No van a cambiar esperando; reintentarlos solo gasta tu cuota.',
          'Una **lectura** se puede reintentar siempre.',
          'Una **escritura** solo se reintenta sin riesgo si la ruta es idempotente (abajo). Si no lo es y se cortó la conexión, consulta primero si se aplicó.',
        ] },
        { t: 'code', text: RETRY_LOOP },
        { t: 'h2', id: 'idempotency', text: 'Idempotencia: reintentar sin duplicar' },
        { t: 'p', text: 'Una orden de compra registrada dos veces es stock que «viene en camino» dos veces y una compra duplicada. Por eso las escrituras que crean algo aceptan una llave que las hace seguras de repetir:' },
        { t: 'table', head: ['Ruta', 'Cómo', 'Al repetir'], rows: [
          ['`POST /inventory/log-po`', 'Cabecera `Idempotency-Key` (un UUID por orden)', '`200` con `replayed: true` y la orden original. Misma llave con otras líneas: `409 po_idempotency_key_reused`.'],
          ['`POST /inventory/po`', 'Cabecera `Idempotency-Key`', 'Igual que `log-po`.'],
          ['`POST /inventory-sync/profiles`, `.../refresh`, `.../profiles/{id}/run`, `.../profiles/apply`', 'Cabecera `Idempotency-Key` (hasta 128 caracteres)', 'Devuelve el primer resultado; no crea ni corre dos veces.'],
          ['`POST /inventory-sync/profiles/{id}/ingest`', 'Campo `batch_id` del lote', '`replayed: true` y la misma corrida. Mismo `batch_id` con otras filas: `409 inventory_sync_batch_id_reused`.'],
          ['`POST /purchase-orders/{id}/erp-reference`', 'Es idempotente por (orden, referencia)', '`changed: false`. Otra referencia para el mismo documento: `409 erp_reference_conflict`.'],
          ['`POST /inventory/po/import`', 'Cada orden del archivo lleva su propia llave', 'Importar el mismo archivo otra vez no duplica órdenes.'],
        ] },
        { t: 'code', text: IDEMPOTENT_PO },
        { t: 'note', tone: 'warn', title: 'Genera la llave una vez por operación', text: 'La llave de idempotencia se genera **antes** del primer intento y se reutiliza en todos los reintentos de esa misma orden. Si generas una nueva en cada intento, cada intento es una orden nueva.' },
      ],
    },

    'api-paso-a-paso/sandbox-y-versiones': {
      title: 'Sandbox y versiones',
      nav: 'Sandbox y versiones',
      description:
        'Un entorno aparte con datos de demostración para construir tu integración sin tocar tus datos reales, y la política de versiones con sus cabeceras Deprecation y Sunset.',
      blocks: [
        { t: 'h2', id: 'sandbox', text: 'El sandbox' },
        { t: 'p', text: 'Un sandbox es una cuenta desechable, separada de la tuya, con la historia de ventas de demostración ya cargada y una llave de **escritura** ya creada. Construyes y pruebas contra él con la misma URL y las mismas rutas que en producción; cuando funciona, cambias la llave.' },
        { t: 'dl', items: [
          ['Quién lo crea', 'Un administrador de la cuenta, desde la tarjeta «Sandbox para desarrolladores» en [Automatización](app:/automatizacion) → «API Keys». Una llave de API no puede crear sandboxes.'],
          ['Cuánto dura', '7 días. Después se borra solo, con sus datos y su llave. Se puede borrar antes con «Eliminar».'],
          ['Cuántos', 'Hasta 2 vivos a la vez por empresa (`409 sandbox_limit_reached` si pides un tercero). Una cuenta de prueba no puede crear sandboxes.'],
          ['Sus límites', 'Los de una cuenta de prueba: 30 SKUs, 1 llave, 120 llamadas por minuto y 200 por día.'],
          ['Aislamiento', 'La llave del sandbox no alcanza tu cuenta real, y tus llaves reales no alcanzan el sandbox: cada llamada se limita a la cuenta de su llave.'],
          ['Sin salida', 'El sandbox no puede mandar correos ni WhatsApp a nadie.'],
        ] },
        { t: 'steps', items: [
          'Como administrador, abre [Automatización](app:/automatizacion), pestaña «API Keys», y baja hasta «Sandbox para desarrolladores».',
          'Pulsa «Crear sandbox». Aparece «Sandbox creado» con dos datos: «Clave de API del sandbox:» y «Acceso para ver qué hicieron tus llamadas en la aplicación:» (un correo y una contraseña).',
          'Copia la clave: «Se muestra una sola vez: cópialo ahora.».',
          'Si quieres ver en la app lo que hicieron tus llamadas, entra con ese acceso en otra ventana privada.',
          'Cuando termines, pulsa «Eliminar» en su fila y confirma «¿Eliminar este sandbox?». Tus datos reales no se tocan.',
        ] },
        { t: 'code', text: SANDBOX_FLOW },
        { t: 'note', tone: 'info', text: 'El sandbox tiene la historia de demostración, no la tuya. Si quieres probar con tus datos, súbelos a él por la API. Si al crearlo aparece «No se pudieron cargar los datos de demostración; el sandbox está vacío.», la cuenta existe y la llave funciona, pero tendrás que cargar datos tú.' },
        { t: 'h2', id: 'versioning', text: 'Política de versiones' },
        { t: 'p', text: 'Todas las rutas viven en `/api/v1`. Dentro de una versión hay cambios que pueden ocurrir en cualquier momento y cambios que nunca ocurren:' },
        { t: 'dl', items: [
          ['Pueden llegar sin aviso', 'Un endpoint nuevo, un campo nuevo en una respuesta, un parámetro opcional nuevo, un `error_code` nuevo para una situación nueva. **Escribe tu cliente para ignorar los campos que no conoce.**'],
          ['Nunca dentro de `v1`', 'Quitar o renombrar un endpoint, un campo o un parámetro; cambiar el tipo o el significado de un campo; volver obligatorio un campo opcional; cambiar un `error_code` existente.'],
          ['Un cambio que rompe', 'Sale como versión nueva (`/api/v2`). La anterior sigue funcionando al menos **12 meses** después del anuncio.'],
          ['Retirar un solo endpoint', 'Con al menos **180 días** de aviso. Sigue funcionando hasta la fecha de retiro.'],
        ] },
        { t: 'h2', id: 'deprecation-headers', text: 'Las cabeceras Deprecation y Sunset' },
        { t: 'p', text: 'Desde el día en que se anuncia el retiro de un endpoint, **cada** respuesta suya trae estas cabeceras, así tu sistema se entera por la propia llamada:' },
        { t: 'code', text: DEPRECATION_HEADERS },
        { t: 'dl', items: [
          ['`Deprecation`', 'El momento del anuncio, como `@` + segundos Unix (RFC 9745).'],
          ['`Sunset`', 'La fecha HTTP desde la que el endpoint puede desaparecer (RFC 8594).'],
          ['`Link` con `rel="successor-version"`', 'La ruta que lo reemplaza, cuando hay una.'],
          ['`Link` con `rel="deprecation"`', 'La página de esta política.'],
        ] },
        { t: 'p', text: 'Hoy **ningún** endpoint está en retiro, así que no verás estas cabeceras. Registra las cabeceras de respuesta en tus logs, o alerta si aparece `Sunset`, para enterarte a tiempo el día que llegue.' },
        { t: 'note', tone: 'info', title: 'La versión de los webhooks', text: 'Los eventos de webhook llevan su propio `api_version` (hoy `2026-10-05`) en el sobre de cada entrega. Un cambio que rompa la forma de un evento cambia esa fecha. Ver [Webhooks](/docs/api-paso-a-paso/webhooks).' },
      ],
    },

    'api-paso-a-paso/catalogo-e-inventario': {
      title: 'Catálogo e inventario por API',
      nav: 'Catálogo e inventario',
      description:
        'Los endpoints para leer y escribir el stock, los proveedores, las bodegas, los conteos y los traslados, y para leer el semáforo y el trabajo del día.',
      blocks: [
        { t: 'p', text: 'Todas estas rutas están bajo `/inventory`. Las lecturas funcionan con una llave de lectura; las escrituras necesitan una de escritura. Si la llave está limitada a algunas bodegas, solo ve y toca esas bodegas.' },
        { t: 'h2', id: 'stock', text: 'Stock por SKU' },
        { t: 'table', head: ['Método y ruta', 'Qué hace', 'Llave'], rows: [
          ['`GET /inventory/stock/page`', 'Lista paginada del stock. Parámetros: `limit`, `offset`, `q` (búsqueda), `warehouse`.', 'lectura'],
          ['`GET /inventory/stock`', 'Todo el stock de una vez (sin paginar).', 'lectura'],
          ['`GET /inventory/stock/lookup`', 'Busca registros de stock.', 'lectura'],
          ['`GET /inventory/stock/{sku}`', 'Un registro.', 'lectura'],
          ['`GET /inventory/stock/{sku}/history`', 'La historia del stock de un SKU.', 'lectura'],
          ['`PUT /inventory/stock/{sku}`', 'Crea o reemplaza el registro. `current_stock` es obligatorio.', 'escritura'],
          ['`PATCH /inventory/stock/{sku}`', 'Cambia algunos campos de un registro que ya existe. Nunca crea uno.', 'escritura'],
          ['`DELETE /inventory/stock/{sku}`', 'Borra el registro de stock.', 'escritura'],
          ['`PATCH /inventory/stock/{sku}/product-type`', 'Cambia el tipo de producto (terminado, componente…).', 'escritura'],
          ['`GET` / `PUT` / `DELETE /inventory/stock/{sku}/suppliers[/{supplier_id}]`', 'Los proveedores vinculados a un SKU.', 'lectura / escritura'],
        ] },
        { t: 'code', text: STOCK_PAGE },
        { t: 'code', text: STOCK_PUT },
        { t: 'p', text: 'Campos que acepta `PUT`/`PATCH`: `display_name`, `current_stock`, `min_stock`, `lead_time_days`, `unit_cost`, `moq`, `supplier`, `notes`, `sale_price`, `category`, `family`, `brand`, `unit_of_measure`, `barcode`, `warehouse`. La respuesta es el registro completo:' },
        { t: 'code', text: STOCK_RECORD },
        { t: 'p', text: 'Los campos `*_set_by` dicen quién fijó cada valor (`user`, `file`, `supplier_rule`…). Lo que escribes por la API cuenta como dato tuyo.' },
        { t: 'note', tone: 'warn', title: 'Si sincronizas el stock, no lo pises', text: 'Si un perfil de [sincronización](/docs/api-paso-a-paso/sincronizacion-y-archivos) es dueño del campo `current_stock`, la próxima corrida de ese perfil reemplaza lo que escribas a mano. Para mantener el stock al día desde tu sistema, usa la sincronización en lugar de `PUT` sueltos.' },
        { t: 'h3', id: 'bulk', text: 'Importar el stock desde un archivo' },
        { t: 'code', text: BULK },
        { t: 'p', text: '`/inventory/bulk/preview` no toca ninguna fila: te dice qué columnas detectó (`detected_mapping`), qué columnas no usó y qué escribiría. Si un perfil de sincronización es dueño de alguno de esos campos, lo avisa en `synced_overwrites`. `GET /inventory/template.csv` descarga la plantilla con los encabezados que se reconocen.' },
        { t: 'h2', id: 'status', text: 'El semáforo y el trabajo del día' },
        { t: 'dl', items: [
          ['`GET /inventory/status`', 'El semáforo por SKU: señal, cobertura, punto de reorden y cantidad recomendada. Parámetros opcionales: `session_id` (sin él, la sesión activa), `signal`, `supplier`, `abc`, `by_warehouse`, `q`, `skus`, `without_forecast`, `service_level`, `sort`, `order`, `limit`, `offset`.'],
          ['`GET /inventory/morning-briefing`', 'El trabajo del día: riesgos, recomendaciones con su motivo, cambios de demanda e indicadores. Parámetros: `session_id`, `service_level`.'],
          ['`GET /inventory/dashboard-summary`', 'Los números del panel.'],
          ['`GET /inventory/optimize`', 'Compras y traslados sugeridos por el optimizador, por SKU y bodega (`session_id`, `horizon_days`).'],
          ['`GET /inventory/setup-gaps`', 'SKUs a los que les falta configuración (costo, tiempo de entrega…).'],
          ['`GET /inventory/dead-capital`, `/margin-erosion`, `/supplier-cost-inflation`, `/forecast-money`', 'Capital inmovilizado, margen que se erosiona, inflación de costos y proyección de ingresos, costo y margen.'],
        ] },
        { t: 'code', text: STATUS_CALL },
        { t: 'code', text: STATUS_ROW },
        { t: 'table', head: ['`signal`', 'Significado'], rows: [
          ['`PEDIR_YA`', 'Pide ya: el stock no cubre el tiempo de entrega.'],
          ['`PEDIR_PRONTO`', 'Pide pronto.'],
          ['`OK`', 'Cubierto.'],
          ['`SOBRESTOCK`', 'Hay más de lo necesario.'],
          ['`SIN_DATOS`', 'No hay stock registrado: **no sabemos**, que no es lo mismo que «está bien».'],
        ] },
        { t: 'p', text: 'Los campos `lead_time_source`, `unit_cost_source` y `moq_source` dicen de dónde salió cada supuesto: `user` (lo escribiste), `file` (vino en tu archivo), `supplier_rule` (una regla de proveedor), `learned` (aprendido de tus recepciones; solo en tiempo de entrega) o `default` (StockAI lo supuso). Maneja los cinco. El porqué de cada recomendación viene estructurado en `explanation_code` + `explanation_params`: decide por eso, no por el texto `explanation`.' },
        { t: 'h2', id: 'suppliers', text: 'Proveedores' },
        { t: 'table', head: ['Método y ruta', 'Qué hace'], rows: [
          ['`GET /inventory/suppliers`, `GET /inventory/suppliers/page`', 'Lista (completa, o paginada con `limit`, `offset`, `q`).'],
          ['`POST /inventory/suppliers`', 'Crea un proveedor. Solo `name` es obligatorio.'],
          ['`PATCH /inventory/suppliers/{id}`', 'Cambia sus datos.'],
          ['`DELETE /inventory/suppliers/{id}` / `POST .../{id}/reactivate`', 'Lo desactiva / lo reactiva (no se borra).'],
          ['`POST /inventory/suppliers/import/preview`, `POST /inventory/suppliers/import`', 'Importar desde un archivo (plantilla en `GET /inventory/suppliers/import/template`).'],
          ['`GET /inventory/suppliers/scorecard`, `/lead-time-alerts`, `/contact-health`', 'Cumplimiento, proveedores que tardan más de lo habitual y datos de contacto que faltan.'],
          ['`POST /inventory/suppliers/{id}/price-breaks`, `GET /inventory/price-breaks`', 'Descuentos por volumen.'],
        ] },
        { t: 'code', text: SUPPLIER_CREATE },
        { t: 'p', text: 'Campos: `name`, `email`, `phone`, `whatsapp`, `lead_time_days`, `lead_time_std`, `review_period_days`, `payment_terms`, `payment_terms_days`, `notes` y `erp_code`. El `erp_code` es el código del proveedor en tu ERP: es lo que el [feed de órdenes](/docs/api-paso-a-paso/pedidos-y-proveedores) usa para emparejar documentos.' },
        { t: 'h2', id: 'warehouses', text: 'Bodegas' },
        { t: 'ul', items: [
          '`GET /inventory/warehouses` lista las bodegas (`id`, `name`, `is_default`…). `POST` crea una y `PATCH /inventory/warehouses/{name}` la cambia. El número de bodegas tiene un tope por plan.',
          '`GET` / `PUT` / `DELETE /inventory/warehouses/lanes`: las rutas de traslado entre bodegas.',
        ] },
        { t: 'h2', id: 'counts', text: 'Conteos físicos' },
        { t: 'code', text: COUNT_FLOW },
        { t: 'p', text: 'Un conteo se abre (`POST`), se llenan sus líneas (`PUT .../lines`, `DELETE .../lines/{sku}`), se revisa (`GET .../preview`) y se aplica (`POST .../apply`) o se cierra / cancela (`.../close`, `.../cancel`). Aplicar ajusta el stock a lo contado.' },
        { t: 'h2', id: 'transfers', text: 'Traslados entre bodegas' },
        { t: 'code', text: TRANSFER },
        { t: 'p', text: 'Después: `POST /inventory/transfers/{id}/receive` cuando llega, `.../close` para cerrarlo y `.../cancel` para anularlo. `GET /inventory/transfers` los lista.' },
        { t: 'h2', id: 'more', text: 'Otros recursos del inventario' },
        { t: 'dl', items: [
          ['Eventos de demanda', '`/inventory/events` y su catálogo: temporadas y fechas que mueven la demanda, con sus multiplicadores.'],
          ['Listas de materiales', '`/inventory/bom/{parent_sku}`: componentes de un producto armado; `GET /inventory/production-requirements` explota la demanda en componentes.'],
          ['Mermas', '`GET` / `POST /inventory/shrinkage` y sus motivos.'],
          ['Dinero', '`/inventory/cash-calendar`, `/inventory/roi`, `/inventory/roi/monthly`.'],
          ['Informe', '`GET /inventory/report/pdf` descarga el informe de inventario en PDF.'],
        ] },
      ],
    },

    'api-paso-a-paso/pronosticos-y-sesiones': {
      title: 'Pronósticos y sesiones por API',
      nav: 'Pronósticos y sesiones',
      description:
        'Cómo subir las ventas, entrenar y esperar el resultado, y leer pronósticos, precisión y resultados de una sesión.',
      blocks: [
        { t: 'p', text: 'Una **sesión** es una actualización del pronóstico: unas ventas, una configuración y el resultado de entrenarla. La app trabaja con la sesión **activa**, la que devuelve `GET /planning` en `active_session_id`. Las sesiones nunca se borran: `DELETE /sessions/{id}` las archiva y `POST /sessions/{id}/restore` las devuelve.' },
        { t: 'h2', id: 'nightly', text: 'El ciclo nocturno completo' },
        { t: 'p', text: 'Este es el trabajo que la mayoría de las integraciones necesita: reemplazar el archivo de ventas, reentrenar y esperar.' },
        { t: 'code', text: NIGHTLY },
        { t: 'steps', items: [
          'Busca una vez el `id` de tu fuente de ventas con `GET /data-sources` (o `GET /datasets`) y guárdalo en tu configuración: ese id no cambia.',
          'Cada noche reemplaza el archivo con `POST /data-sources/{id}/file` (multipart, campo `file`). La fuente conserva su id y su mapeo de columnas. Acepta `.csv`, `.xlsx`, `.xls`, `.parquet` y `.json`.',
          'Pide la sesión activa con `GET /planning`.',
          'Si la sesión tiene una tarea programada, StockAI reentrena solo cuando el archivo cambia y puedes saltarte este paso. Si no, encola el entrenamiento con `POST /sessions/{id}/train`.',
          'Consulta `GET /sessions/{id}/train/status` cada pocos segundos mientras diga `QUEUED` o `RUNNING`. Termina en `COMPLETED` o `FAILED`.',
        ] },
        { t: 'code', text: TRAIN_STATUS },
        { t: 'note', tone: 'warn', text: 'Si encolas un entrenamiento sobre una sesión que no está en un estado entrenable (por ejemplo, una que ya está corriendo), recibes `409 session_not_trainable`. El número de entrenamientos por día también tiene tope según el plan (10 en el Completo).' },
        { t: 'h2', id: 'data-sources', text: 'Fuentes de datos y datasets' },
        { t: 'table', head: ['Método y ruta', 'Qué hace', 'Llave'], rows: [
          ['`GET /data-sources`', 'Lista tus fuentes (archivos y bases SQL).', 'lectura'],
          ['`POST /data-sources/file`', 'Crea una fuente nueva a partir de un archivo.', 'escritura'],
          ['`POST /data-sources/{id}/file`', 'Reemplaza el archivo de una fuente, conservando id y mapeo. El anterior no se borra: se guarda aparte.', 'escritura'],
          ['`GET /data-sources/{id}/preview`, `/analyze`', 'Vista previa y análisis de la fuente.', 'lectura'],
          ['`POST /data-sources/sql`, `.../execute-query`, `.../materialize`', 'Fuentes SQL: crear, consultar y guardar el resultado como dataset.', 'escritura'],
          ['`DELETE /data-sources/{id}`', 'Borra una fuente. Se rechaza con `data_source_in_use` si alguna sesión (incluso archivada) la usa.', 'escritura'],
          ['`GET /datasets`, `POST /datasets`, `GET /datasets/{id}`', 'Los datasets de entrenamiento.', 'lectura / escritura'],
        ] },
        { t: 'h2', id: 'sessions', text: 'Sesiones y configuración' },
        { t: 'table', head: ['Método y ruta', 'Qué hace'], rows: [
          ['`GET /sessions`, `GET /sessions/summary`, `GET /sessions/{id}`', 'Listar y leer sesiones.'],
          ['`POST /sessions`', 'Crea una sesión en borrador (`name` obligatorio; `description`, `tags`).'],
          ['`POST /sessions/{id}/dataset`, `POST /sessions/{id}/upload`', 'Adjunta un dataset existente o sube uno nuevo.'],
          ['`/sessions/{id}/configure/columns`, `/features`, `/models`, `/validation`', 'Los pasos del asistente de entrenamiento (GET para leer, POST para guardar).'],
          ['`GET /sessions/{id}/data-gate`, `POST .../configure/remediations`', 'El control de calidad de datos y tus respuestas a él.'],
          ['`POST /sessions/{id}/train`', 'Encola el entrenamiento (opcionales: `user_horizon_days`, `user_granularity`).'],
          ['`POST /sessions/{id}/reforecast`', 'Crea una sesión NUEVA que pronostica con los modelos guardados sobre ventas más recientes, sin reentrenar.'],
          ['`POST /sessions/{id}/backtest`', 'Lanza una prueba hacia atrás. Las sesiones de backtest nunca mueven la planificación.'],
          ['`GET /jobs/active`, `GET /jobs/{id}`, `GET /jobs/{id}/logs`, `DELETE /jobs/{id}`', 'Los trabajos en cola: verlos, leer su log y cancelarlos.'],
        ] },
        { t: 'h3', id: 'schedule', text: 'Reentrenar con horario' },
        { t: 'code', text: SCHEDULE },
        { t: 'p', text: '`cron_expr` es una expresión cron (en el ejemplo: lunes a las 6:00). `GET /schedules` lista todas, `GET /schedules/history` sus corridas y `DELETE /sessions/{id}/schedule` quita el horario. Es lo mismo que la pestaña «Tareas programadas» de [Automatización](app:/automatizacion).' },
        { t: 'h2', id: 'reading', text: 'Leer el pronóstico' },
        { t: 'table', head: ['Ruta (`GET`)', 'Qué devuelve'], rows: [
          ['`/sessions/{id}/forecast-series/{sku}`', 'Historia y pronóstico de un SKU con sus cuantiles (`p10`, `p50`, `p90`…). Opcional: `model`.'],
          ['`/sessions/{id}/forecast-total`', 'Todo el catálogo sumado como una serie (`granularity`).'],
          ['`/sessions/{id}/results`', 'Pronósticos y resultados por modelo (`level`).'],
          ['`/sessions/{id}/accuracy`', 'Precisión contra los modelos de referencia, por SKU y total (`threshold`).'],
          ['`/sessions/{id}/metrics`, `/routing`, `/warnings`', 'Métricas, qué modelo se eligió para cada SKU y avisos de la corrida.'],
          ['`/sessions/{id}/sku-intelligence/{sku}`, `/decomposition/{sku}`', 'Ficha de un SKU y su descomposición (tendencia, estacionalidad).'],
          ['`/sessions/{id}/forecast-vs-actual`', 'Lo pronosticado contra lo vendido.'],
          ['`/sessions/{id}/reports/{format}`', 'Descarga un informe (antes, `POST .../reports/generate` y `GET .../reports/status`).'],
        ] },
        { t: 'code', text: FORECAST_SERIES },
        { t: 'h2', id: 'bi', text: 'Datasets para BI' },
        { t: 'p', text: 'Para Power BI, Excel o Looker hay tablas planas pensadas para leerse enteras: `/datasets/forecast-points`, `/datasets/inventory-status`, `/datasets/accuracy`, `/datasets/purchase-order-lines`, `/datasets/receptions` y `/datasets/committed-demand`; `/datasets/schema` describe sus columnas. Aceptan `format`, `page`, `limit` y `session_id`. Como muchas herramientas de BI no dejan poner `Authorization`, usa `X-API-Key`.' },
        { t: 'code', text: BI_DATASET },
      ],
    },

    'api-paso-a-paso/pedidos-y-proveedores': {
      title: 'Pedidos y tu ERP por API',
      nav: 'Pedidos y proveedores',
      description:
        'Registrar y recibir órdenes de compra, y sacar las órdenes aprobadas hacia tu ERP con un cursor, en el formato de tu ERP, devolviendo el número de documento.',
      blocks: [
        { t: 'h2', id: 'log-po', text: 'Registrar la orden que salió' },
        { t: 'p', text: '`POST /inventory/log-po?session_id=...` registra una orden basada en las recomendaciones. Sin ella, la orden no existe para StockAI: no se espera su recepción y nunca se aprende el tiempo de entrega real de tus proveedores. Manda lo que decidió el comprador por línea, incluidas las rechazadas:' },
        { t: 'code', text: IDEMPOTENT_PO },
        { t: 'dl', items: [
          ['`items[].status`', '`approved` (tal cual), `modified` (cambió la cantidad) o `rejected` (no se pidió). Es la medida de cuánto se sigue a StockAI.'],
          ['`items[].recommended_qty` / `final_qty`', 'Lo que recomendó StockAI y lo que se pidió.'],
          ['`items[].unit_cost`, `supplier`, `supplier_id`, `warehouse`, `currency`', 'Opcionales por línea.'],
          ['`destination_warehouse`', 'A qué bodega llega. Si tu llave está limitada a bodegas, debe ser una de las suyas.'],
          ['`cost_center_id`', 'Centro de costo al que se imputa (opcional).'],
          ['Sin `items`', 'Se registran todos los SKUs en `PEDIR_YA` / `PEDIR_PRONTO` de la sesión, pero sin decisiones por línea (no cuenta para la adopción).'],
        ] },
        { t: 'code', text: LOG_PO_RESPONSE },
        { t: 'note', tone: 'warn', title: 'Presupuestos', text: 'Si la cuenta tiene presupuestos de compra, una orden que los supera trae `budget_warnings` (tope blando) o se rechaza (tope duro). Levantar un tope duro es decisión de un administrador en la app; una llave no puede.' },
        { t: 'h3', id: 'manual-po', text: 'Una orden escrita a mano' },
        { t: 'code', text: MANUAL_PO },
        { t: 'p', text: '`POST /inventory/po` crea una orden sin sesión detrás (`source: "manual"`): `supplier_id` y `lines` (`sku`, `qty`, `unit_cost` opcional) obligatorios. Acepta la misma `Idempotency-Key`. Si el proveedor no existe: `404 supplier_not_found`.' },
        { t: 'h3', id: 'import-po', text: 'Importar órdenes desde un archivo' },
        { t: 'p', text: '`POST /inventory/po/import/preview` y `POST /inventory/po/import` (multipart `file`, `mapping` opcional) crean una orden por cada (referencia, proveedor, bodega) del archivo. Importar el mismo archivo dos veces no duplica. Plantilla: `GET /inventory/po/import/template`.' },
        { t: 'h2', id: 'lifecycle', text: 'El ciclo de vida de una orden' },
        { t: 'table', head: ['Método y ruta', 'Qué hace', 'Llave'], rows: [
          ['`GET /inventory/po-history/page`', 'Historial paginado (`limit`, `offset`, `status`, `q`).', 'lectura'],
          ['`GET /inventory/po/{id}/items`', 'Las líneas de una orden.', 'lectura'],
          ['`POST /inventory/po/{id}/send`', 'Manda el PDF a cada proveedor por correo y WhatsApp. Los que no tienen contacto se omiten y se informan. Necesita que un administrador de la cuenta tenga el correo verificado.', 'escritura'],
          ['`POST /inventory/po/{id}/receive`', 'Registra la llegada, total o parcial. Suma el stock y aprende el tiempo de entrega real.', 'escritura'],
          ['`POST /inventory/po/{id}/unreceive`, `.../unsend`', 'Deshace una recepción o un envío marcado.', 'escritura'],
          ['`GET /inventory/po/overdue`', 'Órdenes cuya llegada esperada ya pasó sin recepción.', 'lectura'],
          ['`GET /inventory/status/export-po`', 'La orden sugerida como CSV (`session_id`, `signals`, `warehouse`).', 'lectura'],
        ] },
        { t: 'code', text: RECEIVE },
        { t: 'note', tone: 'info', text: 'Aprobar, rechazar, cancelar, reabrir y marcar pagada una orden **no** se puede con una llave: son decisiones con nombre de persona y se hacen en [Pedidos](app:/pedidos).' },
        { t: 'h2', id: 'erp-feed', text: 'El feed de órdenes aprobadas para tu ERP' },
        { t: 'p', text: '`GET /purchase-orders/export` devuelve las órdenes aprobadas que cambiaron desde la última vez que leíste, la más antigua primero, con un cursor para continuar. Es una lectura pura: funciona con una llave de lectura y no marca nada.' },
        { t: 'code', text: FEED },
        { t: 'code', text: FEED_RESPONSE },
        { t: 'dl', items: [
          ['`since`', 'El `next_cursor` de la página anterior (tiene la forma `po_<número>`). Sin él empiezas desde el principio. Un cursor que no emitió este feed se rechaza con `400 feed_cursor_invalid`.'],
          ['`limit`', 'Órdenes por página: 100 por defecto, máximo 500.'],
          ['`has_more`', '`true` si hay otra página: pídela enseguida con el nuevo cursor.'],
          ['`held_back`', 'Órdenes que cambiaron pero todavía esperan aprobación. No salen hasta aprobarse; cuando se aprueban, vuelven a aparecer solas.'],
          ['`state`', '`open`, `partially_received`, `received` o `cancelled`. Una orden cancelada **sigue** en el feed con ese estado: tu ERP debe anular la suya.'],
          ['`documents[]`', 'Un documento por proveedor. `document_id` y `line_id` son los mismos en cada exportación: úsalos para no crear la compra dos veces.'],
          ['`supplier.mapped`', '`false` si el proveedor no tiene `erp_code`: el documento sale igual, marcado, para que no se pierda.'],
          ['`expected_date_source`', 'De dónde sale la fecha esperada: el tiempo de entrega aprendido, o una fecha que el proveedor prometió y una persona aceptó.'],
        ] },
        { t: 'code', text: FEED_LOOP },
        { t: 'steps', items: [
          'Lee una página con el cursor que guardaste (ninguno la primera vez).',
          'Importa cada orden en tu ERP, emparejando por `document_id`.',
          'Guarda `next_cursor` **después** de importar, no antes: si tu proceso se cae a la mitad, vuelve a leer lo que no terminó.',
          'Si `has_more` es `true`, repite; si no, espera hasta la próxima corrida.',
          'Escribe de vuelta el número que le dio tu ERP a cada documento (abajo).',
        ] },
        { t: 'note', tone: 'info', text: 'Una orden recién aprobada tarda unos 10 segundos en aparecer en el feed. Es a propósito: evita que un cursor salte una orden cuya transacción todavía no terminó.' },
        { t: 'h3', id: 'erp-formats', text: 'El archivo en el formato de tu ERP' },
        { t: 'p', text: '`GET /purchase-orders/export/file?po_ids=<id1>,<id2>&format=<clave>` devuelve las órdenes elegidas como el archivo que importa tu ERP, un documento por proveedor. Las canceladas y las que esperan aprobación se rechazan (`409 export_order_cancelled`, `409 po_approval_required`). `GET /purchase-orders/export/formats` lista los formatos:' },
        { t: 'table', head: ['`format`', 'Formato', 'Extensión', 'Probado contra un sistema real'], rows: [
          ['`csv`', 'CSV genérico', '`.csv`', 'Sí'],
          ['`xlsx`', 'Excel genérico', '`.xlsx`', 'Sí'],
          ['`sap`', 'SAP (estructura BAPI_PO_CREATE1)', '`.txt`', 'No — faltan `COMP_CODE`, `PURCH_ORG`, `PUR_GROUP`, `PLANT`'],
          ['`dynamics_bc`', 'Dynamics 365 / Business Central', '`.csv`', 'No'],
          ['`netsuite`', 'Importación CSV de NetSuite', '`.csv`', 'No'],
          ['`odoo`', 'Odoo', '`.csv`', 'No'],
          ['`oracle_ebs`', 'Oracle E-Business Suite (open interface)', '`.csv`', 'No — falta `SHIP_TO_ORGANIZATION_CODE`'],
        ] },
        { t: 'code', text: ERP_FILE },
        { t: 'note', tone: 'warn', text: 'Los formatos marcados «No» (`verified: false`) siguen la estructura documentada de cada ERP pero no se han importado en una instalación real. Los campos de `unmapped_fields` StockAI no los conoce: complétalos en tu ERP o en tu proceso antes de importar. Prueba primero en un ambiente de pruebas de tu ERP.' },
        { t: 'h3', id: 'erp-reference', text: 'Devolver el número de documento del ERP' },
        { t: 'code', text: ERP_REF },
        { t: 'ul', items: [
          'Guarda el número que tu ERP le dio al documento. Es idempotente: repetirlo con el mismo número responde `changed: false`.',
          'Si la orden tiene documentos de varios proveedores, manda `supplier_id`; si no, `400 erp_reference_supplier_required` te lista los proveedores.',
          'Un número distinto para un documento que ya tiene uno: `409 erp_reference_conflict`. Un número que ya usa otra orden: `409 erp_reference_in_use`. Nunca se sobreescribe.',
          'Cualquier cambio en una orden la vuelve a poner en el feed, también escribir su referencia: la verás otra vez con `acknowledged: true` y `erp_reference` lleno. Tu importador debe saltarse los documentos que ya tiene (por `document_id`).',
          '`GET /purchase-orders/unacknowledged` lista las órdenes abiertas y aprobadas con documentos que tu ERP todavía no confirmó: tu tarea pendiente.',
        ] },
      ],
    },

    'api-paso-a-paso/sincronizacion-y-archivos': {
      title: 'Sincronización de stock y archivos por API',
      nav: 'Sincronización y archivos',
      description:
        'Mantener el stock al día desde tu sistema: perfiles de sincronización, envío de lotes idempotentes (push), su estado y el resumen de la sincronización, y la entrega de archivos por SFTP o S3.',
      blocks: [
        { t: 'p', text: 'Hay tres formas de que el stock de StockAI siga al de tu sistema sin que nadie lo cargue a mano. Las tres pasan por el mismo motor: tu mapeo de columnas, la validación de cada fila, un **freno de seguridad** que detiene un cambio sospechoso y un registro de cada corrida.' },
        { t: 'table', head: ['Forma', 'Quién mueve los datos', 'Se configura'], rows: [
          ['Lectura de tu base de datos', 'StockAI consulta tu base (SQL o MongoDB) cada cierto tiempo.', 'En [Sincronización de inventario](app:/sincronizacion) o por API.'],
          ['Envío (push)', 'Tu sistema manda las filas a StockAI.', 'Por API (esta página) o en la pantalla.'],
          ['Entrega de archivos', 'Tu sistema deja un archivo en un SFTP o un bucket S3 y StockAI lo recoge.', 'Solo en la pantalla, por un administrador.'],
        ] },
        { t: 'h2', id: 'push', text: 'Enviar el stock desde tu sistema (push)' },
        { t: 'p', text: 'Si no puedes abrir tu base de datos a StockAI, tu sistema manda las filas. Primero creas un perfil `push` que dice qué columna es qué; después mandas lotes.' },
        { t: 'steps', items: [
          'Crea el perfil con `POST /inventory-sync/profiles` y `source_kind: "push"`. En `mapping`, a cada campo de StockAI le dices de qué columna de tus filas sale. `sku` y `current_stock` son obligatorios. Nace apagado (`enabled: false`).',
          'Haz una prueba en seco: manda un lote con `dry_run: true`. No escribe nada y te dice qué crearía, qué actualizaría y qué filas rechazaría.',
          'Enciende el perfil con `POST /inventory-sync/profiles/{id}/enable`. Se rechaza con `inventory_sync_dry_run_required` si no hubo una prueba en seco desde el último cambio de configuración.',
          'Manda los lotes de verdad, cada uno con su propio `batch_id`.',
          'Vigila el estado con `GET /inventory-sync/overview` o `GET /inventory-sync/health`.',
        ] },
        { t: 'code', text: PUSH_PROFILE },
        { t: 'p', text: 'Campos de StockAI que puedes mapear: `sku`, `warehouse`, `current_stock`, `min_stock`, `unit_cost`, `supplier`, `lead_time_days`, `category`, `brand`, `unit_of_measure`, `barcode`, `sale_price`, `display_name`. Cada uno acepta, además de `column`: `cast` (`auto`, `number`, `integer`, `text`), `trim`, `case` (`none`, `upper`, `lower`), `decimal` (`auto`, `dot`, `comma`), `multiplier`, `default` y `value_map`. `GET /inventory-sync/fields` devuelve la lista completa de opciones y límites.' },
        { t: 'dl', items: [
          ['`missing_policy`', 'Qué pasa con un SKU que deja de venir en un envío completo: `ignore` (nada), `mark_inactive` o `zero`.'],
          ['`negative_policy`', 'Stock negativo: `reject` (la fila se rechaza) o `zero`.'],
          ['`duplicate_policy`', 'El mismo SKU y bodega dos veces: `reject` o `sum`.'],
          ['`default_warehouse`', 'La bodega de las filas que no traen una.'],
          ['`allow_new_warehouses`', 'Si una bodega desconocida se crea (por defecto no: la fila se rechaza).'],
          ['`brake_max_vanished_pct`, `brake_min_row_ratio`, `brake_max_rejected_pct`, `brake_max_jump_pct`', 'El freno de seguridad: por defecto se detiene si desaparece más del 20 % de los SKUs, si llegan menos de la mitad de las filas de lo normal o si se rechaza más del 50 %.'],
          ['`stock_model`', '`snapshot` (cada fila es el stock actual), `aggregate` o `ledger` (cada fila es un movimiento).'],
        ] },
        { t: 'h3', id: 'dry-run', text: 'La prueba en seco' },
        { t: 'code', text: PUSH_DRY },
        { t: 'code', text: PUSH_DRY_RESPONSE },
        { t: 'p', text: 'En el ejemplo, dos filas actualizarían el stock (con el antes y el después) y la tercera se rechaza con `sku_blank`. Cada rechazo trae su código, sus parámetros y el número de fila.' },
        { t: 'h3', id: 'real-batch', text: 'El lote de verdad' },
        { t: 'code', text: PUSH_REAL },
        { t: 'ul', items: [
          '`batch_id`: tu id del lote, de 1 a 128 caracteres `[A-Za-z0-9._:-]`. Reintentar con el mismo id y las mismas filas no aplica nada dos veces.',
          'Sin `snapshot_id` el lote es **parcial**: actualiza los SKUs que nombra y nunca da por «desaparecido» uno que no vino.',
          'Hasta 50.000 filas por lote (más: `413 inventory_sync_ingest_too_large`; manda varios).',
          'Si tus filas traen objetos anidados, se aplanan a rutas con punto (`stock.on_hand`).',
        ] },
        { t: 'p', text: 'También puedes mandar NDJSON (una fila JSON por línea), con los demás campos como parámetros de la URL:' },
        { t: 'code', text: PUSH_NDJSON },
        { t: 'h3', id: 'snapshot', text: 'Un catálogo completo en varias partes' },
        { t: 'code', text: PUSH_SNAPSHOT },
        { t: 'p', text: 'Con `snapshot_id`, las partes se guardan aparte y la que lleva `last: true` aplica el catálogo entero de una vez, con todos los frenos (SKUs que desaparecen, caída de filas). Es la forma correcta de mandar «este es todo mi stock» cuando no cabe en un lote.' },
        { t: 'h2', id: 'overview', text: 'El resumen: ¿está al día el stock?' },
        { t: 'code', text: OVERVIEW },
        { t: 'dl', items: [
          ['`state`', '`none` (no hay fuentes), `waiting` (esperando la primera corrida), `fresh` (al día), `attention` (algo espera a una persona) o `blocked`.'],
          ['`attention[]`', 'Lo que solo una persona puede resolver, lo peor primero: un archivo de stock retenido para decidir, una sincronización que el freno detuvo, una fuente que nos rechaza, una sincronización atrasada, filas rechazadas. Cada elemento trae los ids que la acción necesita.'],
          ['`sources[]`', 'Cada fuente — base de datos, entrega de archivos o push — con su frescura y su última corrida. `files_7d` resume los archivos de los últimos 7 días en las fuentes de archivo.'],
        ] },
        { t: 'p', text: '`/overview` nunca responde `503`: es para leer. Para un monitor de disponibilidad usa `/health?strict=true`, que responde `503` si algún perfil no está bien:' },
        { t: 'code', text: HEALTH_STRICT },
        { t: 'h2', id: 'operate', text: 'Operar los perfiles' },
        { t: 'table', head: ['Método y ruta', 'Qué hace'], rows: [
          ['`GET /inventory-sync/profiles`, `GET .../profiles/{id}`', 'Perfiles con su estado: activo, último éxito, atrasado, frenado.'],
          ['`PATCH /inventory-sync/profiles/{id}`', 'Cambia un perfil. Si cambia lo que escribe, se apaga hasta una nueva prueba en seco.'],
          ['`POST .../profiles/{id}/dry-run`', 'Prueba en seco de un perfil guardado que lee una base de datos.'],
          ['`POST .../profiles/{id}/run`', '«Sincronizar ahora»: responde `202` con la corrida en marcha. `{"override_brake": true}` pasa el freno una vez (queda auditado).'],
          ['`POST /inventory-sync/refresh`', '«Actualizar ahora» (todo, un perfil o algunos `skus`); espera hasta `wait_seconds` y respeta un tiempo mínimo entre corridas (`status: cooldown`, `retry_after_s`).'],
          ['`GET .../profiles/{id}/runs`, `.../runs/{run_id}`, `.../runs/{run_id}/rejected.csv`', 'Historial de corridas, el detalle de una y sus filas rechazadas en CSV.'],
          ['`POST .../profiles/{id}/disable`, `DELETE .../profiles/{id}`', 'Apagar o borrar el perfil. El stock que sincronizó se queda como está.'],
          ['`GET /inventory-sync/freshness`, `/ownership`', 'Qué tan al día está el stock y qué perfil es dueño de cada campo.'],
        ] },
        { t: 'h3', id: 'as-code', text: 'Perfiles como código (CI)' },
        { t: 'code', text: APPLY_DOC },
        { t: 'p', text: '`POST /inventory-sync/profiles/apply` recibe un documento JSON o YAML: lo crea, o lo actualiza por su `slug`. Aplicar el mismo archivo otra vez responde `action: unchanged`, así que tu CI puede aplicarlo en cada despliegue. `POST /inventory-sync/profiles/validate` solo valida y devuelve cada problema con su ruta.' },
        { t: 'h2', id: 'file-drop', text: 'Entrega de archivos (SFTP o S3)' },
        { t: 'p', text: 'Si tu ERP ya deja un export en una carpeta, no hace falta programar nada: un administrador configura en [Sincronización de inventario](app:/sincronizacion) un servidor SFTP o un bucket S3, y StockAI recoge cada archivo nuevo. Un archivo puede alimentar las **ventas** (reemplaza un dataset) o el **stock**.' },
        { t: 'ul', items: [
          'Solo lee un archivo cuando terminó de subirse (dos lecturas que coinciden en tamaño y fecha, y al menos un minuto de antigüedad).',
          'El mismo contenido nunca se aplica dos veces.',
          'Un archivo sospechoso — vacío, con otras columnas o con muchas menos filas — se **retiene** para que una persona decida, en lugar de borrar la historia.',
          'Después mueve el archivo a `processed/` o `rejected/` (con una nota `.reason.txt`). Nunca lo borra.',
        ] },
        { t: 'note', tone: 'info', title: 'No se configura con una llave', text: 'La entrega de archivos guarda las credenciales de tu servidor, así que sus rutas (`/file-drop`) no se pueden llamar con una llave de API. Lo que sí puedes hacer con la llave es vigilarla: sus fuentes y sus archivos retenidos aparecen en `GET /inventory-sync/overview`.' },
        { t: 'h2', id: 'sales-file', text: 'Y las ventas' },
        { t: 'p', text: 'Para las ventas, lo habitual es reemplazar el archivo de la fuente cada noche con `POST /data-sources/{id}/file`. Ver [Pronósticos y sesiones](/docs/api-paso-a-paso/pronosticos-y-sesiones).' },
      ],
    },

    'api-paso-a-paso/webhooks': {
      title: 'Webhooks',
      description:
        'Que StockAI avise a tu sistema cuando pasa algo: qué eventos hay, qué traen, cómo verificar la firma, cuándo se reintenta y cómo ver cada entrega.',
      blocks: [
        { t: 'p', text: 'Un webhook es una dirección `https://` tuya a la que StockAI hace un `POST` cada vez que ocurre un evento al que te suscribiste. Se crean por API o en [Automatización](app:/automatizacion), pestaña «Avisos automáticos». Crear, rotar, probar y reactivar necesitan un plan con API; leer y borrar siempre se puede.' },
        { t: 'h2', id: 'create', text: 'Crear un webhook' },
        { t: 'code', text: WEBHOOK_CREATE },
        { t: 'ul', items: [
          '`url` debe empezar con `https://`. No se aceptan direcciones privadas, locales ni de metadatos de nube, y StockAI no sigue redirecciones.',
          '`events`: al menos uno de la lista de abajo.',
          '`warehouse_ids` (opcional): limita el webhook a algunas bodegas. Sin él, hereda el alcance de quien lo crea.',
          '**`secret` se muestra solo en esta respuesta.** Guárdalo: con él verificas cada entrega.',
        ] },
        { t: 'p', text: 'En la pantalla: «Agregar webhook», escribe la «URL del endpoint (https://)», marca los «Eventos a suscribir» y guarda. Aparece «Clave de firma del webhook», que también se muestra una sola vez.' },
        { t: 'h2', id: 'events', text: 'Los eventos' },
        { t: 'table', head: ['Evento', 'Cuándo', 'Campos de `data`'], rows: [
          ['`job.completed`', 'Un entrenamiento terminó bien.', '`job_id`, `session_id`'],
          ['`job.failed`', 'Un entrenamiento falló.', '`job_id`, `session_id`, `error`'],
          ['`purchase_order.approved`', 'Se aprobó una orden.', '`po_log_id`, `po_number`, `warehouse`, `warehouse_id`, `sku_count`, `total_units`, `total_value`, `approved_amount`, `decided_by`'],
          ['`purchase_order.rejected`', 'Se rechazó una orden.', 'Los de la orden + `decided_by`'],
          ['`purchase_order.sent`', 'Se envió una orden.', 'Los de la orden + `sent_at`'],
          ['`purchase_order.cancelled`', 'Se canceló una orden.', 'Los de la orden + `cancelled_at`, `cancelled_by`'],
          ['`stockout.imminent`', 'Un SKU entra en riesgo de quiebre (una vez al entrar, no cada día).', '`sku`, `warehouse`, `warehouse_id`, `signal`, `current_stock`, `coverage_days`, `reorder_point`, `detected_on`'],
          ['`commitment.at_risk`', 'Un pedido comprometido de un cliente está en riesgo.', '`commitment_id`, `sku`, `warehouse`, `warehouse_id`, `customer`, `delivery_date`, `quantity`, `shortfall`, `latest_safe_order_date`, `order_date_passed`'],
          ['`commitment.fulfilled`', 'Un pedido comprometido se cumplió.', '`commitment_id`, `sku`, `warehouse`, `warehouse_id`, `customer`, `delivery_date`, `quantity`, `fulfilled_at`'],
          ['`inventory_sync.run_finished`', 'Terminó una corrida de sincronización.', '`profile_id`, `profile_name`, `run_id`, `status`, `created`, `updated`, `unchanged`, `rejected`'],
          ['`inventory_sync.blocked`', 'Una sincronización se detuvo y necesita a alguien.', '`profile_id`, `profile_name`, `run_id`, `health`, `reason_code`'],
          ['`inventory_sync.recovered`', 'Una sincronización que fallaba volvió a funcionar.', 'Los mismos que `blocked`'],
        ] },
        { t: 'p', text: '`GET /webhooks/events` devuelve esta lista con los campos exactos. Un campo sin valor viene como `null`, nunca falta. `data` no trae correos, teléfonos ni texto libre que alguien escribió.' },
        { t: 'note', tone: 'info', title: 'Webhooks limitados a bodegas', text: 'Un webhook limitado a bodegas recibe solo los eventos de esas bodegas y nunca uno que no nombre bodega (una cifra de toda la empresa). Los eventos de entrenamiento y de sincronización no son de una bodega y le llegan igual.' },
        { t: 'h2', id: 'delivery', text: 'Lo que llega a tu servidor' },
        { t: 'code', text: WEBHOOK_ENVELOPE },
        { t: 'dl', items: [
          ['`id`', 'El id del evento. Es el mismo en todos los reintentos: **deduplica por él**, porque una entrega puede llegar más de una vez.'],
          ['`X-StockAI-Delivery`', 'El id de la entrega. Úsalo para tus logs.'],
          ['`X-StockAI-Event`', 'El tipo de evento, igual a `type`.'],
          ['`X-StockAI-Signature`', '`t=<segundos Unix>,v1=<firma>`. Ver abajo.'],
        ] },
        { t: 'h2', id: 'verify', text: 'Verificar la firma' },
        { t: 'steps', items: [
          'Lee el cuerpo **crudo**, en bytes, antes de interpretar el JSON. Si lo vuelves a serializar, la firma no coincide.',
          'Separa `t` y `v1` de la cabecera `X-StockAI-Signature`.',
          'Rechaza la entrega si `t` se aleja más de 300 segundos de tu reloj (protege contra repeticiones).',
          'Calcula HMAC-SHA256 con tu `secret` sobre `t` + `.` + el cuerpo crudo, en hexadecimal.',
          'Compara con `v1` en tiempo constante (`hmac.compare_digest`, `crypto.timingSafeEqual`).',
          'Responde `2xx` rápido y haz el trabajo después. Deduplica por `id`.',
        ] },
        { t: 'code', text: VERIFY_PY },
        { t: 'code', text: VERIFY_NODE },
        { t: 'note', tone: 'info', text: 'También se mandan las cabeceras de la primera versión, `X-Signature: sha256=<HMAC del cuerpo>` y `X-Event`, para que los receptores viejos sigan funcionando. Para uno nuevo usa `X-StockAI-Signature`, que incluye la marca de tiempo.' },
        { t: 'h2', id: 'retries', text: 'Reintentos y desactivación' },
        { t: 'table', head: ['Intento', 'Cuándo'], rows: [
          ['1', 'En cuanto ocurre el evento'],
          ['2', '1 minuto después'],
          ['3', '5 minutos después'],
          ['4', '15 minutos después'],
          ['5 (último)', '40 minutos después'],
        ] },
        { t: 'ul', items: [
          'Se reintenta ante un error de red, un tiempo de espera agotado (10 s), un `5xx`, un `408` o un `429`.',
          'Cualquier otro código (un `4xx`, una redirección `3xx`) falla en el acto, sin reintentos: no va a cambiar esperando.',
          'Agotados los intentos, la entrega queda `failed` en el log. Si tu servidor está caído más de una hora, ese evento se pierde: para lo que no se puede perder, consulta también la API.',
          'Un webhook que falla todas sus entregas en **3 días distintos** se apaga solo y la cuenta recibe un aviso. Reactívalo con «Reactivar» o `POST /webhooks/{id}/enable`; los eventos de mientras estuvo apagado no se reenvían.',
        ] },
        { t: 'h2', id: 'operate', text: 'Probar, revisar y rotar' },
        { t: 'code', text: WEBHOOK_OPS },
        { t: 'dl', items: [
          ['«Enviar prueba»', 'Manda un evento `webhook.test`, firmado igual que los reales.'],
          ['«Entregas»', 'El log, lo más nuevo primero: estado (`pending`, `delivered`, `failed`, `abandoned`), intentos, último código, último error y próximo intento. Filtrable por `status`, hasta 200 por página.'],
          ['«Rotar clave»', 'Emite una clave nueva y la vieja deja de verificar **en el acto**: actualiza tu receptor enseguida.'],
          ['«Reactivar»', 'Enciende un webhook que se apagó por fallar.'],
        ] },
        { t: 'p', text: 'En el ejemplo, la prueba fue a una dirección que no acepta `POST`: respondió `405`, que no se reintenta, y la entrega quedó `failed` al primer intento.' },
        { t: 'p', text: 'Para conectar webhooks a Slack, Google Sheets o Jira sin programar, mira [Automatizaciones sin código](/docs/api-paso-a-paso/automatizaciones-sin-codigo).' },
      ],
    },

    'api-paso-a-paso/mcp': {
      title: 'El servidor MCP',
      nav: 'MCP',
      description:
        'Conecta Claude, ChatGPT u otro asistente de IA a StockAI con el Model Context Protocol: desde claude.ai o ChatGPT iniciando sesión, desde Claude Code, Cursor o VS Code con una llave, o por stdio.',
      blocks: [
        { t: 'p', text: 'MCP es el protocolo con el que un asistente de IA usa herramientas externas. StockAI tiene un servidor MCP en `/api/v1/mcp`: por ahí el asistente hace lo mismo que la API, conversando contigo. Te dice qué comprar hoy, arma y aprueba órdenes, revisa la precisión o lanza un reentrenamiento. Tiene los mismos topes que la API: 120 llamadas por minuto y el tope diario de tu plan. Necesita un plan con MCP (Completo, Corporativo o prueba); si no, `403 plan_feature_locked`.' },
        { t: 'note', tone: 'info', text: 'El MCP está en los mismos planes que la API, cuentas de prueba incluidas, y nunca en el gratuito.' },
        { t: 'h2', id: 'tools', text: 'Las herramientas' },
        { t: 'p', text: 'El servidor ofrece herramientas para el trabajo de cada día (planificación, inventario, órdenes de compra, proveedores, pronósticos, entrenamiento) y tres genéricas, `search_operations`, `describe_operation` y `call_operation`, que alcanzan cualquier operación de la API. La lista completa, con los argumentos de cada herramienta y un ejemplo de llamada, está en [la documentación para desarrolladores](/desarrolladores#mcp-herramientas), generada desde el propio servidor.' },
        { t: 'ul', items: [
          '`get_inventory_status` tiene tope: trae lo más urgente primero, marca `truncated` y dice cuántos coinciden en total; el resumen cuenta **todos**. Filtra por señal o proveedor en vez de subir `limit`.',
          'Un filtro que no encuentra nada dice qué clase de vacío es (`empty_reason`); una señal desconocida se rechaza nombrando las válidas.',
          'Una negativa llega como un error de la herramienta que el asistente puede leer, con su `error_code`, no como un fallo de transporte.',
        ] },
        { t: 'p', text: 'Las herramientas le advierten al asistente que `SIN_DATOS` significa «no sabemos», no «está bien», y que un valor marcado como supuesto de StockAI no es un dato tuyo. Así el asistente no te presenta como tranquilo algo que nadie midió.' },
        { t: 'note', tone: 'warn', title: 'Los cambios los apruebas tú', text: 'Con acceso de lectura el asistente solo consulta. Para crear o cambiar algo (armar una orden, recibir mercadería, lanzar un reentrenamiento) necesita acceso de escritura: una llave «Leer y escribir», o un inicio de sesión que lo haya concedido. Una acción que no se deshace se rechaza si la llamada no trae `confirm: true`, y el asistente te pregunta antes de enviarla. Cada cambio queda en el registro de actividad.' },
        { t: 'h2', id: 'endpoint', text: 'Dónde está y cómo se entra' },
        { t: 'ul', items: [
          'La dirección es `/api/v1/mcp` en el dominio de tu instalación; la pantalla [API](app:/api) la muestra completa en «Conecta tu asistente (MCP)».',
          'Se entra iniciando sesión con tu cuenta de StockAI (OAuth), en los clientes que lo permiten, o con una llave de API normal en la cabecera `Authorization: Bearer sk_live_...`.',
          'Comparte el mismo límite que la API: 120 llamadas por minuto por llave.',
          'Las preguntas se mandan con `POST`. Un `GET` a la misma dirección responde `405`: el servidor no abre un canal de eventos, porque todo cabe en la respuesta de cada pregunta.',
        ] },
        { t: 'h2', id: 'connect-url', text: 'Conectar un cliente que acepta una URL' },
        { t: 'code', text: MCP_REMOTE },
        { t: 'ul', items: [
          'En claude.ai: Customize → Connectors → «Add custom connector», pega la URL e inicia sesión en StockAI. En Claude Desktop aparece solo, porque los conectores van con tu cuenta de Claude.',
          'En ChatGPT: agrega un servidor MCP propio con la URL y OAuth como autenticación (según el plan, primero se activa el modo desarrollador).',
          'En Claude Code: `claude mcp add --transport http stockai https://app.stockai.es/api/v1/mcp` y luego `/mcp` para iniciar sesión.',
          'La guía de cada cliente, Cursor y VS Code incluidos, está en [la documentación para desarrolladores](/desarrolladores#mcp-conectar).',
        ] },
        { t: 'p', text: 'El servidor no guarda estado: no hay sesión que abrir ni conexión que mantener. Habla el transporte Streamable HTTP; las peticiones van por `POST` y un `GET` responde `405` (no hay nada que transmitir). Acepta las revisiones del protocolo `2024-11-05`, `2025-03-26`, `2025-06-18` y `2025-11-25`.' },
        { t: 'h2', id: 'connect-desktop', text: 'Conectar Claude Desktop (u otro cliente por stdio)' },
        { t: 'steps', items: [
          'Crea una llave en [Automatización](app:/automatizacion) → «API Keys» con un nombre como «claude-desktop»: «Solo leer» para que el asistente solo consulte, «Leer y escribir» para que pueda hacer cambios.',
          'Copia el archivo `mcp_server/stockai_mcp.py` del código fuente de StockAI a tu computadora. Es un solo archivo de Python sin dependencias: no hace falta `pip install`.',
          'Abre la configuración de tu cliente (en Claude Desktop, el archivo `claude_desktop_config.json`) y agrega el bloque de abajo con la ruta absoluta del archivo.',
          'En `STOCKAI_URL` pon la raíz de tu instalación, **sin** barra final y **sin** `/api/v1`: el script agrega la ruta.',
          'Reinicia el cliente y pregúntale «¿qué compro hoy?».',
        ] },
        { t: 'code', text: MCP_DESKTOP },
        { t: 'p', text: 'El script es solo un conducto: reenvía cada mensaje a `/api/v1/mcp` y devuelve la respuesta. Si la llave está mal o la instalación no responde, el cliente recibe un mensaje legible en lugar de quedarse colgado.' },
        { t: 'h2', id: 'by-hand', text: 'Probarlo a mano' },
        { t: 'code', text: MCP_CURL },
        { t: 'note', tone: 'warn', text: 'Un asistente conectado a StockAI lee tu stock, tus costos y tus proveedores, y el proveedor de ese asistente los recibe. Trata la llave o la conexión como cualquier credencial y revócala cuando deje de usarse.' },
      ],
    },

    'api-paso-a-paso/clientes-sdk': {
      title: 'Clientes para Python y TypeScript',
      nav: 'Clientes (SDK)',
      description:
        'Dos clientes de un solo archivo, sin dependencias, generados desde la propia API: cómo instalarlos, crear el cliente, llamar y manejar los errores.',
      blocks: [
        { t: 'p', text: 'Los clientes están en el código fuente de StockAI: `sdk/python/stockai_client.py` y `sdk/typescript/stockai-client.ts`. Se generan desde la descripción de la API, con un método por endpoint, y una prueba falla si se desfasan de ella.' },
        { t: 'h2', id: 'install', text: 'Instalar' },
        { t: 'dl', items: [
          ['Python', 'Copia `stockai_client.py` junto a tu código. Solo usa la biblioteca estándar: no hay paquete que instalar.'],
          ['TypeScript / JavaScript', 'Copia `stockai-client.ts` a tu proyecto. Usa `fetch`, así que funciona en Node 18+, Deno, Bun y navegadores.'],
        ] },
        { t: 'h2', id: 'python', text: 'Python' },
        { t: 'code', text: SDK_PY },
        { t: 'h2', id: 'typescript', text: 'TypeScript' },
        { t: 'code', text: SDK_TS },
        { t: 'h2', id: 'conventions', text: 'Cómo se llaman los métodos' },
        { t: 'ul', items: [
          'El nombre es el método HTTP más la ruta: `GET /inventory/status` → `get_inventory_status`; `POST /purchase-orders/{po_log_id}/erp-reference` → `post_purchase_orders_po_log_id_erp_reference`. Es el mismo id que la referencia de [/desarrolladores](/desarrolladores).',
          'Los parámetros de ruta van primero, posicionales; los de consulta, con nombre (Python) o en un objeto (TypeScript).',
          'Cada llamada devuelve el sobre completo tal como lo mandó la API (`success`, `data`, `meta`); una descarga de archivo devuelve los bytes.',
          'El constructor rechaza una llave que no empiece con `sk_`. La URL por defecto es `https://app.stockai.es`; si tu instalación es propia, pásala como segundo argumento.',
        ] },
        { t: 'h2', id: 'errors', text: 'Errores' },
        { t: 'p', text: 'Una llamada rechazada lanza `StockAIError` con el código HTTP (`status`), el `error_code`, los `error_params` y, cuando la API lo mandó, `retry_after` (Python) / `retryAfter` (TypeScript) en segundos. Los clientes **no** reintentan solos: aplica tú las reglas de [Límites y errores](/docs/api-paso-a-paso/limites-y-errores).' },
        { t: 'h2', id: 'raw', text: 'Cuando un método no alcanza' },
        { t: 'p', text: 'Los dos clientes tienen un `request(method, path, ...)` genérico. Úsalo para las rutas que leen el cuerpo crudo, como enviar filas a un perfil de sincronización o aplicar un documento de perfil: los métodos generados `post_inventory_sync_profiles_profile_id_ingest` y `post_inventory_sync_profiles_apply` no aceptan cuerpo.' },
        { t: 'code', text: SDK_RAW },
      ],
    },

    'api-paso-a-paso/automatizaciones-sin-codigo': {
      title: 'Automatizaciones sin código (n8n, Make, Zapier)',
      nav: 'Sin código',
      description:
        'Las plantillas de n8n que vienen con StockAI, cómo importarlas y qué hace cada una, y cómo armar los mismos flujos en Make o Zapier.',
      blocks: [
        { t: 'p', text: 'Con los [webhooks](/docs/api-paso-a-paso/webhooks) y la API puedes conectar StockAI a Slack, Google Sheets, Jira o Google Drive sin escribir un programa. StockAI trae tres plantillas para **n8n**, en la carpeta `integrations/n8n/` del código fuente.' },
        { t: 'h2', id: 'templates', text: 'Las plantillas' },
        { t: 'table', head: ['Archivo', 'Qué hace', 'Necesita'], rows: [
          ['`order-approved-to-slack-and-sheets.json`', 'Cuando se aprueba una orden (`purchase_order.approved`), manda un mensaje a un canal de Slack y agrega una fila a una hoja de Google Sheets con orden, bodega, SKUs, unidades, valor, monto aprobado, quién aprobó, id del evento y fecha.', 'Un webhook de StockAI, Slack y Google Sheets.'],
          ['`stockout-imminent-to-jira.json`', 'Cuando un SKU entra en riesgo de quiebre (`stockout.imminent`), crea una incidencia en Jira: «Stockout risk: SKU en bodega (N days of cover)».', 'Un webhook de StockAI y Jira.'],
          ['`drive-file-to-dataset.json`', 'Cuando cae un archivo nuevo en una carpeta de Google Drive, lo descarga y reemplaza el archivo de una fuente de ventas de StockAI (`POST /api/v1/data-sources/{id}/file`). Si StockAI lo rechaza, avisa por Slack.', 'Una llave de escritura, Google Drive y Slack.'],
        ] },
        { t: 'note', tone: 'warn', text: 'Las plantillas están validadas por pruebas automáticas (estructura, que solo usen endpoints y campos reales, sin secretos, y el paso de firma ejecutado contra firmas reales), pero sus autores no las han importado en un n8n en vivo. Después de importar, revisa cada nodo.' },
        { t: 'h2', id: 'webhook-templates', text: 'Importar una plantilla de webhook' },
        { t: 'steps', items: [
          'En n8n, crea un flujo nuevo e impórtale el archivo JSON (menú del flujo → importar desde archivo).',
          'Abre el primer nodo, «StockAI webhook», y copia su URL de **producción**.',
          'En StockAI, abre [Automatización](app:/automatizacion) → «Avisos automáticos», pulsa «Agregar webhook», pega esa URL y marca **solo** el evento de la plantilla (`purchase_order.approved` o `stockout.imminent`). Guarda.',
          'Copia la «Clave de firma del webhook» (se muestra una sola vez).',
          'En n8n, guarda esa clave en la variable de entorno `STOCKAI_WEBHOOK_SECRET` y permite el módulo crypto con `NODE_FUNCTION_ALLOW_BUILTIN=crypto`.',
          'Elige tus credenciales y completa los campos vacíos: el canal de Slack y la hoja, o el proyecto y el tipo de incidencia de Jira.',
          'Activa el flujo y, en StockAI, pulsa «Enviar prueba» en el webhook. Revisa «Entregas» para ver que llegó.',
        ] },
        { t: 'note', tone: 'info', title: 'No quites el nodo «Verify signature»', text: 'Es el segundo nodo de cada plantilla de webhook: verifica la firma y la antigüedad de cada entrega y descarta las repetidas. Sin él, cualquiera que conozca la URL podría disparar tu flujo.' },
        { t: 'h2', id: 'drive-template', text: 'Importar la plantilla de Google Drive' },
        { t: 'steps', items: [
          'Busca el id de tu fuente de ventas con `GET /data-sources` o en [Mis ventas](app:/archivos).',
          'Importa `drive-file-to-dataset.json` en n8n.',
          'En el nodo «Replace the dataset», cambia `REPLACE_WITH_DATA_SOURCE_ID` por ese id. Si tu StockAI no es `app.stockai.es`, cambia también el dominio.',
          'Crea en n8n una credencial «Header Auth» con nombre `Authorization` y valor `Bearer sk_live_...` (una llave **de escritura**) y asígnala a ese nodo.',
          'Elige la carpeta de Drive en el primer nodo y el canal de Slack en «Say it failed».',
          'Activa el flujo y deja un archivo en la carpeta. La fuente conserva su mapeo de columnas, y si la sesión tiene una tarea programada, StockAI reentrena solo.',
        ] },
        { t: 'h2', id: 'make-zapier', text: 'Make y Zapier' },
        { t: 'p', text: 'Make y Zapier no importan un archivo nuestro, así que el mismo flujo se arma con sus módulos genéricos:' },
        { t: 'dl', items: [
          ['Recibir un evento de StockAI', 'Make: «Custom webhook». Zapier: «Catch Hook». Pega su URL al crear el webhook en StockAI.'],
          ['Verificar la firma', 'Necesita código. En Zapier, un paso «Code by Zapier» con la receta de abajo; en Make, un módulo que calcule HMAC-SHA256.'],
          ['Llamar a StockAI', 'Make: «HTTP > Make a request». Zapier: «Webhooks by Zapier > Custom Request». URL `https://app.stockai.es/api/v1/<ruta>`, cabecera `Authorization: Bearer <llave>` (de escritura para POST/PATCH/DELETE). Un archivo va como `multipart/form-data` con el campo `file`.'],
        ] },
        { t: 'code', text: ZAPIER_VERIFY },
        { t: 'p', text: 'Ojo: el paso de código tiene que recibir el cuerpo **crudo** de la entrega, tal como llegó. Si la herramienta ya lo interpretó como JSON y lo vuelve a armar, la firma no coincide.' },
        { t: 'note', tone: 'info', text: 'No hay una app de StockAI en los catálogos de Make o Zapier: necesita la revisión de cada proveedor. Se construirá cuando un cliente la pida.' },
      ],
    },
  },

  en: {
    'api-paso-a-paso/empezar': {
      title: 'Getting started with the API',
      nav: 'Getting started',
      description:
        'What the StockAI API is, which plans include it, the base URL, and how to make your first call end to end.',
      blocks: [
        { t: 'p', text: 'The StockAI API lets your ERP, your point of sale or a script of your own do what a person does in the app: upload sales, update stock, train, read the stock signal, log and receive purchase orders, and take approved orders out to your ERP. This section is the step-by-step guide; the full reference for every endpoint, generated from the code, is in [the developer documentation](/desarrolladores).' },
        { t: 'h2', id: 'what-you-can-do', text: 'What you can do with the API' },
        { t: 'dl', items: [
          ['Catalogue and inventory', 'Read and write stock per SKU and warehouse, suppliers, warehouses, physical counts and transfers. See [Catalogue and inventory](/docs/api-paso-a-paso/catalogo-e-inventario).'],
          ['Forecasts and sessions', 'Replace the sales file, train, check training status, and read forecasts, accuracy and results. See [Forecasts and sessions](/docs/api-paso-a-paso/pronosticos-y-sesiones).'],
          ['Orders and suppliers', 'Log orders, receive them, and take approved ones out to your ERP with a cursor. See [Orders and suppliers](/docs/api-paso-a-paso/pedidos-y-proveedores).'],
          ['Sync', 'Push stock from your system in idempotent batches and watch that it stays current. See [Sync and files](/docs/api-paso-a-paso/sincronizacion-y-archivos).'],
          ['Webhooks', 'Have StockAI notify your system when an order is approved or a product is about to run out. See [Webhooks](/docs/api-paso-a-paso/webhooks).'],
          ['MCP', 'Connect Claude, ChatGPT or another AI assistant, which does what the API does in conversation with you. See [MCP](/docs/api-paso-a-paso/mcp).'],
        ] },
        { t: 'h2', id: 'who', text: 'Who can use it' },
        { t: 'p', text: 'The API and the MCP server are paid features. Your account\'s plan decides whether it has them:' },
        { t: 'table', head: ['Plan', 'API and MCP', 'Keys', 'Calls per day per key'], rows: [
          ['Free', 'No', '0', '0'],
          ['Pro (`pro`)', 'Yes', '3', '2,000'],
          ['Max (`max`)', 'Yes', '10', '20,000'],
          ['Corporate', 'Yes', 'Unlimited', 'Unlimited'],
          ['24-hour trial and sandbox (`demo`)', 'Yes', '1', '200'],
        ] },
        { t: 'p', text: 'On every plan with the API, each key also has a ceiling of **120 calls per minute**. If your account does not include the API, creating a key, or using one that already existed, is refused with `403` and `error_code: "plan_feature_locked"`. Within the account, analysts and administrators can create keys; a read-only user cannot.' },
        { t: 'code', text: ENTITLEMENTS_CALL },
        { t: 'p', text: '`GET /entitlements` tells you, with the same key, which plan your account is on, its ceilings and how many keys it uses: useful for your integration to warn before it hits a limit.' },
        { t: 'h2', id: 'base-url', text: 'The base URL and the response format' },
        { t: 'code', text: BASE },
        { t: 'p', text: 'If StockAI runs on your company\'s own server, replace `app.stockai.es` with its domain; everything else is the same. Every route in this guide hangs off `/api/v1`.' },
        { t: 'p', text: 'Every successful response is wrapped the same way. What you want is always inside `data`:' },
        { t: 'code', text: ENVELOPE_OK },
        { t: 'p', text: 'An error response has no `data`: it carries `detail` (English text for people) and almost always `error_code` and `error_params`. Your code must decide on `error_code`, never on the text. Details in [Limits and errors](/docs/api-paso-a-paso/limites-y-errores).' },
        { t: 'h2', id: 'first-call', text: 'Your first call, step by step' },
        { t: 'steps', items: [
          'Sign in to StockAI as an analyst or administrator and open [Automation](app:/automatizacion), "API Keys" tab.',
          'Press "Generate key", type a name that says which system will use it (for example "Nightly ERP"), choose "Read only" and press "Create".',
          'Copy the key with "Copy". It starts with `sk_live_` and **is never shown again**. Store it in your system\'s secret manager, never in code.',
          'From a terminal, call `GET /planning` with the key in the `Authorization` header:',
        ] },
        { t: 'code', text: FIRST_CALL },
        { t: 'p', text: 'The response tells you at what detail (`period`: day, week or month) and over how many periods (`horizon`) everything else is computed, and above all `active_session_id`: the run the app computes today\'s stock signal from.' },
        { t: 'code', text: FIRST_CALL_RESPONSE },
        { t: 'note', tone: 'info', title: 'Ask for the active session every time', text: '`active_session_id` changes whenever a new run trains. Do not store it in your configuration: ask for it at the start of every run. If it is `null`, the account has no trained run yet and the stock signal has nothing to come from.' },
        { t: 'steps', items: [
          'With that id you can read the stock signal: `GET /inventory/status?session_id=...` (the parameter is optional; without it the active session is used).',
          'When the system needs to write (upload sales, log orders), create a second, "Read and write" key. See [Keys and authentication](/docs/api-paso-a-paso/claves-y-autenticacion).',
          'Before touching real data, test against a [sandbox](/docs/api-paso-a-paso/sandbox-y-versiones).',
        ] },
        { t: 'h2', id: 'try-in-app', text: 'Trying it without writing code' },
        { t: 'p', text: 'The app\'s [API](app:/api) screen shows your installation\'s base URL, has a field to paste your key and a "Run" button on each call that really runs it against your account. It is the way to see the real shape of a response before writing anything.' },
      ],
    },

    'api-paso-a-paso/claves-y-autenticacion': {
      title: 'Keys and authentication',
      nav: 'Keys',
      description:
        'How to create, store, rotate and revoke `sk_live_` keys, the difference between read and write, and the headers every call authenticates with.',
      blocks: [
        { t: 'p', text: 'An API key is the credential of a **system**, not of a person. It does not belong to whoever created it: it keeps working if that person leaves the company and gains no permissions if they are promoted. Everything it writes is recorded under the key\'s name (`api_key:<id>`), not its creator\'s.' },
        { t: 'h2', id: 'create', text: 'Creating a key in the app' },
        { t: 'steps', items: [
          'Open [Automation](app:/automatizacion) and go to the "API Keys" tab. You need to be an analyst or administrator.',
          'Press "Generate key". An inline form appears.',
          'In "Key name (e.g. \'ERP integration\')" type the name of the system that will use it. It is what you will see in the list and in the usage report.',
          'Choose the access: "Read only" or "Read and write". It defaults to "Read only": if your integration uploads files or logs orders, change it deliberately.',
          'Press "Create". "Key generated — copy it now. It will not be shown again." appears at the top with the full key and a "Copy" button.',
          'Press "Copy", paste it into your system\'s secret manager and close the notice with the ✕.',
        ] },
        { t: 'note', tone: 'warn', title: 'Shown once', text: 'StockAI keeps only a fingerprint (SHA-256) of the key and its last 4 characters. Nobody, not even support, can show it to you again. If you lose it, create another and revoke the old one.' },
        { t: 'h3', id: 'list', text: 'The key list' },
        { t: 'dl', items: [
          ['Name', 'The name you gave it when creating it.'],
          ['Access', '"Read" or "Read and write".'],
          ['Created', 'The creation date.'],
          ['Last used', 'The day of its last call, or "Never". Updated at most once a minute: it tells you whether a key is still in use before you revoke it.'],
          ['Revoke', 'Deletes the key. It asks for confirmation: "Revoke this API key? Any apps using it will stop working."'],
        ] },
        { t: 'p', text: 'With none yet, the tab says "No API keys yet.". Below the list is the "Developer sandbox" card: see [Sandbox and versions](/docs/api-paso-a-paso/sandbox-y-versiones).' },
        { t: 'h2', id: 'scopes', text: 'Read or write' },
        { t: 'table', head: ['Access in the app', '`scope`', 'Acts as', 'Can'], rows: [
          ['Read only', '`read`', 'Read-only user (`viewer`)', 'Everything that only reads: stock signal, stock, forecasts, orders, the feed for your ERP, sync health, and the MCP tools that read.'],
          ['Read and write', '`write`', 'Analyst (`analyst`)', 'Also: upload files, train, edit stock and suppliers, log and receive orders, push stock, create webhooks, and the MCP tools that write.'],
        ] },
        { t: 'p', text: 'No key can be an administrator. A read key that tries to write gets `403` with `error_code: "api_key_scope_insufficient"` and `error_params: {"required_scope": "write", "key_scope": "read"}`. Use the weakest key that does the job: a read key for a BI dashboard or an assistant, a write key only for the process that really writes.' },
        { t: 'note', tone: 'info', title: 'Keys limited to warehouses', text: 'If whoever creates the key has access to only some warehouses, the key is born limited to those same warehouses: it never reaches further than its creator.' },
        { t: 'h2', id: 'headers', text: 'How the key is sent' },
        { t: 'p', text: 'It goes in the `Authorization` header with the `Bearer` prefix. For BI tools that cannot set that header, `X-API-Key` is accepted too. If you send both, `Authorization` wins. **Never** put the key in the URL: proxies and browser history keep URLs.' },
        { t: 'code', text: HEADERS },
        { t: 'h2', id: 'what-a-key-cannot-do', text: 'What a key never reaches' },
        { t: 'p', text: 'A key reaches almost everything the app does. Some routes belong to a person and not to a system, and answer `403 api_key_route_not_exposed` (the reason is in `error_params.reason`):' },
        { t: 'ul', items: [
          'Signing in, users, roles and managing keys themselves (a key cannot create, list or revoke keys).',
          'Personal preferences, team messages and conversations with the assistant.',
          'Exporting or deleting the account, installation configuration and the AI provider.',
          'Decisions that carry a person\'s name: approving orders, cancelling them or marking them paid, customer commitments, contracts, budgets, forecast adjustments and consensus.',
          'Configuring file drop (SFTP/S3) and creating a sandbox: an administrator does it on the screen.',
        ] },
        { t: 'code', text: ERR_NOT_EXPOSED },
        { t: 'h2', id: 'rotate', text: 'Rotating a key without downtime' },
        { t: 'steps', items: [
          'Create a new key with the same access and a name that tells it apart (for example "Nightly ERP 2026-10").',
          'Change it in your system\'s secret manager and deploy.',
          'Wait until the old key\'s "Last used" stops moving and the new one shows today\'s date.',
          'Revoke the old one with "Revoke".',
        ] },
        { t: 'p', text: 'Mind your plan\'s key ceiling (3 on Pro, 10 on Max): rotating needs a free slot for a few minutes.' },
        { t: 'h2', id: 'revoke', text: 'Revoking' },
        { t: 'p', text: 'Revoking is immediate and irreversible: the next call with that key gets `401 api_key_invalid`, exactly like a key that never existed (on purpose: whether it existed is not disclosed). The calls it made before still count in the month\'s usage.' },
        { t: 'code', text: ERR_INVALID },
        { t: 'h2', id: 'audit', text: 'What is recorded' },
        { t: 'ul', items: [
          'Every write by a key is recorded in the account log with the key\'s name, the route and the outcome.',
          'What is refused at the door (`401`, scope or permission `403`, `429`) leaves no record and does not count as usage: if you write with a read key, you will see it on your side, not in the log.',
          'Every new key raises the "an API key was created" event, visible to administrators.',
        ] },
      ],
    },

    'api-paso-a-paso/limites-y-errores': {
      title: 'Limits, errors and retries',
      nav: 'Limits and errors',
      description:
        'Each plan\'s per-minute and per-day ceilings, how usage is metered, the shape of errors, what to retry, and how to avoid duplicates with idempotency keys.',
      blocks: [
        { t: 'h2', id: 'limits', text: 'The ceilings' },
        { t: 'table', head: ['Plan', 'Per minute per key', 'Per day per key', 'Keys'], rows: [
          ['Free', '—', '0 (no API)', '0'],
          ['Pro', '120', '2,000', '3'],
          ['Max', '120', '20,000', '10'],
          ['Corporate', '120', 'No ceiling', 'No ceiling'],
          ['Trial and sandbox', '120', '200', '1'],
        ] },
        { t: 'ul', items: [
          'Ceilings are **per key**: two integrations with different keys never get in each other\'s way.',
          'The per-minute window is the last 60 seconds; the daily one, the last 24 hours.',
          'Past a ceiling you get `429` with `error_code: "rate_limited"` and the header `Retry-After: 60`. Wait that many seconds before retrying.',
          'The 120 per minute fit an integration\'s real work (a nightly push and polling its status). If you brush against them there is almost always a loop: filter on the server (`?signal=PEDIR_YA`) instead of fetching everything and discarding.',
        ] },
        { t: 'h2', id: 'metering', text: 'How usage is metered' },
        { t: 'p', text: 'Every call that passes all checks adds one to that key\'s day (UTC). Refused calls — invalid key, route not exposed, read key writing, plan without the API, ceiling reached — do not count. An administrator sees the month\'s usage by day and by key on the [API](app:/api) screen; revoked keys still appear with what they used.' },
        { t: 'h2', id: 'errors', text: 'The shape of an error' },
        { t: 'p', text: 'Errors carry no `data`. They carry `detail` (English text for people, whose wording can change) and a stable `error_code` with its `error_params`. Always decide on `error_code` or the HTTP status.' },
        { t: 'code', text: ERR_VALIDATION },
        { t: 'p', text: 'In validation errors (`422 validation_error`), `detail` is a list: each item says in `loc` which field failed and in `msg` why.' },
        { t: 'table', head: ['HTTP', '`error_code`', 'What happened', 'What to do'], rows: [
          ['401', '`unauthenticated`', 'No credential was sent.', 'Add `Authorization: Bearer sk_live_...`.'],
          ['401', '`api_key_invalid`', 'Unknown, revoked or expired key.', 'Do not retry: change the key.'],
          ['403', '`plan_feature_locked`', 'The account\'s plan does not include the API (or MCP).', 'Do not retry: it needs another plan.'],
          ['403', '`api_key_route_not_exposed`', 'That route cannot be used with a key.', 'Do it in the app.'],
          ['403', '`api_key_scope_insufficient`', 'Read key on a route that writes.', 'Use a write key.'],
          ['404', '`not_found`', 'No such route, or a resource that does not exist in your account.', 'Check the route and the id.'],
          ['405', '`method_not_allowed`', 'Wrong method for that route.', 'Check GET/POST/PUT/PATCH/DELETE.'],
          ['409', 'e.g. `session_not_trainable`, `po_idempotency_key_reused`', 'The state does not allow the operation, or an idempotency key was reused with other content.', 'Do not retry as is: read `error_params`.'],
          ['422', '`validation_error` or another code', 'The body or parameters are not valid.', 'Fix the request.'],
          ['429', '`rate_limited`', 'Per-minute or per-day ceiling.', 'Wait `Retry-After` seconds.'],
          ['500', '`internal_error`', 'Unexpected server failure.', 'Retry with growing waits.'],
          ['503', '`server_busy`', 'The server is saturated.', 'Retry with growing waits.'],
        ] },
        { t: 'h2', id: 'retries', text: 'What to retry' },
        { t: 'ul', items: [
          '**Yes**: `429` (after `Retry-After`), `500`, `503` and network drops.',
          '**No**: the other `4xx`. They will not change by waiting; retrying them only spends your quota.',
          'A **read** can always be retried.',
          'A **write** is only safe to retry if the route is idempotent (below). If it is not and the connection dropped, check first whether it was applied.',
        ] },
        { t: 'code', text: RETRY_LOOP },
        { t: 'h2', id: 'idempotency', text: 'Idempotency: retrying without duplicating' },
        { t: 'p', text: 'A purchase order logged twice is stock "on its way" twice and a duplicate purchase. So the writes that create something accept a key that makes them safe to repeat:' },
        { t: 'table', head: ['Route', 'How', 'On repeat'], rows: [
          ['`POST /inventory/log-po`', '`Idempotency-Key` header (one UUID per order)', '`200` with `replayed: true` and the original order. Same key with other lines: `409 po_idempotency_key_reused`.'],
          ['`POST /inventory/po`', '`Idempotency-Key` header', 'Same as `log-po`.'],
          ['`POST /inventory-sync/profiles`, `.../refresh`, `.../profiles/{id}/run`, `.../profiles/apply`', '`Idempotency-Key` header (up to 128 characters)', 'Returns the first result; nothing is created or run twice.'],
          ['`POST /inventory-sync/profiles/{id}/ingest`', 'The batch\'s `batch_id` field', '`replayed: true` and the same run. Same `batch_id` with other rows: `409 inventory_sync_batch_id_reused`.'],
          ['`POST /purchase-orders/{id}/erp-reference`', 'Idempotent per (order, reference)', '`changed: false`. Another reference for the same document: `409 erp_reference_conflict`.'],
          ['`POST /inventory/po/import`', 'Each order in the file carries its own key', 'Importing the same file again does not duplicate orders.'],
        ] },
        { t: 'code', text: IDEMPOTENT_PO },
        { t: 'note', tone: 'warn', title: 'Generate the key once per operation', text: 'The idempotency key is generated **before** the first attempt and reused on every retry of that same order. Generate a new one on each attempt and each attempt is a new order.' },
      ],
    },

    'api-paso-a-paso/sandbox-y-versiones': {
      title: 'Sandbox and versions',
      nav: 'Sandbox and versions',
      description:
        'A separate environment with demo data to build your integration without touching your real data, and the versioning policy with its Deprecation and Sunset headers.',
      blocks: [
        { t: 'h2', id: 'sandbox', text: 'The sandbox' },
        { t: 'p', text: 'A sandbox is a throwaway account, separate from yours, with the demo sales history already loaded and a **write** key already issued. You build and test against it with the same URL and the same routes as production; when it works, you swap the key.' },
        { t: 'dl', items: [
          ['Who creates it', 'An account administrator, from the "Developer sandbox" card under [Automation](app:/automatizacion) → "API Keys". An API key cannot create sandboxes.'],
          ['How long it lasts', '7 days. Then it is erased automatically, with its data and its key. It can be erased sooner with "Delete".'],
          ['How many', 'Up to 2 live at once per company (`409 sandbox_limit_reached` if you ask for a third). A trial account cannot create sandboxes.'],
          ['Its limits', 'A trial account\'s: 30 SKUs, 1 key, 120 calls per minute and 200 per day.'],
          ['Isolation', 'The sandbox key cannot reach your real account, and your real keys cannot reach the sandbox: every call is scoped to its key\'s account.'],
          ['No way out', 'The sandbox cannot send email or WhatsApp to anyone.'],
        ] },
        { t: 'steps', items: [
          'As an administrator, open [Automation](app:/automatizacion), "API Keys" tab, and scroll to "Developer sandbox".',
          'Press "Create sandbox". "Sandbox created" appears with two items: "Sandbox API key:" and "Login to see in the app what your calls did:" (an email and a password).',
          'Copy the key: "Shown once: copy it now.".',
          'To see in the app what your calls did, sign in with that login in another private window.',
          'When you are done, press "Delete" on its row and confirm "Delete this sandbox?". Your real data is not touched.',
        ] },
        { t: 'code', text: SANDBOX_FLOW },
        { t: 'note', tone: 'info', text: 'The sandbox has the demo history, not yours. To test with your data, upload it there through the API. If "The demo data could not be loaded; the sandbox is empty." appears when you create it, the account exists and the key works, but you will have to load data yourself.' },
        { t: 'h2', id: 'versioning', text: 'Versioning policy' },
        { t: 'p', text: 'Every route lives under `/api/v1`. Within a version some changes can happen at any time and some never do:' },
        { t: 'dl', items: [
          ['May arrive without notice', 'A new endpoint, a new field in a response, a new optional parameter, a new `error_code` for a new situation. **Write your client to ignore fields it does not know.**'],
          ['Never within `v1`', 'Removing or renaming an endpoint, a field or a parameter; changing a field\'s type or meaning; making an optional field required; changing an existing `error_code`.'],
          ['A breaking change', 'Ships as a new version (`/api/v2`). The previous one keeps working for at least **12 months** after the announcement.'],
          ['Retiring a single endpoint', 'With at least **180 days** of notice. It keeps working until the sunset date.'],
        ] },
        { t: 'h2', id: 'deprecation-headers', text: 'The Deprecation and Sunset headers' },
        { t: 'p', text: 'From the day an endpoint\'s retirement is announced, **every** response from it carries these headers, so your system learns about it from the call itself:' },
        { t: 'code', text: DEPRECATION_HEADERS },
        { t: 'dl', items: [
          ['`Deprecation`', 'When it was announced, as `@` + Unix seconds (RFC 9745).'],
          ['`Sunset`', 'The HTTP date after which the endpoint may disappear (RFC 8594).'],
          ['`Link` with `rel="successor-version"`', 'The route that replaces it, when there is one.'],
          ['`Link` with `rel="deprecation"`', 'This policy\'s page.'],
        ] },
        { t: 'p', text: 'Today **no** endpoint is being retired, so you will not see these headers. Log response headers, or alert when `Sunset` appears, to find out in time the day one arrives.' },
        { t: 'note', tone: 'info', title: 'The webhooks\' version', text: 'Webhook events carry their own `api_version` (today `2026-10-05`) in every delivery\'s envelope. A change that breaks an event\'s shape changes that date. See [Webhooks](/docs/api-paso-a-paso/webhooks).' },
      ],
    },

    'api-paso-a-paso/catalogo-e-inventario': {
      title: 'Catalogue and inventory over the API',
      nav: 'Catalogue and inventory',
      description:
        'The endpoints to read and write stock, suppliers, warehouses, counts and transfers, and to read the stock signal and the day\'s work.',
      blocks: [
        { t: 'p', text: 'All of these routes are under `/inventory`. Reads work with a read key; writes need a write key. If the key is limited to some warehouses, it only sees and touches those.' },
        { t: 'h2', id: 'stock', text: 'Stock per SKU' },
        { t: 'table', head: ['Method and route', 'What it does', 'Key'], rows: [
          ['`GET /inventory/stock/page`', 'Paged stock list. Parameters: `limit`, `offset`, `q` (search), `warehouse`.', 'read'],
          ['`GET /inventory/stock`', 'All stock at once (unpaged).', 'read'],
          ['`GET /inventory/stock/lookup`', 'Looks up stock records.', 'read'],
          ['`GET /inventory/stock/{sku}`', 'One record.', 'read'],
          ['`GET /inventory/stock/{sku}/history`', 'A SKU\'s stock history.', 'read'],
          ['`PUT /inventory/stock/{sku}`', 'Creates or replaces the record. `current_stock` is required.', 'write'],
          ['`PATCH /inventory/stock/{sku}`', 'Changes some fields of a record that already exists. Never creates one.', 'write'],
          ['`DELETE /inventory/stock/{sku}`', 'Deletes the stock record.', 'write'],
          ['`PATCH /inventory/stock/{sku}/product-type`', 'Changes the product type (finished good, component…).', 'write'],
          ['`GET` / `PUT` / `DELETE /inventory/stock/{sku}/suppliers[/{supplier_id}]`', 'The suppliers linked to a SKU.', 'read / write'],
        ] },
        { t: 'code', text: STOCK_PAGE },
        { t: 'code', text: STOCK_PUT },
        { t: 'p', text: 'Fields `PUT`/`PATCH` accept: `display_name`, `current_stock`, `min_stock`, `lead_time_days`, `unit_cost`, `moq`, `supplier`, `notes`, `sale_price`, `category`, `family`, `brand`, `unit_of_measure`, `barcode`, `warehouse`. The response is the full record:' },
        { t: 'code', text: STOCK_RECORD },
        { t: 'p', text: 'The `*_set_by` fields say who set each value (`user`, `file`, `supplier_rule`…). What you write through the API counts as your own data.' },
        { t: 'note', tone: 'warn', title: 'If you sync stock, do not overwrite it', text: 'If a [sync](/docs/api-paso-a-paso/sincronizacion-y-archivos) profile owns the `current_stock` field, that profile\'s next run replaces what you wrote by hand. To keep stock current from your system, use sync instead of one-off `PUT`s.' },
        { t: 'h3', id: 'bulk', text: 'Importing stock from a file' },
        { t: 'code', text: BULK },
        { t: 'p', text: '`/inventory/bulk/preview` touches no row: it tells you which columns it detected (`detected_mapping`), which it did not use and what it would write. If a sync profile owns any of those fields, it warns in `synced_overwrites`. `GET /inventory/template.csv` downloads the template with the recognised headers.' },
        { t: 'h2', id: 'status', text: 'The stock signal and the day\'s work' },
        { t: 'dl', items: [
          ['`GET /inventory/status`', 'The stock signal per SKU: signal, coverage, reorder point and recommended quantity. Optional parameters: `session_id` (without it, the active session), `signal`, `supplier`, `abc`, `by_warehouse`, `q`, `skus`, `without_forecast`, `service_level`, `sort`, `order`, `limit`, `offset`.'],
          ['`GET /inventory/morning-briefing`', 'The day\'s work: risks, recommendations with their reason, demand changes and KPIs. Parameters: `session_id`, `service_level`.'],
          ['`GET /inventory/dashboard-summary`', 'The dashboard\'s figures.'],
          ['`GET /inventory/optimize`', 'Purchases and transfers suggested by the optimizer, per SKU and warehouse (`session_id`, `horizon_days`).'],
          ['`GET /inventory/setup-gaps`', 'SKUs missing setup (cost, lead time…).'],
          ['`GET /inventory/dead-capital`, `/margin-erosion`, `/supplier-cost-inflation`, `/forecast-money`', 'Tied-up capital, eroding margin, cost inflation and projected revenue, cost and margin.'],
        ] },
        { t: 'code', text: STATUS_CALL },
        { t: 'code', text: STATUS_ROW },
        { t: 'table', head: ['`signal`', 'Meaning'], rows: [
          ['`PEDIR_YA`', 'Order now: stock does not cover the lead time.'],
          ['`PEDIR_PRONTO`', 'Order soon.'],
          ['`OK`', 'Covered.'],
          ['`SOBRESTOCK`', 'More than needed.'],
          ['`SIN_DATOS`', 'No stock on record: **unknown**, which is not the same as "fine".'],
        ] },
        { t: 'p', text: 'The `lead_time_source`, `unit_cost_source` and `moq_source` fields say where each assumption came from: `user` (you typed it), `file` (it came in your file), `supplier_rule` (a supplier rule), `learned` (learned from your receptions; lead time only) or `default` (StockAI assumed it). Handle all five. The reason behind each recommendation comes structured in `explanation_code` + `explanation_params`: decide on that, not on the `explanation` text.' },
        { t: 'h2', id: 'suppliers', text: 'Suppliers' },
        { t: 'table', head: ['Method and route', 'What it does'], rows: [
          ['`GET /inventory/suppliers`, `GET /inventory/suppliers/page`', 'List (whole, or paged with `limit`, `offset`, `q`).'],
          ['`POST /inventory/suppliers`', 'Creates a supplier. Only `name` is required.'],
          ['`PATCH /inventory/suppliers/{id}`', 'Changes its details.'],
          ['`DELETE /inventory/suppliers/{id}` / `POST .../{id}/reactivate`', 'Deactivates / reactivates it (it is not deleted).'],
          ['`POST /inventory/suppliers/import/preview`, `POST /inventory/suppliers/import`', 'Import from a file (template at `GET /inventory/suppliers/import/template`).'],
          ['`GET /inventory/suppliers/scorecard`, `/lead-time-alerts`, `/contact-health`', 'Performance, suppliers taking longer than usual, and missing contact details.'],
          ['`POST /inventory/suppliers/{id}/price-breaks`, `GET /inventory/price-breaks`', 'Volume discounts.'],
        ] },
        { t: 'code', text: SUPPLIER_CREATE },
        { t: 'p', text: 'Fields: `name`, `email`, `phone`, `whatsapp`, `lead_time_days`, `lead_time_std`, `review_period_days`, `payment_terms`, `payment_terms_days`, `notes` and `erp_code`. The `erp_code` is the supplier\'s code in your ERP: it is what the [order feed](/docs/api-paso-a-paso/pedidos-y-proveedores) uses to match documents.' },
        { t: 'h2', id: 'warehouses', text: 'Warehouses' },
        { t: 'ul', items: [
          '`GET /inventory/warehouses` lists warehouses (`id`, `name`, `is_default`…). `POST` creates one and `PATCH /inventory/warehouses/{name}` changes it. The number of warehouses has a per-plan ceiling.',
          '`GET` / `PUT` / `DELETE /inventory/warehouses/lanes`: transfer lanes between warehouses.',
        ] },
        { t: 'h2', id: 'counts', text: 'Physical counts' },
        { t: 'code', text: COUNT_FLOW },
        { t: 'p', text: 'A count is opened (`POST`), its lines filled (`PUT .../lines`, `DELETE .../lines/{sku}`), reviewed (`GET .../preview`) and applied (`POST .../apply`) or closed / cancelled (`.../close`, `.../cancel`). Applying sets the stock to what was counted.' },
        { t: 'h2', id: 'transfers', text: 'Transfers between warehouses' },
        { t: 'code', text: TRANSFER },
        { t: 'p', text: 'Then: `POST /inventory/transfers/{id}/receive` when it arrives, `.../close` to close it and `.../cancel` to void it. `GET /inventory/transfers` lists them.' },
        { t: 'h2', id: 'more', text: 'Other inventory resources' },
        { t: 'dl', items: [
          ['Demand events', '`/inventory/events` and its catalogue: seasons and dates that move demand, with their multipliers.'],
          ['Bills of materials', '`/inventory/bom/{parent_sku}`: an assembled product\'s components; `GET /inventory/production-requirements` explodes demand into components.'],
          ['Shrinkage', '`GET` / `POST /inventory/shrinkage` and its reasons.'],
          ['Money', '`/inventory/cash-calendar`, `/inventory/roi`, `/inventory/roi/monthly`.'],
          ['Report', '`GET /inventory/report/pdf` downloads the inventory report as a PDF.'],
        ] },
      ],
    },

    'api-paso-a-paso/pronosticos-y-sesiones': {
      title: 'Forecasts and sessions over the API',
      nav: 'Forecasts and sessions',
      description:
        'How to upload sales, train and wait for the result, and read a session\'s forecasts, accuracy and results.',
      blocks: [
        { t: 'p', text: 'A **session** is one forecast run: some sales, a configuration and the result of training it. The app works with the **active** session, the one `GET /planning` returns in `active_session_id`. Sessions are never deleted: `DELETE /sessions/{id}` archives them and `POST /sessions/{id}/restore` brings them back.' },
        { t: 'h2', id: 'nightly', text: 'The complete nightly cycle' },
        { t: 'p', text: 'This is the work most integrations need: replace the sales file, retrain and wait.' },
        { t: 'code', text: NIGHTLY },
        { t: 'steps', items: [
          'Look up your sales source\'s `id` once with `GET /data-sources` (or `GET /datasets`) and keep it in your configuration: that id does not change.',
          'Every night replace the file with `POST /data-sources/{id}/file` (multipart, field `file`). The source keeps its id and its column mapping. It accepts `.csv`, `.xlsx`, `.xls`, `.parquet` and `.json`.',
          'Ask for the active session with `GET /planning`.',
          'If the session has a schedule, StockAI retrains on its own when the file changes and you can skip this step. Otherwise queue training with `POST /sessions/{id}/train`.',
          'Poll `GET /sessions/{id}/train/status` every few seconds while it says `QUEUED` or `RUNNING`. It ends in `COMPLETED` or `FAILED`.',
        ] },
        { t: 'code', text: TRAIN_STATUS },
        { t: 'note', tone: 'warn', text: 'Queue training on a session that is not in a trainable state (one already running, for example) and you get `409 session_not_trainable`. Trainings per day also have a per-plan ceiling (10 on Full).' },
        { t: 'h2', id: 'data-sources', text: 'Data sources and datasets' },
        { t: 'table', head: ['Method and route', 'What it does', 'Key'], rows: [
          ['`GET /data-sources`', 'Lists your sources (files and SQL databases).', 'read'],
          ['`POST /data-sources/file`', 'Creates a new source from a file.', 'write'],
          ['`POST /data-sources/{id}/file`', 'Replaces a source\'s file, keeping its id and mapping. The previous file is not deleted: it is kept aside.', 'write'],
          ['`GET /data-sources/{id}/preview`, `/analyze`', 'Preview and analysis of the source.', 'read'],
          ['`POST /data-sources/sql`, `.../execute-query`, `.../materialize`', 'SQL sources: create, query and save the result as a dataset.', 'write'],
          ['`DELETE /data-sources/{id}`', 'Deletes a source. Refused with `data_source_in_use` if any session (even archived) uses it.', 'write'],
          ['`GET /datasets`, `POST /datasets`, `GET /datasets/{id}`', 'Training datasets.', 'read / write'],
        ] },
        { t: 'h2', id: 'sessions', text: 'Sessions and configuration' },
        { t: 'table', head: ['Method and route', 'What it does'], rows: [
          ['`GET /sessions`, `GET /sessions/summary`, `GET /sessions/{id}`', 'List and read sessions.'],
          ['`POST /sessions`', 'Creates a draft session (`name` required; `description`, `tags`).'],
          ['`POST /sessions/{id}/dataset`, `POST /sessions/{id}/upload`', 'Attaches an existing dataset or uploads a new one.'],
          ['`/sessions/{id}/configure/columns`, `/features`, `/models`, `/validation`', 'The training wizard\'s steps (GET to read, POST to save).'],
          ['`GET /sessions/{id}/data-gate`, `POST .../configure/remediations`', 'The data-quality gate and your answers to it.'],
          ['`POST /sessions/{id}/train`', 'Queues training (optional: `user_horizon_days`, `user_granularity`).'],
          ['`POST /sessions/{id}/reforecast`', 'Creates a NEW session that forecasts with the stored models over newer sales, without retraining.'],
          ['`POST /sessions/{id}/backtest`', 'Starts a backtest. Backtest sessions never drive planning.'],
          ['`GET /jobs/active`, `GET /jobs/{id}`, `GET /jobs/{id}/logs`, `DELETE /jobs/{id}`', 'Queued jobs: see them, read their log and cancel them.'],
        ] },
        { t: 'h3', id: 'schedule', text: 'Retraining on a schedule' },
        { t: 'code', text: SCHEDULE },
        { t: 'p', text: '`cron_expr` is a cron expression (in the example: Mondays at 6:00). `GET /schedules` lists them all, `GET /schedules/history` their runs, and `DELETE /sessions/{id}/schedule` removes the schedule. It is the same as the "Schedules" tab under [Automation](app:/automatizacion).' },
        { t: 'h2', id: 'reading', text: 'Reading the forecast' },
        { t: 'table', head: ['Route (`GET`)', 'What it returns'], rows: [
          ['`/sessions/{id}/forecast-series/{sku}`', 'A SKU\'s history and forecast with its quantiles (`p10`, `p50`, `p90`…). Optional: `model`.'],
          ['`/sessions/{id}/forecast-total`', 'The whole catalogue summed as one series (`granularity`).'],
          ['`/sessions/{id}/results`', 'Forecasts and per-model results (`level`).'],
          ['`/sessions/{id}/accuracy`', 'Accuracy against the baseline models, per SKU and overall (`threshold`).'],
          ['`/sessions/{id}/metrics`, `/routing`, `/warnings`', 'Metrics, which model was chosen for each SKU, and the run\'s warnings.'],
          ['`/sessions/{id}/sku-intelligence/{sku}`, `/decomposition/{sku}`', 'A SKU\'s card and its decomposition (trend, seasonality).'],
          ['`/sessions/{id}/forecast-vs-actual`', 'What was forecast against what sold.'],
          ['`/sessions/{id}/reports/{format}`', 'Downloads a report (first `POST .../reports/generate` and `GET .../reports/status`).'],
        ] },
        { t: 'code', text: FORECAST_SERIES },
        { t: 'h2', id: 'bi', text: 'Datasets for BI' },
        { t: 'p', text: 'For Power BI, Excel or Looker there are flat tables meant to be read whole: `/datasets/forecast-points`, `/datasets/inventory-status`, `/datasets/accuracy`, `/datasets/purchase-order-lines`, `/datasets/receptions` and `/datasets/committed-demand`; `/datasets/schema` describes their columns. They accept `format`, `page`, `limit` and `session_id`. Since many BI tools cannot set `Authorization`, use `X-API-Key`.' },
        { t: 'code', text: BI_DATASET },
      ],
    },

    'api-paso-a-paso/pedidos-y-proveedores': {
      title: 'Orders and your ERP over the API',
      nav: 'Orders and suppliers',
      description:
        'Logging and receiving purchase orders, and taking approved orders out to your ERP with a cursor, in your ERP\'s format, writing the document number back.',
      blocks: [
        { t: 'h2', id: 'log-po', text: 'Logging the order that went out' },
        { t: 'p', text: '`POST /inventory/log-po?session_id=...` logs an order built from the recommendations. Without it the order does not exist for StockAI: its reception is not expected and your suppliers\' real lead time is never learned. Send what the buyer decided per line, rejected ones included:' },
        { t: 'code', text: IDEMPOTENT_PO },
        { t: 'dl', items: [
          ['`items[].status`', '`approved` (as is), `modified` (quantity changed) or `rejected` (not ordered). It is the measure of how much StockAI is followed.'],
          ['`items[].recommended_qty` / `final_qty`', 'What StockAI recommended and what was ordered.'],
          ['`items[].unit_cost`, `supplier`, `supplier_id`, `warehouse`, `currency`', 'Optional per line.'],
          ['`destination_warehouse`', 'Which warehouse it arrives at. If your key is limited to warehouses, it must be one of them.'],
          ['`cost_center_id`', 'Cost centre it is charged to (optional).'],
          ['No `items`', 'Every `PEDIR_YA` / `PEDIR_PRONTO` SKU of the session is logged, but with no per-line decisions (it does not count for adoption).'],
        ] },
        { t: 'code', text: LOG_PO_RESPONSE },
        { t: 'note', tone: 'warn', title: 'Budgets', text: 'If the account has purchasing budgets, an order that exceeds them carries `budget_warnings` (soft cap) or is refused (hard cap). Lifting a hard cap is an administrator\'s decision in the app; a key cannot.' },
        { t: 'h3', id: 'manual-po', text: 'A hand-written order' },
        { t: 'code', text: MANUAL_PO },
        { t: 'p', text: '`POST /inventory/po` creates an order with no session behind it (`source: "manual"`): `supplier_id` and `lines` (`sku`, `qty`, optional `unit_cost`) are required. It accepts the same `Idempotency-Key`. Unknown supplier: `404 supplier_not_found`.' },
        { t: 'h3', id: 'import-po', text: 'Importing orders from a file' },
        { t: 'p', text: '`POST /inventory/po/import/preview` and `POST /inventory/po/import` (multipart `file`, optional `mapping`) create one order per (reference, supplier, warehouse) in the file. Importing the same file twice does not duplicate. Template: `GET /inventory/po/import/template`.' },
        { t: 'h2', id: 'lifecycle', text: 'An order\'s lifecycle' },
        { t: 'table', head: ['Method and route', 'What it does', 'Key'], rows: [
          ['`GET /inventory/po-history/page`', 'Paged history (`limit`, `offset`, `status`, `q`).', 'read'],
          ['`GET /inventory/po/{id}/items`', 'An order\'s lines.', 'read'],
          ['`POST /inventory/po/{id}/send`', 'Sends the PDF to each supplier by email and WhatsApp. Those without contact details are skipped and reported. Needs an account administrator with a verified email.', 'write'],
          ['`POST /inventory/po/{id}/receive`', 'Records arrival, full or partial. Adds to stock and learns the real lead time.', 'write'],
          ['`POST /inventory/po/{id}/unreceive`, `.../unsend`', 'Undoes a reception or a send mark.', 'write'],
          ['`GET /inventory/po/overdue`', 'Orders whose expected arrival has passed with no reception.', 'read'],
          ['`GET /inventory/status/export-po`', 'The suggested order as CSV (`session_id`, `signals`, `warehouse`).', 'read'],
        ] },
        { t: 'code', text: RECEIVE },
        { t: 'note', tone: 'info', text: 'Approving, rejecting, cancelling, reopening and marking an order paid **cannot** be done with a key: they are decisions with a person\'s name on them and are made under [Orders](app:/pedidos).' },
        { t: 'h2', id: 'erp-feed', text: 'The approved-order feed for your ERP' },
        { t: 'p', text: '`GET /purchase-orders/export` returns the approved orders that changed since you last read, oldest first, with a cursor to resume from. It is a pure read: it works with a read key and marks nothing.' },
        { t: 'code', text: FEED },
        { t: 'code', text: FEED_RESPONSE },
        { t: 'dl', items: [
          ['`since`', 'The previous page\'s `next_cursor` (shaped `po_<number>`). Without it you start from the beginning. A cursor this feed did not issue is refused with `400 feed_cursor_invalid`.'],
          ['`limit`', 'Orders per page: 100 by default, 500 at most.'],
          ['`has_more`', '`true` if there is another page: fetch it right away with the new cursor.'],
          ['`held_back`', 'Orders that changed but are still awaiting approval. They are not served until approved; once approved they come back on their own.'],
          ['`state`', '`open`, `partially_received`, `received` or `cancelled`. A cancelled order **stays** in the feed with that state: your ERP must void its own.'],
          ['`documents[]`', 'One document per supplier. `document_id` and `line_id` are the same on every export: use them so the purchase is never created twice.'],
          ['`supplier.mapped`', '`false` if the supplier has no `erp_code`: the document is served anyway, flagged, so it is not lost.'],
          ['`expected_date_source`', 'Where the expected date comes from: the learned lead time, or a date the supplier promised and a person accepted.'],
        ] },
        { t: 'code', text: FEED_LOOP },
        { t: 'steps', items: [
          'Read a page with the cursor you saved (none the first time).',
          'Import each order into your ERP, matching on `document_id`.',
          'Save `next_cursor` **after** importing, not before: if your process dies halfway, it re-reads what it did not finish.',
          'If `has_more` is `true`, repeat; otherwise wait for the next run.',
          'Write back the number your ERP gave each document (below).',
        ] },
        { t: 'note', tone: 'info', text: 'A newly approved order takes about 10 seconds to appear in the feed. That is deliberate: it stops a cursor from skipping an order whose transaction has not finished yet.' },
        { t: 'h3', id: 'erp-formats', text: 'The file in your ERP\'s format' },
        { t: 'p', text: '`GET /purchase-orders/export/file?po_ids=<id1>,<id2>&format=<key>` returns the chosen orders as the file your ERP imports, one document per supplier. Cancelled orders and orders awaiting approval are refused (`409 export_order_cancelled`, `409 po_approval_required`). `GET /purchase-orders/export/formats` lists the formats:' },
        { t: 'table', head: ['`format`', 'Format', 'Extension', 'Tested against a real system'], rows: [
          ['`csv`', 'Generic CSV', '`.csv`', 'Yes'],
          ['`xlsx`', 'Generic Excel', '`.xlsx`', 'Yes'],
          ['`sap`', 'SAP (BAPI_PO_CREATE1 layout)', '`.txt`', 'No — missing `COMP_CODE`, `PURCH_ORG`, `PUR_GROUP`, `PLANT`'],
          ['`dynamics_bc`', 'Dynamics 365 / Business Central', '`.csv`', 'No'],
          ['`netsuite`', 'NetSuite CSV import', '`.csv`', 'No'],
          ['`odoo`', 'Odoo', '`.csv`', 'No'],
          ['`oracle_ebs`', 'Oracle E-Business Suite (open interface)', '`.csv`', 'No — missing `SHIP_TO_ORGANIZATION_CODE`'],
        ] },
        { t: 'code', text: ERP_FILE },
        { t: 'note', tone: 'warn', text: 'The formats marked "No" (`verified: false`) follow each ERP\'s documented layout but have not been imported into a real installation. StockAI does not know the fields in `unmapped_fields`: fill them in your ERP or your process before importing. Try it in your ERP\'s test environment first.' },
        { t: 'h3', id: 'erp-reference', text: 'Writing the ERP\'s document number back' },
        { t: 'code', text: ERP_REF },
        { t: 'ul', items: [
          'Stores the number your ERP gave the document. It is idempotent: repeating it with the same number answers `changed: false`.',
          'If the order has documents for several suppliers, send `supplier_id`; otherwise `400 erp_reference_supplier_required` lists the suppliers.',
          'A different number for a document that already has one: `409 erp_reference_conflict`. A number another order already uses: `409 erp_reference_in_use`. It is never overwritten.',
          'Any change to an order puts it back in the feed, writing its reference included: you will see it again with `acknowledged: true` and `erp_reference` filled in. Your importer must skip documents it already has (by `document_id`).',
          '`GET /purchase-orders/unacknowledged` lists open, approved orders with documents your ERP has not confirmed yet: your to-do list.',
        ] },
      ],
    },

    'api-paso-a-paso/sincronizacion-y-archivos': {
      title: 'Stock sync and files over the API',
      nav: 'Sync and files',
      description:
        'Keeping stock current from your system: sync profiles, idempotent batch push, their status and the sync overview, and file drop over SFTP or S3.',
      blocks: [
        { t: 'p', text: 'There are three ways for StockAI\'s stock to follow your system\'s without anybody loading it by hand. All three go through the same engine: your column mapping, validation of every row, a **safety brake** that stops a suspicious change, and a log of every run.' },
        { t: 'table', head: ['Way', 'Who moves the data', 'Set up'], rows: [
          ['Reading your database', 'StockAI queries your database (SQL or MongoDB) on an interval.', 'Under [Inventory sync](app:/sincronizacion) or through the API.'],
          ['Push', 'Your system sends the rows to StockAI.', 'Through the API (this page) or on the screen.'],
          ['File drop', 'Your system leaves a file on an SFTP server or an S3 bucket and StockAI picks it up.', 'Only on the screen, by an administrator.'],
        ] },
        { t: 'h2', id: 'push', text: 'Pushing stock from your system' },
        { t: 'p', text: 'If you cannot open your database to StockAI, your system sends the rows. First you create a `push` profile that says which column is which; then you send batches.' },
        { t: 'steps', items: [
          'Create the profile with `POST /inventory-sync/profiles` and `source_kind: "push"`. In `mapping`, tell each StockAI field which column of your rows it comes from. `sku` and `current_stock` are required. It is created off (`enabled: false`).',
          'Do a dry run: send a batch with `dry_run: true`. It writes nothing and tells you what it would create, update and which rows it would reject.',
          'Turn the profile on with `POST /inventory-sync/profiles/{id}/enable`. It is refused with `inventory_sync_dry_run_required` if there was no dry run since the last configuration change.',
          'Send the real batches, each with its own `batch_id`.',
          'Watch the state with `GET /inventory-sync/overview` or `GET /inventory-sync/health`.',
        ] },
        { t: 'code', text: PUSH_PROFILE },
        { t: 'p', text: 'StockAI fields you can map: `sku`, `warehouse`, `current_stock`, `min_stock`, `unit_cost`, `supplier`, `lead_time_days`, `category`, `brand`, `unit_of_measure`, `barcode`, `sale_price`, `display_name`. Besides `column`, each accepts `cast` (`auto`, `number`, `integer`, `text`), `trim`, `case` (`none`, `upper`, `lower`), `decimal` (`auto`, `dot`, `comma`), `multiplier`, `default` and `value_map`. `GET /inventory-sync/fields` returns the full list of options and limits.' },
        { t: 'dl', items: [
          ['`missing_policy`', 'What happens to a SKU that stops coming in a full push: `ignore` (nothing), `mark_inactive` or `zero`.'],
          ['`negative_policy`', 'Negative stock: `reject` (the row is rejected) or `zero`.'],
          ['`duplicate_policy`', 'The same SKU and warehouse twice: `reject` or `sum`.'],
          ['`default_warehouse`', 'The warehouse for rows that carry none.'],
          ['`allow_new_warehouses`', 'Whether an unknown warehouse is created (by default no: the row is rejected).'],
          ['`brake_max_vanished_pct`, `brake_min_row_ratio`, `brake_max_rejected_pct`, `brake_max_jump_pct`', 'The safety brake: by default it stops if more than 20% of SKUs vanish, if fewer than half the usual rows arrive, or if more than 50% are rejected.'],
          ['`stock_model`', '`snapshot` (each row is the current stock), `aggregate` or `ledger` (each row is a movement).'],
        ] },
        { t: 'h3', id: 'dry-run', text: 'The dry run' },
        { t: 'code', text: PUSH_DRY },
        { t: 'code', text: PUSH_DRY_RESPONSE },
        { t: 'p', text: 'In the example, two rows would update stock (with before and after) and the third is rejected with `sku_blank`. Each rejection carries its code, its parameters and the row number.' },
        { t: 'h3', id: 'real-batch', text: 'The real batch' },
        { t: 'code', text: PUSH_REAL },
        { t: 'ul', items: [
          '`batch_id`: your batch id, 1 to 128 characters `[A-Za-z0-9._:-]`. Retrying with the same id and the same rows applies nothing twice.',
          'Without `snapshot_id` the batch is **partial**: it updates the SKUs it names and never treats an absent one as gone.',
          'Up to 50,000 rows per batch (more: `413 inventory_sync_ingest_too_large`; send several).',
          'If your rows carry nested objects, they are flattened to dotted paths (`stock.on_hand`).',
        ] },
        { t: 'p', text: 'You can also send NDJSON (one JSON row per line), with the other fields as URL parameters:' },
        { t: 'code', text: PUSH_NDJSON },
        { t: 'h3', id: 'snapshot', text: 'A full catalogue in several parts' },
        { t: 'code', text: PUSH_SNAPSHOT },
        { t: 'p', text: 'With `snapshot_id`, the parts are staged and the one with `last: true` applies the whole catalogue at once, with every brake (vanishing SKUs, row drop). It is the right way to send "this is all my stock" when it does not fit in one batch.' },
        { t: 'h2', id: 'overview', text: 'The overview: is stock current?' },
        { t: 'code', text: OVERVIEW },
        { t: 'dl', items: [
          ['`state`', '`none` (no sources), `waiting` (waiting for the first run), `fresh` (current), `attention` (something waits for a person) or `blocked`.'],
          ['`attention[]`', 'What only a person can settle, worst first: a stock file held for a decision, a sync the brake stopped, a source that refuses us, a late sync, rejected rows. Each item carries the ids the action needs.'],
          ['`sources[]`', 'Every source — database, file drop or push — with its freshness and last run. `files_7d` summarises the last 7 days of files on file sources.'],
        ] },
        { t: 'p', text: '`/overview` never answers `503`: it is for reading. For an uptime monitor use `/health?strict=true`, which answers `503` if any profile is not ok:' },
        { t: 'code', text: HEALTH_STRICT },
        { t: 'h2', id: 'operate', text: 'Operating profiles' },
        { t: 'table', head: ['Method and route', 'What it does'], rows: [
          ['`GET /inventory-sync/profiles`, `GET .../profiles/{id}`', 'Profiles with their status: on, last success, late, braked.'],
          ['`PATCH /inventory-sync/profiles/{id}`', 'Changes a profile. If what it writes changes, it turns off until a new dry run.'],
          ['`POST .../profiles/{id}/dry-run`', 'Dry run of a saved profile that reads a database.'],
          ['`POST .../profiles/{id}/run`', '"Sync now": answers `202` with the run under way. `{"override_brake": true}` passes the brake once (audited).'],
          ['`POST /inventory-sync/refresh`', '"Refresh now" (everything, one profile or some `skus`); waits up to `wait_seconds` and honours a minimum time between runs (`status: cooldown`, `retry_after_s`).'],
          ['`GET .../profiles/{id}/runs`, `.../runs/{run_id}`, `.../runs/{run_id}/rejected.csv`', 'Run history, one run\'s detail, and its rejected rows as CSV.'],
          ['`POST .../profiles/{id}/disable`, `DELETE .../profiles/{id}`', 'Turn the profile off or delete it. The stock it synced stays as it is.'],
          ['`GET /inventory-sync/freshness`, `/ownership`', 'How current stock is, and which profile owns each field.'],
        ] },
        { t: 'h3', id: 'as-code', text: 'Profiles as code (CI)' },
        { t: 'code', text: APPLY_DOC },
        { t: 'p', text: '`POST /inventory-sync/profiles/apply` takes a JSON or YAML document: it creates it, or updates it by its `slug`. Applying the same file again answers `action: unchanged`, so your CI can apply it on every deploy. `POST /inventory-sync/profiles/validate` only validates and returns each problem with its path.' },
        { t: 'h2', id: 'file-drop', text: 'File drop (SFTP or S3)' },
        { t: 'p', text: 'If your ERP already leaves an export in a folder, there is nothing to program: an administrator sets up an SFTP server or an S3 bucket under [Inventory sync](app:/sincronizacion), and StockAI picks up every new file. A file can feed **sales** (it replaces a dataset) or **stock**.' },
        { t: 'ul', items: [
          'A file is read only once it has finished uploading (two looks that agree on size and date, and at least a minute old).',
          'The same content is never applied twice.',
          'A suspicious file — empty, with other columns, or with far fewer rows — is **held** for a person to decide, instead of erasing the history.',
          'Then the file is moved to `processed/` or `rejected/` (with a `.reason.txt` note). It is never deleted.',
        ] },
        { t: 'note', tone: 'info', title: 'Not configured with a key', text: 'File drop stores your server\'s credentials, so its routes (`/file-drop`) cannot be called with an API key. What you can do with the key is watch it: its sources and held files show up in `GET /inventory-sync/overview`.' },
        { t: 'h2', id: 'sales-file', text: 'And sales' },
        { t: 'p', text: 'For sales, the usual way is to replace the source\'s file every night with `POST /data-sources/{id}/file`. See [Forecasts and sessions](/docs/api-paso-a-paso/pronosticos-y-sesiones).' },
      ],
    },

    'api-paso-a-paso/webhooks': {
      title: 'Webhooks',
      description:
        'Have StockAI notify your system when something happens: which events exist, what they carry, how to verify the signature, when deliveries are retried and how to see each one.',
      blocks: [
        { t: 'p', text: 'A webhook is an `https://` address of yours that StockAI `POST`s to every time an event you subscribed to happens. They are created through the API or under [Automation](app:/automatizacion), "Automatic notices" tab. Creating, rotating, testing and re-enabling need a plan with the API; reading and deleting always work.' },
        { t: 'h2', id: 'create', text: 'Creating a webhook' },
        { t: 'code', text: WEBHOOK_CREATE },
        { t: 'ul', items: [
          '`url` must start with `https://`. Private, local and cloud-metadata addresses are refused, and StockAI does not follow redirects.',
          '`events`: at least one from the list below.',
          '`warehouse_ids` (optional): limits the webhook to some warehouses. Without it, it inherits its creator\'s scope.',
          '**`secret` is shown only in this response.** Keep it: it is how you verify each delivery.',
        ] },
        { t: 'p', text: 'On the screen: "Add webhook", type the "Endpoint URL (https://)", tick the "Events to subscribe" and save. "Webhook signing secret" appears, also shown only once.' },
        { t: 'h2', id: 'events', text: 'The events' },
        { t: 'table', head: ['Event', 'When', '`data` fields'], rows: [
          ['`job.completed`', 'A training run finished successfully.', '`job_id`, `session_id`'],
          ['`job.failed`', 'A training run failed.', '`job_id`, `session_id`, `error`'],
          ['`purchase_order.approved`', 'An order was approved.', '`po_log_id`, `po_number`, `warehouse`, `warehouse_id`, `sku_count`, `total_units`, `total_value`, `approved_amount`, `decided_by`'],
          ['`purchase_order.rejected`', 'An order was rejected.', 'The order\'s + `decided_by`'],
          ['`purchase_order.sent`', 'An order was sent.', 'The order\'s + `sent_at`'],
          ['`purchase_order.cancelled`', 'An order was cancelled.', 'The order\'s + `cancelled_at`, `cancelled_by`'],
          ['`stockout.imminent`', 'A SKU enters stockout risk (once on entering, not every day).', '`sku`, `warehouse`, `warehouse_id`, `signal`, `current_stock`, `coverage_days`, `reorder_point`, `detected_on`'],
          ['`commitment.at_risk`', 'A customer commitment is at risk.', '`commitment_id`, `sku`, `warehouse`, `warehouse_id`, `customer`, `delivery_date`, `quantity`, `shortfall`, `latest_safe_order_date`, `order_date_passed`'],
          ['`commitment.fulfilled`', 'A customer commitment was fulfilled.', '`commitment_id`, `sku`, `warehouse`, `warehouse_id`, `customer`, `delivery_date`, `quantity`, `fulfilled_at`'],
          ['`inventory_sync.run_finished`', 'A sync run finished.', '`profile_id`, `profile_name`, `run_id`, `status`, `created`, `updated`, `unchanged`, `rejected`'],
          ['`inventory_sync.blocked`', 'A sync stopped and needs someone.', '`profile_id`, `profile_name`, `run_id`, `health`, `reason_code`'],
          ['`inventory_sync.recovered`', 'A failing sync works again.', 'Same as `blocked`'],
        ] },
        { t: 'p', text: '`GET /webhooks/events` returns this list with the exact fields. A field with no value comes as `null`, never missing. `data` carries no email addresses, phone numbers or free text somebody typed.' },
        { t: 'note', tone: 'info', title: 'Webhooks limited to warehouses', text: 'A webhook limited to warehouses receives only those warehouses\' events and never one that names no warehouse (a company-wide figure). Training and sync events are not about a warehouse and reach it regardless.' },
        { t: 'h2', id: 'delivery', text: 'What reaches your server' },
        { t: 'code', text: WEBHOOK_ENVELOPE },
        { t: 'dl', items: [
          ['`id`', 'The event id. It is the same across retries: **deduplicate on it**, because a delivery can arrive more than once.'],
          ['`X-StockAI-Delivery`', 'The delivery id. Use it in your logs.'],
          ['`X-StockAI-Event`', 'The event type, equal to `type`.'],
          ['`X-StockAI-Signature`', '`t=<Unix seconds>,v1=<signature>`. See below.'],
        ] },
        { t: 'h2', id: 'verify', text: 'Verifying the signature' },
        { t: 'steps', items: [
          'Read the **raw** body, as bytes, before parsing the JSON. Re-serialise it and the signature will not match.',
          'Split `t` and `v1` out of the `X-StockAI-Signature` header.',
          'Reject the delivery if `t` is more than 300 seconds from your clock (replay protection).',
          'Compute HMAC-SHA256 with your `secret` over `t` + `.` + the raw body, in hex.',
          'Compare with `v1` in constant time (`hmac.compare_digest`, `crypto.timingSafeEqual`).',
          'Answer `2xx` quickly and do the work afterwards. Deduplicate on `id`.',
        ] },
        { t: 'code', text: VERIFY_PY },
        { t: 'code', text: VERIFY_NODE },
        { t: 'note', tone: 'info', text: 'The first version\'s headers, `X-Signature: sha256=<HMAC of the body>` and `X-Event`, are still sent so old receivers keep working. For a new one use `X-StockAI-Signature`, which includes the timestamp.' },
        { t: 'h2', id: 'retries', text: 'Retries and auto-disable' },
        { t: 'table', head: ['Attempt', 'When'], rows: [
          ['1', 'As soon as the event happens'],
          ['2', '1 minute later'],
          ['3', '5 minutes later'],
          ['4', '15 minutes later'],
          ['5 (last)', '40 minutes later'],
        ] },
        { t: 'ul', items: [
          'Retried on a network error, a timeout (10 s), a `5xx`, a `408` or a `429`.',
          'Any other status (a `4xx`, a `3xx` redirect) fails at once, with no retries: it will not change by waiting.',
          'Once the attempts are spent, the delivery is `failed` in the log. If your server is down for more than an hour, that event is lost: for what cannot be lost, also poll the API.',
          'A webhook that fails every delivery on **3 different days** switches itself off and the account is told. Turn it back on with "Re-enable" or `POST /webhooks/{id}/enable`; events from while it was off are not replayed.',
        ] },
        { t: 'h2', id: 'operate', text: 'Testing, reviewing and rotating' },
        { t: 'code', text: WEBHOOK_OPS },
        { t: 'dl', items: [
          ['"Send test"', 'Sends a `webhook.test` event, signed like the real ones.'],
          ['"Deliveries"', 'The log, newest first: status (`pending`, `delivered`, `failed`, `abandoned`), attempts, last status code, last error and next attempt. Filterable by `status`, up to 200 per page.'],
          ['"Rotate secret"', 'Issues a new secret and the old one stops verifying **at once**: update your receiver right away.'],
          ['"Re-enable"', 'Turns back on a webhook that switched off for failing.'],
        ] },
        { t: 'p', text: 'In the example, the test went to an address that does not accept `POST`: it answered `405`, which is not retried, and the delivery was `failed` on the first attempt.' },
        { t: 'p', text: 'To connect webhooks to Slack, Google Sheets or Jira without programming, see [No-code automations](/docs/api-paso-a-paso/automatizaciones-sin-codigo).' },
      ],
    },

    'api-paso-a-paso/mcp': {
      title: 'The MCP server',
      nav: 'MCP',
      description:
        'Connect Claude, ChatGPT or another AI assistant to StockAI with the Model Context Protocol: from claude.ai or ChatGPT by signing in, from Claude Code, Cursor or VS Code with a key, or over stdio.',
      blocks: [
        { t: 'p', text: 'MCP is the protocol an AI assistant uses to call outside tools. StockAI has an MCP server at `/api/v1/mcp`: through it the assistant does what the API does, in conversation with you. It tells you what to buy today, drafts and approves orders, checks accuracy or starts a retrain. It has the API\'s ceilings: 120 calls per minute and your plan\'s daily ceiling. It needs a plan with MCP (Full, Corporate or trial); otherwise `403 plan_feature_locked`.' },
        { t: 'note', tone: 'info', text: 'MCP is on the same plans as the API, trial accounts included, and never on the free plan.' },
        { t: 'h2', id: 'tools', text: 'The tools' },
        { t: 'p', text: 'The server offers tools for the daily work (planning, inventory, purchase orders, suppliers, forecasts, training) and three generic ones, `search_operations`, `describe_operation` and `call_operation`, that reach any operation of the API. The full list, with each tool\'s arguments and an example call, is in [the developer documentation](/desarrolladores#mcp-herramientas), generated from the server itself.' },
        { t: 'ul', items: [
          '`get_inventory_status` is capped: it returns the most urgent first, sets `truncated` and reports how many match in total; the summary counts **all** of them. Filter by signal or supplier rather than raising `limit`.',
          'A filter that matches nothing says which kind of empty it is (`empty_reason`); an unknown signal is refused with the valid ones named.',
          'A refusal comes back as a tool error the assistant can read, with its `error_code`, not as a transport failure.',
        ] },
        { t: 'p', text: 'The tools warn the assistant that `SIN_DATOS` means "unknown", not "fine", and that a value marked as a StockAI assumption is not your own figure. That way the assistant never reports as safe something nobody measured.' },
        { t: 'note', tone: 'warn', title: 'You approve the changes', text: 'With read access the assistant only looks things up. To create or change anything (draft an order, receive goods, start a retrain) it needs write access: a "Read and write" key, or a sign-in that granted it. An action that cannot be undone is refused unless the call carries `confirm: true`, and the assistant asks you before sending it. Every change lands in the activity log.' },
        { t: 'h2', id: 'endpoint', text: 'Where it is and how to get in' },
        { t: 'ul', items: [
          'The address is `/api/v1/mcp` on your installation\'s domain; the [API](app:/api) screen shows it in full under "Connect your assistant (MCP)".',
          'You get in by signing in with your StockAI account (OAuth), in clients that support it, or with an ordinary API key in the `Authorization: Bearer sk_live_...` header.',
          'It shares the API\'s limits: 120 calls per minute per key, and your plan\'s daily ceiling.',
          'Questions are sent with `POST`. A `GET` to the same address answers `405`: the server opens no event stream, because every answer fits in the response to its question.',
        ] },
        { t: 'h2', id: 'connect-url', text: 'Connecting a client that takes a URL' },
        { t: 'code', text: MCP_REMOTE },
        { t: 'ul', items: [
          'In claude.ai: Customize → Connectors → "Add custom connector", paste the URL and sign in to StockAI. Claude Desktop shows it too, because connectors belong to your Claude account.',
          'In ChatGPT: add a custom MCP server with the URL and OAuth as the authentication (on some plans you turn on developer mode first).',
          'In Claude Code: `claude mcp add --transport http stockai https://app.stockai.es/api/v1/mcp`, then `/mcp` to sign in.',
          'The guide for each client, Cursor and VS Code included, is in [the developer documentation](/desarrolladores#mcp-conectar).',
        ] },
        { t: 'p', text: 'The server is stateless: no session to open, no connection to keep alive. It speaks the Streamable HTTP transport; requests go by `POST` and a `GET` answers `405` (there is nothing to stream). It accepts protocol revisions `2024-11-05`, `2025-03-26`, `2025-06-18` and `2025-11-25`.' },
        { t: 'h2', id: 'connect-desktop', text: 'Connecting Claude Desktop (or another stdio client)' },
        { t: 'steps', items: [
          'Create a key under [Automation](app:/automatizacion) → "API Keys" with a name such as "claude-desktop": "Read only" for an assistant that only looks things up, "Read and write" to let it make changes.',
          'Copy the file `mcp_server/stockai_mcp.py` from StockAI\'s source code to your computer. It is a single Python file with no dependencies: no `pip install` needed.',
          'Open your client\'s configuration (in Claude Desktop, the `claude_desktop_config.json` file) and add the block below with the file\'s absolute path.',
          'In `STOCKAI_URL` put your installation\'s root, **without** a trailing slash and **without** `/api/v1`: the script appends the path.',
          'Restart the client and ask it "what should I buy today?".',
        ] },
        { t: 'code', text: MCP_DESKTOP },
        { t: 'p', text: 'The script is only a pipe: it forwards each message to `/api/v1/mcp` and returns the answer. If the key is wrong or the installation does not answer, the client receives a readable message instead of hanging.' },
        { t: 'h2', id: 'by-hand', text: 'Trying it by hand' },
        { t: 'code', text: MCP_CURL },
        { t: 'note', tone: 'warn', text: 'An assistant connected to StockAI reads your stock, your costs and your suppliers, and that assistant\'s provider receives them. Treat the key or the connection like any credential and revoke it once it is no longer used.' },
      ],
    },

    'api-paso-a-paso/clientes-sdk': {
      title: 'Python and TypeScript clients',
      nav: 'Clients (SDK)',
      description:
        'Two single-file clients with no dependencies, generated from the API itself: how to install them, build the client, make calls and handle errors.',
      blocks: [
        { t: 'p', text: 'The clients are in StockAI\'s source code: `sdk/python/stockai_client.py` and `sdk/typescript/stockai-client.ts`. They are generated from the API\'s description, with one method per endpoint, and a test fails if they drift from it.' },
        { t: 'h2', id: 'install', text: 'Installing' },
        { t: 'dl', items: [
          ['Python', 'Copy `stockai_client.py` next to your code. It uses only the standard library: there is no package to install.'],
          ['TypeScript / JavaScript', 'Copy `stockai-client.ts` into your project. It uses `fetch`, so it works on Node 18+, Deno, Bun and browsers.'],
        ] },
        { t: 'h2', id: 'python', text: 'Python' },
        { t: 'code', text: SDK_PY },
        { t: 'h2', id: 'typescript', text: 'TypeScript' },
        { t: 'code', text: SDK_TS },
        { t: 'h2', id: 'conventions', text: 'How methods are named' },
        { t: 'ul', items: [
          'The name is the HTTP method plus the path: `GET /inventory/status` → `get_inventory_status`; `POST /purchase-orders/{po_log_id}/erp-reference` → `post_purchase_orders_po_log_id_erp_reference`. It is the same id as in the [/desarrolladores](/desarrolladores) reference.',
          'Path parameters come first, positional; query parameters by name (Python) or in an object (TypeScript).',
          'Every call returns the full envelope as the API sent it (`success`, `data`, `meta`); a file download returns the bytes.',
          'The constructor refuses a key that does not start with `sk_`. The default URL is `https://app.stockai.es`; for your own installation, pass it as the second argument.',
        ] },
        { t: 'h2', id: 'errors', text: 'Errors' },
        { t: 'p', text: 'A refused call throws `StockAIError` with the HTTP status (`status`), the `error_code`, the `error_params` and, when the API sent one, `retry_after` (Python) / `retryAfter` (TypeScript) in seconds. The clients do **not** retry on their own: apply the rules in [Limits and errors](/docs/api-paso-a-paso/limites-y-errores).' },
        { t: 'h2', id: 'raw', text: 'When a method is not enough' },
        { t: 'p', text: 'Both clients have a generic `request(method, path, ...)`. Use it for the routes that read the raw body, such as pushing rows to a sync profile or applying a profile document: the generated `post_inventory_sync_profiles_profile_id_ingest` and `post_inventory_sync_profiles_apply` methods take no body.' },
        { t: 'code', text: SDK_RAW },
      ],
    },

    'api-paso-a-paso/automatizaciones-sin-codigo': {
      title: 'No-code automations (n8n, Make, Zapier)',
      nav: 'No-code',
      description:
        'The n8n templates that ship with StockAI, how to import them and what each one does, and how to build the same flows in Make or Zapier.',
      blocks: [
        { t: 'p', text: 'With [webhooks](/docs/api-paso-a-paso/webhooks) and the API you can connect StockAI to Slack, Google Sheets, Jira or Google Drive without writing a program. StockAI ships three templates for **n8n**, in the `integrations/n8n/` folder of its source code.' },
        { t: 'h2', id: 'templates', text: 'The templates' },
        { t: 'table', head: ['File', 'What it does', 'Needs'], rows: [
          ['`order-approved-to-slack-and-sheets.json`', 'When an order is approved (`purchase_order.approved`), posts a message to a Slack channel and appends a row to a Google Sheet with order, warehouse, SKUs, units, value, approved amount, approver, event id and date.', 'A StockAI webhook, Slack and Google Sheets.'],
          ['`stockout-imminent-to-jira.json`', 'When a SKU enters stockout risk (`stockout.imminent`), creates a Jira issue: "Stockout risk: SKU at warehouse (N days of cover)".', 'A StockAI webhook and Jira.'],
          ['`drive-file-to-dataset.json`', 'When a new file lands in a Google Drive folder, downloads it and replaces the file of a StockAI sales source (`POST /api/v1/data-sources/{id}/file`). If StockAI refuses it, posts to Slack.', 'A write key, Google Drive and Slack.'],
        ] },
        { t: 'note', tone: 'warn', text: 'The templates are checked by automated tests (structure, only real endpoints and fields, no secrets, and the signature step run against real signatures), but their authors have not imported them into a live n8n. After importing, review every node.' },
        { t: 'h2', id: 'webhook-templates', text: 'Importing a webhook template' },
        { t: 'steps', items: [
          'In n8n, create a new workflow and import the JSON file into it (workflow menu → import from file).',
          'Open the first node, "StockAI webhook", and copy its **production** URL.',
          'In StockAI, open [Automation](app:/automatizacion) → "Automatic notices", press "Add webhook", paste that URL and tick **only** the template\'s event (`purchase_order.approved` or `stockout.imminent`). Save.',
          'Copy the "Webhook signing secret" (shown only once).',
          'In n8n, put that secret in the environment variable `STOCKAI_WEBHOOK_SECRET` and allow the crypto module with `NODE_FUNCTION_ALLOW_BUILTIN=crypto`.',
          'Pick your credentials and fill in the blanks: the Slack channel and the Sheet, or the Jira project and issue type.',
          'Activate the workflow and, in StockAI, press "Send test" on the webhook. Check "Deliveries" to see that it arrived.',
        ] },
        { t: 'note', tone: 'info', title: 'Do not remove the "Verify signature" node', text: 'It is the second node of every webhook template: it verifies each delivery\'s signature and age and drops repeats. Without it, anybody who knows the URL could trigger your workflow.' },
        { t: 'h2', id: 'drive-template', text: 'Importing the Google Drive template' },
        { t: 'steps', items: [
          'Find your sales source\'s id with `GET /data-sources` or under [My sales](app:/archivos).',
          'Import `drive-file-to-dataset.json` into n8n.',
          'In the "Replace the dataset" node, replace `REPLACE_WITH_DATA_SOURCE_ID` with that id. If your StockAI is not `app.stockai.es`, change the domain too.',
          'Create an n8n "Header Auth" credential named `Authorization` with value `Bearer sk_live_...` (a **write** key) and assign it to that node.',
          'Pick the Drive folder in the first node and the Slack channel in "Say it failed".',
          'Activate the workflow and drop a file in the folder. The source keeps its column mapping, and if the session has a schedule, StockAI retrains on its own.',
        ] },
        { t: 'h2', id: 'make-zapier', text: 'Make and Zapier' },
        { t: 'p', text: 'Make and Zapier do not import a file from us, so the same flow is built with their generic modules:' },
        { t: 'dl', items: [
          ['Receiving a StockAI event', 'Make: "Custom webhook". Zapier: "Catch Hook". Paste its URL when you create the webhook in StockAI.'],
          ['Verifying the signature', 'Needs code. In Zapier, a "Code by Zapier" step with the recipe below; in Make, a module that computes HMAC-SHA256.'],
          ['Calling StockAI', 'Make: "HTTP > Make a request". Zapier: "Webhooks by Zapier > Custom Request". URL `https://app.stockai.es/api/v1/<path>`, header `Authorization: Bearer <key>` (a write key for POST/PATCH/DELETE). A file goes as `multipart/form-data` with the field `file`.'],
        ] },
        { t: 'code', text: ZAPIER_VERIFY },
        { t: 'p', text: 'Mind: the code step must receive the delivery\'s **raw** body, exactly as it arrived. If the tool has already parsed it as JSON and rebuilds it, the signature will not match.' },
        { t: 'note', tone: 'info', text: 'There is no StockAI app in the Make or Zapier catalogues: it needs each vendor\'s review. It will be built when a customer asks for it.' },
      ],
    },
  },
}
