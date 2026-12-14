# StockAI on phone, tablet and desktop: responsive and usability audit, design and acceptance criteria

**Date:** 2026-12-14 · **Status:** proposal, pending owner approval.
**Owner requests:**
- 2026-12-13: "ajusta bien el responsive de la app, si necesita cambiar mucho ok pero hazla comoda a mobile y tablets".
- Scope extension: "busca puntos de mejora en la UI en cada pantalla para la facilidad e intuicion del usuario e implementalo".

**Plan:** `docs/plans/2026-12-14-responsive-wave.md` (27 tasks).
**Audit branch / worktree:** `sc/ui-audit` (`.claude/worktrees/sc-ui-audit`). No product code was changed.

## Summary

**What was audited.**
- **Responsive audit:** 28 logged-in routes at 5 widths (140 measured cells) and 7 public routes at 4 widths (28 cells). Plus 26 scripted interactions (menus, sheets, dialogs, tour, palette) at 360, 768 and 1024. That is 336 page screenshots and 30 interaction screenshots.
- **Usability review:** the same 28 logged-in screens plus the shell, at every width including desktop. **40 findings** (U1–U40). The 15 ranked in §5.1 are 8 high and 7 medium; the other 25 are medium or low.

**The headline is not overflow.** The existing phone work (`components/mobile/`, 22 routes marked mobile-ready) holds up.
- Page-level horizontal overflow appears in only 4 of 168 cells: /precision at 360 (+12 px), and /mensajes, /archivos and /api at 1024/1440 (+3 px).
- On phone widths, tap targets are mostly fine: /compras 4 of 89 under 44 px, /pedidos 2 of 22.

The problems are the tablet tier, small type, tables on tablets, a handful of desktop-only screens, and usability.

**The 5 worst problems** (impact × frequency):
1. **There is no tablet tier.**
   - At 1024 (iPad landscape) every screen gets the mouse-sized desktop. Between 85 % and 100 % of controls are under 44 px: /compras 99 of 100, /proveedores 76 of 76 with 50 under 24 px, /mi-cuenta 51 of 51. The bell's close button is 13 px and the palette's close is 15 px.
   - At 768 (iPad portrait) every screen gets the phone layout stretched to 768 px: a bottom bar with 150 px tabs and single-column cards.
   - Root causes R2, R3, R8.
2. **/compras hides its job** (U13). On phone, tablet and desktop the urgent list sits below a greeting, 4 KPI cards, the executive summary, tips, the budget, the constrained plan and transfers. At 390 and 768 the first screen shows no product to buy. "Aprobar" means "add to cart" here, while /aprobaciones is an admin rules page and the real inbox hides in /pedidos (U8). Sending a PO to suppliers from /compras has no confirmation (U15).
3. **Wide tables on tablets are cut with no hint, and the row actions are off-screen.**
   - /proveedores: a 997 px table in a 760 px box; "Editar" and "Eliminar" (23 px) are past the right edge.
   - /pedidos: 939 in 760; "Registrar llegada" is cut to "Re…".
   - /proveedores/scorecard, /historial and /api are the same.
   - None of the 57 table files has column priority, a sticky first column or a scroll affordance (R5).
4. **Text under 12 px everywhere** (R7).
   - /inventario: 75 elements on phone and 101 on desktop.
   - /compras: 38 on phone. /api: 817.
   - Table headers are 10 px uppercase, tab-bar labels 10.5 px, model and status chips 9–11 px.
   - Help that explains these numbers needs a mouse hover (U3, R10).
5. **Seven screens tell phone users to go away.** /consenso, /precision, /organizacion, /aprobaciones, /plan-de-demanda, /reportes-programados and /sincronizacion show "Esta vista está pensada para computadora" at 360, 390 and 768 (R12). On /consenso and /precision the notice plus intro plus explainer fill the whole first screen.

Also measured:
- The `⋯` menu opens 16 px past the left edge at 360.
- The storage notice covers the bottom 83 px of every screen, above the tab bar, until dismissed.
- "Cancelar orden" in the PO sheet is 25 px tall.
- The manual-PO dialog has no `role="dialog"` and asks for a typed SKU code.

**Navigation decision** (§8 P1):
- **Phone (below 700 px):** keep the bottom tab bar. Panel · Pedidos · Inventario · Asistente + Más, with search, an approvals badge and a Más sheet grouped like the desktop menu.
- **Tablet (700–1279 px):** a new 72 px navigation rail with labels. "Más" opens the full sidebar as an overlay drawer.
- **Desktop (1280 px and up):** today's sidebar, plus a visible search button.

A drawer was rejected for phone: it puts navigation in the hardest corner to reach one-handed, needs two taps, and hides where you are. The tab bar already exists and works.

**Plan:** 27 tasks.
- 10 foundations: tests, tokens, shell, dialogs, tables, filters, charts, help, states, terminology/IA.
- 15 screen tasks that run in parallel on disjoint files.
- An IA task for the Wave A/B features, and a wave close.

---

## 1. Who this is for

| Person | Device and place | What they must be able to do comfortably |
|---|---|---|
| Buyer (comprador) | Phone, between calls, in the warehouse, on the street | See what is urgent today, add suggestions to an order, create and send the order, approve an order they are asked to approve, register an arrival |
| Planner (planificador) | Tablet in the warehouse (iPad portrait 768–834, landscape 1024–1194), laptop at the desk | Count stock, edit stock, read one product's forecast and why, adjust a forecast, run a scenario |
| Manager / admin | Laptop first, phone for approvals and alerts | Approve, set rules, manage users and integrations |

Heavy analysis (comparing models, consensus tables, the data-source console) stays desktop-first. On phone and tablet it must still be **usable**: no broken layout, every number reachable, and actions possible.

## 2. Method

- **Environment:** worktree `sc-ui-audit` from `feat/supply-chain-qw` @ `491d68b5`.
  - Backend on `127.0.0.1:8110` with its own DB `forecasting_ui` on `faro_db`, `TESTING_MODE=true`, no `backend/.env` (so no real SMTP or Twilio).
  - Frontend as a **production build** (`next build && next start -p 5110`). Under the machine's load, `next dev` took ~317 s to compile one route on first visit, so a build was the only way to walk 28 logged-in routes × 5 widths and 7 public routes × 4 widths.
- **Data:** `python -m backend.scripts.seed_demo`, the repo's presentation tenant (`demo@faro.app`):
  - 14 named SKUs inside a 40-SKU sales history of ~18 months, trained through the real training family;
  - 5 warehouses, 3 suppliers;
  - POs in every state, shrinkage, a Costa Rica calendar.
  - Seeding under the machine's load: the daily forecast session trained fully (`seed_demo` step 3). The weekly family member was stopped mid-training after 50 minutes, and seed steps 4–9 (warehouses, suppliers, POs, stock, transfers, shrinkage, calendar, invariants) were run separately on top of the daily session. The invariants passed: 198 stock rows, 4 POs, signals 4 PEDIR_YA / 28 PEDIR_PRONTO / 8 OK. This only affects the W/M/Q/Y granularity buttons on /pronosticos.
  - The tenant is an admin, so every admin-only screen is visible. Buyer and manager views are subsets of the same screens: no role has a screen an admin cannot open.
- **Viewports** (Chromium via Playwright):

  | Width × height | Device it stands for | Emulation |
  |---|---|---|
  | 360×740 | Small Android | `isMobile` + `hasTouch` |
  | 390×844 | iPhone | `isMobile` + `hasTouch` |
  | 768×1024 | iPad portrait | `isMobile` + `hasTouch` |
  | 1024×768 | iPad landscape / small laptop | `hasTouch` |
  | 1440×900 | Desktop reference | none |

- **Automatic measurements**, taken per route × width after the screen settles (`.page-content` present, spinners gone, tour dismissed). Scripts: scratchpad `ui-audit/audit.cjs`, `interact.cjs`, `summarize.cjs`; Task 1 of the plan turns them into `Frontend/tests/responsive.mjs`.
  - **OV:** horizontal overflow. `max(document.scrollWidth − innerWidth, .page-content.scrollWidth − clientWidth)`. The app shell is `overflow: hidden`, so page overflow shows up inside `.page-content`, not on the document.
  - **cut:** visible elements whose box extends past the viewport edge with no horizontally scrollable ancestor. Only the outermost element of each run is counted.
  - **hs:** inner horizontal scrollers. Elements with `overflow-x: auto|scroll` whose content is wider than the element: tables that need sideways scrolling. None of them has a visual affordance (no fade, no hint; R5).
  - **t a/b:** a = visible interactive elements smaller than 44 px in either dimension; b = all interactive elements. Inline text links in `p`/`li` are exempt.
  - **t24:** interactive elements smaller than 24 px, the WCAG 2.5.8 AA floor.
  - **f:** visible text elements computing below 12 px.
  - **in<16:** inputs under 16 px font on phone widths. iOS zooms the page when one is focused.
  - **g:** grids with 3 or more columns where a column is under 90 px at phone width.
  - **DON:** the "Esta vista está pensada para computadora" notice is shown.
