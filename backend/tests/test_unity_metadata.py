"""Bounded sidecar parsing, importer data, reindexing, API and persistence tests."""

import io
import hashlib
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Collection, Package, Project, Tag
from app.services.importer.extraction import find_seven_zip
from app.services.importer.exceptions import ExtractionUnavailableError
from app.services.importer.orchestrator import import_archive
from app.services.indexing.exceptions import IndexingConflictError, IndexingError
from app.services.indexing.indexer import index_package
from app.services.unity.importer import import_archived_project, import_local_project
from app.services.unity_metadata import extract_metadata, merge_metadata
from app.services.unity_metadata.extractor import ExtractionResult
from app.services.unity_metadata.importers import SUPPORTED_IMPORTERS
from app.services.unity_metadata.parser import MAX_META_BYTES
from app.storage import LocalStorageProvider, StorageFileNotFoundError, StorageReadError, get_storage_provider
from test_importer import ImportFixture, make_zip
from test_unity_import import project_files, stored_rar_project, zip_project
from test_unitypackage import GUID_A, metadata, record, unitypackage


def sidecar(guid=GUID_A, importer="DefaultImporter", properties="  userData: keep\n"):
    return f"fileFormatVersion: 2\nguid: {guid}\n{importer}:\n{properties}".encode()


class MemoryStorage:
    """A sidecar-only provider double which asserts bounded reads and closure."""

    def __init__(self, content):
        self.content = content
        self.reads = []
        self.reader = None

    def get_size(self, key):
        return len(self.content)

    def open(self, key):
        outer = self
        class BoundedReader(io.BytesIO):
            def read(self, size=-1):
                if not 0 < size <= 64 * 1024:
                    raise AssertionError("Metadata reads must be bounded")
                outer.reads.append(size)
                return super().read(size)
        self.reader = BoundedReader(self.content)
        return self.reader


