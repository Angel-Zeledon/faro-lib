# Supply-chain Wave D (profile modules: plant, retail, distributor) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the three profile modules **complete**: everything marked NECESSARY or NECESSARY-SV in `docs/specs/2026-12-14-business-profiles-capabilities.md` for the `plant` (PLT), `retail` (RET) and `distributor` (DIS) profiles is in the first release of its module (or of the core fix it needs); OPTIONAL items are listed in the last section and ship after. Modules stay OFF until a company enables them, write only their own tables, and no company without a module sees a changed semáforo number (golden). There are no feature gates and no plan comparison.

**Architecture:** Pure maths goes into **new** `ForecastingCore/forecasting_core/` packages that no Wave B task touches: `mrp/` (BOM levels, explosion, lot sizing, gross-to-net, RCCP, exceptions, process-industry and garment maths), `drp/` (time-phased network netting), `retail/` (newsvendor, presentation stock, delivery calendar, allocation, phantom inventory, promo build, fashion, pharmacy), `procurement_math/` (landed cost, shipments, OTB and credit, supplier scoring, ageing, deals, seasons, consignment, regulatory, FX exposure), `kpis/` (formulas of spec §7.3). Orchestration, tables, routes and sources live in `backend/modules/{plant,retail,distributor}/` (one `manifest.py` each, `ModuleManifest` from Task 45) and contribute to the status computation only through the registered `DemandSource` / `SupplySource` Protocols; the few places where core itself must change (raw materials in status, `PRODUCIR`, presentation floor, store review calendar, children demand, two extension Protocols) are separate **SVC-lane** tasks that run serially behind Wave C-int (C40–C45). Frontend screens use the responsive primitives (`Dialog`, `ResponsiveTable`, `ChartFrame`) and `translations.ts` es/en/pt.

**Tech Stack:** Python 3 / FastAPI / psycopg2 / Postgres (faro_db), numpy only inside `ForecastingCore` (pandas stays out of the new packages), Next.js 14 + TypeScript frontend.

**Spec:** `docs/specs/2026-12-14-business-profiles-capabilities.md` (§2 RET, §3 DIS, §4 PLT, §5 combining, §6 presets, §7 KPIs, §8 checklist, §9 WP-D1a/D1b/D2/D3, §12 go-live sets, §13), `docs/specs/2026-12-14-data-contract-v2.md` (E12, E16–E19, E22, E23, E25–E32), `docs/plans/2026-12-13-supply-chain-roadmap.md` (Wave D, principle 6), `docs/plans/2026-12-14-supply-chain-wave-b.md` (interfaces named below), `docs/plans/2026-12-14-responsive-wave.md` (Tasks 4, 5, 7).

**Precondition:** Wave B is merged (at least Tasks 1, 11, 12a, 13–17, 21, 24, 37, 38, 40–48, 51, 52). Wave C is planned in `docs/plans/2026-12-14-supply-chain-wave-c.md` (tasks `C01…C50`; `B<n>`/`C<nn>` below are those task numbers). Tag-to-task map used in this plan's dependency columns: time-phased position / PO `expected_date` → **C20**; ordering policy, rounding, containers → **C22**; promo and price features → **C26**; store series σ and rollup → **C27 / C43**; customers, flows and open orders → **C28 / C29**; σ_L per route → **C34**; supersession → **C35**; UoM, catch weight, MRSL → **C36**; size curves → **C37**; lots across origins and recall lookup → **C38**; the serial C-int lane → **C40–C45** (a Wave D task that says C45 waits for the whole lane). **Lane 0 tasks need none of this.**

**Task ids:** `D1-nn` plant, `D2-nn` retail, `D3-nn` distributor, `DI-nn` cross-cutting integration. Worktree/branch/DB use the id with the dot-free form: `sc-d1-03`, `sc/d1-03-<slug>`, `forecasting_d1_03`.

---

## Global Constraints (bind every task)

Adapted from Wave B's Global Constraints (same numbering where the rule is unchanged); additions are 15–19.

