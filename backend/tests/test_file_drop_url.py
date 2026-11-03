"""A file drop that reads a LINK (2026-11-03): an export URL or a shared Google
Drive / OneDrive / Dropbox file. The web is replaced by httpx.MockTransport."""
from uuid import uuid4

import httpx
import pytest

from backend.db.connection import query_one
from backend.errors import AppError
from backend.file_drop import service, transports
from backend.file_drop.transports import UrlTransport, share_link_to_download

_REAL_RESOLVE = transports.network.resolve_allowed   # before the autouse fixture patches it

CSV = b"date,sku,qty\n2026-01-01,A,1\n2026-01-02,B,2\n"


@pytest.fixture(autouse=True)
def _no_dns(monkeypatch):
    seen = []
    monkeypatch.setattr(transports.network, "resolve_allowed",
                        lambda host, port, allow_private: seen.append(host) or ["93.184.216.34"])
    return seen


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


class TestShareLinks:
    def test_google_drive_view_link_becomes_a_download(self):
        assert share_link_to_download("https://drive.google.com/file/d/ABC123/view?usp=sharing") == \
            "https://drive.google.com/uc?export=download&id=ABC123"

    def test_google_sheet_is_exported_as_excel(self):
        assert share_link_to_download("https://docs.google.com/spreadsheets/d/XYZ/edit#gid=0") == \
            "https://docs.google.com/spreadsheets/d/XYZ/export?format=xlsx"

    def test_dropbox_link_downloads(self):
        assert share_link_to_download("https://www.dropbox.com/s/k/ventas.csv?dl=0").endswith("dl=1")

    def test_onedrive_link_downloads(self):
        assert "download=1" in share_link_to_download("https://1drv.ms/x/s!abc")

    def test_any_other_link_is_left_as_is(self):
        assert share_link_to_download("https://erp.example.com/export/ventas.csv") == \
            "https://erp.example.com/export/ventas.csv"


class TestDownload:
    def test_a_file_is_listed_with_its_name_and_size_and_read_back(self):
        t = UrlTransport({"url": "https://erp.example.com/export/ventas.csv"}, {}, max_bytes=10_000,
                         client=_client(lambda r: httpx.Response(200, content=CSV,
                                                                headers={"content-type": "text/csv"})))
        files = t.list_files()
        assert [(f.name, f.size) for f in files] == [("ventas.csv", len(CSV))]
        assert t.read("ventas.csv", 10_000) == CSV

    def test_a_redirect_is_followed_and_each_hop_is_judged_and_auth_is_not_leaked(self, _no_dns):
        sent = []

        def handler(req):
            sent.append((req.url.host, req.headers.get("authorization")))
            if req.url.host == "erp.example.com":
                return httpx.Response(302, headers={"location": "https://cdn.example.net/f.csv"})
            return httpx.Response(200, content=CSV, headers={"content-type": "text/csv"})

        t = UrlTransport({"url": "https://erp.example.com/x"}, {"bearer_token": "s3cret"},
                         max_bytes=10_000, client=_client(handler))
        assert t.list_files()[0].size == len(CSV)
        assert sent == [("erp.example.com", "Bearer s3cret"), ("cdn.example.net", None)]
        assert _no_dns == ["erp.example.com", "cdn.example.net"]

    def test_a_web_page_is_refused_not_read_as_sales(self):
        t = UrlTransport({"url": "https://drive.google.com/file/d/A/view"}, {}, max_bytes=10_000,
                         client=_client(lambda r: httpx.Response(200, content=b"<html>login</html>",
                                                                headers={"content-type": "text/html"})))
        with pytest.raises(AppError) as e:
            t.list_files()
        assert e.value.code == "file_drop_url_not_a_file"

    def test_a_refused_link_says_so(self):
        t = UrlTransport({"url": "https://erp.example.com/x.csv"}, {}, max_bytes=10_000,
                         client=_client(lambda r: httpx.Response(403)))
        with pytest.raises(AppError) as e:
            t.list_files()
        assert e.value.code == "file_drop_auth_failed"

    def test_a_file_over_the_ceiling_stops_downloading_and_reads_too_large(self):
        big = b"date,sku,qty\n" + b"2026-01-01,A,1\n" * 2000
        t = UrlTransport({"url": "https://erp.example.com/x.csv"}, {}, max_bytes=1000,
                         client=_client(lambda r: httpx.Response(200, content=big,
                                                                headers={"content-type": "text/csv"})))
        f = t.list_files()[0]
        assert f.size > 1000          # reported over the ceiling, so the poller refuses it
        with pytest.raises(AppError) as e:
            t.read(f.name, 1000)
        assert e.value.code == "file_drop_file_too_large"

    def test_a_private_address_is_refused(self, monkeypatch):
        monkeypatch.setattr(transports.network, "resolve_allowed", _REAL_RESOLVE)
        monkeypatch.setattr(transports.network, "allow_private_hosts", lambda: False)
        t = UrlTransport({"url": "http://127.0.0.1/x.csv"}, {}, max_bytes=1000,
                         client=_client(lambda r: httpx.Response(200, content=CSV)))
        with pytest.raises(AppError):
            t.list_files()


class TestAsASource:
    def test_a_link_feeds_a_dataset_after_two_agreeing_looks(self, client, test_tenant, registered_user, monkeypatch):
        tid = test_tenant["id"]
        monkeypatch.setattr(service, "UrlTransport", lambda cfg, sec, max_bytes: UrlTransport(
            cfg, sec, max_bytes=max_bytes,
            client=_client(lambda r: httpx.Response(200, content=CSV, headers={"content-type": "text/csv"}))))
        src = service.create_source(tid, registered_user["user"]["id"], {
            "name": f"link-{uuid4().hex[:6]}", "kind": "url",
            "config": {"url": "https://erp.example.com/export/ventas.csv"}})
        assert src["interval_minutes"] == 60
        first = service.poll(service.get_source(tid, src["id"]))
        assert first["waiting"] == 1 and first["applied"] == 0
        second = service.poll(service.get_source(tid, src["id"]))
        assert second["applied"] == 1
        ds = query_one("SELECT target_dataset_id FROM file_drop_sources WHERE id=%s", (src["id"],))
        assert query_one("SELECT row_count FROM datasets WHERE id=%s",
                         (ds["target_dataset_id"],))["row_count"] == 2
        third = service.poll(service.get_source(tid, src["id"]))
        assert third["applied"] == 0                     # same bytes: never applied twice

    def test_a_link_that_is_not_http_is_refused_at_save(self, test_tenant, registered_user):
        with pytest.raises(AppError) as e:
            service.create_source(test_tenant["id"], registered_user["user"]["id"], {
                "name": "bad", "kind": "url", "config": {"url": "file:///etc/passwd"}})
        assert e.value.code == "file_drop_config_invalid"
