# Data contract v2 and the implementation experience

**Status:** design spec for roadmap Wave B0 (`docs/plans/2026-12-13-supply-chain-roadmap.md`). Written 2026-12-14.
**Owner decision it implements (2026-12-13):** "si alguien quiere esta app debe sacar el tiempo completo para configurar
todo bien y subir los datos necesarios". The upload structure may change. Real accounts go through an implementation.
Defaults survive only as visible, labelled assumptions. Old files keep working, mapped onto v2 with their gaps listed. The 24 h
trial keeps its quick path.
**Language:** English. Spanish appears only in proposed user-facing headers and messages, which ship through the i18n
catalogues (`Frontend/src/i18n/translations.ts`). The backend returns codes and params, never Spanish strings.

---

## 0. Decisions in one page

| # | Decision | Why |
|---|---|---|
| D1 | **One entity per file, table or sync target.** There are 23 entities (§3), each with a stable English column id, one canonical Spanish header and a list of fuzzy aliases. A ZIP *implementation bundle* can carry several entities with a `manifest.json`. | Netstock, Slimstock and GMDH all use one file per object, for example Netstock's `location/supplier/master/stock/sales/po/co/transfer/bom/supersessions.csv` set. Mixed files such as today's stock file (item + stock + supplier + policy on one row) are why values get lost or land in the wrong place. |
| D2 | **Every load is a *load* row** with a manifest: `contract_version`, entity, mode, scope, window, the answers to the questions, and the recipe used. Loads are idempotent: re-sending the same load changes nothing. | Recurring feeds today don't re-apply the guided recipe (T-4), and append is last-wins (T-2). |
| D3 | **Five load modes, each fixed per entity** (§4.2): `master_upsert`, `snapshot_replace`, `window_replace`, `document_upsert` (with open-book semantics) and `set_replace`. Rows are never deleted, only deactivated or closed. | Explicit replace/append semantics per entity and window. |
| D4 | **Sales are a ledger, not a dataset file.** They're stored as a tenant-level partitioned parquet ledger at daily grain with a document dedupe. Invoice lines are **summed**, credit notes net by default, and gross and returns are kept apart. Training datasets are *materialised* from the ledger. | Invoice-level data, multiple feeds and window replace can't be done safely on a single CSV per dataset. |
| D5 | **Flow type is declared per load and never guessed** (`sale`, `dispatch`, `consumption`, `transfer`, `internal_use`). What counts as demand depends on the profile and the item (§4.4). | A plant's dispatches are demand. A CEDIS's dispatches to its own stores are not. Wave A T4 found this silent choice. |
| D6 | **Questions block the load, not the product.** `ask` pauses only that load. Answers are stored in the recipe and replayed by recurring feeds. A changed header signature asks again. | "Nothing silently guessed" plus recurring feeds that keep working. |
| D7 | **Codes are keys, names are labels.** Locations, suppliers and customers gain a `code`. Matching uses one normaliser (trim, NFC, casefold, accents, legal suffixes). Item codes are always text. | T-3 (leading zeros), T-5 and T-6 (name matching). |
| D8 | **Every assumed value carries provenance.** The vocabulary is `file / sync / user / rule / learned / derived / preset / default`. `preset` and `default` are *assumptions*. `derived` is computed from the company's own data and is labelled as such. | "Defaults only as visible, labelled assumptions." |
| D9 | **The readiness score is weighted by impact on numbers and money**, not by row count. Each assumption gets a money *exposure* (how much the suggested purchase moves between plausible bounds). The "next best step" is the largest exposure. | Owner: "which numbers still use assumptions and how much each one moves the result". |
| D10 | **Big files are worker jobs.** Uploads are streamed to disk and parsed in 200,000-row chunks to typed parquet staging. There's no 400k row cap and no synchronous parse in the API. The preview reads ≤ 2,000 rows. | T-1, T-9. |
| D11 | **ERP sync parity.** `inventory_sync`, `sales_sync`, inbound email, file drop and the API push all produce contract rows with the same ids, and all go through the same validation and the same apply code. | One contract, many transports. |
| D12 | **No gates.** The score and checklist never block a feature. They show what is assumed. Ceilings in `backend/entitlements/plans.py` are unchanged. | CLAUDE.md "no feature gates" stands. |

---

## 1. Principles

1. **One entity per file/table.** A file declares (or is asked) which entity it carries. A file with columns from
   several entities is accepted only through a **v1 adapter** (§8.1), which splits it and lists what it lacked.
2. **Stable column ids.** Each column has an `id` (English snake_case, used by the API, ERP presets and DB mapping), one
   canonical Spanish header `es` (used by the Spanish templates), and `aliases` (accent- and case-blind, used for ERP
   exports). `id` and `es` are exact matches with no fuzzy step. Aliases resolve deterministically in registry order. An
   alias that matches two columns is an `ask`. Every alias in today's tables (`stock_import._ALIASES`,
   `bulk_import._SUPPLIER_ALIASES`/`_PO_ALIASES`, profiler hints) is kept.
3. **Versioning.** `contract_version` is `MAJOR.MINOR` and starts at `2.0`. A minor version adds only optional columns or
   entities. A major version may rename, and keeps the previous major's alias map forever. Each load stores the version it
   was parsed with. The API path is `/contract/v2/...`. Files without a manifest are matched to the newest 2.x.
   Undetectable files fall back to v1 adapters.
4. **Idempotent loads with explicit semantics.** Each entity has exactly one load mode (§4.2), a dedupe key and a scope.
   Loading the same file twice yields the same state and a `no_changes` report.
5. **Nothing dropped silently.** Every load satisfies
   `rows_in = rows_applied + rows_merged + rows_rejected + rows_filtered`, and this is asserted in tests. Rejected and merged rows
   are downloadable with the reason (§5.5). Filtered rows are ones the recipe explicitly excludes, for example a warehouse
   the company said not to plan. They are counted and listed by rule.
6. **Every assumption is labelled.** When a value is absent, the contract names the substitute and its provenance. Planning
   screens badge it, and the readiness score counts it. There is never a silent `NOT NULL DEFAULT` that looks like data. This
   generalises Wave A T1, where σ_L stopped being a silent 3.
7. **Profile-aware, never gated.** Requirement levels differ per profile (distribute **D**, retail **R**, manufacture **M**,
   combinable: a column's level is the strongest of the declared profiles). A missing "required" input lowers the score
   and shows an assumption. It never hides a screen.
8. **ERP-sync parity.** A sync profile is a recipe whose output columns are contract ids. Presets
   (`backend/inventory_sync/presets.py`) emit contract ids. There's one validation path, one apply path and one load log.
9. **Maths stays in `ForecastingCore`.** Parsing rules for numbers, dates and weekdays, the entity registry, aggregation
   rules and the exposure maths live in `ForecastingCore/forecasting_core/contract/` and `.../policy/`. Orchestration, DB writes
   and jobs live in `backend/contract/`. pandas/pyarrow stay inside `backend/dataframes/` and the worker.
10. **Modules extend the contract and never alter core entities.** A module (`plant`, `retail`, `distributor`) registers
    its entities (E18, E19, E22, E23) through its `ModuleManifest` (roadmap B3) and writes only its own tables. Core columns
    that a module's file happens to carry, such as shelf capacity in an assortment file, are routed to the core entity by the
    core loader.

---

## 2. Shared conventions

### 2.1 Notation in the entity tables

- **Levels per profile `D R M`:** `K` = key (a row without it is rejected). `R` = required for the profile's numbers (if absent,
  a labelled substitute is used and the score is penalised). `r` = recommended (score credit). `o` = optional. `–` = not
  applicable.
- **Calculation tags (`feeds`):**
  - `SIG`: the semáforo signal
  - `POS`: inventory position, time-phased in C1
  - `SS`: safety stock
  - `ROP`: reorder point
  - `QTY`: order quantity and rounding
  - `FC`: forecast target or feature
  - `CENS`: stockout and censored-demand detection
  - `LT`: lead-time learning
  - `MRP`: dependent demand
  - `DRP`: distribution requirements
  - `CAP`: capacity/RCCP
  - `VAL`: valuation and money weighting
  - `ALLOC`: allocation
  - `KPI`: reporting
- **Today:** the current column/table/file it maps from. `new` = does not exist yet.

### 2.2 Types and accepted formats (LatAm)

| Type | Accepted | Rules |
|---|---|---|
| `code` | any text ≤ 200 chars | Read as **text in every path** (CSV, xlsx, guided, sync). Numeric-looking codes keep leading zeros. Trimmed, NFC, invisible characters removed (`inventory_sync/fields.clean_text`). Case preserved. Two codes that differ only in case → `ask` (merge or keep). |
| `text` | ≤ 500 chars (notes ≤ 2,000) | NUL byte → row rejected by name (as today). |
| `date` | `2026-11-30`, `30/11/2026`, `30-11-2026`, `30.11.2026`, `11/30/2026`, `20261130` (SAP), Excel serial (typed cells auto, numeric text `ask`), datetime (truncated to the local date in the tenant timezone) | Ambiguous day/month → `ask` once per load source, stored in the recipe. Range 2000-01-01 … today + 365 (transactional history: ≤ today). |
| `number` | `1234.56`, `1234,56`, `1.234,56`, `1,234.56`, `1 234,56` (space or NBSP thousands), currency symbols stripped (`$ ₡ S/ Q L RD$ Bs U$S`), negatives `-5`, `(5)`, `5-` (SAP trailing minus) | Decimal comma auto when unambiguous. Pure `1.250`-style columns → `ask` (`dot_is_ambiguous` generalised to every quantity column, closes T-4). |
| `qty` | `number` plus a UoM | Converted to the item's `stock_uom` through E02. A column without a declared UoM → `ask` when the item has more than one UoM. |
| `money` | `number` plus currency | Currency comes from a currency column, the entity's currency (supplier), or the tenant currency (labelled `derived`). |
| `pct` | `15%`, `15`, `0.15` | With `%` → /100. Values in (1, 100] without `%` → percent. Values ≤ 1 without `%` in a column whose other values are > 1 → `ask`. |
| `bool` | `sí si s x 1 true verdadero yes y` / `no n 0 false falso` / empty | Empty = absent (not false). |
| `weekdays` | `lun,jue`, `L J`, `lunes y jueves`, `1,4` (ISO Mon=1), `mon,thu` | Parsed into a 7-bit set. Anything unparseable → row warn. |
| `enum` | the listed values plus Spanish aliases | Unknown value → row warn with the allowed list. |

### 2.3 Identifier normalisation (one helper, D7)

`normalise_key(s)` = clean_text → strip → collapse spaces → casefold → strip accents → for **names only** also drop
punctuation and trailing legal suffixes (`s.a.`, `sa`, `s.a. de c.v.`, `sas`, `ltda`, `s.r.l.`, `cia`, `inc`). It's used for
location, supplier and customer matching, and for store→location in sales. It replaces `lower().strip()` in
`backend/inventory/service.py:3397-3404,3653-3656` and the exact-LOWER lookups in `warehouse_service.py:69-74` and
`stock_defaults_service.py:256,297`. It reuses Wave A T1/T7's helper if that has landed. `inventory_sync/masters.py` already
does the same for codes and moves to this helper. Collisions (two different names, one key) → `ask`.

### 2.4 Provenance vocabulary (extends `backend/inventory/defaults.py`)

`user` (typed in the app) · `file` (contract load) · `sync` (ERP sync) · `rule` (today's `supplier_rule`: a
supplier/category/global/location-role rule the company set; the scope travels alongside) · `learned` (from the company's
receptions or history) · `derived` (computed from other company data in the contract, e.g. `expected_date = order_date + L`)
· `preset` (business-profile preset, roadmap B4) · `default` (system assumption).
`ASSUMED_SOURCES = {preset, default}`. `derived` counts as half-credit when the input it was derived from is itself assumed.
Policy *decisions* (service level, review period) become `user` when an admin confirms a preset on the checklist. A
decision is not missing data.

---

## 3. Entity catalogue

### 3.0 Overview

