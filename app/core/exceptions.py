class TranscriptAPIError(Exception):
    """Base class for all handled application errors."""

    status_code: int = 500
    code: str = "INTERNAL_ERROR"

    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


# 400-level: caller / input problems

class InvalidFileTypeError(TranscriptAPIError):
    status_code = 400
    code = "INVALID_FILE_TYPE"


class FileTooLargeError(TranscriptAPIError):
    status_code = 413
    code = "FILE_TOO_LARGE"


class CorruptedPDFError(TranscriptAPIError):
    status_code = 422
    code = "CORRUPTED_PDF"


class EmptyDocumentError(TranscriptAPIError):
    status_code = 422
    code = "EMPTY_DOCUMENT"


class UnexpectedFormatError(TranscriptAPIError):
    """Text was extracted, but it doesn't look like a transcript at all."""

    status_code = 422
    code = "UNEXPECTED_FORMAT"


class TranscriptNotFoundError(TranscriptAPIError):
    status_code = 404
    code = "TRANSCRIPT_NOT_FOUND"


# 502/500-level: our own pipeline failed

class OCRFailureError(TranscriptAPIError):
    status_code = 502
    code = "OCR_FAILURE"


class ExtractionFailureError(TranscriptAPIError):
    status_code = 422
    code = "EXTRACTION_FAILURE"


class InternalProcessingError(TranscriptAPIError):
    status_code = 500
    code = "INTERNAL_ERROR"
