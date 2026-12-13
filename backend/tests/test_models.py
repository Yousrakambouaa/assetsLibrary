"""Offline schema checks: no database connection or schema changes required."""

import unittest
import uuid

from sqlalchemy import BigInteger, DateTime, UniqueConstraint, inspect
from sqlalchemy.dialects.postgresql import JSONB, UUID, dialect
from sqlalchemy.orm import configure_mappers
from sqlalchemy.schema import CreateIndex, CreateTable

import app.models as models
from app.database import Base
from app.models import (
    Asset, Category, Collection, Dependency, IntegrationItem, IntegrationJob,
    Package, Project, Tag, Validation,
)


class ModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        configure_mappers()

    def test_all_models_are_exported_and_registered(self):
        expected = {
            "projects", "packages", "categories", "assets", "tags", "asset_tags",
            "dependencies", "validations", "collections", "collection_assets",
            "integration_jobs", "integration_items", "asset_discovery",
        }
        self.assertEqual(set(Base.metadata.tables), expected)
        self.assertEqual(
            {getattr(models, name).__tablename__ for name in models.__all__}, expected
        )

    def test_asset_identity_is_scoped_to_its_package(self):
        table = Asset.__table__
        unique_columns = {
            tuple(column.name for column in constraint.columns)
            for constraint in table.constraints
            if isinstance(constraint, UniqueConstraint)
        }
        self.assertIn(("package_id", "original_path"), unique_columns)
        for name in ("unity_guid", "sha256"):
            self.assertFalse(table.c[name].unique)
            self.assertFalse(any(name in columns for columns in unique_columns))
            indexes = [index for index in table.indexes if name in index.columns.keys()]
            self.assertTrue(indexes)
            self.assertTrue(all(not index.unique for index in indexes))

    def test_required_searches_and_foreign_keys_are_indexed(self):
        for name in ("name", "extension", "unity_guid", "sha256"):
            self.assertTrue(Asset.__table__.c[name].index)
        for table in Base.metadata.tables.values():
            indexed_prefixes = {
                tuple(column.name for column in table.primary_key.columns)[:1]
            }
            indexed_prefixes.update(
                tuple(column.name for column in index.columns)[:1]
                for index in table.indexes
            )
            indexed_prefixes.update(
                tuple(column.name for column in constraint.columns)[:1]
                for constraint in table.constraints if isinstance(constraint, UniqueConstraint)
            )
            for foreign_key in table.foreign_keys:
                with self.subTest(table=table.name, column=foreign_key.parent.name):
                    self.assertIn((foreign_key.parent.name,), indexed_prefixes)

    def test_association_keys_and_deletion_policies(self):
        for name, columns in (
            ("asset_tags", ["asset_id", "tag_id"]),
            ("collection_assets", ["collection_id", "asset_id"]),
        ):
            table = Base.metadata.tables[name]
            self.assertEqual(list(table.primary_key.columns.keys()), columns)
            self.assertTrue(all(key.ondelete == "CASCADE" for key in table.foreign_keys))

        for model, column in (
            (Package, "project_id"), (Asset, "package_id"),
            (IntegrationJob, "target_project_id"),
            (IntegrationItem, "integration_job_id"), (IntegrationItem, "asset_id"),
        ):
            foreign_key = next(iter(model.__table__.c[column].foreign_keys))
            self.assertEqual(foreign_key.ondelete, "RESTRICT")

        for model, relationship_name in (
            (Project, "packages"), (Project, "integration_jobs"), (Package, "assets"),
            (Asset, "integration_items"), (IntegrationJob, "items"),
        ):
            rel = inspect(model).relationships[relationship_name]
            self.assertEqual(rel.passive_deletes, "all")
            self.assertNotIn("delete", rel.cascade)

    def test_postgresql_types_defaults_and_metadata_alias(self):
        for table in Base.metadata.tables.values():
            for column in table.primary_key.columns:
                self.assertIsInstance(column.type, UUID)
            if table.name == "asset_discovery":
                self.assertIsNone(table.c.id.default)  # Discovery derives the ID from its entry.
            elif "id" in table.c:
                first = table.c.id.default.arg(None)
                second = table.c.id.default.arg(None)
                self.assertIsInstance(first, uuid.UUID)
                self.assertEqual(first.version, 4)
                self.assertNotEqual(first, second)
            for column in table.columns:
                if isinstance(column.type, DateTime):
                    self.assertTrue(column.type.timezone)
            if "updated_at" in table.c:
                self.assertIsNotNone(table.c.updated_at.onupdate)

        self.assertIsInstance(Asset.__table__.c.file_size.type, BigInteger)
        for model, column in (
            (Asset, "metadata"), (Project, "installed_packages"),
            (IntegrationJob, "integration_plan"),
        ):
            self.assertIsInstance(model.__table__.c[column].type, JSONB)
        asset = Asset(asset_metadata={"kind": "texture"})
        self.assertEqual(asset.asset_metadata, {"kind": "texture"})
        self.assertIs(Asset.metadata, Base.metadata)

    def test_relationships_and_unresolved_dependencies(self):
        project = Project()
        package = Package(project=project)
        parent = Category()
        category = Category(parent=parent)
        asset = Asset(package=package, category=category)
        target = Asset()
        dependency = Dependency(source_asset=asset, referenced_guid="a" * 32)
        self.assertIsNone(dependency.target_asset)
        self.assertTrue(Dependency.__table__.c.target_asset_id.nullable)
        self.assertTrue(Package.__table__.c.project_id.nullable)
        self.assertTrue(Category.__table__.c.parent_id.nullable)
        dependency.target_asset = target
        tag, collection = Tag(), Collection()
        asset.tags.append(tag)
        collection.assets.append(asset)
        finding = Validation(asset=asset)
        job = IntegrationJob(target_project=project)
        item = IntegrationItem(integration_job=job, asset=asset)
        for member, related in (
            (package, project.packages), (category, parent.children),
            (asset, package.assets), (asset, category.assets), (asset, tag.assets),
            (collection, asset.collections), (dependency, asset.outgoing_dependencies),
            (dependency, target.incoming_dependencies), (finding, asset.validations),
            (job, project.integration_jobs), (item, job.items),
            (item, asset.integration_items),
        ):
            self.assertIn(member, related)

    def test_every_table_and_index_compiles_for_postgresql(self):
        pg = dialect()
        for table in Base.metadata.sorted_tables:
            with self.subTest(table=table.name):
                self.assertTrue(str(CreateTable(table).compile(dialect=pg)))
                for index in table.indexes:
                    self.assertTrue(str(CreateIndex(index).compile(dialect=pg)))


if __name__ == "__main__":
    unittest.main()
