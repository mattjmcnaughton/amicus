"""Who is making the request.

Real sign-in is deferred. Until it exists, development acts as the synthetic
User named by DEV_USER_EMAIL, and every other environment has no signed-in
User at all, so the API answers 401.
"""

from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from amicus.config import Settings, settings
from amicus.db import get_session
from amicus.models import User
from amicus.repositories.ledger import user_by_email


def check_dev_identity(config: Settings) -> None:
    """Refuse to start with the dev identity outside development."""
    if config.dev_user_email and config.environment != "development":
        raise RuntimeError(
            "DEV_USER_EMAIL is allowed only when ENVIRONMENT=development"
        )


async def current_user(
    session: Annotated[AsyncSession, Depends(get_session)],
) -> User:
    if settings.environment == "development" and settings.dev_user_email:
        user = await user_by_email(session, settings.dev_user_email)
        if user is not None:
            return user
    raise HTTPException(status_code=401, detail="Not signed in.")


CurrentUser = Annotated[User, Depends(current_user)]
Session = Annotated[AsyncSession, Depends(get_session)]
