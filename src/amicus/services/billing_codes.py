"""Plain-language explanations of the billing codes on bills and EOBs.

What a code says, where the words come from, and what it can mean for the
charge. A service line carries up to five kinds of code:

- procedure: CPT (HCPCS Level I) or HCPCS Level II, what was done;
- modifiers: two characters that change what the procedure code means;
- revenue code: a facility's department or kind of charge (UB-04);
- diagnosis: ICD-10-CM, why it was done;
- place of service: where it was done (CMS).

Sources, and what the law lets Amicus show:

- HCPCS Level II codes and modifiers, ICD-10-CM and place of service are US
  Government works: their official descriptions ship in `hcpcs_2027.json`,
  `icd10cm_2027.tsv.gz` (built by scripts/billing_code_tables.py) and
  `PLACES_OF_SERVICE` below.
- CPT descriptors and numeric CPT modifiers are copyrighted by the AMA, and
  UB-04 revenue code descriptions by the AHA's NUBC. Amicus ships none of their
  text. It explains these codes by the range they fall in, in its own words,
  and shows the description the person's own document printed.
- CDT dental (D) codes are the ADA's; they get the same treatment.

The explanations point out what to ask about a charge. They help a person ask
the provider to check a code for errors; they never suggest choosing a code to
get a claim paid, which can be insurance fraud.
"""

from __future__ import annotations

import gzip
import json
import re
from dataclasses import asdict, dataclass
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, get_args

from amicus import dtos
from amicus.dtos import CodeKind as Kind

if TYPE_CHECKING:
    from collections.abc import Iterable

KINDS: tuple[Kind, ...] = get_args(Kind)

HERE = Path(__file__).parent
HCPCS_SOURCE = "CMS HCPCS Level II, January 2027"
ICD_SOURCE = "CMS and CDC ICD-10-CM, FY2027"
POS_SOURCE = "CMS Place of Service Code Set"
OWN_WORDS = "Amicus's summary by code range"
# CPT descriptors are the AMA's and revenue code descriptions the NUBC's.
CPT_SOURCE = f"{OWN_WORDS}; CPT descriptions are copyrighted by the AMA"
REVENUE_SOURCE = f"{OWN_WORDS}; revenue code descriptions are licensed by the NUBC"

LABELS: dict[Kind, str] = {
    "cpt": "CPT",
    "hcpcs": "HCPCS",
    "dental": "CDT",
    "modifier": "Modifier",
    "revenue": "Revenue code",
    "icd10cm": "ICD-10-CM",
    "pos": "Place of service",
}


@dataclass(frozen=True)
class Explanation:
    """One code, explained. `implication` says what it can mean for the charge
    and what to ask; it is empty when there is nothing to say."""

    code: str
    kind: Kind
    title: str
    detail: str
    implication: str
    source: str

    def record(self) -> dict[str, str]:
        return {**asdict(self), "label": LABELS[self.kind]}


# --- Shapes ------------------------------------------------------------------

PATTERNS: dict[Kind, re.Pattern[str]] = {
    # Category I is five digits; II ends in F, III in T, PLA lab tests in U.
    "cpt": re.compile(r"\d{5}|\d{4}[FTU]"),
    "hcpcs": re.compile(r"[A-CE-VXYZ]\d{4}"),
    "dental": re.compile(r"D\d{4}"),
    "modifier": re.compile(r"[0-9A-Z]{2}"),
    "revenue": re.compile(r"\d{4}"),
    "icd10cm": re.compile(r"[A-Z]\d[0-9A-Z](\.?[0-9A-Z]{1,4})?"),
    "pos": re.compile(r"\d{2}"),
}


def normalize(code: str) -> str:
    """Upper case, without spaces; a three-digit revenue code keeps its form."""
    return re.sub(r"\s+", "", code).upper()


