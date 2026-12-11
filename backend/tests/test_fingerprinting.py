"""Streamed SHA-256, bounded duplicate queries, API routing and rollback tests."""

import hashlib
import io
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Collection, Package, Tag
from app.services.fingerprinting.duplicates import list_asset_duplicates, list_duplicate_groups
from app.services.fingerprinting.fingerprint import fingerprint_asset
from app.services.importer.exceptions import ExtractionUnavailableError
from app.services.importer.extraction import find_seven_zip
from app.services.importer.orchestrator import import_archive
from app.services.indexing.exceptions import IndexingConflictError, IndexingError
from app.services.indexing.indexer import index_package
from app.services.unity.importer import import_archived_project, import_local_project
from app.storage import LocalStorageProvider, StorageReadError, get_storage_provider
from test_importer import ImportFixture, make_zip
from test_unity_import import project_files, stored_rar_project, zip_project
from test_unity_metadata import sidecar
from test_unitypackage import record, unitypackage


def sha(content):
    return hashlib.sha256(content).hexdigest()


class FingerprintTests(ImportFixture):
    def asset(self, package):
        return self.session.scalar(select(Asset).where(Asset.package_id == package.id))

    def stored_package(self, files):
        package = Package(id=uuid4(), name="Previously imported", source_type="zip", storage_key="archives/old.zip", import_status="completed", total_assets=0)
        self.session.add(package)
        self.session.commit()
        for name, content in files:
            self.storage.save(f"packages/{package.id}/{name}", io.BytesIO(content))
        return package

    def test_fingerprint_is_lowercase_sha256_of_actual_binary_content(self):
        content = bytes(range(256)) * 100
        package = self.run_import(make_zip([("binary.dat", content)]))
        asset = self.asset(package)
        self.assertEqual(asset.sha256, sha(content))
        self.assertRegex(asset.sha256, r"^[0-9a-f]{64}$")
        self.assertEqual(asset.file_size, len(content))

    def test_empty_files_receive_standard_sha256(self):
        package = self.run_import(make_zip([("empty", b"")]))
        self.assertEqual(self.asset(package).sha256, "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")

    def test_hash_excludes_sidecar_bytes_and_preserves_original_files(self):
        payload = b"same asset"
        meta_a, meta_b = sidecar("a" * 32), sidecar("b" * 32)
        first = self.run_import(make_zip([("one.prefab", payload), ("one.prefab.meta", meta_a)]))
        second = self.run_import(make_zip([("two.bin", payload), ("two.bin.meta", meta_b)]))
        for package, meta in ((first, meta_a), (second, meta_b)):
            asset = self.asset(package)
            self.assertEqual(asset.sha256, sha(payload))
            with self.storage.open(asset.storage_key) as content:
                self.assertEqual(content.read(), payload)
            with self.storage.open(asset.meta_storage_key) as content:
                self.assertEqual(content.read(), meta)
        self.assertNotEqual(self.asset(first).unity_guid, self.asset(second).unity_guid)

    def test_large_asset_uses_bounded_streaming_and_shared_hash_utility(self):
        payload = b"x" * (8 * 1024 * 1024 + 17)
        package = self.stored_package([("large.bin", payload)])
        sizes = []
        original_open = self.storage.open

        class Reader:
            def __init__(self, wrapped): self.wrapped = wrapped
            def __enter__(self): return self
            def __exit__(self, *args): self.wrapped.close()
            def fileno(self): return self.wrapped.fileno()
            def read(self, size=-1):
                if not 0 < size <= 1024 * 1024:
                    raise AssertionError("Fingerprint reads must be bounded")
                sizes.append(size)
                return self.wrapped.read(size)

        with patch.object(self.storage, "open", side_effect=lambda key: Reader(original_open(key))), patch.object(
            self.storage, "calculate_sha256", wraps=self.storage.calculate_sha256
        ) as calculate:
            index_package(self.session, package.id, self.storage)
        calculate.assert_called_once()
        self.assertGreater(len(sizes), 8)
        self.assertEqual(self.asset(package).sha256, sha(payload))

    def test_previous_null_and_incorrect_fingerprints_are_recalculated(self):
        package = self.run_import(make_zip([("file.txt", b"original")]))
        asset = self.asset(package)
        asset_id = asset.id
        for previous in (None, "a" * 64):
            asset.sha256 = previous
            self.session.commit()
            index_package(self.session, package.id, self.storage)
            self.assertEqual(self.session.get(Asset, asset_id).sha256, sha(b"original"))

    def test_same_size_content_change_refreshes_hash_and_duplicate_membership(self):
        package = self.run_import(make_zip([("a.bin", b"111"), ("b.bin", b"111")]))
        assets = self.session.scalars(select(Asset).where(Asset.package_id == package.id).order_by(Asset.name)).all()
        original_ids = [asset.id for asset in assets]
        self.assertEqual(list_duplicate_groups(self.session, 0, 20, 0, 20).total, 1)
        self.storage.delete(assets[0].storage_key)
        self.storage.save(assets[0].storage_key, io.BytesIO(b"222"))
        index_package(self.session, package.id, self.storage)
        self.assertEqual(self.session.get(Asset, original_ids[0]).sha256, sha(b"222"))
        self.assertEqual(list_duplicate_groups(self.session, 0, 20, 0, 20).total, 0)
        self.assertEqual(list_asset_duplicates(self.session, original_ids[0], 0, 20).total, 0)
        self.assertEqual(package.total_assets, 2)

    def test_reindex_is_idempotent_and_preserves_annotations_relationships_and_metadata(self):
        package = self.run_import(make_zip([("asset", b"content"), ("asset.meta", sidecar())]))
        asset = self.asset(package)
        asset.asset_metadata = {**asset.asset_metadata, "review": {"approved": True}}
        asset.tags.append(Tag(name="Favorite", slug="favorite"))
        collection = Collection(name="Collection")
        collection.assets.append(asset)
        self.session.add(collection)
        self.session.commit()
        original = asset.id, asset.updated_at, asset.asset_metadata, asset.unity_guid, asset.sha256
        index_package(self.session, package.id, self.storage)
        refreshed = self.asset(package)
        self.assertEqual((refreshed.id, refreshed.updated_at, refreshed.asset_metadata, refreshed.unity_guid, refreshed.sha256), original)
        self.assertEqual(refreshed.tags[0].slug, "favorite")
        self.assertEqual(refreshed.collections[0].id, collection.id)

    def test_read_failure_rolls_back_even_flushed_fingerprints(self):
        package = self.run_import(make_zip([("a", b"old"), ("b", b"old")]))
        assets = self.session.scalars(select(Asset).where(Asset.package_id == package.id).order_by(Asset.name)).all()
        ids = [asset.id for asset in assets]
        for asset in assets:
            self.storage.delete(asset.storage_key)
            self.storage.save(asset.storage_key, io.BytesIO(b"new"))
        original_open = self.storage.open

        def fail_second(key):
            if key.endswith("/b"):
                self.session.flush()
                raise StorageReadError("private filesystem diagnostics")
            return original_open(key)

        with patch.object(self.storage, "open", side_effect=fail_second):
            with self.assertRaises(IndexingError) as caught:
                index_package(self.session, package.id, self.storage)
        self.assertNotIn("private", caught.exception.message)
        self.assertTrue(all(self.session.get(Asset, asset_id).sha256 == sha(b"old") for asset_id in ids))
        self.assertEqual(self.session.get(Package, package.id).total_assets, 2)
        self.assertEqual(self.session.get(Package, package.id).import_status, "completed")

    def test_automatic_hash_failure_rolls_back_assets_and_cleans_import_files(self):
        with patch.object(self.storage, "calculate_sha256", side_effect=StorageReadError("private read error")):
            with self.assertRaises(IndexingError) as caught:
                self.run_import(make_zip([("file", b"data")]))
        package = self.session.get(Package, caught.exception.package_id)
        self.assertEqual(package.import_status, "failed")
        self.assertEqual(package.total_assets, 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)
        self.assertEqual([path for path in self.storage.root.rglob("*") if path.is_file()], [])

    def test_stream_read_error_closes_reader_and_rolls_back(self):
        package = self.stored_package([("file", b"abc")])
        reader = io.BytesIO(b"abc")
        with patch.object(reader, "read", side_effect=[b"a", OSError("read failed")]), patch.object(self.storage, "open", return_value=reader):
            with self.assertRaises(IndexingError):
                index_package(self.session, package.id, self.storage)
        self.assertTrue(reader.closed)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)

    def test_size_mismatch_detects_growth_and_truncation_and_closes_stream(self):
        for actual, declared in ((b"1234", 3), (b"12", 3)):
            reader = io.BytesIO(actual)
            with patch.object(self.storage, "open", return_value=reader):
                with self.assertRaises(IndexingConflictError):
                    fingerprint_asset(self.storage, "packages/test/file", declared, deadline=time.monotonic() + 10)
            self.assertTrue(reader.closed)

    def test_deadline_stops_hashing_and_closes_open_reader(self):
        reader = io.BytesIO(b"content")
        with patch.object(self.storage, "open", return_value=reader), patch(
            "app.services.fingerprinting.fingerprint.time.monotonic", side_effect=[0, 20]
        ):
            with self.assertRaises(IndexingConflictError):
                fingerprint_asset(self.storage, "file", 7, deadline=10)
        self.assertTrue(reader.closed)

    def test_provider_invalid_hash_is_rejected_without_committing(self):
        package = self.stored_package([("file", b"content")])
        def bad_hash(key, *, chunk_size, progress):
            progress(7)
            return "not-a-hash"
        with patch.object(self.storage, "calculate_sha256", side_effect=bad_hash):
            with self.assertRaises(IndexingError):
                index_package(self.session, package.id, self.storage)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)


