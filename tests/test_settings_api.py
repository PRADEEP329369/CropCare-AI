import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import HTTPException

import backend.main as api
import database
from database_migrations import migrate_database


class SettingsApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "settings.db")
        sqlite3.connect(self.database_path).close()
        migrate_database(self.database_path)
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_settings_are_saved_and_loaded_from_the_database(self):
        self.assertEqual(api.read_app_settings()["display_name"], "CropCare AI")
        response = api.update_app_settings(
            api.AppSettingsUpdate(
                display_name="My Garden",
                preferred_crop="Tomato",
                location_preference="North garden",
                scan_notifications=False,
                care_reminders=True,
            )
        )

        self.assertEqual(response["display_name"], "My Garden")
        self.assertEqual(response["preferred_crop"], "Tomato")
        self.assertFalse(response["scan_notifications"])
        self.assertEqual(api.read_app_settings(), response)

    def test_notification_preferences_filter_real_events(self):
        database.save_prediction("Tomato", "Early blight", "81.25%")
        due_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        api.add_care_task(
            api.CareTaskCreate(
                title="Inspect leaves",
                crop="Tomato",
                task_type="inspection",
                due_at_utc=due_at,
            )
        )
        api.update_app_settings(
            api.AppSettingsUpdate(
                scan_notifications=False,
                care_reminders=True,
            )
        )

        notifications = api.list_notifications()["notifications"]
        self.assertEqual(len(notifications), 1)
        self.assertEqual(notifications[0]["source_type"], "care_task")

        api.update_app_settings(
            api.AppSettingsUpdate(notifications_enabled=False)
        )
        self.assertEqual(api.list_notifications()["notifications"], [])

    def test_invalid_display_name_is_rejected(self):
        with self.assertRaises(HTTPException) as invalid:
            api.update_app_settings(
                api.AppSettingsUpdate(display_name="   ")
            )
        self.assertEqual(invalid.exception.status_code, 422)

    def test_global_search_returns_real_scans_plants_catalog_and_treatments(self):
        plant_id = database.create_plant("Tomato pot", "Tomato")
        database.save_prediction("Tomato", "Early blight", "81.25%")
        database.create_treatment_record(
            plant_id,
            "Neem oil applied",
            "Recorded by the grower",
            source="User entry",
        )

        tomato_results = api.global_search("tomato")["results"]
        tomato_types = {result["type"] for result in tomato_results}
        self.assertIn("scan", tomato_types)
        self.assertIn("plant", tomato_types)

        disease_results = api.global_search("early blight")["results"]
        self.assertIn("disease", {result["type"] for result in disease_results})

        treatment_results = api.global_search("neem oil")["results"]
        self.assertEqual(treatment_results[0]["type"], "treatment")
        self.assertEqual(
            treatment_results[0]["subtitle"],
            "Saved record for Tomato pot · Recorded by the grower",
        )


if __name__ == "__main__":
    unittest.main()
