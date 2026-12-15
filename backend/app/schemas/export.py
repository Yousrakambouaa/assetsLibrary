"""Request and response schemas for dependency-aware export preparation."""

from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ExportPlanRequest(BaseModel):
    logical_asset_ids: list[UUID] = Field(default_factory=list, max_length=100)
    asset_ids: list[UUID] = Field(default_factory=list, max_length=100)
    export_format: Literal["zip", "unitypackage", "unity_project"] = "zip"
    target_project_id: UUID | None = None
    target_unity_version: str | None = Field(default=None, max_length=50)
    target_render_pipeline: str | None = Field(default=None, max_length=50)
    allow_new_unity_guid: bool = False

    @model_validator(mode="after")
    def validate_selection(self):
        if not self.logical_asset_ids and not self.asset_ids:
            raise ValueError("Select at least one logical or physical asset.")
        if len(set(self.logical_asset_ids)) != len(self.logical_asset_ids):
            raise ValueError("Logical asset IDs must not be repeated.")
        if len(set(self.asset_ids)) != len(self.asset_ids):
            raise ValueError("Physical asset IDs must not be repeated.")
        if len(self.logical_asset_ids) + len(self.asset_ids) > 100:
            raise ValueError("An export plan may contain at most 100 selected IDs.")
        if self.export_format == "unity_project" and self.target_project_id is None:
            raise ValueError("A connected target project is required for Unity project preparation.")
        if self.export_format != "unity_project" and self.target_project_id is not None:
            raise ValueError("A target project is only valid for Unity project preparation.")
        if self.export_format == "unitypackage" and self.allow_new_unity_guid:
            raise ValueError("Native Unity packages require original metadata; new GUIDs cannot be generated.")
        return self


class ExportPlanResponse(BaseModel):
    plan_id: UUID | None
    plan: dict[str, Any]
