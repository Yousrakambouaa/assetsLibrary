"""Read and refresh derived reusable asset entries."""
from collections import defaultdict
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, literal, or_, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Asset, AssetDiscovery, Category, Dependency, Package
from app.services.discovery.membership import assembled_files, physical_info
from app.services.discovery.service import DiscoveryError, PRESENTED, discover, present
from app.storage.base import StorageProvider
from app.storage.factory import get_storage_provider

router = APIRouter(tags=["Logical assets"])
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]
Offset = Annotated[int, Query(ge=0, le=1_000_000)]
Limit = Annotated[int, Query(ge=1, le=100)]


def summarize(row, asset, package):
    return {
        "id": row.id, **present(row), "entry": physical_info(asset),
        "source": {"package_id": package.id, "package_name": package.name, "project_id": package.project_id},
        "preview": row.evidence.get("preview"), "overridden": bool(row.manual_override),
        "classification": row.evidence.get("rule"),
    }


def get_record(session, logical_id):
    result = session.execute(select(AssetDiscovery, Asset, Package)
                             .join(Asset, Asset.id == AssetDiscovery.entry_id)
                             .join(Package, Package.id == AssetDiscovery.package_id)
                             .where(AssetDiscovery.id == logical_id)).one_or_none()
    if result is None:
        raise HTTPException(404, "Logical asset not found.")
    return result


VFX_PURPOSE_TERMS = {
    "explosion": ("explosion", "explode", "detonation", "blast"),
    "fire": ("fire", "flame", "burn"),
    "smoke": ("smoke", "exhaust"),
    "impact": ("impact", "hit", "ricochet"),
    "projectile": ("projectile", "bullet", "missile", "tracer"),
    "magic": ("magic", "spell", "arcane"),
    "environmental": ("ambient", "environment", "weather", "rain", "snow", "dust"),
}

SEARCH_KINDS = {
    "vfx": ("vfx",), "visual effects": ("vfx",), "effects": ("vfx",),
    "characters": ("character",), "character": ("character",),
    "props": ("prop",), "environments": ("environment",), "scenes": ("environment",),
    "animations": ("animation",), "gameplay": ("gameplay_data",),
    "ui": ("ui",), "hud": ("ui",), "audio": ("audio",),
    "sprites": ("sprite",), "textures": ("texture",),
    "materials": ("material", "physics_material"), "fonts": ("font",), "models": ("model",),
}


def direct_counts(session, rows):
    ids = [row.entry_id for row, _, _ in rows]
    if not ids:
        return {}
    targets = defaultdict(set)
    edges = session.execute(
        select(Dependency.source_asset_id, Dependency.target_asset_id)
        .where(Dependency.source_asset_id.in_(ids), Dependency.target_asset_id.is_not(None),
               Dependency.resolution_status == "resolved").distinct().limit(20_001)
    ).all()
    if len(edges) == 20_001:
        return {}
    for source, target in edges:
        targets[source].add(target)
    for row, _, _ in rows:
        for reference in row.evidence.get("supplemental_references", []):
            if reference.get("status") == "resolved" and reference.get("target_id"):
                targets[row.entry_id].add(UUID(reference["target_id"]))
    return {entry: len(targets[entry] - {entry}) for entry in ids}


