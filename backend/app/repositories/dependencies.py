"""Indexed GUID resolution and bounded dependency reads."""

from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, aliased, joinedload

from app.models import Asset, Dependency, Package

MANAGED_TYPES = ("serialized_guid", "meta_guid")


def asset_options():
    return (joinedload(Asset.category), joinedload(Asset.package).joinedload(Package.project))


def get_asset(session: Session, asset_id: UUID) -> Asset | None:
    return session.scalar(select(Asset).where(Asset.id == asset_id).options(*asset_options()))


def get_assets(session: Session, ids) -> list[Asset]:
    return list(session.scalars(select(Asset).where(Asset.id.in_(ids)).options(*asset_options())))


def page(session: Session, asset_id: UUID, offset: int, limit: int, *, reverse: bool = False):
    condition = Dependency.target_asset_id == asset_id if reverse else Dependency.source_asset_id == asset_id
    total = session.scalar(select(func.count()).select_from(Dependency).where(condition))
    rows = session.scalars(
        select(Dependency).where(condition).order_by(Dependency.source_asset_id, Dependency.referenced_guid,
                                                     Dependency.dependency_type, Dependency.id)
        .offset(offset).limit(limit)
    ).all()
    return rows, total


def frontier(session: Session, ids, limit: int):
    return list(session.scalars(
        select(Dependency).where(Dependency.source_asset_id.in_(ids))
        .order_by(Dependency.source_asset_id, Dependency.referenced_guid, Dependency.dependency_type, Dependency.id)
        .limit(limit)
    ))


def has_outgoing(session: Session, ids) -> bool:
    return session.scalar(select(Dependency.id).where(Dependency.source_asset_id.in_(ids)).limit(1)) is not None


def resolution_rows(session: Session, guids: list[str], current_package_id: UUID):
    source = aliased(Asset, name="dependency_source")
    source_package = aliased(Package, name="dependency_source_package")
    candidate = aliased(Asset, name="guid_candidate")
    candidate_package = aliased(Package, name="guid_candidate_package")
    candidate_query = (
        select(candidate.id).select_from(candidate).join(candidate_package, candidate_package.id == candidate.package_id)
        .where(candidate.unity_guid == Dependency.referenced_guid,
               or_(candidate_package.import_status == "completed", candidate_package.id == current_package_id))
        .correlate(Dependency, source, source_package)
    )
    scopes = (
        candidate_query.where(candidate.package_id == source.package_id),
        candidate_query.where(source_package.project_id.is_not(None),
                              candidate_package.project_id == source_package.project_id),
        candidate_query,
    )
    columns = []
    for query in scopes:
        # Two candidates suffice to establish ambiguity, even for a GUID with
        # very many copies. Avoid recounting an entire candidate population.
        bounded = query.limit(2).subquery()
        count = select(func.count()).select_from(bounded).scalar_subquery()
        columns.extend((count, query.limit(1).scalar_subquery()))
    # Counts and possible targets share a statement snapshot. LIMIT 1 is used
    # only if that scope has exactly one candidate; ambiguity never picks a row.
    return session.execute(
        select(Dependency, *columns).join(source, source.id == Dependency.source_asset_id)
        .join(source_package, source_package.id == source.package_id)
        .where(Dependency.referenced_guid.in_(guids), Dependency.dependency_type.in_(MANAGED_TYPES))
        .execution_options(yield_per=200)
    )
