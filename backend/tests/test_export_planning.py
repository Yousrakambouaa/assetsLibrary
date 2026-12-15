"""Export preparation preserves provenance and never writes source resources."""

import io
import hashlib
import tempfile
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, select
from sqlalchemy.pool import StaticPool
from sqlalchemy.orm import Session
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import create_app
from app.api.v1.endpoints.exports import create_export_plan, inspect_export_plan
from app.models import Asset, AssetDiscovery, Category, Dependency, IntegrationItem, IntegrationJob, Package, Project
from app.schemas.export import ExportPlanRequest
from app.services.discovery.service import logical_id
from app.services.export_planning import ExportPlanError, prepare_export_plan
from app.storage import get_storage_provider
from app.storage.local import LocalStorageProvider
from tests.database_helpers import create_test_schema


class ExportPreparationTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                                    poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        create_test_schema(self.engine)
        self.session = self.enterContext(Session(self.engine))
        self.storage = LocalStorageProvider(self.enterContext(tempfile.TemporaryDirectory()))
        self.category = Category(name="Prefabs", slug="prefabs")
        self.project = Project(name="Archived game", project_type="archived_game", installed_packages=[])
        self.other_project = Project(name="Other game", project_type="archived_game", installed_packages=[])
        self.session.add_all([self.category, self.project, self.other_project])
        self.session.flush()
        self.pack_a = self.package("Source A", self.project)
        self.pack_b = self.package("Source B", self.other_project)

    def package(self, name, project):
        row = Package(name=name, project_id=project.id, source_type="unity_project", import_status="completed",
                      storage_key=f"packages/{uuid4()}", total_assets=0)
        self.session.add(row)
        self.session.flush()
        return row

    def asset(self, package, path, data=b"asset", guid=None, sidecar=True, metadata=None):
        key = f"packages/{package.id}/{path}"
        self.storage.save(key, io.BytesIO(data))
        meta_key = key + ".meta" if sidecar else None
        if sidecar:
            self.storage.save(meta_key, io.BytesIO(("guid: " + (guid or uuid4().hex) + "\n").encode()))
        row = Asset(package_id=package.id, category_id=self.category.id, name=path.rsplit("/", 1)[-1],
                    extension="." + path.rsplit(".", 1)[-1].lower(), original_path=path,
                    storage_key=key, meta_storage_key=meta_key, file_size=len(data), unity_guid=guid,
                    sha256=hashlib.sha256(data).hexdigest(),
                    asset_metadata={"dependency_scan": {"status": "scanned"}, **(metadata or {})})
        self.session.add(row)
        self.session.flush()
        return row

    def edge(self, source, target, guid, status="resolved"):
        self.session.add(Dependency(source_asset_id=source.id, target_asset_id=target.id if target else None,
                                    referenced_guid=guid, dependency_type="serialized_guid", resolution_status=status))

    def discover(self, asset):
        row = AssetDiscovery(id=logical_id(asset.id), entry_id=asset.id, package_id=asset.package_id,
                             name=asset.name, kind="vfx", role="primary", confidence="high",
                             evidence={"documentation": []})
        self.session.add(row)
        self.session.flush()
        return row

    def request(self, **kwargs):
        return ExportPlanRequest(**kwargs)

    def test_logical_selection_collects_cycle_shared_dependency_and_metadata_once(self):
        shared_guid = "1" * 32
        root_a = self.asset(self.pack_a, "Assets/Effects/LoftDeathVFX.prefab", b"root a", "a" * 32)
        root_b = self.asset(self.pack_a, "Assets/Characters/Hero.prefab", b"root b", "b" * 32)
        material = self.asset(self.pack_a, "Assets/Materials/Shared.mat", b"shared", shared_guid)
        self.storage.save(f"packages/{self.pack_a.id}/Assets/Effects.meta",
                          io.BytesIO(b"fileFormatVersion: 2\nguid: " + b"f" * 32 + b"\nfolderAsset: yes\n"))
        logical_a, logical_b = self.discover(root_a), self.discover(root_b)
        self.edge(root_a, material, shared_guid)
        self.edge(root_b, material, shared_guid)
        self.edge(material, root_a, root_a.unity_guid)
        self.session.flush()

        original_meta = self.storage.calculate_sha256(root_a.meta_storage_key)
        plan, job = prepare_export_plan(self.session, self.storage,
            self.request(logical_asset_ids=[logical_a.id, logical_b.id], export_format="unitypackage"))

        self.assertIsNone(job)
        self.assertEqual(plan["status"], "prepared")
        self.assertEqual(len(plan["selected_assets"]), 2)
        self.assertEqual(len(plan["required_dependencies"]), 1)
        paths = {item["path"] for item in plan["files"]}
        self.assertIn("Assets/Effects/LoftDeathVFX.prefab.meta", paths)
        self.assertIn("Assets/Effects.meta", paths)
        self.assertEqual(len(paths), plan["file_count"])
        self.assertEqual(self.storage.calculate_sha256(root_a.meta_storage_key), original_meta)
        self.assertEqual(plan["compatibility_assessment"], "not_assessed_serialized_references_only")

    def test_missing_and_ambiguous_references_block_without_guessing(self):
        root = self.asset(self.pack_a, "Assets/Effect.prefab", b"effect", "a" * 32)
        self.discover(root)
        self.edge(root, None, "d" * 32, "missing")
        self.edge(root, None, "e" * 32, "ambiguous")
        self.session.flush()
        plan, _ = prepare_export_plan(self.session, self.storage,
                                      self.request(asset_ids=[root.id]))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertEqual(len(plan["missing_dependencies"]), 1)
        self.assertEqual(len(plan["ambiguous_dependencies"]), 1)
        self.assertEqual(plan["required_dependencies"], [])

    def test_cross_package_path_and_guid_conflicts_are_reported_not_deduplicated_by_hash(self):
        guid = "7" * 32
        first = self.asset(self.pack_a, "Assets/Shared.mat", b"same bytes", guid)
        second = self.asset(self.pack_b, "assets/shared.mat", b"same bytes", guid)
        plan, _ = prepare_export_plan(self.session, self.storage, self.request(asset_ids=[first.id, second.id]))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertEqual({issue["type"] for issue in plan["blocking_issues"]},
                         {"destination_path_conflict", "unity_guid_conflict"})
        self.assertEqual(plan["file_count"], 4)
        self.assertEqual(len({item["asset_id"] for item in plan["files"] if item["kind"] == "asset"}), 2)

    def test_file_and_directory_prefix_collision_blocks_plan(self):
        file = self.asset(self.pack_a, "Assets/Conflict", b"file")
        nested = self.asset(self.pack_b, "Assets/Conflict/child.png", b"nested")
        plan, _ = prepare_export_plan(self.session, self.storage,
                                      self.request(asset_ids=[file.id, nested.id]))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertIn("destination_file_directory_conflict",
                      {issue["type"] for issue in plan["destination_path_conflicts"]})

    def test_missing_sidecar_is_omitted_and_storage_failure_blocks_plan(self):
        asset = self.asset(self.pack_a, "Assets/Standalone.png", b"png", sidecar=False)
        plan, _ = prepare_export_plan(self.session, self.storage, self.request(asset_ids=[asset.id]))
        self.assertEqual([item["kind"] for item in plan["files"]], ["asset"])
        self.assertTrue(plan["ready_for_packaging"])
        self.storage.delete(asset.storage_key)
        plan, _ = prepare_export_plan(self.session, self.storage, self.request(asset_ids=[asset.id]))
        self.assertFalse(plan["ready_for_packaging"])
        self.assertIn("source_file_missing", {issue["type"] for issue in plan["blocking_issues"]})

    def test_available_unity_license_metadata_is_reported(self):
        root = self.asset(self.pack_a, "Assets/Licensed.png", b"png", "8" * 32,
                          metadata={"unity_metadata": {"properties": {"licenseType": "Store"}}})
        plan, _ = prepare_export_plan(self.session, self.storage, self.request(asset_ids=[root.id]))
        self.assertEqual(plan["license_information"], [{
            "asset_id": str(root.id), "path": "Assets/Licensed.png", "license_type": "Store",
            "source": "unity_meta",
        }])

    def test_project_preparation_is_audited_and_inspectable_without_modifying_destination(self):
        target = Project(name="Connected Unity", project_type="unity_project", installed_packages=[])
        self.session.add(target)
        self.session.flush()
        root = self.asset(self.pack_a, "Assets/Standalone.prefab", b"prefab", "c" * 32)
        logical = self.discover(root)
        before = target.local_path
        response = create_export_plan(self.request(logical_asset_ids=[logical.id], export_format="unity_project",
                                                   target_project_id=target.id), self.session, self.storage)
        self.assertIsNotNone(response.plan_id)
        self.assertEqual(response.plan["target_project"]["id"], str(target.id))
        job = self.session.get(IntegrationJob, response.plan_id)
        self.assertEqual(job.status, "prepared")
        self.assertEqual(len(self.session.scalars(select(IntegrationItem).where(
            IntegrationItem.integration_job_id == job.id)).all()), 2)
        inspected = inspect_export_plan(job.id, self.session)
        self.assertEqual(inspected["plan_id"], str(job.id))
        self.assertEqual(self.session.get(Project, target.id).local_path, before)

    def test_request_requires_selection_and_connected_project_for_project_mode(self):
        with self.assertRaises(ValueError):
            self.request()
        with self.assertRaises(ValueError):
            self.request(asset_ids=[uuid4()], export_format="unity_project")
        with self.assertRaises(ExportPlanError):
            prepare_export_plan(self.session, self.storage,
                self.request(asset_ids=[uuid4()]))

    def test_http_plan_endpoint_returns_real_manifest(self):
        root = self.asset(self.pack_a, "Assets/Endpoint.prefab", b"prefab", "9" * 32)
        self.discover(root)
        app = create_app()

        def database_override():
            yield self.session

        app.dependency_overrides[get_db] = database_override
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        client = TestClient(app)
        try:
            response = client.post("/api/v1/exports/plans", json={"asset_ids": [str(root.id)]})
        finally:
            client.close()

        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertIsNone(body["plan_id"])
        self.assertEqual(body["plan"]["selected_assets"][0]["asset_id"], str(root.id))
        self.assertEqual(body["plan"]["file_count"], 2)
        self.assertEqual(body["plan"]["dependency_edges"], [])


if __name__ == "__main__":
    unittest.main()
