from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from unittest.mock import patch  # noqa: E402

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402


@patch.dict("os.environ", {"MCP_POLICY_LAB_TOKEN": "x" * 40})
def main() -> None:
    client = TestClient(app, base_url="http://localhost", headers={"Authorization": "Bearer " + "x" * 40})
    routes = ["/", "/policies", "/tool-matrix", "/api-summary", "/api/dashboard/summary", "/api/sample"]
    for route in routes:
        response = client.get(route)
        if response.status_code != 200:
            raise SystemExit(f"{route} failed with {response.status_code}")
    print("smoke check passed")


if __name__ == "__main__":
    main()
