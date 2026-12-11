"""Persist source references and reconcile only GUIDs affected by registration."""

import time
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Asset, Dependency, Package
from app.repositories.dependencies import MANAGED_TYPES, resolution_rows
from app.services.dependencies.exceptions import DependencyConflictError, DependencyError
from app.services.dependencies.extractor import merge_scan_metadata, scan_asset
from app.services.dependencies.locking import lock_resolution_writes
from app.services.dependencies.parser import BUILTIN_GUIDS
from app.services.indexing.exceptions import PackageNotFoundError
from app.storage import StorageError, StorageProvider


def refresh_in_transaction(
    session: Session, package: Package, storage: StorageProvider, *, deadline: float,
    previous_guids: set[str] | None = None,
) -> int:
    """Caller owns package/advisory locks and commit. No library file rescan."""
    affected = set(previous_guids or ())
    assets = session.scalars(select(Asset).where(Asset.package_id == package.id).order_by(Asset.id)).all()
    for asset in assets:
        coverage, references = scan_asset(storage, asset, deadline=deadline)
        existing = {}
        owned = session.scalars(
            select(Dependency).where(Dependency.source_asset_id == asset.id,
                                     Dependency.dependency_type.in_(MANAGED_TYPES))
            .order_by(Dependency.id).limit(settings.DEPENDENCY_MAX_REFERENCES_PER_ASSET + 1)
        ).all()
        if len(owned) > settings.DEPENDENCY_MAX_REFERENCES_PER_ASSET:
            raise DependencyConflictError("Existing references exceed the configured per-asset limit.")
        for dependency in owned:
            key = (dependency.referenced_guid, dependency.dependency_type)
            if key in existing:
                session.delete(dependency)
            else:
                existing[key] = dependency
        asset.asset_metadata = merge_scan_metadata(asset.asset_metadata, coverage)
        if asset.unity_guid:
            affected.add(asset.unity_guid)
        for guid, kind in sorted(references):
            affected.add(guid)
            dependency = existing.pop((guid, kind), None)
            if dependency is None:
                session.add(Dependency(source_asset_id=asset.id, referenced_guid=guid,
                                       dependency_type=kind, resolution_status="missing"))
        for dependency in existing.values():
            session.delete(dependency)
        session.flush()
    reconciled = 0
    values = sorted(affected)
    for start in range(0, len(values), 200):
        with resolution_rows(session, values[start:start + 200], package.id) as rows:
            for index, row in enumerate(rows, 1):
                if time.monotonic() > deadline:
                    raise DependencyConflictError("Dependency resolution exceeded its processing time limit.")
                dependency, *scopes = row
                target, status = None, "missing"
                if dependency.referenced_guid in BUILTIN_GUIDS:
                    status = "builtin"
                else:
                    for count, candidate_id in zip(scopes[::2], scopes[1::2]):
                        if count:
                            target, status = (candidate_id, "resolved") if count == 1 else (None, "ambiguous")
                            break
                if dependency.target_asset_id != target or dependency.resolution_status != status:
                    dependency.target_asset_id, dependency.resolution_status = target, status
                    reconciled += 1
                if index % 200 == 0:
                    session.flush()
        session.flush()
    return reconciled


def package_summary(session: Session, package_id: UUID, reconciled: int) -> dict:
    statuses = dict(session.execute(
        select(Dependency.resolution_status, func.count()).join(Asset, Asset.id == Dependency.source_asset_id)
        .where(Asset.package_id == package_id, Dependency.dependency_type.in_(MANAGED_TYPES))
        .group_by(Dependency.resolution_status)
    ).all())
    scans = {"scanned": 0, "partial": 0, "malformed": 0, "unsupported": 0}
    for metadata in session.scalars(select(Asset.asset_metadata).where(Asset.package_id == package_id)):
        status = metadata.get("dependency_scan", {}).get("status")
        if status in scans:
            scans[status] += 1
    return {"package_id": package_id, "assets": sum(scans.values()), "scan_statuses": scans,
            "references": sum(statuses.values()), "resolution_statuses": statuses,
            "reconciled_references": reconciled}


def resolve_package(session: Session, package_id: UUID, storage: StorageProvider) -> dict:
    try:
        try:
            package = session.scalar(select(Package).where(Package.id == package_id)
                                     .with_for_update(nowait=True).execution_options(populate_existing=True))
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":
                raise DependencyConflictError("This package is already being updated. Retry after it finishes.") from None
            raise
        if package is None:
            raise PackageNotFoundError("Package not found.", package_id)
        if package.import_status != "completed":
            raise DependencyConflictError("Only completed packages can resolve dependencies.", package_id)
        lock_resolution_writes(session)
        reconciled = refresh_in_transaction(session, package, storage,
                                           deadline=time.monotonic() + settings.IMPORT_TIMEOUT_SECONDS)
        result = package_summary(session, package_id, reconciled)
        session.commit()
        return result
    except (StorageError, SQLAlchemyError, OSError):
        session.rollback()
        raise DependencyError("Unable to resolve package dependencies. No changes were committed.", package_id) from None
    except Exception:
        session.rollback()
        raise
