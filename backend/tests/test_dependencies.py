"""Serialized references, tiered resolution, reconciliation, graphs and atomicity."""

import io
import os
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete, event, func, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.config import Settings, settings
from app.database import SessionLocal, engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Collection, Dependency, Package, Project, Tag
from app.services.dependencies.exceptions import DependencyConflictError, DependencyError
from app.services.dependencies.graph import dependency_graph, reference_page
from app.services.dependencies.locking import lock_resolution_writes
from app.services.dependencies.parser import BUILTIN_GUIDS, TEXT_EXTENSIONS, parse_references
from app.services.dependencies.resolver import resolve_package
from app.services.importer.exceptions import ExtractionUnavailableError
from app.services.importer.extraction import find_seven_zip
from app.services.importer.orchestrator import import_archive
from app.services.indexing.exceptions import IndexingError
from app.services.indexing.indexer import index_in_transaction, index_package
from app.services.unity.importer import import_archived_project, import_local_project
from app.storage import LocalStorageProvider, StorageReadError, get_storage_provider
from test_importer import ImportFixture, make_zip
from test_unity_import import project_files, stored_rar_project, zip_project
from test_unity_metadata import sidecar
from test_unitypackage import record, unitypackage

A, B, C, D = (character * 32 for character in "abcd")
BUILTIN = sorted(BUILTIN_GUIDS)[0]


def serialized(*guids, local=False):
    lines = ["%YAML 1.1", "%TAG !u! tag:unity3d.com,2011:", "--- !u!1 &100", "GameObject:", "  m_Name: Test"]
    for index, guid in enumerate(guids):
        lines.append(f"  m_Reference{index}: {{fileID: 2100000, guid: {guid}, type: 2}}")
    if local:
        lines.append("  m_Local: {fileID: 100}")
    return ("\n".join(lines) + "\n").encode()


class ReferenceParserTests(unittest.TestCase):
    def parse(self, content, *, meta=False, limit=100):
        return parse_references(content, meta=meta, check=lambda: None, max_references=limit)

    def test_unity_tagged_yaml_and_multiple_documents(self):
        content = serialized(A) + f"--- !u!114 &200 stripped\nMonoBehaviour:\n  m_Script: {{fileID: 11500000, guid: {B}, type: 3}}\n".encode()
        scan = self.parse(content)
        self.assertEqual(scan.status, "scanned")
        self.assertEqual(scan.guids, {A, B})

    def test_uppercase_and_numeric_guids_preserve_zeroes(self):
        numeric = "00000000000000000000000000000012"
        self.assertEqual(self.parse(serialized(A.upper(), numeric)).guids, {A, numeric})

    def test_local_fileids_and_zero_guids_are_not_external_references(self):
        scan = self.parse(serialized("0" * 32, local=True))
        self.assertEqual(scan.guids, set())
        self.assertEqual(scan.local_references, 2)

    def test_builtin_guids_are_retained_for_explicit_status(self):
        self.assertEqual(self.parse(serialized(*BUILTIN_GUIDS)).guids, BUILTIN_GUIDS)

    def test_meta_identity_is_ignored_but_nested_importer_references_are_extracted(self):
        scan = self.parse(sidecar(A, "ModelImporter", f"  externalObjects:\n  - first: material\n    second: {{fileID: 2100000, guid: {B}, type: 2}}\n"), meta=True)
        self.assertEqual(scan.guids, {B})

    def test_asset_self_guid_is_a_real_reference(self):
        self.assertEqual(self.parse(serialized(A)).guids, {A})

    def test_strings_comments_and_substring_keys_are_not_guid_references(self):
        scan = self.parse(f'Object:\n  note: "guid: {A}"\n  otherguid: {B}\n  # guid: {C}\n'.encode())
        self.assertEqual(scan.status, "scanned")
        self.assertFalse(scan.guids)

    def test_duplicate_guid_occurrences_are_collapsed(self):
        self.assertEqual(self.parse(serialized(A, A, A)).guids, {A})

    def test_invalid_references_are_reported_without_losing_valid_references(self):
        scan = self.parse(serialized(A, "not-a-guid", "z" * 32, "123"))
        self.assertEqual(scan.status, "malformed")
        self.assertEqual(scan.invalid_references, 3)
        self.assertEqual(scan.guids, {A})

    def test_malformed_yaml_and_duplicate_mapping_keys(self):
        for content in (b"Object: [", f"Object:\n  guid: {A}\n  guid: {B}\n".encode(), b"- not-a-mapping", b""):
            with self.subTest(content=content):
                self.assertEqual(self.parse(content).status, "malformed")

    def test_aliases_custom_tags_and_python_tags_are_not_constructed(self):
        for content in (b"Object: &ref {x: 1}\nOther: *ref", b"Object: !!python/object/apply:os.system ['never execute']", b"Object: !Custom {x: 1}"):
            with self.subTest(content=content):
                self.assertEqual(self.parse(content).status, "unsupported")

    def test_binary_and_non_utf8_are_explicitly_unsupported(self):
        for content in (b"Unity\x00binary", b"\xff\xfe\xfd"):
            self.assertEqual(self.parse(content).status, "unsupported")

    def test_reference_depth_scalar_and_node_limits(self):
        for content, limit in ((serialized(A, B), 1), (b"Object: " + b"[" * 70 + b"0" + b"]" * 70, 100),
                               (b"Object: " + b"x" * (256 * 1024 + 1), 100),
                               (b"Object: [" + b"0," * 100_001 + b"0]", 100)):
            self.assertEqual(self.parse(content, limit=limit).status, "unsupported")

    def test_deadline_is_checked_during_parsing(self):
        with self.assertRaises(DependencyConflictError):
            parse_references(serialized(A), meta=False, max_references=10,
                             check=lambda: (_ for _ in ()).throw(DependencyConflictError("deadline")))