- **Interactions** (`interact.cjs`, 360/768/1024): the Más sheet, the `⋯` menu, the bell, the tour, a primary action on /compras, the first row on /inventario, /pedidos and /pronosticos, "Nueva orden", "Agregar proveedor", "Invitar", and Ctrl+K. For each dialog the script records its geometry, whether it fits, whether it scrolls, and how many controls are under 44 px.
- **Visual review:** viewport and full-content screenshots, `ui-audit/shots/<route>_<width>.png` and `<route>_<width>_full.png` in the session scratchpad. They are not committed: they are 300+ PNGs of a demo tenant, and Task 1 regenerates them into the gitignored `Frontend/e2e-results/responsive/`.
- **Code reading:** the shell, primitives and every screen, done by four parallel reviewers for the usability part, each citing `file:line`.

## 3. Responsive audit

### 3.1 Logged-in screens: route × width

Legend:
- **OV+n:** the page scrolls sideways by n px.
- **cutN:** N elements are cut off at the edge.
- **hsN:** N inner sideways scrollers, with no affordance.
- **t a/b:** targets under 44 px out of all targets.
- **t24:N:** targets under 24 px.
- **fN:** text elements under 12 px.
- **DON:** the desktop-only notice is shown.
- **in<16:N:** inputs that trigger iOS zoom.
- **gN:** grids squeezed to columns under 90 px.
- **dlgN:** a dialog is open on load.

Screenshot file for each cell: `shots/<route>_<width>.png`, with `/` → `_` (e.g. `shots/proveedores_scorecard_768.png`).

| Route | 360 | 390 | 768 | 1024 | 1440 |
|---|---|---|---|---|---|
| `/compras` | t4/89 f38 | t4/89 f38 | t5/89 f38 | t99/100 t24:31 f24 | t99/100 t24:31 f24 |
| `/inventario` | hs1 t4/79 t24:3 f75 | hs1 t4/79 t24:4 f75 | t6/79 t24:4 f75 | t43/44 t24:7 f9 | t45/91 t24:8 f101 |
| `/pedidos` | hs1 t2/22 f11 | t2/22 f11 | t3/22 f11 | hs1 t44/44 t24:2 f36 | t44/44 t24:2 f36 |
| `/pronosticos` | t2/16 f2 | t5/30 f7 | t7/30 f7 in<16:1 | t44/45 t24:7 f50 | t44/45 t24:7 f54 |
| `/ventas` | t2/31 t24:2 f1 | t2/31 t24:2 f1 | t3/31 t24:2 f1 | t42/43 t24:5 f1 | t42/43 t24:5 f1 |
| `/proveedores` | t2/28 f13 | t2/28 f13 | t3/28 f13 | hs1 t76/76 t24:50 f32 | t76/76 t24:50 f32 |
| `/proveedores/scorecard` | t0/10 f3 | t0/10 f3 | t1/10 f3 | hs1 t22/22 t24:2 f10 | t22/22 t24:2 f10 |
| `/consenso` | t7/29 t24:2 f5 DON in<16:1 | t7/29 t24:2 f5 DON in<16:1 | t8/29 t24:2 f5 DON in<16:1 | t38/38 t24:3 f13 | t38/38 t24:3 f13 |
| `/escenarios` | t3/17 f2 | t3/17 f2 | t4/17 f2 | t39/39 t24:2 f10 | t39/39 t24:2 f10 |
| `/impacto` | t7/23 t24:1 f12 | t7/23 t24:1 f12 | t8/23 t24:1 f12 | t28/29 t24:3 f26 | t28/29 t24:3 f26 |
| `/precision` | OV+12 cut1 t12/22 t24:1 f3 DON | t12/22 t24:1 f3 DON | t13/22 t24:1 f3 DON in<16:3 | t31/31 t24:3 f3 | t31/31 t24:3 f3 |
| `/configuracion` | t4/31 f2 | t4/31 f2 | t4/31 f2 | t26/42 t24:2 f2 | t26/42 t24:2 f2 |
| `/organizacion` | t6/16 t24:1 f1 DON | t6/16 t24:1 f1 DON | t5/16 t24:1 f1 DON | t25/25 t24:3 f1 | t25/25 t24:3 f1 |
| `/mi-cuenta` | t0/25 f0 | t0/25 f0 | t1/25 f0 | t51/51 t24:6 f47 | t51/51 t24:6 f47 |
| `/aprobaciones` | t10/23 t24:2 f1 DON in<16:1 | t10/23 t24:2 f1 DON in<16:1 | t7/23 t24:2 f1 DON in<16:1 | t32/32 t24:4 f1 | t32/32 t24:4 f1 |
| `/conteo-fisico` | t0/13 f0 | t0/13 f0 | t1/13 f0 | t21/24 t24:3 f0 | t21/24 t24:3 f0 |
| `/asistente` | t3/14 t24:1 f0 | t3/14 t24:1 f0 | t4/14 t24:1 f0 | t27/27 t24:3 f0 | t27/27 t24:3 f0 |
| `/mensajes` | t0/10 f0 | t0/10 f0 | t1/10 f0 | OV+3 cut1 t22/22 t24:2 f2 | OV+3 cut1 t22/22 t24:2 f2 |
| `/usuarios` | t0/16 f1 | t0/16 f1 | t1/15 f0 | t31/35 t24:5 f15 | t31/35 t24:5 f15 |
| `/archivos` | t0/14 f2 | t0/14 f2 | t1/14 f2 | OV+3 cut1 t26/27 t24:4 f4 | OV+3 cut1 t26/27 t24:4 f4 |
| `/historial` | t7/18 f4 | t7/18 f4 | t8/18 f4 in<16:4 | hs1 t33/33 t24:2 f13 | t33/33 t24:2 f13 |
| `/configurar-inventario` | hs1 t1/20 f3 in<16:2 | hs1 t1/20 t24:1 f3 in<16:2 | t2/20 t24:1 f3 in<16:2 | t33/33 t24:4 f3 | t33/33 t24:4 f3 |
| `/plan-de-demanda` | t6/19 t24:1 f5 DON | t6/19 t24:1 f5 DON | t7/19 t24:1 f5 DON | t28/28 t24:2 f8 | t28/28 t24:2 f8 |
| `/automatizacion` | hs1 t0/17 f8 in<16:2 | hs1 t0/17 f8 in<16:2 | t1/17 f8 in<16:2 | t30/30 t24:4 f8 | t31/31 t24:5 f8 |
| `/actividad` | t2/14 f4 | t2/14 f4 | t3/14 f4 | t26/26 t24:3 f5 | t26/26 t24:3 f5 |
| `/reportes-programados` | t5/15 t24:1 f0 DON | t5/15 t24:1 f0 DON | t4/15 t24:1 f0 DON | t24/24 t24:3 f0 | t24/24 t24:3 f0 |
| `/sincronizacion` | t6/16 t24:3 f0 DON | t6/16 t24:3 f0 DON | t7/16 t24:3 f0 DON | t26/26 t24:5 f0 | t26/26 t24:5 f0 |
| `/api` | hs9 t134/208 t24:41 f817 in<16:1 | hs9 t140/208 t24:47 f817 in<16:1 | t148/208 t24:51 f817 in<16:1 | OV+3 cut1 hs21 t215/228 t24:55 f836 | OV+3 cut1 hs15 t215/228 t24:54 f836 |

### 3.2 Public pages (logged out)

Measured at 360–1024 only. Screenshot names: `landing_<w>.png` for `/`, otherwise `<route>_<w>.png`.

| Route | 360 | 390 | 768 | 1024 |
|---|---|---|---|---|
| `/` | hs3 t16/98 f1 | hs3 t20/101 f4 | hs2 t54/101 t24:18 f4 | t64/109 t24:25 f4 |
| `/precios` | hs1 t4/51 f0 | hs1 t8/54 f3 | hs1 t36/53 t24:17 f3 | t45/60 t24:24 f3 |
| `/login` | t0/10 f0 | t0/10 f0 | t1/10 t24:1 f0 | t15/19 t24:11 f0 |
| `/signup` | t2/15 t24:1 f1 in<16:1 | t2/15 t24:1 f1 in<16:1 | t2/15 t24:2 f1 in<16:1 | t16/24 t24:12 f1 |
| `/docs` | t79/113 t24:2 f0 | t81/115 t24:2 f2 | t108/115 t24:18 f2 | t136/139 t24:26 f3 |
| `/integraciones` | t4/46 f0 | t8/49 f3 | t33/48 t24:17 f3 | t42/55 t24:24 f3 |
| `/aprende` | t4/48 f0 | t8/51 f3 | t33/50 t24:17 f3 | t42/57 t24:24 f3 |

