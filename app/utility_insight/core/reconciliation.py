"""Arithmetic checks that a bill's numbers agree with each other."""

from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from utility_insight.core.models import UTILITIES, BillField

Check = dict[str, str]
TOLERANCE = Decimal("0.01")


def reconcile(fields: dict[str, BillField]) -> list[Check]:
    """Check every total on the bill. Missing values need review, never a guess."""

    def check(label: str, names: list[str], rule: Callable[..., Decimal]) -> Check:
        """Compare the last named field with the rule applied to the others."""
        parsed = [_decimal(fields[name]) for name in names]
        values = [value for value in parsed if value is not None]
        if len(values) < len(names):
            return _needs_review(label, "Required values are missing or not numeric.")
        *inputs, reported = values
        expected = rule(*inputs)
        difference = reported - expected
        return {
            "label": label,
            "status": "match" if abs(difference) <= TOLERANCE else "mismatch",
            "detail": f"Expected {expected}; reported {reported}; "
            f"difference {difference} (tolerance {TOLERANCE}).",
        }

    def add(*values: Decimal) -> Decimal:
        return sum(values[1:], values[0])

    checks = []
    for utility in UTILITIES:

        def named(*names: str, prefix: str = utility) -> list[str]:
            return [f"{prefix}_{name}" for name in names]

        checks.append(
            check(
                f"{utility} meter readings",
                named("previous", "current", "consumption"),
                lambda previous, current: current - previous,
            )
        )
        if fields[f"{utility}_red_quantity"].value is None:
            # A missing red band is not the same as a zero red band.
            checks.append(
                _needs_review(
                    f"{utility} band quantities",
                    "Red band not explicitly extracted; confirm whether it is zero.",
                )
            )
        else:
            names = named("green_quantity", "red_quantity", "consumption")
            checks.append(check(f"{utility} band quantities", names, add))
        for band in ("green", "red"):
            names = named(f"{band}_quantity", f"{band}_rate", f"{band}_charge")
            checks.append(check(f"{utility} {band} charge", names, lambda qty, rate: qty * rate))
        checks.append(check(f"{utility} VAT total", named("before_vat", "vat", "total"), add))

    account_checks = {
        "Current-period utilities": ["electricity_total", "water_total", "current_charges"],
        "Previous balance and payments": [
            "previous_balance",
            "payments",
            "previous_balance_after_payments",
        ],
        "Final account balance": [
            "previous_balance_after_payments",
            "current_charges",
            "adjustments",
            "final_balance",
        ],
    }
    checks.extend(check(label, names, add) for label, names in account_checks.items())
    return checks


def _decimal(field: BillField) -> Decimal | None:
    if field.value is None or not field.value.strip():
        return None
    try:
        return Decimal(field.value.replace(",", ""))
    except InvalidOperation:
        return None


def _needs_review(label: str, detail: str) -> Check:
    return {"label": label, "status": "needs review", "detail": detail}
