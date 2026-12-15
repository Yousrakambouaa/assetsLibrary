import hashlib
import io
import json
import tarfile
import tempfile
import unittest
import zipfile
from uuid import uuid4

from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import create_app
from app.models import Asset, Category, Package
from app.schemas.export import ExportPlanRequest
from app.services.exporting.validation import validate_export_plan
from app.services.exporting.writer import build_archive
from app.storage.local import LocalStorageProvider
from app.storage import get_storage_provider
from tests.database_helpers import create_test_schema


class ExportWriterTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        create_test_schema(self.engine)
        self.session = self.enterContext(Session(self.engine))
        self.storage = LocalStorageProvider(self.enterContext(tempfile.TemporaryDirectory()))
        self.category = Category(name="Prefabs", slug="prefabs")
        self.package = Package(name="Test pack", source_type="zip", import_status="completed",
                               storage_key=f"packages/{uuid4()}", total_assets=0)
        self.session.add_all([self.category, self.package])
        self.session.flush()

    def add_asset(self, path="TopDownEngine/Effects/Blast.prefab", content=b"prefab payload", guid=None,
                  meta=True, metadata=None):
        key = f"packages/{self.package.id}/{path}"
        self.storage.save(key, io.BytesIO(content))
        digest = hashlib.sha256(content).hexdigest()
        guid = guid or uuid4().hex
        meta_key = key + ".meta" if meta else None
        if meta:
            meta_bytes = f"fileFormatVersion: 2\nguid: {guid}\n".encode()
            self.storage.save(meta_key, io.BytesIO(meta_bytes))
        row = Asset(package_id=self.package.id, category_id=self.category.id,
                    name=path.rsplit("/", 1)[-1], extension="." + path.rsplit(".", 1)[-1],
                    original_path=path, storage_key=key, meta_storage_key=meta_key,
                    file_size=len(content), sha256=digest, unity_guid=guid if meta else None,
                    asset_metadata=metadata or {})
        self.session.add(row)
        self.session.flush()
        return row, content, meta_key

    def test_streaming_zip_maps_paths_preserves_metadata_and_embeds_manifest(self):
        guid = "a" * 32
        asset, content, meta_key = self.add_asset(guid=guid)
        plan, _ = validate_export_plan(self.session, self.storage,
                                       ExportPlanRequest(asset_ids=[asset.id]))
        self.assertTrue(plan["ready_for_packaging"], plan["blocking_issues"])
        self.assertEqual(plan["files"][0]["archive_path"], "Assets/TopDownEngine/Effects/Blast.prefab")
        archive_file, extension, _ = build_archive(plan, self.storage)
        self.addCleanup(archive_file.close)
        self.assertEqual(extension, ".zip")
        with zipfile.ZipFile(archive_file) as archive:
            names = set(archive.namelist())
            self.assertIn("Assets/TopDownEngine/Effects/Blast.prefab", names)
            self.assertIn("Assets/TopDownEngine/Effects/Blast.prefab.meta", names)
            self.assertIn("ARCA-EXPORT-MANIFEST.json", names)
            self.assertEqual(hashlib.sha256(archive.read("Assets/TopDownEngine/Effects/Blast.prefab")).hexdigest(),
                             hashlib.sha256(content).hexdigest())
            with self.storage.open(meta_key) as original_meta:
                self.assertEqual(archive.read("Assets/TopDownEngine/Effects/Blast.prefab.meta"),
                                 original_meta.read())
            manifest = json.loads(archive.read("ARCA-EXPORT-MANIFEST.json"))
            self.assertEqual(manifest["files"][0]["unity_guid"], guid)

    def test_native_unitypackage_is_gzip_tar_with_guid_records_and_original_bytes(self):
        guid = "b" * 32
        asset, content, meta_key = self.add_asset(guid=guid)
        plan, _ = validate_export_plan(self.session, self.storage,
            ExportPlanRequest(asset_ids=[asset.id], export_format="unitypackage"))
        self.assertTrue(plan["ready_for_packaging"], plan["blocking_issues"])
        archive_file, extension, _ = build_archive(plan, self.storage)
        self.addCleanup(archive_file.close)
        self.assertEqual(extension, ".unitypackage")
        self.assertEqual(b"\x1f\x8b", archive_file.read(2))
        archive_file.seek(0)
        with tarfile.open(fileobj=archive_file, mode="r:gz") as archive:
            self.assertEqual(archive.extractfile(f"{guid}/pathname").read(),
                             b"Assets/TopDownEngine/Effects/Blast.prefab\n")
            self.assertEqual(archive.extractfile(f"{guid}/asset").read(), content)
            with self.storage.open(meta_key) as original_meta:
                self.assertEqual(archive.extractfile(f"{guid}/asset.meta").read(), original_meta.read())

    def test_native_package_blocks_assets_without_original_sidecars(self):
        asset, _, _ = self.add_asset(meta=False)
        plan, _ = validate_export_plan(self.session, self.storage,
            ExportPlanRequest(asset_ids=[asset.id], export_format="unitypackage"))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertIn("metadata_missing", {issue["type"] for issue in plan["blocking_issues"]})

    def test_legacy_folder_meta_without_folder_asset_is_preserved_with_warning(self):
        asset, _, _ = self.add_asset()
        folder_meta = f"fileFormatVersion: 2\nguid: {'c' * 32}\ntimeCreated: 1654369850\n".encode()
        key = f"packages/{self.package.id}/TopDownEngine.meta"
        self.storage.save(key, io.BytesIO(folder_meta))
        plan, _ = validate_export_plan(self.session, self.storage,
            ExportPlanRequest(asset_ids=[asset.id], export_format="unitypackage"))
        self.assertTrue(plan["ready_for_packaging"], plan["blocking_issues"])
        self.assertIn("legacy_folder_metadata", {issue["type"] for issue in plan["warnings"]})
        output, _, _ = build_archive(plan, self.storage)
        self.addCleanup(output.close)
        with tarfile.open(fileobj=output, mode="r:gz") as archive:
            member = archive.extractfile(f"{'c' * 32}/asset.meta")
            self.assertEqual(member.read(), folder_meta)
            with self.assertRaises(KeyError):
                archive.getmember(f"{'c' * 32}/asset")

    def test_zip_missing_guid_requires_explicit_consent_and_never_writes_guid(self):
        asset, _, _ = self.add_asset(meta=False)
        blocked, _ = validate_export_plan(self.session, self.storage, ExportPlanRequest(asset_ids=[asset.id]))
        self.assertFalse(blocked["ready_for_packaging"])
        plan, _ = validate_export_plan(self.session, self.storage,
            ExportPlanRequest(asset_ids=[asset.id], allow_new_unity_guid=True))
        self.assertTrue(plan["ready_for_packaging"], plan["blocking_issues"])
        self.assertIn("unity_guid_will_be_generated_by_unity", {row["type"] for row in plan["warnings"]})
        self.assertIsNone(plan["selected_assets"][0]["metadata_guid"])

    def test_changed_asset_hash_blocks_export_before_writer(self):
        asset, _, _ = self.add_asset()
        self.storage.delete(asset.storage_key)
        self.storage.save(asset.storage_key, io.BytesIO(b"changed bytes"))
        plan, _ = validate_export_plan(self.session, self.storage, ExportPlanRequest(asset_ids=[asset.id]))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertIn("sha256_mismatch", {issue["type"] for issue in plan["blocking_issues"]})

    def test_export_api_creates_status_manifest_and_download(self):
        asset, _, _ = self.add_asset()
        app = create_app()

        def database_override():
            yield self.session

        app.dependency_overrides[get_db] = database_override
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        with TestClient(app) as client:
            created = client.post("/api/v1/exports", json={"asset_ids": [str(asset.id)]})
            self.assertEqual(created.status_code, 200, created.text)
            result = created.json()
            self.assertEqual(result["status"], "completed")
            export_id = result["export_id"]
            inspected = client.get(f"/api/v1/exports/{export_id}")
            self.assertEqual(inspected.status_code, 200)
            self.assertEqual(inspected.json()["status"], "completed")
            self.assertEqual(inspected.json()["validation"]["file_count"], 2)
            manifest = client.get(f"/api/v1/exports/{export_id}/manifest")
            self.assertEqual(manifest.status_code, 200)
            downloaded = client.get(f"/api/v1/exports/{export_id}/download")
            self.assertEqual(downloaded.status_code, 200)
            with zipfile.ZipFile(io.BytesIO(downloaded.content)) as archive:
                self.assertIn("ARCA-EXPORT-MANIFEST.json", archive.namelist())
        app.dependency_overrides.clear()


if __name__ == "__main__":
    unittest.main()
