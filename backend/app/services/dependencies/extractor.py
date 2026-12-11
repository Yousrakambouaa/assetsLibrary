"""Read serialized assets and sidecars through the storage abstraction."""

import time

from app.config import settings
from app.models import Asset
from app.services.dependencies.exceptions import DependencyConflictError
from app.services.dependencies.parser import ReferenceScan, TEXT_EXTENSIONS, parse_references
from app.services.unity_metadata.parser import MAX_META_BYTES
from app.storage import StorageProvider


def scan_asset(storage: StorageProvider, asset: Asset, *, deadline: float) -> tuple[dict, set[tuple[str, str]]]:
    def check():
        if time.monotonic() > deadline:
            raise DependencyConflictError("Dependency extraction exceeded its processing time limit.")

    def read(key: str, limit: int, expected: int, *, meta: bool) -> ReferenceScan:
        check()
        if expected > limit:
            return ReferenceScan("unsupported", "serialized_size_limit")
        content = bytearray()
        with storage.open(key) as stream:
            while True:
                check()
                chunk = stream.read(min(64 * 1024, limit - len(content) + 1))
                if not chunk:
                    break
                content.extend(chunk)
                if len(content) > limit or len(content) > expected:
                    raise DependencyConflictError("Stored resources changed during dependency extraction. Retry with stable storage.")
        if len(content) != expected:
            raise DependencyConflictError("Stored resources changed during dependency extraction. Retry with stable storage.")
        return parse_references(bytes(content), meta=meta, check=check,
                                max_references=settings.DEPENDENCY_MAX_REFERENCES_PER_ASSET)

    check()
    size = storage.get_size(asset.storage_key)
    if size != asset.file_size:
        raise DependencyConflictError("Asset size changed. Reindex the package before resolving dependencies.")
    if asset.extension.lower() in TEXT_EXTENSIONS:
        payload = read(asset.storage_key, settings.DEPENDENCY_MAX_ASSET_BYTES, size, meta=False)
    else:
        payload = ReferenceScan("unsupported", "asset_format_not_supported")
    sidecar = ReferenceScan("missing", "no_sidecar")
    if asset.meta_storage_key is not None:
        sidecar = read(asset.meta_storage_key, MAX_META_BYTES, storage.get_size(asset.meta_storage_key), meta=True)
    references = {(guid, "serialized_guid") for guid in payload.guids}
    references.update((guid, "meta_guid") for guid in sidecar.guids)
    if len(references) > settings.DEPENDENCY_MAX_REFERENCES_PER_ASSET:
        payload = ReferenceScan("unsupported", "combined_reference_count_limit")
        sidecar = ReferenceScan("unsupported", "combined_reference_count_limit")
        references = set()
    if payload.status == "scanned" and sidecar.status in ("scanned", "missing"):
        status = "scanned"
    elif payload.status == "scanned" or sidecar.status == "scanned" or references:
        status = "partial"
    elif payload.status == "malformed" or sidecar.status == "malformed":
        status = "malformed"
    else:
        status = "unsupported"
    coverage = {"extractor_version": 1, "status": status, "asset": payload.coverage(),
                "meta": sidecar.coverage(), "reference_count": len(references)}
    check()
    return coverage, references


def merge_scan_metadata(existing: dict | None, coverage: dict) -> dict:
    merged = dict(existing or {})
    previous = merged.get("dependency_scan")
    owned = dict(previous) if isinstance(previous, dict) else {}
    if "dependency_scan" in merged and not isinstance(previous, dict):
        owned["previous_value"] = previous
    owned.update(coverage)
    merged["dependency_scan"] = owned
    return merged
