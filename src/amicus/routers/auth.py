"""Browser sign-in: Auth0 (any OIDC issuer) with an email allowlist."""

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from amicus.auth import CurrentUser, Session, cookie_name, session_token
from amicus.config import settings
from amicus.oidc import OIDCProvider
from amicus.services import auth

router = APIRouter(prefix="/api/auth", tags=["auth"])
# Tests replace this with a fake issuer.
provider = OIDCProvider(settings)


def _set_cookie(response: Response, name: str, value: str, max_age: int) -> None:
    response.set_cookie(
        cookie_name(name),
        value,
        max_age=max_age,
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )


def _clear_cookie(response: Response, name: str) -> None:
    """Delete with the attributes it was set with; browsers ignore a `__Host-`
    deletion without Secure."""
    response.delete_cookie(
        cookie_name(name),
        path="/",
        secure=settings.is_production,
        httponly=True,
        samesite="lax",
    )


def _no_store(response: Response) -> Response:
    response.headers["Cache-Control"] = "no-store"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


@router.get("/login")
async def login(session: Session) -> Response:
    provider.configured()
    state, binding, nonce, verifier = await auth.begin_login(session)
    try:
        url = await provider.authorization_url(state, nonce, verifier)
    except Exception:
        raise HTTPException(503, "The sign-in provider is unavailable.") from None
    response = _no_store(RedirectResponse(url, status_code=302))
    _set_cookie(response, "login", binding, 600)
    return response


@router.get("/callback")
async def callback(request: Request, session: Session) -> Response:
    query = request.query_params
    # Keep the authorization code out of request logs.
    request.scope["query_string"] = b""
    state, code = query.get("state"), query.get("code")
    binding = request.cookies.get(cookie_name("login"))
    if not state or not binding:
        raise HTTPException(401, "Sign-in expired or is invalid. Start again.")
    transaction = await auth.consume_login(session, state, binding)
    if not code or query.get("error"):
        raise HTTPException(401, "Sign-in was not completed. Start again.")
    try:
        claims = await provider.identity(code, transaction.nonce, transaction.verifier)
    except Exception:
        raise HTTPException(401, "Sign-in could not be verified.") from None
    if not auth.admitted(claims, settings):
        response = _no_store(RedirectResponse("/?refused=1", status_code=303))
        _clear_cookie(response, "login")
        return response
    token = await auth.admit_identity(session, claims, settings)
    response = _no_store(RedirectResponse("/", status_code=303))
    _set_cookie(response, "session", token, settings.session_hours * 3600)
    _clear_cookie(response, "login")
    return response


@router.post("/logout")
async def logout(request: Request, session: Session, user: CurrentUser) -> Response:
    token = session_token(request)
    if token:
        await auth.revoke_session(session, token)
    response = _no_store(JSONResponse({"signed_out": True}))
    _clear_cookie(response, "session")
    return response
