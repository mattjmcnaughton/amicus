#!/usr/bin/env python3
"""Generate the synthetic screenshots and phone photos in fixtures/synthetic/.

    uv run python scripts/generate_synthetic_images.py

Every person, provider, insurer, amount and ID is invented. It writes:

- eob-screenshot-example-coast-oral-surgery.png: an insurer member-portal EOB
  screenshot with two service lines;
- portal-claims-list-example-mutual.png: an insurer member-portal list of four
  processed claims for the seeded household, three of them already in the
  seed's Log and one new;
- appointment-willowbrook-dermatology.png: a provider portal's confirmation of
  an upcoming appointment for Robin, printing the provider as its legal name
  (", PC"), an NPI that starts with 0 (no real NPI does) and an Example
  Parkway address;
- receipt-photo-cedar-hollow-pharmacy.jpg: a phone photo of a pharmacy
  receipt, stored sideways with an EXIF orientation, a fake camera and a GPS
  position of 0, 0, like a real phone photo;
- receipt-photo-cedar-hollow-pharmacy.heic: the same photo as an iPhone HEIC.

The stub model cannot read pixels, so each image also carries the strings it
draws, in order, in the EXIF ImageDescription, after an `amicus-synthetic`
line. Storage strips that metadata on upload; the stub reads it from the
upload as sent (services/llm.py `extract`, `original`).

Pillow output is deterministic, but JPEG and HEIC encoders can change between
library versions, so tests/unit/test_synthetic_images.py compares the decoded
pixels and the embedded text rather than the bytes.
"""

import io
from pathlib import Path

import pillow_heif
from PIL import Image, ImageDraw, ImageFont

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"
SAMPLE = "SAMPLE - synthetic data generated for Amicus tests - not real"
MARKER = "amicus-synthetic"
DESCRIPTION, MAKE, MODEL, ORIENTATION, GPS = 0x010E, 0x010F, 0x0110, 0x0112, 0x8825

pillow_heif.register_heif_opener()


class Canvas:
    """Draws strings and records them, in order, for the stub model."""

    def __init__(self, size: tuple[int, int], background: str):
        self.image = Image.new("RGB", size, background)
        self.draw = ImageDraw.Draw(self.image)
        self.strings: list[str] = []

    def text(self, xy, s: str, size=15, fill="#1f2933", bold=False):
        font = ImageFont.load_default(size=size)
        self.draw.text(xy, s, font=font, fill=fill, stroke_width=1 if bold else 0)
        self.strings.append(s)

    def exif(self) -> Image.Exif:
        exif = Image.Exif()
        exif[DESCRIPTION] = "\n".join([MARKER, *self.strings])
        return exif


def eob_screenshot() -> None:
    c = Canvas((900, 560), "#f4f6f8")
    d = c.draw
    d.rectangle((0, 0, 900, 56), fill="#1d3557")
    c.text((24, 16), "Example Mutual Health", 22, fill="white", bold=True)
    c.text((560, 20), "Member portal - Claims - Claim details", 13, fill="#d8e2ee")
    d.rectangle((24, 76, 876, 236), fill="white", outline="#d5dbe1")
    c.text((44, 90), "Document type: Explanation of benefits", 13, fill="#52606d")
    c.text((44, 116), "Member: Casey Example", bold=True)
    c.text((44, 142), "Claim number: EX-CLM-88314")
    c.text((44, 168), "Provider: Example Coast Oral Surgery (in network)")
    c.text((44, 194), "Date of service: 2026-11-18")
    c.text((520, 116), "Status: Processed", fill="#2b8a3e", bold=True)
    c.text((520, 142), "Processed on: 2026-12-02")
    d.rectangle((24, 256, 876, 450), fill="white", outline="#d5dbe1")
    xs = [44, 120, 420, 510, 600, 700, 790]
    header = ["Code", "Service", "Billed", "Allowed", "Deductible", "Plan paid"]
    for x, cell in zip(xs, [*header, "You owe"], strict=True):
        c.text((x, 270), cell, 13, fill="#52606d", bold=True)
    d.line((44, 296, 856, 296), fill="#d5dbe1")
    rows = [
        ["EX101", "Surgical tooth removal (synthetic code)", "$640.00", "$520.00",
         "$0.00", "$416.00", "$104.00"],
        ["EX102", "IV sedation (synthetic code)", "$180.00", "$150.00",
         "$0.00", "$120.00", "$30.00"],
    ]  # fmt: skip
    for n, row in enumerate(rows):
        for x, cell in zip(xs, row, strict=True):
            c.text((x, 310 + n * 36), cell, 14)
    d.line((44, 384, 856, 384), fill="#d5dbe1")
    total = ["Total", "$820.00", "$670.00", "$0.00", "$536.00", "$134.00"]
    for x, cell in zip([120, *xs[2:]], total, strict=True):
        c.text((x, 400), cell, 14, bold=True)
    c.text((24, 470), "This is not a bill. Your provider may bill you for $134.00.")
    c.text((24, 530), SAMPLE, 11, fill="#7b8794")
    c.image.save(
        OUT / "eob-screenshot-example-coast-oral-surgery.png",
        format="PNG",
        exif=c.exif(),
    )


