"""Read-only summaries for the CropCare outbreak-intelligence research demo."""

from collections import Counter
from datetime import datetime, timezone
import json
import math
from pathlib import Path

from backend.treatment_recommendations import CONFIDENCE_THRESHOLD


SUMMARY_VERSION = "crop-disease-observation-summary-v1"
INSUFFICIENT_DATA_MESSAGE = (
    "Insufficient geographic and temporal data for outbreak analysis"
)
REAL_DATA_DISCLAIMER = (
    "AI-predicted observations only—not confirmed disease cases, prevalence, "
    "or outbreaks."
)
NO_DETECTION_DISCLAIMER = (
    "This research demonstration does not detect or predict outbreaks."
)
CLASS_NAMES_PATH = (
    Path(__file__).resolve().parent.parent / "models" / "class_names.json"
)


def load_model_class_names():
    with CLASS_NAMES_PATH.open(encoding="utf-8") as class_names_file:
        class_names = json.load(class_names_file)
    if not isinstance(class_names, list) or not all(
        isinstance(label, str) and label.count("__") == 1
        for label in class_names
    ):
        raise ValueError(
            "Model class labels must use the expected crop__class format."
        )
    return class_names


def _class_lookup(class_names):
    lookup = {}
    for label in class_names:
        crop_label, _, disease_label = label.partition("__")
        stored_pair = (
            crop_label.replace("_", " "),
            disease_label.replace("_", " "),
        )
        if stored_pair in lookup:
            raise ValueError("Model class labels contain an ambiguous crop/class pair.")
        lookup[stored_pair] = (crop_label, disease_label, label)
    return lookup


