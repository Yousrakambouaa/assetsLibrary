"""Sanitized responses for unexpected application errors."""

import logging

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint

from app.schemas.common import ErrorResponse

logger = logging.getLogger(__name__)


async def handle_unexpected_error(_request: Request, exc: Exception) -> JSONResponse:
    # Log the exception type only: its message/traceback may contain secrets.
    logger.error("Unhandled application error (%s).", type(exc).__name__)
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=ErrorResponse(detail="An unexpected error occurred.").model_dump(),
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.middleware("http")
    async def handle_errors(
        request: Request, call_next: RequestResponseEndpoint
    ) -> Response:
        try:
            return await call_next(request)
        except Exception as exc:
            # Handle before Starlette re-raises errors to the server's logger.
            return await handle_unexpected_error(request, exc)
