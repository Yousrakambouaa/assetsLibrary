"""Read validated archive members as streams; never extract archive paths to disk."""

import os
import logging
import lzma
import shutil
import struct
import tempfile
import time
import zipfile
import zlib
from pathlib import Path
from collections.abc import Callable

import rarfile

from app.services.importer.exceptions import (
    ArchiveImportError, ExtractionUnavailableError, ImportLimitError, ImportTimeoutError, UnsupportedArchiveError,
)
from app.services.importer.validation import (
    MAX_METADATA_BYTES, ExtractionBudget, PathRegistry, validate_mode,
)
from app.storage import StorageProvider
from app.services.importer.unitypackage import extract_unitypackage
from app.services.importer.rar_stream import extract_rar_plan

ArchiveSelector = Callable[[list[str], set[str]], dict[str, str]]
logger = logging.getLogger(__name__)


def find_seven_zip(configured: Path | None) -> Path:
    candidates = [configured] if configured else [
        shutil.which("7z"), shutil.which("7zz"),
        Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "7-Zip/7z.exe"
        if os.name == "nt" else None,
    ]
    for candidate in candidates:
        if candidate and Path(candidate).is_file():
            return Path(candidate).resolve()
    raise ExtractionUnavailableError("RAR extraction requires a compatible 7-Zip executable. Configure SEVEN_ZIP_PATH.")


def _zip_directory_limits(path: Path, max_files: int) -> None:
    """Bound central-directory allocation before ZipFile reads its member list."""
    with path.open("rb") as source:
        size = source.seek(0, os.SEEK_END)
        tail_size = min(size, 65557)
        source.seek(size - tail_size)
        tail = source.read(tail_size)
        offset = tail.rfind(b"PK\x05\x06")
        if offset < 0 or len(tail) - offset < 22:
            raise ArchiveImportError("ZIP archive has a missing or truncated directory.")
        _, disk, start_disk, disk_count, count, directory_size, _, comment_size = struct.unpack(
            "<4s4H2LH", tail[offset:offset + 22]
        )
        if offset + 22 + comment_size != len(tail):
            raise ArchiveImportError("ZIP archive has an invalid end record.")
        if disk or start_disk or disk_count != count:
            raise UnsupportedArchiveError("Multi-volume ZIP archives are not supported.")
        if count == 65535 or directory_size == 0xFFFFFFFF:
            end_offset = size - tail_size + offset
            source.seek(max(0, end_offset - 20))
            locator = source.read(20)
            if len(locator) != 20:
                raise ArchiveImportError("ZIP64 archive has a truncated locator.")
            signature, disk, record_offset, disks = struct.unpack("<4sLQL", locator)
            if signature != b"PK\x06\x07" or disk or disks != 1 or record_offset >= size:
                raise UnsupportedArchiveError("Invalid or multi-volume ZIP64 archive.")
            source.seek(record_offset)
            record = source.read(56)
            if len(record) != 56:
                raise ArchiveImportError("ZIP64 archive has a truncated directory.")
            values = struct.unpack("<4sQ2H2L4Q", record)
            if values[0] != b"PK\x06\x06" or values[4] or values[5] or values[6] != values[7]:
                raise UnsupportedArchiveError("Invalid or multi-volume ZIP64 archive.")
            count, directory_size = values[7], values[8]
        if count > max_files:
            raise ImportLimitError("Archive exceeds the configured file count limit.")
        if directory_size > MAX_METADATA_BYTES:
            raise ImportLimitError("Archive exceeds the metadata size limit.")


def _zip_plan(archive: zipfile.ZipFile, budget: ExtractionBudget, selected: bool = False):
    registry = PathRegistry()
    plan = []
    for info in archive.infolist():
        directory = info.is_dir()
        if info.orig_filename != info.filename:
            raise ArchiveImportError("Archive contains an unsafe filename encoding.")
        key = registry.add(info.filename, directory)
        validate_mode(info.external_attr >> 16, directory)
        if info.external_attr & 0x400:
            raise ArchiveImportError("Archive contains a Windows reparse point.")
        if info.flag_bits & 0x41:
            raise ArchiveImportError("Encrypted archives are not supported.")
        if info.compress_type not in (
            zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED, zipfile.ZIP_BZIP2, zipfile.ZIP_LZMA
        ):
            raise UnsupportedArchiveError("ZIP compression method is not supported.")
        extra = info.extra
        while extra:
            if len(extra) < 4:
                raise ArchiveImportError("ZIP archive contains malformed extra metadata.")
            kind, length = struct.unpack("<HH", extra[:4])
            if len(extra) < length + 4:
                raise ArchiveImportError("ZIP archive contains truncated extra metadata.")
            if kind in (0x000D, 0x756E):
                raise UnsupportedArchiveError("ZIP Unix link metadata is not supported.")
            extra = extra[length + 4:]
        budget.add_entry(info.file_size, include_size=not selected)
        if directory and info.file_size:
            raise ArchiveImportError("Archive directory contains unexpected file data.")
        if not directory:
            plan.append((key, info))
    return plan, {name for name, directory, _ in registry.nodes.values() if directory}