class MetadataParserTests(unittest.TestCase):
    def result(self, content):
        return extract_metadata(MemoryStorage(content), "resource.meta")

    def test_valid_guid_and_file_format_version(self):
        result = self.result(sidecar())
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.guid, GUID_A)
        self.assertEqual(result.file_format_version, 2)
        self.assertEqual(result.importer_type, "DefaultImporter")
        self.assertEqual(result.importer_properties, {"userData": "keep"})

    def test_guid_case_is_normalized_and_leading_zeroes_are_preserved(self):
        for guid in (GUID_A.upper(), "0" * 31 + "1", "0" * 32):
            with self.subTest(guid=guid):
                result = self.result(sidecar(guid))
                self.assertEqual(result.guid, guid.lower())
                self.assertEqual(result.status, "valid")

    def test_quoted_guid_bom_crlf_and_comments(self):
        content = ("\ufefffileFormatVersion: '2' # version\r\nguid: '" + GUID_A.upper() + "' # identity\r\nMonoImporter:\r\n  executionOrder: 0\r\n").encode()
        result = self.result(content)
        self.assertEqual(result.guid, GUID_A)
        self.assertEqual(result.file_format_version, 2)
        self.assertEqual(result.importer_properties["executionOrder"], 0)

    def test_missing_and_nonexistent_sidecars(self):
        storage = MemoryStorage(b"")
        self.assertEqual(extract_metadata(storage, None).status, "missing")
        self.assertIsNone(storage.reader)
        with patch.object(storage, "get_size", side_effect=StorageFileNotFoundError("not found")):
            result = extract_metadata(storage, "gone.meta")
        self.assertEqual(result.status, "missing")
        self.assertIsNone(result.guid)

    def test_invalid_guids_are_malformed_and_never_invented(self):
        for guid in ("short", "a" * 31, "a" * 33, "g" * 32, "12345678-1234-1234-1234-123456789012", "''", "[a, b]"):
            with self.subTest(guid=guid):
                result = self.result(sidecar(guid))
                self.assertEqual(result.status, "malformed")
                self.assertIsNone(result.guid)
        self.assertEqual(self.result(b"fileFormatVersion: 2\nDefaultImporter: {}\n").status, "malformed")

    def test_missing_optional_version_and_importer_still_allow_valid_identity(self):
        result = self.result(f"guid: {GUID_A}\n".encode())
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.guid, GUID_A)
        self.assertIsNone(result.file_format_version)
        self.assertIsNone(result.importer_type)

    def test_texture_settings_nested_mipmaps_platforms_and_sprites(self):
        properties = (
            "  textureType: 8\n  sRGBTexture: 1\n  maxTextureSize: 2048\n"
            "  mipmaps:\n    enableMipMap: 0\n  platformSettings:\n"
            "  - buildTarget: Standalone\n    maxTextureSize: 1024\n"
            "    overridden: 1\n  spriteSheet:\n    sprites: []\n"
        )
        result = self.result(sidecar(importer="TextureImporter", properties=properties))
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.importer_properties["textureType"], 8)
        self.assertEqual(result.importer_properties["mipmaps"]["enableMipMap"], 0)
        self.assertEqual(result.importer_properties["platformSettings"][0]["buildTarget"], "Standalone")

    def test_model_mesh_animation_and_material_settings(self):
        properties = (
            "  serializedVersion: 22200\n  meshes:\n    globalScale: 1\n"
            "    meshCompression: 0\n  animations:\n    importAnimation: 1\n"
            "    clipAnimations:\n    - name: Walk\n      firstFrame: 0\n      lastFrame: 30\n"
            "  materials:\n    materialImportMode: 2\n"
        )
        result = self.result(sidecar(importer="ModelImporter", properties=properties))
        self.assertEqual(result.importer_properties["meshes"]["globalScale"], 1)
        self.assertEqual(result.importer_properties["animations"]["clipAnimations"][0]["name"], "Walk")
        self.assertEqual(result.status, "valid")

    def test_audio_sample_load_and_compression_settings(self):
        properties = (
            "  defaultSettings:\n    loadType: 0\n    sampleRateSetting: 1\n"
            "    sampleRateOverride: 44100\n    compressionFormat: 1\n"
            "    quality: 0.7\n  forceToMono: 1\n  preloadAudioData: 1\n"
        )
        result = self.result(sidecar(importer="AudioImporter", properties=properties))
        self.assertEqual(result.importer_properties["defaultSettings"]["quality"], 0.7)
        self.assertEqual(result.importer_properties["defaultSettings"]["sampleRateOverride"], 44100)

    def test_script_execution_order_and_default_references_are_data_only(self):
        properties = (
            "  executionOrder: -25\n  defaultReferences:\n"
            f"  - prefab: {{fileID: 1234, guid: {GUID_A}, type: 3}}\n"
            "  icon: {fileID: 0}\n"
        )
        result = self.result(sidecar(importer="MonoImporter", properties=properties))
        self.assertEqual(result.importer_properties["executionOrder"], -25)
        self.assertEqual(result.importer_properties["defaultReferences"][0]["prefab"]["fileID"], 1234)

    def test_all_supported_importer_profiles_accept_json_compatible_properties(self):
        for importer in SUPPORTED_IMPORTERS:
            with self.subTest(importer=importer):
                result = self.result(sidecar(importer=importer, properties="  serializedVersion: 1\n  externalObjects: {}\n"))
                self.assertEqual(result.status, "valid")
                self.assertEqual(result.importer_type, importer)

    def test_unknown_importer_has_unsupported_status_with_valid_guid_and_properties(self):
        result = self.result(sidecar(importer="FutureCustomImporter", properties="  customSetting: 42\n"))
        self.assertEqual(result.status, "unsupported")
        self.assertEqual(result.guid, GUID_A)
        self.assertEqual(result.importer_type, "FutureCustomImporter")
        self.assertEqual(result.importer_properties["customSetting"], 42)
        self.assertEqual(result.reason, "importer_not_supported")

    def test_file_format_versions_are_validated_and_future_versions_are_unsupported(self):
        for version in ("bad", "-1", "0", "2.5", "[2]"):
            content = sidecar().replace(b"fileFormatVersion: 2", f"fileFormatVersion: {version}".encode())
            self.assertEqual(self.result(content).status, "malformed")
        future = self.result(sidecar().replace(b"fileFormatVersion: 2", b"fileFormatVersion: 3"))
        self.assertEqual(future.status, "unsupported")
        self.assertEqual(future.guid, GUID_A)
        self.assertEqual(future.file_format_version, 3)

    def test_top_level_properties_dates_and_json_types_are_retained(self):
        content = sidecar(properties="  enabled: true\n  empty: null\n  label: hello\n")
        content += b"timeCreated: 1600000000\nlicenseType: Free\ncreated: 2020-01-01\n"
        result = self.result(content)
        self.assertEqual(result.properties["licenseType"], "Free")
        self.assertEqual(result.properties["created"], "2020-01-01")
        self.assertTrue(result.importer_properties["enabled"])
        self.assertIsNone(result.importer_properties["empty"])
        json.dumps(result.as_metadata(), allow_nan=False)

    def test_large_numeric_settings_are_safe_strings_without_losing_precision(self):
        result = self.result(sidecar(properties="  identifier: " + "9" * 200 + "\n  small: 0001\n"))
        self.assertEqual(result.status, "valid")
        self.assertEqual(result.importer_properties["identifier"], "9" * 200)
        self.assertEqual(result.importer_properties["small"], 1)

    def test_empty_scalar_sequence_and_malformed_yaml_are_rejected(self):
        for content in (b"", b"not metadata", b"[]", b"guid: [", b"---\nguid: a\n---\nguid: b\n"):
            with self.subTest(content=content):
                self.assertEqual(self.result(content).status, "malformed")

    def test_duplicate_identity_importer_and_nested_property_keys_are_malformed(self):
        for content in (
            sidecar() + f"guid: {GUID_A}\n".encode(),
            sidecar() + b"fileFormatVersion: 2\n",
            sidecar() + b"DefaultImporter: {}\n",
            sidecar(properties="  key: first\n  key: second\n"),
            sidecar() + b"TextureImporter: {}\n",
        ):
            self.assertEqual(self.result(content).status, "malformed")

    def test_nonmapping_importer_payload_is_malformed(self):
        content = f"guid: {GUID_A}\nTextureImporter: [1, 2]\n".encode()
        self.assertEqual(self.result(content).status, "malformed")

    def test_invalid_utf8_nul_escaped_nul_and_surrogates_are_malformed(self):
        for content in (
            b"\xff", sidecar() + b"\x00", sidecar(properties='  label: "\\0"\n'),
            sidecar(properties='  label: "\\uD800"\n'),
        ):
            self.assertEqual(self.result(content).status, "malformed")

    def test_yaml_reader_errors_are_reported_as_malformed(self):
        for control in (b"\x01", b"\x0b", b"\x7f"):
            with self.subTest(control=control):
                result = self.result(sidecar() + b"invalid: " + control + b"\n")
                self.assertEqual(result.status, "malformed")
                self.assertIsNone(result.guid)

    def test_python_tags_and_core_explicit_tags_are_never_constructed(self):
        for payload in (
            '  object: !!python/object/apply:os.system ["should-never-run"]\n',
            '  object: !!python/name:builtins.eval\n', '  value: !!str hello\n',
        ):
            with patch("os.system", side_effect=AssertionError("Content must not execute")) as system:
                result = self.result(sidecar(properties=payload))
            self.assertEqual(result.status, "unsupported")
            system.assert_not_called()

    def test_yaml_aliases_anchors_and_merges_are_unsupported(self):
        for properties in (
            "  value: &anchor [1, 2]\n  other: *anchor\n",
            "  value: &recursive [*recursive]\n", "  <<: {setting: 1}\n",
        ):
            self.assertEqual(self.result(sidecar(properties=properties)).status, "unsupported")

    def test_yaml_depth_node_and_scalar_limits(self):
        payloads = (
            "  value: " + "[" * 40 + "0" + "]" * 40 + "\n",
            "  value: [" + ",".join("0" for _ in range(21_000)) + "]\n",
            "  value: " + "x" * (128 * 1024 + 1) + "\n",
        )
        for payload in payloads:
            self.assertEqual(self.result(sidecar(properties=payload)).status, "unsupported")

    def test_nonfinite_numbers_and_complex_keys_are_unsupported(self):
        for properties in ("  value: .nan\n", "  value: .inf\n", "  ? [a, b]\n  : value\n"):
            self.assertEqual(self.result(sidecar(properties=properties)).status, "unsupported")

    def test_size_limit_is_checked_before_open_and_during_read(self):
        storage = MemoryStorage(b"x" * (MAX_META_BYTES + 1))
        self.assertEqual(extract_metadata(storage, "large.meta").status, "unsupported")
        self.assertIsNone(storage.reader)
        with patch.object(storage, "get_size", return_value=1):
            result = extract_metadata(storage, "growing.meta")
        self.assertEqual(result.reason, "metadata_size_limit")
        self.assertTrue(storage.reader.closed)
        self.assertTrue(all(size <= 64 * 1024 for size in storage.reads))

    def test_bounded_reader_is_closed_and_meta_bytes_are_unchanged(self):
        content = sidecar(properties="  userData: |\n    multi-line\n    original\n")
        storage = MemoryStorage(content)
        self.assertEqual(extract_metadata(storage, "file.meta").status, "valid")
        self.assertTrue(storage.reader.closed)
        self.assertEqual(storage.content, content)

    def test_deadline_is_enforced_without_returning_partial_metadata(self):
        with self.assertRaises(IndexingConflictError):
            extract_metadata(MemoryStorage(sidecar()), "file.meta", deadline=time.monotonic() - 1)

    def test_storage_errors_are_not_mislabeled_as_malformed_metadata(self):
        storage = MemoryStorage(sidecar())
        with patch.object(storage, "open", side_effect=StorageReadError("private storage diagnostics")):
            with self.assertRaises(StorageReadError):
                extract_metadata(storage, "file.meta")

    def test_merge_preserves_unrelated_annotations_and_resets_stale_owned_fields(self):
        previous = {"review": {"approved": True}, "unity_metadata": {"notes": "keep", "importer_properties": {"stale": 1}}}
        merged = merge_metadata(previous, ExtractionResult("missing", reason="no_sidecar"))
        self.assertEqual(merged["review"], {"approved": True})
        self.assertEqual(merged["unity_metadata"]["notes"], "keep")
        self.assertEqual(merged["unity_metadata"]["importer_properties"], {})
        self.assertEqual(previous["unity_metadata"]["importer_properties"], {"stale": 1})
        preserved = merge_metadata({"unity_metadata": "legacy annotation"}, ExtractionResult("missing"))
        self.assertEqual(preserved["unity_metadata"]["previous_value"], "legacy annotation")


