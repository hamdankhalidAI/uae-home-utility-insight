"""Historical hourly temperatures from Open-Meteo, cached on disk."""

import hashlib
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import urlopen
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from utility_insight.config import WEATHER_CACHE_DIR
from utility_insight.core.analysis import compare_with_weather
from utility_insight.core.errors import InsightError
from utility_insight.core.models import Reading
from utility_insight.core.parsing import parse_hour, utc

ENDPOINT = "https://archive-api.open-meteo.com/v1/archive"
SOURCE = "Open-Meteo historical reanalysis (hourly temperature)"
MAX_DAYS = 366

HourlyTemperatures = dict[str, float | None]  # local "YYYY-MM-DDTHH:MM" -> °C


@dataclass(frozen=True)
class Location:
    """Coordinates and time zone that the user has confirmed."""

    latitude: float
    longitude: float
    timezone: str

    @property
    def zone(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


def confirm_location(latitude: Any, longitude: Any, timezone: Any, confirmed: bool) -> Location:
    """Validate a location. No coordinates are sent anywhere until confirmed."""
    if not confirmed:
        raise InsightError(
            "Confirm the coordinates and time zone correspond to the reading location."
        )
    try:
        location = Location(float(latitude), float(longitude), timezone)
        coordinates_valid = abs(location.latitude) <= 90 and abs(location.longitude) <= 180
        if not coordinates_valid or not math.isfinite(location.latitude + location.longitude):
            raise ValueError
        _ = location.zone
    except (ValueError, TypeError, ZoneInfoNotFoundError) as exc:
        raise InsightError("Provide valid coordinates and an IANA time zone.") from exc
    return location


def weather_for_readings(
    readings: list[Reading], location: Location, cache_dir: Path = WEATHER_CACHE_DIR
) -> dict[str, Any]:
    """Return temperatures for the hours that have readings."""
    times = [parse_hour(reading.timestamp) for reading in readings]
    if any(moment.utcoffset() != moment.astimezone(location.zone).utcoffset() for moment in times):
        raise InsightError("Reading offsets do not match the confirmed time zone for their dates.")
    stamps = sorted(
        {reading.timestamp for reading in readings}, key=lambda stamp: utc(parse_hour(stamp))
    )
    dates = [moment.date() for moment in times]
    result, hourly = _collect(location, min(dates), max(dates), stamps, cache_dir)
    comparison = compare_with_weather(readings, _daily_averages(hourly))
    return {**result, "has_readings": True, "comparison": comparison}


def weather_for_dates(
    location: Location, start: Any, end: Any, cache_dir: Path = WEATHER_CACHE_DIR
) -> dict[str, Any]:
    """Return temperatures for every hour of an inclusive date range."""
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if not 0 <= (last - first).days < MAX_DAYS:
            raise ValueError
    except (ValueError, TypeError) as exc:
        raise InsightError("Select a valid start and end date within a 366-day range.") from exc
    days = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
    stamps = [
        datetime.combine(day, time(hour), tzinfo=location.zone).isoformat()
        for day in days
        for hour in range(24)
    ]
    result, _ = _collect(location, first, last, stamps, cache_dir)
    return {
        **result,
        "has_readings": False,
        "comparison": "Weather only — load or generate readings to compare consumption.",
    }


def _collect(
    location: Location, start: date, end: date, stamps: list[str], cache_dir: Path
) -> tuple[dict[str, Any], HourlyTemperatures]:
    hourly, cached = _load(location, start, end, cache_dir)
    matched = [
        {
            "timestamp": stamp,
            "temperature_c": hourly.get(parse_hour(stamp).strftime("%Y-%m-%dT%H:%M")),
        }
        for stamp in stamps
    ]
    result = {
        "hourly": matched,
        "missing_hours": sum(hour["temperature_c"] is None for hour in matched),
        "matched_weather_days": len(_daily_averages(hourly)),
        "cached": cached,
        "source": SOURCE,
        "start": start.isoformat(),
        "end": end.isoformat(),
    }
    return result, hourly


def _load(
    location: Location, start: date, end: date, cache_dir: Path
) -> tuple[HourlyTemperatures, bool]:
    """Return temperatures, and whether they came from the cache."""
    parameters = {
        "latitude": location.latitude,
        "longitude": location.longitude,
        "start_date": start.isoformat(),
        "end_date": end.isoformat(),
        "hourly": "temperature_2m",
        "timezone": location.timezone,
    }
    key = hashlib.sha256(json.dumps(parameters, sort_keys=True).encode()).hexdigest()
    cache_file = cache_dir / f"{key}.json"
    try:
        return _parse(json.loads(cache_file.read_text())), True
    except (OSError, ValueError, KeyError, TypeError):
        pass  # no usable cache, so download instead

    try:
        with urlopen(f"{ENDPOINT}?{urlencode(parameters)}", timeout=15) as response:
            payload = json.load(response)
        hourly = _parse(payload)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise InsightError(
            "Weather unavailable. Check connectivity, dates, location, or try again later."
        ) from exc
    cache_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(payload))
    cache_file.chmod(0o600)  # coordinates are private
    return hourly, False


def _parse(payload: dict[str, Any]) -> HourlyTemperatures:
    times, temperatures = payload["hourly"]["time"], payload["hourly"]["temperature_2m"]
    if not times:
        raise ValueError("The weather service returned no hours.")
    return dict(zip(times, temperatures, strict=True))


def _daily_averages(hourly: HourlyTemperatures) -> dict[str, float]:
    by_day: dict[str, list[float]] = defaultdict(list)
    for stamp, value in hourly.items():
        if value is not None:
            by_day[stamp[:10]].append(value)
    return {day: sum(values) / len(values) for day, values in by_day.items() if len(values) >= 24}