class DependencyFixture(ImportFixture):
    def imported(self, entries, *, project=None):
        package = self.run_import(make_zip(entries))
        if project is not None:
            package.project_id = project.id
            self.session.commit()
            resolve_package(self.session, package.id, self.storage)
        return package

    def assets(self, package):
        return {asset.original_path: asset for asset in self.session.scalars(select(Asset).where(Asset.package_id == package.id))}

    def refs(self, asset):
        return self.session.scalars(select(Dependency).where(Dependency.source_asset_id == asset.id)
                                    .order_by(Dependency.referenced_guid, Dependency.dependency_type)).all()

    def target(self, guid=A, *, name="target.png", project=None):
        package = self.imported([(name, b"binary image"), (name + ".meta", sidecar(guid))], project=project)
        return package, self.assets(package)[name]

    def source(self, *guids, project=None):
        package = self.imported([("source.prefab", serialized(*guids)), ("source.prefab.meta", sidecar(D))], project=project)
        return package, self.assets(package)["source.prefab"]

    def project(self):
        project = Project(name="Test source", project_type="archived", local_path="test-only")
        self.session.add(project)
        self.session.commit()
        return project

    def replace(self, key, content):
        self.storage.delete(key)
        self.storage.save(key, io.BytesIO(content))

    def graph(self, asset, **kwargs):
        return dependency_graph(self.session, asset.id, max_depth=kwargs.get("depth", 32),
                                max_nodes=kwargs.get("nodes", 1000), max_edges=kwargs.get("edges", 10000))


class DependencyResolutionTests(DependencyFixture):
    def test_all_assets_and_guids_are_registered_before_same_package_resolution(self):
        package = self.imported([("a.prefab", serialized(A)), ("z.png", b"image"), ("z.png.meta", sidecar(A))])
        assets = self.assets(package)
        dependency = self.refs(assets["a.prefab"])[0]
        self.assertEqual(dependency.target_asset_id, assets["z.png"].id)
        self.assertEqual(dependency.resolution_status, "resolved")

    def test_missing_reference_is_persisted_without_target(self):
        _, source = self.source(A)
        dependency = self.refs(source)[0]
        self.assertEqual((dependency.referenced_guid, dependency.resolution_status, dependency.target_asset_id), (A, "missing", None))

    def test_builtin_references_do_not_resolve_to_library_assets(self):
        self.target(BUILTIN)
        _, source = self.source(BUILTIN)
        self.assertEqual([(row.resolution_status, row.target_asset_id) for row in self.refs(source)], [("builtin", None)])

    def test_own_meta_and_local_references_do_not_create_dependencies(self):
        package = self.imported([("one.prefab", serialized(local=True)), ("one.prefab.meta", sidecar(A))])
        self.assertFalse(self.refs(self.assets(package)["one.prefab"]))

    def test_meta_external_objects_are_persisted_separately(self):
        _, target = self.target(A)
        package = self.imported([("model.fbx", b"binary"), ("model.fbx.meta", sidecar(B, "ModelImporter", f"  material: {{fileID: 2100000, guid: {A}, type: 2}}\n"))])
        asset = self.assets(package)["model.fbx"]
        dependency = self.refs(asset)[0]
        self.assertEqual((dependency.dependency_type, dependency.target_asset_id), ("meta_guid", target.id))
        self.assertEqual(asset.asset_metadata["dependency_scan"]["status"], "partial")

    def test_package_precedence_over_ambiguous_global_matches(self):
        self.target(A)
        self.target(A)
        package = self.imported([("own.png", b"own"), ("own.png.meta", sidecar(A)), ("source.prefab", serialized(A))])
        assets = self.assets(package)
        self.assertEqual(self.refs(assets["source.prefab"])[0].target_asset_id, assets["own.png"].id)

    def test_same_package_ambiguity_never_falls_back(self):
        package = self.imported([("one.png", b"one"), ("one.png.meta", sidecar(A)),
                                 ("two.png", b"two"), ("two.png.meta", sidecar(A)), ("source.prefab", serialized(A))])
        reference = self.refs(self.assets(package)["source.prefab"])[0]
        self.assertEqual((reference.resolution_status, reference.target_asset_id), ("ambiguous", None))

    def test_same_project_precedence_over_global_matches(self):
        project = self.project()
        _, expected = self.target(A, project=project)
        self.target(A)
        _, source = self.source(A, project=project)
        self.assertEqual(self.refs(source)[0].target_asset_id, expected.id)

    def test_same_project_ambiguity_never_selects_arbitrary_candidate(self):
        project = self.project()
        self.target(A, project=project)
        self.target(A, project=project)
        _, source = self.source(A, project=project)
        self.assertEqual(self.refs(source)[0].resolution_status, "ambiguous")
        self.assertIsNone(self.refs(source)[0].target_asset_id)

    def test_unambiguous_global_match(self):
        _, target = self.target(A)
        _, source = self.source(A)
        self.assertEqual(self.refs(source)[0].target_asset_id, target.id)

    def test_ambiguous_global_match(self):
        self.target(A)
        self.target(A)
        _, source = self.source(A)
        self.assertEqual(self.refs(source)[0].resolution_status, "ambiguous")

    def test_new_package_resolves_previously_missing_reference_without_rescanning_source(self):
        _, source = self.source(A)
        dependency_id = self.refs(source)[0].id
        opened = []
        original = self.storage.open
        def record_open(key):
            opened.append(key)
            return original(key)
        with patch.object(self.storage, "open", side_effect=record_open):
            _, target = self.target(A)
        self.session.expire_all()
        dependency = self.refs(source)[0]
        self.assertEqual((dependency.id, dependency.target_asset_id, dependency.resolution_status), (dependency_id, target.id, "resolved"))
        self.assertNotIn(source.storage_key, opened)
        self.assertNotIn(source.meta_storage_key, opened)

    def test_new_duplicate_invalidates_previously_unambiguous_global_resolution(self):
        self.target(A)
        _, source = self.source(A)
        self.assertEqual(self.refs(source)[0].resolution_status, "resolved")
        self.target(A)
        self.session.expire_all()
        self.assertEqual((self.refs(source)[0].resolution_status, self.refs(source)[0].target_asset_id), ("ambiguous", None))


