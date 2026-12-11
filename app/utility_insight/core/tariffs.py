"""TAQA tariff reference data.

Not yet connected to the app: rates change yearly, so each one needs its source
and VAT treatment confirmed before it is used to price a bill.
"""

import json
from decimal import Decimal
from typing import Any

from utility_insight.config import TARIFF_FILE
from utility_insight.core.errors import InsightError

FILS_PER_DIRHAM = Decimal(100)
LITRES_PER_CUBIC_METRE = Decimal(1000)


def load_taqa_tariffs() -> dict[str, Any]:
    """Return the reference file, with every number as an exact Decimal."""
    with TARIFF_FILE.open(encoding="utf-8") as source:
        data = json.load(source, parse_float=Decimal, parse_int=Decimal)
    if not isinstance(data, dict) or not isinstance(data.get("metadata"), dict):
        raise InsightError("Invalid TAQA tariff reference: missing metadata.")
    return data


def banded_tariff(category: str) -> dict[str, dict[str, Decimal]]:
    """Return a category's bands in AED/kWh, AED/m³, kWh/day and m³/day."""
    data = load_taqa_tariffs()
    metadata = data["metadata"]
    if category in metadata.get("unverified_categories", []):
        raise InsightError("This tariff category needs source verification.")
    for name, conflict in metadata.get("conflicts", {}).items():
        if name.startswith(f"{category}.") and conflict.get("status") == "unresolved":
            raise InsightError("This tariff category has an unresolved reference conflict.")
    item = data.get(category)
    if not isinstance(item, dict):
        raise InsightError("Unknown or non-banded tariff category.")
    try:
        return {
            "electricity": {
                "daily_allowance": item["elec_green_limit_kwh_day"],
                "green_rate": item["elec_green_fils"] / FILS_PER_DIRHAM,
                "red_rate": item["elec_red_fils"] / FILS_PER_DIRHAM,
            },
            "water": {
                "daily_allowance": item["water_green_limit_l_day"] / LITRES_PER_CUBIC_METRE,
                "green_rate": item["water_green_aed_per_kl"],
                "red_rate": item["water_red_aed_per_kl"],
            },
        }
    except (KeyError, TypeError) as exc:
        raise InsightError("This category has no supported Green/Red bands.") from exc
