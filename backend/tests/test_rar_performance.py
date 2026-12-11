"""Single-process RAR extraction, wall-clock bounds, cleanup and large-pack checks."""

import io
import json
import os
import subprocess
import tempfile
import time
import unittest
import zlib
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from uuid import uuid4

import rarfile
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Dependency, Package, Project
from app.services.importer.exceptions import ArchiveImportError, ExtractionUnavailableError, ImportInfrastructureError, ImportLimitError, ImportTimeoutError
from app.services.importer.extraction import extract_archive, find_seven_zip
from app.services.importer.orchestrator import import_archive
from app.services.importer.rar_stream import _MemberReader, extract_rar_plan, rar_stream
from app.services.importer.validation import ExtractionBudget
from app.storage import LocalStorageProvider, StorageWriteError, get_storage_provider
from test_importer import FIXTURES, ImportFixture, make_zip
from test_unity_import import stored_rar_project


def process_for(data: bytes, *, code=0):
    process = MagicMock()
    process.stdout = io.BytesIO(data)
    process.wait.return_value = code
    process.poll.return_value = code
    return process


class RarBatchTests(ImportFixture):
    def budget(self, max_bytes=1024 * 1024, max_files=10_000):
        return ExtractionBudget(max_bytes, max_files, time.monotonic() + 10)

    def direct(self, content, *, process=None, selector=None, budget=None):
        path = self.temporary / "input.rar"
        path.write_bytes(content)
        written = []
        with patch("app.services.importer.extraction.find_seven_zip", return_value=Path("7z")), patch(
            "app.services.importer.rar_stream.subprocess.Popen", return_value=process
        ) as launch:
            extract_archive(path, "rar", self.storage, "packages/test", budget or self.budget(), None, written, select_files=selector)
        return written, launch

    def test_thousands_of_files_use_one_decoder_process(self):
        files = {f"Assets/f{index}.txt": f"bytes-{index}".encode() for index in range(1500)}
        process = process_for(b"".join(files.values()))
        written, launch = self.direct(stored_rar_project(files), process=process)
        self.assertEqual((len(written), launch.call_count), (1500, 1))
        self.assertEqual(launch.call_args.args[0].count("x"), 1)
        self.assertNotIn("-o", " ".join(launch.call_args.args[0]))
        for name in ("Assets/f0.txt", "Assets/f1499.txt"):
            with self.storage.open("packages/test/" + name) as stream:
                self.assertEqual(stream.read(), files[name])
        self.assertTrue(process.stdout.closed)

    def test_single_stream_reconstructs_empty_binary_and_meta_files(self):
        files = {"empty": b"", "asset.bin": bytes(range(256)), "asset.bin.meta": b"guid: " + b"a" * 32}
        self.direct(stored_rar_project(files), process=process_for(b"".join(files.values())))
        for name, expected in files.items():
            with self.storage.open("packages/test/" + name) as stream:
                self.assertEqual(stream.read(), expected)

    def test_selection_uses_utf8_list_preserves_order_and_never_writes_excluded_files(self):
        files = {"Library/huge.bin": b"x" * 1000, "Assets/@data.txt": b"keep", "Assets/-option.txt": b"also"}
        observed = {}
        def launch(arguments, **kwargs):
            list_path = Path(next(value[3:] for value in arguments if value.startswith("-i@")))
            observed["path"] = list_path
            observed["content"] = list_path.read_text(encoding="utf-8")
            observed["args"] = arguments
            return process_for(b"keepalso")
        path = self.temporary / "input.rar"
        path.write_bytes(stored_rar_project(files))
        with patch("app.services.importer.extraction.find_seven_zip", return_value=Path("7z")), patch(
            "app.services.importer.rar_stream.subprocess.Popen", side_effect=launch
        ) as popen:
            extract_archive(path, "rar", self.storage, "packages/test", self.budget(max_bytes=8), None, [],
                            select_files=lambda names, dirs: {name: name for name in reversed(names) if name.startswith("Assets/")})
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(observed["content"], "Assets/@data.txt\nAssets/-option.txt\n")
        self.assertIn("-spd", observed["args"])
        self.assertIn("-ssc", observed["args"])
        self.assertFalse(observed["path"].exists())
        self.assertFalse(self.storage.exists("packages/test/Library/huge.bin"))

    def test_crc_mismatch_rejects_reordered_or_corrupt_stream(self):
        files = {"one": b"one", "two": b"two"}
        with self.assertRaises(ArchiveImportError):
            self.direct(stored_rar_project(files), process=process_for(b"twoone"))
        self.assertFalse(list(self.storage.list_files("packages/test")))

    def test_short_and_excess_output_are_rejected_without_unbounded_reads(self):
        for output in (b"ab", b"abcd"):
            with self.subTest(output=output), self.assertRaises(ArchiveImportError):
                self.direct(stored_rar_project({"file": b"abc"}), process=process_for(output))
            # Direct extraction is a transaction participant; the workflow owns
            # compensating deletion of any files already saved before failure.
            for key in self.storage.list_files("packages/test"):
                self.storage.delete(key)

    def test_subprocess_exit_failure_is_not_accepted_after_complete_bytes(self):
        with self.assertRaises(ArchiveImportError):
            self.direct(stored_rar_project({"file": b"abc"}), process=process_for(b"abc", code=2))

    def test_unsafe_and_duplicate_names_are_rejected_before_any_process_launch(self):
        for files in ({"../escape": b"x"}, {"/absolute": b"x"}, {"CON.txt": b"x"}, {"a\nname": b"x"},
                      {"File": b"a", "file": b"b"}, {"a": b"x", "a/child": b"y"}):
            path = self.temporary / "bad.rar"
            path.write_bytes(stored_rar_project(files))
            with patch("app.services.importer.rar_stream.subprocess.Popen") as launch:
                with self.assertRaises(ArchiveImportError):
                    extract_archive(path, "rar", self.storage, "packages/test", self.budget(), None, [])
            launch.assert_not_called()

    def test_declared_size_and_file_count_limits_apply_before_launch(self):
        for budget in (self.budget(max_bytes=5), self.budget(max_files=1)):
            with self.assertRaises(ImportLimitError):
                self.direct(stored_rar_project({"a": b"abc", "b": b"def"}), process=process_for(b"abcdef"), budget=budget)

    def test_member_slices_obey_chunk_limit_and_verify_blake2sp(self):
        content = b"content" * 100_000
        info = SimpleNamespace(file_size=len(content), CRC=zlib.crc32(content), blake2sp_hash=rarfile.Blake2SP(content).digest())
        class Reader(io.BytesIO):
            def read(self, size=-1):
                if not 0 < size <= 1024 * 1024:
                    raise AssertionError("Unbounded read")
                return super().read(size)
        reader = _MemberReader(Reader(content + b"next member"), info)
        result = io.BytesIO()
        budget = self.budget()
        budget.copy_member(reader, result, info.file_size)
        reader.verify(info)
        self.assertEqual(result.getvalue(), content)
        large = b"x" * (2 * 1024 * 1024)
        large_info = SimpleNamespace(file_size=len(large), CRC=zlib.crc32(large), blake2sp_hash=None)
        bounded = _MemberReader(Reader(large), large_info)
        self.assertEqual(len(bounded.read(-1)), 1024 * 1024)
        info.blake2sp_hash = b"bad" * 10
        with self.assertRaises(ArchiveImportError):
            reader.verify(info)

    def test_running_extracted_byte_limit_is_still_enforced(self):
        content = b"123456"
        info = SimpleNamespace(file_size=6, CRC=zlib.crc32(content), blake2sp_hash=None)
        with self.assertRaises(ImportLimitError):
            self.budget(max_bytes=5).copy_member(_MemberReader(io.BytesIO(content), info), io.BytesIO(), 6)

    def test_timeout_kills_single_decoder_closes_reader_and_uses_503(self):
        killed = Event()
        process = MagicMock()
        process.kill.side_effect = killed.set
        process.stdout.read.side_effect = lambda size: (killed.wait(2), b"")[1]
        process.wait.return_value = -9
        process.poll.side_effect = lambda: -9 if killed.is_set() else None
        with patch("app.services.importer.rar_stream.subprocess.Popen", return_value=process):
            with self.assertRaises(ImportTimeoutError) as caught:
                with rar_stream(Path("7z"), Path("input.rar"), ExtractionBudget(100, 10, time.monotonic() + .03)) as source:
                    source.read(1)
        self.assertEqual(caught.exception.status_code, 503)
        self.assertTrue(killed.is_set())
        process.stdout.close.assert_called_once()
        process.wait.assert_called()

    def test_expired_budget_does_not_launch_process(self):
        with patch("app.services.importer.rar_stream.subprocess.Popen") as launch:
            with self.assertRaises(ImportTimeoutError):
                with rar_stream(Path("7z"), Path("input.rar"), ExtractionBudget(100, 10, time.monotonic() - 1)):
                    pass
        launch.assert_not_called()

    def test_extraction_duration_is_logged_on_success_and_timeout_without_paths(self):
        content = stored_rar_project({"a": b"a"})
        with self.assertLogs("app.services.importer.extraction", level="INFO") as logs:
            self.direct(content, process=process_for(b"a"))
        self.assertIn("duration_seconds=", " ".join(logs.output))
        self.assertIn("status=completed", " ".join(logs.output))
        self.assertIn("mode=single_stream", " ".join(logs.output))
        self.assertNotIn(str(self.temporary), " ".join(logs.output))
        with self.assertLogs("app.services.importer.extraction", level="INFO") as logs:
            with self.assertRaises(ImportTimeoutError):
                self.direct(content, process=process_for(b"a"), budget=ExtractionBudget(100, 10, time.monotonic() - 1))
        self.assertIn("status=timed_out", " ".join(logs.output))

    def test_separate_extraction_timeout_starts_after_upload_staging(self):
        self.config.IMPORT_TIMEOUT_SECONDS = 1
        self.config.IMPORT_EXTRACTION_TIMEOUT_SECONDS = 900
        observed = []
        def extract(*args, **kwargs):
            observed.append(args[4].deadline)
        # Upload staging consumes its own budget before archive extraction starts.
        with patch("app.services.importer.orchestrator.time.monotonic", side_effect=[100, 100, 100, 101]), patch(
            "app.services.importer.orchestrator.extract_archive", side_effect=extract
        ), patch("app.services.importer.workflow.index_in_transaction"):
            self.run_import(make_zip([]))
        self.assertEqual(observed, [1001])

    def test_extraction_timeout_is_positive_and_defaults_to_fifteen_minutes(self):
        self.assertEqual(Settings(_env_file=None, DB_NAME="test", DB_USER="test", DB_PASSWORD="test").IMPORT_EXTRACTION_TIMEOUT_SECONDS, 900)
        for value in (0, -1):
            with self.assertRaises(ValidationError):
                Settings(IMPORT_EXTRACTION_TIMEOUT_SECONDS=value)


