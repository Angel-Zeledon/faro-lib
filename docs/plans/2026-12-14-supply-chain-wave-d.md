# Supply-chain Wave D (profile modules: plant, retail, distributor) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship the three profile modules **complete**: everything marked NECESSARY or NECESSARY-SV in `docs/specs/2026-12-14-business-profiles-capabilities.md` for the `plant` (PLT), `retail` (RET) and `distributor` (DIS) profiles is in the first release of its module (or of the core fix it needs); OPTIONAL items are listed in the last section and ship after. Modules stay OFF until a company enables them, write only their own tables, and **no number moves silently**: a company without the module or profile sees a different semáforo number only (a) through a parameter it chose (a preset it declared, a value or item field it entered), or (b) through a named core correction that carries a `Golden:` line, golden fixture data that exercises it and a "Ver por qué" explanation (RD22). There are no feature gates and no plan comparison.

**Architecture:** Pure maths goes into **new** `ForecastingCore/forecasting_core/` packages that no Wave B task touches: `mrp/` (BOM levels, explosion, lot sizing, gross-to-net, RCCP, exceptions, process-industry and garment maths), `drp/` (time-phased network netting), `retail/` (newsvendor, presentation stock, delivery calendar, allocation, phantom inventory, promo build, fashion, pharmacy), `procurement_math/` (landed cost, shipments, OTB and credit, supplier scoring, ageing, deals, seasons, consignment, regulatory, FX exposure), `kpis/` (formulas of spec §7.3). Orchestration, tables, routes and sources live in `backend/modules/{plant,retail,distributor}/` (one `manifest.py` each, `ModuleManifest` from Task 45) and contribute to the status computation only through the registered `DemandSource` / `SupplySource` Protocols; the few places where core itself must change (raw materials in status, `PRODUCIR`, presentation floor, store review calendar, children demand, extension Protocols and the tenant-erasure registry) are separate **SVC-lane** tasks that run serially behind Wave C-int (C40–C45). Frontend screens use the responsive primitives (`Dialog`, `ResponsiveTable`, `ChartFrame`) and `translations.ts` es/en/pt.

**Tech Stack:** Python 3 / FastAPI / psycopg2 / Postgres (faro_db), numpy only inside `ForecastingCore` (pandas stays out of the new packages), Next.js 14 + TypeScript frontend.

**Spec:** `docs/specs/2026-12-14-business-profiles-capabilities.md` (§2 RET, §3 DIS, §4 PLT, §5 combining, §6 presets, §7 KPIs, §8 checklist, §9 WP-D1a/D1b/D2/D3, §12 go-live sets, §13), `docs/specs/2026-12-14-data-contract-v2.md` (E12, E16–E19, E22, E23, E25–E32), `docs/plans/2026-12-13-supply-chain-roadmap.md` (Wave D, principle 6), `docs/plans/2026-12-14-supply-chain-wave-b.md` (interfaces named below), `docs/plans/2026-12-14-responsive-wave.md` (Tasks 4, 5, 7).

**Precondition:** Wave B is merged (at least Tasks 1, 11, 12a, 13–17, 21–24, 30, 37, 38, 40–48, 51, 52, 64–66). Wave C is planned in `docs/plans/2026-12-14-supply-chain-wave-c.md` (tasks `C01…C50`; `B<n>`/`C<nn>` below are those task numbers). Tag-to-task map used in this plan's dependency columns: time-phased position / PO `expected_date` → **C20**; ordering policy, rounding, containers → **C22**; promo and price features → **C26**; store series σ and rollup → **C27 / C43**; customers, flows and open orders → **C28 / C29**; σ_L per route → **C34**; supersession → **C35**; UoM, catch weight, MRSL → **C36**; size curves → **C37**; lots across origins and recall lookup → **C38**; the serial C-int lane → **C40–C45** (a Wave D task that says C45 waits for the whole lane); customer service metrics and OTIF → **C09 / C28**, committed demand with credit factor → **C29**; ordering adapter and calendar fields (`next_order_date`, `order_day_blocked`, `urgent_exception`, `order_up_to_qty`) → **C22 / C42**; alternate-source adapter → **C21 / C41**. **Wave C is being revised in parallel** and adds tasks that Wave D consumes and refers to **by title** (ids are reconciled by the controller before dispatch, see RD27): *special and project orders (RET-19)*, *online reservations as a channel (RET-22)*, *store pack and roll-cage rounding (RET-09)*, *allocation under shortage by tier with credit-hold skip (DIS-07, DIS-18)*, *consolidation of containers (DIS-04)*, *price lists (CORE-23)*, *storage capacity per location and temperature class (CORE-34)*, *per-customer availability and MRSL (CORE-15)*. **ForecastingCore Lane 0 tasks need none of this.**

**Task ids:** `D1-nn` plant, `D2-nn` retail, `D3-nn` distributor, `DI-nn` cross-cutting integration. Worktree/branch/DB use the id in lower case (hyphen → underscore for the database name): `sc-d1-03`, `sc/d1-03-<slug>`, `forecasting_d1_03`. `DI-00` → `sc-di-00`, `forecasting_di_00`. `DI-02a` → `sc-di-02a`.

---

## Global Constraints (bind every task)

Adapted from Wave B's Global Constraints (same numbering where the rule is unchanged); additions are 15–19.

