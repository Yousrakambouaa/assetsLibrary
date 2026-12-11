"""Bounded binary duplicate responses with package/project provenance."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

COMPATIBILITY_NOTE = (
    "Matching SHA-256 fingerprints identify identical asset bytes. Unity metadata, "
    "GUIDs and dependencies may differ; integration compatibility is not established."
)


class DuplicateProjectInfo(BaseModel):
    id: UUID
    name: str
    project_type: str


class DuplicatePackageInfo(BaseModel):
    id: UUID
    name: str
    source_type: str
    project: DuplicateProjectInfo | None


class DuplicateAssetInfo(BaseModel):
    id: UUID
    name: str
    package_id: UUID
    package: DuplicatePackageInfo
    original_path: str
    file_size: int
    unity_guid: str | None


class DuplicateGroup(BaseModel):
    sha256: str
    asset_count: int = Field(description="Total assets with this hash, including all packages and projects.")
    assets: list[DuplicateAssetInfo]
    member_offset: int
    member_limit: int
    has_more_members: bool


class DuplicateGroupPage(BaseModel):
    items: list[DuplicateGroup]
    total: int = Field(description="Total number of hash groups containing at least two assets.")
    offset: int
    limit: int
    comparison: Literal["binary_content_only"] = "binary_content_only"
    compatibility_note: str = COMPATIBILITY_NOTE


class AssetDuplicatePage(BaseModel):
    asset_id: UUID
    sha256: str | None
    fingerprint_status: Literal["available", "not_calculated"]
    items: list[DuplicateAssetInfo]
    total: int = Field(description="Number of matching other assets; excludes the requested asset.")
    offset: int
    limit: int
    comparison: Literal["binary_content_only"] = "binary_content_only"
    compatibility_note: str = COMPATIBILITY_NOTE
