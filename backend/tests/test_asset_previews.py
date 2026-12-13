import io
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from PIL import Image

from app.api.v1.endpoints import previews
from app.database import get_db
from app.main import create_app
from app.storage.factory import get_storage_provider
from app.storage.local import LocalStorageProvider


class AssetPreviewsTest(unittest.TestCase):
    def setUp(self):
        root = self.enterContext(tempfile.TemporaryDirectory())
        self.storage = LocalStorageProvider(root)
        self.asset_id = uuid4()
        self.asset = SimpleNamespace(package_id=uuid4(), extension=".png", updated_at=None,
                                     sha256=None, storage_key="", file_size=0)
        application = create_app()
        application.dependency_overrides[get_db] = lambda: None
        application.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.enterContext(patch.object(previews, "get", side_effect=lambda _, id: self.asset if id == self.asset_id else None))
        self.addCleanup(previews.thumbnail_bytes.cache_clear)
        self.client = self.enterContext(TestClient(application))
        self.path = f"/api/v1/assets/{self.asset_id}"

    def store(self, extension, content):
        self.asset.extension = extension
        self.asset.storage_key = f"packages/{self.asset.package_id}/{uuid4()}{extension}"
        self.asset.file_size = len(content)
        self.storage.save(self.asset.storage_key, io.BytesIO(content))

    def test_image_dimensions_content_and_small_thumbnail(self):
        source = io.BytesIO()
        Image.new("RGBA", (600, 420), (255, 20, 40, 80)).save(source, format="PNG")
        self.store(".png", source.getvalue())
        capability = self.client.get(self.path + "/preview").json()
        self.assertEqual((capability["status"], capability["width"], capability["height"]), ("available", 600, 420))
        response = self.client.get(self.path + "/content")
        self.assertEqual(response.content, source.getvalue())
        self.assertEqual(response.headers["x-content-type-options"], "nosniff")
        self.assertIn("sandbox", response.headers["content-security-policy"])
        thumbnail = self.client.get(self.path + "/thumbnail")
        with Image.open(io.BytesIO(thumbnail.content)) as image:
            self.assertEqual(image.size, (256, 179))
            self.assertEqual(image.mode, "RGBA")
        self.assertIn("max-age=", thumbnail.headers["cache-control"])

    def test_audio_byte_ranges(self):
        data = b"RIFF\x34\x00\x00\x00WAVE" + b"\x00" * 48
        self.store(".wav", data)
        self.assertEqual(self.client.get(self.path + "/preview").json()["status"], "limited")
        partial = self.client.get(self.path + "/content", headers={"Range": "bytes=3-5"})
        self.assertEqual((partial.status_code, partial.content), (206, data[3:6]))
        self.assertEqual(partial.headers["content-range"], f"bytes 3-5/{len(data)}")
        self.assertEqual(self.client.get(self.path + "/content", headers={"Range": "bytes=-3"}).content, data[-3:])
        self.assertEqual(self.client.get(self.path + "/content", headers={"Range": "bytes=999-"}).status_code, 416)

    def test_source_is_bounded_plain_text_and_active_formats_are_refused(self):
        code = b"<script>not executed</script>"
        self.store(".xml", code)
        with patch.object(previews.settings, "PREVIEW_MAX_TEXT_BYTES", 12):
            self.assertTrue(self.client.get(self.path + "/preview").json()["truncated"])
            response = self.client.get(self.path + "/content")
        self.assertEqual(response.content, code[:12])
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))
        for extension in (".svg", ".html"):
            self.store(extension, code)
            self.assertEqual(self.client.get(self.path + "/content").status_code, 415)

    def test_missing_wrong_format_invalid_id_and_limits(self):
        self.store(".png", b"not an image")
        self.assertEqual(self.client.get(self.path + "/preview").json()["status"], "invalid")
        with patch.object(previews.settings, "PREVIEW_MAX_IMAGE_BYTES", 1):
            self.assertEqual(self.client.get(self.path + "/content").status_code, 413)
        self.asset.storage_key = f"packages/{self.asset.package_id}/../secrets"
        self.assertEqual(self.client.get(self.path + "/preview").json()["status"], "unavailable")
        self.assertEqual(self.client.get(self.path + "/content").status_code, 404)
        self.asset.storage_key = f"packages/{self.asset.package_id}/absent.png"
        self.assertEqual(self.client.get(self.path + "/content").status_code, 404)
        self.assertEqual(self.client.get("/api/v1/assets/not-a-uuid/preview").status_code, 422)
        self.assertEqual(self.client.get(f"/api/v1/assets/{uuid4()}/preview").status_code, 404)

    def test_binary_unity_file_is_not_reported_as_text(self):
        self.store(".asset", b"\x00\x00UnityFS")
        self.assertEqual(self.client.get(self.path + "/preview").json()["status"], "invalid")
