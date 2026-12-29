import os
import shutil
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import database
from database_migrations import (
    CURRENT_SCHEMA_VERSION,
    _migration_1,
    _migration_2,
    _migration_3,
    _migration_4,
    _migration_5,
    _migration_6,
    migrate_database,
)


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.directory = Path(self.temp_dir.name)

    def create_plant_schema(self, path):
        connection = sqlite3.connect(path)
        connection.executescript(
            """
            CREATE TABLE plants (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                plant_name TEXT NOT NULL,
                crop TEXT NOT NULL,
                created_at TEXT
            );
            CREATE TABLE prediction_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date_time TEXT,
                crop TEXT,
                disease TEXT,
                confidence TEXT,
                plant_id INTEGER
            );
            INSERT INTO plants (id, plant_name, crop, created_at)
            VALUES (23, 'Tomato plant', 'Tomato', 'legacy local date');
            INSERT INTO prediction_history
                (id, date_time, crop, disease, confidence, plant_id)
            VALUES (41, 'legacy local date', 'Tomato', 'Leaf spot', '82.00%', 23);
            """
        )
        connection.commit()
        connection.close()

    def test_migration_backs_up_and_preserves_plant_and_scan_ids(self):
        database_path = self.directory / "current-v0.db"
        self.create_plant_schema(database_path)

        backup_path = migrate_database(database_path)

        self.assertTrue(backup_path.is_file())
        with closing(sqlite3.connect(database_path)) as connection:
            self.assertEqual(
                connection.execute("PRAGMA user_version").fetchone()[0],
                CURRENT_SCHEMA_VERSION,
            )
            plant = connection.execute(
                "SELECT id, plant_name, crop, created_at, created_at_utc "
                "FROM plants"
            ).fetchone()
            scan = connection.execute(
                "SELECT id, date_time, crop, disease, confidence, plant_id, "
                "recorded_at_utc FROM prediction_history"
            ).fetchone()
            self.assertEqual(
                plant,
                (23, "Tomato plant", "Tomato", "legacy local date", None),
            )
            self.assertEqual(
                scan,
                (
                    41,
                    "legacy local date",
                    "Tomato",
                    "Leaf spot",
                    "82.00%",
                    23,
                    None,
                ),
            )
            self.assertEqual(
                connection.execute(
                    "SELECT version, name FROM schema_migrations"
                ).fetchall(),
                [
                    (1, "plant_digital_health_record_foundation"),
                    (2, "severity_assessment_provenance_and_not_assessable"),
                    (
                        3,
                        "environmental_observation_provenance_and_risk_links",
                    ),
                    (4, "persistent_crop_care_calendar"),
                    (5, "persistent_notification_read_state"),
                    (6, "local_profile_and_app_preferences"),
                ],
            )

        with closing(sqlite3.connect(backup_path)) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                backup.execute(
                    "SELECT id, plant_name FROM plants"
                ).fetchall(),
                [(23, "Tomato plant")],
            )
            self.assertNotIn(
                "recorded_at_utc",
                {
                    row[1]
                    for row in backup.execute(
                        "PRAGMA table_info(prediction_history)"
                    )
                },
            )
            self.assertEqual(
                backup.execute("PRAGMA integrity_check").fetchone()[0],
                "ok",
            )

    def test_observed_database_schemas_migrate_and_roll_back_on_temporary_copies(self):
        project_root = Path(__file__).resolve().parents[1]
        observed_databases = ("cropcare.db", "cropcare_backup.db")

        def snapshot(path):
            with closing(sqlite3.connect(path)) as connection:
                table_names = [
                    row[0]
                    for row in connection.execute(
                        """
                        SELECT name FROM sqlite_master
                        WHERE type = 'table' AND name NOT LIKE 'sqlite_%'
                        ORDER BY name
                        """
                    )
                ]
                return {
                    table: (
                        [
                            row[1]
                            for row in connection.execute(
                                f'PRAGMA table_info("{table}")'
                            )
                        ],
                        connection.execute(
                            f'SELECT * FROM "{table}" ORDER BY rowid'
                        ).fetchall(),
                    )
                    for table in table_names
                }

        def snapshot_existing_columns(path, expected):
            with closing(sqlite3.connect(path)) as connection:
                return {
                    table: (
                        columns,
                        connection.execute(
                            f'SELECT {", ".join(columns)} '
                            f'FROM "{table}" ORDER BY rowid'
                        ).fetchall(),
                    )
                    for table, (columns, _rows) in expected.items()
                }

        for name in observed_databases:
            with self.subTest(database=name):
                original = project_root / name
                original_uri = original.resolve().as_uri() + "?mode=ro"
                with closing(sqlite3.connect(original_uri, uri=True)) as source:
                    original_version = source.execute(
                        "PRAGMA user_version"
                    ).fetchone()[0]
                original_data = snapshot(original)
                user_data = {
                    table: rows
                    for table, rows in original_data.items()
                    if table != "schema_migrations"
                }

                migration_copy = self.directory / f"migration-{name}"
                shutil.copy2(original, migration_copy)
                backup = migrate_database(migration_copy)
                if original_version == CURRENT_SCHEMA_VERSION:
                    self.assertIsNone(backup)
                    self.assertEqual(snapshot(migration_copy), original_data)
                    continue
                self.assertTrue(backup.is_file())
                self.assertEqual(
                    snapshot_existing_columns(migration_copy, user_data),
                    user_data,
                )
                with closing(sqlite3.connect(migration_copy)) as migrated:
                    self.assertEqual(
                        migrated.execute("PRAGMA user_version").fetchone()[0],
                        CURRENT_SCHEMA_VERSION,
                    )
                    self.assertEqual(
                        migrated.execute("PRAGMA integrity_check").fetchone()[0],
                        "ok",
                    )
                    self.assertEqual(
                        migrated.execute("PRAGMA foreign_key_check").fetchall(),
                        [],
                    )
                self.assertEqual(snapshot(backup), original_data)
                with closing(sqlite3.connect(backup)) as saved_backup:
                    self.assertEqual(
                        saved_backup.execute("PRAGMA user_version").fetchone()[0],
                        original_version,
                    )

                rollback_copy = self.directory / f"rollback-{name}"
                shutil.copy2(original, rollback_copy)

                migration_functions = {
                    1: _migration_1,
                    2: _migration_2,
                    3: _migration_3,
                    4: _migration_4,
                    5: _migration_5,
                    6: _migration_6,
                }
                next_version = original_version + 1
                migration_name = f"_migration_{next_version}"
                original_migration = migration_functions[next_version]

                def fail_after_pending_migration(connection):
                    original_migration(connection)
                    raise RuntimeError("simulated observed-schema failure")

                with patch(
                    f"database_migrations.{migration_name}",
                    side_effect=fail_after_pending_migration,
                ):
                    with self.assertRaisesRegex(
                        RuntimeError,
                        "simulated observed-schema failure",
                    ):
                        migrate_database(rollback_copy)

                self.assertEqual(snapshot(rollback_copy), original_data)
                with closing(sqlite3.connect(rollback_copy)) as rolled_back:
                    self.assertEqual(
                        rolled_back.execute("PRAGMA user_version").fetchone()[0],
                        original_version,
                    )
                    self.assertEqual(
                        rolled_back.execute("PRAGMA foreign_key_check").fetchall(),
                        [],
                    )

    def test_migration_creates_missing_plant_schema_for_older_backup(self):
        database_path = self.directory / "old-backup.db"
        connection = sqlite3.connect(database_path)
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
        connection.execute(
            """
            INSERT INTO prediction_history
                (id, date_time, crop, disease, confidence)
            VALUES (77, 'older date', 'Brinjal', 'Healthy', '91.00%')
            """
        )
        connection.commit()
        connection.close()

        migrate_database(database_path)

        with closing(sqlite3.connect(database_path)) as migrated:
            self.assertEqual(
                migrated.execute(
                    "SELECT id, date_time, crop, disease, confidence, plant_id "
                    "FROM prediction_history"
                ).fetchall(),
                [(77, "older date", "Brinjal", "Healthy", "91.00%", None)],
            )
            self.assertEqual(
                migrated.execute("SELECT COUNT(*) FROM plants").fetchone()[0],
                0,
            )

    def test_v2_migration_preserves_legacy_severity_and_marks_provenance_unknown(self):
            database_path = self.directory / "legacy-severity.db"
            connection = sqlite3.connect(database_path)
            _migration_1(connection)
            connection.execute(
                """
                INSERT INTO plants (id, plant_name, crop)
                VALUES (23, 'Plant 23', 'Brinjal')
                """
            )
            connection.execute(
                """
                INSERT INTO prediction_history (
                    id, date_time, crop, disease, confidence, plant_id,
                    recorded_at_utc
                )
                VALUES (41, 'legacy date', 'Brinjal', 'Leaf curl', '82.00%',
                        23, 'legacy timestamp')
                """
            )
            connection.execute(
                """
                INSERT INTO severity_assessments (
                    id, scan_id, severity, affected_area_percent, method,
                    model_version, assessed_at_utc
                )
                VALUES (91, 41, 'moderate', NULL, 'legacy method', NULL,
                        'legacy assessment time')
                """
            )
            connection.execute(
                """
                CREATE TABLE schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at_utc TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                INSERT INTO schema_migrations (version, name, applied_at_utc)
                VALUES (1, 'plant_digital_health_record_foundation', 'legacy')
                """
            )
            connection.execute("PRAGMA user_version = 1")
            connection.commit()
            connection.close()

            backup_path = migrate_database(database_path)

            with closing(sqlite3.connect(database_path)) as migrated:
                self.assertEqual(
                    migrated.execute(
                        "SELECT id, plant_id, scan_id, severity, "
                        "affected_area_percent, source, assessor, method, "
                        "model_version, validation_status, assessed_at_utc "
                        "FROM severity_assessments"
                    ).fetchone(),
                    (
                        91,
                        23,
                        41,
                        "moderate",
                        None,
                        "legacy_unknown",
                        None,
                        "legacy method",
                        None,
                        "unknown",
                        "legacy assessment time",
                    ),
                )
                self.assertEqual(
                    migrated.execute("PRAGMA foreign_key_check").fetchall(),
                    [],
                )
                self.assertEqual(
                    migrated.execute("PRAGMA integrity_check").fetchone()[0],
                    "ok",
                )

            self.assertTrue(backup_path.is_file())
            with closing(sqlite3.connect(backup_path)) as backup:
                self.assertEqual(
                    backup.execute("PRAGMA user_version").fetchone()[0],
                    1,
                )
                self.assertEqual(
                    backup.execute(
                        "SELECT id, scan_id, severity, method "
                        "FROM severity_assessments"
                    ).fetchone(),
                    (91, 41, "moderate", "legacy method"),
                )

    def test_v3_migration_preserves_legacy_environmental_and_severity_records(self):
        database_path = self.directory / "legacy-environmental-v2.db"
        connection = sqlite3.connect(database_path)
        _migration_1(connection)
        connection.execute(
            """
            INSERT INTO plants (id, plant_name, crop)
            VALUES (23, 'Plant 23', 'Bitter gourd')
            """
        )
        connection.execute(
            """
            INSERT INTO prediction_history (
                id, date_time, crop, disease, confidence, plant_id,
                recorded_at_utc
            )
            VALUES (41, 'legacy date', 'Bitter gourd', 'Downy Mildew',
                    '82.00%', 23, 'legacy scan time')
            """
        )
        connection.execute(
            """
            INSERT INTO environmental_observations (
                id, plant_id, scan_id, observed_at_utc, temperature_c,
                relative_humidity_percent, rainfall_mm, source,
                source_record_id, created_at_utc
            )
            VALUES (101, 23, 41, 'legacy weather time', 22.5, 80, 1.2,
                    'legacy source', 'legacy-source-1', 'legacy created time')
            """
        )
        connection.execute(
            """
            INSERT INTO environmental_risk_assessments (
                id, plant_id, scan_id, disease, risk_level, rule_set_version,
                evidence_json, assessed_at_utc
            )
            VALUES (111, 23, 41, 'Downy Mildew', 'moderate',
                    'legacy-rules', '{"legacy":true}', 'legacy assessment time')
            """
        )
        connection.execute(
            """
            INSERT INTO severity_assessments (
                scan_id, severity, affected_area_percent, method,
                model_version, assessed_at_utc
            )
            VALUES (41, 'moderate', NULL, 'legacy method', NULL,
                    'legacy severity time')
            """
        )
        connection.execute(
            """
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at_utc TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO schema_migrations
                (version, name, applied_at_utc)
            VALUES
                (1, 'plant_digital_health_record_foundation', 'legacy'),
                (2, 'severity_assessment_provenance_and_not_assessable', 'legacy')
            """
        )
        _migration_2(connection)
        connection.execute("PRAGMA user_version = 2")
        connection.commit()
        connection.close()

        migrate_database(database_path)

        with closing(sqlite3.connect(database_path)) as migrated:
            self.assertEqual(
                migrated.execute("PRAGMA user_version").fetchone()[0],
                CURRENT_SCHEMA_VERSION,
            )
            self.assertEqual(
                migrated.execute(
                    """
                    SELECT id, plant_id, scan_id, observed_at_utc,
                           temperature_c, relative_humidity_percent,
                           rainfall_mm, source, source_record_id,
                           created_at_utc, data_kind, quality_status,
                           valid_at_utc, location_cell, location_precision
                    FROM environmental_observations
                    """
                ).fetchone(),
                (
                    101, 23, 41, "legacy weather time", 22.5, 80.0, 1.2,
                    "legacy source", "legacy-source-1", "legacy created time",
                    "legacy_unknown", "legacy_unknown", "legacy weather time",
                    None, None,
                ),
            )
            self.assertEqual(
                migrated.execute(
                    """
                    SELECT id, plant_id, scan_id, disease, risk_level,
                           rule_set_version, evidence_json, assessed_at_utc,
                           assessment_status
                    FROM environmental_risk_assessments
                    """
                ).fetchone(),
                (
                    111, 23, 41, "Downy Mildew", "moderate", "legacy-rules",
                    '{"legacy":true}', "legacy assessment time",
                    "legacy_unknown",
                ),
            )
            self.assertEqual(
                migrated.execute(
                    """
                    SELECT severity, source, validation_status
                    FROM severity_assessments
                    """
                ).fetchone(),
                ("moderate", "legacy_unknown", "unknown"),
            )
            self.assertEqual(
                migrated.execute(
                    "SELECT COUNT(*) FROM environmental_risk_observation_links"
                ).fetchone()[0],
                0,
            )
            self.assertEqual(migrated.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(migrated.execute("PRAGMA foreign_key_check").fetchall(), [])

    def test_v3_migration_failure_rolls_back_v3_changes_and_keeps_backup(self):
        database_path = self.directory / "rollback-v2.db"
        connection = sqlite3.connect(database_path)
        _migration_1(connection)
        _migration_2(connection)
        connection.execute(
            """
            CREATE TABLE schema_migrations (
                version INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                applied_at_utc TEXT NOT NULL
            )
            """
        )
        connection.execute(
            """
            INSERT INTO schema_migrations
                (version, name, applied_at_utc)
            VALUES
                (1, 'plant_digital_health_record_foundation', 'legacy'),
                (2, 'severity_assessment_provenance_and_not_assessable', 'legacy')
            """
        )
        connection.execute("PRAGMA user_version = 2")
        connection.commit()
        connection.close()

        def fail_after_partial_v3(connection):
            _migration_3(connection)
            connection.execute("CREATE TABLE partial_v3_change (id INTEGER)")
            raise RuntimeError("simulated v3 migration failure")

        with patch(
            "database_migrations._migration_3",
            side_effect=fail_after_partial_v3,
        ):
            with self.assertRaisesRegex(RuntimeError, "simulated v3 migration failure"):
                migrate_database(database_path)

        backups = list(self.directory.glob("rollback-v2.pre-v6-*.db"))
        self.assertEqual(len(backups), 1)
        with closing(sqlite3.connect(database_path)) as rolled_back:
            self.assertEqual(rolled_back.execute("PRAGMA user_version").fetchone()[0], 2)
            observation_columns = {
                row[1]
                for row in rolled_back.execute(
                    "PRAGMA table_info(environmental_observations)"
                )
            }
            self.assertNotIn("data_kind", observation_columns)
            self.assertIsNone(
                rolled_back.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'partial_v3_change'"
                ).fetchone()
            )
            self.assertEqual(
                rolled_back.execute("PRAGMA foreign_key_check").fetchall(),
                [],
            )
        with closing(sqlite3.connect(backups[0])) as backup:
            self.assertEqual(backup.execute("PRAGMA user_version").fetchone()[0], 2)
            self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    def test_failed_migration_rolls_back_but_keeps_verified_backup(self):
        database_path = self.directory / "rollback.db"
        self.create_plant_schema(database_path)

        def fail_after_partial_change(connection):
            connection.execute("CREATE TABLE partial_change (id INTEGER)")
            raise RuntimeError("simulated migration failure")

        with self.assertRaisesRegex(RuntimeError, "simulated migration failure"):
            migrate_database(database_path, migration_hook=fail_after_partial_change)

        backups = list(self.directory.glob("rollback.pre-v6-*.db"))
        self.assertEqual(len(backups), 1)

        with closing(sqlite3.connect(database_path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertEqual(
                connection.execute(
                    "SELECT id, plant_id FROM prediction_history"
                ).fetchall(),
                [(41, 23)],
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'partial_change'"
                ).fetchone()
            )
            self.assertIsNone(
                connection.execute(
                    "SELECT name FROM sqlite_master "
                    "WHERE type = 'table' AND name = 'schema_migrations'"
                ).fetchone()
            )

        with closing(sqlite3.connect(backups[0])) as backup:
            self.assertEqual(backup.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(
                backup.execute(
                    "SELECT id, plant_id FROM prediction_history"
                ).fetchall(),
                [(41, 23)],
            )

    def test_missing_database_is_not_created(self):
        missing_path = self.directory / "does-not-exist.db"
        with self.assertRaises(FileNotFoundError):
            migrate_database(missing_path)
        self.assertFalse(missing_path.exists())

    def test_newer_schema_is_rejected_without_modification(self):
        database_path = self.directory / "newer.db"
        connection = sqlite3.connect(database_path)
        connection.execute("PRAGMA user_version = 99")
        connection.commit()
        connection.close()

        with self.assertRaisesRegex(RuntimeError, "newer than supported"):
            migrate_database(database_path)

        with closing(sqlite3.connect(database_path)) as connection:
            self.assertEqual(connection.execute("PRAGMA user_version").fetchone()[0], 99)
        self.assertEqual(list(self.directory.glob("newer.pre-v6-*.db")), [])

    def test_application_schema_check_does_not_migrate(self):
        database_path = self.directory / "schema-check.db"
        sqlite3.connect(database_path).close()

        with patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": str(database_path)},
        ):
            with self.assertRaisesRegex(RuntimeError, "Run"):
                database.ensure_schema_current()

            with closing(sqlite3.connect(database_path)) as connection:
                self.assertEqual(
                    connection.execute("PRAGMA user_version").fetchone()[0],
                    0,
                )

            migrate_database(database_path)
            database.ensure_schema_current()


if __name__ == "__main__":
    unittest.main()
