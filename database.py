
from contextlib import closing
import json
import math
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from database_migrations import CURRENT_SCHEMA_VERSION


def get_database_path():
    return Path(os.environ.get("CROPCARE_DB_PATH", "cropcare.db"))


def get_connection():
    connection = sqlite3.connect(get_database_path())
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def ensure_schema_current():
    database_path = get_database_path()
    if not database_path.is_file():
        raise FileNotFoundError(
            f"Database not found: {database_path}. "
            "Create or select a database, then run the explicit migration."
        )

    database_uri = database_path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(database_uri, uri=True)) as connection:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    if version != CURRENT_SCHEMA_VERSION:
        raise RuntimeError(
            f"Database schema version {version} is not current "
            f"(expected {CURRENT_SCHEMA_VERSION}). Run "
            f"`python -m database_migrations --database \"{database_path}\"`."
        )

    required_tables = {
        "plants",
        "prediction_history",
        "schema_migrations",
        "severity_assessments",
        "environmental_observations",
        "environmental_risk_assessments",
        "environmental_risk_observation_links",
        "recommendation_records",
        "treatment_records",
    }
    missing_tables = required_tables - tables
    if missing_tables:
        raise RuntimeError(
            "Database schema is incomplete; missing tables: "
            + ", ".join(sorted(missing_tables))
        )


def _utc_now():
    return datetime.now(timezone.utc).isoformat()


def create_manual_severity_assessment(
    plant_id,
    scan_id,
    severity,
    assessor,
):
    allowed_severities = {
        "mild",
        "moderate",
        "severe",
        "not_assessable",
    }
    if not isinstance(severity, str) or severity not in allowed_severities:
        raise ValueError("Unsupported manual severity value.")
    if (
        isinstance(plant_id, bool)
        or not isinstance(plant_id, int)
        or plant_id < 1
        or isinstance(scan_id, bool)
        or not isinstance(scan_id, int)
        or scan_id < 1
    ):
        raise ValueError("Plant and scan IDs must be positive integers.")

    assessor = assessor.strip() if isinstance(assessor, str) else ""
    if not assessor or len(assessor) > 200:
        raise ValueError("A valid assessor ID is required.")

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        scan = connection.execute(
            """
            SELECT id
            FROM prediction_history
            WHERE id = ? AND plant_id = ?
            """,
            (scan_id, plant_id),
        ).fetchone()
        if scan is None:
            connection.rollback()
            return None

        cursor = connection.execute(
            """
            INSERT INTO severity_assessments (
                plant_id, scan_id, severity, affected_area_percent,
                source, assessor, method, model_version,
                validation_status, assessed_at_utc
            )
            VALUES (?, ?, ?, NULL, 'manual', ?, 'expert_visual_review',
                    NULL, 'expert_reviewed', ?)
            """,
            (
                plant_id,
                scan_id,
                severity,
                assessor,
                _utc_now(),
            ),
        )
        assessment_id = cursor.lastrowid
        connection.commit()
        return assessment_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


# Save prediction
def save_prediction(crop, disease, confidence):

    connection = get_connection()
    cursor = connection.cursor()

    date_time = datetime.now().strftime(
        "%d-%m-%Y %I:%M:%S %p"
    )
    recorded_at_utc = _utc_now()

    cursor.execute("""
        INSERT INTO prediction_history
        (date_time, crop, disease, confidence, recorded_at_utc)
        VALUES (?, ?, ?, ?, ?)
    """, (date_time, crop, disease, confidence, recorded_at_utc))

    connection.commit()
    connection.close()


# Retrieve prediction history


def get_history():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, date_time, crop, disease, confidence, plant_id
        FROM prediction_history
        ORDER BY id DESC
    """)

    records = cursor.fetchall()
    connection.close()

    return records


def get_outbreak_scan_records():
    """Read only aggregate inputs, without exposing scan or plant identifiers."""
    connection = get_connection()
    try:
        rows = connection.execute("""
            SELECT crop, disease, confidence, recorded_at_utc
            FROM prediction_history
            ORDER BY id
        """).fetchall()
    finally:
        connection.close()

    return [
        {
            "crop": crop,
            "disease": disease,
            "confidence": confidence,
            "recorded_at_utc": recorded_at_utc,
        }
        for crop, disease, confidence, recorded_at_utc in rows
    ]




# Clear prediction history
def clear_history():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("DELETE FROM prediction_history")

    connection.commit()
    connection.close()


# Create a new plant profile
def create_plant(plant_name, crop):

    connection = get_connection()
    cursor = connection.cursor()

    created_at = datetime.now().strftime(
        "%d-%m-%Y %I:%M:%S %p"
    )
    created_at_utc = _utc_now()

    cursor.execute("""
        INSERT INTO plants (plant_name, crop, created_at, created_at_utc)
        VALUES (?, ?, ?, ?)
    """, (plant_name, crop, created_at, created_at_utc))

    plant_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return plant_id


# Get all plant profiles
def get_plants():

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, plant_name, crop, created_at
        FROM plants
        ORDER BY id DESC
    """)

    plants = cursor.fetchall()
    connection.close()

    return plants


