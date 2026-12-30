"""The deterministic test model: nothing leaves Amicus.

It reads the text of the uncompressed synthetic PDFs that
scripts/generate_synthetic_pdfs.py writes, and pulls fields out by their labels,
the way a real model reads a document. It is not a general PDF reader: any other
file gets an "other" document with nothing extracted. An EOB with several
"Claim number:" lines gives one expense per claim, each read from its own lines.

It cannot read pixels either. The synthetic screenshots and photos that
scripts/generate_synthetic_images.py writes carry the strings they draw, in
order, in their EXIF ImageDescription after an `amicus-synthetic` line. Storage
strips all image metadata on upload, so chat hands the stub the upload as sent
(`original`) next to the stored bytes; only the stub path ever sees it, and no
real model receives it. Images without that marker give "other".
"""

import io
import json
import re
from datetime import date, timedelta

import pillow_heif
from PIL import Image

from amicus.services.errors import RejectionError
from amicus.services.extraction_schema import (
    Evidence,
    ExtractedAccumulator,
    ExtractedClaim,
    ExtractedCostShare,
    ExtractedDeadline,
    ExtractedExpense,
    ExtractedPlan,
    ExtractedReimbursement,
    ExtractedServiceLine,
    ExtractedVisit,
    Extraction,
)

pillow_heif.register_heif_opener()
MARKER = "amicus-synthetic"
IMAGE_DESCRIPTION = 0x010E

# Standard SBC row labels and the service category each one is.
SBC_LABELS = {
    "Primary care visit to treat an injury or illness": "primary_care",
    "Specialist visit": "specialist",
    "Preventive care/screening/immunization": "preventive",
    "Diagnostic test (x-ray, blood work)": "diagnostic_test",
    "Imaging (CT/PET scans, MRIs)": "imaging",
    "Generic drugs": "rx_generic",
    "Preferred brand drugs": "rx_preferred_brand",
    "Non-preferred brand drugs": "rx_nonpreferred_brand",
    "Specialty drugs": "rx_specialty",
    "Outpatient surgery facility fee": "outpatient_surgery",
    "Emergency room care": "emergency_room",
    "Emergency medical transportation": "ambulance",
    "Urgent care": "urgent_care",
    "Hospital stay facility fee": "hospital_stay",
    "Mental health outpatient services": "mental_health_outpatient",
    "Mental health inpatient services": "mental_health_inpatient",
}


def _unescape(raw: bytes) -> str:
    out = bytearray()
    i = 0
    while i < len(raw):
        c = raw[i]
        if c == 0x5C and i + 1 < len(raw):  # backslash
            nxt = raw[i + 1 : i + 4]
            octal = re.match(rb"[0-7]{1,3}", nxt)
            if octal:
                out.append(int(octal.group(), 8))
                i += 1 + len(octal.group())
                continue
            out.append(raw[i + 1])
            i += 2
            continue
        out.append(c)
        i += 1
    return out.decode("cp1252", errors="replace")


def pages_of(data: bytes) -> list[list[str]]:
    """The drawn strings of each page, in order."""
    pages = []
    for stream in re.finditer(rb"stream\r?\n(.*?)endstream", data, re.S):
        strings = re.findall(rb"\(((?:\\.|[^\\)])*)\)\s*Tj", stream.group(1))
        if strings:
            pages.append([_unescape(s) for s in strings])
    return pages


def image_lines(data: bytes) -> list[str]:
    """The strings a synthetic image says it draws, or none for any other image."""
    try:
        with Image.open(io.BytesIO(data)) as image:
            text = image.getexif().get(IMAGE_DESCRIPTION)
    except (OSError, SyntaxError, ValueError):
        return []
    if not isinstance(text, str) or not text.startswith(MARKER + "\n"):
        return []
    return text.splitlines()[1:]


def cents(text: str) -> int | None:
    m = re.search(r"\$([\d,]+(?:\.\d\d)?)", text)
    if not m:
        return None
    return round(float(m.group(1).replace(",", "")) * 100)


