"""Strict native Unity package reconstruction; no tar paths are extracted to disk."""

import gzip
import io
import re
import tarfile
import tempfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO

from app.services.importer.exceptions import ArchiveImportError, ImportLimitError, UnsupportedArchiveError
from app.services.importer.validation import (
    CHUNK_SIZE, MAX_METADATA_BYTES, ExtractionBudget, PathRegistry, validate_mode, validate_path,
)
from app.storage import StorageProvider

_GUID = re.compile(r"[0-9a-fA-F]{32}\Z")
_LEAVES = {"asset", "asset.meta", "pathname", "preview.png"}
_ZERO_BLOCK = b"\x00" * tarfile.BLOCKSIZE
PATHNAME_MAX_BYTES = 4096
META_MAX_BYTES = 2 * 1024 * 1024


@dataclass
class UnityRecord:
    guid: str
    members: dict[str, tarfile.TarInfo] = field(default_factory=dict)
    path: str = ""
    folder: bool = False


class _DeadlineReader:
    """Check time even while gzip is reading variable-length header fields."""

    def __init__(self, source: BinaryIO, budget: ExtractionBudget):
        self.source = source
        self.budget = budget

    def read(self, size: int = -1) -> bytes:
        self.budget.check_time()
        return self.source.read(CHUNK_SIZE if size < 0 else min(size, CHUNK_SIZE))


def _inflate(source: Path, destination: BinaryIO, budget: ExtractionBudget) -> None:
    # Each allowed tar member needs at most 512 header bytes + 511 padding
    # bytes. Permit one standard final tar record in addition to payload bytes.
    limit = budget.max_bytes + budget.max_files * 1024 + tarfile.RECORDSIZE
    expanded = 0
    with source.open("rb") as raw:
        with gzip.GzipFile(fileobj=_DeadlineReader(raw, budget), mode="rb") as compressed:
            while True:
                budget.check_time()
                chunk = compressed.read(min(CHUNK_SIZE, limit - expanded + 1))
                if not chunk:
                    break  # Reading to EOF verifies gzip CRC and trailer.
                expanded += len(chunk)
                if expanded > limit:
                    raise ImportLimitError("Unity package exceeds the bounded gzip expansion limit.")
                destination.write(chunk)
    destination.seek(0)


def _member_name(info: tarfile.TarInfo, block: bytes) -> str:
    # TarInfo strips trailing directory slashes. Inspect the raw fields first so
    # that '/' and 'guid//' cannot be normalized into safe-looking directories.
    name = block[:100].partition(b"\x00")[0].decode("utf-8")
    # Match TarInfo.frombuf's prefix interpretation, even in headers with a
    # legacy/GNU magic value; an unsafe prefix must never be silently ignored.
    prefix_field = block[345:500]
    if b"\x00" in prefix_field and prefix_field.partition(b"\x00")[2].strip(b"\x00"):
        raise ArchiveImportError("Unity package contains an ambiguous tar prefix.")
    prefix = prefix_field.partition(b"\x00")[0].decode("utf-8")
    if prefix:
        name = prefix + "/" + name
    if name.startswith(("/", "\\")):
        raise ArchiveImportError("Unity package tar paths must be relative.")
    if name.startswith("./"):
        name = name[2:]  # Conventional tar spelling, not arbitrary normalization.
    if info.isdir():
        name = name.removesuffix("/")
    return name


