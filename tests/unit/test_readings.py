import pytest

from utility_insight.core.errors import InsightError
from utility_insight.core.readings import group_by_utility, has_gaps, load_csv, validate_readings

HEADER = "timestamp,utility,value,unit,kind\n"


def row(hour, value="1", utility="water", unit="m3", kind="interval"):
    return f"2025-01-01T{hour:02d}:00:00+04:00,{utility},{value},{unit},{kind}\n"


def item(**changes):
    reading = {
        "timestamp": "2025-01-01T00:00:00+04:00",
        "utility": "water",
        "value": "1",
        "source": "user-provided",
    }
    return {**reading, **changes}


def test_litres_become_cubic_metres():
    readings, _ = load_csv(HEADER + row(0, "1000", unit="L"))
    assert float(readings[0].value) == 1


def test_cumulative_values_become_hourly_use():
    rows = [
        row(hour, value, "electricity", "Wh", "cumulative")
        for hour, value in enumerate(["1000", "1000", "2000"])
    ]
    readings, issues = load_csv(HEADER + "".join(rows))
    assert [float(reading.value) for reading in readings] == [0, 1]
    assert readings[0].timestamp == "2025-01-01T00:00:00+04:00"
    assert not issues


def test_missing_hours_are_reported():
    readings, issues = load_csv(HEADER + row(0) + row(2))
    assert len(issues) == 1
    assert has_gaps(group_by_utility(readings)["water"])


@pytest.mark.parametrize(
    ("body", "message"),
    [
        (row(0) + row(0), "duplicate"),
        (row(0, "-1"), "non-negative"),
        (row(0, "nan"), "non-negative"),
        (row(0, unit="kWh"), "unit is invalid"),
        (row(0, utility="gas"), "utility or kind"),
        (row(0) + row(1, kind="cumulative"), "do not mix"),
        (row(0, "1", kind="cumulative") + row(1, "0", kind="cumulative"), "decreased"),
        (row(0, kind="cumulative") + row(2, kind="cumulative"), "missing cumulative"),
        (row(0).replace("+04:00", ""), "UTC offset"),
        (row(0).replace("T00:00", "T00:30"), "aligned to the hour"),
        ("", "No complete"),
    ],
)
def test_invalid_csv_is_rejected(body, message):
    with pytest.raises(InsightError, match=message):
        load_csv(HEADER + body)


def test_csv_without_required_columns_is_rejected():
    with pytest.raises(InsightError, match="CSV needs"):
        load_csv("a,b\n1,2\n")


@pytest.mark.parametrize(
    ("items", "message"),
    [
        (None, "missing"),
        ([], "missing"),
        (["text"], "Invalid"),
        ([item(utility="gas")], "Invalid"),
        ([item(), item()], "Duplicate"),
        ([item(), item(utility="electricity", source="simulated")], "Do not mix"),
    ],
)
def test_untrusted_readings_are_rejected(items, message):
    with pytest.raises(InsightError, match=message):
        validate_readings(items)
