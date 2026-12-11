"""Paths and settings. This is the only module that reads the environment."""

import os
from pathlib import Path

import certifi
from dotenv import load_dotenv

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_DIR = PACKAGE_DIR.parents[1]

WEB_DIR = PACKAGE_DIR / "web"
PROMPTS_DIR = PACKAGE_DIR / "prompts"
TARIFF_FILE = PACKAGE_DIR / "data" / "reference" / "taqa_tariffs.json"
OCR_SOURCE = PACKAGE_DIR / "services" / "native" / "local_ocr.m"

# Generated at runtime and ignored by Git: both may reveal private usage.
OUTBOX_DIR = PROJECT_DIR / "outbox"
WEATHER_CACHE_DIR = PROJECT_DIR / ".weather-cache"

HOST = "127.0.0.1"  # local only: the app has no login
PORT = 8765
MAX_UPLOAD_BYTES = 15_000_000
MAX_PDF_PAGES = 50
DEFAULT_OPENAI_MODEL = "gpt-4.1-mini"


def load_environment() -> None:
    """Load .env. Variables that are already set take precedence."""
    load_dotenv(PROJECT_DIR / ".env")
    os.environ.setdefault("SSL_CERT_FILE", certifi.where())


def openai_api_key() -> str | None:
    """Return the key, or None when the AI features are not configured."""
    return os.environ.get("OPENAI_API_KEY") or None


def openai_model() -> str:
    """Return the configured model name."""
    return os.environ.get("OPENAI_MODEL") or DEFAULT_OPENAI_MODEL
