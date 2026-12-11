"""Sanitized dependency failures, compatible with import transaction handling."""

from app.services.indexing.exceptions import IndexingConflictError, IndexingError


class DependencyError(IndexingError):
    pass


class DependencyConflictError(IndexingConflictError):
    pass
