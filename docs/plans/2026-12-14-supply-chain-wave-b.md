# Supply-chain Wave B (foundations) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the foundations every business profile needs: data contract v2 (B0), one policy engine with scoped parameters (B1), the location model (B2), extension points for modules (B3), business profiles and presets (B4), scale for large accounts (B5) and the ERP round trip (B6), without moving a single semáforo number for an existing tenant that uses none of it (declaring the `distribute` profile included, R11; training behaviour included, R24).

**Architecture:** Maths and pure rules move to `ForecastingCore/forecasting_core/{contract,policy}/`; orchestration, DB writes and jobs live in new backend packages `backend/contract/` (loads, appliers, readiness), `backend/planning/` (rules store, `ParamResolver`, protocols, sources, locations), `backend/profiles/` and `backend/forecast_store/`. `backend/inventory/service.py` only shrinks: every change to it runs in one serial lane, guarded by a golden characterisation suite captured before the first refactor.

**Tech Stack:** Python 3 / FastAPI / psycopg2 / Postgres (faro_db), pandas + pyarrow only inside `backend/dataframes/` and the worker, openpyxl + reportlab for templates, Next.js 14 + TypeScript frontend.

**Spec:** `docs/specs/2026-12-14-data-contract-v2.md` (B0, §8.3 WP1–WP17), `docs/specs/2026-12-14-business-profiles-capabilities.md` (§5, §6, §7, §8.2, §9), `docs/plans/2026-12-13-supply-chain-roadmap.md` (B0–B6), `CLAUDE.md` ("Owner decision 2026-12-13").

**Precondition:** Wave A (`docs/plans/2026-12-13-supply-chain-quick-wins.md`, **T1–T10**, including T9 "adjustments and events cover exactly the order window" and T10 "forward-buy/batching burst detector") is merged into `feat/supply-chain-qw` and its full suite is green there. No Wave B task starts before that; the golden suite (Task 2) is captured only after T10 merges and records the Wave A merge SHA.

**Task ids:** tasks added during review carry a letter suffix (`2b`, `8a`, `10a`, `12a`, `20a`); their worktree/branch/DB use the same id (`sc-b08a`, `forecasting_b08a`). Nothing below refers to line numbers in `backend/inventory/service.py`; functions are named instead (`_compute_inventory_status`, `get_inventory_status_by_warehouse`, `_calc_recommended`, `_safety_stock`, `_calc_signal`, `resolve_lead_time`, `_resolve_lead_time_std`, `_resolve_review_period_days`, `incoming_split`, `_network_transfer_pass`, `generate_recommendations`, `get_morning_briefing`, `run_daily_inventory_alerts`).

---

## Global Constraints (bind every task)

