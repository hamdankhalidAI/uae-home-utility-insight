import pytest

from utility_insight.core.bill_parser import parse_bill
from utility_insight.core.models import BILL_FIELDS
from utility_insight.core.reconciliation import reconcile

EXPECTED = {
    "provider": "TAQA Distribution",
    "property_type": "Villa",
    "issue_date": "31 JAN 2025",
    "period_start": "01 Jan 25",
    "period_end": "31 Jan 25",
    "days": "30",
    "electricity_previous": "1,000.00",
    "electricity_current": "4,500.00",
    "electricity_consumption": "3,500.00",
    "electricity_green_quantity": "3,000.00",
    "electricity_green_rate": "0.100",
    "electricity_red_quantity": "500.00",
    "electricity_red_rate": "0.200",
    "electricity_before_vat": "400.00",
    "electricity_vat": "20.00",
    "electricity_total": "420.00",
    "electricity_yoy": "Up 11%",
    "water_consumption": "50.00",
    "water_green_rate": "2.100",
    "water_total": "110.25",
    "water_yoy": "Down 3%",
    "current_charges": "530.25",
    "adjustments": "0.00",
    "final_balance": "-19.75",
}


def status_of(checks, label):
    return next(check["status"] for check in checks if check["label"] == label)


@pytest.mark.parametrize(("name", "value"), EXPECTED.items())
def test_field_is_extracted(bill_pages, name, value):
    assert parse_bill(bill_pages)[name].value == value


def test_value_keeps_the_page_and_line_it_came_from(bill_pages):
    field = parse_bill(bill_pages)["electricity_green_quantity"]
    assert field.page == 3
    assert "Green band" in field.evidence


def test_consistent_bill_has_no_mismatches(bill_pages):
    checks = reconcile(parse_bill(bill_pages))
    assert "mismatch" not in {check["status"] for check in checks}
    assert status_of(checks, "Final account balance") == "match"


def test_wrong_total_is_a_mismatch(bill_pages):
    fields = parse_bill(bill_pages)
    fields["electricity_total"].value = "421.00"
    assert status_of(reconcile(fields), "electricity VAT total") == "mismatch"


def test_missing_red_band_is_not_assumed_to_be_zero(bill_pages):
    checks = reconcile(parse_bill(bill_pages))
    assert status_of(checks, "water band quantities") == "needs review"


def test_unreadable_value_needs_review_instead_of_failing(bill_pages):
    fields = parse_bill(bill_pages)
    fields["electricity_total"].value = "not a number"
    assert status_of(reconcile(fields), "electricity VAT total") == "needs review"


def test_positive_credit_balance_is_uncertain():
    fields = parse_bill(["TOTAL IN CREDIT AED 10.00"])
    assert fields["final_balance"].status == "uncertain"


def test_empty_bill_invents_nothing():
    fields = parse_bill([""])
    assert set(fields) == set(BILL_FIELDS)
    assert all(field.value is None for field in fields.values())


def test_historical_charts_are_never_read(bill_pages):
    assert parse_bill(bill_pages)["historical_values"].status == "unavailable"
