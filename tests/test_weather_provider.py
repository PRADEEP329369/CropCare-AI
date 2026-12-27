import json
import unittest
from datetime import datetime, timezone
from urllib.error import HTTPError, URLError
from unittest.mock import patch

from backend.weather_provider import (
    OpenMeteoProvider,
    WeatherProviderError,
)


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, _limit):
        return json.dumps(self.payload).encode("utf-8")


class WeatherProviderTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 26, 12, 0, tzinfo=timezone.utc)
        self.payload = {
            "current_units": {
                "temperature_2m": "°C",
                "relative_humidity_2m": "%",
                "rain": "mm",
            },
            "current": {
                "time": "2026-12-26T11:45",
                "temperature_2m": 21.2,
                "relative_humidity_2m": 81,
                "rain": 0.4,
            }
        }

    def provider(self, payload=None, opener=None):
        return OpenMeteoProvider(
            clock=lambda: self.now,
            opener=opener or (
                lambda _request, timeout: FakeResponse(
                    self.payload if payload is None else payload
                )
            ),
        )

    def test_parses_current_model_estimate_and_marks_units(self):
        reading = self.provider().fetch_current(12.3, 77.6)

        self.assertEqual(reading.source, "Open-Meteo")
        self.assertEqual(reading.valid_at_utc, "2026-12-26T11:45:00+00:00")
        self.assertEqual(reading.temperature_c, 21.2)
        self.assertEqual(reading.relative_humidity_percent, 81)
        self.assertEqual(reading.rainfall_mm, 0.4)
        self.assertEqual(reading.data_kind, "model_estimate")
        self.assertEqual(reading.quality_status, "available")

    def test_missing_value_is_partial_not_zero(self):
        payload = {
            **self.payload,
            "current": {**self.payload["current"], "rain": None},
        }

        reading = self.provider(payload).fetch_current(12.3, 77.6)

        self.assertIsNone(reading.rainfall_mm)
        self.assertEqual(reading.quality_status, "partial")

    def test_stale_current_data_is_marked_stale(self):
        payload = {
            "current_units": self.payload["current_units"],
            "current": {
                **self.payload["current"],
                "time": "2026-12-26T08:00",
            }
        }

        reading = self.provider(payload).fetch_current(12.3, 77.6)

        self.assertEqual(reading.quality_status, "stale")

    def test_invalid_humidity_is_rejected(self):
        payload = {
            "current_units": self.payload["current_units"],
            "current": {
                **self.payload["current"],
                "relative_humidity_2m": 101,
            }
        }

        with self.assertRaisesRegex(WeatherProviderError, "out-of-range"):
            self.provider(payload).fetch_current(12.3, 77.6)

    def test_unexpected_units_are_rejected(self):
        payload = {
            **self.payload,
            "current_units": {
                **self.payload["current_units"],
                "temperature_2m": "°F",
            },
        }

        with self.assertRaisesRegex(WeatherProviderError, "unexpected weather units"):
            self.provider(payload).fetch_current(12.3, 77.6)

    def test_provider_rate_limit_preserves_retry_after(self):
        error = HTTPError(
            "https://api.open-meteo.com",
            429,
            "rate limited",
            {"Retry-After": "30"},
            None,
        )
        provider = self.provider(opener=lambda *_args, **_kwargs: (_ for _ in ()).throw(error))

        with self.assertRaises(WeatherProviderError) as raised:
            provider.fetch_current(12.3, 77.6)

        self.assertEqual(raised.exception.status_code, 429)
        self.assertEqual(raised.exception.retry_after_seconds, 30)

    def test_network_timeout_is_reported_without_provider_details(self):
        provider = self.provider(
            opener=lambda *_args, **_kwargs: (_ for _ in ()).throw(
                URLError("private transport detail")
            )
        )

        with self.assertRaises(WeatherProviderError) as raised:
            provider.fetch_current(12.3, 77.6)

        self.assertEqual(raised.exception.status_code, 503)
        self.assertNotIn("private transport detail", str(raised.exception))

    def test_paid_api_key_is_server_side_and_not_in_error_message(self):
        captured = {}

        def opener(request, timeout):
            captured["url"] = request.full_url
            raise URLError("unavailable")

        provider = self.provider(opener=opener)
        with patch.dict(
            "os.environ",
            {"CROPCARE_OPEN_METEO_API_KEY": "server-only-test-key"},
        ):
            with self.assertRaises(WeatherProviderError) as raised:
                provider.fetch_current(12.3, 77.6)

        self.assertIn("server-only-test-key", captured["url"])
        self.assertNotIn("server-only-test-key", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
