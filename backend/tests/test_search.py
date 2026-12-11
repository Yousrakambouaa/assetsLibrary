"""Global SQL search, bounded facets, query validation and PostgreSQL checks."""

import hashlib
import io
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.database import engine as postgres_engine, get_db
from app.main import create_app
from app.models import Asset, Category, Dependency, Package, Project
from app.schemas.search import AssetFacetQuery, AssetSearchQuery
from app.services.indexing.categories import seed_categories
from app.services.search import asset_facets, search_assets
from test_importer import ImportFixture, make_zip

UTC = timezone.utc
BASE = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
GUID_A, GUID_B = "a" * 32, "b" * 32


def digest(content):
    return hashlib.sha256(content).hexdigest()


class SearchData:
    """Shared seeded facts; no production schema changes or storage scans."""
    def seed(self):
        self.categories = seed_categories(self.session)
        self.project_a = Project(id=uuid4(), name="Forest Game", project_type="archived_game")
        self.project_b = Project(id=uuid4(), name="Space Game", project_type="archived_game")
        self.session.add_all([self.project_a, self.project_b])
        self.pack_a = Package(id=uuid4(), name="Forest Pack", project_id=self.project_a.id,
                              source_type="unity_project", storage_key="archives/test-a", import_status="completed", total_assets=0,
                              created_at=BASE, updated_at=BASE)
        self.pack_b = Package(id=uuid4(), name="Space Pack", project_id=self.project_b.id,
                              source_type="zip", storage_key="archives/test-b", import_status="completed", total_assets=0,
                              created_at=BASE + timedelta(days=2), updated_at=BASE + timedelta(days=2))
        self.pack_c = Package(id=uuid4(), name="Standalone Pack", source_type="unitypackage",
                              storage_key="archives/test-c", import_status="completed", total_assets=0,
                              created_at=BASE + timedelta(days=4), updated_at=BASE + timedelta(days=4))
        self.session.add_all([self.pack_a, self.pack_b, self.pack_c])
        self.session.flush()
        self.rows = {}
        self.add("player", "Player.cs", "Assets/Scripts/Player.cs", "scripts", self.pack_a, 100, "valid", GUID_A, digest(b"shared"), day=0)
        self.add("player_controller", "PlayerController.cs", "Assets/Scripts/PlayerController.cs", "scripts", self.pack_a, 200, "missing", None, digest(b"controller"), day=1)
        self.add("enemy", "Enemy.cs", "Assets/Scripts/Enemy.cs", "scripts", self.pack_b, 300, "malformed", GUID_B, digest(b"shared"), day=2)
        self.add("image", "Icon.PNG", "Assets/UI/Icon.PNG", "textures-images", self.pack_b, 400, "unsupported", None, digest(b"icon"), day=3)
        self.add("path_match", "Notes.txt", "Assets/Player/Notes.txt", "documentation", self.pack_c, 500, None, None, None, day=4)
        self.add("empty", "README", "README", "other", self.pack_c, 0, "valid", None, digest(b""), day=5)
        for status in ("resolved", "missing", "ambiguous", "builtin", "unresolved"):
            self.session.add(Dependency(id=uuid4(), source_asset_id=self.rows["player"].id,
                                       target_asset_id=self.rows["enemy"].id if status == "resolved" else None,
                                       referenced_guid=uuid4().hex, dependency_type="serialized_guid", resolution_status=status))
        # Multiple outgoing rows with one status must not multiply asset rows.
        self.session.add(Dependency(source_asset_id=self.rows["player"].id, referenced_guid=uuid4().hex,
                                    dependency_type="meta_guid", resolution_status="missing"))
        self.session.add(Dependency(source_asset_id=self.rows["enemy"].id, referenced_guid=uuid4().hex,
                                    dependency_type="serialized_guid", resolution_status="missing"))
        self.session.commit()

    def add(self, key, name, path, category, package, size=10, status=None, guid=None, sha=None, day=0):
        metadata = {"unity_metadata": {"status": status}} if status else {"studio_annotation": "keep"}
        asset = Asset(id=uuid4(), name=name, original_path=path, extension=Path(name).suffix.lower(),
                      package_id=package.id, category_id=self.categories[category].id,
                      storage_key=f"packages/{package.id}/{path}", file_size=size, unity_guid=guid, sha256=sha,
                      asset_metadata=metadata, created_at=BASE + timedelta(days=day),
                      updated_at=BASE + timedelta(days=10 - day))
        self.session.add(asset)
        self.rows[key] = asset
        return asset

    def search(self, **kwargs):
        return search_assets(self.session, AssetSearchQuery(**kwargs))

    def facets(self, **kwargs):
        return asset_facets(self.session, AssetFacetQuery(**kwargs))

    def ids(self, result):
        return {item.id for item in result.items}


