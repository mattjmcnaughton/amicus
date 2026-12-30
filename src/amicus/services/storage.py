"""Uploaded files, sealed in Postgres (services/crypto.py), never on disk.

The browser's file name and type are ignored: content type comes from the
first bytes, and each file is bound to its document's ID.

Every image is decoded and re-encoded before it is stored, so EXIF and other
metadata (GPS location, camera, device, comments) never reach storage or a
model. The EXIF orientation is applied first, so phone photos stay upright.
PNG screenshots stay PNG; JPEG, HEIC/HEIF (iPhone photos) and WebP become JPEG.
"""

import hashlib
import io
import re
import uuid
from dataclasses import dataclass

import pillow_heif
from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.models import DocumentFile
from amicus.services import crypto
from amicus.services.errors import NotFoundError, RejectionError

pillow_heif.register_heif_opener()

# Recognised by their first bytes, not by the name or type the browser sent.
MAGIC = (
    (b"%PDF-", "application/pdf"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
    (b"\xff\xd8\xff", "image/jpeg"),
)
# ISO BMFF `ftyp` brands of HEIC/HEIF images (phone photos).
HEIF_BRANDS = {b"heic", b"heix", b"hevc", b"mif1", b"msf1"}
JPEG_QUALITY = 90


@dataclass(frozen=True)
class Stored:
    content_type: str
    size_bytes: int
    pages: int
    sha256: str
    # The bytes stored: re-encoded without metadata for images, else as sent.
    data: bytes


def _is_heif(data: bytes) -> bool:
    if data[4:8] != b"ftyp":
        return False
    size = int.from_bytes(data[:4], "big")
    brands = [data[8:12]] + [
        data[i : i + 4] for i in range(16, min(size, len(data), 256), 4)
    ]
    return any(brand in HEIF_BRANDS for brand in brands)


def content_type_of(data: bytes) -> str:
    for magic, content_type in MAGIC:
        if data.startswith(magic):
            return content_type
    if _is_heif(data):
        return "image/heic"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    raise RejectionError(
        "unsupported_file",
        "Upload a PDF, PNG, JPEG, HEIC or WebP file.",
        status_code=415,
    )


def clean_image(data: bytes, content_type: str) -> tuple[bytes, str]:
    """The image upright and re-encoded without metadata, and its content type."""
    try:
        with Image.open(io.BytesIO(data)) as opened:
            image = ImageOps.exif_transpose(opened)
            image.load()
            if "transparency" in image.info:
                image = image.convert("RGBA")
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise RejectionError(
            "unreadable_image", "This image could not be read.", status_code=415
        ) from None
    # Nothing from the original's info (EXIF, XMP, ICC, comments) is written.
    image.info = {}
    out = io.BytesIO()
    if content_type == "image/png":
        image.save(out, format="PNG")
        return out.getvalue(), "image/png"
    if image.mode in ("RGBA", "LA", "PA"):
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    elif image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    image.save(out, format="JPEG", quality=JPEG_QUALITY)
    return out.getvalue(), "image/jpeg"


def page_count(data: bytes, content_type: str) -> int:
    if content_type != "application/pdf":
        return 1
    return max(1, len(re.findall(rb"/Type\s*/Page(?![a-z])", data)))


def save(session: AsyncSession, document_id: uuid.UUID, data: bytes) -> Stored:
    """Checks the file and adds it, sealed, for the document with this ID.

    The size limit applies to the upload as sent. Images are stored re-encoded
    (see the module docstring); `Stored` reports what was stored.
    """
    if not data:
        raise RejectionError("empty_file", "The file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise RejectionError(
            "file_too_large",
            f"Files can be up to {settings.max_upload_bytes // (1024 * 1024)} MB.",
            status_code=413,
        )
    content_type = content_type_of(data)
    if content_type != "application/pdf":
        data, content_type = clean_image(data, content_type)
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
        data=data,
    )


async def read(session: AsyncSession, document_id: uuid.UUID) -> bytes:
    """The document's file. Check the caller may reach the document first."""
    stored = await session.get(DocumentFile, document_id)
    if stored is None:
        raise NotFoundError()
    return crypto.open_file(
        stored.key_version, stored.wrapped_key, stored.ciphertext, document_id.bytes
    )