1. Code, comments, identifiers, test names, commit messages and docs in **English**. Every user-visible string goes through `Frontend/src/i18n/translations.ts` (keys English; **es, en and pt** values). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text. The backend returns codes and params, never Spanish; backend-only files (templates, exports, PDFs) take Spanish from a backend locale catalog keyed by code (`backend/contract/locale_es.py`; a module adds its codes in its own `locale_es.py` that the catalog discovers — the discovery is built by DI-02a; until it merges, a task adds its codes to `backend/contract/locale_es.py` additively). **Every reason, message or error code a task introduces gets es, en and pt keys in that same task** (rule 22).
2. Read `CLAUDE.md` first. pandas/numpy/pyarrow only in `backend/dataframes/`, `backend/utils/temporal_agg.py`, `backend/workers/runner.py` (`test_no_pandas_in_backend.py`). Every parquet read/write goes through `backend/dataframes/` functions. Maths and pure rules in `ForecastingCore`. **Never touch `backend-rs/`.** No feature gates, no `require_feature`, no plan comparison; `backend/entitlements/plans.py` numbers unchanged. Optional modules stay OFF by default, write only their own tables, add no column to core tables; **core never imports a module** (`test_core_never_imports_modules.py` keeps passing).
3. Worktree per task, from the integration branch: `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-d<id> -b sc/d<id>-<slug> feat/supply-chain-qw` (`<id>` as in "Task ids" above). Never edit the main checkout nor another task's worktree.
4. Own database per task (backend tasks only): `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_d<id>"` (ignore "already exists"). An empty DB self-bootstraps through `run_all()`. ForecastingCore Lane 0 tasks need no database; the three DDL tasks (D1-10, D2-10, D3-09) and every backend task need a task database.
5. Commands (Git Bash). `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-d<id>`, `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Verify once: `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -c "import forecasting_core;print(forecasting_core.__file__)"` prints a path inside `$WT`.
   - **BT** (backend tests, from `$WT/backend`): `SECRET_KEY=wave-d-test-secret-key-0123456789abcdef FRONTEND_URL=http://localhost:5000 DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_d<id> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <paths> -q`
   - **ET** (engine, from `$WT/ForecastingCore`): `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest tests/<named files> -q`. **Owner directive: implementers run focused tests only** (the named files of the task plus the GOLD/module suites a task names). Full suites run once per wave, by the controller (DI-06).
   - **GOLD**: `BT tests/golden -q`. Mandatory for every task that touches `backend/inventory/`, `backend/planning/`, `backend/profiles/`, `backend/modules/` (the loader/registry, not a module's own files), `ForecastingCore/forecasting_core/policy/`, `backend/forecast_store/` or `backend/workers/runner.py`. A module's own files are covered by that module's tests and by `test_module_off_changes_nothing` (D1-14, D2-14, D3-10).
   - **TSC**: from `C:/Users/Jahir/Documents/forecasting/Frontend`: `npx tsc --noEmit -p $WT/Frontend/tsconfig.json` (or junction `$WT/Frontend/node_modules` → main checkout's; never `npm install`).
   - **RESP**: the responsive browser check of the responsive wave (Task 1 suite) for the screens a UI task adds, at 360, 768 and 1440 px.
6. Do not start dev servers (8010/8011/5000 are shared; the jobs table IS the queue).
7. TDD: failing test first for every behaviour change. Tests assert state with direct DB queries; every new mutating route has a permission pair (viewer 403 + state unchanged, analyst success; admin-only routes: viewer 403 + analyst 403 + admin success); no either/or asserts; quota/rate tests set `settings.testing_mode = False` themselves; fixtures `test_tenant`, `auth_headers`, `analyst_headers`, `viewer_headers`. Pure-maths tests assert the **hand-derived numbers written in the task**. Tolerance: `pytest.approx(rel=0, abs=1e-6)` against the full-precision value; where a task prints a value rounded to 4 decimals (`43.1667`), the test asserts the full-precision value or states `abs=5e-5` on that line — never the printed value at `1e-6`.
8. **Golden rule (no silent number moves, RD22).** A golden diff is allowed only for the rows/fields a task's **Golden** line names. Added keys go into `backend/tests/golden/ALLOWED_NEW_FIELDS.json` in the same commit. Golden files are rewritten only with `python -m tests.golden.capture --write`; the diff summary goes in the commit body under a `Golden:` line. Any `date.today()`/`datetime.now()`/`CURRENT_DATE`/`NOW()` a task adds on the status path goes through `backend/planning/clock.py`. **Wave D rule:** a tenant with every module OFF and no profile declared must produce a golden identical to Wave C-int's (F1–F4, R1, F5), row by row, unless the task's Golden line states which of two cases applies: **(a)** the number moves only through a parameter the tenant chose — a resolver parameter whose **default is off** and whose preset turns it on (`dependent_demand`, `store_policy`, `fresh_ordering`, `promo_build`, `shrink_as_demand`, `drp_children`, `lifecycle_rundown`; see the RD22 table) — or an item field the tenant itself filled (`supply_type='make'`, `product_type`); or **(b)** a core correction applied to everyone, with a named `Golden:` line, golden fixture data that exercises it and the in-app "Ver por qué" text. Module-ON or profile-declared behaviour goes into a **new** fixture, never into an old one: F-plant (created by D1-11), F-retail (D2-11), F-dist (D3-10), F-combined (DI-03), each captured with its module enabled in the capture tenant (D1-11 extends `tests/golden/capture.py` additively with an `enabled_modules` entry per fixture).

9. Provenance: every value a task introduces carries its source in `user | file | sync | supplier_rule | learned | derived | preset | default`; `ASSUMED_SOURCES = {preset, default}`; "Ver por qué" shows it. A planned order, a suggestion or a KPI says which inputs were assumed.
10. **Migrations.** `backend/db/migrations.py` is **not edited** by any Wave D task. A module's tables are its `MIGRATIONS` list, registered by its `manifest.py` (Task 45); tables the status path reads go into the manifest's `status_input_tables`. The only core DDL of Wave D is **DI-07** (`otb_plan`), appended to `backend/planning/migrations.py` (`STATUS_INPUT_TABLES` unchanged). Every DDL idempotent (`IF NOT EXISTS`), table names prefixed `plant_` / `retail_` / `dist_`, `tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE` on every table, no silent `NOT NULL DEFAULT` that looks like data. Module DDL rules: rule 20. **Cache invalidation:** every module state change that affects status calls `status_snapshot.bump(tenant_id, reason)` in the same transaction (or lists its table in `status_input_tables`); every task that adds a reader appends it to `test_the_tables_the_computation_reads_are_all_watched` and adds a test "change X → `ensure_fresh` recomputes".

11. **Shared registries** (`backend/main.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts`, `backend/service_config/registry.py`, `backend/tests/test_module_manifests.py`): additive edits only; the controller merges them in lane order. Module routers are mounted by their manifest (Task 45) — `main.py` is not edited by a module task; the single exception is **DI-07** (`backend/api/v1/otb.py` is a core router, mounted with one additive `include_router` line, REG). New router tags are classified in `EXPOSED_TAGS`/`INTERNAL_TAGS`; a non-DELETE write with no inverse goes into `DESTRUCTIVE_WRITES`. Regenerate `Frontend/src/data/public-api.json` and `mcp-tools.json` in the task; the controller regenerates after each merge instead of hand-merging generated files. Never add re-exports to package `__init__.py` files; the five new `forecasting_core` packages (`mrp`, `drp`, `retail`, `procurement_math`, `kpis`) already have their docstring-only `__init__.py` (controller commit 21ee0889), so **no task creates a package `__init__.py`** (a module folder's `__init__.py` is created by its DDL task).

12. Back-compat: every v1 endpoint keeps its response shape (new keys only); the trial path gains no question; sessions stay permanent.
13. Commits: conventional (`feat(plant): …`, `feat(mrp): …`, `test(retail): …`), small, each ending with:
    ```
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push, no merge (the controller merges).
14. **Data backfills never run at boot.** Wave D modules start empty; no task backfills. A module's derived data (planned orders, MRP runs, phantom candidates) is computed by an explicit user action or the worker's daily loop, never at import or at boot.
15. **Lane 0 rule (ForecastingCore Lane 0 tasks: D1-01 … D1-09, D2-01 … D2-09, D3-01 … D3-08).** Such a task creates **new files only** (a module file inside an existing new package under `ForecastingCore/forecasting_core/`, and its test file under `ForecastingCore/tests/`), imports nothing from `backend/`, imports from `forecasting_core` only the files named in its task (and, for D2-03, D2-09 and D3-08, the Lane 0 files of an earlier Lane 0 task it depends on), and touches **no existing file** (the "Existing files touched" line says `none`). It needs no database, no Wave B or Wave C task and may run today in parallel with everything else. It never edits `forecasting_core/policy/` (Task 33 moves files there) nor `forecasting_core/procurement/` (existing quote-comparison package; the new package is `procurement_math/`). The three **DDL tasks** (D1-10, D2-10, D3-09) create new files under `backend/modules/<key>/` only (no `manifest.py`) and their tests need a task database (rule 20).

16. **Module rules.** A module reads core only through core service functions and the Protocols; it never runs SQL against a core table and never adds a column to one. It may **call a core public writer** (`lot_service`, `stock_count_service`, `transfer_service`, `po_approval_service`) only on an explicit user action and the call is audited with the module key. A module screen answers 409 `module_not_enabled` while the module is off (`module_user`, as `quality`). Every route: reads need a signed-in user; writes need analyst or above; settings and enabling need admin.
17. **Responsive UI.** Every screen works at phone < 700, tablet 700–1279, desktop ≥ 1280 using the primitives of the responsive wave: `ResponsiveTable` (column `priority`, phone `card` roles) for every table, `Dialog` for every modal (`phone: 'sheet'` for quick edits, `'fullscreen'` for forms with > 6 fields), `ChartFrame` (with "Ver tabla" fallback) for every chart. No new local `narrow ? … : …` fork. Touch targets ≥ 44 px; floor and store flows usable one-handed at 360 px.
18. **Vocabulary.** UI labels come from `term(concept, profiles)` (Task 51) where the concept exists in spec §7.1, otherwise from `modules.<key>.*` keys. Nothing is hidden by profile: menu order only.
19. **Assumptions are labelled.** The † values of spec §6 enter code as `PresetValue(..., unverified=True)` data (Task 48); no Wave D task hard-codes one.
20. **Module DDL (RD24).** Follow what `quality`, `procurement` and `pricing` do: the tables live in the shared schema, qualified by the module prefix (`plant_`, `retail_`, `dist_`) — no new Postgres schema —, are a list of `(name, sql)` migrations registered by the manifest, and every statement is idempotent. **No foreign key to any core table except `tenants(id)`**: a module's migrations run (manifest loop in `run_all()`) *before* the Wave B masters (`masters_v2_migrations`) and `planning/migrations.py`, so an FK to `items`, `locations`, `production_orders` or `customers` fails a virgin-database bootstrap under `strict=True`; module tables reference core rows by code (`TEXT`). FKs between a module's own tables are allowed. A DDL task exports its tables, children before parents, as `TENANT_TABLES` in its `migrations.py`. DDL tests run in a scratch **schema** `ddl_scratch_<uuid>` with `SET search_path TO <scratch>, public` (so `tenants` resolves), dropped in teardown, never in `public` (tables left in `public` break `test_tenant_data::test_delete_order_covers_every_tenant_scoped_table`, `test_tenant_cascade_fk` and `test_schema_language` for that task database). While a module folder has no `manifest.py`, its loader test asserts that the module's key is **absent** from `load_manifests()` keys (never "exactly three modules"); the manifest task deletes that test.
21. **Tenant erasure and export (RD21).** `ModuleManifest.tenant_tables: tuple[str, ...]` (children → parents; added by DI-00) is the only place a module's tables are named for erasure and portability export; `backend/tenants/data_export.py` reads it through the planning registry (`backend/planning/registry.py`), so core never imports a module and the data of a switched-off module is still exported and erased. A core table (`otb_plan`) goes into `_DELETE_ORDER` and the export list directly. **Every task that creates tables lists them there and adds a test** that `delete_tenant` removes their rows and `build_export_zip` contains them; its focused set includes `tests/test_tenant_data.py tests/test_tenant_cascade_fk.py`.
22. **Codes are translated where they are introduced.** Every reason, message or error code a task introduces (`capped_by_shelf`, `promo_build`, `reserved_exclusive`, `shipment_delay`, `too_late_for_mrsl`, `mrp.exception.*`, `reason_required`, `order_firm`, `contract.row.exactly_one_of`, `contract.row.unknown_ref`, `objetivo_preseason`, …) is written in its Behaviour and gets es, en and pt values in the same task (`translations.ts` for UI text, the backend locale catalog for backend-only text), additive. A backend task with no Frontend file in its list still adds the `translations.ts` keys; `test_translations_have_es_en_pt` must stay green.

## Review Focus

1. **Counted once** when all three profiles run together (spec §5.5): a store's sell-out is demand once at the store, a CEDIS's children requirement is not added to a forecast of the same flows, the plant never forecasts what the CEDIS requires of it. Test in DI-03 (`test_combined_example_counts_each_flow_once`).
2. **Raw materials without sales** are never stock 0: an RM with stock 500 and no sales row appears in status, an RM that was never reported is `SIN_DATOS`. Test in D1-11.
3. **Frozen zone**: a re-run of MRP never moves a firmed order inside the frozen fence and never silently changes one in the slushy fence. Tests in D1-03 (maths) and D1-16 (persisted).
4. **A module switched OFF mid-flight** (plant with open planned orders): status returns to Wave C-int numbers, data stays, switching ON again restores. Tests `test_module_off_changes_nothing` and `test_toggle_off_on_keeps_data` in D1-14 / D2-14 / D3-10.
5. **Currency in landed cost**: USD supplier, MXN tenant — landed cost converted at the FX of the PO date; the receipt's FX shows as variance; a missing rate yields a `≥` lower bound, never a drop. Tests D3-01 and D3-11.
6. **Erasure**: deleting a tenant removes every module table and the export contains it, also for a module that is switched off (DI-00; tests in D1-14, D2-14, D3-10, DI-07).
7. **No silent number moves**: every core task that can change a number for a module-OFF, profile-less tenant states case (a) or (b) of RD22 in its Golden line and ships a fixture with the triggering data.

## Rulings on spec conflicts (binding; cited as RD<n>)

- **RD1** *Folders.* The spec puts MRP/newsvendor/allocation/OTB maths in `FC/policy/{mrp,newsvendor,allocation_push,otb}.py` and `FC/procurement/`. Wave B Task 33 moves files in `forecasting_core/policy/`, and `procurement/` already holds quote comparison. Wave D uses the new packages `mrp/`, `drp/`, `retail/`, `procurement_math/`, `kpis/` (mapping: `policy/mrp.py` → `mrp/netting.py`, `policy/newsvendor.py` → `retail/newsvendor.py`, `policy/allocation_push.py` → `retail/allocation.py`, `policy/otb.py` → `procurement_math/otb.py`). The tests named in the spec move with them.
- **RD2** *Wagner-Whitin.* Roadmap D1 lists "bounded Wagner-Whitin"; spec PLT-31 classes it O. The maths costs O(n·span) and is one dispatch line, so it ships in the first release (D1-02, D1-15) with a default span bound of 8 periods; PLT-31 stays in the OPTIONAL section only for what remains (cost-based selection of the rule per item). The E08 `lot_sizing_rule` enum is `lot_for_lot | fixed_batch | poq` (Wave B Task 4) and is not amended: `ww` is chosen module-side, per item in `plant_item_params.lot_rule` or for the plant in `plant_settings.default_lot_rule` (RD25).
- **RD3** *Production orders.* Spec PLT-06 says "CORE (action) + MOD plant (orders)"; Wave B R15 made `production_orders` a core table holding **ERP-loaded** open orders. Orders **created by StockAI** (planned → firm → released) live in the module table `plant_planned_orders` (a module cannot write a core table). The module's `SupplySource` unions both; release exports CSV/ERP and, when the ERP later returns the order, Task 21's loader creates the core row and the module marks its own row `confirmed_by_erp` (no double count: the source drops a planned order whose `order_ref` exists in `production_orders`).
- **RD4** *Module writes into core.* Spec lines such as PLT-12 (lot on completed order), RET-11 (count task), RET-08/DIS-16 (transfer proposal) and RET-18 (controlled-item approver) ask a module to create core rows. Ruled by Global Constraint 16: through the core public writer, on an explicit user action, audited; never SQL.
- **RD5** *Children (DRP) demand.* Spec §5.3 makes `children` a core source, RET-07 says "MOD retail", DIS-21 says core. Ruled: core (DI-01), because a distributor with branches and no retail module needs it; the retail module supplies the **trace screen** (D2-15) and the store-side inputs (assortment, presentation).
- **RD6** *Presentation, fresh and promo logic live in status.* RET-05/13/10/21/23 are "MOD retail (params via CORE-02)" but change the recommended quantity, which only the status pass computes. The maths is pure Lane 0 code (`retail/`); its consumption is three SVC-lane tasks (D2-11, D2-12, D2-13) that read **ParamResolver** parameters (`display_min_qty`, `max_qty`, `backroom_max_qty`, `order_frequency`, …) which Wave B already stores in core columns (E08, Task 11/14/37). The module owns what a store *has* (assortment E22, DRP trace, allocation, phantom, OTB, markdown); core owns the order-up-to arithmetic. No promo/presentation number changes for a tenant that sets none of those parameters **and** has not turned on the matching resolver switch of RD22 (`store_policy`, `fresh_ordering`, `promo_build`).
- **RD7** *Extension Protocols needed by acceptance criteria.* DIS-08 ("exclusive stock not available to others"), DIS-03 ("landed cost used in scoring and valuation") and DIS-19 (pre-season stocking) cannot be met with `DemandSource`/`SupplySource` alone. **DI-02a** adds three Protocols to `backend/planning/protocols.py` and the manifest/registry plumbing: `AllocationRuleSource` (item/customer eligibility), `UnitCostSource` (landed unit cost for purchase valuation and alternate comparison) and `TargetFloorSource` (a time-windowed target-stock floor, which *constrains* and never adds demand, spec §5.3 "season_plan, otb: constrain, do not add"). **DI-02b** adds the core consumers, limited to: customer allocation (`backend/inventory/allocation_service.py` over `allocation_core.py`), purchase-plan and PO valuation (`purchase_plan_service.py`, `roi_service.py`, `order_valuation.py`), the C21 alternate-source adapter (`backend/planning/alternates.py`) and the order-up-to floor. Core stock valuation (dead capital) stays FOB×FX; module screens value with the landed cost (RD14).
- **RD8** *Landed-cost insurance.* The user formula is landed = FOB + freight + insurance + duty%·CIF + broker with insurance quoted as "% of CIF". CIF includes insurance, so the closed form is used: `insurance = r·(FOB + freight) / (1 − r)`, `CIF = FOB + freight + insurance`. (At r = 0.3 % the closed form exceeds `r·(FOB+freight)` by the factor `r/(1−r)` = 0.3009 % of that amount, i.e. 9.03e-6 × (FOB+freight); fixtures below use the closed form.)
- **RD9** *Critical fractile.* `CR = cu / (cu + co)` with `cu` = margin lost per missed unit and `co` = cost of an unsold unit net of salvage plus waste handling. Spec RET-13's "margin 30 %, waste 70 %" ⇒ CR = 0.30: the order quantity is the **0.30-quantile** of demand over the covered days (below the median, because waste costs more than a lost sale), not the 0.30-complement.
- **RD10** *Garments "cut lot of 4 markers".* A marker is one size-ratio layout (1:2:2:1 = 6 garments per layer). "600 units ⇒ 4 cut lots" is read as 100 layers spread in lots of at most `max_layers = 25` ⇒ 4 cut lots. Units are rounded **up** to whole layers.
- **RD11** *Pacing co-product.* When the recipe does not declare a pacing output, the pacing product is the one that needs the **largest run** (so no co-product is short); a declared pacing product wins and any shortfall of the others is reported, never hidden. A by-product never paces a run.
- **RD12** *Rows owned by other waves versus rows Wave D builds.* Spec §9 assigns RET-12 (shrink reasons, core) to no work package; it is **D2-18**. The coverage matrix splits the capabilities that point at core in two lists. **(a) Owned wholly by Wave B or C** (Wave D adds one acceptance check each in DI-03; the test count equals this list's length): RET-01, RET-02, RET-09 (store pack and roll-cage rounding), RET-14, RET-19 (special and project orders), RET-22 (online reservations), RET-27, PLT-19, DIS-05, DIS-06, DIS-10, DIS-11, DIS-12, DIS-15, DIS-23, CORE rows named by the sub-vertical go-live sets. **(b) Built by Wave D** and verified by their own tasks (DI-03 does not re-test them): RET-06 (D2-03, D2-15), RET-20 (DI-08), DIS-07 (D3-16 over the core allocation of Wave C), DIS-09 (D3-06, D3-13), DIS-14 (D3-07, D3-17), DIS-18 (D3-16 over C29), DIS-26 (D3-05, D3-15), and every other row with a Wave D task id. The matrix names the owner of every row; an owner that does not implement a row is a defect found by DI-06 (rule: *a row's owner is a task whose Behaviour implements it*, RD23).

- **RD13** *Retail markdown vs pricing module.* RET-17 suggests reading `modules/pricing/clearance.py` "via a core Protocol". Ruled: no cross-module read; retail owns a small markdown ladder (`retail/fashion.py::markdown_step`) that respects the minimum margin. The pricing module stays an independent module.
- **RD14** *Distributor valuation.* Landed cost feeds scoring and PO valuation through `UnitCostSource` (core, DI-02b) and **the module's own valuations**: ageing value (D3-15), OTB consumption (D3-14) and the distributor KPIs (D3-19) use the landed unit cost from `dist_landed_runs` when one exists, labelled `landed` (else FOB×FX, labelled `fob`). Core dead-capital screens stay FOB×FX; no core stock valuation changes (RD7). DIS-03's "valuation" is therefore met for purchasing and for every module screen without a core change.
- **RD15** *MRP buckets.* Weekly buckets by default; a daily option for the **whole horizon** (`bucket_days ∈ {1, 7}`, one setting per plant, daily horizon ≤ 28 periods; mixed daily-then-weekly buckets are not supported by D1-03). Fences are stored in days and converted: `periods = ceil(days / bucket_days)`.
- **RD16** *Preset values.* †-marked presets (frozen 7 d, slushy 28 d, production LT 3 d, store lane 2 d, substitution transfer 50 %, …) are consumed from Task 48 data; where Task 48 does not yet carry a value that a Wave D task needs, that task adds it to the module settings table with source `default` and the readiness screen lists it as "supuesto".

- **RD17** *Overlap with the Wave C plan.* The Wave C plan (written after the first draft of this one) already owns: container/pallet/top-up maths (C04, `business/container_plan.py`), alternate-source ranking and share split (C02), supplier OTIF/σ_L (B6, C12, C34), customer fill/OTIF (C09), supersession (C13), catch weight and purchase units (C14), size-curve learning and split (C15), MRSL (C16) and recall lookup (C38). Wave D **consumes** them and does not re-implement them: D2-07 keeps only `broken_size` and `markdown_step`; D2-02 has no `is_order_day` (C03 `next_order_date`); D3-02 only milestones and order-by date; D3-04 only split compliance and tier allocation; D3-05 no supersession; D3-07 no catch weight or recall; D3-12 calls C04/C23; D3-13 feeds landed cost into C02 through `UnitCostSource`. The further overlaps, one line each (which code is consumed, which number is authoritative):
  - `inventory/allocation_core.py` (tier allocation, micro-units, supply-by-date feasibility; DIS-07 "EXISTS, advisory") is the allocation engine; D3-04 keeps only `round_allocation_to_packs`, D3-16 calls the core allocation service (extended by Wave C *allocation under shortage by tier with credit-hold skip*); D2-04 `allocate_shortage` is the CEDIS→stores presentation-gap split, a different problem (stores, not customers).
  - C37 `size_curves` (core table, E33 applier) holds uploaded and learned curves; D2-10 has no `retail_size_curves`.
  - C42 `next_order_date`, `order_day_blocked`, `urgent_exception`, `order_up_to_qty` are the only calendar fields; D2-12 adds none.
  - C03 `reorder_policy.order_up_to` is the (s,S) level; D2-02 names its function `presentation_order_up_to`.
  - Wave B Task 37 (display_min floors SS, max_qty caps position+order) stays for every row that D2-11 does not take over (`store_policy='store'`).
  - `inv/price_break_service.evaluate_step_up` decides price-break step-ups; D3-06 `price_break_order` is the all-units EOQ variant and never replaces it.
  - `forecast_core.evaluation.metrics.wape` and `bias` are the evaluation metrics; D1-09 `wape` is the same formula over sums and `forecast_bias_pct` has the sign convention `(Σforecast − Σactual)/Σactual`; the two never feed each other.
  - C01 phased netting and D2-03 `drp.netting`: C01 is the single-location position projection of status; `drp` is the network offset of store needs, and for D2-15 the CEDIS PO numbers come from core status (C40); `offset_needs` supplies only the pegs.
- **RD18** *Shared KPI formulas.* `kpis/common.py` (D1-09) takes **counts and sums**; the services that own order lines compute those counts with Wave C09 (`line_fill_rate`, `otif`), so the two never disagree.
- **RD19** *Shared OTB table.* E29 `otb_plan` lists two modules; a table owned by either would be read across modules. It is a passive core table (DI-07, DDL in `backend/planning/migrations.py`, erased through `_DELETE_ORDER`); the maths stays in `procurement_math/otb.py` (D3-03) and each module owns its own warnings (D2-19, D3-14). The table stores the plan **without** `on_order`; consumption subtracts every open PO line, so an order is never counted twice (D3-03).

- **RD20** *Lane 0 already in flight (frozen interfaces).* D1-06, D1-07, D1-08, D1-09, D2-01, D2-02, D2-06, D2-08, D2-09 are being implemented; their interfaces change only by the review's Minors recorded in their text: `bias` → `forecast_bias_pct` (D1-09), `order_up_to` → `presentation_order_up_to` (D2-02), a lot is usable **through its expiry day** (D1-08), plus the small definitions the review lists (D1-06 `unmet_by_product`, D1-07 `transit_to_days`, D2-01 `NormalDist` and `None` returns, D2-02 `effective_display_min`, D2-06 horizon, D2-08 donor ranking). The five package `__init__.py` files exist (commit 21ee0889); no task creates one.
- **RD21** *Tenant erasure and portability.* `ModuleManifest` gains `tenant_tables: tuple[str, ...]` (children → parents) in **DI-00**; `backend/tenants/data_export.py` reads it through the planning registry for both `delete_tenant` and `build_export_zip` (module tables first, then the core list), regardless of whether the module is enabled; core never imports a module. Core tables created by Wave D (`otb_plan`) are added to `_DELETE_ORDER` and the export list directly. `test_delete_order_covers_every_tenant_scoped_table` compares the live schema with `_DELETE_ORDER ∪ manifest tenant_tables` (it is never narrowed); a new test asserts every module-prefixed table with `tenant_id` is declared by its manifest and listed children-first. The existing `quality_*`, `procurement_*`, `pricing_*` entries stay in `_DELETE_ORDER` (a duplicate is tolerated, deleted once).
- **RD22** *Golden: no silent number moves.* Same principle as Wave C. For a tenant with every module OFF and no profile declared, a number changes only (a) through a parameter the tenant chose (default off; the preset of the profile it declared turns it on; the value is labelled `default` or `preset` in "Ver por qué") or (b) through a core correction applied to everyone, with a named `Golden:` line, a fixture with the triggering data and the "Ver por qué" text. Per task:

  | Task | Number it can move | Case | Switch / rule | Default; preset that turns it on |
  |---|---|---|---|---|
  | D1-11 | new rows for raw materials (stock, no sales); `product_type` field on every row | (a)+(b) | rows appear only for items the tenant typed `raw_material`/`packaging`/`component`/`semi_finished` or that are BOM children (finished goods with stock and no sales: unchanged); `product_type` is an added key, not a number | n/a; F1–F4, R1, F5 contain none (asserted) |
  | D1-12 | dependent demand on BOM components | (a) | `dependent_demand` | off; `manufacture` on |
  | D1-13 | `PRODUCIR` action and batch rounding; RM safety stock from dependent variability | (a) | item field `supply_type='make'` (tenant-entered); RM σ only with `dependent_demand` on | `buy` default; none |
  | D2-11 | presentation floor/cap/promo display at store rows | (a) | `store_policy` | `b37` (today's Task 37 behaviour); `retail` → `store` |
  | D2-12 | review period from delivery days; fresh newsvendor | (a) | `store_policy` (calendar), `fresh_ordering` | `off`; `retail` → store policy, `grocery_fresh` overlay → `newsvendor` |
  | D2-13 | promo build and post-promo dip | (a) | `promo_build` | off; `retail` on |
  | D2-18 | learned shrink demand; new reason labels (labels are additive) | (a) | `shrink_as_demand` | off; `retail` on |
  | DI-01 | children replace the parent forecast | (a) | `drp_children` | off; `retail` and `distribute` presets with branches on |
  | DI-02b | none without a module source | — | sources are registered by enabled modules only | no source ⇒ today's value |
  | DI-08 | order cap during phase-out | (a) | `lifecycle_rundown` | off; `electronics`/`hardware` overlays on |
  | D1-14 … D3-22 | none with the module OFF | — | `test_module_off_changes_nothing` | OFF |

  Every row's task adds a fixture in F-plant / F-retail / F-dist / F-combined with the triggering data **and the switch on**, and a test that the same data with the switch off equals Wave C-int's number. The switches are `ParamSpec`s registered additively in the resolver (Task 35/37 pattern) with preset data in Task 48's files (`unverified=True` where the value is a †).
- **RD23** *The coverage matrix is truthful.* A row's owner is a task whose Behaviour implements it. RET-19 (special and project orders), RET-22 (online reservations) and the other capabilities Wave C is adding are cited **by title** (RD27); RET-20 (lifecycle run-down, serial on returns) is built by **DI-08** because no other wave owns it. All 114 N/N-SV rows are re-checked in the matrix; DI-06 fails when an owner has no test.
- **RD24** *Module DDL.* Rule 20: prefix-qualified tables in the shared schema like `quality_*`, no FK to a core table except `tenants`, scratch-schema DDL tests, loader test = key absent, `TENANT_TABLES`.
- **RD25** *Contract alignment (live contract in `forecasting_core/contract/entities*.py`).* E08 `lot_sizing_rule ∈ {lot_for_lot, fixed_batch, poq}` (the planner accepts those names plus `ww`, aliases `lfl`, `fixed`); `ww` and BOM alternates have no contract column: `ww` is module-side (RD2), alternates live in `plant_bom_alternates` and apply only inside the plant module's MRP (core D1-12 ignores them). E08 has no `batch_min`/`batch_multiple`: the core minimum batch is E08 `moq` (spec preset "min batch = MOQ"), the multiple is `items.case_qty` (E02) or the E06 `pack_size`, the fixed batch is `batch_fixed_qty`; the plant module refines with E19 `batch_min_qty`/`batch_multiple_qty` through its source. E22 key is `(item_code, location_code)` with `set_replace`: `retail_assortment` PK is `(tenant_id, item_code, location_code)`, validity is the `valid_from`/`valid_to` columns of that one row. E23 columns are `hs_code, freight_mode ∈ {pct, per_m3, per_kg, per_container}, freight_value, insurance_pct, duty_pct, broker_fixed, other_pct, fx_source, valid_from`; E27 has `min_run_qty`; E28 `milestone ∈ {production_done, etd, eta_port, customs, eta_warehouse}`.
- **RD26** *Definitions fixed by the review.* `production_waste_pct = scrap/(good+scrap)` is the plant's production waste; spec §7.3's "write-offs ÷ sales at cost" is the retail `waste_pct` (D2-09); the two differ on purpose. `*_pct` KPI functions return ratios (0.05 = 5 %). When the plant module is OFF, core dependent demand derives from the parent's demand **rate** (flat); spec §5.3 says dependent demand comes from planned/firm orders of the parent, which is what the plant source does when ON (D1-16 drops the core source by the counted-once rule) — this deviation is accepted and stated in "Ver por qué". S&OP approval reuses the core demand-plan versions (`backend/inventory/demand_plan_service.py`, versions are immutable, approval exists), not a plant table (PLT-22 "approved version frozen (exists)"). `mto_rm_forecast` is a core resolver parameter that the plant settings screen writes (no read through a module source). Landed-cost "expected invoice month" for OTB consumption is `receipt + invoice_lag_days` (an invoice lag, not the payment lag of E05 terms; the payment lag is used only by FX exposure, D3-19).
- **RD27** *Wave C reconciliation.* Wave C is revised in parallel. Wave D cites these Wave C tasks by title: *special and project orders (RET-19)*, *online reservations as a channel (RET-22)*, *store pack and roll-cage rounding (RET-09)*, *allocation under shortage by tier with credit-hold skip (DIS-07, DIS-18)*, *consolidation of containers (DIS-04)*, *price lists (CORE-23)*, *storage capacity per location and temperature class (CORE-34)*, *per-customer availability and MRSL (CORE-15)*. The controller replaces titles by ids when Wave C is final; **if a title is not in Wave C, the capability moves into a Wave D task** (named in the controller's hand-off) — DI-03 fails by row id when no owner delivers it. Hand-off flag for the Wave C reviewer: C09 uses `'hold'` where the E09 enum is `on_hold`.

---

## Execution map

**Lanes** — tasks in one lane never run concurrently; merge in the order listed.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| L0 | new files only (no conflicts) | D1-01 … D1-10, D2-01 … D2-10, D3-01 … D3-09 — parallel; intra-lane dependencies are in the table (D1-03 waits for D1-01 and D1-02; D2-03 for D1-03; D2-09 and D3-08 for D1-09) |
| REG-A (first; before any module manifest or SVC task) | `backend/modules/{manifest,registry,loader}.py`, `backend/planning/{protocols,registry}.py`, `backend/tenants/data_export.py`, `backend/workers/runner.py` | DI-00 → DI-02a |
| SVC | `backend/inventory/service.py` and what a SVC task names | D1-11 → D1-12 → D1-13 → D2-11 → D2-12 → D2-13 → DI-01 → DI-02b → DI-08 |
| OUT (no lane; own worktree, no `service.py`) | `backend/inventory/shrinkage_service.py`, `backend/planning/{sources/shrink.py,otb_plan.py,migrations.py}` | D2-18, DI-07 |
| PLANT | `backend/modules/plant/*` (+ `Frontend/src/components/modules/plant/`, `app/plan-de-produccion/`) | D1-14 → D1-15 → D1-16 → D1-17 → D1-18 → D1-19 → D1-20 → D1-21 → D1-22 → D1-23 → D1-24 → D1-25 → D1-26 |
| RETAIL | `backend/modules/retail/*` (+ `components/modules/retail/`, `app/tiendas/`) | D2-14 → D2-15 → D2-16 → D2-17 → D2-19 → D2-20 → D2-21 → D2-22 → D2-23 → D2-24 |
| DIST | `backend/modules/distributor/*` (+ `components/modules/distributor/`, `app/distribuidor/`) | D3-10 → D3-11 → D3-12 → D3-13 → D3-14 → D3-15 → D3-16 → D3-17 → D3-18 → D3-19 → D3-20 → D3-21 → D3-22 |
| REG | shared registries (additive only), acceptance, close | DI-03 … DI-06; closing stages DI-11 → DI-12 → DI-13 → DI-14 |

PLANT, RETAIL and DIST run in parallel with each other and with the SVC lane (disjoint folders). DI-00 and DI-02a are small and early on purpose: the manifests (D1-14, D2-14, D3-10) need `tenant_tables`, and `daily_jobs`, the counted-once per-item filter and the locale discovery need DI-02a; the nine serial SVC tasks no longer gate the module lanes. A module task that needs a SVC task lists it.

**Dependencies** (a task is ready when these are merged and its lane is free). "B" = Wave B task numbers; "C" = Wave C tags (see Precondition; `C-title` = cited by title, RD27); "D" = tasks of this plan; "resp" = responsive-wave task numbers (Dialog 4, ResponsiveTable 5, ChartFrame 7 merged).

| Task | Title | Eff | B | C | D (intra) |
|---|---|---|---|---|---|
| **D1-01** | L0 mrp/bom: low-level codes, cycles, versions, multi-level explosion | M | — | — | — |
| **D1-02** | L0 mrp/lot_sizing: min/multiple/fixed, POQ, bounded WW | S | — | — | — |
| **D1-03** | L0 mrp/netting: gross-to-net, fences, pegging, multi-level run | L | — | — | D1-01, D1-02 |
| **D1-04** | L0 mrp/rccp: capacity by calendar, load, overload, pull-forward | M | — | — | — |
| **D1-05** | L0 mrp/exceptions | S | — | — | — |
| **D1-06** | L0 mrp co/by-products, potency, garment cut plan (in flight) | M | — | — | — |
| **D1-07** | L0 mrp packaging: returnable, artwork run-out, subcontract dates (in flight) | S | — | — | — |
| **D1-08** | L0 mrp shelf life + campaign families (in flight) | M | — | — | — |
| **D1-09** | L0 kpis/common + kpis/plant (in flight) | S | — | — | — |
| **D1-10** | L0 plant module DDL (tables, no manifest) | S | — | — | — |
| DI-00 | Core: `ModuleManifest.tenant_tables` and tenant erasure/export through the planning registry | S | 45 | — | — |
| DI-02a | Core: extension Protocols, manifest hooks, `daily_jobs`, per-item counted-once filter, locale discovery | M | 45, 46 | — | DI-00 |
| D1-11 | Core: raw materials and `product_type` in status; F-plant fixture | M | 12a, 40, 43, 46 | C45 | — |
| D1-12 | Core: dependent DemandSource (BOM multi-level, kits) | M | 24, 45, 46 | C45 | D1-01, D1-11 |
| D1-13 | Core: `PRODUCIR`, make supply, RM safety stock and requisitions (+ `/inventario` row) | M | 21, 37, 41 | C20, C22, C45 | D1-02, D1-11, D1-12 |
| D1-14 | Module `plant`: manifest, settings, appliers E18/E19/E26/E27/E31 | M | 13, 24, 45, 47 | — | D1-10, DI-00 |
| D1-15 | MRP run service, planned orders, pegging, exceptions | L | 15, 16, 21, 24, 46 | C20 | D1-01, D1-02, D1-03, D1-05, D1-12, D1-14 |
| D1-16 | Plant sources, WIP, fences, firm/release/export | M | 45, 46 | C20 | D1-03, D1-14, D1-15 |
| D1-17 | RCCP service and S&OP by family | M | 14, 15, 42 | — | D1-04, D1-14, D1-15 |
| D1-18 | Co/by-products, potency, campaigns, garments in MRP | M | 24 | C36, C38 | D1-06, D1-08, D1-15 |
| D1-19 | RM expiry, FG window, artwork run-out, returnables | M | 11 | C36, C38 | D1-07, D1-08, D1-15 |
| D1-20 | Subcontracting and toll manufacturing | M | 15, 23, 44 | C28, C29, C36, C38 | D1-07, D1-14, D1-15, DI-02a |
| D1-21 | Production reporting, produced lots, yield capture | M | 21 | C36, C38 | D1-14 |
| D1-22 | Plant KPIs, exceptions API, readiness items | S | 30, 51 | C09, C28, C29 | D1-09, D1-15 … D1-21 |
| D1-23 | UI: `/plan-de-produccion` (MPS, planned orders, exceptions) | M | 51 | — | D1-15, D1-16, D1-22, resp 4/5 |
| D1-24 | UI: capacity (RCCP) and S&OP | M | — | — | D1-17, resp 4/5/7 |
| D1-25 | UI: materials (MRP), expiry, packaging | M | — | — | D1-18, D1-19, D1-23 |
| D1-26 | UI: floor reporting (phone), subcontract, settings, lines, families | M | — | — | D1-20, D1-21, D1-23 |
| **D2-01** | L0 retail/newsvendor (in flight) | S | — | — | — |
| **D2-02** | L0 retail presentation, delivery calendar, new store (in flight) | M | — | — | — |
| **D2-03** | L0 drp/netting | M | — | — | D1-03 (imports `mrp.netting.net_item`) |
| **D2-04** | L0 retail/allocation | S | — | — | — |
| **D2-05** | L0 retail/phantom | S | — | — | — |
| **D2-06** | L0 retail/promo_orders (in flight) | S | — | — | — |
| **D2-07** | L0 retail/fashion: broken sizes, markdown ladder | S | — | — | — |
| **D2-08** | L0 retail rebalance and pharmacy (in flight) | S | — | — | — |
| **D2-09** | L0 kpis/retail (in flight) | S | — | — | D1-09 (imports `kpis.common`) |
| **D2-10** | L0 retail module DDL | S | — | — | — |
| D2-11 | Core: store policy — presentation floor, order-up-to cap, promo display; F-retail fixture | M | 37, 43 | C22, C42, C45 | D2-02 |
| D2-12 | Core: fresh daily ordering and review period from delivery days | M | 16, 42, 43 | C22, C26, C27, C42, C45 | D2-01, D2-02, D2-11 |
| D2-13 | Core: promo build/dip and new-store forecast in status | M | 41, 43 | C26, C27, C45 | D2-02, D2-06, D2-12 |
| D2-14 | Module `retail`: manifest, settings, E22 → E08 routing, ranging | M | 14, 45, 47 | — | D2-10, DI-00, DI-02a |
| D2-15 | DRP trace, DSD check, store needs | M | 16, 41, 46 | C20 | D2-03, D2-14, DI-01 |
| D2-16 | Push allocation, launch allocation, lateral rebalancing | M | 16 | C20, C26, C27 | D2-02, D2-04, D2-08, D2-14, DI-02a |
| D2-17 | Phantom-inventory detector and count tasks | S | 17 | C26, C27 | D2-05, D2-14, DI-02a |
| D2-18 | Core: shrink reasons and learned shrink flow (OUT lane) | S | 40 | C45 | — |
| D2-19 | OTB and season buy, markdown service | M | 14 | C26, C-title price lists | D2-07, D2-14, D3-03, DI-07 |
| D2-20 | Size-curve alerts and pharmacy rules | M | 14 | C37, C38 | D2-07, D2-08, D2-14 |
| D2-21 | Store KPIs service, roll-cage display, store summary API | S | 30, 51, 52 | C22, C-title RET-09 | D2-09, D2-14 |
| D2-22 | UI: `/tiendas` store order review (phone first) | M | 51, 52 | — | D2-14, D2-21, resp 4/5 |
| D2-23 | UI: CEDIS, DRP trace, allocation, promos, phantom | M | — | — | D2-15, D2-16, D2-17, D2-22 |
| D2-24 | UI: assortment, OTB, markdown, fashion, pharmacy, KPIs | M | — | — | D2-19, D2-20, D2-21, D2-22, resp 7 |
| **D3-01** | L0 procurement_math/landed_cost | M | — | — | — |
| **D3-02** | L0 procurement_math/shipments (import milestones, order-by date) | S | — | — | — |
| **D3-03** | L0 procurement_math/otb + credit | S | — | — | — |
| **D3-04** | L0 procurement_math/supplier_scoring (split compliance, pack rounding) | S | — | — | — |
| **D3-05** | L0 procurement_math/ageing | S | — | — | — |
| **D3-06** | L0 procurement_math/deals | S | — | — | — |
| **D3-07** | L0 seasons, consignment, regulatory, handling | M | — | — | — |
| **D3-08** | L0 fx_exposure + kpis/distribution | S | — | — | D1-09 (imports `kpis.common`) |
| **D3-09** | L0 distributor module DDL | S | — | — | — |
| D3-10 | Module `distributor`: manifest, settings, appliers E23/E25/E28–E30/E32; F-dist fixture | M | 13, 45, 47 | — | D3-09, DI-00 |
| D3-11 | Landed-cost service, `UnitCostSource`, FX at date | M | 21, 64 | — | D3-01, D3-10, DI-02b |
| D3-12 | Import plan: shipments, containers (C04/C23), milestones, SupplySource | L | 21, 22, 46 | C20, C21, C23, C-title consolidation | D3-02, D3-10, D3-11 |
| D3-13 | Landed-cost feed to supplier ranking, split compliance, deals, rebates | M | 14, 37 | C21, C28, C34, C41 | D3-04, D3-06, D3-11, DI-02b |
| D3-14 | OTB per category×month, supplier credit, PO check | M | 14, 21 | — | D3-03, D3-10, D3-11, DI-07 |
| D3-15 | Ageing, RTV, transfer-before-liquidate, customer returns | M | 14 | C28, C35 | D3-05, D3-10, D3-11 |
| D3-16 | Seasons, customer items, customer credit, tier allocation | M | 13 | C28, C29, C-title allocation | D3-04, D3-07, D3-10, DI-02a, DI-02b |
| D3-17 | Regulatory checks, recall action, cold chain, MRSL view | S | 17 | C36, C38, C-title CORE-34, C-title CORE-15 | D3-07, D3-10 |
| D3-18 | Consignment-out at customer sites | M | 15, 44 | C28, C29 | D3-07, D3-10 |
| D3-19 | FX exposure and distributor KPIs service | S | 30, 51, 65 | C09, C28, C29, C34 | D3-08, D3-10, D3-11, D3-12 |
| D3-20 | UI: `/distribuidor` imports and landed cost | M | 51 | — | D3-11, D3-12, D3-19, resp 4/5/7 |
| D3-21 | UI: purchasing (alternates, OTB, credit, deals), ageing | M | — | — | D3-13, D3-14, D3-15, D3-20 |
| D3-22 | UI: seasons, customers, consignment, regulatory, KPIs | M | — | — | D3-16, D3-17, D3-18, D3-19, D3-20 |
| DI-01 | Core: `children` (DRP) DemandSource (RET-07, DIS-21) | M | 15, 16, 41, 46 | C40, C45 | D2-03, DI-02a |
| DI-02b | Core: consumers of the extension Protocols (allocation, PO valuation, C21 ranking, order-up-to floor) | S | 46 | C21, C41, C45 | DI-02a |
| DI-03 | Cross-profile acceptance: combined example, flows, rows owned by other waves; F-combined | M | 48 | C45, Wave C titles of RD27 | D1-16, D1-20, D2-15, D3-12, D3-17, D3-18, DI-01, DI-02b, DI-08 |
| DI-04 | Readiness checklist, role templates, module enable preview | S | 30, 51, 52 | — | D1-22, D2-21, D3-19 |
| DI-05 | Vocabulary and menu emphasis for the three modules | S | 51 | — | D1-23, D2-22, D3-20 |
| DI-06 | Wave D close: suites, matrix export, docs | S | 66 | C46 | all above |
| DI-07 | Core: shared `otb_plan` table and E29 applier (OUT lane) | S | 13, 47 | — | D3-03 |
| DI-08 | Core: lifecycle run-down and serial on returns (RET-20, CORE-19) | M | 40 | C13, C44, C45 | DI-02a |
| DI-11 | Closing stage 1: verification research | M | — | — | DI-06 |
| DI-12 | Closing stage 2: UI distribution analysis | M | — | — | DI-11 |
| DI-13 | Closing stage 3: build what stages 1–2 require | M | — | — | DI-12 |
| DI-14 | Closing stage 4: browser test to the maximum (es/en/pt, 360/768/1440) | L | — | — | DI-13 |

**Critical path (backend):** D1-01 → D1-02 → D1-03 (L0) ‖ DI-00 → DI-02a ‖ [C40–C45] → D1-11 → D1-12 → D1-13 → D1-15 → D1-16 → D1-17 … → D1-22 → DI-03 → DI-06 → DI-11 … DI-14. Everything marked L0 is off the critical path and can finish before Wave C does; DI-00 and DI-02a are off the SVC chain, so the RETAIL and DIST manifests start as soon as they merge.

---

## Lane 0 summary (can start now; no Wave B/C dependency; new files only)

The five package `__init__.py` files (`mrp`, `drp`, `retail`, `procurement_math`, `kpis`) already exist (commit 21ee0889); no task below creates one.

| Task | New files | Existing files touched |
|---|---|---|
| D1-01 | `forecasting_core/mrp/bom.py`, `tests/test_mrp_bom.py` | none |
| D1-02 | `mrp/lot_sizing.py`, `tests/test_mrp_lot_sizing.py` | none |
| D1-03 | `mrp/netting.py`, `tests/test_mrp_netting.py` | none (imports D1-01, D1-02) |
| D1-04 | `mrp/rccp.py`, `tests/test_mrp_rccp.py` | none |
| D1-05 | `mrp/exceptions.py`, `tests/test_mrp_exceptions.py` | none |
| D1-06 | `mrp/coproducts.py`, `mrp/garments.py`, `tests/test_mrp_process.py` | none |
| D1-07 | `mrp/packaging.py`, `mrp/subcontract.py`, `tests/test_mrp_packaging.py` | none |
| D1-08 | `mrp/shelf.py`, `mrp/campaigns.py`, `tests/test_mrp_shelf_campaigns.py` | none |
| D1-09 | `kpis/{common,plant}.py`, `tests/test_kpis_plant.py` | none |
| D1-10 | `backend/modules/plant/{__init__,migrations}.py`, `backend/tests/test_plant_ddl.py` | none (no manifest: the loader skips a folder without one) |
| D2-01 … D2-08 | `forecasting_core/retail/*.py`, `forecasting_core/drp/*.py`, one test file each | none |
| D2-09 | `kpis/retail.py`, `tests/test_kpis_retail.py` | none |
| D2-10 | `backend/modules/retail/{__init__,migrations}.py`, `backend/tests/test_retail_ddl.py` | none |
| D3-01 … D3-07 | `forecasting_core/procurement_math/*.py`, one test file each | none |
| D3-08 | `procurement_math/fx_exposure.py`, `kpis/distribution.py`, `tests/test_fx_kpis_distribution.py` | none |
| D3-09 | `backend/modules/distributor/{__init__,migrations}.py`, `backend/tests/test_distributor_ddl.py` | none |

The three DDL tasks (D1-10, D2-10, D3-09) are Lane 0 because a module folder **without** `manifest.py` is invisible to `load_manifests()` (`backend/modules/loader.py` skips it), so adding `migrations.py` changes no module list, no migration order and no test of Task 45 (`test_core_never_imports_modules._module_keys()` keys on `*/manifest.py`). They are backend tests and need a task database: each test creates a scratch **schema** `ddl_scratch_<uuid>` (rule 20), executes the DDL list there twice (idempotence) through a helper in the test file — not through `run_all()` — and drops it. No module table exists in any real schema until the manifest task (D1-14, D2-14, D3-10) registers the migrations; that task adds `tenant_tables` (rule 21).

---

# PART D1 — `plant` (production plant: PLT)

Spec WP-D1a (core fixes: PLT-01, PLT-06 action, PLT-09, DIS-20 kits) and WP-D1b (module). Tasks D1-01 … D1-10 are **Lane 0**.

## Task D1-01: LANE 0 — `mrp/bom.py` low-level codes, versions and multi-level explosion

**Lane:** L0 · **Effort:** M · **Covers:** PLT-02 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Goal:** the pure BOM engine: low-level codes, cycle detection naming the loop, version/validity/location selection, alternates (maths only, RD25), phantoms, and explosion with scrap, yield and batch base. No database.

**Files:** Create `ForecastingCore/forecasting_core/mrp/bom.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_mrp_bom.py`.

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
def direct_requirements(lines, parent: str, *, on: date, location: str | None = None,
                        alt_choice: Mapping[tuple[str, str], str] | None = None) -> list[tuple[str, float, bool]]
    # one level: (child, child units per ONE parent unit, via_phantom); a phantom child is transparent
def explode(lines, demand: Mapping[str, float], *, on: date, location: str | None = None,
            alt_choice: Mapping[tuple[str, str], str] | None = None) -> list[Requirement]
```

**Behaviour (formulas).** `unit_factor = qty_per / parent_batch_qty / (yield_pct/100) / (1 − scrap_pct/100)`: scrap divides (a 2 % scrap needs `net / 0.98`), yield is the parent's yield (80 % yield needs `1/0.8` of input). Only `component` and `kit` lines are consumption; `co_product`/`by_product` lines are ignored by `explode` (D1-06 handles outputs). `low_level_codes`: item with no parent = 0, otherwise `max(level(parent)) + 1`; raises `BomCycleError` with the chain (`["A","B","C","A"]`, smallest item first). `find_bom_cycles` and `low_level_codes` run on **all** lines regardless of validity dates, so a loop that exists only across versions is still reported and every version of a BOM sorts consistently. `active_lines`: a line is active on `on` when `valid_from <= on <= valid_to` (open ends allowed) and its `location` is None or equals the query's. **One recipe per parent:** among a parent's active lines, the highest `version` by natural order (`"10" > "9"`) wins **as a whole** — all lines of that version are used and no line of a lower version, so overlapping versions never mix recipes (selection is per `(parent, location-query)`, not per child). Alternates (maths only; no E17 column carries them, the plant module supplies them from `plant_bom_alternates`, RD25): lines of one parent sharing an `alt_group` are alternatives; the lowest `alt_priority` is used unless `alt_choice[(parent, group)]` names a child. A phantom is not a planning item: it is absent from the result, its children keep **their own** low-level code as `level`, carry `via_phantom=True`, and the phantom's factor multiplies through. `explode` returns one aggregated `Requirement` per item (path of the first route), roots included at level 0, `level` = the item's **low-level code** (not the depth of the first path), sorted by `(level, item)`. `direct_requirements` is the one-level view D1-03 uses per planned order.

- [ ] **1. Failing tests** (`test_mrp_bom.py`):
  - `test_sugar_syrup_drink`: `DRINK→SYRUP qty_per 0.5`; `SYRUP→SUGAR qty_per 60, parent_batch_qty 100, scrap_pct 2`; `explode({"DRINK":1000})` ⇒ SYRUP 500.0 (level 1), SUGAR **306.122449** (`60×5/0.98`, level 2).
  - `test_unit_factor_yield_and_scrap`: `qty_per 2, yield_pct 80, scrap_pct 10` ⇒ **2.777778**; `qty_per 2, parent_batch_qty 4` ⇒ 0.5.
  - `test_low_level_codes_diamond`: `FG→SEMI`, `SEMI→RM`, `FG→RM` ⇒ FG 0, SEMI 1, RM 2; `explode({"FG":1})` reports RM with `level == 2` (its LLC), although `FG→RM` is depth 1.
  - `test_cycle_names_the_loop`: `A→B`, `B→C`, `C→A` ⇒ `find_bom_cycles == [["A","B","C","A"]]`; `low_level_codes` raises with `chain == ["A","B","C","A"]`; a self-loop `X→X` is the cycle `["X","X"]`.
  - `test_cycle_only_across_versions_is_reported`: `A→B` valid only in v1 and `B→A` valid only in v2 (disjoint dates) ⇒ the cycle is found.
  - `test_version_switches_on_date`: v1 (`child X`, `valid_to 2027-01-31`), v2 (`child Y`, `valid_from 2027-02-01`): `explode(on=2027-01-31)` uses X, `on=2027-02-01` uses Y.
  - `test_overlapping_versions_use_one_recipe`: v9 {X, Z} and v10 {X, Y} both active ⇒ the explosion contains X and Y **only** (not Z).
  - `test_location_scoped_lines`: a line with `location="P2"` is ignored at `P1`.
  - `test_phantom_passes_through`: `P→PH qty 1 (phantom)`, `PH→C qty 3` ⇒ `explode({"P":10})` gives C 30 with `via_phantom=True` and no PH row; C's `level` is its own low-level code (a phantom's children keep their LLC).
  - `test_direct_requirements_is_one_level_and_phantom_transparent`: `P→PH→C` ⇒ `[("C", 3.0, True)]`.
  - `test_alternates_default_and_override`: `M→A (group G, prio 1)`, `M→B (group G, prio 2)` ⇒ A; `alt_choice={("M","G"):"B"}` ⇒ B.
  - `test_co_and_by_product_lines_are_not_consumption`.
- [ ] **2. Run** `ET tests/test_mrp_bom.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): BOM engine with low-level codes, versions, alternates and multi-level explosion`.

## Task D1-02: LANE 0 — `mrp/lot_sizing.py` min/multiple/fixed, POQ, bounded Wagner-Whitin

**Lane:** L0 · **Effort:** S · **Covers:** PLT-07, PLT-31 (maths, RD2) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/lot_sizing.py`; Test `ForecastingCore/tests/test_mrp_lot_sizing.py`.

**Interfaces (produces):**
```python
RULES = ("lot_for_lot", "fixed_batch", "poq", "ww")      # E08 names + ww; aliases accepted: "lfl" → lot_for_lot, "fixed" → fixed_batch
@dataclass(frozen=True)
class LotResult: qty: float; batches: int; surplus: float
def round_to_rules(qty, *, minimum=0.0, multiple=0.0, fixed=0.0, maximum=None) -> LotResult
def lot_for_lot(net: Sequence[float]) -> list[float]
def poq(net: Sequence[float], periods: int) -> list[float]
@dataclass(frozen=True)
class WWResult: orders: list[float]; cost: float
def wagner_whitin(net, *, setup_cost: float, holding_cost: float, max_span: int | None = None) -> WWResult
def size_lots(net, *, rule: str = "lot_for_lot", minimum=0.0, multiple=0.0, fixed=0.0, poq_periods=1,
              setup_cost=0.0, holding_cost=0.0, max_span: int | None = 8) -> list[float]
```

**Behaviour.** `round_to_rules`: `qty ≤ 0 → 0`. With `fixed` (a vessel/tank): `batches = ceil(qty/fixed)`, `qty = batches×fixed`. Otherwise `qty = max(qty, minimum)` then, if `multiple`, `qty = ceil(qty/multiple)×multiple`; `maximum` splits into `ceil(qty/maximum)` batches (qty unchanged). `surplus = result − requested`. `poq(net, n)`: scan left to right; at the first period with `net > 0` place one order = Σ net over that period and the next `n−1` periods, then continue after the window. `wagner_whitin`: dynamic programme over `cost(i..j) = setup + holding × Σ_{k=i..j} net_k × (k − i)`; a lot is **opened only at a period with `net > 0`** and a period with `net = 0` never opens one (`F(j) = F(j−1)` when `net_j = 0`); `max_span` bounds `j − i + 1`; ties choose the **longest lot** (earliest start). `size_lots` dispatches on a **pre-built net requirement vector** (rule names above; `fixed_batch` = lot-for-lot followed by `round_to_rules(fixed=…)`, i.e. the vessel batch) and applies `round_to_rules` to every order. It does **not** re-net rounding surplus: D1-03's `net_item` calls `poq_windows`/`wagner_whitin` and re-nets inside its period loop.

- [ ] **1. Failing tests:**
  - `test_fixed_vessel`: need 1,240, `fixed 500` ⇒ qty 1,500, batches 3, surplus 260.
  - `test_min_and_multiple`: `minimum 100, multiple 50`: need 37 ⇒ 100; need 120 ⇒ 150; need 0 ⇒ 0. `minimum 120, multiple 50`: need 37 ⇒ 150.
  - `test_poq_two_and_three_periods`: net `[0,40,0,30,50,0,20]`: `poq(2) = [0,40,0,80,0,0,20]`; `poq(3) = [0,70,0,0,70,0,0]`.
  - `test_ww_unbounded`: net `[10,20,10,100]`, setup 50, holding 1 ⇒ orders `[40,0,0,100]`, cost **140**; net `[10,10,10,100]` ⇒ `[30,0,0,100]`, cost 130.
  - `test_ww_span_bound`: same first net, `max_span=2` ⇒ `[10,30,0,100]`, cost **160**.
  - `test_ww_with_zero_periods`: net `[0,40,0,30,50,0,20]`, setup 50, holding 1 ⇒ orders `[0,40,0,30,70,0,0]`, cost **190**. Hand derivation: F(1)=0 (net 0); F(2)=50 (lot at 2); F(3)=F(2)=50 (net 0, never opens a lot); F(4)=F(3)+50=100 (a lot from 2 covering 4 would cost 50+60=110); F(5)=150 (lot at 4 covering 4–5: F(3)+50+50 = 150, tie with a lot at 5 ⇒ the longer lot); F(6)=F(5)=150; F(7)=min(F(6)+50 = 200, lot at 5 covering 5–7: F(4)+50+20×2 = 190, lot at 4 covering 4–7: F(3)+50+50+60 = 210) = **190** ⇒ lots 2 (40), 4 (30), 5 (70).
  - `test_ww_not_worse_than_poq`: on `[10,20,10,100]`, `poq(2) = [30,0,110,0]` costs 220 (2×50 + holding 20 + 100) ≥ WW 140.
  - `test_size_lots_poq_then_min`: `rule="poq", poq_periods=2, minimum=100` on `[0,40,0,30,50,0,20]` ⇒ `[0,100,0,100,0,0,100]` (a pre-built net vector; surplus is *not* re-netted here, see D1-03).
  - `test_rule_names_and_aliases`: `size_lots(rule="lfl") == size_lots(rule="lot_for_lot")`; `size_lots([0,1240], rule="fixed", fixed=500) == [0,1500]` and the same with `"fixed_batch"`; an unknown rule raises `ValueError`.
  - `test_zero_and_negative_net_ignored`.
- [ ] **2. Run** `ET tests/test_mrp_lot_sizing.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): lot sizing rules, POQ and bounded Wagner-Whitin`.

## Task D1-03: LANE 0 — `mrp/netting.py` time-phased gross-to-net, fences, pegging, multi-level run

**Lane:** L0 · **Effort:** L · **Covers:** PLT-04, PLT-05 (maths), PLT-10 (scheduled receipts as supply) · **Depends on:** **D1-01, D1-02** (imports `mrp.bom` and `mrp.lot_sizing`; merge them first) · **Existing files touched:** none

**Goal:** the MRP maths: per-item netting with safety stock, scheduled and firm receipts, lot rules with surplus re-netting, lead-time offsetting, FIFO pegging, frozen/slushy/free fences applied **inside** the run, BOM versions by order due date, and the multi-level run in low-level order.

**Files:** Create `forecasting_core/mrp/netting.py`; Test `ForecastingCore/tests/test_mrp_netting.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True)
class LotRule:                       # immutable; kind: lot_for_lot | fixed_batch | poq | ww (aliases lfl, fixed)
    kind: str = "lot_for_lot"; minimum: float = 0; multiple: float = 0; fixed: float = 0
    poq_periods: int = 1; setup_cost: float = 0; holding_cost: float = 0; max_span: int | None = 8