1. Code, comments, identifiers, test names, commit messages and docs in **English**. Every user-visible string goes through `Frontend/src/i18n/translations.ts` (keys English; **es, en and pt** values). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text. The backend returns codes and params, never Spanish; backend-only files (templates, exports, PDFs) take Spanish from a backend locale catalog keyed by code (`backend/contract/locale_es.py`; a module adds its codes in its own `locale_es.py` that the catalog discovers).
2. Read `CLAUDE.md` first. pandas/numpy/pyarrow only in `backend/dataframes/`, `backend/utils/temporal_agg.py`, `backend/workers/runner.py` (`test_no_pandas_in_backend.py`). Every parquet read/write goes through `backend/dataframes/` functions. Maths and pure rules in `ForecastingCore`. **Never touch `backend-rs/`.** No feature gates, no `require_feature`, no plan comparison; `backend/entitlements/plans.py` numbers unchanged. Optional modules stay OFF by default, write only their own tables, add no column to core tables; **core never imports a module** (`test_core_never_imports_modules.py` keeps passing).
3. Worktree per task, from the integration branch: `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-d<id> -b sc/d<id>-<slug> feat/supply-chain-qw` (`<id>` as in "Task ids" above). Never edit the main checkout nor another task's worktree.
4. Own database per task (backend tasks only): `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_d<id>"` (ignore "already exists"). An empty DB self-bootstraps through `run_all()`. Lane 0 tasks need no database.
5. Commands (Git Bash). `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-d<id>`, `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Verify once: `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -c "import forecasting_core;print(forecasting_core.__file__)"` prints a path inside `$WT`.
   - **BT** (backend tests, from `$WT/backend`): `SECRET_KEY=wave-d-test-secret-key-0123456789abcdef FRONTEND_URL=http://localhost:5000 DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_d<id> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <paths> -q`
   - **ET** (engine, from `$WT/ForecastingCore`): `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest tests/<named files> -q`. **Owner directive: implementers run focused tests only** (the named files of the task plus the GOLD/module suites a task names). Full suites run once per wave, by the controller (DI-06).
   - **GOLD**: `BT tests/golden -q`. Mandatory for every task that touches `backend/inventory/`, `backend/planning/`, `backend/profiles/`, `backend/modules/` (the loader/registry, not a module's own files), `ForecastingCore/forecasting_core/policy/`, `backend/forecast_store/` or `backend/workers/runner.py`. A module's own files are covered by that module's tests and by `test_module_off_changes_nothing` (D1-14, D2-14, D3-10).
   - **TSC**: from `C:/Users/Jahir/Documents/forecasting/Frontend`: `npx tsc --noEmit -p $WT/Frontend/tsconfig.json` (or junction `$WT/Frontend/node_modules` → main checkout's; never `npm install`).
   - **RESP**: the responsive browser check of the responsive wave (Task 1 suite) for the screens a UI task adds, at 360, 768 and 1440 px.
6. Do not start dev servers (8010/8011/5000 are shared; the jobs table IS the queue).
7. TDD: failing test first for every behaviour change. Tests assert state with direct DB queries; every new mutating route has a permission pair (viewer 403 + state unchanged, analyst success; admin-only routes: viewer 403 + analyst 403 + admin success); no either/or asserts; quota/rate tests set `settings.testing_mode = False` themselves; fixtures `test_tenant`, `auth_headers`, `analyst_headers`, `viewer_headers`. Pure-maths tests assert the **hand-derived numbers written in the task** (tolerance `1e-6` unless stated).
8. **Golden rule.** A golden diff is allowed only for the rows/fields a task's **Golden** line names. Added keys go into `backend/tests/golden/ALLOWED_NEW_FIELDS.json` in the same commit. Golden files are rewritten only with `python -m tests.golden.capture --write`; the diff summary goes in the commit body under a `Golden:` line. Any `date.today()`/`datetime.now()`/`CURRENT_DATE`/`NOW()` a task adds on the status path goes through `backend/planning/clock.py`. **Wave D rule:** a tenant with every module OFF and no profile declared must produce a golden identical to Wave C-int's, row by row; tasks that change a number for a module-ON or profile-declared tenant say so in their Golden line and add a new fixture (F-plant, F-retail, F-dist, F-combined) instead of editing existing ones.
9. Provenance: every value a task introduces carries its source in `user | file | sync | supplier_rule | learned | derived | preset | default`; `ASSUMED_SOURCES = {preset, default}`; "Ver por qué" shows it. A planned order, a suggestion or a KPI says which inputs were assumed.
10. **Migrations.** `backend/db/migrations.py` is **not edited** by any Wave D task: a module's tables are its `MIGRATIONS` list, registered by its `manifest.py` (Task 45); tables the status path reads go into the manifest's `status_input_tables`. Core DDL (only DI-02) goes into a new core migration module registered the way Task 1 registered the others (`backend/planning/migrations.py`, appended). Every DDL idempotent (`IF NOT EXISTS`), table names prefixed `plant_` / `retail_` / `dist_`, `tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE` on every table, no silent `NOT NULL DEFAULT` that looks like data. **Cache invalidation:** every module state change that affects status calls `status_snapshot.bump(tenant_id, reason)` in the same transaction (or lists its table in `status_input_tables`); every task that adds a reader appends it to `test_the_tables_the_computation_reads_are_all_watched` and adds a test "change X → `ensure_fresh` recomputes".
11. **Shared registries** (`backend/main.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts`, `backend/service_config/registry.py`): additive edits only. Module routers are mounted by their manifest (Task 45) — `main.py` is not edited. New router tags are classified in `EXPOSED_TAGS`/`INTERNAL_TAGS`; a non-DELETE write with no inverse goes into `DESTRUCTIVE_WRITES`. Regenerate `Frontend/src/data/public-api.json` and `mcp-tools.json` in the task; the controller regenerates after each merge instead of hand-merging generated files. Never add re-exports to package `__init__.py` files (new packages get a docstring-only `__init__.py`).
12. Back-compat: every v1 endpoint keeps its response shape (new keys only); the trial path gains no question; sessions stay permanent.
13. Commits: conventional (`feat(plant): …`, `feat(mrp): …`, `test(retail): …`), small, each ending with:
    ```
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push, no merge (the controller merges).
14. **Data backfills never run at boot.** Wave D modules start empty; no task backfills. A module's derived data (planned orders, MRP runs, phantom candidates) is computed by an explicit user action or the worker's daily loop, never at import or at boot.
15. **Lane 0 rule.** A Lane 0 task creates **new files only** (a new package folder under `ForecastingCore/forecasting_core/`, its test file under `ForecastingCore/tests/`, or a module-local DDL file under `backend/modules/<key>/`), imports nothing from `backend/`, imports from `forecasting_core` only the files named in its task, and touches **no existing file** (the "Existing files touched" line of every Lane 0 task says `none`). It needs no Wave B or Wave C task and may run today in parallel with everything else. It never edits `forecasting_core/policy/` (Task 33 moves files there) nor `forecasting_core/procurement/` (existing quote-comparison package; the new package is `procurement_math/`).
16. **Module rules.** A module reads core only through core service functions and the Protocols; it never runs SQL against a core table and never adds a column to one. It may **call a core public writer** (`lot_service`, `stock_count_service`, `transfer_service`, `po_approval_service`) only on an explicit user action and the call is audited with the module key. A module screen answers 409 `module_not_enabled` while the module is off (`module_user`, as `quality`). Every route: reads need a signed-in user; writes need analyst or above; settings and enabling need admin.
17. **Responsive UI.** Every screen works at phone < 700, tablet 700–1279, desktop ≥ 1280 using the primitives of the responsive wave: `ResponsiveTable` (column `priority`, phone `card` roles) for every table, `Dialog` for every modal (`phone: 'sheet'` for quick edits, `'fullscreen'` for forms with > 6 fields), `ChartFrame` (with "Ver tabla" fallback) for every chart. No new local `narrow ? … : …` fork. Touch targets ≥ 44 px; floor and store flows usable one-handed at 360 px.
18. **Vocabulary.** UI labels come from `term(concept, profiles)` (Task 51) where the concept exists in spec §7.1, otherwise from `modules.<key>.*` keys. Nothing is hidden by profile: menu order only.
19. **Assumptions are labelled.** The † values of spec §6 enter code as `PresetValue(..., unverified=True)` data (Task 48); no Wave D task hard-codes one.

## Review Focus

1. **Counted once** when all three profiles run together (spec §5.5): a store's sell-out is demand once at the store, a CEDIS's children requirement is not added to a forecast of the same flows, the plant never forecasts what the CEDIS requires of it. Test in DI-03 (`test_combined_example_counts_each_flow_once`).
2. **Raw materials without sales** are never stock 0: an RM with stock 500 and no sales row appears in status, an RM that was never reported is `SIN_DATOS`. Test in D1-11.
3. **Frozen zone**: a re-run of MRP never moves a firmed order inside the frozen fence and never silently changes one in the slushy fence. Tests in D1-03 (maths) and D1-16 (persisted).
4. **A module switched OFF mid-flight** (plant with open planned orders): status returns to Wave C-int numbers, data stays, switching ON again restores. Tests `test_module_off_changes_nothing` and `test_toggle_off_on_keeps_data` in D1-14 / D2-14 / D3-10.
5. **Currency in landed cost**: USD supplier, MXN tenant — landed cost converted at the FX of the PO date; the receipt's FX shows as variance; a missing rate yields a `≥` lower bound, never a drop. Tests D3-01 and D3-11.

## Rulings on spec conflicts (binding; cited as RD<n>)

- **RD1** *Folders.* The spec puts MRP/newsvendor/allocation/OTB maths in `FC/policy/{mrp,newsvendor,allocation_push,otb}.py` and `FC/procurement/`. Wave B Task 33 moves files in `forecasting_core/policy/`, and `procurement/` already holds quote comparison. Wave D uses the new packages `mrp/`, `drp/`, `retail/`, `procurement_math/`, `kpis/` (mapping: `policy/mrp.py` → `mrp/netting.py`, `policy/newsvendor.py` → `retail/newsvendor.py`, `policy/allocation_push.py` → `retail/allocation.py`, `policy/otb.py` → `procurement_math/otb.py`). The tests named in the spec move with them.
- **RD2** *Wagner-Whitin.* Roadmap D1 lists "bounded Wagner-Whitin"; spec PLT-31 classes it O. The maths costs O(n·span) and is one dispatch line, so it ships in the first release (D1-02, D1-15) with a default span bound of 8 periods; PLT-31 stays in the OPTIONAL section only for what remains (cost-based selection of the rule per item).
- **RD3** *Production orders.* Spec PLT-06 says "CORE (action) + MOD plant (orders)"; Wave B R15 made `production_orders` a core table holding **ERP-loaded** open orders. Orders **created by StockAI** (planned → firm → released) live in the module table `plant_planned_orders` (a module cannot write a core table). The module's `SupplySource` unions both; release exports CSV/ERP and, when the ERP later returns the order, Task 21's loader creates the core row and the module marks its own row `confirmed_by_erp` (no double count: the source drops a planned order whose `order_ref` exists in `production_orders`).
- **RD4** *Module writes into core.* Spec lines such as PLT-12 (lot on completed order), RET-11 (count task), RET-08/DIS-16 (transfer proposal) and RET-18 (controlled-item approver) ask a module to create core rows. Ruled by Global Constraint 16: through the core public writer, on an explicit user action, audited; never SQL.
- **RD5** *Children (DRP) demand.* Spec §5.3 makes `children` a core source, RET-07 says "MOD retail", DIS-21 says core. Ruled: core (DI-01), because a distributor with branches and no retail module needs it; the retail module supplies the **trace screen** (D2-15) and the store-side inputs (assortment, presentation).
- **RD6** *Presentation, fresh and promo logic live in status.* RET-05/13/10/21/23 are "MOD retail (params via CORE-02)" but change the recommended quantity, which only the status pass computes. The maths is pure Lane 0 code (`retail/`); its consumption is three SVC-lane tasks (D2-11, D2-12, D2-13) that read **ParamResolver** parameters (`display_min_qty`, `max_qty`, `backroom_max_qty`, `order_frequency`, …) which Wave B already stores in core columns (E08, Task 11/14/37). The module owns what a store *has* (assortment E22, DRP trace, allocation, phantom, OTB, markdown); core owns the order-up-to arithmetic. No promo/presentation number changes for a tenant that sets none of those parameters.
- **RD7** *Extension Protocols needed by acceptance criteria.* DIS-08 ("exclusive stock not available to others") and DIS-03 ("landed cost used in scoring and valuation") cannot be met with `DemandSource`/`SupplySource` alone. DI-02 adds two Protocols to `backend/planning/protocols.py`: `AllocationRuleSource` (item/customer eligibility) and `UnitCostSource` (landed unit cost for purchase valuation and alternate comparison). Core consumers are limited to: customer allocation, purchase-plan/PO valuation and alternate-supplier ranking. Stock valuation of dead capital stays FOB×FX (OPTIONAL later).
- **RD8** *Landed-cost insurance.* The user formula is landed = FOB + freight + insurance + duty%·CIF + broker with insurance quoted as "% of CIF". CIF includes insurance, so the closed form is used: `insurance = r·(FOB + freight) / (1 − r)`, `CIF = FOB + freight + insurance`. (At r = 0.3 % it differs from `r·(FOB+freight)` by 0.0009 × that amount; fixtures below use the closed form.)
- **RD9** *Critical fractile.* `CR = cu / (cu + co)` with `cu` = margin lost per missed unit and `co` = cost of an unsold unit net of salvage plus waste handling. Spec RET-13's "margin 30 %, waste 70 %" ⇒ CR = 0.30: the order quantity is the **0.30-quantile** of demand over the covered days (below the median, because waste costs more than a lost sale), not the 0.30-complement.
- **RD10** *Garments "cut lot of 4 markers".* A marker is one size-ratio layout (1:2:2:1 = 6 garments per layer). "600 units ⇒ 4 cut lots" is read as 100 layers spread in lots of at most `max_layers = 25` ⇒ 4 cut lots. Units are rounded **up** to whole layers.
- **RD11** *Pacing co-product.* When the recipe does not declare a pacing output, the pacing product is the one that needs the **largest run** (so no co-product is short); a declared pacing product wins and any shortfall of the others is reported, never hidden. A by-product never paces a run.
- **RD12** *No WP for RET-12 and the PLT/RET/DIS rows that point to core.* Spec §9 assigns RET-12 (shrink reasons, core) to no work package; it is **D2-18** here. Rows whose logic is core Wave C/B (RET-01/02/06/09/14/19/20/22/27, PLT-19, DIS-05/06/07/09/10/11/12/14/15/18/23/26, CORE-xx) are owned by those waves; Wave D adds an acceptance test for each in **DI-03** so the profile is verified end to end (coverage matrix, last section).
- **RD13** *Retail markdown vs pricing module.* RET-17 suggests reading `modules/pricing/clearance.py` "via a core Protocol". Ruled: no cross-module read; retail owns a small markdown ladder (`retail/fashion.py::markdown_step`) that respects the minimum margin. The pricing module stays an independent module.
- **RD14** *Distributor valuation.* Landed cost feeds scoring, PO valuation (via `UnitCostSource`) and the module's own OTB and import views; stock valuation in dead-capital screens stays FOB×FX (RD7).
- **RD15** *MRP buckets.* Weekly buckets by default; a daily option for the first 28 days (`bucket_days ∈ {1, 7}`, one setting per plant). Fences are stored in days and converted: `periods = ceil(days / bucket_days)`.
- **RD16** *Preset values.* †-marked presets (frozen 7 d, slushy 28 d, production LT 3 d, store lane 2 d, substitution transfer 50 %, …) are consumed from Task 48 data; where Task 48 does not yet carry a value that a Wave D task needs, that task adds it to the module settings table with source `default` and the readiness screen lists it as "supuesto".

- **RD17** *Overlap with the Wave C plan.* The Wave C plan (written after the first draft of this one) already owns: container/pallet/top-up maths (C04, `business/container_plan.py`), alternate-source ranking and share split (C02), supplier OTIF/σ_L (B6, C12, C34), customer fill/OTIF (C09), supersession (C13), catch weight and purchase units (C14), size-curve learning and split (C15), MRSL (C16) and recall lookup (C38). Wave D **consumes** them and does not re-implement them: D2-07 keeps only `broken_size` and `markdown_step`; D2-02 has no `is_order_day` (C03 `next_order_date`); D3-02 only milestones and order-by date; D3-04 only split compliance and tier allocation; D3-05 no supersession; D3-07 no catch weight or recall; D3-12 calls C04/C23; D3-13 feeds landed cost into C02 through `UnitCostSource`.
- **RD18** *Shared KPI formulas.* `kpis/common.py` (D1-09) takes **counts and sums**; the services that own order lines compute those counts with Wave C09 (`line_fill_rate`, `otif`), so the two never disagree.
- **RD19** *Shared OTB table.* E29 `otb_plan` lists two modules; a table owned by either would be read across modules. It is a passive core table (DI-07); the maths stays in `procurement_math/otb.py` (D3-03) and each module owns its own warnings (D2-19, D3-14).

---

## Execution map

**Lanes** — tasks in one lane never run concurrently; merge in the order listed.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| L0 | new files only (no conflicts) | D1-01 … D1-10, D2-01 … D2-10, D3-01 … D3-09 — any order, in parallel (intra-lane notes in the table) |
| SVC | `backend/inventory/service.py` and what a SVC task names | D1-11 → D1-12 → D1-13 → D2-11 → D2-12 → D2-13 → D2-18 → DI-01 → DI-02 → DI-07 |
| PLANT | `backend/modules/plant/*` (+ `Frontend/src/components/modules/plant/`, `app/plan-de-produccion/`) | D1-14 → D1-15 → D1-16 → D1-17 → D1-18 → D1-19 → D1-20 → D1-21 → D1-22 → D1-23 → D1-24 → D1-25 → D1-26 |
| RETAIL | `backend/modules/retail/*` (+ `components/modules/retail/`, `app/tiendas/`) | D2-14 → D2-15 → D2-16 → D2-17 → D2-19 → D2-20 → D2-21 → D2-22 → D2-23 → D2-24 |
| DIST | `backend/modules/distributor/*` (+ `components/modules/distributor/`, `app/distribuidor/`) | D3-10 → D3-11 → D3-12 → D3-13 → D3-14 → D3-15 → D3-16 → D3-17 → D3-18 → D3-19 → D3-20 → D3-21 → D3-22 |
| REG | shared registries (additive only) | every module task that adds a router, keys or API types; the controller regenerates generated files |

PLANT, RETAIL and DIST run in parallel with each other and with the SVC lane (they touch disjoint folders); a module task that needs a SVC task lists it in its dependencies.

**Dependencies** (a task is ready when these are merged and its lane is free). "B" = Wave B task numbers; "C" = Wave C tags (see Precondition); "D" = tasks of this plan; "resp" = responsive-wave task numbers (Dialog 4, ResponsiveTable 5, ChartFrame 7 merged).

| Task | Title | Eff | B | C | D (intra) |
|---|---|---|---|---|---|
| **D1-01** | L0 mrp/bom: low-level codes, cycles, versions, multi-level explosion | M | — | — | — |
| **D1-02** | L0 mrp/lot_sizing: min/multiple/fixed, POQ, bounded WW | S | — | — | — |
| **D1-03** | L0 mrp/netting: gross-to-net, fences, pegging, multi-level run | L | — | — | — |
| **D1-04** | L0 mrp/rccp: capacity by calendar, load, overload, pull-forward | M | — | — | — |
| **D1-05** | L0 mrp/exceptions | S | — | — | — |
| **D1-06** | L0 mrp co/by-products, potency, garment cut plan | M | — | — | — |
| **D1-07** | L0 mrp packaging: returnable, artwork run-out, subcontract dates | S | — | — | — |
| **D1-08** | L0 mrp shelf life + campaign families | M | — | — | — |
| **D1-09** | L0 kpis/common + kpis/plant | S | — | — | — |
| **D1-10** | L0 plant module DDL (tables, no manifest) | S | — | — | — |
| D1-11 | Core: raw materials and `product_type` in status | M | 12a, 40, 43, 46 | C45 | — |
| D1-12 | Core: dependent DemandSource (BOM multi-level, kits) | M | 24, 45, 46 | C45 | D1-01, D1-11 |
| D1-13 | Core: `PRODUCIR`, make supply, RM safety stock and requisitions | M | 21, 37, 41 | C20, C22, C45 | D1-02, D1-11, D1-12 |
| D1-14 | Module `plant`: manifest, settings, appliers E18/E19/E26/E27/E31 | M | 13, 24, 45, 47 | — | D1-10 |
| D1-15 | MRP run service, planned orders, pegging, exceptions | L | 15, 16, 21, 24, 46 | C20 | D1-01, D1-02, D1-03, D1-05, D1-12, D1-14 |
| D1-16 | Plant sources, WIP, fences, firm/release/export | M | 45, 46 | C20 | D1-03, D1-14, D1-15 |
| D1-17 | RCCP service and S&OP by family | M | 14, 15, 42 | — | D1-04, D1-14, D1-15 |
| D1-18 | Co/by-products, potency, campaigns, garments in MRP | M | 24 | C36, C38 | D1-06, D1-08, D1-15 |
| D1-19 | RM expiry, FG window, artwork run-out, returnables | M | 11 | C36, C38 | D1-07, D1-08, D1-15 |
| D1-20 | Subcontracting and toll manufacturing | M | 15, 23, 44 | C28, C29, C36, C38 | D1-07, D1-14, D1-15 |
| D1-21 | Production reporting, produced lots, yield capture | M | 21 | C36, C38 | D1-14 |
| D1-22 | Plant KPIs, exceptions API, readiness items | S | 30, 51 | C28, C29 | D1-09, D1-15 … D1-21 |
| D1-23 | UI: `/plan-de-produccion` (MPS, planned orders, exceptions) | M | 51 | — | D1-15, D1-16, D1-22, resp 4/5 |
| D1-24 | UI: capacity (RCCP) and S&OP | M | — | — | D1-17, resp 4/5/7 |
| D1-25 | UI: materials (MRP), expiry, packaging | M | — | — | D1-18, D1-19, D1-23 |
| D1-26 | UI: floor reporting (phone), subcontract, settings, lines, families | M | — | — | D1-20, D1-21, D1-23 |
| **D2-01** | L0 retail/newsvendor | S | — | — | — |
| **D2-02** | L0 retail presentation, delivery calendar, new store | M | — | — | — |
| **D2-03** | L0 drp/netting | M | — | — | D1-03 (imports `mrp.netting.net_item`) |
| **D2-04** | L0 retail/allocation | S | — | — | — |
| **D2-05** | L0 retail/phantom | S | — | — | — |
| **D2-06** | L0 retail/promo_orders | S | — | — | — |
| **D2-07** | L0 retail/fashion: broken sizes, markdown ladder | S | — | — | — |
| **D2-08** | L0 retail rebalance and pharmacy | S | — | — | — |
| **D2-09** | L0 kpis/retail | S | — | — | D1-09 (imports `kpis.common`) |
| **D2-10** | L0 retail module DDL | S | — | — | — |
| D2-11 | Core: presentation floor, order-up-to cap, promo display | M | 37, 43 | C22, C45 | D2-02 |
| D2-12 | Core: fresh daily ordering and store review calendar | M | 16, 42, 43 | C22, C26, C27, C45 | D2-01, D2-02, D2-11 |
| D2-13 | Core: promo build/dip and new-store forecast in status | M | 41, 43 | C26, C27, C45 | D2-02, D2-06, D2-12 |
| D2-14 | Module `retail`: manifest, settings, E22 → E08 routing, ranging | M | 14, 45, 47 | — | D2-10, DI-02 |
| D2-15 | DRP trace, DSD check, store needs | M | 16, 41, 46 | C20 | D2-03, D2-14, DI-01 |
| D2-16 | Push allocation, launch allocation, lateral rebalancing | M | 16 | C20 | D2-04, D2-08, D2-14 |
| D2-17 | Phantom-inventory detector and count tasks | S | 17 | C27 | D2-05, D2-14, DI-02 |
| D2-18 | Core: shrink reasons and learned shrink flow | S | 40 | C45 | — |
| D2-19 | OTB and season buy, markdown service | M | 14 | C26 | D2-07, D3-03, D2-14, DI-07 |
| D2-20 | Size-curve alerts and pharmacy rules | M | 14 | C37, C38 | D2-07, D2-08, D2-14 |
| D2-21 | Store KPIs service, roll-cage fill, store summary API | S | 30, 51 | C22 | D2-09, D2-14 |
| D2-22 | UI: `/tiendas` store order review (phone first) | M | 51, 52 | — | D2-14, D2-21, resp 4/5 |
| D2-23 | UI: CEDIS, DRP trace, allocation, promos, phantom | M | — | — | D2-15, D2-16, D2-17, D2-22 |
| D2-24 | UI: assortment, OTB, markdown, fashion, pharmacy, KPIs | M | — | — | D2-19, D2-20, D2-21, D2-22, resp 7 |
| **D3-01** | L0 procurement_math/landed_cost | M | — | — | — |
| **D3-02** | L0 procurement_math/shipments (import milestones, order-by date) | S | — | — | — |
| **D3-03** | L0 procurement_math/otb + credit | S | — | — | — |
| **D3-04** | L0 procurement_math/supplier_scoring (split compliance, tier allocation) | S | — | — | — |
| **D3-05** | L0 procurement_math/ageing | S | — | — | — |
| **D3-06** | L0 procurement_math/deals | S | — | — | — |
| **D3-07** | L0 seasons, consignment, regulatory | M | — | — | — |
| **D3-08** | L0 fx_exposure + kpis/distribution | S | — | — | D1-09 (imports `kpis.common`) |
| **D3-09** | L0 distributor module DDL | S | — | — | — |
| D3-10 | Module `distributor`: manifest, settings, appliers E23/E25/E28–E30/E32 | M | 13, 45, 47 | — | D3-09 |
| D3-11 | Landed-cost service, `UnitCostSource`, FX at date | M | 21, 64 | — | D3-01, D3-10, DI-02 |
| D3-12 | Import plan: shipments, containers (C04/C23), milestones, SupplySource | L | 21, 22, 46 | C20, C21, C23 | D3-02, D3-10, D3-11 |
| D3-13 | Landed-cost feed to supplier ranking, split compliance, deals, rebates | M | 14, 37 | C21, C28, C34 | D3-04, D3-06, D3-11, DI-02 |
| D3-14 | OTB per category×month, supplier credit, PO check | M | 14, 21 | — | D3-03, D3-10, DI-07 |
| D3-15 | Ageing, RTV, transfer-before-liquidate, customer returns | M | 14 | C28, C35 | D3-05, D3-10 |
| D3-16 | Seasons, customer items, customer credit, tier allocation | M | 13 | C28, C29 | D3-04, D3-07, D3-10, DI-02 |
| D3-17 | Regulatory checks, recall action, cold chain, MRSL view | S | 17 | C36, C38 | D3-07, D3-10 |
| D3-18 | Consignment-out at customer sites | M | 15, 44 | C28, C29 | D3-07, D3-10 |
| D3-19 | FX exposure and distributor KPIs service | S | 30, 51 | C28, C29, C34 | D3-08, D3-10, D3-12 |
| D3-20 | UI: `/distribuidor` imports and landed cost | M | 51 | — | D3-11, D3-12, resp 4/5/7 |
| D3-21 | UI: purchasing (alternates, OTB, credit, deals), ageing | M | — | — | D3-13, D3-14, D3-15, D3-20 |
| D3-22 | UI: seasons, customers, consignment, regulatory, KPIs | M | — | — | D3-16, D3-17, D3-18, D3-19, D3-20 |
| DI-01 | Core: `children` (DRP) DemandSource (RET-07, DIS-21) | M | 15, 16, 41, 46 | C20, C45 | D2-03 |
| DI-02 | Core: `AllocationRuleSource`, `UnitCostSource` Protocols and manifest hooks (`daily_jobs`) | S | 45, 46 | C45 | DI-01 |
| DI-03 | Cross-profile acceptance: combined example, flows, rows owned by Wave C | M | 48 | C45 | D1-16, D2-15, D3-12, DI-01, DI-02 |
| DI-04 | Readiness checklist, role templates, module enable preview | S | 30, 51, 52 | — | D1-22, D2-21, D3-19 |
| DI-05 | Vocabulary and menu emphasis for the three modules | S | 51 | — | D1-23, D2-22, D3-20 |
| DI-06 | Wave D close: suites, browser walks, docs | S | 66 | C46 | all |
| DI-07 | Core: shared `otb_plan` table and E29 applier | S | 13, 47 | — | D3-03 |

**Critical path (backend):** D1-01 → D1-03 (L0) ‖ [C40–C45] → D1-11 → D1-12 → D1-13 → D1-15 → D1-16 → D1-17 … → D1-22 → DI-03 → DI-06. Everything marked L0 is off the critical path and can finish before Wave C does; when C-int lands, the modules assemble from tested parts (spec §9: "retail and distributor can start their non-`svc` parts as soon as B3 lands" — here even earlier).

---

## Lane 0 summary (can start now; no Wave B/C dependency; new files only)

| Task | New files | Existing files touched |
|---|---|---|
| D1-01 | `forecasting_core/mrp/{__init__,bom}.py`, `tests/test_mrp_bom.py` | none |
| D1-02 | `mrp/lot_sizing.py`, `tests/test_mrp_lot_sizing.py` | none |
| D1-03 | `mrp/netting.py`, `tests/test_mrp_netting.py` | none |
| D1-04 | `mrp/rccp.py`, `tests/test_mrp_rccp.py` | none |
| D1-05 | `mrp/exceptions.py`, `tests/test_mrp_exceptions.py` | none |
| D1-06 | `mrp/coproducts.py`, `mrp/garments.py`, `tests/test_mrp_process.py` | none |
| D1-07 | `mrp/packaging.py`, `mrp/subcontract.py`, `tests/test_mrp_packaging.py` | none |
| D1-08 | `mrp/shelf.py`, `mrp/campaigns.py`, `tests/test_mrp_shelf_campaigns.py` | none |
| D1-09 | `kpis/{__init__,common,plant}.py`, `tests/test_kpis_plant.py` | none |
| D1-10 | `backend/modules/plant/{__init__,migrations}.py`, `backend/tests/test_plant_ddl.py` | none (no manifest: the loader skips a folder without one) |
| D2-01 … D2-08 | `forecasting_core/retail/*.py`, `forecasting_core/drp/*.py`, one test file each | none |
| D2-09 | `kpis/retail.py`, `tests/test_kpis_retail.py` | none |
| D2-10 | `backend/modules/retail/{__init__,migrations}.py`, `backend/tests/test_retail_ddl.py` | none |
| D3-01 … D3-07 | `forecasting_core/procurement_math/*.py`, one test file each | none |
| D3-08 | `procurement_math/fx_exposure.py`, `kpis/distribution.py`, `tests/test_fx_kpis_distribution.py` | none |
| D3-09 | `backend/modules/distributor/{__init__,migrations}.py`, `backend/tests/test_distributor_ddl.py` | none |

The three DDL tasks (D1-10, D2-10, D3-09) are Lane 0 because a module folder **without** `manifest.py` is invisible to `load_manifests()` (`backend/modules/loader.py` skips it), so adding `migrations.py` changes no module list, no migration order and no test of Task 45. Their tests execute the DDL list against a scratch schema through a local helper in the test file (not through `run_all()`), twice, to prove idempotence. The manifests that register them are D1-14, D2-14, D3-10.

---

# PART D1 — `plant` (production plant: PLT)

Spec WP-D1a (core fixes: PLT-01, PLT-06 action, PLT-09, DIS-20 kits) and WP-D1b (module). Tasks D1-01 … D1-10 are **Lane 0**.

## Task D1-01: LANE 0 — `mrp/bom.py` low-level codes, versions and multi-level explosion

**Lane:** L0 · **Effort:** M · **Covers:** PLT-02 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Goal:** the pure BOM engine: low-level codes, cycle detection naming the loop, version/validity/location selection, alternates, phantoms, and explosion with scrap, yield and batch base. No database.

**Files:** Create `ForecastingCore/forecasting_core/mrp/__init__.py` (docstring only), `mrp/bom.py`; Test `ForecastingCore/tests/test_mrp_bom.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True)
class BomLine:
    parent: str; child: str; qty_per: float
    parent_batch_qty: float = 1.0; scrap_pct: float = 0.0; yield_pct: float = 100.0
    version: str = "1"; valid_from: date | None = None; valid_to: date | None = None
    location: str | None = None; is_phantom: bool = False
    line_type: str = "component"          # component | co_product | by_product | kit
    output_share: float | None = None; alt_group: str | None = None; alt_priority: int = 0
    potency_adjusted: bool = False; attr_size: str | None = None
@dataclass(frozen=True)
class Requirement: item: str; qty: float; level: int; path: tuple[str, ...]; via_phantom: bool
class BomCycleError(ValueError): chain: list[str]
def unit_factor(line: BomLine) -> float            # child units per ONE parent unit
def find_bom_cycles(lines: Sequence[BomLine]) -> list[list[str]]
def low_level_codes(lines: Sequence[BomLine]) -> dict[str, int]
def active_lines(lines, *, on: date, location: str | None = None) -> list[BomLine]
def explode(lines, demand: Mapping[str, float], *, on: date, location: str | None = None,
            alt_choice: Mapping[tuple[str, str], str] | None = None) -> list[Requirement]
```

**Behaviour (formulas).** `unit_factor = qty_per / parent_batch_qty / (yield_pct/100) / (1 − scrap_pct/100)`: scrap divides (a 2 % scrap needs `net / 0.98`), yield is the parent's yield (80 % yield needs `1/0.8` of input). Only `component` and `kit` lines are consumption; `co_product`/`by_product` lines are ignored by `explode` (D1-06 handles outputs). `low_level_codes`: item with no parent = 0, otherwise `max(level(parent)) + 1`; raises `BomCycleError` with the chain (`["A","B","C","A"]`, smallest item first). `active_lines`: a line is active on `on` when `valid_from <= on <= valid_to` (open ends allowed) and its `location` is None or equals the query's; per `(parent, child, location)` several active versions ⇒ the highest version by natural order (`"10" > "9"`) wins. Alternates: lines of one parent sharing an `alt_group` are alternatives; the lowest `alt_priority` is used unless `alt_choice[(parent, group)]` names a child. A phantom parent is not a planning item: it is absent from the result, its children carry `via_phantom=True` and the phantom's factor multiplies through. `explode` returns one aggregated `Requirement` per item (path of the first route), roots included at level 0, sorted by `(level, item)`.

- [ ] **1. Failing tests** (`test_mrp_bom.py`):
  - `test_sugar_syrup_drink`: `DRINK→SYRUP qty_per 0.5`; `SYRUP→SUGAR qty_per 60, parent_batch_qty 100, scrap_pct 2`; `explode({"DRINK":1000})` ⇒ SYRUP 500.0 (level 1), SUGAR **306.122449** (`60×5/0.98`, level 2).
  - `test_unit_factor_yield_and_scrap`: `qty_per 2, yield_pct 80, scrap_pct 10` ⇒ **2.777778**; `qty_per 2, parent_batch_qty 4` ⇒ 0.5.
  - `test_low_level_codes_diamond`: `FG→SEMI`, `SEMI→RM`, `FG→RM` ⇒ FG 0, SEMI 1, RM 2.
  - `test_cycle_names_the_loop`: `A→B`, `B→C`, `C→A` ⇒ `find_bom_cycles == [["A","B","C","A"]]`; `low_level_codes` raises with `chain == ["A","B","C","A"]`; a self-loop `X→X` is the cycle `["X","X"]`.
  - `test_version_switches_on_date`: v1 (`child X`, `valid_to 2027-01-31`), v2 (`child Y`, `valid_from 2027-02-01`): `explode(on=2027-01-31)` uses X, `on=2027-02-01` uses Y; overlapping v9/v10 ⇒ v10.
  - `test_location_scoped_lines`: a line with `location="P2"` is ignored at `P1`.
  - `test_phantom_passes_through`: `P→PH qty 1 (phantom)`, `PH→C qty 3` ⇒ `explode({"P":10})` gives C 30 with `via_phantom=True` and no PH row.
  - `test_alternates_default_and_override`: `M→A (group G, prio 1)`, `M→B (group G, prio 2)` ⇒ A; `alt_choice={("M","G"):"B"}` ⇒ B.
  - `test_co_and_by_product_lines_are_not_consumption`.
- [ ] **2. Run** `ET tests/test_mrp_bom.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): BOM engine with low-level codes, versions, alternates and multi-level explosion`.

## Task D1-02: LANE 0 — `mrp/lot_sizing.py` min/multiple/fixed, POQ, bounded Wagner-Whitin

**Lane:** L0 · **Effort:** S · **Covers:** PLT-07, PLT-31 (maths, RD2) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/lot_sizing.py`; Test `ForecastingCore/tests/test_mrp_lot_sizing.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True)
class LotResult: qty: float; batches: int; surplus: float
def round_to_rules(qty, *, minimum=0.0, multiple=0.0, fixed=0.0, maximum=None) -> LotResult
def lot_for_lot(net: Sequence[float]) -> list[float]
def poq(net: Sequence[float], periods: int) -> list[float]
@dataclass(frozen=True)
class WWResult: orders: list[float]; cost: float
def wagner_whitin(net, *, setup_cost: float, holding_cost: float, max_span: int | None = None) -> WWResult
def size_lots(net, *, rule: str = "lfl", minimum=0.0, multiple=0.0, fixed=0.0, poq_periods=1,
              setup_cost=0.0, holding_cost=0.0, max_span: int | None = 8) -> list[float]
```

**Behaviour.** `round_to_rules`: `qty ≤ 0 → 0`. With `fixed` (a vessel/tank): `batches = ceil(qty/fixed)`, `qty = batches×fixed`. Otherwise `qty = max(qty, minimum)` then, if `multiple`, `qty = ceil(qty/multiple)×multiple`; `maximum` splits into `ceil(qty/maximum)` batches (qty unchanged). `surplus = result − requested`. `poq(net, n)`: scan left to right; at the first period with `net > 0` place one order = Σ net over that period and the next `n−1` periods, then continue after the window. `wagner_whitin`: dynamic programme over `cost(i..j) = setup + holding × Σ_{k=i..j} net_k × (k − i)`; `max_span` bounds `j − i + 1`; ties choose the **longest lot** (earliest start). `size_lots` dispatches `lfl | poq | fixed | ww` on the **net requirement vector** and then applies `round_to_rules` to every order.

- [ ] **1. Failing tests:**
  - `test_fixed_vessel`: need 1,240, `fixed 500` ⇒ qty 1,500, batches 3, surplus 260.
  - `test_min_and_multiple`: `minimum 100, multiple 50`: need 37 ⇒ 100; need 120 ⇒ 150; need 0 ⇒ 0. `minimum 120, multiple 50`: need 37 ⇒ 150.
  - `test_poq_two_and_three_periods`: net `[0,40,0,30,50,0,20]`: `poq(2) = [0,40,0,80,0,0,20]`; `poq(3) = [0,70,0,0,70,0,0]`.
  - `test_ww_unbounded`: net `[10,20,10,100]`, setup 50, holding 1 ⇒ orders `[40,0,0,100]`, cost **140**; net `[10,10,10,100]` ⇒ `[30,0,0,100]`, cost 130.
  - `test_ww_span_bound`: same first net, `max_span=2` ⇒ `[10,30,0,100]`, cost **160**.
  - `test_ww_not_worse_than_poq`: on `[10,20,10,100]`, `poq(2) = [30,0,110,0]` costs 220 (2×50 + holding 20 + 100) ≥ WW 140.
  - `test_size_lots_poq_then_min`: `rule="poq", poq_periods=2, minimum=100` on `[0,40,0,30,50,0,20]` ⇒ `[0,100,0,100,0,0,100]`.
  - `test_zero_and_negative_net_ignored`.
- [ ] **2. Run** `ET tests/test_mrp_lot_sizing.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): lot sizing rules, POQ and bounded Wagner-Whitin`.

## Task D1-03: LANE 0 — `mrp/netting.py` time-phased gross-to-net, fences, pegging, multi-level run

**Lane:** L0 · **Effort:** L · **Covers:** PLT-04, PLT-05 (maths), PLT-10 (scheduled receipts as supply) · **Depends on:** nothing external (imports `mrp.bom` and `mrp.lot_sizing` from D1-01/D1-02; implement the three in one worktree or merge in order) · **Existing files touched:** none

**Goal:** the MRP maths: per-item netting with safety stock, scheduled receipts, lot rules and lead-time offsetting, pegging to the parent requirement or customer order, frozen/slushy/free fences, and the multi-level run in low-level order.

**Files:** Create `forecasting_core/mrp/netting.py`; Test `ForecastingCore/tests/test_mrp_netting.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True)
class LotRule: kind: str = "lfl"; minimum: float = 0; multiple: float = 0; fixed: float = 0
               poq_periods: int = 1; setup_cost: float = 0; holding_cost: float = 0; max_span: int | None = 8
@dataclass(frozen=True)
class IndLine: period: int; qty: float; ref: str | None = None      # forecast (ref None) or customer order
@dataclass(frozen=True)
class DepLine: period: int; qty: float; parent_item: str; parent_ref: str | None
@dataclass(frozen=True)
class ItemInput: item: str; lead_time_periods: int; on_hand: float; safety_stock: float = 0.0
                 scheduled_receipts: Mapping[int, float] = {}; independent: Sequence[IndLine] = (); lot: LotRule = LotRule()
@dataclass(frozen=True)
class Peg: parent_item: str | None; parent_ref: str | None; period: int; qty: float   # parent None = independent/stock
@dataclass
class PlannedOrder: item: str; ref: str; receipt_period: int; release_period: int; qty: float; late: bool; pegs: list[Peg]
@dataclass
class PeriodRow: period: int; gross: float; scheduled: float; planned_receipt: float; projected_on_hand: float
@dataclass
class ItemPlan: item: str; rows: list[PeriodRow]; orders: list[PlannedOrder]
def periods_from_days(days: float, bucket_days: int) -> int                      # ceil
def net_item(inp: ItemInput, dependent: Sequence[DepLine] = (), *, periods: int) -> ItemPlan
def run_mrp(items: Mapping[str, ItemInput], bom: Sequence[BomLine], *, periods: int, on: date) -> dict[str, ItemPlan]
def fence_zone(period: int, *, frozen_periods: int, slushy_periods: int) -> str   # frozen | slushy | free
@dataclass(frozen=True)
class FirmOrder: ref: str; item: str; receipt_period: int; qty: float
@dataclass
class FenceResult: kept: list; replaced: list; blocked: list; proposed_changes: list
def reconcile_with_fences(existing: Sequence[FirmOrder], proposed: Sequence[PlannedOrder], *,
                          frozen_periods: int, slushy_periods: int) -> FenceResult
```

**Behaviour.** Periods are 1-indexed (period 1 = the current bucket). Per period: `gross = Σ independent + Σ dependent`; `available = POH_{t−1} + scheduled_t − gross_t`; if `available < safety_stock` the **net requirement** is `safety_stock − available` (the projection carries on as if that net had been covered, so one shortage is not counted twice). Rules `lfl` (with `minimum`/`multiple`/`fixed`) are applied inside the period loop with `round_to_rules`, so a rounding surplus carries forward and lowers later nets (the hand table below). Rules `poq` and `ww` first build the lot-for-lot net vector of the whole horizon, size it with `size_lots`, then apply the rounding rules to each lot (a lot at period t covers the periods the rule names; any rounding surplus stays as stock). Each non-zero lot is a planned receipt in its period (`POH_t = available + planned_receipt`). Release period = `receipt_period − lead_time_periods`; a release `< 1` sets `late=True` (kept, never dropped). `run_mrp` processes items by ascending low-level code; a planned order's release creates a `DepLine` at its **release period** on each child: `qty × unit_factor`. Pegging: supply is assigned to gross requirements first-in-first-out (on hand, then scheduled receipts, then planned receipts, in period order); each `PlannedOrder.pegs` lists the parent order / customer order / forecast it ends up serving, with quantities. `periods_from_days(days, bucket_days) = ceil(days/bucket_days)`. `fence_zone`: `period ≤ frozen` ⇒ frozen; `≤ slushy` ⇒ slushy; else free. `reconcile_with_fences`: a change to a firmed order is refused inside frozen (`blocked`), recorded but not applied inside slushy (`proposed_changes`), applied beyond (`replaced`).

- [ ] **1. Failing tests:**
  - `test_single_item_lot_for_lot`: on hand 50, SS 10, LT 2, gross `[0,20,30,40,10]`, scheduled `{3:25}` ⇒ POH `[50,30,25,10,10]`, planned receipts `[0,0,0,25,10]`, releases at periods 2 and 3, none late.
  - `test_single_item_min_lot`: same with `minimum 30` ⇒ POH `[50,30,25,15,35]`, planned receipts `[0,0,0,30,30]`.
  - `test_release_in_the_past_is_late`: on hand 0, gross `[0,0,10]`, LT 4 ⇒ order qty 10, receipt 3, release −1, `late=True`.
  - `test_periods_from_days`: (7,7)→1, (28,7)→4, (10,7)→2, (7,1)→7.
  - `test_three_level_golden` — 12 weeks, `F →(2)→ S →(3)→ R` (`qty_per` 2 and 3). **F**: on hand 20, SS 0, LT 1, lot-for-lot, independent `{5:40, 8:60, 12:40}`. **S**: on hand 30, LT 1, `multiple 50`. **R**: on hand 100, LT 2, `minimum 200, multiple 100`, scheduled `{4:150}`. Expected (hand-derived):

    | item | planned receipt @ week / release week | gross by release week (dependent) | projected on hand, weeks 1–12 |
    |---|---|---|---|
    | F | 20 @5 /rel 4 · 60 @8 /rel 7 · 40 @12 /rel 11 | independent 40@5, 60@8, 40@12 | `[20,20,20,20,0,0,0,0,0,0,0,0]` |
    | S | 50 @4 /rel 3 · 100 @7 /rel 6 · 100 @11 /rel 10 | w4: 40, w7: 120, w11: 80 | `[30,30,30,40,40,40,20,20,20,20,40,40]` |
    | R | 200 @3 /rel 1 · 300 @10 /rel 8 | w3: 150, w6: 300, w10: 300 | `[100,100,150,300,300,0,0,0,0,0,0,0]` |

    No late orders. (R's week-3 order exists although 150 arrives in week 4: netting is period by period; D1-05 raises the expedite message.)
  - `test_pegging_three_level`: R's 200 @3 pegs `S-rel-w3: 50` and `S-rel-w6: 150`; R's 300 @10 pegs `S-rel-w10: 300`; S's 50 @4 pegs F's order released in week 4.
  - `test_mto_pegs_customer_order`: independent `IndLine(period 5, qty 40, ref "SO-17")` ⇒ the planned order pegs `ref "SO-17"`.
  - `test_fence_zones`: frozen 1, slushy 4 ⇒ period 1 frozen, 2–4 slushy, 5+ free.
  - `test_reconcile_with_fences`: firmed qty 100 @ period 1, proposed 120 ⇒ `blocked`, kept 100; firmed 100 @ period 3, proposed 120 ⇒ `proposed_changes`, kept 100; firmed 100 @ period 6, proposed 120 ⇒ `replaced`, qty 120.
  - `test_run_is_deterministic` and `test_cycle_in_bom_raises` (`BomCycleError`).
- [ ] **2. Run** `ET tests/test_mrp_netting.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): time-phased netting, fences, pegging and multi-level MRP run`.

## Task D1-04: LANE 0 — `mrp/rccp.py` rough-cut capacity per line

**Lane:** L0 · **Effort:** M · **Covers:** PLT-08 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/rccp.py`; Test `ForecastingCore/tests/test_mrp_rccp.py`.

**Interfaces (produces):**
```python
def weekly_capacity_hours(*, shifts_per_day: float, hours_per_shift: float, working_days: float,
                          efficiency_pct: float = 100.0) -> float
@dataclass(frozen=True) class Routing: item: str; resource: str; hours_per_unit: float; setup_hours: float = 0.0
@dataclass(frozen=True) class LoadOrder: ref: str; item: str; period: int; qty: float
@dataclass(frozen=True) class Overload: resource: str; period: int; load_hours: float; capacity_hours: float
                                        pct: float; orders: list[tuple[str, float]]       # (ref, hours) largest first
@dataclass class RccpResult: load: dict[str, list[float]]; utilisation: dict[str, list[float]]; overloads: list[Overload]
def routing_from_rate(item, resource, *, units_per_hour, setup_hours=0.0) -> Routing   # hours_per_unit = 1/units_per_hour
def rccp(orders, routings, capacity: Mapping[str, Sequence[float]]) -> RccpResult
@dataclass(frozen=True) class Suggestion: order_ref: str; resource: str; from_period: int; to_period: int | None; hours: float; reason: str
def suggest_pull_forward(result, orders, routings, capacity, *, frozen_periods: int) -> list[Suggestion]
```

**Behaviour.** Order hours `= qty × hours_per_unit + setup_hours`; load per resource and period is the sum; utilisation `= load / capacity`; an overload is `utilisation > 1` and lists the orders causing it, largest first. `suggest_pull_forward` never changes a plan: for each overload it picks the **smallest single order whose hours cover the overload**, else the largest order, and proposes the nearest earlier period that is beyond the frozen fence and whose slack fits the whole order; if none fits, `to_period=None, reason="no_slack"`.

- [ ] **1. Failing tests:**
  - `test_capacity_hours`: 2 shifts × 8 h × 5 d = **80 h**; efficiency 90 ⇒ 72 h; 4 working days (holiday) ⇒ 64 h.
  - `test_routing_from_rate`: 1,200 u/h ⇒ `hours_per_unit = 1/1200`.
  - `test_overload_week_3`: L1 capacity 80 h/week; week 3: order A 60,000 u (setup 2 h) = 50 + 2 = **52.0 h**, order B 50,000 u (setup 1.5 h) = 41.6667 + 1.5 = **43.1667 h**; load 95.1667 h ⇒ utilisation **1.189583**; overload lists A (52.0) then B (43.1667). With efficiency 90 (72 h): **1.321759**.
  - `test_pull_forward_fits`: week 2 load 30 h (slack 50), week 1 frozen (`frozen_periods=1`): overload 15.1667 h ⇒ smallest covering order is B (43.1667 ≥ 15.1667 and < A) ⇒ move B 3 → 2; afterwards week 2 = 73.1667 h (91.46 %), week 3 = 52 h (65 %).
  - `test_pull_forward_no_slack`: week 2 load 45 h (slack 35 < 43.1667) ⇒ `to_period=None, reason="no_slack"`.
  - `test_zero_capacity_with_load_is_flagged` (`pct=inf`) and `test_underloaded_has_no_overload`.
- [ ] **2. Run** `ET tests/test_mrp_rccp.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): rough-cut capacity planning per line with pull-forward suggestions`.

## Task D1-05: LANE 0 — `mrp/exceptions.py` MRP exception messages

**Lane:** L0 · **Effort:** S · **Covers:** PLT-21 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/exceptions.py`; Test `ForecastingCore/tests/test_mrp_exceptions.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class OrderState: ref: str; item: str; qty: float; need_period: int; release_period: int; firm: bool; unit_cost: float
@dataclass(frozen=True) class BelowSs: item: str; period: int; shortage_qty: float; unit_cost: float
@dataclass(frozen=True) class MrpException: kind: str; ref: str | None; item: str; delta_periods: int; qty: float; money_at_risk: float; code: str; firm: bool
def mrp_exceptions(previous, proposed, *, now_period: int = 1, below_ss: Sequence[BelowSs] = ()) -> list[MrpException]
```
**Behaviour.** Compared by `ref`. `expedite`: need period moved earlier by ≥ 1; `defer`: later by ≥ 1; `cancel`: in `previous`, absent (or qty 0) in `proposed`; `new`: only in `proposed`; `release_late`: `release_period < now_period`; `below_ss`: from the list. Money at risk `= qty × unit_cost` (below-SS: `shortage × cost`). A move of 0 periods gives no message. Output sorted by money descending, then `ref`. Code is `mrp.exception.<kind>`.

- [ ] **1. Failing tests:** `test_messages_sorted_by_money`: O1 need 4→3, qty 100, cost 2 (expedite, 200); O2 need 5→7, qty 50, cost 10 (defer, 500); O3 qty 20, cost 1, removed (cancel, 20) ⇒ order `[O2, O1, O3]`; `test_unmoved_order_has_no_message`; `test_new_and_release_late` (release −1 vs now 1); `test_below_ss_uses_shortage_value` (shortage 15, cost 4 ⇒ 60); `test_firm_flag_kept_on_message`.
- [ ] **2. Run** `ET tests/test_mrp_exceptions.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): exception messages sorted by money at risk`.

## Task D1-06: LANE 0 — co/by-products, potency, garment cut plan

**Lane:** L0 · **Effort:** M · **Covers:** PLT-13, PLT-14, PLT-18 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/coproducts.py`, `forecasting_core/mrp/garments.py`; Test `ForecastingCore/tests/test_mrp_process.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class Output: item: str; share: float; kind: str      # co_product | by_product
@dataclass class RunPlan: run_qty: float; pacing: str | None; outputs: dict[str, float]
                          shortfall: dict[str, float]; surplus: dict[str, float]; unmet_by_product: dict[str, float]
def size_run(needs: Mapping[str, float], outputs: Sequence[Output], *, pacing: str | None = None) -> RunPlan
def potency_adjusted_qty(qty: float, *, potency_pct: float, standard_pct: float = 100.0) -> float   # qty·standard/potency
@dataclass class CutPlan: layers: int; lots: int; units_by_size: dict[str, int]; surplus_units: int
                          material_net: float; material_gross: float
def cut_plan(units: int, size_ratio: Mapping[str, int], consumption_per_unit: Mapping[str, float], *,
             scrap_pct: float = 0.0, max_layers: int = 25) -> CutPlan
```
**Behaviour.** Output shares must sum to 1 (±1e-6) else `ValueError`. `size_run`: for each co-product with a need, `run_i = need_i / share_i`; the pacing product is the declared one or (RD11) the one with the largest `run_i`; `run_qty = run_pacing`; every output `= run_qty × share`; an output above its need is `surplus` (becomes a scheduled receipt), below is `shortfall`; a by-product need alone gives `run_qty = 0` and `unmet_by_product`. `cut_plan` (RD10): `per_layer = Σ ratio`; `layers = ceil(units / per_layer)`; `units_by_size = layers × ratio`; `surplus_units = layers×per_layer − units`; `lots = ceil(layers / max_layers)`; `material_net = Σ units_by_size × consumption`; `material_gross = net / (1 − scrap_pct/100)`.

- [ ] **1. Failing tests:**
  - `test_size_run_default_pacing`: outputs A 0.60 co, B 0.35 co, C 0.05 by; needs `{A:600, B:300}` ⇒ run **1000** (A: 1000 vs B: 857.14), outputs A 600, B 350, C 50; surplus B 50, C 50; no shortfall.
  - `test_size_run_b_paces`: needs `{A:600, B:420}` ⇒ run **1200** (B), A 720 (surplus 120), C 60.
  - `test_declared_pacing_reports_shortfall`: needs `{A:600, B:420}`, `pacing="A"` ⇒ run 1000, B 350 ⇒ shortfall B **70**.
  - `test_by_product_never_drives`: needs `{C:100}` ⇒ run 0, `unmet_by_product {C:100}`.
  - `test_shares_must_sum_to_one`.
  - `test_potency`: 200 kg at 95 % ⇒ **210.526316**; `standard_pct=98` ⇒ 206.315789; 100 % ⇒ 200; chained with 2 % scrap (`/0.98`) ⇒ **214.822771**; potency ≤ 0 raises.
  - `test_cut_plan_600`: ratio `S1 M2 L2 XL1`, consumption `1.1/1.2/1.3/1.4` ⇒ layers 100, lots **4**, units by size `S100 M200 L200 XL100`, material_net **750.0**, gross at 2 % scrap **765.306122**.
  - `test_cut_plan_rounds_up_to_whole_layers`: 650 units ⇒ layers 109, units 654 (surplus 4), lots 5, material_net **817.5**.
- [ ] **2. Run** `ET tests/test_mrp_process.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): co/by-product runs, potency adjustment and garment cut plans`.

## Task D1-07: LANE 0 — returnable packaging, artwork run-out, subcontract dates

**Lane:** L0 · **Effort:** S · **Covers:** PLT-24, PLT-23, PLT-16 (dates) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/packaging.py`, `forecasting_core/mrp/subcontract.py`; Test `ForecastingCore/tests/test_mrp_packaging.py`.

**Interfaces (produces):**
```python
def learn_return_rate(shipped: Sequence[float], returned: Sequence[float], *, lag_periods: int = 1) -> float
def returnable_buy_qty(usage: float, *, return_rate: float, loss_rate: float = 0.0) -> float
@dataclass class RunOut: usable_before_change: float; obsolete_qty: float; obsolete_value: float; excess_open_po_qty: float
def artwork_runout(*, on_hand: float, open_po_qty: float, daily_usage: float, days_to_change: float, unit_cost: float) -> RunOut
@dataclass class MoqAssessment: excess_qty: float; obsolescence_value: float
def moq_vs_obsolescence(*, moq: float, need_until_change: float, unit_cost: float) -> MoqAssessment
@dataclass class SubcontractDates: components_arrive: date; receipt_due: date
def subcontract_dates(*, send_date: date, subcontract_lead_days: int, transit_to_days: int = 0) -> SubcontractDates
def components_ship_by(*, fg_need_date: date, subcontract_lead_days: int) -> date
```
**Behaviour.** `learn_return_rate = Σ returned[t] / Σ shipped[t−lag]` over `t ≥ lag`. `returnable_buy_qty = usage×(1−r) + usage×r×loss_rate`. `artwork_runout`: `usage_until = daily_usage × days_to_change`; `stock = on_hand + open_po_qty`; `usable = min(stock, usage_until)`; `obsolete = stock − usable`; `excess_open_po_qty = min(open_po_qty, obsolete)`. `subcontract_dates`: `receipt_due = send_date + subcontract_lead_days` (spec PLT-16), `components_arrive = send_date + transit_to_days`.

- [ ] **1. Failing tests:** `test_learn_return_rate`: shipped `[1000,1000,1000,1000]`, returned `[0,900,940,920]`, lag 1 ⇒ **0.92**. `test_returnable_buy`: usage 10,000, r 0.92, loss 0.02 ⇒ 800 + 184 = **984**; r 1.0, loss 0 ⇒ 0. `test_artwork_runout`: on hand 20,000, open PO 30,000, usage 400/d, 60 d, cost 0.05 ⇒ usable 24,000, obsolete 26,000, value **1,300.0**, excess open PO 26,000. `test_moq_obsolescence`: MOQ 50,000, need 24,000, cost 0.05 ⇒ excess 26,000, value 1,300. `test_subcontract_dates`: send 2027-03-01, LT 10, transit 2 ⇒ arrive 2027-03-03, due **2027-03-11**; `components_ship_by(need 2027-03-20, LT 10) = 2027-03-10`. `test_empty_series_raises_value_error`.
- [ ] **2. Run** `ET tests/test_mrp_packaging.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): returnable packaging, artwork run-out and subcontract dates`.

## Task D1-08: LANE 0 — shelf-life windows and campaign families

**Lane:** L0 · **Effort:** M · **Covers:** PLT-11, PLT-15 (maths) · **Depends on:** nothing · **Existing files touched:** none (`forecasting_core/policy/shelf_life.py` is background only and is not imported)

**Files:** Create `forecasting_core/mrp/shelf.py`, `forecasting_core/mrp/campaigns.py`; Test `ForecastingCore/tests/test_mrp_shelf_campaigns.py`.

**Interfaces (produces):**
```python
def produce_no_earlier_than(need_date: date, *, shelf_life_days: int, mrsl_days: int) -> date   # need − (shelf − mrsl)
@dataclass(frozen=True) class RmLot: qty: float; expiry: date
@dataclass(frozen=True) class ExpiryRisk: lot_index: int; expiry: date; qty_at_risk: float; pull_forward_qty: float
def rm_expiry_risk(lots: Sequence[RmLot], consumption: Mapping[date, float]) -> list[ExpiryRisk]
@dataclass(frozen=True) class Run: slot_date: date; qty: float
def merge_into_cycle(requirements: Mapping[date, float], *, anchor: date, cycle_days: int, min_run: float, horizon_end: date) -> list[Run]
@dataclass(frozen=True) class FamilyRun: item: str; qty: float; rank: int
@dataclass class Sequenced: order: list[FamilyRun]; changeover_hours: float
def sequence_runs(runs: Sequence[FamilyRun], *, changeover_hours: float) -> Sequenced
```
**Behaviour.** `produce_no_earlier_than`: `mrsl_days ≥ shelf_life_days` raises `ValueError("mrsl_exceeds_shelf_life")`. `rm_expiry_risk`: consume lots first-expired-first-out on each consumption date; a lot is unusable after its expiry date; `qty_at_risk` = quantity left when the lot expires; `pull_forward_qty = min(at_risk, consumption scheduled after expiry)`. `merge_into_cycle`: slots are `anchor + k·cycle_days ≤ horizon_end`; requirements due in `[slot, next_slot)` are served by the run at `slot`; a run is created only when `need > carry`, sized `max(need − carry, min_run)`; `carry += run − need` (surplus covers later windows). `sequence_runs`: sort by `rank`; `changeover_hours × (n − 1)`; dates are not moved (display only).

- [ ] **1. Failing tests:** `test_produce_no_earlier_than`: need 2027-03-31, shelf 120 d, MRSL 45 d ⇒ **2027-01-15**; MRSL 120 raises. `test_rm_expiry_risk`: lot0 500 expiring 2027-02-10, lot1 800 expiring 2027-05-01; consumption 300 on 02-01, 300 on 02-15, 300 on 03-01 ⇒ one risk `{lot 0, qty_at_risk 200, pull_forward 200}`. `test_merge_into_cycle`: anchor 2027-01-04, cycle 14, min run 2,000, horizon 2027-03-01; requirements `{01-10: 800, 01-20: 600, 01-30: 700, 02-02: 300}` ⇒ runs `[(2027-01-04, 2000), (2027-01-18, 2000)]`, none at 02-01 (carry after slot 1 = 1,200; slot 2 need 1,300 ⇒ net 100 raised to 2,000, carry 1,900; slot 3 need 300 covered). `test_requirement_below_min_run_still_runs_min`. `test_sequence_runs`: ranks `[3,1,2]`, 2 h ⇒ order `[1,2,3]`, **4.0 h**; one run ⇒ 0 h.
- [ ] **2. Run** `ET tests/test_mrp_shelf_campaigns.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): produce-no-earlier-than, raw-material expiry risk and campaign cycles`.

## Task D1-09: LANE 0 — `kpis/common.py` and `kpis/plant.py`

**Lane:** L0 · **Effort:** S · **Covers:** PLT-25 (formulas) and the shared formulas of spec §7.3 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/kpis/__init__.py` (docstring only), `kpis/common.py`, `kpis/plant.py`; Test `ForecastingCore/tests/test_kpis_plant.py`.

**Interfaces (produces):** every function returns `float | None` (`None` when the denominator is 0; never raises on empty input).
```python
# common.py (also used by D2-09 and D3-08)
def ratio(num: float, den: float) -> float | None
def fill_rate_units(shipped: float, ordered: float) -> float | None
def fill_rate_lines(complete_lines: int, lines: int) -> float | None
def otif(lines_on_time_in_full: int, lines: int) -> float | None
def weeks_of_supply(on_hand: float, avg_weekly_forecast: float) -> float | None
def average_inventory(opening: float, closing: float) -> float
def inventory_turns(cogs: float, avg_inventory: float, periods_per_year: float = 1.0) -> float | None
def gmroi(gross_margin: float, avg_inventory: float, periods_per_year: float = 1.0) -> float | None
def sell_through(sold: float, received: float, opening: float) -> float | None
def dead_stock_pct(dead_value: float, inventory_value: float) -> float | None
def wape(actual: Sequence[float], forecast: Sequence[float]) -> float | None
def bias(actual: Sequence[float], forecast: Sequence[float]) -> float | None
# plant.py
def capacity_utilisation(planned_hours: float, available_hours: float) -> float | None
@dataclass(frozen=True) class DueOrder: due_week: int; completed_week: int | None; planned_qty: float; good_qty: float
def schedule_adherence(orders: Sequence[DueOrder], *, min_completion: float = 0.95) -> float | None
def rm_days_of_supply(on_hand: float, avg_daily_dependent_demand: float) -> float | None
def production_waste_pct(scrap: float, good: float) -> float | None          # scrap / (good + scrap)
def inventory_by_stage(rm_value: float, wip_value: float, fg_value: float) -> dict[str, float]   # values and shares
```
- [ ] **1. Failing tests:** common: `fill_rate_units(9400, 10000) = 0.94`; `fill_rate_lines(180, 200) = 0.90`; `otif(150, 200) = 0.75`; `weeks_of_supply(300, 60) = 5.0`; `inventory_turns(300000, 100000) = 3.0` and `periods_per_year=4` ⇒ 12.0; `gmroi(200000, 100000) = 2.0`; `average_inventory(90000, 110000) = 100000`; `sell_through(600, 700, 300) = 0.60`; `dead_stock_pct(12000, 150000) = 0.08`; `wape([10,20,30],[12,18,33]) = 7/60 = 0.116667`, `bias = 3/60 = 0.05`; every zero denominator ⇒ `None`. plant: `capacity_utilisation(76, 80) = 0.95`; adherence: 20 orders due, 15 completed in their week with `good ≥ 0.95×planned` ⇒ **0.75** (an order done a week late or at 94 % does not count); `rm_days_of_supply(900, 60) = 15.0`; `production_waste_pct(30, 970) = 0.03`; `inventory_by_stage(40000, 10000, 50000)` ⇒ shares 0.4/0.1/0.5.
- [ ] **2. Run** `ET tests/test_kpis_plant.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(kpis): shared KPI formulas and plant KPIs`.

## Task D1-10: LANE 0 — `plant` module tables (DDL only, no manifest)

**Lane:** L0 · **Effort:** S · **Covers:** table homes for PLT-04/06/08/13–18/20–24 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/plant/__init__.py` (docstring only), `backend/modules/plant/migrations.py` (`MIGRATIONS: list[tuple[str, str]]`, same shape as `backend/modules/pricing/migrations.py`; **no** `manifest.py`, so the loader still sees three modules); Test `backend/tests/test_plant_ddl.py`.

**Tables (all `plant_`, all with `tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE`, ids `TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text` unless a natural key is shown):**
`plant_settings` (PK tenant; `bucket_days SMALLINT CHECK IN (1,7)`, `horizon_periods`, `frozen_days`, `slushy_days`, `fences_source`, `mto_rm_forecast`, `reports_move_stock BOOLEAN`, `updated_by/at`) · `plant_resources` (E18: `(tenant, resource_code)`, `location`, `name`, `capacity_hours_week`, `shifts_per_day`, `hours_per_shift`, `efficiency_pct`, `calendar_code`, `active`, `source`) · `plant_routings` (E19: `(tenant, item_code, location, resource_code)`, `sequence`, `hours_per_unit`, `setup_hours`, `batch_min_qty`, `batch_multiple_qty`, `batch_fixed_qty`, `production_lead_time_days`, `is_primary`, `subcontractor_location`, `source`) · `plant_families` + `plant_family_items` (E27: `cycle_days`, `min_run`, `sequence_rank`, `changeover_hours`) · `plant_item_params` (`(tenant, item_code, location)`: `family_code`, `pacing_output`, `potency_standard_pct`, `size_ratio JSONB`, `returnable`, `loss_rate`) · `plant_mrp_runs` · `plant_planned_orders` (`order_ref`, `item_code`, `location`, `resource_code`, `order_type` in `make|subcontract|buy_requirement`, `qty`, `start_date`, `due_date`, `status` in `planned|firm|released|confirmed_by_erp|closed|cancelled`, `run_id`, `firmed_by/at`) · `plant_pegs` · `plant_exceptions` · `plant_production_reports` (E26) · `plant_yield_obs` · `plant_customer_forecasts` (E31) · `plant_toll_contracts` · `plant_subcontract_orders` · `plant_sop_versions` · `plant_artwork_changes` · `plant_returnable_flows` (`item_code, month, shipped, returned`).

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped` (information_schema: all `plant_*`, each has `tenant_id` with FK to `tenants`), `test_ddl_is_idempotent` (apply the list twice to a scratch database through a helper inside the test file), `test_no_core_table_altered` (no statement is an `ALTER TABLE` on a non-`plant_` table), `test_bucket_days_check`, `test_planned_order_status_check`, `test_loader_still_lists_three_modules` (`load_manifests()` keys unchanged).
- [ ] **2. Run** `BT tests/test_plant_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): module tables (migrations only, not yet registered)`.

## Task D1-11: Core — raw materials and `product_type` in status

**Lane:** SVC · **Effort:** M · **Covers:** PLT-01 · **Depends on:** B 12a, 40, 43, 46; C45

**Goal:** a raw material that has stock but no sales appears with its own stock; one never reported is `SIN_DATOS`; `product_type` is on every status row.

**Files:** Modify `backend/inventory/service.py` (`_compute_inventory_status`: the item universe becomes items with sales/forecast ∪ items with an `inventory_stock` row ∪ BOM children; emits `product_type` from `items.product_type`, default `finished_good` labelled `default`), `backend/api/v1/inventory.py` (the `product_type` filter becomes effective). Test `backend/tests/test_status_raw_materials.py`.

**Behaviour.** An RM with stock 500, no sales and a test `DemandSource` giving 20/day ⇒ row with `current_stock 500`, `product_type raw_material`, signal from that demand (cover 25 d vs L 15 + R 7 ⇒ no order). RM with no stock row and `stock_known=False` ⇒ `SIN_DATOS` (never 0). Existing rows unchanged.

**Golden:** identical except the new field `product_type` on every row (`ALLOWED_NEW_FIELDS.json`) and new rows only for items absent before (F1–F3 have none: assert). New fixture **F-plant** captured.

- [ ] **1. Failing tests:** `test_raw_material_with_stock_and_no_sales_in_status`, `test_unreported_raw_material_is_sin_datos`, `test_product_type_on_every_row`, `test_product_type_filter`, `test_status_unchanged_for_finished_goods_with_sales` (golden).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `fix(planning): raw materials appear in status with their own stock; product_type on every row`.

## Task D1-12: Core — dependent DemandSource (multi-level BOM, kits)

**Lane:** SVC · **Effort:** M · **Covers:** PLT-02 (core side), PLT-09 (demand side), DIS-20 · **Depends on:** B 24, 45, 46; C45; D1-01, D1-11

**Files:** Create `backend/planning/sources/dependent.py` (registered by Task 46's discovery); Modify `backend/inventory/bom_service.py` (`explode_requirements` delegates to `forecasting_core.mrp.bom.explode`; response shape kept, adds `level`, `version`); Test `backend/tests/test_dependent_demand.py`.

**Behaviour.** Two kinds of line. **Kits** (`line_type='kit'`, flow `kit_dependent`): the kit's own demand rate × `unit_factor` becomes component demand at the same location; the kit is not stocked unless `items.product_type='kit'` carries stock. **Make parents** (flow `bom_dependent`): for a parent with `supply_type='make'` at a location, its effective demand rate × the multi-level factor (scrap, yield, version valid on `ctx.today`, phantoms) becomes demand for every component at that location. The registry's counted-once rule (Task 46) drops `bom_dependent` lines when another active source covers that flow (the plant module, D1-16). Provenance per row: `{"parent","path","factor","version"}`.

**Golden:** identical (no existing fixture has a BOM: assert); F-plant gains the expected rows.

- [ ] **1. Failing tests:** `test_syrup_sugar_rate` (parent 100/day ⇒ sugar **30.612245/day**), `test_kit_two_a_one_b` (50 kits ⇒ A +100, B +50; kit row not stocked), `test_version_valid_on_context_date`, `test_phantom_children_get_demand`, `test_other_location_gets_nothing`, `test_covered_flow_is_dropped_when_plant_source_active` (fake source with `covers_flows={"bom_dependent"}`), `test_bom_change_makes_status_stale` (`bom_items` is already watched by Task 1).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_bom*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): dependent demand from multi-level BOMs and kits`.

## Task D1-13: Core — `PRODUCIR`, make supply, raw-material safety stock and requisitions

**Lane:** SVC · **Effort:** M · **Covers:** PLT-06 (action), PLT-09, PLT-03 (core effect), PLT-07 (core rounding) · **Depends on:** B 21, 37, 41; C20, C22, C45; D1-02, D1-11, D1-12

**Files:** Modify `backend/inventory/service.py` (rows with `supply_type='make'` get `action='PRODUCIR'`, quantity rounded by `round_to_rules(batch_min, batch_multiple, batch_fixed_qty)` from the E08 columns, due date = today + resolved production lead time (`lead_time_days` via `ParamResolver`; manufacture preset 3 d†, source `preset`); RM rows get safety stock from dependent-demand variability and purchase signals with `demand_sources` provenance), `backend/inventory/roi_service.py` (the "record recommended order" writer accepts RM rows). Test `backend/tests/test_status_make_and_rm.py`.

**Behaviour.** `PRODUCIR` only for `make` rows; MTO items (`mto=true`) produce only against committed orders (forecast ignored unless the plant module's source says `mto_rm_forecast` — read through its `DemandSource`, never imported); RM safety stock `σ_dep = sqrt(Σ_i (f_i × σ_parent_i)²)` (two parents: f=2, σ=10 and f=1, σ=20 ⇒ **28.284271**/day), RM service level 0.98 from the preset. A recommendation recorded for an RM carries its dependent-demand note on the PO line.

**Golden:** identical for rows without `make`/BOM; the new `action` value `PRODUCIR` appears only in F-plant (`ALLOWED_NEW_FIELDS.json`).

- [ ] **1. Failing tests:** `test_make_item_shows_producir_with_batch_rounding` (need 1,240 L, `batch_fixed_qty 500` ⇒ quantity 1,500), `test_mto_item_ignores_forecast`, `test_rm_sigma_from_two_parents`, `test_rm_gets_pedir_from_dependent_demand` (stock 100, demand 20/d, L 15 ⇒ PEDIR_YA), `test_recorded_rm_order_keeps_dependency_note`, `test_buy_items_unchanged` (golden).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `tests/test_roi*.py` → PASS.
- [ ] **5. Commit** `feat(planning): PRODUCIR action, raw-material safety stock and requisitions`.

## Task D1-14: Module `plant` — manifest, settings, appliers E18/E19/E26/E27/E31

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-04 (settings), PLT-08 (data), PLT-15 (data), PLT-17 (data), PLT-20 (data) · **Depends on:** B 13, 24, 45, 47; D1-10

**Files:** Create `backend/modules/plant/manifest.py` (`key="plant"`, `route="/plan-de-produccion"`, `order=40`, `contract_entities` = the ids the registry in `forecasting_core/contract/entities_modules.py` gives E18, E19, E26, E27, E31, `status_input_tables=("plant_planned_orders","plant_settings","plant_routings","plant_resources")`), `api.py` (router tag `plant`; `GET/PUT /plant/settings` admin, resources/routings/families CRUD analyst+), `settings.py`, `apply_resources.py`, `apply_routings.py`, `apply_reports.py`, `apply_families.py`, `apply_customer_forecasts.py` (each registers an `EntityApplier` with Task 13's `register_applier`); Modify `backend/api/public_surface.py` (tag), `backend/tests/test_module_manifests.py` (module list becomes `quality, procurement, pricing, plant`), `Frontend/src/i18n/translations.ts` (`modules.plant.title/desc`, es/en/pt), `Frontend/src/lib/api.ts` (types). Test `backend/tests/test_module_plant_base.py`.

**Behaviour.** Defaults with no settings row: `bucket_days 7`, `horizon_periods 26`, `frozen_days 7`, `slushy_days 28`, `fences_source 'default'` (RD16; when a profile is declared the value comes from Task 48 data with source `preset`). E19 accepts exactly one of `hours_per_unit` / `units_per_hour` (both or neither ⇒ reject `contract.row.exactly_one_of`); `units_per_hour 1200` stores `hours_per_unit 8.3333e-4`. E18 `capacity_hours_week 80` stored; efficiency default 100 labelled `default`. E31 forecast rows become demand only through D1-20.

**Golden:** module OFF ⇒ identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing` (enable, add a resource, disable ⇒ status equals golden), `test_toggle_off_on_keeps_data`, `test_entities_refused_when_off` (409 `module_not_enabled`), `test_settings_defaults_and_source`, `test_settings_admin_only` (viewer 403, analyst 403, admin 200), `test_routing_exactly_one_rate_column`, `test_units_per_hour_converted`, `test_resource_capacity_stored`, `test_migrations_registered_in_manifest_order`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_plant_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(plant): module manifest, settings and production master data`.

## Task D1-15: MRP run service, planned orders, pegging, exceptions

**Lane:** PLANT · **Effort:** L · **Covers:** PLT-03, PLT-05, PLT-07 (applied), PLT-09 (requisition to PO), PLT-21 (stored), PLT-31 (rule `ww`) · **Depends on:** B 15, 16, 21, 24, 46; C20; D1-01, 02, 03, 05, 12, 14

**Files:** Create `backend/modules/plant/mrp_inputs.py`, `mrp_service.py`; Modify `backend/modules/plant/api.py` (`POST /plant/mrp/run` analyst+, `GET /plant/mrp/runs/{id}`, `GET /plant/planned-orders`, `POST /plant/planned-orders/{id}/to-po`). Test `backend/tests/test_plant_mrp.py`.

**Behaviour.** One run per plant location. Items = `make` items at the plant plus everything their BOM reaches. **Independent gross** per bucket = session forecast (winner series read through `forecast_store`) + committed orders by due date (an order with `consumes_forecast` replaces the forecast it covers, E14), except **MTO** items (committed orders only, the customer order ref becomes the peg; RM forecast only when `mto_rm_forecast`) and **ATO** (forecast enters at component level). On hand = available stock (Task 44 buckets); scheduled receipts = `SupplySource` lines by `expected_date`; SS from the resolver; lead time = routing `production_lead_time_days` else resolver LT; lot rule from the E08 columns (`lot_sizing_rule` lfl|poq|fixed|ww, `batch_min`, `batch_multiple`, `batch_fixed_qty`, `poq_periods`) with the routing batch values as fallback. Result stored in `plant_mrp_runs / plant_planned_orders / plant_pegs / plant_exceptions` (exceptions = D1-05 against the previous run). `buy` components are stored as `order_type='buy_requirement'`; `to-po` records one through the core recommended-order writer on a user click (RD4). Compute cost C2: O(items × periods); 2,000 items × 26 weeks asserted under 5 s.

**Golden:** module OFF identical; F-plant gains the run fixture.

- [ ] **1. Failing tests:** `test_three_level_fixture_matches_hand_table` (D1-03's F/S/R data loaded through the service ⇒ identical planned orders), `test_mto_item_uses_orders_only_and_pegs_order_ref`, `test_ato_forecast_enters_at_component_level`, `test_vessel_batch_1240_l_is_three_batches`, `test_poq_two_weeks_merges_requirements`, `test_ww_rule_bounded_by_default_span_8`, `test_run_is_idempotent`, `test_exceptions_sorted_by_money_and_stored`, `test_requirement_to_po_uses_core_writer_and_is_audited`, `test_run_and_to_po_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + module tests + `GOLD` → PASS.
- [ ] **5. Commit** `feat(plant): weekly time-phased MRP with pegging, lot rules and exceptions`.

## Task D1-16: Plant sources, WIP, fences, firm / release / export

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-04, PLT-06 (orders), PLT-10 · **Depends on:** B 45, 46; C20; D1-03, 14, 15

**Files:** Create `backend/modules/plant/sources.py` (`PlantSupply`, `PlantDependentDemand`), `orders.py` (firm, unfirm, release, cancel), `export.py`; Modify `backend/modules/plant/manifest.py` (`demand_sources`, `supply_sources`), `api.py` (`POST /plant/planned-orders/{id}/firm|unfirm|release|cancel`, `GET /plant/planned-orders/export.csv`). Test `backend/tests/test_plant_sources_orders.py`.

**Behaviour.** `PlantSupply` = firm/released/in-progress `plant_planned_orders` ∪ core `production_orders` with status released/in-progress, **minus** planned rows whose `order_ref` exists in `production_orders` (RD3; marked `confirmed_by_erp`). An open order of 500 u due day 3 covers the day-5 need (PLT-10). `PlantDependentDemand` (flow `bom_dependent`, `covers_flows={"bom_dependent"}`): consumption of firm/released orders at their start date; components are reserved (`reserved_for_orders` provenance). Re-running MRP applies `reconcile_with_fences` with the plant's frozen/slushy days converted by RD15; a refused or proposed change becomes an exception row, never a silent edit. Release exports CSV in the E12 production shape so the ERP file round-trips through Task 21's loader.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_open_order_covers_later_need`, `test_firmed_order_inside_frozen_not_moved_by_rerun`, `test_slushy_change_is_proposed_not_applied`, `test_free_zone_replaced`, `test_planned_order_dropped_when_erp_row_exists`, `test_components_reserved_for_released_order`, `test_firm_release_cancel_permission_pairs`, `test_firm_makes_status_stale`, `test_export_csv_roundtrips_through_e12_loader`, `test_core_dependent_source_dropped_when_plant_on`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(plant): supply and dependent-demand sources, fences, firm and release`.

## Task D1-17: RCCP service and S&OP by family

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-08, PLT-22 · **Depends on:** B 14, 15, 42; D1-04, 14, 15

**Files:** Create `backend/modules/plant/capacity.py`, `sop.py`; Modify `api.py` (`GET /plant/capacity?weeks=`, `POST /plant/capacity/apply-pull-forward`, `GET /plant/sop?family=&months=12`, `POST /plant/sop/{family}/{month}/approve|reopen`). Test `backend/tests/test_plant_capacity_sop.py`.

**Behaviour.** Weekly capacity per resource = `weekly_capacity_hours(shifts, hours_per_shift, working_days from the plant calendar, efficiency)`, or `capacity_hours_week × efficiency` when shifts are not given; toll-contract hours (D1-20) are subtracted. Load = planned/firm/released orders × routing. Overloads list their orders; suggestions are never applied by a run: `apply-pull-forward` moves one **planned** order (a firm order answers 409 `order_firm`). S&OP: family demand per month (consensus units from the demand plan) × routing hours vs monthly capacity; approval writes `plant_sop_versions` (frozen); reopening creates version + 1.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_week_3_overload_118_96_percent_with_two_orders`, `test_efficiency_90_raises_utilisation_to_132_18`, `test_holiday_week_has_64_hours`, `test_pull_forward_suggestion_b_to_week_2`, `test_apply_refuses_firm_order`, `test_sop_month_hours_vs_capacity` (family 300,000 u at 1,000 u/h = 300 h vs 4×80 = 320 h ⇒ 93.75 %; 350,000 u ⇒ 109.4 % flagged), `test_sop_approve_freezes_version_and_reopen_bumps`, `test_capacity_and_sop_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): rough-cut capacity per line and S&OP by family`.

## Task D1-18: Co/by-products, potency, campaigns and garments in the MRP run

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-13, PLT-14, PLT-15, PLT-18 · **Depends on:** B 24; C36, C38; D1-06, 08, 15

**Files:** Create `backend/modules/plant/process.py`; Modify `mrp_service.py` (hooks), `api.py` (`GET/PUT /plant/item-params`, `GET /plant/runs/{id}/sequence`). Test `backend/tests/test_plant_process.py`.

**Behaviour.** Items with `co_product`/`by_product` BOM lines are planned with `size_run` (pacing from `plant_item_params.pacing_output`, else RD11); surplus outputs enter the run as scheduled receipts (`source co_product_yield`). `potency_adjusted` lines multiply by `standard/potency` of the lots FEFO will consume (core lot service read, C38), standard from `plant_item_params.potency_standard_pct`. Families: requirements of a family are merged with `merge_into_cycle` before lot sizing; `sequence_runs` is shown, never re-dates. Garment styles: matrix BOM (`attr_size`), MTO lots by `size_ratio`, `cut_plan` ⇒ fabric requirement and cut lots.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_co_product_run_sized_by_pacing_with_surplus_receipts` (1000 run, B surplus 50, C 50), `test_by_product_never_creates_a_run`, `test_potency_95_scales_active_by_1_0526`, `test_campaign_merge_two_runs_of_2000`, `test_sequence_is_displayed_not_optimised`, `test_garment_600_units_750_m_fabric_four_cut_lots`, `test_garment_fabric_with_2_percent_scrap_765_31`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): co-products, potency, campaign families and garment cut plans in MRP`.

## Task D1-19: Raw-material expiry, FG production window, artwork run-out, returnables

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-11, PLT-23, PLT-24 · **Depends on:** B 11; C36, C38; D1-07, 08, 15

**Files:** Create `backend/modules/plant/expiry.py`, `packaging.py`; Modify `mrp_service.py` (FG earliest start), `api.py` (`GET /plant/expiry-risk`, `GET/POST /plant/artwork-changes`, `GET /plant/artwork-runout`, `GET/PUT /plant/returnable-flows`, `GET /plant/returnables/plan`). Test `backend/tests/test_plant_shelf_packaging.py`.

**Behaviour.** RM lots (core lot service, status `released` only) vs planned consumption by date ⇒ at-risk units and a "use earlier" suggestion. FG: a planned order's start is not earlier than `produce_no_earlier_than(need, shelf_life_days, mrsl_days)` with MRSL = the largest customer MRSL among the item's committed orders, else `items.receipt_mrsl_days`, else 0; an order forced later than its need date raises exception `too_late_for_mrsl`. Artwork changes (`plant_artwork_changes`) drive `artwork_runout` and the MOQ-vs-obsolescence cost. Returnables: monthly shipped/returned ⇒ learned rate ⇒ `returnable_buy_qty`.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_rm_lot_expiring_before_consumption_flags_200_units`, `test_fg_start_not_before_2027_01_15`, `test_artwork_change_leaves_26000_obsolete_worth_1300`, `test_open_po_excess_suggested_for_cancel`, `test_returnable_rate_92_percent_buy_984`, `test_quarantined_lot_excluded`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): expiry risk, production window, packaging run-out and returnables`.

## Task D1-20: Subcontracting and toll manufacturing

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-16, PLT-17 · **Depends on:** B 15, 23, 44; C28, C29, C36, C38; D1-07, 14, 15

**Files:** Create `backend/modules/plant/subcontract.py`, `toll.py`; Modify `sources.py` (customer-forecast `DemandSource`, subcontract supply/consumption), `api.py` (`POST /plant/subcontract-orders`, `POST /plant/subcontract-orders/{id}/send`, `GET/PUT /plant/toll-contracts`). Test `backend/tests/test_plant_subcontract_toll.py`.

**Behaviour.** A `make` item whose routing has `subcontractor_location` produces a `subcontract` planned order; **send** moves the components to the `subcontractor` location through the core transfer writer (explicit action, audited, RD4); components there count only toward that order; FG receipt due `= send + subcontract LT`. Toll: `plant_customer_forecasts` rows become a `DemandSource` with `source='customer_forecast'` (1,000/month ⇒ 33.33/day) and the statistical forecast of those item×customer pairs is dropped through the Task 46 counted-once hook (additive per-SKU filter if the hook lacks one; its tests stay green); customer-supplied RM uses the `customer` owner bucket (Task 44): excluded from owned capital, usable only for that customer's orders; `plant_toll_contracts(customer, resource, hours_per_week)` reduce the capacity D1-17 reports (20 h on L1 ⇒ 60 h available).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_subcontract_receipt_due_send_plus_lt` (2027-03-01 + 10 ⇒ 2027-03-11), `test_components_at_subcontractor_not_available_to_plant`, `test_send_creates_transfer_through_core_writer`, `test_customer_forecast_is_demand_and_replaces_statistical_forecast`, `test_customer_owned_rm_not_in_capital`, `test_toll_contract_reduces_capacity_to_60_hours`, `test_send_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` (hook touched) → PASS.
- [ ] **5. Commit** `feat(plant): subcontract orders and toll manufacturing`.

