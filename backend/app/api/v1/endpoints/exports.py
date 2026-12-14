"""Dependency-aware export preparation; this API never writes to a destination."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.export import ExportPlanRequest, ExportPlanResponse
from app.services.export_planning import ExportPlanError, get_export_plan, prepare_export_plan
from app.storage import StorageProvider, get_storage_provider

router = APIRouter(prefix="/exports", tags=["Export preparation"])
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]


@router.post(
    "/plans", response_model=ExportPlanResponse,
    summary="Prepare a dependency-aware asset export plan",
    description=(
        "Resolve selected logical and/or physical assets into their original files, recursively add "
        "resolved dependencies and available asset/folder .meta files, and report coverage gaps and "
        "conflicts. No archive is written and no destination project is modified. ZIP and native "
        "Unity package formats are preparation targets only. Supplying a connected Unity target "
        "records a prepared IntegrationJob and IntegrationItems; inspect it with GET /exports/plans/{plan_id}. "
        "Incomplete dependency coverage is always reported as not assessed."
    ),
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse},
               422: {"description": "The selection is invalid or exceeds bounded plan limits."},
               409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def create_export_plan(request: ExportPlanRequest, session: Database, storage: Storage):
    try:
        plan, job = prepare_export_plan(session, storage, request)
        session.commit()
        return ExportPlanResponse(plan_id=job.id if job else None, plan=plan)
    except ExportPlanError as exc:
        session.rollback()
        raise HTTPException(exc.status, str(exc)) from None
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Export preparation could not be saved.") from None
    except Exception:
        session.rollback()
        raise HTTPException(503, "Export preparation failed safely.") from None


@router.get(
    "/plans/{plan_id}", response_model=ExportPlanResponse,
    summary="Inspect a persisted Unity project preparation plan",
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def inspect_export_plan(plan_id: UUID, session: Database):
    try:
        result = get_export_plan(session, plan_id)
        if result is None:
            raise HTTPException(404, "Export preparation plan not found.")
        return result
    except HTTPException:
        raise
    except SQLAlchemyError:
        raise HTTPException(503, "Export preparation is unavailable.") from None
