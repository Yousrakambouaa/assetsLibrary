"""Project queries with associated package status loaded for response serialization."""

from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models import Project


def get(session: Session, project_id: UUID) -> Project | None:
    return session.scalar(
        select(Project).where(Project.id == project_id).options(selectinload(Project.packages))
    )


def list_page(session: Session, offset: int, limit: int, project_type: str | None):
    statement = select(Project)
    count = select(func.count()).select_from(Project)
    if project_type is not None:
        statement = statement.where(Project.project_type == project_type)
        count = count.where(Project.project_type == project_type)
    total = session.scalar(count)
    items = session.scalars(
        statement.options(selectinload(Project.packages))
        .order_by(Project.created_at.desc(), Project.id.desc()).offset(offset).limit(limit)
    ).all()
    return list(items), total
