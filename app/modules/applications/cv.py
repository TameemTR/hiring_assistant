"""Checks an uploaded CV and pulls the text out of it. Pure functions: no database, no HTTP."""

import io
import logging
from pathlib import PurePath

from pypdf import PdfReader

from app.core.exceptions import InvalidInputError

logger = logging.getLogger(__name__)

MAX_CV_BYTES = 2_000_000
MAX_CV_PAGES = 10
MAX_CV_TEXT_CHARS = 20_000
MIN_CV_TEXT_CHARS = 30


def clean_filename(filename: str | None) -> str:
    """Keep only the file name (no folders), at most 255 characters."""
    name = PurePath((filename or "cv.pdf").replace("\\", "/")).name
    name = "".join(ch for ch in name if ch.isprintable())[:255]
    return name or "cv.pdf"


def validate_pdf_bytes(filename: str | None, data: bytes) -> None:
    if not clean_filename(filename).lower().endswith(".pdf"):
        raise InvalidInputError("The CV must be a PDF file.")
    if len(data) > MAX_CV_BYTES:
        raise InvalidInputError("The CV is larger than 2 MB.")
    # The first bytes of a real PDF. A renamed text or image file fails here.
    if not data.startswith(b"%PDF-"):
        raise InvalidInputError("The CV must be a real PDF file.")


def extract_cv_text(data: bytes) -> str:
    """Return the text of the first pages. This is CPU work, so call it in a thread."""
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise InvalidInputError("The PDF is password protected.")
        if len(reader.pages) > MAX_CV_PAGES:
            raise InvalidInputError(f"The CV has more than {MAX_CV_PAGES} pages.")
        text = "\n".join((page.extract_text() or "") for page in reader.pages)
    except InvalidInputError:
        raise
    except Exception:
        logger.warning("Could not read an uploaded PDF", exc_info=True)
        raise InvalidInputError("The PDF could not be read.") from None

    # PostgreSQL text cannot hold NUL characters.
    text = text.replace("\x00", "").strip()
    if len(text) < MIN_CV_TEXT_CHARS:
        raise InvalidInputError(
            "No text found in the PDF. Scanned images are not supported."
        )
    return text[:MAX_CV_TEXT_CHARS]
