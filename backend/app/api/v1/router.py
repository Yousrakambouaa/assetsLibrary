"""Central router for all version 1 endpoints."""

from fastapi import APIRouter

from app.api.v1.endpoints import assets, dependencies, health, packages, projects, search

api_router = APIRouter()
api_router.include_router(health.router, prefix="/health", tags=["Health"])
api_router.include_router(packages.router, prefix="/packages", tags=["Packages"])
api_router.include_router(projects.router, prefix="/projects", tags=["Projects"])
api_router.include_router(search.router)
api_router.include_router(assets.router)
api_router.include_router(dependencies.router)
