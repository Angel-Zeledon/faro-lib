# Online-store connectors (beta)

Shopify, MercadoLibre and Tiendanube. A distributor that sells online gets its sales
(and, if it asks, its stock) in StockAI with nobody uploading. Read-only: nothing is
ever written to the store.

**Status: built against each vendor's official documentation and contract-tested on
the documented example payloads. Never run against a live store.** The first real
connection is the verification. The screen labels it Beta.

## Where
Datos > Nueva fuente de datos > **Tienda en línea** (next to "Subir archivo" and
"Base de datos"). Backend: `backend/commerce/`, routes `/api/v1/commerce/*`
(internal tag: not callable with an API key).

## How a connection works
1. **Connect.** Shopify: the merchant creates a custom app in their own admin and
   pastes the shop domain and the Admin API token (no StockAI-side app).
   MercadoLibre / Tiendanube: an OAuth redirect through an app the installation
   operator registered (`MERCADOLIBRE_CLIENT_ID/SECRET`, `TIENDANUBE_CLIENT_ID/SECRET`,
   off by default; the screen says which setting is missing). The `state` is
   single-use and bound to the starting browser by a cookie.
2. **Probar conexión**: staged domain, credentials, permissions, sample read; a failed
   stage is named in words. A pass is required before anything syncs.
3. **Vista previa**: what a sync would bring (rows, SKUs, dates, what could not be
   used). Writes nothing.
4. **Primera sincronización** creates ONE sales dataset (one row per order line:
   `date, sku, quantity, unit_price, order_id, channel`). Later runs re-read the last
   `window_days` and swap them in (`sales_sync`'s own `replace_window`, shrink rule
   and re-forecast wake), so a cancelled order disappears.
5. **Stock (opt-in)** goes through the inventory sync's push path: a push profile,
   dry-run before enabled, full snapshot per run through the safety brake. A SKU the
   store does not list is never zeroed.

## What each connector reads
| | Sales | Stock |
|---|---|---|
| Shopify (Admin GraphQL 2025-10) | `orders` (cursor), line items with SKU; cancelled orders skipped | `inventoryItems` > `inventoryLevels` > `available`, summed over active locations; untracked skipped |
| MercadoLibre | `orders/search` (offset, 7-day chunks), `order_items`; cancelled / invalid / unpaid skipped | seller's active listings (`items/search`, scan past 1000) + `items` multiget, variations by SKU |
| Tiendanube | `orders` (Link-header paging), `products`; cancelled skipped | `products[].variants[].stock`; `stock_management` off (infinite) reported |

Rate limits: Shopify cost bucket (waits for the bucket, retries THROTTLED), HTTP 429
`Retry-After` everywhere. MercadoLibre tokens last 6 h; the single-use refresh token is
stored encrypted before the run goes on. Credentials are Fernet-encrypted
(`datasources/secrets.py`) and never returned by the API.

## What it never invents
A line or variant with no SKU is counted, named in the report and left out. Stock that
is unlimited or untracked is reported, not turned into a number. An empty answer is
never applied: an emptied sales window fails with `sales_sync_window_shrank`
(history stays); an empty stock read is held (`commerce_stock_empty`).

## Invisible without use
New table `commerce_connections` (cascades from tenants, listed for erasure; exported
without credentials), a worker loop that finds nothing due, a new tab in the new-source
panel. No existing table changes. A company that connects nothing sees today's product.

## Known limits
- Shopify returns only 60 days of orders without `read_all_orders`; the probe says so.
- Refunds and partial returns are not netted out of sales.
- Shopify stock is one total per SKU (all active locations); no per-warehouse mapping.
- The scheduled-retrain "refresh first" hook (`refresh_for_schedule`) only knows
  database syncs; a store dataset refreshes on its own interval.
- A held stock snapshot is resolved on the inventory-sync screen.
