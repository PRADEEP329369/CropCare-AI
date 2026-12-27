import io
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from backend import treatment_recommendations
from database_migrations import migrate_database
from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


class StreamlitRecommendationTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        database_path = os.path.join(self.temp_dir.name, "streamlit-test.db")
        sqlite3.connect(database_path).close()
        self.environment_patch = patch.dict(
            os.environ,
            {"CROPCARE_DB_PATH": database_path},
        )
        self.environment_patch.start()
        self.addCleanup(self.environment_patch.stop)
        migrate_database(database_path)

    def open_detection_page(self, confidence=85.0):
        app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
        self.assertFalse(app.exception, app.exception)
        navigation = app.radio[0]
        navigation.set_value("Disease Detection").run()
        self.assertFalse(app.exception, app.exception)
        image_bytes = io.BytesIO()
        Image.new("RGB", (8, 8), color="green").save(
            image_bytes,
            format="JPEG",
        )
        app.file_uploader[0].upload("test-leaf.jpg", image_bytes.getvalue()).run()
        self.assertFalse(app.exception, app.exception)
        app.session_state["latest_prediction"] = {
            "crop": "Brinjal",
            "disease": "Leaf curl",
            "confidence": confidence,
            "healthy": False,
            "info": {"symptoms": "Possible symptoms."},
        }
        app.run()
        self.assertFalse(app.exception, app.exception)
        return app

    def test_streamlit_uses_shared_service_for_unavailable_results(self):
        app = self.open_detection_page()
        self.assertTrue(
            any(
                element.value == treatment_recommendations.UNAVAILABLE_MESSAGE
                for element in app.info
            )
        )
        self.assertTrue(
            any(
                "not a confirmed diagnosis" in element.value
                for element in app.caption
            )
        )

    def test_streamlit_blocks_low_confidence_recommendations(self):
        app = self.open_detection_page(confidence=59.99)
        self.assertTrue(
            any(
                treatment_recommendations.LOW_CONFIDENCE_MESSAGE
                in element.value
                for element in app.info
            )
        )
        self.assertFalse(
            any(
                element.value == treatment_recommendations.UNAVAILABLE_MESSAGE
                for element in app.info
            )
        )

    def test_streamlit_renders_citations_from_the_shared_catalog(self):
        entry = {
            "category": "prevention",
            "content": "Reviewed prevention recommendation.",
            "review_status": "approved",
            "reviewed_by": "test reviewer",
            "reviewed_at_utc": "2026-12-27T12:00:00+00:00",
            "sources": [{
                "title": "Crop-specific citation",
                "organization": "Agricultural extension",
                "url": "https://example.org/streamlit-source",
                "evidence": "Evidence applies to this crop and disease.",
            }],
        }
        with patch.dict(
            treatment_recommendations.RECOMMENDATION_CATALOG,
            {("Brinjal", "Leaf_curl"): [entry]},
            clear=True,
        ):
            app = self.open_detection_page()

        rendered_markdown = "\n".join(
            element.value for element in app.markdown
        )
        rendered_captions = "\n".join(
            element.value for element in app.caption
        )
        self.assertIn("Reviewed prevention recommendation.", rendered_markdown)
        self.assertIn("Crop-specific citation", rendered_markdown)
        self.assertIn("https://example.org/streamlit-source", rendered_markdown)
        self.assertIn(
            treatment_recommendations.CATALOG_VERSION,
            rendered_captions,
        )

