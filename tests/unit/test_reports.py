import pytest
from PIL import Image
from tests.conftest import BILL_END

from utility_insight.core.readings import load_csv
from utility_insight.core.simulation import simulate_week
from utility_insight.reports.hourly_chart import draw_hourly_chart
from utility_insight.reports.overview_chart import draw_overview
from utility_insight.services.reading_files import (
    next_prototype_files,
    write_readings,
    write_weather,
)


@pytest.fixture
def files(tmp_path, temperatures):
    weather = temperatures(34)
    files = next_prototype_files(tmp_path)
    write_readings(files.baseline, simulate_week(BILL_END, "30", "300", "60"))
    write_readings(files.test, simulate_week(BILL_END, "30", "300", "60", "party_spike", weather))
    hourly = [{"timestamp": stamp, "temperature_c": value} for stamp, value in weather.items()]
    write_weather(files.weather, hourly)
    return files


def test_saved_readings_can_be_loaded_again(files):
    readings, issues = load_csv(files.test.read_text(encoding="utf-8"))
    assert not issues
    assert readings == simulate_again(files)


def simulate_again(files):
    from utility_insight.services.reading_files import read_weather

    return simulate_week(BILL_END, "30", "300", "60", "party_spike", read_weather(files.weather))


def test_existing_files_are_never_replaced(files):
    with pytest.raises(FileExistsError):
        write_readings(files.test, [])
    assert next_prototype_files(files.test.parent).test.name == "simulated_tests_1.csv"


def test_overview_is_labelled_and_high_resolution(files):
    draw_overview(files.test, files.overview, files.baseline, files.weather)
    svg = files.overview.read_text(encoding="utf-8")
    assert "SIMULATION REPORT" in svg
    assert "Injected anomaly" in svg
    with Image.open(files.report) as image:
        assert image.info["dpi"][0] == pytest.approx(300, abs=1)


def test_overview_works_without_baseline_or_weather(files):
    draw_overview(files.test, files.overview)
    assert files.overview.is_file()


def test_hourly_chart_has_a_panel_for_every_day(files):
    draw_hourly_chart(files.test, files.hourly, files.baseline, files.weather)
    svg = files.hourly.read_text(encoding="utf-8")
    for title in ("Electricity kWh/hour", "Water m³/hour", "Outdoor temperature °C"):
        assert svg.count(title) == 7
    assert "party_spike" in svg
