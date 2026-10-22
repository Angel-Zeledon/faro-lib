"""File drop against a REAL S3-compatible server — skipped unless one is named.

The S3 transport is signed by hand (SigV4 over httpx), and the in-process fake in
test_file_drop_transports.py accepts any signature: it proves the requests are
shaped, not that a real server takes them. This file runs the whole poller —
`service.poll` through the real `open_transport`, no monkeypatched transport —
against MinIO (or any S3-compatible server):

    STOCKAI_LIVE_MINIO_URL=http://127.0.0.1:9100 \
    STOCKAI_LIVE_MINIO_ACCESS_KEY=... STOCKAI_LIVE_MINIO_SECRET_KEY=... \
    python -m pytest tests/test_file_drop_minio_live.py -q

Each test works in a bucket of its own, created here and left behind (the server
is a throwaway; nothing is deleted from it but what the product itself moves).
A loopback endpoint is a private address, so the tests turn on the installation
switch that allows one (`SQL_SOURCES_ALLOW_PRIVATE_HOSTS`) instead of weakening
the SSRF guard.
"""

from __future__ import annotations

import gzip
import json
import logging
import os
from urllib.parse import quote
from uuid import uuid4
from xml.etree import ElementTree

import httpx
import pytest

from backend.config import settings
from backend.db.connection import execute, query, query_one
from backend.file_drop import service
from backend.file_drop.transports import sign_v4

ENDPOINT = os.environ.get("STOCKAI_LIVE_MINIO_URL", "").rstrip("/")
ACCESS_KEY = os.environ.get("STOCKAI_LIVE_MINIO_ACCESS_KEY", "minioadmin")
SECRET_KEY = os.environ.get("STOCKAI_LIVE_MINIO_SECRET_KEY", "minioadmin")
REGION = "us-east-1"

pytestmark = pytest.mark.skipif(not ENDPOINT, reason="STOCKAI_LIVE_MINIO_URL not set")

CSV = b"date,sku,qty\n2026-01-01,A,1\n2026-01-02,B,2\n2026-01-03,C,3\n2026-01-04,D,4\n"
MORE = CSV + b"2026-01-05,E,5\n2026-01-06,F,6\n"


# ── A minimal S3 client for the test's own side of the bucket ────────────────

class Bucket:
    """What the company does: create the bucket, drop files, look at it."""

    def __init__(self, name: str):
        self.name = name
        self._http = httpx.Client(timeout=30)

    def _call(self, method: str, key: str = "", query_s: str = "", body: bytes = b"",
              headers: dict | None = None) -> httpx.Response:
        path = f"/{self.name}" + (f"/{quote(key, safe='/-_.~')}" if key else "")
        url = f"{ENDPOINT}{path}{'?' + query_s if query_s else ''}"
        signed = sign_v4(method, url, region=REGION, access_key=ACCESS_KEY,
                         secret_key=SECRET_KEY, payload=body, headers=headers)
        return self._http.request(method, url, content=body or None, headers=signed)

    def create(self) -> None:
        resp = self._call("PUT")
        assert resp.status_code == 200, resp.text

    def put(self, key: str, body: bytes, headers: dict | None = None) -> None:
        resp = self._call("PUT", key, body=body, headers=headers)
        assert resp.status_code == 200, resp.text

    def get(self, key: str) -> bytes | None:
        url = f"{ENDPOINT}/{self.name}/{quote(key, safe='/-_.~')}"
        headers = sign_v4("GET", url, region=REGION, access_key=ACCESS_KEY, secret_key=SECRET_KEY)
        with self._http.stream("GET", url, headers=headers) as resp:
            if resp.status_code == 404:
                return None
            assert resp.status_code == 200
            return b"".join(resp.iter_raw())        # the stored bytes, never decoded

    def keys(self) -> list[str]:
        resp = self._call("GET", query_s="list-type=2")
        assert resp.status_code == 200, resp.text
        root = ElementTree.fromstring(resp.content)
        ns = root.tag.partition("}")[0] + "}"
        return sorted(c.findtext(f"{ns}Key") for c in root.iter(f"{ns}Contents"))

    def close(self) -> None:
        self._http.close()


# ── Fixtures ─────────────────────────────────────────────────────────────────

