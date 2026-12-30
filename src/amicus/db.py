"""Database engine and session configuration."""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import amicus.audit  # noqa: F401  (registers the audit log's session listeners)
from amicus.config import settings

# hide_parameters keeps bound values (amounts, names) out of database errors.
# Tests open a new event loop per client, so they skip pooling.
engine = create_async_engine(
    settings.database_url,
    hide_parameters=True,
    **({"poolclass": NullPool} if settings.environment == "test" else {}),
)
async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_session() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session (use as a FastAPI dependency)."""
    async with async_session() as session:
        yield session
