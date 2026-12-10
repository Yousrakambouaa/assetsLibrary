"""Select providers here so business logic depends only on StorageProvider."""

from functools import lru_cache
from pathlib import Path

from app.storage.base import StorageProvider
from app.storage.exceptions import StorageConfigurationError
from app.storage.local import LocalStorageProvider


def create_storage_provider(provider: str, root: str | Path) -> StorageProvider:
    if provider == "local":
        return LocalStorageProvider(root)
    raise StorageConfigurationError("Unsupported storage provider.")


@lru_cache(maxsize=1)
def get_storage_provider() -> StorageProvider:
    """Lazily initialize the configured provider on first use."""
    from app.config import settings

    return create_storage_provider(settings.STORAGE_PROVIDER, settings.STORAGE_ROOT)
