# Supply-chain Wave C (core planning) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the core planning capabilities every business profile needs on top of the Wave B foundations: time-phased inventory position and alternate sourcing (C1), a real ordering policy with purchasing calendar, minimum order value, rounding modes, pallet/layer and container building (C2), forecasting that understands intermittency, promotions, stores and hierarchy (C3), demand semantics with a customer dimension, returns and backorders (C4), service policy by ABC×XYZ class and σ_L per supplier×route (C5), and supersession, units of measure, catch weight, minimum remaining shelf life and matrix items (C6). Every number that moves for an existing tenant is named in a task's **Golden** line; behaviours that are a preference rather than a bug fix are opt-in per tenant (CR2).

**Architecture:** Maths lives in `ForecastingCore` as **pure functions in new files** (Lane 0, tasks C01–C16: no DB, no pandas, no import of any file Wave B owns, so they can start today and cannot conflict with Wave B). Orchestration lives in new files of `backend/planning/`, `backend/customers/` and the existing services. Wiring into the status path is one serial lane (C-int, tasks C40–C45) that edits `backend/inventory/service.py`, `backend/planning/evaluate.py`, `backend/inventory/purchase_plan_service.py` and `backend/inventory/optimizer_service.py`, guarded by the Wave B golden suite. Optional modules stay OFF and untouched; Wave C is core.

**Tech Stack:** Python 3 / FastAPI / psycopg2 / Postgres (faro_db), numpy + scipy (HiGHS MILP) inside `ForecastingCore`, pandas/pyarrow only where Wave B allows them, Next.js 14 + TypeScript frontend, i18n in `Frontend/src/i18n/translations.ts` (es / en / pt).

**Specs and sources:** `docs/plans/2026-12-13-supply-chain-roadmap.md` (Wave C C1–C6, Principles, Closing stages), `docs/specs/2026-12-14-business-profiles-capabilities.md` (§1 CORE-xx, §5, §8.2, §9 WP-C1…WP-C6 and WP-C-int, §13), `docs/specs/2026-12-14-data-contract-v2.md` (E01 items, E02 uoms, E06 item×supplier, E08 item×location policy, E09 customers, E12 supply orders, E13 receptions, E14 customer orders, E20 promotions, E21 supersessions), `docs/plans/2026-12-14-supply-chain-wave-b.md` (interfaces C builds on; cited as `B<n>` = Wave B Task n), `docs/plans/2026-12-13-supply-chain-quick-wins.md` (Wave A rulings revisited: committed demand as a rate → time-phased, s<S split deferred to C, σ_L default `0.2·L`), `CLAUDE.md`.

**Preconditions.** Lane 0 tasks (C01–C16) have **no precondition**: they start from `feat/supply-chain-qw` as it is today and create only new files. Every other task lists its Wave B tasks in the dependency table; none starts before those are merged. C-int tasks (C40–C45) start after B44 and B46 are merged **and** after B57 (the last Wave B task that restructures how the status pass reads forecasts and snapshots) so they code against the final shape (CR13).

**Task ids:** `C01…C50`; worktree `sc-c<NN>`, branch `sc/c<NN>-<slug>`, database `forecasting_c<NN>`. In the dependency table `B<n>` is Wave B Task `<n>` (`B2b` = Task 2b), `—` means none.

---

## Global Constraints (bind every task)

