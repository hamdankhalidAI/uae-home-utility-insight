"""Generate synthetic hourly readings that add up to a bill's consumption.

The hourly shapes are illustrative assumptions, not measurements. Every
generated reading is labelled "simulated" so it is never mistaken for real data.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

from utility_insight.core.errors import InsightError
from utility_insight.core.models import ELECTRICITY, SIMULATED, WATER, Reading
from utility_insight.core.parsing import parse_hour, parse_number, utc

SCENARIOS = (
    "none",
    "night_water_leak",
    "night_elec_increase",
    "both",
    "temperature_increase",
    "party_spike",
)
# Labels that the scenarios attach to the hours they change.
EVENTS = frozenset(SCENARIOS) - {"none", "both"}

DAYS = 7
HOURS = DAYS * 24
MAX_HOURS = 24 * 366
ANOMALY_START = 4 * 24  # anomalies begin after four normal days
PARTY_DAY = 5  # zero-based, so the sixth day
NIGHT_HOURS = range(1, 5)
COOLING_HOURS = range(8, 23)
GARDEN_HOUR = 5
COMFORT_TEMPERATURE = Decimal(24)
ALLOCATION_STEP = Decimal("0.00000001")


def _decimals(text: str) -> tuple[Decimal, ...]:
    return tuple(Decimal(part) for part in text.split())


# Relative weight of each hour of the day, from 00:00 to 23:00.
ELECTRICITY_PROFILE = _decimals(
    "0.55 0.48 0.44 0.42 0.42 0.45 0.55 0.65 0.72 0.80 0.86 0.92 "
    "0.98 1.00 1.00 1.03 1.10 1.25 1.60 1.85 1.95 1.90 1.70 1.10"
)
WATER_PROFILE = _decimals(
    "0.08 0.02 0.02 0.02 0.03 0.50 1.50 2.20 1.80 0.75 0.35 0.35 "
    "0.40 0.40 0.40 0.40 0.45 0.55 0.75 1.50 1.85 1.65 1.10 0.30"
)
WATER_WITHOUT_GARDEN = Decimal("0.03")
# The party rises, peaks and fades between 18:00 and 24:00.
PARTY_RAMP = dict(zip(range(18, 24), _decimals("0.35 0.65 1.00 1.25 0.90 0.45"), strict=True))

Temperatures = dict[str, Any]  # ISO timestamp -> degrees Celsius


@dataclass
class _Hour:
    index: int
    time: datetime
    above_comfort: Decimal  # degrees above the comfort temperature; 0 if unknown


def simulate_week(
    end: Any,
    days: Any,
    electricity: Any,
    water: Any,
    scenario: str = "none",
    temperatures: Temperatures | None = None,
    garden: bool = True,
) -> list[Reading]:
    """Simulate the last seven days of a bill, scaled from the bill's totals."""
    end_time = _parse_bill_end(end)
    bill_days = parse_number(days, "Bill days")
    if not 7 <= bill_days <= 366:
        raise InsightError("Bill period must have at least seven days.")

    totals = {}
    for utility, bill_total in ((ELECTRICITY, electricity), (WATER, water)):
        if str(bill_total or "").strip():
            consumption = parse_number(bill_total, f"{utility.capitalize()} total")
            totals[utility] = consumption * Decimal(DAYS) / bill_days
    if not totals:
        raise InsightError("Provide at least one bill consumption total.")

    start = end_time - timedelta(days=DAYS)
    return simulate(start.isoformat(), end_time.isoformat(), totals, scenario, temperatures, garden)


def simulate(
    start: str,
    end: str,
    totals: dict[str, Decimal],
    scenario: str = "none",
    temperatures: Temperatures | None = None,
    garden: bool = True,
) -> list[Reading]:
    """Spread each utility's total over the period, then add the scenario.

    Scenario increases come on top of the total; the result is not rescaled.
    """
    first_hour, hour_count = _parse_period(start, end)
    _check_scenario(scenario, hour_count, temperatures)
    hours = _build_hours(first_hour, hour_count, temperatures)

    readings = []
    for utility, consumption in totals.items():
        weights = [_weight(utility, hour, garden) for hour in hours]
        hourly_average = consumption / Decimal(hour_count)
        for hour, value in zip(hours, _allocate(consumption, weights), strict=True):
            extra, event = _scenario_increase(scenario, utility, hour, hourly_average)
            if event:
                value += extra
            readings.append(Reading(hour.time.isoformat(), utility, str(value), SIMULATED, event))
    return readings


