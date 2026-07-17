def test_valid_pdf_upload_returns_structured_data(client, sample_transcript_pdf):
    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("transcript.pdf", sample_transcript_pdf, "application/pdf")},
    )

    assert response.status_code == 200
    body = response.json()

    assert body["student"]["name"] == "Jane Doe"
    assert body["student"]["student_id"] == "S1029384"
    assert body["gpa"] == 3.72
    assert len(body["subjects"]) == 5
    assert body["subjects"][0]["name"] == "Mathematics I"
    assert body["subjects"][0]["grade"] == "A"
    assert body["subjects"][0]["credits"] == 3.0
    assert body["status"] == "completed"


def test_invalid_file_extension_is_rejected(client):
    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("notes.txt", b"just some text", "text/plain")},
    )

    assert response.status_code == 400
    body = response.json()
    assert body["error"]["code"] == "INVALID_FILE_TYPE"


def test_file_with_pdf_extension_but_wrong_content_is_rejected(client):
    # Renamed non-PDF: extension passes, magic-byte check must catch it.
    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("fake.pdf", b"not really a pdf", "application/pdf")},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "INVALID_FILE_TYPE"


def test_corrupted_pdf_returns_meaningful_error(client, corrupted_pdf_bytes):
    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("broken.pdf", corrupted_pdf_bytes, "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "CORRUPTED_PDF"


def test_empty_pdf_returns_empty_document_error(client, empty_pdf):
    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("empty.pdf", empty_pdf, "application/pdf")},
    )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "EMPTY_DOCUMENT"


def test_file_too_large_is_rejected(client, sample_transcript_pdf, monkeypatch):
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "0")
    get_settings.cache_clear()

    response = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("transcript.pdf", sample_transcript_pdf, "application/pdf")},
    )

    assert response.status_code == 413
    assert response.json()["error"]["code"] == "FILE_TOO_LARGE"

    get_settings.cache_clear()


def test_get_nonexistent_transcript_returns_404(client):
    response = client.get("/api/v1/transcripts/does-not-exist")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "TRANSCRIPT_NOT_FOUND"


def test_get_transcript_after_processing(client, sample_transcript_pdf):
    created = client.post(
        "/api/v1/transcripts/process",
        files={"file": ("transcript.pdf", sample_transcript_pdf, "application/pdf")},
    ).json()

    response = client.get(f"/api/v1/transcripts/{created['id']}")

    assert response.status_code == 200
    assert response.json()["student"]["name"] == "Jane Doe"


def test_list_transcripts(client, sample_transcript_pdf):
    client.post(
        "/api/v1/transcripts/process",
        files={"file": ("transcript.pdf", sample_transcript_pdf, "application/pdf")},
    )

    response = client.get("/api/v1/transcripts")

    assert response.status_code == 200
    assert len(response.json()) == 1


def test_health_check(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