## Task D1-21: Production reporting, produced lots, yield capture

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-20, PLT-12 · **Depends on:** B 21; C36, C38; D1-14

**Files:** Create `backend/modules/plant/reports.py`; Modify `api.py` (`POST /plant/reports`, `GET /plant/reports`, `POST /plant/reports/upload` for E26). Test `backend/tests/test_plant_reports.py`.

**Behaviour.** The phone form has at most six fields (`order_ref, qty_good, qty_scrap, lot_code` optional, `final`, `consumption_pct` optional ±). On save: (a) FG stock `+qty_good` and RM `−theoretical × (1 + consumption variance)` through the core stock writer, **unless** the tenant has an active inventory sync (then `plant_settings.reports_move_stock` defaults false — stock truth stays the ERP's, as R17 does for receptions); (b) when the item has `shelf_life_days`, a lot is created through the core lot service with `expiry = report date + shelf life` (PLT-12); (c) `plant_yield_obs` stores `good/(good+scrap)` and `actual/theoretical − 1`; (d) `final=true` closes the planned order. A report of 480 good with 20 scrap against 500 planned ⇒ yield **0.96**.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_report_480_of_500_closes_order_and_stores_yield_0_96`, `test_consumption_plus_3_percent_moves_rm_stock`, `test_lot_expiry_is_report_date_plus_shelf_life`, `test_report_form_has_at_most_six_fields`, `test_inventory_sync_tenant_report_does_not_move_stock`, `test_report_permission_pair`, `test_upload_e26_dedupes_by_order_and_date`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): production reporting with produced lots and yield capture`.

## Task D1-22: Plant KPIs, exceptions API, readiness items

**Lane:** PLANT · **Effort:** S · **Covers:** PLT-25, PLT-21 (API) · **Depends on:** B 30, 51; C28, C29; D1-09, D1-15 … D1-21

**Files:** Create `backend/modules/plant/kpis.py`, `readiness.py`; Modify `api.py` (`GET /plant/kpis?from=&to=`, `GET /plant/exceptions`, `POST /plant/exceptions/{id}/ack`, `GET /plant/readiness`). Test `backend/tests/test_plant_kpis_readiness.py`.

**Behaviour.** KPIs call D1-09 with module data: utilisation (D1-17), schedule adherence (reports), RM days of supply (status), FG fill rate (C28 customer fill), production waste (reports), exception counts, inventory by stage (WIP = value of components reserved by released orders). Readiness items (spec §8.3 `manufacture`): make/buy set for X % of items, MTS/MTO set, time fences (source `default` ⇒ pending), lines and calendars, lot-sizing rules, families (SV); each `done|pending` and listing its assumptions.

- [ ] **1. Failing tests:** `test_kpis_reproduce_fixture` (utilisation 0.95, adherence 0.75, RM DOS 15, waste 0.03), `test_exceptions_listed_by_money_and_ack`, `test_readiness_pending_until_configured`, `test_kpi_routes_readable_by_viewer_and_ack_needs_analyst`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): KPIs, exception list and readiness items`.

## Task D1-23: UI — `/plan-de-produccion` (MPS, planned orders, exceptions)

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-04, PLT-05, PLT-06, PLT-21 (screens) · **Depends on:** B 51; resp 4, 5; D1-15, 16, 22

**Files:** Create `Frontend/src/app/plan-de-produccion/page.tsx`, `Frontend/src/components/modules/plant/{PlanView,PlannedOrdersTable,ExceptionsPanel,FenceBanner,RunButton}.tsx`; Modify `Frontend/src/lib/api.ts` (types, additive), `Frontend/src/i18n/translations.ts` (`plant.*`, es/en/pt). Tests: `Frontend/tests/plant_plan_view.mjs` (pure helpers `fenceZone(dueDate, settings)`, `orderRowModel`), RESP at 360/768/1440, `TSC`.

**Behaviour.** Tabs: Plan (planned orders in a `ResponsiveTable`: item, qty, due, line, status chip frozen/slushy/free, peg count), Excepciones (sorted by money), Corridas. Row actions Firmar / Liberar / Cancelar (analyst+; `Dialog phone='sheet'` confirmation); Exportar CSV; "Ejecutar MRP" with last-run time and the assumptions banner ("Ventanas de congelamiento: supuesto del perfil" when the source is `preset|default`). Empty state explains the data to load (links to `/implementacion`). Off state: the 409 message with the enable path.

- [ ] **1.** Failing node test for the helpers + `TSC` for the new keys → FAIL. **2. Implement.** **3. Run** the node test, `TSC` and RESP at three widths → PASS (no horizontal page scroll at 360, 44 px targets).
- [ ] **4. Commit** `feat(plant-ui): production plan screen with planned orders and exceptions`.

## Task D1-24: UI — capacity (RCCP) and S&OP

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-08, PLT-22 (screens) · **Depends on:** resp 4, 5, 7; D1-17, D1-23

**Files:** Create `Frontend/src/components/modules/plant/{CapacityChart,CapacityTable,SopFamilyView,PullForwardDialog}.tsx`; tabs "Capacidad" and "S&OP" inside `PlanView`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/plant_capacity.mjs` (`utilisationBand(pct)`: < 85 ok, 85–100 warn, > 100 over; chart series builder), RESP, `TSC`.