def claims_list_screenshot() -> None:
    c = Canvas((1000, 520), "#f4f6f8")
    d = c.draw
    d.rectangle((0, 0, 1000, 56), fill="#1d3557")
    c.text((24, 16), "Example Mutual Health", 22, fill="white", bold=True)
    c.text((640, 20), "Member portal - Claims - Recent claims", 13, fill="#d8e2ee")
    c.text((24, 76), "Document type: Explanation of benefits", 13, fill="#52606d")
    c.text((24, 100), "Subscriber: Jordan Example - Plan: Example Choice PPO 2000")
    d.rectangle((24, 130, 976, 440), fill="white", outline="#d5dbe1")
    xs = [44, 150, 230, 470, 560, 650, 740, 830]
    header = ["Date", "Patient", "Provider", "Billed", "Allowed", "Plan paid"]
    for x, cell in zip(xs, [*header, "You owe", "Status"], strict=True):
        c.text((x, 144), cell, 13, fill="#52606d", bold=True)
    d.line((44, 170, 956, 170), fill="#d5dbe1")
    rows = [
        ["2026-12-01", "Jordan", "Example Imaging Center", "$900.00", "$600.00",
         "$0.00", "$600.00", "Processed"],
        ["2026-11-24", "Robin", "Willowbrook Dermatology", "$375.00", "$227.00",
         "$122.00", "$105.00", "Processed"],
        ["2026-10-12", "Robin", "Northgate Diagnostic Lab", "$180.00", "$150.00",
         "$120.00", "$30.00", "Processed"],
        ["2026-09-03", "Casey", "Harborline Counseling", "$180.00", "$150.00",
         "$90.00", "$90.00", "Processed"],
    ]  # fmt: skip
    for n, row in enumerate(rows):
        for x, cell in zip(xs, row, strict=True):
            c.text((x, 186 + n * 40), cell, 14)
    c.text((44, 360), "Claim numbers: EX-CLM-90211, EX-CLM-90187, EX-CLM-90102,", 12)
    c.text((44, 380), "EX-CLM-90044 (in the order shown)", 12)
    c.text((24, 460), "These are not bills. Amounts owed go to the provider.")
    c.text((24, 492), SAMPLE, 11, fill="#7b8794")
    c.image.save(
        OUT / "portal-claims-list-example-mutual.png", format="PNG", exif=c.exif()
    )


def appointment_screenshot() -> None:
    c = Canvas((900, 470), "#f7f5f0")
    d = c.draw
    d.rectangle((0, 0, 900, 56), fill="#2f5d50")
    c.text((24, 16), "Willowbrook Patient Portal", 22, fill="white", bold=True)
    c.text((600, 20), "Appointments - Upcoming", 13, fill="#d8e8e2")
    d.rectangle((24, 76, 876, 400), fill="white", outline="#d5dbe1")
    c.text((44, 90), "Document type: Appointment confirmation", 13, fill="#52606d")
    c.text((44, 120), "Your appointment is confirmed", 20, bold=True)
    c.text((44, 160), "Patient: Robin Example")
    c.text((44, 188), "Appointment date: 2027-01-12")
    c.text((44, 216), "Time: 9:40 AM (arrive 15 minutes early)")
    c.text((44, 244), "Visit type: Annual skin check")
    c.text((44, 272), "Provider: WILLOWBROOK DERMATOLOGY, PC")
    c.text((44, 300), "NPI: 0000000042")
    c.text((44, 328), "Address: 48 Example Parkway, Springfield, ST 00000")
    c.text((44, 362), "Bring your insurance card and a list of medicines.", 13)
    c.text((24, 440), SAMPLE, 11, fill="#7b8794")
    c.image.save(
        OUT / "appointment-willowbrook-dermatology.png", format="PNG", exif=c.exif()
    )


def receipt_photo() -> None:
    c = Canvas((480, 720), "#8a8f96")
    c.draw.rectangle((60, 40, 420, 690), fill="#fbfaf6")
    lines = [
        ("Cedar Hollow Pharmacy", 20, True),
        ("88 Example Parkway, Springfield, ST 00000", 11, False),
        ("Document type: Receipt", 13, False),
        ("Patient: Robin Example", 14, False),
        ("Date of service: 2026-12-10", 14, False),
        ("Rx SYN-RX-8840 - generic - 30-day supply", 12, False),
    ]
    y = 64
    for s, size, bold in lines:
        c.text((80, y), s, size, bold=bold)
        y += size + 18
    y += 10
    for label, amount, bold in (
        ("Retail price", "$36.00", False),
        ("Insurance paid", "$24.00", False),
        ("Copay", "$12.00", True),
    ):
        c.text((80, y), label, 14, bold=bold)
        c.text((330, y), amount, 14, bold=bold)
        y += 34
    c.text((80, y + 16), "Visa ending 0000 - $12.00", 14, bold=True)
    head, tail = SAMPLE.split(" for ")
    c.text((80, 650), head, 10, fill="#7b8794")
    c.text((80, 664), "for " + tail, 10, fill="#7b8794")
    # A phone stores the pixels sideways and says how to turn them upright.
    sideways = c.image.transpose(Image.Transpose.ROTATE_90)
    exif = c.exif()
    exif[ORIENTATION] = 6
    exif[MAKE] = "Amicus Synthetic Camera"
    exif[MODEL] = "SYN-PHONE-1"
    exif.get_ifd(GPS).update({1: "N", 2: (0.0, 0.0, 0.0), 3: "E", 4: (0.0, 0.0, 0.0)})
    sideways.save(
        OUT / "receipt-photo-cedar-hollow-pharmacy.jpg",
        format="JPEG",
        quality=80,
        exif=exif,
    )
    heic = io.BytesIO()
    sideways.save(heic, format="HEIF", quality=50, exif=exif.tobytes())
    (OUT / "receipt-photo-cedar-hollow-pharmacy.heic").write_bytes(heic.getvalue())


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    eob_screenshot()
    claims_list_screenshot()
    appointment_screenshot()
    receipt_photo()


if __name__ == "__main__":
    main()
