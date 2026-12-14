"""Synchronous-response archive imports, listing and status lookup."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.config import settings
from app.api.v1.uploads import ARCHIVE_REQUEST_BODY, IMPORT_ERROR_RESPONSES, archive_upload, import_error_response
from app.database import get_db
from app.models import Asset, Dependency
from app.repositories import packages
from app.repositories import assets
from app.schemas.asset import AssetListResponse, AssetResponse
from app.schemas.common import ErrorResponse
from app.schemas.package import PackageListResponse, PackageResponse
from app.services.importer.exceptions import ArchiveImportError
from app.services.importer.orchestrator import import_archive
from app.services.indexing.indexer import index_package
from app.storage import StorageProvider, get_storage_provider

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]


@router.get("/import-capabilities")
def import_capabilities():
    return {
        "max_upload_bytes": settings.IMPORT_MAX_UPLOAD_BYTES,
        "local_projects_enabled": bool(settings.UNITY_IMPORT_ALLOWED_ROOTS),
    }


@router.get("/{package_id}/dependency-summary")
def package_dependency_summary(package_id: UUID, session: Database):
    if packages.get(session, package_id) is None:
        raise HTTPException(404, "Package not found.")
    counts = session.execute(
        select(Dependency.resolution_status, func.count())
        .join(Asset, Asset.id == Dependency.source_asset_id)
        .where(Asset.package_id == package_id)
        .group_by(Dependency.resolution_status)
    )
    return {"references": dict(counts.all())}


@router.post(
    "/import", status_code=201, response_model=PackageResponse,
    summary="Import a ZIP, RAR or native Unity package",
    description=(
        "Upload one .zip, .rar or .unitypackage file. Native Unity packages are validated "
        "as gzip-compressed tar archives with GUID records, then reconstructed using "
        "pathname files. Original archives, asset bytes and .meta sidecars are preserved; "
        "optional previews are stored separately. Folder metadata is preserved without "
        "creating file payloads for folders. Assets are automatically classified and indexed "
        "before the import completes. Associated .meta files provide validated Unity GUIDs "
        "and importer settings with per-asset extraction status. Actual asset content receives "
        "a SHA-256 fingerprint using bounded streaming; sidecar bytes are excluded. Serialized Unity "
        "GUID references are extracted after package GUID registration, with scoped resolution and "
        "explicit incomplete coverage for binary/unsupported content. No imported content is executed."
        " RAR decoding uses one streamed 7-Zip process per archive, including solid archives. "
        "IMPORT_EXTRACTION_TIMEOUT_SECONDS bounds extraction separately from upload staging and indexing. "
        "Processing timeouts return 503; size/count limits return 413."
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


@router.post(
    "/{package_id}/index", response_model=PackageResponse,
    summary="Index or reindex a completed package",
    description="Classify resources, attach sidecars, and refresh Unity GUIDs, metadata, SHA-256 fingerprints and serialized GUID dependencies transactionally. Asset bytes are hashed with bounded streaming, excluding .meta files. Dependencies resolve after all package GUIDs are registered; affected GUIDs reconcile existing references across the library. Existing asset IDs, annotations and unchanged dependency IDs are preserved. Concurrent dependency/indexing writes or missing indexed files return 409. Binary and runtime references are not fully covered.",
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def reindex_package(package_id: UUID, session: Database, storage: Storage):
    try:
        return PackageResponse.model_validate(index_package(session, package_id, storage))
    except ArchiveImportError as exc:
        return import_error_response(exc)
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Package indexing is unavailable.") from None


@router.get(
    "/{package_id}/assets", response_model=AssetListResponse,
    description="List indexed resources with category, Unity GUID, metadata extraction status and importer properties. Uses offset/limit pagination.",
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def list_package_assets(
    package_id: UUID, session: Database, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AssetListResponse:
    try:
        result = assets.list_package(session, package_id, offset, limit)
        if result is None:
            raise HTTPException(404, "Package not found.")
        items, total = result
        return AssetListResponse(items=[AssetResponse.model_validate(item) for item in items], total=total, offset=offset, limit=limit)
    except SQLAlchemyError:
        raise HTTPException(503, "Asset database is unavailable.") from None


@router.get("/{package_id}", response_model=PackageResponse, responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}})
def get_package(package_id: UUID, session: Database) -> PackageResponse:
    try:
        package = packages.get(session, package_id)
        if package is None:
            raise HTTPException(404, "Package not found.")
        return PackageResponse.model_validate(package)
    except SQLAlchemyError:
        raise HTTPException(503, "Package database is unavailable.") from None
