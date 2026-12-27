import asyncio
import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import Mock, patch

import database
from database_migrations import migrate_database
from backend.weather_provider import WeatherProviderError, WeatherReading
from backend import treatment_recommendations


class HealthRecordApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from backend.main import app

        cls.app = app

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "api-test.db")
        sqlite3.connect(self.database_path).close()
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        migrate_database(self.database_path)

    def request(self, method, path, body=None, headers=None):
        body_bytes = json.dumps(body).encode("utf-8") if body is not None else b""
        request_headers = [(b"host", b"testserver")]
        if body is not None:
            request_headers.append((b"content-type", b"application/json"))
        for name, value in (headers or {}).items():
            request_headers.append(
                (name.lower().encode("ascii"), value.encode("ascii"))
            )
        messages = []
        request_sent = False

        async def receive():
            nonlocal request_sent
            if not request_sent:
                request_sent = True
                return {
                    "type": "http.request",
                    "body": body_bytes,
                    "more_body": False,
                }
            return {"type": "http.disconnect"}

        async def send(message):
            messages.append(message)

        scope = {
            "type": "http",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "method": method,
            "scheme": "http",
            "path": path,
            "raw_path": path.encode("ascii"),
            "query_string": b"",
            "root_path": "",
            "headers": request_headers,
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
        self.last_response_headers = next(
            message["headers"]
            for message in messages
            if message["type"] == "http.response.start"
        )
        response_body = b"".join(
            message.get("body", b"")
            for message in messages
            if message["type"] == "http.response.body"
        )
        return status, json.loads(response_body) if response_body else None

    def create_assigned_scan(self):
        plant_id = database.create_plant("Reviewed plant", "Brinjal")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))
        return plant_id, scan_id

    def test_progress_endpoint_returns_read_only_historical_observations(self):
        plant_id = database.create_plant("Progress plant", "Brinjal")
        scan_ids = []
        for disease in ("Leaf curl", "Healthy leaf"):
            database.save_prediction("Brinjal", disease, "85.00%")
            scan_id = database.get_history()[0][0]
            scan_ids.append(scan_id)
            self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))

        connection = database.get_connection()
        connection.executemany(
            "UPDATE prediction_history SET recorded_at_utc = ? WHERE id = ?",
            [
                ("2026-12-26T10:00:00+00:00", scan_ids[0]),
                ("2026-12-27T10:00:00+00:00", scan_ids[1]),
            ],
        )
        connection.commit()
        connection.close()
        database.create_manual_severity_assessment(
            plant_id,
            scan_ids[0],
            "mild",
            "expert-reviewer",
        )

        connection = database.get_connection()
        scan_count_before = connection.execute(
            "SELECT COUNT(*) FROM prediction_history"
        ).fetchone()[0]
        tables_before = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        connection.close()

        status, response = self.request(
            "GET",
            f"/api/plants/{plant_id}/progress",
        )

        self.assertEqual(status, 200)
        self.assertEqual(response["analysis_scope"], "historical_observations_only")
        self.assertEqual(response["history_status"], "historical_comparison_available")
        self.assertEqual([scan["id"] for scan in response["scans"]], scan_ids)
        self.assertEqual(
            response["scans"][0]["model_confidence"],
            "85.00%",
        )
        self.assertEqual(
            response["category_changes"][0]["change_type"],
            "predicted_category_changed",
        )
        self.assertEqual(
            response["expert_severity_assessments"][0]["severity"],
            "mild",
        )
        self.assertIsNone(response["forecast"])

        connection = database.get_connection()
        scan_count_after = connection.execute(
            "SELECT COUNT(*) FROM prediction_history"
        ).fetchone()[0]
        tables_after = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }
        connection.close()
        self.assertEqual(scan_count_before, scan_count_after)
        self.assertEqual(tables_before, tables_after)

        status, missing = self.request("GET", "/api/plants/999/progress")
        self.assertEqual(status, 404)
        self.assertEqual(missing["detail"], "Plant profile not found.")

    def valid_weather_reading(self):
        return WeatherReading(
            source="Open-Meteo",
            valid_at_utc="2026-12-26T11:45:00+00:00",
            temperature_c=21.2,
            relative_humidity_percent=81,
            rainfall_mm=0.4,
            data_kind="model_estimate",
            quality_status="available",
        )

    def test_record_and_treatment_routes_preserve_existing_scan_api(self):
        status, created = self.request(
            "POST",
            "/api/plants",
            {"plant_name": "Plant 1", "crop": "Brinjal"},
        )
        self.assertEqual(status, 200)
        plant_id = created["plant_id"]

        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        status, _ = self.request(
            "POST",
            f"/api/plants/{plant_id}/scans/{scan_id}",
        )
        self.assertEqual(status, 200)

        status, treatment = self.request(
            "POST",
            f"/api/plants/{plant_id}/treatments",
            {
                "treatment_name": "Manual care",
                "details": "Recorded by the grower",
                "applied_at_utc": "2026-12-25T10:00:00+05:30",
            },
        )
        self.assertEqual(status, 200)
        self.assertTrue(treatment["success"])

        status, record = self.request(
            "GET",
            f"/api/plants/{plant_id}/record",
        )
        self.assertEqual(status, 200)
        self.assertEqual(record["plant"]["id"], plant_id)
        self.assertEqual([scan["id"] for scan in record["scans"]], [scan_id])
        self.assertEqual(
            record["treatments"][0]["treatment_name"],
            "Manual care",
        )
        self.assertEqual(record["severity_assessments"], [])
        self.assertEqual(record["environmental_observations"], [])

        status, history = self.request("GET", "/api/history")
        self.assertEqual(status, 200)
        self.assertEqual(history["records"][0]["id"], scan_id)
        self.assertEqual(history["records"][0]["plant_id"], plant_id)

    def test_recommendation_api_persists_only_exact_reviewed_snapshots(self):
        plant_id, scan_id = self.create_assigned_scan()
        entry = {
            "category": "monitoring",
            "content": "Reviewed crop-specific monitoring guidance.",
            "review_status": "approved",
            "reviewed_by": "test reviewer",
            "reviewed_at_utc": "2026-12-27T12:00:00+00:00",
            "sources": [{
                "title": "Crop-specific source",
                "organization": "Agricultural extension",
                "url": "https://example.org/crop",
                "evidence": "Evidence applies to the exact host.",
            }],
        }

        with patch.dict(
            treatment_recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [entry]},
            clear=True,
        ):
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/scans/{scan_id}/recommendations",
            )

        self.assertEqual(status, 200)
        self.assertEqual(response["status"], "available")
        self.assertEqual(
            response["disclaimer"],
            treatment_recommendations.DIAGNOSIS_DISCLAIMER,
        )
        self.assertEqual(len(response["recommendations"]), 1)
        self.assertEqual(response["recommendations"][0]["sources"], entry["sources"])
        record = database.get_plant_health_record(plant_id)
        self.assertEqual(len(record["recommendations"]), 1)
        self.assertEqual(record["recommendations"][0]["scan_id"], scan_id)
        self.assertEqual(record["treatments"], [])

    def test_recommendation_api_returns_safe_states_without_persisting(self):
        plant_id = database.create_plant("Plant", "Brinjal")
        for disease, confidence in (
            ("Leaf curl", "59.00%"),
            ("Healthy leaf", "90.00%"),
            ("Unrecognized label", "90.00%"),
        ):
            database.save_prediction("Brinjal", disease, confidence)
            scan_id = database.get_history()[0][0]
            self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/scans/{scan_id}/recommendations",
            )
            self.assertEqual(status, 200)
            self.assertNotEqual(response["status"], "available")
            self.assertEqual(response["recommendations"], [])
            if disease == "Unrecognized label":
                self.assertEqual(
                    response["message"],
                    treatment_recommendations.UNAVAILABLE_MESSAGE,
                )

        self.assertEqual(database.get_plant_health_record(plant_id)["recommendations"], [])

    def test_recommendation_and_treatment_scan_ownership_is_enforced(self):
        plant_id, scan_id = self.create_assigned_scan()
        other_plant_id = database.create_plant("Other plant", "Brinjal")

        status, response = self.request(
            "POST",
            f"/api/plants/{other_plant_id}/scans/{scan_id}/recommendations",
        )
        self.assertEqual(status, 404)
        self.assertIn("not assigned", response["detail"])

        status, response = self.request(
            "POST",
            f"/api/plants/{other_plant_id}/treatments",
            {
                "treatment_name": "Action",
                "details": "Recorded action",
                "scan_id": scan_id,
            },
        )
        self.assertEqual(status, 404)
        self.assertIn("not assigned", response["detail"])

        mismatch_plant_id = database.create_plant("Different crop", "Snake gourd")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        mismatch_scan_id = database.get_history()[0][0]
        self.assertTrue(
            database.assign_scan_to_plant(mismatch_scan_id, mismatch_plant_id)
        )
        status, response = self.request(
            "POST",
            f"/api/plants/{mismatch_plant_id}/scans/{mismatch_scan_id}/recommendations",
        )
        self.assertEqual(status, 422)
        self.assertIn("crop does not match", response["detail"])
        status, response = self.request(
            "POST",
            f"/api/plants/{plant_id}/treatments",
            {
                "treatment_name": "Action",
                "details": "Recorded action",
                "scan_id": 0,
            },
        )
        self.assertEqual(status, 422)

    def test_authorized_expert_records_and_retrieves_manual_severity(self):
        plant_id, scan_id = self.create_assigned_scan()
        token = "test-expert-token-" + ("x" * 40)

        with patch.dict(
            os.environ,
            {
                "CROPCARE_EXPERT_TOKENS": json.dumps(
                    {token: "expert-reviewer-23"}
                )
            },
        ):
            status, created = self.request(
                "POST",
                f"/api/plants/{plant_id}/scans/{scan_id}/severity-assessments",
                {"severity": "not_assessable"},
                {"authorization": f"Bearer {token}"},
            )

        self.assertEqual(status, 200)
        self.assertEqual(created["source"], "manual")
        self.assertEqual(created["severity"], "not_assessable")
        self.assertEqual(created["assessor"], "expert-reviewer-23")
        self.assertEqual(created["method"], "expert_visual_review")
        self.assertEqual(created["validation_status"], "expert_reviewed")
        self.assertIsNone(created["affected_area_percent"])

        status, record = self.request(
            "GET",
            f"/api/plants/{plant_id}/record",
        )
        self.assertEqual(status, 200)
        assessment = record["severity_assessments"][0]
        self.assertEqual(assessment["id"], created["assessment_id"])
        self.assertEqual(assessment["plant_id"], plant_id)
        self.assertEqual(assessment["scan_id"], scan_id)
        self.assertEqual(assessment["source"], "manual")
        self.assertEqual(assessment["assessor"], "expert-reviewer-23")
        self.assertEqual(assessment["validation_status"], "expert_reviewed")
        self.assertIsNone(assessment["affected_area_percent"])
        self.assertTrue(assessment["assessed_at_utc"])

    def test_severity_write_requires_configured_authorized_expert_token(self):
        plant_id, scan_id = self.create_assigned_scan()
        route = (
            f"/api/plants/{plant_id}/scans/{scan_id}/severity-assessments"
        )
        token = "test-expert-token-" + ("x" * 40)

        with patch.dict(os.environ, {"CROPCARE_EXPERT_TOKENS": ""}):
            status, _ = self.request(
                "POST",
                route,
                {"severity": "moderate"},
                {"authorization": f"Bearer {token}"},
            )
        self.assertEqual(status, 503)

        with patch.dict(
            os.environ,
            {
                "CROPCARE_EXPERT_TOKENS": json.dumps(
                    {token: "expert-reviewer-23"}
                )
            },
        ):
            status, _ = self.request(
                "POST",
                route,
                {"severity": "moderate"},
            )
            self.assertEqual(status, 401)
            status, _ = self.request(
                "POST",
                route,
                {"severity": "moderate"},
                {"authorization": "Bearer " + ("z" * 40)},
            )
            self.assertEqual(status, 403)
            status, _ = self.request(
                "POST",
                route,
                {"severity": "critical"},
                {"authorization": f"Bearer {token}"},
            )
            self.assertEqual(status, 422)

        self.assertEqual(database.get_severity_assessments(plant_id), [])

    def test_severity_write_rejects_a_scan_linked_to_another_plant(self):
        plant_id, scan_id = self.create_assigned_scan()
        other_plant_id = database.create_plant("Other plant", "Brinjal")
        token = "test-expert-token-" + ("x" * 40)

        with patch.dict(
            os.environ,
            {
                "CROPCARE_EXPERT_TOKENS": json.dumps(
                    {token: "expert-reviewer-23"}
                )
            },
        ):
            status, _ = self.request(
                "POST",
                f"/api/plants/{other_plant_id}/scans/{scan_id}/severity-assessments",
                {"severity": "mild"},
                {"authorization": f"Bearer {token}"},
            )

        self.assertEqual(status, 404)
        self.assertEqual(database.get_severity_assessments(plant_id), [])
        self.assertEqual(database.get_severity_assessments(other_plant_id), [])

    def test_deleting_plant_keeps_scan_and_treatment_records(self):
        _, created = self.request(
            "POST",
            "/api/plants",
            {"plant_name": "Plant 2", "crop": "Brinjal"},
        )
        plant_id = created["plant_id"]
        database.save_prediction("Brinjal", "Leaf curl", "80.00%")
        scan_id = database.get_history()[0][0]
        self.request("POST", f"/api/plants/{plant_id}/scans/{scan_id}")
        self.request(
            "POST",
            f"/api/plants/{plant_id}/treatments",
            {
                "treatment_name": "Watering",
                "details": "Routine record",
            },
        )

        status, _ = self.request("DELETE", f"/api/plants/{plant_id}")
        self.assertEqual(status, 200)

        status, history = self.request("GET", "/api/history")
        self.assertEqual(status, 200)
        self.assertEqual(len(history["records"]), 1)
        self.assertEqual(history["records"][0]["id"], scan_id)
        self.assertIsNone(history["records"][0]["plant_id"])

        connection = database.get_connection()
        treatment = connection.execute(
            "SELECT plant_id, treatment_name FROM treatment_records"
        ).fetchone()
        connection.close()
        self.assertEqual(treatment, (None, "Watering"))

    def test_health_record_route_returns_not_found_for_missing_plant(self):
        status, detail = self.request("GET", "/api/plants/999/record")
        self.assertEqual(status, 404)
        self.assertEqual(detail["detail"], "Plant profile not found.")

    def test_environmental_assessment_requires_explicit_location_consent(self):
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        provider = Mock()

        with patch("backend.main.get_weather_provider", return_value=provider):
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/environmental-risk-assessments",
                {
                    "latitude": 12.3,
                    "longitude": 77.6,
                    "location_consent": False,
                },
            )

        self.assertEqual(status, 422)
        self.assertIn("Explicit consent", response["detail"])
        provider.fetch_current.assert_not_called()
        self.assertEqual(
            database.get_plant_health_record(plant_id)[
                "environmental_observations"
            ],
            [],
        )

    def test_environmental_assessment_rejects_out_of_range_coordinates(self):
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        provider = Mock()

        with patch("backend.main.get_weather_provider", return_value=provider):
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/environmental-risk-assessments",
                {
                    "latitude": 90.1,
                    "longitude": 77.6,
                    "location_consent": True,
                },
            )

        self.assertEqual(status, 422)
        self.assertIn("outside the valid range", response["detail"])
        provider.fetch_current.assert_not_called()

    def test_environmental_assessment_uses_coarse_location_and_links_records(self):
        plant_id, scan_id = self.create_assigned_scan()
        record = database.get_plant_health_record(plant_id)
        self.assertEqual(record["plant"]["crop"], "Brinjal")
        plant_id = database.create_plant("Bitter gourd plant", "Bitter gourd")
        database.save_prediction("Bitter gourd", "Downy Mildew", "88.00%")
        bitter_scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(bitter_scan_id, plant_id))
        provider = Mock()
        provider.fetch_current.return_value = self.valid_weather_reading()

        with patch("backend.main.get_weather_provider", return_value=provider):
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/environmental-risk-assessments",
                {
                    "latitude": 12.3456,
                    "longitude": 77.6543,
                    "location_consent": True,
                    "scan_id": bitter_scan_id,
                },
            )

        self.assertEqual(status, 200)
        provider.fetch_current.assert_called_once_with(12.3, 77.7)
        self.assertNotIn("latitude", response)
        self.assertNotIn("longitude", response)
        self.assertIn("not a disease diagnosis", response["note"])
        self.assertIn("https://open-meteo.com/", response["attribution"])
        self.assertIn(
            "https://creativecommons.org/licenses/by/4.0/",
            response["attribution"],
        )
        downy = next(
            item
            for item in response["risk_assessments"]
            if item["disease"] == "Downy Mildew"
        )
        self.assertEqual(downy["assessment_status"], "insufficient_data")
        self.assertEqual(downy["observation_ids"], [response["observation_id"]])
        self.assertTrue(downy["evidence"]["sources"])

        health_record = database.get_plant_health_record(plant_id)
        observation = health_record["environmental_observations"][0]
        self.assertEqual(observation["scan_id"], bitter_scan_id)
        self.assertEqual(observation["location_precision"], "coarse_0.1_degree_grid")
        self.assertNotIn("location_cell", observation)
        self.assertEqual(
            health_record["environmental_risk_assessments"][0][
                "observation_ids"
            ],
            [response["observation_id"]],
        )
        connection = database.get_connection()
        stored_location = connection.execute(
            "SELECT location_cell FROM environmental_observations WHERE id = ?",
            (response["observation_id"],),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(stored_location, "12.3,77.7")
        self.assertNotEqual(stored_location, "12.3456,77.6543")

    def test_environmental_assessment_rejects_scan_from_another_plant(self):
        plant_id, scan_id = self.create_assigned_scan()
        other_plant_id = database.create_plant("Other plant", "Bitter gourd")
        provider = Mock()

        with patch("backend.main.get_weather_provider", return_value=provider):
            status, response = self.request(
                "POST",
                f"/api/plants/{other_plant_id}/environmental-risk-assessments",
                {
                    "latitude": 12.3,
                    "longitude": 77.6,
                    "location_consent": True,
                    "scan_id": scan_id,
                },
            )

        self.assertEqual(status, 404)
        self.assertIn("not assigned", response["detail"])
        provider.fetch_current.assert_not_called()
        self.assertEqual(
            database.get_plant_health_record(other_plant_id)[
                "environmental_observations"
            ],
            [],
        )

    def test_weather_provider_failure_is_reported_without_writing_records(self):
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        provider = Mock()
        provider.fetch_current.side_effect = WeatherProviderError(
                "Open-Meteo rate limit reached.",
                status_code=429,
                retry_after_seconds=45,
        )

        with patch("backend.main.get_weather_provider", return_value=provider):
            status, response = self.request(
                "POST",
                f"/api/plants/{plant_id}/environmental-risk-assessments",
                {
                    "latitude": 12.3,
                    "longitude": 77.6,
                    "location_consent": True,
                },
            )

        self.assertEqual(status, 429)
        self.assertEqual(response["detail"], "Open-Meteo rate limit reached.")
        self.assertIn((b"retry-after", b"45"), self.last_response_headers)
        provider.fetch_current.assert_called_once()
        self.assertEqual(
            database.get_plant_health_record(plant_id)[
                "environmental_observations"
            ],
            [],
        )


if __name__ == "__main__":
    unittest.main()
