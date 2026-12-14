# Business profiles — capability specification (retail · distribute · manufacture)

**Status:** design deliverable, 2026-12-14. No code. Owner instruction 2026-12-13: *"debemos incluir TODO lo que
necesiten, si hay algo extra opcional ok, pero si es necesario debemos tenerlo"*. Governs roadmap principle 6
(`docs/plans/2026-12-13-supply-chain-roadmap.md`): everything marked NECESSARY here ships in the first release of
its core foundation or module; only OPTIONAL items may ship later.

**Inputs:** `CLAUDE.md` "Owner decision 2026-12-13"; the roadmap (waves A–E); the wave-2 profile digest; the
repository read-only at `C:\Users\Jahir\Documents\forecasting` (citations below are `file:line` in that tree);
web research (sources §11, cited `[Sn]`). The data-contract v2 spec (`docs/specs/2026-12-14-data-contract-v2.md`)
appeared while this spec was being written. §8 uses its entity ids (E01–E23) and §8.2 lists the columns and
entities this spec needs that the contract does not yet define, for the contract to absorb. On naming, the
contract wins.

---

## 0. How to read this document

### 0.1 Classification

| Class | Meaning | Release rule |
|---|---|---|
| **N** | NECESSARY for every company of the profile: without it a company of that type cannot run its planning on StockAI (it keeps a parallel spreadsheet, or StockAI gives a wrong number). | In the first release of the foundation/module. |
| **N-SV(x)** | NECESSARY for the listed sub-vertical(s) only. Still in the first release: the owner's rule is about *needs*, and a sub-vertical's need is a need. Activated by data or segment preset, never by a gate. | In the first release. |
| **O** | OPTIONAL: improves results or saves time, but a company can plan correctly without it. | After the N set, any order. |
| **OUT** | Deliberately not built, with the reason (another system of record owns it). | Never, unless the owner reverses it. |

### 0.2 Sub-vertical codes

| Profile | Code | Sub-vertical |
|---|---|---|
| retail | R-GRO | supermarkets / fresh food |
| retail | R-PHA | pharmacies / drugstores |
| retail | R-HW | hardware / home improvement (ferreterías, home centers) |
| retail | R-FAS | fashion / apparel / footwear |
| retail | R-CON | convenience stores / minisúper |
| retail | R-ELE | electronics / appliances |
| retail | R-OMNI | any retailer also selling online (cross-cutting) |
| distribute | D-CPG | consumer goods (consumo masivo) |
| distribute | D-PHA | pharma / medical devices (droguerías, distribuidoras) |
| distribute | D-FOOD | food / cold chain (foodservice, cárnicos, lácteos) |
| distribute | D-AUTO | hardware & autoparts (repuestos, ferretería mayorista) |
| distribute | D-AGRO | agro inputs (agroquímicos, semillas, fertilizantes, veterinarios) |
| distribute | D-IMP | importers (any distributor whose main supply crosses a border) |
| manufacture | M-FB | food & beverage |
| manufacture | M-CPG | consumer goods (cleaning, personal care, cosmetics) |
| manufacture | M-PLA | plastics / packaging |
| manufacture | M-CHEM | chemicals (paints, agrochemical formulation, industrial) |
| manufacture | M-GAR | garments (confección, make-to-order, sizes/colours) |
| manufacture | M-CM | contract manufacturing (maquila / toll / private label for third parties) |
| manufacture | M-PROC / M-DISC | process (recipes, batches, co-products) vs discrete (assemblies, units) — cross-cutting |

### 0.3 Columns of the capability tables

- **Why** — the operational consequence without it, with a source (`[Sn]` web, `digest` = wave-2 research, `code` = verified in repo).
- **Acceptance** — testable; numbers are the fixture the test uses.
- **Data** — proposed contract entity.column (see §8).
- **Lives** — `CORE <wave item>` (core tables/backend, maths in `FC policy`), or `MOD plant|retail|distributor` (module, OFF until enabled; writes only its own tables; contributes through core Protocols).
- **Today** — path:line in the repo and status: `ABSENT`, `PARTIAL`, `EXISTS`, `EXISTS-OFF` (inside an OFF module), `BUGGY`.
- **Eff** — S (≤3 dev-days), M (1–2 weeks), L (3+ weeks).
- **Cost** — compute: `C0` CRUD/SQL only · `C1` arithmetic inside the status pass, O(rows) · `C2` per-planning-run batch job (seconds to a few minutes per tenant) · `C3` adds model training/feature cost.

Path shorthands: `mig` = `backend/db/migrations.py`; `inv/` = `backend/inventory/`; `FC/` = `ForecastingCore/forecasting_core/`; `svc` = `backend/inventory/service.py` (6,142 lines).

### 0.4 Decisions taken in this spec (owner should know)

1. **Segments under profiles.** `business_profile` gets an optional `segments` list (e.g. `["grocery_fresh","pharmacy"]`).
   A segment is only a second-level preset (more defaults, more vocabulary, more KPIs). Sub-vertical capabilities
   switch on by **data present** (a lot file, a size column, a catch-weight unit), never by the segment tag, so a
   company that forgets to tick "farmacia" but uploads lots still gets FEFO.
2. **Regulatory serialisation reporting is OUT.** StockAI does not report movements to ANMAT's SNT [S8], ANVISA's
   SNCM [S9] or equivalents; that is the ERP/WMS's legal duty (registration holders and each link report from
   their transactional system). What IS necessary for pharma planning, and is in: lot + expiry + GTIN (+ optional
   serial) on stock and receipts, sanitary-registration validity per item, quarantine/recall status that removes
   stock from availability, and recall lookup "which customers received lot X" from dispatch history.
3. **Catch weight is core, not a module** (CORE-13): a meat/cheese distributor, a supermarket deli and a cold-cuts
   plant all need it, and it touches UoM in the semáforo itself.
4. **Matrix items (style × size × colour) are core** (CORE-17): fashion retail and garment plants both need them
   and the grouping affects forecasting (forecast style-colour, split by size curve [S3]).
5. **Several roadmap "Then/Later" items are re-classified NECESSARY**: fresh daily ordering (R-GRO), push
   allocation CEDIS→stores, store clusters → stays O, new-store forecasting (N, simple clone), fashion season buy
   and markdown (N-SV R-FAS), co-/by-products (N-SV M-FB/M-CHEM), subcontracting (N-SV M-CM and any plant that
   outsources an operation), campaign/product-wheel minimum runs (N-SV M-PLA/M-CHEM/M-FB), regulatory
   lot/GTIN data (N-SV D-PHA), consignment-out (N-SV D-PHA/D-AUTO), customer credit hold (N-SV D-AGRO),
   returnable packaging (N-SV M-FB beverages). Finite scheduling, DDMRP, planogram import, cannibalisation,
   weather, VMI stay **O**.
6. **Returns never reduce demand silently.** Credit-note / return rows are stored apart from sales
   (`qty_returned` next to `qty_gross`, contract §4.4). The demand series follows the contract's default
   `returns_policy=net` (Wave A T7) and "Ver por qué" says so; the R-FAS, R-ELE, R-OMNI and D-AUTO presets switch to
   `gross` plus resaleable returns as a delayed supply (CORE-11), because their returns arrive weeks later and are
   not all restockable. Today negative rows are netted, zeroed or dropped by user choice (`FC/data/gate.py:100-103`).
7. **Mobile = the existing PWA**, not native apps (`Frontend/src/lib/pwa.ts`, `Frontend/src/app/manifest.ts`).
   Necessary mobile flows are listed in CORE-28; they must work on a 360 px screen and with a camera barcode scan.
8. **Multi-company** uses the existing holding/subsidiary model (`backend/organizations/`) plus
   `warehouses.legal_entity` (`mig:1084-1085`); an intercompany move is a transfer with a transfer price, not a PO.
9. **Customer credit limits** (D-AGRO) only *annotate* committed demand probability and allocation; StockAI does
   not become a credit system.
10. **No per-sub-vertical module.** Three modules only (`plant`, `retail`, `distributor`) as CLAUDE.md fixes;
    sub-vertical depth lives inside them or in core, switched by data.

---

## 1. Shared core capabilities (all profiles)

These are built once in core (tables + backend orchestration, maths in `FC/policy/`), because at least two
profiles need them or because the semáforo itself must understand them. Profile modules consume them.