### 3.3 Shell, menus, dialogs, tours

Each row is one scripted opener (`ui-audit/interact.cjs`). Screenshots: `shots/interact/<id>_<width>.png`. "Fits" means the box is inside the viewport; "<44" counts the controls inside it that are under 44 px.

| Opener | 360 | 768 | 1024 | Finding |
|---|---|---|---|---|
| Más sheet (`more_sheet`) | 360×651 sheet, scrolls, 1 of 18 under 44 | 640 px centered sheet, fits | – (no tab bar) | Good. "Escenarios" chip is 40 px tall. No search, Ventas, Archivos or Actividad entry (U1, U12). |
| `⋯` overflow menu (`overflow_menu`) | **opens at left −16 px, cut off** | anchored, fits | – (desktop header shows icons instead) | `TopBarOverflowMenu` positions from the trigger's right edge without clamping (R6). Task 4. |
| Bell (`bell`) | 340 px panel, fits; "Ver todo el historial" 17 px tall | fits | fits; **close button 13×13** | List height fixed at 420 px instead of `dvh` (R6). Task 4. |
| Tour (`tour`) | bottom card, fits; close 19×19 | full overlay, fits | close 19×19, "Siguiente" 34 px | Phone card is good. Close button too small everywhere (Task 25). |
| /compras primary action | not found on first screen | not found | not found | No primary action visible on load (U13). |
| /inventario first row | – (card list; row opener not matched) | detail sheet 640×633, fits, all ≥44 | expands inline | Good on phone and 768. |
| /pedidos first PO (`pedidos_row`) | full-screen sheet 360×696, scrolls; **"Cancelar orden" 328×25** | sheet 640×917, fits | inline | Destructive link at 25 px (Task 13). |
| "Nueva orden" (`pedidos_manual_po`) | button not found by its label in the phone layout within 5 s | same | modal 560 px, fits; **no `role="dialog"`**; product is a typed SKU code | Task 4 (`Dialog`), Task 13 (product picker). |
| "Agregar proveedor" (`proveedores_new`) | not found by its label within 5 s | same | opens inline form | Phone needs the primary in reach (Task 18). |
| /pronosticos product list (`pronosticos_sku`) | bottom sheet 360×542, scrolls; sort chips 40 px | sheet 640×603 | inline list | Good; chips to 44 px. |
| Invite user (`usuarios_invite`) | button not found by label | not found | not found | The invite action is labelled differently per width (U35, Task 21). |
| Ctrl+K palette (`sku_search`) | – (no way to open) | – | 640×370 dialog, fits; **8 of 8 controls under 44**, close 15×15 | Invisible on every tier, unreachable on touch (U1, R4). Task 3. |
| Storage notice (every route) | fixed 336×83 at bottom 584–667, over content, above tab bar | same | 400×80 bottom right, over table rows | Covers the last rows and the sticky bars until dismissed. Task 26 (applies to app routes too). |

### 3.4 What the screenshots show, per screen

Screens are listed by how often their users open them. Each item cites the screenshot it comes from.

- **/compras.**
  - The phone layout is clean: 4 of 89 targets under 44 px, and the tab bar and header are good. But 38 text elements are under 12 px, including the transfer cards (11.5 px).
  - At 390 the first screen is greeting, KPI cards, the executive summary skeleton, tips and the budget header (`compras_390.png`). At 768 it is the same layout stretched, with the urgent list still below the fold (`compras_768.png`).
  - At 1024 the desktop layout gives a 665 px column inside an 804 px content area (`compras_1024.png`). 99 of 100 controls are under 44 px: "Ver por qué" is 23 px, the editable quantity buttons 20 px, "Cerrar sesión" 21 px. The 14 quantity inputs are 13 px (iOS zoom on focus).
  - The page takes several seconds to settle ("Cargando datos del día" and "Preparando tu resumen del día"), so the first audit pass captured skeletons. Task 1 must settle on `aria-busy`.
- **/inventario.**
  - Phone (`inventario_360.png`): good actions ("Actualizar stock" is primary). The events card's "Simular: …" links are 19 px tall. KPI labels and signal chips are 11 px; 75 text elements are under 12 px.
  - At 1024 (`inventario_1024_full.png`): the "Qué pedir" view already reduces the table to 4 columns (product, signal, quantity, supplier) and does not overflow. It is still mouse-sized (43 of 44 controls under 44 px, 10 px headers), and the table starts about 640 px down, below events, 6 KPI cards, the warehouse chips and "Vencimientos".
  - At 1440 there are 101 text elements under 12 px.
- **/pedidos.**
  - Phone (`pedidos_360.png`): the best phone screen. Cards with a 48 px "Registrar llegada", status chips, totals.
  - At 1024: a 939 px table in a 760 px box, with "Registrar llegada" and "Enviar pedido" cut at the right edge and no hint that the table scrolls (`interact/pedidos_manual_po_1024.png` background). 44 of 44 controls are under 44 px.
- **/pronosticos.**
  - Phone: product list sheet, chart at 364×288 (canvas), "Actualización" label at 9 px.
  - At 1024 (`pronosticos_1024.png`): a list plus detail layout that works, but with 50 text elements under 12 px. The granularity buttons D/W/M/Q/Y are about 28 px, and "Exportar" and expand are icon-sized.
- **/proveedores.**
  - Phone: cards, 2 targets under 44 px.
  - At 1024 (`proveedores_1024.png`): a 997 px table in 760 px. The contact column is cut and the row actions (price tiers 37×23, edit 23×23, delete 23×23) are off-screen. 50 controls are under 24 px, the worst cell in the audit. Help icons in the headers are hover-only.
  - /proveedores/scorecard: the same pattern at 1024; fine on phone.
- **/consenso, /precision, /plan-de-demanda** (`consenso_390.png`, `precision_360.png`).
  - The desktop-only notice, an intro paragraph and an open "¿Qué es y cómo se usa?" explainer fill the first phone screen. The actual task (choose a forecast, submit an adjustment) starts below.
  - /precision overflows by 12 px at 360: the source `<select>` is 360 px wide inside a 336 px column.
  - /consenso's checkbox is 13×13.
- **/aprobaciones, /organizacion, /reportes-programados, /sincronizacion.**
  - The desktop-only notice shows on phone. The forms below it fit (no overflow) but use 13×13 checkboxes and 13 px inputs. 10 of 23 targets are under 44 px on /aprobaciones at 360.
  - These screens need the shared form primitives, not a redesign.
- **/historial.**
  - Phone: rename and delete icon buttons are under 44 px (7 of 18).
  - At 768 four inputs are under 16 px. At 1024 the table scrolls inside its box.
- **/configurar-inventario.**
  - The service-level class table scrolls inside a 294 px box at 360, with no hint and no sticky first column.
  - Two numeric inputs are 13 px.
- **/mi-cuenta.**
  - Phone is clean (0 of 25 under 44).
  - At 1024 all 51 controls are under 44 px. Toggle switches are 38–42×22, "Editar" is 20×20, and 47 labels are 11 px.
- **/mensajes, /archivos.**
  - +3 px overflow at 1024 and 1440: one block measures 810 px in an 807 px content area.
  - /archivos's "Actualizar" icon button is 22×22.
- **/api.**
  - A long docs page: 817 text elements under 12 px (code samples at 11 px) and 9–21 inner code scrollers.
  - +3 px overflow at 1024 and above.
- **/asistente, /conteo-fisico, /usuarios, /automatizacion, /actividad, /escenarios, /impacto, /ventas.**
  - No overflow. Phone targets are mostly fine: /conteo-fisico and /mi-cuenta have 0 under 44.
  - Each one is mouse-sized at 1024 (R8). /impacto has 12–26 text elements under 12 px.
- **Public pages** (§3.2).
  - The landing works at 360: the comparison tables scroll in `lp-scroller` with fades, and targets are fine. The header nav links are under 44 px at 768 and 1024.
  - /docs: 79 of 113 targets under 44 px at 360, mostly 20 px inline "Descargar"/"Abrir" links in cards, which are tap targets, not prose.
  - /signup has one input under 16 px (iOS zoom).
  - The storage notice covers the bottom of every page at phone width.

## 4. Shared root causes

These are the reasons the same defects repeat across screens. Each cites code. Fixing a root cause fixes many cells of §3 at once, which is why the plan starts with them.

