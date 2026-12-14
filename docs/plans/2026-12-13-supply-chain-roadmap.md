# Supply-chain roadmap — "ser los número 1"

**Owner decision:** 2026-12-13 (see CLAUDE.md "Owner decision 2026-12-13"). Everything listed here is requested;
build it in this order without re-asking item by item. Each wave is planned in detail (its own
`docs/plans/<date>-<wave>.md` with exact specs and tests) right before it runs.

**Sources:** the 2026-12-13 audit (5 pillars + 5 synthetic scenarios, executed against the real code) and the
wave-2 research (manufacturer, retailer, distributor + competitors, architecture readiness, data ingestion,
PO lifecycle + scale). Findings cite `file:line` in the wave plans.

**Positioning target.** Nobody in LatAm combines SMB-grade statistical forecasting (Netstock, Streamline) with
time-phased MRP/DRP, real purchasing constraints (imports, containers, cases, FX, UoM), per-customer service
and per-store replenishment, in Spanish, at SMB price, connected to local ERPs in days. Enterprise suites
(Kinaxis, o9, SAP IBP, Blue Yonder, RELEX) take 6–18 months; Odoo/Katana execute production but forecast
poorly; Celes (retail, CO), Datup and Teamcore cover slices. That gap is the product.

## Principles

1. **Correct numbers first.** No new capability is built on top of a known-wrong number (inventory position,
   safety stock, rounding, demand cleaning). Wave A fixes those first; Wave B locks them with golden tests.
2. **One policy engine, many profiles.** A profile is a preset of defaults with provenance `preset`; behaviour is
   decided per SKU×location (supply type, location role), so profiles combine (a manufacturer that also
   distributes and runs stores needs no special case).
3. **Maths in `ForecastingCore`, orchestration in `backend`, segment depth in modules** (OFF by default).
4. **Low compute.** Prefer arithmetic over the already-computed state, SQL, and global models over per-series
   training; every item states its compute cost.
5. **Explainable.** Every number keeps "Ver por qué" provenance, including the new `preset` and `default` sources.
6. **Complete profiles (owner, 2026-12-13):** "debemos incluir TODO lo que necesiten, si hay algo extra opcional ok, pero si
   es necesario debemos tenerlo". Each profile ships with everything its companies need to run on StockAI — including
   what a sub-vertical requires (fresh food, pharma, fashion, hardware/autoparts, food & beverage plants, garments,
   chemicals). "Later/then" items in Wave D are re-classified by `docs/specs/2026-12-14-business-profiles-capabilities.md`:
   necessary ⇒ in the module's first release; only genuinely optional extras ship after.

## Wave A — Quick wins (in progress: `docs/plans/2026-12-13-supply-chain-quick-wins.md`)

T1 inventory position drives the signal + σ_L default/provenance + supplier-name normalisation + one SS on screen ·
T2 rounding float fix, case-pack fallback/aliases, optimizer case packs, PO rule warnings ·
T3 sparse-export zero fill, stockout suspicion without stock data, promo-safe IQR, outlier choice respected,
metrics guards · T4 dispatches not silently sales, damped ETS, spike alert without false positives, consensus
caps ±50 %, walk-forward includes the latest data, no event×adjustment double count · T5 docs/learning match code
+ regression test on published examples.
**A6 (after T4 merges):** the profiler must never pick a customer column (`cliente`, `customer`, `client`) as the
group key (`ForecastingCore/forecasting_core/data/profiler.py:792-815`, verified with real files); the column
becomes an attribute and the user is told.

## Wave B0 — Data contract and implementation (designed first; built alongside B)

Owner: "si incluso la estructura de los archivos a subir… si alguien quiere esta app debe sacar el tiempo completo
para configurar todo bien y subir los datos necesarios".

- **Versioned data contract** (`contract v2`) per profile: one file (or ERP table) per entity — items (UoM,
  conversions, case/pallet, product type, shelf life, ABC overrides), locations (role, parent, calendar), suppliers
  (currency, incoterm, lead time and its variability, order days, min order value, capacity, landed-cost profile),
  item×supplier (cost, MOQ, case, lead time, primary/alternate), item×location policy overrides, sales/consumption
  history (date, item, location, customer, quantity, flow type, price, promo, document type for returns), inventory
  history snapshots, open POs with expected arrival, receptions history, open customer orders, transfers, BOM,
  production lines/capacity, planned promotions. Each column: required / recommended / optional per profile, type,
  accepted LatAm formats, and which calculation it feeds.
