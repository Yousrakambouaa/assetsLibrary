"""Dependency-aware export validation, archive generation, status and downloads."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.export import ExportPlanRequest, ExportPlanResponse
from app.services.export_planning import ExportPlanError, get_export_plan
from app.services.exporting.jobs import create_export, inspect_export, read_manifest
from app.services.exporting.validation import validate_export_plan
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
        "conflicts. This endpoint validates but does not write an archive. ZIP and native "
        "Unity package formats can be generated through POST /exports. Supplying a connected Unity target "
        "records a prepared IntegrationJob and IntegrationItems; inspect it with GET /exports/plans/{plan_id}. "
        "Incomplete dependency coverage is always reported as not assessed."
    ),
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse},
               422: {"description": "The selection is invalid or exceeds bounded plan limits."},
               409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def create_export_plan(request: ExportPlanRequest, session: Database, storage: Storage):
    try:
        plan, job = validate_export_plan(session, storage, request)
        session.commit()
        persisted_plan = job.integration_plan if job else plan
        return ExportPlanResponse(plan_id=job.id if job else None, plan=persisted_plan)
    except ExportPlanError as exc:
        session.rollback()
        raise HTTPException(exc.status, str(exc)) from None
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Export preparation could not be saved.") from None
    except Exception:
        session.rollback()
        raise HTTPException(503, "Export preparation failed safely.") from None


@router.post(
    "", summary="Validate and generate a downloadable asset export",
    description=(
        "Revalidates selected files, dependencies, GUIDs and metadata, then writes a streaming ZIP or "
        "native Unity .unitypackage. Blocking validation issues return a blocked export state with the "
        "complete manifest. Generation never modifies source assets or a destination Unity project."
    ),
    responses={404: {"model": ErrorResponse}, 409: {"description": "Plan conflicts prevent packaging."},
               422: {"description": "Selection or format is invalid."}, 503: {"model": ErrorResponse}},
)
def generate_export(request: ExportPlanRequest, session: Database, storage: Storage):
    try:
        result = create_export(session, storage, request)
        if result["status"] == "failed" and result.get("error") == "Export generation failed safely; source assets were not changed.":
            raise HTTPException(503, result["error"])
        return result
    except ExportPlanError as exc:
        raise HTTPException(exc.status, str(exc)) from None
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Export validation could not access the library.") from None


@router.get("/{export_id}", summary="Check export state and validation")
def export_status(export_id: UUID, storage: Storage):
    result = inspect_export(storage, export_id)
    if result is None:
        raise HTTPException(404, "Export job not found.")
    return result


@router.get("/{export_id}/manifest", summary="Read the export manifest and validation details")
def export_manifest(export_id: UUID, storage: Storage):
    manifest = read_manifest(storage, export_id)
    if manifest is None:
        raise HTTPException(404, "Export manifest not found.")
    return manifest


@router.get("/{export_id}/download", summary="Download a completed ZIP or Unity package")
def download_export(export_id: UUID, storage: Storage):
    result = inspect_export(storage, export_id)
    if result is None:
        raise HTTPException(404, "Export job not found.")
    if result.get("status") != "completed":
        raise HTTPException(409, "Export is not ready for download.")
    key = result.get("archive_storage_key")
    filename = result.get("filename")
    content_type = result.get("content_type")
    if not isinstance(key, str) or not isinstance(filename, str) or not isinstance(content_type, str):
        raise HTTPException(409, "Completed export artifact is unavailable.")
    try:
        return StreamingResponse(storage.stream(key), media_type=content_type,
                                 headers={"Content-Disposition": f'attachment; filename="{filename}"',
                                          "Content-Length": str(storage.get_size(key))})
    except Exception:
        raise HTTPException(503, "Export download is temporarily unavailable.") from None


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
