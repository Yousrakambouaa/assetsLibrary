"""Classification, storage inventory, atomic reindexing, API and concurrency checks."""

import io
import hashlib
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.database import SessionLocal, engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Category, Collection, Package, Project, Tag
from app.services.importer.exceptions import ArchiveImportError
from app.services.importer.orchestrator import import_archive
from app.services.importer.extraction import find_seven_zip
from app.services.importer.exceptions import ExtractionUnavailableError
from app.services.indexing.categories import seed_categories
from app.services.indexing.exceptions import IndexingConflictError, IndexingError, PackageNotFoundError
from app.services.indexing.indexer import index_in_transaction, index_package
from app.services.indexing.registry import CategoryDefinition, ClassificationRegistry, DEFAULT_CATEGORIES, registry
from app.services.unity.importer import import_archived_project, import_local_project
from app.storage import InvalidStorageKeyError, LocalStorageProvider, StorageReadError, get_storage_provider
from app.storage.base import StorageProvider
from test_importer import ImportFixture, make_zip
from test_unity_import import project_files, stored_rar_project, zip_project
from test_unitypackage import record, unitypackage


class ClassificationTests(unittest.TestCase):
    def test_all_fifteen_categories_and_extensions_are_case_insensitive(self):
        examples = {
            "scripts": "Player.CS", "3d-models": "Hero.FBX",
            "textures-images": "Image.PNG", "audio": "Voice.WAV",
            "animations": "Walk.ANIM", "materials": "Surface.MAT",
            "prefabs": "Enemy.PREFAB", "scenes": "Game.UNITY", "shaders": "Effect.SHADERGRAPH",
            "fonts": "Face.OTF", "unity-data": "Settings.ASSET", "ui": "Menu.UXML",
            "documentation": "ReadMe.MD", "configuration": "manifest.JSON", "other": "unknown.xyz",
        }
        self.assertEqual(set(registry.categories), set(examples))
        for expected, filename in examples.items():
            with self.subTest(filename=filename):
                self.assertEqual(registry.classify(filename)[0], expected)
                self.assertEqual(registry.classify(filename)[1], Path(filename).suffix.lower())
        for definition in DEFAULT_CATEGORIES:
            for extension in definition.extensions:
                self.assertEqual(registry.classify("file" + extension.upper())[0], definition.slug)

    def test_unknown_extensions_extensionless_files_and_dotfiles(self):
        for filename in ("README", ".gitignore", "unknown.custom"):
            self.assertEqual(registry.classify(filename)[0], "other")
        self.assertEqual(registry.classify("README")[1], "")
        self.assertEqual(registry.classify(".editorconfig"), ("configuration", ".editorconfig"))

    def test_registry_is_extensible_and_rejects_ambiguous_rules(self):
        rules = ClassificationRegistry()
        rules.register(CategoryDefinition("custom", "Custom Resources", (".SPECIAL",)))
        self.assertEqual(rules.classify("asset.Special"), ("custom", ".special"))
        for definition in (
            CategoryDefinition("scripts", "Duplicate", (".new",)),
            CategoryDefinition("custom2", "Ambiguous", (".CS",)),
            CategoryDefinition("meta", "Sidecars", (".META",)),
        ):
            with self.assertRaises(ValueError):
                rules.register(definition)