class DependencyGraphTests(DependencyFixture):
    def chain(self, circular=False):
        package = self.imported([
            ("a.prefab", serialized(B)), ("a.prefab.meta", sidecar(A)),
            ("b.mat", serialized(C)), ("b.mat.meta", sidecar(B)),
            ("c.asset", serialized(A) if circular else serialized()), ("c.asset.meta", sidecar(C)),
        ])
        return self.assets(package)

    def test_direct_and_recursive_dependencies_include_identity_category_and_provenance(self):
        assets = self.chain()
        direct = reference_page(self.session, assets["a.prefab"].id, 0, 20)
        self.assertEqual(direct.total, 1)
        self.assertEqual(direct.items[0].target.id, assets["b.mat"].id)
        graph = self.graph(assets["a.prefab"])
        self.assertEqual(len(graph.nodes), 3)
        self.assertEqual(len(graph.edges), 2)
        self.assertEqual({node.depth for node in graph.nodes}, {0, 1, 2})
        self.assertEqual(graph.nodes[0].asset.category.slug, "prefabs")
        self.assertEqual(graph.nodes[0].asset.package.id, assets["a.prefab"].package_id)
        self.assertFalse(graph.truncated)
        self.assertFalse(graph.cycle_detected)

    def test_circular_graph_is_finite_and_marks_all_cycle_edges(self):
        assets = self.chain(circular=True)
        graph = self.graph(assets["a.prefab"])
        self.assertEqual((len(graph.nodes), len(graph.edges)), (3, 3))
        self.assertTrue(graph.cycle_detected)
        self.assertEqual(len(graph.cycles), 1)
        self.assertEqual(set(graph.cycles[0]), {str(asset.id) for asset in assets.values()})
        self.assertTrue(all(edge.cyclic for edge in graph.edges))

    def test_self_reference_is_a_detected_cycle(self):
        package = self.imported([("self.prefab", serialized(A)), ("self.prefab.meta", sidecar(A))])
        source = self.assets(package)["self.prefab"]
        graph = self.graph(source)
        self.assertEqual((len(graph.nodes), len(graph.edges)), (1, 1))
        self.assertEqual(graph.cycles, [[str(source.id)]])
        self.assertTrue(graph.edges[0].cyclic)

    def test_diamond_has_no_duplicate_nodes_or_false_cycles(self):
        package = self.imported([
            ("a.prefab", serialized(B, C)), ("a.prefab.meta", sidecar(A)),
            ("b.mat", serialized(D)), ("b.mat.meta", sidecar(B)),
            ("c.mat", serialized(D)), ("c.mat.meta", sidecar(C)),
            ("d.asset", serialized()), ("d.asset.meta", sidecar(D)),
        ])
        graph = self.graph(self.assets(package)["a.prefab"])
        self.assertEqual((len(graph.nodes), len(graph.edges)), (4, 4))
        self.assertEqual(len({node.id for node in graph.nodes}), 4)
        self.assertFalse(graph.cycle_detected)

    def test_graph_includes_missing_ambiguous_and_builtin_placeholder_nodes(self):
        self.target(A)
        self.target(A)
        _, source = self.source(A, B, BUILTIN)
        graph = self.graph(source)
        placeholders = [node for node in graph.nodes if node.kind == "reference"]
        self.assertEqual({node.resolution_status for node in placeholders}, {"ambiguous", "missing", "builtin"})
        self.assertEqual({edge.target for edge in graph.edges}, {node.id for node in placeholders})
        self.assertEqual({edge.source for edge in graph.edges}, {str(source.id)})

    def test_identical_meta_and_asset_reference_share_placeholder_node(self):
        package = self.imported([("a.prefab", serialized(A)),
                                 ("a.prefab.meta", sidecar(B, properties=f"  ref: {{fileID: 1, guid: {A}, type: 2}}\n"))])
        graph = self.graph(self.assets(package)["a.prefab"])
        self.assertEqual((len(graph.nodes), len(graph.edges)), (2, 2))
        self.assertEqual(len({edge.target for edge in graph.edges}), 1)

    def test_depth_limit_returns_explicit_truncation(self):
        assets = self.chain()
        graph = self.graph(assets["a.prefab"], depth=1)
        self.assertEqual((len(graph.nodes), len(graph.edges)), (2, 1))
        self.assertEqual(graph.limits_reached, ["depth"])
        self.assertTrue(graph.truncated)
        root_only = self.graph(assets["a.prefab"], depth=0)
        self.assertEqual((len(root_only.nodes), len(root_only.edges)), (1, 0))
        self.assertTrue(root_only.truncated)

    def test_node_limit_includes_placeholders_and_has_no_dangling_edges(self):
        _, source = self.source(A, B, C)
        graph = self.graph(source, nodes=2)
        self.assertEqual((len(graph.nodes), len(graph.edges)), (2, 1))
        self.assertEqual(graph.limits_reached, ["nodes"])
        self.assertTrue(all(edge.target in {node.id for node in graph.nodes} for edge in graph.edges))

    def test_edge_limit_bounds_high_fanout(self):
        _, source = self.source(A, B, C)
        graph = self.graph(source, edges=1)
        self.assertEqual(len(graph.edges), 1)
        self.assertEqual(graph.limits_reached, ["edges"])

    def test_node_budget_bounds_target_hydration(self):
        assets = self.chain()
        with patch("app.repositories.dependencies.get_assets", wraps=__import__("app.repositories.dependencies", fromlist=["get_assets"]).get_assets) as hydrate:
            graph = self.graph(assets["a.prefab"], nodes=1)
        self.assertEqual(len(graph.nodes), 1)
        hydrate.assert_not_called()
        self.assertEqual(graph.limits_reached, ["nodes"])

    def test_reverse_lookup_and_pagination(self):
        _, target = self.target(A)
        self.source(A)
        self.source(A)
        page = reference_page(self.session, target.id, 0, 1, reverse=True)
        second = reference_page(self.session, target.id, 1, 1, reverse=True)
        self.assertEqual(page.direction, "dependents")
        self.assertEqual((page.total, len(page.items)), (2, 1))
        self.assertNotEqual(page.items[0].id, second.items[0].id)
        self.assertTrue(all(item.target.id == target.id for item in page.items + second.items))
        self.assertEqual(reference_page(self.session, target.id, 50, 1, reverse=True).total, 2)

    def test_ambiguous_candidates_are_not_reported_as_reverse_dependents(self):
        _, target = self.target(A)
        self.target(A)
        self.source(A)
        self.assertEqual(reference_page(self.session, target.id, 0, 20, reverse=True).total, 0)

    def test_direct_pagination_preserves_total_past_last_page(self):
        _, source = self.source(A, B, C)
        first = reference_page(self.session, source.id, 0, 1)
        second = reference_page(self.session, source.id, 1, 1)
        self.assertEqual(first.total, 3)
        self.assertNotEqual(first.items[0].id, second.items[0].id)
        last = reference_page(self.session, source.id, 100, 1)
        self.assertEqual((last.total, last.items), (3, []))

    def test_legacy_assets_are_explicitly_not_scanned_and_missing_assets_return_none(self):
        _, source = self.source()
        source.asset_metadata = {"note": "legacy"}
        self.session.commit()
        self.assertEqual(reference_page(self.session, source.id, 0, 20).asset.scan, {"status": "not_scanned"})
        self.assertIsNone(reference_page(self.session, uuid4(), 0, 20))
        self.assertIsNone(dependency_graph(self.session, uuid4(), max_depth=5, max_nodes=10, max_edges=20))


