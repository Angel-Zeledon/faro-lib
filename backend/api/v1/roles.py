"""Custom roles: definition, assignment and the caller's own view.

The table and the enforcement live in `backend/auth/permissions.py`; this module
is the management surface (ported from the Rust API, which served it until now).

* `GET /roles`, `GET /roles/permissions`, `GET /roles/me`, `GET /roles/{id}`
* `POST /roles`, `PATCH /roles/{id}`, `DELETE /roles/{id}`
* `POST /roles/templates/{key}/install` (a profile's ready-made role)
* `PUT /users/{user_id}/custom-role`

Rules that make editing roles safe:
* a custom role NARROWS the built-in role, it never widens it;
* only a built-in admin may call these routes, and a user whose own custom role
  lacks `manage_roles` is refused by the guard before the handler;
* nobody grants what they do not hold: a role's permissions, the role being
  assigned, the role being replaced and the role being removed must all be
  inside the caller's own set (an unrestricted admin holds the whole catalogue);
* nobody edits, deletes or assigns the role they hold, or assigns one to
  themselves;
* the last active admin without a custom role cannot be given one;
* a role in use cannot be deleted (unassigning would silently WIDEN people);
* every change is serialised under the tenant advisory lock, so two admins
  cannot race each other past the last-admin or escalation checks.
"""
from __future__ import annotations

import logging
import unicodedata
from datetime import datetime, timezone
from typing import Any, Optional

import psycopg2.errors
from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field, field_validator
from pydantic_core import PydanticCustomError

from backend import audit
from backend.activity.events import record_event
from backend.auth import permissions as perms
from backend.auth.guards import CurrentUser, get_current_user, require_admin
from backend.db.connection import query, query_one, transaction, execute
from backend.entitlements.guards import require_active_analyst
from backend.entitlements.service import take_tenant_lock
from backend.errors import AppError
from backend.profiles import role_templates
from backend.schemas.common import ok

log = logging.getLogger(__name__)

router = APIRouter(tags=["roles"])

# A sanity bound against abuse, not a plan ceiling.
MAX_ROLES_PER_TENANT = 50
MAX_NAME = 60
MAX_DESCRIPTION = 300
REASON = "changed_by_an_account_admin"


# -- Guards -------------------------------------------------------------------

def admin_read(user: CurrentUser = Depends(require_admin)) -> CurrentUser:
    return user


def admin_write(user: CurrentUser = Depends(require_admin)) -> CurrentUser:
    """A signed-in built-in admin. Writes also honour the expired-trial
    read-only rule, like every other mutating route."""
    return require_active_analyst(user)


# -- Shared helpers -----------------------------------------------------------

_ROLE_SQL = """SELECT r.id, r.name, r.description, r.permissions, r.created_by,
                      r.created_at, r.updated_at,
                      (SELECT COUNT(*) FROM users u
                        WHERE u.custom_role_id = r.id AND u.tenant_id = r.tenant_id) AS user_count
                 FROM custom_roles r"""


def _sorted_known(values) -> list[str]:
    return sorted({p for p in (values or []) if p in perms.PERMISSION_SET})


def _iso(value: Any) -> Optional[str]:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _role_json(r: dict) -> dict:
    return {
        "id": r["id"],
        "name": r["name"],
        "description": r["description"],
        # Names outside the catalogue are stored but never granted; showing
        # them would suggest otherwise.
        "permissions": _sorted_known(r["permissions"]),
        "created_by": r["created_by"],
        "created_at": _iso(r["created_at"]),
        "updated_at": _iso(r["updated_at"]),
        "user_count": int(r["user_count"]),
    }


def _snapshot(r: dict) -> dict:
    return {"name": r["name"], "description": r["description"],
            "permissions": _sorted_known(r["permissions"])}


def _load_role(tenant_id: str, role_id: str, *, conn=None, lock: bool = False) -> Optional[dict]:
    return query_one(
        f"{_ROLE_SQL} WHERE r.tenant_id = %s AND r.id = %s" + (" FOR UPDATE OF r" if lock else ""),
        (tenant_id, role_id), conn=conn)


def _not_found() -> AppError:
    return AppError("custom_role_not_found", "Role not found", status_code=404)


def _name_taken() -> AppError:
    return AppError("custom_role_name_taken", "A role with that name already exists",
                    status_code=409)


def _caller_effective(user: CurrentUser) -> perms.Effective:
    """The caller's own permissions, read now. Fail closed: unreadable = refused."""
    try:
        return perms.effective_for(user.tenant_id, user.user_id)
    except Exception:
        log.exception("[roles] could not read the caller's role")
        raise AppError(
            "permission_check_failed",
            "Permissions could not be verified, so the request was refused.",
            status_code=403)


