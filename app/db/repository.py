# the service layer only ever talks to this class, never the ORM directly --
# keeps SQLAlchemy out of the business logic and gives us a seam to mock in tests
from sqlalchemy.orm import Session

from app.models.db_models import TranscriptRecord, SubjectRecord


class TranscriptRepository:
    def __init__(self, db: Session):
        self.db = db

    def create(self, record: TranscriptRecord) -> TranscriptRecord:
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        return record

    def get(self, transcript_id: str) -> TranscriptRecord | None:
        return self.db.get(TranscriptRecord, transcript_id)

    def list(self, limit: int = 50, offset: int = 0) -> list[TranscriptRecord]:
        return (
            self.db.query(TranscriptRecord)
            .order_by(TranscriptRecord.created_at.desc())
            .offset(offset)
            .limit(limit)
            .all()
        )