class DependencyApiTests(DependencyFixture):
    def setUp(self):
        super().setUp()
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        app.dependency_overrides[get_storage_provider] = lambda: self.storage
        self.client = self.enterContext(TestClient(app))

    def test_all_five_endpoints_and_asset_detail_coverage(self):
        _, target = self.target(A)
        package, source = self.source(A, B)
        direct = self.client.get(f"/api/v1/assets/{source.id}/dependencies")
        self.assertEqual(direct.status_code, 200, direct.text)
        self.assertEqual(direct.json()["total"], 2)
        reverse = self.client.get(f"/api/v1/assets/{target.id}/dependents")
        self.assertEqual(reverse.status_code, 200)
        self.assertEqual(reverse.json()["total"], 1)
        recursive = self.client.get(f"/api/v1/assets/{source.id}/dependencies/recursive")
        graph = self.client.get(f"/api/v1/assets/{source.id}/dependency-graph")
        self.assertEqual(recursive.status_code, 200)
        self.assertEqual(graph.json(), recursive.json())
        result = self.client.post(f"/api/v1/packages/{package.id}/resolve-dependencies")
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["resolution_statuses"], {"resolved": 1, "missing": 1})
        detail = self.client.get(f"/api/v1/assets/{source.id}").json()
        self.assertEqual(detail["metadata"]["dependency_scan"]["status"], "scanned")

    def test_graph_response_has_stable_react_flow_identifiers(self):
        _, source = self.source(A, BUILTIN)
        body = self.client.get(f"/api/v1/assets/{source.id}/dependency-graph").json()
        ids = {node["id"] for node in body["nodes"]}
        self.assertEqual(len(ids), len(body["nodes"]))
        self.assertTrue(all(edge["source"] in ids and edge["target"] in ids for edge in body["edges"]))
        self.assertIn("not fully covered", body["coverage_note"])

    def test_not_found_invalid_ids_and_pagination_limits(self):
        for path in ("dependencies", "dependents", "dependencies/recursive", "dependency-graph"):
            self.assertEqual(self.client.get(f"/api/v1/assets/{uuid4()}/{path}").status_code, 404)
            self.assertEqual(self.client.get(f"/api/v1/assets/not-a-uuid/{path}").status_code, 422)
        self.assertEqual(self.client.post(f"/api/v1/packages/{uuid4()}/resolve-dependencies").status_code, 404)
        _, source = self.source(A)
        for query in ("offset=-1", "limit=0", "limit=101"):
            self.assertEqual(self.client.get(f"/api/v1/assets/{source.id}/dependencies?{query}").status_code, 422)

    def test_graph_query_limits_cannot_exceed_configuration(self):
        _, source = self.source(A)
        for query in ("max_depth=-1", "max_nodes=0", f"max_depth={settings.DEPENDENCY_MAX_DEPTH + 1}",
                      f"max_nodes={settings.DEPENDENCY_MAX_NODES + 1}"):
            self.assertEqual(self.client.get(f"/api/v1/assets/{source.id}/dependency-graph?{query}").status_code, 422)
        response = self.client.get(f"/api/v1/assets/{source.id}/dependency-graph?max_depth=0&max_nodes=1")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["truncated"])

    def test_storage_and_database_failures_are_sanitized(self):
        package, source = self.source(A)
        with patch.object(self.storage, "open", side_effect=StorageReadError("secret filesystem path")):
            response = self.client.post(f"/api/v1/packages/{package.id}/resolve-dependencies")
        self.assertEqual(response.status_code, 503)
        self.assertNotIn("secret", response.text)
        failure = OperationalError("SELECT", {}, Exception("secret database URL"))
        with patch("app.repositories.dependencies.get_asset", side_effect=failure):
            for route in ("dependencies", "dependents", "dependencies/recursive", "dependency-graph"):
                response = self.client.get(f"/api/v1/assets/{source.id}/{route}")
                self.assertEqual(response.status_code, 503)
                self.assertNotIn("secret", response.text)

    def test_resolve_rejects_processing_packages_and_concurrent_writers(self):
        package, _ = self.source(A)
        with patch("app.services.dependencies.resolver.lock_resolution_writes", side_effect=DependencyConflictError("Retry after dependency update.")):
            response = self.client.post(f"/api/v1/packages/{package.id}/resolve-dependencies")
        self.assertEqual(response.status_code, 409)
        package.import_status = "processing"
        self.session.commit()
        self.assertEqual(self.client.post(f"/api/v1/packages/{package.id}/resolve-dependencies").status_code, 409)

    def test_reindex_endpoint_backfills_dependencies_for_existing_assets(self):
        package, source = self.source(A)
        asset_id = source.id
        self.session.execute(delete(Dependency).where(Dependency.source_asset_id == source.id))
        source.asset_metadata = {key: value for key, value in source.asset_metadata.items() if key != "dependency_scan"}
        self.session.commit()
        response = self.client.post(f"/api/v1/packages/{package.id}/index")
        self.assertEqual(response.status_code, 200, response.text)
        result = self.client.get(f"/api/v1/assets/{asset_id}/dependencies").json()
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["asset"]["scan"]["status"], "scanned")

    def test_openapi_documents_coverage_limits_and_all_routes(self):
        schema = self.client.get("/openapi.json").json()
        for path in ("dependencies", "dependents", "dependencies/recursive", "dependency-graph"):
            operation = schema["paths"][f"/api/v1/assets/{{asset_id}}/{path}"]["get"]
            self.assertIn("Binary Unity assets", operation["description"])
        self.assertIn("/api/v1/packages/{package_id}/resolve-dependencies", schema["paths"])
        self.assertEqual(self.client.get("/api/v1/assets/duplicates").status_code, 200)


