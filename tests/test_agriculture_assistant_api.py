import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from fastapi import HTTPException

import backend.main as api
import database
from database_migrations import migrate_database


class AgricultureAssistantApiTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(self.temp_dir.name, "assistant.db")
        sqlite3.connect(self.database_path).close()
        migrate_database(self.database_path)
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)

    def test_answers_only_from_selected_scan_and_existing_catalog(self):
        database.save_prediction("Tomato", "Early blight", "81.25%")
        scan_id = database.get_history()[0][0]
        response = api.ask_agriculture_assistant(
            api.AgricultureQuestion(
                question="What information is available?",
                scan_id=scan_id,
            )
        )

        self.assertEqual(response["mode"], "offline_catalog")
        self.assertIn("model classified Tomato as Early blight", response["answer"])
        self.assertIn("Brown leaf spots", response["answer"])
        self.assertIn(
            "No verified treatment recommendations are available",
            response["answer"],
        )
        self.assertIn("Saved scan history", response["sources"])

    def test_unmatched_question_is_not_given_a_fabricated_answer(self):
        response = api.ask_agriculture_assistant(
            api.AgricultureQuestion(question="What fertilizer should I use?")
        )

        self.assertEqual(response["mode"], "offline_catalog")
        self.assertIn("did not find a matching disease entry", response["answer"])
        self.assertEqual(response["sources"], [])

    def test_unknown_scan_is_reported_as_not_found(self):
        with self.assertRaises(HTTPException) as missing_scan:
            api.ask_agriculture_assistant(
                api.AgricultureQuestion(
                    question="Explain this scan",
                    scan_id=999,
                )
            )
        self.assertEqual(missing_scan.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
