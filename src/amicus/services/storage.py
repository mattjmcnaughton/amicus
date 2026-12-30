"""Uploaded files, sealed in Postgres (services/crypto.py), never on disk.

The browser's file name and type are ignored: content type comes from the
first bytes, and each file is bound to its document's ID.

Every image is decoded and re-encoded before it is stored, so EXIF and other
metadata (GPS location, camera, device, comments) never reach storage or a
model. The EXIF orientation is applied first, so phone photos stay upright.
PNG screenshots stay PNG; JPEG, HEIC/HEIF (iPhone photos) and WebP become JPEG.
Stored images are capped at STORED_MAX_SIDE on their longest side, so a 48 MP
phone photo does not become a huge file; that is still far sharper than any
model needs. A model gets a smaller copy (`for_model`), never the stored file.

A PDF's text layer is read here too (services/pdf_pages.py), which also refuses
PDFs longer than pdf_pages.MAX_PAGES.
"""

import hashlib
import io
import uuid
from dataclasses import dataclass

import pillow_heif
from PIL import Image, ImageOps
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import settings
from amicus.models import DocumentFile
from amicus.services import crypto, pdf_pages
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
STORED_MAX_SIDE = 4000
# What a model sees of an image: about 2000 px on the longest side keeps the
# small print of a portal screenshot or a phone photo of an EOB legible (vision
# models downsample larger images to about this size anyway) while a big photo
# costs a fraction of the tokens and upload. JPEG at 85 keeps text edges clean.
MODEL_MAX_SIDE = 2000
MODEL_JPEG_QUALITY = 85


@dataclass(frozen=True)
class Stored:
    content_type: str
    size_bytes: int
    pages: int
    sha256: str
    # The bytes stored: re-encoded without metadata for images, else as sent.
    data: bytes
    # A PDF's text layer, one entry per page ("" for none); empty for images.
    page_texts: tuple[str, ...] = ()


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


def _open(data: bytes, max_side: int) -> Image.Image:
    """The image upright, at most `max_side` px on its longest side."""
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
    if max(image.size) > max_side:
        image.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
    return image


def _jpeg(image: Image.Image, quality: int) -> bytes:
    if image.mode in ("RGBA", "LA", "PA"):
        rgba = image.convert("RGBA")
        image = Image.new("RGB", rgba.size, "white")
        image.paste(rgba, mask=rgba.getchannel("A"))
    elif image.mode not in ("RGB", "L"):
        image = image.convert("RGB")
    out = io.BytesIO()
    image.save(out, format="JPEG", quality=quality)
    return out.getvalue()


def clean_image(data: bytes, content_type: str) -> tuple[bytes, str]:
    """The image upright, capped in size and re-encoded without metadata, and
    its content type."""
    image = _open(data, STORED_MAX_SIDE)
    # Nothing from the original's info (EXIF, XMP, ICC, comments) is written.
    image.info = {}
    if content_type == "image/png":
        out = io.BytesIO()
        image.save(out, format="PNG")
        return out.getvalue(), "image/png"
    return _jpeg(image, JPEG_QUALITY), "image/jpeg"


def for_model(data: bytes) -> bytes:
    """A stored image as a model reads it: a JPEG at most MODEL_MAX_SIDE px."""
    image = _open(data, MODEL_MAX_SIDE)
    image.info = {}
    return _jpeg(image, MODEL_JPEG_QUALITY)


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
    texts: list[str] = []
    if content_type == "application/pdf":
        texts = pdf_pages.page_texts(data)
    else:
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
        pages=max(1, len(texts)),
        sha256=hashlib.sha256(data).hexdigest(),
        data=data,
        page_texts=tuple(texts),
    )


async def copy(
    session: AsyncSession, source_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """Adds the source document's file, as stored, sealed for another document."""
    data = await read(session, source_id)
    version, wrapped, ciphertext = crypto.seal_file(data, document_id.bytes)
    session.add(
        DocumentFile(
            document_id=document_id,
            key_version=version,
            wrapped_key=wrapped,
            ciphertext=ciphertext,
        )
    )


async def read(session: AsyncSession, document_id: uuid.UUID) -> bytes:
    """The document's file. Check the caller may reach the document first."""
    stored = await session.get(DocumentFile, document_id)
    if stored is None:
        raise NotFoundError()
    return crypto.open_file(
        stored.key_version, stored.wrapped_key, stored.ciphertext, document_id.bytes
    )
