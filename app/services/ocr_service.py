# kept small and isolated on purpose -- tests mock this whole class out so
# the pipeline can be tested without a tesseract binary, and swapping in a
# different OCR engine later is just a change to this one file
import io

import pytesseract
from PIL import Image

from app.config import get_settings
from app.core.exceptions import OCRFailureError


class OCRService:
    def __init__(self, tesseract_cmd: str | None = None):
        settings = get_settings()
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd or settings.tesseract_cmd

    def extract_text(self, image_bytes: bytes) -> str:
        try:
            image = Image.open(io.BytesIO(image_bytes))
            return pytesseract.image_to_string(image)
        except Exception as exc:
            raise OCRFailureError(
                "OCR processing failed for a page of this document."
            ) from exc
