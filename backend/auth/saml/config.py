"""A tenant's SAML configuration, write side: certificates, IdP metadata, rules.

The routes are `backend/api/v1/saml.py` (`/auth/saml/config`, `/auth/saml/
sp-metadata`); the sign-in half that READS the row is `service.py`. Rows the
retired Rust service wrote (`backend-rs/src/routes/saml.rs`) have exactly the
shape written here: `idp_certificates` is a JSON list of standard-base64 DER
strings, domains and group rules are normalised, and a row this module would
refuse to store is never needed to be read back.

Importing IdP metadata reads what an administrator PASTES (no URL is ever
fetched: a metadata URL would be a server-side request to an address a customer
chose, which is an SSRF surface this feature does not need). It rejects any
DOCTYPE outright (no entities, no XXE), accepts exactly one `EntityDescriptor`
holding exactly one `IDPSSODescriptor`, and takes from it only three things:
the entityID, the HTTP-Redirect sign-on URL, and the signing certificates. The
metadata's own signature is not checked: the administrator is the trust anchor,
and the certificates are re-validated like any pasted certificate.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm
from cryptography.hazmat.primitives.asymmetric import rsa

from backend.auth.saml.xmlsig import (
    DS, XmlSecurityError, child_elements, parse_xml, text_of,
)
from backend.auth.sso import service as sso
from backend.errors import AppError

MD = "urn:oasis:names:tc:SAML:2.0:metadata"
SAML2_PROTOCOL = "urn:oasis:names:tc:SAML:2.0:protocol"
BINDING_REDIRECT = "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect"
BINDING_POST = "urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST"
MAX_METADATA_BYTES = 256 * 1024
MAX_CERTS_IN_METADATA = 20
MAX_CERTIFICATES = 5
MIN_RSA_BITS = 2048
MAX_CERT_BYTES = 16 * 1024


# ── Certificates ─────────────────────────────────────────────────────────────

class CertError(Exception):
    def __init__(self, kind: str, bits: int = 0):
        super().__init__(kind)
        self.kind = kind          # unreadable | not_rsa | weak | expired
        self.bits = bits


@dataclass(frozen=True)
class CertInfo:
    der_b64: str              # standard base64 of the DER: what is stored
    fingerprint_sha256: str
    not_after: datetime
    rsa_bits: int


def decode_der(text: str) -> Optional[bytes]:
    """A PEM block, or bare base64, with any whitespace inside."""
    lines = [ln.strip() for ln in (text or "").splitlines()]
    body = "".join("".join(ln.split()) for ln in lines if not ln.startswith("-----"))
    try:
        der = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        return None
    return der if der and len(der) <= MAX_CERT_BYTES else None


def describe(text: str) -> CertInfo:
    """What a certificate says, without judging it: used to SHOW stored ones (an
    expired certificate must still be displayable so it can be replaced)."""
    der = decode_der(text)
    if der is None:
        raise CertError("unreadable")
    try:
        cert = x509.load_der_x509_certificate(der)
    except ValueError:
        raise CertError("unreadable") from None
    try:
        key = cert.public_key()
    except (UnsupportedAlgorithm, ValueError):
        raise CertError("not_rsa") from None
    if not isinstance(key, rsa.RSAPublicKey):
        raise CertError("not_rsa")
    return CertInfo(
        der_b64=base64.b64encode(der).decode(),
        fingerprint_sha256=hashlib.sha256(der).hexdigest(),
        not_after=cert.not_valid_after_utc,
        rsa_bits=key.key_size,
    )


def inspect(text: str, now: datetime) -> CertInfo:
    """Full check for a certificate being SAVED: readable, RSA, strong, unexpired."""
    info = describe(text)
    if info.rsa_bits < MIN_RSA_BITS:
        raise CertError("weak", info.rsa_bits)
    if info.not_after <= now:
        raise CertError("expired")
    return info


def validate_certificates(inputs: list[str]) -> list[CertInfo]:
    if not inputs:
        raise AppError("saml_metadata_no_certificate",
                       "At least one signing certificate is required.", status_code=422)
    now = datetime.now(timezone.utc)
    out: list[CertInfo] = []
    for i, raw in enumerate(inputs, start=1):
        try:
            info = inspect(raw, now)
        except CertError as exc:
            if exc.kind == "unreadable":
                raise AppError("saml_certificate_invalid",
                               "A certificate could not be read. Paste it as PEM or base64.",
                               status_code=422, params={"index": i}) from None
            if exc.kind == "not_rsa":
                raise AppError("saml_certificate_unsupported",
                               "Only RSA signing certificates are supported.",
                               status_code=422, params={"index": i}) from None
            if exc.kind == "weak":
                raise AppError("saml_certificate_weak",
                               "The certificate key is too short (2048 bits or more is required).",
                               status_code=422, params={"index": i, "bits": exc.bits}) from None
            raise AppError("saml_certificate_expired", "A certificate has already expired.",
                           status_code=422, params={"index": i}) from None
        if not any(c.fingerprint_sha256 == info.fingerprint_sha256 for c in out):
            out.append(info)
    if len(out) > MAX_CERTIFICATES:
        raise AppError("saml_too_many_certificates", "Too many certificates.",
                       status_code=422, params={"max": MAX_CERTIFICATES})
    return out


# ── IdP metadata ─────────────────────────────────────────────────────────────

class MetadataError(Exception):
    def __init__(self, kind: str):
        super().__init__(kind)
        self.kind = kind    # invalid | no_idp | no_redirect_binding | no_certificate | expired


@dataclass(frozen=True)
class IdpMetadata:
    entity_id: str
    sso_url: str
    certificates: list[str]     # as found: base64, whitespace stripped


_RFC3339 = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})[Tt ](\d{2}):(\d{2}):(\d{2})(\.\d+)?([Zz]|[+-]\d{2}:\d{2})$"
)


def _parse_rfc3339(text: str) -> datetime:
    m = _RFC3339.match(text.strip())
    if not m:
        raise MetadataError("invalid")
    year, month, day, hour, minute, second = (int(g) for g in m.groups()[:6])
    zone = m.group(8)
    try:
        base = datetime(year, month, day, hour, minute, min(second, 59), tzinfo=timezone.utc)
    except ValueError:
        raise MetadataError("invalid") from None
    if zone not in ("Z", "z"):
        sign = 1 if zone[0] == "+" else -1
        base -= sign * timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6]))
    return base


def parse_idp_metadata(xml: str, now: datetime) -> IdpMetadata:
    if len(xml.encode("utf-8")) > MAX_METADATA_BYTES or "\0" in xml:
        raise MetadataError("invalid")
    try:
        doc = parse_xml(xml.encode("utf-8"))
        root = doc.documentElement
        if root.namespaceURI != MD or root.localName != "EntityDescriptor":
            raise MetadataError("invalid")
        entity_id = (root.getAttribute("entityID") or "").strip()
        if not entity_id:
            raise MetadataError("invalid")
        if root.hasAttribute("validUntil"):
            if _parse_rfc3339(root.getAttribute("validUntil")) <= now:
                raise MetadataError("expired")

        idps = child_elements(root, MD, "IDPSSODescriptor")
        redirect: Optional[str] = None
        certs: list[str] = []
        for idp in idps:
            protocols = (idp.getAttribute("protocolSupportEnumeration") or "").split()
            if SAML2_PROTOCOL not in protocols:
                raise MetadataError("no_idp")
            for service in child_elements(idp, MD, "SingleSignOnService"):
                location = (service.getAttribute("Location") or "").strip()
                if (service.getAttribute("Binding") == BINDING_REDIRECT
                        and redirect is None and location):
                    redirect = location
            for key in child_elements(idp, MD, "KeyDescriptor"):
                if key.getAttribute("use") == "encryption":
                    continue
                for info in child_elements(key, None, "KeyInfo"):
                    for data in child_elements(info, None, "X509Data"):
                        for cert in child_elements(data, DS, "X509Certificate"):
                            compact = "".join(text_of(cert).split())
                            if compact:
                                if len(certs) >= MAX_CERTS_IN_METADATA:
                                    raise MetadataError("invalid")
                                certs.append(compact)
    except XmlSecurityError:
        raise MetadataError("invalid") from None
    if len(idps) != 1:
        raise MetadataError("no_idp")
    if redirect is None:
        raise MetadataError("no_redirect_binding")
    if not certs:
        raise MetadataError("no_certificate")
    return IdpMetadata(entity_id=entity_id, sso_url=redirect, certificates=certs)


def metadata_error(exc: MetadataError) -> AppError:
    code, message = {
        "invalid": ("saml_metadata_invalid", "That is not valid SAML metadata."),
        "no_idp": ("saml_metadata_no_idp",
                   "The metadata must describe exactly one SAML 2.0 identity provider."),
        "no_redirect_binding": ("saml_metadata_no_redirect_binding",
                                "The identity provider must offer the HTTP-Redirect sign-on binding."),
        "no_certificate": ("saml_metadata_no_certificate", "The metadata has no signing certificate."),
        "expired": ("saml_metadata_expired", "That metadata has expired."),
    }[exc.kind]
    return AppError(code, message, status_code=422)


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def sp_metadata(entity_id: str, acs_url: str) -> str:
    """The service provider metadata an administrator uploads to the IdP."""
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<md:EntityDescriptor xmlns:md="{MD}" entityID="{_esc(entity_id)}">\n'
        '  <md:SPSSODescriptor AuthnRequestsSigned="false" WantAssertionsSigned="true" '
        f'protocolSupportEnumeration="{SAML2_PROTOCOL}">\n'
        '    <md:NameIDFormat>urn:oasis:names:tc:SAML:1.1:nameid-format:emailAddress</md:NameIDFormat>\n'
        f'    <md:AssertionConsumerService Binding="{BINDING_POST}" Location="{_esc(acs_url)}" '
        'index="0" isDefault="true"/>\n'
        '  </md:SPSSODescriptor>\n'
        '</md:EntityDescriptor>\n'
    )


# ── Fields the request names ─────────────────────────────────────────────────

def validate_entity_id(raw: str) -> str:
    entity = raw.strip()
    if (not entity or len(entity) > 1024
            or any(c.isspace() or ord(c) < 32 or 0x7F <= ord(c) < 0xA0 for c in entity)):
        raise AppError("saml_entity_id_invalid", "The entity ID is empty or not valid.",
                       status_code=422)
    return entity


def validate_sso_url(raw: str) -> str:
    """https, a host, no credentials in the URL, no fragment."""
    def bad() -> AppError:
        return AppError("saml_sso_url_invalid", "The sign-on URL must be an https address.",
                        status_code=422)
    url = raw.strip()
    if not url.startswith("https://"):
        raise bad()
    rest = url[len("https://"):]
    authority = re.split(r"[/?#]", rest, maxsplit=1)[0]
    if (len(url) > 2048 or not authority or "@" in authority or "#" in url
            or any(c.isspace() or ord(c) < 32 or 0x7F <= ord(c) < 0xA0 or c == "\\" for c in url)):
        raise bad()
    host, sep, port = authority.rpartition(":")
    if not sep or not (port.isascii() and port.isdigit() or port == ""):
        host = authority
    if not host or host.startswith("."):
        raise bad()
    return url


def _attribute_name_ok(name: str, limit: int) -> bool:
    return (bool(name) and len(name) <= limit
            and all(c.isascii() and (c.isalnum() or c in "_.:/-") for c in name))


def clean_attribute_name(raw: Optional[str], code: str) -> Optional[str]:
    """An attribute name as SAML writes them: a short word or a URN / URL."""
    name = (raw or "").strip()
    if not name:
        return None
    if _attribute_name_ok(name, 300):
        return name
    raise AppError(code, "That attribute name is not valid.", status_code=422)


def clean_group_rules(attribute: Optional[str], rules: dict) -> tuple[Optional[str], dict]:
    attribute = clean_attribute_name(attribute, "saml_groups_attribute_invalid")
    cleaned: dict[str, str] = {}
    for group, role in (rules or {}).items():
        name = str(group).strip()
        if not name or len(name) > 200:
            raise AppError("sso_group_invalid", "A group name is empty or too long.",
                           status_code=422)
        if not isinstance(role, str) or role not in sso.ASSIGNABLE_ROLES:
            # `admin` lands here too, on purpose.
            shown = role if isinstance(role, str) else _json_text(role)
            raise AppError(
                "sso_group_role_invalid",
                "Groups can map to analyst or viewer only; administrators are never "
                "created by sign-in.",
                status_code=422, params={"role": shown[:30]},
            )
        cleaned[name] = role
    if len(cleaned) > sso.MAX_GROUP_RULES:
        raise AppError("sso_too_many_group_rules", "Too many group rules.",
                       status_code=422, params={"max": sso.MAX_GROUP_RULES})
    if cleaned and attribute is None:
        raise AppError("saml_groups_attribute_required",
                       "Name the attribute that carries the groups.", status_code=422)
    return attribute, cleaned


def _json_text(value) -> str:
    import json
    return json.dumps(value, separators=(",", ":"))


@dataclass
class Idp:
    """The identity provider a request names, after validation."""
    entity_id: str
    sso_url: str
    certs: list


def incomplete() -> AppError:
    return AppError(
        "saml_config_incomplete",
        "The identity provider is required: paste its metadata, or give its entity ID, "
        "sign-on URL and certificate.",
        status_code=422,
    )
