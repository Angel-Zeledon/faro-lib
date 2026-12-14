# Supply-chain Wave C (core planning) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

> **Revision 2 (2026-12-14).** Revised after the adversarial review `.superpowers/sdd/plan-review-wave-c.md` and eight controller rulings (recorded as CR2, CR13, CR14, CR17–CR23 below). Task ids C01–C50 are unchanged (Wave D cites them); three tasks were added with Wave B's suffix convention: **C29a** (allocation by tier and credit), **C38a** (lot status and recall UI), **C42a** (containers, storage capacity and store pack rounding in the plan). 53 tasks in all.

**Goal:** Build the core planning capabilities every business profile needs on top of the Wave B foundations: time-phased inventory position and alternate sourcing (C1), a real ordering policy with purchasing calendar, minimum order value, rounding modes, pallet/layer and container building (C2), forecasting that understands intermittency, promotions, stores and hierarchy (C3), demand semantics with a customer dimension, returns and backorders (C4), service policy by ABC×XYZ class and σ_L per supplier×route (C5), and supersession, units of measure, catch weight, minimum remaining shelf life and matrix items (C6). Every number that moves for an existing tenant is named in a task's **Golden** line and exercised by seeded golden fixture data (CR22); where a past decision was wrong it changes for everyone (CR2 reversed: s<S is the ordering policy of **all** tenants), announced by a one-time in-app notice with the "Ver por qué" explanation.

**Architecture:** Maths lives in `ForecastingCore` as **pure functions in new files** (Lane 0, tasks C01–C16: no DB, no pandas, no import of any file Wave B owns, so they can start today and cannot conflict with Wave B). Orchestration lives in new files of `backend/planning/`, `backend/customers/` and the existing services. Wiring into the status path is one serial lane (C-int, tasks C40–C45 and C42a) that edits `backend/inventory/service.py`, `backend/planning/evaluate.py`, `backend/inventory/purchase_plan_service.py` and `backend/inventory/optimizer_service.py`, guarded by the Wave B golden suite. Any other Wave C task that edits `service.py`, `optimizer_service.py` or `backend/workers/runner.py` joins the matching serial lane (CR13). Optional modules stay OFF and untouched; Wave C is core.

**Tech Stack:** Python 3 / FastAPI / psycopg2 / Postgres (faro_db), numpy + scipy (HiGHS MILP) inside `ForecastingCore`, pandas/pyarrow only where Wave B allows them, Next.js 14 + TypeScript frontend, i18n in `Frontend/src/i18n/translations.ts` (es / en / pt), responsive primitives of the responsive wave (`Dialog`/`Sheet`, `ResponsiveTable`, `ScrollX`, `FilterBar`, `ChartFrame`, `useBreakpoint`).

**Specs and sources:** `docs/plans/2026-12-13-supply-chain-roadmap.md` (Wave C C1–C6, Principles, Closing stages), `docs/specs/2026-12-14-business-profiles-capabilities.md` (§1 CORE-xx, §5, §8.2, §9 WP-C1…WP-C6 and WP-C-int, §13), `docs/specs/2026-12-14-data-contract-v2.md` (E01 items, E02 uoms, E05 suppliers, E06 item×supplier, E08 item×location policy, E09 customers, E10 sales, E12 supply orders, E13 receptions, E14 customer orders, E20 promotions, E21 supersessions, E24 price lists), `docs/plans/2026-12-14-supply-chain-wave-b.md` (interfaces C builds on; cited as `B<n>` = Wave B Task n), `docs/plans/2026-12-14-supply-chain-wave-d.md` (what Wave D expects from C: RD12, RD17, the tag-to-task map), `docs/plans/2026-12-14-responsive-wave.md` and `docs/specs/2026-12-14-responsive-mobile-tablet.md` (cited as `resp<n>` = responsive-wave Task n), `docs/plans/2026-12-13-supply-chain-quick-wins.md` (Wave A rulings revisited: committed demand as a rate → time-phased, s<S split deferred to C, σ_L default `0.2·L`), `CLAUDE.md`.

**Preconditions.** Lane 0 tasks (C01–C16) have **no precondition**: they start from `feat/supply-chain-qw` as it is today and create only new files. C17 (scaffolding) has B1, B11 and B45 as its only preconditions and may merge now. Every other task lists its Wave B tasks in the dependency table; none starts before those are merged. C-int tasks start after **B63** (the last SVC-lane task) and **B55** (the last INV-API-lane task, which edits `optimizer_service.py`) are merged, with no early start (CR13).

**Task ids:** `C01…C50` plus `C29a`, `C38a`, `C42a`; worktree `sc-c<NN>`, branch `sc/c<NN>-<slug>`, database `forecasting_c<NN>`. In the dependency table `B<n>` is Wave B Task `<n>` (`B2b` = Task 2b), `resp<n>` is responsive-wave Task `<n>`, `—` means none.

---

## Global Constraints (bind every task)

