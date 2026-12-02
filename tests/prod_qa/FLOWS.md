# Production QA flows

Catalogue of the production QA flows in `tests/prod_qa/`. Each flow drives
app.stockai.es through the UI with Playwright (clicks and typing, as a person
would), then checks the production database (or the fake customer database) for
what really happened. Setup, environment and how the flows are run are in
[README.md](README.md). Results of a run are written to `.run/results.jsonl`
and screenshots to `.run/shots/<flow>.png`.

Total: 88 flows in 9 areas. Run the areas in order: each area reads the
state that earlier areas leave in `.run/state.json`.

Terms used below: "ERP" is the fake customer database on the server (Postgres
on port 6543, read as `erp.*`). "App DB" is the StockAI production database,
read through the SSH tunnel. "Screen-only" means the flow checks only what is
on the page or in an API answer, with no database check.

---

## Area 1 - Sources and queries (`node ui/01_sources.mjs`)

11 flows, F01-F11.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F01 | Creates a Postgres source from the form with TLS verify-ca and the CA file, then tests the connection. | App DB: the source row is `connected`, and its stored config does not contain the password in clear text. | Creates the source used by F02-F11. Needs `.run/client_db_password` and `.run/ca.crt`. |
| F02 | Enters a wrong password and tests the connection. | App DB: the row's status is read and reported (not asserted). | Screen must give a human reason with no driver text. |
| F03 | Points a new source at 127.0.0.1, 172.16.1.5 and localhost on port 5432. | App DB: no source named "Interno ..." is `connected`. | Internal hosts must be refused. |
| F04 | A viewer opens Fuentes de datos. | Screen-only. | Viewer sees no add, delete or run button. |
| F05 | Runs `select count(*)` on `erp.ventas` in the query editor. | ERP: the row count on the screen equals the count in the ERP. | Reads the customer data. |
| F06 | Types `delete`, `drop` and a stacked `delete` into the editor. | ERP: `erp.ventas` row count is unchanged. | Each must be refused with the read-only message. |
| F07 | Runs a heavy self-join; a viewer opens Inventario meanwhile. | Screen-only. | The time-limit message must appear within 90 s. |
| F08 | Opens the table browser and sends `ventas` to the editor. | Screen-only. | Lists `erp.ventas` and `erp.inventario`, never system catalogs. |
| F09 | Saves the sales query and presses "Conectar y cargar ventas". | App DB: `sales_syncs` row is `ok`; the dataset's `row_count` equals the ERP's distinct (date, code) count. | Sets the sales dataset used by F10-F11 and F15-F16 (sales in step). |
| F10 | Adds two ERP sales (today and yesterday, a new code) and presses "Sincronizar ahora". | App DB: dataset `row_count` goes from before to before + 2 and equals the ERP count. | Writes to the ERP as its owner (`erp` helper). |
| F11 | Stops the ERP container, syncs (must show a failure), starts it, adds one sale and syncs again. | App DB: the next sync is `ok` and the source is still `connected`. | Stops and starts the ERP Docker container; it is restarted in `finally`. |

## Area 2 - Forecasting from the database (`node ui/02_forecast.mjs`)

7 flows, F12-F18.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F12 | Uses the live dataset from F09 in the wizard and continues with a weekly training. | App DB: a `sessions` row exists on the live dataset; the wizard's product count equals the ERP's. | Refuses to start while another company's job is RUNNING or QUEUED. |
| F13 | Adds the messy "Tienda B" table as a source, runs a query, "Usar como dataset", then the wizard. | Screen-only. | The wizard must explain at least three data problems in words. |
| F14 | Waits for the F12 training and opens Pronósticos for SKU-010. | App DB: forecast keys in `session_results` cover at least the ERP products with 8+ days of sales. Forecast per week is within 0.5x-1.8x of the ERP's real weekly sales. | Waits up to 45 min for the job. |
| F15 | Adds ERP sales for SKU-020 and SKU-021, then "Sincronizar ahora". | App DB: a new `schedule_runs` row with outcome `launched`; its training job completes. | The database change launches the re-forecast by itself. |
| F16 | Presses "Sincronizar ahora" with nothing new in the ERP. | App DB: the count of `launched` schedule runs is unchanged after 60 s. | The screen must say "Sin cambios". |
| F17 | Deletes the sales source that forecasts read. | App DB: the source row still exists. | The screen must explain the refusal. |
| F18 | Archives a weekly forecast in Historial, then restores it through the API. | App DB: `archived_at` is set, then cleared; `session_results` count is unchanged. | Restore is `POST /api/sessions/{id}/restore`. |

