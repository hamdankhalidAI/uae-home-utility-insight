"""Shapes of the JSON that the browser sends.

Numbers may arrive as text from form inputs; the core modules parse them
strictly and explain any problem to the user.
"""

from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator

from utility_insight.core.models import BILL_FIELDS

FormValue = str | float | None


def _keep_known_fields(bill: Any) -> Any:
    if not isinstance(bill, dict):
        return bill
    return {
        name: None if value is None else str(value)
        for name, value in bill.items()
        if name in BILL_FIELDS
    }


# Unknown fields are dropped here, before anything else sees them.
Bill = Annotated[dict[str, str | None], BeforeValidator(_keep_known_fields)]


class LocationFields(BaseModel):
    latitude: FormValue = None
    longitude: FormValue = None
    timezone: str | None = None


class GeocodeRequest(BaseModel):
    location: str = ""


class CsvRequest(BaseModel):
    csv: str = ""


class AnalyzeRequest(BaseModel):
    readings: list[dict[str, Any]]
    bill: Bill = {}


class WeatherRequest(LocationFields):
    readings: list[dict[str, Any]] = []
    confirmed: bool = False
    start_date: str | None = None
    end_date: str | None = None


class PrototypeRequest(LocationFields):
    end: str | None = None
    days: FormValue = None
    electricity: FormValue = None
    water: FormValue = None
    scenario: str = "none"
    garden: bool = True
    confirmed: bool = False


class AdviceRequest(LocationFields):
    bill: Bill = {}
    readings: list[dict[str, Any]] = []
    location_confirmed: bool = False
