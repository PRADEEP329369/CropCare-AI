import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database
from database_migrations import migrate_database


class OutbreakIntelligenceApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.main import app

        cls.app = app

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "outbreak-test.db")
        sqlite3.connect(self.database_path).close()
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        migrate_database(self.database_path)

    def request(self, path):
        messages = []
        request_sent = False

        async def receive():
            nonlocal request_sent
            if not request_sent:
                request_sent = True
                return {"type": "http.request", "body": b"", "more_body": False}
            return {"type": "http.disconnect"}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"testserver")],
            "server": ("testserver", 80),
            "client": ("testclient", 50000),
            "state": {},
        }
        asyncio.run(self.app(scope, receive, send))
        status = next(
            message["status"]
            for message in messages
            if message["type"] == "http.response.start"
        )
        response_body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        return status, json.loads(response_body) if response_body else None

    def test_real_summary_is_aggregate_only_and_filters_low_confidence(self):
        database.save_prediction("Brinjal", "Early blight", "85.00%")
        database.save_prediction("Brinjal", "Early blight", "55.00%")
        database.save_prediction("Bitter gourd", "Healthy leaf", "90.00%")
        connection = database.get_connection()
        connection.execute(
            "UPDATE prediction_history SET recorded_at_utc = NULL"
        )
        connection.commit()
        connection.close()

        status, result = self.request("/api/outbreak-intelligence/summary")

        self.assertEqual(status, 200)
        self.assertEqual(result["dataset_kind"], "real_ai_predictions")
        self.assertFalse(result["is_synthetic"])
        self.assertEqual(result["coverage"]["stored_scan_count"], 3)
        self.assertEqual(result["coverage"]["included_ai_prediction_count"], 2)
        self.assertEqual(result["coverage"]["excluded_low_confidence_count"], 1)
        self.assertEqual(result["coverage"]["missing_timestamp_count"], 3)
        self.assertEqual(
            result["sufficiency_message"],
            "Insufficient geographic and temporal data for outbreak analysis",
        )
        self.assertEqual(result["coverage"]["geographic_observation_count"], 0)
        self.assertEqual(
            {
                (row["crop"], row["model_class_label"])
                for row in result["observation_groups"]
            },
            {
                ("Brinjal", "Brinjal__Early_blight"),
                ("Bitter_gourd", "Bitter_gourd__Healthy_leaf"),
            },
        )
        serialized = json.dumps(result)
        for private_field in ("plant_id", "scan_id", "latitude", "longitude"):
            self.assertNotIn(private_field, serialized)
        self.assertNotIn("synthetic_area", serialized)
        self.assertNotIn("Illustrative area", serialized)

    def test_demo_endpoint_is_labeled_and_never_persists_or_mixes_records(self):
        database.save_prediction("Brinjal", "Early blight", "85.00%")
        before_history_count = len(database.get_history())
        connection = database.get_connection()
        before_schema_version = connection.execute(
            "PRAGMA user_version"
        ).fetchone()[0]
        connection.close()

        status, demo = self.request("/api/outbreak-intelligence/demo")
        real_status, real = self.request("/api/outbreak-intelligence/summary")

        after_history_count = len(database.get_history())
        connection = database.get_connection()
        after_schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
        connection.close()

        self.assertEqual(status, 200)
        self.assertEqual(real_status, 200)
        self.assertTrue(demo["is_synthetic"])
        self.assertEqual(
            demo["synthetic_label"],
            "SYNTHETIC DEMONSTRATION – NOT REAL DATA",
        )
        self.assertEqual(demo["coverage"]["stored_scan_count"], 6)
        self.assertEqual(real["coverage"]["stored_scan_count"], 1)
        self.assertEqual(before_history_count, after_history_count)
        self.assertEqual(before_schema_version, 3)
        self.assertEqual(after_schema_version, 3)
        self.assertNotIn("scan_id", json.dumps(demo))


if __name__ == "__main__":
    unittest.main()
