"""Portable storage-key validation shared by providers and archive importers."""

from app.storage.exceptions import InvalidStorageKeyError

_RESERVED = {"CON", "PRN", "AUX", "NUL", "CONIN$", "CONOUT$", "CLOCK$"} | {
    f"{prefix}{number}"
    for prefix in ("COM", "LPT") for number in "123456789\u00b9\u00b2\u00b3"
}


def validate_storage_key(key: str) -> tuple[str, ...]:
    if not isinstance(key, str) or not key:
        raise InvalidStorageKeyError("Storage keys must be nonempty relative paths.")
    parts = key.split("/")
    for part in parts:
        if (
            part in ("", ".", "..")
            or any(c in '<>:"\\|?*' or ord(c) < 32 or ord(c) == 127 for c in part)
            or part.endswith((".", " "))
            or part.split(".", 1)[0].rstrip(" ").upper() in _RESERVED
        ):
            raise InvalidStorageKeyError("Storage keys must be portable relative paths without traversal.")
    return tuple(parts)
