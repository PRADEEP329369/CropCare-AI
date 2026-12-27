import math

from backend.environmental_risk import load_disease_labels


CONFIDENCE_THRESHOLD = 60.0
CATALOG_VERSION = "treatment-recommendations-v1"
CATALOG_REVIEW_STATUS = "reviewed_empty"
UNAVAILABLE_MESSAGE = "No verified recommendation available"
NOT_APPLICABLE_HEALTHY_MESSAGE = (
    "Recommendations are not generated for healthy predictions."
)
LOW_CONFIDENCE_MESSAGE = (
    "Recommendations are not generated for low-confidence predictions."
)
DIAGNOSIS_DISCLAIMER = "An AI prediction is not a confirmed diagnosis."
RECOMMENDATION_CATEGORIES = (
    "prevention",
    "cultural_practice",
    "monitoring",
    "treatment",
)

# Entries require exact class-name crop and disease components. No entries are
# included until their crop-specific evidence has been reviewed and approved.
RECOMMENDATION_CATALOG = {}


def _confidence_value(confidence):
    if isinstance(confidence, bool):
        raise ValueError("Prediction confidence must be a number from 0 to 100.")
    if isinstance(confidence, str):
        confidence = confidence.strip()
        if confidence.endswith("%"):
            confidence = confidence[:-1].strip()
    try:
        value = float(confidence)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(
            "Prediction confidence must be a number from 0 to 100."
        ) from error
    if not math.isfinite(value) or not 0 <= value <= 100:
        raise ValueError("Prediction confidence must be a number from 0 to 100.")
    return value


def _result(status, message, recommendations=()):
    return {
        "status": status,
        "message": message,
        "disclaimer": DIAGNOSIS_DISCLAIMER,
        "catalog_version": CATALOG_VERSION,
        "recommendations": list(recommendations),
    }


def _validate_recommendation(recommendation):
    if not isinstance(recommendation, dict):
        raise ValueError("The recommendation catalog contains an invalid entry.")
    if (
        recommendation.get("review_status") != "approved"
        or not isinstance(recommendation.get("reviewed_by"), str)
        or not recommendation["reviewed_by"].strip()
        or not isinstance(recommendation.get("reviewed_at_utc"), str)
        or not recommendation["reviewed_at_utc"].strip()
    ):
        raise ValueError("Every recommendation must have explicit review metadata.")
    if recommendation.get("category") not in RECOMMENDATION_CATEGORIES:
        raise ValueError("The recommendation catalog contains an invalid category.")
    if (
        not isinstance(recommendation.get("content"), str)
        or not recommendation["content"].strip()
    ):
        raise ValueError("Every recommendation must contain reviewed text.")
    sources = recommendation.get("sources")
    if not isinstance(sources, list) or not sources:
        raise ValueError("Every recommendation must have a source citation.")
    for source in sources:
        if (
            not isinstance(source, dict)
            or not isinstance(source.get("title"), str)
            or not source["title"].strip()
            or not isinstance(source.get("organization"), str)
            or not source["organization"].strip()
            or not isinstance(source.get("url"), str)
            or not source["url"].startswith("https://")
            or not isinstance(source.get("evidence"), str)
            or not source["evidence"].strip()
        ):
            raise ValueError("Every recommendation must have a complete citation.")


def evaluate_recommendations(crop, disease, confidence):
    """Return only exact, reviewed crop/model-label matches."""
    confidence_value = _confidence_value(confidence)
    if confidence_value < CONFIDENCE_THRESHOLD:
        return _result("not_applicable", LOW_CONFIDENCE_MESSAGE)

    class_match = None
    for class_label in load_disease_labels():
        crop_label, disease_label = class_label.split("__", 1)
        if (
            crop == crop_label.replace("_", " ")
            and disease == disease_label.replace("_", " ")
        ):
            class_match = (crop_label, disease_label)
            break

    if class_match is None:
        return _result("unavailable", UNAVAILABLE_MESSAGE)

    _crop_label, disease_label = class_match
    if "healthy" in disease_label.casefold() or "healty" in disease_label.casefold():
        return _result("not_applicable", NOT_APPLICABLE_HEALTHY_MESSAGE)

    recommendations = RECOMMENDATION_CATALOG.get(class_match)
    if not recommendations:
        return _result("unavailable", UNAVAILABLE_MESSAGE)

    for recommendation in recommendations:
        _validate_recommendation(recommendation)

    return _result("available", "", recommendations)
