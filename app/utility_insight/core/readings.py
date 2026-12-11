"""Load, validate and group hourly meter readings."""

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from itertools import pairwise
from typing import Any

from utility_insight.core.errors import InsightError
from utility_insight.core.models import (
    ELECTRICITY,
    SOURCES,
    UTILITIES,
    WATER,
    Reading,
)
from utility_insight.core.parsing import parse_hour, parse_number, utc

MAX_READINGS = 200_000
MAX_EVENT_LENGTH = 50
ONE_HOUR = timedelta(hours=1)
REQUIRED_COLUMNS = {"timestamp", "utility", "value", "unit", "kind"}

# Multipliers that convert an accepted unit into kWh or m³.
UNIT_FACTORS = {
    ELECTRICITY: {"kwh": Decimal(1), "wh": Decimal("0.001")},
    WATER: {
        "m3": Decimal(1),
        "m³": Decimal(1),
        "l": Decimal("0.001"),
        "litre": Decimal("0.001"),
        "liter": Decimal("0.001"),
    },
}


@dataclass
class _CsvRow:
    time: datetime
    utility: str
    value: Decimal
    kind: str
    event: str
    source: str


def load_csv(text: str) -> tuple[list[Reading], list[str]]:
    """Return hourly readings and a list of gaps found in an uploaded CSV."""
    reader = csv.DictReader(io.StringIO(text, newline=""))
    if not REQUIRED_COLUMNS.issubset(reader.fieldnames or ()):
        raise InsightError("CSV needs timestamp, utility, value, unit, kind columns.")

    rows_by_utility: dict[str, list[_CsvRow]] = {utility: [] for utility in UTILITIES}
    for line_number, raw in enumerate(reader, start=2):
        if line_number > MAX_READINGS + 2:
            raise InsightError("CSV exceeds 200,000 rows.")
        row = _parse_row(line_number, raw)
        rows_by_utility[row.utility].append(row)

    sources = {row.source for rows in rows_by_utility.values() for row in rows}
    if len(sources) > 1:
        raise InsightError("Do not mix simulated and user-provided readings.")

    readings: list[Reading] = []
    issues: list[str] = []
    for utility, rows in rows_by_utility.items():
        rows.sort(key=lambda row: utc(row.time))
        if len({row.kind for row in rows}) > 1:
            raise InsightError(f"{utility}: do not mix interval and cumulative rows.")
        issues += _find_gaps(utility, rows)
        if rows and rows[0].kind == "cumulative":
            rows = _to_intervals(utility, rows)
        readings += [
            Reading(row.time.isoformat(), utility, str(row.value), row.source, row.event)
            for row in rows
        ]
    if not readings:
        raise InsightError("No complete hourly intervals found.")
    return readings, issues


def _parse_row(line_number: int, raw: dict[str, str | None]) -> _CsvRow:
    def cell(name: str, default: str = "") -> str:
        return (raw.get(name) or default).strip().lower()

    utility, kind, unit = cell("utility"), cell("kind"), cell("unit")
    if utility not in UTILITIES or kind not in ("interval", "cumulative"):
        raise InsightError(f"Row {line_number}: utility or kind is invalid.")
    if unit not in UNIT_FACTORS[utility]:
        raise InsightError(f"Row {line_number}: unit is invalid for {utility}.")
    source = cell("source", "user-provided")
    if source not in SOURCES:
        raise InsightError(f"Row {line_number}: invalid source.")
    return _CsvRow(
        time=parse_hour(raw["timestamp"]),
        utility=utility,
        value=parse_number(raw["value"], f"Row {line_number} value") * UNIT_FACTORS[utility][unit],
        kind=kind,
        event=(raw.get("event") or "")[:MAX_EVENT_LENGTH],
        source=source,
    )


def _find_gaps(utility: str, rows: list[_CsvRow]) -> list[str]:
    issues = []
    for earlier, later in pairwise(rows):
        step = utc(later.time) - utc(earlier.time)
        if step == timedelta(0):
            raise InsightError(f"{utility}: duplicate timestamp.")
        if step == ONE_HOUR:
            continue
        if later.kind == "cumulative":
            raise InsightError(
                f"{utility}: missing cumulative readings; "
                "hourly consumption cannot be reconstructed across the gap."
            )
        issues.append(f"{utility}: missing hourly periods before {later.time.isoformat()}.")
    return issues


def _to_intervals(utility: str, rows: list[_CsvRow]) -> list[_CsvRow]:
    """Turn cumulative meter values into the consumption during each hour."""
    intervals = []
    for earlier, later in pairwise(rows):
        used = later.value - earlier.value
        if used < 0:
            raise InsightError(
                f"{utility}: cumulative meter reading decreased; check reset or rollover."
            )
        intervals.append(
            _CsvRow(earlier.time, utility, used, later.kind, later.event, later.source)
        )
    return intervals


def validate_readings(items: Any) -> list[Reading]:
    """Re-check readings sent back by the browser, which are not trusted."""
    if not isinstance(items, list) or not items or len(items) > MAX_READINGS:
        raise InsightError("Readings are missing or too large.")
    readings: list[Reading] = []
    seen: set[tuple[str, datetime]] = set()
    for item in items:
        if not isinstance(item, dict):
            raise InsightError("Invalid reading source or utility.")
        utility, source = item.get("utility"), item.get("source")
        time = parse_hour(item.get("timestamp"))
        value = parse_number(item.get("value"), "Reading")
        if utility not in UTILITIES or source not in SOURCES:
            raise InsightError("Invalid reading source or utility.")
        if readings and readings[0].source != source:
            raise InsightError("Do not mix simulated and user-provided readings.")
        if (utility, utc(time)) in seen:
            raise InsightError("Duplicate reading.")
        seen.add((utility, utc(time)))
        event = str(item.get("event", ""))[:MAX_EVENT_LENGTH]
        readings.append(Reading(time.isoformat(), utility, str(value), source, event))
    return readings


def group_by_utility(readings: list[Reading]) -> dict[str, list[Reading]]:
    """Return readings in time order. Utilities without readings are left out."""
    groups = {}
    for utility in UTILITIES:
        rows = [reading for reading in readings if reading.utility == utility]
        if rows:
            groups[utility] = sorted(rows, key=lambda row: utc(parse_hour(row.timestamp)))
    return groups


def has_gaps(rows: list[Reading]) -> bool:
    """Whether any hour is missing between time-ordered readings."""
    times = [utc(parse_hour(row.timestamp)) for row in rows]
    return any(later - earlier != ONE_HOUR for earlier, later in pairwise(times))


def total(rows: list[Reading]) -> Decimal:
    """Total consumption across readings."""
    return sum((parse_number(row.value, "Reading") for row in rows), Decimal(0))


def complete_daily_totals(rows: list[Reading]) -> list[tuple[str, Decimal]]:
    """Return (ISO date, total) for each local day that has all 24 hours."""
    by_day: dict[str, list[Reading]] = defaultdict(list)
    for row in rows:
        by_day[parse_hour(row.timestamp).date().isoformat()].append(row)
    return [(day, total(hours)) for day, hours in sorted(by_day.items()) if len(hours) == 24]
