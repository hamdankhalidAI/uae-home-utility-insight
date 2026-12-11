import re
import shutil
import subprocess
from html.parser import HTMLParser
from pathlib import Path

import pytest

from utility_insight.config import WEB_DIR


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.details = []
        self.feed((WEB_DIR / "index.html").read_text(encoding="utf-8"))

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "details":
            self.details.append(attributes)


def test_ids_are_unique():
    ids = Page().ids
    assert len(ids) == len(set(ids))


def test_script_only_uses_elements_that_exist():
    script = (WEB_DIR / "static" / "app.js").read_text(encoding="utf-8")
    used = set(re.findall(r"\bel\('([^']+)'\)", script))
    assert used
    assert used <= set(Page().ids)


def test_details_start_closed():
    assert not any("open" in details for details in Page().details)


def test_stylesheet_licence_is_included():
    assert (WEB_DIR / "static" / "vendor" / "PICO-LICENSE.md").is_file()


@pytest.mark.skipif(not shutil.which("node"), reason="Node.js is not installed")
def test_user_journey():
    script = Path(__file__).with_name("journey_ui_check.js")
    result = subprocess.run(
        ["node", script, WEB_DIR], text=True, capture_output=True, timeout=10, check=False
    )
    assert result.returncode == 0, result.stderr
