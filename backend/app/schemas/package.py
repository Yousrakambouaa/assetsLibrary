"""Package metadata and pagination contracts; no individual asset indexing."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class PackageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID | None
    name: str
    description: str | None
    version: str | None
    source_type: str
    original_filename: str | None
    storage_key: str
    import_status: str
    total_assets: int
    created_at: datetime
    updated_at: datetime


class PackageListResponse(BaseModel):
    items: list[PackageResponse]
    total: int
    offset: int
    limit: int


class ImportErrorResponse(BaseModel):
    detail: str
    package_id: UUID | None = None
