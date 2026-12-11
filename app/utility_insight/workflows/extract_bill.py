"""Workflow: turn a PDF bill into reviewable fields.

1. Read the PDF's text and extract fields with rules.
2. If the address is unreadable, try local OCR, then OpenAI vision.
3. If a page has almost no text, try OpenAI vision.
4. Check that the numbers agree.

Steps 2 and 3 only use OpenAI when a key is configured.
"""

import logging
from dataclasses import asdict
from typing import Any

from utility_insight import config
from utility_insight.core.bill_parser import parse_bill
from utility_insight.core.errors import InsightError
from utility_insight.core.models import BILL_FIELDS, BillField
from utility_insight.core.reconciliation import reconcile
from utility_insight.services import bill_vision, ocr, pdf

logger = logging.getLogger(__name__)

Fields = dict[str, BillField]
VISION_FIELDS = [name for name in BILL_FIELDS if name != "historical_values"]


def extract_bill(data: bytes) -> dict[str, Any]:
    """Run the workflow on the bytes of a PDF file."""
    pages = pdf.read_pages(data)
    fields = parse_bill(pages)

    notices: list[str] = []
    if pages and ocr.is_corrupted(pages[0]):
        notices.append(_recover_location(data, fields))
    if config.openai_api_key():
        for index, text in enumerate(pages):
            if len(text.strip()) < ocr.MIN_TEXT_LENGTH:
                notices.append(_read_sparse_page(data, index, fields))

    used_vision = any(
        (field.evidence or "").startswith("Visual reading") for field in fields.values()
    )
    return {
        "fields": {name: asdict(field) for name, field in fields.items()},
        "checks": reconcile(fields),
        "text_found": any(text.strip() for text in pages),
        "extraction_mode": "local text extraction" + (" + OpenAI vision" if used_vision else ""),
        "notice": " ".join(notices)
        or "Text extraction complete. Review values and billing assumptions.",
    }


def _recover_location(data: bytes, fields: Fields) -> str:
    """Read the address area another way. Returns a notice for the user."""
    image = pdf.render_page(data, 0, address_only=True)
    if found := ocr.read_location(image):
        place, evidence = found
        fields["location"] = BillField(place, 1, f"Local visual OCR: {evidence}", "uncertain")
        return (
            "Page 1 contains corrupted PDF text; "
            "address-region local OCR is uncertain and needs review."
        )
    if not config.openai_api_key():
        return (
            "Address text may be corrupted. Local OCR unavailable and no OpenAI key configured; "
            "review page 1 manually."
        )
    try:
        fields |= bill_vision.extract_from_image(image, 1, ["location"])
    except InsightError as exc:
        logger.warning("Vision fallback failed for the address: %s", exc)
        return "OpenAI visual fallback failed; review page 1 location manually."
    return "Page 1 address crop sent to OpenAI; review visual result."


def _read_sparse_page(data: bytes, index: int, fields: Fields) -> str:
    """Fill in missing fields from an image of the page. Returns a notice."""
    try:
        image = pdf.render_page(data, index)
        visual = bill_vision.extract_from_image(image, index + 1, VISION_FIELDS)
    except InsightError as exc:
        logger.warning("Vision fallback failed for page %d: %s", index + 1, exc)
        return "OpenAI visual fallback failed for a text-poor page."
    for name, reading in visual.items():
        current = fields[name]
        if not current.value:
            fields[name] = reading
        elif current.value != reading.value:
            # Never overwrite text with a guess: keep it and flag the conflict.
            current.status = "uncertain"
            current.evidence = f"{current.evidence} / Conflicting visual reading: {reading.value}"
    return "A text-poor page was sent to OpenAI; review visual values."
