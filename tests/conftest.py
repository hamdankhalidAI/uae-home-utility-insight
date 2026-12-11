"""Shared test helpers. No test may reach the network or use a real API key."""

import io
import json
from collections.abc import Callable, Iterator
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from utility_insight.main import create_app

BILL_END = "2025-01-08T00:00:00+04:00"


class FakeResponse(io.BytesIO):
    """Stands in for the object that urlopen returns."""

    def __init__(self, data: Any) -> None:
        super().__init__(json.dumps(data).encode())


@pytest.fixture(autouse=True)
def _isolate(monkeypatch: pytest.MonkeyPatch) -> None:
    def blocked(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("A test tried to reach the network.")

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    for module in ("openai_client", "geocoding", "weather"):
        monkeypatch.setattr(f"utility_insight.services.{module}.urlopen", blocked)


@pytest.fixture
def client() -> Iterator[TestClient]:
    with TestClient(
        create_app(), base_url="http://127.0.0.1:8765", raise_server_exceptions=False
    ) as test_client:
        yield test_client


@pytest.fixture
def reply() -> Callable[[Any], Callable[..., FakeResponse]]:
    """Build a fake urlopen that always returns the given JSON."""
    return lambda data: lambda *args, **kwargs: FakeResponse(data)


@pytest.fixture
def openai_reply() -> Callable[[Any], dict[str, Any]]:
    """Build the JSON of a successful OpenAI response."""

    def build(answer: Any) -> dict[str, Any]:
        content = [{"type": "output_text", "text": json.dumps(answer)}]
        return {"status": "completed", "output": [{"content": content}]}

    return build


@pytest.fixture
def temperatures() -> Callable[[float], dict[str, float]]:
    """Build a week with the given daytime temperature and 20°C nights."""
    start = datetime.fromisoformat(BILL_END) - timedelta(days=7)

    def build(daytime: float) -> dict[str, float]:
        return {
            (start + timedelta(hours=hour)).isoformat(): daytime if 8 <= hour % 24 < 23 else 20
            for hour in range(168)
        }

    return build


@pytest.fixture
def bill_pages() -> list[str]:
    """The text of an invented five-page bill."""
    text = (Path(__file__).parent / "fixtures" / "bill.txt").read_text(encoding="utf-8")
    return text.split("\n=== PAGE ===\n")