def _parse_bill_end(end: Any) -> datetime:
    try:
        moment = datetime.fromisoformat(end.replace("Z", "+00:00"))
        if moment.utcoffset() is None or moment.time() != datetime.min.time():
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise InsightError("Bill period end must be a midnight ISO timestamp with offset.") from exc
    return moment


def _parse_period(start: str, end: str) -> tuple[datetime, int]:
    first_hour = parse_hour(start)
    duration = utc(parse_hour(end)) - utc(first_hour)
    hour_count, remainder = divmod(duration, timedelta(hours=1))
    if remainder or not 24 <= hour_count <= MAX_HOURS:
        raise InsightError("Simulation period must be 24–8784 whole hours.")
    return first_hour, hour_count


def _check_scenario(scenario: str, hour_count: int, temperatures: Temperatures | None) -> None:
    if scenario not in SCENARIOS:
        raise InsightError("Unknown simulation scenario.")
    if scenario != "none" and hour_count != HOURS:
        raise InsightError("Test scenarios require exactly seven days.")
    if scenario == "temperature_increase" and temperatures is None:
        raise InsightError("The temperature increase scenario requires matched hourly weather.")


def _build_hours(start: datetime, count: int, temperatures: Temperatures | None) -> list[_Hour]:
    times = [start + timedelta(hours=index) for index in range(count)]
    if temperatures is None:
        return [_Hour(index, time, Decimal(0)) for index, time in enumerate(times)]

    by_time = {
        utc(parse_hour(stamp)): _parse_temperature(value) for stamp, value in temperatures.items()
    }
    if any(utc(time) not in by_time for time in times):
        raise InsightError("Missing matched hourly temperatures; no values were invented.")
    return [
        _Hour(index, time, max(Decimal(0), by_time[utc(time)] - COMFORT_TEMPERATURE))
        for index, time in enumerate(times)
    ]


def _parse_temperature(value: Any) -> Decimal:
    try:
        temperature = Decimal(str(value))
        if not temperature.is_finite() or not -90 <= temperature <= 65:
            raise ValueError
    except (InvalidOperation, ValueError) as exc:
        raise InsightError("Invalid temperature.") from exc
    return temperature


def _weight(utility: str, hour: _Hour, garden: bool) -> Decimal:
    clock = hour.time.hour
    if utility == WATER:
        if clock == GARDEN_HOUR and not garden:
            return WATER_WITHOUT_GARDEN
        return WATER_PROFILE[clock]
    weight = ELECTRICITY_PROFILE[clock]
    if clock in COOLING_HOURS:
        weight += hour.above_comfort * Decimal("0.04")  # air conditioning
    return weight


def _allocate(consumption: Decimal, weights: list[Decimal]) -> list[Decimal]:
    """Split a total by weight. The last hour absorbs the rounding error."""
    weight_total = sum(weights, Decimal(0))
    values = []
    running_weight = allocated = Decimal(0)
    for index, weight in enumerate(weights):
        running_weight += weight
        if index == len(weights) - 1:
            target = consumption
        else:
            target = (consumption * running_weight / weight_total).quantize(ALLOCATION_STEP)
            target = min(consumption, target)
        values.append(target - allocated)
        allocated = target
    return values


def _scenario_increase(
    scenario: str, utility: str, hour: _Hour, average: Decimal
) -> tuple[Decimal, str]:
    """Return the extra consumption and event label for one hour."""
    clock = hour.time.hour
    in_anomaly_days = hour.index >= ANOMALY_START

    if in_anomaly_days and clock in NIGHT_HOURS:
        if utility == WATER and scenario in ("night_water_leak", "both"):
            return max(average * 2, Decimal("0.02")), "night_water_leak"
        if utility == ELECTRICITY and scenario in ("night_elec_increase", "both"):
            return max(average, Decimal("0.25")), "night_elec_increase"

    if scenario == "temperature_increase" and utility == ELECTRICITY:
        if in_anomaly_days and clock in COOLING_HOURS and hour.above_comfort > 0:
            return average * hour.above_comfort * Decimal("0.065"), "temperature_increase"

    if scenario == "party_spike" and hour.index // 24 == PARTY_DAY and clock in PARTY_RAMP:
        share = Decimal(1) if utility == ELECTRICITY else Decimal("0.6")
        return average * PARTY_RAMP[clock] * share, "party_spike"

    return Decimal(0), ""
