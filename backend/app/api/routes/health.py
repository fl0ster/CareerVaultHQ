from fastapi import APIRouter
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    from app.config import get_settings

    settings = get_settings()
    return HealthResponse(status="ok", app=settings.app_name, version=settings.app_version)
