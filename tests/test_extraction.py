from unittest.mock import MagicMock

import pytest

from app.core.exceptions import OCRFailureError
from app.services.information_extractor import InformationExtractor
from app.services.pdf_extractor import PDFExtractor
from tests.conftest import SAMPLE_TRANSCRIPT_TEXT, _build_pdf_bytes


# --- InformationExtractor (regex/rule-based parsing) -----------------------

@pytest.fixture
def extractor():
    return InformationExtractor()


def test_gpa_extraction(extractor):
    result = extractor.extract(SAMPLE_TRANSCRIPT_TEXT)
    assert result.gpa == 3.72


def test_gpa_missing_produces_warning_not_error(extractor):
    text_without_gpa = SAMPLE_TRANSCRIPT_TEXT.replace("Cumulative GPA: 3.72", "")
    result = extractor.extract(text_without_gpa)

    assert result.gpa is None
    assert any(w.field == "gpa" for w in result.warnings)


def test_student_info_extraction(extractor):
    result = extractor.extract(SAMPLE_TRANSCRIPT_TEXT)
    assert result.student.name == "Jane Doe"
    assert result.student.student_id == "S1029384"
    assert result.student.university == "State University"
    assert result.student.program == "B.Sc. Computer Science"


def test_subject_extraction_count_and_fields(extractor):
    result = extractor.extract(SAMPLE_TRANSCRIPT_TEXT)

    assert len(result.subjects) == 5
    by_name = {s.name: s for s in result.subjects}

    assert by_name["Mathematics I"].grade == "A"
    assert by_name["Mathematics I"].credits == 3.0
    assert by_name["Mathematics I"].semester == "Fall 2023"

    assert by_name["Data Structures"].grade == "A"
    assert by_name["Data Structures"].semester == "Spring 2024"

    assert by_name["Intro to Programming"].grade == "A-"


def test_no_subjects_found_produces_warning(extractor):
    result = extractor.extract("Just a random document with no table.\nGPA: 3.5")
    assert result.subjects == []
    assert any(w.field == "subjects" for w in result.warnings)


def test_out_of_range_gpa_is_rejected(extractor):
    result = extractor.extract("GPA: 9.99")
    assert result.gpa is None


# --- PDFExtractor + OCR fallback (mocked) -----------------------------------

def test_native_extraction_used_when_text_layer_present():
    pdf_bytes = _build_pdf_bytes(SAMPLE_TRANSCRIPT_TEXT)
    mock_ocr = MagicMock()

    extractor = PDFExtractor(ocr_service=mock_ocr)
    result = extractor.extract(pdf_bytes)

    assert "Jane Doe" in result.text
    assert result.used_ocr_pages == []
    mock_ocr.extract_text.assert_not_called()


def test_ocr_fallback_is_triggered_for_sparse_pages():
    # A page with almost no native text (below ocr_min_native_chars)
    # should be routed through OCRService.
    pdf_bytes = _build_pdf_bytes("Hi")
    mock_ocr = MagicMock()
    mock_ocr.extract_text.return_value = "OCR RECOVERED TEXT: GPA 3.5"

    extractor = PDFExtractor(ocr_service=mock_ocr)
    extractor.min_native_chars = 1000  # force every page to look "sparse"
    result = extractor.extract(pdf_bytes)

    mock_ocr.extract_text.assert_called_once()
    assert "OCR RECOVERED TEXT" in result.text
    assert result.used_ocr_pages == [0]


def test_ocr_failure_propagates_as_ocr_failure_error():
    pdf_bytes = _build_pdf_bytes("Hi")
    mock_ocr = MagicMock()
    mock_ocr.extract_text.side_effect = OCRFailureError("tesseract crashed")

    extractor = PDFExtractor(ocr_service=mock_ocr)
    extractor.min_native_chars = 1000

    with pytest.raises(OCRFailureError):
        extractor.extract(pdf_bytes)
