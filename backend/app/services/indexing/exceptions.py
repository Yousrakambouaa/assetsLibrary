"""Public indexing failures; never include storage paths or driver messages."""

from app.services.importer.exceptions import ArchiveImportError


class IndexingError(ArchiveImportError):
    status_code = 503


class IndexingConflictError(IndexingError):
    status_code = 409


class PackageNotFoundError(IndexingError):
    status_code = 404