def icd_with_dot(code: str) -> str:
    """ICD-10-CM as printed in the index: a dot after the third character."""
    bare = normalize(code).replace(".", "")
    return f"{bare[:3]}.{bare[3:]}" if len(bare) > 3 else bare


def kinds_of(code: str) -> list[Kind]:
    """Every kind of code this could be, most likely first."""
    c = normalize(code)
    found: list[Kind] = [k for k in KINDS if PATTERNS[k].fullmatch(c)]
    if re.fullmatch(r"\d{3}", c):
        found.append("revenue")
    # A letter and four digits is HCPCS on a procedure line and ICD-10-CM in a
    # diagnosis; a dot means diagnosis.
    if "." in c:
        found = [k for k in found if k == "icd10cm"]
    return found


# --- Lookups -----------------------------------------------------------------


@cache
def _hcpcs() -> dict[str, Any]:
    return json.loads((HERE / "hcpcs_2027.json").read_text())


@cache
def _icd() -> dict[str, str]:
    with gzip.open(HERE / "icd10cm_2027.tsv.gz", "rt") as f:
        return dict(line.rstrip("\n").split("\t", 1) for line in f if "\t" in line)


def _sentence(text: str) -> str:
    text = " ".join(text.split())
    return text[:1].upper() + text[1:]


def _in(code: str, ranges: Iterable[tuple[str, str, str]]) -> str | None:
    for low, high, words in ranges:
        if low <= code <= high:
            return words
    return None


# --- CPT, by range, in Amicus's words ----------------------------------------

# Narrowest ranges first; the first that holds the code names it.
CPT_RANGES: list[tuple[str, str, str]] = [
    ("99202", "99205", "Office or outpatient visit, new patient"),
    ("99211", "99215", "Office or outpatient visit, established patient"),
    ("99221", "99239", "Hospital inpatient or observation care"),
    ("99242", "99255", "Consultation with a specialist"),
    ("99281", "99285", "Emergency department visit"),
    ("99291", "99292", "Critical care"),
    ("99304", "99316", "Nursing facility care"),
    ("99341", "99350", "Home or residence visit"),
    ("99381", "99387", "Preventive visit (annual physical), new patient"),
    ("99391", "99397", "Preventive visit (annual physical), established patient"),
    ("99401", "99412", "Preventive counseling"),
    ("99421", "99423", "Online digital visit through a patient portal"),
    ("99460", "99463", "Newborn care"),
    ("99202", "99499", "Evaluation and management (a visit with a clinician)"),
    ("00100", "01999", "Anesthesia"),
    ("10004", "19499", "Surgery on the skin, nails or breast"),
    ("20100", "29999", "Surgery on bones, joints or muscles, including casts"),
    ("30000", "32999", "Surgery on the nose, sinuses, throat or lungs"),
    ("36400", "36425", "Blood draw or IV started by a clinician"),
    ("36555", "36598", "Central line or port placement or care"),
    ("33016", "37799", "Surgery on the heart or blood vessels"),
    ("38100", "38999", "Surgery on the spleen, bone marrow or lymph nodes"),
    ("40490", "49999", "Surgery on the digestive system"),
    ("50010", "53899", "Surgery on the kidneys or urinary tract"),
    ("54000", "58999", "Surgery on the reproductive organs"),
    ("59000", "59899", "Pregnancy and delivery care"),
    ("60000", "60699", "Surgery on the thyroid or other glands"),
    ("61000", "64999", "Surgery on the brain, spine or nerves"),
    ("65091", "68899", "Surgery on the eye"),
    ("69000", "69979", "Surgery on the ear"),
    ("10004", "69990", "Surgery"),
    ("76506", "76999", "Ultrasound"),
    ("77046", "77067", "Breast imaging (mammography or breast MRI)"),
    ("77261", "77799", "Radiation treatment"),
    ("78012", "79999", "Nuclear medicine imaging or treatment"),
    ("70010", "79999", "Imaging (X-ray, CT, MRI and similar)"),
    ("80047", "80081", "Lab test panel (several tests run together)"),
    ("80143", "80377", "Drug testing"),
    ("81000", "81099", "Urine test"),
    ("81105", "81479", "Genetic test"),
    ("82009", "84999", "Blood or body-fluid chemistry test"),
    ("85002", "85999", "Blood count or clotting test"),
    ("86000", "86849", "Immune system or antibody test"),
    ("87003", "87999", "Test for an infection"),
    ("88104", "88399", "Tissue or cell examination (pathology)"),
    ("80047", "89398", "Lab test or pathology"),
    ("90281", "90399", "Immune globulin"),
    ("90460", "90474", "Giving a vaccine"),
    ("90476", "90759", "Vaccine"),
    ("90785", "90899", "Mental health care"),
    ("90935", "90999", "Dialysis"),
    ("92002", "92499", "Eye exam or eye test"),
    ("92502", "92700", "Ear, nose or throat test or treatment"),
    ("92920", "93799", "Heart test or procedure"),
    ("94002", "94799", "Breathing test or treatment"),
    ("95004", "95199", "Allergy testing or allergy shots"),
    ("95700", "96020", "Nerve, brain or sleep test"),
    ("96360", "96549", "Infusion, injection or chemotherapy given in a clinic"),
    ("97010", "97799", "Physical or occupational therapy"),
    ("97802", "97804", "Nutrition therapy"),
    ("98940", "98942", "Chiropractic adjustment"),
    ("90281", "99199", "Medical service"),
]

