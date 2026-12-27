import unittest

from backend.outbreak_intelligence import (
    INSUFFICIENT_DATA_MESSAGE,
    build_real_observation_summary,
    build_synthetic_demo_summary,
    load_model_class_names,
)


class OutbreakIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.class_names = load_model_class_names()

    def test_exact_crop_and_model_class_groups_keep_healthy_and_pest_separate(self):
        records = [
            {
                "crop": "Brinjal",
                "disease": "Leaf curl",
                "confidence": "80%",
                "recorded_at_utc": "2025-02-01T10:00:00+00:00",
            },
            {
                "crop": "Bitter gourd",
                "disease": "Leaf curl",
                "confidence": "80%",
                "recorded_at_utc": "2025-02-01T10:00:00Z",
            },
            {
                "crop": "Brinjal",
                "disease": "Healthy leaf",
                "confidence": "90%",
                "recorded_at_utc": None,
            },
            {
                "crop": "Mung bean",
                "disease": "caterpillars",
                "confidence": "75%",
                "recorded_at_utc": "2025-02-01T10:00:00+00:00",
            },
            {
                "crop": "Sesame",
                "disease": "caterpillars",
                "confidence": "76%",
                "recorded_at_utc": "2025-02-01T10:00:00+00:00",
            },
        ]

        summary = build_real_observation_summary(records, self.class_names)

        groups = {
            (row["crop"], row["model_class_label"]): row
            for row in summary["observation_groups"]
        }
        self.assertEqual(len(groups), 5)
        self.assertEqual(
            groups[("Brinjal", "Brinjal__Leaf_curl")]["count"],
            1,
        )
        self.assertEqual(
            groups[("Bitter_gourd", "Bitter_gourd__Leaf_curl")]["count"],
            1,
        )
        self.assertEqual(
            groups[("Brinjal", "Brinjal__Healthy_leaf")][
                "classification_type"
            ],
            "healthy_prediction",
        )
        self.assertEqual(
            groups[("Mung_bean", "Mung_bean__caterpillars")][
                "classification_type"
            ],
            "pest_prediction",
        )
        self.assertIn(("Sesame", "Sesame__caterpillars"), groups)

    def test_confidence_filter_and_time_coverage_are_explicit(self):
        records = [
            {
                "crop": "Brinjal",
                "disease": "Early blight",
                "confidence": "60%",
                "recorded_at_utc": "2025-03-01T11:00:00+00:00",
            },
            {
                "crop": "Brinjal",
                "disease": "Early blight",
                "confidence": "59.99%",
                "recorded_at_utc": "2025-03-01T11:00:00+00:00",
            },
            {
                "crop": "Brinjal",
                "disease": "Early blight",
                "confidence": "unknown",
                "recorded_at_utc": "2025-03-01T11:00:00",
            },
            {
                "crop": "Brinjal",
                "disease": "Early blight",
                "confidence": "85%",
                "recorded_at_utc": None,
            },
        ]

        summary = build_real_observation_summary(records, self.class_names)

        self.assertEqual(summary["coverage"]["included_ai_prediction_count"], 2)
        self.assertEqual(summary["coverage"]["excluded_low_confidence_count"], 1)
        self.assertEqual(summary["coverage"]["excluded_invalid_confidence_count"], 1)
        self.assertEqual(summary["coverage"]["timezone_aware_timestamp_count"], 2)
        self.assertEqual(summary["coverage"]["missing_timestamp_count"], 1)
        self.assertEqual(
            summary["coverage"]["invalid_or_timezone_naive_timestamp_count"],
            1,
        )
        self.assertEqual(
            summary["coverage"]["included_timezone_aware_timestamp_count"],
            1,
        )

    def test_unmapped_or_case_mismatched_classes_are_not_normalized(self):
        records = [
            {
                "crop": "Brinjal",
                "disease": "early blight",
                "confidence": "80%",
                "recorded_at_utc": None,
            },
            {
                "crop": "Unknown crop",
                "disease": "Early blight",
                "confidence": "80%",
                "recorded_at_utc": None,
            },
        ]

        summary = build_real_observation_summary(records, self.class_names)

        self.assertEqual(summary["observation_groups"], [])
        self.assertEqual(summary["coverage"]["excluded_unmapped_class_count"], 2)

    def test_real_summary_is_always_insufficient_and_never_uses_location(self):
        record = {
            "crop": "Brinjal",
            "disease": "Early blight",
            "confidence": "85%",
            "recorded_at_utc": "2025-03-01T11:00:00+00:00",
            "synthetic_area": "Must not leak",
            "plant_id": 123,
            "latitude": 10.0,
            "longitude": 20.0,
        }

        summary = build_real_observation_summary([record], self.class_names)

        self.assertEqual(summary["sufficiency_message"], INSUFFICIENT_DATA_MESSAGE)
        self.assertEqual(summary["analysis_status"], "insufficient_data")
        self.assertEqual(summary["coverage"]["geographic_observation_count"], 0)
        self.assertEqual(summary["coverage"]["geographic_data_status"], "not_collected")
        self.assertNotIn("synthetic_area_groups", summary)
        self.assertEqual(summary["daily_observation_counts"], [])
        self.assertNotIn("plant_id", str(summary))
        self.assertNotIn("latitude", str(summary))
        self.assertNotIn("longitude", str(summary))

    def test_synthetic_summary_is_separate_and_has_persistent_demo_marker(self):
        records = [
            {
                "crop": "Brinjal",
                "disease": "Early blight",
                "confidence": "80%",
                "recorded_at_utc": "2025-04-01T10:00:00+00:00",
                "synthetic_area": "Illustrative area",
            }
        ]

        summary = build_synthetic_demo_summary(records, self.class_names)

        self.assertTrue(summary["is_synthetic"])
        self.assertEqual(
            summary["synthetic_label"],
            "SYNTHETIC DEMONSTRATION – NOT REAL DATA",
        )
        self.assertEqual(summary["coverage"]["geographic_observation_count"], 1)
        self.assertEqual(len(summary["synthetic_area_groups"]), 1)
        self.assertEqual(len(summary["daily_observation_counts"]), 1)
        self.assertEqual(summary["outbreak_detection"], "not_implemented")

    def test_synthetic_records_require_explicit_fictional_area(self):
        with self.assertRaisesRegex(ValueError, "synthetic area"):
            build_synthetic_demo_summary(
                [
                    {
                        "crop": "Brinjal",
                        "disease": "Early blight",
                        "confidence": "80%",
                        "recorded_at_utc": "2025-04-01T10:00:00+00:00",
                    }
                ],
                self.class_names,
            )


if __name__ == "__main__":
    unittest.main()
