"""Reads the text of a bank document. A scan with no text stays empty."""

from io import BytesIO

from pypdf import PdfReader
from pypdf.errors import PdfReadError


def pdf_text(content: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(content))
        pages = [page.extract_text() or "" for page in reader.pages]
    except (PdfReadError, ValueError, OSError):
        return ""
    return without_nul("\n".join(pages)).strip()


def without_nul(text: str) -> str:
    """PostgreSQL can't store this character, and some PDFs and messages contain it."""
    return text.replace("\x00", "")