| # | Root cause | Evidence | Cells it explains |
|---|---|---|---|
| R1 | **Styling cannot reach the viewport.** The app is written in inline style objects: 8,122 `style={{` occurrences, 0 Tailwind breakpoint classes (`sm:`/`md:`/`lg:`), and Tailwind's config has no screens customisation. A media query cannot override an inline style, so every responsive decision is a JavaScript fork on `useIsNarrow()`, made in 27 page files independently. `useIsNarrow()` returns `false` on the server and the first client render (`hooks/useIsNarrow.ts:14-21`), so every phone paints the desktop layout for one frame before switching. | `Frontend/src/hooks/useIsNarrow.ts`; a grep for `useIsNarrow` in `app/` lists 27 files | Layout shift on load at phone widths; inconsistent padding, type and controls from screen to screen |
| R2 | **Two tiers and no tablet.** One line at 768 px (`NARROW_BREAKPOINT_PX`):<br>• 768 itself gets the phone shell (a bottom tab bar stretched across an iPad and single-column cards).<br>• 769 to 1440 all get the full desktop shell with a 220 px sidebar (`Sidebar.tsx:164`). At 1024 that leaves 804 px for screens designed at 1200+, and at an iPad Air portrait (820) it leaves 600 px.<br>• Tablets also miss every phone fix scoped to `max-width: 768px` in `globals.css:1264-1296`: 44 px `.btn`, 16 px `.form-input`, toast placement. | `globals.css:1258-1296`, `AppShell.tsx:110-160` | Every 1024 cell: 85–100 % of targets under 44 px (§3.1). Every 768 cell repeats the 360 numbers, because 768 renders the stretched phone layout (`compras_768.png`). |
| R3 | **No tablet navigation.** The desktop sidebar collapses to a 48 px icon rail only by a manual toggle (`SidebarContext.tsx`, `fp_sidebar_collapsed`). Nothing switches it by width, and the rail has no labels. | `Sidebar.tsx:31-41, 164` | Content width at 1024 |
| R4 | **Search is invisible.** The Ctrl+K palette (`SkuSearchOverlay.tsx:187-191`) has no visible trigger since the top-bar search was removed (`TopBar.tsx:326-328`), and there is no way to open it on a phone. Its command list misses `/reportes-programados`, `/organizacion`, `/aprobaciones`, `/precision` and `/ventas`, and its "Mis ventas" entry opens `/archivos` (`commands.ts:73`). | — | Findability (U1, U9) |
| R5 | **Tables have no responsive model.**<br>• 57 files render a raw `<table>`, while the shared `components/ui/Table.tsx` is used by 9.<br>• There is no column priority, no sticky first column, and no scroll affordance.<br>• Headers are 10–11 px uppercase (`Table.tsx` sizes `sm`/`lg` header 10 px).<br>• Phones get hand-built card lists per screen (`InventoryMobile`, `HoyMobile`, `PedidosMobile`, `PronosticosMobile`, `UsersMobile`, `ApiKeysMobile`). Tablets get the desktop table. | `components/ui/Table.tsx:33-55` | **hs** at 1024 (/pedidos, /proveedores, scorecard, /historial, /api) and at 360 (/configurar-inventario), all without affordance; **f** everywhere |
| R6 | **Hand-rolled overlays.**<br>• 23 files implement their own `position: fixed; inset: 0` overlay: ConfirmDialog, ManualPOModal, EInvoiceDialog, ErpExportDialog, BulkImportDialog, UpgradeDialog, FeedbackDialog, OnvoPayDialog, AlertBell, MenuButton, TopBarOverflowMenu, SkuSearchOverlay, ChartPanel, POHistory, SupplierConfirmation, ClearDataControl, CountScan, `usuarios`, `inventario` and others.<br>• `ConfirmDialog` caps at `calc(100vh - 40px)` (`ConfirmDialog.tsx:166`).<br>• The bell's list is a fixed `maxHeight: 420` (`AlertBell.tsx:549`).<br>• The good `BottomSheet` (`components/mobile/BottomSheet.tsx`: focus trap, drag to close, `88dvh`) is used only inside phone-specific screens. | grep `position: 'fixed',\s*inset: 0` → 23 files | §3.3 |
| R7 | **The type scale starts too small.**<br>• Tokens: `--fs-body: 13px`, `--fs-small: 12px` (`globals.css:46-50`).<br>• 940 inline font sizes are below 12 px (9–11.5), against 2,774 at 12 px or more.<br>• Table headers are 10–11 px, chart labels 11 px (`BuyerChart.tsx:101-162`), tab-bar labels 10.5 px (`MobileTabBar.tsx:58`). | grep `fontSize: (9\|10\|10.5\|11\|11.5)` → 940 | **f** in every cell |
| R8 | **Touch sizing only on phones.** `.btn` grows to 44 px and `.form-input` to 16 px only at `max-width: 768px`. Many icon buttons are 24–26 px by design: `.msg-action-btn` 26 px, the `/historial` row icon buttons about 24 px (`historial/page.tsx:72-75`), the inventory delete icon, chip buttons with 3 px padding (`POHistory.tsx` ~686). | `globals.css:1283-1296, 1450-1460` | **t** at 1024; **t24** at 768/1024 |
| R9 | **Charts were tuned for a mouse.**<br>• ECharts labels are 11 px.<br>• The tooltip switches to `mousemove|click` only when narrow (`BuyerChart.tsx:210`).<br>• No chart names its y unit.<br>• Hand-written SVG charts (`precision/page.tsx:47-86`) draw 10 px ticks, with only first and last dates. | — | Readability (U25, U27) |
| R10 | **Help needs a hover.**<br>• `components/ui/Tooltip.tsx` wraps a non-focusable `<span>` that opens on `mouseenter`/focus only, so a tap does nothing. It is used for the inventory and supplier column help.<br>• `HelpTip` text mode opens on hover or focus, with no click handler (`HelpTip.tsx:74`).<br>• 363 `title=` attributes carry explanations: precision tiles (`precision/page.tsx:41`), metrics cost (`MetricsTable.tsx:206`), scorecard (`scorecard/page.tsx:88-154`). | — | U3 |
| R11 | **Number inputs.** 114 `type="number"` against 100 `inputMode`. Several quantity inputs are `type=number` without `inputmode`, and outside `.form-input` many inputs are 12.5–13 px (`consenso/page.tsx:247` on desktop). | — | **in<16** |
| R12 | **"Desktop only" by list.** `DesktopOnlyNotice` shows on every route not in `MOBILE_READY` (22 routes). The screens left out were never built for phones; they show the notice and then the desktop layout squeezed into 360 px. | `components/mobile/DesktopOnlyNotice.tsx:30-56` | **DON** cells |

## 5. Usability review (every logged-in screen, all widths)

The question for each screen: what does a first-time buyer, planner or admin experience? Findings come from the screenshots plus code reading (reviewers cite `file:line`). Severity = impact × frequency: **H** blocks or misleads a frequent task, **M** slows a frequent task or blocks a rare one, **L** is polish.

### 5.1 Ranked: the findings that matter most

