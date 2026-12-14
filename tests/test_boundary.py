import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
from app.main import app
from app.services.policy_service import build_service
from app.services.inventory import InventoryValidationError, validate_inventory


class BoundaryTests(unittest.TestCase):
    @patch.dict("os.environ", {"MCP_POLICY_LAB_TOKEN": "x" * 40})
    def test_all_routes(self):
        with TestClient(app, base_url="http://localhost") as client:
            for route in ["/", "/policies", "/audit", "/tool-matrix", "/api-summary",
                          "/api/dashboard/summary", "/api/servers", "/api/tools",
                          "/api/sample", "/api/evaluations", "/api/servers/srv-growth-ops"]:
                self.assertEqual(client.get(route).status_code, 401)
                self.assertEqual(client.get(route, headers={"Authorization": "Bearer wrong"}).status_code, 401)
                result = client.get(route, auth=("operator", "x" * 40))
                self.assertEqual(result.status_code, 200)
                self.assertEqual(result.headers["cache-control"], "no-store")
            client.headers["Authorization"] = "Bearer " + "x" * 40
            self.assertEqual(client.get("/api/servers").status_code, 200)
            self.assertEqual(client.get("/", headers={"Host": "external.invalid"}).status_code, 400)
            for path in ["/docs", "/openapi.json", "/redoc"]:
                self.assertEqual(client.get(path).status_code, 404)

    @patch.dict("os.environ", {"MCP_POLICY_LAB_TOKEN": ""})
    def test_no_config(self):
        self.assertEqual(TestClient(app).get("/").status_code, 503)

    def test_no_extension_fields(self):
        svc = build_service()
        server = svc.servers[0]
        server["privateNote"] = server["tools"][0]["privateNote"] = "canary"
        self.assertNotIn("canary", str(svc.server_detail(server["serverId"])))

    def test_ranges(self):
        for field, bad in [("humanApprovalRate", 101), ("schemaReviewDays", -1), ("toolCount", 55)]:
            servers = build_service().servers
            servers[0][field] = bad
            with self.assertRaises(InventoryValidationError):
                validate_inventory({"servers": servers})
