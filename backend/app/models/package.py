"""Imported packages retain their source information for asset provenance."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, ForeignKey, Integer, String, Text, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.asset import Asset
    from app.models.project import Project


class Package(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "packages"
    __table_args__ = (
        CheckConstraint("total_assets >= 0", name="ck_packages_total_assets_nonnegative"),
    )

    project_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("projects.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    description: Mapped[str | None] = mapped_column(Text)
    version: Mapped[str | None] = mapped_column(String(100))
    source_type: Mapped[str] = mapped_column(String(50))
    original_filename: Mapped[str | None] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    import_status: Mapped[str] = mapped_column(
        String(50), default="pending", server_default=text("'pending'")
    )
    total_assets: Mapped[int] = mapped_column(
        Integer, default=0, server_default=text("0")
    )

    project: Mapped[Project | None] = relationship(back_populates="packages")
    assets: Mapped[list[Asset]] = relationship(
        back_populates="package", passive_deletes="all"
    )