| Rank | # | Sev | Finding | Where | Fix (plan task) |
|---|---|---|---|---|---|
| 1 | U13 | H | **/compras hides its job.** The urgent list ("Urgente — actúa hoy") sits below a greeting, a KPI row, a staleness banner, a narrative card and up to 4 tool panels (Advice, Budget, Constrained plan, Transfers). On first load there are 0 primary buttons, and N equal "Aprobar" buttons. | `compras/page.tsx` ~1640–1890 | List first, tools folded into "Más herramientas", sticky "Crear orden de compra" (T11) |
| 2 | U8 | H | **"Aprobar" and "Aprobaciones" mean three things.**<br>• Per-row "Aprobar" on /compras means *add to cart*.<br>• `/aprobaciones` is the admin *rules* screen; a non-admin who opens it reads "Solo los administradores configuran las aprobaciones" (`aprobaciones/page.tsx:66`).<br>• The actual approval inbox lives in /pedidos (`?view=approvals`, `POApproval.tsx:180-240`). | nav, /compras, /pedidos, /aprobaciones | "Agregar al pedido", "Reglas de aprobación", "Por aprobar" tab plus a Pedidos badge (T3, T10, T13, T19) |
| 3 | U15 | H | **Sending a PO to the supplier is one tap with no confirmation on /compras**, while /pedidos confirms the same action (`POHistory.tsx:434`). | `compras/page.tsx:2189-2201`, `HoyMobile.tsx` ~1050 | Same confirm (T11) |
| 4 | U3 | H | **Explanations need a mouse** (R10). On a tablet at 1024, the column help for Cobertura, MOQ and ABC-XYZ, the supplier form hints (a 9 px icon), the precision tiles, the metrics and the scorecard cannot be opened. | Tooltip/HelpTip/`title=` | Tap-to-open help plus a glossary `Term` (T8) |
| 5 | U9 | H | **One concept, five names.** The training run is called "sesión", "corrida", "entrenamiento", "actualización" and "pronóstico" (counts in the `es` block: 156 / 81 / 61 / 74 / 280). The upload screen is "Mis ventas" / "Cargar ventas", and the sources screen is "Fuentes de datos", with the palette sending "Mis ventas" to `/archivos`. The create-order action is "Descargar orden de compra" on desktop and "Generar" on phone, and "Descargar" hides that it also saves the order. | `translations.ts`, `commands.ts:73` | One name per concept (T10) |
| 6 | U17 | H | **First-run /inventario is a dead end.** With no stock, the card lists 3 steps and no button. Step 2 says "Haz clic en el ícono de editar en cualquier fila", but there are no rows. | `inventario/page.tsx` ~3166–3185 | Two actions: "Cargar ventas", "Importar stock desde archivo" (T12) |
| 7 | U18 | H | **Stock import overwrites by default.** "No sobrescribir lo que corregí a mano" starts off, and the button reads "Importar (N)" without saying it replaces stock. | `StockImportWizard.tsx` ~397–428 | Default to protect manual edits; button "Importar y reemplazar N productos" (T12) |
| 8 | U1 | H | **Search exists but nobody can find it** (R4). | TopBar | Visible search on every tier (T3) |
| 9 | U20 | M | **Warehouse jobs hidden in "⋯".** "Conteo físico" and "Sincronización" are reachable only through the Inventario "Más acciones" menu or the palette. The tablet planner who counts stock will not find them. | `inventario/page.tsx` ~2877–2893 | Visible header entries, plus Nav "Datos" (T10, T12) |
| 10 | U22 | M | **On tablet and desktop, "Registrar llegada" is an 11 px chip with 3 px padding** (`POHistory.tsx` ~686–695), the main warehouse action on /pedidos. At 1024 it is cut at the table's right edge. On phone it is already a 48 px button (`pedidos_360.png`). In the phone PO sheet, "Cancelar orden" is 25 px tall. | `POHistory.tsx` | 44 px row action in P1 on tablet; 44 px destructive control (T13) |
| 11 | U30 | M | **/archivos:** replacing a whole sales history runs on file pick, with no confirmation. The control lives in a tab called "Conexión". | `archivos/page.tsx:1683, 1989` | Confirm; tab "Actualizar archivo" (T17) |
| 12 | U6 | M | **Security settings use the browser's `window.confirm`**: revoking SCIM tokens, removing SSO, IP allowlist entries, session policy, roles. There is no consequence text and no danger styling. | `components/users/*` (7 calls) | `useConfirm({danger})` (T9) |
| 13 | U35 | M | **/usuarios:** granting "admin" is not confirmed, and role and status saves are silent (no toast). Six enterprise-security panels (SSO, SAML, SCIM, IP allowlist, session policy, roles) are stacked under "Usuarios". | `usuarios/page.tsx:174-181, 430` | Confirm admin grant, toasts, a "Seguridad y acceso" tab (T21) |
| 14 | U5 | M | **Empty states without a next step:** /precision no runs (`:267`), /consenso no runs (`:314`), /plan-de-demanda (`:269`), /reportes-programados (`:163`). Others point to the wrong place: /impacto says to export from Inventario (orders are created in /compras; `impacto/page.tsx:627-643`), and the scorecard says "Ir a Proveedores" (arrivals are registered in Pedidos). | listed | `EmptyState` requires an action (T9) and per-screen fixes (T15, T16, T19, T22) |
| 15 | U21 | M | **Quantities without units.** "Cantidad a pedir" is a bare number (`inventario/page.tsx` ~3519), so "120" could mean units or boxes. Toasts say "N SKUs". | /inventario, /compras | "10 cajas (120 uds)", "productos" (T10–T12) |

### 5.2 Per-screen findings

The ids are cited by the plan. Each item: finding → proposed fix.

**Shell and cross-cutting**
- **U1.** The palette is invisible and has no phone path (R4). → A search button in the top bar on every tier, a search row in Más, and a `Ctrl K` hint on desktop.
- **U2.** Approvers are not led to their inbox. → Badge on the Pedidos tab and nav item with the count of POs awaiting *my* approval, using the existing `useAttentionCounts`.
- **U3.** Hover-only help (R10). → Task 8.
- **U4.** Jargon without a definition at the point of use: MOQ, ABC-XYZ, Cobertura (d), WAPE/MAPE/MAE/RMSE/Folds, Sesgo, Fill rate, 3 sigma, OTIF, granularidad, multiplicador, holding/filial, SCIM/SAML/SSO. Plain-language copy exists in many places ("Colchón de seguridad" for SS, "Sobra mercadería" for overstock), which is good, but not consistently. → A glossary in i18n and `<Term>` at first use (T8).
- **U5.** Empty states (see 5.1). → `EmptyState` requires an action (T9).
- **U6.** Native confirms in security settings. → T9.
- **U7.** Silent success on admin screens: /usuarios, /reportes-programados and /mensajes (errors are swallowed and rely on the API interceptor). → A toast on every save; `undoable` toasts where reversible.
- **U8.** Approve/approvals naming (5.1 rank 2).
- **U9.** Five names for one concept (5.1 rank 5).
- **U10.** The menu changes shape as data arrives. Nine entries depend on `drawnWhen`/`visibleWhen`: Proveedores, Escenarios, Historial, Mensajes, Actividad, 3 modules, Plan de demanda, Consenso, API. A new tenant sees about 6 items and a later one about 15, so "where did X go" has no stable answer. → Keep items in place, muted, with "Disponible cuando…" (T10). Wave B T51 tests "identical item count per profile" with the same rule.
- **U11.** Names that hide the job: "Qué ha pasado" (activity log), "Impacto", "Consenso de demanda", "Automatización", which holds API keys, webhooks and retraining. → T10 renames.
- **U12.** Settings mixed with daily work: "Mis ventas" and "Fuentes de datos" are both in the sidebar's daily group and in the Configuración hub. The upload screen, the product's main input, is parented under Configuración (`navItems.ts:112`). → Nav group "Datos" (§6).

**/compras**
- U13: list first (5.1).
- **U14.** The desktop "Descargar orden de compra" and the phone "Generar" are different labels, and neither says the order is saved. "Limpiar" in the cart has no undo. → "Crear orden de compra", with the sub-label "Se guarda en Pedidos y se descarga el archivo"; an undo toast for "Limpiar".
- U15: confirm send (5.1).
- **U16.** KPI cards accept a `help` prop that no card passes, so "Riesgo hoy" and "Esta semana" are undefined (`page.tsx` ~2789). → Pass the definitions.

**/inventario**
- U17: first-run dead end (5.1).
- U18: import overwrite (5.1).
- **U19.** The undo for "Vaciar inventario" is visible only inside the "Actualizar stock" view (`page.tsx` ~3291, 3168). → Show the banner in every view, and move the control to /configurar-inventario "Zona de riesgo".
- U20: hidden warehouse jobs (5.1).
- **U21.** Units (5.1), plus 20+ interactive elements on first load: 3 tabs, 6 KPI filters, search, ABC, warehouse, "Análisis" with 6 items, "Más acciones" with 5, banners. The per-row delete icon has no `aria-label` (`page.tsx` ~4806). → A FilterBar on phone, a priority table on tablet, and the label.

**/pedidos**
- U22: "Registrar llegada" is too small on tablet and desktop (5.1).
- **U23.** Header with 3–4 equal-weight buttons ("Importar factura XML", "Exportar al ERP", "Nueva orden"). "ERP" and "factura XML" are unexplained, and the approval inbox appears only when something is pending. → "Nueva orden" as primary, the rest in "Más"; a permanent "Por aprobar" tab for approvers.

**/pronosticos**
- **U24.** The technical view's MAE, RMSE, Folds, Sesgo, Granularidad and model chips have no definitions. The chips lack `aria-pressed` (`ChartPanel.tsx:1181-1196`). The toolbar buttons are `all: unset` with no focus ring (`page.tsx:510`). → `Term`, `aria-pressed`, focus-visible.
- **U25.** The buyer chart has no y unit and 10–11 px labels (`BuyerChart.tsx:244-252`, `ChartPanel.tsx:731`). → `ChartFrame` (T7, T14).

**/precision, /historial, /plan-de-demanda**
- **U26.** The no-runs empty state has no action. WAPE/MAPE live in `title=`. About 10 sections compete on load. → Verdict first, backtest folded, `Term`, and an action.
- **U27.** The SVG chart shows 3 ticks, first and last date only, no unit, 10 px text. In /historial, the row actions are 24 px and save/cancel rename have only `title` (no `aria-label`). /plan-de-demanda says it does not change purchasing (`demand_plan.no_effect`), which is honest, and a buyer expecting otherwise needs that said at the top. → T15.

