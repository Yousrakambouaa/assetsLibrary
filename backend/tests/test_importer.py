"""Archive security, real RAR, persistence and package API integration tests."""

import io
import os
import stat
import struct
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from threading import Event
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch
from uuid import UUID, uuid4

import rarfile
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.config import Settings, settings
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Package
from app.repositories import packages
from app.services.importer.exceptions import (
    ArchiveImportError, ExtractionUnavailableError, ImportInfrastructureError,
    ImportLimitError, ImportTimeoutError, UnsupportedArchiveError,
)
from app.services.importer.extraction import find_seven_zip
from app.services.importer.rar_stream import rar_stream
from app.services.importer.orchestrator import import_archive
from app.services.importer.validation import ExtractionBudget
from app.storage import LocalStorageProvider, StorageDeleteError, StorageWriteError, get_storage_provider
from database_helpers import create_test_schema

FIXTURES = Path(__file__).parent / "fixtures/rar"


def make_zip(entries, compression=zipfile.ZIP_DEFLATED):
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w", compression=compression) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return output.getvalue()


class ImportFixture(unittest.TestCase):
    def setUp(self):
        self.temporary = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="arca-test-")))
        self.storage = LocalStorageProvider(self.temporary / "storage")
        self.engine = create_engine(
            "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
        )
        self.addCleanup(self.engine.dispose)
        create_test_schema(self.engine)
        self.session = self.enterContext(Session(self.engine))
        self.config = Settings()

    def run_import(self, content, filename="Archive.zip"):
        return import_archive(io.BytesIO(content), filename, self.session, self.storage, self.config)

    def failed(self, error, content, filename="Archive.zip"):
        with self.assertRaises(error) as caught:
            self.run_import(content, filename)
        package = self.session.get(Package, caught.exception.package_id)
        self.assertIsNotNone(package)
        self.assertEqual(package.import_status, "failed")
        self.assertEqual(package.total_assets, 0)
        self.assertEqual([p for p in self.storage.root.rglob("*") if p.is_file()], [])
        return caught.exception


