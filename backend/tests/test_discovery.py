"""Discovery operates over existing Unity files and never rewrites their index."""
import io
import tempfile
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.api.v1.endpoints.discovery import list_logical_assets
from app.models import Asset, AssetDiscovery, Category, Dependency, Package
from app.services.discovery.membership import assembled_files
from app.services.discovery.service import discover, logical_id
from app.services.discovery.structure import inspect_serialized
from app.storage.local import LocalStorageProvider
from tests.database_helpers import create_test_schema

GUID = "c" * 32
AMBIGUOUS = "e" * 32
MISSING = "d" * 32
PREFAB = """%YAML 1.1
--- !u!1 &1
GameObject:
  m_Name: Test Effect
--- !u!4 &2
Transform:
  m_GameObject: {fileID: 1}
  m_Father: {fileID: 0}
--- !u!198 &3
ParticleSystem:
  m_GameObject: {fileID: 1}
  m_Material: {fileID: 21, guid: %s, type: 2}
"""


class DiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine("sqlite://")
        self.addCleanup(self.engine.dispose)
        create_test_schema(self.engine)
        self.session = self.enterContext(Session(self.engine))
        self.storage = LocalStorageProvider(self.enterContext(tempfile.TemporaryDirectory()))
        self.package = Package(name="Existing package", source_type="zip", import_status="completed",
                               storage_key="archives/test", total_assets=0)
        self.category = Category(name="Test", slug="test")
        self.session.add_all([self.package, self.category])
        self.session.flush()

    def asset(self, path, contents, guid=None, metadata=None):
        key = f"packages/{self.package.id}/{path}"
        data = contents.encode() if isinstance(contents, str) else contents
        self.storage.save(key, io.BytesIO(data))
        name = path.split("/")[-1]
        item = Asset(package_id=self.package.id, category_id=self.category.id, name=name,
                     extension="." + name.rsplit(".", 1)[1].lower(), original_path=path,
                     storage_key=key, file_size=len(data), unity_guid=guid,
                     sha256="a" * 64, asset_metadata=metadata or {})
        self.session.add(item)
        self.session.flush()
        return item

    def edge(self, source, target, guid, status="resolved"):
        self.session.add(Dependency(source_asset_id=source.id, target_asset_id=target.id if target else None,
                                    referenced_guid=guid, dependency_type="serialized_guid", resolution_status=status))

    def test_refresh_preserves_index_and_override_and_groups_shared_cycles(self):
        first = self.asset("Effects/Mist.prefab", PREFAB.replace("%s", GUID), "a" * 32)
        second = self.asset("Effects/Dust.prefab", PREFAB.replace("%s", GUID), "b" * 32)
        material = self.asset("Materials/Glow.mat", "%YAML 1.1\n--- !u!21 &21\nMaterial:\n  m_Name: Glow\n", GUID)
        variant = self.asset("Effects/Tint.prefab",
                             f"%YAML 1.1\n--- !u!1001 &9\nPrefabInstance:\n  m_SourcePrefab: {{fileID: 1, guid: {first.unity_guid}, type: 3}}\n")
        self.asset("LICENSE.txt", "License reference")
        self.asset("Notes/Broken.prefab", "%YAML 1.1\n--- invalid")
        self.edge(first, material, GUID)
        self.edge(second, material, GUID)
        self.edge(material, first, first.unity_guid)
        self.edge(first, None, MISSING, "missing")
        self.edge(first, None, AMBIGUOUS, "ambiguous")
        self.session.commit()

        summary = discover(self.session, self.package.id, self.storage)
        self.session.commit()
        self.assertEqual((summary["physical_files_before"], summary["physical_files_after"]), (6, 6))
        self.assertEqual(summary["logical_candidates"], 4)
        self.assertEqual(summary["shared_resources"], 2)
        row = self.session.get(AssetDiscovery, logical_id(first.id))
        self.assertEqual(row.kind, "vfx")
        self.assertEqual(row.evidence["owned_components"]["ParticleSystem"], 1)
        self.assertEqual(row.evidence["documentation"][0]["path"], "LICENSE.txt")
        self.assertEqual(self.session.get(AssetDiscovery, logical_id(variant.id)).kind, "vfx")
        self.assertEqual(list_logical_assets(self.session, self.package.id)["total"], 4)
        self.assertEqual(list_logical_assets(self.session, self.package.id, role="all")["total"], 6)
        files, edges, coverage = assembled_files(self.session, variant.id)
        self.assertEqual({item["id"]: item["depth"] for item in files}, {variant.id: 0, first.id: 1, material.id: 2})
        self.assertEqual({item["status"] for item in edges}, {"resolved", "missing", "ambiguous"})
        self.assertFalse(coverage["truncated"])
        self.assertTrue(coverage["supplemental"])
        row.manual_override = {"name": "Curated mist", "role": "supporting"}
        self.session.commit()
        discover(self.session, self.package.id, self.storage)
        self.session.commit()
        self.assertEqual(self.session.get(AssetDiscovery, row.id).manual_override["name"], "Curated mist")
        self.assertEqual(list_logical_assets(self.session, self.package.id)["total"], 3)
        self.assertEqual(self.session.scalar(select(func.count()).select_from(Dependency)), 5)
        self.assertEqual(self.session.get(Asset, first.id).sha256, "a" * 64)

    def test_binary_malformed_and_incomplete_evidence_stays_uncertain(self):
        binary = self.asset("VFX.prefab", b"\x00\x01", metadata={"unity_metadata": None})
        malformed = self.asset("Fake.prefab", "%YAML 1.1\n--- invalid")
        texture = self.asset("Texture.png", b"fake image")
        unrelated = self.asset("Model.fbx", b"not a model", metadata={"unity_metadata": {"importer_type": "ModelImporter"}})
        summary = discover(self.session, self.package.id, self.storage)
        self.assertEqual(summary["logical_candidates"], 0)
        self.assertEqual(summary["roles"], {"uncertain": 4})
        self.assertEqual(self.session.get(AssetDiscovery, logical_id(binary.id)).evidence["structure"], "unsupported")
        for item in (malformed, texture, unrelated):
            self.assertEqual(self.session.get(AssetDiscovery, logical_id(item.id)).role, "uncertain")
        self.assertEqual(inspect_serialized((PREFAB.replace("%s", GUID)).encode(), prefix=True).status, "bounded")

    def test_valid_standalone_image_without_meta_is_reusable_but_fake_image_is_not(self):
        # A tiny valid PNG signature/body is sufficient for format recognition here;
        # the independent native-preview tests exercise full image decoding.
        png = (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"
               + b"\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00"
               + b"\x1f\x15\xc4\x89\x00\x00\x00\x0bIDATx\x9cc\x00\x02\x00\x00\x05\x00\x01"
               + b"\xa5\xf6\x45\x40\x00\x00\x00\x00IEND\xaeB\x60\x82")
        image = self.asset("Art/ArcadeIcon.png", png, metadata={"unity_metadata": {"status": "missing"}})
        fake = self.asset("Art/Fake.png", b"not actually a png", metadata={"unity_metadata": {"status": "missing"}})
        summary = discover(self.session, self.package.id, self.storage)
        self.assertEqual(summary["logical_candidates"], 1)
        row = self.session.get(AssetDiscovery, logical_id(image.id))
        self.assertEqual((row.role, row.kind), ("independent", "texture"))
        self.assertIn("without a Unity sidecar", row.evidence["rule"])
        self.assertEqual(self.session.get(AssetDiscovery, logical_id(fake.id)).role, "uncertain")

    def test_variant_with_ambiguous_source_is_not_promoted(self):
        self.asset("One.prefab", PREFAB.replace("%s", GUID), GUID)
        self.asset("Two.prefab", PREFAB.replace("%s", GUID), GUID)
        variant = self.asset("Variant.prefab",
                             f"%YAML 1.1\n--- !u!1001 &9\nPrefabInstance:\n  m_SourcePrefab: {{fileID: 1, guid: {GUID}, type: 3}}\n")
        discover(self.session, self.package.id, self.storage)
        row = self.session.get(AssetDiscovery, logical_id(variant.id))
        self.assertEqual(row.role, "uncertain")
        self.assertEqual(row.evidence["supplemental_references"][0]["status"], "ambiguous")

    def test_child_particles_do_not_turn_rendered_character_into_an_effect(self):
        body = PREFAB.replace("%s", GUID).replace("ParticleSystem:\n  m_GameObject: {fileID: 1}",
                                                  "ParticleSystem:\n  m_GameObject: {fileID: 10}")
        body += """--- !u!1 &10
GameObject:
  m_Name: Footsteps
--- !u!137 &11
SkinnedMeshRenderer:
  m_GameObject: {fileID: 1}
--- !u!95 &12
Animator:
  m_GameObject: {fileID: 1}
"""
        item = self.asset("Prefabs/PlayableCharacters/Runner.prefab", body)
        discover(self.session, self.package.id, self.storage)
        row = self.session.get(AssetDiscovery, logical_id(item.id))
        self.assertEqual(row.kind, "character")
        self.assertEqual(row.evidence["owned_components"]["ParticleSystem"], 1)
        self.assertNotIn("ParticleSystem", row.evidence["root_components"])

    def test_rendered_physics_prop_can_own_particles(self):
        body = PREFAB.replace("%s", GUID) + """--- !u!212 &11
SpriteRenderer:
  m_GameObject: {fileID: 1}
--- !u!61 &12
BoxCollider2D:
  m_GameObject: {fileID: 1}
"""
        asset = self.asset("Prefabs/Props/MovingPlatform.prefab", body)
        discover(self.session, self.package.id, self.storage)
        self.assertEqual(self.session.get(AssetDiscovery, logical_id(asset.id)).kind, "prop")
