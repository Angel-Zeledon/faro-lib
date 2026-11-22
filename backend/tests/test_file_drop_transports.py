"""The two transports against real protocol peers: a paramiko SFTP server running
in this process, and a minimal S3-compatible HTTP server. Nothing here touches the
database; it pins what only a real peer can: list/read/move, the host-key pin, the
refused credentials, the SSRF refusal, and the S3 request signing and parsing."""

import hashlib
import os
import socket
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, unquote, urlsplit

import paramiko
import pytest

from backend.datasources import network
from backend.errors import AppError
from backend.file_drop.transports import S3Transport, SftpTransport, fingerprint


# ── An SFTP server rooted in a temp directory ───────────────────────────────

class _Handle(paramiko.SFTPHandle):
    def stat(self):
        return paramiko.SFTPAttributes.from_stat(os.fstat(self.readfile.fileno()))

    def chattr(self, attr):
        return paramiko.SFTP_OK


class _Sftp(paramiko.SFTPServerInterface):
    ROOT = ""

    def _p(self, path):
        return self.ROOT + self.canonicalize(path)

    def list_folder(self, path):
        real = self._p(path)
        out = []
        try:
            names = os.listdir(real)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)
        for name in names:
            attr = paramiko.SFTPAttributes.from_stat(os.stat(os.path.join(real, name)))
            attr.filename = name
            out.append(attr)
        return out

    def stat(self, path):
        try:
            return paramiko.SFTPAttributes.from_stat(os.stat(self._p(path)))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)

    lstat = stat

    def open(self, path, flags, attr):
        real = self._p(path)
        try:
            fd = os.open(real, flags | getattr(os, "O_BINARY", 0), 0o666)
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)
        mode = "wb" if flags & os.O_WRONLY else "rb"
        handle = _Handle(flags)
        handle.filename = real
        f = os.fdopen(fd, mode)
        handle.readfile = f
        handle.writefile = f if mode == "wb" else None
        return handle

    def mkdir(self, path, attr):
        try:
            os.mkdir(self._p(path))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)
        return paramiko.SFTP_OK

    def rename(self, oldpath, newpath):
        try:
            os.rename(self._p(oldpath), self._p(newpath))
        except OSError as exc:
            return paramiko.SFTPServer.convert_errno(exc.errno)
        return paramiko.SFTP_OK


class _Auth(paramiko.ServerInterface):
    def check_auth_password(self, username, password):
        ok = (username, password) == ("drop", "pw")
        return paramiko.AUTH_SUCCESSFUL if ok else paramiko.AUTH_FAILED

    def get_allowed_auths(self, username):
        return "password"

    def check_channel_request(self, kind, chanid):
        return paramiko.OPEN_SUCCEEDED


@pytest.fixture()
def sftp_server(tmp_path, monkeypatch):
    monkeypatch.setattr(network, "allow_private_hosts", lambda: True)
    host_key = paramiko.ECDSAKey.generate()
    _Sftp.ROOT = str(tmp_path)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    stop = threading.Event()

    def serve():
        listener.settimeout(0.2)
        while not stop.is_set():
            try:
                conn, _ = listener.accept()
            except OSError:
                continue
            t = paramiko.Transport(conn)
            t.add_server_key(host_key)
            t.set_subsystem_handler("sftp", paramiko.SFTPServer, _Sftp)
            t.start_server(server=_Auth())

    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    yield {"port": listener.getsockname()[1], "root": tmp_path,
           "fingerprint": fingerprint(host_key)}
    stop.set()
    listener.close()


def _cfg(server, **over):
    return {"host": "127.0.0.1", "port": server["port"], "username": "drop", "path": ".", **over}