class DuplicateQueryTests(ImportFixture):
    def add(self, files):
        package = self.run_import(make_zip(files))
        return package, self.session.scalars(select(Asset).where(Asset.package_id == package.id).order_by(Asset.name)).all()

    def test_identical_content_with_different_names_and_guids_in_same_package(self):
        package, assets = self.add([("a.prefab", b"same"), ("a.prefab.meta", sidecar("a" * 32)), ("renamed.bin", b"same"), ("renamed.bin.meta", sidecar("b" * 32))])
        page = list_duplicate_groups(self.session, 0, 20, 0, 20)
        self.assertEqual(page.total, 1)
        group = page.items[0]
        self.assertEqual(group.sha256, sha(b"same"))
        self.assertEqual(group.asset_count, 2)
        self.assertEqual({asset.name for asset in group.assets}, {"a.prefab", "renamed.bin"})
        self.assertEqual({asset.unity_guid for asset in group.assets}, {"a" * 32, "b" * 32})
        self.assertTrue(all(asset.package.id == package.id for asset in group.assets))
        self.assertEqual(page.comparison, "binary_content_only")
        self.assertIn("compatibility", page.compatibility_note)

    def test_cross_package_duplicates_and_single_asset_excludes_itself(self):
        first, first_assets = self.add([("first.txt", b"same")])
        second, second_assets = self.add([("second.png", b"same")])
        page = list_asset_duplicates(self.session, first_assets[0].id, 0, 20)
        self.assertEqual(page.total, 1)
        self.assertEqual(page.items[0].id, second_assets[0].id)
        self.assertNotEqual(page.items[0].package.id, first.id)
        self.assertEqual(page.items[0].package.id, second.id)
        self.assertIsNone(page.items[0].package.project)

    def test_same_filename_and_size_with_different_content_are_not_duplicates(self):
        _, assets = self.add([("same.txt", b"abc"), ("other.txt", b"xyz")])
        self.add([("same.txt", b"qrs")])
        self.assertEqual(list_duplicate_groups(self.session, 0, 20, 0, 20).total, 0)
        self.assertEqual(list_asset_duplicates(self.session, assets[0].id, 0, 20).total, 0)

    def test_empty_files_form_a_duplicate_group(self):
        self.add([("empty-a", b""), ("empty-b", b"")])
        group = list_duplicate_groups(self.session, 0, 20, 0, 20).items[0]
        self.assertEqual(group.sha256, sha(b""))
        self.assertEqual(group.asset_count, 2)
        self.assertTrue(all(asset.file_size == 0 for asset in group.assets))

    def test_null_fingerprints_are_not_grouped_or_treated_as_matches(self):
        _, assets = self.add([("one", b"same"), ("two", b"same"), ("three", b"same")])
        for asset in assets:
            asset.sha256 = None
        self.session.commit()
        page = list_duplicate_groups(self.session, 0, 20, 0, 20)
        self.assertEqual(page.total, 0)
        match = list_asset_duplicates(self.session, assets[0].id, 0, 20)
        self.assertEqual(match.total, 0)
        self.assertEqual(match.items, [])
        self.assertEqual(match.fingerprint_status, "not_calculated")
        self.assertIsNone(match.sha256)

    def test_null_fingerprints_do_not_inflate_nonnull_duplicate_group_counts(self):
        _, assets = self.add([("a", b"same"), ("b", b"same"), ("legacy", b"same")])
        assets[-1].sha256 = None
        self.session.commit()
        group = list_duplicate_groups(self.session, 0, 20, 0, 20).items[0]
        self.assertEqual(group.asset_count, 2)
        self.assertEqual(list_asset_duplicates(self.session, assets[0].id, 0, 20).total, 1)

    def test_same_guid_does_not_make_different_asset_content_duplicate(self):
        self.add([("a", b"one"), ("a.meta", sidecar("a" * 32)), ("b", b"two"), ("b.meta", sidecar("a" * 32))])
        self.assertEqual(list_duplicate_groups(self.session, 0, 20, 0, 20).total, 0)

    def test_group_pagination_is_stable_and_total_counts_groups(self):
        self.add([(name, content) for content in (b"one", b"two", b"three") for name in (content.decode() + "-a", content.decode() + "-b")])
        hashes = sorted(sha(content) for content in (b"one", b"two", b"three"))
        for offset, expected in enumerate(hashes):
            page = list_duplicate_groups(self.session, offset, 1, 0, 20)
            self.assertEqual(page.total, 3)
            self.assertEqual(len(page.items), 1)
            self.assertEqual(page.items[0].sha256, expected)
        beyond = list_duplicate_groups(self.session, 20, 1, 0, 20)
        self.assertEqual(beyond.total, 3)
        self.assertEqual(beyond.items, [])

    def test_group_member_pagination_bounds_payload_and_keeps_total(self):
        _, assets = self.add([(f"file-{index:02d}", b"same") for index in range(8)])
        page = list_duplicate_groups(self.session, 0, 1, 2, 3)
        group = page.items[0]
        self.assertEqual(group.asset_count, 8)
        self.assertEqual(len(group.assets), 3)
        self.assertEqual([asset.name for asset in group.assets], ["file-02", "file-03", "file-04"])
        self.assertTrue(group.has_more_members)
        tail = list_duplicate_groups(self.session, 0, 1, 6, 3).items[0]
        self.assertEqual(len(tail.assets), 2)
        self.assertFalse(tail.has_more_members)
        empty = list_duplicate_groups(self.session, 0, 1, 50, 3).items[0]
        self.assertEqual(empty.asset_count, 8)
        self.assertEqual(empty.assets, [])

    def test_specific_asset_pagination_and_past_last_page(self):
        _, assets = self.add([(f"file-{index}", b"same") for index in range(6)])
        first = list_asset_duplicates(self.session, assets[0].id, 0, 2)
        second = list_asset_duplicates(self.session, assets[0].id, 2, 2)
        beyond = list_asset_duplicates(self.session, assets[0].id, 50, 2)
        self.assertEqual(first.total, 5)
        self.assertEqual(second.total, 5)
        self.assertFalse({asset.id for asset in first.items} & {asset.id for asset in second.items})
        self.assertEqual(beyond.total, 5)
        self.assertEqual(beyond.items, [])

    def test_missing_asset_is_distinct_from_no_matches(self):
        self.assertIsNone(list_asset_duplicates(self.session, uuid4(), 0, 20))
        _, assets = self.add([("only", b"unique")])
        page = list_asset_duplicates(self.session, assets[0].id, 0, 20)
        self.assertIsNotNone(page)
        self.assertEqual(page.fingerprint_status, "available")
        self.assertEqual(page.total, 0)

    def test_empty_database_returns_an_empty_group_page(self):
        page = list_duplicate_groups(self.session, 0, 20, 0, 20)
        self.assertEqual(page.total, 0)
        self.assertEqual(page.items, [])

    def test_group_and_asset_queries_each_use_one_sql_statement(self):
        _, assets = self.add([("a", b"same"), ("b", b"same")])
        asset_id = assets[0].id
        statements = []
        def record_sql(conn, cursor, statement, parameters, context, executemany):
            statements.append(statement)
        event.listen(self.engine, "before_cursor_execute", record_sql)
        try:
            list_duplicate_groups(self.session, 0, 20, 0, 20)
            self.assertEqual(len(statements), 1)
            self.assertIn("GROUP BY", statements[0].upper())
            self.assertIn("ROW_NUMBER()", statements[0].upper())
            self.assertNotIn("assets.metadata", statements[0])
            statements.clear()
            list_asset_duplicates(self.session, asset_id, 0, 20)
            self.assertEqual(len(statements), 1)
            self.assertIn("source_sha256", statements[0])
        finally:
            event.remove(self.engine, "before_cursor_execute", record_sql)

    def test_detection_reads_do_not_delete_merge_or_mutate_records_or_storage(self):
        package, assets = self.add([("a", b"same"), ("b", b"same")])
        ids = {asset.id for asset in assets}
        snapshots = {asset.id: (asset.storage_key, asset.asset_metadata, asset.sha256) for asset in assets}
        with patch.object(self.storage, "save", side_effect=AssertionError("No storage writes")), patch.object(self.storage, "delete", side_effect=AssertionError("No storage deletes")):
            list_duplicate_groups(self.session, 0, 20, 0, 20)
            list_asset_duplicates(self.session, assets[0].id, 0, 20)
        self.assertEqual({asset.id for asset in self.session.scalars(select(Asset))}, ids)
        for asset in assets:
            self.assertEqual((asset.storage_key, asset.asset_metadata, asset.sha256), snapshots[asset.id])
            self.assertTrue(self.storage.exists(asset.storage_key))
        self.assertEqual(package.total_assets, 2)