class GlobalSearchTests(SearchData, ImportFixture):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_empty_keyword_and_default_listing(self):
        result = self.search()
        self.assertEqual(result.total, 6)
        self.assertEqual([item.name for item in result.items], sorted([row.name for row in self.rows.values()], key=str.lower))
        self.assertEqual((result.sort, result.order), ("name", "asc"))
        self.assertEqual(self.ids(self.search(q="   ")), self.ids(result))

    def test_keyword_is_case_insensitive_and_matches_names_and_paths(self):
        result = self.search(q="  pLaYeR  ")
        self.assertEqual(self.ids(result), {self.rows[key].id for key in ("player", "player_controller", "path_match")})
        self.assertEqual([item.relevance for item in result.items], [50, 50, 10])
        self.assertEqual((result.sort, result.order), ("relevance", "desc"))

    def test_exact_name_prefix_substring_and_path_ranking(self):
        self.add("exact", "hero", "hero", "other", self.pack_c)
        self.add("prefix", "HeroPrefab.prefab", "Assets/HeroPrefab.prefab", "prefabs", self.pack_c)
        self.add("substring", "SuperHero.mat", "Materials/SuperHero.mat", "materials", self.pack_c)
        self.add("path_prefix", "Config.asset", "hero/Config.asset", "unity-data", self.pack_c)
        self.add("path_contains", "Settings.asset", "Assets/hero/Settings.asset", "unity-data", self.pack_c)
        self.session.commit()
        result = self.search(q="hero")
        self.assertEqual([item.relevance for item in result.items], [60, 50, 40, 20, 10])
        self.assertEqual([item.name for item in self.search(q="hero", order="asc").items], [item.name for item in reversed(result.items)])

    def test_literal_percent_underscore_slashes_quotes_and_sql_like_strings(self):
        cases = ["100%", "a_b", "Assets/Scripts", "O'Reilly", "x' OR 1=1 --", "a/b%c_d"]
        for index, phrase in enumerate(cases):
            self.add(f"special{index}", f"file{index}.txt", f"Special/{phrase}/file{index}.txt", "documentation", self.pack_c)
        self.session.commit()
        for index, phrase in enumerate(cases):
            with self.subTest(phrase=phrase):
                result = self.search(q=phrase)
                expected = {self.rows[f"special{index}"].id}
                if phrase == "Assets/Scripts":
                    expected |= {self.rows[key].id for key in ("player", "player_controller", "enemy")}
                self.assertEqual(self.ids(result), expected)
        self.assertEqual(self.search(q="never matching").total, 0)

    def test_unicode_keyword_works_with_database_case_rules(self):
        self.add("unicode", "Café.txt", "Documentation/Café.txt", "documentation", self.pack_c)
        self.session.commit()
        self.assertEqual(self.ids(self.search(q="Café")), {self.rows["unicode"].id})

    def test_category_id_slug_and_combined_conflicting_categories(self):
        expected = {self.rows[key].id for key in ("player", "player_controller", "enemy")}
        self.assertEqual(self.ids(self.search(category_id=self.categories["scripts"].id)), expected)
        self.assertEqual(self.ids(self.search(category_slug="SCRIPTS")), expected)
        self.assertEqual(self.search(category_id=self.categories["scripts"].id, category_slug="materials").total, 0)
        self.assertEqual(self.search(category_slug="does-not-exist").total, 0)
        self.assertEqual(self.search(category_id=uuid4()).total, 0)

    def test_extension_normalization_and_extensionless_filter(self):
        self.assertEqual(self.search(extension="PNG").items[0].id, self.rows["image"].id)
        self.assertEqual(self.search(extension=".png").total, 1)
        self.assertEqual(self.search(extension="").items[0].id, self.rows["empty"].id)
        self.assertEqual(self.search(extension="newformat").total, 0)

    def test_package_and_project_filters_include_only_associated_assets(self):
        self.assertEqual(self.search(package_id=self.pack_a.id).total, 2)
        self.assertEqual(self.search(project_id=self.project_a.id).total, 2)
        self.assertEqual(self.search(project_id=self.project_a.id, package_id=self.pack_b.id).total, 0)
        self.assertEqual(self.search(project_id=uuid4()).total, 0)
        self.assertEqual(self.search(package_id=uuid4()).total, 0)

    def test_size_ranges_are_inclusive_and_support_zero(self):
        self.assertEqual(self.ids(self.search(min_file_size=100, max_file_size=300)), {self.rows[key].id for key in ("player", "player_controller", "enemy")})
        self.assertEqual(self.ids(self.search(min_file_size=0, max_file_size=0)), {self.rows["empty"].id})
        self.assertEqual(self.search(min_file_size=1000).total, 0)

    def test_guid_and_sha_filters_normalize_uppercase(self):
        self.assertEqual(self.ids(self.search(unity_guid=GUID_A.upper())), {self.rows["player"].id})
        self.assertEqual(self.ids(self.search(sha256=digest(b"shared").upper())), {self.rows["player"].id, self.rows["enemy"].id})
        self.assertEqual(self.search(unity_guid="0" * 32).total, 0)

    def test_metadata_extraction_status_and_absent_legacy_metadata(self):
        expected = {"valid": 2, "missing": 1, "malformed": 1, "unsupported": 1, "not_extracted": 1}
        for status, count in expected.items():
            self.assertEqual(self.search(metadata_status=status).total, count)
        self.rows["path_match"].asset_metadata = {"unity_metadata": {"status": "future-version"}}
        self.session.commit()
        self.assertEqual(self.search(metadata_status="not_extracted").total, 1)

    def test_duplicate_filter_is_global_and_nulls_have_no_known_duplicates(self):
        expected = {self.rows["player"].id, self.rows["enemy"].id}
        self.assertEqual(self.ids(self.search(has_duplicates=True)), expected)
        self.assertEqual(self.search(has_duplicates=False).total, 4)
        within_package = self.search(has_duplicates=True, package_id=self.pack_a.id)
        self.assertEqual(self.ids(within_package), {self.rows["player"].id})
        self.assertTrue(within_package.items[0].has_duplicates)
        self.assertIn(self.rows["path_match"].id, self.ids(self.search(has_duplicates=False)))

    def test_all_outgoing_dependency_status_filters_without_duplicate_rows(self):
        for status in ("resolved", "ambiguous", "builtin", "unresolved"):
            self.assertEqual(self.ids(self.search(dependency_status=status)), {self.rows["player"].id})
        self.assertEqual(self.search(dependency_status="missing").total, 2)
        self.assertEqual(len(self.search(dependency_status="missing").items), 2)
        self.assertEqual(self.search(dependency_status="none").total, 4)

    def test_all_filters_combine_with_and(self):
        query = dict(q="PLAYER", category_id=self.categories["scripts"].id, category_slug="scripts", extension="CS",
                     package_id=self.pack_a.id, project_id=self.project_a.id, min_file_size=100, max_file_size=100,
                     unity_guid=GUID_A, sha256=digest(b"shared"), metadata_status="valid", has_duplicates=True,
                     dependency_status="resolved", created_from=BASE, created_to=BASE,
                     imported_from=BASE, imported_to=BASE)
        self.assertEqual(self.ids(self.search(**query)), {self.rows["player"].id})

    def test_asset_creation_and_package_import_dates_are_separate(self):
        self.assertEqual(self.ids(self.search(created_from=BASE + timedelta(days=3))), {self.rows[key].id for key in ("image", "path_match", "empty")})
        self.assertEqual(self.ids(self.search(imported_from=BASE + timedelta(days=3))), {self.rows[key].id for key in ("path_match", "empty")})
        self.assertEqual(self.search(created_to=BASE, imported_to=BASE).total, 1)
        self.assertEqual(self.search(created_to=BASE - timedelta(seconds=1)).total, 0)

    def test_timezone_offsets_normalize_to_same_instant(self):
        value = BASE.astimezone(timezone(timedelta(hours=5))).isoformat()
        self.assertEqual(self.ids(self.search(created_from=value, created_to=value)), {self.rows["player"].id})

    def test_every_sort_field_and_direction(self):
        for field in ("name", "file_size", "created_at", "updated_at"):
            for order in ("asc", "desc"):
                result = self.search(sort=field, order=order)
                key = (lambda item: item.name.lower()) if field == "name" else (lambda item: getattr(item, field))
                values = [key(item) for item in result.items]
                self.assertEqual(values, sorted(values, reverse=order == "desc"), (field, order))
        self.assertTrue(all(item.relevance == 0 for item in self.search(sort="relevance").items))

    def test_stable_pagination_ties_use_original_path_and_uuid(self):
        for index, package in enumerate((self.pack_a, self.pack_b, self.pack_c)):
            self.add(f"tie{index}", "Same.cs", "Same.cs", "scripts", package, 777, day=0)
        self.session.commit()
        for field in ("name", "relevance", "file_size", "created_at", "updated_at"):
            query = dict(q="Same", sort=field, limit=1)
            ids = [self.search(offset=offset, **query).items[0].id for offset in range(3)]
            self.assertEqual(ids, sorted(self.rows[f"tie{index}"].id for index in range(3)))
            self.assertEqual(len(set(ids)), 3)

    def test_pagination_metadata_and_totals_beyond_final_page(self):
        first = self.search(limit=2)
        self.assertEqual((first.total, first.has_more, first.next_offset, first.previous_offset), (6, True, 2, None))
        last = self.search(offset=4, limit=2)
        self.assertEqual((last.has_more, last.next_offset, last.previous_offset), (False, None, 2))
        past = self.search(offset=100, limit=2)
        self.assertEqual((past.total, past.items, past.has_more), (6, [], False))

    def test_result_fields_include_provenance_and_exclude_large_metadata(self):
        result = self.search(unity_guid=GUID_A).items[0]
        self.assertEqual(result.category.slug, "scripts")
        self.assertEqual(result.package.project.id, self.project_a.id)
        self.assertEqual(result.package.project.name, "Forest Game")
        self.assertEqual(result.package_id, self.pack_a.id)
        self.assertEqual(result.original_path, "Assets/Scripts/Player.cs")
        self.assertEqual(result.file_size, 100)
        self.assertNotIn("metadata", result.model_dump())
        standalone = self.search(package_id=self.pack_c.id).items[0]
        self.assertIsNone(standalone.project_id)
        self.assertIsNone(standalone.package.project)

    def test_listing_uses_one_statement_and_does_not_hydrate_orm_assets(self):
        statements = []
        def capture(connection, cursor, statement, parameters, context, many):
            statements.append(statement)
        event.listen(self.engine, "before_cursor_execute", capture)
        try:
            self.search(q="Player", dependency_status="missing", has_duplicates=True)
        finally:
            event.remove(self.engine, "before_cursor_execute", capture)
        self.assertEqual(len(statements), 1)
        self.assertIn("EXISTS", statements[0])
        self.assertNotIn("assets.storage_key", statements[0])
        self.assertNotIn("assets.meta_storage_key", statements[0])


