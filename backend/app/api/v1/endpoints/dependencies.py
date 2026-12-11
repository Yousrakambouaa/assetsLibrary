"""Dependency coverage, reference pages, bounded graphs and reconciliation."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.uploads import import_error_response
from app.config import settings
from app.database import get_db
from app.schemas.common import ErrorResponse
from app.schemas.dependencies import COVERAGE_NOTE, DependencyGraph, DependencyPage, DependencyResolutionResponse
from app.services.dependencies.graph import dependency_graph, reference_page
from app.services.dependencies.resolver import resolve_package
from app.services.importer.exceptions import ArchiveImportError
from app.storage import StorageProvider, get_storage_provider

router = APIRouter(tags=["Dependencies"])
Database = Annotated[Session, Depends(get_db)]
Storage = Annotated[StorageProvider, Depends(get_storage_provider)]
READ_ERRORS = {404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}}


def _page(asset_id, session, offset, limit, *, reverse=False):
    try:
        result = reference_page(session, asset_id, offset, limit, reverse=reverse)
        if result is None:
            raise HTTPException(404, "Asset not found.")
        return result
    except SQLAlchemyError:
        raise HTTPException(503, "Dependency database is unavailable.") from None


@router.get("/assets/{asset_id}/dependencies", response_model=DependencyPage, responses=READ_ERRORS,
            summary="List direct serialized GUID references", description=COVERAGE_NOTE)
def get_dependencies(asset_id: UUID, session: Database, offset: Annotated[int, Query(ge=0)] = 0,
                     limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return _page(asset_id, session, offset, limit)


@router.get("/assets/{asset_id}/dependents", response_model=DependencyPage, responses=READ_ERRORS,
            summary="List assets with resolved references to this asset",
            description="Reverse lookup uses resolved target IDs. Ambiguous references are not assigned to candidate assets. " + COVERAGE_NOTE)
def get_dependents(asset_id: UUID, session: Database, offset: Annotated[int, Query(ge=0)] = 0,
                   limit: Annotated[int, Query(ge=1, le=100)] = 20):
    return _page(asset_id, session, offset, limit, reverse=True)


def _graph(asset_id, session, max_depth, max_nodes):
    depth = settings.DEPENDENCY_MAX_DEPTH if max_depth is None else max_depth
    nodes = settings.DEPENDENCY_MAX_NODES if max_nodes is None else max_nodes
    if depth > settings.DEPENDENCY_MAX_DEPTH or nodes > settings.DEPENDENCY_MAX_NODES:
        raise HTTPException(422, "Requested traversal exceeds configured dependency limits.")
    try:
        result = dependency_graph(session, asset_id, max_depth=depth, max_nodes=nodes,
                                  max_edges=settings.DEPENDENCY_MAX_EDGES)
        if result is None:
            raise HTTPException(404, "Asset not found.")
        return result
    except SQLAlchemyError:
        raise HTTPException(503, "Dependency database is unavailable.") from None


@router.get("/assets/{asset_id}/dependencies/recursive", response_model=DependencyGraph, responses=READ_ERRORS,
            summary="Traverse direct and indirect dependencies",
            description="Breadth-first traversal returns unique nodes, edges, unresolved placeholders, cycle sets and explicit truncation flags. Query limits can lower configured limits. " + COVERAGE_NOTE)
def get_recursive_dependencies(asset_id: UUID, session: Database,
                               max_depth: Annotated[int | None, Query(ge=0)] = None,
                               max_nodes: Annotated[int | None, Query(ge=1)] = None):
    return _graph(asset_id, session, max_depth, max_nodes)


@router.get("/assets/{asset_id}/dependency-graph", response_model=DependencyGraph, responses=READ_ERRORS,
            summary="Get a bounded dependency graph for visualization",
            description="Same traversal as dependencies/recursive. Every edge has source/target node IDs; unresolved and built-in references have placeholder nodes. Cycles describe strongly connected asset sets. " + COVERAGE_NOTE)
def get_dependency_graph(asset_id: UUID, session: Database,
                         max_depth: Annotated[int | None, Query(ge=0)] = None,
                         max_nodes: Annotated[int | None, Query(ge=1)] = None):
    return _graph(asset_id, session, max_depth, max_nodes)


@router.post("/packages/{package_id}/resolve-dependencies", response_model=DependencyResolutionResponse,
             responses={**READ_ERRORS, 409: {"model": ErrorResponse}},
             summary="Extract and reconcile package dependencies",
             description="Rescan registered asset/sidecar references without rehashing. Resolve by unique package, then source project, then global GUID match. Reconcile affected GUIDs across existing references without scanning other package files. Reindex first to register new files or refreshed identity GUIDs. Concurrent dependency writes return 409; failures roll back. " + COVERAGE_NOTE)
def reconcile_package_dependencies(package_id: UUID, session: Database, storage: Storage):
    try:
        return DependencyResolutionResponse.model_validate(resolve_package(session, package_id, storage))
    except ArchiveImportError as exc:
        return import_error_response(exc)
