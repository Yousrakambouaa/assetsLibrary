"""Add reusable asset discovery records.

Revision ID: 943f04d218aa
Revises: 5ac701c9d836
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "943f04d218aa"
down_revision = "5ac701c9d836"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "asset_discovery",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("entry_id", sa.Uuid(), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("package_id", sa.Uuid(), sa.ForeignKey("packages.id", ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("kind", sa.String(50), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("confidence", sa.String(16), nullable=False),
        sa.Column("evidence", postgresql.JSONB(), nullable=False),
        sa.Column("manual_override", postgresql.JSONB(), nullable=True),
    )
    op.create_index("ix_asset_discovery_package_id", "asset_discovery", ["package_id"])


def downgrade() -> None:
    op.drop_table("asset_discovery")