class SearchFacetTests(SearchData, ImportFixture):
    def setUp(self):
        super().setUp()
        self.seed()

    def test_all_facet_counts_and_unassigned_projects(self):
        result = self.facets()
        self.assertEqual(result.total_assets, 6)
        self.assertEqual({item.slug: item.count for item in result.categories.items}, {"scripts": 3, "textures-images": 1, "documentation": 1, "other": 1})
        self.assertEqual({item.extension: item.count for item in result.extensions.items}, {".cs": 3, ".png": 1, ".txt": 1, "": 1})
        self.assertEqual({item.id: item.count for item in result.packages.items}, {self.pack_a.id: 2, self.pack_b.id: 2, self.pack_c.id: 2})
        self.assertEqual({item.id: item.count for item in result.projects.items}, {self.project_a.id: 2, self.project_b.id: 2})
        self.assertEqual(result.unassigned_project_assets, 2)
        self.assertEqual(result.filtering_behavior, "all_active_filters")

    def test_keyword_and_all_active_filters_apply_to_every_dimension(self):
        result = self.facets(q="player", category_slug="scripts", extension="cs", project_id=self.project_a.id,
                             metadata_status="valid", has_duplicates=True, dependency_status="missing")
        self.assertEqual(result.total_assets, 1)
        self.assertEqual([(item.slug, item.count) for item in result.categories.items], [("scripts", 1)])
        self.assertEqual([(item.extension, item.count) for item in result.extensions.items], [(".cs", 1)])
        self.assertEqual(result.packages.items[0].id, self.pack_a.id)
        self.assertEqual(result.projects.items[0].id, self.project_a.id)
        self.assertEqual(result.unassigned_project_assets, 0)

    def test_own_dimension_filter_is_not_removed_for_facets(self):
        result = self.facets(category_slug="textures-images", extension="png")
        self.assertEqual(result.categories.total, 1)
        self.assertEqual(result.extensions.total, 1)
        self.assertEqual(result.packages.total, 1)
        self.assertEqual(result.projects.total, 1)
        self.assertEqual(result.total_assets, 1)

    def test_dependency_rows_never_inflate_facet_counts(self):
        result = self.facets(dependency_status="missing")
        self.assertEqual(result.total_assets, 2)
        self.assertEqual(result.categories.items[0].count, 2)
        self.assertEqual(result.extensions.items[0].count, 2)

    def test_global_duplicate_presence_survives_package_facet_filter(self):
        result = self.facets(package_id=self.pack_a.id, has_duplicates=True)
        self.assertEqual(result.total_assets, 1)
        self.assertEqual(result.packages.items[0].count, 1)

    def test_facet_values_are_paginated_independently_in_sql(self):
        first = self.facets(facet_limit=1)
        second = self.facets(facet_limit=1, facet_offset=1)
        self.assertEqual((first.categories.total, len(first.categories.items), first.categories.has_more), (4, 1, True))
        self.assertEqual(first.categories.items[0].slug, "scripts")
        self.assertNotEqual(first.categories.items[0].id, second.categories.items[0].id)
        self.assertEqual(first.packages.items[0].name, "Forest Pack")
        self.assertEqual(second.packages.items[0].name, "Space Pack")
        self.assertEqual(first.total_assets, second.total_assets)
        past = self.facets(facet_limit=1, facet_offset=100)
        self.assertEqual((past.total_assets, past.categories.total, past.categories.items), (6, 4, []))

    def test_no_matches_returns_empty_facets_and_zero_counts(self):
        result = self.facets(q="nothing-matches")
        self.assertEqual(result.total_assets, 0)
        for page in (result.categories, result.extensions, result.packages, result.projects):
            self.assertEqual((page.total, page.items, page.has_more), (0, [], False))

    def test_only_unassigned_assets_do_not_create_null_project_choice(self):
        result = self.facets(package_id=self.pack_c.id)
        self.assertEqual(result.projects.items, [])
        self.assertEqual(result.unassigned_project_assets, 2)
        self.assertEqual(result.total_assets, 2)

    def test_facets_use_one_statement_and_no_asset_objects(self):
        statements = []
        def capture(connection, cursor, statement, parameters, context, many):
            statements.append(statement)
        event.listen(self.engine, "before_cursor_execute", capture)
        try:
            self.facets(q="player", facet_limit=1)
        finally:
            event.remove(self.engine, "before_cursor_execute", capture)
        self.assertEqual(len(statements), 1)
        self.assertIn("row_number()", statements[0])


