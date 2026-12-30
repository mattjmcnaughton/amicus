#!/usr/bin/env python3
"""Generate the synthetic sample documents in fixtures/synthetic/.

    uv run python scripts/generate_synthetic_pdfs.py

Every person, provider, insurer, amount and ID is invented. The output is
deterministic (no timestamps, no compression), so a rerun reproduces the
committed files byte for byte and their provenance can be checked. The stub
model reads these uncompressed files; it is not a general PDF reader.
"""

from pathlib import Path

from reportlab.lib.pagesizes import LETTER
from reportlab.pdfgen.canvas import Canvas

OUT = Path(__file__).resolve().parents[1] / "fixtures" / "synthetic"
SAMPLE = "SAMPLE DOCUMENT · synthetic data generated for Amicus tests · not real"
W, H = LETTER


class Doc:
    def __init__(self, name: str, title: str):
        self.path = OUT / name
        self.c = Canvas(str(self.path), pagesize=LETTER, invariant=1, pageCompression=0)
        self.c.setTitle(title)
        self.c.setAuthor("Amicus synthetic fixtures")
        self.y = H - 60

    def text(self, s: str, size=10, bold=False, x=54, gap=None):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        self.c.drawString(x, self.y, s)
        self.y -= gap if gap is not None else size + 5

    def row(self, cells: list[str], xs: list[int], size=9, bold=False):
        self.c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
        for cell, x in zip(cells, xs, strict=True):
            self.c.drawString(x, self.y, cell)
        self.y -= size + 6

    def rule(self):
        self.c.line(54, self.y + 6, W - 54, self.y + 6)
        self.y -= 6

    def page(self):
        self.footer()
        self.c.showPage()
        self.y = H - 60

    def footer(self):
        self.c.setFont("Helvetica-Oblique", 7)
        self.c.drawString(54, 30, SAMPLE)

    def save(self):
        self.footer()
        self.c.save()


def bill():
    d = Doc("bill-willowbrook-dermatology.pdf", "Itemized bill")
    d.text("Willowbrook Dermatology Associates", 15, bold=True)
    d.text("1200 Example Parkway, Suite 4, Springfield, ST 00000 · (555) 555-0142")
    d.y -= 8
    d.text("ITEMIZED STATEMENT", 12, bold=True)
    d.text("Document type: Itemized bill")
    d.text("Patient: Robin Example")
    d.text("Account number: SYN-WD-000-1123")
    d.text("Date of service: 2026-11-24")
    d.text("Insurance: Example Mutual Health · Member ID EX-48213-03")
    d.y -= 6
    d.row(["Description", "Charge"], [54, 460], bold=True)
    d.rule()
    d.row(["Office visit, established patient", "$165.00"], [54, 460])
    d.row(["Skin biopsy, single lesion", "$210.00"], [54, 460])
    d.rule()
    d.row(["Total charges", "$375.00"], [54, 460], bold=True)
    d.row(["Insurance allowed amount", "$227.00"], [54, 460])
    d.row(["Insurance paid", "$122.00"], [54, 460])
    d.row(["Applied to deductible", "$80.00"], [54, 460])
    d.row(["Patient responsibility", "$105.00"], [54, 460], bold=True)
    d.y -= 8
    d.text("Payment received 2026-11-24 · Visa ending 0000 · $105.00", bold=True)
    d.text("Balance due: $0.00")
    d.save()


def eob():
    d = Doc("eob-harborline-counseling.pdf", "Explanation of Benefits")
    d.text("Example Mutual Health", 15, bold=True)
    d.text("PO Box 0000, Springfield, ST 00000 · Member services (555) 555-0199")
    d.y -= 8
    d.text("EXPLANATION OF BENEFITS · THIS IS NOT A BILL", 12, bold=True)
    d.text("Document type: Explanation of benefits")
    d.text("Member: Casey Example · Member ID EX-48213-02")
    d.text("Group number: EX-GRP-0042")
    d.text("Claim number: SYN-CLM-55021")
    d.text("Provider: Harborline Counseling (out of network)")
    d.text("Date of service: 2026-09-03")
    d.y -= 6
    d.row(
        ["Service", "Billed", "Allowed", "Deductible", "Plan paid", "You owe"],
        [54, 250, 310, 375, 445, 510],
        bold=True,
    )
    d.rule()
    d.row(
        [
            "Psychotherapy, 53 minutes",
            "$180.00",
            "$150.00",
            "$0.00",
            "$90.00",
            "$90.00",
        ],
        [54, 250, 310, 375, 445, 510],
    )
    d.y -= 8
    d.text("Payment of $90.00 was sent by check to the member.")
    d.text("Out-of-network services are paid at 60% of the allowed amount after the")
    d.text("out-of-network deductible. The provider may bill you for the difference")
    d.text("between the billed and allowed amounts.")
    d.text("You may appeal this decision within 180 days of the date of this notice.")
    d.save()