class TestSftp:
    def test_list_read_and_move_round_trip(self, sftp_server):
        (sftp_server["root"] / "sales.csv").write_bytes(b"date,sku,qty\n2026-01-01,A,1\n")
        (sftp_server["root"] / "sub").mkdir()
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)
        try:
            files = t.list_files()
            assert [f.name for f in files] == ["sales.csv"]          # the directory is not a file
            assert files[0].size == 28 and files[0].mtime > 0
            assert t.read("sales.csv", 1000).startswith(b"date,sku")
            t.move("sales.csv", "processed")
            t.put_text("rejected", "x.csv.reason.txt", "why")
        finally:
            t.close()
        assert (sftp_server["root"] / "processed" / "sales.csv").exists()
        assert not (sftp_server["root"] / "sales.csv").exists()
        assert (sftp_server["root"] / "rejected" / "x.csv.reason.txt").read_text() == "why"

    def test_moving_onto_an_existing_name_keeps_both(self, sftp_server):
        root = sftp_server["root"]
        (root / "processed").mkdir()
        (root / "processed" / "a.csv").write_bytes(b"old")
        (root / "a.csv").write_bytes(b"new")
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)
        try:
            t.move("a.csv", "processed")
        finally:
            t.close()
        assert (root / "processed" / "a.csv").read_bytes() == b"old"
        assert sorted(p.name for p in (root / "processed").iterdir()) != ["a.csv"]

    def test_first_connection_reports_the_key_to_pin(self, sftp_server):
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)
        try:
            assert t.observed_fingerprint == sftp_server["fingerprint"]
        finally:
            t.close()

    def test_a_different_host_key_is_refused(self, sftp_server):
        with pytest.raises(AppError) as exc:
            SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned="SHA256:" + "A" * 43)
        assert exc.value.code == "file_drop_host_key_changed"

    def test_the_pinned_key_connects(self, sftp_server):
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=sftp_server["fingerprint"])
        t.close()

    def test_wrong_password_is_a_coded_refusal_not_a_stack_trace(self, sftp_server):
        with pytest.raises(AppError) as exc:
            SftpTransport(_cfg(sftp_server), {"password": "nope"}, pinned=None)
        assert exc.value.code == "file_drop_auth_failed"
        # Never a 401: the screen would take it for the PERSON being logged out.
        assert exc.value.status_code == 400

    def test_a_file_over_the_ceiling_is_not_read(self, sftp_server):
        (sftp_server["root"] / "big.csv").write_bytes(b"x" * 500)
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)
        try:
            with pytest.raises(AppError) as exc:
                t.read("big.csv", 100)
        finally:
            t.close()
        assert exc.value.code == "file_drop_file_too_large"

    def test_a_file_gone_since_the_listing_is_its_own_code(self, sftp_server):
        t = SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)
        try:
            with pytest.raises(AppError) as exc:
                t.read("gone.csv", 100)
        finally:
            t.close()
        assert exc.value.code == "file_drop_file_gone"

    def test_a_missing_directory_is_named(self, sftp_server):
        t = SftpTransport(_cfg(sftp_server, path="nope"), {"password": "pw"}, pinned=None)
        try:
            with pytest.raises(AppError) as exc:
                t.list_files()
        finally:
            t.close()
        assert exc.value.code == "file_drop_path_not_found"

    def test_private_addresses_are_refused_unless_the_installation_allows_them(
            self, sftp_server, monkeypatch):
        monkeypatch.setattr(network, "allow_private_hosts", lambda: False)
        with pytest.raises(AppError):
            SftpTransport(_cfg(sftp_server), {"password": "pw"}, pinned=None)


# ── A minimal S3-compatible server ───────────────────────────────────────────

class _Bucket:
    def __init__(self):
        self.objects: dict[str, bytes] = {}
        self.encodings: dict[str, str] = {}       # key -> Content-Encoding it was stored with
        self.requests: list[tuple[str, str, dict]] = []


def _make_s3(bucket: _Bucket, name="drop"):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _key(self):
            parts = urlsplit(self.path)
            segs = unquote(parts.path).lstrip("/").split("/", 1)
            return (segs[1] if len(segs) > 1 else ""), parse_qs(parts.query)

        def _send(self, code, body=b"", ctype="application/xml", encoding=None):
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Content-Type", ctype)
            if encoding:
                self.send_header("Content-Encoding", encoding)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            if not self._check():
                return self._send(403)
            key, _ = self._key()
            self._send(200 if key in bucket.objects else 404)

        def _check(self):
            bucket.requests.append((self.command, self.path, dict(self.headers)))
            auth = self.headers.get("Authorization", "")
            return auth.startswith("AWS4-HMAC-SHA256 Credential=AKTEST/") and "Signature=" in auth

        def do_GET(self):
            if not self._check():
                return self._send(403)
            key, q = self._key()
            if q.get("list-type") == ["2"]:
                prefix = q.get("prefix", [""])[0]
                items = "".join(
                    f"<Contents><Key>{k}</Key><LastModified>2026-10-19T10:00:00.000Z</LastModified>"
                    f"<Size>{len(v)}</Size></Contents>"
                    for k, v in sorted(bucket.objects.items())
                    if k.startswith(prefix) and "/" not in k[len(prefix):])
                return self._send(200, (
                    '<?xml version="1.0"?><ListBucketResult xmlns="http://s3.amazonaws.com/doc/2006-03-01/">'
                    f"{items}</ListBucketResult>").encode())
            if key in bucket.objects:
                return self._send(200, bucket.objects[key], "application/octet-stream",
                                  bucket.encodings.get(key))
            self._send(404)

        def do_PUT(self):
            if not self._check():
                return self._send(403)
            key, _ = self._key()
            src = self.headers.get("x-amz-copy-source")
            if src:
                bucket.objects[key] = bucket.objects[unquote(src).split("/", 2)[2]]
                return self._send(200, b"<CopyObjectResult/>")
            length = int(self.headers.get("Content-Length", 0))
            bucket.objects[key] = self.rfile.read(length)
            self._send(200)

        def do_DELETE(self):
            if not self._check():
                return self._send(403)
            key, _ = self._key()
            bucket.objects.pop(key, None)
            self._send(204)

    server = HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture()
