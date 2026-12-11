"""Stable paginated asset reads using the package/path database constraint."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models import Asset, Package


def get(session: Session, asset_id: UUID) -> Asset | None:
    return session.scalar(select(Asset).where(Asset.id == asset_id).options(joinedload(Asset.category)))


def list_package(session: Session, package_id: UUID, offset: int, limit: int):
    if session.get(Package, package_id) is None:
        return None
    total = session.scalar(select(func.count()).select_from(Asset).where(Asset.package_id == package_id))
    items = session.scalars(
        select(Asset).where(Asset.package_id == package_id).options(joinedload(Asset.category))
        .order_by(Asset.original_path, Asset.id).offset(offset).limit(limit)
    ).all()
    return list(items), total


#C4F04D