| ID | Capability | Class | Why (consequence without it; source) | Acceptance criteria | Data | Lives | Today | Eff | Cost |
|---|---|---|---|---|---|---|---|---|---|
| CORE-01 | Business profile + segments (combinable) and preset application with preview | N | Every company starts from distributor defaults: a retailer's store lane gets supplier LT 15 d, a plant gets no dependent demand (digest). | `business_profile={"profiles":["retail","manufacture"],"segments":["grocery_fresh"]}`; apply shows "412 SKUs change service level 0.95→0.97" before writing; every written value has source `preset`; removing a profile reverts only values still `preset`; menu item count identical for all profile combinations (test). | `tenants.settings.business_profile` | CORE B4 | ABSENT (`tenants.settings` JSONB exists, `mig:163`) | M | C0 |
| CORE-02 | Parameter resolver with provenance (SKU×loc > SKU > supplier×loc > supplier > category > location role > global > preset > system) | N | Presets, overrides and learned values cannot coexist; "Ver por qué" cannot say where a number came from. | Golden test: every semáforo number on 3 fixture tenants identical before/after; each resolved value returns `{value, source, scope}`; `preset` and `default` sources render distinctly. | `planning_rules(scope_type, scope_id, param, value, source)` | CORE B1 + FC policy | PARTIAL: sources user/file/supplier_rule/learned/default `inv/defaults.py:82-92`; cascade `stock_defaults` `mig:1213`; thresholds `inv/signal_thresholds.py` | L | C1 |
| CORE-03 | Location model: role (`cedis`, `store`, `plant`, `warehouse`, `customer_site`, `subcontractor`, `in_transit`), parent, legal entity, country, timezone, storage classes | N | Without roles a store and a CEDIS share one policy; without `customer_site`/`subcontractor` consignment and maquila stock is invisible or counted as own available stock. | A store with parent CEDIS-1 resolves LT from lane CEDIS-1→store; stock at a `customer_site` location is excluded from "available to sell" but included in "owned"; unknown store in sales file listed as warning with row count, never dropped (today dropped `svc:3393,3404,3472`). | `locations(code, name, role, parent_code, legal_entity, country, tz, temp_classes)` | CORE B2 | PARTIAL: `warehouses` `mig:541-548` (name, is_default), `demand_share` `mig:895`, `legal_entity` `mig:1084-1085` | M | C0 |
| CORE-04 | Supply type per item×location and sourcing rules: `buy` (primary + alternates, split %), `make` (plant/line), `transfer` (source location + lane) | N | A store SKU supplied by CEDIS produces a supplier PO; a DSD item (bread, beverages) produces a CEDIS transfer that never happens; plant items never get "PRODUCIR" (digest). | Store item `transfer` from CEDIS → transfer proposal, not PO; same item `buy` at store (DSD) → PO with store as ship-to; `make` at plant → PRODUCIR; alternates used when primary LT misses the need date (C1). | `item_locations.supply_type, source_location, primary_supplier, alt_suppliers` | CORE B2 + C1 | PARTIAL: `sku_suppliers.is_primary` `mig:495-509`; recommendation reads primary only `svc:2648-2656`; lanes default 1 day free `inv/transfer_lane_service.py:31-36` | M | C1 |
| CORE-05 | Time-phased inventory position (daily 0–28 d, weekly to horizon): on hand + scheduled receipts (PO lines, transfers, production orders) − committed by due date | N | A PO arriving day 20 "covers" a shortage on day 12; committed orders treated as a rate (digest; roadmap C1). | Fixture: stock 30, demand 5/d, PO 100 due day 20, LT 10 → PEDIR_YA with reason `late_receipt` and shortage date day 6; committed 40 due day 3 consumes stock before forecast. | `open_purchase_orders.expected_date`, `open_transfers.expected_arrival`, `production_orders.due_date`, `open_customer_orders.due_date` | CORE C1 | PARTIAL: transfers `expected_arrival` `mig:1079-1080`; PO lines lack expected date; per-commitment outlook `backend/fulfillment/core.py` | L | C1–C2 |
| CORE-06 | `DemandSource` Protocol (forecast, committed, dependent/BOM, child locations, module-provided) | N | Every new demand kind edits `svc` by hand (7+ files per module, digest). | Registering a fake source in a test adds its quantity with provenance to one SKU and nothing else changes; core imports no module (grep test). | — | CORE B3 | ABSENT | M | C1 |
| CORE-07 | `SupplySource` Protocol + `ModuleManifest` at startup | N | Same as CORE-06 for receipts/production/imports. | Module manifest registers routes, tables, sources; `tenant_modules` OFF ⇒ source returns nothing. | `tenant_modules` | CORE B3 | PARTIAL: static `MODULES` tuple `backend/modules/registry.py:16-30`; switch table `backend/modules/migrations.py:8` | M | C0 |
| CORE-08 | Customer dimension: customer master (segment, channel, priority tier, ship-to, credit limit, MRSL days, price list), demand per customer, open customer orders from ERP | N | No fill rate per customer, no allocation by priority from real orders, profiler may take `cliente` as the series key (verified `FC/data/profiler.py:794`). | Upload with 40 customers → forecast stays per item×location, customer kept as attribute; fill rate per customer computed from orders vs dispatches; 3 ERP open orders appear in committed demand with customer id. | `customers(code, name, segment, channel, priority_tier, ship_to_location, credit_limit, mrsl_days, price_list)`; `sales_history.customer_code`; `open_customer_orders` | CORE C4 | PARTIAL: free-text `committed_demand.customer` (`inv/committed_demand_migrations.py:9-27`); `allocation_customer_priorities` (`inv/stock_allocation_migrations.py:21`); customer portal (`inv/customer_portal_service.py`) | L | C1 |
| CORE-09 | Flow & document type on history: `sale`, `dispatch` (sell-in), `consumption`, `return`, `transfer_out`, `sample`, `write_off`; per-profile default of which flows are demand | N | Transfers CEDIS→store counted as CEDIS demand AND store demand (double count); production consumption missing for raw materials (digest). | File with `tipo_doc` NC/DEV → `return`; CEDIS transfers excluded from CEDIS demand when its stores are modelled (no-double-count test: network total = Σ store sell-out ± 0.5 %). | `sales_history.flow_type, doc_type, doc_number` | CORE C4 | PARTIAL: negatives net/zero/drop `FC/data/gate.py:100-103`; Wave A T4 "dispatches not silently sales" | M | C0 |
| CORE-10 | Returns stored apart from sales (customer returns, returns-to-vendor) with reason and resaleable flag; explicit `returns_policy` | N | Unlabelled negatives net demand silently; RTV counted as sales; damaged (non-restocked) returns cut demand that was real. | 1,000 sold / 200 returned → stored `qty_gross` 1,000 and `qty_returned` 200; demand 800 under `net` (default), 1,000 under `gross`, and "Ver por qué" names the policy; RTV reduces stock, never demand. | `sales.document_type=credit_note` (E10) + new `sales.return_reason`, `sales.resaleable` (§8.2) | CORE C4 | PARTIAL (gate options above); ABSENT as a flow | S | C0 |
| CORE-11 | Return forecasting and resaleable returns as supply (after inspection lag) | N-SV(R-FAS, R-ELE, R-OMNI, D-AUTO, D-PHA) | Online fashion/electronics returns are large; ignoring the inflow over-buys, ignoring the rate under-plans net demand. | Active with `returns_policy=gross` (segment preset) so nothing is counted twice: return rate per item×channel over 180 d; expected resaleable returns enter the time-phased position at `date + inspection_days` (default 7) with source `learned`. | `returns`, `item_locations.inspection_days` | CORE C3/C4 | ABSENT | M | C1 |
| CORE-12 | Units of measure and conversions (base, purchase, sales, production; case/inner/pallet/layer) | N | Buy in cases of 24, sell in units, consume in kg: without conversions every quantity is wrong by a factor (roadmap C6; digest "UoM label only"). | Item `ACEITE-1L`: base `un`, purchase `caja`=12, pallet=60 cajas; PO suggests 7 cajas (84 un) not 84 cajas; BOM in g consumes kg stock correctly (1,500 g = 1.5 kg). | `item_uoms(item, uom, factor_to_base, kind, gtin)` | CORE C6 | PARTIAL: `unit_of_measure` label `mig:536-537`; `case_pack` `inv/purchase_constraint_migrations.py:11` | M | C1 |
| CORE-13 | Catch weight (dual UoM: counted units + variable weight) | N-SV(R-GRO, D-FOOD, M-FB meat/cheese/cold cuts) | Planning in pieces when sales and invoices are in kg (or vice-versa) mis-states demand by the weight spread; conversion is not constant per unit [S6][S7]. | Item `JAMON-PZ`: catch unit `pieza`, inventory unit `kg`, nominal 4.5 kg, min 4.0, max 5.0; average learned from last 20 receipts (e.g. 4.62); forecast in kg, PO in pieces = ceil(kg/4.62); stock shown in both. | `item_uoms.kind='catch'`, `nominal_weight, min_weight, max_weight`; receipts with `weight` | CORE C6 | ABSENT | M | C1 |
| CORE-14 | Lots and expiry for every stock origin (received, produced, transferred) + FEFO + lot status (`released`, `quarantine`, `blocked`, `recalled`) | N-SV(R-GRO, R-PHA, R-CON, D-PHA, D-FOOD, D-CPG food/cosmetics, M-FB, M-CPG, M-CHEM) | Expired/quarantined stock counted as available → missed orders; pharma inspections require lot + expiry on every movement [S10]. | Lot in `quarantine` excluded from available, included in on-hand; FEFO at-risk units as today; transfer keeps lot; produced lot expiry = production date + shelf life. | `lots(item, location, lot_code, expiry_date, manufacture_date, status, qty, gtin, serial?)` | CORE C6 | PARTIAL: `inventory_lots` (no status, purchase-only) `inv/shelf_life_migrations.py:19-32`; FEFO maths `inv/shelf_life_math.py:24-145`; daily alert `inv/lot_service.py:218-273` | M | C1 |
| CORE-15 | Minimum remaining shelf life (MRSL) per customer/channel and at receipt | N-SV(same as CORE-14) | Large customers contract a minimum remaining life at delivery [S5]; stock below it is unsellable to them though "available"; receipts below MRSL must be refused [S4]. | Customer `SUPER-A` MRSL 60 % of life (or 45 d): a lot with 30 d left counts 0 for SUPER-A orders and full for `TIENDA-B` (MRSL 15 d); purchase cap reduces order so units reach SUPER-A with ≥45 d. | `customers.mrsl_days or mrsl_pct`, `items.receipt_mrsl_days` | CORE C4/C6 | ABSENT (shelf-life cap exists `inv/shelf_life_math.py:91-130`) | M | C1 |
| CORE-16 | Stock status and ownership buckets: available, reserved, quality hold, damaged, consigned-in (supplier-owned), consigned-out (at customer), in transit | N | Damaged/held stock inflates availability; consignment distorts capital figures [S18]. | Snapshot with 100 available, 10 damaged, 20 consigned-in: position 120 for availability, capital 100×cost (consigned-in at 0 capital). | `inventory_snapshot.status, owner` | CORE B2/C1 | PARTIAL: one `current_stock` per row `mig:385-399`; reservations advisory `inv/stock_allocation_migrations.py:61` | M | C1 |
| CORE-17 | Matrix items: style → variants by attributes (size, colour, flavour, presentation) with size curves | N-SV(R-FAS, M-GAR; also R-HW paint bases, R-ELE storage variants) | Size-level series are too sparse; forecasting style-colour and splitting by size curve is standard; splitting safety stock linearly under-serves fringe sizes [S3][S23]. | Style `CAM-001` × 3 colours × 6 sizes: forecast at style-colour, split by curve learned per store cluster with fallback to category curve; SS computed per size (not split); order matrix grid editable. | `items.style_code, attr_size, attr_colour`; `size_curves(scope, style or category, size, share)` | CORE C3/C6 + FC | ABSENT | L | C1–C3 |
| CORE-18 | Supersession & interchangeables (old→new with factor and date; two-way interchange groups) | N | Forecast tracks a part number that no longer exists; new code starts with no history [S12][S13]; packaging changes in CPG do the same. | `A→B` factor 1 on 2026-03-01: B's training history includes A's ×1 before that date; A gets no PEDIR after its stock runs out; interchange group shares stock in availability check. | `supersessions(old_item, new_item, factor, effective_date, type)` | CORE C6 | ABSENT (analogies exist `inv/analogy_service.py:72-215`) | M | C1 |
| CORE-19 | Item lifecycle and NPI: `items.lifecycle_status` (`new`, `active`, `phase_out`, `discontinued`, E01) + per-location `planning_status` (`plan`, `do_not_reorder`, `phase_out`, `not_stocked`, E08), launch/end dates; analogy forecast for new items | N | Discontinued items keep getting PEDIR; new items stay SIN_DATOS until history exists. | `discontinued` ⇒ no purchase signal, stock shown as run-down; `new` with analogy ⇒ forecast from references (exists); launch date in future ⇒ demand starts that day. | `items.lifecycle_status, launch_date, end_date` | CORE C6 | PARTIAL: analogies `inv/analogy_service.py`, `FC/inference/analogy.py` | S | C0 |
| CORE-20 | Calendars: national holidays per country, location working days, supplier order & delivery days, store delivery days, plant shift calendar | N | Orders suggested for a holiday; lead times counted in calendar days when the supplier works 5 days; store delivery days drive review period. | Supplier delivers Tue/Fri ⇒ review period 3–4 d by day; MX holiday 16-Sep ⇒ no delivery that day, LT pushed; plant 2 shifts × 5 d ⇒ capacity per week. | `calendars(code, country, date, is_working)`; `suppliers.order_days, delivery_days`; `locations.delivery_days` | CORE B2/C2 | PARTIAL: commercial events catalog CR default + AR/CL/DO/EC/GT/MX/PA/PE `inv/calendar_catalog.py:12,569-573`; holidays for delivery dates `inv/recurring_delivery_dates.py:22,89-93`; `suppliers.review_period_days` `mig:1718` | M | C0 |
| CORE-21 | Multi-currency: item/supplier currency, FX at PO date and at receipt, valuation in base currency | N | Every LatAm importer buys in USD; money totals in mixed currencies are wrong. | PO in USD at 17.20 MXN; receipt at 17.90 shows FX variance; budget and OTB consume base currency; missing rate ⇒ "≥ X" (rule exists). | `suppliers.currency`, `item_suppliers.currency`, `fx_rates` | CORE B6/C2 | PARTIAL: `backend/fx/service.py:26-158`, PO line currency/value_base `backend/fx/migrations.py:37-64`, floor rule `inv/value_completeness.py` | S | C0 |
| CORE-22 | Multi-company (legal entities) with consolidated view and intercompany transfers at a transfer price | N-SV(groups with ≥2 legal entities: importer + distributor, plant + commercial company) | Stock of company A cannot be "transferred" to company B without an invoice; consolidated planning hides that. | Transfer between locations of different `legal_entity` ⇒ flagged intercompany with transfer price; holding view sums subsidiaries; each entity's POs separate. | `locations.legal_entity`; `legal_entities(code, currency, tax_id)` | CORE B2 | PARTIAL: holding/subsidiary `backend/organizations/`; `warehouses.legal_entity` `mig:1084-1085`; entity read in transfers `inv/transfer_service.py:40-43` | M | C0 |
| CORE-23 | Price and promotion as known-future demand drivers; price lists per channel/customer | N-SV(all retail; D-CPG; M-CPG) | Promo weeks look like random spikes; a price list change moves demand and is invisible to the model (roadmap C3). | Backtest on fixture with 8 promos: promo-week MAPE improves ≥15 % vs no-feature model; planned promo uplift visible in "Ver por qué"; price list effective date read as feature. | `promotions`, `price_lists(code, item, price, valid_from, valid_to)`, `sales_history.price, promo_flag` | CORE C3 + FC | PARTIAL: planned promotions with learned uplift `inv/promotion_service.py`; elasticity in OFF module `backend/modules/pricing/` | M | C3 |
| CORE-24 | Service policy by ABC×XYZ class with editable targets (cycle or fill rate) | N | One 0.95 for all items over-stocks C items and under-serves A items. | Matrix 3×3 with defaults per preset; change of a cell previews SKU count and capital delta. | `planning_rules` | CORE C5 | PARTIAL: `inv/service_level_classes.py`, `inv/service_target.py:38-45`, `inv/abc_xyz.py` | S | C1 |
| CORE-25 | Ordering policy: (s,S) split, order days, min order value, truck/container fill, rounding mode, pallet/layer | N | Crossing the reorder point orders 1 unit; orders on days the supplier does not take orders (roadmap C2). | Crossing ROP orders ≈ R·d̄; MOV 5,000 respected in default suggestion; rounding "up to layer" when ≥80 % of a layer. | `suppliers.order_days, min_order_value, rounding_mode`; `item_uoms` pallet/layer | CORE C2 + FC policy | PARTIAL: `inv/purchase_constraint_migrations.py:11-34`; `FC/business/purchase_constraints.py`; MILP `FC/business/optimizer.py` | M | C1–C2 |
| CORE-26 | Stockout censoring / lost-sales recovery per location | N | Store and branch stockouts are learned as demand collapse; 8.3 % average retail OOS [S2]. | Days with stock 0 and sales 0 flagged censored only when stock history is mapped; recovered demand visible; store-level stock history used. | `inventory_snapshot` per location/day | CORE C3 + FC | PARTIAL: `FC/data/censoring.py:7-22` (needs stock history) | S | C1 |
| CORE-27 | Role templates and approval templates per profile | N | A store manager, a plant planner and a buyer need different write rights and approval paths. | Templates `comprador`, `jefe_de_tienda` (location-scoped), `planificador_planta`, `jefe_de_bodega`, `gerente` installable in one click; approval rule "store order > 2× suggested needs area manager". | `custom_roles`, `po_approval_rules` | CORE B4 | EXISTS mechanisms: `custom_roles` `mig:282`, `user_permissions` `mig:270`, location scope `backend/auth/warehouse_scope.py`, approvals `inv/po_approval_service.py`, chains `inv/cost_center_migrations.py:31-79` | S | C0 |
| CORE-28 | Mobile task flows (PWA): review/adjust/approve suggested order, receive with scan, count with scan, record shrink, report production | N | Store managers and plant floor do not sit at a desk; without mobile the suggestion is re-typed on paper. | Each flow usable at 360 px, one hand, camera barcode scan, offline queue for counts (`Frontend/public/offline.html` pattern); approve a 40-line store order in <2 min in a walk-through. | — | CORE (Frontend) | PARTIAL: PWA `Frontend/src/lib/pwa.ts`, `Frontend/src/app/manifest.ts`; phone count `inv/stock_count_service.py:1-12`; `/conteo-fisico` | M | C0 |
| CORE-29 | KPI framework with formulas per profile (§7.3) | N | Each role measures itself differently; without its KPI the product does not answer "how am I doing". | Every KPI has formula, grain, period, source rows, and a "Ver por qué"; values reproduce a hand computation on fixtures. | derived | CORE B4/E | PARTIAL: dead capital `inv/dead_capital.py`, ROI `inv/roi_service.py`, accuracy snapshots `mig:369` | M | C1 |
| CORE-30 | Data contract v2 + readiness score per profile | N | Owner: real accounts go through full implementation (CLAUDE.md). | See data-contract spec; per profile checklist §8. | all | CORE B0 | PARTIAL: ERP presets `backend/inventory_sync/presets.py:305-369`; `inv/setup_gaps_service.py` | L | C0 |
| CORE-31 | Scale: per-series forecast table, incremental snapshot, ABC-budgeted training | N | 5,000 SKUs × 30 stores = 150k series; today one zlib blob decoded per call (digest). | 150k series status in <10 s warm; training budget −70 % CPU on C items. | `forecast_series` | CORE B5 | PARTIAL: `inv/status_snapshot.py` | L | reduces C2/C3 |
| CORE-32 | ERP round trip: receipts, PO status, open customer orders, production orders, costs from invoices | N | Received POs counted twice; stale open orders (roadmap B6). | ERP receipt closes PO line; invoice price updates cost with currency. | `receipts_history`, `open_*` | CORE B6 | PARTIAL: `backend/po_erp/`, `backend/inventory_sync/`, e-invoices `inv/einvoice_service.py` | L | C0 |
| CORE-33 | Exception alerts by role and location (who gets what, when, by which channel) | N | A store manager gets the whole company's alert or none. | Alert routing by location scope; daily digest per role; WhatsApp/email per user preference. | `alert_subscriptions` | CORE | PARTIAL: daily loop `backend/workers/worker.py`, `backend/notifications/` | S | C0 |
| CORE-34 | Storage capacity per location and temperature class (pallet positions, m³) | N-SV(D-FOOD, D-PHA, D-AGRO, D-IMP, R-CON backroom, M-FB) | Pre-season or container buys exceed the warehouse; cold rooms overflow. | Suggested receipts by week vs capacity per class; overflow week flagged with m³ excess; optimizer respects it when enabled. | `locations.capacity_by_class`; `items.unit_volume_m3, temp_class` | CORE C2 | PARTIAL: `unit_volume_m3`, `unit_weight_kg` `inv/purchase_constraint_migrations.py:14-17` (supplier truck only) | M | C1 |
| CORE-35 | Temperature class / handling class per item and location capability (ambient, chilled, frozen, controlled 15–25 °C, hazmat) | N-SV(D-FOOD, D-PHA, R-GRO, M-FB, M-CHEM) | A transfer proposal to a store without freezer; a cold lane without cold capacity. | Transfer/allocation never proposes `frozen` items to a location without `frozen` capability; error lists the item. | `items.temp_class, hazmat_class`; `locations.temp_classes` | CORE B2 | ABSENT | S | C0 |

---

## 2. Retail profile (`retail`)

Target: chains of 3–50 stores (supermarkets, pharmacies, hardware, fashion, convenience, electronics), with or
without a CEDIS, often with some direct-store-delivery (DSD) suppliers. Benchmarks: RELEX, Celes (CO, store
replenishment for 8,500+ stores [S19]), Netstock retail [S21], Inventory Planner, SAP F&R, Oracle AIP.