def _rar_callback(budget: ExtractionBudget, selected: bool = False):
    metadata_size = 0

    def inspect_header(info):
        nonlocal metadata_size
        budget.check_time()
        metadata_size += getattr(info, "header_size", 0) or 0
        if metadata_size > MAX_METADATA_BYTES:
            raise ImportLimitError("Archive exceeds the metadata size limit.")
        if (
            (info.type == rarfile.RAR_BLOCK_MAIN and info.flags & rarfile.RAR_MAIN_VOLUME)
            or getattr(info, "main_flags", 0) & rarfile.RAR5_MAIN_FLAG_ISVOL
            or getattr(info, "block_flags", 0) & (
                rarfile.RAR5_BLOCK_FLAG_SPLIT_BEFORE | rarfile.RAR5_BLOCK_FLAG_SPLIT_AFTER
            )
        ):
            raise UnsupportedArchiveError("Multi-volume RAR archives are not supported.")
        if info.type == rarfile.RAR_BLOCK_FILE:
            budget.add_entry(info.file_size, include_size=not selected)
    return inspect_header


def _rar_plan(archive: rarfile.RarFile):
    if archive.needs_password():
        raise ArchiveImportError("Encrypted archives are not supported.")
    registry = PathRegistry()
    plan = []
    for info in archive.infolist():
        if info.is_symlink() or info.file_redir is not None:
            raise ArchiveImportError("Archive contains a symlink, hard link, junction or file redirection.")
        directory = info.is_dir()
        if not directory and not info.is_file():
            raise ArchiveImportError("Archive contains an unsupported entry type.")
        key = registry.add(info.filename, directory)
        if info.host_os == rarfile.RAR_OS_UNIX:
            validate_mode(info.mode, directory)
        elif info.mode & 0x400:
            raise ArchiveImportError("Archive contains a Windows reparse point.")
        if directory and info.file_size:
            raise ArchiveImportError("Archive directory contains unexpected file data.")
        if not directory:
            plan.append((key, info))
    return plan, {name for name, directory, _ in registry.nodes.values() if directory}


def _select_plan(plan, directories: set[str], selector: ArchiveSelector | None, budget: ExtractionBudget):
    if selector is None:
        return plan
    mapping = selector([key for key, _ in plan], directories)
    if not set(mapping).issubset(key for key, _ in plan):
        raise ArchiveImportError("Archive selection contains unknown paths.")
    registry = PathRegistry()
    selected = []
    size = 0
    for key, info in plan:
        if key in mapping:
            destination = registry.add(mapping[key], False)
            size += info.file_size
            if size > budget.max_bytes:
                raise ImportLimitError("Selected source files exceed the configured extracted size limit.")
            selected.append((destination, info))
    budget.declared_bytes = size
    return selected


def extract_archive(
    path: Path, kind: str, storage: StorageProvider, prefix: str,
    budget: ExtractionBudget, seven_zip_path: Path | None, written_keys: list[str],
    *, select_files: ArchiveSelector | None = None,
) -> None:
    started = time.monotonic()
    outcome = "failed"
    solid = None
    try:
        if kind == "zip":
            _zip_directory_limits(path, budget.max_files)
            with zipfile.ZipFile(path) as archive:
                plan, directories = _zip_plan(archive, budget, select_files is not None)
                plan = _select_plan(plan, directories, select_files, budget)
                for key, info in plan:
                    with tempfile.TemporaryFile("w+b") as staged:
                        with archive.open(info) as source:
                            budget.copy_member(source, staged, info.file_size)
                        staged.seek(0)
                        saved = storage.save(f"{prefix}/{key}", staged)
                        written_keys.append(saved)
        elif kind == "rar":
            with rarfile.RarFile(path, errors="strict", info_callback=_rar_callback(budget, select_files is not None)) as archive:
                plan, directories = _rar_plan(archive)
                plan = _select_plan(plan, directories, select_files, budget)
                solid = archive.is_solid()
                logger.info("RAR extraction plan: package=%s files=%d solid=%s mode=single_stream", prefix.rsplit("/", 1)[-1], len(plan), solid)
                executable = find_seven_zip(seven_zip_path)
                extract_rar_plan(executable, path, plan, storage, prefix, budget, written_keys, selected=select_files is not None)
        elif kind == "unitypackage":
            if select_files is not None:
                raise UnsupportedArchiveError("Native Unity packages use /api/v1/packages/import. Complete project archives must be ZIP or RAR.")
            extract_unitypackage(
                path, storage, prefix, f"thumbnails/{prefix.rsplit('/', 1)[-1]}",
                budget, written_keys,
            )
        else:
            raise UnsupportedArchiveError("Unsupported archive format.")
        budget.check_time()
        outcome = "completed"
    except ImportTimeoutError:
        outcome = "timed_out"
        raise
    except (rarfile.PasswordRequired, rarfile.RarWrongPassword) as exc:
        raise ArchiveImportError("Encrypted archives are not supported.") from exc
    except (zipfile.BadZipFile, rarfile.Error, EOFError, struct.error, zlib.error, lzma.LZMAError) as exc:
        raise ArchiveImportError("Archive is malformed, truncated or corrupt.") from exc
    except NotImplementedError as exc:
        raise UnsupportedArchiveError("Archive compression method is not supported.") from exc
    finally:
        logger.info("Archive extraction: package=%s format=%s status=%s duration_seconds=%.3f timeout_seconds=%.1f entries=%d extracted_bytes=%d solid=%s",
                    prefix.rsplit("/", 1)[-1], kind, outcome, time.monotonic() - started,
                    max(0, budget.deadline - started), budget.entries, budget.actual_bytes, solid)
