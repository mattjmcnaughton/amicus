"""Who is making the request.

A browser signs in with OIDC (Auth0) and holds a session cookie; writes also
carry a same-origin CSRF token. Development may instead act as the synthetic
User named by DEV_USER_EMAIL. Everything else answers 401.
"""

import hmac
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from amicus import audit
from amicus.config import Settings, settings
from amicus.db import get_session
from amicus.models import User
from amicus.repositories.ledger import user_by_email
from amicus.services import auth

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def check_dev_identity(config: Settings) -> None:
    """Refuse to start with the dev identity outside development."""
    if config.dev_user_email and config.environment != "development":
        raise RuntimeError(
            "DEV_USER_EMAIL is allowed only when ENVIRONMENT=development"
        )


def check_sign_in(config: Settings) -> None:
    """Production needs a complete sign-in setup and someone allowed to use it."""
    if config.is_production and not (
        config.browser_origin.startswith("https://")
        and config.oidc_issuer
        and config.oidc_client_id
        and len(config.browser_csrf_secret.get_secret_value()) >= 32
        and config.oidc_allowed_emails
    ):
        raise RuntimeError(
            "Production needs BROWSER_ORIGIN (https), OIDC_ISSUER, OIDC_CLIENT_ID,"
            " BROWSER_CSRF_SECRET (32+ characters) and OIDC_ALLOWED_EMAILS"
        )


def cookie_name(name: str) -> str:
    """`__Host-` on a public HTTPS origin: Secure, no Domain, Path=/."""
    return ("__Host-" if settings.is_production else "") + name


def session_token(request: Request) -> str | None:
    return request.cookies.get(cookie_name("session"))


async def current_user(
    request: Request, session: Annotated[AsyncSession, Depends(get_session)]
) -> User:
    token = session_token(request)
    if token:
        if request.method not in SAFE_METHODS:
            expected = auth.csrf_token(token, settings)
            if request.headers.get("origin") != settings.browser_origin.rstrip(
                "/"
            ) or not hmac.compare_digest(
                request.headers.get("x-csrf-token", "").encode(), expected.encode()
            ):
                raise HTTPException(403, "Refresh the page before trying again.")
        user = await auth.resolve_session(session, token, settings)
        if user is not None:
            audit.act_as(session, audit.person(user.id))
            return user
    if settings.environment == "development" and settings.dev_user_email:
        user = await user_by_email(session, settings.dev_user_email)
        if user is not None:
            audit.act_as(session, audit.person(user.id))
            return user
    raise HTTPException(status_code=401, detail="Not signed in.")


CurrentUser = Annotated[User, Depends(current_user)]
Session = Annotated[AsyncSession, Depends(get_session)]
