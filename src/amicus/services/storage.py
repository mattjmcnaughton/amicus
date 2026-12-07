"""Uploaded files on local disk, outside the repository, under generated names."""

import hashlib
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from amicus.config import settings
from amicus.services.errors import RejectionError

# Recognised by their first bytes, not by the name or type the browser sent.
MAGIC = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


@dataclass(frozen=True)
class Stored:
    storage_key: str
    content_type: str
    size_bytes: int
    pages: int
    sha256: str


def content_type_of(data: bytes) -> str:
    for magic, content_type in MAGIC:
        if data.startswith(magic):
            return content_type
    raise RejectionError(
        "unsupported_file", "Upload a PDF, PNG or JPEG file.", status_code=415
    )


def page_count(data: bytes, content_type: str) -> int:
    if content_type != "application/pdf":
        return 1
    return max(1, len(re.findall(rb"/Type\s*/Page(?![a-z])", data)))


def path_for(entity_id: uuid.UUID, storage_key: str) -> Path:
    return Path(settings.upload_dir) / str(entity_id) / storage_key


def save(entity_id: uuid.UUID, data: bytes) -> Stored:
    if not data:
        raise RejectionError("empty_file", "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise RejectionError(
            "file_too_large",
            f"Files can be up to {settings.max_upload_bytes // (1024 * 1024)} MB.",
            status_code=413,
        )
    content_type = content_type_of(data)
    key = uuid.uuid4().hex
    path = path_for(entity_id, key)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return Stored(
        storage_key=key,
        content_type=content_type,
        size_bytes=len(data),
        pages=page_count(data, content_type),
        sha256=hashlib.sha256(data).hexdigest(),
    )


def read(entity_id: uuid.UUID, storage_key: str) -> bytes:
    return path_for(entity_id, storage_key).read_bytes()