def s3(monkeypatch):
    monkeypatch.setattr(network, "allow_private_hosts", lambda: True)
    bucket = _Bucket()
    server = _make_s3(bucket)
    yield bucket, f"http://127.0.0.1:{server.server_address[1]}"
    server.shutdown()


def _transport(endpoint, prefix="in", secret="SECRET"):
    return S3Transport({"bucket": "drop", "endpoint": endpoint, "region": "us-east-1",
                        "prefix": prefix}, {"access_key": "AKTEST", "secret_key": secret})


class TestS3:
    def test_list_read_move_and_note(self, s3):
        bucket, endpoint = s3
        bucket.objects["in/sales.csv"] = b"date,sku\n2026-01-01,A\n"
        bucket.objects["in/processed/old.csv"] = b"x"          # below the prefix folder: not listed
        bucket.objects["other/elsewhere.csv"] = b"x"           # another prefix: not listed
        t = _transport(endpoint)
        try:
            files = t.list_files()
            assert [(f.name, f.size) for f in files] == [("sales.csv", 22)]
            assert t.read("sales.csv", 1000) == b"date,sku\n2026-01-01,A\n"
            t.move("sales.csv", "processed")
            t.put_text("rejected", "b.csv.reason.txt", "why")
        finally:
            t.close()
        assert "in/sales.csv" not in bucket.objects
        assert bucket.objects["in/processed/sales.csv"] == b"date,sku\n2026-01-01,A\n"
        assert bucket.objects["in/rejected/b.csv.reason.txt"] == b"why"

    def test_every_request_is_signed_and_never_carries_the_secret(self, s3):
        bucket, endpoint = s3
        t = _transport(endpoint)
        try:
            t.list_files()
        finally:
            t.close()
        method, path, headers = bucket.requests[0]
        lowered = {k.lower(): v for k, v in headers.items()}
        assert lowered["authorization"].startswith("AWS4-HMAC-SHA256 Credential=AKTEST/")
        assert "SECRET" not in repr(bucket.requests)
        assert lowered["x-amz-content-sha256"] == hashlib.sha256(b"").hexdigest()

    def test_a_file_over_the_ceiling_is_refused(self, s3):
        bucket, endpoint = s3
        bucket.objects["in/big.csv"] = b"x" * 500
        t = _transport(endpoint)
        try:
            with pytest.raises(AppError) as exc:
                t.read("big.csv", 100)
        finally:
            t.close()
        assert exc.value.code == "file_drop_file_too_large"

    def test_rejected_credentials_are_a_coded_refusal(self, s3):
        bucket, endpoint = s3
        t = S3Transport({"bucket": "drop", "endpoint": endpoint, "prefix": "in"}, {})
        try:
            with pytest.raises(AppError) as exc:
                t.list_files()
        finally:
            t.close()
        assert exc.value.code == "file_drop_auth_failed"

    def test_a_move_onto_a_used_name_keeps_the_earlier_file(self, s3):
        """A PUT onto an existing key replaces it: found against a real MinIO,
        where yesterday's processed/sales.csv was silently overwritten."""
        bucket, endpoint = s3
        bucket.objects["in/processed/sales.csv"] = b"yesterday"
        bucket.objects["in/sales.csv"] = b"today"
        t = _transport(endpoint)
        try:
            final = t.move("sales.csv", "processed")
        finally:
            t.close()
        assert final != "sales.csv" and final.endswith("_sales.csv")
        assert bucket.objects["in/processed/sales.csv"] == b"yesterday"
        assert bucket.objects[f"in/processed/{final}"] == b"today"
        assert "in/sales.csv" not in bucket.objects

    def test_a_move_onto_a_free_name_keeps_the_name(self, s3):
        bucket, endpoint = s3
        bucket.objects["in/sales.csv"] = b"today"
        t = _transport(endpoint)
        try:
            assert t.move("sales.csv", "processed") == "sales.csv"
        finally:
            t.close()
        assert bucket.objects == {"in/processed/sales.csv": b"today"}

    def test_an_object_stored_compressed_is_read_as_stored(self, s3):
        """The listing reports the stored size; decoding the gzip would make the
        two disagree forever and the file would never be decided."""
        import gzip
        bucket, endpoint = s3
        stored = gzip.compress(b"date,sku\n2026-01-01,A\n")
        bucket.objects["in/sales.csv"] = stored
        bucket.encodings["in/sales.csv"] = "gzip"
        t = _transport(endpoint)
        try:
            size = {f.name: f.size for f in t.list_files()}["sales.csv"]
            data = t.read("sales.csv", 10_000)
        finally:
            t.close()
        assert data == stored and len(data) == size

    def test_a_key_gone_since_the_listing_is_its_own_code(self, s3):
        bucket, endpoint = s3
        t = _transport(endpoint)
        try:
            with pytest.raises(AppError) as exc:
                t.read("gone.csv", 100)
        finally:
            t.close()
        assert exc.value.code == "file_drop_file_gone"

    def test_a_private_endpoint_is_refused_unless_allowed(self, s3, monkeypatch):
        _, endpoint = s3
        monkeypatch.setattr(network, "allow_private_hosts", lambda: False)
        with pytest.raises(AppError):
            _transport(endpoint)