class DependencyReindexTests(DependencyFixture):
    def test_dependency_reads_are_bounded_and_midstream_failure_closes_reader_and_rolls_back(self):
        content = serialized(A) + b"  m_Description: " + b"x" * 200_000 + b"\n"
        package = self.imported([("source.prefab", content)])
        source = self.assets(package)["source.prefab"]
        dependency_id = self.refs(source)[0].id
        original = self.storage.open
        readers, sizes = [], []
        fail = False
        class Reader:
            def __init__(self, wrapped):
                self.wrapped, self.calls = wrapped, 0
                readers.append(self)
            def __enter__(self): return self
            def __exit__(self, *args): self.wrapped.close()
            def fileno(self): return self.wrapped.fileno()
            def read(self, size=-1):
                if not 0 < size <= 64 * 1024:
                    raise AssertionError("Dependency reads must be bounded")
                self.calls += 1
                sizes.append(size)
                if fail and self.calls == 2:
                    raise OSError("private read failure")
                return self.wrapped.read(size)
        with patch.object(self.storage, "open", side_effect=lambda key: Reader(original(key))):
            resolve_package(self.session, package.id, self.storage)
            fail = True
            with self.assertRaises(DependencyError):
                resolve_package(self.session, package.id, self.storage)
        self.assertGreater(len(sizes), 4)
        self.assertTrue(all(reader.wrapped.closed for reader in readers))
        self.assertIsNotNone(self.session.get(Dependency, dependency_id))

    def test_dependency_namespace_keeps_unrelated_annotations(self):
        package, source = self.source(A)
        source.asset_metadata = {**source.asset_metadata, "notes": "keep", "dependency_scan": {"reviewer": "keep"}}
        self.session.commit()
        resolve_package(self.session, package.id, self.storage)
        self.assertEqual(source.asset_metadata["notes"], "keep")
        self.assertEqual(source.asset_metadata["dependency_scan"]["reviewer"], "keep")
        self.assertEqual(source.asset_metadata["dependency_scan"]["status"], "scanned")

    def test_failed_and_pending_packages_are_not_resolution_candidates(self):
        target_package, _ = self.target(A)
        package, source = self.source(A)
        for status in ("failed", "pending", "processing"):
            target_package.import_status = status
            self.session.commit()
            resolve_package(self.session, package.id, self.storage)
            self.assertEqual((self.refs(source)[0].resolution_status, self.refs(source)[0].target_asset_id), ("missing", None))

    def test_changed_target_guid_reconciles_old_and_new_guid_references(self):
        package, target = self.target(A)
        _, source = self.source(A, B)
        self.replace(target.meta_storage_key, sidecar(B))
        index_package(self.session, package.id, self.storage)
        self.session.expire_all()
        refs = {row.referenced_guid: row for row in self.refs(source)}
        self.assertEqual(refs[A].resolution_status, "missing")
        self.assertEqual((refs[B].resolution_status, refs[B].target_asset_id), ("resolved", target.id))

    def test_reindex_is_idempotent_preserving_asset_and_reference_ids_and_annotations(self):
        package, source = self.source(A, B)
        source.asset_metadata = {**source.asset_metadata, "studio_notes": "keep"}
        source.tags.append(Tag(name="Keep", slug="keep"))
        source.collections.append(Collection(name="Keep"))
        self.session.commit()
        ids = [row.id for row in self.refs(source)]
        original_time = source.updated_at
        index_package(self.session, package.id, self.storage)
        index_package(self.session, package.id, self.storage)
        self.assertEqual([row.id for row in self.refs(source)], ids)
        self.assertEqual(self.session.get(Asset, source.id).updated_at, original_time)
        self.assertEqual(source.asset_metadata["studio_notes"], "keep")
        self.assertEqual((len(source.tags), len(source.collections)), (1, 1))

    def test_removed_and_new_references_refresh_without_replacing_unchanged_ids(self):
        package, source = self.source(A, B)
        original = {row.referenced_guid: row.id for row in self.refs(source)}
        self.replace(source.storage_key, serialized(B, C))
        index_package(self.session, package.id, self.storage)
        refs = {row.referenced_guid: row.id for row in self.refs(source)}
        self.assertEqual(set(refs), {B, C})
        self.assertEqual(refs[B], original[B])

    def test_resolve_endpoint_service_does_not_rehash_or_replace_identity(self):
        package, source = self.source(A)
        before = (source.id, source.unity_guid, source.sha256, source.asset_metadata["unity_metadata"])
        with patch.object(self.storage, "calculate_sha256", side_effect=AssertionError("must not hash")):
            result = resolve_package(self.session, package.id, self.storage)
        self.assertEqual(result["references"], 1)
        self.assertEqual((source.id, source.unity_guid, source.sha256, source.asset_metadata["unity_metadata"]), before)

    def test_unrelated_dependency_types_are_preserved(self):
        package, source = self.source(A)
        manual = Dependency(source_asset_id=source.id, referenced_guid=B, dependency_type="manual", resolution_status="unresolved")
        self.session.add(manual)
        self.session.commit()
        resolve_package(self.session, package.id, self.storage)
        self.assertEqual(self.session.get(Dependency, manual.id).resolution_status, "unresolved")

    def test_duplicate_owned_reference_rows_are_canonicalized(self):
        package, source = self.source(A)
        self.session.add(Dependency(source_asset_id=source.id, referenced_guid=A, dependency_type="serialized_guid", resolution_status="missing"))
        self.session.commit()
        resolve_package(self.session, package.id, self.storage)
        self.assertEqual(len(self.refs(source)), 1)

    def test_binary_unsupported_and_scanned_empty_are_distinct(self):
        package = self.imported([("empty.prefab", serialized()), ("binary.asset", b"Unity\x00binary"), ("code.cs", b"code"),
                                 ("binary.png", b"image"), ("binary.png.meta", sidecar(A))])
        assets = self.assets(package)
        self.assertEqual(assets["empty.prefab"].asset_metadata["dependency_scan"]["status"], "scanned")
        self.assertEqual(assets["binary.asset"].asset_metadata["dependency_scan"]["asset"]["reason"], "binary_content")
        self.assertEqual(assets["code.cs"].asset_metadata["dependency_scan"]["status"], "unsupported")
        self.assertEqual(assets["binary.png"].asset_metadata["dependency_scan"]["status"], "partial")

    def test_malformed_guid_is_visible_and_valid_reference_is_retained(self):
        package, source = self.source(A, "invalid")
        self.assertEqual([row.referenced_guid for row in self.refs(source)], [A])
        scan = source.asset_metadata["dependency_scan"]
        self.assertEqual(scan["asset"]["invalid_references"], 1)
        self.assertEqual(scan["status"], "partial")

    def test_parse_size_and_reference_limits_are_reported_not_claimed_complete(self):
        with patch.object(settings, "DEPENDENCY_MAX_ASSET_BYTES", 20):
            _, source = self.source(A)
        self.assertEqual(source.asset_metadata["dependency_scan"]["asset"]["reason"], "serialized_size_limit")
        with patch.object(settings, "DEPENDENCY_MAX_REFERENCES_PER_ASSET", 1):
            _, source = self.source(A, B)
        self.assertFalse(self.refs(source))
        self.assertEqual(source.asset_metadata["dependency_scan"]["asset"]["reason"], "reference_count_limit")

    def test_storage_failure_rolls_back_even_flushed_dependency_and_asset_changes(self):
        package, source = self.source(A)
        dependency_id = self.refs(source)[0].id
        before = dict(source.asset_metadata)
        self.replace(source.storage_key, serialized(B))
        original_open = self.storage.open
        def fail_meta(key):
            if key == source.meta_storage_key:
                self.session.flush()
                raise StorageReadError("private credentials or paths")
            return original_open(key)
        with patch.object(self.storage, "open", side_effect=fail_meta):
            with self.assertRaises(DependencyError) as caught:
                resolve_package(self.session, package.id, self.storage)
        self.assertNotIn("private", str(caught.exception))
        self.assertEqual(self.session.get(Asset, source.id).asset_metadata, before)
        self.assertEqual([(row.id, row.referenced_guid) for row in self.refs(source)], [(dependency_id, A)])

    def test_reindex_dependency_failure_restores_hashes_guids_counts_and_dependencies(self):
        package, source = self.source(A)
        before = (source.sha256, source.unity_guid, source.asset_metadata, package.total_assets, self.refs(source)[0].id)
        self.replace(source.storage_key, serialized(B))
        with patch("app.services.dependencies.resolver.scan_asset", side_effect=StorageReadError("injected")):
            with self.assertRaises(IndexingError):
                index_package(self.session, package.id, self.storage)
        source = self.session.get(Asset, source.id)
        self.assertEqual((source.sha256, source.unity_guid, source.asset_metadata, package.total_assets, self.refs(source)[0].id), before)

    def test_automatic_failure_cleans_files_assets_and_does_not_change_other_references(self):
        _, source = self.source(A)
        with patch("app.services.dependencies.resolver.scan_asset", side_effect=StorageReadError("injected")):
            with self.assertRaises(IndexingError) as caught:
                self.target(A)
        failed = self.session.get(Package, caught.exception.package_id)
        self.assertEqual((failed.import_status, failed.total_assets), ("failed", 0))
        self.assertFalse(self.session.scalars(select(Asset).where(Asset.package_id == failed.id)).all())
        self.assertFalse(list(self.storage.list_files(f"packages/{failed.id}")))
        self.assertEqual(self.refs(source)[0].resolution_status, "missing")

    def test_missing_registered_files_and_changed_sizes_fail_without_clearing_history(self):
        package, source = self.source(A)
        dependency_id = self.refs(source)[0].id
        self.storage.delete(source.meta_storage_key)
        with self.assertRaises(DependencyError):
            resolve_package(self.session, package.id, self.storage)
        self.assertIsNotNone(self.session.get(Dependency, dependency_id))
        self.storage.save(source.meta_storage_key, io.BytesIO(sidecar(D)))
        self.replace(source.storage_key, b"changed")
        with self.assertRaises(DependencyConflictError):
            resolve_package(self.session, package.id, self.storage)
        self.assertIsNotNone(self.session.get(Dependency, dependency_id))

    def test_empty_package_can_be_resolved(self):
        package = self.imported([])
        result = resolve_package(self.session, package.id, self.storage)
        self.assertEqual((result["assets"], result["references"]), (0, 0))

    def test_candidate_queries_use_guid_filter_and_counts_without_pairwise_comparison(self):
        self.target(A)
        package, source = self.source(A)
        statements = []
        def record_query(connection, cursor, statement, parameters, context, many):
            statements.append(statement)
        event.listen(self.engine, "before_cursor_execute", record_query)
        try:
            resolve_package(self.session, package.id, self.storage)
        finally:
            event.remove(self.engine, "before_cursor_execute", record_query)
        candidates = [statement for statement in statements if "guid_candidate" in statement]
        self.assertEqual(len(candidates), 1)
        self.assertIn("dependencies.referenced_guid IN", candidates[0])
        self.assertEqual(self.refs(source)[0].resolution_status, "resolved")