| # | Entity (`id` / Spanish file name) | D | R | M | Mode | Owner / table | Today |
|---|---|---|---|---|---|---|---|
| E01 | `items` / productos | R | R | R | master_upsert | core, new `items` | inside `inventory_stock` (03 file) |
| E02 | `item_uoms` / unidades | o | r | R | master_upsert | core, new `item_uoms` | none (T-7) |
| E03 | `locations` / ubicaciones | R | R | R | master_upsert | core `warehouses` + cols | `warehouses` (name only) |
| E04 | `calendars` / calendarios | o | r | r | window_replace (year) | core, new `location_calendars` | `calendar_catalog.py` (events only) |
| E05 | `suppliers` / proveedores | R | R | R | master_upsert | core `suppliers` + cols | 02 file, `suppliers` |
| E06 | `item_suppliers` / productos_proveedores | R | R | R | master_upsert | core `sku_suppliers` + cols | API only, ignored by semáforo |
| E07 | `price_breaks` / escalas_precio | o | o | o | set_replace (item×supplier) | core `supplier_price_breaks` | API only |
| E08 | `item_location_policy` / politicas | r | R | r | master_upsert | core `inventory_stock` policy cols | 03 file (min, LT, MOQ) |
| E09 | `customers` / clientes | r | o | r | master_upsert | core, new `customers` | free text in 4 tables |
| E10 | `sales` / ventas | R | R | R | window_replace | core sales ledger (parquet) | dataset files per session |
| E11 | `inventory` / inventario | R | R | R | snapshot_replace | core `inventory_stock`, `inventory_snapshots`, `inventory_lots` | 03 file, lots API |
| E12 | `supply_orders` / ordenes_abiertas | R | R | R | document_upsert | core `inventory_po_log/items` + cols | 04 file (no dates) |
| E13 | `receptions` / recepciones | r | r | r | document_upsert | core, new `reception_history` → `supplier_lead_time_obs` | in-app only |
| E14 | `customer_orders` / pedidos_clientes | r | o | r | document_upsert | core `committed_demand` + cols | 05 file |
| E15 | `transfers` / traslados | o | R | o | document_upsert | core `inventory_transfer_log/items` | in-app only |
| E16 | `lanes` / rutas_y_horarios | o | R | o | master_upsert | core `transfer_lanes` + cols | API, default 1 day/free |
| E17 | `bom` / lista_materiales | o (kits) | – | R | set_replace (parent) | core `bom_items` + cols | API/UI only |
| E18 | `resources` / recursos_produccion | – | – | r | master_upsert | module `plant` | none |
| E19 | `routings` / rutas_produccion | – | – | R | set_replace (item×location) | module `plant` | none |
| E20 | `promotions` / promociones | o | r | o | set_replace (promo) | core `promotions` | UI/API only |
| E21 | `supersessions` / reemplazos | o | o | o | master_upsert | core, new `item_supersessions` | none (analogies only) |
| E22 | `store_assortment` / surtido_tiendas | – | r | – | set_replace (store) | module `retail` (+ routes to E08) | none |
| E23 | `landed_cost_profiles` / costos_importacion | o (r importers) | – | o | master_upsert | module `distributor` | none (FX per PO line) |

**Dependency order of loading:**

1. E03, E04, E05, E09
2. E01, E02
3. E06, E07, E08, E16, E17, E18, E19, E21, E22, E23
4. E11
5. E10
6. E12, E13, E14, E15, E20

A transactional row that references an unknown master code is handled as §5.3 `contract.ask.unknown_reference`.
When **no master has ever been loaded** (the v1/trial path), unknown items are auto-created with name = code
(`info`, provenance `derived`).

### E01 `items` (productos). Key `item_code`

What it's for: the product master. It's one row per item, not per warehouse. Today, item attributes are duplicated on every
`inventory_stock` row (sku×warehouse) and conflict silently between warehouses. **Migration:** a new `items` table becomes the
source of truth. Until readers are refactored, the loader **dual-writes** the attributes onto each `inventory_stock` row of
that item. Existing per-warehouse disagreements are reported once at migration (`contract.migration.item_attr_conflict`), and
the most frequent non-null value wins.

| column (`es`) | type·unit | D R M | if absent → (provenance) | validation | feeds | today |
|---|---|---|---|---|---|---|
| `item_code` (codigo_producto) | code | K K K | — | unique per load (duplicates merged field-wise, counted) | all joins | `inventory_stock.sku`; aliases of `stock_import` `sku` |
| `item_name` (nombre_producto) | text | R R R | `item_code` (`derived`) | — | display | `display_name` |
| `category` (categoria) | text | r r r | "Sin categoría" (`default`) | — | rule cascade, ABC/XYZ, KPI | `category` |
| `family` (familia) | text | o o r | — | — | S&OP families, MinT reconciliation (C3) | `family` |
| `brand` (marca) | text | o r o | — | — | KPI, analogs | `brand` |
| `product_type` (tipo_producto) | enum `finished_good, raw_material, component, packaging, kit` (aliases: producto terminado, mercadería/reventa → finished_good, materia prima, insumo, empaque) | o o R | `finished_good`; `raw_material` if only ever a BOM child (`derived`) | — | MRP (who explodes, who gets dependent demand), purchase signals for raw materials (D1) | `product_type` (API only) |
| `stock_uom` (unidad_inventario) | code | R R R | `unidad` (`default`) | must be a catalogue unit or appear in E02 | every quantity is normalised to it | `unit_of_measure` (label only) |
| `barcode` (codigo_barras) | code | o r o | — | GTIN-8/12/13/14 check digit → warn | POS matching (R) | `barcode` |
| `case_qty` (unidades_por_caja) | number (stock units) | r r o | none → handling multiple 1 (`default`) | > 0 | store/transfer rounding (QTY) | `case_pack` (purchase pack moves to E06 `pack_size`) |
| `unit_volume_m3`, `unit_weight_kg` (volumen_m3, peso_kg) | number | o o o | — | > 0 | container/truck fill (C2) | same |
| `shelf_life_days` (vida_util_dias) | int days | r* r r | none = "sin vencimiento declarado" (`default`) | 1–3650 | usable stock (T8), expiry risk, QTY cap | same |
| `standard_cost` (costo_estandar) | money / stock unit | r r R | primary E06 cost converted (`derived`); else **missing, never invented** | ≥ 0; 0 → warn | VAL, money weighting, MILP | `unit_cost` |
| `list_price` (precio_venta) | money | o r o | average net price from E10 (`derived`) | ≥ 0 | margin KPI, GMROI, price feature | `sale_price` |
| `lifecycle_status` (estado) | enum `active, new, phase_out, discontinued` | r r r | `active` (`default`) | — | SIG (discontinued: never order), FC fallback for `new` | new |
| `launch_date` (fecha_lanzamiento) | date | o r o | first sale in E10 (`derived`) | — | FC (left-censored history), new-item logic | new |
| `abc_class` (clase_abc) | enum A/B/C | o o o | computed (`learned`) | — | service class (C5) | new (computed only) |
| `hs_code` (partida_arancelaria) | code | o – – | — | — | duty in landed cost (E23) | new |

`*` = R for **D** when the tenant declares perishables, and asked once on the checklist: "¿Vendes productos con vencimiento?"

### E02 `item_uoms` (unidades). Key `(item_code, uom)`

What it's for: buy in cases, sell in units or kg, consume in grams. Universal conversions (kg↔g, l↔ml, docena=12) are
built in and are exact, not assumptions.

| column | type | D R M | if absent | validation | feeds | today |
|---|---|---|---|---|---|---|
| `item_code` | code | K K K | — | item exists | — | new |
| `uom` (unidad) | code | K K K | — | ≠ stock_uom | — | new |
| `factor` (factor_a_unidad_inventario) | number | K K K | — | > 0; stock units in 1 `uom` (caja = 12) | quantity normalisation everywhere | new |
| `use` (uso) | enum set `purchase, sales, transfer, production` | r r r | `purchase` | — | default UoM for that flow | new |
| `is_default` (predeterminada) | bool | o o o | first row per use | one per (item, use) | — | new |

A quantity in a UoM with no conversion → that row is rejected (`contract.row.no_uom_conversion`). It is never read as base
units.

### E03 `locations` (ubicaciones). Key `location_code`

**Migration:** `warehouses` gains `code` (unique per tenant, backfilled = `name`), `role`, `parent_code`, `calendar_code`,
`receives_from_suppliers`, `open_date`, `close_date`, `active`, `region`, `city`. Stock, POs and transfers keep keying by
warehouse **name** internally, and the loader resolves code → name. Renaming a code later keeps the name, as `inventory_sync/masters.py` already does.

| column | type | D R M | if absent | validation | feeds | today |
|---|---|---|---|---|---|---|
| `location_code` (codigo_ubicacion) | code | K K K | single-location tenant: `principal` (`preset`) | normalised unique | every per-location number | `warehouses.name` |
| `location_name` (nombre_ubicacion) | text | r r r | = code | — | display | `name` |
| `role` (rol) | enum `cedis, warehouse, store, plant` (aliases CEDIS/centro de distribución, bodega/almacén, tienda/sucursal/PDV, planta/fábrica) | r R R | D: `warehouse`; R: `store`, or `cedis` if it has children; M: `plant` if it has resources (`preset`) | — | DRP topology, presets, KPI set (B2/B4) | new |
| `parent_code` (abastecida_por) | code | o R r | none = supplied directly (`default`) | exists; **no cycles (block)** | DRP, default `supply_type=transfer` | new |
| `receives_from_suppliers` (recibe_de_proveedores) | bool | o r o | true except `store` (`preset`) | — | supply_type default | new |
| `calendar_code` (calendario) | code | o r r | country holiday catalogue (`preset`) | exists in E04 | schedules, capacity | new |
| `legal_entity` (razon_social) | text | o o o | — | — | transfer approvals | `legal_entity` |
| `open_date` / `close_date` (apertura/cierre) | date | o r o | — | close ≥ open | new-store FC; no orders after close | new |
| `region`, `city` | text | o r o | — | — | store clusters (D2) | new |
| `active` (activa) | bool | r r r | true | — | planning scope | new |
| `demand_share_pct` (participacion_demanda) | pct | o – – | learned share (B2) | 0–100 | legacy split when sales have no location | `demand_share` (deprecated) |

### E04 `calendars` (calendarios). Key `(calendar_code, date)`

`calendar_code` K · `date` K · `day_kind` (tipo_dia: `working, holiday, closed, half_day`) K · `note` o.
If absent, the country holiday catalogue applies, Sunday is closed for stores and Saturday–Sunday for plants (`preset`).
Feeds: order and delivery day shifting (E16), capacity hours (CAP), holiday features (FC). Today: `calendar_catalog.py`
holds demand *events* (`co_quincena_15`), not working calendars. Both stay.

### E05 `suppliers` (proveedores). Key `supplier_code`

**Migration:** *(amended 2026-12-14, Wave B plan review C4)* `supplier_code` is stored in a new column `suppliers.code`
with `code_source` (`derived|file|sync|user`); existing suppliers are backfilled with the normalised name as `derived`.
`suppliers.erp_code` stays the vendor number the ERP uses (PO ERP feed) and is **never** backfilled or derived; a file may set
it through an optional `erp_code` column. Matching moves from `LOWER(name)` to `code`, then `erp_code`, then normalised name
(closes T-6). New columns: `currency`, `country`, `incoterm`, `order_weekdays`,
`lead_time_pinned`, `container_type`, `landed_cost_profile_code`, `over_delivery_tolerance_pct` (T8), `active`.

| column | type | D R M | if absent | validation | feeds | today (02 header → v2) |
|---|---|---|---|---|---|---|
| `supplier_code` (codigo_proveedor) | code | K K K | normalised name (`derived`, info "sin código") | — | key | — (new `code`; amended 2026-12-14) |
| `erp_code` (codigo_erp) | code | o o o | — (never derived) | — | PO ERP feed | `erp_code` |
| `supplier_name` (nombre_proveedor) | text | R R R | — | normalised-name collision → ask | display, matching | `nombre`→`name` |
| `tax_id` (identificacion_fiscal) | text | o o o | — | — | e-invoices | `tax_id` |
| `email`, `phone`, `whatsapp` | text | r r r | — | email format | PO sending | same |
| `currency` (moneda) | ISO 4217 | r o r | tenant currency (`default`) | ISO list; "pesos" alone → ask country | VAL, FX, landed cost | new |
| `country` (pais) | ISO 3166 | o o o | tenant country | — | import flag | new |
| `incoterm` | enum Incoterms 2020 | o – o | — | — | landed cost (E23) | new |
| `lead_time_days` (dias_entrega) | int, calendar days order→available | R R r | 15 (`default`, `DEFAULT_LEAD_TIME_DAYS`) | 1–365 | ROP, SS, POS, SIG | `tiempo de entrega` |
| `lead_time_std_days` (variabilidad_entrega_dias) | number | r r r | learned from ≥ 3 receptions, else 0.2·L (`default`, T1) | ≥ 0; > L → warn | SS (σ_L) | `desviacion entrega` |
| `lead_time_pinned` (tiempo_contractual) | bool | o o o | false | — | the declared L beats the learned one (B1) | new |
| `order_weekdays` (dias_pedido) | weekdays | r r o | any day (`default`) | — | review period, order calendar (C2) | new (in `notas` today) |
| `review_period_days` (dias_entre_pedidos) | int | r r r | gap of `order_weekdays`, else 7 (`default`) | 1–90 | SS/ROP (R+L), QTY | `dias entre pedidos` |
| `min_order_value` (pedido_minimo_monto) | money (supplier currency) | r o o | none = no constraint (`default`) | ≥ 0 | QTY (C2), MILP | same |
| `min_order_units` (pedido_minimo_unidades) | number | o o o | — | ≥ 0 | QTY | same |
| `shipment_capacity_m3` / `_kg` (capacidad_envio_m3/kg) | number | o o o | — | > 0 | container fill | same |
| `container_type` (tipo_contenedor) | enum `20, 40, 40HC, truck` | o – o | — | — | container builder (C2) | new |
| `shipment_cost` (costo_flete) | money | o o o | — | ≥ 0 | QTY economics | same |
| `payment_terms_days` / `payment_terms` | int / text | o o o | — | — | cash calendar | same |
| `landed_cost_profile_code` (perfil_costo_importacion) | code | o – o | FOB × FX (`default`) | exists in E23 | landed cost | new |
| `over_delivery_tolerance_pct` (tolerancia_sobreentrega) | pct | o o o | 0 (`default`) | 0–100 | receptions | new (T8) |
| `active` (activo) | bool | r r r | true | — | — | `active` |
| `notes` (notas) | text | o o o | — | never parsed into numbers; hints → info `contract.info.constraint_in_notes` | — | `notas` |