1. Code, comments, identifiers, test names, commit messages and docs in **English**. Every user-visible string goes through `Frontend/src/i18n/translations.ts` with **all three** catalogues `es`, `en` and `pt` (keys English; `es` Spanish with tuteo, never voseo; `pt` Brazilian Portuguese). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text and run the two verification scripts it names before committing. The backend returns codes and params, never Spanish; backend-only artefacts (rejected-rows files, templates, PDFs) take Spanish from `backend/contract/locale_es.py` keyed by code.
2. Read `CLAUDE.md` first. pandas/numpy/pyarrow only where Wave B Global Constraint 2 allows (`backend/dataframes/`, `backend/utils/temporal_agg.py`, `backend/workers/runner.py`; Lane 0 files use numpy and the standard library only). Maths and pure rules in `ForecastingCore`. **Never touch `backend-rs/`.** No feature gates, no `require_feature`, no plan comparison; `backend/entitlements/plans.py` numbers unchanged. Optional modules stay OFF by default, write only their own tables, add no column to core tables; core never imports a module.
3. Worktree per task, from the integration branch: `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-c<NN> -b sc/c<NN>-<slug> feat/supply-chain-qw`. Never edit the main checkout nor another task's worktree.
4. Own database per task: `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_c<NN>"` (ignore "already exists"). An empty DB self-bootstraps through `run_all()`. Lane 0 tasks need no database.
5. Commands (Git Bash). `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-c<NN>`, `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Verify once: `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -c "import forecasting_core;print(forecasting_core.__file__)"` prints a path inside `$WT`.
   - **BT** (backend tests, from `$WT/backend`): `SECRET_KEY=wave-c-test-secret-key-0123456789abcdef FRONTEND_URL=http://localhost:5000 DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_c<NN> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <paths> -q`
   - **ET** (engine, from `$WT/ForecastingCore`): `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <the task's named test files> -q`. **Owner directive: implementers run focused tests only** — the files a task names plus the existing test files it lists. The full engine suite (`pytest tests/ -q`), the full backend suite and `python scripts/run_tests.py` run **only in C46** (and by the controller at merge time when a task says so).
   - **GOLD**: `BT tests/golden -q` (exists from B2b). Mandatory for every task that touches `backend/inventory/`, `backend/planning/`, `backend/profiles/`, `backend/modules/`, `ForecastingCore/forecasting_core/policy/`, `backend/forecast_store/` or `backend/workers/runner.py`. It is a focused guard, not a full suite.
   - **TSC**: from `C:/Users/Jahir/Documents/forecasting/Frontend`: `npx tsc --noEmit -p $WT/Frontend/tsconfig.json` (junction `$WT/Frontend/node_modules` → main checkout's; never `npm install`).
   - Confirm once per task that the backend config honours `DATABASE_URL` over `backend/.env`.
6. Do not start dev servers (8010/8011/5000 are shared; the jobs table IS the queue). **No deploy, no push, no merge by implementers.** The only deploy of the whole program happens once, after C50, by the owner.
7. TDD: failing test first for every behaviour change. Tests assert state with direct DB queries; every new mutating route has a permission pair (viewer 403 + state unchanged, analyst success; admin-only routes: viewer 403 + analyst 403 + admin success); no either/or asserts; quota/rate tests set `settings.testing_mode = False` themselves; fixtures `test_tenant`, `auth_headers`, `analyst_headers`, `viewer_headers`. Lane 0 tests assert **hand-derived numbers** written in the test as arithmetic comments.
8. **Golden rule.** A golden diff is allowed only for the rows/fields a task's **Golden** line names (a predicate counts as a name). Added keys go into `backend/tests/golden/ALLOWED_NEW_FIELDS.json` in the same commit. Golden files are rewritten only with `python -m tests.golden.capture --write`; the diff summary goes in the commit body under a `Golden:` line. Any `date.today()`/`datetime.now()`/`CURRENT_DATE`/`NOW()` a task adds on the status path goes through `backend/planning/clock.py` (B2); Lane 0 functions take `today` as an argument and never read a clock.
9. Provenance: every value a task introduces carries its source in the vocabulary `user | file | sync | supplier_rule (=contract "rule") | learned | derived | preset | default`; `ASSUMED_SOURCES = {preset, default}`; "Ver por qué" shows it.
10. **Migrations.** After C17, no task edits `backend/db/migrations.py`. New tables/columns go into the migration module C17 registered for that task (named in each task). Every DDL is idempotent (`IF NOT EXISTS`); no silent `NOT NULL DEFAULT` that looks like data. Tables the status computation reads go into that module's `STATUS_INPUT_TABLES`. **Cache invalidation:** every state change that affects status invalidates the cached status — tables through `STATUS_INPUT_TABLES`; state outside tables calls `status_snapshot.bump(tenant_id, reason)` (B1) in the same transaction. Every task that makes the status path read something new appends its reader functions to `test_the_tables_the_computation_reads_are_all_watched` and adds a test "change X → `ensure_fresh` recomputes".
11. **Shared registries** (`backend/main.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts`, `backend/service_config/registry.py`, `ForecastingCore/forecasting_core/policy/params.py` once B35 creates it): additive edits only. New router tags are classified in `EXPOSED_TAGS`/`INTERNAL_TAGS`; a non-DELETE write with no inverse goes into `DESTRUCTIVE_WRITES`. Regenerate `Frontend/src/data/public-api.json` (`$PY -m backend.scripts.export_public_api`) and `mcp-tools.json` (`$PY -m backend.scripts.export_mcp_tools`) in the task; the controller regenerates after each merge instead of hand-merging generated files. Never add re-exports to package `__init__.py` files.
12. Back-compat: every v1 endpoint keeps its response shape (new keys only); the trial path (`/prueba` → `POST /trial`) gains no question; sessions stay permanent.
13. Commits: conventional (`feat(planning): …`, `test(policy): …`), small, each ending with:
    ```
    Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push, no merge (the controller merges).
14. **Data backfills never run at boot.** `run_all()` runs DDL only. Backfills register with `backend/contract/backfills.py` (B12) and run in the worker as per-tenant batched jobs (≤ 5,000 rows per statement, resumable, idempotent, duration logged). Every task with an irreversible data step has a **Rollback** line.
15. **Lane 0 rule (new).** A Lane 0 task creates **only** the files it lists (one new source file + one new test file, both under `ForecastingCore/`), may import only the standard library, numpy and the **existing** FC modules it names, and must not edit any existing file (not even `__init__.py`). It never imports a Wave B file (`policy/{service_level,safety_stock,order_qty,signal,params,locations,supply,demand_share,calendar,availability,ordering,presets}.py`, `contract/{graph,uom}.py`, `training/budget.py` do not exist yet and are Wave B's). Where a value belongs to Wave B (z-score, calendar, UoM `convert`) the function takes it as an argument (`z_fn`, `is_working`, `factors`). The task names the later task that wires it. Lane 0 tasks run `ET` on their own test file only, need no database and no golden.
16. **Counted once.** Any new demand or supply source declares `covers_flows` (B45/B46) and ships a test that the same unit is not counted twice (commitments vs forecast, returns vs net demand, promotions vs promo-aware models).
17. **No number moves silently.** A behaviour that changes a number for an existing tenant is either a bug fix named in the task's Golden line, or governed by a resolver parameter whose default for existing tenants reproduces today's number (CR2, mirroring B-R11/B-R24).
18. Every task states its compute cost class (`C0` CRUD/SQL, `C1` arithmetic inside the status pass O(rows), `C2` per-run batch job, `C3` adds model training) — roadmap principle 4.

## Review Focus

1. **A purchase order that arrives after the stock-out** (stock 30, 5/day, PO of 100 due day 20, lead time 10): the old logic called it "covered"; expected `late_receipt`, shortage date day 6, signal PEDIR_YA. Test in C40 (`test_late_receipt_overrides_incoming_cover`).
2. **A customer order that is also in the forecast**: expected the order consumes the forecast of its week instead of adding to it (`max(F, C)`), and a non-consuming commitment still adds. Test in C01 and C40.
3. **A promotion counted by the model and again by the uplift multiplier**: expected one application. Test in C26 (`test_promo_not_counted_twice`).
4. **Existing tenants must not see order quantities jump** when s<S ships: expected `ordering_policy = base_stock` for every tenant created before C45 and an admin preview before switching. Test in C42/C45.
5. **A container top-up must never exceed capacity or invent demand**: expected the top-up stops at the fill target, never beyond the payload or volume, and only adds units within the item's cover cap. Test in C04 and C23.

## Rulings on spec conflicts (binding; cited by tasks as CR<n>)

- **CR1** *(amends Wave A T1 ruling and roadmap C1)* Committed demand is time-phased: a commitment's units (quantity × probability × credit factor) are deducted **on its due date** (overdue → day 0). A commitment that `consumes_forecast` (contract E14; today's `on_top_of_base = false`) consumes the forecast of its 7-day bucket (bucket demand = `max(F, Σ consuming) + Σ non-consuming`); a non-consuming commitment adds. The old "extra rate over L+R" disappears; for commitments due inside the protection interval the total units counted are identical, so the order quantity is unchanged unless a commitment consumes forecast.
- **CR2** *(resolves roadmap C2 vs B-R11)* s<S: `s` = today's reorder point in units (the position level at which the signal fires); `S = s + max(R·d̄, MOQ rounded up to pack)`; the order triggers when `position < s` (strictly) and is `S − position`. This raises the order quantity of every triggered SKU by `max(R·d̄, MOQ_r)`. Therefore the parameter `ordering_policy ∈ {base_stock, sS}` (system default `base_stock` = today's `max(0, s − position)`); tenants created **after C45** get a global rule `ordering_policy = sS` (source `default`, assumed, visible and editable); existing tenants keep `base_stock` until an admin switches it on Configuración › Reglas de planificación after a preview ("N SKUs change order quantity, +X units"). No gate: both are available to everyone.
- **CR3** *(resolves "Lane 0 examples: TSB/ADIDA, MinT" vs the code)* TSB (`TSB_ALPHA = TSB_BETA = 0.1`), ADIDA, IMAPA (`models/intermittent.py`), `croston_classification` (`analysis/distribution.py`, ADI 1.32 / CV² 0.49) and `HierarchicalReconciler.mint` (`hierarchy.py`) **already exist**. Lane 0 does not rebuild them: C05 adds the missing pure routing rule on top of `croston_classification`, and C07 adds the missing **full-covariance shrunk MinT** (the existing `mint` builds a diagonal W from per-series variances, so its `shrinkage` argument is a no-op). `hierarchy.py` stays untouched.
- **CR4** *(resolves DIS-04 fixture vs real capacities)* Default container table (tenant-editable, stored with source): `20GP` 33.2 m³ / 28,200 kg / 10 pallet positions; `40GP` 67.7 m³ / 26,700 kg / 20; `40HC` 76.3 m³ / 26,500 kg / 20. The spec's "40HC (67 m³ / 26,000 kg)" is a test fixture (67 m³ is the standard 40'); the DIS-04 acceptance test passes it as an explicit custom type. Default `fill_target = 0.90` (importer segment preset, profiles §6.2), measured on whichever of volume or weight binds, never above 1.0.
- **CR5** *(resolves WP-C1 "FC/policy/position.py" vs B45 types)* `policy/position.py` works on **day offsets** and plain dataclasses (`Receipt`, `Commitment`); `backend/planning/phased.py` (C20) converts B45's `SupplyLine`/`DemandLine` and dates to offsets. FC never imports backend.
- **CR6** *(resolves RET-01 σ bug)* A location's σ is `pooled_σ·√share` (independent stores), blended with its own series σ when ≥ 8 periods exist: `w = n/(n+26)`. This replaces the linear `avg_std *= share` in the per-warehouse path and is a **bug fix for all tenants** (named in C43's Golden line: F2/R1 per-warehouse rows with `0 < share < 1`). Single-warehouse tenants (share 1) do not move.
- **CR7** *(resolves roadmap "champion per series")* B53's `forecast_series.is_winner` already stores the champion per series (`sku│store` keys); C3 reuses it and adds no second champion logic.
- **CR8** *(resolves CORE-24 vs B34's scope list)* `planning_rules.scope_type` gains `class` (scope_key `A|X` … `C|Z`), inserted in `SCOPE_ORDER` between `category` and `location_role`. A `class` rule is `user`-sourced and outranks both the B48 ABC×XYZ preset matrix and a `global` rule. C17 widens the CHECK; C18 updates `SCOPE_ORDER`, `PARAMS` and the B35 tests that pin the 9-tuple.
- **CR9** *(resolves roadmap C4 "peak→trough detector")* Wave A T10 already ships the detector (`data/bursts.py`: median + 3 scaled MADs, valley or price-drop confirmation, pending peak at the end of history). C4 adds only **attribution to customers** and the review UI; no second detector.
- **CR10** *(resolves CORE-23 vs the status-time uplift)* Planned-promotion uplift is applied in the status path today (`promotion_service.event_shaped`). When the winning model of a series was trained with promo regressors (C26) and the promotion window lies in its forecast horizon, the status path must **not** apply the learned uplift for that window (`promo_applied_in_model = true`, shown in "Ver por qué"). Acceptance (CORE-23): promo-week MAPE on the 8-promotion fixture improves ≥ 15 % vs the no-regressor model, else C26 is not done.
- **CR11** *(resolves "UoM conversion maths" as a Lane 0 example)* The conversion function itself (`UNIVERSAL_CONVERSIONS`, `convert`) is B13's `forecasting_core/contract/uom.py`; Lane 0 cannot import it. Lane 0 delivers what B13 does not: catch weight and purchase-unit translation (C14), pack/layer/pallet rounding (C03).
- **CR12** *(resolves E21 vs CORE-18 wording)* `factor` = new units per old unit. Chains resolve hop by hop in dependency order; `history_mode = copy` keeps the old item's history on the old item, `move` removes it; only dates strictly before a hop's `effective_date` are stitched; sales of the old item on/after that date stay with it. An old item with two different successors is ambiguous: no stitching, issue `contract.supersession.ambiguous`.
- **CR13** *(resolves "C-int after B44/B46" vs the SVC lane)* C-int tasks need B44 and B46 functionally, but `service.py` is edited by B50, B54, B56, B57, B63 in the same lane; C-int therefore merges **after B57** (the controller may start C40 after B46 only if B50/B54/B56/B57 are not mid-flight).
- **CR14** Customer service targets live in `customer_segments` (not `planning_rules`): they are per customer segment, not per SKU parameter. Credit factors follow DIS-18: hold ×0, over limit ×0.5, both editable per tenant.
- **CR15** σ_L per item×supplier or per route needs ≥ 5 observations (B22 `item_supplier_lead_time_stats`); below that the supplier-level σ_L stands and below that Wave A's `0.2·L` default (B-R10). Own variance is shrunk toward the parent with weight `k = 5`.
- **CR16** *(resolves WP-C2 "FC/policy/order_qty.py")* B33 creates `order_qty.py` with `calc_recommended`; C writes its ordering maths in the new `policy/reorder_policy.py` so the two never share a file. C42 calls it from the evaluation step.
- **CR17** Routing never adds a model the user did not select (B-R24, router docstring). `adida`/`imapa` are `ENGINE_ONLY_MODELS`; C05 may suggest them only when declared. The intermittent flag changes from `zero_ratio ≥ threshold` to the ADI/CV² classification (C25).

---

## Execution map

**Lanes** — tasks in one lane never run concurrently; merge in the order listed.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| L0 | none (new files only) | C01 … C16, fully parallel, any time |
| MIG | `backend/db/migrations.py` | C17 (the only editor in Wave C) |
| RES | `ForecastingCore/forecasting_core/policy/params.py`, `backend/planning/resolver.py` | C18 → C32 → C34 |
| RUN | `backend/workers/runner.py` | C25 → C26 → C27 → C35 (after B60) |
| CINT | `backend/inventory/service.py`, `backend/planning/evaluate.py`, `backend/inventory/purchase_plan_service.py`, `backend/inventory/optimizer_service.py` | C40 → C41 → C42 → C43 → C44 → C45 (after B57) |
| CAPI | `backend/api/v1/` new router files only (no shared router file is edited by two tasks) | C19, C22, C28, C32, C36, C37 |

**Dependencies** (a task is ready when these are merged and its lane is free; `B<n>` = Wave B Task n):

| id | title | size | depends on |
|---|---|---|---|
| C01 | L0 time-phased position and netting (`policy/position.py`) | M | — |
| C02 | L0 alternate-source selection and share split (`policy/sourcing.py`) | M | — |
| C03 | L0 ordering policy: s<S, rounding modes, layer/pallet, MOV top-up, order calendar (`policy/reorder_policy.py`) | M | — |
| C04 | L0 container, pallet and space maths (`business/container_plan.py`) | M | — |
| C05 | L0 demand-pattern routing: ADI/CV², TSB/ADIDA choice (`policy/demand_pattern.py`) | S | — |
| C06 | L0 store σ and network rollup (`policy/store_sigma.py`) | S | — |
| C07 | L0 MinT-shrink reconciliation (`reconciliation.py`) | M | — |
| C08 | L0 promotion and price known-future regressors (`features/promo_regressors.py`) | S | — |
| C09 | L0 customer service metrics, credit factor, burst attribution (`policy/customer_service.py`) | S | — |
| C10 | L0 returns rate and resaleable inflow (`policy/returns.py`) | S | — |
| C11 | L0 ABC×XYZ matrix delta and capital-vs-service curve (`policy/class_service.py`) | S | — |
| C12 | L0 σ_L per item×supplier×route estimator (`policy/lead_time_route.py`) | S | — |
| C13 | L0 supersession chains and history stitching (`data/supersession.py`) | M | — |
| C14 | L0 catch weight and purchase-unit translation (`policy/catch_weight.py`) | S | — |
| C15 | L0 size-curve learning and split (`policy/size_curve.py`) | S | — |
| C16 | L0 minimum remaining shelf life (`policy/mrsl.py`) | S | — |
| C17 | Wave C scaffolding: migration modules, packages | S | B1, B11, B34, B45 |
| C18 | Params `ordering_policy`, rounding, MOV, fill target; `class` scope | M | B34, B35, B48, C17 |
| C19 | PO line expected date: edit UI, history, ERP sync | M | B21, B62, B2 |
| C20 | Phased position adapter (`backend/planning/phased.py`) | M | C01, B21, B23, B46 |
| C21 | Alternate-source adapter and route | M | C02, B14, B22, B37 |
| C22 | Ordering adapter and supplier ordering settings API | M | C03, C17, C18, B14, B35, B42 |
| C23 | Container types store, MILP container extension | L | C04, C17, B14 |
| C24 | Ordering and containers UI | M | C22, C23, B39 |
| C25 | Demand-pattern routing in training | M | C05, B53, B58, B60 |
| C26 | Promotion and price regressors in training | L | C08, C25, B24, B53 |
| C27 | Store series: per-location censoring, MinT reconciliation | L | C07, C26, B15, B17, B41, B53 |
| C28 | Customers: segments, targets, fill rate/OTIF, burst attribution | M | C09, C17, B13, B19, B20a, B23 |
| C29 | Committed demand from customer orders: events, priority, credit, backorders | M | C09, C28, B23, B46 |
| C30 | Returns as a supply source | M | C10, B20a, B44, B46 |
| C31 | Customers UI | M | C28, C29 |
| C32 | Class service rules and capital curve service | M | C11, C18, B38, B48, B50 |
| C33 | Class service UI | M | C32, B39 |
| C34 | σ_L per item×supplier×route in the resolver | S | C12, C18, B22 |
| C35 | Supersession in the data path and list UI | M | C13, B24, B40, B59, B60 |
| C36 | UoM, catch weight and MRSL services and item fields UI | M | C14, C16, C17, B13, B17, B22 |
| C37 | Size curves for matrix items | M | C15, B11, B13, B19 |
| C38 | Lots across origins: transfer keeps lot, recall lookup | M | C16, B17, B23, B44 |
| C39 | Readiness checklist additions for Wave C inputs | S | C19, C22, C28, C36, B29, B30 |
| C40 | C-int 1: phased netting, committed by due date, `late_receipt` | L | C01, C20, C29, B44, B46, B57 |
| C41 | C-int 2: alternates in the recommendation | M | C02, C21, C34, C40 |
| C42 | C-int 3: ordering policy, calendar, MOV, rounding, containers in the plan | L | C03, C04, C22, C23, C41 |
| C43 | C-int 4: store σ, network rollup, "Todas" view | M | C06, C27, B43, C42 |
| C44 | C-int 5: purchase units, catch weight, MRSL, launch date in status | M | C14, C16, C36, C43 |
| C45 | C-int 6: new-tenant defaults, golden F5, exposure for Wave C params | M | C17, C18, C39–C44, B2b |
| C46 | Wave C close: full suites, docs, `CLAUDE.md` | M | all |
| C47 | Closing stage 1: verification research | M | C46 |
| C48 | Closing stage 2: UI distribution analysis | M | C46 |
| C49 | Closing stage 3: build what stages 1–2 require | M | C47, C48 |
| C50 | Closing stage 4: browser test to the maximum | L | C49 |

**Critical path:** (B57) → C40 → C41 → C42 → C43 → C44 → C45 → C46 → C47/C48 → C49 → C50. Lane 0 (16 tasks) and the adapters C19–C39 run alongside Wave B.

---

# LANE 0 — pure ForecastingCore maths (can start now)

Every Lane 0 task: **Lane:** L0 · **Existing FC files it may touch: none** · **Cost:** C0 (library only; the wiring task states the runtime cost) · tests run with `ET` on the one new test file, from `$WT/ForecastingCore`. Today for all examples is Monday `2026-12-14`.

## Task C01: L0 Time-phased position and netting

**Wires later:** C20 (adapter), C40 (status). **Spec:** CORE-05, roadmap C1, CR1, CR5.

**Files:** Create `ForecastingCore/forecasting_core/policy/position.py`; Test `ForecastingCore/tests/test_policy_position.py`. No other file.

**Interfaces (produces):**
```python
@dataclass(frozen=True)
class Receipt:        day: int; qty: float                      # arrives at the START of `day` (0 = today's opening); overdue lines are passed with day=0
@dataclass(frozen=True)
class Commitment:     day: int; qty: float; consumes_forecast: bool = False; probability: float = 1.0
@dataclass(frozen=True)
class Projection:
    balance: list[float]          # balance[t] = projected available at END of day t; balance[0] = opening
    net_demand: list[float]       # net_demand[t] for t=1..H (forecast left after consumption + commitments); index 0 unused (0.0)
    shortage_day: int | None      # first t>=1 with balance[t] <= floor and cumulative demand to t > 0
def project_position(on_hand: float, daily_forecast: Sequence[float], receipts: Sequence[Receipt] = (),
                     commitments: Sequence[Commitment] = (), *, bucket_days: int = 7, floor: float = 0.0) -> Projection
def net_requirement(proj: Projection, at_day: int, target_level: float) -> float          # max(0, target_level - proj.balance[at_day])
def shortfall_before(proj: Projection, day: int) -> float                                  # max(0, -min(proj.balance[1..day]))
def first_day_at_or_below(proj: Projection, level: float) -> int | None
def late_receipt_assessment(proj: Projection, lead_time: int, receipts: Sequence[Receipt]) -> dict  # {late_receipt, shortage_day, expedite_qty}
```
**Formulas.** `H = len(daily_forecast)` (day `t` demand is `daily_forecast[t-1]`). Opening: `balance[0] = on_hand + Σ receipts(day ≤ 0) − Σ p·q commitments(day ≤ 0)`. For `t ≥ 1`: `balance[t] = balance[t-1] + Σ receipts(day = t) − net_demand[t] − Σ p·q non-consuming commitments(day = t) − Σ p·q consuming commitments(day = t)` where the consuming commitments are *not* subtracted from the forecast bucket separately: per bucket `k` (days `kB+1 … (k+1)B`, `B = bucket_days`) with forecast total `F_k` and consuming total `Cc_k` (commitments with `day ≤ 0` that consume count in bucket 0), every daily forecast in the bucket is multiplied by `max(0, F_k − Cc_k) / F_k` (0 if `F_k = 0`); the consuming commitments themselves are deducted on their due date. Bucket total demand is therefore `max(F_k, Cc_k) + Σ non-consuming` (CR1). `shortage_day`: first `t ≥ 1` with `balance[t] ≤ floor` and `Σ_{u ≤ t} (net_demand[u] + commitments(u)) > 0` (a SKU with no demand and no stock is not a shortage). `late_receipt = shortage_day is not None and shortage_day <= lead_time and any(r.day > shortage_day for r in receipts)`; `expedite_qty = shortfall_before(proj, lead_time)`.

**Failing tests first** (`today` irrelevant: offsets), hand-derived:
- `test_identity_with_todays_formula`: on_hand 100, 10/day for H=14, receipt (5, 50), no commitments, SS 30 → `balance[14] = 100 + 50 − 140 = 10`; `net_requirement(p, 14, 30) == 20 == 140 + 30 − 100 − 50` (today's `D_P + SS − stock − incoming`).
- `test_spec_late_receipt`: on_hand 30, 5/day, H=30, receipt (20, 100), L=10 → `balance[6] == 0` so `shortage_day == 6`; `late_receipt is True`; `expedite_qty == 20` (`balance[10] = 30 − 50 = −20`).
- `test_committed_deducted_on_due_day`: on_hand 100, 5/day, commitment 40 due day 3 non-consuming → `balance[2] == 90`, `balance[3] == 100 − 15 − 40 == 45`.
- `test_consuming_commitment_takes_forecast_of_its_bucket`: same, `consumes_forecast=True` → bucket 1 forecast 35, `Cc = 40 ≥ 35` → factor 0: `balance[7] == 60`, `balance[14] == 25`; the non-consuming variant gives `balance[14] == 100 − 70 − 40 == −10`.
- `test_partial_consumption`: consuming 20 → factor `(35−20)/35 = 3/7`, `net_demand[1] == 5·3/7`, `balance[7] == 100 − 35 == 65`.
- `test_probability_weights_units`: 40 at probability 0.6 deducts 24.
- `test_overdue_commitment_hits_opening`: commitment day −3 qty 10 → `balance[0] == on_hand − 10`; `test_receipt_day_zero_counts_in_opening`.
- `test_no_demand_no_stock_is_not_a_shortage`: on_hand 0, forecast zeros → `shortage_day is None`.
- `test_first_day_at_or_below_safety_stock`: on_hand 100, 10/day, H=14, no receipts → `balance[7] == 30`, so `first_day_at_or_below(p, 30) == 7` and `== 10` for level 0 (`shortage_day` 10).
- [ ] **1.** Write the tests → **2.** `ET tests/test_policy_position.py` FAIL → **3.** Implement → **4.** PASS. **Golden:** none (no wiring). **5. Commit** `feat(policy): time-phased projected position with forecast consumption`.

## Task C02: L0 Alternate-source selection and share split

**Wires later:** C21 (adapter), C41 (recommendation). **Spec:** CORE-04 alternates, DIS-01.

**Files:** Create `ForecastingCore/forecasting_core/policy/sourcing.py`; Test `ForecastingCore/tests/test_policy_sourcing.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class SourceOption: supplier: str; lead_time_days: float; lead_time_std_days: float = 0.0; unit_cost: float | None = None
                    moq: float = 1.0; pack: float = 1.0; otif: float = 1.0; fixed_order_cost: float = 0.0; is_primary: bool = False
@dataclass(frozen=True)
class SourceLine: supplier: str; qty: float; reason: str   # 'cycle' | 'gap_cover' | 'share'
                  moq_excess: float = 0.0; cannot_cover_in_time: bool = False; short_by_days: float = 0.0
LT_Z = 1.645; RELIABILITY_PENALTY = 0.5
def feasible(opt, days_to_shortage, z=LT_Z) -> bool                       # L + z·σ_L <= days_to_shortage
def effective_unit_cost(opt, qty) -> float                                # (cost·qty + fixed)/qty · (1 + RELIABILITY_PENALTY·(1 − otif))
def round_to_option(opt, qty) -> tuple[float, float]                      # (qty rounded up to max(moq→pack multiple, pack multiple), moq_excess)
def plan_sources(options, *, cycle_qty, gap_qty, days_to_shortage, z=LT_Z) -> list[SourceLine]
def split_by_share(total, shares: Mapping[str, float], ordered: Mapping[str, float], pack: Mapping[str, float] | None = None) -> tuple[dict[str, float], float]
```
**Rules.** Primary feasible → one `cycle` line for `cycle_qty + gap_qty`. Primary infeasible and `gap_qty > 0` → `cycle` line to the primary for `cycle_qty` and a `gap_cover` line to the feasible alternate with the lowest `effective_unit_cost(opt, gap_qty)`; none feasible → the option with the smallest `L + z·σ_L`, flagged `cannot_cover_in_time`, `short_by_days = L + zσ − days_to_shortage`. `split_by_share`: with `t_i = share_i·(Σordered + total)/Σshares`, `raw_i = max(0, t_i − ordered_i)`; if `Σraw > total` scale proportionally to `total`; floor each to its pack; hand out the remainder in whole packs, one pack at a time, to the option **among those whose pack ≤ remainder** with the largest remaining deficit (`t_i − ordered_i − allocated_i`); return `(qty by supplier, unallocated)`.

**Failing tests first:**
- `test_spec_dis01`: A (L 45, cost 8.00, primary), B (L 7, cost 9.10); `days_to_shortage = 10`, `cycle_qty 300`, `gap_qty 195` (stock 30, 5/day: `5·(45−6) = 195`) → lines `[A 300 cycle, B 195 gap_cover]`.
- `test_alternate_moq_excess`: B moq 200 → B 200, `moq_excess == 5`.
- `test_sigma_makes_alternate_infeasible`: B σ_L 3 → `7 + 1.645·3 = 11.935 > 10` → no feasible alternate → B flagged `cannot_cover_in_time`, `short_by_days ≈ 1.935`.
- `test_cheapest_feasible_alternate_wins`: B cost 9.10 otif 1.0 → 9.10; C cost 8.80, otif 0.8, fixed 100: `(8.80·195 + 100)/195 = 9.3128 × 1.1 = 10.244` → B wins.
- `test_primary_feasible_takes_everything`: primary L 5 → one line `cycle_qty + gap_qty`.
- `test_split_70_30`: shares {A:70,B:30}, ordered {A:60,B:40}, total 50 → target cumulative 150 → `{A:45, B:5}`, unallocated 0.
- `test_split_with_packs`: packs A 10, B 5 → floor `{A:40, B:5}`, remainder 5 → B → `{A:40, B:10}`.
- `test_split_scales_when_one_is_over_target`: ordered {A:100,B:0}, total 10 → `{A:0, B:10}`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): alternate source choice and supplier share split`.

## Task C03: L0 Ordering policy — s<S, rounding, layer/pallet, MOV, order calendar

**Wires later:** C22 (adapter), C42 (status and plan). **Spec:** CORE-25, roadmap C2, CR2, CR16.

**Files:** Create `ForecastingCore/forecasting_core/policy/reorder_policy.py`; Test `ForecastingCore/tests/test_policy_reorder_policy.py`.

**Interfaces:**
```python
ROUNDING_MODES = ("up", "nearest", "tolerance")
def moq_rounded(moq: float, pack: float | None) -> float                       # ceil(round(moq/pack,6))·pack, else moq
def order_up_to(s: float, mean_daily: float, review_days: float, moq: float = 1.0, pack: float | None = None) -> float
                                                                               # S = s + max(R·d̄, moq_rounded)
def sS_quantity(position: float, s: float, S: float) -> float                  # 0 if position >= s else S − position
def base_stock_quantity(position: float, s: float) -> float                    # today's max(0, s − position)
@dataclass(frozen=True)
class RoundedOrder: qty: float; step: float; reason: str                        # reason ∈ moq|pack|layer|pallet|none
def round_order(qty, *, pack=None, moq=1.0, mode="up", tolerance_pct=0.05, layer_qty=None, pallet_qty=None,
                layer_threshold=0.8, pallet_threshold=0.9) -> RoundedOrder
@dataclass(frozen=True)
class MovLine: key: str; qty: float; unit_cost: float; pack: float; days_of_cover: float; avg_daily: float
def meet_min_order_value(lines, min_value, *, max_extra_days=30.0) -> tuple[list[MovLine], bool, float]   # (lines, mov_met, shortfall_value)
def next_order_date(today: date, order_weekdays: int | None, *, is_working: Callable[[date], bool] | None = None,
                    cutoff_passed: bool = False) -> date               # bit i = weekday i, Monday = 0 (B-contract parse_weekdays)
@dataclass(frozen=True)
class OrderTiming: order_date: date; wait_days: int; arrival_day: int; late_by_days: int; urgent_exception: bool
def order_timing(today, order_weekdays, lead_time_days: int, shortage_day: int | None, *, is_working=None, cutoff_passed=False) -> OrderTiming
```
**Rounding rules** (all `round(x, 6)` before any ceil/floor — Wave A T2). `up`: ceil to a pack multiple. `nearest`: nearest multiple, but at least one pack when `qty > 0`. `tolerance`: round **down** when the shortfall `qty − floor_multiple ≤ tolerance_pct·qty`, else up. Then: result ≥ `moq_rounded`. Layer: `n = floor(qty/layer)`, `r = qty − n·layer`; `r ≥ layer_threshold·layer` → `(n+1)·layer`; else the pack-rounded value. Pallet likewise with `pallet_threshold`, applied after layer (pallet > layer > pack > moq).
**MOV top-up:** while `Σ qty·unit_cost < min_value`, add one pack to the line with the lowest `days_of_cover` whose total extra stays ≤ `max_extra_days·avg_daily`; stop when met or no line can grow (`mov_met False`, `shortfall_value`).

**Failing tests first (hand-derived):**
- `test_sS_crossing_orders_about_R_dbar`: d̄ 10, L 7, R 7, SS 50 → `s = 10·14 + 50 = 190`; MOQ 1 → `S = 190 + 70 = 260`; position 189 → `71` → `round_order(pack=24)` → `72`; position 190 → `0` (not strictly below); position 100 → `160 → 168`.
- `test_sS_moq_dominates`: moq 100, pack 24 → `moq_rounded = ceil(100/24)·24 = 120`; `S = 310`; position 189 → 121 → 144.
- `test_base_stock_is_todays_number`: `base_stock_quantity(189, 190) == 1` (the bug), `(100, 190) == 90`.
- `test_float_noise`: `round_order(48.00000000000001, pack=24).qty == 48`.
- `test_rounding_modes`: qty 100 pack 12: `up` 108, `nearest` 96, `tolerance` 10 % → 96 (shortfall 4 ≤ 10), `tolerance` 3 % → 108 (4 > 3); qty 5 pack 12 `nearest` → 12 (never 0).
- `test_layer_rule_80_percent`: layer 120, pack 12: qty 205 → `r = 85 < 96` → 216; qty 220 → `r = 100 ≥ 96` → 240; qty 100 → 120; qty 50 → 60.
- `test_pallet_rule`: pallet 600, threshold 0.9: qty 560 → 600; qty 500 → pack-rounded.
- `test_moq_floor`: qty 10, pack 24, moq 100 → 120.
- `test_mov_topup`: A: qty 400 cost 8 pack 50 cover 5 d, avg 10/day; B: qty 200 cost 5.5 pack 10 cover 20 d, avg 2/day; MOV 5000 → initial `3200 + 1100 = 4300`; lowest cover first: two packs on A (+100 units = +800) → 5100 ≥ 5000, `mov_met True`, B untouched; with `max_extra_days = 5` (A cap 50 units, B cap 10 units) → A +1 pack (+400), B +1 pack (+55) → 4755, `mov_met False`, `shortfall 245`.
- `test_next_order_date`: Mon 2026-12-14 → Wed 12-16 with mask Mon+Thu (`0b0001001`) → Thu 12-17; Fri 12-18 → Mon 12-21; Thu 12-17 with `cutoff_passed=True` → Mon 12-21; `is_working` false on 12-17 → Mon 12-21; `mask None` → today.
- `test_order_timing_urgent`: Wed 12-16, mask Mon+Thu, L 3, shortage day 3 → order Thu (wait 1), arrival day 4 > 3 → `urgent_exception True`, `late_by_days 1`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): s<S ordering, rounding modes, layer/pallet, MOV top-up, order calendar`.

## Task C04: L0 Container, pallet and space maths

**Wires later:** C23 (MILP and store), C42 (plan). **Spec:** DIS-04, CORE-34, CR4.

**Files:** Create `ForecastingCore/forecasting_core/business/container_plan.py`; Test `ForecastingCore/tests/test_container_plan.py`. It does **not** touch `purchase_constraints.py` or `optimizer.py` (C23 does).

**Interfaces:**
```python
@dataclass(frozen=True)
class ContainerType: code: str; volume_m3: float; payload_kg: float; pallet_positions: int; unit_cost: float | None = None
CONTAINER_TYPES = {"20GP": ContainerType("20GP", 33.2, 28200, 10), "40GP": ContainerType("40GP", 67.7, 26700, 20), "40HC": ContainerType("40HC", 76.3, 26500, 20)}
@dataclass(frozen=True)
class Fill: volume_pct: float; weight_pct: float; binding: str; pct: float            # binding ∈ 'volume'|'weight'; pct = max of the two
def fill(volume_m3, weight_kg, counts: Mapping[str, int], types=CONTAINER_TYPES) -> Fill
@dataclass(frozen=True)
class ContainerPlan: counts: dict[str, int]; capacity_m3: float; capacity_kg: float; cost: float | None; fill: Fill
def choose_containers(volume_m3, weight_kg, allowed: Sequence[ContainerType], *, max_each: int = 20) -> ContainerPlan | None
@dataclass(frozen=True)
class TopUpLine: key: str; unit_volume_m3: float; unit_weight_kg: float; pack: float; days_of_cover: float; max_extra_units: float
def top_up(load_m3, load_kg, plan: ContainerPlan, candidates: Sequence[TopUpLine], *, target=0.90, hard_cap=1.0) -> tuple[dict[str, float], Fill, str]   # (units added, fill, stopped_by)
def consolidate(orders: Sequence[Mapping], key: str = "origin") -> dict[str, dict]    # sums volume_m3, weight_kg; lists suppliers
def pallets_needed(units: float, units_per_pallet: float) -> int                      # ceil(round(units/units_per_pallet, 6))
@dataclass(frozen=True)
class SpaceWeek: week: int; closing_m3: float; overflow_m3: float
def space_projection(opening_m3, receipts_m3: Sequence[float], outflow_m3: Sequence[float], capacity_m3: float) -> list[SpaceWeek]
```
**Rules.** `choose_containers` enumerates counts 0…`max_each` per allowed type, keeps combinations with capacity ≥ load on both axes, picks min total cost when every allowed type has a cost, else min container count, ties by smaller total capacity then more of the larger type; `None` if nothing fits. `top_up`: candidates sorted by `days_of_cover` ascending; depth-first, add one pack at a time up to `max_extra_units` while (a) `fill.pct < target` and (b) the pack keeps both volume and weight ≤ `hard_cap·capacity`; `stopped_by ∈ {'target','capacity','cover_cap','no_candidates'}`. `space_projection`: `closing = max(0, prev + in − out)`, `overflow = max(0, closing − capacity)`.

**Failing tests first (hand-derived):**
- `test_fill_binding_axis`: 30 m³, 27,000 kg, `{20GP:1}` → volume `30/33.2 = 0.9036`, weight `27000/28200 = 0.9574` → binding `weight`, pct 0.9574.
- `test_choose_min_count`: 120 m³, 20,000 kg, allowed 20GP+40HC, no costs → `{40HC: 2}` (152.6 m³; `40HC+20GP = 109.5 < 120`).
- `test_choose_by_cost`: costs 20GP 2,000 / 40HC 3,200 → `2×40HC = 6,400` beats `1×40HC + 2×20GP = 7,200` and `4×20GP = 8,000`.
- `test_weight_forces_two`: 30 m³, 40,000 kg, allowed 20GP+40HC → two containers; tie broken by smaller capacity → `{20GP: 2}`.
- `test_top_up_reaches_target`: load 52 m³ / 18,000 kg in `{40HC:1}`; candidate X 0.05 m³ and 12 kg per unit, pack 24 (1.2 m³, 288 kg per pack), uncapped → needs `0.90·76.3 = 68.67`; 13 packs → 67.6 m³ (0.886), 14 packs → **68.8 m³, fill 0.9017**, 336 units, weight `18000 + 14·288 = 22,032` (0.831), `stopped_by 'target'`.
- `test_top_up_priority_and_cover_cap`: X cover 5 d `max_extra_units 48` (2 packs), Y cover 20 d → X gets 2 packs first, then Y.
- `test_top_up_never_exceeds_capacity`: load 62 m³, target 1.0, hard cap 1.0, case 8 m³ → adds 1 pack (70 m³), second would be 78 > 76.3 → `stopped_by 'capacity'`, fill 0.917.
- `test_consolidate_same_origin`: suppliers S1 30 m³ / 9,000 kg and S2 25 m³ / 6,000 kg, origin "Shenzhen" → one group 55 m³ / 15,000 kg, suppliers `[S1, S2]`.
- `test_space_projection`: capacity 100, opening 60, in `[30,40,0]`, out `[10,10,10]` → closings 80, 110 (overflow 10), 100 (overflow 0).
- `test_pallets_needed`: 1,450 units at 60 per pallet → 25.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(business): container choice, fill top-up, consolidation and space projection`.

