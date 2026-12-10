"""Integration jobs and per-asset history, protected from cascading deletion."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.asset import Asset
    from app.models.project import Project


class IntegrationJob(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "integration_jobs"

    target_project_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), index=True
    )
    integration_method: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default=text("'pending'")
    )
    integration_plan: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict, server_default=text("'{}'::jsonb")
    )
    error_message: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    target_project: Mapped[Project] = relationship(back_populates="integration_jobs")
    items: Mapped[list[IntegrationItem]] = relationship(
        back_populates="integration_job", passive_deletes="all"
    )


class IntegrationItem(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "integration_items"

    integration_job_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("integration_jobs.id", ondelete="RESTRICT"),
        index=True
    )
    asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="RESTRICT"), index=True
    )
    destination_path: Mapped[str] = mapped_column(Text)
    action: Mapped[str] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default=text("'pending'")
    )
    conflict_type: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)

    integration_job: Mapped[IntegrationJob] = relationship(back_populates="items")
    asset: Mapped[Asset] = relationship(back_populates="integration_items")
