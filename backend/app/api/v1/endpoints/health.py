"""Application liveness and database readiness endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.schemas.common import ErrorResponse
from app.schemas.health import DatabaseHealthResponse, HealthResponse
from app.services import health as health_service

router = APIRouter()


@router.get("", response_model=HealthResponse, summary="Check application health")
def get_health() -> HealthResponse:
    """Report application liveness independently of database availability."""
    return HealthResponse(status="ok")


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    summary="Check PostgreSQL connectivity",
    responses={
        status.HTTP_503_SERVICE_UNAVAILABLE: {
            "model": ErrorResponse,
            "description": "The database is unavailable or failed its health check.",
        },
    },
)
def get_database_health() -> DatabaseHealthResponse:
    """Run SELECT 1 against PostgreSQL without changing the database."""
    if not health_service.is_database_healthy():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database is unavailable.",
        )
    return DatabaseHealthResponse(status="ok", database="connected")
