from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from app.services.sprite_preview import Unsupported
from app.services.unity_preview_queue import claim, finish, status
from app.services.unity_preview_staging import unity_path, verified_data


class UnityPreviewTests(unittest.TestCase):
    def test_motion_poster_prefers_visible_particle_color_over_white_peak(self):
        from PIL import Image
        from app.services.unity_worker.__main__ import make_artifacts

        with TemporaryDirectory() as directory:
            scratch = Path(directory)
            (scratch / "0.motion").write_text("2 0 0", encoding="utf-8")
            for index, color in enumerate(((255, 255, 255), (35, 110, 205))):
                frame = Image.new("RGB", (512, 512), (34, 38, 49))
                frame.paste(color, (225, 225, 285, 285))
                frame.save(scratch / f"0-{index}.png")
            manifest, _ = make_artifacts(scratch, 0, SimpleNamespace(mode="prefab"))
            self.assertEqual(manifest["poster_index"], 1)

    def test_dense_particle_capture_preserves_blank_timing_and_compresses(self):
        from io import BytesIO
        from PIL import Image
        from app.services.unity_worker.__main__ import make_artifacts

        with TemporaryDirectory() as directory:
            scratch = Path(directory)
            (scratch / "0.motion").write_text("3 0 0", encoding="utf-8")
            for index in range(3):
                image = Image.new("RGB", (512, 512), (228, 229, 231))
                if index == 1:
                    image.paste((30, 90, 130), (230, 230, 260, 260))
                image.save(scratch / f"0-{index}.png")
            manifest, frames = make_artifacts(scratch, 0, SimpleNamespace(mode="prefab"))
            self.assertEqual(manifest["poster_index"], 1)
            self.assertEqual(manifest["duration"], 0.125)
            self.assertFalse(manifest["loop"])
            self.assertEqual(len(frames), 3)
            for frame in frames:
                with Image.open(BytesIO(frame)) as image:
                    self.assertEqual(image.format, "WEBP")

    def test_legacy_prefab_metadata_is_validated_then_normalized(self):
        from app.services.unity_preview_staging import stage_metadata

        guid = "a" * 32
        asset = SimpleNamespace(extension=".prefab", unity_guid=guid)
        source = b"%YAML 1.1\n--- !u!1 &1\nGameObject:\n"
        meta = (f"fileFormatVersion: 2\r\nguid: {guid}\r\n"
                "timeCreated: 1522724743\r\nlicenseType: Store\r\n"
                "NativeFormatImporter:\r\n  externalObjects: {}\r\n"
                "  mainObjectFileID: 100100000\r\n  userData: \r\n").encode()
        normalized = stage_metadata(asset, meta)
        self.assertIn(b"PrefabImporter:\n", normalized)
        self.assertIn(guid.encode(), normalized)
        self.assertNotIn(b"mainObjectFileID", normalized)
        self.assertIn(b"NativeFormatImporter", meta)
        self.assertEqual(verified_data(asset, source, meta), set())
        self.assertEqual(stage_metadata(asset, normalized), normalized)
        self.assertEqual(verified_data(asset, source, normalized), set())

        for original, replacement in (
            (guid.encode(), b"b" * 32),
            (b"fileFormatVersion: 2", b"fileFormatVersion: 3"),
            (b"NativeFormatImporter:", b"ScriptedImporter:"),
            (b"externalObjects: {}", b"externalObjects: *alias"),
            (b"mainObjectFileID: 100100000", b"mainObjectFileID: 11"),
            (b"  userData: ", b"  userData: payload"),
            (b"  userData: ", b"  externalObjects: {}"),
            (b"  userData: ", b"  m_Script: {fileID: 1}"),
            (b"  userData: ", b"--- !u!1 &1"),
        ):
            with self.subTest(replacement=replacement), self.assertRaises(Unsupported):
                verified_data(asset, source, meta.replace(original, replacement))
        with self.assertRaisesRegex(Unsupported, "outside the static allowlist"):
            verified_data(asset, b"%YAML 1.1\n--- !u!114 &1\nMonoBehaviour:\n", meta)

    def test_old_metadata_rejection_is_requeued_only_once(self):
        from app.services.unity_preview_queue import connection, METADATA_REJECTION

        with TemporaryDirectory() as directory, patch(
            "app.services.unity_preview_queue.settings.UNITY_PREVIEW_WORKSPACE", Path(directory)
        ):
            row = SimpleNamespace(id="logical")
            asset = SimpleNamespace(extension=".prefab")
            old = {"status": "unsupported", "message": METADATA_REJECTION}
            import json
            with connection() as db:
                db.execute("INSERT INTO unity_jobs_v2 VALUES (?, ?, 'unsupported', ?, 0, NULL, NULL)",
                           ("key", "logical", json.dumps(old)))
            self.assertEqual(status(None, row, asset, None, key="key")["status"], "pending")
            owner, _ = claim()
            finish("key", owner, old)
            self.assertEqual(status(None, row, asset, None, key="key")["status"], "unsupported")

    def test_script_component_and_dangerous_path_are_rejected(self):
        for path in ("../foo.fbx", "Assets/Editor/foo.cs", "Assets/Plugins/foo.fbx", "Assets/CON.fbx"):
            with self.subTest(path=path), self.assertRaises(Unsupported):
                unity_path(path)
        self.assertEqual(unity_path("Package/Scene.prefab"), "Assets/Package/Scene.prefab")
        guid = "1" * 32
        asset = SimpleNamespace(extension=".prefab", unity_guid=guid)
        meta = f"fileFormatVersion: 2\nguid: {guid}\nPrefabImporter:\n".encode()
        with self.assertRaisesRegex(Unsupported, "outside the static allowlist"):
            verified_data(asset, b"%YAML 1.1\n--- !u!114 &1\nMonoBehaviour:\n", meta)
        self.assertEqual(verified_data(asset, b"%YAML 1.1\n--- !u!1 &1\nGameObject:\n", meta), set())

    def test_persistent_status_lease_ownership_and_retry(self):
        with TemporaryDirectory() as directory:
            with patch("app.services.unity_preview_queue.settings.UNITY_PREVIEW_WORKSPACE", Path(directory)), patch(
                "app.services.unity_preview_queue.revision", return_value="job-key"
            ):
                row = SimpleNamespace(id="logical")
                def read_status(**kwargs):
                    return status(None, row, None, None, **kwargs)["status"]
                self.assertEqual(read_status(), "pending")
                owner, jobs = claim()
                self.assertEqual([job["key"] for job in jobs], ["job-key"])
                self.assertEqual(read_status(), "processing")
                finish("job-key", "not-the-owner", {"status": "completed"})
                self.assertEqual(read_status(), "processing")
                finish("job-key", owner, {"status": "failed"})
                self.assertEqual(read_status(), "failed")
                self.assertEqual(read_status(retry=True), "pending")
                owner, _ = claim()
                finish("job-key", owner, {"status": "completed"})
                self.assertEqual(read_status(retry=True), "completed")

    def test_native_reservation_deduplicates_and_result_survives_reads(self):
        from app.services.native_preview_cache import reserve_native, save_native, read_native
        with TemporaryDirectory() as directory, patch(
            "app.services.unity_preview_queue.settings.UNITY_PREVIEW_WORKSPACE", Path(directory)
        ):
            owner = reserve_native("native")
            self.assertIsNotNone(owner)
            self.assertIsNone(reserve_native("native"))
            save_native("native", {"status": "completed"}, "different-owner")
            self.assertIsNone(read_native("native"))
            save_native("native", {"status": "unsupported"}, owner)
            self.assertEqual(read_native("native"), {"status": "unsupported"})

    def test_repeated_abandonment_reaches_terminal_failure(self):
        from app.services.unity_preview_queue import connection
        with TemporaryDirectory() as directory, patch(
            "app.services.unity_preview_queue.settings.UNITY_PREVIEW_WORKSPACE", Path(directory)
        ), patch("app.services.unity_preview_queue.revision", return_value="abandoned"):
            row = SimpleNamespace(id="logical")
            status(None, row, None, None)
            for _ in range(2):
                _, jobs = claim()
                self.assertEqual(len(jobs), 1)
                with connection() as db:
                    db.execute("UPDATE unity_jobs_v2 SET lease=0")
            self.assertEqual(claim()[1], [])
            self.assertEqual(status(None, row, None, None)["status"], "failed")