**Behaviour.** `ChartFrame` with weekly load vs capacity bars per line and the 100 % rule, "Ver tabla" fallback; tapping an overloaded week opens the orders causing it and the pull-forward suggestion in a `Dialog` (apply only on a planned order). S&OP: 12 months of family demand in line-hours vs capacity, approve/reopen (analyst+).

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(plant-ui): capacity chart, pull-forward dialog and S&OP view`.

## Task D1-25: UI — materials (MRP), expiry, packaging

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-09, PLT-11, PLT-23, PLT-24 (screens) · **Depends on:** D1-18, 19, 23

**Files:** Create `Frontend/src/components/modules/plant/{MaterialsView,RequirementRow,ExpiryRiskPanel,PackagingRunout,ReturnablesView}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/plant_materials.mjs`, RESP, `TSC`.

**Behaviour.** Materials tab: time-phased RM table (`ResponsiveTable`; weeks as columns on desktop, per-material cards with the next 4 weeks on phone), pegging drill-down ("para qué orden"), "Registrar pedido" (core writer, explicit action). Expiry panel, artwork run-out calculator, returnables rate and buy quantity.

- [ ] **1.** Failing node test (week-bucket helper, at-risk badge) → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(plant-ui): materials requirements, expiry risk and packaging views`.

## Task D1-26: UI — floor reporting (phone), subcontract, settings, lines, families

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-20, PLT-16, PLT-17, PLT-15, PLT-03/07 (settings) · **Depends on:** D1-20, 21, 23

**Files:** Create `Frontend/src/components/modules/plant/{ReportForm,SubcontractView,TollContracts,SettingsForm,ResourcesTable,FamiliesTable}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/plant_report_form.mjs` (six-field model, offline queue payload), RESP, `TSC`.

**Behaviour.** `ReportForm` is a `Dialog phone='fullscreen'` with six fields, numeric keypad inputs, last order preselected, success toast; usable one-handed at 360 px. Settings (admin): buckets, horizon, fences with the "supuesto" label while default/preset; lines and routings editable with CSV upload; families and sequence ranks.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(plant-ui): floor report form, subcontracting, settings, lines and families`.

---

# PART D2 — `retail` (stores and CEDIS: RET)

Spec WP-D2. Tasks D2-01 … D2-10 are **Lane 0**. Three tasks (D2-11, D2-12, D2-13) are SVC-lane core changes because presentation stock, fresh ordering, the store calendar and promo build change the recommended quantity (RD6); D2-18 is a core fix no work package owned (RD12).

## Task D2-01: LANE 0 — `retail/newsvendor.py` fresh-food ordering

**Lane:** L0 · **Effort:** S · **Covers:** RET-13 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/__init__.py` (docstring only), `retail/newsvendor.py`; Test `ForecastingCore/tests/test_retail_newsvendor.py`.

**Interfaces (produces):**
```python
def critical_ratio(*, margin: float, waste_cost: float) -> float          # cu/(cu+co); 0 < CR < 1 else ValueError
def weekday_factors(daily_sales: Sequence[tuple[date, float]]) -> list[float]   # Mon..Sun, mean 1.0; flat 1.0 when < 14 days
@dataclass(frozen=True) class FreshOrder: quantity: float; mean: float; sd: float; z: float; critical_ratio: float; days_covered: int
def fresh_order_quantity(*, base_mean: float, base_sd: float, factors: Sequence[float], start_weekday: int,
                         days_covered: int, critical_ratio: float, usable_on_hand: float = 0.0,
                         shelf_life_days: int | None = None) -> FreshOrder
def empirical_quantile_order(samples: Sequence[float], critical_ratio: float, *, usable_on_hand: float = 0.0) -> float
def waste_and_availability(*, received: float, sold: float, days: int, stockout_days: int) -> tuple[float, float]
```
**Behaviour (RD9).** `CR = cu/(cu+co)`: `cu` = margin lost per missed unit, `co` = cost of an unsold unit net of salvage plus handling (spec: margin 30 %, waste 70 % ⇒ **CR 0.30**, the order is the 0.30-quantile of demand). `fresh_order_quantity`: `days = min(days_covered, shelf_life_days)`; per covered day `d` (weekday `(start + d) mod 7`): mean `base_mean × f`, sd `base_sd × f`; the covered demand has `mean = Σ`, `sd = sqrt(Σ sd_d²)`; `Q = mean + z(CR) × sd`, floored at 0; `quantity = max(0, Q − usable_on_hand)` (rounding to pack is the caller's, never here). `empirical_quantile_order` uses the linear-interpolation quantile at `CR`. `waste = (received − sold)/received`, `availability = 1 − stockout_days/days`.

- [ ] **1. Failing tests:** `test_critical_ratio`: `(margin 0.30, waste_cost 0.70) = 0.30`; `(0.5, 0.5) = 0.5`; 0 or negative raises. `test_normal_quantile_order`: mean 100, sd 20 via `days_covered=1`, factor 1 ⇒ Q = 100 + z(0.30)×20 = **89.511990** (z = −0.524401). `test_weekday_factors`: two weeks of `[40,45,45,50,60,70,40]` ⇒ `[0.8,0.9,0.9,1.0,1.2,1.4,0.8]`; 10 days ⇒ all 1.0. `test_friday_cover_three_days`: base mean 50, sd 10, factors above, `start_weekday=4` (Friday), 3 days, CR 0.30, usable 20 ⇒ mean **170**, sd **20.099751**, Q **159.459680**, quantity **139.459680**. `test_shelf_life_caps_days`: `shelf_life_days=2` ⇒ days 2, mean 130, sd 18.439089, Q ≈ **120.3307** (±1e-3). `test_empirical_quantile`: samples `[80,90,100,110,120]`, CR 0.30 ⇒ **92.0**. `test_waste_and_availability`: received 100, sold 88 ⇒ waste 0.12; 28 days with 2 stockout days ⇒ availability 0.928571.
- [ ] **2. Run** `ET tests/test_retail_newsvendor.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): newsvendor order quantity for fresh items`.

## Task D2-02: LANE 0 — presentation stock, store delivery calendar, new-store forecast

**Lane:** L0 · **Effort:** M · **Covers:** RET-05, RET-21, RET-04, RET-23 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/presentation.py`, `retail/delivery_calendar.py`, `retail/new_store.py`; Test `ForecastingCore/tests/test_retail_store_policy.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class UpTo: level: float; capped: bool; floor_applied: bool; display_exceeds_shelf: bool
def order_up_to(*, safety_stock: float, cycle_stock: float, display_min: float = 0.0, shelf_max: float | None = None,
                backroom_max: float | None = None, promo_display: float = 0.0, in_promo: bool = False) -> UpTo
def deliveries(start: date, delivery_weekdays: Iterable[int], holidays: Collection[date], n: int) -> list[date]
def next_delivery(on_or_after: date, delivery_weekdays, holidays) -> date
def review_period_days(delivery_date: date, delivery_weekdays, holidays) -> int
def order_to_delivery(order_date: date, *, lead_days: int, delivery_weekdays, holidays) -> date
def clone_forecast(reference_weekly: Sequence[float], *, scale_factor: float) -> float
def initial_fill(display_min: float, weekly_forecast: float, *, weeks: float = 2.0) -> float
def blended_forecast(clone: float, own_weekly_avg: float, own_weeks: int, *, ramp_weeks: int = 8) -> float
```
**Behaviour.** `order_up_to`: `base = max(ss + cycle, display_min)`; `cap = shelf_max + (backroom_max or 0)` when `shelf_max` is given (None ⇒ no cap); `level = min(base, cap)`, `capped = base > cap`; if `display_min > shelf_max` the shelf wins and `display_exceeds_shelf=True`; promo display stock is added **after** the cap and only when `in_promo`: `level += promo_display`. A nominal delivery on a holiday moves to the next non-holiday day (duplicates collapse); `review_period_days = next delivery − this delivery`; `order_to_delivery` = first delivery on/after `order_date + lead_days`. `blended_forecast = (1−w)·clone + w·own` with `w = min(1, own_weeks/ramp_weeks)`.

- [ ] **1. Failing tests:** `test_up_to_floor_and_cap`: ss 12 + cycle 18 = 30, display_min 36, shelf 40, backroom 10 ⇒ **36** (floor applied); ss+cycle 60 ⇒ **50**, `capped`; promo window with display 24 ⇒ 36+24 = **60**; capped case + promo ⇒ 50+24 = **74**. `test_convenience_no_backroom`: shelf 40, backroom 0, ss+cycle 60 ⇒ **40**. `test_display_exceeds_shelf`: shelf 30, display_min 36 ⇒ level 30, flag true. `test_no_shelf_no_cap`. `test_deliveries_mon_thu`: from Monday 2027-01-04 ⇒ `[01-04, 01-07, 01-11, 01-14]`; `review_period_days` at 01-04 = **3**, at 01-07 = **4**. `test_holiday_shifts_delivery`: holiday 2027-01-07 ⇒ `[01-04, 01-08, 01-11]`; review at 01-04 = **4**, at 01-08 = **3**. `test_order_to_delivery`: order Friday 2027-01-08, lead 1, Mon/Thu ⇒ **2027-01-11**. `test_new_store`: references `[100,140]`, scale 0.5 ⇒ **60.0**; `initial_fill(24, 60) = 144.0`; own average 80 after 4 weeks ⇒ **70.0**; 8 weeks ⇒ 80.0; 0 weeks ⇒ 60.0.
- [ ] **2. Run** `ET tests/test_retail_store_policy.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): presentation stock, store delivery calendar and new-store forecast`.

## Task D2-03: LANE 0 — `drp/netting.py` time-phased network requirements

**Lane:** L0 · **Effort:** M · **Covers:** RET-07, DIS-21, RET-06 (split) (maths) · **Depends on:** D1-03 (imports `forecasting_core.mrp.netting.net_item` and `ItemInput`) · **Existing files touched:** none

**Files:** Create `forecasting_core/drp/__init__.py` (docstring only), `drp/netting.py`; Test `ForecastingCore/tests/test_drp_netting.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class StoreNeed: location: str; item: str; period: int; qty: float
@dataclass(frozen=True) class LateNeed: location: str; item: str; period: int; qty: float; late_by_periods: int
@dataclass(frozen=True) class DrpPeg: location: str; store_period: int; qty: float
def split_by_supply(needs: Sequence[StoreNeed], direct: Collection[tuple[str, str]]) -> tuple[list[StoreNeed], list[StoreNeed]]  # via_cedis, direct (DSD)
def offset_needs(needs: Sequence[StoreNeed], lane_lead_periods: Mapping[str, int], *, periods: int
                 ) -> tuple[list[float], dict[int, list[DrpPeg]], list[LateNeed]]
@dataclass class DrpPlan: gross: list[float]; plan: ItemPlan; late: list[LateNeed]
def run_drp(needs: Sequence[StoreNeed], lane_lead_periods: Mapping[str, int], cedis: ItemInput, *, periods: int) -> DrpPlan
```
**Behaviour.** A store need at period `t` with lane lead `L` is a CEDIS gross requirement at `t − L`; if `t − L < 1` the quantity is added at period **1** and reported as `LateNeed(late_by = 1 − (t − L))`. Gross lines inside a period are ordered by location code for FIFO pegging. `run_drp` calls `net_item` for the CEDIS with that gross as an extra independent line and its own `scheduled_receipts` (open POs), so a CEDIS PO is net of CEDIS stock and open POs; pegs carry `(store, store period, qty)`. DSD pairs never reach the CEDIS.

- [ ] **1. Failing tests:** fixture — stores S1 `{2:30, 4:30, 6:30}`, S2 `{3:40, 5:40}`, S3 `{1:10, 4:10}`, lanes S1 1, S2 1, S3 2 periods, 6 periods.
  - `test_offset_gross`: CEDIS gross **`[40,50,30,40,30,0]`** (S3's period-1 need is late by 2 and lands in period 1: S1 30 + S3 10).
  - `test_late_need_reported`: `[LateNeed(S3, period 1, 10, late_by 2)]`.
  - `test_cedis_po_net_of_stock`: CEDIS on hand 60, supplier LT 2, lot-for-lot ⇒ planned receipts `[0,30,30,40,30,0]`, releases at periods `0` (late), 1, 2, 3; first order `late=True`.
  - `test_open_po_reduces_orders`: scheduled `{2:30}` ⇒ planned receipts `[0,0,30,40,30,0]` (period-2 order disappears).
  - `test_pegs_trace_to_stores`: the period-2 order (30) pegs `S2: store period 3, 20` and `S3: store period 4, 10`.
  - `test_dsd_pairs_excluded`: `direct={("S2","X")}` removes S2's needs from CEDIS gross.
  - `test_ten_stores_aggregate_by_week` (10 stores with equal needs of 5 at period 4 and lane 1 ⇒ gross 50 at period 3).
- [ ] **2. Run** `ET tests/test_drp_netting.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(drp): network requirements offset by lane lead time with pegging`.

## Task D2-04: LANE 0 — `retail/allocation.py` shortage and launch allocation

**Lane:** L0 · **Effort:** S · **Covers:** RET-08 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/allocation.py`; Test `ForecastingCore/tests/test_retail_allocation.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class StoreClaim: store: str; need: float; min_gap: float     # need includes the presentation gap
@dataclass class Allocation: units: dict[str, float]; unallocated: float
def allocate_shortage(available: float, claims: Sequence[StoreClaim], *, multiple: int = 1) -> Allocation
def launch_split(total: float, shares: Mapping[str, float], *, multiple: int = 1) -> Allocation
```
**Behaviour.** Work in packs of `multiple` (`available_packs = floor(available/multiple)`, claims converted by `ceil`). Step 1: fill presentation minimum gaps; if packs are fewer than the gaps, scale gaps proportionally. Step 2: the remainder is split by **residual need** (`need − min_gap`). Integer packs by largest remainder, ties by larger residual need then store code; no store receives more than its need; leftovers are `unallocated`. `launch_split`: proportional to `shares` (normalised), largest remainder.

