"""Idempotent category seeding using the existing unique slug constraint."""

from uuid import NAMESPACE_URL, uuid5

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from app.models import Category
from app.services.indexing.registry import ClassificationRegistry, registry


def seed_categories(session: Session, rules: ClassificationRegistry = registry) -> dict[str, Category]:
    dialect = session.get_bind().dialect.name
    insert = postgres_insert if dialect == "postgresql" else sqlite_insert if dialect == "sqlite" else None
    if insert is None:
        raise RuntimeError("Category seeding requires PostgreSQL (or SQLite for tests).")
    definitions = sorted(rules.categories.values(), key=lambda category: category.slug)
    session.execute(insert(Category).values([
        {"id": uuid5(NAMESPACE_URL, f"arca-library/category/{category.slug}"),
         "slug": category.slug, "name": category.name}
        for category in definitions
    ]).on_conflict_do_nothing(index_elements=[Category.slug]))
    return {category.slug: category for category in session.scalars(
        select(Category).where(Category.slug.in_([category.slug for category in definitions]))
    )}