## Area 3 - Stock from the database (`node ui/03_stock.mjs`)

7 flows, F19-F25.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F19 | Sets up a stock sync profile on `erp.inventario`, with the columns proposed, and previews it. | App DB: the profile row is saved; the preview does not change `inventory_stock`. | Deletes leftover profiles from earlier runs first (API). |
| F20 | Turns the profile on ("Encender") and runs it. | App DB: every row of `inventory_stock` equals the ERP's `existencia`, except negative rows, which are shown as rejected. | Run must end `success` or `partial`. |
| F21 | Edits SKU-020 in Central to 999 by hand, then runs a sync from another browser. | App DB: after the sync, SKU-020 Central equals the ERP value; the run reports at least one manual overwrite. | Checks that the ERP wins on the next sync. |
| F22 | The ERP stock of SKU-010 and SKU-011 moves by +13; "Sincronizar ahora". | App DB: SKU-010 Central and SKU-011 Norte equal the ERP. | ERP changed directly by the `erp` helper. |
| F23 | Copies `erp.inventario` to a backup table, empties it, then syncs. | App DB: no stock row is zeroed or removed; the run status is `braked`. | The backup is restored into the ERP in `finally`. |
| F24 | A viewer opens Sincronizacion. | Screen-only. | No action buttons; the run API answers 403. |
| F25 | Opens Inventario and reads the product total and the stock-light counts. | App DB: the on-screen total is above 0 and not above the distinct SKUs in `inventory_stock`. | The signal counts are printed, not checked. |

## Area 4 - Buying (`node ui/04_buying.mjs`)

10 flows, F26-F35.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F26 | Opens Compras. | Screen-only. | Creates the two test suppliers through the API if missing; at least one "Aprobar" line must show. |
| F27 | Approves two proposed lines and makes the purchase order. | App DB: one new `inventory_po_log` row with at least two `inventory_po_items`. | Stores the order id. |
| F28 | Enters quantity 0, then -4, then an unknown product code in a manual order. | App DB: no new `inventory_po_log` row. | The screen must warn about the unknown product. |
| F29 | Creates a hard monthly budget if none exists, then orders 900 units at 50. | App DB: no new order row; the screen mentions the budget or cap. | Hard budgets are switched off again in `finally`. |
| F30 | Creates a 10-unit order for SKU-033, receives 4, then receives the rest with "Llegó todo completo". | App DB: SKU-033 Central stock goes 0, +4, +10 exactly. | Stores the order for later flows. |
| F31 | Two people (owner and analyst) press "Llegó todo completo" at the same time. | App DB: SKU-034 Central stock rises by exactly 20 once. | Two browsers, two sessions. |
| F32 | Types 50 received against an order of 5. | App DB: SKU-035 Central stock is unchanged. | The screen must say the quantity exceeds the order. |
| F33 | Tries to cancel the received order through the API (expects 409), then cancels an open order on screen. | App DB: the open order's `cancelled_at` is set. | The received order must answer 409. |
| F34 | Sends an order to a supplier with no e-mail and no phone. | App DB: the order's `sent_at` stays empty. | The screen must say it was not sent. |
| F35 | A viewer opens Pedidos. | Screen-only. | No order buttons; a write API call answers 403. |

## Area 5 - Suppliers, warehouses, counts (`node ui/05_suppliers_wh.mjs`)

