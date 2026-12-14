# Responsive and usability wave: StockAI on phone, tablet and desktop. Implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task by task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Date:** 2026-12-14.
**Owner requests:** "ajusta bien el responsive de la app, si necesita cambiar mucho ok pero hazla comoda a mobile y tablets", and later "busca puntos de mejora en la UI en cada pantalla para la facilidad e intuicion del usuario e implementalo".

**Goal:**
- Every logged-in screen works comfortably on a phone (360 to 430 px), a tablet (700 to 1279 px, portrait and landscape) and desktop.
- On every route, at every width, there is no sideways page scroll, no control under 44 px where a thumb has to hit it, and no text under 12 px.
- A first-time buyer, planner or admin can tell within five seconds what each screen is for and what to do next.

**Architecture:**
- **One breakpoint module.** `Frontend/src/lib/breakpoints.ts` defines three tiers: `phone` below 700, `tablet` from 700 to 1279, `desktop` from 1280. `useBreakpoint()` reads the tier.
- **Three shells.**
  - Phone keeps the bottom tab bar and its "Más" sheet.
  - Tablet gets a new collapsible 72 px rail.
  - Desktop keeps the 220 px sidebar.
- **Six shared primitives**, each with a phone, tablet and desktop rendering:
  - `ResponsiveTable`, with column priorities, a sticky first column and phone cards;
  - `Dialog`/`Sheet`, which is centered on tablet and desktop and full height on a phone;
  - `FilterBar`, which is inline on wider screens and a sheet on a phone;
  - `ChartFrame`, with tap tooltips, a 12 px minimum and axis units;
  - `Term`/`HelpTip`/`Tooltip`, opened by tap as well as hover;
  - `StickyActionBar`, extended to tablet.
- **Screens adopt the primitives.** Each screen task builds on those primitives instead of hand-rolling `narrow ? a : b` styles.
- **A browser suite enforces the rules.** `Frontend/tests/responsive.mjs` measures overflow, tap targets, text size, dialogs and covered content on every route at 360, 390, 768, 1024 and 1440.
- **The suite comes first.** It is written in Task 1 against today's app. Its `KNOWN_FAILURES` list must shrink in every task and is empty at the close.

**Tech stack:** Next.js 14 (app router), React 18, TypeScript. The app is styled with inline style objects (8,122 `style={{` occurrences; 0 Tailwind breakpoint classes), plus CSS in `Frontend/src/app/globals.css`. Charts use ECharts and hand-written SVG. Browser tests are Playwright scripts under `Frontend/tests/*.mjs`, run by `Frontend/tests/run_all.mjs`.

**Spec:** `docs/specs/2026-12-14-responsive-mobile-tablet.md`. This plan cites:
- the audit table (§3), root causes R1 to R12 (§4) and usability findings U1 to U40 (§5);
- the IA proposal (§6), the pattern set P1 to P12 (§8) and the per-screen target layouts (§9);
- the acceptance criteria AC1 to AC14 (§10).

**Precondition:** none for the foundations (Tasks 1 to 9). Screen tasks that share files with Wave A (`docs/plans/2026-12-13-supply-chain-quick-wins.md`) or Wave B (`docs/plans/2026-12-14-supply-chain-wave-b.md`) wait for the order in the **Conflicts with Wave A/B** table below.

---

## Global Constraints (bind every task)

1. **Language.**
   - Code, comments, identifiers, test names, commit messages and docs are in **English**.
   - Every user-visible string goes through `Frontend/src/i18n/translations.ts` (English keys, Spanish `es` values, plus `en`). Read `.claude/skills/stockai-i18n/SKILL.md` before touching UI text.
   - Landing copy goes in `Frontend/src/i18n/landing.ts` (both languages or it does not build).
   - Spanish in this plan appears only as proposed labels.
2. **Repository rules.** Read `CLAUDE.md` first. This wave is **frontend only**:
   - No backend, ForecastingCore or `backend-rs/` change.
   - No feature gates and no plan comparison.
   - Nothing hidden from a role that can see it today, unless the task says "moved" and names where it went.
3. **Worktree per task**, created from the integration branch:
   `git -C C:/Users/Jahir/Documents/forecasting worktree add .claude/worktrees/sc-r<NN> -b sc/r<NN>-<slug> feat/supply-chain-qw`.
   Never edit the main checkout or another task's worktree. Inside the worktree, junction `Frontend/node_modules` to the main checkout's (`cmd //c "mklink /J node_modules C:\Users\Jahir\Documents\forecasting\Frontend\node_modules"`). Never run `npm install`. Remove the junction with `cmd //c rmdir Frontend\node_modules` before handing back.
4. **Commands** (Git Bash). Set `WT=C:/Users/Jahir/Documents/forecasting/.claude/worktrees/sc-r<NN>` and `PY=C:/Users/Jahir/Documents/forecasting/backend/.venv/Scripts/python.exe`.
   - **TSC:** from `$WT/Frontend`, run `node node_modules/typescript/bin/tsc --noEmit`.
   - **I18N:** `$PY .claude/skills/stockai-i18n/scripts/check_parity.py` and `check_missing.py`, from `$WT`.
   - **APP** (only tasks that run the browser suite): use your own ports and database, never 8010, 8011, 8002 or 5000. `scripts/run_tests.py` refuses to run while those ports listen, so taking them blocks other agents.
     - Backend on port `81<NN>`: `docker exec faro_db psql -U postgres -c "create database forecasting_r<NN>"`, then `SECRET_KEY=r<NN>-secret-key-0123456789abcdef-xyz FRONTEND_URL=http://localhost:51<NN> TESTING_MODE=true DATABASE_URL=postgresql://postgres:postgres@localhost:5544/forecasting_r<NN> PYTHONPATH="$WT/ForecastingCore;$WT" $PY -m uvicorn backend.main:app --host 127.0.0.1 --port 81<NN>`. There is no `backend/.env` in a worktree, so nothing reaches real SMTP or Twilio.
     - Seed: run `$PY -m backend.scripts.seed_demo` with the same environment and **before** starting the backend. A running backend's worker marks the seed's in-process training jobs "silent" and fails them.
     - Frontend: `BACKEND_URL=http://127.0.0.1:81<NN> node node_modules/next/dist/bin/next build`, then `next start -p 51<NN>`. Under load, `next dev` took about 300 s per route on its first compile; a production build serves every route at once.
     - Stop both servers when done.
   - **RESP:** `SMOKE_BASE=http://localhost:51<NN> node Frontend/tests/responsive.mjs` (after Task 1). Narrow it with `SCREENS=compras,inventario WIDTHS=360,1024`.
5. **Desktop stays put.** At 1440 px a screen looks the same before and after a task, except for changes the task names.
   - Each screen task attaches before and after screenshots at 1440 (`RESP` writes them to `Frontend/e2e-results/responsive/`, which is gitignored) and lists any intended desktop change in the commit body under `Desktop:`.
6. **How to style.**
   - Use the tier from `useBreakpoint()` and the primitives from Tasks 2 to 9. Do not add a new local `narrow ? … : …` style fork when a primitive covers the case.
   - Use CSS classes from the Task 2 block in `globals.css` (media queries) for anything that must be right on the first paint. `useBreakpoint()` returns `desktop` until mount, as `useIsNarrow()` does today.
   - Never write `100vh` for a full-height element. Use `100dvh` with a `100vh` fallback, via `.h-viewport`.
7. **Touch and type.**
   - Phone and tablet: interactive controls are at least 44 by 44 px. Primary actions are 48 px. Text is at least 12 px. Inputs use a 16 px font.
   - Quantity and money inputs use `inputMode="decimal"` or `"numeric"` with `type="text"` and `pattern`, not `type="number"`, for anything the user types on a phone.
   - Nothing is reachable only by hover. Use the Task 8 primitives instead of `title=` for explanations.
8. **Help, confirmation and states.**
   - **Help:** every abbreviation or term in the glossary (SS, ROP, WAPE, MAPE, MOQ, lead time, cobertura, nivel de servicio, OTIF, ABC/XYZ, sesgo) is wrapped in `<Term>` (Task 8) where it first appears on a screen.
   - **Confirmation:** destructive or irreversible actions use `useConfirm({ danger: true })` with the consequence spelled out, or an undo toast. Never use `window.confirm`.
   - **States:** empty states carry a next-step action. Loading uses `LoadingState`/skeletons, and errors use `ErrorState` with retry, all from `components/ui/States.tsx`.
9. **Tests.**
   - TDD for behaviour: the RESP check, or a unit check in plain node for pure helpers (the pattern of `Frontend/tests/voice_*.mjs`), is written and seen failing before the change.
   - A screen task removes its routes from `KNOWN_FAILURES` in `Frontend/tests/responsive.mjs` in the same commit that fixes them. A task may never add an entry.
   - `TSC` and `I18N` pass in every task.
