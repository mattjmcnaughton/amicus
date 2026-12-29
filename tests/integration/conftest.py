"""Integration tests run the real app against a disposable Postgres test database.

Set AMICUS_TEST_DATABASE_URL (default: the orb's local test database). Each test
reseeds it with the synthetic fixtures, so never point it at data you keep.
"""

import os
import tempfile

from cryptography.fernet import Fernet

TEST_DB = os.environ.get(
    "AMICUS_TEST_DATABASE_URL",
    "postgresql+asyncpg://postgres:postgres@127.0.0.1:5433/amicus_test",
)
os.environ.update(
    DATABASE_URL=TEST_DB,
    ENVIRONMENT="test",
    DEV_USER_EMAIL="",
    LOG_FORMAT="json",
    MODEL="stub",
    ALLOW_MODEL_REQUESTS="false",  # a test reaching a real model fails instead
    KEY_ENCRYPTION_KEY=Fernet.generate_key().decode(),
    UPLOAD_DIR=tempfile.mkdtemp(prefix="amicus-test-uploads-"),
)

import asyncio  # noqa: E402
import subprocess  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from amicus import seed  # noqa: E402
from amicus.app import create_app  # noqa: E402
from amicus.auth import current_user  # noqa: E402
from amicus.db import async_session  # noqa: E402
from amicus.repositories.ledger import user_by_email  # noqa: E402

JORDAN, CASEY, OUTSIDER = (
    "jordan@example.test",
    "casey@example.test",
    "lee@example.test",
)
HOUSEHOLD = seed.seed_id("e-household")


@pytest.fixture(scope="session", autouse=True)
def migrated() -> None:
    subprocess.run(["alembic", "upgrade", "head"], check=True, capture_output=True)


async def _reseed() -> None:
    async with async_session() as session:
        await seed.load(session)


@pytest.fixture
def client():
    """A client acting as Jordan; call `act_as(email)` to switch User."""
    asyncio.run(_reseed())
    app = create_app()
    who = {"email": JORDAN}

    async def as_user():
        async with async_session() as session:
            user = await user_by_email(session, who["email"])
        if user is None:
            from fastapi import HTTPException

            raise HTTPException(status_code=401, detail="Not signed in.")
        return user

    app.dependency_overrides[current_user] = as_user
    with TestClient(app) as c:
        c.act_as = lambda email: who.update(email=email)  # ty: ignore[missing-attribute]
        yield c