- [ ] **1. Failing tests:** claims A (need 80, min 20), B (50, 10), C (30, 10). `test_shortage_100_of_160`: **A 50, B 30, C 20** (min gaps 40, remaining 60 by residual 60/40/20 ⇒ 30/20/10). `test_scarcity_30_scales_minimums`: **A 15, B 8, C 7** (raw 15/7.5/7.5; the odd unit goes to B, the larger need). `test_packs_of_6`: available 100 ⇒ 16 packs: **A 48, B 30, C 18, unallocated 4**. `test_abundance_caps_at_need`: available 500 ⇒ A 80, B 50, C 30, unallocated 340. `test_launch_split`: 100 with `{A .5, B .3, C .2}` ⇒ 50/30/20; 101 ⇒ **A 51**, 30, 20; shares `{A 5, B 3, C 2}` normalised the same.
- [ ] **2. Run** `ET tests/test_retail_allocation.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): fair-share shortage allocation and launch split`.

## Task D2-05: LANE 0 — `retail/phantom.py` phantom-inventory detector

**Lane:** L0 · **Effort:** S · **Covers:** RET-11 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/phantom.py`; Test `ForecastingCore/tests/test_retail_phantom.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class PhantomRow: sku: str; location: str; stock: float; unit_cost: float
                                          rate_per_day: float; days_since_sale: float   # days counted only while stock > 0
@dataclass(frozen=True) class PhantomCandidate: sku: str; location: str; probability: float; value_at_risk: float; threshold_days: float
def phantom_probability(rate_per_day: float, days_since_sale: float) -> float             # 1 − exp(−rate·days)
def detect_phantoms(rows: Sequence[PhantomRow], *, min_rate: float = 0.5, gap_multiple: float = 3.0) -> list[PhantomCandidate]
```
**Behaviour.** A row is a candidate when `stock > 0`, `rate_per_day ≥ min_rate` and `days_since_sale > gap_multiple / rate_per_day` (strictly). `probability = 1 − e^(−rate × days)`; at exactly `3/rate` it is 0.950213. `value_at_risk = probability × stock × unit_cost`; output sorted by value descending.

- [ ] **1. Failing tests:** `test_probability`: `(0.8, 5.0)` ⇒ **0.981684**; `(rate, 3/rate)` ⇒ **0.950213**. `test_detect_and_rank`: row1 rate 0.8, days 5, stock 10, cost 20 (threshold 3.75) ⇒ value **196.337**; row2 rate 2.0, days 2.0, stock 3, cost 5 (threshold 1.5) ⇒ **14.725**; order `[row1, row2]`. `test_exclusions`: rate 0.4 (below `min_rate`); stock 0; days 3.0 (< 3.75); days exactly 3.75 (not strictly greater). `test_thresholds_are_parameters`: `min_rate=0.3, gap_multiple=2` includes the rate-0.4 row when days > 5.0.
- [ ] **2. Run** `ET tests/test_retail_phantom.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): phantom-inventory detector`.

## Task D2-06: LANE 0 — `retail/promo_orders.py` promo build and post-promo dip

**Lane:** L0 · **Effort:** S · **Covers:** RET-10 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/promo_orders.py`; Test `ForecastingCore/tests/test_retail_promo_orders.py`.

**Interfaces (produces):**
```python
def promo_daily_demand(base_per_day: float, *, start: date, end: date, uplift_pct: float,
                       dip_days: int = 0, dip_pct: float = 0.0, horizon_end: date | None = None) -> dict[date, float]
def arrival_deadline(start: date, review_period_days: int) -> date            # start − R
def promo_extra_cover(base_per_day: float, demand: Mapping[date, float], *, start: date, days: int) -> float
@dataclass(frozen=True) class Leftover: leftover: float; shortfall: float; on: date
def projected_leftover(stock_at_start: float, demand: Mapping[date, float]) -> Leftover
```
**Behaviour.** Promo days (`start ≤ d ≤ end`) demand `base × (1 + uplift/100)`; the `dip_days` after `end` demand `base × (1 − dip_pct/100)`. `arrival_deadline` = `start − R` ("arrives ≥ 1 R before start"). `promo_extra_cover` = Σ over `days` from `start` of `(demand_d − base)`. Leftover is stock minus total demand through the last modelled day, floored at 0 with the shortfall reported.

- [ ] **1. Failing tests:** base 10/day, promo 2027-03-01 … 2027-03-14, uplift 80, dip 7 days at 15 %. `test_profile_totals`: promo days 18/day = **252**, dip days (03-15 … 03-21) 8.5/day = **59.5**, outside = base. `test_arrival_deadline`: R = 4 ⇒ **2027-02-25**. `test_extra_cover`: `days=4` ⇒ 4×8 = **32.0**. `test_leftover`: stock 400 ⇒ leftover **88.5** on 03-21; stock 300 ⇒ leftover 0, shortfall **11.5**.
- [ ] **2. Run** `ET tests/test_retail_promo_orders.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): promo build, post-promo dip and leftover projection`.

## Task D2-07: LANE 0 — `retail/fashion.py` broken sizes and markdown ladder

**Lane:** L0 · **Effort:** S · **Covers:** RET-15 (broken-size detection), RET-17 (maths) · **Depends on:** nothing · **Existing files touched:** none

Size-curve learning and the largest-remainder split are Wave C15 (`policy/size_curve.py`: `learn_curve`, `split_by_curve`, `category_curve`) and C37; this task does not repeat them (RD17).

**Files:** Create `forecasting_core/retail/fashion.py`; Test `ForecastingCore/tests/test_retail_fashion.py`.

**Interfaces (produces):**
```python
def broken_size(stock_by_size: Mapping[str, float], core_sizes: Collection[str], *, season_left_pct: float,
                min_core_zero: int = 2, min_season_left: float = 0.30) -> bool
@dataclass(frozen=True) class MarkdownDecision: apply: bool; step: float | None; price: float | None; reason: str
def markdown_step(*, weeks_of_supply: float, weeks_left: float, price: float, cost: float, min_margin_pct: float,
                  applied_step: float = 0.0, steps: Sequence[float] = (0.10, 0.20, 0.30, 0.50)) -> MarkdownDecision
```
**Behaviour.** `broken_size`: true when at least `min_core_zero` core sizes are at 0 **and** `season_left_pct ≥ min_season_left`. `markdown_step`: triggered when `weeks_of_supply > weeks_left`; the next step is the smallest `step > applied_step` whose price `price × (1 − step)` is at least `cost × (1 + min_margin_pct/100)`; none ⇒ `apply=False, reason="min_margin"`; not triggered ⇒ `reason="no_need"`.

- [ ] **1. Failing tests:** `test_broken_size`: stock `{S0, M0, L5, XL2, XXL0}`, core `{S,M,L,XL}`: season left 0.45 ⇒ True; 0.20 ⇒ False; only one core zero ⇒ False. `test_markdown_ladder`: price 100, cost 55, min margin 10 % (floor 60.50): WOS 8 > left 5, applied 0 ⇒ step 0.10, price **90.0**; applied 0.30 ⇒ the next step 0.50 gives 50 < 60.50 ⇒ `apply=False, reason="min_margin"`; WOS 4 ≤ left 5 ⇒ `no_need`. `test_ladder_skips_steps_below_applied`.
- [ ] **2. Run** `ET tests/test_retail_fashion.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): broken-size detection and markdown ladder`.

## Task D2-08: LANE 0 — lateral rebalancing, pharmacy return window, generic substitution

**Lane:** L0 · **Effort:** S · **Covers:** RET-24, RET-18 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/rebalance.py`, `retail/pharmacy.py`; Test `ForecastingCore/tests/test_retail_rebalance_pharmacy.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class Lane: per_unit: float; fixed: float = 0.0; assumed: bool = False
@dataclass(frozen=True) class Proposal: from_location: str; to_location: str; qty: float; transfer_cost: float; margin_at_risk: float; assumed_lane: bool
def rebalance(excess: Mapping[str, float], shortage: Mapping[str, float], *, unit_margin: float,
              lanes: Mapping[tuple[str, str], Lane]) -> list[Proposal]
@dataclass(frozen=True) class RtvLot: lot: str; qty: float; days_to_expiry: int
@dataclass(frozen=True) class RtvSuggestion: lot: str; qty_to_return: float; days_to_expiry: int
def rtv_candidates(lots: Sequence[RtvLot], *, window_days: int, daily_rate: float) -> list[RtvSuggestion]
def redistribute_demand(rates: Mapping[str, float], in_stock: Mapping[str, bool], *, transfer_rate: float) -> dict[str, float]
```
**Behaviour.** `rebalance`: for each shortage location, donors are taken by lowest `per_unit` lane cost; `qty = min(excess, shortage)`; `transfer_cost = fixed + per_unit × qty`; `margin_at_risk = qty × unit_margin`; propose only when `transfer_cost < margin_at_risk`; a lane marked `assumed` carries `assumed_lane=True` (the default 1-day free lane stays labelled). `rtv_candidates`: lots with `0 ≤ days_to_expiry ≤ window_days`; `qty_to_return = max(0, qty − daily_rate × days_to_expiry)`; expired lots (`< 0`) are excluded (write-off, not RTV). `redistribute_demand`: demand of an out-of-stock item × `transfer_rate` moves to the in-stock items of the group in proportion to their own rates; the out-of-stock item is omitted from the result.

- [ ] **1. Failing tests:** `test_rebalance_proposed`: A excess 40, B shortage 25, margin 3.0, lane A→B `per_unit 0.5, fixed 20` ⇒ qty **25**, cost **32.5**, margin at risk **75.0**; fixed 80 ⇒ cost 92.5 ⇒ no proposal; assumed lane is flagged. `test_rebalance_prefers_cheaper_donor`. `test_rtv_window`: lot L1 120 units, 60 days, rate 0.5/day, window 90 ⇒ sells 30, return **90**; lot at 120 days ⇒ none; lot at −5 days ⇒ none. `test_substitution`: A 4/day out of stock, B 6, C 2, transfer 0.5 ⇒ **{B: 7.5, C: 2.5}**; nothing out of stock ⇒ rates unchanged.
- [ ] **2. Run** `ET tests/test_retail_rebalance_pharmacy.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): lateral rebalancing, pharmacy return window and generic substitution`.

## Task D2-09: LANE 0 — `kpis/retail.py` store KPIs

**Lane:** L0 · **Effort:** S · **Covers:** RET-25 (formulas) · **Depends on:** D1-09 (imports `kpis.common`) · **Existing files touched:** none

**Files:** Create `forecasting_core/kpis/retail.py`; Test `ForecastingCore/tests/test_kpis_retail.py`.

**Interfaces (produces):**
```python
def on_shelf_availability(store_days_with_stock: int, ranged_store_days: int) -> float | None
def waste_pct(writeoffs_at_cost: float, sales_at_cost: float) -> float | None
def shrink_breakdown(writeoffs_by_reason: Mapping[str, float], sales_at_cost: float) -> dict[str, float | None]   # per reason + "total"
def cedis_fill_rate(shipped_units: float, requested_units: float) -> float | None
@dataclass(frozen=True) class CategoryRow: category: str; sales: float; cogs: float; opening_inventory: float; closing_inventory: float
def gmroi_by_category(rows: Sequence[CategoryRow], *, periods_per_year: float = 1.0) -> dict[str, float | None]
```
- [ ] **1. Failing tests:** `on_shelf_availability(24, 30) = 0.80` (3 SKUs × 10 days = 30 ranged store-days, 6 without stock); `waste_pct(1200, 60000) = 0.02`; `shrink_breakdown({"theft_unknown": 300, "damaged": 500, "expiry": 400}, 60000)` ⇒ 0.005, 0.008333, 0.006667 and `total` 0.02; `cedis_fill_rate(930, 1000) = 0.93`; `gmroi_by_category`: sales 500,000, COGS 300,000, inventory 90,000 → 110,000 ⇒ gross margin 200,000 / average 100,000 = **2.0**, annualised with 4 periods ⇒ 8.0; zero denominators ⇒ `None`.
- [ ] **2. Run** `ET tests/test_kpis_retail.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(kpis): store KPIs`.

## Task D2-10: LANE 0 — `retail` module tables (DDL only, no manifest)

**Lane:** L0 · **Effort:** S · **Covers:** table homes for RET-03/08/11/15/17/23 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/retail/__init__.py` (docstring only), `backend/modules/retail/migrations.py`; Test `backend/tests/test_retail_ddl.py`.

**Tables (`retail_`, tenant-scoped as in D1-10):** `retail_settings` (PK tenant; `edit_reason_pct` 50, `phantom_min_rate` 0.5, `phantom_gap_multiple` 3.0, `substitution_transfer_pct` 50, `new_store_ramp_weeks` 8, `source` columns) · `retail_assortment` (E22: `item_code, location, ranged, valid_from, valid_to, facings, planogram_code, source`; PK `(tenant, item_code, location, valid_from)`) · `retail_store_params` (`location` PK: `cage_m3`, `reference_locations TEXT[]`, `scale_factor`, `open_date`) · `retail_phantom_candidates` (`sku, location, probability, value_at_risk, status` in `open|count_requested|confirmed_ok|dismissed`, `detected_on`) · `retail_allocations` + `retail_allocation_lines` · `retail_launches` · `retail_markdowns` (`sku, from_price, to_price, step, status` `suggested|approved|rejected`) · `retail_size_curves` (`scope`, `style_or_category`, `size`, `share`) · `retail_rtv_suggestions` · `retail_store_order_edits` (`location, sku, suggested_qty, edited_qty, reason, edited_by, edited_at`) · `retail_season_calendar` (`category, season_start, season_end`).

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped`, `test_ddl_is_idempotent`, `test_no_core_table_altered`, `test_assortment_pk_allows_two_validity_windows`, `test_loader_still_lists_three_modules`.
- [ ] **2. Run** `BT tests/test_retail_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): module tables (migrations only, not yet registered)`.

## Task D2-11: Core — presentation floor, order-up-to cap, promo display stock

**Lane:** SVC · **Effort:** M · **Covers:** RET-05, RET-21 (core effect) · **Depends on:** B 37, 43; C22, C45; D2-02

**Files:** Modify `backend/inventory/service.py` (the order-up-to level of a store row = `order_up_to(...)` with `display_min_qty`, `max_qty` (shelf), `backroom_max_qty` from `ParamResolver`; promo display quantity from the planned promotion's `display` mechanic at that location), `backend/planning/resolver.py` (register `max_qty`, `backroom_max_qty` as resolver parameters if Task 37 did not; additive). Test `backend/tests/test_status_presentation.py`.

**Behaviour.** Rows with no presentation parameter keep today's arithmetic. A store row with `display_min_qty 36`, `max_qty 40`, `backroom_max_qty 10` and SS+cycle = 30 ⇒ target 36; SS+cycle 60 ⇒ target capped at 50 and reason `capped_by_shelf` in "Ver por qué"; an active `display` promo of 24 adds 24 only inside its window; the convenience overlay (`backroom_max_qty 0`) caps at the shelf. Source labels (`user|file|preset|default`) shown per parameter.

**Golden:** identical for every existing fixture (none sets these parameters); new fixture **F-retail**.

- [ ] **1. Failing tests:** `test_floor_raises_target_to_display_min`, `test_cap_limits_target_and_says_why`, `test_promo_display_only_inside_window`, `test_convenience_backroom_zero`, `test_rows_without_params_unchanged` (golden), `test_param_change_makes_status_stale`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): presentation minimum, shelf cap and promo display in store order-up-to`.

## Task D2-12: Core — fresh daily ordering and store review calendar

**Lane:** SVC · **Effort:** M · **Covers:** RET-13, RET-04 (core effect) · **Depends on:** B 16, 42, 43; C22, C26, C27, C45; D2-01, D2-02, D2-11

**Files:** Modify `backend/inventory/service.py` (store rows: review period from `review_period_days(delivery date, delivery weekdays, holidays)` (E16 `delivery_weekdays`, Task 42 holidays); order only on `order_weekdays`; items with `shelf_life_days ≤ 7` and a resolved review period of 1 day use `fresh_order_quantity`), Test `backend/tests/test_status_fresh_calendar.py`.

**Behaviour (RD9).** Daily ordering is `review_period_days = 1` (the E08 column; no separate `order_frequency` column). Fresh rows: `CR = margin/(margin + waste_cost)` with `margin = (price − cost)/price` and `waste_cost = cost/price` (salvage 0 unless set), defaults margin 0.30† from the `grocery_fresh` overlay (source `preset`); demand by covered day from `weekday_factors` of the store's own sales (flat with < 14 days) and the store series σ (C43); days covered = days to the next delivery capped by shelf life; the quantity is rounded **up** to pack by the existing rounding. Calendar: a store delivered Mon/Thu gets R = 3 or 4 by day; off an order day the row shows `order_today=false`, `next_order_date`, and recommended quantity 0 with reason `not_order_day` (new additive fields). Holidays shift deliveries.

**Golden:** identical for rows without delivery weekdays/fresh items; F-retail gains the cases.

- [ ] **1. Failing tests:** `test_fresh_item_friday_order_is_thirtieth_percentile` (D2-01 fixture ⇒ 139.459680 ⇒ **140**), `test_shelf_life_caps_cover`, `test_mon_thu_review_periods_3_and_4`, `test_holiday_shifts_review_period`, `test_not_order_day_row_has_zero_and_next_order_date`, `test_rows_without_calendar_unchanged` (golden), `test_calendar_change_makes_status_stale`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): fresh newsvendor ordering and store delivery calendar in status`.

## Task D2-13: Core — promo build and post-promo dip in store orders

**Lane:** SVC · **Effort:** M · **Covers:** RET-10 · **Depends on:** B 41, 43; C26, C27, C45; D2-02, D2-06, D2-12

**Files:** Modify `backend/inventory/service.py` (a store row's target stock before a planned promotion adds `promo_extra_cover` for the days until the next delivery after the start; the order must arrive by `arrival_deadline`; the dip days after the promotion lower the demand rate by the resolved `post_promo_dip_pct`/`post_promo_dip_days` (preset 15 %/7 d†, or learned when ≥ 3 past promos); a "leftover at end of promotion" projection is added to the explanation). Test `backend/tests/test_status_promo_build.py`.

**Behaviour.** Uses C26's promo features (uplift learned or planned). Without a planned promo nothing changes. Provenance: `promo_build: {uplift, start, arrive_by, extra_cover}`.

**Golden:** identical (no existing fixture has a planned promotion at a store: assert); F-retail gains it.

- [ ] **1. Failing tests:** `test_order_arrives_at_least_one_review_before_start` (R 4 ⇒ arrive by 2027-02-25), `test_extra_cover_32_units_for_four_days`, `test_post_promo_dip_lowers_rate_for_seven_days`, `test_no_promo_no_change` (golden), `test_leftover_projection_in_explanation` (stock 400 ⇒ 88.5).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): promotion build and post-promotion dip in store orders`.

## Task D2-14: Module `retail` — manifest, settings, ranging (E22), daily job

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-03, RET-05 (E22 routing) · **Depends on:** B 14, 45, 47; DI-02 (`daily_jobs`); D2-10

**Files:** Create `backend/modules/retail/manifest.py` (`key="retail"`, `route="/tiendas"`, `order=50`, `contract_entities` for E22, `status_input_tables=("retail_assortment","retail_settings")`, `daily_jobs`), `api.py` (tag `retail`; `GET/PUT /retail/settings` admin; assortment CRUD analyst+; `POST /retail/assortment/upload`), `settings.py`, `apply_assortment.py`, `ranging.py`, `jobs.py`; Modify `backend/api/public_surface.py`, `backend/tests/test_module_manifests.py` (module list gains `retail`), `translations.ts` (`modules.retail.*`, es/en/pt), `lib/api.ts`. Test `backend/tests/test_module_retail_base.py`.

**Behaviour.** E22 rows are stored in `retail_assortment`; `presentation_min_qty` and `shelf_capacity_qty` are routed to E08 `display_min_qty` / `max_qty` through the Task 14 E08 writer with source `file`. `ranged=false` (or outside its validity) ⇒ `planning_status='not_stocked'` through the E08 writer (no store forecast, no DRP need); delisted ⇒ `do_not_reorder` and a **transfer-back suggestion** (stock to the parent location) listed by `GET /retail/assortment/delisted`. A listing from 2027-01-10 for stores 1–5: on that date the `daily_job` flips status to `plan` and the initial fill (display min) appears as the store's need. The job is idempotent and logs per tenant.

**Golden:** module OFF ⇒ identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing`, `test_toggle_off_on_keeps_data`, `test_e22_routes_display_min_and_shelf_to_e08_with_source_file`, `test_not_ranged_item_has_no_signal_at_store`, `test_listing_effective_date_flips_status_via_daily_job` (time frozen with `planning/clock.py`; 2027-01-10 ⇒ `plan` and initial fill = display min), `test_delisted_item_gets_transfer_back_suggestion`, `test_settings_admin_only`, `test_assortment_write_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_retail_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(retail): module manifest, settings and store ranging`.

## Task D2-15: DRP trace, DSD check, store needs

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-07 (module side), RET-06 · **Depends on:** B 16, 41, 46; C20; D2-03, D2-14, DI-01

**Files:** Create `backend/modules/retail/drp.py`; Modify `api.py` (`GET /retail/cedis/requirements?weeks=`, `GET /retail/cedis/po-lines/{id}/trace`, `GET /retail/dsd/check`). Test `backend/tests/test_retail_drp.py`.

**Behaviour.** Reads the `children` DemandLines (DI-01, with their pegs) and the CEDIS recommendation: weekly CEDIS requirement with the contributing stores; a CEDIS PO line traces to store needs (store, delivery date, quantity); the DSD check lists items×stores supplied `buy` at the store (supplier ship-to the store) and asserts the CEDIS has no requirement for them (warnings otherwise). Nothing is written.

- [ ] **1. Failing tests:** `test_ten_stores_needs_aggregate_to_cedis_week` (10 stores × 5 at period 4, lane 1 ⇒ CEDIS 50 at period 3), `test_po_line_traces_to_store_needs` (the D2-03 fixture: period-2 order ⇒ `S2 20 + S3 10`), `test_dsd_item_has_no_cedis_requirement`, `test_dsd_check_warns_when_cedis_requires_a_dsd_item`, `test_routes_read_only_for_viewer`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): CEDIS requirement trace and DSD check`.

## Task D2-16: Push allocation, new-store source, lateral rebalancing

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-08, RET-23, RET-24 · **Depends on:** B 16, 41; C20, C26, C27; D2-02, D2-04, D2-08, D2-14

**Files:** Create `backend/modules/retail/allocation.py`, `new_store.py`, `rebalance.py`; Modify `manifest.py` (`demand_sources=(NewStoreDemand(),)`), `api.py` (`POST /retail/allocations/preview|apply`, `POST /retail/launches`, `GET /retail/rebalance`, `GET/PUT /retail/stores/{loc}/params`). Test `backend/tests/test_retail_allocation_service.py`.

**Behaviour.** *Allocation:* CEDIS available (Task 44 buckets) vs store claims (need and presentation gap from status); preview shows the D2-04 split; **apply** creates one transfer proposal per store through the core transfer writer (explicit, audited). *Launch:* a quantity split by store share or by the stores listed in `retail_assortment`; initial fill after ranging. *New store:* `retail_store_params` (reference stores, `scale_factor`, `open_date`); the `NewStoreDemand` source emits the blended forecast for item×store pairs with < 8 weeks of own history and drops the statistical forecast of those pairs through the counted-once hook (flow `forecast`); initial fill = display min + 2 weeks. *Rebalancing:* donors with excess vs receivers with shortage inside the horizon, lanes from `lane_for` (assumed lanes flagged `default`), proposals only when cost < margin at risk.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_cedis_100_stores_160_split_50_30_20` (and apply creates three transfer rows), `test_launch_split_101_gives_51_30_20`, `test_new_store_forecast_60_then_blend_70_at_week_4`, `test_new_store_initial_fill_144`, `test_statistical_forecast_dropped_for_new_store_pairs`, `test_rebalance_cost_below_margin_only`, `test_assumed_lane_is_labelled`, `test_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(retail): push allocation, launch fill, new-store forecast and rebalancing`.

## Task D2-17: Phantom-inventory detector and count tasks

**Lane:** RETAIL · **Effort:** S · **Covers:** RET-11 · **Depends on:** B 17; C26, C27; DI-02; D2-05, D2-14

**Files:** Create `backend/modules/retail/phantom.py`; Modify `jobs.py` (daily), `api.py` (`GET /retail/phantom`, `POST /retail/phantom/{id}/count-task`, `POST /retail/phantom/{id}/dismiss`). Test `backend/tests/test_retail_phantom_service.py`.

**Behaviour.** Daily job per store: `rate_per_day` = mean sales per in-stock day over the last 28 days (stock history, Task 17), `days_since_sale` counted over in-stock days; candidates via `detect_phantoms` with the tenant thresholds (0.5, 3×) stored as `retail_phantom_candidates`. `count-task` creates a count task through the core `stock_count_service` (explicit, audited); a count that matches ⇒ `confirmed_ok` (suppressed 30 days). Presets: on for `retail`, off otherwise (module on is the switch).

- [ ] **1. Failing tests:** `test_candidate_probability_and_value` (rate 0.8, 5 days, stock 10, cost 20 ⇒ 0.981684 / 196.337), `test_days_without_stock_do_not_count`, `test_count_task_created_through_core_writer`, `test_matching_count_suppresses_for_30_days`, `test_thresholds_from_settings`, `test_count_task_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): phantom-inventory candidates and count tasks`.

## Task D2-18: Core — shrink reasons and learned shrink flow

**Lane:** SVC · **Effort:** S · **Covers:** RET-12 · **Depends on:** B 40; C45

**Files:** Modify `backend/inventory/shrinkage_service.py` (reasons add `theft_unknown`, `markdown_waste`, `damaged_customer` next to breakage/expiry/self_consumption/gift), the adjustment dialogs' reason lists in `Frontend/src/components/inventory/` and `translations.ts` (es/en/pt); Create `backend/planning/sources/shrink.py` (core source, flow `shrink`). Test `backend/tests/test_shrink_flow.py`.

**Behaviour.** Shrink rate per item×location = write-off units ÷ sales units over the last 180 days (needs ≥ 3 events, else none), added to demand as `rate × sales rate` with source `learned` and the reason split in "Ver por qué". Item×location pairs without events are untouched.

**Golden:** identical (F1–F3 have no shrink events: assert); F-retail gains a case.

- [ ] **1. Failing tests:** `test_new_reasons_accepted` (API + labels in three languages), `test_learned_shrink_rate_3_33_percent` (sales 900, write-offs 30 ⇒ +3.333 % of the sales rate), `test_fewer_than_three_events_no_flow`, `test_no_events_no_change` (golden), `test_shrink_flow_provenance_is_learned`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(planning): shrink reasons including theft/unknown and learned shrink demand`.

## Task D2-19: Season buy (OTB), PO checks and markdown service

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-16, RET-17 · **Depends on:** B 14; C26, C27; D2-07, D2-14, D3-03, DI-07

**Files:** Create `backend/modules/retail/otb.py`, `markdown.py`; Modify `api.py` (`GET /retail/otb?season=`, `POST /retail/po-check`, `GET /retail/markdown/suggestions`, `POST /retail/markdown/{id}/approve|reject`, `GET/PUT /retail/season-calendar`). Test `backend/tests/test_retail_otb_markdown.py`.

**Behaviour.** OTB per category×month = `planned sales + planned end stock + planned markdown − start stock − on order` (D3-03; example 1,000 + 600 + 50 − 700 − 300 = **650**) read from the core `otb_plan` (DI-07); POs consume it by expected invoice month; `po-check` returns warnings with amounts, **never blocks** (owner rule). Markdown suggestions use `markdown_step` with weeks-of-supply from status and `weeks_left` from `retail_season_calendar`; approval writes a core price-list row through the core writer (E24, C26 reads it as a price feature) — explicit, audited (RD4).