@pytest.fixture()
def minio(test_tenant, registered_user, monkeypatch):
    """A fresh bucket and a source watching its `in/` prefix (min age 0)."""
    monkeypatch.setattr(settings, "sql_sources_allow_private_hosts", True)
    bucket = Bucket(f"fd-{uuid4().hex[:20]}")
    bucket.create()
    tid, uid = test_tenant["id"], registered_user["user"]["id"]

    def make(**overrides) -> dict:
        body = {"name": f"minio-{uuid4().hex[:6]}", "kind": "s3",
                "config": {"bucket": bucket.name, "endpoint": ENDPOINT, "region": REGION,
                           "prefix": "in"},
                "secrets": {"access_key": ACCESS_KEY, "secret_key": SECRET_KEY},
                "min_age_seconds": 0, "file_pattern": "*.csv"}
        body.update(overrides)
        return service.create_source(tid, uid, body)

    src = make()

    def look(source=None) -> dict:
        return service.poll(service.get_source(tid, (source or src)["id"]))

    def ledger(source=None) -> list[dict]:
        return query("SELECT remote_name, status, reason_code, moved FROM file_drop_files "
                     "WHERE source_id = %s ORDER BY seen_at, remote_name", ((source or src)["id"],))

    yield {"tid": tid, "uid": uid, "src": src, "bucket": bucket, "look": look,
           "ledger": ledger, "make": make}
    bucket.close()


def _dataset(tid: str, source_id: str) -> dict | None:
    ds = query_one("SELECT target_dataset_id FROM file_drop_sources WHERE id = %s",
                   (source_id,))["target_dataset_id"]
    return query_one("SELECT id, row_count, file_path FROM datasets WHERE id = %s",
                     (ds,)) if ds else None


def _seed(minio) -> dict:
    minio["bucket"].put("in/sales.csv", CSV)
    minio["look"](); minio["look"]()
    ds = _dataset(minio["tid"], minio["src"]["id"])
    assert ds and ds["row_count"] == 4
    return ds


# ── The admin's test ─────────────────────────────────────────────────────────

class TestConnection:

    def test_the_admins_test_lists_the_prefix_and_changes_nothing(self, minio):
        b = minio["bucket"]
        b.put("in/sales.csv", CSV)
        b.put("in/notes.txt", b"hi")
        b.put("in/processed/old.csv", CSV)           # below the prefix: not ours to read
        b.put("elsewhere/other.csv", CSV)
        result = service.test_connection(minio["tid"], minio["src"]["id"])
        assert result["ok"] is True
        assert (result["files_seen"], result["files_matching"]) == (2, 1)
        assert result["sample"] == ["sales.csv"]
        assert b.keys() == ["elsewhere/other.csv", "in/notes.txt", "in/processed/old.csv",
                            "in/sales.csv"]
        assert minio["ledger"]() == []

    def test_a_wrong_secret_is_refused_by_the_server_and_blocks_the_source(self, minio):
        bad = minio["make"](secrets={"access_key": ACCESS_KEY, "secret_key": "not-the-secret-x1"})
        minio["bucket"].put("in/sales.csv", CSV)
        result = minio["look"](bad)
        assert result["error"] == "file_drop_auth_failed"
        row = service.get_source(minio["tid"], bad["id"])
        assert row["status"] == "blocked" and row["last_error_code"] == "file_drop_auth_failed"
        assert minio["bucket"].keys() == ["in/sales.csv"]          # nothing touched

    def test_a_missing_bucket_is_a_coded_refusal(self, minio):
        gone = minio["make"](config={"bucket": f"nope-{uuid4().hex[:12]}", "endpoint": ENDPOINT,
                                     "region": REGION, "prefix": "in"})
        assert minio["look"](gone)["error"] == "file_drop_path_not_found"


# ── Finished uploading ───────────────────────────────────────────────────────