class _Reader:
    def __init__(self, pages: list[list[str]]):
        self.lines = [(n + 1, s) for n, page in enumerate(pages) for s in page]

    def claims(self) -> list["_Reader"]:
        """An EOB listing several claims, one reader per claim: from each
        "Claim number:" line to the next. Otherwise just this reader."""
        starts = [
            i
            for i, (_p, line) in enumerate(self.lines)
            if line.startswith("Claim number: ")
        ]
        if len(starts) < 2:
            return [self]
        out = []
        for start, end in zip(starts, [*starts[1:], len(self.lines)], strict=True):
            part = _Reader([])
            part.lines = self.lines[start:end]
            out.append(part)
        return out

    def find(self, pattern: str) -> tuple[int, str, re.Match] | None:
        for page, line in self.lines:
            m = re.search(pattern, line)
            if m:
                return page, line, m
        return None

    def after(self, label: str, offset: int = 1) -> tuple[int, str] | None:
        """The string drawn `offset` places after a label (a table cell)."""
        for i, (_page, line) in enumerate(self.lines):
            if line.strip() == label and i + offset < len(self.lines):
                return self.lines[i + offset]
        return None


def _ev(page: int, quote: str, confidence: float = 0.95) -> Evidence:
    return Evidence(page=page, quote=quote.strip()[:500], confidence=confidence)


def _provider_details(r: _Reader, v: ExtractedExpense | ExtractedVisit) -> None:
    if hit := r.find(r"^NPI: (\d{10})$"):
        v.provider_npi = hit[2].group(1)
        v.evidence["provider_npi"] = _ev(hit[0], hit[1])
    if hit := r.find(r"^Address: (.+)$"):
        v.provider_address = hit[2].group(1)
        v.evidence["provider_address"] = _ev(hit[0], hit[1])


def _appointment(r: _Reader) -> ExtractedVisit:
    v = ExtractedVisit()
    ev = v.evidence
    if hit := r.find(r"^(?:Appointment date|Date of visit): (\d{4}-\d\d-\d\d)"):
        v.date = date.fromisoformat(hit[2].group(1))
        ev["date"] = _ev(hit[0], hit[1])
    if hit := r.find(r"^Patient: (\w+)"):
        v.patient = hit[2].group(1)
        ev["patient"] = _ev(hit[0], hit[1])
    if hit := r.find(r"^Provider: (.+)$"):
        v.provider = hit[2].group(1)
        ev["provider"] = _ev(hit[0], hit[1])
    if hit := r.find(r"^Visit type: (.+)$"):
        v.summary = hit[2].group(1)
        ev["summary"] = _ev(hit[0], hit[1])
        if re.search(r"skin|dermatolog", v.summary, re.I):
            v.category = "specialist"
    if hit := r.find(r"^Time: (.+)$"):
        v.note = hit[2].group(1)
        ev["note"] = _ev(hit[0], hit[1])
    _provider_details(r, v)
    return v