## Task C05: L0 Demand-pattern routing

**Wires later:** C25 (training router). **Spec:** RET-19, profiles §6.2 `hardware`/`autoparts`, CR3, CR17.

**Files:** Create `ForecastingCore/forecasting_core/policy/demand_pattern.py`; Test `ForecastingCore/tests/test_policy_demand_pattern.py`. It **reads** `forecasting_core.analysis.distribution.croston_classification` (one definition of ADI/CV²) and `forecasting_core.models.intermittent.TSB_ALPHA/TSB_BETA`; it edits neither.

**Interfaces:**
```python
ADI_CUTOFF = 1.32; CV2_CUTOFF = 0.49; MIN_NONZERO = 4
TSB_DEFAULT = (0.1, 0.1)            # (alpha size, beta probability): the engine's fixed constants, not tuned
TSB_OBSOLESCENCE = (0.1, 0.2)       # † assumption: faster probability decay when the series looks dead; labelled unverified
@dataclass(frozen=True)
class Pattern: adi: float; cv2: float; kind: str   # smooth|erratic|intermittent|lumpy|insufficient
               n_obs: int; n_nonzero: int; trailing_zeros: int; obsolescence_risk: bool
def classify_pattern(series: Sequence[float]) -> Pattern
def suggest_model(pattern: Pattern, declared: Collection[str]) -> str | None
def tsb_params(pattern: Pattern) -> tuple[float, float]
```
**Rules.** `kind = 'insufficient'` when `n_nonzero < MIN_NONZERO` (CV² unreliable); else the quadrant of `croston_classification` (`adi < 1.32`, `cv2 < 0.49`). `trailing_zeros` = length of the final run of zeros; `obsolescence_risk = n_nonzero ≥ 3 and trailing_zeros ≥ 2·adi`. `suggest_model` returns only members of `declared` (never adds): smooth/erratic → `None` (the default model set stands); intermittent → `tsb` if obsolescence risk else `croston` (fallback `tsb`); lumpy → `adida` if declared, else `tsb`, else `croston`; insufficient → `None`.

**Failing tests first (hand-derived):**
- `test_intermittent_quadrant`: `[0,0,5,0,0,5,0,0,5,0,0,5]` → nonzero at 2,5,8,11, gaps 3 → ADI 3.0; sizes equal → CV² 0 → `intermittent`.
- `test_lumpy_quadrant`: nonzero at indices 1,4,8,10,13 of a 14-point series with sizes `[1,9,2,12,1]` → ADI `(3+4+2+3)/4 = 3.0`; mean 5, population variance `(16+16+9+49+16)/5 = 21.2` → CV² `21.2/25 = 0.848` → `lumpy`.
- `test_smooth_quadrant`: `[4,5,6,5,4,5,6,5]` → ADI 1.0, CV² `0.5/25 = 0.02` → `smooth`.
- `test_erratic_quadrant`: `[1,20,2,15,1,30,3,25]` → ADI 1.0, CV² > 0.49 → `erratic`.
- `test_insufficient`: two sales in 30 days → `insufficient`.
- `test_obsolescence`: the intermittent series followed by 7 zeros (ADI stays near 3.0 → threshold 6 ≤ 7) → `obsolescence_risk True`; with 5 zeros → False.
- `test_suggest_respects_declared`: lumpy + declared `{ets, croston}` → `croston`; declared `{adida, tsb}` → `adida`; declared `{lightgbm}` → `None`; intermittent + obsolescence + `{tsb, croston}` → `tsb`.
- `test_tsb_params`: obsolescence → `(0.1, 0.2)`, otherwise `(0.1, 0.1)` and equal to `(TSB_ALPHA, TSB_BETA)`.
- `test_cutoffs_match_distribution_module`: a series at ADI 1.32 exactly and CV² 0.49 exactly classifies the same in `classify_pattern` and `croston_classification`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): demand-pattern routing on ADI/CV² with TSB and ADIDA choice`.

## Task C06: L0 Store σ and network rollup

**Wires later:** C43 (status), C27 (series). **Spec:** RET-01, CR6, roadmap C3 "Todas".

**Files:** Create `ForecastingCore/forecasting_core/policy/store_sigma.py`; Test `ForecastingCore/tests/test_policy_store_sigma.py`.

**Interfaces:**
```python
N0 = 26; MIN_OWN_PERIODS = 8
@dataclass(frozen=True)
class SigmaResult: value: float; method: str; weight_own: float            # method ∈ 'pooled_sqrt_share'|'blended'|'own'|'pooled'
def store_sigma(pooled_sigma: float, share: float, *, own_sigma: float | None = None, n_obs: int = 0) -> SigmaResult
SIGNAL_SEVERITY = {"PEDIR_YA": 0, "SIN_DATOS": 1, "PEDIR_PRONTO": 2, "OK": 3, "SOBRESTOCK": 4}
@dataclass(frozen=True)
class NetworkView: worst_signal: str; stockout_locations: list[str]; below_reorder_locations: list[str]
                   network_position: float; network_coverage_days: float | None; hidden_by_aggregate: bool
def rollup_locations(rows: Sequence[Mapping], aggregate_signal: str | None = None) -> NetworkView
```
`store_sigma`: `share ≥ 1` → `pooled_sigma` (`method 'pooled'`); `share ≤ 0` → 0; base `pooled·√share`; with `own_sigma` and `n_obs ≥ 8`, `w = n/(n+26)`, `value = w·own + (1−w)·base` (`'blended'`). Rows for `rollup_locations`: `{location, signal, current_stock, position_qty, avg_daily_eff}`; `stockout_locations` = rows with `current_stock ≤ 0 and avg_daily_eff > 0`; `below_reorder_locations` = rows with signal `PEDIR_YA`/`PEDIR_PRONTO`; `hidden_by_aggregate = aggregate_signal in {OK, SOBRESTOCK} and worst_signal in {PEDIR_YA, PEDIR_PRONTO, SIN_DATOS}`.

**Failing tests first (hand-derived):**
- `test_sqrt_scaling_not_linear`: pooled 100, share 0.1 → `31.6228` (linear would be 10; ratio `3.1623` = the "≈3× too low" finding).
- `test_blend_with_own`: own 40, `n_obs 26` → `w = 0.5` → `0.5·40 + 0.5·31.6228 = 35.8114`; `n_obs 4` → own ignored → 31.6228.
- `test_single_location_unchanged`: share 1.0 → exactly the pooled σ; share 0 → 0.
- `test_ss_ratio_matches_finding`: with z 1.645, `√(L+R) = √14`, SS from √ scaling over SS from linear scaling → `3.1623`.
- `test_rollup_hides_nothing`: A stock 0, 5/day `PEDIR_YA`; B stock 500, 5/day `SOBRESTOCK`; aggregate `SOBRESTOCK` → `worst_signal 'PEDIR_YA'`, `stockout_locations ['A']`, `network_position 500`, `network_coverage_days 50.0`, `hidden_by_aggregate True`.
- `test_rollup_all_ok`: both `OK` → `hidden_by_aggregate False`, empty lists.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): store sigma from pooled series and network rollup of location signals`.

## Task C07: L0 MinT-shrink reconciliation

**Wires later:** C27. **Spec:** roadmap C3, RET-01 ("store forecasts sum to CEDIS ±1 %"), CR3.

**Files:** Create `ForecastingCore/forecasting_core/reconciliation.py`; Test `ForecastingCore/tests/test_reconciliation_mint.py`. Reads nothing from `hierarchy.py` (untouched).

**Interfaces:**
```python
@dataclass(frozen=True)
class SumMatrix: S: np.ndarray; nodes: list[str]; leaves: list[str]       # nodes: aggregates parent-first, then leaves sorted
def build_summing_matrix(parent_of: Mapping[str, str | None]) -> SumMatrix
def shrinkage_intensity(residuals: np.ndarray) -> float                    # Schäfer–Strimmer, target = diagonal, in [0,1]
def shrunk_covariance(residuals: np.ndarray) -> tuple[np.ndarray, float]   # W = D^½ [(1−λ)R + λI] D^½
def mint_reconcile(base: np.ndarray, S: np.ndarray, W: np.ndarray | None = None) -> np.ndarray   # ỹ = S (SᵀW⁻¹S)⁻¹ SᵀW⁻¹ ŷ ; base shape (n,) or (n,h); W None → identity (OLS)
def reconcile_nonneg(base, S, W=None) -> np.ndarray                       # reconcile, clip leaves at 0, re-aggregate bottom-up (stays coherent)
def proportional_split(top: float, shares: Mapping[str, float]) -> dict[str, float]   # fallback when no residuals exist
```
**Shrinkage.** With `T` residual rows and standardised `z_tk = (e_tk − ē_k)/s_k` (`s_k` with ddof 1): `r_ij = Σ_t z_ti z_tj/(T−1)`, `w_tij = z_ti z_tj`, `Var̂(r_ij) = T/(T−1)³ · Σ_t (w_tij − w̄_ij)²`, `λ = Σ_{i≠j} Var̂(r_ij) / Σ_{i≠j} r_ij²` clipped to `[0,1]`, and `λ = 1` when the denominator is 0. `W = D^½[(1−λ)R + λI]D^½`, `D = diag(s²)`. Use `numpy.linalg.solve` (fallback `pinv` on `LinAlgError`).

