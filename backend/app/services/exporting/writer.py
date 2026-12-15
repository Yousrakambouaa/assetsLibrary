"""Streaming writers for Unity-friendly ZIP and native .unitypackage exports."""

import hashlib
import io
import json
import tarfile
import tempfile
import zipfile
from typing import BinaryIO

from app.services.export_planning import ExportPlanError
from app.storage import StorageProvider
from app.storage.exceptions import StorageError

SPOOL_MEMORY_LIMIT = 8 * 1024 * 1024
CHUNK_SIZE = 1024 * 1024


class _VerifiedReader:
    """Bounded reader that verifies source size and SHA while an archive consumes it."""

    def __init__(self, source: BinaryIO, expected_size: int, expected_sha256: str):
        self.source = source
        self.expected_size = expected_size
        self.expected_sha256 = expected_sha256
        self.digest = hashlib.sha256()
        self.read_size = 0

    def read(self, size: int = -1) -> bytes:
        if size is None or size < 0:
            size = CHUNK_SIZE
        chunk = self.source.read(min(size, CHUNK_SIZE))
        if chunk:
            self.read_size += len(chunk)
            if self.read_size > self.expected_size:
                raise ExportPlanError("A source file changed while its export was being written.", 409)
            self.digest.update(chunk)
        return chunk

    def verify(self) -> None:
        if self.read_size != self.expected_size or self.digest.hexdigest() != self.expected_sha256:
            raise ExportPlanError("A source file changed while its export was being written.", 409)


def _manifest(plan: dict) -> bytes:
    manifest = {
        "format": "arca-export-manifest-v1",
        "generated_by": "ARCA Library",
        "export_format": plan["format"],
        "compatibility_assessment": plan["compatibility_assessment"],
        "identity_policy": plan["identity_policy"],
        "selected_assets": plan["selected_assets"],
        "required_dependencies": plan["required_dependencies"],
        "files": [{key: file.get(key) for key in (
            "path", "archive_path", "kind", "size_bytes", "sha256", "unity_guid",
            "source_package", "source_project", "asset_id",
        )} for file in plan["files"]],
        "file_count": plan["file_count"],
        "estimated_size_bytes": plan["estimated_size_bytes"],
        "missing_dependencies": plan["missing_dependencies"],
        "ambiguous_dependencies": plan["ambiguous_dependencies"],
        "blocking_issues": plan["blocking_issues"],
        "warnings": plan["warnings"],
        "known_external_package_requirements": plan["known_external_package_requirements"],
        "license_information": plan["license_information"],
        "dependency_coverage": plan["dependency_coverage"],
        "dependency_coverage_note": plan["dependency_coverage_note"],
    }
    return json.dumps(manifest, ensure_ascii=False, indent=2).encode("utf-8")


def _zip(plan: dict, storage: StorageProvider, output: BinaryIO) -> None:
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6,
                         allowZip64=True) as archive:
        for row in plan["files"]:
            path = row["archive_path"]
            with storage.open(row["storage_key"]) as source:
                reader = _VerifiedReader(source, row["size_bytes"], row["sha256"])
                with archive.open(path, "w", force_zip64=True) as destination:
                    while True:
                        chunk = reader.read(CHUNK_SIZE)
                        if not chunk:
                            break
                        destination.write(chunk)
                reader.verify()
        archive.writestr("ARCA-EXPORT-MANIFEST.json", _manifest(plan))


def _tar_member(archive: tarfile.TarFile, name: str, source: BinaryIO, size: int,
                expected_sha256: str | None = None) -> None:
    info = tarfile.TarInfo(name)
    info.size = size
    info.mode = 0o644
    info.mtime = 0
    reader = _VerifiedReader(source, size, expected_sha256) if expected_sha256 else source
    archive.addfile(info, reader)
    if expected_sha256:
        reader.verify()


def _native_unitypackage(plan: dict, storage: StorageProvider, output: BinaryIO) -> None:
    records: dict[str, dict] = {}
    for row in plan["files"]:
        guid = row.get("unity_guid")
        if not guid or len(guid) != 32:
            raise ExportPlanError("Native Unity packages require validated original GUID metadata.", 409)
        record = records.setdefault(guid.lower(), {"guid": guid.lower()})
        kind = row["kind"]
        if kind == "folder_meta":
            record["folder_path"] = row["archive_path"][:-5]
            record["folder_meta"] = row
        elif kind == "asset_meta":
            record["asset_path"] = row["archive_path"][:-5]
            record["meta"] = row
        elif kind in {"asset", "license_asset"}:
            record["asset_path"] = row["archive_path"]
            record["asset"] = row

    with tarfile.open(fileobj=output, mode="w:gz", format=tarfile.USTAR_FORMAT) as archive:
        for guid in sorted(records):
            record = records[guid]
            if "folder_meta" in record:
                folder_path = record["folder_path"]
                _tar_member(archive, f"{guid}/pathname", io.BytesIO((folder_path + "\n").encode()),
                            len((folder_path + "\n").encode()))
                metadata = record["folder_meta"]
                with storage.open(metadata["storage_key"]) as source:
                    _tar_member(archive, f"{guid}/asset.meta", source, metadata["size_bytes"],
                                metadata["sha256"])
                continue
            if "asset" not in record or "meta" not in record or "asset_path" not in record:
                raise ExportPlanError("Native Unity package file records require the original asset and .meta file.", 409)
            path = record["asset_path"]
            pathname = (path + "\n").encode("utf-8")
            _tar_member(archive, f"{guid}/pathname", io.BytesIO(pathname), len(pathname))
            metadata = record["meta"]
            with storage.open(metadata["storage_key"]) as source:
                _tar_member(archive, f"{guid}/asset.meta", source, metadata["size_bytes"],
                            metadata["sha256"])
            asset = record["asset"]
            with storage.open(asset["storage_key"]) as source:
                _tar_member(archive, f"{guid}/asset", source, asset["size_bytes"], asset["sha256"])


def build_archive(plan: dict, storage: StorageProvider) -> tuple[BinaryIO, str, str]:
    """Build into bounded-memory seekable staging; caller owns and closes returned stream."""
    if plan.get("blocking_issues") or not plan.get("ready_for_packaging"):
        raise ExportPlanError("Export plan has blocking issues and cannot be packaged.", 409)
    output = tempfile.SpooledTemporaryFile(max_size=SPOOL_MEMORY_LIMIT, mode="w+b")
    try:
        if plan["format"] == "zip":
            _zip(plan, storage, output)
            extension, content_type = ".zip", "application/zip"
        elif plan["format"] == "unitypackage":
            _native_unitypackage(plan, storage, output)
            extension, content_type = ".unitypackage", "application/gzip"
        else:
            raise ExportPlanError("This export format is not a downloadable archive format.", 422)
        output.seek(0)
        return output, extension, content_type
    except Exception:
        output.close()
        raise

