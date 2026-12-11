"""Test the app through HTTP, as the browser uses it."""

import pytest
from tests.conftest import BILL_END

from utility_insight import config
from utility_insight.services.advisor import OUTPUT_KEYS
from utility_insight.workflows import extract_bill

PLACE = {"latitude": "24.3", "longitude": "55.8", "timezone": "Asia/Dubai"}
ADVICE = dict.fromkeys(OUTPUT_KEYS, "Advice.")


def post(client, path, body):
    return client.post(path, json=body)


@pytest.fixture
def outbox(monkeypatch, tmp_path):
    monkeypatch.setattr("utility_insight.api.pages.OUTBOX_DIR", tmp_path)
    return tmp_path


def test_page_and_assets_are_served(client):
    for path in ("/", "/static/app.js", "/static/app.css", "/static/vendor/pico.min.css"):
        assert client.get(path).status_code == 200


@pytest.mark.parametrize("path", ["/.env", "/static/../.env", "/static/%2e%2e/%2e%2e/main.py"])
def test_other_files_are_not_served(client, path):
    assert client.get(path).status_code == 404


def test_only_charts_are_served_from_the_outbox(client, outbox):
    (outbox / "simulation.svg").write_text("<svg/>")
    (outbox / "simulated_tests.csv").write_text("private")
    assert client.get("/charts/simulation.svg").status_code == 200
    assert client.get("/charts/simulated_tests.csv").status_code == 404
    assert client.get("/charts/simulation_9.svg").status_code == 404


def test_requests_from_other_sites_are_refused(client):
    assert client.get("/", headers={"host": "evil.example"}).status_code == 400
    response = client.post("/reconcile", json={}, headers={"sec-fetch-site": "cross-site"})
    assert response.status_code == 403


def test_oversized_upload_is_refused(client):
    headers = {"content-length": str(config.MAX_UPLOAD_BYTES + 1)}
    assert client.post("/extract", content=b"x", headers=headers).status_code == 413


@pytest.mark.parametrize("data", [b"not a pdf", b"%PDF-1.4 damaged"])
def test_invalid_pdf_is_explained(client, data):
    response = client.post("/extract", content=data, headers={"content-type": "application/pdf"})
    assert response.status_code == 400
    assert "PDF" in response.json()["error"]


def test_bill_is_extracted_locally(client, monkeypatch, bill_pages):
    bill_pages[0] += "\nMore readable text, so that no OCR is needed for this page."
    monkeypatch.setattr(extract_bill.pdf, "read_pages", lambda data: bill_pages)
    response = client.post("/extract", content=b"%PDF", headers={"content-type": "application/pdf"})
    body = response.json()
    assert body["fields"]["electricity_consumption"]["value"] == "3,500.00"
    assert body["extraction_mode"] == "local text extraction"


def test_unreadable_page_is_not_sent_to_openai_without_a_key(client, monkeypatch):
    monkeypatch.setattr(extract_bill.pdf, "read_pages", lambda data: [""])
    monkeypatch.setattr(extract_bill.pdf, "render_page", lambda *args, **kwargs: b"")
    monkeypatch.setattr(extract_bill.ocr, "read_location", lambda image: None)
    response = client.post("/extract", content=b"%PDF", headers={"content-type": "application/pdf"})
    assert "no OpenAI key" in response.json()["notice"]


def test_bill_can_be_rechecked(client):
    bill = {"electricity_total": "1", "water_total": "2", "current_charges": "3", "other": "x"}
    checks = post(client, "/reconcile", bill).json()["checks"]
    assert {"match"} == {c["status"] for c in checks if c["label"] == "Current-period utilities"}


def test_csv_can_be_loaded_and_analyzed(client):
    csv = "timestamp,utility,value,unit,kind\n2025-01-01T00:00:00+04:00,water,50,L,interval\n"
    loaded = post(client, "/readings/csv", {"csv": csv}).json()
    result = post(client, "/readings/analyze", {"readings": loaded["readings"]}).json()
    assert result["utilities"]["water"]["intervals"] == 1


def test_invalid_input_returns_a_readable_error(client):
    response = post(client, "/readings/csv", {"csv": "bad"})
    assert response.status_code == 400
    assert "CSV needs" in response.json()["error"]
    assert post(client, "/readings/analyze", {}).json() == {"error": "The request was not valid."}


def test_unexpected_errors_hide_their_details(client, monkeypatch):
    def broken(text):
        raise RuntimeError("secret detail")

    monkeypatch.setattr("utility_insight.api.readings.load_csv", broken)
    response = post(client, "/readings/csv", {"csv": ""})
    assert response.status_code == 500
    assert "secret" not in response.text


def test_weather_needs_a_confirmed_location(client):
    response = post(client, "/readings/weather", PLACE)
    assert response.status_code == 400
    assert "Confirm" in response.json()["error"]


def test_prototype_is_created(client, monkeypatch, tmp_path, temperatures):
    hourly = [{"timestamp": t, "temperature_c": v} for t, v in temperatures(30).items()]
    weather = {"hourly": hourly, "missing_hours": 0, "source": "test"}
    workflow = "utility_insight.workflows.create_prototype"
    monkeypatch.setattr(f"{workflow}.weather.weather_for_dates", lambda *args: weather)
    monkeypatch.setitem(
        __import__(workflow, fromlist=["x"]).create_prototype.__kwdefaults__, "outbox", tmp_path
    )
    body = {**PLACE, "confirmed": True, "end": BILL_END, "days": "30", "electricity": "300"}
    result = post(client, "/readings/prototype", body).json()
    assert len(result["readings"]) == 168
    assert len(list(tmp_path.iterdir())) == 6


def test_incomplete_weather_stops_the_prototype(client, monkeypatch):
    weather = {"hourly": [], "missing_hours": 3, "source": "test"}
    monkeypatch.setattr(
        "utility_insight.workflows.create_prototype.weather.weather_for_dates",
        lambda *args: weather,
    )
    body = {**PLACE, "confirmed": True, "end": BILL_END, "days": "30", "electricity": "300"}
    assert "No temperatures were invented" in post(client, "/readings/prototype", body).text


def test_advice_uses_only_the_bill_when_there_are_no_readings(client, monkeypatch):
    contexts = []

    def fake(context):
        contexts.append(context)
        return ADVICE

    monkeypatch.setattr("utility_insight.services.advisor.generate_advice", fake)
    bill = {"days": "30", "location": "private place"}
    body = post(client, "/readings/advice", {"bill": bill}).json()
    assert body["data_source"] == "bill only"
    assert body["advice"] == ADVICE
    assert "private" not in str(contexts)


def test_advice_without_a_key_is_explained(client):
    response = post(client, "/readings/advice", {"bill": {"days": "30"}})
    assert "not configured" in response.json()["error"]