# Levels within an E/M range: the last digit, read in our words.
EM_LEVELED = (("99202", "99205"), ("99211", "99215"), ("99281", "99285"))


def _cpt(code: str, printed: str) -> Explanation:
    title = "CPT code"
    detail = ""
    implication = ""
    if code.endswith("F"):
        title = "Performance measure (CPT Category II)"
        detail = "Tracks quality of care, such as a blood pressure being checked."
        implication = "These codes are normally billed at $0. Ask about any charge."
    elif code.endswith("T"):
        title = "Emerging technology (CPT Category III)"
        detail = "A newer service or procedure with a temporary code."
        implication = (
            "Plans often treat these as experimental and may not cover them. "
            "Ask whether the plan approved it before you pay."
        )
    elif code.endswith("U"):
        title = "Proprietary lab test (CPT PLA code)"
        detail = "A specific lab's own test, often genetic or molecular."
        implication = (
            "These tests can be expensive. Ask for the lab's cash price and "
            "whether your plan required approval first."
        )
    elif words := _in(code, CPT_RANGES):
        title = words
    if code[:5].isdigit():
        for low, high in EM_LEVELED:
            if low <= code <= high:
                level = int(code[-1])
                top = int(high[-1])
                detail = (
                    f"Level {level} of {top}. A higher level means the notes "
                    "should show more complex decision making or more time, "
                    "and it costs more."
                )
                if level >= top - 1:
                    implication = (
                        "This is one of the highest levels. If the visit was "
                        "short or simple, ask the billing office which level "
                        "of decision making or how much time the notes "
                        "document. Billing a higher level than the notes "
                        "support is called upcoding."
                    )
        if "99381" <= code <= "99397":
            detail = (
                "A routine checkup with no specific problem. Most plans must "
                "cover it in network with no copay or deductible under the "
                "Affordable Care Act."
            )
            implication = (
                "If you were charged for this line, ask the plan why a "
                "preventive visit had cost sharing."
            )
        elif "90460" <= code <= "90474":
            implication = (
                "Recommended vaccines are covered in network with no cost sharing."
            )
    if printed:
        detail = f"The bill describes it as “{printed}”. {detail}".strip()
    return Explanation(code, "cpt", title, detail, implication, CPT_SOURCE)


# --- HCPCS Level II ----------------------------------------------------------

