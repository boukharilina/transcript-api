FROM python:3.11-slim

# tesseract-ocr is only needed for the OCR fallback path (scanned pages);
# native-text PDFs never touch it, but it must be present in prod since we
# can't know in advance which transcripts will need it.
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app

RUN mkdir -p /app/data/uploads

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
