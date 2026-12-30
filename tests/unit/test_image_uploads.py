"""Phone photos and screenshots are recognised, turned upright and stripped."""

import io
from pathlib import Path

import pytest
from PIL import Image

from amicus.services import storage, stub_model
from amicus.services.errors import RejectionError

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "synthetic"
PHOTO = FIXTURES / "receipt-photo-cedar-hollow-pharmacy"
SCREENSHOT = FIXTURES / "eob-screenshot-example-coast-oral-surgery.png"


def _open(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _webp() -> bytes:
    exif = Image.Exif()
    exif[0x010F] = "Amicus Synthetic Camera"
    out = io.BytesIO()
    Image.new("RGBA", (40, 30), (10, 20, 30, 128)).save(out, "WEBP", exif=exif)
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "content_type"),
    [
        (PHOTO.with_suffix(".heic").read_bytes(), "image/heic"),
        (PHOTO.with_suffix(".jpg").read_bytes(), "image/jpeg"),
        (SCREENSHOT.read_bytes(), "image/png"),
        (_webp(), "image/webp"),
    ],
)
def test_images_are_recognised_by_their_bytes(data, content_type):
    assert storage.content_type_of(data) == content_type


@pytest.mark.parametrize("suffix", [".jpg", ".heic"])
def test_phone_photos_become_upright_jpegs_without_metadata(suffix):
    original = PHOTO.with_suffix(suffix).read_bytes()
    assert _open(original).getexif()  # camera, GPS and orientation

    data, content_type = storage.clean_image(
        original, storage.content_type_of(original)
    )

    image = _open(data)
    assert (content_type, image.format) == ("image/jpeg", "JPEG")
    assert image.size == (480, 720)  # portrait, as the receipt reads
    assert not image.getexif()
    assert not set(image.info) & {"exif", "xmp", "icc_profile", "comment"}


def test_screenshots_stay_png_and_webp_becomes_jpeg():
    png, png_type = storage.clean_image(SCREENSHOT.read_bytes(), "image/png")
    assert png_type == "image/png" and not _open(png).getexif()
    jpeg, jpeg_type = storage.clean_image(_webp(), "image/webp")
    assert jpeg_type == "image/jpeg" and not _open(jpeg).getexif()


def test_a_broken_image_is_refused():
    broken = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic" + b"\x00" * 40
    assert storage.content_type_of(broken) == "image/heic"
    with pytest.raises(RejectionError) as refused:
        storage.clean_image(broken, "image/heic")
    assert refused.value.code == "unreadable_image"


def test_the_stub_reads_a_synthetic_screenshot_only_from_the_original():
    original = SCREENSHOT.read_bytes()
    stored, _ = storage.clean_image(original, "image/png")
    assert stub_model.extract(stored, "image/png").document_type == "other"

    found = stub_model.extract(stored, "image/png", original)
    assert found.document_type == "eob"
    (expense,) = found.expenses
    assert expense.claim is not None
    assert (expense.patient, expense.provider) == (
        "Casey",
        "Example Coast Oral Surgery",
    )
    assert expense.claim.claim_number == "EX-CLM-88314"
    assert (expense.billed_amount, expense.patient_responsibility) == (82000, 13400)
    assert [(s.code, s.billed_amount) for s in expense.service_lines] == [
        ("EX101", 64000),
        ("EX102", 18000),
    ]


def _image(size: tuple[int, int], mode: str = "RGB", fmt: str = "JPEG") -> bytes:
    from PIL import ImageDraw

    image = Image.new(mode, size, "white")
    ImageDraw.Draw(image).text((20, 20), "Synthetic Amicus test image", fill="black")
    out = io.BytesIO()
    image.save(out, fmt)
    return out.getvalue()


def test_stored_images_are_capped_at_their_longest_side():
    photo, _ = storage.clean_image(_image((6000, 4500)), "image/jpeg")
    assert _open(photo).size == (4000, 3000)
    tall, _ = storage.clean_image(_image((1500, 5000), fmt="PNG"), "image/png")
    assert _open(tall).size == (1200, 4000)
    small, _ = storage.clean_image(_image((800, 600)), "image/jpeg")
    assert _open(small).size == (800, 600)


def test_a_model_gets_a_downscaled_jpeg_and_the_stored_file_is_unchanged():
    stored, _ = storage.clean_image(_image((3600, 2400)), "image/jpeg")
    sent = storage.for_model(stored)
    image = _open(sent)
    assert (image.format, image.size) == ("JPEG", (2000, 1333))
    assert not image.getexif()
    assert len(sent) < len(stored)
    assert _open(stored).size == (3600, 2400)
    # A small screenshot keeps its size; transparency goes onto white.
    screenshot = storage.for_model(_image((900, 500), "RGBA", "PNG"))
    assert (_open(screenshot).format, _open(screenshot).size) == ("JPEG", (900, 500))
