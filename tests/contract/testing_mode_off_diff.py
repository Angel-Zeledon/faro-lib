"""TESTING_MODE off: Python vs Rust on every ported write, suspended tenant; ceilings; daily API ceiling."""
import json
import re
import sys
import time

sys.path.insert(0, "C:/Users/Jahir/Documents/forecasting/tests/contract")
import contract_test as h
import psycopg2

PY, RS, A = "http://127.0.0.1:8111", "http://127.0.0.1:8112", "/api/v1"
env = h.read_env_file("C:/Users/Jahir/Documents/forecasting/.claude/worktrees/rust-a/backend/.env")
secret = env["SECRET_KEY"]
db = psycopg2.connect("postgresql://postgres:postgres@localhost:5547/m1")
db.autocommit = True
h.VERIFY_DB = db
cur = db.cursor()
orig = h.http


def http(base, m, p, **k):
    r = orig(base, m, p, **k)
    if p.endswith("/auth/signup") or p.endswith("/auth/register"):
        try:
            cur.execute("UPDATE tenants SET tier='corporate' WHERE id=%s", (r.body["data"]["tenant"]["id"],))
        except Exception as e:
            print("lift", e, r.status, r.body)
    return r


h.http = http
fx = h.make_fixture(PY, secret)
cur.execute("SELECT tier FROM tenants WHERE id=%s", (fx.tenant_id,))
print("tier", cur.fetchone(), "tokens", list(fx.tokens))
spec = json.load(open(sys.argv[1], encoding="utf-8"))


def code(r):
    b = r.body
    if isinstance(b, dict):
        e = b.get("error_code") or (b.get("error") or {}).get("code") if not isinstance(b.get("error"), str) else b.get("error")
        d = b.get("detail")
        if isinstance(d, dict):
            d = d.get("code") or json.dumps(d)[:80]
        if isinstance(d, list):
            d = "validation"
        return e or d or sorted(b)[:3]
    return str(b)[:60]


def run(label, methods, whos, skip):
    n = bad = skipped = 0
    for path, ops in spec["paths"].items():
        for m in ops:
            M = m.upper()
            if M not in methods or skip(path):
                continue
            url = re.sub(r"\{[^}]+\}", "nope-1", path)
            for who in whos:
                b = {} if M in ("POST", "PUT", "PATCH") else None
                rs = orig(RS, M, url, token=fx.tokens[who], body=b)
                if rs.status in (404, 405) and isinstance(rs.body, dict) and rs.body.get("detail") in ("Not Found", "Method Not Allowed"):
                    skipped += 1
                    break
                py = orig(PY, M, url, token=fx.tokens[who], body=b)
                n += 1
                if (py.status, code(py)) != (rs.status, code(rs)):
                    bad += 1
                    print(f"  DIFF {label} {M} {path} [{who}] py={py.status} {code(py)} rs={rs.status} {code(rs)}")
    print(label, "compared", n, "diffs", bad, "not in rust", skipped, flush=True)


def noauth(p):
    return any(x in p for x in ("/auth/", "/billing", "/learning", "/trial", "/scim", "/oauth")) or p.endswith("/tenant")


W = ("POST", "PUT", "PATCH", "DELETE")
whos = ("admin", "analyst", "viewer", "key_read", "key_write")
run("active/empty-body", W, whos, noauth)
cur.execute("UPDATE tenants SET trial_ends_at = now() - interval '1 day' WHERE id=%s", (fx.tenant_id,))
run("suspended/writes", W, whos, noauth)
run("suspended/reads", ("GET",), ("viewer", "key_read"), lambda p: noauth(p) or "export" in p or "stream" in p)
cur.execute("UPDATE tenants SET trial_ends_at = NULL, tier='free' WHERE id=%s", (fx.tenant_id,))


def pair(label, m, p, body=None, who="admin"):
    rs = orig(RS, m, p, token=fx.tokens[who], body=body)
    py = orig(PY, m, p, token=fx.tokens[who], body=body)
    pp = py.body.get("params") if isinstance(py.body, dict) else None
    rp = rs.body.get("params") if isinstance(rs.body, dict) else None
    ok = (py.status, code(py)) == (rs.status, code(rs)) and pp == rp
    print("OK  " if ok else "DIFF", label, "| py", py.status, code(py), pp, "| rs", rs.status, code(rs), rp, flush=True)


for i in range(100):
    r = orig(PY, "PUT", f"{A}/inventory/stock/T{i:03d}", token=fx.tokens["admin"], body={"current_stock": 1})
print("100th", r.status, code(r))
pair("max_skus PUT stock", "PUT", f"{A}/inventory/stock/OVER1", {"current_stock": 1})
pair("max_locations PUT stock", "PUT", f"{A}/inventory/stock/T001", {"current_stock": 1, "warehouse": "Otra"})
pair("max_locations create warehouse", "POST", f"{A}/inventory/warehouses", {"name": "Otra"})
pair("api key create on free", "POST", f"{A}/api-keys", {"name": "x", "scope": "read"})
pair("webhooks list on free", "GET", f"{A}/webhooks")
for i in range(4):
    orig(PY, "POST", f"{A}/sessions", token=fx.tokens["admin"], body={"name": f"s{i}"})
pair("max_sessions", "POST", f"{A}/sessions", {"name": "over"})
pair("entitlements", "GET", f"{A}/entitlements")
pair("key read on free", "GET", f"{A}/inventory/stock", who="key_read")
pair("key write on free", "POST", f"{A}/inventory/suppliers", {"name": "z"}, who="key_write")
cur.execute("UPDATE tenants SET tier='paid' WHERE id=%s", (fx.tenant_id,))
pair("key read paid", "GET", f"{A}/inventory/stock", who="key_read")
time.sleep(2)
cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name='api_usage_daily'")
cols = [c[0] for c in cur.fetchall()]
cur.execute("SELECT * FROM api_usage_daily WHERE tenant_id=%s LIMIT 5", (fx.tenant_id,))
print(cols, cur.fetchall())
for c in cols:
    if c in ("calls", "requests", "count", "ok_count"):
        cur.execute(f"UPDATE api_usage_daily SET {c} = 1000000 WHERE tenant_id=%s", (fx.tenant_id,))
pair("key read after tenant day spent", "GET", f"{A}/inventory/stock", who="key_read")
pair("key write after tenant day spent", "POST", f"{A}/inventory/suppliers", {"name": "q"}, who="key_write")
h.erase_fixture(PY, fx)