10. **Shared registries.** These are hot files. Edits are **additive** unless the task owns the file: `Frontend/src/i18n/translations.ts`, `Frontend/src/app/globals.css` (only the section a task owns, marked by a `/* ── Responsive: <task> ── */` banner), `Frontend/src/components/layout/navItems.ts` (owned by Task 3, then Task 10), and `Frontend/tests/run_all.mjs`.
   - Value changes to existing translation keys happen **only** in Task 10 (terminology). Other tasks add new keys.
11. **Commits.** Conventional style (`feat(ui): …`, `fix(inventario): …`, `test(responsive): …`), small, each ending with:
    ```
    Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
    ```
    Commit on the task branch only. No push and no merge; the controller merges.
12. **Never edit source files with PowerShell** `Get-Content | Set-Content`. It re-encodes the file and corrupts accents and em dashes. Use the Edit tool.

## Review focus

1. **Desktop regressions while fixing phones.** A primitive that changes 1440 px rendering affects about 60 screens. Task 5 (table) and Task 4 (dialog) must show a 1440 screenshot diff of five representative screens with no pixel change outside the intended one.
2. **First paint on a phone.** `useIsNarrow()` returns `false` on the first render, so every phone currently flashes the desktop layout for one frame. Anything that can be decided by CSS (rail vs bottom bar visibility, card vs table) must use the Task 2 media-query classes, so there is no flash and no layout shift. Test: RESP records CLS during load at 390 px, and it must be below 0.1 (AC12).
3. **Hidden actions.** Column priority hiding on tablet must never hide the column that holds a row's primary action or its status. Every hidden column must stay reachable in the row's detail view. Test: Task 5's unit check plus RESP's "action reachable" probe on /compras, /inventario and /pedidos.
4. **Sticky bars covering content.** A sticky action bar plus the tab bar plus the iOS home indicator must never cover the last row. Test: RESP scrolls each route to the end and asserts that the last focusable element is above the top of the fixed bottom chrome (AC8).
5. **Terminology churn.** Task 10 renames user-facing words, such as "sesión", "corrida" and "actualización", which become "actualización del pronóstico". The voice-mode intents and the help center use the old words. Test: `Frontend/tests/voice_screens.mjs` and `voice_intent.mjs` still pass, `check-docs-links` passes, and the docs search index is regenerated if the generator reads `translations.ts`.

## Execution map

**Lanes:** tasks in one lane never run at the same time. Merge them in the order listed.

| Lane | Hot file(s) | Tasks (order) |
|---|---|---|
| SHELL | `components/layout/{AppShell,Sidebar,TopBar,TopBarOverflowMenu,SectionTabs}.tsx`, `components/mobile/{MobileTabBar,MoreSheet,DesktopOnlyNotice}.tsx`, `contexts/SidebarContext.tsx` | 3 → 10 → 27 |
| NAV | `components/layout/navItems.ts`, `components/command/commands.ts`, `app/configuracion/page.tsx` (hub groups only) | 3 → 10 → 24 |
| CSS | `app/globals.css` | 2 → (each later task appends only its own banner section) |
| I18N-VALUES | value edits in `i18n/translations.ts` | 10 only |
| UI | `components/ui/*`, `components/mobile/*` primitives | 4, 5, 6, 7, 8, 9 run in parallel, one file set each (listed per task); 2 first |
| TEST | `Frontend/tests/responsive.mjs`, `Frontend/tests/lib/responsive_checks.mjs`, `run_all.mjs` | 1 → every screen task edits only `KNOWN_FAILURES` → 27 |

**Dependencies:**

| # | Task | Effort | Depends on |
|---|---|---|---|
| 1 | Responsive browser suite (baseline) | M | — |
| 2 | Breakpoints, tokens, CSS utilities | S | 1 |
| 3 | Shell: phone bar, tablet rail, desktop sidebar, search trigger | L | 2 |
| 4 | `Dialog`/`Sheet` primitive; ConfirmDialog, menus, bell, upgrade, feedback on it | M | 2 |
| 5 | `ResponsiveTable` + `ScrollX` primitive | L | 2 |
| 6 | `FilterBar` primitive | S | 2, 4 |
| 7 | `ChartFrame` + ECharts/SVG responsive helpers | M | 2 |
| 8 | Touch-safe help: `Tooltip`, `HelpTip`, `Term` + glossary | M | 2, 4 |
| 9 | States, confirmation and toasts made consistent (`States.tsx` API, `components/users/*` confirms) | S | 4 |
| 10 | Terminology and IA labels (translation values, nav groups, palette completeness) | M | 3 |
| 11 | /compras | L | 3, 4, 5, 6, 8, 9, 10 + **Wave A T2, T8 merged** |
| 12 | /inventario | L | 3, 4, 5, 6, 8, 9, 10 + **Wave A T1, T2 merged** |
| 13 | /pedidos + `components/po/*` | M | 4, 5, 8, 9, 10 + **Wave A T8 merged** |
| 14 | /pronosticos + `components/forecast/*` | M | 5, 7, 8, 10 + **Wave A T1, T3 merged** |
| 15 | /precision, /historial, /plan-de-demanda | M | 5, 7, 8, 9, 10 |
| 16 | /consenso, /escenarios | M | 5, 7, 8, 9, 10 |
| 17 | /ventas, /archivos, DataTabs | M | 4, 6, 8, 9, 10 + **Wave A T7 merged** |
| 18 | /proveedores, /proveedores/scorecard | M | 4, 5, 8, 9, 10 + **Wave A T1 merged** |
| 19 | /impacto, /aprobaciones, `components/roi/*` | S | 5, 7, 8, 9, 10 |
| 20 | Settings A: /configuracion, /mi-cuenta, /organizacion | M | 4, 8, 9, 10 |
| 21 | Settings B: /usuarios + security split | M | 4, 5, 9, 10 |
| 22 | Settings C: /automatizacion, /api, /actividad, /reportes-programados | M | 4, 5, 9, 10 |
| 23 | Inventory setup: /configurar-inventario, /conteo-fisico, /sincronizacion | M | 4, 5, 8, 9, 10 |
| 24 | IA: Wave A/B features surface ("Puesta en marcha", inventory position, profiles) | S | 10, 11, 12 + **Wave B T9 merged** for the checklist link |
| 25 | /asistente, /mensajes, AlertBell, TourOverlay at every width | S | 3, 4 |
| 26 | Public pages at phone width (landing, /docs, storage notice, auth) | S | 2 |
| 27 | Wave close: suite clean, `DesktopOnlyNotice` retired, docs | S | all |

Tasks 11 to 23, 25 and 26 touch disjoint files and can run in parallel once their dependencies are merged.

### Conflicts with Wave A/B (the controller orders these)