class RarFailureCleanupTests(ImportFixture):
    def test_timeout_after_partial_publication_cleans_files_and_rolls_back_all_index_rows(self):
        def interrupted(path, kind, storage, prefix, budget, executable, written, **kwargs):
            written.append(storage.save(prefix + "/first.prefab", io.BytesIO(b"partial")))
            raise ImportTimeoutError("RAR extraction exceeded its configured processing time limit.")
        with patch("app.services.importer.orchestrator.extract_archive", side_effect=interrupted):
            error = self.failed(ImportTimeoutError, stored_rar_project({"first.prefab": b"partial"}), "Archive.rar")
        self.assertEqual(error.status_code, 503)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Dependency)), 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Project)), 0)
        self.assertEqual(self.session.get(Package, error.package_id).source_type, "rar")

    def test_nonzero_exit_and_truncated_stream_remove_original_and_published_files(self):
        for output, code in ((b"abc", 2), (b"ab", 0), (b"abcd", 0)):
            with self.subTest(output=output, code=code), patch("app.services.importer.extraction.find_seven_zip", return_value=Path("7z")), patch(
                "app.services.importer.rar_stream.subprocess.Popen", return_value=process_for(output, code=code)
            ):
                self.failed(ArchiveImportError, stored_rar_project({"a.txt": b"abc"}), "Archive.rar")

    def test_storage_failure_during_streaming_kills_decoder_and_cleans_prior_files(self):
        save = self.storage.save
        calls = 0
        process = process_for(b"abcdef")
        process.poll.return_value = None
        def fail(*args, **kwargs):
            nonlocal calls
            calls += 1
            if calls == 3:
                raise StorageWriteError("private path")
            return save(*args, **kwargs)
        with patch.object(self.storage, "save", side_effect=fail), patch("app.services.importer.extraction.find_seven_zip", return_value=Path("7z")), patch(
            "app.services.importer.rar_stream.subprocess.Popen", return_value=process
        ):
            self.failed(ImportInfrastructureError, stored_rar_project({"a.txt": b"abc", "b.txt": b"def"}), "Archive.rar")
        process.kill.assert_called_once()
        self.assertTrue(process.stdout.closed)

    def test_api_returns_503_for_timeout_and_413_for_size_limits(self):
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        with TestClient(app) as client:
            with patch("app.services.importer.orchestrator.extract_archive", side_effect=ImportTimeoutError("Archive processing exceeded its configured time limit.")):
                response = client.post("/api/v1/packages/import", files={"file": ("Pack.rar", stored_rar_project({"a": b"a"}))})
            self.assertEqual(response.status_code, 503, response.text)
            self.assertIsNotNone(response.json()["package_id"])
            schema = client.get("/openapi.json").json()
            self.assertIn("503", schema["paths"]["/api/v1/packages/import"]["post"]["responses"])
            with patch("app.services.importer.orchestrator.extract_archive", side_effect=ImportLimitError("Archive exceeds the configured extracted size limit.")):
                response = client.post("/api/v1/packages/import", files={"file": ("Pack.rar", stored_rar_project({"a": b"a"}))})
            self.assertEqual(response.status_code, 413)


