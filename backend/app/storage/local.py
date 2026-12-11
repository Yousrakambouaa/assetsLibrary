"""Local filesystem storage with confined keys and atomic, exclusive publication."""

import os
import stat
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from app.core.paths import repository_path
from app.core.filesystem import UnsafeFilesystemPathError, assert_no_links
from app.storage.base import DEFAULT_CHUNK_SIZE, StorageProvider, _validate_chunk_size
from app.storage.keys import validate_storage_key
from app.storage.exceptions import (
    InvalidStorageKeyError,
    StorageConfigurationError,
    StorageDeleteError,
    StorageError,
    StorageFileExistsError,
    StorageFileNotFoundError,
    StorageReadError,
    StorageWriteError,
)

STORAGE_DIRECTORIES = ("archives", "packages", "thumbnails", "exports", "temp")


class LocalStorageProvider(StorageProvider):
    """Instantiate on demand; storage directories must be controlled by the server."""

    def __init__(self, root: str | Path):
        self.root = repository_path(root)
        try:
            self._ensure_directory(self.root)
            for name in STORAGE_DIRECTORIES:
                self._ensure_directory(self.root / name)
        except StorageError:
            raise
        except OSError as exc:
            raise StorageConfigurationError("Unable to initialize local storage.") from exc

    @staticmethod
    def _check_no_links(path: Path) -> None:
        try:
            assert_no_links(path)
        except UnsafeFilesystemPathError as exc:
            raise InvalidStorageKeyError("Storage paths cannot contain symbolic links or reparse points.") from exc

    def _ensure_directory(self, path: Path) -> None:
        self._check_no_links(path)
        path.mkdir(parents=True, exist_ok=True)
        self._check_no_links(path)

    def _path(self, key: str) -> Path:
        parts = validate_storage_key(key)
        path = self.root.joinpath(*parts)
        self._check_no_links(path)
        # Defense in depth; keys are never normalized into a different filename.
        if not path.resolve().is_relative_to(self.root):
            raise InvalidStorageKeyError("Storage keys must stay within the storage root.")
        return path

    def save(
        self, key: str, source: BinaryIO, *, chunk_size: int = DEFAULT_CHUNK_SIZE
    ) -> str:
        _validate_chunk_size(chunk_size)
        path = self._path(key)
        temporary: Path | None = None
        try:
            self._ensure_directory(path.parent)
            if path.exists():
                raise StorageFileExistsError("A file already exists at this storage key.")
            try:
                with tempfile.NamedTemporaryFile(
                    mode="wb", prefix=".arca-write-", suffix=".tmp",
                    dir=path.parent, delete=False,
                ) as destination:
                    temporary = Path(destination.name)
                    while True:
                        chunk = source.read(chunk_size)
                        if not isinstance(chunk, bytes):
                            raise StorageWriteError("The source must be a binary stream.")
                        if not chunk:
                            break
                        destination.write(chunk)
                    destination.flush()
                    os.fsync(destination.fileno())

                # Recheck after reading an arbitrary caller-supplied stream.
                path = self._path(key)
                # An exclusive hard link publishes complete data atomically.
                # Unlike replace()/POSIX rename(), this cannot overwrite a file,
                # including a file published by a concurrent writer.
                path.hardlink_to(temporary)
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        except StorageError:
            raise
        except FileExistsError as exc:
            raise StorageFileExistsError("A file already exists at this storage key.") from exc
        except Exception as exc:
            raise StorageWriteError("Unable to save the file.") from exc
        return key

    def open(self, key: str) -> BinaryIO:
        path = self._path(key)
        descriptor: int | None = None
        try:
            descriptor = os.open(
                path, os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
            )
            self._check_no_links(path)
            if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                raise InvalidStorageKeyError("The storage key must identify a regular file.")
            source = os.fdopen(descriptor, "rb")
            descriptor = None  # The returned stream now owns the descriptor.
            return source
        except StorageError:
            raise
        except FileNotFoundError as exc:
            raise StorageFileNotFoundError("No file exists at this storage key.") from exc
        except OSError as exc:
            raise StorageReadError("Unable to open the file.") from exc
        finally:
            if descriptor is not None:
                os.close(descriptor)

    def exists(self, key: str) -> bool:
        path = self._path(key)
        try:
            return stat.S_ISREG(path.lstat().st_mode)
        except FileNotFoundError:
            return False
        except OSError as exc:
            raise StorageReadError("Unable to check the file.") from exc

    def list_files(self, prefix: str) -> Iterator[str]:
        path = self._path(prefix)

        def walk(directory: Path) -> Iterator[str]:
            self._check_no_links(directory)
            with os.scandir(directory) as entries:
                for entry in entries:
                    child = Path(entry.path)
                    key = child.relative_to(self.root).as_posix()
                    self._path(key)  # Validate every name and reject reparse points.
                    info = child.lstat()
                    if stat.S_ISDIR(info.st_mode):
                        yield from walk(child)
                    elif stat.S_ISREG(info.st_mode):
                        if child.name.startswith(".arca-write-") and child.suffix == ".tmp":
                            raise StorageReadError("Storage contains an incomplete write.")
                        yield key
                    else:
                        raise InvalidStorageKeyError("Storage contains a nonregular file.")

        try:
            try:
                info = path.lstat()
            except FileNotFoundError:
                return
            if not stat.S_ISDIR(info.st_mode):
                raise InvalidStorageKeyError("The listing prefix must identify a directory.")
            yield from walk(path)
        except StorageError:
            raise
        except OSError as exc:
            raise StorageReadError("Unable to list storage files safely.") from exc

    def get_size(self, key: str) -> int:
        with self.open(key) as source:
            return os.fstat(source.fileno()).st_size

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            if not stat.S_ISREG(path.lstat().st_mode):
                raise InvalidStorageKeyError("The storage key must identify a regular file.")
            path.unlink()
        except StorageError:
            raise
        except FileNotFoundError as exc:
            raise StorageFileNotFoundError("No file exists at this storage key.") from exc
        except OSError as exc:
            raise StorageDeleteError("Unable to delete the file.") from exc
