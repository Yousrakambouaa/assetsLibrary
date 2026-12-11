"""Serialize GUID registration and reconciliation in PostgreSQL transactions."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.services.dependencies.exceptions import DependencyConflictError


def lock_resolution_writes(session: Session) -> None:
    # Row locks still protect each package. This nonblocking transaction lock
    # prevents two packages from independently resolving an incomplete snapshot
    # while they register the same GUID. It is released by commit or rollback.
    if session.get_bind().dialect.name == "postgresql":
        if not session.scalar(select(func.pg_try_advisory_xact_lock(1095910209, 10))):
            raise DependencyConflictError(
                "Another package is updating Unity dependencies. Retry after it finishes."
            )
