import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import database
from database_migrations import migrate_database
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class StreamlitOutbreakIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(
            self.temp_dir.name,
            "streamlit-outbreak-test.db",
        )
        sqlite3.connect(self.database_path).close()
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        migrate_database(self.database_path)

    def open_outbreak_page(self):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        self.assertFalse(app.exception, app.exception)
        app.radio[0].set_value("Crop Disease Outbreak Intelligence").run()
        self.assertFalse(app.exception, app.exception)
        return app

    def test_real_page_shows_aggregate_scope_and_insufficient_data(self):
        database.save_prediction("Brinjal", "Early blight", "85.00%")
        connection = database.get_connection()
        connection.execute(
            "UPDATE prediction_history SET recorded_at_utc = NULL"
        )
        connection.commit()
        connection.close()

        app = self.open_outbreak_page()
        visible_text = "\n".join(
            [element.value for element in app.markdown]
            + [element.value for element in app.caption]
            + [element.value for element in app.warning]
            + [element.value for element in app.info]
        )

        self.assertIn(
            "Insufficient geographic and temporal data for outbreak analysis",
            visible_text,
        )
        self.assertIn("AI-predicted observations only", visible_text)
        self.assertNotIn("SYNTHETIC DEMONSTRATION – NOT REAL DATA", visible_text)
        self.assertNotIn("Latitude", visible_text)
        self.assertNotIn("Longitude", visible_text)

    def test_synthetic_page_keeps_prominent_label_and_demo_data_separate(self):
        database.save_prediction("Brinjal", "Early blight", "85.00%")
        app = self.open_outbreak_page()
        app.radio(key="outbreak_dataset").set_value(
            "Synthetic demonstration"
        ).run()
        self.assertFalse(app.exception, app.exception)

        visible_text = "\n".join(
            [element.value for element in app.markdown]
            + [element.value for element in app.caption]
            + [element.value for element in app.subheader]
            + [element.value for element in app.error]
            + [element.value for element in app.info]
        )

        self.assertIn("SYNTHETIC DEMONSTRATION – NOT REAL DATA", visible_text)
        self.assertIn("Synthetic area groupings", visible_text)
        self.assertIn("Synthetic date groupings", visible_text)
        self.assertIn(
            "This research demonstration does not detect or predict outbreaks.",
            visible_text,
        )
        self.assertEqual(len(database.get_history()), 1)


if __name__ == "__main__":
    unittest.main()