@dataclass(frozen=True) class IndLine: period: int; qty: float; ref: str | None = None      # forecast (ref None) or customer order
@dataclass(frozen=True) class DepLine: period: int; qty: float; parent_item: str; parent_ref: str | None
@dataclass(frozen=True) class FirmOrder: ref: str; item: str; receipt_period: int; qty: float
@dataclass(frozen=True)
class ItemInput:
    item: str; lead_time_periods: int; on_hand: float; safety_stock: float = 0.0
    scheduled_receipts: Mapping[int, float] = field(default_factory=dict)
    scheduled_refs: Mapping[int, str] = field(default_factory=dict)     # receipt period -> order ref (default f"{item}:sr{period}")
    independent: Sequence[IndLine] = ()
    lot: LotRule = LotRule()                                             # LotRule is frozen, so a shared default is safe
@dataclass(frozen=True) class Peg: parent_item: str | None; parent_ref: str | None; period: int; qty: float   # period = the gross line's period; parent None = independent
@dataclass class PlannedOrder: item: str; ref: str; receipt_period: int; release_period: int; qty: float; late: bool; need_period: int; pegs: list[Peg]
@dataclass class ScheduledUse: ref: str; period: int; qty: float; need_period: int | None            # D1-05 expedite input
@dataclass class PeriodRow: period: int; gross: float; scheduled: float; planned_receipt: float; projected_on_hand: float
@dataclass class ItemPlan: item: str; rows: list[PeriodRow]; orders: list[PlannedOrder]; scheduled: list[ScheduledUse]
@dataclass(frozen=True) class FenceMessage: kind: str; ref: str; item: str; receipt_period: int; firm_qty: float; proposed_qty: float   # blocked | proposed_change | replaced
@dataclass class FenceResult: kept: list[FirmOrder]; replaced: list[FenceMessage]; blocked: list[FenceMessage]; proposed_changes: list[FenceMessage]
@dataclass class MrpRun: plans: dict[str, ItemPlan]; fences: FenceResult
def periods_from_days(days: float, bucket_days: int) -> int                      # ceil
def net_item(inp: ItemInput, dependent: Sequence[DepLine] = (), *, periods: int, firm: Sequence[FirmOrder] = ()) -> ItemPlan
def run_mrp(items: Mapping[str, ItemInput], bom: Sequence[BomLine], *, periods: int, period_start: Callable[[int], date],
            firm: Sequence[FirmOrder] = (), frozen_periods: int = 0, slushy_periods: int = 0) -> MrpRun
def fence_zone(period: int, *, frozen_periods: int, slushy_periods: int) -> str   # frozen | slushy | free
def reconcile_with_fences(firm: Sequence[FirmOrder], proposed: Sequence[PlannedOrder], *,
                          frozen_periods: int, slushy_periods: int) -> FenceResult   # messages only
```

**Behaviour.** Periods are 1-indexed (period 1 = the current bucket). **Netting (`net_item`).** Per period: `gross = Σ independent + Σ dependent`; `available = POH_{t−1} + scheduled_t + firm_t − gross_t`; if `available < safety_stock` the net requirement is `safety_stock − available` and a lot is planned (a planned receipt `q`), `POH_t = available + q`, so one shortage is never counted twice and any rounding surplus **stays in the projection and lowers later nets**. Rules: `lot_for_lot` and `fixed_batch` size the net with `round_to_rules(minimum, multiple, fixed)` in the period loop. `poq`: at the first period `t` with a net requirement, the lot covers the window `W = t … t+n−1` (clipped to the horizon): `q = round_to_rules(max(0, safety_stock − (POH_{t−1} + Σ_W scheduled − Σ_W gross)))`; the next lot is opened only when the running projection again falls below safety stock (so a rounding surplus that already covers a later need prevents that lot). `ww`: first build the unrounded lot-for-lot net vector, run `wagner_whitin` on it (setup/holding/`max_span`), take its lot periods `t₁ < t₂ …` as windows `[tᵢ, tᵢ₊₁ − 1]`, then walk the periods: at each `tᵢ` the order is `round_to_rules(max(0, safety_stock − cover))` with the same `cover` formula over the window, so a lot whose need is already covered by earlier rounding surplus is **dropped**. A release is `receipt_period − lead_time_periods`; a release `< 1` sets `late=True` (the order is kept, never dropped; its children are exploded at period 1). `ref = f"{item}:{receipt_period}"`. `periods_from_days(days, bucket_days) = ceil(days/bucket_days)`.

**Pegging (FIFO by availability).** Supply is sorted by availability period (on hand = period 0); within a period, scheduled and firm receipts before planned; gross lines are consumed in period order, within a period in input order, independent lines before dependent lines (dependent lines in the order `run_mrp` generates them: parent low-level code, parent item, parent receipt period). Each gross line takes from the head of the supply queue among supply available at or before its period; the safety-stock quantity is never pegged. `PlannedOrder.pegs` lists, for each parent order / customer order / forecast served, the gross period and the quantity. `need_period`: a planned order's is its receipt period; a **scheduled** receipt's (`ScheduledUse`) is the first period at which the projection that contains no planned receipts and **omits that receipt** falls below safety stock (None when it never would) — so R's 150 arriving in week 4 has `need_period 3` and D1-05 can raise the expedite.

**Fences inside the run.** `run_mrp` takes `firm`, `frozen_periods`, `slushy_periods`. A firm order whose `receipt_period ≤ slushy_periods` (frozen or slushy zone) is entered in `net_item` as a **fixed receipt**: it covers need like a scheduled receipt, its release (`receipt − LT`) explodes to the children with its own quantity and `parent_ref = firm.ref`, and netting only adds planned orders *around* it. A firm order in the free zone is **not** entered (the new plan replaces it). For each item that has firm orders `run_mrp` also nets the item once without them (same dependent lines) and passes those proposed orders to `reconcile_with_fences`, which only produces messages: matching key `(item, receipt_period)`; frozen zone and `proposed_qty ≠ firm_qty` ⇒ `blocked`; slushy ⇒ `proposed_changes`; free ⇒ `replaced`; a firm order with no proposed order has `proposed_qty 0` (a proposed cancel). `kept` = the frozen/slushy firm orders. Nothing is ever applied silently: the firm quantity is what the plan and the children use.

**BOM version by date.** The BOM line set for a planned order is chosen on the order's **due date** `period_start(receipt_period)` through D1-01 `direct_requirements` (version 2 "from 2027-02-01 is used only for orders due after"); low-level codes come from all lines (every version). An item present in the BOM or `firm` but absent from `items` raises `ValueError("missing_item_input")` (never defaulted silently); a BOM cycle raises `BomCycleError`. `fence_zone`: `period ≤ frozen` ⇒ frozen; `≤ slushy` ⇒ slushy; else free.

- [ ] **1. Failing tests:**
  - `test_single_item_lot_for_lot`: on hand 50, SS 10, LT 2, gross `[0,20,30,40,10]`, scheduled `{3:25}` ⇒ POH `[50,30,25,10,10]`, planned receipts `[0,0,0,25,10]`, releases at periods 2 and 3, none late.
  - `test_single_item_min_lot`: same with `minimum 30` ⇒ POH `[50,30,25,15,35]`, planned receipts `[0,0,0,30,30]`.
  - `test_release_in_the_past_is_late`: on hand 0, gross `[0,0,10]`, LT 4 ⇒ order qty 10, receipt 3, release −1, `late=True`.
  - `test_periods_from_days`: (7,7)→1, (28,7)→4, (10,7)→2, (7,1)→7.
  - `test_item_input_defaults_are_not_shared`: two `ItemInput`s built without `scheduled_receipts` do not share a mapping (mutating one leaves the other empty); constructing the dataclass with its defaults does not raise.
  - `test_three_level_golden` — 12 weeks, `F →(2)→ S →(3)→ R` (`qty_per` 2 and 3; weekly `period_start`). **F**: on hand 20, SS 0, LT 1, lot-for-lot, independent `{5:40, 8:60, 12:40}`. **S**: on hand 30, LT 1, `multiple 50`. **R**: on hand 100, LT 2, `minimum 200, multiple 100`, scheduled `{4:150}` (ref `PO-R`). Expected (hand-derived and re-computed):

    | item | planned receipt @ week / release week (ref) | gross by release week (dependent) | projected on hand, weeks 1–12 |
    |---|---|---|---|
    | F | 20 @5 /rel 4 (`F:5`) · 60 @8 /rel 7 (`F:8`) · 40 @12 /rel 11 (`F:12`) | independent 40@5, 60@8, 40@12 | `[20,20,20,20,0,0,0,0,0,0,0,0]` |
    | S | 50 @4 /rel 3 (`S:4`) · 100 @7 /rel 6 (`S:7`) · 100 @11 /rel 10 (`S:11`) | w4: 40, w7: 120, w11: 80 | `[30,30,30,40,40,40,20,20,20,20,40,40]` |
    | R | 200 @3 /rel 1 (`R:3`) · 300 @10 /rel 8 (`R:10`) | w3: 150, w6: 300, w10: 300 | `[100,100,150,300,300,0,0,0,0,0,0,0]` |

    No late orders. R's week-3 order exists although 150 arrives in week 4: netting is period by period.
  - `test_pegging_three_level` (exact pegs, `Peg(parent_item, parent_ref, period, qty)`): `F:5 → (None, None, 5, 20)`, `F:8 → (None, None, 8, 60)`, `F:12 → (None, None, 12, 40)`; `S:4 → (F,F:5,4,10), (F,F:8,7,40)`; `S:7 → (F,F:8,7,80), (F,F:12,11,20)`; `S:11 → (F,F:12,11,60)`; `R:3 → (S,S:4,3,50), (S,S:7,6,150)`; `R:10 → (S,S:11,10,300)`. The scheduled 150@4 of R is pegged to S:7's week-6 line; the same table holds only under FIFO by availability across supply types.
  - `test_scheduled_receipt_need_period`: R's `ScheduledUse(ref="PO-R", period=4, qty=150, need_period=3)`; a scheduled receipt that is never needed has `need_period None`; every planned order's `need_period == receipt_period`.
  - `test_mto_pegs_customer_order`: independent `IndLine(period 5, qty 40, ref "SO-17")` ⇒ the planned order pegs `ref "SO-17"`; within period 5 an independent line is pegged before a dependent line of the same period.
  - `test_poq_rounding_surplus_is_netted`: on hand 0, SS 0, LT 0, gross `[0,40,0,30,50,0,20]`, `poq_periods 2`, `minimum 100` ⇒ planned receipts `[0,100,0,0,100,0,0]`, POH `[0,60,60,30,80,80,60]` (the period-7 need of 20 is covered by the 80 surplus; D1-02 `size_lots` would have created a third lot of 100). Without `minimum`: receipts `[0,40,0,80,0,0,20]`.
  - `test_ww_rounding_surplus_is_netted`: same gross, `ww` (setup 50, holding 1), `minimum 100` ⇒ receipts `[0,100,0,0,100,0,0]` (the WW lot of 30 at period 4 is dropped: 60 on hand already covers it).
  - `test_firm_inside_frozen_zone_is_a_fixed_receipt_and_children_use_its_quantity`: P (LT 1, on hand 0, independent `{2:80}`) with child C (`qty_per 2`), firm `FirmOrder("MO-1","P",2,100)`, `frozen_periods=2` ⇒ P has no planned order, POH after period 2 is 20, C's gross at period 1 is **200** (the firm quantity), and `fences.blocked == [FenceMessage("blocked","MO-1","P",2,100,80)]`. With independent `{2:120}`: planned order `P:2` of 20 is added around the firm one and C's gross at period 1 is **240** (200 from `MO-1`, 40 from `P:2`); `blocked` carries proposed 120.
  - `test_slushy_change_is_proposed_not_applied`: frozen 1, slushy 4, firm 100 @3, independent `{3:120}` ⇒ firm kept, `proposed_changes` carries `(MO-1, 100 → 120)`, planned 20 added around it.
  - `test_free_zone_firm_order_is_replaced`: same with firm 100 @6 ⇒ not entered as a receipt, planned 120 @6, `replaced` lists `MO-1`.
  - `test_unmatched_firm_order_is_a_proposed_cancel`: firm 100 @3 (slushy) and no need ⇒ kept, `proposed_changes` with `proposed_qty 0`.
  - `test_bom_version_selected_by_order_due_date`: P→X (v1, `valid_to 2027-01-31`) and P→Y (v2, `valid_from 2027-02-01`), `period_start(p) = 2027-01-04 + 7(p−1)`; P gross `{3:10, 5:10}`, LT 1 ⇒ the order received in week 3 (due 01-18) puts 10 on X at release week 2 and the order received in week 5 (due 02-01) puts 10 on Y at release week 4; X has no gross in week 4, Y none in week 2.
  - `test_late_order_children_are_exploded_at_period_one`.
  - `test_missing_item_input_raises` (`ValueError("missing_item_input")` for a BOM child absent from `items`).
  - `test_fence_zones`: frozen 1, slushy 4 ⇒ period 1 frozen, 2–4 slushy, 5+ free.
  - `test_reconcile_with_fences_is_messages_only`: firm 100 @1 with proposed 120 ⇒ `blocked`; firm 100 @3 ⇒ `proposed_changes`; firm 100 @6 ⇒ `replaced` (`kept` = the first two).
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
@dataclass(frozen=True) class LoadOrder: ref: str; item: str; period: int; qty: float            # period is 1-indexed: capacity[resource][period - 1]
@dataclass(frozen=True) class Overload: resource: str; period: int; load_hours: float; capacity_hours: float
                                        utilisation: float; orders: list[tuple[str, float]]       # ratio (1.189583 = 118.96 %); (ref, hours) largest first
@dataclass class RccpResult: load: dict[str, list[float]]; utilisation: dict[str, list[float]]; overloads: list[Overload]
def routing_from_rate(item, resource, *, units_per_hour, setup_hours=0.0) -> Routing   # hours_per_unit = 1/units_per_hour
def rccp(orders, routings, capacity: Mapping[str, Sequence[float]]) -> RccpResult
@dataclass(frozen=True) class Suggestion: order_ref: str; resource: str; from_period: int; to_period: int | None; hours: float; reason: str
def suggest_pull_forward(result, orders, routings, capacity, *, frozen_periods: int) -> list[Suggestion]
```

**Behaviour.** Order hours `= qty × hours_per_unit + setup_hours`; load per resource and period is the sum; utilisation `= load / capacity` (a ratio, not a percent); an overload is `utilisation > 1` and lists the orders causing it, largest first. `suggest_pull_forward` never changes a plan: overloads are handled **earliest period first** and each accepted suggestion consumes the slack it books, so two suggestions never book the same slack. For each overload it picks the **smallest single order whose hours cover the overload**, else the largest order, and proposes the nearest earlier period that is beyond the frozen fence and whose *remaining* slack fits the whole order; if none fits, `to_period=None, reason="no_slack"`.

- [ ] **1. Failing tests** (full-precision values; printed 4-decimal values are asserted with `abs=5e-5`):
  - `test_capacity_hours`: 2 shifts × 8 h × 5 d = **80 h**; efficiency 90 ⇒ 72 h; 4 working days (holiday) ⇒ 64 h.
  - `test_routing_from_rate`: 1,200 u/h ⇒ `hours_per_unit = 1/1200`.
  - `test_overload_week_3`: L1 capacity 80 h/week; week 3: order A 60,000 u (setup 2 h) = 50 + 2 = **52.0 h**, order B 50,000 u (setup 1.5 h) = 41.666667 + 1.5 = **43.166667 h**; load 95.166667 h ⇒ utilisation **1.189583333**; overload lists A (52.0) then B (43.166667). With efficiency 90 (72 h): **1.321759259**.
  - `test_pull_forward_fits`: week 2 load 30 h (slack 50), week 1 frozen (`frozen_periods=1`): overload 15.166667 h ⇒ smallest covering order is B (43.166667 ≥ 15.166667 and < A) ⇒ move B 3 → 2; afterwards week 2 = 73.166667 h (utilisation **0.914583333**), week 3 = 52 h (0.65).
  - `test_pull_forward_no_slack`: week 2 load 45 h (slack 35 < 43.166667) ⇒ `to_period=None, reason="no_slack"`.
  - `test_two_overloads_do_not_book_the_same_slack`: L1 capacity 80; week 2 load 30 (slack 50); week 3 = A 52 h + B 43.166667 h (overload 15.166667); week 4 = C 45 h + D 50 h (overload 15; routing 1 h/unit, no setup); week 1 frozen ⇒ first suggestion moves B 3 → 2 (slack left 6.833333); the second finds C (smallest covering 15, 45 h) fits neither week 3 (slack 28 after the first move) nor week 2 (6.833333) ⇒ `to_period=None, reason="no_slack"`.
  - `test_zero_capacity_with_load_is_flagged` (`utilisation=inf`) and `test_underloaded_has_no_overload`.
- [ ] **2. Run** `ET tests/test_mrp_rccp.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): rough-cut capacity planning per line with pull-forward suggestions`.

## Task D1-05: LANE 0 — `mrp/exceptions.py` MRP exception messages