class SearchValidationTests(unittest.TestCase):
    def test_invalid_uuid_enum_hex_and_query_lengths(self):
        cases = [{"category_id": "bad"}, {"package_id": "bad"}, {"project_id": "bad"}, {"sort": "random"},
                 {"order": "up"}, {"unity_guid": "x" * 32}, {"unity_guid": "a" * 31}, {"sha256": "a" * 65},
                 {"sha256": "g" * 64}, {"q": "x" * 257}, {"q": "bad\x00query"}, {"q": "bad\nquery"},
                 {"metadata_status": "valid-ish"}, {"dependency_status": "scanned"}, {"category_slug": "../scripts"},
                 {"extension": "folder/file"}, {"extension": "*.cs"}, {"extension": "."}, {"extension": "a" * 50},
                 {"has_duplicates": "sometimes"}, {"not_a_filter": "ignored"}]
        for query in cases:
            with self.subTest(query=query), self.assertRaises(ValidationError):
                AssetSearchQuery(**query)

    def test_invalid_pagination_and_size_ranges(self):
        for query in ({"offset": -1}, {"offset": 1_000_001}, {"limit": 0}, {"limit": 101}, {"limit": 1.5},
                      {"min_file_size": -1}, {"max_file_size": 2**63}, {"min_file_size": 5, "max_file_size": 4}):
            with self.subTest(query=query), self.assertRaises(ValidationError):
                AssetSearchQuery(**query)

    def test_dates_require_timezones_and_valid_ranges(self):
        for query in ({"created_from": "2026-01-01"}, {"created_from": "2026-01-01T12:00:00"},
                      {"created_from": "garbage"}, {"created_from": 123456},
                      {"created_from": BASE + timedelta(seconds=1), "created_to": BASE},
                      {"imported_from": BASE + timedelta(days=1), "imported_to": BASE}):
            with self.subTest(query=query), self.assertRaises(ValidationError):
                AssetSearchQuery(**query)

    def test_facet_validation_and_rejecting_listing_only_parameters(self):
        for query in ({"facet_limit": 101}, {"facet_limit": 0}, {"facet_offset": -1}, {"facet_offset": 1_000_001},
                      {"limit": 20}, {"offset": 0}, {"sort": "name"}):
            with self.subTest(query=query), self.assertRaises(ValidationError):
                AssetFacetQuery(**query)


