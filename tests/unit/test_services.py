from urllib.parse import parse_qs, urlparse

import pytest
from tests.conftest import BILL_END, FakeResponse

from utility_insight.core.errors import InsightError
from utility_insight.core.simulation import simulate_week
from utility_insight.services import ocr, weather
from utility_insight.services.bill_vision import extract_from_image
from utility_insight.services.geocoding import find_places

URLOPEN = "utility_insight.services.weather.urlopen"
LOCATION = weather.confirm_location("24.3", "55.8", "Asia/Dubai", confirmed=True)


@pytest.fixture
def weather_service(monkeypatch):
    """A fake weather service that records the URLs it receives."""
    urls = []
    hours = [f"2025-01-{day:02d}T{hour:02d}:00" for day in range(1, 8) for hour in range(24)]

    def fake(url, timeout):
        urls.append(url)
        return FakeResponse({"hourly": {"time": hours, "temperature_2m": [25] * len(hours)}})

    monkeypatch.setattr(URLOPEN, fake)
    return urls


def test_weather_matches_every_reading(weather_service, tmp_path):
    readings = simulate_week(BILL_END, "30", "300", "60")
    result = weather.weather_for_readings(readings, LOCATION, tmp_path)
    assert len(result["hourly"]) == 168
    assert result["missing_hours"] == 0
    query = parse_qs(urlparse(weather_service[0]).query)
    assert query["latitude"] == ["24.3"]
    assert query["start_date"] == ["2025-01-01"]
    assert query["end_date"] == ["2025-01-07"]


def test_weather_is_downloaded_once(weather_service, tmp_path):
    arguments = (LOCATION, "2025-01-01", "2025-01-07", tmp_path)
    assert not weather.weather_for_dates(*arguments)["cached"]
    assert weather.weather_for_dates(*arguments)["cached"]
    assert len(weather_service) == 1


def test_damaged_cache_is_replaced(weather_service, tmp_path):
    arguments = (LOCATION, "2025-01-01", "2025-01-07", tmp_path)
    weather.weather_for_dates(*arguments)
    next(tmp_path.glob("*.json")).write_text("damaged")
    assert not weather.weather_for_dates(*arguments)["cached"]
    assert len(weather_service) == 2


def test_missing_hours_are_visible(weather_service, tmp_path):
    result = weather.weather_for_dates(LOCATION, "2025-01-07", "2025-01-08", tmp_path)
    assert result["missing_hours"] == 24


def test_weather_failure_is_explained(monkeypatch, tmp_path):
    def offline(*args, **kwargs):
        raise OSError

    monkeypatch.setattr(URLOPEN, offline)
    with pytest.raises(InsightError, match="Weather unavailable"):
        weather.weather_for_dates(LOCATION, "2025-01-01", "2025-01-02", tmp_path)


@pytest.mark.parametrize("dates", [("2025-02-01", "2025-01-01"), ("", ""), (None, None)])
def test_invalid_dates_are_rejected(dates):
    with pytest.raises(InsightError, match="valid start"):
        weather.weather_for_dates(LOCATION, *dates)


def test_location_must_be_confirmed():
    with pytest.raises(InsightError, match="Confirm"):
        weather.confirm_location("24", "55", "Asia/Dubai", confirmed=False)


@pytest.mark.parametrize(
    "values",
    [("", "", ""), ("91", "0", "UTC"), ("nan", "0", "UTC"), ("0", "0", "Not/AZone"), (None,) * 3],
)
def test_invalid_location_is_rejected(values):
    with pytest.raises(InsightError, match="valid coordinates"):
        weather.confirm_location(*values, confirmed=True)


def test_readings_must_match_the_time_zone():
    london = weather.confirm_location("51", "0", "Europe/London", confirmed=True)
    with pytest.raises(InsightError, match="offsets"):
        weather.weather_for_readings(simulate_week(BILL_END, "30", "300", "60"), london)


def test_cities_are_listed_before_regions(reply):
    region = {"display_name": "Region", "lat": "23.7", "lon": "55.2", "addresstype": "county"}
    city = {"display_name": "City", "lat": "24.2", "lon": "55.7", "addresstype": "city"}
    options = find_places("Place", reply([region, city]))
    assert [option["name"] for option in options] == ["City", "Region"]


def test_only_the_place_name_is_sent():
    urls = []

    def opener(request, timeout):
        urls.append(request.full_url)
        return FakeResponse([])

    assert find_places("Al Ain, 12 Private Street", opener) == []
    assert "Private" not in urls[0]


def test_geocoding_problems_are_explained():
    def offline(*args, **kwargs):
        raise OSError

    with pytest.raises(InsightError, match="unavailable"):
        find_places("Place", offline)
    with pytest.raises(InsightError, match="Enter a district"):
        find_places(" ")


def test_unreadable_text_is_detected():
    assert ocr.is_corrupted("")
    assert ocr.is_corrupted("ABC " + "ĀĄĔĞ" * 10)
    assert not ocr.is_corrupted("An ordinary page of text that is long enough to read.")


def test_ocr_keeps_only_the_district():
    place, _ = ocr.find_location("A Street, Example District\nExample City, UAE")
    assert place == "Example District, UAE"
    assert ocr.find_location("garbled text\nproperty type villa") is None


def test_visual_readings_are_marked_uncertain(reply, openai_reply):
    answer = {
        "location": {"value": "Example City", "evidence": "Address line"},
        "days": {"value": "30", "evidence": ""},
        "not_requested": {"value": "x", "evidence": "y"},
    }
    opener = reply(openai_reply(answer))
    fields = extract_from_image(b"png", 1, ["location", "days"], api_key="k", opener=opener)
    assert list(fields) == ["location"]
    assert fields["location"].status == "uncertain"
    assert "not text-verified" in fields["location"].evidence