| ID | Capability | Class | Why (consequence; source) | Acceptance criteria | Data | Lives | Today | Eff | Cost |
|---|---|---|---|---|---|---|---|---|---|
| RET-01 | SKU×store forecast with correct σ per store (no linear share), champion per series, reconciliation to CEDIS | N | Small stores get SS ≈3× too low (4.9 vs 15.6 units) because σ is scaled by share (digest, `svc:3533-3534`, `:1990`). | Fixture store with 10 % share: σ from its own series (or √-scaled pooled), SS within ±10 % of hand calc; store forecasts sum to CEDIS forecast ±1 % after MinT/proportional reconciliation. | `sales_history(location=store)` | CORE C3 + FC | BUGGY: share scaling `svc:3530-3534`; champion per SKU `svc:5430`; store mode `inv/series.py:18-46` | L | C2–C3 |
| RET-02 | Demand share per SKU×store learned from history (not one number per store) | N | One `demand_share` per warehouse ⇒ phantom PEDIR_YA where a store does not carry the SKU (digest). | SKU never sold in store 7 in 180 d and not ranged ⇒ share 0, no signal; share recalculated each run. | derived from `sales_history` | CORE B2 | BUGGY: `warehouses.demand_share` `mig:895`, `inv/warehouse_service.py:180-203` | S | C1 |
| RET-03 | Ranging / assortment per store with effective dates (listed, delisted, seasonal listing) | N | Without ranging, the system orders items a store does not sell or has not space for; new listings get no initial fill. | Item listed in stores 1–5 from 2027-01-10: initial fill = presentation min on that date; delisted item gets no order and its stock is proposed for transfer back. | `store_assortment(item, location, ranged, valid_from, valid_to)` (E22) | MOD retail | ABSENT | M | C0 |
| RET-04 | Store order & delivery calendar (order day, delivery day, cut-off) driving review period and lead time per store | N | Store replenishment is by day of week; review period of the supplier is wrong for stores (digest: "review calendar only per supplier"). | Store delivered Mon/Thu from CEDIS: R = 3 or 4 d depending on day; order proposed on order day only; holiday shifts delivery (CORE-20). | `locations.order_days, delivery_days, cutoff_time` per source | CORE B2/C2 | ABSENT per store | M | C1 |
| RET-05 | Presentation (display) minimum, facings and shelf capacity (max); promotional display stock | N | Target stock below what fills the shelf looks empty; above the shelf, it sits in backroom (Oracle `max(SS, PS)`, digest). | Order-up-to = max(SS+cycle, presentation_min) capped at shelf_max + backroom allowance; promo display stock added only during the promo window. | `item_location_policy.display_min_qty, max_qty` (E08), `store_assortment.facings` (E22), new `backroom_max_qty` (§8.2) | MOD retail (params via CORE-02) | PARTIAL: `min_stock` floors SS per SKU×warehouse `mig:391` | S | C1 |
| RET-06 | Direct-store-delivery (DSD) items vs via-CEDIS, per item×store | N | Bread, dairy, beverages, snacks often arrive direct from supplier route sales; modelling them via CEDIS proposes impossible transfers. | Item `PAN-01` `buy` at each store from supplier `BIMBO` with store delivery days; CEDIS gets no requirement for it. | `item_locations.supply_type='buy'` | CORE B2 (CORE-04) | ABSENT | S | C0 |
| RET-07 | DRP: CEDIS gross requirement from time-phased store net needs → supplier POs | N (chains with a CEDIS) | Without it the CEDIS forecasts its own "demand" (transfers), lagging stores and double-counting (digest). | 10 stores' net needs by date offset by lane LT aggregate to CEDIS requirement per week; CEDIS PO = net of CEDIS stock and open POs; trace from PO line to store needs. | `locations.parent`, lanes, `item_locations` | MOD retail (via DemandSource child-locations) | ABSENT (transfer pass `svc:3820`) | L | C2 |
| RET-08 | Push allocation CEDIS→stores: initial distribution, shortage fair share, launch allocation | N | When CEDIS has less than stores need, first-come wins; launches are hand-split in Excel. | CEDIS 100, stores need 160 ⇒ allocation by need ratio with min presentation first; launch quantity split by store share or cluster; result is a transfer proposal per store. | uses `assortment`, store needs | MOD retail (maths FC) | PARTIAL: customer allocation `inv/allocation_core.py` (customers, not stores) | M | C1 |
| RET-09 | Store pack rounding (inner pack, case, roll cage / tote) | N | Stores receive in inners; rounding to supplier case over-stocks small stores. | Store order rounded to inner of 6 from CEDIS; to case of 24 for DSD; roll-cage fill shown per store delivery. | `item_uoms` inner/case; `locations.cage_m3` | CORE C2 (CORE-12) | PARTIAL: `case_pack` only | S | C1 |
| RET-10 | Promotions in store orders: uplift, pre-promo build, display stock, post-promo dip, promo end clean-down | N | Promo stock out in week 1 and leftover after; post-promo dip ignored over-orders. | Planned promo 14 d at +80 % ⇒ store order arrives ≥1 R before start; post-promo 7 d at −15 % (learned or preset); leftover projected. | `promotions(location scope)` | CORE C3 + MOD retail | PARTIAL: `inv/promotion_service.py`, siblings evidence read-only `FC/evaluation/promotion_siblings.py:5-6` | M | C1–C3 |
| RET-11 | Phantom inventory detector suggesting counts | N | 65 % of store records inaccurate in a 37-store study [S1]; a phantom unit blocks replenishment forever. | SKU with stock>0, normal rate ≥0.5/d, zero sales for > 3× expected gap ⇒ "posible inventario fantasma" with probability; one click creates a count task (CORE-28). | `inventory_snapshot`, `sales_history` daily | MOD retail | ABSENT (counts exist `inv/stock_count_service.py`) | S | C1 |
| RET-12 | Shrink reasons incl. theft/unknown, markdown, waste; shrink rate as planning input | N | Without unknown loss, the system believes stock that is gone; shrink % per category needed for order-up-to. | Reasons add `theft_unknown`, `markdown_waste`, `damaged_customer`; shrink rate per item×store learned and added to demand as `shrink` flow with provenance. | `inventory_adjustments.reason` | CORE | PARTIAL: reasons breakage/expiry/self_consumption/gift `inv/shrinkage_service.py:29-38` | S | C1 |
| RET-13 | Fresh / perishable daily ordering (newsvendor with waste cost vs lost margin, weekday profile, shelf life in days) | N-SV(R-GRO, R-CON, R-PHA cold) | Short shelf life prevents buffer stock; weekday patterns dominate; grocers cut 10–40 % spoilage with forecast-based ordering (vendor claim) [S14]. | Item life 3 d, margin 30 %, waste cost 70 %: order = critical-fractile quantile (0.30) of 1–3 d demand by weekday; waste % and availability tracked per item×store; daily order cycle. | `items.shelf_life_days`, `item_locations.order_frequency='daily'` | MOD retail (maths FC policy) | PARTIAL: shelf-life purchase cap `inv/shelf_life_math.py:91-130` | M | C1 |
| RET-14 | Catch-weight items at store (deli, butcher, cheese) | N-SV(R-GRO) | See CORE-13. | Deli item sold in kg, received in pieces: both views consistent. | CORE-13 | CORE C6 | ABSENT | — (CORE-13) | C1 |
| RET-15 | Size/colour replenishment with size curves per store cluster; broken-size detection | N-SV(R-FAS) | Size-level SS split from style-colour under-serves fringe sizes [S3]; broken size runs kill sell-through. | Style-colour forecast × curve; SS per size; "talla rota" alert when ≥2 core sizes at 0 in a store with ≥30 % season left; transfer to consolidate sizes. | CORE-17 | CORE-17 + MOD retail | ABSENT | M | C1–C3 |
| RET-16 | Season buy plan & open-to-buy (pre-season buy by category×month, in-season chase, end-of-season) | N-SV(R-FAS; also R-HW garden/school season) | Fashion bets most of the season before it starts; without OTB, re-buys overspend. | OTB = planned sales + planned end stock + markdowns − start stock − on order, per category×month; PO consumes OTB with warnings, never blocks (budget rule `inv/purchase_budget_service.py:1-12`). | `otb_plan(category, month, planned_sales, planned_end_stock, planned_markdown)` | MOD retail (shares OTB maths with DIS-17) | PARTIAL: purchase budgets with cap `inv/purchase_budget_service.py` | M | C0 |
| RET-17 | Markdown / clearance recommendation for end-of-season and slow movers | N-SV(R-FAS, R-ELE); O for others | Without markdown timing, season leftovers become dead capital. | Weeks of supply > remaining season ⇒ markdown step suggested respecting min margin; result fed back as price feature. | `price_lists`, `markdowns` | MOD retail using `backend/modules/pricing/clearance.py` logic (cross-module read via core Protocol) | EXISTS-OFF: `backend/modules/pricing/clearance.py` | S | C1 |
| RET-18 | Pharmacy: lot/expiry FEFO, near-expiry return-to-supplier window, controlled-substance flag, generic-substitution group | N-SV(R-PHA) | Expired medicines are a loss unless returned within the supplier window; controlled items need separate approvals; generics substitute at counter (demand transfers). | Lot expiring in < `rtv_window_days` (preset 90) ⇒ "devolver al proveedor" suggestion; controlled items require approver role on PO; substitution group shares demand when one is out of stock. | CORE-14; `items.controlled_class`, `items.substitution_group`; `suppliers.rtv_window_days` | CORE-14 + MOD retail | PARTIAL: lots/FEFO `inv/lot_service.py` | M | C1 |
| RET-19 | Hardware/home improvement: long-tail intermittent items, special (customer) orders for non-stocked items, contractor/project orders | N-SV(R-HW) | 60–80 % of a hardware catalogue is intermittent; special orders are not demand to stock; a contractor project order is committed, not forecast. | Intermittent routing (ADI/CV², TSB) on items with ADI>1.32; special order lines tagged `special_order` excluded from forecast but included as committed; project orders with partial deliveries. | `sales_history.order_type`; committed demand | CORE C3/C4 | PARTIAL: Croston in engine; committed demand `inv/committed_demand_service.py` | S | C1 |
| RET-20 | Electronics: short lifecycle NPI with launch allocation, price erosion, serial tracking for returns/warranty | N-SV(R-ELE) | Models are replaced every 6–12 months; leftovers lose value fast; RMA needs serial. | Lifecycle phase-out date drives run-down; supersession old→new model (CORE-18); serial captured on returns. | CORE-18/19; `returns.serial` | CORE | ABSENT | S | C0 |
| RET-21 | Convenience: small frequent drops, DSD-heavy, backroom-less (shelf = stock) | N-SV(R-CON) | Order-up-to must equal shelf capacity; daily/2× weekly delivery. | Preset: backroom_max 0, R = 1–2 d, presentation min = facings × 1. | presets only | CORE-01 preset | ABSENT | S | C0 |
| RET-22 | Omnichannel reservations (online orders reserving store/CEDIS stock, BOPIS, ship-from-store) | N-SV(R-OMNI) | Online orders sell stock the store also counts as available ⇒ double promise. | Online reservations reduce available at the fulfilling location; online demand forecast as its own channel; stock push respects reservations. | `open_customer_orders.channel='online'` | CORE C4 | PARTIAL: stock push to Shopify/Tiendanube/MercadoLibre `backend/commerce/stock_push.py` (no reservations) | M | C1 |
| RET-23 | New store opening forecast (clone/reference store with scaling) | N | A chain that opens a store cannot plan its first 3 months. | New store = reference store(s) × factor, ranging from template; initial fill = presentation min + 2 weeks; replaced by own history after 8 weeks. | `locations.reference_locations, scale_factor` | MOD retail | ABSENT (item analogies only) | S | C1 |
| RET-24 | Store-to-store rebalancing (lateral transfers) with lane cost | N | Excess in one store and stockout in another, same city. | Proposal when transfer cost < margin at risk; uses real lanes, assumed lanes flagged. | lanes | CORE | EXISTS: `inv/transfer_service.py`, `svc:3820` (default lane 1 d free `inv/transfer_lane_service.py:31-36`, kept but labelled `default` per contract §9) | S | C1 |
| RET-25 | Store KPIs: availability proxy (OSA), weeks of supply, sell-through, GMROI, waste %, shrink %, CEDIS→store fill rate | N | See §7.3; retailers manage by these. | Values on fixture reproduce hand calc; per store and per category. | derived | CORE-29 + MOD retail | ABSENT | M | C1 |
| RET-26 | Store manager mobile order review | N | CORE-28 flow 1 for stores. | Jefe de tienda sees only its store, edits ±, reason required above ±50 %, approval rule applies. | — | CORE-28 | PARTIAL | — | C0 |
| RET-27 | Customer returns at store (resaleable / not) | N-SV(R-FAS, R-ELE, R-OMNI) | CORE-10/11. | — | CORE-10/11 | CORE | — | — | — |
| RET-28 | Planogram import (facings, shelf capacity from planogram file) | O | Presentation/shelf can be typed or uploaded; import saves time. | Import CSV/JDA-style file updates RET-05 fields with source `file`. | `planogram` | MOD retail | ABSENT | S | C0 |
| RET-29 | Cannibalisation / halo applied to orders | O | Siblings evidence exists read-only; applying it improves promo orders. | — | — | MOD retail + FC | PARTIAL read-only `FC/evaluation/promotion_siblings.py` | M | C3 |
| RET-30 | Store clusters (by sales profile) for curves and defaults | O (N-SV R-FAS uses category fallback instead) | Improves size curves and new-store defaults. | k-means on mix; editable. | `location_clusters` | MOD retail | ABSENT | S | C2 |
| RET-31 | Weather as demand feature | O | Helps fresh/beverages; RELEX uses it [S14]. | — | external feed | FC | ABSENT | M | C3 |
| RET-32 | Concession / consignment stock in stores (supplier-owned) | O (N-SV R-FAS department stores with concessions) | Supplier-owned stock should not count as capital. | CORE-16 owner bucket. | CORE-16 | CORE | ABSENT | — | — |
| RET-33 | Supplier collaboration: share sell-out and stock with suppliers (portal / file) | O | Teamcore-style collaboration [S20]; not required to plan. | Read-only supplier link with their items' sell-out. | — | MOD retail | PARTIAL: supplier portal pattern `inv/po_confirmation_core.py` | S | C0 |
| RET-34 | Roll-cage / delivery truck building per store route | O | Saves transport; not required to plan quantities. | — | — | MOD retail | ABSENT | M | C2 |

---

## 3. Distributor / wholesaler profile (`distribute`)

Target: today's core customer (LatAm SMB/mid distributors, 1–15 branches, 500–30,000 SKUs), from local consumer
goods to importers, pharma droguerías, cold-chain food, autoparts and agro inputs. Benchmarks: Netstock, Slimstock,
Streamline, Inventory Planner, Lokad, ToolsGroup, Datup, Teamcore, ERP-embedded MRP.

