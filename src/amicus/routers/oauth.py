"""OAuth for hosted apps: the protocol's own routes, and the consent page's API.

Ported from Praystill. Discovery documents are public. `/oauth/authorize`
reads no sign-in, and `/oauth/token` takes no client secret: apps are public
clients with PKCE S256.

Every authorize refusal goes to `/connect/error`, never to the app: until the
app and its redirect URI check out, anything else would be an open redirect.
Only the person's own answer goes back to the redirect URI.

No agent tool may call the `/api/oauth` routes: no agent can approve a
connection, its own included.
"""

import uuid
from typing import Annotated
from urllib.parse import parse_qsl, urlsplit

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response
from pydantic import BaseModel, Field

from amicus.auth import CurrentUser, Session, cookie_name
from amicus.config import settings
from amicus.routers.auth import no_store, set_cookie
from amicus.services import oauth
from amicus.services.oauth_metadata import (
    ClientRefusedError,
    MetadataFetcher,
    get_metadata_fetcher,
    redirect_allowed,
    resolve_client,
)

protocol = APIRouter(include_in_schema=False)
consent = APIRouter(prefix="/api/oauth/requests", tags=["oauth"])

BINDING_COOKIE = "oauth"
# A token request is a handful of short fields.
MAX_TOKEN_BODY = 8 * 1024


class OAuthRequestOut(BaseModel):
    """Who is asking, for the consent page. Names and hosts are the app's claims."""

    client_name: str
    client_host: str
    redirect_host: str
    # Every redirect URI is loopback: the app runs on a computer.
    loopback: bool
    email: str


class OAuthApproveIn(BaseModel):
    name: str = Field(min_length=1, max_length=64, pattern=r"\S")
    entity_id: uuid.UUID


class OAuthAnswered(BaseModel):
    redirect_to: str


def _public(body: dict) -> JSONResponse:
    return JSONResponse(body, headers={"Cache-Control": "public, max-age=3600"})


@protocol.get("/.well-known/oauth-protected-resource")
@protocol.get("/.well-known/oauth-protected-resource/mcp")
async def protected_resource() -> JSONResponse:
    """RFC 9728: the MCP server, and who issues its tokens."""
    return _public(
        {
            "resource": oauth.resource(settings),
            "authorization_servers": [oauth.issuer(settings)],
            "scopes_supported": [oauth.SCOPE],
            "bearer_methods_supported": ["header"],
        }
    )


@protocol.get("/.well-known/oauth-authorization-server")
async def authorization_server() -> JSONResponse:
    """RFC 8414. Apps identify by metadata document, so there is no
    registration endpoint."""
    base = oauth.issuer(settings)
    return _public(
        {
            "issuer": base,
            "authorization_endpoint": base + "/oauth/authorize",
            "token_endpoint": base + "/oauth/token",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code", "refresh_token"],
            "code_challenge_methods_supported": ["S256"],
            "token_endpoint_auth_methods_supported": ["none"],
            "client_id_metadata_document_supported": True,
            "scopes_supported": [oauth.SCOPE],
            "authorization_response_iss_parameter_supported": True,
        }
    )


def _refused(code: str) -> Response:
    return no_store(RedirectResponse(f"/connect/error?code={code}", status_code=303))


@protocol.get("/oauth/authorize")
async def authorize(
    request: Request,
    session: Session,
    fetcher: Annotated[MetadataFetcher, Depends(get_metadata_fetcher)],
) -> Response:
    query = request.query_params
    # Keep the app's state and challenge out of any request log.
    request.scope["query_string"] = b""
    if await oauth.too_many_requests(session):
        return _refused("busy")
    redirect_uri = query.get("redirect_uri", "")
    try:
        client = await resolve_client(fetcher, query.get("client_id", ""))
    except ClientRefusedError as refused:
        return _refused(refused.code)
    if not redirect_allowed(client, redirect_uri):
        return _refused("redirect_not_listed")
    challenge = query.get("code_challenge", "")
    if (
        query.get("response_type") != "code"
        or query.get("code_challenge_method") != "S256"
        or not 43 <= len(challenge) <= 128
        or not oauth.is_our_resource(query.get("resource"), settings)
        or not oauth.is_our_scope(query.get("scope"))
    ):
        return _refused("unsupported_request")
    request_id, binding = await oauth.begin_request(
        session,
        client,
        redirect_uri=redirect_uri,
        code_challenge=challenge,
        state=query.get("state"),
    )
    response = no_store(RedirectResponse(f"/connect/{request_id}", status_code=303))
    set_cookie(
        response, BINDING_COOKIE, binding, int(oauth.REQUEST_LIFETIME.total_seconds())
    )
    return response


