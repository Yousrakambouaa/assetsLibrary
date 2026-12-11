"""Read duplicate groups without changing assets, metadata or storage."""

from uuid import UUID

from sqlalchemy.orm import Session

from app.repositories import duplicates
from app.schemas.duplicates import (
    AssetDuplicatePage, DuplicateAssetInfo, DuplicateGroup, DuplicateGroupPage,
    DuplicatePackageInfo, DuplicateProjectInfo,
)


def _asset(row) -> DuplicateAssetInfo:
    project = None
    if row["project_id"] is not None:
        project = DuplicateProjectInfo(
            id=row["project_id"], name=row["project_name"], project_type=row["project_type"]
        )
    return DuplicateAssetInfo(
        id=row["asset_id"], name=row["asset_name"], package_id=row["package_id"],
        original_path=row["original_path"], file_size=row["file_size"], unity_guid=row["unity_guid"],
        package=DuplicatePackageInfo(
            id=row["package_id"], name=row["package_name"], source_type=row["source_type"], project=project,
        ),
    )


def list_duplicate_groups(
    session: Session, offset: int, limit: int, member_offset: int, member_limit: int,
) -> DuplicateGroupPage:
    rows = duplicates.group_page(session, offset, limit, member_offset, member_limit)
    groups = {}
    for row in rows:
        sha256 = row["sha256"]
        if sha256 is None:
            continue
        group = groups.get(sha256)
        if group is None:
            group = DuplicateGroup(
                sha256=sha256, asset_count=row["asset_count"], assets=[],
                member_offset=member_offset, member_limit=member_limit,
                has_more_members=member_offset + member_limit < row["asset_count"],
            )
            groups[sha256] = group
        if row["asset_id"] is not None:
            group.assets.append(_asset(row))
    return DuplicateGroupPage(items=list(groups.values()), total=rows[0]["total"], offset=offset, limit=limit)


def list_asset_duplicates(session: Session, asset_id: UUID, offset: int, limit: int) -> AssetDuplicatePage | None:
    rows = duplicates.asset_matches(session, asset_id, offset, limit)
    if not rows:
        return None
    sha256 = rows[0]["source_sha256"]
    return AssetDuplicatePage(
        asset_id=asset_id, sha256=sha256,
        fingerprint_status="available" if sha256 is not None else "not_calculated",
        items=[_asset(row) for row in rows if row["asset_id"] is not None],
        total=rows[0]["total"], offset=offset, limit=limit,
    )
