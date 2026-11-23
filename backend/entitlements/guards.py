"""The one entitlement guard left: a suspended tenant (an expired trial, or one
suspended by hand through `trial_ends_at`) cannot write. Enforced on every
analyst route by `require_active_analyst`, and on every admin-only write by
`require_role` through `refuse_suspended_admin_write`.

`require_feature` used to live here and gated about forty routes by plan. With
one plan it has nothing to decide, so it is gone rather than left as a
dependency that always says yes.
"""

from fastapi import Depends, HTTPException, status

from backend.auth.guards import CurrentUser, require_role
from backend.config import settings
from backend.entitlements.service import is_read_only
from backend.tenants.service import get_tenant


# Admin-only writes a suspended company keeps. Everything else admin-only is
# refused. By (method, path under /api/v1); `/billing/` and `/auth/` are whole
# prefixes: paying, and the sign-in configuration (SSO, SCIM tokens).
_SUSPENDED_PREFIXES = (
    "/billing/", "/auth/",
    # The deployment's own configuration (require_instance_operator): the
    # operator is not a tenant, whatever the tenant it signs in from.
    "/service-config/services/",
)
SUSPENDED_ADMIN_MAY: frozenset[tuple[str, str]] = frozenset({
    # Leaving: erase the whole company.
    ("DELETE", "/tenant"),
    # Account security: take access away from people, or narrow it.
    ("DELETE", "/users/{user_id}"),
    ("PATCH", "/users/{user_id}"),
    ("PATCH", "/users/{user_id}/status"),
    ("PATCH", "/users/{user_id}/permissions"),
    ("PUT", "/users/{user_id}/warehouse-scope"),
    # Account security: revoke or rotate a credential stored or handed out.
    ("DELETE", "/sandbox/{sandbox_id}"),
    ("DELETE", "/file-drop/sources/{source_id}"),
    ("DELETE", "/service-config/tenant/services/{service_key}"),
    ("POST", "/ai-provider/reset"),
    ("POST", "/inbound-email/regenerate"),
})

_WRITES = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def _refuse_if_suspended(tenant_id: str) -> None:
    if settings.testing_mode:
        return
    tenant = get_tenant(tenant_id) or {}
    if is_read_only(tenant):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "code": "TRIAL_EXPIRED",
                "trial_ends_at": (
                    tenant["trial_ends_at"].isoformat()
                    if tenant.get("trial_ends_at") else None
                ),
            },
        )


def refuse_suspended_admin_write(request, tenant_id: str) -> None:
    """Called by an admin-only `require_role` guard after the role passed."""
    if request.method not in _WRITES:
        return
    path = getattr(request.scope.get("route"), "path", "").removeprefix("/api/v1")
    if path.startswith(_SUSPENDED_PREFIXES) or (request.method, path) in SUSPENDED_ADMIN_MAY:
        return
    _refuse_if_suspended(tenant_id)


def require_active_analyst(
    user: CurrentUser = Depends(require_role("admin", "analyst")),
) -> CurrentUser:
    """Role check (admin/analyst) plus trial read-only enforcement.

    Delegates the role check to ``require_role`` and additionally blocks
    mutations for tenants whose trial has expired, unless testing_mode
    bypasses entitlement checks entirely.
    """
    _refuse_if_suspended(user.tenant_id)
    return user
