"""Settings accept connection strings as hosting providers hand them out."""

import pytest

from amicus.config import Settings


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        (
            "postgresql://db.example.test/amicus"
            "?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://db.example.test/amicus?ssl=require",
        ),
        (
            "postgres://db.example.test/amicus?channel_binding=require&application_name=x",
            "postgresql+asyncpg://db.example.test/amicus?application_name=x",
        ),
        (
            "postgresql+asyncpg://postgres:postgres@127.0.0.1:5433/amicus",
            "postgresql+asyncpg://postgres:postgres@127.0.0.1:5433/amicus",
        ),
    ],
)
def test_database_url_converted_for_asyncpg(given: str, expected: str) -> None:
    assert Settings(database_url=given).database_url == expected