| File(s) | This wave | Wave A (quick wins) | Wave B (foundations) | Order |
|---|---|---|---|---|
| `app/compras/page.tsx`, `HoyMobile.tsx`, `shared.tsx`, `folds.tsx` | 11 | T2 (rounding warnings next to the line), T8 ("Cerrar saldo" action) | T31 (assumption line in PO generation summary) | Wave A T2 → T8 → **R11** → Wave B T31 (T31 re-applies its one line on top of R11's layout) |
| `app/inventario/page.tsx`, `InventoryMobile.tsx` | 12 | T1 (position fields shown in rows), T2 | T31 ("Supuesto" badges and banner) | Wave A T1, T2 → **R12** → Wave B T31 |
| `components/inventory/*` (warehouse screen, import, clear-data) | 12, 23 | — | T15 (warehouses screen: role, parent, calendar) | **R12/R23** never touch the warehouses component; Wave B T15 is free to run in parallel |
| `app/pedidos/*`, `components/po/*` | 13 | T8 (lifecycle copy) | T31 (`/pedidos` assumption badge) | Wave A T8 → **R13** → Wave B T31 |
| `components/forecast/InventoryPanel.tsx`, `MetricsTable.tsx` | 14 | T1 (live SS/ROP), T3 (null metrics "—") | — | Wave A T1, T3 → **R14** |
| `app/ventas/page.tsx` | 17 | T5 (model list copy), T7 (ingestion notices) | — | Wave A T5, T7 → **R17** |
| `app/proveedores/page.tsx` | 18 | T1 (lead-time σ form field) | — | Wave A T1 → **R18** |
| `components/suppliers/*` (scorecard) | 18 | — | T65 (OTIF on scorecard) | **R18** → Wave B T65, or the reverse. Both are additive; the second rebases |
| `app/configuracion/page.tsx` | 10 (hub groups), 20 | — | T9 (link to /implementacion), T39 (mounts PlanningRules) | **R10 → R20** → Wave B T9/T39 add their one row each to the new hub groups |
| `components/layout/navItems.ts`, Sidebar menu order | 3, 10, 24 | — | T51 (menu emphasis per profile) | **R3 → R10 → R24** → Wave B T51 (T51 orders within R10's groups and keeps item count identical) |
| `app/implementacion/page.tsx` (new in Wave B T9) | 24 (entry points only) | — | T9, T31 create it | Wave B T9/T31 build it with the Task 4 to 8 primitives (R-foundations merge first); R24 adds entry points only |
| `i18n/translations.ts` | all (additive), 10 (values) | all (additive) | all (additive) | Additive edits merge in any order; **R10's value changes** go in one commit, and the controller re-runs `I18N` after each merge |
| `Frontend/src/lib/api.ts` | none | T1, T2 | T1, T31, T36 | no conflict |

---

## Task 1: Responsive browser suite (baseline first)

**Lane:** TEST · **Effort:** M · **Spec:** §10 (AC1–AC14), §2 (method).
**Goal:** one command answers "does every screen fit and work by touch at 360, 390, 768, 1024 and 1440?". The first run records today's failures, and from then on the list may only shrink.

**Files:**
- Create `Frontend/tests/responsive.mjs`.
- Create `Frontend/tests/lib/responsive_checks.mjs`, holding the in-page measurement functions, shared with Task 27.
- Modify `Frontend/tests/run_all.mjs`: add `{ name: 'responsive: overflow, touch targets, text, dialogs (5 widths)', … }` after `smoke`.
- Modify `Frontend/package.json`: add `"test:responsive": "node tests/responsive.mjs"`.
- Modify `.gitignore`: add `Frontend/e2e-results/responsive/`, if it is not already covered by `e2e-results`.

**Behaviour:**
1. **Routes.** `ROUTES` lists every authenticated page in spec §3: `/compras`, `/inventario`, `/pedidos`, `/pronosticos`, `/ventas`, `/proveedores`, `/proveedores/scorecard`, `/consenso`, `/escenarios`, `/impacto`, `/precision`, `/configuracion`, `/organizacion`, `/mi-cuenta`, `/aprobaciones`, `/conteo-fisico`, `/asistente`, `/mensajes`, `/usuarios`, `/archivos`, `/historial`, `/configurar-inventario`, `/plan-de-demanda`, `/automatizacion`, `/actividad`, `/reportes-programados`, `/sincronizacion`, `/api`. `PUBLIC_ROUTES` lists `/`, `/precios`, `/login`, `/signup`, `/docs`, `/integraciones`, `/aprende`.
2. **Widths.** 360×740, 390×844 and 768×1024 run with `isMobile` and `hasTouch`. 1024×768 runs with `hasTouch`. 1440×900 runs as desktop. Sign-in uses `harness.mjs login()`, one login per width.
3. **Checks per route and width.** Each check id is used in `KNOWN_FAILURES`.
   - `overflow` (AC1): `documentElement.scrollWidth <= innerWidth` and `.page-content` `scrollWidth <= clientWidth + 1`.
   - `cut` (AC2): no visible element extends past the viewport's left or right edge unless an ancestor is a sanctioned horizontal scroller, marked with `data-scroll-x`, which Task 5 adds.
   - `tap-primary` (AC3): every visible control inside `[data-mobile-tabbar]`, `header`, `[data-sticky-actions]`, `[role=dialog]`, `[data-primary-action]` and the tablet rail `[data-nav-rail]` is at least 44×44 at widths of 1024 and below.
   - `tap-min` (AC4): every visible interactive element is at least 24×24 at widths of 1024 and below, following WCAG 2.5.8. Inline text links inside `p`/`li` are exempt.
   - `text` (AC5): no visible text node computes below 12 px at widths of 1024 and below.
   - `input-zoom` (AC6): inputs, selects and textareas are at least 16 px at phone widths. A `type=number` input has an `inputmode`.
   - `dialog` (AC7): after the route's scripted openers (below), every `[role=dialog]` fits in the viewport (`bottom <= innerHeight`), scrolls internally if its content is taller, and spans the full width at phone widths.
   - `covered` (AC8): scroll `.page-content` to the end. The bottom of the last focusable element must be at or above the top of the highest fixed bottom element (tab bar, sticky bar).
   - `notice` (AC9): `DesktopOnlyNotice` is not rendered.
   - `nav` (AC10): at 360 and 390, `[data-mobile-tabbar]` is visible and the sidebar is absent. At 768 and 1024, `[data-nav-rail]` is visible, between 64 and 80 px wide, and there is no tab bar. At 1440, the sidebar is 220 px wide (48 px when the stored `fp_sidebar_collapsed` is set).
   - `hover-only` (AC11): no interactive element computes `opacity: 0` when not hovered, at widths of 1024 and below.
   - `cls` (AC12): a `PerformanceObserver('layout-shift')` sum below 0.1 from navigation to settle, at 390.
4. **Scripted openers.** These are read-only; nothing is submitted.
   - Más sheet on /compras (phone).
   - The overflow `⋯` menu and the bell (phone and tablet).
   - First row detail on /inventario, /pedidos and /pronosticos.
   - "Nueva orden" on /pedidos.
   - "Agregar proveedor" on /proveedores.
   - "Invitar" on /usuarios.
   - The tour on /compras.
   - Ctrl+K on desktop.
5. **Output.**
   - One `check()` line per route × width × check through `createReporter()`.
   - A JSON report at `Frontend/e2e-results/responsive/report.json`.
   - Screenshots `<route>_<width>.png` in the same folder.
   - Exit non-zero on any failure **not** in `KNOWN_FAILURES`.
   - Also exit non-zero on any `KNOWN_FAILURES` entry that now passes, printed as "remove from KNOWN_FAILURES", so the list cannot go stale.
6. **Narrowing.** `SCREENS=…`, `WIDTHS=…` and `CHECKS=…`, following the leading-slash rule documented in `all_screens.mjs`.

- [ ] **1. Mutation check first.** Write the checks, run them against today's app, and confirm each check id fails at least once where spec §3 says it should: `overflow` on /precision at 360 (+12 px, the source `<select>`), `cut` on the `⋯` menu at 360 (opens 16 px past the left edge), `notice` on /consenso at 390, `text` everywhere, `tap-min` on /pedidos at 1024. Then break a sample on purpose (inject `body{min-width:1200px}` in a test-only page script) and confirm `overflow` fails on a route that passed.
- [ ] **2.** Record today's failures as `KNOWN_FAILURES` (generated, sorted, one `route@width:check` per line, with a comment pointing to spec §3).
- [ ] **3.** Run the suite twice. It must be deterministic: the same failures both times. Make it deterministic before committing (wait on `.page-content`, settle on `aria-busy`, dismiss tours with Escape as `harness.visit` does).
- [ ] **4.** Wire it into `run_all.mjs` and `package.json`. Run `node tests/run_all.mjs --static`; it must still pass.
- [ ] **5. Commit** `test(responsive): browser suite for overflow, touch targets, text and dialogs at five widths`.

## Task 2: Breakpoints, tokens and CSS utilities

**Lane:** CSS, UI · **Effort:** S · **Spec:** §7 (tokens), §8 P10–P12, R1/R2.
**Goal:** one source of truth for the three tiers, usable from JavaScript and from CSS, plus the type and touch tokens every later task uses.

**Files:**
- Create `Frontend/src/lib/breakpoints.ts`: `PHONE_MAX = 699`, `TABLET_MAX = 1279`, `MEDIA = { phone, tablet, desktop, touch }`, `tierFor(width)`.
- Create `Frontend/src/hooks/useBreakpoint.ts`: `useBreakpoint(): 'phone' | 'tablet' | 'desktop'`, desktop until mount.
- Modify `Frontend/src/hooks/useIsNarrow.ts`: `NARROW_BREAKPOINT_PX` becomes `PHONE_MAX`. Keep the export, mark it deprecated in favour of `useBreakpoint() === 'phone'`, and add a comment that 700 to 768 px now gets the tablet shell. Add a decision note to the README in `components/mobile/`.
- Modify `Frontend/src/app/globals.css`: add a new banner section `/* ── Responsive: tokens ── */` containing:
  - **Type and spacing tokens.** At phone and tablet: `--fs-caption: 12px`, `--fs-small: 13px`, `--fs-body: 15px`, `--fs-section: 17px`, `--fs-title: 20px`, `--fs-kpi: 22px`. At desktop the current values stay. Spacing steps `--sp-1` to `--sp-6`, 4 px base.
  - **Touch tokens:** `--tap-min: 44px`, `--tap-primary: 48px`.
  - **Safe-area tokens:** `--safe-top/bottom/left/right`.
  - **Utilities**, all media-query driven so the first paint is right: `.only-phone`, `.only-tablet`, `.only-desktop`, `.hide-phone`, `.hide-tablet-down`, `.stack-phone` (flex column at phone), `.grid-auto` (`repeat(auto-fit, minmax(var(--min, 240px), 1fr))`), `.h-viewport` (`100vh` then `100dvh`), `.tap` (`min-height/min-width: var(--tap-min)` at 1279 px and below), `.text-min` (at 1279 px and below, `font-size: max(12px, 1em)`).
  - **Tablet rule:** move the existing `@media (max-width: 768px)` rules for `.btn`, `.form-input` and `.confirm-btn` to `max-width: 1279px`, so tablets get 44 px controls too.

- [ ] **1.** Write a plain-node unit check `Frontend/tests/breakpoints.mjs` for `tierFor`: 360 → phone, 699 → phone, 700 → tablet, 768 → tablet, 1024 → tablet, 1279 → tablet, 1280 → desktop. Run it and see it FAIL, because the module does not exist. Add it to `run_all.mjs` STATIC.
- [ ] **2.** Implement it. Run the unit check, `TSC` and RESP at 1440. Nothing may change at 1440, because the tokens are scoped to 1279 px and below.
- [ ] **3. Commit** `feat(ui): breakpoint tiers, responsive tokens and CSS utilities`.

## Task 3: Shell for three tiers (phone bar, tablet rail, desktop sidebar)

**Lane:** SHELL, NAV · **Effort:** L · **Spec:** §8 P1 (navigation decision), §6 (IA), R3/R4, findings U1/U2.
**Goal:**
- A phone keeps the native-style bottom bar.
- A tablet in a warehouse gets a 72 px rail, with a 44 px search and a full-width content area, instead of a 220 px sidebar (1024) or a stretched phone bar (768).
- The command palette becomes discoverable on every tier.

**Files:**
- Modify `components/layout/AppShell.tsx`: render `Sidebar` (desktop), `NavRail` (tablet) or `MobileTabBar` (phone) from `useBreakpoint()`. The shell container gets CSS classes `.shell-phone`, `.shell-tablet` and `.shell-desktop`, set by media query, so the first paint reserves the right space (no flash; Review focus 2).
- Create `components/layout/NavRail.tsx`, a 72 px column with `data-nav-rail`:
  - At the top, a brand mark and a search button (opens `SkuSearchOverlay`).
  - The PRIMARY items from `navItems.ts`, each with a 24 px icon over an 11→12 px label, 56 px tall.
  - The "Más" button at the bottom opens the full `Sidebar` as an overlay drawer: 280 px, dimmed backdrop, focus trap, Esc to close. It reuses `Sidebar` with `variant="drawer"`.
  - Badges (orders, unread) as in Sidebar.
- Modify `components/layout/Sidebar.tsx`: add a `variant: 'column' | 'drawer'` prop and remove the phone drawer branch, which the bottom bar replaced. Keep `collapsed` for desktop.
- Modify `contexts/SidebarContext.tsx`: the drawer state is used by the tablet rail.
- Modify `components/layout/TopBar.tsx`:
  - The tablet variant shows the breadcrumb title, a search field button ("Buscar producto o pantalla", plus a `Ctrl K` hint on desktop), the bell, the overflow menu and voice. It drops the clock below 1280.
  - The desktop variant gains the same search button. This finding is about palette discoverability.
  - The phone variant gains a search icon button (44 px) next to the bell.
- Modify `components/mobile/MobileTabBar.tsx`:
  - The Pedidos tab carries a badge with the count of POs awaiting the viewer's approval (`useAttentionCounts`), so an approver lands where approvals live.
  - Labels are 12 px.
- Modify `components/mobile/MoreSheet.tsx`: add a search row at the top. Add "Cargar ventas" (`/ventas`), "Fuentes de datos" (`/archivos`), "Escenarios" and "Actividad" when they are drawn, grouped as in spec §6 ("Análisis", "Datos", "Equipo", "Cuenta").
- Modify `components/layout/SectionTabs.tsx`: scrollable with edge fades at 1279 px and below; 44 px tall.
- Modify `components/mobile/DesktopOnlyNotice.tsx`: show only at the phone tier. It is retired in Task 27.

- [ ] **1.** Remove `nav` (AC10) for all routes from `KNOWN_FAILURES` and run RESP `CHECKS=nav,tap-primary,cls`. It FAILS at 768 and 1024.
- [ ] **2.** Implement it. Tablet at 768 and 1024: the rail is visible and the content width is `innerWidth - 72`. Phone is unchanged except for the search button and badges. At 1440 the only change is the search button in the top bar (`Desktop:` line).
- [ ] **3.** Run RESP across all routes: `nav` passes everywhere, with no new failures. Tour anchors that pointed at sidebar items still resolve (`components/tour/anchors.ts`); run the tour on /compras at 1024.
- [ ] **4. Commit** `feat(shell): tablet navigation rail, visible search on every tier, approvals badge on Pedidos`.

## Task 4: `Dialog`/`Sheet` primitive

**Lane:** UI · **Effort:** M · **Spec:** §8 P4, R6 (20 hand-rolled overlays), AC7.
**Goal:** one modal component. It is a centered card on tablet and desktop and a full-height or bottom sheet on a phone, always with an internal scroll area, a sticky footer for the actions, `100dvh`, safe areas, a focus trap and Esc.

**Files:**
- Create `components/ui/Dialog.tsx`: `Dialog({ open, onClose, title, description?, size: 'sm'|'md'|'lg', footer?, phone: 'sheet'|'fullscreen', initialFocusRef?, dismissible? })`. On a phone it renders `components/mobile/BottomSheet` (`phone='sheet'`) or a full-screen page with a back arrow (`'fullscreen'`). Otherwise it renders a centered card with `max-height: calc(100dvh - 48px)` and a scrolling body.
- Migrate to it: `components/ui/ConfirmDialog.tsx`, `components/limits/UpgradeDialog.tsx`, `components/feedback/FeedbackDialog.tsx`, `components/billing/OnvoPayDialog.tsx` (keep the iframe sizing).
- Create `components/ui/Popover.tsx`, used for menus. Anchored on tablet and desktop, it becomes a bottom sheet on a phone. Migrate `components/ui/MenuButton.tsx`, `components/layout/TopBarOverflowMenu.tsx` and `components/alerts/AlertBell.tsx` (panel: anchored 360 px on tablet and desktop, full-width sheet on a phone, list `max-height` from `dvh`, not 420 px).
- Screen-specific dialogs are migrated in their screen tasks: `ManualPOModal`, `EInvoiceDialog` and `ErpExportDialog` in 13, `BulkImportDialog` and the `StockImportDialog` in 12, `ChartPanel` fullscreen in 14, `SupplierConfirmation` and `POHistory` in 13, `usuarios` in 21, `CountScan` in 23, `ClearDataControl` in 12.

- [ ] **1.** Remove the `dialog` entries for the openers that use these components from `KNOWN_FAILURES`, and run RESP `CHECKS=dialog,tap-primary`. They FAIL where spec §3.3 recorded them.
- [ ] **2.** Implement it. Keep the ConfirmDialog API (`useConfirm`) byte-compatible; its callers do not change.
- [ ] **3.** Take 1440 screenshots of a confirm, the bell and the overflow menu: same size and position as before. RESP passes for the migrated components.
- [ ] **4. Commit** `feat(ui): Dialog and Popover primitives; confirm, menus, bell and upgrade on them`.

## Task 5: `ResponsiveTable` and `ScrollX`

**Lane:** UI · **Effort:** L · **Spec:** §8 P2 (table strategy, phone columns), R5 (57 files render raw `<table>`; the shared `Table.tsx` is used in 9), AC2.
**Goal:** a table component that renders, from one column definition:
- phone: cards;
- tablet: a table that drops low-priority columns, keeps a sticky first column and moves the hidden fields into a row detail;
- desktop: today's table.

A sanctioned horizontal scroller shows a visible affordance.

**Files:**
- Create `components/ui/ResponsiveTable.tsx`.
  - `ResponsiveTable<T>({ rows, getKey, columns: Column<T>[], onRowOpen?, rowActions?, empty, size, caption, selection? })`.
  - `Column<T> = { id, header, cell(row), align?, priority: 1|2|3, sticky?, width?, card?: 'title'|'subtitle'|'value'|'valueCaption'|'status'|'meta'|'hidden' }`.
  - **Phone:** `MobileTableCards` from `components/mobile/MobileList.tsx`. The card is built from the `card` roles, and a tap opens `onRowOpen` or a detail sheet that lists every column.
  - **Tablet:** render columns with priority ≤ 2. Priority 2 is also hidden when the container is narrower than 900 px, measured with `ResizeObserver`. The first column is sticky (`position: sticky; left: 0`, with a shadow when scrolled). A row with hidden columns shows a 44 px "Ver detalle" affordance that opens the same detail sheet.
  - **Desktop:** all columns, identical to the current markup and the `components/ui/Table.tsx` geometry.
- Create `components/ui/ScrollX.tsx`: a wrapper with `data-scroll-x`, `overflow-x: auto`, `overscroll-behavior-x: contain`, left and right gradient fades that show only when there is more to scroll, and an optional "Desliza para ver más →" hint shown once per table per session.
- Modify `components/ui/Table.tsx`: header 12 px at 1279 px and below; sentence case at 1279 px and below (no uppercase tracking on phone and tablet).
- Create `Frontend/tests/responsive_table.mjs`, a plain-node unit check of the pure helpers `visibleColumns(columns, tier, width)` and `cardFromColumns`:
  - status and action columns are never hidden;
  - every hidden column appears in the detail model;
  - exactly one `title` per card.

- [ ] **1.** Write the unit check and see it FAIL. Add it to `run_all.mjs` STATIC.
- [ ] **2.** Implement it. Adopt it in **one** pilot screen inside this task, `/historial` (a simple table), to prove it. Remove `/historial`'s entries from `KNOWN_FAILURES`.
- [ ] **3.** The 1440 diff of `/historial` shows no change. RESP for `/historial` passes at all widths.
- [ ] **4. Commit** `feat(ui): ResponsiveTable with column priority, sticky first column and phone cards; ScrollX affordance`.

## Task 6: `FilterBar`

**Lane:** UI · **Effort:** S · **Spec:** §8 P3.
**Goal:** search plus filters plus sort, inline on desktop and tablet. On a phone it is a search field plus a "Filtros (n)" button that opens a sheet with the same controls and "Aplicar" and "Limpiar" in a sticky footer, plus removable chips for the active filters.

**Files:**
- Create `components/ui/FilterBar.tsx`: `FilterBar({ search?, filters: FilterDef[], sort?, activeCount, onClear })`. `FilterDef` is a select, segmented control or toggle, rendered with `Input`/`Select` from `components/ui/Input.tsx` and with `Dialog` (Task 4) on a phone.
- Create `components/ui/FilterChips.tsx`.

- [ ] **1.** Write a unit check for the pure `activeFilterChips(defs, values)` helper. It FAILS.
- [ ] **2.** Implement it. Pilot it on `/actividad` (its filters are already full width) and remove `/actividad` entries from `KNOWN_FAILURES`.
- [ ] **3. Commit** `feat(ui): FilterBar with phone filter sheet and active-filter chips`.

## Task 7: `ChartFrame` and responsive chart helpers

**Lane:** UI · **Effort:** M · **Spec:** §8 P5, R9.
**Goal:** charts that are readable on a phone and a tablet:
- tooltips by tap, not hover;
- at most 4 to 6 x ticks;
- 12 px minimum labels;
- the unit named on the y axis;
- height by tier;
- a "Ver tabla" toggle that renders the same series as a `ResponsiveTable`, for anyone who cannot read the chart.

**Files:**
- Create `components/ui/ChartFrame.tsx`: `ChartFrame({ title, unit, heightByTier: {phone, tablet, desktop}, table?: () => ReactNode, children })`.
- Create `lib/chartResponsive.ts`. `responsiveEcharts(option, tier, { unit })` returns a new option with:
  - `tooltip.triggerOn: 'click'` and `confine: true` on touch;
  - `axisLabel.fontSize >= 12`;
  - `xAxis.axisLabel.interval` computed for at most 5 labels on phone and 8 on tablet;
  - `yAxis.name = unit`;
  - `grid.containLabel: true`;
  - legend `type: 'scroll'` at the bottom on a phone.
- Create `svgAxisTicks(min, max, n)` for the hand-written SVG charts (`app/precision/page.tsx`, `components/forecast/MiniSpark.tsx`, `components/modules/quality/charts.tsx`).
- Create `Frontend/tests/chart_responsive.mjs`, a unit check: labels are 12 px or more, the tick count stays within the limit, the unit is set, `triggerOn` is set on touch.

- [ ] **1.** Write the unit check and see it FAIL.
- [ ] **2.** Implement it. Adoption happens in Tasks 14, 15, 16 and 19.
- [ ] **3. Commit** `feat(ui): ChartFrame and responsive chart option helpers`.

## Task 8: Touch-safe help (`Tooltip`, `HelpTip`, `Term`) and a glossary

**Lane:** UI · **Effort:** M · **Spec:** §8 P6, U3 (hover-only help: `Tooltip` wraps a non-focusable span; `HelpTip` text mode never opens on tap; 363 `title=` attributes), U4 (jargon).
**Goal:** every explanation in the app opens by tap, keyboard and hover, and one glossary gives every term the same plain-Spanish definition everywhere.

**Files:**
- Modify `components/ui/Tooltip.tsx`: the trigger becomes a `<button type="button">` (or `tabIndex=0` with `role="button"` when it wraps text). It toggles on click or tap, closes on outside tap, Esc and scroll, and keeps hover on fine pointers (`@media (hover:hover)`). The trigger's hit area is 44 px at 1279 px and below, with padding and no visual change.
- Modify `components/ui/HelpTip.tsx`: text mode opens on tap the same way.
- Create `components/ui/Term.tsx`: `<Term id="rop">punto de reorden</Term>` renders the children with a dotted underline and opens the glossary definition, with a "Más en el centro de ayuda" link to the docs page. `id` is typed from the glossary keys.
- Modify `i18n/translations.ts` (additive): `glossary.<id>.term` and `glossary.<id>.def` for `ss`, `rop`, `coverage`, `lead_time`, `lead_time_var`, `moq`, `case_pack`, `service_level`, `wape`, `mape`, `bias`, `otif`, `fill_rate`, `abc`, `xyz`, `sin_datos`, `overstock`, `position` (Wave A T1, "posición de inventario"), `forecast_update`, `granularity`, `consensus`, `scenario`, `backtest`. Each definition is one sentence of plain Spanish with an example number, e.g. `rop`: "Cuando tu existencia baja a este número, toca pedir. Ej.: vendes 10 al día y el proveedor tarda 12 días → pide al llegar a 145 (incluye el colchón)."
  - The ROP example must match Wave A T5's corrected formula, d·(L+R)+SS. Take the numbers from `backend/tests/fixtures/learning_examples.json` after Wave A T5 merges. Until then, use a definition without numbers.
- Create `Frontend/tests/glossary.mjs`, a unit check that every `glossary.*` key exists in `es` and `en` and every `<Term id>` used in `src` exists. Add it to STATIC.

- [ ] **1.** Write the unit check and RESP `CHECKS=hover-only`. Both FAIL (on /inventario at 1024: hover-only tooltips in table headers).
- [ ] **2.** Implement it. Screen tasks replace `title=` explanations with `Term`/`HelpTip`.
- [ ] **3. Commit** `feat(ui): tap-friendly Tooltip and HelpTip, Term component and glossary`.

## Task 9: States, confirmation and toast consistency

**Lane:** UI · **Effort:** S · **Spec:** U5, U6, U7.
**Goal:**
- Empty, loading and error states have one API that makes the next step mandatory.
- Every destructive action in the security settings uses the app's confirm dialog with its consequence spelled out.

**Files:**
- Modify `components/ui/States.tsx`: `EmptyState` requires `action` (or `actionHref`) unless `variant="filtered"`, which requires `onClearFilters`. Add `SkeletonCards`. TypeScript enforces the requirement; fix the existing callers that `TSC` flags by adding their action.
- Modify `components/users/IpAllowlist.tsx` (`:66,72`), `RolesPanel.tsx` (`:73`), `SamlSettings.tsx` (`:146`), `ScimSettings.tsx` (`:90,97`), `SessionPolicy.tsx` (`:151`), `SsoSettings.tsx` (`:111`). Replace `window.confirm` with `useConfirm({ danger: true, title, message })`. The message names who is affected, e.g. "Se cerrará la sesión de todos los usuarios que entran con SSO".
- Create `Frontend/tests/no_native_confirm.mjs`, a static check (STATIC list) that greps `src` for `window.confirm(` and `confirm(` outside `ConfirmDialog.tsx`. It must find none.

- [ ] **1.** Write the static check and see it FAIL (7 files).
- [ ] **2.** Implement it. `TSC` and the static check pass.
- [ ] **3. Commit** `fix(ui): empty states require a next step; security settings confirm with consequences`.

## Task 10: Terminology and IA labels

**Lane:** I18N-VALUES, NAV · **Effort:** M · **Spec:** §6 (IA before/after), U8 to U12.
**Goal:**
- One name per concept and one verb per action, across nav, titles, buttons, toasts and voice.
- Nav groups that separate daily work from setup.
- A command palette that reaches every screen.

**Files:** `i18n/translations.ts` (values and new keys), `components/layout/navItems.ts`, `components/command/commands.ts`, `app/configuracion/page.tsx` (hub group order and labels only), and `components/voice/*` intent phrase lists where they quote a renamed label.

**Renames.** These change Spanish values; keys stay.

| Concept | Today (variants found) | Use everywhere |
|---|---|---|
| Training run (the entity) | sesión, corrida, entrenamiento, actualización, pronóstico (as a run) | "actualización del pronóstico" (noun); "entrenar" (verb, only on /ventas) |
| `/historial` | "Historial", "Historial de actualizaciones" | "Historial de pronósticos" |
| `/ventas` | "Mis ventas", "Cargar ventas" | "Cargar ventas" |
| `/archivos` | "Fuentes de datos", palette "Mis ventas" | "Fuentes de datos" (palette fixed: `go.data` → `/ventas` "Cargar ventas", new `go.sources` → `/archivos`) |
| Add a suggestion to the order (/compras row) | "Aprobar" | "Agregar al pedido" |
| Create the PO (/compras) | "Descargar orden de compra" (desktop), "Generar" (phone) | "Crear orden de compra" (sub-label "Se guarda en Pedidos y se descarga el archivo") |
| Send the PO | "Enviar a proveedores ahora", "Enviar pedido" | "Enviar al proveedor" |
| `/aprobaciones` | "Aprobación de órdenes" (it is the rules screen) | "Reglas de aprobación" |
| Approval inbox (in /pedidos) | `?view=approvals`, unnamed | "Por aprobar" (tab and badge) |
| Stock editing vs import (/inventario) | "Actualizar stock", "Importar stock (CSV)", "Importar CSV →", "Cargar stock actual", "Importar (N)", "Corregir sus datos" | "Editar stock" (grid), "Importar stock desde archivo" (wizard; confirm "Importar y reemplazar N productos") |
| `/configurar-inventario` | "Configurar inventario", "Configurar mi inventario" | "Configurar inventario" |
| `/actividad` | "Qué ha pasado" | "Registro de actividad" |
| `/consenso` | "Consenso de demanda" | "Ajustes del equipo" (subtitle "Consenso de demanda") |
| `/impacto` | "Impacto" | "Resultados" (subtitle "Lo que ahorraste siguiendo las recomendaciones") |
| `/precision` | "Precisión", "Pronóstico vs. realidad" | "Precisión del pronóstico" |
| Counted things | "SKUs" in toasts and counters | "productos" (keep "SKU" only as the code column header) |

**Nav groups** (spec §6.2, after):
- **Daily:** Panel de compras, Pedidos, Inventario, Proveedores, Asistente.
- **Plan:** Pronósticos, with tabs Precisión, Escenarios, Ajustes del equipo, Plan de demanda, Historial.
- **Data:** Cargar ventas, Fuentes de datos, Sincronización.
- **Team:** Mensajes, Registro de actividad.
- **Settings:** the hub.

Rule-driven items stay in place, muted with a "Disponible cuando…" hint, instead of appearing and disappearing. The item count is identical for every tenant. This is the same rule Wave B T51 tests.

**Palette:** add `go.*` for `/reportes-programados`, `/organizacion`, `/aprobaciones`, `/precision`, `/ventas`, `/archivos`, `/conteo-fisico`, `/sincronizacion`, the three modules (when on), and `/implementacion` once Wave B T9 lands (guarded by route existence).

- [ ] **1. Failing checks.**
   - A plain-node check `Frontend/tests/terminology.mjs` (STATIC). The `es` block must not contain "corrida", or "sesión" referring to a training run (allowlist: login session strings under `auth.*`, `security.*`), or "Qué ha pasado". `commands.ts` must cover every route in `navItems.SCREENS`. The menu item count must be equal for an empty tenant and a full tenant (pure function over `drawn()` with two fact sets).
   - Run it and see it FAIL.
- [ ] **2.** Implement it. Run `voice_intent.mjs`, `voice_screens.mjs`, `I18N` and `TSC`. Regenerate the docs search index if `app/docs/search-index` is generated from these strings (check its generator).
- [ ] **3. Commit** `feat(ia): one name per concept, grouped navigation, palette reaches every screen`.

---

## Task 11: /compras (purchasing panel)

**Files:** `app/compras/page.tsx`, `HoyMobile.tsx`, `folds.tsx`, `shared.tsx`; `components/advice/*` only for layout props.
**Spec:** §9.1, findings U13 to U16, audit rows `/compras`.
**Wave order:** after Wave A T2 and T8. Wave B T31 rebases on this task.

**Phone:**
1. Header: KPI strip with 3 chips (Pedir ya · Pedir pronto · Por llegar, each a filter).
2. Then the urgent list as cards. Each card shows:
   - a 4 px signal stripe on the left;
   - the product name, with "SKU · proveedor" below it;
   - the suggested quantity, with units or "N cajas (M uds)";
   - "pedir antes de <fecha>";
   - an "Agregar al pedido" toggle (48 px).
3. The panels (Budget, Constrained plan, Advice, Cash, Transfers) move into a collapsed "Más herramientas" section after the list.
4. A `StickyActionBar` shows "Crear orden de compra · N productos · ₡total" when the cart is not empty.
5. "Enviar al proveedor" asks for confirmation (U15) through `useConfirm`, with the same copy as `POHistory.tsx:434`.

**Tablet:**
- A `ResponsiveTable` with these columns:
  - P1: product, signal, suggested qty, action;
  - P2: supplier, coverage days, order-by date;
  - P3: stock, incoming, unit cost, line total.
- The cart is a right-side summary panel at 1024 (320 px) and a sticky bar at 768.

**Desktop:** the list moves above the panels; this is the only intended desktop change (U13). KPI cards get `HelpTip` definitions.

- [ ] **1.** Remove `/compras` from `KNOWN_FAILURES`. Add a RESP probe: at 390, the first card's "Agregar al pedido" is within the first viewport (`top < innerHeight`), and the sticky bar appears after one tap. Run it and see it FAIL.
- [ ] **2.** Implement it. Run RESP for `/compras` at all widths, `TSC` and `I18N`. Take 1440 before/after screenshots.
- [ ] **3. Commit** `feat(compras): list first, sticky create-order bar, tablet table, confirm before sending`.

## Task 12: /inventario

**Files:**
- `app/inventario/page.tsx`, `InventoryMobile.tsx`;
- from `components/inventory/*`: `StockImportWizard.tsx`, `BulkImportDialog.tsx`, `ClearDataControl.tsx`, `ExpiryRiskPanel.tsx` (layout only);
- the inventory column `ThTip` helpers.
- Not the warehouses screen, which belongs to Wave B T15.

**Spec:** §9.2, U17 to U21. **Wave order:** after Wave A T1 and T2. Wave B T31 rebases.

**Phone:** cards as today, plus:
- a signal stripe;
- coverage days as the value, captioned "días de cobertura";
- the quantity with units or cases;
- a `FilterBar` with signal, ABC and warehouse.

**Tablet:** `ResponsiveTable`, replacing the desktop table. At 1024 today it renders mouse-sized: 43 of 44 controls under 44 px, 10–11 px headers, a 19 px "Simular" event link, and help that needs a hover (spec §3.1, §3.4). Columns:
- P1: product, signal, coverage days, qty to order, action;
- P2: current stock, supplier, lead time;
- P3: MOQ, ABC-XYZ, value, margin, and the rest.

The six KPI cards become a 3×2 grid at 768 and a strip of 6 at 1024. The "Análisis" menu becomes a `Popover`.

**Usability:**
- The first-run empty state gets two buttons, "Cargar ventas" (`/ventas`) and "Importar stock desde archivo", and no step that refers to rows that do not exist (U17).
- The import wizard defaults to "No sobrescribir lo que corregí a mano" when stock exists, and its confirm says "Importar y reemplazar N productos" (U18).
- The undo banner for "Vaciar inventario" is visible in every view (U19).
- The header gains visible "Contar bodega" (`/conteo-fisico`) and "Conectar mi sistema" (`/sincronizacion`) entries on tablet and desktop. Today they sit in "⋯" (U20).
- Add an `aria-label` to the per-row delete icon (`page.tsx` ~4806).
- Wrap MOQ, ABC-XYZ and Cobertura in `Term` (U21).
- Toasts say "productos" (Task 10 keys).

- [ ] **1.** Remove `/inventario` from `KNOWN_FAILURES`. RESP fails (`text` at every width, `tap-min` at 1024, `hover-only`).
- [ ] **2.** Implement it. RESP passes for `/inventario` at all widths. Take 1440 before/after screenshots (intended change: header entries).
- [ ] **3. Commit** `feat(inventario): tablet table by priority, units on quantities, first-run actions, safer import`.

## Task 13: /pedidos and purchase-order components

**Files:** `app/pedidos/*`, `components/po/*` (`POHistory.tsx`, `POApproval.tsx`, `ManualPOModal.tsx`, `EInvoiceDialog.tsx`, `ErpExportDialog.tsx`, `SupplierConfirmation.tsx`, `CancelPOActions.tsx`).
**Spec:** §9.3, U22, U23. **Wave order:** after Wave A T8. Wave B T31 rebases.

**Phone:**
- A "Por aprobar" section first, when the viewer is an approver, with "Aprobar" and "Rechazar" in a `StickyActionBar` inside the PO detail sheet.
- Then "Por llegar", then "Historial".
- Each card shows the PO number, supplier, a status chip, the total, and the ETA or "N días de atraso".
- "Registrar llegada" is a 48 px primary action in the detail sheet. Today it is an 11 px chip.

**Tablet:** `ResponsiveTable` with:
- P1: PO, supplier, status, total, action;
- P2: ETA, lines;
- P3: created, paid.

The header actions "Importar factura XML" and "Exportar al ERP" move into a `Popover` "Más" at 1279 px and below. "Nueva orden" stays primary.

**Dialogs:** all of the files listed above use `Dialog` (phone: `fullscreen` for the manual PO, `sheet` for the others). Line-quantity inputs use `inputMode="decimal"`.

- [ ] **1.** Remove `/pedidos` from `KNOWN_FAILURES` and add a probe: at 1024, the first PO row's "Registrar llegada" is 44 px or more, and "Cancelar orden" in the PO detail is 44 px or more at 360 (today 25 px). Run it and see it FAIL. (At 390 the list card's "Registrar llegada" is already a 48 px button; keep it.)
- [ ] **2.** Implement it. RESP passes for `/pedidos` at all widths.
- [ ] **3. Commit** `feat(pedidos): approvals first, thumb-sized reception, tablet table, dialogs as sheets`.

## Task 14: /pronosticos and forecast components

**Files:** `app/pronosticos/*`, `components/forecast/*` (`ChartPanel.tsx`, `BuyerChart.tsx`, `BuyerSummary.tsx`, `MetricsTable.tsx`, `CompareView.tsx`, `SalesPatternPanel.tsx`, `InventoryPanel.tsx`, `MiniSpark.tsx`, `SkuList`).
**Spec:** §9.4, U24, U25. **Wave order:** after Wave A T1 (InventoryPanel) and T3 (MetricsTable).

**Phone:**
- The list shows the product, a 64 px sparkline, the next-period forecast with its unit, and an accuracy chip ("Precisión 87 %" with `Term id="wape"`).
- Tapping a product opens a detail view (`useMobileHeader`) with the chart in `ChartFrame` (phone height 240, tap tooltip, y unit "unidades por semana"), then the answer cards and "Hacer el pedido".

**Tablet:**
- At 1024, the SKU list sits in a 280 px left column and the chart on the right.
- At 768, the SKU list becomes a `Popover` picker in the header ("Producto: Arroz 1 kg ▾").
- The technical view's `MetricsTable` becomes a `ResponsiveTable`:
  - P1: model, cost, WAPE;
  - P2: MAE, bias;
  - P3: RMSE, folds.
  Each header is wrapped in `Term`.
- Model chips get `aria-pressed`.

- [ ] **1.** Remove `/pronosticos` from `KNOWN_FAILURES`. RESP fails.
- [ ] **2.** Implement it. RESP passes. Take 1440 before/after screenshots (no desktop change other than axis units and 12 px labels).
- [ ] **3. Commit** `feat(pronosticos): readable charts by touch, product picker on tablet, explained metrics`.

## Task 15: /precision, /historial, /plan-de-demanda

**Files:** `app/precision/page.tsx`, `components/precision/*`, `app/historial/page.tsx` (finishing what Task 5 piloted), `app/plan-de-demanda/page.tsx`.
**Spec:** §9.5, U26, U27.

**Changes:**
- **/precision:** the verdict card comes first. The 5 tiles become a 2-column grid on a phone, and each tile label uses `Term`. The hand-written SVG chart uses `svgAxisTicks` with 12 px labels, a unit and mid-range dates. The backtest form moves into a collapsed "Probar con fechas pasadas" section. The no-runs empty state gets a "Cargar ventas" action (U26).
- **/historial:** row actions are 44 px with `aria-label` (`:72-75`, `:451-455`).
- **/plan-de-demanda:** the empty state gets a "Guardar el plan actual" action. Version comparison uses `ResponsiveTable` with a sticky period column and `ScrollX` for the periods.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(precision): explained tiles, readable chart, next steps on empty`.

## Task 16: /consenso, /escenarios

**Files:** `app/consenso/page.tsx`, `app/escenarios/page.tsx`, `components/scenarios/*`.
**Spec:** §9.6, U28.

**Changes:**
- **/consenso:**
  - The 4 tabs become `MobileTabs` on phone and tablet.
  - The adjustment form is one column on a phone, and its SKU field becomes a product picker (search plus suggestions) instead of a free-text code.
  - The comparison tables use `ResponsiveTable`.
  - The no-runs empty state gets an action.
- **/escenarios:** the demand chart uses `ChartFrame`. "Simular" stays sticky (already built). The rule sheet steps keep working at 768 and 1024 in the tablet shell.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(consenso): one-column form with product picker, tables and charts by tier`.

## Task 17: /ventas, /archivos, DataTabs

**Files:** `app/ventas/page.tsx`, `app/archivos/page.tsx`, `components/layout/DataTabs.tsx`, `components/upload/*`, `components/datasources/*` (layout).
**Spec:** §9.7, U29, U30. **Wave order:** after Wave A T5 and T7.

**Changes:**
- **/ventas:**
  - The column-mapping step is a stacked list on phone and tablet (built for phone already; extend it to the tablet tier).
  - "Esto se ve bien, continuar" sits in a `StickyActionBar`.
  - The disabled message scrolls to the first unanswered point when tapped (U29).
  - The speed options show a one-line plain summary ("Más rápido, un poco menos exacto"), with the model names behind `HelpTip`.
- **/archivos:**
  - At 768 and 1024, the two panes become a list that opens a full detail view.
  - The "Conexión" tab of a file source becomes "Actualizar archivo".
  - "Reemplazar todo" asks for confirmation: "Reemplaza todo el historial. El archivo anterior queda guardado." (U30).
  - The result tables use `ResponsiveTable`.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(datos): upload wizard and sources usable on tablet, safer replace`.

## Task 18: /proveedores, /proveedores/scorecard

**Files:** `app/proveedores/*`, `components/suppliers/*`. **Spec:** §9.8, U31. **Wave order:** after Wave A T1. Coordinate with Wave B T65, whichever goes second rebases.

**Changes:**
- The supplier form is one column on a phone and two columns at tablet width or more. Its help uses `Term`/`HelpTip` instead of `Tooltip` with a 9 px icon. Lead time and variability use `inputMode="decimal"`.
- On the scorecard:
  - replace `title=` explanations with `HelpTip`;
  - use plain labels ("% entregado completo" for fill rate, with `Term id="otif"` once Wave B T65 lands);
  - move the statistics sentence into a "Cómo se calcula" expander;
  - give the empty state the CTA "Registrar una llegada en Pedidos".
- The supplier list (`/proveedores`) uses `ResponsiveTable`. At 1024 today its 997 px table scrolls inside a 760 px box with no hint, and the per-row "Editar" / "Eliminar" / price-tier buttons (23 px) sit past the right edge (spec §3.4):
  - P1: name, lead time, row actions (44 px, always visible);
  - P2: delay (±d), payment terms;
  - P3: learning note, contact.
- The scorecard table uses `ResponsiveTable`:
  - P1: supplier, on-time %, alerts;
  - P2: lead time p80, fill rate;
  - P3: the rest.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(proveedores): touch help, plain scorecard, form by tier`.

## Task 19: /impacto, /aprobaciones, ROI components

**Files:** `app/impacto/page.tsx`, `app/aprobaciones/page.tsx`, `components/roi/*`. **Spec:** §9.9, U32, U33.

**Changes:**
- **/impacto:**
  - The ScreenExplainer starts collapsed after the first visit (already), and the hero result comes first.
  - The error state becomes `ErrorState` with retry.
  - The empty CTA becomes "Ir a Compras" (`/compras`); today it is "Ir a Inventario" with copy about exporting from Inventario (U32).
  - The monthly table uses `ResponsiveTable` and the charts use `ChartFrame`.
  - Plain labels: "Dinero parado en stock", "Recomendaciones que seguiste".
- **/aprobaciones** (renamed "Reglas de aprobación"):
  - Add a page title and a line "¿Buscas órdenes por aprobar? Están en Pedidos → Por aprobar" with a link (U33).
  - `ErrorState` with retry, and an `EmptyState` with "Crear regla".

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(impacto): results first, correct next step; approval rules point to the inbox`.

## Task 20: Settings A: /configuracion, /mi-cuenta, /organizacion

**Files:** `app/configuracion/page.tsx` (content, after Task 10's groups), `app/mi-cuenta/page.tsx`, `app/organizacion/page.tsx`. **Spec:** §9.10, U34. **Wave order:** before Wave B T9/T39, which add one hub row each.

**Changes:**
- **Hub:** a grouped list on phone and a 2-column grid of groups at tablet width or more. The search field is 44 px.
- **/mi-cuenta (1,938 lines):** split into in-page sections with a sticky section index: a `MobileTabs` strip on a phone, a left index at tablet width or more. Sections: Perfil, Preferencias, Planificación, Seguridad, Cuentas vinculadas, Notificaciones (WhatsApp/SMS), Plan y límites, Legal.
- **/organizacion:** forms in one column on a phone. Tables use `ResponsiveTable`. Gloss "holding" and "filial" with `Term`.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(settings): grouped hub by tier, sectioned account page`.

## Task 21: Settings B: /usuarios and the security split

**Files:** `app/usuarios/*`, `components/users/*` (layout and placement; Task 9 already replaced the confirms). **Spec:** §9.11, U35, U36.

**Changes:**
- Move SSO, SAML, SCIM, IP allowlist, session policy and roles out of "Usuarios" into a "Seguridad y acceso" section: a tab on `/usuarios` with its own hub row, deep-linkable `?tab=security`. Each panel opens with a one-line explanation of its acronym.
- Granting "admin" asks for confirmation.
- Every role or status save shows a toast. Suspending shows an undo toast.
- The user table uses `ResponsiveTable` (P1: name, role, status, action). The invite and edit modals use `Dialog`.

- [ ] **1.** Remove `/usuarios` from `KNOWN_FAILURES`, and add a probe that the security panels are under the "Seguridad y acceso" tab. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(usuarios): security settings in their own tab, confirmed role grants, feedback on saves`.

## Task 22: Settings C: /automatizacion, /api, /actividad, /reportes-programados

**Files:** `app/automatizacion/*`, `app/api/page.tsx`, `app/actividad/page.tsx` (after the Task 6 pilot), `app/reportes-programados/page.tsx`. **Spec:** §9.12, U37, U38.

**Changes:**
- **/automatizacion:** tabs "Llaves de API" · "Webhooks" · "Reentrenamiento" (`MobileTabs` on phone and tablet). The "Llaves" card links to "Documentación de la API" (`/api`), which is now always drawn for admins and analysts (Task 10). Tables use `ResponsiveTable`.
- **/api:** the docs and console are one column on phone and tablet. Code blocks use `ScrollX`.
- **/reportes-programados:**
  - an `EmptyState` with "Crear primer reporte";
  - toasts on create, pause and delete;
  - removing a recipient who is used by a schedule asks for confirmation;
  - the placeholder email moves to i18n.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(settings): automation tabs, report feedback and empty state`.

## Task 23: Inventory setup: /configurar-inventario, /conteo-fisico, /sincronizacion

**Files:** `app/configurar-inventario/page.tsx`, `app/conteo-fisico/*`, `app/sincronizacion/page.tsx`; from `components/inventory/*`: `SetupGapsPanel.tsx`, `SignalThresholdsPanel.tsx`, `ServiceTargetPanel.tsx`, `ServiceLevelClassesPanel.tsx`; `components/sync/SyncPanels.tsx`. None of these files is owned by Task 12 or Wave B T15. **Spec:** §9.13, U39, U40.

**Changes:**
- **/configurar-inventario:** the wizard and the gaps panel come first. Signal thresholds, service target and service-level classes go into a collapsed "Ajustes avanzados" section (U39). "Vaciar inventario" moves here, in a "Zona de riesgo" card with the same typed confirmation (moved from /inventario; Task 12 links here).
- **/conteo-fisico:**
  - Check the tablet tier at 768 and 1024 (scan screen, 56 px stepper).
  - The category field becomes a picker built from known categories.
  - Add an optional "Conteo a ciegas" toggle that hides "Sistema: N" while counting. This is copy and UI only; the default stays as today.
- **/sincronizacion:**
  - The JSON model config and the incremental/ledger modes go behind "Modo avanzado".
  - The disabled "Nueva sincronización" explains itself with a "Conectar una base de datos" button instead of an opacity-0.5 button (U40).
  - The mapping selects are one column on a phone.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(inventario-setup): advanced settings folded, counting and sync usable on tablet`.

## Task 24: IA for the Wave A/B features

**Files:** `components/layout/navItems.ts`, `app/configuracion/page.tsx` (one row), `app/compras/page.tsx` (one dismissible card, after Task 11), `components/ui/Term.tsx` glossary keys (additive). **Spec:** §6.3. **Wave order:** after Tasks 10, 11, 12 and Wave B T9.

**Changes:**
- **"Puesta en marcha"** (`/implementacion`, Wave B T9/T30):
  - a hub row at the top of Configuración while the readiness score is below go-live;
  - a dismissible card on /compras ("Tu cuenta está al 62 %: carga tus proveedores para que las cantidades usen tus tiempos reales") linking to the next best step;
  - a Más-sheet row on a phone.
  - The card disappears after go-live. It uses the readiness API from Wave B T30; nothing is computed in the frontend.
- **Inventory position** (Wave A T1): the inventory row and the /compras card show "Cubierto por lo que viene en camino" with `Term id="position"`. Rows with `covered_by_incoming` sort below the urgent ones (display order only; the semáforo is unchanged).
- **Business profile** (Wave B T48/T51): the onboarding question is the first card in "Puesta en marcha". The nav keeps an identical item count per profile (Wave B T51's own test).

- [ ] **1.** Write failing RESP probes: the hub shows "Puesta en marcha" for a tenant below go-live, and the /compras card links to the next step. **2.** Implement it. **3. Commit** `feat(ia): surface implementation checklist, inventory position and profile where users look`.

## Task 25: /asistente, /mensajes, AlertBell and TourOverlay at every width

**Files:** `app/asistente/*`, `app/mensajes/*`, `components/tour/TourOverlay.tsx`, `components/tour/tours/*` (anchors only), `components/mobile/ComposerDock.tsx`. **Spec:** §9.14.

**Changes:**
- **Chat screens:** a two-pane layout (list plus thread) at 1024. At 768, the list opens the thread as a pushed view, the same as on a phone. `ComposerDock` is used at the tablet tier too, so the keyboard never covers the input; it already reads `visualViewport`.
- **Tour:**
  - On a phone, the step card is a bottom sheet that never covers its anchor; the anchor is scrolled into the top half.
  - On tablet it is anchored with flip and clamping.
  - Tours still never auto-start on a phone.
  - Steps whose anchor is hidden on the current tier are skipped. Today a step can point at a sidebar item that the phone does not render.

- [ ] **1.** Remove these routes from `KNOWN_FAILURES` and add the tour opener probe at 360 and 1024 (`dialog` fits, anchor visible). RESP fails. **2.** Implement it. RESP passes. **3. Commit** `feat(shell): chat two-pane on tablet, tours that fit phones and tablets`.

## Task 26: Public pages at phone width

**Files:** `components/legal/StorageNotice.tsx`, `components/landing/*` (navigation and docs sidebar only), `app/(auth)/*` (layout only), `app/docs/*` (layout only). **Spec:** §3.2.

**Changes:**
- The storage notice is a compact bar of about 56 px with "Entendido" at 44 px. It must not cover the docs search or the landing CTA; it reserves its own height at the bottom of the page. The same component shows on every logged-in route on first visit: today it covers the bottom 83 px above the phone tab bar and the last table rows at 1024 (spec §3.3). In the app shell it sits above `--mobile-nav-h` and any sticky action bar, and it adds its height to the page's bottom padding while visible (AC8).
- The docs section navigation links are 44 px tall at phone and tablet widths. Spec §3 recorded 79/113 targets under 44 px at 360.
- The signup inputs use 16 px.

- [ ] **1.** Remove the public routes from `KNOWN_FAILURES`. RESP fails. **2.** Implement it. RESP passes. **3. Commit** `fix(landing): storage notice, docs navigation and signup sized for touch`.

## Task 27: Wave close

**Files:** `components/mobile/DesktopOnlyNotice.tsx` (delete it and its use in `AppShell.tsx`), `components/mobile/README.md` (rewritten for the three tiers and the primitives), `Frontend/tests/responsive.mjs` (`KNOWN_FAILURES` must be empty; the check becomes a hard failure), `docs/stability.md` (log anything found).

- [ ] **1.** Run RESP on every route, at every width, twice, on a fresh seed. Both runs must have zero failures.
- [ ] **2.** Run `node tests/run_all.mjs --no-slow`. Every suite must pass.
- [ ] **3.** Browser walk by hand on a real phone, or Chrome device mode with throttling, at 390, and on an iPad-size window at 768 and 1024:
   - /compras: agregar, crear orden, enviar (confirm, then cancel the send on the scratch DB);
   - /pedidos: aprobar, registrar llegada;
   - /inventario: editar stock, importar (preview only);
   - /conteo-fisico: start, count 2, cancel;
   - /pronosticos: open a product, tap the chart.
   Record any defect in `docs/stability.md`.
- [ ] **4.** Delete `DesktopOnlyNotice`, since every route is now mobile-ready. Remove `MOBILE_READY`/`isMobileReady` and their callers (`AssumptionsBanner` and others) after a grep.
- [ ] **5. Commit** `chore(responsive): wave close — suite clean at five widths, desktop-only notice retired`.
