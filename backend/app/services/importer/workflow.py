"""Shared package state transitions and compensating storage cleanup."""

import logging
from collections.abc import Callable

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import Package
from app.repositories import packages
from app.services.importer.exceptions import ArchiveImportError, ImportInfrastructureError
from app.services.indexing.indexer import index_in_transaction
from app.storage import StorageFileNotFoundError, StorageProvider

logger = logging.getLogger(__name__)


def run_package_import(
    package: Package, session: Session, storage: StorageProvider,
    operation: Callable[[list[str]], None],
) -> Package:
    package_id = package.id
    written_keys: list[str] = []
    try:
        packages.create(session, package)
    except SQLAlchemyError as exc:
        session.rollback()
        raise ImportInfrastructureError("Unable to create the package record.") from exc
    try:
        operation(written_keys)
        index_in_transaction(session, package_id, storage, importing=True)
        result = packages.set_status(session, package_id, "completed")
        logger.info("Package import completed: %s.", package_id)
    except Exception as exc:
        session.rollback()
        cleanup_failed = False
        for key in reversed(written_keys):
            try:
                storage.delete(key)
            except StorageFileNotFoundError:
                pass
            except Exception:
                cleanup_failed = True
        try:
            packages.set_status(session, package_id, "failed")
        except SQLAlchemyError:
            session.rollback()
            logger.error("Unable to persist failed import status: %s.", package_id)
            raise ImportInfrastructureError("Unable to persist the failed import status.", package_id) from None
        if isinstance(exc, ArchiveImportError):
            logger.warning("Package import failed: %s (%s): %s", package_id, type(exc).__name__, exc.message)
        else:
            logger.warning("Package import failed: %s (%s).", package_id, type(exc).__name__)
        if cleanup_failed:
            raise ImportInfrastructureError("Import failed and storage cleanup could not be completed.", package_id) from None
        if isinstance(exc, ArchiveImportError):
            exc.package_id = package_id
            raise
        raise ImportInfrastructureError("Import failed due to an internal storage or database error.", package_id) from None

    try:
        from app.services.package_previews import schedule_after_index
        schedule_after_index(package_id)
    except Exception:
        logger.exception("Unable to start preview preparation for %s", package_id)
    return result
