from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.services import access_audit


class AccessAuditTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name) / "history"
        self.token = "x" * 40
        self.enterContext(patch.object(access_audit, "DIRECTORY", self.folder))
        self.enterContext(patch.dict(os.environ, {"MCP_POLICY_LAB_TOKEN": self.token}))
        self.client = self.enterContext(TestClient(app, base_url="http://localhost"))
        self.headers = {"Authorization": "Bearer " + self.token}

    def rows(self):
        with closing(sqlite3.connect(self.folder / "access.sqlite3")) as db:
            return db.execute("SELECT * FROM access_events ORDER BY id").fetchall()

    def test_authenticated_anonymous_and_unmatched_access(self):
        self.assertEqual(self.client.get("/?q=PRIVATE_QUERY").status_code, 401)
        self.assertEqual(self.client.get("/", headers=self.headers).status_code, 200)
        self.assertEqual(self.client.get("/api/servers/PRIVATE_RECORD", headers=self.headers).status_code, 404)
        self.assertEqual(self.client.post("/PRIVATE_URL", content="PRIVATE_BODY", headers=self.headers).status_code, 404)
        rows = self.rows()
        self.assertEqual([r[-1] for r in rows], [401, 200, 404, 404])
        self.assertEqual(rows[0][3:6], ("anonymous", "GET", "unmatched"))
        self.assertEqual(rows[1][3:6], ("operator", "GET", "overview"))
        self.assertEqual(rows[2][5], "server_detail")
        self.assertEqual(len({r[1] for r in rows}), 4)
        self.assertNotIn("PRIVATE", str(rows))
        self.assertNotIn(self.token, str(rows))

    def test_retention_limits(self):
        with patch.object(access_audit, "MAX_EVENTS", 2):
            for _ in range(3):
                self.client.get("/")
        self.assertEqual(len(self.rows()), 2)
        with closing(sqlite3.connect(self.folder / "access.sqlite3")) as db, db:
            db.execute("UPDATE access_events SET timestamp_utc=0")
        self.client.get("/")
        self.assertEqual(len(self.rows()), 1)

    def test_anonymous_flood_keeps_operator_rows(self):
        with patch.object(access_audit, "MAX_EVENTS", 2):
            self.client.get("/", headers=self.headers)
            for _ in range(5):
                self.client.get("/")
            self.assertEqual([r[3] for r in self.rows()], ["operator", "anonymous", "anonymous"])
            for _ in range(3):
                self.client.get("/", headers=self.headers)
        self.assertEqual([r[3] for r in self.rows()], ["anonymous", "anonymous", "operator", "operator"])

    def test_concurrent_requests_are_all_answered_and_recorded(self):
        # Overlapping writers used to time out on the database lock and turn into 503s.
        for headers, expected in ((self.headers, 200), ({}, 401)):
            with ThreadPoolExecutor(40) as pool:
                codes = list(pool.map(
                    lambda _: self.client.get("/api/servers", headers=headers).status_code, range(300)))
            self.assertEqual(Counter(codes), {expected: 300})
        self.assertEqual(Counter(r[-1] for r in self.rows()), {200: 300, 401: 300})

    def test_busy_writer_withholds_content(self):
        with patch.object(access_audit, "WRITE_WAIT", 0.01), access_audit._WRITE_LOCK:
            self.assertEqual(self.client.get("/", headers=self.headers).status_code, 503)
        self.assertEqual(self.client.get("/", headers=self.headers).status_code, 200)

    def test_audit_failure_withholds_content(self):
        with patch("app.main.record_access", side_effect=sqlite3.OperationalError("PRIVATE_DETAILS")):
            response = self.client.get("/", headers=self.headers)
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.json(), {"detail": "Access audit unavailable"})
        self.assertEqual(response.headers["cache-control"], "no-store")

    def test_handler_failure_is_recorded(self):
        with patch("app.main.render_overview", side_effect=RuntimeError("PRIVATE_DETAILS")):
            with self.assertRaises(Exception):
                self.client.get("/", headers=self.headers)
        self.assertEqual(self.rows()[0][-1], 500)
        self.assertNotIn("PRIVATE", str(self.rows()))
