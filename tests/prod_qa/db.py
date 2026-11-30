"""Two small doors the UI flows use to check what really happened.

    python db.py app  "<sql>" [json params]   -> rows of the StockAI database, as JSON
    python db.py erp  "<sql>"                 -> output of psql on the fake customer database

`app` reads the production database through the SSH tunnel (QA_APP_DB_URL, see
README). `erp` runs SQL as the OWNER of the fake customer database on the
server (QA_SSH_KEY, QA_SSH_HOST): the customer changing their own data.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys


def app(sql: str, params: list) -> None:
    import psycopg2
    import psycopg2.extras

    conn = psycopg2.connect(os.environ["QA_APP_DB_URL"], cursor_factory=psycopg2.extras.RealDictCursor)
    conn.autocommit = True
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall() if cur.description else []
    print(json.dumps(rows, default=str))


def erp(sql: str) -> None:
    r = subprocess.run(
        ["ssh", "-i", os.environ["QA_SSH_KEY"], "-o", "BatchMode=yes", os.environ["QA_SSH_HOST"],
         "docker exec -i qa-client-db psql -U postgres -v ON_ERROR_STOP=1 -Atq"],
        input=sql, capture_output=True, text=True, timeout=180)
    if r.returncode:
        sys.stderr.write(r.stderr[-800:])
        sys.exit(1)
    print(r.stdout.strip())


def other(kind: str, sql: str) -> None:
    """SQL on the MySQL or SQL Server customer database, as its owner."""
    run = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".run")
    if kind == "mysql":
        pw = open(os.path.join(run, "mysql_root_password")).read().strip()
        cmd = f"docker exec -i qa-client-mysql mysql -uroot -p'{pw}' -N -B erp"
    else:
        pw = open(os.path.join(run, "mssql_sa_password")).read().strip()
        cmd = f"docker exec -i qa-client-mssql /opt/mssql-tools18/bin/sqlcmd -C -S localhost -U sa -P '{pw}' -d erp -h -1 -W"
    r = subprocess.run(["ssh", "-i", os.environ["QA_SSH_KEY"], "-o", "BatchMode=yes", os.environ["QA_SSH_HOST"], cmd],
                       input="SET NOCOUNT ON;\n" + sql + "\nGO\n" if kind == "mssql" else sql,
                       capture_output=True, text=True, timeout=180)
    if r.returncode:
        sys.stderr.write(r.stderr[-800:])
        sys.exit(1)
    print("\n".join(line for line in r.stdout.splitlines() if line.strip() and "Warning" not in line).strip())


def docker(cmd: str) -> None:
    subprocess.run(["ssh", "-i", os.environ["QA_SSH_KEY"], "-o", "BatchMode=yes", os.environ["QA_SSH_HOST"],
                    f"docker {cmd} qa-client-db"], capture_output=True, text=True, timeout=180)


if __name__ == "__main__":
    kind, sql = sys.argv[1], sys.argv[2]
    if kind == "app":
        app(sql, json.loads(sys.argv[3]) if len(sys.argv) > 3 else [])
    elif kind == "erp":
        erp(sql)
    elif kind in ("mysql", "mssql"):
        other(kind, sql)
    elif kind == "docker":
        docker(sql)
