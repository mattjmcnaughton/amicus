"""Billing codes in plain language, and how service lines read and keep them.

Codes are public code-set numbers on invented lines; expected descriptions are
CMS's own text for HCPCS Level II and ICD-10-CM.
"""

from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from amicus import dtos
from amicus.services import billing_codes as codes
from amicus.services.extraction_schema import ExtractedServiceLine


def line(code="", modifiers=(), diagnoses=(), units=1, revenue="", pos=""):
    return SimpleNamespace(
        code=code,
        description="",
        modifiers=list(modifiers),
        diagnosis_codes=list(diagnoses),
        units=units,
        revenue_code=revenue,
        place_of_service=pos,
    )


def test_cpt_text_never_ships_only_ranges_in_our_words():
    # CPT descriptors are the AMA's: the public tables hold none, and numeric
    # (CPT) modifiers are described only in Amicus's own words.
    table = codes._hcpcs()
    assert not [c for c in table["codes"] if c[:5].isdigit()]
    assert not [m for m in table["modifiers"] if m.isdigit()]
    (visit,) = codes.explain("99214")
    assert visit.kind == "cpt" and visit.source == codes.CPT_SOURCE
    assert visit.title == "Office or outpatient visit, established patient"


@pytest.mark.parametrize(
    ("code", "high"),
    [
        ("99213", False),
        ("99214", True),
        ("99204", True),
        ("99203", False),
        ("99285", True),
    ],
)
def test_only_the_top_two_visit_levels_ask_about_upcoding(code, high):
    (visit,) = codes.explain(code)
    assert ("upcoding" in visit.implication) is high


def test_a_letter_and_four_digits_is_hcpcs_on_a_procedure_and_a_diagnosis_in_icd():
    drug, flu = codes.explain("J1100")
    assert drug.kind == "hcpcs" and drug.title.startswith("Injection, dexamethasone")
    assert "units count doses" in drug.implication
    assert flu.kind == "icd10cm" and flu.code == "J11.00"
    assert [e.kind for e in codes.explain("J11.00")] == ["icd10cm"]
    # A HCPCS code that names no diagnosis isn't offered as one.
    assert [e.kind for e in codes.explain("L4361")] == ["hcpcs"]


def test_revenue_codes_pad_to_four_digits_and_say_their_group():
    (er,) = codes.explain("450", "revenue")
    assert (er.code, er.title) == ("0450", "Emergency room")
    assert er.source == codes.REVENUE_SOURCE


def test_a_checkup_diagnosis_on_a_problem_visit_is_flagged():
    assert codes.line_flags(line("99214", diagnoses=["Z00.00"]))
    assert not codes.line_flags(line("99214", diagnoses=["Z00.00", "R10.9"]))
    assert not codes.line_flags(line("99396", diagnoses=["Z00.00"]))


def test_a_checkup_billed_with_a_problem_visit_and_duplicates_are_flagged():
    (both,) = codes.claim_flags([line("99396"), line("99214", modifiers=["25"])])
    assert "preventive visit and a problem visit" in both
    (dup,) = codes.claim_flags([line("36415"), line("36415")])
    assert dup.startswith("36415 appears on 2 lines")
    assert codes.claim_flags([line("99213"), line("36415")]) == []


def test_a_line_explains_each_code_in_order():
    kinds = [
        e.kind
        for e in codes.explain_line(
            line("99214", ["25"], ["R10.9"], revenue="0510", pos="22")
        )
    ]
    assert kinds == ["cpt", "modifier", "revenue", "icd10cm", "pos"]


def test_service_lines_keep_codes_in_their_standard_form():
    saved = dtos.ServiceLineIn(
        code=" 99214 ",
        modifiers=["25"],
        diagnosis_codes=["z0000", "R10.9"],
        revenue_code="510",
        place_of_service="2",
    )
    assert saved.code == "99214"
    assert saved.diagnosis_codes == ["Z00.00", "R10.9"]
    assert (saved.revenue_code, saved.place_of_service) == ("0510", "02")
    for bad in ({"modifiers": ["255"]}, {"diagnosis_codes": ["99214"]}):
        with pytest.raises(ValidationError):
            dtos.ServiceLineIn.model_validate(bad)


def test_reading_a_document_splits_codes_and_drops_misread_ones():
    read = ExtractedServiceLine.model_validate(
        {
            "code": "99213-25",
            "diagnosis_codes": "z0000; R10.9, n/a",
            "revenue_code": "x",
        }
    )
    assert (read.code, read.modifiers) == ("99213", ["25"])
    assert read.diagnosis_codes == ["Z00.00", "R10.9"]
    assert read.revenue_code is None
    facility = ExtractedServiceLine.model_validate({"code": "0450"})
    assert (facility.code, facility.revenue_code) == (None, "0450")
    # Synthetic fixture codes stay as printed.
    assert ExtractedServiceLine.model_validate({"code": "EX101"}).code == "EX101"
