# these are the public API contract -- kept separate from the ORM models in
# db_models.py so we can change the database schema without breaking clients
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field, ConfigDict


class ProcessingStatus(str, Enum):
    COMPLETED = "completed"
    PARTIAL = "partial"  # extracted, but some expected fields are missing
    FAILED = "failed"


class StudentInfo(BaseModel):
    name: Optional[str] = Field(None, examples=["Jane Doe"])
    student_id: Optional[str] = Field(None, examples=["S1029384"])
    university: Optional[str] = Field(None, examples=["State University"])
    program: Optional[str] = Field(None, examples=["B.Sc. Computer Science"])


class Subject(BaseModel):
    name: str = Field(..., examples=["Mathematics I"])
    grade: Optional[str] = Field(None, examples=["A"])
    credits: Optional[float] = Field(None, examples=[3.0])
    semester: Optional[str] = Field(None, examples=["Fall 2023"])


class ExtractionWarning(BaseModel):
    field: str
    message: str


class TranscriptResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    status: ProcessingStatus
    student: StudentInfo
    gpa: Optional[float] = None
    subjects: list[Subject] = []
    warnings: list[ExtractionWarning] = []
    created_at: datetime


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    error: ErrorDetail
