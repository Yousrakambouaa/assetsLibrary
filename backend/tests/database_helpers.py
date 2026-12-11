"""Disposable SQLite copies of PostgreSQL metadata; never mutate mapped models."""

from sqlalchemy import DefaultClause, JSON, MetaData, text
from sqlalchemy.dialects.postgresql import JSONB

from app.database import Base
import app.models


def create_test_schema(engine):
    metadata = MetaData()
    for table in Base.metadata.sorted_tables:
        table.to_metadata(metadata)
    for table in metadata.tables.values():
        for column in table.columns:
            if isinstance(column.type, JSONB):
                column.type = JSON()
                if column.server_default is not None:
                    value = str(column.server_default.arg).replace("::jsonb", "")
                    column.server_default = DefaultClause(text(value))
    metadata.create_all(engine)
