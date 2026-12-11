"""Map compact SQL search rows into provenance-rich API responses."""

from sqlalchemy.orm import Session

from app.repositories import search as repository
from app.schemas.duplicates import DuplicatePackageInfo, DuplicateProjectInfo
from app.schemas.search import (
    AssetFacetQuery, AssetFacetsResponse, AssetSearchItem, AssetSearchQuery,
    AssetSearchResponse, CategoryFacet, ExtensionFacet, FacetPage, NamedFacet, SearchCategory,
)


def search_assets(session: Session, query: AssetSearchQuery) -> AssetSearchResponse:
    rows = repository.search_page(session, query)
    items = []
    for row in rows:
        if row["id"] is None:
            continue
        project = None
        if row["project_id"] is not None:
            project = DuplicateProjectInfo(id=row["project_id"], name=row["project_name"], project_type=row["project_type"])
        items.append(AssetSearchItem(
            id=row["id"], name=row["name"], category_id=row["category_id"],
            category=SearchCategory(id=row["category_id"], name=row["category_name"], slug=row["category_slug"]),
            extension=row["extension"], original_path=row["original_path"], file_size=row["file_size"],
            package_id=row["package_id"], project_id=row["project_id"],
            package=DuplicatePackageInfo(id=row["package_id"], name=row["package_name"], source_type=row["source_type"], project=project),
            unity_guid=row["unity_guid"], sha256=row["sha256"], metadata_status=row["metadata_status"],
            has_duplicates=row["has_duplicates"], relevance=row["relevance"],
            created_at=row["created_at"], updated_at=row["updated_at"], imported_at=row["imported_at"],
        ))
    total = rows[0]["total"]
    has_more = query.offset + len(items) < total
    field, direction = query.ordering()
    return AssetSearchResponse(
        items=items, total=total, offset=query.offset, limit=query.limit, has_more=has_more,
        next_offset=query.offset + len(items) if has_more else None,
        previous_offset=max(0, query.offset - query.limit) if query.offset else None,
        sort=field, order=direction,
    )


def asset_facets(session: Session, query: AssetFacetQuery) -> AssetFacetsResponse:
    rows = repository.facet_page(session, query)
    dimensions = {name: {"items": [], "total": 0} for name in ("categories", "extensions", "packages", "projects")}
    for row in rows:
        if row["dimension"] is None:
            continue
        group = dimensions[row["dimension"]]
        group["total"] = row["total_values"]
        if row["value"] is None:
            continue
        if row["dimension"] == "categories":
            item = CategoryFacet(id=row["value"], name=row["name"], slug=row["slug"], count=row["asset_count"])
        elif row["dimension"] == "extensions":
            item = ExtensionFacet(extension=row["value"], count=row["asset_count"])
        else:
            item = NamedFacet(id=row["value"], name=row["name"], count=row["asset_count"])
        group["items"].append(item)
    pages = {
        name: FacetPage(items=group["items"], total=group["total"], offset=query.facet_offset,
                        limit=query.facet_limit, has_more=query.facet_offset + len(group["items"]) < group["total"])
        for name, group in dimensions.items()
    }
    return AssetFacetsResponse(total_assets=rows[0]["total_assets"],
                               unassigned_project_assets=rows[0]["unassigned_project_assets"], **pages)