**Failing tests first (hand-derived):**
- `test_summing_matrix`: `{"CEDIS":None,"S1":"CEDIS","S2":"CEDIS"}` → nodes `[CEDIS,S1,S2]`, leaves `[S1,S2]`, `S = [[1,1],[1,0],[0,1]]`.
- `test_ols_reconcile`: base `[100, 40, 50]` (stores sum 90), `W=None` → `SᵀS = [[2,1],[1,2]]`, `Sᵀy = [140,150]`, leaves `(1/3)[2·140−150, −140+300] = [43.3333, 53.3333]`, CEDIS `96.6667`.
- `test_wls_reconcile`: `W = diag(4,1,1)` → `SᵀW⁻¹S = [[1.25,.25],[.25,1.25]]`, `SᵀW⁻¹y = [65,75]`, det 1.5 → leaves `[41.6667, 51.6667]`, CEDIS `93.3333`; the result is coherent (`CEDIS == S1+S2`).
- `test_horizon_matrix_equals_columns`: base `(3, 2)` with columns `[100,40,50]` and `[200,90,100]` equals column-by-column reconciliation.
- `test_nonneg`: base `[20, 30, 0]` → OLS leaves `(1/3)[2·50−20, −50+40] = [26.667, −3.333]` → clip → leaves `[26.667, 0]`, CEDIS `26.667`.
- `test_lambda_zero_when_perfectly_correlated`: two identical residual columns `[1,−1,1,−1]` → `z² = 0.75` constant → `Var̂ = 0` → `λ == 0`.
- `test_lambda_one_when_uncorrelated`: columns `[1,−1,1,−1]` and `[1,1,−1,−1]` → `r_12 = 0`, denominator 0 → `λ == 1` and `W` diagonal.
- `test_shrunk_covariance_keeps_variances`: `diag(W) == residual variances` for any λ; `W` symmetric positive definite.
- `test_proportional_split`: top 100, shares `{S1:.6, S2:.4}` → `{60, 40}`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(forecast): MinT reconciliation with shrunk covariance`.

## Task C08: L0 Promotion and price known-future regressors

**Wires later:** C26. **Spec:** CORE-23, CR10.

**Files:** Create `ForecastingCore/forecasting_core/features/promo_regressors.py`; Test `ForecastingCore/tests/test_features_promo_regressors.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class PromoWindow: start: date; end: date; depth: float = 0.0       # depth = discount fraction (0.20 = 20 %)
FEATURE_NAMES = ("promo_flag", "promo_depth", "days_to_promo", "post_promo_flag", "price_ratio")
def promo_features(dates: Sequence[date], promos: Sequence[PromoWindow], prices: Sequence[float | None] | None = None,
                   *, dip_days: int = 7, cap_days: int = 28, price_window: int = 90, price_min_obs: int = 2) -> dict[str, np.ndarray]
```
Rules: `promo_flag` 1 inside any window (inclusive); `promo_depth` = max depth of active windows; `days_to_promo` = days until the next window start (0 inside a window), `cap_days` when none; `post_promo_flag` 1 for the `dip_days` days after a window end and 0 inside a window; `price_ratio[t] = price[t] / median(prices[max(0,t−window):t])` when at least `price_min_obs` previous prices exist, else 1.0 (also 1.0 for unknown prices). All five are computable for future dates from planned promotions; `price_ratio` is 1.0 for future dates without a known price.

**Failing tests first (hand-derived):** dates 2026-12-10…12-16, one window 12-12…12-13 depth 0.20, prices `[10,10,8,8,10,10,10]`:
- `promo_flag == [0,0,1,1,0,0,0]`; `promo_depth == [0,0,.2,.2,0,0,0]`; `days_to_promo == [2,1,0,0,28,28,28]`; `post_promo_flag == [0,0,0,0,1,1,1]`; `price_ratio == [1, 1, 0.8, 0.8, 1.1111, 1.0, 1.0]` (idx 0–1 have fewer than 2 previous prices → 1.0; idx 2: median of `[10,10]` is 10 → 0.8; idx 3: median of `[10,10,8]` is 10 → 0.8; idx 4: median of `[10,10,8,8]` is 9 → `10/9 = 1.1111`; idx 5: median of `[10,10,8,8,10]` is 10 → 1.0; idx 6: median of the six previous is 10 → 1.0).
- `test_overlapping_windows`: depth is the max; flag stays 1.
- `test_two_windows_days_to_promo_uses_next`.
- `test_no_prices_gives_ones`, `test_none_price_gives_one`.
- `test_future_dates_from_planned_promos_only`: dates beyond the last price get `price_ratio 1.0`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(features): known-future promotion and price regressors`.

## Task C09: L0 Customer service metrics, credit factor, burst attribution

**Wires later:** C28, C29. **Spec:** DIS-05, DIS-18, CR9, CR14.

**Files:** Create `ForecastingCore/forecasting_core/policy/customer_service.py`; Test `ForecastingCore/tests/test_policy_customer_service.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class OrderLine: order_ref: str; line_ref: str; customer: str; item: str; ordered_qty: float; shipped_qty: float
                 due_date: date; promised_date: date | None = None; ship_date: date | None = None
def line_fill_rate(lines, *, tol: float = 0.0) -> float | None       # lines with shipped >= ordered·(1−tol) / lines; None if no lines
def unit_fill_rate(lines) -> float | None                            # Σ min(shipped, ordered) / Σ ordered
def otif(lines, *, in_full_tol: float = 0.0, grace_days: int = 0) -> float | None
def backorder_aging(lines, today: date) -> dict[str, float]          # open qty by days past due: '0-7','8-14','15-30','31+'
def credit_factor(credit_status: str | None, over_limit: bool, *, hold: float = 0.0, over: float = 0.5) -> float
def attribute_excess(excess_by_customer: Mapping[str, float]) -> list[tuple[str, float]]   # (customer, share) sorted by share desc
```
`otif`: a line counts when `shipped ≥ ordered·(1−tol)` **and** `ship_date ≤ (promised_date or due_date) + grace_days`; unshipped lines past due count as failures; lines not yet due are excluded from the denominator. `backorder_aging`: open qty `max(0, ordered − shipped)` of lines with `due_date < today`, bucketed by `(today − due_date).days`. `credit_factor`: `credit_status == 'hold'` → `hold`; else over limit → `over`; else 1.0 (hold wins).

**Failing tests first (hand-derived):** `today = 2026-12-14`; L1 100/100 shipped on time; L2 ordered 50 shipped 40 on time (due 12-01); L3 ordered 30 shipped 30 two days late; L4 ordered 20 shipped 0 (due 11-01):
- `line_fill_rate == 2/4 == 0.5`; with `tol=0.2` L2 counts (`40 ≥ 40`) → `3/4`.
- `unit_fill_rate == (100+40+30+0)/(100+50+30+20) == 0.85`.
- `otif == 1/4 == 0.25`; with `grace_days=2` L3 counts → `0.5`.
- `backorder_aging`: L2 open 10 is 13 days late → `'8-14': 10`; L4 open 20 is 43 days late → `'31+': 20`; others 0.
- `credit_factor('hold', True) == 0.0`; `(None, True) == 0.5`; `('ok', False) == 1.0`; custom `hold=0.25`.
- `attribute_excess({'A':60,'B':30,'C':10}) == [('A',0.6),('B',0.3),('C',0.1)]`; all-zero input → `[]`.
- `test_no_lines_returns_none`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): customer fill rate, OTIF, backorder aging and credit factor`.

## Task C10: L0 Returns rate and resaleable inflow

**Wires later:** C30. **Spec:** CORE-10, CORE-11, CR16-adjacent counted-once rule (Global Constraint 16).

**Files:** Create `ForecastingCore/forecasting_core/policy/returns.py`; Test `ForecastingCore/tests/test_policy_returns.py`.

**Interfaces:**
```python
def return_rate(sold: Sequence[float], returned: Sequence[float], *, window: int | None = None) -> float | None   # Σreturned/Σsold over the last `window` periods
def resaleable_inflow(forecast_sales: Sequence[float], rate: float, resaleable_share: float, *, return_lag_days: int,
                      inspection_days: int = 7, history: Sequence[float] = ()) -> list[float]
def demand_under_policy(gross: float, returned: float, policy: str) -> float     # 'net' → gross − returned ; 'gross' → gross
```
Model: a sale on day `τ` produces returns on `τ + return_lag_days`, resaleable stock on `τ + return_lag_days + inspection_days`: `inflow[t] = rate · resaleable_share · sales(t − lag − inspection)`, where `sales(τ)` for `τ ≥ 1` is `forecast_sales[τ−1]`, for `τ ≤ 0` is `history[len(history) − 1 + τ]` when that index exists, else 0.

**Failing tests first (hand-derived):**
- `test_return_rate`: sold 1,000 / returned 200 → 0.2; `window` restricts to the last periods.
- `test_demand_under_policy`: `net` → 800, `gross` → 1,000 (CORE-10 acceptance).
- `test_inflow_without_history`: 100/day forecast over 30 days, rate 0.2, share 0.7, lag 14, inspection 7 → days 1–21 are 0; days 22–30 are `100·0.2·0.7 = 14`.
- `test_inflow_with_history`: history 25 days of 50/day → `inflow[1]` uses day −20 = 50 → `50·0.2·0.7 = 7.0`; `inflow[22]` uses forecast day 1.
- `test_zero_rate_zero_inflow`; `test_share_bounds` (share outside [0,1] → `ValueError`).
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): return rate, net/gross demand and resaleable return inflow`.

## Task C11: L0 ABC×XYZ matrix delta and capital-vs-service curve

**Wires later:** C32. **Spec:** CORE-24, roadmap C5.

**Files:** Create `ForecastingCore/forecasting_core/policy/class_service.py`; Test `ForecastingCore/tests/test_policy_class_service.py`.

**Interfaces:**
```python
Matrix = Mapping[tuple[str, str], float]                  # (abc, xyz) -> service level
LEVELS = (0.80, 0.85, 0.90, 0.93, 0.95, 0.97, 0.98, 0.99, 0.995)
@dataclass(frozen=True)
class SkuLoad: sku: str; abc: str; xyz: str; sigma_p: float; unit_cost: float | None    # sigma_p: demand σ over the protection interval, incl. σ_L
@dataclass(frozen=True)
class CurvePoint: service_level: float; safety_units: float; capital: float; marginal_capital_per_pp: float | None
def default_z(service_level: float) -> float                                              # statistics.NormalDist().inv_cdf
def safety_capital(skus, service_of: Callable[[SkuLoad], float], z_fn=default_z) -> tuple[float, float]   # (units, capital); unit_cost None → capital excludes it, counted in `missing_cost` of the result
def capital_service_curve(skus, levels=LEVELS, z_fn=default_z) -> list[CurvePoint]       # one class's SKUs at a uniform level
@dataclass(frozen=True)
class MatrixDelta: skus_changed: int; capital_before: float; capital_after: float; delta: float; by_cell: dict[tuple[str, str], dict]
def matrix_delta(skus, old: Matrix, new: Matrix, z_fn=default_z, fallback: float = 0.95) -> MatrixDelta
def validate_matrix(matrix: Matrix) -> list[str]                                         # codes: level_out_of_range (50–99.9 %), not_monotone_in_abc (warn)
```
`z_fn` is injected so the wiring passes B33's `service_level.z_for`, keeping the curve consistent with the semáforo. SS = `z(level)·sigma_p` (cycle formulation), capital = `SS·unit_cost`. A SKU whose cell is missing from a matrix uses `fallback`.

**Failing tests first (hand-derived, stub `z_fn = {0.90:1.2816, 0.95:1.645, 0.98:2.054}`):** two A·X SKUs: σ 40 cost 10 and σ 60 cost 5:
- at 0.95: `SS = 65.8, 98.7`; capital `658 + 493.5 = 1151.5`; at 0.98: `82.16, 123.24` → `821.6 + 616.2 = 1437.8`; at 0.90: `51.264·10 + 76.896·5 = 512.64 + 384.48 = 897.12`.
- `test_curve_marginals`: points 0.90/0.95/0.98 → marginal per pp `None`, `(1151.5 − 897.12)/5 = 50.876`, `(1437.8 − 1151.5)/3 = 95.433`.
- `test_matrix_delta`: old `A·X 0.95`, new `A·X 0.98` → `skus_changed 2`, `delta == 286.3`, `by_cell[("A","X")]` carries before/after.
- `test_unchanged_cell_not_counted`; `test_missing_cost_reported` (a SKU with `unit_cost None` adds units but no capital and is listed in `missing_cost`).
- `test_default_z_matches_normal_table`: `default_z(0.95) ≈ 1.6449`.
- `test_validate_matrix`: 0.40 → `level_out_of_range`; `A·X 0.90 < C·X 0.93` → warn `not_monotone_in_abc`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): service matrix delta and capital-versus-service curve`.

## Task C12: L0 σ_L per item×supplier×route estimator

**Wires later:** C34. **Spec:** DIS-23, roadmap C5, CR15.

**Files:** Create `ForecastingCore/forecasting_core/policy/lead_time_route.py`; Test `ForecastingCore/tests/test_policy_lead_time_route.py`.

**Interfaces:**
```python
MIN_OBS = 5; SHRINK_K = 5.0
@dataclass(frozen=True)
class SigmaEstimate: value: float; n: int; weight_own: float; source: str      # 'item_supplier'|'route'|'supplier'|'default'
def shrunk_sigma(own_obs: Sequence[float], parent_sigma: float | None, *, k: float = SHRINK_K, min_obs: int = MIN_OBS,
                 level: str = "item_supplier") -> SigmaEstimate | None
def shrunk_mean(own_obs, parent_mean, *, k=SHRINK_K, min_obs=MIN_OBS) -> float | None
def resolve_sigma(levels: Sequence[tuple[str, Sequence[float]]], supplier_sigma: float | None, lead_time: float, *, default_cv: float = 0.2) -> SigmaEstimate
```
`n < min_obs` → `None` (the caller falls back one level). Otherwise `var = (n·s² + k·σ_p²)/(n + k)` with `s²` the sample variance (ddof 1); `weight_own = n/(n+k)`. `resolve_sigma` walks `levels` (most specific first, e.g. `[("item_supplier", obs), ("route", obs)]`), each shrunk toward the next parent; with none usable returns `supplier_sigma` (`source 'supplier'`) else `default_cv·lead_time` (`source 'default'`, Wave A).

**Failing tests first (hand-derived):**
- `test_five_obs_shrunk`: `[10,12,14,10,14]` → mean 12, squared deviations `4+0+4+4+4 = 16`, `s² = 4`; parent σ 3 → `(5·4 + 5·9)/10 = 6.5` → `2.5495`, `weight_own 0.5`.
- `test_ten_obs`: the same values twice → `s² = 32/9 = 3.5556`; `(10·3.5556 + 5·9)/15 = 5.3704` → `2.3174`.
- `test_below_min_obs_returns_none`: 4 observations → `None`.
- `test_no_parent_uses_own`: parent `None`, 5 obs → `2.0`.
- `test_resolve_falls_back`: 3 item-supplier obs and 6 route obs → route level used; no usable level and `supplier_sigma 3` → 3 (`'supplier'`); nothing at all, L 15 → `3.0` `'default'`.
- `test_shrunk_mean`: obs mean 12 (n 5), parent 15, k 5 → 13.5.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): lead-time sigma per item-supplier and route with shrinkage`.

## Task C13: L0 Supersession chains and history stitching

**Wires later:** C35. **Spec:** CORE-18, E21, CR12.