**Lane:** L0 · **Effort:** S · **Covers:** PLT-21 (maths) · **Depends on:** nothing (consumes D1-03's `need_period` and pegs through plain fields) · **Existing files touched:** none

**Files:** Create `forecasting_core/mrp/exceptions.py`; Test `ForecastingCore/tests/test_mrp_exceptions.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class OrderState: ref: str; item: str; qty: float; need_period: int; receipt_period: int; release_period: int
                                          firm: bool; unit_cost: float
                                          kind: str = "planned"            # planned | firm | released | scheduled
                                          peg_key: str | None = None       # f"{parent_item}:{parent_ref}" of the first peg
@dataclass(frozen=True) class BelowSs: item: str; period: int; shortage_qty: float; unit_cost: float
@dataclass(frozen=True) class MrpException: kind: str; ref: str | None; item: str; delta_periods: int; qty: float; money_at_risk: float; code: str; firm: bool
def mrp_exceptions(previous, proposed, *, now_period: int = 1, below_ss: Sequence[BelowSs] = ()) -> list[MrpException]
```
**Behaviour.** **Identity:** firm, released and scheduled orders are compared by `ref`; planned orders are regenerated every run, so they match by `(item, receipt_period)`, then by `peg_key`; whatever is still unmatched is `cancel` (previous only) or `new` (proposed only) — a planned order that merely moved is never cancel + new. `expedite`: matched order whose need period moved earlier by ≥ 1; `defer`: later by ≥ 1 (spec PLT-21 "need date moved ≥ 1 bucket"); `cancel`: in `previous`, unmatched (or qty 0) in `proposed`; `new`: only in `proposed`; `release_late`: `release_period < now_period`; `below_ss`: from the list. For a matched order the movement rule gives the message; when it gives none, a **static** rule applies to firm/released/scheduled orders in `proposed`: `receipt_period > need_period` ⇒ `expedite` (it arrives after it is needed, delta = receipt − need), `receipt_period < need_period` ⇒ `defer`. Money at risk `= qty × unit_cost` (below-SS: `shortage × cost`). A move of 0 periods gives no message. Output sorted by money descending, then `ref`. Code is `mrp.exception.<kind>` (es/en/pt keys are added by D1-22, rule 22).

- [ ] **1. Failing tests:** `test_messages_sorted_by_money`: released orders O1 need 4→3, qty 100, cost 2 (expedite, 200); O2 need 5→7, qty 50, cost 10 (defer, 500); O3 qty 20, cost 1, removed (cancel, 20) ⇒ order `[O2, O1, O3]`; `test_unmoved_order_has_no_message`; `test_new_and_release_late` (release −1 vs now 1); `test_below_ss_uses_shortage_value` (shortage 15, cost 4 ⇒ 60); `test_firm_flag_kept_on_message`; `test_planned_order_moved_by_rerun_is_expedite_not_cancel_new`: previous planned S receipt 4, `peg_key "F:F:5"`; proposed planned S receipt 3 with the same `peg_key` ⇒ exactly one `expedite` of delta 1 and no `cancel` or `new`; `test_scheduled_receipt_arriving_after_need_is_expedite`: scheduled `PO-R` qty 150, receipt 4, need 3 (D1-03's R case), no previous ⇒ `expedite`, delta 1, money 150 × cost; `test_firm_order_matched_by_ref_not_by_period`.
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
**Behaviour.** Output shares must sum to 1 (±1e-6) else `ValueError`. `size_run`: for each co-product with a need, `run_i = need_i / share_i`; the pacing product is the declared one or (RD11) the one with the largest `run_i`; `run_qty = run_pacing`; every output `= run_qty × share`; an output above its need is `surplus` (becomes a scheduled receipt), below is `shortfall`; a by-product need alone gives `run_qty = 0` and `unmet_by_product`; `unmet_by_product[i] = max(0, need_i − output_i)` for every by-product need, also when `run_qty > 0`. `cut_plan` (RD10): `per_layer = Σ ratio`; `layers = ceil(units / per_layer)`; `units_by_size = layers × ratio`; `surplus_units = layers×per_layer − units`; `lots = ceil(layers / max_layers)`; `material_net = Σ units_by_size × consumption`; `material_gross = net / (1 − scrap_pct/100)`; `cut_plan(0, …)` ⇒ 0 layers, 0 lots, 0 material.

- [ ] **1. Failing tests:**
  - `test_size_run_default_pacing`: outputs A 0.60 co, B 0.35 co, C 0.05 by; needs `{A:600, B:300}` ⇒ run **1000** (A: 1000 vs B: 857.14), outputs A 600, B 350, C 50; surplus B 50, C 50; no shortfall.
  - `test_size_run_b_paces`: needs `{A:600, B:420}` ⇒ run **1200** (B), A 720 (surplus 120), C 60.
  - `test_declared_pacing_reports_shortfall`: needs `{A:600, B:420}`, `pacing="A"` ⇒ run 1000, B 350 ⇒ shortfall B **70**.
  - `test_by_product_never_drives`: needs `{C:100}` ⇒ run 0, `unmet_by_product {C:100}`; needs `{A:600, C:80}` ⇒ run 1000, C output 50, `unmet_by_product {C:30}`.
  - `test_shares_must_sum_to_one`.
  - `test_potency`: 200 kg at 95 % ⇒ **210.526316**; `standard_pct=98` ⇒ 206.315789; 100 % ⇒ 200; chained with 2 % scrap (`/0.98`) ⇒ **214.822771**; potency ≤ 0 raises.
  - `test_cut_plan_600`: ratio `S1 M2 L2 XL1`, consumption `1.1/1.2/1.3/1.4` ⇒ layers 100, lots **4**, units by size `S100 M200 L200 XL100`, material_net **750.0**, gross at 2 % scrap **765.306122**.
  - `test_cut_plan_rounds_up_to_whole_layers`: 650 units ⇒ layers 109, units 654 (surplus 4), lots 5, material_net **817.5**; `test_cut_plan_zero_units` ⇒ 0 layers, 0 lots.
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
def components_ship_by(*, fg_need_date: date, subcontract_lead_days: int, transit_to_days: int = 0) -> date
```
**Behaviour.** `learn_return_rate = Σ returned[t] / Σ shipped[t−lag]` over `t ≥ lag`. `returnable_buy_qty = usage×(1−r) + usage×r×loss_rate`. `artwork_runout`: `usage_until = daily_usage × days_to_change`; `stock = on_hand + open_po_qty`; `usable = min(stock, usage_until)`; `obsolete = stock − usable`; `excess_open_po_qty = min(open_po_qty, obsolete)`. `subcontract_dates`: `receipt_due = send_date + subcontract_lead_days` (spec PLT-16), `components_arrive = send_date + transit_to_days`. `components_ship_by` returns the **send date** `fg_need_date − subcontract_lead_days` (spec PLT-16: the order's due date is send + LT); `transit_to_days` is accepted (validated ≥ 0) for symmetry with `subcontract_dates`, which derives the components' arrival from the send date.

- [ ] **1. Failing tests:** `test_learn_return_rate`: shipped `[1000,1000,1000,1000]`, returned `[0,900,940,920]`, lag 1 ⇒ **0.92**. `test_returnable_buy`: usage 10,000, r 0.92, loss 0.02 ⇒ 800 + 184 = **984**; r 1.0, loss 0 ⇒ 0. `test_artwork_runout`: on hand 20,000, open PO 30,000, usage 400/d, 60 d, cost 0.05 ⇒ usable 24,000, obsolete 26,000, value **1,300.0**, excess open PO 26,000. `test_moq_obsolescence`: MOQ 50,000, need 24,000, cost 0.05 ⇒ excess 26,000, value 1,300. `test_subcontract_dates`: send 2027-03-01, LT 10, transit 2 ⇒ arrive 2027-03-03, due **2027-03-11**; `components_ship_by(need 2027-03-20, LT 10) = 2027-03-10`, also with `transit_to_days=2`. `test_empty_series_raises_value_error`.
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
**Behaviour.** `produce_no_earlier_than`: `mrsl_days ≥ shelf_life_days` raises `ValueError("mrsl_exceeds_shelf_life")`. `rm_expiry_risk`: consume lots first-expired-first-out on each consumption date; a lot is usable **through its expiry day** and unusable from the next day (consumption dated on the expiry day is served by that lot); `qty_at_risk` = quantity left when the lot expires; `pull_forward_qty = min(at_risk, consumption scheduled after expiry)`. `merge_into_cycle`: slots are `anchor + k·cycle_days ≤ horizon_end`; a requirement dated **before `anchor`** goes to the first slot (never dropped); requirements due in `[slot, next_slot)` are served by the run at `slot`; a run is created only when `need > carry`, sized `max(need − carry, min_run)`; `carry += run − need` (surplus covers later windows). `sequence_runs`: sort by `rank`; `changeover_hours × (n − 1)`; dates are not moved (display only).

- [ ] **1. Failing tests:** `test_produce_no_earlier_than`: need 2027-03-31, shelf 120 d, MRSL 45 d ⇒ **2027-01-15**; MRSL 120 raises. `test_rm_expiry_risk`: lot0 500 expiring 2027-02-10, lot1 800 expiring 2027-05-01; consumption 300 on 02-01, 300 on 02-15, 300 on 03-01 ⇒ one risk `{lot 0, qty_at_risk 200, pull_forward 200}`. `test_merge_into_cycle`: anchor 2027-01-04, cycle 14, min run 2,000, horizon 2027-03-01; requirements `{01-10: 800, 01-20: 600, 01-30: 700, 02-02: 300}` ⇒ runs `[(2027-01-04, 2000), (2027-01-18, 2000)]`, none at 02-01 (carry after slot 1 = 1,200; slot 2 need 1,300 ⇒ net 100 raised to 2,000, carry 1,900; slot 3 need 300 covered). `test_requirement_below_min_run_still_runs_min`. `test_lot_usable_on_its_expiry_day` (lot 500 expiring 2027-02-10, consumption 300 on 02-10 is served by the lot; one day later it is not). `test_requirement_before_anchor_goes_to_first_slot`. `test_sequence_runs`: ranks `[3,1,2]`, 2 h ⇒ order `[1,2,3]`, **4.0 h**; one run ⇒ 0 h.
- [ ] **2. Run** `ET tests/test_mrp_shelf_campaigns.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(mrp): produce-no-earlier-than, raw-material expiry risk and campaign cycles`.

## Task D1-09: LANE 0 — `kpis/common.py` and `kpis/plant.py`

**Lane:** L0 · **Effort:** S · **Covers:** PLT-25 (formulas) and the shared formulas of spec §7.3 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/kpis/common.py`, `kpis/plant.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_kpis_plant.py`.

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
def forecast_bias_pct(actual: Sequence[float], forecast: Sequence[float]) -> float | None    # (Σforecast − Σactual)/Σactual; > 0 = over-forecast; ratio, not percent
# plant.py
def capacity_utilisation(planned_hours: float, available_hours: float) -> float | None
@dataclass(frozen=True) class DueOrder: due_week: int; completed_week: int | None; planned_qty: float; good_qty: float
def schedule_adherence(orders: Sequence[DueOrder], *, min_completion: float = 0.95) -> float | None
def rm_days_of_supply(on_hand: float, avg_daily_dependent_demand: float) -> float | None
def production_waste_pct(scrap: float, good: float) -> float | None          # scrap / (good + scrap); the plant definition, not spec §7.3's write-offs ÷ sales (RD26)
def inventory_by_stage(rm_value: float, wip_value: float, fg_value: float) -> dict[str, float]   # values and shares
```
- [ ] **1. Failing tests:** common: `fill_rate_units(9400, 10000) = 0.94`; `fill_rate_lines(180, 200) = 0.90`; `otif(150, 200) = 0.75`; `weeks_of_supply(300, 60) = 5.0`; `inventory_turns(300000, 100000) = 3.0` and `periods_per_year=4` ⇒ 12.0; `gmroi(200000, 100000) = 2.0`; `average_inventory(90000, 110000) = 100000`; `sell_through(600, 700, 300) = 0.60`; `dead_stock_pct(12000, 150000) = 0.08`; `wape([10,20,30],[12,18,33]) = 7/60 = 0.116667`, `forecast_bias_pct = 3/60 = 0.05` (convention `(Σforecast − Σactual)/Σactual`, positive = over-forecast; deliberately not named `bias`, which `forecast_core.evaluation.metrics.bias` uses for a mean signed error); every zero denominator ⇒ `None`. plant: `capacity_utilisation(76, 80) = 0.95`; adherence: 20 orders due, 15 completed in their week with `good ≥ 0.95×planned` ⇒ **0.75** (an order done a week late or at 94 % does not count); `rm_days_of_supply(900, 60) = 15.0`; `production_waste_pct(30, 970) = 0.03`; `inventory_by_stage(40000, 10000, 50000)` ⇒ shares 0.4/0.1/0.5.
- [ ] **2. Run** `ET tests/test_kpis_plant.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(kpis): shared KPI formulas and plant KPIs`.

## Task D1-10: LANE 0 — `plant` module tables (DDL only, no manifest)

**Lane:** L0 (DDL) · **Effort:** S · **Covers:** table homes for PLT-04/06/08/13–18/20–24 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/plant/__init__.py` (docstring only), `backend/modules/plant/migrations.py` (`MIGRATIONS: list[tuple[str, str]]`, same shape as `backend/modules/pricing/migrations.py`, and `TENANT_TABLES: tuple[str, ...]`, children before parents; **no** `manifest.py`, so the loader does not list the module); Test `backend/tests/test_plant_ddl.py` (needs a task database; rule 20).

**Tables** (all `plant_`, all with `tenant_id TEXT NOT NULL REFERENCES tenants(id) ON DELETE CASCADE`; ids `TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text` unless a natural key is shown; **no FK to any core table except `tenants`** — items, locations and orders are referenced by code `TEXT`; FKs between `plant_` tables as noted):
- `plant_settings` (PK `tenant_id`; `bucket_days SMALLINT CHECK IN (1,7)`, `horizon_periods`, `frozen_days`, `slushy_days`, `fences_source`, `default_lot_rule TEXT CHECK IN ('lot_for_lot','fixed_batch','poq','ww')`, `mto_rm_forecast BOOLEAN` (mirror of the core resolver parameter, RD26), `reports_move_stock BOOLEAN`, `updated_by/at`).
- `plant_resources` (E18, PK `(tenant_id, resource_code)`: `location_code`, `name`, `capacity_hours_week`, `shifts_per_day`, `hours_per_shift`, `efficiency_pct`, `calendar_code`, `active`, `source`).
- `plant_routings` (E19, PK `(tenant_id, item_code, location_code, resource_code)`: `sequence`, `hours_per_unit`, `setup_hours`, `batch_min_qty`, `batch_multiple_qty`, `batch_fixed_qty`, `production_lead_time_days`, `is_primary`, `subcontractor_location`, `source`).
- `plant_families` (E27, PK `(tenant_id, family_code)`: `cycle_days`, **`min_run_qty`**, `sequence_rank`, `changeover_hours`) and `plant_family_items` (PK `(tenant_id, family_code, item_code)`, FK to `plant_families`).
- `plant_item_params` (PK `(tenant_id, item_code, location_code)`: `family_code`, `lot_rule TEXT CHECK IN ('lot_for_lot','fixed_batch','poq','ww') NULL` (RD2/RD25), `pacing_output`, `potency_standard_pct`, `size_ratio JSONB`, `returnable`, `loss_rate`).
- `plant_bom_alternates` (PK `(tenant_id, parent_item, child_item)`: `alt_group`, `alt_priority`; the E17 contract has no such columns, RD25).
- `plant_mrp_runs` (`id, tenant_id, location_code, bucket_days, periods, started_at, finished_by, inputs_hash, status`).
- `plant_planned_orders` (`id`, **`order_ref` with `UNIQUE (tenant_id, order_ref)`** — RD3 matches core `production_orders.order_ref`, `item_code`, `location_code`, `resource_code`, `order_type` in `make|subcontract|buy_requirement`, `qty`, `start_date`, `due_date`, `need_period`, `late`, **`status` in `planned|firm|released|in_progress|confirmed_by_erp|closed|cancelled`**, `run_id` FK `plant_mrp_runs`, `firmed_by/at`).
- `plant_pegs` (`id`, `order_id` FK `plant_planned_orders` ON DELETE CASCADE, `parent_item`, `parent_ref`, `period`, `qty`).
- `plant_exceptions` (`id`, `run_id` FK `plant_mrp_runs` ON DELETE CASCADE, `kind`, `ref`, `item_code`, `delta_periods`, `qty`, `money_at_risk`, `code`, `firm`, `acked_by`, `acked_at`).
- `plant_production_reports` (E26, key `(tenant_id, order_ref, report_date)`: `item_code`, `good_qty`, `scrap_qty`, `consumed_item_code`, `consumed_qty`, `lot_code`, `final`, `source`) · `plant_yield_obs` · `plant_customer_forecasts` (E31) · `plant_toll_contracts` · `plant_subcontract_orders` · `plant_artwork_changes` · `plant_returnable_flows` (`item_code, month, shipped, returned`). (`plant_sop_versions` is not created: S&OP approval reuses the core demand-plan versions, RD26.)

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped` (information_schema in the scratch schema: all `plant_*`, each has `tenant_id` with an FK to `tenants`), `test_ddl_is_idempotent` (apply the list twice to the scratch schema through a helper in the test file), `test_no_core_table_altered` (no statement is an `ALTER TABLE` on a non-`plant_` table), `test_no_fk_to_a_core_table_except_tenants` (every foreign key references `tenants` or a `plant_` table), `test_tenant_tables_cover_every_created_table_children_first` (`TENANT_TABLES` equals the created set and no table appears before a table that references it), `test_bucket_days_check`, `test_planned_order_status_check` (accepts `in_progress`, refuses `done`), `test_order_ref_unique_per_tenant_not_across_tenants`, `test_lot_rule_check_accepts_ww`, `test_loader_does_not_list_plant_yet` (`"plant"` is absent from `{m.key for m in load_manifests()}`; D1-14 deletes this test).
- [ ] **2. Run** `BT tests/test_plant_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): module tables (migrations only, not yet registered)`.

## Task D1-11: Core — raw materials and `product_type` in status

**Lane:** SVC · **Effort:** M · **Covers:** PLT-01 · **Depends on:** B 12a, 40, 43, 46; C45

**Goal:** a raw material that has stock but no sales appears with its own stock; one never reported is `SIN_DATOS`; `product_type` is on every status row. This task also creates the first module-ON golden fixture (F-plant) and the capture-tool hook the later fixtures use.

**Files:** Modify `backend/inventory/service.py` (`_compute_inventory_status`: the item universe becomes items with sales/forecast ∪ items **typed** `raw_material | packaging | component | semi_finished` that have an `inventory_stock` row ∪ BOM children; a finished good with stock and no sales is **not** added; emits `product_type` from `items.product_type`, default `finished_good` labelled `default`), `backend/api/v1/inventory.py` (the `product_type` filter becomes effective), `backend/tests/golden/capture.py` and `fixtures.py` (additive: an `enabled_modules` entry per fixture so a fixture can be captured with a module ON; new fixture **F-plant**), `Frontend/src/lib/types.ts` (`product_type` on the status row, additive), `translations.ts` (reason `no_demand`, es/en/pt). Test `backend/tests/test_status_raw_materials.py`.

**Behaviour.** An RM with stock 500, no sales and a test `DemandSource` giving 20/day: cover 25 d. With lead time 30 d and review 7 d (protection 37 d) ⇒ row with `current_stock 500`, `product_type raw_material`, signal **`PEDIR_YA`** (spec PLT-01: "appears with stock 500 and a `PEDIR_*` signal"); with lead time 15 d (protection 22 d) ⇒ no order signal. A typed RM with stock and **no** demand source ⇒ row with signal `OK`, `avg_daily_eff 0`, reason `no_demand`, labelled `default`. An RM with no stock row and `stock_known=False` ⇒ `SIN_DATOS` (never 0). A finished good with stock and no sales: unchanged (no row). Existing rows unchanged.

**Golden (RD22: (a) item types the tenant entered, (b) one added key):** identical for F1–F4, R1 and F5 except the new field `product_type` on every row (`ALLOWED_NEW_FIELDS.json`; a key, not a number) — new rows appear only for typed non-finished items or BOM children, and none of those fixtures has any (assert). **F-plant** is captured (plant module ON, typed RMs, BOM).

- [ ] **1. Failing tests:** `test_raw_material_with_stock_and_no_sales_in_status`, `test_rm_stock_500_demand_20_lt_30_is_pedir_ya`, `test_rm_cover_25_lt_15_has_no_order_signal`, `test_unreported_raw_material_is_sin_datos`, `test_typed_rm_without_demand_is_ok_no_demand`, `test_finished_good_with_stock_and_no_sales_gets_no_row` (golden), `test_product_type_on_every_row`, `test_product_type_filter`, `test_status_unchanged_for_finished_goods_with_sales` (golden), `test_f_plant_fixture_matches`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `fix(planning): raw materials appear in status with their own stock; product_type on every row`.

## Task D1-12: Core — dependent DemandSource (multi-level BOM, kits)

**Lane:** SVC · **Effort:** M · **Covers:** PLT-02 (core side), PLT-09 (demand side), DIS-20 · **Depends on:** B 24, 45, 46; C45; D1-01, D1-11

**Files:** Create `backend/planning/sources/dependent.py` (registered by Task 46's discovery); Modify `backend/inventory/bom_service.py` (`explode_requirements` delegates to `forecasting_core.mrp.bom.explode`; response shape kept, adds `level`, `version`), `backend/planning/resolver.py` (register the switch `dependent_demand`, `ParamSpec` kind bool, default `False`, additive) and the Task 48 preset data (`manufacture` ⇒ `True`, source `preset`); Test `backend/tests/test_dependent_demand.py`.

**Behaviour.** Two kinds of line, both emitted **only when `dependent_demand` resolves true** for the tenant (RD22 case (a)). **Kits** (`line_type='kit'`, flow `kit_dependent`): the kit's own demand rate × `unit_factor` becomes component demand at the same location; the kit is not stocked unless `items.product_type='kit'` carries stock. **Make parents** (flow `bom_dependent`): for a parent with `supply_type='make'` at a location, its effective demand rate × the multi-level factor (scrap, yield, version valid on `ctx.today`, phantoms) becomes demand for every component at that location (rate-based when the plant module is OFF, RD26). The registry's counted-once rule (Task 46) drops `bom_dependent` lines when another active source covers that flow (the plant module, D1-16). BOM alternates are not read here (RD25). Provenance per row: `{"parent","path","factor","version"}`; "Ver por qué" names the switch and its source.

**Golden (RD22 case (a)):** identical for every existing fixture (`dependent_demand` is off and none has a BOM: assert); F-plant gains the expected rows with the switch on.

- [ ] **1. Failing tests:** `test_syrup_sugar_rate` (parent 100/day ⇒ sugar **30.612245/day**), `test_kit_two_a_one_b` (50 kits ⇒ A +100, B +50; kit row not stocked), `test_switch_off_emits_nothing_and_matches_wave_c_numbers` (the same BOM data with `dependent_demand` off ⇒ identical rows), `test_version_valid_on_context_date`, `test_phantom_children_get_demand`, `test_other_location_gets_nothing`, `test_covered_flow_is_dropped_when_plant_source_active` (fake source with `covers_flows={"bom_dependent"}`), `test_bom_change_makes_status_stale` (`bom_items` is already watched by Task 1), `test_manufacture_preset_turns_the_switch_on_and_says_preset`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_bom*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): dependent demand from multi-level BOMs and kits`.

## Task D1-13: Core — `PRODUCIR`, make supply, raw-material safety stock and requisitions

**Lane:** SVC · **Effort:** M · **Covers:** PLT-06 (action), PLT-09, PLT-03 (core effect), PLT-07 (core rounding) · **Depends on:** B 21, 37, 41; C20, C22, C45; D1-02, D1-11, D1-12

**Files:** Modify `backend/inventory/service.py` (rows with `supply_type='make'` get `action='PRODUCIR'`, quantity rounded by `round_to_rules(minimum=E08 moq, multiple=items.case_qty, fixed=E08 batch_fixed_qty)` — RD25: the contract has no `batch_min`/`batch_multiple` —, due date = today + resolved production lead time (`lead_time_days` via `ParamResolver`; manufacture preset 3 d†, source `preset`); RM rows get safety stock from dependent-demand variability and purchase signals with `demand_sources` provenance), `backend/inventory/roi_service.py` (the "record recommended order" writer accepts RM rows), `backend/planning/resolver.py` (parameter `mto_rm_forecast`, bool, default `False`; the plant settings screen writes it, RD26), **`Frontend/src/lib/types.ts` (`InventorySignal`/`action` union gains `PRODUCIR`), the `/inventario` row chip, the action filter and the quantity/due-date columns, `translations.ts` (`PRODUCIR`, filter label, due date; es/en/pt)**. Test `backend/tests/test_status_make_and_rm.py`, `Frontend/tests/inventory_producir.mjs` (chip, filter, quantity and due date model), `TSC`, RESP on `/inventario` at 360/768/1440.

**Behaviour.** `PRODUCIR` only for `make` rows (spec PLT-06: "status row shows PRODUCIR with quantity, due date and line"); the **line** is shown from the row's `supply` provenance when the plant module is ON (D1-16: `PlantSupply` lines carry `line`), since core cannot read `plant_routings`, and is `—` otherwise. MTO items (`mto=true`) produce only against committed orders (forecast ignored unless the core parameter `mto_rm_forecast` is true). RM safety stock `σ_dep = sqrt(Σ_i (f_i × σ_parent_i)²)` (two parents: f=2, σ=10 and f=1, σ=20 ⇒ **28.284271**/day), RM service level 0.98 from the preset, only when `dependent_demand` (D1-12) is on. A recommendation recorded for an RM carries its dependent-demand note on the PO line.

**Golden (RD22 case (a)):** identical for rows without `supply_type='make'` or BOM — `supply_type` defaults to `buy` and is set only by the tenant; the new `action` value `PRODUCIR` appears only in F-plant (`ALLOWED_NEW_FIELDS.json`).

- [ ] **1. Failing tests:** `test_make_item_shows_producir_with_batch_rounding` (need 1,240 L, `batch_fixed_qty 500` ⇒ quantity 1,500), `test_batch_min_is_moq_and_multiple_is_case_qty` (moq 100, case_qty 50: need 37 ⇒ 100; need 120 ⇒ 150), `test_mto_item_ignores_forecast`, `test_mto_item_uses_forecast_when_parameter_true`, `test_rm_sigma_from_two_parents`, `test_rm_gets_pedir_from_dependent_demand` (stock 100, demand 20/d, L 15 ⇒ PEDIR_YA), `test_recorded_rm_order_keeps_dependency_note`, `test_buy_items_unchanged` (golden). Node test: PRODUCIR chip, filter and due-date model.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `tests/test_roi*.py` + `TSC` + RESP → PASS.
- [ ] **5. Commit** `feat(planning): PRODUCIR action, raw-material safety stock and requisitions`.

## Task D1-14: Module `plant` — manifest, settings, appliers E18/E19/E26/E27/E31

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-04 (settings), PLT-08 (data), PLT-15 (data), PLT-17 (data), PLT-20 (data) · **Depends on:** B 13, 24, 45, 47; D1-10

**Files:** Create `backend/modules/plant/manifest.py` (`key="plant"`, `route="/plan-de-produccion"`, `order=40`, `contract_entities` = the ids the registry in `forecasting_core/contract/entities_modules.py` gives E18, E19, E26, E27, E31, `status_input_tables=("plant_planned_orders","plant_settings","plant_routings","plant_resources")`, `tenant_tables=TENANT_TABLES` from D1-10 (rule 21)), `api.py` (router tag `plant`; `GET/PUT /plant/settings` admin, resources/routings/families CRUD analyst+), `settings.py`, `apply_resources.py`, `apply_routings.py`, `apply_reports.py`, `apply_families.py`, `apply_customer_forecasts.py` (each registers an `EntityApplier` with Task 13's `register_applier`); Modify `backend/api/public_surface.py` (tag), `backend/tests/test_module_manifests.py` (module list becomes `quality, procurement, pricing, plant`), `Frontend/src/i18n/translations.ts` (`modules.plant.title/desc`, es/en/pt), `Frontend/src/lib/api.ts` (types), `backend/modules/plant/locale_es.py` and `translations.ts` (`contract.row.exactly_one_of`, es/en/pt); **delete** `test_loader_does_not_list_plant_yet` from `backend/tests/test_plant_ddl.py`. Also `PUT/GET /plant/bom-alternates` (analyst+) over `plant_bom_alternates`. Test `backend/tests/test_module_plant_base.py`.

**Behaviour.** Defaults with no settings row: `bucket_days 7`, `horizon_periods 26`, `frozen_days 7`, `slushy_days 28`, `fences_source 'default'` (RD16; when a profile is declared the value comes from Task 48 data with source `preset`). E19 accepts exactly one of `hours_per_unit` / `units_per_hour` (both or neither ⇒ reject `contract.row.exactly_one_of`); `units_per_hour 1200` stores `hours_per_unit 8.3333e-4`. E18 `capacity_hours_week 80` stored; efficiency default 100 labelled `default`. E31 forecast rows become demand only through D1-20. `plant_settings.mto_rm_forecast` is written to the core resolver parameter of the same name (D1-13); alternates (`plant_bom_alternates`) apply only inside this module's MRP (RD25).

**Golden:** module OFF ⇒ identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing` (enable, add a resource, disable ⇒ status equals golden), `test_toggle_off_on_keeps_data`, `test_entities_refused_when_off` (409 `module_not_enabled`), `test_settings_defaults_and_source`, `test_settings_admin_only` (viewer 403, analyst 403, admin 200), `test_routing_exactly_one_rate_column`, `test_units_per_hour_converted`, `test_resource_capacity_stored`, `test_migrations_registered_in_manifest_order`, `test_virgin_database_bootstraps_with_plant_migrations` (an empty database through `run_all(strict=True)` creates every `plant_` table: no FK to a core table), `test_tenant_erasure_removes_plant_rows_and_export_contains_them` (module on **and** off), `test_bom_alternates_crud_and_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_plant_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py tests/test_tenant_data.py tests/test_tenant_cascade_fk.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(plant): module manifest, settings and production master data`.

## Task D1-15: MRP run service, planned orders, pegging, exceptions

**Lane:** PLANT · **Effort:** L · **Covers:** PLT-03, PLT-05, PLT-07 (applied), PLT-09 (requisition to PO), PLT-21 (stored), PLT-31 (rule `ww`) · **Depends on:** B 15, 16, 21, 24, 46; C20; D1-01, 02, 03, 05, 12, 14

**Files:** Create `backend/modules/plant/mrp_inputs.py`, `mrp_service.py`; Modify `backend/modules/plant/api.py` (`POST /plant/mrp/run` analyst+, `GET /plant/mrp/runs/{id}`, `GET /plant/planned-orders`, `POST /plant/planned-orders/{id}/to-po`). Test `backend/tests/test_plant_mrp.py`.

**Behaviour.** One run per plant location. Items = `make` items at the plant plus everything their BOM reaches. **Independent gross** per bucket = session forecast (winner series read through `forecast_store`) + committed orders by due date (an order with `consumes_forecast` replaces the forecast it covers, E14), except **MTO** items (committed orders only, the customer order ref becomes the peg; RM forecast only when `mto_rm_forecast`) and **ATO** (forecast enters at component level). On hand = available stock (Task 44 buckets); scheduled receipts = `SupplySource` lines by `expected_date`; SS from the resolver; lead time = routing `production_lead_time_days` else resolver LT; lot rule = `plant_item_params.lot_rule`, else `plant_settings.default_lot_rule`, else the E08 `lot_sizing_rule` (`lot_for_lot|fixed_batch|poq`, with `poq_periods` and `batch_fixed_qty`); minimum = routing `batch_min_qty`, else E08 `moq`; multiple = routing `batch_multiple_qty`, else `items.case_qty` (RD25: the contract has no `ww`, `batch_min` or `batch_multiple`); BOM alternates come from `plant_bom_alternates`; the run calls D1-03 `run_mrp(items, bom, periods=…, period_start=…, firm=…, frozen_periods=…, slushy_periods=…)` with the plant's firm and released orders (module rows and core `production_orders`) as `firm`, so versions are chosen on each order's due date and fences are applied inside the run (D1-16 persists the fence messages). Result stored in `plant_mrp_runs / plant_planned_orders / plant_pegs / plant_exceptions` (exceptions = D1-05 against the previous run). `buy` components are stored as `order_type='buy_requirement'`; `to-po` records one through the core recommended-order writer on a user click (RD4). Compute cost C2: O(items × periods); 2,000 items × 26 weeks asserted under 5 s.

**Golden:** module OFF identical; F-plant gains the run fixture.

- [ ] **1. Failing tests:** `test_three_level_fixture_matches_hand_table` (D1-03's F/S/R data loaded through the service ⇒ identical planned orders), `test_mto_item_uses_orders_only_and_pegs_order_ref`, `test_ato_forecast_enters_at_component_level`, `test_vessel_batch_1240_l_is_three_batches`, `test_poq_two_weeks_merges_requirements`, `test_ww_rule_bounded_by_default_span_8`, `test_ww_chosen_in_item_params_not_in_e08`, `test_alternate_component_chosen_by_priority`, `test_bom_version_follows_each_orders_due_date`, `test_run_is_idempotent`, `test_exceptions_sorted_by_money_and_stored`, `test_requirement_to_po_uses_core_writer_and_is_audited`, `test_run_and_to_po_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + module tests + `GOLD` → PASS.
- [ ] **5. Commit** `feat(plant): weekly time-phased MRP with pegging, lot rules and exceptions`.

## Task D1-16: Plant sources, WIP, fences, firm / release / export

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-04, PLT-06 (orders), PLT-10 · **Depends on:** B 45, 46; C20; D1-03, 14, 15

**Files:** Create `backend/modules/plant/sources.py` (`PlantSupply`, `PlantDependentDemand`), `orders.py` (firm, unfirm, release, cancel), `export.py`; Modify `backend/modules/plant/manifest.py` (`demand_sources`, `supply_sources`), `api.py` (`POST /plant/planned-orders/{id}/firm|unfirm|release|cancel`, `GET /plant/planned-orders/export.csv`). Test `backend/tests/test_plant_sources_orders.py`.

**Behaviour.** `PlantSupply` = firm/released/in-progress `plant_planned_orders` ∪ core `production_orders` with status released/in-progress, **minus** planned rows whose `order_ref` exists in `production_orders` (RD3; marked `confirmed_by_erp`). An open order of 500 u due day 3 covers the day-5 need (PLT-10). `PlantDependentDemand` (flow `bom_dependent`, `covers_flows={"bom_dependent"}`): consumption of firm/released orders at their start date; components are reserved (`reserved_for_orders` provenance). Firm orders are **inputs** of the run (D1-03: a frozen or slushy firm order is a fixed receipt and its children are exploded from the firm quantity; a free-zone firm order is replaced); the plant's frozen/slushy days are converted by RD15, and the run's fence messages (`blocked`, `proposed_changes`, `replaced`) become exception rows, never a silent edit. `PlantSupply` lines carry `provenance.line` (the routing resource) so the core `PRODUCIR` row (D1-13) can show the production line. Release exports CSV in the E12 production shape so the ERP file round-trips through Task 21's loader.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_open_order_covers_later_need`, `test_firmed_order_inside_frozen_not_moved_by_rerun_and_children_use_the_firm_quantity` (firm 100, need 80 ⇒ the child requirement is 100 × factor, an exception row `blocked` proposes 80), `test_slushy_change_is_proposed_not_applied`, `test_free_zone_replaced`, `test_supply_line_provenance_carries_the_production_line`, `test_planned_order_dropped_when_erp_row_exists`, `test_components_reserved_for_released_order`, `test_firm_release_cancel_permission_pairs`, `test_firm_makes_status_stale`, `test_export_csv_roundtrips_through_e12_loader`, `test_core_dependent_source_dropped_when_plant_on`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(plant): supply and dependent-demand sources, fences, firm and release`.

## Task D1-17: RCCP service and S&OP by family

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-08, PLT-22 · **Depends on:** B 14, 15, 42; D1-04, 14, 15

**Files:** Create `backend/modules/plant/capacity.py`, `sop.py`; Modify `api.py` (`GET /plant/capacity?weeks=`, `POST /plant/capacity/apply-pull-forward`, `GET /plant/sop?family=&months=12`, `POST /plant/sop/{family}/{month}/approve|reopen`). Test `backend/tests/test_plant_capacity_sop.py`.

**Behaviour.** Weekly capacity per resource = `weekly_capacity_hours(shifts, hours_per_shift, working_days from the plant calendar, efficiency)`, or `capacity_hours_week × efficiency` when shifts are not given; toll-contract hours (D1-20) are subtracted. Load = planned/firm/released orders × routing. Overloads list their orders; suggestions are never applied by a run: `apply-pull-forward` moves one **planned** order (a firm order answers 409 `order_firm`; es/en/pt key added here, rule 22). S&OP: family demand per month (consensus units from the demand plan) × routing hours vs monthly capacity; approval and reopening call the **core demand-plan version service** (`backend/inventory/demand_plan_service.py`: versions are immutable, approval exists; PLT-22 "approved version frozen (exists)", RD26) — the module stores nothing of its own for S&OP and reads the consensus units from it.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_week_3_overload_118_96_percent_with_two_orders`, `test_efficiency_90_raises_utilisation_to_132_18`, `test_holiday_week_has_64_hours`, `test_pull_forward_suggestion_b_to_week_2`, `test_apply_refuses_firm_order`, `test_sop_month_hours_vs_capacity` (family 300,000 u at 1,000 u/h = 300 h vs 4×80 = 320 h ⇒ 93.75 %; 350,000 u ⇒ 109.4 % flagged), `test_sop_approve_freezes_version_and_reopen_bumps` (through the core service; no module table written), `test_capacity_and_sop_permission_pairs`.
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

**Behaviour.** RM lots (core lot service, status `released` only) vs planned consumption by date ⇒ at-risk units and a "use earlier" suggestion. FG: a planned order's start is not earlier than `produce_no_earlier_than(need, shelf_life_days, mrsl_days)` with MRSL = the largest customer MRSL among the item's committed orders, else `items.receipt_mrsl_days`, else 0; an order forced later than its need date raises exception `too_late_for_mrsl` (es/en/pt keys added here, rule 22). Artwork changes (`plant_artwork_changes`) drive `artwork_runout` and the MOQ-vs-obsolescence cost. Returnables: monthly shipped/returned ⇒ learned rate ⇒ `returnable_buy_qty`.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_rm_lot_expiring_before_consumption_flags_200_units`, `test_fg_start_not_before_2027_01_15`, `test_artwork_change_leaves_26000_obsolete_worth_1300`, `test_open_po_excess_suggested_for_cancel`, `test_returnable_rate_92_percent_buy_984`, `test_quarantined_lot_excluded`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(plant): expiry risk, production window, packaging run-out and returnables`.

## Task D1-20: Subcontracting and toll manufacturing

**Lane:** PLANT · **Effort:** M · **Covers:** PLT-16, PLT-17 · **Depends on:** B 15, 23, 44; C28, C29, C36, C38; D1-07, 14, 15

**Files:** Create `backend/modules/plant/subcontract.py`, `toll.py`; Modify `sources.py` (customer-forecast `DemandSource`, subcontract supply/consumption), `api.py` (`POST /plant/subcontract-orders`, `POST /plant/subcontract-orders/{id}/send`, `GET/PUT /plant/toll-contracts`). Test `backend/tests/test_plant_subcontract_toll.py`.

**Behaviour.** A `make` item whose routing has `subcontractor_location` produces a `subcontract` planned order; **send** moves the components to the `subcontractor` location through the core transfer writer (explicit action, audited, RD4); components there count only toward that order; FG receipt due `= send + subcontract LT`. Toll: `plant_customer_forecasts` rows become a `DemandSource` with `source='customer_forecast'` (1,000/month ⇒ 33.33/day) and the statistical forecast of those item×customer pairs is dropped through the per-item×location `covers(sku, location, flow)` filter of the counted-once hook, which **DI-02a** adds (this task edits no core file); customer-supplied RM uses the `customer` owner bucket (Task 44): excluded from owned capital, usable only for that customer's orders; `plant_toll_contracts(customer, resource, hours_per_week)` reduce the capacity D1-17 reports (20 h on L1 ⇒ 60 h available).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_subcontract_receipt_due_send_plus_lt` (2027-03-01 + 10 ⇒ 2027-03-11), `test_components_at_subcontractor_not_available_to_plant`, `test_send_creates_transfer_through_core_writer`, `test_customer_forecast_is_demand_and_replaces_statistical_forecast`, `test_customer_owned_rm_not_in_capital`, `test_toll_contract_reduces_capacity_to_60_hours`, `test_send_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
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

**Files:** Create `backend/modules/plant/kpis.py`, `readiness.py`, `locale_es.py`; Modify `translations.ts` (`mrp.exception.expedite|defer|cancel|new|release_late|below_ss` with their params, es/en/pt, rule 22), `api.py` (`GET /plant/kpis?from=&to=`, `GET /plant/exceptions`, `POST /plant/exceptions/{id}/ack`, `GET /plant/readiness`). Test `backend/tests/test_plant_kpis_readiness.py`.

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

**Files:** Create `Frontend/src/components/modules/plant/{ReportForm,SubcontractView,TollContracts,SettingsForm,ResourcesTable,FamiliesTable}.tsx` (every table is a `ResponsiveTable` with column `priority` and phone `card` roles; every modal a `Dialog`); Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/plant_report_form.mjs` (six-field model, offline queue payload), RESP, `TSC`.

**Behaviour.** `ReportForm` is a `Dialog phone='fullscreen'` with six fields, numeric keypad inputs, last order preselected, success toast; usable one-handed at 360 px. Settings (admin): buckets, horizon, fences with the "supuesto" label while default/preset; lines and routings editable with CSV upload; families and sequence ranks.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(plant-ui): floor report form, subcontracting, settings, lines and families`.

---

# PART D2 — `retail` (stores and CEDIS: RET)

Spec WP-D2. Tasks D2-01 … D2-10 are **Lane 0**. Three tasks (D2-11, D2-12, D2-13) are SVC-lane core changes because presentation stock, fresh ordering, the store calendar and promo build change the recommended quantity (RD6); D2-18 is a core fix no work package owned (RD12).

## Task D2-01: LANE 0 — `retail/newsvendor.py` fresh-food ordering

**Lane:** L0 · **Effort:** S · **Covers:** RET-13 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/newsvendor.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_retail_newsvendor.py`.

**Interfaces (produces):**
```python
def critical_ratio(*, margin: float, waste_cost: float) -> float          # cu/(cu+co); 0 < CR < 1 else ValueError
def weekday_factors(daily_sales: Sequence[tuple[date, float]]) -> list[float]   # Mon..Sun, mean 1.0; flat 1.0 when < 14 days
@dataclass(frozen=True) class FreshOrder: quantity: float; mean: float; sd: float; z: float; critical_ratio: float; days_covered: int
def fresh_order_quantity(*, base_mean: float, base_sd: float, factors: Sequence[float], start_weekday: int,
                         days_covered: int, critical_ratio: float, usable_on_hand: float = 0.0,
                         shelf_life_days: int | None = None) -> FreshOrder
def empirical_quantile_order(samples: Sequence[float], critical_ratio: float, *, usable_on_hand: float = 0.0) -> float
def waste_and_availability(*, received: float, sold: float, days: int, stockout_days: int) -> tuple[float | None, float | None]   # None on a zero denominator
```
**Behaviour (RD9).** `CR = cu/(cu+co)`: `cu` = margin lost per missed unit, `co` = cost of an unsold unit net of salvage plus handling (spec: margin 30 %, waste 70 % ⇒ **CR 0.30**, the order is the 0.30-quantile of demand). `fresh_order_quantity`: `days = min(days_covered, shelf_life_days)`; per covered day `d` (weekday `(start + d) mod 7`): mean `base_mean × f`, sd `base_sd × f`; the covered demand has `mean = Σ`, `sd = sqrt(Σ sd_d²)`; `Q = mean + z(CR) × sd` with `z = statistics.NormalDist().inv_cdf(CR)` (stdlib; no scipy needed), floored at 0; `quantity = max(0, Q − usable_on_hand)` (rounding to pack is the caller's, never here). `empirical_quantile_order` uses the linear-interpolation quantile at `CR`. `waste = (received − sold)/received`, `availability = 1 − stockout_days/days`.

- [ ] **1. Failing tests:** `test_critical_ratio`: `(margin 0.30, waste_cost 0.70) = 0.30`; `(0.5, 0.5) = 0.5`; 0 or negative raises. `test_normal_quantile_order`: mean 100, sd 20 via `days_covered=1`, factor 1 ⇒ Q = 100 + z(0.30)×20 = **89.511990** (z = −0.524401). `test_weekday_factors`: two weeks of `[40,45,45,50,60,70,40]` ⇒ `[0.8,0.9,0.9,1.0,1.2,1.4,0.8]`; 10 days ⇒ all 1.0. `test_friday_cover_three_days`: base mean 50, sd 10, factors above, `start_weekday=4` (Friday), 3 days, CR 0.30, usable 20 ⇒ mean **170**, sd **20.099751**, Q **159.459680**, quantity **139.459680**. `test_shelf_life_caps_days`: `shelf_life_days=2` ⇒ days 2, mean 130, sd 18.439089, Q **120.330532**. `test_empirical_quantile`: samples `[80,90,100,110,120]`, CR 0.30 ⇒ **92.0**. `test_waste_and_availability`: received 100, sold 88 ⇒ waste 0.12; 28 days with 2 stockout days ⇒ availability 0.928571; `received=0` ⇒ waste `None` (never `ZeroDivisionError`), `days=0` ⇒ availability `None`.
- [ ] **2. Run** `ET tests/test_retail_newsvendor.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): newsvendor order quantity for fresh items`.

## Task D2-02: LANE 0 — presentation stock, store delivery calendar, new-store forecast

**Lane:** L0 · **Effort:** M · **Covers:** RET-05, RET-21, RET-04, RET-23 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/retail/presentation.py`, `retail/delivery_calendar.py`, `retail/new_store.py`; Test `ForecastingCore/tests/test_retail_store_policy.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class UpTo: level: float; capped: bool; floor_applied: bool; display_exceeds_shelf: bool
def presentation_order_up_to(*, safety_stock: float, cycle_stock: float, display_min: float = 0.0, shelf_max: float | None = None,
                backroom_max: float | None = None, promo_display: float = 0.0, in_promo: bool = False) -> UpTo
def deliveries(start: date, delivery_weekdays: Iterable[int], holidays: Collection[date], n: int) -> list[date]
def next_delivery(on_or_after: date, delivery_weekdays, holidays) -> date
def review_period_days(delivery_date: date, delivery_weekdays, holidays) -> int
def order_to_delivery(order_date: date, *, lead_days: int, delivery_weekdays, holidays) -> date
def clone_forecast(reference_weekly: Sequence[float], *, scale_factor: float) -> float
def initial_fill(display_min: float, weekly_forecast: float, *, weeks: float = 2.0) -> float
def blended_forecast(clone: float, own_weekly_avg: float, own_weeks: int, *, ramp_weeks: int = 8) -> float
```
**Behaviour.** `presentation_order_up_to` (named so it is never confused with Wave C's `reorder_policy.order_up_to`, the (s,S) level): `effective_display_min = min(display_min, shelf_max)` when `shelf_max` is given (also when `backroom_max > 0`: the shelf, not shelf + backroom, bounds the display minimum) and `display_exceeds_shelf = display_min > shelf_max`; `base = max(ss + cycle, effective_display_min)`; `cap = shelf_max + (backroom_max or 0)` when `shelf_max` is given (None ⇒ no cap); `level = min(base, cap)`, `capped = base > cap`; promo display stock is added **after** the cap and only when `in_promo`: `level += promo_display`. A nominal delivery on a holiday moves to the next non-holiday day (duplicates collapse); `review_period_days = next delivery − this delivery`; `order_to_delivery` = first delivery on/after `order_date + lead_days`. `clone_forecast = mean(reference_weekly) × scale_factor` (`reference_weekly` = the weekly average of each reference store). `blended_forecast = (1−w)·clone + w·own` with `w = min(1, own_weeks/ramp_weeks)`. `delivery_weekdays` is an iterable of ints 0–6 (Monday = 0, the contract convention); the caller converts Wave C's bitmask (`[d for d in range(7) if mask >> d & 1]`, done once in D2-12).

- [ ] **1. Failing tests:** `test_up_to_floor_and_cap` (`presentation_order_up_to`): ss 12 + cycle 18 = 30, display_min 36, shelf 40, backroom 10 ⇒ **36** (floor applied); ss+cycle 60 ⇒ **50**, `capped`; promo window with display 24 ⇒ 36+24 = **60**; capped case + promo ⇒ 50+24 = **74**. `test_convenience_no_backroom`: shelf 40, backroom 0, ss+cycle 60 ⇒ **40**. `test_display_exceeds_shelf`: shelf 30, display_min 36 ⇒ level 30, flag true; with `backroom_max 10` and ss+cycle 20 ⇒ `effective_display_min` 30, level 30, flag true, `capped` false (cap 40). `test_no_shelf_no_cap`. `test_deliveries_mon_thu`: from Monday 2027-01-04 ⇒ `[01-04, 01-07, 01-11, 01-14]`; `review_period_days` at 01-04 = **3**, at 01-07 = **4**. `test_holiday_shifts_delivery`: holiday 2027-01-07 ⇒ `[01-04, 01-08, 01-11]`; review at 01-04 = **4**, at 01-08 = **3**. `test_order_to_delivery`: order Friday 2027-01-08, lead 1, Mon/Thu ⇒ **2027-01-11**. `test_new_store`: references `[100,140]`, scale 0.5 ⇒ **60.0**; `initial_fill(24, 60) = 144.0`; own average 80 after 4 weeks ⇒ **70.0**; 8 weeks ⇒ 80.0; 0 weeks ⇒ 60.0.
- [ ] **2. Run** `ET tests/test_retail_store_policy.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): presentation stock, store delivery calendar and new-store forecast`.

## Task D2-03: LANE 0 — `drp/netting.py` time-phased network requirements

**Lane:** L0 · **Effort:** M · **Covers:** RET-07, DIS-21, RET-06 (split) (maths) · **Depends on:** D1-03 (imports `forecasting_core.mrp.netting.net_item`, `ItemInput`, `IndLine`; D1-03 guarantees same-period gross lines are pegged in input order, independent first) · **Existing files touched:** none

**Files:** Create `forecasting_core/drp/netting.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_drp_netting.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class StoreNeed: location: str; item: str; period: int; qty: float
@dataclass(frozen=True) class LateNeed: location: str; item: str; period: int; qty: float; late_by_periods: int
@dataclass(frozen=True) class DrpPeg: location: str; store_period: int; qty: float
def split_by_supply(needs: Sequence[StoreNeed], direct: Collection[tuple[str, str]]) -> tuple[list[StoreNeed], list[StoreNeed]]  # via_cedis, direct (DSD)
@dataclass class Offset: gross: list[float]; pegs: dict[int, list[DrpPeg]]; late: list[LateNeed]; beyond_horizon: list[StoreNeed]
def offset_needs(needs: Sequence[StoreNeed], lane_lead_periods: Mapping[str, int], *, periods: int) -> Offset
@dataclass class DrpPlan: gross: list[float]; plan: ItemPlan; late: list[LateNeed]; beyond_horizon: list[StoreNeed]
def run_drp(needs: Sequence[StoreNeed], lane_lead_periods: Mapping[str, int], cedis: ItemInput, *, periods: int) -> DrpPlan
```
**Behaviour.** A store need at period `t` with lane lead `L` is a CEDIS gross requirement at `t − L`; if `t − L < 1` the quantity is added at period **1** and reported as `LateNeed(late_by = 1 − (t − L))`. A need with `t − L > periods` is outside the horizon: it is returned in `beyond_horizon`, **never dropped**. Gross lines inside a period are ordered by location code (then store period) and passed to `net_item` as `IndLine(period, qty, ref=f"{store}@{store_period}")`, so FIFO pegging is deterministic; `run_drp` decodes each peg back from the `ref` into a `DrpPeg`. `run_drp` calls `net_item` for the CEDIS with that gross as an extra independent line and its own `scheduled_receipts` (open POs), so a CEDIS PO is net of CEDIS stock and open POs; pegs carry `(store, store period, qty)`. DSD pairs never reach the CEDIS.

- [ ] **1. Failing tests:** fixture — stores S1 `{2:30, 4:30, 6:30}`, S2 `{3:40, 5:40}`, S3 `{1:10, 4:10}`, lanes S1 1, S2 1, S3 2 periods, 6 periods.
  - `test_offset_gross`: CEDIS gross **`[40,50,30,40,30,0]`** (S3's period-1 need is late by 2 and lands in period 1: S1 30 + S3 10).
  - `test_late_need_reported`: `[LateNeed(S3, period 1, 10, late_by 2)]`.
  - `test_cedis_po_net_of_stock`: CEDIS on hand 60, supplier LT 2, lot-for-lot ⇒ planned receipts `[0,30,30,40,30,0]`, releases at periods `0` (late), 1, 2, 3; first order `late=True`.
  - `test_open_po_reduces_orders`: scheduled `{2:30}` ⇒ planned receipts `[0,0,30,40,30,0]` (period-2 order disappears).
  - `test_pegs_trace_to_stores`: the period-2 order (30) pegs `S2: store period 3, 20` and `S3: store period 4, 10`.
  - `test_dsd_pairs_excluded`: `direct={("S2","X")}` removes S2's needs from CEDIS gross.
  - `test_ten_stores_aggregate_by_week` (10 stores with equal needs of 5 at period 4 and lane 1 ⇒ gross 50 at period 3).
  - `test_need_beyond_horizon_is_returned_not_dropped`: S1 need 30 at period 8, lane 1, `periods=6` ⇒ not in the gross, `beyond_horizon == [StoreNeed(S1, X, 8, 30)]`.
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
**Behaviour.** Work in whole packs of `multiple` (`available_packs = floor(available/multiple)`, claims converted by `ceil`: a store receives whole packs). Step 1: fill presentation minimum gaps; if packs are fewer than the gaps, scale gaps proportionally. Step 2: the remainder is split by **residual need** (`need − min_gap`). Integer packs by largest remainder, ties by larger residual need then store code; no store receives more than `ceil(need/multiple) × multiple` (with `multiple = 1`: its need); leftovers are `unallocated`. D3-04's `round_allocation_to_packs` follows the same rule (RD17). `launch_split`: proportional to `shares` (normalised), largest remainder.

- [ ] **1. Failing tests:** claims A (need 80, min 20), B (50, 10), C (30, 10). `test_shortage_100_of_160`: **A 50, B 30, C 20** (min gaps 40, remaining 60 by residual 60/40/20 ⇒ 30/20/10). `test_scarcity_30_scales_minimums`: **A 15, B 8, C 7** (raw 15/7.5/7.5; the odd unit goes to B, the larger need). `test_packs_of_6`: available 100 ⇒ 16 packs: **A 48, B 30, C 18, unallocated 4**. `test_abundance_caps_at_need`: available 500 ⇒ A 80, B 50, C 30, unallocated 340; with packs of 6 ⇒ **A 84, B 54, C 30**, unallocated 332 (whole packs, never above `ceil(need/6)·6`). `test_launch_split`: 100 with `{A .5, B .3, C .2}` ⇒ 50/30/20; 101 ⇒ **A 51**, 30, 20; shares `{A 5, B 3, C 2}` normalised the same.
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

- [ ] **1. Failing tests:** `test_probability`: `(0.8, 5.0)` ⇒ **0.981684**; `(rate, 3/rate)` ⇒ **0.950213**. `test_detect_and_rank`: row1 rate 0.8, days 5, stock 10, cost 20 (threshold 3.75) ⇒ value **196.336872**; row2 rate 2.0, days 2.0, stock 3, cost 5 (threshold 1.5) ⇒ **14.725265**; order `[row1, row2]`. `test_exclusions`: rate 0.4 (below `min_rate`); stock 0; days 3.0 (< 3.75); days exactly 3.75 (not strictly greater). `test_thresholds_are_parameters`: `min_rate=0.3, gap_multiple=2` includes the rate-0.4 row when days > 5.0.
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
**Behaviour.** Promo days (`start ≤ d ≤ end`) demand `base × (1 + uplift/100)`; the `dip_days` after `end` demand `base × (1 − dip_pct/100)`. `arrival_deadline` = `start − R` ("arrives ≥ 1 R before start"). `promo_extra_cover` = Σ over `days` from `start` of `(demand_d − base)`. With `horizon_end=None` the map covers `start … end + dip_days` (so the total demand is 252 + 59.5 = 311.5 and `projected_leftover` is stock − 311.5). Leftover is stock minus total demand through the last modelled day, floored at 0 with the shortfall reported.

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
**Behaviour.** `broken_size`: true when at least `min_core_zero` core sizes are at 0 **and** `season_left_pct ≥ min_season_left`. `markdown_step`: triggered when `weeks_of_supply > weeks_left`; `price` is the **original full price** and every step applies to it (never to an already marked-down price); the next step is the smallest `step > applied_step` whose price `price × (1 − step)` is at least the margin floor `cost / (1 − min_margin_pct/100)` — a margin on price, the same rule as `backend/modules/pricing/recommend.py` (`price ≥ cost / (1 − min_margin_pct/100)`), so the retail ladder and the pricing module never disagree (RD13); none ⇒ `apply=False, reason="min_margin"`; not triggered ⇒ `reason="no_need"`.

- [ ] **1. Failing tests:** `test_broken_size`: stock `{S0, M0, L5, XL2, XXL0}`, core `{S,M,L,XL}`: season left 0.45 ⇒ True; 0.20 ⇒ False; only one core zero ⇒ False. `test_markdown_ladder`: price 100, cost 55, min margin 10 % (floor 55/0.9 = **61.1111**): WOS 8 > left 5, applied 0 ⇒ step 0.10, price **90.0**; applied 0.20 ⇒ step 0.30, price **70.0** (≥ 61.1111); applied 0.30 ⇒ the next step 0.50 gives 50 < 61.1111 ⇒ `apply=False, reason="min_margin"`; WOS 4 ≤ left 5 ⇒ `no_need`. `test_floor_matches_the_pricing_module`: price 69, cost 56.4, margin 10 %, WOS 8 > left 5, applied 0 ⇒ step 0.10 gives 62.10 < floor 62.6667 ⇒ `apply=False, reason="min_margin"` (a markup-on-cost floor of 62.04 would have allowed it). `test_ladder_skips_steps_below_applied`.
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
**Behaviour.** `rebalance`: for each shortage location, donors are ranked by `transfer_cost(qty) = fixed + per_unit × qty` for the quantity at hand (not by `per_unit` alone, which ignores `fixed`); `qty = min(excess, shortage)`; `transfer_cost = fixed + per_unit × qty`; `margin_at_risk = qty × unit_margin`; propose only when `transfer_cost < margin_at_risk`; a lane marked `assumed` carries `assumed_lane=True` (the default 1-day free lane stays labelled). `rtv_candidates`: lots with `0 ≤ days_to_expiry ≤ window_days`; `qty_to_return = max(0, qty − daily_rate × days_to_expiry)`; expired lots (`< 0`) are excluded (write-off, not RTV). `redistribute_demand`: demand of an out-of-stock item × `transfer_rate` moves to the in-stock items of the group in proportion to their own rates; the out-of-stock item is omitted from the result.

- [ ] **1. Failing tests:** `test_rebalance_proposed`: A excess 40, B shortage 25, margin 3.0, lane A→B `per_unit 0.5, fixed 20` ⇒ qty **25**, cost **32.5**, margin at risk **75.0**; fixed 80 ⇒ cost 92.5 ⇒ no proposal; assumed lane is flagged. `test_rebalance_prefers_cheaper_donor` (donor X `per_unit 0.2, fixed 50` vs donor Y `per_unit 0.9, fixed 0` for qty 25: Y wins, 22.5 < 55). `test_rtv_window`: lot L1 120 units, 60 days, rate 0.5/day, window 90 ⇒ sells 30, return **90**; lot at 120 days ⇒ none; lot at −5 days ⇒ none. `test_substitution`: A 4/day out of stock, B 6, C 2, transfer 0.5 ⇒ **{B: 7.5, C: 2.5}**; nothing out of stock ⇒ rates unchanged.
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

**Lane:** L0 (DDL) · **Effort:** S · **Covers:** table homes for RET-03/08/11/15/17/23 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/retail/__init__.py` (docstring only), `backend/modules/retail/migrations.py` (`MIGRATIONS` and `TENANT_TABLES`, children first); Test `backend/tests/test_retail_ddl.py` (task database, scratch schema, rule 20).

**Tables** (`retail_`, tenant-scoped as in D1-10, no FK to a core table except `tenants`):
- `retail_settings` (PK `tenant_id`; `edit_reason_pct` 50, `phantom_min_rate` 0.5, `phantom_gap_multiple` 3.0, `substitution_transfer_pct` 50, `new_store_ramp_weeks` 8, and a `<param>_source` column per value (`edit_reason_pct_source`, …) so the readiness screen can list `default` values, RD16).
- `retail_assortment` (E22 — contract key `(item_code, location_code)`, `set_replace`; PK **`(tenant_id, item_code, location_code)`**: `ranged`, `valid_from`, `valid_to`, `facings`, `planogram_code`, `source`; the validity of a listing is the `valid_from`/`valid_to` of that one row, a re-listing replaces the row).
- `retail_store_params` (PK **`(tenant_id, location_code)`**: `cage_m3`, `reference_locations TEXT[]`, `scale_factor`, `open_date`).
- `retail_phantom_candidates` (`sku`, `location_code`, `probability`, `value_at_risk`, `status` in `open|count_requested|confirmed_ok|dismissed`, `detected_on`).
- `retail_allocations` + `retail_allocation_lines` (FK to the allocation) · `retail_launches` · `retail_markdowns` (`sku`, `from_price`, `to_price`, `step`, `status` `suggested|approved|rejected`) · `retail_rtv_suggestions` · `retail_store_order_edits` (`location_code`, `sku`, `suggested_qty`, `edited_qty`, `reason`, `edited_by`, `edited_at`) · `retail_season_calendar` (retail-only: `category`, `season_start`, `season_end`; E30 `seasons` is a distributor entity and is not reused).
- **No `retail_size_curves`**: Wave C C37 creates the core `size_curves` table (`source 'learned'|'file'`) with the E33 upload applier; uploaded and learned curves live there (RD17).

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped`, `test_ddl_is_idempotent`, `test_no_core_table_altered`, `test_no_fk_to_a_core_table_except_tenants`, `test_tenant_tables_cover_every_created_table_children_first`, `test_assortment_pk_is_the_contract_key` (a second row for the same item and location is refused; the same pair under another tenant is accepted), `test_store_params_pk_is_tenant_and_location` (location `S1` under two tenants is accepted), `test_no_size_curve_table_here`, `test_loader_does_not_list_retail_yet` (`"retail"` absent from `load_manifests()` keys; D2-14 deletes this test).
- [ ] **2. Run** `BT tests/test_retail_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): module tables (migrations only, not yet registered)`.

## Task D2-11: Core — store policy: presentation floor, order-up-to cap, promo display stock

**Lane:** SVC · **Effort:** M · **Covers:** RET-05, RET-21 (core effect) · **Depends on:** B 37, 43; C22, C42, C45; D2-02

**Files:** Modify `backend/inventory/service.py` (a store row's order-up-to level = `presentation_order_up_to(...)` with `display_min_qty`, `max_qty` (shelf), `backroom_max_qty` from `ParamResolver`; promo display quantity from the planned promotion's `display` mechanic at that location), `backend/planning/resolver.py` (register the switch `store_policy ∈ {'b37','store'}`, default `'b37'`, and `max_qty`, `backroom_max_qty` as resolver parameters if Task 37 did not; additive), Task 48 preset data (`retail` ⇒ `store`, source `preset`), `translations.ts` (reason `capped_by_shelf`, es/en/pt, rule 22), `backend/tests/golden/fixtures.py` (new fixture **F-retail**, created here with `enabled_modules`/switch on). Test `backend/tests/test_status_presentation.py`.

**Relation to Wave B Task 37 and Wave C C42.** Task 37 already makes `display_min_qty` floor safety stock and `max_qty` cap `position + order`; C42 adds `order_up_to_qty` (the S of the s<S policy). D2-11 **replaces** the Task 37 display/max handling only for a row where `store_policy='store'` **and** (`backroom_max_qty` is set or the location role is `store`); every other row keeps Task 37 exactly. Where it applies, the floor and the cap are applied to C42's `order_up_to_qty` when the resolved ordering policy is `sS`, and to the base-stock target otherwise.

**Behaviour.** A store row with `display_min_qty 36`, `max_qty 40`, `backroom_max_qty 10` and SS+cycle = 30 ⇒ target 36; SS+cycle 60 ⇒ target capped at 50 and reason `capped_by_shelf` in "Ver por qué"; an active `display` promo of 24 adds 24 only inside its window; the convenience overlay (`backroom_max_qty 0`) caps at the shelf. Source labels (`user|file|preset|default`) shown per parameter, including `store_policy` itself.

**Golden (RD22 case (a)):** identical for every existing fixture (`store_policy` resolves to `b37`; the switch is off unless the `retail` preset is declared; none of F1–F4, R1, F5 declares it: assert); new fixture **F-retail** has the switch on.

- [ ] **1. Failing tests:** `test_floor_raises_target_to_display_min`, `test_cap_limits_target_and_says_why`, `test_promo_display_only_inside_window`, `test_convenience_backroom_zero`, `test_b37_rows_unchanged` (switch off ⇒ Task 37's numbers; switch on but a non-store row without `backroom_max_qty` ⇒ Task 37's numbers; Task 37's own tests stay green), `test_sS_store_row_floor_and_cap` (policy `sS`, `order_up_to_qty 30`, display_min 36 ⇒ 36; `order_up_to_qty 60` ⇒ capped 50), `test_rows_without_params_unchanged` (golden), `test_retail_preset_turns_store_policy_on_and_labels_it`, `test_param_change_makes_status_stale`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): store policy with presentation minimum, shelf cap and promo display in store order-up-to`.

## Task D2-12: Core — fresh daily ordering and review period from delivery days

**Lane:** SVC · **Effort:** M · **Covers:** RET-13, RET-04 (core effect) · **Depends on:** B 16, 42, 43; C22, C26, C27, C42, C45; D2-01, D2-02, D2-11

**Files:** Modify `backend/inventory/service.py` (store rows under `store_policy='store'`: review period from `review_period_days(delivery date, delivery weekdays, holidays)` — E16 `delivery_weekdays` converted once from the contract bitmask, Task 42 holidays —; items with `shelf_life_days ≤ 7` and a resolved review period of 1 day use `fresh_order_quantity` when `fresh_ordering='newsvendor'`), `backend/planning/resolver.py` (switch `fresh_ordering ∈ {'off','newsvendor'}`, default `'off'`), Task 48 preset data (`retail` ⇒ `store_policy`, `grocery_fresh` overlay ⇒ `newsvendor`), `translations.ts` is untouched (no new code: C42's keys are reused). Test `backend/tests/test_status_fresh_calendar.py`.

**Behaviour (RD9).** Daily ordering is `review_period_days = 1` (the E08 column; no separate `order_frequency` column). Fresh rows: `CR = margin/(margin + waste_cost)` with `margin = (price − cost)/price` and `waste_cost = cost/price` (salvage 0 unless set), defaults margin 0.30† from the `grocery_fresh` overlay (source `preset`); demand by covered day from `weekday_factors` of the store's own sales (flat with < 14 days) and the store series σ (C43); days covered = days to the next delivery capped by shelf life; the quantity is rounded **up** to pack by the existing rounding. Calendar: a store delivered Mon/Thu gets R = 3 or 4 by day; holidays shift deliveries. **Order days are not re-implemented**: C42 already adds `next_order_date`, `order_day_blocked` and `urgent_exception` from order weekdays, so this task feeds the store's order weekdays (E16 lanes) into C42's `ordering.finalize_*` and adds **no** `order_today` field and no `not_order_day` code; a row off its order day shows C42's fields.

**Golden (RD22 case (a)):** identical for every existing fixture (`store_policy` resolves to `b37` and `fresh_ordering` to `off` unless a preset turns them on; none of F1–F4, R1, F5 declares `retail`: assert); F-retail gains the cases with the switches on.

- [ ] **1. Failing tests:** `test_fresh_item_friday_order_is_thirtieth_percentile` (D2-01 fixture ⇒ 139.459680 ⇒ **140**), `test_shelf_life_caps_cover`, `test_mon_thu_review_periods_3_and_4`, `test_holiday_shifts_review_period`, `test_store_order_weekdays_reach_c42_next_order_date` (a Tuesday row shows C42's `next_order_date` and `order_day_blocked`), `test_fresh_ordering_off_equals_wave_c_numbers`, `test_rows_without_calendar_unchanged` (golden), `test_calendar_change_makes_status_stale`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): fresh newsvendor ordering and store review period from delivery days`.

## Task D2-13: Core — promo build and post-promo dip in store orders

**Lane:** SVC · **Effort:** M · **Covers:** RET-10 · **Depends on:** B 41, 43; C26, C27, C45; D2-02, D2-06, D2-12

**Files:** Modify `backend/inventory/service.py` (a store row's target stock before a planned promotion adds `promo_extra_cover` for the days until the next delivery after the start; the order must arrive by `arrival_deadline`; the dip days after the promotion lower the demand rate by the resolved `post_promo_dip_pct`/`post_promo_dip_days` (preset 15 %/7 d†, or learned when ≥ 3 past promos); a "leftover at end of promotion" projection is added to the explanation). Test `backend/tests/test_status_promo_build.py`.

**Behaviour.** Active only when the resolver switch `promo_build` is true (default `false`; the `retail` preset turns it on, `backend/planning/resolver.py` and Task 48 data, additive). Uses C26's promo features (uplift learned or planned). Without a planned promo, or with the switch off, nothing changes. Provenance: `promo_build: {uplift, start, arrive_by, extra_cover}`; reason code `promo_build` (es/en/pt keys added here, rule 22).

**Golden (RD22 case (a)):** identical (`promo_build` is off; no existing fixture has a planned promotion at a store: assert); F-retail gains it with the switch on.

- [ ] **1. Failing tests:** `test_order_arrives_at_least_one_review_before_start` (R 4 ⇒ arrive by 2027-02-25), `test_extra_cover_32_units_for_four_days`, `test_post_promo_dip_lowers_rate_for_seven_days`, `test_no_promo_no_change` (golden), `test_switch_off_with_planned_promo_equals_wave_c_numbers`, `test_leftover_projection_in_explanation` (stock 400 ⇒ 88.5).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): promotion build and post-promotion dip in store orders`.

## Task D2-14: Module `retail` — manifest, settings, ranging (E22), daily job

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-03, RET-05 (E22 routing) · **Depends on:** B 14, 45, 47; DI-00; DI-02a (`daily_jobs`); D2-10

**Files:** Create `backend/modules/retail/manifest.py` (`key="retail"`, `route="/tiendas"`, `order=50`, `contract_entities` for E22, `status_input_tables=("retail_assortment","retail_settings")`, `tenant_tables=TENANT_TABLES` from D2-10 (rule 21), `daily_jobs`), `api.py` (tag `retail`; `GET/PUT /retail/settings` admin; assortment CRUD analyst+; `POST /retail/assortment/upload`), `settings.py`, `apply_assortment.py`, `ranging.py`, `jobs.py`; Modify `backend/api/public_surface.py`, `backend/tests/test_module_manifests.py` (module list gains `retail`), `translations.ts` (`modules.retail.*`, es/en/pt), `lib/api.ts`; **delete** `test_loader_does_not_list_retail_yet` from `backend/tests/test_retail_ddl.py`. Test `backend/tests/test_module_retail_base.py`.

**Behaviour.** E22 rows are stored in `retail_assortment`; `presentation_min_qty` and `shelf_capacity_qty` are routed to E08 `display_min_qty` / `max_qty` through the Task 14 E08 writer with source `file`. `ranged=false` (or outside its validity) ⇒ `planning_status='not_stocked'` through the E08 writer (no store forecast, no DRP need); delisted ⇒ `do_not_reorder` and a **transfer-back suggestion** (stock to the parent location) listed by `GET /retail/assortment/delisted`. A listing from 2027-01-10 for stores 1–5: on that date the `daily_job` flips status to `plan` and the initial fill (display min) appears as the store's need. The job is idempotent and logs per tenant.

**Golden:** module OFF ⇒ identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing`, `test_toggle_off_on_keeps_data`, `test_e22_routes_display_min_and_shelf_to_e08_with_source_file`, `test_not_ranged_item_has_no_signal_at_store`, `test_listing_effective_date_flips_status_via_daily_job` (time frozen with `planning/clock.py`; 2027-01-10 ⇒ `plan` and initial fill = display min), `test_delisted_item_gets_transfer_back_suggestion`, `test_settings_admin_only`, `test_assortment_write_permission_pair`, `test_virgin_database_bootstraps_with_retail_migrations`, `test_tenant_erasure_removes_retail_rows_and_export_contains_them` (module on and off).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_retail_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py tests/test_tenant_data.py tests/test_tenant_cascade_fk.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(retail): module manifest, settings and store ranging`.

## Task D2-15: DRP trace, DSD check, store needs

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-07 (module side), RET-06 · **Depends on:** B 16, 41, 46; C20; D2-03, D2-14, DI-01

**Files:** Create `backend/modules/retail/drp.py`; Modify `api.py` (`GET /retail/cedis/requirements?weeks=`, `GET /retail/cedis/po-lines/{id}/trace`, `GET /retail/dsd/check`). Test `backend/tests/test_retail_drp.py`.

**Behaviour.** Reads the `children` DemandLines (DI-01, with their pegs) and the CEDIS recommendation: weekly CEDIS requirement with the contributing stores; a CEDIS PO line traces to store needs (store, delivery date, quantity); the DSD check lists items×stores supplied `buy` at the store (supplier ship-to the store) and asserts the CEDIS has no requirement for them (warnings otherwise). Nothing is written.

- [ ] **1. Failing tests:** `test_ten_stores_needs_aggregate_to_cedis_week` (10 stores × 5 at period 4, lane 1 ⇒ CEDIS 50 at period 3), `test_po_line_traces_to_store_needs` (the D2-03 fixture: period-2 order ⇒ `S2 20 + S3 10`), `test_dsd_item_has_no_cedis_requirement`, `test_dsd_check_warns_when_cedis_requires_a_dsd_item`, `test_routes_read_only_for_viewer`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): CEDIS requirement trace and DSD check`.

## Task D2-16: Push allocation, new-store source, lateral rebalancing

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-08, RET-23, RET-24 · **Depends on:** B 16, 41; C20, C26, C27; D2-02, D2-04, D2-08, D2-14, DI-02a

**Files:** Create `backend/modules/retail/allocation.py`, `new_store.py`, `rebalance.py`; Modify `manifest.py` (`demand_sources=(NewStoreDemand(),)`), `api.py` (`POST /retail/allocations/preview|apply`, `POST /retail/launches`, `GET /retail/rebalance`, `GET/PUT /retail/stores/{loc}/params`). Test `backend/tests/test_retail_allocation_service.py`.

**Behaviour.** *Allocation:* CEDIS available (Task 44 buckets) vs store claims (need and presentation gap from status); preview shows the D2-04 split; **apply** creates one transfer proposal per store through the core transfer writer (explicit, audited). *Launch:* a quantity split by store share or by the stores listed in `retail_assortment`; initial fill after ranging. *New store:* `retail_store_params` (reference stores, `scale_factor`, `open_date`); the `NewStoreDemand` source emits the blended forecast for item×store pairs with < 8 weeks of own history and drops the statistical forecast of those pairs through the per-item×location `covers(sku, location, flow)` filter of the counted-once hook (flow `forecast`, DI-02a; this task edits no core file); initial fill = display min + 2 weeks. *Rebalancing:* donors with excess vs receivers with shortage inside the horizon, lanes from `lane_for` (assumed lanes flagged `default`), proposals only when cost < margin at risk.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_cedis_100_stores_160_split_50_30_20` (and apply creates three transfer rows), `test_launch_split_101_gives_51_30_20`, `test_new_store_forecast_60_then_blend_70_at_week_4`, `test_new_store_initial_fill_144`, `test_statistical_forecast_dropped_for_new_store_pairs`, `test_rebalance_cost_below_margin_only`, `test_assumed_lane_is_labelled`, `test_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(retail): push allocation, launch fill, new-store forecast and rebalancing`.

## Task D2-17: Phantom-inventory detector and count tasks

**Lane:** RETAIL · **Effort:** S · **Covers:** RET-11 · **Depends on:** B 17; C26, C27; DI-02a; D2-05, D2-14

**Files:** Create `backend/modules/retail/phantom.py`; Modify `jobs.py` (daily), `api.py` (`GET /retail/phantom`, `POST /retail/phantom/{id}/count-task`, `POST /retail/phantom/{id}/dismiss`). Test `backend/tests/test_retail_phantom_service.py`.

**Behaviour.** Daily job per store: `rate_per_day` = mean sales per in-stock day over the last 28 days (stock history, Task 17), `days_since_sale` counted over in-stock days; candidates via `detect_phantoms` with the tenant thresholds (0.5, 3×) stored as `retail_phantom_candidates`. `count-task` creates a count task through the core `stock_count_service` (explicit, audited); a count that matches ⇒ `confirmed_ok` (suppressed 30 days). Presets: on for `retail`, off otherwise (module on is the switch).

- [ ] **1. Failing tests:** `test_candidate_probability_and_value` (rate 0.8, 5 days, stock 10, cost 20 ⇒ 0.981684 / 196.336872), `test_days_without_stock_do_not_count`, `test_count_task_created_through_core_writer`, `test_matching_count_suppresses_for_30_days`, `test_thresholds_from_settings`, `test_count_task_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(retail): phantom-inventory candidates and count tasks`.

## Task D2-18: Core — shrink reasons and learned shrink flow

**Lane:** OUT (no `service.py` edit; own worktree) · **Effort:** S · **Covers:** RET-12 · **Depends on:** B 40; C45

**Files:** Modify `backend/inventory/shrinkage_service.py` (reasons add `theft_unknown`, `markdown_waste`, `damaged_customer` next to breakage/expiry/self_consumption/gift — additive labels), the adjustment dialogs' reason lists in `Frontend/src/components/inventory/` and `translations.ts` (es/en/pt), `backend/planning/resolver.py` (switch `shrink_as_demand`, bool, default `false`; the `retail` preset turns it on, Task 48 data, additive); Create `backend/planning/sources/shrink.py` (core source, flow `shrink`). Test `backend/tests/test_shrink_flow.py`.

**Behaviour.** The source emits lines **only when `shrink_as_demand` resolves true**. Shrink rate per item×location = write-off units ÷ sales units over the last 180 days (needs ≥ 3 events, else none), added to demand as `rate × sales rate` with source `learned` and the reason split in "Ver por qué". Item×location pairs without events are untouched.

**Golden (RD22 case (a)):** identical (`shrink_as_demand` is off; the new reasons are labels, not numbers; F1–F4, R1, F5 have no shrink events: assert); F-retail gains a case with the switch on.

- [ ] **1. Failing tests:** `test_new_reasons_accepted` (API + labels in three languages), `test_learned_shrink_rate_3_33_percent` (sales 900, write-offs 30 ⇒ +3.333 % of the sales rate), `test_fewer_than_three_events_no_flow`, `test_switch_off_emits_no_flow_even_with_events` (equals Wave C numbers), `test_no_events_no_change` (golden), `test_shrink_flow_provenance_is_learned`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(planning): shrink reasons including theft/unknown and learned shrink demand`.

## Task D2-19: Season buy (OTB), PO checks and markdown service

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-16, RET-17 · **Depends on:** B 14; C26, C27; D2-07, D2-14, D3-03, DI-07

**Files:** Create `backend/modules/retail/otb.py`, `markdown.py`; Modify `api.py` (`GET /retail/otb?season=`, `POST /retail/po-check`, `GET /retail/markdown/suggestions`, `POST /retail/markdown/{id}/approve|reject`, `GET/PUT /retail/season-calendar`). Test `backend/tests/test_retail_otb_markdown.py`.

**Behaviour.** OTB per category×month = `planned sales + planned end stock + planned markdown − start stock` read from the core `otb_plan` (DI-07; the table has **no** `on_order` column) and every open PO line then consumes it by expected invoice month (D3-03 `consume`), so on-order is subtracted exactly once (example 1,000 + 600 + 50 − 700 = 950, a 300 PO line ⇒ remaining **650**); `po-check` returns warnings with amounts, **never blocks** (owner rule). Markdown suggestions use `markdown_step` with weeks-of-supply from status and `weeks_left` from `retail_season_calendar`; approval writes a core price-list row through the core writer (E24, Wave C *price lists (CORE-23)*; C26 reads it as a price feature) — explicit, audited (RD4).

- [ ] **1. Failing tests:** `test_otb_650`, `test_on_order_is_subtracted_once`, `test_po_consumes_otb_by_invoice_month_and_warns_over`, `test_po_check_never_blocks`, `test_markdown_first_step_to_90`, `test_markdown_blocked_at_min_margin`, `test_approval_writes_price_list_through_core`, `test_season_end_from_calendar`, `test_markdown_approve_permission_pair`.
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

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-25, RET-26, RET-09 (cage display only; the rounding is Wave C) · **Depends on:** B 30, 51, 52; C22; Wave C *RET-09 roll-cage rounding*; D2-09, D2-14

**Files:** Create `backend/modules/retail/kpis.py`, `store_orders.py`, `readiness.py`, `locale_es.py`; Modify `translations.ts` (`reason_required`, es/en/pt, rule 22), `api.py` (`GET /retail/kpis`, `GET /retail/stores/{loc}/orders`, `PUT /retail/stores/{loc}/orders/lines`, `POST /retail/stores/{loc}/orders/submit`, `GET /retail/stores/{loc}/delivery`, `GET /retail/readiness`). Test `backend/tests/test_retail_kpis_orders.py`.

**Behaviour.** KPIs per store and category via D2-09 and D1-09 common formulas (OSA, weeks of supply, sell-through, GMROI, waste, shrink, CEDIS→store fill). Store order review: the manager sees only their location (`warehouse_scope`), edits ± per line; a change above ±`edit_reason_pct` (50 %) needs a reason (`422 reason_required`); edits are stored in `retail_store_order_edits`; **submit** applies the approval rule (Task 52 template: order above 2× suggested ⇒ area manager) and, once approved, the lines become transfer proposals / DSD POs through the core writers. Roll cage: the rounding to cages is the Wave C task *store pack and roll-cage rounding (RET-09)*; this task only exposes `cages` and `fill` from it and asserts the fixture as a consumer test (120 u × 0.01 + 60 u × 0.02 = 2.4 m³ in 1.5 m³ cages ⇒ **2 cages, fill 0.80**; the formula, if that Wave C task is absent, is `cages = ceil(volume / cage_m3)`, `fill = volume / (cages × cage_m3)` and lives here — RD27). Readiness: store calendars set, presentation minimum rule, DSD items marked, reference stores for new stores (spec §8.3).

- [ ] **1. Failing tests:** `test_kpis_reproduce_fixture` (OSA 0.80, GMROI 2.0, waste 0.02), `test_manager_sees_only_own_store`, `test_edit_above_50_percent_requires_reason`, `test_edit_below_threshold_needs_no_reason`, `test_order_above_double_needs_area_manager`, `test_submit_creates_transfer_proposals_after_approval`, `test_cage_fill_two_cages_80_percent` (against the Wave C rounding function), `test_readiness_items_pending_until_configured`, `test_edit_and_submit_permission_pairs`.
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

**Files:** Create `Frontend/src/components/modules/retail/{CedisView,DrpTrace,AllocationPreview,LaunchDialog,PhantomList,RebalanceList,NewStoreForm}.tsx` (every table a `ResponsiveTable` with column `priority` and phone `card` roles; every modal a `Dialog`); Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/retail_cedis.mjs`, RESP, `TSC`.

**Behaviour.** Tabs inside `/tiendas`: CEDIS (weekly requirement with store drill-down), Reparto (allocation preview/apply, launch), Fantasma (candidates with probability and one-click count task), Rebalanceo, Tiendas nuevas. Allocation applies only after a `Dialog` confirmation.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(retail-ui): CEDIS requirements, allocation, phantom inventory and rebalancing`.

## Task D2-24: UI — assortment, OTB, markdown, fashion, pharmacy, KPIs

**Lane:** RETAIL · **Effort:** M · **Covers:** RET-03, RET-15, RET-16, RET-17, RET-18, RET-25 (screens) · **Depends on:** resp 7; D2-19, 20, 21, 22

**Files:** Create `Frontend/src/components/modules/retail/{AssortmentTable,OtbGrid,MarkdownList,SizeAlerts,PharmacyRtv,StoreKpis,SettingsForm}.tsx` (tables are `ResponsiveTable`, the KPI charts `ChartFrame` with "Ver tabla", modals `Dialog`); Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/retail_otb.mjs` (grid totals), RESP, `TSC`.

**Behaviour.** Assortment upload and editor (effective dates), OTB grid category × month (editable plan, consumed and remaining, warnings never block), markdown suggestions with approve/reject, broken-size alerts, RTV list, KPI dashboard with `ChartFrame` (OSA, GMROI, waste) and "Ver tabla", settings (admin) with "supuesto" labels.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(retail-ui): assortment, open-to-buy, markdown, fashion, pharmacy and KPI screens`.

---

# PART D3 — `distributor` (importer / wholesaler / branch network: DIS)

Spec WP-D3 (DIS-02, 03, 08, 13, 16, 17, 19, 22, 24, 27, 28) plus the DIS rows the work-package list leaves to Wave C or to nobody (DIS-01, 04, 07, 09, 10, 14, 15, 18, 23, 26), placed explicitly below. Tasks D3-01 … D3-09 are **Lane 0** in the new package `forecasting_core/procurement_math/` (RD1; no file inside `procurement/` or `policy/` is touched). Module key `distributor`, route `/distribuidor`, order 60.

## Task D3-01: LANE 0 — `procurement_math/landed_cost.py`

**Lane:** L0 · **Effort:** M · **Covers:** DIS-03 (maths), DIS-27 (FX at date) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `forecasting_core/procurement_math/landed_cost.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_landed_cost.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class LandedBreakdown:
    fob: float; freight: float; insurance: float; cif: float; duty: float; broker_fixed: float; other: float
    total: float; per_unit: float | None                    # None when quantity is None or 0
def freight_amount(mode: str, value: float, *, fob: float = 0.0, volume_m3: float = 0.0, weight_kg: float = 0.0,
                   containers: float = 0.0) -> float      # E23 freight_mode: pct (of FOB) | per_m3 | per_kg | per_container
def landed_cost(*, fob: float, freight: float, insurance_pct: float, duty_pct: float, broker_fixed: float,
                other_pct: float = 0.0, quantity: float | None = None) -> LandedBreakdown
@dataclass(frozen=True) class CostLine: key: str; fob: float; volume_m3: float = 0.0; weight_kg: float = 0.0; duty_pct: float = 0.0; quantity: float | None = None
def landed_cost_shipment(lines: Sequence[CostLine], *, freight: float, insurance_pct: float, broker_fixed: float,
                         freight_basis: str = "volume", broker_basis: str = "value", other_pct: float = 0.0) -> dict[str, LandedBreakdown]
def rate_on(rates: Mapping[date, float], on: date) -> float        # last rate dated <= on; ValueError when none
def convert_at_date(amount: float, rates: Mapping[date, float], on: date) -> float
def fx_variance_per_unit(landed_unit_foreign: float, contract_rate: float, actual_rate: float) -> float
```
**Behaviour (RD8).** `insurance = r·(fob + freight)/(1 − r)` with `r = insurance_pct/100` (so insurance is `r` of CIF); `cif = fob + freight + insurance`; `duty = duty_pct/100 × cif`; `other = other_pct/100 × fob` (basis FOB; the E23 `other_pct`), `total = fob + freight + insurance + duty + broker_fixed + other`. Names follow the E23 columns (`freight_mode`, `freight_value`, `insurance_pct`, `duty_pct`, `broker_fixed`, `other_pct`, RD25); `broker` is not used. `freight_amount`: `pct` ⇒ `value/100 × fob`, `per_m3` ⇒ `value × volume_m3`, `per_kg` ⇒ `value × weight_kg`, `per_container` ⇒ `value × containers`. `landed_cost_shipment` allocates freight by `freight_basis ∈ {volume, weight, value}` and broker by `broker_basis` (default value = FOB share), each line then using its own duty %; allocations sum exactly to the shipment totals (largest-remainder on cents). `rate_on` never reaches forward in time. Percentages are given as numbers (0.3 = 0.3 %), never fractions.

- [ ] **1. Failing tests:** `test_single_line_total`: fob 10,000, freight 1,800, insurance 0.3 %, duty 15 %, `broker_fixed` 250 ⇒ insurance **35.506520** (full precision `0.003×11800/0.997`), CIF **11,835.506520**, duty **1,775.325978**, total **13,860.832498**, per unit (qty 1,000) **13.860832** (asserted with full precision or `abs=5e-5`; the four-decimal figures 35.5065 / 13,860.8325 are display values). `test_per_unit_none_without_quantity` (quantity None or 0 ⇒ `per_unit is None`, never a division error). `test_freight_modes` (pct 3 of fob 10,000 ⇒ 300; per_m3 36 × 50 ⇒ 1,800; per_kg 0.5 × 400 ⇒ 200; per_container 2,500 × 2 ⇒ 5,000). `test_other_pct_is_on_fob` (other_pct 1 ⇒ 100 on fob 10,000). `test_two_lines_allocation`: A (fob 6,000, 20 m3, duty 10 %), B (fob 4,000, 30 m3, duty 20 %), freight 1,800 by volume (A 720, B 1,080), broker 250 by value (A 150, B 100), insurance 0.3 % ⇒ A total **7,564.24266**, B total **6,214.34304** (`abs=5e-5`); the sum equals the independent totals of the two lines. `test_allocation_sums_exactly` (three lines, odd amounts, no cent lost). `test_rate_on_uses_last_rate_not_after` (rates 03-01 → 17.0, 03-10 → 17.5; on 03-09 ⇒ 17.0; on 02-28 ⇒ ValueError). `test_convert_at_date`: 13.860832 USD at 17.2 ⇒ **238.406** MXN per unit (`abs=5e-4`). `test_fx_variance`: contract 17.2, actual 17.9 ⇒ **9.702582** MXN per unit on 13.860832 USD. `test_zero_insurance_and_duty`. `test_insurance_rate_at_or_above_100_raises`.
- [ ] **2. Run** `ET tests/test_landed_cost.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): landed cost with insurance on CIF, shared-cost allocation and FX at date`.

## Task D3-02: LANE 0 — `procurement_math/shipments.py` import milestones

**Lane:** L0 · **Effort:** S · **Covers:** DIS-02 (maths; container maths is Wave C04, RD17) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/shipments.py` (the package `__init__.py` exists); Test `ForecastingCore/tests/test_shipments.py`.

**Interfaces (produces):**
```python
MILESTONES = ("production_done", "etd", "eta_port", "customs", "eta_warehouse")      # the E28 contract codes (RD25)
def project_milestones(actual: Mapping[str, date], planned_days: Mapping[str, int]) -> dict[str, date]   # planned_days[m] = days from previous milestone
def slip_days(planned: Mapping[str, date], projected: Mapping[str, date]) -> dict[str, int]
def order_by_date(required_on_site: date, planned_days: Mapping[str, int], *, production_days: int) -> date
def port_storage_days(arrived: date, cleared: date, free_days: int) -> int
```
**Behaviour.** Container building, fill and top-up are **not** written here: they are Wave C04 `business/container_plan.py` (`choose_containers`, `fill`, `top_up`, `consolidate`) and C23 (RD17). `project_milestones`: starting at the latest actual milestone, each later milestone = previous + `planned_days`; milestones before it keep their actuals. `order_by_date = required_on_site − Σ planned_days after production_done − production_days`. `port_storage_days = max(0, (cleared − arrived).days − free_days)`.

- [ ] **1. Failing tests:** `test_projection_after_departure_slip`: planned days `{etd 5, eta_port 30, customs 7, eta_warehouse 3}`; actual `production_done 2027-03-01, etd 2027-03-09` ⇒ projected `eta_port` **2027-04-08**, `customs` **2027-04-15**, `eta_warehouse` **2027-04-18**; `slip_days` of `eta_port` vs plan (`etd` planned 03-06) = **3**. `test_order_by_date`: need on site 2027-05-31, planned days after production 5 + 30 + 7 + 3 = 45, production 20 ⇒ order-by = 05-31 − (5 + 30 + 7 + 3) − 20 = 05-31 − 65 days = **2027-03-27**. `test_port_storage_days` (arrived 04-08, cleared 04-18, free 5 ⇒ 5).
- [ ] **2. Run** `ET tests/test_shipments.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): milestone projection, order-by date and port storage`.

## Task D3-03: LANE 0 — `procurement_math/otb.py` open-to-buy and supplier credit

**Lane:** L0 · **Effort:** S · **Covers:** DIS-17, RET-16 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/otb.py`; Test `ForecastingCore/tests/test_otb_credit.py`.

**Interfaces (produces):**
```python
def open_to_buy(*, planned_sales: float, planned_end_stock: float, planned_markdown: float,
                start_stock: float, on_order: float = 0.0) -> float               # may be negative; pass on_order only when po_lines are NOT passed to consume
def invoice_month(receipt: date, invoice_lag_days: int) -> str                    # "YYYY-MM"
@dataclass(frozen=True) class OtbStatus: planned: float; consumed: float; remaining: float; over_by: float
def consume(planned_otb: Mapping[tuple[str, str], float], po_lines: Sequence[tuple[str, date, float, int]]) -> dict[tuple[str, str], OtbStatus]
    # po_lines: (category, receipt_date, value, invoice_lag_days); key = (category, "YYYY-MM")
@dataclass(frozen=True) class CreditCheck: headroom: float; over_by: float; warn: bool
def supplier_credit_check(limit: float, open_payables: float, open_po_value: float, new_po_value: float) -> CreditCheck
```
**Behaviour.** `OTB = planned_sales + planned_end_stock + planned_markdown − start_stock − on_order`. **On-order is subtracted once:** the stored plan (DI-07 `otb_plan`, no `on_order` column) is computed with `on_order = 0` and `consume` subtracts **every** open PO line; a caller that passes `on_order` to `open_to_buy` must not pass those same lines to `consume`. A PO line consumes the OTB of the expected **invoice** month `receipt + invoice_lag_days`. `headroom = limit − open_payables − open_po_value`; `over_by = max(0, new − headroom)`; `warn = over_by > 0` (never a block). `limit <= 0` means no limit (`warn=False`, `headroom=inf`).

- [ ] **1. Failing tests:** `test_otb_650`: 1,000 + 600 + 50 − 700 − 300 = **650**; negative result returned as is. `test_on_order_lines_not_consumed_twice`: `open_to_buy(…, on_order=0)` = 950; `consume` with a 300 PO line ⇒ remaining **650**, over_by 0 (and the same 300 passed as `on_order` AND as a line is the documented misuse, asserted to give 350). `test_invoice_month_crosses_month_end` (receipt 2027-03-25, lag 30 ⇒ "2027-04"). `test_consume_and_over`: planned `{("TOPS","2027-04"): 650}`; lines 400 (receipt 03-25, lag 30 ⇒ April) and 300 (04-10, lag 15 ⇒ April) ⇒ consumed 700, remaining −50, over_by **50**. `test_category_without_plan_is_all_over` (planned absent ⇒ planned 0). `test_credit_headroom`: limit 100,000, payables 60,000, open POs 30,000 ⇒ headroom **10,000**; new PO 15,000 ⇒ over_by **5,000**, warn true; new 8,000 ⇒ warn false. `test_zero_limit_means_unlimited`.
- [ ] **2. Run** `ET tests/test_otb_credit.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): open-to-buy by category and month, supplier credit headroom`.

## Task D3-04: LANE 0 — `procurement_math/supplier_scoring.py` split compliance and pack rounding

**Lane:** L0 · **Effort:** S · **Covers:** DIS-07, DIS-01 (split compliance report) (maths) · **Depends on:** nothing · **Existing files touched:** none

Supplier selection by cost/lead time/reliability is Wave C02 (`policy/sourcing.py`: `effective_unit_cost`, `plan_sources`, `split_by_share`) fed by C21; supplier OTIF and σ_L are Wave B6 / C12 / C34. This task adds only what none of them has (RD17).

**Files:** Create `procurement_math/supplier_scoring.py` (`split_compliance`, `round_allocation_to_packs`; no tier engine: tiers and fair share are the core `backend/inventory/allocation_core.py`, RD17); Test `ForecastingCore/tests/test_supplier_scoring.py`.

**Interfaces (produces):**
```python
def split_compliance(actual_value: Mapping[str, float], target_pct: Mapping[str, float], *, tolerance_pp: float = 10.0
                     ) -> dict[str, tuple[float, float, bool]]            # supplier → (actual %, deviation pp, flagged)
def round_allocation_to_packs(alloc: Mapping[str, float], needs: Mapping[str, float], *, multiple: int = 1) -> dict[str, float]
```
**Behaviour.** `split_compliance`: actual % = supplier value / total value × 100; deviation = actual − target; flagged when `abs(deviation) > tolerance_pp`; a supplier with a target and no purchases shows 0 %. `round_allocation_to_packs`: takes the fractional or unit allocation the core allocation engine returned (D3-16 calls `allocation_core` for the tier and fair-share logic; this module does not re-implement it) and converts it to whole packs: floor to `multiple`, then hand the remaining packs by largest remainder (ties: larger need, then customer code); never above `ceil(need/multiple) × multiple` and never in total above the allocated sum (same rule as D2-04).

- [ ] **1. Failing tests:** `test_split_compliance`: target `{A 70, B 30}`, actual values `{A 82,000, B 18,000}` ⇒ A 82 % (+12 pp, flagged), B 18 % (−12 pp, flagged); tolerance 15 ⇒ none flagged; B absent ⇒ 0 % flagged. `test_round_to_packs`: alloc `{X 40, Y 30, Z 30}`, needs `{X 40, Y 50, Z 50}`, multiple 6 ⇒ X 36, Y 30, Z 30 (sum 96 ≤ 100; the 4 left over are not forced into packs). `test_never_above_need_rounded_up` (alloc 500 spread over needs 40/50/50 with packs of 6 ⇒ at most 42/54/54). `test_odd_pack_goes_to_larger_need`. `test_tier_logic_is_not_duplicated` (the module has no `allocate_by_tier`).
- [ ] **2. Run** `ET tests/test_supplier_scoring.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): split compliance and pack rounding of allocations`.

## Task D3-05: LANE 0 — `procurement_math/ageing.py` ageing, excess, disposition, supersession, returns

**Lane:** L0 · **Effort:** S · **Covers:** DIS-16, DIS-26 (maths; supersession is Wave C13, RD17) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/ageing.py`; Test `ForecastingCore/tests/test_ageing.py`.

**Interfaces (produces):**
```python
DISTRIBUTOR_EDGES = (90, 180, 365)       # spec DIS-16: 0–90 / 91–180 / 181–365 / >365
RETAIL_EDGES = (30, 60, 90)              # spec preset §6.1
def age_buckets(lots: Sequence[tuple[float, int]], *, edges: Sequence[int] = DISTRIBUTOR_EDGES, unit_cost: float = 0.0) -> list[tuple[str, float, float]]   # label, units, value; lots = (qty, age_days); len(edges)+1 buckets
def excess_units(on_hand: float, daily_demand: float, horizon_days: float, safety: float = 0.0) -> float
@dataclass(frozen=True) class Disposition: action: str; qty: float; recovery: float          # transfer | rtv | liquidate
def disposition(excess: float, unit_cost: float, *, shortage_elsewhere: float = 0.0, transfer_cost_per_unit: float = 0.0,
                rtv_allowed: bool = False, rtv_days_left: int = 0, rtv_credit_pct: float = 0.0, restocking_fee_pct: float = 0.0,
                liquidation_pct: float = 0.3) -> list[Disposition]
def rma_class(*, resaleable: bool, in_warranty: bool, repairable: bool, vendor_returnable: bool) -> str
```
**Behaviour.** Bucket edges are a parameter (default the distributor edges 90/180/365 of spec DIS-16; the retail edges 30/60/90 are a constant), `len(edges)+1` buckets, the last open-ended; the settings screens may override them (RD16). `disposition` fills in this order: (1) transfer `min(excess, shortage_elsewhere)` when `transfer_cost_per_unit < unit_cost`; recovery `unit_cost − transfer cost`; (2) RTV for the rest if `rtv_allowed and rtv_days_left > 0`, recovery per unit `unit_cost × (rtv_credit_pct − restocking_fee_pct)/100`, taken only when that exceeds liquidation recovery `unit_cost × liquidation_pct`; (3) liquidate the remainder at `unit_cost × liquidation_pct`. `rma_class`: resaleable ⇒ `restock`; else in warranty and vendor_returnable ⇒ `return_to_vendor`; else repairable ⇒ `repair`; else `scrap`.

- [ ] **1. Failing tests:** `test_age_buckets`: lots `[(100, 10), (50, 45), (30, 95), (20, 200)]`, cost 4: default edges (90, 180, 365) ⇒ units **150/30/20/0**, values 600/120/80/0; `edges=RETAIL_EDGES` (30, 60, 90) ⇒ units 100/50/0/50, values 400/200/0/200. `test_excess_units`: on hand 1,000, demand 2/day, horizon 180, safety 40 ⇒ **600**. `test_transfer_then_rtv_then_liquidate`: excess 600, cost 10, shortage elsewhere 150 at 1.0/unit, RTV allowed 20 days left credit 90 %, fee 10 % ⇒ transfer **150** (recovery 9.0 each), RTV **450** (recovery 8.0 each > liquidation 3.0), no liquidation. `test_rtv_skipped_when_window_closed` ⇒ liquidate 450. `test_rtv_skipped_when_net_below_liquidation` (credit 25 %, fee 0 ⇒ 2.5 < 3.0 ⇒ liquidate). `test_rma_classes` for the four paths.
- [ ] **2. Run** `ET tests/test_ageing.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): stock ageing, disposition and RMA classes`.

## Task D3-06: LANE 0 — `procurement_math/deals.py` supplier deals, price breaks, rebates, sell-in detection

**Lane:** L0 · **Effort:** S · **Covers:** DIS-22, DIS-09 (maths) · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `procurement_math/deals.py`; Test `ForecastingCore/tests/test_deals.py`.

**Interfaces (produces):**
```python
def eoq(annual_demand: float, order_cost: float, unit_cost: float, holding_rate: float) -> float
def special_order_qty(*, annual_demand: float, order_cost: float, regular_cost: float, discount_per_unit: float,
                      holding_rate: float, max_qty: float | None = None, shelf_life_days: float | None = None,
                      storage_qty: float | None = None) -> tuple[float, float, str]     # (qty, uncapped_qty, binding cap or "none")
def price_break_order(annual_demand: float, order_cost: float, holding_rate: float,
                      breaks: Sequence[tuple[float, float]]) -> tuple[float, float, float]   # (qty, unit price, total relevant cost)
def rebate_status(ytd_purchases: float, tiers: Sequence[tuple[float, float]]) -> tuple[float, float | None, float | None]  # current pct, next threshold, gap
def detect_sellin_spikes(orders: Sequence[float], *, window: int = 8, factor: float = 2.0,
                         trough_periods: int = 2, trough_factor: float = 0.5) -> list[tuple[int, float]]  # (index, excess over baseline)
```
**Behaviour.** `eoq = sqrt(2·A·D/(h·c))`. Special order (Silver–Pyke): `c' = c − d` (`d = discount_per_unit`, a currency amount per unit, not a fraction), `Q = d·D/(h·c') + (c/c')·EOQ(D, A, c, h)`, then capped by `max_qty`, `floor(shelf_life_days × D/365)` and `storage_qty` (smallest cap wins and is named). `price_break_order`: all-units discounts; for each break `q = max(EOQ(price), min_qty)`; total relevant cost `D·p + A·D/q + h·p·q/2`; the cheapest wins. `rebate_status`: current pct is the highest tier whose threshold ≤ ytd; the gap is the next threshold minus ytd. `detect_sellin_spikes`: baseline = median of the previous `window` orders (at least 4 needed); a spike is `order > factor × baseline` **followed by at least `trough_periods` periods below `trough_factor × baseline`** (spec DIS-09: a peak followed by ≥ 2 periods under 50 % of baseline; the last `trough_periods` points cannot be confirmed yet and are not flagged); excess `= order − baseline`; the trough indices are returned to the caller through `sellin_troughs(orders, index, …)` for D3-13's view.

- [ ] **1. Failing tests:** `test_eoq_195_96` (D 1,200, A 40, c 10, h 0.25 ⇒ **195.959179**). `test_special_order_458_9`: regular 10, `discount_per_unit` 0.50 ⇒ `0.5·1200/(0.25·9.5) + 10/9.5·195.959179 = 252.631579 + 206.272820 = 458.904399` (uncapped), no caps ⇒ binding "none". `test_shelf_life_caps_deal`: shelf life 90 days ⇒ `floor(90 × 1200/365) = 295` ⇒ qty **295**, binding "shelf_life", uncapped 458.904399. `test_max_qty_and_storage_caps` (max 300 and storage 250 ⇒ 250, "storage"). `test_price_breaks`: breaks `[(0,10.0),(500,9.5),(1000,9.0)]`, D 1,200, A 40, h 0.25 ⇒ qty **1,000**, price **9.0**, cost **11,973.00** (the others cost 12,489.897949 and 12,089.75). `test_rebate_gap`: tiers `[(0,0),(50000,2),(100000,3.5)]`, ytd 92,000 ⇒ pct 2, next 100,000, gap **8,000**; ytd 120,000 ⇒ pct 3.5, none. `test_sellin_spike`: orders `[100]*8 + [300, 20, 40, 100]` ⇒ one spike at index 8 with excess **200**; fewer than 4 history points ⇒ none. `test_peak_without_trough_is_not_a_spike`: `[100]*8 + [300, 100, 100]` ⇒ none (a real step-up, not a pull-forward). `test_regular_cost_price_break_value`: the third break costs **12,489.897949** for the 0-break (asserted at full precision). RD17 note: `inv/price_break_service` exists in core; this task adds the all-units EOQ comparison and `special_order_qty`, which that service lacks, and D3-13 calls both.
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
def carry_over(*, on_hand: float, inbound: float, remaining_season_demand: float) -> float   # units left after the season, never < 0
# consignment.py
def consignment_levels(*, daily_usage: float, lead_days: float, visit_days: float, safety: float) -> tuple[int, int]   # (min, max)
def consignment_replenish(site_stock: float, min_level: int, max_level: int, *, multiple: int = 1) -> float
def expiring_at_site(lots: Sequence[tuple[str, float, date]], on: date, within_days: int) -> list[tuple[str, float, int]]
# regulatory.py
def gtin_valid(code: str) -> bool                                             # GS1 mod-10, lengths 8/12/13/14
def registration_valid(valid_to: date | None, on: date, *, grace_days: int = 0) -> bool
def registration_covers(valid_to: date | None, coverage_end: date, *, grace_days: int = 0) -> bool   # registration still valid on the last day the stock must cover
# handling.py
def cold_capacity_check(required_pallets: Mapping[str, float], capacity_pallets: Mapping[str, float]) -> dict[str, float]  # overflow per class (> 0 only)
```
**Behaviour.** `preseason_order_by = season_start − (lead + review + buffer)`; `last_order_date = season_end − (lead + min_selling_days)`; `preseason_qty = season_demand × share`; `weekly_in_season = season_demand × (1 − share) / weeks` with `weeks = (last_order_date + lead − season_start).days / 7` (fractional, never rounded; never below 0). `carry_over = max(0, on_hand + inbound − remaining_season_demand)` (the projection D3-16 shows next to the pre-season target). `registration_covers`: `valid_to is None` ⇒ False; True when `coverage_end ≤ valid_to + grace` (D3-17's "expires before the coverage end" warning). `consignment_levels`: `min = ceil(usage × lead + safety)`, `max = ceil(min + usage × visit)`; replenish `max − stock` rounded **up** to `multiple` when `stock ≤ min`, else 0. `gtin_valid`: weighted mod-10 check digit. `registration_valid`: `valid_to is None` is invalid (unknown never counts as valid); valid while `on ≤ valid_to + grace`.

- [ ] **1. Failing tests:** `test_preseason_order_by`: start 2027-09-15, lead 45, review 7, buffer 7 ⇒ **2027-07-18**. `test_last_order_date`: end 2027-12-15, lead 45, min selling 14 ⇒ **2027-10-17**. `test_season_quantities` (demand 12,000, share 0.4 ⇒ pre 4,800; in-season 7,200 over the 11 weeks from 2027-09-15 to 2027-12-01 (last order date + lead) ⇒ weekly **654.545455**; `(2027-12-01 − 2027-09-15).days / 7 = 77/7 = 11.0` exactly, and a 78-day span gives 11.142857 weeks, not 12). `test_carry_over`: on hand 800, inbound 3,000, remaining demand 3,500 ⇒ **300**; demand above supply ⇒ 0. `test_registration_covers`: valid_to 2027-05-31, coverage end 2027-06-15 ⇒ False; coverage end 05-31 ⇒ True; `None` ⇒ False. `test_consignment_levels`: usage 2/day, lead 10, visit 21, safety 40 ⇒ **min 60, max 102**. `test_consignment_replenish`: stock 55 ⇒ ship 47 (multiple 1); multiple 6 ⇒ 48; stock 70 ⇒ 0. `test_expiring_at_site` (lot expiring in 20 days within 30 ⇒ listed with 20). `test_gtin`: `4006381333931` valid, `4006381333932` invalid, `7790001000019` valid, non-digits invalid. `test_registration`: `None` ⇒ False; valid_to 2027-05-31 on 06-01 ⇒ False, grace 3 ⇒ True. `test_cold_overflow`: chilled need 46 vs capacity 40 ⇒ `{chilled: 6}`; ambient 150/200 ⇒ not listed.
- [ ] **2. Run** `ET tests/test_distribution_rules.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): season plan, consignment levels, regulatory checks and cold-chain capacity`.

## Task D3-08: LANE 0 — `procurement_math/fx_exposure.py` and `kpis/distribution.py`

**Lane:** L0 · **Effort:** S · **Covers:** DIS-27, DIS-28 (formulas) · **Depends on:** D1-09 (imports `kpis.common`) · **Existing files touched:** none

**Files:** Create `procurement_math/fx_exposure.py`, `kpis/distribution.py` (`kpis/__init__.py` exists); Test `ForecastingCore/tests/test_fx_kpis_distribution.py`.

**Interfaces (produces):**
```python
@dataclass(frozen=True) class OpenPo: currency: str; amount: float; due: date
@dataclass(frozen=True) class FxExposure: currency: str; foreign: float; local: float; by_month: Mapping[str, float]    # "YYYY-MM" → local
def fx_exposure(pos: Sequence[OpenPo], rates: Mapping[str, float]) -> dict[str, FxExposure]   # keyed by currency
def fx_sensitivity(exposure_local: float, shock_pct: float) -> float
def budget_variance(amount_foreign: float, budget_rate: float, current_rate: float) -> float      # amount × (current − budget); positive = overrun
def landed_cost_variance(actual: float, planned: float) -> float | None                           # actual/planned − 1; None when planned is 0 (spec §7.3)
# distribution.py
def days_of_supply(on_hand: float, avg_daily_demand: float) -> float | None
def perfect_order_rate(orders: int, on_time_in_full_damage_free_doc_ok: int) -> float | None
def customer_fill(shipped_by_customer: Mapping[str, float], ordered_by_customer: Mapping[str, float]) -> dict[str, float | None]
def distributor_kpis(*, cogs: float, avg_inventory: float, dead_value: float, inventory_value: float, shipped: float, ordered: float,
                     lines_otif: int, lines: int, sales: float, gross_margin: float) -> dict[str, float | None]
