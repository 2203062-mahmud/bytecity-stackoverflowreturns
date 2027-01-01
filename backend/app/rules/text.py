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
    return "\n".join(pages).strip()
