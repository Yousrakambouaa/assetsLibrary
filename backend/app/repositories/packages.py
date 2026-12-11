"""Persistence for package import state and paginated queries."""

from uuid import UUID

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import Package


def create(session: Session, package: Package) -> None:
    session.add(package)
    session.commit()
    session.refresh(package)


def set_status(session: Session, package_id: UUID, status: str) -> Package:
    values = {"import_status": status}
    if status == "failed":
        values["total_assets"] = 0
    session.execute(update(Package).where(Package.id == package_id).values(**values))
    package = session.get(Package, package_id)
    session.refresh(package)
    # All fallible reads happen before commit. A failed post-commit refresh must
    # never trigger import cleanup of resources belonging to a committed index.
    session.commit()
    return package


def get(session: Session, package_id: UUID) -> Package | None:
    return session.get(Package, package_id)


def list_page(session: Session, offset: int, limit: int) -> tuple[list[Package], int]:
    total = session.scalar(select(func.count()).select_from(Package))
    items = session.scalars(
        select(Package).order_by(Package.created_at.desc(), Package.id.desc()).offset(offset).limit(limit)
    ).all()
    return list(items), total
