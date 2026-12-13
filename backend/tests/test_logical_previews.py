from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PIL import Image

from app.services.geometry_thumbnail import geometry_thumbnail
from app.services.logical_preview import cached, key_for
from app.services.sprite_preview import Unsupported, sprite_images, sprite_sequence
from app.storage.local import LocalStorageProvider


class LogicalPreviewTests(unittest.TestCase):
    def test_slice_uses_bottom_left_and_preserves_transparency(self):
        image = Image.new("RGBA", (4, 4))
        image.putpixel((1, 3), (255, 0, 0, 200))
        image.putpixel((1, 0), (0, 0, 255, 255))
        source = BytesIO()
        image.save(source, "PNG")
        meta = """  spriteMode: 2
    - serializedVersion: 2
      name: sample
      rect:
        serializedVersion: 2
        x: 1
        y: 0
        width: 2
        height: 1
      internalID: 21300008
"""
        with Image.open(BytesIO(sprite_images(source.getvalue(), meta, ["21300008"])["21300008"])) as sprite:
            self.assertEqual(sprite.size, (2, 1))
            self.assertEqual(list(sprite.get_flattened_data()), [(255, 0, 0, 200), (0, 0, 0, 0)])
        with self.assertRaises(Unsupported):
            sprite_images(source.getvalue(), meta, ["21300009"])

    def test_animation_timing_and_missing_frames(self):
        guid = "1" * 32
        track = f"""  m_PPtrCurves:
  - curve:
    - time: 0
      value: {{fileID: 9, guid: {guid}, type: 3}}
    - time: 0.125
      value: {{fileID: 7, guid: {guid}, type: 3}}
    attribute: m_Sprite
    path:
    classID: 212
  m_AnimationClipSettings:
    m_StopTime: 0.25
    m_LoopTime: 1
"""
        self.assertEqual(sprite_sequence(track, True), ([(0, "9", guid), (0.125, "7", guid)], 0.25, True))
        with self.assertRaises(Unsupported):
            sprite_sequence(track.replace("fileID: 7, guid:", "fileID: 0, unknown:"), True)

    def test_geometry_and_content_addressed_cache(self):
        mesh = b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n"
        image = geometry_thumbnail(mesh, ".obj")
        with Image.open(BytesIO(image)) as loaded:
            self.assertIsNotNone(loaded.getbbox())
        self.assertNotEqual(key_for(mesh, b"meta"), key_for(mesh, b"edited meta"))
        with TemporaryDirectory() as directory:
            storage = LocalStorageProvider(Path(directory))
            key = key_for(mesh)
            result = cached(storage, key, lambda: ({"kind": "geometry"}, [image]))
            self.assertEqual(result["status"], "completed")
            self.assertEqual(cached(storage, key, lambda: self.fail("cache should be reused")), result)