HCPCS_GROUPS = {
    "A": "Transport, medical supplies or administrative service",
    "B": "Tube feeding supply",
    "C": "Hospital outpatient item or service",
    "E": "Durable medical equipment",
    "G": "Medicare-defined procedure or service",
    "H": "Behavioral health or substance use service",
    "J": "Drug given by a clinician, by dose",
    "K": "Durable medical equipment",
    "L": "Brace or prosthetic",
    "M": "Medical service or quality measure",
    "P": "Lab test",
    "Q": "Temporary code for a drug, supply or service",
    "R": "Portable imaging service",
    "S": "Private insurer code for a service or supply",
    "T": "Medicaid-defined service",
    "U": "Lab test",
    "V": "Vision or hearing service or supply",
}


def _hcpcs_code(code: str, printed: str) -> Explanation:
    official = _hcpcs()["codes"].get(code)
    group = HCPCS_GROUPS.get(code[0], "HCPCS Level II code")
    implication = ""
    if code[0] == "J":
        implication = (
            "A J code bills a drug by the dose in its description, so units "
            "count doses. Check the units against what you were given."
        )
    elif code in ("G0438", "G0439"):
        implication = (
            "Medicare's annual wellness visit is covered with no cost sharing. "
            "Ask about any charge."
        )
    elif code[0] == "S":
        implication = "Medicare doesn't use S codes; check that your plan covers it."
    if official:
        title = _sentence(official.split(";")[0])
        detail = _sentence(official)
        detail = f"{group}." if detail == title else f"{group}. {detail}"
        return Explanation(code, "hcpcs", title, detail, implication, HCPCS_SOURCE)
    detail = f"The bill describes it as “{printed}”." if printed else ""
    return Explanation(
        code,
        "hcpcs",
        group,
        (
            detail + " The code isn't in the current CMS list; check it on the bill."
        ).strip(),
        implication,
        HCPCS_SOURCE,
    )


def _dental(code: str, printed: str) -> Explanation:
    detail = f"The bill describes it as “{printed}”." if printed else ""
    return Explanation(
        code,
        "dental",
        "Dental procedure (CDT)",
        (
            detail + " Dental codes are copyrighted by the American Dental "
            "Association, so Amicus doesn't show their descriptions."
        ).strip(),
        "Medical plans usually cover dental work only after an accident or "
        "for oral surgery; check whether a dental plan should get this claim.",
        OWN_WORDS,
    )


# --- Modifiers ---------------------------------------------------------------

# Numeric modifiers are CPT's: Amicus's own words, kept short.
CPT_MODIFIERS = {
    "22": "Unusually long or difficult procedure",
    "24": "Visit during a surgery's recovery period, for something unrelated",
    "25": "A separate visit on the same day as another service",
    "26": "The clinician's part only (reading or interpreting), not the equipment",
    "33": "Preventive service",
    "47": "Anesthesia given by the surgeon",
    "50": "Done on both sides of the body",
    "51": "One of several procedures in the same session",
    "52": "Service reduced from the usual",
    "53": "Procedure stopped before it finished",
    "57": "The visit where surgery was decided",
    "58": "Planned follow-up procedure",
    "59": "A distinct service, separate from another done the same day",
    "62": "Two surgeons shared the procedure",
    "76": "Repeated by the same clinician",
    "77": "Repeated by a different clinician",
    "78": "Unplanned return to the operating room",
    "79": "Unrelated procedure during a recovery period",
    "80": "Assistant surgeon",
    "81": "Minimal assistant surgeon",
    "82": "Assistant surgeon when no qualified resident was available",
    "90": "Lab test sent to an outside lab",
    "91": "Lab test repeated the same day",
    "95": "Visit by live video",
}

