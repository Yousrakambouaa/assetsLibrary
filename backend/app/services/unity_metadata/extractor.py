"""Extract sidecar identities and importer data through StorageProvider."""

import re
import time
from dataclasses import dataclass
from typing import Literal

from app.services.indexing.exceptions import IndexingConflictError
from app.services.unity_metadata.importers import SUPPORTED_IMPORTERS
from app.services.unity_metadata.parser import (
    MAX_META_BYTES, MalformedMetadata, UnsupportedMetadata, parse_metadata,
)
from app.storage import StorageFileNotFoundError, StorageProvider

GUID_PATTERN = re.compile(r"[0-9a-fA-F]{32}\Z")
Status = Literal["valid", "missing", "malformed", "unsupported"]


@dataclass(frozen=True)
class ExtractionResult:
    status: Status
    guid: str | None = None
    file_format_version: int | None = None
    importer_type: str | None = None
    importer_properties: dict | None = None
    properties: dict | None = None
    reason: str | None = None

    def as_metadata(self) -> dict:
        return {
            "extractor_version": 1, "status": self.status, "guid": self.guid,
            "file_format_version": self.file_format_version,
            "importer_type": self.importer_type,
            "importer_properties": self.importer_properties or {},
            "properties": self.properties or {}, "reason": self.reason,
        }


def extract_metadata(
    storage: StorageProvider, meta_key: str | None, *, deadline: float | None = None,
) -> ExtractionResult:
    def check_deadline():
        if deadline is not None and time.monotonic() > deadline:
            raise IndexingConflictError("Metadata extraction exceeded the indexing processing time limit.")

    check_deadline()
    if meta_key is None:
        return ExtractionResult("missing", reason="no_sidecar")
    try:
        if storage.get_size(meta_key) > MAX_META_BYTES:
            return ExtractionResult("unsupported", reason="metadata_size_limit")
        chunks = []
        read_bytes = 0
        with storage.open(meta_key) as source:
            while True:
                check_deadline()
                chunk = source.read(min(64 * 1024, MAX_META_BYTES - read_bytes + 1))
                if not chunk:
                    break
                chunks.append(chunk)
                read_bytes += len(chunk)
                if read_bytes > MAX_META_BYTES:
                    return ExtractionResult("unsupported", reason="metadata_size_limit")
        content = b"".join(chunks)
    except StorageFileNotFoundError:
        return ExtractionResult("missing", reason="sidecar_not_found")
    try:
        parsed = parse_metadata(content, check_deadline)
        guid = parsed.pop("guid", None)
        if not isinstance(guid, str) or not GUID_PATTERN.fullmatch(guid):
            raise MalformedMetadata("invalid_or_missing_guid")
        guid = guid.lower()
        version = parsed.pop("fileFormatVersion", None)
        if version is not None:
            if not isinstance(version, str) or not re.fullmatch(r"[1-9]\d{0,8}", version):
                raise MalformedMetadata("invalid_file_format_version")
            version = int(version)
        importer_names = [key for key in parsed if key.endswith("Importer")]
        if len(importer_names) > 1:
            raise MalformedMetadata("multiple_importer_sections")
        importer = importer_names[0] if importer_names else None
        properties = parsed.pop(importer) if importer else {}
        if properties is None:
            properties = {}
        if not isinstance(properties, dict):
            raise MalformedMetadata("importer_properties_must_be_mapping")
        folder = parsed.get("folderAsset")
        if folder is not None and not isinstance(folder, bool):
            raise MalformedMetadata("invalid_folder_asset_flag")
        if version not in (None, 1, 2):
            reason = "file_format_version_not_supported"
        elif importer is not None and importer not in SUPPORTED_IMPORTERS:
            reason = "importer_not_supported"
        else:
            reason = None
        return ExtractionResult(
            "unsupported" if reason else "valid", guid, version, importer,
            properties, parsed, reason,
        )
    except MalformedMetadata as exc:
        return ExtractionResult("malformed", reason=exc.reason)
    except UnsupportedMetadata as exc:
        return ExtractionResult("unsupported", reason=exc.reason)


def merge_metadata(existing: dict | None, result: ExtractionResult) -> dict:
    """Refresh owned extraction fields, preserving unrelated JSON and notes."""
    merged = dict(existing or {})
    previous = merged.get("unity_metadata")
    if isinstance(previous, dict):
        unity = dict(previous)
    elif "unity_metadata" in merged:
        unity = {"previous_value": previous}
    else:
        unity = {}
    unity.update(result.as_metadata())
    merged["unity_metadata"] = unity
    return merged