class TestOnlyFinishedFiles:

    def test_a_file_is_read_on_the_second_agreeing_look_and_moved_to_processed(self, minio):
        b = minio["bucket"]
        b.put("in/sales.csv", CSV)
        first = minio["look"]()
        assert first["waiting"] == 1 and first["applied"] == 0
        assert minio["ledger"]() == [] and b.keys() == ["in/sales.csv"]
        second = minio["look"]()
        assert second["applied"] == 1 and second["error"] is None
        assert b.keys() == ["in/processed/sales.csv"]
        assert b.get("in/processed/sales.csv") == CSV
        assert minio["ledger"]() == [{"remote_name": "sales.csv", "status": "applied",
                                      "reason_code": None, "moved": True}]
        ds = _dataset(minio["tid"], minio["src"]["id"])
        assert ds["row_count"] == 4
        assert open(ds["file_path"], "rb").read() == CSV

    def test_a_file_too_young_is_not_read(self, minio):
        young = minio["make"](min_age_seconds=3600)
        minio["bucket"].put("in/sales.csv", CSV)
        minio["look"](young)
        again = minio["look"](young)
        assert again["waiting"] == 1 and again["applied"] == 0
        assert minio["ledger"](young) == []
        assert minio["bucket"].keys() == ["in/sales.csv"]
        assert _dataset(minio["tid"], young["id"]) is None

    def test_a_file_rewritten_between_looks_is_not_read_until_it_settles(self, minio):
        b = minio["bucket"]
        b.put("in/sales.csv", CSV[:30])                  # the first chunk of an upload
        minio["look"]()
        b.put("in/sales.csv", CSV)                       # it grew
        assert minio["look"]()["applied"] == 0
        assert minio["ledger"]() == [] and b.keys() == ["in/sales.csv"]
        settled = minio["look"]()
        assert settled["applied"] == 1
        assert _dataset(minio["tid"], minio["src"]["id"])["row_count"] == 4

    def test_a_name_with_spaces_and_accents_is_read_and_moved(self, minio):
        """Exercises the key encoding in the signature, the GET and the copy source."""
        b = minio["bucket"]
        name = "ventas enero ñ+1.csv"
        b.put(f"in/{name}", CSV)
        minio["look"](); done = minio["look"]()
        assert done["applied"] == 1 and done["error"] is None
        assert b.keys() == [f"in/processed/{name}"]

    def test_a_file_that_vanishes_between_the_listing_and_the_read_does_not_stop_the_source(
            self, minio, monkeypatch):
        """Another consumer took it: the server answers 404 for that key. That is
        not "the bucket does not exist", and must not block the source."""
        from backend.file_drop.transports import S3Transport
        b = minio["bucket"]
        b.put("in/gone.csv", CSV)
        b.put("in/sales.csv", MORE)
        minio["look"]()
        real_list = S3Transport.list_files

        def list_then_lose(self):
            files = real_list(self)
            b._call("DELETE", "in/gone.csv")
            return files
        monkeypatch.setattr(S3Transport, "list_files", list_then_lose)
        done = minio["look"]()
        assert done["error"] is None, done
        assert done["applied"] == 1                      # the other file was still read
        row = service.get_source(minio["tid"], minio["src"]["id"])
        assert row["status"] == "ok"
        assert [r["remote_name"] for r in minio["ledger"]()] == ["sales.csv"]

    def test_an_object_stored_with_content_encoding_is_not_left_waiting_forever(self, minio):
        """`aws s3 cp --content-encoding gzip` stores compressed bytes and the listing
        reports THEIR size. A reader that lets the HTTP client decompress gets a
        different length, calls the file "still changing" and never decides."""
        b = minio["bucket"]
        b.put("in/sales.csv", gzip.compress(CSV), headers={"content-encoding": "gzip"})
        results = [minio["look"]() for _ in range(3)]
        assert sum(r["rejected"] for r in results) == 1, results
        assert minio["ledger"]() == [{"remote_name": "sales.csv", "status": "rejected",
                                      "reason_code": "file_drop_file_unreadable", "moved": True}]
        assert b.keys() == ["in/rejected/sales.csv", "in/rejected/sales.csv.reason.txt"]
        assert '"detail": "compressed"' in b.get("in/rejected/sales.csv.reason.txt").decode()
        assert _dataset(minio["tid"], minio["src"]["id"]) is None


# ── Never twice ──────────────────────────────────────────────────────────────