class MetadataIndexTests(ImportFixture):
    def only_asset(self, package):
        return self.session.scalar(select(Asset).where(Asset.package_id == package.id))

    def package(self, meta=None, name="file.png"):
        files = [(name, b"payload")]
        if meta is not None:
            files.append((name + ".meta", meta))
        return self.run_import(make_zip(files))

    def replace_meta(self, key, content):
        if self.storage.exists(key):
            self.storage.delete(key)
        self.storage.save(key, io.BytesIO(content))

    def test_automatic_index_populates_guid_and_nested_importer_settings(self):
        content = sidecar(importer="TextureImporter", properties="  maxTextureSize: 2048\n  mipmaps:\n    enableMipMap: 1\n")
        package = self.package(content)
        asset = self.only_asset(package)
        self.assertEqual(asset.unity_guid, GUID_A)
        self.assertEqual(asset.asset_metadata["unity_metadata"]["status"], "valid")
        self.assertEqual(asset.asset_metadata["unity_metadata"]["importer_properties"]["maxTextureSize"], 2048)
        self.assertEqual(asset.sha256, hashlib.sha256(b"payload").hexdigest())
        with self.storage.open(asset.meta_storage_key) as reader:
            self.assertEqual(reader.read(), content)

    def test_missing_meta_is_graceful_and_never_creates_a_guid(self):
        asset = self.only_asset(self.package())
        self.assertIsNone(asset.unity_guid)
        self.assertEqual(asset.asset_metadata["unity_metadata"]["status"], "missing")

    def test_malformed_and_unsupported_meta_do_not_fail_package_import(self):
        for content, expected in ((b"guid: invalid", "malformed"), (sidecar(importer="FutureImporter"), "unsupported")):
            package = self.package(content)
            self.assertEqual(package.import_status, "completed")
            self.assertEqual(package.total_assets, 1)
            self.assertEqual(self.only_asset(package).asset_metadata["unity_metadata"]["status"], expected)

    def test_same_guid_is_allowed_in_different_packages_and_different_paths(self):
        first = self.package(sidecar())
        second = self.package(sidecar(), "other.prefab")
        third = self.run_import(make_zip([("a", b"a"), ("a.meta", sidecar()), ("b", b"b"), ("b.meta", sidecar())]))
        assets = self.session.scalars(select(Asset)).all()
        self.assertEqual(len(assets), 4)
        self.assertTrue(all(asset.unity_guid == GUID_A for asset in assets))
        self.assertEqual(third.total_assets, 2)
        self.assertNotEqual(first.id, second.id)

    def test_reindex_updates_identity_status_and_settings_while_preserving_relations(self):
        package = self.package(sidecar(importer="TextureImporter", properties="  maxTextureSize: 1024\n"))
        asset = self.only_asset(package)
        asset_id = asset.id
        asset.asset_metadata = {**asset.asset_metadata, "user_annotations": {"rating": 5}}
        asset.asset_metadata["unity_metadata"]["notes"] = "reviewer note"
        tag = Tag(name="Keep", slug="keep")
        asset.tags.append(tag)
        collection = Collection(name="Favorites")
        collection.assets.append(asset)
        self.session.add(collection)
        asset.sha256 = hashlib.sha256(b"payload").hexdigest()
        self.session.commit()
        new_guid = "f" * 32
        self.replace_meta(asset.meta_storage_key, sidecar(new_guid, "TextureImporter", "  maxTextureSize: 4096\n"))
        index_package(self.session, package.id, self.storage)
        updated = self.session.get(Asset, asset_id)
        self.assertEqual(updated.unity_guid, new_guid)
        self.assertEqual(updated.asset_metadata["unity_metadata"]["importer_properties"], {"maxTextureSize": 4096})
        self.assertEqual(updated.asset_metadata["unity_metadata"]["notes"], "reviewer note")
        self.assertEqual(updated.asset_metadata["user_annotations"], {"rating": 5})
        self.assertEqual(updated.tags[0].id, tag.id)
        self.assertEqual(updated.collections[0].id, collection.id)
        self.assertEqual(updated.sha256, hashlib.sha256(b"payload").hexdigest())

    def test_unchanged_reindex_is_idempotent_including_timestamps(self):
        package = self.package(sidecar())
        asset = self.only_asset(package)
        original = asset.id, asset.created_at, asset.updated_at, asset.asset_metadata
        index_package(self.session, package.id, self.storage)
        asset = self.only_asset(package)
        self.assertEqual((asset.id, asset.created_at, asset.updated_at, asset.asset_metadata), original)

    def test_reindex_status_transitions_clear_stale_guid_and_properties(self):
        package = self.package()
        asset_id = self.only_asset(package).id
        meta_key = f"packages/{package.id}/file.png.meta"
        for content, expected, guid in (
            (sidecar(), "valid", GUID_A), (b"guid: invalid", "malformed", None),
            (sidecar(importer="FutureImporter"), "unsupported", GUID_A),
        ):
            self.replace_meta(meta_key, content)
            index_package(self.session, package.id, self.storage)
            current = self.session.get(Asset, asset_id)
            self.assertEqual(current.unity_guid, guid)
            self.assertEqual(current.asset_metadata["unity_metadata"]["status"], expected)
        self.storage.delete(meta_key)
        index_package(self.session, package.id, self.storage)
        current = self.session.get(Asset, asset_id)
        self.assertEqual(current.asset_metadata["unity_metadata"]["status"], "missing")
        self.assertEqual(current.asset_metadata["unity_metadata"]["importer_properties"], {})
        self.assertIsNone(current.unity_guid)
        self.assertIsNone(current.meta_storage_key)

    def test_existing_unverified_guid_without_meta_is_cleared_on_reindex(self):
        package = self.package()
        asset = self.only_asset(package)
        asset.unity_guid = "e" * 32
        self.session.commit()
        index_package(self.session, package.id, self.storage)
        self.assertIsNone(self.only_asset(package).unity_guid)

    def test_case_insensitive_sidecar_association_is_used_for_extraction(self):
        package = self.run_import(make_zip([("File.CS", b"code"), ("File.CS.META", sidecar(importer="MonoImporter"))]))
        asset = self.only_asset(package)
        self.assertEqual(asset.unity_guid, GUID_A)
        self.assertEqual(asset.asset_metadata["unity_metadata"]["importer_type"], "MonoImporter")

    def test_folder_metadata_and_orphans_remain_stored_without_asset_rows(self):
        package = self.run_import(make_zip([("Folder.meta", metadata(folder=True)), ("orphan.meta", sidecar()), ("Folder/file.txt", b"content")]))
        self.assertEqual(package.total_assets, 1)
        self.assertEqual(self.only_asset(package).asset_metadata["unity_metadata"]["status"], "missing")
        with self.storage.open(f"packages/{package.id}/Folder.meta") as reader:
            self.assertEqual(reader.read(), metadata(folder=True))

    def test_read_failure_rolls_back_partial_guid_updates_and_metadata(self):
        package = self.run_import(make_zip([("a", b"a"), ("a.meta", sidecar()), ("b", b"b"), ("b.meta", sidecar())]))
        ids = self.session.scalars(select(Asset.id).where(Asset.package_id == package.id)).all()
        for name in ("a", "b"):
            self.replace_meta(f"packages/{package.id}/{name}.meta", sidecar("f" * 32))
        original_open = self.storage.open

        def fail_second(key):
            if key.endswith("/b.meta"):
                self.session.flush()
                raise StorageReadError("private read diagnostics")
            return original_open(key)

        with patch.object(self.storage, "open", side_effect=fail_second):
            with self.assertRaises(IndexingError):
                index_package(self.session, package.id, self.storage)
        self.assertTrue(all(self.session.get(Asset, asset_id).unity_guid == GUID_A for asset_id in ids))
        self.assertEqual(self.session.get(Package, package.id).total_assets, 2)

    def test_automatic_read_failure_rolls_back_assets_and_cleans_files(self):
        with patch.object(self.storage, "open", side_effect=StorageReadError("private diagnostics")):
            with self.assertRaises(IndexingError) as caught:
                self.package(sidecar())
        package = self.session.get(Package, caught.exception.package_id)
        self.assertEqual(package.import_status, "failed")
        self.assertEqual(package.total_assets, 0)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Asset)), 0)
        self.assertEqual([path for path in self.storage.root.rglob("*") if path.is_file()], [])