1. Code, comments, identifiers, test names, commit messages and docs in **English**. Every user-visible string goes through `Frontend/src/i18n/translations.ts` (keys English, `es` values Spanish). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text. The backend returns codes and params, never Spanish; backend-only files (rejected-rows workbooks, templates, PDFs) take Spanish from a backend locale catalog keyed by code (`backend/contract/locale_es.py`).
2. Read `CLAUDE.md` first. pandas/numpy/pyarrow only in `backend/dataframes/`, `backend/utils/temporal_agg.py`, `backend/workers/runner.py` (`test_no_pandas_in_backend.py`; Task 7 extends its regex to `pyarrow`). Every parquet read/write goes through `backend/dataframes/` functions. Maths and pure rules in `ForecastingCore`. **Never touch `backend-rs/`.** No feature gates, no `require_feature`, no plan comparison; `backend/entitlements/plans.py` numbers unchanged. Optional modules stay OFF by default, write only their own tables, add no column to core tables; core never imports a module.
3. Worktree per task, from the integration branch: `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-b<NN> -b sc/b<NN>-<slug> feat/supply-chain-qw` (`<NN>` = two-digit task number). Never edit the main checkout nor another task's worktree.
4. Own database per task: `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_b<NN>"` (ignore "already exists"). An empty DB self-bootstraps through `run_all()`.
5. Commands (Git Bash). `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-b<NN>`, `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Verify once: `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -c "import forecasting_core;print(forecasting_core.__file__)"` prints a path inside `$WT`.
   - **BT** (backend tests, run from `$WT/backend`): `SECRET_KEY=wave-b-test-secret-key-0123456789abcdef FRONTEND_URL=http://localhost:5000 DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_b<NN> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <paths> -q`
   - **ET** (engine, from `$WT/ForecastingCore`): `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest tests/ -q` — full engine suite whenever `ForecastingCore/` changes.
   - **GOLD**: `BT tests/golden -q` (exists from Task 2b on). Mandatory for every task that touches `backend/inventory/`, `backend/planning/`, `backend/profiles/`, `backend/modules/`, `ForecastingCore/forecasting_core/policy/`, `backend/forecast_store/` or `backend/workers/runner.py`.
   - **TSC**: from `C:/Users/Jahir/Documents/forecasting/Frontend`: `npx tsc --noEmit -p $WT/Frontend/tsconfig.json` (or junction `$WT/Frontend/node_modules` → main checkout's; never `npm install`).
   - Confirm once per task that the backend config honours `DATABASE_URL` over `backend/.env` (tables appear in `forecasting_b<NN>`).
6. Do not start dev servers (8010/8011/5000 are shared; the jobs table IS the queue).
7. TDD: failing test first for every behaviour change. Tests assert state with direct DB queries; every new mutating route has a permission pair (viewer 403 + state unchanged, analyst success; admin-only routes: viewer 403 + analyst 403 + admin success); no either/or asserts; quota/rate tests set `settings.testing_mode = False` themselves; fixtures `test_tenant`, `auth_headers`, `analyst_headers`, `viewer_headers`.
8. **Golden rule.** From Task 2b on, a golden diff is allowed only for the rows/fields a task's **Golden** line names. Added keys go into `backend/tests/golden/ALLOWED_NEW_FIELDS.json` in the same commit. Golden files are rewritten only with `python -m tests.golden.capture --write`; the diff summary goes in the commit body under a `Golden:` line (Task 66 fails any commit that touched `tests/golden/data/` without one). Any `date.today()`/`datetime.now()`/`CURRENT_DATE`/`NOW()` a task adds on the status path goes through `backend/planning/clock.py` (Task 2).
9. Provenance: every value a task introduces carries its source in the vocabulary `user | file | sync | supplier_rule (=contract "rule") | learned | derived | preset | default`; `ASSUMED_SOURCES = {preset, default}`; "Ver por qué" shows it.
10. **Migrations.** After Task 1, no task edits `backend/db/migrations.py` except Task 45. New tables/columns go into the migration module Task 1 registered for that task (named in each task). Every DDL is idempotent (`IF NOT EXISTS`); no silent `NOT NULL DEFAULT` that looks like data (booleans with a stated meaning excepted). Tables the status computation reads go into that module's `STATUS_INPUT_TABLES`.
    **Cache invalidation:** every state change that affects status invalidates the cached status. Tables: through `STATUS_INPUT_TABLES` (Task 1 watches `transfer_lanes`, `bom_items`, `tenant_modules`; Task 24 `item_supersessions`; Task 34 `planning_rules`; Task 41 `demand_shares`; Task 11 `items`, `item_uoms`, `location_calendars`, `legal_entities`). State outside tables with a `tenant_id` (e.g. `tenants.settings.business_profile`) calls `status_snapshot.bump(tenant_id, reason)` (Task 1) in the same transaction. Every task that makes the status path read something new appends its reader functions to `test_the_tables_the_computation_reads_are_all_watched` (`backend/tests/test_status_snapshot.py`) and adds a test "change X → `ensure_fresh` recomputes".
11. **Shared registries** (`backend/main.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts`, `backend/service_config/registry.py`): additive edits only. New router tags are classified in `EXPOSED_TAGS`/`INTERNAL_TAGS`; a non-DELETE write with no inverse goes into `DESTRUCTIVE_WRITES`. Regenerate `Frontend/src/data/public-api.json` (`$PY -m backend.scripts.export_public_api`) and `mcp-tools.json` (`$PY -m backend.scripts.export_mcp_tools`) in the task; the controller regenerates again after each merge instead of hand-merging generated files. Never add re-exports to package `__init__.py` files.
12. Back-compat: every v1 endpoint keeps its response shape (new keys only); the trial path (`/prueba` → `POST /trial`) gains no question; sessions stay permanent (nothing unlinks; replaced files move to `previous/`).
13. Commits: conventional (`feat(contract): …`, `refactor(planning): …`, `test(planning): …`), small, each ending with:
    ```
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push, no merge (the controller merges).
14. **Data backfills never run at boot.** `run_all()` runs DDL only. Data backfills register with `backend/contract/backfills.py` (Task 12) and run in the worker as per-tenant batched jobs (≤ 5,000 rows per statement, resumable cursor, idempotent, duration logged per tenant). Every task with an irreversible data step has a **Rollback** line; for one release after Wave B, `stock_defaults` stays (read-only, never dropped, with a reverse-copy script) and the pre-ledger `merge_sales` path stays selectable by the `sales_ledger_enabled` setting (Task 20).

## Review Focus

1. **Re-uploading the rejected-rows file as is** after fixing it in Excel: a person expects the `_fila/_motivo` helper columns to be ignored and the same recipe to apply. Test in Task 7 (`test_rejected_file_reuploads_as_is`).
2. **Two applies of the same entity at once** (a recurring feed and a person, or a double click): expected one applies and the other is refused with `contract_load_busy`, state unchanged. Test in Task 5 (`test_concurrent_apply_same_entity_is_refused`).
3. **Excel item codes typed as numbers** (`123`) against a master holding `00123`: expected the row is not silently matched or created as a new item; it is an `unknown_reference` question suggesting `00123`. Test in Task 8 (`test_numeric_xlsx_code_suggests_zero_padded_master`).
4. **Money in mixed currencies** in readiness value weights and exposure (USD supplier, CRC tenant): expected conversion at the stored FX rate, and a lower-bound marker (never a drop) when no rate exists. Test in Task 30 (`test_exposure_converts_supplier_currency`).
5. **A failure in the middle of an apply** (DB error on chunk 2 of 3): expected nothing half-applied — before-images restore chunk 1, load `failed`, and the status snapshot is not served stale. Test in Task 5 (`test_failure_mid_apply_restores_before_images`).

## Rulings on spec conflicts (binding; cited by tasks as R<n>)

- **R1** Contract load jobs are leased from `data_loads` by a dedicated worker loop, not the `jobs` table (`jobs.session_id` is `NOT NULL REFERENCES sessions` and the dispatcher calls `run_training_job`). Same per-tenant fairness rule (Task 61).
- **R2** Assumption exposure is computed by `backend/contract/readiness.py` over status-snapshot rows, cached per snapshot generation, not inside `status_snapshot.refresh` (same arithmetic in `forecasting_core/policy/exposure.py`; keeps the serial hot path untouched).
- **R3** Location columns (`role`, `parent_code`, …) are created by the B0 masters schema (Task 11); behaviour is B2's (Tasks 15, 16, 41–44). The contract allows columns to land first.
- **R4** `stock_defaults` is replaced by `planning_rules` keyed by supplier **id**; `stock_defaults` is copied once by a worker backfill, then kept read-only (never dropped) for one release. Existing services keep their signatures as facades. Rollback: `backend/scripts/planning_rules_to_stock_defaults.py` writes the current rules back (supplier id → name) before a code rollback.
- **R5** Unknown stock is `inventory_stock.stock_known = FALSE` (+ `stock_unknown_reason`); `current_stock NOT NULL DEFAULT 0` stays (every reader assumes a float).
- **R6** Roadmap B5 "partitioned sales table" is the contract's parquet sales ledger (contract D4). No Postgres sales table. B5 adds incremental materialisation on top.
- **R7** Lead-time precedence: a **pinned** declared lead time > learned (≥ 3 receptions) > configured scopes > preset > system. Learned beating configured values is today's behaviour and is kept.
- **R8** Wire values: `supplier_rule` stays the API/TS value of the contract's `rule`; new values `sync`, `derived`, `preset`.
- **R9** Readiness `q`: `derived` from company data = 0.5; `derived` from an assumed input = 0 (contract §6.2's formula wins over §2.4's wording).
- **R10** σ_L system default is Wave A's `0.2·L` (`DEFAULT_LEAD_TIME_CV`), not the profiles spec's "3 d", which predates Wave A T1.
- **R11** *(controller ruling)* Presets apply only to tenants that declare a profile; a tenant without `business_profile` has no preset layer. The `distribute` base preset writes **exactly today's defaults** (L 15, σ_L 0.2·L, R 7, service level 0.95 flat, MOQ 1, holding 0.20, thresholds 0.5/3.0), so declaring `distribute` moves no number (golden test). The §6.1 ABC×XYZ matrix is a separate, admin-confirmed opt-in (`business_profile.service_matrix = "abc_xyz"`) offered on the profile preview; once on, it is a class-driven preset (unknown class → B·Y cell). Retail and manufacture presets move numbers only for tenants that declare them.
- **R12** Combining profiles (§5.4): `service_level` → max; `review_period_days` → min; every other parameter is scoped by location role (retail → store/cedis, distribute → warehouse/cedis, manufacture → plant/subcontractor); at a `cedis` the first declared profile wins and the detail names both.
- **R13** §8.2 additions to E10 in the ledger: `order_type` joins the grain; `return_reason`/`resaleable` aggregate into `qty_returned_resaleable`; `lot_code`/`serial` go to a side parquet index (recall lookup), never the grain.
- **R14** §8.2 new entities: core `price_lists` = **E24**, `size_curves` = **E33** (optional). Module entities E18, E19, E22, E23 and **E25** `customer_items`, **E26** `production_reports`, **E27** `families`, **E28** `shipment_milestones`, **E29** `otb_plan`, **E30** `seasons`, **E31** `customer_forecasts`, **E32** `customer_consumption` are specs in Wave B, registered through module manifests; their tables ship with their modules (Wave D).
- **R15** E12 lines with `order_type` `production`/`subcontract` go to a new core `production_orders` table, never to PO tables (PO screens and the ERP PO feed stay purchase-only).
- **R16** E14 `consumes_forecast` is stored as the existing `committed_demand.on_top_of_base` (= NOT consumes_forecast). No duplicate column.
- **R17** Imported receptions (E13 file/sync, ERP inbound) never move stock; stock truth is E11 / stock sync. In-app receptions are unchanged.
- **R18** Learned demand shares apply only when the tenant has declared no `warehouses.demand_share` at all.
- **R19** v1 endpoints always run their v1 adapter; v2 detection only labels the response (`contract.v1.v2_detected`). The v2 path is `/contract/v2/loads`. *Deviation from contract §8.1* (which routes a detected v2 file to the v2 path), kept so v1 response shapes never change.
- **R20** New ask code `contract.ask.primary_supplier` (E06 "several suppliers and none primary → ask" has no code in contract §5.3).
- **R21** `holding_cost_pct` is wired, not removed: supplier/category/global rule > session `business_cfg` > preset > 0.20.
- **R22** The `service_level` request parameter keeps today's meaning (applies only where the cascade reaches system; source stays `default`). The selectable company preference is the global `service_level` rule (Task 39).
- **R23** Profile changes are admin-only, like module switches.
- **R24** *(controller ruling)* Existing tenants keep today's training behaviour (`training_budget = off`) unless an admin opts in; `auto` is the default only for tenants created after Task 58 merges (stored in `tenants.settings.training_budget_default`). A stored `models_cfg` without the key means the tenant default.
- **R25** Sales-sync profiles keep their stored `window_days`; 35 is the default for new profiles. The DB CHECK widens to 1..400 (existing rows with 1..6 stay valid); the API accepts 7..400 for new values.
- **R26** Module routers move into `backend/modules/<key>/api.py` and are mounted from manifests, so core never imports a module (Task 45).
- **R27** Scope of WP13–WP16 in this wave: core appliers (E04, E16, E17, E20, E21, production orders, supplier import fields, E12 shipment refs) and the manifest mechanism ship here; module tables (E18, E19, E22, E23), supersession history stitching (C6) and promo features (C3) ship with their waves. B3 ships the Protocols, the wrapping of existing demand/supply and the counted-once mechanism; dependent-BOM and child-location demand implementations are Wave C-int / D1a.
- **R28** *(controller ruling, amends contract E05)* Master supplier codes live in a new `suppliers.code` (+ `code_source`); `suppliers.erp_code` is the ERP vendor number, never backfilled or derived. Lookup order: `code`, `erp_code`, `name_key`.
- **R29** *(controller ruling, amends contract §8.1)* **Sales lineage.** A dataset materialises only from the sources bound to it in `dataset_sources` (`legacy:<dataset_id>`, `dataset:<dataset_id>`, and channel sources the person linked to it). Inside a lineage, each bucket `(date, location)` takes its rows from the **latest applied load whose window covers it** (window replace across the lineage, not per source), after dedupe by `(document_ref, line_ref)` where present; rows within one load sum. So re-uploading identical history is idempotent, and two datasets never sum into each other. Legacy import covers **every** dataset (worker backfill), not only the active session's.
- **R30** *(controller ruling, amends contract §7)* Bundles, the entity picker and templates list only entities the tenant can load: entities with a registered applier, core or of an enabled module. Wave B bundles are core-only; E33 `size_curves` stays hidden until its applier exists. ZIP bundle upload ships in Wave B (Task 10a).
- **R31** Load state machine: `received → staging → {validated, awaiting_answers, failed}`; `validated → {ready, awaiting_answers, failed}` (applier preview brakes run here); `ready → applying` (enqueued, worker applies); `applying → {applied, failed}`; `applied → undoing → {undone, failed}`. Recurring feeds (`source_id` prefixes `sync:`, `sql:`, `email:`, `drop:`) with a fully answered recipe and no tripped brake go `ready → applying` without a person (contract §5.6).
- **R32** Supplier→location lanes reuse `transfer_lanes` with `from_type = 'supplier'`; `from_warehouse` holds the supplier `code` in that case. Uniqueness becomes `(tenant_id, from_type, from_warehouse, to_warehouse)`.
- **R33** Stock buckets (`quality_hold_qty`, `reserved_qty`, `consigned_in_qty`, `owner`) are current-state columns on `inventory_stock`, written by the E11 applier for the latest `as_of`; `inventory_snapshots` keeps their history. Availability arithmetic lives in `forecasting_core/policy/availability.py`.
- **R34** The lane lead time and its σ are planning parameters resolved by `ParamResolver` (`lane_lead_time_days`, `lane_lead_time_std_days`: lane value > location_role rule > preset > system 1 day / 0, labelled `default`), so retail presets reach them.
- **R35** Segment alias: profiles-spec §5.5 `beverages` maps to `food_beverage`.

---

## Execution map

**Lanes** — tasks in one lane never run concurrently; merge in the order listed.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| MIG | `backend/db/migrations.py` | 1 → 45 |
| SVC | `backend/inventory/service.py` (+ `setup_gaps_service.py`, `optimizer_service.py`, `signal_thresholds.py`, `service_target.py` when a SVC task touches them) | 2 → 2b → 12a → 33 → 36 → 37 → 38 → 40 → 43 → 44 → 46 → 50 → 54 → 56 → 57 → 63 |
| RUN | `backend/workers/runner.py` | 17 → 53 → 58 → 59 → 60 |
| PIPE | `backend/contract/{loads,staging,questions,jobs}.py`, `dataframes/contract_stage.py` | 5 → 6 → 7 → 8 → 8a → 10a → 47 → 61 |
| CAPI | `backend/api/v1/data_contract.py` | 5 → 10 → 10a → 30 |
| RES | `backend/planning/resolver.py` | 35 → 37 → 42 → 43 → 48 |
| INV-API | `backend/api/v1/inventory.py` | 25 → 26 → 57 → 55 |
| LOC | `backend/api/v1/locations.py`, `warehouse_service.py`, `transfer_lane_service.py` | 3 → 15 → 16 |
| WRK | `backend/workers/worker.py` | 6 → 12 |

**Dependencies** (a task is ready when these are merged and its lanes are free):

| # | Task | Eff | Depends on |
|---|---|---|---|
| 1 | B-00 scaffolding | S | Wave A T1–T10 |
| 2 | B1-00 planning clock (Python + DB) | S | 1 |
| 2b | B1-01 golden characterisation | M | 2 |
| 3 | B0-01 formats, normalise_key | S | 1 |
| 4 | B0-02 entity registry, aliases | M | 3 |
| 5 | B0-03 load model + API | M | 1, 4 |
| 6 | B0-04 streamed upload, sniff, async worker | M | 5 |
| 7 | B0-05 chunked staging, validation, rejected file | M | 6 |
| 8 | B0-06 questions, recipes | M | 7 |
| 8a | B0-06a preview brakes, ready, recurring auto-apply | S | 8 |
| 9 | B0-07 `/implementacion` loads UI | M | 8a |
| 10 | B0-08 templates, bundles (core) | M | 4, 5, 7 |
| 10a | B0-08a ZIP implementation batch | M | 8a, 10 |
| 11 | B0-09 masters schema | M | 1 |
| 12 | B0-10 backfill runner, backfills, items dual-write | M | 5, 6, 11 |
| 12a | B0-INT0 status honours unknown stock and closed lines; reverse item write | M | 2b, 12 |
| 13 | B0-11 appliers E01/E02/E09/E24 | M | 8a, 12 |
| 14 | B0-12 appliers E05/E06/E07/E08 | M | 8a, 12a, 13 |
| 15 | B2-01 locations, E03/E04 | M | 3, 8a, 11 |
| 16 | B2-02 lanes, E16 | S | 12, 14, 15 |
| 17 | B0-13 E11 inventory snapshots | M | 12a, 13, 15 |
| 18 | B0-14 sales ledger write path | M | 8a |
| 19 | B0-15 E10 applier, flows, lineage, materialisation | M | 15, 18 |
| 20 | B0-16 ledger behind every append + legacy import | M | 12, 19 |
| 20a | B0-29 demand-flow settings, returns policy, assumptions removed | S | 14, 17, 20, 21 |
| 21 | B0-17 E12 supply orders | M | 12a, 14, 15 |
| 22 | B0-18 E13 receptions | M | 21 |
| 23 | B0-19 E14 + E15 | M | 13, 21 |
| 24 | B0-20 E17 + E20 + E21 | M | 13, 15 |
| 25 | B0-21 v1 adapters: masters/stock | M | 14, 17 |
| 26 | B0-22 v1 adapters: transactions | M | 19, 21, 23, 25 |
| 27 | B0-23 feed parity: inventory_sync | M | 12a, 17 |
| 28 | B0-24 feed parity: sales_sync/email/file drop | M | 20 |
| 29 | B0-25 readiness + exposure maths (FC) | M | 1, 4 |
| 30 | B0-26 readiness backend, checklist, go-live | M | 10, 21, 29, 34, 38 |
| 31 | B0-27 assumption UX | M | 9, 30 |
| 32 | B0-28 docs + demo v2 | M | 10a, 13–24, 31 |
| 33 | B1-02 policy maths → FC | M | 2b |
| 34 | B1-03 planning_rules store + facades | M | 2b, 12, 33 |
| 35 | B1-04 ParamResolver | M | 3, 34 |
| 36 | B1-05 resolver wired into status | M | 33, 35 |
| 37 | B1-06 new inputs (E06, pins, scopes, holding cost) | M | 11, 36 |
| 38 | B1-07 slim service.py, persist row inputs | M | 37 |
| 39 | B1-08 rules routes + UI | M | 35 |
| 40 | B0-INT contract data in status | M | 17, 20a, 21, 24, 38 |
| 41 | B2-03 supply type + learned shares | M | 15, 19 |
| 42 | B2-06 calendars → policy | S | 15, 16, 21, 37 |
| 43 | B2-04 status: shares, supply type, lanes via resolver | M | 16, 40, 41, 42 |
| 44 | B2-05 status: buckets, capabilities, intercompany | M | 17, 23, 43 |
| 45 | B3-01 Protocols + ModuleManifest | M | 1 |
| 46 | B3-02 core sources through the registry | M | 44, 45 |
| 47 | B3-03 module entities via manifest | S | 10a, 45 |
| 48 | B4-01 profile + presets layer | M | 15, 42, 43 |
| 49 | B4-02 profile preview/apply/confirm | S | 48 |
| 50 | B4-03 class pre-pass | S | 46, 48 |
| 51 | B4-04 onboarding, vocabulary, KPI sets | M | 49 |
| 52 | B4-05 role + approval templates | S | 1 |
| 53 | B5-01 forecast_series + dual write | M | 1, 17 |
| 54 | B5-02 status reads forecast_series | M | 50, 53 |
| 55 | B5-03 other forecast consumers | M | 30, 37, 57 |
| 56 | B5-04 incremental snapshot | M | 54 |
| 57 | B5-05 per-warehouse snapshot | M | 26, 56 |
| 58 | B5-06 training budget ABC/XYZ | M | 53 |
| 59 | B5-07 incremental materialisation | M | 20, 58 |
| 60 | B5-08 vectorised history | S | 59 |
| 61 | B5-09 fair queues | S | 47 |
| 62 | B6-01 ERP receptions + PO status in | M | 22 |
| 63 | B6-02 auto-close, double-count guard | M | 57, 62 |
| 64 | B6-03 invoice-learned cost + FX | S | 13, 14 |
| 65 | B6-04 OTIF | S | 21, 62 |
| 66 | Wave close | S | all |

**Critical path:** 1 → 2 → 2b → 12a → 33 → 36 → 37 → 38 → 40 → 43 → 44 → 46 → 50 → 54 → 56 → 57 → 63 → 66. B0 (3–32) runs alongside from day one; 12a is early in the SVC lane so unknown stock and closed lines are honoured before any applier can create them.

---

## Task 1: B-00 Wave B scaffolding

**Lane:** MIG · **Effort:** S · **Goal:** every new package and migration module exists and is registered once, so later tasks never edit `backend/db/migrations.py`; the status snapshot invalidates when policy code, lanes, BOMs or module switches change, and non-table state has one way to invalidate it.

**Files:**
- Create (docstring only): `backend/contract/__init__.py`, `backend/planning/__init__.py`, `backend/profiles/__init__.py`, `backend/forecast_store/__init__.py`, `ForecastingCore/forecasting_core/contract/__init__.py`, `ForecastingCore/forecasting_core/policy/__init__.py`.
- Create migration modules, each `MIGRATIONS: list[tuple[str, str]] = []` and `STATUS_INPUT_TABLES: tuple[str, ...] = ()`: `backend/contract/migrations.py`, `backend/inventory/masters_v2_migrations.py`, `backend/inventory/snapshots_v2_migrations.py`, `backend/inventory/documents_v2_migrations.py`, `backend/inventory/receptions_v2_migrations.py`, `backend/inventory/orders_v2_migrations.py`, `backend/inventory/bom_promo_v2_migrations.py`, `backend/planning/migrations.py` (here `STATUS_INPUT_TABLES = ("transfer_lanes", "bom_items", "tenant_modules")` — existing tables the status path reads or will read, with no watcher today), `backend/planning/shares_migrations.py`, `backend/forecast_store/migrations.py`, `backend/inventory/cost_learning_migrations.py`, `backend/inventory/masters_v2_backfill_migrations.py`, `backend/contract/ledger_migrations.py`, `backend/inventory/status_snapshot_v2_migrations.py`.
- Modify `backend/db/migrations.py`: register after `_PROMOTIONS`, in this order: contract, masters_v2, snapshots_v2, documents_v2, receptions_v2, orders_v2, bom_promo_v2, planning, planning shares, forecast_store, cost_learning, masters_v2_backfill, contract ledger. `STATUS_INPUT_TABLES = <existing tuple> + <each module's STATUS_INPUT_TABLES>`. Register `status_snapshot_v2` after the status-snapshot trigger block.
- Modify `backend/inventory/defaults.py`: `SOURCE_SYNC = "sync"`, `SOURCE_DERIVED = "derived"`, `SOURCE_PRESET = "preset"`, `ASSUMED_SOURCES = frozenset({SOURCE_PRESET, SOURCE_DEFAULT})`; append the three to `VALUE_SOURCES` (existing five keep their order).
- Modify `backend/inventory/status_snapshot.py`: `code_hash()` also hashes every `*.py` under `backend/planning/` and under the `forecasting_core.policy` package (located with `importlib.util.find_spec("forecasting_core.policy").submodule_search_locations`), sorted by relative path; new `bump(tenant_id: str, reason: str, *, conn=None) -> None` inserting one `status_input_bumps` row (same shape the trigger writes) inside the caller's transaction.
- Modify `Frontend/src/lib/api.ts` (the value-source union gains `'sync' | 'derived' | 'preset'`), `Frontend/src/i18n/translations.ts`.
- Test: `backend/tests/test_wave_b_scaffolding.py`.

**i18n:** `provenance.sync` "Sincronizado con tu sistema", `provenance.derived` "Calculado de tus datos", `provenance.preset` "Supuesto del perfil".

- [ ] **1. Failing tests:** `test_wave_b_modules_registered_in_order` (inspect `backend.db.migrations._MIGRATIONS` names directly: each new module's names appear after the last promotions migration and before `create_status_inputs_bump_fn`; status_snapshot_v2 names after the trigger block — no monkeypatching, the lists are concatenated at import), `test_run_all_twice_on_fresh_db`, `test_lane_bom_and_module_switch_bump_status` (insert into `transfer_lanes`, `bom_items`, `tenant_modules` → a `status_input_bumps` row per statement for that tenant), `test_bump_helper_makes_snapshot_stale` (`ensure_fresh` after `bump` recomputes), `test_code_hash_covers_planning_and_policy` (add a temp `.py` under a monkeypatched planning dir, reset `_code_hash_cache`, hash differs), `test_value_sources_prefix_unchanged` (`VALUE_SOURCES[:5] == ("user","file","supplier_rule","learned","default")`), `test_wave_a_baseline_present` (`from backend.inventory.defaults import DEFAULT_LEAD_TIME_CV` — fails if Wave A T1 is missing).
- [ ] **2. Run** `BT tests/test_wave_b_scaffolding.py` → FAIL.
- [ ] **3. Implement** the files above.
- [ ] **4. Run** `BT tests/test_wave_b_scaffolding.py tests/test_status_snapshot.py tests/test_lead_time_provenance.py` + `TSC` → PASS.
- [ ] **5. Commit** `chore(planning): scaffold wave B packages and migration modules`.

## Task 2: B1-00 Planning clock (Python and database)

**Lane:** SVC · **Effort:** S · **Goal:** one clock for the whole status computation, so a test can freeze both the Python date and the dates the SQL compares against, and golden numbers do not drift from one calendar day to the next.

**Files:** Create `backend/planning/clock.py`; Modify `backend/inventory/service.py`, `backend/inventory/supplier_service.py`, `backend/inventory/lot_service.py`, and every other module on the status call graph that reads the date (`status_snapshot`, `lead_time_stats`, `shelf_life_math`, `committed_demand_service`, `forecast_adjustment_service`, `reception_service` — grep `date.today()`, `datetime.now(`, `CURRENT_DATE`, `NOW()` along the call graph of `_compute_inventory_status`, `get_inventory_status_by_warehouse`, `generate_recommendations`, `get_morning_briefing`, `build_explanation`, `optimizer_service.build_optimization_input`, `price_break_service.evaluate_cart`, `purchase_plan_service.plan`; list every changed site in the commit body). Test `backend/tests/test_planning_clock.py`.

**Interfaces (produces):** `today() -> date`; `now() -> datetime` (tz-aware UTC); `frozen(as_of: date) -> ContextManager` (a `contextvars.ContextVar`; `now()` returns `as_of` at 12:00 UTC while frozen); outside `frozen`, `today()`/`now()` equal `date.today()`/`datetime.now(timezone.utc)`.

**Behaviour:** reads only — writes (`created_at DEFAULT NOW()`, `sent_at = NOW()`) keep the real clock. The three database-clock sites on the status path become parameters fed from the clock:
- `supplier_service` learned review period: `COALESCE(l.sent_at, l.generated_at) >= NOW() - lookback` → `>= %(now)s - lookback`;
- `service.py` upcoming-events queries (both `CURRENT_DATE` comparisons on event `start_date`/`end_date`) → `%(today)s`;
- `lot_service` expiring lots `expiry_date <= CURRENT_DATE + n` → `%(today)s + n`.
No number changes today (the clock equals the real date outside tests).

- [ ] **1. Failing tests:** `test_frozen_clock_moves_python_and_sql` (frozen at 2027-03-01: a lot expiring 2027-03-04 counts as expiring within 5 days, an event starting 2027-03-02 is upcoming, a PO sent 2027-02-10 is inside a 30-day review-period lookback — each asserted through the public function that reads it), `test_unfrozen_clock_is_real_today`, `test_no_raw_clock_on_status_path` (AST/grep over the modules listed in the commit body: no `date.today()`, `datetime.now(`, `CURRENT_DATE`, `NOW()` in read queries).
- [ ] **2. Run** `BT tests/test_planning_clock.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** `BT tests/test_planning_clock.py tests/test_status_snapshot.py tests/test_lot*.py tests/test_review_period*.py tests/test_math_audit_2026_10_01.py` → PASS.
- [ ] **5. Commit** `refactor(planning): one clock for the status computation, SQL included`.

## Task 2b: B1-01 Golden characterisation suite

**Lane:** SVC · **Effort:** M · **Goal:** freeze every number the semáforo and its neighbours produce today (post-Wave-A, after T10), so each later refactor proves it moved nothing.

**Files:** Create `backend/tests/golden/{__init__.py, fixtures.py, capture.py, test_golden_semaforo.py, ALLOWED_NEW_FIELDS.json}`, `backend/tests/golden/data/{F1_mono,F2_multi,F3_fillrate_weekly,F4_everything_else,R1_random200}.json`.

**Interfaces (produces):**
- `GOLDEN_TODAY = date(2026, 12, 14)`. Every seed date is written relative to the frozen day (`clock.today() + timedelta(days=n)`), and the capture runs inside `clock.frozen(day)`.
- `backdate(table: str, where: dict, **timestamps)` — test-only helper; UPDATEs only whitelisted timestamp columns (`generated_at`, `sent_at`, `received_at`, `recorded_at`, `created_at`, `updated_at`); raises on any other column.
- `seed_golden_tenant(name: Literal["F1_mono","F2_multi","F3_fillrate_weekly","F4_everything_else","R1_random200"], day: date) -> GoldenTenant(tenant_id, session_id, user_id)` — seeds through public service functions (names as they exist post-Wave-A; e.g. `service.upsert_stock`, `supplier_service.create_supplier`, `stock_defaults_service.set_stock_default`, `signal_thresholds.set_signal_thresholds`, `service_target.set_service_target`, `reception_service.receive_po`, `session_store.set_forecasts`) plus `backdate`. The planning session is made COMPLETED the way the `completed_session` fixture in `backend/tests/conftest.py` does it.
- Forecast curves: half of each fixture's SKUs constant, half `base·(1 + 0.004·t)·(1 + 0.25·sin(2πt/7))` (ramp + weekly season), `lower/upper = value ∓ 1.645·σ`, 90 steps, written with `session_store.set_forecasts`.
- `input_digest(t) -> dict` — the seeded inputs, normalised (rows per table, sorted, volatile columns dropped), compared in GOLD so a facade bug in a seeding function cannot shift inputs and outputs together.
- `capture_outputs(t: GoldenTenant) -> dict` with keys:
  - `status` (`get_inventory_status`), `status_cached` (`status_snapshot.ensure_fresh` then `read_status`), `status_by_warehouse`;
  - `recommendations` (`generate_recommendations`), `briefing` (`get_morning_briefing`), `purchase_plan` (`purchase_plan_service.plan`);
  - `alert_candidates` — the filter `run_daily_inventory_alerts` applies (rows of `_compute_inventory_status` with signal `PEDIR_YA`/`PEDIR_PRONTO`, same order), reproduced in `capture.py` with a docstring pointing at the inline code; Task 38 replaces it with the extracted function;
  - `explanations` (`build_explanation` for 6 named SKUs per fixture: every value and source it shows);
  - `optimizer` (`optimizer_service.build_optimization_input` + `solve` + `serialize_optimization_result`), `price_breaks` (`price_break_service.evaluate_cart` for the fixture cart);
  - `setup_gaps` (`setup_gaps_service`'s public summary), `service_level_suggestions` (`service_level_classes` suggestions), `what_if` (`scenarios/service.py`'s public run for one fixed scenario per fixture).
- `python -m tests.golden.capture --write` (from `backend/`) rewrites `data/*.json` and stores `meta: {wave_a_merge_sha, captured_on}`; without `--write` prints a diff summary.

**Fixture content** (numbers are the implementer's; every scenario must be present):
- F1 mono (one warehouse, daily, cycle target): no supplier; supplier with 4 receptions (learned L and σ_L); supplier card L=12 declared, σ_L empty (Wave A 0.2·L default); supplier rule MOQ 100 + `case_pack` 24; category rule service level 0.98; tenant thresholds 0.4/2.5; the float-noise case (need 0.1·3·160 → 48 with case 24); `min_stock` above SS; open PO inside L+R and one beyond; committed demand 40 due in 5 days; declared event ×1.5 overlapping the lead time (Wave A T9 window); intermittent SKU with a measured risk band (`method="lead_time_sums"`); zero demand + zero stock (OK override); zero demand + stock (SOBRESTOCK).
- F2 multi: warehouses `principal`, `norte`, `sur`; `demand_share` principal 0.6, norte 0.4, sur unset; lane principal→norte 2 days cost 5, principal→sur unconfigured; 50 units in transit principal→norte; per-warehouse stocks producing one network transfer proposal; a supplier whose review period is learned from ≥ 3 orders (PO timestamps set with `backdate`); lots in two warehouses.
- F3 fill rate + weekly: `service_target = fill_rate`, period `weekly`; Wave A T8 lot case (stock 300, 250 expiring in 5 days, d=10, L=7, R=7 → PEDIR_PRONTO 59).
- F4 everything else: monthly period; forecast adjustments and a consensus version; a planned promotion; committed demand with `on_top_of_base = false`; the request `service_level` override; the signal-threshold preview `patch` path; category and global rules for lead time and MOQ; Wave A T8 rejected-approval and lower-confirmation POs; a supplier rule for a supplier with no card (stock rows naming it in free text); price breaks for one supplier.
- R1 random200: 200 SKUs, 12 suppliers, 3 warehouses, seeded `random.Random(20261214)`, demand spread so ABC/XYZ boundaries are crossed.

**Comparison rules** (`test_golden_semaforo.py`): drop `VOLATILE_KEYS = {"updated_at", "computed_at", "generated_at", "id"}` (extend only with clock-independent volatile keys, listed in the docstring); `history`/`sparkline` compared as `(len, round(sum, 6))`; every ISO date in outputs normalised to `D+n` relative to the frozen day; same row order; same keys (a key absent from golden fails; a new key fails unless in `ALLOWED_NEW_FIELDS.json`); numbers `abs(a-b) <= 1e-6`; everything else `==`.

- [ ] **1. Failing tests:** `test_golden_matches[F1_mono|F2_multi|F3_fillrate_weekly|F4_everything_else|R1_random200]`, `test_inputs_digest_matches[...]`, `test_capture_is_deterministic` (two captures of one seeded tenant are equal), `test_golden_stable_under_date_change` (seed and capture at `GOLDEN_TODAY` and again on a fresh tenant at `GOLDEN_TODAY + 30 days`, crossing a month end → normalised outputs equal), `test_f3_lot_scenario_reads_pedir_pronto_59`, `test_meta_records_wave_a_sha`.
- [ ] **2. Run** `BT tests/golden` → FAIL (no data files).
- [ ] **3. Implement** fixtures and capture; run `capture --write` on the branch as merged (after Wave A T10).
- [ ] **4. Run** `BT tests/golden` twice → PASS both times.
- [ ] **5. Commit** `test(planning): golden characterisation of every semáforo number` (body: row counts per fixture, Wave A SHA).

## Task 3: B0-01 Formats and normalise_key (ForecastingCore)

**Lane:** LOC · **Effort:** S · **Goal:** one parser for every LatAm number/date/pct/bool/weekday format and one key normaliser for the whole product (contract §2.2, §2.3).

**Files:** Create `ForecastingCore/forecasting_core/contract/{issues.py, formats.py}`; Modify the name-normalisation helper Wave A T1/T7 introduced (locate with `grep -rn "def normali" backend/inventory backend/utils`; it lives next to `warehouse_service.resolve_canonical_name`) so it delegates to `normalise_key(..., "name")` with an unchanged signature; tests `ForecastingCore/tests/test_contract_formats.py`, `backend/tests/test_key_normaliser_parity.py` (the backend helper and `normalise_key` agree on the 200-name corpus `backend/tests/fixtures/name_key_corpus.json`, created here; Task 12 adds the SQL function to the same parity test).

**Interfaces (produces):**
- `issues.py`: `@dataclass(frozen=True) Issue(code: str, severity: Literal["block","ask","warn","info"], params: dict, column: str | None = None, lines: tuple[int, ...] = ())`; `class FormatError(ValueError)` with `.code: str`, `.params: dict`.
- `formats.py`: `parse_number(raw, *, decimal: Literal["auto","comma","dot"] = "auto") -> float | None`; `detect_number_format(values: Sequence[str]) -> NumberFormat(decimal: str | None, ask: str | None)` (`ask` ∈ `contract.ask.decimal_separator`, `contract.ask.dot_thousands`); `parse_date(raw, *, order: Literal["auto","dmy","mdy","ymd"] = "auto", tz: str | None = None) -> date | None`; `detect_date_format(values) -> DateFormat(order: str | None, ask: str | None)` (`contract.ask.date_order`, `contract.ask.excel_serial`); `parse_pct(raw, *, column_has_values_above_one: bool | None = None) -> float | None`; `parse_bool(raw) -> bool | None`; `parse_weekdays(raw) -> int` (bit `iso_weekday-1`); `weekdays_from_mask(mask: int) -> list[int]`; `normalise_key(s: str | None, kind: Literal["code","name"] = "code") -> str`; constants `CURRENCY_SYMBOLS`, `LEGAL_SUFFIXES = ("s.a. de c.v.", "s.a.", "sa", "sas", "ltda", "s.r.l.", "srl", "cia", "inc")`.

**Behaviour:** codes: clean invisible chars (`\u200b`, `\ufeff`, NBSP→space), NFC, strip, collapse spaces, casefold, strip accents; names additionally drop punctuation and trailing legal suffixes. Unparseable → `FormatError("contract.row.invalid_number" | "contract.row.invalid_date", {...})`.

- [ ] **1. Failing tests** (table-driven):
```python
@pytest.mark.parametrize("raw,expected", [
    ("1234.56", 1234.56), ("1234,56", 1234.56), ("1.234,56", 1234.56), ("1,234.56", 1234.56),
    ("1 234,56", 1234.56), ("1\u00a0234,56", 1234.56), ("$1,234.56", 1234.56), ("₡1.234,56", 1234.56),
    ("S/ 12,5", 12.5), ("RD$ 10", 10.0), ("-5", -5.0), ("(5)", -5.0), ("5-", -5.0), ("", None)])
def test_parse_number(raw, expected): assert parse_number(raw) == expected
def test_dot_thousands_is_a_question(): assert detect_number_format(["1.250", "2.500", "3.750"]).ask == "contract.ask.dot_thousands"
def test_words_are_not_numbers():
    with pytest.raises(FormatError) as e: parse_number("12 cajas")
    assert e.value.code == "contract.row.invalid_number"
@pytest.mark.parametrize("raw,order", [("2026-11-30","auto"),("30/11/2026","dmy"),("30-11-2026","dmy"),
    ("30.11.2026","dmy"),("20261130","auto"),("11/30/2026","mdy"),(46356,"auto")])
def test_parse_date(raw, order): assert parse_date(raw, order=order) == date(2026, 11, 30)
def test_all_days_le_12_ask_order(): assert detect_date_format(["01/02/2026","03/04/2026"]).ask == "contract.ask.date_order"
def test_datetime_truncates_to_tenant_local_date():
    assert parse_date("2026-12-01T05:30:00Z", tz="America/Costa_Rica") == date(2026, 11, 30)
@pytest.mark.parametrize("raw,ctx,exp", [("15%",None,0.15),("15",None,0.15),("0.15",False,0.15)])
def test_parse_pct(raw, ctx, exp): assert parse_pct(raw, column_has_values_above_one=ctx) == pytest.approx(exp)
@pytest.mark.parametrize("raw", ["lun,jue","L J","lunes y jueves","1,4","mon,thu"])
def test_weekdays(raw): assert parse_weekdays(raw) == 0b0001001
@pytest.mark.parametrize("raw,exp", [("sí",True),("x",True),("verdadero",True),("no",False),("falso",False),("",None)])
def test_bool(raw, exp): assert parse_bool(raw) is exp
def test_name_keys_match():
    assert normalise_key("  Granos del Valle S.A. ", "name") == normalise_key("granos del valle sa", "name") == "granos del valle"
    assert normalise_key("Distribuidora Pérez ", "name") == normalise_key("distribuidora perez", "name")
def test_code_key(): assert normalise_key(" 00123\u200b") == "00123" and normalise_key("AbC-1") == "abc-1"
```
- [ ] **2. Run** `ET` (file) → FAIL.
- [ ] **3. Implement** `issues.py`, `formats.py`.
- [ ] **4. Run** full `ET`; `BT tests/test_key_normaliser_parity.py` + every existing `tests/test_*warehouse*.py` + `GOLD` → PASS (golden unchanged: the delegation must not change any match).
- [ ] **5. Commit** `feat(contract): LatAm format parsers and one key normaliser`.

## Task 4: B0-02 Entity registry and aliases

**Lane:** — · **Effort:** M · **Goal:** the 23 contract entities plus the profiles-spec §8.2 additions as data, with stable ids, Spanish headers and every v1 alias (contract WP1).

**Files:** Create `ForecastingCore/forecasting_core/contract/{entities.py, entities_modules.py, aliases.py}`; tests `ForecastingCore/tests/test_contract_entities.py`, `backend/tests/test_contract_v1_aliases.py`, fixture `backend/tests/fixtures/v1_aliases.json`. Modify `backend/utils/stock_import.py` (`parse_number`, `has_decimal_comma`, `dot_is_ambiguous` delegate to `formats`, same signatures/results), `backend/inventory/bulk_import.py` (`_SUPPLIER_ALIASES`, `_PO_ALIASES` derived from E05/E12 aliases; every old alias kept).

**Interfaces (produces):**
- `@dataclass(frozen=True) ColumnSpec(id: str, es: str, type: str, levels: dict[str, str], aliases: tuple[str, ...] = (), feeds: tuple[str, ...] = (), enum: tuple[str, ...] = (), enum_aliases: Mapping[str, str] = {}, minimum: float | None = None, maximum: float | None = None, default_source: str | None = None)` — `levels` keys `D`,`R`,`M`, values `K`,`R`,`r`,`o`,`-`.
- `@dataclass(frozen=True) EntitySpec(id: str, number: int, es: str, key: tuple[str, ...], mode: str, columns: tuple[ColumnSpec, ...], modules: tuple[str, ...] = (), parent_key: tuple[str, ...] = ())` (`modules=()` = core).
- `ENTITIES: dict[str, EntitySpec]` (21 core: E01–E17, E20, E21, E24 `price_lists`, E33 `size_curves`), `MODULE_ENTITY_SPECS: dict[str, EntitySpec]` (12: E18 plant, E19 plant, E22 retail, E23 distributor, E25 `customer_items` distributor, E26 `production_reports` plant, E27 `families` plant, E28 `shipment_milestones` distributor, E29 `otb_plan` retail+distributor, E30 `seasons` distributor, E31 `customer_forecasts` plant, E32 `customer_consumption` distributor) — R14.
- `get_entity(entity_id: str) -> EntitySpec`; `level_for(entity_id, column_id, profiles: Sequence[str]) -> str` (strongest of `K > R > r > o > -`).
- `aliases.py`: `resolve_headers(headers: Sequence[str], entity: EntitySpec) -> HeaderResolution(mapping: dict[int, str], ignored: list[str], issues: list[Issue], missing_required: list[str])` — exact `id`/`es` first, then aliases in registry order (accent/case-blind), `_`-prefixed headers ignored silently; any other unmapped header → `ignored` + info `contract.column.ignored` (`column`); an alias hitting two columns → `contract.column.mapped_twice` (ask); `detect_entity(headers) -> tuple[str | None, float]` (share of exact `id`/`es` matches; v2 when ≥ 0.8).

**Behaviour:** every column of contract §3 E01–E23 with levels/feeds/defaults as written, plus §8.2: E01 `temp_class, hazmat_class, sanitary_reg_no, sanitary_reg_valid_to, controlled_class, substitution_group, receipt_mrsl_days, style_code, attr_size, attr_colour, season_code, mfg_strategy, returnable`; E02 `kind, nominal_weight, min_weight, max_weight`; E03 roles `customer_site, subcontractor, in_transit` + `temp_classes, capacity_by_class, gln`; E05 `credit_limit, rtv_allowed, rtv_window_days, rtv_restocking_fee_pct, container_types`; E06 `priority, share_pct` (spec's `split_pct` = contract's `share_pct`; contract naming wins); E07 `discount_pct, deal_valid_from, deal_valid_to`; E08 `backroom_max_qty, inspection_days, lot_sizing_rule, poq_periods, batch_fixed_qty, mto`; E09 `credit_limit, credit_status, mrsl_days, mrsl_pct, price_list`; E10 `return_reason, resaleable, lot_code, serial, order_type`; E11 `lot_status, owner, potency_pct, weight`; E13 `weight`; E17 `line_type, output_share, potency_adjusted, attr_size`; E21 `type` (`replace`, `interchange`).

- [ ] **1. Failing tests:** FC — `test_core_and_module_entity_counts` (21 / 12), `test_every_entity_key_column_is_K_for_all_profiles`, `test_level_for_combined_profiles` (`level_for("locations","role",["distribute"]) == "r"`, with `["distribute","retail"]` → `"R"`), `test_detect_entity_on_spec_samples` (`01_productos` header → `("items", 1.0)`; `10_ventas` → `("sales", 1.0)`), `test_alias_hitting_two_columns_asks`, `test_underscore_helper_columns_ignored`. Backend — snapshot the current alias tables of `stock_import._ALIASES`, `bulk_import._SUPPLIER_ALIASES`, `bulk_import._PO_ALIASES` and the profiler's canonical hints into `v1_aliases.json` **before** changing code, then `test_every_v1_alias_resolves_to_the_same_field`, `test_stock_import_parsers_unchanged` (`parse_number`/`dot_is_ambiguous` outputs on a 30-value corpus equal the pre-change outputs captured in the fixture).
- [ ] **2. Run** `ET` (files) and `BT tests/test_contract_v1_aliases.py` → FAIL.
- [ ] **3. Implement** registry, aliases, delegations.
- [ ] **4. Run** full `ET`; `BT tests/test_contract_v1_aliases.py` + every existing `tests/test_*import*.py` → PASS.
- [ ] **5. Commit** `feat(contract): v2 entity registry with every v1 alias kept`.

## Task 5: B0-03 Load model and API

**Lanes:** PIPE, CAPI · **Effort:** M · **Goal:** every ingestion is a `data_loads` row with a status machine, recipe, issues, before-images, idempotency and undo (contract §4.1, §4.9, WP2).

**Files:** `backend/contract/migrations.py` (tables), Create `backend/contract/{loads.py, appliers.py, recipes.py, manifest.py}`, `backend/api/v1/data_contract.py`; Modify `backend/main.py`, `backend/api/public_surface.py` (`"data-contract"` in `EXPOSED_TAGS`), `backend/mcp/operations.py` (`DESTRUCTIVE_WRITES` += apply, undo); regenerate public-api/mcp json. Test `backend/tests/test_contract_loads.py`.

**Tables:** `data_loads(id TEXT PK, tenant_id FK tenants ON DELETE CASCADE, source_id TEXT NOT NULL, entity TEXT, contract_version TEXT NOT NULL DEFAULT '2.0', mode TEXT, scope JSONB, recipe_id TEXT, recipe_revision INT, answers JSONB NOT NULL DEFAULT '{}', manifest JSONB NOT NULL DEFAULT '{}', status TEXT NOT NULL, counts JSONB, file_sha256 TEXT, file_path TEXT, no_changes_of TEXT, created_by TEXT, created_at, updated_at, applied_at, undone_at, lease_owner TEXT, lease_until TIMESTAMPTZ, error TEXT)` + index `(tenant_id, source_id, entity, created_at DESC)`; `data_load_issues(id, load_id FK CASCADE, tenant_id, code, severity, params JSONB, column_id, lines INT[], created_at)`; `data_load_changes(id BIGSERIAL, load_id FK CASCADE, tenant_id, table_name, row_key JSONB, before JSONB, after JSONB, chunk INT)`; `load_recipes(id, tenant_id, source_id, entity, revision INT, mapping JSONB, transforms JSONB, answers JSONB, filters JSONB, options JSONB, header_signature TEXT, created_by, created_at, UNIQUE(tenant_id, source_id, entity, revision))`.

**Interfaces (produces):**
- `loads.py`: `LOAD_TRANSITIONS: dict[str, frozenset[str]]` per R31 (`received→{staging,failed}`, `staging→{validated,awaiting_answers,failed}`, `awaiting_answers→{answered,failed}`, `answered→{staging}`, `validated→{ready,awaiting_answers,failed}`, `ready→{applying}`, `applying→{applied,failed}`, `applied→{undoing}`, `undoing→{undone,failed}`); `create_load(tenant_id, user_id, *, source_id, entity: str | None, manifest: dict, file_path: str | None = None, file_sha256: str | None = None, rows: list[dict] | None = None) -> dict` — `rows` (JSON push, v1 adapters) are written to `storage/<tenant>/loads/<id>/raw.jsonl` (one object per line, key order normalised) and `file_sha256` is that file's sha, so idempotency works for pushed rows too; `get_load(tenant_id, load_id) -> dict | None`; `transition(tenant_id, load_id, to_status, **fields) -> dict` (raises `AppError("contract_bad_transition")`); `add_issues(load_id, issues: list[Issue])`.
- `appliers.py`: `@dataclass StagedRow(line: int, values: dict[str, Any])`; `@dataclass ApplyContext(tenant_id, user_id, load: dict, rows: Callable[[], Iterator[StagedRow]], answers: dict, profiles: tuple[str, ...], conn)`; `@dataclass ApplyCounts(rows_in=0, rows_applied=0, rows_merged=0, rows_rejected=0, rows_filtered=0)` with `check_invariant()` raising when `rows_in != applied+merged+rejected+filtered`; `@dataclass DiffSummary(new=0, updated=0, unchanged=0, deactivated=0, zeroed=0, closed=0, buckets_replaced=0, top_changed_fields: dict[str, int] = {}, money_delta: float | None = None, assumptions_removed: dict[str, int] = {}, issues: list[Issue] = [])`; `class EntityApplier(Protocol): entity: str; def preview(self, ctx) -> DiffSummary; def apply(self, ctx) -> ApplyCounts`; `register_applier(applier)`, `get_applier(entity) -> EntityApplier | None` — built-ins discovered by importing every `backend/contract/apply_*.py` module (`pkgutil.iter_modules`), so later tasks add a file and edit nothing shared; `record_change(ctx, table: str, row_key: dict, before: dict | None, after: dict | None)`; `run_apply(tenant_id, load_id, user_id) -> dict` and `run_undo(tenant_id, load_id, user_id) -> dict` (both run in the worker, never in a request); `request_apply(tenant_id, load_id, user_id) -> dict` (`ready → applying`, lease cleared) and `request_undo(...)` (`applied → undoing`); `listable_entities(tenant_id) -> list[str]` (entities with a registered applier; Task 47 adds the module filter, R30).
- `recipes.py`: `header_signature(headers: Sequence[str], sheet: str | None) -> str` (sha1 of normalised headers + sheet); `current_recipe(tenant_id, source_id, entity) -> dict | None`; `save_revision(tenant_id, source_id, entity, user_id, **parts) -> dict`.
- Routes (`/contract/v2`, tag `data-contract`): `POST /loads` (multipart `file` + optional `entity`, `source_id` (default `ui:<user_id>`), `manifest` JSON; or JSON `{entity, rows, source_id, recipe_id?}`) → `202 {load_id, status}`; `GET /loads` (paged list), `GET /loads/{id}` (load + issues + counts + preview diff); `POST /loads/{id}/answers`; `POST /loads/{id}/apply` → `202 {status: "applying"}`; `POST /loads/{id}/undo` → `202 {status: "undoing"}`; `GET /loads/{id}/rejected.{csv|xlsx}` (409 `contract_rejected_not_ready` until Task 7); `GET /entities` (`listable_entities`, with `es` name and number). Mutating routes `require_analyst_or_above`. Until Task 6 adds the worker loop, tests drive `run_apply`/`run_undo` directly.

**Behaviour:** idempotency — a load with `(tenant, source_id, entity, file_sha256, recipe_revision)` equal to an already-applied load is created directly as `applied` with `no_changes_of=<previous id>` and issue `contract.load.no_changes` (info), nothing written. `request_apply` refuses with 409 `contract_load_busy` (state unchanged) when another load of the same `(tenant, entity)` is `applying` or holds the lock; `run_apply` takes `pg_try_advisory_xact_lock(hashtext('contract_apply:'||tenant||':'||entity))` and, if not acquired, leaves the load `applying` for the next lease. `run_apply` commits per chunk of ≤ 50,000 rows, writing before-images; any exception → restore before-images of this load in reverse order, status `failed`, `error` set. Undo: only the last applied load per `(source_id, entity)`, ≤ 30 days old; refused with `contract_undo_superseded` (params: later load id) when a later applied load of the same entity has a change on the same `(table_name, row_key)`. Activity events `data_load.applied` / `data_load.undone`. No applier → 422 `contract_entity_not_supported`.

- [ ] **1. Failing tests:** `test_post_load_viewer_forbidden_and_no_row` / `test_post_load_analyst_creates_received` (DB), `test_bad_transition_refused`, `test_same_file_twice_is_no_changes`, `test_apply_without_applier_422`, `test_apply_returns_202_and_enqueues` (status `applying`, nothing written until `run_apply`), `test_json_rows_load_writes_jsonl_and_is_idempotent` (same rows twice → second load `no_changes`), `test_entities_lists_only_entities_with_appliers`, `test_concurrent_apply_same_entity_is_refused` (hold the advisory lock from a second connection → 409, DB unchanged), `test_failure_mid_apply_restores_before_images` (test-only applier writing `suppliers` rows in 3 chunks, raising on chunk 2 → suppliers table equals pre-apply, status `failed`), `test_undo_restores_and_is_refused_when_superseded`, `test_apply_and_undo_permission_pairs`, `test_rows_invariant_enforced`. The test-only applier is registered with `register_applier` inside the test module.
- [ ] **2. Run** `BT tests/test_contract_loads.py` → FAIL.
- [ ] **3. Implement** tables, modules, router; mount router; classify tag; destructive writes; regenerate exports.
- [ ] **4. Run** `BT tests/test_contract_loads.py tests/test_public_api_surface.py tests/test_mcp_full_surface.py` → PASS.
- [ ] **5. Commit** `feat(contract): load model with recipes, before-images, idempotency and undo`.

## Task 6: B0-04 Streamed upload, sniff, worker lease loop

**Lanes:** PIPE, WRK · **Effort:** M · **Goal:** the API never parses more than 2,000 rows; files stream to disk and a leased worker loop runs staging, apply and undo (contract §4.7 steps 1–3; R1, R31).

**Files:** Create `backend/contract/upload.py`, `backend/contract/jobs.py`, `backend/dataframes/contract_stage.py` (sniff part); Modify `backend/contract/loads.py` (`create_load` with a file calls `upload.stream_upload`; the route file `backend/api/v1/data_contract.py` is not touched), `backend/workers/worker.py` (`_contract_load_loop`, entry in `enabled_components()`), `backend/requirements.txt` (pin `pyarrow==<version installed in the venv>`), `backend/config.py` + `backend/service_config/registry.py` (`contract_max_rows_per_load: int = 50_000_000`, `contract_max_uncompressed_mb: int = 4096`, with descriptors; run `$PY -m backend.scripts.gen_config_docs`). Test `backend/tests/test_contract_upload.py`.

**Interfaces (produces):** `stream_upload(tenant_id, load_id, upload: UploadFile) -> tuple[Path, str, int]` (path, sha256, bytes) writing `storage/<tenant>/loads/<load_id>/raw.<ext>` in 1 MiB chunks; `sniff(path: Path) -> SniffResult(encoding: str, separator: str | None, sheet: str | None, header_row: int, headers: list[str], preview: list[dict], rows_previewed: int)`; `lease_next_load(worker_id: str, lease_seconds: int = 300) -> dict | None` (`UPDATE … WHERE id = (SELECT … WHERE status IN ('received','answered','applying','undoing') AND (lease_until IS NULL OR lease_until < NOW()) ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1)`); `renew_lease(load_id, worker_id)`; `run_load(load_id)` dispatches by status: `received|answered` → `staging`, sniff, entity detection, then `staging.run_staging` (Task 7; until then a stub that sets `validated` with `rows_in` from sniff); `applying` → `appliers.run_apply`; `undoing` → `appliers.run_undo`. Leases are renewed every 60 s while a job runs.

**Behaviour:** size ceiling = plan `max_dataset_size_mb` and `MAX_UPLOAD_SIZE_MB` → block `contract.file.too_large` (`size_mb`, `limit_mb`), file removed, load `failed`. Encoding tried `utf-8-sig`, `cp1252`, `latin-1`; separator among `, ; \t |`; xlsx (openpyxl read-only streaming): every sheet named `datos*` read in order as one stream (else the first sheet); a manifest or `_contract` property with a version other than `2.x` → block `contract.file.version_unsupported`; header row = first row with ≥ 50 % non-empty cells none of which parses as number or date. `detect_entity` ≥ 0.8 → entity set; else `contract.file.entity_unknown` (ask) unless `entity` was given. Sniff + preview stored in `data_loads.manifest["sniff"]` (preview ≤ 2,000 rows) and returned by `GET /loads/{id}`.

- [ ] **1. Failing tests:** `test_upload_streams_without_loading_file` (20 MB CSV: `tracemalloc` peak inside `stream_upload` < 8 MB; sha256 equals `hashlib` of the file), `test_too_large_blocks_and_removes_file`, `test_sniff_cp1252_accents`, `test_sniff_reads_datos_sheet`, `test_sniff_header_after_two_title_rows` (header_row 3), `test_sniff_previews_at_most_2000_rows` (1,000,000-row CSV; < 2 s wall), `test_two_workers_lease_different_loads`, `test_expired_lease_is_released`, `test_worker_runs_enqueued_apply_and_undo` (POST apply → worker loop → `applied`), `test_large_xlsx_sniffs_streaming` (200,000-row xlsx: sniff < 2 s, `tracemalloc` peak < 64 MB), `test_two_datos_sheets_are_one_stream`, `test_version_3_manifest_blocks`.
- [ ] **2. Run** `BT tests/test_contract_upload.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** `BT tests/test_contract_upload.py tests/test_contract_loads.py tests/test_registry_covers_every_setting.py` (or the file that holds that test) + `gen_config_docs --check` → PASS.
- [ ] **5. Commit** `feat(contract): streamed uploads, sniff preview and a leased worker loop`.

## Task 7: B0-05 Chunked staging, row validation, rejected-rows file

**Lane:** PIPE · **Effort:** M · **Goal:** any size file becomes typed parquet parts with line numbers; every row is validated, counted and either applied, merged, filtered or downloadable (contract §1.5, §4.7, §5.2, §5.5).

**Files:** Create `ForecastingCore/forecasting_core/contract/validate.py`, `backend/contract/staging.py`, `backend/contract/rejected.py`, `backend/contract/locale_es.py`; Modify `backend/dataframes/contract_stage.py` (`stage_chunks`, `write_valid_parts`, `iter_valid_rows`, `iter_rejected_rows` — **all** parquet I/O lives here; `staging.py` and `rejected.py` import no pyarrow), `backend/contract/jobs.py` (call `run_staging`), `backend/tests/test_no_pandas_in_backend.py` (regex gains `pyarrow`). The rejected route in `backend/api/v1/data_contract.py` already exists and is not touched. Tests `ForecastingCore/tests/test_contract_validate.py`, `backend/tests/test_contract_staging.py`.

**Interfaces (produces):**
- FC `validate_rows(rows: Iterable[dict], lines: Iterable[int], entity: EntitySpec, answers: dict, *, tz: str | None) -> RowValidation(valid: list[tuple[int, dict]], rejected: list[RejectedRow], issues: list[Issue])`; `RejectedRow(line: int, column: str | None, code: str, params: dict, original: dict)`; `merge_duplicates(rows: list[tuple[int, dict]], key: tuple[str, ...]) -> tuple[list[tuple[int, dict]], int]` (field-wise, later non-empty wins, returns merged count).
- `stage_chunks(path, sniff, entity, mapping, answers, *, chunk_rows: int = 200_000) -> StageResult(parts: list[Path], rows_in: int)` — reads CSV, xlsx or the `raw.jsonl` of a pushed load; parts under `storage/<tenant>/loads/<id>/staging/part-NNNN.parquet`, every mapped column as **string** plus `_line` (source line number, header offset included).
- `run_staging(load_id) -> dict` — stage → validate per part → cross-row (duplicate keys per entity, references to existing masters) → counts; status `validated` or `awaiting_answers` (Task 8a adds the preview step that leads to `ready`); parts of valid rows rewritten as `valid-NNNN.parquet` by `contract_stage.write_valid_parts`; appliers read them through `contract_stage.iter_valid_rows(load_id) -> Iterator[StagedRow]`.
- `write_rejected_files(load_id) -> tuple[Path, Path]` → `filas_rechazadas_<entity es>_<YYYYMMDD>_<load8>.xlsx` (sheets `rechazadas`: original columns in original order, then `_fila`, `_columna`, `_codigo`, `_motivo`, `_como_corregir`; `afectadas`: merged/summed/defaulted/clipped/zeroed rows and what was done) and `.csv` (rechazadas only). `_motivo`/`_como_corregir` from `locale_es.REJECTION_ES[code]` templates (backend-only file, so Spanish comes from the backend locale catalog per Global Constraint 1).

**Behaviour:** chunk peak memory bounded by one chunk + the cross-row group-by; required column missing → block `contract.column.required_missing`; transactional dates more than 1 day after today (tenant timezone) → reject `contract.row.future_date`; a value filled from a column default → `afectadas` row + info `contract.info.default_applied` (counts per column); master-row ceilings per load (items ≤ 2,000,000, locations ≤ 20,000, suppliers ≤ 100,000; contract §4.8) → block `contract.load.too_many_rows` (`entity`, `limit`); a load with every row rejected → block `contract.load.all_rows_rejected`; invariant `rows_in = applied + merged + rejected + filtered` checked at the end of apply (appliers fill `applied`/`filtered`).

- [ ] **1. Failing tests:** FC — `test_invalid_number_rejected_with_line`, `test_enum_alias_accepted` (`producto terminado` → `finished_good`), `test_out_of_range_lead_time` (900 → `contract.row.out_of_range`), `test_merge_duplicates_later_non_empty_wins`. Backend — `test_450k_rows_make_three_parts` (200k/200k/50k, `rows_in == 450_000`), `test_codes_stay_text` (`00123` survives), `test_rejected_line_numbers_exact` (bad value at data row 1,204 → `_fila` 1205 with one header row), `test_rejected_xlsx_layout`, `test_json_rows_stage_like_a_file` (pushed rows and the same rows as CSV give identical valid parts), `test_future_date_rejected`, `test_items_ceiling_blocks`, `test_pyarrow_only_in_dataframes` (the extended boundary test), `test_rejected_file_reuploads_as_is` (Review Focus 1: fix the bad cell in the downloaded xlsx, upload it with the same `source_id` → `_` columns ignored, same recipe, row validates), `test_required_column_missing_blocks_nothing_staged`.
- [ ] **2. Run** `ET` (file) + `BT tests/test_contract_staging.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** full `ET`; `BT tests/test_contract_staging.py tests/test_contract_upload.py tests/test_contract_loads.py tests/test_no_pandas_in_backend.py` → PASS.
- [ ] **5. Commit** `feat(contract): chunked staging with exact rejected-row files`.

## Task 8: B0-06 Questions and recipe replay

**Lane:** PIPE · **Effort:** M · **Goal:** nothing is guessed: every ambiguity pauses only its load, the answer is stored in the source's recipe and replayed by recurring feeds (contract §5.3, §4.6, D6).

**Files:** Create `backend/contract/questions.py`; Modify `backend/contract/staging.py` (call `collect_asks` before row validation), `backend/contract/recipes.py`, `backend/contract/loads.py` (answers route body: validate options, `awaiting_answers → answered`, save recipe revision). Test `backend/tests/test_contract_questions.py`.

**Interfaces (produces):** `ASK_OPTIONS: dict[str, tuple[str, ...]]`; `@dataclass(frozen=True) MasterKeys(items: frozenset[str], locations: frozenset[str], suppliers: frozenset[str], customers: frozenset[str], item_name_keys: Mapping[str, str], supplier_name_keys: Mapping[str, str])` with `load_master_keys(tenant_id) -> MasterKeys` (normalised codes; empty sets when no master was ever loaded); `collect_asks(load: dict, sniff: SniffResult, entity: EntitySpec, recipe: dict | None, masters: MasterKeys) -> list[Issue]`; `apply_answers(tenant_id, load_id, user_id, answers: dict[str, str]) -> dict` (unknown code/option → 422 `contract_bad_answer`).

| Code | Trigger | Option ids |
|---|---|---|
| `contract.ask.decimal_separator` | `detect_number_format` | `comma_decimal`, `comma_thousands` |
| `contract.ask.dot_thousands` | idem | `thousands`, `decimal` |
| `contract.ask.date_order` | `detect_date_format` | `dmy`, `mdy` |
| `contract.ask.excel_serial` | 5-digit numbers in a date column | `excel_dates`, `not_dates` |
| `contract.ask.flow_type` | E10 without `flow_type` column (options filtered by profile) | `sale`, `dispatch`, `consumption`, `transfer` |
| `contract.ask.dispatch_destinations` | flow `dispatch` and profile D or R | `own_locations`, `external` |
| `contract.ask.customer_column` | customer-like header (cliente, razón social, RUC, NIT, RFC) | `customer_attribute`, `ignore` |
| `contract.ask.quantity_uom` | a quantity column when an item has > 1 UoM or the header names a unit | `stock_uom`, `case`, `kg`, `uom_column` |
| `contract.ask.demand_date` | ≥ 2 date columns in sales | one option per date column id |
| `contract.ask.negative_quantities` | negatives without `document_type` | `returns`, `cancellations`, `adjustments` |
| `contract.ask.duplicate_rows` | > 5 % rows identical in every column | `sum`, `drop_duplicates` |
| `contract.ask.absent_items` | first E11 snapshot of a source | `zero`, `unchanged`, `unknown` |
| `contract.ask.unknown_reference` | location/supplier/customer/item code not in masters (when masters exist) | `create`, `assign:<code>`, `reject` |
| `contract.ask.name_collision` | two names → one `normalise_key(name)` | `same`, `different` |
| `contract.ask.case_collision` | codes differing only in case | `same`, `different` |
| `contract.ask.primary_supplier` (R20) | E06 item with several suppliers, none primary | one option per supplier code |
| `contract.ask.shrink_window` / `contract.ask.zeroing_brake` | raised by an applier's `preview` (Task 8a runs it; the triggers are built and tested in Tasks 17 and 18) | `replace`, `cancel` |
| `contract.ask.header_drift` | recipe exists and a mapped column is missing/renamed | `review_mapping` |
| `contract.ask.price_tax` | first price column in sales/items | `includes_tax`, `excludes_tax` |

**Behaviour:** answers are stored in `data_loads.answers` and a new recipe revision for `(source_id, entity)` with the header signature; a later load of the same source and signature replays them (no ask); a changed signature with a missing mapped column → `header_drift` and the load pauses; later-step questions never clear earlier answers. `unknown_reference` params carry `codes` (≤ 50 sample) and `suggestions` per code: a numeric-looking code that equals a master code after stripping leading zeros suggests that master code.

- [ ] **1. Failing tests:** one test per ask code trigger (18 file-level codes, parametrised; the two brake codes are tested in Tasks 17/18), `test_options_registered_for_all_20_codes`, `test_answer_saves_recipe_revision` (DB), `test_second_load_same_headers_replays_answers` (no ask, status `validated`), `test_header_drift_pauses`, `test_bad_answer_422`, `test_answers_permission_pair`, `test_numeric_xlsx_code_suggests_zero_padded_master` (Review Focus 3: master `00123`, xlsx numeric cell `123` → ask with `suggestions == {"123": ["00123"]}`, nothing created).
- [ ] **2. Run** `BT tests/test_contract_questions.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** `BT tests/test_contract_questions.py tests/test_contract_staging.py tests/test_contract_loads.py` → PASS.
- [ ] **5. Commit** `feat(contract): questions that pause one load and recipes that remember the answers`.

## Task 8a: B0-06a Preview brakes, `ready`, recurring auto-apply

**Lane:** PIPE · **Effort:** S · **Goal:** a validated load shows its preview diff and only then becomes `ready`; brakes pause it; recurring feeds with a fully answered recipe apply themselves (contract §5.6; R31).

**Files:** Modify `backend/contract/staging.py` (after validation: `applier.preview(ctx)` → store the `DiffSummary` in `data_loads.manifest["preview"]`; any ask issue from preview → `awaiting_answers`, else `ready`), `backend/contract/loads.py` (`AUTO_APPLY_PREFIXES = ("sync:", "sql:", "email:", "drop:")`; a `ready` load whose `source_id` has one of them, whose recipe has no unanswered ask and whose preview raised no brake → `request_apply` with `user_id = None`, activity actor `system`). Test `backend/tests/test_contract_auto_apply.py`.

**Behaviour:** an answer to a brake ask (`replace`) is stored on the load only, never in the recipe (each brake is decided per load); `cancel` → `failed` with `error = "cancelled_by_user"`. UI loads (`ui:` sources) always wait for a person.

- [ ] **1. Failing tests:** `test_validated_load_becomes_ready_with_preview` (test-only applier), `test_preview_brake_pauses_load` (test-only applier whose preview returns a `contract.ask.zeroing_brake` issue → `awaiting_answers`), `test_recurring_feed_auto_applies_without_brakes` (`source_id='sync:p1'`, answered recipe → `applied` after one worker pass), `test_recurring_feed_with_brake_waits`, `test_ui_load_never_auto_applies`, `test_brake_answer_not_saved_in_recipe`.
- [ ] **2. Run** `BT tests/test_contract_auto_apply.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** `BT tests/test_contract_auto_apply.py tests/test_contract_questions.py tests/test_contract_loads.py` → PASS.
- [ ] **5. Commit** `feat(contract): preview before apply, brakes that pause, recurring feeds that apply themselves`.

## Task 9: B0-07 `/implementacion` loads UI

**Lane:** — (frontend) · **Effort:** M · **Goal:** a person uploads any entity, answers questions, sees the preview diff, applies, downloads rejected rows, repeats and undoes loads (contract §5, §6.3 load history).

**Files:** Create `Frontend/src/app/implementacion/page.tsx`, `Frontend/src/components/contract/{LoadUploader,LoadReport,QuestionCard,PreviewDiff,LoadHistory}.tsx`; Modify `Frontend/src/lib/api.ts` (`contractApi.{createLoad,getLoad,listLoads,answer,apply,undo,rejectedUrl}`), `Frontend/src/i18n/translations.ts`, the Configuración page and the onboarding wizard (one link each to `/implementacion`).

**Behaviour:** entity select lists `GET /contract/v2/entities` (only entities the tenant can load, R30) by `contract.entity.<id>.name` (numbered like the templates: "01 Productos"); after upload, poll `GET /loads/{id}` every 2 s while `received|staging|applying|undoing`; Aplicar is enabled only in `ready`; report shows `rows_in = aplicadas + fusionadas + rechazadas + filtradas`; issues grouped red/amber/grey with counts; one `QuestionCard` per ask (each option with its `contract.ask.<code>.option.<id>` label and `.cost` line); `PreviewDiff` (new/updated with top changed fields/unchanged/deactivated/zeroed/closed/buckets replaced, money delta); buttons Aplicar, Deshacer (confirm dialog), "Descargar filas rechazadas" (xlsx/csv), "Repetir carga" (re-upload with same `source_id`); history table (date, entity, source, status, counts, who).

**i18n:** `implementation.*` (page/buttons/statuses incl. `ready`, `undoing`), `contract.entity.<id>.name` for every core and module entity id, every `contract.*` code of contract §5.3–§5.4 + `contract.ask.primary_supplier`, `contract_load_busy`, `contract_undo_superseded`, `contract_entity_not_supported` (es renders from the spec's Spanish column, params interpolated).

- [ ] **1. Failing check:** add the i18n keys referenced by the new components first and run `TSC` → FAIL (components missing).
- [ ] **2. Implement** page and components.
- [ ] **3. Run** `TSC` → PASS.
- [ ] **4. Record** the walk script for Task 66 in the PR body (upload a spec sample, answer flow type, apply, undo).
- [ ] **5. Commit** `feat(contract): implementation screen for loads, questions and undo`.

## Task 10: B0-08 Templates and bundles

**Lane:** CAPI · **Effort:** M · **Goal:** templates generated from the registry, never by hand (contract §7, WP9).

**Files:** Create `backend/contract/templates.py`; Modify `backend/contract/locale_es.py` (created by Task 7; instructions text), `backend/api/v1/data_contract.py` (`GET /contract/v2/templates/{entity}.{xlsx|csv}?lang=es|en`, `GET /contract/v2/bundles/{profile}.zip`, profile ∈ `distribuidor|retail|planta`). Test `backend/tests/test_contract_templates.py`, snapshot `backend/tests/fixtures/contract_templates.json`.

**Interfaces (produces):** `build_xlsx(entity_id, lang="es") -> bytes`; `build_csv(entity_id, lang="es") -> bytes`; `build_bundle(profile) -> bytes`; `template_snapshot() -> dict` (per entity: sheet names, headers, enum lists, example rows) used by the drift test.

**Behaviour:** xlsx sheets `instrucciones` (purpose, key, load mode, one row per column: header, D/R/M level, type, formats, example, feeds, default if absent), `datos` (header only, frozen, code columns `number_format='@'`, enum data validation), `valores`, `ejemplo` (3–5 rows; the §7 sample rows verbatim where the spec gives them); hidden custom property `_contract = {"version":"2.0","entity":<id>}`; file name `stockai_v2_<nn>_<entidad>.xlsx`. CSV UTF-8 with BOM, `,`, `.`, ISO dates, header = `es` (`lang=en` → `id`). Bundles hold the §7 file lists **restricted to core entities** (R30; contract §7 as amended): distribuidor 01,02,03,05,06,07,08,09,10,11,12,13,14,20,21; retail 01,02,03,04,05,06,08,10,11,12,13,15,16,20,21; planta 01,02,03,04,05,06,08,09,10,11,12,13,14,17,21 — plus `manifest.json` (entity per file, contract version, profile) and `LEEME.pdf` (reportlab). Templates are served for core entities except E33 (hidden until an applier exists); module templates (E18, E19, E22, E23, E25–E32) are not generated here — Task 47 serves them for enabled modules, labelled with the module.

- [ ] **1. Failing tests:** `test_xlsx_has_four_sheets_and_text_codes`, `test_enum_validation_lists`, `test_csv_bom_and_es_headers`, `test_en_headers_are_ids`, `test_bundle_file_lists[distribuidor|retail|planta]` (core-only lists above), `test_module_and_e33_templates_404`, `test_bundle_manifest_names_every_file`, `test_example_rows_detect_their_entity` (each `ejemplo` as CSV → `detect_entity == (id, 1.0)`), `test_templates_match_snapshot` (regenerate → equals fixture; the fixture is written by `--update-snapshot` only), `test_viewer_can_download`.
- [ ] **2. Run** `BT tests/test_contract_templates.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** the same + `tests/test_public_api_surface.py` → PASS.
- [ ] **5. Commit** `feat(contract): registry-generated templates and profile bundles`.

## Task 10a: B0-08a ZIP implementation batch

**Lanes:** PIPE, CAPI · **Effort:** M · **Goal:** uploading a filled bundle creates one implementation batch: one load per entity file, staged in parallel, applied in dependency order, with one combined report (contract §4.1 manifest, §7).

**Files:** `backend/contract/migrations.py` (`data_load_batches(id TEXT PK, tenant_id FK CASCADE, source_id, status, manifest JSONB, created_by, created_at, updated_at)`; `data_loads` ADD `batch_id TEXT`, `batch_order INT`); Create `backend/contract/batches.py`; Modify `backend/contract/upload.py` (a `.zip` upload → batch), `backend/contract/loads.py` (batch status derived from its loads), `backend/api/v1/data_contract.py` (`GET /batches/{id}`, `POST /batches/{id}/apply` → 202, `DESTRUCTIVE_WRITES` += batch apply), `Frontend/src/components/contract/LoadReport.tsx` + `implementacion/page.tsx` (batch report: one row per file, combined counts, questions of every file), `api.ts`, `translations.ts`. Test `backend/tests/test_contract_batches.py`.

**Interfaces (produces):** `ENTITY_APPLY_ORDER: tuple[str, ...]` (contract §3.0 order: items, item_uoms, locations, calendars, suppliers, item_suppliers, price_breaks, policies, customers, price_lists, then transactional E10–E17, E20, E21); `create_batch(tenant_id, user_id, zip_path: Path, *, source_id: str) -> dict`; `apply_batch(tenant_id, batch_id, user_id) -> dict` (enqueues the loads in order; load `n+1` is applied only after load `n` is `applied`; a `failed` load stops the rest, already-applied loads stay and are listed).

**Behaviour:** files matched to entities by `manifest.json`, else by file name number (`05_proveedores…`), else `detect_entity`; unknown files → info `contract.batch.file_ignored`; a module entity whose module is off → info `contract.batch.module_not_enabled` (never a block); ZIP uncompressed size > `contract_max_uncompressed_mb` or a path with `..` → block `contract.file.unsafe_zip`. Each load keeps its own questions/recipe (`source_id = <batch source>:<entity>`). Undo stays per load.

**i18n:** `implementation.batch.*`, `contract.batch.file_ignored`, `contract.batch.module_not_enabled`, `contract.file.unsafe_zip`.

- [ ] **1. Failing tests:** `test_bundle_zip_creates_one_load_per_file` (Task 10's distribuidor bundle with its `ejemplo` rows as `datos`), `test_batch_applies_in_dependency_order` (items before item_suppliers; test-only appliers record call order), `test_failed_load_stops_the_rest`, `test_module_file_is_info_not_block`, `test_zip_slip_and_bomb_blocked`, `test_batch_apply_permission_pair`.
- [ ] **2. Run** `BT tests/test_contract_batches.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** `BT tests/test_contract_batches.py tests/test_contract_loads.py tests/test_public_api_surface.py tests/test_mcp_full_surface.py` + `TSC` → PASS.
- [ ] **5. Commit** `feat(contract): ZIP bundles load as one implementation batch`.

## Task 11: B0-09 Masters schema

**Lane:** — · **Effort:** M · **Goal:** every core table/column the masters, policy and location work needs, nullable and provenance-ready (contract E01–E09, E16, E24; profiles §8.2; R3, R5).

**Files:** `backend/inventory/masters_v2_migrations.py` (`STATUS_INPUT_TABLES = ("items", "item_uoms", "location_calendars", "legal_entities")`). Test `backend/tests/test_masters_v2_schema.py`. DDL only — no data is written here (Global Constraint 14).

**DDL:**
- `items` (PK `tenant_id, item_code`): `item_name, category, family, brand, product_type, stock_uom, barcode, case_qty, unit_volume_m3, unit_weight_kg, shelf_life_days, standard_cost, standard_cost_currency, list_price, lifecycle_status, launch_date, end_date, abc_class_override, hs_code, temp_class, hazmat_class, sanitary_reg_no, sanitary_reg_valid_to, controlled_class, substitution_group, receipt_mrsl_days, style_code, attrs JSONB, season_code, mfg_strategy, returnable BOOLEAN, active BOOLEAN NOT NULL DEFAULT TRUE, attr_sources JSONB NOT NULL DEFAULT '{}'` (per-column provenance), `load_id, created_at, updated_at`.
- `item_uoms` (PK `tenant_id, item_code, uom`): `factor, kind, uses TEXT[], is_default, nominal_weight, min_weight, max_weight, gtin, load_id`.
- `customers` (`id` PK, UNIQUE `tenant_id, customer_code`): `customer_name, name_key, segment, priority_tier, service_level, channel, ship_from_code, tax_id, credit_limit, credit_status, mrsl_days, mrsl_pct, price_list, active, load_id, created_at, updated_at`.
- `price_lists` (PK `tenant_id, price_list_code, item_code, valid_from`): `price, currency, valid_to, channel, load_id`.
- `location_calendars` (PK `tenant_id, calendar_code, day`): `day_kind, note, load_id`.
- `legal_entities` (PK `tenant_id, code`): `name, currency, tax_id, load_id` (CORE-22; `warehouses.legal_entity` holds the code).
- `warehouses` ADD `code, role, parent_code, calendar_code, receives_from_suppliers BOOLEAN, open_date, close_date, region, city, active BOOLEAN NOT NULL DEFAULT TRUE, country, timezone, temp_classes TEXT[], capacity_by_class JSONB, gln, role_set_by, parent_set_by`; unique index `(tenant_id, code) WHERE code IS NOT NULL`.
- `suppliers` ADD `code, code_source` (R28; unique index `(tenant_id, code) WHERE code IS NOT NULL`; `erp_code` untouched), `currency, country, incoterm, order_weekdays SMALLINT, lead_time_pinned BOOLEAN NOT NULL DEFAULT FALSE, container_types TEXT[], landed_cost_profile_code, over_delivery_tolerance_pct` (IF NOT EXISTS — Wave A T8 may own it), `credit_limit, rtv_allowed, rtv_window_days, rtv_restocking_fee_pct, name_key`.
- `sku_suppliers` ADD `supplier_item_code, currency, purchase_uom, pack_size, pallet_qty, layer_qty, lead_time_std_days, share_pct, priority, location_code, valid_from, valid_to, unit_cost_set_by, pack_size_set_by, moq_set_by, lead_time_set_by`.
- `supplier_price_breaks` ADD `discount_pct, deal_valid_from, deal_valid_to, valid_from DATE, valid_to DATE, currency` (the E07 key widening and the matching `ON CONFLICT` change ship together in Task 14).
- `inventory_stock` ADD `supply_type, source_code, planning_status, display_min_qty, max_qty, backroom_max_qty, review_period_days, safety_stock_qty, safety_stock_days, inspection_days, lot_sizing_rule, poq_periods, batch_fixed_qty, mto BOOLEAN, stock_known BOOLEAN NOT NULL DEFAULT TRUE, stock_unknown_reason`, stock buckets per R33 `quality_hold_qty, reserved_qty, consigned_in_qty, owner, buckets_as_of DATE` (NULL = not reported), and `<col>_set_by` for `supply_type, planning_status, display_min_qty, max_qty, review_period_days, safety_stock_qty, safety_stock_days`.
- `inventory_po_items` ADD `line_status TEXT` (NULL = open as today; values `open|closed|cancelled|closed_by_absence`; read by status from Task 12a).
- `transfer_lanes` ADD `from_type TEXT NOT NULL DEFAULT 'location'` (R32; uniqueness changes in Task 16 together with its `ON CONFLICT`), `lead_time_std_days, order_weekdays SMALLINT, delivery_weekdays SMALLINT, cutoff_time TIME, capacity_m3, min_shipment_qty, active BOOLEAN NOT NULL DEFAULT TRUE, lead_time_set_by`.

- [ ] **1. Failing tests:** `test_new_tables_and_columns_exist` (information_schema, nullability as listed), `test_run_all_idempotent`, `test_existing_writers_still_work` (`create_warehouse`, `create_supplier`, `upsert_sku_supplier`, `upsert_stock` succeed and leave the new columns NULL/defaults).
- [ ] **2. Run** `BT tests/test_masters_v2_schema.py` → FAIL.
- [ ] **3. Implement** the DDL.
- [ ] **4. Run** `BT tests/test_masters_v2_schema.py` + `GOLD` → PASS (golden unchanged).
- [ ] **5. Commit** `feat(contract): core master tables and planning columns for contract v2`.

## Task 12: B0-10 Backfill runner, backfills and item dual-write

**Lanes:** WRK · **Effort:** M · **Goal:** existing tenants get location and supplier codes, customers and an item master derived from their data, with conflicts reported once — computed by batched worker jobs, never at boot (contract §8.1 as amended; R28; Global Constraint 14).

**Files:** `backend/inventory/masters_v2_backfill_migrations.py` (DDL only: SQL functions, `data_backfills(name TEXT, tenant_id FK CASCADE, status TEXT, cursor JSONB, rows INT NOT NULL DEFAULT 0, started_at, finished_at, error, PRIMARY KEY(name, tenant_id))`, `customer_code TEXT` ADD on `committed_demand`, `recurring_delivery_schedules`, `supply_contracts`, `allocation_customer_priorities`); Create `backend/contract/backfills.py`, `backend/inventory/items_service.py`, `backend/inventory/masters_v2_backfills.py` (the backfill functions); Modify `backend/workers/worker.py` (`_backfill_loop` component), `backend/tests/test_key_normaliser_parity.py` (SQL functions join the parity check). Test `backend/tests/test_masters_v2_backfill.py`.

**Interfaces (produces):**
- SQL `stockai_name_key(text) RETURNS text`, `stockai_code_key(text) RETURNS text` (same rules as `normalise_key`; Latin accents via `translate`, legal suffixes via regex).
- `backfills.py`: `register_backfill(name: str, fn: Callable[[str, dict | None, Connection], tuple[dict | None, int]], *, order: int)` (fn takes tenant id + cursor, processes ≤ 5,000 rows, returns the next cursor or `None` when done, and rows touched); `enqueue_all(name)` (one `data_backfills` row per tenant, idempotent); `run_next(worker_id) -> bool` (leases one pending `(name, tenant)` with `FOR UPDATE SKIP LOCKED`, runs batches until done, logs `backfill.<name>` duration and rows per tenant); `status() -> list[dict]`. Backfills are enqueued on worker start for every registered name not `done` for a tenant (new tenants included).
- `items_service.upsert_items(tenant_id, rows: list[dict], *, source: str, load_id: str | None, conn, write_stock: bool = True) -> dict[str, int]` (inserted/updated/unchanged) — when `write_stock`, **dual-writes** E01 attributes onto every `inventory_stock` row of the item (`item_name→display_name, category, brand, stock_uom→unit_of_measure, barcode, shelf_life_days, unit_volume_m3, unit_weight_kg, list_price→sale_price, standard_cost→unit_cost, product_type, case_qty→case_pack`; `*_set_by = source` where the column has provenance); `get_item`, `items_map(tenant_id) -> dict[str, dict]`, `ensure_items(tenant_id, codes, *, source="derived", load_id=None, conn=None) -> int`. (The reverse write, stock → items, ships in Task 12a.)

**Backfills (registered, per tenant, batched, idempotent):**
1. `warehouse_codes`: `warehouses.code = name` where NULL.
2. `supplier_codes`: `suppliers.name_key = stockai_name_key(name)`; `suppliers.code = name_key`, `code_source = 'derived'` where `code` is NULL. **`erp_code` is never written** (R28).
3. `customers`: distinct names from `committed_demand.customer`, `recurring_delivery_schedules`, `supply_contracts`, `allocation_customer_priorities.customer_key` (implementer confirms the column names) → `customers` keyed by `stockai_name_key`; `customer_code` filled on those four tables.
4. `items`: from `inventory_stock`, per `(tenant, sku)` the most frequent non-null value per attribute (tie → most recently updated row), written with `upsert_items(..., source="derived", write_stock=False)`; one `data_loads` row per tenant (`source_id='migration'`, `entity='items'`, status `applied`) holding `contract.migration.item_attr_conflict` issues (`item_code`, `field`, `values` per warehouse).
5. `pack_size`: `sku_suppliers.pack_size = inventory_stock.case_pack` for the primary supplier where NULL (`pack_size_set_by` = the stock row's provenance, else `file`); `case_pack` stays readable.

**Rollback:** every backfill only fills NULL/new columns or new tables; a code rollback ignores them. `items` rows of `source='derived'` can be deleted per tenant without loss (stock rows still hold the attributes).

- [ ] **1. Failing tests:** `test_sql_and_python_name_keys_agree` (whole corpus, in the parity file), `test_backfills_do_not_run_at_boot` (`run_all()` on a seeded DB writes no `items`/`customers` rows), `test_backfill_batches_and_resumes` (12,000 stock rows → ≥ 3 batches; kill after batch 1 → resume from cursor; result identical to an uninterrupted run), `test_item_conflict_most_frequent_wins_and_is_reported` (category Granos ×2 vs Abarrotes ×1 → Granos + 1 issue), `test_backfill_idempotent`, `test_case_pack_moves_to_pack_size`, `test_customers_merge_by_name_key` ("Super Uno S.A." + "SUPER UNO SA" → one customer, both source rows carry its code), `test_erp_code_never_backfilled` (`erp_code` stays NULL, `code` = name key, `code_source='derived'`), `test_po_erp_feed_after_backfill_reports_unmapped` (the PO ERP feed for an unmapped supplier still reports `mapped=false` and exports the name), `test_upsert_items_dual_writes_stock_rows` (DB on two warehouses).
- [ ] **2. Run** `BT tests/test_masters_v2_backfill.py tests/test_key_normaliser_parity.py` → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** same + `tests/test_po_erp*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): batched worker backfills for codes, customers and the item master`.

## Task 12a: B0-INT0 Status honours unknown stock and closed lines; stock edits reach the item master

**Lane:** SVC · **Effort:** M · **Goal:** before any applier can create unknown-stock rows or close PO lines, every reader treats them correctly; and items never go stale after a v1 edit (R5; review findings I6b, I24).

**Files:** Modify `backend/inventory/service.py` (`incoming_split`: lines with `line_status IN ('closed','cancelled','closed_by_absence')` are not incoming; both status paths: `stock_known = FALSE` → no stock → `SIN_DATOS` with `stock_unknown_reason`, never in alert/briefing/webhook/PO candidate lists; `upsert_stock` calls `items_service.upsert_items(..., source=<caller's source>, write_stock=False)` for the item attributes it received), `backend/inventory_sync/apply.py` (same reverse write, set-based per batch), `backend/inventory/optimizer_service.py` (`skus_missing_stock` treats unknown as missing), and every other `current_stock` reader that values or counts stock (grep `current_stock` outside `service.py`; at least `forecast_money.py`, `bi_datasets/service.py`, `tenants/data_export.py` (exports `stock_known`), the dead-capital/KPI services, MCP `get_inventory_status` output) — list each in the commit body. Test `backend/tests/test_unknown_stock_and_closed_lines.py`.

**Golden:** identical (fixtures have no unknown rows or closed lines).

- [ ] **1. Failing tests:** `test_unknown_stock_is_sin_datos_and_not_alerted` (row inserted with `stock_known=false` → `SIN_DATOS`, absent from `alert_candidates`, briefing and webhook payloads), `test_unknown_stock_not_in_dead_capital_or_value`, `test_closed_by_absence_line_not_incoming`, `test_cancelled_line_not_incoming`, `test_upsert_stock_updates_item_master` (rename display name through `upsert_stock` → `items.item_name` updated, source `user`), `test_inventory_sync_updates_item_master`, `test_unknown_stock_change_bumps_status` (`ensure_fresh` recomputes).
- [ ] **2. Run** → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** these + `GOLD` + `tests/test_status_snapshot.py tests/test_inventory_sync*.py` → PASS.
- [ ] **5. Commit** `fix(inventory): unknown stock and closed lines are never read as zero or incoming`.

## Task 13: B0-11 Appliers E01, E02, E09, E24

**Lane:** — · **Effort:** M · **Goal:** items, units, customers and price lists load through the contract (master_upsert, contract §4.2–4.3).

**Files:** Create `backend/contract/apply_items.py` (E01, E02), `backend/contract/apply_customers.py` (E09, E24), `ForecastingCore/forecasting_core/contract/uom.py`. Tests `backend/tests/test_apply_items_customers.py`, `ForecastingCore/tests/test_contract_uom.py`.

**Interfaces (produces):** FC `UNIVERSAL_CONVERSIONS` (kg↔g 1000, l↔ml 1000, docena 12), `convert(qty: float, from_uom: str, to_uom: str, item_uoms: Mapping[str, float]) -> float` (raises `FormatError("contract.row.no_uom_conversion")`); appliers `ItemsApplier`, `ItemUomsApplier`, `CustomersApplier`, `PriceListsApplier` (registered by module discovery).

**Behaviour:** `empty_cells: keep` (default) keeps stored values, `clear` erases; `deactivate_absent` only with `scope: full` → `active=false`, never deleted; items beyond `max_skus` (distinct items, Wave A T8) rejected by name with `contract.row.over_sku_ceiling` + the commercial dialog code `limit_reached`; E02 factor > 0, `uom ≠ stock_uom`, one default per (item, use); E09 name collision → ask; every change through `record_change`; preview fills `DiffSummary`.

- [ ] **1. Failing tests:** `test_spec_sample_items` (§7 `01_productos.csv` → 3 items; `MP-200` `raw_material`, `stock_uom kg`), `test_items_dual_write_to_stock` (DB), `test_same_file_no_changes`, `test_empty_cell_keeps_value`, `test_deactivate_absent_needs_full_scope`, `test_over_sku_ceiling_rejected_by_name` (`testing_mode=False`), `test_two_cases_are_24_units` (CR-016 caja=12 → 2 cajas = 24), `test_customer_name_collision_asks`, `test_undo_items_restores`, `test_apply_permission_pair` (viewer apply 403, items unchanged).
- [ ] **2. Run** → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** these + `ET` (uom) + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): item, unit, customer and price-list loads`.

## Task 14: B0-12 Appliers E05, E06, E07, E08

**Lane:** — · **Effort:** M · **Goal:** suppliers by code, item×supplier terms, price breaks and item×location policy load through the contract.

**Files:** Create `backend/contract/apply_suppliers.py` (E05, E06, E07), `backend/contract/apply_policy.py` (E08); Modify `backend/inventory/supplier_service.py` (`get_supplier_by_code(tenant_id, code) -> dict | None`; `resolve_supplier(tenant_id, code_or_name) -> dict | None` = `code`, then `erp_code`, then `name_key` (R28); existing name lookups use `name_key`), `backend/inventory/masters_v2_migrations.py` (append: drop `supplier_price_breaks`' unique `(tenant_id, supplier_id, sku, min_qty)` and add unique index `(tenant_id, supplier_id, sku, min_qty, COALESCE(valid_from, DATE '1900-01-01'))`), `backend/inventory/price_break_service.py` (`upsert_price_break` `ON CONFLICT` targets the new index; API rows keep `valid_from` NULL). Test `backend/tests/test_apply_suppliers_policy.py`.

**Rollback:** restoring the old unique key requires first deleting price-break rows that differ only by `valid_from` (`backend/scripts/rollback_price_break_key.sql`, written in this task).

**Behaviour:** E05 `supplier_code` → `suppliers.code` (`code_source='file'`, replacing a `derived` code), optional `erp_code` column → `suppliers.erp_code`; matching `code`, then `erp_code`, then name_key; empty `lead_time_std_days` stays NULL (never 3); notes matching `/(pedido|compra)\s+m[ií]nim[oa]|m[ií]nimo de compra/i` → info `contract.supplier.constraint_in_notes`. E06: only supplier → `is_primary` derived true; several and none primary → `contract.ask.primary_supplier` (R20); `moq < pack_size` → warn; `moq % pack_size != 0` → warn; Σ `share_pct` > 100 per item → warn and row rejected; `pack_size` absent → `items.case_qty` (derived) else 1 (default); `*_set_by = file`. E07 set_replace per (item, supplier), keyed `(item_code, supplier_code, min_qty, valid_from)` with `currency` and `valid_to`. E08 writes `inventory_stock` policy columns with `*_set_by = file`; a missing item×location row is created with `stock_known = FALSE`, `stock_unknown_reason = 'policy_only'` (R5) — never stock 0.

- [ ] **1. Failing tests:** `test_spec_sample_suppliers` (§7 05: GDV L 7, σ 1, `order_weekdays == 0b0001001`; IAN `lead_time_pinned`; LLP σ NULL), `test_spec_sample_item_suppliers` (CR-016 primary IAN, pack 12 stock units; GDV alternate L 10), `test_none_primary_asks`, `test_constraint_in_notes_info`, `test_e08_creates_unknown_stock_row` (DB `stock_known` false), `test_price_breaks_set_replace`, `test_two_validity_windows_same_min_qty` (E07 rows for 2027-01-01 and 2027-07-01 both stored), `test_price_break_api_upsert_after_key_change` (existing API create/update still works), `test_supplier_code_replaces_derived_code_not_erp_code`, `test_supplier_lookup_by_code_erp_code_and_name_key`, `test_apply_permission_pair`.
- [ ] **2. Run** → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** these + every existing `tests/test_supplier*.py tests/test_price_break*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): supplier, item-supplier, price-break and policy loads`.

## Task 15: B2-01 Location master, E03 and E04

**Lane:** LOC · **Effort:** M · **Goal:** locations have codes, roles, parents and calendars; cycles are impossible (CORE-03, contract E03/E04).

**Files:** Create `ForecastingCore/forecasting_core/contract/graph.py`, `ForecastingCore/forecasting_core/policy/locations.py`, `backend/planning/locations.py`, `backend/contract/apply_locations.py` (E03, E04), `backend/api/v1/locations.py` (tag `inventory-locations`, EXPOSED); Modify `backend/inventory/warehouse_service.py` (`resolve_canonical_name` and `get_warehouse_by_name` also match `code` and `stockai_name_key`/`normalise_key`), `backend/main.py`, `public_surface.py`, the warehouses screen under `Frontend/src/components/inventory/` (role, parent, calendar, active editable; preset/default roles labelled "Supuesto"), `translations.ts`. Tests `ForecastingCore/tests/test_policy_locations.py`, `backend/tests/test_locations.py`.

**Interfaces (produces):** FC `find_cycles(edges: Iterable[tuple[str, str]]) -> list[list[str]]`; `ROLES = ("warehouse","cedis","store","plant","customer_site","subcontractor","in_transit")`; `default_role(*, profiles: Sequence[str], has_children: bool, has_resources: bool) -> tuple[str, str]` (value, source: `preset` when a profile is declared, else `default`; no profile → `warehouse`); backend `get_location(tenant_id, code_or_name) -> dict | None`, `list_locations(tenant_id) -> list[dict]` (each with `role`, `role_source`, `parent_code`), `set_location_attrs(tenant_id, name, attrs: dict, user_id) -> dict`; route `PUT /inventory/warehouses/{name}/location` (analyst+).

**Behaviour:** E03 master_upsert; any parent cycle → block `contract.location.cycle` (params: chain) and nothing written; code ≠ name keeps the internal name (stock/POs key by name); E04 window_replace per (calendar_code, year); single-location tenant: absent location in transactional rows → `principal` (source `default`; `preset` only when a profile is declared, R11).

- [ ] **1. Failing tests:** FC `test_find_cycles` (TIENDA-3 → CEDIS-N → TIENDA-3), `test_default_role_matrix` (D → warehouse; R with children → cedis; R leaf → store; M with resources → plant; no profile → warehouse/default). Backend `test_cycle_blocks_whole_load` (DB unchanged), `test_lookup_by_code_and_name_key`, `test_e04_window_replace_year`, `test_put_location_permission_pair`, `test_existing_rows_untouched`.
- [ ] **2. Run** → FAIL.
- [ ] **3. Implement.**
- [ ] **4. Run** these + `ET` + `GOLD` + `TSC` → PASS.
- [ ] **5. Commit** `feat(planning): location master with roles, parents and calendars`.

## Task 16: B2-02 Lanes and E16

**Lane:** LOC · **Effort:** S · **Goal:** lanes carry provenance; the 1-day free default stays but is labelled (contract §9 decision 2).

**Files:** Modify `backend/inventory/masters_v2_migrations.py` (append, R32: drop `UNIQUE (tenant_id, from_warehouse, to_warehouse)`, add unique `(tenant_id, from_type, from_warehouse, to_warehouse)`), `backend/inventory/transfer_lane_service.py` (`ON CONFLICT` on the new key in the same commit; location lanes pass `from_type='location'`), `backend/api/v1/locations.py` (`GET/PUT/DELETE /inventory/transfer-lanes`); Create `backend/contract/apply_lanes.py`. Test `backend/tests/test_lanes_v2.py`.

**Rollback:** the old key is restorable while no supplier lane exists; otherwise delete `from_type='supplier'` rows first (stated in the migration's docstring).

**Interfaces (produces):** `resolve_lane(...)` and `lane_for(...)` results gain `lead_time_source` (`user|file|sync|default`) and keep `is_default`; `lane_lead_time(tenant_id, *, from_type: Literal["supplier","location"], from_code: str, to_location: str) -> tuple[int, str]`.

- [ ] **1. Failing tests:** `test_unconfigured_lane_is_one_day_default`, `test_e16_lane_is_file_sourced` (CEDIS→TIENDA-1 2 days), `test_supplier_lane` (GDV→TIENDA-1 3 days, `from_type='supplier'`), `test_supplier_and_warehouse_with_same_code_do_not_collide` (supplier `GDV` and warehouse `GDV` lanes to TIENDA-1 both stored), `test_existing_lane_upsert_after_key_change`, `test_lane_edit_makes_status_stale`, `test_lane_routes_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS (unchanged: only keys added to lane dicts).
- [ ] **5. Commit** `feat(planning): lanes with provenance and supplier-to-location lead times`.

## Task 17: B0-13 E11 inventory snapshots

**Lane:** RUN · **Effort:** M · **Goal:** snapshot_replace with explicit absent-item semantics, a zeroing brake, lots summed and stock history kept for censoring (contract §4.5, E11).

**Files:** `backend/inventory/snapshots_v2_migrations.py` (`inventory_snapshots` ADD `warehouse, as_of_date DATE, source TEXT, load_id, quality_hold_qty, reserved_qty, consigned_in_qty, lot_status, owner, potency_pct, weight`; `inventory_lots` ADD `source, status, owner, potency_pct, weight, load_id`); Create `backend/contract/apply_inventory.py`, `ForecastingCore/forecasting_core/contract/brakes.py` (`zeroing_brake(*, items_with_stock: int, items_zeroed: int, value_with_stock: float, value_zeroed: float) -> bool` = zeroed > 30 % of items or > 50 % of value); Modify `backend/inventory/lot_service.py` (`replace_snapshot_lots(tenant_id, location, rows, load_id, conn)`, FEFO reconcile of reception lots vs snapshot total), `ForecastingCore/forecasting_core/data/censoring.py` (accepts history from `source ∈ {event,file,sync}`), `backend/workers/runner.py` (the inventory-snapshot fill uses `as_of_date` when present). Tests `backend/tests/test_apply_inventory.py`, `ForecastingCore/tests/test_censoring_snapshot_source.py` (extend).

**Behaviour:** per (scope locations × as_of): `absent_items` from answers/recipe (`zero` → 0; `unchanged`; `unknown` → `stock_known=false`, reason `absent_from_snapshot`); an item never in any snapshot of a location is unknown, never 0; zeroing brake: zeroes > 30 % of scope items with stock or > 50 % of scope stock value → `contract.ask.zeroing_brake` (listing items); lots with the same (as_of, item, location) summed, the same lot twice summed + warn `contract.row.duplicate_key`; negative → stored 0 + warn `contract.row.negative_stock`; `as_of_date < today` writes only `inventory_snapshots`; current stock — and the R33 bucket columns `quality_hold_qty, reserved_qty, consigned_in_qty, owner, buckets_as_of` on `inventory_stock` — updated only when the load's max `as_of_date` ≥ the stored current's. The brake is raised by `preview` (Task 8a pauses the load). Undo restores `inventory_stock` and lot rows from before-images.

- [ ] **1. Failing tests:** `test_spec_sample_lots_summed` (CR-013 → 400; CR-001 → 366), `test_absent_zero_unchanged_unknown` (DB per mode), FC `test_zeroing_brake_thresholds` (30/100 → False, 31/100 → True, value 50 % → False, 50.1 % → True), `test_zeroing_brake_31_of_100_asks_30_applies` (load paused in `awaiting_answers`), `test_value_brake_over_half`, `test_buckets_written_to_current_stock`, `test_history_load_keeps_current_stock`, `test_negative_stock_stored_zero_and_listed`, FC `test_file_history_flags_stockout_day`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** these + `ET` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): inventory snapshots with explicit absent-item semantics`.

## Task 18: B0-14 Sales ledger write path

**Lane:** — · **Effort:** M · **Goal:** sales become a partitioned, summed, window-replaced ledger (contract D4, §4.4, §4.10; R6, R13).

**Files:** Create `ForecastingCore/forecasting_core/contract/sales_agg.py`, `backend/dataframes/sales_ledger.py`; Modify `backend/contract/ledger_migrations.py` (`sales_ledger_partitions(tenant_id, source_id, month DATE, path, rows, units_gross, units_returned, load_id, written_at, PK(tenant_id, source_id, month))`; `sales_ledger_windows(tenant_id, load_id, source_id, location_code TEXT NOT NULL DEFAULT '', date_from DATE, date_to DATE, applied_at TIMESTAMPTZ, PK(tenant_id, load_id, location_code))` — the window each applied load covers, used by the lineage rule of Task 19). Tests `ForecastingCore/tests/test_contract_sales_agg.py`, `backend/tests/test_sales_ledger.py`.

**Interfaces (produces):** FC `aggregate_sales(rows: Iterable[dict], *, answers: dict) -> SalesAggregate(buckets: list[dict], merged: int, filtered: int, issues: list[Issue])` — grain `(date, item_code, location_code, customer_code|None, flow_type, promo_flag, order_type)`, fields `qty_gross, qty_returned, qty_returned_resaleable, net_amount, unit_price`; `demand_series(buckets, *, returns_policy="net") -> tuple[dict[(date,item,location), float], list[Issue]]` (negative net → 0 + `contract.sales.net_negative_bucket` with clipped units); `shrink_brake(units_before: float, units_after: float, buckets_before: int) -> bool` (`units_after < 0.5·units_before and buckets_before >= 20`). Backend `write_window(tenant_id, source_id, buckets: list[dict], window: dict[str, tuple[date, date]], load_id: str) -> WindowReport(written, replaced, units_before, units_after, by_month)` (also records `sales_ledger_windows`; buckets keep `document_ref`/`line_ref` when present); `read_ledger(tenant_id, *, sources=None, date_from=None, date_to=None, locations=None) -> Iterator[dict]`; `restore_previous(tenant_id, load_id)` (undo); partitions `storage/<tenant>/contract/sales/source=<id>/month=YYYY-MM/part.parquet`; replaced partitions move to `…/ledger/previous/<load_id>/`; lot/serial rows to `…/sales/source=<id>/lots/part-<load8>.parquet`.

- [ ] **1. Failing tests:**
```python
def test_spec_sample_buckets():
    agg = aggregate_sales(SPEC_10_VENTAS_ROWS_IN_STOCK_UNITS, answers={})  # 2 cajas already = 48
    g = {(b["date"], b["customer_code"]): b for b in agg.buckets}
    assert g[("2026-11-02","C-0042")]["qty_gross"] == 24 and g[("2026-11-02","C-0107")]["qty_gross"] == 48
    assert g[("2026-11-03","C-0042")]["qty_returned"] == 6 and g[("2026-11-03","C-0042")]["net_amount"] == -6900
def test_net_series_clips_and_reports():
    series, issues = demand_series(agg.buckets)
    assert series[("2026-11-02","CR-001","CEDIS-SJ")] == 72 and series[("2026-11-03","CR-001","CEDIS-SJ")] == 0
    assert issues[0].code == "contract.sales.net_negative_bucket" and issues[0].params["units"] == 6
```
  plus `test_duplicated_export_dedupes_by_document` (same `document_ref`+`line_ref` twice in one load → counted once, `merged` +1), `test_identical_rows_without_ids_are_summed`, `test_over_5pct_identical_asks`, `test_window_replace_leaves_other_months_and_sources` (parquet + partition table), `test_shrink_brake_400_asks_600_applies` (stored 1,000 units in 25 buckets), `test_previous_partitions_kept_and_restored`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` + `tests/test_no_pandas_in_backend.py` → PASS.
- [ ] **5. Commit** `feat(contract): partitioned sales ledger with summed buckets and window replace`.

## Task 19: B0-15 E10 applier, flow types, lineage, materialisation

**Lane:** — · **Effort:** M · **Goal:** sales loads decide what counts as demand per profile and materialise ordinary training datasets from exactly that dataset's lineage, so history is never doubled or mixed across datasets (contract §4.4 table, §4.10; R29).

**Files:** `backend/contract/ledger_migrations.py` (append: `dataset_sources(tenant_id, dataset_id, source_id, bound_at, PRIMARY KEY(tenant_id, dataset_id, source_id))`; `datasets` ADD `format TEXT NOT NULL DEFAULT 'csv'`; contract-built datasets use the existing `source_type` column with value `'contract'`); Create `ForecastingCore/forecasting_core/contract/flows.py`, `ForecastingCore/forecasting_core/contract/lineage.py`, `backend/contract/apply_sales.py`, `backend/dataframes/materialise.py`; Modify `backend/datasets/service.py`. Tests `ForecastingCore/tests/test_contract_flows.py`, `ForecastingCore/tests/test_contract_lineage.py`, `backend/tests/test_apply_sales.py`.

**Interfaces (produces):**
- FC `counts_as_demand(flow_type: str, *, profiles: Sequence[str], location_role: str | None, item_has_bom_parents: bool, dispatch_to_own_locations: bool | None, internal_use_is_demand: bool = False) -> bool` (contract §4.4 table; no profile → `distribute`).
- FC `lineage.select_buckets(windows: Sequence[Window], buckets_by_load: Mapping[str, Iterable[dict]]) -> Iterator[dict]` with `Window(load_id, applied_at, location_code, date_from, date_to)`: for each `(date, location)`, keep only the buckets of the latest-applied load whose window covers it; across loads, rows with the same `(document_ref, line_ref)` are kept once (latest load wins).
- Backend `SalesApplier` (E10; `source_id` given by the caller; binds the source to the target dataset in `dataset_sources`); `bind_source(tenant_id, dataset_id, source_id)`; `materialise_dataset(tenant_id, user_id, *, dataset_id: str, date_from: date | None = None, date_to: date | None = None) -> str` — reads only the sources bound to `dataset_id`, applies `select_buckets`, keeps only demand flows; canonical columns `sku, date, demand, store, price, promo, inventory` (`inventory` joined from E11 history by (sku, location, date)); rewrites that dataset's file (previous file moved to `previous/`).

**Behaviour:** unknown items auto-created only when no item master was ever loaded (`contract.info.items_created`, provenance derived); else `unknown_reference`; multi-location tenant without location column → ask; v1 `lead_time` column routed to E08 `lead_time_days` (file) + `contract.info.moved_column`.

- [ ] **1. Failing tests:** FC table test over every cell of contract §4.4 "what counts as demand" (parametrised); FC `test_latest_window_wins_per_location_day`, `test_document_line_kept_once_across_loads`; backend `test_dispatch_to_own_stores_not_cedis_demand` (profile retail), `test_consumption_of_bom_child_not_demand`, `test_items_auto_created_without_master`, `test_lead_time_column_moved_to_policy` (DB `inventory_stock.lead_time_days`, `lead_time_set_by='file'`), `test_materialised_dataset_rows` (spec sample → expected CSV rows; `source_type='contract'`), `test_reupload_identical_history_is_idempotent` (same history loaded twice into one dataset → materialised file identical), `test_reupload_same_history_as_new_dataset_does_not_double` (dataset B gets the same history → A and B each equal the history; neither doubled), `test_overlapping_window_replaces_not_adds` (legacy history + a new load covering one month → that month equals the new load), `test_materialised_file_loads_in_engine` (`forecasting_core.data.loader` reads it with the canonical columns).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` → PASS.
- [ ] **5. Commit** `feat(contract): sales loads with per-profile demand flows and lineage-scoped materialisation`.

## Task 20: B0-16 Ledger behind every sales append, legacy import for every dataset

**Lane:** — · **Effort:** M · **Goal:** UI append, inbound email and file drop write the ledger and re-materialise their dataset; every existing dataset's history enters the ledger as its own `legacy:<dataset_id>` source; the old path stays selectable for one release (contract WP6, §8.1 as amended; R29; Global Constraint 14).

**Files:** Modify `backend/dataframes/sales_merge.py` (`merge_sales` keeps its signature and T7 stats shape; when `settings.sales_ledger_enabled` the implementation is: `ensure_legacy_ledger(tenant, dataset_id)` → E10 load with the channel's `source_id` bound to that dataset → `write_window` → `materialise_dataset(dataset_id=…)`; when disabled, the pre-Wave-B code path, kept verbatim), `backend/datasets/service.py`, `backend/inbound_email/ingest.py`, `backend/file_drop/service.py` (each channel binds its source to the dataset it appends to), `backend/config.py` + `backend/service_config/registry.py` (`sales_ledger_enabled: bool = True`, descriptor; `gen_config_docs`); Create `backend/contract/legacy.py` (`ensure_legacy_ledger(tenant_id, dataset_id) -> bool`: once per dataset, the dataset's current file → ledger under `legacy:<dataset_id>`, window = its full date range; registered as backfill `legacy_ledger` that walks **every** dataset of every tenant in batches). Test `backend/tests/test_ledger_appends.py`.

**Rollback:** set `sales_ledger_enabled=false` — appends go back to the old merge on the dataset file; ledger partitions stay on disk unused. Remove the flag and the old path in the release after Wave B.

- [ ] **1. Failing tests:** every existing `tests/test_sales_merge*.py` stays green (run first: PASS before change), new `test_email_ingest_creates_load_row`, `test_file_drop_creates_load_row`, `test_first_append_creates_legacy_ledger_once_per_dataset`, `test_legacy_backfill_covers_every_dataset` (3 datasets in 2 sessions → 3 `legacy:` sources), `test_append_to_non_active_dataset_keeps_its_history`, `test_append_replaces_only_incoming_range` (10-row history, re-send one day of 3 rows → 10 rows, that day summed), `test_resend_identical_append_is_idempotent`, `test_stats_never_negative`, `test_flag_off_uses_old_merge_path`.
- [ ] **2. Run** → new tests FAIL. **3. Implement.** **4. Run** + `GOLD` + `gen_config_docs --check` → PASS.
- [ ] **5. Commit** `feat(contract): every sales append goes through the ledger of its own dataset`.

## Task 20a: B0-29 Demand-flow settings, returns policy, assumptions removed

**Lane:** — · **Effort:** S · **Goal:** a company sees and edits what counts as demand per flow, chooses net or gross returns, and every load preview says which assumptions it removes (contract §4.4 step 5, §5.6).

**Files:** Create `backend/contract/settings.py` (`get_demand_settings(tenant_id) -> {flows: {flow_type: bool}, returns_policy: "net"|"gross", internal_use_is_demand: bool}` stored in `tenants.settings.demand`; `set_demand_settings(...)` admin, re-materialises bound datasets and calls `status_snapshot.bump`), `backend/contract/assumptions.py` (`count_assumptions_removed(table: str, before: dict | None, after: dict) -> dict[str, int]` — params whose provenance moves from `preset|default` to `file|sync|user`); Modify `backend/contract/apply_sales.py`, `backend/dataframes/materialise.py` (honour the settings; overrides `counts_as_demand` defaults only where set), the appliers of Tasks 13, 14, 17, 21 (call `count_assumptions_removed` in `preview` to fill `DiffSummary.assumptions_removed`), new router `backend/api/v1/data_settings.py` (tag `data-contract`; `GET/PUT /contract/v2/settings/demand`; mounted in `main.py` — kept out of `data_contract.py` so this task stays off the CAPI lane), Configuración › Datos (`Frontend/src/components/settings/DemandFlows.tsx`), `PreviewDiff.tsx` (lists "esta carga elimina N supuestos de dias_entrega"), `api.ts`, `translations.ts`. Test `backend/tests/test_demand_settings.py`.

**i18n:** `demandSettings.*` (one label per flow type, `returnsPolicy.net|gross` with one-line explanations), `preview.assumptionsRemoved`.

- [ ] **1. Failing tests:** `test_internal_use_counts_when_enabled` (materialised demand includes it), `test_gross_returns_policy_ignores_returns`, `test_put_demand_settings_admin_only` (viewer 403, analyst 403, admin 200 + DB), `test_settings_change_rematerialises_and_bumps_status`, `test_supplier_load_preview_counts_assumptions_removed` (12 suppliers on default L, file gives 9 → `{"lead_time_days": 9}`).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `TSC` → PASS.
- [ ] **5. Commit** `feat(contract): editable demand flows, returns policy and assumptions removed per load`.

## Task 21: B0-17 E12 supply orders

**Lane:** — · **Effort:** M · **Goal:** open POs carry expected arrival with provenance; ERP open books close what they no longer list; production orders get their own table (contract E12; R15).

**Files:** `backend/inventory/documents_v2_migrations.py` (`inventory_po_items` ADD `order_type TEXT NOT NULL DEFAULT 'purchase', line_ref, order_date, expected_date DATE, expected_date_source, confirmed_date, open_qty, shipment_ref, etd, eta, load_id, source` — `line_status` already exists from Task 11; `inventory_po_log` ADD `external_ref` IF NOT EXISTS, `load_id`; `production_orders(id, tenant_id, order_ref, line_ref, order_type, item_code, location, resource_code, order_date, expected_date, ordered_qty, received_qty, status, load_id, created_at, UNIQUE(tenant_id, order_type, order_ref, line_ref))`); Create `backend/contract/apply_supply_orders.py`; Modify `backend/inventory/reception_service.py` (on the first send of an in-app PO, lines without `expected_date` get `send date + L` with `expected_date_source='derived'` — the promised date OTIF uses, Task 65). Test `backend/tests/test_apply_supply_orders.py`.

**Interfaces (produces):** `derive_expected_date(tenant_id, supplier: str | None, order_date: date | None) -> tuple[date, str]` (order_date + L → `derived`; no order date → load date + L → `default`; L from the supplier card/learned/`DEFAULT_LEAD_TIME_DAYS` until Task 40 switches it to `ParamResolver`); `SupplyOrdersApplier`.

**Behaviour:** document_upsert keyed `(order_type, order_ref, line_ref)` else `(order_ref, item, location)`; dedupe against `external_ref`/`po_number`; `open_book: full` (ERP feeds) closes open lines of the scope absent from the file (`line_status='closed_by_absence'`, kept, counted `closed`); `partial` (manual) leaves them; expected < today → warn `contract.po.overdue`; ordered − received ≠ open → warn `contract.row.open_qty_mismatch` (uses ordered − received); expected date before order date → reject `contract.row.expected_before_order`. Status already ignores closed/cancelled/closed-by-absence lines (Task 12a).

- [ ] **1. Failing tests:** `test_spec_sample_12` (two purchase lines expected 2026-12-15; OP-0091 in `production_orders`, not in PO tables), `test_open_book_full_closes_absent_line`, `test_partial_leaves_absent_line`, `test_expected_date_derived_and_default`, `test_overdue_warned`, `test_open_qty_mismatch`, `test_expected_before_order_rejected`, `test_closed_by_absence_line_leaves_incoming_split`, `test_in_app_po_send_sets_derived_expected_date`, `test_po_erp_feed_ignores_production_orders`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_po_erp*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): open supply orders with expected arrival and open-book closing`.

## Task 22: B0-18 E13 receptions

**Lane:** — · **Effort:** M · **Goal:** imported reception history teaches lead time and its variability through the same estimator as in-app receptions (contract E13; R17).

**Files:** `backend/inventory/receptions_v2_migrations.py` (`reception_history(id, tenant_id, reception_ref, line_ref, order_ref, supplier_code, supplier_name, item_code, location, order_date, receipt_date, received_qty, ordered_qty, rejected_qty, unit_cost, lot_code, expiry_date, weight, source, load_id, UNIQUE(tenant_id, reception_ref, line_ref))`; `supplier_lead_time_obs` ADD `source TEXT NOT NULL DEFAULT 'app', item_code, reception_history_id`, `ALTER po_log_id DROP NOT NULL`); Create `backend/contract/apply_receptions.py`; Modify `backend/inventory/lead_time_stats.py` (`item_supplier_lead_time_stats(tenant_id) -> dict[tuple[str, str], tuple[float, float | None, int]]`, ≥ 5 obs). Test `backend/tests/test_apply_receptions.py`.

**Rollback:** `po_log_id` can be made `NOT NULL` again only after deleting observations with `source <> 'app'` (stated in the migration docstring).

**Interfaces (produces):** `apply_reception_lines(tenant_id, lines: list[dict], *, source: Literal["file","sync","api"], load_id: str | None = None, conn=None) -> ApplyCounts` (reused by Task 62); `ReceptionsApplier`.

**Behaviour:** order_date absent → from E12 by `order_ref` (derived); unmatched → row kept (fill-rate KPI), no LT observation; dedupe by `(reception_ref, line_ref)`; never touches stock or lots.

- [ ] **1. Failing tests:** `test_imported_receptions_feed_learned_lead_time` (12 receptions → `supplier_lead_time_stats` equals the in-app path for identical observations), `test_unmatched_order_excluded_from_lead_time`, `test_resend_creates_no_new_observation` (DB count), `test_receptions_never_change_stock`, `test_item_supplier_stats_need_five`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_lead_time*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): reception history feeds lead-time learning`.

## Task 23: B0-19 E14 customer orders and E15 transfers

**Lane:** — · **Effort:** M · **Goal:** open customer orders with due dates and in-transit transfers load through the contract (contract E14, E15; R16).

**Files:** `backend/inventory/orders_v2_migrations.py` (`committed_demand` ADD `order_ref, line_ref, kind, promised_date, priority, unit_price, channel, load_id` — `customer_code` comes from Task 12, `probability` and `note` already exist; `inventory_transfer_log`/`inventory_transfer_items` ADD `source TEXT NOT NULL DEFAULT 'app', transfer_ref, line_ref, load_id`); Create `backend/contract/apply_customer_orders.py`, `backend/contract/apply_transfers.py`; Modify the transfer reverse flow in `backend/inventory/transfer_service.py` (refuse `source <> 'app'` with `transfer_imported_not_reversible`, 409). Test `backend/tests/test_apply_orders_transfers.py`.

**Behaviour:** E14 `consumes_forecast` → `on_top_of_base = NOT consumes_forecast`; `kind` default `firm_order` (`commitment` when probability < 100); customers auto-created (`contract.info.items_created`-style info `contract.info.customers_created`); open_book as E12; E15 rows `source='file'`, expected_date = ship_date + lane L (derived).

- [ ] **1. Failing tests:** `test_firm_order_consumes_forecast`, `test_commitment_probability_60`, `test_customers_auto_created`, `test_open_book_full_closes_order`, `test_imported_transfer_not_reversible` (API 409 + DB unchanged), `test_imported_transfer_is_incoming_at_destination` (via `incoming_split`).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_committed*.py tests/test_transfer*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): customer orders and in-transit transfers`.

## Task 24: B0-20 E17 BOM, E20 promotions, E21 supersessions

**Lane:** — · **Effort:** M · **Goal:** the core parts of WP13/WP16: BOM with scrap/yield/versions and cycle checks, promotions (past and planned), supersessions stored (R27).

**Files:** `backend/inventory/bom_promo_v2_migrations.py` (`bom_items` ADD `parent_batch_qty, scrap_pct, yield_pct, bom_version TEXT NOT NULL DEFAULT '1', location_code, valid_from, valid_to, is_phantom, line_type, output_share, potency_adjusted, attr_size, load_id`, drop `UNIQUE(tenant_id,parent_sku,child_sku)` and add a unique index on `(tenant_id, parent_sku, child_sku, bom_version, COALESCE(location_code,''), COALESCE(valid_from,'1900-01-01'))`; `promotions` ADD `promo_code, mechanic, scope_type, location_code, expected_uplift_pct, status, scope_customer, load_id`; `item_supersessions(tenant_id, old_item_code, new_item_code, factor, effective_date, history_mode, location_code, type, load_id, PK(tenant_id, old_item_code, new_item_code))`); `STATUS_INPUT_TABLES = ("item_supersessions",)`; Create `backend/contract/apply_bom.py`, `apply_promotions.py`, `apply_supersessions.py`; Modify `backend/inventory/bom_service.py` (its upsert writes `bom_version='1'` and targets the new unique index explicitly in `ON CONFLICT`, in the same commit as the constraint change). Test `backend/tests/test_apply_bom_promo_supersession.py`.

**Rollback:** the old `UNIQUE(tenant_id,parent_sku,child_sku)` is restorable only after deleting BOM rows with `bom_version <> '1'`, a `location_code` or a `valid_from` (script `backend/scripts/rollback_bom_key.sql`, written here).

**Behaviour:** BOM set_replace per parent; child = parent → reject; a cycle rejects only the rows of that cycle (`contract.bom.cycle`, chain in params; `find_cycles` from Task 15), others apply; `merma 2%` → 0.02; units must convert (Task 13 `convert`); promotions accept past ranges (historical flags); supersession chains resolved, cycles blocked, new item must exist, open POs on the old item → warn. History stitching and the "old item → do_not_reorder" effect are read by status in Task 40.

- [ ] **1. Failing tests:** `test_spec_sample_bom`, `test_bom_cycle_rejects_only_cycle_rows`, `test_bom_existing_api_rows_survive_unique_change`, `test_bom_api_upsert_after_unique_change` (create then update the same parent/child through the API → one row, updated), `test_supersession_change_makes_status_stale`, `test_past_promotion_accepted`, `test_supersession_chain_and_cycle`, `test_open_po_on_old_item_warns`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_bom*.py tests/test_promotion*.py` + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): BOM, promotion and supersession loads`.

## Task 25: B0-21 v1 adapters — stock, lots, suppliers

**Lane:** INV-API · **Effort:** M · **Goal:** the v1 stock (03), lots and suppliers (02) uploads become v2 loads with identical results and a listed gap (contract §8.1; R19).

**Files:** Create `backend/contract/v1_adapters.py` (`stock_file_to_loads`, `lots_file_to_loads`, `suppliers_file_to_loads`, each `(tenant_id, user_id, parsed_rows, options) -> V1AdapterResult(loads: list[dict], gaps: list[str], legacy_response: dict)`); Modify `backend/api/v1/inventory.py` (`POST /inventory/bulk`, `/lots/bulk`), `backend/api/v1/inventory_import.py` (suppliers import). Test `backend/tests/test_v1_adapters_masters.py`, fixture `backend/tests/fixtures/v1_stock_reference.csv` + captured pre-change `inventory_stock` rows.

**Behaviour:** stock 03 → E01 + E11 (`as_of` = load date; `absent_items` from Wave A T7's per-load option, default `unchanged`) + E06 (supplier by normalised name, `unit_cost`, `moq`, `case_pack → pack_size`) + E08 (`min_stock → min_qty`, `lead_time_days`); suppliers 02 → E05 (column map of contract §8.1; `MAX_SUPPLIER_ROWS` no longer caps the file — the worker path's ceiling is the contract's 100,000 suppliers per load, contract §4.8); lots → E11 lot rows. Response keeps every v1 key and adds `contract: {loads: [{id, entity, status, counts}], gaps: [...]}` with `contract.v1.gaps` codes.

- [ ] **1. Failing tests:** capture `inventory_stock`/`suppliers`/`sku_suppliers` rows after uploading the reference file on the pre-change code into the fixture (step 1a), then `test_stock_upload_state_identical_to_v1` (DB rows equal fixture, ignoring `load_id`/timestamps), `test_stock_upload_creates_four_loads`, `test_gaps_listed` (`supplier_code`, `currency`, `purchase_uom`, `order_weekdays`, `lots`, `inventory_history`), `test_v1_response_keys_unchanged`, `test_supplier_file_over_old_row_cap_loads`, every existing `tests/test_*bulk*.py` / variants A–F green.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): v1 stock, lot and supplier uploads become v2 loads`.

## Task 26: B0-22 v1 adapters — sales, POs, commitments; v2 detection

**Lane:** INV-API · **Effort:** M · **Goal:** the remaining v1 paths feed the ledger/documents; v2 files are recognised (contract §8.1; R19).

**Files:** Modify `backend/contract/v1_adapters.py` (`sales_upload_to_loads`, `po_file_to_loads`, `committed_file_to_loads`, `detect_contract_file(path, headers) -> tuple[bool, str | None]`: manifest, ≥ 80 % exact headers, or xlsx `_contract` property), the dataset upload route (`backend/api/v1/datasets.py` and the session upload in `backend/api/v1/sessions.py` — implementer confirms which serve `/sessions/{id}/upload` and `/ventas`), the PO import route (`bulk_import.py` caller), `backend/api/v1/committed_demand.py` bulk. Test `backend/tests/test_v1_adapters_transactions.py`.

**Behaviour:** sales upload → E10 load (source `dataset:<id>`, bound to that dataset, R29) into the ledger **and** the dataset file exactly as today (materialised); an `inventario` column also becomes an E11 history load (`as_of` = row date, writes only `inventory_snapshots`); the Wave A T4 flow question answer is stored as the load's `flow_type` answer; PO 04 → E12 with derived expected dates listed as gap `expected_date`; committed 05 → E14 `kind=commitment`, `consumes_forecast=false`; v2-detected files on v1 endpoints get info `contract.v1.v2_detected` and still go through the adapter.

- [ ] **1. Failing tests:** `test_sales_upload_dataset_unchanged` (row-for-row equal to pre-change output captured in step 1a), `test_sales_upload_writes_ledger`, `test_inventario_column_feeds_stock_history`, `test_po_file_gap_expected_date`, `test_committed_file_is_commitment`, `test_v2_template_detected_on_v1_endpoint`, existing upload/PO/committed tests green.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): v1 sales, PO and commitment uploads become v2 loads`.

## Task 27: B0-23 Feed parity — inventory_sync

**Lane:** — · **Effort:** M · **Goal:** ERP stock sync speaks contract ids and runs through E11 semantics, recipes and header-drift pauses (contract §4.6, D11, WP12).

**Files:** Modify `backend/inventory_sync/{fields,presets,masters,mapper,apply,engine}.py`. Test `backend/tests/test_inventory_sync_contract.py`.

**Behaviour:** `CANONICAL_FIELDS` keys map to contract ids (`current_stock → on_hand_qty`, …) with the old names kept as aliases; presets emit ids; `masters.py` uses `normalise_key`; each sync run writes a `data_loads` row (`entity='inventory'`, `source_id='sync:<profile_id>'`, counts with the §1.5 invariant); `absent_items` from the profile's recipe; the existing safety brake reports as `contract.ask.zeroing_brake` and pauses; header drift pauses the run (no stock change), notifies admins through the existing email/WhatsApp channels, freshness shows stale.

- [ ] **1. Failing tests:** `test_sync_run_records_load_with_invariant`, `test_preset_outputs_are_contract_ids`, `test_header_drift_pauses_without_change` (DB stock unchanged, notification recorded), every existing `tests/test_inventory_sync*.py` green.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `feat(contract): ERP stock sync runs as contract loads`.

## Task 28: B0-24 Feed parity — sales sync, inbound email, file drop

**Lane:** — · **Effort:** M · **Goal:** recurring sales feeds re-apply their recipe, re-read 35 days and reconcile monthly checksums (contract §4.6; R25).

**Files:** Modify `backend/sales_sync/migrations.py` (additive entry: drop the `window_days` CHECK `BETWEEN 1 AND 90` and add `BETWEEN 1 AND 400`; the DDL `DEFAULT 14` stays, so stored rows keep their window, R25), `backend/sales_sync/{service,scheduler}.py` (`DEFAULT_WINDOW_DAYS = 35` for new profiles, API accepts 7–400; each profile's source `sql:<profile_id>` is bound to its target dataset (R29); ledger `write_window`; chunked reads instead of `SQL_MATERIALIZE_MAX_ROWS` for contract syncs; `reconcile_checksums(tenant_id, profile_id) -> dict` weekly: source `GROUP BY month, location → (count, Σ qty)` for 13 months, differing months re-read with window replace), `backend/inbound_email/ingest.py`, `backend/file_drop/service.py` (recipe replay, header drift pause). Test `backend/tests/test_sales_feeds_contract.py`.

- [ ] **1. Failing tests:** `test_new_profile_default_window_35`, `test_existing_profile_window_kept` (a stored 14 and a stored 3 both survive the CHECK change), `test_window_bounds_7_400` (API 422 for 6 and 401; DB accepts 400), `test_checksum_rereads_only_differing_month` (fake source differs in 2026-10 → only that partition rewritten, others' `written_at` unchanged), `test_email_header_drift_pauses`, existing sales_sync/email/file-drop tests green.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS.
- [ ] **5. Commit** `feat(contract): recurring sales feeds replay recipes and reconcile monthly`.

## Task 29: B0-25 Readiness and exposure maths (ForecastingCore)

**Lane:** — · **Effort:** M · **Goal:** the readiness score and the "how much each assumption moves the purchase" maths as pure functions (contract §6.2; R9).

**Files:** Create `ForecastingCore/forecasting_core/contract/readiness.py`, `ForecastingCore/forecasting_core/policy/exposure.py`; tests `ForecastingCore/tests/test_contract_readiness.py`, `test_policy_exposure.py`.

**Interfaces (produces):** `COMPONENT_WEIGHTS: dict[str, dict[str, int]]` (C1–C15 × D/R/M exactly as contract §6.2; each profile sums to 100); `COMPONENT_INPUTS: dict[str, tuple[str, ...]]` (C4 `lead_time_days`, C5 `lead_time_std_days`, C6 `unit_cost`, C7 `pack_size, moq, min_order_value, order_weekdays`, C8 `expected_date`, …); `combined_weights(profiles: Sequence[str]) -> dict[str, float]` (normalise(max)); `q_for(source: str, *, derived_from_assumed: bool = False, confirmed: bool = False) -> float` (file/sync/user/learned 1; supplier_rule 0.5; derived 0.5, or 0 when from an assumed input; preset/default/missing 0; confirmed decisions 1); `freshness(age_days: float, cadence_days: float) -> float`; `coverage(weighted: Iterable[tuple[float, float]], f: float = 1.0) -> float`; `score(coverages: Mapping[str, float], profiles) -> int`; `level(score: int) -> Literal["initial","assumptions","solid","complete"]` (0–39, 40–69, 70–89, 90–100); `next_steps(coverages, exposure_by_param, profiles) -> list[dict]` ranked by `w_k·(1−c_k) × exposure`. `exposure.BOUNDS` and `param_bounds(param, value, *, lead_time: float | None = None) -> tuple[float, float]`; `exposure(unit_cost: float, qty_lo: float, qty_hi: float) -> float`.

- [ ] **1. Failing tests:**
```python
def test_profile_weights_sum_to_100(): assert all(sum(w[p] for w in COMPONENT_WEIGHTS.values()) == 100 for p in "DRM")
def test_combined_distribute_retail(): w = combined_weights(["distribute","retail"]); assert w["C1"] == pytest.approx(1800/124) and sum(w.values()) == pytest.approx(100)
def test_only_sales_and_stock(): assert score({"C1":1.0,"C2":1.0}, ["distribute"]) == 32 and level(32) == "initial"
def test_rule_lead_time_adds_half(): assert score({"C1":1.0,"C2":1.0,"C4":0.5}, ["distribute"]) == 37
@pytest.mark.parametrize("age,f", [(2,1.0),(8,0.5),(14,0.0),(20,0.0)])
def test_freshness_stock(age, f): assert freshness(age, 2) == pytest.approx(f)
def test_q_values(): assert (q_for("supplier_rule"), q_for("derived"), q_for("derived", derived_from_assumed=True), q_for("preset")) == (0.5, 0.5, 0.0, 0.0)
def test_bounds(): assert param_bounds("lead_time_days", 10) == (5, 20) and param_bounds("lead_time_std_days", 0, lead_time=10) == (0, 5) and param_bounds("service_level", 0.95) == (0.90, 0.98)
def test_exposure(): assert exposure(10, 100, 300) == 1000
```
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** full `ET` → PASS.
- [ ] **5. Commit** `feat(contract): readiness score and assumption exposure maths`.

## Task 30: B0-26 Readiness backend, checklist, go-live

**Lane:** CAPI · **Effort:** M · **Goal:** `GET /contract/v2/readiness` and the ordered checklist per profile, with exposure in money and a go-live sign-off (contract §6; R2).

**Files:** Create `backend/contract/readiness.py`, `backend/contract/checklist.py`; Modify `backend/api/v1/data_contract.py` (`GET /readiness`, `GET /checklist`, `POST /checklist/{step}/confirm` admin, `POST /go-live` admin), `backend/inventory/setup_gaps_service.py` (export its value-weight helper for reuse), `backend/mcp/` server instructions text (mention `preset` beside `default`). Test `backend/tests/test_readiness.py`.

**Interfaces (produces):** `get_readiness(tenant_id) -> {score, level, components: [{id, weight, coverage, missing: [...], template}], next_steps: [...], exposure_by_param: [{param, money, rows, entity, column}], assumed_purchase_share: float, top_param: str | None, trial: bool}`; `get_checklist(tenant_id) -> list[{step, kind: data|config, entities, state: pending|in_progress|assumptions|done}]` — data steps from contract §6.1 per profile (union by §3.0 order for combined profiles), plus the profiles-spec §8.3 configuration steps, each with a state read from existing settings: profile and segments declared; service-matrix reviewed (R11 opt-in decided either way); country calendar chosen; role templates installed and location scopes set; approval rules; alert routing; which modules to switch on; confirm copies the preset/default value of the step's policy decisions into `planning_rules` with source `user` (Task 34 `rules_store.set_rule`); go-live records activity `implementation.go_live` with the score at sign-off (never required).

**Behaviour:** value weight `v_i` = projected 90-day demand × unit cost (snapshot rows), else trailing 90-day sales, else category median cost, else units; money converted to tenant currency with `backend/fx/service.py` at the latest rate; missing rate → that row's money counts as a lower bound and `exposure_by_param[].lower_bound = true`; exposure per assumed param = two extra `evaluate_row` evaluations (Task 38) at the §6.2 bounds over the `RowInputs` persisted with each snapshot row (Task 38), with only that param moved; cached per `(tenant, snapshot generation)`.

- [ ] **1. Failing tests:** `test_score_for_sales_and_stock_only` (fixture tenant, D → 32), `test_supplier_lead_times_raise_c4` (load E05 → C4 coverage and score rise by the formula's amount), `test_next_step_is_largest_exposure` (12 suppliers on default L → first step `lead_time_days`), `test_exposure_converts_supplier_currency` (Review Focus 4: USD cost, CRC tenant, stored rate; and no rate → `lower_bound`), `test_exposure_matches_direct_evaluate_row` (one row: readiness exposure == `unit_cost·|qty(hi)−qty(lo)|/2` computed by calling `evaluate_row` directly), `test_config_steps_listed_with_state` (no profile → `pending`; profile declared → `done`), `test_trial_flag`, `test_confirm_and_go_live_admin_only` (viewer 403, analyst 403, admin 200 + DB rule rows/activity).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + public-surface tests → PASS.
- [ ] **5. Commit** `feat(contract): readiness score, checklist and go-live sign-off`.

## Task 31: B0-27 Assumption UX

**Lane:** — (frontend) · **Effort:** M · **Goal:** the score on `/implementacion`, "Supuesto" badges, the >10 % banner and "Ver por qué" pointers to the file and column that would remove each assumption (contract §6.3).

**Files:** Modify `Frontend/src/app/implementacion/page.tsx` (score block: number + level, one bar per component with template download and "Cargar", next best step, feed freshness, checklist with confirm/go-live for admins, trial wording); Create `Frontend/src/components/contract/{AssumptionBadge,AssumptionBanner,ReadinessScore,Checklist}.tsx`; Modify the inventory list rows (`/inventario`), `/pedidos`, `/compras` PO generation summary ("3 líneas de esta orden usan supuestos"), the "Ver por qué" panel, `api.ts`, `translations.ts`.

**Behaviour:** badge when a row's `assumed_inputs` (Task 36) is non-empty, tooltip lists them; banner when `assumed_purchase_share > 0.10` naming `top_param`; "Ver por qué" line per assumed param: value, "supuesto (valor por defecto|perfil)", and `assumption.where.<param>` ("Súbelo en 05_proveedores › dias_entrega").

**i18n:** `readiness.*` (levels: "Configuración inicial", "Operando con supuestos", "Implementación sólida", "Implementación completa"), `readiness.component.C1…C15`, `assumption.badge`, `assumption.banner`, `assumption.where.<param>` for every param in `COMPONENT_INPUTS`, `checklist.step.<n>.<profile>`.

- [ ] **1.** Add keys; `TSC` → FAIL. **2. Implement.** **3.** `TSC` → PASS. **4.** Add walk steps to the Task 66 list. **5. Commit** `feat(contract): readiness score and assumption badges on planning screens`.

## Task 32: B0-28 Docs and demo v2

**Lane:** — · **Effort:** M · **Goal:** user docs per entity and the demo folder regenerated as v2 bundles per profile (WP17).

**Files:** `Frontend/src/i18n/docs/start.ts`, `Frontend/src/i18n/docs/tutorial-inventario.ts` (pages for the core entities, ES + EN), `docs/manual/content.json` (regenerate with the repo generator), the demo generator `StockAI-demo-*/generar_archivos.py` (locate under the repo root) producing `stockai_v2_paquete_{distribuidor,retail,planta}.zip` with **core entities only** (the Task 10 lists; R30) consistent with the §7 samples, its GUIA. Module entity docs and demo files ship with their modules.

- [ ] **1. Failing test:** `backend/tests/test_demo_bundles_load.py` — each generated bundle uploaded as a ZIP through `/contract/v2/loads` (Task 10a batch), answered from the bundle's manifest, applies every file with zero `block` issues and `rows_rejected == 0`; `test_demo_bundles_hold_no_module_entities`. **2. Run** → FAIL. **3. Implement.** **4. Run** + Wave A T5 learning-examples test + `TSC` → PASS. **5. Commit** `docs(contract): entity guides and v2 demo bundles`.

## Task 33: B1-02 Policy maths move to ForecastingCore

**Lane:** SVC · **Effort:** M · **Goal:** safety stock, reorder point, order quantity, service-level z and the signal live in `forecasting_core/policy/` with identical numbers.

**Files:** Create `ForecastingCore/forecasting_core/policy/{service_level,safety_stock,order_qty,signal}.py`; Modify `backend/inventory/service.py` (`_z_for`, `_inverse_normal_cdf`, `_normal_loss`, `_z_for_fill_rate`, `_measured_safety_stock`, `_fill_rate_z`, `_service_target_used`, `_safety_stock`, `_safety_stock_method`, `_ceil_to_multiple`, `_calc_recommended`, `_calc_signal`, `_gate_recommended_by_signal` become imports under the same private names), `backend/inventory/service_target.py` and `backend/inventory/signal_thresholds.py` (constants `SERVICE_TARGET_*`, `DEFAULT_THRESHOLDS`, `OVERSTOCK_REORDER_POINT_MULTIPLE` re-exported from FC), `ForecastingCore/forecasting_core/business/inventory.py` (`InventoryAdvisor(lead_time_days=DEFAULT_LEAD_TIME_DAYS)` from `data/canonical.py`, i.e. 15 — "engine default L = backend default"; **this is a deliberate behaviour change** for engine callers that rely on the default 7: in its own commit, with every ET test that asserts 7 updated and listed in the commit body; the backend never uses the default, so GOLD is unaffected). Test `ForecastingCore/tests/test_policy_maths.py`.

**Interfaces (produces):** `z_for(service_level)`, `inverse_normal_cdf(p)`, `normal_loss(z)`, `z_for_fill_rate(fill_rate, sigma_p, cycle_demand)`, `measured_safety_stock(risk, lead_time, service_level)`, `fill_rate_z(...)`, `service_target_used(...)`, `safety_stock(...)`, `safety_stock_method(...)`, `ceil_to_multiple(value, step=1.0)`, `calc_recommended(...)`, `calc_signal(coverage_days, lead_time, reorder_point_days, thresholds=None)`, `gate_recommended_by_signal(signal, recommended)` — signatures identical to today's private functions.

- [ ] **1. Failing tests:**
```python
def test_z_table(): assert z_for(0.95) == 1.645 and z_for(0.93) == pytest.approx(1.4758, rel=1e-4)
def test_ss_classic(): assert safety_stock(4, 10, 0.95) == pytest.approx(20.80779, abs=1e-4)
def test_ss_with_lead_time_spread(): assert safety_stock(4, 10, 0.95, avg_daily=10, lead_time_std=2) == pytest.approx(38.9278, abs=1e-3)
def test_float_noise_case(): assert calc_recommended(0, 0.1*3, 0, 160, 0, case_pack=24, review_period=0) == 48
@pytest.mark.parametrize("cov,exp", [(3,"PEDIR_YA"),(10,"PEDIR_PRONTO"),(20,"OK"),(30,"SOBRESTOCK"),(9999,"SOBRESTOCK")])
def test_signal_bands(cov, exp): assert calc_signal(cov, 10, 14) == exp
def test_advisor_default_lead_time_is_15(): assert InventoryAdvisor().lead_time_days == 15
```
  (adjust `test_float_noise_case` arguments to the real signature so need = 48.00000000000001 before rounding.)
- [ ] **2. Run** `ET` (file) → FAIL. **3. Implement** (move bodies verbatim; docstrings move with them).
- [ ] **4. Run** full `ET` + `GOLD` + `BT tests/test_math_audit_2026_10_01.py tests/test_math_audit_open_thresholds.py tests/test_calibrated_cushion_reaches_semaforo.py tests/test_optimizer_agrees_with_the_semaforo.py tests/test_lead_time_provenance.py` → PASS, golden identical.
- [ ] **5. Commit** `refactor(planning): inventory policy maths live in ForecastingCore`, then separately `fix(engine): InventoryAdvisor default lead time matches the backend (15 days)`.

## Task 34: B1-03 planning_rules store and facades

**Lane:** — · **Effort:** M · **Goal:** one rules table for every scope, keyed by supplier id; existing rule services and every direct reader keep their behaviour (R4).

**Files:** `backend/planning/migrations.py` (append `"planning_rules"` to `STATUS_INPUT_TABLES`); Create `backend/planning/rules_store.py`, `backend/planning/rules_backfill.py` (registered backfill `planning_rules_from_stock_defaults`, Task 12 runner), `backend/scripts/planning_rules_to_stock_defaults.py` (rollback: rewrites `stock_defaults` from `planning_rules`, supplier id → name); Modify `backend/inventory/stock_defaults_service.py` (CRUD writes `planning_rules` only; `build_rule_index` reads `planning_rules` and returns today's shape; until a tenant's backfill is `done`, reads fall back to `stock_defaults`), `backend/inventory/signal_thresholds.py`, `backend/inventory/service_target.py` (storage → `planning_rules`), `backend/fulfillment/data.py` (its direct `SELECT … FROM stock_defaults` → `rules_store.rule_index`), `backend/tenants/data_export.py` (exports `planning_rules`; keeps the frozen `stock_defaults` sheet labelled legacy). Test `backend/tests/test_planning_rules_store.py`.

**Rollback:** run `planning_rules_to_stock_defaults.py` before rolling the code back; `stock_defaults` is never dropped in this wave.

**DDL:** `planning_rules(id TEXT PK, tenant_id FK CASCADE, scope_type TEXT NOT NULL CHECK (scope_type IN ('sku_location','sku','supplier_location','supplier','category','location_role','global')), scope_key TEXT NOT NULL DEFAULT '', param TEXT NOT NULL, value JSONB NOT NULL, source TEXT NOT NULL, set_by_user TEXT, created_at, updated_at, UNIQUE(tenant_id, scope_type, scope_key, param))`. scope_key: sku code; `<sku>|<location>`; supplier id; `<supplier_id>|<location>`; category `normalise_key(name)`; role; `''`. One-off copy of `stock_defaults` (every non-null field and threshold/service-target column → one row, source `user`); supplier text → supplier id via `stockai_name_key`; unmatched → `scope_key = 'name:<key>'` + issue `planning.rule.unmatched_supplier` in a `data_loads` migration row.

**Interfaces (produces):** `list_rules(tenant_id) -> list[dict]`; `set_rule(tenant_id, scope_type, scope_key, values: dict[str, Any], *, user_id, source="user") -> list[dict]`; `delete_rules(tenant_id, scope_type, scope_key, params: Sequence[str] | None = None) -> int`; `rule_index(tenant_id) -> dict[str, dict[str, dict[str, tuple[Any, str]]]]`.

- [ ] **1. Failing tests:** `test_copy_from_stock_defaults_idempotent`, `test_supplier_rule_keyed_by_id`, `test_unmatched_supplier_reported`, `test_facade_set_stock_default_writes_planning_rules_only` (stock_defaults row count unchanged), `test_build_rule_index_shape_unchanged`, `test_reads_fall_back_until_backfill_done`, `test_fulfillment_outlook_reads_new_rules`, `test_export_contains_planning_rules`, `test_rollback_script_round_trip` (rules → stock_defaults → `build_rule_index` equal), `test_rule_change_makes_status_stale`, existing `tests/test_signal_thresholds*.py`, `tests/test_service_target*.py`, `tests/test_stock_defaults*.py` green.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS.
- [ ] **5. Commit** `refactor(planning): one planning_rules store keyed by supplier id`.

## Task 35: B1-04 ParamResolver

**Lane:** RES · **Effort:** M · **Goal:** every planning parameter resolved through one precedence with its source and scope (CORE-02; R7, R22).

**Files:** Create `ForecastingCore/forecasting_core/policy/params.py`, `backend/planning/resolver.py`. Tests `ForecastingCore/tests/test_policy_params.py`, `backend/tests/test_param_resolver.py`.

**Interfaces (produces):**
- FC: `SCOPE_ORDER = ("sku_location","sku","supplier_location","supplier","category","location_role","global","preset","system")`; `@dataclass(frozen=True) ParamSpec(name, kind, minimum, maximum, system_default)`; `PARAMS: dict[str, ParamSpec]` = `lead_time_days 15`, `lead_time_std_days None` (system = `0.2·L`, R10), `review_period_days 7`, `service_level 0.95`, `service_target "cycle"`, `moq 1`, `pack_size None`, `holding_cost_pct 0.20`, `order_now_factor 0.5`, `overstock_factor 3.0`, `min_qty 0`, `display_min_qty 0`, `max_qty None`, `safety_stock_qty None`, `safety_stock_days None`, `supply_type "buy"`, `planning_status "plan"`, `production_lead_time_days None`, `lane_lead_time_days 1` and `lane_lead_time_std_days 0` (R34; system value labelled `default`); `ASSUMED_SOURCES`; `@dataclass(frozen=True) Candidate(value, source, scope, detail=None)`; `@dataclass(frozen=True) Resolved(value, source, scope, detail, assumed: bool)`; `pick(candidates: Sequence[Candidate]) -> Resolved` (first non-None in `SCOPE_ORDER`); `resolve_lead_time(candidates, *, learned: float | None, pinned: Candidate | None) -> Resolved` (pinned > learned > pick).
- Backend: `@dataclass ParamContext(sku: str, location: str | None = None, supplier_id: str | None = None, supplier_name: str | None = None, category: str | None = None, location_role: str | None = None, abc_class: str | None = None, xyz_class: str | None = None, stock_row: dict | None = None)`; `class ParamResolver: for_tenant(cls, tenant_id, *, patch: dict | None = None, fallback_overrides: dict | None = None) -> ParamResolver; resolve(self, param: str, ctx: ParamContext) -> Resolved; resolve_all(self, ctx: ParamContext, params: Sequence[str] = tuple(PARAMS)) -> dict[str, Resolved]`.

**Sources per scope (loaded once per tenant):** sku_location = `inventory_stock` value with `*_set_by` + E06 row of the primary supplier with `location_code`; sku = `planning_rules` sku + E06 primary row without location; supplier_location = `planning_rules` + supplier lane (Task 16); supplier = `planning_rules` + supplier card (`lead_time_days` with `lead_time_set_by`, `lead_time_std`, `review_period_days`, `lead_time_pinned`); category, location_role, global = `planning_rules`; a supplier rule stored as `name:<key>` (Task 34, card-less supplier) matches a row whose `normalise_key(stock_row.supplier) == <key>`; lane params: the lane's own value (`transfer_lanes`, source as stored) at supplier_location scope, then location_role rule, preset, system; preset = empty until Task 48; `fallback_overrides` (the request's `service_level`, R22) sits just above system and reports source `default`; learned (`lead_time_stats`, `get_effective_review_periods`) per R7 (review period: declared > learned > system, today's order).

- [ ] **1. Failing tests:** FC `test_pick_first_non_none_in_scope_order`, `test_pinned_beats_learned_beats_configured`. Backend `test_lead_time_ladder` (values 10/12/14/20/25 at sku_location/sku/supplier/category/global; delete one level at a time → 10,12,14,20,25,15-default), `test_supplier_rule_by_id_matches_free_text_name` ("Distribuidora Pérez " on the stock row), `test_sigma_default_is_fifth_of_lead_time` (L 15 → 3.0, source default), `test_name_keyed_rule_matches_cardless_supplier` (rule `name:distribuidora perez`, stock row supplier "Distribuidora Pérez " with no supplier card → rule applies), `test_lane_lead_time_resolution` (configured lane 2 → 2/`file`; none → 1/`default`), `test_request_service_level_only_at_system`, `test_assumed_flag`, `test_for_tenant_query_count_bounded` (≤ 12 queries for 10 or 1,000 SKUs).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` → PASS.
- [ ] **5. Commit** `feat(planning): ParamResolver with scoped precedence and provenance`.

## Task 36: B1-05 Resolver wired into the status computation

**Lane:** SVC · **Effort:** M · **Goal:** both status paths read every parameter from one resolver; numbers identical; rows say which inputs are assumed.

**Files:** Modify `backend/inventory/service.py` (`_compute_inventory_status`, `get_inventory_status_by_warehouse`, `build_explanation` callers), `backend/inventory/setup_gaps_service.py`, `backend/inventory/service_level_classes.py`, `backend/inventory/purchase_plan_service.py` (read params via resolver), `Frontend/src/lib/api.ts` (row type fields). Test `backend/tests/test_status_resolver_wiring.py`.

**Behaviour:** one `ParamResolver.for_tenant` per pass (with `patch` for the signal-threshold preview and `fallback_overrides={"service_level": service_level}`); `service_target` is resolved **per row** (today's tenant-level setting is the `global` rule, so numbers do not move; a location-role rule or preset can now differ per row); rows keep every field and gain `<param>_scope` for lead time, σ_L, review period, service level, MOQ, thresholds, plus `assumed_inputs: list[str]` (sorted params in `DATA_AND_DECISION_PARAMS = (lead_time_days, lead_time_std_days, review_period_days, service_level, moq, pack_size)` whose source ∈ ASSUMED_SOURCES and not confirmed) and `missing_inputs: list[str]` (`unit_cost` when absent). The old resolver helpers in service.py are deleted once unused.

**Golden:** numbers identical; new keys added to `ALLOWED_NEW_FIELDS.json`.

- [ ] **1. Failing tests:** `test_assumed_inputs_for_unconfigured_sku` (row `assumed_inputs == ["lead_time_days","lead_time_std_days","moq","pack_size","review_period_days","service_level"]`), `test_assumed_inputs_empty_when_all_declared`, `test_missing_unit_cost_listed`, `test_by_warehouse_path_uses_resolver` (supplier rule by id moves the per-warehouse lead time), `test_service_target_resolved_per_row` (a `location_role=store` rule `fill_rate` → store rows use fill rate, the CEDIS row keeps cycle); the resolver's loader functions are appended to `test_the_tables_the_computation_reads_are_all_watched`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `tests/test_status_snapshot.py tests/test_setup_gaps*.py tests/test_service_level_classes*.py` + `TSC` → PASS.
- [ ] **5. Commit** `refactor(planning): status reads every parameter from the resolver`.

## Task 37: B1-06 New policy inputs

**Lanes:** SVC, RES · **Effort:** M · **Goal:** item×supplier terms, pinned lead times, E08 pins and the new scopes reach the numbers; `holding_cost_pct` is wired (R7, R21).

**Files:** Modify `backend/planning/resolver.py`, `backend/inventory/service.py` (SS/ROP/quantity honour pins), `backend/inventory/optimizer_service.py`, `backend/inventory/price_break_service.py`, `backend/inventory/purchase_plan_service.py` (holding cost via resolver). Test `backend/tests/test_policy_new_inputs.py`.

**Behaviour:** E06 primary-supplier `lead_time_days`, `moq`, `pack_size`, `lead_time_std_days`, `unit_cost` enter at sku (or sku_location when the E06 row has `location_code`); `lead_time_pinned` (supplier card or E06) beats learned; `safety_stock_qty` pin → SS = value; `safety_stock_days` → SS = days × `avg_daily_eff`; `display_min_qty` floors SS like `min_stock` (max of both); `max_qty` caps the order so position + order ≤ max_qty; `holding_cost_pct`: rule > session `business_cfg` > preset > 0.20.

**Golden:** identical (fixtures set none of these).

- [ ] **1. Failing tests:** `test_e06_lead_time_beats_supplier_card` (7 vs 12 → 7, source file, scope sku), `test_pinned_supplier_beats_learned` (7 pinned vs 12 learned → 7), `test_safety_stock_qty_pin` (SS 50 and ROP = d·(L+R)+50 for d=10, L=7, R=7 → 190), `test_safety_stock_days_pin` (3 days, d=10 → SS 30), `test_display_min_floors_ss` (40 vs 25 → 40), `test_max_qty_caps_order` (position 100, need 400, max 300 → 200), `test_category_holding_cost_rule_reaches_price_breaks`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + optimizer/price-break tests → PASS.
- [ ] **5. Commit** `feat(planning): item-supplier terms, pins and holding cost reach the numbers`.

## Task 38: B1-07 Slim service.py

**Lane:** SVC · **Effort:** M · **Goal:** one per-row evaluation shared by the aggregate and per-warehouse paths; `service.py` keeps orchestration only.

**Files:** Create `backend/planning/evaluate.py`; Modify `backend/inventory/service.py` (also extracts `alert_candidates(rows: list[dict]) -> list[dict]` from the inline filter in `run_daily_inventory_alerts`), `backend/inventory/status_snapshot.py` + `backend/inventory/status_snapshot_v2_migrations.py` (`inventory_status_snapshot` ADD `inputs JSONB`: the row's `RowInputs` + resolved params, written at refresh, never returned by `read_status`), `backend/tests/golden/capture.py` (`alert_candidates` now calls the extracted function). Test `backend/tests/test_planning_evaluate.py`.

**Interfaces (produces):** `@dataclass RowInputs(current_stock, incoming_eligible, avg_daily, avg_daily_eff, avg_std, risk, risk_scale, lead_time, lead_time_std_days, review_period_days, period, service_target, min_stock, shelf …)` (exactly the inputs both paths pass today); `@dataclass RowNumbers(position_qty, coverage_days, position_coverage_days, safety_stock, safety_stock_method, reorder_point, reorder_point_days, signal, recommended_qty, covered_by_incoming, service_target_used, …)`; `evaluate_row(inputs: RowInputs, params: Mapping[str, Resolved], thresholds: Mapping[str, float]) -> RowNumbers`; `RowInputs.to_json()/from_json()` (round trip exact); `status_snapshot.read_inputs(tenant_id, session_id, skus) -> dict[str, tuple[RowInputs, dict]]` (used by readiness exposure, Task 30).

**Behaviour:** both status paths call `evaluate_row`; `service.py` is at least 600 lines shorter than at task start (`wc -l` in the commit body).

**Golden:** identical.

- [ ] **1. Failing tests:** `test_evaluate_row_reproduces_golden_rows` (three F1 rows: inputs captured from the golden fixture → numbers equal golden), `test_snapshot_inputs_round_trip` (`evaluate_row(*read_inputs(...))` equals the stored row), `test_alert_candidates_extracted_equals_inline_filter`. **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `tests/test_no_pandas_in_backend.py` + every `tests/test_inventory*.py` → PASS. **5. Commit** `refactor(planning): one row evaluation for both status paths`.

## Task 39: B1-08 Planning-rules routes and UI

**Lane:** — · **Effort:** M · **Goal:** a person sets rules per supplier, category, location role, location, SKU or globally, previews the effect, and reads "where did this number come from" (roadmap B1 hygiene; R22).

**Files:** Create `backend/api/v1/planning_rules.py` (tag `planning-rules`, EXPOSED): `GET /planning/rules`, `PUT /planning/rules` (`{scope_type, scope_key, values}`), `DELETE /planning/rules` (`scope_type, scope_key, params?`), `POST /planning/rules/preview` (affected SKU count + 8-row sample of signal changes, using `count_affected_skus` and `ParamResolver(patch=…)`), `GET /planning/resolve?sku=&location=` (resolved params with source/scope/detail); Modify `backend/main.py`, `public_surface.py`; Frontend: Configuración › "Reglas de planificación" (`Frontend/src/components/settings/PlanningRules.tsx`, mounted in `Frontend/src/app/configuracion/page.tsx`): scope picker (supplier by id, category, role, location, SKU), param editors with the `PARAMS` bounds, preview before save; the company service level preference is the global `service_level` rule here. Test `backend/tests/test_planning_rules_api.py`.

**i18n:** `planningRules.*` (scopes, params, preview, saved), `planningRules.param.<name>` for every `PARAMS` name.

- [ ] **1. Failing tests:** `test_put_rule_permission_pair` (viewer 403 + DB unchanged; analyst 200 + DB row), `test_delete_rule_permission_pair`, `test_preview_is_read_only`, `test_resolve_reports_source_and_scope`, `test_out_of_bounds_value_422`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + public-surface/MCP tests + `TSC` → PASS. **5. Commit** `feat(planning): rules by supplier, category, role, location and SKU`.

## Task 40: B0-INT Contract data reaches the status computation

**Lane:** SVC · **Effort:** M · **Goal:** expected arrival, lifecycle/planning status, supersessions, demand settings and item master attributes change the semáforo where present (unknown stock and closed lines already did, Task 12a).

**Files:** Create `ForecastingCore/forecasting_core/policy/ordering.py` (`ordering_blocked_reason(*, lifecycle_status: str | None, planning_status: str | None, superseded_on: date | None, today: date) -> str | None` — the blocking rule is maths, so it lives in FC); Modify `backend/inventory/service.py` (`incoming_split`, both status paths, alert/briefing/webhook/PO candidate filters, `build_explanation`: a line naming the returns policy and the flows counted as demand from Task 20a's settings), `backend/contract/apply_supply_orders.py` (`derive_expected_date` uses `ParamResolver`). Test `backend/tests/test_status_contract_inputs.py`.

**Behaviour:** a PO line with `expected_date` uses it as its expected arrival for the Wave A eligibility rule (else PO date + L, unchanged); `items.lifecycle_status = 'discontinued'` or E08 `planning_status ∈ {do_not_reorder, phase_out, not_stocked}` or an item superseded with `effective_date ≤ today` → `recommended_qty = 0`, `ordering_blocked_reason` set, never an email/briefing/webhook/PO candidate (signal still shown); store→location matching uses `code`, then `normalise_key`; display name/category fall back to `items` when the stock row lacks them.

**Golden:** identical (fixtures carry no contract data).

- [ ] **1. Failing tests:** `test_expected_date_within_protection_interval_counts` (today 2026-12-14, L+R = 14, expected 12-15 → covered), `test_expected_date_beyond_does_not` (2027-02-01 → still PEDIR_*), FC `test_ordering_blocked_reason_table`, `test_discontinued_never_ordered`, `test_explanation_names_returns_policy`, `test_item_master_edit_makes_status_stale`, `test_superseded_item_blocked_after_effective_date`, `test_store_matches_location_code`.
- [ ] **2. Run** → FAIL. **3. Implement** (append the new reader functions — items, item_supersessions, settings — to `test_the_tables_the_computation_reads_are_all_watched`). **4. Run** + `ET` + `GOLD` → PASS. **5. Commit** `feat(planning): contract data reaches the semáforo`.

## Task 41: B2-03 Supply type and learned demand shares

**Lane:** — · **Effort:** M · **Goal:** per item×location supply type defaults and demand shares learned from history (CORE-04 model, RET-02).

**Files:** Create `ForecastingCore/forecasting_core/policy/{supply.py, demand_share.py}`, `backend/planning/shares.py`; Modify `backend/planning/shares_migrations.py` (`demand_shares(tenant_id, sku, location, share, units, window_end, computed_at, PK(tenant_id, sku, location))`, `STATUS_INPUT_TABLES = ("demand_shares",)`), `backend/dataframes/sales_ledger.py` (`units_by_sku_location(tenant_id, days: int) -> dict[tuple[str, str], float]`, ledger first, else the active session dataset's store column). Tests `ForecastingCore/tests/test_policy_supply_share.py`, `backend/tests/test_demand_shares.py`.

**Interfaces (produces):** `default_supply_type(*, has_parent: bool, receives_from_suppliers: bool | None, has_routing: bool) -> tuple[str, str]` (`transfer`/`derived` when parent and not receiving from suppliers; `make`/`derived` with a routing; else `buy`/`default`); `learn_shares(units: Mapping[tuple[str, str], float], ranged: Mapping[tuple[str, str], bool] | None = None) -> dict[tuple[str, str], float]`; `refresh_shares(tenant_id, window_days: int = 180) -> int` (called after E10/E11 applies and dataset materialisation; reads the ledger through the active planning dataset's lineage, R29; the table write bumps status); `shares_map(tenant_id) -> dict[tuple[str, str], float]`.

- [ ] **1. Failing tests:** `test_learned_shares_60_30_0` (→ 2/3, 1/3, 0), `test_not_ranged_is_zero`, `test_supply_type_defaults` (3 cases), `test_refresh_writes_table` (DB).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` → PASS. **5. Commit** `feat(planning): supply type defaults and demand shares learned per location`.

## Task 42: B2-06 Calendars in the policy

**Lane:** RES · **Effort:** S · **Goal:** supplier order weekdays and store delivery weekdays derive the review period; working-day calendars exist for expected dates (CORE-20; applied to dates in Task 43).

**Files:** Create `ForecastingCore/forecasting_core/policy/calendar.py`, `backend/planning/calendars.py`; Modify `backend/planning/resolver.py`. Tests `ForecastingCore/tests/test_policy_calendar.py`, `backend/tests/test_calendars_policy.py`.

**Interfaces (produces):** `review_period_from_weekdays(mask: int) -> float | None` (mean gap between consecutive order days, wrapping the week); `next_working_day(d: date, is_working: Callable[[date], bool]) -> date`; backend `calendar_for(tenant_id, location: str | None) -> Callable[[date], bool]` (E04 rows; else the country holidays of `backend/inventory/recurring_delivery_dates.py` — the same source deliveries already use — plus closed days: stores Sunday, plants Saturday–Sunday, as `preset` only when a profile is declared, else none).

**Behaviour:** review period precedence for a supplier: declared > learned > derived from `order_weekdays` (source `derived`) > preset > 7. For a location supplied by a lane (supply type `transfer`): lane `delivery_weekdays` → `review_period_from_weekdays` (source `derived`) at sku_location scope.

- [ ] **1. Failing tests:** `test_lun_jue_is_3_5`, `test_single_weekday_is_7`, `test_every_day_is_1`, `test_holiday_shift`, `test_review_period_derived_from_weekdays` (source derived), `test_store_review_period_from_lane_delivery_days` (lane delivers Mon/Thu → 3.5), `test_mx_independence_day_is_not_working` (`calendar_for` with country MX → 2027-09-16 False), `GOLD` unchanged.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` + `GOLD` → PASS. **5. Commit** `feat(planning): order weekdays and calendars in the policy`.

## Task 43: B2-04 Status uses shares, supply type and lanes

**Lanes:** SVC, RES · **Effort:** M · **Goal:** per-location demand from learned shares, transfer items planned as transfers with lane lead times, unmatched stores reported (CORE-03/04, RET-02; R18).

**Files:** Modify `backend/inventory/service.py` (per-warehouse path, `_network_transfer_pass`; lane lead time and σ read from `ParamResolver` `lane_lead_time_days`/`lane_lead_time_std_days`, R34, never from `lane_for` directly), `backend/planning/resolver.py` (lane params wired to Task 16's lane data), `backend/contract/apply_supply_orders.py` + `backend/inventory/transfer_lane_service.py` (expected dates and lane ETAs shifted with `next_working_day(calendar_for(destination))`), `backend/inventory/warehouse_service.py` (`get_demand_shares` returns `(shares, source)`), `api.ts`. Test `backend/tests/test_status_locations.py`.

**Behaviour:** per-warehouse demand share: declared `demand_share` anywhere in the tenant → today's model (source user); else learned `shares_map` (source learned); else today's default-warehouse rule. Rows gain `supply_type`, `supply_type_source`, `source_code`, `demand_share`, `demand_share_source`. `transfer` rows: suggestion is a transfer proposal from `source_code` (parent by default) with L = lane lead time (`lead_time_source` = lane source); `buy` at a store → PO line with the store as ship-to. Stores in sales matching no location → `unmatched_locations: [{name, rows}]` in the status meta/summary, never dropped. (σ scaling for small stores is C3, unchanged here.)

**Golden:** identical (F2 has declared shares).

- [ ] **1. Failing tests:** `test_learned_share_drives_per_store_demand`, `test_transfer_item_proposes_transfer_with_lane_lead_time` (lane 2 days, source file), `test_dsd_item_at_store_is_po`, `test_unmatched_store_listed`, `test_expected_date_shifts_past_holiday` (MX store, derived expected 2027-09-16 → 2027-09-17), `test_lane_rule_by_role_reaches_store_rows` (`location_role=store` rule `lane_lead_time_days=3` with no lane row → 3, scope `location_role`), `test_shares_change_makes_status_stale`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `TSC` → PASS. **5. Commit** `feat(planning): per-location demand, transfers and lane lead times in the semáforo`.

## Task 44: B2-05 Stock buckets, location capabilities, intercompany

**Lane:** SVC · **Effort:** M · **Goal:** held, reserved, consigned and recalled stock count correctly; transfers respect temperature classes and legal entities (CORE-16, CORE-22, CORE-35).

**Files:** Create `ForecastingCore/forecasting_core/policy/availability.py` (`available_qty(*, on_hand: float, quality_hold: float | None, reserved: float | None, reserved_overlaps_orders: bool, blocked_lot_qty: float, consigned_in: float | None) -> AvailabilityResult(available: float, owned_capital_qty: float)` — R33); Modify `backend/inventory/service.py` (reads the R33 bucket columns from `inventory_stock`, calls `available_qty`; transfer pass), `backend/inventory/transfer_service.py` (intercompany flag; `legal_entities` for names/currency). Tests `ForecastingCore/tests/test_policy_availability.py`, `backend/tests/test_status_buckets.py`.

**Behaviour:** available = on hand − `quality_hold_qty` − `reserved_qty` (subtracted only when the load manifest said it does not overlap E14 open orders; stored as `reserved_overlaps_orders` in the E11 recipe) − lots `quarantine|blocked|recalled` + consigned-in (usable, zero capital); NULL buckets = not reported = today's arithmetic; stock at a `customer_site` location is excluded from network availability and from transfer donors, included in owned value; transfer proposals never send an item with `temp_class` to a location lacking it (`transfer_blocked_reason = 'temp_class_unsupported'`); a transfer between locations of different `legal_entity` is `intercompany: true` with `transfer_price = items.standard_cost` (source derived).

**Golden:** identical.

- [ ] **1. Failing tests:** `test_buckets_position_and_capital` (100 own available + 10 damaged hold + 20 consigned-in → available 120, capital 100 × cost), `test_recalled_lot_not_available`, `test_customer_site_not_a_donor`, `test_frozen_item_not_sent_to_ambient_store`, `test_intercompany_transfer_flagged_with_price`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `feat(planning): stock buckets, location capabilities and intercompany transfers`.

## Task 45: B3-01 Protocols and ModuleManifest

**Lane:** MIG · **Effort:** M · **Goal:** modules contribute through core Protocols registered by a manifest; adding a module edits no core file (CORE-06/07; R26).

**Files:** Create `backend/planning/{protocols.py, registry.py}`, `backend/modules/manifest.py`, `backend/modules/loader.py`, `backend/modules/{quality,procurement,pricing}/manifest.py`; move `backend/api/v1/{quality,procurement,pricing}.py` → `backend/modules/<key>/api.py`; Modify `backend/modules/registry.py` (`MODULES` derived from manifests), `backend/db/migrations.py` (module migrations and status tables from manifests, same position), `backend/main.py` (module routers from manifests). Tests `backend/tests/test_module_manifests.py`, `backend/tests/test_core_never_imports_modules.py`, fixture `backend/tests/fixtures/migration_names_before_b3.json` (captured in step 1). Tests that import `backend.api.v1.{quality,procurement,pricing}` are updated to the new paths — no compatibility shims.

**Interfaces (produces):**
```python
class DemandSource(Protocol):
    key: str
    covers_flows: frozenset[str]
    def demand(self, tenant_id: str, ctx: "PlanningContext") -> Iterable["DemandLine"]: ...
class SupplySource(Protocol):
    key: str
    def supply(self, tenant_id: str, ctx: "PlanningContext") -> Iterable["SupplyLine"]: ...
```
`@dataclass DemandLine(sku, location, qty_per_day: float, date_from: date, date_to: date, source_key: str, provenance: dict)`; `@dataclass SupplyLine(sku, location, qty: float, expected_date: date | None, source_key: str, provenance: dict)`; `@dataclass PlanningContext(today: date, skus: frozenset[str] | None, locations: frozenset[str] | None, period: str)`; `register_demand_source(src, *, module_key: str | None = None)`, `register_supply_source(...)`, `demand_sources_for(tenant_id) -> list[DemandSource]`, `supply_sources_for(tenant_id) -> list[SupplySource]` (module sources only when that module is enabled); `@dataclass(frozen=True) ModuleManifest(key, route, routers=(), migrations=(), status_input_tables=(), demand_sources=(), supply_sources=(), contract_entities=())`; `load_manifests() -> tuple[ModuleManifest, ...]`.

- [ ] **1. Failing tests:** `test_modules_list_unchanged` (keys/routes), `test_migration_names_unchanged` (ordered names equal the fixture), `test_fake_manifest_source_only_when_enabled`, `test_core_never_imports_modules` (grep: no `backend.modules.<key>` import outside `backend/modules/`), `test_module_switch_makes_status_stale` (enable/disable → `ensure_fresh` recomputes), module API tests (`tests/test_quality*.py`, `test_procurement*.py`, `test_pricing*.py`) green after their imports are updated.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + public-surface/MCP tests → PASS. **5. Commit** `refactor(modules): manifests and planning protocols; core never imports a module`.

## Task 46: B3-02 Core sources through the registry

**Lane:** SVC · **Effort:** M · **Goal:** forecast, committed demand, POs and transfers become registered sources; a module source changes only what it declares.

**Files:** Create `backend/planning/sources/{forecast.py, committed.py, purchase_orders.py, transfers.py}` (registered at import by `backend/planning/sources/__init__.py` discovery); Modify `backend/inventory/service.py` (demand = Σ demand sources, incoming = Σ supply sources, each with provenance on the row: `demand_sources: [{key, qty_per_day}]`, `supply_sources: [{key, qty}]`). Test `backend/tests/test_planning_sources.py`.

**Behaviour:** counted-once: a source declares `covers_flows`; the forecast source drops flows covered by another active source at the same location (hook used by Wave C/D; no core source triggers it yet).

**Golden:** identical (+ the two provenance keys in `ALLOWED_NEW_FIELDS.json`).

- [ ] **1. Failing tests:** `test_fake_demand_source_adds_to_one_sku` (enabled test module adds 5/day to one SKU → that row's `avg_daily_eff` +5 with provenance; every other row equals golden), `test_disabled_module_changes_nothing`, `test_covers_flows_excludes_forecast`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `refactor(planning): demand and supply come from registered sources`.

## Task 47: B3-03 Module contract entities through manifests

**Lane:** PIPE · **Effort:** S · **Goal:** a module's entities (E18, E19, E22, E23, E25–E32) load only while the module is on (contract principle 10).

**Files:** Create `backend/contract/entities_runtime.py` (`active_entities(tenant_id) -> dict[str, EntitySpec]` = core entities with an applier + `contract_entities` of enabled manifests); Modify `backend/contract/loads.py` (`listable_entities` delegates to `active_entities`; module entity while off → 409 `module_not_enabled`, params `module`), `backend/contract/templates.py` (templates for an enabled module's entities, labelled "requiere el módulo X"; bundles add them only for enabled modules, R30), `backend/contract/batches.py` (module files in a ZIP accepted when the module is on). Test `backend/tests/test_module_entities.py`.

- [ ] **1. Failing tests:** `test_module_entity_refused_when_off` (DB: no load row), `test_module_entity_accepted_when_on` (fake manifest declares E22 with a test applier), `test_entities_route_lists_module_entity_only_when_on`, `test_module_template_served_only_when_on`, `test_core_entities_unaffected`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS. **5. Commit** `feat(contract): module entities register through manifests`.

## Task 48: B4-01 Business profile and the preset layer

**Lane:** RES · **Effort:** M · **Goal:** `tenants.settings.business_profile` (combinable, with segments) feeds a `preset` layer in the resolver with the exact §6 values (CORE-01; R11, R12).

**Files:** Create `ForecastingCore/forecasting_core/policy/presets.py`, `backend/profiles/service.py`; Modify `backend/planning/resolver.py`. Tests `ForecastingCore/tests/test_policy_presets.py`, `backend/tests/test_profiles_presets.py`.

**Interfaces (produces):** `PROFILES = ("distribute","retail","manufacture")`; `SEGMENTS` (the 17 of §6.2: `grocery_fresh, pharmacy, hardware, fashion, convenience, electronics, cpg_distribution, pharma_distribution, food_cold_chain, autoparts, agro_inputs, importer, food_beverage, plastics_packaging, chemicals, garments, contract_manufacturing`); `SEGMENT_ALIASES = {"beverages": "food_beverage"}` (R35); `PRESETS: dict[str, dict[str, PresetValue]]` and `SEGMENT_OVERLAYS` (every §6.1/§6.2 row as data; `PresetValue(value, unverified: bool)` — † rows `unverified=True`); the `distribute` base preset equals today's system values exactly (R11); `SERVICE_MATRIX_ABC_XYZ` (the §6.1 matrix, A·X .98 … C·Z .90) applied only when `service_matrix == "abc_xyz"`; `preset_for(param, *, profiles, segments, service_matrix: str | None, location_role, abc_class, xyz_class) -> Candidate | None` (R11 B·Y fallback, R12 combine; retail presets cover `lane_lead_time_days` 2†, `lane_lead_time_std_days` 0.5†, `display_min_qty`, `service_target=fill_rate` at stores, `overstock_factor` 2.0† at stores); backend `get_profile(tenant_id) -> dict`, `set_profile(tenant_id, user_id, profiles: list[str], segments: list[str], service_matrix: str | None = None) -> dict` (unknown → 422 `profile_unknown` / `segment_unknown`; calls `status_snapshot.bump` in the same transaction).

**Behaviour:** resolver preset layer reads the tenant's profile once per pass; no profile → no layer. Values not consumed yet in Wave B (granularity, horizon, flows, ageing buckets, time fences, phantom detector…) are data only, exposed by `GET /profiles/presets` (Task 49).

**Golden:** identical (no fixture declares a profile; and F1 with `distribute` declared also equals golden).

- [ ] **1. Failing tests:** FC `test_distribute_base_preset_equals_system_values`, `test_service_matrix_values` (A·X 0.98, B·Y 0.95, C·Z 0.90 when `service_matrix="abc_xyz"`), `test_retail_store_fill_rate_values`, `test_combined_service_is_max_review_is_min`, `test_overstock_factor_by_role` (store 2.0 retail, warehouse 3.0 distribute), `test_dagger_values_flagged_unverified`, `test_beverages_alias`. Backend `test_no_profile_no_preset_layer`, `test_declaring_distribute_moves_no_number` (F1 golden capture with `distribute` declared equals F1 golden), `test_matrix_opt_in_changes_A_X_service_level` (0.95 → 0.98, source preset), `test_retail_store_rows_use_fill_rate_and_lane_preset` (store row: `service_target=fill_rate`, `lane_lead_time_days=2`, both `preset`), `test_set_profile_makes_status_stale`, `test_unknown_profile_422`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` + `GOLD` → PASS. **5. Commit** `feat(profiles): business profiles as a preset layer`.

## Task 49: B4-02 Profile preview, apply, confirm

**Lane:** — · **Effort:** S · **Goal:** a company sees what a profile changes before choosing it; removing a profile reverts only preset values (CORE-01; R23).

**Files:** Create `backend/api/v1/profiles.py` (tag `profiles`, EXPOSED): `GET /profiles`, `GET /profiles/presets`, `POST /profiles/preview` (`{profiles, segments}` → `[{param, from, to, skus}]` using `ParamResolver` over stock rows + classes from the latest snapshot; read-only), `PUT /profiles` (admin; `{profiles, segments, service_matrix}`; activity `profile.changed`; the preview shows the ABC×XYZ matrix as a separate opt-in line, R11), `POST /profiles/confirm` (`{params}` → copies preset values into `planning_rules` at their scope with source `user`); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_profiles_api.py`.

- [ ] **1. Failing tests:** `test_preview_distribute_shows_no_change_and_offers_matrix` (distribute alone → zero changes; the matrix line lists "N SKUs change service_level 0.95→0.98"), `test_preview_read_only`, `test_put_profile_admin_only` (viewer 403, analyst 403, admin 200 + `tenants.settings` DB), `test_remove_profile_reverts_preset_keeps_confirmed`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + public-surface tests → PASS. **5. Commit** `feat(profiles): preview, apply and confirm a business profile`.

## Task 50: B4-03 Class pre-pass

**Lane:** SVC · **Effort:** S · **Goal:** ABC/XYZ classes are known before parameters resolve, so the preset matrix applies inside the same pass.

**Files:** Modify `backend/inventory/service.py` (classes computed in a pre-pass over demand value and CV, passed into `ParamContext`; the classes emitted on rows are the pre-pass classes). Test `backend/tests/test_class_prepass.py`.

**Golden:** identical (`abc_class`/`xyz_class` equal golden).

- [ ] **1. Failing test:** `test_matrix_preset_applied_in_same_pass` (declared distribute with `service_matrix="abc_xyz"`: an A·X SKU's SS uses 0.98 in one computation). **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `refactor(planning): classes before parameters`.

## Task 51: B4-04 Onboarding question, vocabulary, menu emphasis, KPI sets

**Lane:** — (mostly frontend) · **Effort:** M · **Goal:** one onboarding question sets the profile; labels and menu order follow the profile; nothing is hidden (§7; CORE-29 skeleton).

**Files:** Frontend onboarding wizard (locate the first-run flow under `Frontend/src/app` / `components/tour`; add one step "¿Qué hace tu empresa?" — multi-select profiles + optional segments, calls `POST /profiles/preview` then `PUT /profiles`), Create `Frontend/src/lib/vocabulary.ts` (`term(concept: VocabConcept, profiles: Profile[]): string` from i18n keys), nav ordering in the layout's menu component, driven by a data file `Frontend/src/lib/menuProfiles.json` (order per §7.2; same items for every combination), checked by `Frontend/scripts/test-menu-profiles.mjs` (`node --test`, like `test:auth`; package script `test:menu`); Create `backend/profiles/kpis.py` (`KPI_SETS`: §7.3 rows as `{key, formula, grain, profiles}`) + `GET /profiles/kpis` in `backend/api/v1/profiles.py`. Test `backend/tests/test_profile_kpis.py`.

**Behaviour:** trial tenants never see the new step; the step is skippable (no profile = today's behaviour).

**i18n:** `onboarding.profile.*`, `profiles.<profile>`, `segments.<segment>` ×17, `vocab.<concept>.<profile>` for the 11 concepts of §7.1, `kpi.<key>.name|formula`.

- [ ] **1. Failing tests:** `test_kpi_sets_per_profile` (distribute includes fill rate units/lines, OTIF; retail includes OSA; manufacture includes capacity utilisation), `test-menu-profiles.mjs` (for all 7 non-empty profile combinations and no profile: the set of menu item ids is identical, only order differs — CORE-01), `TSC` with new keys → FAIL. **2. Implement.** **3. Run** tests + `npm run test:menu` (from the worktree's Frontend via the node_modules junction) + `TSC` → PASS. **4.** Add walk steps to Task 66. **5. Commit** `feat(profiles): onboarding question, vocabulary and KPI sets`.

## Task 52: B4-05 Role and approval templates

**Lane:** — · **Effort:** S · **Goal:** one-click role templates per profile (CORE-27).

**Files:** Create `backend/profiles/role_templates.py` (`ROLE_TEMPLATES`: `comprador`, `jefe_de_tienda` (location-scoped), `planificador_planta`, `jefe_de_bodega`, `gerente` — permission sets from existing permission keys; approval template "store order > 2× suggested needs area manager" in `po_approval_rules` shape); Modify `backend/api/v1/roles.py` (`POST /roles/templates/{key}/install`, admin). Test `backend/tests/test_role_templates.py`.

- [ ] **1. Failing tests:** `test_install_creates_custom_role` (DB), `test_install_idempotent`, `test_install_admin_only` (viewer 403, analyst 403, admin 200), `test_store_manager_requires_warehouse_scope`. **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS. **5. Commit** `feat(profiles): installable role and approval templates`.

## Task 53: B5-01 Per-series forecast table

**Lane:** RUN · **Effort:** M · **Goal:** forecasts stored per series and model, winner flagged, no history duplicated; old sessions backfill lazily (roadmap B5).

**Files:** `backend/forecast_store/migrations.py` (`forecast_series(tenant_id, session_id, series_key, sku, location, model, is_winner BOOLEAN NOT NULL, period, start_date DATE, values DOUBLE PRECISION[], lower DOUBLE PRECISION[], upper DOUBLE PRECISION[], quantiles JSONB, risk JSONB, PRIMARY KEY(tenant_id, session_id, series_key, model))`, index `(tenant_id, session_id) WHERE is_winner`, `STATUS_INPUT_TABLES = ("forecast_series",)`); Create `backend/forecast_store/store.py`, `backend/forecast_store/winners.py` (`best_model_by_sku(rows: list[dict]) -> dict[str, str]`, body moved from `service.py` — `service.py` keeps its own copy until Task 54 replaces it with an import, so this task does not touch the SVC lane; `forecast_store` never imports `service.py`); Modify `backend/workers/runner.py` (after `session_store.set_forecasts`, `write_series`). Test `backend/tests/test_forecast_store.py`.

**Interfaces (produces):** `write_series(tenant_id, session_id, forecasts: dict, winners: Mapping[str, str]) -> int`; `read_series(tenant_id, session_id, *, skus: Iterable[str] | None = None, winners_only: bool = True, models: Iterable[str] | None = None) -> dict[str, dict[str, list[dict]]]` (same shape as `decode_forecasts`, points `{date, value, lower, upper, q…}`); `ensure_backfilled(tenant_id, session_id) -> bool` (decodes the blob once under an advisory lock; winners from `best_model_by_sku` of the session's metrics). The blob keeps being written (sessions are permanent; `tenants/data_export.py` reads it).

- [ ] **1. Failing tests:** `test_round_trip_equals_blob` (`read_series(winners_only=False)` == `decode_forecasts` minus history keys, every float compared with `==`, not approx), `test_winners_helper_matches_service` (`winners.best_model_by_sku` == `service.best_model_by_sku` on the golden fixtures' metrics), `test_winner_matches_best_model_by_sku`, `test_backfill_idempotent`, `test_runner_dual_writes` (tiny training job or the runner's persistence function called directly).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `feat(scale): forecasts stored per series`.

## Task 54: B5-02 Status reads forecast_series

**Lane:** SVC · **Effort:** M · **Goal:** the status pass never decodes the whole blob.

**Files:** Modify `backend/inventory/service.py` (status paths, recommendations, briefing, PDF read winners via `read_series` after `ensure_backfilled`; `best_model_by_sku` becomes `from backend.forecast_store.winners import best_model_by_sku`). Test `backend/tests/test_status_forecast_store.py`.

**Golden:** identical.

- [ ] **1. Failing tests:** `test_status_never_decodes_blob` (monkeypatch `decode_forecasts`/`get_forecasts` to raise during `_compute_inventory_status`), `test_memory_vs_blob_decode` (2,000 series × 6 models × 90 steps: `tracemalloc` peak of the status computation ≤ 25 % of the peak of `decode_forecasts` on the same blob).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `perf(scale): status reads winning series only`.

## Task 55: B5-03 Other forecast consumers

**Lane:** INV-API · **Effort:** M · **Goal:** every other reader uses `forecast_store`.

**Files:** Modify `backend/api/v1/forecasts.py`, `backend/api/v1/inventory.py`, `backend/bi_datasets/service.py`, `backend/forecast_check/service.py`, `backend/inventory/forecast_money.py`, `backend/inventory/optimizer_service.py`, `backend/inventory/setup_gaps_service.py`, `backend/scenarios/service.py`, `backend/whatsapp/tools.py`. Test `backend/tests/test_forecast_readers.py`.

- [ ] **1. Failing test:** `test_only_allowed_modules_decode_blob` (grep: `decode_forecasts`/`get_forecasts` called only from `backend/db/session_store.py`, `backend/forecast_store/store.py`, `backend/tenants/data_export.py`, `backend/scripts/seed_demo.py`). **2. Run** → FAIL. **3. Implement.** **4. Run** + each consumer's existing tests + `GOLD` → PASS. **5. Commit** `perf(scale): every forecast reader uses the per-series store`.

## Task 56: B5-04 Incremental status snapshot

**Lane:** SVC · **Effort:** M · **Goal:** a single-SKU edit recomputes that SKU, not the catalogue (roadmap B5).

**Files:** `backend/inventory/status_snapshot_v2_migrations.py` (`status_input_bumps` ADD `sku TEXT`; `CREATE OR REPLACE FUNCTION status_inputs_bump()` inserting `DISTINCT (tenant_id, sku)` when the changed row has a `sku` key — `to_jsonb(c) ? 'sku'` — else NULL); Modify `backend/inventory/status_snapshot.py` (`refresh`: incremental when every bump since the stored version carries a sku, the distinct count ≤ max(50, 5 % of rows) and `code_hash`, day and key are unchanged; else full), `backend/inventory/service.py` (`_compute_inventory_status(..., skus: set[str] | None = None)`; the class pre-pass runs over all rows (stored demand values for SKUs not in `skus`); every SKU whose ABC/XYZ class changed is **added to the recompute set** — with a class-driven preset (R11 matrix) its parameters, SS, ROP and quantity move, not only its class label). Test `backend/tests/test_status_incremental.py`.

**Golden:** identical.

- [ ] **1. Failing tests:** `test_incremental_equals_full_on_random_edits[F1|F1_distribute_matrix|R1_random200]` (seeded sequence of 20 edits: stock update, PO add, lot add, adjustment, an edit that moves one SKU across an ABC boundary, plus one `planning_rules` edit; after each, snapshot items == full recompute), `test_class_change_recomputes_numbers_under_matrix`, `test_single_sku_edit_recomputes_one_sku` (spy on rows computed), `test_tenant_wide_edit_is_full`, `test_code_change_is_full`, `test_status_150k_series_warm_under_10s` (`@pytest.mark.slow`; 150,000 SKU×location rows seeded set-based; warm `read_status` page + one single-SKU incremental refresh < 10 s — CORE-31; run in Task 66).
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` + `tests/test_status_snapshot.py` → PASS. **5. Commit** `perf(scale): incremental status snapshot per SKU`.

## Task 57: B5-05 Per-warehouse snapshot for location-scoped users

**Lanes:** SVC, INV-API · **Effort:** M · **Goal:** per-warehouse status is snapshotted too, and location-scoped users read it from SQL.

**Files:** Modify `backend/inventory/status_snapshot.py` (generation kind `by_warehouse`, rows keyed `(sku, warehouse)`; same freshness and incremental rules), `backend/inventory/status_snapshot_v2_migrations.py` (`inventory_status_snapshot` ADD `kind TEXT NOT NULL DEFAULT 'aggregate'`, `warehouse TEXT NOT NULL DEFAULT ''` (aggregate rows `''`); drop and re-add its primary key as `(…existing columns…, kind, warehouse, sku)`; the meta table's primary key `(tenant_id, session_id, period, service_level)` gains `kind`; `refresh`, `is_fresh`, `code_hash` handling and `read_status` take `kind`), the per-warehouse read routes in `backend/api/v1/inventory.py` honour `warehouse_scope` in SQL.

**Rollback:** the old primary keys are restorable after deleting `kind <> 'aggregate'` rows (snapshot data is a cache; it can also be truncated). Test `backend/tests/test_status_by_warehouse_snapshot.py`.

**Golden:** identical.

- [ ] **1. Failing tests:** `test_scoped_user_sees_own_warehouses_from_snapshot` (second read computes nothing), `test_by_warehouse_snapshot_equals_live`, `test_aggregate_and_by_warehouse_generations_coexist` (same session/period/service level: both kinds stored, neither evicts the other). **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `perf(scale): per-warehouse snapshot serves location-scoped users`.

## Task 58: B5-06 Training budget by ABC/XYZ

**Lane:** RUN · **Effort:** M · **Goal:** local models for the few series that matter, the global model for the long tail, fewer folds for C — never a model the user did not select (R24).

**Files:** Create `ForecastingCore/forecasting_core/training/budget.py`; Modify `ForecastingCore/forecasting_core/training/router.py` (narrow by plan), `backend/workers/runner.py` (build the plan from history + unit cost, pass it), `backend/sessions/defaults.py` (`models_cfg.training_budget` default = `tenants.settings.training_budget_default`; tenants created after this task get `auto` written at creation, existing tenants have no key = `off`, R24), the session models settings UI (an opt-in toggle "Entrenamiento por prioridad (ABC/XYZ)" for admins) + `translations.ts`. Test `ForecastingCore/tests/test_training_budget.py`.

**Interfaces (produces):** `COST_RANK = {"lstm": 6, "prophet": 5, "sarimax": 4, "arima": 4, "xgboost": 3, "lightgbm": 3, "ets": 2, "croston": 1, "tsb": 1, "global_lgbm": 1}`; `classify_for_budget(history: Mapping[str, Sequence[float]], unit_value: Mapping[str, float] | None = None) -> dict[str, tuple[str, str]]`; `plan_budget(classes, selected_models: Sequence[str], *, n_splits: int) -> dict[str, SeriesPlan(models: tuple[str, ...], n_splits: int, refit: bool)]` — A·X, A·Y: every selected model, `n_splits`, refit; A·Z and B·*: selected minus the two highest `COST_RANK` when ≥ 3 selected, `min(2, n_splits)`; C·* and Z (except A): `global_lgbm` if selected, else the cheapest selected (Croston/TSB if intermittent, else ETS, else cheapest), 1 split, no refit.

- [ ] **1. Failing tests:** `test_plan_never_adds_unselected_models` (property over random selections), `test_tail_gets_global_model`, `test_local_fit_count_drops_70pct` (300 synthetic series: 60 A·X, 240 C/Z; count fits via a trainer hook), `test_a_series_champions_unchanged_vs_off`, `test_every_series_gets_a_forecast`, `test_existing_tenant_default_is_off`, `test_new_tenant_default_is_auto`, `test_opt_in_switches_existing_tenant`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** full `ET` + `GOLD` → PASS. **5. Commit** `perf(scale): training budget by ABC/XYZ class`.

## Task 59: B5-07 Incremental materialisation

**Lane:** RUN · **Effort:** M · **Goal:** a sync that touches one month rewrites one month (no full CSV rewrite per sync).

**Files:** Create `backend/dataframes/dataset_io.py` (`read_dataset_frame(path: str, fmt: str, *, nrows: int | None = None)` and `dataset_preview(...)` — the one way to read a dataset file); Modify `backend/dataframes/materialise.py` (dataset as `storage/<tenant>/datasets/<dataset_id>/month=YYYY-MM.parquet`; `datasets.format = 'parquet_dir'` (column from Task 19); re-materialise only months whose ledger partitions changed), `ForecastingCore/forecasting_core/data/loader.py` (reads a parquet directory), `backend/workers/runner.py` (dataset path handling), and every other reader of dataset files — found with `grep -rn "file_path" backend | grep -i dataset` — switched to `dataset_io` (at least: dataset preview route, `dataframes/analysis.py`, the profiler, guided setup, `tenants/data_export.py` (exports a parquet dir as one CSV), `bi_datasets/service.py`); list them in the commit body. Test `backend/tests/test_materialise_incremental.py`.

- [ ] **1. Failing tests:** `test_sync_of_november_rewrites_only_november` (other parts' mtime unchanged), `test_parquet_dir_frame_equals_csv_frame`, `test_parquet_dir_dataset_previews_and_exports` (preview route, profiler and data export each work on a `parquet_dir` dataset). **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` → PASS. **5. Commit** `perf(scale): materialise only the months that changed`.

## Task 60: B5-08 Vectorised history building

**Lane:** RUN · **Effort:** S · **Goal:** no `iterrows` on the history/forecast paths.

**Files:** Modify `backend/workers/runner.py` (`historical_by_sku`), `ForecastingCore/forecasting_core/engine.py` (forecast dict building), `backend/dataframes/series.py`, `backend/dataframes/analysis.py`. Test `backend/tests/test_vectorised_history.py`, `ForecastingCore/tests/test_engine_forecast_dict.py`.

- [ ] **1. Failing tests:** equivalence on a 2,000-series frame against the old implementation kept as a reference function in the test (outputs `==`), and new time ≤ 50 % of the reference. **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` + `GOLD` → PASS. **5. Commit** `perf(scale): vectorised history and forecast dicts`.

## Task 61: B5-09 Per-tenant fairness in the queues

**Lane:** PIPE (after 47) · **Effort:** S · **Goal:** one tenant's backlog never starves another.

**Files:** Modify `backend/training/queue.py` (`claim`: order by per-tenant rank `ROW_NUMBER() OVER (PARTITION BY tenant_id ORDER BY created_at)`, then tenants with fewer RUNNING jobs, then `created_at`), `backend/contract/jobs.py` (`lease_next_load` same rule), `backend/contract/backfills.py` (`run_next` same rule). Test `backend/tests/test_queue_fairness.py`.

- [ ] **1. Failing tests:** `test_round_robin_between_tenants` (A enqueues 5, then B 1 → claims A, B, A, A, A, A), `test_fewer_running_first`, `test_contract_loads_fair`, existing queue tests green. **2. Run** → FAIL. **3. Implement.** **4. Run** → PASS. **5. Commit** `perf(scale): per-tenant fairness in job and load queues`.

## Task 62: B6-01 ERP receptions and PO status in

**Lane:** — · **Effort:** M · **Goal:** the ERP tells StockAI what arrived and what was closed or cancelled (CORE-32; R17).

**Files:** Modify `backend/po_erp/migrations.py` (`po_erp_inbound(tenant_id, kind, erp_ref, line_ref, payload JSONB, applied_at, UNIQUE(tenant_id, kind, erp_ref, line_ref))`; `inventory_po_items` ADD `fx_rate_at_receipt, fx_variance`), Create `backend/po_erp/inbound.py`, Modify `backend/api/v1/po_erp.py` (`POST /po-erp/receptions`, `POST /po-erp/status`, analyst/write key), `backend/mcp/operations.py` (`DESTRUCTIVE_WRITES` += both). Test `backend/tests/test_po_erp_inbound.py`.

**Behaviour:** lines match by the feed's stable document/line id or the acknowledged ERP number; receptions go through `apply_reception_lines(source="api")` (Task 22) and update `received_qty`/`reception_status` and lead-time learning, never stock; FX at receipt stored with variance vs the PO line's rate (CORE-21); status `closed`/`cancelled` sets `inventory_po_items.line_status` (Task 11), which takes the line out of incoming (Task 12a); idempotent per `(erp_ref, line_ref)`.

- [ ] **1. Failing tests:** `test_reception_completes_line_without_stock_change` (DB), `test_resend_is_idempotent`, `test_cancelled_line_not_incoming` (`incoming_split`), `test_fx_variance` (PO 17.20, receipt 17.90 → 0.70 per USD × qty), `test_permission_pairs`.
- [ ] **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_po_erp*.py` + public-surface/MCP tests → PASS. **5. Commit** `feat(erp): receptions and PO status from the ERP`.

## Task 63: B6-02 Auto-close and double-count guard

**Lane:** SVC · **Effort:** M · **Goal:** a PO received in the ERP is never counted again on top of ERP stock.

**Files:** Modify `backend/inventory/service.py` (`incoming_split`, status meta). Test `backend/tests/test_erp_double_count.py`.

**Behaviour:** a line with an ERP reception, ERP status closed/cancelled, or `closed_by_absence` is not incoming; when a location's stock comes from the ERP (an active inventory_sync profile or an E11 `sync` load in the last 7 days) and no PO feed is configured, open lines past expected + L are listed as `possible_double_count` in the status meta — never auto-closed by guess.

**Golden:** identical.

- [ ] **1. Failing tests:** `test_erp_receipt_then_stock_sync_counts_once` (PO 100 sent; ERP reception; stock sync +100 → position = stock, incoming 0), `test_without_po_feed_warns_not_closes`. **2. Run** → FAIL. **3. Implement.** **4. Run** + `GOLD` → PASS. **5. Commit** `fix(erp): a PO received in the ERP is counted once`.

## Task 64: B6-03 Unit cost learned from invoices, with currency

**Lane:** — · **Effort:** S · **Goal:** matched e-invoice lines keep item×supplier cost current, never overriding a person's value (CORE-21/32).

**Files:** `backend/inventory/cost_learning_migrations.py` (`sku_suppliers` ADD `last_invoice_cost, last_invoice_currency, last_invoice_fx_rate, last_invoice_at, last_invoice_id`); Create `backend/inventory/cost_learning.py` (`learn_cost(tenant_id, sku, supplier_id, *, unit_price, currency, invoice_date, invoice_id, purchase_uom) -> dict`); Modify `backend/inventory/einvoice_service.py` (call it when a line is matched/confirmed). Test `backend/tests/test_cost_learning.py`.

**Behaviour:** `unit_cost_set_by ∈ {NULL, default, file, sync, learned}` → cost = invoice price (converted to purchase UoM), currency = invoice currency, `unit_cost_set_by='learned'`; `user` → kept, `last_invoice_*` stored and `cost_drift_pct` reported; FX rate at invoice date via `backend/fx/service.py`, missing → `fx_missing` flag, no conversion.

- [ ] **1. Failing tests:** `test_file_cost_replaced_by_invoice` (6.80 → 6.90 USD, learned), `test_user_cost_kept_with_drift` (4100 vs 4300 CRC → drift 4.88 %), `test_fx_missing_flag`. **2. Run** → FAIL. **3. Implement.** **4. Run** + `tests/test_einvoice*.py` → PASS. **5. Commit** `feat(erp): item-supplier cost learned from invoices`.

## Task 65: B6-04 OTIF per PO

**Lane:** — · **Effort:** S · **Goal:** on-time-in-full per line, PO and supplier against the promised date.

**Files:** Create `ForecastingCore/forecasting_core/policy/otif.py`; Modify `backend/inventory/reception_service.py` (`get_supplier_scorecard` rows gain `otif_pct`, `otif_lines`, `otif_by_month` over 90 days), the supplier scorecard component under `Frontend/src/components/suppliers/`, `translations.ts`. Tests `ForecastingCore/tests/test_policy_otif.py`, `backend/tests/test_supplier_otif.py`.

**Interfaces (produces):** `line_otif(*, ordered_qty: float, received_qty: float, received_date: date, promised_date: date, accepted_confirmed_qty: float | None = None) -> OtifResult(on_time: bool, in_full: bool)`; `otif_rate(results: Iterable[OtifResult]) -> float | None`. Promised = accepted confirmation date, else `expected_date` (imported, or set at first send for in-app POs with source `derived` — Task 21); lines with neither are excluded from OTIF and counted as `otif_unpromised`; in full = received ≥ ordered (or ≥ accepted confirmed qty); a line is evaluated at its last reception before close.

**i18n:** `supplierScorecard.otif`, `supplierScorecard.otifHelp`.

- [ ] **1. Failing tests:** ordered 100, promised 2026-12-10: 100 on 12-09 → (True, True); 98 on 12-09 → (True, False); 100 on 12-12 → (False, True); accepted 80, received 80 → in full; scorecard aggregates (DB fixture); `test_in_app_po_promised_date_is_send_date_plus_lead_time`; `test_line_without_promise_excluded`. **2. Run** → FAIL. **3. Implement.** **4. Run** + `ET` + `TSC` → PASS. **5. Commit** `feat(erp): OTIF per purchase-order line and supplier`.

## Task 66: Wave close

**Lane:** — · **Effort:** S · **Goal:** the integration branch is green end to end and every new screen was walked as a user.

- [ ] **1.** `python scripts/run_tests.py` on `feat/supply-chain-qw` (no dev server running) → PASS; `GOLD` → PASS; the `slow` tests (`-m slow`, incl. the 150k-series status test) → PASS; list in the report every key in `ALLOWED_NEW_FIELDS.json` and every golden rewrite with its task; `git log --format='%H %B' -- backend/tests/golden/data` shows a `Golden:` line in every commit that touched golden data (else FAIL and name the commit); every registered backfill reaches `done` on a copy of the demo tenants, with per-tenant durations in the report.
- [ ] **2.** Regenerate `public-api.json`, `mcp-tools.json`, `.env.example`/`docs/configuration.md`; their staleness tests pass.
- [ ] **3.** Browser walk (per CLAUDE.md and the `running-stockai` skill), at 1280 px and 360 px: `/implementacion` (upload each §7 sample, answer flow type and absent items, preview, apply, undo, rejected download, a full distribuidor ZIP bundle as one batch, demand-flow settings, readiness score, checklist confirm, go-live), Configuración › Reglas de planificación (preview, save, "Ver por qué"), warehouses roles/parents, onboarding profile step (menu item count identical for every profile combination), `/inventario` "Supuesto" badges and banner, `/compras` assumption line, supplier scorecard OTIF, the training-budget opt-in toggle, a trial tenant (`/prueba`) seeing no new question. Log defects in `docs/stability.md`.
- [ ] **4.** Update `CLAUDE.md` "Key Architecture Facts" with: `backend/contract/` (loads, ledger, readiness), `backend/planning/` (rules, resolver, protocols, sources), `forecasting_core/{contract,policy}/`, `forecast_store`, module manifests.
- [ ] **5. Commit** `docs: wave B architecture facts and walk results`.