@router.get("/logical-assets")
def list_logical_assets(session: Database, package_id: UUID | None = None,
                        role: Annotated[str | None, Query(max_length=32)] = None,
                        kind: Annotated[str | None, Query(max_length=50)] = None,
                        q: Annotated[str | None, Query(max_length=256)] = None,
                        offset: Offset = 0, limit: Limit = 24,
                        project_id: UUID | None = None, category_id: UUID | None = None,
                        category_slug: Annotated[str | None, Query(max_length=255)] = None,
                        sort: Literal["name", "relevance", "created_at", "updated_at", "file_size"] | None = None,
                        order: Literal["asc", "desc"] | None = None):
    role_field = func.coalesce(AssetDiscovery.manual_override["role"].as_string(), AssetDiscovery.role)
    kind_field = func.coalesce(AssetDiscovery.manual_override["kind"].as_string(), AssetDiscovery.kind)
    name_field = func.coalesce(AssetDiscovery.manual_override["name"].as_string(), AssetDiscovery.name)
    conditions = []
    if role != "all":
        conditions.append(role_field == role if role else role_field.in_(PRESENTED))
    if kind:
        conditions.append(kind_field == kind)
    if package_id:
        conditions.append(AssetDiscovery.package_id == package_id)
    if project_id:
        conditions.append(Package.project_id == project_id)
    if category_id:
        conditions.append(Asset.category_id == category_id)
    if category_slug:
        conditions.append(Category.slug == category_slug)

    rank = literal(0)
    if q and (phrase := q.strip()):
        normalized = phrase.casefold()
        by_name = name_field.icontains(phrase, autoescape=True)
        by_kind = kind_field.in_(SEARCH_KINDS.get(normalized, ()))
        if normalized in {"pickup", "pickups"}:
            by_kind = and_(kind_field == "prop", Asset.original_path.icontains("/itemspickers/", autoescape=True))
        if normalized in VFX_PURPOSE_TERMS:
            by_kind = and_(kind_field == "vfx", or_(*(
                name_field.icontains(term, autoescape=True)
                for term in VFX_PURPOSE_TERMS[normalized]
            )))
        filename = func.lower(Asset.name)
        by_filename = or_(filename == normalized, filename == literal(normalized) + func.lower(Asset.extension))
        conditions.append(or_(by_kind, by_name, by_filename))
        rank = case((by_kind, 3), (or_(func.lower(name_field) == normalized, by_filename), 2), else_=1)
    order_field = {
        "name": func.lower(name_field), "relevance": rank, "created_at": Asset.created_at,
        "updated_at": Asset.updated_at, "file_size": Asset.file_size,
    }[sort or ("relevance" if q else "name")]
    descending = order == "desc" or (order is None and (sort == "relevance" or (sort is None and q)))
    criteria = (select(AssetDiscovery, Asset, Package)
                .join(Asset, Asset.id == AssetDiscovery.entry_id)
                .join(Package, Package.id == AssetDiscovery.package_id)
                .join(Category, Category.id == Asset.category_id)
                .where(*conditions))
    total = session.scalar(select(func.count()).select_from(criteria.with_only_columns(AssetDiscovery.id).subquery()))
    rows = session.execute(criteria.order_by(order_field.desc() if descending else order_field.asc(),
                                             name_field, AssetDiscovery.id).offset(offset).limit(limit)).all()
    counts = direct_counts(session, rows)
    return {"items": [{**summarize(*row), "direct_resource_count": counts.get(row[0].entry_id)}
                      for row in rows], "total": total, "offset": offset, "limit": limit}


@router.get("/logical-assets/{logical_id}")
def logical_asset(logical_id: UUID, session: Database):
    row, asset, package = get_record(session, logical_id)
    return {
        **summarize(row, asset, package), "classification": row.evidence.get("rule"),
        "dependency_scan": row.evidence.get("dependency_scan"),
        "documentation": row.evidence.get("documentation", []),
        "files_url": f"/api/v1/logical-assets/{row.id}/files",
        "references_url": f"/api/v1/logical-assets/{row.id}/references",
        "evidence_url": f"/api/v1/logical-assets/{row.id}/evidence",
    }


@router.get("/logical-assets/{logical_id}/evidence")
def logical_evidence(logical_id: UUID, session: Database):
    row, _, _ = get_record(session, logical_id)
    return {"id": row.id, "classification": present(row), "override": row.manual_override,
            "computed": {"role": row.role, "kind": row.kind, "confidence": row.confidence, "name": row.name},
            "evidence": row.evidence}


@router.get("/logical-assets/{logical_id}/files")
def logical_files(logical_id: UUID, session: Database, offset: Offset = 0, limit: Limit = 24):
    row, _, _ = get_record(session, logical_id)
    files, _, coverage = assembled_files(session, row.entry_id)
    return {"items": files[offset:offset + limit], "total": len(files), "offset": offset,
            "limit": limit, "coverage": coverage}


@router.get("/logical-assets/{logical_id}/references")
def logical_references(logical_id: UUID, session: Database, offset: Offset = 0, limit: Limit = 24):
    row, _, _ = get_record(session, logical_id)
    _, edges, coverage = assembled_files(session, row.entry_id)
    return {"items": edges[offset:offset + limit], "total": len(edges), "offset": offset,
            "limit": limit, "coverage": coverage}


@router.post("/packages/{package_id}/discover")
def refresh_discovery(package_id: UUID, session: Database, storage: Storage):
    try:
        result = discover(session, package_id, storage)
        session.commit()
        return result
    except DiscoveryError as error:
        session.rollback()
        raise HTTPException(error.status, str(error)) from None
    except SQLAlchemyError:
        session.rollback()
        raise HTTPException(503, "Discovery could not be saved.") from None
