"""How StockAI reads a company's file drop: SFTP, S3-compatible storage, or a link.

Both speak the same four verbs, so the poller never knows which it is talking to:
list the files, read one, move one into `processed/` or `rejected/`, and write a
small note beside a rejected file. Nothing else is ever done to the company's
server: no delete of a file we have not first copied, no overwrite, no listing of
anything outside the watched directory or prefix.

Every address a company types goes through the same SSRF check as a SQL data
source (`datasources.network`): the host is resolved, every answer is judged, and
the connection is made to an address that was checked. Over HTTP (S3 and a link)
that means httpx is handed the checked IP, never the name: given the name it
would resolve it again, and a rebinding domain answers the check with a public
address and the connection with 127.0.0.1 or a cloud metadata address
(`_pinned_stream`).

SFTP pins the server's host key (trust on first use). A key that differs from the
pinned one is refused until an admin accepts the new one. Paramiko 4.0.0 accepts
RSA signatures made with SHA-1 (CVE-2026-44405, no release with the fix yet), so
`ssh-rsa` is disabled here; `rsa-sha2-256/512`, ed25519 and ecdsa remain.

S3 is signed with SigV4 over httpx (no SDK). It is written from the published
protocol and exercised against a local S3-compatible server in the tests; it has
not been run against AWS itself, and the screen says so.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import io
import socket
import stat
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional, Protocol
from urllib.parse import quote, unquote, urlsplit
from xml.etree import ElementTree

import httpx

from backend.datasources import network
from backend.errors import AppError

CONNECT_TIMEOUT_S = 15
IO_TIMEOUT_S = 60
MAX_LISTED = 1000
_ANY = 400


@dataclass(frozen=True)
class RemoteFile:
    name: str
    size: int
    mtime: float            # seconds since the epoch


class Transport(Protocol):
    def list_files(self) -> list[RemoteFile]: ...
    def read(self, name: str, max_bytes: int) -> bytes: ...
    def move(self, name: str, folder: str) -> str: ...
    def put_text(self, folder: str, name: str, text: str) -> None: ...
    def close(self) -> None: ...


def _err(code: str, message: str, **params) -> AppError:
    # Always a 400: the remote server's refusal is not a statement about THIS
    # session. A 401 here would make the screen think the person was logged out.
    return AppError(code, message, status_code=_ANY, params=params)


def _too_large(max_bytes: int) -> AppError:
    return _err("file_drop_file_too_large", "The file is larger than the plan allows",
                max_mb=round(max_bytes / 1024 / 1024, 1))


def _gone(name: str) -> AppError:
    # One file that was listed and is no longer there (another consumer took it).
    # Not "the directory does not exist": that one stops the source.
    return _err("file_drop_file_gone", "The file is no longer there", name=name)


def free_name(exists, name: str) -> str:
    """The name to move `name` to inside a folder without overwriting anything
    there: the name itself, else a timestamped one. `processed/` and `rejected/`
    are the company's record of what was dropped; a later file with the same
    name must not erase the earlier one."""
    if not exists(name):
        return name
    stamp = int(datetime.now(timezone.utc).timestamp())
    candidate = f"{stamp}_{name}"
    n = 1
    while exists(candidate):
        candidate = f"{stamp}_{n}_{name}"
        n += 1
    return candidate


# ── SFTP ─────────────────────────────────────────────────────────────────────

def fingerprint(key) -> str:
    """OpenSSH-style SHA256 fingerprint of a paramiko host key."""
    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode("ascii").rstrip("=")


class SftpTransport:
    """`pinned` is the stored fingerprint, or None on the first connection, in
    which case `observed_fingerprint` is what the caller shows an admin to pin."""

    def __init__(self, cfg: dict, secrets: dict, pinned: Optional[str]):
        import paramiko

        host, port = cfg["host"], int(cfg.get("port") or 22)
        addresses = network.resolve_allowed(
            host, port, allow_private=network.allow_private_hosts())
        sock = None
        last: Optional[Exception] = None
        for ip in addresses:
            try:
                sock = socket.create_connection((ip.compressed, port), timeout=CONNECT_TIMEOUT_S)
                break
            except OSError as exc:
                last = exc
        if sock is None:
            raise _err("file_drop_connection_failed", "Could not reach the SFTP server",
                       host=host, port=port, detail=type(last).__name__ if last else None)
        sock.settimeout(IO_TIMEOUT_S)
        self.observed_fingerprint: Optional[str] = None
        self._sock = sock
        try:
            self._t = paramiko.Transport(
                sock, disabled_algorithms={"keys": ["ssh-rsa"], "pubkeys": ["ssh-rsa"]})
            self._t.start_client(timeout=CONNECT_TIMEOUT_S)
            self.observed_fingerprint = fingerprint(self._t.get_remote_server_key())
            if pinned and self.observed_fingerprint != pinned:
                raise _err("file_drop_host_key_changed",
                           "The server's host key is not the one that was pinned",
                           pinned=pinned, observed=self.observed_fingerprint)
            self._authenticate(paramiko, cfg, secrets)
            self._sftp = paramiko.SFTPClient.from_transport(self._t)
            self._sftp.get_channel().settimeout(IO_TIMEOUT_S)
        except AppError:
            self.close()
            raise
        except Exception as exc:
            self.close()
            raise _err("file_drop_connection_failed", "The SFTP handshake failed",
                       host=host, port=port, detail=type(exc).__name__) from exc
        self._base = (cfg.get("path") or ".").rstrip("/") or "."

    def _authenticate(self, paramiko, cfg: dict, secrets: dict) -> None:
        user = cfg["username"]
        try:
            pem = secrets.get("private_key")
            if pem:
                key = None
                for loader in (paramiko.Ed25519Key, paramiko.ECDSAKey, paramiko.RSAKey):
                    try:
                        key = loader.from_private_key(io.StringIO(pem),
                                                     password=secrets.get("passphrase") or None)
                        break
                    except Exception:
                        continue
                if key is None:
                    raise _err("file_drop_key_unreadable", "The private key cannot be read")
                self._t.auth_publickey(user, key)
            else:
                self._t.auth_password(user, secrets.get("password") or "")
        except AppError:
            raise
        except paramiko.AuthenticationException as exc:
            raise _err("file_drop_auth_failed", "The SFTP server refused the credentials") from exc

    def _path(self, *parts: str) -> str:
        return "/".join([self._base, *parts]) if self._base != "." else "/".join(parts)

    def list_files(self) -> list[RemoteFile]:
        try:
            entries = self._sftp.listdir_attr(self._base)
        except FileNotFoundError as exc:
            raise _err("file_drop_path_not_found", "The directory does not exist",
                       path=self._base) from exc
        except PermissionError as exc:
            raise _err("file_drop_permission_denied", "The account cannot list this directory",
                       path=self._base) from exc
        out = [RemoteFile(e.filename, int(e.st_size or 0), float(e.st_mtime or 0))
               for e in entries if e.st_mode is not None and stat.S_ISREG(e.st_mode)]
        return out[:MAX_LISTED]

    def read(self, name: str, max_bytes: int) -> bytes:
        try:
            with self._sftp.open(self._path(name), "rb") as fh:
                data = fh.read(max_bytes + 1)
        except FileNotFoundError as exc:
            raise _gone(name) from exc
        if len(data) > max_bytes:
            raise _too_large(max_bytes)
        return data

    def _ensure_dir(self, folder: str) -> None:
        try:
            self._sftp.stat(self._path(folder))
        except FileNotFoundError:
            self._sftp.mkdir(self._path(folder))

    def _exists(self, path: str) -> bool:
        try:
            self._sftp.stat(path)
            return True
        except FileNotFoundError:
            return False

    def move(self, name: str, folder: str) -> str:
        self._ensure_dir(folder)
        final = free_name(lambda n: self._exists(self._path(folder, n)), name)
        self._sftp.rename(self._path(name), self._path(folder, final))
        return final

    def put_text(self, folder: str, name: str, text: str) -> None:
        self._ensure_dir(folder)
        with self._sftp.open(self._path(folder, name), "wb") as fh:
            fh.write(text.encode("utf-8"))

    def close(self) -> None:
        for attr in ("_sftp", "_t", "_sock"):
            obj = getattr(self, attr, None)
            try:
                if obj is not None:
                    obj.close()
            except Exception:
                pass


# ── S3-compatible ────────────────────────────────────────────────────────────

def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def sign_v4(method: str, url: str, *, region: str, access_key: str, secret_key: str,
            payload: bytes = b"", headers: Optional[dict] = None,
            now: Optional[datetime] = None) -> dict:
    """SigV4 headers for one S3 request. Pure: the clock is a parameter, so the
    published AWS test vector can pin it."""
    now = now or datetime.now(timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    day = now.strftime("%Y%m%d")
    parts = urlsplit(url)
    host = parts.netloc
    payload_hash = _sha256(payload)
    hdrs = {k.lower(): str(v).strip() for k, v in (headers or {}).items()}
    hdrs.update({"host": host, "x-amz-date": amz_date, "x-amz-content-sha256": payload_hash})
    names = sorted(hdrs)
    canonical_headers = "".join(f"{n}:{hdrs[n]}\n" for n in names)
    pairs = sorted((quote(unquote(k), safe="-_.~"), quote(unquote(v), safe="-_.~"))
                   for k, _, v in (p.partition("=") for p in parts.query.split("&") if p))
    canonical_query = "&".join(f"{k}={v}" for k, v in pairs)
    canonical = "\n".join([method, parts.path or "/", canonical_query, canonical_headers,
                           ";".join(names), payload_hash])
    scope = f"{day}/{region}/s3/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz_date, scope, _sha256(canonical.encode())])
    k = _hmac(("AWS4" + secret_key).encode(), day)
    for piece in (region, "s3", "aws4_request"):
        k = _hmac(k, piece)
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    hdrs["authorization"] = (f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, "
                             f"SignedHeaders={';'.join(names)}, Signature={signature}")
    hdrs.pop("host")
    return hdrs


@contextmanager
def _pinned_stream(client: httpx.Client, method: str, url: str, addresses: list, *,
                   headers: Optional[dict] = None, content: Optional[bytes] = None):
    """One streamed request to an address `network.resolve_allowed` accepted,
    never to the host NAME in `url` (httpx would resolve it a second time). The
    name still travels as the Host header and, over https, as the TLS server
    name, which is what the certificate is verified against: the same as
    `webhooks.service._send`. A redirect is never followed here; a caller that
    follows one checks and pins the next hop itself. The addresses are tried in
    order while the connection is refused."""
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    path = (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
    send_headers = {**(headers or {}), "Host": parts.netloc.rpartition("@")[2]}
    extensions = {"sni_hostname": parts.hostname} if parts.scheme == "https" else {}
    last: Optional[Exception] = None
    for ip in addresses:
        literal = f"[{ip.compressed}]" if ip.version == 6 else ip.compressed
        request = client.build_request(method, f"{parts.scheme}://{literal}:{port}{path}",
                                       headers=send_headers, content=content,
                                       extensions=extensions)
        try:
            response = client.send(request, stream=True, follow_redirects=False)
        except httpx.ConnectError as exc:
            last = exc
            continue
        try:
            yield response
        finally:
            response.close()
        return
    raise last or httpx.ConnectError(f"no address to connect to for {parts.hostname}")


def _reject_entities(body: bytes) -> None:
    """A listing is XML from a server we do not control. The standard parser
    expands entities, so a document that declares any is refused outright."""
    head = body[:4096].lower()
    if b"<!doctype" in head or b"<!entity" in head:
        raise _err("file_drop_bad_response", "The storage server sent an unexpected document")


class S3Transport:
    def __init__(self, cfg: dict, secrets: dict, client: Optional[httpx.Client] = None):
        self._bucket = cfg["bucket"]
        self._prefix = (cfg.get("prefix") or "").strip("/")
        self._prefix = f"{self._prefix}/" if self._prefix else ""
        self._region = cfg.get("region") or "us-east-1"
        self._ak, self._sk = secrets.get("access_key", ""), secrets.get("secret_key", "")
        endpoint = (cfg.get("endpoint") or "").strip().rstrip("/")
        if endpoint:
            parts = urlsplit(endpoint)
            self._origin = f"{parts.scheme}://{parts.netloc}"
            self._path_style = True
            host, port = parts.hostname or "", parts.port or (443 if parts.scheme == "https" else 80)
        else:
            host = f"{self._bucket}.s3.{self._region}.amazonaws.com"
            self._origin = f"https://{host}"
            self._path_style = False
            port = 443
        # Resolved and judged once; every request below connects to these.
        self._addresses = network.resolve_allowed(
            host, port, allow_private=network.allow_private_hosts())
        self._http = client or httpx.Client(timeout=IO_TIMEOUT_S, follow_redirects=False)

    def _stream(self, method: str, url: str, headers: dict, body: bytes = b""):
        return _pinned_stream(self._http, method, url, self._addresses,
                              headers=headers, content=body or None)

    def _url(self, key: str = "", query: str = "") -> str:
        path = f"/{self._bucket}/{quote(key, safe='/-_.~')}" if self._path_style \
            else f"/{quote(key, safe='/-_.~')}"
        return f"{self._origin}{path}{'?' + query if query else ''}"

    def _signed(self, method: str, key: str = "", query: str = "", body: bytes = b"",
                headers: Optional[dict] = None) -> tuple[str, dict]:
        url = self._url(key, query)
        return url, sign_v4(method, url, region=self._region, access_key=self._ak,
                            secret_key=self._sk, payload=body, headers=headers)

    def _call(self, method: str, key: str = "", query: str = "", body: bytes = b"",
              headers: Optional[dict] = None) -> httpx.Response:
        url, signed = self._signed(method, key, query, body, headers)
        try:
            with self._stream(method, url, signed, body) as resp:
                resp.read()
        except httpx.HTTPError as exc:
            raise _err("file_drop_connection_failed", "Could not reach the storage server",
                       detail=type(exc).__name__) from exc
        return self._check(resp)

    def _check(self, resp: httpx.Response) -> httpx.Response:
        if resp.status_code in (401, 403):
            raise _err("file_drop_auth_failed", "The storage server refused the credentials",
                       remote_status=resp.status_code)
        if resp.status_code == 404:
            raise _err("file_drop_path_not_found", "The bucket or file does not exist",
                       bucket=self._bucket)
        if resp.status_code >= 300:
            raise _err("file_drop_connection_failed", "The storage server answered an error",
                       remote_status=resp.status_code)
        return resp

    def list_files(self) -> list[RemoteFile]:
        q = f"delimiter=%2F&list-type=2&prefix={quote(self._prefix, safe='')}"
        resp = self._call("GET", query=q)
        _reject_entities(resp.content)
        root = ElementTree.fromstring(resp.content)
        ns = root.tag.partition("}")[0] + "}" if root.tag.startswith("{") else ""
        out: list[RemoteFile] = []
        for c in root.iter(f"{ns}Contents"):
            key = c.findtext(f"{ns}Key") or ""
            name = key[len(self._prefix):]
            if not name or "/" in name:
                continue
            stamp = (c.findtext(f"{ns}LastModified") or "").replace("Z", "+00:00")
            try:
                mtime = datetime.fromisoformat(stamp).timestamp()
            except ValueError:
                mtime = 0.0
            out.append(RemoteFile(name, int(c.findtext(f"{ns}Size") or 0), mtime))
        return out[:MAX_LISTED]

    def read(self, name: str, max_bytes: int) -> bytes:
        """The bytes as STORED. The listing reports the stored size, and an object
        uploaded with `Content-Encoding: gzip` would otherwise be decompressed by
        the HTTP client, never match that size and wait forever. Read in chunks so
        an object larger than the ceiling is refused without holding all of it."""
        url, signed = self._signed("GET", self._prefix + name)
        try:
            with self._stream("GET", url, signed) as resp:
                if resp.status_code == 404:
                    raise _gone(name)
                self._check(resp)
                data = bytearray()
                for chunk in resp.iter_raw():
                    data += chunk
                    if len(data) > max_bytes:
                        raise _too_large(max_bytes)
                return bytes(data)
        except httpx.HTTPError as exc:
            raise _err("file_drop_connection_failed", "Could not reach the storage server",
                       detail=type(exc).__name__) from exc

    def _exists(self, key: str) -> bool:
        url, signed = self._signed("HEAD", key)
        try:
            with self._stream("HEAD", url, signed) as resp:
                resp.read()
        except httpx.HTTPError as exc:
            raise _err("file_drop_connection_failed", "Could not reach the storage server",
                       detail=type(exc).__name__) from exc
        if resp.status_code == 404:
            return False
        self._check(resp)
        return True

    def move(self, name: str, folder: str) -> str:
        """Copy then delete (S3 has no rename). A PUT onto an existing key
        replaces it silently, so the destination is checked first."""
        src = self._prefix + name
        final = free_name(lambda n: self._exists(f"{self._prefix}{folder}/{n}"), name)
        source_header = f"/{self._bucket}/{quote(src, safe='/-_.~')}"
        self._call("PUT", f"{self._prefix}{folder}/{final}",
                   headers={"x-amz-copy-source": source_header})
        self._call("DELETE", src)
        return final

    def put_text(self, folder: str, name: str, text: str) -> None:
        self._call("PUT", f"{self._prefix}{folder}/{name}", body=text.encode("utf-8"),
                   headers={"content-type": "text/plain"})

    def close(self) -> None:
        try:
            self._http.close()
        except Exception:
            pass


# ── A link ───────────────────────────────────────────────────────────────────
#
# A file published at an http(s) address (2026-11-03): an ERP's nightly export
# behind a URL, or a spreadsheet shared from Google Drive, OneDrive or Dropbox.
# There is no directory: the link IS one file. Each look downloads it (up to the
# plan's ceiling) and reports it as one file whose "size" is the download's; the
# poller's two-agreeing-looks rule then means "the same bytes twice", and the
# ledger's content hash means the same file is never applied twice. Nothing can
# be moved or written on someone else's web server, so move/put_text do nothing.
#
# Every hop of a redirect (Drive sends the download to googleusercontent.com)
# is resolved and judged by the same SSRF rules as SQL and S3, connected to at
# the address that was judged, and credentials are only ever sent to the host
# the person typed.

URL_MAX_REDIRECTS = 5
_URL_SUFFIXES = (".csv", ".xlsx", ".xls", ".json", ".parquet", ".txt", ".tsv")


def share_link_to_download(url: str) -> str:
    """A 'share' link opens a web page; the same file's direct download link."""
    import re
    from urllib.parse import parse_qs, urlencode, urlunsplit
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower()
    if host == "drive.google.com":
        m = re.search(r"/file/d/([^/]+)", parts.path)
        file_id = m.group(1) if m else (parse_qs(parts.query).get("id") or [None])[0]
        if file_id:
            return f"https://drive.google.com/uc?export=download&id={file_id}"
    if host == "docs.google.com":
        m = re.search(r"/spreadsheets/d/([^/]+)", parts.path)
        if m:
            return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=xlsx"
    if host in ("dropbox.com", "www.dropbox.com"):
        q = {k: v for k, v in parse_qs(parts.query).items() if k != "dl"}
        q["dl"] = ["1"]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q, doseq=True), ""))
    if host == "1drv.ms" or host.endswith(".sharepoint.com") or host == "onedrive.live.com":
        q = parse_qs(parts.query)
        if "download" not in q:
            q["download"] = ["1"]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(q, doseq=True), ""))
    return url.strip()


