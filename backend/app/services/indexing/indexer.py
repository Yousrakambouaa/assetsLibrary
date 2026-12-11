"""Transactional indexing; preserve identity and history for every original path."""

import time
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Asset, Package
from app.services.importer.exceptions import ArchiveImportError
from app.services.indexing.categories import seed_categories
from app.services.indexing.exceptions import IndexingConflictError, IndexingError, PackageNotFoundError
from app.services.indexing.registry import ClassificationRegistry, registry
from app.services.indexing.scanner import inventory, verify_inventory
from app.services.unity_metadata import extract_metadata, merge_metadata
from app.services.fingerprinting.fingerprint import fingerprint_asset
from app.services.dependencies.locking import lock_resolution_writes
from app.services.dependencies.resolver import refresh_in_transaction
from app.storage import StorageError, StorageProvider


def index_in_transaction(
    session: Session, package_id: UUID, storage: StorageProvider, *,
    importing: bool = False, rules: ClassificationRegistry = registry,
) -> Package:
    """Participate in the caller's transaction; do not commit or roll back here."""
    try:
        # Flush pending Project registration before locking/reloading its package.
        session.flush()
        try:
            package = session.scalar(
                select(Package).where(Package.id == package_id)
                .with_for_update(nowait=True).execution_options(populate_existing=True)
            )
        except DBAPIError as exc:
            if getattr(exc.orig, "sqlstate", None) == "55P03":
                raise IndexingConflictError("This package is already being indexed. Retry after it finishes.", package_id) from None
            raise
        if package is None:
            raise PackageNotFoundError("Package not found.", package_id)
        allowed = ("processing",) if importing else ("completed",)
        if package.import_status not in allowed:
            raise IndexingConflictError("Only completed packages can be indexed outside the import workflow.", package_id)
        lock_resolution_writes(session)
        deadline = time.monotonic() + settings.IMPORT_TIMEOUT_SECONDS
        resources, files = inventory(
            storage, package_id, settings.IMPORT_MAX_FILES,
            settings.IMPORT_MAX_EXTRACTED_BYTES, deadline,
        )
        existing = {asset.original_path: asset for asset in session.scalars(
            select(Asset).where(Asset.package_id == package_id)
        )}
        previous_guids = {asset.unity_guid for asset in existing.values() if asset.unity_guid}
        current = {resource.path for resource in resources}
        if set(existing) - current:
            raise IndexingConflictError(
                "Previously indexed resources are missing. Restore them before reindexing; asset history is preserved.", package_id
            )
        categories = seed_categories(session, rules)
        for resource in resources:
            if time.monotonic() > deadline:
                raise IndexingConflictError("Indexing exceeded its processing time limit.", package_id)
            name = resource.path.rsplit("/", 1)[-1]
            slug, extension = rules.classify(name)
            if len(name) > 255 or len(extension) > 50:
                raise IndexingConflictError("An asset filename or extension exceeds the database field limit.", package_id)
            asset = existing.get(resource.path)
            if asset is None:
                asset = Asset(package_id=package_id, original_path=resource.path, asset_metadata={})
                session.add(asset)
            # Custom metadata, tags and relationship IDs remain intact. GUID,
            # sidecar extraction fields and hash reflect the current stored files.
            asset.category_id = categories[slug].id
            asset.name = name
            asset.extension = extension
            asset.storage_key = resource.key
            asset.meta_storage_key = resource.meta_key
            asset.file_size = resource.size
            extraction = extract_metadata(storage, resource.meta_key, deadline=deadline)
            asset.unity_guid = extraction.guid
            asset.asset_metadata = merge_metadata(asset.asset_metadata, extraction)
            asset.sha256 = fingerprint_asset(storage, resource.key, resource.size, deadline=deadline)
        verify_inventory(storage, package_id, files, deadline)
        package.total_assets = len(resources)
        session.flush()
        refresh_in_transaction(session, package, storage, deadline=deadline, previous_guids=previous_guids)
        verify_inventory(storage, package_id, files, deadline)
        return package
    except IndexingError:
        raise
    except ArchiveImportError:
        raise IndexingConflictError("Package resources contain unsafe or conflicting paths.", package_id) from None
    except (StorageError, SQLAlchemyError, OSError):
        raise IndexingError("Unable to index package resources. No indexing changes were committed.", package_id) from None


def index_package(session: Session, package_id: UUID, storage: StorageProvider) -> Package:
    try:
        package = index_in_transaction(session, package_id, storage)
        session.commit()
        return package
    except Exception:
        session.rollback()
        raise
