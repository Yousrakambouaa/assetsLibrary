"""Indexed assets with extracted Unity GUIDs, sidecar status and importer data."""

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class CategoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    slug: str
    description: str | None
    icon: str | None
    parent_id: UUID | None


class AssetResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    package_id: UUID
    category_id: UUID
    category: CategoryResponse
    name: str
    extension: str
    original_path: str
    storage_key: str
    meta_storage_key: str | None
    file_size: int
    unity_guid: str | None = Field(description="Validated 32-character lowercase Unity GUID extracted from the associated .meta file; null when no reliable GUID is available.")
    sha256: str | None = Field(description="Lowercase 64-character SHA-256 of actual asset bytes, excluding the .meta sidecar. Legacy assets can be null until reindexed; matching hashes do not establish Unity compatibility.")
    metadata: dict[str, Any] = Field(
        validation_alias="asset_metadata",
        description="Asset metadata and user annotations. unity_metadata records GUID/importer extraction. dependency_scan records serialized reference coverage (scanned, partial, malformed, unsupported); legacy assets without this namespace are not_scanned.",
    )
    created_at: datetime
    updated_at: datetime


class AssetListResponse(BaseModel):
    items: list[AssetResponse]
    total: int
    offset: int
    limit: int