8 flows, F37-F44. There is no F36.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F37 | Adds a supplier with e-mail, ERP code, lead time 12 days and terms "Contado". | App DB: the `suppliers` row has the e-mail and 12 days. | Stores the supplier for F39. |
| F38 | Adds a supplier with the same name again. | App DB: still one supplier with that name. | The screen must say it already exists. |
| F39 | Edits the supplier and empties its e-mail and notes. | App DB: e-mail and notes are null; lead time is still 12. | Checks that an empty field really empties. |
| F40 | Tries a transfer of 1000 more than Central has (API). | App DB: Central stock is unchanged. | The API must answer 422 `transfer_insufficient_stock`. |
| F41 | Creates a transfer of 3 SKU-041 from Central to Norte, then receives it. | App DB: Central goes down by exactly 3 and Norte up by exactly 3. | |
| F42 | Records a loss larger than the stock (refused), then a loss of 2. | App DB: Central stock falls by exactly 2. | The large loss must answer 422. |
| F43 | Starts a physical count, sets one line to stock + 7 (API), closes it, applies it, then applies it again. | App DB: SKU-043 stock rises by exactly 7; the second apply changes nothing. | |
| F44 | Company B calls A's supplier, order, source, query and session by guessed ids. | App DB: A's supplier name is not changed to "hack". | Every call must answer 404 or 403. |

## Area 6 - People, roles, keys, ceilings, hostile input (`node ui/06_people.mjs`)

10 flows, F45-F54.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F45 | Invites a person from Usuarios as analyst. | App DB: the `users` row exists with role analyst. | The invite address is `@stockai.demo`, never delivered. The status is printed. |
| F46 | The admin sets the analyst to inactive while the analyst's screen is open; the analyst then tries to write and read. | App DB: the analyst's status is `inactive`; the write and read answer 401; no "zombie" supplier exists. | The analyst is set back to active in `finally`. |
| F47 | The admin demotes the analyst to viewer (API); the analyst tries to write. | Screen-only plus API. The DB role is not read. | The write must answer 403 and the add button must be gone. Role restored in `finally`. |
| F48 | Creates an API key on screen, uses it to read and to write, then revokes it. | App DB: the key row is looked up by name (reported, not asserted). | Read key: write is refused; read after revoke must answer 401. Leftover keys are deleted. |
| F49 | Company B (free) fills to its 100-product ceiling, then sends 12 creates at once. | App DB: company B has at most 100 distinct SKUs. | Refusals must carry `PLAN_LIMIT_REACHED`. Adds about 100 test SKUs to company B. |
| F50 | Six wrong passwords for each of two addresses on the login screen. | Screen-only. | Both messages must be the same and must mention waiting. Uses up the sign-in limit (see Known limits). |
| F51 | Puts a product name with HTML and a spreadsheet formula into the ERP, syncs, shows the stock, exports CSV. | ERP: the test row is inserted and then deleted. Screen: the HTML is shown as text and the export is not a live formula. | Writes to the ERP as its owner. |
| F52 | Makes a write key and calls the MCP tool `create_purchase_order` without `confirm`. | App DB: no new `inventory_po_log` row. | The answer must say nothing was executed. The key is deleted at the end. |
| F53 | Reads the lines of an existing order through the API. | None. The ERP statement it runs changes nothing (`WHERE false`). | Its name says "deleted product" but the flow does not delete anything. |
| F54 | Opens 17 main screens as admin, analyst and viewer. | Screen-only. | Each screen must have at least 120 elements and no error text. |

## Area 7 - Other database engines (`node ui/07_connectors.mjs`)

10 flows: F55-F59 for MySQL and F60-F64 for SQL Server. The same five steps
run for each engine, so the table is shown once, with the ids per engine.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F55 / F60 | Creates a source for the engine (TLS required, read-only user) and tests it. | App DB: the source is `connected`; the TLS stage is printed. | MySQL port 3316; SQL Server port 14333. |
| F56 / F61 | Runs a count on `ventas` in the editor, then a DELETE. | Customer DB: the count on screen equals the customer database count (read through `db.py`). | The DELETE must be refused. |
| F57 / F62 | Saves the sales query and connects and loads the sales. | App DB: `sales_syncs` is `ok`; the dataset `row_count` equals the customer database count. | |
| F58 / F63 | Adds two sales to the customer `ventas` and presses "Sincronizar ahora". | App DB: the dataset `row_count` goes up by exactly 2. | Writes to the customer database as its owner. |
| F59 / F64 | Proposes the stock table and saves the preview. | Customer DB: the "rows read" in the preview equals the customer `inventario` count. | The check that the preview writes nothing is not made here. |

## Area 8 - Cloud files (`node ui/08_cloud_files.mjs`)