- [ ] **1. Failing tests:** `test_otb_650`, `test_po_consumes_otb_by_invoice_month_and_warns_over`, `test_po_check_never_blocks`, `test_markdown_first_step_to_90`, `test_markdown_blocked_at_min_margin`, `test_approval_writes_price_list_through_core`, `test_season_end_from_calendar`, `test_markdown_approve_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): season open-to-buy, PO checks and markdown suggestions`.

## Task D2-20: Size-curve alerts and pharmacy rules

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-15, RET-18 · **Depends on:** B 14; C37, C38; D2-07, D2-08, D2-14

**Files:** Create `backend/modules/retail/sizes.py`, `pharmacy.py`; Modify `api.py` (`GET /retail/size-alerts`, `GET /retail/size-curves`, `GET /retail/pharmacy/rtv`, `POST /retail/pharmacy/rules/apply`, `GET /retail/substitution`), `manifest.py` (`demand_sources` adds `SubstitutionDemand`). Test `backend/tests/test_retail_sizes_pharmacy.py`.

**Behaviour.** *Sizes:* per store × style-colour, `broken_size` from current stock by size (core status/inventory, C37 matrix items) and season left from `retail_season_calendar`; the alert offers a consolidation transfer through the allocation tool; the size curve = C15 `learn_curve` of the store's units with the category curve as prior (`retail_size_curves` holds uploaded overrides; C37 holds the learned ones). *Pharmacy:* RTV suggestions from lots (core lot service) with `suppliers.rtv_window_days` (preset 90†) via `rtv_candidates`; "Aplicar regla farmacia" (admin) creates the controlled-item approval rule through the core `po_approval_service` (RD4); `SubstitutionDemand` moves 50 %† of an out-of-stock item's demand to its `items.substitution_group` peers (D2-08) while it is out of stock.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_broken_size_alert_two_core_sizes_zero_with_45_percent_left`, `test_no_alert_at_20_percent_left`, `test_store_curve_uses_c15_learn_curve_with_category_prior`, `test_rtv_90_units_for_lot_expiring_in_60_days`, `test_expired_lot_not_offered_for_rtv`, `test_controlled_item_rule_created_through_core_and_admin_only`, `test_substitution_moves_demand_b_75_c_25`, `test_substitution_off_when_all_in_stock`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(retail): broken-size alerts, size curves and pharmacy rules`.

## Task D2-21: Store KPIs, roll-cage fill, store order review API, readiness

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-25, RET-26, RET-09 (cage display) · **Depends on:** B 30, 51, 52; C22; D2-09, D2-14

**Files:** Create `backend/modules/retail/kpis.py`, `store_orders.py`, `readiness.py`; Modify `api.py` (`GET /retail/kpis`, `GET /retail/stores/{loc}/orders`, `PUT /retail/stores/{loc}/orders/lines`, `POST /retail/stores/{loc}/orders/submit`, `GET /retail/stores/{loc}/delivery`, `GET /retail/readiness`). Test `backend/tests/test_retail_kpis_orders.py`.

**Behaviour.** KPIs per store and category via D2-09 and D1-09 common formulas (OSA, weeks of supply, sell-through, GMROI, waste, shrink, CEDIS→store fill). Store order review: the manager sees only their location (`warehouse_scope`), edits ± per line; a change above ±`edit_reason_pct` (50 %) needs a reason (`422 reason_required`); edits are stored in `retail_store_order_edits`; **submit** applies the approval rule (Task 52 template: order above 2× suggested ⇒ area manager) and, once approved, the lines become transfer proposals / DSD POs through the core writers. Roll cage: `cages = ceil(Σ qty×unit_volume_m3 / cage_m3)`, `fill = volume / (cages × cage_m3)` (120 u × 0.01 + 60 u × 0.02 = 2.4 m³ in 1.5 m³ cages ⇒ **2 cages, fill 0.80**). Readiness: store calendars set, presentation minimum rule, DSD items marked, reference stores for new stores (spec §8.3).

- [ ] **1. Failing tests:** `test_kpis_reproduce_fixture` (OSA 0.80, GMROI 2.0, waste 0.02), `test_manager_sees_only_own_store`, `test_edit_above_50_percent_requires_reason`, `test_edit_below_threshold_needs_no_reason`, `test_order_above_double_needs_area_manager`, `test_submit_creates_transfer_proposals_after_approval`, `test_cage_fill_two_cages_80_percent`, `test_readiness_items_pending_until_configured`, `test_edit_and_submit_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): store KPIs, store order review and roll-cage fill`.

## Task D2-22: UI — `/tiendas` store order review (phone first)

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-26, RET-04, RET-05 (screens) · **Depends on:** B 51, 52; resp 4, 5; D2-14, D2-21

**Files:** Create `Frontend/src/app/tiendas/page.tsx`, `Frontend/src/components/modules/retail/{StoreOrderReview,OrderLineRow,ReasonSheet,DeliveryCalendarStrip,StorePicker}.tsx`; Modify `translations.ts` (`retail.*`, es/en/pt), `lib/api.ts`. Tests `Frontend/tests/retail_store_order.mjs` (`needsReason(suggested, edited, pct)`, `lineModel`), RESP, `TSC`.

**Behaviour.** Phone: one line per card (item, suggested, ± stepper with 44 px targets, reason sheet above ±50 %), sticky "Enviar" bar, delivery-day strip, one-handed. A 40-line order is approvable in under 2 minutes in the walk-through (DI-06 step). Tablet/desktop: `ResponsiveTable`. Store manager sees only their store; others pick one.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** node test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(retail-ui): store order review for phone, tablet and desktop`.

## Task D2-23: UI — CEDIS, DRP trace, allocation, promos, phantom inventory

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-07, RET-08, RET-10, RET-11, RET-23, RET-24 (screens) · **Depends on:** resp 4, 5; D2-15, 16, 17, 22

**Files:** Create `Frontend/src/components/modules/retail/{CedisView,DrpTrace,AllocationPreview,LaunchDialog,PhantomList,RebalanceList,NewStoreForm}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/retail_cedis.mjs`, RESP, `TSC`.

**Behaviour.** Tabs inside `/tiendas`: CEDIS (weekly requirement with store drill-down), Reparto (allocation preview/apply, launch), Fantasma (candidates with probability and one-click count task), Rebalanceo, Tiendas nuevas. Allocation applies only after a `Dialog` confirmation.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(retail-ui): CEDIS requirements, allocation, phantom inventory and rebalancing`.

## Task D2-24: UI — assortment, OTB, markdown, fashion, pharmacy, KPIs

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-03, RET-15, RET-16, RET-17, RET-18, RET-25 (screens) · **Depends on:** resp 7; D2-19, 20, 21, 22

**Files:** Create `Frontend/src/components/modules/retail/{AssortmentTable,OtbGrid,MarkdownList,SizeAlerts,PharmacyRtv,StoreKpis,SettingsForm}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/retail_otb.mjs` (grid totals), RESP, `TSC`.

**Behaviour.** Assortment upload and editor (effective dates), OTB grid category × month (editable plan, consumed and remaining, warnings never block), markdown suggestions with approve/reject, broken-size alerts, RTV list, KPI dashboard with `ChartFrame` (OSA, GMROI, waste) and "Ver tabla", settings (admin) with "supuesto" labels.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(retail-ui): assortment, open-to-buy, markdown, fashion, pharmacy and KPI screens`.

---

# PART D3 — `distributor` (importer / wholesaler / branch network: DIS)

Spec WP-D3 (DIS-02, 03, 08, 13, 16, 17, 19, 22, 24, 27, 28) plus the DIS rows the work-package list leaves to Wave C or to nobody (DIS-01, 04, 07, 09, 10, 14, 15, 18, 23, 26), placed explicitly below. Tasks D3-01 … D3-09 are **Lane 0** in the new package `forecasting_core/procurement_math/` (RD1; no file inside `procurement/` or `policy/` is touched). Module key `distributor`, route `/distribuidor`, order 60.

## Task D3-01: LANE 0 — `procurement_math/landed_cost.py`

**Lane:** L0 · **Effort:** M · **Covers:** DIS-03 (maths), DIS-27 (FX at date) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/procurement_math/__init__.py` (docstring only), `procurement_math/landed_cost.py`; Test `ForecastingCore/tests/test_landed_cost.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class LandedBreakdown:
    fob: float; freight: float; insurance: float; cif: float; duty: float; broker: float; other: float
    total: float; per_unit: float | None
def landed_cost(*, fob: float, freight: float, insurance_pct: float, duty_pct: float, broker: float,
                other: float = 0.0, quantity: float | None = None) -> LandedBreakdown
@dataclass(frozen=True) class CostLine: key: str; fob: float; volume_m3: float = 0.0; weight_kg: float = 0.0; duty_pct: float = 0.0; quantity: float | None = None
def landed_cost_shipment(lines: Sequence[CostLine], *, freight: float, insurance_pct: float, broker: float,
                         freight_basis: str = "volume", broker_basis: str = "value", other: float = 0.0) -> dict[str, LandedBreakdown]
def rate_on(rates: Mapping[date, float], on: date) -> float        # last rate dated <= on; ValueError when none
def convert_at_date(amount: float, rates: Mapping[date, float], on: date) -> float
def fx_variance_per_unit(landed_unit_foreign: float, contract_rate: float, actual_rate: float) -> float
```
**Behaviour (RD8).** `insurance = r·(fob + freight)/(1 − r)` with `r = insurance_pct/100` (so insurance is `r` of CIF); `cif = fob + freight + insurance`; `duty = duty_pct/100 × cif`; `total = fob + freight + insurance + duty + broker + other`. `landed_cost_shipment` allocates freight by `freight_basis ∈ {volume, weight, value}` and broker by `broker_basis` (default value = FOB share), each line then using its own duty %; allocations sum exactly to the shipment totals (largest-remainder on cents). `rate_on` never reaches forward in time. Percentages are given as numbers (0.3 = 0.3 %), never fractions.

- [ ] **1. Failing tests:** `test_single_line_total`: fob 10,000, freight 1,800, insurance 0.3 %, duty 15 %, broker 250 ⇒ insurance **35.5065**, CIF **11,835.5065**, duty **1,775.3260**, total **13,860.8325**, per unit (qty 1,000) **13.8608**. `test_two_lines_allocation`: A (fob 6,000, 20 m3, duty 10 %), B (fob 4,000, 30 m3, duty 20 %), freight 1,800 by volume (A 720, B 1,080), broker 250 by value (A 150, B 100), insurance 0.3 % ⇒ A total **7,564.2427**, B total **6,214.3430**; the sum equals the independent totals of the two lines. `test_allocation_sums_exactly` (three lines, odd amounts, no cent lost). `test_rate_on_uses_last_rate_not_after` (rates 03-01 → 17.0, 03-10 → 17.5; on 03-09 ⇒ 17.0; on 02-28 ⇒ ValueError). `test_convert_at_date`: 13.8608 USD at 17.2 ⇒ **238.406** MXN per unit. `test_fx_variance`: contract 17.2, actual 17.9 ⇒ **9.7026** MXN per unit on 13.8608 USD. `test_zero_insurance_and_duty`. `test_insurance_rate_at_or_above_100_raises`.
- [ ] **2. Run** `ET tests/test_landed_cost.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): landed cost with insurance on CIF, shared-cost allocation and FX at date`.

## Task D3-02: LANE 0 — `procurement_math/shipments.py` import milestones

**Lane:** L0 · **Effort:** S · **Covers:** DIS-02 (maths; container maths is Wave C04, RD17) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/shipments.py`; Test `ForecastingCore/tests/test_shipments.py`.

**Interfaces (produces):**
```python
MILESTONES = ("production_done", "departed", "arrived_port", "customs_cleared", "delivered")
def project_milestones(actual: Mapping[str, date], planned_days: Mapping[str, int]) -> dict[str, date]   # planned_days[m] = days from previous milestone
def slip_days(planned: Mapping[str, date], projected: Mapping[str, date]) -> dict[str, int]
def order_by_date(required_on_site: date, planned_days: Mapping[str, int], *, production_days: int) -> date
def port_storage_days(arrived: date, cleared: date, free_days: int) -> int
```
**Behaviour.** Container building, fill and top-up are **not** written here: they are Wave C04 `business/container_plan.py` (`choose_containers`, `fill`, `top_up`, `consolidate`) and C23 (RD17). `project_milestones`: starting at the latest actual milestone, each later milestone = previous + `planned_days`; milestones before it keep their actuals. `order_by_date = required_on_site − Σ planned_days after production_done − production_days`. `port_storage_days = max(0, (cleared − arrived).days − free_days)`.

- [ ] **1. Failing tests:** `test_projection_after_departure_slip`: planned days `{departed 5, arrived_port 30, customs_cleared 7, delivered 3}`; actual `production_done 2027-03-01, departed 2027-03-09` ⇒ projected arrival **2027-04-08**, customs **2027-04-15**, delivered **2027-04-18**; `slip_days` of arrival vs plan (departure planned 03-06) = **3**. `test_order_by_date`: need on site 2027-05-31, planned days after production 5 + 30 + 7 + 3 = 45, production 20 ⇒ order-by = 05-31 − (5 + 30 + 7 + 3) − 20 = 05-31 − 65 days = **2027-03-27**. `test_port_storage_days` (arrived 04-08, cleared 04-18, free 5 ⇒ 5).
- [ ] **2. Run** `ET tests/test_shipments.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): milestone projection, order-by date and port storage`.

## Task D3-03: LANE 0 — `procurement_math/otb.py` open-to-buy and supplier credit

**Lane:** L0 · **Effort:** S · **Covers:** DIS-17, RET-16 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/otb.py`; Test `ForecastingCore/tests/test_otb_credit.py`.

**Interfaces (produces):**
```python
def open_to_buy(*, planned_sales: float, planned_end_stock: float, planned_markdown: float,
                start_stock: float, on_order: float) -> float                     # may be negative
def invoice_month(receipt: date, invoice_lag_days: int) -> str                    # "YYYY-MM"
@dataclass(frozen=True) class OtbStatus: planned: float; consumed: float; remaining: float; over_by: float
def consume(planned_otb: Mapping[tuple[str, str], float], po_lines: Sequence[tuple[str, date, float, int]]) -> dict[tuple[str, str], OtbStatus]
    # po_lines: (category, receipt_date, value, invoice_lag_days); key = (category, "YYYY-MM")
@dataclass(frozen=True) class CreditCheck: headroom: float; over_by: float; warn: bool
def supplier_credit_check(limit: float, open_payables: float, open_po_value: float, new_po_value: float) -> CreditCheck
```
**Behaviour.** `OTB = planned_sales + planned_end_stock + planned_markdown − start_stock − on_order`. A PO line consumes the OTB of the month of `receipt + invoice_lag_days`. `headroom = limit − open_payables − open_po_value`; `over_by = max(0, new − headroom)`; `warn = over_by > 0` (never a block). `limit <= 0` means no limit (`warn=False`, `headroom=inf`).

- [ ] **1. Failing tests:** `test_otb_650`: 1,000 + 600 + 50 − 700 − 300 = **650**; negative result returned as is. `test_invoice_month_crosses_month_end` (receipt 2027-03-25, lag 30 ⇒ "2027-04"). `test_consume_and_over`: planned `{("TOPS","2027-04"): 650}`; lines 400 (receipt 03-25, lag 30 ⇒ April) and 300 (04-10, lag 15 ⇒ April) ⇒ consumed 700, remaining −50, over_by **50**. `test_category_without_plan_is_all_over` (planned absent ⇒ planned 0). `test_credit_headroom`: limit 100,000, payables 60,000, open POs 30,000 ⇒ headroom **10,000**; new PO 15,000 ⇒ over_by **5,000**, warn true; new 8,000 ⇒ warn false. `test_zero_limit_means_unlimited`.
- [ ] **2. Run** `ET tests/test_otb_credit.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): open-to-buy by category and month, supplier credit headroom`.

## Task D3-04: LANE 0 — `procurement_math/supplier_scoring.py` split compliance and tier allocation

**Lane:** L0 · **Effort:** S · **Covers:** DIS-07, DIS-01 (split compliance report) (maths) · **Depends on:** nothing · **Existing files touched:** none

Supplier selection by cost/lead time/reliability is Wave C02 (`policy/sourcing.py`: `effective_unit_cost`, `plan_sources`, `split_by_share`) fed by C21; supplier OTIF and σ_L are Wave B6 / C12 / C34. This task adds only what none of them has (RD17).

**Files:** Create `procurement_math/supplier_scoring.py`; Test `ForecastingCore/tests/test_supplier_scoring.py`.

**Interfaces (produces):**
```python
def split_compliance(actual_value: Mapping[str, float], target_pct: Mapping[str, float], *, tolerance_pp: float = 10.0
                     ) -> dict[str, tuple[float, float, bool]]            # supplier → (actual %, deviation pp, flagged)
@dataclass(frozen=True) class TierClaim: customer: str; tier: int; need: float             # tier 1 = highest priority
def allocate_by_tier(available: float, claims: Sequence[TierClaim], *, multiple: int = 1) -> dict[str, float]
```
**Behaviour.** `split_compliance`: actual % = supplier value / total value × 100; deviation = actual − target; flagged when `abs(deviation) > tolerance_pp`; a supplier with a target and no purchases shows 0 %. `allocate_by_tier`: tiers are filled in ascending order, each up to its total need; inside a tier that cannot be filled completely the split is proportional to need by largest remainder in packs of `multiple` (ties: larger need, then customer code); never above a claim's need.

- [ ] **1. Failing tests:** `test_split_compliance`: target `{A 70, B 30}`, actual values `{A 82,000, B 18,000}` ⇒ A 82 % (+12 pp, flagged), B 18 % (−12 pp, flagged); tolerance 15 ⇒ none flagged; B absent ⇒ 0 % flagged. `test_tier_allocation`: available 100; tier 1 `{X 40}`, tier 2 `{Y 50, Z 50}` ⇒ X 40, Y 30, Z 30; available 30 ⇒ X 30, Y 0, Z 0; packs of 6 with available 100 ⇒ X 36, Y 30, Z 30 (largest remainder inside the tier, total 96 ≤ 100). `test_never_above_need` (available 500 ⇒ every claim at its need). `test_equal_tier_odd_unit_goes_to_larger_need`.
- [ ] **2. Run** `ET tests/test_supplier_scoring.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): split compliance and tier allocation under shortage`.

## Task D3-05: LANE 0 — `procurement_math/ageing.py` ageing, excess, disposition, supersession, returns

**Lane:** L0 · **Effort:** S · **Covers:** DIS-16, DIS-26 (maths; supersession is Wave C13, RD17) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/ageing.py`; Test `ForecastingCore/tests/test_ageing.py`.

**Interfaces (produces):**
```python
BUCKETS = ((0, 30), (31, 60), (61, 90), (91, 180), (181, None))
def age_buckets(lots: Sequence[tuple[float, int]], *, unit_cost: float = 0.0) -> list[tuple[str, float, float]]   # label, units, value; lots = (qty, age_days)
def excess_units(on_hand: float, daily_demand: float, horizon_days: float, safety: float = 0.0) -> float
@dataclass(frozen=True) class Disposition: action: str; qty: float; recovery: float          # transfer | rtv | liquidate
def disposition(excess: float, unit_cost: float, *, shortage_elsewhere: float = 0.0, transfer_cost_per_unit: float = 0.0,
                rtv_allowed: bool = False, rtv_days_left: int = 0, rtv_credit_pct: float = 0.0, restocking_fee_pct: float = 0.0,
                liquidation_pct: float = 0.3) -> list[Disposition]
def rma_class(*, resaleable: bool, in_warranty: bool, repairable: bool, vendor_returnable: bool) -> str
```
**Behaviour.** Buckets 0–30, 31–60, 61–90, 91–180, >180 days. `disposition` fills in this order: (1) transfer `min(excess, shortage_elsewhere)` when `transfer_cost_per_unit < unit_cost`; recovery `unit_cost − transfer cost`; (2) RTV for the rest if `rtv_allowed and rtv_days_left > 0`, recovery per unit `unit_cost × (rtv_credit_pct − restocking_fee_pct)/100`, taken only when that exceeds liquidation recovery `unit_cost × liquidation_pct`; (3) liquidate the remainder at `unit_cost × liquidation_pct`. `rma_class`: resaleable ⇒ `restock`; else in warranty and vendor_returnable ⇒ `return_to_vendor`; else repairable ⇒ `repair`; else `scrap`.

- [ ] **1. Failing tests:** `test_age_buckets`: lots `[(100, 10), (50, 45), (30, 95), (20, 200)]`, cost 4 ⇒ units 100/50/0/30/20, values 400/200/0/120/80. `test_excess_units`: on hand 1,000, demand 2/day, horizon 180, safety 40 ⇒ **600**. `test_transfer_then_rtv_then_liquidate`: excess 600, cost 10, shortage elsewhere 150 at 1.0/unit, RTV allowed 20 days left credit 90 %, fee 10 % ⇒ transfer **150** (recovery 9.0 each), RTV **450** (recovery 8.0 each > liquidation 3.0), no liquidation. `test_rtv_skipped_when_window_closed` ⇒ liquidate 450. `test_rtv_skipped_when_net_below_liquidation` (credit 25 %, fee 0 ⇒ 2.5 < 3.0 ⇒ liquidate). `test_rma_classes` for the four paths.
- [ ] **2. Run** `ET tests/test_ageing.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): stock ageing, disposition and RMA classes`.

## Task D3-06: LANE 0 — `procurement_math/deals.py` supplier deals, price breaks, rebates, sell-in detection

**Lane:** L0 · **Effort:** S · **Covers:** DIS-22, DIS-09 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/deals.py`; Test `ForecastingCore/tests/test_deals.py`.

**Interfaces (produces):**
```python
def eoq(annual_demand: float, order_cost: float, unit_cost: float, holding_rate: float) -> float
def special_order_qty(*, annual_demand: float, order_cost: float, regular_cost: float, discount: float,
                      holding_rate: float, max_qty: float | None = None, shelf_life_days: float | None = None,
                      storage_qty: float | None = None) -> tuple[float, float, str]     # (qty, uncapped_qty, binding cap or "none")
def price_break_order(annual_demand: float, order_cost: float, holding_rate: float,
                      breaks: Sequence[tuple[float, float]]) -> tuple[float, float, float]   # (qty, unit price, total relevant cost)
def rebate_status(ytd_purchases: float, tiers: Sequence[tuple[float, float]]) -> tuple[float, float | None, float | None]  # current pct, next threshold, gap
def detect_sellin_spikes(orders: Sequence[float], *, window: int = 8, factor: float = 2.0) -> list[tuple[int, float]]  # (index, excess over baseline)
```
**Behaviour.** `eoq = sqrt(2·A·D/(h·c))`. Special order (Silver–Pyke): `c' = c − d`, `Q = d·D/(h·c') + (c/c')·EOQ(D, A, c, h)`, then capped by `max_qty`, `floor(shelf_life_days × D/365)` and `storage_qty` (smallest cap wins and is named). `price_break_order`: all-units discounts; for each break `q = max(EOQ(price), min_qty)`; total relevant cost `D·p + A·D/q + h·p·q/2`; the cheapest wins. `rebate_status`: current pct is the highest tier whose threshold ≤ ytd; the gap is the next threshold minus ytd. `detect_sellin_spikes`: baseline = median of the previous `window` orders (at least 4 needed); a spike is `order > factor × baseline`; excess `= order − baseline`.

- [ ] **1. Failing tests:** `test_eoq_195_96` (D 1,200, A 40, c 10, h 0.25 ⇒ **195.959179**). `test_special_order_458_9`: regular 10, discount 0.50 ⇒ `0.5·1200/(0.25·9.5) + 10/9.5·195.959179 = 252.6316 + 206.2728 = 458.9044` (uncapped), no caps ⇒ binding "none". `test_shelf_life_caps_deal`: shelf life 90 days ⇒ `floor(90 × 1200/365) = 295` ⇒ qty **295**, binding "shelf_life", uncapped 458.9044. `test_max_qty_and_storage_caps` (max 300 and storage 250 ⇒ 250, "storage"). `test_price_breaks`: breaks `[(0,10.0),(500,9.5),(1000,9.0)]`, D 1,200, A 40, h 0.25 ⇒ qty **1,000**, price **9.0**, cost **11,973.00** (the others cost 12,489.90 and 12,089.75). `test_rebate_gap`: tiers `[(0,0),(50000,2),(100000,3.5)]`, ytd 92,000 ⇒ pct 2, next 100,000, gap **8,000**; ytd 120,000 ⇒ pct 3.5, none. `test_sellin_spike`: orders `[100]*8 + [300, 20, 40, 100]` ⇒ one spike at index 8 with excess **200**; fewer than 4 history points ⇒ none.
- [ ] **2. Run** `ET tests/test_deals.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): special-order quantity, price breaks, rebate tiers and sell-in spikes`.

## Task D3-07: LANE 0 — `procurement_math/seasons.py`, `consignment.py`, `regulatory.py`, `handling.py`

**Lane:** L0 · **Effort:** M · **Covers:** DIS-19, DIS-24, DIS-13, DIS-14 (maths; catch weight is Wave C14, recall lookup is C38, RD17) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create the four modules; Test `ForecastingCore/tests/test_distribution_rules.py`.

**Interfaces (produces):**
```python
# seasons.py
@dataclass(frozen=True) class SeasonPlan: preseason_order_by: date; preseason_qty: float; weekly_in_season: float; last_order_date: date
def season_plan(*, season_start: date, season_end: date, season_demand: float, preseason_share: float,
                lead_days: int, review_days: int, buffer_days: int = 0, min_selling_days: int = 14) -> SeasonPlan
# consignment.py
def consignment_levels(*, daily_usage: float, lead_days: float, visit_days: float, safety: float) -> tuple[int, int]   # (min, max)
def consignment_replenish(site_stock: float, min_level: int, max_level: int, *, multiple: int = 1) -> float
def expiring_at_site(lots: Sequence[tuple[str, float, date]], on: date, within_days: int) -> list[tuple[str, float, int]]
# regulatory.py
def gtin_valid(code: str) -> bool                                             # GS1 mod-10, lengths 8/12/13/14
def registration_valid(valid_to: date | None, on: date, *, grace_days: int = 0) -> bool
# handling.py
def cold_capacity_check(required_pallets: Mapping[str, float], capacity_pallets: Mapping[str, float]) -> dict[str, float]  # overflow per class (> 0 only)
```
**Behaviour.** `preseason_order_by = season_start − (lead + review + buffer)`; `last_order_date = season_end − (lead + min_selling_days)`; `preseason_qty = season_demand × share`; `weekly_in_season = season_demand × (1 − share) / weeks(season_start … last_order_date + lead)` (never below 0). `consignment_levels`: `min = ceil(usage × lead + safety)`, `max = ceil(min + usage × visit)`; replenish `max − stock` rounded **up** to `multiple` when `stock ≤ min`, else 0. `gtin_valid`: weighted mod-10 check digit. `registration_valid`: `valid_to is None` is invalid (unknown never counts as valid); valid while `on ≤ valid_to + grace`.

- [ ] **1. Failing tests:** `test_preseason_order_by`: start 2027-09-15, lead 45, review 7, buffer 7 ⇒ **2027-07-18**. `test_last_order_date`: end 2027-12-15, lead 45, min selling 14 ⇒ **2027-10-17**. `test_season_quantities` (demand 12,000, share 0.4 ⇒ pre 4,800; in-season 7,200 over the 11 weeks from 2027-09-15 to 2027-12-01 (last order date + lead) ⇒ weekly **654.5455**). `test_consignment_levels`: usage 2/day, lead 10, visit 21, safety 40 ⇒ **min 60, max 102**. `test_consignment_replenish`: stock 55 ⇒ ship 47 (multiple 1); multiple 6 ⇒ 48; stock 70 ⇒ 0. `test_expiring_at_site` (lot expiring in 20 days within 30 ⇒ listed with 20). `test_gtin`: `4006381333931` valid, `4006381333932` invalid, `7790001000019` valid, non-digits invalid. `test_registration`: `None` ⇒ False; valid_to 2027-05-31 on 06-01 ⇒ False, grace 3 ⇒ True. `test_cold_overflow`: chilled need 46 vs capacity 40 ⇒ `{chilled: 6}`; ambient 150/200 ⇒ not listed.
- [ ] **2. Run** `ET tests/test_distribution_rules.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): season plan, consignment levels, regulatory checks and cold-chain capacity`.