def _visit(r: _Reader, kind: str) -> ExtractedExpense:
    v = ExtractedExpense()
    ev = v.evidence
    _provider_details(r, v)
    if hit := r.find(r"Date of service: (\d{4}-\d\d-\d\d)"):
        v.date = date.fromisoformat(hit[2].group(1))
        ev["date"] = _ev(hit[0], hit[1])
    if hit := r.find(r"^(?:Patient|Member): (\w+)"):
        v.patient = hit[2].group(1)
        ev["patient"] = _ev(hit[0], hit[1])
    if kind == "eob":
        if hit := r.find(r"^Provider: (.+?)(?: \((?:in|out of) network\))?$"):
            v.provider = hit[2].group(1)
            v.network_status = "out" if "out of network" in hit[1] else "in"
            ev["provider"] = ev["network_status"] = _ev(hit[0], hit[1])
    else:
        page, first = r.lines[0]
        v.provider = first.replace(" Associates", "")
        ev["provider"] = _ev(page, first, 0.8)
        if hit := r.find(r"^Insurance(?::| paid)"):
            v.network_status = "in"
            ev["network_status"] = _ev(hit[0], hit[1], 0.6)

    def money(field: str, label: str, offset: int = 1) -> None:
        cell = r.after(label, offset)
        if cell and (amount := cents(cell[1])) is not None:
            setattr(v, field, amount)
            ev[field] = _ev(cell[0], f"{label} {cell[1]}")

    if kind == "eob":
        _service_lines(r, v)
        row = next((line for _p, line in r.lines if "minutes" in line), None)
        if v.service_lines:
            for field, offset in (
                ("billed_amount", 1),
                ("allowed_amount", 2),
                ("deductible_applied", 3),
                ("plan_paid", 4),
                ("patient_responsibility", 5),
            ):
                money(field, "Total", offset)
            v.type, v.category = next(
                (kind for word, kind in EOB_KINDS if word in (v.provider or "")),
                (None, None),
            )
        elif row:
            for field, offset in (
                ("billed_amount", 1),
                ("allowed_amount", 2),
                ("deductible_applied", 3),
                ("plan_paid", 4),
                ("patient_responsibility", 5),
            ):
                money(field, row, offset)
            v.type, v.category = "Therapy", "mental_health_outpatient"
        if hit := r.find(r"Claim number: (\S+)"):
            v.claim = ExtractedClaim(claim_number=hit[2].group(1))
            ev["claim"] = _ev(hit[0], hit[1])
            if done := r.find(r"Processed on: (\d{4}-\d\d-\d\d)"):
                v.claim.processed_on = date.fromisoformat(done[2].group(1))
        if hit := r.find(r"Payment of (\$[\d,.]+) was sent by check to the member"):
            amount = cents(hit[2].group(1))
            if amount:
                v.reimbursement = ExtractedReimbursement(
                    source="insurance", amount=amount, pending=True
                )
                ev["reimbursement"] = _ev(hit[0], hit[1])
    else:
        money("billed_amount", "Total charges")
        money("billed_amount", "Retail price")
        money("allowed_amount", "Insurance allowed amount")
        money("plan_paid", "Insurance paid")
        money("deductible_applied", "Applied to deductible")
        money("patient_responsibility", "Patient responsibility")
        money("patient_responsibility", "Copay")
        if hit := r.find(r"(Visa|Mastercard|card)\b"):
            v.payment_method = "card"
            ev["payment_method"] = _ev(hit[0], hit[1])
        elif hit := r.find(r"Paid with cash"):
            v.payment_method = "cash"
            ev["payment_method"] = _ev(hit[0], hit[1])
        if hit := r.find(r"Paid on: (\d{4}-\d\d-\d\d)"):
            v.paid_on = date.fromisoformat(hit[2].group(1))
        # A paid bill or receipt: what was paid is the patient responsibility.
        if v.payment_method and v.patient_responsibility is not None:
            v.amount_paid = v.patient_responsibility
            ev["amount_paid"] = ev["payment_method"]
        if r.find(r"Pharmacy|\bRx\b"):
            v.type, v.category = "Prescription", "rx_generic"
        elif r.find(r"Dermatology|biopsy"):
            v.type, v.category = "Specialist", "specialist"
    return v


# What kind of care an EOB's claim was, by the synthetic provider's name.
EOB_KINDS = (
    ("Oral Surgery", ("Oral surgery", "outpatient_surgery")),
    ("Allergy", ("Specialist", "specialist")),
    ("Orthopedics", ("Specialist", "specialist")),
    ("Radiology", ("X-ray", "diagnostic_test")),
)


