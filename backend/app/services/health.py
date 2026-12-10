"""Translate database probe results into an application health decision."""

import logging

from sqlalchemy.exc import SQLAlchemyError

from app.repositories import health as health_repository

logger = logging.getLogger(__name__)


def is_database_healthy() -> bool:
    try:
        healthy = health_repository.check_database_connection()
    except SQLAlchemyError:
        # Driver errors can contain credentials, hostnames and connection URLs.
        logger.warning("Database health check failed.")
        return False

    if not healthy:
        logger.warning("Database health check returned an unexpected result.")
    return healthy
