from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # defaults to local sqlite so you can run this with no setup;
    # set DATABASE_URL for postgres in production
    database_url: str = "sqlite:///./data/transcripts.db"

    # Storage
    storage_path: str = "./data/uploads"

    # Upload limits
    max_upload_size_mb: int = 15

    # OCR
    tesseract_cmd: str = "/usr/bin/tesseract"
    ocr_min_native_chars: int = 40  # fewer chars than this on a page = treat it as scanned

    # App
    log_level: str = "INFO"
    environment: str = "development"

    @property
    def max_upload_size_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    # cached so we don't re-parse env vars on every request
    return Settings()