```
- [ ] **1. Failing tests:** `test_fx_exposure`: USD 120,000 due 2027-03-20 and 80,000 due 2027-04-10; EUR 50,000 due 2027-03-05; rates USD 17.2, EUR 18.9 ⇒ `result["USD"].foreign == 200,000`, `.local` **3,440,000**, `.by_month == {"2027-03": 2,064,000, "2027-04": 1,376,000}`; `result["EUR"].local` **945,000**; `fx_sensitivity(3,440,000, 5) = 172,000`; `budget_variance(200,000, 17.0, 17.2) = 40,000` (positive = overrun; current 16.8 ⇒ −40,000); `landed_cost_variance(110, 100) = 0.10`, `landed_cost_variance(5, 0) is None`. `test_days_of_supply` (300 / 6 = 50). `test_perfect_order_rate` (170 of 200 = 0.85). `test_customer_fill` (shipped 90 of 100 ⇒ 0.9; ordered 0 ⇒ None). `test_distributor_kpis`: cogs 600,000, avg inventory 150,000 ⇒ turns **4.0**; dead 15,000 of 300,000 ⇒ **0.05**; shipped 94 of 100 ⇒ 0.94; OTIF 150/200 ⇒ 0.75; gross margin 200,000 ⇒ GMROI **1.333333** (full precision).
- [ ] **2. Run** `ET tests/test_fx_kpis_distribution.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(procurement-math): FX exposure by currency and month, distributor KPIs`.

## Task D3-09: LANE 0 — `distributor` module tables (DDL only, no manifest)

**Lane:** L0 · **Effort:** S · **Covers:** table homes for DIS-02/03/04/08/13/17/19/22/24/26 · **Depends on:** nothing · **Existing files touched:** none

**Files:** Create `backend/modules/distributor/__init__.py` (docstring only), `backend/modules/distributor/migrations.py` (`MIGRATIONS`, and `TENANT_TABLES` children first, rule 21); Test `backend/tests/test_distributor_ddl.py` (task database, scratch schema, rule 20).

**Tables (`dist_`, tenant-scoped as D1-10):** `dist_settings` (PK tenant; `fx_shock_pct` 5, `fill_target` 0.9, `sellin_window` 8, `sellin_factor` 2.0, `split_tolerance_pp` 10, `warn_credit` true, source columns) · `dist_landed_profiles` (E23 mirror: PK `(tenant_id, profile_code)`; `supplier_code`, `origin`, `hs_code`, `freight_mode` in `pct|per_m3|per_kg|per_container`, `freight_value`, `insurance_pct`, `duty_pct`, `broker_fixed`, `other_pct`, `fx_source`, `currency`, `valid_from`) · `dist_import_shipments` (`shipment_ref`, `supplier_code`, `po_ref`, `container_type`, `containers`, `currency`, `incoterm`, `status`) · `dist_shipment_lines` · `dist_milestones` (E28: PK `(tenant_id, shipment_ref, milestone)`; `milestone` CHECK in `production_done|etd|eta_port|customs|eta_warehouse`, `planned`, `actual`) · `dist_landed_runs` (+ `dist_landed_lines`; stored breakdown and FX rate used) · `dist_customer_items` (E25: `exclusive`, `valid_from/to`, `customer_item_code`) · `dist_seasons` (E30) · `dist_deals` (module state only: the E07 supplier-terms contract fields stay in the core `item_suppliers`/terms tables; this table keeps `discount_per_unit`, window, `max_qty`, `status`, proposal result) · `dist_rebate_tiers` · `dist_consignment_sites` (`customer_site`, `item_code`, `min_level`, `max_level`, `source`) · `dist_consumption` (E32) · `dist_regulatory` (check results only: `item_code`, `check`, `status`, `detail`, `checked_on` — registration, GTIN and controlled-class data stay in the Wave C E01 columns) · `dist_rma` · `dist_disposition_proposals` · `dist_credit_flags` (`customer`, `status`, `reason`, `until`) · `dist_otb_consumption` (read model for D3-14). E29 `otb_plan` is **not** here: it is shared with retail and lives in DI-07.

- [ ] **1. Failing tests:** `test_every_table_is_prefixed_and_tenant_scoped`, `test_ddl_is_idempotent`, `test_no_core_table_altered`, `test_no_fk_to_a_core_table_except_tenants`, `test_tenant_tables_cover_every_created_table_children_first`, `test_milestone_pk_is_tenant_shipment_milestone`, `test_milestone_check_uses_e28_codes` (accepts `eta_port`, refuses `delivered`), `test_landed_profile_columns_mirror_e23`, `test_loader_does_not_list_distributor_yet` (`"distributor"` absent from `load_manifests()` keys; D3-10 deletes this test).
- [ ] **2. Run** `BT tests/test_distributor_ddl.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): module tables (migrations only, not yet registered)`.

## Task D3-10: Module `distributor` — manifest, settings, appliers E23/E25/E28/E30/E32

**Lane:** DIST · **Effort:** M · **Covers:** DIS-02, 03, 08, 19, 24 (data in) · **Depends on:** B 13, 45, 47; DI-00; D3-09 · **Creates** golden fixture **F-dist**

**Files:** Create `backend/modules/distributor/manifest.py` (`key="distributor"`, `route="/distribuidor"`, `order=60`, `contract_entities` E23, E25, E28, E30, E32, `status_input_tables` = `dist_landed_runs, dist_customer_items, dist_seasons, dist_deals, dist_consignment_sites, dist_regulatory`, `tenant_tables=TENANT_TABLES` from D3-09 (rule 21)), `api.py` (tag `distributor`; `GET/PUT /distributor/settings` admin), `settings.py`, `apply_landed_profiles.py`, `apply_customer_items.py`, `apply_milestones.py`, `apply_seasons.py`, `apply_consumption.py`; Modify `backend/api/public_surface.py`, `translations.ts` (`modules.distributor.*` and `contract.row.unknown_ref`, es/en/pt), `lib/api.ts`, `backend/tests/golden/fixtures.py` (F-dist, additive); **delete** `test_loader_does_not_list_distributor_yet` from `backend/tests/test_distributor_ddl.py`. (`test_module_manifests.py` asserts the module key `distributor` is present when the manifest exists and absent from a loader run with the manifest hidden; it never asserts a fixed number of modules.) Test `backend/tests/test_module_distributor_base.py`.

**Behaviour.** Defaults when no settings row: fill target 0.9, FX shock 5 %, split tolerance 10 pp, source `default`. E28 `document_upsert` keyed `(shipment_ref, milestone)` accepts `planned` and `actual` dates; unknown shipment ⇒ row rejected with `contract.row.unknown_ref`. E32 consumption feeds D3-18.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_module_listed_and_off_by_default`, `test_module_off_changes_nothing`, `test_toggle_off_on_keeps_data`, `test_entities_refused_when_off` (409 `module_not_enabled`), `test_e28_upsert_by_shipment_and_milestone`, `test_e28_unknown_shipment_rejected`, `test_e25_exclusive_flag_stored`, `test_settings_defaults_and_admin_only`, `test_virgin_database_bootstraps_with_distributor_migrations`, `test_tenant_erasure_removes_distributor_rows_and_export_contains_them` (module on and off), `test_e28_milestone_codes_are_the_contract_codes`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** `BT tests/test_module_distributor_base.py tests/test_module_manifests.py tests/test_core_never_imports_modules.py tests/test_tenant_data.py tests/test_tenant_cascade_fk.py` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(distributor): module manifest, settings and import/customer master data`.

## Task D3-11: Landed-cost service, `UnitCostSource`, FX at date

**Lane:** DIST · **Effort:** M · **Covers:** DIS-03 · **Depends on:** B 21, 64; DI-02b; D3-01, D3-10

**Files:** Create `backend/modules/distributor/landed.py`; Modify `manifest.py` (`unit_cost_sources=(LandedUnitCost(),)` — the field DI-02a adds, consumed by DI-02b), `api.py` (`GET /distributor/landed?po=&shipment=`, `POST /distributor/landed/recompute`, `GET /distributor/profiles`). Test `backend/tests/test_distributor_landed.py`.

**Behaviour.** For a PO line or shipment: profile by supplier/origin (E23), `landed_cost_shipment`, FX from the core FX service **at the PO date** (planned) and **at receipt date** (actual, Task 21/64), result stored in `dist_landed_runs` with the rate and its date. `LandedUnitCost` answers the core valuation hook with the per-unit local cost (RD7/RD14): scoring and PO valuation use it, stock valuation stays FOB×FX. A line with no profile returns `None` (the core then uses the FOB cost and says `source default`). The E23 profile (`freight_mode`, `freight_value`, `broker_fixed`, `other_pct`) is converted with `freight_amount` (D3-01).

**Golden (RD22 case (b)):** module OFF identical (no `UnitCostSource` registered ⇒ DI-02b returns today's value). With the module ON and a profile loaded, purchase valuation and supplier ranking change by design: the tenant loaded the profile (preset-style input, case (a)), the row says `source landed` in "Ver por qué", and F-dist covers it.

- [ ] **1. Failing tests:** `test_service_reproduces_13_860832_per_unit_and_238_406_mxn`, `test_two_line_shipment_totals_7564_24_and_6214_34`, `test_rate_taken_at_po_date_then_receipt_date`, `test_variance_9_702582_per_unit_when_rate_moves`, `test_unit_cost_source_used_for_po_valuation`, `test_no_profile_falls_back_to_fob_with_default_label`, `test_recompute_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): landed cost per PO line and shipment with FX at date`.

## Task D3-12: Import plan — shipments, containers, milestones, `SupplySource`

**Lane:** DIST · **Effort:** L · **Covers:** DIS-02, DIS-04 (module side) · **Depends on:** B 21, 22, 46; C20, C21, C23, C42a (consolidation); D3-02, D3-10, D3-11

**Files:** Create `backend/modules/distributor/imports.py`, `containers.py`, `sources.py` (`InTransitSupply`); Modify `manifest.py` (`supply_sources`), `api.py` (`GET/POST /distributor/shipments`, `PUT /distributor/shipments/{ref}/milestones/{m}`, `GET /distributor/shipments/{ref}/plan`, `POST /distributor/container-plan`, `GET /distributor/milestones/at-risk`). Test `backend/tests/test_distributor_imports.py`.

**Behaviour.** PO → shipment → container → BL → milestones. `InTransitSupply` replaces a PO's expected date by the **projected `eta_warehouse` date** (`project_milestones`, E28 codes) so the status uses the real arrival; a delay of > 7 days raises an at-risk entry with the days of cover at risk (stock + earlier receipts vs demand until the new date). `container-plan` calls Wave C04 `choose_containers`/`fill`/`consolidate`/`top_up` with the tenant container types (Wave C *container types store, same-origin consolidation* task) and `fill_target` (default 0.90, C18 parameter); no container maths is re-implemented. The consolidation suggestion comes from the Wave C *containers, same-origin consolidation, storage capacity* task (`top_up`), not from this module. The order-by date uses `order_by_date`. Receiving the container's PO closes the shipment through the core receiving path (no module writes to stock). When C19 gives the PO line an editable expected date, a milestone update proposes that date and the user confirms (RD4).

**Golden (RD22 case (b)):** module OFF identical. With the module ON, `InTransitSupply` replaces a PO's expected date only for POs that have a milestone row the tenant uploaded; others keep their date; the explanation names the milestone ("Ver por qué").

- [ ] **1. Failing tests:** `test_status_flips_to_pedir_ya_with_reason_shipment_delay` (stock 100, demand 10/day: arrival projected 05-01 instead of 04-08 turns the signal to `PEDIR_YA`, reason code `shipment_delay`, es/en/pt key added here, rule 22), `test_projected_arrival_replaces_po_expected_date` (2027-04-08 in the status explanation), `test_slip_of_3_days_listed_at_risk_only_above_threshold`, `test_container_plan_equals_c04_choose_containers_output` (same counts and fill for a 130 m3 / 18,000 kg load), `test_consolidation_suggestion_comes_from_the_wave_c_consolidation_task`, `test_order_by_2027_03_27`, `test_receiving_po_closes_shipment`, `test_source_dropped_when_module_off`, `test_write_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): shipments, container plans and milestone-driven arrival dates`.

## Task D3-13: Alternate-supplier cost feed, split compliance, supplier deals and rebates

**Lane:** DIST · **Effort:** M · **Covers:** DIS-01 (landed cost into selection), DIS-22, DIS-23 (view), DIS-09 · **Depends on:** B 14, 37; C21, C28, C34, C41; D3-04, D3-06, D3-11, DI-02a, DI-02b

**Files:** Create `backend/modules/distributor/sourcing.py`, `deals.py`; Modify `api.py` (`GET /distributor/sourcing?item=`, `GET /distributor/split-compliance`, `GET/POST /distributor/deals`, `GET /distributor/deals/{id}/advice`, `GET /distributor/rebates`, `GET /distributor/sellin-spikes`). Test `backend/tests/test_distributor_sourcing_deals.py`.

**Behaviour.** *Selection:* C21 builds the options of a SKU (primary and alternates with lead time, σ_L from C34 and reliability from B6 OTIF); the module only supplies the **landed unit cost** through `UnitCostSource` (D3-11); DI-02b wires it into the C21 alternate-source adapter so C02 `effective_unit_cost` ranks on landed, not FOB; the recommendation never replaces the core supplier choice silently ("Ver por qué"). *Split:* E06 `split_pct` vs actual purchase value of the last 90 days (`split_compliance`). *Deals:* an E07 deal inside its window ⇒ advice with `special_order_qty` capped by shelf life, storage (CORE-34) and OTB; rebates ⇒ gap to the next tier with the incremental rebate. *Sell-in:* `detect_sellin_spikes` (peak followed by ≥ 2 periods under 50 % of baseline, D3-06) over weekly customer orders (C28 customer history) for D-CPG; the view lists the **trough weeks** expected low. The all-units price-break comparison of D3-06 is shown next to the core `price_break_service` result (RD17), not instead of it. Supplier OTIF and σ_L are displayed from the core scorecard (B6, C34), not recomputed.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_landed_unit_cost_reaches_c02_ranking` (B cheaper FOB but dearer landed ranks second), `test_split_70_30_vs_82_18_flagged`, `test_deal_advice_458_capped_to_295_by_shelf_life`, `test_rebate_gap_8000_with_incremental_value`, `test_sellin_spike_week_listed_with_trough_weeks`, `test_peak_without_trough_not_listed`, `test_recommendation_does_not_change_the_core_supplier`, `test_deal_write_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): landed-cost feed to supplier ranking, split compliance, deals and rebates`.

