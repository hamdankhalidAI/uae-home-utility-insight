"""Ask the AI model for short, cautious advice about the usage summary."""

import json
from typing import Any

from utility_insight.core.errors import InsightError
from utility_insight.services.openai_client import Opener, request_text
from utility_insight.services.prompts import load_prompt

OUTPUT_KEYS = (
    "what_is_happening",
    "possible_explanations",
    "practical_action",
    "comparison_to_history",
    "limitations",
)
MAX_ANSWER_LENGTH = 2000

# Strict mode makes the model return exactly these fields.
OUTPUT_FORMAT = {
    "type": "json_schema",
    "name": "utility_advice",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {key: {"type": "string"} for key in OUTPUT_KEYS},
        "required": list(OUTPUT_KEYS),
        "additionalProperties": False,
    },
}


def generate_advice(
    context: dict[str, Any],
    *,
    api_key: str | None = None,
    model: str | None = None,
    opener: Opener | None = None,
) -> dict[str, str]:
    """Return one short answer per output key."""
    payload = {
        "instructions": load_prompt("advice"),
        "input": json.dumps(context, ensure_ascii=False, separators=(",", ":")),
        "text": {"format": OUTPUT_FORMAT},
    }
    return _parse(request_text(payload, api_key=api_key, model=model, opener=opener))


def _parse(text: str) -> dict[str, str]:
    """Check the reply, because a model can still break its schema."""
    try:
        advice = json.loads(text)
        if set(advice) != set(OUTPUT_KEYS):
            raise ValueError
        answers = {key: advice[key].strip() for key in OUTPUT_KEYS}
        if not all(0 < len(answer) <= MAX_ANSWER_LENGTH for answer in answers.values()):
            raise ValueError
    except (ValueError, TypeError, AttributeError) as exc:
        raise InsightError(
            "OpenAI returned advice in an unexpected format. Please try again."
        ) from exc
    return answers