class SearchApiTests(SearchData, ImportFixture):
    def setUp(self):
        super().setUp()
        self.seed()
        app = create_app()
        def database():
            with Session(self.engine) as session:
                yield session
        app.dependency_overrides[get_db] = database
        self.client = self.enterContext(TestClient(app))

    def test_global_listing_and_static_facets_do_not_conflict_with_existing_routes(self):
        result = self.client.get("/api/v1/assets", params={"q": "player"})
        self.assertEqual(result.status_code, 200, result.text)
        self.assertEqual(result.json()["total"], 3)
        self.assertEqual(self.client.get("/api/v1/assets/facets").status_code, 200)
        self.assertEqual(self.client.get("/api/v1/assets/duplicates").status_code, 200)
        for suffix in ("", "/duplicates", "/dependencies", "/dependencies/recursive", "/dependents", "/dependency-graph"):
            response = self.client.get(f"/api/v1/assets/{self.rows['player'].id}{suffix}")
            self.assertEqual(response.status_code, 200, (suffix, response.text))

    def test_combined_query_filters_and_response_contract(self):
        response = self.client.get("/api/v1/assets", params={
            "q": "PLAYER", "category_slug": "scripts", "category_id": str(self.categories["scripts"].id),
            "package_id": str(self.pack_a.id), "project_id": str(self.project_a.id), "extension": "CS",
            "unity_guid": GUID_A.upper(), "sha256": digest(b"shared").upper(), "min_file_size": "100", "max_file_size": "100",
            "metadata_status": "valid", "dependency_status": "missing", "has_duplicates": "true",
            "created_from": BASE.isoformat(), "created_to": BASE.isoformat(),
            "imported_from": BASE.isoformat(), "imported_to": BASE.isoformat(), "sort": "relevance", "order": "desc",
        })
        self.assertEqual(response.status_code, 200, response.text)
        body = response.json()
        self.assertEqual((body["total"], body["limit"], body["has_more"]), (1, 20, False))
        item = body["items"][0]
        self.assertEqual(item["id"], str(self.rows["player"].id))
        self.assertEqual(item["package"]["project"]["id"], str(self.project_a.id))
        self.assertEqual(item["category"]["slug"], "scripts")
        self.assertEqual(item["sha256"], digest(b"shared"))
        self.assertEqual(item["metadata_status"], "valid")

    def test_pagination_and_facets_have_separate_parameters(self):
        response = self.client.get("/api/v1/assets", params={"limit": 1, "offset": 1})
        self.assertEqual((response.json()["total"], len(response.json()["items"])), (6, 1))
        facets = self.client.get("/api/v1/assets/facets", params={"facet_limit": 1, "facet_offset": 1})
        self.assertEqual(facets.status_code, 200, facets.text)
        self.assertEqual(facets.json()["categories"]["total"], 4)
        self.assertEqual(facets.json()["total_assets"], 6)
        self.assertEqual(self.client.get("/api/v1/assets/facets?limit=1").status_code, 422)
        self.assertEqual(self.client.get("/api/v1/assets?facet_limit=1").status_code, 422)

    def test_unknown_identifiers_and_empty_queries_return_200_empty_results(self):
        for query in ({"q": " "}, {"category_id": str(uuid4())}, {"category_slug": "unknown"},
                      {"project_id": str(uuid4())}, {"package_id": str(uuid4())}, {"q": "no match"}):
            listing = self.client.get("/api/v1/assets", params=query)
            facets = self.client.get("/api/v1/assets/facets", params=query)
            self.assertEqual(listing.status_code, 200)
            self.assertEqual(facets.status_code, 200)
            self.assertEqual(listing.json()["total"], facets.json()["total_assets"])
        empty_extension = self.client.get("/api/v1/assets", params={"extension": ""})
        self.assertEqual(empty_extension.json()["total"], 1)

    def test_invalid_filters_and_cross_field_ranges_return_422(self):
        cases = [{"category_id": "not-uuid"}, {"project_id": "bad"}, {"package_id": "bad"},
                 {"min_file_size": -1}, {"min_file_size": 10, "max_file_size": 1},
                 {"created_from": "2026-02-01T00:00:00Z", "created_to": "2026-01-01T00:00:00Z"},
                 {"imported_from": "2026-01-01"}, {"created_to": "2026-01-01T00:00:00"},
                 {"unity_guid": "bad"}, {"sha256": "x" * 64}, {"has_duplicates": "maybe"},
                 {"q": "x" * 257}, {"q": "nul\x00query"}, {"extension": "../cs"},
                 {"metadata_status": "unknown"}, {"dependency_status": "unknown"}, {"unknown": "bad"}]
        for query in cases:
            for route in ("/api/v1/assets", "/api/v1/assets/facets"):
                with self.subTest(route=route, query=query):
                    response = self.client.get(route, params=query)
                    self.assertEqual(response.status_code, 422, response.text)
        for query in ({"sort": "name; DROP TABLE assets"}, {"order": "random"}, {"limit": 101}, {"offset": 1_000_001}):
            self.assertEqual(self.client.get("/api/v1/assets", params=query).status_code, 422)

    def test_search_and_facet_database_failures_are_sanitized(self):
        failure = OperationalError("SELECT secret", {}, Exception("postgresql://private:credentials@host"))
        for route, target in (("/api/v1/assets", "search_page"), ("/api/v1/assets/facets", "facet_page")):
            with patch(f"app.repositories.search.{target}", side_effect=failure):
                response = self.client.get(route)
            self.assertEqual(response.status_code, 503)
            self.assertNotIn("credentials", response.text)
            self.assertNotIn("postgresql", response.text)

    def test_swagger_lists_every_parameter_and_filtering_behavior(self):
        schema = self.client.get("/openapi.json").json()
        operation = schema["paths"]["/api/v1/assets"]["get"]
        parameters = {item["name"] for item in operation["parameters"]}
        self.assertEqual(parameters, set(AssetSearchQuery.model_fields))
        self.assertIn("literal phrase", operation["description"])
        facets = schema["paths"]["/api/v1/assets/facets"]["get"]
        self.assertEqual({item["name"] for item in facets["parameters"]}, set(AssetFacetQuery.model_fields))
        self.assertIn("including the facet's own", facets["description"])

    def test_search_is_read_only_and_does_not_touch_storage(self):
        before = {asset.id: (asset.sha256, asset.asset_metadata, asset.updated_at) for asset in self.rows.values()}
        with patch.object(self.storage, "open", side_effect=AssertionError("Search must not open files")), patch.object(
            self.storage, "delete", side_effect=AssertionError("Search must not delete files")
        ):
            self.assertEqual(self.client.get("/api/v1/assets?has_duplicates=true").status_code, 200)
            self.assertEqual(self.client.get("/api/v1/assets/facets?dependency_status=missing").status_code, 200)
        self.session.expire_all()
        self.assertEqual({asset.id: (asset.sha256, asset.asset_metadata, asset.updated_at) for asset in self.rows.values()}, before)


