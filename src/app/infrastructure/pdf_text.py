"""Text layer of an uploaded PDF. Scanned PDFs have none and come back empty."""

from __future__ import annotations

import io

from pypdf import PdfReader
from pypdf.errors import PyPdfError

from app.domain.errors import InvalidRequest

MAX_PAGES = 20  # a CV never needs more; bounds the work an upload can force


def pdf_text(blob: bytes) -> str:
    try:
        reader = PdfReader(io.BytesIO(blob))
        if reader.is_encrypted:
            raise InvalidRequest("encrypted PDF")
        return "\n".join(page.extract_text() or "" for page in reader.pages[:MAX_PAGES]).strip()
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError) as err:
        raise InvalidRequest("not a readable PDF") from err
