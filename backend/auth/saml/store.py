"""A tenant's SAML configuration: reading it for the admin screen, saving, removing.

The validation (certificates, metadata, entity id, URL, group rules) is
`config.py`; the sign-in that reads the row is `service.py`. Rows the retired
Rust service wrote (`backend-rs/src/routes/saml.rs`) have exactly the shape
written here.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Optional

import psycopg2.errors

from backend.auth.saml import service
from backend.auth.saml.config import (
    CertError, CertInfo, Idp, MetadataError, clean_attribute_name, clean_group_rules,
    describe, incomplete, metadata_error, parse_idp_metadata, validate_certificates,
    validate_entity_id, validate_sso_url,
)
from backend.auth.sso import service as sso
from backend.db.connection import execute, query_one, transaction
from backend.entitlements.service import take_tenant_lock
from backend.errors import AppError


def _iso(dt) -> Optional[str]:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def admin_has_signed_in(tenant_id: str, conn=None) -> bool:
    """An administrator of the tenant has signed in through THIS provider
    (`user_identities.provider = 'saml:<tenant>'`)."""
    row = query_one(
        """SELECT 1 AS ok FROM user_identities ui JOIN users u ON u.id = ui.user_id
            WHERE ui.provider = %s AND u.tenant_id = %s AND u.role = 'admin'
              AND u.status = 'active' LIMIT 1""",
        (service.provider_name(tenant_id), tenant_id), conn=conn,
    )
    return bool(row)


def view(row: dict, admin_signed_in: bool) -> dict:
    """The configuration as an admin sees it."""
    now = datetime.now(timezone.utc)
    certificates = []
    for stored in (row["idp_certificates"] or []):
        try:
            info = describe(stored)
            certificates.append({
                "fingerprint_sha256": info.fingerprint_sha256,
                "not_after": _iso(info.not_after),
                "expired": info.not_after <= now,
            })
        except CertError:
            # Sign-in refuses a certificate it cannot read; the screen says so.
            certificates.append({"fingerprint_sha256": None, "not_after": None, "expired": None})
    return {
        "idp_entity_id": row["idp_entity_id"],
        "sso_url": row["sso_url"],
        "certificates": certificates,
        "allowed_domains": list(row["allowed_domains"] or []),
        "default_role": row["default_role"],
        "enforce_sso": bool(row["enforce_sso"]),
        "email_attribute": row["email_attribute"],
        "groups_attribute": row["groups_attribute"],
        "group_roles": dict(row["group_roles"] or {}),
        "enabled": bool(row["enabled"]),
        "admin_signed_in": admin_signed_in,
        "updated_at": _iso(row["updated_at"]),
    }


def resolve_idp(*, metadata_xml: Optional[str], idp_entity_id: Optional[str],
                sso_url: Optional[str], certificates: Optional[list[str]]) -> Optional[Idp]:
    """The IdP the request names, or None to keep the stored one."""
    def blank(s: Optional[str]) -> bool:
        return s is None or not s.strip()

    has_metadata = not blank(metadata_xml)
    has_explicit = not blank(idp_entity_id) or not blank(sso_url) or bool(certificates)
    if has_metadata and has_explicit:
        raise AppError(
            "saml_idp_source_ambiguous",
            "Give the identity provider as metadata OR as separate fields, not both.",
            status_code=422,
        )
    if has_metadata:
        try:
            md = parse_idp_metadata(metadata_xml or "", datetime.now(timezone.utc))
        except MetadataError as exc:
            raise metadata_error(exc) from None
        return Idp(validate_entity_id(md.entity_id), validate_sso_url(md.sso_url),
                   validate_certificates(md.certificates))
    if has_explicit:
        if idp_entity_id is None or sso_url is None or certificates is None:
            raise incomplete()
        return Idp(validate_entity_id(idp_entity_id), validate_sso_url(sso_url),
                   validate_certificates(certificates))
    return None


def _domain_taken(domain: str) -> AppError:
    return AppError("sso_domain_taken", "That domain is already used by another account.",
                    status_code=409, params={"domain": domain})


def save_config(
    tenant_id: str, admin_user_id: str, *, metadata_xml: Optional[str],
    idp_entity_id: Optional[str], sso_url: Optional[str], certificates: Optional[list[str]],
    allowed_domains: list[str], default_role: str, enforce_sso: bool,
    email_attribute: Optional[str], groups_attribute: Optional[str], group_roles: dict,
    enabled: bool,
) -> dict:
    """Validate and store. Every refusal is an `AppError` code. Returns what the
    activity event records."""
    if not sso.instance_enabled():
        raise AppError(
            "sso_instance_disabled",
            "Enterprise sign-in is not enabled on this installation.", status_code=409,
        )
    if default_role not in sso.ASSIGNABLE_ROLES:
        raise AppError(
            "sso_default_role_invalid",
            "The default role for new people is analyst or viewer.",
            status_code=422, params={"role": default_role[:30]},
        )
    domains = sso.normalize_domains(allowed_domains)
    groups_attr, rules = clean_group_rules(groups_attribute, group_roles)
    email_attr = clean_attribute_name(email_attribute, "saml_email_attribute_invalid")
    idp = resolve_idp(metadata_xml=metadata_xml, idp_entity_id=idp_entity_id,
                      sso_url=sso_url, certificates=certificates)

    # The configuring admin must own one of the domains they claim, with an
    # address we verified (same rule, same limits, as the OIDC provider).
    admin = query_one(
        "SELECT email, email_verified FROM users WHERE id = %s AND tenant_id = %s",
        (admin_user_id, tenant_id),
    )
    admin_domain = sso.email_domain((admin or {}).get("email"))
    if not admin or not admin.get("email_verified") or admin_domain not in domains:
        raise AppError(
            "sso_domain_not_owned",
            "Include the domain of your own verified e-mail address.",
            status_code=422, params={"domain": admin_domain or ""},
        )

    with transaction() as conn:
        take_tenant_lock(tenant_id, conn)
        # One protocol per tenant: an OIDC provider and a SAML one for the same
        # domains would be two enforcement rules with no good answer.
        if query_one("SELECT 1 AS ok FROM sso_providers WHERE tenant_id = %s", (tenant_id,), conn=conn):
            raise AppError(
                "sso_protocol_conflict",
                "This account already uses OpenID Connect sign-in. Remove it before configuring SAML.",
                status_code=409,
            )
        existing = query_one(
            "SELECT * FROM saml_providers WHERE tenant_id = %s FOR UPDATE", (tenant_id,), conn=conn,
        )
        infos: list[CertInfo]
        if idp is not None:
            entity_id, url, infos = idp.entity_id, idp.sso_url, idp.certs
        elif existing:
            infos = []
            for stored in existing["idp_certificates"] or []:
                try:
                    infos.append(describe(stored))
                except CertError:
                    # A stored certificate this build cannot read: do not carry it forward silently.
                    raise AppError(
                        "saml_certificate_invalid",
                        "A stored certificate could not be read. Provide the identity provider again.",
                        status_code=422, params={"index": 0},
                    ) from None
            entity_id, url = existing["idp_entity_id"], existing["sso_url"]
        else:
            raise incomplete()

        for d in domains:
            owner = query_one("SELECT tenant_id FROM sso_domains WHERE domain = %s", (d,), conn=conn)
            if owner and owner["tenant_id"] != tenant_id:
                raise _domain_taken(d)

        # What is trusted, compared with what was trusted before.
        entity_changed = url_changed = certs_disjoint = False
        if existing:
            old = []
            for stored in existing["idp_certificates"] or []:
                try:
                    old.append(describe(stored).fingerprint_sha256)
                except CertError:
                    pass
            entity_changed = existing["idp_entity_id"] != entity_id
            url_changed = existing["sso_url"] != url
            certs_disjoint = not any(c.fingerprint_sha256 in old for c in infos)
        idp_changed = entity_changed or url_changed or certs_disjoint

        if enforce_sso:
            # Proof the configuration works and an admin has a way in: an admin
            # signed in through the provider, and THIS request does not swap the
            # provider underneath that proof.
            if idp_changed or not admin_has_signed_in(tenant_id, conn=conn):
                raise AppError(
                    "sso_enforce_needs_admin_sign_in",
                    "Before enforcing, an administrator must sign in through the provider at "
                    "least once with this configuration.",
                    status_code=409,
                )
            if not enabled:
                raise AppError("sso_enforce_needs_enabled",
                               "Enforcement needs the provider to be enabled.", status_code=422)

        execute(
            """INSERT INTO saml_providers
                   (tenant_id, idp_entity_id, sso_url, idp_certificates, allowed_domains, default_role,
                    enforce_sso, email_attribute, groups_attribute, group_roles, enabled, updated_by)
               VALUES (%s,%s,%s,%s::jsonb,%s::jsonb,%s,%s,%s,%s,%s::jsonb,%s,%s)
               ON CONFLICT (tenant_id) DO UPDATE SET
                   idp_entity_id = EXCLUDED.idp_entity_id, sso_url = EXCLUDED.sso_url,
                   idp_certificates = EXCLUDED.idp_certificates, allowed_domains = EXCLUDED.allowed_domains,
                   default_role = EXCLUDED.default_role, enforce_sso = EXCLUDED.enforce_sso,
                   email_attribute = EXCLUDED.email_attribute, groups_attribute = EXCLUDED.groups_attribute,
                   group_roles = EXCLUDED.group_roles, enabled = EXCLUDED.enabled,
                   updated_at = NOW(), updated_by = EXCLUDED.updated_by""",
            (tenant_id, entity_id, url, json.dumps([c.der_b64 for c in infos]), json.dumps(domains),
             default_role, bool(enforce_sso), email_attr, groups_attr, json.dumps(rules),
             bool(enabled), admin_user_id),
            conn=conn,
        )
        execute("DELETE FROM sso_domains WHERE tenant_id = %s", (tenant_id,), conn=conn)
        for d in domains:
            try:
                execute("INSERT INTO sso_domains (domain, tenant_id) VALUES (%s, %s)",
                        (d, tenant_id), conn=conn)
            except psycopg2.errors.UniqueViolation:
                # Another tenant claimed it between the check and the insert.
                raise _domain_taken(d) from None
        if entity_changed:
            # A NameID means nothing outside the provider that issued it: people
            # re-link by e-mail on their next sign-in.
            execute("DELETE FROM user_identities WHERE provider = %s",
                    (service.provider_name(tenant_id),), conn=conn)
    return {"idp_entity_id": entity_id, "enabled": bool(enabled),
            "enforce_sso": bool(enforce_sso), "domains": ", ".join(domains)}


def delete_config(tenant_id: str) -> Optional[str]:
    """Remove the provider; returns the removed entity id, or None when there
    was none."""
    with transaction() as conn:
        take_tenant_lock(tenant_id, conn)
        existing = query_one(
            "SELECT idp_entity_id FROM saml_providers WHERE tenant_id = %s FOR UPDATE",
            (tenant_id,), conn=conn,
        )
        if not existing:
            return None
        execute("DELETE FROM sso_domains WHERE tenant_id = %s", (tenant_id,), conn=conn)
        execute("DELETE FROM user_identities WHERE provider = %s",
                (service.provider_name(tenant_id),), conn=conn)
        execute("DELETE FROM saml_providers WHERE tenant_id = %s", (tenant_id,), conn=conn)
    return existing["idp_entity_id"]
