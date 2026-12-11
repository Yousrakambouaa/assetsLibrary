"""Path, member-type, metadata and running extraction limits."""

import stat
import time
import unicodedata
from dataclasses import dataclass
from typing import BinaryIO

from app.services.importer.exceptions import ArchiveImportError, ImportLimitError, ImportTimeoutError
from app.storage.exceptions import InvalidStorageKeyError
from app.storage.keys import validate_storage_key

CHUNK_SIZE = 1024 * 1024
MAX_METADATA_BYTES = 16 * 1024 * 1024


def validate_path(name: str) -> str:
    try:
        parts = validate_storage_key(name)
        if len(parts) > 64 or len(name.encode("utf-8")) > 1024:
            raise InvalidStorageKeyError("Path is too long.")
        if any(len(part.encode("utf-16-le")) // 2 > 255 for part in parts):
            raise InvalidStorageKeyError("Filename is too long.")
    except (InvalidStorageKeyError, UnicodeError) as exc:
        raise ArchiveImportError("Archive contains an unsafe or unsupported filename.") from exc
    return name


def validate_upload_filename(filename: str | None) -> str:
    name = validate_path(filename or "")
    if "/" in name:
        raise ArchiveImportError("Upload filename must not contain a directory path.")
    return name


def validate_mode(mode: int, is_directory: bool) -> None:
    file_type = stat.S_IFMT(mode)
    if file_type not in (0, stat.S_IFDIR if is_directory else stat.S_IFREG):
        raise ArchiveImportError("Archive contains a link or unsupported special file.")


class PathRegistry:
    def __init__(self):
        self.nodes: dict[str, tuple[str, bool, bool]] = {}

    def add(self, name: str, directory: bool) -> str:
        key = validate_path(name.removesuffix("/") if directory else name)
        parts = key.split("/")
        for index in range(1, len(parts) + 1):
            prefix = "/".join(parts[:index])
            folded = unicodedata.normalize("NFC", prefix).casefold()
            leaf = index == len(parts)
            is_dir = not leaf or directory
            existing = self.nodes.get(folded)
            if existing:
                spelling, was_dir, explicit = existing
                if spelling != prefix or not was_dir or not is_dir or (leaf and explicit):
                    raise ArchiveImportError("Archive contains duplicate, case-conflicting or overlapping paths.")
            self.nodes[folded] = (prefix, is_dir, leaf or bool(existing and existing[2]))
        return key


@dataclass
class ExtractionBudget:
    max_bytes: int
    max_files: int
    deadline: float
    declared_bytes: int = 0
    entries: int = 0
    actual_bytes: int = 0

    def check_time(self) -> None:
        if time.monotonic() > self.deadline:
            raise ImportTimeoutError("Archive processing exceeded its configured time limit.")

    def add_entry(self, size: int, *, include_size: bool = True) -> None:
        self.check_time()
        self.entries += 1
        if include_size:
            self.declared_bytes += size
        if size < 0:
            raise ArchiveImportError("Archive contains an invalid file size.")
        if self.entries > self.max_files:
            raise ImportLimitError("Archive exceeds the configured file count limit.")
        if self.declared_bytes > self.max_bytes:
            raise ImportLimitError("Archive exceeds the configured extracted size limit.")

    def copy_member(self, source: BinaryIO, destination: BinaryIO, expected: int) -> None:
        copied = 0
        while True:
            self.check_time()
            chunk = source.read(min(CHUNK_SIZE, self.max_bytes - self.actual_bytes + 1))
            if not chunk:
                break
            copied += len(chunk)
            self.actual_bytes += len(chunk)
            if self.actual_bytes > self.max_bytes:
                raise ImportLimitError("Archive exceeds the configured extracted size limit.")
            if copied > expected:
                raise ArchiveImportError("Extracted file size does not match archive metadata.")
            destination.write(chunk)
        if copied != expected:
            raise ArchiveImportError("Extracted file size does not match archive metadata.")