| ID | Capability | Class | Why (consequence; source) | Acceptance criteria | Data | Lives | Today | Eff | Cost |
|---|---|---|---|---|---|---|---|---|---|
| DIS-01 | Multiple suppliers per SKU; selection by landed cost, lead time and reliability; split % | N | Only the primary supplier is used (`svc:2648-2656`); when it cannot arrive in time the buyer switches by hand (digest). | SKU with A (LT 45 d, 8.00 USD) and B (LT 7 d, 9.10 local): need in 10 d ⇒ suggests B for the gap and A for the cycle; split 70/30 honoured over a quarter ±5 %. | `item_suppliers(item, supplier, cost, currency, moq, case, lt_days, lt_std, priority, split_pct, valid_from/to)` | CORE C1 + MOD distributor (scoring) | PARTIAL: `sku_suppliers` `mig:495-509`; quote comparison in OFF module `FC/procurement/quote_comparison.py`, `backend/modules/procurement/service.py` | M | C1 |
| DIS-02 | Import plan: PO → shipment/container → BL → milestones (production done, ETD, ETA port, customs, ETA warehouse) with dates feeding time-phased position | N-SV(D-IMP, any distributor importing ≥1 supplier) | An imported PO is a single "LT 60" guess; a delayed vessel is invisible until stock-out (digest). | Shipment with ETA updated from 10-Mar to 24-Mar moves the receipt in CORE-05 and flips affected SKUs to PEDIR_YA with reason `shipment_delay`; milestone history kept. | E12 `supply_orders.shipment_ref, etd, eta` + `shipment_milestones` (§8.2) | MOD distributor (SupplySource) | ABSENT | L | C1 |
| DIS-03 | Landed-cost profile per supplier/origin: freight, insurance, duty % on CIF, broker, port, local freight, FX at date | N-SV(D-IMP) | Comparing a USD FOB price with a local delivered price is wrong by 20–40 %; margins and OTB mis-valued (digest). | Profile: freight 1,800 USD/40', insurance 0.3 % CIF, duty 15 % CIF, broker 250 USD ⇒ landed unit cost per line within ±0.01 of hand calc; used in DIS-01 scoring and valuation. | `landed_cost_profiles(supplier or origin, component, basis, rate, currency)` | MOD distributor | PARTIAL: landed = price + freight share only (digest); OFF procurement module | M | C0 |
| DIS-04 | Container / truck building and consolidation (20', 40', 40HC; fill target by m³ and kg; same-origin consolidation across SKUs and branches) | N-SV(D-IMP); trucks N for all | Half-empty containers or orders above vessel capacity; buyers build the container in Excel (Netstock ships a container builder, digest). | 40HC (67 m³ / 26,000 kg) fill target 90 %: suggestion tops up with next-to-order SKUs by days-of-cover priority; never exceeds kg; shows fill %. | `container_types`, `suppliers.container_types`, `items.unit_volume_m3, unit_weight_kg` | CORE C2 + FC optimizer | PARTIAL: one shipment capacity per supplier `inv/purchase_constraint_migrations.py:28-34`; MILP `FC/business/optimizer.py` | M | C2 |
| DIS-05 | Customer service levels by segment/channel; fill rate and OTIF per customer | N | Distributors are judged by fill rate per key account; one tenant-wide service level hides it (digest). | Segment "cadenas" target fill 98 %, "tradicional" 95 %; fill rate per customer = shipped ÷ ordered (lines and units); OTIF vs promised date. | `customers.segment`, `open_customer_orders`, dispatch history | CORE C4/C5 | PARTIAL: `inv/service_target.py:38-45` (tenant-level fill_rate option) | M | C1 |
| DIS-06 | Open customer orders and backorders from ERP into committed demand with priorities | N | Orders already placed are invisible until invoiced; backorders lost. | ERP sync of 120 open order lines → committed demand with customer, due date, priority; backorder line ages; fulfilled lines close automatically. | `open_customer_orders(order, line, customer, item, location, qty, due_date, status, priority)` | CORE C4/B6 | PARTIAL: manual `committed_demand` `inv/committed_demand_migrations.py:9-27`; contracts `inv/supply_contract_service.py`; recurring deliveries `inv/recurring_delivery_service.py` | M | C1 |
| DIS-07 | Fair-share allocation under shortage by customer priority tier | N | First order entered takes the stock; key accounts fined. | Stock 100, orders 160 from 3 tiers ⇒ allocation respects tiers, proportional within tier; applied as reservations. | `allocation_customer_priorities` | CORE | EXISTS (advisory): `inv/allocation_core.py`, `inv/allocation_service.py` | S | C1 |
| DIS-08 | Customer-specific assortment, exclusive/private-label items, customer item codes | N | Private-label stock is reserved for one customer; listing per chain decides which items move. | Item `MARCA-PROPIA-X` exclusive to customer C ⇒ its stock not available to others; customer item code accepted in order import. | `customer_items(customer, item, customer_item_code, exclusive, listed_from/to)` | MOD distributor | ABSENT | S | C0 |
| DIS-09 | Sell-in deal detection: forward buying / order batching by customers, promotions to customers (trade deals) as drivers | N-SV(D-CPG) | Customer forward buys before price increases look like demand peaks then troughs (peak→trough detector in roadmap C4). | Detector flags peak followed by ≥2 periods below 50 % baseline; proposes spike exclusion (append-only rule `inv/spike_edit_service.py`); trade deals as promo events. | `promotions.scope=customer`, `sales_history.customer_code` | CORE C4 + FC | PARTIAL: spike edits `inv/spike_edit_service.py` | M | C1 |
| DIS-10 | Supersession & interchangeable parts | N (N-SV emphasis D-AUTO) | CORE-18; autoparts chains supersede constantly [S12][S13]. | CORE-18 + interchange group availability in allocation. | CORE-18 | CORE C6 | ABSENT | — | — |
| DIS-11 | UoM: buy in cases/pallets, sell in units/displays/boxes; price per UoM | N | CORE-12. | — | CORE-12 | CORE C6 | PARTIAL | — | — |
| DIS-12 | Lots/expiry/FEFO + MRSL per customer | N-SV(D-PHA, D-FOOD, D-CPG food/cosmetics) | CORE-14/15; customers reject short-dated stock [S5]. | — | CORE-14/15 | CORE | PARTIAL | — | — |
| DIS-13 | Regulatory data for pharma: GTIN, optional serial, sanitary registration number + validity per item, GLN per location, lot recall lookup | N-SV(D-PHA) | Argentina identifies each unit by GTIN + serial (Res. 435/2011) and asks establishments for GLN (Disp. 7038/2015) [S8]; Brazil's IUM has registration/GTIN, serial, expiry, lot [S9]; Mexican warehouse inspections check lot/expiry on every entry and exit [S10]. A planner must not buy an item whose registration expires before sale, nor count recalled lots. | Item with registration expiring in 60 d and coverage 90 d ⇒ warning on suggestion; lot status `recalled` removes it from availability and lists customers who received it (dispatch history by lot). Reporting to SNT/SNCM is OUT (§0.4-2). | `items.gtin, sanitary_reg_no, sanitary_reg_valid_to`; `locations.gln`; lot on dispatch lines `sales.lot_code` (E10, §8.2) | CORE-14 + MOD distributor | ABSENT (barcode only `mig:538-539`) | M | C0 |
| DIS-14 | Cold-chain handling class and capacity | N-SV(D-FOOD, D-PHA) | CORE-34/35. | — | CORE-34/35 | CORE | ABSENT | — | — |
| DIS-15 | Catch weight | N-SV(D-FOOD) | CORE-13. | — | CORE-13 | CORE | ABSENT | — | — |
| DIS-16 | Excess & obsolescence: ageing buckets, return-to-vendor, transfer-before-liquidate, liquidation | N | Dead capital is the #2 pain after stock-outs; distributors with branches transfer before liquidating (digest). | Ageing 0–90/91–180/181–365/>365 by value; action order: transfer (if another branch needs within 60 d) → RTV (if supplier allows, window) → liquidation (pricing clearance). | `suppliers.rtv_allowed, rtv_window_days, rtv_restocking_fee_pct` | CORE + MOD distributor | PARTIAL: dead capital `inv/dead_capital.py:147`; clearance OFF `backend/modules/pricing/clearance.py` | M | C1 |
| DIS-17 | Open-to-buy per category×month and supplier credit limit | N | Purchases exceed the cash plan; supplier credit line blocks the PO at the supplier side. | OTB consumed by POs by expected invoice month; supplier credit: open payables + new PO > limit ⇒ warning with amount; never a silent cut (owner rule `inv/purchase_budget_service.py:1-12`). | `otb_plan`, `suppliers.credit_limit, credit_currency`; open payables | MOD distributor (shares OTB maths with RET-16) | PARTIAL: purchase budgets `inv/purchase_budget_service.py`; payment terms `mig:764` | M | C0 |
| DIS-18 | Customer credit status annotating committed demand (credit hold, over-limit) | N-SV(D-AGRO; also D-CPG traditional trade) | Agro channel credit peaks pre-season; over-extended dealers stop buying mid-season [S17][S22]. | Customer on credit hold ⇒ its committed orders probability ×0 (default, editable) with visible reason; over-limit ⇒ ×0.5; allocation skips held customers. | `customers.credit_limit, credit_status, open_receivables` | CORE C4 | ABSENT | S | C1 |
| DIS-19 | Season plan: pre-season stocking, in-season replenishment, end-of-season carry-over/returns for seasonal catalogues | N-SV(D-AGRO, D-IMP toys/school, R-FAS via RET-16) | Agro inputs sell in planting windows; stock must be in place before the season; unsold returns reduce next season's loading [S17]. | Season `soya-2027` with window dates and crop calendar per region: pre-season target by week before window; after window no new PO suggested; carry-over projected. | `seasons(code, region, start, peak, end)`, `items.season_code` | MOD distributor | PARTIAL: commercial event catalog `inv/calendar_catalog.py` | M | C1 |
| DIS-20 | Kits/bundles feeding component demand (assemble-to-order at the distributor) | N | Kits sold as one SKU consume components that never see the demand (digest). | Kit K = 2×A + 1×B: 50 K sold ⇒ A demand +100, B +50 in A/B forecasts (DemandSource `dependent`), kit itself not stocked unless flagged. | `bom(parent, child, qty, type='kit')` | CORE B3 (dependent DemandSource) | PARTIAL: `bom_items` `mig:513-523`, explosion separate `inv/bom_service.py:108-237` | S | C1 |
| DIS-21 | Branch network: CEDIS → branches DRP, transfers, branch order calendars | N (multi-branch) | Same mechanics as RET-07 for branches. | RET-07 acceptance with branches. | locations, lanes | CORE B2 + DemandSource child-locations | PARTIAL: transfers `inv/transfer_service.py` | — (shared with RET-07) | C2 |
| DIS-22 | Supplier price breaks, volume rebates and deals (buy-in windows) | N-SV(D-CPG, D-PHA) | A supplier deal for 3 weeks changes the right quantity; rebates on quarterly volume change the cost. | Price break decision exists; deal window with discount ⇒ forward-buy suggestion limited by holding cost and shelf life. | `supplier_price_breaks`, `supplier_deals(supplier, item or category, from, to, discount_pct)` | CORE | PARTIAL: `inv/price_break_service.py` (`mig:742`) | S | C1 |
| DIS-23 | Supplier performance: OTIF per PO line vs promised date; σ_L per supplier×route | N | Lead-time variability per route drives SS; OTIF is negotiated (roadmap B6/C5). | σ_L from ≥5 receptions per supplier×origin; OTIF by month. | `receipts_history` | CORE B6/C5 | PARTIAL: `supplier_lead_time_obs` `mig:644`, `inv/lead_time_stats.py`, `inv/supplier_health_service.py` | S | C1 |
| DIS-24 | Consignment-out: distributor-owned stock at customer sites (hospitals, workshops) with replenishment on consumption reports | N-SV(D-PHA medical devices, D-AUTO workshop programs) | Stock at customer sites is owned but not sellable to others; replenishment is triggered by usage reports [S18]. | Location role `customer_site` with its own min/max; consumption report = demand; stock counts as capital, not available. | `locations.role='customer_site'`; consumption files | CORE-03/16 + MOD distributor | ABSENT | M | C1 |
| DIS-25 | Consignment-in (supplier-owned stock in our warehouse) | O | CORE-16 owner bucket covers valuation; planning works without it. | — | CORE-16 | CORE | ABSENT | S | C0 |
| DIS-26 | Customer returns (RMA) and warranty returns; returns to vendor | N-SV(D-AUTO, D-PHA, D-IMP electronics) | CORE-10/11. | — | CORE-10/11 | CORE | — | — | — |
| DIS-27 | Multi-currency imports with FX exposure view (open POs by currency and due month) | N-SV(D-IMP) | CORE-21 plus exposure. | Open USD commitments by payment month. | CORE-21 | CORE + MOD distributor | PARTIAL | S | C0 |
| DIS-28 | Distributor KPIs: fill rate (line/unit), OTIF, turns, days of supply, GMROI, dead-stock %, forecast accuracy by customer/segment, supplier OTIF | N | §7.3. | Reproduces hand calc on fixtures. | derived | CORE-29 | PARTIAL | M | C1 |
| DIS-29 | VMI for customers (distributor manages retailer stock from their sell-out) | O | Valuable for D-CPG key accounts; planning of own stock works without it. | Customer location with sell-out feed → suggested replenishment order for approval. | uses `customer_site` + sell-out | MOD distributor | ABSENT | M | C1 |
| DIS-30 | Sell-out collaboration with retail customers (Teamcore-style) | O | [S20]; improves forecast for D-CPG. | Sell-out file per customer×store as extra signal. | `sell_out(customer, store, item, date, qty, stock)` | MOD distributor | ABSENT | M | C3 |
| DIS-31 | Sales-rep / route view: suggested order per customer (pre-venta) | O | Useful for traditional trade; not required for own replenishment. | — | — | MOD distributor | ABSENT | M | C1 |
| DIS-32 | Tariff/duty change scenario | O | What-if exists; tariff sensitivity is a nice-to-have. | Change duty 15→25 % ⇒ landed cost and OTB deltas. | DIS-03 | MOD distributor | PARTIAL: `inv/what_if_service.py` | S | C1 |
| DIS-33 | Serialisation reporting to ANMAT SNT / ANVISA SNCM / national systems | OUT | The ERP/WMS that records each movement is the legal reporter [S8][S9]; duplicating it creates a second, unauditable record. | — | — | — | — | — | — |

---

## 4. Production plant profile (`manufacture`)

Target: SMB/mid plants (food & beverage, consumer goods, plastics/packaging, chemicals, garments, maquila) that
forecast finished goods and must turn that into production and raw-material purchases. SMBs adopt BOM + MRP +
production/purchase orders and reject detailed routings and finite optimisers (MRPeasy reports most still plan in
Excel; digest). So finite scheduling stays O; time-phased MRP + RCCP is N.

