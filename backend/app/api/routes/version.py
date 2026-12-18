"""``GET /api/version``: this build's version and whether a newer release exists
(``UPDATE_CHECK=false`` turns the check off)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.config import Settings, get_settings
from app.services.updates import UpdateInfo, get_update_info

router = APIRouter()


@router.get("", response_model=UpdateInfo)
def version(settings: Annotated[Settings, Depends(get_settings)]) -> UpdateInfo:
    return get_update_info(settings)