1. Code, comments, identifiers, test names, commit messages and docs in **English**. Every user-visible string goes through `Frontend/src/i18n/translations.ts` with **all three** catalogues `es`, `en` and `pt` (keys English; `es` Spanish with tuteo, never voseo; `pt` Brazilian Portuguese). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text and run **all three** verification scripts it ships from the repo root before committing (alias **I18N**): `python .claude/skills/stockai-i18n/scripts/check_parity.py` (es/en/pt counts, gaps, duplicates), `python .claude/skills/stockai-i18n/scripts/check_missing.py` (keys the UI asks for that the catalogue lacks), `python .claude/skills/stockai-i18n/scripts/check_placeholders.py` (a `{x}` a call site would render raw, in any language). The backend returns codes and params, never Spanish (reason codes, `sigma_source`, checklist step codes each get a `translations.ts` label in the three languages); backend-only artefacts (rejected-rows files, templates, PDFs) take Spanish from `backend/contract/locale_es.py` keyed by code.
2. Read `CLAUDE.md` first. pandas/numpy/pyarrow only where Wave B Global Constraint 2 allows (`backend/dataframes/`, `backend/utils/temporal_agg.py`, `backend/workers/runner.py`; Lane 0 files use numpy and the standard library only). Maths and pure rules in `ForecastingCore`. **Never touch `backend-rs/`.** No feature gates, no `require_feature`, no plan comparison; `backend/entitlements/plans.py` numbers unchanged. Optional modules stay OFF by default, write only their own tables, add no column to core tables; core never imports a module.
3. Worktree per task, from the integration branch: `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-c<NN> -b sc/c<NN>-<slug> feat/supply-chain-qw`. Never edit the main checkout nor another task's worktree.
4. Own database per task: `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_c<NN>"` (ignore "already exists"). An empty DB self-bootstraps through `run_all()`. Lane 0 tasks need no database.
5. Commands (Git Bash). `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-c<NN>`, `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Verify once: `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -c "import forecasting_core;print(forecasting_core.__file__)"` prints a path inside `$WT`.
   - **BT** (backend tests, from `$WT/backend`): `SECRET_KEY=wave-c-test-secret-key-0123456789abcdef FRONTEND_URL=http://localhost:5000 DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_c<NN> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <paths> -q`
   - **ET** (engine, from `$WT/ForecastingCore`): `PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m pytest <the task's named test files> -q`. **Owner directive: implementers run focused tests only** — the files a task names plus the existing test files it lists. The full engine suite (`pytest tests/ -q`), the full backend suite and `python scripts/run_tests.py` run **only in C46** (and by the controller at merge time when a task says so).
   - **GOLD**: `BT tests/golden -q` (exists from B2b). Mandatory for every task that touches `backend/inventory/`, `backend/planning/`, `backend/profiles/`, `backend/modules/`, `backend/customers/`, `ForecastingCore/forecasting_core/policy/`, `backend/forecast_store/` or `backend/workers/runner.py` (GC15 overrides this for Lane 0).
   - **TSC**: from `C:/Users/Jahir/Documents/forecasting/Frontend`: `npx tsc --noEmit -p $WT/Frontend/tsconfig.json` (junction `$WT/Frontend/node_modules` → main checkout's; never `npm install`).
   - **RESP**: `SMOKE_BASE=http://localhost:<port> node Frontend/tests/responsive.mjs` with `SCREENS=<the task's routes> WIDTHS=360,390,768,1024,1440` (responsive wave Task 1). It needs a dev server, so **the controller runs it at merge time** on the port the `running-stockai` skill assigns (GC6); the implementer lists the routes in the commit body (`RESP-SCREENS: compras,proveedores`) and runs the pure-helper unit checks and TSC + I18N himself.
   - Confirm once per task that the backend config honours `DATABASE_URL` over `backend/.env`.
6. Do not start dev servers (8010/8011/5000 are shared; the jobs table IS the queue). **No deploy, no push, no merge by implementers.** The only deploy of the whole program happens once, after C50, by the owner.
7. TDD: failing test first for every behaviour change. Tests assert state with direct DB queries; every new mutating route has a permission pair (viewer 403 + state unchanged, analyst success; admin-only routes: viewer 403 + analyst 403 + admin success); no either/or asserts; quota/rate tests set `settings.testing_mode = False` themselves; fixtures `test_tenant`, `auth_headers`, `analyst_headers`, `viewer_headers`. Lane 0 tests assert **hand-derived numbers** written in the test as arithmetic comments; every test that names a number in this plan carries its derivation.
8. **Golden rule and protocol.** A golden diff is allowed only for the rows/fields a task's **Golden** line names (a predicate counts as a name). The golden suite captures status rows, the derived recommendation list (`generate_recommendations`), `get_morning_briefing`, `purchase_plan_service.plan` and the optimizer entries (B2b), so **every Golden line ends with "and the derived recommendation, briefing, plan and optimizer entries of the same SKUs"**. Protocol for a task that moves a number (CR22): (1) add the task's **seed rows** to `backend/tests/golden/fixtures.py` (additive seed functions, one per task, named in the task) and run `python -m tests.golden.capture --write` **before any code change**; commit it as `test(golden): seed rows for <task>` (the diff must be new rows only, existing rows byte-identical); (2) implement; (3) run `capture --write` again: the diff is exactly the named change; the summary goes in the commit body under a `Golden:` line listing row, field, old → new. Added keys go into `backend/tests/golden/ALLOWED_NEW_FIELDS.json` in the same commit. Golden files are rewritten only with `python -m tests.golden.capture --write`. Any `date.today()`/`datetime.now()`/`CURRENT_DATE`/`NOW()` a task adds on the status path goes through `backend/planning/clock.py` (B2); Lane 0 functions take `today` as an argument and never read a clock.
9. Provenance: every value a task introduces carries its source in the vocabulary `user | file | sync | supplier_rule (=contract "rule") | learned | derived | preset | default`; `ASSUMED_SOURCES = {preset, default}`; "Ver por qué" shows it.
10. **Migrations.** `backend/db/migrations.py` is edited **once**, by C17 (CR18). Every other task writes DDL only into the migration module C17 registered **for that task** (named in each task; C17's table lists the owner of each module). A module has exactly one owner task; two tasks never edit one module, and every task that writes into a C17 module depends on C17. Every DDL is idempotent (`IF NOT EXISTS`, and a `pg_constraint`/`pg_catalog` check before any `DROP`/`ADD CONSTRAINT`, so a re-run is a no-op); no silent `NOT NULL DEFAULT` that looks like data. Tables the status computation reads go into that module's `STATUS_INPUT_TABLES`. **Cache invalidation:** every state change that affects status invalidates the cached status — tables through `STATUS_INPUT_TABLES`; state outside tables calls `status_snapshot.bump(tenant_id, reason)` (B1) in the same transaction. Every task that makes the status path read something new appends its reader functions to `test_the_tables_the_computation_reads_are_all_watched` and adds a test "change X → `ensure_fresh` recomputes".
11. **Shared registries** (`backend/main.py`, `backend/api/public_surface.py`, `backend/mcp/operations.py`, `Frontend/src/i18n/translations.ts`, `Frontend/src/lib/api.ts`, `backend/service_config/registry.py`, `ForecastingCore/forecasting_core/policy/params.py` once B35 creates it, `ForecastingCore/forecasting_core/contract/entities.py`, `backend/contract/backfills.py`, `backend/workers/worker.py`): additive edits only. New router tags are classified in `EXPOSED_TAGS`/`INTERNAL_TAGS`; a non-DELETE write with no inverse goes into `DESTRUCTIVE_WRITES`. Regenerate `Frontend/src/data/public-api.json` (`$PY -m backend.scripts.export_public_api`) and `mcp-tools.json` (`$PY -m backend.scripts.export_mcp_tools`) in the task; the controller regenerates after each merge instead of hand-merging generated files. Never add re-exports to package `__init__.py` files.
12. Back-compat: every v1 endpoint keeps its response shape (new keys only); the trial path (`/prueba` → `POST /trial`) gains no question; sessions stay permanent.
13. Commits: conventional (`feat(planning): …`, `test(policy): …`), small, each ending with the trailer below (Wave B's; the controller rule is that every commit carries the model that authored it, consistently within a wave):
    ```
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push, no merge (the controller merges).
14. **Data backfills never run at boot.** `run_all()` runs DDL only. Backfills register with `backend/contract/backfills.py` (B12) and run in the worker as per-tenant batched jobs (≤ 5,000 rows per statement, resumable, idempotent, duration logged). Every task with an irreversible data step has a **Rollback** line.
15. **Lane 0 rule.** A Lane 0 task creates **only** the files it lists (one new source file + one new test file, both under `ForecastingCore/`), may import only the standard library, numpy and the **existing** FC modules it names, and must not edit any existing file (not even `__init__.py`). It never imports a Wave B file (`policy/{service_level,safety_stock,order_qty,signal,params,locations,supply,demand_share,calendar,availability,ordering,presets}.py`, `contract/{graph,uom}.py`, `training/budget.py` do not exist yet and are Wave B's). Where a value belongs to Wave B (z-score, safety stock, calendar, UoM `convert`) the function takes it as an argument (`z_fn`, `ss_trigger`/`ss_protection`, `is_working`, `factors`). The task names the later task that wires it. Lane 0 tasks run `ET` on their own test file only, need no database and **no golden: GC15 overrides GC5's GOLD rule for Lane 0**. (Informational: B1's `status_snapshot.code_hash()` hashes every `policy/*.py`, so each Lane 0 merge invalidates cached snapshots once; harmless before the single deploy.)
16. **Counted once.** Any new demand or supply source declares `covers_flows` (B45/B46) and ships a test that the same unit is not counted twice (commitments vs forecast, returns vs net demand, promotions vs promo-aware models, special orders vs forecast, online reservations vs store stock).
17. **No number moves silently (CR22).** A behaviour that changes a number for an existing tenant is one of: (a) a bug fix or pure improvement that **applies to everyone**, named in the task's Golden line and exercised by that task's seed rows; (b) a change that depends on data the tenant has not given, which **applies only when that data exists** (a supplier with an order calendar, a minimum order value, E06 layer/pallet quantities, an alternate supplier, a customer MRSL, a launch date, a container type, a storage capacity); (c) a past decision that was wrong (CR2), which changes for everyone and is announced by the one-time notice of C45. There is no "off for existing tenants" escape hatch, and no task ships a resolver parameter whose only purpose is to freeze today's number. Every moved number gets a "Ver por qué" line that says what changed.
18. Every task states its compute cost class (`C0` CRUD/SQL, `C1` arithmetic inside the status pass O(rows), `C2` per-run batch job, `C3` adds model training) — roadmap principle 4.
19. **UI tasks (CR21).** UI uses the responsive primitives: `ResponsiveTable`/`ScrollX` (sticky first column on phone) for every table and matrix, `Dialog`/`Sheet` and `Popover` for overlays and help, `FilterBar` for filters, `ChartFrame` and the responsive chart helpers for every chart, `useBreakpoint()` and the media-query classes of responsive Task 2 for layout; **no local `narrow ? A : B` forks**, no new hover-only help. Every UI task depends on the responsive tasks it uses (4 Dialog, 5 ResponsiveTable, 6 FilterBar, 7 ChartFrame, and the screen task of any route it mounts into: 11 /compras, 12 /inventario, 13 /pedidos, 18 /proveedores, 20 /configuracion) and is tested at **360, 390, 768, 1024 and 1440 px** (RESP with `SCREENS=<its routes>`; pure helpers in plain-node unit checks). Every string es/en/pt; I18N (three scripts) and TSC pass.

## Review Focus

1. **A purchase order that arrives after the stock-out.** Pure form (C01): stock 30, 5/day, PO of 100 due day 20, lead time 10 → `late_receipt`, shortage day 6, signal PEDIR_YA. Integrated form (C40): the same stock and rate with the PO due **day 15** (inside the protection interval L+R = 17, so today's code still treats it as cover) → today OK/covered; after C40 PEDIR_YA, `late_receipt`, shortage today+6, `expedite_qty 20`. Tests `test_late_receipt_overrides_incoming_cover` (day 15) and `test_po_beyond_protection_interval_still_ignored` (day 20).
2. **A customer order that is also in the forecast**: the order consumes the forecast of its week instead of adding to it (`max(F, C)`), and a non-consuming commitment still adds. Test in C01 and C40.
3. **A promotion counted by the model and again by the uplift multiplier**: one application. Test in C26 (`test_promo_not_counted_twice`) and C40.
4. **s<S must lower, not raise, cycle stock.** S is today's order-up-to level, s the continuous reorder level below it (CR2). Deterministic check, d̄ 10, L 7, R 7, SS 50 (ss_trigger 40): average start-of-day on-hand 85 under s<S against 120 under today's daily base stock (the earlier draft's S = s + R·d̄ would have held about 155). Test in C03 (`test_average_on_hand_below_base_stock`) and C42. The golden diff of C42 names every row that moves (position between s and S stops ordering) and existing tenants see the one-time notice.
5. **A container top-up must never exceed capacity or invent demand**: the top-up stops at the fill target, never beyond the payload or volume, and only adds units within the item's cover cap. Test in C04 and C23.

## Rulings on spec conflicts (binding; cited by tasks as CR<n>)

- **CR1** *(amends Wave A T1 ruling and roadmap C1)* Committed demand is time-phased: a commitment's units (quantity × probability × credit factor) are deducted **on its due date** (overdue → day 0). A commitment that `consumes_forecast` (contract E14; today's `on_top_of_base = false`) consumes the forecast of its 7-day bucket (bucket demand = `max(F, Σ p·q consuming) + Σ p·q non-consuming`); a non-consuming commitment adds. The old "extra rate over L+R" disappears; for non-consuming commitments due inside the protection interval the total units counted are identical. Rows that move are named in C40's Golden line (open `on_top_of_base = FALSE` commitments, which `active_by_sku` drops today, and overdue commitments).
- **CR2** *(supersedes the opt-in of the first draft; controller rulings 1 and 2; owner: "if a past decision must change, change it")* **s<S is the ordering policy of ALL tenants.** Ordering about one unit on crossing the reorder point is a known defect, so it is fixed for everyone, not frozen for existing tenants.
  - **Definition.** `S` = **today's order-up-to level**: `S = max(d̄·(L+R) + SS_protection, s + moq_rounded(moq, pack))`. `s` = the continuous **reorder level**: `s = d̄·(L+W) + SS_trigger`, where `W` = days until the next allowed order day (0 when any day is allowed), `SS_trigger` = safety stock over `L+W` and `SS_protection` = today's safety stock over `L+R`, both computed by the caller with B33 `safety_stock` (so Lane 0 imports nothing from Wave B). The earlier draft's `S = s + R·d̄` with `s = d̄(L+R)+SS` is withdrawn: it held about `R·d̄` more than today and `R·d̄` more than textbook (s,S).
  - **Trigger and quantity.** The order triggers when `position <= s` (the same non-strict comparison `_calc_signal` uses) and its quantity is `S − position`, before rounding. Layer and pallet thresholds are evaluated on the **raw** quantity; the order-day search is bounded to 14 days and documented. The semáforo's reorder point under s<S is `s` (C42 passes it to `_calc_signal` for the PEDIR_PRONTO band; the SOBRESTOCK threshold stays on `S`).
  - **Worked example and deterministic check.** d̄ 10, L 7, R 7, W 0, `ss_trigger 40`, `ss_protection 50` → `s = 10·7 + 40 = 110`, `S = 10·14 + 50 = 190`. Position 110 → `190 − 110 = 80` → pack 24 → **96**; position 111 → 0; position 100 → 90 → 96. With MOQ 100 / pack 24: `moq_rounded = 120`, `S = max(190, 110 + 120) = 230`, position 110 → 120. Average on-hand over a steady-state cycle (orders at the start of a day, arrival after L days): s<S cycles every 8 days with Q = 80, start-of-day on-hand `110,100,90,80,70,60,50,120` → **mean 85** (end-of-day mean 75); today's daily order-up-to holds a constant 120 at the start of a day (110 at the end). The continuous approximations are `SS_trigger + Q/2 = 40 + 40 = 80` for s<S and `SS + d̄·R = 120` for today. The first draft's S = 260 would have averaged about 155.
  - **Effect on existing tenants (named in C42's Golden line, announced by C45).** Quantity at or below `s` is unchanged (`S − position`, identical to today's `ROP − position`). What moves: rows with `s < position ≤ S` stop ordering (today they order the small gap), so their `signal` goes PEDIR_PRONTO → OK and `recommended_qty` goes to 0; `reorder_point`/`reorder_point_days` now report `s`; `order_up_to_qty` (new key) reports `S`. `ordering_policy ∈ {base_stock, sS}` stays as a parameter with system default `sS`; `base_stock` (today's `max(0, S − position)`) remains selectable by an explicit user rule on Configuración › Reglas de planificación, and no tenant is moved to it automatically. The first-draft preview ("N SKUs change order quantity, +X units") becomes the data of the notice.
- **CR3** *(resolves "Lane 0 examples: TSB/ADIDA, MinT" vs the code)* TSB (`TSB_ALPHA = TSB_BETA = 0.1`), ADIDA, IMAPA (`models/intermittent.py`), `croston_classification` (`analysis/distribution.py`, ADI 1.32 / CV² 0.49) and `HierarchicalReconciler.mint` (`hierarchy.py`) **already exist**. Lane 0 does not rebuild them: C05 adds the missing pure routing rule on top of `croston_classification`, and C07 adds the missing **full-covariance shrunk MinT** (the existing `mint` builds a diagonal W from per-series variances, so its `shrinkage` argument is a no-op and its docstring promises Schäfer–Strimmer). `hierarchy.py` stays untouched in Wave C; C49 carries the candidate to delegate `mint` to `reconciliation.shrunk_covariance` or fix the docstring (it is called from `engine.py:779`).
- **CR4** *(resolves DIS-04 fixture vs real capacities)* Default container table (tenant-editable, stored with source): `20GP` 33.2 m³ / 28,200 kg / 10 pallet positions; `40GP` 67.7 m³ / 26,700 kg / 20; `40HC` 76.3 m³ / 26,500 kg / 20. The spec's "40HC (67 m³ / 26,000 kg)" is a test fixture (67 m³ is the standard 40'); the DIS-04 acceptance test passes it as an explicit custom type. Default `fill_target = 0.90` (importer segment preset, profiles §6.2), measured on whichever of volume or weight binds, never above 1.0. Fill is measured on internal volume; real stowage reaches about 85–90 %, so each type carries an optional `usable_pct` (default 1.0, tenant-editable) that scales the hard cap.
- **CR5** *(resolves WP-C1 "FC/policy/position.py" vs B45 types)* `policy/position.py` works on **day offsets** and plain dataclasses (`Receipt`, `Commitment`); `backend/planning/phased.py` (C20) converts B45's `SupplyLine`/`DemandLine` and dates to offsets. FC never imports backend.
- **CR6** *(resolves RET-01 σ bug)* A location's σ is `pooled_σ·√share` (independent stores), blended with its own series σ when ≥ 8 periods exist: `w = n/(n+26)`. This replaces the linear `avg_std *= share` in the per-warehouse path and is a **bug fix for all tenants** (named in C43's Golden line: F2/R1 per-warehouse rows with `0 < share < 1`). Single-warehouse tenants (share 1) do not move.
- **CR7** *(resolves roadmap "champion per series")* B53's `forecast_series.is_winner` already stores the champion per series (`sku│store` keys); C3 reuses it and adds no second champion logic. A reconciled winner keeps the raw winner's risk band (C27).
- **CR8** *(resolves CORE-24 vs B34's scope list)* `planning_rules.scope_type` gains `class` (scope_key `A|X` … `C|Z`), inserted in `SCOPE_ORDER` between `category` and `location_role`. A `class` rule is `user`-sourced and outranks both the B48 ABC×XYZ preset matrix and a `global` rule. C17 registers the module, C18 widens the CHECK, updates `SCOPE_ORDER`, `PARAMS` and the B35 tests that pin the 9-tuple.
- **CR9** *(resolves roadmap C4 "peak→trough detector")* Wave A T10 already ships the detector (`data/bursts.py`: median + 3 scaled MADs, valley or price-drop confirmation, pending peak at the end of history). C4 adds only **attribution to customers** and the review UI; no second detector.
- **CR10** *(resolves CORE-23 vs the status-time uplift)* Planned-promotion uplift is applied in the status path today (`promotion_service.event_shaped`). When the winning model of a series was trained with promo regressors (C26) and the promotion window lies in its forecast horizon, the status path must **not** apply the learned uplift for that window (`promo_applied_in_model = true`, shown in "Ver por qué"). Acceptance (CORE-23): promo-week MAPE on the 8-promotion fixture satisfies `MAPE_reg ≤ 0.85·MAPE_base` (at least 15 % lower, relative), else C26 is not done.
- **CR11** *(resolves "UoM conversion maths" as a Lane 0 example)* The conversion function itself (`UNIVERSAL_CONVERSIONS`, `convert`) is B13's `forecasting_core/contract/uom.py`; Lane 0 cannot import it. Lane 0 delivers what B13 does not: catch weight and purchase-unit translation (C14), pack/layer/pallet rounding (C03).
- **CR12** *(resolves E21 vs CORE-18 wording)* `factor` = new units per old unit. `effective_date` is a **required** key of an edge (E21). Chains resolve hop by hop in dependency order; `history_mode = copy` keeps the old item's history on the old item, `move` removes it; only dates strictly before a hop's `effective_date` are stitched; sales of the old item on/after that date stay with it. An old item with two different successors **at the same location scope** is ambiguous: no stitching, issue `contract.supersession.ambiguous`. `type = 'interchange'` edges never stitch; they only form interchange groups.
- **CR13** *(supersedes the first draft; controller ruling 3; resolves "C-int after B44/B46" vs the SVC lane)* C-int tasks need B44 and B46 functionally, but `service.py` is edited by B50, B54, B56, B57 and **B63** in the SVC lane and `optimizer_service.py` by **B55** in the INV-API lane. Therefore: **C40 depends on B63** and **C42 depends on B55**; the C-int lane (C40 → C41 → C42 → C42a → C43 → C44 → C45) starts only after B63 and B55 are merged, with no early start. **Any C task that edits `backend/inventory/service.py`, `backend/inventory/optimizer_service.py` or `backend/workers/runner.py` sits in the serial C-int lane (first two) or the RUN lane (the runner)**; C37 is added to RUN (C25 → C26 → C27 → C35 → C37) and depends on B60.
- **CR14** *(supersedes the first draft; controller ruling 5)* The service target of a customer is, in this order: the customer's own `service_level` (E09, B11 `customers.service_level`) > its segment's target (`customer_segments`) > none. A target is never invented. Credit factors follow DIS-18: hold ×0, over limit ×0.5, both editable per tenant; `customers.credit_status` is the enum `ok | hold | over_limit` (over limit is reported by the ERP; neither E09 nor B11 holds open receivables).
- **CR15** σ_L per item×supplier or per route needs ≥ 5 observations (B22 `item_supplier_lead_time_stats` returns `(mean, std, n)`, with the **sample** std, ddof 1); below that the supplier-level σ_L stands and below that Wave A's `0.2·L` default (B-R10). Own variance is shrunk toward the parent with weight `k = 5`. It applies to everyone with ≥ 5 observations (a pure improvement, CR22) and is named in C34's Golden line.
- **CR16** *(resolves WP-C2 "FC/policy/order_qty.py")* B33 creates `order_qty.py` with `calc_recommended`; C writes its ordering maths in the new `policy/reorder_policy.py` so the two never share a file. C42 calls it from the evaluation step.
- **CR17** *(supersedes the first draft)* Routing never adds a model the user did not select (B-R24, router docstring). `adida`/`imapa` are `ENGINE_ONLY_MODELS` and absent from the product's selectable set, so the roadmap's "TSB/ADIDA" is met by **TSB** in the product; ADIDA stays engine-only on benchmark evidence (C47(b) re-benchmarks). The intermittent flag changes from `zero_ratio ≥ threshold` to the ADI/CV² classification (C25). The routing mode `adi_cv2` is the default for **all** tenants, because the ratio rule misclassifies lumpy series (a pure improvement under CR22), subject to the acceptance test of C25 (the routed set is not worse than the legacy rule on the routing fixture); `legacy` stays selectable per session/tenant. If the acceptance fails, the default stays `legacy` and this ruling is reopened by the controller.
- **CR18** *(controller ruling 4; resolves the contradiction with Wave B GC10)* Wave B's MIG lane ended with B45 (merged). **C17 makes the single allowed edit to `backend/db/migrations.py`** in Wave C, registering Wave C's migration modules after the last Wave B module; there is no conflict because B45 is merged. Before editing, C17 checks that no open Wave B branch touches the file (`git log feat/supply-chain-qw..sc/b* -- backend/db/migrations.py` is empty). Every task that writes into one of those modules depends on C17, and a module has exactly one owner task (parallel edits to one module are forbidden).
- **CR19** *(controller ruling 5; resolves "never a second store")* The minimum order value uses the **existing** `suppliers.min_order_value` (Wave A purchase constraints and the MILP read it, E05/B14 write it). The resolver's supplier-scope candidate for `min_order_value` reads that column; C22's settings route writes that column with `min_order_value_set_by`; no `planning_rules` row exists for it.
- **CR20** *(controller ruling 6)* Capabilities Wave D expects from Wave C (RD12, RD17 and the review's list) are tasks with dependencies, not notes: CORE-34 storage capacity, RET-09 store pack rounding, same-origin consolidation → **C42a** (with C23); RET-22 omnichannel reservations and RET-19 special orders → **C29**; DIS-07/DIS-18 allocation → **C29a**; interchange availability (DIS-10, CORE-18) → **C44** (and C29a for allocation); price lists as known-future prices (CORE-23) → **C26**; per-customer availability (CORE-15) → **C44**; lot status and recall UI → **C38a**.
- **CR21** *(controller ruling 7)* UI tasks use `ResponsiveTable`, `Dialog`/`Popover`, `ChartFrame` and the other responsive primitives (GC19) and are tested at 360/390/768/1024/1440; every UI string es/en/pt; GC1 lists the three I18N scripts.
- **CR22** *(controller ruling 2; replaces the resolver-parameter escape hatch of the first draft)* No number moves silently. Each task that moves a number for an existing tenant adds **seed rows to the golden fixtures** that exercise the change, follows the capture-before/capture-after protocol of GC8, and states a named `Golden:` line (row, field, why). A pure improvement applies to everyone; a change that depends on data the tenant has not given applies only when that data exists; a wrong past decision changes for everyone and is announced (CR2). Applies to: C25 routing, C34 item σ_L, C40 commitments and late receipts, C41 plan lines, C42 s<S / rounding / MOV / order day, C42a, C43, C44.
- **CR23** *(controller ruling 8)* Every Lane 0 FIX item of the adversarial review (C01, C02, C03, C05, C07–C13, C15, C16) is applied exactly as the review specifies, including the corrected fixtures (C02 stock 50; C08 `[1,1,0.8,0.8,1.0,1.0,1.0]`; C05 cut-off series; C03 `reorder_levels`).

---

## Execution map

**Lanes** — tasks in one lane never run concurrently; merge in the order listed. A task may sit in several lanes.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| L0 | none (new files only) | C01 … C16, fully parallel, any time |
| MIG | `backend/db/migrations.py` | C17 (the only editor in Wave C, CR18) |
| MODS | one migration module per owner task (C17's table) | no lane needed: one owner per module |
| RES | `ForecastingCore/forecasting_core/policy/params.py`, `backend/planning/resolver.py` | C18 → C32 → C34 |
| RUN | `backend/workers/runner.py` | C25 → C26 → C27 → C35 → C37 (after B60) |
| WRK | `backend/workers/worker.py` (job registration) | C28 → C30 → C36 (after B12) |
| CINT | `backend/inventory/service.py`, `backend/planning/evaluate.py`, `backend/inventory/purchase_plan_service.py`, `backend/inventory/optimizer_service.py`, `backend/api/v1/planning_rules.py` (preview) | C40 → C41 → C42 → C42a → C43 → C44 → C45 (after B63 and B55) |
| CAPI | `backend/api/v1/` new router files only (no shared router file is edited by two tasks) | C19, C22, C28, C29a, C32, C36, C37, C38 |
| UI | `Frontend/src/lib/api.ts`, `translations.ts` (additive) | C19, C24, C31, C33, C35, C36, C37, C38a, C42a, C45 (additive edits; merge in this order to keep generated files simple) |

**Dependencies** (a task is ready when these are merged and its lane is free; `B<n>` = Wave B Task n, `resp<n>` = responsive-wave Task n):

| id | title | size | depends on |
|---|---|---|---|
| C01 | L0 time-phased position and netting (`policy/position.py`) | M | — |
| C02 | L0 alternate-source selection and share split (`policy/sourcing.py`) | M | — |
| C03 | L0 ordering policy: s<S levels, rounding modes, layer/pallet, MOV top-up, order calendar (`policy/reorder_policy.py`) | M | — |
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
| C17 | Wave C scaffolding: migration modules (the one `migrations.py` edit), packages | S | B1, B11, B45 |
| C18 | Params `ordering_policy`, rounding, MOV candidate, fill target; `class` scope; param labels and enum editors | M | B34, B35, B39, B48, C17 |
| C19 | PO line expected date: edit UI, history, ERP sync | M | B2, B21, B62, C17, resp4, resp5, resp13 |
| C20 | Phased position adapter (`backend/planning/phased.py`) | M | C01, B21, B23, B46 |
| C21 | Alternate-source adapter and route | M | C02, B14, B22, B37, B65 |
| C22 | Ordering adapter, supplier ordering settings, E05 `cutoff_time` | M | C03, C17, C18, B4, B14, B35, B42 |
| C23 | Container types store, MILP container extension, same-origin consolidation preview | L | C04, C17, B14 |
| C24 | Ordering and containers UI | M | C22, C23, B39, resp4, resp5, resp6, resp7, resp11, resp18 |
| C25 | Demand-pattern routing in training | M | C05, C17, B53, B58, B60 |
| C26 | Promotion, price and price-list regressors in training | L | C08, C25, B13, B24, B53 |
| C27 | Store series: per-location censoring, MinT reconciliation | L | C07, C17, C26, B15, B17, B41, B53 |
| C28 | Customers: segments, targets, fill rate/OTIF, burst attribution | M | C09, C17, B12, B13, B19, B20a, B23 |
| C29 | Committed demand from customer orders: events, priority, credit, backorders, online reservations, special orders | M | C09, C17, C28, B13, B19, B23, B46 |
| C29a | Allocation by priority tier and credit, pooled interchange availability (DIS-07, DIS-18, DIS-10) | M | C13, C29, B13, B24 |
| C30 | Returns as a supply source | M | C10, C17, B20a, B44, B46 |
| C31 | Customers UI | M | C28, C29, C29a, resp4, resp5, resp6, resp7 |
| C32 | Class service rules and capital curve service | M | C11, C18, B38, B48, B50 |
| C33 | Class service UI | M | C32, B39, resp4, resp5, resp7, resp20 |
| C34 | σ_L per item×supplier×route in the resolver | S | C12, C18, B22 |
| C35 | Supersession in the data path and list UI | M | C13, B24, B40, B59, B60, resp4, resp5, resp12 |
| C36 | UoM, catch weight and MRSL services and item fields UI | M | C14, C16, C17, B12, B13, B17, B22, resp4, resp12 |
| C37 | Size curves and order matrix for matrix items | M | C15, C17, B11, B13, B19, B60, resp5, resp12 |
| C38 | Lots across origins: transfer keeps lot, recall lookup | M | C16, C17, B17, B23, B44 |
| C38a | Lot status and recall UI | S | C38, resp4, resp5, resp12 |
| C39 | Readiness checklist additions for Wave C inputs | S | C19, C22, C28, C36, B4, B29, B30 |
| C40 | C-int 1: phased netting, committed by due date, `late_receipt` | L | C01, C19, C20, C26, C29, B44, B46, B57, **B63** |
| C41 | C-int 2: alternates in the recommendation | M | C02, C21, C34, C40 |
| C42 | C-int 3: s<S ordering policy, calendar, MOV, rounding | L | C03, C18, C22, C41, B39, **B55** |
| C42a | C-int 3b: containers, same-origin consolidation, storage capacity, store pack rounding in the plan | L | C04, C23, C24, C36, C42, B11, B16, resp7, resp11 |
| C43 | C-int 4: store σ, network rollup, "Todas" view | M | C06, C27, B43, C42a, resp12 |
| C44 | C-int 5: purchase units, catch weight, MRSL, launch date, interchange and per-customer availability | M | C13, C14, C16, C29a, C36, C38, C43, B24 |
| C45 | C-int 6: policy-change notice, new-tenant markers, golden F5 | M | C17, C18, C25, C29a, C39, C40–C44, C42a, B2b, resp11, resp12 |
| C46 | Wave C close: full suites, docs, `CLAUDE.md` | M | all |
| C47 | Closing stage 1: verification research | M | C46 |
| C48 | Closing stage 2: UI distribution analysis | M | C46 |
| C49 | Closing stage 3: build what stages 1–2 require | M | C47, C48 |
| C50 | Closing stage 4: browser test to the maximum | L | C49 |

**Critical path:** (B63, B55) → C40 → C41 → C42 → C42a → C43 → C44 → C45 → C46 → C47/C48 → C49 → C50. Lane 0 (16 tasks) and the adapters C17–C39 run alongside Wave B.

**Wave D map (tag → task), unchanged ids:** time-phased position / PO `expected_date` → C20; ordering policy, rounding, containers → C22 (+C42a for the plan); promo and price features → C26; store series σ and rollup → C27 / C43; customers, flows and open orders → C28 / C29; allocation → C29a; σ_L per route → C34; supersession → C35; UoM, catch weight, MRSL → C36; size curves → C37; lots and recall → C38 (+C38a UI); the serial C-int lane → C40–C45 (+C42a).

---

# LANE 0 — pure ForecastingCore maths (can start now)

Every Lane 0 task: **Lane:** L0 · **Existing FC files it may touch: none** · **Cost:** C0 (library only; the wiring task states the runtime cost) · tests run with `ET` on the one new test file, from `$WT/ForecastingCore`, hand-derived numbers written as arithmetic in the test (GC7). GC15 overrides GC5: no golden run. Today for all examples is Monday `2026-12-14`.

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
    net_demand: list[float]       # net_demand[t] for t=1..H: forecast left after consumption; EXCLUDES commitments; index 0 unused (0.0)
    committed: list[float]        # committed[t] = Σ p·q of the commitments deducted on day t (consuming and non-consuming); committed[0] = units due on or before day 0
    shortage_day: int | None      # first t>=1 with balance[t] <= floor and cumulative demand to t > 0
def project_position(on_hand: float, daily_forecast: Sequence[float], receipts: Sequence[Receipt] = (),
                     commitments: Sequence[Commitment] = (), *, bucket_days: int = 7, floor: float = 0.0) -> Projection
def net_requirement(proj: Projection, at_day: int, target_level: float) -> float          # max(0, target_level - proj.balance[at_day])
def demand_to(proj: Projection, day: int) -> float                                         # D_day = committed[0] + Σ_{t=1..day} (net_demand[t] + committed[t]); C40's D_P
def shortfall_before(proj: Projection, day: int) -> float                                  # max(0, -min(proj.balance[1..day]))
def first_day_at_or_below(proj: Projection, level: float) -> int | None                    # searches t >= 0 (0 when the opening balance is already <= level)
def late_receipt_assessment(proj: Projection, lead_time: int, receipts: Sequence[Receipt]) -> dict  # {late_receipt, shortage_day, expedite_qty, late_receipt_day}
```
**Formulas.** `H = len(daily_forecast)` (day `t` demand is `daily_forecast[t-1]`); a NaN anywhere in `daily_forecast` raises `ValueError`. Opening: `balance[0] = on_hand + Σ receipts(day ≤ 0) − Σ p·q commitments(day ≤ 0)`; `committed[0]` is that commitment sum. For `t ≥ 1`: `balance[t] = balance[t-1] + Σ receipts(day = t) − net_demand[t] − committed[t]`. Consuming commitments are **not** subtracted from the forecast bucket separately: per bucket `k` (days `kB+1 … (k+1)B`, `B = bucket_days`; the final bucket may be shorter and then uses the `F_k` of the days that exist) with forecast total `F_k` and consuming total `Cc_k` = **Σ p·q** of the consuming commitments of that bucket (commitments with `day ≤ 0` that consume count in the first bucket), every daily forecast in the bucket is multiplied by `max(0, F_k − Cc_k) / F_k` (0 if `F_k = 0`); the consuming commitments themselves are deducted on their due date (they sit in `committed[day]`). Bucket total demand is therefore `max(F_k, Cc_k) + Σ p·q non-consuming` (CR1). Receipts and commitments with `day > H` are left out of `balance` and `committed`, but receipts with `day > H` still count for `late_receipt`. `shortage_day`: first `t ≥ 1` with `balance[t] ≤ floor` and `demand_to(proj, t) > 0` (a SKU with no demand and no stock is not a shortage). `late_receipt = shortage_day is not None and shortage_day <= lead_time and any(r.day > shortage_day for r in receipts)`; `late_receipt_day` = the smallest `r.day > shortage_day` (else `None`); `expedite_qty = shortfall_before(proj, lead_time)`.

**Failing tests first** (`today` irrelevant: offsets), hand-derived:
- `test_identity_with_todays_formula`: on_hand 100, 10/day for H=14, receipt (5, 50), no commitments, SS 30 → `balance[14] = 100 + 50 − 140 = 10`; `net_requirement(p, 14, 30) == 20 == 140 + 30 − 100 − 50` (today's `D_P + SS − stock − incoming`); `demand_to(p, 14) == 140`.
- `test_spec_late_receipt`: on_hand 30, 5/day, H=30, receipt (20, 100), L=10 → `balance[6] == 0` so `shortage_day == 6`; `late_receipt is True`; `late_receipt_day == 20`; `expedite_qty == 20` (`balance[10] = 30 − 50 = −20`).
- `test_committed_deducted_on_due_day`: on_hand 100, 5/day, commitment 40 due day 3 non-consuming → `balance[2] == 90`, `balance[3] == 100 − 15 − 40 == 45`; `committed[3] == 40`.
- `test_consuming_commitment_takes_forecast_of_its_bucket`: on_hand 100, 5/day over H=14 (so `F = 35` per 7-day bucket); consuming 40 due day 3 → in the first bucket `Cc = 40 ≥ 35` → factor 0: `balance[7] == 100 − 40 == 60`, `balance[14] == 60 − 35 == 25` (the second bucket is untouched); the non-consuming variant gives `balance[14] == 100 − 70 − 40 == −10`.
- `test_partial_consumption`: the same series, consuming 20 → factor `(35−20)/35 = 3/7`, `net_demand[1] == 5·3/7`, `balance[7] == 100 − 15 − 20 == 65`.
- `test_probability_weights_units`: 40 at probability 0.6 deducts 24 and `committed[day] == 24`.
- `test_overdue_commitment_hits_opening`: commitment day −3 qty 10 → `balance[0] == on_hand − 10` and `committed[0] == 10`; `test_receipt_day_zero_counts_in_opening`.
- `test_no_demand_no_stock_is_not_a_shortage`: on_hand 0, forecast zeros → `shortage_day is None`.
- `test_first_day_at_or_below_safety_stock`: on_hand 100, 10/day, H=14, no receipts → `balance[7] == 30`, so `first_day_at_or_below(p, 30) == 7` and `== 10` for level 0 (`shortage_day` 10); with the opening balance already at or below the level (on_hand 20, level 30) it returns **0**, while `shortage_day` searches from `t ≥ 1`.
- Edge tests: `test_horizon_zero` (`H = 0` → `balance == [opening]`, `shortage_day is None`, `net_requirement(p, 0, 30) == max(0, 30 − opening)`); `test_negative_on_hand_shortage_day_one` (on_hand −5, demand 5/day → `shortage_day == 1`); `test_nan_forecast_raises`; `test_bucket_days_one` (every day is its own bucket: consuming 20 on day 3 against 5/day zeroes day 3 only); `test_receipt_beyond_horizon_counts_for_late_receipt_only`; `test_last_bucket_shorter` (H=10, B=7, the last bucket is 3 days and uses its own `F_k`).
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
def effective_unit_cost(opt, qty) -> float                                # (cost·qty + fixed)/qty · (1 + RELIABILITY_PENALTY·(1 − otif)); math.inf when unit_cost is None
def round_to_option(opt, qty) -> tuple[float, float]                      # (qty rounded up to max(moq→pack multiple, pack multiple), moq_excess)
def plan_sources(options, *, cycle_qty, gap_qty, days_to_shortage, z=LT_Z) -> list[SourceLine]
def split_by_share(total, shares: Mapping[str, float], ordered: Mapping[str, float], pack: Mapping[str, float] | None = None) -> tuple[dict[str, float], float]
```
**Rules.** Options without a primary (including an empty list) raise `ValueError`. Primary feasible → one `cycle` line for `cycle_qty + gap_qty`. Primary infeasible and `gap_qty > 0` → a `cycle` line to the primary for `cycle_qty` and a `gap_cover` line to the feasible alternate with the lowest `effective_unit_cost(opt, gap_qty)` (an unknown cost is `math.inf`, so it ranks last and the caller flags `cost_unknown`); none feasible → the option with the smallest `L + z·σ_L`, flagged `cannot_cover_in_time`, `short_by_days = L + zσ − days_to_shortage`; **when that best option is the primary itself, return one line for `cycle_qty + gap_qty`** flagged `cannot_cover_in_time`. `gap_qty = 0` never creates a `gap_cover` line. `split_by_share`: `Σshares <= 0` raises `ValueError`; a pack of `None` or 0 means 1; with `t_i = share_i·(Σordered + total)/Σshares`, `raw_i = max(0, t_i − ordered_i)`; if `Σraw > total` scale proportionally to `total`; floor each to its pack; hand out the remainder in whole packs, one pack at a time, to the option **among those whose pack ≤ remainder and whose remaining deficit `t_i − ordered_i − allocated_i` is positive** with the largest remaining deficit; the loop stops when no eligible option remains and whatever is left is `unallocated`; return `(qty by supplier, unallocated)`. `total = 0` returns all zeros and `unallocated 0`.

**Failing tests first:**
- `test_spec_dis01`: A (L 45, cost 8.00, primary), B (L 7, cost 9.10); stock **50**, 5/day, so the shortage is on day 10 (`balance[10] = 50 − 50 = 0`); `days_to_shortage = 10`, `cycle_qty 300`, `gap_qty = 5·(45 − 10) = 175` (equal to C01 `shortfall_before(proj, 45) = 225 − 50`) → lines `[A 300 cycle, B 175 gap_cover]`. (The first draft's stock-30 story put the shortage on day 6, where B (L 7) cannot arrive in time.)
- `test_alternate_moq_excess`: B moq 200 → B 200, `moq_excess == 25` (200 − 175).
- `test_sigma_makes_alternate_infeasible`: B σ_L 3 → `7 + 1.645·3 = 11.935 > 10` → no feasible alternate → B flagged `cannot_cover_in_time`, `short_by_days ≈ 1.935`.
- `test_cheapest_feasible_alternate_wins`: B cost 9.10 otif 1.0 → 9.10; C (L 7) cost 8.80, otif 0.8, fixed 100: `(8.80·175 + 100)/175 = 1640/175 = 9.3714 × 1.1 = 10.3086` → B wins.
- `test_unknown_cost_ranks_last`: C cost `None` → `effective_unit_cost == math.inf`; B wins.
- `test_primary_feasible_takes_everything`: primary L 5 → one line `cycle_qty + gap_qty`.
- `test_primary_is_best_infeasible_option`: only the primary (L 45) and an alternate L 12 σ 0 (12 > 10): the best `L + zσ` is the alternate → `[A 300 cycle, B 175 gap_cover]` with the B line flagged `cannot_cover_in_time`, `short_by_days == 2.0` (12 − 10); with the alternate at L 50 the best is the primary itself → one line `300 + 175 = 475` flagged `cannot_cover_in_time`, `short_by_days == 35.0` (45 − 10).
- `test_no_primary_raises` and `test_empty_options_raises`.
- `test_gap_zero_no_gap_line`: primary infeasible, `gap_qty 0` → only the `cycle` line.
- `test_split_70_30`: shares {A:70,B:30}, ordered {A:60,B:40}, total 50 → target cumulative `0.7·150 = 105` and `45` → raw `45 / 5` → `{A:45, B:5}`, unallocated 0.
- `test_split_with_packs`: packs A 10, B 5 → floors `{A:40, B:5}`, remainder 5 goes to B (A's pack 10 > 5) → `{A:40, B:10}`.
- `test_split_scales_when_one_is_over_target`: ordered {A:100,B:0}, total 10 → targets `77/33`, raw `0/33`, scaled to total → `{A:0, B:10}`.
- `test_split_edge`: total 0 → zeros; `Σshares = 0` → `ValueError`; pack `None` and `0` behave as 1; no eligible option leaves `unallocated > 0`.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): alternate source choice and supplier share split`.

## Task C03: L0 Ordering policy — s<S levels, rounding, layer/pallet, MOV, order calendar

**Wires later:** C22 (adapter), C42 (status and plan). **Spec:** CORE-25, roadmap C2, CR2, CR16.

**Files:** Create `ForecastingCore/forecasting_core/policy/reorder_policy.py`; Test `ForecastingCore/tests/test_policy_reorder_policy.py`.

**Interfaces:**
```python
ROUNDING_MODES = ("up", "nearest", "tolerance")
ORDER_DAY_SEARCH_DAYS = 14                                                      # bounded order-day search (two weekly cycles); documented, never unbounded
def moq_rounded(moq: float, pack: float | None) -> float                       # ceil(round(moq/pack,6))·pack; pack None/0 means 1; moq 0 -> 0
def reorder_levels(*, mean_daily: float, lead_time_days: float, review_days: float, order_wait_days: float = 0.0,
                   ss_trigger: float, ss_protection: float, moq: float = 1.0, pack: float | None = None) -> tuple[float, float]
    # s = d̄·(L + W) + ss_trigger          (continuous reorder level; W = days until the next allowed order day, 0 if any day)
    # S = max(d̄·(L + R) + ss_protection, s + moq_rounded(moq, pack))   (today's order-up-to level)
def sS_quantity(position: float, s: float, S: float) -> float                  # 0 if position > s; else S − position   (trigger: position <= s)
def base_stock_quantity(position: float, s: float) -> float                    # legacy: max(0, level − position); `ordering_policy = base_stock`
@dataclass(frozen=True)
class RoundedOrder: qty: float; step: float; reason: str                        # reason ∈ moq|pack|layer|pallet|none
def round_order(qty, *, pack=None, moq=1.0, mode="up", tolerance_pct=0.05, layer_qty=None, pallet_qty=None,
                layer_threshold=0.8, pallet_threshold=0.9) -> RoundedOrder
@dataclass(frozen=True)
class MovLine: key: str; qty: float; unit_cost: float; pack: float; days_of_cover: float; avg_daily: float
def meet_min_order_value(lines, min_value, *, max_extra_days=30.0) -> tuple[list[MovLine], bool, float]   # (lines, mov_met, shortfall_value)
def next_order_date(today: date, order_weekdays: int | None, *, is_working: Callable[[date], bool] | None = None,
                    cutoff_passed: bool = False) -> date               # bit i = weekday i, Monday = 0 (B-contract parse_weekdays); raises ValueError
@dataclass(frozen=True)
class OrderTiming: order_date: date; wait_days: int; arrival_day: int; late_by_days: int; urgent_exception: bool
def order_timing(today, order_weekdays, lead_time_days: int, shortage_day: int | None, *, is_working=None, cutoff_passed=False) -> OrderTiming
```
**Why two levels (CR2).** Today's reorder point `d̄·(L+R) + SS` is already the **order-up-to level** of a review-period policy. `S` is that level; `s` is the continuous reorder level below it, so crossing `s` orders `S − s ≈ R·d̄ + ΔSS` and average stock falls instead of rising. The caller computes `ss_trigger` (safety stock over `L + W`) and `ss_protection` (today's safety stock over `L + R`) with B33's `safety_stock`, so Lane 0 imports nothing from Wave B.

**Rounding rules** (all `round(x, 6)` before any ceil/floor — Wave A T2; `qty = 0` returns 0 in every mode; `pack None/0` means 1; `moq 0` is no floor). **Order of evaluation, on the raw quantity:** (1) pallet test on the raw qty, (2) layer test on the raw qty, (3) mode rounding to a pack multiple, (4) MOQ floor. `up`: ceil to a pack multiple. `nearest`: nearest multiple, but at least one pack when `qty > 0`. `tolerance`: round **down** when the shortfall `qty − floor_multiple ≤ tolerance_pct·qty`, else up. Layer: `n = floor(raw/layer)`, `r = raw − n·layer`; `r ≥ layer_threshold·layer` → `(n+1)·layer`; else step 3. Pallet likewise with `pallet_threshold`, tested first (pallet > layer > pack > moq). The layer and pallet tests use the **raw** quantity: the pack-rounded value can sit on the other side of the threshold (raw 205 rounds to 216, whose remainder 96 ≥ 96 would wrongly give 240).

**MOV top-up:** while `Σ qty·unit_cost < min_value`, add one pack to the line with the lowest `days_of_cover`; after each pack recompute that line's `days_of_cover + added/avg_daily`; a line with `avg_daily <= 0` cannot grow; a line whose total extra would exceed `max_extra_days·avg_daily` cannot grow; stop when met or no line can grow (`mov_met False`, `shortfall_value`). `min_value` `None` or 0 is a no-op; pack `None/0` means 1.

**Order calendar.** `next_order_date` searches `today … today + 13` (`ORDER_DAY_SEARCH_DAYS = 14`, two weekly cycles: any non-empty weekday mask with at most one fully closed week resolves); today counts when it is an order day, is working and the cut-off has not passed; `order_weekdays None` means any day (returns the first working day ≥ today); `order_weekdays == 0` or no working order day in the window raises `ValueError` (the caller reports `order_day_unavailable`).

**Failing tests first (hand-derived):**
- `test_reorder_levels_hand_numbers`: d̄ 10, L 7, R 7, W 0, `ss_trigger 40`, `ss_protection 50`, moq 1 → `s = 10·7 + 40 = 110`, `S = 10·14 + 50 = 190` (the review's corrected example).
- `test_sS_trigger_is_inclusive`: position 110 → `190 − 110 = 80` → `round_order(80, pack=24)` → `96` (80/24 = 3.33 → 4 packs); position 111 → 0; position 100 → 90 → 96 (90/24 = 3.75 → 4); `sS_quantity(110.0, …)` is the boundary and orders.
- `test_sS_moq_dominates`: moq 100, pack 24 → `moq_rounded = ceil(100/24)·24 = 120`; `S = max(190, 110 + 120) = 230`; position 110 → 120 → `round_order` gives 120 (5 packs exactly).
- `test_wait_days_raise_s`: W 3, `ss_trigger 45` → `s = 10·(7+3) + 45 = 145`, `S = 190` unchanged.
- `test_base_stock_is_todays_number`: `base_stock_quantity(189, 190) == 1` (the documented legacy "one unit" defect, kept for `ordering_policy = base_stock`), `(100, 190) == 90`.
- `test_average_on_hand_below_base_stock` (deterministic simulation in the test, d̄ 10, L 7, orders placed at the start of a day and arriving at the start of day t+7): under (s 110, S 190) the steady-state cycle is 8 days, Q = 80, start-of-day on-hand `[110,100,90,80,70,60,50,120]` → mean **85.0** (end-of-day mean 75.0); under the daily order-up-to-190 base stock the start-of-day on-hand is a constant **120** (end of day 110). Assert `85.0 < 120.0` and both means; the continuous approximations in the comment are `40 + 80/2 = 80` and `50 + 10·7 = 120`.
- `test_float_noise`: `round_order(48.00000000000001, pack=24).qty == 48`.
- `test_rounding_modes`: qty 100 pack 12: `up` 108, `nearest` 96, `tolerance` 10 % → 96 (shortfall 4 ≤ 10), `tolerance` 3 % → 108 (4 > 3); qty 5 pack 12 `nearest` → 12 (never 0); qty 0 → 0 in every mode; pack `None` → qty 100 stays 100 under `up`.
- `test_layer_rule_80_percent_on_raw_qty`: layer 120, pack 12: qty 205 → `r = 85 < 96` → pack-rounded **216**; qty 220 → `r = 100 ≥ 96` → 240; qty 100 → `n = 0, r = 100 ≥ 96` → 120; qty 50 → 60. A second assertion pins the order: `round_order(205, layer_qty=120, pack=12).qty == 216` (not 240).
- `test_pallet_rule`: pallet 600, threshold 0.9: qty 560 → 600 (`r = 560 ≥ 540`); qty 500 → pack-rounded; with layer 120 and pallet 600 together, qty 560 takes the pallet (600) before the layer test.
- `test_moq_floor`: qty 10, pack 24, moq 100 → 120 (`moq_rounded`); moq 0 → 24.
- `test_mov_topup`: A: qty 400 cost 8 pack 50 cover 5 d, avg 10/day; B: qty 200 cost 5.5 pack 10 cover 20 d, avg 2/day; MOV 5000 → initial `3200 + 1100 = 4300`; lowest cover first: A's first pack makes its cover 10 d (still below B's 20), the second pack makes it 15 d → two packs on A (+100 units = +800) → `5100 ≥ 5000`, `mov_met True`, B untouched; with `max_extra_days = 5` (A cap `5·10 = 50` units, B cap `5·2 = 10` units) → A +1 pack (+400), B +1 pack (+55) → `4755`, `mov_met False`, `shortfall 245`. Edge: `avg_daily 0` line never grows; `min_value None` and `0` return the lines unchanged with `mov_met True`.
- `test_next_order_date`: today Mon 2026-12-14 (a Monday) with mask Mon+Thu (`0b0001001` = 9) and the cut-off not passed → **today** 12-14; Wed 2026-12-16 → Thu 12-17; Fri 12-18 → Mon 12-21; Thu 12-17 with `cutoff_passed=True` → Mon 12-21; `is_working` false on 12-17 → Mon 12-21; mask `None` → today; mask `0` → `ValueError`; no working order day inside 14 days (a function that is false for 14 days) → `ValueError`.
- `test_order_timing_urgent`: Wed 12-16, mask Mon+Thu, L 3, shortage day 3 → order Thu (wait 1), arrival day 4 > 3 → `urgent_exception True`, `late_by_days 1`; with shortage day 5 → not urgent.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): s<S reorder levels, rounding modes, layer/pallet, MOV top-up, order calendar`.

## Task C04: L0 Container, pallet and space maths

**Wires later:** C23 (MILP and store), C42 (plan). **Spec:** DIS-04, CORE-34, CR4.

**Files:** Create `ForecastingCore/forecasting_core/business/container_plan.py`; Test `ForecastingCore/tests/test_container_plan.py`. It does **not** touch `purchase_constraints.py` or `optimizer.py` (C23 does).

**Interfaces:**
```python
@dataclass(frozen=True)
class ContainerType: code: str; volume_m3: float; payload_kg: float; pallet_positions: int; unit_cost: float | None = None
                     usable_pct: float = 1.0      # fraction of internal volume/payload that real stowage reaches; scales the hard cap (CR4)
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
**Rules.** `choose_containers` enumerates counts 0…`max_each` per allowed type, keeps combinations with capacity ≥ load on both axes, picks min total cost when every allowed type has a cost, else min container count, ties by smaller total **volume** then more of the larger type; `None` if nothing fits or `allowed` is empty; a zero load gives an empty plan (`counts == {}`). `top_up`: candidates sorted by `days_of_cover` ascending; depth-first, add one pack at a time up to `max_extra_units` while (a) `fill.pct < target` and (b) the pack keeps both volume and weight ≤ `hard_cap·capacity`; `stopped_by ∈ {'target','capacity','cover_cap','no_candidates'}`. When a candidate's next pack does not fit under `hard_cap·usable_pct·capacity`, `top_up` skips to the next candidate; `stopped_by = 'capacity'` only when no candidate's pack fits. `pallet_positions` is **informational** in C04 (no pallet axis; `pallets_needed` is used by C42a for display) — stated here so nobody expects a pallet constraint. `space_projection`: `closing = max(0, prev + in − out)`, `overflow = max(0, closing − capacity)`.

**Failing tests first (hand-derived):**
- `test_fill_binding_axis`: 30 m³, 27,000 kg, `{20GP:1}` → volume `30/33.2 = 0.9036`, weight `27000/28200 = 0.9574` → binding `weight`, pct 0.9574.
- `test_choose_min_count`: 120 m³, 20,000 kg, allowed 20GP+40HC, no costs → `{40HC: 2}` (152.6 m³; `40HC+20GP = 109.5 < 120`).
- `test_choose_by_cost`: costs 20GP 2,000 / 40HC 3,200 → `2×40HC = 6,400` beats `1×40HC + 2×20GP = 7,200` and `4×20GP = 8,000`.
- `test_weight_forces_two`: 30 m³, 40,000 kg, allowed 20GP+40HC → two containers; tie broken by smaller capacity → `{20GP: 2}`.
- `test_top_up_reaches_target`: load 52 m³ / 18,000 kg in `{40HC:1}`; candidate X 0.05 m³ and 12 kg per unit, pack 24 (1.2 m³, 288 kg per pack), uncapped → needs `0.90·76.3 = 68.67`; 13 packs → 67.6 m³ (0.886), 14 packs → **68.8 m³, fill 0.9017**, 336 units, weight `18000 + 14·288 = 22,032` (0.831), `stopped_by 'target'`.
- `test_top_up_priority_and_cover_cap`: plan `{40HC:1}`, load 50 m³ / 10,000 kg, target 0.90 (68.67 m³). X: 0.05 m³ and 12 kg per unit, pack 24 (1.2 m³, 288 kg per pack), cover 5 d, `max_extra_units 48`; Y: 0.1 m³ and 10 kg per unit, pack 10 (1.0 m³, 100 kg per pack), cover 20 d, uncapped. X gets its 2 packs first (+2.4 m³ → 52.4, fill 0.687, X is at its cover cap); then Y until the target: `52.4 + k ≥ 68.67` → `k = 17` packs (16 give 68.4 < 68.67) → 69.4 m³, **fill 0.9096**, Y 170 units, weight `10,000 + 576 + 1,700 = 12,276` (0.463), `stopped_by 'target'`.
- `test_top_up_never_exceeds_capacity`: load 62 m³ / 20,000 kg, target 1.0, hard cap 1.0, one candidate with a case of 8 m³ and 800 kg → adds 1 pack (70 m³, 20,800 kg), the second would be 78 > 76.3 → `stopped_by 'capacity'`, fill 0.917 (volume binds; weight 0.785).
- `test_usable_pct_lowers_the_hard_cap`: the same with `usable_pct 0.9` → cap `0.9·76.3 = 68.67 m³`, the first pack would reach 70 → nothing added, `stopped_by 'capacity'`, fill `62/76.3 = 0.8126`.
- `test_zero_load_and_empty_allowed`: load 0 → empty plan; `allowed = []` → `None`.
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
**Rules.** `kind = 'insufficient'` when `n_nonzero < MIN_NONZERO` (CV² unreliable), for an empty, all-zero, NaN-only or single-point series; else `kind` is taken **verbatim** from `croston_classification(series)["classification"]` (quadrant `adi < 1.32`, `cv2 < 0.49`). `classify_pattern` must **never** compare the returned `adi`/`cv2` against the cut-offs: `croston_classification` returns them rounded to 4 decimals, so a re-comparison can disagree with its own classification. The returned `adi` ignores leading and trailing zeros (inherited), which is why `trailing_zeros` is a separate field. `trailing_zeros` = length of the final run of zeros; `obsolescence_risk = n_nonzero ≥ 3 and trailing_zeros ≥ 2·adi`. `suggest_model` returns only members of `declared` (never adds): smooth/erratic → `None` (the default model set stands); intermittent → `tsb` if obsolescence risk else `croston` (fallback `tsb`); lumpy → `adida` if declared, else `tsb`, else `croston`; insufficient → `None`. ADIDA/IMAPA are `ENGINE_ONLY_MODELS` and never in a tenant's declared set today, so in the product the roadmap's "TSB/ADIDA" is met by TSB (CR17).

**Failing tests first (hand-derived):**
- `test_intermittent_quadrant`: `[0,0,5,0,0,5,0,0,5,0,0,5]` → nonzero at 2,5,8,11, gaps 3 → ADI 3.0; sizes equal → CV² 0 → `intermittent`.
- `test_lumpy_quadrant`: nonzero at indices 1,4,8,10,13 of a 14-point series with sizes `[1,9,2,12,1]` → ADI `(3+4+2+3)/4 = 3.0`; mean 5, population variance `(16+16+9+49+16)/5 = 21.2` → CV² `21.2/25 = 0.848` → `lumpy`.
- `test_smooth_quadrant`: `[4,5,6,5,4,5,6,5]` → ADI 1.0, CV² `0.5/25 = 0.02` → `smooth`.
- `test_erratic_quadrant`: `[1,20,2,15,1,30,3,25]` → every gap 1 → ADI 1.0; mean `97/8 = 12.125`, `Σx² = 2165`, population variance `2165/8 − 12.125² = 270.625 − 147.015625 = 123.609375`, CV² `123.609375/147.015625 = 0.8408` ≥ 0.49 → `erratic`.
- `test_insufficient`: two sales in 30 days → `insufficient`; empty series, all zeros, NaN-only and a single point → `insufficient` (no exception).
- `test_obsolescence`: the intermittent series followed by 7 zeros (ADI stays near 3.0 → threshold 6 ≤ 7) → `obsolescence_risk True`; with 5 zeros → False.
- `test_suggest_respects_declared`: lumpy + declared `{ets, croston}` → `croston`; declared `{adida, tsb}` → `adida`; declared `{lightgbm}` → `None`; intermittent + obsolescence + `{tsb, croston}` → `tsb`.
- `test_tsb_params`: obsolescence → `(0.1, 0.2)`, otherwise `(0.1, 0.1)` and equal to `(TSB_ALPHA, TSB_BETA)`.
- `test_cutoffs_match_distribution_module`: 26 non-zero points with gaps `[2]*8 + [1]*17` (ADI `33/25 = 1.32`) and sizes alternating 0.3/1.7 (mean 1.0, population variance 0.49, CV² 0.49) → `croston_classification` returns `adi 1.32, cv2 0.49` and `intermittent`; `classify_pattern(...).kind == 'intermittent'` (re-comparing the rounded values would have given `lumpy`).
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
`store_sigma`: `share ≥ 1` → `pooled_sigma` (`method 'pooled'`; a share above 1 is clamped to 1); `share ≤ 0` → 0; base `pooled·√share`; with `own_sigma` and `n_obs ≥ 8`, `w = n/(n+26)`, `value = w·own + (1−w)·base` (`'blended'`); `pooled_sigma None` with an `own_sigma` given returns the own value (`method 'own'`). Rows for `rollup_locations`: `{location, signal, current_stock, position_qty, avg_daily_eff}` (an `avg_daily_eff` of `None` is treated as 0); `stockout_locations` = rows with `current_stock ≤ 0 and avg_daily_eff > 0`; `below_reorder_locations` = rows with signal `PEDIR_YA`/`PEDIR_PRONTO`; `hidden_by_aggregate = aggregate_signal in {OK, SOBRESTOCK} and worst_signal in {PEDIR_YA, PEDIR_PRONTO, SIN_DATOS}`.

**Failing tests first (hand-derived):**
- `test_sqrt_scaling_not_linear`: pooled 100, share 0.1 → `31.6228` (linear would be 10; ratio `3.1623` = the "≈3× too low" finding).
- `test_blend_with_own`: own 40, `n_obs 26` → `w = 0.5` → `0.5·40 + 0.5·31.6228 = 35.8114`; `n_obs 4` → own ignored → 31.6228.
- `test_single_location_unchanged`: share 1.0 → exactly the pooled σ; share 1.5 → the pooled σ (clamped); share 0 → 0; `pooled None`, `own 12` → `12` with `method 'own'`.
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
**Shrinkage.** `residuals` has shape `(T, n)` with columns in `SumMatrix.nodes` order (C27 aligns to it). With `T` residual rows and standardised `z_tk = (e_tk − ē_k)/s_k` (`s_k` with ddof 1): `r_ij = Σ_t z_ti z_tj/(T−1)`, `w_tij = z_ti z_tj`, `Var̂(r_ij) = T/(T−1)³ · Σ_t (w_tij − w̄_ij)²`, `λ = Σ_{i≠j} Var̂(r_ij) / Σ_{i≠j} r_ij²` clipped to `[0,1]`, and `λ = 1` when the denominator is 0. `W = D^½[(1−λ)R + λI]D^½`, `D = diag(s²)`. **Degenerate columns:** a column with `s_k = 0` (constant residuals), or any input with `T < 3`, is excluded from `R`, gets `W_kk = max(s_k², 1e-9)` and zero covariance (stated in the docstring) so `λ` stays finite. `W` is positive definite for any `λ > 0` when `T > n`; at `λ = 0` with collinear residuals it is singular, so `mint_reconcile` uses `numpy.linalg.solve` and falls back to `pinv` on `LinAlgError` or a singular `SᵀW⁻¹S`. A NaN in `base` raises `ValueError`; a tree with a single leaf returns `base` unchanged.

**Failing tests first (hand-derived):**
- `test_summing_matrix`: `{"CEDIS":None,"S1":"CEDIS","S2":"CEDIS"}` → nodes `[CEDIS,S1,S2]`, leaves `[S1,S2]`, `S = [[1,1],[1,0],[0,1]]`.
- `test_ols_reconcile`: base `[100, 40, 50]` (stores sum 90), `W=None` → `SᵀS = [[2,1],[1,2]]`, `Sᵀy = [140,150]`, leaves `(1/3)[2·140−150, −140+300] = [43.3333, 53.3333]`, CEDIS `96.6667`.
- `test_wls_reconcile`: `W = diag(4,1,1)` → `SᵀW⁻¹S = [[1.25,.25],[.25,1.25]]`, `SᵀW⁻¹y = [65,75]`, det 1.5 → leaves `[41.6667, 51.6667]`, CEDIS `93.3333`; the result is coherent (`CEDIS == S1+S2`).
- `test_horizon_matrix_equals_columns`: base `(3, 2)` with columns `[100,40,50]` and `[200,90,100]` equals column-by-column reconciliation.
- `test_nonneg`: base `[20, 30, 0]` → OLS leaves `(1/3)[2·50−20, −50+40] = [26.667, −3.333]` → clip → leaves `[26.667, 0]`, CEDIS `26.667`.
- `test_lambda_zero_when_perfectly_correlated`: two identical residual columns `[1,−1,1,−1]` → `z² = 0.75` constant → `Var̂ = 0` → `λ == 0`.
- `test_lambda_one_when_uncorrelated`: columns `[1,−1,1,−1]` and `[1,1,−1,−1]` → `r_12 = 0`, denominator 0 → `λ == 1` and `W` diagonal.
- `test_shrunk_covariance_is_spd_with_variances`: for seeded random residuals with `T = 30 > n = 4`, `W` is symmetric positive definite and `diag(W) == residual variances (ddof 1)`; for the uncorrelated pair `[1,−1,1,−1]`, `[1,1,−1,−1]`: `s² = 4/3` each (`Σ(e−ē)² = 4`, divided by `T−1 = 3`), `λ = 1`, `W = diag(4/3, 4/3) = diag(1.3333, 1.3333)`.
- `test_perfectly_correlated_gives_singular_w_and_pinv_fallback`: two identical columns → `λ = 0`, `W = s²·[[1,1],[1,1]]` singular; `mint_reconcile` does not raise and equals the `numpy.linalg.pinv` computation.
- `test_constant_column_gives_finite_lambda`: one column all 0.5 and two varying ones → `λ` finite in `[0,1]`, `W_kk = 1e-9` for the constant one, zero off-diagonals.
- `test_nan_base_raises_and_single_leaf_unchanged`.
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
Rules: inputs must be sorted, daily and unique, else `ValueError` (`price_window` counts positions). `promo_flag` 1 inside any window (inclusive); `promo_depth` = max depth of active windows; `days_to_promo` = `min(days until the next window start, cap_days)` (0 inside a window, `cap_days` when none); `post_promo_flag` 1 for the `dip_days` days after a window end and 0 inside a window. **`price_ratio[t]`**: (1) when the price is known and at least `price_min_obs` previous **non-promo** prices exist: `price[t] / median(previous non-promo prices in the last price_window days)` — promo-day prices never enter the reference, so a promo does not fake a price rise right after it; (2) else, when `t` lies inside a window with `depth > 0` (price unknown, or no usable reference): `1 − depth`, so that **training and serving mean the same thing** inside planned promo windows (otherwise a model that learned the uplift partly from `price_ratio` under-forecasts every planned promo and puts CR10's 15 % acceptance at risk); (3) else 1.0. `prices` may carry **known future prices** (E24 price lists, CORE-23) through the same argument; C26 fills it. All five features are computable for future dates from planned promotions and price lists.

**Failing tests first (hand-derived):** dates 2026-12-10…12-16, one window 12-12…12-13 depth 0.20, prices `[10,10,8,8,10,10,10]`:
- `promo_flag == [0,0,1,1,0,0,0]`; `promo_depth == [0,0,.2,.2,0,0,0]`; `days_to_promo == [2,1,0,0,28,28,28]`; `post_promo_flag == [0,0,0,0,1,1,1]`; `price_ratio == [1, 1, 0.8, 0.8, 1.0, 1.0, 1.0]` (idx 0–1 have fewer than 2 previous prices → 1.0; idx 2: previous non-promo prices `[10,10]` → median 10 → 0.8; idx 3: the previous non-promo prices are still `[10,10]` (idx 2 is a promo day) → 0.8; idx 4: `[10,10]` → 10/10 = 1.0; idx 5: `[10,10,10]` → 1.0; idx 6: `[10,10,10,10]` → 1.0).
- `test_overlapping_windows`: dates 12-10…12-15, windows 12-11…12-13 (depth 0.1) and 12-12…12-14 (depth 0.3) → `promo_flag [0,1,1,1,1,0]`, `promo_depth [0,.1,.3,.3,.3,0]`, `days_to_promo [1,0,0,0,0,28]`, `post_promo_flag [0,0,0,0,0,1]` (12-15 is the day after the last end; 12-13 is inside the second window so it is not a post-promo day).
- `test_two_windows_days_to_promo_uses_next`: dates 12-10…12-16, one-day windows on 12-11 and 12-14 → `days_to_promo [1,0,2,1,0,28,28]`.
- `test_future_date_in_window_without_price_uses_depth`: dates 12-10…12-13, prices `[10,10,None,None]`, window 12-12…12-13 depth 0.2 → `price_ratio [1,1,0.8,0.8]`.
- `test_unsorted_or_duplicate_dates_raise` and `test_days_to_promo_is_capped`.
- `test_known_future_price_list_price`: a future price 8 (valid from 12-12) against previous non-promo prices `[10,10]` → `price_ratio 0.8` without any promo window.
- `test_no_prices_gives_ones`, `test_none_price_gives_one`.
- `test_future_dates_from_planned_promos_only`: dates beyond the last price get `price_ratio 1.0` outside windows and `1 − depth` inside one.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(features): known-future promotion and price regressors`.

## Task C09: L0 Customer service metrics, credit factor, burst attribution

**Wires later:** C28, C29. **Spec:** DIS-05, DIS-18, CR9, CR14.

**Files:** Create `ForecastingCore/forecasting_core/policy/customer_service.py`; Test `ForecastingCore/tests/test_policy_customer_service.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class OrderLine: order_ref: str; line_ref: str; customer: str; item: str; ordered_qty: float; shipped_qty: float
                 due_date: date; promised_date: date | None = None; ship_date: date | None = None
def line_fill_rate(lines, today: date, *, tol: float = 0.0) -> float | None       # evaluable lines with shipped >= ordered·(1−tol) / evaluable lines; None if none
def unit_fill_rate(lines, today: date) -> float | None                            # Σ min(shipped, ordered) / Σ ordered over evaluable lines
def otif(lines, today: date, *, in_full_tol: float = 0.0, grace_days: int = 0) -> float | None
def backorder_aging(lines, today: date) -> dict[str, float]          # open qty by days past due: '0-7','8-14','15-30','31+'
def credit_factor(credit_status: str | None, over_limit: bool, *, hold: float = 0.0, over: float = 0.5) -> float
def attribute_excess(excess_by_customer: Mapping[str, float]) -> list[tuple[str, float]]   # (customer, share) sorted by share desc
```
**Evaluable-line rule (one rule for all three functions):** a line is evaluable when it has shipped (`ship_date` set) **or** `(promised_date or due_date) + grace_days < today`; lines not yet due are excluded from numerator and denominator; a line with `ordered_qty = 0` is excluded from the line-based rates and contributes 0 to the unit rate; shipped above ordered is capped at ordered in the unit rate. `otif`: an evaluable line counts when `shipped ≥ ordered·(1−tol)` **and** `ship_date ≤ (promised_date or due_date) + grace_days`; an unshipped evaluable line (past due) is a failure. `backorder_aging`: open qty `max(0, ordered − shipped)` of lines with `due_date < today`, bucketed by `(today − due_date).days`. `credit_factor`: `credit_status == 'hold'` → `hold`; else over limit (`credit_status == 'over_limit'` or the flag) → `over`; else 1.0 (hold wins). `attribute_excess` clips negative excess to 0 before computing shares.

**Failing tests first (hand-derived):** `today = 2026-12-14`; L1 100/100 shipped on time; L2 ordered 50 shipped 40 on time (due 12-01); L3 ordered 30 shipped 30 two days late; L4 ordered 20 shipped 0 (due 11-01):
- `line_fill_rate(lines, today) == 2/4 == 0.5`; with `tol=0.2` L2 counts (`40 ≥ 40`) → `3/4`.
- `unit_fill_rate(lines, today) == (100+40+30+0)/(100+50+30+20) == 0.85`.
- `otif(lines, today) == 1/4 == 0.25`; with `grace_days=2` L3 counts → `0.5`.
- `backorder_aging`: L2 open 10 is 13 days late → `'8-14': 10`; L4 open 20 is 43 days late → `'31+': 20`; others 0.
- `credit_factor('hold', True) == 0.0`; `(None, True) == 0.5`; `('ok', False) == 1.0`; custom `hold=0.25`.
- `attribute_excess({'A':60,'B':30,'C':10}) == [('A',0.6),('B',0.3),('C',0.1)]`; all-zero input → `[]`.
- `test_no_lines_returns_none`; `test_not_yet_due_lines_excluded` (a line due 12-20 and unshipped is not in any denominator on `today = 12-14`, and is once `today = 12-21`); `test_zero_ordered_line_excluded`; `test_shipped_above_ordered_is_capped` (ordered 10, shipped 14 → unit fill contribution 10); `test_negative_excess_clipped` (`{'A':-5,'B':10}` → `[('B', 1.0)]`).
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
Model: a sale on day `τ` produces returns on `τ + return_lag_days`, resaleable stock on `τ + return_lag_days + inspection_days`: `inflow[t] = rate · resaleable_share · sales(t − lag − inspection)`, where `sales(τ)` for `τ ≥ 1` is `forecast_sales[τ−1]`, for `τ ≤ 0` is `history[len(history) − 1 + τ]` when that index exists, else 0. **Output indexing:** `resaleable_inflow` returns a `list` of length `H + 1` (`H = len(forecast_sales)`) with `inflow[0] = 0.0` and `inflow[t]` for day `t` — the same indexing as C01's `Projection`. `rate None` (no sales) or `rate <= 0` gives all zeros; `return_rate` returns `None` when `Σsold = 0`.

**Failing tests first (hand-derived):**
- `test_return_rate`: sold 1,000 / returned 200 → 0.2; `window` restricts to the last periods.
- `test_demand_under_policy`: `net` → 800, `gross` → 1,000 (CORE-10 acceptance).
- `test_inflow_without_history`: 100/day forecast over 30 days, rate 0.2, share 0.7, lag 14, inspection 7 → days 1–21 are 0; days 22–30 are `100·0.2·0.7 = 14`.
- `test_inflow_with_history`: history 25 days of 50/day → `inflow[1]` uses day −20 = 50 → `50·0.2·0.7 = 7.0`; `inflow[22]` uses forecast day 1.
- `test_zero_rate_zero_inflow`; `test_share_bounds` (share outside [0,1] → `ValueError`); `test_inflow_indexing` (`len(inflow) == 31` for a 30-day forecast, `inflow[0] == 0.0`); `test_rate_none_gives_zeros` (`return_rate([0,0],[0,0]) is None` and `resaleable_inflow(..., rate=None, ...)` is all zeros).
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
class SafetyCapital: units: float; capital: float; missing_cost: list[str]                # skus whose unit_cost is None: add units, no capital
@dataclass(frozen=True)
class CurvePoint: service_level: float; safety_units: float; capital: float; marginal_capital_per_pp: float | None; lower_bound: bool
def default_z(service_level: float) -> float                                              # statistics.NormalDist().inv_cdf
def safety_capital(skus, service_of: Callable[[SkuLoad], float], z_fn=default_z) -> SafetyCapital
def capital_service_curve(skus, levels=LEVELS, z_fn=default_z) -> list[CurvePoint]       # one class's SKUs at a uniform level
@dataclass(frozen=True)
class MatrixDelta: skus_changed: int; capital_before: float; capital_after: float; delta: float; by_cell: dict[tuple[str, str], dict]; missing_cost: list[str]; lower_bound: bool
def matrix_delta(skus, old: Matrix, new: Matrix, z_fn=default_z, fallback: float = 0.95) -> MatrixDelta
def validate_matrix(matrix: Matrix) -> list[str]                                         # codes: level_out_of_range (50–99.9 %), not_monotone_in_abc (warn)
```
`z_fn` is injected so the wiring passes B33's `service_level.z_for`, keeping the curve consistent with the semáforo. SS = `z(level)·sigma_p` (cycle formulation), capital = `SS·unit_cost`. A SKU whose cell is missing from a matrix uses `fallback`.

**Failing tests first (hand-derived, stub `z_fn = {0.90:1.2816, 0.95:1.645, 0.98:2.054}`):** two A·X SKUs: σ 40 cost 10 and σ 60 cost 5:
- at 0.95: `SS = 65.8, 98.7`; capital `658 + 493.5 = 1151.5`; at 0.98: `82.16, 123.24` → `821.6 + 616.2 = 1437.8`; at 0.90: `51.264·10 + 76.896·5 = 512.64 + 384.48 = 897.12`.
- `test_curve_marginals`: points 0.90/0.95/0.98 → marginal per pp `None`, `(1151.5 − 897.12)/5 = 50.876`, `(1437.8 − 1151.5)/3 = 95.433`.
- `test_matrix_delta`: old `A·X 0.95`, new `A·X 0.98` → `skus_changed 2`, `delta == 286.3`, `by_cell[("A","X")]` carries before/after.
- `test_unchanged_cell_not_counted`; `test_missing_cost_reported` (a SKU with `unit_cost None` adds units but no capital, is listed in `missing_cost`, and the curve point and the delta carry `lower_bound True`); `test_empty_skus` (all zeros, `missing_cost == []`, `lower_bound False`).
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
@dataclass(frozen=True)
class LevelStats: level: str; n: int; sd: float                                # sd = SAMPLE std (ddof 1), as B22 returns it
def shrunk_sigma(own: Sequence[float] | LevelStats, parent_sigma: float | None, *, k: float = SHRINK_K, min_obs: int = MIN_OBS,
                 level: str = "item_supplier") -> SigmaEstimate | None
def shrunk_mean(own_obs, parent_mean, *, k=SHRINK_K, min_obs=MIN_OBS) -> float | None
def resolve_sigma(levels: Sequence[LevelStats | tuple[str, Sequence[float]]], supplier_sigma: float | None, lead_time: float, *, default_cv: float = 0.2) -> SigmaEstimate
```
B22's `item_supplier_lead_time_stats` returns `(mean, std, n)` per (supplier, item), **not** observations, so the estimator accepts either raw observations or a `LevelStats`. `n < min_obs` → `None` (the caller falls back one level). Otherwise `var = (n·s² + k·σ_p²)/(n + k)` with `s²` the sample variance (ddof 1; for `LevelStats`, `s² = sd²` — C34 asserts B22's std uses ddof 1); `weight_own = n/(n+k)`. `resolve_sigma` walks `levels` (most specific first, e.g. `[item_supplier, route]`); **the parent of level i is the resolved σ of levels i+1… → `supplier_sigma` → `default_cv·lead_time`**, each level shrunk toward its parent; with none usable it returns `supplier_sigma` (`source 'supplier'`) else `default_cv·lead_time` (`source 'default'`, Wave A).

**Failing tests first (hand-derived):**
- `test_five_obs_shrunk`: `[10,12,14,10,14]` → mean 12, squared deviations `4+0+4+4+4 = 16`, `s² = 4`; parent σ 3 → `(5·4 + 5·9)/10 = 6.5` → `2.5495`, `weight_own 0.5`.
- `test_ten_obs`: the same values twice → `s² = 32/9 = 3.5556`; `(10·3.5556 + 5·9)/15 = 5.3704` → `2.3174`.
- `test_below_min_obs_returns_none`: 4 observations → `None`.
- `test_no_parent_uses_own`: parent `None`, 5 obs → `2.0`.
- `test_level_stats_entry_point`: `LevelStats("item_supplier", 5, 2.0)` with parent σ 3 → `s² = 4` → `(5·4 + 5·9)/10 = 6.5` → `2.5495` (identical to the observation-based case).
- `test_resolve_falls_back`: 3 item-supplier obs and 6 route obs → route level used (its parent is the supplier σ); no usable level and `supplier_sigma 3` → 3 (`'supplier'`); nothing at all, L 15 → `3.0` `'default'`.
- `test_shrunk_mean`: obs mean 12 (n 5), parent 15, k 5 → 13.5.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): lead-time sigma per item-supplier and route with shrinkage`.

## Task C13: L0 Supersession chains and history stitching

**Wires later:** C35 (stitching), C29a and C44 (interchange availability). **Spec:** CORE-18, E21, DIS-10, CR12. Every edge in the tests carries an explicit `effective` date.

**Files:** Create `ForecastingCore/forecasting_core/data/supersession.py`; Test `ForecastingCore/tests/test_data_supersession.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class Edge: old: str; new: str; effective: date; factor: float = 1.0; mode: str = "copy"   # mode ∈ copy|move; effective_date is a KEY of E21, so it is required
            location: str | None = None; kind: str = "replace"                                 # location = E21 location_code (None = all); kind ∈ replace|interchange
@dataclass(frozen=True)
class Resolution: terminal: dict[str, str]; cumulative_factor: dict[str, float]; order: list[Edge]
                  cycles: list[list[str]]; ambiguous: list[str]
def resolve_chains(edges: Sequence[Edge]) -> Resolution
def stitch_history(series: Mapping[str, Mapping[date, float]], edges: Sequence[Edge]) -> tuple[dict[str, dict[date, float]], list[dict]]
def interchange_groups(pairs: Sequence[tuple[str, str]]) -> list[frozenset[str]]
def pooled_availability(group: Iterable[str], stock: Mapping[str, float]) -> float
```
`resolve_chains`: edges of `kind == 'interchange'` never enter it (they feed only `interchange_groups`); `factor <= 0` raises `ValueError`; a self-loop `A→A` is a cycle. Edges are processed in topological order (old before new); a cycle puts its members in `cycles` and excludes those edges; an `old` with two different `new` **at the same location scope** (two `None`, or the same location) → `ambiguous` and excluded, while `A→B` at location X and `A→C` at location Y are not ambiguous. C35 calls `stitch_history` once per location with the edges whose `location in (None, loc)`. `stitch_history`: for each edge in order, every `(d, q)` of `series[old]` with `d < effective` adds `q·factor` to `series[new][d]` (sums with the new item's own value on that date); `move` removes those dates from `series[old]`, `copy` keeps them; dates `≥ effective` stay with `old`. The note list records `{old, new, units_moved, dates}`. Inputs are not mutated.

**Failing tests first (hand-derived):** `A→B` factor 2, effective 2026-03-01, A history `{02-27:10, 02-28:12, 03-02:3}`, B history `{03-01:5, 03-02:7}`:
- copy → B `{02-27:20, 02-28:24, 03-01:5, 03-02:7}`, A unchanged.
- move → same B; A `{03-02:3}`.
- `test_overlap_sums`: B also has 02-28:4 → B 02-28 `24 + 4 = 28`.
- `test_chain_two_hops`: `A→B` factor 2 (eff 03-01), `B→C` factor 3 (eff 06-01): A's 02-27 10 → B 20 → C 60; `cumulative_factor[A] == 6`, `terminal[A] == 'C'`.
- `test_cycle_blocked`: `A→B`, `B→A` → `cycles == [['A','B']]` (members sorted), series untouched.
- `test_ambiguous_successors`: `A→B` and `A→C` (both location `None`) → `ambiguous == ['A']`, no stitching; `A→B` at location X and `A→C` at location Y → not ambiguous.
- `test_interchange_edges_never_stitch`: an `interchange` edge `A↔B` leaves `series` untouched and appears only in `interchange_groups`.
- `test_invalid_edges`: `factor 0` and `factor -1` raise `ValueError`; `A→A` is reported in `cycles`.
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
def to_purchase_units(stock_qty: float, factor: float) -> tuple[int, float]   # (purchase units, stock units actually bought); ceil(round(q/f, 6)); factor <= 0 raises ValueError
```
`learned_average_weight`: `weights` are **per-piece averages** (C36 divides `reception_history.weight` by `received_qty` before calling); take the last `last_n` observations, drop values outside `[min_w, max_w]` (counted in `discarded`: scale errors), average the rest; fewer than `min_obs` usable → `nominal` with `source 'nominal'`. `pieces_for_kg` and `kg_for_pieces` raise `ValueError` when `avg_weight <= 0`.

**Failing tests first (hand-derived):**
- `test_spec_jamon`: nominal 4.5, min 4.0, max 5.0; 25 receipts of which the last 20 are ten × 4.5 and ten × 4.74 → `(45 + 47.4)/20 = 4.62`, `source 'learned'`, `n 20`.
- `test_pieces`: 100 kg at 4.62 → `100/4.62 = 21.645` → 22 pieces; with `pack 6` → 24.
- `test_kg_for_pieces`: 22 × 4.62 = 101.64.
- `test_outliers_discarded`: a 45.0 (a typo for 4.5) is dropped, `discarded == 1`.
- `test_few_obs_use_nominal`: 3 receipts → 4.5 nominal; `test_non_positive_avg_weight_raises` (`pieces_for_kg(100, 0)` and `kg_for_pieces(3, -1)` raise `ValueError`).
- `test_purchase_units`: need 84 stock units, caja = 12 → `(7, 84)`; need 85 → `(8, 96)`; `83.9999999` → 7 (6-decimal guard); 1,500 g consumed from kg stock is B13's `convert`, not here.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): catch-weight average, pieces for kg and purchase-unit translation`.

## Task C15: L0 Size-curve learning and split

**Wires later:** C37. **Spec:** CORE-17.

**Files:** Create `ForecastingCore/forecasting_core/policy/size_curve.py`; Test `ForecastingCore/tests/test_policy_size_curve.py`.

**Interfaces:**
```python
PRIOR_K = 50.0
def learn_curve(units_by_size: Mapping[str, float], prior: Mapping[str, float] | None = None, *, sizes: Sequence[str] | None = None, k: float = PRIOR_K) -> dict[str, float]
def split_by_curve(total_units: float, curve: Mapping[str, float], *, order: Sequence[str] | None = None) -> dict[str, int]   # largest remainder
def category_curve(curves: Iterable[Mapping[str, float]], weights: Iterable[float] | None = None) -> dict[str, float]
```
`learn_curve`: the size keys are the **union** of `units_by_size`, `prior` and `sizes`; `share_s = (units_s + k·prior_s)/(Σunits + k)`, `prior` defaults to uniform over that union; shares sum to 1; everything empty gives `{}`; a negative unit count raises `ValueError`. `split_by_curve`: `total <= 0` gives all zeros; otherwise floors `total·share`, hands the remaining units to the largest fractional parts, ties by `order` (default sorted keys); the result sums to `round(total)`.

**Failing tests first (hand-derived):**
- `test_learn_with_prior`: units `{S:10,M:30,L:10}`, prior `{S:.25,M:.5,L:.25}`, k 50 → `S = (10+12.5)/100 = 0.225`, `M = (30+25)/100 = 0.55`, `L = 0.225`.
- `test_split_largest_remainder`: 37 units on that curve → raw `8.325, 20.35, 8.325` → floors `8,20,8 = 36` → M has the largest fraction (.35) → `{S:8, M:21, L:8}`.
- `test_tie_goes_to_order`: 1 unit on three equal shares `1/3` → raw `0.3333` each, floors 0, one unit left, equal fractions → with `order=['M','S','L']` the result is `{M:1, S:0, L:0}`; the default (sorted keys) gives `{L:1, M:0, S:0}`.
- `test_no_history_returns_prior`: empty units → the prior; empty prior and no units but `sizes=['S','M','L']` → uniform `1/3` each; everything empty → `{}`; a negative count → `ValueError`; `split_by_curve(0, curve)` → all zeros.
- `test_category_curve_weighted`: curves `{S:.2,M:.6,L:.2}` (weight 3) and `{S:.4,M:.4,L:.2}` (weight 1) → `S = (3·.2 + .4)/4 = 0.25`, `M = (1.8 + .4)/4 = 0.55`, `L = (.6 + .2)/4 = 0.20`, sums to 1.
- `test_split_sums_to_total` (property over random curves).
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): size curve learning and largest-remainder split`.

## Task C16: L0 Minimum remaining shelf life

**Wires later:** C36, C38, C44. **Spec:** CORE-15, DIS-13 data.

**Files:** Create `ForecastingCore/forecasting_core/policy/mrsl.py`; Test `ForecastingCore/tests/test_policy_mrsl.py`. It does not touch `policy/shelf_life.py`.

**Interfaces:**
```python
@dataclass(frozen=True)
class Lot: qty: float; expiry: date | None; status: str = "released"
def mrsl_days_for(days: float | None, pct: float | None, shelf_life_days: float | None) -> int | None   # stricter of days and ceil(round(pct·shelf_life, 6)) — the round() guards 0.07·100 = 7.000000000000001
def sellable_units(lots: Sequence[Lot], today: date, mrsl_days: int | None) -> float                    # released lots with (expiry − today) >= mrsl; no expiry → sellable; expiry < today → never sellable
def allocatable_by_customer(lots, today, customers: Mapping[str, int | None]) -> dict[str, float]
def purchase_cap_mrsl(arrival_remaining_days: float, mrsl_days: float, daily_demand: float) -> float    # daily_demand · max(0, remaining − mrsl)
def receipt_acceptable(remaining_days: float, receipt_mrsl_days: float | None) -> bool
```
Only `status == 'released'` lots count (quarantine/blocked/recalled never sellable), and a lot whose expiry is before `today` is never sellable even when the MRSL is `None`.

**Failing tests first (hand-derived):** today 2026-12-14:
- `test_mrsl_days_for`: pct 0.6, shelf 75 → 45; days 30 and pct 0.6/shelf 75 → 45 (stricter); days only → 30; all `None` → `None`; **`mrsl_days_for(None, 0.07, 100) == 7`** (`0.07·100 = 7.000000000000001` must not give 8).
- `test_allocatable_by_customer`: lots `(100, 30 days left)`, `(50, 60 days left)`; SUPER-A 45, TIENDA-B 15 → `{SUPER-A: 50, TIENDA-B: 150}` (CORE-15 acceptance).
- `test_no_expiry_lot_sellable_for_all`; `test_blocked_lot_never_sellable`; `test_expired_lot_never_sellable` (expiry 12-13, today 12-14, `mrsl None` → 0); `mrsl None` → all released, unexpired units.
- `test_purchase_cap`: shelf 75, arrives with 70 days left, MRSL 45, 10/day → `10·25 = 250`; remaining below MRSL → 0.
- `test_receipt_acceptable`: remaining 100, receipt MRSL 120 → False; 130 → True; `None` → True.
- [ ] **1–4** as C01. **Golden:** none. **5. Commit** `feat(policy): minimum remaining shelf life availability and purchase cap`.

---

# WAVE C PROPER (after Wave B prerequisites)

Task format from here on is Wave B's: **Lane · Effort · Cost · Goal**, **Files**, **Interfaces/Behaviour**, **Golden**, then the checkbox steps (1 failing tests, 2 run → FAIL, 3 implement, 4 run focused tests + the guards named, 5 commit). `BT`, `ET`, `GOLD`, `TSC`, `RESP`, `I18N` are defined in Global Constraints 1 and 5 and UI rules in GC19; "+ GOLD" means `BT tests/golden -q` must stay green.

## Task C17: Wave C scaffolding

**Lane:** MIG · **Effort:** S · **Cost:** C0 · **Goal:** every Wave C migration module exists and is registered once, so no later task edits `backend/db/migrations.py` (CR18), and every module has exactly one owner task. C17 has no Wave B precondition beyond B1, B11 and B45 and can merge now.

**Files:** Modify `backend/db/migrations.py` (**the single Wave C edit**; before editing, run `git log feat/supply-chain-qw..sc/b* -- backend/db/migrations.py` and stop if it prints anything): register the modules below after the last Wave B module, in the order listed; the `STATUS_INPUT_TABLES` concatenation includes each. Create each module with a docstring, `OWNER = "<task>"`, `MIGRATIONS: list[tuple[str, str]] = []` and `STATUS_INPUT_TABLES: tuple[str, ...] = ()`. Test `backend/tests/test_wave_c_scaffolding.py`.

| Module (created empty by C17) | Owner (the only task that writes into it) | Will hold |
|---|---|---|
| `backend/planning/ordering_migrations.py` | C18 | `planning_rules` scope CHECK widened with `class` |
| `backend/planning/po_dates_migrations.py` | C19 | `po_line_date_history` |
| `backend/planning/supplier_ordering_migrations.py` | C22 | `suppliers.order_cutoff_time`, `order_weekdays_set_by`, `order_cutoff_time_set_by`, `min_order_value_set_by` |
| `backend/planning/containers_migrations.py` | C23 | `container_types` |
| `backend/forecast_store/patterns_migrations.py` | C25 | `series_pattern` |
| `backend/forecast_store/reconcile_migrations.py` | C27 | `forecast_reconciliation` |
| `backend/customers/__init__.py`, `backend/customers/migrations.py` | C28 | `customer_segments`, `customer_service_metrics` |
| `backend/customers/commitments_migrations.py` | C29 | `STATUS_INPUT_TABLES = ("customers",)` (B11 created the table but left it unwatched; customer credit status now changes committed demand) |
| `backend/planning/returns_migrations.py` | C30 | `return_rates` (watched) |
| `backend/inventory/catch_weight_migrations.py` | C36 | `catch_weight_stats` (watched) |
| `backend/inventory/size_curves_migrations.py` | C37 | `size_curves`, `order_matrix_overrides` |
| `backend/inventory/lots_origin_migrations.py` | C38 | lot status column, only if B17's lots table lacks one |
| `backend/planning/notices_migrations.py` | C45 | `tenant_notices` |

Tasks with no DDL: C26, C29a, C32, C34, C35, C39, C40–C44, C42a (`locations.capacity_by_class` and the other columns they read were created by B11). The `customers` watch moves out of C17 into C29's module because nothing reads `customers` in the status path before C40 (a watch before that causes needless recomputes on every customer sync).

- [ ] **1. Failing tests:** `test_wave_c_modules_registered_after_wave_b_in_order`, `test_run_all_twice_on_fresh_db`, `test_each_module_has_exactly_one_owner` (a constant `OWNERS` in the test equals each module's `OWNER` attribute, no module twice), `test_wave_b_baseline_present` (imports only what C17 depends on: `backend.planning.protocols` (B45) and B11's masters migration module; it does **not** import `backend.planning.resolver` (B35) or `rules_store` (B34), which are not dependencies).
- [ ] **2. Run** `BT tests/test_wave_c_scaffolding.py` → FAIL. **3. Implement. 4. Run** it + `tests/test_wave_b_scaffolding.py tests/test_status_snapshot.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `chore(planning): scaffold wave C migration modules`.

## Task C18: Params for ordering policy, rounding, MOV candidate, fill target; the `class` scope

**Lane:** RES · **Effort:** M · **Cost:** C0 · **Goal:** the resolver knows every Wave C parameter and the class scope (CR2, CR8, CR19) before any status code reads them, and the planning-rules editor can show them (B39 requires a label for every parameter).

**Files:** Modify `ForecastingCore/forecasting_core/policy/params.py` (additive), `backend/planning/resolver.py`, `backend/planning/ordering_migrations.py` (C18 is its only writer: widen the scope CHECK **behind a catalog guard** so a re-run is a no-op: `DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conname = 'planning_rules_scope_type_check' AND pg_get_constraintdef(oid) LIKE '%''class''%') THEN ALTER TABLE planning_rules DROP CONSTRAINT IF EXISTS planning_rules_scope_type_check; ALTER TABLE planning_rules ADD CONSTRAINT planning_rules_scope_type_check CHECK (scope_type IN ('sku_location','sku','supplier_location','supplier','category','class','location_role','global')); END IF; END $$`), `backend/api/v1/planning_rules.py` (accept `class`, scope_key must match `^[ABC]\|[XYZ]$`; a `min_order_value` rule is refused with 422 `param_has_column_store`), `Frontend/src/components/settings/PlanningRules.tsx` (scope label "Clase ABC×XYZ"; **enum editors** for `ordering_policy` and `rounding_mode`, numeric editors for the rest, all through `Dialog`/`Popover` and the responsive primitives, GC19), `Frontend/src/i18n/translations.ts` (`planningRules.param.<name>` for every new `PARAMS` name, `planningRules.scope.class`, enum value labels `planningRules.enum.ordering_policy.sS|base_stock`, `planningRules.enum.rounding_mode.up|nearest|tolerance`, es/en/pt). Tests `ForecastingCore/tests/test_policy_params_wave_c.py`, `backend/tests/test_resolver_wave_c.py`.

**Interfaces:** `SCOPE_ORDER = ("sku_location","sku","supplier_location","supplier","category","class","location_role","global","preset","system")`. New `PARAMS`: `ordering_policy` (enum `base_stock|sS`, **system default `sS`**, CR2), `rounding_mode` (enum `up|nearest|tolerance`, system `up` = today's rounding), `rounding_tolerance_pct` (0 to 0.5, system 0.05), `min_order_value` (>= 0, system None; **its supplier-scope candidate reads `suppliers.min_order_value`**, source from `min_order_value_set_by` (`user`/`file`/`sync`), CR19; no `planning_rules` row), `fill_target` (0.5 to 1.0, system 0.90), `layer_round_threshold` (0.5 to 1.0, system 0.8) and `pallet_round_threshold` (0.5 to 1.0, system 0.9) — the thresholds matter only where E06 `layer_qty`/`pallet_qty` exist (CR22). `ParamContext` already carries `abc_class`/`xyz_class`; a class rule matches `scope_key == f"{abc}|{xyz}"`.

- [ ] **1. Failing tests:** FC `test_scope_order_has_class_between_category_and_role`, `test_new_params_bounds_and_defaults`; backend `test_class_rule_outranks_global_and_preset` (global 0.95, preset matrix A·X 0.98, class rule A·X 0.97 gives 0.97, source `user`, scope `class`), `test_class_rule_ignored_without_class`, `test_ordering_policy_defaults_to_sS`, `test_min_order_value_reads_the_supplier_column` (column 5000, `_set_by 'file'` → resolved 5000, source `file`, scope `supplier`), `test_min_order_value_rule_422`, `test_put_class_rule_422_on_bad_key`, `test_put_class_rule_permission_pair`, `test_constraint_ddl_is_idempotent` (run twice, one constraint), `test_every_param_has_a_label_in_three_languages` (every `PARAMS` name has `planningRules.param.<name>` in es, en and pt). Update the B35 test that pins the 9-tuple (list it in the commit body).
- [ ] **2-3.** Run → FAIL; implement. **4. Run** FC file + backend files + `tests/test_planning_rules_api.py tests/test_param_resolver.py` + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical (nothing reads the new params yet; C42 reads `ordering_policy`). RESP-SCREENS: `configuracion`.
- [ ] **5. Commit** `feat(planning): ordering and rounding params, MOV candidate and the ABC×XYZ class scope`.

## Task C19: PO line expected date: edit, history, ERP sync

**Lane:** CAPI · **Effort:** M · **Cost:** C0 · **Goal:** a buyer sees and corrects when each PO line really arrives; ERP and files keep it current without overwriting a person (roadmap C1 "import + UI + ERP sync"; import itself is B21).

**Files:** `backend/planning/po_dates_migrations.py` (C19 is its only writer: `po_line_date_history(id TEXT PK, tenant_id, po_item_id, old_date DATE, new_date DATE, old_source TEXT, new_source TEXT, user_id, reason TEXT, skipped_reason TEXT, changed_at TIMESTAMPTZ DEFAULT NOW())`); Create `backend/inventory/po_expected_date_service.py`, `backend/api/v1/purchase_orders_dates.py` (tag `purchase-orders`, EXPOSED: `PATCH /inventory/purchase-orders/{po_id}/lines/{line_id}/expected-date` (analyst+), `GET …/expected-date/history`); Modify `backend/po_erp/inbound.py` (B62: a status payload may carry `expected_date`/`confirmed_date`), `Frontend/src/components/po/` (line editor in a `Dialog`, overdue chip, history in a `ResponsiveTable`), `Frontend/src/lib/api.ts`, `translations.ts`. Tests `backend/tests/test_po_expected_date.py`.

**Behaviour:** source precedence `user > sync > file > derived > default`; a `sync`/`file` value never overwrites a `user` value (history row with `skipped_reason = 'user_value_kept'`); new date before `order_date` gives 422 `expected_before_order`; a change writes history and makes status stale (`inventory_po_items` is already watched); open lines with `expected < today` are `overdue` (chip "Atrasada N días"). **i18n:** `po.expectedDate.*` (es "Llegada esperada", "Atrasada {days} días", "Cambiar fecha", "Motivo"; en and pt equivalents). **UI:** GC19; mounted in /pedidos (resp13), tested at 360/390/768/1024/1440.

- [ ] **1. Failing tests:** `test_set_expected_date_permission_pair`, `test_history_row_written`, `test_expected_before_order_date_rejected`, `test_erp_status_sets_sync_source`, `test_user_date_survives_erp_resync`, `test_expected_date_change_makes_status_stale`, `test_overdue_line_flagged`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_po_erp*.py tests/test_apply_supply_orders.py` + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical (fixture lines keep their sources). RESP-SCREENS: `pedidos`.
- [ ] **5. Commit** `feat(purchasing): editable expected arrival per PO line with history and ERP sync`.

## Task C20: Phased position adapter

**Lane:** none · **Effort:** M · **Cost:** C1 · **Goal:** one function turns the registered supply and demand sources of a row into C01's inputs (CR5), without touching `service.py`.

**Files:** Create `backend/planning/phased.py`; Test `backend/tests/test_phased_adapter.py`.

**Interfaces:** `to_daily(period_values: Sequence[float], period: Literal["daily","weekly","monthly"], start: date, horizon_days: int) -> list[float]` (weekly `v/7`, monthly `v/days_in_month(date)`, per day); `@dataclass PhasedPosition(projection, receipts, commitments, shortage_date: date | None, late_receipt: bool, late_receipt_date: date | None, expedite_qty: float, sources: list[dict])`; `build_positions(tenant_id, rows: Sequence[PhasedRow], *, ctx: PlanningContext) -> dict[tuple[str, str], PhasedPosition]` where `PhasedRow(sku, location, on_hand, daily_forecast, lead_time_days, review_days)` (`daily_forecast` is **per day**; C40 converts non-daily sessions). Supply lines (B45 `SupplyLine`) become `Receipt(day = max(0, (expected_date − today).days))`; a PO line without `expected_date` uses the Wave A rule (PO date + the row's lead time); a `production_orders` line (E12 `order_type = production`) is a receipt like any other. Committed lines (`DemandLine.provenance`) become `Commitment`. **Provenance contract (C29 must produce exactly this):** `COMMITMENT_PROVENANCE_KEYS = ('kind','units','consumes_forecast','probability','due_date','customer','priority','credit_factor','channel','reservation')` with `kind == 'commitment'`, a module constant in `phased.py`. One source load per tenant per call.

- [ ] **1. Failing tests:** `test_weekly_to_daily` (70/week gives 10/day), `test_monthly_to_daily` (31-day month, 310 gives 10/day), `test_po_without_expected_date_uses_po_date_plus_lead_time`, `test_expected_date_beats_derived`, `test_transfer_in_transit_is_a_receipt`, `test_production_order_line_is_a_receipt`, `test_commitment_lines_become_commitments`, `test_commitment_provenance_shape_is_the_c29_contract` (a stub line with exactly `COMMITMENT_PROVENANCE_KEYS` converts; a missing key raises), `test_closed_and_cancelled_lines_excluded` (B12a/B21), `test_query_count_bounded` (at most 12 queries for 10 or 1,000 rows), `test_adapter_matches_projection_spec_example` (stock 30, 5/day, PO 100 on day 20 gives shortage date today+6 and `late_receipt`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` → PASS. **Golden:** identical (not wired).
- [ ] **5. Commit** `feat(planning): phased position adapter over registered sources`.

## Task C21: Alternate-source adapter and route

**Lane:** CAPI · **Effort:** M · **Cost:** C1 · **Goal:** the options for a SKU (primary and alternates valid today, with landed cost, resolved lead time, σ_L and reliability) are one call, ready for C41.

**Files:** Create `backend/planning/alternates.py`, `backend/api/v1/sourcing.py` (tag `planning-sourcing`, EXPOSED: `GET /planning/sourcing/{sku}?location=&need_in_days=`, read-only); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_alternates.py`.

**Interfaces:** `options_for(tenant_id, sku, location, *, today) -> list[SourceOption]` (E06 rows valid on `today`; a `location_code` match beats the global row; lead time and σ through `ParamResolver`; unit cost converted to base currency by `backend/fx`, no rate gives `unit_cost None` ranked last and flagged `cost_unknown`; **`otif` from B65's scorecard (`otif_pct` of `policy/otif.py`) when at least 5 evaluated lines exist**, else 1.0 with `otif_source='default'`); `ordered_recently(tenant_id, sku, days=90) -> dict[str, float]` (units per supplier on non-cancelled PO lines; the window is the parameter `share_window_days`, default 90, because DIS-01 measures "over a quarter"); `plan_for_row(tenant_id, sku, location, *, cycle_qty, gap_qty, days_to_shortage, today) -> list[SourceLine]` (uses `policy.sourcing`: shares when two or more options carry `share_pct`, else gap logic).

- [ ] **1. Failing tests:** `test_options_exclude_expired_valid_to`, `test_location_scoped_row_wins`, `test_unknown_fx_cost_ranked_last`, `test_otif_comes_from_the_b65_scorecard`, `test_spec_dis01_a_45d_b_7d` (stock 50, 5/day: `[A 300 cycle, B 175 gap_cover]`), `test_share_70_30_over_a_quarter` (10 sequential orders of 50 units: cumulative shares within ±5 % of 70/30), `test_share_window_is_a_parameter`, `test_primary_missing_returns_empty`, `test_route_viewer_can_read`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_supplier*.py tests/test_supplier_otif.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(planning): alternate supplier options and source plan for a SKU`.

## Task C22: Ordering adapter and supplier ordering settings

**Lane:** CAPI · **Effort:** M · **Cost:** C1 · **Goal:** a supplier's order days, cut-off, minimum order value, rounding mode and containers are configurable **with provenance**, and one function finalises a supplier's order from them (CORE-25, CR19).

**Files:** `backend/planning/supplier_ordering_migrations.py` (C22 is its only writer: `suppliers` ADD `order_cutoff_time TIME`, `order_weekdays_set_by TEXT`, `order_cutoff_time_set_by TEXT`, `min_order_value_set_by TEXT`; `STATUS_INPUT_TABLES += ("suppliers",)` only if the existing watch list lacks it — a test decides); Create `backend/planning/ordering.py`, `backend/api/v1/supplier_ordering.py` (tag `supplier-ordering`, EXPOSED: `GET/PUT /suppliers/{id}/ordering`, PUT analyst+); Modify `ForecastingCore/forecasting_core/contract/entities.py` (additive: E05 gains `cutoff_time` (hora_corte, `o`, feeds `suppliers.order_cutoff_time`) so C39's `COMPONENT_INPUTS` name resolves in the entity registry, profiles §8.2), `backend/contract/apply_suppliers.py` (B14's E05 applier keeps a `user`-set `order_weekdays`, `order_cutoff_time` and `min_order_value`, sets `*_set_by = 'file'`/`'sync'` otherwise), `backend/main.py`, `public_surface.py`. Tests `backend/tests/test_ordering_adapter.py`.

**Interfaces:** `finalize_line(tenant_id, supplier_id, sku, qty, *, params: Mapping[str, Resolved]) -> RoundedOrder` (pack/layer/pallet from E06 — layer and pallet rounding only when the E06 quantity exists —, `rounding_mode` and thresholds from resolver params); `finalize_supplier_order(tenant_id, supplier_id, lines, *, today, shortage_days: Mapping[str, int | None]) -> SupplierOrder(lines, mov_met, mov_shortfall, min_order_value, next_order_date, timing, urgent_exception, containers: dict | None)`. The settings route writes `order_weekdays`, `order_cutoff_time` and **`suppliers.min_order_value`** (the existing column, with `min_order_value_set_by = 'user'`; **no `planning_rules` row for MOV**, CR19) and, as `planning_rules` at `supplier` scope with source `user`, `rounding_mode`, `rounding_tolerance_pct`, `fill_target`. `containers` is `None` until C23.

- [ ] **1. Failing tests:** `test_finalize_rounds_per_line_mode`, `test_layer_rounding_only_when_e06_layer_qty_exists`, `test_mov_topup_respects_cover_cap`, `test_mov_comes_from_the_supplier_column_only` (PUT writes the column, no `planning_rules` row), `test_next_order_date_skips_supplier_holiday` (stub `calendar_for`), `test_weekday_mask_round_trip` ("lun,jue" and 9), `test_settings_route_permission_pair` (viewer 403 + DB unchanged; analyst 200 + rows), `test_settings_write_makes_status_stale`, `test_supplier_rule_beats_global_rule`, `test_user_order_days_survive_e05_reload` (a user-set mask, then an E05 file with another mask: the user mask stays, history unchanged), `test_e05_cutoff_time_resolves_in_the_registry`, `test_up_mode_equals_wave_a_rounding` (property over random qty/pack/moq vs the rounding inside B33 `calc_recommended`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_supplier*.py tests/test_planning_rules_api.py tests/test_apply_suppliers_policy.py` + `ForecastingCore/tests/test_contract_entities.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(purchasing): supplier ordering settings with provenance and order finalisation`.

## Task C23: Container types store, MILP container extension, same-origin consolidation

**Lane:** none · **Effort:** L · **Cost:** C2 (the MILP already runs per plan) · **Goal:** container types are data, the constrained plan chooses container mixes and fills toward the target, and suppliers from one origin can share a container (DIS-04, CR4).

**Files:** Modify `ForecastingCore/forecasting_core/business/purchase_constraints.py` (`SupplierTerms` gains `container_types: tuple[ContainerOption, ...] = ()`, `fill_target: float | None = None`; model below), `backend/planning/containers_migrations.py` (C23 is its only writer: `container_types(tenant_id, code, volume_m3, payload_kg, pallet_positions, usable_pct NUMERIC DEFAULT 1.0, unit_cost NUMERIC, currency, source TEXT, PK(tenant_id, code))`; not a status input, the plan is computed live); Create `backend/planning/containers.py` (`list_container_types(tenant_id)` = C04 defaults overridden by rows, each with `source` `default|user`; `plan_by_origin(tenant_id, orders)` groups open lines by `suppliers.country` (origin) and the receiving location's parent and calls C04 `consolidate` + `choose_containers`), `backend/api/v1/containers.py` (`GET/PUT/DELETE /planning/container-types`, `POST /purchase-plan/containers/preview` read-only: `group_by: supplier|origin`, `choose_containers` + `top_up`); Modify `backend/main.py`, `public_surface.py`. Tests `ForecastingCore/tests/test_purchase_constraints_containers.py`, `backend/tests/test_containers.py`.

**MILP change (only when `container_types` is non-empty; otherwise the legacy `capacity_volume/capacity_weight` path is byte-identical).** Replace `n[S]` by `n[S,k]` (int >= 0 per allowed type `k` with volume `V_k`, payload `W_k`, cost `c_k`). Constraints: `Σ_i vol_i·units_i ≤ Σ_k V_k·n[S,k]` and `Σ_i wgt_i·units_i ≤ Σ_k W_k·n[S,k]`; empty-space shortfall `u[S] ≥ fill_target·Σ_k V_k·n[S,k] − Σ_i vol_i·units_i`, `u ≥ 0` (and the same on weight with `uw`). **Costs known** (every allowed type has a cost): the stage-3 objective adds `Σ_k c_k·n[S,k] + pen·(u + uw·V̄/W̄)` where `pen = mean_k(c_k/V_k)`, the money paid for air below the target. **Any cost unknown:** money and counts must not be mixed, so the container count is minimised in **its own lexicographic stage before stage 3** (stage 2b: minimise `Σ n[S,k]`, then fix the optimum as a constraint), and stage 3 keeps only holding and air terms with `c_k = 0`. SOON lines may ride only up to their own `max_qty` guard, so the model never buys beyond cover. **Same-origin consolidation** is **not** a MILP variable: the MILP stays per supplier (`n[S,k]`); `plan_by_origin` evaluates the combined load of suppliers sharing an origin and receiving location parent, and the plan shows a `consolidation` proposal when one shared choice beats separate choices (a group-level MILP is a C49 candidate only if C47 finds the proposal insufficient).

- [ ] **1. Failing tests:** FC `test_legacy_capacity_path_unchanged` (re-run the `tests/test_purchase_constraints.py` fixtures with `container_types=()` and assert identical `PlanResult`), `test_cheapest_mix_for_60_m3` (20GP 33.2 m³ at $2,000 vs 40HC 76.3 m³ at $3,200 gives one 40HC), `test_fill_target_pulls_soon_lines` (52 m³ of need, SOON line 0.05 m³/unit with holding 0.20/unit; air penalty `3200/76.3 = 41.9`/m³ is far above holding `4`/m³, so fill is between 0.90 and 1.0), `test_never_exceeds_payload`, `test_spec_dis04_custom_40hc_67m3_26000kg_at_90pct`, `test_unknown_cost_minimises_container_count` (costs unknown, need 60 m³: the count stage gives one 40HC, not three 20GP, whatever the holding costs). Backend `test_defaults_are_the_cr4_table`, `test_user_override_labelled_user`, `test_preview_is_read_only`, `test_container_routes_permission_pairs`, `test_two_suppliers_same_origin_share_one_container` (S1 30 m³ / 9,000 kg and S2 25 m³ / 6,000 kg, both origin Shenzhen, 20GP 2,000 / 40HC 3,200: separately `2×20GP = 4,000`, together 55 m³ → one 40HC `3,200`; the preview reports `consolidation` with a saving of 800), `test_different_origins_are_not_combined`.
- [ ] **2-3.** FAIL; implement. **4. Run** FC files + `tests/test_purchase_constraints.py tests/test_optimizer_*.py` (focused) + backend files + `GOLD` → PASS. **Golden:** identical (no fixture configures containers; C42a seeds them).
- [ ] **5. Commit** `feat(purchasing): container types, container-aware constrained plan and same-origin preview`.

## Task C24: Ordering and containers UI

**Lane:** UI · **Effort:** M · **Cost:** C0 · **Goal:** a buyer configures supplier order days, minimum order value, rounding and containers, and builds a container on /compras.

**Files:** Create `Frontend/src/components/suppliers/SupplierOrdering.tsx` (weekday chips Lun-Dom, cut-off time, minimum order value with currency, rounding mode radios up / nearest / tolerance with % field, container types multi-select, fill target slider 50-100 %; each value shows its source badge, "Supuesto" when `default`; opens in a `Dialog`/`Sheet`, GC19), `Frontend/src/components/compras/ContainerBuilder.tsx` (per supplier, or per origin group: containers chosen, volume and weight fill bars with the binding axis marked, top-up proposals in a `ResponsiveTable` ordered by days of cover with accept/skip, overflow warnings, the `consolidation` proposal); Modify `Frontend/src/app/proveedores/page.tsx` (mount, additive), the /compras plan view (mount, additive), `Frontend/src/lib/api.ts`, `translations.ts`. Placement is provisional; C48 decides final navigation.

**i18n (es/en/pt all required):** `ordering.orderDays` "Días de pedido", `ordering.cutoff` "Hora de corte", `ordering.minOrderValue` "Pedido mínimo (valor)", `ordering.rounding.*` ("Redondear hacia arriba / al más cercano / con tolerancia"), `containers.fill` "Llenado {pct} %", `containers.binding.volume|weight`, `containers.topUp` "Completar contenedor", `containers.overflow` "Excede la capacidad en {amount}", `containers.consolidation` "Un contenedor compartido ahorra {amount}".

- [ ] **1.** Pure-helper unit checks in plain node (weekday mask ↔ chips, fill-bar binding axis) where the repo has the `Frontend/tests/*.mjs` pattern; behaviour is covered by C22/C23 API tests and C50's walk. **2-3.** Implement. **4. Run** `TSC` + I18N → PASS; the controller runs RESP at 360/390/768/1024/1440 (RESP-SCREENS: `proveedores,compras`). **Golden:** n/a.
- [ ] **5. Commit** `feat(ui): supplier ordering settings and container builder`.

## Task C25: Demand-pattern routing in training

**Lane:** RUN · **Effort:** M · **Cost:** C3 (no extra training; narrows models) · **Goal:** intermittent and lumpy series are routed by ADI 1.32 / CV² 0.49 to TSB/Croston, never to a model the user did not select (CR3, CR17).

**Files:** Modify `ForecastingCore/forecasting_core/data/quality.py` (series flag from `classify_pattern` when `n_nonzero >= 4`; the legacy `zero_ratio >= 0.4` rule stays for `insufficient` and when routing mode is `legacy`), `ForecastingCore/forecasting_core/training/router.py` (`ROUTING_TABLE`: intermittent gives `{croston, tsb, ets}`, lumpy gives `{tsb, croston, ets}`, erratic gives the volatile set; still narrowing only; applied before B58's `plan_budget`; `adida`/`imapa` are engine-only and absent), `backend/workers/runner.py` (persist `series_pattern`; read `models_cfg.intermittent_routing`), `backend/forecast_store/patterns_migrations.py` (C25 is its only writer: `series_pattern(tenant_id, session_id, series_key, adi, cv2, kind, trailing_zeros, obsolescence_risk, suggested_model, PRIMARY KEY (tenant_id, session_id, series_key))`), `backend/sessions/defaults.py` (default resolution: explicit session value > `tenants.settings.training_defaults.intermittent_routing` > **`adi_cv2`** (system default for every tenant, CR17)), the model settings UI (admin toggle "Ruteo por patrón de demanda (ADI/CV²)", es/en/pt, GC19), the forecast detail "Ver por qué" (`Patrón de demanda: intermitente (ADI 3.0, CV² 0.0) → TSB/Croston`). Fixture `ForecastingCore/tests/fixtures/routing_series.json` (12 named series, listed below). Tests `ForecastingCore/tests/test_router_patterns.py`, `backend/tests/test_series_pattern_store.py`.

**Rule (CR17, CR22).** `adi_cv2` is the default for **all** tenants because the ratio rule (`zero_ratio ≥ 0.4`) misclassifies lumpy series; `legacy` stays selectable per session and per tenant. The change is visible, not silent: the model that wins is explained in "Ver por qué", and the number movement is exercised by the **routing fixture**: `smooth_01`, `smooth_02`, `erratic_01`, `erratic_02`, `intermittent_01..03` (ADI 3.0, CV² 0), `lumpy_01..03` (zero_ratio 0.25 so legacy says "not intermittent", ADI 1.5, CV² 0.7 so the new rule says lumpy), `insufficient_01`. The commit body lists, per named series, the old and new candidate model set (only the three `lumpy_*` and, where the ratio crossed 0.4, `intermittent_*` rows change). **Acceptance:** on the held-out windows of the routing fixture the mean WAPE of the routed set is not worse than the legacy rule's (`WAPE_adi_cv2 ≤ WAPE_legacy`); otherwise the default stays `legacy` and CR17 is reopened. The inventory advisor's measured-band rule (`business/inventory.py` `intermittency_threshold 0.4`) is not changed here. The golden suite reads stored forecasts, so it is identical; the change shows after the next training.

- [ ] **1. Failing tests:** `test_adi_cv2_flags_lumpy_series_as_intermittent_family`, `test_default_routing_is_adi_cv2_for_every_tenant`, `test_legacy_routing_selectable_per_session`, `test_router_never_adds_undeclared_model` (property over random declared sets; ADIDA/IMAPA never appear), `test_tsb_routed_when_declared_only`, `test_pattern_persisted_per_series`, `test_advisor_band_rule_unchanged`, `test_every_series_still_gets_a_forecast`, `test_routing_fixture_wape_not_worse_than_legacy`, `test_why_line_names_the_pattern`.
- [ ] **2-3.** FAIL; implement. **4. Run** the two files + `ForecastingCore/tests/test_models.py tests/test_intermittent_models.py tests/test_pipeline_champion_noise_aware.py tests/test_data.py` (focused) + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical (status path reads stored forecasts); fixture diff per named series in the commit body.
- [ ] **5. Commit** `feat(forecast): route intermittent and lumpy series by ADI/CV²`.

## Task C26: Promotion, price and price-list regressors in training

**Lane:** RUN · **Effort:** L · **Cost:** C3 (adds at most 5 columns to ML feature matrices) · **Goal:** planned and past promotions, price and price-list changes are known-future features; a promo-aware forecast is never multiplied again at status time (CORE-23, CR10).

**Files:** Modify `ForecastingCore/forecasting_core/features/engineer.py` (optional `known_future: Mapping[str, np.ndarray]` appended to ML features; statistical models ignore it), `ForecastingCore/forecasting_core/engine.py` (pass-through, after B60), `backend/workers/runner.py` (build windows and price series per series key; write `forecast_series.risk.promo_aware = true` and `promo_horizon_end` for ML winners that used them); Create `backend/planning/promo_calendar.py` (`windows_for(tenant_id, sku, location, category, *, include_past=True) -> list[PromoWindow]` from `promotions` honouring `scope_type`/`scope_values`/`location_code`, status not `cancelled`; depth from `discount_pct` or `1 − promo_price/price`; promotions with `scope_customer` (trade deals, DIS-09) are returned with their `customer` and enter a SKU series only when that customer carries at least `TRADE_DEAL_MIN_SHARE = 0.2`† of the SKU's last-90-day units, otherwise they are listed as ignored in "Ver por qué"; `prices_for(tenant_id, sku, location, dates) -> list[float | None]` = realised prices from the sales ledger, **plus known future prices from E24 `price_lists` (`valid_from`/`valid_to`, per channel/customer where scoped)** for dates after the last sale); Modify `backend/inventory/promotion_service.py` (`event_shaped(tenant_id, today, *, skip: Mapping[str, list[tuple[date, date]]] | None = None)`; windows inside `skip` are not returned; additive). Tests `ForecastingCore/tests/test_features_known_future.py`, `backend/tests/test_promo_calendar.py`.

**Acceptance (CORE-23, CR10):** on a seeded fixture (daily series base 20 + weekly season, 8 promotions of 3 days at depth 0.20 raising demand ×1.6) the promo-week MAPE of LightGBM with the regressors satisfies `MAPE_reg ≤ 0.85·MAPE_base` (at least 15 % lower, relative); otherwise this task is not done.

- [ ] **1. Failing tests:** `test_promo_week_mape_improves_15pct` (relative: `MAPE_reg ≤ 0.85·MAPE_base`), `test_features_absent_when_no_promotions` (feature matrix identical to today), `test_stat_models_ignore_known_future`, `test_windows_for_scope_item_and_category`, `test_cancelled_promo_excluded`, `test_trade_deal_below_share_threshold_ignored_and_listed`, `test_future_price_list_feeds_price_ratio` (E24 price 8 from 12-20 against realised 10 gives `price_ratio 0.8` on and after 12-20, no promo window), `test_planned_promo_without_price_uses_one_minus_depth`, `test_risk_flag_written_only_for_promo_aware_winner`, `test_event_shaped_skips_covered_windows`, `test_price_ratio_ones_without_price_column`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `ForecastingCore/tests/test_promotion_uplift.py tests/test_features.py tests/test_promotion_siblings.py` + backend `tests/test_promotion*.py tests/test_apply_items_customers.py` + `GOLD` → PASS. **Golden:** identical (status-time skip is wired in C40).
- [ ] **5. Commit** `feat(forecast): promotion, price and price-list known-future regressors`.

## Task C27: Store series: per-location censoring and MinT reconciliation

**Lane:** RUN · **Effort:** L · **Cost:** C3 (covariance of at most 1 + #stores series per SKU) · **Goal:** per-store forecasts see their own stockouts as censored demand and add up to the CEDIS forecast, without losing the calibrated risk band (RET-01, CORE-26, CR7).

**Files:** Create `ForecastingCore/forecasting_core/pipelines/reconcile_stores.py` (`reconcile_forecasts(forecasts: dict, residuals: dict, parent_of: Mapping[str, str | None], *, min_obs: int = 12) -> tuple[dict, dict]`; per SKU builds the tree of `sku│store` leaves under a **virtual aggregate node** `sku│CEDIS*` that is the sum of the children's sell-out; a CEDIS location's own direct-customer demand, when it has any, is a **separate leaf** `sku│CEDIS#direct` (or left out) so the counted-once rule of spec §5.3 holds; calls C07 (`shrunk_covariance` when at least `min_obs` aligned residual rows, columns in `SumMatrix.nodes` order, else `proportional_split` by B41 shares), returns reconciled values and an audit `{method, lambda, n}`); Modify `backend/workers/runner.py` (a) fills `SNAPSHOT_STOCK_COLUMN` per `(sku, location)` from `inventory_snapshots` (B17) for `sku│store` series, (b) calls `reconcile_forecasts` after training with the location tree from `warehouses.parent_code`, (c) writes reconciled series to `forecast_series` as `model = 'reconciled'`, `is_winner = TRUE`, and sets the raw winner's `is_winner = FALSE` for those keys only; **(d) copies the raw winner's `risk` and quantile band onto the reconciled series, scaled per period by `reconciled/raw`, and sets `risk.model` to `reconciled` with `risk.reconciled_from = <raw model>`** — the status code drops `sku_risk` whenever `risk.model != best_model` ("the measured band belongs to ONE model's forecast"), so without this copy store-series tenants would lose the calibrated `lead_time_sums` cushion and their safety stock would move silently), `backend/forecast_store/reconcile_migrations.py` (C27 is its only writer: `forecast_reconciliation(tenant_id, session_id, sku, method, lambda, n, created_at)`). Tests `ForecastingCore/tests/test_pipeline_reconcile_stores.py`, `backend/tests/test_runner_reconcile.py`.

- [ ] **1. Failing tests:** `test_reconciled_stores_sum_to_cedis` (3 stores + CEDIS, `|Σ stores − CEDIS| / CEDIS < 1e-9`; spec tolerance is ±1 %), `test_short_history_falls_back_to_shares` (T = 8 gives proportional by shares, method recorded), `test_negative_leaf_clipped_and_coherent`, `test_single_location_tenant_unchanged`, `test_censoring_uses_each_locations_stock` (store A stock 0 for 10 days lifted, store B with stock not lifted), `test_cedis_direct_demand_not_in_store_aggregate` (CEDIS direct 30/day plus three stores of 20/day: the aggregate node is 60, the direct leaf 30, nothing counted twice), `test_reconciled_winner_keeps_calibrated_cushion` (raw winner `lead_time_sums` band; after reconciliation `sku_risk` is still used and the band is scaled by `reconciled/raw`), `test_runner_writes_reconciled_winner` (persistence function called directly), `test_status_reads_reconciled_winner`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `ForecastingCore/tests/test_hierarchy_mint.py tests/test_censoring_snapshot_source.py tests/test_store_rollup.py` + `tests/test_forecast_store.py tests/test_calibrated_cushion_reaches_semaforo.py` + `GOLD` → PASS. **Golden:** identical (the seeded fixtures have no per-store series; the cushion test above proves the band survives).
- [ ] **5. Commit** `feat(forecast): reconcile store forecasts to the CEDIS and censor per location`.

## Task C28: Customers: segments, targets, fill rate and OTIF, burst attribution

**Lane:** CAPI, WRK · **Effort:** M · **Cost:** C2 (worker job) · **Goal:** service per customer and segment is measured from orders vs dispatches (CORE-08, DIS-05, CR9, CR14).

**Files:** `backend/customers/migrations.py` (C28 is its only writer: `customer_segments(tenant_id, segment, fill_target NUMERIC, otif_target NUMERIC, source TEXT, updated_by, updated_at, PK(tenant_id, segment))`; `customer_service_metrics(tenant_id, customer_code, period_start DATE, lines, lines_full, units_ordered, units_shipped, lines_due, lines_otif, computed_at, PK(tenant_id, customer_code, period_start))`; no status watch: nothing in the status path reads these tables); Create `backend/customers/service.py` (segments CRUD), `backend/customers/metrics.py` (`compute_customer_service(tenant_id, since)`: order lines from E14 (`committed_demand` with `order_ref`) vs dispatch rows of the ledger (B18) for the same customer and item between order date and promised/due date + grace, allocated FIFO by due date across that customer-item's open lines; uses `policy.customer_service` with `today` from `backend/planning/clock.py`; target of a customer = **its own `service_level` > its segment's target > none**, CR14), `backend/dataframes/customer_ledger.py` (`units_by_customer(tenant_id, sku, start, end) -> dict[str, dict[date, float]]`), `backend/api/v1/customers.py` (tag `customers`, EXPOSED: `GET/PUT /customers/segments`, `GET /customers`, `GET /customers/{code}/service`, `GET /customers/{code}/backorders`, `GET /inventory/demand-cleaning/attribution?sku=&from=&to=`); register the worker job in **`backend/workers/worker.py`** (WRK lane, additive) and a B12 backfill `customer_service_metrics` in `backend/contract/backfills.py` (batched, resumable). Modify `backend/main.py`, `public_surface.py`. Tests `backend/tests/test_customer_service.py`.

**Defaults:** segment targets are written (source `preset`) only when the `cpg_distribution` segment is declared: `cadenas` fill 0.98, `mayoristas` 0.96, `tradicional` 0.95 (profiles §6.2, flagged as assumptions); otherwise none. A target is never invented. Attribution: `excess_c = max(0, units_c(window) − median_daily_c(prior 28 d)·days)`, shares from `attribute_excess`.

- [ ] **1. Failing tests:** `test_fill_and_otif_from_orders_vs_dispatches` (the C09 example loaded as E14 lines + ledger rows gives 0.5 / 0.85 / 0.25), `test_fifo_allocation_across_open_lines`, `test_segment_targets_round_trip_permission_pair`, `test_segment_preset_only_with_cpg_segment`, `test_customer_target_beats_segment` (customer `service_level` 0.99 and segment target 0.96 → target 0.99; no customer value → 0.96; neither → none), `test_target_gap_in_customer_list`, `test_metrics_job_batched_and_idempotent`, `test_job_registered_in_worker_file`, `test_burst_attribution_names_customer` (customer A 60 of 100 excess units gives share 0.6), `test_customer_is_never_the_series_key` (Wave A A6 regression with 40 customers).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_committed*.py tests/test_apply_orders_transfers.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(customers): service targets, fill rate, OTIF and burst attribution per customer`.

## Task C29: Committed demand from customer orders: events, priority, credit, backorders, online reservations, special orders

**Lane:** none · **Effort:** M · **Cost:** C1 · **Goal:** customer orders reach planning as dated events with priority and credit annotations; online orders reserve stock; special orders are committed, not forecast (CORE-08, DIS-06, DIS-18, RET-22, RET-19, CR1, CR14).

**Files:** `backend/customers/commitments_migrations.py` (C29 is its only writer: `STATUS_INPUT_TABLES = ("customers",)`; test below); Modify `backend/inventory/committed_demand_service.py` (add `committed_events(tenant_id, today, horizon_days) -> dict[str, list[CommitmentEvent]]`: `units = quantity × probability/100 × credit_factor(customer)`, `consumes_forecast = not on_top_of_base`, `priority`, `reason` (`credit_hold` | `credit_over_limit` | None), `backorder_age_days`, `channel`, `reservation`; the old `committed_units(...)` stays for its other callers), `backend/planning/sources/committed.py` (B46; additive: lines carry exactly the C20 contract `provenance = {'kind':'commitment','units','consumes_forecast','probability','due_date','customer','priority','credit_factor','channel','reservation'}`). **Online reservations (RET-22):** E14 lines with `channel = 'online'` carry `reservation = True` and reduce **available stock at the fulfilling location** (`ship_from_code`, else the line's location) from day 0 as non-consuming commitments; online demand is forecast as **its own channel** (the sales-history `channel` maps to its own flow in B19's flow map, additive; a test pins it) so the store forecast does not count it twice. **Special orders (RET-19):** sales-history rows with `order_type = 'special_order'` are excluded from the training series (flow `special_order`, `covers_flows = {'special_order'}`) and their open E14 lines enter committed demand as non-consuming commitments. Fulfilled lines close automatically when dispatches cover them FIFO (reuses C28 allocation). `credit_status` is the enum `ok | hold | over_limit` (CR14). **i18n:** reason codes `credit_hold`, `credit_over_limit`, `online_reservation`, `special_order` get "Ver por qué" labels in es/en/pt (`why.commitment.*`). Tests `backend/tests/test_committed_events.py`.

- [ ] **1. Failing tests:** `test_hold_customer_counts_zero_with_visible_reason`, `test_over_limit_counts_half`, `test_priority_carried`, `test_overdue_backorder_ages`, `test_fulfilled_by_dispatch_closes_line`, `test_events_total_equals_old_units_inside_interval` (backward compatibility for non-hold customers), `test_credit_status_change_makes_status_stale` (a `customers` update gives one `status_input_bumps` row for that tenant), `test_committed_source_covers_flows_declared`, `test_provenance_has_exactly_the_c20_keys`, `test_online_order_reserves_stock_at_the_fulfilling_location` (store stock 10, online line 4 → available 6 at that store, CEDIS unchanged), `test_online_channel_is_its_own_flow`, `test_special_order_excluded_from_series_and_committed` (counted once: the series total drops by the special-order units, the commitments gain them).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_committed*.py tests/test_planning_sources.py` + `GOLD` + I18N → PASS. **Golden:** identical (events not read by status until C40).
- [ ] **5. Commit** `feat(customers): committed demand as dated events with priority, credit factor, online reservations and special orders`.

## Task C29a: Allocation by priority tier and credit, pooled interchange availability

**Lane:** CAPI · **Effort:** M · **Cost:** C0/C1 · **Goal:** under shortage, stock goes to customers by priority tier, proportional within a tier, held customers are skipped, and an interchange group shares its stock (DIS-07, DIS-18, DIS-10). Wave D's DI-03 asserts these rows.

**Files:** Modify `backend/inventory/allocation_service.py` and `backend/inventory/allocation_core.py` (additive: tier order from `allocation_customer_priorities.tier`, else `customers.priority_tier`; within a tier proportional to `ordered × credit_factor` using the existing largest-remainder rounding; a customer with `credit_status = 'hold'` (factor 0) is skipped with reason `credit_hold`; `over_limit` weighs ×0.5 with reason `credit_over_limit`; availability for an item is the **pooled stock of its interchange group** (`item_supersessions.type = 'interchange'` read through C13 `interchange_groups` and `pooled_availability`), with the per-item split shown), `ForecastingCore/forecasting_core/contract/entities.py` (E09 `credit_status` enum `ok, hold, over_limit` with aliases; additive; documented where B4 documents E09), `Frontend/src/i18n/translations.ts` (`allocation.reason.credit_hold|credit_over_limit|interchange_pooled` in es/en/pt, used by the existing allocation screen only if it already renders reasons). No DDL. Tests `backend/tests/test_allocation_tiers.py`.

- [ ] **1. Failing tests:** `test_tiers_in_order` (stock 100; orders 160: tier 1 A 40; tier 2 B 30 and C 30; tier 3 D 60 → A 40, B 30, C 30, D 0), `test_proportional_within_tier` (stock 80: A 40, then tier 2 gets 40 shared B 20 / C 20), `test_held_customer_is_skipped` (customer E on hold with an order of 50 in tier 1 gets 0 with reason `credit_hold`; the others are unchanged), `test_over_limit_weighs_half` (stock 80, B over limit: weights 15 and 30 of the 40 left → B 13, C 27 after largest-remainder), `test_interchange_group_pools_stock` (A stock 3, B 0, C 7 in one group: an order of 8 for A is served 8 from the pooled 10, split 3/5), `test_viewer_cannot_change_priorities_permission_pair`, `test_e09_credit_status_enum_validates_in_the_applier`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_allocation*.py tests/test_apply_items_customers.py` + `ForecastingCore/tests/test_contract_entities.py` + `GOLD` + I18N → PASS. **Golden:** identical (allocation is advisory and not part of the status rows; if the golden suite captures allocation entries, only the seeded `ALLOC-TIERS` rows may change and the commit body names them).
- [ ] **5. Commit** `feat(allocation): fair share by priority tier, credit hold and pooled interchange stock`.

## Task C30: Returns as a supply source

**Lane:** WRK · **Effort:** M · **Cost:** C2 (daily job) + C1 · **Goal:** under `returns_policy = gross`, expected resaleable returns enter the time-phased position after inspection (CORE-11).

**Files:** `backend/planning/returns_migrations.py` (C30 is its only writer: `return_rates(tenant_id, key_type, key, rate, resaleable_share, lag_days, n_obs, window_end, source, PK(tenant_id, key_type, key))`, `STATUS_INPUT_TABLES = ("return_rates",)`); Create `backend/planning/returns_stats.py` (`learn_return_rates(tenant_id, window_days=180)`: rate = returned/sold per item×channel, `resaleable_share` = `qty_returned_resaleable/qty_returned`, `lag_days` = median sale-to-return days where document pairs exist else 14 (source `default`), inspection days from E08 `inspection_days` else 7 (source `default`)), `backend/planning/sources/returns.py` (`SupplySource` key `returns`, `covers_flows = {'return'}`; emits one `SupplyLine` per week of the horizon from `policy.returns.resaleable_inflow`; silent when `returns_policy = net`); the daily job is registered in `backend/workers/worker.py` (WRK lane, additive). Tests `backend/tests/test_returns_source.py`.

- [ ] **1. Failing tests:** `test_learned_rate_and_share` (sold 1,000, returned 200, resaleable 140 gives 0.2 / 0.7), `test_net_policy_source_is_silent` (counted once), `test_gross_policy_inflow_enters_position` (14/day from day 22 in the C10 example), `test_default_lag_and_inspection_labelled_default`, `test_rates_change_makes_status_stale`, `test_source_inactive_without_returns_data`, `test_job_registered_in_worker_file`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_planning_sources.py tests/test_demand_flow_settings.py` + `GOLD` → PASS. **Golden:** identical (no fixture uses `gross`; applies only where a tenant chose `gross` and has return data, CR22).
- [ ] **5. Commit** `feat(planning): resaleable returns as a supply source`.

## Task C31: Customers UI

**Lane:** UI · **Effort:** M · **Cost:** C0 · **Goal:** a distributor sees fill rate and OTIF per customer and segment against their targets, open backorders by age, and credit-hold reasons.

**Files:** Create `Frontend/src/app/servicio-cliente/page.tsx` (route provisional), `Frontend/src/components/customers/{SegmentTargets,CustomerServiceTable,BackorderAging,BurstAttribution}.tsx`; Modify `Frontend/src/lib/api.ts`, `translations.ts`. GC19: `CustomerServiceTable` and `BackorderAging` are `ResponsiveTable`s (phone cards, tablet priority columns that never hide status or primary action), the filters (segment, target gap) a `FilterBar`, `BurstAttribution` a `ChartFrame`, the target editor a `Dialog`/`Sheet`. **i18n (es/en/pt):** `customers.fillRate` "Cumplimiento de líneas", `customers.unitFill` "Cumplimiento de unidades", `customers.otif` "A tiempo y completo", `customers.backorders.*`, `customers.segment.target`, `customers.credit.hold|over_limit`, `customers.attribution.title` "Quién empujó este pico".

- [ ] **1-4.** Pure-helper checks (target-gap classification, aging bucket labels) in plain node, `TSC` + I18N; the controller runs RESP at 360/390/768/1024/1440 (RESP-SCREENS: `servicio-cliente`). **Golden:** n/a. **5. Commit** `feat(ui): customer service screen`.

## Task C32: Class service rules and capital-vs-service curve service

**Lane:** RES, CAPI · **Effort:** M · **Cost:** C1 (reads stored row inputs) · **Goal:** a person edits the 3×3 service matrix, sees how many SKUs and how much capital move before saving, and sees the capital curve per class (CORE-24, roadmap C5).

**Files:** Create `backend/planning/class_service.py`, `backend/api/v1/service_matrix.py` (tag `planning-service-matrix`, EXPOSED: `GET /planning/service-matrix`, `PUT /planning/service-matrix/{abc}/{xyz}` (analyst+), `POST /planning/service-matrix/preview` (read-only), `GET /planning/service-matrix/{abc}/{xyz}/curve`); Modify `backend/main.py`, `public_surface.py`. Test `backend/tests/test_service_matrix.py`.

**Behaviour:** a cell value = `class` rule (source `user`) else the B48 preset matrix when `service_matrix = "abc_xyz"` (source `preset`) else none (status shows today's flat level). σ_P per SKU is implied from the stored row inputs (`status_snapshot.read_inputs`, B38): `σ_P = safety_stock / z(service_level_used)`, which is valid **only for rows whose safety stock is `z·σ_P`**. Therefore these rows are excluded and counted, never rescaled: `excluded_fill_rate` (`service_target_used = 'fill_rate'`), **`excluded_floor`** (the `min_stock` floor binds, so SS is not `z·σ`) and **`excluded_quantile`** (the calibrated `lead_time_sums` quantile cushion decided the SS); the response lists the three counts so a person sees how much of the class the curve represents. Capital uses `unit_cost`; SKUs without cost make the capital a lower bound (`lower_bound: true`, the existing floor rule `value_completeness`). `z_fn` = B33 `z_for`. The preview returns `skus_changed`, `capital_before/after/delta`, per cell. The cell edit validates 50-99.9 % and warns `not_monotone_in_abc`.

- [ ] **1. Failing tests:** `test_put_cell_writes_class_rule_user_source` (permission pair), `test_cell_edit_moves_class_skus_only` (A·X 0.95 to 0.98 raises SS of A·X rows, others identical), `test_preview_read_only_counts_and_capital` (two SKUs with σ 40/60 and cost 10/5; the delta is hand-computed in the test with a stubbed z), `test_curve_lower_bound_when_cost_missing`, `test_fill_rate_rows_excluded`, `test_floor_bound_rows_excluded_and_counted` (a row whose SS equals the floor, not `z·σ`, is not used to imply σ_P and counts in `excluded_floor`), `test_quantile_rows_excluded_and_counted`, `test_out_of_range_422`, `test_class_rule_makes_status_stale`, `test_matrix_equals_wave_b_preset_when_untouched` (default matrix cells equal B48 `SERVICE_MATRIX_ABC_XYZ`).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_service_level_classes*.py tests/test_planning_rules_api.py` + `GOLD` → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(planning): editable ABC×XYZ service matrix with preview and capital curve`.

## Task C33: Class service UI

**Lane:** UI · **Effort:** M · **Cost:** C0 · **Goal:** the matrix editor and curve inside Configuración › Reglas de planificación.

**Files:** Create `Frontend/src/components/settings/ServiceMatrix.tsx` (3×3 grid as a `ResponsiveTable`/`ScrollX` matrix with a sticky class column on phone; per cell: level input 50-99.9 %, SKU count, capital, source badge "Supuesto del perfil"/"Tu valor" in a `Popover`; preview panel "412 SKUs cambian; capital +$X (al menos si faltan costos)", with the excluded counts; curve for the selected cell in a `ChartFrame` with the responsive chart helpers); Modify `Frontend/src/components/settings/PlanningRules.tsx` (mount; scope picker gains "Clase ABC×XYZ"), `api.ts`, `translations.ts`. **i18n (es/en/pt):** `serviceMatrix.title` "Matriz de servicio ABC×XYZ", `serviceMatrix.preview`, `serviceMatrix.capitalCurve`, `serviceMatrix.lowerBound` "Al menos {amount}", `serviceMatrix.excluded.fill_rate|floor|quantile`.

- [ ] **1-4.** `TSC` + I18N; the controller runs RESP at 360/390/768/1024/1440 (RESP-SCREENS: `configuracion`). **5. Commit** `feat(ui): service matrix editor and capital curve`.

## Task C34: σ_L per item×supplier×route in the resolver

**Lane:** RES · **Effort:** S · **Cost:** C1 · **Goal:** safety stock uses the lead-time variability of the actual item×supplier (or supplier×receiving-location) when at least 5 receptions exist (DIS-23, CR15). A pure improvement that applies to everyone with that data (CR22).

**Files:** Modify `backend/planning/resolver.py` (`lead_time_std_days` gains a `learned` candidate at `sku` scope from B22 `item_supplier_lead_time_stats` — which returns `(mean, std, n)`, passed to C12 as `LevelStats(level, n, sd)` — and, below it, a route candidate keyed `(supplier, receiving location)`, both through `policy.lead_time_route.resolve_sigma`; the supplier-level learned σ stays as today), `backend/inventory/lead_time_stats.py` (`route_lead_time_stats(tenant_id) -> dict[tuple[str, str], LevelStats]` from `supplier_lead_time_obs` joined to `reception_history.location`; a test asserts that B22's std is the sample std, ddof 1), the supplier scorecard payload (`sigma_source`, `sigma_n`) and its component (additive label), `translations.ts` (`scorecard.sigmaSource.item_supplier|route|supplier|default` in es/en/pt). Test `backend/tests/test_sigma_route.py`.

**Golden (named seed):** the seed `SIGMA-ITEM` adds an item whose supplier has 6 receptions of that item (lead times `[10,12,14,10,14,12]`) and a supplier-level σ of 3. The rows of exactly the seeded SKU(s) with ≥ 5 item-supplier observations change `safety_stock`, `reorder_point`, `recommended_qty`, `signal` and gain `sigma_source`/`sigma_n`; F1's SKUs (4 supplier receptions) do not move; and the derived recommendation, briefing, plan and optimizer entries of the same SKUs.

- [ ] **1. Failing tests:** `test_item_supplier_sigma_with_five_obs` (obs `[10,12,14,10,14]`, supplier σ 3 gives 2.5495, scope `sku`, source `learned`, detail `{level: item_supplier, n: 5}`), `test_four_obs_use_supplier_sigma`, `test_route_level_when_item_has_few`, `test_no_receptions_keeps_wave_a_default` (0.2·L, `default`), `test_b22_std_is_the_sample_std`, `test_scorecard_shows_sigma_source`, `test_new_receptions_make_status_stale`.
- [ ] **2-3.** FAIL; implement (GC8 protocol: seed first). **4. Run** + `tests/test_lead_time*.py tests/test_param_resolver.py` + `GOLD` + `TSC` + I18N → PASS.
- [ ] **5. Commit** `feat(planning): lead-time sigma per item-supplier and route`.

## Task C35: Supersession in the data path and its list

**Lane:** RUN, UI · **Effort:** M · **Cost:** C2 (once per training run, in memory) · **Goal:** the new item trains on the old item's history before the effective date, and a person can manage supersessions (CORE-18, CR12).

**Files:** Create `backend/dataframes/supersession_stitch.py` (`apply_supersessions(df, edges, *, sku_col, date_col, qty_col, store_col=None) -> tuple[DataFrame, list[dict]]` converting per series to the C13 dict form and back; **one call per location with the edges whose `location in (None, loc)`**; `kind = 'interchange'` edges never stitch; the stored dataset file is never rewritten), `backend/planning/supersessions.py` (CRUD over `item_supersessions`; validation through `resolve_chains` gives 422 `supersession_cycle` / `supersession_ambiguous`; `effective_date` required), `backend/api/v1/supersessions.py` (tag `supersessions`, EXPOSED: `GET/PUT/DELETE /inventory/supersessions`, analyst+), `Frontend/src/components/inventory/SupersessionsList.tsx` (a `ResponsiveTable` with the replacement and effective date columns never hidden, edits in a `Dialog`, GC19); Modify `backend/workers/runner.py` (one call before training; notes saved with the session and listed as history adjustments `supersession_stitched`), `backend/main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `backend/tests/test_supersession_stitch.py`.

- [ ] **1. Failing tests:** `test_new_item_history_includes_old_times_factor` (A to B factor 2 before 2026-03-01), `test_location_scoped_edge_stitches_only_that_location`, `test_interchange_edges_never_stitch`, `test_notes_listed_with_session`, `test_move_mode_removes_old_history_in_training_only`, `test_original_dataset_file_untouched`, `test_cycle_422`, `test_ambiguous_422`, `test_effective_date_required_422`, `test_permission_pairs`, `test_supersession_change_makes_status_stale` (B24 table is watched), `test_old_item_not_reordered_after_effective_date` (B40 behaviour still holds).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_apply_bom_promo_supersession.py` + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical. RESP-SCREENS: `inventario`.
- [ ] **5. Commit** `feat(data): supersession history stitching before training and its management`.

## Task C36: UoM, catch weight and MRSL services; item fields UI

**Lane:** CAPI, WRK, UI · **Effort:** M · **Cost:** C2 (stats refresh) · **Goal:** purchase units, catch-weight averages and customer MRSL are queryable per item, and editable (CORE-12, CORE-13, CORE-15, CR11).

**Files:** `backend/inventory/catch_weight_migrations.py` (C36 is its only writer: `catch_weight_stats(tenant_id, item_code, avg_weight, n, source, as_of, PK(tenant_id, item_code))`, `STATUS_INPUT_TABLES = ("catch_weight_stats",)`); Create `backend/planning/catch_weight_service.py` (`refresh_stats` from `reception_history.weight`, **per-piece weight = `weight / received_qty`**, last 20 receipts, daily and **after each E13 apply**), `backend/planning/mrsl_service.py` (`mrsl_days_for_customer`, `sellable_by_customer(tenant_id, sku, location)` over B17 lots), `backend/planning/uom_orders.py` (`to_purchase_qty(tenant_id, sku, supplier_id, stock_qty) -> {purchase_uom, purchase_qty, stock_qty_actual, factor, source}`; factor from E06 `purchase_uom` × E02; absent gives 1, source `default`), `backend/api/v1/item_units.py` (tag `inventory-units`, EXPOSED: `GET /inventory/items/{sku}/units`, `PUT /inventory/items/{sku}/units` analyst+ via `items_service`, `GET /inventory/items/{sku}/catch-weight`), `Frontend/src/components/inventory/ItemUnits.tsx` (a `Dialog`/`Sheet` form with the unit conversions in a `ResponsiveTable`, GC19); Modify `backend/contract/apply_receptions.py` (B22's applier: additive hook calling `refresh_stats` after a reception load applies), `backend/workers/worker.py` (daily refresh job, WRK lane, additive), `backend/main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `backend/tests/test_item_units.py`.

- [ ] **1. Failing tests:** `test_to_purchase_qty_caja_12` (84 gives 7 cajas, `ACEITE-1L`), `test_catch_weight_learned_from_20_receipts` (4.62; the input is `weight/received_qty`, e.g. a 9.0 kg receipt of 2 pieces is 4.5), `test_catch_weight_below_five_obs_uses_nominal`, `test_refresh_runs_after_e13_apply`, `test_catch_weight_stats_make_status_stale`, `test_mrsl_allocation_by_customer` (50 / 150), `test_units_edit_permission_pair`, `test_missing_factor_labelled_default`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_apply_items_customers.py tests/test_apply_receptions.py` + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical. RESP-SCREENS: `inventario`.
- [ ] **5. Commit** `feat(items): purchase units, catch-weight stats and customer MRSL services`.

## Task C37: Size curves and order matrix for matrix items

**Lane:** RUN, CAPI, UI · **Effort:** L · **Cost:** C2 · **Goal:** fashion and garment items are forecast at style-colour and split by a learned size curve, with an editable order matrix grid (CORE-17).

**Files:** `backend/inventory/size_curves_migrations.py` (C37 is its only writer: `size_curves(tenant_id, scope_type 'style'|'category'|'cluster', scope_key, size, share, n_units, source 'learned'|'file', computed_at, PK(tenant_id, scope_type, scope_key, size))`; `order_matrix_overrides(tenant_id, style, location, size, color, units, user_id, updated_at, PK(tenant_id, style, location, size, color))`); Create `ForecastingCore/forecasting_core/pipelines/size_split.py` (`split_forecasts(style_forecasts, curves, size_keys) -> dict` by C15 `split_by_curve`, keeping floats for the forecast path and integers only in the order grid), `backend/planning/size_curves.py` (job `learn_size_curves(tenant_id)`: units by size from the ledger (365 d) per style with the fallback chain **style → category@cluster → category → uniform** (`cluster` = the location master's cluster code when the location table has one, else that step is skipped); `PRIOR_K = 50`; the size of an item is read from **`items.attrs->>'size'` (B11 `items.attrs JSONB`; there is no `attr_size` column)**), `backend/contract/apply_size_curves.py` (the E33 applier, registered so bundles list it, B-R30), `backend/api/v1/order_matrix.py` (tag `order-matrix`, EXPOSED: `GET /inventory/styles/{style}/order-matrix?location=` grid sizes × colours with suggested units, MOQ and pack aware, safety stock per size from `store_sigma(style_sigma, size_share)`, and **`PUT /inventory/styles/{style}/order-matrix`** (analyst+) saving the edited cells to `order_matrix_overrides`), `Frontend/src/components/inventory/OrderMatrix.tsx` (a `ScrollX` grid with a **sticky size column on phone**, cell edits in a `Dialog`, GC19); Modify `backend/workers/runner.py` (when `items.style_code` and the size attribute are present, train at style-colour (sizes summed), then split to size series written as `model = 'size_split'`, winner), `backend/workers/worker.py` (job registration, additive), `main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Tests `ForecastingCore/tests/test_pipeline_size_split.py`, `backend/tests/test_size_curves.py`.

- [ ] **1. Failing tests:** FC `test_split_sums_to_style_forecast`, `test_integer_split_largest_remainder` (37 units gives 8/21/8); backend `test_curve_learned_with_category_prior` (0.225/0.55/0.225), `test_fallback_chain_style_category_cluster_uniform`, `test_size_read_from_items_attrs_jsonb`, `test_style_without_sizes_unchanged`, `test_order_matrix_grid_respects_pack`, `test_order_matrix_put_permission_pair` (viewer 403 + DB unchanged; analyst saves overrides), `test_safety_stock_per_size_not_linear_split`, `test_e33_applier_registered_and_bundle_lists_it`, `test_size_curve_upload_overrides_learned`.
- [ ] **2-3.** FAIL; implement. **4. Run** the files + `tests/test_apply_items_customers.py` + `GOLD` + `TSC` + I18N → PASS. **Golden:** identical (fixtures have no style/size attributes). RESP-SCREENS: `inventario`.
- [ ] **5. Commit** `feat(forecast): style-colour forecasting with learned size curves and an editable order matrix`.

## Task C38: Lots across origins: transfer keeps lot, recall lookup

**Lane:** CAPI · **Effort:** M · **Cost:** C0 · **Goal:** lots and expiry survive transfers, lot status is editable, and "which customers received lot X" is answerable (CORE-14, DIS-13, PLT-12 core API).

**Files:** `backend/inventory/lots_origin_migrations.py` (C38 is its only writer; `lots` ADD `status TEXT NOT NULL DEFAULT 'released'` **only if B17's table has no status column** — a catalog check, `released` has a stated meaning); Modify `backend/inventory/transfer_service.py` (on send, lot quantities move FEFO from origin to the transfer; on receipt they become destination lots with the same `lot_code`/`expiry`), `backend/inventory/lot_service.py` (`set_lot_status(tenant_id, lot_id, status, user_id)` with `released|quarantine|blocked|recalled`; `register_produced_lot(tenant_id, item, location, lot_code, produced_on, qty, shelf_life_days)` gives expiry = `produced_on + shelf_life_days`; **Wave C ships the function and the route only: Wave D's D1-21 calls it on production completion, Wave C adds no production hook**); Create `backend/planning/recall.py` (`customers_who_received(tenant_id, item, lot_code) -> list[dict]` from the ledger's `lot_code` side index, B-R13), route additions `GET /inventory/lots/{lot}/recall`, `PUT /inventory/lots/{id}/status` in `backend/api/v1/lots.py`. Tests `backend/tests/test_lots_origins.py`.

- [ ] **1. Failing tests:** `test_transfer_keeps_lot_and_expiry`, `test_partial_transfer_takes_fefo_lots`, `test_recalled_lot_lists_customers` (L1: 30 to A on 12-01, 20 to B; both listed with quantities), `test_set_lot_status_permission_pair`, `test_lot_status_change_makes_status_stale`, `test_produced_lot_expiry_is_date_plus_shelf_life` (2026-12-14 + 90 d = 2027-03-14), `test_recalled_lot_not_available` (B44 arithmetic still holds).
- [ ] **2-3.** FAIL; implement. **4. Run** + `tests/test_lot*.py tests/test_transfer*.py tests/test_status_buckets.py` + `GOLD` → PASS. **Golden:** identical; the seed `LOT-TRANSFER` (a lot-tracked SKU sent between warehouses) is the only row whose lot-derived fields (`at_risk_units`, `usable_stock`) may change, and the commit body names it.
- [ ] **5. Commit** `feat(inventory): lots follow transfers, lot status and recall lookup`.

## Task C38a: Lot status and recall UI

**Lane:** UI · **Effort:** S · **Cost:** C0 · **Goal:** a person sets a lot's status and answers a recall ("who received lot X") from the screen; C50 walks both.

**Files:** Create `Frontend/src/components/inventory/LotStatus.tsx` (the lots of an item in a `ResponsiveTable`: lot code, location, expiry, quantity, status; the status is changed through a confirm `Dialog`, and `recalled`/`blocked` need a reason), `Frontend/src/components/inventory/RecallPanel.tsx` (search by lot code; the customers who received it with quantities and dates in a `ResponsiveTable`; copy/export action), Modify the inventory item detail (additive mount), `Frontend/src/lib/api.ts`, `translations.ts`. **i18n (es/en/pt):** `lots.status.released|quarantine|blocked|recalled`, `lots.recall.title` "Retiro de lote", `lots.recall.customers` "Clientes que recibieron el lote {lot}", `lots.recall.none`, `lots.status.confirm`.

- [ ] **1-4.** Plain-node unit check for the status transitions allowed in the UI (the API is the authority), `TSC` + I18N; the controller runs RESP at 360/390/768/1024/1440 (RESP-SCREENS: `inventario`). **Golden:** n/a. **5. Commit** `feat(ui): lot status and recall lookup`.

## Task C39: Readiness checklist additions for Wave C inputs

**Lane:** CAPI · **Effort:** S · **Cost:** C0 · **Goal:** the checklist and next-step list ask for what Wave C needs, without moving any score weight.

**Files:** Modify `ForecastingCore/forecasting_core/contract/readiness.py` (additive `COMPONENT_INPUTS`: `C7 += suppliers.container_types, suppliers.order_cutoff_time` (E05 `cutoff_time` is registered by C22, so the name resolves), `C9 += customers.segment, customers.priority_tier, customers.credit_status`, `C15 += item_uoms.kind, items.shelf_life_days`; only names that resolve in the entity registry, which the existing test enforces; `COMPONENT_WEIGHTS` untouched), `backend/contract/readiness.py` (checklist steps identified by **codes**, never Spanish strings: `review_service_matrix`, `supplier_order_days`, `supplier_containers` (importer segment), `customer_segments_targets` (distribute), `po_expected_dates`; each step's done-predicate is a count over real rows), `Frontend/src/i18n/translations.ts` (`checklist.step.<code>` title and hint in es/en/pt: "Revisar matriz de servicio ABC×XYZ", "Días de pedido por proveedor", "Contenedores por proveedor extranjero", "Segmentos y metas de servicio de clientes", "Fecha de llegada de cada orden abierta"). Tests `ForecastingCore/tests/test_contract_readiness_wave_c.py`, `backend/tests/test_readiness_wave_c.py`.

- [ ] **1. Failing tests:** `test_component_weights_still_sum_to_100_per_profile`, `test_new_inputs_resolve_in_registry`, `test_checklist_has_wave_c_steps_per_profile`, `test_every_step_code_has_labels_in_three_languages`, `test_importer_container_step_only_for_importer_segment`, `test_step_done_flips_when_rows_exist`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `ForecastingCore/tests/test_contract_readiness.py` + `tests/test_readiness*.py` + `GOLD` + I18N → PASS. **Golden:** identical.
- [ ] **5. Commit** `feat(contract): readiness inputs and checklist steps for wave C`.

# C-INT: serial lane wiring Wave C into the status path (after B63 and B55; CR13)

Every C-int task: **Lane:** CINT · starts only after B63 and B55 are merged (CR13) · golden-guarded (`GOLD` mandatory, golden diff only where its Golden line allows, with seed rows first, GC8, CR22) · adds its new row keys to `ALLOWED_NEW_FIELDS.json` · appends its reader functions to `test_the_tables_the_computation_reads_are_all_watched` · extends `Frontend/src/lib/api.ts` row types and "Ver por qué" lines (es/en/pt).

## Task C40: C-int 1: phased netting, committed by due date, `late_receipt`

**Effort:** L · **Cost:** C1 · **Goal:** the status uses dated receipts and dated commitments; a PO that lands after the stock-out no longer counts as cover (CORE-05, CR1, CR10). Starts only after B63 (CR13).

**Files:** Modify `backend/planning/evaluate.py` (`RowInputs` gains `daily_rate` and `horizon_days` — **not** a per-day vector, so `inventory_status_snapshot.inputs` does not bloat across 150k rows —, `receipts`, `commitments`; `RowNumbers` gains `shortage_date`, `late_receipt`, `late_receipt_date`, `expedite_qty`, `position_by_date` (days 0, 7, L, L+R only); both `to_json`/`from_json` round-trip), `backend/inventory/service.py` (build inputs through `phased.build_positions`; the committed-rate addition (`_committed_units`) is removed; `committed_applied` list and `committed_units` stay for display), `backend/inventory/promotion_service.py` call site (pass `skip` windows of promo-aware winners, C26), `Frontend/src/lib/api.ts`, the status table "Ver por qué" (`late_receipt`: "Llega el {date}, después de quedarte sin stock el {date}"; es/en/pt `why.lateReceipt`). Test `backend/tests/test_status_phased.py`.

**Units (non-daily sessions).** In `service.py`, `avg_daily_eff` is **per period** (the code divides by `_days_per_period(period)` for FEFO) and `lt_periods` are periods, while the projection works in days. Therefore `daily_rate = avg_daily_eff / _days_per_period(period)`, every offset (`L`, `R`, receipt and commitment days) is in days, and every `RowNumbers` field is converted back to the row's own units (dates for `shortage_date`/`late_receipt_date`, units for `expedite_qty`, periods wherever today's field is in periods). `on_hand` is `usable_stock` (not shelf stock).

**Behaviour.** The demand vector is the row's existing flat per-day rate (events and adjustment multipliers included, Wave A T9), so a row with no dated receipt and no commitment reproduces today's numbers exactly. `net_requirement(proj, L+R, SS)` replaces `D_P + SS − stock − incoming`; `avg_daily_eff = demand_to(proj, P)/P` with `P = L+R` (C01 `demand_to` = `committed[0] + Σ_{t≤P}(net_demand[t] + committed[t])`). `late_receipt` (C01) forces the signal to at least `PEDIR_YA`; `covered_by_incoming` is true only when the physical signal is `PEDIR_*`, the position signal is not, and `late_receipt` is false. The `recommended_qty` formula is unchanged; `expedite_qty` is informational (the alternate source, C41, or an expedite). A promotion window inside a promo-aware winner is not multiplied again (`promo_applied_in_model`).

**Golden (named seeds, GC8 protocol).** Seed rows: `LATE-PO` (stock 30, 5/day, L 10, R 7, one PO of 100 due **day 15**, which today is inside the eligibility window `incoming_due_within(…, L, L+R = 17)`), `CONS-ORD` (an open commitment of 80 units with `on_top_of_base = FALSE` due on day 3, bucket forecast 35), `OVERDUE-ORD` (an open commitment of 20 due 3 days ago), plus the existing rows as controls. Identical except (a) the `LATE-PO` row, whose `signal` goes OK → PEDIR_YA, `covered_by_incoming` True → False, and gains `late_receipt`, `expedite_qty 20`; (b) rows with an open `on_top_of_base = FALSE` commitment due within L+R whose units exceed the bucket forecast — **`active_by_sku` drops `on_top_of_base = FALSE` rows today, so they never appear in `committed_applied` and add 0; after C40 they add `max(0, C − F)`**: `CONS-ORD` adds `80 − 35 = 45` to `committed_units`, `avg_daily_eff`, `reorder_point`, `recommended_qty`, `signal` (a fix under CR1: today such orders are dropped entirely); (b2) `OVERDUE-ORD`: overdue commitments now count from day 0 (if the characterisation run before the code change shows today's window already counts them, the row does not move and stays as a pin); (c) new keys `shortage_date`, `late_receipt`, `late_receipt_date`, `expedite_qty`, `position_by_date`, `promo_applied_in_model`. And the derived recommendation, briefing, plan and optimizer entries of the same SKUs. The commit body lists every affected row with old → new.

- [ ] **1. Failing tests:** `test_late_receipt_overrides_incoming_cover` (stock 30, 5/day, PO 100 due **day 15**, L 10, R 7: today OK/covered; now `PEDIR_YA`, `shortage_date` today+6, `late_receipt`, `covered_by_incoming False`, `expedite_qty 20`), `test_po_beyond_protection_interval_still_ignored` (the same PO due day 20, outside L+R = 17, is ignored before and after), `test_po_arriving_tomorrow_still_covers` (Wave A S3: stock 50, PO 300 tomorrow gives OK, `covered_by_incoming True`), `test_no_dated_inputs_equals_golden`, `test_committed_inside_interval_same_quantity_as_rate`, `test_consuming_commitment_below_forecast_adds_nothing`, `test_consuming_commitment_adds_excess` (C 80 vs F 35 adds 45), `test_hold_customer_commitment_ignored`, `test_overdue_commitment_counts_today`, `test_user_expected_date_edit_changes_signal` (C19), `test_promo_not_counted_twice` (C26 skip windows), `test_weekly_session_phased_identity` (a weekly session with `avg_daily_eff` 35 per week gives the same signal, shortage date and quantity as the daily session at 5/day), `test_row_inputs_store_rate_and_horizon_not_a_vector`, `test_row_inputs_json_round_trip_with_phased`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_snapshot.py tests/test_planning_evaluate.py tests/test_committed*.py tests/test_planning_sources.py` + `TSC` + I18N → PASS. RESP-SCREENS: `inventario`.
- [ ] **5. Commit** `feat(planning): time-phased position, committed demand by due date and late receipts`.

## Task C41: C-int 2: alternates in the recommendation

**Effort:** M · **Cost:** C1 · **Goal:** when the primary cannot arrive in time the row proposes the gap from an alternate and the cycle from the primary; share rules split orders (DIS-01).

**Files:** Modify `backend/planning/evaluate.py`/`service.py` (after the quantity is known: `gap = min(Q, expedite_qty)` where the primary's `L + 1.645·σ_L` exceeds the shortage day; `alternates.plan_for_row`), `backend/inventory/purchase_plan_service.py` (PO draft lines per `suggested_sources`; a `gap_cover` line is created for the alternate supplier), `api.ts`, "Ver por qué" ("Cubre el hueco el proveedor B (7 días); A llega en 45"; es/en/pt). Test `backend/tests/test_status_alternates.py`.

**Golden (named seed `ALT-GAP`: stock 50, 5/day, primary A with L 45, alternate B with L 7, E06 rows for both):** identical except (a) the new key `suggested_sources` on rows with 2 or more lines or `cannot_cover_in_time` (`ALT-GAP`: `[A 300 cycle, B 175 gap_cover]`); (b) the **purchase-plan lines** of SKUs whose primary is infeasible and that have a feasible alternate (`ALT-GAP`): the plan gains the `gap_cover` line for B and A's line shrinks by the same units; (c) `supplier` and the row's total `recommended_qty` never change. It applies only where an alternate supplier exists (data the tenant gave, CR22). And the derived recommendation, briefing, plan and optimizer entries of the same SKUs.

- [ ] **1. Failing tests:** `test_gap_goes_to_alternate_primary_keeps_cycle` (DIS-01 with the corrected numbers: stock 50, 5/day, A L 45, B L 7, shortage day 10, gap `5·(45−10) = 175` gives `[A 300 cycle, B 175 gap_cover]`; with B's moq 200 the line is 200 and `moq_excess 25`), `test_single_supplier_row_has_no_suggested_sources`, `test_sum_of_sources_equals_recommended_qty`, `test_share_split_70_30_over_a_quarter`, `test_alternate_outside_validity_excluded`, `test_plan_lines_follow_sources`, `test_cannot_cover_in_time_flagged`.
- [ ] **2-3.** FAIL; implement (GC8 protocol). **4. Run** + `GOLD` + `tests/test_alternates.py tests/test_purchase_plan*.py` + I18N → PASS.
- [ ] **5. Commit** `feat(planning): alternate sources for the lead-time gap and share splits`.

## Task C42: C-int 3: s<S ordering policy, order calendar, MOV, rounding

**Effort:** L · **Cost:** C1 · **Goal:** crossing the reorder level orders `S − position` (about R·d̄) instead of the small gap, for every tenant (CR2); orders respect supplier order days, the supplier's minimum order value, the rounding mode and layer/pallet quantities (CORE-25, CR16, CR19). Starts only after B55 and after C41 (CR13).

**Files:** Modify `backend/planning/evaluate.py` (`RowNumbers` gains `reorder_trigger_qty` (= s), `order_up_to_qty` (= S), `ordering_policy`; under `sS` the row's `reorder_point`/`reorder_point_days` report **s**, the quantity is `sS_quantity` then `round_order`; under an explicit `base_stock` rule it is today's `max(0, S − position)`), `ForecastingCore/forecasting_core/policy/signal.py` (additive optional `overstock_reorder_point_days`: PEDIR_PRONTO uses the reorder days passed (s), the SOBRESTOCK multiple stays on S so overstock rows do not move; `_gate_recommended_by_signal` unchanged), `backend/inventory/service.py` (resolve the C18 params into `RowInputs`; compute `ss_trigger` over `L+W` and `ss_protection` over `L+R` with B33 `safety_stock`, `W` from `next_order_date`; `next_order_date`, `urgent_exception`, `order_day_blocked` per row via `ordering.finalize_supplier_order`), `backend/inventory/purchase_plan_service.py` (default draft: **MOV top-up where the supplier has `min_order_value`**, rounding, next-order-date hold: lines of a supplier whose next order day is not today go to `held` unless `urgent_exception`, **layer/pallet rounding where E06 has `layer_qty`/`pallet_qty`**), `backend/api/v1/planning_rules.py` (the B39 preview gains `qty_delta_units` and `skus_qty_changed`: "N SKUs change order quantity, +X units"), `api.ts`, "Ver por qué" (`why.ordering.sS`: "Política: pedir hasta S = {S} cuando la posición baje de s = {s}"; `why.ordering.base_stock`; `why.orderDay`; es/en/pt). Containers, truck capacity and the optimizer terms are **C42a**. Test `backend/tests/test_status_ordering.py`.

**Behaviour (CR2).** `reorder_levels(...)` with `ss_trigger`/`ss_protection` computed from the same B33 inputs as today; trigger `position <= s`; the semáforo's PEDIR_PRONTO band uses `s/d̄` days. Everything else depends on data (CR22): layer/pallet rounding only where E06 quantities exist; MOV top-up only where `suppliers.min_order_value > 0`; the order-day hold and `W` only where the supplier has `order_weekdays`; `rounding_mode` defaults to `up` (= today).

**Golden (named; GC8 protocol with seeds first).** Seeds: `SUP-CAL` (order days Mon+Thu, two SKUs, one with a shortage before the next order day), `SUP-MOV` (`min_order_value 5000`, three lines), `LAYER-SKU` (E06 `layer_qty 120`, pack 12), `TOL-SKU` (a supplier-level user rule `rounding_mode tolerance`), plus existing rows as controls.
- **(1) The s<S policy change, all five fixtures F1–F4 and R1 (CR2).** Rows that have a demand rate: `reorder_point` and `reorder_point_days` now report `s` (lower than today's value, which becomes the new key `order_up_to_qty` = S); rows with `s < position ≤ S` — which today order the small gap — go **PEDIR_PRONTO → OK** with `recommended_qty` x → 0 and `covered_by_incoming` following the signal; rows with `position ≤ s` keep `recommended_qty = S − position` (identical to today's `ROP − position` unless MOQ floors S or rounding applies); SOBRESTOCK rows do not move. **Why:** ordering about one unit on crossing the reorder point is a known defect (roadmap C2); crossing `s` now orders about `R·d̄`. The commit body lists every moved row with old/new `reorder_point`, `signal`, `recommended_qty`.
- **(2)** `SUP-CAL` rows: new keys `next_order_date`, `urgent_exception`, `order_day_blocked`; the default plan moves the held line to `held`. **(3)** `SUP-MOV` plan lines: top-up units and `mov_met`. **(4)** `LAYER-SKU` and `TOL-SKU`: `recommended_qty` rounding. **(5)** New keys `ordering_policy`, `reorder_trigger_qty`, `order_up_to_qty`. And the derived recommendation, briefing, plan and optimizer entries of the same SKUs. Nothing else moves.

- [ ] **1. Failing tests:** `test_every_tenant_defaults_to_sS`, `test_sS_orders_batch_when_crossing` (d̄ 10, L 7, R 7, `ss_trigger 40`, `ss_protection 50` → s 110, S 190: position 110 gives 80, rounded to **96** with case 24), `test_position_above_s_orders_nothing` (position 111 → 0, signal OK), `test_semaforo_reorder_point_is_s`, `test_overstock_threshold_stays_on_S`, `test_explicit_base_stock_rule_reproduces_todays_number` (a user rule `ordering_policy = base_stock` gives `max(0, S − position)`), `test_switch_rule_preview_reports_units_change` (B39 preview: `skus_qty_changed`, `qty_delta_units`), `test_supplier_order_day_sets_next_order_date`, `test_order_day_hold_only_with_weekdays`, `test_urgent_exception_when_shortage_before_next_order_day`, `test_mov_topup_in_default_draft`, `test_mov_topup_only_when_supplier_has_mov`, `test_rounding_tolerance_in_status`, `test_layer_rounding_only_with_e06_layer_qty` (raw 205 → 216), `test_up_mode_equals_wave_b_calc_recommended` (property), `test_ordering_rule_change_makes_status_stale`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_phased.py tests/test_ordering_adapter.py tests/test_purchase_plan*.py tests/test_optimizer_agrees_with_the_semaforo.py tests/test_planning_rules_api.py` + `ForecastingCore/tests/test_policy_signal.py` + `TSC` + I18N → PASS. RESP-SCREENS: `inventario,compras`.
- [ ] **5. Commit** `feat(planning): s<S ordering for every tenant, order calendar, minimum order value and rounding modes`.

## Task C42a: C-int 3b: containers, same-origin consolidation, storage capacity, store pack rounding

**Effort:** L · **Cost:** C1 (+ C2 in the plan) · **Goal:** the default draft and the constrained plan use container terms and truck capacity; same-origin orders can share a container; suggested receipts are checked against storage capacity per temperature class; transfers to stores round to the store's inner pack (DIS-04, CORE-34, RET-09; Wave D's CORE-34 and RET-09 rows point here).

**Files:** Modify `backend/inventory/optimizer_service.py` (passes `container_types`/`fill_target` to C23's `SupplierTerms`; when a location has `locations.capacity_by_class` it passes the **free inbound m³ per class** for the arrival week as an optional constraint, reason `storage_capacity` with `qty_before_capacity` in "Ver por qué"), `backend/inventory/purchase_plan_service.py` (default draft: **truck capacity** — the per-supplier `capacity_volume/capacity_weight` is applied to the default suggestion (roadmap C2): lines are trimmed by lowest priority (highest days of cover first) to capacity, trimmed lines listed as `deferred_for_capacity`; **container proposals** per supplier and per origin group from C23 `plan_by_origin`; **storage projection**: weekly closing m³ of suggested receipts (`qty × items.unit_volume_m3`) against `locations.capacity_by_class[items.temp_class]` using C04 `space_projection`, overflow week and m³ excess), `backend/inventory/service.py` (`_network_transfer_pass`: `supply_type = 'transfer'` lines to stores round to the E02 `kind = 'inner'` quantity (fallback: case), DSD lines round to case; reason in "Ver por qué"; applies only where the item has an inner/case UoM), `Frontend/src/components/compras/StorageProjection.tsx` (weekly bars in a `ChartFrame` per class with the overflow week flagged, GC19), `api.ts`, `translations.ts` (`storage.overflow` "Excede la bodega en {amount} m³ la semana {week}", `why.storageCapacity`, `why.storePack` es/en/pt). Test `backend/tests/test_status_containers_capacity.py`.

**Golden (named seeds):** `SUP-TRK` (supplier capacity 30 m³, lines total 38 m³), `LOC-CAP` (a cold-room location with `capacity_by_class {cold: 100}` and incoming suggestions that overflow in week 2), `STORE-INNER` (a store row with a transfer need of 20 and E02 inner 6), `SUP-ORIG1/2` (two suppliers, origin Shenzhen). Identical except: `SUP-TRK` plan lines (`deferred_for_capacity`), `LOC-CAP` plan/optimizer entries (`storage_capacity` reason, new `storage_projection`), `STORE-INNER` transfer quantity 20 → **24** (inner 6, DSD case 24 also 24), the new `consolidation` proposal for `SUP-ORIG1/2`; all of them apply only where the data exists (CR22). And the derived recommendation, briefing, plan and optimizer entries of the same SKUs.

- [ ] **1. Failing tests:** `test_container_terms_reach_milp`, `test_truck_capacity_applied_to_default_draft` (38 m³ of lines for a 30 m³ truck: lines trimmed to ≤ 30, trimmed units listed), `test_no_capacity_configured_no_change`, `test_space_projection_flags_overflow_week` (capacity 100, opening 60, receipts `[30,40,0]`, outflow `[10,10,10]` → closings 80, 110 (overflow 10), 100), `test_optimizer_respects_storage_capacity_when_set` (and carries `qty_before_capacity`), `test_no_capacity_data_no_constraint`, `test_transfer_rounds_to_inner_6` (need 20 → 24), `test_inner_missing_falls_back_to_case` (case 24 → 24), `test_dsd_rounds_to_case`, `test_same_origin_consolidation_shown_in_plan` (the C23 example: separate `4,000`, shared `3,200`).
- [ ] **2-3.** FAIL; implement (GC8 protocol). **4. Run** + `GOLD` + `tests/test_status_ordering.py tests/test_containers.py tests/test_purchase_plan*.py tests/test_optimizer_*.py` + `TSC` + I18N → PASS. RESP-SCREENS: `compras`.
- [ ] **5. Commit** `feat(planning): containers, truck and storage capacity, same-origin consolidation and store pack rounding in the plan`.

## Task C43: C-int 4: store σ, network rollup, "Todas" view

**Effort:** M · **Cost:** C1 · **Goal:** small stores get a correct σ and the all-locations view no longer hides a store stockout (RET-01, CORE-26 view, CR6).

**Files:** Modify `backend/inventory/service.py` (per-warehouse path: where a pooled SKU forecast is split by share, `avg_std = store_sigma(pooled, share, own_sigma, n_obs).value` instead of `avg_std *= share`; where per-store series exist (C27) their own values are used as today), `backend/inventory/status_snapshot.py` (`refresh` writes `location_alerts` into the aggregate row from the per-warehouse rows of the same generation), `api.ts`, the inventory status table (badge "1 tienda sin stock" in the Todas view; GC19, es/en/pt `status.locationAlert`). Test `backend/tests/test_status_stores.py`.

**Golden (the σ bug, a fix for all tenants, CR6; the seeded `STORE-SHARE` rows with `0 < demand_share < 1` already exist in F2/R1, GC8 step 1 re-captures them first):** `status_by_warehouse` rows with `0 < demand_share < 1` may change `safety_stock`, `reorder_point`, `reorder_point_days`, `recommended_qty`, `signal` and gain `sigma_method`, `sigma_used`; aggregate rows gain only `location_alerts`; every other field identical. The commit body lists the rows and the old/new σ. And the derived recommendation, briefing, plan and optimizer entries of the same SKUs.

- [ ] **1. Failing tests:** `test_small_store_ss_within_10pct_of_hand_calc` (σ_d 30, share 0.1, L+R 14, z 1.645 gives `1.645·30·√0.1·√14 = 58.4`), `test_single_warehouse_unchanged`, `test_mean_demand_still_sums_to_aggregate`, `test_all_view_flags_hidden_store_stockout`, `test_all_ok_no_alert`, `test_location_scoped_user_reads_own_rows`, `test_snapshot_carries_location_alerts`, `test_per_store_series_used_as_is`.
- [ ] **2-3.** FAIL; implement. **4. Run** + `GOLD` + `tests/test_status_locations.py tests/test_status_snapshot.py` + `TSC` + I18N → PASS. RESP-SCREENS: `inventario`.
- [ ] **5. Commit** `fix(planning): store safety stock from sqrt-scaled sigma and network rollup of location alerts`.

## Task C44: C-int 5: purchase units, catch weight, MRSL, launch date, interchange and per-customer availability

**Effort:** M · **Cost:** C1 · **Goal:** suggestions come in the unit the supplier sells, catch-weight items order in pieces, MRSL caps overbuying and each strict customer's availability is netted, interchangeable items share availability, and a future launch date delays demand (CORE-12, 13, 15, 19, DIS-10, CORE-18).

**Files:** Modify `backend/inventory/purchase_plan_service.py` and `backend/inventory/service.py` (`to_purchase_qty` gives `purchase_uom`, `purchase_qty`, `stock_qty_actual`; catch weight gives `catch_pieces`, `catch_avg_weight`, `catch_weight_source` via `pieces_for_kg`; MRSL: for each customer with MRSL > 0 and at least 20 % of the item's demand, `Q ≤ purchase_cap_mrsl(arrival_remaining, mrsl, customer_daily)/customer_share`, applied with the shelf-life `apply_cap` semantics, new reason `mrsl`; **per-customer availability (CORE-15):** each MRSL customer's committed lines are netted against `sellable_by_customer` (C36) and the row gains `mrsl_shortfall_by_customer {customer: units}` ("a lot with 30 d left counts 0 for SUPER-A orders"); **interchange (DIS-10, CORE-18):** the row gains `interchange_available` = the pooled stock of its group (`item_supersessions.type = 'interchange'` through C13 `interchange_groups`/`pooled_availability`), shown in "Ver por qué"; `items.launch_date` in the future masks the phased daily forecast before launch), `api.ts`, "Ver por qué" (es/en/pt `why.mrsl`, `why.interchange`, `why.launch`). Test `backend/tests/test_status_units.py`.

**Golden (named seeds, applying only where the data exists, CR22):** `UNIT-CAJA` (E06 `purchase_uom caja`, factor 12), `CATCH-JAMON` (catch-weight item, 20 receipts), `MRSL-SUPER-A` (customers SUPER-A MRSL 45 d with 20 of 40 units/day, TIENDA-B MRSL 15 d; shelf 75, arrival with 70 d left), `LAUNCH-30` (launch date +30 d, stock 0), `INTERCHANGE-ABC` (group A/B/C with stock 3/0/7). Rows moved: `MRSL-SUPER-A` (`recommended_qty` capped, reason `mrsl`, `mrsl_cap`, `mrsl_shortfall_by_customer`), `LAUNCH-30` (`recommended_qty`, `signal` before the launch), and new keys only for the others (`purchase_uom`, `purchase_qty`, `stock_qty_actual`, `catch_*`, `launch_date`, `interchange_available`). And the derived recommendation, briefing, plan and optimizer entries of the same SKUs.

- [ ] **1. Failing tests:** `test_purchase_qty_in_cajas` (84 gives 7), `test_catch_weight_pieces` (100 kg at 4.62 gives 22), `test_mrsl_caps_order_for_strict_customer` (shelf 75, arrives with 70, MRSL 45, customer 10/day of 20 gives cap 250 and `Q ≤ 500`), `test_mrsl_blocks_moq_reports_reason`, `test_per_customer_shortfall_netted_against_sellable` (SUPER-A committed 40, sellable for SUPER-A 0 → shortfall 40; TIENDA-B 0), `test_interchange_group_pooled_availability` (3 + 0 + 7 = 10 shown on each member), `test_future_launch_delays_demand` (launch +30 d, stock 0: no signal before; quantity covers the window after launch), `test_items_without_attributes_unchanged`.
- [ ] **2-3.** FAIL; implement (GC8 protocol). **4. Run** + `GOLD` + `tests/test_item_units.py tests/test_shelf_life*.py tests/test_allocation_tiers.py` + `TSC` + I18N → PASS. RESP-SCREENS: `inventario,compras`.
- [ ] **5. Commit** `feat(planning): purchase units, catch weight, MRSL, launch date, interchange and per-customer availability in the status`.

## Task C45: C-int 6: policy-change notice, new-tenant markers, golden F5

**Effort:** M · **Cost:** C0 · **Goal:** every existing tenant sees a one-time in-app notice that the ordering policy changed, with its own "Ver por qué" example (CR2 reversed); tenants created after this task are marked as starting on the new policy; and the whole of Wave C has a golden fixture.

**Files:** `backend/planning/notices_migrations.py` (C45 is its only writer: `tenant_notices(tenant_id, code, user_id, dismissed_at, PRIMARY KEY (tenant_id, code, user_id))`); Create `backend/planning/notices.py` (`pending_notices(tenant_id, user_id)`: the code `ordering_policy_changed` is pending for a tenant whose `tenants.settings.policy_epoch` is absent (every tenant that existed before this task) until the user dismisses it; payload `{code, example}` where `example` is the tenant's own first row with `s < position ≤ S` (`sku`, `position`, `s`, `S`, `old_qty`, `new_qty = 0`) or, if none, a row at `s` showing `S − s`), `backend/api/v1/notices.py` (tag `planning-notices`, EXPOSED: `GET /planning/notices`, `POST /planning/notices/{code}/dismiss` (any authenticated user, per user)), `Frontend/src/components/notices/PolicyChangeNotice.tsx` (banner on /inventario and /compras with "Ver por qué" opening a `Dialog` with the before/after example, GC19; es "Cambió la política de pedido: ahora se pide cuando la posición baja al punto de pedido s y se completa hasta S. Antes se pedía poco a poco al cruzar S. Ver por qué", en and pt equivalents under `notice.orderingPolicyChanged.*`); Modify the tenant creation path (`backend/tenants/` creation hook: `tenants.settings.policy_epoch = 'wave_c'`; no `planning_rules` row is needed because `sS` is the system default); Create `backend/tests/golden/data/F5_wave_c.json` and extend `backend/tests/golden/fixtures.py`/`capture.py` with `F5_wave_c` (a tenant created through the hook: late receipt, consuming commitment, alternate supplier, sS crossing, MOV supplier, tolerance rounding, store with share 0.1 and a hidden store stockout, catch weight, MRSL, a promo-aware winner, storage capacity, interchange group); `ALLOWED_NEW_FIELDS.json` consolidated; Modify `backend/main.py`, `public_surface.py`, `api.ts`, `translations.ts`. Test `backend/tests/test_new_tenant_defaults.py`.

**Golden:** F1-F4 and R1 identical to the state after C44 (**C45 moves no number**; every number was named by its own task); F5 is a new file (the commit states its row counts and "new fixture").

- [ ] **1. Failing tests:** `test_existing_tenant_sees_the_notice_until_dismissed`, `test_dismiss_is_per_user_and_idempotent` (permission pair: unauthenticated 401; any role may dismiss its own), `test_new_tenant_has_epoch_and_no_notice`, `test_notice_example_uses_the_tenants_own_row`, `test_notice_without_qualifying_row_shows_s_to_S`, `test_admin_can_switch_to_base_stock_rule`, `test_existing_tenants_unchanged_by_c45` (F1 golden), `test_golden_matches[F5_wave_c]`, `test_f5_covers_every_wave_c_row_key`, `test_notice_labels_in_three_languages`.
- [ ] **2-3.** FAIL; implement; run `capture --write` only for the new F5 file. **4. Run** `GOLD` twice + the new tests + `TSC` + I18N → PASS. RESP-SCREENS: `inventario,compras`.
- [ ] **5. Commit** `feat(planning): one-time ordering-policy notice, new-tenant epoch and golden F5`.

# CLOSE

## Task C46: Wave C close

**Lane:** none · **Effort:** M · **Goal:** the integration branch is green end to end (the only place the full suites run).

- [ ] **1.** `python scripts/run_tests.py` on `feat/supply-chain-qw` (no dev server running) → PASS; the full engine suite (`ET` without file filter); `GOLD` → PASS; `slow` tests (`-m slow`) → PASS; list in the report every key added to `ALLOWED_NEW_FIELDS.json` by Wave C and every golden rewrite with its task; `git log --format='%H %B' -- backend/tests/golden/data` shows a `Golden:` line in every Wave C commit that touched golden data and a preceding `test(golden): seed rows for <task>` commit whose diff is new rows only (else FAIL and name the commit); every Golden line ends with the "derived recommendation, briefing, plan and optimizer entries" clause; the Wave C backfills (`customer_service_metrics`) reach `done` on a copy of the demo tenants; I18N (all three scripts) passes on the whole catalogue.
- [ ] **2.** Regenerate `public-api.json`, `mcp-tools.json`; staleness tests pass. Add assistant operations for the new read routes (`/planning/sourcing`, `/planning/service-matrix`, `/customers`, `/planning/container-types`, `/inventory/lots/{lot}/recall`, `/planning/notices`) so the assistant never answers without data.
- [ ] **3.** Wave D expectations: for each row Wave D's RD12 / DI-03 assigns to Wave C (CORE-34, RET-09, RET-19, RET-22, DIS-04, DIS-07, DIS-10, DIS-18, CORE-15, CORE-23, CORE-18) run its acceptance example against the integrated code and list the task that delivers it (C42a, C42a, C29, C29, C23+C42a, C29a, C44+C29a, C29a, C44, C26, C35+C44); a missing row fails C46.
- [ ] **4.** Update `CLAUDE.md` "Key Architecture Facts": Wave C files (`forecasting_core/{reconciliation,business/container_plan,policy/{position,sourcing,reorder_policy,demand_pattern,store_sigma,customer_service,returns,class_service,lead_time_route,catch_weight,size_curve,mrsl},features/promo_regressors,data/supersession,pipelines/{reconcile_stores,size_split}}`, `backend/planning/{phased,alternates,ordering,containers,class_service,returns_stats,promo_calendar,size_curves,notices}`, `backend/customers/`) and the rulings that bind future work (CR1, CR2 (s<S for all tenants, S = today's order-up-to level, s the reorder level), CR6, CR10, CR13, CR18, CR22).
- [ ] **5. Commit** `docs: wave C architecture facts and verification`.

## Task C47: Closing stage 1: verification research

**Lane:** none · **Effort:** M · **Goal:** independent agents re-check every Wave C change against the domain and the code; findings become tasks (roadmap "Closing stages", step 1).

- [ ] **0. Traceability (roadmap C6, "the data-ingestion and PO-lifecycle/scale findings of the wave-2 audits").** Build a table from each of those findings to the Wave A/B/C task that absorbed it; every row without a task becomes a C49 task. (This needs the wave-2 audit reports, which are outside this plan's authority list; that is why it is done here and not guessed.)
- [ ] **1.** Spawn independent read-only agents (max 3 at once), each given the code and not this plan's conclusions: (a) ordering and position: (s,S) vs (R,s,S) literature and the average-on-hand check of CR2 (85 / 120 start-of-day), consumption of forecast by orders, rounding and layer rules, MOV top-up, order-calendar semantics; recompute the C01/C03 numbers by hand; (b) forecasting: TSB/ADIDA parameter evidence and a **re-benchmark of ADIDA/IMAPA, which stay `ENGINE_ONLY_MODELS`**, ADI/CV² thresholds, √share σ scaling vs correlated stores, MinT-shrink numerics against the published estimator, promo regressors double counting; (c) customer, UoM and containers: OTIF/fill-rate definitions in competitors, container constants against carrier sheets, MRSL conventions, catch weight, supersession and interchange handling, tier allocation.
- [ ] **2.** Re-run the 2026-12-13 audit scenarios (S1-S5) against the integrated code with real uploads; recompute every number by hand; look for silent failures (rows dropped, defaults presented as data) and for any number that moved without a Golden line.
- [ ] **3.** Output: a findings list with severity, file/line and a proposed test. Each finding that changes behaviour becomes a task in C49.

## Task C48: Closing stage 2: UI distribution analysis

**Lane:** none · **Effort:** M · **Goal:** decide where each Wave C capability lives for the user's ease (roadmap step 2).

- [ ] **1.** Inventory every new or changed screen (supplier ordering settings, container builder and storage projection, PO expected date, customers/service, service matrix, units and catch weight, supersessions, order matrix, lot status and recall panel, policy-change notice, status badges "Llega tarde" / "tienda sin stock", "Supuesto" badges) and where each is mounted today (all placements in C19-C45 are provisional).
- [ ] **2.** Produce an information-architecture proposal with before/after for navigation, screen grouping per profile and role, progressive disclosure, empty states and the implementation-checklist journey; the menu item count must stay identical across profile combinations (B51 rule). Output goes to `docs/plans/` as a dated proposal.
- [ ] **3.** Convert accepted changes into tasks for C49.

## Task C49: Closing stage 3: build what stages 1-2 require

**Lane:** none · **Effort:** M · **Goal:** implement the findings of C47 and the IA changes of C48 with the same SDD loop (implementer, review, merge).

- [ ] **1.** One task per finding or IA change, each with a failing test first, a Golden line (GC8 protocol), focused tests only. Candidate items already known (to be confirmed or dropped by C47/C48): a per-day forecast path instead of the flat rate in the phased projection (a number-moving change, therefore named and seeded per CR22); a group-level MILP container variable for same-origin consolidation if the C23 proposal proves insufficient; **delegating `hierarchy.mint` to `reconciliation.shrunk_covariance`, or fixing its docstring, since its `shrinkage` argument is a no-op and `engine.py:779` calls it**; navigation placement of the new screens; tuning of `PRIOR_K` and `N0` from the audit data; the traceability remainder of C47 step 0.
- [ ] **2.** Re-run `GOLD`; the Golden lines of these tasks are reviewed by the controller.

## Task C50: Closing stage 4: browser test to the maximum

**Lane:** none · **Effort:** L · **Goal:** every screen touched, every profile, every language, real uploads, clean console and network (roadmap step 4; CLAUDE.md and the `running-stockai` skill).

- [ ] **0. Who starts the server.** GC6 forbids implementers from starting dev servers; for this task **the controller starts the stack on the ports the `running-stockai` skill assigns** and hands `SMOKE_BASE` to the tester.
- [ ] **1.** Browser walk at **360, 390, 768, 1024 and 1440 px** (the responsive suite's widths), in `es`, `en` and `pt`, for each profile combination (`distribute`, `retail`, `manufacture`, and one combined): `/inventario` (late-receipt badge, "tienda sin stock" in Todas, "Supuesto" badges, "Ver por qué" for phased netting, s<S, store σ, the **policy-change notice** on an existing tenant and its absence on a new one), `/compras` (alternate-source lines, MOV top-up, next order date, container builder, storage projection, purchase units, catch pieces), PO line expected date edit + history, supplier ordering settings, Configuración › Reglas de planificación (service matrix editor + capital curve, `ordering_policy` switch with preview), customers/service screen, supersession list and a stitched forecast, order matrix grid (sticky size column on phone), item units panel, lot status, lot transfer and recall lookup, `/implementacion` readiness steps; RESP passes for every route in the commit bodies' `RESP-SCREENS` lists.
- [ ] **2.** The audit scenarios end to end with real uploads (E12 with expected dates, E14 customer orders with a credit-hold customer and an online order, E06 alternates, a catch-weight item, a superseded item, an interchange group); console and network clean; the automated suites green once more.
- [ ] **3.** Log defects in `docs/stability.md`; fix blockers via C49-style tasks; the owner deploys once afterwards.

