"""Throwaway companies for the production UI flows.

    python accounts.py setup      -> company A (plan `pro`: admin, analyst, viewer) and B (free, admin)
    python accounts.py teardown   -> erases both companies through the app (DELETE /tenant)

The sign-up is a real one through the API. Two things are done in the database
because no inbox exists for `@stockai.demo` addresses (the mail transport refuses
that domain, so the accounts can reach nobody): the e-mail is marked verified,
and the invited people get the known password. Company A is put on `pro` the
way a paying customer is (the column is set; there is no checkout).
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from pathlib import Path

import httpx
import psycopg2

HERE = Path(__file__).resolve().parent
RUN = HERE / ".run"
RUN.mkdir(exist_ok=True)
BASE = os.environ.get("QA_BASE_URL", "https://app.stockai.es") + "/api"
PW = os.environ.get("QA_PASSWORD", "Qa-Prod-2026!x7")
sys.path.insert(0, str(HERE.parents[1]))


def db():
    c = psycopg2.connect(os.environ["QA_APP_DB_URL"])
    c.autocommit = True
    return c.cursor()


def api(method, path, token=None, body=None):
    h = {"Authorization": f"Bearer {token}"} if token else {}
    r = httpx.request(method, BASE + path, json=body, headers=h, timeout=60)
    try:
        return r.status_code, r.json()
    except ValueError:
        return r.status_code, r.text


def login(email):
    st, b = api("POST", "/auth/login", body={"email": email, "password": PW})
    assert st == 200, (st, b)
    return b["data"]["access_token"]


def signup(cur, tag):
    email = f"qa-{tag}-{uuid.uuid4().hex[:6]}@stockai.demo"
    st, b = api("POST", "/auth/signup", body={
        "email": email, "password": PW, "full_name": f"QA {tag.upper()}", "tenant_name": f"QA empresa {tag.upper()}",
        "whatsapp_number": "+1555010" + str(uuid.uuid4().int % 10000).zfill(4), "accept_terms": True})
    assert st == 201, (st, b)
    tid, uid = b["data"]["tenant"]["id"], b["data"]["user"]["id"]
    cur.execute("UPDATE users SET email_verified = TRUE, status = 'active' WHERE id = %s", (uid,))
    return {"email": email, "tenant_id": tid, "user_id": uid}


def setup():
    from backend.auth.password import hash_password
    cur = db()
    s = {"run": uuid.uuid4().hex[:6]}
    s["A"], s["B"] = signup(cur, "a"), signup(cur, "b")
    cur.execute("UPDATE tenants SET tier = 'pro' WHERE id = %s", (s["A"]["tenant_id"],))
    tok = login(s["A"]["email"])
    for role in ("analyst", "viewer"):
        email = f"qa-{role}-{s['run']}@stockai.demo"
        st, b = api("POST", "/users", tok, {"email": email, "role": role, "full_name": f"QA {role}"})
        assert st == 201, (st, b)
        uid = b["data"]["user"]["id"]
        cur.execute("UPDATE users SET status='active', email_verified=TRUE, hashed_password=%s, has_password=TRUE "
                    "WHERE id=%s", (hash_password(PW), uid))
        s["A"][role] = {"email": email, "user_id": uid}
    (RUN / "state.json").write_text(json.dumps(s, indent=1))
    print(json.dumps(s, indent=1))


def teardown():
    s = json.loads((RUN / "state.json").read_text())
    for k in ("A", "B"):
        try:
            st, b = api("DELETE", "/tenant", login(s[k]["email"]), {"confirm": "DELETE"})
            print(k, st)
        except AssertionError as e:
            print(k, "could not sign in to erase:", e)
    cur = db()
    for k in ("A", "B"):
        cur.execute("SELECT count(*) FROM users WHERE tenant_id = %s", (s[k]["tenant_id"],))
        print(k, "users left:", cur.fetchone()[0])


if __name__ == "__main__":
    {"setup": setup, "teardown": teardown}[sys.argv[1]]()