MODIFIER_IMPLICATIONS = {
    "25": (
        "Two visits are billed for one appointment. That is allowed when a "
        "separate problem needed its own work, such as at a checkup or "
        "alongside a procedure, and the extra visit usually costs you. Ask "
        "what separate problem was treated."
    ),
    "59": (
        "This tells the plan to pay for a service that is normally included "
        "in another one done the same day. If both were part of one "
        "procedure, ask whether it was unbundled."
    ),
    "26": "Expect a separate bill from the facility for the equipment.",
    "TC": "Expect a separate bill from the clinician who read the result.",
    "33": "Preventive services are covered in network with no cost sharing.",
    "50": "Billed once for both sides, often above one side's price; check units.",
    "51": "Later procedures in a session are usually paid at a reduced rate.",
    "76": "Check that the service was actually repeated.",
    "77": "Check that the service was actually repeated.",
    "91": "Check that the test was actually run again.",
    "GA": "You may have signed a form agreeing to pay if the plan denies this.",
    "GY": "The plan doesn't cover this service; you are likely to owe it all.",
    "GZ": "The provider expects the plan to deny this as not necessary.",
}
for _m in ("XE", "XP", "XS", "XU"):
    MODIFIER_IMPLICATIONS[_m] = MODIFIER_IMPLICATIONS["59"]


def _modifier(code: str) -> Explanation:
    implication = MODIFIER_IMPLICATIONS.get(code, "")
    if code in CPT_MODIFIERS:
        return Explanation(
            code, "modifier", CPT_MODIFIERS[code], "", implication, CPT_SOURCE
        )
    official = _hcpcs()["modifiers"].get(code)
    if official:
        title = _sentence(official.split(";")[0])
        detail = _sentence(official)
        return Explanation(
            code,
            "modifier",
            title,
            "" if detail == title else detail,
            implication,
            HCPCS_SOURCE,
        )
    return Explanation(
        code, "modifier", "Modifier", "Not a modifier Amicus knows.", "", OWN_WORDS
    )


# --- Revenue codes, by group, in Amicus's words ------------------------------

REVENUE_GROUPS = {
    "010": "All-inclusive daily rate",
    "011": "Room and board, private room",
    "012": "Room and board, semi-private room",
    "013": "Room and board, three or four beds",
    "014": "Room and board, deluxe private room",
    "015": "Room and board, ward",
    "016": "Room and board, other",
    "017": "Nursery",
    "020": "Intensive care",
    "021": "Coronary care",
    "022": "Special charges",
    "023": "Extra nursing care",
    "025": "Pharmacy (drugs)",
    "026": "IV therapy",
    "027": "Medical and surgical supplies",
    "028": "Oncology",
    "029": "Durable medical equipment",
    "030": "Lab",
    "031": "Pathology lab",
    "032": "X-ray and diagnostic radiology",
    "033": "Radiation therapy",
    "034": "Nuclear medicine",
    "035": "CT scan",
    "036": "Operating room",
    "037": "Anesthesia",
    "038": "Blood",
    "039": "Blood storage and processing",
    "040": "Other imaging, such as mammography or ultrasound",
    "041": "Respiratory services",
    "042": "Physical therapy",
    "043": "Occupational therapy",
    "044": "Speech therapy",
    "045": "Emergency room",
    "046": "Pulmonary function testing",
    "047": "Hearing tests",
    "048": "Cardiology",
    "049": "Ambulatory surgery",
    "050": "Outpatient services",
    "051": "Hospital clinic",
    "052": "Free-standing clinic",
    "054": "Ambulance",
    "055": "Skilled nursing",
    "056": "Home health",
    "061": "MRI",
    "062": "Medical and surgical supplies",
    "063": "Drugs that need specific identification",
    "065": "Hospice",
    "068": "Trauma team response",
    "070": "Cast room",
    "071": "Recovery room",
    "072": "Labor and delivery",
    "073": "EKG or ECG",
    "074": "EEG",
    "075": "Gastrointestinal services",
    "076": "Treatment or observation room",
    "077": "Preventive care",
    "078": "Telehealth",
    "079": "Lithotripsy",
    "080": "Dialysis",
    "082": "Dialysis",
    "083": "Dialysis",
    "084": "Dialysis",
    "085": "Dialysis",
    "090": "Behavioral health treatment",
    "091": "Behavioral health treatment",
    "092": "Other diagnostic services",
    "094": "Other therapeutic services",
    "096": "Professional fees",
    "097": "Professional fees",
    "098": "Professional fees",
    "099": "Patient convenience items",
}

