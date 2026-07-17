from fastapi import APIRouter, Depends, UploadFile, File, Query
from sqlalchemy.orm import Session

from app.core.exceptions import TranscriptNotFoundError
from app.db.repository import TranscriptRepository
from app.db.session import get_db
from app.models.schemas import TranscriptResponse
from app.services.transcript_service import TranscriptService

router = APIRouter(prefix="/api/v1/transcripts", tags=["transcripts"])


def get_transcript_service(db: Session = Depends(get_db)) -> TranscriptService:
    return TranscriptService(repository=TranscriptRepository(db))


@router.post(
    "/process",
    response_model=TranscriptResponse,
    summary="Upload and process a transcript PDF",
    description=(
        "Accepts a single transcript PDF, runs the extraction pipeline "
        "(validation -> text extraction/OCR -> information extraction -> "
        "persistence), and returns the structured result synchronously."
    ),
)
async def process_transcript(
    file: UploadFile = File(..., description="Transcript PDF file"),
    service: TranscriptService = Depends(get_transcript_service),
) -> TranscriptResponse:
    content = await file.read()
    return service.process(filename=file.filename or "upload.pdf", content=content)


@router.get(
    "/{transcript_id}",
    response_model=TranscriptResponse,
    summary="Get a previously processed transcript",
)
def get_transcript(
    transcript_id: str,
    service: TranscriptService = Depends(get_transcript_service),
) -> TranscriptResponse:
    record = service.repository.get(transcript_id)
    if record is None:
        raise TranscriptNotFoundError(
            f"No transcript found with id '{transcript_id}'."
        )
    return TranscriptService.record_to_response(record)


@router.get(
    "",
    response_model=list[TranscriptResponse],
    summary="List processed transcripts",
)
def list_transcripts(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    service: TranscriptService = Depends(get_transcript_service),
) -> list[TranscriptResponse]:
    records = service.repository.list(limit=limit, offset=offset)
    return [TranscriptService.record_to_response(r) for r in records]