## Task D3-14: OTB per category × month, supplier credit, PO check

**Lane:** DIST · **Effort:** M · **Covers:** DIS-17, DIS-18 (supplier side) · **Depends on:** B 14, 21; DI-00; D3-03, D3-10, DI-07

**Files:** Create `backend/modules/distributor/otb.py`, `credit.py`; Modify `api.py` (`GET /distributor/otb?month=`, `POST /distributor/po-check`, `GET /distributor/supplier-credit`). Test `backend/tests/test_distributor_otb_credit.py`.

**Behaviour.** OTB plan from the core `otb_plan` (DI-07; no `on_order` column), consumption by the **expected invoice month** of every open PO line (`receipt + invoice_lag_days`, where the lag comes from the supplier terms; the same payment lag is what D3-19 uses for FX exposure) so on-order is subtracted exactly once (D3-03); `po-check` returns warnings with amounts (OTB over, supplier credit over) and **never blocks** — the PO flow shows them on the review step. Supplier credit: E05 `credit_limit` vs open payables (ERP) and open PO value.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_otb_650_and_consumption_700_over_50`, `test_po_consumes_otb_of_invoice_month`, `test_credit_over_by_5000_warns`, `test_po_check_never_blocks`, `test_no_plan_means_no_warning_but_listed_as_missing_data`, `test_viewer_can_read_analyst_can_check`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): open-to-buy and supplier credit warnings on purchase orders`.