5 flows, F66-F70. There is no F65.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F66 | Adds a link to a workbook published on the QA file server and checks it twice (65 s apart). | App DB: the source is kind `url` and has a target dataset; the dataset has 12,900 rows. | Needs the `qa-files` container (`QA_FILES_URL`). |
| F67 | Adds two days to the workbook and checks twice. | App DB: the dataset has 12,950 rows. | |
| F68 | Publishes an empty workbook and checks twice. | App DB: the dataset row count is unchanged; the last file is `held` or `rejected`. The screen explains the hold. | The good workbook is restored in `finally`. |
| F69 | Changes the source link to a file that does not exist (404) and checks once. | App DB: the source records an error code, or the screen names the missing file. | The original link is restored in `finally`. |
| F70 | Adds Google's public sample sheet link and checks twice. | App DB: a file row exists for the source, with its row count and status. | Needs the server to reach Google. |

## Area 9 - Features of 2026-11-30 (`node ui/09_new_features.mjs`)

20 flows, F80-F99.

| Flow id | What the user does | What is checked in the database | Notes |
|---|---|---|---|
| F80 | A viewer and an analyst look at the optional modules; the admin switches all three on. | App DB: non-admins cannot switch modules; after the admin, the three module keys are enabled. | Off-module API calls must answer 409 `module_not_enabled`. |
| F81 | Imports a 120-run quality CSV, maps the columns and reads the analysis. | App DB: the dataset has 120 runs and an analysis with status `ok`. | Temperature must be the first influence; lot LOT-77 must be flagged as worst. |
| F82 | Imports a supplier quote CSV, reviews it, confirms it and compares it with the last price paid. | App DB: a quote row for the supplier and three lines matched by exact code, with prices 1.7 and 0.8. | |
| F83 | Opens pricing; adds a competitor price and a logged price. | App DB: analysis status `no_price_column`; no elasticity rows; competitor price 5.5 and logged price 6.25 stored; sale prices in `inventory_stock` unchanged. | The ERP feed has no price column, so no recommendation is shown. |
| F84 | Sets shelf life on SKU-004, records a lot that expires in 10 days, reads the money at risk. | App DB: the lot row has the expiry date and the on-hand quantity; value at risk equals units times cost 4. | PRODUCT DEFECT seen 2026-11-30: a PATCH of shelf life answers 200 and leaves it empty, so the flow sets it with SQL and reports the defect. |
| F85 | Plans a 20% promotion on SKU-020 for 8 days and reads the product's reasons. | App DB: the promotion row has the dates, 20% and the SKU in scope. The product's reasons (API) show one promotion. | The reasons are read through the API, not a table. |
| F86 | Presses "Sugerir parecidos" for a new product. | App DB: `sku_analogies` row count is unchanged. | The setup sets category and brand on five SKUs by SQL. |
| F87 | Uploads an e-invoice (CFDI) for order 5 with one dearer line, confirms it, then uploads the same file again. | App DB: the invoice goes draft, then confirmed and linked to the order; the line has 10 received at 2.4; the order is `received`; the repeat adds no row. | |
| F88 | Opens online stores: Shopify as Beta, the others say what is missing, a made-up shop is probed. | App DB: the connection count is unchanged after the probe; the test rows are deleted. | |
| F89 | Follows the new-source panel hint for Google Sheets. | Screen-only. | Lands on /sincronizacion with the link form open. |
| F90 | The admin changes the analyst to viewer; the analyst reloads. | App DB: the role is viewer. The analyst's page shows no "Agregar proveedor" after reload. | Fix check for F47. The analyst's role is restored in cleanup. |
| F91 | If a sales sync is blocked, presses "Reanudar". | App DB: the sync is no longer blocked and has no error code. | Skipped when no sync is blocked. |
| F92 | Uploads empty, wrong, text-only and corrupt quality and procurement files. | App DB: quality datasets and runs, and procurement quotes and lines, are unchanged. | Each file must be refused with a message in words. |
| F93 | Uploads a non-CFDI XML and a DOCTYPE XML; sends a promotion ending before it starts; an expired lot; competitor prices of 0 and negative. | App DB: no invoice row; no promotion with end before start; the counted tables are unchanged. | The API must answer 422. |
| F94 | A viewer reads the new screens and tries to write; an analyst writes a competitor price. | App DB: the viewer changes nothing in the listed tables; the analyst's price row exists with the analyst as creator. | The analyst's test row is deleted. |
| F95 | The admin switches all three modules off, checks the menu and API, then switches them on. | App DB: modules off and then on; three module rows; quality, procurement and pricing rows are identical before and after. | Data must survive. |
| F96 | Walks the new screens in English and Portuguese. | Screen-only. | No raw i18n key and no Spanish words in English. |
| F97 | Walks the new screens at phone width (390 x 844). | Screen-only. | No horizontal scroll; main buttons reachable; console errors collected. |
| F98 | Deletes a quote, a promotion, a lot, and discards a draft invoice. | App DB: the quote and its lines are gone; the promotion is gone and the status row is restored; the lot is gone; drafts go down by one. | |
| F99 | Deletes the quality dataset on screen, removes the test rows, and switches the modules off. | App DB: no quality datasets, runs or analyses remain; no module is enabled. | Cleanup flow. |

