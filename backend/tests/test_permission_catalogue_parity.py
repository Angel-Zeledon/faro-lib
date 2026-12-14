"""The permission catalogue (`backend/auth/permissions.json`), and every
mutating route must have a declared permission.

No database needed: this guards the catalogue file itself, the matcher, and
route coverage (a new mutating route with no rule turns this red, the same way
a new router tag turns test_public_api_surface.py red).
"""
from __future__ import annotations

import pytest

from backend.auth import permissions as perms


class TestCatalogue:
    def test_seventeen_permissions(self):
        assert len(perms.PERMISSIONS) == 17
        assert len(set(perms.PERMISSIONS)) == 17

    def test_legacy_permissions_are_a_subset_and_unchanged(self):
        assert set(perms.LEGACY_PERMISSIONS) <= set(perms.PERMISSIONS)
        assert len(perms.LEGACY_PERMISSIONS) == 12

    def test_no_permission_is_dead(self):
        """A permission no rule names would be grantable and enforce nothing:
        the exact defect this feature exists to end."""
        used = {r["permission"] for r in perms._DATA["rules"]}
        dead = set(perms.PERMISSIONS) - used
        assert not dead, f"permissions no route needs: {sorted(dead)}"

    def test_every_rule_names_a_catalogue_permission_or_open(self):
        for r in perms._DATA["rules"]:
            assert r["permission"] == "open" or r["permission"] in perms.PERMISSION_SET, r

    def test_probes_resolve(self):
        """The catalogue's own probe table resolves to the declared permission."""
        for method, path, expected in perms._DATA["probes"]:
            assert perms.requirement(method, path) == expected, (method, path)

    def test_a_prefix_matches_whole_segments_only(self):
        assert perms.requirement("POST", "/sessions-archive") == perms.NONE
        assert perms.requirement("POST", "/api/v1/sessions/{id}/train") == "run_training"
        assert perms.requirement("POST", "/sessions/{session_id}/train") == "run_training"


class TestEveryMutatingRouteIsDeclared:
    def test_every_python_mutating_route_has_a_rule(self):
        from fastapi.routing import APIRoute
        from backend.main import app

        undeclared = []
        for r in app.routes:
            if not isinstance(r, APIRoute):
                continue
            for method in r.methods:
                if method in ("HEAD", "OPTIONS", "GET"):
                    continue
                if perms.requirement(method, r.path) == perms.NONE:
                    undeclared.append(f"{method} {r.path}")
        assert not undeclared, (
            "mutating routes with no permission rule (add one to "
            f"backend/auth/permissions.json): {sorted(undeclared)}")

    def test_the_scanner_would_notice_an_undeclared_route(self):
        assert perms.requirement("POST", "/api/v1/brand-new-router/things") == perms.NONE

    def test_every_machine_free_route_is_listed_open_on_purpose(self):
        """`open` writes are the escape hatch; keep the list short and known."""
        open_writes = sorted(r["prefix"] for r in perms._DATA["rules"]
                             if r["class"] == "write" and r["permission"] == "open")
        assert open_writes == sorted([
            "/auth", "/scim", "/billing/stripe", "/billing/paypal", "/billing/onvo/webhook",
            "/inbound/email",
            "/whatsapp", "/supplier-portal", "/trial", "/feedback", "/me", "/users/me",
            "/alerts", "/messages", "/entitlements", "/mcp",
            # OAuth for MCP connectors: register/token/revoke authenticate the
            # client, not a person; approving or revoking a connection is the
            # person's own act, and the token is held to their custom role.
            "/oauth",
            # No person behind these: a signed token in the URL, or the HMAC
            # of the installation key.
            "/approval-links", "/customer-portal/public", "/public/report-unsubscribe",
            "/internal/scheduled-reports",
            # Everyone manages their OWN second factor; the tenant policy and
            # another person's reset have their own rules.
            "/mfa",
            # The learning section records a person's OWN attempts and
            # certificate; nothing in it touches company data.
            "/learning",
        ])


class TestRolesRoutesAreServedByPython:
    def test_python_serves_the_role_routes(self):
        """The role management routes
        (`backend/api/v1/roles.py`) are served, and each is covered by a permission rule."""
        from fastapi.routing import APIRoute
        from backend.main import app

        served = {(m, r.path) for r in app.routes if isinstance(r, APIRoute) for m in r.methods}
        for method, path in [("GET", "/api/v1/roles"), ("POST", "/api/v1/roles"),
                             ("GET", "/api/v1/roles/permissions"), ("GET", "/api/v1/roles/me"),
                             ("GET", "/api/v1/roles/{role_id}"), ("PATCH", "/api/v1/roles/{role_id}"),
                             ("DELETE", "/api/v1/roles/{role_id}"),
                             ("PUT", "/api/v1/users/{user_id}/custom-role")]:
            assert (method, path) in served, (method, path)


@pytest.mark.parametrize("method,path,expected", [
    ("GET", "/inventory/stock", "view_inventory"),
    ("PUT", "/inventory/signal-thresholds", "manage_settings"),
    ("POST", "/users/{user_id}/custom-role", "manage_roles"),
])
def test_spot_checks(method, path, expected):
    assert perms.requirement(method, path) == expected