class SearchEdgeCaseTests(SearchData, ImportFixture):
    def test_empty_library_returns_valid_listing_and_facets(self):
        result = self.search()
        self.assertEqual((result.total, result.items, result.has_more), (0, [], False))
        facets = self.facets()
        self.assertEqual(facets.total_assets, 0)
        self.assertEqual(facets.categories.total, 0)
        self.assertEqual(facets.projects.items, [])

    def test_imported_assets_are_immediately_searchable_without_a_new_indexing_step(self):
        package = self.run_import(make_zip([("Assets/Test.cs", b"source"), ("Images/a.png", b"image")]))
        result = self.search(q="Test", package_id=package.id)
        self.assertEqual(result.total, 1)
        self.assertEqual(result.items[0].category.slug, "scripts")
        self.assertEqual(result.items[0].metadata_status, "missing")
        self.assertEqual(result.items[0].sha256, digest(b"source"))
        self.assertEqual(self.facets(package_id=package.id).total_assets, 2)

    def test_absent_null_scalar_or_unrecognized_metadata_is_not_extracted(self):
        self.seed()
        asset = self.rows["path_match"]
        for metadata in ({}, {"unity_metadata": None}, {"unity_metadata": "old"}, {"unity_metadata": {"status": None}},
                         {"unity_metadata": {"status": {"nested": "value"}}}):
            asset.asset_metadata = metadata
            self.session.commit()
            self.assertIn(asset.id, self.ids(self.search(metadata_status="not_extracted")))

    def test_facet_counts_equal_listing_total_for_each_filter(self):
        self.seed()
        queries = [{"category_slug": "scripts"}, {"extension": ".png"}, {"min_file_size": 100, "max_file_size": 200},
                   {"unity_guid": GUID_A}, {"sha256": digest(b"shared")}, {"metadata_status": "missing"},
                   {"has_duplicates": False}, {"dependency_status": "none"}, {"created_from": BASE + timedelta(days=2)},
                   {"imported_to": BASE}, {"project_id": self.project_b.id}]
        for query in queries:
            with self.subTest(query=query):
                count = self.search(**query).total
                facets = self.facets(**query)
                self.assertEqual(facets.total_assets, count)
                self.assertEqual(sum(item.count for item in facets.categories.items), count)
                self.assertEqual(sum(item.count for item in facets.extensions.items), count)
                self.assertEqual(sum(item.count for item in facets.packages.items), count)

    def test_same_named_packages_and_projects_remain_distinct_facet_values(self):
        self.seed()
        self.pack_b.name = self.pack_a.name
        self.project_b.name = self.project_a.name
        self.session.commit()
        result = self.facets()
        self.assertEqual(result.packages.total, 3)
        self.assertEqual(result.projects.total, 2)
        self.assertEqual(len({item.id for item in result.projects.items}), 2)

    def test_keyword_remains_bound_data_in_sql(self):
        self.seed()
        phrase = "' OR 1=1 -- literal"
        statements, parameters = [], []
        def capture(connection, cursor, statement, params, context, many):
            statements.append(statement)
            parameters.append(params)
        event.listen(self.engine, "before_cursor_execute", capture)
        try:
            self.assertEqual(self.search(q=phrase).total, 0)
            self.assertEqual(self.facets(q=phrase).total_assets, 0)
        finally:
            event.remove(self.engine, "before_cursor_execute", capture)
        self.assertTrue(all(phrase not in statement for statement in statements))
        self.assertTrue(all(phrase in str(params) for params in parameters))


