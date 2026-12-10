"""Provider-independent storage API and local implementation."""

from app.storage.base import StorageProvider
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
from app.storage.factory import create_storage_provider, get_storage_provider
from app.storage.local import LocalStorageProvider

__all__ = [
    "StorageProvider", "LocalStorageProvider", "create_storage_provider",
    "get_storage_provider", "StorageError", "StorageConfigurationError",
    "InvalidStorageKeyError", "StorageFileNotFoundError", "StorageFileExistsError",
    "StorageReadError", "StorageWriteError", "StorageDeleteError",
]
