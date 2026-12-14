"""Load-time validation for the MCP inventory file.

The scorer in ``policy_service.py`` trusts every field it reads. Python treats any
non-empty string as true, so ``"requiresApproval": "false"`` would count as an
approval hold and ``"sessionLogging": "false"`` would skip a penalty. This module
rejects those records at startup instead, and names the record and field that
failed so the operator can fix the file.

Validation uses pydantic, which FastAPI already installs. It adds no new
top-level dependency to ``requirements.txt``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, Strict, StrictBool, StrictStr, ValidationError

# Strict number: rejects strings, booleans and null. Accepts int or float, rejects NaN and infinity.
Number = Annotated[float, Strict(), Field(allow_inf_nan=False, ge=0)]
Percentage = Annotated[Number, Field(le=100)]
Count = Annotated[int, Strict(), Field(ge=1)]

# Closed sets. The scorer and the renderers key on these exact, case-sensitive values.
RiskClass = Literal["critical", "high", "medium", "low"]
AuthModel = Literal["api-key", "oidc", "workload-jwt"]
NetworkZone = Literal["internet-reachable", "shared-control", "internal"]


class InventoryValidationError(ValueError):
    """Raised when the inventory file does not match the expected record shape."""


class ToolRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    toolId: Annotated[StrictStr, Field(min_length=1, pattern=r"^\S(?:.*\S)?$")]
    name: StrictStr
    riskClass: RiskClass
    destructive: StrictBool
    requiresApproval: StrictBool
    schemaCoverage: Percentage
    evidenceCoverage: Percentage


class ServerRecord(BaseModel):
    model_config = ConfigDict(extra="allow")

    serverId: Annotated[StrictStr, Field(min_length=1, pattern=r"^\S(?:.*\S)?$")]
    name: StrictStr
    owner: StrictStr
    environment: StrictStr
    authModel: AuthModel
    networkZone: NetworkZone
    humanApprovalRate: Percentage
    schemaReviewDays: Number
    sessionLogging: StrictBool
    evidenceRetentionDays: Number
    toolCount: Count
    # Scoring averages tool coverage, so a server with no tools cannot be scored.
    tools: Annotated[list[ToolRecord], Field(min_length=1)]


class Inventory(BaseModel):
    model_config = ConfigDict(extra="allow")

    servers: Annotated[list[ServerRecord], Field(min_length=1)]


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    # json.load keeps the last of two identical keys, so a reviewer reading the
    # first "requiresApproval" in a diff could miss the second one that wins.
    seen: dict[str, Any] = {}
    for key, value in pairs:
        if key in seen:
            raise InventoryValidationError(f"Inventory validation failed: duplicate JSON key {key!r} in one object.")
        seen[key] = value
    return seen


def _describe_location(payload: Any, loc: tuple[Any, ...]) -> str:
    """Turn a pydantic error location into servers[1] (serverId 'x') > tools[0] (toolId 'y') > field 'z'."""
    parts: list[str] = []
    node: Any = payload
    index = 0
    while index < len(loc):
        key = loc[index]
        if key in ("servers", "tools") and index + 1 < len(loc) and isinstance(loc[index + 1], int):
            position = loc[index + 1]
            item = node.get(key, [])[position] if isinstance(node, dict) and isinstance(node.get(key), list) else None
            label = f"{key}[{position}]"
            id_field = "serverId" if key == "servers" else "toolId"
            if isinstance(item, dict) and isinstance(item.get(id_field), str):
                label += f" ({id_field} {item[id_field]!r})"
            parts.append(label)
            node = item
            index += 2
            continue
        parts.append(f"field {key!r}")
        node = node.get(key) if isinstance(node, dict) else None
        index += 1
    return " > ".join(parts) if parts else "top level"


def _describe_input(error: dict) -> str:
    # A missing field reports its parent record as the input; repeating the whole record adds noise.
    value = error.get("input")
    if error.get("type") == "missing" or isinstance(value, (dict, list)):
        return ""
    text = repr(value)
    return f" (got {text[:80]}{'...' if len(text) > 80 else ''})"


def validate_inventory(payload: Any) -> list[dict]:
    """Validate a parsed inventory and return its server records as plain dicts.

    Raises InventoryValidationError naming every failing record and field.
    """
    try:
        inventory = Inventory.model_validate(payload)
    except ValidationError as exc:
        lines = [
            f"- {_describe_location(payload, tuple(error['loc']))}: {error['msg']}{_describe_input(error)}"
            for error in exc.errors()
        ]
        raise InventoryValidationError("Inventory validation failed:\n" + "\n".join(lines)) from None

    first_index: dict[str, int] = {}
    for position, server in enumerate(inventory.servers):
        if server.serverId in first_index:
            raise InventoryValidationError(
                "Inventory validation failed:\n"
                f"- servers[{position}] (serverId {server.serverId!r}) > field 'serverId': "
                f"duplicates servers[{first_index[server.serverId]}]; serverId must be unique"
            )
        if server.toolCount != len(server.tools):
            raise InventoryValidationError(f"servers[{position}] toolCount must match tools")
        if len({tool.toolId for tool in server.tools}) != len(server.tools):
            raise InventoryValidationError(f"servers[{position}] duplicate toolId")
        first_index[server.serverId] = position

    # Strict mode never coerces, so the validated values equal the input. Return the
    # original dicts so integers stay integers and extra keys keep their order.
    return payload["servers"]


def load_inventory(path: Path) -> list[dict]:
    """Read, parse and validate the inventory file at ``path``."""
    with path.open("r", encoding="utf-8") as handle:
        try:
            payload = json.load(handle, object_pairs_hook=_reject_duplicate_keys)
        except json.JSONDecodeError as exc:
            raise InventoryValidationError(f"Inventory validation failed: {path.name} is not valid JSON ({exc}).") from None
    return validate_inventory(payload)
