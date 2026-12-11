"""Read text and images from PDF files."""

import io

import pypdfium2
from pypdf import PdfReader
from pypdf.errors import PyPdfError

from utility_insight.config import MAX_PDF_PAGES
from utility_insight.core.errors import InsightError

RENDER_SCALE = 2
# Where the address appears on page one: left, top, right, bottom.
ADDRESS_AREA = (0.68, 0.06, 1.0, 0.14)


def read_pages(data: bytes) -> list[str]:
    """Return the text of each page, keeping the visual column layout."""
    if not data.startswith(b"%PDF-"):
        raise InsightError("Please select a PDF file.")
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InsightError("Password-protected PDFs are not supported.")
        if len(reader.pages) > MAX_PDF_PAGES:
            raise InsightError(f"PDF exceeds the {MAX_PDF_PAGES}-page limit.")
        return [page.extract_text(extraction_mode="layout") or "" for page in reader.pages]
    except PyPdfError as exc:
        raise InsightError("Unable to process this file. Check that it is a readable PDF.") from exc


def render_page(data: bytes, index: int, *, address_only: bool = False) -> bytes:
    """Return a page, or just its address area, as a PNG image."""
    with pypdfium2.PdfDocument(data) as document:
        image = document[index].render(scale=RENDER_SCALE).to_pil()
    if address_only:
        width, height = image.size
        left, top, right, bottom = ADDRESS_AREA
        image = image.crop(
            (int(width * left), int(height * top), int(width * right), int(height * bottom))
        )
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()
