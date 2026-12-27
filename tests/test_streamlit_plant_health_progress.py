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


class StreamlitPlantHealthProgressTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.database_path = os.path.join(
            self.temp_dir.name,
            "streamlit-progress-test.db",
        )
        sqlite3.connect(self.database_path).close()
        self.env_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": self.database_path},
        )
        self.env_patch.start()
        self.addCleanup(self.env_patch.stop)
        migrate_database(self.database_path)

    def open_history_page(self):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        self.assertFalse(app.exception, app.exception)
        app.radio[0].set_value("Plant Health History").run()
        self.assertFalse(app.exception, app.exception)
        return app

    def test_plant_history_is_separate_and_shows_empty_profile_state(self):
        app = self.open_history_page()

        self.assertTrue(
            any(
                "No plant profiles are available." == element.value
                for element in app.info
            )
        )
        self.assertIn("Prediction History", app.radio[0].options)

    def test_selected_plant_shows_history_and_insufficient_message(self):
        plant_id = database.create_plant("Garden plant", "Brinjal")
        database.save_prediction("Brinjal", "Leaf curl", "85.00%")
        scan_id = database.get_history()[0][0]
        self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))
        connection = database.get_connection()
        connection.execute(
            "UPDATE prediction_history SET recorded_at_utc = NULL WHERE id = ?",
            (scan_id,),
        )
        connection.commit()
        connection.close()

        app = self.open_history_page()
        app.selectbox(key="historical_plant_id").select(plant_id).run()
        self.assertFalse(app.exception, app.exception)

        visible_text = "\n".join(
            [element.value for element in app.markdown]
            + [element.value for element in app.text]
            + [element.value for element in app.warning]
        )
        self.assertIn(
            "Insufficient historical observations for comparison.",
            visible_text,
        )
        self.assertIn("Predicted category: Leaf curl", visible_text)
        self.assertIn("Model confidence: 85.00%", visible_text)
        self.assertIn(
            "Recorded time (timezone not recorded):",
            visible_text,
        )
        self.assertIn(
            "not a diagnosis",
            "\n".join(element.value for element in app.caption),
        )

    def test_category_change_remains_historical_and_not_a_forecast(self):
        plant_id = database.create_plant("Garden plant", "Brinjal")
        scan_ids = []
        for disease in ("Leaf curl", "Healthy leaf"):
            database.save_prediction("Brinjal", disease, "85.00%")
            scan_id = database.get_history()[0][0]
            scan_ids.append(scan_id)
            self.assertTrue(database.assign_scan_to_plant(scan_id, plant_id))

        connection = database.get_connection()
        connection.executemany(
            "UPDATE prediction_history SET recorded_at_utc = ? WHERE id = ?",
            [
                ("2026-12-26T10:00:00+00:00", scan_ids[0]),
                ("2026-12-27T10:00:00+00:00", scan_ids[1]),
            ],
        )
        connection.commit()
        connection.close()

        app = self.open_history_page()
        app.selectbox(key="historical_plant_id").select(plant_id).run()
        self.assertFalse(app.exception, app.exception)
        rendered = "\n".join(
            [element.value for element in app.markdown]
            + [element.value for element in app.text]
            + [element.value for element in app.caption]
            + [element.value for element in app.subheader]
        )
        self.assertIn("Historical category changes", rendered)
        self.assertIn("Predicted category changed from", rendered)
        self.assertIn("not a diagnosis or a prediction of future disease progression", rendered)
        self.assertNotIn("forecast", rendered.casefold())
        self.assertNotIn("improved", rendered.casefold())
        self.assertNotIn("worsened", rendered.casefold())


if __name__ == "__main__":
    unittest.main()
