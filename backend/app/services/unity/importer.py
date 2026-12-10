"""Snapshot Unity source projects with the existing package import workflow."""

import tempfile
import time
from typing import BinaryIO
from uuid import uuid4

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Package, Project
from app.services.importer.exceptions import ArchiveImportError
from app.services.importer.orchestrator import import_archive
from app.services.importer.validation import ExtractionBudget
from app.services.importer.workflow import run_package_import
from app.services.unity.archive import UnityArchiveSelector
from app.services.unity.local import allowed_source, scan_project
from app.services.unity.metadata import UnityProjectInfo, extract_metadata
from app.storage import LocalStorageProvider, StorageProvider


def _register(session: Session, package: Package, info: UnityProjectInfo, location: str) -> None:
    project = Project(
        id=uuid4(), name=info.name, project_type="archived_game", local_path=location,
        unity_version=info.unity_version, render_pipeline=info.render_pipeline,
        installed_packages=info.installed_packages,
    )
    session.add(project)
    package.name = info.name
    package.project = project


def import_local_project(
    source_path: str, session: Session, storage: StorageProvider, settings: Settings,
) -> Project:
    root = allowed_source(source_path, settings)
    if isinstance(storage, LocalStorageProvider) and storage.root.is_relative_to(root):
        raise ArchiveImportError("Storage must be outside the original Unity project directory.")
    budget = ExtractionBudget(
        settings.IMPORT_MAX_EXTRACTED_BYTES, settings.IMPORT_MAX_FILES,
        time.monotonic() + settings.IMPORT_TIMEOUT_SECONDS,
    )
    files = scan_project(root, budget)
    info = extract_metadata(set(files.files), files.directories, files.open, root.name or "Unity Project")
    package_id = uuid4()
    package = Package(
        id=package_id, name=info.name, source_type="unity_project_local",
        storage_key=f"packages/{package_id}", import_status="processing", total_assets=0,
    )

    def perform(written_keys: list[str]) -> None:
        for key, file_info in files.files.items():
            with tempfile.TemporaryFile("w+b") as staged:
                with files.open(key) as source:
                    budget.copy_member(source, staged, file_info.st_size)
                staged.seek(0)
                written_keys.append(storage.save(f"packages/{package_id}/{key}", staged))
        budget.check_time()
        files.assert_unchanged(budget)
        _register(session, package, info, str(root))

    result = run_package_import(package, session, storage, perform)
    return result.project


def import_archived_project(
    source: BinaryIO, filename: str | None, session: Session,
    storage: StorageProvider, settings: Settings,
) -> Project:
    selector = UnityArchiveSelector()

    def finalize(package: Package) -> None:
        prefix = f"packages/{package.id}"
        info = extract_metadata(
            selector.files, selector.directories,
            lambda key: storage.open(f"{prefix}/{key}"), selector.fallback_name(filename),
        )
        _register(session, package, info, f"archive:{package.storage_key}#{selector.root or '/'}")
        package.source_type = f"unity_project_{package.source_type}"

    result = import_archive(
        source, filename, session, storage, settings, select_files=selector, finalize=finalize,
    )
    return result.project