## Task D3-15: Ageing, return-to-vendor, transfer-before-liquidate, supersession, customer returns

**Lane:** DIST · **Effort:** M · **Covers:** DIS-16, DIS-26 (DIS-10 view) · **Depends on:** B 14; C28, C35; D3-05, D3-10

**Files:** Create `backend/modules/distributor/ageing.py`, `returns.py`; Modify `api.py` (`GET /distributor/ageing`, `GET /distributor/excess`, `POST /distributor/excess/{id}/propose`, `GET/POST /distributor/rma`). Test `backend/tests/test_distributor_ageing_returns.py`.

**Behaviour.** Ageing buckets from lots (core lot service; items without lots use last-receipt age) with the **spec edges 0–90 / 91–180 / 181–365 / > 365** (`DISTRIBUTOR_EDGES`, parameter in `dist_settings`); values use the module landed unit cost when `dist_landed_runs` has one, labelled `landed`, else FOB×FX labelled `fob` (RD14); excess = `excess_units` with the item's SS and horizon (180 d default, the resolver's); `disposition` proposals (`transfer` → core transfer proposal on **propose**, RD4; `rtv` → `suppliers.rtv_allowed / rtv_window_days / rtv_restocking_fee_pct` (E05); liquidate → a note to pricing, no cross-module call). Supersession and interchange are Wave C13/C35 (chains, history stitching, `pooled_availability`); this task only adds the **excess view** that counts the old part's stock as available for the new part at the C13 cumulative factor. RMA: customer returns and warranty returns classified by `rma_class`; resaleable ⇒ stock available through the core returns path (CORE-10/11), others ⇒ quarantine bucket.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_buckets_150_30_20_0_values_600_120_80_0`, `test_landed_value_label_when_run_exists`, `test_excess_600`, `test_transfer_150_rtv_450_split`, `test_rtv_not_offered_after_window`, `test_propose_creates_transfer_through_core_writer_only_on_click`, `test_old_part_stock_counts_for_new_part_at_c13_factor`, `test_resaleable_rma_back_to_available_others_quarantined`, `test_propose_and_rma_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): ageing, excess disposition, supersession view and customer returns`.

## Task D3-16: Seasons, customer items, exclusivity, customer credit, tier allocation

**Lane:** DIST · **Effort:** M · **Covers:** DIS-19, DIS-08, DIS-18, DIS-07 · **Depends on:** B 13; C28; Wave C *committed demand, credit and priority* (C29) and *allocation by priority tier and credit* (C29a); DI-02a, DI-02b; D3-04, D3-07, D3-10

**Files:** Create `backend/modules/distributor/seasons.py`, `customer_items.py`, `customer_credit.py`, `allocation_rules.py`; Modify `manifest.py` (`allocation_rule_sources=(ExclusiveItemRule(), TierPriorityRule(),)`, `target_floor_sources=(SeasonalPreStock(),)`), `api.py` (`GET /distributor/seasons/{code}/plan`, `GET/PUT /distributor/customer-items`, `GET /distributor/credit`, `PUT /distributor/credit/{customer}`, `POST /distributor/allocate/preview`), `translations.ts` (`reserved_exclusive`, `target_preseason`, es/en/pt, rule 22). Test `backend/tests/test_distributor_seasons_customers.py`.

**Behaviour.** *Seasons:* `season_plan` per item×region from E30 and the season forecast (Wave C seasonal profile) with the `carry_over` projection of D3-07; `SeasonalPreStock` is a **target-stock floor, not demand** (spec §5.3: season plans constrain, never add): through the `TargetFloorSource` hook (DI-02a/DI-02b) it raises the order-up-to level for the planned window only, "Ver por qué" shows "objetivo pre-temporada", and the in-season forecast is untouched, so nothing is double-counted. *Customer items:* E25 `exclusive=true` ⇒ `ExclusiveItemRule` makes the item's stock **unavailable** to other customers' committed lines (status shows `reserved_exclusive`) and its demand is read only from that customer. *Credit:* the credit flag is **consumed from Wave C C29** (`credit_factor` applied to committed units: hold ×0, over-limit ×0.5, so the status already shows factored units); this module only (a) edits the flags (`dist_credit_flags`, `PUT /distributor/credit/{customer}`) and (b) displays the totals **with and without** the at-risk lines as a display-only annotation — it never alters the factored units C29 produced. *Tier allocation:* under shortage the preview **calls the core allocation service** (`allocation_service.py` over `allocation_core.py`, tiers lowest first, fair share inside a tier) and then `round_allocation_to_packs` (D3-04) for pack sizes; **customers on credit hold are skipped** (spec DIS-18) in the preview, with the skipped list shown; applying creates reservations through the core (explicit).

**Golden (RD22 case (b)):** module OFF identical. Module ON: the floor moves a target only inside the season window the tenant entered (case (a)); exclusive items and credit flags move numbers only for customers the tenant flagged; F-dist covers all three.

- [ ] **1. Failing tests:** `test_preseason_order_by_2027_07_18_and_last_order_2027_10_17`, `test_preseason_target_is_a_floor_not_demand` (forecast demand rows unchanged; order-up-to raised inside the window only; outside the window unchanged), `test_carry_over_shown_next_to_the_target`, `test_exclusive_item_not_available_to_other_customers`, `test_credit_hold_units_are_the_c29_factored_units_and_totals_with_and_without_are_display_only`, `test_tier_preview_uses_core_allocation_service_x40_y30_z30`, `test_tier_scarce_30_goes_to_tier_one`, `test_tier_preview_skips_credit_hold_customers`, `test_pack_rounding_of_the_preview`, `test_seasonal_floor_enters_status_in_window_only`, `test_customer_item_write_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): season plans as target floors, exclusive customer items, credit flags and tier allocation preview`.

## Task D3-17: Pharma regulatory checks, recall action, cold-chain capacity, MRSL and catch-weight views

**Lane:** DIST · **Effort:** S · **Covers:** DIS-13, DIS-14, DIS-15 (view), DIS-12 (MRSL view) · **Depends on:** B 17; C36, C38; D3-07, D3-10, D3-14

**Files:** Create `backend/modules/distributor/regulatory.py`, `handling.py`; Modify `api.py` (`GET /distributor/regulatory/expiring`, `GET/PUT /distributor/regulatory/{item}`, `POST /distributor/recall/{lot}/apply`, `GET /distributor/cold-capacity`, `GET /distributor/mrsl-view`). Test `backend/tests/test_distributor_regulatory.py`.

**Behaviour.** GTIN validated on save (`gtin_valid`); registration validity (`registration_valid`): an item whose registration expired is flagged and, on the PO check (D3-14), warned; the PO check also warns when the registration **expires before the coverage end** of the quantity ordered (`registration_covers`, D3-07). **Recall:** the lookup (lot → exposure per location, in transit, at consignment sites) is Wave C38; this task adds the one-click **apply**, which calls C38 `set_lot_status('recalled')` through the core writer (RD4) so the lot leaves availability, and the consignment-site extension (stock of that lot at `customer_site` locations, D3-18). Cold chain: required pallets per temperature class vs `capacity_by_class` (`cold_capacity_check`). MRSL view per customer: C16 `allocatable_by_customer` over the core lots. Catch weight: the learned average and units-for-kg come from C14/C36; the module only lists catch-weight items whose average rests on the nominal weight.

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_invalid_gtin_rejected_on_save`, `test_expired_registration_flagged_and_warned_on_po_check`, `test_registration_expires_before_coverage_end_warns`, `test_recall_apply_sets_status_through_core_and_removes_availability`, `test_recall_exposure_includes_consignment_sites`, `test_cold_overflow_6_pallets`, `test_mrsl_view_lists_customers_that_cannot_take_short_dated_lots`, `test_catch_weight_items_on_nominal_listed`, `test_recall_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): regulatory checks, recall action, cold-chain capacity and MRSL view`.

## Task D3-18: Consignment-out at customer sites

**Lane:** DIST · **Effort:** M · **Covers:** DIS-24 · **Depends on:** B 15, 44; Wave C *committed demand* (C29) for customer-site flows; D3-07, D3-10

**Files:** Create `backend/modules/distributor/consignment.py`, `sources.py` additions (`ConsignmentDemand`); Modify `manifest.py` (`demand_sources`), `api.py` (`GET /distributor/consignment/sites`, `PUT /distributor/consignment/sites/{site}/{item}`, `GET /distributor/consignment/replenish`, `POST /distributor/consignment/replenish/apply`, `GET /distributor/consignment/expiring`). Test `backend/tests/test_distributor_consignment.py`.

**Behaviour.** Sites are `customer_site` locations whose stock bucket is `consigned_out` (Task 44; still **our** capital, excluded from available-to-sell). Usage from E32 consumption ⇒ `consignment_levels` (min/max) per site×item with the site's visit interval; replenishment suggestion `consignment_replenish`; **apply** creates a transfer to the site through the core writer (explicit). `ConsignmentDemand` adds the replenishment need to the CEDIS demand (flow `consignment`). Expiring lots at sites listed with swap suggestions (`expiring_at_site`).

**Golden:** module OFF identical.

- [ ] **1. Failing tests:** `test_levels_min_60_max_102_from_consumption`, `test_replenish_47_when_at_55_and_48_in_packs_of_6`, `test_site_stock_is_ours_but_not_available_to_sell`, `test_consignment_demand_reaches_cedis_status_once`, `test_expiring_lot_swap_listed`, `test_apply_permission_pair`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(distributor): consignment-out min/max, replenishment and expiring-lot swaps`.

## Task D3-19: FX exposure, distributor KPIs, readiness

**Lane:** DIST · **Effort:** S · **Covers:** DIS-27, DIS-28 · **Depends on:** B 30, 51, 65; C28 (customer fill and OTIF), C34 (σ_L); D3-08, D3-10, D3-12

**Files:** Create `backend/modules/distributor/fx.py`, `kpis.py`, `readiness.py`; Modify `api.py` (`GET /distributor/fx-exposure`, `GET /distributor/kpis`, `GET /distributor/readiness`). Test `backend/tests/test_distributor_fx_kpis.py`.

**Behaviour.** FX exposure from open POs by currency and month with the settings shock (±5 %) and the budget-rate variance; KPIs per §7.3: line/unit fill, customer OTIF and **forecast accuracy by customer and segment** (C28), **supplier OTIF** (B65 scorecard), turns, days of supply, GMROI, dead stock %, perfect-order rate and **landed-cost variance** (`landed_cost_variance`, actual vs planned landed run); inventory and COGS-based KPIs use the landed unit cost when a `dist_landed_runs` row exists, labelled `landed`, else FOB×FX labelled `fob` (RD14); the FX exposure by month uses the settings shock and `budget_variance` (positive = overrun); readiness items (spec §8.3 `distribute`): landed-cost profiles per origin, container types, customer tiers, credit limits, RTV terms, season calendar, regulatory data (SV).

- [ ] **1. Failing tests:** `test_exposure_usd_3440000_and_eur_945000`, `test_shock_5_percent_172000`, `test_kpis_reproduce_fixture` (turns 4.0, dead 5 %, fill 0.94, OTIF 0.75, GMROI 1.333333), `test_landed_cost_variance_kpi` (actual 110 vs planned 100 ⇒ +10 %), `test_forecast_accuracy_by_customer_and_supplier_otif_are_shown`, `test_kpis_use_landed_cost_when_a_run_exists_and_say_so`, `test_readiness_pending_until_configured`, `test_routes_readable_by_viewer`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(distributor): FX exposure, distributor KPIs and readiness items`.

## Task D3-20: UI — `/distribuidor` imports and landed cost

**Lane:** DIST · **Effort:** M · **Covers:** DIS-02, DIS-03, DIS-04, DIS-27 (screens) · **Depends on:** B 51; resp 4, 5, 7; D3-11, D3-12, D3-19

**Files:** Create `Frontend/src/app/distribuidor/page.tsx`, `Frontend/src/components/modules/distributor/{ShipmentsTable,ShipmentTimeline,LandedCostCard,ContainerPlanner,FxExposure}.tsx` (tables are `ResponsiveTable` with column `priority` and phone `card` roles, charts `ChartFrame` with "Ver tabla", modals `Dialog`); Modify `translations.ts` (`distributor.*`, es/en/pt), `lib/api.ts`. Tests `Frontend/tests/distributor_imports.mjs` (`milestoneState(planned, actual, today)`, `containerFillLabel`), RESP at 360/768/1440, `TSC`.

**Behaviour.** Tabs: Embarques (a `ResponsiveTable`; phone shows cards with a vertical milestone timeline), Costo de importación (per PO line: FOB, flete, seguro, arancel, agente, total, unitario; FX rate and date shown), Contenedores (planner with fill %, binding constraint, consolidation suggestion), Exposición cambiaria (`ChartFrame` by month and currency, "Ver tabla").

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): imports, landed cost, container planner and FX exposure`.

## Task D3-21: UI — purchasing (alternates, OTB, credit, deals) and ageing

**Lane:** DIST · **Effort:** M · **Covers:** DIS-01, DIS-17, DIS-22, DIS-16, DIS-09 (screens) · **Depends on:** D3-13, D3-14, D3-15, D3-20

**Files:** Create `Frontend/src/components/modules/distributor/{SourcingPanel,OtbGrid,CreditBadge,DealAdvice,RebateCard,AgeingChart,DispositionList}.tsx` (`ResponsiveTable`, `ChartFrame`, `Dialog` as above); Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/distributor_purchasing.mjs` (`otbTotals`, `bucketSeries`), RESP, `TSC`.

**Behaviour.** The PO review step in the existing purchasing flow gets a non-blocking warnings strip (OTB over, credit over) from `po-check`; sourcing panel with the ranking and "Ver por qué"; deal advice with the cap that binds named in words; ageing bars (`ChartFrame`) and disposition proposals with a confirm `Dialog`.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): purchasing warnings, sourcing, deals and ageing screens`.

## Task D3-22: UI — seasons, customers, consignment, regulatory, KPIs

