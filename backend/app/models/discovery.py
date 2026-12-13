"""Derived presentation records. Indexed files remain the source of truth."""
from uuid import UUID

from sqlalchemy import ForeignKey, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as UUIDType
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class AssetDiscovery(Base):
    __tablename__ = "asset_discovery"

    id: Mapped[UUID] = mapped_column(UUIDType(as_uuid=True), primary_key=True)
    entry_id: Mapped[UUID] = mapped_column(
        UUIDType(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), unique=True
    )
    package_id: Mapped[UUID] = mapped_column(
        UUIDType(as_uuid=True), ForeignKey("packages.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(255))
    kind: Mapped[str] = mapped_column(String(50))
    role: Mapped[str] = mapped_column(String(32))
    confidence: Mapped[str] = mapped_column(String(16))
    evidence: Mapped[dict] = mapped_column(JSONB)
    # Reserved for a future editor. Rediscovery writes only computed fields.
    manual_override: Mapped[dict | None] = mapped_column(JSONB)
