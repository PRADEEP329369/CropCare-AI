import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database
from backend.plant_health_progress import (
    INSUFFICIENT_HISTORY_MESSAGE,
    analyze_plant_history,
)
from database_migrations import migrate_database


def scan(
    scan_id,
    disease="Leaf curl",
    crop="Brinjal",
    plant_id=1,
    timestamp="2026-12-26T10:00:00+00:00",
):
    return {
        "id": scan_id,
        "plant_id": plant_id,
        "crop": crop,
        "disease": disease,
        "confidence": "85.00%",
        "recorded_at_utc": timestamp,
        "date_time": "26-12-2026 10:00:00 AM",
    }


def plant_record(scans=None, severity_assessments=None):
    return {
        "plant": {"id": 1, "crop": "Brinjal"},
        "scans": scans or [],
        "severity_assessments": severity_assessments or [],
    }


class PlantHealthProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(
            self.temp_dir.name,
            "progress-test.db",
        )
        sqlite3.connect(self.database_path).close()
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        migrate_database(self.database_path)

    def test_no_scans_and_one_scan_are_insufficient_history(self):
        empty = analyze_plant_history(plant_record())
        self.assertEqual(empty["history_status"], "insufficient_history")
        self.assertEqual(empty["message"], INSUFFICIENT_HISTORY_MESSAGE)
        self.assertEqual(empty["scans"], [])
        self.assertIsNone(empty["forecast"])

        one_scan = analyze_plant_history(
            plant_record([scan(12, timestamp=None)])
        )
        self.assertEqual(
            one_scan["history_status"],
            "insufficient_history",
        )
        self.assertEqual(one_scan["scans"][0]["id"], 12)
        self.assertEqual(
            one_scan["scans"][0]["timestamp_status"],
            "missing",
        )
        self.assertEqual(
            one_scan["scans"][0]["model_confidence"],
            "85.00%",
        )
        self.assertIsNone(one_scan["forecast"])

    def test_timezone_aware_scans_are_ordered_and_changes_are_descriptive(self):
        result = analyze_plant_history(
            plant_record([
                scan(4, "Healthy leaf", timestamp="2026-12-27T10:00:00Z"),
                scan(9, "Leaf curl", timestamp="2026-12-26T10:00:00+00:00"),
            ])
        )

        self.assertEqual(result["history_status"], "historical_comparison_available")
        self.assertEqual(result["order_basis"], "recorded_at_utc")
        self.assertEqual([item["id"] for item in result["scans"]], [9, 4])
        self.assertEqual(
            result["category_changes"],
            [{
                "change_type": "predicted_category_changed",
                "from_scan_id": 9,
                "from_category": "Leaf curl",
                "to_scan_id": 4,
                "to_category": "Healthy leaf",
                "from_timestamp_utc": "2026-12-26T10:00:00+00:00",
                "to_timestamp_utc": "2026-12-27T10:00:00+00:00",
            }],
        )
        self.assertEqual(
            result["scans"][1]["recorded_at_utc"],
            "2026-12-27T10:00:00+00:00",
        )
        self.assertIn("not evidence of improvement or worsening", result["message"])
        self.assertIsNone(result["forecast"])
        self.assertEqual(result["analysis_scope"], "historical_observations_only")

    def test_missing_naive_or_duplicate_timestamps_do_not_create_comparisons(self):
        for timestamps in (
            (None, "2026-12-27T10:00:00+00:00"),
            ("2026-12-26T10:00:00", "2026-12-27T10:00:00+00:00"),
            (
                "2026-12-26T10:00:00+00:00",
                "2026-12-26T10:00:00Z",
            ),
        ):
            with self.subTest(timestamps=timestamps):
                result = analyze_plant_history(
                    plant_record([
                        scan(1, timestamp=timestamps[0]),
                        scan(2, "Healthy leaf", timestamp=timestamps[1]),
                    ])
                )
                self.assertEqual(
                    result["history_status"],
                    "insufficient_history",
                )
                self.assertEqual(result["category_changes"], [])
                self.assertEqual(
                    result["order_basis"],
                    "database_record_order_timestamps_incomplete",
                )

    def test_missing_predicted_labels_do_not_create_changes_or_sufficient_history(self):
        result = analyze_plant_history(
            plant_record([
                scan(1, disease=None, timestamp="2026-12-26T10:00:00Z"),
                scan(2, "Leaf curl", timestamp="2026-12-27T10:00:00Z"),
            ])
        )

        self.assertEqual(
            result["history_status"],
            "insufficient_history",
        )
        self.assertEqual(result["category_changes"], [])

    def test_category_change_links_observations_around_an_unlabelled_scan(self):
        result = analyze_plant_history(
            plant_record([
                scan(1, "Leaf curl", timestamp="2026-12-26T10:00:00Z"),
                scan(2, disease="", timestamp="2026-12-27T10:00:00Z"),
                scan(3, "Healthy leaf", timestamp="2026-12-28T10:00:00Z"),
            ])
        )

        self.assertEqual(
            result["history_status"],
            "historical_comparison_available",
        )
        self.assertEqual(
            (
                result["category_changes"][0]["from_scan_id"],
                result["category_changes"][0]["to_scan_id"],
            ),
            (1, 3),
        )

    def test_crop_and_current_plant_ownership_mismatches_are_excluded(self):
        result = analyze_plant_history(
            plant_record([
                scan(1),
                scan(2, "Healthy leaf", crop="Snake gourd"),
                scan(3, "Healthy leaf", plant_id=2),
            ])
        )

        self.assertEqual([item["id"] for item in result["scans"]], [1])
        self.assertEqual(
            [item["reason"] for item in result["excluded_scans"]],
            [
                "scan_crop_does_not_match_plant",
                "scan_not_currently_assigned_to_plant",
            ],
        )
        self.assertEqual(result["history_status"], "insufficient_history")

    def test_expert_severity_stays_separate_from_predicted_categories(self):
        assessments = [
            {
                "id": 1,
                "plant_id": 1,
                "scan_id": 1,
                "severity": "mild",
                "source": "manual",
                "validation_status": "expert_reviewed",
                "assessor": "reviewer",
                "method": "expert_visual_review",
                "assessed_at_utc": "2026-12-26T11:00:00+00:00",
            },
            {
                "id": 2,
                "plant_id": 1,
                "scan_id": 2,
                "severity": "severe",
                "source": "manual",
                "validation_status": "expert_reviewed",
                "assessor": "reviewer",
                "method": "expert_visual_review",
                "assessed_at_utc": "2026-12-27T11:00:00+00:00",
            },
            {
                "id": 3,
                "plant_id": 1,
                "scan_id": 2,
                "severity": "moderate",
                "source": "model",
                "validation_status": "expert_reviewed",
                "assessor": "reviewer",
            },
        ]
        result = analyze_plant_history(
            plant_record(
                [
                    scan(1, "Leaf curl", timestamp="2026-12-26T10:00:00Z"),
                    scan(2, "Powdery mildew", timestamp="2026-12-27T10:00:00Z"),
                ],
                assessments,
            )
        )

        self.assertEqual(
            [item["severity"] for item in result["expert_severity_assessments"]],
            ["mild", "severe"],
        )
        self.assertEqual(
            result["category_changes"][0]["change_type"],
            "predicted_category_changed",
        )
        self.assertEqual(
            result["excluded_severity_assessments"][0]["reason"],
            "assessment_not_expert_reviewed",
        )

    def test_live_database_reassignment_invalidates_current_scan_comparison(self):
        plant_id = database.create_plant("Garden plant", "Brinjal")
        other_plant_id = database.create_plant("Other plant", "Brinjal")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))
        database.create_manual_severity_assessment(
            plant_id,
            scan_id,
            "mild",
            "reviewer",
        )

        from backend.main import plant_health_progress

        before = database.get_plant_health_record(plant_id)
        self.assertEqual(len(before["scans"]), 1)
        self.assertTrue(database.assign_scan_to_plant(scan_id, other_plant_id))

        reassigned = plant_health_progress(plant_id)

        self.assertEqual(reassigned["scans"], [])
        self.assertEqual(reassigned["category_changes"], [])
        self.assertEqual(
            reassigned["excluded_severity_assessments"][0]["reason"],
            "assessment_scan_not_currently_linked_to_plant",
        )
        self.assertEqual(reassigned["history_status"], "insufficient_history")

if __name__ == "__main__":
    unittest.main()