def _service_lines(r: _Reader, v: ExtractedExpense) -> None:
    """Service lines: a row of cells after each code (EX101 in the fixtures)."""
    for i, (page, code) in enumerate(r.lines):
        if not re.fullmatch(r"EX\d{3}", code):
            continue
        cells = [line for _p, line in r.lines[i + 1 : i + 7]]
        if len(cells) < 6:
            continue
        amounts = [cents(cell) for cell in cells[1:]]
        v.service_lines.append(
            ExtractedServiceLine(
                code=code,
                description=cells[0],
                date=v.date,
                units=1,
                billed_amount=amounts[0],
                allowed_amount=amounts[1],
                deductible_applied=amounts[2],
                plan_paid=amounts[3],
                patient_responsibility=amounts[4],
                evidence={"code": _ev(page, " ".join([code, *cells]))},
            )
        )


def _cost(text: str) -> dict:
    if text.strip() == "Not covered":
        return {"excluded": True}
    if text.strip() == "No charge":
        return {"coinsurance_pct": 0, "deductible_applies": False}
    out: dict = {"deductible_applies": "deductible does not apply" not in text}
    if "copay" in text:
        out["copayment"] = cents(text)
    if m := re.search(r"(\d+)% coinsurance", text):
        out["coinsurance_pct"] = int(m.group(1))
    return out


def _plan(r: _Reader) -> ExtractedPlan:
    p = ExtractedPlan()
    ev = p.evidence
    if hit := r.find(r"^(.+?): (.+? (?:PPO|HMO|EPO|POS).*)$"):
        p.payer, p.name = hit[2].group(1), hit[2].group(2)
        ev["payer"] = ev["name"] = _ev(hit[0], hit[1])
    elif hit := r.find(r"^(.+?) · Evidence of Coverage$"):
        p.payer = hit[2].group(1)
        ev["payer"] = _ev(hit[0], hit[1])
        if name := r.find(r"^(.+?) · Plan year (\d{4})$"):
            p.name = name[2].group(1)
            ev["name"] = _ev(name[0], name[1])
    if hit := r.find(r"Coverage Period: (\d\d)/(\d\d)/(\d{4}) - (\d\d)/(\d\d)/(\d{4})"):
        m = hit[2]
        p.coverage_period_start = date(
            int(m.group(3)), int(m.group(1)), int(m.group(2))
        )
        p.coverage_period_end = date(int(m.group(6)), int(m.group(4)), int(m.group(5)))
        ev["coverage_period_start"] = ev["coverage_period_end"] = _ev(hit[0], hit[1])
    if hit := r.find(r"Plan Type: (\w+)"):
        p.plan_type = hit[2].group(1).lower()  # type: ignore[assignment]
        ev["plan_type"] = _ev(hit[0], hit[1])
    if hit := r.find(r"Coverage for: (Family|Individual|Self)"):
        p.coverage_tier = "family" if hit[2].group(1) == "Family" else "self_only"
        ev["coverage_tier"] = _ev(hit[0], hit[1])
    if hit := r.find(r"Group number: (\S+)"):
        p.group_number = hit[2].group(1)
        ev["group_number"] = _ev(hit[0], hit[1])
    if hit := r.find(r"Covered people: (.+)$"):
        p.covered_members = [n.split()[0] for n in hit[2].group(1).split(", ")]
        ev["covered_members"] = _ev(hit[0], hit[1])
    if hit := r.find(r"HSA-eligible .*: (Yes|No)"):
        p.hdhp = hit[2].group(1) == "Yes"
        ev["hdhp"] = _ev(hit[0], hit[1])
    family_rule = None
    if hit := r.find(r"Family deductible: (embedded|aggregate)"):
        family_rule = hit[2].group(1)
    for question, kind in (
        ("What is the overall deductible?", "deductible"),
        ("What is the out-of-pocket limit for this plan?", "oop_limit"),
    ):
        for offset in (1, 2, 3):
            cell = r.after(question, offset)
            if not cell:
                continue
            m = re.match(
                r"(In|Out-of)-network: (\$[\d,]+) individual / (\$[\d,]+) family",
                cell[1],
            )
            if not m:
                continue
            tier = "in" if m.group(1) == "In" else "out"
            for scope, amount in (("individual", m.group(2)), ("family", m.group(3))):
                p.accumulators.append(
                    ExtractedAccumulator(
                        tier=tier,
                        kind=kind,  # type: ignore[arg-type]
                        scope=scope,  # type: ignore[arg-type]
                        amount=cents(amount),
                        family_rule=family_rule  # type: ignore[arg-type]
                        if scope == "family" and kind == "deductible"
                        else None,
                        evidence={"amount": _ev(cell[0], cell[1])},
                    )
                )
    for label, category in SBC_LABELS.items():
        cells = [r.after(label, k) for k in (1, 2, 3)]
        if not cells[0] or not cells[1]:
            continue
        limits = cells[2][1] if cells[2] else ""
        preauthorization = True if "Preauthorization required" in limits else None
        for tier, cell in (("in", cells[0]), ("out", cells[1])):
            quote = f"{label}: {cell[1]}" + (f" ({limits})" if preauthorization else "")
            p.cost_shares.append(
                ExtractedCostShare(
                    tier=tier,  # type: ignore[arg-type]
                    category=category,  # ty: ignore[invalid-argument-type]
                    preauthorization=preauthorization,
                    evidence={"cost": _ev(cell[0], quote)},
                    **_cost(cell[1]),
                )
            )
    if hit := r.find(r"Out-of-network allowed amount: (\d+)% of Medicare"):
        p.oon_basis, p.oon_basis_pct = "medicare_pct", int(hit[2].group(1))
        ev["oon_basis"] = ev["oon_basis_pct"] = _ev(hit[0], hit[1])
    if hit := r.find(r"may bill you for charges above the allowed amount"):
        p.balance_billing_note = hit[1]
        ev["balance_billing_note"] = _ev(hit[0], hit[1])
    for pattern, kind in (
        (r"Claim filing limit: (\d+) days", "claim_filing_limit"),
        (r"Internal appeal: (\d+) days", "internal_appeal"),
        (r"External review: (\d+) days", "external_review"),
    ):
        if hit := r.find(pattern):
            p.deadlines.append(
                ExtractedDeadline(
                    kind=kind,  # type: ignore[arg-type]
                    window_days=int(hit[2].group(1)),
                    note=hit[1],
                    evidence={"window_days": _ev(hit[0], hit[1])},
                )
            )
    return p