## Task D3-08: LANE 0 — `procurement_math/fx_exposure.py` and `kpis/distribution.py`

**Lane:** L0 · **Effort:** S · **Covers:** DIS-27, DIS-28 (formulas) · **Depends on:** D1-09 (imports `kpis.common`) · **Existing files touched:** none

**Files:** Create `procurement_math/fx_exposure.py`, `kpis/distribution.py`; Test `ForecastingCore/tests/test_fx_kpis_distribution.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class OpenPo: currency: str; amount: float; due: date
def fx_exposure(pos: Sequence[OpenPo], rates: Mapping[str, float]) -> dict[str, dict[str, float]]   # currency → {"foreign", "local", "YYYY-MM": local ...}
def fx_sensitivity(exposure_local: float, shock_pct: float) -> float
def budget_variance(amount_foreign: float, budget_rate: float, current_rate: float) -> float
# distribution.py
def days_of_supply(on_hand: float, avg_daily_demand: float) -> float | None
def perfect_order_rate(orders: int, on_time_in_full_damage_free_doc_ok: int) -> float | None
def customer_fill(shipped_by_customer: Mapping[str, float], ordered_by_customer: Mapping[str, float]) -> dict[str, float | None]
def distributor_kpis(*, cogs: float, avg_inventory: float, dead_value: float, inventory_value: float, shipped: float, ordered: float,
                     lines_otif: int, lines: int, sales: float, gross_margin: float) -> dict[str, float | None]
```
- [ ] **1. Failing tests:** `test_fx_exposure`: USD 120,000 due 2027-03-20 and 80,000 due 2027-04-10; EUR 50,000 due 2027-03-05; rates USD 17.2, EUR 18.9 ⇒ USD foreign 200,000 / local **3,440,000** (March 2,064,000, April 1,376,000); EUR local **945,000**; `fx_sensitivity(3,440,000, 5) = 172,000`; `budget_variance(200,000, 17.0, 17.2) = 40,000`. `test_days_of_supply` (300 / 6 = 50). `test_perfect_order_rate` (170 of 200 = 0.85). `test_customer_fill` (shipped 90 of 100 ⇒ 0.9; ordered 0 ⇒ None). `test_distributor_kpis`: cogs 600,000, avg inventory 150,000 ⇒ turns **4.0**; dead 15,000 of 300,000 ⇒ **0.05**; shipped 94 of 100 ⇒ 0.94; OTIF 150/200 ⇒ 0.75; gross margin 200,000 ⇒ GMROI **1.3333**.
- [ ] **2. Run** `ET tests/test_fx_kpis_distribution.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): FX exposure by currency and month, distributor KPIs`.

## Task D3-09: LANE 0 — `distributor` module tables (DDL only, no manifest)

**Lane:** L0 · **Effort:** S · **Covers:** table homes for DIS-02/03/04/08/13/17/19/22/24/26 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/distributor/__init__.py` (docstring only), `backend/modules/distributor/migrations.py`; Test `backend/tests/test_distributor_ddl.py`.

**Tables (`dist_`, tenant-scoped as D1-10):** `dist_settings` (PK tenant; `fx_shock_pct` 5, `fill_target` 0.9, `sellin_window` 8, `sellin_factor` 2.0, `split_tolerance_pp` 10, `warn_credit` true, source columns) · `dist_landed_profiles` (E23: `profile_code` PK, `supplier_code`, `origin`, `freight_basis`, `freight_per_m3`, `insurance_pct`, `duty_pct`, `broker`, `other`, `currency`) · `dist_import_shipments` (`shipment_ref`, `supplier_code`, `po_ref`, `container_type`, `containers`, `currency`, `incoterm`, `status`) · `dist_shipment_lines` · `dist_milestones` (E28: `planned`, `actual`) · `dist_landed_runs` (+ `dist_landed_lines`; stored breakdown and FX rate used) · `dist_customer_items` (E25: `exclusive`, `valid_from/to`, `customer_item_code`) · `dist_seasons` (E30) · `dist_deals` (E07 extension rows: `discount_pct`, window, `max_qty`, `status`) · `dist_rebate_tiers` · `dist_consignment_sites` (`customer_site`, `item_code`, `min_level`, `max_level`, `source`) · `dist_consumption` (E32) · `dist_regulatory` (`item_code`, `registration_no`, `valid_to`, `gtin`, `controlled_class` — the E01 columns of Wave C remain the source of truth; this table keeps the module's validity checks) · `dist_rma` · `dist_disposition_proposals` · `dist_credit_flags` (`customer`, `status`, `reason`, `until`) · `dist_otb_consumption` (read model for D3-14). E29 `otb_plan` is **not** here: it is shared with retail and lives in DI-07.

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped`, `test_ddl_is_idempotent`, `test_no_core_table_altered`, `test_milestone_pk_is_shipment_and_milestone`, `test_loader_still_lists_the_enabled_modules_only` (no manifest ⇒ invisible).
- [ ] **2. Run** `BT tests/test_distributor_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): module tables (migrations only, not yet registered)`.

## Task D3-10: Module `distributor` — manifest, settings, appliers E23/E25/E28/E30/E32

**Lane:** DIST · **Effort:** M · **Covers:** DIS-02, 03, 08, 19, 24 (data in) · **Depends on:** B 13, 45, 47; D3-09

**Files:** Create `backend/modules/distributor/manifest.py` (`key="distributor"`, `route="/distribuidor"`, `order=60`, `contract_entities` E23, E25, E28, E30, E32, `status_input_tables` = `dist_landed_runs, dist_customer_items, dist_seasons, dist_deals, dist_consignment_sites, dist_regulatory`), `api.py` (tag `distributor`; `GET/PUT /distributor/settings` admin), `settings.py`, `apply_landed_profiles.py`, `apply_customer_items.py`, `apply_milestones.py`, `apply_seasons.py`, `apply_consumption.py`; Modify `backend/api/public_surface.py`, `backend/tests/test_module_manifests.py` (module list gains `distributor`), `translations.ts` (`modules.distributor.*`, es/en/pt), `lib/api.ts`. Test `backend/tests/test_module_distributor_base.py`.

**Behaviour.** Defaults when no settings row: fill target 0.9, FX shock 5 %, split tolerance 10 pp, source `default`. E28 `document_upsert` keyed `(shipment_ref, milestone)` accepts `planned` and `actual` dates; unknown shipment ⇒ row rejected with `contract.row.unknown_ref`. E32 consumption feeds D3-18.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing`, `test_toggle_off_on_keeps_data`, `test_entities_refused_when_off` (409 `module_not_enabled`), `test_e28_upsert_by_shipment_and_milestone`, `test_e28_unknown_shipment_rejected`, `test_e25_exclusive_flag_stored`, `test_settings_defaults_and_admin_only`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_distributor_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(distributor): module manifest, settings and import/customer master data`.

## Task D3-11: Landed-cost service, `UnitCostSource`, FX at date

**Lane:** DIST · **Effort:** M · **Covers:** DIS-03 · **Depends on:** B 21, 64; DI-02; D3-01, D3-10

**Files:** Create `backend/modules/distributor/landed.py`; Modify `manifest.py` (`unit_cost_sources=(LandedUnitCost(),)` — the field DI-02 adds), `api.py` (`GET /distributor/landed?po=&shipment=`, `POST /distributor/landed/recompute`, `GET /distributor/profiles`). Test `backend/tests/test_distributor_landed.py`.

**Behaviour.** For a PO line or shipment: profile by supplier/origin (E23), `landed_cost_shipment`, FX from the core FX service **at the PO date** (planned) and **at receipt date** (actual, Task 21/64), result stored in `dist_landed_runs` with the rate and its date. `LandedUnitCost` answers the core valuation hook with the per-unit local cost (RD7/RD14): scoring and PO valuation use it, stock valuation stays FOB×FX. A line with no profile returns `None` (the core then uses the FOB cost and says `source default`).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_service_reproduces_13_8608_per_unit_and_238_406_mxn`, `test_two_line_shipment_totals_7564_and_6214`, `test_rate_taken_at_po_date_then_receipt_date`, `test_variance_9_7026_per_unit_when_rate_moves`, `test_unit_cost_source_used_for_po_valuation`, `test_no_profile_falls_back_to_fob_with_default_label`, `test_recompute_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): landed cost per PO line and shipment with FX at date`.

## Task D3-12: Import plan — shipments, containers, milestones, `SupplySource`

**Lane:** DIST · **Effort:** L · **Covers:** DIS-02, DIS-04 (module side) · **Depends on:** B 21, 22, 46; C20, C21, C23; D3-02, D3-10, D3-11

**Files:** Create `backend/modules/distributor/imports.py`, `containers.py`, `sources.py` (`InTransitSupply`); Modify `manifest.py` (`supply_sources`), `api.py` (`GET/POST /distributor/shipments`, `PUT /distributor/shipments/{ref}/milestones/{m}`, `GET /distributor/shipments/{ref}/plan`, `POST /distributor/container-plan`, `GET /distributor/milestones/at-risk`). Test `backend/tests/test_distributor_imports.py`.

**Behaviour.** PO → shipment → container → BL → milestones. `InTransitSupply` replaces a PO's expected date by the **projected delivered date** (`project_milestones`) so the status uses the real arrival; a delay of > 7 days raises an at-risk entry with the days of cover at risk (stock + earlier receipts vs demand until the new date). `container-plan` calls Wave C04 `choose_containers`/`fill`/`consolidate`/`top_up` with the tenant container types (C23 store) and `fill_target` (default 0.90, C18 parameter); no container maths is re-implemented. The order-by date uses `order_by_date`. Receiving the container's PO closes the shipment through the core receiving path (no module writes to stock). When C19 gives the PO line an editable expected date, a milestone update proposes that date and the user confirms (RD4).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_projected_arrival_replaces_po_expected_date` (2027-04-08 in the status explanation), `test_slip_of_3_days_listed_at_risk_only_above_threshold`, `test_container_plan_equals_c04_choose_containers_output` (same counts and fill for a 130 m3 / 18,000 kg load), `test_consolidation_suggestion_comes_from_c04_top_up`, `test_order_by_2027_03_27`, `test_receiving_po_closes_shipment`, `test_source_dropped_when_module_off`, `test_write_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): shipments, container plans and milestone-driven arrival dates`.

## Task D3-13: Alternate-supplier cost feed, split compliance, supplier deals and rebates

**Lane:** DIST · **Effort:** M · **Covers:** DIS-01 (landed cost into selection), DIS-22, DIS-23 (view), DIS-09 · **Depends on:** B 14, 37; C21, C28, C34; D3-04, D3-06, D3-11, DI-02

**Files:** Create `backend/modules/distributor/sourcing.py`, `deals.py`; Modify `api.py` (`GET /distributor/sourcing?item=`, `GET /distributor/split-compliance`, `GET/POST /distributor/deals`, `GET /distributor/deals/{id}/advice`, `GET /distributor/rebates`, `GET /distributor/sellin-spikes`). Test `backend/tests/test_distributor_sourcing_deals.py`.

**Behaviour.** *Selection:* C21 builds the options of a SKU (primary and alternates with lead time, σ_L from C34 and reliability from B6 OTIF); the module only supplies the **landed unit cost** through `UnitCostSource` (D3-11) so C02 `effective_unit_cost` ranks on landed, not FOB; the recommendation never replaces the core supplier choice silently ("Ver por qué"). *Split:* E06 `split_pct` vs actual purchase value of the last 90 days (`split_compliance`). *Deals:* an E07 deal inside its window ⇒ advice with `special_order_qty` capped by shelf life, storage (CORE-34) and OTB; rebates ⇒ gap to the next tier with the incremental rebate. *Sell-in:* `detect_sellin_spikes` over weekly customer orders (C28 customer history) for D-CPG, listing the post-spike weeks expected low. Supplier OTIF and σ_L are displayed from the core scorecard (B6, C34), not recomputed.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_landed_unit_cost_reaches_c02_ranking` (B cheaper FOB but dearer landed ranks second), `test_split_70_30_vs_82_18_flagged`, `test_deal_advice_458_capped_to_295_by_shelf_life`, `test_rebate_gap_8000_with_incremental_value`, `test_sellin_spike_week_listed`, `test_recommendation_does_not_change_the_core_supplier`, `test_deal_write_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): landed-cost feed to supplier ranking, split compliance, deals and rebates`.

## Task D3-14: OTB per category × month, supplier credit, PO check

**Lane:** DIST · **Effort:** M · **Covers:** DIS-17, DIS-18 (supplier side) · **Depends on:** B 14, 21; D3-03, D3-10, DI-07

**Files:** Create `backend/modules/distributor/otb.py`, `credit.py`; Modify `api.py` (`GET /distributor/otb?month=`, `POST /distributor/po-check`, `GET /distributor/supplier-credit`). Test `backend/tests/test_distributor_otb_credit.py`.

**Behaviour.** OTB plan from the core `otb_plan` (DI-07), consumption by the invoice month of open POs (receipt + the supplier's payment lag, E05 terms); `po-check` returns warnings with amounts (OTB over, supplier credit over) and **never blocks** — the PO flow shows them on the review step. Supplier credit: E05 `credit_limit` vs open payables (ERP) and open PO value.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_otb_650_and_consumption_700_over_50`, `test_po_consumes_otb_of_invoice_month`, `test_credit_over_by_5000_warns`, `test_po_check_never_blocks`, `test_no_plan_means_no_warning_but_listed_as_missing_data`, `test_viewer_can_read_analyst_can_check`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): open-to-buy and supplier credit warnings on purchase orders`.

## Task D3-15: Ageing, return-to-vendor, transfer-before-liquidate, supersession, customer returns

**Lane:** DIST · **Effort:** M · **Covers:** DIS-16, DIS-26 (DIS-10 view) · **Depends on:** B 14; C28, C35; D3-05, D3-10

**Files:** Create `backend/modules/distributor/ageing.py`, `returns.py`; Modify `api.py` (`GET /distributor/ageing`, `GET /distributor/excess`, `POST /distributor/excess/{id}/propose`, `GET/POST /distributor/rma`). Test `backend/tests/test_distributor_ageing_returns.py`.

**Behaviour.** Ageing buckets from lots (core lot service; items without lots use last-receipt age); excess = `excess_units` with the item's SS and horizon (180 d default, the resolver's); `disposition` proposals (`transfer` → core transfer proposal on **propose**, RD4; `rtv` → `suppliers.rtv_allowed / rtv_window_days / rtv_restocking_fee_pct` (E05); liquidate → a note to pricing, no cross-module call). Supersession and interchange are Wave C13/C35 (chains, history stitching, `pooled_availability`); this task only adds the **excess view** that counts the old part's stock as available for the new part at the C13 cumulative factor. RMA: customer returns and warranty returns classified by `rma_class`; resaleable ⇒ stock available through the core returns path (CORE-10/11), others ⇒ quarantine bucket.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_buckets_values_400_200_0_120_80`, `test_excess_600`, `test_transfer_150_rtv_450_split`, `test_rtv_not_offered_after_window`, `test_propose_creates_transfer_through_core_writer_only_on_click`, `test_old_part_stock_counts_for_new_part_at_c13_factor`, `test_resaleable_rma_back_to_available_others_quarantined`, `test_propose_and_rma_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): ageing, excess disposition, supersession view and customer returns`.

## Task D3-16: Seasons, customer items, exclusivity, customer credit, tier allocation

**Lane:** DIST · **Effort:** M · **Covers:** DIS-19, DIS-08, DIS-18, DIS-07 · **Depends on:** B 13; C4; DI-02; D3-04, D3-07, D3-10

**Files:** Create `backend/modules/distributor/seasons.py`, `customer_items.py`, `credit.py` (customer side `customer_credit.py`), `allocation_rules.py`; Modify `manifest.py` (`allocation_rule_sources=(ExclusiveItemRule(), TierPriorityRule(),)`, `demand_sources` adds `SeasonalPreStock`), `api.py` (`GET /distributor/seasons/{code}/plan`, `GET/PUT /distributor/customer-items`, `GET /distributor/credit`, `PUT /distributor/credit/{customer}`, `POST /distributor/allocate/preview`). Test `backend/tests/test_distributor_seasons_customers.py`.

**Behaviour.** *Seasons:* `season_plan` per item×region from E30 and the season forecast (C-wave seasonal profile); `SeasonalPreStock` adds the pre-season target to the status for the planned window; the screen shows order-by date, pre-season quantity, in-season weekly rate and the last order date. *Customer items:* E25 `exclusive=true` ⇒ `ExclusiveItemRule` makes the item's stock **unavailable** to other customers' committed lines (status shows `reserved_exclusive`) and its demand is read only from that customer. *Credit:* customer credit flag (credit hold / over limit, E09) annotates committed demand lines `at_risk` and the status shows both totals (with and without at-risk); at-risk lines are **not** removed. *Tier allocation:* under shortage, `allocate_by_tier` with E09 priority tiers produces the preview; applying creates reservations through the core (explicit).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_preseason_order_by_2027_07_18_and_last_order_2027_10_17`, `test_exclusive_item_not_available_to_other_customers`, `test_credit_hold_line_flagged_not_removed_and_totals_shown`, `test_tier_preview_x40_y30_z30`, `test_tier_scarce_30_goes_to_tier_one`, `test_seasonal_prestock_enters_status_in_window_only`, `test_customer_item_write_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): season plans, exclusive customer items, credit flags and tier allocation`.

## Task D3-17: Pharma regulatory checks, recall action, cold-chain capacity, MRSL and catch-weight views

**Lane:** DIST · **Effort:** S · **Covers:** DIS-13, DIS-14, DIS-15 (view), DIS-12 (MRSL view) · **Depends on:** B 17; C36, C38; D3-07, D3-10

**Files:** Create `backend/modules/distributor/regulatory.py`, `handling.py`; Modify `api.py` (`GET /distributor/regulatory/expiring`, `GET/PUT /distributor/regulatory/{item}`, `POST /distributor/recall/{lot}/apply`, `GET /distributor/cold-capacity`, `GET /distributor/mrsl-view`). Test `backend/tests/test_distributor_regulatory.py`.

**Behaviour.** GTIN validated on save (`gtin_valid`); registration validity (`registration_valid`): an item whose registration expired is flagged and, on the PO check (D3-14), warned. **Recall:** the lookup (lot → exposure per location, in transit, at consignment sites) is Wave C38; this task adds the one-click **apply**, which calls C38 `set_lot_status('recalled')` through the core writer (RD4) so the lot leaves availability, and the consignment-site extension (stock of that lot at `customer_site` locations, D3-18). Cold chain: required pallets per temperature class vs `capacity_by_class` (`cold_capacity_check`). MRSL view per customer: C16 `allocatable_by_customer` over the core lots. Catch weight: the learned average and units-for-kg come from C14/C36; the module only lists catch-weight items whose average rests on the nominal weight.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_invalid_gtin_rejected_on_save`, `test_expired_registration_flagged_and_warned_on_po_check`, `test_recall_apply_sets_status_through_core_and_removes_availability`, `test_recall_exposure_includes_consignment_sites`, `test_cold_overflow_6_pallets`, `test_mrsl_view_lists_customers_that_cannot_take_short_dated_lots`, `test_catch_weight_items_on_nominal_listed`, `test_recall_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): regulatory checks, recall action, cold-chain capacity and MRSL view`.

## Task D3-18: Consignment-out at customer sites

**Lane:** DIST · **Effort:** M · **Covers:** DIS-24 · **Depends on:** B 15, 44; C4; D3-07, D3-10

**Files:** Create `backend/modules/distributor/consignment.py`, `sources.py` additions (`ConsignmentDemand`); Modify `manifest.py` (`demand_sources`), `api.py` (`GET /distributor/consignment/sites`, `PUT /distributor/consignment/sites/{site}/{item}`, `GET /distributor/consignment/replenish`, `POST /distributor/consignment/replenish/apply`, `GET /distributor/consignment/expiring`). Test `backend/tests/test_distributor_consignment.py`.

**Behaviour.** Sites are `customer_site` locations whose stock bucket is `consigned_out` (Task 44; still **our** capital, excluded from available-to-sell). Usage from E32 consumption ⇒ `consignment_levels` (min/max) per site×item with the site's visit interval; replenishment suggestion `consignment_replenish`; **apply** creates a transfer to the site through the core writer (explicit). `ConsignmentDemand` adds the replenishment need to the CEDIS demand (flow `consignment`). Expiring lots at sites listed with swap suggestions (`expiring_at_site`).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_levels_min_60_max_102_from_consumption`, `test_replenish_47_when_at_55_and_48_in_packs_of_6`, `test_site_stock_is_ours_but_not_available_to_sell`, `test_consignment_demand_reaches_cedis_status_once`, `test_expiring_lot_swap_listed`, `test_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): consignment-out min/max, replenishment and expiring-lot swaps`.

## Task D3-19: FX exposure, distributor KPIs, readiness

**Lane:** DIST · **Effort:** S · **Covers:** DIS-27, DIS-28 · **Depends on:** B 30, 51; C4, C5; D3-08, D3-10, D3-12

**Files:** Create `backend/modules/distributor/fx.py`, `kpis.py`, `readiness.py`; Modify `api.py` (`GET /distributor/fx-exposure`, `GET /distributor/kpis`, `GET /distributor/readiness`). Test `backend/tests/test_distributor_fx_kpis.py`.

**Behaviour.** FX exposure from open POs by currency and month with the settings shock (±5 %) and the budget-rate variance; KPIs per §7.3: line/unit fill, OTIF (C4), turns, days of supply, GMROI, dead stock %, perfect-order rate; readiness items (spec §8.3 `distribute`): landed-cost profiles per origin, container types, customer tiers, credit limits, RTV terms, season calendar, regulatory data (SV).

- [ ] **1. Failing tests:** `test_exposure_usd_3440000_and_eur_945000`, `test_shock_5_percent_172000`, `test_kpis_reproduce_fixture` (turns 4.0, dead 5 %, fill 0.94, OTIF 0.75, GMROI 1.3333), `test_readiness_pending_until_configured`, `test_routes_readable_by_viewer`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): FX exposure, distributor KPIs and readiness items`.

## Task D3-20: UI — `/distribuidor` imports and landed cost

**Lane:** DIST · **Effort:** M · **Covers:** DIS-02, DIS-03, DIS-04, DIS-27 (screens) · **Depends on:** B 51; resp 4, 5, 7; D3-11, D3-12, D3-19

**Files:** Create `Frontend/src/app/distribuidor/page.tsx`, `Frontend/src/components/modules/distributor/{ShipmentsTable,ShipmentTimeline,LandedCostCard,ContainerPlanner,FxExposure}.tsx`; Modify `translations.ts` (`distributor.*`, es/en/pt), `lib/api.ts`. Tests `Frontend/tests/distributor_imports.mjs` (`milestoneState(planned, actual, today)`, `containerFillLabel`), RESP at 360/768/1440, `TSC`.

**Behaviour.** Tabs: Embarques (a `ResponsiveTable`; phone shows cards with a vertical milestone timeline), Costo de importación (per PO line: FOB, flete, seguro, arancel, agente, total, unitario; FX rate and date shown), Contenedores (planner with fill %, binding constraint, consolidation suggestion), Exposición cambiaria (`ChartFrame` by month and currency, "Ver tabla").

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): imports, landed cost, container planner and FX exposure`.

## Task D3-21: UI — purchasing (alternates, OTB, credit, deals) and ageing

**Lane:** DIST · **Effort:** M · **Covers:** DIS-01, DIS-17, DIS-22, DIS-16, DIS-09 (screens) · **Depends on:** D3-13, D3-14, D3-15, D3-20

**Files:** Create `Frontend/src/components/modules/distributor/{SourcingPanel,OtbGrid,CreditBadge,DealAdvice,RebateCard,AgeingChart,DispositionList}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/distributor_purchasing.mjs` (`otbTotals`, `bucketSeries`), RESP, `TSC`.

**Behaviour.** The PO review step in the existing purchasing flow gets a non-blocking warnings strip (OTB over, credit over) from `po-check`; sourcing panel with the ranking and "Ver por qué"; deal advice with the cap that binds named in words; ageing bars (`ChartFrame`) and disposition proposals with a confirm `Dialog`.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): purchasing warnings, sourcing, deals and ageing screens`.

## Task D3-22: UI — seasons, customers, consignment, regulatory, KPIs

**Lane:** DIST · **Effort:** M · **Covers:** DIS-19, DIS-08, DIS-18, DIS-07, DIS-24, DIS-13, DIS-28 (screens) · **Depends on:** D3-16, D3-17, D3-18, D3-19, D3-20

**Files:** Create `Frontend/src/components/modules/distributor/{SeasonPlanner,CustomerItemsTable,CreditFlags,AllocationPreview,ConsignmentSites,RecallLookup,RegulatoryTable,DistributorKpis,SettingsForm}.tsx`; Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/distributor_customers.mjs`, RESP, `TSC`.

**Behaviour.** Consignment sites as cards on phone (min/max bar, stock, "Reponer" with a confirm), recall field (lot → exposure per location from C38 → one-click "Marcar como retirado"), KPI dashboard, settings (admin) with "supuesto" labels.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): seasons, customer items, consignment, regulatory and KPI screens`.

---

# PART D-INT — cross-cutting integration (DI)

DI-01 and DI-02 are SVC-lane core tasks that the three modules need; DI-07 is a shared core table. DI-03 … DI-06 are the acceptance and close tasks.

## Task DI-01: Core — `children` (DRP) DemandSource

**Lane:** SVC · **Effort:** M · **Covers:** RET-07, DIS-21 · **Depends on:** B 15, 16, 41, 46; C40; D2-03

**Files:** Create `backend/planning/sources/children.py` (`ChildrenDemand`, flow `children`, registered by Task 46's discovery); Modify `backend/inventory/service.py` (the status pass computes locations in topological order of E16 lanes: children first, then parents; no other change). Test `backend/tests/test_children_demand.py`.

**Behaviour.** For every parent location (role `cedis`, `branch`, `plant` with children through `transfer_lanes`), the source emits, per item, the **net requirement of each child** at the child's delivery date offset by the lane lead time (`drp.netting.offset_needs`, D2-03; a need that falls before today is placed on day 1 and marked `late_by`), with the child location and period as the peg. The parent's own statistical forecast for goods that only move to children is **not** added (counted once: the children's net requirement replaces the parent forecast for item×location pairs with `supply_type='transfer'` children; wholesale dispatches from the same location stay as `forecast`/`committed`). DSD pairs (RET-06) emit nothing. Branch order calendars (DIS-21) use the children's own delivery weekdays through the same `deliveries()` calendar.

**Golden:** identical for F1–F3 (no location hierarchy: assert) and for tenants with a single warehouse; F-retail gains the CEDIS case.

- [ ] **1. Failing tests:** `test_ten_stores_five_each_gives_cedis_fifty_one_period_earlier`, `test_late_store_need_lands_on_day_one_and_is_marked`, `test_children_replace_parent_forecast_for_transfer_pairs`, `test_wholesale_dispatch_forecast_still_counted_at_parent`, `test_dsd_pair_emits_nothing`, `test_single_warehouse_tenant_unchanged` (golden), `test_covered_flow_dropped_when_retail_module_source_active_does_not_double_count`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): children demand source so a CEDIS plans from store and branch needs`.

## Task DI-02: Core — extension Protocols and manifest hooks (`AllocationRuleSource`, `UnitCostSource`, `daily_jobs`)

