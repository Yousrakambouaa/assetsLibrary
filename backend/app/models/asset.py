"""Imported files, including Unity metadata and package-relative provenance."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import BigInteger, CheckConstraint, ForeignKey, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._mixins import TimestampMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.category import Category
    from app.models.collection import Collection
    from app.models.dependency import Dependency
    from app.models.integration import IntegrationItem
    from app.models.package import Package
    from app.models.tag import Tag
    from app.models.validation import Validation


class Asset(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "assets"
    __table_args__ = (
        UniqueConstraint("package_id", "original_path", name="uq_assets_package_original_path"),
        CheckConstraint("file_size >= 0", name="ck_assets_file_size_nonnegative"),
    )

    package_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("packages.id", ondelete="RESTRICT"), index=True
    )
    category_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("categories.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(255), index=True)
    extension: Mapped[str] = mapped_column(String(50), index=True)
    original_path: Mapped[str] = mapped_column(Text)
    storage_key: Mapped[str] = mapped_column(Text)
    meta_storage_key: Mapped[str | None] = mapped_column(Text)
    unity_guid: Mapped[str | None] = mapped_column(String(32), index=True)
    file_size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    asset_metadata: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, default=dict, server_default=text("'{}'::jsonb")
    )

    package: Mapped[Package] = relationship(back_populates="assets")
    category: Mapped[Category] = relationship(back_populates="assets")
    tags: Mapped[list[Tag]] = relationship(
        secondary="asset_tags", back_populates="assets", passive_deletes=True
    )
    collections: Mapped[list[Collection]] = relationship(
        secondary="collection_assets", back_populates="assets", passive_deletes=True
    )
    outgoing_dependencies: Mapped[list[Dependency]] = relationship(
        back_populates="source_asset", foreign_keys="Dependency.source_asset_id",
        cascade="all, delete-orphan", passive_deletes=True
    )
    incoming_dependencies: Mapped[list[Dependency]] = relationship(
        back_populates="target_asset", foreign_keys="Dependency.target_asset_id",
        passive_deletes="all"
    )
    validations: Mapped[list[Validation]] = relationship(
        back_populates="asset", cascade="all, delete-orphan", passive_deletes=True
    )
    integration_items: Mapped[list[IntegrationItem]] = relationship(
        back_populates="asset", passive_deletes="all"
    )
