"""A bug report's API paths keep route words only, never values.

Fails when the frontend's copy of the allowlist drifts from the API's.
tests/integration/test_bug_reports.py checks every route against it.
"""

import re
from pathlib import Path

import pytest

from amicus import dtos

DIAGNOSTICS = (
    Path(__file__).parents[2]
    / "src/amicus/web/frontend/src/features/bugReport/diagnostics.ts"
)


@pytest.mark.parametrize("word", ["robin", "claim", "session", "people"])
def test_a_route_word_in_a_value_slot_is_refused(word):
    assert not re.match(dtos.REPORT_PATH, f"/api/entities/:id/people/{word}")


def test_the_frontend_allowlist_matches_the_api():
    source = DIAGNOSTICS.read_text()

    def listed(name: str) -> set[str]:
        found = re.search(rf"{name} = \[([^\]]*)\]", source)
        assert found, name
        return set(re.findall(r'"([^"]+)"', found.group(1)))

    assert listed("COLLECTIONS") == set(dtos.REPORT_COLLECTIONS.split("|"))
    assert listed("WORDS") == set(dtos.REPORT_WORDS.split("|"))
