"""HTTP endpoint tests; all database connections are replaced with test doubles."""

import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.config import Settings, settings
from app.main import create_app


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(settings, "CORS_ORIGINS", ["http://localhost:5173"]))
        self.engine = self.enterContext(patch("app.repositories.health.engine"))
        self.connection = self.engine.connect.return_value.__enter__.return_value
        self.connection.execute.return_value.scalar_one.return_value = 1
        # Keep exception propagation enabled: middleware must handle errors safely.
        self.client = self.enterContext(TestClient(create_app()))

    def test_application_information(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "name": "ARCA Library API",
            "version": "0.1.0",
            "api_prefix": "/api/v1",
            "docs_url": "/docs",
            "redoc_url": "/redoc",
        })
        self.engine.connect.assert_not_called()

    def test_application_health_is_independent_of_database(self):
        self.engine.connect.side_effect = OperationalError(
            "SELECT 1", {}, Exception("sensitive database diagnostics")
        )

        response = self.client.get("/api/v1/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.engine.connect.assert_not_called()

    def test_database_health_success_executes_select_one_and_closes_connection(self):
        response = self.client.get("/api/v1/health/db")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok", "database": "connected"})
        self.engine.connect.assert_called_once_with()
        self.connection.execute.assert_called_once()
        statement = self.connection.execute.call_args.args[0]
        self.assertEqual(str(statement), "SELECT 1")
        self.engine.connect.return_value.__exit__.assert_called_once_with(None, None, None)

    def test_database_connection_failure_returns_safe_503(self):
        sensitive_detail = "sensitive database diagnostics"
        self.engine.connect.side_effect = OperationalError(
            "SELECT 1", {}, Exception(sensitive_detail)
        )

        with self.assertLogs("app.services.health", level="WARNING") as logs:
            response = self.client.get("/api/v1/health/db")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database is unavailable."})
        self.assertNotIn(sensitive_detail, response.text)
        self.assertNotIn(sensitive_detail, " ".join(logs.output))
        self.assertEqual(self.client.get("/api/v1/health").status_code, 200)

    def test_database_query_failure_returns_safe_503_and_releases_connection(self):
        sensitive_detail = "sensitive query diagnostics"
        self.connection.execute.side_effect = OperationalError(
            "SELECT 1", {}, Exception(sensitive_detail)
        )

        with self.assertLogs("app.services.health", level="WARNING") as logs:
            response = self.client.get("/api/v1/health/db")

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Database is unavailable."})
        self.assertNotIn(sensitive_detail, response.text)
        self.assertNotIn(sensitive_detail, " ".join(logs.output))
        self.engine.connect.return_value.__exit__.assert_called_once()

    def test_unexpected_database_result_returns_503(self):
        self.connection.execute.return_value.scalar_one.return_value = 0

        with self.assertLogs("app.services.health", level="WARNING"):
            response = self.client.get("/api/v1/health/db")

        self.assertEqual(response.status_code, 503)

    def test_unexpected_errors_are_sanitized_in_responses_and_logs(self):
        sensitive_detail = "sensitive internal diagnostics"
        with patch(
            "app.services.health.is_database_healthy",
            side_effect=RuntimeError(sensitive_detail),
        ), self.assertLogs("app.core.errors", level="ERROR") as logs:
            response = self.client.get(
                "/api/v1/health/db", headers={"Origin": "http://localhost:5173"}
            )

        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json(), {"detail": "An unexpected error occurred."})
        self.assertNotIn(sensitive_detail, response.text)
        self.assertNotIn(sensitive_detail, " ".join(logs.output))
        self.assertEqual(
            response.headers["access-control-allow-origin"], "http://localhost:5173"
        )

    def test_documentation_and_response_contracts(self):
        for path in ("/docs", "/redoc", "/openapi.json"):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 200)

        schema = self.client.get("/openapi.json").json()
        self.assertEqual(schema["info"]["title"], "ARCA Library API")
        self.assertEqual(schema["info"]["version"], "0.1.0")
        self.assertTrue(schema["info"]["description"])
        self.assertEqual(set(schema["paths"]), {
            "/", "/api/v1/health", "/api/v1/health/db", "/api/v1/packages",
            "/api/v1/packages/import", "/api/v1/packages/{package_id}",
            "/api/v1/packages/import-capabilities", "/api/v1/packages/{package_id}/dependency-summary",
            "/api/v1/projects", "/api/v1/projects/import", "/api/v1/projects/import/archive",
            "/api/v1/projects/{project_id}",
            "/api/v1/categories", "/api/v1/assets/{asset_id}",
            "/api/v1/packages/{package_id}/index", "/api/v1/packages/{package_id}/assets",
            "/api/v1/assets/duplicates", "/api/v1/assets/{asset_id}/duplicates",
            "/api/v1/assets/{asset_id}/dependencies", "/api/v1/assets/{asset_id}/dependencies/recursive",
            "/api/v1/assets/{asset_id}/dependents", "/api/v1/assets/{asset_id}/dependency-graph",
            "/api/v1/packages/{package_id}/resolve-dependencies",
            "/api/v1/assets", "/api/v1/assets/facets",
            "/api/v1/assets/{asset_id}/preview", "/api/v1/assets/{asset_id}/content",
            "/api/v1/assets/{asset_id}/thumbnail",
            "/api/v1/logical-assets", "/api/v1/logical-assets/{logical_id}",
            "/api/v1/logical-assets/{logical_id}/files", "/api/v1/logical-assets/{logical_id}/references",
            "/api/v1/logical-assets/{logical_id}/evidence", "/api/v1/packages/{package_id}/discover",
            "/api/v1/logical-assets/{logical_id}/preview",
            "/api/v1/logical-preview-artifacts/{digest}/{filename}",
            "/api/v1/packages/{package_id}/preview-preparation",
            "/api/v1/exports/plans", "/api/v1/exports/plans/{plan_id}",
            "/api/v1/exports", "/api/v1/exports/{export_id}",
            "/api/v1/exports/{export_id}/manifest", "/api/v1/exports/{export_id}/download",
        })
        for path, expected in (
            ("/", "ApplicationInfoResponse"),
            ("/api/v1/health", "HealthResponse"),
            ("/api/v1/health/db", "DatabaseHealthResponse"),
        ):
            response_schema = schema["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]["schema"]
            self.assertEqual(response_schema["$ref"], f"#/components/schemas/{expected}")
        failure_schema = schema["paths"]["/api/v1/health/db"]["get"]["responses"]["503"]["content"]["application/json"]["schema"]
        self.assertEqual(failure_schema["$ref"], "#/components/schemas/ErrorResponse")
        self.engine.connect.assert_not_called()

    def test_react_frontend_cors_preflight(self):
        response = self.client.options("/api/v1/health", headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization,content-type",
        })

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:5173")
        self.assertEqual(response.headers["access-control-allow-credentials"], "true")
        self.engine.connect.assert_not_called()

    def test_unknown_origin_is_not_allowed_by_cors(self):
        response = self.client.options("/api/v1/health", headers={
            "Origin": "http://unknown.example",
            "Access-Control-Request-Method": "GET",
        })

        self.assertEqual(response.status_code, 400)
        self.assertNotIn("access-control-allow-origin", response.headers)

    def test_cors_can_be_configured_from_environment(self):
        with patch.dict(os.environ, {"CORS_ORIGINS": '["http://localhost:6000"]'}):
            configured_settings = Settings()
        self.assertEqual(configured_settings.CORS_ORIGINS, ["http://localhost:6000"])

        with patch.object(settings, "CORS_ORIGINS", configured_settings.CORS_ORIGINS):
            with TestClient(create_app()) as client:
                response = client.get("/api/v1/health", headers={"Origin": "http://localhost:6000"})
                rejected = client.get("/api/v1/health", headers={"Origin": "http://localhost:5173"})
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:6000")
        self.assertNotIn("access-control-allow-origin", rejected.headers)

    def test_database_failure_responses_include_cors_headers(self):
        self.engine.connect.side_effect = OperationalError(
            "SELECT 1", {}, Exception("sensitive database diagnostics")
        )
        with self.assertLogs("app.services.health", level="WARNING"):
            response = self.client.get(
                "/api/v1/health/db", headers={"Origin": "http://localhost:5173"}
            )

        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.headers["access-control-allow-origin"], "http://localhost:5173")


if __name__ == "__main__":
    unittest.main()
