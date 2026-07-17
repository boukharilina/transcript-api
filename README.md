# Transcript Processing API

A small REST API that takes a university transcript PDF and gives you back structured data: student name, ID, university, program, GPA, and the list of courses with grades, credits and semesters.



## Project structure

```
transcript-api/
├── app/
│   ├── main.py                    # FastAPI app, middleware, error handlers
│   ├── config.py                  # settings (pydantic-settings)
│   ├── api/v1/transcripts.py      # HTTP routes, thin - just calls the service
│   ├── core/
│   │   ├── exceptions.py          # one exception per failure mode
│   │   └── logging.py             # structured logs + request id
│   ├── models/
│   │   ├── schemas.py             # Pydantic request/response models
│   │   └── db_models.py           # SQLAlchemy models
│   ├── services/
│   │   ├── pdf_extractor.py       # native text extraction + OCR fallback
│   │   ├── ocr_service.py         # Tesseract wrapper
│   │   ├── information_extractor.py  # regex-based field extraction
│   │   └── transcript_service.py  # runs the whole pipeline
│   ├── db/
│   │   ├── session.py             # engine/session setup
│   │   └── repository.py          # repository pattern over the ORM
│   └── storage/file_storage.py    # local disk storage (S3-ready interface)
├── tests/
│   ├── conftest.py                # test db, test client, synthetic PDFs
│   ├── test_upload.py             # HTTP-level tests
│   └── test_extraction.py         # unit tests for the parsing logic
├── ARCHITECTURE.md
├── requirements.txt
└── .env.example
```

## What you need

- Python 3.11+
- Postgres, if you want to run it like production - not needed locally,
  SQLite is the default
- Tesseract, only if you actually want to test the OCR path on a scanned
  PDF. Typed transcripts never touch it, and the tests mock OCR out
  entirely, so `pytest` runs fine without it installed.

## Getting it running

```bash
git clone <repo-url>
cd transcript-api
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env

uvicorn app.main:app --reload
```

Then:

- API: `http://localhost:8000`
- Swagger UI: `http://localhost:8000/docs`
- OpenAPI schema: `http://localhost:8000/openapi.json`
- Health check: `GET /health`

Or with Docker, if you'd rather not set up Python locally:

```bash
docker compose up --build
```

That spins up the API and a real Postgres instance together.

## API

### `POST /api/v1/transcripts/process`

Upload a transcript PDF and get the structured result back. Runs
synchronously - the response only comes back once the whole pipeline has
finished.

Send it as `multipart/form-data`, field name `file`:

```bash
curl -X POST http://localhost:8000/api/v1/transcripts/process \
  -F "file=@transcript.pdf;type=application/pdf"
```

`200 OK`:

```json
{
  "id": "7eb13936-b3da-4727-a809-fa4353c17687",
  "status": "completed",
  "student": {
    "name": "Jane Doe",
    "student_id": "S1029384",
    "university": "State University",
    "program": "B.Sc. Computer Science"
  },
  "gpa": 3.72,
  "subjects": [
    { "name": "Mathematics I", "grade": "A", "credits": 3.0, "semester": "Fall 2023" }
  ],
  "warnings": [],
  "created_at": "2026-07-17T13:01:52.223991"
}
```

`status` is one of:

- `completed` - everything was found
- `partial` - some fields are missing, check `warnings[]` for which ones
- `failed` - nothing usable came out of the document at all. Still a
  `200`, since the request itself was handled fine - it's the transcript
  that had no readable data.

Errors all come back in the same shape, no matter what went wrong:

```json
{ "error": { "code": "INVALID_FILE_TYPE", "message": "Only PDF files are accepted." } }
```

| Status | `code` | Cause |
|---|---|---|
| 400 | `INVALID_FILE_TYPE` | Not a PDF - wrong extension or bad magic bytes |
| 413 | `FILE_TOO_LARGE` | Bigger than `MAX_UPLOAD_SIZE_MB` |
| 422 | `CORRUPTED_PDF` | Says it's a PDF, but can't actually be opened |
| 422 | `EMPTY_DOCUMENT` | No pages, or no text anywhere even after OCR |
| 422 | `UNEXPECTED_FORMAT` | Text came out fine, doesn't read like a transcript |
| 502 | `OCR_FAILURE` | Tesseract failed on a scanned page |
| 500 | `INTERNAL_ERROR` | Something unhandled - logged server-side |

### `GET /api/v1/transcripts/{id}`

Get a previously processed transcript back. `404 TRANSCRIPT_NOT_FOUND` if
the id doesn't exist.

### `GET /api/v1/transcripts?limit=50&offset=0`

List processed transcripts, most recent first.

The full request/response schemas (with examples) are generated straight
from the Pydantic models and live at `/docs` and `/openapi.json` - there's
no hand-written API doc to go stale.

## Tests

```bash
pytest -v
pytest --cov=app   # with coverage
```

- **`tests/test_upload.py`** - hits the API over HTTP: a valid upload,
  wrong file extension, a `.pdf`-named file that isn't actually a PDF,
  a corrupted PDF, an empty PDF, an oversized upload, a 404 on an unknown
  id, listing/fetching after processing, and the error format itself.
- **`tests/test_extraction.py`** - unit-level, no HTTP or database
  involved: GPA extraction, student info extraction, parsing the
  subject/grade/credit table, a missing GPA producing a warning instead
  of a hard failure, an out-of-range GPA getting rejected.
- OCR is mocked out with `MagicMock` in the extraction tests
  (`test_ocr_fallback_is_triggered_for_sparse_pages`,
  `test_ocr_failure_propagates_as_ocr_failure_error`), so the suite runs
  in CI without a Tesseract binary, and both success and failure can be
  simulated on purpose instead of depending on real scan quality.
- Test PDFs are generated on the fly with `fpdf2`
  (`tests/conftest.py::_build_pdf_bytes`) from one shared block of sample
  text - no binary fixture files to keep around, and both test files test
  against the exact same source text.
