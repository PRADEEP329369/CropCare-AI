import json
import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import database
from backend import treatment_recommendations as recommendations
from database_migrations import migrate_database


class TreatmentRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "recommendations.db")
        sqlite3.connect(self.database_path).close()
        self.environment_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.environment_patch.start()
        self.addCleanup(self.environment_patch.stop)
        migrate_database(self.database_path)

    @staticmethod
    def reviewed_entry():
        return {
            "category": "prevention",
            "content": "Reviewed crop-specific recommendation.",
            "review_status": "approved",
            "reviewed_by": "test reviewer",
            "reviewed_at_utc": "2026-12-27T12:00:00+00:00",
            "sources": [{
                "title": "Host-specific source",
                "organization": "Agricultural extension",
                "url": "https://example.org/host",
                "evidence": "Evidence directly applies to the crop and disease.",
            }],
        }

    def test_catalog_is_versioned_and_empty_until_reviewed(self):
        self.assertEqual(
            recommendations.CATALOG_VERSION,
            "treatment-recommendations-v1",
        )
        self.assertEqual(recommendations.CATALOG_REVIEW_STATUS, "reviewed_empty")
        self.assertEqual(recommendations.RECOMMENDATION_CATALOG, {})

    def test_exact_crop_and_model_disease_label_match_includes_citations(self):
        with patch.dict(
            recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [self.reviewed_entry()]},
            clear=True,
        ):
            result = recommendations.evaluate_recommendations(
                "Brinjal",
                "Leaf curl",
                "85.00%",
            )

        self.assertEqual(result["status"], "available")
        self.assertEqual(result["catalog_version"], recommendations.CATALOG_VERSION)
        self.assertEqual(
            result["disclaimer"],
            recommendations.DIAGNOSIS_DISCLAIMER,
        )
        self.assertEqual(
            result["recommendations"][0]["sources"][0]["title"],
            "Host-specific source",
        )

    def test_recommendation_does_not_cross_crop_boundary(self):
        with patch.dict(
            recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [self.reviewed_entry()]},
            clear=True,
        ):
            result = recommendations.evaluate_recommendations(
                "Snake gourd",
                "Leaf Curl",
                85,
            )
            case_mismatch = recommendations.evaluate_recommendations(
                "brinjal",
                "Leaf curl",
                85,
            )

        self.assertEqual(result["status"], "unavailable")
        self.assertEqual(result["message"], recommendations.UNAVAILABLE_MESSAGE)
        self.assertEqual(case_mismatch["status"], "unavailable")

    def test_existing_confidence_cutoff_is_inclusive_at_sixty_percent(self):
        with patch.dict(
            recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [self.reviewed_entry()]},
            clear=True,
        ):
            at_cutoff = recommendations.evaluate_recommendations(
                "Brinjal", "Leaf curl", 60
            )
            below_cutoff = recommendations.evaluate_recommendations(
                "Brinjal", "Leaf curl", 59.999
            )

        self.assertEqual(at_cutoff["status"], "available")
        self.assertEqual(below_cutoff["status"], "not_applicable")

    def test_unknown_healthy_and_low_confidence_predictions_are_not_recommended(self):
        unknown = recommendations.evaluate_recommendations(
            "Brinjal", "Unknown disease", 90
        )
        healthy = recommendations.evaluate_recommendations(
            "Brinjal", "Healthy leaf", 90
        )
        low_confidence = recommendations.evaluate_recommendations(
            "Brinjal", "Leaf curl", 59.99
        )

        self.assertEqual(unknown["message"], recommendations.UNAVAILABLE_MESSAGE)
        self.assertEqual(healthy["status"], "not_applicable")
        self.assertEqual(low_confidence["status"], "not_applicable")
        self.assertEqual(low_confidence["recommendations"], [])

    def test_invalid_confidence_and_incomplete_citations_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "confidence"):
            recommendations.evaluate_recommendations(
                "Brinjal", "Leaf curl", float("nan")
            )

        incomplete = self.reviewed_entry()
        incomplete["sources"] = []
        with patch.dict(
            recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [incomplete]},
            clear=True,
        ):
            with self.assertRaisesRegex(ValueError, "source citation"):
                recommendations.evaluate_recommendations(
                    "Brinjal", "Leaf curl", 85
                )

    def test_recommendation_snapshots_validate_ownership_and_remain_separate(self):
        plant_id = database.create_plant("Brinjal plant", "Brinjal")
        other_plant_id = database.create_plant("Other plant", "Brinjal")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))

        snapshot = self.reviewed_entry()
        stored = database.create_recommendation_records(
            plant_id,
            scan_id,
            recommendations.CATALOG_VERSION,
            [snapshot],
        )
        duplicate = database.create_recommendation_records(
            plant_id,
            scan_id,
            recommendations.CATALOG_VERSION,
            [snapshot],
        )

        self.assertEqual(len(stored), 1)
        self.assertEqual(duplicate[0]["id"], stored[0]["id"])
        self.assertIsNone(
            database.create_recommendation_records(
                other_plant_id,
                scan_id,
                recommendations.CATALOG_VERSION,
                [snapshot],
            )
        )

        treatment_id = database.create_treatment_record(
            plant_id,
            "Action taken",
            "Recorded separately",
            scan_id=scan_id,
        )
        self.assertIsNone(
            database.create_treatment_record(
                other_plant_id,
                "Invalid association",
                "Must not save",
                scan_id=scan_id,
            )
        )

        record = database.get_plant_health_record(plant_id)
        self.assertEqual(len(record["recommendations"]), 1)
        self.assertEqual(record["recommendations"][0]["scan_id"], scan_id)
        self.assertEqual(record["recommendations"][0]["rule_set_version"],
                         recommendations.CATALOG_VERSION)
        self.assertEqual(
            json.loads(record["recommendations"][0]["sources_json"]),
            snapshot["sources"],
        )
        self.assertEqual(len(record["treatments"]), 1)
        self.assertEqual(record["treatments"][0]["id"], treatment_id)
        self.assertEqual(record["treatments"][0]["scan_id"], scan_id)

