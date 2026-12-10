"""FastAPI application entry point: uvicorn app.main:app."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

import app.models  # Register the existing models without creating any tables.
from app.api.v1.router import api_router
from app.config import settings
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.upload_limits import UploadLimitMiddleware
from app.database import engine
from app.schemas.application import ApplicationInfoResponse
from app.schemas.common import ErrorResponse

logger = logging.getLogger(__name__)

API_PREFIX = "/api/v1"


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info("Starting ARCA Library API.")
    try:
        yield
    finally:
        engine.dispose()
        logger.info("Stopped ARCA Library API.")


def create_app() -> FastAPI:
    configure_logging()
    application = FastAPI(
        title="ARCA Library API",
        version="0.1.0",
        description=(
            "ARCA Library is an intelligent game asset management platform for "
            "game development studios. It provides a foundation for organizing "
            "game assets, preserving package provenance, tracking dependencies, "
            "and integrating assets with Unity projects. "
            "Version 1 exposes health checks, secure package and Unity source project imports, "
            "and project/package status. Package imports support ZIP, RAR and native .unitypackage files."
        ),
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
        responses={500: {"model": ErrorResponse, "description": "Internal server error."}},
    )
    register_error_handlers(application)
    application.add_middleware(
        UploadLimitMiddleware, max_bytes=settings.IMPORT_MAX_UPLOAD_BYTES + 64 * 1024
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.get(
        "/", response_model=ApplicationInfoResponse, tags=["Application"],
        summary="Get application information",
    )
    def get_application_info() -> ApplicationInfoResponse:
        return ApplicationInfoResponse(
            name=application.title,
            version=application.version,
            api_prefix=API_PREFIX,
            docs_url="/docs",
            redoc_url="/redoc",
        )

    application.include_router(api_router, prefix=API_PREFIX)
    return application


app = create_app()