**/consenso, /escenarios**
- **U28.** In /consenso the SKU is a free-text code (`:344-346`), a typo is caught only on submit, and four tabs plus a 7-field form compete. /escenarios is the best screen in this group: presets in the empty state, undo on delete (`:796-813`). Keep that pattern. → A product picker and one-column form (T16).

**/ventas, /archivos**
- **U29.** The gate's disabled button says "Te falta responder N punto(s)" without saying where. The speed options explain themselves with model names (Prophet, LightGBM). → Tapping it scrolls to the first open point; a plain summary with the model names behind help (T17).
- **U30.** Replace without confirmation, in a tab called "Conexión" (5.1).

**/proveedores, scorecard**
- **U31.** The form help is a 9 px `aria-hidden` icon with a hover-only tooltip (`proveedores/page.tsx:307-389`). The scorecard explains itself with `title=` and statistical prose ("regla de control estadístico de 3 sigma … desviación absoluta mediana"). Its empty state points to the wrong screen. The supplier "Eliminar" really deactivates ("Su nombre queda reservado"). → T18; also label the button "Desactivar proveedor".

**/impacto, /aprobaciones**
- **U32.** /impacto: the ScreenExplainer pushes the result down, the error state has no retry, and the CTA is wrong (5.1). Jargon: "Tasa de adopción", "Capital inmovilizado". → T19.
- **U33.** /aprobaciones has no page title and is a dead end for non-admins. → T19.

**Settings**
- **U34.** /mi-cuenta is 1,938 lines on one scroll: profile, app config, planning, models, activity, security, linked accounts, WhatsApp, SMS, legal, limits. → A sectioned page with an index (T20).
- U35: /usuarios (5.1).
- **U36.** SCIM, SAML, SSO and IP allowlist are unexplained acronyms. → One-line intros (T21).
- **U37.** The API keys live in Automatización, while `/api` (docs) is hidden until a key exists (`navItems.ts:128`). A user looking for "API" finds nothing. → Draw `/api` always for admins and analysts, and link the two (T10, T22).
- **U38.** /reportes-programados: the empty state is a sentence with no button, there is no toast anywhere, and removing a recipient has no confirmation (`:163, :332`). → T22.

**Inventory setup**
- **U39.** /configurar-inventario stacks five full panels. The last three (signal thresholds, service target, service-level classes) are expert tuning shown to first-timers at the same weight. The title says "Configurar mi inventario" while the menu says "Configurar inventario". → "Ajustes avanzados", folded (T23).
- **U40.** /sincronizacion exposes a raw JSON model config and "incremental / libro de movimientos" modes. "Nueva sincronización" is disabled at 0.5 opacity with a small note. /conteo-fisico is well built: 56 px stepper, offline queue, confirmations. Its category filter is free text, and it shows "Sistema: N" while counting, which can bias a count. → T23.

**Accessibility basics (cross-cutting)**
- Contrast tokens are documented and pass (`globals.css:64-85`, ratios in comments).
- The signal badges carry text, not only colour.
- Gaps:
  - `all: unset` buttons without `:focus-visible`: /pronosticos toolbar, /precision tabs.
  - Icon-only buttons with only `title`: /historial rename save/cancel, the inventory row delete.
  - A 9 px info glyph at 50 % opacity (`inventario/page.tsx:281`).
  - Text under 12 px throughout (R7).
  - The tour card is 360 px wide on a 360 px phone (see §3.3).

## 6. Information architecture

### 6.1 Before (today)

```
Desktop sidebar                          Phone
├─ Panel de compras (/compras)           Tabs: Panel · Pedidos · Inventario · Asistente · Más
├─ Asistente IA                          Más: Proveedores, Pronósticos (+tabs), Mensajes,
├─ Pronósticos                                 Configuración, idioma, tema, instalar, salir
│   tabs: Escenarios* · Historial* · Plan de demanda* · Consenso*   (* = appears only when data allows)
│   (Precisión: parent Pronósticos, no tab; reached from links)
├─ Pedidos  (tab: Impacto)   ← approval inbox hidden here (?view=approvals)
├─ Inventario
│   hidden in "Más acciones": Configurar inventario · Conteo físico · Sincronización
├─ Proveedores*
├─ ── (no heading)
├─ Mis ventas (/ventas)  ← also under Configuración
├─ Fuentes de datos (/archivos) ← also under Configuración; palette calls it "Mis ventas"
├─ Escenarios* (again)
├─ Mensajes* · Qué ha pasado* · 3 modules*
└─ Configuración hub: Mi cuenta · Usuarios · Aprobación de órdenes (rules, not inbox)
     · Organización · Reportes programados · Automatización (API keys, webhooks, retraining)
     · API* (docs; hidden until a key exists) · Instalación · Modelo IA · Módulos
Search: Ctrl+K only, no visible trigger, no phone access, misses 5 screens.
```

### 6.2 After (proposed)

Desktop sidebar, tablet rail (icons + labels; "Más" opens the full sidebar as a drawer), and the phone Más sheet all follow the **same groups**:

```
DIARIO (daily work)
├─ Panel de compras            /compras        phone tab 1
├─ Pedidos  [badge: por aprobar]  /pedidos      phone tab 2   tabs: Pedidos · Por aprobar · Resultados (/impacto)
├─ Inventario                  /inventario     phone tab 3   header: Contar bodega · Conectar mi sistema
├─ Proveedores                 /proveedores                   (muted until suppliers exist, never hidden)
└─ Asistente                   /asistente      phone tab 4
PLANIFICAR
└─ Pronósticos                 /pronosticos    tabs: Precisión del pronóstico · Escenarios · Ajustes del equipo · Plan de demanda · Historial de pronósticos
DATOS
├─ Cargar ventas               /ventas
├─ Fuentes de datos            /archivos
└─ Sincronización              /sincronizacion
EQUIPO
├─ Mensajes                    /mensajes
└─ Registro de actividad       /actividad
──
Configuración hub (grouped): Puesta en marcha (until go-live) · Mi cuenta · Usuarios · Seguridad y acceso ·
   Reglas de aprobación · Organización · Configurar inventario · Reglas de planificación (Wave B T39) ·
   Automatización (Llaves · Webhooks · Reentrenamiento) · API · Reportes programados · Modelo IA · Módulos · Instalación
Search: a visible button in every top bar (phone, tablet, desktop) + a row in Más; reaches every screen.
```

Rules:
1. **One place per screen.** Nothing appears in two groups. The hub links to everything, as an index.
2. **Stable shape.** Every tenant sees the same items. Unavailable ones are muted with "Disponible cuando…".
3. **Daily work first.** Setup lives in the hub. Data intake gets its own group, because uploading sales is a recurring job, not a setting.
4. **Phone tabs.** The phone keeps 4 tabs plus Más. The tabs are the four screens buyers open daily; the Más sheet uses the same groups.

### 6.3 Where the Wave A/B features should appear

| Feature | Where a user looks for it | Proposal |
|---|---|---|
| **Inventory position** (Wave A T1: physical + incoming within L+R drives the signal; `covered_by_incoming`) | On the row that would have alarmed them: /compras and /inventario | Row chip "Cubierto por lo que viene en camino" with `Term id="position"`. Covered rows sort below the urgent ones (display order only). The "Ver por qué" breakdown shows physical + incoming = position. |
| **Implementation checklist / readiness** (Wave B T9/T30, `/implementacion`) | The first day, from the home screen, and again when numbers look wrong | "Puesta en marcha" at the top of the Configuración hub while below go-live. A dismissible card on /compras with the next best step ("Carga tus proveedores para que las cantidades usen tus tiempos reales"). A row in the phone Más sheet. Gone after go-live. The "Supuesto" badges (Wave B T31) link to the step that removes them. |
| **Business profile** (Wave B T48/T51) | Onboarding and Configuración | The first card of "Puesta en marcha". It changes vocabulary and menu emphasis within the §6.2 groups, never the item count. |
| **Planning rules** (Wave B T39) | Configuración, near approval rules and inventory setup | A hub row "Reglas de planificación", next to "Configurar inventario". |

## 7. Design direction and tokens

The direction is to **keep StockAI's visual language**: teal accent `#0F766E` (dark theme `#2BA79A`), deep-teal sidebar `#0C3A40`, cool grey-green surfaces `#F5F7F6`/`#FFFFFF`/`#EEF2F1`, the semáforo colours (`--signal-*`), and the brand and text font variables. Nothing here is a restyle. The work is to make the same language hold at three sizes.