EOB_CLAIMS = [
    # claim number, patient, provider (network), date of service, processed on,
    # service lines (code, service, billed, allowed, deductible, plan paid, you
    # owe) and the total row
    ("EX-CLM-70101", "Robin Example", "Sunrise Allergy Clinic (in network)",
     "2026-12-08", "2026-12-18",
     [("EX301", "Allergy follow-up visit",
       "$185.00", "$140.00", "$0.00", "$112.00", "$28.00"),
      ("EX302", "Allergen skin testing",
       "$260.00", "$190.00", "$0.00", "$152.00", "$38.00")],
     ("$445.00", "$330.00", "$0.00", "$264.00", "$66.00")),
    ("EX-CLM-70102", "Casey Example", "Juniper Hill Radiology (in network)",
     "2026-11-22", "2026-12-10",
     [("EX311", "X-ray, wrist, two views",
       "$210.00", "$120.00", "$120.00", "$0.00", "$120.00"),
      ("EX312", "Radiologist reading",
       "$90.00", "$55.00", "$55.00", "$0.00", "$55.00")],
     ("$300.00", "$175.00", "$175.00", "$0.00", "$175.00")),
    ("EX-CLM-70103", "Casey Example", "Brookside Orthopedics (out of network)",
     "2026-12-15", "2026-12-19",
     [("EX321", "Orthopedic consultation",
       "$320.00", "$200.00", "$0.00", "$120.00", "$200.00"),
      ("EX322", "Splint application",
       "$140.00", "$90.00", "$0.00", "$54.00", "$86.00")],
     ("$460.00", "$290.00", "$0.00", "$174.00", "$286.00")),
]  # fmt: skip
CLAIM_XS = [54, 100, 290, 345, 400, 460, 515]


def eob_multi_claim():
    """An EOB statement listing three claims, one per page after a summary."""
    d = Doc("eob-multi-claim-example-mutual.pdf", "Explanation of Benefits")
    d.text("Example Mutual Health", 15, bold=True)
    d.text("PO Box 0000, Springfield, ST 00000 · Member services (555) 555-0199")
    d.y -= 8
    d.text("EXPLANATION OF BENEFITS · THIS IS NOT A BILL", 12, bold=True)
    d.text("Document type: Explanation of benefits")
    d.text("Subscriber: Jordan Example · Member ID EX-48213-01")
    d.text("Group number: EX-GRP-0042")
    d.text("Statement date: 2026-12-20")
    d.text(f"This statement lists {len(EOB_CLAIMS)} claims.")
    d.y -= 6
    d.row(["Claim", "Patient", "Provider", "You owe"], [54, 160, 260, 480], bold=True)
    d.rule()
    for number, patient, provider, *_rest, total in EOB_CLAIMS:
        d.row([number, patient, provider, total[-1]], [54, 160, 260, 480])
    for n, (number, patient, provider, served, processed, lines, total) in enumerate(
        EOB_CLAIMS, 1
    ):
        d.page()
        d.text(f"Claim {n} of {len(EOB_CLAIMS)}", 12, bold=True)
        d.text(f"Claim number: {number}")
        d.text(f"Patient: {patient}")
        d.text(f"Provider: {provider}")
        d.text(f"Date of service: {served}")
        d.text(f"Processed on: {processed}")
        d.y -= 6
        d.row(
            ["Code", "Service", "Billed", "Allowed", "Deductible", "Plan paid",
             "You owe"],
            CLAIM_XS, bold=True,
        )  # fmt: skip
        d.rule()
        for line in lines:
            d.row(list(line), CLAIM_XS)
        d.rule()
        d.row(["Total", *total], [54, *CLAIM_XS[2:]], bold=True)
        d.y -= 8
        d.text("You may appeal this decision within 180 days of the date of this")
        d.text("notice.")
    d.save()


def receipt():
    d = Doc("receipt-cedar-hollow-pharmacy.pdf", "Pharmacy receipt")
    d.text("Cedar Hollow Pharmacy", 15, bold=True)
    d.text("88 Example Parkway, Springfield, ST 00000")
    d.y -= 8
    d.text("Document type: Receipt")
    d.text("Patient: Jordan Example")
    d.text("Date of service: 2026-12-01")
    d.text("Rx SYN-RX-7731 · generic · 30-day supply")
    d.y -= 6
    d.row(["Retail price", "$48.00"], [54, 460])
    d.row(["Insurance paid", "$38.00"], [54, 460])
    d.row(["Copay", "$10.00"], [54, 460], bold=True)
    d.text("Paid with cash · $10.00", bold=True)
    d.save()