def _grantable(eff: perms.Effective) -> set[str]:
    """The set this user could grant to somebody else: everything when
    unrestricted, otherwise their own set."""
    return set(eff.permissions) if eff.restricted else set(perms.PERMISSION_SET)


def _require_within(grantable: set[str], wanted: set[str]) -> None:
    excess = wanted - grantable
    if excess:
        raise perms.escalation(excess)


def _event(user: CurrentUser, action: str, resource: str, details: dict) -> None:
    record_event(user.tenant_id, user.user_id, action, resource=resource,
                 details=details, reason=REASON)


# -- Body models ---------------------------------------------------------------

def _checked_name(value: str) -> str:
    t = value.strip()
    if (not t or len(t) > MAX_NAME
            or any(unicodedata.category(c) == "Cc" for c in t)):
        raise PydanticCustomError(
            "value_error", f"Value error, the name must be 1 to {MAX_NAME} visible characters",
            {"error": "invalid role name"})
    return t


class RoleCreate(BaseModel):
    name: str = Field(max_length=MAX_NAME * 4)
    description: str = Field("", max_length=MAX_DESCRIPTION)
    permissions: list[str]

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _checked_name(v)


class RoleUpdate(BaseModel):
    # Absent is told apart from given through `model_fields_set`; the defaults
    # are never validated, so an explicit null is still refused.
    name: str = Field(None, max_length=MAX_NAME * 4)
    description: str = Field(None, max_length=MAX_DESCRIPTION)
    permissions: list[str] = None

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        return _checked_name(v)


