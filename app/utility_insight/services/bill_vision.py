"""Read bill values from an image with an AI model, as a last resort."""

import base64
import json
from typing import Any

from utility_insight.core.errors import InsightError
from utility_insight.core.models import BillField
from utility_insight.services.openai_client import Opener, request_text
from utility_insight.services.prompts import load_prompt


def extract_from_image(
    image: bytes,
    page: int,
    names: list[str],
    *,
    api_key: str | None = None,
    opener: Opener | None = None,
) -> dict[str, BillField]:
    """Return visible fields, all marked "uncertain" for a person to review."""
    prompt = load_prompt("bill_vision").replace("{fields}", ", ".join(names))
    image_url = "data:image/png;base64," + base64.b64encode(image).decode()
    content = [
        {"type": "input_text", "text": prompt},
        {"type": "input_image", "image_url": image_url, "detail": "high"},
    ]
    payload = {
        "input": [{"role": "user", "content": content}],
        "text": {"format": {"type": "json_object"}},
    }
    text = request_text(payload, api_key=api_key, opener=opener, timeout=90)
    try:
        values = json.loads(text)
    except ValueError as exc:
        raise InsightError("OpenAI returned an unreadable extraction.") from exc
    if not isinstance(values, dict):
        return {}
    return {
        name: BillField(
            value=str(item["value"]),
            page=page,
            evidence=f"Visual reading (not text-verified): {item['evidence']}",
            status="uncertain",
        )
        for name, item in values.items()
        if name in names and _has_evidence(item)
    }


def _has_evidence(item: Any) -> bool:
    if not isinstance(item, dict):
        return False
    value, evidence = item.get("value"), item.get("evidence")
    return (
        isinstance(value, str | int | float)
        and not isinstance(value, bool)
        and isinstance(evidence, str)
        and bool(evidence.strip())
    )
