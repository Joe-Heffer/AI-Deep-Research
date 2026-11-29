"""Turn a fetched page into plain text."""

import io
import logging

import trafilatura
from pypdf import PdfReader

from .net import Page

MAX_PDF_PAGES = 40
MAX_CHARS = 80_000

logging.getLogger("pypdf").setLevel(logging.ERROR)


def extract_text(page: Page) -> tuple[str, str]:
    """Return (title, text). Text is empty if nothing readable was found."""
    title, text = "", ""
    if page.content_type == "application/pdf":
        try:
            reader = PdfReader(io.BytesIO(page.body))
            title = (reader.metadata.title if reader.metadata else "") or ""
            pages = []
            for pdf_page in reader.pages[:MAX_PDF_PAGES]:
                pages.append(pdf_page.extract_text() or "")
                if sum(map(len, pages)) > MAX_CHARS:
                    break
            text = "\n".join(pages)
        except Exception:  # malformed PDFs raise many unrelated exception types
            return "", ""
    elif page.content_type == "text/plain":
        text = page.body.decode("utf-8", "replace")
    else:
        doc = trafilatura.bare_extraction(page.body, url=page.url, with_metadata=True)
        if doc is not None:
            title, text = doc.title or "", doc.text or ""
    text = text.encode("utf-8", "replace").decode()  # drop lone surrogates from bad PDFs
    return str(title).strip()[:300], text.strip()[:MAX_CHARS]
