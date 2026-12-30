"""What a chat web search may carry. Every value here is synthetic."""

import pytest

from amicus.services.web_search import check_query, tidy

# What private_terms returns for the synthetic household.
PRIVATE = ["Example Household", "Jordan", "Casey", "Robin", "EX-48213", "jordan"]


@pytest.mark.parametrize(
    ("query", "reason"),
    [
        ("Robin dermatology cash price", "person"),
        ("robin's isotretinoin prescription price", "person"),
        ("CASEY counseling copay rules", "person"),
        ("Example Household health plan", "person"),
        ("claim EX-48213 status", "identifier"),
        ("EX 48213 appeal", "identifier"),  # a stored ID, respaced
        ("48213 appeal deadline", "identifier"),  # its digits alone
        ("member W123456789 eligibility", "identifier"),
        ("group SYN-GRP-0042 benefits", "identifier"),
        ("NPI 0123456789 provider", "identifier"),
        ("account SYN-8812345 balance", "identifier"),
        ("Willowbrook bill $375", "amount"),
        ("dermatology visit 375.00 allowed", "amount"),
        ("MRI cost 1,250", "amount"),
        ("lab work 30 dollars", "amount"),
        ("urgent care visit 11/24/2026", "date"),
        ("urgent care visit 11/24", "date"),
        ("Northgate urgent care Nov 24", "date"),
        ("bill from the 24th of November", "date"),
        ("lab work 2026-11-24", "date"),
        ("pat.sample@example.test insurance", "contact"),
        ("call (212) 555-0142 billing office", "contact"),
        (" ".join(["word"] * 21), "too_long"),
    ],
)
def test_refuses_personal_details(query, reason):
    assert check_query(query, PRIVATE) == reason


@pytest.mark.parametrize(
    "query",
    [
        "No Surprises Act ground ambulance balance billing",
        "isotretinoin typical cash price",
        "Willowbrook Dermatology financial assistance policy",
        "CPT 99214-25 modifier meaning",
        "99211-99215 evaluation and management code levels",
        "HCPCS J3490 unclassified drugs",
        "ICD-10-CM E11.9 code family",
        "2027 HSA contribution limit IRS Publication 969",
        "Form 1095-B and Form 8889 instructions",
        "COVID-19 test coverage rules",
        "Good Faith Estimate dispute process January 2027",
    ],
)
def test_allows_general_questions(query):
    assert check_query(query, PRIVATE) is None


def test_results_keep_one_safe_link_per_page_with_capped_text():
    found = tidy(
        [
            {"url": "https://www.example.test/a", "title": "A", "content": "x" * 5000},
            {"url": "https://www.example.test/a", "title": "A again", "content": "y"},
            {"url": "javascript:alert(1)", "title": "Bad", "content": "z"},
            {"url": "https://example.test/empty", "title": "Empty", "content": " "},
            {"url": "http://b.example.test/", "title": "", "content": "b"},
        ]
    )
    assert [(r["id"], r["title"], r["site"]) for r in found] == [
        ("https://www.example.test/a", "A", "example.test"),
        ("http://b.example.test/", "b.example.test", "b.example.test"),
    ]
    assert len(found[0]["text"]) == 1200
