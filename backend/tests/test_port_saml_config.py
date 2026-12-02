"""SAML configuration routes (`/api/v1/auth/saml/config`, `/sp-metadata`), ported from Rust.

The unit classes mirror the Rust unit tests (certificates, IdP metadata, URL and
entity-id rules, domains and group mappings); the route classes drive the HTTP
surface with permission pairs, cross-tenant refusals and database assertions;
the last class feeds rows written the way the retired Rust routes wrote them to
the sign-in code that already served them.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import json
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest
from cryptography import x509
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

from backend.auth.saml import config as saml_config
from backend.auth.saml import service as saml_service
from backend.auth.saml import store as saml_store
from backend.auth.saml.xmlsig import load_certificates
from backend.db.connection import execute, query, query_one
from backend.errors import AppError
from backend.tests import saml_fixtures as fx

FRONTEND = "http://localhost:5000"
URL = "/api/v1/auth/saml/config"
SP_URL = "/api/v1/auth/saml/sp-metadata"
MD = saml_config.MD
DS = saml_config.DS


# ── certificates ─────────────────────────────────────────────────────────────

def _cert(key, *, days_valid=3650, days_ago=1, sign_hash=hashes.SHA256()) -> str:
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "idp.example.test")])
    now = dt.datetime.now(dt.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - dt.timedelta(days=days_ago + 1))
            .not_valid_after(now + dt.timedelta(days=days_valid))
            .sign(key, sign_hash))
    return base64.b64encode(cert.public_bytes(serialization.Encoding.DER)).decode()


def _rsa(bits=2048):
    return rsa.generate_private_key(public_exponent=65537, key_size=bits)


@pytest.fixture(scope="module")
def certs():
    good_key = _rsa()
    return {
        "good": _cert(good_key),
        "other": _cert(_rsa()),
        "weak": _cert(_rsa(1024)),
        "ec": _cert(ec.generate_private_key(ec.SECP256R1())),
        "expired": _cert(good_key, days_valid=-1, days_ago=30),
    }


def _pem(b64: str, wrap=64) -> str:
    body = "\n".join(b64[i:i + wrap] for i in range(0, len(b64), wrap))
    return f"-----BEGIN CERTIFICATE-----\n{body}\n-----END CERTIFICATE-----\n"


class TestCertificates:
    def test_a_good_rsa_certificate_is_read(self, certs):
        info = saml_config.inspect(certs["good"], dt.datetime.now(dt.timezone.utc))
        assert info.rsa_bits == 2048 and len(info.fingerprint_sha256) == 64
        assert info.not_after > dt.datetime.now(dt.timezone.utc)
        assert info.der_b64 == certs["good"]
        assert info.fingerprint_sha256 == hashlib.sha256(base64.b64decode(certs["good"])).hexdigest()

    def test_pem_and_wrapped_base64_are_accepted_and_normalised(self, certs):
        now = dt.datetime.now(dt.timezone.utc)
        wrapped = "\n".join(certs["good"][i:i + 64] for i in range(0, len(certs["good"]), 64))
        assert saml_config.inspect(_pem(certs["good"]), now).der_b64 == certs["good"]
        assert saml_config.inspect(wrapped, now).der_b64 == certs["good"]
        assert saml_config.inspect("  " + certs["good"] + "  \n", now).der_b64 == certs["good"]

    def test_weak_ec_expired_and_garbage_are_refused(self, certs):
        now = dt.datetime.now(dt.timezone.utc)

        def kind(text):
            with pytest.raises(saml_config.CertError) as e:
                saml_config.inspect(text, now)
            return e.value.kind, e.value.bits

        assert kind(certs["weak"]) == ("weak", 1024)
        assert kind(certs["ec"])[0] == "not_rsa"
        assert kind(certs["expired"])[0] == "expired"
        for bad in ("", "not base64!!", "AAAA", "MIIB"):
            assert kind(bad)[0] == "unreadable", bad
        padded = base64.b64encode(base64.b64decode(certs["good"]) + b"\0").decode()
        assert kind(padded)[0] == "unreadable"

    def test_expiry_is_judged_against_the_clock_given(self, certs):
        far = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=365 * 30)
        with pytest.raises(saml_config.CertError) as e:
            saml_config.inspect(certs["good"], far)
        assert e.value.kind == "expired"

    def test_an_expired_certificate_can_still_be_described(self, certs):
        assert saml_config.describe(certs["expired"]).not_after < dt.datetime.now(dt.timezone.utc)

    def test_certificates_are_judged_one_by_one_and_deduplicated(self, certs):
        assert len(saml_config.validate_certificates([certs["good"], certs["good"]])) == 1

        def refused(inputs):
            with pytest.raises(AppError) as e:
                saml_config.validate_certificates(inputs)
            return e.value

        assert refused([]).code == "saml_metadata_no_certificate"
        weak = refused([certs["weak"]])
        assert (weak.code, weak.params) == ("saml_certificate_weak", {"index": 1, "bits": 1024})
        assert refused([certs["ec"]]).code == "saml_certificate_unsupported"
        assert refused([certs["expired"]]).code == "saml_certificate_expired"
        assert refused(["garbage"]).code == "saml_certificate_invalid"
        assert refused([certs["good"], "garbage"]).params == {"index": 2}

    def test_more_than_five_distinct_certificates_are_refused(self):
        many = [_cert(_rsa()) for _ in range(6)]
        with pytest.raises(AppError) as e:
            saml_config.validate_certificates(many)
        assert e.value.code == "saml_too_many_certificates" and e.value.params == {"max": 5}


# ── IdP metadata ─────────────────────────────────────────────────────────────

NOW = dt.datetime(2026, 10, 6, tzinfo=dt.timezone.utc)
GOOD_BODY = f"""<md:IDPSSODescriptor protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
  <md:KeyDescriptor use="signing"><ds:KeyInfo><ds:X509Data><ds:X509Certificate>
    AAAA
    BBBB
  </ds:X509Certificate></ds:X509Data></ds:KeyInfo></md:KeyDescriptor>
  <md:KeyDescriptor use="encryption"><ds:KeyInfo><ds:X509Data><ds:X509Certificate>ENCR</ds:X509Certificate></ds:X509Data></ds:KeyInfo></md:KeyDescriptor>
  <md:KeyDescriptor><ds:KeyInfo><ds:X509Data><ds:X509Certificate>CCCC</ds:X509Certificate></ds:X509Data></ds:KeyInfo></md:KeyDescriptor>
  <md:SingleSignOnService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-POST" Location="https://idp.example.test/post"/>
  <md:SingleSignOnService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect" Location="https://idp.example.test/redirect"/>
