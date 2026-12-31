from __future__ import annotations

import copy
import unittest
from unittest.mock import patch

from app import render
from app.services.policy_service import PolicyService


def bar(html: str, label: str) -> int:
    after = html.split(f"<span>{label}</span>", 1)[1]
    return int(after.split("<span>", 1)[1].split("%", 1)[0])


class TrustPanelTests(unittest.TestCase):
    def panel(self, servers: list[dict]) -> str:
        with patch.object(render, "SERVICE", PolicyService(servers=servers)):
            page = render.render_overview()
        return page.split("<h3>Average trust metrics</h3>", 1)[1].split("Auth model average", 1)[0]

    def test_sample_values_are_computed_from_the_data(self) -> None:
        panel = self.panel(render.SERVICE.servers)
        self.assertEqual(bar(panel, "Approval hygiene"), 75)
        self.assertEqual(bar(panel, "Schema recency"), 70)
        self.assertEqual(bar(panel, "Evidence retention"), 48)
        self.assertEqual(bar(panel, "Tool gating"), 70)

    def test_values_follow_the_data(self) -> None:
        servers = copy.deepcopy(render.SERVICE.servers)
        for server in servers:
            server["schemaReviewDays"] = 10
            server["evidenceRetentionDays"] = 365
            for tool in server["tools"]:
                tool["requiresApproval"] = False
        panel = self.panel(servers)
        self.assertEqual(bar(panel, "Schema recency"), 90)
        self.assertEqual(bar(panel, "Evidence retention"), 100)
        self.assertEqual(bar(panel, "Tool gating"), 35)


class SampleLabelTests(unittest.TestCase):
    def test_every_page_says_the_data_is_fictional_and_shows_no_invented_state(self) -> None:
        pages = [
            render.render_overview(),
            render.render_policy_queue(),
            render.render_tool_matrix(),
            render.render_audit_summary(),
            render.render_api_summary(),
        ]
        for page in pages:
            self.assertIn('class="sample-banner"', page)
            self.assertIn("fictional", page)
            for claim in ("US-WEST-2", "Operational", "Safety feed", "POL-ALPHA", "MCP-P-2024",
                          "eval_engine_strict", "CI-native", "hardware-gated"):
                self.assertNotIn(claim, page)


if __name__ == "__main__":
    unittest.main()