def _scan(source: BinaryIO, budget: ExtractionBudget) -> list[UnityRecord]:
    size = source.seek(0, io.SEEK_END)
    if size < 1024 or size % tarfile.BLOCKSIZE:
        raise ArchiveImportError("Unity package contains a truncated or invalid tar stream.")
    source.seek(0)
    registry = PathRegistry()
    records: dict[str, UnityRecord] = {}
    root_seen = False
    offset = 0
    header_bytes = 0
    while offset + tarfile.BLOCKSIZE <= size:
        budget.check_time()
        source.seek(offset)
        block = source.read(tarfile.BLOCKSIZE)
        if block == _ZERO_BLOCK:
            if source.read(tarfile.BLOCKSIZE) != _ZERO_BLOCK:
                raise ArchiveImportError("Unity package is missing its tar end marker.")
            while chunk := source.read(CHUNK_SIZE):
                budget.check_time()
                if chunk.strip(b"\x00"):
                    raise ArchiveImportError("Unity package contains trailing or concatenated tar data.")
            if not records:
                raise ArchiveImportError("Archive contains no native Unity package GUID records.")
            return list(records.values())
        header_bytes += tarfile.BLOCKSIZE
        if header_bytes > MAX_METADATA_BYTES:
            raise ImportLimitError("Unity package exceeds the archive metadata limit.")
        # Reject hidden name bytes that TarInfo's NUL terminator would discard.
        name_field = block[:100]
        if b"\x00" in name_field and name_field.partition(b"\x00")[2].strip(b"\x00"):
            raise ArchiveImportError("Unity package contains an ambiguous tar filename.")
        info = tarfile.TarInfo.frombuf(block, encoding="utf-8", errors="strict")
        if info.type not in (tarfile.REGTYPE, tarfile.AREGTYPE, tarfile.DIRTYPE):
            raise UnsupportedArchiveError("Unity package contains a link, special file or unsupported extended tar header.")
        if info.linkname:
            raise ArchiveImportError("Unity package contains unexpected link metadata.")
        validate_mode(info.mode, info.isdir())
        if info.isdir() and info.size:
            raise ArchiveImportError("Unity package directory contains unexpected payload data.")
        budget.add_entry(info.size)
        info.offset = offset
        info.offset_data = offset + tarfile.BLOCKSIZE
        end = info.offset_data + ((info.size + 511) // 512) * 512
        if end > size:
            raise ArchiveImportError("Unity package contains a truncated tar member.")
        name = _member_name(info, block)
        if name in ("", ".") and info.isdir():
            if root_seen:
                raise ArchiveImportError("Unity package contains duplicate root entries.")
            root_seen = True
        else:
            validate_path(name)
            key = registry.add(name, info.isdir())
            parts = key.split("/")
            if len(parts) not in (1, 2) or not _GUID.fullmatch(parts[0]):
                raise ArchiveImportError("Unity package requires 32-character hexadecimal GUID directories.")
            guid = parts[0]
            record = records.setdefault(guid.lower(), UnityRecord(guid))
            if record.guid != guid:
                raise ArchiveImportError("Unity package contains duplicate or case-conflicting GUIDs.")
            if len(parts) == 1:
                if not info.isdir():
                    raise ArchiveImportError("Unity package GUID entries must be directories.")
            else:
                leaf = parts[1]
                if leaf not in _LEAVES or (info.isdir() and leaf != "asset"):
                    raise UnsupportedArchiveError("Unity package contains an unsupported GUID member.")
                if leaf in record.members:
                    raise ArchiveImportError("Unity package contains duplicate GUID members.")
                record.members[leaf] = info
        offset = end
    raise ArchiveImportError("Unity package is missing its tar end marker.")


def _small_member(archive: tarfile.TarFile, info: tarfile.TarInfo, limit: int, budget: ExtractionBudget) -> bytes:
    if info.size > limit:
        raise ImportLimitError("Unity package pathname or asset metadata exceeds its per-file limit.")
    output = io.BytesIO()
    with archive.extractfile(info) as source:
        remaining = info.size
        while remaining:
            budget.check_time()
            chunk = source.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                raise ArchiveImportError("Unity package contains truncated metadata.")
            output.write(chunk)
            remaining -= len(chunk)
    return output.getvalue()


def _field(text: str, name: str) -> str | None:
    fields = re.findall(rf"(?m)^{name}:[ \t]*([^\r\n]*)\r?$", text)
    if len(fields) > 1:
        raise ArchiveImportError("Unity asset metadata contains duplicate identity fields.")
    if not fields:
        return None
    value = fields[0].split("#", 1)[0].strip()
    if value.startswith(('"', "'")):
        if len(value) < 2 or value[-1] != value[0]:
            raise ArchiveImportError("Unity asset metadata contains a malformed identity field.")
        value = value[1:-1]
    return value


def _validate_records(archive: tarfile.TarFile, records: list[UnityRecord], budget: ExtractionBudget) -> None:
    paths = PathRegistry()
    legacy_folder_records: list[UnityRecord] = []
    for record in records:
        budget.check_time()
        if not {"pathname", "asset.meta"}.issubset(record.members):
            raise ArchiveImportError("Unity package GUID records require pathname and asset.meta files.")
        pathname = _small_member(archive, record.members["pathname"], PATHNAME_MAX_BYTES, budget)
        metadata = _small_member(archive, record.members["asset.meta"], META_MAX_BYTES, budget)
        try:
            path_text = pathname.decode("utf-8-sig")
            meta_text = metadata.decode("utf-8-sig")
        except UnicodeError:
            raise ArchiveImportError("Unity package pathnames and metadata must be valid UTF-8.") from None
        if "\x00" in path_text or "\x00" in meta_text:
            raise ArchiveImportError("Unity package pathnames and metadata cannot contain NUL bytes.")
        guid = _field(meta_text, "guid")
        if guid is None or not _GUID.fullmatch(guid) or guid.lower() != record.guid.lower():
            raise ArchiveImportError("Unity asset metadata GUID does not match its directory.")
        folder = _field(meta_text, "folderAsset")
        if folder is not None and folder.lower() not in ("yes", "no", "true", "false", "1", "0"):
            raise ArchiveImportError("Unity asset metadata contains an invalid folderAsset flag.")
        record.folder = folder is not None and folder.lower() in ("yes", "true", "1")
        asset = record.members.get("asset")
        explicit_folder = folder is not None and folder.lower() in ("yes", "true", "1")
        if explicit_folder:
            if asset is not None and asset.size:
                raise ArchiveImportError("Unity folder records cannot contain file asset data.")
        elif asset is None:
            # Some older Unity folder sidecars omit folderAsset: yes. A
            # directory-only record is accepted only when another included
            # record is nested beneath its pathname; a leaf with no payload is
            # still rejected as a missing file asset.
            record.folder = True
            legacy_folder_records.append(record)
        elif asset.isdir():
            raise ArchiveImportError("Unity file records require an asset payload and matching metadata.")
        # Unity pathname records use the first line as the project-relative path;
        # any subsequent bounded export annotations are never interpreted as paths.
        path = path_text.partition("\n")[0].removesuffix("\r")
        validate_path(path)
        record.path = paths.add(path, record.folder)
        paths.add(record.path + ".meta", False)
        # Pathnames are consumed here; asset/meta/preview bytes are accounted for
        # by copy_member when publishing. Nothing is counted twice.
        budget.actual_bytes += len(pathname)
        if budget.actual_bytes > budget.max_bytes:
            raise ImportLimitError("Unity package exceeds the configured extracted size limit.")

    all_paths = [record.path.casefold() for record in records]
    for record in legacy_folder_records:
        prefix = record.path.casefold().rstrip("/") + "/"
        if not any(path.startswith(prefix) for path in all_paths):
            raise ArchiveImportError("Unity package contains a directory-only record without a child asset.")


def extract_unitypackage(
    path: Path, storage: StorageProvider, prefix: str, preview_prefix: str,
    budget: ExtractionBudget, written_keys: list[str],
) -> None:
    try:
        with tempfile.TemporaryFile("w+b") as inflated:
            _inflate(path, inflated, budget)
            records = _scan(inflated, budget)
            inflated.seek(0)
            with tarfile.open(fileobj=inflated, mode="r:", encoding="utf-8", errors="strict") as archive:
                _validate_records(archive, records, budget)
                for record in records:
                    outputs = [(record.members["asset.meta"], f"{prefix}/{record.path}.meta")]
                    if not record.folder:
                        outputs.insert(0, (record.members["asset"], f"{prefix}/{record.path}"))
                    preview = record.members.get("preview.png")
                    if preview is not None:
                        outputs.append((preview, f"{preview_prefix}/{record.guid}/preview.png"))
                    for member, key in outputs:
                        budget.check_time()
                        with archive.extractfile(member) as source, tempfile.TemporaryFile("w+b") as staged:
                            budget.copy_member(source, staged, member.size)
                            staged.seek(0)
                            written_keys.append(storage.save(key, staged))
                budget.check_time()
    except (gzip.BadGzipFile, tarfile.TarError, EOFError, UnicodeError, zlib.error) as exc:
        raise ArchiveImportError("Unity package has malformed gzip, tar or metadata content.") from exc
