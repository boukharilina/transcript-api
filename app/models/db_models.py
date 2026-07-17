import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Float, ForeignKey, DateTime
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    pass


def _uuid() -> str:
    return str(uuid.uuid4())


class TranscriptRecord(Base):
    __tablename__ = "transcripts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)

    student_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    student_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    university: Mapped[str | None] = mapped_column(String(255), nullable=True)
    program: Mapped[str | None] = mapped_column(String(255), nullable=True)

    gpa: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(16), default="completed")

    file_path: Mapped[str] = mapped_column(String(512))
    raw_text_path: Mapped[str | None] = mapped_column(String(512), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(timezone.utc)
    )

    subjects: Mapped[list["SubjectRecord"]] = relationship(
        back_populates="transcript", cascade="all, delete-orphan"
    )


class SubjectRecord(Base):
    __tablename__ = "subjects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    transcript_id: Mapped[str] = mapped_column(ForeignKey("transcripts.id"))

    name: Mapped[str] = mapped_column(String(255))
    grade: Mapped[str | None] = mapped_column(String(8), nullable=True)
    credits: Mapped[float | None] = mapped_column(Float, nullable=True)
    semester: Mapped[str | None] = mapped_column(String(64), nullable=True)

    transcript: Mapped["TranscriptRecord"] = relationship(back_populates="subjects")
