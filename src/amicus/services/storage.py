"""Uploaded files, sealed in Postgres (services/crypto.py), never on disk.

The browser's file name and type are ignored: content type comes from the
first bytes, and each file is bound to its document's ID.
"""

import hashlib
import re
import uuid
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.models import DocumentFile
from amicus.services import crypto
from amicus.services.errors import NotFoundError, RejectionError

# Recognised by their first bytes, not by the name or type the browser sent.
MAGIC = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)


@dataclass(frozen=True)
class Stored:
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


def save(session: AsyncSession, document_id: uuid.UUID, data: bytes) -> Stored:
    """Checks the file and adds it, sealed, for the document with this ID."""
    if not data:
        raise RejectionError("empty_file", "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise RejectionError(
            "file_too_large",
            f"Files can be up to {settings.max_upload_bytes // (1024 * 1024)} MB.",
            status_code=413,
        )
    content_type = content_type_of(data)
    version, wrapped, ciphertext = crypto.seal_file(data, document_id.bytes)
    session.add(
        DocumentFile(
            document_id=document_id,
            key_version=version,
            wrapped_key=wrapped,
            ciphertext=ciphertext,
        )
    )
    return Stored(
        content_type=content_type,
        size_bytes=len(data),
        pages=page_count(data, content_type),
        sha256=hashlib.sha256(data).hexdigest(),
    )


async def read(session: AsyncSession, document_id: uuid.UUID) -> bytes:
    """The document's file. Check the caller may reach the document first."""
    stored = await session.get(DocumentFile, document_id)
    if stored is None:
        raise NotFoundError()
    return crypto.open_file(
        stored.key_version, stored.wrapped_key, stored.ciphertext, document_id.bytes
    )
