"""Select exactly one Unity project from an already validated archive member list."""

from pathlib import PurePosixPath

from app.services.importer.exceptions import ArchiveImportError
from app.services.unity.metadata import is_source_path


class UnityArchiveSelector:
    def __init__(self):
        self.root = ""
        self.files: set[str] = set()
        self.directories: set[str] = set()

    def __call__(self, files: list[str], directories: set[str]) -> dict[str, str]:
        marker = "ProjectSettings/ProjectVersion.txt"
        candidates = set()
        for key in files:
            if key == marker or key.endswith("/" + marker):
                prefix = key[:-len(marker)]
                if prefix + "Assets" in directories:
                    candidates.add(prefix.removesuffix("/"))
        roots = [root for root in candidates if not any(
            other != root and (other == "" or root.startswith(other + "/"))
            for other in candidates
        )]
        if len(roots) != 1:
            raise ArchiveImportError("Archive must contain exactly one unambiguous Unity source project.")
        self.root = roots[0]
        prefix = self.root + "/" if self.root else ""
        selected = {
            key: key[len(prefix):] for key in files
            if key.startswith(prefix) and is_source_path(key[len(prefix):])
        }
        self.files = set(selected.values())
        self.directories = {
            key[len(prefix):] for key in directories
            if key.startswith(prefix) and is_source_path(key[len(prefix):])
        }
        return selected

    def fallback_name(self, filename: str) -> str:
        return PurePosixPath(self.root).name if self.root else PurePosixPath(filename).stem