| ID | Capability | Class | Why (consequence; source) | Acceptance criteria | Data | Lives | Today | Eff | Cost |
|---|---|---|---|---|---|---|---|---|---|
| PLT-01 | Raw materials and packaging present in status with their own stock (no false 0), product type in status rows | N | Raw materials without sales are absent from status rows → read as stock 0 → massive false shortage and never get PEDIR (digest, `svc:2600-2606`); `product_type` filter inert (`inv/bom_service.py:141-143`). | Fixture: RM with stock 500, no sales, BOM-driven demand 20/d ⇒ appears with stock 500 and a PEDIR_* signal from dependent demand; `product_type` present in every status row. | `items.product_type` (E01: `finished_good`, `raw_material`, `component`, `packaging`, `kit`); E11 `absent_items=unknown` so an unseen RM is SIN_DATOS, never 0 | CORE (D1 core fixes) | BUGGY: `product_type` column `mig:510-511`, API-only | S | C1 |
| PLT-02 | Multi-level BOM/recipe: UoM per component, scrap %, yield %, batch base quantity, versions with validity dates, alternates, low-level codes | N | Single-level explosion: sugar under syrup = 0 (digest); no scrap/yield ⇒ systematic under-buying; recipe changes (new formula, new packaging) must switch on a date. | Syrup (100 L base) = 60 kg sugar, scrap 2 %; drink = 0.5 L syrup: 1,000 drinks ⇒ 500 L syrup ⇒ 306.1 kg sugar (60×5/0.98); version 2 from 2027-02-01 used only for orders due after. Low-level codes computed, cycle detection error names the loop. | `bom(parent, child, qty, uom, base_qty, scrap_pct, yield_pct, valid_from, valid_to, version, alt_group, type)` | CORE (BOM table) + MOD plant (versions/alternates) | PARTIAL: `bom_items` `mig:513-523` (no scrap/yield/validity), level-1 explosion `inv/bom_service.py:108-237` | M | C1 |
| PLT-03 | Make/buy per item×location; MTS / MTO / ATO strategy per item | N | MTO items must not be produced to forecast; buy-or-make differs by plant. | MTO item: production only from customer orders (committed), forecast drives RM only if `mto_rm_forecast=true`; ATO: forecast at component level. | `item_locations.supply_type`, `items.mfg_strategy` | CORE-04 + MOD plant | ABSENT | S | C1 |
| PLT-04 | MPS for finished goods with time fences (frozen / slushy / free) | N | Plans change inside the frozen week and the floor ignores the system. | Frozen 7 d: no automatic change to firmed orders inside; slushy 8–28 d: changes proposed as exceptions; free beyond. | `plant_settings.frozen_days, slushy_days` | MOD plant | ABSENT | M | C1 |
| PLT-05 | Time-phased MRP (weekly, daily option): gross-to-net with lead-time offsetting, on-hand, scheduled receipts, SS; pegging | N | `to_produce = max(0, demand×horizon − stock)` ignores SS, in-transit, open production, LT offset, periods, batches (digest). | Golden MRP fixture (3 levels, 12 weeks) matches a hand-computed table exactly; each planned order pegs to its parent requirement and to customer orders when MTO. | BOM, `production_orders`, `open_purchase_orders` | MOD plant (maths FC `policy/mrp.py`) | PARTIAL/BUGGY: `inv/bom_service.py:108-237` | L | C2 |
| PLT-06 | Planned production orders → firm → released; `PRODUCIR` action beside purchase signals | N | Without a production order object the plant has no plan to execute or to measure. | Status row for a `make` item shows `PRODUCIR` with quantity, due date and line; firming locks it; release exports to ERP/CSV. | `production_orders(code, item, location, line, qty, start, due, status, source)` | CORE (action) + MOD plant (orders) | ABSENT | M | C1 |
| PLT-07 | Production lot sizing: min batch, batch multiple, fixed vessel batch, POQ (n periods) | N | Plants cannot produce 37 L of a 500 L tank recipe; chemical batches are set by vessel size and do not scale linearly [S16]. | Need 1,240 L, vessel 500 L fixed ⇒ 3 batches (1,500 L) with surplus shown; POQ 2 weeks merges requirements. | `item_locations.batch_min, batch_multiple, batch_fixed, lot_sizing_rule, poq_periods` | MOD plant (maths FC policy) | ABSENT (MOQ for purchases only) | S | C1 |
| PLT-08 | Lines/work centres with capacity by calendar; RCCP per bottleneck (load vs capacity by week) | N | An infinite-capacity MRP proposes 180 % load on the filler; planners redo it by hand (Odoo MRP is infinite-capacity, digest). | Line L1 = 2 shifts × 8 h × 5 d × 1,200 u/h; weekly load from planned orders; >100 % flagged with the orders causing it; suggestion to pull forward into weeks with slack (not auto-applied). | `resources(code, location, capacity_per_hour, uom, calendar)`, `item_resources(item, resource, rate, setup_hours)` | MOD plant | ABSENT | M | C1 |
| PLT-09 | Raw-material safety stock, purchase signals and requisitions into the existing PO flow | N | RMs get no PEDIR today (PLT-01); requisitions are re-typed. | RM net requirements → PEDIR_YA/PRONTO with dependent-demand provenance; "record recommended order" produces POs through the existing writer (`inv/roi_service.py`). | — | CORE + MOD plant (DemandSource dependent) | ABSENT | M | C1 |
| PLT-10 | Open production orders / WIP as scheduled receipts; consumption reservations | N | A batch already in the tank is re-planned. | Open order 500 u due day 3 covers day-5 need; its components reserved. | `production_orders.status in (released, in_progress)` | MOD plant (SupplySource) | ABSENT | S | C1 |
| PLT-11 | Shelf life of RM vs planned consumption; FG shelf life and customer MRSL drive what/when to produce | N-SV(M-FB, M-CPG cosmetics, M-CHEM) | Food plants must use RM before expiry and cannot produce FG too early for customers' MRSL (digest; [S5]). | RM lot expiring before planned consumption ⇒ alert and earlier use suggestion; FG produce-no-earlier-than = need date − (shelf life − MRSL). | CORE-14/15 | CORE + MOD plant | PARTIAL: purchase-only lots `inv/shelf_life_migrations.py` | M | C1 |
| PLT-12 | Lots for produced goods (production lot, expiry from production date) | N-SV(M-FB, M-CHEM, M-CPG) | Produced stock has no lot today (lots only for purchased stock, digest). | Completed production order creates lot with expiry = date + shelf life; FEFO applies downstream. | CORE-14 | CORE | ABSENT | S | C0 |
| PLT-13 | Co-products and by-products | N-SV(M-FB dairy/meat/milling, M-CHEM) | Cream and skim milk, cuts from a carcass: the pacing co-product sets the run and the rest is supply [S16]. | Recipe yields A 60 % + B 35 % + by-product C 5 %: planned run sized by the pacing product; B and C enter as scheduled receipts; by-product never drives a run. | `bom.type` in (`co_product`, `by_product`), `output_share` | MOD plant | ABSENT | M | C1 |
| PLT-14 | Potency / grade-adjusted component quantities | N-SV(M-CHEM with assayed actives) ; O otherwise | Ingredient quantity varies with the lot's potency [S16]. | Active 95 % lot ⇒ quantity × (100/95). | `lots.potency_pct`, `bom.potency_adjusted` | MOD plant | ABSENT | S | C1 |
| PLT-15 | Campaign / product-wheel rules: minimum run per family, cycle days, changeover family order (allergens, colours light→dark) | N-SV(M-PLA, M-CHEM, M-FB) | Plastics and paints run colour sequences; food runs allergen-free first; ignoring it yields plans the floor cannot run. | Family "pinturas claras" cycle 14 d, min run 2,000 L: requirements merged into the next cycle slot; sequence order displayed, not optimised. | `families(code, cycle_days, min_run, sequence_rank, changeover_hours)` | MOD plant | ABSENT | M | C1 |
| PLT-16 | Outsourced operations (subcontracting): send components to a subcontractor, receive finished item; subcontractor stock as a location | N-SV(M-CM buyers, M-GAR, M-FB co-packing, any plant that outsources) | Components at the subcontractor are owned but not at the plant; the PO is for a service + components. | Subcontract order: components transferred to `subcontractor` location, FG receipt due date = send + subcontract LT; components there count toward that order only. | `locations.role='subcontractor'`, `production_orders.type='subcontract'` | MOD plant | ABSENT | M | C1 |
| PLT-17 | Toll / contract manufacturing for customers (maquila): customer-supplied materials, customer forecasts and orders as demand, customer-owned stock | N-SV(M-CM) | A maquilador plans to the brand owner's forecast and with its materials; counting them as own stock is wrong. | Customer forecast file → demand per item with source `customer_forecast`; customer-supplied RM in owner bucket `customer`; capacity reserved by contract. | `customer_forecasts(customer, item, period, qty, version)`; CORE-16 owner | MOD plant + CORE-08 | ABSENT | M | C1 |
| PLT-18 | Garments: matrix BOM (style BOM with size-specific consumption), MTO by order lots, size-colour cut plan | N-SV(M-GAR) | Fabric per size differs; production in cut lots by size ratio. | Style S, sizes S–XL fabric 1.1/1.2/1.3/1.4 m: 600 units by size ratio 1:2:2:1 ⇒ fabric 750 m (+scrap); cut lot of 4 markers. | CORE-17 + `bom.attr_size` | MOD plant | ABSENT | M | C1 |
| PLT-19 | Plant demand = dispatches to distributors/customers (sell-in), plus customer forecasts and orders | N | For a plant, dispatches ARE demand (digest); Wave A must not treat them as non-sales. | Preset `flow_type demand = dispatch`; customer orders to committed. | CORE-08/09 | CORE | PARTIAL | — | — |
| PLT-20 | Production reporting (actual output, actual consumption, scrap) feeding stock, yield and lots — from ERP or mobile floor capture | N | Without actuals the plan never closes and yields stay assumed. | Report 480 produced vs 500 planned, consumption +3 % ⇒ stock updates, yield observation stored, order closed; mobile form ≤ 6 fields. | `production_reports(order, date, qty_good, qty_scrap, consumption lines)` | MOD plant + CORE-28 | PARTIAL: quality runs (read-only) `backend/modules/quality/service.py` | M | C0 |
| PLT-21 | MRP exception messages: expedite, defer, cancel, release late, below-SS | N | A plan without exception messages forces the planner to diff tables. | Each planned/firm order whose need date moved ≥ 1 bucket gets a message; list sorted by money at risk. | derived | MOD plant | ABSENT | S | C1 |
| PLT-22 | S&OP by product family: demand (units, hours) vs capacity per month; consensus and sign-off | N | Plant capacity decisions (overtime, shifts) are monthly and family-level. | Family view: 12 months demand in line-hours vs capacity; approved version frozen (exists). | `families`, `resources` | CORE (demand plan) + MOD plant | PARTIAL: `inv/demand_plan_service.py`, `inv/consensus_migrations.py` | S | C1 |
| PLT-23 | Printed packaging and artwork changes: high MOQ components, obsolescence on artwork change, run-out planning | N-SV(M-FB, M-CPG) | Packaging MOQs (e.g. 50,000 labels) and artwork changes leave obsolete stock if not run out (CORE-18 for components). | Artwork change date ⇒ old component run-out plan; MOQ cost vs obsolescence shown. | CORE-18; `item_suppliers.moq` | MOD plant | ABSENT | S | C1 |
| PLT-24 | Returnable packaging (bottles, crates, kegs, pallets) as components with return flow | N-SV(M-FB beverages) | Returnable glass/crates are a constrained component; the return rate from market is supply. | Returnable crate: return rate 92 % learned; net new crates to buy = usage × (1 − rate) + losses. | `items.returnable`, return flows | MOD plant | ABSENT | S | C1 |
| PLT-25 | Plant KPIs: schedule adherence, capacity utilisation, RM days of supply, FG fill rate, production waste %, MRP exceptions, inventory by stage (RM/WIP/FG) | N | §7.3. | Reproduces hand calc. | derived | CORE-29 + MOD plant | PARTIAL: quality waste model `backend/modules/quality/` | M | C1 |
| PLT-26 | Yield / scrap learned from the `quality` module into BOM parameters | O | Typed yield (PLT-02) is enough to plan; learned yield improves it. | Learned yield proposed with provenance `learned`, applied by a person. | quality tables | MOD plant reads quality via core Protocol | EXISTS-OFF: `backend/modules/quality/` | S | C1 |
| PLT-27 | Finite-capacity scheduling / sequencing optimiser | O | SMBs reject it (digest); RCCP is sufficient to plan. | — | — | MOD plant | ABSENT | L | C2–C3 |
| PLT-28 | DDMRP buffers | O | Alternative policy; not required. | — | — | FC policy | ABSENT | M | C1 |
| PLT-29 | Probabilistic BOM / configurable products | O | Rare in target market. | — | — | MOD plant | ABSENT | M | C1 |
| PLT-30 | Hazmat storage compatibility for chemicals | O (N-SV M-CHEM only if storage-bound) | CORE-35 hazmat class covers the planning need. | — | CORE-35 | CORE | ABSENT | S | C0 |
| PLT-31 | Advanced lot sizing (bounded Wagner-Whitin) | O | POQ/min/multiple cover the need. | WW cost ≤ POQ cost on fixture. | — | FC policy | ABSENT | M | C2 |

---

## 5. How profiles combine (one engine, decided per item × location)

Profiles never branch the engine. Behaviour is decided by three per-item×location facts — **location role**,
**supply type**, **demand flows** — and a profile only writes defaults for them (roadmap principle 2).

### 5.1 Location roles