---

## Re-running a single flow

Every area file reads `QA_ONLY`, a comma-separated list of flow ids, and runs
only those:

```bash
cd tests/prod_qa
QA_ONLY=F12 node ui/02_forecast.mjs
QA_ONLY=F07,F08 node ui/01_sources.mjs
QA_ONLY=F61 QA_HEADED=1 node ui/07_connectors.mjs   # watch it run
```

A flow reads what earlier flows left in `.run/state.json` (the source id,
the sales dataset, the session). Running a flow alone works only after the
flows it depends on have run once on the same state, for example F10 needs
F09, and F14 needs the training from F12.

## Known limits

* **Sign-in rate limit:** 5 sign-ins per address per 5 minutes. Browser
  sessions are kept in `.run/session-*.json` for 10 minutes to stay under it.
  F50 deliberately sends 12 wrong passwords and uses up the limit for its
  addresses; wait 5 minutes before the next area.
* **One node run at a time:** the flows share the production database and the
  one-job-at-a-time worker. Do not run two areas at once, and check that no
  customer's training is queued before area 2 (F12 refuses otherwise).
* **Long waits:** F14 waits up to 45 minutes for a training; F11, F16 and F68
  deliberately wait for syncs or time to pass.
* **Fake customer databases:** F01-F11 and F13-F18 need the Postgres customer
  database on the server (port 6543). Area 7 needs the MySQL (port 3316) and SQL
  Server (port 14333) containers, built from `client_db/erp_mysql.sql` and
  `client_db/erp_mssql.sql`. Area 8 needs the `qa-files` container (port 8099).
  Areas 3, 6 and 9 also read or write the Postgres ERP. The README
  describes how to recreate the Postgres database
  (`client_db/make_client_db.sh`, step 1 of "Running it") and does not yet
  describe the MySQL, SQL Server or `qa-files` containers. Their secrets are in
  `.run/mysql_password`, `.run/mysql_root_password`, `.run/mssql_password` and
  `.run/mssql_sa_password`.
* **Gaps in the README run list:** the README's step 3 lists areas 1-6 only.
  Areas 7, 8 and 9 run the same way (`node ui/07_connectors.mjs` and so on)
  and need the containers above.
* **Permissions:** the test companies are created by `accounts.py setup`
  and erased by `accounts.py teardown`; a flow never creates a real company.

## Last results

Results of a run are appended, one JSON line per flow, to
`tests/prod_qa/.run/results.jsonl` (fields: `area`, `id`, `title`, `result`
PASS/FAIL/ERROR, `note`, `secs`, `at`). Screenshots are in
`tests/prod_qa/.run/shots/`. Blank-screen events (a screen that never paints)
are logged to `tests/prod_qa/.run/blank_screens.jsonl`.

* Area 1 (sources): `.run/results.jsonl`, area `01 sources`
* Area 2 (forecast): `.run/results.jsonl`, area `02 forecast`
* Area 3 (stock): `.run/results.jsonl`, area `03 stock`
* Area 4 (buying): `.run/results.jsonl`, area `04 buying`
* Area 5 (suppliers and warehouses): `.run/results.jsonl`, area `05 suppliers & warehouses`
* Area 6 (people and security): `.run/results.jsonl`, area `06 people & security`
* Area 7 (MySQL and SQL Server): `.run/results.jsonl`, area `07 connectors`
* Area 8 (cloud files): `.run/results.jsonl`, area `08 cloud files`
* Area 9 (new features): `.run/results.jsonl`, area `09 new features`
