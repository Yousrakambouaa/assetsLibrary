"""SQL hash grouping and indexed equality lookups; no pairwise comparisons."""

from uuid import UUID

from sqlalchemy import func, select, true
from sqlalchemy.orm import Session

from app.models import Asset, Package, Project


def _asset_columns():
    return (
        Asset.id.label("asset_id"), Asset.name.label("asset_name"),
        Asset.package_id, Asset.original_path, Asset.file_size, Asset.unity_guid,
    )


def _provenance_columns():
    return (
        Package.name.label("package_name"), Package.source_type,
        Project.id.label("project_id"), Project.name.label("project_name"), Project.project_type,
    )


def group_page(
    session: Session, offset: int, limit: int, member_offset: int, member_limit: int,
):
    groups = (
        select(Asset.sha256, func.count().label("asset_count"))
        .where(Asset.sha256.is_not(None)).group_by(Asset.sha256).having(func.count() > 1)
    ).cte("duplicate_groups")
    page = select(groups).order_by(groups.c.sha256).offset(offset).limit(limit).cte("group_page")
    ranked = select(
        Asset.id.label("asset_id"), Asset.sha256,
        func.row_number().over(
            partition_by=Asset.sha256, order_by=(Asset.package_id, Asset.original_path, Asset.id)
        ).label("member_number"),
    ).join(page, Asset.sha256 == page.c.sha256).cte("ranked_group_assets")
    members = select(ranked).where(
        ranked.c.member_number > member_offset,
        ranked.c.member_number <= member_offset + member_limit,
    ).cte("member_page")
    summary = select(func.count().label("total")).select_from(groups).cte("group_summary")
    # The anchor preserves total even when offset is past the last group. One
    # statement keeps counts, page membership and provenance on one DB snapshot.
    statement = (
        select(summary.c.total, page.c.sha256, page.c.asset_count, *_asset_columns(), *_provenance_columns())
        .select_from(summary).outerjoin(page, true())
        .outerjoin(members, members.c.sha256 == page.c.sha256)
        .outerjoin(Asset, Asset.id == members.c.asset_id)
        .outerjoin(Package, Package.id == Asset.package_id)
        .outerjoin(Project, Project.id == Package.project_id)
        .order_by(page.c.sha256, members.c.member_number)
    )
    return session.execute(statement).mappings().all()


def asset_matches(session: Session, asset_id: UUID, offset: int, limit: int):
    source = select(
        Asset.id.label("source_id"), Asset.sha256.label("source_sha256")
    ).where(Asset.id == asset_id).cte("source_asset")
    match_condition = (
        Asset.sha256 == source.c.source_sha256,
        Asset.sha256.is_not(None), Asset.id != source.c.source_id,
    )
    matches = (
        select(*_asset_columns()).join(source, Asset.sha256 == source.c.source_sha256)
        .where(*match_condition)
        .order_by(Asset.package_id, Asset.original_path, Asset.id).offset(offset).limit(limit)
    ).cte("matching_assets")
    total = select(func.count()).select_from(Asset).where(*match_condition).correlate(source).scalar_subquery()
    statement = (
        select(source.c.source_id, source.c.source_sha256, total.label("total"), matches, *_provenance_columns())
        .select_from(source).outerjoin(matches, true())
        .outerjoin(Package, Package.id == matches.c.package_id)
        .outerjoin(Project, Project.id == Package.project_id)
        .order_by(matches.c.package_id, matches.c.original_path, matches.c.asset_id)
    )
    return session.execute(statement).mappings().all()