REVENUE_IMPLICATIONS = {
    "045": (
        "Emergency room facility charges are set by level of care; ask which "
        "level was billed and why. Under the No Surprises Act, in-network cost "
        "sharing applies to emergency care even out of network."
    ),
    "051": (
        "A hospital-owned clinic can charge a facility fee on top of the "
        "clinician's bill. Ask why it applies and how your plan covers it."
    ),
    "068": (
        "A trauma team activation fee can be large. Ask whether the team was "
        "actually called and what criteria were met."
    ),
    "025": "Ask for the drug names and doses on an itemized bill.",
    "027": (
        "Supplies are often part of a procedure's price. Ask for the list and "
        "whether any were billed separately when they shouldn't be."
    ),
    "062": (
        "Supplies are often part of a procedure's price. Ask for the list and "
        "whether any were billed separately when they shouldn't be."
    ),
    "099": "Convenience items are usually not covered.",
    "076": "Observation is billed as outpatient care, which can change what you owe.",
}


def revenue_code(code: str) -> str:
    """Four digits, as a UB-04 prints them ("450" is "0450")."""
    c = normalize(code)
    return c.zfill(4) if c.isdigit() and len(c) in (3, 4) else c


def _revenue(code: str, printed: str) -> Explanation:
    code = revenue_code(code)
    group = code[:3]
    title = REVENUE_GROUPS.get(group, "Facility charge")
    detail = f"Group {group}x: a facility's department or kind of charge."
    if printed:
        detail = f"The bill describes it as “{printed}”. {detail}"
    return Explanation(
        code,
        "revenue",
        title,
        detail,
        REVENUE_IMPLICATIONS.get(group, ""),
        REVENUE_SOURCE,
    )


# --- ICD-10-CM ---------------------------------------------------------------

ICD_CHAPTERS: list[tuple[str, str, str]] = [
    ("A00", "B99", "Infections"),
    ("C00", "D49", "Tumors and growths"),
    ("D50", "D89", "Blood and immune system conditions"),
    ("E00", "E89", "Hormone, nutrition and metabolic conditions"),
    ("F01", "F99", "Mental, behavioral and developmental conditions"),
    ("G00", "G99", "Nervous system conditions"),
    ("H00", "H59", "Eye conditions"),
    ("H60", "H95", "Ear conditions"),
    ("I00", "I99", "Heart and circulation conditions"),
    ("J00", "J99", "Breathing conditions"),
    ("K00", "K95", "Digestive conditions"),
    ("L00", "L99", "Skin conditions"),
    ("M00", "M99", "Bone, joint and muscle conditions"),
    ("N00", "N99", "Kidney, urinary and reproductive conditions"),
    ("O00", "O9A", "Pregnancy and childbirth"),
    ("P00", "P96", "Conditions of newborns"),
    ("Q00", "Q99", "Conditions present from birth"),
    ("R00", "R99", "Symptoms and abnormal findings"),
    ("S00", "T88", "Injuries, poisonings and their effects"),
    ("U00", "U85", "Codes for special purposes"),
    ("V00", "Y99", "How an injury happened"),
    ("Z00", "Z99", "Checkups, screenings and other reasons for a visit"),
]