def _token_error(error: str, description: str) -> Response:
    return no_store(
        JSONResponse(
            {"error": error, "error_description": description}, status_code=400
        )
    )


@protocol.post("/oauth/token")
async def token(request: Request, session: Session) -> Response:
    content_type = request.headers.get("content-type", "").split(";", 1)[0].strip()
    if content_type.lower() != "application/x-www-form-urlencoded":
        return _token_error("invalid_request", "Send a form-encoded body.")
    body = b""
    async for chunk in request.stream():
        body += chunk
        if len(body) > MAX_TOKEN_BODY:
            return _token_error("invalid_request", "The request is too large.")
    pairs = parse_qsl(body.decode("utf-8", "replace"))
    form = dict(pairs)
    # RFC 6749 3.2: a parameter is sent at most once.
    if len(form) != len(pairs):
        return _token_error("invalid_request", "A parameter was repeated.")
    if not oauth.is_our_resource(form.get("resource"), settings):
        return _token_error("invalid_target", "That is not Amicus's MCP server.")
    if not oauth.is_our_scope(form.get("scope")):
        return _token_error("invalid_scope", "The only scope is mcp.")
    try:
        if form.get("grant_type") == "authorization_code":
            tokens = await oauth.redeem_code(
                session,
                code=form.get("code", ""),
                client_id=form.get("client_id", ""),
                redirect_uri=form.get("redirect_uri", ""),
                code_verifier=form.get("code_verifier", ""),
                config=settings,
            )
        elif form.get("grant_type") == "refresh_token":
            tokens = await oauth.refresh(
                session,
                refresh_token=form.get("refresh_token", ""),
                client_id=form.get("client_id", ""),
                config=settings,
            )
        else:
            return _token_error(
                "unsupported_grant_type", "Use authorization_code or refresh_token."
            )
    except oauth.OAuthError as error:
        return _token_error(error.error, error.description)
    return no_store(
        JSONResponse(
            {
                "access_token": tokens.access_token,
                "token_type": "Bearer",
                "expires_in": tokens.expires_in,
                "refresh_token": tokens.refresh_token,
                "scope": oauth.SCOPE,
            }
        )
    )


def _binding(request: Request) -> str | None:
    return request.cookies.get(cookie_name(BINDING_COOKIE))


@consent.get("/{request_id}")
async def read_oauth_request(
    request_id: uuid.UUID,
    request: Request,
    response: Response,
    session: Session,
    user: CurrentUser,
) -> OAuthRequestOut:
    """Who is asking to connect, in the browser that started it. The page
    lists the User's Entities from /api/session."""
    no_store(response)
    row = await oauth.read_request(session, user, request_id, _binding(request))
    return OAuthRequestOut(
        client_name=row.client_name,
        client_host=row.client_host,
        redirect_host=urlsplit(row.redirect_uri).netloc,
        loopback=row.loopback,
        email=user.email,
    )


@consent.post("/{request_id}/approve")
async def approve_oauth_request(
    request_id: uuid.UUID,
    body: OAuthApproveIn,
    request: Request,
    response: Response,
    session: Session,
    user: CurrentUser,
) -> OAuthAnswered:
    """Connect the app as `name` to one Entity; the browser then goes to
    `redirect_to`."""
    no_store(response)
    return OAuthAnswered(
        redirect_to=await oauth.approve(
            session,
            user,
            request_id,
            _binding(request),
            body.name,
            body.entity_id,
            settings,
        )
    )


@consent.post("/{request_id}/deny")
async def deny_oauth_request(
    request_id: uuid.UUID,
    request: Request,
    response: Response,
    session: Session,
    user: CurrentUser,
) -> OAuthAnswered:
    """Refuse: the browser goes back to the app with `error=access_denied`."""
    no_store(response)
    return OAuthAnswered(
        redirect_to=await oauth.deny(
            session, user, request_id, _binding(request), settings
        )
    )
