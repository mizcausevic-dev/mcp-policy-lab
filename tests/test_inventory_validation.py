from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from app.services.inventory import InventoryValidationError, load_inventory, validate_inventory
from app.services.policy_service import DATA_PATH, build_service


def valid_payload() -> dict:
    return {
        "servers": [
            {
                "serverId": "srv-a",
                "name": "Server A",
                "owner": "Platform",
                "environment": "production",
                "authModel": "oidc",
                "networkZone": "internal",
                "humanApprovalRate": 90,
                "schemaReviewDays": 10,
                "sessionLogging": True,
                "evidenceRetentionDays": 180,
                "toolCount": 1,
                "tools": [
                    {
                        "toolId": "wipe-cache",
                        "name": "Wipe Cache",
                        "riskClass": "high",
                        "destructive": True,
                        "requiresApproval": True,
                        "schemaCoverage": 88.5,
                        "evidenceCoverage": 90,
                    }
                ],
            }
        ]
    }


class InventoryValidationTests(unittest.TestCase):
    def assert_rejected(self, payload: dict, *fragments: str) -> str:
        with self.assertRaises(InventoryValidationError) as ctx:
            validate_inventory(payload)
        message = str(ctx.exception)
        for fragment in fragments:
            self.assertIn(fragment, message)
        return message

    def test_shipped_sample_data_is_valid(self) -> None:
        servers = load_inventory(DATA_PATH)
        self.assertEqual(len(servers), 4)
        self.assertEqual(len(build_service().servers), 4)

    def test_valid_payload_is_returned_unchanged(self) -> None:
        payload = valid_payload()
        servers = validate_inventory(payload)
        self.assertEqual(servers, payload["servers"])
        # Integers stay integers; validation does not coerce.
        self.assertIsInstance(servers[0]["tools"][0]["evidenceCoverage"], int)

    def test_string_false_in_requires_approval_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["tools"][0]["requiresApproval"] = "false"
        self.assert_rejected(
            payload,
            "servers[0] (serverId 'srv-a')",
            "tools[0] (toolId 'wipe-cache')",
            "field 'requiresApproval'",
            "valid boolean",
            "'false'",
        )

    def test_string_false_in_session_logging_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["sessionLogging"] = "false"
        self.assert_rejected(payload, "servers[0] (serverId 'srv-a')", "field 'sessionLogging'", "valid boolean")

    def test_null_and_integer_booleans_are_rejected(self) -> None:
        for value in (None, 0, 1):
            payload = valid_payload()
            payload["servers"][0]["tools"][0]["destructive"] = value
            self.assert_rejected(payload, "field 'destructive'", "valid boolean")

    def test_string_in_numeric_field_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["tools"][0]["schemaCoverage"] = "<script>"
        self.assert_rejected(payload, "toolId 'wipe-cache'", "field 'schemaCoverage'", "valid number")

    def test_boolean_and_nan_in_numeric_fields_are_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["humanApprovalRate"] = True
        self.assert_rejected(payload, "field 'humanApprovalRate'", "valid number")

        payload = valid_payload()
        payload["servers"][0]["evidenceRetentionDays"] = float("nan")
        self.assert_rejected(payload, "field 'evidenceRetentionDays'", "finite number")

    def test_float_tool_count_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["toolCount"] = 1.5
        self.assert_rejected(payload, "field 'toolCount'", "valid integer")

    def test_miscased_risk_class_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["tools"][0]["riskClass"] = "Critical"
        self.assert_rejected(payload, "toolId 'wipe-cache'", "field 'riskClass'", "'critical'", "'Critical'")

    def test_unknown_risk_class_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["tools"][0]["riskClass"] = "severe"
        self.assert_rejected(payload, "field 'riskClass'")

    def test_unknown_auth_model_and_network_zone_are_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["authModel"] = "API-KEY"
        self.assert_rejected(payload, "field 'authModel'")

        payload = valid_payload()
        payload["servers"][0]["networkZone"] = "Internet-Reachable"
        self.assert_rejected(payload, "field 'networkZone'")

    def test_missing_field_is_rejected(self) -> None:
        payload = valid_payload()
        del payload["servers"][0]["tools"][0]["requiresApproval"]
        self.assert_rejected(payload, "toolId 'wipe-cache'", "field 'requiresApproval'", "Field required")

    def test_empty_or_padded_ids_are_rejected(self) -> None:
        for field, path in (("serverId", ("servers", 0)), ("toolId", ("servers", 0, "tools", 0))):
            for bad in ("", "   ", "srv-a ", " srv-a"):
                payload = valid_payload()
                record = payload[path[0]][path[1]] if len(path) == 2 else payload["servers"][0]["tools"][0]
                record[field] = bad
                with self.subTest(field=field, value=bad):
                    with self.assertRaises(InventoryValidationError) as caught:
                        validate_inventory(payload)
                    self.assertIn(f"field '{field}'", str(caught.exception))

    def test_duplicate_server_id_is_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"].append(json.loads(json.dumps(payload["servers"][0])))
        self.assert_rejected(payload, "servers[1] (serverId 'srv-a')", "field 'serverId'", "duplicates servers[0]")

    def test_empty_tool_list_and_empty_inventory_are_rejected(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["tools"] = []
        self.assert_rejected(payload, "servers[0] (serverId 'srv-a')", "field 'tools'")
        self.assert_rejected({"servers": []}, "field 'servers'")

    def test_every_failing_field_is_reported(self) -> None:
        payload = valid_payload()
        payload["servers"][0]["sessionLogging"] = "false"
        payload["servers"][0]["tools"][0]["requiresApproval"] = "false"
        message = self.assert_rejected(payload, "field 'sessionLogging'", "field 'requiresApproval'")
        self.assertEqual(message.count("\n- "), 2)

    def test_duplicate_json_key_is_rejected_at_load(self) -> None:
        text = json.dumps(valid_payload()).replace(
            '"requiresApproval": true',
            '"requiresApproval": false, "requiresApproval": true',
        )
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory.json"
            path.write_text(text, encoding="utf-8")
            with self.assertRaises(InventoryValidationError) as ctx:
                load_inventory(path)
            self.assertIn("duplicate JSON key 'requiresApproval'", str(ctx.exception))
            with self.assertRaises(InventoryValidationError):
                build_service(path)

    def test_invalid_json_is_rejected_at_load(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "inventory.json"
            path.write_text("{not json", encoding="utf-8")
            with self.assertRaises(InventoryValidationError) as ctx:
                load_inventory(path)
            self.assertIn("not valid JSON", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
