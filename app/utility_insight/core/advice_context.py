"""Build the summary that is sent to the AI model.

This module is the privacy boundary. Only the fields listed here can leave the
machine, so names, addresses, account numbers and free text are never included.
"""

import re
from collections import Counter
from datetime import date
from decimal import Decimal
from typing import Any

from utility_insight.core.analysis import check_nights
from utility_insight.core.errors import InsightError
from utility_insight.core.models import SIMULATED, UNITS, USER_PROVIDED, UTILITIES, Reading
from utility_insight.core.parsing import parse_number
from utility_insight.core.readings import complete_daily_totals, group_by_utility, has_gaps
from utility_insight.core.simulation import EVENTS

NUMERIC_FIELDS = (
    "days",
    "current_charges",
    *(
        f"{utility}_{name}"
        for utility in UTILITIES
        for name in (
            "consumption",
            "total",
            "green_quantity",
            "red_quantity",
            "green_rate",
            "red_rate",
            "before_vat",
            "vat",
        )
    ),
)
DATE_FIELDS = ("period_start", "period_end")
CHANGE_FIELDS = ("electricity_yoy", "water_yoy")
DATE_PATTERN = r"\s*(?:\d{1,2}\s+[A-Za-z]{3}\s+\d{2,4}|\d{4}-\d{2}-\d{2})\s*"
CHANGE_PATTERN = r"\s*(?:up|down)\s+\d+(?:\.\d+)?%\s*"

NO_WEATHER = {"status": "unavailable or not requested"}


def clean_bill(bill: Any) -> dict[str, str | None]:
    """Keep only known utility facts whose format can be verified."""
    if not isinstance(bill, dict):
        raise InsightError("Invalid bill review data.")
    cleaned: dict[str, str | None] = {}
    for name in NUMERIC_FIELDS:
        value = bill.get(name)
        if value is None or not str(value).strip():
            continue
        try:
            cleaned[name] = str(parse_number(value, name))
        except InsightError:
            cleaned[name] = None
    for names, pattern in ((DATE_FIELDS, DATE_PATTERN), (CHANGE_FIELDS, CHANGE_PATTERN)):
        for name in names:
            value = bill.get(name)
            if isinstance(value, str) and re.fullmatch(pattern, value, re.I):
                cleaned[name] = value.strip()
    return cleaned


def build_context(
    readings: list[Reading],
    bill: dict[str, Any],
    checks: list[dict[str, str]],
    weather: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble the only data the AI model receives."""
    facts = clean_bill(bill)
    if not readings and not facts:
        raise InsightError("Upload and review a bill or load hourly readings first.")
    return {
        "bill": facts,
        "bill_status": "Reviewed values; verify against source. "
        "Historical charts do not provide exact monthly or hourly data.",
        "reconciliation": [
            {"check": check["label"], "status": check["status"]} for check in checks
        ],
        "readings": _summarise_readings(readings) if readings else None,
        "weather": _summarise_weather(weather) if readings else NO_WEATHER,
    }


def _summarise_readings(readings: list[Reading]) -> dict[str, Any]:
    source = readings[0].source
    warning = "Synthetic values and injected events are test data, not household observations."
    return {
        "source": source,
        "simulation_warning": warning if source == SIMULATED else None,
        "utilities": {
            utility: _summarise_utility(utility, rows, source)
            for utility, rows in group_by_utility(readings).items()
        },
    }


def _summarise_utility(utility: str, rows: list[Reading], source: str) -> dict[str, Any]:
    daily = complete_daily_totals(rows)
    gaps = has_gaps(rows)
    largest = sorted(rows, key=lambda row: parse_number(row.value, "Reading"), reverse=True)[:3]
    summary: dict[str, Any] = {
        "unit": UNITS[utility],
        "interval_count": len(rows),
        "first_interval": rows[0].timestamp,
        "last_interval": rows[-1].timestamp,
        "has_gaps": gaps,
        "night_check": check_nights(rows),
        "complete_days": len(daily),
        "recent_daily_totals": [{"date": day, "total": str(usage)} for day, usage in daily[-14:]],
        "largest_hourly_intervals": [
            {"timestamp": row.timestamp, "consumption": row.value} for row in largest
        ],
    }
    if source == USER_PROVIDED and not gaps:
        if comparison := _compare_recent_days(daily):
            summary["recent_comparison"] = comparison
    if source == SIMULATED:
        summary["injected_events"] = dict(Counter(r.event for r in rows if r.event in EVENTS))
    return summary


def _compare_recent_days(daily: list[tuple[str, Decimal]]) -> dict[str, str] | None:
    """Compare the latest three days with the previous four, if unbroken."""
    week = daily[-7:]
    if len(week) < 7:
        return None
    if (date.fromisoformat(week[-1][0]) - date.fromisoformat(week[0][0])).days != 6:
        return None
    usage = [value for _, value in week]
    return {
        "earlier_4_day_average": str(sum(usage[:4], Decimal(0)) / 4),
        "latest_3_day_average": str(sum(usage[4:], Decimal(0)) / 3),
        "description": "Same reading series, not a year-over-year comparison; "
        "affected by occupancy and weather.",
    }


def _summarise_weather(weather: dict[str, Any] | None) -> dict[str, Any]:
    if not weather or not weather.get("has_readings"):
        return NO_WEATHER
    temperatures = [
        hour["temperature_c"] for hour in weather["hourly"] if hour["temperature_c"] is not None
    ]
    if not temperatures:
        return NO_WEATHER
    return {
        "status": "matched historical reanalysis, not proof of causation",
        "hours": len(temperatures),
        "missing_hours": weather.get("missing_hours"),
        "minimum_c": min(temperatures),
        "maximum_c": max(temperatures),
        "comparison": weather.get("comparison"),
    }
