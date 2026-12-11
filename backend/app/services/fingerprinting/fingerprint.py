"""Stream actual asset bytes using the shared storage hash utility."""

import re
import time

from app.services.indexing.exceptions import IndexingConflictError
from app.storage import StorageProvider, StorageReadError


def fingerprint_asset(
    storage: StorageProvider, key: str, expected_size: int, *, deadline: float,
) -> str:
    observed = 0

    def check_progress(chunk_bytes: int = 0) -> None:
        nonlocal observed
        if time.monotonic() > deadline:
            raise IndexingConflictError("Fingerprinting exceeded the indexing processing time limit.")
        observed += chunk_bytes
        if observed > expected_size:
            raise IndexingConflictError("Asset content size changed while fingerprinting. Retry with stable storage.")

    check_progress()
    value = storage.calculate_sha256(key, chunk_size=1024 * 1024, progress=check_progress)
    check_progress()
    if observed != expected_size:
        raise IndexingConflictError("Asset content size changed while fingerprinting. Retry with stable storage.")
    if not isinstance(value, str) or not re.fullmatch(r"[0-9a-f]{64}", value):
        raise StorageReadError("Storage returned an invalid SHA-256 fingerprint.")
    return value