class RealRarBatchTests(ImportFixture):
    def setUp(self):
        super().setUp()
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable")

    def test_real_solid_and_non_solid_archives_need_one_process_and_preserve_bytes(self):
        executable = find_seven_zip(self.config.SEVEN_ZIP_PATH)
        for name in ("rar3-subdirs.rar", "rar5-subdirs.rar", "rar5-solid.rar"):
            with self.subTest(archive=name), patch("app.services.importer.rar_stream.subprocess.Popen", wraps=subprocess.Popen) as launch:
                package = self.run_import((FIXTURES / name).read_bytes(), name)
            self.assertEqual(launch.call_count, 1)
            with rarfile.RarFile(FIXTURES / name) as archive:
                for info in archive.infolist():
                    if info.is_file():
                        # Independent single-member extraction verifies the batch
                        # framing, including Unicode filenames and solid members.
                        result = subprocess.run([str(executable), "x", "-so", "-y", "-bd", "-bso0", "-spd", "-ssc", f"-i!{info.filename}", "--", str(FIXTURES / name)],
                                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True)
                        with self.storage.open(f"packages/{package.id}/{info.filename}") as stream:
                            self.assertEqual(stream.read(), result.stdout)

    def test_real_selection_of_solid_members_uses_one_decoder_and_preserves_mapping(self):
        executable = find_seven_zip(self.config.SEVEN_ZIP_PATH)
        path = FIXTURES / "rar5-solid.rar"
        with patch("app.services.importer.rar_stream.subprocess.Popen", wraps=subprocess.Popen) as launch:
            keys = []
            extract_archive(path, "rar", self.storage, "packages/solid", ExtractionBudget(2048, 10, time.monotonic() + 30), executable, keys,
                            select_files=lambda paths, dirs: {paths[-1]: "Selected/last.txt"})
        self.assertEqual(launch.call_count, 1)
        self.assertEqual(keys, ["packages/solid/Selected/last.txt"])
        self.assertEqual(self.storage.get_size(keys[0]), 2048)


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL checks.")
class RarPostgreSQLCleanupTests(unittest.TestCase):
    def test_failed_rar_transaction_retains_only_failed_package_record(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-rar-postgres-") as temporary, postgres_engine.connect() as connection:
            transaction = connection.begin()
            try:
                storage = LocalStorageProvider(Path(temporary) / "storage")
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                    def fail(path, kind, storage, prefix, budget, executable, written, **kwargs):
                        written.append(storage.save(prefix + "/partial", io.BytesIO(b"partial")))
                        raise ImportTimeoutError("Archive processing exceeded its configured time limit.")
                    with patch("app.services.importer.orchestrator.extract_archive", side_effect=fail):
                        with self.assertRaises(ImportTimeoutError) as caught:
                            import_archive(io.BytesIO(stored_rar_project({"partial": b"partial"})), "Pack.rar", session, storage, Settings())
                    package = session.get(Package, caught.exception.package_id)
                    self.assertEqual((package.import_status, package.total_assets), ("failed", 0))
                    self.assertEqual(session.scalar(select(func.count()).select_from(Asset).where(Asset.package_id == package.id)), 0)
                    self.assertFalse([path for path in storage.root.rglob("*") if path.is_file()])
            finally:
                transaction.rollback()


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1" and os.environ.get("ARCA_TEST_LARGE_RAR_PATH"), "Set ARCA_TEST_LARGE_RAR_PATH and ARCA_TEST_POSTGRES=1 for the real pack benchmark.")
class LargeRarImportTests(unittest.TestCase):
    def test_real_large_pack_import_with_rollback_and_temporary_storage(self):
        self.addCleanup(postgres_engine.dispose)
        archive_path = Path(os.environ["ARCA_TEST_LARGE_RAR_PATH"])
        with rarfile.RarFile(archive_path) as archive:
            files = [info for info in archive.infolist() if info.is_file()]
            expected_assets = sum(not info.filename.lower().endswith(".meta") for info in files)
            solid = archive.is_solid()
        duration = []
        def measured(*args, **kwargs):
            started = time.monotonic()
            try:
                return extract_archive(*args, **kwargs)
            finally:
                duration.append(time.monotonic() - started)
        config = Settings(IMPORT_EXTRACTION_TIMEOUT_SECONDS=900)
        started = time.monotonic()
        with tempfile.TemporaryDirectory(prefix="arca-large-rar-") as temporary, postgres_engine.connect() as connection:
            transaction = connection.begin()
            try:
                storage = LocalStorageProvider(Path(temporary) / "storage")
                with Session(bind=connection, join_transaction_mode="create_savepoint") as session, archive_path.open("rb") as source:
                    with patch("app.services.importer.orchestrator.extract_archive", side_effect=measured), patch(
                        "app.services.importer.rar_stream.subprocess.Popen", wraps=subprocess.Popen
                    ) as launch, patch.object(settings, "IMPORT_TIMEOUT_SECONDS", 900):
                        package = import_archive(source, archive_path.name, session, storage, config)
                    self.assertEqual(package.import_status, "completed")
                    self.assertEqual(package.total_assets, expected_assets)
                    self.assertEqual(launch.call_count, 1)
                    self.assertEqual(session.scalar(select(func.count()).select_from(Asset).where(Asset.package_id == package.id)), expected_assets)
                    self.assertEqual(len(list(storage.list_files(f"packages/{package.id}"))), len(files))
                    print("\nLarge RAR verification: " + json.dumps({
                        "files": len(files), "assets": expected_assets, "solid": solid,
                        "decoder_processes": launch.call_count, "extraction_seconds": round(duration[0], 3),
                        "import_seconds": round(time.monotonic() - started, 3),
                        "database_changes": "outer transaction rolled back", "storage": "temporary",
                    }), flush=True)
            finally:
                transaction.rollback()
