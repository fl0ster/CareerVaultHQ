"""``GET /api/version``: this build's version and whether a newer release exists. Self-hosted
only: the managed service is updated by its operator, so there it is a 404."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from app.config import Settings, get_settings
from app.services.updates import UpdateInfo, get_update_info

router = APIRouter()


@router.get("", response_model=UpdateInfo)
def version(settings: Annotated[Settings, Depends(get_settings)]) -> UpdateInfo:
    if settings.multitenant:
        raise HTTPException(status_code=404)
    return get_update_info(settings)