**The one memorable element is the semáforo stripe.** On phone and tablet every product row or card carries a 4 px left edge in its signal colour (`--signal-order-now-fg` / `-order-soon-` / `-ok-` / `-overstock-` / `-sin-datos-`) next to the existing text badge.
- A buyer scrolling a list reads urgency from the edge before reading any word.
- It is the same colour code as the desktop badges, so the phone feels like the same product.
- Everything around it stays quiet: no extra shadows, no gradient washes, no uppercase eyebrows on phone and tablet.

| Token | Phone and tablet (1279 px and below) | Desktop (unchanged) |
|---|---|---|
| `--fs-caption` | 12 px (the floor; nothing smaller) | 12 px |
| `--fs-small` | 13 px | 12 px |
| `--fs-body` | 15 px | 13 px |
| `--fs-section` | 17 px | 15 px |
| `--fs-title` | 20 px | 18 px |
| `--fs-kpi` | 22 px, tabular numerals | 18 px |
| Table header | 12 px, sentence case, weight 600 | 10–11 px uppercase (kept) |
| `--tap-min` / `--tap-primary` | 44 / 48 px | — (pointer) |
| Spacing | 4 px base: 4 · 8 · 12 · 16 · 24 · 32 | same |
| Radius | cards 12, controls 10, chips 999 | as today |
| Motion | transform/opacity only, `--dur-2/3`, reduced-motion respected (`globals.css:837`) | same |

## 8. Pattern set

**P1. Navigation (decision)**
- **Phone (below 700 px): bottom tab bar with 4 destinations + "Más".** Not a drawer. Reasons:
  1. The four daily destinations are known and stable (Panel, Pedidos, Inventario, Asistente).
  2. Tabs sit in the thumb zone; a hamburger sits in the hardest corner to reach one-handed.
  3. Tabs show where you are and keep switching to one tap; a drawer needs two and hides the map.
  4. It is already built and working (`MobileTabBar`, `MoreSheet`, safe-area padding, hide-on-keyboard). The audit found the bar's labels at 10.5 px and the targets fine (56 px).

  Changes: an approvals badge on Pedidos, a search entry, Más grouped as §6.2, labels at 12 px.
- **Tablet (700–1279 px): collapsible navigation rail.** 72 px, with icon over label, the same groups, and "Más" opening the full sidebar as an overlay drawer that does not push content. It replaces both the stretched phone bar at 768 and the 220 px sidebar at 1024. At 1024 it gives 148 px back to content: 952 instead of 804. The top bar keeps the title, search, bell and `⋯`.
- **Desktop (1280 px and up):** today's 220 px sidebar with the manual 48 px collapse, plus a visible search button in the top bar.
- **Why 700/1280:**
  - Every phone in portrait is under 440 px.
  - Every current iPad in portrait is 744 px or more.
  - Phones in landscape (667–932) fall into the tablet tier, which suits their short height better than a bottom bar.
  - The common laptop widths of 1280 and more get the full sidebar.
  - 768 moves from "phone" to "tablet". The existing phone layouts still apply below 700.

**P2. Tables: one component, three renderings (`ResponsiveTable`)**

| Table type | Phone | Tablet | Desktop |
|---|---|---|---|
| Action lists (purchase suggestions, inventory status, POs, suppliers, users) | Card list: title, subtitle, the number the person came for, status, signal stripe; tap → detail sheet with every field and the actions | Columns by priority (P1 always, P2 when the container is 900 px or wider, P3 never); sticky first column; "Ver detalle" for hidden fields | Full table, as today |
| Analytical matrices (forecast by period, precision, consensus, demand-plan versions, ROI by month) | Summary cards (totals, verdict) plus "Ver tabla", which opens `ScrollX` with a sticky first column and edge fades | `ScrollX` with a sticky first column and fades; period columns scroll | Full |
| Admin/logs (activity, API keys, files, reports) | Cards | Priority columns | Full |

**Exact phone fields for the main tables:**

| Table | Card title | Subtitle | Value (right) | Caption / status | Card action | In the detail sheet only |
|---|---|---|---|---|---|---|
| **Inventory status** (/inventario) | Product name | SKU · proveedor | Cobertura in days (e.g. "6 días") | Signal badge + stripe; second line "Stock 340 uds · Pedir 120 uds (10 cajas)" | Tap → detail; "Editar stock" in the sheet footer | Lead time, ROP ("Pedir al llegar a"), colchón (SS), incoming/position, MOQ, case pack, ABC-XYZ, value, margin, warehouse split, "Ver por qué" |
| **Purchase suggestions** (/compras) | Product name | Proveedor · "pedir antes del 18 dic" | Suggested qty with unit/cases, editable stepper (`inputMode="decimal"`) | Signal stripe; line cost | "Agregar al pedido" toggle (48 px) | Coverage, demand/day, lead time, incoming, MOQ/case rounding, "Ver por qué" |
| **Purchase orders** (/pedidos) | OC number | Proveedor · N líneas | Total | Status chip; "Llega el 20 dic" or "3 días de atraso" | Tap → detail with sticky "Registrar llegada" / "Aprobar · Rechazar" | Lines, dates, payment, confirmations, ERP export, invoice |
| **Forecasts** (/pronosticos) | Product name | SKU · "próx. semana" | Forecast qty + unit | 64 px sparkline; "Precisión 87 %" chip | Tap → product view (chart, answers, "Hacer el pedido") | Range low/high, model, metrics, history |

Tablet column priorities for the same tables are listed in §9.

**P3. Filters and toolbars (`FilterBar`)**
- Desktop and tablet: inline search + selects + sort.
- Phone: a search field plus a "Filtros (2)" button that opens a sheet with the same controls and a sticky "Aplicar" / "Limpiar"; active filters show as removable chips under the search.
- Secondary header actions ("Importar factura XML", "Exportar al ERP", downloads) collapse into a "Más" popover at 1279 px and below. Only the primary action stays visible.

**P4. Modals and sheets (`Dialog`, `Popover`)**
- Tablet/desktop: a centered card (sm 420 / md 560 / lg 760) with `max-height: calc(100dvh − 48px)`, an internal scroll area and a sticky footer for actions.
- Phone: a bottom sheet (short content, pickers, confirms) or full screen with a back arrow (forms such as "Nueva orden" or the stock import wizard).
- Menus are anchored popovers on tablet and desktop, and bottom sheets on phone.
- One focus trap, Esc, and safe-area padding everywhere.

**P5. Charts (`ChartFrame`)**
- Height by tier: 240 / 320 / as today.
- Tooltips by tap on touch (`triggerOn: 'click'`, `confine`).
- At most 5 x labels on phone and 8 on tablet.
- 12 px minimum.
- The y unit is always named ("unidades por semana").
- On phone the legend scrolls at the bottom.
- "Ver tabla" renders the same series as a table.

**P6. Help (`Term`, `HelpTip`, `Tooltip`)**
- Every explanation opens by tap, keyboard or hover.
- Every glossary term is wrapped in `<Term>` at first use on a screen.
- The definition is one plain sentence with an example and a link to the help center.
- `title=` is never the only carrier of meaning.

**P7. Forms**
- One column on phone and two at tablet width or more, with labels above fields.
- Quantity and money fields are `type="text" inputMode="decimal"` with the unit as a suffix.
- 16 px input text.
- Errors inline under the field, plus a summary at the top on submit.
- A product is chosen by a picker, never by typing a code.

**P8. Primary actions within thumb reach (`StickyActionBar`)**
- When an action ends a flow, a sticky bar above the tab bar (phone) or at the bottom of the content (tablet) carries the primary action and its context.
- Examples: "Crear orden de compra · 7 productos · ₡1.240.000"; "Registrar llegada"; "Aprobar · Rechazar"; "Esto se ve bien, continuar"; "Simular"; "Guardar cambios".
- One primary per screen.

**P9. Feedback, undo, confirmation**
- Every save shows a toast.
- Reversible actions get "Deshacer" (toast `undoable`).
- Irreversible ones (send to supplier, replace history, grant admin, revoke credentials) use `useConfirm({danger})`, with the consequence in one sentence.
- Never `window.confirm`.

**P10. Touch targets**
- 44×44 minimum for every control at 1279 px and below.
- 48 px for primary actions.
- 8 px between adjacent targets.
- The visible icon can stay small; the hit area grows with padding.

**P11. Typography and spacing:** §7 tokens; no text under 12 px; tabular numerals for quantities and money; sentence case on phone and tablet.