def _parse_confidence(value):
    if isinstance(value, bool) or value is None:
        return None
    try:
        confidence = float(str(value).strip().removesuffix("%").strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(confidence) or not 0 <= confidence <= 100:
        return None
    return confidence


def _parse_aware_timestamp(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        timestamp = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        return None
    return timestamp.astimezone(timezone.utc)


def _classification_type(disease_label):
    normalized = disease_label.casefold()
    if normalized.startswith(("healthy", "healty")):
        return "healthy_prediction"
    if normalized == "caterpillars":
        return "pest_prediction"
    return "other_model_class"


def _aggregate_predictions(records, class_names):
    class_lookup = _class_lookup(class_names)
    groups = Counter()
    daily_counts = Counter()
    area_counts = Counter()
    low_confidence_count = 0
    invalid_confidence_count = 0
    unmapped_class_count = 0
    missing_timestamp_count = 0
    invalid_timestamp_count = 0
    timezone_aware_timestamp_count = 0
    included_timezone_aware_timestamp_count = 0
    stored_scan_count = 0
    included_count = 0
    geographic_observation_count = 0

    for record in records:
        stored_scan_count += 1
        timestamp = _parse_aware_timestamp(record.get("recorded_at_utc"))
        if timestamp is None:
            raw_timestamp = record.get("recorded_at_utc")
            if raw_timestamp is None or not str(raw_timestamp).strip():
                missing_timestamp_count += 1
            else:
                invalid_timestamp_count += 1
        else:
            timezone_aware_timestamp_count += 1

        confidence = _parse_confidence(record.get("confidence"))
        if confidence is None:
            invalid_confidence_count += 1
            continue
        if confidence < CONFIDENCE_THRESHOLD:
            low_confidence_count += 1
            continue

        crop_label = record.get("crop")
        disease_label = record.get("disease")
        mapped_class = class_lookup.get((crop_label, disease_label))
        if mapped_class is None:
            unmapped_class_count += 1
            continue

        exact_crop, exact_disease, model_class_label = mapped_class
        classification_type = _classification_type(exact_disease)
        groups[(exact_crop, model_class_label, classification_type)] += 1
        included_count += 1

        if timestamp is not None:
            included_timezone_aware_timestamp_count += 1
            daily_counts[
                (timestamp.date().isoformat(), exact_crop, model_class_label)
            ] += 1

        area = record.get("synthetic_area")
        if area:
            area_counts[(str(area), exact_crop, model_class_label)] += 1
            geographic_observation_count += 1

    observation_groups = [
        {
            "crop": crop,
            "model_class_label": model_class_label,
            "classification_type": classification_type,
            "count": count,
        }
        for (crop, model_class_label, classification_type), count
        in sorted(groups.items())
    ]
    return {
        "observation_groups": observation_groups,
        "daily_observation_counts": [
            {
                "date_utc": day,
                "crop": crop,
                "model_class_label": label,
                "count": count,
            }
            for (day, crop, label), count in sorted(daily_counts.items())
        ],
        "synthetic_area_groups": [
            {
                "synthetic_area": area,
                "crop": crop,
                "model_class_label": label,
                "count": count,
            }
            for (area, crop, label), count in sorted(area_counts.items())
        ],
        "coverage": {
            "stored_scan_count": stored_scan_count,
            "included_ai_prediction_count": included_count,
            "minimum_model_confidence_percent": CONFIDENCE_THRESHOLD,
            "excluded_low_confidence_count": low_confidence_count,
            "excluded_invalid_confidence_count": invalid_confidence_count,
            "excluded_unmapped_class_count": unmapped_class_count,
            "timezone_aware_timestamp_count": timezone_aware_timestamp_count,
            "included_timezone_aware_timestamp_count": (
                included_timezone_aware_timestamp_count
            ),
            "missing_timestamp_count": missing_timestamp_count,
            "invalid_or_timezone_naive_timestamp_count": (
                invalid_timestamp_count
            ),
            "geographic_observation_count": geographic_observation_count,
            "geographic_data_status": (
                "synthetic_only" if area_counts else "not_collected"
            ),
        },
    }


def build_real_observation_summary(records, class_names=None):
    """Summarize stored AI predictions without using location or writing data."""
    if class_names is None:
        class_names = load_model_class_names()
    summary = _aggregate_predictions(records, class_names)
    # Real disease-surveillance locations are not collected. Weather locations
    # are intentionally excluded and cannot satisfy this coverage requirement.
    summary["coverage"]["geographic_observation_count"] = 0
    summary["coverage"]["geographic_data_status"] = "not_collected"
    summary["daily_observation_counts"] = []
    summary.pop("synthetic_area_groups")
    summary.update(
        {
            "summary_version": SUMMARY_VERSION,
            "dataset_kind": "real_ai_predictions",
            "is_synthetic": False,
            "disclaimer": REAL_DATA_DISCLAIMER,
            "analysis_status": "insufficient_data",
            "sufficiency_message": INSUFFICIENT_DATA_MESSAGE,
            "outbreak_detection": "not_implemented",
            "limitations": NO_DETECTION_DISCLAIMER,
        }
    )
    return summary


def build_synthetic_demo_summary(records, class_names=None):
    """Summarize isolated illustrative records; never persists or loads scans."""
    if class_names is None:
        class_names = load_model_class_names()
    records = list(records)
    if any(not record.get("synthetic_area") for record in records):
        raise ValueError(
            "Every synthetic demonstration record needs a synthetic area."
        )
    summary = _aggregate_predictions(records, class_names)
    summary.update(
        {
            "summary_version": SUMMARY_VERSION,
            "dataset_kind": "synthetic_demonstration",
            "is_synthetic": True,
            "synthetic_label": "SYNTHETIC DEMONSTRATION – NOT REAL DATA",
            "disclaimer": REAL_DATA_DISCLAIMER,
            "analysis_status": "synthetic_demonstration_only",
            "sufficiency_message": (
                "Synthetic groupings illustrate data display only; they are not "
                "evidence of real disease activity."
            ),
            "outbreak_detection": "not_implemented",
            "limitations": NO_DETECTION_DISCLAIMER,
        }
    )
    summary["coverage"]["geographic_data_status"] = "synthetic_only"
    return summary
