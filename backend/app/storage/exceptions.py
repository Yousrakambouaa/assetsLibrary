"""Provider-independent storage errors for callers to handle."""


class StorageError(Exception):
    """Base class for storage failures."""


class StorageConfigurationError(StorageError):
    """The configured storage provider or root cannot be used."""


class InvalidStorageKeyError(StorageError, ValueError):
    """A key is not portable, safe, or confined to the storage root."""


class StorageFileNotFoundError(StorageError, FileNotFoundError):
    """No file exists at the requested key."""


class StorageFileExistsError(StorageError, FileExistsError):
    """Saving would replace an existing file."""


class StorageReadError(StorageError):
    """A file could not be read."""


class StorageWriteError(StorageError):
    """A file could not be saved completely."""


class StorageDeleteError(StorageError):
    """A file could not be deleted."""
