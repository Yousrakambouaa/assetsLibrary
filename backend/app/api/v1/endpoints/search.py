"""Global asset search and conjunctive facets, registered before UUID routes."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.search import AssetFacetQuery, AssetFacetsResponse, AssetSearchQuery, AssetSearchResponse
from app.services.search import asset_facets, search_assets

router = APIRouter(tags=["Assets"])
Database = Annotated[Session, Depends(get_db)]


@router.get(
    "/assets", response_model=AssetSearchResponse, summary="Search and filter assets across the library",
    description=(
        "Case-insensitive literal phrase search over asset names and original paths. All supplied filters combine "
        "with AND; unknown category/package/project IDs produce an empty result. Relevance ranks exact name, name "
        "prefix, name substring, exact path, path prefix, then path substring. Defaults: relevance descending with q, "
        "otherwise name ascending; every sort has deterministic path/UUID tie-breakers. offset/limit pagination "
        "is bounded to 1,000,000/100. Duplicate presence is global, using non-null SHA-256; dependency status checks "
        "outgoing reference rows. none does not prove complete dependency coverage. Creation/import date bounds "
        "are inclusive timezone-aware timestamps; import time is package registration time. Unknown query keys "
        "are rejected. Example: /api/v1/assets?q=player&category_slug=scripts&extension=cs&sort=relevance&order=desc"
    ),
    responses={503: {"model": ErrorResponse}},
)
def get_assets(session: Database, query: Annotated[AssetSearchQuery, Query()]) -> AssetSearchResponse:
    try:
        return search_assets(session, query)
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Asset search database is unavailable.") from None


@router.get(
    "/assets/facets", response_model=AssetFacetsResponse, summary="Get facet values and matching asset counts",
    description=(
        "Applies exactly the same keyword and filters as global asset search. Every active filter, including the "
        "facet's own category/extension/package/project filter, remains applied (conjunctive, not disjunctive). "
        "Counts cover all matching assets before asset pagination. Each dimension has independent bounded "
        "facet_offset/facet_limit pagination, ordered by count descending then name/value. No zero-count choices "
        "are returned. Assets without projects contribute to unassigned_project_assets and other dimensions, "
        "but not project choices. Duplicate presence is evaluated across the full library. Example: "
        "/api/v1/assets/facets?q=player&has_duplicates=true&facet_limit=20"
    ),
    responses={503: {"model": ErrorResponse}},
)
def get_asset_facets(session: Database, query: Annotated[AssetFacetQuery, Query()]) -> AssetFacetsResponse:
    try:
        return asset_facets(session, query)
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Asset facet database is unavailable.") from None