| Role (`locations.role`) | Introduced by | Default demand flows counted here | Default supply type of its items | Stock counts as |
|---|---|---|---|---|
| `warehouse` | distribute (and default for every existing `warehouses` row: today's behaviour) | `sale`, `dispatch` | `buy` | owned, available |
| `cedis` | retail, distribute (multi-branch) | child-location requirements (DRP) + its own direct customers' `dispatch` | `buy` | owned, available |
| `store` | retail | `sale` (sell-out) | `transfer` from parent; `buy` for DSD items | owned, available |
| `plant` | manufacture | `dispatch` of FG; `consumption` of RM/packaging (dependent) | FG `make`; RM `buy` | owned, available |
| `customer_site` | distribute (consignment-out) | customer `consumption` reports | `transfer` from serving warehouse | owned, **not** available to others |
| `subcontractor` | manufacture | components consumed by subcontract orders | `transfer` from plant | owned, reserved to orders |
| `in_transit` | all (virtual) | none | — | owned, scheduled receipt |

### 5.2 Supply types

`buy` (supplier PO, primary/alternates, optional import shipment), `make` (production order on a line; mode
`in_house` or `subcontract`), `transfer` (from a source location through a lane). One item may have different
supply types per location (a plant makes it, the CEDIS receives it by transfer, a store gets it from the CEDIS,
a second store buys it DSD).

### 5.3 Demand sources (core Protocol, CORE-06)

| Source | Owner | Applies to | Counted once rule |
|---|---|---|---|
| `forecast` | core | every item×location with independent demand | never at a location whose children are modelled, for the flows the children already carry |
| `committed` (customer orders, contracts, recurring deliveries) | core | where the order ships from | replaces the forecast portion it covers when `consumes_forecast=true` (contract E14; today's `on_top_of_base=false`, `inv/committed_demand_migrations.py:19`) |
| `dependent` (BOM, kits) | core | components at the producing/assembling location | only from planned/firm orders of the parent, never from the parent's forecast directly at another location |
| `children` (DRP) | core, used by retail/distribute | `cedis` / parent warehouse | net requirements of children offset by lane LT |
| `customer_forecast` | `plant` module (maquila), `distributor` (VMI) | as declared | flagged so it is not also forecast statistically |
| `season_plan`, `otb` | modules | constrain, do not add | annotate only |

### 5.4 Conflicting presets when profiles combine

1. Location-scoped presets apply by role: `retail` presets to `store`/`cedis`, `distribute` to `warehouse`/`cedis`
   (direct customers), `manufacture` to `plant`/`subcontractor`.
2. A tenant-global parameter set differently by two profiles takes the **stricter service / shorter review**
   value, and "Ver por qué" names both presets.
3. Flows: union of the profiles' demand flows, with the counted-once rules above.

### 5.5 Worked example — a manufacturer with own distribution and stores

Company: plant P1 (makes juices), CEDIS C1, 6 own stores S1–S6, wholesale customers served from C1, one co-packer
`subcontractor` for tetra packs. Profiles `["manufacture","distribute","retail"]`, segment `beverages`.

1. Stores: sell-out forecast per SKU×store (RET-01) → store net needs on delivery days (RET-04) with
   presentation minimum (RET-05) → transfer proposals C1→S*.
2. C1: `children` requirement from S1–S6 + `forecast` of wholesale dispatches (customer dimension) + `committed`
   key-account orders → C1 net requirement → `transfer` proposals P1→C1 (lane 1 day, real cost).
3. P1: requirement for FG from C1 → MPS with frozen fence (PLT-04) → planned production orders sized by fixed
   tank batch (PLT-07) and checked against filler capacity (PLT-08) → `PRODUCIR`.
4. Components: `dependent` demand → MRP for concentrate, sugar, bottles, returnable crates (PLT-24) → PEDIR for
   RMs into the PO flow; tetra-pack SKUs `make` mode `subcontract` → subcontract order, components moved to the
   co-packer location (PLT-16).
5. Numbers counted once: the store sell-out is demand once at the store; C1's wholesale dispatches are demand
   once at C1; P1 has no independent demand except direct-from-plant customers.

### 5.6 Worked example — importer-distributor with branches and hospital consignment

Profiles `["distribute"]`, segments `["pharma","importer"]`: imports via shipments (DIS-02) with landed cost
(DIS-03) into CEDIS; branches by DRP (DIS-21); hospital `customer_site` locations with consignment-out min/max
(DIS-24); lots/expiry/MRSL per customer (CORE-14/15); recalled lot removed from availability (DIS-13).

---

## 6. Profile presets (exact values, provenance `preset`)

Every value below is written with source `preset` and the profile/segment that wrote it; any user/file/learned
value outranks it (CORE-02). "System" is today's behaviour (`inv/defaults.py:34-61`,
`inv/signal_thresholds.py`), and `distribute` reproduces it exactly so existing tenants see no change.
Values marked † are assumptions not verified against a published LatAm benchmark; the readiness screen lists them
as "supuestos del perfil".

### 6.1 Base profile presets

| Parameter | System today | `distribute` | `retail` | `manufacture` |
|---|---|---|---|---|
| demand flows counted | sales rows | `sale`,`dispatch` | `sale` at stores; children at CEDIS | `dispatch` (FG); `consumption` (RM, dependent) |
| returns (`returns_policy`, contract §4.4) | user choice (gate) | stored apart; demand `net` | stored apart; demand `net` (`gross` in R-FAS/R-ELE/R-OMNI overlays) | stored apart; demand `net` |
| series grain | item (or item│store) | item×location | item×store | item×location; RM by dependent demand |
| forecast granularity | per session | week | day for items with shelf life ≤7 d, else week | week (FG), MRP weekly buckets |
| forecast horizon | per session | 26 weeks | 13 weeks stores, 26 CEDIS | 52 weeks (S&OP), MRP 26 weeks |
| service target type | cycle (`inv/service_target.py:41`) | cycle | fill rate at stores; cycle at CEDIS | cycle |
| service level matrix A/B/C (X,Y,Z) | 0.95 flat (`inv/defaults.py:35`) | A .98/.97/.95 · B .96/.95/.93 · C .93/.92/.90 | stores fill rate A .98 · B .96 · C .93; CEDIS = distribute matrix | FG A .97 · B .95 · C .92; RM .98 flat; packaging .97 |
| default supplier lead time | 15 d (`inv/defaults.py:34`) | 15 d | 15 d supplier; store lane 2 d† | 15 d; production LT 3 d† |
| default LT std | 3 d (`mig:486`) | 3 d | 3 d; lane 0.5 d† | 3 d |
| review period | 7 d (`inv/defaults.py:55`) or learned | 7 d or learned | from store delivery days; 7 d if none | 7 d (MRP bucket) |
| order-now / overstock factors | 0.5 / 3.0 | 0.5 / 3.0 | 0.5 / 2.0† (shelf space) | 0.5 / 3.0 |
| holding cost % | 0.20 (`inv/defaults.py:39`) | 0.20 | 0.25† | 0.20 |
| rounding | up to case | up to case | up to inner at store, case at CEDIS | up to batch multiple (make), case (buy) |
| presentation minimum | `min_stock` floor | off | on: facings × 1 + 1† when facings known | off |
| committed demand | on | on, from ERP | on (online/omni) | on (customer orders; MTO) |
| customer dimension | off | on | off (on if R-OMNI) | on |
| phantom-inventory detector | — | off | on | off |
| MRP time fences | — | — | — | frozen 7 d, slushy 28 d† |
| lot sizing (make) | — | — | — | min batch = MOQ; POQ 1 period |
| capital ageing buckets | dead capital window | 90/180/365 | 30/60/90 (season-aware) | 90/180/365 (RM and FG separately) |

### 6.2 Segment overlays (applied after the base preset)

| Segment | Overlay values |
|---|---|
| `grocery_fresh` (R-GRO) | daily ordering for shelf life ≤7 d; newsvendor critical fractile from margin and waste cost (default margin 0.30†, salvage 0); post-promo dip 7 d −15 %†; catch weight on when catch UoM present; temp classes required on fresh categories |
| `pharmacy` (R-PHA) | lots required; `rtv_window_days` 90†; receipt MRSL 180 d†; controlled items require approver role; substitution groups on |
| `hardware` (R-HW) | intermittent routing (ADI>1.32, CV²>0.49 → TSB/Croston); C-class service .90; special-order flag excluded from forecast |
| `fashion` (R-FAS) | style-colour grain + size curves; season OTB on; markdown on; `returns_policy=gross` + returns forecast (CORE-11); ageing buckets by season week |
| `convenience` (R-CON) | backroom_max 0; review 1–2 d; DSD default for beverages/bread/dairy categories |
| `electronics` (R-ELE) | lifecycle phase-out alerts 60 d before end; supersession required for model changes; serial on returns; `returns_policy=gross` + returns forecast |
| `cpg_distribution` (D-CPG) | peak→trough detector on; trade deals as promotions; customer segments `cadenas`/`mayoristas`/`tradicional` with fill targets .98/.96/.95† |
| `pharma_distribution` (D-PHA) | lots + GTIN required; customer MRSL 60 % of life†; sanitary registration validity warnings; recall status |
| `food_cold_chain` (D-FOOD) | temp classes required; catch weight on when present; customer MRSL 50 % of life†; capacity by class on |
| `autoparts` (D-AUTO) | supersession + interchange required; intermittent routing; C-class service .85†; `returns_policy=gross` (warranty/core returns) |
| `agro_inputs` (D-AGRO) | seasons required; credit-hold factor 0 / over-limit 0.5; pre-season target 80 % of season demand in stock 2 weeks before window† |
| `importer` (D-IMP) | shipments on; landed-cost profile required for foreign suppliers; container 40HC fill target 0.90; sea LT std 10 d† |
| `food_beverage` (M-FB) | produced lots on; produce-no-earlier-than from FG shelf life and MRSL; allergen families; returnable packaging on (beverages) |
| `plastics_packaging` (M-PLA) | campaign families (colour) on; fixed batch by machine run |
| `chemicals` (M-CHEM) | fixed vessel batches; potency adjustment when lot potency present; hazmat class required |
| `garments` (M-GAR) | matrix BOM; MTO default for styles with `made_to_order`; cut-lot sizing |
| `contract_manufacturing` (M-CM) | customer forecasts as demand; customer-owned materials bucket; subcontract on |

---

## 7. Vocabulary, menu emphasis and KPI sets

### 7.1 Vocabulary (Spanish user-facing labels; i18n keys are English)

| Concept (i18n key) | `distribute` | `retail` | `manufacture` |
|---|---|---|---|
| `location` | Bodega / Sucursal | Tienda · CEDIS | Planta · Bodega |
| `demand` | Ventas / Despachos | Venta en tienda | Despachos · Consumo |
| `order_buy` | Orden de compra | Orden de compra (CEDIS) · Pedido de tienda | Orden de compra (materias primas) |
| `order_make` | — | — | Orden de producción |
| `action_make` | — | — | Producir |
| `action_transfer` | Traslado | Reabastecer tienda | Enviar a CEDIS |
| `item` | Producto | Artículo | Producto terminado · Materia prima · Empaque |
| `customer` | Cliente | Canal | Cliente |
| `presentation_min` | — | Mínimo de exhibición | — |
| `dependent_demand` | Demanda por kits | — | Requerimiento de materiales |
| `capacity` | Capacidad de bodega | Espacio en góndola | Capacidad de línea |

### 7.2 Menu emphasis (order and home cards only — nothing hidden)

- `distribute`: Hoy → Compras/Pedidos → Proveedores → Clientes (nivel de servicio) → Importaciones → Capital parado.
- `retail`: Hoy → Tiendas (pedidos de tienda) → CEDIS → Promociones → Conteos → Merma.
- `manufacture`: Hoy → Plan de producción → Materiales (MRP) → Capacidad → Compras → Calidad y merma.
- Combined profiles: union in the order of the first profile declared; all menu items always reachable (CORE-01 test).

### 7.3 KPI sets (formula · grain · source)

| KPI | Formula | Profiles |
|---|---|---|
| Fill rate (units) | shipped units ÷ ordered units, per customer/segment/month | distribute, manufacture |
| Fill rate (lines) | complete lines ÷ lines ordered | distribute |
| OTIF | lines delivered complete on/before promised date ÷ lines | distribute, manufacture (customer); all (supplier OTIF) |
| Availability proxy (OSA) | store-days with stock > 0 for ranged items ÷ ranged store-days | retail |
| Weeks of supply | on hand ÷ avg weekly forecast | all |
| Sell-through | units sold ÷ (units received + opening stock) for the period/season | retail (fashion), distribute (season) |
| GMROI | gross margin ÷ average inventory at cost | retail, distribute |
| Inventory turns | COGS ÷ average inventory at cost | all |
| Dead-stock % | value with no movement >180 d ÷ inventory value (`inv/dead_capital.py`) | all |
| Waste / shrink % | write-offs (expiry, damage, unknown) ÷ sales at cost | retail, manufacture (production waste) |
| Forecast accuracy (WAPE, bias) | per segment, per location, per customer | all |
| Capacity utilisation | planned hours ÷ available hours per resource/week | manufacture |
| Schedule adherence | production orders completed in their week with ≥95 % qty ÷ orders due | manufacture |
| RM days of supply | RM on hand ÷ avg daily dependent demand | manufacture |
| Landed-cost variance | actual landed ÷ planned landed − 1 per shipment | distribute (importer) |
| Expiry risk value | Σ at-risk units × cost (FEFO, `inv/shelf_life_math.py:49`) | lot-bearing segments |

---

## 8. Implementation checklist per profile (what a company configures and uploads)

Consistent with the data-contract principles in CLAUDE.md: strict validation, nothing dropped silently, readiness
score per profile, defaults only as labelled assumptions. Entities use the contract v2 ids and its
requirement letters (R required · r recommended, a labelled assumption otherwise · o optional · – not applicable);
SV = required when the segment applies. The contract's ordered steps (its §6.1) govern the loading order.

### 8.1 Entities per profile (contract v2 ids)

| Contract entity | Columns this spec relies on (beyond the contract's keys) | distribute | retail | manufacture | Segment requirements | Feeds |
|---|---|---|---|---|---|---|
| E01 `items` | product_type, stock_uom, case_qty, shelf_life_days, lifecycle_status, launch_date, barcode, hs_code; **+§8.2**: temp_class, hazmat_class, sanitary_reg_*, controlled_class, substitution_group, style/size/colour, season_code, mfg_strategy, returnable | R | R | R | SV: shelf life (R-GRO, R-PHA, D-PHA, D-FOOD, M-FB); size/colour (R-FAS, M-GAR); registration (D-PHA) | everything |
| E02 `item_uoms` | factor, use; **+§8.2** catch kind + nominal/min/max weight; pallet/layer/inner kinds | r | R | R | SV: catch weight (R-GRO, D-FOOD, M-FB) | CORE-12/13 |
| E03 `locations` | role, parent_code, calendar_code, legal_entity, open/close dates, region; **+§8.2** roles `customer_site`/`subcontractor`, temp_classes, capacity_by_class, gln | R | R | R | SV: gln (D-PHA); capacity (D-FOOD, D-AGRO, D-IMP) | CORE-03 |
| E04 `calendars` | day_kind per calendar | r (country holidays preset) | R | R (+ shift hours via E18) | — | CORE-20 |
| E05 `suppliers` | currency, incoterm, LT, σ_L, min order value; **+§8.2** credit_limit, rtv_allowed/window/fee, container_types | R | R | R | SV: incoterm + landed profile (D-IMP) | DIS-01..04, DIS-16/17 |
| E06 `item_suppliers` | cost, currency, moq, pack_size, LT, location; **+§8.2** priority, split_pct | R | R | R (RM) | — | DIS-01 |
| E07 `price_breaks` | min_qty, unit_price, validity; **+§8.2** deal rows (discount_pct in a window) | o | o | o | SV: deals (D-CPG, D-PHA) | DIS-22 |
| E08 `item_location_policy` | supply_type, source_code, planning_status, display_min_qty, max_qty, review_period_days, service_level; **+§8.2** backroom_max_qty, inspection_days, lot-sizing rule (make), mto flag | r | R | R | — | CORE-04, RET-05, PLT-03/07 |
| E09 `customers` | segment, priority_tier, service_level, channel, ship_from_code; **+§8.2** credit_limit, credit_status, mrsl_days/mrsl_pct, price_list | R | o (R-OMNI r) | R | SV: MRSL (D-PHA, D-FOOD, M-FB), credit (D-AGRO) | CORE-08/15, DIS-18 |
| E10 `sales` | flow_type, document_type, customer_code, prices, promo, unfulfilled_qty, on_hand_qty, channel; **+§8.2** return_reason, resaleable, lot_code, serial, order_type (special order) | R | R per store, daily r | R (dispatches) | SV: lot on dispatch (D-PHA recall) | forecasting, CORE-09/10 |
| E11 `inventory` | on_hand, lot_code, expiry_date, quality_hold_qty, reserved_qty; **+§8.2** lot_status, owner, potency_pct, weight | R current, r history | R (history for censoring/phantom) | R | SV per CORE-14 | CORE-05/14/16/26, RET-11 |
| E12 `supply_orders` | order_type purchase/production/subcontract, expected_date, resource_code, shipment_ref, etd, eta | R | R | R | SV: shipment fields (D-IMP) | CORE-05, PLT-06/10/16 |
| E13 `receptions` | dates, qty, rejected, lot, expiry; **+§8.2** weight (catch) | r | r | r | SV: weight (catch weight) | DIS-23, CORE-13 |
| E14 `customer_orders` | kind, due/promised dates, probability, consumes_forecast, priority; **+§8.2** channel (online reservation) | r | o (R-OMNI R) | r | — | DIS-06, RET-22 |
| E15 `transfers` | from/to, expected_date, qty | o | R | o | — | CORE-05 |
| E16 `lanes` | from_type, LT, σ_L, order/delivery weekdays, cutoff, cost, capacity | o | R (CEDIS→stores, DSD supplier→store) | o | — | CORE-04, RET-04/06/07 |
| E17 `bom` | qty_per, parent_batch_qty, scrap_pct, yield_pct, version, validity, phantom; **+§8.2** line type (`co_product`, `by_product`, `kit`), output_share, potency_adjusted, size attribute | o (kits) | – | R | SV: co-products (M-FB, M-CHEM), matrix BOM (M-GAR) | PLT-02/13/18, DIS-20 |
| E18 `resources` | capacity_hours_week, efficiency, calendar | – | – | r | — | PLT-08 |
| E19 `routings` | rate, setup, batch_min/multiple, production LT | – | – | R | SV: fixed vessel batch (M-CHEM, M-FB) via §8.2 `batch_fixed_qty` | PLT-06/07/08 |
| E20 `promotions` | mechanic, scope, location, expected uplift; **+§8.2** scope `customer` (trade deals) | r (D-CPG) | r | o | — | CORE-23, RET-10, DIS-09 |
| E21 `supersessions` | factor, effective_date, history_mode; **+§8.2** type `interchange` (two-way) | o | o | o | SV: D-AUTO, R-ELE r | CORE-18 |
| E22 `store_assortment` | ranged, validity, facings, planogram_code, display min, shelf capacity | – | r | – | — | RET-03/05 |
| E23 `landed_cost_profiles` | freight mode/value, insurance, duty on CIF, broker, fx source | o | – | o | SV: D-IMP r | DIS-03 |

### 8.2 What this spec needs that contract v2 does not define yet (for the contract to absorb)

| Proposed addition | Kind | Needed by | Requirement |
|---|---|---|---|
| E01 `temp_class`, `hazmat_class` | columns | CORE-35, DIS-14 | SV (D-FOOD, D-PHA, R-GRO, M-FB, M-CHEM) |
| E01 `sanitary_reg_no`, `sanitary_reg_valid_to`, `controlled_class`, `substitution_group`, `receipt_mrsl_days` | columns | DIS-13, RET-18, CORE-15 | SV (D-PHA, R-PHA, lot segments) |
| E01 `style_code`, `attr_size`, `attr_colour` (generic `attr_*`) | columns | CORE-17 | SV (R-FAS, M-GAR) |
| E01 `season_code`, `mfg_strategy` (`mts`,`mto`,`ato`), `returnable` | columns | DIS-19, RET-16, PLT-03, PLT-24 | SV / r for M |
| E02 `kind` (`inner`,`case`,`layer`,`pallet`,`catch`) + `nominal_weight`, `min_weight`, `max_weight` | columns | CORE-12, CORE-13, RET-09 | SV catch weight |
| E03 roles `customer_site`, `subcontractor`; `temp_classes`, `capacity_by_class`, `gln` | enum + columns | CORE-03, CORE-34, DIS-24, PLT-16, DIS-13 | SV |
| E05 `credit_limit`, `rtv_allowed`, `rtv_window_days`, `rtv_restocking_fee_pct`, `container_types` | columns | DIS-17, DIS-16, RET-18, DIS-04 | r (D), SV |
| E06 `priority`, `split_pct` | columns | DIS-01 | o |
| E07 deal rows (`discount_pct`, window) | rows | DIS-22 | SV (D-CPG, D-PHA) |
| E08 `backroom_max_qty`, `inspection_days`, `lot_sizing_rule`, `poq_periods`, `batch_fixed_qty` | columns | RET-05, CORE-11, PLT-07 | R retail stores / R make items |
| E09 `credit_limit`, `credit_status`, `mrsl_days` / `mrsl_pct`, `price_list` | columns | DIS-18, CORE-15, CORE-23 | SV |
| E10 `return_reason`, `resaleable`, `lot_code`, `serial`, `order_type` | columns | CORE-10/11, DIS-13, RET-19/20 | r / SV |
| E11 `lot_status` (`released`,`quarantine`,`blocked`,`recalled`), `owner` (`own`,`consigned_in`,`consigned_out`,`customer`), `potency_pct`, `weight` | columns | CORE-14, CORE-16, PLT-14, PLT-17 | SV |
| E13 `weight` | column | CORE-13 | SV catch weight |
| E17 line `type`, `output_share`, `potency_adjusted`, `attr_size` | columns | PLT-13, PLT-14, PLT-18 | SV |
| E21 `type` (`replace`,`interchange`) | column | CORE-18, DIS-10 | SV D-AUTO |
| `customer_items` (customer, item, customer_item_code, exclusive, validity) | new entity, distributor module | DIS-08 | r (D) |
| `price_lists` (code, item, price, currency, valid_from/to, channel) | new entity, core | CORE-23, RET-17 | r (R, D-CPG) |
| `production_reports` (order, date, good, scrap, consumption lines) | new entity, plant module | PLT-20 | r (M) |
| `families` (code, cycle_days, min_run, sequence_rank, changeover_hours) | new entity, plant module | PLT-15, PLT-22 | SV (M-PLA, M-CHEM, M-FB) |
| `shipment_milestones` (shipment_ref, milestone, planned, actual) | new entity, distributor module | DIS-02 | SV (D-IMP) |
| `otb_plan` (category, month, planned sales/end stock/markdown) | new entity, retail+distributor modules | RET-16, DIS-17 | SV (R-FAS) / r (D) |
| `seasons` (code, region, start, peak, end) | new entity, distributor module | DIS-19 | SV (D-AGRO) |
| `customer_forecasts` (customer, item, period, qty, version) | new entity, plant module | PLT-17 | SV (M-CM) |
| `customer_consumption` (customer_site, item, date, qty) | new entity, distributor module | DIS-24 | SV (D-PHA, D-AUTO) |
| `size_curves` (scope, style or category, size, share) | optional upload (learned by default) | CORE-17 | o |

### 8.3 Non-data configuration per profile (the readiness checklist shows each as done/pending)

- All: profile + segments (CORE-01); service matrix review (CORE-24); calendars country (CORE-20); roles from
  templates and location scope for each user (CORE-27); approval rules; alert routing (CORE-33); modules to switch
  on (`plant` / `retail` / `distributor`).
- `distribute`: customer segments and targets; supplier order days; container types (D-IMP); RTV policies.
- `retail`: store delivery days per source; presentation minimum rule; DSD items; new-store reference stores.
- `manufacture`: make/buy per item; MTS/MTO; time fences; lines and calendars; lot-sizing rules; families.

---

## 9. Dependency-ordered build plan (work packages for parallel agents)

Rules: B is sequential B1→B2→B3→B4 (roadmap); B0 runs alongside B (separate files: contract, ingest, validation);
B5 after B1; B6 alongside B2–B4. In C and D, packages own disjoint files; **`svc` is a hot file**: packages add
policy functions in `FC/policy/` and DemandSource/SupplySource implementations, and one *integration* step per
wave wires them into `svc` (serialised). Every package ships golden tests on the semáforo before any refactor.

| WP | Contents (capability IDs) | Wave | Depends on | Files/areas owned | Parallel with |
|---|---|---|---|---|---|
| WP-B0 | CORE-30: contract v2 as specified (its WP1–WP10, contract §8.3) plus the §8.2 additions | B0 | — | `backend/datasets/`, `backend/inventory_sync/`, new `backend/contract/`, `FC/data/` validators | B1–B6 |
| WP-B1 | CORE-02, CORE-24 resolver part, move `_z_for`/`_safety_stock`/`_calc_recommended` (`svc:51,1779,1937`) to `FC/policy/` | B1 | Wave A | `FC/policy/`, `inv/defaults.py`, `inv/stock_defaults_service.py`, `inv/signal_thresholds.py`, `svc` | B0 |
| WP-B2 | CORE-03, CORE-04 (model), CORE-16, CORE-20 (location/supplier days), CORE-22, CORE-35, RET-02, lane defaults labelled `default` (contract §9) | B2 | B1 | `warehouses`/`locations` migrations, `inv/warehouse_service.py`, `inv/transfer_lane_service.py`, `inv/series.py` | B0, B6 |
| WP-B3 | CORE-06, CORE-07 | B3 | B2 | new `backend/planning/` (protocols, registry), `backend/modules/registry.py` | B0, B6 |
| WP-B4 | CORE-01 presets §6, CORE-27 templates, CORE-29 skeleton, vocabulary §7.1 | B4 | B3 | new `backend/profiles/`, `Frontend` onboarding + `translations.ts` | B0, B5, B6 |
| WP-B5 | CORE-31 | B5 | B1 | `inv/status_snapshot.py`, forecast storage, `backend/workers/` | B2–B4 (coordinate `svc` reads) |
| WP-B6 | CORE-32, CORE-21 FX at receipt, DIS-23 OTIF base | B6 | B1 | `backend/po_erp/`, `inv/reception_service.py`, `backend/fx/` | B2–B5 |
| WP-C1 | CORE-05, CORE-04 alternates, DIS-01 core, PLT-10 interface | C | B3 | `FC/policy/position.py`, PO line `expected_date` migration | C2–C6 |
| WP-C2 | CORE-25, CORE-34, RET-09, DIS-04 | C | B1, B2 | `FC/policy/order_qty.py`, `FC/business/purchase_constraints.py`, `FC/business/optimizer.py` | C1, C3–C6 |
| WP-C3 | CORE-23, CORE-26, RET-01, RET-19 routing, size-curve maths (CORE-17 FC part) | C | B5 | `FC/models/`, `FC/features/`, `FC/hierarchy.py`, `FC/training/router.py` | C1, C2, C4–C6 |
| WP-C4 | CORE-08, CORE-09, CORE-10, CORE-11, DIS-05, DIS-06, DIS-09, DIS-18, RET-22, PLT-19 | C | B3 | `customers` tables, `inv/committed_demand_service.py`, ingest flow types, `FC/data/gate.py` | C1–C3, C5, C6 |
| WP-C5 | CORE-24 matrix UI, DIS-23 σ_L per route | C | B1, B6 | `inv/service_level_classes.py`, `inv/lead_time_stats.py` | all C |
| WP-C6 | CORE-12, CORE-13, CORE-14, CORE-15, CORE-17 data model, CORE-18, CORE-19, DIS-13 fields, PLT-12 | C | B2 | items/uom/lots migrations, `inv/lot_service.py`, `inv/shelf_life_math.py` (→ `FC/policy/shelf_life.py`), `inv/analogy_service.py` | C1–C5 |
| WP-C-int | wire C1–C6 into `svc` + golden tests | C | C1–C6 | `svc` | — (serial) |
| WP-D1a | PLT-01, PLT-06 action, PLT-09 signals, DIS-20 kits as dependent DemandSource | D | WP-C-int | `svc` (one integration), `inv/bom_service.py` | D2, D3 (their non-`svc` parts) |
| WP-D1b | `plant` module: PLT-02–05, 07, 08, 10, 11, 13–18, 20–25; MRP maths `FC/policy/mrp.py` | D | D1a | `backend/modules/plant/`, `FC/policy/mrp.py`, Frontend `/plan-de-produccion` | D2, D3 |
| WP-D2 | `retail` module: RET-03–05, 07, 08, 10–13, 15–18, 21, 23, 25, 26 | D | WP-C-int, DIS-17 OTB maths (or build `FC/policy/otb.py` here first) | `backend/modules/retail/`, `FC/policy/newsvendor.py`, `FC/policy/allocation_push.py` | D1b, D3 |
| WP-D3 | `distributor` module: DIS-02, 03, 08, 13, 16, 17, 19, 22, 24, 27, 28; `FC/policy/otb.py` | D | WP-C-int | `backend/modules/distributor/`, `FC/policy/otb.py`, `FC/procurement/` | D1b, D2 |
| WP-E1 | CORE-28 mobile flows, CORE-33 routing, all KPI screens (CORE-29, RET-25, DIS-28, PLT-25) | E (may start after B4) | owning packages | `Frontend/` per flow | — |
| WP-O | All O items, after their WP's N set ships | after D | — | per module | — |

Critical path: B1 → B2 → B3 → C-int → D1a → D1b (plant is the longest: MRP + capacity). Retail and distributor
modules can start their non-`svc` parts (tables, screens, FC maths with unit tests) as soon as B3 lands.

---
## 10. Competitive check (NECESSARY and NECESSARY-SV capabilities)

Columns: **NS** Netstock · **SL** Slimstock Slim4 · **RX** RELEX · **CE** Celes · **IP** Inventory Planner ·
**KA** Katana · **MR** MRPeasy · **OD** Odoo (MRP/Inventory) · **ENT** SAP IBP / Kinaxis / o9 / Blue Yonder.
Marks: **Y** documented on public vendor pages or review sites · **P** partial, add-on or limited · **N** not found
in public material · **?** not verifiable from public material. Indicative as of 2026-12; the Wave E competitive
refresh (`docs/competitive-analysis-2026-11.md`) must verify every Y before it reaches the landing. Evidence used:
[S13][S14][S15][S19][S20][S21] and the wave-2 digest. "Position" = where StockAI stands **after** the N set ships.

| Capability (IDs) | NS | SL | RX | CE | IP | KA | MR | OD | ENT | StockAI today | Position after N set |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Profile presets / vertical defaults (CORE-01) | P | P | Y | N | N | N | N | P | Y (consultants) | ABSENT | Ahead for SMB (self-serve, Spanish) |
| Param resolver with provenance (CORE-02) | P | P | P | ? | N | N | N | N | P | PARTIAL | Ahead (explainability) |
| Location roles, network, DRP (CORE-03/04, RET-07, DIS-21) | Y | Y | Y | Y | P | N | N | P | Y | PARTIAL | Parity |
| Time-phased position (CORE-05) | Y | Y | Y | ? | P | P | Y | Y | Y | PARTIAL | Parity |
| Customer dimension, fill rate per customer, open orders (CORE-08, DIS-05/06) | Y | Y | Y | N | N | P | P | P | Y | PARTIAL | Parity; ahead with customer portal |
| Flow types, returns separate (CORE-09/10/11) | P | P | Y | ? | P | N | N | P | Y | PARTIAL | Parity |
| UoM conversions (CORE-12) | Y | Y | Y | ? | P | Y | Y | Y | Y | PARTIAL | Parity (catch-up) |
| Catch weight (CORE-13) | N | ? | P | N | N | N | N | P (apps) | Y | ABSENT | Ahead of SMB tools |
| Lots/expiry/FEFO, lot status (CORE-14) | P | Y | Y | ? | N | Y | Y | Y | Y | PARTIAL | Parity |
| MRSL per customer (CORE-15) | N | ? | P | N | N | N | N | P | Y | ABSENT | Ahead of SMB tools |
| Stock status/ownership buckets (CORE-16) | P | P | Y | ? | N | P | P | Y | Y | PARTIAL | Parity |
| Matrix items + size curves (CORE-17, RET-15, PLT-18) | P | P | Y | ? | P (variants) | Y (variants) | P | Y (variants) | Y | ABSENT | Parity |
| Supersession / interchange (CORE-18, DIS-10) | Y | Y | Y | ? | N | N | N | N | Y | ABSENT | Parity |
| Lifecycle + NPI analogies (CORE-19) | Y | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Calendars incl. LatAm holidays (CORE-20) | P | P | Y | Y | N | P | P | P | Y | PARTIAL | Ahead (LatAm catalog) |
| Multi-currency, FX at date (CORE-21) | Y | Y | Y | ? | Y | Y | Y | Y | Y | PARTIAL | Parity |
| Multi-company consolidation (CORE-22) | P | P | Y | ? | N | N | N | Y | Y | PARTIAL | Parity |
| Price/promo as drivers (CORE-23, RET-10) | P | Y | Y | Y | P | N | N | N | Y | PARTIAL | Parity |
| Service policy by class (CORE-24) | Y | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Ordering constraints, order days, MOV (CORE-25) | Y | Y | Y | ? | Y | P | P | P | Y | PARTIAL | Parity |
| Containers / consolidation (DIS-04) | Y | Y | Y | N | P | N | N | N | Y | PARTIAL | Parity |
| Stockout censoring (CORE-26) | P | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Role/approval templates (CORE-27) | P | P | Y | ? | P | P | P | Y | Y | EXISTS (mechanism) | Ahead (approval chains already rich) |
| Mobile flows (CORE-28, RET-26) | P | P | Y | ? | N | Y (shop floor) | Y (add-on) | Y | Y | PARTIAL | Parity |
| KPI sets per role (CORE-29, RET-25, DIS-28, PLT-25) | Y | Y | Y | Y | Y | P | P | P | Y | PARTIAL | Parity |
| Data contract + readiness (CORE-30) | P | P | P | ? | N | N | N | N | P | PARTIAL | Ahead |
| Storage/cold capacity, temp class (CORE-34/35, DIS-14) | P | P | Y | ? | N | N | N | P | Y | ABSENT | Parity |
| SKU×store forecast with correct σ, reconciliation (RET-01/02) | P | Y | Y | Y | N | N | N | N | Y | BUGGY | Parity |
| Ranging per store (RET-03) | P | Y | Y | Y | N | N | N | N | Y | ABSENT | Parity |
| Store order/delivery calendars (RET-04) | P | Y | Y | Y | N | N | N | N | Y | ABSENT | Parity |
| Presentation min / shelf capacity (RET-05) | P | Y | Y | ? | N | N | N | N | Y | PARTIAL | Parity |
| DSD per item×store (RET-06) | ? | Y | Y | ? | N | N | N | N | Y | ABSENT | Parity |
| Push allocation CEDIS→stores (RET-08) | P | Y | Y | Y | N | N | N | N | Y | PARTIAL | Parity |
| Phantom inventory (RET-11) | N | ? | Y | ? | N | N | N | N | Y | ABSENT | Ahead of SMB tools |
| Shrink incl. unknown (RET-12) | N | P | Y | ? | N | N | N | P | Y | PARTIAL | Parity |
| Fresh daily ordering (RET-13) | N | P | Y | ? | N | N | N | N | Y | PARTIAL | Behind RELEX, ahead of SMB tools |
| Season OTB, markdown (RET-16/17) | N | P | Y | ? | P | N | N | N | Y | PARTIAL (OFF module) | Parity for SMB |
| Pharmacy specifics (RET-18) | N | P | P | ? | N | N | N | P | P | PARTIAL | Ahead in LatAm SMB |
| Intermittent/special orders (RET-19) | Y | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Omnichannel reservations (RET-22) | P | P | Y | ? | Y | P | N | Y | Y | PARTIAL | Parity |
| New store forecast (RET-23) | N | P | Y | Y | N | N | N | N | Y | ABSENT | Parity |
| Multi-supplier selection (DIS-01) | Y | Y | Y | ? | P | P | P | P | Y | PARTIAL | Parity |
| Import shipments + milestones (DIS-02) | P | P | P | N | P | N | N | P | Y | ABSENT | Ahead of SMB planners |
| Landed cost profile (DIS-03) | P | P | P | N | P | P | P | Y | Y | PARTIAL | Parity |
| Customer assortment / private label (DIS-08) | P | P | Y | ? | N | N | N | P | Y | ABSENT | Parity |
| Sell-in deal / forward-buy detection (DIS-09) | P | P | Y | ? | N | N | N | N | Y | PARTIAL | Ahead of SMB tools |
| Pharma regulatory data, recall (DIS-13) | N | P | P | ? | N | P (lot trace) | P | Y | Y | ABSENT | Ahead for planning-only tools |
| Excess & obsolescence actions (DIS-16) | Y | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| OTB + supplier credit (DIS-17) | P | P | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Customer credit annotating demand (DIS-18) | N | N | N | N | N | N | N | P | P | ABSENT | Ahead |
| Seasonal pre-season planning (DIS-19) | P | Y | Y | ? | P | N | N | N | Y | PARTIAL | Parity |
| Kits → component demand (DIS-20) | Y | Y | P | ? | Y | Y | Y | Y | Y | PARTIAL | Parity (catch-up) |
| Deals/price breaks (DIS-22) | P | Y | Y | ? | N | N | N | P | Y | PARTIAL | Parity |
| Supplier OTIF, σ_L per route (DIS-23) | Y | Y | Y | ? | P | P | P | P | Y | PARTIAL | Parity |
| Consignment-out (DIS-24) | N | P | P | N | N | N | N | Y | Y | ABSENT | Parity |
| RM in status, MRP, PRODUCIR (PLT-01/05/06/09) | P | P | P | N | P | Y | Y | Y | Y | BUGGY | Parity; ahead on forecast quality feeding MRP |
| Multi-level BOM with scrap/yield/versions (PLT-02) | P | P | P | N | P | Y | Y | Y | Y | PARTIAL | Parity |
| MTS/MTO/ATO, time fences (PLT-03/04) | N | P | P | N | N | Y | Y | P | Y | ABSENT | Parity |
| Lot sizing for production (PLT-07) | N | P | P | N | N | P | Y | P | Y | ABSENT | Parity |
| RCCP per line (PLT-08) | N | P (APS) | P | N | N | P | Y | N (infinite) | Y | ABSENT | Ahead of Odoo/NS |
| Produced lots, RM expiry vs plan (PLT-11/12) | N | P | P | N | N | Y | Y | Y | Y | PARTIAL | Parity; ahead on expiry-driven planning |
| Co-/by-products (PLT-13) | N | N | N | N | N | P | P | Y | Y | ABSENT | Parity with ERPs |
| Campaign families (PLT-15) | N | P | P | N | N | N | N | N | Y | ABSENT | Ahead of SMB tools |
| Subcontracting / maquila (PLT-16/17) | N | N | N | N | N | Y (outsourced) | Y | Y | Y | ABSENT | Parity |
| Production reporting / floor capture (PLT-20) | N | N | N | N | N | Y | Y | Y | Y | PARTIAL (quality, OFF) | Parity |
| MRP exceptions (PLT-21) | N | P | P | N | N | P | Y | Y | Y | ABSENT | Parity |
| S&OP by family (PLT-22) | P | Y | Y | N | N | N | N | N | Y | PARTIAL | Parity |
| Packaging artwork run-out, returnables (PLT-23/24) | N | N | N | N | N | N | N | P | P | ABSENT | Ahead |

**Reading:** after the N set StockAI is at parity with distribution planners (Netstock, Slim4) on distribution,
ahead of every SMB planning tool on LatAm-specific items (catch weight, MRSL, customer credit, pharma data, holiday
catalog, Spanish, imports), at parity with SMB MRPs (Katana/MRPeasy/Odoo) on manufacturing **plus** a forecast they
lack, and still behind RELEX/ENT on fresh-food depth (weather, space-aware) — those stay O.

---

## 11. Sources

- [S1] DeHoratius, N. & Raman, A. (2008) "Inventory Record Inaccuracy: An Empirical Analysis", *Management Science* 54(4):627–641 — 65 % of ~370,000 records in 37 stores inaccurate. https://pubsonline.informs.org/doi/references/10.1287/mnsc.1070.0789 · https://ideas.repec.org/a/inm/ormnsc/v54y2008i4p627-641.html
- [S2] Gruen, Corsten & Bharadwaj — worldwide retail out-of-stock average 8.3 % (FMI/GMA). https://fmi.org/newsroom/news-archive/view/2002/10/14/new-industry-study-explores-root-causes-of-global-out-of-stock-dilemma · https://retailwire.com/discussion/study-online-retailers-losing-billions-in-sales-to-out-of-stocks/
- [S3] MIT thesis "Size curve optimization for replenishment products" (Nike) — size curves; splitting style-colour SS by size under-serves fringe sizes. https://dspace.mit.edu/handle/1721.1/104400
- [S4] SAP Help — goods-receipt shelf-life expiration date check against minimum remaining shelf life. https://help.sap.com/saphelp_46C/helpdata/EN/12/085b35470311d1894a0000e8323352/content.htm
- [S5] SAP blog "The shelf life race" — large customers contract a minimum remaining shelf life at delivery. https://blogs.sap.com/2013/11/05/the-shelf-life-race/
- [S6] Microsoft Learn — catch weight: inventory unit vs catch-weight unit, min/max interval. https://learn.microsoft.com/en-us/training/modules/configure-use-process-manufacturing-dyn365-supply-chain-mgmt/11-catch-weight
- [S7] Infor M3 — Catch Weight Management (variable relationship between units). https://docs.infor.com/m3udi/2026.10/en-us/m3beud/scexechs/mms360.html
- [S8] Argentina — Res. MS 435/2011 (GTIN + serial for unit identification) https://e-legis-ar.msal.gov.ar/htdocs/legisalud/migration/pdf/17602.pdf · Disp. ANMAT 7038/2015 (GLN of establishments) https://www.argentina.gob.ar/normativa/nacional/norma-251595/texto · Disp. ANMAT 6223/2025 (system update, traceable list) https://www.boletinoficial.gob.ar/detalleAviso/primera/330768/20250903
- [S9] Brazil — ANVISA SNCM guide (RDC 157/2017; IUM: registration/GTIN, serial, expiry, lot). https://www.gov.br/anvisa/pt-br/assuntos/fiscalizacao-e-monitoramento/rastreabilidade/Guia_SNCM_ver2_0.pdf
- [S10] Mexico — COFEPRIS verification act for medicine warehouses (lot, expiry, movement records). https://www.gob.mx/cms/uploads/attachment/file/172741/AC-64_Almacenes_de_deposito_y_distribucion_de_medicamentos_e_Insumos.pdf
- [S11] Colombia — MinSalud draft resolution memo on wholesale/retail pharmaceutical establishments (status: draft; distributor lot-traceability duty not confirmed). https://www.minsalud.gov.co/Normativa/anexosproyectos/Memoria%20Justificativa%20Res%20abast_20260721222407.pdf · INVIMA normogram https://normograma.invima.gov.co/
- [S12] StockIQ — auto parts forecasting and supersession. https://stockiqtech.com/blog/auto-parts-forecasting-process/
- [S13] RELEX — automotive parts distribution. https://www.relexsolutions.com/industries/wholesale-distribution/automotive-parts/
- [S14] RELEX — fresh store ordering and weekday variation (spoilage reduction claims are vendor claims). https://www.relexsolutions.com/solutions/fresh-store-ordering/ · https://www.relexsolutions.com/fresh-forecasting-replenishment-master-weekday-variations/
- [S15] Katana shelf-life/batch tracking https://katanamrp.com/shelf-life-management · MRPeasy vs Katana (subcontracting, shop-floor app) https://www.mrpeasy.com/mrpeasy-vs-katana
- [S16] Oracle JD Edwards — process manufacturing planning (pacing co-product, by-products not planned) and batch planning (batch size by vessel). https://docs.oracle.com/en/applications/jd-edwards/supply-chain-manufacturing/9.2/eoarp/understanding-process-manufacturing-planning.html · https://docs.oracle.com/en/applications/jd-edwards/supply-chain-manufacturing/9.2/eoarp/batch-planning.html
- [S17] Agri-input channel credit as a seasonal parameter; pre-season stocking and returns. https://resources.rework.com/libraries/agri-inputs-growth/channel-credit-financing · https://resources.rework.com/libraries/agri-inputs-growth/pre-season-stocking-liquidation
- [S18] Consignment vs VMI. https://docs.oracle.com/cd/G17334_01/fscm92pbr52/eng/fscm/sinv/UnderstandingConsignedPurchasesinInventoryManagement-9f2458.html · https://www.scielo.br/j/prod/a/4wmB9Qqbs8xr8cwkXY47kHp/?lang=en
- [S19] Celes (Colombia) — AI store replenishment, 8,500+ stores, ERP/POS integration. https://forbes.co/emprendedores/esta-startup-barranquillera-levanto-us5-millones-para-conquistar-su-expansion-regional
- [S20] Teamcore — retail execution, sell-out, stock-out alerts. https://teamcore.net/us
- [S21] Netstock — retail page and feature listings (supersession, multi-location, customer/channel forecasts, multi-level BOM per review sites). https://www.netstock.com/industries/retail/ · https://www.g2.com/products/netstock/features · https://www.softwareadvice.com/scm/netstock-profile/
- [S22] Universidad de los Andes — agro-input dealers and non-bank credit in Colombia. https://repositorio.uniandes.edu.co/bitstream/handle/1992/54081/dcede2021-56.pdf
- [S23] SPS Commerce — size curves and pack configurations. https://www.spscommerce.com/community/articles/how-size-curves-and-pack-configurations-improve-inventory-performance

**Not verified (flagged †-style in the text):** a published LatAm grocery-chain MRSL percentage at receipt (searched;
chains keep it in supplier manuals); Colombia's binding distributor-level lot traceability rule (only a draft
found, [S11]); Brazil's current SNCM go-live schedule ([S9] guides only). None of these change a classification:
lots/expiry/MRSL are necessary for those segments on operational grounds alone.

---

## 12. Sub-vertical go-live sets (what must exist before a company of that type is onboarded)

"Base" = every N row of §1 and of the company's profile table. The list adds the N-SV rows that the sub-vertical
needs. A company may go live only when its set is built; the readiness screen (CORE-30) names any missing row.

| Sub-vertical | Base + these N-SV rows |
|---|---|
| R-GRO supermarkets/fresh | CORE-13, CORE-14, CORE-15, CORE-23, CORE-35, RET-13, RET-14 |
| R-PHA pharmacies | CORE-14, CORE-15, CORE-23, RET-13 (cold items), RET-18 |
| R-HW hardware / home improvement | CORE-17 (paint bases, if used), CORE-23, RET-16 (seasonal departments), RET-19 |
| R-FAS fashion / apparel | CORE-11, CORE-17, CORE-23, RET-15, RET-16, RET-17, RET-27 |
| R-CON convenience | CORE-14, CORE-15, CORE-23, CORE-34, RET-13, RET-21 |
| R-ELE electronics | CORE-11, CORE-17 (variants), CORE-23, RET-17, RET-20, RET-27 |
| R-OMNI any online seller | CORE-11, RET-22, RET-27 |
| D-CPG consumo masivo | CORE-14/15 (food & cosmetics lines), CORE-23, DIS-09, DIS-12, DIS-18 (traditional trade), DIS-22 |
| D-PHA pharma / devices | CORE-11, CORE-14, CORE-15, CORE-34, CORE-35, DIS-12, DIS-13, DIS-14, DIS-22, DIS-24, DIS-26 |
| D-FOOD food / cold chain | CORE-13, CORE-14, CORE-15, CORE-34, CORE-35, DIS-12, DIS-14, DIS-15 |
| D-AUTO hardware / autoparts | CORE-11, DIS-24 (workshop programs), DIS-26 (and DIS-10 emphasis) |
| D-AGRO agro inputs | CORE-34, DIS-18, DIS-19 |
| D-IMP importers | CORE-34, DIS-02, DIS-03, DIS-04, DIS-19 (seasonal imports), DIS-26 (electronics), DIS-27 |
| M-FB food & beverage | CORE-13 (meat/cheese), CORE-14, CORE-15, CORE-34, CORE-35, PLT-11, PLT-12, PLT-13, PLT-15, PLT-16 (co-packing), PLT-23, PLT-24 |
| M-CPG consumer goods | CORE-14 (cosmetics), CORE-23, PLT-11, PLT-12, PLT-23 |
| M-PLA plastics / packaging | PLT-15 |
| M-CHEM chemicals | CORE-14, CORE-35, PLT-11, PLT-12, PLT-13, PLT-14, PLT-15 |
| M-GAR garments | CORE-17, PLT-16, PLT-18 |
| M-CM contract manufacturing | PLT-16, PLT-17 |
| multi-entity groups (any profile) | CORE-22 |

---

## 13. Counts and the items most at risk of being missed

### 13.1 Counts (rows in each table; profile rows that only point to a core row are counted in both places)

| Table | N | N-SV | O | OUT | Total |
|---|---|---|---|---|---|
| §1 Shared core | 26 | 9 | 0 | 0 | 35 |
| §2 Retail | 16 | 11 | 7 | 0 | 34 |
| §3 Distributor | 13 | 14 | 5 | 1 | 33 |
| §4 Plant | 15 | 10 | 6 | 0 | 31 |

### 13.2 Top necessary items most likely to be missed (and why they matter)

1. **CORE-09/10 flow types and returns as a separate flow** — the easiest to forget because the file "just has
   sales"; without it CEDIS demand double-counts store transfers, a plant has no RM consumption, and returns
   silently cut fashion/electronics demand.
2. **CORE-15 minimum remaining shelf life per customer** — stock looks available and is unsellable to the biggest
   customers; nobody asks for it until the first rejected delivery.
3. **CORE-13 catch weight** — meat, cheese and deli plan in the wrong unit; it touches UoM inside the semáforo, so
   it cannot be bolted on later in a module.
4. **RET-06 direct-store-delivery items and RET-04 store delivery calendars** — chains run bread, dairy and
   beverages DSD; a CEDIS-only model proposes transfers that never happen and review periods that are wrong.
5. **PLT-01 raw materials in status with their own stock** — today they read as stock 0 (verified bug); every
   plant demo fails on it before MRP even starts.

Runners-up: DIS-18 customer credit hold (agro), PLT-24 returnable packaging (beverages), PLT-23 packaging
artwork run-out, DIS-24 consignment at customer sites (pharma/devices), CORE-16 stock status buckets
(quarantine/damaged), RET-23 new-store forecast.

### 13.3 Open points for the owner (decisions taken here, reversible)

- §0.4-2 serialisation reporting OUT: if a pharma customer requires StockAI to *report* to SNT/SNCM, it becomes a
  connector project, not a planning capability.
- †-marked preset values (§6) are assumptions; they ship labelled and every one is overridable.
- Segments as a second-level preset (§0.4-1) add one optional question to onboarding (multi-select, skippable).
