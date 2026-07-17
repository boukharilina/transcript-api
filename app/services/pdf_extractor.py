# Text extraction: try native PyMuPDF text first (fast, reads the PDF's
# actual text objects), and only fall back to OCR on pages that don't have
# enough native text to work with -- usually means it's a scanned page.
# That way OCR (which is much slower and never 100% accurate) only runs
# where it's actually needed instead of on every page.
#
# PyMuPDF over pdfplumber: it also does the rasterizing we need before
# OCR, so one library covers both jobs. Tesseract over PaddleOCR/cloud
# OCR: free and local, good enough for typed scans -- OCRService wraps it
# so swapping providers later is a one-file change.
from dataclasses import dataclass

import fitz  # PyMuPDF

from app.config import get_settings
from app.core.exceptions import CorruptedPDFError, EmptyDocumentError
from app.services.ocr_service import OCRService


@dataclass
class ExtractionResult:
    text: str
    used_ocr_pages: list[int]
    page_count: int


class PDFExtractor:
    def __init__(self, ocr_service: OCRService | None = None):
        settings = get_settings()
        self.min_native_chars = settings.ocr_min_native_chars
        self.ocr_service = ocr_service or OCRService()

    def extract(self, pdf_bytes: bytes) -> ExtractionResult:
        try:
            doc = fitz.open(stream=pdf_bytes, filetype="pdf")
        except Exception as exc:  # PyMuPDF raises various low-level errors
            raise CorruptedPDFError(
                "The PDF could not be opened. It may be corrupted or not a "
                "valid PDF file."
            ) from exc

        if doc.page_count == 0:
            raise EmptyDocumentError("The PDF contains no pages.")

        page_texts: list[str] = []
        ocr_pages: list[int] = []

        for page_index in range(doc.page_count):
            page = doc.load_page(page_index)
            native_text = page.get_text().strip()

            if len(native_text) >= self.min_native_chars:
                page_texts.append(native_text)
                continue

            # not enough native text -- probably scanned, so rasterize and OCR it
            pixmap = page.get_pixmap(dpi=300)
            image_bytes = pixmap.tobytes("png")
            ocr_text = self.ocr_service.extract_text(image_bytes)
            page_texts.append(ocr_text.strip())
            ocr_pages.append(page_index)

        page_count = doc.page_count
        doc.close()

        full_text = "\n".join(page_texts).strip()

        if not full_text:
            raise EmptyDocumentError(
                "No extractable text was found, even after OCR fallback. "
                "The document may be blank or unreadable."
            )

        return ExtractionResult(
            text=full_text, used_ocr_pages=ocr_pages, page_count=page_count
        )