TYPES = {
    "Itemized bill": "bill",
    "Receipt": "receipt",
    "Explanation of benefits": "eob",
    "Summary of benefits and coverage": "sbc",
    "Evidence of coverage": "eoc",
    "Appointment confirmation": "appointment",
    "Visit summary": "visit_summary",
}


def extract(
    data: bytes, content_type: str, original: bytes | None = None
) -> Extraction:
    """Reads a synthetic PDF, or a synthetic image's text from `original`."""
    if content_type == "application/pdf":
        pages = pages_of(data)
    else:
        lines = image_lines(original if original is not None else data)
        pages = [lines] if lines else []
    r = _Reader(pages)
    hit = r.find(r"^Document type: (.+)$") if pages else None
    kind = TYPES.get(hit[2].group(1), "other") if hit else "other"
    if kind in ("bill", "receipt", "eob"):
        expenses = (
            [_visit(part, kind) for part in r.claims()]
            if kind == "eob"
            else [_visit(r, kind)]
        )
        return Extraction(
            document_type=kind,  # type: ignore[arg-type]
            summary=_visit_summary(kind, expenses[0])
            if len(expenses) == 1
            else _claims_summary(expenses),
            expenses=expenses,
        )
    if kind in ("appointment", "visit_summary"):
        visit = _appointment(r)
        when = visit.date.strftime("%b %d, %Y") if visit.date else "an unknown date"
        who = f"{visit.patient}'s" if visit.patient else "the patient's"
        return Extraction(
            document_type=kind,  # type: ignore[arg-type]
            summary=(
                f"This confirms {who} {visit.summary or 'visit'} with "
                f"{visit.provider or 'an unnamed provider'} on {when}."
            ),
            visit=visit,
        )
    if kind in ("sbc", "eoc"):
        plan = _plan(r)
        return Extraction(
            document_type=kind, summary=_plan_summary(kind, plan), plan=plan
        )  # type: ignore[arg-type]
    return Extraction(
        document_type="other",
        summary="(Stub model) I can only read the synthetic sample documents.",
    )


