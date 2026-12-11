from datetime import datetime
from decimal import Decimal

import pytest
from tests.conftest import BILL_END

from utility_insight.core.errors import InsightError
from utility_insight.core.simulation import simulate_week


def week(scenario="none", temperatures=None, electricity="1200", water="60"):
    return simulate_week(BILL_END, "30", electricity, water, scenario, temperatures)


def of(readings, utility):
    return [reading for reading in readings if reading.utility == utility]


def total(readings):
    return sum(Decimal(reading.value) for reading in readings)


def hour(reading):
    return datetime.fromisoformat(reading.timestamp).hour


def test_week_adds_up_to_seven_days_of_the_bill(temperatures):
    readings = week(temperatures=temperatures(40))
    assert len(readings) == 2 * 168
    assert total(of(readings, "electricity")) == 280
    assert total(of(readings, "water")) == 14


def test_every_reading_is_labelled_simulated():
    assert {reading.source for reading in week("both")} == {"simulated"}


def test_utility_missing_from_the_bill_is_left_out():
    readings = week(water=None)
    assert len(readings) == 168
    assert not of(readings, "water")


def test_heat_moves_electricity_into_the_daytime(temperatures):
    cold = of(week(temperatures=temperatures(20)), "electricity")
    hot = of(week(temperatures=temperatures(40)), "electricity")
    assert Decimal(hot[12].value) > Decimal(cold[12].value)


@pytest.mark.parametrize(
    ("scenario", "hours", "count"),
    [
        ("night_water_leak", range(1, 5), 12),
        ("night_elec_increase", range(1, 5), 12),
        ("both", range(1, 5), 24),
        ("temperature_increase", range(8, 23), 45),
        ("party_spike", range(18, 24), 12),
    ],
)
def test_scenario_only_increases_its_own_hours(temperatures, scenario, hours, count):
    weather = temperatures(34)
    pairs = list(zip(week("none", weather), week(scenario, weather), strict=True))
    changed = [(before, after) for before, after in pairs if after.event]
    assert len(changed) == count
    for before, after in changed:
        assert Decimal(after.value) > Decimal(before.value)
        assert hour(after) in hours
    assert all(before.value == after.value for before, after in pairs if not after.event)


def test_party_rises_and_falls(temperatures):
    weather = temperatures(34)
    pairs = zip(week("none", weather), week("party_spike", weather), strict=True)
    rise = [
        Decimal(after.value) - Decimal(before.value)
        for before, after in pairs
        if after.event and after.utility == "electricity"
    ]
    assert rise[:4] == sorted(rise[:4])
    assert rise[3:] == sorted(rise[3:], reverse=True)


def test_mild_weather_triggers_no_temperature_event(temperatures):
    assert not any(reading.event for reading in week("temperature_increase", temperatures(20)))


def test_missing_temperature_is_never_invented(temperatures):
    weather = temperatures(30)
    weather.pop(next(iter(weather)))
    with pytest.raises(InsightError, match="Missing matched"):
        week(temperatures=weather)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ((BILL_END, "30", "1", "1", "unknown"), "Unknown"),
        ((BILL_END, "30", "1", "1", "temperature_increase"), "requires matched"),
        ((BILL_END, "6", "1", "1"), "at least seven days"),
        ((BILL_END, "30", "", None), "at least one"),
        (("2025-01-08T00:00:00", "30", "1", "1"), "midnight"),
        (("2025-01-08T05:00:00+04:00", "30", "1", "1"), "midnight"),
        ((None, "30", "1", "1"), "midnight"),
    ],
)
def test_invalid_input_is_rejected(arguments, message):
    with pytest.raises(InsightError, match=message):
        simulate_week(*arguments)