SBC_ROWS = [
    # SBC row label, category, in-network, out-of-network, limitations
    ("Primary care visit to treat an injury or illness", "primary_care",
     "$25 copay/visit; deductible does not apply", "40% coinsurance", ""),
    ("Specialist visit", "specialist",
     "$50 copay/visit; deductible does not apply", "40% coinsurance", ""),
    ("Preventive care/screening/immunization", "preventive",
     "No charge", "40% coinsurance", ""),
    ("Diagnostic test (x-ray, blood work)", "diagnostic_test",
     "20% coinsurance", "40% coinsurance", ""),
    ("Imaging (CT/PET scans, MRIs)", "imaging",
     "20% coinsurance", "40% coinsurance", "Preauthorization required"),
    ("Generic drugs", "rx_generic",
     "$10 copay; deductible does not apply", "Not covered", ""),
    ("Preferred brand drugs", "rx_preferred_brand",
     "$40 copay; deductible does not apply", "Not covered", ""),
    ("Non-preferred brand drugs", "rx_nonpreferred_brand",
     "$70 copay; deductible does not apply", "Not covered", ""),
    ("Specialty drugs", "rx_specialty",
     "30% coinsurance", "Not covered", "Preauthorization required"),
    ("Outpatient surgery facility fee", "outpatient_surgery",
     "20% coinsurance", "40% coinsurance", "Preauthorization required"),
    ("Emergency room care", "emergency_room",
     "$250 copay/visit", "$250 copay/visit", ""),
    ("Emergency medical transportation", "ambulance",
     "20% coinsurance", "20% coinsurance", ""),
    ("Urgent care", "urgent_care",
     "$75 copay/visit; deductible does not apply", "40% coinsurance", ""),
    ("Hospital stay facility fee", "hospital_stay",
     "20% coinsurance", "40% coinsurance", "Preauthorization required"),
    ("Mental health outpatient services", "mental_health_outpatient",
     "$25 copay/visit; deductible does not apply", "40% coinsurance", ""),
    ("Mental health inpatient services", "mental_health_inpatient",
     "20% coinsurance", "40% coinsurance", "Preauthorization required"),
]  # fmt: skip


def sbc():
    d = Doc("sbc-example-mutual-ppo.pdf", "Summary of Benefits and Coverage")
    d.text(
        "Summary of Benefits and Coverage: What this Plan Covers & What You Pay",
        11,
        bold=True,
    )
    d.text("Example Mutual Health: Example Choice PPO 2000", 13, bold=True)
    d.text("Coverage Period: 01/01/2026 - 12/31/2026")
    d.text("Coverage for: Family | Plan Type: PPO")
    d.text("Document type: Summary of benefits and coverage")
    d.text("Group number: EX-GRP-0042")
    d.text("Covered people: Jordan Example, Casey Example, Robin Example")
    d.text("HSA-eligible high deductible health plan: Yes")
    d.y -= 8
    d.row(["Important Questions", "Answers"], [54, 300], bold=True)
    d.rule()
    d.row(
        [
            "What is the overall deductible?",
            "In-network: $2,000 individual / $4,000 family",
        ],
        [54, 300],
    )
    d.row(["", "Out-of-network: $4,000 individual / $8,000 family"], [54, 300])
    d.row(["", "Family deductible: embedded"], [54, 300])
    d.row(
        [
            "What is the out-of-pocket limit for this plan?",
            "In-network: $5,000 individual / $10,000 family",
        ],
        [54, 300],
    )
    d.row(["", "Out-of-network: $10,000 individual / $20,000 family"], [54, 300])
    d.row(
        [
            "Will you pay less if you use a network provider?",
            "Yes. See www.example.test/providers",
        ],
        [54, 300],
    )
    d.page()
    d.text("Common Medical Events", 12, bold=True)
    d.row(
        [
            "Services You May Need",
            "Network Provider",
            "Out-of-Network Provider",
            "Limitations",
        ],
        [54, 250, 400, 500],
        size=8,
        bold=True,
    )
    d.rule()
    for label, _cat, inn, oon, lim in SBC_ROWS:
        d.row([label, inn, oon, lim], [54, 250, 400, 500], size=7)
    d.save()


def eoc():
    d = Doc("eoc-example-mutual-ppo.pdf", "Evidence of Coverage")
    d.text("Example Mutual Health · Evidence of Coverage", 14, bold=True)
    d.text("Example Choice PPO 2000 · Plan year 2026")
    d.text("Document type: Evidence of coverage")
    d.text("Group number: EX-GRP-0042")
    d.y -= 8
    d.text("Section 4. Out-of-network benefits", 11, bold=True)
    d.text("Out-of-network allowed amount: 140% of Medicare")
    d.text(
        "Out-of-network providers may bill you for charges above the allowed amount."
    )
    d.text("These charges do not count toward your out-of-pocket limit.")
    d.y -= 8
    d.text("Section 9. Claims and appeals", 11, bold=True)
    d.text("Claim filing limit: 365 days from the date of service")
    d.text("Internal appeal: 180 days from the date of the denial notice")
    d.text("External review: 120 days from the final internal appeal decision")
    d.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for make in (bill, eob, eob_multi_claim, receipt, sbc, eoc):
        make()
    print(f"wrote synthetic PDFs to {OUT}")


if __name__ == "__main__":
    main()
