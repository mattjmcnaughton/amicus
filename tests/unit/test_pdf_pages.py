"""A PDF's text layer is read locally, and long documents go to a model in chunks."""

from amicus.services import llm, pdf_pages


def test_a_page_needs_real_text_to_count_as_having_a_text_layer():
    assert not pdf_pages.has_text("")
    assert not pdf_pages.has_text("  Page 3 \n")  # a stamp on a scan
    assert pdf_pages.has_text("Claim number: EX-CLM-00001")


def test_chunks_hold_at_most_twenty_pages_or_the_character_budget():
    short = "Synthetic page text " * 10
    assert llm.chunks([short] * 45) == [
        list(range(1, 21)),
        list(range(21, 41)),
        list(range(41, 46)),
    ]
    big = "x" * (llm.CHUNK_CHARS // 2)
    assert llm.chunks([big] * 5) == [[1, 2], [3, 4], [5]]
    # A page over the budget goes alone; pages without text count as pages only.
    assert llm.chunks(["x" * (llm.CHUNK_CHARS + 1), "", short]) == [[1], [2, 3]]
