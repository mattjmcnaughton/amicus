"""A PDF's text layer is read locally, and long documents go to a model in chunks."""

from amicus.services import llm, pdf_pages


def test_a_page_needs_real_text_to_count_as_having_a_text_layer():
    assert not pdf_pages.has_text("")
    assert not pdf_pages.has_text("  Page 3 \n")  # a stamp on a scan
    assert pdf_pages.has_text("Claim number: EX-CLM-00001")


def test_chunks_hold_at_most_ten_pages_or_the_character_budget():
    short = "Synthetic page text " * 10
    assert llm.chunks([short] * 25) == [
        list(range(1, 11)),
        list(range(11, 21)),
        list(range(21, 26)),
    ]
    big = "x" * (llm.CHUNK_CHARS // 2)
    assert llm.chunks([big] * 5) == [[1, 2], [3, 4], [5]]
    # A page over the budget goes alone; pages without text count as pages only.
    assert llm.chunks(["x" * (llm.CHUNK_CHARS + 1), "", short]) == [[1], [2, 3]]


def test_an_sbc_is_read_a_page_per_chunk_and_split_rows_are_joined():
    from amicus.services.extraction_schema import Extraction

    title = "Summary of Benefits and Coverage: What this Plan Covers & What You Pay"
    assert llm.chunks([title, "Page two", "Page three"]) == [[1], [2], [3]]

    def reading(page: int, plan: dict) -> Extraction:
        return Extraction.model_validate(
            {"document_type": "sbc", "summary": f"p{page}", "plan": plan}
        )

    row = {"tier": "in", "category": "specialist"}
    merged = llm.merge(
        [
            reading(
                1,
                {
                    "payer": "Example Mutual Health",
                    "covered_members": ["Robin"],
                    "coverage_period_start": "01/01/2026",  # as the SBC prints it
                    "cost_shares": [{**row, "copayment": 5000}],
                },
            ),
            # Page two repeats the person and finishes the row a page break split.
            reading(
                2,
                {
                    "covered_members": ["Robin", "Casey"],
                    "coverage_period_end": "late 2026",  # unreadable: unknown
                    "cost_shares": [
                        {**row, "copayment": 9999, "deductible_applies": False}
                    ],
                },
            ),
        ]
    )
    plan = merged.plan
    assert plan is not None
    assert plan.payer == "Example Mutual Health"
    assert plan.covered_members == ["Robin", "Casey"]
    assert str(plan.coverage_period_start) == "2026-01-01"
    assert plan.coverage_period_end is None
    (share,) = plan.cost_shares
    assert (share.copayment, share.deductible_applies) == (5000, False)
