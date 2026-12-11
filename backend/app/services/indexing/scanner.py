"""Inventory only package resources through StorageProvider, with stable sidecars."""

import time
from dataclasses import dataclass
from uuid import UUID

from app.services.importer.validation import PathRegistry, validate_path
from app.services.indexing.exceptions import IndexingConflictError
from app.storage import StorageProvider


@dataclass(frozen=True)
class Resource:
    path: str
    key: str
    size: int
    meta_key: str | None


def inventory(storage: StorageProvider, package_id: UUID, max_files: int, max_bytes: int, deadline: float):
    prefix = f"packages/{package_id}/"
    paths = PathRegistry()
    files: dict[str, tuple[str, int]] = {}
    folded: dict[str, str] = {}
    total_bytes = 0
    for key in storage.list_files(prefix.removesuffix("/")):
        if time.monotonic() > deadline:
            raise IndexingConflictError("Indexing exceeded its processing time limit.")
        if not key.startswith(prefix):
            raise IndexingConflictError("Storage returned files outside the package resource prefix.")
        path = key[len(prefix):]
        validate_path(path)
        paths.add(path, False)
        if len(files) >= max_files:
            raise IndexingConflictError("Package resources exceed the configured indexing file limit.")
        size = storage.get_size(key)
        if size < 0:
            raise IndexingConflictError("Storage returned an invalid resource size.")
        total_bytes += size
        if total_bytes > max_bytes:
            raise IndexingConflictError("Package resources exceed the configured indexing byte limit.")
        files[path] = key, size
        folded[path.casefold()] = key
    resources = []
    for path, (key, size) in sorted(files.items()):
        if path.lower().endswith(".meta"):
            continue
        resources.append(Resource(path, key, size, folded.get((path + ".meta").casefold())))
    return resources, files


def verify_inventory(storage: StorageProvider, package_id: UUID, files, deadline: float) -> None:
    observed = set()
    for key in storage.list_files(f"packages/{package_id}"):
        if time.monotonic() > deadline:
            raise IndexingConflictError("Indexing exceeded its processing time limit.")
        path = key.removeprefix(f"packages/{package_id}/")
        if path not in files or key != files[path][0] or storage.get_size(key) != files[path][1]:
            raise IndexingConflictError("Package resources changed during indexing. Retry with stable storage.")
        observed.add(path)
    if observed != set(files):
        raise IndexingConflictError("Package resources changed during indexing. Retry with stable storage.")