</md:IDPSSODescriptor>"""


def _doc(body=GOOD_BODY, root_attrs="", entity=" https://idp.example.test/meta "):
    return (f'<?xml version="1.0"?><md:EntityDescriptor xmlns:md="{MD}" xmlns:ds="{DS}" '
            f'entityID="{entity}" {root_attrs}>{body}</md:EntityDescriptor>')


def _md_kind(xml):
    with pytest.raises(saml_config.MetadataError) as e:
        saml_config.parse_idp_metadata(xml, NOW)
    return e.value.kind


class TestMetadata:
    def test_reads_entity_redirect_url_and_signing_certificates_only(self):
        m = saml_config.parse_idp_metadata(_doc(), NOW)
        assert m.entity_id == "https://idp.example.test/meta"
        assert m.sso_url == "https://idp.example.test/redirect"
        assert m.certificates == ["AAAABBBB", "CCCC"]       # the encryption key is not a signing key

    def test_prefixes_do_not_matter_namespaces_do(self):
        xml = """<EntityDescriptor xmlns="urn:oasis:names:tc:SAML:2.0:metadata" entityID="e">
          <IDPSSODescriptor protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol">
            <KeyDescriptor><KeyInfo xmlns="http://www.w3.org/2000/09/xmldsig#"><X509Data><X509Certificate>ZZ</X509Certificate></X509Data></KeyInfo></KeyDescriptor>
            <SingleSignOnService Binding="urn:oasis:names:tc:SAML:2.0:bindings:HTTP-Redirect" Location="https://i/s"/>
          </IDPSSODescriptor></EntityDescriptor>"""
        assert saml_config.parse_idp_metadata(xml, NOW).certificates == ["ZZ"]
        assert _md_kind(xml.replace("urn:oasis:names:tc:SAML:2.0:metadata", "urn:evil")) == "invalid"

    def test_doctype_is_refused_outright(self):
        xml = '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]>' + _doc()
        assert _md_kind(xml) == "invalid"

    def test_structural_refusals(self):
        assert _md_kind("") == "invalid"
        assert _md_kind("<a/>") == "invalid"
        assert _md_kind("<a><b></a>") == "invalid"
        assert _md_kind(_doc(GOOD_BODY + GOOD_BODY)) == "no_idp"           # two IdPs: ambiguous
        sp = '<md:SPSSODescriptor protocolSupportEnumeration="urn:oasis:names:tc:SAML:2.0:protocol"/>'
        assert _md_kind(_doc(sp)) == "no_idp"
        assert _md_kind(_doc(GOOD_BODY.replace("SAML:2.0:protocol", "SAML:1.1:protocol"))) == "no_idp"
        assert _md_kind(_doc(GOOD_BODY.replace("HTTP-Redirect", "SOAP"))) == "no_redirect_binding"
        no_cert = GOOD_BODY.replace('use="signing"', 'use="encryption"').replace(
            "<md:KeyDescriptor><ds:KeyInfo><ds:X509Data><ds:X509Certificate>CCCC</ds:X509Certificate>"
            "</ds:X509Data></ds:KeyInfo></md:KeyDescriptor>", "")
        assert _md_kind(_doc(no_cert)) == "no_certificate"
        assert _md_kind(_doc(entity="  ")) == "invalid"

    def test_valid_until(self):
        assert _md_kind(_doc(root_attrs='validUntil="2020-01-01T00:00:00Z"')) == "expired"
        assert saml_config.parse_idp_metadata(_doc(root_attrs='validUntil="2030-01-01T00:00:00Z"'), NOW)
        assert saml_config.parse_idp_metadata(_doc(root_attrs='validUntil="2030-01-01T00:00:00+02:00"'), NOW)
        assert _md_kind(_doc(root_attrs='validUntil="soon"')) == "invalid"

    def test_oversized_and_nul_input_is_refused(self):
        assert _md_kind("a" * (saml_config.MAX_METADATA_BYTES + 1)) == "invalid"
        assert _md_kind(_doc().replace("<md:IDP", "\0<md:IDP")) == "invalid"

    def test_sp_metadata_escapes_and_is_well_formed(self):
        xml = saml_config.sp_metadata("https://x/sp/t&1", "https://x/acs")
        assert 'entityID="https://x/sp/t&amp;1"' in xml and 'Location="https://x/acs"' in xml
        assert "HTTP-POST" in xml and 'WantAssertionsSigned="true"' in xml
        from xml.dom import minidom
        root = minidom.parseString(xml.encode()).documentElement
        assert root.getAttribute("entityID") == "https://x/sp/t&1"


# ── field rules ──────────────────────────────────────────────────────────────

class TestFieldRules:
    def test_sso_url_must_be_plain_https(self):
        assert saml_config.validate_sso_url("https://idp.example.com/sso?x=1")
        assert saml_config.validate_sso_url("https://idp.example.com:8443/sso")
        for bad in ["http://idp.example.com/sso", "javascript:alert(1)", "https://", "https://user:pw@idp.example.com/",
                    "https://idp.example.com/a#frag", "https://idp.example.com/a b", "//idp.example.com", "",
                    "https:///x", "https://idp.example.com\\@evil.test/", "https://.example.com/"]:
            with pytest.raises(AppError) as e:
                saml_config.validate_sso_url(bad)
            assert e.value.code == "saml_sso_url_invalid", bad

    def test_entity_id_is_one_token(self):
        assert saml_config.validate_entity_id("  https://idp.example.com/meta ") == "https://idp.example.com/meta"
        for bad in ("two words", "", "x" * 1025, "tab\there"):
            with pytest.raises(AppError) as e:
                saml_config.validate_entity_id(bad)
            assert e.value.code == "saml_entity_id_invalid"

    def test_group_rules_never_map_to_admin(self):
        with pytest.raises(AppError) as e:
            saml_config.clean_group_rules("groups", {"Ops": "admin"})
        assert e.value.code == "sso_group_role_invalid" and e.value.params == {"role": "admin"}
        attr, cleaned = saml_config.clean_group_rules(" groups ", {"Ops": "analyst", " Viewers ": "viewer"})
        assert attr == "groups" and cleaned == {"Ops": "analyst", "Viewers": "viewer"}
        with pytest.raises(AppError) as e:
            saml_config.clean_group_rules(None, {"Ops": "analyst"})
        assert e.value.code == "saml_groups_attribute_required"
        with pytest.raises(AppError) as e:
            saml_config.clean_group_rules("bad name", {})
        assert e.value.code == "saml_groups_attribute_invalid"
        with pytest.raises(AppError) as e:
            saml_config.clean_group_rules("g", {"x": 5})
        assert e.value.code == "sso_group_role_invalid" and e.value.params == {"role": "5"}
        assert saml_config.clean_attribute_name("http://schemas.xmlsoap.org/claims/Group", "x")
        assert saml_config.clean_attribute_name("  ", "x") is None


# ── routes ───────────────────────────────────────────────────────────────────

@pytest.fixture
def sso_on(monkeypatch, client):
    execute("DELETE FROM service_config WHERE service = 'enterprise_sso'")
    from backend.service_config import store
    store.invalidate()
    monkeypatch.setattr("backend.config.settings.enterprise_sso_enabled", True)
    monkeypatch.setattr("backend.config.settings.frontend_url", FRONTEND)
    monkeypatch.setattr("backend.config.settings.integrations_secret_key", Fernet.generate_key().decode())
    client.cookies.clear()
    yield
    client.cookies.clear()


class Company:
    """A tenant with an admin (verified, on its own domain), an analyst and a viewer."""

    def __init__(self, client, role="admin"):
        from backend.tenants.service import create_tenant
        from backend.users import service as user_svc
        self.domain = f"c{uuid4().hex[:10]}.example.com"
        self.tenant = create_tenant(f"pytest-saml-{uuid4().hex[:8]}")
        self.tid = self.tenant["id"]
        self.users, self.headers = {}, {}
        for r in ("admin", "analyst", "viewer"):
            u = user_svc.create_user(tenant_id=self.tid, email=f"{r}@{self.domain}",
                                     password="TestPass123!", role=r, full_name=r)
            user_svc.mark_verified(self.tid, u["id"])
            self.users[r] = u
            login = client.post("/api/v1/auth/login", json={"email": f"{r}@{self.domain}",
                                                             "password": "TestPass123!"})
            assert login.status_code == 200, login.text
            self.headers[r] = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}

    def body(self, certs, **over):
        b = {"idp_entity_id": "https://idp.example.test/meta", "sso_url": "https://idp.example.test/sso",
             "certificates": [certs["good"]], "allowed_domains": [self.domain]}
        b.update(over)
        return b

    def row(self):
        return query_one("SELECT * FROM saml_providers WHERE tenant_id = %s", (self.tid,))

    def domains(self):
        return [r["domain"] for r in query("SELECT domain FROM sso_domains WHERE tenant_id = %s", (self.tid,))]

    def events(self, action):
        return query("SELECT user_id, resource, context FROM activity_logs WHERE tenant_id = %s AND action = %s "
                     "ORDER BY created_at", (self.tid, action))

    def cleanup(self):
        execute("DELETE FROM tenants WHERE id = %s", (self.tid,))


def _identity(tid, user_id, subject="n1", email="a@b.c"):
    execute("INSERT INTO user_identities (id, user_id, tenant_id, provider, subject, email) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (f"uid_{uuid4().hex[:12]}", user_id, tid, f"saml:{tid}", subject, email))


@pytest.fixture
def company(client, sso_on):
    c = Company(client)
    yield c
    c.cleanup()


@pytest.fixture
def second_company(client, sso_on):
    c = Company(client)
    yield c
    c.cleanup()


class TestGetConfig:
    def test_nothing_configured(self, client, company):
        r = client.get(URL, headers=company.headers["admin"])
        assert r.status_code == 200
        d = r.json()["data"]
        assert d["instance_enabled"] is True and d["config"] is None
        assert d["sp"] == {"entity_id": f"{FRONTEND}/api/v1/auth/saml/sp/{company.tid}",
                           "acs_url": f"{FRONTEND}/api/v1/auth/saml/acs"}

    def test_admin_only(self, client, company):
        for role in ("analyst", "viewer"):
            r = client.get(URL, headers=company.headers[role])
            assert r.status_code == 403 and r.json()["error_code"] == "role_not_permitted"
            assert client.get(SP_URL, headers=company.headers[role]).status_code == 403
        assert client.get(URL).status_code in (401, 403)

    def test_instance_switch_is_reported(self, client, company, monkeypatch):
        monkeypatch.setattr("backend.config.settings.enterprise_sso_enabled", False)
        assert client.get(URL, headers=company.headers["admin"]).json()["data"]["instance_enabled"] is False


class TestSuspendedTenant:
    def test_an_expired_trial_admin_may_still_configure_saml(self, client, company, certs, monkeypatch):
        execute("UPDATE tenants SET trial_ends_at = NOW() - INTERVAL '1 day' WHERE id = %s", (company.tid,))
        monkeypatch.setattr("backend.config.settings.testing_mode", False)
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        assert r.status_code == 200, r.text
        assert company.row() is not None


class TestSpMetadata:
    def test_download(self, client, company):
        r = client.get(SP_URL, headers=company.headers["admin"])
        assert r.status_code == 200
        assert r.headers["content-type"] == "application/samlmetadata+xml; charset=utf-8"
        assert r.headers["content-disposition"] == 'attachment; filename="stockai-saml-sp-metadata.xml"'
        assert r.headers["cache-control"] == "no-store"
        from xml.dom import minidom
        root = minidom.parseString(r.content).documentElement
        assert root.getAttribute("entityID") == f"{FRONTEND}/api/v1/auth/saml/sp/{company.tid}"
        acs = root.getElementsByTagNameNS(MD, "AssertionConsumerService")[0]
        assert acs.getAttribute("Location") == f"{FRONTEND}/api/v1/auth/saml/acs"

    def test_refused_when_the_instance_has_it_off(self, client, company, monkeypatch):
        monkeypatch.setattr("backend.config.settings.enterprise_sso_enabled", False)
        r = client.get(SP_URL, headers=company.headers["admin"])
        assert r.status_code == 409 and r.json()["error_code"] == "sso_instance_disabled"


class TestPutConfig:
    def test_explicit_fields_are_stored_in_the_shape_signin_reads(self, client, company, certs):
        r = client.put(URL, headers=company.headers["admin"],
                       json=company.body(certs, certificates=[_pem(certs["good"])], allowed_domains=[f" @{company.domain.upper()} "],
                                         email_attribute=" mail ", groups_attribute="groups",
                                         group_roles={" Ops ": "analyst"}, default_role="analyst"))
        assert r.status_code == 200, r.text
        cfg = r.json()["data"]["config"]
        assert cfg["idp_entity_id"] == "https://idp.example.test/meta" and cfg["enabled"] is True
        assert cfg["allowed_domains"] == [company.domain] and cfg["default_role"] == "analyst"
        assert cfg["email_attribute"] == "mail" and cfg["groups_attribute"] == "groups"
        assert cfg["group_roles"] == {"Ops": "analyst"} and cfg["enforce_sso"] is False
        assert cfg["admin_signed_in"] is False and cfg["updated_at"]
        assert len(cfg["certificates"]) == 1
        c0 = cfg["certificates"][0]
        assert c0["fingerprint_sha256"] == hashlib.sha256(base64.b64decode(certs["good"])).hexdigest()
        assert c0["expired"] is False and c0["not_after"].endswith("+00:00")
        row = company.row()
        assert row["idp_certificates"] == [certs["good"]], "stored as the standard base64 of the DER"
        assert row["allowed_domains"] == [company.domain] and row["default_role"] == "analyst"
        assert row["updated_by"] == company.users["admin"]["id"] and row["sso_url"] == "https://idp.example.test/sso"
        assert company.domains() == [company.domain]
        # what the sign-in code reads works
        assert len(load_certificates(row["idp_certificates"])) == 1
        ev = company.events("account.saml_config_changed")
        assert len(ev) == 1 and ev[0]["resource"] == "saml"
        assert ev[0]["context"]["idp_entity_id"] == "https://idp.example.test/meta"
        assert ev[0]["context"]["domains"] == company.domain and ev[0]["context"]["enabled"] is True

    def test_pasted_metadata_is_the_other_way_to_name_the_idp(self, client, company, certs):
        xml = _doc(GOOD_BODY.replace("AAAA\n    BBBB", certs["good"]).replace("CCCC", certs["other"]))
        r = client.put(URL, headers=company.headers["admin"],
                       json={"metadata_xml": xml, "allowed_domains": [company.domain]})
        assert r.status_code == 200, r.text
        row = company.row()
        assert row["idp_entity_id"] == "https://idp.example.test/meta"
        assert row["sso_url"] == "https://idp.example.test/redirect"
        assert row["idp_certificates"] == [certs["good"], certs["other"]]

    def test_metadata_and_fields_together_are_ambiguous_and_half_a_provider_is_incomplete(
            self, client, company, certs):
        h = company.headers["admin"]
        r = client.put(URL, headers=h, json=company.body(certs, metadata_xml=_doc()))
        assert r.status_code == 422 and r.json()["error_code"] == "saml_idp_source_ambiguous"
        r = client.put(URL, headers=h, json={"idp_entity_id": "https://e/m", "allowed_domains": [company.domain]})
        assert r.status_code == 422 and r.json()["error_code"] == "saml_config_incomplete"
        r = client.put(URL, headers=h, json={"allowed_domains": [company.domain]})
        assert r.status_code == 422 and r.json()["error_code"] == "saml_config_incomplete"
        r = client.put(URL, headers=h, json={"metadata_xml": "not xml", "allowed_domains": [company.domain]})
        assert r.status_code == 422 and r.json()["error_code"] == "saml_metadata_invalid"
        assert company.row() is None and company.domains() == []

    @pytest.mark.parametrize("over,code", [
        ({"sso_url": "http://idp.example.test/sso"}, "saml_sso_url_invalid"),
        ({"idp_entity_id": "two words"}, "saml_entity_id_invalid"),
        ({"certificates": ["garbage"]}, "saml_certificate_invalid"),
        ({"certificates": []}, "saml_metadata_no_certificate"),
        ({"default_role": "admin"}, "sso_default_role_invalid"),
        ({"email_attribute": "bad name"}, "saml_email_attribute_invalid"),
        ({"groups_attribute": "g", "group_roles": {"Ops": "admin"}}, "sso_group_role_invalid"),
        ({"group_roles": {"Ops": "analyst"}}, "saml_groups_attribute_required"),
        ({"allowed_domains": ["gmail.com"]}, "sso_domain_not_allowed"),
        ({"allowed_domains": ["nodot"]}, "sso_domain_invalid"),
        ({"allowed_domains": []}, "sso_domain_required"),
        ({"allowed_domains": ["other-domain.example.org"]}, "sso_domain_not_owned"),
    ])
    def test_refusals_store_nothing(self, client, company, certs, over, code):
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs, **over))
        assert r.status_code == 422, r.text
        assert r.json()["error_code"] == code
        assert company.row() is None and company.domains() == []
        assert company.events("account.saml_config_changed") == []

    def test_certificate_refusals_say_which(self, client, company, certs):
        for key, code in (("weak", "saml_certificate_weak"), ("ec", "saml_certificate_unsupported"),
                          ("expired", "saml_certificate_expired")):
            r = client.put(URL, headers=company.headers["admin"],
                           json=company.body(certs, certificates=[certs["good"], certs[key]]))
            assert r.json()["error_code"] == code and r.json()["error_params"]["index"] == 2

    def test_the_admin_must_own_a_domain_with_a_verified_address(self, client, company, certs):
        execute("UPDATE users SET email_verified = FALSE WHERE id = %s", (company.users["admin"]["id"],))
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        assert r.status_code == 422 and r.json()["error_code"] == "sso_domain_not_owned"
        assert r.json()["error_params"] == {"domain": company.domain}

    def test_body_types_are_checked(self, client, company):
        h = company.headers["admin"]
        assert client.put(URL, headers=h, json={}).status_code == 422
        assert client.put(URL, headers=h, json={"allowed_domains": "a.com"}).status_code == 422
        assert client.put(URL, headers=h, json={"allowed_domains": ["a.com"], "enabled": "maybe"}).status_code == 422
        assert client.put(URL, headers=h, json={"allowed_domains": ["a.com"], "group_roles": []}).status_code == 422

    def test_instance_switch_off_refuses(self, client, company, certs, monkeypatch):
        monkeypatch.setattr("backend.config.settings.enterprise_sso_enabled", False)
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        assert r.status_code == 409 and r.json()["error_code"] == "sso_instance_disabled"
        assert company.row() is None

    def test_viewer_and_analyst_are_denied_and_nothing_is_written(self, client, company, certs):
        for role in ("analyst", "viewer"):
            assert client.put(URL, headers=company.headers[role], json=company.body(certs)).status_code == 403
        assert company.row() is None and company.domains() == []

    def test_a_domain_belongs_to_one_tenant(self, client, company, second_company, certs):
        execute("INSERT INTO sso_domains (domain, tenant_id) VALUES (%s, %s)", (company.domain, second_company.tid))
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        assert r.status_code == 409 and r.json()["error_code"] == "sso_domain_taken"
        assert r.json()["error_params"] == {"domain": company.domain}
        assert company.row() is None
        assert second_company.domains() == [company.domain]

    def test_one_protocol_per_tenant(self, client, company, certs):
        execute("""INSERT INTO sso_providers (tenant_id, issuer, client_id, client_secret_enc,
                       authorization_endpoint, token_endpoint, jwks_uri, token_auth_method, allowed_domains)
                   VALUES (%s, 'https://i', 'c', 'x', 'https://i/a', 'https://i/t', 'https://i/j',
                           'client_secret_post', '[]'::jsonb)""", (company.tid,))
        r = client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        assert r.status_code == 409 and r.json()["error_code"] == "sso_protocol_conflict"
        assert company.row() is None

    def test_a_second_put_without_an_idp_keeps_the_stored_one(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        r = client.put(URL, headers=h, json={"allowed_domains": [company.domain], "default_role": "analyst"})
        assert r.status_code == 200, r.text
        row = company.row()
        assert row["default_role"] == "analyst" and row["idp_certificates"] == [certs["good"]]
        assert row["idp_entity_id"] == "https://idp.example.test/meta"

    def test_changing_the_entity_id_drops_the_linked_identities(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        provider = f"saml:{company.tid}"
        _identity(company.tid, company.users["viewer"]["id"], "n1", f"viewer@{company.domain}")
        client.put(URL, headers=h, json=company.body(certs, sso_url="https://idp.example.test/other"))
        assert query_one("SELECT COUNT(*) AS n FROM user_identities WHERE provider = %s", (provider,))["n"] == 1
        client.put(URL, headers=h, json=company.body(certs, idp_entity_id="https://another.example.test/meta"))
        assert query_one("SELECT COUNT(*) AS n FROM user_identities WHERE provider = %s", (provider,))["n"] == 0

    def test_a_domain_removed_from_the_list_is_released(self, client, company, certs):
        h = company.headers["admin"]
        extra = f"x{uuid4().hex[:8]}.example.org"
        client.put(URL, headers=h, json=company.body(certs, allowed_domains=[company.domain, extra]))
        assert sorted(company.domains()) == sorted([company.domain, extra])
        client.put(URL, headers=h, json=company.body(certs))
        assert company.domains() == [company.domain]


class TestEnforcement:
    def _sign_in_admin_through_saml(self, company):
        _identity(company.tid, company.users["admin"]["id"], "n-admin", f"admin@{company.domain}")

    def test_enforcing_needs_an_admin_to_have_signed_in_through_it(self, client, company, certs):
        h = company.headers["admin"]
        r = client.put(URL, headers=h, json=company.body(certs, enforce_sso=True))
        assert r.status_code == 409 and r.json()["error_code"] == "sso_enforce_needs_admin_sign_in"
        assert company.row() is None
        client.put(URL, headers=h, json=company.body(certs))
        self._sign_in_admin_through_saml(company)
        ok = client.put(URL, headers=h, json=company.body(certs, enforce_sso=True))
        assert ok.status_code == 200 and ok.json()["data"]["config"]["admin_signed_in"] is True
        assert company.row()["enforce_sso"] is True

    def test_enforcing_needs_the_provider_enabled(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        self._sign_in_admin_through_saml(company)
        r = client.put(URL, headers=h, json=company.body(certs, enforce_sso=True, enabled=False))
        assert r.status_code == 422 and r.json()["error_code"] == "sso_enforce_needs_enabled"
        assert company.row()["enforce_sso"] is False

    def test_a_request_that_swaps_the_provider_cannot_also_enforce(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        self._sign_in_admin_through_saml(company)
        for over in ({"idp_entity_id": "https://other.example.test/meta"},
                     {"sso_url": "https://idp.example.test/new-sso"},
                     {"certificates": [certs["other"]]}):
            r = client.put(URL, headers=h, json=company.body(certs, enforce_sso=True, **over))
            assert r.status_code == 409 and r.json()["error_code"] == "sso_enforce_needs_admin_sign_in", over
        assert company.row()["enforce_sso"] is False and company.row()["idp_entity_id"] == "https://idp.example.test/meta"
        # a certificate set that SHARES one stored certificate is a rotation, not a swap
        ok = client.put(URL, headers=h, json=company.body(certs, enforce_sso=True,
                                                          certificates=[certs["good"], certs["other"]]))
        assert ok.status_code == 200, ok.text

    def test_enforcement_locks_the_password_door_the_python_login_guards(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        self._sign_in_admin_through_saml(company)
        client.put(URL, headers=h, json=company.body(certs, enforce_sso=True))
        r = client.post("/api/v1/auth/login", json={"email": f"viewer@{company.domain}", "password": "TestPass123!"})
        assert r.status_code == 403, r.text


class TestDeleteConfig:
    def test_removes_the_provider_domains_and_identities(self, client, company, certs):
        h = company.headers["admin"]
        client.put(URL, headers=h, json=company.body(certs))
        _identity(company.tid, company.users["viewer"]["id"])
        r = client.delete(URL, headers=h)
        assert r.status_code == 200 and r.json()["data"] == {"removed": True}
        assert company.row() is None and company.domains() == []
        assert query_one("SELECT COUNT(*) AS n FROM user_identities WHERE provider = %s",
                         (f"saml:{company.tid}",))["n"] == 0
        ev = company.events("account.saml_config_removed")
        assert len(ev) == 1 and ev[0]["context"]["idp_entity_id"] == "https://idp.example.test/meta"
        assert client.get(URL, headers=h).json()["data"]["config"] is None

    def test_nothing_to_remove_is_a_404(self, client, company):
        r = client.delete(URL, headers=company.headers["admin"])
        assert r.status_code == 404 and r.json()["error_code"] == "sso_not_configured"
        assert company.events("account.saml_config_removed") == []

    def test_viewer_and_analyst_are_denied_and_the_row_stays(self, client, company, certs):
        client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        for role in ("analyst", "viewer"):
            assert client.delete(URL, headers=company.headers[role]).status_code == 403
        assert company.row() is not None and company.domains() == [company.domain]

    def test_another_tenants_configuration_is_untouched(self, client, company, second_company, certs):
        client.put(URL, headers=second_company.headers["admin"], json=second_company.body(certs))
        assert client.delete(URL, headers=company.headers["admin"]).status_code == 404
        assert second_company.row() is not None and second_company.domains() == [second_company.domain]
        assert client.get(URL, headers=company.headers["admin"]).json()["data"]["config"] is None


# ── Rows written by the retired Rust routes ──────────────────────────────────

class TestRustWrittenRows:
    """The row shape of `saml.rs`: `idp_certificates` is a JSON list of standard
    base64 DER strings (`CertInfo.der_b64`), domains and group rules are already
    normalised, `updated_by` is the admin."""

    @pytest.fixture
    def rust_row(self, company, certs):
        execute(
            """INSERT INTO saml_providers
                   (tenant_id, idp_entity_id, sso_url, idp_certificates, allowed_domains, default_role,
                    enforce_sso, email_attribute, groups_attribute, group_roles, enabled, updated_by)
               VALUES (%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s,%s::jsonb,%s,%s)""",
            (company.tid, "https://idp.example.test/meta", "https://idp.example.test/sso",
             json.dumps([certs["good"], certs["expired"]]), json.dumps([company.domain]), "analyst", False,
             "mail", "groups", json.dumps({"Ops": "analyst"}), True, company.users["admin"]["id"]),
        )
        execute("INSERT INTO sso_domains (domain, tenant_id) VALUES (%s, %s)", (company.domain, company.tid))
        return company

    def test_get_shows_each_stored_certificate_even_an_expired_one(self, client, rust_row, certs):
        cfg = client.get(URL, headers=rust_row.headers["admin"]).json()["data"]["config"]
        assert [c["expired"] for c in cfg["certificates"]] == [False, True]
        assert cfg["certificates"][0]["fingerprint_sha256"] == hashlib.sha256(
            base64.b64decode(certs["good"])).hexdigest()
        assert cfg["default_role"] == "analyst" and cfg["group_roles"] == {"Ops": "analyst"}
        assert cfg["email_attribute"] == "mail" and cfg["groups_attribute"] == "groups"

    def test_an_unreadable_stored_certificate_is_shown_as_unknown(self, client, rust_row):
        execute("UPDATE saml_providers SET idp_certificates = '[\"@@\"]'::jsonb WHERE tenant_id = %s", (rust_row.tid,))
        cfg = client.get(URL, headers=rust_row.headers["admin"]).json()["data"]["config"]
        assert cfg["certificates"] == [{"fingerprint_sha256": None, "not_after": None, "expired": None}]

    def test_the_signin_code_reads_the_stored_certificates_and_starts(self, client, rust_row, certs):
        assert len(load_certificates([certs["good"]])) == 1
        r = client.get(f"/api/v1/auth/saml/start?email=admin@{rust_row.domain}", follow_redirects=False)
        assert r.status_code == 302, r.text
        loc = urlparse(r.headers["location"])
        assert f"{loc.scheme}://{loc.netloc}{loc.path}" == "https://idp.example.test/sso"
        assert "SAMLRequest" in parse_qs(loc.query)
        assert saml_service.get_row(rust_row.tid)["idp_certificates"][0] == certs["good"]

    def test_a_put_without_an_idp_carries_the_rust_stored_certificates_forward(self, client, rust_row, certs):
        # the expired certificate is displayable but unreadable-as-new is not an error
        r = client.put(URL, headers=rust_row.headers["admin"],
                       json={"allowed_domains": [rust_row.domain], "default_role": "viewer"})
        assert r.status_code == 200, r.text
        row = rust_row.row()
        assert row["idp_certificates"] == [certs["good"], certs["expired"]]
        assert row["default_role"] == "viewer"

    def test_a_put_that_names_the_same_certificate_is_a_rotation_not_a_swap(self, client, rust_row, certs):
        _identity(rust_row.tid, rust_row.users["admin"]["id"])
        r = client.put(URL, headers=rust_row.headers["admin"], json={
            "idp_entity_id": "https://idp.example.test/meta", "sso_url": "https://idp.example.test/sso",
            "certificates": [certs["good"], certs["other"]], "allowed_domains": [rust_row.domain],
            "enforce_sso": True})
        assert r.status_code == 200, r.text
        assert rust_row.row()["idp_certificates"] == [certs["good"], certs["other"]]

    def test_what_python_writes_is_what_rust_stored(self, client, company, certs):
        """Same column shapes as a Rust-written row: a list of base64 strings."""
        client.put(URL, headers=company.headers["admin"], json=company.body(certs))
        row = company.row()
        assert isinstance(row["idp_certificates"], list) and isinstance(row["idp_certificates"][0], str)
        assert base64.b64encode(base64.b64decode(row["idp_certificates"][0])).decode() == row["idp_certificates"][0]
        assert isinstance(row["allowed_domains"], list) and isinstance(row["group_roles"], dict)
        assert saml_store.view(row, False)["certificates"][0]["expired"] is False