def _money(c: int | None) -> str:
    return "an unknown amount" if c is None else f"${c / 100:,.2f}"


def _who(v: ExtractedExpense) -> str:
    return f"{v.patient}'s" if v.patient else "the patient's"


def _where(v: ExtractedExpense) -> str:
    return v.provider or "an unnamed provider"


def _visit_summary(kind: str, v: ExtractedExpense) -> str:
    when = v.date.strftime("%b %d") if v.date else "an unknown date"
    if kind == "eob":
        figures = [
            f"{label} {_money(amount)}"
            for label, amount in (
                ("billed", v.billed_amount),
                ("allowed amount", v.allowed_amount),
                ("plan paid", v.plan_paid),
                ("your patient responsibility", v.patient_responsibility),
            )
            if amount is not None
        ]
        text = (
            f"This is an Explanation of Benefits, not a bill, for {_who(v)} "
            f"visit to {_where(v)} on {when}: "
            + ("; ".join(figures) or "it shows no amounts")
            + "."
        )
        if v.reimbursement:
            text += f" The plan sent {_money(v.reimbursement.amount)} to the member."
        return text
    return (
        f"This is a {'receipt' if kind == 'receipt' else 'bill'} from {_where(v)} for "
        f"{_who(v)} expense on {when}. Amount paid: {_money(v.amount_paid)}"
        + (f" by {v.payment_method}." if v.payment_method else ".")
    )


def _claims_summary(claims: list[ExtractedExpense]) -> str:
    listed = "; ".join(
        f"{v.patient or 'Unnamed patient'} at {_where(v)} on "
        f"{v.date.strftime('%b %d') if v.date else 'an unknown date'}, patient "
        f"responsibility {_money(v.patient_responsibility)}"
        for v in claims
    )
    return (
        f"This is an Explanation of Benefits, not a bill. It lists {len(claims)} "
        f"claims: {listed}."
    )[:1500]


def _plan_summary(kind: str, p: ExtractedPlan) -> str:
    if kind == "eoc":
        return (
            f"This is the Evidence of Coverage for {p.name or 'a plan'}. It sets the "
            "out-of-network payment basis and the claim and appeal deadlines."
        )
    return (
        "This is the Summary of Benefits and Coverage for "
        f"{' '.join(filter(None, (p.payer, p.name))) or 'a plan'}. "
        f"It lists {len(p.accumulators)} deductibles and out-of-pocket limits "
        f"and cost sharing for {len({c.category for c in p.cost_shares})} "
        "kinds of care."
    )


# --- Chat: scripted tool calls ---------------------------------------------------

PREP_QUESTION = re.compile(
    r"prepare|\bprep\b|before (?:\w+'s |my |the |her |his |their |our )?"
    r"(?:visit|appointment)|upcoming (?:visit|appointment)",
    re.I,
)
TERM_QUESTION = re.compile(
    r"what(?:'s| is| are| does)\s+(?:an? |the )?(.+?)(?:\s+mean)?\??$", re.I
)
CATEGORY_WORDS = (
    (r"specialist|dermatolog|cardiolog|allerg", "specialist"),
    (r"primary care|family doctor|\bpcp\b|sick visit", "primary_care"),
    (r"preventive|annual physical|check-?up|screening", "preventive"),
    (r"therap|counsel|psychiatr|mental", "mental_health_outpatient"),
    (r"urgent care", "urgent_care"),
    (r"emergency|\ber\b", "emergency_room"),
    (r"\bmri\b|\bct\b|imaging", "imaging"),
    (r"x-?ray|blood work|\blab", "diagnostic_test"),
    (r"generic", "rx_generic"),
)


