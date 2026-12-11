"""Synchronous import unit of work, called from an API worker thread."""

from collections.abc import Callable
import tempfile
import time
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Package
from app.services.importer.detection import detect_archive
from app.services.importer.exceptions import ImportLimitError, ImportTimeoutError
from app.services.importer.extraction import ArchiveSelector, extract_archive
from app.services.importer.workflow import run_package_import
from app.services.importer.validation import CHUNK_SIZE, ExtractionBudget, validate_upload_filename
from app.storage import StorageProvider


def import_archive(
    source: BinaryIO, filename: str | None, session: Session,
    storage: StorageProvider, settings: Settings,
    *, select_files: ArchiveSelector | None = None,
    finalize: Callable[[Package], None] | None = None,
) -> Package:
    filename = validate_upload_filename(filename)
    package_id = uuid4()
    archive_key = f"archives/{package_id}/{filename}"
    package = Package(
        id=package_id, name=Path(filename).stem[:255], original_filename=filename,
        source_type="archive", storage_key=archive_key, import_status="processing", total_assets=0,
    )
    deadline = time.monotonic() + settings.IMPORT_TIMEOUT_SECONDS

    def perform(written_keys: list[str]) -> None:
        with tempfile.TemporaryDirectory(prefix="arca-import-") as temporary:
            archive_path = Path(temporary) / "input.archive"
            uploaded = 0
            with archive_path.open("xb") as destination:
                while True:
                    if time.monotonic() > deadline:
                        raise ImportTimeoutError("Archive upload staging exceeded its configured processing time limit.")
                    chunk = source.read(min(CHUNK_SIZE, settings.IMPORT_MAX_UPLOAD_BYTES - uploaded + 1))
                    if not chunk:
                        break
                    uploaded += len(chunk)
                    if uploaded > settings.IMPORT_MAX_UPLOAD_BYTES:
                        raise ImportLimitError("Upload exceeds the configured archive size limit.")
                    destination.write(chunk)
            kind = detect_archive(archive_path, filename)
            package.source_type = kind
            # Persist detected provenance before extraction; a later rollback must
            # not erase the source format of a failed import.
            session.commit()
            with archive_path.open("rb") as original:
                written_keys.append(storage.save(archive_key, original))
            budget = ExtractionBudget(
                settings.IMPORT_MAX_EXTRACTED_BYTES, settings.IMPORT_MAX_FILES,
                time.monotonic() + settings.IMPORT_EXTRACTION_TIMEOUT_SECONDS,
            )
            extract_archive(
                archive_path, kind, storage, f"packages/{package_id}", budget,
                settings.SEVEN_ZIP_PATH, written_keys,
                select_files=select_files,
            )
        if finalize is not None:
            finalize(package)

    return run_package_import(package, session, storage, perform)
