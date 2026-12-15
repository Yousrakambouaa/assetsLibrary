"""Native Unity package reconstruction, limits, cleanup and shared API tests."""

import gzip
import hashlib
import io
import os
import stat
import tarfile
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Package
from app.services.importer.exceptions import (
    ArchiveImportError, ImportInfrastructureError, ImportLimitError, ImportTimeoutError, UnsupportedArchiveError,
)
from app.services.importer.orchestrator import import_archive
from app.services.importer.unitypackage import _inflate
from app.services.importer.validation import ExtractionBudget
from app.services.unity.importer import import_archived_project
from app.storage import LocalStorageProvider, StorageWriteError, get_storage_provider
from test_importer import ImportFixture, make_zip

GUID_A = "0123456789abcdef0123456789abcdef"
GUID_B = "123456789abcdef0123456789abcdef0"
GUID_C = "23456789abcdef0123456789abcdef01"


def metadata(guid=GUID_A, folder=False):
    content = f"fileFormatVersion: 2\nguid: {guid}\n"
    if folder:
        content += "folderAsset: yes\n"
    return (content + "DefaultImporter:\n  externalObjects: {}\n  userData: original\n").encode()


def record(guid=GUID_A, path="Assets/Textures/Example.PNG", payload=b"binary\x00\xff", folder=False, preview=None):
    entries = [
        (guid + "/", b"", tarfile.DIRTYPE),
        (guid + "/pathname", path.encode() if isinstance(path, str) else path),
        (guid + "/asset.meta", metadata(guid, folder)),
    ]
    if payload is not None:
        entries.append((guid + "/asset", payload))
    if preview is not None:
        entries.append((guid + "/preview.png", preview))
    return entries


def tar_bytes(entries, format=tarfile.USTAR_FORMAT):
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w", format=format) as archive:
        for entry in entries:
            if isinstance(entry[0], tarfile.TarInfo):
                info, content = entry
            else:
                name, content, *kind = entry
                info = tarfile.TarInfo(name)
                info.type = kind[0] if kind else tarfile.REGTYPE
                info.size = len(content)
            archive.addfile(info, io.BytesIO(content))
    return output.getvalue()


def unitypackage(entries=None, format=tarfile.USTAR_FORMAT):
    return gzip.compress(tar_bytes(record() if entries is None else entries, format), mtime=0)


def fix_header_checksum(block):
    block[148:156] = b" " * 8
    checksum = sum(block)
    block[148:156] = f"{checksum:06o}\x00 ".encode()
    return block


