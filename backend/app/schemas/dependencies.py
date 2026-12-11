"""Dependency reads and bounded graph responses for future visualization."""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.schemas.duplicates import DuplicatePackageInfo

COVERAGE_NOTE = (
    "Detected serialized GUID references only. Binary Unity assets, runtime-loaded resources, "
    "dynamic C# references and external Unity packages are not fully covered. An empty result "
    "does not establish that an unsupported or unscanned asset has no dependencies."
)


class DependencyCategory(BaseModel):
    id: UUID
    name: str
    slug: str


class DependencyAsset(BaseModel):
    id: UUID
    name: str
    extension: str
    original_path: str
    unity_guid: str | None
    category: DependencyCategory
    package: DuplicatePackageInfo
    scan: dict = Field(description="dependency_scan coverage; legacy assets return not_scanned.")


class DependencyReference(BaseModel):
    id: UUID
    source: DependencyAsset
    target: DependencyAsset | None
    referenced_guid: str
    dependency_type: str
    resolution_status: str


class DependencyPage(BaseModel):
    asset: DependencyAsset
    direction: Literal["dependencies", "dependents"]
    items: list[DependencyReference]
    total: int
    offset: int
    limit: int
    coverage_note: str = COVERAGE_NOTE


class DependencyNode(BaseModel):
    id: str
    kind: Literal["asset", "reference"]
    asset: DependencyAsset | None = None
    referenced_guid: str | None = None
    resolution_status: str | None = None
    depth: int


class DependencyEdge(BaseModel):
    id: str
    source: str
    target: str
    referenced_guid: str
    dependency_type: str
    resolution_status: str
    cyclic: bool = False


class DependencyGraph(BaseModel):
    root_asset_id: UUID
    nodes: list[DependencyNode]
    edges: list[DependencyEdge]
    cycles: list[list[str]] = Field(description="Strongly connected sets of asset node IDs, including self cycles; not all possible cycle paths.")
    cycle_detected: bool
    truncated: bool
    limits_reached: list[str]
    max_depth: int
    max_nodes: int
    max_edges: int
    coverage_note: str = COVERAGE_NOTE


class DependencyResolutionResponse(BaseModel):
    package_id: UUID
    assets: int
    scan_statuses: dict[str, int]
    references: int
    resolution_statuses: dict[str, int]
    reconciled_references: int = Field(description="Changed resolutions across affected GUIDs, including previously indexed packages.")
    coverage_note: str = COVERAGE_NOTE
