"""Allow-listed, read-only local project discovery and file access."""

import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from app.config import Settings
from app.core.filesystem import UnsafeFilesystemPathError, assert_no_links
from app.core.paths import repository_path
from app.services.importer.exceptions import ArchiveImportError
from app.services.importer.validation import ExtractionBudget, PathRegistry
from app.services.unity.metadata import is_source_path
from app.storage.exceptions import InvalidStorageKeyError
from app.storage.keys import validate_storage_key


class LocalImportNotAllowedError(ArchiveImportError):
    status_code = 403


def allowed_source(value: str, settings: Settings) -> Path:
    if not settings.UNITY_IMPORT_ALLOWED_ROOTS:
        raise LocalImportNotAllowedError("Local Unity imports are disabled. Configure UNITY_IMPORT_ALLOWED_ROOTS.")
    path = Path(value)
    if not path.is_absolute() or ".." in path.parts:
        raise LocalImportNotAllowedError("Local project paths must be absolute and inside an allowed import root.")
    path = repository_path(path)
    if not any(path.is_relative_to(root) for root in settings.UNITY_IMPORT_ALLOWED_ROOTS):
        raise LocalImportNotAllowedError("The project path is outside the configured import roots.")
    try:
        for component in path.parts[1:]:
            validate_storage_key(component)
    except InvalidStorageKeyError:
        raise ArchiveImportError("The local project path contains unsafe filename components.") from None
    try:
        assert_no_links(path)
        if not path.is_dir():
            raise ArchiveImportError("The local Unity project directory does not exist.")
    except UnsafeFilesystemPathError:
        raise ArchiveImportError("Unity source paths cannot contain symlinks or junctions.") from None
    except OSError:
        raise ArchiveImportError("The local Unity project directory cannot be read safely.") from None
    return path


def _fingerprint(info: os.stat_result):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink


@dataclass
class LocalProjectFiles:
    root: Path
    files: dict[str, os.stat_result]
    directories: set[str]
    directory_stats: dict[str, os.stat_result]

    def assert_unchanged(self, budget: ExtractionBudget) -> None:
        try:
            for key, expected in {**self.directory_stats, **self.files}.items():
                budget.check_time()
                path = self.root / key
                assert_no_links(path)
                if _fingerprint(path.lstat()) != _fingerprint(expected):
                    raise ArchiveImportError("Unity source files changed during import. Retry with a stable source.")
        except (UnsafeFilesystemPathError, OSError):
            raise ArchiveImportError("Unity source paths changed or became unsafe during import.") from None

    @contextmanager
    def open(self, key: str):
        path = self.root / key
        descriptor = None
        try:
            assert_no_links(path)
            descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0))
            current = os.fstat(descriptor)
            if not stat.S_ISREG(current.st_mode) or current.st_nlink != 1:
                raise ArchiveImportError("Unity source files must be regular files without hard links.")
            if _fingerprint(current) != _fingerprint(self.files[key]):
                raise ArchiveImportError("Unity source files changed during import. Retry with a stable source.")
            assert_no_links(path)
            with os.fdopen(descriptor, "rb") as source:
                descriptor = None
                yield source
                if _fingerprint(os.fstat(source.fileno())) != _fingerprint(self.files[key]):
                    raise ArchiveImportError("Unity source files changed during import. Retry with a stable source.")
            assert_no_links(path)
            if _fingerprint(path.lstat()) != _fingerprint(self.files[key]):
                raise ArchiveImportError("Unity source files changed during import. Retry with a stable source.")
        except UnsafeFilesystemPathError:
            raise ArchiveImportError("Unity source paths cannot contain symlinks or junctions.") from None
        except OSError:
            raise ArchiveImportError("Unity source files cannot be read safely or changed during import.") from None
        finally:
            if descriptor is not None:
                os.close(descriptor)


def scan_project(root: Path, budget: ExtractionBudget) -> LocalProjectFiles:
    registry = PathRegistry()
    files = {}
    directories = set()
    directory_stats = {}

    def walk(directory: Path):
        budget.check_time()
        # Do not follow directory entries; selected source trees are scanned in
        # full before any file is copied. Generated trees are never descended.
        with os.scandir(directory) as entries:
            for entry in entries:
                budget.check_time()
                path = Path(entry.path)
                key = path.relative_to(root).as_posix()
                # Windows DirEntry.stat() reports zero inode/link-count fields;
                # use a complete lstat for identity and hard-link validation.
                info = path.lstat()
                if stat.S_ISLNK(info.st_mode) or (
                    getattr(info, "st_file_attributes", 0)
                    & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
                ):
                    raise ArchiveImportError("Unity source paths cannot contain symlinks or junctions.")
                if directory == root and not is_source_path(key):
                    continue
                is_directory = stat.S_ISDIR(info.st_mode)
                registry.add(key, is_directory)
                budget.add_entry(0 if is_directory else info.st_size)
                if is_directory:
                    directories.add(key)
                    directory_stats[key] = info
                    walk(path)
                elif stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
                    files[key] = info
                else:
                    raise ArchiveImportError("Unity source files must be regular files without hard links.")

    try:
        assert_no_links(root)
        directory_stats[""] = root.lstat()
        walk(root)
    except UnsafeFilesystemPathError:
        raise ArchiveImportError("Unity source paths cannot contain symlinks or junctions.") from None
    except OSError:
        raise ArchiveImportError("The local Unity project cannot be scanned safely.") from None
    return LocalProjectFiles(root, files, directories, directory_stats)