class UnityPackageTests(ImportFixture):
    def native(self, content=None, filename="Source.unitypackage"):
        return self.run_import(unitypackage() if content is None else content, filename)

    def reject(self, content, error=ArchiveImportError, filename="Source.unitypackage"):
        return self.failed(error, content, filename)

    def test_native_import_preserves_archive_assets_metadata_and_guid(self):
        path = "Assets/Example Pack/\u00e9t\u00e9.PNG"
        payload = bytes(range(256)) * 10
        original = unitypackage(record(path=path, payload=payload))
        package = self.native(original)
        self.assertEqual(package.source_type, "unitypackage")
        self.assertEqual(package.import_status, "completed")
        self.assertEqual(package.total_assets, 1)
        self.assertIsNone(package.project_id)
        with self.storage.open(package.storage_key) as reader:
            self.assertEqual(reader.read(), original)
        with self.storage.open(f"packages/{package.id}/{path}") as reader:
            self.assertEqual(reader.read(), payload)
        with self.storage.open(f"packages/{package.id}/{path}.meta") as reader:
            self.assertEqual(reader.read(), metadata())
        self.assertEqual(self.session.get(Package, package.id).source_type, "unitypackage")

    def test_folder_only_record_preserves_folder_metadata_without_fake_asset(self):
        package = self.native(unitypackage(record(path="Assets/Empty Folder", folder=True, payload=None)))
        prefix = f"packages/{package.id}"
        self.assertFalse(self.storage.exists(f"{prefix}/Assets/Empty Folder"))
        with self.storage.open(f"{prefix}/Assets/Empty Folder.meta") as reader:
            self.assertEqual(reader.read(), metadata(folder=True))
        self.assertEqual(list((self.storage.root / "packages").rglob("*.meta")), [self.storage.root / prefix / "Assets/Empty Folder.meta"])

    def test_legacy_folder_metadata_without_folder_asset_flag_is_inferred_from_children(self):
        folder = record(GUID_A, "Assets/LegacyFolder", payload=None, folder=False)
        child = record(GUID_B, "Assets/LegacyFolder/Child.png")
        package = self.native(unitypackage(folder + child))
        prefix = f"packages/{package.id}/Assets/LegacyFolder"
        self.assertFalse(self.storage.exists(prefix))
        with self.storage.open(prefix + ".meta") as reader:
            self.assertEqual(reader.read(), metadata(GUID_A, folder=False))
        with self.storage.open(prefix + "/Child.png") as reader:
            self.assertEqual(reader.read(), b"binary\x00\xff")

    def test_folder_asset_placeholders_accept_empty_file_or_tar_directory(self):
        for index, kind in enumerate((tarfile.REGTYPE, tarfile.DIRTYPE)):
            entries = record(folder=True, payload=None, path=f"Assets/Folder{index}")
            entries.append((GUID_A + "/asset", b"", kind))
            package = self.native(unitypackage(entries))
            self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Folder{index}.meta"))

    def test_child_before_folder_and_interleaved_member_order(self):
        child = record(GUID_A, "Assets/Folder/Child.prefab")
        folder = record(GUID_B, "Assets/Folder", None, True)
        entries = child[:2] + folder[:2] + child[2:] + folder[2:]
        package = self.native(unitypackage(entries))
        self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Folder/Child.prefab"))
        self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Folder.meta"))

    def test_empty_file_payload_is_a_file(self):
        package = self.native(unitypackage(record(payload=b"")))
        self.assertEqual(self.storage.get_size(f"packages/{package.id}/Assets/Textures/Example.PNG"), 0)

    def test_preview_is_preserved_separately(self):
        preview = b"\x89PNG\r\n\x1a\noriginal-preview-content"
        package = self.native(unitypackage(record(preview=preview)))
        with self.storage.open(f"thumbnails/{package.id}/{GUID_A}/preview.png") as reader:
            self.assertEqual(reader.read(), preview)
        self.assertFalse(self.storage.exists(f"packages/{package.id}/Assets/Textures/preview.png"))

    def test_metadata_with_crlf_and_nested_reference_guids_is_preserved_verbatim(self):
        entries = record()
        meta = f"fileFormatVersion: 2\r\nguid: '{GUID_A.upper()}'\r\nImporter:\r\n  guid: {GUID_B}\r\n".encode()
        entries[2] = (GUID_A + "/asset.meta", meta)
        package = self.native(unitypackage(entries))
        with self.storage.open(f"packages/{package.id}/Assets/Textures/Example.PNG.meta") as reader:
            self.assertEqual(reader.read(), meta)

    def test_pathname_first_line_and_utf8_bom(self):
        entries = record(path=b"\xef\xbb\xbfAssets/Example.txt\r\nexport annotation\n")
        package = self.native(unitypackage(entries))
        self.assertTrue(self.storage.exists(f"packages/{package.id}/Assets/Example.txt"))

    def test_standard_dot_prefix_tar_root_and_implicit_guid_directories(self):
        entries = [("./", b"", tarfile.DIRTYPE)]
        entries += [("./" + name, content) for name, content, *kind in record() if not kind]
        package = self.native(unitypackage(entries, tarfile.GNU_FORMAT))
        self.assertEqual(package.import_status, "completed")

    def test_large_payload_is_streamed_in_bounded_chunks(self):
        content = unitypackage(record(payload=b"x" * (5 * 1024 * 1024 + 13)))
        save = self.storage.save
        read_sizes = []

        class BoundedReader:
            def __init__(self, source):
                self.source = source

            def read(self, size=-1):
                if not 0 < size <= 1024 * 1024:
                    raise AssertionError("Unbounded storage read")
                read_sizes.append(size)
                return self.source.read(size)

        def bounded_save(key, source, **kwargs):
            return save(key, BoundedReader(source), **kwargs)

        with patch.object(self.storage, "save", side_effect=bounded_save):
            package = self.native(content)
        key = f"packages/{package.id}/Assets/Textures/Example.PNG"
        self.assertEqual(self.storage.get_size(key), 5 * 1024 * 1024 + 13)
        self.assertGreater(len(read_sizes), 5)
        self.assertEqual(self.storage.calculate_sha256(key), hashlib.sha256(b"x" * (5 * 1024 * 1024 + 13)).hexdigest())

    def test_signatures_and_extension_mismatch_are_rejected(self):
        for content, name in (
            (b"not an archive", "fake.unitypackage"),
            (make_zip([]), "fake.unitypackage"),
            (unitypackage(), "fake.zip"),
            (tar_bytes(record()), "uncompressed.unitypackage"),
        ):
            with self.subTest(name=name):
                self.reject(content, UnsupportedArchiveError, name)

    def test_gzip_must_contain_native_unity_tar_records(self):
        for content in (gzip.compress(b"not a tar archive"), unitypackage([]), unitypackage([("ordinary.txt", b"not unity")])):
            with self.subTest(content_length=len(content)):
                self.reject(content)

    def test_gzip_truncation_crc_and_invalid_deflate_are_rejected(self):
        valid = unitypackage()
        damaged_crc = bytearray(valid)
        damaged_crc[-8] ^= 0xFF
        for content in (valid[:-4], bytes(damaged_crc), b"\x1f\x8b\x08\x00" + b"\x00" * 6 + b"\xff" * 30):
            with self.subTest(content_length=len(content)):
                self.reject(content)

    def test_missing_tar_end_marker_bad_checksum_and_truncated_member(self):
        valid = tar_bytes(record())
        damaged = bytearray(valid)
        damaged[0] ^= 0x7F
        member = tarfile.TarInfo(GUID_A + "/asset")
        member.size = 4096
        truncated = member.tobuf(format=tarfile.USTAR_FORMAT) + b"a" * 512
        for tar in (bytes(damaged), valid[:512], truncated):
            with self.subTest(length=len(tar)):
                self.reject(gzip.compress(tar))

    def test_nonzero_trailing_data_and_concatenated_tars_are_rejected(self):
        tar = tar_bytes(record())
        for content in (gzip.compress(tar + b"extra" + b"\x00" * 507), gzip.compress(tar) + gzip.compress(tar)):
            with self.subTest(content_length=len(content)):
                self.reject(content)

    def test_missing_required_members_and_empty_guid_records_are_rejected(self):
        for missing in ("pathname", "asset.meta", "asset"):
            entries = [item for item in record() if item[0] != f"{GUID_A}/{missing}"]
            with self.subTest(missing=missing):
                self.reject(unitypackage(entries))
        self.reject(unitypackage([(GUID_A + "/", b"", tarfile.DIRTYPE)]))

    def test_invalid_guid_names_and_nested_guid_paths_are_rejected(self):
        for guid in ("not-a-guid", "a" * 31, "g" * 32, "a" * 33):
            with self.subTest(guid=guid):
                self.reject(unitypackage(record(guid)))
        self.reject(unitypackage([("wrapper/" + item[0], *item[1:]) for item in record()]))

    def test_duplicate_guid_directories_members_and_case_aliases_are_rejected(self):
        for entries in (
            record() + [(GUID_A + "/", b"", tarfile.DIRTYPE)],
            record() + [(GUID_A + "/asset", b"duplicate")],
            record() + [(GUID_A.upper() + "/preview.png", b"preview")],
            record() + record(GUID_A, "Assets/Other"),
        ):
            with self.subTest(entries=len(entries)):
                self.reject(unitypackage(entries))

    def test_mismatching_missing_duplicate_and_malformed_metadata_guids(self):
        for meta in (
            metadata(GUID_B), b"fileFormatVersion: 2\n", metadata() + f"guid: {GUID_A}\n".encode(),
            b"guid: not-guid\n", f"guid: '{GUID_A}\n".encode(),
        ):
            entries = record()
            entries[2] = (GUID_A + "/asset.meta", meta)
            with self.subTest(metadata=meta[:40]):
                self.reject(unitypackage(entries))

    def test_folder_metadata_and_payload_must_agree(self):
        cases = [record(folder=True, payload=b"file data"), record(payload=None)]
        cases.append(record()[:3] + [(GUID_A + "/asset", b"", tarfile.DIRTYPE)])
        bad_flag = record()
        bad_flag[2] = (GUID_A + "/asset.meta", metadata() + b"folderAsset: perhaps\n")
        cases.append(bad_flag)
        for entries in cases:
            with self.subTest(entries=entries[0][0]):
                self.reject(unitypackage(entries))

    def test_metadata_and_pathname_encoding_and_nuls_are_rejected(self):
        for leaf, content in (("pathname", b"\xff"), ("pathname", b"Assets/a\x00evil"), ("asset.meta", b"\xff"), ("asset.meta", metadata() + b"\x00")):
            entries = [item if item[0] != f"{GUID_A}/{leaf}" else (item[0], content) for item in record()]
            with self.subTest(leaf=leaf, content=content[:20]):
                self.reject(unitypackage(entries))

    def test_unsafe_reconstructed_paths_are_rejected(self):
        for path in (
            "../escape", "/absolute", "C:/absolute", "C:relative", "\\\\host\\file",
            "Assets/../../escape", "Assets\\file", "Assets//file", "Assets/./file",
            "Assets/NUL.txt", "Assets/CON", "Assets/CONIN$", "Assets/file:stream",
            "Assets/file.", "Assets/file ", "Assets/bad?.txt", "",
        ):
            with self.subTest(path=path):
                self.reject(unitypackage(record(path=path)))

    def test_unsafe_tar_member_paths_cannot_hide_behind_safe_pathnames(self):
        for name in ("../escape", "/", "/" + GUID_A + "/asset", "C:/" + GUID_A, GUID_A + "//asset", GUID_A + "/../asset", GUID_A + "//"):
            kind = tarfile.DIRTYPE if name.endswith("/") else tarfile.REGTYPE
            entries = record() + [(name, b"", kind)]
            with self.subTest(name=name):
                self.reject(unitypackage(entries))

    def test_raw_nul_tar_name_aliases_are_rejected(self):
        tar = bytearray(tar_bytes(record()))
        tar[5] = 0
        tar[:512] = fix_header_checksum(tar[:512])
        self.reject(gzip.compress(tar))

    def test_unsafe_tar_prefix_is_rejected_for_ustar_and_gnu_headers(self):
        for format in (tarfile.USTAR_FORMAT, tarfile.GNU_FORMAT):
            tar = bytearray(tar_bytes(record(), format))
            block = tar[:512]
            block[345:500] = b"../escape".ljust(155, b"\x00")
            tar[:512] = fix_header_checksum(block)
            with self.subTest(format=format):
                self.reject(gzip.compress(tar))

    def test_reconstructed_duplicate_case_and_unicode_conflicts(self):
        for path_a, path_b in (
            ("Assets/Same.txt", "Assets/Same.txt"), ("Assets/Same.txt", "Assets/same.TXT"),
            ("Assets/Dir/a", "Assets/dir/b"), ("Assets/\u00e9.txt", "Assets/e\u0301.txt"),
            ("Assets/file", "Assets/file/child"),
            ("Assets/file", "Assets/file.meta"),
        ):
            with self.subTest(paths=(path_a, path_b)):
                self.reject(unitypackage(record(path=path_a) + record(GUID_B, path_b)))

    def test_folder_and_generated_meta_paths_are_checked_for_conflicts(self):
        self.reject(unitypackage(record(path="Assets/Folder", folder=True, payload=None) + record(GUID_B, "Assets/Folder.meta")))
        self.reject(unitypackage(record(path="Assets/Folder", folder=True, payload=None) + record(GUID_B, "Assets/Folder", None, True)))
        self.reject(unitypackage(record(path="Assets/Folder/", folder=True, payload=None)))

    def test_symbolic_links_hard_links_devices_fifos_and_sparse_members_are_rejected(self):
        for kind in (tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.CHRTYPE, tarfile.BLKTYPE, tarfile.FIFOTYPE, tarfile.GNUTYPE_SPARSE):
            info = tarfile.TarInfo(GUID_A + "/asset")
            info.type = kind
            if kind in (tarfile.SYMTYPE, tarfile.LNKTYPE):
                info.linkname = "../../escape"
            entries = record()[:3] + [(info, b"")]
            with self.subTest(kind=kind):
                self.reject(unitypackage(entries), UnsupportedArchiveError)

    def test_unexpected_extended_headers_and_guid_members_are_rejected(self):
        info = tarfile.TarInfo("pax_global_header")
        info.type = tarfile.XGLTYPE
        for entries in (record() + [(GUID_A + "/unknown.bin", b"x")], [(info, b"")] + record()):
            self.reject(unitypackage(entries), UnsupportedArchiveError)

    def test_mode_bits_cannot_disguise_a_link_as_regular_data(self):
        tar = bytearray(tar_bytes(record()))
        offset = 0
        while offset < len(tar):
            header = tarfile.TarInfo.frombuf(bytes(tar[offset:offset + 512]), "utf-8", "strict")
            if header.name == GUID_A + "/asset":
                block = tar[offset:offset + 512]
                block[100:108] = f"{stat.S_IFLNK | 0o777:07o}\x00".encode()
                tar[offset:offset + 512] = fix_header_checksum(block)
                break
            offset += 512 + ((header.size + 511) // 512) * 512
        else:
            self.fail("Fixture is missing the asset member")
        self.reject(gzip.compress(tar))

    def test_upload_extracted_byte_and_tar_member_count_limits(self):
        self.config.IMPORT_MAX_UPLOAD_BYTES = 8
        self.reject(unitypackage(), ImportLimitError)
        self.config.IMPORT_MAX_UPLOAD_BYTES = 1024 * 1024
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 5
        self.reject(unitypackage(), ImportLimitError)
        self.config.IMPORT_MAX_EXTRACTED_BYTES = 1024 * 1024
        self.config.IMPORT_MAX_FILES = 3
        self.reject(unitypackage(), ImportLimitError)

    def test_member_count_includes_preview_and_guid_directories(self):
        self.config.IMPORT_MAX_FILES = 4
        self.reject(unitypackage(record(preview=b"preview")), ImportLimitError)

    def test_exact_payload_byte_limit_counts_all_components(self):
        entries = record(preview=b"preview")
        payload_bytes = sum(len(item[1]) for item in entries)
        self.config.IMPORT_MAX_EXTRACTED_BYTES = payload_bytes
        package = self.native(unitypackage(entries))
        self.assertEqual(package.import_status, "completed")

    def test_pathname_and_metadata_per_file_limits(self):
        for leaf, data in (("pathname", b"a" * 4097), ("asset.meta", b"a" * (2 * 1024 * 1024 + 1))):
            entries = [(item[0], data, *item[2:]) if item[0] == f"{GUID_A}/{leaf}" else item for item in record()]
            with self.subTest(leaf=leaf):
                self.reject(unitypackage(entries), ImportLimitError)

    def test_running_gzip_expansion_and_time_limits(self):
        path = self.temporary / "bomb.unitypackage"
        path.write_bytes(gzip.compress(b"\x00" * 100_000))
        budget = ExtractionBudget(10, 1, time.monotonic() + 10)
        with self.assertRaises(ImportLimitError):
            _inflate(path, io.BytesIO(), budget)
        budget = ExtractionBudget(100_000, 10, time.monotonic() - 1)
        with self.assertRaises(ImportTimeoutError):
            _inflate(path, io.BytesIO(), budget)

    def test_late_invalid_record_is_rejected_before_any_reconstructed_files_are_saved(self):
        saved = []
        original_save = self.storage.save

        def save(key, *args, **kwargs):
            saved.append(key)
            return original_save(key, *args, **kwargs)

        content = unitypackage(record() + record(GUID_B, "../evil"))
        with patch.object(self.storage, "save", side_effect=save):
            self.reject(content)
        self.assertEqual(len(saved), 1)
        self.assertTrue(saved[0].startswith("archives/"))

    def test_storage_failure_cleans_original_assets_meta_and_previews(self):
        save = self.storage.save

        def fail_second_asset(key, source, **kwargs):
            if key.endswith("Assets/second.txt"):
                raise StorageWriteError("sensitive storage path")
            return save(key, source, **kwargs)

        content = unitypackage(record(preview=b"preview") + record(GUID_B, "Assets/second.txt"))
        with patch.object(self.storage, "save", side_effect=fail_second_asset):
            error = self.reject(content, ImportInfrastructureError)
        self.assertNotIn("sensitive", error.message)

    def test_colliding_existing_file_is_preserved(self):
        package_id = uuid4()
        key = f"packages/{package_id}/Assets/Textures/Example.PNG"
        self.storage.save(key, io.BytesIO(b"original"))
        with patch("app.services.importer.orchestrator.uuid4", return_value=package_id):
            with self.assertRaises(ImportInfrastructureError):
                self.native()
        with self.storage.open(key) as reader:
            self.assertEqual(reader.read(), b"original")
        self.assertFalse(self.storage.exists(f"archives/{package_id}/Source.unitypackage"))
        self.assertEqual(self.session.get(Package, package_id).import_status, "failed")

    def test_native_package_is_not_misclassified_as_complete_project_archive(self):
        with self.assertRaises(UnsupportedArchiveError):
            import_archived_project(io.BytesIO(unitypackage()), "Source.unitypackage", self.session, self.storage, self.config)
        self.assertEqual(self.session.scalar(select(Package)).import_status, "failed")
        self.assertEqual([p for p in self.storage.root.rglob("*") if p.is_file()], [])


class UnityPackageApiTests(ImportFixture):
    def setUp(self):
        super().setUp()
        app = create_app()

        def database():
            with Session(self.engine) as session:
                yield session

        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def test_existing_package_endpoint_accepts_native_packages_and_exposes_details(self):
        response = self.client.post("/api/v1/packages/import", files={"file": ("Test.UNITYPACKAGE", unitypackage(), "application/octet-stream")})
        self.assertEqual(response.status_code, 201, response.text)
        body = response.json()
        self.assertEqual(body["source_type"], "unitypackage")
        self.assertEqual(body["import_status"], "completed")
        self.assertEqual(body["total_assets"], 1)
        detail = self.client.get(f'/api/v1/packages/{body["id"]}')
        self.assertEqual(detail.json()["source_type"], "unitypackage")
        self.assertEqual(self.client.get("/api/v1/packages").json()["total"], 1)

    def test_invalid_native_import_returns_failed_record_and_clear_error(self):
        response = self.client.post("/api/v1/packages/import", files={"file": ("bad.unitypackage", unitypackage(record(path="../escape")))})
        self.assertEqual(response.status_code, 422)
        package_id = response.json()["package_id"]
        detail = self.client.get(f"/api/v1/packages/{package_id}").json()
        self.assertEqual(detail["import_status"], "failed")
        self.assertEqual(detail["source_type"], "unitypackage")

    def test_native_limits_return_413_and_failed_package_id(self):
        with patch.object(settings, "IMPORT_MAX_FILES", 1):
            response = self.client.post("/api/v1/packages/import", files={"file": ("limit.unitypackage", unitypackage())})
        self.assertEqual(response.status_code, 413)
        self.assertIsNotNone(response.json()["package_id"])

    def test_swagger_documents_native_support_without_extra_endpoint(self):
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/api/v1/packages/import"]["post"]
        self.assertIn("UNITYPACKAGE", operation["description"].upper())
        self.assertIn("multipart/form-data", operation["requestBody"]["content"])
        self.assertFalse(any("unitypackage" in path for path in schema["paths"]))


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class UnityPackagePostgreSQLTests(unittest.TestCase):
    def test_native_source_type_and_status_use_existing_postgres_schema(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-native-postgres-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            ids = []
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        package = import_archive(io.BytesIO(unitypackage()), "Source.unitypackage", session, storage, Settings())
                        ids.append(package.id)
                        self.assertEqual(package.source_type, "unitypackage")
                        self.assertEqual(package.import_status, "completed")
                        self.assertEqual(package.total_assets, 1)
                        with self.assertRaises(ArchiveImportError) as caught:
                            import_archive(io.BytesIO(unitypackage(record(path="../bad"))), "Bad.unitypackage", session, storage, Settings())
                        ids.append(caught.exception.package_id)
                        failed = session.get(Package, ids[-1])
                        self.assertEqual(failed.source_type, "unitypackage")
                        self.assertEqual(failed.import_status, "failed")
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertEqual(verification.scalars(select(Package).where(Package.id.in_(ids))).all(), [])
