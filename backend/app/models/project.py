"""Archived games and connected Unity projects."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import String, Text, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.integration import IntegrationJob
    from app.models.package import Package


class Project(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "projects"

    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    # For example: archived_game or unity_project.
    project_type: Mapped[str] = mapped_column(String(50))
    local_path: Mapped[str | None] = mapped_column(Text)
    unity_version: Mapped[str | None] = mapped_column(String(50))
    render_pipeline: Mapped[str | None] = mapped_column(String(50))
    installed_packages: Mapped[list[dict[str, Any]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'::jsonb")
    )

    # RESTRICT keeps package provenance and integration history intact.
    packages: Mapped[list[Package]] = relationship(
        back_populates="project", passive_deletes="all"
    )
    integration_jobs: Mapped[list[IntegrationJob]] = relationship(
        back_populates="target_project", passive_deletes="all"
    )
