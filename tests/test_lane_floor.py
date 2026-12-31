from __future__ import annotations

import copy
import unittest
from unittest import mock

from unittest.mock import patch

from fastapi.testclient import TestClient

import app.main as main_module
from app.services.inventory import validate_inventory
from app.services.policy_service import PolicyService


def clean_server(**overrides) -> dict:
    """A server with no server-level penalties: base score 18."""
    server = {
        "serverId": "srv-clean",
        "name": "Clean Server",
        "owner": "Platform",
        "environment": "production",
        "authModel": "workload-jwt",
        "networkZone": "shared-control",
        "humanApprovalRate": 100,
        "schemaReviewDays": 12,
        "sessionLogging": True,
        "evidenceRetentionDays": 365,
        "toolCount": 1,
        "tools": [
            {
                "toolId": "purge-tenant",
                "name": "Purge Tenant",
                "riskClass": "critical",
                "destructive": True,
                "requiresApproval": False,
                "schemaCoverage": 95,
                "evidenceCoverage": 95,
            }
        ],
    }
    server.update(overrides)
    return server


class LaneFloorTests(unittest.TestCase):
    def test_45_point_clean_server_with_unheld_destructive_tool_lands_in_review(self) -> None:
        # 18 base + 12 critical + 15 destructive without approval = 45, below the 55 review threshold.
        service = PolicyService(servers=validate_inventory({"servers": [clean_server()]}))
        evaluation = service._evaluate_server(service.servers[0])
        self.assertEqual(evaluation["riskScore"], 45)
        self.assertEqual(evaluation["verdict"], "review")
        self.assertIn("purge-tenant", evaluation["topConcern"])
        self.assertIn("approval hold", evaluation["topConcern"])
        self.assertIn("requiresApproval", evaluation["nextAction"])
        self.assertIn("purge-tenant", evaluation["nextAction"])

        queue = service.policy_queue()
        self.assertEqual([item["serverId"] for item in queue], ["srv-clean"])
        self.assertEqual(queue[0]["riskScore"], 45)
        self.assertEqual(queue[0]["verdict"], "review")
        self.assertIn("purge-tenant", queue[0]["policyGap"])
        self.assertIn("purge-tenant", queue[0]["nextAction"])
        self.assertEqual(service.summary()["watchServers"], 1)

    @patch.dict("os.environ", {"MCP_POLICY_LAB_TOKEN": "x" * 40})
    def test_api_evaluations_lists_the_45_point_server(self) -> None:
        service = PolicyService(servers=validate_inventory({"servers": [clean_server()]}))
        with mock.patch.object(main_module, "SERVICE", service):
            response = TestClient(main_module.app, base_url="http://localhost", headers={"Authorization": "Bearer " + "x" * 40}).get("/api/evaluations")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(len(body), 1)
        self.assertEqual(body[0]["serverId"], "srv-clean")
        self.assertEqual(body[0]["verdict"], "review")
        self.assertIn("purge-tenant", body[0]["policyGap"])

    def test_same_server_with_approval_hold_stays_stable(self) -> None:
        server = clean_server()
        server["tools"][0]["requiresApproval"] = True
        service = PolicyService(servers=validate_inventory({"servers": [server]}))
        evaluation = service._evaluate_server(service.servers[0])
        self.assertEqual(evaluation["riskScore"], 30)
        self.assertEqual(evaluation["verdict"], "stable")
        self.assertEqual(service.policy_queue(), [])

    def test_low_approval_rate_is_never_stable(self) -> None:
        for auth, rate, verdict in (
            ("workload-jwt", 0, "review"), ("workload-jwt", 59, "review"),
            ("api-key", 0, "review"), ("workload-jwt", 60, "stable"),
        ):
            server = clean_server(authModel=auth, humanApprovalRate=rate)
            server["tools"][0].update(requiresApproval=True, riskClass="low")
            service = PolicyService(servers=validate_inventory({"servers": [server]}))
            evaluation = service._evaluate_server(service.servers[0])
            with self.subTest(auth=auth, rate=rate):
                held = verdict != "stable"
                self.assertLess(evaluation["riskScore"], 55)
                self.assertEqual(evaluation["verdict"], "review" if held else "stable")
                self.assertEqual("bypassing human approval" in evaluation["topConcern"], held)
                self.assertEqual("approval rate" in evaluation["nextAction"], held)
                self.assertEqual("API-key" in evaluation["topConcern"], auth == "api-key")
                self.assertEqual(len(service.policy_queue()), held)

    def test_non_destructive_unapproved_tool_stays_stable(self) -> None:
        server = clean_server()
        server["tools"][0]["destructive"] = False
        service = PolicyService(servers=validate_inventory({"servers": [server]}))
        self.assertEqual(service._evaluate_server(service.servers[0])["verdict"], "stable")

    def test_floor_lists_every_unheld_destructive_tool(self) -> None:
        server = clean_server(toolCount=2)
        second = copy.deepcopy(server["tools"][0])
        second.update({"toolId": "drop-index", "name": "Drop Index", "riskClass": "low"})
        server["tools"].append(second)
        service = PolicyService(servers=validate_inventory({"servers": [server]}))
        evaluation = service._evaluate_server(service.servers[0])
        # 18 + 12 + 15 + 0 + 15 = 60 already reaches review on score. The tools are still named.
        self.assertEqual(evaluation["riskScore"], 60)
        self.assertEqual(evaluation["verdict"], "review")
        self.assertIn("purge-tenant, drop-index", evaluation["topConcern"])

        server["tools"][0]["riskClass"] = "low"
        service = PolicyService(servers=validate_inventory({"servers": [server]}))
        evaluation = service._evaluate_server(service.servers[0])
        # 18 + 15 + 15 = 48: below 55, so the floor applies and names both tools.
        self.assertEqual(evaluation["riskScore"], 48)
        self.assertEqual(evaluation["verdict"], "review")
        self.assertIn("purge-tenant, drop-index", evaluation["topConcern"])

    def test_floor_does_not_lower_contain(self) -> None:
        server = clean_server(
            authModel="api-key",
            networkZone="internet-reachable",
            sessionLogging=False,
        )
        service = PolicyService(servers=validate_inventory({"servers": [server]}))
        evaluation = service._evaluate_server(service.servers[0])
        self.assertGreaterEqual(evaluation["riskScore"], 80)
        self.assertEqual(evaluation["verdict"], "contain")
        self.assertIn("purge-tenant", evaluation["topConcern"])
        self.assertIn("API-key", evaluation["topConcern"])

    def test_many_unheld_critical_tools_are_named_and_never_called_stable(self) -> None:
        base = clean_server()["tools"][0]
        for count in (2, 3):
            tools = [{**base, "toolId": f"wipe-{index}"} for index in range(count)]
            server = clean_server(toolCount=count, tools=tools)
            service = PolicyService(servers=validate_inventory({"servers": [server]}))
            item = service.policy_queue()[0]
            self.assertIn(item["verdict"], {"review", "contain"})
            for tool in tools:
                self.assertIn(tool["toolId"], item["policyGap"])
            self.assertNotIn("stable", item["policyGap"])

    def test_lead_recommendation_describes_the_inventory(self) -> None:
        def lead(count: int, held: bool, zone: str) -> str:
            tool = {**clean_server()["tools"][0], "requiresApproval": held}
            tools = [{**tool, "toolId": f"tool-{index}"} for index in range(count)]
            server = clean_server(toolCount=count, tools=tools, networkZone=zone)
            return PolicyService(servers=validate_inventory({"servers": [server]})).summary()["leadRecommendation"]

        internet, internal = "internet-reachable", "internal"
        hold = "Hold internet-reachable destructive tools behind approval"
        self.assertEqual(lead(3, False, internet), f"{hold} until the containment lane clears.")
        self.assertEqual(lead(1, False, internet), f"{hold} before expanding server count.")
        self.assertEqual(lead(3, False, internal), "Hold destructive tools behind approval until the containment lane clears.")
        self.assertEqual(lead(1, False, internal), "Hold destructive tools behind approval before expanding server count.")
        # Every destructive tool is already held, so the advice must not ask for holds.
        self.assertEqual(lead(6, True, internet), "Clear the containment lane before expanding server count.")
        self.assertEqual(lead(4, True, internal), "Clear the review lane before expanding server count.")
        self.assertIn("stable enough", lead(1, True, internal))

    def test_fallback_concern_matches_the_lane(self) -> None:
        held = {**clean_server()["tools"][0], "requiresApproval": True}
        for count, verdict in ((1, "stable"), (4, "review"), (6, "contain")):
            tools = [{**held, "toolId": f"held-{index}"} for index in range(count)]
            server = clean_server(toolCount=count, tools=tools)
            service = PolicyService(servers=validate_inventory({"servers": [server]}))
            evaluation = service._evaluate_server(service.servers[0])
            self.assertEqual(evaluation["verdict"], verdict)
            self.assertEqual("stable" in evaluation["topConcern"], verdict == "stable")


if __name__ == "__main__":
    unittest.main()
