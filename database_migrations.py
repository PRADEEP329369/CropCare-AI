import argparse
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


CURRENT_SCHEMA_VERSION = 6


def _migration_1(connection):
    tables = {
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table'"
        )
    }

    if "prediction_history" not in tables:
        connection.execute(
            """
            CREATE TABLE prediction_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_time TEXT,
                crop TEXT,
                disease TEXT,
                confidence TEXT
            )
            """
        )

    if "plants" not in tables:
        connection.execute(
            """
            CREATE TABLE plants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_name TEXT NOT NULL,
                crop TEXT NOT NULL,
                created_at TEXT
            )
            """
        )

    prediction_columns = {
        row[1]
        for row in connection.execute("PRAGMA table_info(prediction_history)")
    }
    if "plant_id" not in prediction_columns:
        connection.execute(
            "ALTER TABLE prediction_history ADD COLUMN plant_id INTEGER"
        )
    if "recorded_at_utc" not in prediction_columns:
        connection.execute(
            "ALTER TABLE prediction_history ADD COLUMN recorded_at_utc TEXT"
        )

    plant_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(plants)")
    }
    if "created_at_utc" not in plant_columns:
        connection.execute(
            "ALTER TABLE plants ADD COLUMN created_at_utc TEXT"
        )

    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_prediction_history_plant_id "
        "ON prediction_history(plant_id)"
    )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_prediction_history_recorded_at "
        "ON prediction_history(recorded_at_utc)"
    )

    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS severity_assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            scan_id INTEGER NOT NULL
                REFERENCES prediction_history(id) ON DELETE CASCADE,
            severity TEXT NOT NULL
                CHECK (severity IN ('mild', 'moderate', 'severe')),
            affected_area_percent REAL
                CHECK (
                    affected_area_percent IS NULL
                    OR affected_area_percent BETWEEN 0 AND 100
                ),
            method TEXT NOT NULL,
            model_version TEXT,
            assessed_at_utc TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS environmental_observations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plant_id INTEGER REFERENCES plants(id) ON DELETE SET NULL,
            scan_id INTEGER REFERENCES prediction_history(id) ON DELETE SET NULL,
            observed_at_utc TEXT NOT NULL,
            temperature_c REAL,
            relative_humidity_percent REAL
                CHECK (
                    relative_humidity_percent IS NULL
                    OR relative_humidity_percent BETWEEN 0 AND 100
                ),
            rainfall_mm REAL
                CHECK (rainfall_mm IS NULL OR rainfall_mm >= 0),
            source TEXT NOT NULL,
            source_record_id TEXT,
            created_at_utc TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS environmental_risk_assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plant_id INTEGER REFERENCES plants(id) ON DELETE SET NULL,
            scan_id INTEGER REFERENCES prediction_history(id) ON DELETE SET NULL,
            disease TEXT NOT NULL,
            risk_level TEXT NOT NULL,
            rule_set_version TEXT NOT NULL,
            evidence_json TEXT NOT NULL,
            assessed_at_utc TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS recommendation_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plant_id INTEGER REFERENCES plants(id) ON DELETE SET NULL,
            scan_id INTEGER REFERENCES prediction_history(id) ON DELETE SET NULL,
            category TEXT NOT NULL,
            content TEXT NOT NULL,
            sources_json TEXT NOT NULL,
            rule_set_version TEXT,
            created_at_utc TEXT NOT NULL
        )
        """
    )
    connection.execute(
        """
        CREATE TABLE IF NOT EXISTS treatment_records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plant_id INTEGER REFERENCES plants(id) ON DELETE SET NULL,
            scan_id INTEGER REFERENCES prediction_history(id) ON DELETE SET NULL,
            treatment_name TEXT NOT NULL,
            details TEXT NOT NULL,
            applied_at_utc TEXT NOT NULL,
            follow_up_at_utc TEXT,
            outcome TEXT,
            source TEXT,
            created_at_utc TEXT NOT NULL
        )
        """
    )

    for table in (
        "environmental_observations",
        "environmental_risk_assessments",
        "recommendation_records",
        "treatment_records",
    ):
        connection.execute(
            f"CREATE INDEX IF NOT EXISTS idx_{table}_plant_id "
            f"ON {table}(plant_id)"
        )
    connection.execute(
        "CREATE INDEX IF NOT EXISTS idx_severity_assessments_scan_id "
        "ON severity_assessments(scan_id)"
    )


def _migration_2(connection):
    connection.execute(
        """
        CREATE TABLE severity_assessments_v2 (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            plant_id INTEGER REFERENCES plants(id) ON DELETE SET NULL,
            scan_id INTEGER NOT NULL
                REFERENCES prediction_history(id) ON DELETE CASCADE,
            severity TEXT NOT NULL
                CHECK (
                    severity IN (
                        'mild', 'moderate', 'severe', 'not_assessable'
                    )
                ),
            affected_area_percent REAL
                CHECK (
                    affected_area_percent IS NULL
                    OR affected_area_percent BETWEEN 0 AND 100
                ),
            source TEXT NOT NULL
                CHECK (source IN ('manual', 'ai', 'legacy_unknown')),
            assessor TEXT,
            method TEXT NOT NULL,
            model_version TEXT,
            validation_status TEXT NOT NULL
                CHECK (
                    validation_status IN (
                        'expert_reviewed', 'not_validated', 'unknown'
                    )
                ),
            assessed_at_utc TEXT NOT NULL,
            CHECK (source != 'manual' OR assessor IS NOT NULL)
        )
        """
    )
    connection.execute(
        """
        INSERT INTO severity_assessments_v2 (
            id, plant_id, scan_id, severity, affected_area_percent,
            source, assessor, method, model_version, validation_status,
            assessed_at_utc
        )
        SELECT
            assessment.id,
            prediction.plant_id,
            assessment.scan_id,
            assessment.severity,
            assessment.affected_area_percent,
            'legacy_unknown',
            NULL,
            assessment.method,
            assessment.model_version,
            'unknown',
            assessment.assessed_at_utc
        FROM severity_assessments AS assessment
        LEFT JOIN prediction_history AS prediction
            ON prediction.id = assessment.scan_id
        """
    )
    connection.execute("DROP TABLE severity_assessments")
    connection.execute(
        "ALTER TABLE severity_assessments_v2 RENAME TO severity_assessments"
    )
    connection.execute(
        "CREATE INDEX idx_severity_assessments_scan_id "
        "ON severity_assessments(scan_id)"
    )


def _migration_3(connection):
    connection.execute(
        """
        ALTER TABLE environmental_observations
        ADD COLUMN data_kind TEXT NOT NULL DEFAULT 'legacy_unknown'
            CHECK (
                data_kind IN (
                    'model_estimate', 'observed', 'forecast', 'reanalysis',
                    'legacy_unknown'
                )
            )
        """
    )
    connection.execute(
        """
        ALTER TABLE environmental_observations
        ADD COLUMN quality_status TEXT NOT NULL DEFAULT 'legacy_unknown'
            CHECK (
                quality_status IN (
                    'available', 'partial', 'stale', 'legacy_unknown'
                )
            )
        """
    )
    connection.execute(
        """
        ALTER TABLE environmental_observations
        ADD COLUMN valid_at_utc TEXT
        """
    )
    connection.execute(
        """
        ALTER TABLE environmental_observations
        ADD COLUMN location_cell TEXT
        """
    )
    connection.execute(
        """
        ALTER TABLE environmental_observations
        ADD COLUMN location_precision TEXT
            CHECK (
                location_precision IS NULL
                OR location_precision = 'coarse_0.1_degree_grid'
            )
        """
    )
    connection.execute(
        """
        UPDATE environmental_observations
        SET valid_at_utc = observed_at_utc
        WHERE valid_at_utc IS NULL
        """
    )
    connection.execute(
        """
        ALTER TABLE environmental_risk_assessments
        ADD COLUMN assessment_status TEXT NOT NULL DEFAULT 'legacy_unknown'
            CHECK (
                assessment_status IN (
                    'insufficient_data', 'rule_unavailable', 'evaluated',
                    'legacy_unknown'
                )
            )
        """
    )
    connection.execute(
        """
        CREATE TABLE environmental_risk_observation_links (
            assessment_id INTEGER NOT NULL
                REFERENCES environmental_risk_assessments(id)
                ON DELETE CASCADE,
            observation_id INTEGER NOT NULL
                REFERENCES environmental_observations(id)
                ON DELETE CASCADE,
            PRIMARY KEY (assessment_id, observation_id)
        )
        """
    )
    connection.execute(
        "CREATE INDEX idx_environmental_risk_links_observation_id "
        "ON environmental_risk_observation_links(observation_id)"
    )


def _migration_4(connection):
    connection.execute(
        """
        CREATE TABLE crop_care_tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL CHECK (length(trim(title)) BETWEEN 1 AND 120),
            crop TEXT NOT NULL DEFAULT '' CHECK (length(crop) <= 100),
            task_type TEXT NOT NULL CHECK (
                task_type IN (
                    'watering', 'fertilizing', 'pruning', 'inspection',
                    'disease_prevention', 'other'
                )
            ),
            due_at_utc TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '' CHECK (length(description) <= 2000),
            completed INTEGER NOT NULL DEFAULT 0 CHECK (completed IN (0, 1)),
            created_at_utc TEXT NOT NULL,
            updated_at_utc TEXT NOT NULL
        )
        """
    )
    connection.execute(
        "CREATE INDEX idx_crop_care_tasks_due_at "
        "ON crop_care_tasks(due_at_utc)"
    )
    connection.execute(
        "CREATE INDEX idx_crop_care_tasks_completed_due_at "
        "ON crop_care_tasks(completed, due_at_utc)"
    )


def _migration_5(connection):
    connection.execute(
        """
        CREATE TABLE notification_states (
            source_type TEXT NOT NULL CHECK (
                source_type IN ('scan', 'care_task')
            ),
            source_id INTEGER NOT NULL CHECK (source_id > 0),
            is_read INTEGER NOT NULL DEFAULT 0 CHECK (is_read IN (0, 1)),
            is_cleared INTEGER NOT NULL DEFAULT 0 CHECK (is_cleared IN (0, 1)),
            updated_at_utc TEXT NOT NULL,
            PRIMARY KEY (source_type, source_id)
        )
        """
    )


def _migration_6(connection):
    connection.execute(
        """
        CREATE TABLE app_settings (
            singleton_id INTEGER PRIMARY KEY CHECK (singleton_id = 1),
            display_name TEXT NOT NULL DEFAULT 'CropCare AI'
                CHECK (length(trim(display_name)) BETWEEN 1 AND 80),
            preferred_crop TEXT NOT NULL DEFAULT ''
                CHECK (length(preferred_crop) <= 100),
            location_preference TEXT NOT NULL DEFAULT ''
                CHECK (length(location_preference) <= 120),
            notifications_enabled INTEGER NOT NULL DEFAULT 1
                CHECK (notifications_enabled IN (0, 1)),
            scan_notifications INTEGER NOT NULL DEFAULT 1
                CHECK (scan_notifications IN (0, 1)),
            care_reminders INTEGER NOT NULL DEFAULT 1
                CHECK (care_reminders IN (0, 1)),
            updated_at_utc TEXT NOT NULL
        )
        """
    )


def _create_backup(database_path, backup_path):
    source_uri = database_path.resolve().as_uri() + "?mode=ro"
    if backup_path.exists():
        raise FileExistsError(f"Refusing to overwrite backup: {backup_path}")

    source = sqlite3.connect(source_uri, uri=True)
    destination = sqlite3.connect(backup_path)
    try:
        with source, destination:
            source.backup(destination)
            result = destination.execute("PRAGMA integrity_check").fetchone()[0]
            if result != "ok":
                raise RuntimeError(
                    f"Database backup integrity check failed: {result}"
                )
    finally:
        destination.close()
        source.close()


def _backup_path_for(database_path):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return database_path.with_name(
        f"{database_path.stem}.pre-v{CURRENT_SCHEMA_VERSION}-{timestamp}"
        f"{database_path.suffix}"
    )


def migrate_database(database_path, migration_hook=None):
    database_path = Path(database_path).resolve()
    if not database_path.is_file():
        raise FileNotFoundError(f"Database file does not exist: {database_path}")

    backup_path = None
    connection = sqlite3.connect(database_path, timeout=30)
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        current_version = connection.execute("PRAGMA user_version").fetchone()[0]

        if current_version > CURRENT_SCHEMA_VERSION:
            raise RuntimeError(
                f"Database schema version {current_version} is newer than "
                f"supported version {CURRENT_SCHEMA_VERSION}."
            )

        if current_version == CURRENT_SCHEMA_VERSION:
            return None

        backup_path = _backup_path_for(database_path)
        _create_backup(database_path, backup_path)

        try:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at_utc TEXT NOT NULL
                )
                """
            )


            migrations = {
                1: (_migration_1, "plant_digital_health_record_foundation"),
                2: (
                    _migration_2,
                    "severity_assessment_provenance_and_not_assessable",
                ),
                3: (
                    _migration_3,
                    "environmental_observation_provenance_and_risk_links",
                ),
                4: (_migration_4, "persistent_crop_care_calendar"),
                5: (_migration_5, "persistent_notification_read_state"),
                6: (_migration_6, "local_profile_and_app_preferences"),
            }
            for version in range(current_version + 1, CURRENT_SCHEMA_VERSION + 1):
                migration, migration_name = migrations[version]
                if version == 1 and migration_hook is not None:
                    migration = migration_hook
                migration(connection)
                applied_at = datetime.now(timezone.utc).isoformat()
                connection.execute(
                    """
                    INSERT INTO schema_migrations
                        (version, name, applied_at_utc)
                    VALUES (?, ?, ?)
                    """,
                    (version, migration_name, applied_at),
                )
                connection.execute(f"PRAGMA user_version = {version}")

            violations = connection.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()
            if violations:
                raise RuntimeError(
                    f"Migration produced foreign-key violations: {violations}"
                )

            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise RuntimeError(
                    f"Database integrity check failed during migration: {integrity}"
                )
            connection.commit()
        except Exception:
            connection.rollback()
            raise
    finally:
        connection.close()
    return backup_path


def main():
    parser = argparse.ArgumentParser(
        description="Back up and explicitly migrate a CropCare SQLite database."
    )
    parser.add_argument(
        "--database",
        required=True,
        help="Path to the SQLite database to migrate.",
    )
    args = parser.parse_args()

    backup_path = migrate_database(args.database)
    if backup_path is None:
        print(f"Database is already at schema version {CURRENT_SCHEMA_VERSION}.")
    else:
        print(f"Migration completed. Pre-migration backup: {backup_path}")


if __name__ == "__main__":
    main()
