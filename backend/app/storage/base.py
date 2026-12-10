"""Storage contract shared by local and future object-storage providers."""

import hashlib
from abc import ABC, abstractmethod
from collections.abc import Iterator
from typing import BinaryIO

from app.storage.exceptions import StorageError, StorageReadError

DEFAULT_CHUNK_SIZE = 1024 * 1024


def _validate_chunk_size(chunk_size: int) -> None:
    if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
        raise ValueError("Chunk size must be a positive integer.")


class StorageProvider(ABC):
    """Use relative forward-slash keys; callers own streams returned by open()."""

    @abstractmethod
    def save(
        self, key: str, source: BinaryIO, *, chunk_size: int = DEFAULT_CHUNK_SIZE
    ) -> str:
        """Save from the stream's current position without closing it or overwriting."""

    @abstractmethod
    def open(self, key: str) -> BinaryIO:
        """Return a binary reader; raise StorageFileNotFoundError if absent."""

    def stream(self, key: str, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> Iterator[bytes]:
        """Yield bounded chunks; close the iterator if consumption stops early."""
        _validate_chunk_size(chunk_size)
        try:
            with self.open(key) as source:
                while chunk := source.read(chunk_size):
                    yield chunk
        except StorageError:
            raise
        except OSError as exc:
            raise StorageReadError("Unable to stream the file.") from exc

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Return whether a regular file exists at the key."""

    @abstractmethod
    def get_size(self, key: str) -> int:
        """Return the file size in bytes."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete a file; raise StorageFileNotFoundError if absent."""

    def calculate_sha256(self, key: str, *, chunk_size: int = DEFAULT_CHUNK_SIZE) -> str:
        """Hash file contents incrementally without loading the file into memory."""
        digest = hashlib.sha256()
        for chunk in self.stream(key, chunk_size=chunk_size):
            digest.update(chunk)
        return digest.hexdigest()
