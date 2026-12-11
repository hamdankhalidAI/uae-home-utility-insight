"""Find coordinates for a place name. The user must confirm the match."""

import json
from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from utility_insight.core.errors import InsightError

ENDPOINT = "https://nominatim.openstreetmap.org/search"
HEADERS = {
    "User-Agent": "UAEHomeUtilityInsight/1.0 (local personal application)",
    "Accept-Language": "en",
}
CITY = "city or town (approximate)"
PRECISION = {
    "house": "address (unverified)",
    "building": "address (unverified)",
    "residential": "address (unverified)",
    "city": CITY,
    "town": CITY,
    "county": "administrative region (approximate; may not be a city)",
    "state": "administrative region (approximate; may not be a city)",
    "administrative": "administrative region (approximate; may not be a city)",
}
DEFAULT_PRECISION = "district/locality (approximate)"


def find_places(place: str, opener: Callable[..., Any] | None = None) -> list[dict[str, Any]]:
    """Return UAE matches, cities first. Only the text before a comma is sent."""
    query = place.split(",")[0].strip()
    if not query or len(query) > 100:
        raise InsightError("Enter a district or city name to look up.")
    parameters = {
        "q": query,
        "format": "jsonv2",
        "limit": 8,
        "addressdetails": 1,
        "countrycodes": "ae",
    }
    request = Request(f"{ENDPOINT}?{urlencode(parameters)}", headers=HEADERS)
    try:
        with (opener or urlopen)(request, timeout=15) as response:
            options = [_to_option(match) for match in json.load(response)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        raise InsightError(
            "Geocoding is unavailable. Check connectivity or enter coordinates manually."
        ) from exc
    return sorted(options, key=lambda option: option["precision"] != CITY)


def _to_option(match: dict[str, Any]) -> dict[str, Any]:
    kind = match.get("addresstype", match.get("type", ""))
    return {
        "name": match.get("display_name", ""),
        "latitude": float(match["lat"]),
        "longitude": float(match["lon"]),
        "precision": PRECISION.get(kind, DEFAULT_PRECISION),
        "country_code": match.get("address", {}).get("country_code", "").upper(),
        "timezone": "",
        "source": "OpenStreetMap Nominatim",
    }
