"""Read-only Unity source snapshots, archive reuse, API and persistence tests."""

import io
import json
import os
import struct
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import DefaultClause, JSON, MetaData, create_engine, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings, settings
from app.core.paths import REPOSITORY_ROOT
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Package, Project
from app.services.importer.exceptions import ArchiveImportError, ExtractionUnavailableError, ImportInfrastructureError, ImportLimitError
from app.services.importer.extraction import find_seven_zip
from app.services.unity.importer import import_archived_project, import_local_project
from app.services.unity.local import LocalImportNotAllowedError
from app.storage import LocalStorageProvider, StorageWriteError, get_storage_provider


def project_files(version="2022.3.10f1"):
    return {
        "Assets/Example.txt": b"original asset\x00\xff",
        "Assets/Example.txt.meta": b"fileFormatVersion: 2\nguid: unchanged\n",
        "Assets/Folder.meta": b"folderAsset: yes\n",
        "Assets.meta": b"folderAsset: yes\n",
        "Packages/manifest.json": json.dumps({"dependencies": {
            "com.unity.render-pipelines.universal": "14.0.11",
            "com.studio.local": "file:../../ExternalPackage",
        }}).encode(),
        "Packages/packages-lock.json": b'{"dependencies": {}}',
        "ProjectSettings/ProjectVersion.txt": f"m_EditorVersion: {version}\n".encode(),
        "ProjectSettings/ProjectSettings.asset": b"PlayerSettings:\n  productName: Test Game\n",
        "ProjectSettings/GraphicsSettings.asset": b"GraphicsSettings:\n  m_CustomRenderPipeline: {fileID: 0}\n",
    }


def zip_project(files, prefix="", directories=()):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for directory in directories:
            archive.writestr(prefix + directory.rstrip("/") + "/", b"")
        for name, content in files.items():
            archive.writestr(prefix + name, content)
    return output.getvalue()


def stored_rar_project(files):
    """Generate a minimal real RAR3 stored-data archive for this project's fixtures."""
    def header(kind, flags, payload):
        body = struct.pack("<BHH", kind, flags, 7 + len(payload)) + payload
        return struct.pack("<H", zlib.crc32(body) & 65535) + body

    result = bytearray(b"Rar!\x1a\x07\x00")
    result.extend(header(0x73, 0, b"\x00" * 6))
    for name, content in files.items():
        encoded = name.encode("ascii")
        fields = struct.pack(
            "<LLBLLBBHL", len(content), len(content), 2,
            zlib.crc32(content) & 0xFFFFFFFF, 0, 20, 0x30, len(encoded), 0x20,
        )
        result.extend(header(0x74, 0x8000, fields + encoded))
        result.extend(content)
    result.extend(header(0x7B, 0, b""))
    return bytes(result)


class UnityFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="arca-unity-test-")))
        self.allowed = self.temporary / "allowed"
        self.allowed.mkdir()
        self.storage = LocalStorageProvider(self.temporary / "storage")
        self.config = Settings(UNITY_IMPORT_ALLOWED_ROOTS=[self.allowed])
        self.engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(self.engine.dispose)
        # Adapt copies of the two tables for disposable SQLite tests. The mapped
        # PostgreSQL models and their metadata are never changed.
        tables = MetaData()
        Project.__table__.to_metadata(tables)
        Package.__table__.to_metadata(tables)
        column = tables.tables["projects"].c.installed_packages
        column.type = JSON()
        column.server_default = DefaultClause(text("'[]'"))
        tables.create_all(self.engine)
        self.session = self.enterContext(Session(self.engine))

    def local_project(self, name="OriginalProject", files=None):
        root = self.allowed / name
        root.mkdir()
        (root / "Assets").mkdir()
        for key, content in (project_files() if files is None else files).items():
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        return root

    def run_local(self, root):
        return import_local_project(str(root), self.session, self.storage, self.config)

    def run_archive(self, content, name="Source.zip"):
        return import_archived_project(io.BytesIO(content), name, self.session, self.storage, self.config)

    def count(self, model):
        return self.session.scalar(select(func.count()).select_from(model))

    def assert_no_stored_files(self):
        self.assertEqual([path for path in self.storage.root.rglob("*") if path.is_file()], [])

    def directory_link(self, link, target):
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            import _winapi
            _winapi.CreateJunction(str(target), str(link))


