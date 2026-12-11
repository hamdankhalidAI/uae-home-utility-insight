"""Routes for meter readings, weather, simulations and advice."""

from dataclasses import asdict
from typing import Any

from fastapi import APIRouter

from utility_insight.core.analysis import analyze
from utility_insight.core.readings import load_csv, validate_readings
from utility_insight.schemas.requests import (
    AdviceRequest,
    AnalyzeRequest,
    CsvRequest,
    GeocodeRequest,
    PrototypeRequest,
    WeatherRequest,
)
from utility_insight.services import weather
from utility_insight.services.geocoding import find_places
from utility_insight.workflows.create_prototype import create_prototype
from utility_insight.workflows.generate_advice import generate_advice

router = APIRouter(tags=["readings"])


@router.post("/geocode")
def geocode(request: GeocodeRequest) -> dict[str, Any]:
    """Find possible locations for a place name."""
    return {"options": find_places(request.location)}


@router.post("/readings/csv")
def upload_csv(request: CsvRequest) -> dict[str, Any]:
    """Load hourly readings from a CSV file."""
    readings, issues = load_csv(request.csv)
    return {"readings": [asdict(reading) for reading in readings], "issues": issues}


@router.post("/readings/analyze")
def analyze_readings(request: AnalyzeRequest) -> dict[str, Any]:
    """Summarise usage with fixed rules."""
    return analyze(validate_readings(request.readings), request.bill)


@router.post("/readings/weather")
def get_weather(request: WeatherRequest) -> dict[str, Any]:
    """Return temperatures for the readings, or for a date range without them."""
    location = weather.confirm_location(
        request.latitude, request.longitude, request.timezone, request.confirmed
    )
    if request.readings:
        return weather.weather_for_readings(validate_readings(request.readings), location)
    return weather.weather_for_dates(location, request.start_date, request.end_date)


@router.post("/readings/prototype")
def make_prototype(request: PrototypeRequest) -> dict[str, Any]:
    """Create a simulated week of readings."""
    location = weather.confirm_location(
        request.latitude, request.longitude, request.timezone, request.confirmed
    )
    return create_prototype(
        end=request.end,
        days=request.days,
        electricity=request.electricity,
        water=request.water,
        scenario=request.scenario,
        garden=request.garden,
        location=location,
    )


@router.post("/readings/advice")
def get_advice(request: AdviceRequest) -> dict[str, Any]:
    """Ask the AI model to explain the usage."""
    return generate_advice(
        request.bill,
        validate_readings(request.readings) if request.readings else [],
        latitude=request.latitude,
        longitude=request.longitude,
        timezone=request.timezone,
        location_confirmed=request.location_confirmed,
    )
