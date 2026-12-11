"""Minimal OpenAI Responses API client, shared by every AI feature."""

import json
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from utility_insight import config
from utility_insight.core.errors import InsightError

ENDPOINT = "https://api.openai.com/v1/responses"
HTTP_MESSAGES = {
    401: "OpenAI rejected the API key or access. Check the key and model in .env.",
    403: "OpenAI rejected the API key or access. Check the key and model in .env.",
    404: "The configured OpenAI model was not found or is unavailable to this account.",
    429: "OpenAI is rate-limited or the account has insufficient quota. "
    "Try again or check the API account.",
}

Opener = Callable[..., Any]


def request_text(
    payload: dict[str, Any],
    *,
    api_key: str | None = None,
    model: str | None = None,
    opener: Opener | None = None,
    timeout: int = 60,
) -> str:
    """Send a request and return the text of the reply."""
    key = api_key or config.openai_api_key()
    if not key:
        raise InsightError(
            "OpenAI API key not configured. "
            "Add OPENAI_API_KEY to the project .env and restart the app."
        )
    # store=False asks OpenAI not to keep the household's data.
    body = {"model": model or config.openai_model(), "store": False, **payload}
    request = Request(
        ENDPOINT,
        data=json.dumps(body, ensure_ascii=False).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with (opener or urlopen)(request, timeout=timeout) as response:
            reply = json.load(response)
    except HTTPError as exc:
        message = HTTP_MESSAGES.get(exc.code, "OpenAI could not complete the request. Try later.")
        raise InsightError(message) from exc
    except (OSError, ValueError) as exc:
        raise InsightError(
            "OpenAI could not be reached or returned an invalid response. "
            "Check connectivity and try again."
        ) from exc
    return _reply_text(reply)


def _reply_text(reply: dict[str, Any]) -> str:
    if reply.get("status") not in (None, "completed"):
        raise InsightError("OpenAI returned an incomplete response. Please try again.")
    blocks = [block for item in reply.get("output", []) for block in item.get("content", [])]
    if any(block.get("type") == "refusal" for block in blocks):
        raise InsightError("OpenAI could not provide a response to this request.")
    return "".join(block["text"] for block in blocks if block.get("type") == "output_text")
