import io

import pytest
from fpdf import FPDF
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.main import app
from app.db.session import get_db
from app.models.db_models import Base

#test databse
_engine = create_engine(
    "sqlite:///:memory:",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
_TestSessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)


@pytest.fixture(autouse=True)
def _test_db():
    Base.metadata.create_all(bind=_engine)
    yield
    Base.metadata.drop_all(bind=_engine)


def _override_get_db():
    db = _TestSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture
def client():
    return TestClient(app)


# PDF builders 

SAMPLE_TRANSCRIPT_TEXT = """State University
Official Academic Transcript

Student Name: Jane Doe
Student ID: S1029384
University: State University
Program: B.Sc. Computer Science

Fall 2023
Mathematics I           A    3
Intro to Programming    A-   4
Physics for Engineers   B+   3

Spring 2024
Data Structures         A    4
Linear Algebra          B    3

Cumulative GPA: 3.72
"""


def _build_pdf_bytes(text: str) -> bytes:
    pdf = FPDF()
    pdf.add_page()
    pdf.set_font("Courier", size=11)
    for line in text.splitlines():
        pdf.cell(0, 6, text=line, new_x="LMARGIN", new_y="NEXT")
    return bytes(pdf.output())


@pytest.fixture
def sample_transcript_pdf() -> bytes:
    return _build_pdf_bytes(SAMPLE_TRANSCRIPT_TEXT)


@pytest.fixture
def empty_pdf() -> bytes:
    pdf = FPDF()
    pdf.add_page()
    return bytes(pdf.output())


@pytest.fixture
def corrupted_pdf_bytes() -> bytes:
    # looks like a PDF at a glance but PyMuPDF can't actually parse it
    return b"%PDF-1.4\n%garbage not a real pdf structure\n" + bytes(
        range(256)
    ) * 5
