import os
import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import HTTPException
from pydantic import ValidationError

import backend.main as api
import database
from database_migrations import migrate_database


class CareTaskApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "care-tasks.db")
        sqlite3.connect(self.database_path).close()
        migrate_database(self.database_path)
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_create_update_list_and_delete_care_task(self):
        response = api.add_care_task(
            api.CareTaskCreate(
                title="Inspect tomato leaves",
                crop="Tomato",
                task_type="inspection",
                due_at_utc="2027-01-03T10:30:00+05:30",
                description="Check for visible leaf spots.",
            )
        )
        task = response["task"]
        task_id = task["id"]
        self.assertEqual(task["title"], "Inspect tomato leaves")
        self.assertEqual(task["due_at_utc"], "2027-01-03T05:00:00+00:00")
        self.assertFalse(task["completed"])

        updated = api.edit_care_task(
            task_id,
            api.CareTaskUpdate(
                completed=True,
                title="Inspect tomato plant",
            ),
        )
        self.assertTrue(updated["task"]["completed"])

        listed = api.list_care_tasks()
        self.assertEqual(len(listed["tasks"]), 1)
        self.assertEqual(listed["tasks"][0]["title"], "Inspect tomato plant")

        deleted = api.remove_care_task(task_id)
        self.assertEqual(deleted["task_id"], task_id)
        self.assertEqual(api.list_care_tasks()["tasks"], [])
        with self.assertRaises(HTTPException) as missing:
            api.remove_care_task(task_id)
        self.assertEqual(missing.exception.status_code, 404)

    def test_rejects_invalid_and_timezone_naive_task_data(self):
        task = api.CareTaskCreate(
            title="Water plants",
            crop="Tomato",
            task_type="watering",
            due_at_utc="2027-01-03T10:30:00",
        )
        with self.assertRaises(HTTPException) as naive_timestamp:
            api.add_care_task(task)
        self.assertEqual(naive_timestamp.exception.status_code, 422)

        with self.assertRaises(ValidationError):
            api.CareTaskCreate(
                title="Use unlisted schedule",
                crop="Tomato",
                task_type="automatic_diagnosis",
                due_at_utc="2027-01-03T10:30:00+00:00",
            )

    def test_notifications_come_from_saved_scans_and_real_tasks(self):
        database.save_prediction("Tomato", "Early blight", "81.25%")
        scan_id = database.get_history()[0][0]
        due_at = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        task = api.add_care_task(
            api.CareTaskCreate(
                title="Inspect leaves",
                crop="Tomato",
                task_type="inspection",
                due_at_utc=due_at,
            )
        )["task"]

        generated = api.list_notifications()
        self.assertEqual(len(generated["notifications"]), 2)
        self.assertEqual(generated["unread_count"], 2)
        sources = {
            (item["source_type"], item["source_id"])
            for item in generated["notifications"]
        }
        self.assertEqual(
            sources,
            {("scan", scan_id), ("care_task", task["id"])},
        )

        api.update_notification(
            "scan",
            scan_id,
            api.NotificationReadUpdate(is_read=True),
        )
        self.assertEqual(api.list_notifications()["unread_count"], 1)
        self.assertEqual(api.read_all_notifications()["updated_count"], 2)
        self.assertEqual(api.list_notifications()["unread_count"], 0)
        self.assertEqual(api.clear_notifications()["cleared_count"], 2)
        self.assertEqual(api.list_notifications()["notifications"], [])


if __name__ == "__main__":
    unittest.main()
