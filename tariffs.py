"""Shared TAQA reference loader. Rates require source and VAT review before use."""
from decimal import Decimal
import json
from pathlib import Path
from typing import Any

REFERENCE_PATH = Path(__file__).resolve().parent / 'data/reference/taqa_tariffs.json'

def load_taqa_tariffs() -> dict[str, Any]:
    """Return the reference using Decimal for JSON numbers, independently of cwd."""
    with REFERENCE_PATH.open(encoding='utf-8') as source:
        data = json.load(source, parse_float=Decimal, parse_int=Decimal)
    if not isinstance(data, dict) or not isinstance(data.get('metadata'), dict):
        raise ValueError('Invalid TAQA tariff reference: missing metadata.')
    return data

def banded_tariff(category: str) -> dict[str, dict[str, Decimal]]:
    """Convert a verified banded reference to AED/kWh, AED/m³ and m³/day.

    Disputed values cannot silently be applied. This function does not determine
    eligibility or whether published rates include VAT.
    """
    data = load_taqa_tariffs()
    if category in data['metadata'].get('unverified_categories', []):
        raise ValueError('This tariff category needs source verification.')
    for name, conflict in data['metadata'].get('conflicts', {}).items():
        if name.startswith(category + '.') and conflict.get('status') == 'unresolved':
            raise ValueError('This tariff category has an unresolved reference conflict.')
    item = data.get(category)
    if not isinstance(item, dict): raise ValueError('Unknown or non-banded tariff category.')
    try:
        return {
            'electricity': {'daily_allowance': item['elec_green_limit_kwh_day'], 'green_rate': item['elec_green_fils']/Decimal(100), 'red_rate': item['elec_red_fils']/Decimal(100)},
            'water': {'daily_allowance': item['water_green_limit_l_day']/Decimal(1000), 'green_rate': item['water_green_aed_per_kl'], 'red_rate': item['water_red_aed_per_kl']},
        }
    except (KeyError, TypeError): raise ValueError('This category has no supported Green/Red bands.')
