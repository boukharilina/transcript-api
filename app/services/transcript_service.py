# Runs the whole pipeline in order:
#   validate -> extract text (+ OCR) -> clean up -> pull out fields ->
#   decide status -> save -> build response
# Each step lives in its own class (PDFExtractor, InformationExtractor,
# TranscriptRepository) so this file just sequences them -- no parsing here.
import re

from app.core.exceptions import (
    InvalidFileTypeError,
    FileTooLargeError,
    UnexpectedFormatError,
)
from app.core.logging import get_logger
from app.config import get_settings
from app.db.repository import TranscriptRepository
from app.models.db_models import TranscriptRecord, SubjectRecord
from app.models.schemas import TranscriptResponse, ProcessingStatus
from app.services.pdf_extractor import PDFExtractor
from app.services.information_extractor import InformationExtractor
from app.storage.file_storage import LocalFileStorage

logger = get_logger(__name__)

# quick sanity check before bothering with structured extraction -- if none
# of these words show up anywhere, it's probably not a transcript at all
# (someone uploaded a resume, a syllabus, whatever) so bail out early
_TRANSCRIPT_KEYWORDS = re.compile(
    r"transcript|grade|gpa|credit|semester|course|university|college",
    re.IGNORECASE,
)


class TranscriptService:
    def __init__(
        self,
        repository: TranscriptRepository,
        pdf_extractor: PDFExtractor | None = None,
        information_extractor: InformationExtractor | None = None,
        storage: LocalFileStorage | None = None,
    ):
        settings = get_settings()
        self.repository = repository
        self.pdf_extractor = pdf_extractor or PDFExtractor()
        self.information_extractor = information_extractor or InformationExtractor()
        self.storage = storage or LocalFileStorage(settings.storage_path)
        self.settings = settings

    def validate_upload(self, filename: str, content: bytes) -> None:
        if not filename.lower().endswith(".pdf"):
            raise InvalidFileTypeError("Only PDF files are accepted.")

        # catches a renamed .jpg or similar that a filename check alone would miss
        if not content.startswith(b"%PDF-"):
            raise InvalidFileTypeError(
                "File does not appear to be a valid PDF (bad file signature)."
            )

        if len(content) == 0:
            raise InvalidFileTypeError("Uploaded file is empty.")

        if len(content) > self.settings.max_upload_size_bytes:
            raise FileTooLargeError(
                f"File exceeds the maximum allowed size of "
                f"{self.settings.max_upload_size_mb}MB."
            )

    def process(self, filename: str, content: bytes) -> TranscriptResponse:
        self.validate_upload(filename, content)

        extraction = self.pdf_extractor.extract(content)
        logger.info(
            "Extracted %d chars from %d page(s), OCR used on pages %s",
            len(extraction.text),
            extraction.page_count,
            extraction.used_ocr_pages,
        )

        # trims blank-line runs etc, but leaves column spacing alone --
        # _split_columns() in the extractor needs it
        clean_text = self._preprocess(extraction.text)

        if not _TRANSCRIPT_KEYWORDS.search(clean_text):
            raise UnexpectedFormatError(
                "The document does not appear to be an academic transcript."
            )

        result = self.information_extractor.extract(clean_text)
        status = self._determine_status(result)

        # keep the original file + raw text around too, mainly so we can
        # go back and check what the extractor was looking at
        file_path = self.storage.save(content, filename)
        raw_text_path = self.storage.save_text(clean_text, f"{filename}.txt")

        record = TranscriptRecord(
            student_name=result.student.name,
            student_id=result.student.student_id,
            university=result.student.university,
            program=result.student.program,
            gpa=result.gpa,
            status=status.value,
            file_path=file_path,
            raw_text_path=raw_text_path,
        )
        record.subjects = [
            SubjectRecord(
                name=s.name, grade=s.grade, credits=s.credits, semester=s.semester
            )
            for s in result.subjects
        ]

        saved = self.repository.create(record)

        return self._to_response(saved, result.warnings, status)

    # -- helpers -------------------------------------------------------

    def _preprocess(self, text: str) -> str:
        # Normalize whitespace artifacts common in PDF/OCR output without
        # collapsing the column spacing that _split_columns() relies on:
        # only trim trailing spaces and collapse blank-line runs.
        lines = [ln.rstrip() for ln in text.splitlines()]
        cleaned: list[str] = []
        blank_run = 0
        for ln in lines:
            if ln == "":
                blank_run += 1
                if blank_run > 1:
                    continue
            else:
                blank_run = 0
            cleaned.append(ln)
        return "\n".join(cleaned)

    def _determine_status(self, result) -> ProcessingStatus:
        if not result.subjects and result.gpa is None:
            return ProcessingStatus.FAILED
        if result.warnings:
            return ProcessingStatus.PARTIAL
        return ProcessingStatus.COMPLETED

    def _to_response(self, record, warnings, status) -> TranscriptResponse:
        from app.models.schemas import StudentInfo, Subject

        return TranscriptResponse(
            id=record.id,
            status=status,
            student=StudentInfo(
                name=record.student_name,
                student_id=record.student_id,
                university=record.university,
                program=record.program,
            ),
            gpa=record.gpa,
            subjects=[
                Subject(
                    name=s.name, grade=s.grade, credits=s.credits, semester=s.semester
                )
                for s in record.subjects
            ],
            warnings=warnings,
            created_at=record.created_at,
        )

    @staticmethod
    def record_to_response(record) -> TranscriptResponse:
        # used by the GET endpoints -- there's no fresh warnings list here
        # since nothing was just extracted, so status comes from the stored record
        from app.models.schemas import StudentInfo, Subject

        return TranscriptResponse(
            id=record.id,
            status=ProcessingStatus(record.status),
            student=StudentInfo(
                name=record.student_name,
                student_id=record.student_id,
                university=record.university,
                program=record.program,
            ),
            gpa=record.gpa,
            subjects=[
                Subject(
                    name=s.name, grade=s.grade, credits=s.credits, semester=s.semester
                )
                for s in record.subjects
            ],
            warnings=[],
            created_at=record.created_at,
        )