- **Templates and examples** per profile (Excel with instructions + CSV), with the same names in the UI, docs,
  API and ERP sync presets. Old files are mapped onto v2 and the gaps are listed.
- **Strict validation with exact messages:** row/column, what is wrong, how to fix it; nothing dropped silently
  (rows excluded are counted and downloadable).
- **Implementation checklist and readiness score:** per profile, which data is present, which numbers still use
  assumptions (and how much each assumption moves the result), and the next best thing to load. Real accounts are
  guided through it; the planning screens show "running on assumptions" where it applies.

## Wave B — Foundation (sequential; each step lands before the next)

- **B1 Policy engine.** `PlanningParams` + `ParamResolver` with scopes SKU×location > SKU > supplier×location >
  supplier > category > location role > global > preset > system, each value with its source. Move `_z_for`,
  `_safety_stock`, `_calc_recommended`, signal thresholds to `forecasting_core/policy/`. Golden test comparing
  every semáforo number before/after on fixture tenants. Hygiene folded in: routes + UI for cascade rules
  (category/global/location), `sku_suppliers` lead time/MOQ/cost read by the cascade, "pin contractual lead time"
  over the learned one, `holding_cost_pct` wired or removed, engine default L = backend default, cascade rules
  keyed by supplier id (not text), service level preference selectable.
- **B2 Location model.** Location role (`cedis`, `store`, `plant`, `warehouse`), parent location, transfer lanes
  without the silent "1 day, free" default (assumed values carry provenance), `supply_type` per SKU×location
  (`buy` / `make` / `transfer`), demand share learned per SKU×location from history (not one number per
  warehouse), warnings for stores in sales that match no location.
- **B3 Extension points.** `DemandSource` (forecast, committed, dependent BOM, children locations, module-provided)
  and `SupplySource` Protocols in core; `ModuleManifest` registered at startup so adding a module no longer edits
  7+ core files; status cache input tables extended (`bom_items`, location tables).
- **B4 Business profile.** `tenants.settings.business_profile` (combinable), one onboarding question, presets
  (distributor = today's behaviour; retail = sell-out per store, store lane lead time, display minimum, fill-rate
  target, delivery-day review period; plant = production lead time, batch as MOQ, dependent demand for raw
  materials), preview of affected SKUs before applying, vocabulary and KPI sets per profile.

- **B5 Scale for large accounts.** Forecasts stored per series in a table (winning model + needed quantiles, no
  duplicated history) instead of one zlib JSON blob decoded on every calculation (2,000 series = 317 MB / 17.5 s today;
  20k series ≈ 25 GB RAM per call); incremental status snapshot per SKU×location that also serves location-scoped users;
  training budget by ABC/XYZ (local models for A/X, global model for the long tail, fewer folds and refits for C:
  −70…90 % CPU); sales stored in a partitioned table appended incrementally (no full CSV rewrite per sync); vectorised
  history building (no `iterrows`); per-tenant compute fairness in the job queue.
- **B6 ERP round trip.** Receptions and PO status from the ERP; POs auto-closed when stock comes from the ERP (today a
  received PO is counted twice); unit cost learned from invoices, with currency; OTIF per PO vs promised date.

## Wave C — Core planning (parallel after B, disjoint files)

- **C1 Time-phased position.** Expected arrival on PO lines (import + UI + ERP sync), position by date, committed
  demand subtracted from available by due date (replaces the Wave A ruling that kept it as a rate), alternate
  suppliers from `sku_suppliers` when the primary cannot arrive in time.
- **C2 Ordering policy.** (s, S) split so crossing the reorder point orders ≈ R·d̄, not 1 unit; purchasing calendar
  (order weekdays per supplier / per store); minimum order value and truck/container capacity applied to the
  default suggestion (MILP already bounded); configurable rounding (up / nearest / tolerance %); pallet and layer
  above case; container types 20'/40'/40HC with fill target and same-origin consolidation.
