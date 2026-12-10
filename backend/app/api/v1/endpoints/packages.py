"""Synchronous-response archive imports, listing and status lookup."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.api.v1.uploads import ARCHIVE_REQUEST_BODY, IMPORT_ERROR_RESPONSES, archive_upload, import_error_response
from app.database import get_db
from app.repositories import packages
from app.schemas.common import ErrorResponse
from app.schemas.package import PackageListResponse, PackageResponse
from app.services.importer.exceptions import ArchiveImportError
from app.services.importer.orchestrator import import_archive
from app.storage import StorageProvider, get_storage_provider

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]


@router.post(
    "/import", status_code=201, response_model=PackageResponse,
    summary="Import a ZIP, RAR or native Unity package",
    description=(
        "Upload one .zip, .rar or .unitypackage file. Native Unity packages are validated "
        "as gzip-compressed tar archives with GUID records, then reconstructed using "
        "pathname files. Original archives, asset bytes and .meta sidecars are preserved; "
        "optional previews are stored separately. Folder metadata is preserved without "
        "creating file payloads for folders. No asset indexing or code execution occurs."
    ),
    responses=IMPORT_ERROR_RESPONSES, openapi_extra=ARCHIVE_REQUEST_BODY,
)
async def upload_package(request: Request, session: Database, storage: Storage):
    try:
        async with archive_upload(request) as file:
            package = await run_in_threadpool(
                import_archive, file.file, file.filename, session, storage, settings
            )
            return PackageResponse.model_validate(package)
    except ArchiveImportError as exc:
        return import_error_response(exc)


@router.get("", response_model=PackageListResponse, responses={503: {"model": ErrorResponse}})
def list_packages(
    session: Database, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> PackageListResponse:
    try:
        items, total = packages.list_page(session, offset, limit)
        return PackageListResponse(
            items=[PackageResponse.model_validate(item) for item in items],
            total=total, offset=offset, limit=limit,
        )
    except SQLAlchemyError:
        raise HTTPException(503, "Package database is unavailable.") from None


@router.get("/{package_id}", response_model=PackageResponse, responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
def get_package(package_id: UUID, session: Database) -> PackageResponse:
    try:
        package = packages.get(session, package_id)
        if package is None:
            raise HTTPException(404, "Package not found.")
        return PackageResponse.model_validate(package)
    except SQLAlchemyError:
        raise HTTPException(503, "Package database is unavailable.") from None