**P12. Safe areas, viewport, keyboard, inputs**
- `viewport-fit=cover` is already set, and every fixed element pads with `env(safe-area-inset-*)`.
- Full-height elements use `100dvh` with a `100vh` fallback. There are 16 `100vh` occurrences today.
- `ComposerDock`/`useKeyboardInset` keep inputs above the on-screen keyboard. The tab bar already hides while the keyboard is up.
- Inputs carry the right `inputMode`, `autocomplete` and `enterKeyHint`.
- No hover-only affordance: reveal-on-hover is limited to `@media (hover:hover) and (pointer:fine)`, as `globals.css:1479` already does for message actions.

## 9. Per-screen target layouts

Phone = below 700 px, tablet = 700–1279 px. Desktop is unchanged unless stated.

**9.1 /compras.**
- Phone:
  - KPI chips (Pedir ya · Pedir pronto · Por llegar; each one filters).
  - Then the urgent list as cards (P2 fields), then "Más herramientas" (folded: presupuesto, plan con restricciones, consejos, transferencias, caja).
  - Sticky "Crear orden de compra · N · total".
  - The "Puesta en marcha" card above the list until go-live (§6.3).
- Tablet:
  - Table columns: P1 product · signal · qty · action; P2 supplier · coverage · order-by; P3 stock · incoming · unit cost · line total.
  - At 1024 a 320 px order summary on the right; at 768 the sticky bar.
- Desktop: the list moves above the panels.

**9.2 /inventario.**
- Phone:
  - Tabs (Qué pedir · Capital parado · Actualizar) as `MobileTabs`.
  - FilterBar (signal, ABC, warehouse), then cards (P2) and the detail sheet.
- Tablet:
  - KPI 3×2 at 768, a strip at 1024.
  - Table: P1 product · signal · coverage · qty to order · action; P2 stock · supplier · lead time; P3 MOQ · ABC-XYZ · value · margin · others.
  - Header entries "Contar bodega" and "Conectar mi sistema"; "Análisis" as a popover.

**9.3 /pedidos.**
- Phone: Por aprobar (approvers), then Por llegar, then Historial, as cards. The detail is full screen with a sticky "Registrar llegada" or "Aprobar · Rechazar".
- Tablet: table P1 OC · supplier · status · total · action; P2 ETA · lines; P3 created · paid. "Más" holds XML/ERP.

**9.4 /pronosticos.**
- Phone: product list (P2 forecast fields). The product view shows the chart (240 px, tap tooltip, y unit), the answer cards and "Hacer el pedido".
- Tablet: at 1024 a 280 px list plus the chart. At 768 a product picker in the header and the chart at full width. The metrics table is P1 model · cost · WAPE; P2 MAE · bias; P3 RMSE · folds, every header a `Term`.

**9.5 /precision · /historial · /plan-de-demanda.**
- Verdict first, then tiles (2 columns on phone, 5 on tablet) with `Term`, then the chart (`svgAxisTicks`, unit), the table with a sticky first column, and the backtest folded.
- /historial: cards on phone; table P1 name · status · date · action.
- /plan-de-demanda: versions as cards; comparison in `ScrollX` with a sticky period column.

**9.6 /consenso · /escenarios.**
- /consenso: tabs as `MobileTabs`; a one-column form with a product picker; tables with priority columns.
- /escenarios: as built on phone, with `ChartFrame`; the tablet keeps the builder and results side by side at 1024 and stacked at 768.

**9.7 /ventas · /archivos.**
- /ventas: the wizard's stacked mapping on phone and tablet; a sticky continue button; the gate jumps to the first open point.
- /archivos: on phone and tablet the source list opens a full detail view; tab "Actualizar archivo"; result tables by priority.

**9.8 /proveedores · scorecard.**
- Supplier cards and a form sheet (one column) on phone; two columns on tablet.
- Scorecard: P1 supplier · on-time % · alerts; P2 lead time p80 · fill rate; P3 rest; help via `HelpTip`; "Cómo se calcula" folded.

**9.9 /impacto · /aprobaciones.**
- /impacto: the hero result first; monthly table by priority; month detail in a sheet; charts in `ChartFrame`.
- Reglas de aprobación: a title, a pointer to "Por aprobar", rules as cards on phone.

**9.10 Hub · /mi-cuenta · /organizacion.**
- The hub as a grouped list on phone and a 2-column grid of groups on tablet.
- /mi-cuenta: sections with `MobileTabs` on phone and a left index on tablet.
- /organizacion: one-column forms.

**9.11 /usuarios.** Users table by priority, plus a separate "Seguridad y acceso" tab. Invite and edit use `Dialog` (a sheet on phone).

**9.12 /automatizacion · /api · /actividad · /reportes-programados.** Tabs on phone and tablet, tables by priority, code in `ScrollX`, filters via `FilterBar`, empty states with actions.

**9.13 /configurar-inventario · /conteo-fisico · /sincronizacion.**
- /configurar-inventario: wizard and gaps first; "Ajustes avanzados" folded; "Zona de riesgo".
- /conteo-fisico: as built (phone-first), checked at the tablet tier; a category picker.
- /sincronizacion: "Modo avanzado" folded; one-column mapping on phone.

**9.14 /asistente · /mensajes · tour · bell.**
- Chat: two panes at 1024; a pushed thread at 768 and on phone.
- Tour: a bottom-sheet card on phone that never covers its anchor; an anchored card on tablet.
- Bell: an anchored 360 px panel on tablet and desktop, a sheet on phone, with the list height from `dvh`.

## 10. Acceptance criteria (automated in `Frontend/tests/responsive.mjs`, plan Task 1)

Routes: every route of §3.1 and §3.2. Widths: 360, 390, 768, 1024 and 1440, unless an item says otherwise.

| # | Criterion | How it is measured |
|---|---|---|
| AC1 | No horizontal page overflow at 360, 390, 768, 1024 (and 1440) | `documentElement.scrollWidth ≤ innerWidth` and `.page-content.scrollWidth ≤ clientWidth + 1` |
| AC2 | Nothing cut off: no visible element past the left or right viewport edge unless inside a sanctioned scroller (`data-scroll-x`, which shows edge fades) | box test against `innerWidth` |
| AC3 | Primary controls at least 44×44 at 1024 and below: tab bar, rail, top bar, sticky action bars, dialogs, `[data-primary-action]` | `getBoundingClientRect` |
| AC4 | Every interactive element at least 24×24 at 1024 and below (WCAG 2.5.8); inline text links exempt | same |
| AC5 | No visible text under 12 px at 1024 and below | computed `font-size` of every text node's parent |
| AC6 | Inputs at least 16 px at phone widths; no `type=number` without `inputmode` | computed style / attributes |
| AC7 | Every dialog opened by the scripted openers fits the viewport, scrolls internally when its content is taller, and is full width at phone widths | geometry + `scrollHeight` |
| AC8 | Fixed bottom chrome never covers content: after scrolling to the end, the last focusable element sits above the top of the tab bar / sticky bar | geometry |
| AC9 | No "pensada para computadora" notice on any route | DOM text |
| AC10 | Navigation per tier: tab bar at 360/390; rail of 64–80 px at 768/1024; sidebar of 220 px at 1440 | DOM + geometry |
| AC11 | No control is reachable only by hover (no interactive element with computed `opacity: 0` at rest) at 1024 and below | computed style |
| AC12 | Cumulative layout shift below 0.1 during load at 390 (no desktop-then-phone flash) | `PerformanceObserver('layout-shift')` |
| AC13 | Desktop unchanged except where a task says so: 1440 screenshots before and after each screen task, with the diff limited to the declared areas | `pixelmatch` diff in Task 27 over the five key screens |
| AC14 | Usability invariants: (a) no `window.confirm` in `src`; (b) every `EmptyState` has an action (type-checked); (c) every `<Term id>` exists in both languages; (d) the command palette covers every route in `navItems.SCREENS`; (e) the menu item count is identical for an empty tenant and a full tenant | static checks in `run_all.mjs --static` |

Manual checks at the wave close, on a real phone or with device emulation and throttling:
- the buyer flow (add, create, send with confirm) and the approver flow, at 390;
- counting stock on a tablet at 768;
- reading one product's forecast with tap tooltips at 1024.

## 11. Out of scope and open questions

- **Out of scope:** a native app; offline mode beyond what `/conteo-fisico` already has; restyling desktop; backend changes.
- **Open questions:**
  - **Q1. Breakpoint.** Do we accept 700 px as the phone/tablet line? iPad mini portrait is 744 and would get the rail. The alternative is 768, where iPad mini gets the phone bar.
  - **Q2. "Asistente" as the fourth phone tab.** It is the voice and chat entry point and works well on a phone. If approvals volume is high, "Por aprobar" could take its place for approvers only. That would be the first role-dependent tab; today the tabs are the same for everyone.
  - **Q3. /aprobaciones rename.** "Reglas de aprobación" changes a label admins know. A redirect is not needed (same route).