### E06 `item_suppliers` (productos_proveedores). Key `(item_code, supplier_code)`

What it's for: cost, pack, MOQ and lead time per item×supplier, plus primary/alternate. Today `sku_suppliers` exists but the
semáforo ignores it (`supplier_service.py:534,605-620`). B1 makes the cascade read it. **Migration:** the v1 stock file's
`supplier`, `unit_cost`, `moq` and `case_pack` feed this entity (§8.1). New columns: `supplier_item_code`, `purchase_uom`,
`pack_size`, `pallet_qty`, `layer_qty`, `lead_time_std_days`, `share_pct`, `priority`, `valid_from`, `valid_to`.

| column | type | D R M | if absent | validation | feeds | today |
|---|---|---|---|---|---|---|
| `item_code`, `supplier_code` | code | K K K | — | both exist | — | `sku`, `supplier_id` |
| `is_primary` (principal) | bool | R R R | the only supplier → true (`derived`); several and none primary → ask | exactly one per item (per location if `location_code` is given) | which supplier plans the item | `is_primary` |
| `priority` (prioridad) | int | o o o | primary = 1 | — | alternate suggestion (C1) | new |
| `supplier_item_code` (codigo_en_proveedor) | code | o o o | — | — | PO document | new |
| `unit_cost` (costo_compra) | money per `purchase_uom` | R r R | `standard_cost` (`derived`), else missing | ≥ 0 | QTY value, MOQ value, VAL | `unit_cost` |
| `currency` (moneda) | ISO 4217 | r o r | supplier currency (`derived`) | — | FX | `currency` |
| `purchase_uom` (unidad_compra) | code | r r r | `stock_uom` | conversion in E02 | QTY, PO | new |
| `pack_size` (multiplo_compra) | number (stock units) | r R r | `items.case_qty` (`derived`), else 1 (`default`) | > 0 | QTY rounding | `inventory_stock.case_pack` |
| `moq` (pedido_minimo) | number (stock units) | r r r | supplier `min_order_units`, else 1 (`default`) | ≥ pack_size; not a multiple → warn | QTY | `moq` (both tables) |
| `pallet_qty`, `layer_qty` (unidades_por_tarima/cama) | number | o o o | — | multiple of pack | QTY (C2) | new |
| `lead_time_days` (dias_entrega) | int | o o o | supplier L (`rule`) | 1–365 | ROP | `lead_time_days` (unused today) |
| `lead_time_std_days` | number | o o o | supplier σ_L | ≥ 0 | SS (C5) | new |
| `share_pct` (reparto) | pct | o o o | primary 100 % | Σ ≤ 100 per item | multi-sourcing split | new |
| `location_code` | code | o o o | all locations | exists | per-location sourcing | new |
| `valid_from` / `valid_to` | date | o o o | open | — | cost validity | new |

### E07 `price_breaks` (escalas_precio). Key `(item_code, supplier_code, min_qty, valid_from)`

`item_code` K, `supplier_code` K, `min_qty` K (stock units), `unit_price` K (money per stock unit), `currency` r,
`valid_from`/`valid_to` o. Mode `set_replace` per (item, supplier). Feeds QTY (price-break evaluation,
`price_break_service.py`). Today: `supplier_price_breaks`, API only.

### E08 `item_location_policy` (politicas). Key `(item_code, location_code)`

What it's for: per item×location planning decisions. It maps onto `inventory_stock` columns, since that table is already sku×warehouse.
New columns: `supply_type`, `source_code`, `planning_status`, `display_min_qty`, `max_qty`, `review_period_days`,
`safety_stock_qty`, `safety_stock_days`. All are resolved by B1's `ParamResolver` with scope SKU×location first.

| column | type | D R M | if absent | validation | feeds | today |
|---|---|---|---|---|---|---|
| `item_code`, `location_code` | code | K K K | — | exist | — | `sku`, `warehouse` |
| `supply_type` (tipo_abastecimiento) | enum `buy, make, transfer` (compra, fabricación, traslado) | r R R | `transfer` if the location has a parent and doesn't receive from suppliers; `make` if a routing exists there; else `buy` (`derived`/`preset`) | consistent with `source_code` | which supply source plans the item (B2/B3) | new |
| `source_code` (abastecido_desde) | code (supplier or location) | o r o | primary supplier / parent location (`derived`) | exists | DRP, PO routing | new |
| `planning_status` (planificar) | enum `plan, do_not_reorder, phase_out, not_stocked` | r r r | `plan` | — | SIG (no order), DRP scope | new |
| `service_level` (nivel_servicio) | pct | r R r | ABC×XYZ class rule (C5), else 95 % (`default`) | 50–99.9 | SS (z) | `service_level` (+`_set_by`) |
| `min_qty` (stock_minimo) | qty | o o o | — | ≥ 0 | ROP floor | `min_stock` |
| `display_min_qty` (minimo_exhibicion) | qty | – R – | 0 (`default`) | ≥ 0 | ROP floor at store (retail preset B4) | new |
| `max_qty` (stock_maximo / capacidad_estante) | qty | o r o | none | ≥ min | QTY cap | new |
| `review_period_days` (dias_revision) | int | o r o | lane/supplier (`rule`) | 1–90 | SS, QTY | new at this scope |
| `lead_time_days` (dias_entrega) | int | o o o | E06 → E05 (`rule`) | 1–365 | ROP | `lead_time_days` (+`_set_by`) |
| `moq` (pedido_minimo) | qty | o o o | E06 | ≥ 0 | QTY | `moq` (+`_set_by`) |
| `safety_stock_qty` / `safety_stock_days` (stock_seguridad / dias_seguridad) | qty / int | o o o | computed | at most one of the two | SS pin | new |

### E09 `customers` (clientes). Key `customer_code`

A new `customers` table. It replaces the free-text customer in `committed_demand`, `recurring_delivery_schedules`,
`supply_contracts` and `allocation_customer_priorities.customer_key`. Those columns stay, and a `customer_code` is added and
backfilled by normalised name.

`customer_code` (codigo_cliente) K (absent → normalised name, `derived`) · `customer_name` R · `segment` (segmento) r D, o R/M
→ per-segment service level (D3) · `priority_tier` (prioridad 1–9) o → ALLOC (today `allocation_customer_priorities.tier`) ·
`service_level` (nivel_servicio_cliente, pct) o → customer service (C4) · `channel` (canal) o · `ship_from_code`
(despacha_desde) o · `tax_id` o · `active` r. Feeds: customer demand, fill rate and OTIF per customer (C4), allocation.

### E10 `sales` (ventas: sales and consumption lines). Grain key `(date, item, location, customer, flow_type)`; document key `(source_id, document_type, document_id, line_id)`

What it's for: the demand history. It accepts **invoice lines** (preferred), **daily aggregates**, or **weekly/monthly aggregates**
(`period_start` + manifest `grain`, accepted with partial score credit), as Netstock accepts a monthly summary only when
transactions are unavailable. Stored in the sales ledger (§4.10).

| column | type | D R M | if absent | validation | feeds | today (v1 canonical) |
|---|---|---|---|---|---|---|
| `date` (fecha) | date | K K K | — | 2000-01-01 ≤ d ≤ today | FC time axis | `date` / fecha |
| `item_code` (codigo_producto) | code | K K K | — | exists or auto-created (§3.0) | — | `sku` |
| `location_code` (codigo_ubicacion) | code | r K r | single location: default (`preset`); multi-location: ask | exists or ask | per-location FC, DRP, learned shares | `store` / tienda |
| `customer_code` (codigo_cliente) | code | r o r | no customer dimension | auto-creates E09 rows (info) | C4 customer demand | none (the profiler mis-keys it, A6) |
| `quantity` (cantidad) | qty | K K K | — | sign per `document_type` | FC target | `demand` / demanda |
| `uom` (unidad) | code | o o r | `stock_uom`; ask if the item has several | E02 | normalisation | new |
| `flow_type` (tipo_flujo) | enum `sale, dispatch, consumption, transfer, internal_use` | R R R | **asked per load** (`contract.ask.flow_type`); the column is optional if the whole file has one flow | — | what counts as demand (§4.4) | new |
| `document_type` (tipo_documento) | enum `invoice, ticket, credit_note, delivery_note, issue, adjustment` | r r r | `invoice` for qty > 0; negatives → ask once | — | returns, dedupe | new |
| `document_id`, `line_id` (documento, linea) | code | r r o | none → no document dedupe (§4.4 step 3) | — | dedupe, rejected-row traceability | new |
| `net_amount` (venta_neta) | money | r r o | qty × unit_price (`derived`) | — | price feature, KPI, value weights | new |
| `unit_price` (precio_unitario) | money | o r o | net_amount / qty (`derived`) | ≥ 0 | FC price feature (C3) | `price` / precio |
| `regular_price` (precio_regular) | money | o r o | `items.list_price` | — | promo depth feature | `regular_price` |
| `promo_flag` (en_promocion) | bool | o r o | overlap with E20 (`derived`) | — | FC promo feature (C3), cleaning | `promo` (dropped as feature today) |
| `promo_code` (codigo_promocion) | code | o o o | — | exists in E20 | promo evaluation | `promo_type` |
| `unit_cost` (costo_venta) | money | o o o | — | — | margin KPI | `cost` / costo |
| `order_date` (fecha_pedido) | date | o o o | = `date` | ≤ date | demand timing, customer lead time (C4) | new |
| `unfulfilled_qty` (cantidad_no_atendida) | qty | o o o | 0 | ≥ 0 | CENS (explicit lost sales) | new |
| `on_hand_qty` (inventario) | qty | o o o | E11 history (`derived`) | ≥ 0 | CENS | `inventory` / inventario |
| `channel` (canal) | text | o r o | — | — | KPI, omnichannel later | new |

The v1 canonical `lead_time` in a sales file is no longer read as sales data. It's routed to E08 `lead_time_days`
(`file`), with info `contract.info.moved_column`. The v1 `region` maps to `locations.region`.

### E11 `inventory` (inventario: stock snapshots, current and historical). Key `(as_of_date, item_code, location_code, lot_code)`

| column | type | D R M | if absent | validation | feeds | today |
|---|---|---|---|---|---|---|
| `as_of_date` (fecha_corte) | date | R R R | load date (current snapshot) | ≤ today | POS today; history → CENS | `inventory_snapshots.recorded_at` |
| `item_code`, `location_code` | code | K K K | location: single → default | exist | — | `sku`, `warehouse` |
| `on_hand_qty` (existencia) | qty | K K K | **absent item → per-load `absent_items` answer (§4.5)** | < 0 → warn, stored 0, listed | SIG, POS, QTY | `current_stock` |
| `uom` | code | o o r | stock_uom | E02 | — | new |
| `lot_code` (lote) | code | o r r | — | lots are **summed** | usable stock | `inventory_lots.lot_code` |
| `expiry_date` (vencimiento) | date | r* r r | — | < as_of → warn "vencido" | usable stock (T8), expiry risk | `inventory_lots.expiry_date` |
| `quality_hold_qty` (bloqueado) | qty | o o r | 0 | ≤ on_hand | usable stock | new |
| `reserved_qty` (reservado) | qty | o o o | 0; the manifest declares whether it overlaps E14 | ≤ on_hand | POS without double count | new |
| `unit_cost` (costo_inventario) | money | o o o | E01 `standard_cost` | ≥ 0 | VAL | `unit_cost` |