class TestNeverTwice:

    def test_the_same_bytes_dropped_again_are_applied_once_and_cleared_from_the_inbox(
            self, minio):
        b = minio["bucket"]
        ds = _seed(minio)
        b.put("in/sales.csv", CSV)                       # the export job ran again
        minio["look"](); again = minio["look"]()
        assert again["applied"] == 0 and again["already_known"] == 1
        assert len(minio["ledger"]()) == 1
        assert _dataset(minio["tid"], minio["src"]["id"]) == ds
        # The duplicate does not sit in the inbox forever, and the first copy is kept.
        inbox = [k for k in b.keys() if k.count("/") == 1]
        assert inbox == []
        processed = [k for k in b.keys() if k.startswith("in/processed/")]
        assert len(processed) == 2 and all(b.get(k) == CSV for k in processed)

    def test_a_new_file_with_a_used_name_never_overwrites_the_processed_copy(self, minio):
        b = minio["bucket"]
        _seed(minio)
        b.put("in/sales.csv", MORE)                      # next day's export, same name
        minio["look"](); done = minio["look"]()
        assert done["applied"] == 1
        processed = {k: b.get(k) for k in b.keys() if k.startswith("in/processed/")}
        assert sorted(processed.values()) == sorted([CSV, MORE])
        assert _dataset(minio["tid"], minio["src"]["id"])["row_count"] == 6

    def test_two_rejections_with_one_name_keep_both_files_and_both_notes(self, minio):
        b = minio["bucket"]
        src = minio["make"](file_pattern="*.xlsx")
        b.put("in/bad.xlsx", b"not a workbook, first")
        minio["look"](src); minio["look"](src)
        b.put("in/bad.xlsx", b"not a workbook, second")
        minio["look"](src); minio["look"](src)
        rejected = [k for k in b.keys() if k.startswith("in/rejected/")]
        files = [k for k in rejected if not k.endswith(".reason.txt")]
        notes = [k for k in rejected if k.endswith(".reason.txt")]
        assert sorted(b.get(k) for k in files) == [b"not a workbook, first",
                                                   b"not a workbook, second"]
        assert sorted(notes) == sorted(f"{k}.reason.txt" for k in files)


# ── A refused file leaves the data alone ─────────────────────────────────────

class TestRefusals:

    def test_an_unreadable_file_is_rejected_with_a_note_and_the_data_untouched(self, minio):
        b = minio["bucket"]
        ds = _seed(minio)
        before = open(ds["file_path"], "rb").read()
        service.update_source(minio["tid"], minio["src"]["id"], {"file_pattern": "*.csv, *.xlsx"})
        b.put("in/bad.xlsx", b"this is not a workbook")
        minio["look"](); done = minio["look"]()
        assert done["rejected"] == 1
        assert b.keys() == ["in/processed/sales.csv", "in/rejected/bad.xlsx",
                            "in/rejected/bad.xlsx.reason.txt"]
        note = b.get("in/rejected/bad.xlsx.reason.txt").decode()
        assert "reason: file_drop_file_unreadable" in note
        assert b.get("in/rejected/bad.xlsx") == b"this is not a workbook"
        after = _dataset(minio["tid"], minio["src"]["id"])
        assert after == ds and open(after["file_path"], "rb").read() == before

    def test_a_truncated_file_is_held_in_place_and_the_data_untouched(self, minio):
        b = minio["bucket"]
        ds = _seed(minio)
        b.put("in/short.csv", b"date,sku,qty\n2026-01-01,A,1\n")
        minio["look"](); held = minio["look"]()
        assert held["held"] == 1 and held["applied"] == 0
        assert "in/short.csv" in b.keys()                # left for the person
        assert _dataset(minio["tid"], minio["src"]["id"]) == ds

    def test_a_person_applies_a_held_file_and_it_is_read_again_from_the_server(self, minio):
        b = minio["bucket"]
        _seed(minio)
        b.put("in/short.csv", b"date,sku,qty\n2026-01-01,A,1\n")
        minio["look"](); minio["look"]()
        held = query_one("SELECT id FROM file_drop_files WHERE status = 'held' AND source_id = %s",
                         (minio["src"]["id"],))
        result = service.decide(minio["tid"], minio["uid"], held["id"], "apply")
        assert result["status"] == "applied"
        assert "in/short.csv" not in b.keys()
        assert _dataset(minio["tid"], minio["src"]["id"])["row_count"] == 1

    def test_a_file_over_the_ceiling_is_rejected_unread(self, minio, monkeypatch):
        from backend.datasources import service as ds_service
        monkeypatch.setattr(ds_service, "MAX_FILE_MB", 0)
        b = minio["bucket"]
        b.put("in/sales.csv", CSV)
        minio["look"](); done = minio["look"]()
        assert done["rejected"] == 1
        assert b.keys() == ["in/rejected/sales.csv", "in/rejected/sales.csv.reason.txt"]
        assert _dataset(minio["tid"], minio["src"]["id"]) is None