def _name_from(resp: httpx.Response, url: str, configured: Optional[str]) -> str:
    import re
    if configured:
        return configured
    disp = resp.headers.get("content-disposition") or ""
    m = re.search(r"filename\*=UTF-8''([^;]+)", disp) or re.search(r'filename="?([^";]+)"?', disp)
    if m:
        candidate = unquote(m.group(1)).strip().replace("/", "_").replace("\\", "_")
        if candidate.lower().endswith(_URL_SUFFIXES):
            return candidate
    last = unquote(urlsplit(url).path.rsplit("/", 1)[-1])
    if last.lower().endswith(_URL_SUFFIXES):
        return last
    ctype = (resp.headers.get("content-type") or "").lower()
    if "spreadsheetml" in ctype or "ms-excel" in ctype:
        return "archivo.xlsx"
    return "archivo.csv"


class UrlTransport:
    def __init__(self, cfg: dict, secrets: dict, *, max_bytes: int,
                 client: Optional[httpx.Client] = None):
        self._url = share_link_to_download(cfg["url"])
        self._origin_host = (urlsplit(self._url).hostname or "").lower()
        self._configured_name = cfg.get("file_name") or None
        self._max = max_bytes
        self._headers: dict = {}
        if secrets.get("bearer_token"):
            self._headers["Authorization"] = f"Bearer {secrets['bearer_token']}"
        elif secrets.get("username"):
            raw = f"{secrets['username']}:{secrets.get('password', '')}".encode()
            self._headers["Authorization"] = "Basic " + base64.b64encode(raw).decode()
        self._http = client          # injected by tests; otherwise one per hop (below)
        self._cache: Optional[tuple[str, bytes]] = None

    def _hop_client(self):
        # A fresh client per hop: the connection pool is keyed by IP and port,
        # so one shared client could carry a request for one name over a TLS
        # session that was verified for another name at the same address.
        if self._http is not None:
            return nullcontext(self._http)
        return httpx.Client(timeout=IO_TIMEOUT_S, follow_redirects=False)

    def _download(self) -> tuple[str, bytes]:
        from urllib.parse import urljoin
        url = self._url
        for _ in range(URL_MAX_REDIRECTS + 1):
            parts = urlsplit(url)
            if parts.scheme not in ("http", "https") or not parts.hostname:
                raise _err("file_drop_config_invalid", "The link must be an http(s) address",
                           field="url")
            port = parts.port or (443 if parts.scheme == "https" else 80)
            addresses = network.resolve_allowed(parts.hostname, port,
                                                allow_private=network.allow_private_hosts())
            same_host = parts.hostname.lower() == self._origin_host
            try:
                with self._hop_client() as http, _pinned_stream(
                        http, "GET", url, addresses,
                        headers=self._headers if same_host else {}) as resp:
                    if resp.status_code in (301, 302, 303, 307, 308) and resp.headers.get("location"):
                        url = urljoin(url, resp.headers["location"])
                        continue
                    if resp.status_code in (401, 403):
                        raise _err("file_drop_auth_failed", "The link refused the access",
                                   remote_status=resp.status_code)
                    if resp.status_code == 404:
                        raise _err("file_drop_path_not_found", "Nothing is published at that link")
                    if resp.status_code >= 300:
                        raise _err("file_drop_connection_failed", "The link answered an error",
                                   remote_status=resp.status_code)
                    if "text/html" in (resp.headers.get("content-type") or "").lower():
                        # A sign-in page, Drive's "cannot scan for viruses" page, a
                        # private file: a web page, not the data. Never read as sales.
                        raise _err("file_drop_url_not_a_file",
                                   "The link opens a web page, not a file")
                    data = bytearray()
                    for chunk in resp.iter_bytes():
                        data += chunk
                        if len(data) > self._max:
                            # One chunk over says "too large" to the poller
                            # without downloading the rest.
                            break
                    return _name_from(resp, url, self._configured_name), bytes(data)
            except httpx.HTTPError as exc:
                raise _err("file_drop_connection_failed", "Could not reach the link",
                           detail=type(exc).__name__) from exc
        raise _err("file_drop_connection_failed", "The link redirected too many times")

    def list_files(self) -> list[RemoteFile]:
        name, data = self._download()
        self._cache = (name, data)
        # mtime 0: a link has no stable modification time (an export link stamps
        # every request "now"), so "finished" means the same size on two looks.
        return [RemoteFile(name, len(data), 0.0)]

    def read(self, name: str, max_bytes: int) -> bytes:
        if self._cache is None or self._cache[0] != name:
            self.list_files()
        if self._cache is None or self._cache[0] != name:
            raise _gone(name)
        data = self._cache[1]
        if len(data) > max_bytes:
            raise _too_large(max_bytes)
        return data

    def move(self, name: str, folder: str) -> str:
        return name          # nothing to move on a web server; the ledger remembers

    def put_text(self, folder: str, name: str, text: str) -> None:
        return None

    def close(self) -> None:
        try:
            if self._http is not None:
                self._http.close()
        except Exception:
            pass
