"""Load prompts, which are kept as text files so they are easy to review."""

from functools import cache

from utility_insight.config import PROMPTS_DIR


@cache
def load_prompt(name: str) -> str:
    """Return the text of prompts/<name>.md."""
    return (PROMPTS_DIR / f"{name}.md").read_text(encoding="utf-8").strip()
