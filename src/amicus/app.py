"""FastAPI application factory."""

import time
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from amicus.auth import check_dev_identity, check_sign_in
from amicus.config import settings
from amicus.logging import configure_logging
from amicus.mcp import LazyMCP, MountMCP
from amicus.routers import (
    access_requests,
    activity,
    agents,
    auth,
    bug_reports,
    chat,
    checkin,
    health,
    ledger,
    notifications,
    oauth,
    visits,
)
from amicus.services import llm
from amicus.services.errors import RejectionError
from amicus.services.mcp_tools import outside_tools
from amicus.web.serve import mount_frontend

log = structlog.get_logger()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan handler."""
    configure_logging()
    async with app.state.mcp.serving():
        yield


def _error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"code": code, "message": message}, status_code=status)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    check_dev_identity(settings)
    check_sign_in(settings)
    llm.check_startup()
    app = FastAPI(
        title="amicus",
        description="AI-enabled tracker for health expenses and reimbursements.",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Responses and logs carry fixed text and codes only: library exceptions
    # quote the values they rejected, which may be health or financial data.
    @app.exception_handler(RejectionError)
    async def rejected(_: Request, error: RejectionError) -> JSONResponse:
        return _error(error.status_code, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid(_: Request, error: RequestValidationError) -> JSONResponse:
        fields = sorted({".".join(map(str, e["loc"][1:])) for e in error.errors()})
        return _error(422, "invalid", "Check these fields: " + ", ".join(fields))

    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        code = "not_signed_in" if error.status_code == 401 else "http_error"
        return _error(error.status_code, code, str(error.detail))

    @app.middleware("http")
    async def log_requests(request: Request, call_next):
        start = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as error:
            log.error("request_failed", error_type=type(error).__name__)
            response = _error(500, "server_error", "Something went wrong.")
        route = request.scope.get("route")
        log.info(
            "request",
            method=request.method,
            route=getattr(route, "path", "unmatched"),
            status=response.status_code,
            ms=round((time.perf_counter() - start) * 1000),
        )
        return response

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(access_requests.router)
    app.include_router(ledger.router)
    app.include_router(visits.router)
    app.include_router(checkin.router)
    app.include_router(notifications.router)
    app.include_router(chat.router)
    app.include_router(agents.router)
    app.include_router(bug_reports.router)
    app.include_router(activity.router)
    app.include_router(oauth.protocol)
    app.include_router(oauth.consent)

    # /mcp goes to the MCP server before any route or the frontend.
    app.state.mcp = LazyMCP(settings, outside_tools)
    app.add_middleware(MountMCP, mcp=app.state.mcp, settings=settings)

    # Mount frontend static files (only serves if dist/ exists)
    mount_frontend(app)

    return app


app = create_app()
