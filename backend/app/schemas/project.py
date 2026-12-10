"""Unity source import and project listing response contracts."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.package import PackageResponse


class LocalProjectImportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    path: str = Field(min_length=1, max_length=4096, description="Absolute project directory inside a configured UNITY_IMPORT_ALLOWED_ROOTS entry.")


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    description: str | None
    project_type: str
    local_path: str | None
    unity_version: str | None
    render_pipeline: str | None
    installed_packages: list[dict[str, Any]]
    created_at: datetime
    updated_at: datetime
    packages: list[PackageResponse]


class ProjectListResponse(BaseModel):
    items: list[ProjectResponse]
    total: int
    offset: int
    limit: int


ProjectTypeFilter = Literal["archived_game", "unity_project"]
