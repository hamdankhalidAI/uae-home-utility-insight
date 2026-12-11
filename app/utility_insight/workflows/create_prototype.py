"""Workflow: create a simulated week of readings, with charts.

1. Fetch real temperatures for the last seven days of the bill.
2. Simulate a normal week, and the same week with the chosen scenario.
3. Save both as CSV files and draw the charts.
"""

from dataclasses import asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from utility_insight.config import OUTBOX_DIR
from utility_insight.core.errors import InsightError
from utility_insight.core.simulation import DAYS, simulate_week
from utility_insight.reports.hourly_chart import draw_hourly_chart
from utility_insight.reports.overview_chart import draw_overview
from utility_insight.services import weather
from utility_insight.services.reading_files import (
    next_prototype_files,
    write_readings,
    write_weather,
)


def create_prototype(
    *,
    end: Any,
    days: Any,
    electricity: Any,
    water: Any,
    scenario: str,
    garden: bool,
    location: weather.Location,
    outbox: Path = OUTBOX_DIR,
) -> dict[str, Any]:
    """Run the workflow and return the test readings and the files created."""
    matched = _fetch_weather(end, location)
    temperatures = {hour["timestamp"]: hour["temperature_c"] for hour in matched["hourly"]}
    baseline = simulate_week(end, days, electricity, water, "none", temperatures, garden)
    test = simulate_week(end, days, electricity, water, scenario, temperatures, garden)

    files = next_prototype_files(outbox)
    write_readings(files.baseline, baseline)
    write_readings(files.test, test)
    write_weather(files.weather, matched["hourly"])
    draw_overview(files.test, files.overview, files.baseline, files.weather)
    draw_hourly_chart(files.test, files.hourly, files.baseline, files.weather)
    return {
        "readings": [asdict(reading) for reading in test],
        "files": [f"{outbox.name}/{path.name}" for path in files.all()],
        "weather_source": matched["source"],
    }


def _fetch_weather(end: Any, location: weather.Location) -> dict[str, Any]:
    try:
        end_date = datetime.fromisoformat(end.replace("Z", "+00:00")).date()
    except (ValueError, TypeError, AttributeError) as exc:
        raise InsightError("Review the bill period end before generating.") from exc
    first, last = end_date - timedelta(days=DAYS), end_date - timedelta(days=1)
    try:
        matched = weather.weather_for_dates(location, first.isoformat(), last.isoformat())
    except InsightError as exc:
        raise InsightError(f"{exc} Matched weather is required for this test.") from exc
    if matched["missing_hours"]:
        raise InsightError(
            "Matched weather is incomplete; retry later. No temperatures were invented."
        )
    return matched