# Delete a plant profile safely
def delete_plant(plant_id):

    connection = get_connection()
    cursor = connection.cursor()

    try:
        # Check whether the plant exists
        cursor.execute("""
            SELECT id FROM plants
            WHERE id = ?
        """, (plant_id,))

        plant = cursor.fetchone()

        if plant is None:
            return False

        # Unassign scans without deleting prediction history
        cursor.execute("""
            UPDATE prediction_history
            SET plant_id = NULL
            WHERE plant_id = ?
        """, (plant_id,))

        cursor.execute("""
            UPDATE environmental_observations
            SET location_cell = NULL, location_precision = NULL
            WHERE plant_id = ?
        """, (plant_id,))

        # Delete only the selected plant profile
        cursor.execute("""
            DELETE FROM plants
            WHERE id = ?
        """, (plant_id,))

        connection.commit()

        return True

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# Assign a scan to a plant
def assign_scan_to_plant(scan_id, plant_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        UPDATE prediction_history
        SET plant_id = ?
        WHERE id = ?
    """, (plant_id, scan_id))

    updated = cursor.rowcount

    connection.commit()
    connection.close()

    return updated > 0


# Get timeline for one plant
def get_plant_timeline(plant_id):

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, date_time, crop, disease, confidence
        FROM prediction_history
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))

    records = cursor.fetchall()
    connection.close()

    return records


def _query_severity_assessments(cursor, plant_id):
    cursor.execute(
        """
        SELECT id, plant_id, scan_id, severity, affected_area_percent,
               source, assessor, method, model_version, validation_status,
               assessed_at_utc
        FROM severity_assessments
        WHERE plant_id = ?
        ORDER BY id ASC
        """,
        (plant_id,),
    )
    fields = (
        "id",
        "plant_id",
        "scan_id",
        "severity",
        "affected_area_percent",
        "source",
        "assessor",
        "method",
        "model_version",
        "validation_status",
        "assessed_at_utc",
    )
    return [dict(zip(fields, row)) for row in cursor.fetchall()]


def get_severity_assessments(plant_id):
    if isinstance(plant_id, bool) or not isinstance(plant_id, int) or plant_id < 1:
        raise ValueError("Plant ID must be a positive integer.")

    connection = get_connection()
    try:
        return _query_severity_assessments(connection.cursor(), plant_id)
    finally:
        connection.close()


def get_plant_health_record(plant_id):
    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute("""
        SELECT id, plant_name, crop, created_at, created_at_utc
        FROM plants
        WHERE id = ?
    """, (plant_id,))
    plant_row = cursor.fetchone()

    if plant_row is None:
        connection.close()
        return None

    plant = dict(zip(
        ("id", "plant_name", "crop", "created_at", "created_at_utc"),
        plant_row
    ))

    cursor.execute("""
        SELECT id, date_time, crop, disease, confidence, recorded_at_utc
        FROM prediction_history
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))
    scans = [
        dict(zip(
            ("id", "date_time", "crop", "disease", "confidence", "recorded_at_utc"),
            row
        ))
        for row in cursor.fetchall()
    ]

    severity_assessments = _query_severity_assessments(cursor, plant_id)

    cursor.execute("""
        SELECT id, scan_id, observed_at_utc, temperature_c,
               relative_humidity_percent, rainfall_mm, source,
               source_record_id, created_at_utc, data_kind,
               quality_status, valid_at_utc, location_precision
        FROM environmental_observations
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))
    environmental_observations = [
        dict(zip(
            (
                "id", "scan_id", "observed_at_utc", "temperature_c",
                "relative_humidity_percent", "rainfall_mm", "source",
                "source_record_id", "created_at_utc", "data_kind",
                "quality_status", "valid_at_utc", "location_precision"
            ),
            row
        ))
        for row in cursor.fetchall()
    ]

    cursor.execute("""
        SELECT id, scan_id, disease, risk_level, rule_set_version,
               evidence_json, assessed_at_utc, assessment_status
        FROM environmental_risk_assessments
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))
    environmental_risks = [
        dict(zip(
            (
                "id", "scan_id", "disease", "risk_level",
                "rule_set_version", "evidence_json", "assessed_at_utc",
                "assessment_status"
            ),
            row
        ))
        for row in cursor.fetchall()
    ]
    risk_ids = [assessment["id"] for assessment in environmental_risks]
    if risk_ids:
        placeholders = ",".join("?" for _ in risk_ids)
        cursor.execute(
            f"""
            SELECT assessment_id, observation_id
            FROM environmental_risk_observation_links
            WHERE assessment_id IN ({placeholders})
            ORDER BY assessment_id, observation_id
            """,
            risk_ids,
        )
        linked_observations = {}
        for assessment_id, observation_id in cursor.fetchall():
            linked_observations.setdefault(assessment_id, []).append(
                observation_id
            )
        for assessment in environmental_risks:
            assessment["observation_ids"] = linked_observations.get(
                assessment["id"], []
            )

    cursor.execute("""
        SELECT id, scan_id, category, content, sources_json,
               rule_set_version, created_at_utc
        FROM recommendation_records
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))
    recommendations = [
        dict(zip(
            (
                "id", "scan_id", "category", "content", "sources_json",
                "rule_set_version", "created_at_utc"
            ),
            row
        ))
        for row in cursor.fetchall()
    ]

    cursor.execute("""
        SELECT id, scan_id, treatment_name, details, applied_at_utc,
               follow_up_at_utc, outcome, source, created_at_utc
        FROM treatment_records
        WHERE plant_id = ?
        ORDER BY id ASC
    """, (plant_id,))
    treatments = [
        dict(zip(
            (
                "id", "scan_id", "treatment_name", "details",
                "applied_at_utc", "follow_up_at_utc", "outcome",
                "source", "created_at_utc"
            ),
            row
        ))
        for row in cursor.fetchall()
    ]

    connection.close()
    return {
        "plant": plant,
        "scans": scans,
        "severity_assessments": severity_assessments,
        "environmental_observations": environmental_observations,
        "environmental_risk_assessments": environmental_risks,
        "recommendations": recommendations,
        "treatments": treatments,
    }


def create_treatment_record(
    plant_id,
    treatment_name,
    details,
    applied_at_utc=None,
    follow_up_at_utc=None,
    outcome=None,
    source=None,
    scan_id=None,
):
    if (
        isinstance(plant_id, bool)
        or not isinstance(plant_id, int)
        or plant_id < 1
        or (
            scan_id is not None
            and (
                isinstance(scan_id, bool)
                or not isinstance(scan_id, int)
                or scan_id < 1
            )
        )
    ):
        raise ValueError("Plant and scan IDs must be positive integers.")

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        plant = connection.execute(
            "SELECT 1 FROM plants WHERE id = ?",
            (plant_id,),
        ).fetchone()
        if plant is None:
            connection.rollback()
            return None

        if scan_id is not None:
            scan = connection.execute(
                """
                SELECT 1
                FROM prediction_history
                WHERE id = ? AND plant_id = ?
                """,
                (scan_id, plant_id),
            ).fetchone()
            if scan is None:
                connection.rollback()
                return None

        cursor = connection.execute(
            """
            INSERT INTO treatment_records (
                plant_id, scan_id, treatment_name, details, applied_at_utc,
                follow_up_at_utc, outcome, source, created_at_utc
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                plant_id,
                scan_id,
                treatment_name,
                details,
                applied_at_utc or _utc_now(),
                follow_up_at_utc,
                outcome,
                source,
                _utc_now(),
            ),
        )
        record_id = cursor.lastrowid
        connection.commit()
        return record_id
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def create_recommendation_records(
    plant_id,
    scan_id,
    catalog_version,
    recommendations,
):
    if (
        isinstance(plant_id, bool)
        or not isinstance(plant_id, int)
        or plant_id < 1
        or isinstance(scan_id, bool)
        or not isinstance(scan_id, int)
        or scan_id < 1
    ):
        raise ValueError("Plant and scan IDs must be positive integers.")
    if not isinstance(catalog_version, str) or not catalog_version.strip():
        raise ValueError("A recommendation catalog version is required.")
    if not isinstance(recommendations, list) or not recommendations:
        raise ValueError("At least one verified recommendation is required.")
    for recommendation in recommendations:
        if (
            not isinstance(recommendation, dict)
            or recommendation.get("category")
            not in {
                "prevention",
                "cultural_practice",
                "monitoring",
                "treatment",
            }
            or not isinstance(recommendation.get("content"), str)
            or not recommendation["content"].strip()
            or recommendation.get("review_status") != "approved"
            or not isinstance(recommendation.get("reviewed_by"), str)
            or not recommendation["reviewed_by"].strip()
            or not isinstance(recommendation.get("reviewed_at_utc"), str)
            or not recommendation["reviewed_at_utc"].strip()
            or not isinstance(recommendation.get("sources"), list)
            or not recommendation["sources"]
        ):
            raise ValueError("Recommendation snapshot is invalid.")
        for source in recommendation["sources"]:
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
                raise ValueError("Recommendation citation is invalid.")

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        scan = connection.execute(
            """
            SELECT 1
            FROM prediction_history
            WHERE id = ? AND plant_id = ?
            """,
            (scan_id, plant_id),
        ).fetchone()
        if scan is None:
            connection.rollback()
            return None

        existing = connection.execute(
            """
            SELECT id, category, content, sources_json, rule_set_version,
                   created_at_utc
            FROM recommendation_records
            WHERE plant_id = ? AND scan_id = ? AND rule_set_version = ?
            ORDER BY id ASC
            """,
            (plant_id, scan_id, catalog_version),
        ).fetchall()
        if existing:
            connection.commit()
            return [
                {
                    "id": row[0],
                    "category": row[1],
                    "content": row[2],
                    "sources_json": row[3],
                    "rule_set_version": row[4],
                    "created_at_utc": row[5],
                }
                for row in existing
            ]

        created_at = _utc_now()
        stored = []
        for recommendation in recommendations:
            sources_json = json.dumps(
                recommendation["sources"],
                ensure_ascii=True,
                sort_keys=True,
            )
            cursor = connection.execute(
                """
                INSERT INTO recommendation_records (
                    plant_id, scan_id, category, content, sources_json,
                    rule_set_version, created_at_utc
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plant_id,
                    scan_id,
                    recommendation["category"],
                    recommendation["content"],
                    sources_json,
                    catalog_version,
                    created_at,
                ),
            )
            stored.append({
                "id": cursor.lastrowid,
                "category": recommendation["category"],
                "content": recommendation["content"],
                "sources_json": sources_json,
                "rule_set_version": catalog_version,
                "created_at_utc": created_at,
            })

        connection.commit()
        return stored
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def record_environmental_analysis(
    plant_id,
    observation,
    assessments,
    rule_set_version,
    assessed_at_utc,
    location_cell,
    location_precision,
    scan_id=None,
):
    if (
        isinstance(plant_id, bool)
        or not isinstance(plant_id, int)
        or plant_id < 1
    ):
        raise ValueError("Plant ID must be a positive integer.")
    if scan_id is not None and (
        isinstance(scan_id, bool)
        or not isinstance(scan_id, int)
        or scan_id < 1
    ):
        raise ValueError("Scan ID must be a positive integer.")
    if not isinstance(assessments, list) or not assessments:
        raise ValueError("At least one environmental assessment is required.")
    if not isinstance(rule_set_version, str) or not rule_set_version.strip():
        raise ValueError("A rule-set version is required.")
    if not isinstance(assessed_at_utc, str) or not assessed_at_utc:
        raise ValueError("An assessment timestamp is required.")
    if location_cell is not None:
        if (
            not isinstance(location_cell, str)
            or len(location_cell) > 20
            or location_precision != "coarse_0.1_degree_grid"
        ):
            raise ValueError("Only coarse location cells may be stored.")
        try:
            latitude_text, longitude_text = location_cell.split(",", 1)
            latitude = float(latitude_text)
            longitude = float(longitude_text)
        except (TypeError, ValueError) as error:
            raise ValueError("Location must be a coarse latitude/longitude cell.") from error
        if (
            not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
            or round(latitude, 1) != latitude
            or round(longitude, 1) != longitude
        ):
            raise ValueError("Location must be a coarse latitude/longitude cell.")
    elif location_precision is not None:
        raise ValueError("Location precision requires a location cell.")

    allowed_data_kinds = {
        "model_estimate",
        "observed",
        "forecast",
        "reanalysis",
        "legacy_unknown",
    }
    allowed_quality_statuses = {
        "available",
        "partial",
        "stale",
        "legacy_unknown",
    }
    if (
        not isinstance(observation, dict)
        or observation.get("data_kind") not in allowed_data_kinds
        or observation.get("quality_status") not in allowed_quality_statuses
        or not isinstance(observation.get("source"), str)
        or not observation["source"].strip()
        or len(observation["source"]) > 100
        or not isinstance(observation.get("valid_at_utc"), str)
        or not observation["valid_at_utc"]
    ):
        raise ValueError("Environmental observation provenance is invalid.")
    try:
        valid_at = datetime.fromisoformat(
            observation["valid_at_utc"].replace("Z", "+00:00")
        )
    except ValueError as error:
        raise ValueError("Environmental observation timestamp is invalid.") from error
    if valid_at.tzinfo is None or valid_at.utcoffset() is None:
        raise ValueError("Environmental observation timestamp must include a timezone.")

    for key in (
        "temperature_c",
        "relative_humidity_percent",
        "rainfall_mm",
    ):
        value = observation.get(key)
        if value is not None:
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"Environmental {key} must be finite.")
            if key == "relative_humidity_percent" and not 0 <= value <= 100:
                raise ValueError("Relative humidity must be between 0 and 100.")
            if key == "rainfall_mm" and value < 0:
                raise ValueError("Rainfall cannot be negative.")

    for assessment in assessments:
        if (
            not isinstance(assessment, dict)
            or not isinstance(assessment.get("disease"), str)
            or not assessment["disease"].strip()
            or assessment.get("assessment_status")
            not in {"insufficient_data", "rule_unavailable", "evaluated"}
            or assessment.get("risk_level") != assessment["assessment_status"]
            or not isinstance(assessment.get("evidence"), dict)
        ):
            raise ValueError("Environmental risk assessment is invalid.")

    valid_at_utc = observation["valid_at_utc"]
    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        plant_exists = connection.execute(
            "SELECT 1 FROM plants WHERE id = ?",
            (plant_id,),
        ).fetchone()
        if plant_exists is None:
            connection.rollback()
            return None

        if scan_id is not None:
            scan = connection.execute(
                """
                SELECT 1
                FROM prediction_history
                WHERE id = ? AND plant_id = ?
                """,
                (scan_id, plant_id),
            ).fetchone()
            if scan is None:
                connection.rollback()
                return None

        observation_cursor = connection.execute(
            """
            INSERT INTO environmental_observations (
                plant_id, scan_id, observed_at_utc, temperature_c,
                relative_humidity_percent, rainfall_mm, source,
                source_record_id, created_at_utc, data_kind, quality_status,
                valid_at_utc, location_cell, location_precision
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)
            """,
            (
                plant_id,
                scan_id,
                valid_at_utc,
                observation.get("temperature_c"),
                observation.get("relative_humidity_percent"),
                observation.get("rainfall_mm"),
                observation["source"],
                _utc_now(),
                observation["data_kind"],
                observation["quality_status"],
                valid_at_utc,
                location_cell,
                location_precision,
            ),
        )
        observation_id = observation_cursor.lastrowid
        assessment_ids = []
        for assessment in assessments:
            assessment_cursor = connection.execute(
                """
                INSERT INTO environmental_risk_assessments (
                    plant_id, scan_id, disease, risk_level, rule_set_version,
                    evidence_json, assessed_at_utc, assessment_status
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    plant_id,
                    scan_id,
                    assessment["disease"],
                    assessment["risk_level"],
                    rule_set_version,
                    json.dumps(
                        assessment["evidence"],
                        ensure_ascii=True,
                        sort_keys=True,
                    ),
                    assessed_at_utc,
                    assessment["assessment_status"],
                ),
            )
            assessment_id = assessment_cursor.lastrowid
            connection.execute(
                """
                INSERT INTO environmental_risk_observation_links (
                    assessment_id, observation_id
                )
                VALUES (?, ?)
                """,
                (assessment_id, observation_id),
            )
            assessment_ids.append(assessment_id)
        connection.commit()
        return {
            "observation_id": observation_id,
            "assessment_ids": assessment_ids,
        }
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
