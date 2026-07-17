# Architecture

## 1. How the pieces fit together

```mermaid
flowchart TB
    Client["Client (web / mobile / integration)"]
    Gateway["API Gateway (optional)\nrate limiting, auth, TLS termination"]
    API["Backend API (FastAPI)\napp/main.py + app/api/v1/*"]
    Storage["File Storage\nlocal disk (demo) / S3 (prod)"]
    Pipeline["Processing Service\nTranscriptService"]
    PDF["PDF Extractor (PyMuPDF)"]
    OCR["OCR Service (Tesseract\nswappable for PaddleOCR / Document AI)"]
    Extract["Extraction Engine\nInformationExtractor (regex)"]
    DB[("Database\nPostgreSQL")]
    Logs["Logging & Monitoring\nstructured logs, request_id, latency"]

    Client -->|"POST /api/v1/transcripts/process"| Gateway --> API
    API --> Pipeline
    Pipeline -->|save original PDF| Storage
    Pipeline --> PDF
    PDF -->|native text OK| Extract
    PDF -->|sparse/scanned page| OCR --> Extract
    Extract -->|structured data| Pipeline
    Pipeline -->|persist| DB
    Pipeline -->|JSON response| API --> Client
    API -.-> Logs
    Pipeline -.-> Logs
```

## 2. What happens on a single request

```mermaid
flowchart LR
    A[PDF Upload] --> B[Document Validation]
    B --> C[Text Extraction / OCR]
    C --> D[Preprocessing]
    D --> E[Information Extraction]
    E --> F[Data Validation]
    F --> G[Persist to DB]
    G --> H[JSON Response]
```

Each box is one class, doing one job:

| Stage | Module |
|---|---|
| Document Validation | `TranscriptService.validate_upload` (extension, magic bytes, size) |
| Text Extraction / OCR | `PDFExtractor` (native PyMuPDF, `OCRService` fallback) |
| Preprocessing | `TranscriptService._preprocess` (whitespace normalization) |
| Information Extraction | `InformationExtractor` (regex field/table parsing) |
| Data Validation | `TranscriptService._determine_status` + per-field checks (GPA bounds etc.) |
| Persist | `TranscriptRepository` over SQLAlchemy models |
| JSON Response | `TranscriptResponse` (Pydantic) |

`TranscriptService` just calls these in order - it doesn't parse anything
itself. Each piece works on its own, which is why `tests/test_extraction.py`
can test the regex rules and the OCR fallback with no API or database
involved.

## 3. Why these tools

**FastAPI, not Flask or Django.** FastAPI validates requests and builds
the docs straight from the Pydantic models in `app/models/schemas.py` -
no extra work, and nothing to keep in sync by hand. Flask would mean
writing all of that myself. Django brings an admin panel, templates, and
a heavy ORM this project has no use for.

**PyMuPDF for text, Tesseract only when needed.** PyMuPDF reads a PDF's
real text, so it's fast and accurate on typed pages. It also rasterizes
pages, which is what OCR needs, so one library covers both jobs.
`PDFExtractor` always tries native text first. Only a page with too little
text (under `OCR_MIN_NATIVE_CHARS`) gets sent through OCR. That way OCR,
which is slow and never perfect, only runs where it's actually needed.
Tesseract is free and local - good enough for now. PaddleOCR or a cloud
provider (AWS Textract, Google Document AI) would do better on messy
scans, but cost money or need a network call. `OCRService` keeps that
swap easy later.

**Regex for extraction, not an LLM.** Transcripts are semi-structured:
labelled fields plus a fairly predictable table. Regex is fast, free, and
every match traces back to the exact text that produced it. If a field
isn't found, it returns `None` with a warning instead of guessing - that
matters when the value is someone's GPA. An LLM makes more sense once
formats vary too much between institutions for regex to keep up; at that
point, a hybrid (regex for the simple fields, an LLM just for the subject
table, still validated against the same models) is the natural next step.

**PostgreSQL, not MongoDB.** One transcript has many subjects - that's a
real relationship, not a loose document. Postgres gives foreign keys,
atomic writes, and real joins for reporting later. MongoDB would fit
better if every institution had a wildly different format and the plan
was to store the raw blob as-is. That's not the case here - the target
shape (`student`, `gpa`, `subjects[]`) is fixed no matter what the source
PDF looks like.

Schema, see `app/models/db_models.py` for the real thing:

```
transcripts                       subjects
------------                      ------------
id (PK)                           id (PK)
student_name                      transcript_id (FK -> transcripts.id)
student_id                        name
university                        grade
program                           credits
gpa                                semester
status
file_path
raw_text_path
created_at
```

Locally it runs on SQLite by default so there's nothing to install just to
try it out. Production points `DATABASE_URL` at Postgres instead - same
code either way, since SQLAlchemy handles the dialect difference.

## 4. How errors are handled

Every failure has its own exception class in `app/core/exceptions.py`,
each carrying an HTTP status and a short machine-readable code. One
handler in `app/main.py` (`handle_api_error`) turns any of them into the
same envelope:

```json
{ "error": { "code": "INVALID_FILE_TYPE", "message": "Only PDF files are accepted." } }
```

| Failure | Exception | HTTP | Raised in |
|---|---|---|---|
| Non-PDF extension or bad magic bytes | `InvalidFileTypeError` | 400 | `TranscriptService.validate_upload` |
| File over the size limit | `FileTooLargeError` | 413 | `TranscriptService.validate_upload` |
| PyMuPDF can't open the file | `CorruptedPDFError` | 422 | `PDFExtractor.extract` |
| No pages / no extractable text anywhere | `EmptyDocumentError` | 422 | `PDFExtractor.extract` |
| Tesseract call fails | `OCRFailureError` | 502 | `OCRService.extract_text` |
| Text extracted but doesn't look like a transcript | `UnexpectedFormatError` | 422 | `TranscriptService.process` |
| GPA/name/subjects not found | not an error - `warnings[]` on a 200, `status: "partial"` | 200 | `InformationExtractor.extract` |
| Transcript id doesn't exist | `TranscriptNotFoundError` | 404 | `app/api/v1/transcripts.py` |
| Anything unanticipated | generic handler -> `INTERNAL_ERROR` | 500 | `app/main.py::handle_unexpected_error` |

A missing GPA is not treated as an error on purpose. A partially-readable
transcript still comes back with useful data and `status: "partial"`,
instead of failing the whole request over one field.

## 5. What I'd change first at real scale

`POST /process` is synchronous right now - it blocks until the pipeline
finishes. Simplest to build and test, but two things would need to change
before this could handle real volume:

1. **Move processing to a background worker.** Once OCR-heavy documents
   start making requests take several seconds, `POST /process` should
   just enqueue the job (Celery/RQ/SQS + a worker) and return
   `202 Accepted` with a `status: "queued"` record right away. `GET
   /transcripts/{id}` already exists for polling; a webhook could be
   added on top of it.
2. **Swap storage for S3.** `LocalFileStorage` already sits behind a
   `StorageBackend` protocol, so an S3-backed implementation is a drop-in
   replacement - nothing above the storage layer needs to know.
