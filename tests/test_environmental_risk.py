import unittest

from backend.environmental_risk import (
    DOWNY_MILDEW_SOURCES,
    RULE_SET_VERSION,
    evaluate_crop_environment,
)


class EnvironmentalRiskTests(unittest.TestCase):
    def test_verified_bitter_gourd_host_returns_insufficient_data_with_sources(self):
        results = evaluate_crop_environment(
            "Bitter gourd",
            {
                "quality_status": "available",
                "temperature_c": 15.6,
                "relative_humidity_percent": 90,
                "rainfall_mm": 1.2,
            },
            class_names=[
                "Bitter_gourd__Downy_Mildew",
                "Bitter_gourd__Healthy_leaf",
            ],
        )

        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["disease"], "Downy Mildew")
        self.assertEqual(results[0]["assessment_status"], "insufficient_data")
        self.assertEqual(results[0]["risk_level"], "insufficient_data")
        self.assertIn(
            "leaf_wetness_duration_hours",
            results[0]["evidence"]["missing_inputs"],
        )
        self.assertEqual(
            results[0]["evidence"]["sources"],
            list(DOWNY_MILDEW_SOURCES),
        )
        self.assertEqual(RULE_SET_VERSION, "environmental-rules-v1")

    def test_unsupported_snake_gourd_anthracnose_is_not_inferred_from_cucurbit_source(self):
        results = evaluate_crop_environment(
            "Snake gourd",
            {
                "quality_status": "available",
                "temperature_c": 30,
                "relative_humidity_percent": 95,
                "rainfall_mm": 12,
            },
            class_names=["Snake_gourd__Anthracnose"],
        )

        self.assertEqual(results[0]["assessment_status"], "rule_unavailable")
        self.assertEqual(results[0]["risk_level"], "rule_unavailable")
        self.assertEqual(results[0]["evidence"]["sources"], [])

    def test_stale_weather_does_not_produce_a_low_or_favorable_status(self):
        results = evaluate_crop_environment(
            "Bitter gourd",
            {
                "quality_status": "stale",
                "temperature_c": 15.6,
                "relative_humidity_percent": 90,
                "rainfall_mm": 1.2,
            },
            class_names=["Bitter_gourd__Downy_Mildew"],
        )

        self.assertEqual(results[0]["assessment_status"], "insufficient_data")
        self.assertEqual(results[0]["risk_level"], "insufficient_data")
        self.assertIn(
            "weather_data_stale",
            results[0]["evidence"]["missing_inputs"],
        )

    def test_missing_weather_value_is_not_treated_as_zero(self):
        results = evaluate_crop_environment(
            "Bitter gourd",
            {
                "quality_status": "partial",
                "temperature_c": 15.6,
                "relative_humidity_percent": 90,
                "rainfall_mm": None,
            },
            class_names=["Bitter_gourd__Downy_Mildew"],
        )

        self.assertEqual(results[0]["assessment_status"], "insufficient_data")
        self.assertIn("rainfall_mm", results[0]["evidence"]["missing_inputs"])

    def test_unknown_crop_returns_rule_unavailable(self):
        results = evaluate_crop_environment(
            "Unlisted crop",
            {"quality_status": "available"},
            class_names=[],
        )

        self.assertEqual(results[0]["assessment_status"], "rule_unavailable")


if __name__ == "__main__":
    unittest.main()
