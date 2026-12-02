# Production QA: user flows against app.stockai.es, fed by a database

Fifty-odd flows a person really does, run **in production** through the UI
(Playwright clicking the real screens), each one checked afterwards in the
production database. Every flow uses a **database as the data source** — never
an uploaded CSV/Excel — because that is how the owner wants StockAI used: the
customer's ERP is read directly, and forecasts and stock follow it as it changes.

The flows try to break things on purpose: wrong passwords, internal hosts,
destructive SQL, a runaway query, the customer's database going down, its
password rotated, a column renamed, a table emptied by mistake, two people
pressing the same button at once, another company guessing ids, a deactivated
person with an open session, plan ceilings raced in parallel, and so on.

**FLOWS.md** lists every flow: who does it, the clicks, what must be seen and
what is checked in the database. Results of a run go to `.run/results.jsonl`
and screenshots to `.run/shots/<flow>.png`.

## What it needs

| Piece | Where | Why |
|---|---|---|
| SSH key to the production server | `QA_SSH_KEY` (path), `QA_SSH_HOST` (`root@<ip>`) | to run the fake customer database and change its data like the customer would |
| Tunnel to the production database | `ssh -N -L 15433:<faro-db-1 ip>:5432 root@<ip>` | the checks read the real rows |
| `QA_APP_DB_URL` | `postgresql://faro:<password>@127.0.0.1:15433/faro` (password in `/opt/stockai/deploy/.env`) | same |
| Python | `backend/.venv` (psycopg2, httpx) | `db.py`, `accounts.py` |
| Node + Playwright | `Frontend/node_modules` | the flows |

Nothing secret is committed: passwords and certificates live in `.run/`
(gitignored) and in environment variables.

## Running it

```bash
cd tests/prod_qa

# 1. The fake customer database (Postgres 16 with TLS, its own CA, a read-only
#    user and an invented ERP: 61 products, ~62k daily sales since 2025-05,
#    stock in two warehouses, plus a messy table). Runs on the server, port 6543.
python -c "import secrets;print(secrets.token_urlsafe(24))" > .run/client_db_password
python -c "import secrets;print(secrets.token_urlsafe(24))" > .run/client_db_root_password
scp client_db/erp.sql client_db/make_client_db.sh "$QA_SSH_HOST":/root/
ssh "$QA_SSH_HOST" "cp /root/erp.sql /root/qa-erp.sql; ROOTPW='$(cat .run/client_db_root_password)' ROPW='$(cat .run/client_db_password)' bash /root/make_client_db.sh"
scp "$QA_SSH_HOST":/root/qa-client/certs/ca.crt .run/ca.crt

# 2. Two throwaway companies: A (plan pro: admin, analyst, viewer) and B (free).
../../backend/.venv/Scripts/python.exe accounts.py setup

# 3. The flows, area by area (each area builds on the previous one).
node ui/01_sources.mjs        # F01-F11  connecting the database, queries, keeping sales in step
node ui/02_forecast.mjs       # F12-F18  training from the database, re-forecast when it changes
node ui/03_stock.mjs          # F19-F25  stock read from the database
node ui/04_buying.mjs         # F26-F36  orders, budgets, receptions
node ui/05_suppliers_wh.mjs   # F37-F44  suppliers, warehouses, transfers, losses, counts
node ui/06_people.mjs         # F45-F54  people, roles, keys, other companies, ceilings
# one flow only:  QA_ONLY=F07 node ui/01_sources.mjs      watch it:  QA_HEADED=1

# 4. Clean up: both companies erased through the app; the customer database removed.
../../backend/.venv/Scripts/python.exe accounts.py teardown
ssh "$QA_SSH_HOST" "docker rm -f qa-client-db; rm -rf /root/qa-client"
```

## Areas 7 and 8: MySQL, SQL Server and the cloud Excel

`client_db/make_other_dbs.sh` recreates the other fake customer systems on the
server (MySQL 8.4 on 3316, SQL Server 2022 on 14333, an nginx serving
`ventas.xlsx` on 8099), with passwords from the environment. SQL Server alone
takes 2.2 GB of the server's memory: create them for a run, remove them after
(`docker rm -f qa-client-mysql qa-client-mssql qa-files`). The catalogue of
every flow is `FLOWS.md`.

## Rules the flows keep

* **Production is shared.** No load test: concurrency is a handful of requests
  at once, never a flood. A training is small (55 products, one grain) and the
  worker runs one job at a time, so check that no customer's training is
  waiting before area 2.
* **Sign-ins are limited** to 5 per address per 5 minutes; the flows keep a
  browser session per person in `.run/session-*.json` for 10 minutes.
* The throwaway companies use `@stockai.demo` addresses: the mail transport
  refuses that domain, so nothing reaches anybody.
* A flow that fails because the **product** is wrong is a defect to fix; one that
  fails because a screen's words changed is the flow to update. Each failure
  note says which it is when it can.
