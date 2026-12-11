"""Best-effort local OCR of a bill's address area, using macOS Vision."""

import re
import subprocess
import sys
import tempfile
from pathlib import Path

from utility_insight.config import OCR_SOURCE

TIMEOUT_SECONDS = 30
MIN_TEXT_LENGTH = 40
FRAMEWORKS = ("-framework", "Foundation", "-framework", "Vision", "-framework", "AppKit")
COUNTRY = r"\bUAE\b|UNITED ARAB EMIRATES"


def is_corrupted(text: str) -> bool:
    """Detect PDF text whose characters were mapped to the wrong letters."""
    mixed_words = sum(
        bool(re.search(r"[Ā-ɏͰ-ԯ]", word) and re.search(r"[A-Za-z0-9]", word))
        for word in text.split()
    )
    unusual_letters = len(re.findall(r"[Ā-ɏ]", text))
    return (
        len(text.strip()) < MIN_TEXT_LENGTH
        or mixed_words >= 2
        or unusual_letters > 20
        or "�" in text
    )


def find_location(text: str) -> tuple[str, str] | None:
    """Return (location, evidence), ignoring names, streets and building numbers."""
    lines = [line.strip(" ,") for line in text.splitlines() if line.strip()]
    for index, line in enumerate(lines):
        if "," not in line or re.search(r"OUR ADDRESS|VAT|LANDLORD", line, re.I):
            continue
        place = line.rsplit(",", 1)[-1].strip(" ,")
        if not re.match(r"^[A-Za-z][A-Za-z\s'’.-]{2,50}$", place):
            continue
        if re.fullmatch(COUNTRY, place, re.I):
            continue
        for next_line in lines[index + 1 : index + 3]:
            if re.search(COUNTRY, next_line, re.I):
                return f"{place}, UAE", f"{line} / {next_line}"
    return None


def read_location(image: bytes) -> tuple[str, str] | None:
    """Run OCR on an image. Returns None when OCR is unavailable or finds nothing."""
    if sys.platform != "darwin":
        return None
    try:
        with tempfile.TemporaryDirectory(prefix="utility-ocr-") as folder:
            program = Path(folder) / "ocr"
            picture = Path(folder) / "page.png"
            picture.write_bytes(image)
            _run(["clang", "-fobjc-arc", *FRAMEWORKS, str(OCR_SOURCE), "-o", str(program)])
            return find_location(_run([str(program), str(picture)]))
    except (OSError, subprocess.SubprocessError):
        return None


def _run(command: list[str]) -> str:
    result = subprocess.run(command, check=True, capture_output=True, timeout=TIMEOUT_SECONDS)
    return result.stdout.decode("utf-8", errors="replace")
