"""Optional modules: which ones this company has on, and switching them."""
from typing import Callable

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from backend.auth.guards import CurrentUser, get_current_user, require_admin
from backend.modules import service
from backend.schemas.common import ok

router = APIRouter(prefix="/modules", tags=["modules"])


class ModuleSwitch(BaseModel):
    enabled: bool


@router.get("")
def list_modules(user: CurrentUser = Depends(get_current_user)):
    return ok(service.list_for(user.tenant_id))


@router.put("/{key}")
def switch_module(key: str, body: ModuleSwitch, user: CurrentUser = Depends(require_admin)):
    return ok(service.set_enabled(user.tenant_id, user.user_id, key, body.enabled))


def module_user(key: str, guard: Callable = get_current_user) -> Callable:
    """A dependency for a module's routes: `guard` (a role check) and the module on.

        user: CurrentUser = Depends(module_user("pricing", require_analyst_or_above))
    """
    def dep(user: CurrentUser = Depends(guard)) -> CurrentUser:
        service.require_enabled(user.tenant_id, key)
        return user
    return dep
