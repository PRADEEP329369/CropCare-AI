from datetime import datetime, timezone


INSUFFICIENT_HISTORY_MESSAGE = (
    "Insufficient historical observations for comparison."
)
HISTORICAL_ANALYSIS_DISCLAIMER = (
    "This is a historical summary of recorded observations, not a diagnosis "
    "or a prediction of future disease progression."
)
PLANT_ASSOCIATION_CAVEAT = (
    "Scan assignments are mutable and no assignment audit trail is available. "
    "The plant association reflects the current assignment and cannot confirm "
    "which plant was scanned historically."
)


def _positive_id(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value > 0
    )


def _normalize_crop(value):
    if not isinstance(value, str):
        return ""
    return " ".join(value.replace("_", " ").casefold().split())


def _parse_timezone_aware_timestamp(value):
    if not isinstance(value, str) or not value.strip():
        return None
    timestamp = value.strip()
    if timestamp.endswith("Z"):
        timestamp = timestamp[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(timestamp)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed.astimezone(timezone.utc)


def _timestamp_status(value, parsed):
    if parsed is not None:
        return "timezone_aware"
    if value is None or value == "":
        return "missing"
    return "timezone_unknown_or_invalid"


def analyze_plant_history(record):
    """Summarize current plant-linked scans without inferring health outcomes."""
    if not isinstance(record, dict):
        raise ValueError("A plant health record is required.")

    plant = record.get("plant")
    if not isinstance(plant, dict) or not _positive_id(plant.get("id")):
        raise ValueError("The plant health record has no valid plant ID.")
    plant_id = plant["id"]
    plant_crop = _normalize_crop(plant.get("crop"))
    if not plant_crop:
        raise ValueError("The plant health record has no valid crop.")

    raw_scans = record.get("scans", [])
    raw_assessments = record.get("severity_assessments", [])
    if not isinstance(raw_scans, list) or not isinstance(raw_assessments, list):
        raise ValueError("Plant history records must be lists.")

    scans = []
    excluded_scans = []
    current_scan_ids = set()
    seen_scan_ids = set()
    sortable_scans = []

    for scan in raw_scans:
        if not isinstance(scan, dict) or not _positive_id(scan.get("id")):
            excluded_scans.append({
                "scan_id": scan.get("id") if isinstance(scan, dict) else None,
                "reason": "invalid_scan_record",
            })
            continue

        scan_id = scan["id"]
        if scan_id in seen_scan_ids:
            excluded_scans.append({
                "scan_id": scan_id,
                "reason": "duplicate_scan_record",
            })
            continue
        seen_scan_ids.add(scan_id)

        explicit_plant_id = scan.get("plant_id")
        if explicit_plant_id is not None and explicit_plant_id != plant_id:
            excluded_scans.append({
                "scan_id": scan_id,
                "reason": "scan_not_currently_assigned_to_plant",
            })
            continue
        if _normalize_crop(scan.get("crop")) != plant_crop:
            excluded_scans.append({
                "scan_id": scan_id,
                "reason": "scan_crop_does_not_match_plant",
            })
            continue

        timestamp = scan.get("recorded_at_utc")
        parsed_timestamp = _parse_timezone_aware_timestamp(timestamp)
        normalized_scan = {
            "id": scan_id,
            "crop": scan.get("crop"),
            "disease": scan.get("disease"),
            "model_confidence": scan.get("confidence"),
            "recorded_at_utc": (
                parsed_timestamp.isoformat()
                if parsed_timestamp is not None
                else timestamp
            ),
            "date_time": scan.get("date_time"),
            "timestamp_status": _timestamp_status(
                timestamp,
                parsed_timestamp,
            ),
            "association_status": "currently_assigned_crop_consistent",
        }
        scans.append(normalized_scan)
        current_scan_ids.add(scan_id)
        sortable_scans.append((normalized_scan, parsed_timestamp))

    all_timestamps_orderable = (
        len(sortable_scans) >= 2
        and all(timestamp is not None for _, timestamp in sortable_scans)
        and len({timestamp for _, timestamp in sortable_scans})
        == len(sortable_scans)
    )
    if all_timestamps_orderable:
        scans = [
            item
            for item, _ in sorted(
                sortable_scans,
                key=lambda pair: pair[1],
            )
        ]
        order_basis = "recorded_at_utc"
    else:
        order_basis = "database_record_order_timestamps_incomplete"

    category_changes = []
    comparable_scans = [
        scan
        for scan in scans
        if isinstance(scan["disease"], str) and scan["disease"].strip()
    ]
    history_available = (
        all_timestamps_orderable and len(comparable_scans) >= 2
    )
    if history_available:
        for earlier, later in zip(
            comparable_scans,
            comparable_scans[1:],
        ):
            earlier_category = earlier["disease"]
            later_category = later["disease"]
            if earlier_category != later_category:
                category_changes.append({
                    "change_type": "predicted_category_changed",
                    "from_scan_id": earlier["id"],
                    "from_category": earlier_category,
                    "to_scan_id": later["id"],
                    "to_category": later_category,
                    "from_timestamp_utc": earlier["recorded_at_utc"],
                    "to_timestamp_utc": later["recorded_at_utc"],
                })

    expert_severity_assessments = []
    excluded_assessments = []
    for assessment in raw_assessments:
        if not isinstance(assessment, dict):
            excluded_assessments.append({
                "assessment_id": None,
                "reason": "invalid_assessment_record",
            })
            continue

        assessment_id = assessment.get("id")
        scan_id = assessment.get("scan_id")
        if (
            assessment.get("plant_id") != plant_id
            or scan_id not in current_scan_ids
        ):
            excluded_assessments.append({
                "assessment_id": assessment_id,
                "reason": "assessment_scan_not_currently_linked_to_plant",
            })
            continue
        if (
            assessment.get("source") != "manual"
            or assessment.get("validation_status") != "expert_reviewed"
            or not isinstance(assessment.get("assessor"), str)
            or not assessment["assessor"].strip()
        ):
            excluded_assessments.append({
                "assessment_id": assessment_id,
                "reason": "assessment_not_expert_reviewed",
            })
            continue

        expert_severity_assessments.append({
            "id": assessment_id,
            "scan_id": scan_id,
            "severity": assessment.get("severity"),
            "assessor": assessment["assessor"],
            "method": assessment.get("method"),
            "assessed_at_utc": assessment.get("assessed_at_utc"),
            "timestamp_status": _timestamp_status(
                assessment.get("assessed_at_utc"),
                _parse_timezone_aware_timestamp(
                    assessment.get("assessed_at_utc")
                ),
            ),
            "validation_status": assessment["validation_status"],
        })

    if history_available:
        history_status = "historical_comparison_available"
        message = (
            "Predicted category changes are descriptive model outputs, "
            "not evidence of improvement or worsening."
        )
    else:
        history_status = "insufficient_history"
        message = INSUFFICIENT_HISTORY_MESSAGE

    return {
        "plant_id": plant_id,
        "history_status": history_status,
        "message": message,
        "analysis_scope": "historical_observations_only",
        "disclaimer": HISTORICAL_ANALYSIS_DISCLAIMER,
        "plant_association_caveat": PLANT_ASSOCIATION_CAVEAT,
        "order_basis": order_basis,
        "scans": scans,
        "excluded_scans": excluded_scans,
        "category_changes": category_changes,
        "expert_severity_assessments": expert_severity_assessments,
        "excluded_severity_assessments": excluded_assessments,
        "forecast": None,
    }
