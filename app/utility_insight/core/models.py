"""Plain data types shared across the application."""

from dataclasses import dataclass

ELECTRICITY = "electricity"
WATER = "water"
UTILITIES = (ELECTRICITY, WATER)
UNITS = {ELECTRICITY: "kWh", WATER: "m³"}

SIMULATED = "simulated"
USER_PROVIDED = "user-provided"
SOURCES = (SIMULATED, USER_PROVIDED)


@dataclass
class BillField:
    """One value read from a bill, with the evidence it came from."""

    value: str | None = None
    page: int | None = None
    evidence: str | None = None
    status: str = "missing"


@dataclass
class Reading:
    """Consumption during one hour, in kWh or m³."""

    timestamp: str  # start of the hour, ISO 8601 with a UTC offset
    utility: str
    value: str  # a string, so that Decimal precision survives JSON
    source: str
    event: str = ""


BILL_FIELDS = (
    "provider",
    "issue_date",
    "period_start",
    "period_end",
    "days",
    "property_type",
    "location",
    *(
        f"{utility}_{name}"
        for utility in UTILITIES
        for name in (
            "previous",
            "current",
            "consumption",
            "unit",
            "green_quantity",
            "green_rate",
            "green_charge",
            "red_quantity",
            "red_rate",
            "red_charge",
            "before_vat",
            "vat",
            "total",
            "yoy",
        )
    ),
    "current_charges",
    "previous_balance",
    "payments",
    "previous_balance_after_payments",
    "adjustments",
    "final_balance",
    "historical_values",
)
