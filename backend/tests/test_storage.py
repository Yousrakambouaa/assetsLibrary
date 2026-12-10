"""Storage behavior and security tests using isolated temporary directories."""

import hashlib
import io
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import chdir
from pathlib import Path
from threading import Barrier
from unittest.mock import MagicMock, patch

from app.config import Settings, settings
from app.core.paths import REPOSITORY_ROOT
from app.storage import (
    InvalidStorageKeyError,
    LocalStorageProvider,
    StorageConfigurationError,
    StorageDeleteError,
    StorageFileExistsError,
    StorageFileNotFoundError,
    StorageProvider,
    StorageReadError,
    StorageWriteError,
    create_storage_provider,
    get_storage_provider,
)


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.root = self.directory / "storage"
        self.storage = LocalStorageProvider(self.root)
        get_storage_provider.cache_clear()
        self.addCleanup(get_storage_provider.cache_clear)

    def assert_no_temporary_files(self):
        self.assertEqual(list(self.root.rglob(".arca-write-*.tmp")), [])

    def directory_link(self, link: Path, target: Path):
        try:
            link.symlink_to(target, target_is_directory=True)
        except OSError:
            if os.name != "nt":
                raise
            # Junctions need no Windows symlink privilege and are also escapes.
            import _winapi

            _winapi.CreateJunction(str(target), str(link))

    def test_provider_contract_is_abstract(self):
        with self.assertRaises(TypeError):
            StorageProvider()

    def test_initializes_expected_directories(self):
        self.assertEqual(
            {path.name for path in self.root.iterdir()},
            {"archives", "packages", "thumbnails", "exports", "temp"},
        )
        self.assertTrue(all(path.is_dir() for path in self.root.iterdir()))
        LocalStorageProvider(self.root)  # Initialization is idempotent.

    def test_save_open_exists_size_and_filename_preservation(self):
        key = "packages/Example Pack/Textures/\u00e9t\u00e9 Diffuse.PNG"
        content = b"\x00\xff\x80binary\r\ncontents"
        source = io.BytesIO(content)

        self.assertEqual(self.storage.save(key, source), key)
        self.assertFalse(source.closed)
        self.assertTrue(self.storage.exists(key))
        self.assertEqual(self.storage.get_size(key), len(content))
        self.assertTrue((self.root / key).is_file())
        with self.storage.open(key) as reader:
            self.assertEqual(reader.read(), content)
        self.assertTrue(reader.closed)
        self.assert_no_temporary_files()

    def test_save_starts_at_current_stream_position(self):
        source = io.BytesIO(b"prefix contents")
        source.seek(7)
        self.storage.save("archives/file.bin", source)
        with self.storage.open("archives/file.bin") as reader:
            self.assertEqual(reader.read(), b"contents")

    def test_empty_file_and_sha256(self):
        key = self.storage.save("exports/empty.bin", io.BytesIO())
        self.assertEqual(self.storage.get_size(key), 0)
        self.assertEqual(list(self.storage.stream(key)), [])
        self.assertEqual(self.storage.calculate_sha256(key), hashlib.sha256(b"").hexdigest())

    def test_delete_only_removes_requested_file(self):
        self.storage.save("packages/nested/a.bin", io.BytesIO(b"a"))
        self.storage.save("packages/nested/b.bin", io.BytesIO(b"b"))
        self.storage.delete("packages/nested/a.bin")

        self.assertFalse(self.storage.exists("packages/nested/a.bin"))
        self.assertTrue(self.storage.exists("packages/nested/b.bin"))
        self.assertTrue((self.root / "packages/nested").is_dir())

    def test_missing_files_have_consistent_errors(self):
        key = "packages/missing/file.bin"
        self.assertFalse(self.storage.exists(key))
        for operation in (
            self.storage.open, self.storage.get_size, self.storage.delete,
            self.storage.calculate_sha256, lambda key: list(self.storage.stream(key)),
        ):
            with self.subTest(operation=operation):
                with self.assertRaises(StorageFileNotFoundError):
                    operation(key)

    def test_directories_are_not_files_and_cannot_be_deleted(self):
        self.assertFalse(self.storage.exists("packages"))
        with self.assertRaises(InvalidStorageKeyError):
            self.storage.delete("packages")
        self.assertTrue((self.root / "packages").is_dir())

    def test_duplicate_save_preserves_original_data(self):
        key = self.storage.save("packages/file.bin", io.BytesIO(b"original"))
        source = MagicMock()
        with self.assertRaises(StorageFileExistsError):
            self.storage.save(key, source)
        source.read.assert_not_called()
        with self.storage.open(key) as reader:
            self.assertEqual(reader.read(), b"original")
        self.assert_no_temporary_files()

    def test_concurrent_writers_never_overwrite(self):
        barrier = Barrier(2)

        class ConcurrentStream(io.BytesIO):
            def read(self, size=-1):
                if self.tell() == 0:
                    barrier.wait(timeout=10)
                return super().read(size)

        def write(content):
            try:
                self.storage.save("packages/concurrent.bin", ConcurrentStream(content))
                return "saved", content
            except StorageFileExistsError:
                return "duplicate", content

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(write, (b"first", b"second")))
        self.assertEqual(sorted(status for status, _ in results), ["duplicate", "saved"])
        winner = next(content for status, content in results if status == "saved")
        with self.storage.open("packages/concurrent.bin") as reader:
            self.assertEqual(reader.read(), winner)
        self.assert_no_temporary_files()

    def test_large_save_stream_and_hash_use_bounded_chunks(self):
        total_size = 12 * 1024 * 1024 + 123
        save_chunk_size = 64 * 1024

        class GeneratedStream:
            def __init__(self):
                self.remaining = total_size
                self.reads = 0

            def read(self, size):
                if not 0 < size <= save_chunk_size:
                    raise AssertionError("The storage provider attempted an unbounded read.")
                self.reads += 1
                size = min(size, self.remaining)
                self.remaining -= size
                return b"x" * size

        source = GeneratedStream()
        key = self.storage.save("archives/large.bin", source, chunk_size=save_chunk_size)
        self.assertGreater(source.reads, 1)
        self.assertEqual(self.storage.get_size(key), total_size)
        digest = hashlib.sha256()
        streamed_size = 0
        for chunk in self.storage.stream(key, chunk_size=32768):
            self.assertLessEqual(len(chunk), 32768)
            self.assertTrue(chunk)
            self.assertEqual(chunk, b"x" * len(chunk))
            digest.update(chunk)
            streamed_size += len(chunk)
        self.assertEqual(streamed_size, total_size)
        self.assertEqual(self.storage.calculate_sha256(key, chunk_size=65536), digest.hexdigest())
        self.assert_no_temporary_files()

    def test_early_stream_close_releases_reader(self):
        key = self.storage.save("packages/file.bin", io.BytesIO(b"abcdef"))
        reader = self.storage.open(key)
        with patch.object(self.storage, "open", return_value=reader):
            chunks = self.storage.stream(key, chunk_size=2)
            self.assertEqual(next(chunks), b"ab")
            chunks.close()
        self.assertTrue(reader.closed)

    def test_invalid_chunk_sizes(self):
        for size in (0, -1, True, 1.5, "100"):
            for operation in (
                lambda: self.storage.save("temp/file.bin", io.BytesIO(b"x"), chunk_size=size),
                lambda: list(self.storage.stream("temp/file.bin", chunk_size=size)),
                lambda: self.storage.calculate_sha256("temp/file.bin", chunk_size=size),
            ):
                with self.subTest(size=size, operation=operation):
                    with self.assertRaises(ValueError):
                        operation()

    def test_invalid_keys_are_rejected_for_every_operation(self):
        keys = (
            "", ".", "..", "../outside.bin", "packages/../../outside.bin",
            "/absolute.bin", "//server/share/file.bin", "C:/absolute.bin", "C:relative.bin",
            "packages\\file.bin", "packages//file.bin", "packages/./file.bin",
            "packages/file.bin/", "packages/file.bin:stream", "packages/null\x00.bin",
            "packages/control\n.bin", "packages/trailing.", "packages/trailing ",
            "packages/CON.txt", "packages/lpt1", "packages/question?.bin", None,
        )
        for key in keys:
            for operation in (
                lambda: self.storage.save(key, io.BytesIO(b"x")),
                lambda: self.storage.open(key), lambda: self.storage.exists(key),
                lambda: self.storage.get_size(key), lambda: self.storage.delete(key),
                lambda: list(self.storage.stream(key)),
                lambda: self.storage.calculate_sha256(key),
            ):
                with self.subTest(key=key, operation=operation):
                    with self.assertRaises(InvalidStorageKeyError):
                        operation()
        self.assert_no_temporary_files()

    def test_directory_symlink_or_junction_escape_is_blocked(self):
        outside = self.directory / "outside"
        outside.mkdir()
        (outside / "protected.bin").write_bytes(b"unchanged")
        self.directory_link(self.root / "packages/escape", outside)
        key = "packages/escape/protected.bin"

        for operation in (
            lambda: self.storage.save(key, io.BytesIO(b"replace")),
            lambda: self.storage.open(key), lambda: self.storage.exists(key),
            lambda: self.storage.get_size(key), lambda: self.storage.delete(key),
            lambda: list(self.storage.stream(key)),
            lambda: self.storage.calculate_sha256(key),
            lambda: self.storage.save("packages/escape/new.bin", io.BytesIO(b"new")),
        ):
            with self.subTest(operation=operation):
                with self.assertRaises(InvalidStorageKeyError):
                    operation()
        self.assertEqual((outside / "protected.bin").read_bytes(), b"unchanged")
        self.assertFalse((outside / "new.bin").exists())

    def test_symlink_or_junction_cannot_be_the_storage_root(self):
        link = self.directory / "linked-root"
        self.directory_link(link, self.root)
        with self.assertRaises(InvalidStorageKeyError):
            LocalStorageProvider(link)

    def test_existing_standard_directory_link_is_rejected(self):
        other_root = self.directory / "other-storage"
        other_root.mkdir()
        outside = self.directory / "outside"
        outside.mkdir()
        self.directory_link(other_root / "archives", outside)
        with self.assertRaises(InvalidStorageKeyError):
            LocalStorageProvider(other_root)

    def test_failed_source_read_cleans_up_incomplete_write(self):
        source = MagicMock()
        source.read.side_effect = [b"partial", OSError("input failed")]
        with self.assertRaises(StorageWriteError):
            self.storage.save("packages/failed.bin", source)
        self.assertFalse(self.storage.exists("packages/failed.bin"))
        self.assert_no_temporary_files()
        self.assertEqual(list((self.root / "packages").iterdir()), [])

    def test_text_stream_is_rejected_and_cleaned_up(self):
        with self.assertRaises(StorageWriteError):
            self.storage.save("packages/text.bin", io.StringIO("not binary"))
        self.assertFalse(self.storage.exists("packages/text.bin"))
        self.assert_no_temporary_files()

    def test_failed_sync_cleans_up_incomplete_write(self):
        with patch("app.storage.local.os.fsync", side_effect=OSError("sync failed")):
            with self.assertRaises(StorageWriteError):
                self.storage.save("packages/failed.bin", io.BytesIO(b"content"))
        self.assertFalse(self.storage.exists("packages/failed.bin"))
        self.assert_no_temporary_files()

    def test_failed_atomic_publication_cleans_up_incomplete_write(self):
        with patch.object(Path, "hardlink_to", side_effect=OSError("publication failed")):
            with self.assertRaises(StorageWriteError):
                self.storage.save("packages/failed.bin", io.BytesIO(b"content"))
        self.assertFalse(self.storage.exists("packages/failed.bin"))
        self.assert_no_temporary_files()

    def test_read_and_delete_permission_errors_are_provider_errors(self):
        key = self.storage.save("packages/file.bin", io.BytesIO(b"content"))
        with patch("app.storage.local.os.open", side_effect=PermissionError("denied")):
            with self.assertRaises(StorageReadError):
                self.storage.open(key)
        with patch.object(Path, "unlink", side_effect=PermissionError("denied")):
            with self.assertRaises(StorageDeleteError):
                self.storage.delete(key)
        self.assertTrue(self.storage.exists(key))

    def test_stream_read_errors_close_reader(self):
        reader = MagicMock()
        reader.__enter__.return_value = reader
        reader.read.side_effect = [b"partial", OSError("read failed")]
        with patch.object(self.storage, "open", return_value=reader):
            chunks = self.storage.stream("packages/file.bin")
            self.assertEqual(next(chunks), b"partial")
            with self.assertRaises(StorageReadError):
                next(chunks)
        reader.__exit__.assert_called_once()

    def test_relative_configuration_is_independent_of_working_directory(self):
        with chdir(self.directory):
            configured = Settings(STORAGE_ROOT="storage")
            provider = LocalStorageProvider(os.path.relpath(self.root, REPOSITORY_ROOT))
        self.assertEqual(configured.STORAGE_ROOT, REPOSITORY_ROOT / "storage")
        self.assertEqual(provider.root, self.root)
        self.assertFalse((self.directory / "storage/storage").exists())

    def test_factory_selects_local_provider_and_rejects_unsupported_providers(self):
        provider = create_storage_provider("local", self.root)
        self.assertIsInstance(provider, StorageProvider)
        self.assertEqual(provider.root, self.root)
        with self.assertRaises(StorageConfigurationError):
            create_storage_provider("unsupported", self.directory / "unused")
        self.assertFalse((self.directory / "unused").exists())

    def test_configured_factory_is_lazy_and_cached(self):
        root = self.directory / "lazy-storage"
        with patch.object(settings, "STORAGE_PROVIDER", "local"), patch.object(
            settings, "STORAGE_ROOT", root
        ):
            self.assertFalse(root.exists())
            provider = get_storage_provider()
            self.assertIs(provider, get_storage_provider())
            self.assertEqual(provider.root, root)
            self.assertTrue((root / "temp").is_dir())


if __name__ == "__main__":
    unittest.main()