**Files:** Create `ForecastingCore/forecasting_core/data/supersession.py`; Test `ForecastingCore/tests/test_data_supersession.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class Edge: old: str; new: str; factor: float = 1.0; effective: date = date.min; mode: str = "copy"   # mode ∈ copy|move
@dataclass(frozen=True)
class Resolution: terminal: dict[str, str]; cumulative_factor: dict[str, float]; order: list[Edge]
                  cycles: list[list[str]]; ambiguous: list[str]
def resolve_chains(edges: Sequence[Edge]) -> Resolution
def stitch_history(series: Mapping[str, Mapping[date, float]], edges: Sequence[Edge]) -> tuple[dict[str, dict[date, float]], list[dict]]
def interchange_groups(pairs: Sequence[tuple[str, str]]) -> list[frozenset[str]]
def pooled_availability(group: Iterable[str], stock: Mapping[str, float]) -> float
```
`resolve_chains`: edges processed in topological order (old before new); a cycle puts its members in `cycles` and excludes those edges; an `old` with two different `new` → `ambiguous` and excluded. `stitch_history`: for each edge in order, every `(d, q)` of `series[old]` with `d < effective` adds `q·factor` to `series[new][d]` (sums with the new item's own value on that date); `move` removes those dates from `series[old]`, `copy` keeps them; dates `≥ effective` stay with `old`. The note list records `{old, new, units_moved, dates}`. Inputs are not mutated.

**Failing tests first (hand-derived):** `A→B` factor 2, effective 2026-03-01, A history `{02-27:10, 02-28:12, 03-02:3}`, B history `{03-01:5, 03-02:7}`:
- copy → B `{02-27:20, 02-28:24, 03-01:5, 03-02:7}`, A unchanged.
- move → same B; A `{03-02:3}`.
- `test_overlap_sums`: B also has 02-28:4 → B 02-28 `24 + 4 = 28`.
- `test_chain_two_hops`: `A→B` factor 2 (eff 03-01), `B→C` factor 3 (eff 06-01): A's 02-27 10 → B 20 → C 60; `cumulative_factor[A] == 6`, `terminal[A] == 'C'`.
- `test_cycle_blocked`: `A→B`, `B→A` → `cycles == [['A','B']]` (members sorted), series untouched.
- `test_ambiguous_successors`: `A→B` and `A→C` → `ambiguous == ['A']`, no stitching.
- `test_merge_two_olds_into_one_new`: `A→C`, `B→C` both stitch into C.
- `test_inputs_not_mutated`.
- `test_interchange_groups`: pairs `(A,B),(B,C),(D,E)` → `{A,B,C}`, `{D,E}`; `pooled_availability({A,B,C}, {A:3,B:0,C:7}) == 10`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(data): supersession chains, history stitching and interchange groups`.

## Task C14: L0 Catch weight and purchase-unit translation

**Wires later:** C36, C44. **Spec:** CORE-12, CORE-13, CR11.

**Files:** Create `ForecastingCore/forecasting_core/policy/catch_weight.py`; Test `ForecastingCore/tests/test_policy_catch_weight.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class WeightEstimate: avg: float; n: int; source: str; discarded: int         # source ∈ learned|nominal
def learned_average_weight(weights: Sequence[float], nominal: float, min_w: float, max_w: float, *, last_n: int = 20, min_obs: int = 5) -> WeightEstimate
def pieces_for_kg(kg: float, avg_weight: float, pack: float = 1.0) -> int           # ceil(round(kg/avg,6)) rounded up to a pack multiple
def kg_for_pieces(pieces: float, avg_weight: float) -> float
def to_purchase_units(stock_qty: float, factor: float, *, pallet_factor: float | None = None) -> tuple[int, float]   # (purchase units, stock units actually bought); ceil(round(q/f, 6))
```
`learned_average_weight`: take the last `last_n` observations, drop values outside `[min_w, max_w]` (counted in `discarded`: scale errors), average the rest; fewer than `min_obs` usable → `nominal` with `source 'nominal'`.

**Failing tests first (hand-derived):**
- `test_spec_jamon`: nominal 4.5, min 4.0, max 5.0; 25 receipts of which the last 20 are ten × 4.5 and ten × 4.74 → `(45 + 47.4)/20 = 4.62`, `source 'learned'`, `n 20`.
- `test_pieces`: 100 kg at 4.62 → `100/4.62 = 21.645` → 22 pieces; with `pack 6` → 24.
- `test_kg_for_pieces`: 22 × 4.62 = 101.64.
- `test_outliers_discarded`: a 45.0 (a typo for 4.5) is dropped, `discarded == 1`.
- `test_few_obs_use_nominal`: 3 receipts → 4.5 nominal.
- `test_purchase_units`: need 84 stock units, caja = 12 → `(7, 84)`; need 85 → `(8, 96)`; `83.9999999` → 7 (6-decimal guard); 1,500 g consumed from kg stock is B13's `convert`, not here.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): catch-weight average, pieces for kg and purchase-unit translation`.

## Task C15: L0 Size-curve learning and split

**Wires later:** C37. **Spec:** CORE-17.

**Files:** Create `ForecastingCore/forecasting_core/policy/size_curve.py`; Test `ForecastingCore/tests/test_policy_size_curve.py`.

**Interfaces:**
```python
PRIOR_K = 50.0
def learn_curve(units_by_size: Mapping[str, float], prior: Mapping[str, float] | None = None, *, k: float = PRIOR_K) -> dict[str, float]
def split_by_curve(total_units: float, curve: Mapping[str, float], *, order: Sequence[str] | None = None) -> dict[str, int]   # largest remainder
def category_curve(curves: Iterable[Mapping[str, float]], weights: Iterable[float] | None = None) -> dict[str, float]
```
`learn_curve`: `share_s = (units_s + k·prior_s)/(Σunits + k)`, `prior` defaults to uniform; shares sum to 1. `split_by_curve`: floors `total·share`, hands the remaining units to the largest fractional parts, ties by `order` (default sorted keys); the result sums to `round(total)`.

**Failing tests first (hand-derived):**
- `test_learn_with_prior`: units `{S:10,M:30,L:10}`, prior `{S:.25,M:.5,L:.25}`, k 50 → `S = (10+12.5)/100 = 0.225`, `M = (30+25)/100 = 0.55`, `L = 0.225`.
- `test_split_largest_remainder`: 37 units on that curve → raw `8.325, 20.35, 8.325` → floors `8,20,8 = 36` → M has the largest fraction (.35) → `{S:8, M:21, L:8}`.
- `test_tie_goes_to_order`: raw fractions equal → the first size in `order` gets the unit.
- `test_no_history_returns_prior`: empty units → the prior; empty prior and no units → uniform.
- `test_category_curve_weighted`: two curves weighted 3:1 → weighted mean, sums to 1.
- `test_split_sums_to_total` (property over random curves).
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): size curve learning and largest-remainder split`.

## Task C16: L0 Minimum remaining shelf life

**Wires later:** C36, C38, C44. **Spec:** CORE-15, DIS-13 data.

**Files:** Create `ForecastingCore/forecasting_core/policy/mrsl.py`; Test `ForecastingCore/tests/test_policy_mrsl.py`. It does not touch `policy/shelf_life.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class Lot: qty: float; expiry: date | None; status: str = "released"
def mrsl_days_for(days: float | None, pct: float | None, shelf_life_days: float | None) -> int | None   # stricter of days and ceil(pct·shelf_life)
def sellable_units(lots: Sequence[Lot], today: date, mrsl_days: int | None) -> float                    # released lots with (expiry − today) >= mrsl; no expiry → sellable
def allocatable_by_customer(lots, today, customers: Mapping[str, int | None]) -> dict[str, float]
def purchase_cap_mrsl(arrival_remaining_days: float, mrsl_days: float, daily_demand: float) -> float    # daily_demand · max(0, remaining − mrsl)
def receipt_acceptable(remaining_days: float, receipt_mrsl_days: float | None) -> bool
```
Only `status == 'released'` lots count (quarantine/blocked/recalled never sellable).

**Failing tests first (hand-derived):** today 2026-12-14:
- `test_mrsl_days_for`: pct 0.6, shelf 75 → 45; days 30 and pct 0.6/shelf 75 → 45 (stricter); days only → 30; all `None` → `None`.
- `test_allocatable_by_customer`: lots `(100, 30 days left)`, `(50, 60 days left)`; SUPER-A 45, TIENDA-B 15 → `{SUPER-A: 50, TIENDA-B: 150}` (CORE-15 acceptance).
- `test_no_expiry_lot_sellable_for_all`; `test_blocked_lot_never_sellable`; `mrsl None` → all released units.
- `test_purchase_cap`: shelf 75, arrives with 70 days left, MRSL 45, 10/day → `10·25 = 250`; remaining below MRSL → 0.
- `test_receipt_acceptable`: remaining 100, receipt MRSL 120 → False; 130 → True; `None` → True.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): minimum remaining shelf life availability and purchase cap`.

---

# WAVE C PROPER (after Wave B prerequisites)

Task format from here on is Wave B's: **Lane · Effort · Cost · Goal**, **Files**, **Interfaces/Behaviour**, **Golden**, then the checkbox steps (1 failing tests, 2 run → FAIL, 3 implement, 4 run focused tests + the guards named, 5 commit). `BT`, `ET`, `GOLD`, `TSC` are defined in Global Constraint 5; "+ GOLD" means `BT tests/golden -q` must stay green.

## Task C17: Wave C scaffolding

**Lane:** MIG · **Effort:** S · **Cost:** C0 · **Goal:** every Wave C migration module exists and is registered once, so no later task edits `backend/db/migrations.py`; the tables Wave C makes the status path read are watched.

**Files:** Create (docstring + `MIGRATIONS: list[tuple[str, str]] = []` + `STATUS_INPUT_TABLES: tuple[str, ...] = ()` unless stated): `backend/planning/ordering_migrations.py` (ordering, containers, PO date history, `planning_rules` class scope), `backend/customers/__init__.py`, `backend/customers/migrations.py` (`STATUS_INPUT_TABLES = ("customers",)` because B11 created the table but left it unwatched and customer credit status now changes committed demand; also holds `customer_segments`, `customer_service_metrics`, `return_rates`), `backend/inventory/units_matrix_migrations.py` (catch weight stats, size curves), `backend/forecast_store/patterns_migrations.py` (`series_pattern`, `forecast_reconciliation`). Modify `backend/db/migrations.py`: register the four modules after the last Wave B module, in the order listed; the `STATUS_INPUT_TABLES` concatenation includes each. Test `backend/tests/test_wave_c_scaffolding.py`.

- [ ] **1. Failing tests:** `test_wave_c_modules_registered_after_wave_b_in_order`, `test_run_all_twice_on_fresh_db`, `test_customers_table_change_bumps_status` (insert/update a `customers` row gives one `status_input_bumps` row for that tenant), `test_wave_b_baseline_present` (imports `backend.planning.rules_store`, `backend.planning.resolver`, `backend.planning.protocols`; fails if Wave B is missing).
- [ ] **2. Run** `BT tests/test_wave_c_scaffolding.py` → FAIL. **3. Implement. 4. Run** it + `tests/test_wave_b_scaffolding.py tests/test_status_snapshot.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `chore(planning): scaffold wave C migration modules`.

## Task C18: Params for ordering policy, rounding, MOV, fill target; the `class` scope

**Lane:** RES · **Effort:** M · **Cost:** C0 · **Goal:** the resolver knows every Wave C parameter and the class scope (CR2, CR8) before any status code reads them.

**Files:** Modify `ForecastingCore/forecasting_core/policy/params.py` (additive), `backend/planning/resolver.py`, `backend/planning/ordering_migrations.py` (widen the CHECK: `ALTER TABLE planning_rules DROP CONSTRAINT IF EXISTS planning_rules_scope_type_check`, then `ADD CONSTRAINT planning_rules_scope_type_check CHECK (scope_type IN ('sku_location','sku','supplier_location','supplier','category','class','location_role','global'))`; `suppliers` ADD `order_cutoff_time TIME`), `backend/api/v1/planning_rules.py` (accept `class`; scope_key must match `^[ABC]\|[XYZ]$`; the only edit). Tests `ForecastingCore/tests/test_policy_params_wave_c.py`, `backend/tests/test_resolver_wave_c.py`.

**Interfaces:** `SCOPE_ORDER = ("sku_location","sku","supplier_location","supplier","category","class","location_role","global","preset","system")`. New `PARAMS`: `ordering_policy` (enum `base_stock|sS`, system `base_stock`), `rounding_mode` (enum `up|nearest|tolerance`, system `up`), `rounding_tolerance_pct` (0 to 0.5, system 0.05), `min_order_value` (>= 0, system None), `fill_target` (0.5 to 1.0, system 0.90), `layer_round_threshold` (0.5 to 1.0, system 0.8), `pallet_round_threshold` (0.5 to 1.0, system 0.9). `ParamContext` already carries `abc_class`/`xyz_class`; a class rule matches `scope_key == f"{abc}|{xyz}"`.

- [ ] **1. Failing tests:** FC `test_scope_order_has_class_between_category_and_role`, `test_new_params_bounds_and_defaults`; backend `test_class_rule_outranks_global_and_preset` (global 0.95, preset matrix A·X 0.98, class rule A·X 0.97 gives 0.97, source `user`, scope `class`), `test_class_rule_ignored_without_class`, `test_ordering_policy_defaults_to_base_stock`, `test_put_class_rule_422_on_bad_key`, `test_put_class_rule_permission_pair`. Update the B35 test that pins the 9-tuple (list it in the commit body).
- [ ] **2-3.** Run → FAIL; implement. **4. Run** FC file + backend files + `tests/test_planning_rules_api.py tests/test_param_resolver.py` + `GOLD` → PASS. **Golden:** identical (nothing reads the new params yet).
- [ ] **5. Commit** `feat(planning): ordering and rounding params and the ABC×XYZ class scope`.

## Task C19: PO line expected date: edit, history, ERP sync

**Lane:** CAPI · **Effort:** M · **Cost:** C0 · **Goal:** a buyer sees and corrects when each PO line really arrives; ERP and files keep it current without overwriting a person (roadmap C1 "import + UI + ERP sync"; import itself is B21).

**Files:** `backend/planning/ordering_migrations.py` (`po_line_date_history(id TEXT PK, tenant_id, po_item_id, old_date DATE, new_date DATE, old_source TEXT, new_source TEXT, user_id, reason TEXT, skipped_reason TEXT, changed_at TIMESTAMPTZ DEFAULT NOW())`); Create `backend/inventory/po_expected_date_service.py`, `backend/api/v1/purchase_orders_dates.py` (tag `purchase-orders`, EXPOSED: `PATCH /inventory/purchase-orders/{po_id}/lines/{line_id}/expected-date` (analyst+), `GET …/expected-date/history`); Modify `backend/po_erp/inbound.py` (B62: a status payload may carry `expected_date`/`confirmed_date`), `Frontend/src/components/po/` (line editor, overdue chip), `Frontend/src/lib/api.ts`, `translations.ts`. Tests `backend/tests/test_po_expected_date.py`.

**Behaviour:** source precedence `user > sync > file > derived > default`; a `sync`/`file` value never overwrites a `user` value (history row with `skipped_reason = 'user_value_kept'`); new date before `order_date` gives 422 `expected_before_order`; a change writes history and makes status stale (`inventory_po_items` is already watched); open lines with `expected < today` are `overdue` (chip "Atrasada N días"). **i18n:** `po.expectedDate.*` (es "Llegada esperada", "Atrasada {days} días", "Cambiar fecha", "Motivo"; en and pt equivalents).

- [ ] **1. Failing tests:** `test_set_expected_date_permission_pair`, `test_history_row_written`, `test_expected_before_order_date_rejected`, `test_erp_status_sets_sync_source`, `test_user_date_survives_erp_resync`, `test_expected_date_change_makes_status_stale`, `test_overdue_line_flagged`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_po_erp*.py tests/test_apply_supply_orders.py` + `GOLD` + `TSC` + i18n scripts → PASS. **Golden:** identical (fixture lines keep their sources).
- [ ] **5. Commit** `feat(purchasing): editable expected arrival per PO line with history and ERP sync`.

## Task C20: Phased position adapter

**Lane:** none · **Effort:** M · **Cost:** C1 · **Goal:** one function turns the registered supply and demand sources of a row into C01's inputs (CR5), without touching `service.py`.

**Files:** Create `backend/planning/phased.py`; Test `backend/tests/test_phased_adapter.py`.

