import json
import re
from pathlib import Path


RULE_SET_VERSION = "environmental-rules-v1"
CLASS_NAMES_PATH = (
    Path(__file__).resolve().parent.parent / "models" / "class_names.json"
)

DOWNY_MILDEW_SOURCES = (
    {
        "title": "Cucurbit Downy Mildew",
        "url": "https://content.ces.ncsu.edu/cucurbit-downy-mildew",
        "evidence": (
            "NC State describes high humidity and 6-12 hours of moisture, "
            "often from dew, rain or irrigation, and cool temperatures around "
            "60 F as favorable conditions."
        ),
    },
    {
        "title": (
            "First Report of Pseudoperonospora cubensis Causing Downy Mildew "
            "on Momordica balsamina and M. charantia in North Carolina"
        ),
        "url": "https://doi.org/10.1094/PDIS-03-14-0305-PDN",
        "evidence": (
            "This report documents Pseudoperonospora cubensis on "
            "Momordica charantia (bitter gourd), verifying host applicability."
        ),
    },
)

_RULES = {
    ("bitter gourd", "downy mildew"): {
        "sources": DOWNY_MILDEW_SOURCES,
        "required_unavailable_measurement": "leaf_wetness_duration_hours",
    },
}


def normalize_name(value):
    return re.sub(r"[^a-z0-9]+", " ", str(value).lower()).strip()


def load_disease_labels(path=CLASS_NAMES_PATH):
    with path.open(encoding="utf-8") as class_file:
        labels = json.load(class_file)
    if not isinstance(labels, list) or any(
        not isinstance(label, str) or "__" not in label for label in labels
    ):
        raise ValueError("The disease class-label file is invalid.")
    return labels


def _source_records(rule):
    return [dict(source) for source in rule["sources"]]


def _format_weather_value(value, unit):
    if value is None:
        return None
    return {"value": value, "unit": unit}


def evaluate_crop_environment(crop, observation, class_names=None):
    """Evaluate the crop's class labels without using any prediction result."""
    if class_names is None:
        class_names = load_disease_labels()
    normalized_crop = normalize_name(crop)
    assessment_values = []

    for label in class_names:
        crop_label, disease_label = label.split("__", 1)
        if normalize_name(crop_label) != normalized_crop:
            continue
        disease = disease_label.replace("_", " ")
        normalized_disease = normalize_name(disease)
        if "healthy" in normalized_disease or "healty" in normalized_disease:
            continue

        rule = _RULES.get((normalized_crop, normalized_disease))
        if rule is None:
            assessment_values.append({
                "disease": disease,
                "assessment_status": "rule_unavailable",
                "risk_level": "rule_unavailable",
                "evidence": {
                    "reason": (
                        "No sufficiently supported crop-specific "
                        "environmental rule is available."
                    ),
                    "factors": [],
                    "sources": [],
                },
            })
            continue

        quality_status = observation["quality_status"]
        missing = [
            field
            for field in (
                "temperature_c",
                "relative_humidity_percent",
                "rainfall_mm",
            )
            if observation.get(field) is None
        ]
        if quality_status != "available":
            missing.append(f"weather_data_{quality_status}")
        missing.append(rule["required_unavailable_measurement"])

        assessment_values.append({
            "disease": disease,
            "assessment_status": "insufficient_data",
            "risk_level": "insufficient_data",
            "evidence": {
                "reason": (
                    "The documented host and favorable conditions are "
                    "known, but current weather values do not measure the "
                    "required infection-window leaf-wetness duration. "
                    "No risk category can be assigned."
                ),
                "missing_inputs": missing,
                "factors": [
                    {
                        "name": "Temperature",
                        "observed": _format_weather_value(
                            observation.get("temperature_c"),
                            "degC",
                        ),
                        "source_basis": (
                            "Cool temperatures around 60 F are described "
                            "as favorable; a single current value does not "
                            "establish an infection-window condition."
                        ),
                    },
                    {
                        "name": "Humidity and moisture duration",
                        "observed_relative_humidity": _format_weather_value(
                            observation.get("relative_humidity_percent"),
                            "percent",
                        ),
                        "observed_rainfall": _format_weather_value(
                            observation.get("rainfall_mm"),
                            "mm",
                        ),
                        "source_basis": (
                            "The sources describe high humidity and 6-12 "
                            "hours of moisture. These weather-model fields "
                            "do not establish leaf wetness duration."
                        ),
                    },
                ],
                "sources": _source_records(rule),
            },
        })

    if not assessment_values:
        assessment_values.append({
            "disease": "Crop-specific environmental rules",
            "assessment_status": "rule_unavailable",
            "risk_level": "rule_unavailable",
            "evidence": {
                "reason": (
                    "No supported disease classes are available for this "
                    "crop profile."
                ),
                "factors": [],
                "sources": [],
            },
        })
    return assessment_values