**Lane:** DIST · **Effort:** M · **Covers:** DIS-19, DIS-08, DIS-18, DIS-07, DIS-24, DIS-13, DIS-28 (screens) · **Depends on:** D3-16, D3-17, D3-18, D3-19, D3-20

**Files:** Create `Frontend/src/components/modules/distributor/{SeasonPlanner,CustomerItemsTable,CreditFlags,AllocationPreview,ConsignmentSites,RecallLookup,RegulatoryTable,DistributorKpis,SettingsForm}.tsx` (`ResponsiveTable`, `ChartFrame`, `Dialog` as above); Modify `translations.ts`, `lib/api.ts`. Tests `Frontend/tests/distributor_customers.mjs`, RESP, `TSC`.

**Behaviour.** Consignment sites as cards on phone (min/max bar, stock, "Reponer" with a confirm), recall field (lot → exposure per location from C38 → one-click "Marcar como retirado"), KPI dashboard, settings (admin) with "supuesto" labels.

- [ ] **1.** Failing node test → FAIL. **2. Implement.** **3. Run** test + `TSC` + RESP → PASS.
- [ ] **4. Commit** `feat(distributor-ui): seasons, customer items, consignment, regulatory and KPI screens`.

---

# PART D-INT — cross-cutting integration (DI)

DI-00 and DI-02a are early registry tasks (REG-A) every module manifest needs; DI-01, DI-02b and DI-08 are SVC-lane core tasks; DI-07 is a shared core table. DI-03 … DI-06 are the acceptance and close tasks, DI-11 … DI-14 the closing stages.

## Task DI-00: Core — `ModuleManifest.tenant_tables` and tenant erasure/export through the planning registry

**Lane:** REG-A · **Effort:** S · **Covers:** tenant erasure and portability for every module table (RD21; Critical finding 2) · **Depends on:** B 45 · **First D-int task: every module manifest needs it**

**Files:** Modify `backend/modules/manifest.py` (`ModuleManifest` gains `tenant_tables: tuple[str, ...] = ()`, ordered children → parents; the default keeps the three existing modules valid), `backend/planning/registry.py` (`module_tenant_tables() -> tuple[str, ...]`: the union over **all discovered** manifests, enabled or not, children-first within a module, modules in reverse `order`), `backend/tenants/data_export.py` (`delete_tenant` deletes `module_tenant_tables()` first and then the core `_DELETE_ORDER`; `build_export_zip` exports each module table as `<table>.csv` after the core specs; core tables created by Wave D such as `otb_plan` are added to `_DELETE_ORDER` and `_EXPORT_SPECS` directly by DI-07), `backend/modules/{quality,procurement,pricing}/manifest.py` (declare their existing tables in `tenant_tables`; no behaviour change), `backend/tests/test_tenant_data.py`. Core never imports a module: the registry already imports the framework modules `backend.modules.loader`/`service` (allowed by `test_core_never_imports_modules`).

**Behaviour.** The union of `module_tenant_tables()` and `_DELETE_ORDER` must equal the live set of tenant-scoped tables; a module that forgets a table fails `test_delete_order_covers_every_tenant_scoped_table`. The erasure and export include modules that are switched off.

**Golden:** identical (no number is touched).

- [ ] **1. Failing tests:** `test_delete_order_plus_module_tables_cover_every_tenant_scoped_table` (replaces the strict equality of the existing test with the union), `test_every_manifest_declares_tenant_tables_children_first` (no table appears before a table that references it), `test_erasing_a_tenant_removes_module_rows_even_when_the_module_is_off`, `test_export_contains_module_tables_even_when_the_module_is_off`, `test_existing_modules_declare_their_tables`, `test_core_still_never_imports_a_module`.
- [ ] **2. Run** `BT tests/test_tenant_data.py tests/test_tenant_cascade_fk.py tests/test_core_never_imports_modules.py tests/test_module_manifests.py` → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(tenants): module tenant tables are declared in the manifest and read through the planning registry for erasure and export`.

## Task DI-01: Core — `children` (DRP) DemandSource

**Lane:** SVC · **Effort:** M · **Covers:** RET-07, DIS-21 · **Depends on:** B 15, 16, 41, 46; C40, C45; D2-03, DI-02a (the per-item `covers`)

**Files:** Create `backend/planning/sources/children.py` (`ChildrenDemand`, flow `children`, registered by Task 46's discovery); Modify `backend/inventory/service.py` (the status pass computes locations in topological order of E16 lanes: children first, then parents; no other change). Test `backend/tests/test_children_demand.py`.

**Behaviour.** For every parent location (role `cedis`, `branch`, `plant` with children through `transfer_lanes`), the source emits, per item, the **net requirement of each child** at the child's delivery date offset by the lane lead time (`drp.netting.offset_needs`, D2-03; a need that falls before today is placed on day 1 and marked `late_by`), with the child location and period as the peg. The parent's own statistical forecast for goods that only move to children is **not** added (counted once: the children's net requirement replaces the parent forecast for item×location pairs with `supply_type='transfer'` children; wholesale dispatches from the same location stay as `forecast`/`committed`). DSD pairs (RET-06) emit nothing. Branch order calendars (DIS-21) use the children's own delivery weekdays through the same `deliveries()` calendar.

**Golden (RD22 case (a)):** gated by the resolver switch `drp_children` (default `false`; the `retail` and `distribute`-with-branches presets turn it on, source `preset`, Task 48 data; additive). Identical for F1–F4, R1 and F5 (switch off, no location hierarchy: assert) and for tenants with a single warehouse; F-retail gains the CEDIS case with the switch on. Where the switch is on and a parent's own forecast is replaced by the children's net need, the "Ver por qué" row names `drp_children` and its source.

- [ ] **1. Failing tests:** `test_ten_stores_five_each_gives_cedis_fifty_one_period_earlier`, `test_late_store_need_lands_on_day_one_and_is_marked`, `test_children_replace_parent_forecast_for_transfer_pairs`, `test_wholesale_dispatch_forecast_still_counted_at_parent`, `test_dsd_pair_emits_nothing`, `test_single_warehouse_tenant_unchanged` (golden), `test_switch_off_equals_wave_c_numbers_even_with_a_hierarchy`, `test_per_item_covers_drops_only_the_listed_pairs`, `test_covered_flow_dropped_when_retail_module_source_active_does_not_double_count`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): children demand source so a CEDIS plans from store and branch needs`.

## Task DI-02a: Core — extension Protocols, manifest hooks, `daily_jobs`, per-item counted-once filter, locale discovery

**Lane:** REG-A · **Effort:** M · **Covers:** DIS-08 and DIS-03 acceptance (RD7); RET-03, RET-11 (daily jobs); the per-item filter D1-20, D2-16, D2-17, DI-01 use · **Depends on:** B 45, 46; DI-00

**Files:** Modify `backend/planning/protocols.py` (adds `AllocationRuleSource.eligible(item, customer, location) -> bool | None`, `UnitCostSource.unit_cost(po_line) -> float | None`, `TargetFloorSource.floor(item, location, on: date) -> float | None`, and `covers(sku, location, flow) -> bool` on `DemandSource`/`SupplySource`), `backend/modules/manifest.py` (`ModuleManifest` gains `allocation_rule_sources`, `unit_cost_sources`, `target_floor_sources: tuple = ()` and `daily_jobs: tuple[Callable[[str], None], ...] = ()`), `backend/planning/registry.py` (collects them for **enabled** modules only; the counted-once rule drops a flow only for the item×location pairs a source `covers`, replacing the flow-wide drop; a source with no `covers` keeps today's flow-wide behaviour), `backend/workers/runner.py` (runs `daily_jobs` of enabled modules once per tenant per day; additive), `backend/modules/loader.py` (discovers `backend/modules/<key>/locale_es.py`, a Spanish catalog the backend uses for exports and PDFs; es/en/pt UI strings stay in `translations.ts`). No `service.py` edit. Test `backend/tests/test_extension_protocols.py`.

**Behaviour.** `daily_jobs`: idempotent, one log line per tenant and job, never run for a disabled module. `covers`: per item×location, so a toll customer's forecast or a store's DSD pair removes only its own pairs from the statistical forecast. `TargetFloorSource`: a time-windowed floor on the order-up-to level (D3-16 `SeasonalPreStock`); the consumer is DI-02b.

**Golden:** identical (no module enabled in any fixture; sources without `covers` behave as today).

- [ ] **1. Failing tests:** `test_manifest_defaults_keep_existing_modules_valid`, `test_registry_collects_hooks_for_enabled_modules_only`, `test_daily_job_runs_only_for_enabled_modules_once_per_day`, `test_covers_drops_only_the_listed_pairs`, `test_source_without_covers_keeps_flow_wide_behaviour`, `test_module_locale_catalog_discovered`, `test_core_never_imports_modules` (existing guard stays green).
- [ ] **2. Run** + `tests/test_module_manifests.py tests/test_core_never_imports_modules.py` + `GOLD` → PASS.
- [ ] **3. Commit** `feat(planning): extension protocols, manifest hooks, daily jobs and per-item counted-once filter`.

## Task DI-02b: Core — consumers of the extension Protocols

**Lane:** SVC · **Effort:** S · **Covers:** DIS-08, DIS-03, DIS-19 (core consumption) · **Depends on:** B 46; C21, C41, C45; DI-02a

**Files:** Modify `backend/inventory/allocation_service.py` (committed lines for a customer are served only from stock no `AllocationRuleSource` marks exclusive to another customer; status shows `reserved_exclusive`; `None` = no opinion), `backend/inventory/purchase_plan_service.py`, `backend/inventory/roi_service.py`, `backend/inventory/order_valuation.py` (PO valuation and the supplier comparison use the first non-`None` `UnitCostSource` answer, labelled with its source; stock valuation untouched, RD14), `backend/planning/alternates.py` (the Wave C C21 alternate-source adapter ranks options on the `UnitCostSource` landed cost), the order-up-to computation (`TargetFloorSource` raises the level inside its window). (`backend/inventory/purchase_valuation.py` does not exist and is not created.) Test `backend/tests/test_extension_consumers.py`.

**Golden (RD22 case (b)):** identical with no module source registered (every consumer returns today's value; asserted on F1–F4, R1, F5).

- [ ] **1. Failing tests:** `test_exclusive_stock_not_offered_to_other_customer`, `test_none_means_no_opinion`, `test_unit_cost_source_used_in_po_valuation_with_label`, `test_unit_cost_source_reaches_c21_ranking` (B cheaper FOB but dearer landed ranks second), `test_stock_valuation_unchanged_by_unit_cost_source`, `test_target_floor_raises_order_up_to_only_in_window`, `test_no_source_means_today_values` (golden).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_roi*.py tests/test_alternates*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): allocation exclusivity, landed unit cost and target floors consumed by core services`.

## Task DI-03: Cross-profile acceptance — combined example, counted-once, rows owned by Wave C

**Lane:** REG · **Effort:** M · **Covers:** spec §5.5 and §5.6 end to end; verification of every row the profile tables point at Wave B/C (RD12 list (a)) · **Depends on:** B 48; C45; D1-16, D1-20, D2-15, D3-12, D3-17, D3-18, DI-01, DI-02b, DI-08 · **Creates** golden fixture **F-combined**

**Files:** Create `backend/tests/acceptance/test_combined_profiles.py`, `backend/tests/acceptance/test_profile_rows_owned_elsewhere.py`, fixtures `backend/tests/acceptance/fixtures/f_combined.py` (P1, C1, S1–S6, a subcontractor, wholesale customers). No production file.

**Behaviour.** Fixture F-combined = spec §5.5 with profiles `["manufacture","distribute","retail"]`, all three modules on. Asserts, with numbers from the fixture: (1) store need 60 at S1 on day 6 → CEDIS gross 60 on day 5 (lane 1 d) → plant FG requirement on day 3 (lane 2 d) → one planned order sized by the tank batch (RD: 500 L multiple) → components exploded; (2) **counted once**: S1's sell-out is demand once at S1, the wholesale dispatch once at C1, P1 has no independent demand; the total of `bom_dependent`+`children`+`forecast`+`committed` lines equals the hand sum; (3) turning one module off leaves the other two numbers unchanged except the flows that module covered; (4) the §5.6 importer example: shipment milestone slip moves the PO arrival, the consigned stock at a hospital is not available to sell, a recalled lot leaves availability. A second file asserts, for each row of RD12 **list (a)** (owned wholly by Wave B or C; the rows Wave D builds — DIS-07/09/14/18/26 and RET-06 — are tested by their own tasks and are not in this list), a one-line end-to-end check that the capability is present **for a profile tenant** (e.g. DIS-11: a purchase in cases of 24 sells in units; RET-14: a deli item ordered in kg reaches the store as pieces) — it fails with the row id when a prior wave dropped it.

- [ ] **1. Failing tests:** `test_manufacturer_with_stores_numbers_flow_from_store_to_plant`, `test_each_unit_counted_once_across_sources`, `test_module_off_removes_only_its_flows`, `test_importer_with_branches_and_hospital_consignment`, `test_every_row_owned_elsewhere_has_an_acceptance_check` (parametrised over RD12 list (a): the test count equals the length of list (a), not of the combined list), `test_golden_f_combined_matches`, one test per sub-vertical go-live set in spec §12 that asserts its rows exist in the capability coverage matrix of this plan (read from a JSON export of the matrix kept next to the fixture).
- [ ] **2. Run** `BT tests/acceptance -q` → FAIL. **3. Implement the fixtures and fix what they find in the owning task (not here).** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `test(acceptance): combined manufacturer-distributor-retail example and cross-wave capability checks`.

## Task DI-04: Readiness checklist, role templates, module-enable preview

**Lane:** REG · **Effort:** S · **Covers:** CORE-27, CORE-30 (profile parts used by the modules) · **Depends on:** B 30, 51, 52; D1-22, D2-21, D3-19

**Files:** Create `backend/profiles/module_readiness.py`; Modify `backend/profiles/role_templates.py` (templates `plant_planner`, `production_supervisor`, `store_manager`, `area_manager`, `procurement_import`, `branch_manager`: scopes, approval rules per spec §6/§8.3, additive), `backend/modules/service.py` (enable preview endpoint `GET /modules/{key}/preview` listing the tables it will use, the data to load and the screens it adds). Test `backend/tests/test_module_readiness_templates.py`.

**Behaviour.** The readiness screen merges the three modules' items (D1-22, D2-21, D3-19) with the core ones, each `done|pending` with its assumptions, and lists every parameter whose source is `default` (the `<param>_source` columns of the module settings, RD16); the preview of a module says exactly what changes in the semáforo (nothing until data is loaded). Role templates carry the order-approval rule of RET-26 (above 2× suggested ⇒ area manager) and a plant planner who can firm/release but not edit settings.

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

**Behaviour.** This task closes the **Wave D build**; the closing stages follow as DI-11 → DI-14. Browser walk-throughs on a throw-away tenant per profile: (plant) load BOM + routings, run MRP, see the capacity overload and the pull-forward, firm and release, report production from a 360 px phone in under 30 s; (retail) load assortment, review and send a 40-line store order in under 2 minutes, allocate a short CEDIS delivery 50/30/20, count a phantom candidate; (distributor) import a shipment with a 3-day slip, see landed cost 13.860832/unit and the FX exposure, register a consignment replenishment of 47 units. Every module toggled off leaves the semáforo identical.

- [ ] **1.** Failing: a checklist test `test_every_necessary_capability_has_a_task_and_a_test` that reads the coverage matrix JSON (the same file DI-03 reads) and fails when a capability id has no task, when a task named in a row does not exist in this plan or in the Wave B/C plans, or when its task has no test file; it also asserts the matrix covers all 114 N/N-SV rows. **2. Run** → FAIL until the matrix export exists. **3.** Write docs, export the matrix JSON, fix gaps by reopening the owning task. **4. Run** the full suites and the walk-throughs → PASS.
- [ ] **5. Commit** `docs(wave-d): module guides, conventions and close checks`.

## Task DI-11: Closing stage 1 — verification research (mirrors Wave C C47)

**Lane:** none · **Effort:** M · **Covers:** program closure · **Depends on:** DI-06 · **Goal:** independent agents re-check every Wave D change against the domain and the code; findings become tasks of DI-13.

- [ ] **1.** Spawn independent read-only agents (max 3 at once), each given the code and not this plan's conclusions: (a) plant maths: MRP netting/lot-for-lot vs published definitions, Wagner-Whitin and POQ, RCCP, co-product/yield, newsvendor; recompute the D1-03 three-level golden and D2-01 numbers by hand; (b) retail and DRP: presentation stock, allocation, phantom detector, markdown floor against the pricing module, OTB; (c) distributor: landed cost with insurance on CIF, FX exposure, price breaks and special orders, ageing edges, season plan.
- [ ] **2.** Re-run the F-plant, F-retail, F-dist and F-combined scenarios with real uploads; recompute every number by hand; look for silent failures (rows dropped, defaults presented as data) and for any number that moved without a `Golden:` line (RD22).
- [ ] **3.** Output: findings with severity, file/line and a proposed test. Every finding that changes behaviour becomes a DI-13 task.

## Task DI-12: Closing stage 2 — UI distribution analysis (mirrors Wave C C48)

**Lane:** none · **Effort:** M · **Goal:** decide where each Wave D screen lives (menu, tabs, home cards) per profile and role.

- [ ] **1.** Inventory every new or changed screen (`/plan-de-produccion`, `/tiendas`, `/distribuidor`, the `PRODUCIR` chip and filter on `/inventario`, readiness items, role templates) and where each is mounted today.
- [ ] **2.** Produce an information-architecture proposal (before/after, progressive disclosure, empty states, the implementation-checklist journey) as a dated file in `docs/plans/`; the menu item count stays identical across profile combinations (B51 rule: nothing hidden).
- [ ] **3.** Convert accepted changes into DI-13 tasks.

## Task DI-13: Closing stage 3 — build what stages 1-2 require (mirrors Wave C C49)

**Lane:** none · **Effort:** M · **Goal:** one task per finding or IA change, each with a failing test first and, when a number moves, a named `Golden:` line (RD22); focused tests only.

- [ ] **1.** Implement the confirmed findings of DI-11 and the accepted changes of DI-12 with the SDD loop (implementer, review, merge).
- [ ] **2.** Re-run `GOLD`; the Golden lines are reviewed by the controller.

## Task DI-14: Closing stage 4 — browser test to the maximum (mirrors Wave C C50)

**Lane:** none · **Effort:** L · **Goal:** every Wave D screen, every profile, every language, real uploads, clean console and network.

- [ ] **0.** The controller starts the stack on the ports the `running-stockai` skill assigns and hands `SMOKE_BASE` to the tester (implementers never start servers).
- [ ] **1.** Browser walk at **360, 768 and 1440 px** (plus 390 and 1024 where the responsive suite uses them), in `es`, `en` and `pt`, for each profile (`manufacture`, `retail`, `distribute`) and one combined tenant: `/inventario` (`PRODUCIR` chip and filter, raw-material rows, "Ver por qué" for each RD22 switch), `/plan-de-produccion`, `/tiendas`, `/distribuidor`, readiness, role templates, module enable/disable preview. Console and network must be clean; every key has es/en/pt text (no raw keys).
- [ ] **2.** Findings become DI-13-style tasks; re-run the walk until clean.

## Task DI-07: Core — shared `otb_plan` table and E29 applier

**Lane:** SVC-DATA (own worktree; does not touch `service.py`) · **Effort:** S · **Covers:** RET-16, DIS-17 (shared data) · **Depends on:** B 13, 47; DI-00; D3-03

**Files:** Modify `backend/planning/migrations.py` (the core DDL home for planning tables; idempotent; **not** `db/migrations.py`), `backend/tenants/data_export.py` (adds `otb_plan` to `_DELETE_ORDER` and `_EXPORT_SPECS`; a core table, so it is named directly, RD21), `backend/main.py` (one additive `include_router` line for `backend/api/v1/otb.py`; the same file is touched by no other D task); Create `backend/planning/otb_plan.py` (table `otb_plan(tenant_id REFERENCES tenants ON DELETE CASCADE, category, month, planned_sales, planned_end_stock, planned_markdown, start_stock, source, updated_by, updated_at; PK(tenant_id, category, month))` — **no `on_order` column**: on-order is subtracted by consumption of open PO lines, D3-03 —, the E29 applier registered with Task 13 for `window_replace`, reader `read_otb_plan(tenant_id, month_from, month_to)`), `backend/api/v1/otb.py` (`GET/PUT /otb-plan`). Test `backend/tests/test_otb_plan.py`.

**Why core.** E29 lists two modules (`retail`, `distributor`); a table owned by one module would force the other to read across modules. The table is passive data; the maths and the warnings stay in each module (D2-19, D3-14), computed with `procurement_math.otb.open_to_buy` (D3-03).

**Golden:** identical (new table, nothing in status reads it).

- [ ] **1. Failing tests:** `test_e29_window_replace_replaces_only_the_months_in_the_file`, `test_read_returns_rows_for_range`, `test_viewer_reads_analyst_writes`, `test_source_is_file_when_uploaded_and_user_when_edited`, `test_otb_plan_deleted_with_the_tenant_and_exported` (`tests/test_tenant_data.py`), `test_no_on_order_column`, `test_virgin_database_creates_otb_plan`.
- [ ] **2. Run** `BT tests/test_otb_plan.py tests/test_tenant_data.py tests/test_tenant_cascade_fk.py` → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(planning): shared open-to-buy plan table and E29 applier`.

## Task DI-08: Core — lifecycle run-down and serial on returns

**Lane:** SVC (last of the SVC chain, after DI-02b) · **Effort:** M · **Covers:** RET-20, CORE-19 (run-down; launch fill is D2-16, supersession is Wave C *supersession chains and history stitching*) · **Depends on:** B 40; C13, C44, C45; DI-02a · **Why here:** no Wave B or C task owns the phase-out run-down or the serial on returns (RD23, RD27).

**Files:** Modify `backend/inventory/service.py` (rows whose item has `lifecycle_status='phase_out'` and an `end_date`, or per-location `planning_status='phase_out'`: order quantity capped at `max(0, projected demand until end_date − position)`, reason `lifecycle_rundown`; `discontinued` ⇒ no purchase signal and stock shown as run-down, never `PEDIR_*`; a `phase_out_alert_days` parameter (default 60†, source `preset`/`default`, resolver) raises a status alert that many days before `end_date`), `backend/planning/resolver.py` (switch `lifecycle_rundown`, bool, default `false`; the `electronics` and `hardware` overlays turn it on, Task 48 data, additive), the returns capture/list path (`serial` from E10 is stored and displayed on the customer-returns row and warranty list; additive field), `Frontend/src/lib/types.ts` (`serial`), `translations.ts` (`lifecycle_rundown`, `phase_out_soon`, `serial`, es/en/pt, rule 22). Test `backend/tests/test_lifecycle_rundown.py`.

**Behaviour.** With `lifecycle_rundown` on, a phase-out item with stock 300, demand 10/day and `end_date` 20 days away orders at most `max(0, 200 − 300) = 0`; with stock 100 it orders at most 100 and says "cap por fin de vida" in "Ver por qué"; the supersession target (Wave C) keeps its own rules. With the switch off the existing behaviour (the spec says `discontinued` items keep getting PEDIR) is unchanged **for tenants that did not choose the preset**.

**Golden (RD22 case (a)):** identical for F1–F4, R1 and F5 (no `phase_out` items and the switch off: assert); the electronics fixture rows gain the cap only with the switch on.

- [ ] **1. Failing tests:** `test_phase_out_caps_order_at_demand_until_end_date`, `test_stock_above_run_down_demand_orders_nothing`, `test_discontinued_never_pedir_with_switch_on`, `test_alert_raised_sixty_days_before_end_date`, `test_switch_off_equals_wave_c_numbers`, `test_serial_stored_and_shown_on_returns_and_warranty_rows`, `test_rows_without_lifecycle_unchanged` (golden).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(planning): lifecycle run-down cap and serial on customer returns`.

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
| PLT-19 | N | Plant demand = dispatches to distributors/customers (sell-in), plus cu | C29 (dispatch flows); D1-20 (customer forecasts); DI-01; DI-03 |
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
| RET-09 | N | Store pack rounding (inner pack, case, roll cage / tote) | Wave C *store pack and roll-cage rounding* (C42a, with C22); D2-21 (cage fill display) |
| RET-10 | N | Promotions in store orders: uplift, pre-promo build, display stock, po | D2-06, D2-13 |
| RET-11 | N | Phantom inventory detector suggesting counts | D2-05, D2-17 |
| RET-12 | N | Shrink reasons incl. theft/unknown, markdown, waste; shrink rate as pl | D2-18 |
| RET-13 | N-SV | Fresh / perishable daily ordering (newsvendor with waste cost vs lost  | D2-01, D2-12 |
| RET-14 | N-SV | Catch-weight items at store (deli, butcher, cheese) | C14, C36; DI-03 (store use) |
| RET-15 | N-SV | Size/colour replenishment with size curves per store cluster; broken-s | C15, C37; D2-07, D2-20 |
| RET-16 | N-SV | Season buy plan & open-to-buy (pre-season buy by category×month, in-se | D3-03, DI-07, D2-19 |
| RET-17 | N-SV | Markdown / clearance recommendation for end-of-season and slow movers | D2-07, D2-19 |
| RET-18 | N-SV | Pharmacy: lot/expiry FEFO, near-expiry return-to-supplier window, cont | D2-08, D2-20 |
| RET-19 | N-SV | Hardware/home improvement: long-tail intermittent items, special (cust | Wave C *committed demand: special orders* (C29) and long-tail routing (C25); DI-03 |
| RET-20 | N-SV | Electronics: short lifecycle NPI with launch allocation, price erosion | DI-08 (lifecycle run-down, serial on returns); D2-16 (launch allocation); Wave C supersession (C13, C35) |
| RET-21 | N-SV | Convenience: small frequent drops, DSD-heavy, backroom-less (shelf = s | D2-02, D2-11 |
| RET-22 | N-SV | Omnichannel reservations (online orders reserving store/CEDIS stock, B | Wave C *committed demand: online reservations* (C29); DI-03 |
| RET-23 | N | New store opening forecast (clone/reference store with scaling) | D2-02, D2-16 |
| RET-24 | N | Store-to-store rebalancing (lateral transfers) with lane cost | D2-08, D2-16 |
| RET-25 | N | Store KPIs: availability proxy (OSA), weeks of supply, sell-through, G | D2-09, D2-21, D2-24 |
| RET-26 | N | Store manager mobile order review | D2-21, D2-22 |
| RET-27 | N-SV | Customer returns at store (resaleable / not) | C30; DI-03 |
| DIS-01 | N | Multiple suppliers per SKU; selection by landed cost, lead time and re | C02, C21, C41; D3-13 |
| DIS-02 | N-SV | Import plan: PO → shipment/container → BL → milestones (production don | D3-02, D3-12 |
| DIS-03 | N-SV | Landed-cost profile per supplier/origin: freight, insurance, duty % on | D3-01, D3-11, DI-02a, DI-02b |
| DIS-04 | N-SV | Container / truck building and consolidation (20', 40', 40HC; fill tar | C04, C23, C42a; D3-12 |
| DIS-05 | N | Customer service levels by segment/channel; fill rate and OTIF per cus | C28; DI-03 |
| DIS-06 | N | Open customer orders and backorders from ERP into committed demand wit | C29; DI-03 |
| DIS-07 | N | Fair-share allocation under shortage by customer priority tier | Wave C *allocation by priority tier and credit* (C29a); D3-04, D3-16, DI-02b |
| DIS-08 | N | Customer-specific assortment, exclusive/private-label items, customer  | D3-16, DI-02a, DI-02b |
| DIS-09 | N-SV | Sell-in deal detection: forward buying / order batching by customers,  | D3-06, D3-13 |
| DIS-10 | N | Supersession & interchangeable parts | C13, C35; D3-15 |
| DIS-11 | N | UoM: buy in cases/pallets, sell in units/displays/boxes; price per UoM | C36; DI-03 |
| DIS-12 | N-SV | Lots/expiry/FEFO + MRSL per customer | C16, C36, C38; D3-17; DI-03 |
| DIS-13 | N-SV | Regulatory data for pharma: GTIN, optional serial, sanitary registrati | D3-07, D3-17 |
| DIS-14 | N-SV | Cold-chain handling class and capacity | D3-07, D3-17 |
| DIS-15 | N-SV | Catch weight | C14, C36; D3-17 |
| DIS-16 | N | Excess & obsolescence: ageing buckets, return-to-vendor, transfer-befo | D3-05, D3-15 |
| DIS-17 | N | Open-to-buy per category×month and supplier credit limit | D3-03, D3-14, DI-07 |
| DIS-18 | N-SV | Customer credit status annotating committed demand (credit hold, over- | C29 (credit factor), C29a; D3-16 (flags and display) |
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
| CORE-02 | N | Parameter resolver with provenance (SKU×loc > SKU > supplier×loc > sup | B35, B37 resolver; the RD22 switches (D1-12, D1-13, D2-11, D2-12, D2-13, D2-18, DI-01, DI-08); D1-14, D2-14, D3-10 (module settings carry source labels) |
| CORE-03 | N | Location model: role (`cedis`, `store`, `plant`, `warehouse`, `custome | Wave B location model (WP-B2); DI-01 (roles drive children) |
| CORE-04 | N | Supply type per item×location and sourcing rules: `buy` (primary + alt | C21; D3-13 (landed cost into ranking) |
| CORE-05 | N | Time-phased inventory position (daily 0–28 d, weekly to horizon): on h | C20, C40; D1-16, D3-12 (module supply sources) |
| CORE-06 | N | `DemandSource` Protocol (forecast, committed, dependent/BOM, child loc | B46; D1-12, D1-16, D2-16, D3-16, DI-01 |
| CORE-07 | N | `SupplySource` Protocol + `ModuleManifest` at startup | B45, B46; DI-00, DI-02a; D1-14, D2-14, D3-10 (manifests) |
| CORE-08 | N | Customer dimension: customer master (segment, channel, priority tier,  | C28; DI-03 |
| CORE-09 | N | Flow & document type on history: `sale`, `dispatch` (sell-in), `consum | C28, C29; DI-03 |
| CORE-10 | N | Returns stored apart from sales (customer returns, returns-to-vendor)  | C30; DI-03 |
| CORE-11 | N-SV | Return forecasting and resaleable returns as supply (after inspection  | C30; DI-03 |
| CORE-12 | N | Units of measure and conversions (base, purchase, sales, production; c | C36; DI-03 |
| CORE-13 | N-SV | Catch weight (dual UoM: counted units + variable weight) | C14, C36; D3-17 view; DI-03 |
| CORE-14 | N-SV | Lots and expiry for every stock origin (received, produced, transferre | C36, C38; D1-19, D1-21, D3-17; DI-03 |
| CORE-15 | N-SV | Minimum remaining shelf life (MRSL) per customer/channel and at receip | C16, C36, C44 (per-customer availability); D3-17 view; DI-03 |
| CORE-16 | N | Stock status and ownership buckets: available, reserved, quality hold, | B44; D1-20, D3-18 |
| CORE-17 | N-SV | Matrix items: style → variants by attributes (size, colour, flavour, p | C15, C37; D1-18, D2-20 |
| CORE-18 | N | Supersession & interchangeables (old→new with factor and date; two-way | C13, C35; D3-15 view |
| CORE-19 | N | Item lifecycle and NPI: `items.lifecycle_status` (`new`, `active`, `ph | DI-08 (run-down, alert); Wave C data (C13, C44); D2-16 (launch fill) |
| CORE-20 | N | Calendars: national holidays per country, location working days, suppl | B42; D2-02, D2-12 |
| CORE-21 | N | Multi-currency: item/supplier currency, FX at PO date and at receipt,  | B21, B64; D3-01, D3-11 |
| CORE-22 | N-SV | Multi-company (legal entities) with consolidated view and intercompany | Wave B multi-company (WP-B2); DI-03 |
| CORE-23 | N-SV | Price and promotion as known-future demand drivers; price lists per ch | C26 (price lists and price as regressor); D2-13, D2-19 |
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
| CORE-34 | N-SV | Storage capacity per location and temperature class (pallet positions, | C04, C23, C42a (storage capacity); D3-07, D3-17 |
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
| PLT-31 (remainder) | Cost-based choice of lot-sizing rule per item | rules `lot_for_lot|fixed_batch|poq|ww` shipped (RD2, D1-02, D1-15) | Automatic rule recommendation by cost |