class FingerprintFormatTests(ImportFixture):
    def require_rar(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable.")

    def assert_fingerprints(self, package):
        assets = self.session.scalars(select(Asset).where(Asset.package_id == package.id)).all()
        self.assertTrue(assets)
        for asset in assets:
            self.assertEqual(asset.sha256, self.storage.calculate_sha256(asset.storage_key))
            self.assertRegex(asset.sha256, r"^[0-9a-f]{64}$")

    def test_zip_import_is_fingerprinted(self):
        self.assert_fingerprints(self.run_import(make_zip([("data", b"zip data")])))

    def test_rar_import_is_fingerprinted(self):
        self.require_rar()
        self.assert_fingerprints(self.run_import(stored_rar_project({"data": b"rar data"}), "Source.rar"))

    def test_native_unitypackage_is_fingerprinted(self):
        self.assert_fingerprints(self.run_import(unitypackage(record()), "Source.unitypackage"))

    def test_local_unity_project_is_fingerprinted(self):
        root = self.temporary / "Source"
        root.mkdir()
        for key, content in project_files().items():
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        project = import_local_project(str(root), self.session, self.storage, Settings(UNITY_IMPORT_ALLOWED_ROOTS=[self.temporary]))
        self.assert_fingerprints(project.packages[0])

    def test_archived_unity_zip_is_fingerprinted(self):
        project = import_archived_project(io.BytesIO(zip_project(project_files())), "Source.zip", self.session, self.storage, self.config)
        self.assert_fingerprints(project.packages[0])

    def test_archived_unity_rar_is_fingerprinted(self):
        self.require_rar()
        project = import_archived_project(io.BytesIO(stored_rar_project(project_files())), "Source.rar", self.session, self.storage, self.config)
        self.assert_fingerprints(project.packages[0])

    def test_duplicates_across_unity_projects_include_project_provenance(self):
        projects = []
        for name in ("First Game", "Second Game"):
            files = project_files()
            files["ProjectSettings/ProjectSettings.asset"] = f"PlayerSettings:\n  productName: {name}\n".encode()
            projects.append(import_archived_project(io.BytesIO(zip_project(files)), "Source.zip", self.session, self.storage, self.config))
        source = self.session.scalar(select(Asset).where(Asset.package_id == projects[0].packages[0].id, Asset.original_path == "Assets/Example.txt"))
        page = list_asset_duplicates(self.session, source.id, 0, 20)
        self.assertEqual(page.total, 1)
        project = page.items[0].package.project
        self.assertEqual(project.id, projects[1].id)
        self.assertEqual(project.name, "Second Game")
        self.assertEqual(project.project_type, "archived_game")


class DuplicateApiTests(ImportFixture):
    def setUp(self):
        super().setUp()
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def populate(self):
        package = self.run_import(make_zip([("a", b"same"), ("b", b"same")]))
        assets = self.session.scalars(select(Asset).where(Asset.package_id == package.id)).all()
        return package, assets

    def test_static_duplicates_route_does_not_conflict_with_uuid_route(self):
        _, assets = self.populate()
        response = self.client.get("/api/v1/assets/duplicates")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(response.json()["items"][0]["asset_count"], 2)
        self.assertEqual(self.client.get(f"/api/v1/assets/{assets[0].id}").status_code, 200)

    def test_specific_endpoint_returns_other_assets_and_useful_fields(self):
        package, assets = self.populate()
        response = self.client.get(f"/api/v1/assets/{assets[0].id}/duplicates")
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual(body["sha256"], sha(b"same"))
        self.assertEqual(body["total"], 1)
        item = body["items"][0]
        self.assertEqual(item["id"], str(assets[1].id))
        self.assertEqual(item["file_size"], 4)
        self.assertEqual(item["package"]["id"], str(package.id))
        self.assertIn("original_path", item)
        self.assertIn("unity_guid", item)
        self.assertEqual(body["comparison"], "binary_content_only")
        self.assertIn("metadata", body["compatibility_note"])

    def test_api_supports_group_and_member_pagination(self):
        self.populate()
        response = self.client.get("/api/v1/assets/duplicates?offset=0&limit=1&member_offset=1&member_limit=1")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()["items"]), 1)
        group = response.json()["items"][0]
        self.assertEqual(len(group["assets"]), 1)
        self.assertEqual(group["member_offset"], 1)
        self.assertFalse(group["has_more_members"])

    def test_uuid_missing_assets_and_invalid_pagination(self):
        self.assertEqual(self.client.get(f"/api/v1/assets/{uuid4()}/duplicates").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/assets/invalid/duplicates").status_code, 422)
        for query in ("offset=-1", "limit=0", "limit=101", "member_offset=-1", "member_limit=0", "member_limit=101"):
            self.assertEqual(self.client.get(f"/api/v1/assets/duplicates?{query}").status_code, 422)
        _, assets = self.populate()
        self.assertEqual(self.client.get(f"/api/v1/assets/{assets[0].id}/duplicates?limit=101").status_code, 422)

    def test_null_fingerprint_response_and_reindex_backfill(self):
        package, assets = self.populate()
        for asset in assets:
            asset.sha256 = None
        self.session.commit()
        response = self.client.get(f"/api/v1/assets/{assets[0].id}/duplicates")
        self.assertEqual(response.json()["fingerprint_status"], "not_calculated")
        self.assertEqual(response.json()["items"], [])
        self.assertEqual(self.client.get("/api/v1/assets/duplicates").json()["total"], 0)
        result = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(result.status_code, 200)
        self.assertEqual(self.client.get("/api/v1/assets/duplicates").json()["total"], 1)

    def test_query_database_failures_are_sanitized(self):
        failure = OperationalError("SELECT", {}, Exception("private credentials"))
        for target, url in (
            ("app.repositories.duplicates.group_page", "/api/v1/assets/duplicates"),
            ("app.repositories.duplicates.asset_matches", f"/api/v1/assets/{uuid4()}/duplicates"),
        ):
            with patch(target, side_effect=failure):
                response = self.client.get(url)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("private", response.text)

    def test_hash_failure_via_reindex_endpoint_is_transactional(self):
        package, assets = self.populate()
        original = {asset.id: asset.sha256 for asset in assets}
        with patch.object(self.storage, "calculate_sha256", side_effect=StorageReadError("private path")):
            response = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("private", response.text)
        self.assertTrue(all(self.session.get(Asset, asset_id).sha256 == value for asset_id, value in original.items()))

    def test_openapi_exposes_new_routes_and_binary_compatibility_notice(self):
        schema = self.client.get("/openapi.json").json()
        for path in ("/api/v1/assets/duplicates", "/api/v1/assets/{asset_id}/duplicates"):
            self.assertIn(path, schema["paths"])
            self.assertIn("compatibility", schema["paths"][path]["get"]["description"])


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class FingerprintPostgreSQLTests(unittest.TestCase):
    def test_postgres_fingerprints_grouping_and_rollback_use_existing_schema(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-sha-postgres-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            payload = str(uuid4()).encode()
            ids = []
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        for name in ("first.png", "renamed.fbx"):
                            package = import_archive(io.BytesIO(make_zip([(name, payload)])), "Source.zip", session, storage, Settings())
                            ids.append(package.id)
                        assets = session.scalars(select(Asset).where(Asset.package_id.in_(ids))).all()
                        self.assertTrue(all(asset.sha256 == sha(payload) for asset in assets))
                        matches = list_asset_duplicates(session, assets[0].id, 0, 20)
                        self.assertEqual(matches.total, 1)
                        self.assertEqual(matches.items[0].id, assets[1].id)
                        groups = list_duplicate_groups(session, 0, 20, 0, 20)
                        self.assertGreaterEqual(groups.total, 1)
                        original_id = assets[0].id
                        index_package(session, assets[0].package_id, storage)
                        self.assertEqual(session.get(Asset, original_id).sha256, sha(payload))
                        with patch.object(storage, "calculate_sha256", side_effect=StorageReadError("injected failure")):
                            with self.assertRaises(IndexingError):
                                index_package(session, ids[0], storage)
                        self.assertTrue(all(session.get(Asset, asset.id).sha256 == sha(payload) for asset in assets))
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertEqual(verification.scalars(select(Asset).where(Asset.package_id.in_(ids))).all(), [])