class MetadataFormatTests(ImportFixture):
    def require_rar(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable.")

    def assert_guid(self, package):
        asset = self.session.scalar(select(Asset).where(Asset.package_id == package.id, Asset.original_path == "Assets/Example.txt"))
        self.assertIsNotNone(asset)
        self.assertEqual(asset.unity_guid, GUID_A)
        self.assertEqual(asset.asset_metadata["unity_metadata"]["status"], "valid")

    def source(self):
        files = project_files()
        files["Assets/Example.txt.meta"] = sidecar(importer="TextScriptImporter")
        return files

    def test_zip_import_extracts_metadata(self):
        package = self.run_import(make_zip(self.source().items()))
        self.assert_guid(package)

    def test_rar_import_extracts_metadata(self):
        self.require_rar()
        package = self.run_import(stored_rar_project(self.source()), "Source.rar")
        self.assert_guid(package)

    def test_native_unitypackage_extracts_metadata(self):
        package = self.run_import(unitypackage(record(path="Assets/Example.txt")), "Source.unitypackage")
        self.assert_guid(package)

    def test_local_unity_project_extracts_metadata(self):
        root = self.temporary / "Source"
        root.mkdir()
        for key, content in self.source().items():
            path = root / key
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        project = import_local_project(str(root), self.session, self.storage, Settings(UNITY_IMPORT_ALLOWED_ROOTS=[self.temporary]))
        self.assert_guid(project.packages[0])

    def test_archived_unity_zip_extracts_metadata(self):
        project = import_archived_project(io.BytesIO(zip_project(self.source(), "Wrapper/")), "Source.zip", self.session, self.storage, self.config)
        self.assert_guid(project.packages[0])

    def test_archived_unity_rar_extracts_metadata(self):
        self.require_rar()
        project = import_archived_project(io.BytesIO(stored_rar_project(self.source())), "Source.rar", self.session, self.storage, self.config)
        self.assert_guid(project.packages[0])


class MetadataApiTests(ImportFixture):
    def setUp(self):
        super().setUp()
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def test_existing_detail_and_package_list_expose_guid_status_and_importer_settings(self):
        response = self.client.post("/api/v1/packages/import", files={"file": ("Source.zip", make_zip([("file.wav", b"audio"), ("file.wav.meta", sidecar(importer="AudioImporter", properties="  forceToMono: 1\n"))]))})
        self.assertEqual(response.status_code, 201)
        package_id = response.json()["id"]
        listing = self.client.get(f"/api/v1/packages/{package_id}/assets").json()
        asset_id = listing["items"][0]["id"]
        detail = self.client.get(f"/api/v1/assets/{asset_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["unity_guid"], GUID_A)
        info = detail.json()["metadata"]["unity_metadata"]
        self.assertEqual(info["status"], "valid")
        self.assertEqual(info["importer_type"], "AudioImporter")
        self.assertEqual(info["importer_properties"]["forceToMono"], 1)
        self.assertEqual(listing["items"][0]["unity_guid"], GUID_A)

    def test_existing_reindex_endpoint_extracts_older_package_metadata(self):
        package = Package(id=uuid4(), name="Older", source_type="zip", storage_key="archives/old.zip", import_status="completed", total_assets=0)
        self.session.add(package)
        self.session.commit()
        self.storage.save(f"packages/{package.id}/old.cs", io.BytesIO(b"code"))
        self.storage.save(f"packages/{package.id}/old.cs.meta", io.BytesIO(sidecar(importer="MonoImporter")))
        response = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(response.status_code, 200)
        asset = self.client.get(f"/api/v1/packages/{package.id}/assets").json()["items"][0]
        self.assertEqual(asset["unity_guid"], GUID_A)
        self.assertEqual(asset["metadata"]["unity_metadata"]["importer_type"], "MonoImporter")

    def test_invalid_meta_errors_are_status_data_without_private_diagnostics(self):
        package = self.run_import(make_zip([("file", b"file"), ("file.meta", b"guid: invalid private text")]))
        response = self.client.get(f"/api/v1/packages/{package.id}/assets")
        self.assertEqual(response.status_code, 200)
        info = response.json()["items"][0]["metadata"]["unity_metadata"]
        self.assertEqual(info["status"], "malformed")
        self.assertNotIn("private", json.dumps(info))


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class MetadataPostgreSQLTests(unittest.TestCase):
    def test_jsonb_guid_reindex_and_cross_package_duplicates_use_existing_schema(self):
        self.addCleanup(postgres_engine.dispose)
        with tempfile.TemporaryDirectory(prefix="arca-meta-postgres-") as temporary:
            storage = LocalStorageProvider(Path(temporary) / "storage")
            ids = []
            with postgres_engine.connect() as connection:
                transaction = connection.begin()
                try:
                    with Session(bind=connection, join_transaction_mode="create_savepoint") as session:
                        for _ in range(2):
                            package = import_archive(io.BytesIO(make_zip([("file.png", b"texture"), ("file.png.meta", sidecar(importer="TextureImporter", properties="  mipmaps:\n    enableMipMap: 1\n"))])), "Source.zip", session, storage, Settings())
                            ids.append(package.id)
                        assets = session.scalars(select(Asset).where(Asset.package_id.in_(ids))).all()
                        self.assertEqual(len(assets), 2)
                        self.assertTrue(all(asset.unity_guid == GUID_A for asset in assets))
                        asset = assets[0]
                        asset_id = asset.id
                        asset.asset_metadata = {**asset.asset_metadata, "review": "keep"}
                        session.commit()
                        index_package(session, asset.package_id, storage)
                        refreshed = session.get(Asset, asset_id)
                        self.assertEqual(refreshed.asset_metadata["review"], "keep")
                        self.assertEqual(refreshed.asset_metadata["unity_metadata"]["importer_properties"]["mipmaps"]["enableMipMap"], 1)
                finally:
                    transaction.rollback()
            with Session(postgres_engine) as verification:
                self.assertEqual(verification.scalars(select(Asset).where(Asset.package_id.in_(ids))).all(), [])
