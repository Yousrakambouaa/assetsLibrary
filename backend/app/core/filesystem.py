"""Shared checks for source paths and local storage paths."""

import stat
from pathlib import Path


class UnsafeFilesystemPathError(ValueError):
    pass


def assert_no_links(path: Path) -> None:
    for component in reversed((path, *path.parents)):
        try:
            info = component.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or (
            getattr(info, "st_file_attributes", 0)
            & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)
        ):
            raise UnsafeFilesystemPathError("Symbolic links and reparse points are not allowed.")