**Interfaces:** `to_daily(period_values: Sequence[float], period: Literal["daily","weekly","monthly"], start: date, horizon_days: int) -> list[float]` (weekly `v/7`, monthly `v/days_in_month(date)`, per day); `@dataclass PhasedPosition(projection, receipts, commitments, shortage_date: date | None, late_receipt: bool, expedite_qty: float, sources: list[dict])`; `build_positions(tenant_id, rows: Sequence[PhasedRow], *, ctx: PlanningContext) -> dict[tuple[str, str], PhasedPosition]` where `PhasedRow(sku, location, on_hand, daily_forecast, lead_time_days, review_days)`. Supply lines (B45 `SupplyLine`) become `Receipt(day = max(0, (expected_date − today).days))`; a PO line without `expected_date` uses the Wave A rule (PO date + the row's lead time). Committed lines (`DemandLine.provenance` with `kind='commitment'`, `units`, `consumes_forecast`, `probability`, `due_date`; produced by C29) become `Commitment`. One source load per tenant per call.

- [ ] **1. Failing tests:** `test_weekly_to_daily` (70/week gives 10/day), `test_monthly_to_daily` (31-day month, 310 gives 10/day), `test_po_without_expected_date_uses_po_date_plus_lead_time`, `test_expected_date_beats_derived`, `test_transfer_in_transit_is_a_receipt`, `test_commitment_lines_become_commitments`, `test_closed_and_cancelled_lines_excluded` (B12a/B21), `test_query_count_bounded` (at most 12 queries for 10 or 1,000 rows), `test_adapter_matches_projection_spec_example` (stock 30, 5/day, PO 100 on day 20 gives shortage date today+6 and `late_receipt`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` → PASS. **Golden:** identical (not wired).
- [ ] **5. Commit** `feat(planning): phased position adapter over registered sources`.

## Task C21: Alternate-source adapter and route

**Lane:** CAPI · **Effort:** M · **Cost:** C1 · **Goal:** the options for a SKU (primary and alternates valid today, with landed cost, resolved lead time, σ_L and reliability) are one call, ready for C41.

**Files:** Create `backend/planning/alternates.py`, `backend/api/v1/sourcing.py` (tag `planning-sourcing`, EXPOSED: `GET /planning/sourcing/{sku}?location=&need_in_days=`, read-only); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_alternates.py`.

**Interfaces:** `options_for(tenant_id, sku, location, *, today) -> list[SourceOption]` (E06 rows valid on `today`; a `location_code` match beats the global row; lead time and σ through `ParamResolver`; unit cost converted to base currency by `backend/fx`, no rate gives `unit_cost None` ranked last and flagged `cost_unknown`; `otif` from `supplier_health_service` when at least 5 receptions exist, else 1.0 with `otif_source='default'`); `ordered_recently(tenant_id, sku, days=90) -> dict[str, float]` (units per supplier on non-cancelled PO lines); `plan_for_row(tenant_id, sku, location, *, cycle_qty, gap_qty, days_to_shortage, today) -> list[SourceLine]` (uses `policy.sourcing`: shares when two or more options carry `share_pct`, else gap logic).

- [ ] **1. Failing tests:** `test_options_exclude_expired_valid_to`, `test_location_scoped_row_wins`, `test_unknown_fx_cost_ranked_last`, `test_spec_dis01_a_45d_b_7d`, `test_share_70_30_over_a_quarter` (10 sequential orders of 50 units: cumulative shares within ±5 % of 70/30), `test_primary_missing_returns_empty`, `test_route_viewer_can_read`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_supplier*.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(planning): alternate supplier options and source plan for a SKU`.

## Task C22: Ordering adapter and supplier ordering settings

**Lane:** CAPI · **Effort:** M · **Cost:** C1 · **Goal:** a supplier's order days, cut-off, minimum order value, rounding mode and containers are configurable, and one function finalises a supplier's order from them (CORE-25).

**Files:** Create `backend/planning/ordering.py`, `backend/api/v1/supplier_ordering.py` (tag `supplier-ordering`, EXPOSED: `GET/PUT /suppliers/{id}/ordering`, PUT analyst+); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_ordering_adapter.py`.

**Interfaces:** `finalize_line(tenant_id, supplier_id, sku, qty, *, params: Mapping[str, Resolved]) -> RoundedOrder` (pack/layer/pallet from E06, `rounding_mode` and thresholds from resolver params); `finalize_supplier_order(tenant_id, supplier_id, lines, *, today, shortage_days: Mapping[str, int | None]) -> SupplierOrder(lines, mov_met, mov_shortfall, min_order_value, next_order_date, timing, urgent_exception, containers: dict | None)`. The settings route writes `order_weekdays`, `order_cutoff_time` (supplier columns) and `rounding_mode`, `rounding_tolerance_pct`, `min_order_value`, `fill_target` (as `planning_rules` at `supplier` scope, source `user`); never a second store. `containers` is `None` until C23.

- [ ] **1. Failing tests:** `test_finalize_rounds_per_line_mode`, `test_mov_topup_respects_cover_cap`, `test_next_order_date_skips_supplier_holiday` (stub `calendar_for`), `test_weekday_mask_round_trip` ("lun,jue" and 9), `test_settings_route_permission_pair` (viewer 403 + DB unchanged; analyst 200 + rows), `test_settings_write_makes_status_stale`, `test_supplier_rule_beats_global_rule`, `test_up_mode_equals_wave_a_rounding` (property over random qty/pack/moq vs the rounding inside B33 `calc_recommended`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_supplier*.py tests/test_planning_rules_api.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(purchasing): supplier ordering settings and order finalisation`.

## Task C23: Container types store and MILP container extension

**Lane:** none · **Effort:** L · **Cost:** C2 (the MILP already runs per plan) · **Goal:** container types are data, and the constrained plan chooses container mixes and fills toward the target (DIS-04, CR4).

**Files:** Modify `ForecastingCore/forecasting_core/business/purchase_constraints.py` (`SupplierTerms` gains `container_types: tuple[ContainerOption, ...] = ()`, `fill_target: float | None = None`; model below), `backend/planning/ordering_migrations.py` (`container_types(tenant_id, code, volume_m3, payload_kg, pallet_positions, unit_cost NUMERIC, currency, source TEXT, PK(tenant_id, code))`); Create `backend/planning/containers.py` (`list_container_types(tenant_id)` = C04 defaults overridden by rows, each with `source` `default|user`), `backend/api/v1/containers.py` (`GET/PUT/DELETE /planning/container-types`, `POST /purchase-plan/containers/preview` read-only: `choose_containers` + `top_up`); Modify `backend/main.py`, `public_surface.py`. Tests `ForecastingCore/tests/test_purchase_constraints_containers.py`, `backend/tests/test_containers.py`.

**MILP change (only when `container_types` is non-empty; otherwise the legacy `capacity_volume/capacity_weight` path is byte-identical).** Replace `n[S]` by `n[S,k]` (int >= 0 per allowed type `k` with volume `V_k`, payload `W_k`, cost `c_k`; `c_k = 1` when no costs are known). Constraints: `Σ_i vol_i·units_i ≤ Σ_k V_k·n[S,k]` and `Σ_i wgt_i·units_i ≤ Σ_k W_k·n[S,k]`; empty-space shortfall `u[S] ≥ fill_target·Σ_k V_k·n[S,k] − Σ_i vol_i·units_i`, `u ≥ 0` (and the same on weight with `uw`). The stage-3 objective adds `Σ_k c_k·n[S,k] + pen·(u + uw·V̄/W̄)` where `pen = mean_k(c_k/V_k)`, the money paid for air below the target. SOON lines may ride only up to their own `max_qty` guard, so the model never buys beyond cover.

- [ ] **1. Failing tests:** FC `test_legacy_capacity_path_unchanged` (re-run the `tests/test_purchase_constraints.py` fixtures with `container_types=()` and assert identical `PlanResult`), `test_cheapest_mix_for_60_m3` (20GP 33.2 m³ at $2,000 vs 40HC 76.3 m³ at $3,200 gives one 40HC), `test_fill_target_pulls_soon_lines` (52 m³ of need, SOON line 0.05 m³/unit with holding 0.20/unit; air penalty `3200/76.3 = 41.9`/m³ is far above holding `4`/m³, so fill is between 0.90 and 1.0), `test_never_exceeds_payload`, `test_spec_dis04_custom_40hc_67m3_26000kg_at_90pct`, `test_unknown_cost_minimises_container_count`. Backend `test_defaults_are_the_cr4_table`, `test_user_override_labelled_user`, `test_preview_is_read_only`, `test_container_routes_permission_pairs`.
- [ ] **2-3.** FAIL; implement. **4. Run** FC files + `tests/test_purchase_constraints.py tests/test_optimizer_*.py` (focused) + backend files + `GOLD` → PASS. **Golden:** identical (no fixture configures containers).
- [ ] **5. Commit** `feat(purchasing): container types and container-aware constrained plan`.

## Task C24: Ordering and containers UI

**Lane:** none (frontend) · **Effort:** M · **Cost:** C0 · **Goal:** a buyer configures supplier order days, minimum order value, rounding and containers, and builds a container on /compras.

**Files:** Create `Frontend/src/components/suppliers/SupplierOrdering.tsx` (weekday chips Lun-Dom, cut-off time, minimum order value with currency, rounding mode radios up / nearest / tolerance with % field, container types multi-select, fill target slider 50-100 %; each value shows its source badge, "Supuesto" when `default`), `Frontend/src/components/compras/ContainerBuilder.tsx` (per supplier: containers chosen, volume and weight fill bars with the binding axis marked, top-up proposals ordered by days of cover with accept/skip, overflow warnings); Modify `Frontend/src/app/proveedores/page.tsx` (mount, additive), the /compras plan view (mount, additive), `Frontend/src/lib/api.ts`, `translations.ts`. Placement is provisional; C48 decides final navigation.

**i18n (es/en/pt all required):** `ordering.orderDays` "Días de pedido", `ordering.cutoff` "Hora de corte", `ordering.minOrderValue` "Pedido mínimo (valor)", `ordering.rounding.*` ("Redondear hacia arriba / al más cercano / con tolerancia"), `containers.fill` "Llenado {pct} %", `containers.binding.volume|weight`, `containers.topUp` "Completar contenedor", `containers.overflow` "Excede la capacidad en {amount}".

- [ ] **1.** Component tests where `Frontend/package.json` already has a runner for that folder, else `TSC` + the two i18n scripts; behaviour is covered by C22/C23 API tests and C50's walk. **2-3.** Implement. **4. Run** `TSC` + i18n scripts → PASS. **Golden:** n/a.
- [ ] **5. Commit** `feat(ui): supplier ordering settings and container builder`.

## Task C25: Demand-pattern routing in training

**Lane:** RUN · **Effort:** M · **Cost:** C3 (no extra training; narrows models) · **Goal:** intermittent and lumpy series are routed by ADI 1.32 / CV² 0.49 to TSB/Croston, never to a model the user did not select (CR3, CR17).

**Files:** Modify `ForecastingCore/forecasting_core/data/quality.py` (series flag from `classify_pattern` when `n_nonzero >= 4`; the legacy `zero_ratio >= 0.4` rule stays for `insufficient` and when routing mode is `legacy`), `ForecastingCore/forecasting_core/training/router.py` (`ROUTING_TABLE`: intermittent gives `{croston, tsb, ets}`, lumpy gives `{tsb, croston, ets}`, erratic gives the volatile set; still narrowing only; applied before B58's `plan_budget`), `backend/workers/runner.py` (persist `series_pattern`; read `models_cfg.intermittent_routing`), `backend/forecast_store/patterns_migrations.py` (`series_pattern(tenant_id, session_id, series_key, adi, cv2, kind, trailing_zeros, obsolescence_risk, suggested_model, PRIMARY KEY (tenant_id, session_id, series_key))`), `backend/sessions/defaults.py` (default resolution: explicit session value > `tenants.settings.training_defaults.intermittent_routing` > segment `hardware`/`autoparts` gives `adi_cv2` > `legacy`), the model settings UI (admin toggle "Ruteo por patrón de demanda (ADI/CV²)", es/en/pt). Tests `ForecastingCore/tests/test_router_patterns.py`, `backend/tests/test_series_pattern_store.py`.

**Rule (CR17).** Existing tenants stay `legacy` (their models do not change on the next training); `adi_cv2` is the default only for tenants created after C45 and for the two segments. The inventory advisor's measured-band rule (`business/inventory.py` `intermittency_threshold 0.4`) is not changed here.

- [ ] **1. Failing tests:** `test_adi_cv2_flags_lumpy_series_as_intermittent_family`, `test_legacy_routing_default_for_existing_tenant`, `test_segment_hardware_defaults_adi_cv2`, `test_router_never_adds_undeclared_model` (property over random declared sets), `test_tsb_routed_when_declared_only`, `test_pattern_persisted_per_series`, `test_advisor_band_rule_unchanged`, `test_every_series_still_gets_a_forecast`.
- [ ] **2-3.** FAIL; implement. **4. Run** the two files + `ForecastingCore/tests/test_models.py tests/test_intermittent_models.py tests/test_pipeline_champion_noise_aware.py tests/test_data.py` (focused) + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(forecast): route intermittent and lumpy series by ADI/CV²`.

## Task C26: Promotion and price regressors in training

**Lane:** RUN · **Effort:** L · **Cost:** C3 (adds at most 5 columns to ML feature matrices) · **Goal:** planned and past promotions and price are known-future features; a promo-aware forecast is never multiplied again at status time (CORE-23, CR10).

**Files:** Modify `ForecastingCore/forecasting_core/features/engineer.py` (optional `known_future: Mapping[str, np.ndarray]` appended to ML features; statistical models ignore it), `ForecastingCore/forecasting_core/engine.py` (pass-through, after B60), `backend/workers/runner.py` (build windows and price series per series key; write `forecast_series.risk.promo_aware = true` and `promo_horizon_end` for ML winners that used them); Create `backend/planning/promo_calendar.py` (`windows_for(tenant_id, sku, location, category, *, include_past=True) -> list[PromoWindow]` from `promotions` honouring `scope_type`/`scope_values`/`location_code`, status not `cancelled`; depth from `discount_pct` or `1 − promo_price/price`); Modify `backend/inventory/promotion_service.py` (`event_shaped(tenant_id, today, *, skip: Mapping[str, list[tuple[date, date]]] | None = None)`; windows inside `skip` are not returned; additive). Tests `ForecastingCore/tests/test_features_known_future.py`, `backend/tests/test_promo_calendar.py`.

**Acceptance (CORE-23, CR10):** on a seeded fixture (daily series base 20 + weekly season, 8 promotions of 3 days at depth 0.20 raising demand ×1.6) the promo-week MAPE of LightGBM with the regressors is at least 15 % lower than without; otherwise this task is not done.

- [ ] **1. Failing tests:** `test_promo_week_mape_improves_15pct`, `test_features_absent_when_no_promotions` (feature matrix identical to today), `test_stat_models_ignore_known_future`, `test_windows_for_scope_item_and_category`, `test_cancelled_promo_excluded`, `test_risk_flag_written_only_for_promo_aware_winner`, `test_event_shaped_skips_covered_windows`, `test_price_ratio_ones_without_price_column`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `ForecastingCore/tests/test_promotion_uplift.py tests/test_features.py tests/test_promotion_siblings.py` + backend `tests/test_promotion*.py` + `GOLD` → PASS. **Golden:** identical (status-time skip is wired in C40).
- [ ] **5. Commit** `feat(forecast): promotion and price as known-future regressors`.

## Task C27: Store series: per-location censoring and MinT reconciliation

**Lane:** RUN · **Effort:** L · **Cost:** C3 (covariance of at most 1 + #stores series per SKU) · **Goal:** per-store forecasts see their own stockouts as censored demand and add up to the CEDIS forecast (RET-01, CORE-26, CR7).

**Files:** Create `ForecastingCore/forecasting_core/pipelines/reconcile_stores.py` (`reconcile_forecasts(forecasts: dict, residuals: dict, parent_of: Mapping[str, str | None], *, min_obs: int = 12) -> tuple[dict, dict]`; per SKU builds the tree of `sku│store` leaves and the CEDIS node, calls C07 (`shrunk_covariance` when at least `min_obs` aligned residual rows, else `proportional_split` by B41 shares), returns reconciled values and an audit `{method, lambda, n}`); Modify `backend/workers/runner.py` (a) fills `SNAPSHOT_STOCK_COLUMN` per `(sku, location)` from `inventory_snapshots` (B17) for `sku│store` series, (b) calls `reconcile_forecasts` after training with the location tree from `warehouses.parent_code`, (c) writes reconciled series to `forecast_series` as `model = 'reconciled'`, `is_winner = TRUE`, and sets the raw winner's `is_winner = FALSE` for those keys only), `backend/forecast_store/patterns_migrations.py` (`forecast_reconciliation(tenant_id, session_id, sku, method, lambda, n, created_at)`). Tests `ForecastingCore/tests/test_pipeline_reconcile_stores.py`, `backend/tests/test_runner_reconcile.py`.

- [ ] **1. Failing tests:** `test_reconciled_stores_sum_to_cedis` (3 stores + CEDIS, `|Σ stores − CEDIS| / CEDIS < 1e-9`; spec tolerance is ±1 %), `test_short_history_falls_back_to_shares` (T = 8 gives proportional by shares, method recorded), `test_negative_leaf_clipped_and_coherent`, `test_single_location_tenant_unchanged`, `test_censoring_uses_each_locations_stock` (store A stock 0 for 10 days lifted, store B with stock not lifted), `test_runner_writes_reconciled_winner` (persistence function called directly), `test_status_reads_reconciled_winner`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `ForecastingCore/tests/test_hierarchy_mint.py tests/test_censoring_snapshot_source.py tests/test_store_rollup.py` + `tests/test_forecast_store.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(forecast): reconcile store forecasts to the CEDIS and censor per location`.

## Task C28: Customers: segments, targets, fill rate and OTIF, burst attribution

**Lane:** CAPI · **Effort:** M · **Cost:** C2 (worker job) · **Goal:** service per customer and segment is measured from orders vs dispatches (CORE-08, DIS-05, CR9, CR14).

**Files:** `backend/customers/migrations.py` (`customer_segments(tenant_id, segment, fill_target NUMERIC, otif_target NUMERIC, source TEXT, updated_by, updated_at, PK(tenant_id, segment))`; `customer_service_metrics(tenant_id, customer_code, period_start DATE, lines, lines_full, units_ordered, units_shipped, lines_due, lines_otif, computed_at, PK(tenant_id, customer_code, period_start))`; `STATUS_INPUT_TABLES += ("customer_segments",)`); Create `backend/customers/service.py` (segments CRUD), `backend/customers/metrics.py` (`compute_customer_service(tenant_id, since)`: order lines from E14 (`committed_demand` with `order_ref`) vs dispatch rows of the ledger (B18) for the same customer and item between order date and promised/due date + grace, allocated FIFO by due date across that customer-item's open lines; uses `policy.customer_service`), `backend/dataframes/customer_ledger.py` (`units_by_customer(tenant_id, sku, start, end) -> dict[str, dict[date, float]]`), `backend/api/v1/customers.py` (tag `customers`, EXPOSED: `GET/PUT /customers/segments`, `GET /customers`, `GET /customers/{code}/service`, `GET /customers/{code}/backorders`, `GET /inventory/demand-cleaning/attribution?sku=&from=&to=`); register the worker job and a B12 backfill `customer_service_metrics` (batched, resumable). Modify `backend/main.py`, `public_surface.py`. Tests `backend/tests/test_customer_service.py`.

**Defaults:** segment targets are written (source `preset`) only when the `cpg_distribution` segment is declared: `cadenas` fill 0.98, `mayoristas` 0.96, `tradicional` 0.95 (profiles §6.2, flagged as assumptions); otherwise none. A target is never invented. Attribution: `excess_c = max(0, units_c(window) − median_daily_c(prior 28 d)·days)`, shares from `attribute_excess`.

- [ ] **1. Failing tests:** `test_fill_and_otif_from_orders_vs_dispatches` (the C09 example loaded as E14 lines + ledger rows gives 0.5 / 0.85 / 0.25), `test_fifo_allocation_across_open_lines`, `test_segment_targets_round_trip_permission_pair`, `test_segment_preset_only_with_cpg_segment`, `test_target_gap_in_customer_list`, `test_metrics_job_batched_and_idempotent`, `test_burst_attribution_names_customer` (customer A 60 of 100 excess units gives share 0.6), `test_customer_is_never_the_series_key` (Wave A A6 regression with 40 customers).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_committed*.py tests/test_apply_orders_transfers.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(customers): service targets, fill rate, OTIF and burst attribution per customer`.

## Task C29: Committed demand from customer orders: events, priority, credit factor, backorders

**Lane:** none · **Effort:** M · **Cost:** C1 · **Goal:** customer orders reach planning as dated events with priority and credit annotations (CORE-08, DIS-06, DIS-18, CR1, CR14).

**Files:** Modify `backend/inventory/committed_demand_service.py` (add `committed_events(tenant_id, today, horizon_days) -> dict[str, list[CommitmentEvent]]`: `units = quantity × probability/100 × credit_factor(customer)`, `consumes_forecast = not on_top_of_base`, `priority`, `reason` (`credit_hold` | `credit_over_limit` | None), `backorder_age_days`; the old `committed_units(...)` stays for its other callers), `backend/planning/sources/committed.py` (B46; additive: lines carry `provenance={'kind':'commitment','units','consumes_forecast','probability','due_date','customer','priority','credit_factor'}`). Fulfilled lines close automatically when dispatches cover them FIFO (reuses C28 allocation). Tests `backend/tests/test_committed_events.py`.

- [ ] **1. Failing tests:** `test_hold_customer_counts_zero_with_visible_reason`, `test_over_limit_counts_half`, `test_priority_carried`, `test_overdue_backorder_ages`, `test_fulfilled_by_dispatch_closes_line`, `test_events_total_equals_old_units_inside_interval` (backward compatibility for non-hold customers), `test_credit_status_change_makes_status_stale` (C17 watches `customers`), `test_committed_source_covers_flows_declared`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_committed*.py tests/test_planning_sources.py` + `GOLD` → PASS. **Golden:** identical (events not read by status until C40).
- [ ] **5. Commit** `feat(customers): committed demand as dated events with priority and credit factor`.

## Task C30: Returns as a supply source

**Lane:** none · **Effort:** M · **Cost:** C2 (daily job) + C1 · **Goal:** under `returns_policy = gross`, expected resaleable returns enter the time-phased position after inspection (CORE-11).

**Files:** `backend/customers/migrations.py` (`return_rates(tenant_id, key_type, key, rate, resaleable_share, lag_days, n_obs, window_end, source, PK(tenant_id, key_type, key))`, `STATUS_INPUT_TABLES += ("return_rates",)`); Create `backend/planning/returns_stats.py` (`learn_return_rates(tenant_id, window_days=180)`: rate = returned/sold per item×channel, `resaleable_share` = `qty_returned_resaleable/qty_returned`, `lag_days` = median sale-to-return days where document pairs exist else 14 (source `default`), inspection days from E08 `inspection_days` else 7 (source `default`)), `backend/planning/sources/returns.py` (`SupplySource` key `returns`, `covers_flows = {'return'}`; emits one `SupplyLine` per week of the horizon from `policy.returns.resaleable_inflow`; silent when `returns_policy = net`). Tests `backend/tests/test_returns_source.py`.

- [ ] **1. Failing tests:** `test_learned_rate_and_share` (sold 1,000, returned 200, resaleable 140 gives 0.2 / 0.7), `test_net_policy_source_is_silent` (counted once), `test_gross_policy_inflow_enters_position` (14/day from day 22 in the C10 example), `test_default_lag_and_inspection_labelled_default`, `test_rates_change_makes_status_stale`, `test_source_inactive_without_returns_data`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_planning_sources.py tests/test_demand_flow_settings.py` + `GOLD` → PASS. **Golden:** identical (no fixture uses `gross`).
- [ ] **5. Commit** `feat(planning): resaleable returns as a supply source`.

## Task C31: Customers UI

**Lane:** none (frontend) · **Effort:** M · **Cost:** C0 · **Goal:** a distributor sees fill rate and OTIF per customer and segment against their targets, and open backorders by age.

**Files:** Create `Frontend/src/app/servicio-cliente/page.tsx` (route provisional), `Frontend/src/components/customers/{SegmentTargets,CustomerServiceTable,BackorderAging,BurstAttribution}.tsx`; Modify `Frontend/src/lib/api.ts`, `translations.ts`. **i18n (es/en/pt):** `customers.fillRate` "Cumplimiento de líneas", `customers.unitFill` "Cumplimiento de unidades", `customers.otif` "A tiempo y completo", `customers.backorders.*`, `customers.segment.target`, `customers.attribution.title` "Quién empujó este pico".

- [ ] **1-4.** `TSC` + i18n scripts; component tests where a runner exists. **Golden:** n/a. **5. Commit** `feat(ui): customer service screen`.

## Task C32: Class service rules and capital-vs-service curve service

**Lane:** RES · **Effort:** M · **Cost:** C1 (reads stored row inputs) · **Goal:** a person edits the 3×3 service matrix, sees how many SKUs and how much capital move before saving, and sees the capital curve per class (CORE-24, roadmap C5).

**Files:** Create `backend/planning/class_service.py`, `backend/api/v1/service_matrix.py` (tag `planning-service-matrix`, EXPOSED: `GET /planning/service-matrix`, `PUT /planning/service-matrix/{abc}/{xyz}` (analyst+), `POST /planning/service-matrix/preview` (read-only), `GET /planning/service-matrix/{abc}/{xyz}/curve`); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_service_matrix.py`.

**Behaviour:** a cell value = `class` rule (source `user`) else the B48 preset matrix when `service_matrix = "abc_xyz"` (source `preset`) else none (status shows today's flat level). σ_P per SKU is implied from the stored row inputs (`status_snapshot.read_inputs`, B38): `σ_P = safety_stock / z(service_level_used)`; rows with `service_target_used = 'fill_rate'` are excluded and counted (`excluded_fill_rate`). Capital uses `unit_cost`; SKUs without cost make the capital a lower bound (`lower_bound: true`, the existing floor rule `value_completeness`). `z_fn` = B33 `z_for`. The preview returns `skus_changed`, `capital_before/after/delta`, per cell. The cell edit validates 50-99.9 % and warns `not_monotone_in_abc`.

- [ ] **1. Failing tests:** `test_put_cell_writes_class_rule_user_source` (permission pair), `test_cell_edit_moves_class_skus_only` (A·X 0.95 to 0.98 raises SS of A·X rows, others identical), `test_preview_read_only_counts_and_capital` (two SKUs with σ 40/60 and cost 10/5; the delta is hand-computed in the test with a stubbed z), `test_curve_lower_bound_when_cost_missing`, `test_fill_rate_rows_excluded`, `test_out_of_range_422`, `test_class_rule_makes_status_stale`, `test_matrix_equals_wave_b_preset_when_untouched` (default matrix cells equal B48 `SERVICE_MATRIX_ABC_XYZ`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_service_level_classes*.py tests/test_planning_rules_api.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(planning): editable ABC×XYZ service matrix with preview and capital curve`.

## Task C33: Class service UI

**Lane:** none (frontend) · **Effort:** M · **Cost:** C0 · **Goal:** the matrix editor and curve inside Configuración › Reglas de planificación.

**Files:** Create `Frontend/src/components/settings/ServiceMatrix.tsx` (3×3 grid; per cell: level input 50-99.9 %, SKU count, capital, source badge "Supuesto del perfil"/"Tu valor"; preview panel "412 SKUs cambian; capital +$X (al menos si faltan costos)"; curve for the selected cell with the existing `ChartFrame` and responsive chart helpers); Modify `Frontend/src/components/settings/PlanningRules.tsx` (mount; scope picker gains "Clase ABC×XYZ"), `api.ts`, `translations.ts`. **i18n (es/en/pt):** `serviceMatrix.title` "Matriz de servicio ABC×XYZ", `serviceMatrix.preview`, `serviceMatrix.capitalCurve`, `serviceMatrix.lowerBound` "Al menos {amount}".

- [ ] **1-4.** `TSC` + i18n scripts. **5. Commit** `feat(ui): service matrix editor and capital curve`.

## Task C34: σ_L per item×supplier×route in the resolver

**Lane:** RES · **Effort:** S · **Cost:** C1 · **Goal:** safety stock uses the lead-time variability of the actual item×supplier (or supplier×receiving-location) when at least 5 receptions exist (DIS-23, CR15).

**Files:** Modify `backend/planning/resolver.py` (`lead_time_std_days` gains a `learned` candidate at `sku` scope from B22 `item_supplier_lead_time_stats` and, below it, a route candidate keyed `(supplier, receiving location)`, both through `policy.lead_time_route.resolve_sigma`; the supplier-level learned σ stays as today), `backend/inventory/lead_time_stats.py` (`route_lead_time_stats(tenant_id) -> dict[tuple[str, str], list[float]]` from `supplier_lead_time_obs` joined to `reception_history.location`), the supplier scorecard payload (`sigma_source`, `sigma_n`). Test `backend/tests/test_sigma_route.py`.

- [ ] **1. Failing tests:** `test_item_supplier_sigma_with_five_obs` (obs `[10,12,14,10,14]`, supplier σ 3 gives 2.5495, scope `sku`, source `learned`, detail `{level: item_supplier, n: 5}`), `test_four_obs_use_supplier_sigma`, `test_route_level_when_item_has_few`, `test_no_receptions_keeps_wave_a_default` (0.2·L, `default`), `test_scorecard_shows_sigma_source`, `test_new_receptions_make_status_stale`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_lead_time*.py tests/test_param_resolver.py` + `GOLD` → PASS. **Golden:** identical for fixtures whose SKUs have fewer than 5 item-supplier observations (F1 has 4 supplier receptions); if a fixture row has 5 or more, `safety_stock`/`reorder_point`/`recommended_qty`/`signal` of exactly those rows may change, and the commit body names them.
- [ ] **5. Commit** `feat(planning): lead-time sigma per item-supplier and route`.

## Task C35: Supersession in the data path and its list

**Lane:** RUN · **Effort:** M · **Cost:** C2 (once per training run, in memory) · **Goal:** the new item trains on the old item's history before the effective date, and a person can manage supersessions (CORE-18, CR12).

**Files:** Create `backend/dataframes/supersession_stitch.py` (`apply_supersessions(df, edges, *, sku_col, date_col, qty_col, store_col=None) -> tuple[DataFrame, list[dict]]` converting per series to the C13 dict form and back; the stored dataset file is never rewritten), `backend/planning/supersessions.py` (CRUD over `item_supersessions`; validation through `resolve_chains` gives 422 `supersession_cycle` / `supersession_ambiguous`), `backend/api/v1/supersessions.py` (tag `supersessions`, EXPOSED: `GET/PUT/DELETE /inventory/supersessions`, analyst+), `Frontend/src/components/inventory/SupersessionsList.tsx`; Modify `backend/workers/runner.py` (one call before training; notes saved with the session and listed as history adjustments `supersession_stitched`), `backend/main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `backend/tests/test_supersession_stitch.py`.

- [ ] **1. Failing tests:** `test_new_item_history_includes_old_times_factor` (A to B factor 2 before 2026-03-01), `test_notes_listed_with_session`, `test_move_mode_removes_old_history_in_training_only`, `test_original_dataset_file_untouched`, `test_cycle_422`, `test_ambiguous_422`, `test_permission_pairs`, `test_supersession_change_makes_status_stale` (B24 table is watched), `test_old_item_not_reordered_after_effective_date` (B40 behaviour still holds).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_apply_bom_promo_supersession.py` + `GOLD` + `TSC` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(data): supersession history stitching before training and its management`.

## Task C36: UoM, catch weight and MRSL services; item fields UI

**Lane:** CAPI · **Effort:** M · **Cost:** C2 (stats refresh) · **Goal:** purchase units, catch-weight averages and customer MRSL are queryable per item, and editable (CORE-12, CORE-13, CORE-15, CR11).

**Files:** `backend/inventory/units_matrix_migrations.py` (`catch_weight_stats(tenant_id, item_code, avg_weight, n, source, as_of, PK(tenant_id, item_code))`, `STATUS_INPUT_TABLES = ("catch_weight_stats",)`); Create `backend/planning/catch_weight_service.py` (`refresh_stats` from `reception_history.weight`, last 20 receipts, after E13 applies and daily), `backend/planning/mrsl_service.py` (`mrsl_days_for_customer`, `sellable_by_customer(tenant_id, sku, location)` over B17 lots), `backend/planning/uom_orders.py` (`to_purchase_qty(tenant_id, sku, supplier_id, stock_qty) -> {purchase_uom, purchase_qty, stock_qty_actual, factor, source}`; factor from E06 `purchase_uom` × E02; absent gives 1, source `default`), `backend/api/v1/item_units.py` (tag `inventory-units`, EXPOSED: `GET /inventory/items/{sku}/units`, `PUT /inventory/items/{sku}/units` analyst+ via `items_service`, `GET /inventory/items/{sku}/catch-weight`), `Frontend/src/components/inventory/ItemUnits.tsx`; Modify `backend/main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `backend/tests/test_item_units.py`.

- [ ] **1. Failing tests:** `test_to_purchase_qty_caja_12` (84 gives 7 cajas, `ACEITE-1L`), `test_catch_weight_learned_from_20_receipts` (4.62), `test_catch_weight_below_five_obs_uses_nominal`, `test_catch_weight_stats_make_status_stale`, `test_mrsl_allocation_by_customer` (50 / 150), `test_units_edit_permission_pair`, `test_missing_factor_labelled_default`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_apply_items_customers.py tests/test_apply_receptions.py` + `GOLD` + `TSC` + i18n scripts → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(items): purchase units, catch-weight stats and customer MRSL services`.

## Task C37: Size curves for matrix items

**Lane:** RUN · **Effort:** L · **Cost:** C2 · **Goal:** fashion and garment items are forecast at style-colour and split by a learned size curve, with the order matrix grid (CORE-17).

**Files:** `backend/inventory/units_matrix_migrations.py` (`size_curves(tenant_id, scope_type 'style'|'category', scope_key, size, share, n_units, source 'learned'|'file', computed_at, PK(tenant_id, scope_type, scope_key, size))`); Create `ForecastingCore/forecasting_core/pipelines/size_split.py` (`split_forecasts(style_forecasts, curves, size_keys) -> dict` by C15 `split_by_curve`, keeping floats for the forecast path and integers only in the order grid), `backend/planning/size_curves.py` (job `learn_size_curves(tenant_id)`: units by size from the ledger (365 d) per style with fallback `category_curve` then uniform; `PRIOR_K = 50`), `backend/contract/apply_size_curves.py` (the E33 applier, registered so bundles list it, B-R30), `backend/api/v1/order_matrix.py` (tag `order-matrix`, EXPOSED: `GET /inventory/styles/{style}/order-matrix?location=` grid sizes × colours with suggested units, MOQ and pack aware, safety stock per size from `store_sigma(style_sigma, size_share)`), `Frontend/src/components/inventory/OrderMatrix.tsx`; Modify `backend/workers/runner.py` (when `items.style_code` and `attr_size` are present, train at style-colour (sizes summed), then split to size series written as `model = 'size_split'`, winner), `main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `ForecastingCore/tests/test_pipeline_size_split.py`, `backend/tests/test_size_curves.py`.

- [ ] **1. Failing tests:** FC `test_split_sums_to_style_forecast`, `test_integer_split_largest_remainder` (37 units gives 8/21/8); backend `test_curve_learned_with_category_prior` (0.225/0.55/0.225), `test_style_without_sizes_unchanged`, `test_order_matrix_grid_respects_pack`, `test_safety_stock_per_size_not_linear_split`, `test_e33_applier_registered_and_bundle_lists_it`, `test_size_curve_upload_overrides_learned`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `tests/test_apply_items_customers.py` + `GOLD` → PASS. **Golden:** identical (fixtures have no style/size attributes).
- [ ] **5. Commit** `feat(forecast): style-colour forecasting with learned size curves and order matrix`.

## Task C38: Lots across origins: transfer keeps lot, recall lookup

**Lane:** none · **Effort:** M · **Cost:** C0 · **Goal:** lots and expiry survive transfers, lot status is editable, and "which customers received lot X" is answerable (CORE-14, DIS-13, PLT-12 core API).

**Files:** Modify `backend/inventory/transfer_service.py` (on send, lot quantities move FEFO from origin to the transfer; on receipt they become destination lots with the same `lot_code`/`expiry`), `backend/inventory/lot_service.py` (`set_lot_status(tenant_id, lot_id, status, user_id)` with `released|quarantine|blocked|recalled`; `register_produced_lot(tenant_id, item, location, lot_code, produced_on, qty, shelf_life_days)` gives expiry = `produced_on + shelf_life_days`); Create `backend/planning/recall.py` (`customers_who_received(tenant_id, item, lot_code) -> list[dict]` from the ledger's `lot_code` side index, B-R13), route additions `GET /inventory/lots/{lot}/recall`, `PUT /inventory/lots/{id}/status` in `backend/api/v1/lots.py`. Tests `backend/tests/test_lots_origins.py`.

- [ ] **1. Failing tests:** `test_transfer_keeps_lot_and_expiry`, `test_partial_transfer_takes_fefo_lots`, `test_recalled_lot_lists_customers` (L1: 30 to A on 12-01, 20 to B; both listed with quantities), `test_set_lot_status_permission_pair`, `test_lot_status_change_makes_status_stale`, `test_produced_lot_expiry_is_date_plus_shelf_life` (2026-12-14 + 90 d = 2027-03-14), `test_recalled_lot_not_available` (B44 arithmetic still holds).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_lot*.py tests/test_transfer*.py tests/test_status_buckets.py` + `GOLD` → PASS. **Golden:** identical; if the F2 seed sends a transfer of a lot-tracked SKU, only that SKU's lot-derived fields (`at_risk_units`, `usable_stock`) may change, and the commit body names the rows.
- [ ] **5. Commit** `feat(inventory): lots follow transfers, lot status and recall lookup`.

## Task C39: Readiness checklist additions for Wave C inputs

**Lane:** CAPI · **Effort:** S · **Cost:** C0 · **Goal:** the checklist and next-step list ask for what Wave C needs, without moving any score weight.

**Files:** Modify `ForecastingCore/forecasting_core/contract/readiness.py` (additive `COMPONENT_INPUTS`: `C7 += suppliers.container_types, suppliers.order_cutoff_time`, `C9 += customers.segment, customers.priority_tier, customers.credit_status`, `C15 += item_uoms.kind, items.shelf_life_days`; only names that resolve in the entity registry, which the existing test enforces; `COMPONENT_WEIGHTS` untouched), `backend/contract/readiness.py` (checklist steps: "Revisar matriz de servicio ABC×XYZ", "Días de pedido por proveedor", "Contenedores por proveedor extranjero" (importer segment), "Segmentos y metas de servicio de clientes" (distribute), "Fecha de llegada de cada orden abierta"; each step's done-predicate is a count over real rows). Tests `ForecastingCore/tests/test_contract_readiness_wave_c.py`, `backend/tests/test_readiness_wave_c.py`.

- [ ] **1. Failing tests:** `test_component_weights_still_sum_to_100_per_profile`, `test_new_inputs_resolve_in_registry`, `test_checklist_has_wave_c_steps_per_profile`, `test_importer_container_step_only_for_importer_segment`, `test_step_done_flips_when_rows_exist`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `ForecastingCore/tests/test_contract_readiness.py` + `tests/test_readiness*.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(contract): readiness inputs and checklist steps for wave C`.

---

# C-INT: serial lane wiring Wave C into the status path (after B57; CR13)

Every C-int task: **Lane:** CINT · golden-guarded (`GOLD` mandatory, golden diff only where its Golden line allows) · adds its new row keys to `ALLOWED_NEW_FIELDS.json` · appends its reader functions to `test_the_tables_the_computation_reads_are_all_watched` · extends `Frontend/src/lib/api.ts` row types and "Ver por qué" lines (es/en/pt).

## Task C40: C-int 1: phased netting, committed by due date, `late_receipt`

**Effort:** L · **Cost:** C1 · **Goal:** the status uses dated receipts and dated commitments; a PO that lands after the stock-out no longer counts as cover (CORE-05, CR1, CR10).

**Files:** Modify `backend/planning/evaluate.py` (`RowInputs` gains `daily_forecast` (flat rate × horizon), `receipts`, `commitments`; `RowNumbers` gains `shortage_date`, `late_receipt`, `expedite_qty`, `position_by_date` (days 0, 7, L, L+R only); both `to_json`/`from_json` round-trip), `backend/inventory/service.py` (build inputs through `phased.build_positions`; the committed-rate addition (`_committed_units`) is removed; `committed_applied` list and `committed_units` stay for display), `backend/inventory/promotion_service.py` call site (pass `skip` windows of promo-aware winners, C26), `Frontend/src/lib/api.ts`, the status table "Ver por qué" (`late_receipt`: "Llega el {date}, después de quedarte sin stock el {date}"). Test `backend/tests/test_status_phased.py`.

**Behaviour.** The demand vector is the row's existing flat per-day rate (events and adjustment multipliers included, Wave A T9), so a row with no dated receipt and no commitment reproduces today's numbers exactly. `net_requirement(proj, L+R, SS)` replaces `D_P + SS − stock − incoming`; `avg_daily_eff = D_P/P` with `D_P = Σ_{t≤P} (net_demand[t] + commitments(t))`. `late_receipt` (C01) forces the signal to at least `PEDIR_YA`; `covered_by_incoming` is true only when the physical signal is `PEDIR_*`, the position signal is not, and `late_receipt` is false. The `recommended_qty` formula is unchanged; `expedite_qty` is informational (the alternate source, C41, or an expedite). A promotion window inside a promo-aware winner is not multiplied again (`promo_applied_in_model`).

**Golden:** identical except (a) rows where `shortage_date` is before the arrival day of the first eligible receipt (`signal`, `covered_by_incoming`, `late_receipt`, `expedite_qty`), (b) rows whose `committed_applied` has an entry with `consumes_forecast` true (`committed_units`, `avg_daily_eff`, `reorder_point`, `recommended_qty`, `signal`), (c) new keys `shortage_date`, `late_receipt`, `expedite_qty`, `position_by_date`, `promo_applied_in_model`. The commit body lists every affected fixture row.

- [ ] **1. Failing tests:** `test_late_receipt_overrides_incoming_cover` (stock 30, 5/day, PO 100 due day 20, L 10, R 7 gives `PEDIR_YA`, `shortage_date` today+6, `late_receipt`, `covered_by_incoming False`), `test_po_arriving_tomorrow_still_covers` (Wave A S3: stock 50, PO 300 tomorrow gives OK, `covered_by_incoming True`), `test_po_beyond_protection_interval_still_ignored`, `test_no_dated_inputs_equals_golden`, `test_committed_inside_interval_same_quantity_as_rate`, `test_consuming_commitment_below_forecast_adds_nothing`, `test_consuming_commitment_adds_excess` (C 80 vs F 35 adds 45), `test_hold_customer_commitment_ignored`, `test_overdue_commitment_counts_today`, `test_user_expected_date_edit_changes_signal` (C19), `test_promo_not_counted_twice`, `test_row_inputs_json_round_trip_with_phased`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_snapshot.py tests/test_planning_evaluate.py tests/test_committed*.py tests/test_planning_sources.py` + `TSC` + i18n scripts → PASS.
- [ ] **5. Commit** `feat(planning): time-phased position, committed demand by due date and late receipts`.

## Task C41: C-int 2: alternates in the recommendation

**Effort:** M · **Cost:** C1 · **Goal:** when the primary cannot arrive in time the row proposes the gap from an alternate and the cycle from the primary; share rules split orders (DIS-01).

**Files:** Modify `backend/planning/evaluate.py`/`service.py` (after the quantity is known: `gap = min(Q, expedite_qty)` where the primary's `L + 1.645·σ_L` exceeds the shortage day; `alternates.plan_for_row`), `backend/inventory/purchase_plan_service.py` (PO draft lines per `suggested_sources`; a `gap_cover` line is created for the alternate supplier), `api.ts`, "Ver por qué" ("Cubre el hueco el proveedor B (7 días); A llega en 45"). Test `backend/tests/test_status_alternates.py`.

**Golden:** identical except the new key `suggested_sources` on rows with 2 or more lines or `cannot_cover_in_time`; `supplier` and the total `recommended_qty` never change.

- [ ] **1. Failing tests:** `test_gap_goes_to_alternate_primary_keeps_cycle` (DIS-01: A L 45, B L 7 gives `[A cycle, B gap_cover]`), `test_single_supplier_row_has_no_suggested_sources`, `test_sum_of_sources_equals_recommended_qty`, `test_share_split_70_30_over_a_quarter`, `test_alternate_outside_validity_excluded`, `test_plan_lines_follow_sources`, `test_cannot_cover_in_time_flagged`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_alternates.py tests/test_purchase_plan*.py` → PASS.
- [ ] **5. Commit** `feat(planning): alternate sources for the lead-time gap and share splits`.

## Task C42: C-int 3: ordering policy, calendar, MOV, rounding, containers in the plan

**Effort:** L · **Cost:** C1 (+ C2 in the plan) · **Goal:** crossing the reorder point orders about R·d̄; orders respect supplier order days, minimum order value, rounding mode, layer/pallet and containers (CORE-25, CR2, CR16).

**Files:** Modify `backend/planning/evaluate.py` (`RowNumbers` gains `reorder_trigger_qty` (= s), `order_up_to_qty` (= S), `ordering_policy`; quantity = `sS_quantity` when the resolved policy is `sS`, else `base_stock_quantity` (today's number), then `round_order` per resolved `rounding_mode`/thresholds), `backend/inventory/service.py` (resolve the C18 params into `RowInputs`; `next_order_date`, `urgent_exception`, `order_day_blocked` per row via `ordering.finalize_supplier_order`), `backend/inventory/purchase_plan_service.py` (default draft: MOV top-up, rounding, next-order-date hold, container terms), `backend/inventory/optimizer_service.py` (passes `container_types`/`fill_target` to C23's `SupplierTerms`), `api.ts`, "Ver por qué" ("Política: pedir hasta S = {S} cuando la posición baje de s = {s}"). Test `backend/tests/test_status_ordering.py`.

**Golden:** identical for all five fixtures (existing tenants: `base_stock`, `rounding_mode up`, no MOV/containers); new row keys `ordering_policy`, `reorder_trigger_qty`, `order_up_to_qty`, `next_order_date`, `urgent_exception`, `order_day_blocked` only.

- [ ] **1. Failing tests:** `test_existing_tenant_stays_base_stock`, `test_sS_orders_batch_when_crossing` (tenant with global rule `sS`: d̄ 10, L 7, R 7, SS 50, position 189 gives 71, rounded to 72 with case 24), `test_sS_no_order_when_not_below_s`, `test_switch_rule_preview_reports_units_change` (B39 preview: "N SKUs change, +X units"), `test_supplier_order_day_sets_next_order_date`, `test_urgent_exception_when_shortage_before_next_order_day`, `test_mov_topup_in_default_draft`, `test_rounding_tolerance_in_status`, `test_layer_rounding_from_e06`, `test_container_terms_reach_milp`, `test_up_mode_equals_wave_b_calc_recommended` (property), `test_ordering_rule_change_makes_status_stale`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_phased.py tests/test_ordering_adapter.py tests/test_purchase_plan*.py tests/test_optimizer_agrees_with_the_semaforo.py` + `TSC` + i18n scripts → PASS.
- [ ] **5. Commit** `feat(planning): s<S ordering, order calendar, minimum order value, rounding modes and containers`.

## Task C43: C-int 4: store σ, network rollup, "Todas" view

**Effort:** M · **Cost:** C1 · **Goal:** small stores get a correct σ and the all-locations view no longer hides a store stockout (RET-01, CORE-26 view, CR6).

**Files:** Modify `backend/inventory/service.py` (per-warehouse path: where a pooled SKU forecast is split by share, `avg_std = store_sigma(pooled, share, own_sigma, n_obs).value` instead of `avg_std *= share`; where per-store series exist (C27) their own values are used as today), `backend/inventory/status_snapshot.py` (`refresh` writes `location_alerts` into the aggregate row from the per-warehouse rows of the same generation), `api.ts`, the inventory status table (badge "1 tienda sin stock" in the Todas view). Test `backend/tests/test_status_stores.py`.

**Golden:** `status_by_warehouse` rows with `0 < demand_share < 1` may change `safety_stock`, `reorder_point`, `reorder_point_days`, `recommended_qty`, `signal` (the σ bug being fixed, CR6) and gain `sigma_method`, `sigma_used`; aggregate rows gain only `location_alerts`; every other field identical. The commit body lists the rows and the old/new σ.

- [ ] **1. Failing tests:** `test_small_store_ss_within_10pct_of_hand_calc` (σ_d 30, share 0.1, L+R 14, z 1.645 gives `1.645·30·√0.1·√14 = 58.4`), `test_single_warehouse_unchanged`, `test_mean_demand_still_sums_to_aggregate`, `test_all_view_flags_hidden_store_stockout`, `test_all_ok_no_alert`, `test_location_scoped_user_reads_own_rows`, `test_snapshot_carries_location_alerts`, `test_per_store_series_used_as_is`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_locations.py tests/test_status_snapshot.py` + `TSC` + i18n scripts → PASS.
- [ ] **5. Commit** `fix(planning): store safety stock from sqrt-scaled sigma and network rollup of location alerts`.

## Task C44: C-int 5: purchase units, catch weight, MRSL, launch date in status

**Effort:** M · **Cost:** C1 · **Goal:** suggestions come in the unit the supplier sells, catch-weight items order in pieces, MRSL caps overbuying, and a future launch date delays demand (CORE-12, 13, 15, 19).

**Files:** Modify `backend/inventory/purchase_plan_service.py` and `backend/inventory/service.py` (`to_purchase_qty` gives `purchase_uom`, `purchase_qty`, `stock_qty_actual`; catch weight gives `catch_pieces`, `catch_avg_weight`, `catch_weight_source` via `pieces_for_kg`; MRSL: for each customer with MRSL > 0 and at least 20 % of the item's demand, `Q ≤ purchase_cap_mrsl(arrival_remaining, mrsl, customer_daily)/customer_share`, applied with the shelf-life `apply_cap` semantics, new reason `mrsl`; `items.launch_date` in the future masks the phased daily forecast before launch), `api.ts`, "Ver por qué". Test `backend/tests/test_status_units.py`.

**Golden:** identical; new keys only (`purchase_uom`, `purchase_qty`, `stock_qty_actual`, `catch_*`, `mrsl_cap`, `launch_date`).

- [ ] **1. Failing tests:** `test_purchase_qty_in_cajas` (84 gives 7), `test_catch_weight_pieces` (100 kg at 4.62 gives 22), `test_mrsl_caps_order_for_strict_customer` (shelf 75, arrives with 70, MRSL 45, customer 10/day of 20 gives cap 250 and `Q ≤ 500`), `test_mrsl_blocks_moq_reports_reason`, `test_future_launch_delays_demand` (launch +30 d, stock 0: no signal before; quantity covers the window after launch), `test_items_without_attributes_unchanged`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_item_units.py tests/test_shelf_life*.py` + `TSC` → PASS.
- [ ] **5. Commit** `feat(planning): purchase units, catch weight, MRSL cap and launch date in the status`.

## Task C45: C-int 6: new-tenant defaults and golden F5

**Effort:** M · **Cost:** C0 · **Goal:** tenants created after this task start on the new defaults (visible, editable, assumed), existing tenants are provably untouched, and the whole of Wave C has a golden fixture.

**Files:** Modify the tenant creation path (`backend/tenants/` creation hook): global `planning_rules` row `ordering_policy = sS` (source `default`) and `tenants.settings.training_defaults = {"intermittent_routing": "adi_cv2"}`; Create `backend/tests/golden/data/F5_wave_c.json` and extend `backend/tests/golden/fixtures.py`/`capture.py` with `F5_wave_c` (a tenant created through the hook: late receipt, consuming commitment, alternate supplier, sS crossing, MOV supplier, tolerance rounding, store with share 0.1 and a hidden store stockout, catch weight, MRSL, a promo-aware winner); `ALLOWED_NEW_FIELDS.json` consolidated. Test `backend/tests/test_new_tenant_defaults.py`.

**Golden:** F1-F4 and R1 identical; F5 is a new file (the commit states its row counts and "new fixture").

- [ ] **1. Failing tests:** `test_existing_tenants_unchanged_by_new_defaults` (F1 golden), `test_new_tenant_gets_sS_rule_labelled_default`, `test_new_tenant_routing_default`, `test_admin_can_switch_back_to_base_stock`, `test_golden_matches[F5_wave_c]`, `test_f5_covers_every_wave_c_row_key`.
- [ ] **2-3.** FAIL; implement; run `capture --write` only for the new F5 file. **4. Run** `GOLD` twice + the new tests → PASS.
- [ ] **5. Commit** `feat(planning): new-tenant defaults for ordering policy and routing; golden F5`.

---

# CLOSE

## Task C46: Wave C close

**Lane:** none · **Effort:** M · **Goal:** the integration branch is green end to end (the only place the full suites run).

- [ ] **1.** `python scripts/run_tests.py` on `feat/supply-chain-qw` (no dev server running) → PASS; the full engine suite (`ET` without file filter); `GOLD` → PASS; `slow` tests (`-m slow`) → PASS; list in the report every key added to `ALLOWED_NEW_FIELDS.json` by Wave C and every golden rewrite with its task; `git log --format='%H %B' -- backend/tests/golden/data` shows a `Golden:` line in every Wave C commit that touched golden data (else FAIL and name the commit); the Wave C backfills (`customer_service_metrics`, `return_rates`) reach `done` on a copy of the demo tenants.
- [ ] **2.** Regenerate `public-api.json`, `mcp-tools.json`; staleness tests pass. Add assistant operations for the new read routes (`/planning/sourcing`, `/planning/service-matrix`, `/customers`, `/planning/container-types`) so the assistant never answers without data.
- [ ] **3.** Update `CLAUDE.md` "Key Architecture Facts": Wave C files (`forecasting_core/{reconciliation,business/container_plan,policy/{position,sourcing,reorder_policy,demand_pattern,store_sigma,customer_service,returns,class_service,lead_time_route,catch_weight,size_curve,mrsl},features/promo_regressors,data/supersession,pipelines/{reconcile_stores,size_split}}`, `backend/planning/{phased,alternates,ordering,containers,class_service,returns_stats,promo_calendar,size_curves}`, `backend/customers/`) and the CR rulings that bind future work (CR1, CR2, CR6, CR10).
- [ ] **4. Commit** `docs: wave C architecture facts and verification`.

## Task C47: Closing stage 1: verification research

**Lane:** none · **Effort:** M · **Goal:** independent agents re-check every Wave C change against the domain and the code; findings become tasks (roadmap "Closing stages", step 1).

- [ ] **1.** Spawn independent read-only agents (max 3 at once), each given the code and not this plan's conclusions: (a) ordering and position: (s,S) vs (R,s,S) literature, consumption of forecast by orders, rounding and layer rules, MOV top-up, order-calendar semantics; recompute the C01/C03 numbers by hand; (b) forecasting: TSB/ADIDA parameter evidence, ADI/CV² thresholds, √share σ scaling vs correlated stores, MinT-shrink numerics against the published estimator, promo regressors double counting; (c) customer, UoM and containers: OTIF/fill-rate definitions in competitors, container constants against carrier sheets, MRSL conventions, catch weight, supersession and interchange handling.
- [ ] **2.** Re-run the 2026-12-13 audit scenarios (S1-S5) against the integrated code with real uploads; recompute every number by hand; look for silent failures (rows dropped, defaults presented as data).
- [ ] **3.** Output: a findings list with severity, file/line and a proposed test. Each finding that changes behaviour becomes a task in C49.

## Task C48: Closing stage 2: UI distribution analysis

**Lane:** none · **Effort:** M · **Goal:** decide where each Wave C capability lives for the user's ease (roadmap step 2).

- [ ] **1.** Inventory every new or changed screen (supplier ordering settings, container builder, PO expected date, customers/service, service matrix, units and catch weight, supersessions, order matrix, status badges "Llega tarde" / "tienda sin stock", "Supuesto" badges) and where each is mounted today (all placements in C19-C44 are provisional).
- [ ] **2.** Produce an information-architecture proposal with before/after for navigation, screen grouping per profile and role, progressive disclosure, empty states and the implementation-checklist journey; the menu item count must stay identical across profile combinations (B51 rule). Output goes to `docs/plans/` as a dated proposal.
- [ ] **3.** Convert accepted changes into tasks for C49.

## Task C49: Closing stage 3: build what stages 1-2 require

**Lane:** none · **Effort:** M · **Goal:** implement the findings of C47 and the IA changes of C48 with the same SDD loop (implementer, review, merge).

- [ ] **1.** One task per finding or IA change, each with a failing test first, a Golden line, focused tests only. Candidate items already known (to be confirmed or dropped by C47/C48): a per-day forecast path instead of the flat rate in the phased projection (a number-moving change, therefore opt-in per the CR2 rule), navigation placement of the new screens, tuning of `PRIOR_K` and `N0` from the audit data.
- [ ] **2.** Re-run `GOLD`; the Golden lines of these tasks are reviewed by the controller.

## Task C50: Closing stage 4: browser test to the maximum

**Lane:** none · **Effort:** L · **Goal:** every screen touched, every profile, every language, real uploads, clean console and network (roadmap step 4; CLAUDE.md and the `running-stockai` skill).

- [ ] **1.** Browser walk at 1280 px and 360 px, in `es`, `en` and `pt`, for each profile combination (`distribute`, `retail`, `manufacture`, and one combined): `/inventario` (late-receipt badge, "tienda sin stock" in Todas, "Supuesto" badges, "Ver por qué" for phased netting, s<S, store σ), `/compras` (alternate-source lines, MOV top-up, next order date, container builder, purchase units, catch pieces), PO line expected date edit + history, supplier ordering settings, Configuración › Reglas de planificación (service matrix editor + capital curve, `ordering_policy` switch with preview), customers/service screen, supersession list and a stitched forecast, order matrix grid, item units panel, lot transfer and recall lookup, `/implementacion` readiness steps.
- [ ] **2.** The audit scenarios end to end with real uploads (E12 with expected dates, E14 customer orders with a credit-hold customer, E06 alternates, a catch-weight item, a superseded item); console and network clean; the automated suites green once more.
- [ ] **3.** Log defects in `docs/stability.md`; fix blockers via C49-style tasks; the owner deploys once afterwards.
