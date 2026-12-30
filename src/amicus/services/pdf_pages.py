"""A PDF's own text layer, read locally page by page (pypdf), never by a model.

Per the approved privacy plan, text comes first from the PDF's text layer; only
pages without one (scans, photos) go to a vision model, and only those pages
(`subset`). Each page's text is stored sealed in `document_pages`.

A page "has text" when its layer holds at least MIN_TEXT_CHARS non-space
characters, so a scanned page that carries only a stamped page number or a fax
header still goes to the model as an image.
"""

import io
import logging

from pypdf import PdfReader, PdfWriter
from pypdf.errors import PdfReadError

from amicus.services.errors import RejectionError

# Bounds the model calls (and their cost) one upload can cause.
MAX_PAGES = 300
MIN_TEXT_CHARS = 20

# pypdf logs parser warnings through stdlib logging; keep them off stdout.
logging.getLogger("pypdf").disabled = True


def _reader(data: bytes) -> PdfReader:
    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted and not reader.decrypt(""):
            raise PdfReadError("encrypted")
        count = len(reader.pages)
    except (PdfReadError, ValueError, KeyError, TypeError, OSError):
        raise RejectionError(
            "unreadable_pdf",
            "This PDF could not be read. Remove any password and upload it again.",
            status_code=415,
        ) from None
    if count > MAX_PAGES:
        raise RejectionError(
            "too_many_pages",
            f"PDFs can have up to {MAX_PAGES} pages. Upload the pages that "
            "list your claims.",
            status_code=413,
        )
    return reader


def page_texts(data: bytes) -> list[str]:
    """Each page's text layer, in order; "" for a page without one."""
    texts = []
    for page in _reader(data).pages:
        try:
            texts.append(page.extract_text() or "")
        except Exception:  # a page pypdf cannot read goes to the model as an image
            texts.append("")
    return texts


def has_text(text: str) -> bool:
    return len("".join(text.split())) >= MIN_TEXT_CHARS


def subset(data: bytes, pages: list[int]) -> bytes:
    """A PDF of just these 1-based pages, in order."""
    reader = _reader(data)
    writer = PdfWriter()
    for page in pages:
        writer.add_page(reader.pages[page - 1])
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()
