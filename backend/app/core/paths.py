"""Repository-relative configuration paths, independent of the working directory."""

import os
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]


def repository_path(value: str | Path) -> Path:
    """Make paths absolute without following symlinks before safety checks."""
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = REPOSITORY_ROOT / path
    return Path(os.path.abspath(path))
