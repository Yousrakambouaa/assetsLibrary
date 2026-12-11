"""Validated search criteria and bounded global listing/facet contracts."""

import re
from datetime import datetime, timezone
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.duplicates import DuplicatePackageInfo

MetadataStatus = Literal["valid", "missing", "malformed", "unsupported", "not_extracted"]
DependencyStatus = Literal["resolved", "missing", "ambiguous", "builtin", "unresolved", "none"]
SortField = Literal["name", "relevance", "file_size", "created_at", "updated_at"]
SortOrder = Literal["asc", "desc"]


def _clean_text(value: str) -> str:
    if any(ord(char) < 32 or ord(char) == 127 or 0xD800 <= ord(char) <= 0xDFFF for char in value):
        raise ValueError("Control characters and invalid Unicode are not allowed.")
    return value.strip()


class AssetFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    q: str | None = Field(default=None, max_length=256, description="Literal case-insensitive phrase in asset name or original path; whitespace-only means no keyword.")
    category_id: UUID | None = None
    category_slug: str | None = Field(default=None, max_length=255, description="Exact category slug, normalized to lowercase. Combined with category_id using AND.")
    extension: str | None = Field(default=None, max_length=50, description="Exact extension, normalized to lowercase with a leading dot; empty string selects extensionless assets.")
    package_id: UUID | None = None
    project_id: UUID | None = None
    min_file_size: int | None = Field(default=None, ge=0, le=2**63 - 1)
    max_file_size: int | None = Field(default=None, ge=0, le=2**63 - 1)
    unity_guid: str | None = Field(default=None, min_length=32, max_length=32)
    sha256: str | None = Field(default=None, min_length=64, max_length=64)
    metadata_status: MetadataStatus | None = Field(default=None, description="unity_metadata extraction status. not_extracted includes absent or unrecognized legacy status; missing means extraction recorded a missing sidecar.")
    has_duplicates: bool | None = Field(default=None, description="Another library asset has the same non-null SHA-256, regardless of the other search filters. Null hashes have no known duplicates.")
    dependency_status: DependencyStatus | None = Field(default=None, description="At least one outgoing dependency has this status. none means no outgoing rows, not confirmed complete scan coverage.")
    created_from: AwareDatetime | None = Field(default=None, description="Inclusive asset creation lower bound; ISO 8601 timestamp with timezone.")
    created_to: AwareDatetime | None = Field(default=None, description="Inclusive asset creation upper bound; ISO 8601 timestamp with timezone.")
    imported_from: AwareDatetime | None = Field(default=None, description="Inclusive package creation lower bound (import registration time, not completion time).")
    imported_to: AwareDatetime | None = Field(default=None, description="Inclusive package creation upper bound (import registration time, not completion time).")

    @field_validator("q")
    @classmethod
    def normalize_query(cls, value: str | None) -> str | None:
        return (_clean_text(value) or None) if value is not None else None

    @field_validator("category_slug")
    @classmethod
    def normalize_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = _clean_text(value).lower()
        if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value):
            raise ValueError("Category slug must contain lowercase letters, digits and single hyphens.")
        return value

    @field_validator("extension")
    @classmethod
    def normalize_extension(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = _clean_text(value).lower()
        if value == "":
            return value
        if not value.startswith("."):
            value = "." + value
        if len(value) > 50 or len(value) == 1 or any(char in value[1:] for char in ". /\\:*?\"<>|"):
            raise ValueError("Provide one file extension without a path or wildcard.")
        return value

    @field_validator("unity_guid", "sha256")
    @classmethod
    def normalize_hex(cls, value: str | None) -> str | None:
        if value is not None:
            if not re.fullmatch(r"[0-9a-fA-F]+", value):
                raise ValueError("Fingerprint and GUID values must be hexadecimal.")
            return value.lower()
        return None

    @field_validator("created_from", "created_to", "imported_from", "imported_to", mode="before")
    @classmethod
    def require_timestamp(cls, value):
        # Pydantic accepts epoch numbers and dates; the public contract requires
        # an explicit timezone-bearing timestamp, avoiding local-time guesses.
        if isinstance(value, str) and not ("T" in value or "t" in value or " " in value):
            raise ValueError("Use an ISO 8601 timestamp with a timezone.")
        if value is not None and not isinstance(value, (str, datetime)):
            raise ValueError("Use an ISO 8601 timestamp with a timezone.")
        return value

    @field_validator("created_from", "created_to", "imported_from", "imported_to")
    @classmethod
    def utc_dates(cls, value: datetime | None) -> datetime | None:
        return value.astimezone(timezone.utc) if value is not None else None

    @model_validator(mode="after")
    def validate_ranges(self) -> Self:
        for lower, upper in ((self.min_file_size, self.max_file_size), (self.created_from, self.created_to),
                             (self.imported_from, self.imported_to)):
            if lower is not None and upper is not None and lower > upper:
                raise ValueError("Range lower bounds must not exceed upper bounds.")
        return self


class AssetSearchQuery(AssetFilters):
    offset: int = Field(default=0, ge=0, le=1_000_000)
    limit: int = Field(default=20, ge=1, le=100)
    sort: SortField | None = Field(default=None, description="Defaults to relevance with q, otherwise name. Stable path/UUID tie-breakers are always applied.")
    order: SortOrder | None = Field(default=None, description="Defaults to descending for relevance, ascending for other sorts.")

    def ordering(self) -> tuple[SortField, SortOrder]:
        field = self.sort or ("relevance" if self.q else "name")
        return field, self.order or ("desc" if field == "relevance" else "asc")


class AssetFacetQuery(AssetFilters):
    facet_offset: int = Field(default=0, ge=0, le=1_000_000, description="Shared offset within each facet dimension, independently of asset pagination.")
    facet_limit: int = Field(default=100, ge=1, le=100, description="Maximum values per dimension. Ordered by descending matching count, then name/value.")


class SearchCategory(BaseModel):
    id: UUID
    name: str
    slug: str


class AssetSearchItem(BaseModel):
    id: UUID
    name: str
    category_id: UUID
    category: SearchCategory
    extension: str
    original_path: str
    file_size: int
    package_id: UUID
    project_id: UUID | None
    package: DuplicatePackageInfo
    unity_guid: str | None
    sha256: str | None
    metadata_status: MetadataStatus
    has_duplicates: bool
    relevance: int = Field(description="Phrase rank: exact name 60, name prefix 50, name substring 40, exact path 30, path prefix 20, path substring 10; 0 without q.")
    created_at: datetime
    updated_at: datetime
    imported_at: datetime = Field(description="Package creation/import registration time.")


class AssetSearchResponse(BaseModel):
    items: list[AssetSearchItem]
    total: int
    offset: int
    limit: int
    has_more: bool
    next_offset: int | None
    previous_offset: int | None
    sort: SortField
    order: SortOrder


class CategoryFacet(BaseModel):
    id: UUID
    name: str
    slug: str
    count: int


class ExtensionFacet(BaseModel):
    extension: str
    count: int


class NamedFacet(BaseModel):
    id: UUID
    name: str
    count: int


class FacetPage[T](BaseModel):
    items: list[T]
    total: int = Field(description="Number of distinct matching values in this dimension, before facet pagination.")
    offset: int
    limit: int
    has_more: bool


class AssetFacetsResponse(BaseModel):
    total_assets: int
    unassigned_project_assets: int = Field(description="Matching assets whose package has no project; these are excluded from project facet values.")
    categories: FacetPage[CategoryFacet]
    extensions: FacetPage[ExtensionFacet]
    packages: FacetPage[NamedFacet]
    projects: FacetPage[NamedFacet]
    filtering_behavior: Literal["all_active_filters"] = "all_active_filters"