def _icd10(code: str) -> Explanation:
    bare = normalize(code).replace(".", "")
    shown = icd_with_dot(bare)
    official = _icd().get(bare)
    chapter = _in(bare[:3], ICD_CHAPTERS) or "Diagnosis"
    implication = ""
    if "Z00" <= bare[:3] <= "Z13":
        implication = (
            "This diagnosis says the visit was a routine checkup or screening. "
            "Preventive care is covered in network with no cost sharing; if "
            "you were charged, ask whether the visit was billed as diagnostic "
            "by mistake."
        )
    if official:
        return Explanation(
            shown,
            "icd10cm",
            official,
            f"Diagnosis in the {chapter.lower()} chapter.",
            implication,
            ICD_SOURCE,
        )
    detail = (
        "Not a billable code in the FY2027 list: it may be incomplete, a "
        "category rather than a full code, or from another year."
    )
    return Explanation(shown, "icd10cm", chapter, detail, implication, ICD_SOURCE)


# --- Place of service --------------------------------------------------------

PLACES_OF_SERVICE = {
    "01": "Pharmacy",
    "02": "Telehealth, patient not at home",
    "03": "School",
    "04": "Homeless shelter",
    "05": "Indian Health Service free-standing facility",
    "06": "Indian Health Service provider-based facility",
    "07": "Tribal 638 free-standing facility",
    "08": "Tribal 638 provider-based facility",
    "09": "Prison or correctional facility",
    "10": "Telehealth, patient at home",
    "11": "Office",
    "12": "Home",
    "13": "Assisted living facility",
    "14": "Group home",
    "15": "Mobile unit",
    "16": "Temporary lodging",
    "17": "Walk-in retail health clinic",
    "18": "Place of employment, worksite",
    "19": "Off-campus outpatient hospital",
    "20": "Urgent care facility",
    "21": "Inpatient hospital",
    "22": "On-campus outpatient hospital",
    "23": "Emergency room, hospital",
    "24": "Ambulatory surgical center",
    "25": "Birthing center",
    "26": "Military treatment facility",
    "27": "Outreach site or street",
    "31": "Skilled nursing facility",
    "32": "Nursing facility",
    "33": "Custodial care facility",
    "34": "Hospice",
    "41": "Ambulance, land",
    "42": "Ambulance, air or water",
    "49": "Independent clinic",
    "50": "Federally qualified health center",
    "51": "Inpatient psychiatric facility",
    "52": "Psychiatric facility, partial hospitalization",
    "53": "Community mental health center",
    "54": "Intermediate care facility for individuals with intellectual disabilities",
    "55": "Residential substance abuse treatment facility",
    "56": "Psychiatric residential treatment center",
    "57": "Non-residential substance abuse treatment facility",
    "58": "Non-residential opioid treatment facility",
    "60": "Mass immunization center",
    "61": "Comprehensive inpatient rehabilitation facility",
    "62": "Comprehensive outpatient rehabilitation facility",
    "65": "End-stage renal disease treatment facility",
    "66": "PACE center",
    "71": "Public health clinic",
    "72": "Rural health clinic",
    "81": "Independent laboratory",
    "99": "Other place of service",
}

HOSPITAL_OUTPATIENT = {"19", "22"}


def _pos(code: str) -> Explanation:
    name = PLACES_OF_SERVICE.get(code)
    implication = ""
    if code in HOSPITAL_OUTPATIENT:
        implication = (
            "Care in a hospital outpatient department can bring a separate "
            "facility fee on top of the clinician's bill."
        )
    return Explanation(
        code,
        "pos",
        name or "Unassigned place of service",
        "Where the service was given.",
        implication,
        POS_SOURCE,
    )


# --- Public ------------------------------------------------------------------