- **C3 Forecasting.** Promo and price as known-future features (fed by planned promotions); ADI/CV² routing with
  TSB/ADIDA; per SKU×store forecasting with historical shares, σ scaled correctly for small stores (today ≈3× too
  low), champion per series, MinT reconciliation to CEDIS/region; "Todas" view no longer hides store stockouts.
- **C4 Demand semantics.** `flow_type` (sell-out / sell-in / production consumption) chosen per profile; peak→trough
  and order-batching detector that proposes spike exclusions; customer dimension: customer demand, open customer
  orders synced from ERP into committed demand with priorities, backorders, fill rate/OTIF per customer.
- **C5 Service policy.** Service-level rules by ABC×XYZ class with editable targets; capital-vs-service curve per
  class; σ_L per SKU×supplier (or route) when enough receptions.
- **C6 Data.** SKU supersession (old→new with factor, applied before training); unit-of-measure conversions
  (buy in cases, sell in units, kg); plus the data-ingestion and PO-lifecycle/scale findings of the wave-2 audits.

## Wave D — Profile modules (OFF until the company enables them)

- **D1 `plant`.** Core fixes first: MRP reads stock for every SKU (raw materials without sales are not stock 0),
  `product_type` emitted in status rows, multi-level explosion with low-level codes, raw materials receive purchase
  signals. Module: make/buy and MTS/MTO/ATO per item, production lead time, batch min/multiple, frozen zone; BOM
  extension (scrap %, yield, validity); weekly time-phased MRP with pegging; planned production orders and raw-
  material requisitions into the PO flow; `PRODUCIR` action; raw-material safety stock; RCCP per line; expiry risk
  of raw materials vs planned consumption. Then: yield learned from the `quality` module, co-/by-products,
  lot sizing (POQ, bounded Wagner-Whitin, campaigns), subcontracting, S&OP by family; later DDMRP and finite
  sequencing.
- **D2 `retail`.** Ranging per store; presentation minimum, shelf capacity and promotional presentation stock;
  order/delivery days per store; DRP: CEDIS gross requirement from time-phased store net needs → supplier POs;
  phantom-inventory detector suggesting counts; store KPIs (availability proxy, weeks of supply, sell-through,
  GMROI); shrink reason "theft/unknown". Then: push allocation from CEDIS, fresh daily ordering (newsvendor),
  cannibalisation/halo applied, store clusters and new-store forecasting, fashion buys/markdowns, omnichannel
  reservations, planogram import, roll cages.
- **D3 `distributor`.** Import plan (PO → container → BL → milestone ETA) and landed-cost profile per supplier
  (freight, insurance, duty % on CIF, broker, FX at date); alternate-supplier suggestion by landed cost, lead time
  and reliability; open-to-buy per category×month and credit limit per supplier; customer service levels by
  segment; kits feeding component demand; stock ageing and return-to-vendor. Later: regulatory traceability
  (GTIN/serial), VMI/consignment.

## Wave E — Trust and go-to-market

Learning content, manual, technical PDFs and landing claims regenerated against the new behaviour (with the Wave A
regression test extended); `docs/competitive-analysis-2026-11.md` refreshed (Slimstock MX, Netstock container
builder and agents, Teamcore, Datup, Celes, Lantern/Anchr/Plato; features StockAI already has that it omits);
browser walks of every new screen per CLAUDE.md; assistant tools for production, imports and store plans so it
never answers without data.

## Closing stages after each integration (owner, 2026-12-13)

After the work of a wave is integrated, and again at the end of the program, run in order:
1. **Verification research.** Independent agents re-check every change against the domain (literature, competitor practice) and
   the code (re-run the audit scenarios, recompute numbers by hand, look for silent failures). Findings become tasks.
2. **UI distribution analysis.** Where each capability lives in the app for the user's ease: navigation, screen grouping per
   profile and role, progressive disclosure, empty states, the implementation checklist journey. Output: an information
   architecture proposal with before/after, then tasks.
3. **Build** whatever stages 1–2 logically require (same SDD loop: implementer, review, merge).
4. **Test phase to the maximum in the browser:** every screen touched, every profile, Spanish/English/Portuguese, desktop and
   mobile widths, the audit scenarios end to end with real uploads, console and network clean, plus the automated suites.
