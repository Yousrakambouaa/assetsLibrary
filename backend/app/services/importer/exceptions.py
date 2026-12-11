"""Public, sanitized import errors."""

from uuid import UUID


class ArchiveImportError(Exception):
    status_code = 422

    def __init__(self, message: str, package_id: UUID | None = None):
        super().__init__(message)
        self.message = message
        self.package_id = package_id


class UnsupportedArchiveError(ArchiveImportError):
    status_code = 415


class ImportLimitError(ArchiveImportError):
    status_code = 413


class ImportTimeoutError(ArchiveImportError):
    # This is a server processing budget, not an oversized HTTP request or a
    # timeout while receiving the client's request body.
    status_code = 503


class ExtractionUnavailableError(ArchiveImportError):
    status_code = 503


class ImportInfrastructureError(ArchiveImportError):
    status_code = 503
