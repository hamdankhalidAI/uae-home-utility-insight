"""Rule-based extraction of fields from the text of a TAQA bill.

Every value keeps the page and line it came from, so a person can verify it.
Anything that cannot be read stays "missing" instead of being guessed.
"""

import re

from utility_insight.core.models import BILL_FIELDS, ELECTRICITY, WATER, BillField

NUMBER = r"-?[\d,]+(?:\.\d+)?"

# Fields found by a single pattern, wherever the line appears.
ACCOUNT_PATTERNS = {
    "issue_date": r"ISSUE DATE\s+(\d{1,2}\s+\w+\s+\d{4})",
    "property_type": r"PROPERTY TYPE\s+([A-Za-z ]+)",
    # Deliberately limited to the city and country, never the street address.
    "location": r"\b(ABU DHABI, UAE)\b",
    "previous_balance": rf"Previous balance\s+({NUMBER})",
    "payments": rf"payment on\s+[^–\n]+[–-]\s*thank you\s+({NUMBER})",
    "previous_balance_after_payments": rf"Balance from your previous bill\s+AED\s+({NUMBER})",
    "current_charges": rf"Total charges this period\s+AED\s+({NUMBER})",
    "final_balance": rf"TOTAL IN CREDIT\s+AED\s+({NUMBER})",
}

# Fields found only inside an Electricity or Water section.
SECTION_PATTERNS = {
    "before_vat": rf"Total \(before VAT\).*?({NUMBER})\s*$",
    "vat": rf"VAT at\s+\d+(?:\.\d+)?%\s+({NUMBER})",
    "total": rf"TOTAL\s+INCL VAT\s+AED\s+({NUMBER})",
}

YEAR_ON_YEAR = r"\b(Up|Down)\s+(\d+(?:\.\d+)?%)"
SHORT_DATE = r"\b\d{1,2}\s+[A-Za-z]{3}\s+\d{2}\b"
BAND_ROW = rf"(Green|Red) band\s*\([^)]*\)\s+({NUMBER})\s+(.+)$"
BAND_CELL = NUMBER + r"|(?<!\S)-(?!\S)"  # a number, or a lone dash for "empty"
TOTAL_ROW = rf"Total \(before VAT\)\s+({NUMBER})\s+({NUMBER})\s+({NUMBER})"


def parse_bill(pages: list[str]) -> dict[str, BillField]:
    """Extract all known fields from the text of each bill page."""
    parser = _BillParser()
    for page_number, text in enumerate(pages, start=1):
        parser.read_page(page_number, text)
    parser.fields["historical_values"] = BillField(
        evidence="Historical charts are not exact tables.", status="unavailable"
    )
    return parser.fields


class _BillParser:
    def __init__(self) -> None:
        self.fields = {name: BillField() for name in BILL_FIELDS}
        self.page = 0
        self.section: str | None = None

    def read_page(self, page: int, text: str) -> None:
        self.page = page
        self.section = None
        lines = text.splitlines()
        for index, line in enumerate(lines):
            heading = line.strip().lower()
            if heading in (ELECTRICITY, WATER):
                self.section = heading
            self._read_account_line(line)
            if self.section:
                self._read_section_line(self.section, line, lines[index + 1 : index + 3])
            if heading == "adjustments":
                self.section = None
            if self.section is None and re.search(r"^\s*TOTAL\s+AED\s+", line, re.I):
                self._match("adjustments", rf"TOTAL\s+AED\s+({NUMBER})", line)

    def _set(self, name: str, value: str, line: str, status: str = "extracted") -> None:
        self.fields[name] = BillField(value.strip(), self.page, line.strip(), status)

    def _match(self, name: str, pattern: str, line: str) -> None:
        if found := re.search(pattern, line, re.I):
            self._set(name, found.group(1), line)

    def _read_account_line(self, line: str) -> None:
        if "TAQA Distribution" in line:
            self._set("provider", "TAQA Distribution", line)
        for name, pattern in ACCOUNT_PATTERNS.items():
            self._match(name, pattern, line)
        # A credit balance should be negative; if not, a person must check it.
        balance = self.fields["final_balance"]
        if re.search(r"TOTAL IN CREDIT", line, re.I) and balance.value:
            if not balance.value.startswith("-"):
                balance.status = "uncertain"

    def _read_section_line(self, section: str, line: str, following: list[str]) -> None:
        self._read_year_on_year(section, line, following)
        dates = re.findall(SHORT_DATE, line)
        if len(dates) >= 2:
            self._set("period_start", dates[0], line)
            self._set("period_end", dates[1], line)
        self._read_band(section, line)
        for name, pattern in SECTION_PATTERNS.items():
            self._match(f"{section}_{name}", pattern, line)
        self._read_consumption(section, line)

    def _read_year_on_year(self, section: str, line: str, following: list[str]) -> None:
        change = re.search(YEAR_ON_YEAR, line, re.I)
        if change and any("compared to" in text.lower() for text in [line, *following]):
            context = " ".join(text.strip() for text in following)
            self._set(f"{section}_yoy", f"{change[1]} {change[2]}", f"{line} / {context}")

    def _read_band(self, section: str, line: str) -> None:
        row = re.search(BAND_ROW, line, re.I)
        if not row:
            return
        band, rate, rest = row.groups()
        cells = re.findall(BAND_CELL, rest)
        # Columns: previous reading, current reading, days, quantity, charge.
        if len(cells) != 5:
            return
        previous, current, days, quantity, charge = cells
        prefix = f"{section}_{band.lower()}"
        self._set(f"{prefix}_rate", rate, line)
        self._set(f"{prefix}_quantity", quantity, line)
        self._set(f"{prefix}_charge", charge, line)
        optional = {f"{section}_previous": previous, f"{section}_current": current, "days": days}
        for name, value in optional.items():
            if value != "-":
                self._set(name, value, line)
        unit = "kWh" if section == ELECTRICITY else "m³"
        self._set(f"{section}_unit", unit, line, "uncertain")

    def _read_consumption(self, section: str, line: str) -> None:
        if section == ELECTRICITY:
            if total := re.search(TOTAL_ROW, line, re.I):
                self._set("electricity_consumption", total.group(2), line)
        elif re.search(r"Green band", line, re.I):
            # One band does not prove the total, so a person must confirm it.
            if quantity := self.fields["water_green_quantity"].value:
                self._set("water_consumption", quantity, line, "uncertain")
