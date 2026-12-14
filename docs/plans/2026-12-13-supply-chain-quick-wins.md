# Supply-chain audit — quick wins (wave 1)

**Date:** 2026-12-13 · **Owner approval:** "si a todo el plan, debemos incluir todo eso" (2026-12-13).
**Spec:** the audit findings this plan argues from are summarized per task below; full auditor reports live outside the repo
(session scratchpad `audit/`). This plan covers the QUICK-WIN tier plus three small CORE items that fit the same files.
The larger CORE items (purchasing calendar with s<S, time-phased in-transit with ETA, promo/price as known-future features,
warehouse roles + DRP, per-store forecasting + reconciliation, flow_type, ABC×XYZ service-level rules, business profiles)
get their own plan after the wave-2 research lands.

## Global Constraints (bind every task)

1. Code, comments, identifiers, commit messages and docs in **English**. Every user-visible string goes through the
   Frontend i18n catalogs — read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text. Spanish is the primary UI language.
2. Read `CLAUDE.md` at the repo root first. Respect: no pandas outside `backend/dataframes/`, `backend/utils/temporal_agg.py`,
   `backend/workers/runner.py`; ML/maths in `ForecastingCore`; **never touch `backend-rs/`**; no feature gates; a limit is a number.
3. Work ONLY in your own git worktree created from branch `feat/supply-chain-qw`:
   `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-t<N> -b sc/t<N>-<slug> feat/supply-chain-qw`.
   Never edit the main checkout `C:/Users/Jahir/Documents/forecasting` (it has someone else's uncommitted files) nor another task's worktree.
4. Python: use `C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`. Its `forecasting_core` is an editable
   install pointing at the MAIN checkout, so ALWAYS prefix `PYTHONPATH=<your-worktree>/ForecastingCore;<your-worktree>` (Windows `;`)
   and verify once with `python -c "import forecasting_core;print(forecasting_core.__file__)"` that it resolves inside your worktree.
5. Database for backend tests: Postgres container `faro_db` on `localhost:5544` (user/pass postgres/postgres). **Use your own
   database** so migrations from different tasks never collide: `docker exec faro_db psql -U postgres -c "CREATE DATABASE forecasting_t<N>"`
   (ignore "already exists"), then run tests with `DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_t<N>`.
   Confirm that the backend config honours the env var over `backend/.env` before trusting results. An empty DB self-bootstraps.
6. Do not start dev servers (ports 8010/8011/5000 are shared and `run_tests.py` refuses to run while one listens).
   Run targeted test files for what you touch, plus the full engine suite (`ForecastingCore/tests`, pure Python) when you touch
   `ForecastingCore`, plus `npx tsc --noEmit` in `Frontend/` when you touch the frontend (node_modules exist only in the main
   checkout: run `npx tsc --noEmit -p <worktree>/Frontend/tsconfig.json` from the main checkout's Frontend dir if needed, or
   create a junction `Frontend/node_modules` → main checkout's `Frontend/node_modules` inside your worktree; never `npm install`).
7. TDD: write the failing test first for every behaviour change; the audit scenarios named in each task MUST become tests.
8. Changes to numbers a customer sees must carry provenance in "Ver por qué" when the codebase already has a provenance mechanism
   for that value (look for `*_source` / `source` fields next to lead time, MOQ, review period).
9. Commits: conventional style used in this repo (`fix(planning): …`, `feat(inventory): …`), small and focused, each ending with
   ```
   Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
   ```
   Commit on your task branch only. No push, no merge.
10. Nothing in this plan is a paywall or a plan comparison; nothing adds a column to core tables on behalf of an optional module.

---

## Task 1: Inventory position drives the signal; lead-time uncertainty stops being a silent default

**Findings:** `backend/inventory/service.py:2869` and `:3616` compute `coverage_days = current_stock / avg_daily_eff` and feed it
to `_calc_signal` (`:2912`), so SKUs already covered by an open PO stay PEDIR_YA/PEDIR_PRONTO and reach the 8:00 email
(`:5927`, `notifications/email.py:571-581`), the morning briefing (`:5566`) and the `stockout.imminent` webhook (`:5934`).
`suppliers.lead_time_std INT NOT NULL DEFAULT 3` (`backend/db/migrations.py:485`) plus the form pre-fill `'3'`
(`Frontend/src/app/proveedores/page.tsx:188`) inject σ_L = 3 days nobody declared (S2: SS 34 → 104); a supplier name that differs
in case/accents/spaces from the stock row's free-text supplier silently gives σ_L = 0 (lookup by `LOWER(name)`).
The forecast panel (`Frontend/src/components/forecast/InventoryPanel.tsx:46-47`) shows SS/ROP from the engine's
`InventoryAdvisor` (z·σ·√L, L default 7) — a second, different number for the same SKU.

**Required behaviour:**
1. Signal on inventory position, aggregate and per-warehouse paths:
   `position_qty = current_stock + incoming_eligible`, `position_coverage_days = position_qty / avg_daily_eff`, and
   `_calc_signal` receives the position coverage. `incoming_eligible` = the same incoming quantity `_calc_recommended` already
   subtracts, restricted to lines whose expected arrival is within the protection interval P = L + R from today
   (expected arrival = PO date + the supplier lead time used for that SKU, or the line's own expected date if the schema has one).
   A PO expected beyond P does not suppress the alert.
   **Ruling:** committed demand stays as the existing extra rate for now (subtracting it from position is a later CORE item).
2. Keep the physical `coverage_days` field unchanged for display; add `position_qty`, `position_coverage_days` and
   `covered_by_incoming: bool` (true when physical coverage alone would give PEDIR_YA/PEDIR_PRONTO but position does not)
   to the inventory status rows (aggregate + per-warehouse) and to the API schema/TS types.
3. Email, briefing, KPIs and the `stockout.imminent` webhook use the position-based signal. A `covered_by_incoming` row is
   never listed as critical/warning; /compras shows it with its existing "Cubierto por lo que ya viene en camino" treatment.
4. `suppliers.lead_time_std`: migration to `NUMERIC NULL DEFAULT NULL`; existing rows equal to exactly 3 become NULL
   (**Ruling:** 3 was the column default and the form pre-fill, so a stored 3 is almost always an undeclared default; cost if wrong:
   a supplier who really declared 3 days falls back to the assumption below until 3 receptions are learned).
   Form: empty field allowed (no pre-fill), decimals allowed.
5. σ_L resolution cascade becomes: learned from receptions (unchanged) > declared on supplier > **assumed `DEFAULT_LEAD_TIME_CV = 0.2` × L**
   (new constant in `backend/inventory/defaults.py`) with provenance `default`, surfaced wherever lead-time provenance is already shown.
   No supplier at all for the SKU also uses the assumption (not 0).
6. Supplier matching for σ_L, learned lead time, review period and every other stock-row → supplier lookup in this service:
   normalise both sides (trim, collapse whitespace, casefold, strip accents). One helper, reused.
7. Forecast panel: show the live semáforo SS/ROP for the SKU (from the existing inventory status data or a light endpoint that
   returns them from `get_inventory_status`) instead of the engine's `InventoryAdvisor` numbers; if live numbers are unavailable,
   show nothing rather than a different formula.

**Tests that must exist (backend):** S3 — stock 50, ROP≈274–344, open PO of 300 arriving tomorrow ⇒ signal OK (not PEDIR_*),
`covered_by_incoming=True`, not in email/briefing candidates, no webhook; same PO expected at day 60 with P = 12 ⇒ still PEDIR_*.
S2 — fixed 5-day supplier (≥3 receptions) vs 2–12-day supplier ⇒ SS ratio > 3; supplier with NULL std and no receptions ⇒
σ_L = 0.2·L with provenance `default`. Name variants "Distribuidora Pérez ", "distribuidora perez" match.

## Task 2: Purchase-rule rounding you can trust

**Findings:** `_calc_recommended` (`backend/inventory/service.py:1849-1878`) applies `math.ceil(raw)` in the MOQ branch before
case rounding, defeating the `1e-9` epsilon: need `0.1*3*160 = 48.00000000000001` with case 24 ⇒ 72 instead of 48. In the aggregate
view `case_pack` is read only from the representative row (`_aggregate_stock_rows_by_sku`, `:2432-2443`), while `shelf_life_days`
has a fallback (`:2441`) and `purchase_plan_service._product_attributes` (`:63-78`) searches other rows ⇒ panel 37 vs plan 48.
`optimizer_service.py:853-873` ignores `case_pack`. `roi_service.log_po_generation` (`:346`) accepts any `final_qty`.
Import aliases (`backend/utils/stock_import.py:90-97`, `bulk_import.py`) miss "caja master/máster", "empaque", "múltiplo".

**Required behaviour:**
1. Round `raw` to 6 decimals before any `ceil` (MOQ branch and case branch); one helper; test 48.00000000000001→48 with case 24.
2. `case_pack` fallback across the SKU's rows in `_aggregate_stock_rows_by_sku`, same rule as `shelf_life_days`; panel and
   constrained plan must agree (test).
3. Aliases for case pack (accent/case-insensitive, both import paths): `caja master`, `caja maestra`, `empaque`, `empaque master`,
   `multiplo`, `multiplo de compra`, `unidades por caja`, `unidades por fardo`, `unidades por bulto`, `case pack`, `pack size`, `inner pack`.
   Check the alias does not collide with existing ones (e.g. "pack" alone stays unmapped if it collides).
4. `/optimize` (`optimizer_service.py`) respects `case_pack` as integer multiples (after the MOQ floor), consistent with the MILP
   in `ForecastingCore/forecasting_core/business/purchase_constraints.py`.
5. `log_po_generation` returns non-blocking `warnings` (list of codes `below_moq`, `not_case_multiple`) when the final quantity breaks
   the SKU's rules; the /compras UI shows them next to the line (i18n). Never blocks the PO.

**Tests:** S4 table — need 37/case 24/MOQ 1 ⇒ 48; no case ⇒ 37; MOQ 100 + case 24 ⇒ 120; MOQ 50 + case 24 ⇒ 72; need 0 ⇒ 0;
float-noise case ⇒ 48; aggregate view picks case from a non-representative row; optimizer returns a multiple of the case.

## Task 3: Demand cleaning that does not bias the forecast

**Findings (ForecastingCore + runner):**
- Sparse exports (only days with sales): `gap_fill="leave"` default (`backend/workers/runner.py:149`) ⇒ a slow SKU exported without
  zero rows gets `zero_ratio=0`, is routed as seasonal, never gets Croston, and lags are measured in rows.
- `clean_history` always clips IQR×3 (`ForecastingCore/forecasting_core/pipelines/pipeline.py:137`) even when the user chose
  "outliers_leave" in the gate (`runner.py:1994-2010`); the clip ignores `promo=1` rows (`validation/auto_correct.py:139-173`).
- No stockout detection without an inventory column/snapshots (`data/censoring.py` only fires on `inventory<=0`): S1 shows −52 %.
- `evaluate_all` never receives `business.stockout_cost_multiplier` (always 3.0, `evaluation/metrics.py:107`).
- `wape`/`mape` divide by `eps=1e-8` (`metrics.py:29,37`) ⇒ 4.9e9 shown raw in `Frontend/src/components/forecast/MetricsTable.tsx:140`.

**Required behaviour:**
1. Daily (and weekly) datasets: reindex each SKU (per group key) to a complete calendar from its first observation to the
   dataset's last date, filling missing demand with 0, only for dates that exist in the dataset's global calendar
   (i.e. some SKU has a row that day) — **Ruling:** a date absent for every SKU is a closed day/unknown, not a zero.
   Other columns: inventory forward-filled only if the source had inventory; promo/price left empty. Gate/result notice tells
   the user how many zero rows were added (i18n). Make it the default; the gate can still offer "leave".
2. `clean_history` respects the user's outlier choice; the IQR clip never alters rows flagged `promo=1`.
3. Stockout suspicion without stock data: for a SKU with no usable inventory, a run of k ≥ 3 consecutive zeros in a SKU whose
   zero probability outside the run p0 satisfies p0^k < 0.01 (p0 estimated from the SKU's own non-run history with a +1/n floor)
   is flagged as a suspected stockout; flagged rows are imputed with the existing `censoring.py` method (same level × weekday
   shape, same MAX_LIFT cap) and reported via the gate/result notice with the count of SKUs and days. Runs at the start of a
   series (before first sale) are not stockouts. Cheap O(n) per SKU.
4. Pass `stockout_cost_multiplier` through to `evaluate_all` and every caller.
5. Metrics: when the denominator (sum of |actual|) is below 1e-9 the metric is `None`/NaN, not 1e9; champion selection treats
   it as missing, not as worst/best; `MetricsTable` renders "—" for null or ≥ 1e6 (matching `backend/sessions/service.py:89`).

**Tests (engine, executed through `ForecastEngine`/`Pipeline` like the auditor did):** S1 — 84 days Poisson(50) with 10 zeros near
the origin and NO stock column ⇒ champion 14-day mean within ±12 % of 50 across 3 seeds; S1 with stock column unchanged
(still ±8 %); sparse export of an intermittent SKU ⇒ classified intermittent and routed to Croston; S5 — promo weekend ×4
flagged ⇒ rows untouched by IQR clip; "outliers_leave" ⇒ no clip; a fold with zero actuals ⇒ WAPE None, not 1e9.

## Task 4: Bullwhip guards

**Findings:**
- `backend/datasources/sales_suggest.py:56` `_SALE_TYPES` includes "salida","salidas","issue","despacho","egreso": a CEDIS kardex's
  dispatches are filtered in as sales. Guided upload maps "despachos" (`ForecastingCore/forecasting_core/data/guidance.py:82,756-763`)
  and "pedidos" (`data/profiler.py:172`) to demand without asking.
- ETS `trend="add"` without `damped_trend` (`ForecastingCore/forecasting_core/models/ets.py:26,58`): after a 2–3× forward-buy spike it
  projects +85 %…+178 % flat.
- `get_demand_spikes` (`backend/inventory/service.py:5103-5170`) fires on pure noise (+25…46 %) and on weekly batches (+400…900 %).
- Consensus caps `MIN_BP=-10_000`, `MAX_BP=100_000` (`backend/consensus/service.py:39-40,157`).
- `WalkForwardSplitter.split` (`ForecastingCore/forecasting_core/training/trainer.py:115-130`) never validates the last ~22–38 days.

**Required behaviour:**
1. Remove dispatch/issue/egress types from `_SALE_TYPES`; when a kardex has them and no sale types, the suggestion says so
   explicitly (i18n) and asks the user to confirm before using dispatches as demand (no silent choice).
2. Guided mapping: candidates named like despacho/despachos/salidas/pedidos/orders/shipments are never auto-selected as demand
   when they are the only candidate; the guidance produces a question ("¿Son ventas al cliente final o despachos/pedidos a
   tiendas/clientes?") following the existing question mechanism in `guidance.py`.
3. ETS with `damped_trend=True` whenever trend is additive (both fit paths).
4. `get_demand_spikes`: a spike requires (a) the 7-day mean of the forecast curve in the window to exceed the lead-time mean by
   ≥ 25 %, (b) the excess to exceed 2·σ of the daily forecast error when σ is available, and (c) no weekly periodic pattern
   (if the curve's 7-lag autocorrelation ≥ 0.6, it is a cycle, not a spike). Keep the response shape.
5. Consensus default caps ±50 % (`MIN_BP=-5_000`, `MAX_BP=5_000`), still overridable where the code already allows a tenant override.
6. Walk-forward validation: the last fold must end at the last observation (anchor folds from the end of history).
   Keep the number of splits and horizon semantics; update tests that assumed the old anchoring.
7. Event × adjustment stacking (`backend/inventory/service.py:2858`): when a manual adjustment with reason "promotion" overlaps a
   declared promotion/event for the same SKU and dates, apply the larger multiplier, not the product (extend the guard at
   `backend/inventory/forecast_adjustment_service.py:296`).

**Tests:** sell-in weekly-batch synthetic (Poisson(10) summed weekly on Mondays) ⇒ no `upcoming_spike`; flat Poisson(10) noise ⇒ no
spike for L in {3,8,10,15}; a real sustained +60 % step ⇒ spike; ETS after a 2× last-two-weeks spike ⇒ 28-day mean ≤ +40 % over base;
consensus +80 % override clamped to +50 %; WFV last fold ends at the last date; kardex with only "despacho" ⇒ not auto-used.

## Task 5: Documentation and learning content match the code

**Findings:** commit `2f153dab` (2026-12-07) changed four purchasing rules (default review period R = 7 days, case-pack rounding in
the main recommendation, min stock as a floor on the safety buffer, weighted learned lead time) and no content was updated.
Discrepancies (doc → code), all verified by executing `backend/inventory/service.py` functions:
- `Frontend/src/i18n/docs/concepts.ts:72,76` (→ `docs/manual/content.json:860,873` + public manual PDF), `Frontend/src/i18n/learning/es/concepts.ts:26`,
  `labs/concepts.ts:579`: "empty order frequency counts as zero" — code: 7 days default (`service.py:2140-2148`, `defaults.py:55`).
- `learning/es/inventory.ts:136-153` example ROP 139.11/393.10, order 194 — code: 199.15/451.59, order 252.
- `Frontend/src/components/landing/landingLearn.ts:508-509` + `LearnSims.tsx:254`: ROP = d×L + SS, 10×12+25 = 145 — code d·(L+R)+SS = 215.
- `landing.ts:478-485` thresholds example ROP 20 d / overstock 45 d — code with R=7: 27 d / 54 d.
- `learning/es/inventory.ts:120` coffee ROP 150 / order 60 — code 234 / 144.
- `learning/es/inventory.ts:310`, `ForecastingCore` technical chapter `chapter_inventory.py:52,200`: min stock "stored but not used" — code: floor of the buffer (`service.py:1847`).
- `learning/es/concepts.ts:53,249`, `labs/concepts.ts:603`: case packs only in the constrained plan — code rounds the main recommendation.
- `learning/es/inventory.ts:301-302`: "lots and expiry? No." — code has `lot_service.py`, shelf-life cap.
- `chapter_inventory.py:68,72,78,81,98,154`: ROP "not the trigger", "no review period", SS = z·σ·√L, learned lead time "simple mean", ABC cost 1.0 — all contradicted by code.
- `docs/help/index.html:338` (PEDIR_YA definition — code: coverage < 0.5·L, `service.py:1636`), `:397` (no "bigger buffers under 6 months" rule), `:591` ("quiebres evitados" — product refuses to compute it).
- `landing.ts:281,409,768`, `README.md:11`, `CLAUDE.md` project overview: ARIMA/SARIMAX/LSTM "compete" — UI only sends `global_lgbm, lightgbm, croston, prophet, xgboost, ets` (`Frontend/src/app/ventas/page.tsx:451-455`); the others are API-only.
- `ForecastingCore/README.md:181` Colombia holidays (code default CR, configurable), `:252` + `ForecastingCore/docs/engine.txt:117` service_level = fill rate (code: cycle; fill rate is a backend option `service.py:1911`), `landing.ts:441` short history < 30 (code 20).
- `docs/rust-migration.md:9,18` describes `api-rs` as deployed — retired 2026-12-02 (`docs/informe-2026-12-02.md:62`).
- Not documented anywhere: service level as fill rate (`service.py:1882-1923`), weighted learned lead time (half-life 3 receptions, `lead_time_stats.py:28-50`).

**Required behaviour:**
1. Fix every item above in Spanish AND English content (and any other locale catalog that mirrors it), recomputing every numeric
   example by running the real functions (`_calc_signal`, `_calc_recommended`, `_safety_stock`) — never by hand.
2. Regenerate derived artifacts with the repo's own generators if they exist (`docs/manual/content.json`, manual PDF, technical PDF
   from `chapter_inventory.py`); if a generator needs network/LaTeX you cannot run, update the source and list the artifact as pending.
3. Model claims: say what the app trains by default and that ARIMA/SARIMAX/LSTM/TSB are available via the API.
4. `docs/rust-migration.md`: retirement banner at the top (date, link to `docs/informe-2026-12-02.md`); do not delete history.
5. **Regression guard:** a backend test (picked up by `scripts/run_tests.py`) that imports every numeric example from the learning/landing
   content through a small JSON fixture `backend/tests/fixtures/learning_examples.json` (inputs + published outputs) and asserts the real
   functions reproduce the published numbers within rounding. The content files and the fixture must agree (document in the fixture
   which content line each example backs).
6. **Coordination ruling:** Task 1 makes the purchase signal use inventory position (physical + incoming due within L+R). Write the
   content for that NEW behaviour: "Aprende" `landingLearn.ts:489` ("existencias más lo que viene en camino") becomes correct — keep it and
   make the academy say the same. Do not document Task 2–4 changes beyond what is listed here; a follow-up will.

## Task 6: The profiler never takes a customer column as the series key

**Finding (executed with the real `DataProfiler`):** with columns `fecha, cliente, codigo_producto, cantidad` the proposed
group key is `cliente`; with `codigo_producto` first it is the SKU (`ForecastingCore/forecasting_core/data/profiler.py:792-815`:
"cliente"/"customer" are in the name-hint list and the first match wins). The proposal reaches the upload screen
(`backend/api/v1/configuration.py:216`, `backend/sessions/data_gate.py:109-115`).

**Required behaviour:** columns named like cliente/customer/client/razón social/RUC/NIT/RFC are never proposed as the group
key; when both a customer-like and a product-like column exist, the product column is the key, the customer column is kept as
an attribute (not dropped), and the gate tells the user (i18n). Runs after Task 4 merges (same files).
**Tests:** both column orders ⇒ SKU key; customer column preserved; notice emitted.

## Task 7: Data ingestion stops losing or distorting rows

**Findings (executed):**
- Guided read truncates at `MAX_ROWS = 400_000` silently (`ForecastingCore/forecasting_core/data/guidance_io.py:20,89,118`,
  `backend/dataframes/guided.py:42-54`; auto-applied `Frontend/src/app/ventas/page.tsx:1088`; `rows_in` recorded after
  truncation `backend/guided/service.py:176-177`): 1.34 M rows → 937,624 lost, verdict "ready".
- Append (UI, inbound email, file drop) keeps the last row per (date, sku[, store]) (`backend/dataframes/sales_merge.py:98-110`):
  invoice lines 5, 2, −1 ⇒ −1; re-sending one day of 3 rows shrinks a 10-row history to 3; `added` can be negative.
- Leading zeros lost in training when the SKU header is not matched by `_CODE_COLUMN` (`data/loader.py:227-229,296-298`):
  "Clave"/"Modelo"/"No. Parte" ⇒ "00123" → 123 ⇒ inventory SIN_DATOS.
- Sales "1.250" read as 1.25 with no question (gate only asks about decimal comma, `data/gate.py:341-363`); stock import already
  has `dot_is_ambiguous` (`backend/utils/stock_import.py:286`).
- Store → warehouse match by `lower().strip()` without accents (`backend/inventory/service.py:3397-3404,3653-3656`);
  warehouses by exact LOWER text (`warehouse_service.py:69-74`).
- Stock import is upsert-only (absent SKUs keep old stock) and duplicate lot rows keep the last (`backend/api/v1/inventory.py:840-845`).

**Required behaviour:**
1. Guided read: if the file exceeds `MAX_ROWS`, block with finding `file_too_long_for_guide` (i18n, says the row count and that the
   file will be processed without the guided preview or must be split) — never apply on a truncated grid; `rows_in` counts the real rows.
2. `merge_sales`: within one incoming file rows with the same key are SUMMED (credit notes included as negatives); an incoming
   date range replaces the stored rows of those keys for that range as a block; stats report rows received, aggregated, replaced,
   added (never negative).
3. The column mapped to SKU (and store/location) is always read as text in every loader path (guided xlsx, CSV, Excel), whatever its header.
4. Gate detector `ambiguous_dot_thousands` for the quantity column mirroring `dot_is_ambiguous`; asks the user; the answer is stored with
   the dataset so recurring loads reuse it.
5. One normalisation helper for names used as join keys (trim, collapse spaces, casefold, strip accents and trailing punctuation like
   "S.A."/"SA") — reuse Task 1's helper if it fits, else extend it — applied to store→warehouse, warehouse lookup and canonical names.
   Unmatched stores in sales produce a visible warning listing them.
6. Stock import options (default shown in the preview, chosen per load): "SKUs ausentes = 0" vs "sin cambio", and "sumar filas
   duplicadas (lotes)" vs "última fila"; the preview says how many rows each option affects.
**Tests:** every finding above becomes a test with the auditor's synthetic case (scripts in the session scratchpad `audit/c-data/`
`t1_formats.py`…`t9_guided_zeros_chain.py`).
Runs after Tasks 1, 3 and 4 merge (shared files: gate.py, loader paths, service.py store mapping).

## Task 8: Purchase-order lifecycle and expiring stock tell the truth

**Findings (executed / read):**
- Stock that expires before it can be sold counts as available: `service.py:2920-2937` recommends from `current_stock` and only
  caps afterwards (`shelf_life_math.py:85-107`). Stock 300 with 250 expiring in 5 days, d=10, L=7, R=7 ⇒ today OK and 0 units;
  with usable stock (100) ⇒ PEDIR_PRONTO and 59.
- POs whose approval was **rejected** still count as incoming (`service.py:623-634` has no `approval_status` filter;
  `po_approval_service.py:579-601` rejecting does not cancel).
- A supplier confirmation with a lower quantity or a declined line does not reduce the pending quantity
  (`po_confirmation_service.py:564-587` uses only `promised_date`; `confirmed_qty` never touches `final_qty`).
- A partially received PO cannot close its balance (`po_cancel_service.py:71-78`); the balance stays incoming until expected
  arrival + L (`service.py:666-668`), and lead time is only learned from complete POs (`reception_service.py:459-475`).
- Over-delivery is rejected without tolerance (`reception_service.py:265-272`).
- `max_skus` counts SKU×warehouse rows (`service.py:429` `COUNT(*) FROM inventory_stock`; `reception_service.py:348-349`):
  5,000 SKUs × 40 stores = 200,000 "SKUs". The ceiling is meant in SKUs.
- Missing indexes: open PO lines (full history scanned by `incoming_split`), `activity_logs(tenant_id, action, resource)`,
  `LOWER(supplier)`/`LOWER(name)` lookups; per-supplier N+1 in `service.py:664` and `reception_service.py:859`.

**Required behaviour:**
1. Usable stock = on hand − units at risk of expiring before sale (existing FEFO maths) drives coverage, signal and quantity when
   lots exist; the expiring units are shown as such ("vence antes de venderse"). The maths lives in `ForecastingCore` per CLAUDE.md
   (move or wrap `shelf_life_math` usage accordingly).
2. `incoming_split` (and Task 1's eligible incoming) excludes rejected approvals and cancelled/declined lines; an accepted lower
   confirmation reduces the pending quantity.
3. "Cerrar saldo" on a partially received PO: the remainder leaves incoming, the line is marked short-closed, and lead time is learned
   from the receptions at close (endpoint + /compras action, i18n, audited).
4. Over-delivery tolerance % per supplier (default 0 = today's behaviour, provenance shown); within tolerance the reception is accepted.
5. `max_skus` counts distinct SKUs (not SKU×location rows) everywhere it is enforced.
6. Add the indexes above (idempotent migration) and batch the per-supplier lookups into one query each.
**Tests:** the expiry scenario above (OK/0 → PEDIR_PRONTO/59); rejected PO not incoming; lower confirmation lowers incoming; close
balance removes remainder and records a lead-time observation; over-delivery 105/100 with 10 % tolerance accepted, with 0 % rejected;
5 SKUs × 3 warehouses count as 5.
Runs after Task 1 merges (same `incoming_split`/signal code).

## Task 9: Forecast adjustments and events cover the same window as the order

**Finding (Task 5 implementer, from the lessons' worked example):** a forecast adjustment or event is blended into the daily
rate over the lead time L only, and that blended rate is then applied over the protection period P = L + R. A +30 % adjustment
on 6 of 15 days adds 106 units while the promotion itself sells 72 extra: the uplift is spread over days it does not cover.

**Required behaviour:** the demand used for SS/ROP/recommended quantity over P is the sum of the daily (adjusted) forecast over
exactly the days of P — adjustments and events count only on the days they cover, once (Task 4's no-double-count rule kept).
The "Ver por qué" breakdown shows base demand over P and the adjustment/event units separately. Lessons, academy examples and
`backend/tests/fixtures/learning_examples.json` updated to the corrected numbers.
**Tests:** +30 % on 6 days of a 15-day P with base 40/day ⇒ extra = 72 exactly; an event outside P adds 0; adjustment and event
on the same day apply once (max rule from Task 4).
Runs after Tasks 1, 4 and 5 merge (same code and fixture).

## Task 10: Forward buying and order batching do not inflate the base forecast

**Finding (Task 4 measurements):** damping the ETS trend does not stop a forward-buy burst from inflating the forecast: after a
2× two-week spike the 28-day forecast mean is +77 % / +158 % / +204 % over base (three seeds; +81/+174/+213 % undamped, and
+77…+102 % with no trend component at all). Task 4's spike alert warns, but the number stays inflated.

**Required behaviour:** a burst detector in `ForecastingCore` (cleaning stage, next to Task 3's stockout pass) flags a run of days
whose level exceeds the robust baseline (median ± k·MAD over the preceding window) and is followed by a trough below baseline
(forward buy / batching pattern: peak then valley that roughly compensates), or a burst coinciding with a price drop when price is
present. Flagged days are winsorised to the baseline for training (the original values kept for display) unless they are flagged
promotion days (Task 3's promo protection — promotions are modelled, not removed). Every adjustment is listed to the user (i18n)
with the option to keep the original values; the choice is stored with the session.
**Tests:** the brief's scenario: ETS after a 2× last-two-weeks spike ⇒ 28-day mean ≤ +40 % over base (three seeds); a real sustained
+60 % step is NOT winsorised (Task 4's step test still passes); a flagged promotion is not touched; a peak followed by a valley is
detected, a peak with no valley at the end of history is flagged but only winsorised when the user confirms or after the valley
appears.
Runs after Tasks 3 and 4 merge (cleaning stage and spike rule).