# ── Credentials ──────────────────────────────────────────────────────────────

class TestCredentials:

    def test_the_secret_never_appears_in_a_response_a_record_a_note_or_a_log(
            self, minio, caplog, client, auth_headers):
        caplog.set_level(logging.DEBUG)
        b = minio["bucket"]
        bad = minio["make"](secrets={"access_key": ACCESS_KEY,
                                     "secret_key": "WRONG-secret-value-77"})
        b.put("in/sales.csv", CSV)
        minio["look"](bad)
        service.update_source(minio["tid"], minio["src"]["id"],
                              {"file_pattern": "*.csv, *.xlsx"})
        b.put("in/bad.xlsx", b"nope")
        out = [service.test_connection(minio["tid"], minio["src"]["id"]),
               minio["look"](), minio["look"](),
               service.list_sources(minio["tid"]), service.list_files(minio["tid"])]
        api = client.get("/api/v1/file-drop/sources", headers=auth_headers)
        assert api.status_code == 200
        rows = query("SELECT config::text AS c, last_error_params::text AS p, secrets "
                     "FROM file_drop_sources WHERE tenant_id = %s", (minio["tid"],))
        ledger = query("SELECT reason_params::text AS p FROM file_drop_files WHERE tenant_id = %s",
                       (minio["tid"],))
        events = query("SELECT context::text AS c FROM activity_logs WHERE tenant_id = %s "
                       "AND action LIKE 'file_drop.%%'", (minio["tid"],))
        assert events, "the poll must have recorded what it did"
        notes = [b.get(k).decode() for k in b.keys() if k.endswith(".reason.txt")]
        assert notes, "the rejected file must have left a note"
        haystack = "\n".join([json.dumps(out, default=str), api.text, json.dumps(rows, default=str),
                              json.dumps(ledger), json.dumps(events), *notes, caplog.text])
        for secret in (SECRET_KEY, "WRONG-secret-value-77"):
            assert secret not in haystack
        assert all(SECRET_KEY not in r["secrets"] for r in rows)


# ── Stock target (only where the branch that adds it is present) ─────────────

@pytest.mark.skipif(not hasattr(service, "TARGET_KINDS"),
                    reason="this build has no stock target for file drops")
class TestStockTarget:

    def test_a_first_stock_file_is_held_for_confirmation_and_stock_untouched(self, minio):
        b = minio["bucket"]
        src = minio["make"](target_kind="stock", file_pattern="*.csv")
        before = query("SELECT sku, warehouse, current_stock FROM inventory_stock "
                       "WHERE tenant_id = %s ORDER BY sku, warehouse", (minio["tid"],))
        b.put("in/stock.csv", b"sku,qty\nA-1,10\nB-2,4\nC-3,0\n")
        minio["look"](src); held = minio["look"](src)
        assert held["held"] == 1 and held["applied"] == 0 and held["error"] is None
        rec = query_one("SELECT status, reason_code FROM file_drop_files WHERE source_id = %s",
                        (src["id"],))
        assert rec == {"status": "held", "reason_code": "file_drop_stock_needs_confirmation"}
        assert b.keys() == ["in/stock.csv"]
        assert query("SELECT sku, warehouse, current_stock FROM inventory_stock "
                     "WHERE tenant_id = %s ORDER BY sku, warehouse", (minio["tid"],)) == before

    def test_a_confirmed_stock_file_lands_in_stock_and_is_moved(self, minio):
        b = minio["bucket"]
        src = minio["make"](target_kind="stock", file_pattern="*.csv")
        b.put("in/stock.csv", b"sku,qty\nLIVE-A,10\nLIVE-B,4\n")
        minio["look"](src); minio["look"](src)
        held = query_one("SELECT id FROM file_drop_files WHERE source_id = %s", (src["id"],))
        result = service.decide(minio["tid"], minio["uid"], held["id"], "apply", {})
        assert result["status"] == "applied", result
        stock = {r["sku"]: r["current_stock"] for r in query(
            "SELECT sku, current_stock FROM inventory_stock WHERE tenant_id = %s "
            "AND sku LIKE 'LIVE-%%'", (minio["tid"],))}
        assert stock == {"LIVE-A": 10, "LIVE-B": 4}
        assert b.keys() == ["in/processed/stock.csv"]