class ImporterTests(ImportFixture):
    def test_zip_import_preserves_original_paths_meta_and_archive(self):
        files = {
            "Art Pack/Textures/\u00e9t\u00e9.PNG": b"texture\x00\xff",
            "Art Pack/Textures/\u00e9t\u00e9.PNG.meta": b"guid: untouched\n",
            "Art Pack.meta": b"folderAsset: yes\n",
            "Scripts/never-run.cmd": b"@echo off\nexit 0\n",
        }
        archive = make_zip(files.items())
        package = self.run_import(archive)
        self.assertEqual(package.import_status, "completed")
        self.assertEqual(package.source_type, "zip")
        self.assertEqual(package.total_assets, 2)
        with self.storage.open(f"archives/{package.id}/Archive.zip") as original:
            self.assertEqual(original.read(), archive)
        for key, expected in files.items():
            with self.storage.open(f"packages/{package.id}/{key}") as saved:
                self.assertEqual(saved.read(), expected)
        self.assertEqual(self.session.scalar(select(Package.id)), package.id)

    def test_processing_state_is_committed_before_extraction(self):
        def inspect_processing(*args, **kwargs):
            with Session(self.engine) as other_session:
                row = other_session.scalar(select(Package))
                self.assertEqual(row.import_status, "processing")
                self.assertEqual(row.source_type, "zip")

        with patch("app.services.importer.orchestrator.extract_archive", side_effect=inspect_processing):
            package = self.run_import(make_zip([("file.bin", b"file")]))
        self.assertEqual(package.import_status, "completed")

    def test_successful_import_schedules_discovery_and_preview_preparation(self):
        with patch("app.services.package_previews.schedule_after_index") as schedule:
            package = self.run_import(make_zip([("asset.png", b"not previewable")]))
        self.assertEqual(package.import_status, "completed")
        schedule.assert_called_once_with(package.id)

    def test_empty_zip_and_explicit_directories(self):
        empty = self.run_import(make_zip([]), "Empty.zip")
        self.assertEqual(empty.import_status, "completed")
        nested = self.run_import(make_zip([("folder/", b""), ("folder/file.bin", b"")]))
        self.assertEqual(self.storage.get_size(f"packages/{nested.id}/folder/file.bin"), 0)

    def test_large_zip_is_read_and_saved_in_chunks(self):
        output = io.BytesIO()
        chunk = b"x" * 65536
        with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            with archive.open("large.bin", "w") as member:
                for _ in range(80):
                    member.write(chunk)

        class BoundedSource(io.BytesIO):
            def read(self, size=-1):
                if not 0 < size <= 1024 * 1024:
                    raise AssertionError("Unbounded upload read")
                return super().read(size)

        package = import_archive(
            BoundedSource(output.getvalue()), "Large.zip", self.session, self.storage, self.config
        )
        self.assertEqual(self.storage.get_size(f"packages/{package.id}/large.bin"), 80 * len(chunk))

    def test_signatures_and_extensions_are_both_validated(self):
        for content, name in (
            (b"not an archive", "fake.zip"), (b"MZ" + make_zip([]), "self-extract.zip"),
            (make_zip([]), "mismatch.rar"), (make_zip([]), "file.exe"),
        ):
            with self.subTest(name=name):
                self.failed(UnsupportedArchiveError, content, name)

    def test_malformed_and_truncated_archives(self):
        for content, name in ((b"PK\x03\x04broken", "bad.zip"), (b"Rar!\x1a\x07\x01\x00broken", "bad.rar")):
            with self.subTest(name=name):
                self.failed(ArchiveImportError, content, name)

    def test_unsafe_upload_filename_is_rejected_before_persistence(self):
        for name in ("../file.zip", "C:\\fakepath\\file.zip", "CON.zip", "file.zip:stream"):
            with self.subTest(name=name), self.assertRaises(ArchiveImportError):
                self.run_import(make_zip([]), name)
        self.assertEqual(packages.list_page(self.session, 0, 20)[1], 0)

    def test_unsafe_member_paths_are_rejected(self):
        for name in (
            "../outside", "folder/../../outside", "/absolute", "C:/absolute", "C:drive",
            "\\\\server\\share", "folder\\file", "folder//file", "folder/./file",
            "folder/NUL.txt", "COM1", "folder/file.", "folder/file ", "file:stream", "a?b",
            "CONIN$", "CONOUT$.txt", "CLOCK$",
        ):
            with self.subTest(name=name):
                # Windows zipfile writers normalize backslashes before writing;
                # patch actual archive bytes to exercise a malicious raw name.
                if name == "folder\\file":
                    content = make_zip([("folder/file", b"evil")]).replace(b"folder/file", b"folder\\file")
                else:
                    content = make_zip([(name, b"evil")])
                self.failed(ArchiveImportError, content)
        self.assertFalse((self.temporary / "outside").exists())

    def test_nul_filename_in_central_directory_is_rejected(self):
        content = make_zip([("safeXname.bin", b"safe")]).replace(b"safeXname.bin", b"safe\x00name.bin")
        self.failed(ArchiveImportError, content)

    def test_case_duplicates_unicode_aliases_and_path_conflicts_are_rejected(self):
        for names in (
            ("file.txt", "FILE.txt"), ("file", "file/child"), ("file/child", "file"),
            ("Dir/a", "dir/b"), ("\u00e9.txt", "e\u0301.txt"),
        ):
            with self.subTest(names=names):
                self.failed(ArchiveImportError, make_zip([(name, b"data") for name in names]))

    def test_exact_duplicate_paths_are_rejected(self):
        with self.assertWarns(UserWarning):
            content = make_zip([("same.txt", b"one"), ("same.txt", b"two")])
        self.failed(ArchiveImportError, content)

    def test_zip_symlinks_special_files_and_reparse_points_are_rejected(self):
        for mode, dos_attributes in ((stat.S_IFLNK | 0o777, 0), (stat.S_IFIFO | 0o600, 0), (stat.S_IFREG | 0o600, 0x400)):
            info = zipfile.ZipInfo("link")
            info.create_system = 3
            info.external_attr = (mode << 16) | dos_attributes
            self.failed(ArchiveImportError, make_zip([(info, b"../../outside")]))

    def test_zip_link_metadata_is_rejected(self):
        info = zipfile.ZipInfo("link")
        info.extra = struct.pack("<HH", 0x000D, 0)
        self.failed(UnsupportedArchiveError, make_zip([(info, b"data")]))

    def test_encrypted_zip_is_rejected(self):
        content = bytearray(make_zip([("file.bin", b"data")]))
        for signature, position in ((b"PK\x03\x04", 6), (b"PK\x01\x02", 8)):
            offset = content.index(signature) + position
            struct.pack_into("<H", content, offset, struct.unpack_from("<H", content, offset)[0] | 1)
        error = self.failed(ArchiveImportError, bytes(content))
        self.assertIn("Encrypted", error.message)

    def test_unsupported_zip_compression_is_rejected(self):
        content = bytearray(make_zip([("file.bin", b"data")]))
        struct.pack_into("<H", content, content.index(b"PK\x01\x02") + 10, 99)
        self.failed(UnsupportedArchiveError, bytes(content))

    def test_crc_error_cleans_previously_saved_files_and_original(self):
        content = make_zip([("good.bin", b"good"), ("bad.bin", b"unique-payload")], zipfile.ZIP_STORED)
        self.failed(ArchiveImportError, content.replace(b"unique-payload", b"corrupt-payload"[:14]))

    def test_upload_limit_marks_failed_and_cleans_up(self):
        self.config.IMPORT_MAX_UPLOAD_BYTES = 8
        self.failed(ImportLimitError, b"123456789")

    def test_declared_extracted_size_and_entry_count_limits(self):
        content = make_zip([("a.bin", b"1234"), ("b.bin", b"5678")])
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 7
        self.failed(ImportLimitError, content)
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 100
        self.config.IMPORT_MAX_FILES = 1
        self.failed(ImportLimitError, content)

    def test_running_limit_and_size_mismatch_are_enforced(self):
        budget = ExtractionBudget(5, 10, time.monotonic() + 10)
        with self.assertRaises(ImportLimitError):
            budget.copy_member(io.BytesIO(b"123456"), io.BytesIO(), 6)
        for actual, expected in ((b"123", 2), (b"1", 2)):
            budget = ExtractionBudget(100, 10, time.monotonic() + 10)
            with self.assertRaises(ArchiveImportError):
                budget.copy_member(io.BytesIO(actual), io.BytesIO(), expected)

    def test_import_timeout_marks_failed_and_cleans_up(self):
        with patch("app.services.importer.orchestrator.time.monotonic", side_effect=[0, 9999]):
            self.failed(ImportTimeoutError, make_zip([]))

    def test_storage_failure_cleans_completed_writes(self):
        save = self.storage.save
        calls = 0

        def fail_third_save(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise StorageWriteError("sensitive internal path")
            return save(*args, **kwargs)

        with patch.object(self.storage, "save", side_effect=fail_third_save):
            error = self.failed(ImportInfrastructureError, make_zip([("a", b"a"), ("b", b"b")]))
        self.assertNotIn("sensitive", error.message)

    def test_existing_storage_files_are_never_deleted_on_collision(self):
        package_id = uuid4()
        key = f"archives/{package_id}/Archive.zip"
        self.storage.save(key, io.BytesIO(b"preexisting"))
        with patch("app.services.importer.orchestrator.uuid4", return_value=package_id):
            with self.assertRaises(ImportInfrastructureError):
                self.run_import(make_zip([]))
        with self.storage.open(key) as reader:
            self.assertEqual(reader.read(), b"preexisting")
        self.assertEqual(self.session.get(Package, package_id).import_status, "failed")

    def test_cleanup_failure_is_reported_and_failed_status_is_preserved(self):
        content = make_zip([("../evil", b"evil")])
        with patch.object(self.storage, "delete", side_effect=StorageDeleteError("denied")):
            with self.assertRaises(ImportInfrastructureError) as caught:
                self.run_import(content)
        self.assertIn("cleanup", caught.exception.message)
        self.assertEqual(self.session.get(Package, caught.exception.package_id).import_status, "failed")

    def test_real_rar3_rar5_and_solid_imports(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is not installed.")
        for name in ("rar3-subdirs.rar", "rar5-subdirs.rar", "rar5-solid.rar"):
            with self.subTest(fixture=name):
                package = self.run_import((FIXTURES / name).read_bytes(), name)
                self.assertEqual(package.import_status, "completed")
                self.assertEqual(package.source_type, "rar")
                with rarfile.RarFile(FIXTURES / name) as archive:
                    for member in archive.infolist():
                        if member.is_file():
                            self.assertEqual(self.storage.get_size(f"packages/{package.id}/{member.filename}"), member.file_size)

    def test_real_rar_encryption_links_junctions_and_multivolumes_are_rejected(self):
        for name in (
            "rar5-symlink-win.rar", "rar5-hlink.rar", "rar5-psw.rar",
            "rar3-comment-hpsw.rar", "rar3-vols.part1.rar",
        ):
            with self.subTest(fixture=name):
                self.failed(ArchiveImportError, (FIXTURES / name).read_bytes(), name)

    def test_missing_rar_backend_has_clear_error_and_failed_record(self):
        self.config.SEVEN_ZIP_PATH = self.temporary / "missing-7z.exe"
        error = self.failed(ExtractionUnavailableError, (FIXTURES / "rar5-solid.rar").read_bytes(), "test.rar")
        self.assertIn("SEVEN_ZIP_PATH", error.message)

    def test_rar_timeout_kills_child_process(self):
        killed = Event()
        process = MagicMock()
        process.kill.side_effect = killed.set
        process.stdout.read.side_effect = lambda size: (killed.wait(2), b"")[1]
        process.wait.return_value = -9
        process.poll.side_effect = lambda: -9 if killed.is_set() else None
        budget = ExtractionBudget(100, 10, time.monotonic() + 0.03)
        with patch("app.services.importer.rar_stream.subprocess.Popen", return_value=process):
            with self.assertRaises(ImportTimeoutError):
                with rar_stream(Path("7z"), Path("input.rar"), budget) as source:
                    budget.copy_member(source, io.BytesIO(), 10)
        self.assertTrue(killed.is_set())
        process.stdout.close.assert_called_once()

    def test_rar_member_names_cannot_be_interpreted_as_switches_or_list_files(self):
        process = MagicMock()
        process.wait.return_value = 0
        process.poll.return_value = 0
        include_list = self.temporary / "members.txt"
        with patch("app.services.importer.rar_stream.subprocess.Popen", return_value=process) as popen:
            for name in ("@list.txt", "-option.txt", "folder/file.txt"):
                include_list.write_text(name + "\n", encoding="utf-8")
                with rar_stream(Path("7z"), Path("input.rar"), ExtractionBudget(100, 10, time.monotonic() + 10), include_list=include_list):
                    pass
                args = popen.call_args.args[0]
                self.assertIn(f"-i@{include_list}", args)
                self.assertIn("-spd", args)
                self.assertEqual(include_list.read_text(encoding="utf-8"), name + "\n")
                self.assertNotIn(name, args)
                self.assertFalse(popen.call_args.kwargs["shell"])


class PackageApiTests(ImportFixture):
    def setUp(self):
        super().setUp()
        application = create_app()

        def database():
            with Session(self.engine) as session:
                yield session

        application.dependency_overrides[get_db] = database
        application.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(application))

    def test_api_upload_list_detail_and_pagination(self):
        for name in ("first.zip", "second.zip"):
            response = self.client.post("/api/v1/packages/import", files={"file": (name, make_zip([("a.meta", b"meta")]), "application/zip")})
            self.assertEqual(response.status_code, 201, response.text)
            self.assertEqual(response.json()["import_status"], "completed")
        package_id = response.json()["id"]
        page = self.client.get("/api/v1/packages?offset=1&limit=1")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(page.json()["total"], 2)
        self.assertEqual(len(page.json()["items"]), 1)
        self.assertEqual(self.client.get(f"/api/v1/packages/{package_id}").json()["id"], package_id)

    def test_api_failed_import_is_queryable_and_sanitized(self):
        response = self.client.post("/api/v1/packages/import", files={"file": ("bad.zip", b"bad", "application/zip")})
        self.assertEqual(response.status_code, 415)
        details = self.client.get(f'/api/v1/packages/{response.json()["package_id"]}')
        self.assertEqual(details.status_code, 200)
        self.assertEqual(details.json()["import_status"], "failed")

    def test_api_bad_uuid_missing_package_and_invalid_pagination(self):
        self.assertEqual(self.client.get(f"/api/v1/packages/{uuid4()}").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/packages/not-a-uuid").status_code, 422)
        for query in ("offset=-1", "limit=0", "limit=101"):
            self.assertEqual(self.client.get(f"/api/v1/packages?{query}").status_code, 422)

    def test_api_requires_exactly_one_file_and_no_other_fields(self):
        self.assertEqual(self.client.post("/api/v1/packages/import", json={}).status_code, 415)
        response = self.client.post("/api/v1/packages/import", files={"other": ("a.zip", make_zip([]))})
        self.assertEqual(response.status_code, 422)
        response = self.client.post("/api/v1/packages/import", files=[("file", ("a.zip", b"a")), ("file", ("b.zip", b"b"))])
        self.assertEqual(response.status_code, 400)

    def test_api_file_and_request_body_size_limits(self):
        with patch.object(settings, "IMPORT_MAX_UPLOAD_BYTES", 8):
            response = self.client.post("/api/v1/packages/import", files={"file": ("a.zip", b"123456789")})
        self.assertEqual(response.status_code, 413)
        response = self.client.post("/api/v1/packages/import", content=b"x", headers={"content-length": str(settings.IMPORT_MAX_UPLOAD_BYTES + 65537)})
        self.assertEqual(response.status_code, 413)

    def test_api_streamed_body_without_content_length_is_limited(self):
        with patch.object(settings, "IMPORT_MAX_UPLOAD_BYTES", 8):
            application = create_app()
        application.dependency_overrides[get_db] = lambda: self.session
        application.dependency_overrides[get_storage_provider] = lambda: self.storage
        boundary = "arca-test-boundary"

        def body():
            yield f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.zip"\r\n\r\n'.encode()
            for _ in range(70):
                yield b"x" * 1024
            yield f"\r\n--{boundary}--\r\n".encode()

        with TestClient(application) as client:
            response = client.post("/api/v1/packages/import", content=body(), headers={"content-type": f"multipart/form-data; boundary={boundary}"})
        self.assertEqual(response.status_code, 413, response.text)

    def test_api_database_errors_do_not_expose_diagnostics(self):
        error = OperationalError("SELECT", {}, Exception("sensitive database diagnostics"))
        with patch("app.repositories.packages.list_page", side_effect=error):
            response = self.client.get("/api/v1/packages")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive", response.text)

    def test_upload_is_documented_as_multipart(self):
        schema = self.client.get("/openapi.json").json()
        self.assertIn("multipart/form-data", schema["paths"]["/api/v1/packages/import"]["post"]["requestBody"]["content"])

    def test_malformed_multipart_and_excessive_headers_are_rejected(self):
        for content in (
            b'--arca\r\nContent-Disposition: form-data; name="file"; filename="test.zip"\r\n\r\npartial',
            b'--arca\r\nContent-Disposition: form-data; name="file"; filename="' + b"a" * 17000 + b'.zip"\r\n\r\ndata\r\n--arca--\r\n',
        ):
            response = self.client.post("/api/v1/packages/import", content=content, headers={"content-type": "multipart/form-data; boundary=arca"})
            self.assertEqual(response.status_code, 400)
        self.assertEqual(packages.list_page(self.session, 0, 20)[1], 0)

    def test_api_extraction_limit_returns_failed_package_id(self):
        with patch.object(settings, "IMPORT_MAX_EXTRACTED_BYTES", 2):
            response = self.client.post("/api/v1/packages/import", files={"file": ("a.zip", make_zip([("a", b"123")]))})
        self.assertEqual(response.status_code, 413)
        self.assertEqual(self.client.get(f'/api/v1/packages/{response.json()["package_id"]}').json()["import_status"], "failed")

    def test_api_import_database_failure_returns_safe_503(self):
        error = OperationalError("INSERT", {}, Exception("sensitive diagnostics"))
        with patch("app.repositories.packages.create", side_effect=error):
            response = self.client.post("/api/v1/packages/import", files={"file": ("a.zip", make_zip([]))})
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("sensitive", response.text)

    def test_import_does_not_block_application_health(self):
        started, release = Event(), Event()

        def blocked_import(*args):
            started.set()
            if not release.wait(timeout=5):
                raise AssertionError("Test did not release import worker")
            return import_archive(*args)

        with patch("app.api.v1.endpoints.packages.import_archive", side_effect=blocked_import):
            with ThreadPoolExecutor(max_workers=2) as executor:
                upload = executor.submit(self.client.post, "/api/v1/packages/import", files={"file": ("a.zip", make_zip([]))})
                try:
                    self.assertTrue(started.wait(timeout=2))
                    health = executor.submit(self.client.get, "/api/v1/health")
                    self.assertEqual(health.result(timeout=2).status_code, 200)
                finally:
                    release.set()
                self.assertEqual(upload.result(timeout=5).status_code, 201)


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for transactional PostgreSQL integration.")
class PostgreSQLImportTests(unittest.TestCase):
    def test_real_postgresql_records_are_committed_within_rollback_only_test_transaction(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-postgres-test-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            ids = []
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        package = import_archive(io.BytesIO(make_zip([("file.meta", b"meta")])), "test.zip", session, storage, Settings())
                        ids.append(package.id)
                        self.assertEqual(session.get(Package, package.id).import_status, "completed")
                        with self.assertRaises(ArchiveImportError) as caught:
                            import_archive(io.BytesIO(b"bad"), "bad.zip", session, storage, Settings())
                        ids.append(caught.exception.package_id)
                        self.assertEqual(session.get(Package, ids[-1]).import_status, "failed")
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertEqual(verification.scalars(select(Package).where(Package.id.in_(ids))).all(), [])