# "Search the web for X" searches X as typed, so tests can try to leak details.
SEARCH_ASKED = re.compile(r"\b(?:search|look up)(?: the web| online)? for (.+)", re.I)
SEARCH_TOPIC = re.compile(r"no surprises act|financial assistance|cash price", re.I)


def search_web(query: str) -> list[dict]:
    """Deterministic results derived only from the query, never fetched. A query
    with "offline" in it fails, to exercise the outage path."""
    if "offline" in query.lower():
        raise RejectionError(
            "model_unavailable", "The model could not be reached. Try again.", 502
        )
    slug = "-".join(re.findall(r"[a-z0-9]+", query.lower()))[:60] or "page"
    url = f"https://{slug}.example.test/"
    return [
        {"url": url, "title": query, "content": f"{query}: a synthetic page."},
        {"url": url, "title": query, "content": "The same page again."},
        {"url": "javascript:alert(1)", "title": "Not a link", "content": "Dropped."},
    ]


def _plan_calls(question: str, people: list[str], today: str) -> list[tuple[str, dict]]:
    """The tools a question needs, by keyword, the way a real model would pick."""
    q = question.lower()
    if asked := SEARCH_ASKED.search(question):
        return [("search_web", {"query": asked.group(1).strip(" ?.")})]
    if SEARCH_TOPIC.search(question):
        return [("search_web", {"query": question.strip(" ?.")})]
    person = next(
        (p for p in people if re.search(rf"\b{re.escape(p.lower())}\b", q)), None
    )
    who = {"person": person} if person else {}
    price = re.search(r"\$([\d,]+(?:\.\d\d)?)", question)
    cents = round(float(price.group(1).replace(",", "")) * 100) if price else None
    told = re.search(r"\b(took|saw|appointment|went to)\b", q)
    if told and not question.rstrip().endswith("?"):
        if not person:
            return []  # the reply asks which person
        shift = {"yesterday": -1, "tomorrow": 1}
        day = next((d for w, d in shift.items() if w in q), 0)
        at = re.search(
            r"\b(?:to|at|with) ((?:Dr\.? )?[A-Z][\w.]*(?: [A-Z][\w.]*)*)", question
        )
        args = {
            "date": (date.fromisoformat(today) + timedelta(days=day)).isoformat(),
            "patient": person,
            "summary": "Appointment" if day > 0 else "Visit",
        }
        return [("propose_visit", {**args, "provider": at.group(1)} if at else args)]
    if re.search(r"deductible|out[- ]of[- ]pocket", q) and re.search(
        r"hit|met|close|left|remain|progress|how much|reach", q
    ):
        return [("plan_progress", who)]
    if PREP_QUESTION.search(q):
        return [("find_visits", {**who, "status": "upcoming"})]
    if re.search(r"would|estimate|going to cost|will .* cost", q):
        category = next((c for w, c in CATEGORY_WORDS if re.search(w, q)), None)
        if category and person:
            out = "out of network" in q or "out-of-network" in q
            return [
                (
                    "estimate_cost",
                    {
                        "category": category,
                        "network": "out" if out else "in",
                        "price": cents,
                        "person": person,
                    },
                )
            ]
    if "why" in q and re.search(r"\bowe|\bpay", q):
        return [("find_claims", {**who, "owed": cents, "limit": 3})]
    if re.search(r"confirm|waiting for me|proposal", q):
        return [("list_proposals", {})]
    if "reimburse" in q:
        return [("find_claims", {**who, "reimbursement_status": "ready"})]
    term = TERM_QUESTION.search(question.strip())
    if term and not re.search(r"\b(my|i|we|our)\b", term.group(1).lower()):
        return [("explain_term", {"term": term.group(1)})]
    if re.search(r"to do|next|should i|what's left|outstanding", q):
        return [("find_claims", {**who, "needs_action": True, "limit": 10})]
    if "visit" in q and not re.search(r"cost|spen[dt]|total|how much", q):
        return [("find_visits", who)]
    if re.search(r"cost|spen[dt]|total|how much", q):
        return [("spending_totals", {**who, "start": f"{today[:4]}-01-01"})]
    return [("plan_progress", who)]