class UnityImportTests(UnityFixture):
    def test_local_project_preserves_sources_and_registers_associated_package(self):
        files = project_files()
        root = self.local_project(files=files)
        before = {key: ((root / key).read_bytes(), (root / key).stat().st_mtime_ns) for key in files}
        project = self.run_local(root)
        self.assertEqual(project.name, "Test Game")
        self.assertEqual(project.project_type, "archived_game")
        self.assertEqual(project.local_path, str(root))
        self.assertEqual(project.unity_version, "2022.3.10f1")
        self.assertEqual(project.render_pipeline, "builtin")
        self.assertEqual(project.installed_packages[1], {"name": "com.studio.local", "version": "file:../../ExternalPackage"})
        package = project.packages[0]
        self.assertEqual(package.project_id, project.id)
        self.assertEqual(package.source_type, "unity_project_local")
        self.assertEqual(package.import_status, "completed")
        self.assertEqual(package.total_assets, 0)
        for key, original in before.items():
            with self.storage.open(f"packages/{package.id}/{key}") as reader:
                self.assertEqual(reader.read(), original[0])
            self.assertEqual(((root / key).read_bytes(), (root / key).stat().st_mtime_ns), original)
        self.assertEqual(self.count(Project), 1)
        self.assertEqual(self.count(Package), 1)

    def test_generated_roots_are_excluded_without_dropping_named_asset_folders(self):
        files = project_files()
        generated = {f"{name}/cache.bin": b"generated" for name in ("Library", "Temp", "Logs", "obj", "UserSettings")}
        files.update(generated)
        files["README.txt"] = b"not a source resource"
        files["Assets/Temp/real-asset.bin"] = b"source asset"
        root = self.local_project(files=files)
        project = self.run_local(root)
        prefix = f"packages/{project.packages[0].id}"
        for key in generated:
            self.assertFalse(self.storage.exists(f"{prefix}/{key}"))
            self.assertEqual((root / key).read_bytes(), b"generated")
        self.assertFalse(self.storage.exists(f"{prefix}/README.txt"))
        self.assertTrue(self.storage.exists(f"{prefix}/Assets/Temp/real-asset.bin"))

    def test_invalid_source_markers_are_rejected_without_registration(self):
        for index, missing in enumerate(("Assets", "ProjectSettings/ProjectVersion.txt", "Packages/manifest.json")):
            files = project_files()
            files = {key: value for key, value in files.items() if key != missing and not key.startswith(missing + "/")}
            root = self.local_project(str(index), files)
            if missing == "Assets":
                (root / "Assets").rmdir()
            with self.subTest(missing=missing), self.assertRaises(ArchiveImportError):
                self.run_local(root)
        self.assertEqual(self.count(Project), 0)
        self.assertEqual(self.count(Package), 0)
        self.assert_no_stored_files()

    def test_invalid_version_and_manifests_are_rejected(self):
        cases = (
            ("ProjectSettings/ProjectVersion.txt", b"not a version"),
            ("Packages/manifest.json", b"broken"),
            ("Packages/manifest.json", b"[]"),
            ("Packages/manifest.json", b'{"dependencies": {"a": 5}}'),
            ("Packages/manifest.json", b'{"dependencies": {}, "dependencies": {}}'),
            ("Packages/manifest.json", b'{"dependencies": {}, "bad": NaN}'),
        )
        for index, (key, value) in enumerate(cases):
            files = project_files()
            files[key] = value
            with self.subTest(index=index), self.assertRaises(ArchiveImportError):
                self.run_local(self.local_project(str(index), files))
        self.assertEqual(self.count(Project), 0)

    def test_legacy_project_without_packages_manifest(self):
        files = {key: value for key, value in project_files("5.6.7f1").items() if not key.startswith("Packages/")}
        project = self.run_local(self.local_project(files=files))
        self.assertEqual(project.unity_version, "5.6.7f1")
        self.assertEqual(project.installed_packages, [])

    def test_unity_six_version_and_quoted_product_name(self):
        files = project_files("6000.0.30f1")
        files["ProjectSettings/ProjectSettings.asset"] = "PlayerSettings:\n  productName: 'Studio''s \u00e9t\u00e9'\n".encode()
        project = self.run_local(self.local_project(files=files))
        self.assertEqual(project.name, "Studio's \u00e9t\u00e9")
        self.assertEqual(project.unity_version, "6000.0.30f1")

    def test_project_name_falls_back_to_directory_name(self):
        files = project_files()
        del files["ProjectSettings/ProjectSettings.asset"]
        self.assertEqual(self.run_local(self.local_project("FallbackName", files)).name, "FallbackName")

    def test_render_pipeline_is_conservative(self):
        cases = (
            (None, None, None),
            (b"m_CustomRenderPipeline: {fileID: 11400000, guid: ignored, type: 2}\n", None, "scriptable"),
            (b"m_CustomRenderPipeline: {fileID: 0}\n", b"customRenderPipeline: {fileID: 11400000}\n", None),
            (b"m_CustomRenderPipeline: {fileID: 0}\n", b"customRenderPipeline: {fileID: 0}\n", "builtin"),
        )
        for index, (graphics, quality, expected) in enumerate(cases):
            files = project_files()
            files.pop("ProjectSettings/GraphicsSettings.asset")
            if graphics is not None:
                files["ProjectSettings/GraphicsSettings.asset"] = graphics
            if quality is not None:
                files["ProjectSettings/QualitySettings.asset"] = quality
            project = self.run_local(self.local_project(str(index), files))
            self.assertEqual(project.render_pipeline, expected)

    def test_local_imports_default_to_disabled_and_deny_outside_roots_before_io(self):
        self.config.UNITY_IMPORT_ALLOWED_ROOTS = []
        with self.assertRaises(LocalImportNotAllowedError):
            self.run_local(self.temporary / "private")
        self.config.UNITY_IMPORT_ALLOWED_ROOTS = [self.allowed]
        with patch("app.services.unity.local.assert_no_links") as probe:
            with self.assertRaises(LocalImportNotAllowedError):
                self.run_local(self.temporary / "private")
            probe.assert_not_called()
        with self.assertRaises(LocalImportNotAllowedError):
            self.run_local(Path("relative/project"))
        with self.assertRaises(LocalImportNotAllowedError):
            self.run_local(self.allowed / ".." / "private")

    def test_directory_symlink_junction_and_symlink_root_are_rejected(self):
        root = self.local_project()
        outside = self.temporary / "outside"
        outside.mkdir()
        self.directory_link(root / "Assets/escape", outside)
        with self.assertRaises(ArchiveImportError):
            self.run_local(root)
        link = self.allowed / "linked-project"
        self.directory_link(link, outside)
        with self.assertRaises(ArchiveImportError):
            self.run_local(link)
        self.assertEqual(self.count(Project), 0)
        self.assert_no_stored_files()

    def test_symlink_in_configured_root_is_rejected(self):
        real = self.local_project()
        alias = self.temporary / "alias"
        self.directory_link(alias, self.allowed)
        self.config.UNITY_IMPORT_ALLOWED_ROOTS = [alias]
        with self.assertRaises(ArchiveImportError):
            self.run_local(alias / real.name)

    def test_source_hardlinks_are_rejected(self):
        root = self.local_project()
        outside = self.temporary / "external.bin"
        outside.write_bytes(b"external")
        os.link(outside, root / "Assets/link.bin")
        with self.assertRaises(ArchiveImportError):
            self.run_local(root)
        self.assert_no_stored_files()

    def test_local_source_change_during_import_fails_and_cleans_up(self):
        root = self.local_project()
        save = self.storage.save
        calls = 0

        def changed_source(*args, **kwargs):
            nonlocal calls
            result = save(*args, **kwargs)
            calls += 1
            if calls == 1:
                (root / "Assets/Example.txt").write_bytes(b"changed after scan")
            return result

        with patch.object(self.storage, "save", side_effect=changed_source):
            with self.assertRaises(ArchiveImportError):
                self.run_local(root)
        self.assertEqual(self.count(Project), 0)
        self.assertEqual(self.session.scalar(select(Package)).import_status, "failed")
        self.assert_no_stored_files()

    def test_local_storage_failure_cleans_up_and_preserves_source(self):
        root = self.local_project()
        save = self.storage.save
        calls = 0

        def failed_save(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise StorageWriteError("internal storage diagnostics")
            return save(*args, **kwargs)

        with patch.object(self.storage, "save", side_effect=failed_save):
            with self.assertRaises(ImportInfrastructureError):
                self.run_local(root)
        self.assertEqual(self.count(Project), 0)
        self.assertEqual((root / "Assets/Example.txt").read_bytes(), project_files()["Assets/Example.txt"])
        self.assert_no_stored_files()

    def test_oversized_unity_metadata_is_rejected_and_archive_files_are_cleaned(self):
        files = project_files()
        files["Packages/manifest.json"] = b" " * (2 * 1024 * 1024 + 1)
        with self.assertRaises(ImportLimitError):
            self.run_archive(zip_project(files))
        self.assertEqual(self.count(Project), 0)
        self.assert_no_stored_files()

    def test_storage_inside_original_project_is_rejected(self):
        root = self.local_project()
        unsafe_destination = LocalStorageProvider(root / "ExportedStorage")
        with self.assertRaises(ArchiveImportError):
            import_local_project(str(root), self.session, unsafe_destination, self.config)
        self.assertEqual(self.count(Package), 0)

    def test_local_file_count_and_size_limits(self):
        root = self.local_project()
        self.config.IMPORT_MAX_FILES = 1
        with self.assertRaises(ImportLimitError):
            self.run_local(root)
        self.config.IMPORT_MAX_FILES = 100
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 1
        with self.assertRaises(ImportLimitError):
            self.run_local(root)
        self.assert_no_stored_files()

    def test_wrapped_zip_project_preserves_meta_and_archive_provenance(self):
        files = project_files()
        files["Library/cache.bin"] = b"ignored generated data"
        project = self.run_archive(zip_project(files, "Wrapper/Game/"))
        package = project.packages[0]
        self.assertEqual(project.project_type, "archived_game")
        self.assertEqual(package.source_type, "unity_project_zip")
        self.assertEqual(project.local_path, f"archive:{package.storage_key}#Wrapper/Game")
        self.assertTrue(self.storage.exists(package.storage_key))
        self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Example.txt.meta"))
        self.assertFalse(self.storage.exists(f"packages/{package.id}/Wrapper/Game/Assets/Example.txt"))
        self.assertFalse(self.storage.exists(f"packages/{package.id}/Library/cache.bin"))

    def test_archive_generated_data_is_not_charged_to_extracted_size_budget(self):
        files = project_files()
        files["Library/huge-cache.bin"] = b"x" * 100_000
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 4096
        self.assertEqual(self.run_archive(zip_project(files)).name, "Test Game")

    def test_archive_root_project_and_empty_assets_directory(self):
        files = {key: value for key, value in project_files().items() if not key.startswith("Assets/")}
        project = self.run_archive(zip_project(files, directories=["Assets"]))
        self.assertEqual(project.name, "Test Game")

    def test_archive_requires_an_unambiguous_unity_source_project(self):
        valid = project_files()
        cases = (
            {"Assets/file.bin": b"a"},
            {f"one/{key}": value for key, value in valid.items()} | {f"two/{key}": value for key, value in valid.items()},
        )
        for files in cases:
            with self.assertRaises(ArchiveImportError):
                self.run_archive(zip_project(files))
        self.assertEqual(self.count(Project), 0)
        self.assertTrue(all(row.import_status == "failed" for row in self.session.scalars(select(Package))))
        self.assert_no_stored_files()

    def test_archive_invalid_metadata_rolls_back_project_and_cleans_files(self):
        files = project_files()
        files["Packages/manifest.json"] = b"invalid"
        with self.assertRaises(ArchiveImportError) as error:
            self.run_archive(zip_project(files))
        self.assertEqual(self.count(Project), 0)
        package = self.session.get(Package, error.exception.package_id)
        self.assertIsNone(package.project_id)
        self.assertEqual(package.import_status, "failed")
        self.assert_no_stored_files()

    def test_project_registration_failure_rolls_back_without_orphans(self):
        from app.services.unity.importer import _register

        def broken_registration(*args):
            _register(*args)
            raise RuntimeError("private database diagnostics")

        with patch("app.services.unity.importer._register", side_effect=broken_registration):
            with self.assertRaises(ImportInfrastructureError):
                self.run_archive(zip_project(project_files()))
        self.assertEqual(self.count(Project), 0)
        self.assertIsNone(self.session.scalar(select(Package)).project_id)
        self.assert_no_stored_files()

    def test_unsafe_unselected_archive_entries_are_still_rejected(self):
        files = project_files()
        files["Library/../../escape.bin"] = b"evil"
        with self.assertRaises(ArchiveImportError):
            self.run_archive(zip_project(files))
        self.assert_no_stored_files()

    def test_real_rar_unity_project_reuses_seven_zip_backend(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable.")
        files = project_files()
        files["Library/cache.bin"] = b"generated"
        project = self.run_archive(stored_rar_project(files), "UnitySource.rar")
        self.assertEqual(project.unity_version, "2022.3.10f1")
        package = project.packages[0]
        self.assertEqual(package.source_type, "unity_project_rar")
        self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Example.txt.meta"))
        self.assertFalse(self.storage.exists(f"packages/{package.id}/Library/cache.bin"))

    def test_allowed_roots_are_resolved_relative_to_repository(self):
        config = Settings(UNITY_IMPORT_ALLOWED_ROOTS=["UnitySources"])
        self.assertEqual(config.UNITY_IMPORT_ALLOWED_ROOTS, [REPOSITORY_ROOT / "UnitySources"])


class UnityApiTests(UnityFixture):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.object(settings, "UNITY_IMPORT_ALLOWED_ROOTS", [self.allowed]))
        app = create_app()

        def database():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def test_local_archive_list_and_details_endpoints(self):
        local = self.client.post("/api/v1/projects/import", json={"path": str(self.local_project())})
        self.assertEqual(local.status_code, 201, local.text)
        self.assertEqual(local.json()["project_type"], "archived_game")
        self.assertEqual(local.json()["packages"][0]["import_status"], "completed")
        archive = self.client.post("/api/v1/projects/import/archive", files={"file": ("Source.zip", zip_project(project_files()))})
        self.assertEqual(archive.status_code, 201, archive.text)
        page = self.client.get("/api/v1/projects?offset=1&limit=1")
        self.assertEqual(page.json()["total"], 2)
        self.assertEqual(len(page.json()["items"]), 1)
        detail = self.client.get(f'/api/v1/projects/{local.json()["id"]}')
        self.assertEqual(detail.json()["id"], local.json()["id"])

    def test_connected_destination_projects_are_distinguishable_and_filterable(self):
        destination = Project(name="Connected Destination", project_type="unity_project", installed_packages=[])
        self.session.add(destination)
        self.session.commit()
        response = self.client.post("/api/v1/projects/import", json={"path": str(self.local_project())})
        self.assertEqual(response.status_code, 201)
        sources = self.client.get("/api/v1/projects?project_type=archived_game").json()
        targets = self.client.get("/api/v1/projects?project_type=unity_project").json()
        self.assertEqual(sources["total"], 1)
        self.assertEqual(targets["total"], 1)
        self.assertEqual(targets["items"][0]["id"], str(destination.id))

    def test_local_import_cannot_request_connected_destination_type(self):
        response = self.client.post("/api/v1/projects/import", json={"path": str(self.local_project()), "project_type": "unity_project"})
        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.count(Project), 0)

    def test_unsafe_destination_is_rejected_before_storage_initialization(self):
        root = self.local_project()
        destination = root / "StorageOutput"
        with patch.object(settings, "STORAGE_ROOT", destination):
            response = self.client.post("/api/v1/projects/import", json={"path": str(root)})
        self.assertEqual(response.status_code, 422)
        self.assertFalse(destination.exists())

    def test_local_api_denies_arbitrary_paths_and_disabled_roots(self):
        response = self.client.post("/api/v1/projects/import", json={"path": str(self.temporary / "private")})
        self.assertEqual(response.status_code, 403)

    def test_unsafe_local_path_components_return_validation_errors(self):
        for suffix in ("bad\x00name", "bad.", "CON"):
            response = self.client.post("/api/v1/projects/import", json={"path": str(self.allowed / suffix)})
            self.assertEqual(response.status_code, 422)
        self.assertNotIn(str(self.temporary), response.text)
        with patch.object(settings, "UNITY_IMPORT_ALLOWED_ROOTS", []):
            response = self.client.post("/api/v1/projects/import", json={"path": str(self.allowed)})
        self.assertEqual(response.status_code, 403)

    def test_invalid_project_and_archive_have_clear_error_responses(self):
        root = self.local_project(files={})
        response = self.client.post("/api/v1/projects/import", json={"path": str(root)})
        self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/v1/projects/import/archive", files={"file": ("bad.zip", b"bad")})
        self.assertEqual(response.status_code, 415)
        self.assertIsNotNone(response.json()["package_id"])

    def test_archive_upload_size_limit_applies_before_multipart_spooling(self):
        response = self.client.post("/api/v1/projects/import/archive", content=b"x", headers={"content-length": str(settings.IMPORT_MAX_UPLOAD_BYTES + 65537)})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.count(Project), 0)

    def test_pagination_uuid_and_missing_project_validation(self):
        self.assertEqual(self.client.get(f"/api/v1/projects/{uuid4()}").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/projects/invalid").status_code, 422)
        for query in ("offset=-1", "limit=0", "limit=101", "project_type=wrong"):
            self.assertEqual(self.client.get(f"/api/v1/projects?{query}").status_code, 422)

    def test_project_database_errors_are_sanitized(self):
        failure = OperationalError("SELECT", {}, Exception("sensitive diagnostics"))
        with patch("app.repositories.projects.list_page", side_effect=failure):
            response = self.client.get("/api/v1/projects")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive", response.text)

    def test_new_import_endpoints_are_documented(self):
        schema = self.client.get("/openapi.json").json()
        self.assertIn("application/json", schema["paths"]["/api/v1/projects/import"]["post"]["requestBody"]["content"])
        self.assertIn("multipart/form-data", schema["paths"]["/api/v1/projects/import/archive"]["post"]["requestBody"]["content"])


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class UnityPostgreSQLTests(unittest.TestCase):
    def test_postgresql_project_package_registration_uses_existing_schema_and_rolls_back(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-unity-postgres-") as temporary:
            root = Path(temporary)
            source = root / "Source"
            source.mkdir()
            for key, value in project_files().items():
                path = source / key
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(value)
            storage = LocalStorageProvider(root / "storage")
            config = Settings(UNITY_IMPORT_ALLOWED_ROOTS=[root])
            ids = []
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        for project in (
                            import_local_project(str(source), session, storage, config),
                            import_archived_project(io.BytesIO(zip_project(project_files())), "Source.zip", session, storage, config),
                        ):
                            ids.append(project.id)
                            self.assertEqual(project.project_type, "archived_game")
                            self.assertEqual(project.installed_packages[0]["name"], "com.unity.render-pipelines.universal")
                            self.assertEqual(project.packages[0].project_id, project.id)
                            self.assertEqual(project.packages[0].import_status, "completed")
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertEqual(verification.scalars(select(Project).where(Project.id.in_(ids))).all(), [])
