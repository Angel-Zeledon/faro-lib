from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from backend.auth.guards import CurrentUser, get_current_user
from backend.preferences import service as pref_svc
from backend.preferences.service import SOUND_BRAND, SOUND_VARIANTS, SOUND_VOLUMES
from backend.schemas.common import ok

router = APIRouter(prefix="/me/preferences", tags=["preferences"])

_VALID_LANG  = {"es", "en", "pt"}
_VALID_THEME = {"dark", "light"}


class PreferencesUpdate(BaseModel):
    language: Optional[str] = None
    theme:    Optional[str] = None
    dm_sms_enabled: Optional[bool] = None
    sound_enabled: Optional[bool] = None
    # A style (D/E/F), or null / "brand" to go back to following the brand sound.
    sound_variant: Optional[str] = None
    sound_volume: Optional[str] = None


@router.get("")
def get_preferences(user: CurrentUser = Depends(get_current_user)):
    return ok(pref_svc.get_preferences(user.tenant_id, user.user_id))


@router.patch("")
def update_preferences(body: PreferencesUpdate, user: CurrentUser = Depends(get_current_user)):
    if body.language is not None and body.language not in _VALID_LANG:
        raise HTTPException(400, f"Invalid language. Options: {sorted(_VALID_LANG)}")
    if body.theme is not None and body.theme not in _VALID_THEME:
        raise HTTPException(400, f"Invalid theme. Options: {sorted(_VALID_THEME)}")
    sound_variant = body.sound_variant
    if "sound_variant" in body.model_fields_set and sound_variant is None:
        sound_variant = SOUND_BRAND  # an explicit null: follow the brand again
    if sound_variant is not None and sound_variant not in (*SOUND_VARIANTS, SOUND_BRAND):
        raise HTTPException(400, f"Invalid sound_variant. Options: {[*SOUND_VARIANTS, SOUND_BRAND, None]}")
    if body.sound_volume is not None and body.sound_volume not in SOUND_VOLUMES:
        raise HTTPException(400, f"Invalid sound_volume. Options: {list(SOUND_VOLUMES)}")
    return ok(pref_svc.update_preferences(
        user.tenant_id, user.user_id, body.language, body.theme, body.dm_sms_enabled,
        body.sound_enabled, sound_variant, body.sound_volume,
    ))
