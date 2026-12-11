"""Asset/category reads and content-only duplicate discovery."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Category
from app.repositories import assets
from app.schemas.asset import AssetResponse, CategoryResponse
from app.schemas.common import ErrorResponse
from app.services.indexing.categories import seed_categories
from app.schemas.duplicates import AssetDuplicatePage, DuplicateGroupPage
from app.services.fingerprinting.duplicates import list_asset_duplicates, list_duplicate_groups

router = APIRouter()
Database = Annotated[Session, Depends(get_db)]


@router.get("/categories", response_model=list[CategoryResponse], tags=["Categories"], responses={503: {"model": ErrorResponse}})
def list_categories(session: Database) -> list[CategoryResponse]:
    """Seed missing stable categories idempotently, preserving existing edits."""
    try:
        seed_categories(session)
        result = [CategoryResponse.model_validate(category) for category in session.scalars(
            select(Category).order_by(Category.name, Category.id)
        )]
        session.commit()
        return result
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Category database is unavailable.") from None


# Static routes must precede /assets/{asset_id} so 'duplicates' is never parsed
# as a UUID by FastAPI.
@router.get(
    "/assets/duplicates", response_model=DuplicateGroupPage, tags=["Assets"],
    summary="List duplicate asset-content groups",
    description="Group non-null SHA-256 fingerprints with at least two assets. offset/limit paginate hash groups; member_offset/member_limit bound the assets shown in each group. Matching bytes do not establish Unity metadata or dependency compatibility. No data is merged or deleted.",
    responses={503: {"model": ErrorResponse}},
)
def get_duplicate_groups(
    session: Database, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    member_offset: Annotated[int, Query(ge=0)] = 0,
    member_limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> DuplicateGroupPage:
    try:
        return list_duplicate_groups(session, offset, limit, member_offset, member_limit)
    except SQLAlchemyError:
        raise HTTPException(503, "Duplicate detection database is unavailable.") from None


@router.get(
    "/assets/{asset_id}/duplicates", response_model=AssetDuplicatePage, tags=["Assets"],
    summary="List other assets with identical content",
    description="Look up other assets by the selected asset's non-null SHA-256 fingerprint. The requested asset is excluded. Null fingerprints return an empty page with not_calculated status; reindex the package to calculate them. This comparison does not validate Unity integration compatibility.",
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def get_asset_duplicates(
    asset_id: UUID, session: Database, offset: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> AssetDuplicatePage:
    try:
        result = list_asset_duplicates(session, asset_id, offset, limit)
        if result is None:
            raise HTTPException(404, "Asset not found.")
        return result
    except SQLAlchemyError:
        raise HTTPException(503, "Duplicate detection database is unavailable.") from None


@router.get(
    "/assets/{asset_id}", response_model=AssetResponse, tags=["Assets"],
    description="Return indexed asset details including SHA-256 fingerprint, validated unity_guid and metadata.unity_metadata extraction status and importer settings. Unrelated user annotations are preserved. SHA-256 compares bytes only; Unity compatibility is not established.",
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def get_asset(asset_id: UUID, session: Database) -> AssetResponse:
    try:
        asset = assets.get(session, asset_id)
        if asset is None:
            raise HTTPException(404, "Asset not found.")
        return AssetResponse.model_validate(asset)
    except SQLAlchemyError:
        raise HTTPException(503, "Asset database is unavailable.") from None