`*` = R for perishable D tenants. **Migration:** `inventory_snapshots` gains `as_of_date DATE`, `source TEXT`
(`event|file|sync`) and `load_id`. Historical loads write `source='file'`. The existing event rows stay. Censoring
(`data/censoring.py`, runner's `inventory_snapshots` fill) reads both.

### E12 `supply_orders` (ordenes_abiertas: open purchase, production and subcontract order lines). Key `(order_type, order_ref, line_ref)`, else `(order_ref, item_code, location_code)`

| column | type | D R M | if absent | validation | feeds | today (04 header) |
|---|---|---|---|---|---|---|
| `order_type` (tipo_orden) | enum `purchase, production, subcontract` | o o R | `purchase` | — | supply kind (MRP scheduled receipts) | new |
| `order_ref` (orden) | code | K K K | — | — | dedupe with `inventory_po_log.external_ref`/`po_number` | `orden` |
| `line_ref` (linea) | code | o o o | sequence (`derived`) | — | — | new |
| `supplier_code` (codigo_proveedor) | code | K (purchase) | — | exists or ask | LT learning | `proveedor` |
| `resource_code` (recurso) | code | – – r (production) | — | exists in E18 | CAP | new |
| `item_code`, `location_code` (destino) | code | K K K | single location → default | exist | POS | `sku`, `bodega` |
| `order_date` (fecha_orden) | date | r r r | load date (`default`; that line won't produce an LT observation) | ≤ today | LT learning | new |
| `expected_date` (fecha_llegada_esperada) | date | R R R | order_date + resolved L (`derived`), or load date + L (`default`) | ≥ order_date; < today → warn "atrasada" | **time-phased POS (C1)**, SIG | new (finding: no expected arrival) |
| `confirmed_date` (fecha_confirmada) | date | o o o | — | — | supplier reliability | `po_line_confirmations` |
| `ordered_qty` (cantidad_pedida) | qty | K K K | — | > 0 | — | `cantidad` |
| `received_qty` (cantidad_recibida) | qty | o o o | 0 | ≤ ordered × (1 + tolerance) | — | `received_qty` |
| `open_qty` (cantidad_pendiente) | qty | o o o | ordered − received (`derived`) | if all three are given they must agree (warn) | POS | new |
| `uom` | code | o o o | purchase_uom of E06 | E02 | — | new |
| `unit_cost`, `currency`, `fx_rate` | money / ISO / number | r o r | E06 (`derived`) | ≥ 0 | VAL, landed cost | `costo unitario`, `currency`, `fx_rate` |
| `status` (estado) | enum `open, confirmed, shipped, partial, closed, cancelled` | o o o | `open` | closed/cancelled lines are not incoming | POS | `reception_status`, `cancelled_at` |
| `shipment_ref`, `etd`, `eta` (embarque, salida, llegada_puerto) | code/date | o – o | — | — | import plan (D3 module) | new |

### E13 `receptions` (recepciones). Key `(reception_ref, line_ref)`, else `(order_ref, item_code, location_code, receipt_date)`

`reception_ref` (recepcion) r · `order_ref` (orden) R · `supplier_code` K · `item_code` K · `location_code` r ·
`order_date` (fecha_orden) R (absent → matched from E12 by `order_ref`, `derived`; unmatched → row kept for fill-rate KPI and
excluded from LT) · `receipt_date` (fecha_recepcion) K · `received_qty` K · `ordered_qty` o · `rejected_qty` (rechazada) o ·
`unit_cost` o · `lot_code`, `expiry_date` o.
Feeds: learned L and σ_L per supplier, and per item×supplier with ≥ 5 observations (C5). Also supplier OTIF/fill KPI and lots.
Today: receptions exist only when recorded in-app (`reception_service.py` → `supplier_lead_time_obs`). The new table
`reception_history` holds imported rows, and `supplier_lead_time_obs` gains `source` and `item_code` so both feed the same
estimator. ≥ 12 months of history is recommended.

### E14 `customer_orders` (pedidos_clientes: open customer orders, backorders and commitments). Key `(order_ref, line_ref)`

`order_ref` K (absent for v1 commitments → generated, `derived`) · `line_ref` o · `customer_code` r D/M, o R · `item_code` K ·
`location_code` (despacha_desde) r · `order_date` o · `due_date` (fecha_entrega) K · `promised_date` o · `open_qty`
(cantidad_pendiente) K · `kind` (tipo: `firm_order, backorder, commitment, contract_release`) o (`firm_order`;
`commitment` when probability < 100 %) · `probability` (probabilidad, pct) o (100 %) · `consumes_forecast`
(dentro_del_pronostico, bool) r (firm orders and backorders: true; commitments: false, which is today's `on_top_of_base`)
· `priority` o (from the customer tier) · `unit_price` o · `note` o.
Feeds: committed demand by due date (C1/C4, replacing the rate conversion), backorders, fill rate/OTIF, ALLOC. **Migration:**
`committed_demand` gains `order_ref`, `line_ref`, `kind`, `customer_code`, `load_id`. The 05 file maps here (§8.1).

### E15 `transfers` (traslados: open/in-transit). Key `(transfer_ref, line_ref)`

`transfer_ref` K · `line_ref` o · `from_location_code` K · `to_location_code` K · `item_code` K · `ship_date` r ·
`expected_date` r (ship_date + lane L, `derived`) · `qty_sent` K · `qty_received` o (0) · `status` o.
Feeds: POS at the destination (incoming). The source has already lost the stock in E11. Today: `inventory_transfer_log/items`, created
in-app only. Imported rows set `source='file'` and are never reversed by the app's reverse flow.

### E16 `lanes` (rutas_y_horarios: transfer lanes and store/supplier schedules). Key `(from_code, to_location_code)`

This one entity covers both lanes and schedules: a store schedule is a lane row whose destination is a store. It also allows a supplier→location lead
time that differs per destination.
`from_type` (origen_tipo: `supplier, location`) K · `from_code` K · `to_location_code` K · `lead_time_days` R for R (absent:
supplier L, or **1 day labelled `default`** for location→location, which is today's value made visible, B2) · `lead_time_std_days` o ·
`order_weekdays` (dias_pedido) r R · `delivery_weekdays` (dias_entrega_semana) o r · `cutoff_time` (hora_corte) o ·
`cost_per_unit`, `fixed_cost` o (absent: 0, `default`) · `min_shipment_qty`, `capacity_m3` o · `active` r.
Feeds: DRP, store review period, ROP at store, transfer ETA. Today: `transfer_lanes (from_warehouse, to_warehouse,
lead_time_days DEFAULT 1, cost_per_unit, fixed_cost)`, which gains `from_type`, weekdays, cutoff, capacity, `lead_time_set_by`.

### E17 `bom` (lista_materiales). Key `(parent_item_code, child_item_code, bom_version, location_code, valid_from)`

`parent_item_code` K · `child_item_code` K · `qty_per` (cantidad_por) K (child stock units per `parent_batch_qty`) ·
`parent_batch_qty` (por_cada) o (1) · `uom` o · `scrap_pct` (merma) r (0, `default`; learned from the quality module later) ·
`yield_pct` (rendimiento, on the parent) o (100) · `bom_version` o ("1") · `location_code` o (all plants) · `valid_from`,
`valid_to` o · `is_phantom` (fantasma) o.
Validation: child ≠ parent. **A cycle blocks the rows of that cycle** (message names the chain). qty_per > 0.
Units must be convertible. Mode `set_replace` per parent: a parent's lines are replaced as a whole.
Feeds: MRP dependent demand, low-level codes, raw-material SS, kits (D3). Today: `bom_items (parent_sku, child_sku,
quantity, unit, notes)`, which gains the columns above.

### E18 `resources` (recursos_produccion), plant module. Key `resource_code`

`resource_code` K · `resource_name` r · `location_code` K (a plant) · `capacity_hours_week` (horas_semana) K ·
`efficiency_pct` (eficiencia) o (100 %, `default`) · `calendar_code` o · `active` r. Feeds CAP (RCCP per line).

### E19 `routings` (rutas_produccion), plant module. Key `(item_code, location_code, resource_code, sequence)`

`item_code` K · `location_code` K · `resource_code` K · `sequence` o · `hours_per_unit` (horas_por_unidad) **or**
`units_per_hour` (unidades_por_hora) K (exactly one) · `setup_hours` (horas_alistamiento) o (0) · `batch_min_qty`
(lote_minimo) r · `batch_multiple_qty` (multiplo_lote) r · `production_lead_time_days` (dias_produccion) R (absent: 1 day,
`default`, high exposure) · `is_primary` o.
Feeds: `make` supply and the `PRODUCIR` action, batch rounding (QTY), CAP, lead time for make items. Mode `set_replace` per
(item, location).

### E20 `promotions` (promociones). Key `promo_code` (+ scope rows)

`promo_code` K · `promo_name` r · `start_date`, `end_date` K · `mechanic` (mecanica: `discount_pct, price, two_for_one,
display`) K · `discount_pct` / `promo_price` (conditional on mechanic) · `scope_type` (`item, category`) K · `scope_value`
(code or category) K · `location_code` o (all) · `expected_uplift_pct` (alza_esperada) o (learned uplift) · `status`
(`planned, cancelled`) o.
Past promotions (end < today) are accepted and become historical promo flags for training (C3). Maps to `promotions`
(scope rows aggregated into `scope_values`). Today it's UI/API only.

### E21 `supersessions` (reemplazos). Key `(old_item_code, new_item_code)`

`old_item_code` K · `new_item_code` K · `factor` o (1.0; new units per old unit) · `effective_date` K · `history_mode`
(`copy, move`) o (`copy`) · `location_code` o.
Validation: chains are resolved (A→B→C), cycles are blocked, and the new item must exist. Feeds: FC history stitching before training (C6). The old
item becomes `do_not_reorder` after the effective date. Open POs on the old item → warn. Today: none (`sku_analogies` only, which stay
for "similar product" seeding).

### E22 `store_assortment` (surtido_tiendas), retail module. Key `(item_code, location_code, valid_from)`

`item_code` K · `location_code` K (a store) · `ranged` (surtido, bool) K · `valid_from`/`valid_to` o · `facings` (frentes)
o · `planogram_code` o · `presentation_min_qty` (minimo_exhibicion) r → **routed to E08 `display_min_qty`** (`file`) ·
`shelf_capacity_qty` (capacidad_estante) r → **routed to E08 `max_qty`**. Mode `set_replace` per store.
Feeds: which item×store is planned (not ranged → no store forecast, no DRP need), display floor, shelf cap, phantom-inventory
detector (D2). Today: none.

### E23 `landed_cost_profiles` (costos_importacion), distributor module. Key `profile_code` (+ optional `hs_code`)

`profile_code` K · `hs_code` o (row-level duty override) · `freight_mode` (`pct, per_m3, per_kg, per_container`) r ·
`freight_value` r · `insurance_pct` o · `duty_pct` (arancel, on CIF) r · `broker_fixed` (agente_aduanas) o · `other_pct` o ·
`fx_source` (`manual, daily_rate`) o · `valid_from` o.
Feeds: landed unit cost → QTY economics, alternate-supplier ranking, VAL. Today: none.

---

## 4. Load semantics

### 4.1 A load

Every ingestion is one `data_loads` row with these fields:

- `id`, `tenant_id`, `source_id`: the channel instance, e.g. "SFTP ventas SAP" or "UI upload by X"
- `entity`, `contract_version`, `mode`
- `scope`: locations covered, and for windowed modes `date_from`/`date_to`
- `recipe_id`, `recipe_revision`
- `answers`
- `status`: `received → staging → validated → awaiting_answers → ready → applying → applied | failed | undone`
- `counts` (§1.5)
- `issues` (in `data_load_issues`)
- `file_sha256`, `created_by`, timestamps

A second load with the same `(source_id, entity, file_sha256, recipe_revision)` resolves to `no_changes` without
re-applying. API: `POST /contract/v2/loads` (multipart file, or JSON `rows` for push), `GET /contract/v2/loads/{id}` (report),
`POST …/{id}/answers`, `POST …/{id}/apply`, `POST …/{id}/undo`, `GET …/{id}/rejected.{csv|xlsx}`. The router tag is `data-contract`
and goes in `EXPOSED_TAGS` (public API + MCP). Apply and undo are added to `operations.DESTRUCTIVE_WRITES`.

**Manifest:** in a ZIP bundle it's `manifest.json`. For a single file, it's optional query fields or the answers given on screen.

```json
{"contract_version": "2.0", "entity": "inventory", "mode": "snapshot_replace",
 "scope": {"locations": ["CEDIS-SJ"]}, "as_of_date": "2026-12-13",
 "options": {"absent_items": "zero", "decimal": "comma", "date_order": "dmy",
             "quantity_uom": {"existencia": "stock_uom"}, "lots": "sum"}}
```

### 4.2 Modes

| Mode | Meaning | Absent rows | Empty cells |
|---|---|---|---|
| `master_upsert` | Insert or update by key. | Untouched. With `deactivate_absent: true` (allowed only when the load declares `scope: full`) they're set `active=false`. Never deleted. | `empty_cells: keep` (default) keeps the stored value. `clear` erases it. |
| `snapshot_replace` | The file is the full truth for `(scope locations × as_of_date)`. | Per `absent_items` (§4.5). | — |
| `window_replace` | Stored rows of `(source_id × scope locations × [date_from, date_to])` are replaced as a block by the load's aggregated rows. The window defaults to the file's min..max date per location, and the manifest may widen it. | Removed from that window only. Other windows and sources are untouched. | — |
| `document_upsert` | Upsert by document key. With `open_book: full`, open documents of the scope absent from the file are **closed** (`closed_by_absence`, kept, reported). With `partial` they're untouched. | See left. | keep |
| `set_replace` | All rows of a parent key (BOM parent, store, promo, item×supplier price breaks) are replaced as a set. | Rows of *listed* parents not present are removed. Unlisted parents are untouched. | — |

### 4.3 Per-entity semantics

| Entity | Mode | Dedupe key inside one load | Scope | Default for recurring feeds |
|---|---|---|---|---|
| E01–E03, E05, E06, E08, E09, E16, E18, E21, E23 | master_upsert | entity key; duplicates merged field-wise, later non-empty wins, counted | tenant | `deactivate_absent` off |
| E04 | window_replace | (calendar, date) | calendar × year | — |
| E07, E17, E19, E20, E22 | set_replace | entity key | parent key | — |
| E10 sales | window_replace | document key when present; else grain aggregation (§4.4) | source × locations × window | window = file range |
| E11 inventory | snapshot_replace | (as_of, item, location, lot), with lots summed | locations in file (or manifest) × as_of | `absent_items` from the recipe |
| E12, E14, E15 | document_upsert | document line key | locations in file | `open_book: full` for ERP feeds, `partial` for manual files |
| E13 receptions | document_upsert (append-idempotent) | reception line key | — | — |

### 4.4 Sales: aggregation, credit notes, flow types

1. **Normalise:** codes, UoM → stock units (E02), sign. `credit_note` and returns are made negative whatever their sign. Unlabelled negatives →
   `contract.ask.negative_quantities` (returns / cancellations / inventory adjustments; adjustments are excluded from sales
   and counted as `filtered`).
2. **Document dedupe:** the same `(document_type, document_id, line_id)` twice in one load = a duplicated export. One is kept,
   and the rest are counted as merged (warn). Across loads, the window replace already makes re-sends idempotent.
3. **Without document ids** identical rows are *not* deduped, because they're legitimate repeated sales, and are summed. If more than 5 % of rows
   are identical in every column → `contract.ask.duplicate_rows`.
4. **Aggregate** to grain `(date, item, location, customer|∅, flow_type, promo_flag)`: `qty_gross = Σ positive`,
   `qty_returned = Σ |negative|`, `net_amount = Σ`. **Sum, never last-wins**. This supersedes `sales_merge.py:98-110`,
   consistent with Wave A T7.
5. **Demand series** for FC: `returns_policy = net` (default, consistent with T7): demand = gross − returned per bucket. A
   negative net bucket → 0, with the clipped units reported (`contract.sales.net_negative_bucket`). Option `gross`, for tenants whose
   returns are restocked damaged goods, is a tenant setting shown in "Ver por qué".
6. **Window replace** (§4.2), with a **shrink brake**: if the new window holds < 50 % of the previously stored units for the
   same window and ≥ 20 buckets → `contract.ask.shrink_window` (the sales_sync rule generalised).
7. **Report:** rows in / aggregated / rejected / filtered, buckets written / replaced, and net units ± per month vs what was
   stored ("Diferencia con lo cargado antes").

**What counts as demand** (preset per profile, shown and editable per flow type in Configuración › Datos):

| flow_type | D (distribute) | R (retail) | M finished goods | M raw/component |
|---|---|---|---|---|
| `sale` | demand | demand at the store | demand | demand (if sold) |
| `dispatch` | demand if to external partners. Ask whether the destinations are own locations planned in StockAI: if so, **not** demand (DRP derives it) | not demand at CEDIS when stores are planned (else double count); demand otherwise | demand (dispatches to distributors **are** demand) | — |
| `consumption` | — | — | — | **not** demand when the item has BOM parents (MRP derives it). Kept to learn scrap (consumption vs theoretical). Demand when there are no BOM parents (indirect materials). |
| `transfer` | never | never | never | never |
| `internal_use` | not demand (option: demand) | same | same | same |

### 4.5 Inventory snapshots: absent items, lots

- `absent_items` ∈ `zero` | `unchanged` | `unknown` is **asked on the first snapshot load of each source** and stored in the
  recipe. `zero` is the right answer for ERPs that export only stock > 0. `unknown` sets those items to `SIN_DATOS` (no signal,
  listed). `unchanged` is the v1 behaviour, kept for v1 adapters.
- An item **never seen in any snapshot** for a location is `unknown`, never 0. This addresses the D1 plant finding that raw
  materials without sales read as stock 0.
- **Zeroing brake:** if the load would zero more than 30 % of the scope's items with stock, or more than 50 % of the scope's stock value →
  `contract.ask.zeroing_brake`, listing them. This is the stock-sync safety brake generalised.
- **Lots:** rows sharing `(as_of, item, location)` with different `lot_code` are **summed** into `on_hand_qty`. The same lot
  twice is summed and warned. Unlotted rows mixed with lotted rows are summed as the unlotted remainder.
  `inventory_lots` rows with `source='snapshot'` for the scope are replaced. Lots from in-app receptions are reconciled FEFO
  against the snapshot total. This closes T-8, the last-wins at `api/v1/inventory.py:840-845`.
- **History loads** (`as_of_date` < today) write only `inventory_snapshots`, never `current_stock`. A load whose max
  `as_of_date` is newer than the stored current stock also updates `current_stock`.

### 4.6 Recurring feeds re-apply the recipe

A **recipe** (`load_recipes`) belongs to `(source_id, entity)` and holds:

- the column mapping
- the guided transforms (codes from `guidance.py`: `use_sheet`, `header_row`, `unpivot`, `keep_leading_zeros`,
  `ignore_totals_row`, `read_numbers`, `read_dates`…)
- the answers (decimal, thousands, date order, flow type, UoM per quantity column, absent items, returns policy, document
  dedupe)
- the filters (e.g. warehouses not planned)
- the mode options
- the **header signature** (normalised header list + sheet)

Recipes are versioned: editing one creates a revision.

- Every channel applies the source's recipe: UI "Repetir carga", inbound email (`inbound_email/ingest.py`), file drop/SFTP
  (`file_drop/service.py`), DB sales sync, inventory sync, and API push with `recipe_id`. This closes T-4.
- **Header drift:** missing or renamed mapped columns → `contract.ask.header_drift` and the load pauses. New unmapped columns → info.
- **A paused recurring load never changes data.** Admins are notified through the existing email/WhatsApp channels, and the previous
  state stays in force. Freshness (`api/v1/freshness.py`) shows the feed as stale.
- **SQL sales sync:** the default window goes from 14 to **35 days** (covers month-end corrections). There's also a **weekly checksum
  reconciliation**: the source runs `GROUP BY month, location → (count, Σ qty)` for 13 months, and months that differ are re-read with
  window replace. This is cheap, because it's an aggregate query (closes T-11).

### 4.7 Large files: worker pipeline

1. **Upload is streamed** to `storage/<tenant>/loads/<load_id>/raw.<ext>` (no full read into API memory). The response is
   `202 {load_id}`.
2. **Sniff** (synchronous, ≤ 2 s): encoding (utf-8-sig/cp1252/latin-1), separator, sheet, header row, and the first 2,000 rows →
   proposed mapping and preview. This is all the API process ever parses.
3. **Job `contract_load`** on the worker queue handles the rest *(amended 2026-12-14: leased from `data_loads` by its own worker loop, because `jobs` rows require a forecast session; same fairness rule)*:
   - It parses in **chunks of 200,000 rows**: CSV through a streaming reader, xlsx through openpyxl read-only streaming.
   - Each chunk becomes a typed parquet part in `…/staging/part-NNNN.parquet` with original line numbers.
   - Row validation runs per chunk. Cross-row checks (keys, duplicates, aggregation) run on the staging set grouped by key.
   - Memory budget is ≤ 1.5 GB per job, and peak memory is set by one chunk plus the group-by.
   - Each step stays under the Next proxy's 300 s, because the UI polls.
4. **Apply** in DB transactions of ≤ 50,000 rows for masters and documents, inside one logical load with before-images. The ledger is
   written per partition. A failure mid-apply rolls back that load's applied chunks using the before-images, and the load becomes `failed`
   with nothing half-applied.
5. **pandas/pyarrow** live in `backend/dataframes/contract_stage.py` and the worker, within the existing boundary.
   `pyarrow` must be pinned explicitly in `backend/requirements.txt` (parquet works today only through a transitive install).

### 4.8 Limits (numbers)

| Limit | Value |
|---|---|
| File size per upload | the plan's `max_dataset_size_mb` (25 / 100 / 500 / 2,000 MB, **unchanged**) and the infra `MAX_UPLOAD_SIZE_MB` (200 by default). Larger histories go through file drop/SFTP or sync (same row pipeline) |
| Rows per file (worker path) | no product cap. Safety ceiling of 50,000,000 rows or 4 GB uncompressed per load (an instance setting in the registry) |
| Rows per Excel sheet | 1,048,576 (format limit). Several `datos` sheets are accepted in one workbook |
| Synchronous preview | ≤ 2,000 rows, ≤ 2 s |
| Chunk size | 200,000 rows |
| Rejected-rows file | all rejected rows (the screen shows the first 50, as today's `MAX_REPORTED_ROW_ERRORS`) |
| Undo | the last applied load per `(source, entity)`, up to 30 days |
| SQL sales sync window | 35 days default, 7–400 configurable. Checksum reconciliation 13 months, weekly. `SQL_MATERIALIZE_MAX_ROWS` (500,000) applies only to the one-off materialisation and is replaced by chunked reads for contract syncs |
| Master rows | items ≤ 2,000,000, locations ≤ 20,000, suppliers ≤ 100,000 (today `MAX_SUPPLIER_ROWS=5,000` is lifted for the worker path) |
| `max_skus` ceiling | counted in distinct items (T8). Items beyond the ceiling are rejected by name with the commercial dialog, never silently |

### 4.9 Undo and audit

Every apply writes before-images to `data_load_changes` (masters, documents), keeps replaced ledger partitions under
`…/ledger/previous/<load_id>/` (in the spirit of "sessions are permanent": nothing is unlinked), and records
`data_load.applied` / `data_load.undone` activity events. Undo restores the before-images, and is refused (with a reason) if a later
load of the same entity has touched the same keys.

### 4.10 Storage model

- **Sales ledger:** `storage/<tenant>/contract/sales/source=<id>/month=YYYY-MM/part.parquet` at the §4.4 grain, with
  `qty_gross`, `qty_returned`, `net_amount`, `unit_price`, `promo_flag`, `load_id`.
- **Training datasets are materialised** from the ledger per session request. The columns are canonical (`sku`, `date`, `demand`,
  `store`, `price`, `promo`, `inventory` joined from E11 history). They're written as a normal `datasets` row with
  `source='contract'`, so `runner.py`, sessions and permanence rules are unchanged.
- v1 dataset files stay valid. A v1 sales upload is ingested into the ledger *and* materialised (§8.1).

---

## 5. Validation and error UX

### 5.1 Severities

| Severity | Effect | UI |
|---|---|---|
| `block` | The load can't proceed. Nothing is written. | red, "No se cargó nada" plus how to fix |
| `ask` | The load pauses in `awaiting_answers`. Nothing is written until answered. The answer is stored in the recipe. | a question card with options, each saying what it does and what it costs (the `gate.py` pattern) |
| `warn` | The load proceeds. The affected rows are rejected, merged or given a labelled substitute. They're counted and downloadable. | amber with a count and a download |
| `info` | Reported only. | grey |

These map onto today's gate classes: `blocking_fatal` → block, `blocking_fixable` → ask, `advisory` → warn/info. `gate.py`
keeps its codes. Contract codes are prefixed `contract.`.

### 5.2 Pipeline order

1. file (readable, size, entity)
2. columns (mapping, required, duplicates)
3. questions (format answers needed to parse)
4. rows (type, range, references)
5. cross-row (keys, cycles, consistency)
6. semantic brakes (shrink, zeroing)
7. preview diff (inserted / updated / unchanged / deactivated / zeroed / closed per entity)
8. apply

A brake or a question at a later step never undoes the earlier answers.

### 5.3 Questions the system must ask

These are never guessed. Each is asked once per source, and the answer is stored in the recipe.

| Code | When | Options (Spanish UI) |
|---|---|---|
| `contract.ask.decimal_separator` | a numeric column with both `,` and `.` patterns that aren't resolvable | "La coma es decimal (1.234,56)" / "La coma separa miles (1,234.56)" |
| `contract.ask.dot_thousands` | values like `1.250` only | "1.250 = mil doscientos cincuenta" / "1.250 = uno coma veinticinco" |
| `contract.ask.date_order` | all day values ≤ 12 | "día/mes/año" / "mes/día/año" |
| `contract.ask.excel_serial` | 5-digit numbers in a date column | "Son fechas de Excel" / "No son fechas" |
| `contract.ask.flow_type` | every E10 load without a `flow_type` column; options filtered by profile | "Ventas a clientes" / "Despachos a sucursales o distribuidores" / "Consumo de producción" / "Traslados entre bodegas" |
| `contract.ask.dispatch_destinations` | flow = dispatch and the profile includes D or R | "A mis propias tiendas/bodegas que planifico en StockAI" / "A clientes o distribuidores externos" |
| `contract.ask.customer_column` | a customer-like column (cliente, razón social, RUC, NIT, RFC) is present | "Es el cliente (atributo)" / "Es otra cosa: ignorar" (it's never offered as the product key, per Wave A A6) |
| `contract.ask.quantity_uom` | per quantity column when any item has more than one UoM, or the header names a unit (`cajas`, `kg`) | "Unidad de inventario de cada producto" / "Cajas" / "Kg" / "La unidad de la columna «UM»" |
| `contract.ask.demand_date` | two or more date columns in sales | "¿Cuál es la fecha de la venta: «Fecha factura» o «Fecha pedido»?" |
| `contract.ask.negative_quantities` | negatives without document_type | "Devoluciones/notas de crédito" / "Anulaciones" / "Ajustes de inventario (no son ventas)" |
| `contract.ask.duplicate_rows` | more than 5 % identical rows | "Son ventas repetidas reales (sumar)" / "El archivo se exportó dos veces (quitar duplicados)" |
| `contract.ask.absent_items` | first E11 snapshot per source | "Hoy tienen existencia 0" / "Este archivo no los incluye (sin cambio)" / "No sabemos su existencia" |
| `contract.ask.unknown_reference` | location/supplier/customer codes not in masters | "Crear" (within ceilings) / "Asignar a una existente" / "Rechazar esas filas" |
| `contract.ask.name_collision` | two names normalise to one key ("Granos del Valle S.A." / "Granos del Valle SA") | "Son el mismo" / "Son distintos" |
| `contract.ask.case_collision` | codes differing only in case | "Mismo producto" / "Productos distintos" |
| `contract.ask.shrink_window` / `zeroing_brake` | §4.4 / §4.5 | "Reemplazar igual" / "Cancelar esta carga" |
| `contract.ask.header_drift` | recurring feed headers changed | "Revisar el mapeo" |
| `contract.ask.price_tax` | price columns in sales/items, first time | "Los precios incluyen impuesto (IVA)" / "No incluyen impuesto" |

### 5.4 Message catalogue (examples)

The backend returns `{code, severity, params, rows?}`. The Spanish lives in `translations.ts`, keyed by code.

| Code | Sev. | Spanish (example render) |
|---|---|---|
| `contract.file.unreadable` | block | No pudimos leer «ventas_nov.xlsx» como tabla. Guárdalo como .xlsx o .csv y súbelo de nuevo. |
| `contract.file.too_large` | block | El archivo pesa 312 MB y el límite de tu cuenta es 100 MB. Divídelo por año o envíalo por la carpeta SFTP. |
| `contract.file.entity_unknown` | ask | No reconocemos qué datos trae este archivo. Elige: Productos, Ventas, Inventario, Órdenes abiertas… |
| `contract.file.version_unsupported` | block | El archivo dice ser del formato 3.0; aceptamos 1 y 2.x. |
| `contract.column.required_missing` | block | Falta la columna obligatoria «codigo_producto». Agrégala o indica cuál de tus columnas la contiene. |
| `contract.column.mapped_twice` | ask | «Código» y «Clave» están asignadas a «codigo_producto». Elige una. |
| `contract.column.ignored` | info | Ignoramos 4 columnas que no usamos: ESTANTE, IVA, FECHA_MOD, USUARIO. |
| `contract.row.invalid_number` | warn | Fila 1.204, columna «Cantidad»: «12 cajas» no es un número. |
| `contract.row.invalid_date` | warn | Fila 88, columna «Fecha»: «31/02/2026» no es una fecha válida. |
| `contract.row.future_date` | warn | 14 filas tienen fecha posterior a hoy (la mayor: 2027-01-05); no se cargaron como ventas. |
| `contract.row.out_of_range` | warn | Fila 9: «dias_entrega» = 900, fuera de rango (1–365). |
| `contract.row.unknown_item` | warn | 37 filas usan productos que no están en tu maestro (p. ej. «00123»). Cárgalos en 01_productos o corrige el código. |
| `contract.row.no_uom_conversion` | warn | Fila 51: no sabemos cuántas unidades tiene una «caja» de «CR-016». Agrega la conversión en 02_unidades. |
| `contract.row.negative_stock` | warn | 6 productos tienen existencia negativa; se guardaron en 0 y están en el archivo de filas afectadas. |
| `contract.row.duplicate_key` | warn | «CR-001» en «principal» aparece 3 veces; se sumaron sus lotes (366 en total). |
| `contract.row.expected_before_order` | warn | Fila 4: la fecha de llegada (2026-11-01) es anterior a la de la orden (2026-11-10). |
| `contract.row.open_qty_mismatch` | warn | Fila 7: pedida 100 − recibida 40 ≠ pendiente 50. Usamos 60. |
| `contract.po.overdue` | warn | 5 líneas de órdenes abiertas ya debían haber llegado (la más antigua, OC-2026-118, el 2026-11-28). |
| `contract.bom.cycle` | warn | La lista de materiales tiene un ciclo: PT-10 → SE-4 → PT-10. Esas filas no se cargaron; las demás sí. |
| `contract.location.cycle` | block | Las ubicaciones se abastecen en círculo: TIENDA-3 → CEDIS-N → TIENDA-3. |
| `contract.sales.net_negative_bucket` | warn | En 12 días las devoluciones superan a las ventas de un producto; esos días cuentan como 0 (−84 unidades). |
| `contract.supplier.constraint_in_notes` | info | Las notas de «Granos del Valle S.A.» dicen «Pedido minimo 50 bultos». Pásalo a «pedido_minimo» para que se use. |
| `contract.info.items_created` | info | Creamos 12 productos que venían en ventas pero no en tu maestro (nombre = código). |
| `contract.info.moved_column` | info | «lead_time» en el archivo de ventas se guardó como tiempo de entrega del producto, no como venta. |
| `contract.info.default_applied` | info | 42 productos usan el tiempo de entrega supuesto (15 días). |
| `contract.load.no_changes` | info | Este archivo ya estaba cargado; no cambió nada. |
| `contract.load.all_rows_rejected` | block | Ninguna fila se pudo cargar. Descarga las filas rechazadas para ver el motivo de cada una. |
| `contract.v1.gaps` | info | Este archivo es del formato anterior. Cargamos 1.240 filas. Para dejar de usar supuestos falta: fecha de llegada esperada, moneda del proveedor, días de pedido. |

### 5.5 Rejected and affected rows file

`filas_rechazadas_<entidad>_<AAAAMMDD>_<load8>.xlsx` (and `.csv`) has two sheets:

- `rechazadas`: the original columns, then `_fila` (source line), `_columna`, `_codigo`, `_motivo` (Spanish render), `_como_corregir`
- `afectadas`: merged, summed, defaulted, clipped and zeroed rows with what was done

It can be fixed and re-uploaded *as is*: the original columns come first, so the same recipe applies, and the helper columns
starting with `_` are ignored on re-upload.

### 5.6 Preview diff before apply

Every load shows, before writing:

- counts per action: new, updated (with the top changed fields), unchanged, deactivated, zeroed, closed, buckets replaced
- for snapshot and window modes, the money effect (Δ stock value, Δ units per month)
- the assumptions the load removes ("Con esta carga, 214 productos dejan de usar el tiempo de entrega supuesto")

Recurring feeds whose recipe is fully answered and that trip no brake auto-apply. The diff stays on the load report.

---

## 6. Implementation checklist and readiness score

### 6.1 Ordered steps per profile

The checklist lives on the new route `/implementacion`, linked from the onboarding and from Configuración.
Each step's state is one of: pendiente / en curso / con supuestos / listo.

**Distribute (D)**

| # | Step | Entities | Why this order |
|---|---|---|---|
| 1 | Company basics: profile(s), currency, timezone, country, perishables yes/no | settings | presets and parsing depend on them |
| 2 | Locations | E03 (+E04) | every stock, sales and PO row keys on a location |
| 3 | Suppliers | E05 | items reference suppliers; L, σ_L, order days |
| 4 | Items and units | E01, E02 | the key for everything; UoM before any quantity |
| 5 | Item×supplier | E06 (+E07) | cost, pack, MOQ: the order quantity |
| 6 | Sales history, 2–3 years | E10 | the forecast. The flow-type question lives here |
| 7 | Current inventory (+ history if available) | E11 | the signal; history unlocks stockout detection |
| 8 | Open POs with expected arrival | E12 | time-phased position; avoids double ordering |
| 9 | Receptions history ≥ 12 months | E13 | learned L and σ_L replace assumptions |
| 10 | Customers + open orders/commitments | E09, E14 | committed demand, fill rate |
| 11 | Policy decisions: service classes, review periods, item×location exceptions | E08 | confirms presets (decisions, not data) |
| 12 | Promotions, supersessions | E20, E21 | forecast hygiene |
| 13 | Recurring feeds: one per transactional entity, second load proves idempotency (`no_changes`) | §4.6 | real operation |
| 14 | Go-live review: score ≥ 70 recommended (never required), sign-off by an admin | — | explicit acceptance of the remaining assumptions |

**Retail (R)** inserts, after step 2: **hierarchy** (roles, parent CEDIS, store calendars) and **lanes and schedules** (E16).
After step 5 it inserts **assortment** (E22: ranging, display minimum, shelf capacity). Step 6 is POS sell-out per store, daily. Step 8 adds
**open transfers** (E15). Promotions (E20) move up to step 9.

**Manufacture (M)** loads items with `product_type`. After step 5 it adds **BOM** (E17), **resources** (E18) and **routings**
(E19). Step 6 has two flows: finished-good sales/dispatches, and raw-material consumption (scrap learning). Step 8
includes **open production orders** (`order_type=production`). Step 11 confirms `supply_type` per item×plant (make/buy).

Combined profiles take the union of steps, ordered by the dependency order of §3.0.

### 6.2 Readiness score

**Value weights.** Each item×location *i* gets a weight `v_i` = projected 90-day demand × unit cost. Without a forecast,
trailing 90-day sales are used. Without a cost, the category median cost is used, and without that, units (this is the existing
`setup_gaps_service.py` money weighting, reused).

**Coverage per component.** `c_k = Σ_i v_i · q_{i,k} · f_k / Σ_i v_i`, where:

- `q_{i,k}` ∈ {1 for `file/sync/user/learned`; 0.5 for `rule` or a `derived` value whose inputs are company data; 0 for
  `preset/default`/missing}. Policy decisions count 1 once an admin has confirmed them.
- `f_k` = freshness for transactional components: 1 while the data is younger than its expected cadence (stock 2 days,
  sales 7 days, open POs 2 days), decaying linearly to 0 at 7× the cadence.

**Score.** `S = round(100 · Σ_k w_k · c_k)`. The weights `w_k` per profile are in the table below and sum to 100. For combined
profiles, `w = normalise(max_p w_{p,k})`.

| k | Component (what makes q=1) | D | R | M |
|---|---|---|---|---|
| C1 | Sales/consumption history: ≥ 24 months (or since launch), daily or invoice grain, flow type declared (monthly grain = 0.7) | 18 | 16 | 12 |
| C2 | Current stock per item×location, fresh, absent-items semantics declared | 14 | 12 | 10 |
| C3 | Inventory history ≥ 90 days (E11 history or on_hand in sales) → stockout detection | 8 | 10 | 4 |
| C4 | Lead time declared per supplier or item×supplier, or learned | 10 | 5 | 6 |
| C5 | Lead-time variability learned (≥ 3 receptions per supplier) | 6 | 3 | 4 |
| C6 | Unit cost | 8 | 6 | 8 |
| C7 | Purchase constraints: pack size, MOQ, min order value, order weekdays | 8 | 6 | 5 |
| C8 | Open supply orders with expected date | 10 | 6 | 8 |
| C9 | Open customer orders / commitments with due date | 6 | 2 | 6 |
| C10 | Location model: roles, parents, lanes with lead time | 4 | 14 | 3 |
| C11 | Item×location policy confirmed (service class; display min/shelf for R) | 4 | 12 | 4 |
| C12 | BOM coverage of make items | 0 | 0 | 16 |
| C13 | Routings/capacity of make items | 0 | 0 | 8 |
| C14 | Promotions (planned + historical flags) | 2 | 6 | 1 |
| C15 | Master hygiene: UoM conversions where needed, supersessions resolved | 2 | 2 | 5 |

The weights follow impact on the numbers:

- C2 and C1 decide whether there is any signal at all.
- C8 removes double ordering.
- C3 is the only way to tell "sold zero" from "had none" (`censoring.py`).
- C5 needs receptions (σ_L).
- C10 and C11 dominate retail because the store network is the plan.
- C12 and C13 dominate manufacture because dependent demand and capacity are the plan.

**Levels:** 0–39 *Configuración inicial* · 40–69 *Operando con supuestos* · 70–89 *Implementación sólida* · 90–100
*Implementación completa*.

**Assumption exposure, i.e. how much each assumption moves the result** (computed in `ForecastingCore/.../policy/exposure.py`
during the status-snapshot refresh, pure arithmetic over the snapshot, 2 extra policy evaluations per assumed parameter per row):
`exposure_{i,p} = unit_cost_i · |QTY_i(p_hi) − QTY_i(p_lo)| / 2`

The plausible bounds are:

| Parameter | Low | High |
|---|---|---|
| L | 0.5·L | 2·L |
| σ_L | 0 | 0.5·L |
| review period | 0.5× | 2× |
| MOQ/pack | 1 | 2× |
| service level | 90 % | 98 % |
| expected arrival (derived) | arrival now | arrival + L |
| production L | 0.5× | 3× |

Unknown stock is not bounded. It's reported as "sin señal" with the item's 90-day value.

Aggregated by parameter and by the entity/column that would remove it, this gives the **"Siguiente mejor paso"**: the
missing input with the largest `w_k·(1−c_k)` × exposure. For example: "Sube los días de entrega de 12 proveedores: hoy mueven
₡4,2 M de la compra sugerida."

### 6.3 Where it shows

- **`/implementacion`:** the score (big number + level), one bar per component (coverage %, what is missing, template
  download, "Cargar"), the ordered checklist, the next best step, the feed freshness list, and the load history with reports and undo.
- **Planning screens** (`/inventario` Qué pedir, `/pedidos`, `/compras`, store/plant views as they land):
  - A banner when assumed inputs drive more than 10 % of the suggested purchase value: "El 34 % del valor de compra sugerido usa al menos
    un supuesto. Lo que más mueve el resultado: tiempo de entrega (12 proveedores sin dato). Ver implementación".
  - A row badge **"Supuesto"** when any input of that row's signal or quantity is `preset/default`. Its tooltip lists the inputs.
  - "Ver por qué" lines read, for example: "Tiempo de entrega 15 días — supuesto (valor por defecto). Súbelo en 05_proveedores
    › dias_entrega."
- **PO generation:** "3 líneas de esta orden usan supuestos (tiempo de entrega, múltiplo de compra)" before sending.
- **API/MCP:** `GET /contract/v2/readiness` returns `{score, level, components[], next_steps[], exposure_by_param[]}`.
  The assistant tools already state the `default` provenance (MCP instructions), and they gain `preset`.
- **Trial tenants:** the score is computed. The checklist card says the account is a trial, and the full implementation is
  for real accounts. Nothing is pushed.

### 6.4 Effort a company needs (real implementation, company-side hours)

| Profile and size | Hours | Calendar | Where the time goes |
|---|---|---|---|
| D small (≤ 1,000 items, ≤ 3 locations) | 16–30 | 2–3 weeks | extraction 6–10, master cleanup (codes, supplier names, units) 4–10, validation cycles 3–6, policy decisions 2–3, review 1–2 |
| D mid (1,000–10,000 items, ≤ 10 locations, imports) | 30–60 | 3–5 weeks | + receptions history, landed cost, recurring feeds |
| R (10–100 stores + CEDIS) | 40–100 | 4–6 weeks | + store hierarchy, schedules, assortment, POS history per store |
| M (one plant, ≤ 2,000 FG, BOMs) | 50–140 | 4–8 weeks | BOM and routing cleanup dominates (often 50 %), consumption history, make/buy decisions |
| Combined | sum of distinct steps; shared masters are counted once | — | — |

The benchmark is Netstock's 4–6 weeks "depending on your data readiness". StockAI's guided validation should land small D implementations
under it.

---

## 7. Templates

**Generated from the registry** (`backend/contract/templates.py`, openpyxl), never hand-made, so headers, validation lists
and examples can't drift from the code. A test regenerates them and diffs.

- **Excel:** `stockai_v2_<nn>_<entidad>.xlsx` with these sheets:
  - `instrucciones`: purpose, key, load mode, and a table of every column: header, required D/R/M, type, accepted formats, example,
    what it feeds, default if absent
  - `datos`: header row only, frozen. Code columns are formatted as text so leading zeros survive. Enums have data validation lists
  - `valores`: enum lists
  - `ejemplo`: 3–5 rows

  Only `datos` (or sheets named `datos*`) is read.
- **CSV:** `stockai_v2_<nn>_<entidad>.csv`, UTF-8 with BOM, `,` separator, `.` decimal, ISO dates, header = `es` ids.
  English templates (`/en`) use `id` headers. Both are exact matches.
- **Bundles:** `stockai_v2_paquete_{distribuidor|retail|planta}.zip`, which holds the profile's templates plus `manifest.json` and
  `LEEME.pdf`. Uploading a filled ZIP creates one *implementation batch*: one load per entity, applied in dependency order,
  with one combined report.
  *(Amended 2026-12-14, Wave B plan review C6.)* A bundle holds only the entities the tenant can load: core entities, plus the
  entities of modules that are switched on. Module entities (E18, E19, E22, E23 and the profiles-spec additions) join the bundles
  when their module ships and is enabled.
- **Numbering** follows §3: 01_productos, 02_unidades, 03_ubicaciones, 04_calendarios, 05_proveedores,
  06_productos_proveedores, 07_escalas_precio, 08_politicas, 09_clientes, 10_ventas, 11_inventario,
  12_ordenes_abiertas, 13_recepciones, 14_pedidos_clientes, 15_traslados, 16_rutas_y_horarios, 17_lista_materiales,
  18_recursos_produccion, 19_rutas_produccion, 20_promociones, 21_reemplazos, 22_surtido_tiendas, 23_costos_importacion.

| Bundle | Files |
|---|---|
| distribuidor | 01, 02, 03, 05, 06, 07, 08, 09, 10, 11, 12, 13, 14, 20, 21, 23 |
| retail | 01, 02, 03, 04, 05, 06, 08, 10, 11, 12, 13, 15, 16, 20, 21, 22 |
| planta | 01, 02, 03, 04, 05, 06, 08, 09, 10, 11, 12, 13, 14, 17, 18, 19, 21 |

**Samples.** These are consistent with the Montecielo demo, so the demo folder can be regenerated as v2.

`01_productos.csv`
```
codigo_producto,nombre_producto,categoria,tipo_producto,unidad_inventario,codigo_barras,unidades_por_caja,vida_util_dias,costo_estandar,precio_venta,estado
CR-001,Arroz 1kg,Granos,producto terminado,unidad,2000000000015,24,365,780,1150,activo
CR-013,Leche entera 1L,Lácteos,producto terminado,unidad,2000000000138,12,10,620,890,activo
MP-200,Harina de trigo,Materia prima,materia prima,kg,,,180,410,,activo
```

`05_proveedores.csv`
```
codigo_proveedor,nombre_proveedor,email,moneda,dias_entrega,variabilidad_entrega_dias,dias_pedido,pedido_minimo_monto,tiempo_contractual
GDV,Granos del Valle S.A.,pedidos@granosdelvalle.example,CRC,7,1,"lun,jue",150000,no
LLP,Lacteos La Pradera,ventas@lapradera.example,CRC,4,1,"lun,mie,vie",,no
IAN,Importadora Andina,importaciones@andina.example,USD,21,4,lun,2500,sí
```

`06_productos_proveedores.csv`
```
codigo_producto,codigo_proveedor,principal,costo_compra,moneda,unidad_compra,multiplo_compra,pedido_minimo,dias_entrega
CR-001,GDV,sí,780,CRC,unidad,24,1200,
CR-016,IAN,sí,6.80,USD,caja,12,24,
CR-016,GDV,no,4100,CRC,unidad,12,48,10
```

`10_ventas.csv` (invoice lines. Credit notes are negative or typed. Flow type is constant here, so the column could be omitted and answered once.)
```
fecha,codigo_producto,codigo_ubicacion,codigo_cliente,cantidad,unidad,tipo_flujo,tipo_documento,documento,linea,venta_neta
2026-11-02,CR-001,CEDIS-SJ,C-0042,24,unidad,venta,factura,F-88123,1,27600
2026-11-02,CR-001,CEDIS-SJ,C-0107,2,caja,venta,factura,F-88130,3,55200
2026-11-03,CR-001,CEDIS-SJ,C-0042,-6,unidad,venta,nota de credito,NC-1201,1,-6900
```
→ ledger bucket `(2026-11-02, CR-001, CEDIS-SJ)`: two customers, gross 24 and 48 (2 cases × 24). On 2026-11-03, 6 returned.

`11_inventario.csv`
```
fecha_corte,codigo_producto,codigo_ubicacion,existencia,lote,vencimiento
2026-12-13,CR-013,CEDIS-SJ,140,L2611A,2026-12-18
2026-12-13,CR-013,CEDIS-SJ,260,L2612B,2026-12-24
2026-12-13,CR-001,CEDIS-SJ,366,,
```
→ CR-013 on hand 400 (lots summed). Absent items handled per the recipe's `absent_items`.

`12_ordenes_abiertas.csv`
```
tipo_orden,orden,linea,codigo_proveedor,codigo_producto,codigo_ubicacion,fecha_orden,fecha_llegada_esperada,cantidad_pedida,cantidad_recibida,costo_compra,moneda
compra,OC-2026-118,1,IAN,CR-016,CEDIS-SJ,2026-11-20,2026-12-15,24,0,6.80,USD
compra,OC-2026-118,2,IAN,CR-018,CEDIS-SJ,2026-11-20,2026-12-15,1800,0,0.95,USD
produccion,OP-0091,1,,PT-10,PLANTA-1,2026-12-10,2026-12-17,500,0,,
```

`17_lista_materiales.csv`
```
codigo_producto_padre,codigo_componente,cantidad_por,por_cada,unidad,merma
PT-10,MP-200,0.85,1,kg,2%
PT-10,EMP-05,1,1,unidad,0.5%
```

---

## 8. Backward compatibility and rollout

### 8.1 v1 inputs mapped to v2

Every v1 endpoint and file keeps working and keeps its response shape. Each one becomes one or more v2 loads through
`backend/contract/v1_adapters.py`, and the response gains a `contract` block: `{loads: [...], gaps: [...]}` rendered as
`contract.v1.gaps`.

| v1 input (path) | v2 entities fed | Column mapping (aliases kept) | Gaps listed after load |
|---|---|---|---|
| Sales/training upload, `plantilla_stockai.csv` and any guided file (`/sessions/{id}/upload`, `/ventas`) | E10 (+ E11 history from `inventario`, + E08 from `lead_time`) | `sku→item_code`, `fecha/date→date`, `demanda/cantidad/ventas→quantity`, `tienda/store→location_code`, `inventario→on_hand_qty`, `costo→unit_cost`, `precio→unit_price`, `promo*→promo_flag/promo_code`, `region→locations.region` | document ids, customer, flow type (asked once, as T4 now asks), UoM |
| Stock file 03 (`POST /inventory/bulk`, variants A–F) | E01, E11, E06, E08 | E01: `display_name→item_name`, `category`, `brand`, `unit_of_measure→stock_uom`, `barcode`, `shelf_life_days`, `unit_volume_m3`, `unit_weight_kg`, `sale_price→list_price`, `unit_cost→standard_cost`. E11: `current_stock→on_hand_qty` (as_of = load date; `absent_items = unchanged` unless the user picks, the v1 behaviour). E06: `supplier→supplier_code` by normalised name, `unit_cost`, `moq`, `case_pack→pack_size`. E08: `min_stock→min_qty`, `lead_time_days` | supplier codes, currency, purchase UoM, order days, lots, inventory history |
| Suppliers 02 (`/suppliers/import`) | E05 | `nombre→supplier_name` (+ derived code), `tiempo de entrega→lead_time_days`, `desviacion entrega→lead_time_std_days`, `dias entre pedidos→review_period_days`, `dias de credito→payment_terms_days`, `condiciones de pago→payment_terms`, other columns unchanged | code, currency, order weekdays, min order value (+ `constraint_in_notes` hints) |
| Open POs 04 (`/po/import`) | E12 | `orden→order_ref`, `proveedor→supplier_code`, `sku→item_code`, `cantidad→ordered_qty`, `costo unitario→unit_cost`, `bodega→location_code` | **expected arrival** (derived from L, labelled), order date |
| Committed demand 05 (`/committed-demand/bulk`) | E14 (+ E09 auto) | `fecha_entrega→due_date`, `cantidad→open_qty`, `cliente→customer_code`, `probabilidad→probability`, `nota→note`; `kind=commitment`, `consumes_forecast=false` | order ref, ship-from location |
| Lots (`/lots/bulk`) | E11 lot rows | `lot_code`, `expiry_date`, `quantity→on_hand_qty` | — |
| ERP stock sync (`inventory_sync`, `fields.CANONICAL_FIELDS`) | E11 + E01 subset; masters → E03/E05/E06 | field names become contract ids (`current_stock→on_hand_qty`, …). Presets re-emit ids | as per entity |
| SQL sales sync (`sales_sync`) | E10 | recipe mapping | — |
| Inbound email / file drop | the entity of their recipe | recipe | — |

**v2 detection:** a manifest is present; or at least 80 % of the headers are exact `id`/`es` matches of one entity; or the file comes
from a v2 template (hidden `_contract` custom property in the xlsx). Otherwise the v1 adapter for the endpoint used applies.

**Data migration (one-off, idempotent):**

- backfill `warehouses.code`, `suppliers.code` (`derived`; `erp_code` is never backfilled — amended 2026-12-14) and `customers` from existing names
- create `items` from `inventory_stock`, reporting conflicts
- move `inventory_stock.case_pack` → `sku_suppliers.pack_size` where the item has a primary supplier (the column stays readable)
- materialise **every** existing dataset into the sales ledger with `source_id='legacy:<dataset_id>'`, so window replace has a base; a dataset materialises only from the sources bound to it (its lineage), so two datasets never sum into each other *(amended 2026-12-14, Wave B plan review C5)*
- all data backfills run as batched per-tenant worker jobs, never inside the boot-time migration run *(amended 2026-12-14)*

### 8.2 Trial path

`/prueba` → `POST /trial` is unchanged: the demo seed, 30 SKUs, 24 h, a sales-file quick upload through the v1 adapter. No
question beyond today's gate is added to the trial. The only visible change is the readiness card in its trial wording.

### 8.3 Work packages (build order)

| WP | Scope | Effort | Files likely touched | Depends on |
|---|---|---|---|---|
| WP1 | **Contract registry**: entity specs, ids/es/aliases, types, format parsers (number, date, weekday, pct, bool), `normalise_key`. Unify `stock_import.parse_number/has_decimal_comma/dot_is_ambiguous` behind it. Tests: every v1 alias resolves to the same field | M | new `ForecastingCore/forecasting_core/contract/{__init__,types,formats,entities,aliases}.py`; `backend/utils/stock_import.py`, `backend/inventory/bulk_import.py` (delegate) | Wave A T1/T7 merged |
| WP2 | **Load model**: `data_loads`, `data_load_issues`, `data_load_changes`, `load_recipes`; manifest; status machine; API `/contract/v2/loads*`; public surface tag; export public-api/MCP json | M | new `backend/contract/{loads,recipes,manifest,migrations}.py`, `backend/api/v1/data_contract.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `backend/scripts/export_public_api.py` outputs | WP1 |
| WP3 | **Staging worker**: streamed upload, sniff/preview (≤ 2,000 rows), job `contract_load`, chunked parquet staging, cross-row checks, rejected/affected file writer, pin `pyarrow` | L | new `backend/dataframes/contract_stage.py`, `backend/contract/jobs.py`; `backend/workers/worker.py`, `backend/utils/uploads.py`, `backend/requirements.txt` | WP2 |
| WP4 | **Validation and questions UX**: message codes, question cards, preview diff, rejected download, `/implementacion` load history | M | new `ForecastingCore/.../contract/validate.py`, `backend/contract/questions.py`; new `Frontend/src/app/implementacion/page.tsx`, `Frontend/src/components/contract/*`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts` | WP2, WP3 |
| WP5 | **Masters**: E01 (new `items`, dual-write), E02, E03 (warehouse cols), E05 (code matching), E06, E07, E08 (policy cols), E09 (new `customers` + backfill) | L | `backend/db/migrations.py`, new `backend/contract/apply_masters.py`; `backend/inventory/{warehouse_service,supplier_service,stock_defaults_service}.py`, `backend/inventory/service.py` (name matching) | WP3; B1 consumes E06/E08; B2 consumes E03 roles (columns can land first) |
| WP6 | **Sales ledger**: aggregation rules §4.4, window replace + shrink brake, flow-type routing per profile, dataset materialisation, migrate `sales_merge` callers (UI append, inbound email, file drop) | L | new `backend/dataframes/sales_ledger.py`; `backend/dataframes/sales_merge.py`, `backend/datasets/service.py`, `backend/workers/runner.py`, `backend/inbound_email/ingest.py`, `backend/file_drop/service.py`, `ForecastingCore/.../data/{gate,guidance}.py` | WP3; A-T4/T7 merged; B4 for presets (defaults to distribute before) |
| WP7 | **Inventory snapshots**: snapshot_replace, `absent_items`, zeroing brake, lots summed → `inventory_lots`, history into `inventory_snapshots` (+`as_of_date/source/load_id`), censoring reads history | M | `backend/api/v1/inventory.py` (bulk → adapter), `backend/dataframes/stock.py`, `backend/inventory_sync/apply.py`, `backend/inventory/lot_service.py`, `ForecastingCore/.../data/censoring.py` | WP3, WP5 |
| WP8 | **Open documents and receptions**: E12 (`order_type`, `expected_date`, open-book closing, ERP dedupe via `external_ref`), E13 (`reception_history`, LT obs with source/item), E14 (`committed_demand` cols), E15 | L | `backend/inventory/{bulk_import,reception_service,committed_demand_service,lead_time_stats}.py`, transfer service, `backend/db/migrations.py`, `committed_demand_migrations.py` | WP5; **C1** consumes expected dates; C5 consumes item-level σ_L |
| WP9 | **Templates**: generator (xlsx 4 sheets + CSV + bundles), endpoints, link from upload screens and docs | S–M | new `backend/contract/templates.py`; `backend/api/v1/data_contract.py`; `Frontend/public/` (keep `plantilla_stockai.csv` for v1) | WP1 |
| WP10 | **v1 adapters and gaps**: every v1 endpoint → v2 loads, `contract` block in responses, one-off data migration (§8.1) | M | new `backend/contract/v1_adapters.py`; `backend/api/v1/{inventory,inventory_import,committed_demand,configuration}.py` | WP5–WP8 per entity |
| WP11 | **Readiness and assumptions**: components, value weights, freshness, exposure maths, next best step, banners/badges/"Ver por qué" lines, readiness API | L | new `ForecastingCore/forecasting_core/policy/exposure.py`, `backend/contract/readiness.py`; `backend/inventory/setup_gaps_service.py`, status snapshot meta, `backend/inventory/defaults.py` (`preset`, `derived`), Frontend inventory/PO components | **B1** (ParamResolver provenance), WP5, WP8 |
| WP12 | **Feed parity**: recipes applied by email/file drop/syncs, header drift, 35-day window + checksum reconciliation, inventory_sync profiles target contract entities, presets emit ids | M–L | `backend/sales_sync/service.py`, `backend/inventory_sync/{fields,presets,masters,mapper}.py`, `backend/inbound_email/ingest.py`, `backend/file_drop/service.py` | WP2, WP6, WP7 |
| WP13 | **Manufacture entities**: E17 columns (scrap, yield, version, validity, location, cycle check), E18/E19 registered by the `plant` module, `order_type=production` | M | `backend/inventory/bom_service.py`, `backend/db/migrations.py`, `backend/modules/plant/*` | **B3** (ModuleManifest contract entities), D1 |
| WP14 | **Retail entities**: E04 calendars, E16 lanes (weekdays, cutoff, labelled default), E22 via `retail` module routing to E08 | M | `backend/db/migrations.py` (`transfer_lanes`), new calendar table, `backend/modules/retail/*` | **B2**, B3, D2 |
| WP15 | **Distributor entities**: E23 via `distributor` module, supplier incoterm/currency/container, shipment refs on E12 | S–M | `backend/modules/distributor/*`, `backend/fx/*` | B3, D3 |
| WP16 | **Promotions and supersessions**: E20 import into `promotions` (incl. historical flags), E21 new `item_supersessions` + stitching before training | M | `backend/inventory/promotion_service.py`, new `ForecastingCore/.../data/supersession.py`, `runner.py` | **C3**, **C6** |
| WP17 | **Docs and demo**: docs pages per entity (`Frontend/src/i18n/docs/start.ts`, `tutorial-inventario.ts`), manual, demo folder regenerated as v2 bundles per profile, GUIA | M | as listed, plus `StockAI-demo-*/generar_archivos.py` | WP9 |

**Order:**

1. WP1 → WP2 → WP3
2. WP4 ∥ WP9
3. WP5 → WP7 → WP6 → WP8 → WP10
4. WP11 (after B1), WP12
5. WP13–WP16 alongside their roadmap waves
6. WP17 last, and again at Wave E

Each WP ships with tests per CLAUDE.md:

- state asserted by DB query
- permission pairs on every mutating route
- the audit's synthetic cases (T-1 … T-11) as regression tests
- the §1.5 row invariant
- an idempotency test (same load twice → `no_changes`)
- the golden semáforo tests unchanged for a v1-only tenant

---

## 9. Decisions taken on the owner's behalf, and the remaining open questions

**Decided (reasoned, reversible):**

1. **Returns default to `net`,** consistent with Wave A T7. Gross is kept, so switching is a setting, not a reload.
2. **The location→location lane default stays 1 day,** now labelled. Changing it would move golden numbers without data.
3. **Spanish template headers are snake-case ids** (`codigo_producto`), not prose. They're exact, and they survive Excel round-trips.
4. **Go-live is a sign-off, not a threshold.** Requiring a score would be a gate.
5. **The item master becomes its own table** (`items`) with a dual-write period, rather than continuing per-warehouse duplication.

**Open for the owner:**

1. **Ruled by the controller (2026-12-13):** recurring feeds (file drop, SFTP, email, ERP sync) are measured per incoming delta,
   never against the whole history, because they append to the ledger; the initial historical backfill of an implementation
   runs as a chunked worker job and is bounded by the plan's dataset-size ceiling, not the per-upload ceiling. Tier numbers are
   unchanged. Original question: **Do file drop, SFTP and ERP syncs count against `max_dataset_size_mb`?** Today the ceiling is per upload. Three years of
   invoice lines may exceed 25 MB on `free`. The ceilings are commercial, so this spec leaves them as they are.
2. **Is the implementation self-service only, or does StockAI offer an assisted implementation?** The hours in §6.4 are
   company-side. An assisted offer would be a commercial decision outside this spec.

---

## 10. Sources (competitor patterns borrowed)

- Netstock, *Data interface requirements*: one CSV per object (`location, supplier, master, stock, group, sales, po,
  control` required; `customers, lots, co, transfer, bom, supersessions, pohist` optional), daily full refresh, master data
  extracted before transactions, `control.csv` metadata ≈ our manifest. <https://help.netstock.com/en/articles/12495625-data-interface-requirements>
- Netstock, *Sales history*: transaction lines with item, location, customer, order date, invoice date, quantity, cost and
  value of sales, transaction reference; returns as negative on the return date; ~3 years plus the current month; a monthly summary only as a fallback.
  <https://help.netstock.com/en/articles/12496289-data-interface-requirements-sales-history>
- GMDH Streamline, *Orders to receive*: one incoming-orders import whose order type (purchase/transfer/manufacturing)
  derives from the source and item type; the transfer lead time silently assumed as 1 day when there's no DC link (the pattern we make
  visible in E16). <https://gmdhsoftware.com/documentation-sl/imported-data-to-receive>
- Slimstock Slim4 (Dynamics 365 interface): separate stock, article, supplier-per-article order settings, closed-transaction
  history window, confirmed demand excluding RMAs, historical PO/transfer/production receipts.
  <https://innovation-product-documentation.azurewebsites.net/SL4-FileBasedSetup.html>
- Odoo, *Import data*: External ID makes re-imports update instead of duplicating (our document/entity keys); test before
  import (our preview diff); downloadable templates per object.
  <https://www.odoo.com/documentation/17.0/applications/essentials/export_import_data.html>
- RELEX and Kinaxis publish no public field-level specification. Third-party reviews describe heavy item/location/supplier master
  preparation as the main implementation cost, which is consistent with §6.4.