class DependencyFormatTests(DependencyFixture):
    def files(self):
        return {"Assets/source.prefab": serialized(A), "Assets/target.mat": serialized(),
                "Assets/target.mat.meta": sidecar(A)}

    def assert_resolved(self, package):
        assets = self.assets(package)
        source = next(asset for path, asset in assets.items() if path.endswith("source.prefab"))
        target = next(asset for path, asset in assets.items() if path.endswith("target.mat"))
        self.assertEqual([(row.resolution_status, row.target_asset_id) for row in self.refs(source)], [("resolved", target.id)])

    def require_rar(self):
        try:
            find_seven_zip(self.config.SEVEN_ZIP_PATH)
        except ExtractionUnavailableError:
            self.skipTest("Compatible 7-Zip is unavailable")

    def test_zip_import_extracts_dependencies_automatically(self):
        self.assert_resolved(self.imported(self.files().items()))

    def test_real_rar_import_extracts_dependencies_automatically(self):
        self.require_rar()
        self.assert_resolved(self.run_import(stored_rar_project(self.files()), "Assets.rar"))

    def test_native_unitypackage_import_extracts_dependencies_automatically(self):
        content = unitypackage(record(D, "Assets/source.prefab", serialized(A)) + record(A, "Assets/target.mat", serialized()))
        self.assert_resolved(self.run_import(content, "Assets.unitypackage"))

    def test_local_unity_project_extracts_dependencies_automatically(self):
        root = self.temporary / "UnitySource"
        for name, content in {**project_files(), **self.files()}.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        config = Settings(UNITY_IMPORT_ALLOWED_ROOTS=[self.temporary])
        project = import_local_project(str(root), self.session, self.storage, config)
        self.assert_resolved(project.packages[0])

    def test_archived_unity_zip_extracts_dependencies_automatically(self):
        content = zip_project({**project_files(), **self.files()}, "Wrapped/")
        project = import_archived_project(io.BytesIO(content), "Project.zip", self.session, self.storage, self.config)
        self.assert_resolved(project.packages[0])

    def test_archived_unity_rar_extracts_dependencies_automatically(self):
        self.require_rar()
        content = stored_rar_project({**project_files(), **self.files()})
        project = import_archived_project(io.BytesIO(content), "Project.rar", self.session, self.storage, self.config)
        self.assert_resolved(project.packages[0])

    def test_extended_serialized_formats_are_scanned_case_insensitively(self):
        package = self.imported([(f"resource{extension.upper()}", serialized(A)) for extension in sorted(TEXT_EXTENSIONS)])
        self.assertTrue(all(self.refs(asset)[0].referenced_guid == A for asset in self.assets(package).values()))
        self.assertTrue(all(asset.asset_metadata["dependency_scan"]["status"] == "scanned" for asset in self.assets(package).values()))


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class DependencyPostgreSQLTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(postgres_engine.dispose)
        temporary = Path(self.enterContext(tempfile.TemporaryDirectory(prefix="arca-dependency-postgres-")))
        self.storage = LocalStorageProvider(temporary / "storage")
        connection = self.enterContext(postgres_engine.connect())
        transaction = connection.begin()
        self.addCleanup(transaction.rollback)
        self.session = self.enterContext(Session(bind=connection, join_transaction_mode="create_savepoint"))
        self.config = Settings()

    def imported(self, entries):
        return import_archive(io.BytesIO(make_zip(entries)), "Dependency-test.zip", self.session, self.storage, self.config)

    def test_postgres_resolution_batches_flush_while_streaming_rows(self):
        guids = [uuid4().hex for _ in range(220)]
        entries = [("source.prefab", serialized(*guids))]
        for index, guid in enumerate(guids):
            entries.extend([(f"target{index}.png", b"image"), (f"target{index}.png.meta", sidecar(guid))])
        package = self.imported(entries)
        source_id = self.session.scalar(select(Asset.id).where(Asset.package_id == package.id, Asset.name == "source.prefab"))
        refs = self.session.scalars(select(Dependency).where(Dependency.source_asset_id == source_id)).all()
        self.assertEqual(len(refs), 220)
        self.assertTrue(all(row.resolution_status == "resolved" and row.target_asset_id is not None for row in refs))
        self.assertEqual(len({row.referenced_guid for row in refs}), 220)

    def test_postgres_correlated_queries_reconcile_and_preserve_reference_ids(self):
        guid = uuid4().hex
        source_package = self.imported([("source.prefab", serialized(guid))])
        source = self.session.scalar(select(Asset).where(Asset.package_id == source_package.id))
        reference = self.session.scalar(select(Dependency).where(Dependency.source_asset_id == source.id))
        dependency_id = reference.id
        self.assertEqual(reference.resolution_status, "missing")
        target_package = self.imported([("target.mat", serialized()), ("target.mat.meta", sidecar(guid))])
        target = self.session.scalar(select(Asset).where(Asset.package_id == target_package.id))
        self.session.expire_all()
        self.assertEqual(self.session.get(Dependency, dependency_id).target_asset_id, target.id)
        self.assertEqual(self.session.get(Dependency, dependency_id).resolution_status, "resolved")
        index_package(self.session, source_package.id, self.storage)
        self.assertEqual(self.session.scalar(select(Dependency.id).where(Dependency.source_asset_id == source.id)), dependency_id)
        self.assertEqual(reference_page(self.session, target.id, 0, 20, reverse=True).total, 1)
        graph = dependency_graph(self.session, source.id, max_depth=10, max_nodes=10, max_edges=10)
        self.assertEqual((len(graph.nodes), len(graph.edges)), (2, 1))

    def test_postgres_scopes_prefer_project_and_refuse_global_ambiguity(self):
        guid = uuid4().hex
        project = Project(name="Dependency test", project_type="archived", local_path="test-only")
        self.session.add(project)
        self.session.flush()
        project_id = project.id
        first = self.imported([("target.mat", serialized()), ("target.mat.meta", sidecar(guid))])
        first.project_id = project_id
        self.session.commit()
        self.imported([("another.mat", serialized()), ("another.mat.meta", sidecar(guid))])
        package = self.imported([("source.prefab", serialized(guid))])
        source = self.session.scalar(select(Asset).where(Asset.package_id == package.id))
        reference = self.session.scalar(select(Dependency).where(Dependency.source_asset_id == source.id))
        self.assertEqual(reference.resolution_status, "ambiguous")
        package.project_id = project_id
        self.session.commit()
        resolve_package(self.session, package.id, self.storage)
        target_id = self.session.scalar(select(Asset.id).where(Asset.package_id == first.id))
        self.assertEqual(reference.target_asset_id, target_id)

    def test_postgres_failure_after_reconciliation_rolls_back_remote_updates(self):
        guid = uuid4().hex
        package = self.imported([("source.prefab", serialized(guid))])
        source = self.session.scalar(select(Asset).where(Asset.package_id == package.id))
        reference = self.session.scalar(select(Dependency).where(Dependency.source_asset_id == source.id))
        dependency_id = reference.id
        from app.services.indexing.scanner import verify_inventory
        calls = 0
        def fail_after_reconciliation(*args):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.session.flush()
                raise StorageReadError("injected post-reconciliation failure")
            return verify_inventory(*args)
        with patch("app.services.indexing.indexer.verify_inventory", side_effect=fail_after_reconciliation):
            with self.assertRaises(IndexingError):
                self.imported([("target.mat", serialized()), ("target.mat.meta", sidecar(guid))])
        reference = self.session.get(Dependency, dependency_id)
        self.assertEqual((reference.resolution_status, reference.target_asset_id), ("missing", None))

    def test_postgres_cross_package_writers_conflict_then_retry_reconciles_ambiguity(self):
        # Cross-connection visibility requires committed test-only rows. Remove
        # these rows in finally; the other tests use rollback-only savepoints.
        guid = uuid4().hex
        package_ids = [uuid4(), uuid4()]
        source_package_id = None
        try:
            with SessionLocal() as setup:
                for package_id in package_ids:
                    setup.add(Package(id=package_id, name="ARCA dependency concurrency test", source_type="zip",
                                      storage_key="archives/test-only", import_status="completed", total_assets=0))
                setup.commit()
                source_package = import_archive(io.BytesIO(make_zip([("source.prefab", serialized(guid))])),
                                                "Source.zip", setup, self.storage, self.config)
                source_package_id = source_package.id
            for package_id in package_ids:
                self.storage.save(f"packages/{package_id}/target.mat", io.BytesIO(serialized()))
                self.storage.save(f"packages/{package_id}/target.mat.meta", io.BytesIO(sidecar(guid)))
            with SessionLocal() as holder:
                index_in_transaction(holder, package_ids[0], self.storage)
                with ThreadPoolExecutor(max_workers=1) as executor:
                    def compete():
                        with SessionLocal() as contender:
                            with self.assertRaises(DependencyConflictError):
                                index_package(contender, package_ids[1], self.storage)
                            with self.assertRaises(DependencyConflictError):
                                resolve_package(contender, package_ids[1], self.storage)
                    executor.submit(compete).result(timeout=10)
                holder.commit()
            with SessionLocal() as retry:
                index_package(retry, package_ids[1], self.storage)
                source_id = retry.scalar(select(Asset.id).where(Asset.package_id == source_package_id))
                reference = retry.scalar(select(Dependency).where(Dependency.source_asset_id == source_id))
                self.assertEqual((reference.resolution_status, reference.target_asset_id), ("ambiguous", None))
        finally:
            ids = package_ids + ([source_package_id] if source_package_id else [])
            with SessionLocal() as cleanup:
                cleanup.execute(delete(Dependency).where(Dependency.source_asset_id.in_(select(Asset.id).where(Asset.package_id.in_(ids)))))
                cleanup.execute(delete(Asset).where(Asset.package_id.in_(ids)))
                cleanup.execute(delete(Package).where(Package.id.in_(ids)))
                cleanup.commit()
