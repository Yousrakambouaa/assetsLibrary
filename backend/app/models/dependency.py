"""Unity GUID references, including references not resolved to an asset yet."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, String, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models._mixins import UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.asset import Asset


class Dependency(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "dependencies"

    source_asset_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="CASCADE"), index=True
    )
    target_asset_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("assets.id", ondelete="SET NULL"), index=True
    )
    referenced_guid: Mapped[str] = mapped_column(String(32), index=True)
    dependency_type: Mapped[str] = mapped_column(String(50))
    resolution_status: Mapped[str] = mapped_column(
        String(50), default="unresolved", server_default=text("'unresolved'")
    )

    source_asset: Mapped[Asset] = relationship(
        back_populates="outgoing_dependencies", foreign_keys=[source_asset_id]
    )
    target_asset: Mapped[Asset | None] = relationship(
        back_populates="incoming_dependencies", foreign_keys=[target_asset_id]
    )