@unittest.skipUnless(os.environ.get("ARCA_TEST_POSTGRES") == "1", "Set ARCA_TEST_POSTGRES=1 for PostgreSQL integration.")
class SearchPostgreSQLTests(SearchData, unittest.TestCase):
    def setUp(self):
        self.addCleanup(postgres_engine.dispose)
        connection = self.enterContext(postgres_engine.connect())
        transaction = connection.begin()
        self.addCleanup(transaction.rollback)
        self.session = self.enterContext(Session(bind=connection, join_transaction_mode="create_savepoint"))
        self.seed()
        # Every PostgreSQL assertion is scoped to a test-only package/project,
        # while duplicate presence intentionally considers the global library.

    def test_postgres_ilike_jsonb_and_all_combined_filters(self):
        result = self.search(q="pLaYeR", package_id=self.pack_a.id, project_id=self.project_a.id,
                             category_slug="scripts", extension="cs", min_file_size=100, max_file_size=100,
                             unity_guid=GUID_A, sha256=digest(b"shared"), metadata_status="valid", has_duplicates=True,
                             dependency_status="missing", created_from=BASE, created_to=BASE, imported_from=BASE, imported_to=BASE)
        self.assertEqual(self.ids(result), {self.rows["player"].id})
        self.assertEqual(result.items[0].relevance, 50)
        self.assertEqual(result.items[0].package.project.id, self.project_a.id)

    def test_postgres_facets_and_own_dimension_filters(self):
        result = self.facets(project_id=self.project_a.id, category_slug="scripts", q="player", facet_limit=1)
        self.assertEqual(result.total_assets, 2)
        self.assertEqual(result.categories.items[0].count, 2)
        self.assertEqual(result.packages.items[0].id, self.pack_a.id)
        self.assertEqual(result.projects.items[0].id, self.project_a.id)
        past = self.facets(project_id=self.project_a.id, facet_offset=100)
        self.assertEqual((past.total_assets, past.packages.total, past.packages.items), (2, 1, []))

    def test_postgres_pagination_total_anchor_and_sorting(self):
        first = self.search(package_id=self.pack_a.id, limit=1, sort="file_size", order="desc")
        second = self.search(package_id=self.pack_a.id, limit=1, offset=1, sort="file_size", order="desc")
        self.assertEqual(first.items[0].id, self.rows["player_controller"].id)
        self.assertEqual(second.items[0].id, self.rows["player"].id)
        self.assertEqual(self.search(package_id=self.pack_a.id, offset=100).total, 2)

    def test_postgres_literal_special_characters_and_unicode_ilike(self):
        self.add("percent", "100%_Café.txt", "100%_Café.txt", "documentation", self.pack_c)
        self.session.commit()
        for phrase in ("%", "_", "CAFÉ"):
            result = self.search(package_id=self.pack_c.id, q=phrase)
            self.assertEqual(self.ids(result), {self.rows["percent"].id})

    def test_postgres_no_duplicate_rows_with_many_dependencies(self):
        result = self.search(package_id=self.pack_a.id, dependency_status="missing", has_duplicates=True)
        self.assertEqual((result.total, len(result.items)), (1, 1))
        facets = self.facets(package_id=self.pack_a.id, dependency_status="missing")
        self.assertEqual(facets.total_assets, 1)
        self.assertEqual(facets.categories.items[0].count, 1)

    def test_postgres_absent_or_scalar_json_metadata(self):
        asset = self.rows["path_match"]
        for metadata in ({}, {"unity_metadata": None}, {"unity_metadata": "legacy"}, {"unity_metadata": {"status": {"future": True}}}):
            asset.asset_metadata = metadata
            self.session.commit()
            result = self.search(package_id=self.pack_c.id, metadata_status="not_extracted")
            self.assertEqual(self.ids(result), {asset.id})

    def test_postgres_timezone_and_import_registration_ranges(self):
        when = BASE.astimezone(timezone(timedelta(hours=-4))).isoformat()
        result = self.search(package_id=self.pack_a.id, created_from=when, created_to=when,
                             imported_from=when, imported_to=when)
        self.assertEqual(self.ids(result), {self.rows["player"].id})
