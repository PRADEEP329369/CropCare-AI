import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database
from database_migrations import migrate_database


class DatabaseTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.database_path = os.path.join(self.temp_dir.name, "test.db")
        sqlite3.connect(self.database_path).close()
        self.connection_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.connection_patch.start()
        self.addCleanup(self.connection_patch.stop)
        self.addCleanup(self.temp_dir.cleanup)

    def test_migration_upgrades_legacy_history_without_losing_rows(self):
        connection = sqlite3.connect(self.database_path)
        connection.execute(
            """
            CREATE TABLE prediction_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_time TEXT,
                crop TEXT,
                disease TEXT,
                confidence TEXT
            )
            """
        )
        connection.execute(
            """
            INSERT INTO prediction_history
                (id, date_time, crop, disease, confidence)
            VALUES (17, '25-12-2026 10:00:00 AM', 'Brinjal', 'Healthy', '91.00%')
            """
        )
        connection.commit()
        connection.close()

        migrate_database(self.database_path)

        records = database.get_history()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0][:5], (
            17,
            "25-12-2026 10:00:00 AM",
            "Brinjal",
            "Healthy",
            "91.00%",
        ))
        self.assertIsNone(records[0][5])
        self.assertEqual(database.get_plants(), [])

    def test_plant_assignment_and_deletion_preserve_scan_history(self):
        migrate_database(self.database_path)
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        plant_id = database.create_plant("Garden plant", "Brinjal")

        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))
        self.assertEqual(
            [record[0] for record in database.get_plant_timeline(plant_id)],
            [scan_id],
        )

        self.assertTrue(database.delete_plant(plant_id))
        records = database.get_history()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0][0], scan_id)
        self.assertIsNone(records[0][5])

    def test_manual_severity_assessment_requires_matching_scan_and_plant(self):
        migrate_database(self.database_path)
        plant_id = database.create_plant("Garden plant", "Brinjal")
        other_plant_id = database.create_plant("Other plant", "Brinjal")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))

        assessment_id = database.create_manual_severity_assessment(
            plant_id,
            scan_id,
            "not_assessable",
            "expert-plant-23",
        )

        self.assertIsInstance(assessment_id, int)
        assessments = database.get_severity_assessments(plant_id)
        self.assertEqual(len(assessments), 1)
        self.assertEqual(
            assessments[0],
            {
                "id": assessment_id,
                "plant_id": plant_id,
                "scan_id": scan_id,
                "severity": "not_assessable",
                "affected_area_percent": None,
                "source": "manual",
                "assessor": "expert-plant-23",
                "method": "expert_visual_review",
                "model_version": None,
                "validation_status": "expert_reviewed",
                "assessed_at_utc": assessments[0]["assessed_at_utc"],
            },
        )
        self.assertTrue(assessments[0]["assessed_at_utc"])
        self.assertEqual(
            database.get_plant_health_record(plant_id)["severity_assessments"],
            assessments,
        )
        self.assertIsNone(
            database.create_manual_severity_assessment(
                other_plant_id,
                scan_id,
                "mild",
                "expert-plant-23",
            )
        )
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            database.create_manual_severity_assessment(
                plant_id,
                scan_id,
                "critical",
                "expert-plant-23",
            )
        self.assertEqual(len(database.get_severity_assessments(other_plant_id)), 0)

    def test_treatment_record_survives_plant_deletion(self):
        migrate_database(self.database_path)
        plant_id = database.create_plant("Garden plant", "Brinjal")

        treatment_id = database.create_treatment_record(
            plant_id,
            "Manual care",
            "Recorded by the grower",
        )
        self.assertTrue(database.delete_plant(plant_id))

        connection = sqlite3.connect(self.database_path)
        record = connection.execute(
            """
            SELECT id, plant_id, treatment_name, details
            FROM treatment_records
            WHERE id = ?
            """,
            (treatment_id,),
        ).fetchone()
        connection.close()

        self.assertEqual(
            record,
            (treatment_id, None, "Manual care", "Recorded by the grower"),
        )

    def test_environmental_assessments_link_to_their_observation_and_scan(self):
        migrate_database(self.database_path)
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        other_plant_id = database.create_plant("Other plant", "Bitter gourd")
        database.save_prediction("Bitter gourd", "Downy Mildew", "88.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))

        observation = {
            "source": "Open-Meteo",
            "valid_at_utc": "2026-12-26T11:45:00+00:00",
            "temperature_c": 21.2,
            "relative_humidity_percent": 81,
            "rainfall_mm": 0.4,
            "data_kind": "model_estimate",
            "quality_status": "available",
        }
        assessments = [
            {
                "disease": "Downy Mildew",
                "assessment_status": "insufficient_data",
                "risk_level": "insufficient_data",
                "evidence": {
                    "reason": "Leaf-wetness duration is unavailable.",
                    "sources": [],
                },
            }
        ]

        stored = database.record_environmental_analysis(
            plant_id=plant_id,
            scan_id=scan_id,
            observation=observation,
            assessments=assessments,
            rule_set_version="environmental-rules-v1",
            assessed_at_utc="2026-12-26T12:00:00+00:00",
            location_cell="12.3,77.7",
            location_precision="coarse_0.1_degree_grid",
        )

        record = database.get_plant_health_record(plant_id)
        self.assertEqual(
            record["environmental_risk_assessments"][0]["observation_ids"],
            [stored["observation_id"]],
        )
        self.assertEqual(
            record["environmental_risk_assessments"][0]["assessment_status"],
            "insufficient_data",
        )
        self.assertEqual(record["environmental_observations"][0]["scan_id"], scan_id)
        self.assertEqual(
            record["environmental_observations"][0]["location_precision"],
            "coarse_0.1_degree_grid",
        )
        self.assertNotIn(
            "location_cell",
            record["environmental_observations"][0],
        )
        connection = database.get_connection()
        stored_location = connection.execute(
            """
            SELECT location_cell
            FROM environmental_observations
            WHERE id = ?
            """,
            (stored["observation_id"],),
        ).fetchone()[0]
        connection.close()
        self.assertEqual(stored_location, "12.3,77.7")

        self.assertIsNone(
            database.record_environmental_analysis(
                plant_id=other_plant_id,
                scan_id=scan_id,
                observation=observation,
                assessments=assessments,
                rule_set_version="environmental-rules-v1",
                assessed_at_utc="2026-12-26T12:00:00+00:00",
                location_cell=None,
                location_precision=None,
            )
        )
        self.assertEqual(
            len(database.get_plant_health_record(other_plant_id)["environmental_observations"]),
            0,
        )

    def test_environmental_location_is_scrubbed_when_plant_is_deleted(self):
        migrate_database(self.database_path)
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        database.record_environmental_analysis(
            plant_id=plant_id,
            scan_id=None,
            observation={
                "source": "Open-Meteo",
                "valid_at_utc": "2026-12-26T11:45:00+00:00",
                "temperature_c": 21.2,
                "relative_humidity_percent": 81,
                "rainfall_mm": 0.4,
                "data_kind": "model_estimate",
                "quality_status": "available",
            },
            assessments=[
                {
                    "disease": "Downy Mildew",
                    "assessment_status": "insufficient_data",
                    "risk_level": "insufficient_data",
                    "evidence": {"reason": "Not enough data.", "sources": []},
                }
            ],
            rule_set_version="environmental-rules-v1",
            assessed_at_utc="2026-12-26T12:00:00+00:00",
            location_cell="12.3,77.7",
            location_precision="coarse_0.1_degree_grid",
        )

        self.assertTrue(database.delete_plant(plant_id))

        connection = database.get_connection()
        location, linked_plant = connection.execute(
            """
            SELECT location_cell, plant_id
            FROM environmental_observations
            """
        ).fetchone()
        connection.close()
        self.assertIsNone(location)
        self.assertIsNone(linked_plant)

    def test_environmental_analysis_rejects_precise_location_and_invalid_values(self):
        migrate_database(self.database_path)
        plant_id = database.create_plant("Bitter gourd", "Bitter gourd")
        observation = {
            "source": "Open-Meteo",
            "valid_at_utc": "2026-12-26T11:45:00+00:00",
            "temperature_c": 21.2,
            "relative_humidity_percent": 81,
            "rainfall_mm": 0.4,
            "data_kind": "model_estimate",
            "quality_status": "available",
        }
        assessments = [{
            "disease": "Downy Mildew",
            "assessment_status": "insufficient_data",
            "risk_level": "insufficient_data",
            "evidence": {"reason": "Not enough data.", "sources": []},
        }]

        with self.assertRaisesRegex(ValueError, "coarse"):
            database.record_environmental_analysis(
                plant_id=plant_id,
                scan_id=None,
                observation=observation,
                assessments=assessments,
                rule_set_version="environmental-rules-v1",
                assessed_at_utc="2026-12-26T12:00:00+00:00",
                location_cell="12.3456,77.6543",
                location_precision="coarse_0.1_degree_grid",
            )
        invalid = {**observation, "rainfall_mm": -1}
        with self.assertRaisesRegex(ValueError, "Rainfall"):
            database.record_environmental_analysis(
                plant_id=plant_id,
                scan_id=None,
                observation=invalid,
                assessments=assessments,
                rule_set_version="environmental-rules-v1",
                assessed_at_utc="2026-12-26T12:00:00+00:00",
                location_cell=None,
                location_precision=None,
            )
        connection = database.get_connection()
        self.assertEqual(
            connection.execute(
                "SELECT COUNT(*) FROM environmental_observations"
            ).fetchone()[0],
            0,
        )
        connection.close()

    def test_clear_history_removes_scans(self):
        migrate_database(self.database_path)
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")

        database.clear_history()

        self.assertEqual(database.get_history(), [])


if __name__ == "__main__":
    unittest.main()
