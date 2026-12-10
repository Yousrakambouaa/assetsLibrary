"""Archive detection uses magic bytes and requires a matching filename suffix."""

from pathlib import Path
from typing import Literal

from app.services.importer.exceptions import UnsupportedArchiveError

ArchiveType = Literal["zip", "rar", "unitypackage"]


def detect_archive(path: Path, filename: str) -> ArchiveType:
    with path.open("rb") as source:
        signature = source.read(8)
    if signature.startswith((b"PK\x03\x04", b"PK\x05\x06")):
        kind = "zip"
    elif signature.startswith((b"Rar!\x1a\x07\x00", b"Rar!\x1a\x07\x01\x00")):
        kind = "rar"
    elif signature.startswith(b"\x1f\x8b"):
        kind = "unitypackage"  # The importer additionally validates tar and GUID records.
    else:
        raise UnsupportedArchiveError("Only ZIP, RAR and UNITYPACKAGE archives with valid signatures are supported.")
    if Path(filename).suffix.lower() != f".{kind}":
        raise UnsupportedArchiveError("Archive filename extension does not match its signature.")
    return kind
