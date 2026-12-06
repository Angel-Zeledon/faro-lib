"""A file drop that reads a LINK (2026-11-03): an export URL or a shared Google
Drive / OneDrive / Dropbox file. The web is replaced by httpx.MockTransport."""
import ipaddress
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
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
                        lambda host, port, allow_private: seen.append(host)
                        or [ipaddress.ip_address("93.184.216.34")])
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
            sent.append((req.headers.get("host"), req.headers.get("authorization")))
            if req.headers.get("host") == "erp.example.com":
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


class _RebindingDns:
    """`socket.getaddrinfo` for a set of names: each answers `first[name]` to its
    first lookup and `then` (an address AND a port) to every later one, the way
    a rebinding domain answers the check publicly and the connection
    internally. Every other name resolves for real."""

    def __init__(self, monkeypatch, first: dict[str, str], then: tuple[str, int]):
        self.calls: dict[str, int] = {}
        real = socket.getaddrinfo

        def fake(host, port, *args, **kwargs):
            if host not in first:
                return real(host, port, *args, **kwargs)
            n = self.calls[host] = self.calls.get(host, 0) + 1
            addr = (first[host], int(port or 0)) if n == 1 else then
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", addr)]

        monkeypatch.setattr(socket, "getaddrinfo", fake)


def _serve(handler_fn):
    """A local HTTP server; `handler_fn(request_handler)` returns
    (status, headers, body). Records every request's path and headers."""
    seen: list[tuple[str, dict]] = []

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            seen.append((self.path, dict(self.headers)))
            status, headers, body = handler_fn(self)
            self.send_response(status)
            for k, v in {**headers, "Content-Length": str(len(body))}.items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, seen


class TestPinning:
    def test_every_hop_connects_to_the_checked_address_not_a_second_lookup(self, monkeypatch):
        """Real sockets, real httpx client. Both names answer the published
        server to the check and an internal server to any later lookup; the
        download must come from the published one on both hops of a redirect."""
        monkeypatch.setattr(transports.network, "resolve_allowed", _REAL_RESOLVE)
        monkeypatch.setattr(transports.network, "allow_private_hosts", lambda: True)
        internal, internal_seen = _serve(
            lambda h: (200, {"content-type": "text/csv"}, b"INTERNAL,SECRET\n1,2\n"))
        port_box: list[int] = []

        def published(h):
            if h.path == "/start":
                return 302, {"location": f"http://b.rebind.test:{port_box[0]}/f.csv"}, b""
            return 200, {"content-type": "text/csv"}, CSV

        public, public_seen = _serve(published)
        port = public.server_address[1]
        port_box.append(port)
        try:
            dns = _RebindingDns(monkeypatch, {"a.rebind.test": "127.0.0.1", "b.rebind.test": "127.0.0.1"},
                                ("127.0.0.1", internal.server_address[1]))
            t = UrlTransport({"url": f"http://a.rebind.test:{port}/start"}, {"bearer_token": "tok"},
                             max_bytes=10_000)
            try:
                name = t.list_files()[0].name
                assert t.read(name, 10_000) == CSV
            finally:
                t.close()
        finally:
            internal.shutdown()
            public.shutdown()
        assert internal_seen == []
        assert dns.calls == {"a.rebind.test": 1, "b.rebind.test": 1}
        assert [(p, h.get("Host"), h.get("Authorization")) for p, h in public_seen] == [
            ("/start", f"a.rebind.test:{port}", "Bearer tok"),
            ("/f.csv", f"b.rebind.test:{port}", None)]

    def test_https_hops_go_to_the_checked_ip_and_verify_the_name(self, monkeypatch):
        """The second answer is loopback, the case the check exists for. Each
        hop connects to the IP its own check accepted; the Host header and the
        TLS server name (what the certificate is verified against) stay the
        name of that hop."""
        monkeypatch.setattr(transports.network, "resolve_allowed", _REAL_RESOLVE)
        monkeypatch.setattr(transports.network, "allow_private_hosts", lambda: False)
        _RebindingDns(monkeypatch, {"erp.rebind.example.com": "93.184.216.34",
                                    "cdn.rebind.example.net": "93.184.216.35"}, ("127.0.0.1", 443))
        sent = []

        def handler(req):
            sent.append((req.url.host, req.headers.get("host"), req.extensions.get("sni_hostname")))
            if req.headers.get("host") == "erp.rebind.example.com":
                return httpx.Response(302, headers={"location": "https://cdn.rebind.example.net/f.csv"})
            return httpx.Response(200, content=CSV, headers={"content-type": "text/csv"})

        t = UrlTransport({"url": "https://erp.rebind.example.com/x"}, {}, max_bytes=10_000,
                         client=_client(handler))
        assert t.list_files()[0].size == len(CSV)
        assert sent == [("93.184.216.34", "erp.rebind.example.com", "erp.rebind.example.com"),
                        ("93.184.216.35", "cdn.rebind.example.net", "cdn.rebind.example.net")]

    def test_a_redirect_to_an_internal_address_is_refused_before_any_request(self, monkeypatch):
        monkeypatch.setattr(transports.network, "resolve_allowed", _REAL_RESOLVE)
        monkeypatch.setattr(transports.network, "allow_private_hosts", lambda: False)
        sent = []

        def handler(req):
            sent.append(req.url.host)
            return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})

        t = UrlTransport({"url": "https://93.184.216.34/x.csv"}, {}, max_bytes=10_000,
                         client=_client(handler))
        with pytest.raises(AppError) as e:
            t.list_files()
        assert e.value.code == "data_source_host_forbidden"
        assert e.value.params["category"] == "link_local"
        assert sent == ["93.184.216.34"]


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

    def test_testing_a_link_asks_for_no_account_permissions(self, test_tenant, registered_user, monkeypatch):
        # A link is downloaded and nothing else: there is no account to grant
        # anything to. The screen used to print S3's "list, read, write, delete".
        tid = test_tenant["id"]
        monkeypatch.setattr(service, "UrlTransport", lambda cfg, sec, max_bytes: UrlTransport(
            cfg, sec, max_bytes=max_bytes,
            client=_client(lambda r: httpx.Response(200, content=CSV, headers={"content-type": "text/csv"}))))
        src = service.create_source(tid, registered_user["user"]["id"], {
            "name": f"link-{uuid4().hex[:6]}", "kind": "url",
            "config": {"url": "https://erp.example.com/export/ventas.csv"}})
        out = service.test_connection(tid, src["id"])
        assert out["ok"] is True and out["files_seen"] == 1
        assert out["least_privilege"] == []

    def test_a_link_that_is_not_http_is_refused_at_save(self, test_tenant, registered_user):
        with pytest.raises(AppError) as e:
            service.create_source(test_tenant["id"], registered_user["user"]["id"], {
                "name": "bad", "kind": "url", "config": {"url": "file:///etc/passwd"}})
        assert e.value.code == "file_drop_config_invalid"