def explain(
    code: str, kind: Kind | None = None, printed: str = ""
) -> list[Explanation]:
    """Explanations of a code: of the given kind, or of every kind it could be.

    `printed` is the description the person's document gave, shown beside a
    CPT, CDT or revenue code that Amicus can't describe itself.
    """
    c = normalize(code)
    kinds = [kind] if kind else kinds_of(c)
    out = []
    for k in kinds:
        if k == "cpt":
            out.append(_cpt(c, printed))
        elif k == "hcpcs":
            out.append(_hcpcs_code(c, printed))
        elif k == "dental":
            out.append(_dental(c, printed))
        elif k == "modifier":
            out.append(_modifier(c))
        elif k == "revenue":
            out.append(_revenue(c, printed))
        elif k == "icd10cm":
            out.append(_icd10(c))
        elif k == "pos":
            out.append(_pos(c))
    if kind is None and len(out) > 1:
        # "L4361" is a HCPCS code; that it is shaped like a diagnosis isn't news.
        out = [
            e for e in out if e.kind != "icd10cm" or _icd().get(e.code.replace(".", ""))
        ]
    return out


def procedure_kind(code: str) -> Kind | None:
    """What a service line's procedure code is: CPT, HCPCS or CDT."""
    for k in kinds_of(code):
        if k in ("cpt", "hcpcs", "dental"):
            return k
    return None


def explain_line(line: Any) -> list[Explanation]:
    """Each code on a service line, then what the codes say together."""
    out: list[Explanation] = []
    code = normalize(line.code or "")
    kind = procedure_kind(code) if code else None
    if kind:
        out += explain(code, kind, line.description or "")
    elif code:
        out.append(
            Explanation(code, "cpt", "Code", "Not a CPT or HCPCS code.", "", OWN_WORDS)
        )
    for m in line.modifiers or []:
        out += explain(m, "modifier")
    if line.revenue_code:
        out += explain(
            line.revenue_code, "revenue", "" if kind else line.description or ""
        )
    for d in line.diagnosis_codes or []:
        out += explain(d, "icd10cm")
    if line.place_of_service:
        out += explain(line.place_of_service, "pos")
    return out


PREVENTIVE_VISITS = ("99381", "99397")
PROBLEM_VISITS = (("99202", "99205"), ("99211", "99215"))


def line_flags(line: Any) -> list[str]:
    """What the codes on one line say together that each alone doesn't."""
    code = normalize(line.code or "")
    diagnoses = [normalize(d).replace(".", "") for d in line.diagnosis_codes or []]
    routine = bool(diagnoses) and all("Z00" <= d[:3] <= "Z13" for d in diagnoses)
    flags = []
    if any(low <= code <= high for low, high in PROBLEM_VISITS) and routine:
        flags.append(
            "A problem visit billed with only checkup or screening diagnoses. "
            "If this was your annual physical, ask whether it should have been "
            "billed as a preventive visit."
        )
    if (line.units or 1) > 1:
        flags.append(
            f"Billed as {line.units} units. Ask what one unit is and check the count."
        )
    return flags


def claim_flags(lines: list[Any]) -> list[str]:
    """What the codes across one claim say together."""
    codes = [normalize(line.code or "") for line in lines]
    flags = []
    preventive = any(PREVENTIVE_VISITS[0] <= c <= PREVENTIVE_VISITS[1] for c in codes)
    problem = any(low <= c <= high for c in codes for low, high in PROBLEM_VISITS)
    if preventive and problem:
        flags.append(
            "A preventive visit and a problem visit were billed together. The "
            "problem visit can have a copay or deductible even when the "
            "checkup is free. Ask what separate problem was treated."
        )
    seen: dict[str, int] = {}
    for c in codes:
        if c:
            seen[c] = seen.get(c, 0) + 1
    for c, n in seen.items():
        if n > 1:
            flags.append(f"{c} appears on {n} lines. Ask whether it is a duplicate.")
    return flags


def service_line_out(line: Any) -> dtos.ServiceLineOut:
    """A stored service line with its codes explained."""
    base = dtos.ServiceLineIn.model_validate(line, from_attributes=True)
    return dtos.ServiceLineOut(
        **base.model_dump(),
        explanations=[
            dtos.CodeExplanationOut.model_validate(e.record())
            for e in explain_line(base)
        ],
        flags=line_flags(base),
    )