class IndexingTests(ImportFixture):
    def asset_rows(self, package_id):
        return self.session.scalars(select(Asset).where(Asset.package_id == package_id).order_by(Asset.original_path)).all()

    def completed_package(self):
        package = Package(id=uuid4(), name="Previously Imported", source_type="zip", storage_key="archives/previous.zip", import_status="completed", total_assets=0)
        self.session.add(package)
        self.session.commit()
        return package

    def save_resource(self, package, path, content=b"file"):
        return self.storage.save(f"packages/{package.id}/{path}", io.BytesIO(content))

    def test_categories_seed_automatically_idempotently_preserving_existing_edits(self):
        category = Category(name="Studio Script Label", slug="scripts", icon="studio")
        self.session.add(category)
        self.session.commit()
        category_id = category.id
        first = seed_categories(self.session)
        self.session.commit()
        second = seed_categories(self.session)
        self.session.commit()
        self.assertEqual(len(first), 15)
        self.assertEqual({slug: item.id for slug, item in first.items()}, {slug: item.id for slug, item in second.items()})
        self.assertEqual(second["scripts"].id, category_id)
        self.assertEqual(second["scripts"].name, "Studio Script Label")
        self.assertEqual(second["scripts"].icon, "studio")
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Category)), 15)

    def test_automatic_import_populates_fields_and_skips_all_meta_and_directories(self):
        files = {
            "Nested/Textures/\u00e9t\u00e9.PNG": b"binary\x00\xff", "Nested/Textures/\u00e9t\u00e9.PNG.meta": b"guid: not parsed",
            "Code/Player.CS": b"script", "Code/Player.CS.META": b"sidecar",
            "EmptyFolder.meta": b"folderAsset: yes", "orphan.META": b"orphan",
            ".meta": b"sidecar only", "NoExtension": b"readme", "unknown.thing": b"other",
        }
        package = self.run_import(make_zip(files.items()))
        assets = self.asset_rows(package.id)
        self.assertEqual(package.total_assets, 4)
        self.assertEqual(len(assets), 4)
        image = next(asset for asset in assets if asset.extension == ".png")
        self.assertEqual(image.name, "\u00e9t\u00e9.PNG")
        self.assertEqual(image.original_path, "Nested/Textures/\u00e9t\u00e9.PNG")
        self.assertEqual(image.storage_key, f"packages/{package.id}/{image.original_path}")
        self.assertEqual(image.meta_storage_key, image.storage_key + ".meta")
        self.assertEqual(image.file_size, len(files[image.original_path]))
        self.assertEqual(image.category.slug, "textures-images")
        self.assertEqual(image.asset_metadata["unity_metadata"]["status"], "malformed")
        self.assertIsNone(image.unity_guid)
        self.assertEqual(image.sha256, hashlib.sha256(files[image.original_path]).hexdigest())
        script = next(asset for asset in assets if asset.extension == ".cs")
        self.assertTrue(script.meta_storage_key.endswith(".CS.META"))
        self.assertEqual(script.category.slug, "scripts")
        self.assertTrue(self.storage.exists(f"packages/{package.id}/EmptyFolder.meta"))

    def test_empty_and_sidecar_only_packages_have_zero_assets(self):
        for files in ([], [("folder.meta", b"folder")]):
            package = self.run_import(make_zip(files))
            self.assertEqual(package.total_assets, 0)
            self.assertEqual(self.asset_rows(package.id), [])

    def test_previously_imported_package_indexes_without_an_archive(self):
        package = self.completed_package()
        self.save_resource(package, "Assets/Old.prefab")
        result = index_package(self.session, package.id, self.storage)
        self.assertEqual(result.total_assets, 1)
        self.assertEqual(self.asset_rows(package.id)[0].category.slug, "prefabs")

    def test_reindex_preserves_ids_created_times_custom_metadata_and_relationships(self):
        package = self.run_import(make_zip([("image.png", b"data"), ("image.png.meta", b"guid: " + b"a" * 32)]))
        asset = self.asset_rows(package.id)[0]
        asset.asset_metadata = {**asset.asset_metadata, "studio": "keep me"}
        asset.unity_guid = "a" * 32
        asset.sha256 = hashlib.sha256(b"data").hexdigest()
        tag = Tag(name="Important", slug="important")
        collection = Collection(name="Favorites")
        asset.tags.append(tag)
        collection.assets.append(asset)
        self.session.add(collection)
        self.session.commit()
        identity = asset.id, asset.created_at, asset.updated_at
        result = index_package(self.session, package.id, self.storage)
        refreshed = self.asset_rows(package.id)[0]
        self.assertEqual(result.total_assets, 1)
        self.assertEqual((refreshed.id, refreshed.created_at, refreshed.updated_at), identity)
        self.assertEqual(refreshed.asset_metadata["studio"], "keep me")
        self.assertEqual(refreshed.asset_metadata["unity_metadata"]["status"], "valid")
        self.assertEqual(refreshed.unity_guid, "a" * 32)
        self.assertEqual(refreshed.sha256, hashlib.sha256(b"data").hexdigest())
        self.assertEqual(refreshed.tags[0].id, tag.id)
        self.assertEqual(refreshed.collections[0].id, collection.id)

    def test_reindex_adds_new_assets_updates_basic_facts_and_refreshes_meta_association(self):
        package = self.run_import(make_zip([("image.PNG", b"old")]))
        original = self.asset_rows(package.id)[0]
        asset_id = original.id
        self.storage.delete(original.storage_key)
        self.storage.save(original.storage_key, io.BytesIO(b"changed file size"))
        sidecar = self.save_resource(package, "image.PNG.meta", b"meta")
        self.save_resource(package, "script.cs", b"script")
        result = index_package(self.session, package.id, self.storage)
        self.assertEqual(result.total_assets, 2)
        original = self.session.get(Asset, asset_id)
        self.assertEqual(original.file_size, len(b"changed file size"))
        self.assertEqual(original.meta_storage_key, sidecar)
        self.storage.delete(sidecar)
        index_package(self.session, package.id, self.storage)
        self.assertIsNone(self.session.get(Asset, asset_id).meta_storage_key)

    def test_missing_indexed_files_are_a_conflict_without_history_loss(self):
        package = self.run_import(make_zip([("one.txt", b"a"), ("two.txt", b"b")]))
        original_ids = [asset.id for asset in self.asset_rows(package.id)]
        self.storage.delete(f"packages/{package.id}/one.txt")
        self.save_resource(package, "new.txt")
        with self.assertRaises(IndexingConflictError):
            index_package(self.session, package.id, self.storage)
        self.assertEqual([asset.id for asset in self.asset_rows(package.id)], original_ids)
        self.assertEqual(self.session.get(Package, package.id).total_assets, 2)

    def test_failed_reindex_rolls_back_even_flushed_asset_changes(self):
        package = self.run_import(make_zip([("old.txt", b"old")]))
        original_id = self.asset_rows(package.id)[0].id
        self.save_resource(package, "new.cs")

        def fail_after_flush(*args):
            self.session.flush()
            self.assertEqual(len(self.asset_rows(package.id)), 2)
            raise StorageReadError("private filesystem diagnostics")

        with patch("app.services.indexing.indexer.verify_inventory", side_effect=fail_after_flush):
            with self.assertRaises(IndexingError) as caught:
                index_package(self.session, package.id, self.storage)
        self.assertNotIn("private", caught.exception.message)
        self.assertEqual([asset.id for asset in self.asset_rows(package.id)], [original_id])
        self.assertEqual(self.session.get(Package, package.id).total_assets, 1)
        self.assertEqual(self.session.get(Package, package.id).import_status, "completed")

    def test_failed_automatic_index_rolls_back_assets_categories_count_and_files(self):
        def fail_after_flush(*args):
            self.session.flush()
            raise StorageReadError("index interrupted")

        with patch("app.services.indexing.indexer.verify_inventory", side_effect=fail_after_flush):
            with self.assertRaises(IndexingError) as caught:
                self.run_import(make_zip([("a.cs", b"code"), ("b.png", b"image")]))
        package = self.session.get(Package, caught.exception.package_id)
        self.assertEqual(package.import_status, "failed")
        self.assertEqual(package.total_assets, 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Category)), 0)
        self.assertEqual([path for path in self.storage.root.rglob("*") if path.is_file()], [])

    def test_storage_listing_failure_leaves_existing_index_unchanged(self):
        package = self.run_import(make_zip([("file", b"a")]))
        with patch.object(self.storage, "list_files", side_effect=StorageReadError("sensitive path")):
            with self.assertRaises(IndexingError):
                index_package(self.session, package.id, self.storage)
        self.assertEqual(len(self.asset_rows(package.id)), 1)
        self.assertEqual(self.session.get(Package, package.id).total_assets, 1)

    def test_missing_and_noncompleted_packages_are_rejected_before_scanning(self):
        with self.assertRaises(PackageNotFoundError):
            index_package(self.session, uuid4(), self.storage)
        package = self.completed_package()
        for state in ("processing", "failed", "pending"):
            package.import_status = state
            self.session.commit()
            with patch.object(self.storage, "list_files") as files:
                with self.assertRaises(IndexingConflictError):
                    index_package(self.session, package.id, self.storage)
                files.assert_not_called()

    def test_inventory_rejects_provider_escape_duplicates_and_unsafe_keys(self):
        package = self.completed_package()
        prefix = f"packages/{package.id}"
        for keys in (["archives/private.txt"], [prefix + "/../escape"], [prefix + "/A.cs", prefix + "/a.CS"]):
            with patch.object(self.storage, "list_files", return_value=iter(keys)), patch.object(self.storage, "get_size", return_value=0):
                with self.assertRaises(IndexingConflictError):
                    index_package(self.session, package.id, self.storage)
        self.assertEqual(self.asset_rows(package.id), [])

    def test_inventory_changes_are_detected_before_commit(self):
        package = self.completed_package()
        self.save_resource(package, "one.txt")
        listing = self.storage.list_files
        calls = 0

        def mutate(prefix):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.save_resource(package, "late.txt")
            yield from listing(prefix)

        with patch.object(self.storage, "list_files", side_effect=mutate):
            with self.assertRaises(IndexingConflictError):
                index_package(self.session, package.id, self.storage)
        self.assertEqual(self.asset_rows(package.id), [])
        self.assertEqual(self.session.get(Package, package.id).total_assets, 0)

    def test_inventory_limits_roll_back(self):
        package = self.completed_package()
        self.save_resource(package, "file.txt", b"1234")
        with patch.object(settings, "IMPORT_MAX_EXTRACTED_BYTES", 3):
            with self.assertRaises(IndexingConflictError):
                index_package(self.session, package.id, self.storage)
        self.save_resource(package, "second.txt")
        with patch.object(settings, "IMPORT_MAX_FILES", 1):
            with self.assertRaises(IndexingConflictError):
                index_package(self.session, package.id, self.storage)
        self.assertEqual(self.asset_rows(package.id), [])

    def test_custom_category_rules_seed_and_classify_without_indexer_changes(self):
        package = self.completed_package()
        self.save_resource(package, "custom.SPECIAL")
        rules = ClassificationRegistry()
        rules.register(CategoryDefinition("studio-special", "Studio Special", (".special",)))
        index_in_transaction(self.session, package.id, self.storage, rules=rules)
        self.session.commit()
        self.assertEqual(self.asset_rows(package.id)[0].category.slug, "studio-special")

    def test_indexer_uses_provider_interface_without_local_paths(self):
        package = self.completed_package()
        prefix = f"packages/{package.id}"

        class MemoryStorage(StorageProvider):
            def save(self, key, source, **kwargs):
                raise AssertionError("Indexing must not write stored content")
            def open(self, key):
                if not key.endswith(".meta"):
                    return io.BytesIO(b"content")
                return io.BytesIO(b"guid: " + b"a" * 32)
            def exists(self, key):
                return True
            def get_size(self, key):
                return 38 if key.endswith(".meta") else 7
            def delete(self, key):
                raise AssertionError("Indexing must not delete stored content")
            def list_files(self, requested):
                self_prefix = requested + "/"
                yield self_prefix + "remote.PREFAB"
                yield self_prefix + "remote.PREFAB.meta"

        index_package(self.session, package.id, MemoryStorage())
        asset = self.asset_rows(package.id)[0]
        self.assertEqual(asset.storage_key, prefix + "/remote.PREFAB")
        self.assertEqual(asset.meta_storage_key, prefix + "/remote.PREFAB.meta")
        self.assertEqual(asset.category.slug, "prefabs")

    def test_extension_database_limit_failure_is_atomic(self):
        package = self.completed_package()
        self.save_resource(package, "asset." + "x" * 51)
        with self.assertRaises(IndexingConflictError):
            index_package(self.session, package.id, self.storage)
        self.assertEqual(self.asset_rows(package.id), [])
        self.assertEqual(self.session.get(Package, package.id).total_assets, 0)

    def test_packages_can_reuse_identical_relative_paths_without_conflicts(self):
        first = self.run_import(make_zip([("same.png", b"one")]))
        second = self.run_import(make_zip([("same.png", b"two")]))
        first_asset = self.asset_rows(first.id)[0]
        second_asset = self.asset_rows(second.id)[0]
        self.assertNotEqual(first_asset.id, second_asset.id)
        self.assertEqual(first_asset.original_path, second_asset.original_path)


