"""Import read-only Unity source snapshots and query project/package metadata."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.api.v1.uploads import ARCHIVE_REQUEST_BODY, IMPORT_ERROR_RESPONSES, archive_upload, import_error_response
from app.config import settings
from app.database import get_db
from app.repositories import projects
from app.schemas.common import ErrorResponse
from app.schemas.project import LocalProjectImportRequest, ProjectListResponse, ProjectResponse, ProjectTypeFilter
from app.services.importer.exceptions import ArchiveImportError
from app.services.unity.importer import import_archived_project, import_local_project
from app.services.unity.local import allowed_source
from app.storage import StorageProvider, get_storage_provider

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]


def check_local_import_source(body: LocalProjectImportRequest) -> None:
    # Run before resolving storage: its factory may create directories. A bad
    # destination configuration must not create anything in the source project.
    try:
        root = allowed_source(body.path, settings)
        if settings.STORAGE_PROVIDER == "local" and settings.STORAGE_ROOT.is_relative_to(root):
            raise ArchiveImportError("Storage must be outside the original Unity project directory.")
    except ArchiveImportError as exc:
        raise HTTPException(exc.status_code, exc.message) from None


@router.post(
    "/import", response_model=ProjectResponse, status_code=201,
    summary="Snapshot an allowed local Unity source project",
    description="Read-only source import with automatic resource classification/indexing. Creates an archived_game source project with an associated package and accurate asset count.",
    responses={**IMPORT_ERROR_RESPONSES, 403: {"model": ErrorResponse}},
    dependencies=[Depends(check_local_import_source)],
)
def import_local(body: LocalProjectImportRequest, session: Database, storage: Storage):
    try:
        project = import_local_project(body.path, session, storage, settings)
        return ProjectResponse.model_validate(projects.get(session, project.id))
    except ArchiveImportError as exc:
        return import_error_response(exc)
    except SQLAlchemyError:
        raise HTTPException(503, "Project database is unavailable.") from None


def _archive_response(source, filename, session, storage) -> ProjectResponse:
    project = import_archived_project(source, filename, session, storage, settings)
    return ProjectResponse.model_validate(projects.get(session, project.id))


@router.post(
    "/import/archive", response_model=ProjectResponse, status_code=201,
    summary="Snapshot a Unity source project from ZIP or RAR",
    description="Accepts one project at the archive root or in a wrapper directory; generated directories are excluded. Selected resources are automatically classified and indexed before import completion.",
    responses=IMPORT_ERROR_RESPONSES, openapi_extra=ARCHIVE_REQUEST_BODY,
)
async def import_from_archive(request: Request, session: Database, storage: Storage):
    try:
        async with archive_upload(request) as file:
            return await run_in_threadpool(_archive_response, file.file, file.filename, session, storage)
    except ArchiveImportError as exc:
        return import_error_response(exc)
    except SQLAlchemyError:
        raise HTTPException(503, "Project database is unavailable.") from None


@router.get("", response_model=ProjectListResponse, responses={503: {"model": ErrorResponse}})
def list_projects(
    session: Database, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    project_type: ProjectTypeFilter | None = None,
) -> ProjectListResponse:
    try:
        items, total = projects.list_page(session, offset, limit, project_type)
        return ProjectListResponse(items=[ProjectResponse.model_validate(item) for item in items], total=total, offset=offset, limit=limit)
    except SQLAlchemyError:
        raise HTTPException(503, "Project database is unavailable.") from None


@router.get("/{project_id}", response_model=ProjectResponse, responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
def get_project(project_id: UUID, session: Database) -> ProjectResponse:
    try:
        project = projects.get(session, project_id)
        if project is None:
            raise HTTPException(404, "Project not found.")
        return ProjectResponse.model_validate(project)
    except SQLAlchemyError:
        raise HTTPException(503, "Project database is unavailable.") from None
