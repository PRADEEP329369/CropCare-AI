import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from typing import Protocol


MAX_CURRENT_DATA_AGE = timedelta(hours=3)
MAX_FUTURE_SKEW = timedelta(minutes=15)


class WeatherProviderError(Exception):
    def __init__(self, message, status_code=503, retry_after_seconds=None):
        super().__init__(message)
        self.status_code = status_code
        self.retry_after_seconds = retry_after_seconds


@dataclass(frozen=True)
class WeatherReading:
    source: str
    valid_at_utc: str
    temperature_c: float | None
    relative_humidity_percent: float | None
    rainfall_mm: float | None
    data_kind: str
    quality_status: str

    def as_record(self):
        return {
            "source": self.source,
            "valid_at_utc": self.valid_at_utc,
            "temperature_c": self.temperature_c,
            "relative_humidity_percent": self.relative_humidity_percent,
            "rainfall_mm": self.rainfall_mm,
            "data_kind": self.data_kind,
            "quality_status": self.quality_status,
        }


class WeatherProvider(Protocol):
    def fetch_current(
        self,
        latitude: float,
        longitude: float,
    ) -> WeatherReading:
        ...


def _retry_after_seconds(value):
    if not value:
        return None
    try:
        return max(0, int(value))
    except ValueError:
        try:
            retry_at = parsedate_to_datetime(value)
        except (TypeError, ValueError, OverflowError):
            return None
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=timezone.utc)
        return max(0, int((retry_at - datetime.now(timezone.utc)).total_seconds()))


def _parse_number(value, field, minimum=None, maximum=None):
    if value is None:
        return None
    if isinstance(value, bool):
        raise WeatherProviderError(
            f"The weather provider returned an invalid {field} value.",
            status_code=502,
        )
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise WeatherProviderError(
            f"The weather provider returned an invalid {field} value.",
            status_code=502,
        ) from error
    if not math.isfinite(number):
        raise WeatherProviderError(
            f"The weather provider returned an invalid {field} value.",
            status_code=502,
        )
    if minimum is not None and number < minimum:
        raise WeatherProviderError(
            f"The weather provider returned an out-of-range {field} value.",
            status_code=502,
        )
    if maximum is not None and number > maximum:
        raise WeatherProviderError(
            f"The weather provider returned an out-of-range {field} value.",
            status_code=502,
        )
    return number


class OpenMeteoProvider:
    """Fetch a current model estimate without persisting precise coordinates."""

    source = "Open-Meteo"

    def __init__(self, timeout_seconds=8, clock=None, opener=None):
        self.timeout_seconds = timeout_seconds
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.opener = opener or urlopen

    def _endpoint(self):
        api_key = os.environ.get("CROPCARE_OPEN_METEO_API_KEY")
        if api_key:
            return "https://customer-api.open-meteo.com/v1/forecast", api_key
        return "https://api.open-meteo.com/v1/forecast", None

    def _request_json(self, url):
        request = Request(
            url,
            headers={"Accept": "application/json", "User-Agent": "CropCare-AI/2"},
        )
        try:
            with self.opener(request, timeout=self.timeout_seconds) as response:
                payload = response.read(1024 * 1024 + 1)
        except HTTPError as error:
            if error.code == 429:
                raise WeatherProviderError(
                    "Open-Meteo rate limit reached.",
                    status_code=429,
                    retry_after_seconds=_retry_after_seconds(
                        (error.headers or {}).get("Retry-After")
                    ),
                ) from error
            raise WeatherProviderError(
                "Open-Meteo did not provide weather data.",
                status_code=503,
            ) from error
        except (URLError, TimeoutError, OSError) as error:
            raise WeatherProviderError(
                "Open-Meteo is temporarily unavailable.",
                status_code=503,
            ) from error

        if len(payload) > 1024 * 1024:
            raise WeatherProviderError(
                "Open-Meteo returned an unexpectedly large response.",
                status_code=502,
            )
        try:
            decoded = json.loads(payload)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise WeatherProviderError(
                "Open-Meteo returned an invalid response.",
                status_code=502,
            ) from error
        if not isinstance(decoded, dict):
            raise WeatherProviderError(
                "Open-Meteo returned an invalid response.",
                status_code=502,
            )
        return decoded

    def fetch_current(self, latitude, longitude):
        endpoint, api_key = self._endpoint()
        parameters = {
            "latitude": f"{latitude:.1f}",
            "longitude": f"{longitude:.1f}",
            "current": (
                "temperature_2m,relative_humidity_2m,rain"
            ),
            "temperature_unit": "celsius",
            "precipitation_unit": "mm",
            "timezone": "UTC",
        }
        if api_key:
            parameters["apikey"] = api_key
        payload = self._request_json(
            f"{endpoint}?{urlencode(parameters)}"
        )
        current = payload.get("current")
        current_units = payload.get("current_units")
        if not isinstance(current, dict) or not isinstance(current_units, dict):
            raise WeatherProviderError(
                "Open-Meteo did not return current weather values and units.",
                status_code=502,
            )
        if (
            current_units.get("temperature_2m") != "°C"
            or current_units.get("relative_humidity_2m") != "%"
            or current_units.get("rain") != "mm"
        ):
            raise WeatherProviderError(
                "Open-Meteo returned unexpected weather units.",
                status_code=502,
            )
        try:
            valid_at = datetime.fromisoformat(
                str(current["time"]).replace("Z", "+00:00")
            )
        except (KeyError, TypeError, ValueError) as error:
            raise WeatherProviderError(
                "Open-Meteo returned an invalid weather timestamp.",
                status_code=502,
            ) from error
        if valid_at.tzinfo is None:
            valid_at = valid_at.replace(tzinfo=timezone.utc)
        valid_at = valid_at.astimezone(timezone.utc)

        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("The provider clock must return a timezone-aware time.")
        now = now.astimezone(timezone.utc)
        age = now - valid_at
        if age < -MAX_FUTURE_SKEW:
            raise WeatherProviderError(
                "Open-Meteo returned a future weather timestamp.",
                status_code=502,
            )

        temperature = _parse_number(
            current.get("temperature_2m"),
            "temperature",
        )
        humidity = _parse_number(
            current.get("relative_humidity_2m"),
            "relative humidity",
            minimum=0,
            maximum=100,
        )
        rainfall = _parse_number(
            current.get("rain"),
            "rainfall",
            minimum=0,
        )

        if age > MAX_CURRENT_DATA_AGE:
            quality_status = "stale"
        elif None in (temperature, humidity, rainfall):
            quality_status = "partial"
        else:
            quality_status = "available"

        return WeatherReading(
            source=self.source,
            valid_at_utc=valid_at.isoformat(),
            temperature_c=temperature,
            relative_humidity_percent=humidity,
            rainfall_mm=rainfall,
            data_kind="model_estimate",
            quality_status=quality_status,
        )