class AutomaticFormatTests(ImportFixture):
    def require_rar(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable.")

    def assert_index(self, package, expected_paths):
        assets = self.session.scalars(select(Asset).where(Asset.package_id == package.id)).all()
        self.assertEqual({asset.original_path for asset in assets}, set(expected_paths))
        self.assertEqual(package.total_assets, len(expected_paths))
        self.assertTrue(all(asset.category_id for asset in assets))
        self.assertTrue(all("unity_metadata" in asset.asset_metadata for asset in assets))
        self.assertTrue(all(asset.sha256 and len(asset.sha256) == 64 for asset in assets))

    def test_zip_resources_are_indexed_automatically(self):
        package = self.run_import(make_zip([("File.PNG", b"a"), ("File.PNG.meta", b"meta")]))
        self.assert_index(package, {"File.PNG"})

    def test_real_rar_resources_are_indexed_automatically(self):
        self.require_rar()
        package = self.run_import(stored_rar_project({"Assets/File.CS": b"code", "Assets/File.CS.meta": b"meta"}), "Source.rar")
        self.assert_index(package, {"Assets/File.CS"})
        self.assertTrue(self.session.scalar(select(Asset).where(Asset.package_id == package.id)).meta_storage_key.endswith(".meta"))

    def test_native_unitypackage_assets_are_indexed_without_previews_or_folder_metadata(self):
        content = unitypackage(record(preview=b"png") + record("f" * 32, "Assets/Folder", None, True))
        package = self.run_import(content, "Source.unitypackage")
        self.assert_index(package, {"Assets/Textures/Example.PNG"})
        asset = self.session.scalar(select(Asset).where(Asset.package_id == package.id))
        self.assertTrue(asset.meta_storage_key.endswith("Example.PNG.meta"))
        self.assertEqual(asset.category.slug, "textures-images")

    def test_local_unity_resources_are_indexed_automatically(self):
        root = self.temporary / "UnityProject"
        root.mkdir()
        files = project_files()
        for key, value in files.items():
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(value)
        config = Settings(UNITY_IMPORT_ALLOWED_ROOTS=[self.temporary])
        project = import_local_project(str(root), self.session, self.storage, config)
        self.assert_index(project.packages[0], {key for key in files if not key.endswith(".meta")})

    def test_archived_unity_zip_resources_are_indexed_automatically(self):
        files = project_files()
        files["Library/cache"] = b"excluded"
        project = import_archived_project(io.BytesIO(zip_project(files, "Wrapped/")), "Source.zip", self.session, self.storage, self.config)
        self.assert_index(project.packages[0], {key for key in files if not key.endswith(".meta") and not key.startswith("Library/")})

    def test_archived_unity_rar_resources_are_indexed_automatically(self):
        self.require_rar()
        files = project_files()
        project = import_archived_project(io.BytesIO(stored_rar_project(files)), "Source.rar", self.session, self.storage, self.config)
        self.assert_index(project.packages[0], {key for key in files if not key.endswith(".meta")})

    def test_index_failure_rolls_back_unity_project_registration(self):
        with patch("app.services.indexing.indexer.verify_inventory", side_effect=StorageReadError("injected failure")):
            with self.assertRaises(IndexingError) as caught:
                import_archived_project(io.BytesIO(zip_project(project_files())), "Source.zip", self.session, self.storage, self.config)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Project)), 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)
        package = self.session.get(Package, caught.exception.package_id)
        self.assertIsNone(package.project_id)
        self.assertEqual(package.total_assets, 0)
        self.assertEqual(package.import_status, "failed")


