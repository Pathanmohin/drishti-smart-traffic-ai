"""Health check endpoints for monitoring application and database status."""

from datetime import datetime, timezone

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from app.core.config import get_settings
from app.database.session import check_database_connection

router = APIRouter()


class HealthResponse(BaseModel):
    """Structured response payload for health verification."""

    status: str
    service: str
    version: str
    environment: str
    city: str
    database: str
    timestamp_utc: str


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check API and PostgreSQL health",
)
async def health_check() -> JSONResponse:
    """Return service readiness including live PostgreSQL connectivity."""
    settings = get_settings()
    db_ok = await check_database_connection()

    payload = HealthResponse(
        status="ok" if db_ok else "degraded",
        service=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        city=f"{settings.CITY_DEFAULT}, {settings.STATE_DEFAULT}",
        database="connected" if db_ok else "disconnected",
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
    )

    http_status = (
        status.HTTP_200_OK
        if db_ok
        else status.HTTP_503_SERVICE_UNAVAILABLE
    )
    return JSONResponse(status_code=http_status, content=payload.model_dump())
