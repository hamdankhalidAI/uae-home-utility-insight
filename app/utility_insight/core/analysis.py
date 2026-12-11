"""Deterministic insights from hourly readings. No AI is involved here."""

from collections import defaultdict
from datetime import date
from decimal import Decimal
from itertools import pairwise
from typing import Any

from utility_insight.core.errors import InsightError
from utility_insight.core.models import ELECTRICITY, SIMULATED, UNITS, Reading
from utility_insight.core.parsing import parse_hour, parse_number
from utility_insight.core.readings import (
    complete_daily_totals,
    group_by_utility,
    has_gaps,
    total,
)

NIGHT_HOURS = range(1, 5)
RECENT_NIGHTS = 3
MIN_NIGHTS = 7
NIGHT_INCREASE = Decimal("1.5")
SIMILAR_TEMPERATURE = 2  # degrees Celsius
MIN_SIMILAR_DAYS = 7

SIMULATION_NOTE = (
    "SIMULATED DATA: scenario events are injected and are not real household findings. "
    "Scenario increases are added on top of the supplied bill totals."
)


def analyze(readings: list[Reading], bill: dict[str, Any]) -> dict[str, Any]:
    """Summarise usage per utility and compare it with the reviewed bill."""
    utilities = {}
    for utility, rows in group_by_utility(readings).items():
        utilities[utility] = {
            "intervals": len(rows),
            "total": str(total(rows)),
            "unit": UNITS[utility],
            "gaps": has_gaps(rows),
            "projection": estimate_cost(utility, rows, bill),
            "night": check_nights(rows),
        }
    source = readings[0].source
    notes = [SIMULATION_NOTE] if source == SIMULATED else []
    return {"source": source, "utilities": utilities, "notes": notes}


def estimate_cost(utility: str, rows: list[Reading], bill: dict[str, Any]) -> str:
    """Scale the bill's average cost per unit. This is not a tariff calculation."""
    try:
        if has_gaps(rows):
            raise InsightError("missing hourly periods")
        consumption = parse_number(bill.get(f"{utility}_consumption"), "Bill consumption")
        charge = parse_number(bill.get(f"{utility}_total"), "Bill utility total")
        days = parse_number(bill.get("days"), "Bill days")
        if not consumption or not 0 < days <= 366:
            raise InsightError("bill consumption or days is missing or zero")
    except InsightError:
        return (
            "Estimate unavailable: review bill consumption, utility total and days, "
            "and check for missing reading hours."
        )
    projected = total(rows) * days * 24 / Decimal(len(rows))
    estimate = (projected * charge / consumption).quantize(Decimal("0.01"))
    return (
        f"Bill-based estimate: AED {estimate} for {days} days, using the bill’s average cost "
        "per unit including its displayed VAT. Band rates and other charges can change; "
        "this is not an exact bill."
    )


def check_nights(rows: list[Reading]) -> str:
    """Compare the last three nights (01:00–05:00) with the earlier ones."""
    by_night: dict[date, list[Reading]] = defaultdict(list)
    for row in rows:
        time = parse_hour(row.timestamp)
        if time.hour in NIGHT_HOURS:
            by_night[time.date()].append(row)
    nights = sorted(
        (day, total(hours)) for day, hours in by_night.items() if len(hours) == len(NIGHT_HOURS)
    )
    consecutive = all((later - earlier).days == 1 for (earlier, _), (later, _) in pairwise(nights))
    if len(nights) < MIN_NIGHTS or not consecutive:
        return (
            "Insufficient complete consecutive nights (need at least 7) for nighttime comparison."
        )

    usage = [value for _, value in nights]
    earlier_nights, recent_nights = usage[:-RECENT_NIGHTS], usage[-RECENT_NIGHTS:]
    average = sum(earlier_nights, Decimal(0)) / Decimal(len(earlier_nights))
    if average > 0 and all(value > average * NIGHT_INCREASE for value in recent_nights):
        return (
            "Sustained elevated nighttime use: all last 3 nights exceed the earlier-night average "
            "by 50%. Possible explanations include schedule or occupancy changes; investigate, "
            "not proof of a fault."
        )
    return "No sustained elevation detected against the earlier-night average."


def compare_with_weather(readings: list[Reading], daily_temperatures: dict[str, float]) -> str:
    """Compare the latest day's electricity with earlier days of similar heat."""
    rows = group_by_utility(readings).get(ELECTRICITY, [])
    if has_gaps(rows):
        return "Unavailable: electricity readings have gaps."
    daily = complete_daily_totals(rows)
    if not daily or daily[-1][0] not in daily_temperatures:
        return "Unavailable: weather is missing for the latest complete reading day."
    matched = [
        (usage, daily_temperatures[day]) for day, usage in daily if day in daily_temperatures
    ]
    if len(matched) < MIN_SIMILAR_DAYS + 1:
        return "Insufficient matched complete daily readings and weather (need at least 8 days)."
    latest_usage, latest_temperature = matched[-1]
    similar = [
        usage
        for usage, temperature in matched[:-1]
        if abs(temperature - latest_temperature) <= SIMILAR_TEMPERATURE
    ]
    if len(similar) < MIN_SIMILAR_DAYS:
        return "Insufficient earlier days within 2°C of the latest day (need 7)."
    average = (sum(similar, Decimal(0)) / Decimal(len(similar))).quantize(Decimal("0.01"))
    return (
        f"Latest complete day: {latest_usage} kWh; mean of {len(similar)} earlier days "
        f"within 2°C: {average} kWh. Association only; other factors may explain differences."
    )
