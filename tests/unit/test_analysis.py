from datetime import date, timedelta
from decimal import Decimal

import pytest
from tests.conftest import BILL_END

from utility_insight.core.analysis import analyze, compare_with_weather
from utility_insight.core.simulation import simulate, simulate_week

BILL = {
    "days": "28",
    "electricity_consumption": "280",
    "electricity_total": "140",
    "water_consumption": "56",
    "water_total": "28",
}


def week(scenario="none"):
    return simulate_week(BILL_END, "28", "280", "56", scenario)


def test_cost_is_scaled_from_the_bill():
    utilities = analyze(week(), BILL)["utilities"]
    assert "AED 140.00" in utilities["electricity"]["projection"]
    assert "AED 28.00" in utilities["water"]["projection"]


@pytest.mark.parametrize("name", ["days", "electricity_consumption", "electricity_total"])
def test_cost_needs_every_bill_value(name):
    result = analyze(week(), {**BILL, name: ""})
    assert "unavailable" in result["utilities"]["electricity"]["projection"]


def test_cost_is_unavailable_when_hours_are_missing():
    readings = week()
    del readings[10]
    electricity = analyze(readings, BILL)["utilities"]["electricity"]
    assert electricity["gaps"]
    assert "unavailable" in electricity["projection"]


def test_three_high_nights_are_flagged():
    night = analyze(week("night_water_leak"), {})["utilities"]["water"]["night"]
    assert night.startswith("Sustained elevated")
    assert "not proof" in night


def test_normal_nights_are_not_flagged():
    assert "No sustained" in analyze(week(), {})["utilities"]["water"]["night"]


def test_one_day_is_too_little_history():
    assert "Insufficient" in analyze(week()[:24], {})["utilities"]["electricity"]["night"]


def test_simulation_is_clearly_labelled():
    assert "SIMULATED" in analyze(week(), {})["notes"][0]


def test_similar_days_are_compared():
    readings = simulate(
        "2025-01-01T00:00:00+04:00", "2025-01-11T00:00:00+04:00", {"electricity": Decimal(100)}
    )
    weather = {(date(2025, 1, 1) + timedelta(days=day)).isoformat(): 25.0 for day in range(10)}
    assert "mean of 9 earlier days" in compare_with_weather(readings, weather)
    assert "weather is missing" in compare_with_weather(readings, {})
    weather["2025-01-10"] = 40.0
    assert "Insufficient earlier days" in compare_with_weather(readings, weather)