# ── DNS rebinding: every request goes to the address that was checked ────────

class _RebindingDns:
    """`socket.getaddrinfo` for a set of names that answer `first` on the first
    lookup and `then` (an address AND a port) on every later one, the way a
    rebinding domain answers a public address to the check and an internal one
    to the connection. Every other name resolves for real."""

    def __init__(self, monkeypatch, names, first: str, then: tuple[str, int]):
        self.calls: dict[str, int] = {}
        real = socket.getaddrinfo

        def fake(host, port, *args, **kwargs):
            if host not in names:
                return real(host, port, *args, **kwargs)
            n = self.calls[host] = self.calls.get(host, 0) + 1
            addr = (first, int(port or 0)) if n == 1 else then
            return [(socket.AF_INET, socket.SOCK_STREAM, socket.IPPROTO_TCP, "", addr)]

        monkeypatch.setattr(socket, "getaddrinfo", fake)


class TestS3Pinning:
    def test_every_request_goes_to_the_checked_address_not_a_second_lookup(self, s3, monkeypatch):
        """The check resolves the endpoint once. If httpx resolved the name
        again for each request, a rebinding name would send list/read/move/
        note to whatever answers the second time: here, a second server that
        stands for an internal service."""
        bucket, endpoint = s3
        port = urlsplit(endpoint).port
        internal = _Bucket()
        internal_server = _make_s3(internal)
        try:
            dns = _RebindingDns(monkeypatch, {"s3.rebind.test"}, "127.0.0.1",
                                ("127.0.0.1", internal_server.server_address[1]))
            bucket.objects["in/sales.csv"] = b"date,sku\n2026-01-01,A\n"
            t = _transport(f"http://s3.rebind.test:{port}")
            try:
                assert [f.name for f in t.list_files()] == ["sales.csv"]
                assert t.read("sales.csv", 1000) == b"date,sku\n2026-01-01,A\n"
                assert t.move("sales.csv", "processed") == "sales.csv"
                t.put_text("rejected", "x.reason.txt", "why")
            finally:
                t.close()
        finally:
            internal_server.shutdown()
        assert internal.requests == []
        assert dns.calls == {"s3.rebind.test": 1}
        assert bucket.objects == {"in/processed/sales.csv": b"date,sku\n2026-01-01,A\n",
                                  "in/rejected/x.reason.txt": b"why"}
        hosts = {h.get("Host") for _, _, h in bucket.requests}
        assert hosts == {f"s3.rebind.test:{port}"}       # the signed Host is the name

    def test_https_connects_to_the_checked_ip_and_verifies_the_name(self, monkeypatch):
        """Over https the connection is to the checked IP, while the Host header
        and the TLS server name (which is what the certificate is verified
        against) stay the endpoint's name."""
        import httpx
        monkeypatch.setattr(network, "allow_private_hosts", lambda: False)
        _RebindingDns(monkeypatch, {"s3.rebind.example.com"}, "93.184.216.34", ("10.0.0.5", 443))
        seen = []

        def handler(req):
            seen.append((req.url.host, req.url.port or 443, req.headers.get("host"),
                         req.extensions.get("sni_hostname")))
            return httpx.Response(200, content=b'<?xml version="1.0"?><ListBucketResult/>')

        t = S3Transport({"bucket": "drop", "endpoint": "https://s3.rebind.example.com",
                         "prefix": "in"}, {"access_key": "AKTEST", "secret_key": "S"},
                        client=httpx.Client(transport=httpx.MockTransport(handler)))
        try:
            t.list_files()
            t.list_files()
        finally:
            t.close()
        assert seen == [("93.184.216.34", 443, "s3.rebind.example.com", "s3.rebind.example.com")] * 2
