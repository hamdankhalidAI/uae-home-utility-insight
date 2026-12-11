"""Routes for uploading and checking bills."""

from typing import Annotated, Any

from fastapi import APIRouter, Body

from utility_insight.core.models import BILL_FIELDS, BillField
from utility_insight.core.reconciliation import Check, reconcile
from utility_insight.schemas.requests import Bill
from utility_insight.workflows.extract_bill import extract_bill

router = APIRouter(tags=["bills"])


@router.post("/extract")
def extract(data: Annotated[bytes, Body(media_type="application/pdf")]) -> dict[str, Any]:
    """Extract fields from a PDF bill."""
    return extract_bill(data)


@router.post("/reconcile")
def check_bill(bill: Annotated[Bill, Body()]) -> dict[str, list[Check]]:
    """Re-check a bill after the user has corrected its values."""
    fields = {name: BillField(value=bill.get(name)) for name in BILL_FIELDS}
    return {"checks": reconcile(fields)}