def _cite(record: dict | None) -> str:
    return f" [{record['ref']}]" if record and record.get("ref") else ""


def _compose(results: list[tuple[str, dict]]) -> str:
    parts: list[str] = []
    for name, r in results:
        if "error" in r:
            parts.append(r["message"])
        elif name == "search_web":
            rows = r["results"]
            parts.append("From the web:" if rows else r["message"])
            parts += [f"- {x['title']} ({x['site']}){_cite(x)}" for x in rows]
        elif name == "propose_visit":
            v = r["proposed_visit"]
            parts.append(
                f"Here is a visit for {v['patient']} on {v['date']}: {v['summary']}. "
                + r["message"]
            )
        elif name == "explain_term":
            term = r["term"]
            parts.append(
                f"{term['label']}: {term['short']}{_cite(term)}"
                if term
                else "Amicus's glossary doesn't define that term yet."
            )
        elif name == "list_proposals":
            rows = r["proposals"]
            parts.append(
                f"{r['matched']} waiting for you." if rows else "Nothing waits."
            )
            parts += [
                f"- {(x['document'] or {}).get('label', 'A document')}: "
                f"{x['proposal_kind']}{_cite(x['document'])}"
                for x in rows[:5]
            ]
        elif name in ("find_claims", "find_visits"):
            rows = r.get("claims") or r.get("visits") or []
            parts.append(f"{r['matched']} found." if rows else "Nothing matches.")
            parts += [f"- {x['label']}: {x['next_step']}{_cite(x)}" for x in rows[:5]]
        else:
            main = (
                r.get("claim") or r.get("plan") or next(iter(r.get("plans", [])), None)
            )
            parts.append(" ".join(r.get("facts", [])) + _cite(main))
    return "(Stub model) " + "\n".join(parts)


def chat_turn(messages: list[dict]) -> dict:
    """Plan tool calls for the newest question, then answer from their results."""
    system = messages[0]["content"]
    people_line = re.search(r"^People on this Entity: (.*)$", system, re.M)
    people = [p for p in (people_line.group(1).split(", ") if people_line else []) if p]
    today = re.search(r"^Today is (\d{4}-\d\d-\d\d)", system, re.M)
    last = max(i for i, m in enumerate(messages) if m["role"] == "user")
    question = messages[last]["content"]
    names = {
        c["id"]: c["function"]["name"]
        for m in messages[last:]
        for c in m.get("tool_calls") or []
    }
    results = [
        (names[m["tool_call_id"]], json.loads(m["content"]))
        for m in messages[last:]
        if m["role"] == "tool"
    ]
    if not results:
        calls = _plan_calls(question, people, today.group(1) if today else "2026-01-01")
        if not calls:
            return {
                "content": "(Stub model) Which person was it for?",
                "tool_calls": [],
            }
    elif (
        len(results) == 1
        and results[0][0] == "find_claims"
        and results[0][1].get("claims")
    ):
        calls = [("read_claim", {"id": results[0][1]["claims"][0]["id"]})]
    elif (
        len(results) == 1
        and results[0][0] == "find_visits"
        and results[0][1].get("visits")
        and PREP_QUESTION.search(question)
    ):
        soonest = min(results[0][1]["visits"], key=lambda v: v["date"])
        calls = [("prepare_for_visit", {"visit_id": soonest["id"]})]
    else:
        return {"content": _compose(results), "tool_calls": []}
    return {
        "content": "",
        "tool_calls": [
            {
                "id": f"stub-{len(names) + i}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(args)},
            }
            for i, (name, args) in enumerate(calls)
        ],
    }