**Lane:** SVC · **Effort:** S · **Covers:** DIS-08 and DIS-03 acceptance (RD7); RET-03, RET-11 (daily jobs) · **Depends on:** B 45, 46; C45; DI-01

**Files:** Modify `backend/planning/protocols.py` (adds `AllocationRuleSource.eligible(item, customer, location) -> bool | None` and `UnitCostSource.unit_cost(po_line) -> float | None`), `backend/modules/manifest.py` (`ModuleManifest` gains `allocation_rule_sources: tuple = ()`, `unit_cost_sources: tuple = ()`, `daily_jobs: tuple[Callable[[str], None], ...] = ()`; defaults keep every existing module valid), `backend/modules/registry.py` (collects them for enabled modules only), `backend/inventory/service.py` and `backend/inventory/purchase_valuation.py` (call the registry; no source ⇒ today's value), `backend/workers/runner.py` (runs `daily_jobs` of enabled modules once per tenant per day; additive). Test `backend/tests/test_extension_protocols.py`.

**Behaviour.** `AllocationRuleSource`: a committed line for a customer is served only from stock that no source marks exclusive to another customer (status shows `reserved_exclusive`); `None` means no opinion. `UnitCostSource`: PO valuation and the supplier comparison use the first non-`None` answer, labelled with its source (RD14: stock valuation is untouched). `daily_jobs`: idempotent, one log line per tenant and job, never run for a disabled module.

**Golden:** identical (no module enabled in any fixture).

- [ ] **1. Failing tests:** `test_manifest_defaults_keep_existing_modules_valid`, `test_exclusive_stock_not_offered_to_other_customer`, `test_none_means_no_opinion`, `test_unit_cost_source_used_in_po_valuation_with_label`, `test_stock_valuation_unchanged_by_unit_cost_source`, `test_daily_job_runs_only_for_enabled_modules_once_per_day`, `test_core_never_imports_modules` (existing guard stays green).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_module_manifests.py tests/test_core_never_imports_modules.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): allocation-rule and unit-cost extension points and per-module daily jobs`.

## Task DI-03: Cross-profile acceptance — combined example, counted-once, rows owned by Wave C

**Lane:** REG · **Effort:** M · **Covers:** spec §5.5 and §5.6 end to end; verification of every row the profile tables point at Wave B/C (RD12) · **Depends on:** B 48; C45; D1-16, D2-15, D3-12, DI-01, DI-02

**Files:** Create `backend/tests/acceptance/test_combined_profiles.py`, `backend/tests/acceptance/test_profile_rows_owned_elsewhere.py`, fixtures `backend/tests/acceptance/fixtures/f_combined.py` (P1, C1, S1–S6, a subcontractor, wholesale customers). No production file.

**Behaviour.** Fixture F-combined = spec §5.5 with profiles `["manufacture","distribute","retail"]`, all three modules on. Asserts, with numbers from the fixture: (1) store need 60 at S1 on day 6 → CEDIS gross 60 on day 5 (lane 1 d) → plant FG requirement on day 3 (lane 2 d) → one planned order sized by the tank batch (RD: 500 L multiple) → components exploded; (2) **counted once**: S1's sell-out is demand once at S1, the wholesale dispatch once at C1, P1 has no independent demand; the total of `bom_dependent`+`children`+`forecast`+`committed` lines equals the hand sum; (3) turning one module off leaves the other two numbers unchanged except the flows that module covered; (4) the §5.6 importer example: shipment milestone slip moves the PO arrival, the consigned stock at a hospital is not available to sell, a recalled lot leaves availability. A second file asserts, for each row listed in RD12 that Wave D does not build (RET-01/02/06/09/14/19/20/22/27, PLT-19, DIS-05/06/07/09/10/11/12/14/15/18/23/26 and CORE rows named by the sub-vertical go-live sets), a one-line end-to-end check that the capability is present **for a profile tenant** (e.g. DIS-11: a purchase in cases of 24 sells in units; RET-14: a deli item ordered in kg reaches the store as pieces) — it fails with the row id when a prior wave dropped it.

- [ ] **1. Failing tests:** `test_manufacturer_with_stores_numbers_flow_from_store_to_plant`, `test_each_unit_counted_once_across_sources`, `test_module_off_removes_only_its_flows`, `test_importer_with_branches_and_hospital_consignment`, `test_every_row_owned_elsewhere_has_an_acceptance_check` (parametrised over the RD12 list: the test count equals the list length), one test per sub-vertical go-live set in spec §12 that asserts its rows exist in the capability coverage matrix of this plan (read from a JSON export of the matrix kept next to the fixture).
- [ ] **2. Run** `BT tests/acceptance -q` → FAIL. **3. Implement the fixtures and fix what they find in the owning task (not here).** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `test(acceptance): combined manufacturer-distributor-retail example and cross-wave capability checks`.

## Task DI-04: Readiness checklist, role templates, module-enable preview

**Lane:** REG · **Effort:** S · **Covers:** CORE-27, CORE-30 (profile parts used by the modules) · **Depends on:** B 30, 51, 52; D1-22, D2-21, D3-19

**Files:** Create `backend/profiles/module_readiness.py`; Modify `backend/profiles/role_templates.py` (templates `plant_planner`, `production_supervisor`, `store_manager`, `area_manager`, `procurement_import`, `branch_manager`: scopes, approval rules per spec §6/§8.3, additive), `backend/modules/service.py` (enable preview endpoint `GET /modules/{key}/preview` listing the tables it will use, the data to load and the screens it adds). Test `backend/tests/test_module_readiness_templates.py`.

**Behaviour.** The readiness screen merges the three modules' items (D1-22, D2-21, D3-19) with the core ones, each `done|pending` with its assumptions; the preview of a module says exactly what changes in the semáforo (nothing until data is loaded). Role templates carry the order-approval rule of RET-26 (above 2× suggested ⇒ area manager) and a plant planner who can firm/release but not edit settings.

- [ ] **1. Failing tests:** `test_readiness_lists_items_of_enabled_modules_only`, `test_preview_names_tables_data_and_screens`, `test_templates_created_with_expected_scopes`, `test_store_manager_template_limits_to_one_location`, `test_planner_can_firm_but_not_edit_settings`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(profiles): module readiness, enable preview and role templates for plant, retail and distributor`.

## Task DI-05: Vocabulary and menu emphasis for the three modules

**Lane:** REG · **Effort:** S · **Covers:** spec §7.1, §7.2 (CORE-01 vocabulary) · **Depends on:** B 51; D1-23, D2-22, D3-20

**Files:** Modify `Frontend/src/i18n/translations.ts` (vocabulary keys per profile in es/en/pt: store → "tienda", branch → "sucursal", plant → "planta", "orden de producción", "recomendado" → "sugerido para producir" in plant), `Frontend/src/lib/profileVocabulary.ts`, the menu component (order and home cards only; **nothing hidden**). Tests `Frontend/tests/profile_vocabulary.mjs`, `TSC`, RESP.

**Behaviour.** A manufacture tenant sees "Plan de producción" first in the menu and the PRODUCIR card on Home; a retail tenant "Tiendas"; a distributor "Distribuidor"; all other menu entries remain reachable. Missing keys in any of the three languages fail the test.

- [ ] **1.** Failing node test (three catalogues contain every key; menu order per profile; hidden count is 0) → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(i18n): profile vocabulary and menu emphasis for plant, retail and distributor`.

## Task DI-06: Wave D close

**Lane:** REG · **Effort:** S · **Covers:** program closure · **Depends on:** all D tasks; B 66; C46

**Files:** Modify `docs/` (module guides: one page per module with the capability ids it covers), `CLAUDE.md` (module list and conventions: `order` 40/50/60, route names, the Lane 0 packages). Run the **full** suites here only (owner directive: implementers elsewhere run focused tests): backend `pytest backend/tests -q`, engine `pytest ForecastingCore/tests -q`, golden, `tsc`, frontend node tests, RESP matrix at 360/768/1440 for the three screens.

**Behaviour.** Browser walk-throughs on a throw-away tenant per profile: (plant) load BOM + routings, run MRP, see the capacity overload and the pull-forward, firm and release, report production from a 360 px phone in under 30 s; (retail) load assortment, review and send a 40-line store order in under 2 minutes, allocate a short CEDIS delivery 50/30/20, count a phantom candidate; (distributor) import a shipment with a 3-day slip, see landed cost 13.8608/unit and the FX exposure, register a consignment replenishment of 47 units. Every module toggled off leaves the semáforo identical.

- [ ] **1.** Failing: a checklist test `test_every_necessary_capability_has_a_task_and_a_test` that reads the coverage matrix JSON and fails when a capability id has no task or its task has no test file. **2. Run** → FAIL until the matrix export exists. **3.** Write docs, export the matrix JSON, fix gaps by reopening the owning task. **4. Run** the full suites and the walk-throughs → PASS.
- [ ] **5. Commit** `docs(wave-d): module guides, conventions and close checks`.

## Task DI-07: Core — shared `otb_plan` table and E29 applier

**Lane:** SVC · **Effort:** S · **Covers:** RET-16, DIS-17 (shared data) · **Depends on:** B 13, 47; D3-03

**Files:** Create `backend/planning/otb_plan.py` (table `otb_plan(tenant_id, category, month, planned_sales, planned_end_stock, planned_markdown, start_stock, source, updated_by, updated_at; PK(tenant_id, category, month))`, applier registered with Task 13 for E29 `window_replace`, reader `read_otb_plan(tenant_id, month_from, month_to)`); Modify `backend/db/migrations.py` (core DDL, idempotent), `backend/api/v1/otb.py` (`GET/PUT /otb-plan`). Test `backend/tests/test_otb_plan.py`.

**Why core.** E29 lists two modules (`retail`, `distributor`); a table owned by one module would force the other to read across modules. The table is passive data; the maths and the warnings stay in each module (D2-19, D3-14), computed with `procurement_math.otb.open_to_buy` (D3-03).

**Golden:** identical (new table, nothing in status reads it).

- [ ] **1. Failing tests:** `test_e29_window_replace_replaces_only_the_months_in_the_file`, `test_read_returns_rows_for_range`, `test_viewer_reads_analyst_writes`, `test_source_is_file_when_uploaded_and_user_when_edited`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): shared open-to-buy plan table and E29 applier`.

---

# Coverage matrix (every NECESSARY and NECESSARY-SV capability)

Legend: `Dn-nn` / `DI-nn` are tasks of this plan; `Cnn` / `Bnn` are tasks of the Wave C plan (`2026-12-14-supply-chain-wave-c.md`) and Wave B plan that own the capability, listed first when Wave D only consumes or verifies it. "verify" tasks are DI-03 acceptance checks. CORE rows are owned by Waves B and C; they appear here so the sub-vertical go-live sets of spec §12 can be checked against one table (DI-06 reads this table as JSON).

| Id | Class | Capability (short) | Task(s) |
|---|---|---|---|
| PLT-01 | N | Raw materials and packaging present in status with their own stock (no | D1-11 |
| PLT-02 | N | Multi-level BOM/recipe: UoM per component, scrap %, yield %, batch bas | D1-01, D1-12 |
| PLT-03 | N | Make/buy per item×location; MTS / MTO / ATO strategy per item | D1-13, D1-15 |
| PLT-04 | N | MPS for finished goods with time fences (frozen / slushy / free) | D1-03, D1-16 |
| PLT-05 | N | Time-phased MRP (weekly, daily option): gross-to-net with lead-time of | D1-03, D1-15 |
| PLT-06 | N | Planned production orders → firm → released; `PRODUCIR` action beside  | D1-13, D1-16 |
| PLT-07 | N | Production lot sizing: min batch, batch multiple, fixed vessel batch,  | D1-02, D1-13, D1-15 |
| PLT-08 | N | Lines/work centres with capacity by calendar; RCCP per bottleneck (loa | D1-04, D1-17 |
| PLT-09 | N | Raw-material safety stock, purchase signals and requisitions into the  | D1-12, D1-13, D1-15 |
| PLT-10 | N | Open production orders / WIP as scheduled receipts; consumption reserv | D1-03, D1-16 |
| PLT-11 | N-SV | Shelf life of RM vs planned consumption; FG shelf life and customer MR | D1-08, D1-19 |
| PLT-12 | N-SV | Lots for produced goods (production lot, expiry from production date) | D1-21 (with C36, C38) |
| PLT-13 | N-SV | Co-products and by-products | D1-06, D1-18 |
| PLT-14 | N-SV | Potency / grade-adjusted component quantities | D1-06, D1-18 |
| PLT-15 | N-SV | Campaign / product-wheel rules: minimum run per family, cycle days, ch | D1-08, D1-18 |
| PLT-16 | N-SV | Outsourced operations (subcontracting): send components to a subcontra | D1-07, D1-20 |
| PLT-17 | N-SV | Toll / contract manufacturing for customers (maquila): customer-suppli | D1-20 |
| PLT-18 | N-SV | Garments: matrix BOM (style BOM with size-specific consumption), MTO b | D1-06, D1-18 |
| PLT-19 | N | Plant demand = dispatches to distributors/customers (sell-in), plus cu | C29 (dispatch flows); DI-01; DI-03 |
| PLT-20 | N | Production reporting (actual output, actual consumption, scrap) feedin | D1-21 |
| PLT-21 | N | MRP exception messages: expedite, defer, cancel, release late, below-S | D1-05, D1-15, D1-22 |
| PLT-22 | N | S&OP by product family: demand (units, hours) vs capacity per month; c | D1-04, D1-17 |
| PLT-23 | N-SV | Printed packaging and artwork changes: high MOQ components, obsolescen | D1-07, D1-19 |
| PLT-24 | N-SV | Returnable packaging (bottles, crates, kegs, pallets) as components wi | D1-07, D1-19 |
| PLT-25 | N | Plant KPIs: schedule adherence, capacity utilisation, RM days of suppl | D1-09, D1-22 |
| RET-01 | N | SKU×store forecast with correct σ per store (no linear share), champio | C27, C43; DI-03 |
| RET-02 | N | Demand share per SKU×store learned from history (not one number per st | Wave B (WP-B2); DI-03 |
| RET-03 | N | Ranging / assortment per store with effective dates (listed, delisted, | D2-10, D2-14 |
| RET-04 | N | Store order & delivery calendar (order day, delivery day, cut-off) dri | D2-02, D2-12 |
| RET-05 | N | Presentation (display) minimum, facings and shelf capacity (max); prom | D2-02, D2-11, D2-14 |
| RET-06 | N | Direct-store-delivery (DSD) items vs via-CEDIS, per item×store | D2-03, D2-15 |
| RET-07 | N | DRP: CEDIS gross requirement from time-phased store net needs → suppli | D2-03, D2-15, DI-01 |
| RET-08 | N | Push allocation CEDIS→stores: initial distribution, shortage fair shar | D2-04, D2-16 |
| RET-09 | N | Store pack rounding (inner pack, case, roll cage / tote) | C22, C42 (pack rounding); D2-21 (roll-cage fill) |
| RET-10 | N | Promotions in store orders: uplift, pre-promo build, display stock, po | D2-06, D2-13 |
| RET-11 | N | Phantom inventory detector suggesting counts | D2-05, D2-17 |
| RET-12 | N | Shrink reasons incl. theft/unknown, markdown, waste; shrink rate as pl | D2-18 |
| RET-13 | N-SV | Fresh / perishable daily ordering (newsvendor with waste cost vs lost  | D2-01, D2-12 |
| RET-14 | N-SV | Catch-weight items at store (deli, butcher, cheese) | C14, C36; DI-03 (store use) |
| RET-15 | N-SV | Size/colour replenishment with size curves per store cluster; broken-s | C15, C37; D2-07, D2-20 |
| RET-16 | N-SV | Season buy plan & open-to-buy (pre-season buy by category×month, in-se | D3-03, DI-07, D2-19 |
| RET-17 | N-SV | Markdown / clearance recommendation for end-of-season and slow movers | D2-07, D2-19 |
| RET-18 | N-SV | Pharmacy: lot/expiry FEFO, near-expiry return-to-supplier window, cont | D2-08, D2-20 |
| RET-19 | N-SV | Hardware/home improvement: long-tail intermittent items, special (cust | C25 (routing); DI-03 |
| RET-20 | N-SV | Electronics: short lifecycle NPI with launch allocation, price erosion | D2-16 (launch allocation); CORE-19 lifecycle (Wave C); DI-03 |
| RET-21 | N-SV | Convenience: small frequent drops, DSD-heavy, backroom-less (shelf = s | D2-02, D2-11 |
| RET-22 | N-SV | Omnichannel reservations (online orders reserving store/CEDIS stock, B | C29; DI-03 |
| RET-23 | N | New store opening forecast (clone/reference store with scaling) | D2-02, D2-16 |
| RET-24 | N | Store-to-store rebalancing (lateral transfers) with lane cost | D2-08, D2-16 |
| RET-25 | N | Store KPIs: availability proxy (OSA), weeks of supply, sell-through, G | D2-09, D2-21, D2-24 |
| RET-26 | N | Store manager mobile order review | D2-21, D2-22 |
| RET-27 | N-SV | Customer returns at store (resaleable / not) | C30; DI-03 |
| DIS-01 | N | Multiple suppliers per SKU; selection by landed cost, lead time and re | C02, C21, C41; D3-13 |
| DIS-02 | N-SV | Import plan: PO → shipment/container → BL → milestones (production don | D3-02, D3-12 |
| DIS-03 | N-SV | Landed-cost profile per supplier/origin: freight, insurance, duty % on | D3-01, D3-11, DI-02 |
| DIS-04 | N-SV | Container / truck building and consolidation (20', 40', 40HC; fill tar | C04, C23; D3-12 |
| DIS-05 | N | Customer service levels by segment/channel; fill rate and OTIF per cus | C28; DI-03 |
| DIS-06 | N | Open customer orders and backorders from ERP into committed demand wit | C29; DI-03 |
| DIS-07 | N | Fair-share allocation under shortage by customer priority tier | D3-04, D3-16, DI-02 |
| DIS-08 | N | Customer-specific assortment, exclusive/private-label items, customer  | D3-16, DI-02 |
| DIS-09 | N-SV | Sell-in deal detection: forward buying / order batching by customers,  | D3-06, D3-13 |
| DIS-10 | N | Supersession & interchangeable parts | C13, C35; D3-15 |
| DIS-11 | N | UoM: buy in cases/pallets, sell in units/displays/boxes; price per UoM | C36; DI-03 |
| DIS-12 | N-SV | Lots/expiry/FEFO + MRSL per customer | C16, C36, C38; D3-17; DI-03 |
| DIS-13 | N-SV | Regulatory data for pharma: GTIN, optional serial, sanitary registrati | D3-07, D3-17 |
| DIS-14 | N-SV | Cold-chain handling class and capacity | D3-07, D3-17 |
| DIS-15 | N-SV | Catch weight | C14, C36; D3-17 |
| DIS-16 | N | Excess & obsolescence: ageing buckets, return-to-vendor, transfer-befo | D3-05, D3-15 |
| DIS-17 | N | Open-to-buy per category×month and supplier credit limit | D3-03, D3-14, DI-07 |
| DIS-18 | N-SV | Customer credit status annotating committed demand (credit hold, over- | C29 (credit factor); D3-16 |
| DIS-19 | N-SV | Season plan: pre-season stocking, in-season replenishment, end-of-seas | D3-07, D3-16 |
| DIS-20 | N | Kits/bundles feeding component demand (assemble-to-order at the distri | D1-12 |
| DIS-21 | N | Branch network: CEDIS → branches DRP, transfers, branch order calendar | D2-03, DI-01, D2-15 |
| DIS-22 | N-SV | Supplier price breaks, volume rebates and deals (buy-in windows) | D3-06, D3-13 |
| DIS-23 | N | Supplier performance: OTIF per PO line vs promised date; σ_L per suppl | Wave B (WP-B6), C12, C34; D3-13 view |
| DIS-24 | N-SV | Consignment-out: distributor-owned stock at customer sites (hospitals, | D3-07, D3-18 |
| DIS-26 | N-SV | Customer returns (RMA) and warranty returns; returns to vendor | D3-05, D3-15 |
| DIS-27 | N-SV | Multi-currency imports with FX exposure view (open POs by currency and | D3-01, D3-08, D3-19 |
| DIS-28 | N | Distributor KPIs: fill rate (line/unit), OTIF, turns, days of supply,  | D3-08, D3-19 |
| CORE-01 | N | Business profile + segments (combinable) and preset application with p | B48 presets; DI-04, DI-05 |
| CORE-02 | N | Parameter resolver with provenance (SKU×loc > SKU > supplier×loc > sup | B35, B37 resolver; D1-14, D2-14, D3-10 (module settings carry source labels) |
| CORE-03 | N | Location model: role (`cedis`, `store`, `plant`, `warehouse`, `custome | Wave B location model (WP-B2); DI-01 (roles drive children) |
| CORE-04 | N | Supply type per item×location and sourcing rules: `buy` (primary + alt | C21; D3-13 (landed cost into ranking) |
| CORE-05 | N | Time-phased inventory position (daily 0–28 d, weekly to horizon): on h | C20, C40; D1-16, D3-12 (module supply sources) |
| CORE-06 | N | `DemandSource` Protocol (forecast, committed, dependent/BOM, child loc | B46; D1-12, D1-16, D2-16, D3-16, DI-01 |
| CORE-07 | N | `SupplySource` Protocol + `ModuleManifest` at startup | B45, B46; D1-14, D2-14, D3-10 (manifests) |
| CORE-08 | N | Customer dimension: customer master (segment, channel, priority tier,  | C28; DI-03 |
| CORE-09 | N | Flow & document type on history: `sale`, `dispatch` (sell-in), `consum | C28, C29; DI-03 |
| CORE-10 | N | Returns stored apart from sales (customer returns, returns-to-vendor)  | C30; DI-03 |
| CORE-11 | N-SV | Return forecasting and resaleable returns as supply (after inspection  | C30; DI-03 |
| CORE-12 | N | Units of measure and conversions (base, purchase, sales, production; c | C36; DI-03 |
| CORE-13 | N-SV | Catch weight (dual UoM: counted units + variable weight) | C14, C36; D3-17 view; DI-03 |
| CORE-14 | N-SV | Lots and expiry for every stock origin (received, produced, transferre | C36, C38; D1-19, D1-21, D3-17; DI-03 |
| CORE-15 | N-SV | Minimum remaining shelf life (MRSL) per customer/channel and at receip | C16, C36; D3-17 view; DI-03 |
| CORE-16 | N | Stock status and ownership buckets: available, reserved, quality hold, | B44; D1-20, D3-18 |
| CORE-17 | N-SV | Matrix items: style → variants by attributes (size, colour, flavour, p | C15, C37; D1-18, D2-20 |
| CORE-18 | N | Supersession & interchangeables (old→new with factor and date; two-way | C13, C35; D3-15 view |
| CORE-19 | N | Item lifecycle and NPI: `items.lifecycle_status` (`new`, `active`, `ph | Wave C data (WP-C6); D2-16 (launch fill); DI-03 |
| CORE-20 | N | Calendars: national holidays per country, location working days, suppl | B42; D2-02, D2-12 |
| CORE-21 | N | Multi-currency: item/supplier currency, FX at PO date and at receipt,  | B21, B64; D3-01, D3-11 |
| CORE-22 | N-SV | Multi-company (legal entities) with consolidated view and intercompany | Wave B multi-company (WP-B2); DI-03 |
| CORE-23 | N-SV | Price and promotion as known-future demand drivers; price lists per ch | C26; D2-13, D2-19 |
| CORE-24 | N | Service policy by ABC×XYZ class with editable targets (cycle or fill r | C32; D1-13 (RM service level) |
| CORE-25 | N | Ordering policy: (s,S) split, order days, min order value, truck/conta | C22, C42; D1-13 (rounding) |
| CORE-26 | N | Stockout censoring / lost-sales recovery per location | C27; D2-17 |
| CORE-27 | N | Role templates and approval templates per profile | B52; DI-04 |
| CORE-28 | N | Mobile task flows (PWA): review/adjust/approve suggested order, receiv | Wave E (WP-E1) owns the generic flows; Wave D ships the phone screens D1-26, D2-22, D3-22 |
| CORE-29 | N | KPI framework with formulas per profile (§7.3) | B30, B51; D1-09, D2-09, D3-08, D1-22, D2-21, D3-19 |
| CORE-30 | N | Data contract v2 + readiness score per profile | B30, B51; DI-04 |
| CORE-31 | N | Scale: per-series forecast table, incremental snapshot, ABC-budgeted t | Wave B (WP-B5); D1-15 compute-cost test |
| CORE-32 | N | ERP round trip: receipts, PO status, open customer orders, production  | B21, B62; D1-16 (production order round trip) |
| CORE-33 | N | Exception alerts by role and location (who gets what, when, by which c | Wave E (WP-E1); exceptions lists D1-22, D2-17, D3-12 |
| CORE-34 | N-SV | Storage capacity per location and temperature class (pallet positions, | C04, C23; D3-07, D3-17 |
| CORE-35 | N-SV | Temperature class / handling class per item and location capability (a | Wave B (WP-B2); D3-07, D3-17 |

---

# OPTIONAL capabilities (later section; not part of the first release)

Classified OPTIONAL in spec §0.1 (or OUT). They ship after the three modules are accepted (spec WP-O), each behind nothing but its own screen. What Wave D already provides is listed so the later work stays small.

| Id | Capability | Already provided by Wave D | Remaining work |
|---|---|---|---|
| RET-28 | Planogram import (facings, shelf capacity) | E22 carries `facings`, `planogram_code`, `shelf_capacity_qty` (D2-14) | File format importers per planogram tool |
| RET-29 | Cannibalisation / halo in orders | `retail_assortment` validity windows (D2-10) | Sibling-effect estimator and order adjustment |
| RET-30 | Store clusters for curves and new stores | `reference_locations` on `retail_store_params` (D2-10, D2-16) | Automatic clustering by sales profile |
| RET-31 | Weather as demand feature | none | Feature source and training hook (Wave C26 pattern) |
| RET-32 | Concession / supplier-owned stock in stores | `consigned_in` owner bucket (B44), consignment screens (D3-18) | Store-side workflow and settlement |
| RET-33 | Supplier collaboration (sell-out sharing) | store KPIs (D2-21) | Export format and agreements |
| RET-34 | Roll-cage / truck building per store route | roll-cage fill (D2-21), container maths (C04) | Route-level truck building across stores |
| DIS-25 | Consignment-in | owner bucket `consigned_in` (B44) | Receipt, settlement and replenishment of supplier-owned stock |
| DIS-29 | VMI for customers | consignment min/max maths (D3-07, D3-18) | Customer sell-out feed and replenishment authority |
| DIS-30 | Sell-out collaboration with retail customers | E32 consumption upload (D3-10) | Data-sharing agreements and feeds |
| DIS-31 | Sales-rep / route view (pre-venta) | customer items, credit flags (D3-16) | Rep route model and mobile order suggestion |
| DIS-32 | Tariff / duty change scenario | landed-cost engine with duty % (D3-01, D3-11) | Scenario UI over open POs |
| DIS-33 | Serialisation reporting (ANMAT/ANVISA) — OUT of scope | GTIN and registration data (D3-07, D3-17) | National systems integration (not planned) |
| PLT-26 | Yield learned from the `quality` module | `plant_yield_obs` (D1-21) | Cross-module read through a core Protocol |
| PLT-27 | Finite-capacity scheduling / sequencing optimiser | RCCP (D1-04, D1-17), sequence display (D1-08) | Optimiser |
| PLT-28 | DDMRP buffers | none | Alternative policy |
| PLT-29 | Probabilistic BOM / configurable products | none | Option-mix model |
| PLT-30 | Hazmat storage compatibility | `hazmat_class` (spec §8.2) | Compatibility matrix and storage checks |
| PLT-31 (remainder) | Cost-based choice of lot-sizing rule per item | rules `lfl|poq|fixed|ww` shipped (RD2, D1-02, D1-15) | Automatic rule recommendation by cost |

