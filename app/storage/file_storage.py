# LocalFileStorage just writes to disk, which is all we need for now.
# If we ever need S3, we'd add an S3FileStorage that implements the same
# StorageBackend protocol below -- nothing above this layer would need to change.
from pathlib import Path
from typing import Protocol
import uuid


class StorageBackend(Protocol):
    def save(self, content: bytes, filename: str) -> str:
        """Persist `content`, return a path/URI that `read` can resolve."""
        ...

    def read(self, path: str) -> bytes:
        ...


class LocalFileStorage:
    def __init__(self, base_path: str):
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def save(self, content: bytes, filename: str) -> str:
        safe_name = f"{uuid.uuid4().hex}_{Path(filename).name}"
        dest = self.base_path / safe_name
        dest.write_bytes(content)
        return str(dest)

    def read(self, path: str) -> bytes:
        return Path(path).read_bytes()

    def save_text(self, text: str, filename: str) -> str:
        safe_name = f"{uuid.uuid4().hex}_{filename}"
        dest = self.base_path / safe_name
        dest.write_text(text, encoding="utf-8")
        return str(dest)
