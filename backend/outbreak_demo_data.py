"""Synthetic-only outbreak dashboard data, isolated from the real database."""

from backend.outbreak_intelligence import build_synthetic_demo_summary


SYNTHETIC_OUTBREAK_OBSERVATIONS = (
    {
        "crop": "Brinjal",
        "disease": "Early blight",
        "confidence": "82.30%",
        "recorded_at_utc": "2025-04-01T10:00:00+00:00",
        "synthetic_area": "Illustrative area A",
    },
    {
        "crop": "Brinjal",
        "disease": "Early blight",
        "confidence": "78.00%",
        "recorded_at_utc": "2025-04-02T10:00:00+00:00",
        "synthetic_area": "Illustrative area A",
    },
    {
        "crop": "Brinjal",
        "disease": "Healthy leaf",
        "confidence": "91.00%",
        "recorded_at_utc": "2025-04-02T12:00:00+00:00",
        "synthetic_area": "Illustrative area B",
    },
    {
        "crop": "Mung bean",
        "disease": "caterpillars",
        "confidence": "74.00%",
        "recorded_at_utc": "2025-04-03T08:00:00+00:00",
        "synthetic_area": "Illustrative area B",
    },
    {
        "crop": "Sesame",
        "disease": "caterpillars",
        "confidence": "80.00%",
        "recorded_at_utc": "2025-04-04T09:00:00+00:00",
        "synthetic_area": "Illustrative area A",
    },
    {
        "crop": "Bitter gourd",
        "disease": "Healthy leaf",
        "confidence": "93.00%",
        "recorded_at_utc": "2025-04-04T11:00:00+00:00",
        "synthetic_area": "Illustrative area A",
    },
)


def get_synthetic_demo_summary():
    return build_synthetic_demo_summary(SYNTHETIC_OUTBREAK_OBSERVATIONS)