class ListingTests(ImportFixture):
    def test_recursive_listing_confines_prefix_preserves_names_and_excludes_directories(self):
        self.storage.save("packages/one/folder/A.PNG", io.BytesIO(b"image"))
        self.storage.save("packages/one/folder/A.PNG.meta", io.BytesIO(b"meta"))
        self.storage.save("packages/other/file", io.BytesIO(b"different package"))
        keys = list(self.storage.list_files("packages/one"))
        self.assertEqual(set(keys), {"packages/one/folder/A.PNG", "packages/one/folder/A.PNG.meta"})
        self.assertEqual(list(self.storage.list_files("packages/absent")), [])
        with self.assertRaises(InvalidStorageKeyError):
            list(self.storage.list_files("../unsafe"))
        with self.assertRaises(InvalidStorageKeyError):
            list(self.storage.list_files("packages/other/file"))

    def test_listing_rejects_symlink_or_windows_junction(self):
        outside = self.temporary / "outside"
        outside.mkdir()
        (outside / "secret").write_bytes(b"secret")
        link = self.storage.root / "packages/linked"
        try:
            link.symlink_to(outside, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            import _winapi
            _winapi.CreateJunction(str(outside), str(link))
        with self.assertRaises(InvalidStorageKeyError):
            list(self.storage.list_files("packages"))

    def test_listing_rejects_incomplete_storage_write(self):
        path = self.storage.root / "packages/.arca-write-incomplete.tmp"
        path.write_bytes(b"incomplete")
        with self.assertRaises(StorageReadError):
            list(self.storage.list_files("packages"))


class IndexingApiTests(ImportFixture):
    def setUp(self):
        super().setUp()
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def test_category_read_seeds_idempotently(self):
        first = self.client.get("/api/v1/categories")
        second = self.client.get("/api/v1/categories")
        self.assertEqual(first.status_code, 200)
        self.assertEqual(first.json(), second.json())
        self.assertEqual(len(first.json()), 15)

    def test_import_list_detail_and_reindex_endpoints(self):
        upload = self.client.post("/api/v1/packages/import", files={"file": ("data.zip", make_zip([("b.png", b"image"), ("a.cs", b"script"), ("a.cs.meta", b"meta")]))})
        self.assertEqual(upload.status_code, 201, upload.text)
        package_id = upload.json()["id"]
        self.assertEqual(upload.json()["total_assets"], 2)
        listing = self.client.get(f"/api/v1/packages/{package_id}/assets?offset=0&limit=1")
        self.assertEqual(listing.status_code, 200)
        body = listing.json()
        self.assertEqual(body["total"], 2)
        self.assertEqual(len(body["items"]), 1)
        self.assertEqual(body["items"][0]["original_path"], "a.cs")
        asset_id = body["items"][0]["id"]
        detail = self.client.get(f"/api/v1/assets/{asset_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["category"]["slug"], "scripts")
        self.assertEqual(detail.json()["metadata"]["unity_metadata"]["status"], "malformed")
        self.assertNotIn("asset_metadata", detail.json())
        result = self.client.post(f"/api/v1/packages/{package_id}/index")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["total_assets"], 2)
        self.assertEqual(self.client.get(f"/api/v1/assets/{asset_id}").status_code, 200)

    def test_empty_package_asset_listing(self):
        package = self.run_import(make_zip([]))
        response = self.client.get(f"/api/v1/packages/{package.id}/assets")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(response.json()["total"], 0)

    def test_not_found_uuid_and_pagination_validation(self):
        missing = uuid4()
        self.assertEqual(self.client.get(f"/api/v1/assets/{missing}").status_code, 404)
        self.assertEqual(self.client.get(f"/api/v1/packages/{missing}/assets").status_code, 404)
        self.assertEqual(self.client.post(f"/api/v1/packages/{missing}/index").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/assets/not-uuid").status_code, 422)
        package = self.run_import(make_zip([]))
        for query in ("offset=-1", "limit=0", "limit=101"):
            self.assertEqual(self.client.get(f"/api/v1/packages/{package.id}/assets?{query}").status_code, 422)

    def test_processing_package_cannot_be_manually_indexed(self):
        package = Package(id=uuid4(), name="Busy", source_type="zip", storage_key="archives/test.zip", import_status="processing", total_assets=0)
        self.session.add(package)
        self.session.commit()
        response = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(response.status_code, 409)

    def test_index_failure_and_read_database_errors_are_sanitized(self):
        package = self.run_import(make_zip([]))
        with patch.object(self.storage, "list_files", side_effect=StorageReadError("private filesystem path")):
            response = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
        failure = OperationalError("SELECT", {}, Exception("private database credentials"))
        with patch("app.repositories.assets.get", side_effect=failure):
            response = self.client.get(f"/api/v1/assets/{uuid4()}")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)

    def test_new_endpoints_are_documented(self):
        schema = self.client.get("/openapi.json").json()
        for path in ("/api/v1/categories", "/api/v1/assets/{asset_id}", "/api/v1/packages/{package_id}/assets", "/api/v1/packages/{package_id}/index"):
            self.assertIn(path, schema["paths"])


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class PostgreSQLIndexingTests(unittest.TestCase):
    def test_postgres_rollback_and_identity_preservation(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-index-postgres-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            package_id = None
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        package = import_archive(io.BytesIO(make_zip([("one.CS", b"code"), ("one.CS.meta", b"sidecar")])), "Source.zip", session, storage, Settings())
                        package_id = package.id
                        original = session.scalar(select(Asset).where(Asset.package_id == package_id))
                        asset_id = original.id
                        self.assertEqual(original.category.slug, "scripts")
                        self.assertEqual(package.total_assets, 1)
                        index_package(session, package_id, storage)
                        self.assertEqual(session.scalar(select(Asset.id).where(Asset.package_id == package_id)), asset_id)
                        storage.save(f"packages/{package_id}/new.png", io.BytesIO(b"image"))
                        def fail_after_flush(*args):
                            session.flush()
                            raise StorageReadError("injected failure")
                        with patch("app.services.indexing.indexer.verify_inventory", side_effect=fail_after_flush):
                            with self.assertRaises(IndexingError):
                                index_package(session, package_id, storage)
                        self.assertEqual(session.scalar(select(func.count()).select_from(Asset).where(Asset.package_id == package_id)), 1)
                        self.assertEqual(session.get(Package, package_id).total_assets, 1)
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertIsNone(verification.get(Package, package_id))

    def test_concurrent_postgres_sessions_return_conflict_and_preserve_ids(self):
        self.addCleanup(postgres_engine.dispose)
        # Cross-session visibility requires a committed test package. Remove all
        # test rows explicitly in finally; no user package or schema is touched.
        with tempfile.TemporaryDirectory(prefix="arca-index-lock-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            package_id = uuid4()
            with SessionLocal() as setup:
                setup.add(Package(id=package_id, name="ARCA concurrency test", source_type="zip", storage_key="archives/test-only", import_status="completed", total_assets=0))
                setup.commit()
            storage.save(f"packages/{package_id}/concurrent.cs", io.BytesIO(b"code"))
            try:
                with SessionLocal() as holder:
                    index_in_transaction(holder, package_id, storage)
                    first_id = holder.scalar(select(Asset.id).where(Asset.package_id == package_id))
                    with ThreadPoolExecutor(max_workers=1) as executor:
                        def compete():
                            with SessionLocal() as contender:
                                with self.assertRaises(IndexingConflictError):
                                    index_package(contender, package_id, storage)
                        executor.submit(compete).result(timeout=10)
                    holder.commit()
                with SessionLocal() as retry:
                    result = index_package(retry, package_id, storage)
                    self.assertEqual(result.total_assets, 1)
                    self.assertEqual(retry.scalar(select(Asset.id).where(Asset.package_id == package_id)), first_id)
            finally:
                with SessionLocal() as cleanup:
                    cleanup.execute(delete(Asset).where(Asset.package_id == package_id))
                    cleanup.execute(delete(Package).where(Package.id == package_id))
                    cleanup.commit()

    def test_concurrent_category_seed_has_no_duplicate_slugs(self):
        self.addCleanup(postgres_engine.dispose)
        barrier = Barrier(2)
        def seed():
            with SessionLocal() as session:
                barrier.wait(timeout=10)
                result = seed_categories(session)
                ids = {slug: category.id for slug, category in result.items()}
                session.commit()
                return ids
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: seed(), range(2)))
        self.assertEqual(results[0], results[1])
        with SessionLocal() as session:
            self.assertEqual(session.scalar(select(func.count()).select_from(Category).where(Category.slug.in_(registry.categories))), 15)
