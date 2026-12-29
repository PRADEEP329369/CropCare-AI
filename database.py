
from contextlib import closing
import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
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
        "crop_care_tasks",
        "notification_states",
        "app_settings",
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


_CARE_TASK_TYPES = {
    "watering",
    "fertilizing",
    "pruning",
    "inspection",
    "disease_prevention",
    "other",
}


def _normalize_task_due_at(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A task due date and time are required.")
    try:
        due_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as error:
        raise ValueError("The task due date and time are invalid.") from error
    if due_at.tzinfo is None or due_at.utcoffset() is None:
        raise ValueError("The task due date and time must include a timezone.")
    return due_at.astimezone(timezone.utc).isoformat()


def _validate_care_task_fields(fields):
    normalized = {}
    if "title" in fields:
        title = fields["title"].strip() if isinstance(fields["title"], str) else ""
        if not title or len(title) > 120:
            raise ValueError("Task title must contain 1 to 120 characters.")
        normalized["title"] = title
    if "crop" in fields:
        crop = fields["crop"].strip() if isinstance(fields["crop"], str) else None
        if crop is None or len(crop) > 100:
            raise ValueError("Crop must be 100 characters or fewer.")
        normalized["crop"] = crop
    if "task_type" in fields:
        task_type = fields["task_type"]
        if task_type not in _CARE_TASK_TYPES:
            raise ValueError("Unsupported crop care task type.")
        normalized["task_type"] = task_type
    if "due_at_utc" in fields:
        normalized["due_at_utc"] = _normalize_task_due_at(fields["due_at_utc"])
    if "description" in fields:
        description = (
            fields["description"]
            if isinstance(fields["description"], str)
            else None
        )
        if description is None or len(description) > 2000:
            raise ValueError("Task description must be 2000 characters or fewer.")
        normalized["description"] = description.strip()
    if "completed" in fields:
        completed = fields["completed"]
        if not isinstance(completed, bool):
            raise ValueError("Task completion state must be true or false.")
        normalized["completed"] = int(completed)
    return normalized


def _care_task_from_row(row):
    if row is None:
        return None
    return {
        "id": row[0],
        "title": row[1],
        "crop": row[2],
        "task_type": row[3],
        "due_at_utc": row[4],
        "description": row[5],
        "completed": bool(row[6]),
        "created_at_utc": row[7],
        "updated_at_utc": row[8],
    }


def get_care_tasks():
    connection = get_connection()
    try:
        rows = connection.execute(
            """
            SELECT id, title, crop, task_type, due_at_utc, description,
                   completed, created_at_utc, updated_at_utc
            FROM crop_care_tasks
            ORDER BY due_at_utc, id
            """
        ).fetchall()
        return [_care_task_from_row(row) for row in rows]
    finally:
        connection.close()


def create_care_task(fields):
    normalized = _validate_care_task_fields(fields)
    required = {"title", "crop", "task_type", "due_at_utc", "description"}
    if not required.issubset(normalized):
        raise ValueError("Task title, crop, type, due date, and description are required.")

    now = _utc_now()
    connection = get_connection()
    try:
        cursor = connection.execute(
            """
            INSERT INTO crop_care_tasks (
                title, crop, task_type, due_at_utc, description,
                completed, created_at_utc, updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                normalized["title"],
                normalized["crop"],
                normalized["task_type"],
                normalized["due_at_utc"],
                normalized["description"],
                now,
                now,
            ),
        )
        row = connection.execute(
            """
            SELECT id, title, crop, task_type, due_at_utc, description,
                   completed, created_at_utc, updated_at_utc
            FROM crop_care_tasks WHERE id = ?
            """,
            (cursor.lastrowid,),
        ).fetchone()
        connection.commit()
        return _care_task_from_row(row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def update_care_task(task_id, fields):
    if isinstance(task_id, bool) or not isinstance(task_id, int) or task_id < 1:
        raise ValueError("Task ID must be a positive integer.")
    normalized = _validate_care_task_fields(fields)
    if not normalized:
        raise ValueError("At least one task field must be provided.")
    normalized["updated_at_utc"] = _utc_now()
    assignments = ", ".join(f"{column} = ?" for column in normalized)
    values = list(normalized.values()) + [task_id]

    connection = get_connection()
    try:
        cursor = connection.execute(
            f"UPDATE crop_care_tasks SET {assignments} WHERE id = ?",
            values,
        )
        if cursor.rowcount == 0:
            connection.rollback()
            return None
        row = connection.execute(
            """
            SELECT id, title, crop, task_type, due_at_utc, description,
                   completed, created_at_utc, updated_at_utc
            FROM crop_care_tasks WHERE id = ?
            """,
            (task_id,),
        ).fetchone()
        connection.commit()
        return _care_task_from_row(row)
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def delete_care_task(task_id):
    if isinstance(task_id, bool) or not isinstance(task_id, int) or task_id < 1:
        raise ValueError("Task ID must be a positive integer.")
    connection = get_connection()
    try:
        cursor = connection.execute(
            "DELETE FROM crop_care_tasks WHERE id = ?",
            (task_id,),
        )
        connection.commit()
        return cursor.rowcount > 0
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def _notification_time(value):
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        try:
            timestamp = datetime.strptime(value, "%d-%m-%Y %I:%M:%S %p")
        except ValueError:
            return None
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return timestamp.astimezone(timezone.utc)


def get_notifications(
    include_scans=True,
    include_care_tasks=True,
    now=None,
):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("Notification time must include a timezone.")
    now = now.astimezone(timezone.utc)

    connection = get_connection()
    try:
        scans = connection.execute(
            """
            SELECT id, date_time, crop, disease, confidence, recorded_at_utc
            FROM prediction_history
            ORDER BY id DESC
            LIMIT 25
            """
        ).fetchall()
        tasks = connection.execute(
            """
            SELECT id, title, crop, task_type, due_at_utc, completed
            FROM crop_care_tasks
            WHERE completed = 0
            ORDER BY due_at_utc
            """
        ).fetchall()
        states = {
            (source_type, source_id): (bool(is_read), bool(is_cleared))
            for source_type, source_id, is_read, is_cleared in connection.execute(
                """
                SELECT source_type, source_id, is_read, is_cleared
                FROM notification_states
                """
            ).fetchall()
        }
    finally:
        connection.close()

    events = []
    if include_scans:
        for scan_id, date_time, crop, disease, confidence, recorded_at in scans:
            events.append({
                "id": f"scan:{scan_id}",
                "source_type": "scan",
                "source_id": scan_id,
                "title": f"Scan result — {crop or 'Crop not identified'}",
                "message": (
                    f"Model classification: {disease or 'Not available'}"
                    + (
                        f" ({confidence} model confidence)."
                        if confidence
                        else "."
                    )
                ),
                "timestamp": recorded_at or date_time,
                "_sort_time": _notification_time(recorded_at or date_time),
            })

    upcoming_limit = now + timedelta(days=7)
    if include_care_tasks:
        for task_id, title, crop, task_type, due_at, _completed in tasks:
            task_time = _notification_time(due_at)
            if task_time is None or task_time > upcoming_limit:
                continue
            is_overdue = task_time < now
            events.append({
                "id": f"care_task:{task_id}",
                "source_type": "care_task",
                "source_id": task_id,
                "title": "Overdue crop care task" if is_overdue else "Upcoming crop care task",
                "message": f"{title}{f' · {crop}' if crop else ''} ({task_type.replace('_', ' ')}).",
                "timestamp": due_at,
                "_sort_time": task_time,
            })

    visible = []
    for event in events:
        is_read, is_cleared = states.get(
            (event["source_type"], event["source_id"]),
            (False, False),
        )
        if is_cleared:
            continue
        event["is_read"] = is_read
        event.pop("_sort_time")
        visible.append(event)

    visible.sort(
        key=lambda event: _notification_time(event["timestamp"]) or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return visible[:50]


def set_notification_state(source_type, source_id, is_read=None, is_cleared=None):
    if source_type not in {"scan", "care_task"}:
        raise ValueError("Unsupported notification source type.")
    if isinstance(source_id, bool) or not isinstance(source_id, int) or source_id < 1:
        raise ValueError("Notification source ID must be a positive integer.")
    if is_read is None and is_cleared is None:
        raise ValueError("A notification state change is required.")
    if is_read is not None and not isinstance(is_read, bool):
        raise ValueError("Read state must be true or false.")
    if is_cleared is not None and not isinstance(is_cleared, bool):
        raise ValueError("Clear state must be true or false.")

    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO notification_states (
                source_type, source_id, is_read, is_cleared, updated_at_utc
            )
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(source_type, source_id) DO UPDATE SET
                is_read = COALESCE(?, notification_states.is_read),
                is_cleared = COALESCE(?, notification_states.is_cleared),
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                source_type,
                source_id,
                int(is_read) if is_read is not None else 0,
                int(is_cleared) if is_cleared is not None else 0,
                _utc_now(),
                int(is_read) if is_read is not None else None,
                int(is_cleared) if is_cleared is not None else None,
            ),
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def mark_all_notifications_read(include_scans=True, include_care_tasks=True):
    notifications = get_notifications(
        include_scans=include_scans,
        include_care_tasks=include_care_tasks,
    )
    for notification in notifications:
        set_notification_state(
            notification["source_type"],
            notification["source_id"],
            is_read=True,
        )
    return len(notifications)


def clear_all_notifications(include_scans=True, include_care_tasks=True):
    notifications = get_notifications(
        include_scans=include_scans,
        include_care_tasks=include_care_tasks,
    )
    for notification in notifications:
        set_notification_state(
            notification["source_type"],
            notification["source_id"],
            is_cleared=True,
        )
    return len(notifications)


_DEFAULT_APP_SETTINGS = {
    "display_name": "CropCare AI",
    "preferred_crop": "",
    "location_preference": "",
    "notifications_enabled": True,
    "scan_notifications": True,
    "care_reminders": True,
}


def get_app_settings():
    connection = get_connection()
    try:
        row = connection.execute(
            """
            SELECT display_name, preferred_crop, location_preference,
                   notifications_enabled, scan_notifications, care_reminders
            FROM app_settings WHERE singleton_id = 1
            """
        ).fetchone()
    finally:
        connection.close()

    if row is None:
        return dict(_DEFAULT_APP_SETTINGS)
    return {
        "display_name": row[0],
        "preferred_crop": row[1],
        "location_preference": row[2],
        "notifications_enabled": bool(row[3]),
        "scan_notifications": bool(row[4]),
        "care_reminders": bool(row[5]),
    }


def save_app_settings(fields):
    allowed = set(_DEFAULT_APP_SETTINGS)
    if not isinstance(fields, dict) or not fields or set(fields) - allowed:
        raise ValueError("Provide at least one supported application setting.")

    updated = get_app_settings()
    for key, value in fields.items():
        if key in {"notifications_enabled", "scan_notifications", "care_reminders"}:
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be true or false.")
            updated[key] = value
            continue

        if not isinstance(value, str):
            raise ValueError(f"{key} must be text.")
        value = value.strip()
        limit = 80 if key == "display_name" else 100 if key == "preferred_crop" else 120
        if len(value) > limit or (key == "display_name" and not value):
            raise ValueError(f"{key} is empty or exceeds its allowed length.")
        updated[key] = value

    now = _utc_now()
    connection = get_connection()
    try:
        connection.execute(
            """
            INSERT INTO app_settings (
                singleton_id, display_name, preferred_crop,
                location_preference, notifications_enabled,
                scan_notifications, care_reminders, updated_at_utc
            )
            VALUES (1, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(singleton_id) DO UPDATE SET
                display_name = excluded.display_name,
                preferred_crop = excluded.preferred_crop,
                location_preference = excluded.location_preference,
                notifications_enabled = excluded.notifications_enabled,
                scan_notifications = excluded.scan_notifications,
                care_reminders = excluded.care_reminders,
                updated_at_utc = excluded.updated_at_utc
            """,
            (
                updated["display_name"],
                updated["preferred_crop"],
                updated["location_preference"],
                int(updated["notifications_enabled"]),
                int(updated["scan_notifications"]),
                int(updated["care_reminders"]),
                now,
            ),
        )
        connection.commit()
        return updated
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def search_treatment_records(search_term, limit=8):
    normalized_term = str(search_term).strip().lower()
    if not normalized_term:
        return []

    pattern = f"%{normalized_term}%"
    connection = get_connection()
    try:
        rows = connection.execute(
            """
            SELECT treatment_records.id, treatment_records.plant_id,
                   treatment_records.treatment_name, treatment_records.details,
                   treatment_records.outcome, treatment_records.source,
                   plants.plant_name, plants.crop
            FROM treatment_records
            LEFT JOIN plants ON plants.id = treatment_records.plant_id
            WHERE lower(treatment_records.treatment_name) LIKE ?
               OR lower(treatment_records.details) LIKE ?
               OR lower(COALESCE(treatment_records.outcome, '')) LIKE ?
               OR lower(COALESCE(treatment_records.source, '')) LIKE ?
               OR lower(COALESCE(plants.plant_name, '')) LIKE ?
               OR lower(COALESCE(plants.crop, '')) LIKE ?
            ORDER BY treatment_records.id DESC
            LIMIT ?
            """,
            (pattern, pattern, pattern, pattern, pattern, pattern, limit),
        ).fetchall()
        return [
            {
                "id": row[0],
                "plant_id": row[1],
                "treatment_name": row[2],
                "details": row[3],
                "outcome": row[4],
                "source": row[5],
                "plant_name": row[6],
                "crop": row[7],
            }
            for row in rows
        ]
    finally:
        connection.close()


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
