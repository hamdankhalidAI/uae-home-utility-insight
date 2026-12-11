"""Workflow: explain a household's usage in plain language.

1. Check the bill's arithmetic.
2. Fetch matching weather, if the location is confirmed. Failure is not fatal.
3. Build a summary without personal details.
4. Ask the AI model.
"""

import logging
from typing import Any

from utility_insight.core.advice_context import NO_WEATHER, build_context
from utility_insight.core.errors import InsightError
from utility_insight.core.models import BILL_FIELDS, SIMULATED, BillField, Reading
from utility_insight.core.reconciliation import reconcile
from utility_insight.services import advisor, weather

logger = logging.getLogger(__name__)


def generate_advice(
    bill: dict[str, str | None],
    readings: list[Reading],
    *,
    latitude: Any = None,
    longitude: Any = None,
    timezone: Any = None,
    location_confirmed: bool = False,
) -> dict[str, Any]:
    """Run the workflow and return the advice with a note of its sources."""
    checks = reconcile({name: BillField(value=bill.get(name)) for name in BILL_FIELDS})

    matched_weather = None
    if readings and location_confirmed:
        try:
            location = weather.confirm_location(latitude, longitude, timezone, confirmed=True)
            matched_weather = weather.weather_for_readings(readings, location)
        except InsightError as exc:
            logger.info("Advice will not include weather: %s", exc)

    context = build_context(readings, bill, checks, matched_weather)
    return {
        "advice": advisor.generate_advice(context),
        "data_source": readings[0].source if readings else "bill only",
        "weather_used": context["weather"] != NO_WEATHER,
        "simulated": bool(readings) and readings[0].source == SIMULATED,
    }