class AssignBody(BaseModel):
    custom_role_id: Optional[str]

    @field_validator("custom_role_id")
    @classmethod
    def _blank(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not v.strip():
            raise PydanticCustomError("string_type", "Input should be a valid string")
        return v.strip()


def _checked_permissions(values: list[str]) -> set[str]:
    """Unknown names are refused, never silently dropped: a typo must not become
    a role that quietly grants less (or, for a rewrite, more) than intended."""
    for p in values:
        if p not in perms.PERMISSION_SET:
            raise AppError("custom_role_unknown_permission", f"Unknown permission '{p}'",
                           status_code=422, params={"permission": p})
    return set(values)


# -- Reads --------------------------------------------------------------------

@router.get("/roles/permissions")
def catalogue(user: CurrentUser = Depends(admin_read)):
    return ok({"permissions": [{"name": n, "description": d}
                               for n, d in perms.PERMISSION_DESCRIPTIONS]})


@router.get("/roles")
def list_roles(user: CurrentUser = Depends(admin_read)):
    rows = query(f"{_ROLE_SQL} WHERE r.tenant_id = %s ORDER BY lower(r.name), r.id",
                 (user.tenant_id,))
    return ok({"roles": [_role_json(r) for r in rows]})


@router.get("/roles/me")
def my_role(user: CurrentUser = Depends(get_current_user)):
    """What the signed-in person may do, for the frontend to hide what would
    only answer 403. Any signed-in person (never a key: the tag is internal)."""
    eff = _caller_effective(user)
    custom_role = None
    if eff.role_id is not None:
        row = query_one("SELECT name FROM custom_roles WHERE id = %s AND tenant_id = %s",
                        (eff.role_id, user.tenant_id))
        custom_role = {"id": eff.role_id, "name": row["name"] if row else None}
    return ok({
        "role": user.role,
        "restricted": eff.restricted,
        "custom_role": custom_role,
        "permissions": sorted(_grantable(eff)),
    })


@router.get("/roles/{role_id}")
def get_role(role_id: str, user: CurrentUser = Depends(admin_read)):
    row = _load_role(user.tenant_id, role_id)
    if row is None:
        raise _not_found()
    return ok(_role_json(row))


# -- Writes -------------------------------------------------------------------

@router.post("/roles")
def create_role(body: RoleCreate, request: Request, user: CurrentUser = Depends(admin_write)):
    name = body.name
    description = body.description.strip()
    wanted = _checked_permissions(body.permissions)
    _require_within(_grantable(_caller_effective(user)), wanted)

    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        existing = query_one("SELECT COUNT(*) AS n FROM custom_roles WHERE tenant_id = %s",
                             (user.tenant_id,), conn=conn)["n"]
        if existing >= MAX_ROLES_PER_TENANT:
            raise AppError("custom_role_limit",
                           "This account already has the maximum number of custom roles",
                           status_code=409, params={"max": MAX_ROLES_PER_TENANT})
        try:
            inserted = query_one(
                """INSERT INTO custom_roles (id, tenant_id, name, description, permissions, created_by)
                   VALUES (gen_random_uuid()::text, %s, %s, %s, %s, %s) RETURNING id""",
                (user.tenant_id, name, description, sorted(wanted), user.user_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise _name_taken()
        role_id = inserted["id"]
        row = _load_role(user.tenant_id, role_id, conn=conn)

    _event(user, "account.custom_role_created", role_id, {"role_name": name})
    audit.note(request, target_id=role_id, label=name, after=_snapshot(row))
    return ok(_role_json(row))


class TemplateInstall(BaseModel):
    warehouse: Optional[str] = Field(None, max_length=200)


@router.post("/roles/templates/{key}/install")
def install_template(key: str, request: Request, body: TemplateInstall = None,
                     user: CurrentUser = Depends(admin_write)):
    """Create the custom role of a template; installing it again returns the
    role that is already there. A location-scoped template needs a warehouse."""
    tpl = role_templates.ROLE_TEMPLATES.get(key)
    if tpl is None:
        raise AppError("role_template_not_found", "Role template not found", status_code=404)
    warehouse = ((body.warehouse if body else None) or "").strip()
    name, scope, approval = tpl["name"], None, None
    if tpl["approval_template"]:
        approval = dict(role_templates.APPROVAL_TEMPLATES[tpl["approval_template"]])
    if tpl["requires_warehouse"]:
        if not warehouse:
            raise AppError("role_template_requires_warehouse",
                           "This template is for one location: choose a warehouse",
                           status_code=422)
        wh = query_one("SELECT id, name FROM warehouses WHERE tenant_id = %s AND lower(name) = lower(%s)",
                       (user.tenant_id, warehouse))
        if wh is None:
            raise AppError("warehouse_not_found", "Warehouse not found", status_code=404)
        name = f"{name} - {wh['name']}"[:MAX_NAME]
        scope = [wh["id"]]
        if approval is not None:
            approval["warehouse"] = wh["name"]
    wanted = _checked_permissions(tpl["permissions"])
    _require_within(_grantable(_caller_effective(user)), wanted)

    created = False
    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        row = query_one("SELECT id FROM custom_roles WHERE tenant_id = %s AND lower(name) = lower(%s)",
                        (user.tenant_id, name), conn=conn)
        if row is None:
            count = query_one("SELECT COUNT(*) AS n FROM custom_roles WHERE tenant_id = %s",
                              (user.tenant_id,), conn=conn)["n"]
            if count >= MAX_ROLES_PER_TENANT:
                raise AppError("custom_role_limit",
                               "This account already has the maximum number of custom roles",
                               status_code=409, params={"max": MAX_ROLES_PER_TENANT})
            row = query_one(
                """INSERT INTO custom_roles (id, tenant_id, name, description, permissions, created_by)
                   VALUES (gen_random_uuid()::text, %s, %s, %s, %s, %s) RETURNING id""",
                (user.tenant_id, name, tpl["description"], sorted(wanted), user.user_id), conn=conn)
            created = True
        role = _load_role(user.tenant_id, row["id"], conn=conn)

    if created:
        _event(user, "account.custom_role_created", role["id"], {"role_name": name})
        audit.note(request, target_id=role["id"], label=name, after=_snapshot(role))
    return ok({"created": created, "template": key, "role": _role_json(role),
               "warehouse_scope": scope, "approval_template": approval})


@router.patch("/roles/{role_id}")
def update_role(role_id: str, body: RoleUpdate, request: Request,
                user: CurrentUser = Depends(admin_write)):
    given = body.model_fields_set
    if not given & {"name", "description", "permissions"}:
        raise AppError("custom_role_nothing_to_change", "Nothing to change", status_code=422)
    wanted = _checked_permissions(body.permissions) if "permissions" in given else None

    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        before = _load_role(user.tenant_id, role_id, conn=conn, lock=True)
        if before is None:
            raise _not_found()
        eff = _caller_effective(user)
        if eff.role_id == role_id:
            raise AppError("custom_role_self_edit", "You cannot change the role you hold yourself",
                           status_code=403)
        grantable = _grantable(eff)
        # The role as it stands is above the caller when it holds more than they do.
        _require_within(grantable, set(_sorted_known(before["permissions"])))
        if wanted is not None:
            _require_within(grantable, wanted)

        name = body.name if "name" in given else before["name"]
        description = body.description.strip() if "description" in given else before["description"]
        new_perms = sorted(wanted) if wanted is not None else _sorted_known(before["permissions"])
        try:
            execute(
                """UPDATE custom_roles SET name = %s, description = %s, permissions = %s,
                          updated_at = NOW()
                    WHERE tenant_id = %s AND id = %s""",
                (name, description, new_perms, user.tenant_id, role_id), conn=conn)
        except psycopg2.errors.UniqueViolation:
            raise _name_taken()
        after = _load_role(user.tenant_id, role_id, conn=conn)

    _event(user, "account.custom_role_updated", role_id, {"role_name": name})
    audit.note(request, label=name, before=_snapshot(before), after=_snapshot(after))
    return ok(_role_json(after))


@router.delete("/roles/{role_id}")
def delete_role(role_id: str, request: Request, user: CurrentUser = Depends(admin_write)):
    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        before = _load_role(user.tenant_id, role_id, conn=conn, lock=True)
        if before is None:
            raise _not_found()
        eff = _caller_effective(user)
        if eff.role_id == role_id:
            raise AppError("custom_role_self_edit", "You cannot delete the role you hold yourself",
                           status_code=403)
        _require_within(_grantable(eff), set(_sorted_known(before["permissions"])))
        if int(before["user_count"]) > 0:
            # Unassigning would widen every holder to their built-in role at once.
            raise AppError("custom_role_in_use", "The role is assigned to users; reassign them first",
                           status_code=409, params={"users": int(before["user_count"])})
        execute("DELETE FROM custom_roles WHERE tenant_id = %s AND id = %s",
                (user.tenant_id, role_id), conn=conn)

    _event(user, "account.custom_role_deleted", role_id, {"role_name": before["name"]})
    audit.note(request, label=before["name"], before=_snapshot(before))
    return ok({"deleted": role_id})


def _assignment_json(user_id: str, role: Optional[dict]) -> dict:
    return {"user_id": user_id,
            "custom_role": {"id": role["id"], "name": role["name"]} if role else None}


@router.put("/users/{user_id}/custom-role")
def assign_role(user_id: str, body: AssignBody, request: Request,
                user: CurrentUser = Depends(admin_write)):
    new_role = body.custom_role_id
    if user_id == user.user_id:
        raise AppError("custom_role_self_assign", "You cannot change your own role", status_code=403)

    with transaction() as conn:
        take_tenant_lock(user.tenant_id, conn)
        target = query_one(
            "SELECT email, role, status, custom_role_id FROM users "
            "WHERE id = %s AND tenant_id = %s FOR UPDATE",
            (user_id, user.tenant_id), conn=conn)
        if target is None:
            raise AppError("user_not_found", "User not found", status_code=404)
        email, base_role, status = target["email"], target["role"], target["status"]
        current_role_id = target["custom_role_id"]

        new_row = None
        if new_role is not None:
            new_row = _load_role(user.tenant_id, new_role, conn=conn)
            if new_row is None:
                raise _not_found()
        old_row = _load_role(user.tenant_id, current_role_id, conn=conn) if current_role_id else None

        if current_role_id == new_role:
            return ok(_assignment_json(user_id, new_row))

        grantable = _grantable(_caller_effective(user))
        # What the target can do now (everything when unrestricted; a dangling
        # role id reads as nothing) and what they will be able to do after.
        if current_role_id is None:
            current_set = set(perms.PERMISSION_SET)
        else:
            current_set = set(_sorted_known(old_row["permissions"])) if old_row else set()
        new_set = (set(perms.PERMISSION_SET) if new_row is None
                   else set(_sorted_known(new_row["permissions"])))
        _require_within(grantable, current_set)
        _require_within(grantable, new_set)

        if (new_row is not None and base_role == "admin" and current_role_id is None
                and status == "active"):
            # The company keeps somebody who is not limited by a role.
            others = query_one(
                """SELECT COUNT(*) AS n FROM users
                    WHERE tenant_id = %s AND role = 'admin' AND status = 'active'
                      AND custom_role_id IS NULL AND id <> %s""",
                (user.tenant_id, user_id), conn=conn)["n"]
            if others == 0:
                raise AppError("custom_role_last_admin",
                               "At least one active administrator must stay without a custom role.",
                               status_code=409)

        execute("UPDATE users SET custom_role_id = %s, updated_at = NOW() WHERE id = %s AND tenant_id = %s",
                (new_role, user_id, user.tenant_id), conn=conn)

    def shown(row: Optional[dict], role_id: Optional[str]) -> dict:
        if row is not None:
            return {"custom_role": {"id": row["id"], "name": row["name"]}}
        if role_id is not None:
            return {"custom_role": {"id": role_id, "name": None}}
        return {"custom_role": None}

    role_name = new_row["name"] if new_row else ""
    _event(user, "account.custom_role_assigned", user_id,
           {"email": email, "role_name": role_name or "-"})
    audit.note(request, label=email, before=shown(old_row, current_role_id),
               after=shown(new_row, new_role))
    return ok(_assignment_json(user_id, new_row))
