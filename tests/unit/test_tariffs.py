from decimal import Decimal

import pytest

from utility_insight.core.tariffs import banded_tariff, load_taqa_tariffs

EXPECTED = {
    "residential_national_villa": (400, 6.7, 7.5, 7000, 2.09, 2.60),
    "residential_national_flat": (30, 6.7, 7.5, 700, 2.09, 2.60),
    "social_national": (333, 0, 6.7, 9804, 0, 2.09),
    "residential_expat_villa": (200, 26.8, 30.5, 5000, 7.84, 10.41),
    "residential_expat_flat": (20, 26.8, 30.5, 700, 7.84, 10.41),
    "social_expat": (79, 0, 26.8, 2801, 0, 7.84),
}
BAND_KEYS = (
    "elec_green_limit_kwh_day",
    "elec_green_fils",
    "elec_red_fils",
    "water_green_limit_l_day",
    "water_green_aed_per_kl",
    "water_red_aed_per_kl",
)


def test_reference_matches_supplied_table():
    data = load_taqa_tariffs()
    for name, values in EXPECTED.items():
        assert tuple(data[name][key] for key in BAND_KEYS) == tuple(
            Decimal(str(value)) for value in values
        )
    for name, electricity, water in [
        ("government", "29.4", "10.41"),
        ("agriculture", "4.5", "3.13"),
        ("adnoc_group", "28.1", "10.41"),
        ("commercial", "20.0", "7.84"),
    ]:
        assert data[name]["elec_fils"] == Decimal(electricity)
        assert data[name]["water_aed_per_kl"] == Decimal(water)
    assert data["industrial"] == {
        "water_aed_per_kl": Decimal("7.84"),
        "elec_below_1mw_fils": Decimal("28.6"),
        "elec_over_1mw_offpeak_fils": Decimal("27.0"),
        "elec_over_1mw_peak_fils": Decimal("36.6"),
        "peak_window": "10:00-22:00 Jun 1 - Sep 30",
    }
    assert data["water_unmetered_aed_month"] == Decimal("150")
    assert data["water_tanker_aed_per_kl"] == Decimal("4")
    assert data["metadata"]["vat_rate_percent"] == Decimal("5")


def test_units_and_flat_allowance():
    villa = banded_tariff("residential_national_villa")
    assert villa["electricity"]["green_rate"] == Decimal("0.067")
    assert villa["water"]["daily_allowance"] == Decimal("7")
    assert villa["water"]["green_rate"] == Decimal("2.09")
    assert banded_tariff("social_national")["water"]["daily_allowance"] == Decimal("9.804")
    assert banded_tariff("residential_national_flat")["water"]["daily_allowance"] == Decimal("0.7")
    with pytest.raises(ValueError):
        banded_tariff("adnoc_group")


def test_loader_is_independent_of_working_directory(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert load_taqa_tariffs()["commercial"]["elec_fils"] == Decimal("20")
