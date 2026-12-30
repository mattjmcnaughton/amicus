"""Visit and provider extraction on a real model, with synthetic documents only.

Run with `just test-external` and OPENROUTER_API_KEY set to an eval key (never
a real User's). Skipped without it, and left out of every other test run.
"""

import asyncio
import os
from pathlib import Path

import pytest

# The app is imported inside each test: importing it while pytest collects
# would load its settings before the integration tests set theirs.

FIXTURES = Path(__file__).parents[2] / "fixtures" / "synthetic"
KEY = os.environ.get("OPENROUTER_API_KEY", "")

pytestmark = [
    pytest.mark.external,
    pytest.mark.skipif(not KEY, reason="needs OPENROUTER_API_KEY"),
]


@pytest.fixture(autouse=True)
def real_model(monkeypatch):
    from amicus.config import settings

    monkeypatch.setattr(
        settings, "model", os.environ.get("HARNESS_MODEL", "openai/gpt-6-luna")
    )
    monkeypatch.setattr(settings, "allow_model_requests", True)


def read(name: str, content_type: str):
    from pydantic import SecretStr

    from amicus.services import llm, pdf_pages, storage

    data = (FIXTURES / name).read_bytes()
    key = SecretStr(KEY)
    if content_type == "application/pdf":
        pages = pdf_pages.page_texts(data)
        return asyncio.run(llm.extract(key, data, content_type, pages=pages))
    cleaned, cleaned_type = storage.clean_image(data, content_type)
    return asyncio.run(llm.extract(key, cleaned, cleaned_type))


def test_an_appointment_screenshot_reads_as_a_visit_with_its_provider():
    from amicus.repositories.ledger import provider_key

    reading = read("appointment-willowbrook-dermatology.png", "image/png")
    assert reading.document_type == "appointment"
    visit = reading.visit
    assert visit is not None
    assert (str(visit.date), visit.patient) == ("2027-01-12", "Robin")
    assert visit.provider_npi == "0000000042"
    assert (visit.provider_address or "").startswith("48 Example Parkway")
    # However the model copies "WILLOWBROOK DERMATOLOGY, PC", it is the seed's provider.
    assert provider_key(visit.provider or "") == provider_key("Willowbrook Dermatology")
    assert visit.summary


def test_a_bill_reads_the_provider_and_an_eob_invents_no_npi():
    from amicus.repositories.ledger import provider_key

    (bill,) = read("bill-willowbrook-dermatology.pdf", "application/pdf").expenses
    assert provider_key(bill.provider or "") == provider_key("Willowbrook Dermatology")
    assert (bill.provider_address or "").startswith("1200 Example Parkway")
    eob = read("eob-multi-claim-example-mutual.pdf", "application/pdf")
    assert {e.provider for e in eob.expenses} == {
        "Sunrise Allergy Clinic",
        "Juniper Hill Radiology",
        "Brookside Orthopedics",
    }
    # Nothing on this EOB prints an NPI or address.
    assert all(e.provider_npi is None for e in eob.expenses)
    assert [e.network_status for e in eob.expenses] == ["in", "in", "out"]
